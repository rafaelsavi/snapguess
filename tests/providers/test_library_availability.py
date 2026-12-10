"""Regression tests for runtime library availability tracking and recovery."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.providers.availability import LibraryAvailability
from src.providers.base import ProviderError
from tests.conftest import FakeImmichClient, build_client


class FlakyProvider(FakeImmichClient):
    """Fake provider whose libraries can be toggled between reachable and unreachable."""

    def __init__(self, libraries: list[str], down: set[str] | None = None) -> None:
        super().__init__()
        self._libraries = libraries
        self.down: set[str] = set(down or ())
        self.validate_calls: list[str] = []

    def list_libraries(self) -> list[str]:
        return list(self._libraries)

    async def validate_access(self, library_name: str) -> None:
        self.validate_calls.append(library_name)
        if library_name in self.down:
            raise ProviderError(f'Network error connecting to {library_name}')


@pytest.mark.asyncio
async def test_first_refresh_validates_all_libraries() -> None:
    provider = FlakyProvider(['alpha', 'beta'], down={'beta'})
    availability = LibraryAvailability(provider)
    assert availability.available is None

    recovered = await availability.refresh()

    assert recovered == ['alpha']
    assert availability.available == ['alpha']
    assert set(availability.unavailable) == {'beta'}
    assert 'beta' in availability.describe_unavailable()


@pytest.mark.asyncio
async def test_unavailable_library_recovers_on_later_refresh() -> None:
    provider = FlakyProvider(['alpha', 'beta'], down={'alpha', 'beta'})
    availability = LibraryAvailability(provider, retry_interval_seconds=0.0)
    await availability.refresh()
    assert availability.available == []

    provider.down.clear()
    provider.validate_calls.clear()
    recovered = await availability.refresh()

    assert recovered == ['alpha', 'beta']
    assert availability.available == ['alpha', 'beta']
    assert availability.unavailable == {}
    assert provider.validate_calls == ['alpha', 'beta']


@pytest.mark.asyncio
async def test_refresh_is_throttled_unless_forced() -> None:
    provider = FlakyProvider(['alpha', 'beta'], down={'beta'})
    availability = LibraryAvailability(provider, retry_interval_seconds=3600.0)
    await availability.refresh()
    provider.validate_calls.clear()

    assert await availability.refresh() == []
    assert provider.validate_calls == []

    provider.down.clear()
    assert await availability.refresh(force=True) == ['beta']
    # Only the previously unavailable library is re-validated
    assert provider.validate_calls == ['beta']
    assert availability.available == ['alpha', 'beta']


@pytest.mark.asyncio
async def test_no_revalidation_when_everything_is_available() -> None:
    provider = FlakyProvider(['alpha'])
    availability = LibraryAvailability(provider, retry_interval_seconds=0.0)
    await availability.refresh()
    provider.validate_calls.clear()

    assert await availability.refresh(force=True) == []
    assert provider.validate_calls == []


def test_libraries_endpoint_recovers_after_startup_outage(tmp_path: Path) -> None:
    provider = FlakyProvider(['family'], down={'family'})
    with build_client(tmp_path, provider) as client:
        res = client.get('/api/libraries')
        assert res.status_code == 200
        body = res.json()
        assert body['libraries'] == []
        assert 'family' in body['unavailable']

        # Server comes back: a manual sync forces a re-check and the library reappears
        provider.down.clear()
        res_sync = client.post('/api/sync')
        assert res_sync.status_code == 200
        assert res_sync.json()['libraries'] == ['family']

        res = client.get('/api/libraries')
        assert res.json() == {'libraries': ['family'], 'unavailable': {}}


def test_sync_reports_error_when_no_library_is_reachable(tmp_path: Path) -> None:
    provider = FlakyProvider(['family'], down={'family'})
    with build_client(tmp_path, provider) as client:
        res = client.post('/api/sync')
        assert res.status_code == 503
        detail = res.json()['detail']
        assert 'No photo library is reachable' in detail
        assert 'family' in detail
