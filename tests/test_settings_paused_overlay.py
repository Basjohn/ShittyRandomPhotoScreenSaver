"""An open Settings session dims every display behind a bold centred PAUSED (operator, 6 Dec).

The overlay is a scene layer (``DisplayScene.qml`` ``settingsPausedOverlay``) written frame by frame, never animated in
QML. The open fades it in FIRST with the start-up reveal's coordinator (operator, 6 Dec: "The pause fade can be first":
``PausedOverlay.fade_in``), and the session builds and shows its dialog once it is up; a renewed exit
holds it while the renewed widgets' gates open behind it and then lifts it (operator, 7 Dec; that reveal's order and
timing are stepped in ``tests/test_settings_exit_renewal.py``). Pixels are read from a real composed display drawn by the process's
hidden native host (no window is shown, mapped or grabbed: ``tests.test_settings_live_pixels_l2``'s harness). Gates are
relations between frames, nothing pinned.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from engine import renewal_fades
from engine.renewal_fades import RenewalFades
from tests._display_manager_doubles import settings_exit_lengths, start_exit_lift
from engine import display_manager as dm, paused_overlay, settings_input_hold
from engine.pause_owner import MANUAL_RESUME_REASONS, PAUSE_MINIMIZED, PAUSE_SAVER, PAUSE_SETTINGS_SESSION, PAUSE_USER
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import REBUILD, frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import (  # noqa: F401  (fixtures)
    _another,
    _deliver,
    _differs,
    _outside_differs,
    _where,
    _settle,
    composed_scene,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _wait(app, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    _settle(app)


def _label_rect(display):
    """The PAUSED label's rectangle in device pixels (x0, y0, x1, y1)."""
    from PySide6.QtQuick import QQuickItem

    label = display.root.findChild(QQuickItem, "settingsPausedLabel")
    assert label is not None
    top_left = label.mapToItem(display.root, 0.0, 0.0)
    x0, y0 = int(top_left.x() * display.dpr), int(top_left.y() * display.dpr)
    return x0, y0, x0 + int(label.width() * display.dpr), y0 + int(label.height() * display.dpr)


def _luma(frame):
    return frame[..., :3].astype(float).mean(axis=2)


#: The product's value, read before any fixture replaces it (the rigs make both fades immediate).
PAUSED_FADE_MS = paused_overlay.SETTINGS_PAUSED_FADE_MS


def _paused_in(sc):
    """Open the session and let the PAUSED fade and the glow's pulse after it (decision 13) run to their end."""
    sc.rig.open()
    sc.rig.drain()
    _wait(sc.app, (PAUSED_FADE_MS + paused_overlay.PAUSED_GLOW_PULSE_MS) / 1000.0 + 0.3)


# --- the edges on the real manager -----------------------------------------------------------------------------------------

def _roots(m):
    return [unit.runtime.scene_controller._scene_root for unit in m.manager.displays]


def _overlay(m):
    return {round(float(root.property("settingsPausedOpacity")), 3) for root in _roots(m)}


def _real_paused_fade(m):
    m.monkeypatch.setattr(paused_overlay, "SETTINGS_PAUSED_FADE_MS", PAUSED_FADE_MS)


def test_settings_open_brings_paused_in_on_every_display_and_the_exit_reveal_lifts_it(frig):
    m = frig
    assert _overlay(m) == {0.0}
    m.rig.open()
    assert _overlay(m) == {1.0}
    _close(m.rig)
    assert m.rig.stops == [] and _overlay(m) == {0.0}


def _opened_fade(m):
    _real_paused_fade(m)
    m.rig.open()
    fade = m.manager.paused_overlay._fade
    assert fade is not None and fade.is_started
    fade._timeline.pause()
    return fade


def test_the_pause_fade_runs_first_and_the_dialog_is_built_once_it_is_up(frig):
    from engine import settings_session as s

    m = frig
    fade = _opened_fade(m)
    session = m.rig.engine._settings_session
    assert session.state == s.OPENING and session.dialog is None          # nothing built while the overlay fades in
    fade._timeline.setCurrentTime(PAUSED_FADE_MS // 2)
    (half,) = _overlay(m)
    assert half == pytest.approx(0.5, abs=0.01)     # InOutCubic's midpoint: eased, one value on every display
    assert session.dialog is None
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _overlay(m) == {1.0} and m.manager.paused_overlay._fade is None
    assert session.state == s.OPEN and session.dialog is not None         # built and shown once PAUSED is up
    _close(m.rig)
    assert m.rig.stops == []


def test_an_exit_during_the_pause_fade_builds_no_dialog(frig):
    from engine import settings_session as s

    m = frig
    fade = _opened_fade(m)
    session = m.rig.engine._settings_session
    s.abort_session(m.rig.engine)
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert session.state == s.ABORTED and session.dialog is None and m.rig.engine._settings_session is None


def test_a_cancelled_open_is_never_continued_by_a_later_fade(frig):
    m, told = frig, []
    _real_paused_fade(m)
    overlay = m.manager.paused_overlay
    overlay.fade_to(1.0, start=False)
    assert overlay.fade_in(lambda: told.append("dialog"))
    overlay.cancel_fade()
    overlay.fade_to(1.0, start=True)
    overlay._fade._timeline.pause()
    overlay._fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _overlay(m) == {1.0} and told == []


def _exit_gestures(window):
    """What exits the runtime from a display: Escape, a left click, a mouse move past the saver's threshold."""
    from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QMouseEvent

    def mouse(kind, x, button, buttons):
        point = QPointF(x, 40.0)
        return QMouseEvent(kind, point, point, button, buttons, Qt.KeyboardModifier.NoModifier)

    events = [QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier),
              mouse(QEvent.Type.MouseButtonPress, 40.0, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton),
              mouse(QEvent.Type.MouseButtonRelease, 40.0, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)]
    events += [mouse(QEvent.Type.MouseMove, 40.0 + step * 60.0, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)
               for step in range(4)]
    for event in events:
        QCoreApplication.sendEvent(window, event)
    return len(events)


def _exits(m):
    exits: list = []
    m.manager.exit_requested.connect(lambda: exits.append(True))
    return exits


def test_the_displays_input_is_held_while_the_pause_fade_runs_as_the_modal_dialog_holds_it(frig):
    """No dialog exists while PAUSED fades in, so nothing modal holds the displays yet: an Escape, a click or (in the
    saver) a mouse move would exit the runtime under the opening session. The fade holds their input; the hold is gone
    once the fade has ended and the session built its modal dialog."""
    from engine import settings_session as s

    m = frig
    exits = _exits(m)
    fade = _opened_fade(m)
    session = m.rig.engine._settings_session
    windows = [unit.runtime.window for unit in m.manager.displays]
    sent = sum(_exit_gestures(window) for window in windows)
    assert exits == [] and m.rig.stops == []
    assert m.manager._settings_input_hold.held == sent
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert session.state == s.OPEN and session.dialog is not None
    assert m.manager._settings_input_hold is None                        # the modal dialog holds them from here
    _close(m.rig)
    assert m.rig.stops == []


def test_an_open_that_fails_to_build_releases_the_displays_input(frig):
    """The build after the fade raises: the abandoned open unparks, PAUSED lifts and the displays take input again."""
    from engine import settings_session as s

    m = frig
    exits = _exits(m)
    fade = _opened_fade(m)

    def boom(_rig):
        raise RuntimeError("constructor failed")
    m.rig.dialog_hook = boom
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert m.rig.engine._settings_session is None and m.manager._settings_input_hold is None
    _exit_gestures(m.manager.displays[0].runtime.window)
    assert exits                                                         # the displays take input again


def test_the_managers_cleanup_ends_a_running_pause_fade_and_its_hold(frig):
    """A process exit aborts the session (no close decision) and retires the generation: the fade and the hold end with
    it, so no coordinator or event filter outlives the windows they served."""
    from engine import settings_session as s

    m = frig
    fade = _opened_fade(m)
    s.abort_session(m.rig.engine)
    hold = m.manager._settings_input_hold
    assert hold is not None                                              # a process exit's teardown follows the abort
    from tests.test_settings_live_family_presence_l3a import _retire_manager

    finished: list = []
    fade.completed.connect(lambda *_: finished.append(True))
    _retire_manager(m.app, m.manager)                                    # the teardown's cleanup()
    assert m.manager._settings_input_hold is None and m.manager.paused_overlay._fade is None
    import shiboken6
    if shiboken6.isValid(fade) and shiboken6.isValid(fade._timeline):    # deleteLater may already have run
        fade._timeline.setCurrentTime(PAUSED_FADE_MS)                    # a cancelled coordinator completes nothing
    assert finished == []


def test_negative_control_without_the_hold_an_escape_during_the_pause_fade_exits(frig):
    m = frig
    m.monkeypatch.setattr(settings_input_hold.SettingsInputHold, "eventFilter", lambda self, watched, event: False)
    exits = _exits(m)
    fade = _opened_fade(m)
    _exit_gestures(m.manager.displays[0].runtime.window)
    assert exits                                                         # the gap the hold closes
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    _close(m.rig)


def test_an_unpark_without_a_renewal_lifts_paused_with_its_own_fade(frig):
    """An abandoned open unparks without renewing anything: no exit reveal, the overlay fades out alone."""
    m = frig
    faded: list = []
    pause = m.rig.engine.pause_owner
    pause.set_reason(PAUSE_SETTINGS_SESSION, True)
    assert _overlay(m) == {0.0} and not m.manager.paused_overlay._fade.is_started   # waits for the session
    assert m.manager.paused_overlay.fade_in(lambda: faded.append(True)) is True
    assert _overlay(m) == {1.0} and faded == [True]
    pause.set_reason(PAUSE_SETTINGS_SESSION, False)
    assert _overlay(m) == {0.0}


def test_a_pause_other_than_the_session_shows_paused_at_once(frig):
    """Every pause reason shows PAUSED (design decision 2); only the session's open waits to start the fade (its dialog
    is built once the overlay is up). The negative control is the session's reason itself (above)."""
    m = frig                                                            # the rig's fades complete as they start
    pause = m.rig.engine.pause_owner
    pause.set_reason(PAUSE_USER, True)
    assert _overlay(m) == {1.0}                                         # no session to start it: it ran at once
    pause.set_reason(PAUSE_SETTINGS_SESSION, True)                     # Settings opened during the user pause
    assert m.manager.paused_overlay.fade_in(lambda: None) is False     # already up: the session builds at once
    assert _overlay(m) == {1.0}                                         # still paused, by the session now
    pause.set_reason(PAUSE_SETTINGS_SESSION, False)
    assert _overlay(m) == {0.0}


def test_a_refusal_after_the_unpark_shows_paused_again_for_the_fallback(frig):
    m = frig
    m.monkeypatch.setattr(dm.DisplayManager, "finish_live_presence",
                          lambda self, admitted: (_ for _ in ()).throw(RuntimeError("synthetic")))
    m.rig.open()
    m.rig.drain()
    _close(m.rig)
    assert m.rig.stops == REBUILD and _overlay(m) == {1.0}          # re-parked for the rebuild


# --- the pixels ------------------------------------------------------------------------------------------------------------

def _outside_label(display, shape):
    x0, y0, x1, y1 = _label_rect(display)
    mask = np.ones(shape[:2], dtype=bool)
    mask[y0:y1, x0:x1] = False
    return mask


def test_the_open_session_dims_the_display_behind_a_centred_paused(composed_scene):
    sc = composed_scene
    display = sc.display
    before = display.grab()
    _paused_in(sc)
    opened = display.grab()
    x0, y0, x1, y1 = _label_rect(display)
    assert x0 < display.root.width() / 2 * display.dpr < x1 and y0 < display.root.height() / 2 * display.dpr < y1
    outside = _outside_label(display, before.shape)
    dimmed = _luma(opened)[outside].mean()
    assert dimmed < _luma(before)[outside].mean() * 0.7, "the display is not dimmed while Settings is open"
    assert (_luma(opened)[y0:y1, x0:x1] > dimmed + 80).mean() > 0.05, "no bright PAUSED strokes in the label"
    # The label at 80 % (decision 5, 13.6; it was 90 % from the operator's 7 Dec): its strokes are 0.8 white over the dimmed
    # scene (at most 0.55 of 255 behind them), so under 224, never full white; at 100 % the stroke centres were 255.
    brightest = float(opened[y0:y1, x0:x1, :3].max())
    assert 0.8 * 255 - 4 <= brightest <= 0.8 * 255 + 0.2 * 0.55 * 255 + 1, brightest
    _close(sc.rig)
    assert sc.rig.stops == []


EXIT_STEP_MS = 100


def _exit_coordinator(m):
    return m.manager.renewal_fades._fade_out or m.manager.renewal_fades._reveal


def _exit_running(m):
    return (_exit_coordinator(m) is not None or m.manager.renewal_fades._pending)


def _play_exit_in_steps(sc, sample):
    """Play the exit's fade-out, hold, reveal and PAUSED lift on the real coordinators and their real lengths, but
    step each one's own timeline (``EXIT_STEP_MS`` at a time) instead of letting wall time carry it: under machine load
    a wall-clock sampler sees the 1.5 s lift in a handful of frames or none, and a flake says nothing about the
    product. Returns ``sample()`` after every step. The only waits are on the product's own signal: the next
    coordinator exists (the renewal admits behind the closed gates between two of them)."""
    levels, held, guard = [], set(), time.monotonic() + 60.0
    while _exit_running(sc) and time.monotonic() < guard:
        coordinator = _exit_coordinator(sc)
        if coordinator is None:                           # the renewal is still admitting: wait for its coordinator
            _wait(sc.app, 0.02)
            continue
        timeline = coordinator._timeline
        if id(coordinator) not in held:
            held.add(id(coordinator))
            timeline.pause()                              # from here the step, not the clock, moves it
        timeline.setCurrentTime(min(timeline.totalDuration(), timeline.currentTime() + EXIT_STEP_MS))
        _settle(sc.app)
        levels.append(sample())
    assert not _exit_running(sc), "the exit's fade-out and reveal never ended"
    return levels


def _gradual_frames(levels, paused_level, revealed_level):
    return [level for level in levels if paused_level + 2.0 < level < revealed_level - 2.0]


def test_a_lift_that_snaps_has_no_gradual_frames_negative_control(composed_scene, monkeypatch):
    """The gradual-frames count below really fails on a PAUSED lift that snaps (1 ms), stepped the same way."""
    sc = composed_scene
    display = sc.display
    before = display.grab()
    outside = _outside_label(display, before.shape) & ~display.widgets_mask(before.shape)
    _paused_in(sc)
    paused_level = _luma(display.grab())[outside].mean()
    settings_exit_lengths(monkeypatch, paused_lift_ms=1)
    _close(sc.rig)
    levels = _play_exit_in_steps(sc, lambda: _luma(display.grab())[outside].mean())
    assert len(_gradual_frames(levels, paused_level, _luma(before)[outside].mean())) < 3, levels


def test_the_exit_reveal_brightens_gradually_and_ends_on_the_frame_before_the_session(composed_scene):
    """The real hold and lengths, read on the wallpaper alone (outside the label and every widget: the renewed widgets are
    hidden through the hold and fade in, darkening their own areas): a frame inside the hold is still paused, the bare
    wallpaper stays dimmed while the widgets fade in behind PAUSED and brightens only as PAUSED lifts, monotonically
    (no snap), and once it ends the frame is the frame before the session."""
    sc = composed_scene
    display = sc.display
    before = display.grab()
    outside = _outside_label(display, before.shape) & ~display.widgets_mask(before.shape)
    assert outside.sum() > 10000                   # tens of thousands of bare wallpaper pixels
    _paused_in(sc)
    paused_level = _luma(display.grab())[outside].mean()
    _close(sc.rig)
    # The old layer fades out behind the held dim first, then the renewal and the exit's reveal.
    assert sc.rig.stops == [] and sc.manager.renewal_fades._fade_out is not None
    levels = [_luma(display.grab())[outside].mean()]
    assert levels[0] <= paused_level + 1.0, "the exit did not hold behind PAUSED"
    levels += _play_exit_in_steps(sc, lambda: _luma(display.grab())[outside].mean())
    _wait(sc.app, 0.3)
    after = display.grab()
    # Every pixel but a sliver: the renewal re-creates each card's images, and a re-created texture can land elsewhere in
    # the scene graph's atlas, so one edge column of a small icon may sample differently (seen once at a 16 px icon).
    changed = int(np.count_nonzero(np.any(before != after, axis=2)))
    assert changed <= 64, (
        f"the frame after the exit reveal is not the frame before the session: {_where(before, after)} "
        f"{ {w: display.rect(w) for w in display.unit.presenter.bound_widget_ids} }")
    rising = [b - a for a, b in zip(levels, levels[1:])]
    assert min(rising) > -1.0, f"the reveal darkened on the way: {levels}"
    inside = _gradual_frames(levels, paused_level, _luma(before)[outside].mean())
    assert len(inside) >= 3, f"no gradual frames between paused and revealed: {levels}"


def test_the_old_widgets_fade_out_gradually_behind_the_held_dim(composed_scene, monkeypatch):
    """Operator, 6 Dec: "can't the old widgets ... fade out at settings close before the new ones fade in? Fade out before
    the dim fades out? Gently." Stepped on the real coordinator: half way, the widgets' area is the even blend of the
    dimmed widgets and the dimmed bare wallpaper; the wallpaper around them holds at the paused level throughout; at the
    end the widgets are gone while PAUSED is still up."""
    sc = composed_scene
    display = sc.display
    real = RenewalFades.start_fade_out

    def start_paused(self, fade, on_faded):
        started = real(self, fade, on_faded)
        if started and self._fade_out is not None:
            self._fade_out._timeline.pause()
        return started

    monkeypatch.setattr(RenewalFades, "start_fade_out", start_paused)
    _paused_in(sc)
    shown = display.grab()
    widgets = display.widgets_mask(shown.shape) & _outside_label(display, shown.shape)
    outside = _outside_label(display, shown.shape) & ~display.widgets_mask(shown.shape)
    _close(sc.rig)
    fade = sc.manager.renewal_fades._fade_out
    assert fade is not None and sc.manager.renewal_fades._reveal is None
    fade._timeline.setCurrentTime(renewal_fades.SETTINGS_EXIT.fade_out_ms // 2)
    _settle(sc.app)
    half = display.grab()
    fade._timeline.setCurrentTime(renewal_fades.SETTINGS_EXIT.fade_out_ms - 1)
    _settle(sc.app)
    gone = display.grab()
    assert sc.manager.renewal_fades._fade_out is fade and _overlay_of(sc) == {1.0}     # PAUSED still up, nothing renewed
    a, b, h = (frame[..., :3].astype(float) for frame in (shown, gone, half))
    moving = widgets & (np.abs(a - b).max(axis=2) > 24)                 # where the widgets differ from the bare wallpaper
    assert moving.sum() > 2000
    blend = np.abs(h - (a + b) / 2.0)[moving].mean()
    assert blend < 0.2 * np.abs(a - b)[moving].mean(), "half way is not the even blend of shown and gone"
    for frame in (half, gone):
        assert abs(_luma(frame)[outside].mean() - _luma(shown)[outside].mean()) < 1.0   # the dim holds
    fade._timeline.setCurrentTime(renewal_fades.SETTINGS_EXIT.fade_out_ms)                         # the renewal and the reveal follow
    assert sc.manager.renewal_fades._fade_out is None and sc.manager.renewal_fades._reveal is not None


def _overlay_of(sc):
    return {round(float(unit.runtime.scene_controller._scene_root.property("settingsPausedOpacity")), 3)
            for unit in sc.manager.displays}


def test_negative_control_without_the_paused_edge_the_open_frame_is_not_dimmed(composed_scene, monkeypatch):
    monkeypatch.setattr(paused_overlay.PausedOverlay, "fade_to", lambda self, target, *, start: None)
    sc = composed_scene
    before = sc.display.grab()
    _paused_in(sc)
    assert not _differs(before, sc.display.grab())
    _close(sc.rig)


def test_an_edit_while_paused_still_shows_through_the_dim_and_only_on_its_widget(composed_scene):
    sc = composed_scene
    _paused_in(sc)
    paused = sc.display.grab()
    key = "widgets.clock.color"
    sc.store.set(key, _another(sc.store.get(key), "colour"))
    _deliver()
    edited = sc.display.grab()
    assert _differs(paused, edited, sc.display.rect("clock")), "the edit does not show through the PAUSED dim"
    assert not _outside_differs(paused, edited, sc.display, ["clock"])
    _close(sc.rig)
    assert sc.rig.stops == []


@pytest.mark.parametrize("reason", MANUAL_RESUME_REASONS)
def test_settings_opened_over_a_pause_resumes_at_its_close(frig, reason):
    """O1: the pause it opened over outlived the session, so PAUSED stayed up after the close. The session takes it
    over, and its close is the ordinary one."""
    m = frig
    pause = m.rig.engine.pause_owner
    pause.set_reason(reason, True)
    assert _overlay(m) == {1.0}
    m.rig.open()
    assert _overlay(m) == {1.0} and pause.reasons == {PAUSE_SETTINGS_SESSION}
    _close(m.rig)
    assert pause.reasons == frozenset() and _overlay(m) == {0.0}


@pytest.mark.parametrize("held", [PAUSE_MINIMIZED, PAUSE_SAVER])
def test_the_exit_reveal_does_not_lift_paused_while_another_reason_holds(frig, held):
    """The session's exit reveal lifts PAUSED only when nothing else pauses the saver (plan 13.6, the pause audit of 12
    Dec): Minimize or the Screensaver over the Dashboard, which no session takes over. The negative control is the same
    close with no other reason (above)."""
    m = frig
    pause = m.rig.engine.pause_owner
    pause.set_reason(held, True)
    assert _overlay(m) == {1.0}
    m.rig.open()
    assert _overlay(m) == {1.0}
    _close(m.rig)
    assert pause.reasons == frozenset({held})
    assert _overlay(m) == {1.0}
    pause.set_reason(held, False)
    assert _overlay(m) == {0.0}                                         # and lifts when that clears


def test_a_reason_clearing_during_the_exit_lift_lets_the_lift_carry_it_down_without_a_jump(frig):
    """Settings closes during a user pause (the lift holds PAUSED at full); the user resumes mid-lift: the lift's end
    follows the state, rebased from where the overlay stands, so PAUSED falls to 0 at the lift's end, never jumping up."""
    m = frig
    pause = m.rig.engine.pause_owner
    pause.set_reason(PAUSE_USER, True)
    assert _overlay(m) == {1.0}
    settings_exit_lengths(m.monkeypatch, paused_lift_ms=1000)
    start_exit_lift(m.manager)
    lift = m.manager.renewal_fades._reveal
    lift._timeline.pause()
    lift._timeline.setCurrentTime(400)
    assert _overlay(m) == {1.0}                                          # held by the user's pause while it runs
    pause.set_reason(PAUSE_USER, False)                                  # the user resumes mid-lift
    assert m.manager.renewal_fades._reveal is lift                       # the lift carries it; no fade of its own starts
    seen = []
    for time_ms in (550, 700, 850, 1000):
        lift._timeline.setCurrentTime(time_ms)
        seen.append(min(_overlay(m)))
    assert seen == sorted(seen, reverse=True) and seen[0] <= 1.0         # monotone: never a jump up
    assert seen[-1] == 0.0


def test_negative_control_a_reason_arriving_during_the_lift_holds_it_at_full(frig):
    m = frig
    m.manager.paused_overlay.set_opacity(1.0)
    settings_exit_lengths(m.monkeypatch, paused_lift_ms=1000)
    start_exit_lift(m.manager)
    lift = m.manager.renewal_fades._reveal
    lift._timeline.pause()
    lift._timeline.setCurrentTime(300)
    assert 0.0 < min(_overlay(m)) < 1.0                                  # lifting, nothing holds
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)                # a reason arrives mid-lift
    lift._timeline.setCurrentTime(1000)
    assert _overlay(m) == {1.0}                                          # rebased to rise back and stay held
