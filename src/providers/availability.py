"""Runtime tracking of which configured photo libraries are reachable, with automatic recovery."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from src.app_logging import get_logger
from src.providers.base import BasePhotoProvider, ProviderError

logger = get_logger('server')

DEFAULT_RETRY_INTERVAL_SECONDS = 30.0


class LibraryAvailability:
    """Validate provider libraries and periodically re-check the ones that failed.

    Libraries that fail validation (e.g. the photo server was still booting or briefly offline)
    are retried on later refreshes instead of staying hidden until the application restarts.
    """

    def __init__(
        self,
        provider: BasePhotoProvider,
        retry_interval_seconds: float = DEFAULT_RETRY_INTERVAL_SECONDS,
    ) -> None:
        self._provider = provider
        self._retry_interval = retry_interval_seconds
        self._available: list[str] | None = None
        self._unavailable: dict[str, str] = {}
        self._last_attempt: float | None = None
        self._lock = asyncio.Lock()

    @property
    def provider(self) -> BasePhotoProvider:
        """Photo provider whose libraries are tracked."""
        return self._provider

    @property
    def available(self) -> list[str] | None:
        """Validated library names, or None if validation has not run yet."""
        return None if self._available is None else list(self._available)

    @property
    def unavailable(self) -> dict[str, str]:
        """Mapping of unreachable library names to their last validation error."""
        return dict(self._unavailable)

    def _needs_refresh(self, force: bool) -> bool:
        if self._available is None:
            return True
        if not self._unavailable:
            return False
        if force or self._last_attempt is None:
            return True
        return time.monotonic() - self._last_attempt >= self._retry_interval

    async def refresh(self, *, force: bool = False) -> list[str]:
        """Validate pending libraries and return the names that became available during this call.

        On the first call every configured library is validated. Afterwards only unavailable
        libraries are re-checked, throttled to the retry interval unless ``force`` is set.
        """
        if not self._needs_refresh(force):
            return []

        async with self._lock:
            if not self._needs_refresh(force):
                return []

            first_run = self._available is None
            configured = self._provider.list_libraries()
            candidates = configured if first_run else [name for name in configured if name in self._unavailable]
            available = [] if first_run else [name for name in (self._available or []) if name in configured]
            unavailable: dict[str, str] = {}
            recovered: list[str] = []

            async def _check_library(library_name: str) -> tuple[str, str | None]:
                try:
                    await self._provider.validate_access(library_name)
                except ProviderError as exc:
                    return library_name, str(exc)
                return library_name, None

            results = await asyncio.gather(*(_check_library(name) for name in candidates))
            for library_name, error in results:
                if error is not None:
                    unavailable[library_name] = error
                    logger.warning('⚠️ Library %r is unavailable and was hidden from setup: %s', library_name, error)
                    continue
                available.append(library_name)
                recovered.append(library_name)
                if first_run:
                    logger.info(
                        '✅ Library %r validated successfully with %s provider',
                        library_name,
                        self._provider.provider_id,
                    )
                else:
                    logger.info('✅ Library %r is reachable again and is now available', library_name)

            order = {name: idx for idx, name in enumerate(configured)}
            self._available = sorted(set(available), key=lambda name: order.get(name, len(order)))
            self._unavailable = unavailable
            self._last_attempt = time.monotonic()
            return recovered

    def describe_unavailable(self) -> str:
        """Human-readable summary of unreachable libraries and their errors."""
        return '; '.join(f'{name}: {error}' for name, error in sorted(self._unavailable.items()))


def ensure_library_availability(state: Any) -> LibraryAvailability:
    """Return the app-wide tracker bound to the current ``state.photo_provider``, creating it if needed."""
    provider: BasePhotoProvider = state.photo_provider
    availability: LibraryAvailability | None = getattr(state, 'library_availability', None)
    if availability is None or availability.provider is not provider:
        availability = LibraryAvailability(provider)
        state.library_availability = availability
    return availability
