"""Settings' Window Motion: the fade and the slide (plan step 7 rungs 4-5; Spec.md "Window Motion";
``ui/settings_window_motion.py``; the slide's path and edge choice are pure, ``tests/test_window_motion_slide_path.py``).

No window is shown: the mechanics run on a never-shown widget that reports itself visible, and the real
SettingsDialog's show and close paths run with the same stand-in. The screens are a synthetic layout. Behaviour only:
the durations are the modules' own constants, the motion choices are the canonical keys.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QRect, Qt
from PySide6.QtGui import QCloseEvent, QKeyEvent, QMouseEvent, QShowEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

import ui.settings_window_motion as motion_module
from core.settings.window_motion import FADE_KEY, SLIDE_FROM_KEY, SLIDE_KEY
from ui.settings_window_motion import FADE_IN_MS, FADE_OUT_MS, SettingsWindowMotion
from ui.window_motion import SLIDE_MS

pytestmark = pytest.mark.usefixtures("qt_app")

DISPLAY = (0, 0, 2560, 1440)
SETTLED = (600, 300, 1100, 760)


class _Settings:
    def __init__(self, fade: bool, slide: bool = False, edge: str = "top"):
        self.values = {FADE_KEY: fade, SLIDE_KEY: slide, SLIDE_FROM_KEY: edge}

    def get(self, key, default=None):
        return self.values.get(key, default)


class _Window(QWidget):
    """A never-shown top level that reports itself on screen; its opacity calls, moves and closes are recorded."""

    def __init__(self):
        super().__init__()
        self.setGeometry(*SETTLED)
        self.opacities: list[float] = []
        self.moves: list[tuple[int, int]] = []
        self.closes = 0

    def isVisible(self):  # noqa: N802 (Qt)
        return True

    def setWindowOpacity(self, value):  # noqa: N802 (Qt)
        self.opacities.append(round(float(value), 4))
        super().setWindowOpacity(value)

    def move(self, *args):
        super().move(*args)
        self.moves.append((self.x(), self.y()))

    def close(self):
        self.closes += 1
        return True


class _Recorder(QObject):
    """An event filter that records the input reaching a window (installed before the motion's own filter, so it runs
    after it: what the motion swallows never arrives here)."""

    def __init__(self):
        super().__init__()
        self.keys = 0

    def eventFilter(self, watched, event):  # noqa: N802 (Qt)
        if event.type() == QEvent.Type.KeyPress:
            self.keys += 1
        return False


@pytest.fixture
def transitions(monkeypatch):
    calls: list[int] = []
    import core.windows.dwm_cloak as dwm_cloak
    monkeypatch.setattr(dwm_cloak, "disable_transitions", lambda hwnd: calls.append(hwnd) or True)
    return calls


@pytest.fixture
def screens(monkeypatch):
    """One display and Windows; a test changes ``layout`` as it needs."""
    from core import platform_paths
    state = {"layout": (DISPLAY, [DISPLAY])}
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", True)
    monkeypatch.setattr(motion_module, "_screen_layout", lambda settled: state["layout"])
    return state


def _settled_count(motion) -> list[int]:
    count: list[int] = []
    motion.settled.connect(lambda: count.append(1))
    return count


def _over(motion, lasts: int) -> None:
    """Past the end of a motion that ``lasts`` so many ms, however late a busy machine lets it run."""
    QTest.qWait(lasts + 200)
    for _ in range(200):
        if not motion.opening and not motion.fading_out:
            return
        QTest.qWait(50)
    raise AssertionError("the motion never ended")


def _key() -> QKeyEvent:
    return QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)


# ------------------------------------------------------------------------------------------------------ mechanics

def test_with_fade_and_slide_off_nothing_changes(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=False, slide=False))
    settled = _settled_count(motion)
    motion.prepare_show()
    assert transitions == [] and window.opacities == [] and window.moves == [] and not motion.opening
    assert motion.fade_out_then_close() is False                    # the close goes ahead at once
    motion.reset_after_close()
    assert window.opacities == [] and window.moves == [] and window.closes == 0 and settled == []


def test_the_fade_in_starts_transparent_before_the_show_and_ends_opaque(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True))
    settled = _settled_count(motion)
    motion.prepare_show()
    assert len(transitions) == 1                                   # before the native show
    assert window.opacities[0] == 0.0 and motion.fading_in and settled == []
    _over(motion, FADE_IN_MS)
    assert not motion.fading_in and window.windowOpacity() == pytest.approx(1.0)
    assert window.opacities == sorted(window.opacities)            # rises only
    assert settled == [1] and window.moves == []                   # Slide off: never moved


def test_the_slide_enters_from_past_its_edge_and_ends_on_the_settled_rect(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=False, slide=True, edge="top"))
    settled = _settled_count(motion)
    motion.prepare_show()
    assert len(transitions) == 1 and window.opacities == []        # Slide alone: the attribute, no fade
    first = window.moves[0]
    assert first[0] == SETTLED[0] and first[1] + SETTLED[3] <= DISPLAY[1]   # wholly above the display
    assert motion.sliding and motion.settled_rect() == SETTLED and settled == []
    _over(motion, SLIDE_MS)
    assert not motion.sliding and (window.x(), window.y()) == SETTLED[:2] and motion.settled_rect() is None
    assert settled == [1]
    assert max(y for _x, y in window.moves) > SETTLED[1]           # it went past and came back


def test_a_shared_edge_slides_from_the_free_one(transitions, screens):
    screens["layout"] = (DISPLAY, [DISPLAY, (2560, 0, 2560, 1440)])   # a monitor to the right
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=False, slide=True, edge="right"))
    motion.prepare_show()
    start = window.moves[0]
    assert start[1] == SETTLED[1] and start[0] + SETTLED[2] <= DISPLAY[0]   # from the left, never across the right
    _over(motion, SLIDE_MS)
    assert (window.x(), window.y()) == SETTLED[:2]


def test_an_enclosed_display_maximized_settings_or_linux_gets_no_slide(transitions, screens, monkeypatch):
    from core import platform_paths
    screens["layout"] = (DISPLAY, [DISPLAY, (0, -1440, 2560, 1440), (0, 1440, 2560, 1440), (-2560, 0, 2560, 1440),
                                   (2560, 0, 2560, 1440)])
    for settings, allowed in ((_Settings(fade=True, slide=True), True), (_Settings(fade=True, slide=True), False)):
        window = _Window()
        motion = SettingsWindowMotion(window, settings)
        motion.prepare_show(slide_allowed=allowed)
        assert window.moves == [] and not motion.sliding and motion.fading_in   # the fade still runs
    screens["layout"] = (DISPLAY, [DISPLAY])
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", False)
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    motion.prepare_show()
    assert window.moves == [] and not motion.sliding and motion.fading_in


def test_fade_and_slide_run_together_and_settle_once(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    settled = _settled_count(motion)
    motion.prepare_show()
    assert motion.fading_in and motion.sliding
    _over(motion, max(FADE_IN_MS, SLIDE_MS))
    assert settled == [1] and not motion.opening
    assert window.windowOpacity() == pytest.approx(1.0) and (window.x(), window.y()) == SETTLED[:2]


def test_a_move_from_elsewhere_mid_slide_is_overridden_and_the_slide_still_settles(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=False, slide=True))
    motion.prepare_show()
    QTest.qWait(SLIDE_MS // 4)
    QWidget.move(window, 50, 60)                                    # a system move (no press on the window)
    _over(motion, SLIDE_MS)
    assert (window.x(), window.y()) == SETTLED[:2]


@pytest.mark.parametrize("kind", [QEvent.Type.MouseButtonPress, QEvent.Type.NonClientAreaMouseButtonPress])
def test_a_press_on_the_window_settles_the_slide_before_it_is_handled(transitions, screens, kind):
    window = _Window()
    window.winId()
    handle = window.windowHandle()
    seen: list[tuple[int, int]] = []

    class _Late(QObject):                                           # runs after the motion's filter: sees the press
        def eventFilter(self, watched, event):  # noqa: N802 (Qt)
            if event.type() == kind:
                seen.append((window.x(), window.y()))
            return False

    late = _Late()
    handle.installEventFilter(late)
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    settled = _settled_count(motion)
    motion.prepare_show()
    QTest.qWait(SLIDE_MS // 4)
    assert (window.x(), window.y()) != SETTLED[:2]
    point = QPointF(20, 10)
    press = QMouseEvent(kind, point, handle.mapToGlobal(point), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QCoreApplication.sendEvent(handle, press)
    assert seen == [SETTLED[:2]]                                    # the press arrives with the window settled
    assert not motion.sliding and motion.fading_in and settled == []   # the fade-in goes on; settled at its end
    moves = len(window.moves)
    _over(motion, FADE_IN_MS)
    assert len(window.moves) == moves and settled == [1]
    QCoreApplication.sendEvent(handle, press)                       # the filter left with the slide
    assert len(window.moves) == moves


def test_the_real_screen_layout_names_the_display_holding_the_rect():
    from PySide6.QtGui import QGuiApplication
    primary = QGuiApplication.primaryScreen().geometry()
    inside = (primary.x() + 10, primary.y() + 10, max(1, primary.width() // 4), max(1, primary.height() // 4))
    display, screens = motion_module._screen_layout(inside)
    assert display == (primary.x(), primary.y(), primary.width(), primary.height())
    assert display in screens and len(screens) == len(QGuiApplication.screens())


def test_the_fade_out_swallows_input_at_the_native_window_then_closes_once(transitions, screens):
    window = _Window()
    window.winId()                                                 # a native window (never shown)
    handle = window.windowHandle()
    recorder = _Recorder()
    handle.installEventFilter(recorder)
    motion = SettingsWindowMotion(window, _Settings(fade=True))
    QCoreApplication.sendEvent(handle, _key())
    assert recorder.keys == 1                                      # control: input arrives before the fade-out
    assert motion.fade_out_then_close() is True
    assert motion.fading_out and window.closes == 0
    QCoreApplication.sendEvent(handle, _key())
    assert recorder.keys == 1                                      # swallowed at the native window
    _over(motion, FADE_OUT_MS)
    assert window.closes == 1 and motion.faded_out and not motion.fading_out
    assert window.windowOpacity() == pytest.approx(0.0)
    QCoreApplication.sendEvent(handle, _key())
    assert recorder.keys == 2                                      # released at its end
    motion.reset_after_close()
    assert window.windowOpacity() == pytest.approx(1.0) and not motion.faded_out and not motion.prepared


def test_a_close_mid_open_fades_down_from_where_it_was_and_the_slide_stops(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    settled = _settled_count(motion)
    motion.prepare_show()
    QTest.qWait(FADE_IN_MS // 4)
    reached = window.windowOpacity()
    assert 0.0 < reached < 1.0
    began, moved = len(window.opacities), len(window.moves)
    assert motion.fade_out_then_close() is True and not motion.opening
    _over(motion, FADE_OUT_MS)
    assert window.closes == 1 and window.windowOpacity() == pytest.approx(0.0)
    out = window.opacities[began:]
    assert out and max(out) <= round(reached, 4) and out == sorted(out, reverse=True)   # down from where it was
    assert len(window.moves) == moved and settled == []            # no move after the close began; never "settled"


def test_a_cut_stops_the_fade_out_and_its_close_never_runs(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True))
    assert motion.fade_out_then_close() is True
    motion.cut()
    _over(motion, FADE_OUT_MS)
    assert window.closes == 0 and not motion.fading_out and not motion.faded_out
    motion.reset_after_close()
    assert window.windowOpacity() == pytest.approx(1.0)


def test_settle_ends_the_open_at_full_opacity_on_the_settled_rect_and_leaves_a_fade_out_alone(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    settled = _settled_count(motion)
    motion.prepare_show()
    QTest.qWait(SLIDE_MS // 4)
    motion.settle()
    assert not motion.opening and settled == [1]
    assert window.windowOpacity() == pytest.approx(1.0) and (window.x(), window.y()) == SETTLED[:2]
    opacities, moves = len(window.opacities), len(window.moves)
    QTest.qWait(SLIDE_MS)
    assert len(window.opacities) == opacities and len(window.moves) == moves   # nothing steps again
    assert motion.fade_out_then_close() is True
    motion.settle()
    assert motion.fading_out and settled == [1]


def test_a_close_mid_slide_returns_the_hidden_window_to_its_settled_rect(transitions, screens):
    window = _Window()
    motion = SettingsWindowMotion(window, _Settings(fade=True, slide=True))
    motion.prepare_show()
    QTest.qWait(SLIDE_MS // 4)
    assert (window.x(), window.y()) != SETTLED[:2]
    motion.reset_after_close()                                     # a programmatic close cut the open
    assert (window.x(), window.y()) == SETTLED[:2] and window.windowOpacity() == pytest.approx(1.0)
    assert not motion.opening and not motion.prepared
    motion.prepare_show()                                          # a later show runs its motion again
    assert motion.sliding and motion.fading_in
    motion.reset_after_close()


def test_the_studio_conceal_settles_settings_first():
    from ui.studio.presence import WindowPresence

    class _Dialog(QWidget):
        settled = 0

        def settle_window_motion(self):
            type(self).settled += 1

    dialog = _Dialog()
    WindowPresence(dialog).conceal()
    assert _Dialog.settled == 1


# ------------------------------------------------------------------------------------------ the real dialog's paths

@pytest.fixture
def dialog(tmp_path, transitions, screens, monkeypatch):
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    settings = SettingsManager(organization="SRPSS_Test", application=f"window_motion_{tmp_path.name}",
                               storage_base_dir=tmp_path)
    settings.set("sources.folders", [str(tmp_path)])  # an image source: the close passes its checks
    result = SettingsDialog(settings)
    result.isVisible = lambda: True  # never shown; its close checks and the motion apply as if it were
    finished: list[int] = []
    original = result._finish_close

    def recorded(event):
        finished.append(1)
        original(event)

    result._finish_close = recorded
    result.finished_closes = finished
    scheduled: list = []
    result.scheduled = scheduled
    for name in ("_start_background_tab_hydration", "_apply_native_backdrop_theme"):
        monkeypatch.setattr(result, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(result, "_schedule_runtime_single_shot", lambda delay, callback: scheduled.append(callback))
    monkeypatch.setattr(result._wallpaper_seed, "schedule", lambda: None)
    yield result
    result._window_motion.reset_after_close()
    result.deleteLater()
    settings.flush(timeout=5.0)


def _set_motion(dialog, fade: bool, slide: bool = False) -> None:
    dialog._settings.set(FADE_KEY, fade)
    dialog._settings.set(SLIDE_KEY, slide)
    dialog._settings.set(SLIDE_FROM_KEY, "top")


def _show(dialog) -> tuple[int, int, int, int]:
    """The dialog placed at SETTLED (its minimum size applies) and shown; returns the rect it settles on."""
    dialog.setGeometry(*SETTLED)
    settled = (dialog.x(), dialog.y(), dialog.width(), dialog.height())
    dialog.showEvent(QShowEvent())
    return settled


def test_fade_off_closes_at_once_as_before(dialog):
    _set_motion(dialog, False)
    opacities = []
    dialog.setWindowOpacity = lambda value: opacities.append(value)
    assert dialog.close_interactively() is True
    assert dialog.finished_closes == [1] and opacities == []


def test_an_interactive_close_fades_out_then_finishes_once(dialog):
    _set_motion(dialog, True)
    assert dialog.close_interactively() is False                   # the fade-out runs; the dialog closes at its end
    assert dialog._window_motion.fading_out and dialog.finished_closes == []
    assert dialog.close_interactively() is False                   # a second click waits for the same fade
    _over(dialog._window_motion, FADE_OUT_MS)
    assert dialog.finished_closes == [1]
    assert not dialog._window_motion.faded_out and dialog.windowOpacity() == pytest.approx(1.0)


def test_the_title_bar_close_and_a_native_close_fade_and_a_second_native_close_waits(dialog):
    _set_motion(dialog, True)
    dialog.title_bar.close_clicked.emit()
    assert dialog._window_motion.fading_out and dialog.finished_closes == []
    dialog._window_motion.cut()

    dialog.winId()
    QCoreApplication.sendEvent(dialog.windowHandle(), QCloseEvent())   # as Alt+F4 / the taskbar's Close deliver it
    assert dialog._window_motion.fading_out and dialog.finished_closes == []
    QCoreApplication.sendEvent(dialog.windowHandle(), QCloseEvent())
    assert dialog.finished_closes == []                            # ignored: the fade-out's own close follows
    _over(dialog._window_motion, FADE_OUT_MS)
    assert dialog.finished_closes == [1]


def test_a_programmatic_close_never_fades_even_with_fade_on(dialog, monkeypatch):
    _set_motion(dialog, True)
    asked = []
    monkeypatch.setattr(dialog._window_motion, "fade_out_then_close", lambda: asked.append(1) or True)
    assert dialog.close() is True                                  # the terminal exit, an aborted session, Run
    assert dialog.finished_closes == [1] and asked == []           # the fade-out was never asked for


def test_a_programmatic_close_during_the_fade_out_ends_it_and_closes_once_at_full_opacity(dialog):
    _set_motion(dialog, True)
    _show(dialog)
    assert dialog.close_interactively() is False
    QTest.qWait(FADE_OUT_MS // 2)
    assert dialog.windowOpacity() < 1.0
    assert dialog.close() is True
    assert dialog.finished_closes == [1] and not dialog._window_motion.fading_out
    assert dialog.windowOpacity() == pytest.approx(1.0) and not dialog._window_motion.prepared
    _over(dialog._window_motion, FADE_OUT_MS)
    assert dialog.finished_closes == [1]                           # the cut fade never closed it again


@pytest.mark.parametrize("key", [Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_escape_and_enter_close_interactively(dialog, monkeypatch, key):
    calls = []
    monkeypatch.setattr(dialog, "close_interactively", lambda: calls.append(1) or True)
    dialog.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    assert calls == [1]


def test_the_show_prepares_the_motion_once_until_a_close(dialog, monkeypatch):
    prepared = []
    original = dialog._window_motion.prepare_show
    monkeypatch.setattr(dialog._window_motion, "prepare_show",
                        lambda **kwargs: (prepared.append(1), original(**kwargs)))
    _set_motion(dialog, True)
    _show(dialog)
    _show(dialog)
    assert dialog._window_motion.fading_in and dialog.windowOpacity() < 0.5   # the second show did not restart it
    assert prepared == [1, 1] and dialog._window_motion.prepared


def test_a_close_mid_slide_saves_the_settled_rect(dialog):
    _set_motion(dialog, False, slide=True)
    settled = _show(dialog)
    QTest.qWait(SLIDE_MS // 4)
    assert dialog._window_motion.sliding and (dialog.x(), dialog.y()) != settled[:2]
    assert dialog.settled_frame_geometry() == QRect(*settled)      # the Studio's anchor while sliding
    assert dialog.close() is True
    saved = dialog._settings.get("ui.dialog_geometry")
    assert (saved["x"], saved["y"], saved["width"], saved["height"]) == settled
    assert (dialog.x(), dialog.y()) == settled[:2] and not dialog._window_motion.sliding


def test_the_opens_popups_wait_for_its_motion(dialog):
    _set_motion(dialog, True, slide=True)
    _show(dialog)
    decide = dialog._decide_no_sources_after_show
    assert decide not in dialog.scheduled and dialog._window_motion.opening
    _over(dialog._window_motion, max(FADE_IN_MS, SLIDE_MS))
    assert dialog.scheduled.count(decide) == 1                     # once, at the motion's end


def test_a_maximize_mid_slide_starts_from_the_settled_rect_and_stays_maximized(dialog):
    _set_motion(dialog, False, slide=True)
    settled = _show(dialog)
    QTest.qWait(SLIDE_MS // 4)
    assert dialog._window_motion.sliding
    dialog._apply_maximized_geometry()
    maximized = dialog.geometry()
    assert not dialog._window_motion.sliding
    assert dialog._normal_geometry == QRect(*settled)              # the restore goes back to the settled rect
    _over(dialog._window_motion, SLIDE_MS)
    assert dialog.geometry() == maximized                          # never pulled back along the path
    dialog._restore_from_maximize()
    assert dialog.geometry() == QRect(*settled)


def test_without_motion_the_opens_popups_are_scheduled_at_the_show(dialog):
    _set_motion(dialog, False, slide=False)
    _show(dialog)
    assert dialog.scheduled.count(dialog._decide_no_sources_after_show) == 1


def test_a_maximized_settings_never_slides(dialog):
    _set_motion(dialog, False, slide=True)
    dialog._is_maximized = True
    settled = _show(dialog)
    assert not dialog._window_motion.sliding and (dialog.x(), dialog.y()) == settled[:2]
    dialog._is_maximized = False
