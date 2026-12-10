"""FastAPI application entrypoint, lifespan management, middleware, and route mounting."""

from __future__ import annotations

import asyncio
import html
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from src.api.auth_routes import auth_router
from src.api.challenge_routes import challenge_router, play_router
from src.api.routes import invalidate_filters_cache, router
from src.app_logging import LoggingContextMiddleware, get_logger, setup_logging
from src.config import AppSettings, ConfigError, load_settings
from src.game.challenge_service import ChallengeService
from src.game.service import GameService
from src.i18n import SupportedLanguage, parse_accept_language
from src.providers import create_photo_provider
from src.providers.availability import ensure_library_availability
from src.storage.challenge import ChallengeStore
from src.storage.db import DatabaseManager
from src.storage.leaderboard import LeaderboardStore
from src.storage.metadata import MetadataStore
from src.storage.session import SessionStore
from src.storage.sync import SyncEngine
from src.version import APP_VERSION

logger = get_logger('server')


def _render_index_html(
    static_path: Path,
    settings: AppSettings,
    lang: SupportedLanguage | None = None,
) -> str:
    """Interpolate dynamic settings and version information into the single-page HTML template."""
    active_lang = lang or settings.language
    lang_code = active_lang.value if hasattr(active_lang, 'value') else str(active_lang)
    template = (static_path / 'index.html').read_text(encoding='utf-8')
    version_badge = f'<span class="app-version-badge">v{APP_VERSION}</span>' if APP_VERSION else ''
    escaped_title = html.escape(settings.app_title)
    return (
        template.replace('{{APP_TITLE}}', escaped_title)
        .replace('{{APP_HEADING}}', escaped_title)
        .replace('{{LANG_CODE}}', lang_code)
        .replace('{{APP_VERSION_BADGE}}', version_badge)
        .replace('{{APP_VERSION}}', APP_VERSION)
    )


def _render_sw_js(static_path: Path) -> str:
    """Interpolate dynamic version information into the service worker script."""
    sw_path = static_path / 'sw.js'
    if not sw_path.exists():
        return ''
    template = sw_path.read_text(encoding='utf-8')
    version = APP_VERSION or 'dev'
    return template.replace('{{APP_VERSION}}', version)


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """Application factory initializing storage managers, Immich client, sync engine, and FastAPI app."""
    if settings is None:
        settings = load_settings()

    setup_logging(settings)

    metadata_db_manager = DatabaseManager(settings.metadata_db_path)
    leaderboard_db_manager = DatabaseManager(settings.leaderboard_db_path)
    metadata_store = MetadataStore(metadata_db_manager)
    photo_provider = create_photo_provider(settings)
    sync_engine = SyncEngine(
        photo_provider,
        metadata_store,
        on_sync_complete=invalidate_filters_cache,
        cooldown_seconds=settings.sync_cooldown_seconds,
    )
    leaderboard_store = LeaderboardStore(leaderboard_db_manager, metadata_store=metadata_store)
    challenge_store = ChallengeStore(leaderboard_db_manager)
    session_store = SessionStore()
    game_service = GameService(
        session_store=session_store,
        metadata_store=metadata_store,
        leaderboard_store=leaderboard_store,
        settings=settings,
    )
    challenge_service = ChallengeService(
        challenge_store=challenge_store,
        metadata_store=metadata_store,
        leaderboard_store=leaderboard_store,
        settings=settings,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            '🚀 SnapGuess v%s starting up (Host: %s:%d, Data: %s, Log Level: %s)',
            APP_VERSION,
            settings.app_host,
            settings.app_port,
            settings.data_path,
            settings.log_level,
        )
        availability = ensure_library_availability(app.state)
        available = await availability.refresh(force=True)

        # Auto-trigger background metadata indexing on startup for available libraries
        if settings.auto_sync_on_startup:
            for lib_name in available:
                logger.info('Scheduling startup metadata sync for library: %s', lib_name)
                sync_engine.trigger_sync(lib_name, bypass_cooldown=True)

        periodic_tasks: list[asyncio.Task[None]] = []

        async def _library_recovery_loop() -> None:
            # Re-validate libraries that were unreachable (e.g. photo server still booting) so they
            # reappear without restarting SnapGuess.
            while True:
                await asyncio.sleep(60)
                try:
                    current = ensure_library_availability(app.state)
                    recovered = await current.refresh()
                    if recovered and settings.auto_sync_on_startup:
                        for lib_name in recovered:
                            logger.info('Scheduling metadata sync for recovered library: %s', lib_name)
                            sync_engine.trigger_sync(lib_name, bypass_cooldown=True)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.warning('Library recovery check failed unexpectedly: %s', exc, exc_info=True)

        periodic_tasks.append(asyncio.create_task(_library_recovery_loop()))

        async def _periodic_cleanup() -> None:
            last_db_maintenance = time.monotonic()
            maintenance_interval_sec = 3600 * 6  # 6 hours
            while True:
                await asyncio.sleep(900)
                cleaned = app.state.session_store.cleanup_expired_matches(ttl_seconds=7200)
                if cleaned > 0:
                    logger.info('🧹 Cleaned up %d expired match session(s)', cleaned)
                if time.monotonic() - last_db_maintenance >= maintenance_interval_sec:
                    last_db_maintenance = time.monotonic()
                    metadata_db_manager.checkpoint(mode='PASSIVE')
                    metadata_db_manager.optimize()
                    leaderboard_db_manager.checkpoint(mode='PASSIVE')
                    leaderboard_db_manager.optimize()

        periodic_tasks.append(asyncio.create_task(_periodic_cleanup()))

        if settings.auto_delta_sync_interval_hours > 0 or settings.auto_full_sync_interval_hours > 0:

            async def _periodic_sync_scheduler() -> None:
                while True:
                    await asyncio.sleep(60)
                    for lib_name in ensure_library_availability(app.state).available or []:
                        sync_engine.check_and_trigger_scheduled_sync(
                            lib_name,
                            delta_interval_hours=settings.auto_delta_sync_interval_hours,
                            full_interval_hours=settings.auto_full_sync_interval_hours,
                        )

            periodic_tasks.append(asyncio.create_task(_periodic_sync_scheduler()))

        try:
            yield
        finally:
            logger.info('🛑 SnapGuess server shutting down')
            for t in periodic_tasks:
                t.cancel()
            active_sync_engine = getattr(app.state, 'sync_engine', None)
            if active_sync_engine is not None:
                active_sync_engine.cancel_all_syncs()
            close = getattr(app.state, 'photo_provider', None)
            if close is not None and hasattr(close, 'aclose'):
                await close.aclose()
            metadata_db = getattr(app.state, 'metadata_db_manager', None)
            if metadata_db is not None:
                metadata_db.checkpoint(mode='TRUNCATE')
                metadata_db.optimize()
            leaderboard_db = getattr(app.state, 'leaderboard_db_manager', None)
            if leaderboard_db is not None:
                leaderboard_db.checkpoint(mode='TRUNCATE')
                leaderboard_db.optimize()

    app = FastAPI(title='SnapGuess', version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.state.session_store = session_store
    app.state.photo_provider = photo_provider
    app.state.metadata_db_manager = metadata_db_manager
    app.state.leaderboard_db_manager = leaderboard_db_manager
    app.state.metadata_store = metadata_store
    app.state.sync_engine = sync_engine
    app.state.leaderboard_store = leaderboard_store
    app.state.challenge_store = challenge_store
    app.state.game_service = game_service
    app.state.challenge_service = challenge_service
    app.state.library_availability = None

    app.add_middleware(LoggingContextMiddleware)

    @app.middleware('http')
    async def add_security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response: Response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=(), payment=()'
        if request.url.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'no-cache, must-revalidate'
        elif request.url.path.startswith(('/api/', '/play/api/')) and 'Cache-Control' not in response.headers:
            response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response.headers['Pragma'] = 'no-cache'
        return response

    static_path = Path(__file__).parent.parent / 'static'
    app.mount('/static', StaticFiles(directory=static_path), name='static')

    def _serve_spa(request: Request) -> HTMLResponse:
        accept_lang = request.headers.get('accept-language')
        resolved_lang = parse_accept_language(accept_lang, default=settings.language)
        lang_code = resolved_lang.value if hasattr(resolved_lang, 'value') else str(resolved_lang)
        return HTMLResponse(
            _render_index_html(static_path, settings, lang=resolved_lang),
            headers={'Content-Language': lang_code},
        )

    @app.get('/')
    async def index(request: Request) -> HTMLResponse:
        return _serve_spa(request)

    @app.get('/favicon.ico')
    async def favicon() -> FileResponse:
        return FileResponse(static_path / 'favicons' / 'favicon.ico', media_type='image/x-icon')

    @app.get('/manifest.webmanifest')
    @app.get('/manifest.json')
    async def webmanifest() -> FileResponse:
        return FileResponse(static_path / 'favicons' / 'manifest.json', media_type='application/manifest+json')

    @app.get('/sw.js')
    async def service_worker() -> Response:
        return Response(
            content=_render_sw_js(static_path),
            media_type='application/javascript',
            headers={
                'Service-Worker-Allowed': '/',
                'Cache-Control': 'no-cache, must-revalidate',
            },
        )

    app.include_router(auth_router)
    app.include_router(router)
    app.include_router(challenge_router)
    app.include_router(play_router)

    @app.get('/{full_path:path}')
    async def spa_catch_all(request: Request, full_path: str) -> HTMLResponse:
        if full_path.startswith(('api/', 'static/', 'play/api/', 'play/media/')):
            raise HTTPException(status_code=404, detail='Not Found')
        return _serve_spa(request)

    return app


try:
    app = create_app()
except ConfigError as exc:
    app = FastAPI(title='SnapGuess', version=APP_VERSION)
    config_error = str(exc)

    @app.get('/')
    @app.get('/{full_path:path}')
    async def config_error_index(full_path: str = '') -> PlainTextResponse:
        return PlainTextResponse(
            f'Configuration error: {config_error}. Set environment variables or a .env file before starting.',
            status_code=500,
        )


if __name__ == '__main__':
    import uvicorn

    _settings = load_settings()
    uvicorn.run('src.main:app', host=_settings.app_host, port=_settings.app_port)
