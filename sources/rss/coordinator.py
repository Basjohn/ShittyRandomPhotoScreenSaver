"""RSSCoordinator - the wallpaper-feed pool owner: acquisition and session rotation.

Wallpaper feeds are a separate product from the FEEDS widget (an image pool
for wallpaper rotation, not stories), but they acquire through the same feed
core:

- each feed is a ``core.feeds.source.FeedSource``: conditional requests,
  standards-based discovery, persisted backoff for every feed, a last-good
  document, bounded DNS; structured non-feed sources (JSON image listings)
  are read by ``sources.rss.json_listing`` by shape;
- each image is fetched by ``sources.rss.image_fetch`` through the shared
  vetted public-image stream, judged by its real pixels: admitted only when it
  fills every connected display in fill mode without upscaling, and refused
  from its header (a few kilobytes) otherwise. Refusals are remembered.

Which source the next image comes from is drawn by chance, weighted by its place
in the user's list (``sources.rss.pools.WallpaperSourceDraw``).

Rotation keeps a full pool fresh: a process session (not a settings rebuild) may
replace up to a third of the pool target, and again after a day of running:
images of sources no longer chosen first, then stale ones (older than
``STALE_AFTER_HOURS``) oldest first. What one pass does not manage the next goes
on with. An old image is retired only after its replacement is on disk, so an
offline session never shrinks the pool; images that cannot fill the current
displays are hidden at once. Retired files are deleted at the next session
start and do not come back soon.

There is no scheduler, timer or thread here: the engine's existing IO-lane task
and background refresh drive passes, one at a time.
"""
from __future__ import annotations

from enum import Enum, auto
from dataclasses import dataclass, replace
from functools import partial
import math
from pathlib import Path
import shutil
import threading
import time
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

from core.feeds.cache import FeedCacheStore
from core.feeds.models import FeedDocument, FeedImageCandidate, FeedItem, FeedSourceSpec
from core.feeds.normalization import redacted_url_for_log
from core.feeds.transport import normalize_feed_address
from core.logging.logger import get_logger
from sources.base_provider import ImageMetadata
from sources.rss.cache import PoolEntry, RSSCache, url_key
from sources.rss.constants import (
    ASK_AGAIN_HOURS,
    DEFAULT_MAX_CACHE_SIZE_MB,
    DEFAULT_TIMEOUT_SECONDS,
    FEED_MAX_ITEMS,
    HOST_MIN_INTERVAL_SECONDS,
    LISTING_SOCKET_TIMEOUT_SECONDS,
    MAX_IMAGE_ATTEMPTS_PER_DRAW,
    MAX_IMAGE_ATTEMPTS_PER_PASS,
    MIN_WALLPAPER_HEIGHT,
    MIN_WALLPAPER_WIDTH,
    ROTATE_AGAIN_HOURS,
    SESSION_REPLACE_FRACTION,
    STALE_AFTER_HOURS,
    TARGET_TOTAL_IMAGES,
    UNWANTED_AFTER_HOURS,
)
from sources.rss.image_fetch import fills_displays, image_size_of_file
from sources.rss.source_health import custom_feed_source_id, feed_store_dir, pool_source_id, source_cache_key
from sources.rss.pools import (
    MAX_DOCUMENTS_PER_PASS, MAX_IMAGES_PER_LISTING, STARTUP_ACQUISITION_SECONDS, PoolEndpoint, WallpaperPoolSelection,
    WallpaperSourceDraw, examine_pool_response, get_wallpaper_pool, is_wallpaper_pool, ordered_sources,
)

logger = get_logger(__name__)

_ROTATION_LOCK = threading.Lock()
_REPLACED_THIS_PROCESS: dict[str, list[float]] = {}
_LOADED_THIS_PROCESS: set[str] = set()


def _first_load_this_process(cache_dir: Path) -> bool:
    """True for the first pool load of a process (a new session), False for rebuilds."""
    key = str(Path(cache_dir).resolve())
    with _ROTATION_LOCK:
        if key in _LOADED_THIS_PROCESS:
            return False
        _LOADED_THIS_PROCESS.add(key)
        return True


def _replacements_left(cache_dir: Path, share: int) -> int:
    """How many images of a pool directory this process may still replace (settings rebuilds share the count)."""
    since = time.time() - ROTATE_AGAIN_HOURS * 3600.0
    with _ROTATION_LOCK:
        done = [at for at in _REPLACED_THIS_PROCESS.get(str(Path(cache_dir).resolve()), ()) if at > since]
    return max(0, share - len(done))


def _count_replacement(cache_dir: Path) -> None:
    now = time.time()
    with _ROTATION_LOCK:
        done = _REPLACED_THIS_PROCESS.setdefault(str(Path(cache_dir).resolve()), [])
        done[:] = [*(at for at in done if at > now - ROTATE_AGAIN_HOURS * 3600.0), now]


@dataclass
class _Listing:
    """One source's listing while a pass draws from it."""

    url: str
    items: Iterator[FeedItem]
    left: float  # images it may still give
    shown_before: List[FeedItem]


class RSSState(Enum):
    IDLE = auto()
    LOADING = auto()
    LOADED = auto()
    ERROR = auto()


class _PassStopped(Exception):
    """Shutdown or retirement ended a pass early."""


class RSSCoordinator:
    """Owns the wallpaper pool: cache, feed sources, image acquisition, rotation."""

    def __init__(
        self,
        feed_urls: Optional[List[str]] = None,
        cache_dir: Optional[Path] = None,
        max_cache_size_mb: int = DEFAULT_MAX_CACHE_SIZE_MB,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        save_to_disk: bool = False,
        save_directory: Optional[Path] = None,
        target_total_images: int = TARGET_TOTAL_IMAGES,
        thread_manager=None,
        resource_manager=None,
        shutdown_check: Optional[Callable[[], bool]] = None,
        required_size: Optional[Tuple[int, int]] = None,
        pool_selection=None,
        source_order: Iterable[str] = (),
    ):
        urls = feed_urls if feed_urls is not None else []
        self.feed_urls: List[str] = list(dict.fromkeys(
            normalize_feed_address(url) for url in urls if str(url or "").strip()))
        self._pool_selection = pool_selection if isinstance(pool_selection, WallpaperPoolSelection) else WallpaperPoolSelection.from_mapping(pool_selection)
        self._state_lock = threading.Lock()
        self._state = RSSState.IDLE
        self._thread_manager = thread_manager
        self._shutdown_check = shutdown_check
        self._timeout = max(5, int(timeout))
        self._target_total_images = max(1, int(target_total_images))
        self._required = self._valid_required(required_size)
        # A pool's id looks like a bare host name: only an address is put into the shape the feeds have here.
        order = [key if is_wallpaper_pool(key) else normalize_feed_address(key) for key in source_order]
        sources = ordered_sources(self.feed_urls, self._pool_selection.active_ids, order)
        self._draw = WallpaperSourceDraw(sources, self._pool_selection, size=self._required)
        self._nothing_new_until = 0.0
        self._save_directory = Path(save_directory) if save_to_disk and save_directory else None
        if self._save_directory is not None:
            try:
                self._save_directory.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                logger.error(f"[RSS_COORD] Failed to create save dir: {e}")
                self._save_directory = None

        self._cache = RSSCache(cache_dir=cache_dir, max_cache_size_mb=max_cache_size_mb,
                               resource_manager=resource_manager)
        self._feed_store: Optional[FeedCacheStore] = None
        self._sources: Dict[str, object] = {}
        self._stop = threading.Event()
        self._pass_lock = threading.Lock()
        self._pass_deadline: float | None = None
        self._retired_lock = threading.Lock()
        self._retired_paths: List[str] = []
        self._host_last_request: Dict[str, float] = {}
        self._host_backoff_until: Dict[str, float] = {}
        self._cache_warmed = False
        logger.info("[RSS_COORD] Initialised: %d feeds, admission >= %dx%d (fill, no upscaling)",
                    len(self.feed_urls), *self._required)

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @staticmethod
    def _valid_required(size) -> Tuple[int, int]:
        try:
            width, height = int(size[0]), int(size[1])
        except (TypeError, ValueError, IndexError):
            return MIN_WALLPAPER_WIDTH, MIN_WALLPAPER_HEIGHT
        if width <= 0 or height <= 0:
            return MIN_WALLPAPER_WIDTH, MIN_WALLPAPER_HEIGHT
        return width, height

    @property
    def state(self) -> RSSState:
        with self._state_lock:
            return self._state

    def _set_state(self, state: RSSState) -> None:
        with self._state_lock:
            self._state = state

    @property
    def cache_dir(self) -> Path:
        return self._cache.cache_dir

    @property
    def cached_count(self) -> int:
        return self._cache.count

    @property
    def required_size(self) -> Tuple[int, int]:
        return self._required

    # ------------------------------------------------------------------
    # Public API (engine)
    # ------------------------------------------------------------------

    def warm_cache(self) -> int:
        """Load the pool from disk (cheap: an index read, no image probing). Idempotent."""
        if not self._cache_warmed:
            self._cache.load_from_disk(purge_retired=_first_load_this_process(self._cache.cache_dir))
            self._cache_warmed = True
        return self._cache.count

    def get_cached_images(self) -> List[ImageMetadata]:
        """Pool images that can fill the displays (unmeasured legacy files included)."""
        return [entry.metadata for entry in self._cache.entries if self._admissible(entry)]

    def get_all_images(self) -> List[ImageMetadata]:
        return self.get_cached_images()

    def take_retired_paths(self) -> List[str]:
        """Paths retired since the last call; the engine removes them from its queue."""
        with self._retired_lock:
            paths, self._retired_paths = self._retired_paths, []
        return paths

    def load_async(self, on_images: Optional[Callable[[List[ImageMetadata]], None]] = None,
                   *, runtime_generation: int | None = None) -> None:
        """Session pass on the IO lane: warm, rotate, top up; ``on_images`` gets new images."""
        if self._thread_manager is None:
            raise RuntimeError("Asynchronous wallpaper acquisition requires the existing IO owner")

        self._set_state(RSSState.LOADING)

        def _task():
            try:
                new_images = self.load_sync(bootstrap=True)
            except Exception:
                self._set_state(RSSState.ERROR)
                logger.exception("[RSS_COORD] Startup acquisition failed")
                new_images = []
            if on_images:
                on_images(new_images)

        _task._srpss_runtime_generation = runtime_generation
        try:
            self._thread_manager.submit_io_task(_task, category="rss_startup_load")
        except Exception:
            self._set_state(RSSState.ERROR)
            raise

    def load_sync(self, *, bootstrap: bool = False) -> List[ImageMetadata]:
        self.warm_cache()
        return self._run_pass(self._draw, session=True, bootstrap=bootstrap and self._cache.count == 0)

    def seed_sync(self) -> List[ImageMetadata]:
        """One bounded Settings top-up; never replaces cached images."""
        if not self._alive():
            return []
        self.warm_cache()
        return self._run_pass(self._draw, bootstrap=True, seed=True)

    @property
    def source_count(self) -> int:
        return len(self.feed_urls) + len(self._pool_selection.active_ids)

    def refresh_next_sources(self) -> List[ImageMetadata]:
        """One bounded pass on the existing engine refresh cadence. Returns new images."""
        return self._run_pass(self._draw)

    @property
    def has_replacements_due(self) -> bool:
        """The pool holds images that a pass would replace now, and the last one that tried found something new for them.
        Cheap: no network."""
        return time.monotonic() >= self._nothing_new_until and bool(self._due_replacements())

    def set_shutdown_check(self, cb: Optional[Callable[[], bool]]) -> None:
        self._shutdown_check = cb

    def request_stop(self) -> None:
        """Abort passes at their next check (interruptible waits wake at once)."""
        self._stop.set()

    @property
    def is_stopped(self) -> bool:
        return self._stop.is_set()

    # ------------------------------------------------------------------
    # Pass
    # ------------------------------------------------------------------

    def _alive(self) -> bool:
        if self._stop.is_set():
            return False
        if self._pass_deadline is not None and time.monotonic() >= self._pass_deadline:
            return False
        return True if self._shutdown_check is None else bool(self._shutdown_check())

    def _admissible(self, entry: PoolEntry) -> bool:
        if entry.width is None or entry.height is None:
            return True
        return fills_displays(entry.width, entry.height, self._required)

    def _run_pass(self, draw: WallpaperSourceDraw, *, session: bool = False, bootstrap: bool = False,
                  seed: bool = False) -> List[ImageMetadata]:
        if not self._pass_lock.acquire(blocking=False):
            logger.debug("[RSS_COORD] A pass is already running; skipped")
            return []
        self._set_state(RSSState.LOADING)
        self._pass_deadline = time.monotonic() + STARTUP_ACQUISITION_SECONDS if bootstrap else None
        new_images: List[ImageMetadata] = []
        try:
            if session:
                self._measure_and_hide()
            replace = [] if seed else self._due_replacements()
            cached = sum(self._admissible(entry) for entry in self._cache.entries) if seed else self._cache.count
            missing = max(0, self._target_total_images - cached)
            wanted = missing + len(replace)
            # Nothing is asked of any site unless the pool needs images.
            if wanted:
                logger.info("[RSS_COORD] Pass: pool=%d target=%d missing=%d replacing=%d sources=%d",
                            self._cache.count, self._target_total_images, missing, len(replace), len(draw.sources))
                for entry in self._acquire(draw, wanted, holes=missing):
                    new_images.append(entry.metadata)
                    if missing > 0:
                        missing -= 1
                    elif replace:
                        self._retire([replace.pop(0)])
                        _count_replacement(self._cache.cache_dir)
                # The sources were asked and have nothing new: a full pool can wait before it asks them again.
                self._nothing_new_until = 0.0 if new_images else time.monotonic() + ASK_AGAIN_HOURS * 3600.0
            if bootstrap and wanted and not new_images:
                logger.warning("[RSS_COORD] Empty startup acquisition exhausted bounded source opportunities")
            # L3-c audit S2: a stopped coordinator (retired by a source rebuild, a teardown or a shutdown) evicts no files:
            # its successor may already be indexing the same cache folder. It still saves its state below.
            if not seed and not self._stop.is_set():
                self._cache.cleanup()
        except _PassStopped:
            logger.info("[RSS_COORD] Pass stopped (retirement or startup acquisition deadline)")
        except Exception:
            logger.exception("[RSS_COORD] Pass failed")
            self._set_state(RSSState.ERROR)
        finally:
            self._pass_deadline = None
            # Save progress even after stop: the cache commits this instance's
            # changes, preserving a successor's unrelated/newer index rows.
            try:
                if not self._cache.save_state():
                    self._set_state(RSSState.ERROR)
                    logger.error("[RSS_COORD] Pass final cache commit failed; acquired images remain usable, "
                                 "pool metadata was not acknowledged")
                elif self.state is not RSSState.ERROR:
                    self._set_state(RSSState.LOADED)
            except Exception:
                self._set_state(RSSState.ERROR)
                logger.exception("[RSS_COORD] Pass final cache commit failed unexpectedly")
            finally:
                try:
                    self._release_transports()
                finally:
                    self._pass_lock.release()
        if new_images and self.state is not RSSState.ERROR:
            logger.info("[RSS_COORD] Pass complete: %d new images", len(new_images))
        return new_images

    def _measure_and_hide(self) -> None:
        """At a session's start: measure unmeasured files, hide the ones that cannot fill the displays."""
        for entry in list(self._cache.entries):
            if entry.width is None or entry.height is None:
                measured = image_size_of_file(entry.path)
                if measured is not None:
                    self._cache.record_size(entry, *measured[0])
        undersized = [e for e in self._cache.entries if not self._admissible(e)]
        if undersized:
            logger.info("[RSS_COORD] Hiding %d pool images that cannot fill %dx%d",
                        len(undersized), *self._required)
            self._retire(undersized)

    def _due_replacements(self) -> List[PoolEntry]:
        """What this process may replace now: images of sources no longer chosen, then stale ones, oldest first."""
        left = _replacements_left(self._cache.cache_dir,
                                  max(1, math.ceil(self._target_total_images / SESSION_REPLACE_FRACTION)))
        if not left:
            return []
        now = time.time()
        chosen = frozenset(self._draw.sources)
        due = []
        for entry in self._cache.entries:
            wanted = not entry.origin or entry.origin in chosen
            if entry.fetched_at < now - (STALE_AFTER_HOURS if wanted else UNWANTED_AFTER_HOURS) * 3600.0:
                due.append((wanted, entry.fetched_at, entry))
        return [entry for _wanted, _at, entry in sorted(due, key=lambda row: row[:2])[:left]]

    def _retire(self, entries: List[PoolEntry]) -> None:
        paths = self._cache.retire(entries)
        if paths:
            with self._retired_lock:
                self._retired_paths.extend(paths)

    # ------------------------------------------------------------------
    # Acquisition
    # ------------------------------------------------------------------

    def _acquire(self, draw: WallpaperSourceDraw, wanted: int, *, holes: int = 0) -> Iterator[PoolEntry]:
        """New pool entries, each from the source the draw names, until ``wanted`` or a bound.

        ``holes``: how many of them fill an empty place. Only these may be images that were in the pool before, and only
        when a source has nothing else."""
        documents, attempts, produced = MAX_DOCUMENTS_PER_PASS, [0], 0
        listings: Dict[str, _Listing] = {}
        done: set[str] = set()  # sources with nothing (more) to give in this pass
        while produced < wanted:
            if not self._alive():
                raise _PassStopped()
            if attempts[0] >= MAX_IMAGE_ATTEMPTS_PER_PASS:
                logger.info("[RSS_COORD] Attempt bound reached (%d)", attempts[0])
                return
            source = draw.draw(done)
            if source is None:
                return
            listing = listings.get(source)
            if listing is None or listing.left <= 0:
                if draw.documents(source) > documents:
                    draw.put_back(source)
                    return
                documents -= draw.documents(source)
                listing = listings[source] = self._open_listing(draw, source, done)
                if listing is None:
                    continue
            entry = self._next_image(listing, source, attempts, may_repeat=produced < holes)
            if entry is None:
                done.add(source)
                continue
            listing.left -= 1
            produced += 1
            yield entry

    def _open_listing(self, draw: WallpaperSourceDraw, source: str, done: set) -> Optional[_Listing]:
        """The source's next listing; None when it has none, and the source is ``done`` unless another is worth asking."""
        endpoint = draw.next_listing(source)
        pool = draw.is_pool(source)
        document = self._document(endpoint.url, pool_endpoint=endpoint) if pool else self._document(endpoint.url)
        if document is None or not document.items:
            if document is None or not draw.was_empty(source):
                done.add(source)
            return None
        url, items = endpoint.url, document.items
        if source == "nasa.space":
            # Search plus exactly ONE manifest consumes this opportunity's two-document budget. Never fetch a manifest
            # for every result.
            item = items[endpoint.item_index % len(items)]
            asset = PoolEndpoint(endpoint.source_id + ".asset", item.action_url, endpoint.pool_id)
            document = self._document(asset.url, pool_endpoint=asset)
            if document is None or document.home_url != asset.url:  # a different asset's last-good is not this manifest
                done.add(source)
                return None
            url, items = asset.url, document.items
        elif pool:
            items = draw.shuffled(items)
        # A feed has one listing, read from its newest entry on; a pool's next images come from another page.
        left = 1 if source == "nasa.space" else MAX_IMAGES_PER_LISTING if pool else math.inf
        return _Listing(url, iter(items), left, [])

    def _next_image(self, listing: _Listing, source: str, attempts: List[int], *, may_repeat: bool) -> Optional[PoolEntry]:
        """The listing's next image that is new to the pool. One the pool had before waits until nothing else is left."""
        bound = min(MAX_IMAGE_ATTEMPTS_PER_PASS, attempts[0] + MAX_IMAGE_ATTEMPTS_PER_DRAW)
        for item in listing.items:
            if any(self._cache.was_shown(candidate.url) for candidate in item.images):
                listing.shown_before.append(item)
                continue
            entry = self._acquire_item(listing.url, item, attempts, origin=source)
            if entry is not None or attempts[0] >= bound:
                return entry
        while may_repeat and listing.shown_before and attempts[0] < bound:
            entry = self._acquire_item(listing.url, listing.shown_before.pop(0), attempts, origin=source)
            if entry is not None:
                return entry
        return None

    def _ordered_candidates(self, item: FeedItem) -> List[FeedImageCandidate]:
        """Declared-large first, then unsized; an entry declared too small is skipped whole."""
        declared = [c for c in item.images if c.width and c.height]
        large = sorted((c for c in declared if fills_displays(c.width, c.height, self._required)),
                       key=lambda c: -(c.width * c.height))
        if declared and not large and item.images[0] in declared:
            return []  # its own image is too small; variants (thumbnails) are smaller still
        unsized = [c for c in item.images if not (c.width and c.height)]
        return large + unsized

    def _acquire_item(self, feed_url: str, item: FeedItem, attempts: List[int], *, origin: str = "") -> Optional[PoolEntry]:
        from core.feeds.artwork import ArtworkCancelled
        from core.feeds.artwork_transport import ArtworkFetchError
        from sources.rss.image_fetch import WallpaperRejected, fetch_wallpaper

        for candidate in self._ordered_candidates(item):
            if self._cache.has_url(candidate.url):
                return None  # this entry is already in the pool
            if self._cache.is_rejected(candidate.url, self._required):
                continue
            if attempts[0] >= MAX_IMAGE_ATTEMPTS_PER_PASS or not self._alive():
                if not self._alive():
                    raise _PassStopped()
                return None
            attempts[0] += 1
            self._pace(candidate.url)
            try:
                result = fetch_wallpaper(candidate.url, self._cache.cache_dir,
                                         file_stem=url_key(candidate.url),
                                         still_needed=self._alive, required=self._required)
            except WallpaperRejected as rejected:
                self._cache.remember_rejected(candidate.url, rejected.size)
                if rejected.size is not None and candidate is item.images[0]:
                    return None  # its own image is too small; variants are smaller still
                continue
            except ArtworkCancelled:
                raise _PassStopped()
            except ArtworkFetchError as exc:
                logger.debug("[RSS_COORD] Image fetch failed %s: %s",
                             redacted_url_for_log(candidate.url), exc)
                if exc.retry_seconds is not None:  # or a listing's dead first images would keep every pass from the rest
                    self._cache.remember_rejected(candidate.url, None, seconds=exc.retry_seconds)
                continue
            except Exception as exc:  # one odd image never ends the pass
                logger.warning("[RSS_COORD] Image skipped %s: %s",
                               redacted_url_for_log(candidate.url), type(exc).__name__)
                continue
            entry = self._cache.add(result.path, width=result.width, height=result.height,
                                    url=candidate.url, source=feed_url, title=item.title, origin=origin)
            self._save_copy(result.path)
            logger.info("[RSS_COORD] +1 %dx%d from %s", result.width, result.height,
                        redacted_url_for_log(feed_url))
            return entry
        return None

    def _pace(self, url: str, *, minimum: float | None = None) -> None:
        if minimum is None:
            minimum = HOST_MIN_INTERVAL_SECONDS
        host = (urlparse(url).hostname or "").casefold()
        last = self._host_last_request.get(host)
        if last is not None:
            wait = minimum - (time.monotonic() - last)
            if wait > 0 and self._stop.wait(wait):
                raise _PassStopped()
        self._host_last_request[host] = time.monotonic()

    def _save_copy(self, path: Path) -> None:
        if self._save_directory is None:
            return
        try:
            destination = self._save_directory / path.name
            if not destination.exists():
                shutil.copy2(path, destination)
        except OSError as e:
            logger.warning(f"[RSS_COORD] Save-to-disk failed: {e}")

    # ------------------------------------------------------------------
    # Feed documents (shared feed core)
    # ------------------------------------------------------------------

    def _source(self, feed_url: str, *, pool_endpoint: PoolEndpoint | None = None):
        key = "pool:" + pool_endpoint.source_id if pool_endpoint is not None else feed_url
        source = self._sources.get(key)
        if source is None:
            from core.feeds.source import FeedSource
            from core.feeds.transport import FeedHttpTransport
            from sources.rss.image_fetch import WALLPAPER_USER_AGENT
            from sources.rss.json_listing import json_image_listing

            if self._feed_store is None:
                self._feed_store = FeedCacheStore(feed_store_dir(self._cache.cache_dir))
            # One naming owner (``source_health``): Settings reads these records' health by the same ids.
            source_id = (pool_source_id(pool_endpoint.source_id) if pool_endpoint is not None
                         else custom_feed_source_id(feed_url))
            provider = get_wallpaper_pool(pool_endpoint.pool_id).provider if pool_endpoint is not None else None
            timeout = float(self._timeout)
            source = FeedSource(
                FeedSourceSpec(source_id, feed_url,
                               source_cache_key(source_id), max_items=FEED_MAX_ITEMS,
                               allow_endpoint_migration=pool_endpoint is not None),
                transport_factory=lambda: FeedHttpTransport(
                    connect_timeout=min(timeout, LISTING_SOCKET_TIMEOUT_SECONDS),
                    read_timeout=min(timeout, LISTING_SOCKET_TIMEOUT_SECONDS),
                    user_agent=WALLPAPER_USER_AGENT, should_continue=self._alive),
                cache=self._feed_store,
                should_continue=self._alive,
                document_adapter=json_image_listing if provider is None else None,
                response_examiner=partial(examine_pool_response, provider=provider) if provider is not None else None,
                max_discovery_fetches=1 if provider is not None else None,
                empty_is_sound=provider is not None,
            )
            self._sources[key] = source
        elif source.spec.url != feed_url:
            # Same logical pool, new page/subject candidate. FeedSource retains
            # health but sends validators only for matching endpoint fingerprints.
            source.spec = replace(source.spec, url=feed_url)
        return source

    def _document(self, feed_url: str, *, pool_endpoint: PoolEndpoint | None = None) -> Optional[FeedDocument]:
        from core.feeds.source import FeedRefreshCancelled

        if not self._reddit_quota_allows(feed_url):
            return None
        try:
            source = self._source(feed_url, pool_endpoint=pool_endpoint)
            host = (urlparse(feed_url).hostname or "").casefold()
            if self._host_backoff_until.get(host, 0) > time.time():
                result = source.load_cached()
            else:
                self._pace(feed_url, minimum=max(HOST_MIN_INTERVAL_SECONDS, 1.5 if host == "wallhaven.cc" else 0.0))
                result = source.refresh()
            if result.failure == "HTTP 429" and result.health.backoff_until:
                self._host_backoff_until[host] = max(self._host_backoff_until.get(host, 0), result.health.backoff_until)
        except FeedRefreshCancelled:
            raise _PassStopped()
        except Exception as exc:
            logger.warning("[RSS_COORD] Feed failed %s: %s", redacted_url_for_log(feed_url), type(exc).__name__)
            return None
        if result.status not in {"available", "not_modified"}:
            logger.info("[RSS_COORD] Feed %s: %s (%s)", redacted_url_for_log(feed_url),
                        result.status, result.failure or "-")
        return result.snapshot.document if result.snapshot is not None else None

    @staticmethod
    def _reddit_quota_allows(feed_url: str) -> bool:
        """Reddit feeds share the Reddit widget's strictly enforced request quota."""
        host = (urlparse(feed_url).hostname or "").casefold()
        if host != "reddit.com" and not host.endswith(".reddit.com"):
            return True
        try:
            from core.reddit_rate_limiter import RateLimitPriority, RedditRateLimiter
            if RedditRateLimiter.should_skip_for_quota(priority=RateLimitPriority.NORMAL):
                logger.info("[RSS_COORD] Reddit feed skipped to preserve the Reddit widget's quota")
                return False
            RedditRateLimiter.record_request(namespace="rss")
        except ImportError:
            pass
        return True

    def _release_transports(self) -> None:
        """No HTTP session outlives its pass."""
        for source in self._sources.values():
            transport = getattr(source, "transport", None)
            if transport is not None:
                try:
                    transport.close()
                except Exception:
                    pass
                source.transport = None


__all__ = ["RSSCoordinator", "RSSState"]
