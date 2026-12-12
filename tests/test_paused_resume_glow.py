"""The resume glow (Current_Plan 13.6; design decision 13): as PAUSED leaves, by any route, its text and border give one
subtle glow that fades out with it. It is derived at the overlay's single leaving edge
(``QuickSceneController.set_settings_paused_opacity``), never per route, never animated in QML, and costs nothing while
paused or unpaused. Routes are driven on the real manager; pixels through the hidden host."""
from __future__ import annotations

import numpy as np
import pytest

from engine import display_manager as dm
from engine.pause_owner import PAUSE_AUTO_TIME, PAUSE_USER
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import composed_scene  # noqa: F401  (fixture)
from tests.test_settings_paused_overlay import PAUSED_FADE_MS, _overlay, _real_paused_fade, _roots, _wait, _label_rect
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _glow(m):
    return {round(float(root.property("pausedGlowFactor") or 0.0), 3) for root in _roots(m)}


def _hold_paused(m, reason=PAUSE_USER):
    _real_paused_fade(m)
    m.rig.engine.pause_owner.set_reason(reason, True)
    fade = m.manager._settings_paused_fade
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _overlay(m) == {1.0}
    assert _glow(m) == {0.0}                                         # entering is never a glow


def _mid_leave(m):
    fade = m.manager._settings_paused_fade
    assert fade is not None
    fade._timeline.pause()
    fade._timeline.setCurrentTime(PAUSED_FADE_MS // 2)


def test_a_user_pause_cleared_glows_during_the_leave_and_ends_dark(frig):
    m = frig
    _hold_paused(m)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    _mid_leave(m)
    (mid,) = _glow(m)
    assert mid > 0.5                                                 # a swell, peaking mid-leave
    m.manager._settings_paused_fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _overlay(m) == {0.0} and _glow(m) == {0.0}                # gone with PAUSED


def test_an_auto_reason_clearing_glows_too(frig):
    m = frig
    _hold_paused(m, PAUSE_AUTO_TIME)
    m.rig.engine.pause_owner.set_reason(PAUSE_AUTO_TIME, False)
    _mid_leave(m)
    assert min(_glow(m)) > 0.5


def test_space_resuming_glows_through_the_same_edge(frig):
    m = frig
    _hold_paused(m)
    display = m.manager.displays[0]
    m.manager._route_space(display)                                  # the Space route: manual resume
    _mid_leave(m)
    assert min(_glow(m)) > 0.5


def test_the_settings_exit_lift_glows_too(frig):
    m = frig
    _real_paused_fade(m)
    m.manager._project_settings_paused_opacity(1.0)                  # the session's PAUSED is up
    m.monkeypatch.setattr(dm, "SETTINGS_EXIT_PAUSED_LIFT_MS", 1000)
    m.manager._start_settings_exit_paused_lift(delay_ms=0)
    lift = m.manager._settings_exit_reveal
    lift._timeline.pause()
    lift._timeline.setCurrentTime(500)
    assert 0.0 < min(_overlay(m)) < 1.0 and min(_glow(m)) > 0.3
    lift._timeline.setCurrentTime(1000)
    assert _overlay(m) == {0.0} and _glow(m) == {0.0}


def test_negative_control_a_rise_or_a_hold_never_glows(frig):
    m = frig
    _real_paused_fade(m)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    fade = m.manager._settings_paused_fade
    fade._timeline.pause()
    fade._timeline.setCurrentTime(PAUSED_FADE_MS // 2)
    assert 0.0 < min(_overlay(m)) < 1.0 and _glow(m) == {0.0}        # mid-rise: no glow
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)
    assert _glow(m) == {0.0}                                         # held: none, and nothing is running
    assert m.manager._settings_paused_fade is None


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


def _frame_mid_leave(sc, enabled: bool, strength: int = 50):
    store = sc.store
    store.set("accessibility.pause.resume_glow_enabled", enabled)
    store.set("accessibility.pause.resume_glow_strength", strength)
    sc.manager.apply_live_hud_presentation(refresh_menus=False)
    controller = sc.display.unit.runtime.scene_controller
    controller.set_settings_paused_opacity(1.0)
    held = sc.display.grab()
    controller.set_settings_paused_opacity(0.6)                       # a falling step: the leave
    return held, sc.display.grab(), float(controller._scene_root.property("pausedGlowFactor"))


def test_pixels_the_glow_is_visible_in_the_leave_absent_when_off_and_stronger_at_maximum(composed_scene):
    sc = composed_scene
    x0, y0, x1, y1 = _label_rect(sc.display)
    pad = 60
    region = (slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad))
    held_on, leave_on, factor = _frame_mid_leave(sc, True, 50)
    assert factor > 0.5
    held_off, leave_off, factor_off = _frame_mid_leave(sc, False)
    assert not np.array_equal(leave_on[region], leave_off[region])    # the glow is drawn
    held_max, leave_max, _ = _frame_mid_leave(sc, True, 100)
    delta = lambda a, b: float(np.abs(a[region][..., :3].astype(int) - b[region][..., :3].astype(int)).sum())  # noqa: E731
    assert delta(leave_max, leave_off) > delta(leave_on, leave_off)    # the strength reaches it
    assert np.array_equal(held_on[region], held_off[region])           # held paused: glow on or off is the same frame
