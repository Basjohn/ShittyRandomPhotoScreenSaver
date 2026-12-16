"""Safe Steam asset cache helpers for retained card artwork and avatars."""

from __future__ import annotations

import hashlib
import math
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from core.logging.logger import get_logger
from core.steam.models import SteamResult, SteamResultStatus

logger = get_logger(__name__)

MAX_STEAM_ASSET_BYTES = 2_000_000
# Per-profile asset directory: 256 local images AND a 384 MiB budget.
# Pruning happens on successful worker writes, never on cache reads or paint.
MAX_STEAM_CACHE_FILES = 256
MAX_STEAM_CACHE_BYTES = 384 * 1024 * 1024
_asset_write_lock = threading.RLock()
STEAM_ASSET_ALLOWED_HOSTS = (
    "cdn.akamai.steamstatic.com",
    "avatars.steamstatic.com",
    "shared.akamai.steamstatic.com",
    "steamcdn-a.akamaihd.net",
)
_ALLOWED_SUFFIX_BY_KIND = {
    "png": b"\x89PNG\r\n\x1a\n",
    "jpg": b"\xff\xd8\xff",
    "jpeg": b"\xff\xd8\xff",
    "webp": b"RIFF",
}
_STEAM_APP_ARTWORK_URLS = {
    "wide": "https://cdn.akamai.steamstatic.com/steam/apps/{appid}/library_hero.jpg",
    "square": "https://cdn.akamai.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
    "portrait": "https://cdn.akamai.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
}
# Newer apps publish artwork only at hashed Store paths (the legacy URLs above
# 404); the public Store item API names them. Its assets, in preference order.
_STORE_ITEMS_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
_STORE_ITEM_ASSET_KEYS = {
    "wide": ("library_hero", "header"),
    "square": ("library_capsule",),
    "portrait": ("library_capsule",),
}
# The schema names every achievement icon at the old community path, which has lost some of them (16 Dec: 2 of 5 games
# tried); Steam's shared host serves the same file by the same app id and hash, and had all five.
_ACHIEVEMENT_ICON_PATH = re.compile(r"/steamcommunity/public/images/apps/(\d{1,10}/[0-9a-f]{40}\.jpg)")
_SHARED_ACHIEVEMENT_ICON_URL = "https://shared.akamai.steamstatic.com/community_assets/images/apps/{icon}"
_STORE_ITEM_ASSET_FILE = re.compile(r"(?:[0-9a-f]{40}/)?[A-Za-z0-9_]+\.(?:jpg|png)")
MAX_STORE_ITEMS_BYTES = 64_000


@dataclass(frozen=True)
class SteamAssetRecord:
    """Cached asset reference safe for future paint code."""

    url_fingerprint: str
    path: Path
    bytes_written: int
    image_kind: str


def find_cached_asset(cache_dir: Path, url: str) -> Path | None:
    """Return a validated asset-cache entry by URL fingerprint without network IO."""
    fingerprint = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    for suffix in _ALLOWED_SUFFIX_BY_KIND:
        candidate = cache_dir / f"{fingerprint}.{suffix}"
        try:
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate
        except OSError:  # A concurrent background prune may have retired it.
            continue
    return None


def _normalize_steam_app_artwork_shape(artwork_shape: str) -> str:
    shape = str(artwork_shape or "").strip().lower()
    if shape not in _STEAM_APP_ARTWORK_URLS:
        shape = "wide"
    return shape


def steam_app_artwork_url(appid: int, artwork_shape: str) -> str:
    """Return the allowlisted public artwork URL for one Steam app."""

    safe_appid = max(1, int(appid))
    shape = _normalize_steam_app_artwork_shape(artwork_shape)
    return _STEAM_APP_ARTWORK_URLS[shape].format(appid=safe_appid)


def steam_app_artwork_variant_order(artwork_shape: str) -> tuple[str, str]:
    """Return the requested app-art variant followed by one bounded fallback."""

    primary = _normalize_steam_app_artwork_shape(artwork_shape)
    fallback = "wide" if primary != "wide" else "portrait"
    return primary, fallback


# A complete artwork miss (the CDN's 404, the wide header's 404, and a Store answer without the shape) is remembered
# per cache and URL for this long, so a provider's retries and each activation stop asking again (14 Dec log: one
# portrait 404 and its Store lookup five times in three minutes, with Achievement Pulse's backoff retries). A network
# error is never remembered.
_ARTWORK_MISS_RETRY_S = 6 * 3600.0
_ARTWORK_MISSES: dict[tuple[str, str], float] = {}
_ARTWORK_MISSES_LOCK = threading.Lock()


def _artwork_miss_remembered(cache_dir: Path, url: str) -> bool:
    key = (str(cache_dir), url)
    with _ARTWORK_MISSES_LOCK:
        missed_at = _ARTWORK_MISSES.get(key)
        if missed_at is None:
            return False
        if time.monotonic() - missed_at < _ARTWORK_MISS_RETRY_S:
            return True
        del _ARTWORK_MISSES[key]
        return False


def _remember_artwork_miss(cache_dir: Path, url: str) -> None:
    with _ARTWORK_MISSES_LOCK:
        _ARTWORK_MISSES[(str(cache_dir), url)] = time.monotonic()


def _steam_wide_header_fallback_url(appid: int) -> str:
    return f"https://cdn.akamai.steamstatic.com/steam/apps/{max(1, int(appid))}/header.jpg"


def find_cached_steam_app_artwork(
    *,
    cache_dir: Path,
    appid: int,
    artwork_shape: str,
) -> Path | None:
    """Return cached app artwork without allowing a rotation to cause network IO."""

    primary = find_cached_asset(cache_dir, steam_app_artwork_url(appid, artwork_shape))
    if primary is not None:
        return primary
    if _normalize_steam_app_artwork_shape(artwork_shape) == "wide":
        # Preserve existing header caches; editing artwork never initiates an
        # upgrade fetch or invalidates established cache-first runtime policy.
        return find_cached_asset(cache_dir, _steam_wide_header_fallback_url(appid))
    return None


def fetch_steam_app_header(
    *,
    cache_dir: Path,
    appid: int,
    fetcher: Callable[[str], bytes] | None = None,
) -> SteamAssetRecord | SteamResult:
    """Load or cache the selected app's public Steam header image."""

    url = _steam_wide_header_fallback_url(appid)
    cached = find_cached_asset(cache_dir, url)
    if cached is not None:
        return SteamAssetRecord(
            url_fingerprint=hashlib.sha256(url.encode("utf-8")).hexdigest()[:24],
            path=cached, bytes_written=cached.stat().st_size,
            image_kind=cached.suffix.lstrip("."),
        )
    return fetch_and_cache_asset(
        cache_dir=cache_dir, url=url,
        fetcher=fetcher or _default_fetch_asset,
    )


def fetch_steam_app_artwork(
    *,
    cache_dir: Path,
    appid: int,
    artwork_shape: str,
    fetcher: Callable[[str], bytes] | None = None,
    store_items_fetcher: Callable[[int], bytes] | None = None,
) -> SteamAssetRecord | SteamResult:
    """Load the public header or portrait library capsule for one app.

    An injected ``fetcher`` alone never reaches the Store item API (tests stay
    offline); production and ``store_items_fetcher`` callers may."""

    url = steam_app_artwork_url(appid, artwork_shape)
    cached = find_cached_steam_app_artwork(
        cache_dir=cache_dir, appid=appid, artwork_shape=artwork_shape,
    )
    if cached is not None:
        cached_url = url
        if _normalize_steam_app_artwork_shape(artwork_shape) == "wide":
            if cached == find_cached_asset(cache_dir, _steam_wide_header_fallback_url(appid)):
                cached_url = _steam_wide_header_fallback_url(appid)
        return SteamAssetRecord(
            url_fingerprint=hashlib.sha256(cached_url.encode("utf-8")).hexdigest()[:24],
            path=cached, bytes_written=cached.stat().st_size,
            image_kind=cached.suffix.lstrip("."),
        )
    if _artwork_miss_remembered(cache_dir, url):
        return SteamResult(status=SteamResultStatus.NOT_FOUND, message="Steam asset was not found.", http_status=404)
    selected_fetcher = fetcher or _default_fetch_asset
    primary = fetch_and_cache_asset(
        cache_dir=cache_dir, url=url, fetcher=selected_fetcher,
    )
    if isinstance(primary, SteamAssetRecord):
        return primary
    header_missing = True
    if _normalize_steam_app_artwork_shape(artwork_shape) == "wide":
        # Hero is not available for every game. One bounded same-shape fallback,
        # never tied to size/Save/drag, keeps older titles working without switching
        # an authored wide panel to portrait.
        fallback = fetch_steam_app_header(
            cache_dir=cache_dir, appid=appid, fetcher=selected_fetcher,
        )
        if isinstance(fallback, SteamAssetRecord):
            return fallback
        header_missing = fallback.status is SteamResultStatus.NOT_FOUND
    if primary.status is not SteamResultStatus.NOT_FOUND or (fetcher is not None and store_items_fetcher is None):
        return primary
    store = _fetch_store_item_artwork(
        cache_dir=cache_dir, appid=appid, artwork_shape=artwork_shape, canonical_url=url,
        fetcher=selected_fetcher, store_items_fetcher=store_items_fetcher or _default_fetch_store_items,
    )
    if isinstance(store, SteamAssetRecord):
        return store
    # Only a CDN 404 reaches the Store, so the miss is complete when the wide header and the Store agree.
    if header_missing and store.status is SteamResultStatus.NOT_FOUND:
        _remember_artwork_miss(cache_dir, url)
    return primary


def _store_item_asset_urls(payload: object, appid: int, artwork_shape: str) -> tuple[str, ...]:
    """Validated hashed CDN URLs for one app's shape, from a Store GetItems payload."""
    try:
        items = payload["response"]["store_items"]  # type: ignore[index]
        item = next(row for row in items if isinstance(row, dict) and row.get("appid") == appid)
        assets = item["assets"]
    except (KeyError, TypeError, StopIteration):
        return ()
    if not isinstance(assets, dict):
        return ()
    urls = []
    for key in _STORE_ITEM_ASSET_KEYS[_normalize_steam_app_artwork_shape(artwork_shape)]:
        name = assets.get(key)
        if isinstance(name, str) and _STORE_ITEM_ASSET_FILE.fullmatch(name):
            urls.append(f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/{name}")
    return tuple(urls)


def _fetch_store_item_artwork(
    *,
    cache_dir: Path,
    appid: int,
    artwork_shape: str,
    canonical_url: str,
    fetcher: Callable[[str], bytes],
    store_items_fetcher: Callable[[int], bytes],
) -> SteamAssetRecord | SteamResult:
    """Fetch the hashed Store asset, cached under the canonical per-app URL so
    every cache-first lookup (rotation, paint) finds it without network IO."""
    import json

    try:
        payload = json.loads(store_items_fetcher(appid).decode("utf-8"))
    except Exception as exc:
        logger.warning("[STEAM] Store item lookup failed appid_hash=%s error=%s",
                       hashlib.sha256(str(appid).encode()).hexdigest()[:12], exc)
        return SteamResult(status=SteamResultStatus.NETWORK_ERROR, message="Steam store item lookup failed.")
    result: SteamAssetRecord | SteamResult = SteamResult(
        status=SteamResultStatus.NOT_FOUND, message="Steam store item has no artwork for this shape.")
    for asset_url in _store_item_asset_urls(payload, appid, artwork_shape):
        try:
            data = fetcher(asset_url)
        except Exception:
            continue
        result = cache_asset_from_bytes(cache_dir=cache_dir, url=canonical_url, data=data)
        if isinstance(result, SteamAssetRecord):
            return result
    return result


def _default_fetch_store_items(appid: int) -> bytes:
    import json
    from urllib.parse import urlencode
    from core.network.http import bounded_urlopen

    query = json.dumps({"ids": [{"appid": int(appid)}],
                        "context": {"language": "english", "country_code": "US"},
                        "data_request": {"include_assets": True}}, separators=(",", ":"))
    request = urllib.request.Request(f"{_STORE_ITEMS_URL}?{urlencode({'input_json': query})}",
                                     headers={"User-Agent": "SRPSS-Steam/0.1"})
    with bounded_urlopen(request, 10.0) as response:
        final = urlparse(response.geturl())
        if final.scheme != "https" or final.hostname != "api.steampowered.com":
            raise ValueError("Steam store item lookup redirected outside the Steam API")
        data = response.read(MAX_STORE_ITEMS_BYTES + 1)
    if len(data) > MAX_STORE_ITEMS_BYTES:
        raise ValueError("Steam store item response exceeded the size limit")
    return data


def abandonment_desaturation_bucket(
    *,
    inactivity_days: int | None,
    enabled: bool,
    maximum_percent: int,
    threshold_days: int,
) -> int:
    """Return a smooth capped 5% artwork-only desaturation bucket."""

    if not enabled or inactivity_days is None:
        return 0
    maximum = max(0, min(100, int(maximum_percent)))
    excess_days = max(0, int(inactivity_days) - max(0, int(threshold_days)))
    if maximum <= 0 or excess_days <= 0:
        return 0
    strength = maximum * (1.0 - math.exp(-excess_days / 240.0))
    return max(0, min(maximum, int(round(strength / 5.0) * 5)))


def prepare_desaturated_steam_artwork(
    *,
    source_path: Path,
    cache_dir: Path,
    desaturation_percent: int,
) -> Path:
    """Prepare one cached artwork transform outside paint and return its path."""

    strength = max(0, min(100, int(desaturation_percent)))
    if strength <= 0:
        return source_path
    source_stat = source_path.stat()
    identity = (
        f"{source_path.name}:{source_stat.st_size}:{source_stat.st_mtime_ns}:"
        f"desaturation:{strength}"
    )
    fingerprint = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    cache_dir.mkdir(parents=True, exist_ok=True)
    output_path = cache_dir / f"{fingerprint}.png"
    if output_path.is_file() and output_path.stat().st_size > 0:
        return output_path

    from PIL import Image, ImageEnhance

    tmp_path = output_path.with_name(f"{output_path.name}.tmp")
    try:
        with Image.open(source_path) as image:
            prepared = ImageEnhance.Color(image.convert("RGBA")).enhance(
                1.0 - strength / 100.0
            )
            prepared.save(tmp_path, format="PNG", optimize=True)
        tmp_path.replace(output_path)
        prune_asset_cache(cache_dir, protected=frozenset((source_path, output_path)))
        return output_path
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        logger.warning(
            "[STEAM] Could not prepare abandonment artwork source_hash=%s strength=%s",
            hashlib.sha256(source_path.name.encode("utf-8")).hexdigest()[:12],
            strength,
            exc_info=True,
        )
        return source_path


def fetch_steam_achievement_icon(
    *,
    cache_dir: Path,
    url: str,
    fetcher: Callable[[str], bytes] | None = None,
) -> SteamAssetRecord | SteamResult:
    """Load one HTTPS achievement icon from Steam's schema-owned asset hosts. One the schema's own URL no longer has is
    taken from Steam's shared host, cached under the schema's URL; one neither has is a complete miss, remembered as an
    app artwork's is (C11: one missing icon was asked for 19 times in a night, and never shown)."""

    safe_url = str(url or "").strip()
    parsed = urlparse(safe_url)
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower() not in STEAM_ASSET_ALLOWED_HOSTS
    ):
        return SteamResult(
            status=SteamResultStatus.ASSET_INVALID,
            message="Steam achievement icon URL is not allowed.",
        )
    cached = find_cached_asset(cache_dir, safe_url)
    if cached is not None:
        return SteamAssetRecord(
            url_fingerprint=hashlib.sha256(safe_url.encode("utf-8")).hexdigest()[:24],
            path=cached,
            bytes_written=cached.stat().st_size,
            image_kind=cached.suffix.lstrip("."),
        )
    if _artwork_miss_remembered(cache_dir, safe_url):
        return SteamResult(status=SteamResultStatus.NOT_FOUND, message="Steam asset was not found.", http_status=404)
    selected_fetcher = fetcher or _default_fetch_asset
    primary = fetch_and_cache_asset(cache_dir=cache_dir, url=safe_url, fetcher=selected_fetcher)
    if isinstance(primary, SteamAssetRecord) or primary.status is not SteamResultStatus.NOT_FOUND:
        return primary
    icon = _ACHIEVEMENT_ICON_PATH.fullmatch(parsed.path)
    if icon is not None:
        try:
            data = selected_fetcher(_SHARED_ACHIEVEMENT_ICON_URL.format(icon=icon.group(1)))
        except urllib.error.HTTPError as exc:
            if int(exc.code) != 404:
                return primary                        # the shared host has not said it lacks it: asked again later
        except Exception:
            return primary
        else:
            return cache_asset_from_bytes(cache_dir=cache_dir, url=safe_url, data=data)
    _remember_artwork_miss(cache_dir, safe_url)
    return primary


def fetch_steam_avatar(
    *,
    cache_dir: Path,
    url: str,
    fetcher: Callable[[str], bytes] | None = None,
) -> SteamAssetRecord | SteamResult:
    """Load one allowlisted Steam avatar into the account-private asset cache.

    The caller owns the opaque friend identity and must never use it in the
    cache name.  This helper fingerprints the source URL just like existing
    Steam artwork helpers and returns a local path only.
    """

    safe_url = str(url or "").strip()
    parsed = urlparse(safe_url)
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower() not in STEAM_ASSET_ALLOWED_HOSTS
    ):
        return SteamResult(
            status=SteamResultStatus.ASSET_INVALID,
            message="Steam avatar URL is not allowed.",
        )
    cached = find_cached_asset(cache_dir, safe_url)
    if cached is not None:
        return SteamAssetRecord(
            url_fingerprint=hashlib.sha256(safe_url.encode("utf-8")).hexdigest()[:24],
            path=cached,
            bytes_written=cached.stat().st_size,
            image_kind=cached.suffix.lstrip("."),
        )
    return fetch_and_cache_asset(
        cache_dir=cache_dir,
        url=safe_url,
        fetcher=fetcher or _default_fetch_asset,
    )


def cache_asset_from_bytes(
    *,
    cache_dir: Path,
    url: str,
    data: bytes,
    allowed_hosts: tuple[str, ...] = STEAM_ASSET_ALLOWED_HOSTS,
) -> SteamAssetRecord | SteamResult:
    """Validate and atomically cache an already-fetched Steam image payload."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() != "https" or host not in allowed_hosts:
        return SteamResult(
            status=SteamResultStatus.ASSET_INVALID,
            message="Steam asset URL is not allowed.",
        )
    if not data or len(data) > MAX_STEAM_ASSET_BYTES:
        return SteamResult(
            status=SteamResultStatus.ASSET_INVALID,
            message="Steam asset size is invalid.",
        )
    kind = _detect_image_kind(data)
    if kind is None:
        return SteamResult(
            status=SteamResultStatus.ASSET_INVALID,
            message="Steam asset did not look like a supported image.",
        )
    fingerprint = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    with _asset_write_lock:
        cache_dir.mkdir(parents=True, exist_ok=True)
        path = cache_dir / f"{fingerprint}.{kind}"
        tmp_path = path.with_name(f"{path.name}.tmp")
        try:
            tmp_path.write_bytes(data)
            tmp_path.replace(path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            logger.exception("[STEAM] Failed to write asset cache path=%s", path)
            raise
        # The source worker owns disk work; keep the file just admitted even
        # when the preceding cache is already over budget.
        prune_asset_cache(cache_dir, protected=frozenset((path,)))
    return SteamAssetRecord(
        url_fingerprint=fingerprint,
        path=path,
        bytes_written=len(data),
        image_kind=kind,
    )


def fetch_and_cache_asset(
    *,
    cache_dir: Path,
    url: str,
    fetcher: Callable[[str], bytes],
    allowed_hosts: tuple[str, ...] = STEAM_ASSET_ALLOWED_HOSTS,
) -> SteamAssetRecord | SteamResult:
    """Fetch through an injected fetcher, then validate/cache the asset."""
    try:
        parsed = urlparse(url)
        if (parsed.scheme != "https" or parsed.hostname not in allowed_hosts
            or parsed.port not in (None, 443) or parsed.username or parsed.password):
            return SteamResult(status=SteamResultStatus.ASSET_INVALID,
                               message="Steam asset URL is not allowed.")
        data = fetcher(url)
    except urllib.error.HTTPError as exc:
        http_status = int(exc.code)
        logger.warning(
            "[STEAM] Asset fetch failed url_hash=%s http_status=%s",
            hashlib.sha256(url.encode("utf-8")).hexdigest()[:12],
            http_status,
        )
        return SteamResult(
            status=(
                SteamResultStatus.NOT_FOUND
                if http_status == 404
                else SteamResultStatus.NETWORK_ERROR
            ),
            message=(
                "Steam asset was not found."
                if http_status == 404
                else "Steam asset request failed."
            ),
            http_status=http_status,
        )
    except Exception as exc:
        logger.warning(
            "[STEAM] Asset fetch failed url_hash=%s error=%s",
            hashlib.sha256(url.encode("utf-8")).hexdigest()[:12],
            exc,
        )
        return SteamResult(
            status=SteamResultStatus.NETWORK_ERROR,
            message="Steam asset fetch failed.",
        )
    return cache_asset_from_bytes(
        cache_dir=cache_dir, url=url, data=data, allowed_hosts=allowed_hosts
    )


def _default_fetch_asset(url: str, *, timeout_seconds: float = 12.0) -> bytes:
    from core.network.http import bounded_urlopen

    request = urllib.request.Request(url, headers={"User-Agent": "SRPSS-Steam/0.1"})
    # Bounded DNS on every hop (core/network): urllib alone resolves with an
    # unbounded getaddrinfo that can pin a shared IO worker and hold exit.
    with bounded_urlopen(request, timeout_seconds) as response:
        # urllib follows redirects by default: reject an untrusted final
        # origin before accepting any response bytes as a local image.
        final = urlparse(response.geturl())
        allowed = frozenset((*STEAM_ASSET_ALLOWED_HOSTS, "clan.akamai.steamstatic.com"))
        if (final.scheme != "https" or final.hostname not in allowed
            or final.port not in (None, 443) or final.username or final.password):
            raise ValueError("Steam artwork redirected outside the trusted CDN")
        return response.read(MAX_STEAM_ASSET_BYTES + 1)


def prune_asset_cache(
    cache_dir: Path, *, max_files: int = MAX_STEAM_CACHE_FILES,
    max_bytes: int = MAX_STEAM_CACHE_BYTES,
    protected: frozenset[Path] = frozenset(),
) -> int:
    """Prune file-count and byte budgets, oldest first, on worker writes only.

    Never remove in-progress .tmp files, directories or explicitly protected
    newly published assets. Normal cache hits do not scan/touch the directory.
    """
    with _asset_write_lock:
        if not cache_dir.is_dir():
            return 0
        files: list[tuple[float, Path, int]] = []
        for path in cache_dir.iterdir():
            # The asset directory is shared by several Steam consumers; do
            # not count/delete unrelated user files or cache metadata.
            if (not path.is_file() or path.is_symlink()
                or re.fullmatch(r"[0-9a-f]{24}\.(?:png|jpe?g|webp)", path.name) is None):
                continue
            try:
                stat = path.stat()
                files.append((stat.st_mtime, path, stat.st_size))
            except OSError:
                continue
        count, total, removed = len(files), sum(item[2] for item in files), 0
        for _, path, size in sorted(files):
            if count <= max_files and total <= max_bytes:
                break
            if path in protected:
                continue
            try:
                path.unlink()
                removed += 1
                count -= 1
                total -= size
            except OSError:
                logger.debug("[STEAM] Asset cache prune skipped inaccessible file")
        return removed


def _detect_image_kind(data: bytes) -> str | None:
    for kind, signature in _ALLOWED_SUFFIX_BY_KIND.items():
        if data.startswith(signature):
            return "jpg" if kind == "jpeg" else kind
    return None
