"""The pause glow (design decision 13): one gentle pulse at each pause edge, placed around the
darkening layer's fade. Pausing, the dim and PAUSED fade in, then the pulse plays; resuming, the pulse plays at full,
then the dim fades out. The display manager sequences it with the fades it owns; a pulse always settles on its own and
nothing runs while held. Routes are driven on the real manager, stepped; pixels through the hidden host."""
from __future__ import annotations

import numpy as np
import pytest

from tests._display_manager_doubles import settings_exit_lengths, start_exit_lift
from engine import paused_overlay
from engine.pause_owner import PAUSE_AUTO_TIME, PAUSE_USER
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import composed_scene  # noqa: F401  (fixture)
from tests.test_settings_paused_overlay import PAUSED_FADE_MS, _overlay, _real_paused_fade, _roots, _label_rect
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

PULSE_MS = paused_overlay.PAUSED_GLOW_PULSE_MS        # read before any rig zeroes it


def _glow(m):
    return {round(float(root.property("pausedGlowFactor") or 0.0), 3) for root in _roots(m)}


def _real_timings(m):
    _real_paused_fade(m)
    m.monkeypatch.setattr(paused_overlay, "PAUSED_GLOW_PULSE_MS", PULSE_MS)


def _step(coordinator, ms):
    coordinator._timeline.pause()
    coordinator._timeline.setCurrentTime(ms)


def _pause_in(m, reason=PAUSE_USER):
    """Pause, check the dim's fade in carries no glow, and finish it: the pulse (if any) is what starts there."""
    _real_timings(m)
    m.rig.engine.pause_owner.set_reason(reason, True)
    fade = m.manager.paused_overlay._fade
    _step(fade, PAUSED_FADE_MS // 2)
    assert 0.0 < min(_overlay(m)) < 1.0 and _glow(m) == {0.0}       # the dim is still fading in: no glow yet
    assert m.manager.paused_overlay._pulse is None
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _overlay(m) == {1.0}
    return m.manager.paused_overlay._pulse


def _paused_and_settled(m, reason=PAUSE_USER):
    _step(_pause_in(m, reason), PULSE_MS)
    assert _glow(m) == {0.0} and m.manager.paused_overlay._pulse is None


def test_pausing_pulses_once_after_the_dim_is_fully_in_and_settles(frig):
    m = frig
    pulse = _pause_in(m)
    assert pulse is not None
    _step(pulse, PULSE_MS // 2)
    assert min(_glow(m)) > 0.9 and _overlay(m) == {1.0}              # the swell's peak, at full
    _step(pulse, PULSE_MS)
    assert _glow(m) == {0.0} and _overlay(m) == {1.0}
    assert m.manager.paused_overlay._pulse is None                       # held paused: nothing runs


def test_resuming_pulses_at_full_and_the_dim_fades_out_after_it(frig):
    m = frig
    _paused_and_settled(m)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    pulse, fade = m.manager.paused_overlay._pulse, m.manager.paused_overlay._fade
    assert pulse is not None and fade is not None
    _step(pulse, PULSE_MS // 2)
    _step(fade, PULSE_MS // 2)                                        # inside the fade's hold
    assert _overlay(m) == {1.0} and min(_glow(m)) > 0.9               # glowing at full; the dim has not moved
    _step(pulse, PULSE_MS)
    fade._timeline.setCurrentTime(PULSE_MS + PAUSED_FADE_MS // 2)
    assert 0.0 < min(_overlay(m)) < 1.0 and _glow(m) == {0.0}         # the fade follows the settled pulse
    fade._timeline.setCurrentTime(PULSE_MS + PAUSED_FADE_MS)
    assert _overlay(m) == {0.0} and m.manager.paused_overlay._pulse is None


@pytest.mark.parametrize("route", ["auto_reason", "space"])
def test_every_resume_route_pulses_before_its_fade(frig, route):
    m = frig
    reason = PAUSE_AUTO_TIME if route == "auto_reason" else PAUSE_USER
    _paused_and_settled(m, reason)
    if route == "auto_reason":
        m.rig.engine.pause_owner.set_reason(PAUSE_AUTO_TIME, False)
    else:
        m.manager.pause.press_space(m.manager.displays[0])                  # the Space route: manual resume
    fade = m.manager.paused_overlay._fade
    fade._timeline.pause()
    assert m.manager.paused_overlay._pulse is not None
    assert fade.remaining_ms >= PULSE_MS + PAUSED_FADE_MS - 20         # the fade holds for the pulse


class _RenewingOwner:
    """A Visualizer whose renewed session has not brought a frame yet (``call_when_renewed``)."""

    def __init__(self, waits=True):
        self.waits, self.callback, self.edges = waits, None, []

    def set_park_reason(self, reason, active):
        self.edges.append((reason, active))
        return True

    def call_when_renewed(self, callback):
        assert ("paused", False) in self.edges                        # asked once the renewal has begun, never before
        self.callback = callback if self.waits else None
        return self.waits


def _resumed_over_a_renewal(m, monkeypatch, *, waits=True):
    """Paused and settled, then resumed with a Visualizer that is still renewing: (the owner, the deadlines armed)."""
    from core.threading.manager import ThreadManager
    from types import SimpleNamespace

    owner, armed = _RenewingOwner(waits), []
    _paused_and_settled(m)
    monkeypatch.setattr(m.manager, "_quick_visualizer_owner", owner, raising=False)
    monkeypatch.setattr(m.manager.pause, "_pause_visualizer",
                        lambda state: owner.set_park_reason("paused", bool(state.paused)))

    def single_shot(delay_ms, callback, *args):
        handle = SimpleNamespace(delay_ms=delay_ms, fire=lambda: callback(*args), cancelled=False)
        handle.cancel = lambda: setattr(handle, "cancelled", True)
        armed.append(handle)
        return handle

    monkeypatch.setattr(m.manager, "_thread_manager", SimpleNamespace(single_shot=single_shot))
    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(single_shot))
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    return owner, [handle for handle in armed if handle.delay_ms == paused_overlay.RESUME_LIFT_DEADLINE_MS]


@pytest.mark.parametrize("ended_by", ["first frame", "deadline"])       # a slow helper, and one that failed
def test_a_resume_holds_paused_until_the_visualizers_renewed_session_has_a_frame_or_the_deadline(frig, monkeypatch,
                                                                                                ended_by):
    """C6: PAUSED left a frozen picture behind when the helper took longer than the pulse."""
    m = frig
    owner, (deadline,) = _resumed_over_a_renewal(m, monkeypatch)
    _step(m.manager.paused_overlay._pulse, PULSE_MS)                      # the pulse has settled; still no frame
    assert m.manager.paused_overlay._fade is None and _overlay(m) == {1.0}
    owner.callback() if ended_by == "first frame" else deadline.fire()
    fade = m.manager.paused_overlay._fade
    assert fade is not None and fade.remaining_ms <= PAUSED_FADE_MS    # nothing left to hold for
    assert deadline.cancelled
    owner.callback(), deadline.fire()                                   # the late one changes nothing
    assert m.manager.paused_overlay._fade is fade
    _step(fade, PAUSED_FADE_MS)
    assert _overlay(m) == {0.0}


def test_a_frame_during_the_pulse_leaves_the_lift_to_the_pulses_rest(frig, monkeypatch):
    m = frig
    owner, _deadlines = _resumed_over_a_renewal(m, monkeypatch)
    _step(m.manager.paused_overlay._pulse, PULSE_MS // 2)
    owner.callback()
    fade = m.manager.paused_overlay._fade
    fade._timeline.pause()
    assert fade.remaining_ms == pytest.approx(PULSE_MS - PULSE_MS // 2 + PAUSED_FADE_MS, abs=20)


def test_a_pause_during_the_wait_drops_it(frig, monkeypatch):
    m = frig
    owner, (deadline,) = _resumed_over_a_renewal(m, monkeypatch)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    assert deadline.cancelled
    owner.callback(), deadline.fire()
    assert m.manager.paused_overlay._fade is None and _overlay(m) == {1.0}


def test_negative_control_with_no_renewal_waiting_the_lift_runs_at_once(frig, monkeypatch):
    m = frig
    _owner, deadlines = _resumed_over_a_renewal(m, monkeypatch, waits=False)
    assert deadlines == [] and m.manager.paused_overlay._fade is not None


def test_the_settings_exit_lift_pulses_first_then_lifts(frig):
    m = frig
    _real_timings(m)
    m.manager.paused_overlay.set_opacity(1.0)                  # the session's PAUSED is up
    settings_exit_lengths(m.monkeypatch, paused_lift_ms=1000)
    start_exit_lift(m.manager)
    lift, pulse = m.manager.renewal_fades._reveal, m.manager.paused_overlay._pulse
    assert pulse is not None
    _step(pulse, PULSE_MS // 2)
    _step(lift, PULSE_MS // 2)
    assert _overlay(m) == {1.0} and min(_glow(m)) > 0.9
    _step(pulse, PULSE_MS)
    lift._timeline.setCurrentTime(PULSE_MS + 500)
    assert 0.0 < min(_overlay(m)) < 1.0 and _glow(m) == {0.0}
    lift._timeline.setCurrentTime(PULSE_MS + 1000)
    assert _overlay(m) == {0.0}


def test_a_pause_during_the_resume_pulse_keeps_paused_and_the_pulse_settles_uncut(frig):
    m = frig
    _paused_and_settled(m)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    pulse = m.manager.paused_overlay._pulse
    _step(pulse, PULSE_MS // 2)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    assert m.manager.paused_overlay._fade is None and _overlay(m) == {1.0}
    assert m.manager.paused_overlay._pulse is pulse and min(_glow(m)) > 0.9    # never cut to 0
    _step(pulse, PULSE_MS)
    assert _glow(m) == {0.0} and _overlay(m) == {1.0}


def test_a_resume_during_the_arrival_pulse_holds_for_its_rest_without_restarting(frig):
    m = frig
    pulse = _pause_in(m)
    _step(pulse, PULSE_MS // 4)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    assert m.manager.paused_overlay._pulse is pulse                       # the same pulse, not a new one
    fade = m.manager.paused_overlay._fade
    fade._timeline.pause()
    assert fade.remaining_ms == pytest.approx(PULSE_MS - PULSE_MS // 4 + PAUSED_FADE_MS, abs=20)


def test_negative_control_with_the_glow_off_nothing_pulses_and_a_resume_fades_at_once(frig):
    m = frig
    m.rig.manager.set("accessibility.pause.resume_glow_enabled", False)
    assert _pause_in(m) is None
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    fade = m.manager.paused_overlay._fade
    fade._timeline.pause()
    assert m.manager.paused_overlay._pulse is None
    assert fade.remaining_ms <= PAUSED_FADE_MS                         # no hold


def test_the_strength_and_the_toggle_reach_the_scene(frig):
    m = frig
    store = m.rig.manager
    store.set("accessibility.pause.resume_glow_strength", 100)
    m.manager.apply_live_hud_presentation(refresh_menus=False)
    assert {round(float(r.property("pausedGlowStrength")), 2) for r in _roots(m)} == {1.0}
    store.set("accessibility.pause.resume_glow_strength", 20)
    m.manager.apply_live_hud_presentation(refresh_menus=False)
    assert {round(float(r.property("pausedGlowStrength")), 2) for r in _roots(m)} == {0.2}
    store.set("accessibility.pause.resume_glow_enabled", False)
    m.manager.apply_live_hud_presentation(refresh_menus=False)
    assert {float(r.property("pausedGlowStrength")) for r in _roots(m)} == {0.0}     # the toggle off: absent


def _frame(sc, *, enabled: bool, strength: int = 50, overlay: float = 1.0, factor: float = 1.0):
    store = sc.store
    store.set("accessibility.pause.resume_glow_enabled", enabled)
    store.set("accessibility.pause.resume_glow_strength", strength)
    sc.manager.apply_live_hud_presentation(refresh_menus=False)
    controller = sc.display.unit.runtime.scene_controller
    controller.set_settings_paused_opacity(overlay)
    controller.set_paused_glow_factor(factor)
    return sc.display.grab()


def _plainly_visible(on, off, region) -> bool:
    """The operator's bar for 100 %: plainly visible (12 Dec, "not noticable whatsoever even at 100%"). Measured at
    this scene's size: the pulse's peak at 100 % moves about 4,900 pixels by 64 or more (maximum 147)."""
    delta = np.abs(on[region][..., :3].astype(int) - off[region][..., :3].astype(int)).max(axis=2)
    return int((delta >= 64).sum()) >= 1000 and int(delta.max()) >= 100


def test_pixels_the_pulse_is_plain_at_100_gentle_at_50_and_absent_at_rest(composed_scene):
    sc = composed_scene
    x0, y0, x1, y1 = _label_rect(sc.display)
    pad = 60
    region = (slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad))
    off = _frame(sc, enabled=False, factor=0.0)
    peak_max = _frame(sc, enabled=True, strength=100)
    peak_default = _frame(sc, enabled=True, strength=50)
    assert _plainly_visible(peak_max, off, region)
    delta = lambda a: float(np.abs(a[region][..., :3].astype(int) - off[region][..., :3].astype(int)).sum())  # noqa: E731
    assert 0.0 < delta(peak_default) < delta(peak_max)                 # 50 % is seen, and gentler
    rest = _frame(sc, enabled=True, strength=100, factor=0.0)
    assert np.array_equal(rest[region], off[region])                   # held: the glow on or off is the same frame
    # Negative control: the old design's peak (the swell at half the overlay's opacity, mid-leave) fails the bar.
    old_off = _frame(sc, enabled=False, overlay=0.5, factor=0.0)
    old_peak = _frame(sc, enabled=True, strength=100, overlay=0.5)
    assert not _plainly_visible(old_peak, old_off, region)
