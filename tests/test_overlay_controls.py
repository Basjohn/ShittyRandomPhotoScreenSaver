"""The overlay control glyphs (``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 6, 7 and 11): the
product's set drawn top right (Pause, Settings, Exit on both products), the theme role's colour, held back while the
Settings session's pause holds and during Edit, each click on its existing route. Minimize is parked, built but drawn
by no product (``Docs/Future_Work/Minimize_Options.md``); its kept code (the engine's hide to the tray under the
``minimized`` reason, the tray's double click and Restore) keeps its tests until the operator chooses an option.

Driven on the real manager (its displays never shown; the one test that needs a drawn scene uses the native core's
hidden host, ``HiddenDisplayHost``); the clicks go through the scene's own lane text, lifted from
``DisplayScene.qml`` into a small window shown through keep_off_screen (never on screen)."""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.pause_owner import PAUSE_MINIMIZED, PAUSE_SETTINGS_SESSION, PAUSE_USER, PauseOwner
from rendering.quick.overlay_controls import (CONTROL_TIPS, DASHBOARD_CONTROLS, PARKED_CONTROLS, SCREENSAVER_CONTROLS,
                                              controls_for_role, glyph_px_for_height, resolve_overlay_controls_look)
from rendering.quick.state import QuickWindowPolicy, QuickWindowRole
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_paused_overlay import _roots
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)

QML_DIR = Path(__file__).resolve().parents[1] / "rendering" / "quick" / "qml"
QML = QML_DIR / "DisplayScene.qml"


def _owner(m):
    return m.rig.engine.pause_owner


# ---------------------------------------------------------------------------------------------------- the look owner


def test_the_set_is_the_products_and_the_size_scales_with_the_display():
    assert controls_for_role(QuickWindowRole.SCREENSAVER) == SCREENSAVER_CONTROLS == ("pause", "settings", "exit")
    for role in (QuickWindowRole.DASHBOARD_SPLASH, QuickWindowRole.DASHBOARD_TOOL):
        assert controls_for_role(role) == DASHBOARD_CONTROLS == ("pause", "settings", "exit")   # Minimize parked
    assert PARKED_CONTROLS == ("minimize",)
    assert (glyph_px_for_height(2160), glyph_px_for_height(1440), glyph_px_for_height(1080)) == (30, 20, 15)
    assert set(CONTROL_TIPS) == set(DASHBOARD_CONTROLS) | set(PARKED_CONTROLS)


def test_the_colour_is_the_themes_role_else_white(monkeypatch):
    assert resolve_overlay_controls_look(theme=None).color == (255, 255, 255, 255)
    assert resolve_overlay_controls_look(theme=None).opacity == 0.6
    import ui.widget_visual_roles as roles

    asked = []

    def _resolve(theme, role, fallback):
        asked.append(role)
        return SimpleNamespace(color=SimpleNamespace(as_tuple=lambda: (10, 20, 30, 255)))

    monkeypatch.setattr(roles, "resolve_widget_visual_color", _resolve)
    assert resolve_overlay_controls_look(theme=object()).color == (10, 20, 30, 255)
    assert asked == ["overlay.control.glyph"]
    assert "overlay.control.glyph" in roles.WIDGET_THEME_OPTIONAL_COLOR_ROLES


# ---------------------------------------------------------------------------------------------------- the real manager


def test_every_display_draws_the_products_set_with_its_tips_and_the_roles_colour(frig):
    from ui.widget_theme_active import get_active_widget_theme

    roots = _roots(frig)
    assert len(roots) == 2
    expected = resolve_overlay_controls_look(theme=get_active_widget_theme())
    for root in roots:
        assert list(root.property("overlayControlIds")) == list(SCREENSAVER_CONTROLS)   # no Minimize on the saver
        assert dict(root.property("overlayControlTips")) == CONTROL_TIPS
        color = root.property("overlayControlColor")
        assert (color.red(), color.green(), color.blue(), color.alpha()) == expected.color
        assert root.property("overlayControlOpacity") == pytest.approx(0.6)
        assert root.property("overlayControlsHeld") is False


def test_the_dashboard_role_draws_the_same_set_while_minimize_is_parked(frig, monkeypatch):
    m = frig
    monkeypatch.setattr(m.manager, "_quick_window_policy",
                        lambda: QuickWindowPolicy(role=QuickWindowRole.DASHBOARD_TOOL))
    for unit in m.manager.displays:
        m.manager._apply_quick_overlay_controls(unit)
    assert {tuple(root.property("overlayControlIds")) for root in _roots(m)} == {("pause", "settings", "exit")}


def test_the_settings_sessions_pause_holds_the_glyphs_back(frig):
    m = frig
    _owner(m).set_reason(PAUSE_USER, True)                           # another reason holds nothing back
    assert {root.property("overlayControlsHeld") for root in _roots(m)} == {False}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)
    assert {root.property("overlayControlsHeld") for root in _roots(m)} == {True}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, False)
    assert {root.property("overlayControlsHeld") for root in _roots(m)} == {False}


def test_pause_toggles_the_user_reason_and_resumes_like_paused(frig):
    m = frig
    unit = m.manager.displays[0]
    m.manager._route_overlay_control(unit, "pause")
    assert _owner(m).state.reasons == {PAUSE_USER}
    m.manager._route_overlay_control(unit, "pause")                   # shown as Resume: the one manual resume
    assert _owner(m).state.reasons == frozenset()


def test_the_p_key_is_the_glyphs_toggle_on_every_display(frig):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    m = frig
    first, second = m.manager.displays[:2]

    def press(unit, **kw):
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_P, Qt.KeyboardModifier.NoModifier, "p", kw.get("repeat", False))
        return unit.runtime._input.handle_key_press(event)

    assert press(first) is True
    assert _owner(m).state.reasons == {PAUSE_USER}
    assert press(first, repeat=True) is True                          # held down: one press, one toggle
    assert _owner(m).state.reasons == {PAUSE_USER}
    press(second)                                                     # resumes from any display
    assert _owner(m).state.reasons == frozenset()
    _owner(m).set_reason("auto_idle", True)
    press(first)                                                      # an AUTO-PAUSE is resumed, never doubled
    assert _owner(m).state.reasons == frozenset()
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)
    press(first)
    assert _owner(m).state.reasons == {PAUSE_SETTINGS_SESSION}        # only its close ends that one


def test_a_click_while_settings_holds_or_on_a_glyph_not_drawn_changes_nothing(frig):
    m = frig
    unit = m.manager.displays[0]
    minimized = []
    m.manager.minimize_requested.connect(lambda: minimized.append(True))
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)
    m.manager._route_overlay_control(unit, "pause")                   # a late click after Settings took over
    assert _owner(m).state.reasons == {PAUSE_SETTINGS_SESSION}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, False)
    m.manager._route_overlay_control(unit, "minimize")                # the saver draws no Minimize
    m.manager._route_overlay_control(unit, "unknown")
    assert minimized == [] and _owner(m).state.reasons == frozenset()


def test_settings_and_exit_take_the_context_menus_own_route(frig, monkeypatch):
    m = frig
    unit = m.manager.displays[0]
    routed = []
    monkeypatch.setattr(m.manager, "_handle_quick_context_action",
                        lambda display, action, payload: routed.append((display, action, payload)) or True)
    m.manager._route_overlay_control(unit, "settings")
    m.manager._route_overlay_control(unit, "exit")
    assert routed == [(unit, "settings", ""), (unit, "exit", "")]


def test_a_minimize_click_on_the_dashboard_reaches_nothing_while_parked(frig, monkeypatch):
    m = frig
    monkeypatch.setattr(m.manager, "_quick_window_policy",
                        lambda: QuickWindowPolicy(role=QuickWindowRole.DASHBOARD_TOOL))
    minimized = []
    m.manager.minimize_requested.connect(lambda: minimized.append(True))
    m.manager._route_overlay_control(m.manager.displays[0], "minimize")
    assert minimized == [] and _owner(m).state.reasons == frozenset()


def test_the_scenes_signal_reaches_the_route_through_the_live_unit(frig):
    m = frig
    root = _roots(m)[1]
    root.overlayControlClicked.emit("pause")
    assert _owner(m).state.reasons == {PAUSE_USER}


# ---------------------------------------------------------------------------------------------------- Minimize, Restore


def test_minimize_pauses_before_it_hides_and_restore_shows_before_it_resumes():
    from engine.screensaver_engine import ScreensaverEngine

    events: list = []
    owner = PauseOwner()
    owner.observe(lambda reason, active: events.append((reason, active)))
    engine = SimpleNamespace(pause_owner=owner, display_manager=SimpleNamespace(
        hide_all=lambda: events.append("hide"), show_all=lambda: events.append("show")))
    ScreensaverEngine._on_minimize_requested(engine)
    assert events == [(PAUSE_MINIMIZED, True), "hide"]
    ScreensaverEngine._on_minimize_requested(engine)                  # already minimized: nothing
    assert len(events) == 2
    assert ScreensaverEngine.restore_from_minimized(engine) is True
    assert events[2:] == ["show", (PAUSE_MINIMIZED, False)]
    assert ScreensaverEngine.restore_from_minimized(engine) is False  # not minimized: nothing
    assert len(events) == 4
    owner.set_reason(PAUSE_USER, True)                                # a manual resume never clears Minimize
    owner.set_reason(PAUSE_MINIMIZED, True)
    owner.manual_resume()
    assert owner.reasons == {PAUSE_MINIMIZED}


@pytest.fixture
def tray(qt_app, monkeypatch):
    from PySide6.QtWidgets import QSystemTrayIcon

    from ui.system_tray import ScreensaverTrayIcon

    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: False))   # never shown
    icon = ScreensaverTrayIcon(qt_app)
    try:
        yield icon
    finally:
        icon.deleteLater()


def test_the_tray_restores_by_double_click_or_restore_which_shows_only_while_minimized(tray):
    from PySide6.QtWidgets import QSystemTrayIcon

    assert not tray.isVisible()
    restores = []
    tray.restore_requested.connect(lambda: restores.append(True))
    actions = {action.text(): action for action in tray.contextMenu().actions() if action.text()}
    assert list(actions) == ["Restore", "Settings", "Exit"]
    assert not actions["Restore"].isVisible()
    tray.set_restorable(True)
    assert actions["Restore"].isVisible()
    actions["Restore"].trigger()
    tray._on_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
    tray._on_activated(QSystemTrayIcon.ActivationReason.Trigger)      # a single click opens nothing
    tray._on_activated(QSystemTrayIcon.ActivationReason.Context)
    assert restores == [True, True]
    tray.set_restorable(False)
    assert not actions["Restore"].isVisible()


def test_a_runs_tray_icon_goes_the_runs_ways_and_restores_only_while_minimized(tray, qt_app, monkeypatch):
    from engine.application_kernel import ApplicationKernel
    from ui import system_tray

    monkeypatch.setattr(system_tray, "ScreensaverTrayIcon", lambda *_args: tray)
    gone = []

    def fails():
        gone.append("Settings")
        raise RuntimeError("a way that fails takes no other with it")

    kernel = ApplicationKernel()
    kernel.show_tray(qt_app, open_settings=fails, stop=lambda: gone.append("Exit"),
                     restore=lambda: gone.append("Restore"))
    actions = {action.text(): action for action in tray.contextMenu().actions() if action.text()}
    kernel.pause_owner.set_reason(PAUSE_USER, True)
    assert not actions["Restore"].isVisible()
    kernel.pause_owner.set_reason(PAUSE_MINIMIZED, True)
    assert actions["Restore"].isVisible()
    for name in ("Restore", "Settings", "Exit"):
        actions[name].trigger()
    assert gone == ["Restore", "Settings", "Exit"]
    kernel.pause_owner.set_reason(PAUSE_MINIMIZED, False)
    assert not actions["Restore"].isVisible()


# ---------------------------------------------------------------------------------------------------- a real click

_LANE_START = "    // The overlay control glyphs (decision 7): a root sibling above PAUSED"
_LANE_END = "    // The click or wheel that only woke the displays"           # takenInputShield: test_waking_input.py's


def _lane_text():
    qml = QML.read_text(encoding="utf-8")
    return qml[qml.index(_LANE_START):qml.index(_LANE_END)]


_MOUSE_AREA_BENEATH = "    MouseArea { anchors.fill: parent; onPressed: displayScene.below += 1 }      // a widget beneath\n"
# The cards' own handler kind: a passive TapHandler, which an exclusive grab above must also keep from acting.
_TAP_HANDLER_BENEATH = "    Item { anchors.fill: parent; TapHandler { onPressedChanged: if (pressed) displayScene.below += 1 } }\n"


@pytest.fixture
def lane_scene(qt_app):
    yield from _lane(qt_app, _MOUSE_AREA_BENEATH)


@pytest.fixture
def lane_scene_tap(qt_app):
    yield from _lane(qt_app, _TAP_HANDLER_BENEATH)


def _lane(qt_app, beneath):
    """The lane (lifted from DisplayScene.qml) over a widget's MouseArea, in a window that is shown, exposed and fed real
    input but never appears on screen. The base URL is the scene's folder, so HoverGlyphReveal resolves as it does."""
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    from tests._invisible_windows import keep_off_screen

    source = ("import QtQuick\nItem {\n    id: displayScene\n    width: 800; height: 450\n"
              "    property bool pausedInputAdmitted: true\n    property bool pausedResumable: false\n"
              "    property var overlayControlIds: [\"minimize\", \"pause\", \"settings\", \"exit\"]\n"
              "    property var overlayControlTips: ({\"minimize\": \"MINIMIZE\", \"pause\": \"PAUSE\","
              " \"settings\": \"SETTINGS\", \"exit\": \"EXIT\"})\n"
              "    property color overlayControlColor: \"white\"\n    property real overlayControlOpacity: 0.6\n"
              "    property bool overlayControlsHeld: false\n    property string clicked: \"\"\n    property int below: 0\n"
              "    signal overlayControlClicked(string controlId)\n"
              "    onOverlayControlClicked: function(controlId) { clicked += controlId + \" \" }\n"
              + beneath +
              "    Item { id: customLayoutOverlay; objectName: \"customLayoutOverlay\"; property bool editActive: false }\n"
              + _lane_text() + "}\n")
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(QByteArray(source.encode("utf-8")), QUrl.fromLocalFile(str(QML_DIR / "OverlayControlsTest.qml")))
    root = component.create()
    assert root is not None, [error.toString() for error in component.errors()]
    window = QQuickWindow()
    window.resize(800, 450)
    root.setParentItem(window.contentItem())
    keep_off_screen(window)
    window.show()
    _wait(qt_app, window.isExposed, "the off-screen window was never exposed")
    try:
        yield SimpleNamespace(app=qt_app, window=window, root=root, engine=engine)
    finally:
        window.close()
        root.deleteLater()
        window.deleteLater()


def _wait(app, condition, message, seconds=10.0):
    deadline = time.monotonic() + seconds                              # a guard only: it fails loudly
    while not condition():
        assert time.monotonic() < deadline, message
        app.processEvents()
        time.sleep(0.01)


def _item(scene, name):
    """By objectName through the visual tree (a Repeater's delegates are child items, not QObject children)."""
    pending = [scene.root]
    while pending:
        item = pending.pop()
        if item.objectName() == name:
            return item
        pending.extend(item.childItems())
    raise AssertionError(name)


def _centre(item):
    from PySide6.QtCore import QPoint, QPointF

    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    return QPoint(round(point.x()), round(point.y()))


def _hover_then_click(scene, name):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    lane = _item(scene, "overlayControls")
    glyph = _item(scene, name)
    QTest.mouseMove(scene.window, QPoint(790, 4))                    # into the corner
    target = _centre(glyph)
    QTest.mouseMove(scene.window, target)
    if lane.property("admitted"):
        _wait(scene.app, lambda: lane.property("presence") >= 0.99, "the corner never revealed the glyphs")
    QTest.mouseClick(scene.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target)
    scene.app.processEvents()


def test_the_corner_reveals_the_glyphs_and_a_click_emits_its_id_and_goes_no_further(lane_scene):
    scene = lane_scene
    row = _item(scene, "overlayControlRow")
    assert row.property("opacity") == 0.0                             # hidden until the corner is hovered
    glyph = _item(scene, "overlayControl_pause")
    assert glyph.width() == pytest.approx(30 * 450 / 2160 * scene.window.devicePixelRatio()
                                          / scene.window.devicePixelRatio(), abs=1.0)
    _hover_then_click(scene, "overlayControl_pause")
    assert scene.root.property("clicked").split() == ["pause"]
    assert scene.root.property("below") == 0
    assert row.property("opacity") > 0.5
    _hover_then_click(scene, "overlayControl_minimize")
    assert scene.root.property("clicked").split() == ["pause", "minimize"]


@pytest.mark.parametrize("gate", ["input", "held", "edit"])
def test_a_closed_gate_settings_hold_or_edit_leaves_the_corner_to_what_is_beneath(lane_scene, gate):
    scene = lane_scene
    if gate == "input":
        scene.root.setProperty("pausedInputAdmitted", False)
    elif gate == "held":
        scene.root.setProperty("overlayControlsHeld", True)
    else:
        _item(scene, "customLayoutOverlay").setProperty("editActive", True)
    _hover_then_click(scene, "overlayControl_pause")
    assert scene.root.property("clicked") == ""
    assert scene.root.property("below") == 1                          # the press reached the widget beneath
    assert _item(scene, "overlayControlRow").property("opacity") == 0.0


def test_pause_reads_resume_while_a_click_resumes(lane_scene):
    scene = lane_scene
    glyph = _item(scene, "overlayControl_pause")
    assert glyph.property("tipText") == "PAUSE" and not glyph.property("resumes")
    scene.root.setProperty("pausedResumable", True)
    assert glyph.property("tipText") == "RESUME" and glyph.property("resumes")
    assert _item(scene, "overlayControl_settings").property("resumes") is False


def test_the_lane_is_hosted_above_paused_below_the_menu_with_no_timer():
    lane = _lane_text()
    assert "z: 260" in lane and "Timer {" not in lane and "onFrameSwapped" not in lane
    assert "readonly property bool consumesDoubleClick: true" in lane
    assert "HoverGlyphReveal {" in lane
    qml = QML.read_text(encoding="utf-8")
    assert qml.index(_LANE_START) > qml.index('objectName: "settingsPausedOverlay"')   # a root sibling after PAUSED


# ---------------------------------------------------------------------------------------------------- hover Edit glyphs
#
# The hover Edit glyphs (close, restore, lock, the transfer arrows, the Visualizer's
# Rotate) each open Edit, which is refused while paused or with the displays off, so they fade out there instead of
# offering a click that does nothing.


def _cards(unit):
    host = unit.runtime.scene_controller._ordinary_widget_host
    return [widget.item for widget in host._live if widget.is_qt_alive]


def _held(m):
    return ({unit.runtime.scene_controller._hover_edit_held for unit in m.manager.displays},
            {bool(item.property("hoverEditHeld")) for unit in m.manager.displays for item in _cards(unit)})


def test_a_pause_or_the_displays_off_hold_every_cards_hover_edit_glyphs(frig):
    m = frig
    assert any(_cards(unit) for unit in m.manager.displays)
    assert _held(m) == ({False}, {False})
    _owner(m).set_reason(PAUSE_USER, True)
    assert _held(m) == ({True}, {True})
    _owner(m).set_reason(PAUSE_USER, False)
    assert _held(m) == ({False}, {False})
    m.manager.set_display_power(False, generation=1)
    assert _held(m) == ({True}, {True})
    m.manager.set_display_power(True, generation=2)
    assert _held(m) == ({False}, {False})


@pytest.fixture
def edit_glyphs(qt_app):
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(QByteArray(b"import QtQuick\nWidgetHoverEditGlyphs { width: 300; height: 200; admitted: true;"
                                 b" hovered: true; canLock: true }\n"),
                      QUrl.fromLocalFile(str(QML_DIR / "HeldTest.qml")))
    item = component.create()
    assert item is not None, [error.toString() for error in component.errors()]
    try:
        yield SimpleNamespace(app=qt_app, item=item)
    finally:
        item.deleteLater()


def test_the_hold_fades_the_glyphs_out_and_refuses_their_click_at_once(edit_glyphs):
    scene = edit_glyphs
    _wait(scene.app, lambda: scene.item.property("opacity") >= 0.93, "the glyphs never faded in")
    assert scene.item.property("enabled")
    scene.item.setProperty("held", True)
    assert not scene.item.property("enabled")                         # no click from the first frame
    assert scene.item.property("visible") and scene.item.property("opacity") > 0.5   # a fade, never a vanish
    _wait(scene.app, lambda: scene.item.property("opacity") <= 0.0, "the glyphs never faded out")
    scene.item.setProperty("held", False)
    _wait(scene.app, lambda: scene.item.property("opacity") >= 0.93, "the glyphs never came back")


@pytest.mark.parametrize("gate", ["input", "held", "edit"])
def test_a_gate_closing_under_a_resting_pointer_fades_the_lane_and_pins_nothing(lane_scene, gate):
    """The 14 Dec audit's finding 9, probed: a glyph's MouseArea disabled under a resting pointer (Ctrl released, the cog
    opening Settings, Edit opening) keeps Qt's containsMouse until the pointer next moves. That is harmless: the dwell
    reads glyph hover only while the corner is hovered, so the lane still fades out, and the next move clears it."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    scene = lane_scene
    lane = _item(scene, "overlayControls")
    reveal = _item(scene, "overlayControlsReveal")
    QTest.mouseMove(scene.window, QPoint(790, 4))
    QTest.mouseMove(scene.window, _centre(_item(scene, "overlayControl_settings")))
    _wait(scene.app, lambda: lane.property("presence") >= 0.99, "the corner never revealed the glyphs")
    _wait(scene.app, lambda: reveal.property("glyphHovered"), "no glyph hover")
    _set_gate(scene, gate, closed=True)
    _wait(scene.app, lambda: lane.property("presence") <= 0.0, "the lane stayed pinned under the resting pointer")
    assert _item(scene, "overlayControlRow").property("opacity") == 0.0
    QTest.mouseMove(scene.window, QPoint(400, 300))                   # away, then the gate reopens
    scene.app.processEvents()
    assert not reveal.property("glyphHovered")
    _set_gate(scene, gate, closed=False)
    QTest.mouseMove(scene.window, QPoint(790, 4))                     # the corner, off every glyph
    _wait(scene.app, lambda: lane.property("presence") >= 0.99, "the corner never revealed the glyphs again")
    assert not reveal.property("glyphHovered")


def _set_gate(scene, gate, *, closed):
    if gate == "input":
        scene.root.setProperty("pausedInputAdmitted", not closed)
    elif gate == "held":
        scene.root.setProperty("overlayControlsHeld", closed)
    else:
        _item(scene, "customLayoutOverlay").setProperty("editActive", closed)
    scene.app.processEvents()


def test_a_tap_handler_beneath_never_acts_on_a_glyphs_click_and_takes_the_corner_when_the_gate_is_closed(lane_scene_tap):
    scene = lane_scene_tap
    _hover_then_click(scene, "overlayControl_exit")
    assert scene.root.property("clicked").split() == ["exit"]
    assert scene.root.property("below") == 0
    _set_gate(scene, "input", closed=True)                            # the control: the handler does take a press
    _hover_then_click(scene, "overlayControl_exit")
    assert scene.root.property("clicked").split() == ["exit"]
    assert scene.root.property("below") == 1


def test_pause_and_resume_arm_the_shared_pointer_guard_at_the_click(frig, monkeypatch):
    import rendering.runtime_input as runtime_input

    armed = []
    monkeypatch.setattr(runtime_input, "suppress_runtime_pointer_input",
                        lambda ms, *, reason: armed.append((ms, reason)))
    m = frig
    m.manager._route_overlay_control(m.manager.displays[0], "pause")
    m.manager._route_overlay_control(m.manager.displays[0], "pause")
    assert armed == [(700, "overlay_control")] * 2


def test_the_manager_draws_the_themes_own_colour(frig, monkeypatch):
    import ui.widget_visual_roles as roles

    m = frig
    monkeypatch.setattr(roles, "resolve_widget_visual_color",
                        lambda theme, role, fallback: SimpleNamespace(color=SimpleNamespace(as_tuple=lambda: (9, 8, 7, 200))))
    for unit in m.manager.displays:
        m.manager._apply_quick_overlay_controls(unit)
    for root in _roots(m):
        color = root.property("overlayControlColor")
        assert (color.red(), color.green(), color.blue(), color.alpha()) == (9, 8, 7, 200)


def test_a_card_admitted_while_paused_is_born_with_its_hover_edit_glyphs_held(frig):
    from tests.test_settings_live_family_presence_l3a import _INSTANCE, _SWITCH, _bound, _close, _session
    from tests.test_settings_live_family_presence_l3a import _start_without_the_instance

    m = frig
    _start_without_the_instance(m)
    _owner(m).set_reason(PAUSE_MINIMIZED, True)                       # a pause no session takes over
    _session(m, _SWITCH, True)
    _close(m.rig)                                                     # the admission: still paused
    assert _owner(m).state.reasons == {PAUSE_MINIMIZED}
    admitted = [presentation for presentation in _bound(m, _INSTANCE)]
    assert admitted and all(presentation is not None for presentation in admitted)
    assert all(presentation.item.property("hoverEditHeld") is True for presentation in admitted)


@pytest.fixture
def hidden_display(qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost
    from tests.test_visualizer_glyph_row import HEIGHT, WIDTH

    host = HiddenDisplayHost(WIDTH, HEIGHT, dpr=1.0)
    try:
        yield host
    finally:
        host.close()


def test_the_visualizer_bound_after_the_hold_takes_it_on_its_edit_glyphs_and_rotate_and_not_on_studio(hidden_display):
    from tests.test_visualizer_glyph_row import _named, _offer, _ordinary

    display = hidden_display
    display.scene.set_hover_edit_held(True)                           # before the Visualizer binds: the bind stamps it
    _ordinary(display)
    _offer(display, reset=True, expand=True, studio=True, rotate=True)
    assert display.scene._visualizer_root.property("hoverEditHeld") is True
    assert _named(display, "visualizerRotateGlyph").property("held") is True
    assert _named(display, "visualizerStudioGlyph").property("held") is False
    assert _named(display, "visualizerHoverEditGlyphs").property("held") is True
    display.scene.set_hover_edit_held(False)
    assert _named(display, "visualizerRotateGlyph").property("held") is False
    assert _named(display, "visualizerHoverEditGlyphs").property("held") is False
    # Rotate's click gate (its hover cannot be driven in the hidden host, so its binding is read).
    qml = (QML_DIR / "VisualizerPresentation.qml").read_text(encoding="utf-8")
    assert "&& cameraResetHover.hovered && !held && opacity > 0.05" in qml
    ordinary = (QML_DIR / "OverlayWidget.qml").read_text(encoding="utf-8")
    assert "held: overlayWidget.hoverEditHeld" in ordinary[ordinary.index('objectName: "ordinaryHoverEditGlyphs"'):][:300]
