"""L7-a: pixel shift no longer takes the full rebuild at the Settings exit. It is the auxiliary controller's, which the
renewal keeps; its setter is re-callable (an identical configuration neither stops nor restarts the shift timer), so it
joins the HUD presentation dimming, halo and glow already re-project, in the fresh bind's own order (dimming, pixel
shift, halo and glow: ``DisplayManager._apply_quick_hud_presentation``, which the fresh bind calls too).

The real display manager (two offscreen displays, never shown) through the real session over a real store, compared
with a fresh start from the same store. Control: without the entries the close rebuilds.
"""
from __future__ import annotations

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import _fresh_start, frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_ENABLED = "accessibility.pixel_shift.enabled"
_RATE = "accessibility.pixel_shift.rate"


def _shift(unit):
    state = unit.runtime.auxiliary_controller.state
    return state.pixel_shift_enabled, state.shifts_per_minute


def _session_writing(m, *, live_while_open: bool = True) -> tuple[bool, int]:
    store = m.rig.manager
    enabled, rate = not store.get_bool(_ENABLED), int(store.get(_RATE)) % 5 + 1
    m.rig.open()
    store.set(_ENABLED, enabled)
    store.set(_RATE, rate)
    _deliver()
    session = m.rig.engine._settings_session
    assert (session.live_blocked is None and not session.live_disabled) is live_while_open
    _close(m.rig)
    return enabled, rate


def test_pixel_shift_reaches_every_kept_display_as_a_fresh_start_has_it(frig):
    m = frig
    enabled, rate = _session_writing(m)
    assert m.rig.stops == []
    assert [_shift(unit) for unit in m.manager.displays] == [(enabled, rate)] * len(m.manager.displays)
    for unit in m.manager.displays:
        auxiliary = unit.runtime.auxiliary_controller
        assert auxiliary._pixel_shift_timer.isActive() is (enabled and not auxiliary._paused)
        if auxiliary._pixel_shift_timer.isActive():
            assert auxiliary._pixel_shift_timer.interval() == 60_000 // rate
    fresh = _fresh_start(m)
    assert [_shift(unit) for unit in fresh.displays] == [_shift(unit) for unit in m.manager.displays]


def test_negative_control_without_the_entries_pixel_shift_rebuilds(frig, monkeypatch):
    m = frig
    for key in (_ENABLED, _RATE):
        monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, key)
    _session_writing(m, live_while_open=False)
    assert m.rig.stops == REBUILD
