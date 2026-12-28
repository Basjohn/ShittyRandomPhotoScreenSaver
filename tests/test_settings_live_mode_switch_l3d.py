"""L3-d: a Settings session that changes the Visualizer mode (and/or that mode's values) closes WITHOUT a rebuild.

The real display manager (two offscreen displays, never shown) driven through the real session over a real store.

Two owners. The REAL owner class (``QuickDisplayVisualizerOwner`` built as the owner tests build it: its own request,
deadline, preflight, recover and engine-worker abandon code, with only the rendering edges stubbed) for every path the
owner decides (findings A, B, C and the backend gate). A stand-in that keeps the owner's contract where the real owner
needs a live render (the commit and its completion): ``request_mode_change`` admits only another mode, only when idle
and not failed; the commit sets the controller's mode and model, then calls ``on_complete``; a raising completion is
the owner's ``_signal_transition_failure("completion_failed")`` through the real failure wiring (finding E).

The ruling every end state is held to: a Settings close that keeps the generation ends with the store's Visualizer
(or in the labelled rebuild, a fresh start from the store), never with the old mode running under a store that names
another. Operator, 6 Dec: every kept close is the gentle partial rebuild, so a close no longer requests a mode switch or
a same-mode activation of the running owner: it retires the owner and admits a fresh one from the store (``rrig``, the
construct route's stand-in, proves that against ``VisualizerHostBinding.construct`` itself). The real-owner class
(``mrig``) stays for the menu's own requests and the kept-close check. Expectations are derived from the store and from
the fresh-start route, never pinned.
"""
from __future__ import annotations

import gc
import logging
import weakref
from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

REBUILD = [{"exit_app": False, "reason": "settings"}]
_SECTION = "widgets.spotify_visualizer"
_MODE = f"{_SECTION}.mode"


def _failure_wiring(manager):
    """The owner's ``transition_failure_callback`` exactly as a fresh start wires it (the host binding's service)."""
    from engine.display_manager import _visualizer_host_binding

    return _visualizer_host_binding(manager)._services.transition_failure


class _Owner:
    """The owner's request and completion contract, recorded (see the module docstring)."""

    def __init__(self, mode: str, failure_callback):
        self.is_retired = False
        self.is_started = True
        self.controller = SimpleNamespace(mode_id=mode, settings_model=None, presentation_state=SimpleNamespace())
        self.events: list = []
        self.admitted: list = []
        self.pending = None
        self.busy = False
        self.failed = False
        self.failure_callback = failure_callback

    def set_park_reason(self, reason, active):
        self.events.append(("park", bool(active)))
        return True

    def _admit(self, kind, target, kwargs):
        self.events.append((kind, target))
        valid = target != self.controller.mode_id if kind == "mode" else target == self.controller.mode_id
        if self.busy or self.failed or not valid or self.pending is not None:
            return False
        self.pending = (target, kwargs)
        self.admitted.append((kind, target, kwargs))
        return True

    def request_mode_change(self, target, **kwargs):
        return self._admit("mode", target, kwargs)

    def request_preset_change(self, target, **kwargs):
        return self._admit("preset", target, kwargs)

    def commit(self):
        """The fading-in completion: a raising ``on_complete`` is ``_signal_transition_failure("completion_failed")``."""
        target, kwargs = self.pending
        self.pending = None
        self.controller.mode_id = target
        self.controller.settings_model = kwargs["settings_model"]
        try:
            kwargs["on_complete"](target)
        except Exception:
            self.failed = True
            self.failure_callback("completion_failed")

    @property
    def parked(self):
        parks = [state for kind, state in self.events if kind == "park"]
        return bool(parks) and parks[-1]


def _real_owner(manager, mode: str):
    """The real owner class with the state its request, deadline, preflight, recover and worker-abandon paths read
    (the owner tests' construction); only the rendering edges (route, present, park body, runtime start) are stubbed."""
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    owner = QuickDisplayVisualizerOwner.__new__(QuickDisplayVisualizerOwner)
    owner._host = SimpleNamespace(runtime_generation=f"l3d-{id(owner)}")
    owner._retired = False
    owner._started = True
    owner._controller = SimpleNamespace(mode_id=mode, display_motion_span_px=0.0,
                                        set_display_motion_span_px=lambda _value: None)
    owner._mode_transition_phase = "idle"
    owner._mode_transition_started_at = 0.0
    owner._mode_transition_fade = 1.0
    owner._pending_mode_activation = None
    owner._transition_request_serial = 0
    owner._transition_recovery_issued = False
    owner._transition_clock = lambda: 1.0
    owner._transition_failure_callback = _failure_wiring(manager)
    owner._edit_layout_profile_activator = None
    owner._worker = None
    owner._worker_commit = None
    owner._render_identity = None
    owner._arm_transition_deadline = lambda: None        # fired by hand: ``_on_transition_deadline`` is the real one
    owner._apply_park = lambda _on: True
    owner._reapply_route = lambda **_kwargs: None
    owner._request_retained_present = lambda: None
    owner._start_logical_runtime = lambda: None
    return owner


def _modes(settings, *, other_profile: bool = False):
    """(running, target): the stored mode and another enabled mode available here (in another layout profile when
    ``other_profile``), or skip."""
    from core.settings.visualizer_mode_registry import (
        get_visualizer_layout_profile,
        is_mode_active,
        is_mode_available_on_backend,
        resolve_effective_enabled_modes,
    )

    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS

    running = str(settings.get(_MODE))
    activation = settings.get(f"{_SECTION}.mode_activation")
    enabled = resolve_effective_enabled_modes(activation)
    # In another profile: any mode may be the target; one the profile leaves disabled is enabled first (a setup
    # write before any session opens).
    for mode in (VISUALIZER_MODE_IDS if other_profile else enabled):
        if mode == running or not is_mode_active(mode) or not is_mode_available_on_backend(mode):
            continue
        if other_profile and get_visualizer_layout_profile(mode) == get_visualizer_layout_profile(running):
            continue
        if mode not in enabled:
            settings.set(f"{_SECTION}.mode_activation", {**dict(activation or {}), mode: True})
        return running, mode
    pytest.skip("no second enabled mode (in another layout profile)" if other_profile else "no second enabled mode")


def _mode_edits(settings, mode: str) -> dict:
    """``{leaf: value}``: a Settings edit of ``mode``'s own values that changes its resolved model: the mode's Custom
    selection (as a slider move makes it; the index is the catalogue's own) and one moved numeric per-mode leaf."""
    from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
    from core.settings.visualizer_presets import get_custom_preset_index, get_preset_key

    section = dict(settings.get(_SECTION))
    custom = {get_preset_key(mode): get_custom_preset_index(mode)}
    before = settings.resolve_visualizer_mode_activation(mode)[1].kwargs()
    for leaf in sorted(section):
        value = section[leaf]
        if (not live.visualizer_leaf_belongs_to_mode(leaf, mode) or leaf.startswith("preset_")
                or isinstance(value, bool) or not isinstance(value, (int, float))):
            continue
        for moved in (value * 0.5 if value else 0.5, value + 1, value - 1):
            moved = type(value)(moved)
            if moved == value:
                continue
            edits = {**custom, leaf: moved}
            if resolve_visualizer_mode_activation({**section, **edits}, mode)[1].kwargs() != before:
                return edits
    pytest.skip(f"no numeric leaf of {mode} moves its model")


def _write(settings, edits: dict, mode: str) -> None:
    """The writes a Custom edit makes: the section leaves, and the mode's Custom cache beside them (the Visualizers
    tab's ``visualizer_custom_presets.<mode>``)."""
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

    for leaf, value in edits.items():
        settings.set(f"{_SECTION}.{leaf}", value)
    cache = settings.get(VISUALIZER_CUSTOM_STORAGE_KEY)
    cache = dict(cache) if isinstance(cache, dict) else {}
    cache[mode] = {**dict(cache.get(mode) or {}), **edits}
    settings.set(VISUALIZER_CUSTOM_STORAGE_KEY, cache)


class _ConstructProbe(Exception):
    pass


def _fresh_start(manager, monkeypatch) -> dict:
    """What a fresh start configures its owner with: ``VisualizerHostBinding.construct`` itself, over a widgets
    snapshot read from the store as a new generation reads it (``get_widgets_map``), stopped at the owner's configure.
    ``{"init": the owner's constructor kwargs, **configure's kwargs}``."""
    from engine.display_manager import _visualizer_host_binding
    from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module

    seen: dict = {}

    class _Recorder:
        is_retired = False

        def __init__(self, _runtime, **kwargs):
            seen["init"] = kwargs

        def configure(self, **kwargs):
            seen.update(kwargs)
            raise _ConstructProbe

        def retire(self):
            self.is_retired = True

    admitted, snapshot = manager._quick_visualizer_owner, manager._widgets_config_snapshot
    with monkeypatch.context() as patch:
        patch.setattr(owner_module, "QuickDisplayVisualizerOwner", _Recorder)
        manager._quick_visualizer_owner = None
        manager._widgets_config_snapshot = manager.settings_manager.get_widgets_map()
        try:
            with pytest.raises(_ConstructProbe):
                _visualizer_host_binding(manager).construct(manager.displays[0])
        finally:
            manager._quick_visualizer_owner, manager._widgets_config_snapshot = admitted, snapshot
    return seen


def _assert_runs_a_fresh_start(m, kwargs, target):
    """The switch's activation inputs equal the fresh start's configure inputs, presentation kwargs included."""
    fresh = _fresh_start(m.manager, m.monkeypatch)
    assert fresh["init"]["initial_mode"] == target
    assert kwargs["logical_kwargs"] == fresh["logical_kwargs"]
    assert kwargs["presentation_kwargs"] == fresh["presentation_kwargs"]
    assert kwargs["settings_model"].kwargs() == fresh["activation"]["settings_model"].kwargs()
    assert kwargs["technical_cache"] == fresh["activation"]["technical_cache"]


@pytest.fixture
def mrig(real_rig, monkeypatch):  # noqa: F811
    rig, manager = real_rig
    rig.manager.set(f"{_SECTION}.enabled", True)          # a fresh start builds a Visualizer from this store
    running, target = _modes(rig.manager)
    owner = _Owner(running, _failure_wiring(manager))
    manager._quick_visualizer_owner = owner
    manager._quick_visualizer_unit = manager.displays[0]
    # The completion's projections read the real owner's presentation state; recorded here (the L2-b manager tests'
    # way): that the ordinary completion ran them is what this box needs, their bodies are not changed by it.
    completed: list[str] = []
    for part, name in ((manager, "_refresh_all_quick_context_menus"), (manager.visualizer_view, "publish_admission"),
                       (manager.visualizer_edit_frame, "refresh")):
        monkeypatch.setattr(part, name, lambda _n=name: completed.append(_n))
    reloads: list[str] = []
    manager.custom_layout_reload_requested.connect(lambda kind, _generation, _identity: reloads.append(kind))
    try:
        yield SimpleNamespace(rig=rig, manager=manager, owner=owner, running=running, target=target,
                              completed=completed, reloads=reloads, monkeypatch=monkeypatch)
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


@pytest.fixture
def rrig(real_rig, monkeypatch):  # noqa: F811
    """The renewal rig: the real ``VisualizerHostBinding.construct``/``retire`` over the binding tests' stand-in owner (the
    native core is not built here), admitted at start from the stored mode as a fresh start admits it."""
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from tests.test_settings_live_visualizer_presence_l3b import _capable
    from tests.test_visualizer_host_binding import _owner_class

    rig, manager = real_rig
    owners: list = []

    class _Stand(_owner_class(owners)):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.controller.presentation_policy = SimpleNamespace(content_rotation_capable=False)

        def set_edit_orbit_publication_callback(self, _callback):
            return None

        def refresh_stored_layout(self):
            return None

        styles = None

        def set_expanded_display_style(self, style):
            """The display style the manager hands the admitted owner, with the park state it arrived in."""
            if self.styles is None:
                self.styles = []
            self.styles.append((style, self.session_parked))
            return True

        def retire(self):
            if self.is_retired:
                return False
            return super().retire()

    monkeypatch.setattr(owner_module, "QuickDisplayVisualizerOwner", _Stand)
    _capable(rig.manager)
    running, target = _modes(rig.manager)
    manager._widgets_config_snapshot = rig.manager.get_widgets_map()
    assert manager._admit_quick_visualizer(list(manager._live_quick_units())) is True
    reloads: list[str] = []
    manager.custom_layout_reload_requested.connect(lambda kind, _generation, _identity: reloads.append(kind))
    try:
        yield SimpleNamespace(rig=rig, manager=manager, owner=manager._quick_visualizer_owner, running=running,
                              target=target, owners=owners, reloads=reloads, monkeypatch=monkeypatch)
    finally:
        for unit in manager.displays:
            held = unit.visualizer_owner
            if held is not None:
                unit.detach_visualizer_owner(held)
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def _renewed_owner(m):
    new = m.manager._quick_visualizer_owner
    assert new is not None and new is not m.owner and m.owner.is_retired     # the close replaced the owner
    return new


def _assert_the_renewed_owner_runs_a_fresh_start(m, mode):
    """The close ended on a fresh owner from the store: the kept generation, running ``mode``, unparked, configured as
    ``VisualizerHostBinding.construct`` configures a fresh start's (inputs equal, never pinned)."""
    new = _renewed_owner(m)
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager and m.reloads == []
    assert new.is_started and not new.session_parked
    fresh = _fresh_start(m.manager, m.monkeypatch)
    assert new.controller.mode_id == fresh["init"]["initial_mode"] == mode == m.rig.manager.get(_MODE)
    assert new.configured["logical_kwargs"] == fresh["logical_kwargs"]
    assert new.configured["presentation_kwargs"] == fresh["presentation_kwargs"]
    assert new.configured["activation"]["technical_cache"] == fresh["activation"]["technical_cache"]
    assert new.card_shadow_kwargs == fresh["init"]["card_shadow_kwargs"]
    return new


def _use_real_owner(m, *, other_profile: bool = False):
    if other_profile:
        m.running, m.target = _modes(m.rig.manager, other_profile=True)
    m.owner = _real_owner(m.manager, m.running)
    m.manager._quick_visualizer_owner = m.owner
    return m.owner


def _open(m):
    m.rig.open()
    assert m.owner.parked if isinstance(m.owner, _Owner) else m.owner.park_reasons


# --- gate 1: a mode-only session keeps its generation and the close admits a fresh owner running the new mode ----------

def _renewal_close(m, writes):
    """A session whose edits ``writes`` makes; nothing is replaced while it is open."""
    m.rig.open()
    writes()
    _deliver()
    assert m.manager._quick_visualizer_owner is m.owner and not m.owner.is_retired      # nothing switches while open
    _close(m.rig)


def _mode_only_close(m):
    _renewal_close(m, lambda: m.rig.manager.set(_MODE, m.target))


def test_a_mode_only_session_keeps_the_generation_and_admits_a_fresh_owner_running_the_new_mode(rrig):
    m = rrig
    _mode_only_close(m)
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)


def _close_the_real_settings_on_the_targets_page(m, tmp_path):
    """The real Settings dialog over the session's store, closed on the target's own page; the session then ends."""
    from tests.test_settings_bucket_reopen_real_dialog import _close as _retire
    from tests.test_settings_bucket_reopen_real_dialog import _dialog, _page
    from ui.appearance_selection import activate_persisted_appearance
    store = m.rig.manager
    activate_persisted_appearance(store)                     # as the application's start does: the dialog changes no theme
    store.set("sources.folders", [str(tmp_path)])            # before the session: the dialog closes without a question

    def close_on_the_page():
        dialog = _dialog(store)
        _page(dialog, "visualizers")
        dialog.visualizers_tab._mode_pills[m.target].click()
        _deliver()
        assert store.get(_MODE) == m.running and _MODE not in m.rig.engine._settings_session.journal
        _retire(dialog)
    _renewal_close(m, close_on_the_page)


def test_closing_settings_on_another_visualizers_page_takes_the_same_route(rrig, tmp_path):
    """Operator, 24 Dec: Settings chooses a Visualizer by closing on its page. The choice is in the store before the
    session works out its changes, so the close carries it as it carried a pill's click."""
    m = rrig
    _close_the_real_settings_on_the_targets_page(m, tmp_path)
    assert m.rig.manager.get(_MODE) == m.target
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)


def test_negative_control_a_close_that_chooses_nothing_keeps_the_running_mode(rrig, tmp_path, monkeypatch):
    from ui.tabs.visualizers_tab import VisualizersTab
    m = rrig
    monkeypatch.setattr(VisualizersTab, "choose_shown_visualizer", lambda self: False)
    _close_the_real_settings_on_the_targets_page(m, tmp_path)
    assert m.rig.manager.get(_MODE) == m.running == m.manager._quick_visualizer_owner.controller.mode_id
    with pytest.raises(AssertionError):
        _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)


def test_negative_control_mode_only_without_the_table_entry_rebuilds(rrig, monkeypatch):
    m = rrig
    monkeypatch.setitem(live.APPEARANCE_TABLE, _SECTION, {"fullscreen_overlays": live.VISUALIZER_HUD})
    _mode_only_close(m)
    assert m.rig.stops == REBUILD and m.owner.controller.mode_id == m.running


# --- gate 2: the new mode runs with what a fresh start configures (VisualizerHostBinding.construct) ----------------------

def test_negative_control_an_owner_admitted_from_the_session_start_snapshot_differs_from_a_fresh_start(rrig, monkeypatch):
    m = rrig
    monkeypatch.setattr(type(m.manager), "replace_widgets_snapshots", lambda self: None)
    _mode_only_close(m)
    with pytest.raises(AssertionError):
        _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)


# --- gate 3: a mode change and edits of that mode's values land on the same result --------------------------------------

def _mode_and_values_close(m):
    edits = _mode_edits(m.rig.manager, m.target)
    before = m.rig.manager.resolve_visualizer_mode_activation(m.target)[1].kwargs()

    def writes():
        m.rig.manager.set(_MODE, m.target)
        _write(m.rig.manager, edits, m.target)

    _renewal_close(m, writes)
    return before


def test_a_mode_change_with_edits_of_that_mode_runs_the_edited_values(rrig):
    m = rrig
    before = _mode_and_values_close(m)
    assert m.rig.manager.resolve_visualizer_mode_activation(m.target)[1] is not None
    new = _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)
    assert len(m.owners) == 2 and new is m.owners[-1]                 # one fresh owner, no second fade
    assert m.rig.manager.resolve_visualizer_mode_activation(m.target)[1].kwargs() != before


def test_negative_control_an_owner_built_from_the_session_start_misses_the_edits(rrig, monkeypatch):
    m = rrig
    monkeypatch.setattr(type(m.manager), "replace_widgets_snapshots", lambda self: None)
    _mode_and_values_close(m)
    with pytest.raises(AssertionError):
        _assert_the_renewed_owner_runs_a_fresh_start(m, m.target)


# --- gate 4: edits of a mode that is not running change nothing in the running one ------------------------------------

def _other_mode_edit_close(m):
    edits = _mode_edits(m.rig.manager, m.target)        # the target is NOT running in this session
    _renewal_close(m, lambda: _write(m.rig.manager, edits, m.target))


def test_an_edit_of_a_mode_that_is_not_running_leaves_the_running_mode_running(rrig):
    m = rrig
    if any(live.visualizer_leaf_belongs_to_mode(leaf, m.running) for leaf in _mode_edits(m.rig.manager, m.target)):
        pytest.skip("a leaf is shared with the running mode")
    _other_mode_edit_close(m)
    new = _assert_the_renewed_owner_runs_a_fresh_start(m, m.running)     # the renewal reads the store: the same mode
    assert new.controller.mode_id == m.running != m.target


# --- the running mode's own Custom edit, and the stored-equals-running branch ----------------------------------------------

def _running_custom_edit_close(m):
    edits = _mode_edits(m.rig.manager, m.running)
    _renewal_close(m, lambda: _write(m.rig.manager, edits, m.running))   # the section leaves and the Custom cache beside them


def test_a_custom_edit_of_the_running_mode_is_carried_by_a_fresh_owner_with_a_fresh_starts_inputs(rrig):
    m = rrig
    _running_custom_edit_close(m)
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.running)


def test_negative_control_the_custom_cache_unclassified_rebuilds(rrig, monkeypatch):
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY

    m = rrig
    monkeypatch.delitem(live.FLAT_APPEARANCE_KEYS, f"{VISUALIZER_CUSTOM_STORAGE_KEY}.{rrig.running}")
    _running_custom_edit_close(m)
    assert m.rig.stops == REBUILD


def _mirror_moving_edit(settings, mode: str):
    """``(leaf, value)``: an edit of ``mode``'s own Rainbow leaf that moves an active-mode mirror with it (the store
    re-derives the mirrors from the active mode's leaves; a write of a mirror alone does not stick). Found by trying
    each and putting it back before any session opens; skip when none moves one."""
    section = dict(settings.get(_SECTION))
    mirrors = {leaf: section.get(leaf) for leaf in live.ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS}
    for leaf in sorted(section):
        value = section[leaf]
        if (leaf in mirrors or not isinstance(value, bool) or "rainbow" not in leaf
                or not live.visualizer_leaf_belongs_to_mode(leaf, mode)):
            continue
        settings.set(f"{_SECTION}.{leaf}", not value)
        moved = any(settings.get(f"{_SECTION}.{mirror}") != before for mirror, before in mirrors.items())
        settings.set(f"{_SECTION}.{leaf}", value)
        if moved:
            return leaf, not value
    pytest.skip(f"no Rainbow leaf of {mode} moves an active-mode mirror")


def _mirror_close(m):
    leaf, value = _mirror_moving_edit(m.rig.manager, m.running)
    _renewal_close(m, lambda: m.rig.manager.set(f"{_SECTION}.{leaf}", value))


def test_a_running_modes_rainbow_edit_that_moves_the_mirror_is_carried_by_a_fresh_owner(rrig):
    """The mode group is planned (the mirror moved) and the stored mode is the running one: the renewal's fresh owner
    carries the edit, with a fresh start's inputs (no same-mode activation)."""
    m = rrig
    _mirror_close(m)
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.running)


# --- the classification of the preset references and the Rainbow mirrors ------------------------------------------------

def _section_change(settings, **moved):
    start = dict(settings.get(_SECTION))
    return {_SECTION: (start, {**start, **moved})}


def test_a_preset_reference_change_is_a_look_change_the_renewal_carries(real_rig):  # noqa: F811
    """Any mode's moved reference, or references that are not a map, are a look change: the exit's renewal admits the
    owner from the store, so no mode is singled out (L7-b retired the per-mode look leaves the same-mode activation
    read)."""
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY

    rig, _manager = real_rig
    _running, target = _modes(rig.manager)
    references = rig.manager.get(f"{_SECTION}.{PRESET_REFERENCES_KEY}")
    references = dict(references) if isinstance(references, dict) else {}
    moved = {**references, target: {"l3d_moved": not bool(references.get(target))}}
    plan, why = live.classify_changes(_section_change(rig.manager, **{PRESET_REFERENCES_KEY: moved}))
    assert why == "" and plan.groups == {live.VISUALIZER_LOOK} and live.VISUALIZER_LOOK in live.RENEWED_GROUPS
    plan, why = live.classify_changes(_section_change(rig.manager, **{PRESET_REFERENCES_KEY: None}))
    assert why == "" and plan.groups == {live.VISUALIZER_LOOK}


def test_negative_control_without_the_references_entry_a_reference_change_rebuilds(real_rig, monkeypatch):  # noqa: F811
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY

    rig, _manager = real_rig
    _running, target = _modes(rig.manager)
    monkeypatch.delitem(live.APPEARANCE_TABLE[_SECTION], PRESET_REFERENCES_KEY)
    plan, why = live.classify_changes(_section_change(rig.manager, **{PRESET_REFERENCES_KEY: {target: {"l3d_moved": True}}}))
    assert plan is None and PRESET_REFERENCES_KEY in why


def test_the_rainbow_mirrors_classify_as_the_mode_group(real_rig):  # noqa: F811
    rig, _manager = real_rig
    for leaf in live.ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS:
        value = rig.manager.get(f"{_SECTION}.{leaf}")
        moved = (not value) if isinstance(value, bool) or value is None else value + 1
        plan, why = live.classify_changes(_section_change(rig.manager, **{leaf: moved}))
        assert why == "" and plan.groups == {live.VISUALIZER_MODE}
    # control: a section leaf the table does not name still rebuilds
    plan, why = live.classify_changes(_section_change(rig.manager, synth_unnamed_leaf=True))
    assert plan is None and "synth_unnamed_leaf" in why


def test_negative_control_without_the_mirror_entries_a_mirror_change_rebuilds(real_rig, monkeypatch):  # noqa: F811
    rig, _manager = real_rig
    rules = {leaf: group for leaf, group in live.APPEARANCE_TABLE[_SECTION].items()
             if leaf not in live.ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS}
    monkeypatch.setitem(live.APPEARANCE_TABLE, _SECTION, rules)
    leaf = live.ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS[0]
    value = rig.manager.get(f"{_SECTION}.{leaf}")
    moved = (not value) if isinstance(value, bool) or value is None else value + 1
    plan, _why = live.classify_changes(_section_change(rig.manager, **{leaf: moved}))
    assert plan is None


# --- refusals: the labelled rebuild ---------------------------------------------------------------------------------------

def test_a_refused_renewal_is_a_logged_rebuild_from_the_parked_state(rrig, caplog):
    m = rrig
    m.owner.retire = lambda: None                             # the retirement is unconfirmed: the binding keeps ownership
    with caplog.at_level(logging.WARNING):
        _mode_only_close(m)
    assert m.rig.stops == REBUILD
    assert any("presentation renewal" in r.getMessage() and "refused its retirement" in r.getMessage()
               for r in caplog.records)
    assert m.owner.session_parked and m.owner.controller.mode_id == m.running       # parked, as the fallback starts from
    assert m.rig.engine._settings_session is None


# --- a held failed owner is renewed, not rebuilt --------------------------------------------------------------------------

def _held_failed_owner(m):
    """The owner as it stands after an abandoned request (the deadline, the worker, the preflight: all end held failed)."""
    m.owner._mode_transition_phase = "failed"
    return m.owner


def test_a_failed_owner_held_through_a_session_is_renewed_by_its_close(rrig):
    """The close no longer asks the kept owner whether it settles on the stored mode: the renewal replaces any owner,
    held failed included, with one a fresh start admits. No rebuild."""
    m = rrig
    _held_failed_owner(m)
    m.rig.open()
    _close(m.rig)                                             # the session changed nothing
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.running)


def test_failure_request_through_engine_during_settings_is_answered_by_the_close_renewal(rrig, caplog):
    from engine.engine_handlers import on_custom_layout_reload_requested

    m = rrig
    m.manager.custom_layout_reload_requested.connect(
        lambda kind, generation, identity: on_custom_layout_reload_requested(
            m.rig.engine, kind, generation, identity))
    with caplog.at_level(logging.INFO):
        _held_failed_owner(m)
        m.rig.open()
        _failure_wiring(m.manager)("synthetic_deadline")
        assert m.rig.stops == []
        _close(m.rig)
    assert any("reload ignored while Settings owns" in r.getMessage() for r in caplog.records)
    assert m.reloads == ["visualizer_activation_failed"]          # asked for, ignored by the engine, answered by the renewal
    m.reloads.clear()
    _assert_the_renewed_owner_runs_a_fresh_start(m, m.running)    # renewed from the store: no rebuild, no stale owner


# --- B: the Edit-profile preflight refusal (the real owner)---------------------------------------------------------------

def _refused_preflight(owner):
    def refuse(_target):
        raise RuntimeError("synthetic Edit profile projection error")
    owner._edit_layout_profile_activator = refuse
    owner._activate_pending_mode(10.0)


def test_b_a_menu_switch_keeps_its_quiet_restore(mrig):
    """A menu switch writes the store at completion only: its refused preflight leaves the store and the running mode
    equal, with no reconstruction."""
    m = mrig
    owner = _use_real_owner(m, other_profile=True)
    assert m.manager._request_quick_visualizer_mode(m.target)
    _refused_preflight(owner)
    assert m.reloads == [] and owner._mode_transition_phase == "idle"
    assert m.running == m.rig.manager.get(_MODE)              # the store still names the outgoing mode


# --- C: the owner's abandon paths for a menu switch stay quiet -----------------------------------------------------------

class _BrokenContractLink:
    """A session whose frame capacity contract failed (``_fail_closed_on_worker_contract``'s first case)."""

    def __init__(self):
        self.capacity_failure_report = {"actual_bytes": 2, "capacity_bytes": 1}
        self.payload_failure_report = None
        self.mailbox = None
        self.retired = False

    def retire(self):
        self.retired = True


def _contract_failure(owner):
    owner._worker_identity = "l3d-session"
    link = _BrokenContractLink()
    assert owner._fail_closed_on_worker_contract(link) and link.retired
    return link


def test_c_a_menu_switch_on_a_broken_worker_contract_is_held_failed_as_before(mrig):
    m = mrig
    owner = _use_real_owner(m)
    assert m.manager._request_quick_visualizer_mode(m.target)
    pending = owner._pending_mode_activation
    _contract_failure(owner)
    assert m.reloads == [] and owner._mode_transition_phase == "failed"
    assert owner._pending_mode_activation is pending


# --- release: nothing of the session or the renewal outlives the close ---------------------------------------------------

def test_the_session_is_released_on_success_and_on_refusal(rrig):
    m = rrig
    m.rig.open()
    session = weakref.ref(m.rig.engine._settings_session)
    m.rig.manager.set(_MODE, m.target)
    _close(m.rig)
    old = weakref.ref(m.owner)
    m.owners.clear()                                          # the stand-in class's own record is not a product reference
    m.owner = None
    gc.collect()
    assert session() is None and m.rig.engine._settings_session is None and m.rig.stops == []
    assert old() is None                                      # the retired owner is held by nothing the close leaves
    # refusal: the session ends and the refused renewal holds nothing of it
    held = m.manager._quick_visualizer_owner
    held.retire = lambda: None
    m.rig.open()
    session = weakref.ref(m.rig.engine._settings_session)
    m.rig.manager.set(_MODE, m.running)
    _close(m.rig)
    gc.collect()
    assert session() is None and m.rig.stops == REBUILD
