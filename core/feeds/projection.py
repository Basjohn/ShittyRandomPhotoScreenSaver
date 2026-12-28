"""Pure feed snapshot -> presentation projection.

This module owns *presentation policy*, not acquisition.  In particular, it
never downloads artwork and it never exposes remote image URLs as QML image
sources.  Callers may provide already-validated local artwork by item id.

Grid and List each admit validated local artwork per visible story. A story
without artwork uses its full cell for text rather than leaving an empty image
slot; one missing image must never suppress unrelated cached images. Compact
remains text-only. Geometry changes only reproject retained local identities.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .models import FeedEnclosure, FeedItem, FeedSnapshot, FeedViewMode


@dataclass(frozen=True)
class FeedDisplayRow:
    item_id: str
    title: str
    summary: str
    author: str
    action_url: str
    published_at: int | None
    image_source: str = ""
    enclosures: tuple[FeedEnclosure, ...] = ()


@dataclass(frozen=True)
class FeedDisplay:
    title: str
    home_url: str
    format: str
    view_mode: FeedViewMode
    rows: tuple[FeedDisplayRow, ...]


def ranked_image_candidates(item: FeedItem) -> tuple[str, ...]:
    """Rank advertised sources once; workers can try a smaller cached fallback.

    The transport never scrapes article pages.  This is ordering of an already
    bounded feed-advertised candidate set, not a second discovery authority.
    """
    relation_rank = {
        "media": 5, "content": 4, "enclosure": 3,
        "thumbnail": 2, "html": 1, "feed": 0,
    }

    def key(candidate):
        width = candidate.width or 0
        height = candidate.height or 0
        return (int(width >= 120 and height >= 80), width * height,
                relation_rank.get(candidate.relation, 0))

    return tuple(dict.fromkeys(candidate.url for candidate in sorted(
        item.images, key=key, reverse=True)))


def project_feed(
    snapshot: FeedSnapshot,
    *,
    view_mode: FeedViewMode,
    item_limit: int,
    show_images: bool = True,
    local_artwork_by_item: Mapping[str, str] | None = None,
) -> FeedDisplay:
    """Project one immutable feed snapshot without mutating source state."""
    if view_mode not in {"list", "grid", "compact"}:
        raise ValueError(f"unsupported feed view mode: {view_mode!r}")
    limit = max(1, min(100, int(item_limit)))
    visible = snapshot.document.items[:limit]
    local = local_artwork_by_item or {}

    requested_local = tuple(str(local.get(item.item_id, "") or "").strip() for item in visible)

    # A grid keeps every accepted local image with its stable story ID: the retained QML delegate gates loading by its own
    # visibility, so resizing never publishes the rows again or touches the source. A story without one gets a full text
    # cell, and a list row leaves no empty hole, so either may have some and not others.
    image_sources = ("",) * len(visible) if not show_images or view_mode == "compact" else requested_local

    rows = tuple(
        FeedDisplayRow(
            item_id=item.item_id,
            title=item.title,
            summary=item.summary,
            author=item.author,
            action_url=item.action_url,
            published_at=item.published_at,
            image_source=image_sources[index],
            enclosures=item.enclosures,
        )
        for index, item in enumerate(visible)
    )
    return FeedDisplay(
        title=snapshot.document.title,
        home_url=snapshot.document.home_url,
        format=snapshot.document.format,
        view_mode=view_mode,
        rows=rows,
    )
