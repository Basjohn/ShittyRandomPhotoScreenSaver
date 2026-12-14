"""A complete Steam artwork miss is asked once, not on every retry (14 Dec log, Soak_Followups 7f item 1).

Achievement Pulse asked for one game's missing portrait (a CDN 404, then a Store lookup without that shape) five times
in three minutes, once per backoff retry and activation.
"""

from __future__ import annotations

import json
import urllib.error

from core.steam import assets
from core.steam.assets import SteamAssetRecord, fetch_steam_app_artwork
from core.steam.models import SteamResultStatus


class _Counted:
    def __init__(self):
        self.assets: list[str] = []
        self.store: list[int] = []

    def fetch(self, url: str) -> bytes:
        self.assets.append(url)
        raise urllib.error.HTTPError(url, 404, "Not Found", None, None)

    def store_without_the_shape(self, appid: int) -> bytes:
        self.store.append(appid)
        return json.dumps({"response": {"store_items": [{"assets": {}}]}}).encode()

    def store_unreachable(self, appid: int) -> bytes:
        self.store.append(appid)
        raise OSError("offline")


def _fetch(cache_dir, calls, store, shape="portrait"):
    return fetch_steam_app_artwork(
        cache_dir=cache_dir, appid=4242, artwork_shape=shape, fetcher=calls.fetch, store_items_fetcher=store,
    )


def test_a_complete_miss_is_answered_from_memory_until_its_retry_time(tmp_path, monkeypatch):
    calls = _Counted()
    first = _fetch(tmp_path, calls, calls.store_without_the_shape)
    assert first.status is SteamResultStatus.NOT_FOUND
    assert (len(calls.assets), len(calls.store)) == (1, 1)

    again = _fetch(tmp_path, calls, calls.store_without_the_shape)
    assert again.status is SteamResultStatus.NOT_FOUND
    assert (len(calls.assets), len(calls.store)) == (1, 1), "a remembered miss asks neither the CDN nor the Store"

    monkeypatch.setattr(assets, "_ARTWORK_MISS_RETRY_S", 0.0)
    _fetch(tmp_path, calls, calls.store_without_the_shape)
    assert (len(calls.assets), len(calls.store)) == (2, 2), "past its retry time the miss is asked again"


def test_a_wide_miss_includes_the_header_and_is_remembered(tmp_path):
    calls = _Counted()
    _fetch(tmp_path, calls, calls.store_without_the_shape, shape="wide")
    assert len(calls.assets) == 2  # the hero, then the header
    _fetch(tmp_path, calls, calls.store_without_the_shape, shape="wide")
    assert (len(calls.assets), len(calls.store)) == (2, 1)


def test_a_store_network_error_is_never_remembered(tmp_path):
    calls = _Counted()
    _fetch(tmp_path, calls, calls.store_unreachable)
    _fetch(tmp_path, calls, calls.store_unreachable)
    assert (len(calls.assets), len(calls.store)) == (2, 2)


def test_a_cdn_network_error_is_never_remembered(tmp_path):
    calls = _Counted()

    def _offline(url):
        calls.assets.append(url)
        raise OSError("offline")

    for _ in range(2):
        fetch_steam_app_artwork(
            cache_dir=tmp_path, appid=4242, artwork_shape="portrait", fetcher=_offline,
            store_items_fetcher=calls.store_without_the_shape,
        )
    assert len(calls.assets) == 2


def test_a_wide_miss_with_the_header_unreachable_is_never_remembered(tmp_path):
    calls = _Counted()

    def _hero_missing_header_offline(url):
        calls.assets.append(url)
        if url.endswith("library_hero.jpg"):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        raise OSError("offline")

    for _ in range(2):
        fetch_steam_app_artwork(
            cache_dir=tmp_path, appid=4242, artwork_shape="wide", fetcher=_hero_missing_header_offline,
            store_items_fetcher=calls.store_without_the_shape,
        )
    assert len(calls.assets) == 4


def test_each_cache_remembers_its_own_misses(tmp_path):
    calls = _Counted()
    _fetch(tmp_path / "a", calls, calls.store_without_the_shape)
    _fetch(tmp_path / "b", calls, calls.store_without_the_shape)
    assert len(calls.assets) == 2


def test_a_found_asset_is_unaffected(tmp_path):
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
           + b"\x90wS\xde" + b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
           + b"\x00\x00\x00\x00IEND\xaeB`\x82")
    result = fetch_steam_app_artwork(
        cache_dir=tmp_path, appid=4242, artwork_shape="portrait", fetcher=lambda url: png,
        store_items_fetcher=lambda appid: b"{}",
    )
    assert isinstance(result, SteamAssetRecord)
