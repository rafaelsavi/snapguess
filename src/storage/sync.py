"""Background metadata synchronization coordinator between Immich API and local SQLite cache."""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from src.app_logging import LOGGER_SYNC, get_logger
from src.models import SyncMode, SyncStage, SyncStatus
from src.providers.base import BasePhotoProvider
from src.providers.immich import ImmichClientError, ImmichPhotoProvider
from src.storage.metadata import MetadataStore

logger = get_logger(LOGGER_SYNC)


class SyncCooldownError(RuntimeError):
    """Raised when synchronization is triggered while within the cooldown window."""

    def __init__(self, remaining_seconds: float, message: str | None = None) -> None:
        self.remaining_seconds = max(0.0, remaining_seconds)
        msg = message or f'Sync cooldown active. Please wait {int(math.ceil(self.remaining_seconds))}s.'
        super().__init__(msg)


def _clean_str(val: Any) -> str | None:
    """Normalize string value, stripping whitespace and filtering placeholder null values."""
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ('none', 'null', 'undefined'):
        return None
    return s


class SyncEngine:
    """Coordinates background synchronization between photo providers and the local SQLite metadata index."""

    def __init__(
        self,
        provider: BasePhotoProvider,
        metadata_store: MetadataStore,
        *,
        on_sync_complete: Callable[[str], None] | None = None,
        cooldown_seconds: int = 60,
    ) -> None:
        """Initialize SyncEngine with photo provider, metadata store, optional callback, and cooldown."""
        self._provider: Any = provider
        self._metadata_store = metadata_store
        self._on_sync_complete = on_sync_complete
        self._cooldown_seconds = max(0, cooldown_seconds)
        self._active_sync_tasks: dict[str, asyncio.Task[None]] = {}
        self._sync_warnings: dict[str, str] = {}
        self._last_sync_summaries: dict[str, dict[str, Any]] = {}
        self._last_sync_completed_at: dict[str, float] = {}

    @property
    def cooldown_seconds(self) -> int:
        """Cooldown period in seconds between manual sync triggers."""
        return self._cooldown_seconds

    def get_cooldown_remaining(
        self,
        library_name: str | None = None,
        available_libraries: list[str] | None = None,
        now: datetime | None = None,
    ) -> float:
        """Return the maximum cooldown seconds remaining before a new sync can be triggered."""
        if self._cooldown_seconds <= 0:
            return 0.0

        if library_name is not None:
            libs = [library_name]
        elif available_libraries is not None:
            libs = list(available_libraries)
        elif hasattr(self._provider, 'list_libraries') and self._provider.list_libraries():
            libs = self._provider.list_libraries()
        else:
            all_states = self._metadata_store.get_all_sync_states()
            libs = [s['library_name'] for s in all_states] or list(self._active_sync_tasks.copy().keys())

        if not libs:
            return 0.0

        # If any library has never been synced, it is not on cooldown (eligible for initial sync)
        states = [self._metadata_store.get_sync_state(lib) for lib in libs]
        if any(not s.get('last_sync_at') and (s.get('synced_assets') or 0) == 0 for s in states):
            return 0.0

        current_utc = now or datetime.now(UTC)
        current_mono = time.monotonic()
        max_remaining = 0.0

        for lib in libs:
            if lib in self._last_sync_completed_at:
                elapsed_mono = current_mono - self._last_sync_completed_at[lib]
                rem_mono = max(0.0, self._cooldown_seconds - elapsed_mono)
                if rem_mono > max_remaining:
                    max_remaining = rem_mono
            else:
                state = self._metadata_store.get_sync_state(lib)
                last_sync_at = state.get('last_sync_at')
                if last_sync_at:
                    try:
                        last_dt = datetime.fromisoformat(str(last_sync_at))
                        if last_dt.tzinfo is None:
                            last_dt = last_dt.replace(tzinfo=UTC)
                        elapsed_db = (current_utc - last_dt).total_seconds()
                        rem_db = max(0.0, self._cooldown_seconds - elapsed_db)
                        if rem_db > max_remaining:
                            max_remaining = rem_db
                    except (ValueError, TypeError):
                        pass

        return round(max_remaining, 1)

    def is_on_cooldown(
        self,
        library_name: str | None = None,
        available_libraries: list[str] | None = None,
    ) -> bool:
        """Check whether synchronization is currently blocked by the cooldown window."""
        return self.get_cooldown_remaining(library_name, available_libraries) > 0.0

    def is_syncing(self, library_name: str) -> bool:
        """Check whether a background synchronization task is actively running for a library."""
        task = self._active_sync_tasks.get(library_name)
        return task is not None and not task.done()

    def is_any_syncing(self) -> bool:
        """Check whether any background synchronization task is actively running across all libraries."""
        return any(not t.done() for t in self._active_sync_tasks.copy().values())

    def cancel_all_syncs(self) -> None:
        """Cancel all in-flight background synchronization tasks."""
        for lib, task in list(self._active_sync_tasks.items()):
            if not task.done():
                logger.info('Cancelling active sync task for library: %s', lib)
                task.cancel()

    def get_sync_status(self, available_libraries: list[str] | str | None = None) -> dict[str, Any]:
        """Fetch consolidated synchronization status dictionary for the given libraries."""
        return self.get_global_sync_status(available_libraries=available_libraries)

    def get_global_sync_status(self, available_libraries: list[str] | str | None = None) -> dict[str, Any]:
        """Compute aggregated progress, stage, error, and timestamp metrics across libraries."""
        if isinstance(available_libraries, str):
            libs = [available_libraries]
        elif available_libraries is not None:
            libs = list(available_libraries)
        elif hasattr(self._provider, 'list_libraries') and self._provider.list_libraries():
            libs = self._provider.list_libraries()
        else:
            all_states = self._metadata_store.get_all_sync_states()
            libs = [s['library_name'] for s in all_states] or list(self._active_sync_tasks.copy().keys())
        states = [self._metadata_store.get_sync_state(lib) for lib in libs]

        total_assets = sum(s.get('total_assets', 0) or 0 for s in states)
        synced_assets = sum(s.get('synced_assets', 0) or 0 for s in states)
        is_syncing = self.is_any_syncing()

        # Determine overall sync status
        has_error = any(s.get('sync_status') == SyncStatus.error.value for s in states)
        never_synced = (
            bool(states)
            and all(not s.get('last_sync_at') and (s.get('synced_assets') or 0) == 0 for s in states)
            and not is_syncing
        )

        if is_syncing:
            status = SyncStatus.syncing
        elif has_error:
            status = SyncStatus.error
        elif never_synced:
            status = SyncStatus.never_synced
        else:
            status = SyncStatus.idle

        # Find active syncing library's stage and mode, or default to last completed
        active_stage = SyncStage.idle.value
        active_mode = SyncMode.full.value
        syncing_found = False
        for lib in libs:
            if self.is_syncing(lib):
                st = self._metadata_store.get_sync_state(lib)
                active_stage = st.get('sync_stage', SyncStage.idle.value)
                active_mode = st.get('sync_mode', SyncMode.full.value)
                syncing_found = True
                break

        most_recent = max(states, key=lambda s: s.get('last_sync_at') or '', default=None) if states else None
        if not syncing_found:
            active_stage = SyncStage.idle.value
            if most_recent and most_recent.get('sync_mode'):
                active_mode = most_recent['sync_mode']

        sync_dates = [str(s['last_sync_at']) for s in states if s.get('last_sync_at')]
        last_sync_at = max(sync_dates) if sync_dates else None

        full_sync_dates = [str(s['last_full_sync_at']) for s in states if s.get('last_full_sync_at')]
        last_full_sync_at = max(full_sync_dates) if full_sync_dates else None

        immich_dates = [str(s['last_immich_updated_at']) for s in states if s.get('last_immich_updated_at')]
        last_immich_updated_at = max(immich_dates) if immich_dates else None

        errors = [str(s['sync_error']) for s in states if s.get('sync_error')]
        sync_error = '; '.join(errors) if errors else None

        last_sync_duration = most_recent.get('last_sync_duration_seconds') if most_recent else None

        warnings_snapshot = self._sync_warnings.copy()
        target_warning_libs = libs or list(warnings_snapshot.keys())
        warnings_dict = {lib: warnings_snapshot[lib] for lib in target_warning_libs if lib in warnings_snapshot}

        summaries_snapshot = self._last_sync_summaries.copy()
        summaries = [summaries_snapshot[lib] for lib in libs if lib in summaries_snapshot]
        last_sync_summary: dict[str, Any] | None = None
        if summaries:
            last_sync_summary = {
                'sync_mode': summaries[-1].get('sync_mode', active_mode),
                'assets_synced': sum(s.get('assets_synced', 0) for s in summaries),
                'total_assets': total_assets,
                'duration_seconds': round(max((s.get('duration_seconds', 0.0) for s in summaries), default=0.0), 2),
                'albums_synced': sum(s.get('albums_synced', 0) for s in summaries),
                'tags_synced': sum(s.get('tags_synced', 0) for s in summaries),
                'pruned_assets': sum(s.get('pruned_assets', 0) for s in summaries),
                'completed_at': max((s.get('completed_at', '') for s in summaries), default=None),
            }

        cooldown_remaining = self.get_cooldown_remaining(available_libraries=libs)
        is_on_cooldown = cooldown_remaining > 0.0 and not is_syncing

        return {
            'libraries': libs,
            'is_syncing': is_syncing,
            'last_sync_at': last_sync_at,
            'last_full_sync_at': last_full_sync_at,
            'last_immich_updated_at': last_immich_updated_at,
            'sync_status': status.value if isinstance(status, SyncStatus) else status,
            'sync_mode': active_mode,
            'sync_stage': active_stage,
            'sync_error': sync_error,
            'total_assets': total_assets,
            'synced_assets': synced_assets,
            'last_sync_duration_seconds': last_sync_duration,
            'last_sync_summary': last_sync_summary,
            'warnings': warnings_dict,
            'cooldown_remaining_seconds': cooldown_remaining,
            'is_on_cooldown': is_on_cooldown,
        }

    def trigger_sync_all(
        self,
        *,
        force_full: bool = False,
        bypass_cooldown: bool = False,
        available_libraries: list[str] | None = None,
    ) -> list[asyncio.Task[None]]:
        """Trigger background synchronization for all configured and available libraries."""
        libs = available_libraries if available_libraries is not None else self._provider.list_libraries()
        tasks: list[asyncio.Task[None]] = []
        last_cooldown_exc: SyncCooldownError | None = None
        for lib in libs:
            try:
                t = self.trigger_sync(lib, force_full=force_full, bypass_cooldown=bypass_cooldown)
                tasks.append(t)
            except SyncCooldownError as exc:
                last_cooldown_exc = exc
                logger.info(
                    'Skipping cooldown-blocked library %s during bulk sync (%.1fs remaining)',
                    lib,
                    exc.remaining_seconds,
                )
        if not tasks and last_cooldown_exc is not None:
            raise last_cooldown_exc
        return tasks

    @staticmethod
    def is_sync_due(last_at_iso: str | None, interval_hours: int, now: datetime | None = None) -> bool:
        """Check if a sync is due given the ISO timestamp of the last run and the interval in hours."""
        if interval_hours <= 0:
            return False
        if not last_at_iso:
            return True
        try:
            last_dt = datetime.fromisoformat(last_at_iso)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=UTC)
            current_time = now or datetime.now(UTC)
            return (current_time - last_dt) >= timedelta(hours=interval_hours)
        except (ValueError, TypeError):
            return True

    def check_and_trigger_scheduled_sync(
        self,
        library_name: str,
        *,
        delta_interval_hours: int,
        full_interval_hours: int,
        now: datetime | None = None,
    ) -> asyncio.Task[None] | None:
        """Evaluate sync intervals against database sync_state and trigger sync if due."""
        if self.is_syncing(library_name):
            return None

        state = self._metadata_store.get_sync_state(library_name)
        last_sync_at = state.get('last_sync_at')
        last_full_sync_at = state.get('last_full_sync_at')

        # Full sync takes precedence if due
        if self.is_sync_due(last_full_sync_at, full_interval_hours, now=now):
            logger.info('Triggering scheduled full metadata sync for library: %s', library_name)
            return self.trigger_sync(library_name, force_full=True, bypass_cooldown=True)

        # Otherwise check if delta sync is due
        if self.is_sync_due(last_sync_at, delta_interval_hours, now=now):
            logger.info('Triggering scheduled delta metadata sync for library: %s', library_name)
            return self.trigger_sync(library_name, force_full=False, bypass_cooldown=True)

        return None

    def trigger_sync(
        self,
        library_name: str,
        *,
        force_full: bool = False,
        bypass_cooldown: bool = False,
    ) -> asyncio.Task[None]:
        """Trigger an asynchronous background sync for a library if not already running."""
        if self.is_syncing(library_name):
            logger.info('Sync already in progress for library %s', library_name)
            return self._active_sync_tasks[library_name]

        if not bypass_cooldown and not force_full:
            remaining = self.get_cooldown_remaining(library_name)
            if remaining > 0.0:
                logger.info('Sync blocked by cooldown for library %s (%.1fs remaining)', library_name, remaining)
                raise SyncCooldownError(remaining)

        task = asyncio.create_task(self.sync_library(library_name, force_full=force_full))
        self._active_sync_tasks[library_name] = task

        def _on_done(t: asyncio.Task[None]) -> None:
            self._active_sync_tasks.pop(library_name, None)
            if t.cancelled():
                logger.info('Background sync cancelled for library %s', library_name)
                return
            try:
                t.result()
            except Exception as exc:
                logger.error('Background sync failed for library %s: %s', library_name, exc, exc_info=True)

        task.add_done_callback(_on_done)
        return task

    def _process_asset_item(
        self,
        item: dict[str, Any],
        *,
        current_user_id: str | None,
        album_asset_map: dict[str, set[str]],
        shared_album_ids: set[str],
        known_person_ids: set[str],
        known_album_ids: set[str],
        known_tag_ids: set[str],
    ) -> tuple[dict[str, Any] | None, list[tuple[str, str]], list[tuple[str, str]], list[tuple[str, str]]]:
        """Extract metadata, EXIF details, and junction relations from raw Immich asset JSON payload."""
        aid = str(item.get('id', '') or item.get('assetId', '')).strip()
        if not aid:
            return None, [], [], []

        file_type = str(item.get('type', 'IMAGE')).upper()
        if file_type != 'IMAGE':
            return None, [], [], []

        # Determine ownership flags
        owner_id = ImmichPhotoProvider._extract_owner_id(item)
        in_shared_album = bool(aid in album_asset_map and (album_asset_map[aid] & shared_album_ids))
        has_shared_prop = bool(item.get('isShared') or item.get('shared'))
        is_shared_flag = 1 if (has_shared_prop or in_shared_album) else 0
        is_other_owner = bool(owner_id and current_user_id and owner_id != current_user_id)
        is_partner_flag = 1 if (is_other_owner and not is_shared_flag) else 0

        # Extract EXIF & location
        exif = ImmichPhotoProvider._exif(item)
        lat: float | None = None
        lon: float | None = None
        raw_lat = exif.get('latitude')
        raw_lon = exif.get('longitude')
        if raw_lat is not None and raw_lon is not None:
            try:
                lat_val = float(raw_lat)
                lon_val = float(raw_lon)
                if not (lat_val == 0.0 and lon_val == 0.0):
                    lat = lat_val
                    lon = lon_val
            except (ValueError, TypeError):
                lat = None
                lon = None

        city = _clean_str(exif.get('city'))
        state = _clean_str(exif.get('state'))
        country = _clean_str(exif.get('country'))

        capture_dt = ImmichPhotoProvider.extract_capture_datetime(item)
        capture_dt_str = capture_dt.isoformat() if capture_dt is not None else None
        updated_at_str = _clean_str(item.get('updatedAt'))

        asset_dict = {
            'id': aid,
            'is_shared': is_shared_flag,
            'is_partner': is_partner_flag,
            'file_type': 'IMAGE',
            'latitude': lat,
            'longitude': lon,
            'country': country,
            'state': state,
            'city': city,
            'capture_datetime': capture_dt_str,
            'immich_updated_at': updated_at_str,
        }

        asset_people: list[tuple[str, str]] = []
        people = item.get('people') or item.get('faces') or []
        if isinstance(people, list):
            for p in people:
                if isinstance(p, dict) and p.get('id'):
                    pid = str(p['id']).strip()
                    if pid and pid in known_person_ids:
                        asset_people.append((aid, pid))

        asset_albums: list[tuple[str, str]] = []
        if aid in album_asset_map:
            for alb_id in album_asset_map[aid]:
                if alb_id in known_album_ids:
                    asset_albums.append((aid, alb_id))

        asset_tags: list[tuple[str, str]] = []
        item_tags = item.get('tags') or []
        if isinstance(item_tags, list):
            for t in item_tags:
                if isinstance(t, dict) and t.get('id'):
                    tid = str(t['id']).strip()
                    if tid and tid in known_tag_ids:
                        asset_tags.append((aid, tid))
                elif isinstance(t, str):
                    tid = t.strip()
                    if tid and tid in known_tag_ids:
                        asset_tags.append((aid, tid))

        return asset_dict, asset_people, asset_albums, asset_tags

    def _checkpoint_and_optimize_db(self) -> None:
        """Flush SQLite WAL and update query planner statistics."""
        self._metadata_store.db.checkpoint(mode='TRUNCATE')
        self._metadata_store.db.optimize()

    async def sync_library(self, library_name: str, *, force_full: bool = False) -> None:
        """Perform metadata synchronization (delta or full) for a specific library."""
        if getattr(self._provider, 'provider_id', '') == 'local':
            await self._sync_local_library(library_name, force_full=force_full)
            return

        current_state = self._metadata_store.get_sync_state(library_name)
        has_synced = self._metadata_store.has_synced_assets([library_name])
        last_immich_updated_at = current_state.get('last_immich_updated_at')

        is_delta = (not force_full) and has_synced and bool(last_immich_updated_at)
        sync_mode = SyncMode.delta if is_delta else SyncMode.full
        pruned_count = 0

        logger.info('Starting %s metadata sync for library: %s', sync_mode.value, library_name)
        sync_start = time.monotonic()
        self._metadata_store.set_sync_state(
            library_name,
            status=SyncStatus.syncing,
            sync_mode=sync_mode,
            sync_stage=SyncStage.checking_updates if is_delta else SyncStage.initializing,
            error=None,
            synced_assets=0,
            total_assets=0,
        )

        try:
            self._sync_warnings.pop(library_name, None)
            key = self._provider._library_key(library_name)
            logger.info("Using Immich Search API v2 for library '%s'", library_name)

            current_user_id = await self._provider._current_user_id(key)
            if not current_user_id:
                logger.warning(
                    'Could not resolve current authenticated user ID for library %s. '
                    'Album ownership detection may fall back to default behavior.',
                    library_name,
                )
            else:
                logger.debug("Resolved authenticated user ID '%s' for library '%s'", current_user_id, library_name)

            # 1. Fetch & store people
            raw_people = await self._provider._request_json('GET', '/people', key)
            people_list = (
                raw_people.get('people', raw_people)
                if isinstance(raw_people, dict)
                else (raw_people if isinstance(raw_people, list) else [])
            )
            people_data: list[dict[str, str]] = []
            for p in people_list:
                if isinstance(p, dict):
                    pid = str(p.get('id', '')).strip()
                    pname = str(p.get('name', '')).strip()
                    if pid and pname and not bool(p.get('isHidden', False)):
                        people_data.append({'id': pid, 'name': pname})
            await asyncio.to_thread(self._metadata_store.upsert_people, library_name, people_data)
            known_person_ids = {p['id'] for p in people_data}
            logger.info("Indexed %d active people for library '%s'", len(people_data), library_name)

            # 2. Fetch & store albums
            raw_albums = await self._provider._request_json('GET', '/albums', key)
            albums_list = raw_albums if isinstance(raw_albums, list) else []
            albums_data: list[dict[str, Any]] = []
            album_asset_map: dict[str, set[str]] = {}  # asset_id -> set of album_ids
            shared_album_ids: set[str] = set()

            indexed_album_ids = await asyncio.to_thread(self._metadata_store.get_indexed_album_ids, library_name)
            albums_to_fetch: list[tuple[str, int]] = []  # (album_id, asset_count)
            empty_delta_album_ids: set[str] = set()

            for alb in albums_list:
                if isinstance(alb, dict):
                    aid = str(alb.get('id', '')).strip()
                    aname = str(alb.get('albumName', '') or alb.get('name', '')).strip()
                    is_shared = ImmichPhotoProvider._is_shared_album(alb, current_user_id)
                    if is_shared:
                        shared_album_ids.add(aid)
                    if aid and aname:
                        albums_data.append({'id': aid, 'name': aname, 'isShared': is_shared})

                        asset_count = int(alb.get('assetCount', 0) or 0)
                        if asset_count > 0:
                            alb_updated_at = _clean_str(alb.get('updatedAt'))
                            if not is_delta:
                                # Full sync: fetch all non-empty albums in parallel
                                albums_to_fetch.append((aid, asset_count))
                            else:
                                # Delta sync: only fetch if album is newly added or modified since last sync
                                is_new = aid not in indexed_album_ids
                                is_modified = bool(
                                    alb_updated_at
                                    and last_immich_updated_at
                                    and alb_updated_at > last_immich_updated_at
                                )
                                if is_new or is_modified:
                                    albums_to_fetch.append((aid, asset_count))
                        elif is_delta and aid in indexed_album_ids:
                            # Previously indexed album now has 0 assets: clear stale links with zero API calls
                            empty_delta_album_ids.add(aid)

            await asyncio.to_thread(self._metadata_store.upsert_albums, library_name, albums_data)
            known_album_ids = {a['id'] for a in albums_data}
            logger.info(
                "Indexed %d albums (%d shared) for library '%s'; %d album(s) queued for asset contents fetch",
                len(albums_data),
                len(shared_album_ids),
                library_name,
                len(albums_to_fetch),
            )

            if not is_delta:
                await asyncio.to_thread(self._metadata_store.prune_missing_albums, library_name, known_album_ids)

            # Concurrent album asset fetching (bounded concurrency pool of 15)
            modified_junction_inserts: list[tuple[str, str]] = []
            clear_album_ids: set[str] = set(empty_delta_album_ids)
            if albums_to_fetch:
                self._metadata_store.set_sync_state(
                    library_name,
                    status=SyncStatus.syncing,
                    sync_mode=sync_mode,
                    sync_stage=SyncStage.fetching_albums if not is_delta else SyncStage.updating_albums,
                    total_assets=len(albums_to_fetch),
                    synced_assets=0,
                )
                album_semaphore = asyncio.Semaphore(15)

                async def _fetch_album_contents(alb_id: str, count: int) -> tuple[str, list[str] | None]:
                    async with album_semaphore:
                        try:
                            # Primary endpoint for retrieving album assets (POST /search/metadata)
                            item_ids: list[str] = []
                            cursor: str | None = None
                            while True:
                                search_alb_payload: dict[str, Any] = {
                                    'filter': {
                                        'albumIds': {'any': [alb_id]},
                                        'trashedAt': {'eq': None},
                                        'type': {'eq': 'IMAGE'},
                                    },
                                    'size': 1000,
                                }
                                if cursor:
                                    search_alb_payload['cursor'] = cursor

                                search_alb = await self._provider._request_json(
                                    'POST',
                                    '/search/metadata',
                                    key,
                                    json=search_alb_payload,
                                )
                                alb_assets = self._provider._extract_asset_items(search_alb)
                                if not alb_assets:
                                    break

                                batch_ids = [
                                    str(item.get('id', '') or item.get('assetId', '')).strip()
                                    for item in alb_assets
                                    if str(item.get('id', '') or item.get('assetId', '')).strip()
                                ]
                                item_ids.extend(batch_ids)

                                if len(batch_ids) < 1000 or (count > 0 and len(item_ids) >= count):
                                    break

                                next_cursor = None
                                if isinstance(search_alb, dict):
                                    assets_obj = search_alb.get('assets')
                                    if isinstance(assets_obj, dict):
                                        next_cursor = assets_obj.get('nextCursor')
                                if not next_cursor:
                                    break
                                cursor = str(next_cursor)

                            logger.debug('Album %s resolved %d asset item(s)', alb_id, len(item_ids))
                            return alb_id, item_ids
                        except ImmichClientError as exc:
                            logger.warning('Failed to fetch assets for album %s: %s', alb_id, exc)
                            return alb_id, None

                fetched_results = await asyncio.gather(
                    *(_fetch_album_contents(alb_id, cnt) for alb_id, cnt in albums_to_fetch)
                )

                # Populate album_asset_map & update modified album junctions in SQLite
                for alb_id, item_ids in fetched_results:
                    if item_ids is None:
                        continue
                    if is_delta:
                        clear_album_ids.add(alb_id)
                    for item_id in item_ids:
                        if item_id not in album_asset_map:
                            album_asset_map[item_id] = set()
                        album_asset_map[item_id].add(alb_id)
                        if is_delta:
                            modified_junction_inserts.append((item_id, alb_id))

            if modified_junction_inserts or clear_album_ids:
                await asyncio.to_thread(
                    self._metadata_store.link_album_assets,
                    library_name,
                    modified_junction_inserts,
                    clear_album_ids=clear_album_ids if is_delta else None,
                )
                logger.info(
                    "Updated album junctions for %d modified album(s) (%d asset link(s)) in library '%s'",
                    len(clear_album_ids) if is_delta else len(albums_to_fetch),
                    len(modified_junction_inserts),
                    library_name,
                )
            elif albums_to_fetch:
                logger.info(
                    "Completed album asset content fetching for %d album(s) in library '%s'",
                    len(albums_to_fetch),
                    library_name,
                )

            # 3. Fetch & store tags
            try:
                raw_tags = await self._provider._request_json('GET', '/tags', key)
                tags_list = raw_tags if isinstance(raw_tags, list) else []
                tags_data: list[dict[str, str]] = []
                for t in tags_list:
                    if isinstance(t, dict):
                        tid = str(t.get('id', '')).strip()
                        tname = str(t.get('name', '')).strip()
                        if tid and tname:
                            tags_data.append({'id': tid, 'name': tname})
                await asyncio.to_thread(self._metadata_store.upsert_tags, library_name, tags_data)
                known_tag_ids = {t['id'] for t in tags_data}
                logger.info("Indexed %d tags for library '%s'", len(tags_data), library_name)
            except Exception as exc:
                logger.warning('Failed to fetch tags for library %s: %s', library_name, exc)
                known_tag_ids = set()

            # 4. Asset search (Delta or Full)
            page_size = 250
            cursor: str | None = None
            seen_asset_ids: set[str] = set()
            max_updated_at: str | None = last_immich_updated_at if is_delta else None
            total_reported: int | None = None

            if not is_delta:
                total_reported = await self._provider.get_asset_count(library_name)
                if total_reported is None:
                    msg = (
                        f"Immich /search/statistics did not return an asset count for library '{library_name}'. "
                        'Sync will proceed without total progress estimate.'
                    )
                    logger.warning(msg)
                    self._sync_warnings[library_name] = msg
                else:
                    logger.info(
                        "Starting full asset scan for library '%s' (~%d total assets estimated)",
                        library_name,
                        total_reported,
                    )

                self._metadata_store.set_sync_state(
                    library_name,
                    status=SyncStatus.syncing,
                    sync_mode=sync_mode,
                    sync_stage=SyncStage.scanning_assets,
                    synced_assets=0,
                    total_assets=total_reported or 0,
                )
            else:
                logger.info(
                    "Starting delta asset scan for library '%s' (fetching changes after %s)",
                    library_name,
                    last_immich_updated_at,
                )
                self._metadata_store.set_sync_state(
                    library_name,
                    status=SyncStatus.syncing,
                    sync_mode=sync_mode,
                    sync_stage=SyncStage.checking_updates,
                    synced_assets=0,
                    total_assets=0,
                )

            while True:
                filter_payload: dict[str, Any] = {
                    'trashedAt': {'eq': None},
                    'type': {'eq': 'IMAGE'},
                }
                if is_delta and last_immich_updated_at:
                    filter_payload['updatedAt'] = {'gte': last_immich_updated_at}
                payload: dict[str, Any] = {
                    'size': page_size,
                    'filter': filter_payload,
                    'withExif': True,
                    'withPeople': True,
                    'withStacked': True,
                }
                if cursor:
                    payload['cursor'] = cursor

                raw_page = await self._provider._request_json('POST', '/search/metadata', key, json=payload)
                if not is_delta and total_reported is None:
                    extracted_total = self._provider._extract_total_assets(raw_page)
                    if extracted_total is not None and extracted_total > 0:
                        total_reported = extracted_total
                        logger.info(
                            "Discovered total asset estimate: ~%d for library '%s'",
                            total_reported,
                            library_name,
                        )

                items = self._provider._extract_asset_items(raw_page)
                if not items:
                    logger.info(
                        "Asset search pagination reached end for library '%s' (no items returned)",
                        library_name,
                    )
                    break

                batch_assets: list[dict[str, Any]] = []
                batch_asset_people: list[tuple[str, str]] = []
                batch_asset_albums: list[tuple[str, str]] = []
                batch_asset_tags: list[tuple[str, str]] = []

                for item in items:
                    asset_dict, a_people, a_albums, a_tags = self._process_asset_item(
                        item,
                        current_user_id=current_user_id,
                        album_asset_map=album_asset_map,
                        shared_album_ids=shared_album_ids,
                        known_person_ids=known_person_ids,
                        known_album_ids=known_album_ids,
                        known_tag_ids=known_tag_ids,
                    )
                    if not asset_dict:
                        continue

                    aid = asset_dict['id']
                    seen_asset_ids.add(aid)
                    batch_assets.append(asset_dict)
                    batch_asset_people.extend(a_people)
                    batch_asset_albums.extend(a_albums)
                    batch_asset_tags.extend(a_tags)

                    updated_str = asset_dict.get('immich_updated_at')
                    if updated_str and (max_updated_at is None or updated_str > max_updated_at):
                        max_updated_at = updated_str

                # Batch upsert into SQLite off the event loop (preserve unmodified album memberships during delta sync)
                await asyncio.to_thread(
                    self._metadata_store.upsert_assets_batch,
                    library_name,
                    batch_assets,
                    batch_asset_people,
                    batch_asset_albums,
                    batch_asset_tags,
                    replace_albums=not is_delta,
                )

                synced_count = len(seen_asset_ids)
                batch_label = f'batch {(synced_count - 1) // page_size + 1}'
                total_suffix = f' / ~{total_reported}' if total_reported else ''
                logger.info(
                    "Sync progress for '%s': %s processed (%d assets in batch, %d cumulative%s)",
                    library_name,
                    batch_label,
                    len(batch_assets),
                    synced_count,
                    total_suffix,
                )
                if not is_delta:
                    total_target = (
                        total_reported if (total_reported is not None and total_reported >= synced_count) else 0
                    )
                    self._metadata_store.set_sync_state(
                        library_name,
                        status=SyncStatus.syncing,
                        sync_mode=sync_mode,
                        sync_stage=SyncStage.indexing_assets,
                        synced_assets=synced_count,
                        total_assets=total_target,
                    )
                else:
                    self._metadata_store.set_sync_state(
                        library_name,
                        status=SyncStatus.syncing,
                        sync_mode=sync_mode,
                        sync_stage=SyncStage.updating_assets if synced_count > 0 else SyncStage.checking_updates,
                        synced_assets=synced_count,
                        total_assets=synced_count,
                    )

                next_cursor: str | None = None
                if isinstance(raw_page, dict):
                    assets_obj = raw_page.get('assets')
                    if isinstance(assets_obj, dict):
                        next_cursor = assets_obj.get('nextCursor')
                if not next_cursor:
                    logger.info(
                        "Cursor pagination completed for library '%s' (no nextCursor returned)",
                        library_name,
                    )
                    break
                cursor = str(next_cursor)

                await asyncio.sleep(0.01)

            # 5. Link any album associations that might have been processed
            if album_asset_map:
                junction_inserts: list[tuple[str, str]] = []
                shared_asset_updates: list[tuple[str,]] = []
                unshared_asset_updates: list[tuple[str,]] = []

                for asset_id, album_ids in album_asset_map.items():
                    for album_id in album_ids:
                        if album_id in known_album_ids:
                            junction_inserts.append((asset_id, album_id))
                    if album_ids & shared_album_ids:
                        shared_asset_updates.append((asset_id,))
                    else:
                        unshared_asset_updates.append((asset_id,))

                if junction_inserts or shared_asset_updates or unshared_asset_updates:
                    await asyncio.to_thread(
                        self._metadata_store.link_album_assets,
                        library_name,
                        junction_inserts,
                        shared_asset_updates=shared_asset_updates,
                        unshared_asset_updates=unshared_asset_updates,
                    )
                    logger.info(
                        "Linked %d album-asset relation(s) (%d shared, %d unshared) for library '%s'",
                        len(junction_inserts),
                        len(shared_asset_updates),
                        len(unshared_asset_updates),
                        library_name,
                    )

            # 6. Prune missing assets (only in full sync)
            if not is_delta:
                self._metadata_store.set_sync_state(
                    library_name,
                    status=SyncStatus.syncing,
                    sync_mode=sync_mode,
                    sync_stage=SyncStage.pruning,
                )
                pruned_count = await asyncio.to_thread(
                    self._metadata_store.prune_missing_assets,
                    library_name,
                    seen_asset_ids,
                )
                if pruned_count > 0:
                    logger.info('Pruned %d deleted asset(s) from metadata index for %s', pruned_count, library_name)
                else:
                    logger.debug('No deleted assets to prune for %s', library_name)

            # 7. Mark sync complete
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.syncing,
                sync_mode=sync_mode,
                sync_stage=SyncStage.finalizing,
            )
            now_iso = datetime.now(UTC).isoformat()
            duration_sec = round(time.monotonic() - sync_start, 2)
            db_total = await asyncio.to_thread(self._metadata_store.count_library_assets, library_name)

            last_full_at = now_iso if not is_delta else current_state.get('last_full_sync_at')
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.idle,
                sync_stage=SyncStage.idle,
                last_sync_at=now_iso,
                last_full_sync_at=last_full_at,
                last_immich_updated_at=max_updated_at,
                sync_mode=sync_mode,
                last_sync_duration_seconds=duration_sec,
                synced_assets=db_total,
                total_assets=db_total,
                error=None,
            )
            self._last_sync_summaries[library_name] = {
                'library_name': library_name,
                'sync_mode': sync_mode.value,
                'assets_synced': len(seen_asset_ids),
                'total_assets': db_total,
                'duration_seconds': duration_sec,
                'albums_synced': len(albums_data) if 'albums_data' in locals() else 0,
                'tags_synced': len(tags_data) if 'tags_data' in locals() else 0,
                'pruned_assets': pruned_count,
                'completed_at': now_iso,
            }
            logger.info(
                'Successfully finished %s metadata sync for %s (%d assets in db, %d updated in %.2fs)',
                sync_mode.value,
                library_name,
                db_total,
                len(seen_asset_ids),
                duration_sec,
            )

            # Flush WAL and optimize query planner statistics after batch metadata sync
            logger.debug(
                "Flushing SQLite WAL (TRUNCATE) and optimizing query planner statistics for '%s'",
                library_name,
            )
            await asyncio.to_thread(self._checkpoint_and_optimize_db)

            if self._on_sync_complete is not None:
                try:
                    self._on_sync_complete(library_name)
                except Exception as cb_exc:
                    logger.warning('on_sync_complete callback failed for library %s: %s', library_name, cb_exc)

        except asyncio.CancelledError:
            logger.warning('Metadata sync for %s was cancelled', library_name)
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.idle,
                sync_stage=SyncStage.idle,
                error='Sync cancelled',
            )
            raise
        except Exception as exc:
            logger.error('Error during metadata sync for %s: %s', library_name, exc, exc_info=True)
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.error,
                sync_stage=SyncStage.idle,
                error=str(exc),
            )
            raise
        finally:
            self._last_sync_completed_at[library_name] = time.monotonic()

    async def _sync_local_library(self, library_name: str, *, force_full: bool = False) -> None:
        """Perform local filesystem scan, EXIF metadata extraction, and indexing for a library."""
        current_state = self._metadata_store.get_sync_state(library_name)
        has_synced = self._metadata_store.has_synced_assets([library_name])
        last_sync_at = current_state.get('last_sync_at')

        is_delta = (not force_full) and has_synced and bool(last_sync_at)
        sync_mode = SyncMode.delta if is_delta else SyncMode.full
        pruned_count = 0

        logger.info('Starting %s metadata sync for local library: %s', sync_mode.value, library_name)
        sync_start = time.monotonic()
        self._metadata_store.set_sync_state(
            library_name,
            status=SyncStatus.syncing,
            sync_mode=sync_mode,
            sync_stage=SyncStage.checking_updates if is_delta else SyncStage.scanning_assets,
            error=None,
            synced_assets=0,
            total_assets=0,
        )

        try:
            self._sync_warnings.pop(library_name, None)
            await self._provider.validate_access(library_name)

            cached_mtimes: dict[str, str] = {}
            if is_delta:
                cached_mtimes = await asyncio.to_thread(self._metadata_store.get_asset_mtimes, library_name)

            asset_dicts, albums_data, asset_albums, all_seen_ids = await asyncio.to_thread(
                self._provider.scan_library_files,
                library_name,
                cached_mtimes,
                is_delta=is_delta,
            )

            # 1. Upsert & prune albums (scan_library_files returns complete album list in both modes)
            if albums_data:
                await asyncio.to_thread(self._metadata_store.upsert_albums, library_name, albums_data)
            known_album_ids = {a['id'] for a in albums_data}
            await asyncio.to_thread(self._metadata_store.prune_missing_albums, library_name, known_album_ids)

            # 2. Upsert assets in batches
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.syncing,
                sync_mode=sync_mode,
                sync_stage=SyncStage.indexing_assets,
                synced_assets=len(asset_dicts),
                total_assets=len(all_seen_ids),
            )

            chunk_size = 500
            album_links_by_aid: dict[str, list[tuple[str, str]]] = {}
            for aid, alb_id in asset_albums:
                album_links_by_aid.setdefault(aid, []).append((aid, alb_id))

            for i in range(0, len(asset_dicts), chunk_size):
                chunk = asset_dicts[i : i + chunk_size]
                chunk_albums = [link for a in chunk for link in album_links_by_aid.get(a['id'], [])]
                await asyncio.to_thread(
                    self._metadata_store.upsert_assets_batch,
                    library_name,
                    chunk,
                    [],
                    chunk_albums,
                    [],
                )

            # 3. Prune deleted assets in full sync
            if not is_delta:
                self._metadata_store.set_sync_state(
                    library_name,
                    status=SyncStatus.syncing,
                    sync_mode=sync_mode,
                    sync_stage=SyncStage.pruning,
                )
                pruned_count = await asyncio.to_thread(
                    self._metadata_store.prune_missing_assets,
                    library_name,
                    all_seen_ids,
                )
                if pruned_count > 0:
                    logger.info('Pruned %d deleted asset(s) from local library %s', pruned_count, library_name)

            # 4. Finalize sync
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.syncing,
                sync_mode=sync_mode,
                sync_stage=SyncStage.finalizing,
            )
            now_iso = datetime.now(UTC).isoformat()
            duration_sec = round(time.monotonic() - sync_start, 2)
            db_total = await asyncio.to_thread(self._metadata_store.count_library_assets, library_name)
            last_full_at = now_iso if not is_delta else current_state.get('last_full_sync_at')

            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.idle,
                sync_stage=SyncStage.idle,
                last_sync_at=now_iso,
                last_full_sync_at=last_full_at,
                last_immich_updated_at=now_iso,
                sync_mode=sync_mode,
                last_sync_duration_seconds=duration_sec,
                synced_assets=db_total,
                total_assets=db_total,
                error=None,
            )
            self._last_sync_summaries[library_name] = {
                'library_name': library_name,
                'sync_mode': sync_mode.value,
                'assets_synced': len(all_seen_ids),
                'total_assets': db_total,
                'duration_seconds': duration_sec,
                'albums_synced': len(albums_data),
                'tags_synced': 0,
                'pruned_assets': pruned_count,
                'completed_at': now_iso,
            }
            logger.info(
                'Successfully finished %s metadata sync for local %s (%d assets in db, %d scanned in %.2fs)',
                sync_mode.value,
                library_name,
                db_total,
                len(all_seen_ids),
                duration_sec,
            )

            await asyncio.to_thread(self._checkpoint_and_optimize_db)

            if self._on_sync_complete is not None:
                try:
                    self._on_sync_complete(library_name)
                except Exception as cb_exc:
                    logger.warning('on_sync_complete callback failed for library %s: %s', library_name, cb_exc)

        except asyncio.CancelledError:
            logger.warning('Local metadata sync for %s was cancelled', library_name)
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.idle,
                sync_stage=SyncStage.idle,
                error='Sync cancelled',
            )
            raise
        except Exception as exc:
            logger.error('Error during local metadata sync for %s: %s', library_name, exc, exc_info=True)
            self._metadata_store.set_sync_state(
                library_name,
                status=SyncStatus.error,
                sync_stage=SyncStage.idle,
                error=str(exc),
            )
            raise
        finally:
            self._last_sync_completed_at[library_name] = time.monotonic()
