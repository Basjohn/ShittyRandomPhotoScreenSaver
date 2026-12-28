"""L7-a: the Visualizer's mode activation and the takeover's stored request no longer take the full rebuild at the exit.

Both are read by the Visualizer's admission (``VISUALIZER_ADMISSION_READ``), which the close's renewal runs again:

* ``mode_activation``: ``VisualizerHostBinding.construct`` resolves a disabled stored mode to its substitute from it and
  hands the owner its settings model, whose activation the double-click cycle and the context menu's mode rows read;
  mode requests and the takeover's capability read it from the store.
* ``expanded_display_requested``: the takeover's readiness edge (``ExpandedView.visualizer_ready``, the coordinator's
  ``generation_ready``) reads it from the store after the renewal admits the new owner.

The real display manager (two offscreen displays, never shown) through the real session over a real store, with L3-b's
stand-in owner (the real ``construct`` and ``retire``). Expectations come from a fresh start's route over the same store
(``construct`` itself, the cycle and capability rules), never pinned. Controls: without the entries the close rebuilds;
a renewal that read the session-start values ends elsewhere.
"""
from __future__ import annotations

import pytest

from engine import settings_live_apply as live
from tests._display_manager_doubles import displays_stay_behind
from tests.test_settings_exit_renewal import REBUILD, _visit
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_visualizer_presence_l3b import (  # noqa: F401  (fixture)
    _admit_at_start,
    _assert_the_store_runs,
    _running,
    vrig,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_SECTION = "widgets.spotify_visualizer"
_ACTIVATION = f"{_SECTION}.mode_activation"
_REQUESTED = f"{_SECTION}.expanded_display_requested"


def _records_the_model(m):
    """The stand-in's configure records the activation's inputs as the real owner's does (``record_activation_inputs``),
    so the cycle and the menu read the model ``construct`` built."""
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from widgets.spotify_visualizer.logical_edges import record_activation_inputs

    owner_class = owner_module.QuickDisplayVisualizerOwner           # vrig's stand-in
    real = owner_class.configure

    def configure(self, **kwargs):
        real(self, **kwargs)
        record_activation_inputs(self.controller, **kwargs["activation"])

    m.monkeypatch.setattr(owner_class, "configure", configure)


def _enabled(store) -> tuple[str, ...]:
    from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes

    return resolve_admissible_enabled_modes(store.get(_ACTIVATION))


def _two_modes_off(store) -> tuple[str, str, dict, dict]:
    """The running mode to disable, and the mode a stale cycle would take next from its substitute (the substitute is
    the next enabled mode after the disabled one, so a stale cycle can only be caught on the mode after it).
    ``(running, stale next, the start activation, the activation without both)``."""
    from core.settings.visualizer_mode_registry import normalize_visualizer_mode_activation, resolve_effective_mode
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id

    start = normalize_visualizer_mode_activation(store.get(_ACTIVATION))
    enabled = _enabled(store)
    assert len(enabled) >= 4, enabled
    running = enabled[0]
    substitute, substituted = resolve_effective_mode(running, {**start, running: False})
    stale_next = next_visualizer_mode_id(substitute, start)
    without = {**start, running: False, stale_next: False}
    assert substituted and stale_next not in (running, substitute)
    assert resolve_effective_mode(running, without) == (substitute, True)
    return running, stale_next, start, without


def _cycle_target(m) -> list[str]:
    targets: list[str] = []
    m.monkeypatch.setattr(m.manager.visualizer_change, "request_mode",
                          lambda target, **_kwargs: targets.append(str(target)) or True)
    m.manager.visualizer_change.cycle_mode()
    return targets


def _menu_modes(m) -> list[tuple[str, ...]]:
    """The mode ids each context menu rebuild offers."""
    from engine.context_menus import rows as menu_rows

    rows: list[tuple[str, ...]] = []
    real = menu_rows.build_quick_context_menu_entries

    def recording(**kwargs):
        rows.append(tuple(mode_id for mode_id, _name in kwargs["visualizer_modes"]))
        return real(**kwargs)

    m.monkeypatch.setattr(menu_rows, "build_quick_context_menu_entries", recording)
    return rows


# --- classification ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("leaf", ["mode_activation", "expanded_display_requested", "when_nothing_plays"])
def test_the_leaves_are_read_by_the_visualizers_admission_and_held_for_the_close(leaf):
    assert live._group_of_leaf(_SECTION, leaf) == live.VISUALIZER_ADMISSION_READ
    assert live.VISUALIZER_ADMISSION_READ in live.HELD_FOR_CLOSE_GROUPS
    assert live.VISUALIZER_ADMISSION_READ in live.RENEWED_GROUPS


# --- the mode activation -------------------------------------------------------------------------------------------------

def _disable_the_running_mode(m):
    """The running mode and the one a stale cycle would take next, disabled in one session (left open)."""
    _records_the_model(m)
    store = m.rig.manager
    running, stale_next, start, without = _two_modes_off(store)
    store.set(f"{_SECTION}.mode", running)
    assert _admit_at_start(m).controller.mode_id == running
    m.rig.open()
    store.set(_ACTIVATION, without)
    _deliver()
    session = m.rig.engine._settings_session
    assert session.live_blocked is None and not session.live_disabled       # held for the close, not refused
    return running, stale_next, start


def test_disabling_the_running_mode_renews_the_owner_a_fresh_start_admits(vrig):
    m = vrig
    running, stale_next, _start = _disable_the_running_mode(m)
    rows = _menu_modes(m)
    _close(m.rig)
    _assert_the_store_runs(m)                    # the generation kept; the owner is what construct builds now
    owner = _running(m)
    assert owner.controller.mode_id != running
    enabled = _enabled(m.rig.manager)
    assert running not in enabled and stale_next not in enabled
    assert rows and set(rows[-len(m.manager.displays):]) == {enabled}


def test_the_renewed_owners_cycle_skips_the_modes_the_session_disabled(vrig):
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id

    m = vrig
    _running_mode, stale_next, _start = _disable_the_running_mode(m)
    _close(m.rig)
    owner = _running(m)
    expected = next_visualizer_mode_id(owner.controller.mode_id, m.rig.manager.get(_ACTIVATION))
    assert _cycle_target(m) == [expected] and expected != stale_next


def test_negative_control_an_owner_holding_the_session_start_activation_cycles_onto_a_disabled_mode(vrig):
    import copy
    from dataclasses import replace

    m = vrig
    _running_mode, stale_next, start = _disable_the_running_mode(m)
    _close(m.rig)
    controller = _running(m).controller
    held = copy.copy(controller.settings_model)          # the owner's model, its shared slice at the session start
    held.shared = replace(held.shared, mode_activation=start)
    controller.settings_model = held
    assert _cycle_target(m) == [stale_next]


def test_negative_control_an_owner_admitted_from_the_session_start_snapshot_runs_the_disabled_mode(vrig):
    m = vrig
    running, _stale_next, _start = _disable_the_running_mode(m)
    displays_stay_behind(m.manager, m.monkeypatch)
    _close(m.rig)
    assert _running(m).controller.mode_id == running
    with pytest.raises(AssertionError):
        _assert_the_store_runs(m)


# --- the takeover's stored request ---------------------------------------------------------------------------------------

def _takeover_ready(m):
    """The owner edges the takeover drives (the stand-in expands at once); the manager's readers stay the real ones, so
    the request and the capability are read from the store. Runs a capable mode."""
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    def set_expanded_display(self, expanded, *, animate=False, on_complete=None, **_k):
        self.expanded_display = bool(expanded)
        if on_complete is not None:
            on_complete()
        return True

    patch = m.monkeypatch
    owner_class = owner_module.QuickDisplayVisualizerOwner           # vrig's stand-in
    patch.setattr(owner_class, "full_display", property(lambda self: self), raising=False)
    patch.setattr(owner_class, "fade_half_s", 0.25, raising=False)
    patch.setattr(owner_class, "expanded_display", False, raising=False)
    patch.setattr(owner_class, "fading", False, raising=False)
    patch.setattr(owner_class, "set_expanded_display", set_expanded_display, raising=False)
    patch.setattr(type(m.manager.expanded_overlays), "publish", lambda self: None)
    patch.setattr(type(m.manager.expanded_view), "_show_glyph", lambda *a: None)
    store = m.rig.manager
    store.set(f"{_SECTION}.mode", next(mode for mode in _enabled(store)
                                       if get_visualizer_mode_descriptor(mode).supports_expanded_display))


def _expanded(m) -> bool:
    coordinator = m.manager._expanded_display_coordinator
    return coordinator is not None and coordinator.covered_unit is m.manager.visualizer_admission.display is not None


def _assert_the_takeover_is_a_fresh_starts(m):
    """A fresh start's readiness over this store: expanded exactly when the stored request holds and the running mode is
    capable under the stored activation; the store keeps the request the session wrote."""
    from core.settings.models import normalize_expanded_display_requested
    from core.settings.visualizer_mode_registry import resolve_expanded_display_capable

    store = m.rig.manager
    owner = _running(m)
    requested = normalize_expanded_display_requested(store.get(_REQUESTED))
    capable = resolve_expanded_display_capable(owner.controller.mode_id, store.get(_ACTIVATION))
    assert m.rig.stops == [] and capable
    state = m.manager._expanded_display_coordinator.state
    assert (state.requested, state.mode_capable) == (requested, capable)
    assert _expanded(m) is requested


@pytest.mark.parametrize("start", [False, True])
def test_the_stored_request_changed_in_a_session_is_what_the_renewed_takeover_runs(vrig, start):
    m = vrig
    _takeover_ready(m)
    m.rig.manager.set(_REQUESTED, start)
    _admit_at_start(m)
    assert _expanded(m) is start
    _visit(m, _REQUESTED, not start)
    _assert_the_takeover_is_a_fresh_starts(m)
    assert m.rig.manager.get(_REQUESTED) is (not start)


@pytest.mark.parametrize("start", [False, True])
def test_negative_control_a_renewal_reading_the_session_start_request_ends_elsewhere(vrig, start):
    m = vrig
    _takeover_ready(m)
    m.rig.manager.set(_REQUESTED, start)
    _admit_at_start(m)
    m.monkeypatch.setattr(type(m.manager.expanded_view), "is_wanted", lambda self: start)
    _visit(m, _REQUESTED, not start)
    with pytest.raises(AssertionError):
        _assert_the_takeover_is_a_fresh_starts(m)


# --- controls: without the entries the close rebuilds ----------------------------------------------------------------------

@pytest.mark.parametrize("leaf", ["mode_activation", "expanded_display_requested"])
def test_negative_control_without_the_entry_the_leaf_rebuilds(vrig, leaf):
    m = vrig
    _takeover_ready(m)
    _admit_at_start(m)
    store = m.rig.manager
    value = (_two_modes_off(store)[3] if leaf == "mode_activation"
             else not store.get_bool(_REQUESTED))
    m.monkeypatch.delitem(live.APPEARANCE_TABLE[_SECTION], leaf)
    _visit(m, f"{_SECTION}.{leaf}", value)
    assert m.rig.stops == REBUILD
