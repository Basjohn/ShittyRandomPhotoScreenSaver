"""Cards fit their own body: Friend Pulse's quiet states and the Feed Grid's story tiles.

Operator screenshot, 5 Dec: Friend Pulse's "Connect Steam in Settings" line ran over the card's bottom border (its
state stack assumed a card taller than the capacity-owned one) and Anime News' story tiles were sliced by the body
clip (a Grid row never gets less than its authored cell height, even where the body is shorter).

These measure item geometry in the real QML (no window, nothing shown); nothing asserts a default value.
"""
from __future__ import annotations

from pathlib import Path
from time import time

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem

from core.settings.default_contract import require_canonical_default
from core.steam.friend_pulse import FriendPulseSnapshot, project_friend_pulse
from core.steam.models import SteamResultStatus

pytestmark = pytest.mark.usefixtures("qt_app")
QML_ROOT = Path(__file__).resolve().parents[1] / "rendering" / "quick" / "qml"
EPS = 0.75


def _item(root: QQuickItem, object_name: str):
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        found = _item(child, object_name)
        if found is not None:
            return found
    return None


def _bottom_in(root: QQuickItem, item: QQuickItem) -> float:
    return item.mapToItem(root, 0.0, item.height()).y()


def _load(path: str, model_name: str, model):
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / path)))
    assert component.status() == QQmlComponent.Status.Ready, [e.toString() for e in component.errors()]
    root = component.createWithInitialProperties({model_name: model})
    assert isinstance(root, QQuickItem), [e.toString() for e in component.errors()]
    QQmlEngine.setObjectOwnership(root, QQmlEngine.ObjectOwnership.CppOwnership)
    return engine, component, root


# --------------------------------------------------------------------------- Friend Pulse

class _Service:
    """Activation-compatible inert Friend Pulse service: no source, network or timer."""

    def configure(self, _config): ...
    def set_thread_manager(self, _manager): ...
    def attach_consumer(self, consumer): self.consumer = consumer
    def detach_consumer(self, _consumer): ...
    def start(self): return True
    def stop(self): ...
    def refresh(self): return True
    def friend_steam_id(self, _identity): return None
    def update_visible_range(self, _first, _last): return True


def _friend_model(*, capacity: int | None, extent, status=SteamResultStatus.NOT_CONFIGURED, view_mode="rows"):
    from rendering.quick.widgets.friend_pulse import (
        FriendPulsePresentationConfig, FriendPulsePresentationModel, FriendPulsePresentationStyle)

    card = {"view_mode": view_mode}
    if capacity is not None:
        card["visible_row_capacity"] = capacity
    config = FriendPulsePresentationConfig.from_widgets_mapping({"friend_pulse": card})
    model = FriendPulsePresentationModel(
        config, FriendPulsePresentationStyle.project(config, dict(require_canonical_default("widgets.shadows"))),
        runtime_generation=1)
    model.set_runtime_service(_Service())
    model.activate(object())
    if extent is not None:
        model.set_content_extent(*extent)
    snapshot = FriendPulseSnapshot(status=status, authoritative=True)
    model.on_friend_pulse_runtime_snapshot(snapshot, project_friend_pulse(snapshot, privacy_mode="Rich", capacity=1))
    return model


def _assert_friend_quiet_state_inside_card(qt_app, model):
    engine, component, root = _load("FriendPulsePresentation.qml", "friendPulseModel", model)
    try:
        root.setWidth(model.authoredWidth)
        root.setHeight(model.authoredHeight)
        qt_app.processEvents()
        quiet = _item(root, "friendPulseQuietState")
        assert quiet is not None and quiet.isVisible()
        surface = quiet.parentItem()          # the card's own content surface
        inner_bottom = surface.height()
        assert 0.0 < inner_bottom <= model.authoredHeight + EPS
        for name in ("friendPulseQuietRing", "friendPulseQuietTitle", "friendPulseQuietMessage"):
            part = _item(quiet, name)
            assert part is not None and part.isVisible(), name
            assert part.height() > 0.0, name
            assert part.mapToItem(surface, 0.0, part.height()).y() <= inner_bottom + EPS, (
                name, part.mapToItem(surface, 0.0, part.height()).y(), inner_bottom)
            assert part.mapToItem(surface, 0.0, 0.0).y() >= -EPS, name
            right = part.mapToItem(surface, part.width(), 0.0).x()
            assert right <= surface.width() + EPS, name
        # The text fits its own box (the elide/fit rule, never a mid-line clip).
        message = _item(quiet, "friendPulseQuietMessage")
        content_height = message.property("contentHeight")
        if content_height is not None:
            assert float(content_height) <= message.height() + EPS
    finally:
        root.setParentItem(None)
        root.deleteLater()
        component.deleteLater()
        engine.deleteLater()
        model.retire()
        qt_app.processEvents()


@pytest.mark.parametrize("capacity", [1, 2, 3, 8])
@pytest.mark.parametrize("status", [SteamResultStatus.NOT_CONFIGURED, SteamResultStatus.PRIVATE,
                                    SteamResultStatus.NETWORK_ERROR])
@pytest.mark.parametrize("view_mode", ["rows", "grid"])
def test_friend_pulse_quiet_state_fits_the_capacity_owned_card(qt_app, capacity, status, view_mode):
    _assert_friend_quiet_state_inside_card(
        qt_app, _friend_model(capacity=capacity, extent=None, status=status, view_mode=view_mode))


@pytest.mark.parametrize("extent", [(600, 230), (420, 120), (420, 160), (640, 330), (900, 500), (1200, 140)])
def test_friend_pulse_quiet_state_fits_every_content_extent(qt_app, extent):
    _assert_friend_quiet_state_inside_card(qt_app, _friend_model(capacity=None, extent=extent))


# --------------------------------------------------------------------------- Feed Grid

def _news_root(*, widget_id="feeds_news_anime", extent=None, view_mode="grid", show_images=True, stories=12,
               summary="", art_dir=None):
    from core.feeds.models import FeedDocument, FeedHealth, FeedItem, FeedRefreshResult, FeedSnapshot
    from rendering.quick.widgets.feeds import FeedPresentationConfig, FeedPresentationModel, FeedPresentationStyle
    from ui.font_registration import ensure_custom_fonts

    ensure_custom_fonts()
    config = FeedPresentationConfig.from_widgets_mapping(
        {widget_id: {"enabled": True, "view_mode": view_mode, "show_images": show_images, "item_limit": stories}},
        widget_id=widget_id)
    model = FeedPresentationModel(
        config, FeedPresentationStyle.project(config, dict(require_canonical_default("widgets.shadows"))))
    model._active = True  # Test-only consumer admission; no runtime/network owner.
    now = time()
    items = tuple(FeedItem(str(i), f"Story number {i} with a title long enough to need its ellipsis in the tile",
                           f"https://example.test/{i}", author="MyAnimeList",
                           summary=summary) for i in range(stories))
    local = ()
    if art_dir is not None:
        from PySide6.QtGui import QImage
        image = QImage(64, 36, QImage.Format.Format_ARGB32)
        image.fill(0xff808080)
        paths = []
        for i in range(stories):
            path = Path(art_dir) / f"a{i}.png"
            assert image.save(str(path))
            paths.append((str(i), path.as_uri()))
        local = tuple(paths)
    model.on_feed_runtime_result(FeedRefreshResult(
        "available", FeedSnapshot(FeedDocument("MyAnimeList", "https://example.test", "rss20", items), now),
        FeedHealth(last_success_at=now), local_artwork_by_item=local), from_cache=False)
    if extent is not None:
        model.set_content_extent(*extent)
    engine, component, root = _load("FeedPresentation.qml", "feedModel", model)
    root.setWidth(model.preferredWidth)
    root.setHeight(model.preferredHeight)
    return (engine, component), model, root


EXTENTS = [(600, 230), (420, 190), (320, 180), (780, 340), (560, 260), (900, 520), (600, 420)]


@pytest.mark.parametrize("show_images", [True, False])
@pytest.mark.parametrize("extent", EXTENTS)
def test_feed_grid_tiles_fit_the_body_with_their_whole_border(qt_app, extent, show_images):
    owners, model, root = _news_root(extent=extent, show_images=show_images)
    try:
        qt_app.processEvents()
        body = _item(root, "feedBody")
        footer = _item(root, "feedOverflowSummary")
        surface = body.parentItem()
        assert 0.0 < surface.height() <= model.preferredHeight + EPS
        tiles = [t for t in (_item(root, f"feedGridCard{i}") for i in range(12)) if t is not None and t.isVisible()]
        assert tiles, "no tile admitted"
        for tile in tiles:
            top = tile.mapToItem(body, 0.0, 0.0).y()
            bottom = tile.mapToItem(body, 0.0, tile.height()).y()
            assert top >= -EPS
            assert bottom <= body.height() + EPS, (bottom, body.height())          # not sliced by the body clip
            assert tile.mapToItem(surface, 0.0, tile.height()).y() <= footer.y() + EPS   # never under the footer
            assert tile.mapToItem(surface, 0.0, tile.height()).y() <= surface.height() + EPS
        assert body.mapToItem(surface, 0.0, body.height()).y() <= footer.y() + EPS
    finally:
        root.setParentItem(None)
        root.deleteLater()
        qt_app.processEvents()


def test_feed_grid_tiles_stay_whole_across_a_continuous_height_sweep(qt_app):
    owners, model, root = _news_root(extent=(600, 230))
    try:
        for height in range(180, 560, 7):
            model.set_content_extent(600, height)
            root.setWidth(model.preferredWidth)
            root.setHeight(model.preferredHeight)
            qt_app.processEvents()
            body = _item(root, "feedBody")
            for i in range(12):
                tile = _item(root, f"feedGridCard{i}")
                if tile is None or not tile.isVisible():
                    continue
                assert tile.mapToItem(body, 0.0, tile.height()).y() <= body.height() + EPS, (height, i)
    finally:
        root.setParentItem(None)
        root.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("view_mode", ["list", "compact"])
@pytest.mark.parametrize("extent", EXTENTS)
def test_feed_list_rows_fit_the_body_too(qt_app, extent, view_mode):
    owners, model, root = _news_root(extent=extent, view_mode=view_mode)
    try:
        qt_app.processEvents()
        body = _item(root, "feedBody")
        column = _item(root, "feedBody").childItems()[0]
        for row in column.childItems():
            if row.isVisible() and row.height() > 0.0:
                assert row.mapToItem(body, 0.0, row.height()).y() <= body.height() + EPS
    finally:
        root.setParentItem(None)
        root.deleteLater()
        qt_app.processEvents()


LONG_SUMMARY = ("The full announcement runs on for several sentences so that a summary of three lines is "
                "available to fill whatever room the tile has left after its title and before its meta line.")


def _text_content_height(item) -> float:
    found = 0.0
    for child in item.childItems():
        value = child.property("contentHeight")
        if value is not None:
            found = max(found, float(value))
        found = max(found, _text_content_height(child))
    return found


def _visible_runs(root):
    found = []
    for child in root.childItems():
        if not child.isVisible():
            continue
        if child.objectName() == "shadowedText":
            found.append(child)
        found.extend(_visible_runs(child))
    return found


def _assert_tile_text_never_overlaps(tile, label):
    """No two visible text items of one tile intersect and each stays above the tile's inner bottom."""
    texts = []
    for item in _visible_runs(tile):
        if item.height() > 0.0:
            top = item.mapToItem(tile, 0.0, 0.0).y()
            # The painted run, not just its box: a Text taller than a short box still paints all its lines.
            painted = max(item.height(), _text_content_height(item))
            texts.append((str(item.property("text"))[:12], top, top + painted))
    inner_bottom = tile.height() - 1.0
    for kind, top, bottom in texts:
        assert bottom <= inner_bottom + EPS, (label, kind, bottom, inner_bottom)
        assert top >= -EPS, (label, kind, top)
    for a in range(len(texts)):
        for b in range(a + 1, len(texts)):
            ka, ta, ba = texts[a]
            kb, tb, bb = texts[b]
            assert ba <= tb + EPS or bb <= ta + EPS, (label, ka, ta, ba, kb, tb, bb)


@pytest.mark.parametrize("width", [600, 420])
@pytest.mark.parametrize("variant", ["images", "no_image_summary", "images_summary"])
def test_feed_grid_tile_text_never_overlaps_across_a_height_sweep(qt_app, tmp_path, variant, width):
    owners, model, root = _news_root(
        extent=(width, 230), show_images=variant != "no_image_summary",
        summary="" if variant == "images" else LONG_SUMMARY,
        art_dir=tmp_path if variant != "no_image_summary" else None)
    try:
        measured = 0
        for height in range(180, 560, 5):
            model.set_content_extent(width, height)
            root.setWidth(model.preferredWidth)
            root.setHeight(model.preferredHeight)
            qt_app.processEvents()
            for i in range(12):
                tile = _item(root, f"feedGridCard{i}")
                if tile is not None and tile.isVisible():
                    _assert_tile_text_never_overlaps(tile, (variant, width, height, i))
                    measured += 1
        assert measured
        # The operator's case: a card at 230 px with no image keeps its title and summary whole.
        if variant == "no_image_summary":
            model.set_content_extent(width, 230)
            root.setWidth(model.preferredWidth)
            root.setHeight(model.preferredHeight)
            qt_app.processEvents()
            tile = _item(root, "feedGridCard0")
            shown = [str(run.property("text")) for run in _visible_runs(tile)]
            assert any(text.startswith("Story number 0") for text in shown), shown
            assert LONG_SUMMARY in shown, shown
    finally:
        root.setParentItem(None)
        root.deleteLater()
        qt_app.processEvents()
