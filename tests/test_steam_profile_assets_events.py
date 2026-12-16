from __future__ import annotations

import urllib.error
from pathlib import Path

import pytest

from core.events.event_system import EventSystem
from core.steam.assets import (
    SteamAssetRecord,
    cache_asset_from_bytes,
    fetch_and_cache_asset,
    fetch_steam_achievement_icon,
    fetch_steam_avatar,
    fetch_steam_app_artwork,
    fetch_steam_app_header,
    find_cached_steam_app_artwork,
    prune_asset_cache,
    steam_app_artwork_variant_order,
)
from core.steam.events import STEAM_DATA_READY_EVENT, publish_steam_data_ready
from core.steam.mock_backend import SteamFixtureBackend
from core.steam.models import SteamResult, SteamResultStatus, SteamSourceId
from core.steam.profile_state import (
    SteamProfilePolicyState,
    read_profile_state,
    write_profile_state,
)


def test_profile_state_roundtrip_and_corrupt_quarantine(tmp_path: Path) -> None:
    path = tmp_path / "profile_state.json"
    state = SteamProfilePolicyState(
        rotations={"achievement_pulse": {"appid": 730}},
        cooldowns={"friend_pulse": 123.5},
        dismissals={"abandonment_issues": ["730"]},
        updated_at=456.0,
    )

    write_profile_state(path, state)
    read = read_profile_state(path)

    assert read.rotations == {"achievement_pulse": {"appid": 730}}
    assert read.cooldowns == {"friend_pulse": 123.5}
    assert read.dismissals == {"abandonment_issues": ["730"]}

    path.write_text("{broken", encoding="utf-8")
    recovered = read_profile_state(path)
    assert recovered == SteamProfilePolicyState()
    assert (tmp_path / "profile_state.json.corrupt").exists()


def test_asset_cache_rejects_bad_host_and_bad_image_signature(tmp_path: Path) -> None:
    bad_host = cache_asset_from_bytes(
        cache_dir=tmp_path,
        url="https://example.com/not-steam.png",
        data=b"\x89PNG\r\n\x1a\npayload",
    )
    bad_signature = cache_asset_from_bytes(
        cache_dir=tmp_path,
        url="https://cdn.akamai.steamstatic.com/steam/apps/730/header.jpg",
        data=b"not an image",
    )
    bad_scheme = cache_asset_from_bytes(
        cache_dir=tmp_path,
        url="http://cdn.akamai.steamstatic.com/steam/apps/730/header.jpg",
        data=b"\xff\xd8\xffnot-https",
    )

    assert isinstance(bad_host, SteamResult)
    assert bad_host.status == SteamResultStatus.ASSET_INVALID
    assert isinstance(bad_signature, SteamResult)
    assert bad_signature.status == SteamResultStatus.ASSET_INVALID
    assert isinstance(bad_scheme, SteamResult)
    assert bad_scheme.status == SteamResultStatus.ASSET_INVALID


def test_asset_cache_writes_valid_image_with_injected_fetcher_and_prunes(
    tmp_path: Path,
) -> None:
    url = "https://cdn.akamai.steamstatic.com/steam/apps/730/header.jpg"
    asset = fetch_and_cache_asset(
        cache_dir=tmp_path,
        url=url,
        fetcher=lambda requested: b"\xff\xd8\xfffake-jpeg",
    )

    assert isinstance(asset, SteamAssetRecord)
    assert asset.path.exists()
    assert asset.image_kind == "jpg"

    for idx in range(3):
        (tmp_path / f"{idx:024x}.png").write_bytes(b"\x89PNG\r\n\x1a\nx")
    removed = prune_asset_cache(tmp_path, max_files=2)
    assert removed >= 2


def test_steam_app_header_reuses_the_validated_cached_file(tmp_path: Path) -> None:
    calls: list[str] = []

    first = fetch_steam_app_header(
        cache_dir=tmp_path,
        appid=1086940,
        fetcher=lambda url: calls.append(url) or b"\xff\xd8\xfffake-jpeg",
    )
    second = fetch_steam_app_header(
        cache_dir=tmp_path,
        appid=1086940,
        fetcher=lambda url: calls.append(url) or b"\xff\xd8\xffshould-not-fetch",
    )

    assert isinstance(first, SteamAssetRecord)
    assert isinstance(second, SteamAssetRecord)
    assert first.path == second.path
    assert calls == ["https://cdn.akamai.steamstatic.com/steam/apps/1086940/header.jpg"]


@pytest.mark.parametrize("artwork_shape", ("square", "portrait"))
def test_compact_steam_artwork_uses_the_portrait_library_capsule(
    tmp_path: Path,
    artwork_shape: str,
) -> None:
    calls: list[str] = []

    asset = fetch_steam_app_artwork(
        cache_dir=tmp_path,
        appid=1086940,
        artwork_shape=artwork_shape,
        fetcher=lambda url: calls.append(url) or b"\xff\xd8\xfffake-jpeg",
    )

    assert isinstance(asset, SteamAssetRecord)
    assert calls == [
        "https://cdn.akamai.steamstatic.com/steam/apps/1086940/library_600x900.jpg"
    ]


def test_steam_app_artwork_variant_order_is_bounded_and_shape_aware() -> None:
    assert steam_app_artwork_variant_order("square") == ("square", "wide")
    assert steam_app_artwork_variant_order("portrait") == ("portrait", "wide")
    assert steam_app_artwork_variant_order("wide") == ("wide", "portrait")


def test_missing_steam_artwork_is_classified_as_not_found(tmp_path: Path) -> None:
    def _missing(url: str) -> bytes:
        raise urllib.error.HTTPError(url, 404, "Not Found", None, None)

    result = fetch_steam_app_artwork(
        cache_dir=tmp_path,
        appid=424242,
        artwork_shape="square",
        fetcher=_missing,
    )

    assert isinstance(result, SteamResult)
    assert result.status == SteamResultStatus.NOT_FOUND
    assert result.http_status == 404


@pytest.mark.parametrize("artwork_shape,asset_key", [("portrait", "library_capsule"), ("wide", "library_hero")])
def test_new_app_artwork_falls_back_to_the_hashed_store_asset_under_the_canonical_key(
    tmp_path: Path, artwork_shape: str, asset_key: str,
) -> None:
    # Newer apps 404 at every legacy CDN path; the Store item API names the
    # hashed asset, which then caches where cache-first lookups already look.
    import json

    hashed = "b3622e7f61da3bc81b39e9f7714820af26e22e54/" + asset_key + ".jpg"
    calls: list[str] = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        if "/store_item_assets/" not in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return b"\xff\xd8\xfffake-jpeg"

    def store_items(appid: int) -> bytes:
        return json.dumps({"response": {"store_items": [{"appid": appid, "assets": {
            asset_key: hashed, "header": "../../escape.jpg"}}]}}).encode()

    asset = fetch_steam_app_artwork(cache_dir=tmp_path, appid=3985950, artwork_shape=artwork_shape,
                                    fetcher=fetch, store_items_fetcher=store_items)
    assert isinstance(asset, SteamAssetRecord)
    assert calls[-1] == ("https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/3985950/" + hashed)
    assert not any("escape" in url for url in calls)
    assert find_cached_steam_app_artwork(cache_dir=tmp_path, appid=3985950, artwork_shape=artwork_shape) == asset.path


def test_achievement_icon_accepts_schema_host_and_reuses_cache(tmp_path: Path) -> None:
    calls: list[str] = []
    url = (
        "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/"
        "1086940/achievement.jpg"
    )

    first = fetch_steam_achievement_icon(
        cache_dir=tmp_path,
        url=url,
        fetcher=lambda requested: calls.append(requested) or b"\xff\xd8\xfficon",
    )
    second = fetch_steam_achievement_icon(
        cache_dir=tmp_path,
        url=url,
        fetcher=lambda requested: calls.append(requested) or b"\xff\xd8\xffunused",
    )
    rejected = fetch_steam_achievement_icon(
        cache_dir=tmp_path,
        url="http://steamcdn-a.akamaihd.net/not-https.jpg",
        fetcher=lambda requested: b"\xff\xd8\xffunsafe",
    )

    assert isinstance(first, SteamAssetRecord)
    assert isinstance(second, SteamAssetRecord)
    assert first.path == second.path
    assert calls == [url]
    assert isinstance(rejected, SteamResult)
    assert rejected.status == SteamResultStatus.ASSET_INVALID


def test_avatar_helper_is_allowlisted_and_reuses_local_cache(tmp_path: Path) -> None:
    url = "https://avatars.steamstatic.com/opaque-avatar.jpg"
    calls: list[str] = []
    first = fetch_steam_avatar(
        cache_dir=tmp_path,
        url=url,
        fetcher=lambda requested: calls.append(requested) or b"\xff\xd8\xffavatar",
    )
    second = fetch_steam_avatar(
        cache_dir=tmp_path,
        url=url,
        fetcher=lambda requested: calls.append(requested) or b"\xff\xd8\xffunused",
    )
    rejected = fetch_steam_avatar(
        cache_dir=tmp_path,
        url="https://example.com/avatar.jpg",
        fetcher=lambda _requested: b"\xff\xd8\xffunsafe",
    )
    assert isinstance(first, SteamAssetRecord)
    assert isinstance(second, SteamAssetRecord)
    assert first.path == second.path
    assert calls == [url]
    assert isinstance(rejected, SteamResult)
    assert rejected.status == SteamResultStatus.ASSET_INVALID


def test_fixture_backend_reads_checked_in_payload_without_network() -> None:
    fixture = Path("tests/fixtures/steam/recently_played.json")
    backend = SteamFixtureBackend({SteamSourceId.RECENTLY_PLAYED: fixture})

    result = backend.fetch(SteamSourceId.RECENTLY_PLAYED)

    assert result.status == SteamResultStatus.SUCCESS
    assert result.payload is not None
    assert result.payload["response"]["games"][0]["appid"] == 730
    assert backend.requests == [SteamSourceId.RECENTLY_PLAYED]


def test_steam_data_ready_event_uses_non_secret_payload() -> None:
    events = EventSystem()
    received = []
    events.subscribe(STEAM_DATA_READY_EVENT, lambda event: received.append(event.data))

    publish_steam_data_ready(
        events,
        source_id=SteamSourceId.APP_NEWS,
        profile_key="profile_opaque",
        cache_key="steam_progress_news_730",
        result=SteamResult(
            status=SteamResultStatus.SUCCESS,
            source_id=SteamSourceId.APP_NEWS,
            payload={"secret_should_not_publish": "payload is intentionally omitted"},
            attempted_sources=(SteamSourceId.APP_NEWS,),
            from_cache=True,
        ),
    )

    assert received == [
        {
            "source_id": "app_news",
            "profile_key": "profile_opaque",
            "cache_key": "steam_progress_news_730",
            "status": "success",
            "from_cache": True,
            "attempted_sources": ["app_news"],
        }
    ]


def test_wide_steam_artwork_prefers_hero_and_uses_one_bounded_header_fallback(tmp_path: Path) -> None:
    requests: list[str] = []
    def _source(url: str) -> bytes:
        requests.append(url)
        if url.endswith("library_hero.jpg"):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        assert url.endswith("header.jpg")
        return b"\xff\xd8\xffheader-jpeg"

    first = fetch_steam_app_artwork(
        cache_dir=tmp_path, appid=730, artwork_shape="wide", fetcher=_source,
    )
    assert isinstance(first, SteamAssetRecord)
    assert len(requests) == 2
    assert requests[0].endswith("/library_hero.jpg")
    assert requests[1].endswith("/header.jpg")
    second = fetch_steam_app_artwork(
        cache_dir=tmp_path, appid=730, artwork_shape="wide",
        fetcher=lambda _url: pytest.fail("repeated fetch instead of cached header"),
    )
    assert isinstance(second, SteamAssetRecord) and second.path == first.path


def test_wide_steam_artwork_cached_hero_requires_no_fallback(tmp_path: Path) -> None:
    urls: list[str] = []
    record = fetch_steam_app_artwork(
        cache_dir=tmp_path, appid=730, artwork_shape="wide",
        fetcher=lambda url: urls.append(url) or b"\xff\xd8\xffhero-jpeg",
    )
    assert isinstance(record, SteamAssetRecord)
    assert len(urls) == 1 and urls[0].endswith("/library_hero.jpg")


# ---------------------------------------------------------------- an achievement icon Steam's old path has lost (C11)
_ICON = "2054970/f73a45653008d60e1e0fa7b788882512c4ffb246.jpg"
_SCHEMA_ICON_URL = f"https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/{_ICON}"
_SHARED_ICON_URL = f"https://shared.akamai.steamstatic.com/community_assets/images/apps/{_ICON}"


def _icon_host(answers, asked):
    """A fetcher answering each URL with its bytes or an HTTP status."""
    import urllib.error

    def fetch(url):
        asked.append(url)
        answer = answers[url]
        if isinstance(answer, int):
            raise urllib.error.HTTPError(url, answer, "status", None, None)
        return answer

    return fetch


def test_an_icon_the_schemas_url_lost_comes_from_the_shared_host_once(tmp_path):
    asked = []
    fetch = _icon_host({_SCHEMA_ICON_URL: 404, _SHARED_ICON_URL: b"\xff\xd8\xff icon"}, asked)
    first = fetch_steam_achievement_icon(cache_dir=tmp_path, url=_SCHEMA_ICON_URL, fetcher=fetch)
    again = fetch_steam_achievement_icon(cache_dir=tmp_path, url=_SCHEMA_ICON_URL, fetcher=fetch)
    assert first.path == again.path and first.path.read_bytes() == b"\xff\xd8\xff icon"
    assert asked == [_SCHEMA_ICON_URL, _SHARED_ICON_URL]


def test_an_icon_neither_host_has_is_asked_for_once_in_six_hours(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from core.steam import assets

    now, asked = [1000.0], []
    monkeypatch.setattr(assets, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(assets, "_ARTWORK_MISSES", {})
    fetch = _icon_host({_SCHEMA_ICON_URL: 404, _SHARED_ICON_URL: 404}, asked)
    for _ in range(19):
        result = fetch_steam_achievement_icon(cache_dir=tmp_path, url=_SCHEMA_ICON_URL, fetcher=fetch)
        assert result.http_status == 404
        now[0] += 60.0
    assert asked == [_SCHEMA_ICON_URL, _SHARED_ICON_URL]
    now[0] += 6 * 3600.0
    fetch_steam_achievement_icon(cache_dir=tmp_path, url=_SCHEMA_ICON_URL, fetcher=fetch)
    assert len(asked) == 4


def test_a_shared_host_in_trouble_is_no_miss(tmp_path, monkeypatch):
    from core.steam import assets

    monkeypatch.setattr(assets, "_ARTWORK_MISSES", {})
    asked = []
    for trouble in ({_SCHEMA_ICON_URL: 404, _SHARED_ICON_URL: 503}, {_SCHEMA_ICON_URL: 503, _SHARED_ICON_URL: 404}):
        fetch_steam_achievement_icon(cache_dir=tmp_path, url=_SCHEMA_ICON_URL, fetcher=_icon_host(trouble, asked))
    assert asked == [_SCHEMA_ICON_URL, _SHARED_ICON_URL, _SCHEMA_ICON_URL]      # the second never reached it
    assert assets._ARTWORK_MISSES == {}
