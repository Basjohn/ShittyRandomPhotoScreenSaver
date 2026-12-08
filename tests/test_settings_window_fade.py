"""Settings' Window Motion fade (plan step 7 rung 4; Spec.md "Window Motion"; ``ui/settings_window_fade.py``).

No window is shown: the fade's mechanics run on a never-shown widget that reports itself visible, and the real
SettingsDialog's close paths run with the same stand-in. Behaviour only: the durations are the module's own constants,
the motion choices are the canonical keys.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QShowEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from core.settings.window_motion import FADE_KEY, SLIDE_KEY
from ui.settings_window_fade import FADE_IN_MS, FADE_OUT_MS, SettingsWindowFade

pytestmark = pytest.mark.usefixtures("qt_app")


class _Settings:
    def __init__(self, fade: bool, slide: bool = False):
        self.values = {FADE_KEY: fade, SLIDE_KEY: slide}

    def get(self, key, default=None):
        return self.values.get(key, default)


class _Window(QWidget):
    """A never-shown top level that reports itself on screen; its opacity calls are recorded."""

    def __init__(self):
        super().__init__()
        self.opacities: list[float] = []
        self.closes = 0

    def isVisible(self):  # noqa: N802 (Qt)
        return True

    def setWindowOpacity(self, value):  # noqa: N802 (Qt)
        self.opacities.append(round(float(value), 4))
        super().setWindowOpacity(value)

    def close(self):
        self.closes += 1
        return True


@pytest.fixture
def transitions(monkeypatch):
    calls: list[int] = []
    import core.windows.dwm_cloak as dwm_cloak
    monkeypatch.setattr(dwm_cloak, "disable_transitions", lambda hwnd: calls.append(hwnd) or True)
    return calls


def test_with_fade_and_slide_off_nothing_changes(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=False, slide=False))
    fade.prepare_first_show()
    assert transitions == [] and window.opacities == [] and not fade.fading_in
    assert fade.fade_out_then_close() is False                      # the close goes ahead at once
    assert window.opacities == [] and window.closes == 0


def test_slide_alone_turns_windows_transition_off_but_never_fades(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=False, slide=True))
    fade.prepare_first_show()
    assert len(transitions) == 1 and window.opacities == [] and not fade.fading_in


def test_the_fade_in_starts_transparent_before_the_show_and_ends_opaque(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=True))
    fade.prepare_first_show()
    assert len(transitions) == 1                                   # before the native show
    assert window.opacities[0] == 0.0 and fade.fading_in
    QTest.qWait(FADE_IN_MS + 200)
    assert not fade.fading_in and window.windowOpacity() == pytest.approx(1.0)
    assert window.opacities == sorted(window.opacities)            # rises only


def test_the_fade_out_swallows_input_then_closes_once_through_the_dialog(transitions):
    window = _Window()
    window.winId()                                                 # a native window (never shown) whose input is held
    fade = SettingsWindowFade(window, _Settings(fade=True))
    assert fade.fade_out_then_close() is True
    assert fade.fading_out and window.closes == 0
    key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
    assert fade.eventFilter(window.windowHandle(), key) is True
    QTest.qWait(FADE_OUT_MS + 200)
    assert window.closes == 1 and fade.faded_out and not fade.fading_out
    assert window.windowOpacity() == pytest.approx(0.0)
    assert fade.eventFilter(window.windowHandle(), key) is False   # released at its end
    fade.reset_after_close()
    assert window.windowOpacity() == pytest.approx(1.0) and not fade.faded_out


def test_a_close_mid_fade_in_fades_out_from_where_it_was(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=True))
    fade.prepare_first_show()
    QTest.qWait(FADE_IN_MS // 4)
    reached = window.windowOpacity()
    assert 0.0 < reached < 1.0
    began = len(window.opacities)
    assert fade.fade_out_then_close() is True and not fade.fading_in
    QTest.qWait(FADE_OUT_MS + 200)
    assert window.closes == 1 and window.windowOpacity() == pytest.approx(0.0)
    out = window.opacities[began:]
    assert out and max(out) <= round(reached, 4) and out == sorted(out, reverse=True)   # down from where it was


def test_a_cut_stops_the_fade_out_and_its_close_never_runs(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=True))
    assert fade.fade_out_then_close() is True
    fade.cut()
    QTest.qWait(FADE_OUT_MS + 200)
    assert window.closes == 0 and not fade.fading_out and not fade.faded_out


def test_settle_ends_a_fade_in_at_full_opacity_and_leaves_a_fade_out_alone(transitions):
    window = _Window()
    fade = SettingsWindowFade(window, _Settings(fade=True))
    fade.prepare_first_show()
    fade.settle()
    assert not fade.fading_in and window.windowOpacity() == pytest.approx(1.0)
    QTest.qWait(FADE_IN_MS // 2)
    assert window.windowOpacity() == pytest.approx(1.0)            # the stopped fade-in never steps again
    assert fade.fade_out_then_close() is True
    fade.settle()
    assert fade.fading_out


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
def dialog(tmp_path, transitions):
    from core.animation.animator import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog

    settings = SettingsManager(organization="SRPSS_Test", application=f"window_fade_{tmp_path.name}",
                               storage_base_dir=tmp_path)
    settings.set("sources.folders", [str(tmp_path)])  # an image source: the close passes its checks
    animations = AnimationManager()
    result = SettingsDialog(settings, animations)
    result.isVisible = lambda: True  # never shown; its close checks and the fade apply as if it were
    finished: list[int] = []
    original = result._finish_close

    def recorded(event):
        finished.append(1)
        original(event)

    result._finish_close = recorded
    result.finished_closes = finished
    yield result
    result.deleteLater()
    animations.cleanup()
    settings.flush(timeout=5.0)


def _set_fade(dialog, on: bool) -> None:
    dialog._settings.set(FADE_KEY, on)
    dialog._settings.set(SLIDE_KEY, False)


def test_fade_off_closes_at_once_as_before(dialog):
    _set_fade(dialog, False)
    opacities = []
    dialog.setWindowOpacity = lambda value: opacities.append(value)
    assert dialog.close_interactively() is True
    assert dialog.finished_closes == [1] and opacities == []


def test_an_interactive_close_fades_out_then_finishes_once(dialog):
    _set_fade(dialog, True)
    assert dialog.close_interactively() is False                   # the fade-out runs; the dialog closes at its end
    assert dialog._window_fade.fading_out and dialog.finished_closes == []
    assert dialog.close_interactively() is False                   # a second click waits for the same fade
    QTest.qWait(FADE_OUT_MS + 200)
    assert dialog.finished_closes == [1]
    assert not dialog._window_fade.faded_out and dialog.windowOpacity() == pytest.approx(1.0)


def test_a_programmatic_close_cuts_even_with_fade_on(dialog):
    _set_fade(dialog, True)
    assert dialog.close() is True                                  # the terminal exit, an aborted session, Run
    assert dialog.finished_closes == [1] and not dialog._window_fade.fading_out


def test_a_programmatic_close_during_the_fade_out_ends_it_and_closes_now(dialog):
    _set_fade(dialog, True)
    assert dialog.close_interactively() is False
    assert dialog.close() is True
    assert dialog.finished_closes == [1] and not dialog._window_fade.fading_out
    QTest.qWait(FADE_OUT_MS + 200)
    assert dialog.finished_closes == [1]                           # the cut fade never closed it again


def test_escape_closes_interactively(dialog, monkeypatch):
    calls = []
    monkeypatch.setattr(dialog, "close_interactively", lambda: calls.append(1) or True)
    dialog.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert calls == [1]


def test_the_first_show_prepares_the_motion_once(dialog, monkeypatch):
    prepared = []
    monkeypatch.setattr(dialog._window_fade, "prepare_first_show", lambda: prepared.append(1))
    for name in ("_start_background_tab_hydration", "_apply_native_backdrop_theme", "_schedule_runtime_single_shot"):
        monkeypatch.setattr(dialog, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(dialog._wallpaper_seed, "schedule", lambda: None)
    dialog.showEvent(QShowEvent())
    dialog.showEvent(QShowEvent())
    assert prepared == [1]
