"""The overlay control glyphs (``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 6, 7 and 11): the
product's set drawn top right (the screensaver: Pause, Settings, Exit; the Dashboard adds Minimize), the theme role's
colour, held back while the Settings session's pause holds and during Edit, each click on its existing route. Minimize
hides the displays to the tray under the ``minimized`` reason; the tray's double click or Restore brings them back.

Driven on the real manager (its displays never shown); the clicks go through the scene's own lane text, lifted from
``DisplayScene.qml`` into a small window shown through keep_off_screen (never on screen)."""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine.pause_owner import PAUSE_MINIMIZED, PAUSE_SETTINGS_SESSION, PAUSE_USER, PauseOwner
from rendering.quick.overlay_controls import (CONTROL_TIPS, DASHBOARD_CONTROLS, SCREENSAVER_CONTROLS, controls_for_role,
                                              glyph_px_for_height, resolve_overlay_controls_look)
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
        assert controls_for_role(role) == DASHBOARD_CONTROLS == ("minimize", "pause", "settings", "exit")
    assert (glyph_px_for_height(2160), glyph_px_for_height(1440), glyph_px_for_height(1080)) == (30, 20, 15)
    assert set(CONTROL_TIPS) == set(DASHBOARD_CONTROLS)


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


def test_the_dashboard_role_adds_minimize(frig, monkeypatch):
    m = frig
    monkeypatch.setattr(m.manager, "_quick_window_policy",
                        lambda: QuickWindowPolicy(role=QuickWindowRole.DASHBOARD_TOOL))
    for unit in m.manager.displays:
        m.manager._apply_quick_overlay_controls(unit)
    assert {tuple(root.property("overlayControlIds")) for root in _roots(m)} == {DASHBOARD_CONTROLS}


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


def test_minimize_asks_the_engine_on_the_dashboard(frig, monkeypatch):
    m = frig
    monkeypatch.setattr(m.manager, "_quick_window_policy",
                        lambda: QuickWindowPolicy(role=QuickWindowRole.DASHBOARD_TOOL))
    minimized = []
    m.manager.minimize_requested.connect(lambda: minimized.append(True))
    m.manager._route_overlay_control(m.manager.displays[0], "minimize")
    assert minimized == [True]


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


def test_main_wires_restore_and_follows_the_minimized_reason():
    main = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "tray_icon.restore_requested.connect(_on_tray_restore)" in main
    assert "engine.restore_from_minimized()" in main
    assert "engine.pause_owner.observe(_on_pause_reason)" in main
    assert "tray.set_restorable(active)" in main


# ---------------------------------------------------------------------------------------------------- a real click

_LANE_START = "    // The overlay control glyphs (decision 7): a root sibling above PAUSED"
_LANE_END = "    Rectangle {\n        id: perfHud\n"


def _lane_text():
    qml = QML.read_text(encoding="utf-8")
    return qml[qml.index(_LANE_START):qml.index(_LANE_END)]


@pytest.fixture
def lane_scene(qt_app):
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
              "    MouseArea { anchors.fill: parent; onPressed: displayScene.below += 1 }      // a widget beneath\n"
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
