"""Wallpaper pool: acquisition by real pixels, rejection memory, session rotation.

The two network edges are stubbed (feed documents; the per-image vetted
fetch, which has its own tests); acquisition order, admission, memory,
rotation, retirement and the pool's files and index are the real code on real
files. Requirement (3840, 2160) is the operator's 2560x1440 + 3840x2160 pair.
"""
from __future__ import annotations

from io import BytesIO
import os
import time
from types import SimpleNamespace

import pytest
from PIL import Image

import sources.rss.coordinator as coordinator_module
import sources.rss.image_fetch as image_fetch
from core.feeds.models import FeedDocument, FeedImageCandidate, FeedItem
from sources.rss.cache import RSSCache, url_key
from sources.rss.coordinator import RSSCoordinator
from sources.rss.image_fetch import WallpaperFile, WallpaperRejected

REQUIRED = (3840, 2160)
FEED_A = "https://a.example.test/feed"
FEED_B = "https://b.example.test/feed"


@pytest.fixture(autouse=True)
def _fresh_process_session(monkeypatch):
    monkeypatch.setattr(coordinator_module, "_REPLACED_THIS_PROCESS", {})
    monkeypatch.setattr(coordinator_module, "_LOADED_THIS_PROCESS", set())
    monkeypatch.setattr(coordinator_module, "HOST_MIN_INTERVAL_SECONDS", 0.0)


def _png(path, size=(16, 16)) -> None:
    # Random pixels: comfortably above the pool's "under 100 bytes is corrupt" floor.
    out = BytesIO()
    Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3)).save(out, format="PNG")
    path.write_bytes(out.getvalue())


class _Web:
    """``fetch_wallpaper`` stand-in: url -> real pixel size; records every fetch."""

    def __init__(self, sizes: dict[str, tuple[int, int]]):
        self.sizes = sizes
        self.calls: list[str] = []

    def fetch(self, url, directory, *, file_stem, still_needed, required, **_kwargs):
        self.calls.append(url)
        width, height = self.sizes[url]
        if not image_fetch.fills_displays(width, height, required):
            raise WallpaperRejected("too small", (width, height))
        path = directory / f"{file_stem}.png"
        _png(path)
        return WallpaperFile(path, width, height)


def _item(name, *candidates) -> FeedItem:
    return FeedItem(name, name, f"https://site.test/{name}",
                    images=tuple(FeedImageCandidate(url, width=w, height=h) for url, w, h in candidates))


def _coordinator(tmp_path, monkeypatch, documents, web, *, target=30):
    monkeypatch.setattr(image_fetch, "fetch_wallpaper", web.fetch)
    coordinator = RSSCoordinator(feed_urls=list(documents), cache_dir=tmp_path / "rss",
                                 target_total_images=target, required_size=REQUIRED)
    fetched_documents: list[str] = []

    def document(feed_url):
        fetched_documents.append(feed_url)
        return documents[feed_url]

    coordinator._document = document
    coordinator.fetched_documents = fetched_documents
    return coordinator


def _seed_pool(tmp_path, count, *, age_hours, size=REQUIRED, start=0):
    cache = RSSCache(cache_dir=tmp_path / "rss")
    cache.load_from_disk()
    for index in range(start, start + count):
        url = f"https://old.example.test/{index}.jpg"
        path = cache.cache_dir / f"{url_key(url)}.png"
        _png(path)
        cache.add(path, width=size[0], height=size[1], url=url, source="seed",
                  title=f"old {index}", fetched_at=time.time() - age_hours * 3600 - index)
    cache.save_state()


def test_only_images_that_fill_every_display_are_admitted_from_every_source(tmp_path, monkeypatch):
    documents = {
        FEED_A: FeedDocument("A", "", "rss20", (
            _item("a1", ("https://a.test/a1.jpg", 6000, 4000)),
            _item("a2", ("https://a.test/a2.jpg", 1920, 1080), ("https://a.test/a2-thumb.jpg", None, None)),
            _item("a3", ("https://a.test/a3.jpg", None, None)),
        )),
        FEED_B: FeedDocument("B", "", "json-listing", (
            _item("b1", ("https://b.test/b1.jpg", None, None)),
            _item("b2", ("https://b.test/b2.jpg", 3840, 2160)),
        )),
    }
    web = _Web({"https://a.test/a1.jpg": (6000, 4000), "https://a.test/a3.jpg": (1024, 683),
                "https://b.test/b1.jpg": (5000, 5000), "https://b.test/b2.jpg": (3840, 2160)})
    coordinator = _coordinator(tmp_path, monkeypatch, documents, web, target=4)
    coordinator.warm_cache()
    new = coordinator.load_sync()
    # a2 declares 1920x1080: it and its thumbnail are never fetched; a3 is fetched and refused by size.
    assert sorted(web.calls) == ["https://a.test/a1.jpg", "https://a.test/a3.jpg",
                                 "https://b.test/b1.jpg", "https://b.test/b2.jpg"]
    assert sorted(coordinator.fetched_documents) == [FEED_A, FEED_B]  # one reading of a feed serves the whole pass
    assert sorted((m.width, m.height) for m in new) == [(3840, 2160), (5000, 5000), (6000, 4000)]
    assert coordinator.cached_count == 3

    # A new session in the same pool never re-fetches the refused 1024 px image.
    monkeypatch.setattr(coordinator_module, "_REPLACED_THIS_PROCESS", {})
    documents[FEED_A] = FeedDocument("A", "", "rss20", (_item("a3", ("https://a.test/a3.jpg", None, None)),))
    second_web = _Web({})
    again = _coordinator(tmp_path, monkeypatch, documents, second_web, target=4)
    again.warm_cache()
    assert again.load_sync() == []
    assert second_web.calls == []


def test_a_full_fresh_pool_does_no_feed_or_image_work(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 30, age_hours=1)
    web = _Web({})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", ())}, web)
    assert coordinator.warm_cache() == 30
    assert coordinator.load_sync() == []
    assert coordinator.fetched_documents == [] and web.calls == []
    assert coordinator.refresh_next_sources() == []   # background top-up: nothing missing
    assert coordinator.fetched_documents == []


def _fresh_items(count, prefix="n"):
    return tuple(_item(f"{prefix}{i}", (f"https://new.test/{prefix}{i}.jpg", 4000, 3000)) for i in range(count))


@pytest.mark.parametrize("cached", [0, 3, 5, 8])
def test_settings_seed_tops_up_small_total_without_rotating_or_replacing(tmp_path, monkeypatch, cached):
    _seed_pool(tmp_path, cached, age_hours=24 * 10)
    items = _fresh_items(20)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items)}, web, target=5)
    coordinator.warm_cache()
    old_paths = {entry.path for entry in coordinator._cache._entries}
    assert len(coordinator.seed_sync()) == max(0, 5 - cached)
    assert len(web.calls) == max(0, 5 - cached)
    assert old_paths <= {entry.path for entry in coordinator._cache._entries}
    assert not coordinator_module._REPLACED_THIS_PROCESS
    assert not coordinator.take_retired_paths()
    if cached >= 5:
        assert coordinator.fetched_documents == []


def test_settings_seed_uses_usable_cache_count_and_finite_offline_opportunities(tmp_path, monkeypatch):
    from sources.rss.pools import MAX_DOCUMENTS_PER_PASS
    _seed_pool(tmp_path, 8, age_hours=1, size=(512, 512))
    urls = [f"https://feed{i}.invalid/rss" for i in range(20)]
    coordinator = _coordinator(tmp_path, monkeypatch,
                               {url: FeedDocument("empty", "", "rss20", ()) for url in urls}, _Web({}), target=5)
    assert coordinator.seed_sync() == []
    assert len(coordinator.fetched_documents) == MAX_DOCUMENTS_PER_PASS
    assert coordinator.cached_count == 8  # failed acquisition never empties old files
    assert coordinator._pass_deadline is None


def test_session_rotation_replaces_a_third_of_a_stale_pool_after_replacements_land(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 30, age_hours=24 * 5)
    items = _fresh_items(15)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items)}, web)
    coordinator.warm_cache()
    oldest = sorted(coordinator._cache.entries, key=lambda e: e.fetched_at)[:10]

    new = coordinator.load_sync()
    assert len(new) == 10 and coordinator.cached_count == 30
    retired = coordinator.take_retired_paths()
    assert sorted(retired) == sorted(str(e.path) for e in oldest)
    # Retired files stay until the next session start (they may be in history).
    assert all((tmp_path / "rss" / e.path.name).exists() for e in oldest)
    assert coordinator.take_retired_paths() == []

    # A settings rebuild in this process neither rotates again nor deletes the
    # retired files (still hidden); the next process session deletes them.
    more = _fresh_items(15, "m")
    rebuild_web = _Web({item.images[0].url: (4000, 3000) for item in more})
    rebuilt = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", more)}, rebuild_web)
    assert rebuilt.warm_cache() == 30
    assert all((tmp_path / "rss" / e.path.name).exists() for e in oldest)
    assert not ({str(m.local_path) for m in rebuilt.get_cached_images()} & set(retired))
    assert rebuilt.load_sync() == [] and rebuilt.take_retired_paths() == []
    assert rebuild_web.calls == []   # still stale, but this session already rotated

    monkeypatch.setattr(coordinator_module, "_LOADED_THIS_PROCESS", set())   # a new process
    next_session = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", ())}, _Web({}))
    assert next_session.warm_cache() == 30
    assert not any((tmp_path / "rss" / e.path.name).exists() for e in oldest)


def test_a_running_process_replaces_again_after_a_day_and_goes_on_where_a_pass_ended(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 30, age_hours=24 * 5)
    items = _fresh_items(40)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items[:4])}, web)
    coordinator.warm_cache()
    assert len(coordinator.load_sync()) == 4 and coordinator.has_replacements_due  # the source had no more
    coordinator._document = lambda url: FeedDocument("A", "", "rss20", items[4:])
    assert len(coordinator.refresh_next_sources()) == 6 and not coordinator.has_replacements_due
    assert coordinator.refresh_next_sources() == []
    now = time.time()
    monkeypatch.setattr(coordinator_module.time, "time", lambda: now + 25 * 3600)
    assert coordinator.has_replacements_due and len(coordinator.refresh_next_sources()) == 10
    assert coordinator.cached_count == 30


def test_pictures_of_a_source_no_longer_chosen_give_way_first(tmp_path, monkeypatch):
    items = _fresh_items(6)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    first = _coordinator(tmp_path, monkeypatch, {FEED_B: FeedDocument("B", "", "rss20", items)}, web, target=6)
    assert len(first.load_sync()) == 6
    now = time.time()
    monkeypatch.setattr(coordinator_module.time, "time", lambda: now + 12 * 3600)  # far from stale
    more = _fresh_items(6, "m")
    web = _Web({item.images[0].url: (4000, 3000) for item in more})
    assert not _coordinator(tmp_path, monkeypatch, {FEED_B: FeedDocument("B", "", "rss20", ())}, web, target=6).load_sync()
    changed = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", more)}, web, target=6)
    assert len(changed.load_sync()) == 2 and changed.cached_count == 6
    assert len(changed.take_retired_paths()) == 2


def test_a_replaced_picture_comes_back_only_to_fill_a_hole(tmp_path, monkeypatch):
    items = _fresh_items(3)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items)}, web, target=3)
    assert len(coordinator.load_sync()) == 3
    gone = coordinator._cache.entries[0]
    coordinator._retire([gone])
    assert coordinator._cache.save_state()
    listing = coordinator_module._Listing(FEED_A, iter(items), 9, [])
    assert coordinator._next_image(listing, FEED_A, [0], may_repeat=False) is None
    again = coordinator._next_image(listing, FEED_A, [0], may_repeat=True)
    assert again.metadata.url == gone.metadata.url
    # It is in the pool again: the next session start keeps its file.
    assert coordinator._cache.save_state()
    assert RSSCache(cache_dir=tmp_path / "rss").load_from_disk() == 3


def test_the_first_source_of_the_list_gives_the_most_pictures(tmp_path, monkeypatch):
    feeds = [f"https://feed{n}.test/x" for n in range(3)]
    documents = {url: FeedDocument("F", "", "rss20", _fresh_items(400, f"f{n}-")) for n, url in enumerate(feeds)}
    web = _Web({item.images[0].url: (4000, 3000) for document in documents.values() for item in document.items})
    monkeypatch.setattr(image_fetch, "fetch_wallpaper", web.fetch)
    monkeypatch.setattr(coordinator_module, "MAX_IMAGE_ATTEMPTS_PER_PASS", 400)
    coordinator = RSSCoordinator(feed_urls=feeds, cache_dir=tmp_path / "rss", target_total_images=300,
                                 required_size=REQUIRED, source_order=[feeds[2], feeds[0], feeds[1]])
    coordinator._draw._chance.seed(5)
    coordinator._document = lambda url: documents[url]
    coordinator._cache.cleanup = lambda: None
    coordinator.load_sync()
    given = [sum(entry.origin == url for entry in coordinator._cache.entries) for url in (feeds[2], feeds[0], feeds[1])]
    assert sum(given) == 300 and given[0] > given[1] > given[2] > 30


def test_rotation_never_shrinks_the_pool_when_replacements_fail(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 30, age_hours=24 * 5)
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", ())}, _Web({}))
    coordinator.warm_cache()
    assert coordinator.load_sync() == []
    assert coordinator.cached_count == 30 and coordinator.take_retired_paths() == []


def test_images_that_cannot_fill_the_displays_are_hidden_and_replaced(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 25, age_hours=1)
    _seed_pool(tmp_path, 5, age_hours=1, size=(1920, 1080), start=100)
    items = _fresh_items(5)
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items)}, web)
    coordinator.warm_cache()
    assert len(coordinator.get_cached_images()) == 25        # hidden before any network work
    new = coordinator.load_sync()
    assert len(new) == 5 and coordinator.cached_count == 30
    assert len(coordinator.take_retired_paths()) == 5


def test_passes_never_overlap(tmp_path, monkeypatch):
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", _fresh_items(3))},
                               _Web({}))
    assert coordinator._pass_lock.acquire(blocking=False)
    try:
        assert coordinator.refresh_next_sources() == []
        assert coordinator.fetched_documents == []
    finally:
        coordinator._pass_lock.release()


def test_engine_removes_retired_pool_images_from_its_queue():
    from engine.engine_rss import drop_retired_rss_images

    removed: list[str] = []
    engine = SimpleNamespace(
        rss_coordinator=SimpleNamespace(take_retired_paths=lambda: ["C:/pool/a.png", "C:/pool/b.png"]),
        image_queue=SimpleNamespace(remove_image=lambda path: removed.append(path) or True),
    )
    assert drop_retired_rss_images(engine) == 2
    assert removed == ["C:/pool/a.png", "C:/pool/b.png"]


# ------------------------------------------------------------------ what the first review of the order found (24 Dec)

class _Sites:
    """The pools' web behind the real ``FeedSource``: what a listing's address answers, and every address asked."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def fetch(self, url, **_kwargs):
        from core.feeds.transport import FeedHttpResponse

        self.asked.append(url)
        return FeedHttpResponse("ok", self.answer(url), url, content_type="application/json")

    def close(self):
        pass


def _pools(tmp_path, monkeypatch, selected, *, order=(), discovery="today", answer=None, target=30):
    import core.feeds.transport as transport

    sites = _Sites(answer)
    monkeypatch.setattr(transport, "FeedHttpTransport", lambda **_kwargs: sites)
    coordinator = RSSCoordinator(
        feed_urls=[], cache_dir=tmp_path / "rss", target_total_images=target, required_size=REQUIRED, source_order=order,
        pool_selection={"enabled": True, "selected": list(selected), "discovery_order": discovery})
    return coordinator, sites


def test_the_order_of_pools_reaches_the_draw(tmp_path, monkeypatch):
    """A pool's id looks like a bare host name and was once made an address on the way, so every pool lost its place."""
    order = ["bing.daily", "https://a.example.test/feed", "wallhaven.rain", "nasa.space", "wallhaven.nature"]
    coordinator = RSSCoordinator(
        feed_urls=["a.example.test/feed"], cache_dir=tmp_path / "rss", target_total_images=5, required_size=REQUIRED, source_order=order,
        pool_selection={"enabled": True, "selected": ["wallhaven.nature", "nasa.space", "wallhaven.rain", "bing.daily"], "discovery_order": "random"})
    assert coordinator._draw.sources == tuple(order)


def test_an_empty_page_is_no_failure_and_leads_to_a_nearer_page_and_then_a_longer_time(tmp_path, monkeypatch):
    import json
    from urllib.parse import parse_qs, urlparse

    from sources.rss.source_health import VALID, read_pool_health

    def answer(url):
        ask = parse_qs(urlparse(url).query)
        rows = [{"id": str(n), "purity": "sfw", "path": f"https://w.wallhaven.cc/full/aa/wallhaven-{n}.jpg", "resolution": "4000x3000",
                 "dimension_x": 4000, "dimension_y": 3000, "url": f"https://wallhaven.cc/w/{n}"} for n in range(24)]
        return json.dumps({"data": rows if ask["topRange"] == ["1M"] else []}).encode()

    coordinator, sites = _pools(tmp_path, monkeypatch, ["wallhaven.rain"], answer=answer, target=3)
    web = _Web({f"https://w.wallhaven.cc/full/aa/wallhaven-{n}.jpg": (4000, 3000) for n in range(24)})
    monkeypatch.setattr(image_fetch, "fetch_wallpaper", web.fetch)
    for _ in range(6):
        coordinator.refresh_next_sources()
        assert read_pool_health("wallhaven.rain", tmp_path / "rss").status == VALID
        if coordinator._cache.count == 3:
            break
    ranges = [parse_qs(urlparse(url).query)["topRange"][0] for url in sites.asked]
    assert coordinator._cache.count == 3 and list(dict.fromkeys(ranges)) == ["1d", "1w", "1M"], ranges


def test_dead_pictures_at_the_top_of_a_feed_do_not_keep_every_pass_from_the_rest(tmp_path, monkeypatch):
    from core.feeds.artwork_transport import ArtworkFetchError

    items = _fresh_items(30)
    dead = {item.images[0].url for item in items[:20]}
    web = _Web({item.images[0].url: (4000, 3000) for item in items})
    fetch = web.fetch

    def sometimes(url, *args, **kwargs):
        if url in dead:
            web.calls.append(url)
            raise ArtworkFetchError("HTTP 403")
        return fetch(url, *args, **kwargs)

    web.fetch = sometimes
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", items)}, web, target=5)
    for _ in range(4):
        coordinator.refresh_next_sources()
    assert coordinator._cache.count == 5 and all(web.calls.count(url) == 1 for url in dead)


def test_a_process_that_runs_for_days_deletes_what_it_retired_a_day_ago(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 6, age_hours=1)
    cache = RSSCache(cache_dir=tmp_path / "rss")
    cache.load_from_disk()
    old, new = cache.entries[:2], cache.entries[2:4]
    cache.retire(old)
    day_ago = time.time() - 25 * 3600
    cache._shown.update({entry.path.stem: day_ago for entry in old})
    cache.retire(new)
    cache.cleanup()
    assert not any(entry.path.exists() for entry in old) and all(entry.path.exists() for entry in new)
    assert cache.count == 2 and cache.save_state()
    assert all(cache.was_shown(entry.metadata.url) for entry in old)                    # still known, so it stays away


def test_a_full_pool_asks_its_sources_again_only_later_when_they_had_nothing_new(tmp_path, monkeypatch):
    _seed_pool(tmp_path, 6, age_hours=100)
    coordinator = _coordinator(tmp_path, monkeypatch, {FEED_A: FeedDocument("A", "", "rss20", ())}, _Web({}), target=6)
    assert coordinator.load_sync() == [] and coordinator._due_replacements() and not coordinator.has_replacements_due
    now = time.monotonic()
    monkeypatch.setattr(coordinator_module.time, "monotonic", lambda: now + coordinator_module.ASK_AGAIN_HOURS * 3600.0 + 1.0)
    assert coordinator.has_replacements_due


def test_a_picture_another_process_retired_stays_when_this_one_fetches_it(tmp_path):
    root, url = tmp_path / "rss", "https://old.example.test/0.jpg"
    mine = RSSCache(cache_dir=root)
    mine.load_from_disk()
    _seed_pool(tmp_path, 1, age_hours=100)
    other = RSSCache(cache_dir=root)
    other.load_from_disk()
    other.retire(other.entries)
    assert other.save_state()
    path = root / f"{url_key(url)}.png"
    mine.add(path, width=3840, height=2160, url=url, source="again", title="again")
    assert mine.save_state()
    after = RSSCache(cache_dir=root)
    assert after.load_from_disk() == 1 and path.exists()


def test_a_queue_already_past_its_cap_still_trades_one_for_one(tmp_path, monkeypatch):
    import threading
    from datetime import datetime, timedelta, timezone

    from engine import engine_rss
    from engine.image_queue import ImageQueue
    from sources.base_provider import ImageMetadata, ImageSourceType

    def picture(name, age):
        return ImageMetadata(source_type=ImageSourceType.RSS, source_id="s", image_id=name, local_path=tmp_path / f"{name}.png",
                             url=f"https://x.test/{name}", fetched_date=datetime.now(timezone.utc).replace(tzinfo=None) - age)

    queue = ImageQueue(shuffle=False)
    queue.add_images([picture(f"old{n}", timedelta(days=9)) for n in range(12)])
    monkeypatch.setattr(engine_rss, "get_rss_background_cap", lambda _engine: 8)
    monkeypatch.setattr(engine_rss, "get_rss_stale_minutes", lambda _engine: 60)
    engine = SimpleNamespace(image_queue=queue, event_system=None, rss_coordinator=None, _shutting_down=False, _rss_merge_lock=threading.Lock())
    engine_rss.merge_rss_images_from_refresh(engine, [picture(f"new{n}", timedelta()) for n in range(3)])
    names = {image.image_id for image in queue.get_all_images()}
    assert len(names) == 12 and {"new0", "new1", "new2"} <= names
