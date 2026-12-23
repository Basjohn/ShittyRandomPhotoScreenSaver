"""Fetch fresh headlines for a showcase, once, when the operator asks: the button of Border Studio's Showcase page.

The app's own caches hold only the feeds the operator's cards show just now; a show of ten slides needs more. This reads
the publishers of the news kinds a public picture may show (``showcase_text.FIT_NEWS``: those selected in the operator's
own settings, and the ticked extras) through the app's own feed reader (``core.feeds``: one bounded request for each feed,
then the pictures its stories name), into the tool's own folder ``.artifacts/scratch/showcase_cache/headlines``. The app's
caches and settings are not touched, and nothing runs this by itself. Wiping the folder only means asking again.

``PY tools/showcase_headlines.py [--also KEY ...]`` does the same from a command line.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Callable, Collection, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import showcase_text  # noqa: E402


def wanted(widgets: Mapping[str, Any], also: Collection[str] = ()) -> list:
    """The feeds to read: (``FeedSourceSpec``) of every selected publisher of a kind that may be shown."""
    from core.feeds.config import CustomFeedConfig
    from core.feeds.news import NEWS_CATEGORIES, NewsFeedConfig

    specs = [provider.source_spec() for category in NEWS_CATEGORIES
             if category.category in showcase_text.FIT_NEWS or category.widget_id in also
             for provider in NewsFeedConfig.from_mapping(category.widget_id, widgets.get(category.widget_id)).providers]
    for card in showcase_text.CUSTOM_CARDS:
        config = CustomFeedConfig.from_mapping(card, widgets.get(card))
        if config.configured and f"custom:{config.feed_url}" in also:
            specs.append(config.source_spec())
    return list({spec.cache_key: spec for spec in specs}.values())


def fetch(root: Path, widgets: Mapping[str, Any], also: Collection[str] = (), *, transport=None,
          fetch_image: Callable[[str], bytes] | None = None, notify: Callable[[str], None] = print,
          cancelled: Callable[[], bool] = lambda: False) -> int:
    """Read every wanted feed once into ``root`` (shaped like the app's cache folder); returns how many answered."""
    from core.feeds.artwork import FeedArtworkCache
    from core.feeds.artwork_transport import fetch_artwork_bytes
    from core.feeds.cache import FeedCacheStore
    from core.feeds.source import FeedSource
    from core.feeds.transport import FeedHttpTransport

    folder = Path(root) / "feeds"
    store, artwork = FeedCacheStore(folder), FeedArtworkCache(folder / "artwork")
    own = transport is None
    transport = transport or FeedHttpTransport(should_continue=lambda: not cancelled())
    picture = fetch_image or (lambda url: fetch_artwork_bytes(url, still_needed=lambda: not cancelled(), max_seconds=7.5))
    answered, specs = 0, wanted(widgets, also)
    try:
        for number, spec in enumerate(specs, 1):
            if cancelled():
                break
            source = FeedSource(spec, transport=transport, cache=store)
            result = source.refresh()
            if result.snapshot is None or result.failure:
                notify(f"{number}/{len(specs)} {spec.display_name}: no answer ({result.failure or 'nothing in it'})")
                continue
            answered += 1
            items = result.snapshot.document.items
            pictures = 0
            try:
                warm = artwork.warm(items, fetch_bytes=picture, still_needed=lambda: not cancelled())
                pictures = len(warm.files_by_item)
                from dataclasses import replace

                source.persist_artwork_bindings(replace(result, artwork_files_by_item=tuple(warm.files_by_item.items())))
            except (OSError, ValueError, RuntimeError) as exc:       # headlines are of use without pictures
                notify(f"{spec.display_name}: pictures stopped ({type(exc).__name__})")
            notify(f"{number}/{len(specs)} {spec.display_name}: {len(items)} headlines, {pictures} with a picture")
    finally:
        if own:
            transport.close()
    return answered


def main(argv=None) -> int:
    from tools import showcase_core

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--also", nargs="*", default=(), metavar="KEY", help="sources left out by default, to read too")
    args = parser.parse_args(argv)
    try:
        library = showcase_core.Library()
    except showcase_core.ShowcaseError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    answered = fetch(showcase_core.headlines_folder(), library.widgets, args.also)
    print(f"{answered} feeds answered: {showcase_core.headlines_folder()}")
    return 0 if answered else 3


if __name__ == "__main__":
    raise SystemExit(main())
