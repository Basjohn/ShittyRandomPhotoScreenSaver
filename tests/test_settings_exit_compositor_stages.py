"""L4-a: what the Settings exit applies outside the renewal's fade.

The kept close runs its compositor-level stages in one apply (``engine.settings_live_apply.apply_live_appearance`` with
``renew``): theme typography, scene/card chrome, the renewal, retained geometry, the unpark, presence, the Expanded
overlays, dimming/halo/glow and the transition menu rows. Each must land while every lane's gate is closed, the
Visualizer's gate is closed and PAUSED is held, so the exit shows exactly the renewal's one lane fade and the renewed
Visualizer's one activation fade. Classified, not rebuilt here:

* the wallpaper, its transitions and the sources: the compositor; the sources' in-place rebuild touches no display state
  (the next rotation draws from the new queue) and the rotation timer is the running one's, not the close's;
* dimming is the one stage drawn outside the lanes (``backgroundDimming``, under the widget layers): per edit it is seen
  behind the dialog; held for the close (a widget theme or presence change pending), it changes once, behind the held
  PAUSED dim and before the gates open, as every dimming change does (the menu's toggle included): never faded;
* the Expanded overlays' display style reaches the renewed owner at its admission (the takeover's creation or a
  re-admission publishes them), so the close's republication changes nothing and starts no style fade-through.

The real display manager (two offscreen displays, never shown) through the real session over a real store.
"""
from __future__ import annotations

import pytest

from tests.test_settings_exit_renewal import (
    _finish_the_reveal,
    _gates,
    _held_reveal,
    _paused,
    _startup_revealed,
    _visit,
)
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_theme_l4 import _light_theme
from tests.test_settings_live_visualizer_presence_l3b import _running, real_owner_rig  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

#: Every stage the close can run, in the apply's order (the unpark is the session's resume).
_STAGES = ("apply_live_theme_typography", "apply_live_card_chrome", "renew_live_presentation", "apply_live_geometry",
           "pause.apply_pause_state", "finish_live_presence", "expanded_overlays.publish",
           "apply_live_hud_presentation", "apply_live_context_menus")


@pytest.fixture
def restored_theme():
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme
    from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME

    prior = get_active_widget_theme()
    try:
        set_active_widget_theme(DEFAULT_DARK_WIDGET_THEME)
        yield
    finally:
        set_active_widget_theme(prior)


def _dimming(m):
    from PySide6.QtQuick import QQuickItem

    values = set()
    for unit in m.manager.displays:
        item = unit.runtime.scene_controller._scene_root.findChild(QQuickItem, "backgroundDimming")
        values.add(round(float(item.property("opacity")), 3))
    return values


def _visualizer_gates(m):
    return {round(float(unit.runtime.scene_controller._visualizer_startup_reveal_opacity), 3)
            for unit in m.manager.displays}


def _record_stages(m, monkeypatch):
    """Each close-time stage as it returns: (stage, lane gates, Visualizer gates, PAUSED, dimming)."""
    seen: list = []
    for name in _STAGES:
        owner_name, _, part = name.rpartition(".")
        owner = getattr(m.manager, owner_name) if owner_name else m.manager
        real = getattr(owner, part)

        def recording(*args, _name=name, _real=real, **kwargs):
            result = _real(*args, **kwargs)
            seen.append((_name, _gates(m), _visualizer_gates(m), _paused(m), _dimming(m)))
            return result

        monkeypatch.setattr(owner, part, recording)
    return seen


def _held_for_the_close(m):
    """One session whose edits all wait for the close: the active widget theme changes (the per-edit path then applies
    nothing, ``widget_theme_changes``), with a dimming, a placement, a chrome and a transition activation edit."""
    from core.settings.capability_activation import DEFAULT_RECOVERY_TRANSITION
    from ui.widget_theme_active import set_active_widget_theme

    store = m.rig.manager
    dimming = 35 if int(store.get("accessibility.dimming.opacity") or 0) != 35 else 55          # a percent
    activation = dict(store.get("transitions.activation"))
    name = next(key for key, value in activation.items() if value and key != DEFAULT_RECOVERY_TRANSITION)
    activation[name] = False
    m.rig.open()
    m.rig.drain()
    set_active_widget_theme(_light_theme())
    store.set("accessibility.dimming.enabled", True)
    store.set("accessibility.dimming.opacity", dimming)
    store.set("widgets.clock.position", "Bottom Left")
    store.set("widgets.global.widget_opacity_adjust", 0.2)
    store.set("transitions.activation", activation)
    _deliver()
    return dimming


def test_every_close_time_stage_lands_behind_the_closed_gates_and_the_held_paused(frig, restored_theme, monkeypatch):
    """At the product's hold and length (the rig zeroes them): the reveal starts with the presence stage, and the
    stages after it run in the same call, inside its hold."""
    m = frig
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    before = _dimming(m)
    wanted = _held_for_the_close(m)
    session = m.rig.engine._settings_session
    assert session.live_applies == 0 and _dimming(m) == before            # held: nothing reached the displays yet
    seen = _record_stages(m, monkeypatch)
    _close(m.rig)
    assert m.rig.stops == []
    assert [stage for stage, *_ in seen] == list(_STAGES)               # every stage ran, in the apply's order
    for stage, lanes, visualizer, paused, _dim in seen:
        assert lanes == {0.0} and visualizer == {0.0} and paused == {1.0}, stage
    dims = [dim for *_, dim in seen]
    hud = _STAGES.index("apply_live_hud_presentation")
    assert all(dim == before for dim in dims[:hud]) and dims[hud] == {wanted / 100}     # one step, behind PAUSED
    assert m.manager.renewal_fades._reveal is not None
    _finish_the_reveal(m, hold, length)
    assert _gates(m) == {1.0} and _visualizer_gates(m) == {1.0} and _paused(m) == {0.0}
    assert _dimming(m) == {wanted / 100}


def test_negative_control_a_stage_run_after_the_reveal_is_seen_with_the_lanes_open(frig, restored_theme, monkeypatch):
    """The recorder sees a stage that lands outside the fade: the HUD stage deferred until the exit's reveal is done."""
    m = frig
    _startup_revealed(m)
    _held_for_the_close(m)
    seen = _record_stages(m, monkeypatch)
    deferred: list = []
    real = m.manager.apply_live_hud_presentation
    monkeypatch.setattr(m.manager, "apply_live_hud_presentation", lambda *a, **k: deferred.append((a, k)))
    _close(m.rig)
    assert m.rig.stops == [] and deferred and m.manager.renewal_fades._reveal is None
    real(*deferred[0][0], **deferred[0][1])
    stage, lanes, _visualizer, paused, _dim = seen[-1]
    assert stage == "apply_live_hud_presentation" and lanes == {1.0} and paused == {0.0}


# --- the Expanded overlays: the renewed owner already has them -----------------------------------------------------------

def _style_unlike(store) -> str:
    from core.settings.fullscreen_overlays import DISPLAY_STYLE_HIDE_BORDERS, DISPLAY_STYLE_BORDERS_TO_EDGE, resolve_display_style

    current = resolve_display_style(store.get("widgets.spotify_visualizer.fullscreen_overlays"))
    return DISPLAY_STYLE_HIDE_BORDERS if current != DISPLAY_STYLE_HIDE_BORDERS else DISPLAY_STYLE_BORDERS_TO_EDGE


def _restyle_session(m):
    store = m.rig.manager
    style = _style_unlike(store)
    overlays = dict(store.get("widgets.spotify_visualizer.fullscreen_overlays") or {})
    overlays["display_style"] = style
    m.rig.open()
    m.rig.drain()
    store.set("widgets.spotify_visualizer.fullscreen_overlays", overlays)
    _deliver()
    return style


def _record_close_restyles(m, monkeypatch, *, admission_publishes=True):
    """Each display style refresh made by the close's Expanded overlays stage: (changed, Visualizer gates). The stage's
    publish is the one asked for outside the renewed Visualizer's admission, whose own can be left out."""
    manager, overlays = m.manager, m.manager.expanded_overlays
    admitting, in_stage, restyles = [], [], []
    refresh, publish = overlays.apply_display_style, overlays.publish

    def recording_refresh():
        changed = refresh()
        if in_stage:
            restyles.append((changed, _visualizer_gates(m)))
        return changed

    def recording_publish():
        if admitting:
            if admission_publishes:
                publish()
            return
        in_stage.append(1)
        publish()
        in_stage.clear()

    for name in ("renew_live_presentation", "finish_live_presence"):
        def admission(*args, _real=getattr(manager, name)):
            admitting.append(1)
            try:
                return _real(*args)
            finally:
                admitting.pop()

        monkeypatch.setattr(manager, name, admission)
    monkeypatch.setattr(overlays, "apply_display_style", recording_refresh)
    monkeypatch.setattr(overlays, "publish", recording_publish)
    return restyles


def test_the_renewed_owner_has_the_new_display_style_before_the_close_republishes_it(real_owner_rig, monkeypatch):
    m = real_owner_rig
    m.monkeypatch = monkeypatch
    _visit(m)                                   # the store names the Visualizer (the rig's setup): the renewal admits it
    assert m.rig.stops == [] and _running(m) is not None
    _startup_revealed(m)
    hold, length = _held_reveal(m)
    restyles = _record_close_restyles(m, monkeypatch)
    style = _restyle_session(m)
    _close(m.rig)
    assert m.rig.stops == []
    owner = _running(m)
    assert owner is not None and owner._expanded_display_style == style
    assert m.manager._expanded_display_coordinator is not None           # a takeover can draw them: the publish ran
    assert restyles == [(False, {0.0})]                                  # nothing to retarget, behind the closed gate
    _finish_the_reveal(m, hold, length)
    assert _visualizer_gates(m) == {1.0} and _paused(m) == {0.0}


def test_negative_control_without_the_admissions_publish_the_close_retargets_the_renewed_owner(real_owner_rig,
                                                                                                monkeypatch):
    m = real_owner_rig
    m.monkeypatch = monkeypatch
    _visit(m)
    _startup_revealed(m)
    _held_reveal(m)
    restyles = _record_close_restyles(m, monkeypatch, admission_publishes=False)
    _restyle_session(m)
    _close(m.rig)
    assert m.rig.stops == [] and restyles == [(True, {0.0})]
