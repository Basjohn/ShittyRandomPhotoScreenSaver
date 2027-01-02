"""In Edit a framed 3D scene is moved by the held right button, as outside Edit, and turned by its Orbit glyph.

Real window events on the production card (``tests/test_framed_scene_input.card``), its real scene, owner and Settings.
The routing of the right button itself is ``tests/test_visualizer_held_right_pan.py``'s."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtQuick import QQuickItem

from core.settings.visualizer_mode_registry import (
    build_visualizer_mode_activation,
    get_visualizer_mode_descriptor,
    get_visualizer_view_pose_keys,
    iter_visualizer_mode_descriptors,
)
from tests import test_framed_scene_input as framed
from tests._invisible_windows import keep_off_screen
from tests.test_framed_scene_input import card, drag, point  # noqa: F401
from tests.test_visualizer_edit_footprint import _reveal_parent_chrome

pytestmark = pytest.mark.qt
FRAMED = tuple(d.mode_id for d in iter_visualizer_mode_descriptors() if d.scene_transform_settings)
WAY = QPointF(40.0, 20.0)
LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def scene_of(request, monkeypatch, qt_app):
    """The card in a mode, and Edit opened on it as the product shows it."""
    def build(mode: str = framed.MODE):
        monkeypatch.setattr(framed, "MODE", mode)
        card = request.getfixturevalue("card")  # noqa: F811
        if not get_visualizer_mode_descriptor(mode).scene_transform_settings:
            card.manager.visualizer_view.admit_input(card.unit)
        del card.manager.visualizer_edit_frame.refresh              # the real frame, which the fixture stands in for
        scene, view = card.scene, card.manager.visualizer_view
        scene.custom_layout_visualizer_orbit_requested.connect(view.orbit_by_edit_drag)
        scene.custom_layout_visualizer_orbit_finished.connect(view.save)
        scene.custom_layout_selection_changed.connect(card.manager.visualizer_edit_frame.refresh)
        return card

    return build


def _edit(card, qt_app):  # noqa: F811
    assert card.layout.start()
    item = card.layout.session.items()[0]
    card.layout.session.select_item(item)
    keep_off_screen(card.window)
    card.window.show()
    qt_app.processEvents()
    card.manager.visualizer_edit_frame.refresh()
    qt_app.processEvents()
    return item


def _named(card, name: str) -> QQuickItem:  # noqa: F811
    found, rest = None, [card.scene.scene_root]
    while rest:
        item = rest.pop()
        if item.objectName() == name + "-spotify_visualizer":
            assert found is None, name
            found = item
        rest.extend(item.childItems())
    assert found is not None, name
    return found


def _pose(card) -> dict:  # noqa: F811
    state = card.visualizer.controller.presentation_state
    return {key: getattr(state, "_" + key) for key in get_visualizer_view_pose_keys(framed.MODE)}


def _stored(card) -> dict:  # noqa: F811
    section = card.settings.get("widgets.spotify_visualizer")
    return {key: section[key] for key in get_visualizer_view_pose_keys(framed.MODE)}


def _turn_by_glyph(card, qt_app) -> None:  # noqa: F811
    at = SimpleNamespace(window=card.window, qt_app=qt_app)
    drag(card, _reveal_parent_chrome(at, _named(card, "customLayoutOrbit")), WAY, button=LEFT)


@pytest.mark.parametrize("mode", FRAMED)
def test_the_orbit_glyph_turns_a_framed_scene_and_leaves_its_card(scene_of, qt_app, mode):
    card = scene_of(mode)  # noqa: F811
    item = _edit(card, qt_app)
    before, rect = _pose(card), item.current_global_rect
    _turn_by_glyph(card, qt_app)
    after, turning = _pose(card), set(get_visualizer_mode_descriptor(mode).view_orbit_settings)
    assert {key for key in after if after[key] != before[key]} == turning
    assert item.current_global_rect == rect and card.window.mouseGrabberItem() is None
    assert len(card.writes) == 1 and _stored(card) == pytest.approx(after)


def test_a_flat_mode_offers_no_orbit_glyph(scene_of, qt_app):
    card = scene_of("spectrum")  # noqa: F811
    _edit(card, qt_app)
    assert _named(card, "customLayoutRestoreSize").isVisible()
    assert not _named(card, "customLayoutOrbit").isVisible()


_GLYPHS = ("customLayoutOrbit", "customLayoutRestoreSize", "customLayoutClose", "customLayoutChildEditLock",
           "customLayoutPresetControls", "customLayoutRotateContent", "customLayoutTransferLeft",
           "customLayoutTransferRight")


def test_the_orbit_glyph_covers_no_other_glyph_on_the_smallest_card(scene_of, qt_app):
    card = scene_of()  # noqa: F811
    item = _edit(card, qt_app)
    for _ in range(200):
        if not card.layout.resize_wheel(item, -120):
            break
        card.layout.session.notify_item_changed(item)
    qt_app.processEvents()
    _reveal_parent_chrome(SimpleNamespace(window=card.window, qt_app=qt_app), _named(card, "customLayoutOrbit"))
    root, shown = card.scene.scene_root, {}
    for name in _GLYPHS:
        glyph = _named(card, name)
        if glyph.isVisible():
            shown[name] = glyph.mapRectToItem(root, QRectF(0, 0, glyph.width(), glyph.height()))
    orbit = shown.pop("customLayoutOrbit")
    assert len(shown) >= 3
    assert {name: rect for name, rect in shown.items() if rect.intersects(orbit)} == {}


@pytest.mark.parametrize("ending", ("save", "cancel", "undo"))
def test_a_view_moved_in_edit_is_stored_at_once_and_no_end_of_edit_takes_it_back(scene_of, qt_app, ending):
    card = scene_of()  # noqa: F811
    before = _pose(card)
    _edit(card, qt_app)
    drag(card, point(card), WAY)
    _turn_by_glyph(card, qt_app)
    moved = _pose(card)
    assert {key for key in moved if moved[key] != before[key]} >= {
        *get_visualizer_mode_descriptor(framed.MODE).view_orbit_settings, "shockwave_grid_scene_pan_x"}
    assert len(card.writes) == 2 and _stored(card) == pytest.approx(moved)
    assert card.layout.save() if ending == "save" else card.layout.cancel() if ending == "cancel" else \
        not card.layout.undo_last_change()
    assert _pose(card) == moved and _stored(card) == pytest.approx(moved)


def test_fullscreen_edit_moves_the_picture_by_the_held_right_button(scene_of, qt_app):
    from core.settings.fullscreen_overlays import canonical_fullscreen_overlays

    card = scene_of()  # noqa: F811
    assert card.visualizer.full_display.set_expanded_display(True)
    card.visualizer.full_display.reapply()
    assert card.layout.start_fullscreen(card.unit, canonical_fullscreen_overlays())
    menus = []
    card.unit.runtime.input_controller.context_menu_requested.connect(menus.append)
    before = _pose(card)
    drag(card, point(card), WAY)
    assert _pose(card)["shockwave_grid_scene_pan_x"] > before["shockwave_grid_scene_pan_x"]
    assert menus == [] and len(card.writes) == 1
    drag(card, point(card), QPointF(1.0, 0.0))                       # no drag: a click
    assert len(menus) == 1 and len(card.writes) == 1


def test_fullscreen_edit_turns_the_picture_by_the_held_left_button(scene_of, qt_app):
    """There is no frame and no glyph there; outside Edit the same drag turns it."""
    from core.settings.fullscreen_overlays import canonical_fullscreen_overlays

    card = scene_of()  # noqa: F811
    assert card.visualizer.full_display.set_expanded_display(True)
    card.visualizer.full_display.reapply()
    assert card.layout.start_fullscreen(card.unit, canonical_fullscreen_overlays())
    keep_off_screen(card.window)
    card.window.show()
    qt_app.processEvents()
    saves = []
    card.scene.custom_layout_save_requested.connect(lambda: saves.append(1))
    before = _pose(card)
    middle = QPointF(card.window.width() / 2, card.window.height() / 2)      # the card is as large as the display, its window here is not
    drag(card, middle, QPointF(1.0, 0.0), button=LEFT)               # no drag: a click
    assert _pose(card) == before and card.writes == []
    drag(card, middle, WAY, button=LEFT)
    after = _pose(card)
    assert {key for key in after if after[key] != before[key]} == set(
        get_visualizer_mode_descriptor(framed.MODE).view_orbit_settings)
    assert len(card.writes) == 1 and _stored(card) == pytest.approx(after) and saves == []
    assert card.layout.cancel() and not card.scene.custom_layout_overlay.item.property("dragTurnsView")


@pytest.mark.parametrize("interaction", (False, True), ids=("no Halo", "a Halo"))
def test_the_pointer_hides_while_it_pans_in_edit_and_the_cards_hand_is_back_after(scene_of, qt_app, interaction):
    """Let go, it stayed blank over the card until the next press."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    card = scene_of()  # noqa: F811
    _edit(card, qt_app)
    card.unit.runtime._auxiliary.resume()
    card.unit.runtime.input_controller.set_interaction_mode_enabled(interaction)
    at, window = point(card).toPoint(), card.window

    def shape():
        qt_app.processEvents()
        return window.cursor().shape()

    def becomes(wanted) -> bool:
        """The Halo fades to it in steps of its own timer."""
        return any(shape() is wanted or QTest.qWait(20) for _ in range(100))

    QTest.mouseMove(window, at)
    hand = shape()
    assert hand is Qt.CursorShape.OpenHandCursor
    QTest.mousePress(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, at)
    QTest.mouseMove(window, at + QPoint(20, 5))
    QTest.mouseMove(window, at + QPoint(40, 10))
    assert becomes(Qt.CursorShape.BlankCursor)
    QTest.mouseRelease(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, at + QPoint(40, 10))
    QTest.mouseMove(window, at + QPoint(45, 12))
    assert becomes(hand)


def test_edit_and_a_change_of_kind_end_a_direct_session_by_its_save(scene_of):
    """It is open beyond its one call only where its Save was refused (a mode was on its way)."""
    card = scene_of()  # noqa: F811
    card.settings.set("widgets.spotify_visualizer.mode_activation", build_visualizer_mode_activation(("sphere", framed.MODE)))
    edit = card.manager.layout_edit
    assert edit.begin_gesture() and card.layout.is_direct
    assert edit.start(card.unit) and card.layout.is_editing and card.layout.cancel()
    assert edit.begin_gesture() and card.layout.is_direct
    card.manager.visualizer_change.request_mode("sphere")
    assert not card.layout.is_active


@pytest.mark.parametrize("mode", FRAMED)
def test_reset_camera_brings_a_changed_scene_scale_back(scene_of, mode):
    """Nothing in the saver sets the scale any more, so Reset Camera must be able to undo one that was changed."""
    from core.settings.framed_camera import home_view
    from core.settings.visualizer_presets import get_active_preset_index
    from tests._scene_pose import put_scene

    card = scene_of(mode)  # noqa: F811
    view, key = card.manager.visualizer_view, get_visualizer_mode_descriptor(mode).scene_transform_settings[0]
    home = home_view(mode, get_active_preset_index(card.settings, mode))[key]
    put_scene(card.visualizer.controller.presentation_state, mode, {key: home * 1.1})
    assert view.store(mode, _pose(card)) and _stored(card)[key] == pytest.approx(home * 1.1)
    view.reset()
    assert _pose(card)[key] == pytest.approx(home) and _stored(card)[key] == pytest.approx(home)
