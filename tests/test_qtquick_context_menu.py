"""Phase G7 gates for the retained Quick context menu."""

from __future__ import annotations

from dataclasses import replace
from tests._invisible_windows import keep_off_screen  # real but never on screen

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QEventLoop, QObject, QPointF, QSize, QTimer, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtQuick import QQuickItem, QQuickWindow

from rendering.quick.context_menu import (
    QuickContextMenuEntry,
    QuickContextMenuModel,
    build_quick_context_menu_entries,
    project_quick_context_menu_shadow,
)
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow


def _entries(
    *,
    edit_mode: bool = False,
    layout_available: bool = True,
    pause_resumes: bool = False,
) -> tuple[QuickContextMenuEntry, ...]:
    return build_quick_context_menu_entries(
        transition_names=("Crossfade", "Wipe"),
        current_transition="Wipe",
        random_enabled=False,
        random_selectable=False,
        visualizer_modes=(("spectrum", "Spectrum"), ("bubble", "Bubble")),
        current_visualizer="bubble",
        visualizer_available=True,
        dimming_enabled=True,
        interaction_mode_enabled=False,
        interaction_mode_locked=False,
        edit_mode_active=edit_mode,
        layout_actions_available=layout_available,
        pause_resumes=pause_resumes,
    )


def test_context_menu_builder_preserves_admitted_product_structure() -> None:
    entries = _entries()
    labels = [entry.label for entry in entries]
    images = entries[0]  # one Images submenu holds every image action
    assert images.kind == "submenu"
    assert [(child.action_id, child.kind) for child in images.children] == [
        ("previous", "action"), ("next", "action"), ("save_image", "action"),
        ("ban_image", "action"), ("clear_image_bans", "action"),
    ]
    assert not {child.action_id for child in images.children} & {entry.action_id for entry in entries}
    assert "Settings" in labels
    assert "Edit Widget Layout" in labels
    assert "Save Widget Layout" not in labels
    assert labels[-1] == "Exit Screensaver"

    transition_menu = next(
        entry for entry in entries if entry.label == "Change Transition"
    )
    assert [(child.payload, child.enabled, child.checked) for child in transition_menu.children] == [
        ("Random", False, False),
        ("Crossfade", True, False),
        ("Wipe", True, True),
    ]
    visualizer_menu = next(
        entry for entry in entries if entry.label == "Change Visualizer"
    )
    assert [(child.payload, child.checked) for child in visualizer_menu.children] == [
        ("spectrum", False),
        ("bubble", True),
    ]

    active_labels = [entry.label for entry in _entries(edit_mode=True)]
    assert "Edit Widget Layout" not in active_labels
    assert "Save Widget Layout" in active_labels
    assert "Cancel Widget Layout" in active_labels
    assert "Reset To Saved Layout" in active_labels

    unavailable_labels = [
        entry.label for entry in _entries(layout_available=False)
    ]
    assert "Edit Widget Layout" not in unavailable_labels
    assert "Save Widget Layout" not in unavailable_labels



def test_context_menu_shadow_projects_global_card_direction_without_translation() -> None:
    style = project_quick_context_menu_shadow(
        {
            "enabled": True,
            "color": [10, 20, 30, 200],
            "frame_opacity": 0.5,
            "blur_radius": 22,
            "direction": "NW",
            "frame_extra_offset": 17,
            "text_enabled": True,
            "soft_text_on_light_themes": False,
            "text_opacity": 0.4,
            "text_extra_offset": 0,
            "header_enabled": True,
        }
    )

    assert style.enabled is True
    assert style.color == (10, 20, 30, 100)
    assert style.blur == 22.0
    assert (style.offset_x, style.offset_y) == (-4.0, -4.0)
    assert (
        style.extend_left,
        style.extend_top,
        style.extend_right,
        style.extend_bottom,
    ) == (17.0, 17.0, 0.0, 0.0)


def test_context_menu_qml_shadow_is_high_plane_cached_and_never_qt_translated() -> None:
    root = Path(__file__).resolve().parents[1]
    qml = (root / "rendering" / "quick" / "qml" / "ContextMenu.qml").read_text(
        encoding="utf-8"
    )
    scene = (root / "rendering" / "quick" / "qml" / "DisplayScene.qml").read_text(
        encoding="utf-8"
    )

    assert 'objectName: "retainedContextMenuShadow"' in qml
    assert "offset: Qt.vector2d(0.0, 0.0)" in qml
    assert "cached: true" in qml
    assert "contextMenuShadowEnabled" in scene
    assert "z: 300" in scene


def test_the_menus_icons_are_one_set_in_the_menus_ink(qt_app) -> None:
    """As characters they came from several fonts: specks beside the gear, a play sign half as high as the pause bars,
    and a gear that was an emoji with colours of its own."""
    from PySide6.QtGui import QImage

    from rendering.quick.menu_icons import ICON_GRID, MENU_ICONS, menu_icon_svg

    waiting, used = [*_entries(), *_entries(edit_mode=True), *_entries(pause_resumes=True)], set()
    while waiting:
        entry = waiting.pop()
        waiting.extend(entry.children)
        used.add(entry.glyph)
    assert used - {""} <= set(MENU_ICONS)
    sizes = {}
    for name in MENU_ICONS:
        picture = QImage.fromData(menu_icon_svg(name, "#be143c", 5 * ICON_GRID), "svg")
        inked = [(x, y) for x in range(picture.width()) for y in range(picture.height())
                 if picture.pixelColor(x, y).alpha() > 127]
        assert {picture.pixelColor(x, y).name() for x, y in inked if picture.pixelColor(x, y).alpha() == 255} == {"#be143c"}
        (left, right), (top, bottom) = ((min(at), max(at) + 1) for at in zip(*inked))
        middle = picture.width() / 2
        assert abs((left + right) / 2 - middle) <= 3 and abs((top + bottom) / 2 - middle) <= 3, name
        sizes[name] = ((right - left) / picture.width(), (bottom - top) / picture.height())
    assert abs(sizes["pause"][1] - sizes["resume"][1]) <= 0.02
    for name in used - {""}:
        assert 0.6 <= max(sizes[name]) <= 0.85, (name, sizes[name])


def test_a_submenu_casts_the_same_shadow_as_its_menu(qt_app) -> None:
    """The shadow shows through a translucent surface: a submenu without one was far more see-through than its menu."""
    from PySide6.QtGui import QColor

    owner = QObject()
    context, root = QuickSceneFactory(owner).create_display_root(owner=owner, screen_index=0, runtime_generation=1)
    root.setWidth(900.0)
    root.setHeight(700.0)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=owner)
    model.replace_entries(_entries())
    for name, value in (("Enabled", True), ("Color", QColor(1, 2, 3, 90)), ("Blur", 11.0), ("OffsetX", 5.0), ("OffsetY", -7.0),
                        ("ExtendRight", 3.0), ("ExtendTop", 2.0)):
        assert root.setProperty(f"contextMenuShadow{name}", value)
    root.setProperty("contextMenuModel", model)
    try:
        assert model.open_at(40.0, 40.0)
        root.findChild(QQuickItem, "retainedContextMenu").setProperty(
            "activeSubmenuIndex", next(at for at, entry in enumerate(_entries()) if entry.kind == "submenu"))
        qt_app.processEvents()
        waiting, found = [root], {}
        while waiting:
            item = waiting.pop()
            waiting.extend(item.childItems())
            if item.objectName().startswith("retainedContext") and item.isVisible():
                found[item.objectName()] = item
        for surface, shadow in ((found["retainedContextMenuSurface"], found["retainedContextMenuShadow"]),
                                (found["retainedContextSubmenu"], found["retainedContextSubmenuShadow"])):
            assert shadow.parentItem() is surface.parentItem() and shadow.z() < surface.z()
            assert (shadow.x(), shadow.y()) == (surface.x(), surface.y() - 7.0 - 2.0)
            assert (shadow.width(), shadow.height()) == (surface.width() + 5.0 + 3.0, surface.height() + 7.0 + 2.0)
            assert shadow.property("color") == QColor(1, 2, 3, 90) and shadow.property("blur") == 11.0
        root.setProperty("contextMenuShadowEnabled", False)
        assert not any(item.isVisible() for name, item in found.items() if name.endswith("Shadow"))
    finally:
        root.deleteLater()
        context.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def test_context_menu_open_close_does_not_invalidate_retained_entry_model() -> None:
    model = QuickContextMenuModel(screen_index=2, runtime_generation=7)
    entries_changed = []
    anchors_changed = []
    visibility = []
    model.entriesChanged.connect(lambda: entries_changed.append(True))
    model.anchorChanged.connect(lambda: anchors_changed.append(True))
    model.visibilityChanged.connect(visibility.append)

    assert model.replace_entries(_entries()) is True
    assert entries_changed == []          # hidden: the rows are rebuilt when it opens

    assert model.open_at(120.0, 80.0) is True
    assert len(entries_changed) == 1
    assert len(anchors_changed) == 1
    assert visibility == [True]

    # Moving an already-open menu updates only its anchor; the QML Repeater
    # must not be told its immutable entries changed.
    assert model.open_at(140.0, 90.0) is True
    assert len(entries_changed) == 1
    assert len(anchors_changed) == 2
    assert visibility == [True]

    assert model.dismiss() is True
    assert len(entries_changed) == 1
    assert visibility == [True, False]


def test_hidden_menu_defers_its_row_rebuild_to_the_next_open() -> None:
    """Audit G3a part 3: a mode change re-published every display's menu at once (50-85 ms of GUI block per switch).
    A hidden menu's changes now coalesce into one ``entriesChanged`` at its next open; an open menu updates at once;
    readers of ``entries`` always see the current rows."""
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1)
    entries_changed = []
    model.entriesChanged.connect(lambda: entries_changed.append(True))
    first, second = _entries(), _entries(edit_mode=True)

    assert model.replace_entries(first) is True
    assert model.replace_entries(second) is True
    assert entries_changed == []
    assert model.entries == [entry.as_dict() for entry in second]

    assert model.open_at(10.0, 10.0) is True
    assert len(entries_changed) == 1                     # both hidden changes, one rebuild
    assert model.replace_entries(first) is True          # while open: at once
    assert len(entries_changed) == 2
    assert model.dismiss() is True
    assert model.open_at(10.0, 10.0) is True             # nothing changed since: no rebuild
    assert len(entries_changed) == 2
    assert model.dismiss() is True
    assert model.replace_entries(first) is False         # the same rows are no change
    assert model.open_at(10.0, 10.0) is True
    assert len(entries_changed) == 2


def test_hidden_menu_shows_its_current_rows_when_it_opens(qt_app) -> None:
    """The QML rows follow a change made while hidden by the time the menu shows."""
    owner = QObject()
    factory = QuickSceneFactory(owner)
    context, root = factory.create_display_root(owner=owner, screen_index=0, runtime_generation=1)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=owner)

    def texts() -> set[str]:
        found, pending = set(), [root]
        while pending:
            node = pending.pop()
            pending.extend(node.childItems())
            text = node.property("text")
            if isinstance(text, str) and text:
                found.add(text)
        return found

    try:
        first, second = _entries(), _entries(edit_mode=True)
        new_labels = {entry.label for entry in second} - {entry.label for entry in first}
        assert new_labels
        model.replace_entries(first)
        root.setProperty("contextMenuModel", model)
        qt_app.processEvents()
        assert not new_labels & texts()
        model.replace_entries(second)
        qt_app.processEvents()
        assert not new_labels & texts()                  # hidden: not rebuilt yet
        assert model.open_at(20.0, 20.0) is True
        qt_app.processEvents()
        assert new_labels <= texts()
    finally:
        root.deleteLater()
        context.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def test_context_menu_model_admits_only_live_enabled_semantic_actions() -> None:
    model = QuickContextMenuModel(screen_index=2, runtime_generation=7)
    routed = []
    visibility = []
    model.visibilityChanged.connect(visibility.append)
    model.set_action_handler(
        lambda action_id, payload: routed.append((action_id, payload)) or True
    )
    assert model.replace_entries(_entries()) is True
    assert model.open_at(120.0, 80.0) is True
    assert visibility == [True]

    assert model.requestAction("transition", "Random", True) is False
    assert routed == []
    assert model.menuVisible is True
    assert model.requestAction("transition", "Wipe", True) is True
    assert routed == [("transition", "Wipe")]
    assert visibility == [True, False]
    assert model.menuVisible is False

    assert model.open_at(5.0, 6.0) is True
    assert model.requestAction("toggle_dimming", "", False) is True
    assert routed[-1] == ("toggle_dimming", "false")
    assert model.open_at(5.0, 6.0) is True
    assert model.requestAction("not-an-action", "", True) is False
    assert model.close() is True
    assert model.open_at(1.0, 1.0) is False


def test_scene_binds_only_matching_context_menu_generation(qt_app) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    window = QuickDisplayWindow(
        screen_index=0,
        runtime_generation=12,
        screen=screen,
        policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    factory = QuickSceneFactory()
    controller = QuickSceneController(window=window, factory=factory)
    matching = QuickContextMenuModel(
        screen_index=0,
        runtime_generation=12,
        parent=controller,
    )
    stale = QuickContextMenuModel(
        screen_index=0,
        runtime_generation=11,
        parent=controller,
    )
    try:
        root = controller.scene_root
        item = root.findChild(QQuickItem, "retainedContextMenu")
        assert item is not None
        assert controller.bind_context_menu_model(stale) is False
        assert root.property("contextMenuModel") is None
        assert controller.bind_context_menu_model(matching) is True
        assert root.property("contextMenuModel") is matching
    finally:
        controller.quiesce_for_retirement()
        window.deleteLater()
        factory.deleteLater()
        qt_app.processEvents()


def test_runtime_right_click_opens_retained_menu_and_action_closes_admission(
    qt_app,
) -> None:
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=23,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
        interaction_mode_enabled=True,
    )
    routed = []
    model = runtime.context_menu_model
    model.replace_entries(_entries())
    model.set_action_handler(
        lambda action_id, payload: routed.append((action_id, payload)) or True
    )
    runtime.window.setGeometry(0, 0, 640, 480)
    try:
        event = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(110.0, 90.0),
            QPointF(110.0, 90.0),
            Qt.MouseButton.RightButton,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
        )
        runtime.window.mousePressEvent(event)

        assert event.isAccepted() is True
        assert model.menuVisible is True
        assert model.anchorX == 110.0
        assert model.anchorY == 90.0
        assert runtime.input_controller.input_state.context_menu_active is True
        assert model.requestAction("next", "", True) is True
        assert routed == [("next", "")]
        assert model.menuVisible is False
        assert runtime.input_controller.input_state.context_menu_active is False
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_context_menu_active_clears_on_dismiss_and_retirement_close_paths(qt_app) -> None:
    # G7 close-path invariant: context_menu_active suppression must release on
    # EVERY close path, not only an action-triggered close - a stuck suppression
    # historically wedged exit/halo behavior.
    screen = qt_app.primaryScreen()
    assert screen is not None
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0,
        runtime_generation=41,
        screen=screen,
        scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
        interaction_mode_enabled=True,
    )
    model = runtime.context_menu_model
    model.replace_entries(_entries())
    model.set_action_handler(lambda action_id, payload: True)
    runtime.window.setGeometry(0, 0, 640, 480)

    def _right_click(x: float, y: float) -> None:
        event = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(x, y),
            QPointF(x, y),
            Qt.MouseButton.RightButton,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
        )
        runtime.window.mousePressEvent(event)

    try:
        # Dismiss path (click-away / Escape): suppression releases.
        _right_click(100.0, 90.0)
        assert model.menuVisible is True
        assert runtime.input_controller.input_state.context_menu_active is True
        assert model.dismiss() is True
        assert model.menuVisible is False
        assert runtime.input_controller.input_state.context_menu_active is False

        # Retirement path: menu open when input admission closes -> suppression
        # releases and stale state cannot leave it stuck active.
        _right_click(130.0, 120.0)
        assert runtime.input_controller.input_state.context_menu_active is True
        runtime.input_controller.close_input()
        assert runtime.input_controller.input_state.context_menu_active is False
    finally:
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def test_retained_context_menu_draws_real_quick_pixels_and_clamps(qt_app) -> None:
    owner = QObject()
    factory = QuickSceneFactory(owner)
    window = QQuickWindow()
    window.resize(640, 560)  # a small display that still fits the full menu
    context, root = factory.create_display_root(
        owner=owner,
        screen_index=0,
        runtime_generation=1,
    )
    root.setParent(window.contentItem())
    root.setParentItem(window.contentItem())
    root.setWidth(640.0)
    root.setHeight(560.0)
    model = QuickContextMenuModel(
        screen_index=0,
        runtime_generation=1,
        parent=owner,
    )
    model.replace_entries(_entries(edit_mode=True))
    root.setProperty("contextMenuModel", model)
    menu = root.findChild(QQuickItem, "retainedContextMenu")
    surface = root.findChild(QQuickItem, "retainedContextMenuSurface")
    assert menu is not None
    assert surface is not None
    try:
        keep_off_screen(window)
        window.show()
        assert model.open_at(635.0, 555.0) is True
        settle = QEventLoop()
        QTimer.singleShot(250, settle.quit)
        settle.exec()
        assert surface.x() >= 4.0
        assert surface.y() >= 4.0
        assert surface.x() + surface.width() <= 636.0
        assert surface.y() + surface.height() <= 556.0

        result = surface.grabToImage(
            QSize(int(surface.width()), int(surface.height()))
        )
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        result.ready.connect(loop.quit)
        timeout.start(5_000)
        loop.exec()
        timeout.stop()
        image = result.image()
        assert not image.isNull()
        visible_pixels = sum(
            image.pixelColor(x, y).alpha() > 8
            for y in range(image.height())
            for x in range(image.width())
        )
        assert visible_pixels > image.width() * image.height() * 0.5
    finally:
        window.hide()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        window.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def _ink_runs(image, top: int, bottom: int, left: int, right: int, gap: int):
    """The drawn things of one row, left to right, as (left, top, right, bottom): bright pixels, parted by ``gap``."""
    inked = [(x, y) for x in range(left, right) for y in range(top, bottom) if image.pixelColor(x, y).lightness() > 110]
    runs: list[list[int]] = []
    for x, y in inked:
        if not runs or x - runs[-1][2] > gap:
            runs.append([x, y, x, y])
        run = runs[-1]
        run[1], run[2], run[3] = min(run[1], y), x, max(run[3], y)
    return runs


@pytest.mark.parametrize("resumes", (False, True))
def test_every_glyph_stands_in_one_column_and_every_label_starts_at_one_place(qt_app, resumes) -> None:
    """Read from the drawn menu. A row with a state (Background Dimming, Interaction Mode) stands like the others."""
    owner = QObject()
    factory = QuickSceneFactory(owner)
    window = QQuickWindow()
    window.resize(640, 640)
    context, root = factory.create_display_root(owner=owner, screen_index=0, runtime_generation=1)
    root.setParent(window.contentItem())
    root.setParentItem(window.contentItem())
    root.setWidth(640.0)
    root.setHeight(640.0)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=owner)
    entries = _entries(pause_resumes=resumes)
    model.replace_entries(entries)
    root.setProperty("contextMenuModel", model)
    surface = root.findChild(QQuickItem, "retainedContextMenuSurface")
    try:
        keep_off_screen(window)
        window.show()
        assert model.open_at(20.0, 20.0) is True
        settle = QEventLoop()
        QTimer.singleShot(250, settle.quit)
        settle.exec()
        result = surface.grabToImage(QSize(int(surface.width()) * 2, int(surface.height()) * 2))
        loop = QEventLoop()
        result.ready.connect(loop.quit)
        QTimer.singleShot(5_000, loop.quit)
        loop.exec()
        image = result.image()
        assert not image.isNull()
        scale = image.width() / surface.width()                    # the display's own scale is in it
        rows, middles, columns, starts = 0, [], [], []
        pending = [surface]
        while pending:
            node = pending.pop()
            pending.extend(node.childItems())
            if node.objectName() != "retainedContextMenuRow":
                continue
            entry = entries[node.property("index")]
            if entry.kind == "separator":
                continue
            rows += 1
            place = node.mapToItem(surface, QPointF(0.0, 0.0))
            top, height = place.y() * scale, node.height() * scale
            left = place.x() * scale
            runs = _ink_runs(image, int(top + 4 * scale), int(top + height - 4 * scale),
                             int(left + 6 * scale), int(left + 150 * scale), 5 * scale)
            glyph, label = runs[0], runs[1]
            middles.append((glyph[1] + glyph[3] + 1) / 2 - (top + height / 2))
            columns.append((glyph[0] + glyph[2] + 1) / 2 - left)
            starts.append(label[0] - left)
        assert rows == sum(entry.kind != "separator" for entry in entries) >= 8
        assert max(abs(value) for value in middles) <= 1.0 * scale, middles
        assert max(columns) - min(columns) <= 1.5 * scale, columns
        assert max(starts) - min(starts) <= 1.5 * scale, starts
    finally:
        window.hide()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        window.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def test_the_bar_is_the_pointers_and_the_open_row_keeps_it(qt_app) -> None:
    """The chosen row had the bar of the row pointed at, the row whose submenu is open lost its own, and the submenu's bar
    ran into the frame on one side."""
    from PySide6.QtGui import QColor
    from PySide6.QtTest import QTest

    owner = QObject()
    window = QQuickWindow()
    window.resize(900, 700)
    context, root = QuickSceneFactory(owner).create_display_root(owner=owner, screen_index=0, runtime_generation=1)
    root.setParent(window.contentItem())
    root.setParentItem(window.contentItem())
    root.setWidth(900.0)
    root.setHeight(700.0)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=owner)
    entries = _entries()
    model.replace_entries(entries)
    root.setProperty("contextMenuModel", model)
    root.setProperty("contextMenuSelectedSurfaceColor", QColor(10, 200, 30))
    opened = next(at for at, entry in enumerate(entries) if any(child.checked for child in entry.children))
    try:
        keep_off_screen(window)
        window.show()
        assert model.open_at(20.0, 20.0)
        menu = root.findChild(QQuickItem, "retainedContextMenu")

        def shown(name) -> list:
            waiting, found = [root], []
            while waiting:
                item = waiting.pop()
                waiting.extend(item.childItems())
                if item.objectName() == name and item.isVisible():
                    found.append(item)
            return found

        def lit() -> list:
            return [row.property("index") for row in shown("retainedContextMenuRow")
                    if any(item.property("color") == QColor(10, 200, 30) for item in row.childItems())]

        assert lit() == []
        menu.setProperty("activeSubmenuIndex", opened)
        qt_app.processEvents()
        assert lit() == [opened] and shown("retainedContextSubmenuBar") == [], "what is chosen has no bar"
        submenu, = shown("retainedContextSubmenu")
        last = len(entries[opened].children) - 1
        QTest.mouseMove(window, submenu.mapToScene(QPointF(submenu.width() / 2, submenu.height() - 20.0)).toPoint())
        for _ in range(20):
            qt_app.processEvents()
        bar, = shown("retainedContextSubmenuBar")
        left = bar.mapToItem(submenu, QPointF(0.0, 0.0)).x()
        assert left == submenu.width() - left - bar.width() > 3.0, "clear of its border"
        assert lit() == [opened] and last > 0, "the pointer is in its submenu"
    finally:
        window.hide()
        root.setParentItem(None)
        root.setParent(None)
        root.deleteLater()
        context.deleteLater()
        window.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def test_a_row_that_cannot_be_used_is_faint_and_reads(monkeypatch) -> None:
    import rendering.quick.context_menu as menus
    from ui.settings_theme_spec import Rgba
    from ui.theme_semantics import composite_over, contrast_ratio
    from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

    for ink, surface in ((Rgba(70, 60, 50), Rgba(235, 230, 220, 200)), (Rgba(240, 240, 250), Rgba(20, 20, 30, 240))):
        theme = replace(DEFAULT_DARK_WIDGET_THEME, colors={
            **DEFAULT_DARK_WIDGET_THEME.colors, **{f"context.{level}.{role}": color for level in ("menu", "submenu")
                                                   for role, color in (("text", ink), ("surface", surface))}})
        monkeypatch.setattr(menus, "get_active_widget_theme", lambda theme=theme: theme)
        style, solid = menus.project_quick_context_menu_palette(), Rgba(surface.r, surface.g, surface.b)
        assert style.menu_disabled_opacity == style.submenu_disabled_opacity < 0.9
        faint = Rgba(ink.r, ink.g, ink.b, round(255 * style.menu_disabled_opacity))
        assert contrast_ratio(composite_over(faint, solid), solid) >= 3.0


def test_submenu_arrows_take_their_labels_ink(qt_app) -> None:
    # 1B.8 follow-up: the submenu arrow is part of its row's label, so it is drawn in the label's
    # ink (the theme's separate arrow tone read 1.7-3.6:1 on Polished Chrome and Pearl Blush).
    from PySide6.QtGui import QColor

    owner = QObject()
    factory = QuickSceneFactory(owner)
    context, root = factory.create_display_root(owner=owner, screen_index=0, runtime_generation=1)
    model = QuickContextMenuModel(screen_index=0, runtime_generation=1, parent=owner)
    try:
        model.replace_entries(_entries())
        root.setProperty("contextMenuModel", model)
        ink = QColor(30, 35, 39, 255)                          # a test-owned dark label ink
        root.setProperty("contextMenuTextColor", ink)
        qt_app.processEvents()
        arrows = []
        pending = [root]
        while pending:
            node = pending.pop()
            pending.extend(node.childItems())
            if node.objectName() == "retainedContextMenuSubmenuArrow":
                arrows.append(node)
        submenus = sum(1 for entry in _entries() if entry.kind == "submenu")
        assert submenus and len(arrows) >= submenus
        for arrow in arrows:
            assert arrow.property("ink") == ink
    finally:
        root.deleteLater()
        context.deleteLater()
        owner.deleteLater()
        qt_app.processEvents()


def test_quick_context_menu_has_no_settings_or_qwidget_authority() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    source = (root / "rendering" / "quick" / "context_menu.py").read_text(
        encoding="utf-8"
    )
    qml = (root / "rendering" / "quick" / "qml" / "ContextMenu.qml").read_text(
        encoding="utf-8"
    )
    # Strip QML line comments so documentation about what the menu must NOT do
    # (e.g. "never direct QWidget theme ownership") is not mistaken for real
    # authority; only actual QML code/imports/types must be free of these.
    qml_code = "\n".join(line.split("//", 1)[0] for line in qml.splitlines())
    for forbidden in ("QWidget", "QMenu", "QAction", "SettingsManager"):
        assert forbidden not in source
        assert forbidden not in qml_code
    assert "requestAction(" in qml
    assert "MouseArea" in qml
    assert "Window {" not in qml


def test_images_submenu_actions_use_the_same_admission_and_click_through_guard(qt_app, monkeypatch) -> None:
    """Nested Previous/Next/Save Image go model -> admitted action -> guarded manager route."""
    from types import SimpleNamespace
    import rendering.runtime_input as runtime_input
    from engine.display_manager import DisplayManager

    guards = []
    monkeypatch.setattr(runtime_input, "suppress_runtime_pointer_input",
                        lambda ms, reason: guards.append((ms, reason)))
    from tests._display_manager_doubles import bare_display_manager, display_unit_double

    emitted = []
    manager = bare_display_manager(
        previous_requested=SimpleNamespace(emit=lambda: emitted.append("previous")),
        next_requested=SimpleNamespace(emit=lambda: emitted.append("next")),
        save_image_requested=SimpleNamespace(emit=lambda index: emitted.append(("save_image", index))),
    )
    unit = display_unit_double(screen_index=1)
    owner = QObject()
    model = QuickContextMenuModel(screen_index=1, runtime_generation=1, parent=owner)
    model.replace_entries(_entries())
    model.set_action_handler(lambda action, payload: DisplayManager._handle_quick_context_action(manager, unit, action, payload))
    for action in ("save_image", "previous", "next"):
        assert model.open_at(10.0, 10.0) is True
        assert model.requestAction(action, "", True) is True
        assert not model.menuVisible  # dismissed like any row
    assert emitted == [("save_image", 1), "previous", "next"]
    assert [reason for _ms, reason in guards] == ["context_menu_action"] * 3


def test_double_right_edit_shortcut_dismisses_menu_before_starting_editor(monkeypatch) -> None:
    from types import SimpleNamespace
    import rendering.runtime_input as runtime_input
    from engine.display_manager import DisplayManager

    from tests._display_manager_doubles import bare_display_manager, display_runtime_double, display_unit_double

    order: list[object] = []
    model = SimpleNamespace(dismiss=lambda: order.append("dismiss") or True)
    unit = display_unit_double(display_runtime_double(context_menu_model=model))
    manager = bare_display_manager(
        # Edit is entered on the display the shortcut came from (plan 1B.1).
        _start_quick_custom_layout_session=lambda entry: order.append("start") or entry is unit
    )
    guards: list[tuple[int, str]] = []
    monkeypatch.setattr(
        runtime_input,
        "suppress_runtime_pointer_input",
        lambda ms, reason: guards.append((ms, reason)),
    )

    assert DisplayManager._start_quick_custom_layout_from_shortcut(manager, unit) is True
    assert order == ["dismiss", "start"]
    assert guards == [(700, "double_right_edit")]
