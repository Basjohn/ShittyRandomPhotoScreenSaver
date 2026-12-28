"""Native mandatory FEEDS gate: detect invalid custom QML component properties.

A source test cannot catch 'Cannot assign to non-existent property wrapMode';
load the real file through the same QQmlComponent path as QuickSceneFactory.
"""
from __future__ import annotations
from tests._pointer_cues import assert_clickable_parts_show_the_hand
from tests._invisible_windows import keep_off_screen  # real but never on screen

from pathlib import Path
from time import time

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtTest import QSignalSpy
from PySide6.QtQml import QQmlComponent, QQmlEngine

from core.settings.default_contract import require_canonical_default

pytestmark = pytest.mark.usefixtures("qt_app")
QML_ROOT = Path(__file__).resolve().parents[1] / "rendering" / "quick" / "qml"


def test_feed_presentation_qml_component_compiles_with_shadowed_text_contract(qt_app):
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / "FeedPresentation.qml")))
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()
    ]


def test_feed_article_change_defers_row_reset_until_fade_midpoint(qt_app):
    """A post-first-paint article mutation is event-staged, not abruptly reset."""
    from core.feeds.models import FeedDocument, FeedHealth, FeedItem, FeedRefreshResult, FeedSnapshot
    from rendering.quick.widgets.feeds import (
        FeedPresentationConfig, FeedPresentationModel, FeedPresentationStyle,
    )

    values = {"feeds_custom_1": {
        "enabled": True,
        "feed_url": "https://example.test/feed.xml",
        "view_mode": "grid",
        "show_images": False,
        "item_limit": 3,
    }}
    config = FeedPresentationConfig.from_widgets_mapping(values, widget_id="feeds_custom_1")
    model = FeedPresentationModel(
        config,
        FeedPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))
        ),
    )
    model._active = True  # Test-only admission; no runtime/network owner.

    def result(item_id: str, title: str) -> FeedRefreshResult:
        now = time()
        return FeedRefreshResult(
            "available",
            FeedSnapshot(
                FeedDocument(
                    "Example", "https://example.test", "rss20",
                    (FeedItem(item_id, title, f"https://example.test/{item_id}"),),
                ),
                now,
            ),
            FeedHealth(last_success_at=now),
        )

    transition_spy = QSignalSpy(model.contentTransitionRequested)
    model.on_feed_runtime_result(result("one", "First"), from_cache=False)
    assert transition_spy.count() == 0
    assert model.rowModel.rows[0].title == "First"

    model.on_feed_runtime_result(result("two", "Second"), from_cache=False)
    assert transition_spy.count() == 1
    assert model.has_pending_content_transition is True
    # The old article set stays painted until QML reaches opacity zero.
    assert model.rowModel.rows[0].title == "First"

    assert model.commitPendingContent() is True
    assert model.rowModel.rows[0].title == "Second"
    assert model.has_pending_content_transition is False
    assert model.commitPendingContent() is False




def test_feed_startup_hydration_coalesces_to_one_transition_then_arms_later_fades(qt_app):
    from core.feeds.models import FeedDocument, FeedHealth, FeedItem, FeedRefreshResult, FeedSnapshot
    from rendering.quick.widgets.feeds import (
        FeedPresentationConfig, FeedPresentationModel, FeedPresentationStyle,
    )

    values = {"feeds_custom_1": {
        "enabled": True,
        "feed_url": "https://example.test/feed.xml",
        "view_mode": "grid",
        "show_images": False,
        "item_limit": 3,
    }}
    config = FeedPresentationConfig.from_widgets_mapping(values, widget_id="feeds_custom_1")
    model = FeedPresentationModel(
        config,
        FeedPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))
        ),
    )
    model._active = True

    def result(
        item_id: str, title: str, *, settled: bool, initial_complete: bool = False
    ) -> FeedRefreshResult:
        now = time()
        return FeedRefreshResult(
            "available",
            FeedSnapshot(
                FeedDocument(
                    "Example", "https://example.test", "rss20",
                    (FeedItem(item_id, title, f"https://example.test/{item_id}"),),
                ),
                now,
            ),
            FeedHealth(last_success_at=now),
            presentation_settled=settled,
            initial_admission_complete=initial_complete,
        )

    transition_spy = QSignalSpy(model.contentTransitionRequested)
    model.on_feed_runtime_result(result("cache", "Cached", settled=True), from_cache=True)
    assert model.rowModel.rows[0].title == "Cached"

    # Even a source-level settled cache must not arm the card while the shared
    # family startup barrier is open. This is the exact staggered-startup
    # regression: otherwise each source's later network/artwork bundle becomes
    # its own 2.1-second fade.
    model.on_feed_runtime_result(result("network", "Network", settled=True), from_cache=False)
    model.on_feed_runtime_result(result("art", "Final", settled=True), from_cache=False)
    assert transition_spy.count() == 0
    assert model.rowModel.rows[0].title == "Cached"
    assert model.has_pending_content_transition is True

    model.on_feed_runtime_result(
        result("final", "Settled", settled=True, initial_complete=True),
        from_cache=False,
    )
    # Closing the family-wide startup barrier admits exactly ONE slow body
    # transition from the retained cache-first body to the final hydrated
    # aggregate.  The final rows must not snap in at full opacity, and each
    # staggered source must not own its own fade.
    assert transition_spy.count() == 1
    assert model.rowModel.rows[0].title == "Cached"
    assert model.has_pending_content_transition is True

    # QML commits the startup target only at the fade midpoint (opacity zero).
    # That commit arms ordinary later article transitions.
    assert model.commitPendingContent() is True
    assert model.rowModel.rows[0].title == "Settled"
    assert model.has_pending_content_transition is False

    model.on_feed_runtime_result(
        result("later", "Later", settled=True, initial_complete=True),
        from_cache=False,
    )
    assert transition_spy.count() == 2
    assert model.rowModel.rows[0].title == "Settled"
    assert model.has_pending_content_transition is True

    # An equivalent settled publication while QML is still fading out updates
    # the latest retained target but must not restart the 900 ms fade.
    model.on_feed_runtime_result(
        result("later", "Later", settled=True, initial_complete=True),
        from_cache=False,
    )
    assert transition_spy.count() == 2
    assert model.commitPendingContent() is True
    assert model.rowModel.rows[0].title == "Later"


def test_f3_feed_grid_uses_local_artwork_and_geometry_visible_admission(qt_app, tmp_path):
    """Load the real component, then resize a retained three-story Grid.

    The first two images are local; the third is unavailable. All three
    identities stay stable across resizing. QML only loads visible artwork,
    and the third story uses its image-free text cell.
    """
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtGui import QImage
    from core.feeds.models import (FeedDocument, FeedImageCandidate, FeedHealth,
                                    FeedItem, FeedRefreshResult, FeedSnapshot)
    from rendering.quick.widgets.feeds import (FeedPresentationConfig,
                                               FeedPresentationModel, FeedPresentationStyle)
    from time import time

    def visual(root: QQuickItem, object_name: str) -> QQuickItem | None:
        if root.objectName() == object_name:
            return root
        for child in root.childItems():
            found = visual(child, object_name)
            if found is not None:
                return found
        return None

    files = (tmp_path / "a.png", tmp_path / "b.png")
    image = QImage(32, 32, QImage.Format.Format_ARGB32)
    image.fill(0xff808080)
    assert all(image.save(str(path)) for path in files)
    values = {"feeds_custom_1": {
        "enabled": True, "feed_url": "https://example.test/feed.xml",
        "view_mode": "grid", "show_images": True, "item_limit": 3,
    }}
    config = FeedPresentationConfig.from_widgets_mapping(values, widget_id="feeds_custom_1")
    model = FeedPresentationModel(
        config,
        FeedPresentationStyle.project(
            config, dict(require_canonical_default("widgets.shadows"))
        ),
    )
    assert model.monogramSource.startswith("data:image/png;base64,")
    model._active = True  # Test-only consumer admission; no runtime/network owner.
    now = time()
    items = tuple(FeedItem(str(i), f"Photo {i}", f"https://example.test/{i}",
                           images=(FeedImageCandidate(f"https://cdn.example.test/{i}.png"),))
                  for i in range(3))
    result = FeedRefreshResult("available", FeedSnapshot(
        FeedDocument("Photos", "https://example.test", "rss20", items), now),
        FeedHealth(last_success_at=now),
        local_artwork_by_item=(("0", files[0].as_uri()), ("1", files[1].as_uri())))
    model.on_feed_runtime_result(result, from_cache=False)
    assert model.firstArtworkRowIndex == 0
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / "FeedPresentation.qml")))
    assert component.status() == QQmlComponent.Status.Ready, [
        error.toString() for error in component.errors()]
    root = component.createWithInitialProperties({"feedModel": model})
    assert isinstance(root, QQuickItem), [error.toString() for error in component.errors()]
    window = QQuickWindow()
    window.resize(400, 178)
    root.setParentItem(window.contentItem())
    keep_off_screen(window)
    window.show()
    try:
        root.setWidth(400.0)
        root.setHeight(178.0)
        qt_app.processEvents()
        # Repeater delegates belong to the visual child tree; QObject.findChild
        # is not a valid oracle for their lifetime/paint admission.
        first = visual(root, "feedGridArtwork0")
        frame = visual(root, "feedGridArtworkFrame0")
        assert first is not None and frame is not None
        assert_clickable_parts_show_the_hand(root)
        assert frame.isVisible()
        assert Path(QUrl(first.property("source")).toLocalFile()) == files[0]
        root.setHeight(620.0)  # All three image-capable rows visible; third art is missing.
        qt_app.processEvents()
        assert frame.isVisible()
        assert Path(QUrl(first.property("source")).toLocalFile()) == files[0]
        third_frame = visual(root, "feedGridArtworkFrame2")
        assert third_frame is not None and not third_frame.isVisible()
        root.setHeight(178.0)
        qt_app.processEvents()
        assert frame.isVisible()
        assert Path(QUrl(first.property("source")).toLocalFile()) == files[0]

        # FEEDS is an ordinary CUSTOM widget, not a presentation special case.
        # Outer X/Y extent and stable semantic children must use the shared
        # retained edit contracts without resetting feed rows or touching I/O.
        roles = root.property("customEditableChildRoles")
        if hasattr(roles, "toVariant"):
            roles = roles.toVariant()
        assert {role["roleId"] for role in roles} == {
            "header", "refresh", "articles", "artwork", "overflow"
        }
        rows = model.rowModel
        resets: list[bool] = []
        rows.modelReset.connect(lambda: resets.append(True))
        # Use the shared BrandedHeader item itself for CUSTOM geometry.  Its
        # inner frame is intentionally anchored at local x=0 and therefore is
        # not a valid semantic-flip position oracle.
        header = visual(root, "feedHeader")
        subtitle = visual(root, "feedHeaderSubtitle")
        refresh = visual(root, "feedRefreshTarget")
        body = visual(root, "feedBody")
        artwork = visual(root, "feedCustomArtworkRoleTarget")
        footer = visual(root, "feedOverflowSummary")
        first_card = visual(root, "feedGridCard0")
        second_card = visual(root, "feedGridCard1")
        assert all(item is not None for item in (
            header, subtitle, refresh, body, artwork, footer, first_card, second_card
        ))

        assert model.set_content_extent(900.0, 420.0)
        assert model.preferredWidth == pytest.approx(900.0)
        assert model.preferredHeight == pytest.approx(420.0)
        # One-axis changes remain independent and share the descriptor floor.
        assert model.set_content_extent(960.0, 420.0)
        assert model.preferredWidth == pytest.approx(960.0)
        assert model.preferredHeight == pytest.approx(420.0)
        assert model.set_content_extent(960.0, 520.0)
        assert model.preferredWidth == pytest.approx(960.0)
        assert model.preferredHeight == pytest.approx(520.0)
        assert model.set_content_extent(100.0, 90.0)
        assert model.preferredWidth == pytest.approx(320.0)
        assert model.preferredHeight == pytest.approx(180.0)

        model.set_content_extent(900.0, 520.0)
        # Reproduce the physical dead-strip case: a logical X/Y content box may
        # be uniformly scaled below 1.0 by the ordinary parent editor. Family
        # layout must use the authored OverlayCard content surface, never the
        # already-scaled outer OverlayWidget pixel height.
        root.setWidth(720.0)
        root.setHeight(416.0)
        qt_app.processEvents()
        assert float(root.property("presentationScale")) == pytest.approx(0.8, abs=0.01)
        assert body.parentItem() is footer.parentItem()
        assert body.y() + body.height() == pytest.approx(footer.y(), abs=1.0)
        assert footer.y() + footer.height() == pytest.approx(
            footer.parentItem().height(), abs=1.0
        )

        # Restore a 1:1 outer envelope for easy child-geometry assertions.
        root.setWidth(900.0)
        root.setHeight(520.0)
        qt_app.processEvents()
        assert subtitle.y() >= header.y() + header.height() * float(header.property("scale"))
        assert first_card.x() < second_card.x()
        # The one stable artwork edit proxy sits over real admitted artwork; it
        # is not a phantom row-0 box disconnected from the painted image.
        assert artwork.x() == pytest.approx(first_card.x() + frame.x(), abs=1.0)
        assert artwork.y() == pytest.approx(first_card.y() + frame.y(), abs=1.0)
        assert artwork.width() == pytest.approx(frame.width(), abs=1.0)
        assert artwork.height() == pytest.approx(frame.height(), abs=1.0)
        baseline = {
            "header_x": header.x(), "header_scale": float(header.property("scale")),
            "refresh_w": refresh.width(),
            "body_x": body.x(), "body_w": body.width(), "body_h": body.height(),
            "artwork_w": artwork.width(), "artwork_h": artwork.height(),
            "footer_x": footer.x(), "footer_w": footer.width(),
        }
        assert model.set_custom_child_geometry({
            "header": {"alignment": "right", "width_scale": 0.80},
            "refresh": {"width_scale": 0.80, "x_offset": -0.01},
            "articles": {
                "width_scale": 0.72, "height_scale": 0.68,
                "x_offset": 0.02, "y_offset": 0.01,
            },
            "artwork": {
                "width_scale": 0.55, "height_scale": 0.72,
                "x_offset": 0.01, "y_offset": 0.01,
            },
            "overflow": {"width_scale": 0.78, "x_offset": 0.03},
        })
        qt_app.processEvents()
        assert header.x() > baseline["header_x"]
        assert float(header.property("scale")) < baseline["header_scale"]
        assert refresh.width() < baseline["refresh_w"]
        assert bool(header.property("contentReversed")) is True
        assert refresh.x() < root.width() * 0.5
        # Header alignment is widget-wide semantic orientation. The Grid order
        # mirrors with it; only the image *placement* changes, never its pixels.
        assert first_card.x() > second_card.x()
        assert body.x() > baseline["body_x"]
        assert body.width() < baseline["body_w"]
        assert body.height() < baseline["body_h"]
        assert artwork.width() < baseline["artwork_w"]
        assert artwork.height() < baseline["artwork_h"]
        assert footer.x() > baseline["footer_x"]
        assert footer.width() < baseline["footer_w"]
        assert rows is model.rowModel and not resets
    finally:
        root.setParentItem(None)
        window.hide()
        root.deleteLater()
        window.deleteLater()
        engine.deleteLater()
        qt_app.processEvents()


def _headless_feed(values: dict, document=None):
    """The real component and model with no window (no scene graph, nothing shown)."""
    from time import time
    from core.feeds.models import FeedDocument, FeedHealth, FeedItem, FeedRefreshResult, FeedSnapshot
    from rendering.quick.widgets.feeds import (FeedPresentationConfig,
                                               FeedPresentationModel, FeedPresentationStyle)

    config = FeedPresentationConfig.from_widgets_mapping(
        {"feeds_custom_1": {"enabled": True, "feed_url": "https://example.test/feed.xml", **values}},
        widget_id="feeds_custom_1",
    )
    model = FeedPresentationModel(
        config, FeedPresentationStyle.project(config, dict(require_canonical_default("widgets.shadows"))))
    model._active = True  # Test-only consumer admission; no runtime/network owner.

    def publish(doc):
        now = time()
        model.on_feed_runtime_result(FeedRefreshResult(
            "available", FeedSnapshot(doc, now), FeedHealth(last_success_at=now)), from_cache=False)

    publish(document or FeedDocument("Publisher Title", "https://example.test", "rss20",
                                     (FeedItem("1", "Story", "https://example.test/1"),)))
    engine = QQmlEngine()
    engine.addImportPath(str(QML_ROOT))
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML_ROOT / "FeedPresentation.qml")))
    assert component.status() == QQmlComponent.Status.Ready, [e.toString() for e in component.errors()]
    root = component.createWithInitialProperties({"feedModel": model})
    assert root is not None, [e.toString() for e in component.errors()]
    # No window parent holds it, so keep it out of the JS collector.
    QQmlEngine.setObjectOwnership(root, QQmlEngine.ObjectOwnership.CppOwnership)
    root.setWidth(420.0)
    root.setHeight(320.0)
    return (engine, component), model, root, publish


def _item(root, object_name):
    if root.objectName() == object_name:
        return root
    for child in root.childItems():
        found = _item(child, object_name)
        if found is not None:
            return found
    return None


@pytest.mark.parametrize("font_size", [12, 14, 18])
def test_feed_subtitle_box_holds_its_whole_text_line_below_the_pill(qt_app, font_size):
    """The subtitle is set in points; its box must come from the real line height.

    A box computed from ``fontSize`` as pixels is shorter than the line at the
    default 14 (16.1 vs 19 logical px), so centred glyphs climbed 1.45 px out
    of it toward the pill.
    """
    from PySide6.QtGui import QFontInfo, QFontMetricsF
    from ui.font_registration import ensure_custom_fonts

    # The product's bundled Inter; the headless platform has no system fonts
    # and would otherwise give every font the same dummy line height.
    ensure_custom_fonts()
    engine, _model, root, _publish = _headless_feed({"font_family": "Inter", "font_size": font_size})
    qt_app.processEvents()
    header = _item(root, "feedHeader")
    subtitle = _item(root, "feedHeaderSubtitle")
    assert header is not None and subtitle is not None and subtitle.isVisible()
    font = subtitle.property("font")
    assert QFontInfo(font).family() == "Inter"
    line = QFontMetricsF(font).height()
    assert subtitle.height() >= line
    pill_bottom = header.y() + header.height() * header.scale()
    assert subtitle.y() - pill_bottom == pytest.approx(float(root.property("subtitleGap")))
    root.deleteLater()
    del root, engine


@pytest.mark.parametrize("title", ["Publisher Title", ""])
def test_feed_vertical_gaps_are_the_named_constants_in_the_real_layout(qt_app, title):
    """Header to subtitle and subtitle to the rule are ``subtitleGap``; the articles start ``bodyGap`` below the header block."""
    from core.feeds.models import FeedDocument, FeedItem

    engine, _model, root, _publish = _headless_feed(
        {}, FeedDocument(title, "https://example.test", "rss20", (FeedItem("1", "Story", "https://example.test/1"),)))
    qt_app.processEvents()
    area, body = _item(root, "feedHeaderArea"), _item(root, "feedBody")
    subtitle, header = _item(root, "feedHeaderSubtitle"), _item(root, "feedHeader")
    assert body.y() - (area.y() + area.height()) == pytest.approx(float(root.property("bodyGap")))
    rule = _item(root, "feedDivider")
    assert rule.y() + rule.height() < body.y()
    if title:
        assert subtitle.isVisible()
        assert rule.y() - (subtitle.y() + subtitle.height()) == pytest.approx(float(root.property("subtitleGap")))
        assert subtitle.y() - (header.y() + header.height() * header.scale()) == pytest.approx(
            float(root.property("subtitleGap")))
    else:
        assert not subtitle.isVisible()
        assert rule.y() == pytest.approx(area.y() + area.height())
    root.deleteLater()
    del root, engine


def test_feed_content_never_moves_authored_normalization_or_role_identity(qt_app):
    """Whatever a feed contains, the authored baselines and role list stay put.

    Title-less posts (derived titles), long titles, and a feed with or without
    its own title (subtitle on/off) only reflow text inside the card.
    """
    from core.feeds.models import FeedDocument, FeedItem

    engine, model, root, publish = _headless_feed({})
    qt_app.processEvents()
    baseline = (model.basePreferredWidth, model.basePreferredHeight,
                model.preferredWidth, model.preferredHeight,
                root.property("childNormalizationWidth"), root.property("childNormalizationHeight"))
    roles = [row["roleId"] for row in root.property("customEditableChildRoles").toVariant()]
    notified: list[str] = []
    for name in ("customEditableChildRoles", "childNormalizationWidth", "childNormalizationHeight",
                 "preferredContentWidth", "preferredContentHeight"):
        getattr(root, f"{name}Changed").connect(lambda *_a, n=name: notified.append(n))

    long_text = "A very long derived title from a title-less post " * 6
    for doc in (
        FeedDocument("", "https://example.test", "json11",
                     tuple(FeedItem(str(i), long_text[: 140], f"https://example.test/{i}", summary=long_text)
                           for i in range(12))),
        FeedDocument("An extremely long publisher title that must elide rather than grow anything " * 3,
                     "https://example.test", "h-feed", (FeedItem("x", "Short", "https://example.test/x"),)),
        FeedDocument("Publisher Title", "https://example.test", "rss20",
                     (FeedItem("1", "Story", "https://example.test/1"),)),
    ):
        publish(doc)
        qt_app.processEvents()
        assert (model.basePreferredWidth, model.basePreferredHeight,
                model.preferredWidth, model.preferredHeight,
                root.property("childNormalizationWidth"), root.property("childNormalizationHeight")) == baseline
    assert [row["roleId"] for row in root.property("customEditableChildRoles").toVariant()] == roles
    assert notified == []
    root.deleteLater()
    del root, engine


def _built_content_rows(root) -> dict[str, set[int]]:
    """Row indexes whose artwork/text content exists in each view's delegate tree."""
    found: dict[str, set[int]] = {"list": set(), "grid": set()}

    def walk(item):
        name = item.objectName()
        for view, prefix in (("list", "feedListArtworkFrame"), ("grid", "feedGridArtworkFrame")):
            if name.startswith(prefix) and name[len(prefix):].isdigit():
                found[view].add(int(name[len(prefix):]))
        for child in item.childItems():
            walk(child)

    walk(root)
    return found


@pytest.mark.parametrize("view_mode", ["grid", "list"])
def test_feed_builds_content_only_for_rows_the_active_view_shows(qt_app, view_mode):
    """An article commit lands mid-transition at the body fade's opacity zero.

    Building every retained story twice (List and Grid, shown or not) made that
    commit a 250 ms GUI stall. Only rows inside the active view's capacity may
    build content; the other rows and the hidden view keep only their shell.
    """
    from core.feeds.models import FeedDocument, FeedItem

    stories = 12
    document = FeedDocument("Publisher Title", "https://example.test", "rss20", tuple(
        FeedItem(str(i), f"Story {i}", f"https://example.test/{i}", summary="Summary " * 6)
        for i in range(stories)))
    engine, model, root, _publish = _headless_feed(
        {"view_mode": view_mode, "item_limit": stories}, document)
    try:
        qt_app.processEvents()
        assert model.rowModel.rowCount() == stories
        capacity_name = "visibleCapacity" if view_mode == "grid" else "listCapacity"
        capacity = int(root.property(capacity_name))
        assert 0 < capacity < stories
        hidden = "list" if view_mode == "grid" else "grid"
        # Every row keeps its delegate shell in the active view, so identities survive a resize; the hidden view
        # builds none (R-267's follow-up: 0.2-0.4 ms per shell on every article commit).
        assert _shell_count(root, view_mode) == stories
        assert _shell_count(root, hidden) == 0
        built = _built_content_rows(root)
        assert built[view_mode] == set(range(capacity))
        assert built[hidden] == set()
    finally:
        root.deleteLater()
        qt_app.processEvents()
        del root, engine


def _shell_count(root, view_mode) -> int:
    """Delegate shells one view holds (a List row's hover frame, a Grid card), shown or not."""
    prefix = "feedGridCard" if view_mode == "grid" else "feedListHoverFrame"
    count = 0

    def walk(item):
        nonlocal count
        name = item.objectName()
        if name.startswith(prefix) and name[len(prefix):].isdigit():
            count += 1
        for child in item.childItems():
            walk(child)

    walk(root)
    return count


def test_a_view_switch_moves_the_shells_to_the_new_view(qt_app):
    """A live List -> Grid edit builds Grid's shells once and releases List's (and back)."""
    from core.feeds.models import FeedDocument, FeedItem
    from rendering.quick.widgets.feeds import FeedPresentationConfig

    stories = 12
    document = FeedDocument("Publisher Title", "https://example.test", "rss20", tuple(
        FeedItem(str(i), f"Story {i}", f"https://example.test/{i}", summary="Summary " * 6)
        for i in range(stories)))
    engine, model, root, _publish = _headless_feed({"view_mode": "list", "item_limit": stories}, document)

    def switch(view_mode):
        config = FeedPresentationConfig.from_widgets_mapping(
            {"feeds_custom_1": {"enabled": True, "feed_url": "https://example.test/feed.xml",
                                "view_mode": view_mode, "item_limit": stories}},
            widget_id="feeds_custom_1",
        )
        assert model.apply_config(config) is True
        qt_app.processEvents()

    try:
        qt_app.processEvents()
        assert (_shell_count(root, "list"), _shell_count(root, "grid")) == (stories, 0)
        switch("grid")
        assert (_shell_count(root, "list"), _shell_count(root, "grid")) == (0, stories)
        capacity = int(root.property("visibleCapacity"))
        assert _built_content_rows(root) == {"list": set(), "grid": set(range(capacity))}
        switch("list")
        assert (_shell_count(root, "list"), _shell_count(root, "grid")) == (stories, 0)
        assert _built_content_rows(root) == {"list": set(range(int(root.property("listCapacity")))),
                                             "grid": set()}
    finally:
        root.deleteLater()
        qt_app.processEvents()
        del root, engine


@pytest.mark.parametrize("view_mode", ["grid", "list"])
def test_feed_rows_on_their_way_out_never_build_content(qt_app, view_mode):
    """A row the model removes gets index -1 before Qt releases its delegate.

    ``index < capacity`` held for -1, so every removed story turned visible and
    built its artwork and text just to be destroyed: replacing a 40-story feed
    cost 40 content builds, the larger part of the 156 ms article commit of 28
    Nov 23:41:21 (R-267). An article commit may build only the new rows' content.
    """
    from dataclasses import replace

    from PySide6.QtCore import SIGNAL, QObject

    from core.feeds.models import FeedDocument, FeedItem

    stories = 12
    document = FeedDocument("Publisher Title", "https://example.test", "rss20", tuple(
        FeedItem(str(i), f"Story {i}", f"https://example.test/{i}", summary="Summary " * 6)
        for i in range(stories)))
    engine, model, root, _publish = _headless_feed(
        {"view_mode": view_mode, "item_limit": stories}, document)
    try:
        qt_app.processEvents()
        capacity = int(root.property("visibleCapacity" if view_mode == "grid" else "listCapacity"))
        assert 0 < capacity < stories
        prefix = "feedGridContent" if view_mode == "grid" else "feedListContent"
        loaders = [_item(root, f"{prefix}{i}") for i in range(stories)]
        assert all(loader is not None for loader in loaders)
        loads: list[int] = []
        for i, loader in enumerate(loaders):
            QObject.connect(loader, SIGNAL("loaded()"), lambda i=i: loads.append(i))

        replacement = tuple(replace(row, item_id=f"new-{row.item_id}") for row in model.rowModel.rows)
        assert model.rowModel.replace_rows(replacement) is True
        qt_app.processEvents()

        assert loads == []
        assert _built_content_rows(root)[view_mode] == set(range(capacity))
    finally:
        root.deleteLater()
        qt_app.processEvents()
        del root, engine
