"""C5 (decision 17 of ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md``): the key or click that wakes the displays
does nothing else, and while the saver is paused no click, double click or wheel of the window's own passes through
PAUSED. What exits the saver still exits it. The scene's half of the shield is ``test_paused_click_resume.py``'s."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent

import rendering.runtime_input as runtime_input
from engine.application_kernel import ApplicationKernel
from rendering.quick.input_controller import QuickInputController
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow
from rendering.runtime_input import RuntimeInputOwner, note_display_power

NONE, ALT, CTRL = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.AltModifier, Qt.KeyboardModifier.ControlModifier


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(runtime_input, "time", SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0]))
    return now


def _key(key, text="", *, repeat=False, modifiers=NONE):
    return QKeyEvent(QEvent.Type.KeyPress, key, modifiers, text, repeat)


def _text(key):
    return chr(key.value).lower() if 0x20 < key.value < 0x7F else ""


def _owner(*, interactive, orbit=False, flight=False):
    owner = RuntimeInputOwner(interaction_mode_provider=lambda: interactive)
    owner.set_view_orbit_enabled(orbit)
    if flight:
        owner.set_framed_flight_enabled(True)
    heard = []
    for name in ("exit_requested", "play_pause_requested", "next_image_requested", "previous_image_requested"):
        getattr(owner, name).connect(lambda name=name: heard.append(name))
    return owner, heard


# ---------------------------------------------------------------------------------------------------- keys


@pytest.mark.parametrize("orbit, flight", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("interactive", [False, True])
def test_which_keys_exit_is_one_answer_for_the_wake_and_the_ordinary_press(qt_app, interactive, orbit, flight):
    """``_key_exits`` states the last rules of ``handle_key_press``: held to it for every key Qt names."""
    handled_before = {Qt.Key.Key_Control, Qt.Key.Key_Shift}
    exits = 0
    for key in Qt.Key:
        for modifiers in (NONE, CTRL):
            event = _key(key, _text(key), modifiers=modifiers)
            owner, heard = _owner(interactive=interactive, orbit=orbit, flight=flight)
            if key in handled_before or owner._is_media_key(event):
                continue
            said = owner._key_exits(event)
            owner.handle_key_press(event)
            assert said == ("exit_requested" in heard), (key, modifiers)
            exits += said
    assert exits == 2 if interactive else exits > 100


@pytest.mark.parametrize("told_first", [False, True])       # Windows may say "on" before or after it delivers the key
def test_the_waking_space_neither_resumes_nor_plays_and_the_next_one_does(qt_app, clock, told_first):
    owner, heard = _owner(interactive=False)
    note_display_power(False)
    clock[0] += 3600
    if told_first:
        note_display_power(True)
        clock[0] += 0.05
    assert owner.handle_key_press(_key(Qt.Key.Key_Space, " ")) is True
    if not told_first:
        clock[0] += 0.05
        note_display_power(True)
    clock[0] += 0.4
    assert owner.handle_key_press(_key(Qt.Key.Key_Space, " ", repeat=True)) is True
    clock[0] += 5.0                             # still held: its repeats are the waking key's
    assert owner.handle_key_press(_key(Qt.Key.Key_Space, " ", repeat=True)) is True
    assert heard == []
    owner.handle_key_press(_key(Qt.Key.Key_Space, " "))
    assert heard == ["play_pause_requested"]


def test_with_the_displays_on_the_first_space_plays(qt_app, clock):
    owner, heard = _owner(interactive=False)
    owner.handle_key_press(_key(Qt.Key.Key_Space, " "))
    assert heard == ["play_pause_requested"]


def test_a_wake_by_the_mouse_takes_no_later_key(qt_app, clock):
    owner, heard = _owner(interactive=True)
    note_display_power(False)
    note_display_power(True)                    # the mouse woke them
    clock[0] += runtime_input.WAKE_GUARD_S
    owner.handle_key_press(_key(Qt.Key.Key_X, "x"))
    assert heard == ["next_image_requested"]


@pytest.mark.parametrize("key, interactive", [(Qt.Key.Key_Escape, True), (Qt.Key.Key_Escape, False), (Qt.Key.Key_A, False)])
def test_a_key_that_exits_exits_from_the_dark_too(qt_app, clock, key, interactive):
    owner, heard = _owner(interactive=interactive)
    note_display_power(False)
    owner.handle_key_press(_key(key, _text(key)))
    assert heard == ["exit_requested"]


def test_a_display_state_that_is_wrong_never_blocks_input(qt_app, clock):
    owner, heard = _owner(interactive=True)
    note_display_power(False)                   # and never on again, though someone is using the saver
    owner.handle_key_press(_key(Qt.Key.Key_Space, " "))
    clock[0] += runtime_input.WAKE_GUARD_S
    for _ in range(3):
        owner.handle_key_press(_key(Qt.Key.Key_Space, " "))
        clock[0] += 0.1
    assert heard == ["play_pause_requested"] * 3


def test_the_engines_power_edge_arms_it_and_a_stale_one_does_not(monkeypatch):
    import widgets.clock_ticker as clock_ticker
    from engine.pause_owner import PauseOwner
    from engine.screensaver_engine import EngineState, ScreensaverEngine

    monkeypatch.setattr(clock_ticker, "get_global_clock_ticker",
                        lambda: SimpleNamespace(set_display_power_suspended=lambda _s: None))
    told = []
    monkeypatch.setattr("engine.application_kernel.note_display_power", told.append)
    engine = ScreensaverEngine.__new__(ScreensaverEngine)
    engine.kernel = ApplicationKernel()
    engine._state, engine._rotation_timer, engine.pause_owner = EngineState.RUNNING, None, PauseOwner()
    engine._display_power = SimpleNamespace(generation=2, is_on=False)
    engine._on_display_power_changed(True, 1)   # stale
    engine._on_display_power_changed(False, 2)
    assert told == [False]


# ---------------------------------------------------------------------------------------------------- the window's clicks


@pytest.fixture
def display(qt_app):
    """A display's real window and input owner (never shown), with what its gestures would reach recorded."""
    controller = QuickInputController(screen_index=0, runtime_generation=0)
    window = QuickDisplayWindow(screen_index=0, runtime_generation=0, screen=qt_app.primaryScreen(),
                                policy=QuickWindowPolicy(accepts_focus=False, blank_cursor=False))
    window.bind_input_controller(controller)
    reached = []
    window.bind_semantic_middle_click_hit_test(lambda _p: reached.append("middle click") or True)
    window.bind_semantic_double_click_hit_test(lambda _p: reached.append("double click") or False)
    controller.next_image_requested.connect(lambda: reached.append("next image"))
    controller.exit_requested.connect(lambda: reached.append("exit"))
    controller.context_menu_requested.connect(lambda _p: reached.append("menu"))
    controller.widget_glow_pressed.connect(lambda *_a: reached.append("glow"))
    controller.configure_widget_glow(on_hover=False, on_click=True, intensity=1.0, color=(255, 255, 255, 255))
    controller.set_view_orbit_enabled(True)
    controller.set_view_orbit_hit_test(lambda _p: True)
    controller.visualizer_move_started.connect(lambda: reached.append("alt move"))
    controller.visualizer_scale_requested.connect(lambda _s: reached.append("alt wheel"))
    yield window, controller, reached
    window.deleteLater()
    controller.deleteLater()


def _mouse(window, kind, button, modifiers=NONE):
    event = QMouseEvent(kind, QPointF(10, 10), QPointF(10, 10), button,
                        Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button, modifiers)
    QCoreApplication.sendEvent(window, event)
    return event


def _everything(window):
    press, double = QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick
    for kind, button, modifiers in ((press, Qt.MouseButton.MiddleButton, NONE), (press, Qt.MouseButton.LeftButton, NONE),
                                    (double, Qt.MouseButton.LeftButton, NONE), (press, Qt.MouseButton.RightButton, ALT)):
        _mouse(window, kind, button, modifiers)
        _mouse(window, QEvent.Type.MouseButtonRelease, button, modifiers)
    QCoreApplication.sendEvent(window, QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(), QPoint(0, 120),
                                                   Qt.MouseButton.NoButton, ALT, Qt.ScrollPhase.NoScrollPhase, False))


BENEATH = ["middle click", "glow", "double click", "next image", "alt move", "alt wheel"]


def test_while_paused_none_of_the_windows_own_gestures_reaches_what_is_beneath(display):
    window, controller, reached = display
    controller.set_interaction_mode_enabled(True)
    _everything(window)
    assert reached == BENEATH                                  # the control: not paused, each one does
    reached.clear()
    window.set_paused_shield(True)
    _everything(window)
    assert reached == []
    _mouse(window, QEvent.Type.MouseButtonPress, Qt.MouseButton.RightButton)
    assert reached == ["menu"]                                 # a plain right click still opens the menu
    window.set_paused_shield(False)
    reached.clear()
    _everything(window)
    assert reached == BENEATH


def test_outside_interaction_mode_a_click_on_a_paused_saver_still_exits_it(display):
    window, _controller, reached = display
    window.set_paused_shield(True)
    _mouse(window, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    assert reached == ["exit"]


def test_a_paused_right_drag_pans_no_camera(display):
    window, controller, reached = display
    controller.set_interaction_mode_enabled(True)
    window._plain_orbit_target = lambda _p: object()
    type(controller).plain_pan_admitted                        # the property this rests on exists
    window.set_paused_shield(True)
    _mouse(window, QEvent.Type.MouseButtonPress, Qt.MouseButton.RightButton)
    assert window._plain_orbit_pending is None and reached == ["menu"]


def test_the_click_that_wakes_the_displays_reaches_nothing_and_the_next_one_does(display, clock):
    window, controller, reached = display
    controller.set_interaction_mode_enabled(True)
    note_display_power(False)
    _everything(window)
    assert reached == []
    note_display_power(True)
    clock[0] += runtime_input.WAKE_GUARD_S
    _everything(window)
    assert reached == BENEATH


def test_outside_interaction_mode_the_waking_click_exits_as_always(display, clock):
    window, _controller, reached = display
    note_display_power(False)
    _mouse(window, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    assert reached == ["exit"]


# ---------------------------------------------------------------------------------------------------- the scene's clicks
#
# Qt delivers a click to the scene after the window's handler, accepted there or not (R-299), so what the window takes is
# proved on a real display's own scene under real input: shown and exposed, never on screen.


@pytest.fixture
def shown(qt_app, qtbot):
    """A real display, its corner glyphs revealed under the pointer, and a card beneath them all; what each heard."""
    from PySide6.QtCore import QByteArray, QUrl
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtTest import QTest

    from rendering.quick.overlay_controls import CONTROL_TIPS, controls_for_role, resolve_overlay_controls_look
    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from tests._invisible_windows import keep_off_screen, keep_on_own_screen

    runtime_input.forget_display_wake()
    runtime_input.clear_runtime_pointer_input_suppression()
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(screen_index=0, runtime_generation=902, screen=qt_app.primaryScreen(),
                                  scene_factory=factory,
                                  window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))
    scene, window, heard = runtime.scene_controller, runtime.window, []
    component = QQmlComponent(factory._engine)
    component.setData(QByteArray(b"import QtQuick\nItem { id: card; z: 1; property int heard: 0\n"
                                 b"  MouseArea { width: card.width; height: card.height / 2\n"
                                 b"    onPressed: card.heard++; onWheel: card.heard++ }\n"
                                 b"  Item { y: card.height / 2; width: card.width; height: card.height / 2\n"
                                 b"    TapHandler { onTapped: card.heard++ } } }"), QUrl())
    card = component.create()
    try:
        runtime.input_controller.set_interaction_mode_enabled(True)
        scene.apply_input_state(runtime.input_controller.input_state)
        policy = QuickWindowPolicy()
        scene.set_overlay_controls(controls_for_role(policy.role), CONTROL_TIPS, resolve_overlay_controls_look())
        root = scene.scene_root
        root.overlayControlClicked.connect(heard.append)
        keep_off_screen(window)
        keep_on_own_screen(window)
        window.show()
        qtbot.waitUntil(window.isExposed, timeout=5000)
        card.setParentItem(root)
        card.setSize(root.size())
        corner = next(item for item in root.childItems() if item.objectName() == "overlayControls")
        QTest.mouseMove(window, QPoint(int(window.width() - 3), 3))
        qtbot.waitUntil(lambda: corner.property("presence") > 0.5, timeout=5000)
        pending, glyph = [corner], None
        while glyph is None:
            item = pending.pop()
            glyph = item if item.objectName() == "overlayControl_pause" else None
            pending += item.childItems()
        at = glyph.mapToScene(QPointF(glyph.width() / 2, glyph.height() / 2)).toPoint()
        yield SimpleNamespace(window=window, root=root, card=card, heard=heard, glyph=at,
                              area=QPoint(window.width() // 2, window.height() // 3),
                              tap=QPoint(window.width() // 2, window.height() * 2 // 3))
    finally:
        runtime_input.forget_display_wake()
        card.deleteLater()
        runtime.close_runtime()
        factory.deleteLater()
        qt_app.processEvents()


def _click_at(shown, at, *, double=False):
    from PySide6.QtTest import QTest

    (QTest.mouseDClick if double else QTest.mouseClick)(shown.window, Qt.MouseButton.LeftButton, NONE, at)


@pytest.mark.parametrize("told", ["auto-resume", "wake", "suppressed"])    # the last: a menu, a glyph, PAUSED, a rebuild
def test_a_spent_click_reaches_no_glyph_and_no_card_and_the_next_one_does(shown, clock, told):
    """17 Dec, in a real run: the click that ended a pause by Auto-Resume also pressed the Pause glyph, and paused."""
    from PySide6.QtTest import QTest

    if told == "auto-resume":
        runtime_input.note_auto_resume()
    elif told == "wake":
        note_display_power(False)
        note_display_power(True)
    else:
        runtime_input.suppress_runtime_pointer_input(700, reason="overlay_control")
    wheels = told != "suppressed"                               # that guard is the clicks' alone
    for at in (shown.glyph, shown.area, shown.tap):
        _click_at(shown, at)
        _click_at(shown, at, double=True)
        if wheels:
            QTest.wheelEvent(shown.window, at.toPointF(), QPoint(0, 120))
        _click_at(shown, at)
    assert shown.heard == [] and shown.card.property("heard") == 0
    assert shown.root.property("inputTaken") is False           # stood down by itself: nothing outlives the guard
    clock[0] += runtime_input.RESUME_CLICK_GUARD_S
    _click_at(shown, shown.glyph)
    assert shown.heard == ["pause"]
    _click_at(shown, shown.area)
    _click_at(shown, shown.tap)
    QTest.wheelEvent(shown.window, shown.area.toPointF(), QPoint(0, 120))
    assert shown.card.property("heard") == 3                    # each control's own way of hearing it


def test_a_double_click_on_the_pause_glyph_pauses_once(shown, clock):
    """The glyph's route arms the 700 ms guard at its click (``DisplaysPause.press_glyph``)."""
    shown.root.overlayControlClicked.connect(
        lambda _control: runtime_input.suppress_runtime_pointer_input(700, reason="overlay_control"))
    _click_at(shown, shown.glyph)
    _click_at(shown, shown.glyph)
    assert shown.heard == ["pause"]


@pytest.mark.parametrize("button", [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton])
def test_the_other_buttons_spent_press_reaches_no_card_either(shown, clock, button):
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    area = next(item for item in shown.card.childItems() if item.property("acceptedButtons") is not None)
    assert isinstance(area, QQuickItem) and area.setProperty("acceptedButtons", Qt.MouseButton.AllButtons)
    runtime_input.note_auto_resume()
    QTest.mouseClick(shown.window, button, NONE, shown.area)
    assert shown.card.property("heard") == 0 and shown.root.property("inputTaken") is False


def test_a_drag_begun_before_the_guard_still_ends_at_its_release(shown, clock):
    from PySide6.QtTest import QTest

    QTest.mousePress(shown.window, Qt.MouseButton.LeftButton, NONE, shown.area)
    runtime_input.note_auto_resume()
    QTest.mouseRelease(shown.window, Qt.MouseButton.LeftButton, NONE, shown.area)
    assert shown.window.mouseGrabberItem() is None and shown.root.property("inputTaken") is False
