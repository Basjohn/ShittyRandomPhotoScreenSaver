"""Two keys the operator's run of 6 Dec saw refused at the close, each a full rebuild
(``.artifacts/evidence/settings/operator_run_20261206_055152/``): ``widgets.system_audio_osd.inactivity_ms`` (05:52:54)
and ``transitions.activation`` (05:54:25). Each is admitted exactly (no other leaf of its section), traced to its readers:

* the OSD's hide timeout is read only by its instance's model, from the store at admission
  (``SystemAudioOSDConfig.from_widgets_mapping``), at each reveal; the exit's renewal re-admits the instance, so the close
  carries it (``RENEWED_FAMILY_READ``) and the per-edit drain holds it;
* transition activation is read from the store by every rotation (``_transition_rotation_pool``; a Random pick reserved
  for the warm-up is taken only while still in the pool) and every request (``resolve_quick_transition_spec``, failing
  closed on a deactivated pick); the context menu's transition rows are its one presentation (``TRANSITION_MENU``).

The real display manager (two offscreen displays, never shown) through the real session over a real store.
"""
from __future__ import annotations

import pytest

from engine import settings_live_apply as live
from tests.test_settings_exit_renewal import REBUILD, _visit
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_OSD = "system_audio_osd"
_TIMEOUT = f"widgets.{_OSD}.inactivity_ms"


# --- the OSD's hide timeout: carried by the renewal ------------------------------------------------------------------------

def _osd_on(m):
    """Setup before the session under test: the OSD instance bound on every display from the store."""
    store = m.rig.manager
    store.set(f"widgets.family_activation.{_OSD}", True)
    store.set(f"widgets.{_OSD}.enabled", True)
    store.set(f"widgets.{_OSD}.monitor", "ALL")
    _visit(m)
    assert m.rig.stops == [] and all(model is not None for model in _osd_models(m))


def _osd_models(m):
    models = []
    for unit in m.manager.displays:
        presentation = unit.presenter.presentation_for_widget_id(_OSD)
        models.append(None if presentation is None else presentation.model)
    return models


def _timeout_unlike(current: int) -> int:
    return 4200 if int(current) != 4200 else 2600


def test_the_osd_timeout_is_held_while_open_and_carried_by_the_renewal_past_a_pending_deadline(frig):
    m = frig
    _osd_on(m)
    old = _osd_models(m)
    before = old[0].config.inactivity_ms
    wanted = _timeout_unlike(before)
    # A volume burst just revealed the OSD: its hide deadline is pending when Settings opens and closes.
    pending = old[0]
    pending._set_revealed(True)
    pending._deadline.start(before)
    m.rig.open()
    m.rig.manager.set(_TIMEOUT, wanted)
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_disabled     # classified: held, not refused
    assert all(model.config.inactivity_ms == before for model in old)       # held for the close
    _close(m.rig)
    assert m.rig.stops == []
    new = _osd_models(m)
    assert all(model is not None and model not in old for model in new)
    assert all(model.config.inactivity_ms == wanted and not model.revealed for model in new)    # a fresh start's
    assert all(model._retired for model in old) and not pending._deadline.isActive()           # nothing left running


def test_negative_control_without_the_entry_the_osd_timeout_rebuilds(frig, monkeypatch):
    m = frig
    _osd_on(m)
    monkeypatch.delitem(live.APPEARANCE_TABLE[f"widgets.{_OSD}"], "inactivity_ms")
    m.rig.open()
    m.rig.manager.set(_TIMEOUT, _timeout_unlike(_osd_models(m)[0].config.inactivity_ms))
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD


@pytest.mark.parametrize("leaf, start, current", [("synth_unknown_leaf", 6.0, 9.0), ("synth_other_leaf", "a", "b")])
def test_an_unknown_osd_leaf_beside_the_timeout_still_rebuilds(leaf, start, current):
    """Every OSD leaf is now read at admission (L7-a, ``tests/test_settings_live_family_leaves_l7a.py``); an unknown
    one beside the timeout still refuses the whole section."""
    plan, why = live.classify_changes({f"widgets.{_OSD}": ({"inactivity_ms": 1800, leaf: start},
                                                           {"inactivity_ms": 3000, leaf: current})})
    assert plan is None and why == f"widgets.{_OSD}.{leaf}: not an appearance leaf the table names"


# --- transition activation: read live, presented by the menu --------------------------------------------------------------

def _pooled_transition(store) -> str:
    """An activated Random-pool member this backend runs, not the recovery transition (never the last one)."""
    from core.settings.capability_activation import DEFAULT_RECOVERY_TRANSITION, get_effective_random_pool
    from rendering.transition_registry import is_transition_available_for_hw

    hw = store.get_bool("display.hw_accel")
    pool = [name for name in get_effective_random_pool(store.get("transitions"))
            if name != DEFAULT_RECOVERY_TRANSITION and is_transition_available_for_hw(name, hw)]
    assert len(pool) >= 2
    return pool[0]


def _record_menu_rows(m, monkeypatch) -> list:
    from engine import display_manager as dm

    rows: list = []
    real = dm.build_quick_context_menu_entries

    def recording(**kwargs):
        rows.append(tuple(kwargs["transition_names"]))
        return real(**kwargs)

    monkeypatch.setattr(dm, "build_quick_context_menu_entries", recording)
    return rows


def _deactivate(m, name):
    store = m.rig.manager
    activation = dict(store.get("transitions.activation"))
    activation[name] = False
    store.set("transitions.activation", activation)
    _deliver()


def test_a_deactivated_transition_leaves_the_menu_live_and_the_close_keeps_the_generation(frig, monkeypatch):
    m = frig
    store = m.rig.manager
    name = _pooled_transition(store)
    rows = _record_menu_rows(m, monkeypatch)
    m.rig.open()
    _deactivate(m, name)
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_disabled
    assert rows and all(name not in shown for shown in rows[-len(m.manager.displays):])    # applied per edit
    _close(m.rig)
    assert m.rig.stops == []
    assert all(name not in shown for shown in rows[-len(m.manager.displays):])


def test_negative_control_without_the_menu_apply_the_open_sessions_menu_still_offers_it(frig, monkeypatch):
    from engine.display_manager import DisplayManager

    m = frig
    name = _pooled_transition(m.rig.manager)
    rows = _record_menu_rows(m, monkeypatch)
    monkeypatch.setattr(DisplayManager, "apply_live_context_menus", lambda self: None)
    m.manager._refresh_all_quick_context_menus()
    m.rig.open()
    _deactivate(m, name)
    assert name in rows[-1]


def test_negative_control_without_the_entry_transition_activation_rebuilds(frig, monkeypatch):
    m = frig
    name = _pooled_transition(m.rig.manager)
    monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, "transitions.activation")
    m.rig.open()
    _deactivate(m, name)
    _close(m.rig)
    assert m.rig.stops == REBUILD


def test_a_pick_reserved_before_the_session_is_never_run_after_its_deactivation(frig):
    """The warm-up reserves the next Random pick while the displays are idle; the session deactivates it: the next
    rotation reads the store and takes another, and a request still naming it fails closed."""
    from engine.screensaver_engine import RandomTransitionHistory, _transition_rotation_pool
    from rendering.quick.transitions.request_resolution import (
        RandomTransitionSelection,
        resolve_quick_transition_spec,
    )

    m = frig
    store = m.rig.manager
    name = _pooled_transition(store)
    history = RandomTransitionHistory()
    history.upcoming = RandomTransitionSelection(transition_name=name, direction=None)
    _fixed, available = _transition_rotation_pool(store)
    assert name in available                                       # control: before, it was the reserved pick
    m.rig.open()
    _deactivate(m, name)
    _close(m.rig)
    assert m.rig.stops == []
    _fixed, available = _transition_rotation_pool(store)
    assert name not in available and history.take(available).transition_name != name
    stale = RandomTransitionSelection(transition_name=name, direction=None)
    assert resolve_quick_transition_spec(store, random_selection=stale) is None


def test_a_held_timeout_beside_a_live_chrome_edit_is_still_carried_by_the_renewal(frig):
    """A chrome edit applied while the dialog is open projects every family from the store's snapshot: the held timeout
    must not reach the OSD's live apply (its guard refuses any field but the card style), or the close would rebuild."""
    m = frig
    _osd_on(m)
    old = _osd_models(m)
    wanted = _timeout_unlike(old[0].config.inactivity_ms)
    m.rig.open()
    m.rig.manager.set(_TIMEOUT, wanted)
    _deliver()
    m.rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    _deliver()
    session = m.rig.engine._settings_session
    assert not session.live_failed and not session.live_disabled, session.live_failed
    _close(m.rig)
    assert m.rig.stops == []
    assert all(model.config.inactivity_ms == wanted for model in _osd_models(m))


def test_negative_control_without_the_hold_the_chrome_edit_fails_the_session_into_a_rebuild(frig, monkeypatch):
    m = frig
    _osd_on(m)
    monkeypatch.setattr(live, "RENEWED_FAMILY_READ", "synth: not the classifier's group")   # the drain's check only
    m.rig.open()
    m.rig.manager.set(_TIMEOUT, _timeout_unlike(_osd_models(m)[0].config.inactivity_ms))
    _deliver()
    m.rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    _deliver()
    assert "inactivity_ms" in m.rig.engine._settings_session.live_failed
    _close(m.rig)
    assert m.rig.stops == REBUILD


def test_an_edit_that_restyles_no_family_still_applies_beside_the_held_timeout(frig):
    m = frig
    _osd_on(m)
    m.rig.open()
    m.rig.manager.set(_TIMEOUT, _timeout_unlike(_osd_models(m)[0].config.inactivity_ms))
    _deliver()
    store = m.rig.manager
    store.set("accessibility.dimming.opacity", 35 if int(store.get("accessibility.dimming.opacity") or 0) != 35 else 55)
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_applies == 1 and not session.live_failed and session.live_blocked is None
    _close(m.rig)
    assert m.rig.stops == []
