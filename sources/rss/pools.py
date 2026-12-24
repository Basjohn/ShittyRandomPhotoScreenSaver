"""Wallpaper discovery intents, projected into the existing RSS acquisition pass.

No network, Settings writes, queue, worker or clock lives here. Custom feed URLs
remain independent; a pool is a bounded opportunity to ask one upstream listing.
Which source the next picture comes from is drawn by chance, and its place in the
one list of pools and custom feeds decides how likely it is (``shares``).
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
import random
from typing import Collection, Iterable, Mapping
from urllib.parse import urlencode

logger = logging.getLogger(__name__)
POOL_SETTINGS_KEY = "sources.wallpaper_pools"
ORDER_SETTINGS_KEY = "sources.online_order"
DISCOVERY_ORDERS = (
    ("random", "Random"), ("latest", "Latest"), ("popular", "Popular"),
    ("today", "Top Today"), ("week", "Top This Week"),
    ("month", "Top This Month"), ("year", "Top This Year"),
)
_ORDER_IDS = frozenset(key for key, _ in DISCOVERY_ORDERS)
MAX_DOCUMENTS_PER_PASS = 6
MAX_IMAGES_PER_LISTING = 3  # of one page of a pool: more would be the same day's, or the same few favourites
STARTUP_ACQUISITION_SECONDS = 20.0
# How deep each order is worth reading: a listing starts at a page drawn by chance, so an order that never changes
# (the all-time favourites) still shows other pictures every day.
_WALLHAVEN_PAGES = {"random": 20, "latest": 5, "popular": 20, "today": 1, "week": 2, "month": 5, "year": 10}
_BOARD_PAGES = {"random": 100, "popular": 20}
_OTHER_PAGES = 5
# Asked for pictures as large as the displays, a short window may hold none of a theme: the next wider one is asked then.
_WIDER_ORDER = {"today": "week", "week": "month", "month": "year", "year": "popular"}


@dataclass(frozen=True)
class WallpaperPool:
    pool_id: str
    label: str
    provider: str
    query: str = ""
    categories: str = "110"  # Wallhaven's general, anime, people


# Queries are separate opportunities, never an AND of checked themes. Keep
# provider syntax here rather than adding site-specific branches to the parser.
WALLPAPER_POOLS = (
    WallpaperPool("wallhaven.nature", "Nature & Landscapes", "wallhaven", "landscape"),
    WallpaperPool("wallhaven.space", "Space", "wallhaven", "space"),
    WallpaperPool("wallhaven.cities", "Cities & Architecture", "wallhaven", "cityscape"),
    WallpaperPool("wallhaven.fantasy", "Fantasy", "wallhaven", "fantasy landscape"),
    WallpaperPool("wallhaven.scifi", "Science Fiction", "wallhaven", "science fiction"),
    WallpaperPool("wallhaven.cyberpunk", "Cyberpunk", "wallhaven", "cyberpunk"),
    WallpaperPool("wallhaven.abstract", "Abstract", "wallhaven", "abstract"),
    WallpaperPool("wallhaven.minimal", "Minimalism", "wallhaven", "minimalism"),
    WallpaperPool("wallhaven.gaming", "Gaming", "wallhaven", "video games"),
    WallpaperPool("wallhaven.anime_all", "Anime", "wallhaven", categories="010"),
    WallpaperPool("wallhaven.anime", "Anime Scenery", "wallhaven", "anime scenery"),
    WallpaperPool("wallhaven.animals", "Animals", "wallhaven", "animals"),
    WallpaperPool("wallhaven.cars", "Cars", "wallhaven", "car"),
    WallpaperPool("wallhaven.ocean", "Oceans & Beaches", "wallhaven", "ocean"),
    WallpaperPool("wallhaven.rain", "Rain", "wallhaven", "rain"),
    WallpaperPool("wallhaven.digital", "Digital Art", "wallhaven", "digital art"),
    WallpaperPool("wallhaven.dark", "Dark Wallpapers", "wallhaven", "dark"),
    WallpaperPool("nasa.space", "NASA Space", "nasa"),
    WallpaperPool("bing.daily", "Bing Image of the Day", "bing"),
    WallpaperPool("konachan.safe", "Konachan (Anime)", "konachan"),
    WallpaperPool("safebooru.general", "Safebooru (Anime)", "safebooru"),
    WallpaperPool("yandere.safe", "Yande.re (Anime)", "yandere"),
)
_BY_ID = {pool.pool_id: pool for pool in WALLPAPER_POOLS}
_NASA_FIXED_SUBJECTS = ("Galaxy", "Mars", "Sun")
_SOLAR_BODIES = ("Mercury", "Venus", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto", "Asteroid")


def is_wallpaper_pool(key: str) -> bool:
    """Whether a source's key names a pool; every other one is a custom feed's address, with or without its scheme."""
    return key in _BY_ID


def get_wallpaper_pool(pool_id: str) -> WallpaperPool:
    return _BY_ID[pool_id]


def pool_endpoint_source_ids(pool_id: str) -> tuple[str, ...]:
    """Every ``PoolEndpoint.source_id`` a pool's endpoints can carry: the pool id, or one per NASA subject."""
    if _BY_ID[pool_id].provider != "nasa":
        return (pool_id,)
    return tuple(f"{pool_id}.{subject.casefold()}" for subject in (*_NASA_FIXED_SUBJECTS, *_SOLAR_BODIES))


@dataclass(frozen=True)
class WallpaperPoolSelection:
    enabled: bool
    selected: tuple[str, ...]
    discovery_order: str

    @classmethod
    def from_mapping(cls, raw: object) -> "WallpaperPoolSelection":
        from core.settings.default_contract import require_canonical_default

        defaults = require_canonical_default(POOL_SETTINGS_KEY)
        source = raw if isinstance(raw, Mapping) else defaults
        enabled = source.get("enabled", defaults["enabled"])
        selected = source.get("selected", defaults["selected"])
        order = source.get("discovery_order", defaults["discovery_order"])
        if type(enabled) is not bool:
            logger.warning("[WALLPAPER_POOLS] Invalid enablement %r; using canonical default", enabled)
            enabled = defaults["enabled"]
        if not isinstance(selected, (list, tuple)) or any(not isinstance(key, str) or key not in _BY_ID for key in selected):
            logger.warning("[WALLPAPER_POOLS] Invalid pool selection %r; using canonical default", selected)
            selected = defaults["selected"]
        if not isinstance(order, str) or order not in _ORDER_IDS:
            logger.warning("[WALLPAPER_POOLS] Invalid discovery order %r; using canonical default", order)
            order = defaults["discovery_order"]
        return cls(enabled, tuple(dict.fromkeys(selected)), order)

    @property
    def active_ids(self) -> tuple[str, ...]:
        return self.selected if self.enabled else ()

    def to_dict(self) -> dict:
        return {"enabled": self.enabled, "selected": list(self.selected), "discovery_order": self.discovery_order}


def read_pool_selection(settings) -> WallpaperPoolSelection:
    from core.settings.default_contract import require_canonical_default
    defaults = require_canonical_default(POOL_SETTINGS_KEY)
    # Sources uses the existing flat persistence projection, unlike Widgets.
    return WallpaperPoolSelection.from_mapping({key: settings.get(f"{POOL_SETTINGS_KEY}.{key}", value) for key, value in defaults.items()})


def write_pool_selection(settings, selection: WallpaperPoolSelection) -> None:
    for key, value in selection.to_dict().items():
        settings.set(f"{POOL_SETTINGS_KEY}.{key}", value)
    settings.save()  # SettingsDraft deliberately defers this until Finish


def online_source_count(settings) -> int:
    """Cheap configuration count; no endpoint expansion or network admission."""
    return len(custom_feeds(settings)) + len(read_pool_selection(settings).active_ids)


def custom_feeds(settings) -> tuple[str, ...]:
    """The stored addresses of custom feeds, without what an edited store or an import may hold beside them."""
    return tuple(url for url in settings.get("sources.rss_feeds") or () if isinstance(url, str) and url.strip())


def shares(count: int) -> tuple[float, ...]:
    """The chance of each of ``count`` sources to be the one the next picture comes from, the list's first first.

    Two sources share 60 to 40, ten 25 to 4.5: the first is always the likeliest and nobody is ever shut out."""
    weights = [1.0 / (row + 2) for row in range(max(0, int(count)))]
    return tuple(weight / sum(weights) for weight in weights)


def ordered_sources(feeds: Iterable[str], pools: Iterable[str], order: Iterable[str]) -> tuple[str, ...]:
    """The active sources (custom feed URLs and pool ids) as the list shows them, the likeliest first.

    What the user has put in order keeps it. A custom feed without a place comes before everything, since somebody just
    typed it; a pool without one comes last, in the catalogue's order."""
    feeds, pools = tuple(dict.fromkeys(feeds)), frozenset(pools)
    active = {*feeds, *pools}
    placed = tuple(key for key in dict.fromkeys(order) if key in active)
    return (*(url for url in feeds if url not in placed), *placed,
            *(pool.pool_id for pool in WALLPAPER_POOLS if pool.pool_id in pools and pool.pool_id not in placed))


def read_online_order(settings) -> tuple[str, ...]:
    from core.settings.default_contract import require_canonical_default
    stored = settings.get(ORDER_SETTINGS_KEY, require_canonical_default(ORDER_SETTINGS_KEY))
    if not isinstance(stored, (list, tuple)):
        logger.warning("[WALLPAPER_POOLS] Invalid order of online sources %r; using canonical default", stored)
        stored = require_canonical_default(ORDER_SETTINGS_KEY)
    return tuple(key for key in stored if isinstance(key, str))


def online_sources(settings) -> tuple[str, ...]:
    """The active pools and custom feeds of a settings store or draft, as its list shows them."""
    return ordered_sources(custom_feeds(settings), read_pool_selection(settings).active_ids,
                           read_online_order(settings))


def write_online_order(settings, keys: Iterable[str]) -> None:
    """Store the order of the list. Pools that are off for now keep their order, behind the ones shown."""
    shown = tuple(dict.fromkeys(keys))
    off = [key for key in read_online_order(settings) if key in _BY_ID and key not in shown]
    settings.set(ORDER_SETTINGS_KEY, [*shown, *off])
    settings.save()


@dataclass(frozen=True)
class PoolEndpoint:
    source_id: str
    url: str
    pool_id: str = ""
    item_index: int = 0


def listing_pages(pool_id: str, order: str) -> int:
    """How many pages of a pool's listing are worth reading in this order."""
    provider = _BY_ID[pool_id].provider
    if provider == "wallhaven":
        return _WALLHAVEN_PAGES[order]
    if provider in {"konachan", "safebooru", "yandere"}:
        return _BOARD_PAGES.get(order if order == "random" or provider == "konachan" else "", _OTHER_PAGES)
    return _OTHER_PAGES


def pool_endpoint(pool_id: str, order: str, *, turn: int = 0, seed: str = "", size: tuple[int, int] = (1920, 1080),
                  pages: int | None = None) -> PoolEndpoint:
    """One endpoint per intent/turn; unsupported ranking remains native order.

    ``size``: the pixels a picture needs to fill the displays. A site that can be asked for them is, so a listing holds
    pictures and not candidates to refuse one by one. The real pixels still decide."""
    pool = _BY_ID[pool_id]
    if order not in _ORDER_IDS or turn < 0:
        raise ValueError("invalid wallpaper discovery order/turn")
    page = 1 + turn % max(1, listing_pages(pool_id, order) if pages is None else pages)
    width, height = size
    if pool.provider == "wallhaven":
        params = {"q": pool.query, "categories": pool.categories, "purity": "100", "atleast": f"{width}x{height}",
                  "page": str(page)}
        if width != height:
            params["ratios"] = "landscape" if width > height else "portrait"
        if order == "random":
            params.update(sorting="random", seed=seed)
        elif order == "latest":
            params["sorting"] = "date_added"
        elif order == "popular":
            params["sorting"] = "favorites"
        else:
            params.update(sorting="toplist", topRange={"today": "1d", "week": "1w", "month": "1M", "year": "1y"}[order])
        return PoolEndpoint(pool_id, "https://wallhaven.cc/api/v1/search?" + urlencode(params), pool_id)
    if pool.provider == "bing":
        return PoolEndpoint(pool_id, "https://www.bing.com/HPImageArchive.aspx?format=rss&idx=0&n=8&mkt=en-US", pool_id)
    if pool.provider in {"konachan", "yandere"}:
        host = "konachan.net" if pool.provider == "konachan" else "yande.re"
        tags = f"rating:safe width:>={width} height:>={height}"
        if pool.provider == "konachan":
            tags += " order:score" if order == "popular" else " order:id_desc"
        params = {"limit": "24", "page": str(page), "tags": tags}
        return PoolEndpoint(pool_id, f"https://{host}/post.json?" + urlencode(params), pool_id)
    if pool.provider == "safebooru":
        params = {"page": "dapi", "s": "post", "q": "index", "json": "1", "limit": "24", "pid": str(page - 1),
                  "tags": f"rating:general width:>={width} height:>={height}"}
        return PoolEndpoint(pool_id, "https://safebooru.org/index.php?" + urlencode(params), pool_id)
    if pool.provider != "nasa":
        raise ValueError(f"Unsupported wallpaper pool provider: {pool.provider}")
    # One Space choice gets equal opportunities for the four named subjects;
    # Solar System rotates a single body, without fetching all bodies in a pass.
    subject = (*_NASA_FIXED_SUBJECTS, _SOLAR_BODIES[(turn // 4) % len(_SOLAR_BODIES)])[turn % 4]
    page = 1 + (turn // 4 // 24) % max(1, _OTHER_PAGES if pages is None else pages)
    params = {"title": subject, "center": "JPL", "media_type": "image", "year_start": "2018",
              "page_size": "24", "page": str(page)}
    return PoolEndpoint(f"{pool_id}.{subject.casefold()}", "https://images-api.nasa.gov/search?" + urlencode(params), pool_id, turn // 4)


class WallpaperSourceDraw:
    """Which source the next picture comes from: one long row of draws, each by the sources' ``shares``.

    A pass takes draws as far as its documents reach. The one it can no longer pay for opens the next pass, so cutting
    the row into passes favours nobody. Every source reads on where it stood, from a place drawn by chance at first."""

    def __init__(self, sources: Iterable[str], selection: WallpaperPoolSelection, *, size: tuple[int, int] = (1920, 1080),
                 chance: random.Random | None = None):
        self._chance = chance if chance is not None else random.Random()
        self._sources = tuple(dict.fromkeys(sources))
        self._weights = dict(zip(self._sources, shares(len(self._sources))))
        self._pools = frozenset(selection.active_ids)
        self._size = size
        self._seed = f"{self._chance.getrandbits(24):06x}"
        self._order = dict.fromkeys(self._pools, selection.discovery_order)
        self._pages = {key: listing_pages(key, selection.discovery_order) for key in self._pools}
        self._turns = {key: self._chance.randrange(10_000) for key in self._pools}
        self._waiting: str | None = None

    @property
    def sources(self) -> tuple[str, ...]:
        return self._sources

    def draw(self, without: Collection[str] = ()) -> str | None:
        """The source of the next picture, or None when every one is in ``without``."""
        waiting, self._waiting = self._waiting, None
        if waiting is not None and waiting not in without:
            return waiting
        left = [key for key in self._sources if key not in without]
        return self._chance.choices(left, [self._weights[key] for key in left])[0] if left else None

    def put_back(self, key: str) -> None:
        self._waiting = key

    def is_pool(self, key: str) -> bool:
        return key in self._pools

    @staticmethod
    def documents(key: str) -> int:
        return 2 if key == "nasa.space" else 1

    def next_listing(self, key: str) -> PoolEndpoint:
        if key not in self._pools:
            return PoolEndpoint(key, key)
        self._turns[key] += 1
        return pool_endpoint(key, self._order[key], turn=self._turns[key], seed=self._seed, size=self._size,
                             pages=self._pages[key])

    def shuffled(self, items: Iterable) -> list:
        """A pool's page in the order of chance: all of it is equally good, and its first rows are always the same."""
        items = list(items)
        self._chance.shuffle(items)
        return items

    def was_empty(self, key: str) -> bool:
        """The listing held nothing: read less deep from now on, then a longer time. False when there is no more to ask."""
        if key not in self._pools:
            return False
        if self._pages[key] > 1:
            self._pages[key] //= 2
            return True
        wider = _WIDER_ORDER.get(self._order[key]) if _BY_ID[key].provider == "wallhaven" else None
        if wider is None:
            return False
        self._order[key], self._pages[key] = wider, listing_pages(key, wider)
        return True


def migrate_legacy_curated_sources(raw: object) -> dict | None:
    """Promote exact retired curated URLs, preserving every other custom URL.

    Called before defaults on the persisted Sources root. Presence of the new
    pool key proves this profile has already chosen/declined the new policy.
    """
    from sources.rss.constants import LEGACY_CURATED_RSS_FEEDS

    if not isinstance(raw, Mapping) or any(str(key) == "wallpaper_pools" or str(key).startswith("wallpaper_pools.") for key in raw):
        return None
    feeds = raw.get("rss_feeds")
    if not isinstance(feeds, list) or any(not isinstance(url, str) for url in feeds):
        return None
    legacy = LEGACY_CURATED_RSS_FEEDS
    nasa_urls = {legacy["NASA Image of the Day"], legacy["NASA JPL Photojournal"]}
    selections = []
    preserved = []
    for url in feeds:
        if url in nasa_urls:
            selections.append("nasa.space")
        elif url == legacy["Wallhaven SFW Wallpapers"]:
            selections.extend(pool.pool_id for pool in WALLPAPER_POOLS if pool.provider == "wallhaven")
        elif url == legacy["Bing Image of the Day"]:
            selections.append("bing.daily")
        else:
            preserved.append(url)
    if not selections:
        return None
    result = dict(raw)
    result["rss_feeds"] = preserved
    # Legacy URLs authored no ranking preference. A merge import must not
    # overwrite an existing discovery order; startup/replace use canonical fill.
    result["wallpaper_pools"] = {"enabled": True, "selected": list(dict.fromkeys(selections))}
    return result


def project_imported_pool_section(raw: Mapping) -> dict:
    """Accept nested canonical snapshots and the existing flat SST projection."""
    result = migrate_legacy_curated_sources(raw) or dict(raw)
    nested = result.pop("wallpaper_pools", None)
    if nested is not None:
        if not isinstance(nested, Mapping):
            raise ValueError("sources.wallpaper_pools must be a mapping")
        for key, value in nested.items():
            dotted = f"wallpaper_pools.{key}"
            if dotted in result and result[dotted] != value:
                raise ValueError(f"Conflicting Sources pool import values: {dotted}")
            result[dotted] = value
    return result


def examine_pool_response(response, request_url: str, max_items: int, *, provider: str):
    """Strict one-document provider admission; never discover a replacement feed.

    The configured pool owns its protocol/rating contract even if the remote
    endpoint redirects, emits a valid RSS document, or advertises another feed.
    Custom URL sources retain the ordinary generic discovery path.
    """
    from core.feeds.parser import FeedParseError, parse_feed_bytes
    from sources.rss.json_listing import safe_pool_image_listing
    from sources.rss.nasa_listing import nasa_image_listing

    url = response.final_url or request_url
    if provider == "bing":
        document = parse_feed_bytes(response.payload, source_url=url, max_items=max_items)
        if document.format != "rss20":
            raise FeedParseError("Bing wallpaper pool did not return its RSS image archive")
    elif provider == "nasa":
        document = nasa_image_listing(response.payload, url, max_items)
    else:
        document = safe_pool_image_listing(response.payload, url, max_items, provider=provider)
    if document is None:
        raise FeedParseError(f"Wallpaper pool returned no admissible {provider} document")
    return document, ()
