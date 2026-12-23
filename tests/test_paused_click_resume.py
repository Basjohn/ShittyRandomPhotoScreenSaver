"""Clicking PAUSED resumes (``Pause_Controls_and_Hidden_Work.md``, decision 17): the PAUSED box takes a left click
while a user or AUTO-PAUSE reason holds and the Settings session's does not, and only where clicks reach the scene at
all (interaction mode or Ctrl, the widgets' own gate). The click is the one manual resume, like Space, and goes no
further. Driven on the real manager; the click goes through a display's own window (never shown)."""
from __future__ import annotations

import pytest

from engine.pause_owner import PAUSE_AUTO_TIME, PAUSE_SETTINGS_SESSION, PAUSE_USER
from tests._display_manager_doubles import step_fade
from tests.test_paused_float import QML
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_paused_overlay import PAUSED_FADE_MS, _overlay, _roots
from tests.test_settings_session_l2_journal import rig  # noqa: F401  (fixture)


def _resumable(m):
    return {bool(root.property("pausedResumable")) for root in _roots(m)}


def _owner(m):
    return m.rig.engine.pause_owner


def _shown(m, *reasons):
    """Paused for ``reasons``, the overlay fully in."""
    from tests.test_paused_resume_glow import _real_timings

    _real_timings(m)
    for reason in reasons:
        _owner(m).set_reason(reason, True)
    fade = m.manager._settings_paused_fade
    if fade is not None:
        step_fade(fade, PAUSED_FADE_MS)
    assert _overlay(m) == {1.0}


def _admit_clicks(m, on=True):
    """Interaction mode, as the Display tab or the context menu sets it, pushed to every display's input."""
    m.manager._set_quick_interaction_mode_enabled(on)
    for unit in m.manager.displays:
        unit.runtime.scene_controller.apply_input_state(unit.runtime.input_controller.input_state)


# ---------------------------------------------------------------------------------------------------- who may resume


@pytest.mark.parametrize("reasons, expected", [
    ((PAUSE_USER,), True),
    ((PAUSE_AUTO_TIME,), True),
    ((PAUSE_SETTINGS_SESSION,), False),
    ((PAUSE_USER, PAUSE_SETTINGS_SESSION), False),                  # Settings' pause is never resumed by hand
])
def test_a_click_resumes_only_while_a_user_or_auto_reason_holds_and_settings_does_not(frig, reasons, expected):
    m = frig
    assert _resumable(m) == {False}
    for reason in reasons:
        _owner(m).set_reason(reason, True)
    assert _resumable(m) == {expected}


def test_the_flag_follows_every_reason_change_not_only_the_pause_edge(frig):
    m = frig
    _owner(m).set_reason(PAUSE_USER, True)
    assert _resumable(m) == {True}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)               # paused already: no edge, still projected
    assert _resumable(m) == {False}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, False)               # Settings took the user's pause over: resumed
    assert _resumable(m) == {False}
    _owner(m).set_reason(PAUSE_USER, True)
    assert _resumable(m) == {True}



def test_an_unchanged_answer_writes_nothing(frig, monkeypatch):
    """Only a change reaches the displays: another manual reason, or a display power edge, writes nothing."""
    m = frig
    writes = []
    for unit in m.manager.displays:
        monkeypatch.setattr(unit.runtime.scene_controller, "set_paused_resumable",
                            lambda resumable, _w=writes: _w.append(resumable) or True)
    _owner(m).set_reason(PAUSE_USER, True)
    _owner(m).set_reason(PAUSE_AUTO_TIME, True)                      # still resumable: nothing written
    assert writes == [True] * len(m.manager.displays)
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)
    assert writes[-1] is False and len(writes) == 2 * len(m.manager.displays)

def test_the_route_resumes_like_space_and_a_late_click_changes_nothing(frig):
    m = frig
    unit = m.manager.displays[0]
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, True)
    m.manager._route_paused_click(unit)                               # Settings holds: nothing
    assert _owner(m).state.reasons == {PAUSE_SETTINGS_SESSION}
    _owner(m).set_reason(PAUSE_SETTINGS_SESSION, False)
    _owner(m).set_reason(PAUSE_USER, True)
    m.manager._route_paused_click(unit)
    assert _owner(m).state.reasons == frozenset()
    m.manager._route_paused_click(unit)                               # a late click after the resume
    assert _owner(m).state.reasons == frozenset()


# ---------------------------------------------------------------------------------------------------- the input gate


def test_clicks_are_admitted_only_in_interaction_mode_or_with_ctrl(frig):
    m = frig
    roots = _roots(m)
    _admit_clicks(m, False)
    assert {bool(r.property("pausedInputAdmitted")) for r in roots} == {False}
    _admit_clicks(m, True)
    assert {bool(r.property("pausedInputAdmitted")) for r in roots} == {True}
    _owner(m).set_reason(PAUSE_USER, True)
    assert {bool(r.property("pausedClickResumes")) for r in roots} == {True}
    _admit_clicks(m, False)
    assert {bool(r.property("pausedClickResumes")) for r in roots} == {False}


def test_the_scene_takes_input_only_while_a_click_resumes_or_the_shield_is_up_with_the_widgets_pattern():
    qml = QML.read_text(encoding="utf-8")
    overlay = qml[qml.index('objectName: "settingsPausedOverlay"'):]
    assert "enabled: displayScene.pausedClickResumes || displayScene.pausedShieldUp" in overlay[:400]
    hover = qml[qml.index('objectName: "pausedResumeHover"'):]
    tap = qml[qml.index('objectName: "pausedResumeTap"'):]
    assert "enabled: displayScene.pausedClickResumes" in hover[:200] and "Qt.PointingHandCursor" in hover[:200]
    assert "enabled: displayScene.pausedClickResumes" in tap[:300]
    assert "gesturePolicy: TapHandler.WithinBounds" in tap[:300]            # an exclusive grab: the click stops here
    assert "acceptedButtons: Qt.LeftButton" in tap[:300]
    assert "Timer" not in qml[qml.index("signal pausedResumeClicked"):qml.index("signal pausedResumeClicked") + 60]


# ---------------------------------------------------------------------------------------------------- a real click
#
# A display's own window is never shown in tests, and an unshown QQuickWindow delivers no pointer input (nor does the
# native hidden host), so the click is proven in two parts: the scene's own handler text under real QTest input in a
# small window shown through keep_off_screen (never on screen), and the scene's signal through the real manager.

_HANDLERS_START = "            // The widgets' click pattern on the PAUSED box"


def _handlers_text():
    qml = QML.read_text(encoding="utf-8")
    start = qml.index(_HANDLERS_START)
    tap = qml.index('objectName: "pausedResumeTap"', start)
    end = qml.index("\n            }\n", tap) + len("\n            }\n")
    return qml[start:end]


def _shield_text():
    qml = QML.read_text(encoding="utf-8")
    start = qml.rindex("        MouseArea {\n", 0, qml.index('objectName: "pausedShield"'))
    return qml[start:qml.index("\n        }\n", start) + len("\n        }\n")]


@pytest.fixture
def click_scene(qt_app):
    """The shield and the PAUSED box's own handlers (lifted from DisplayScene.qml) over a widget's MouseArea, in a window that is
    shown, exposed and fed real input but never appears on screen."""
    import time

    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    from tests._invisible_windows import keep_off_screen

    source = ("import QtQuick\nItem {\n    id: displayScene\n    width: 400; height: 300\n"
              "    property bool pausedClickResumes: true\n    property bool pausedShieldUp: true\n"
              "    property int resumes: 0\n    property int below: 0\n"
              "    signal pausedResumeClicked()\n    onPausedResumeClicked: resumes += 1\n"
              "    MouseArea {\n        anchors.fill: parent; acceptedButtons: Qt.AllButtons       // a widget beneath\n"
              "        onPressed: displayScene.below += 1\n        onDoubleClicked: displayScene.below += 1\n"
              "        onWheel: displayScene.below += 1\n    }\n"
              "    TapHandler { onTapped: displayScene.below += 1 }                            // and one by handler\n"
              "    readonly property bool hoverBelow: cardHover.hovered || glyphArea.containsMouse\n"
              "    Item {\n        anchors.fill: parent                                   // a card: PAUSED's sibling, as in the scene\n"
              "        HoverHandler { id: cardHover }\n"
              "        MouseArea { id: glyphArea; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }\n    }\n"
              "    Item {\n        id: settingsPausedOverlay\n        anchors.fill: parent\n"
              "        enabled: displayScene.pausedClickResumes || displayScene.pausedShieldUp\n"
              + _shield_text() +
              "        Item {\n            id: pausedIndicator\n            x: 100; y: 100; width: 160; height: 60\n"
              + _handlers_text() + "        }\n    }\n}\n")
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(QByteArray(source.encode("utf-8")), QUrl())
    root = component.create()
    assert root is not None, [error.toString() for error in component.errors()]
    window = QQuickWindow()
    window.resize(400, 300)
    root.setParentItem(window.contentItem())
    keep_off_screen(window)
    window.show()
    deadline = time.monotonic() + 10.0              # a guard only: it fails loudly
    while not window.isExposed():
        assert time.monotonic() < deadline, "the off-screen window was never exposed"
        qt_app.processEvents()
        time.sleep(0.01)
    try:
        yield window, root
    finally:
        window.close()
        root.deleteLater()
        window.deleteLater()


def _click(window, x, y):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y))


def test_a_click_on_paused_emits_the_resume_and_goes_no_further(click_scene):
    from PySide6.QtCore import QObject, Qt

    window, root = click_scene
    hover = root.findChild(QObject, "pausedResumeHover")
    assert hover.property("cursorShape") == Qt.CursorShape.PointingHandCursor
    _click(window, 180, 130)                                         # on PAUSED
    assert (root.property("resumes"), root.property("below")) == (1, 0)
    _click(window, 20, 20)                                           # off PAUSED: the dim has it
    assert (root.property("resumes"), root.property("below")) == (1, 0)


def test_no_card_beneath_paused_is_hovered_and_paused_itself_still_is(click_scene, qt_app):
    """16 Dec, in a real run: a card under PAUSED lit up and revealed its glyphs, none of which took a click."""
    from PySide6.QtCore import QObject, QPoint
    from PySide6.QtTest import QTest

    window, root = click_scene
    paused = root.findChild(QObject, "pausedResumeHover")
    QTest.mouseMove(window, QPoint(20, 20))                          # over the dim
    qt_app.processEvents()
    assert root.property("hoverBelow") is False and paused.property("hovered") is False
    QTest.mouseMove(window, QPoint(180, 130))                        # over PAUSED
    qt_app.processEvents()
    assert root.property("hoverBelow") is False and paused.property("hovered") is True
    root.setProperty("pausedShieldUp", False)                        # the control: the pause is over
    root.setProperty("pausedClickResumes", False)
    QTest.mouseMove(window, QPoint(22, 22))
    qt_app.processEvents()
    assert root.property("hoverBelow") is True


def _everything(window, x, y):
    """Every press, double click and wheel a widget could take."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    at = QPoint(x, y)
    for button in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton):
        QTest.mouseClick(window, button, Qt.KeyboardModifier.NoModifier, at)
    QTest.mouseDClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
    QTest.wheelEvent(window, at.toPointF(), QPoint(0, 120))


@pytest.mark.parametrize("resumes", [True, False])          # False: the Settings session's pause
def test_nothing_passes_through_paused_to_the_widgets_beneath(click_scene, resumes):
    window, root = click_scene
    root.setProperty("pausedClickResumes", resumes)
    _everything(window, 20, 20)                                      # on the dim
    if not resumes:
        _everything(window, 180, 130)                                # on PAUSED, which takes no click itself
    assert root.property("below") == 0 and root.property("resumes") == 0
    root.setProperty("pausedShieldUp", False)                        # the control: the pause is over
    root.setProperty("pausedClickResumes", False)
    _everything(window, 20, 20)
    assert root.property("below") >= 5


def test_the_shield_follows_the_pause_on_every_display(frig):
    """Through the pause owner and the manager: every reason, the Settings session's too, and up only while clicks
    reach the scene; it ends with the pause, not with the overlay's fade."""
    m = frig
    _admit_clicks(m, True)
    roots = _roots(m)
    windows = [unit.runtime.window for unit in m.manager.displays]

    def shield():
        return {bool(r.property("pausedShieldUp")) for r in roots} | {w._paused_shield for w in windows}

    assert shield() == {False}
    for reason in (PAUSE_USER, PAUSE_AUTO_TIME, PAUSE_SETTINGS_SESSION):
        _owner(m).set_reason(reason, True)
        assert shield() == {True}
        _owner(m).set_reason(reason, False)
        assert shield() == {False}
    _owner(m).set_reason(PAUSE_USER, True)
    _admit_clicks(m, False)                                          # a click exits the saver: never the shield's
    assert {bool(r.property("pausedShieldUp")) for r in roots} == {False}
    assert not any(w._paused_shield_takes() for w in windows)


def test_a_display_built_during_a_pause_starts_with_the_shield_up(frig):
    from engine.display_manager import DisplayManager
    from engine.pause_owner import PauseOwner

    m = frig
    owner = PauseOwner()
    owner.set_reason(PAUSE_USER, True)
    other = DisplayManager(settings_manager=m.rig.manager, runtime_generation=int(m.manager._runtime_generation) + 1)
    m.fresh.append(other)
    owner.bind(other)
    assert other.initialize_displays() == len(m.manager.displays) > 0
    for unit in other.displays:
        assert unit.runtime.scene_controller.scene_root.property("pausedShielded") is True
        assert unit.runtime.window._paused_shield is True
    owner.set_reason(PAUSE_USER, False)
    for unit in other.displays:
        assert unit.runtime.scene_controller.scene_root.property("pausedShielded") is False
        assert unit.runtime.window._paused_shield is False


def test_a_resume_by_click_leaves_nothing_for_a_double_clicks_second_press(frig, monkeypatch):
    """The shared 700 ms pointer guard, armed once the resume's own work is done; a refused click arms nothing."""
    import rendering.runtime_input as runtime_input

    m = frig
    armed = []
    monkeypatch.setattr(runtime_input, "suppress_runtime_pointer_input",
                        lambda ms, *, reason: armed.append((ms, reason, _owner(m).state.reasons)))
    m.manager._route_paused_click(m.manager.displays[0])              # not paused
    assert armed == []
    _shown(m, PAUSE_USER)
    m.manager._route_paused_click(m.manager.displays[0])
    assert armed == [(700, "paused_click", frozenset())]


@pytest.mark.parametrize("reason", [PAUSE_USER, PAUSE_AUTO_TIME])
def test_the_scenes_click_resumes_a_user_and_an_auto_pause_through_the_manager(frig, reason):
    from PySide6.QtCore import QMetaObject

    m = frig
    _shown(m, reason)
    QMetaObject.invokeMethod(m.manager.displays[0].runtime.scene_controller._scene_root, "pausedResumeClicked")
    assert _owner(m).state.reasons == frozenset()


def test_the_scenes_click_leaves_the_settings_pause(frig):
    from PySide6.QtCore import QMetaObject

    m = frig
    _shown(m, PAUSE_SETTINGS_SESSION)
    QMetaObject.invokeMethod(m.manager.displays[0].runtime.scene_controller._scene_root, "pausedResumeClicked")
    assert _owner(m).state.reasons == {PAUSE_SETTINGS_SESSION}
