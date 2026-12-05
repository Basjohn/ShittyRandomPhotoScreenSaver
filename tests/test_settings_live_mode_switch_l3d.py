"""L3-d: a Settings session that changes the Visualizer mode (and/or that mode's values) closes WITHOUT a rebuild.

The real display manager (two offscreen displays, never shown) driven through the real session over a real store. The
Visualizer owner is a stand-in that keeps the owner's request contract (``request_mode_change`` admits only another
mode and only when idle, ``request_preset_change`` only the current mode; the commit sets the controller's mode and
model, then calls ``on_complete``; a rollback restores nothing because nothing was replaced). Expectations are derived
from the store and from the fresh-start route (``VisualizerHostBinding.construct``'s resolution), never pinned.
"""
from __future__ import annotations

import gc
import logging
import weakref
from dataclasses import asdict
from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

REBUILD = [{"exit_app": False, "reason": "settings"}]
_SECTION = "widgets.spotify_visualizer"


class _Owner:
    """The owner's request contract, recorded."""

    def __init__(self, mode: str):
        self.is_retired = False
        self.is_started = True
        self.controller = SimpleNamespace(mode_id=mode, settings_model=None, presentation_state=SimpleNamespace())
        self.events: list = []
        self.pending = None
        self.busy = False

    def set_settings_session_park(self, parked):
        self.events.append(("park", bool(parked)))
        return True

    def _admit(self, kind, target, kwargs):
        self.events.append((kind, target))
        valid = target != self.controller.mode_id if kind == "mode" else target == self.controller.mode_id
        if self.busy or not valid or self.pending is not None:
            return False
        self.pending = (target, kwargs)
        return True

    def request_mode_change(self, target, **kwargs):
        return self._admit("mode", target, kwargs)

    def request_preset_change(self, target, **kwargs):
        return self._admit("preset", target, kwargs)

    def commit(self):
        target, kwargs = self.pending
        self.pending = None
        self.controller.mode_id = target
        self.controller.settings_model = kwargs["settings_model"]
        kwargs["on_complete"](target)

    def roll_back(self):
        """The owner's recover(): the outgoing mode is restored, no completion runs."""
        self.pending = None

    @property
    def parked(self):
        parks = [state for kind, state in self.events if kind == "park"]
        return bool(parks) and parks[-1]


def _fresh_start_model(settings):
    """What a fresh start runs with for the stored section (``VisualizerHostBinding.construct``'s resolution)."""
    from core.settings.models import SpotifyVisualizerSettings
    from core.settings.visualizer_mode_registry import resolve_effective_visualizer_section
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    section, _substituted, _requested, _effective = resolve_effective_visualizer_section(dict(settings.get(_SECTION)))
    activation = resolve_visualizer_activation_payload(section)
    return asdict(SpotifyVisualizerSettings.from_mapping(
        activation.resolved_config, apply_preset_overlay=False, resolve_preset_indices=False))


def _modes(settings):
    """(running, target): the stored mode and another enabled mode available here, or skip."""
    from core.settings.visualizer_mode_registry import (
        is_mode_active,
        is_mode_available_on_backend,
        resolve_effective_enabled_modes,
    )

    running = str(settings.get(f"{_SECTION}.mode"))
    for mode in resolve_effective_enabled_modes(settings.get(f"{_SECTION}.mode_activation")):
        if mode != running and is_mode_active(mode) and is_mode_available_on_backend(mode):
            return running, mode
    pytest.skip("no second enabled mode in this profile")


def _mode_edits(settings, mode: str) -> dict:
    """``{leaf: value}``: a Settings edit of ``mode``'s own values that changes its resolved model: the mode's Custom
    selection (as a slider move makes it; the index is the catalogue's own) and one moved numeric per-mode leaf."""
    from core.settings.visualizer_mode_activation import resolve_visualizer_mode_activation
    from core.settings.visualizer_presets import get_custom_preset_index, get_preset_key

    section = dict(settings.get(_SECTION))
    custom = {get_preset_key(mode): get_custom_preset_index(mode)}
    before = asdict(settings.resolve_visualizer_mode_activation(mode)[1])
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
            if asdict(resolve_visualizer_mode_activation({**section, **edits}, mode)[1]) != before:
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


@pytest.fixture
def mrig(real_rig, monkeypatch):  # noqa: F811
    rig, manager = real_rig
    running, target = _modes(rig.manager)
    owner = _Owner(running)
    manager._quick_visualizer_owner = owner
    manager._quick_visualizer_unit = manager.displays[0]
    # The completion's projections read the real owner's presentation state; recorded here (the L2-b manager tests'
    # way): that the ordinary completion ran them is what this box needs, their bodies are not changed by it.
    completed: list[str] = []
    for name in ("_refresh_all_quick_context_menus", "_publish_quick_view_orbit_admission",
                 "_refresh_quick_visualizer_edit_content_envelope"):
        monkeypatch.setattr(manager, name, lambda _n=name: completed.append(_n))
    try:
        yield SimpleNamespace(rig=rig, manager=manager, owner=owner, running=running, target=target,
                              completed=completed)
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def _open(m):
    m.rig.open()
    assert m.owner.parked


# --- gate 1: a mode-only session keeps its generation and runs the new mode ---------------------------------------------

def _mode_only_close(m):
    _open(m)
    m.rig.manager.set(f"{_SECTION}.mode", m.target)
    _deliver()
    assert [e for e in m.owner.events if e[0] != "park"] == []       # nothing switches while open
    _close(m.rig)


def test_a_mode_only_session_keeps_the_generation_and_runs_the_new_mode(mrig):
    m = mrig
    _mode_only_close(m)
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager
    assert m.manager._quick_visualizer_owner is m.owner
    assert m.owner.events.index(("park", False)) < m.owner.events.index(("mode", m.target))   # after the unpark
    m.owner.commit()
    assert m.owner.controller.mode_id == m.target == m.rig.manager.get(f"{_SECTION}.mode")
    assert m.manager._widgets_config_snapshot["spotify_visualizer"]["mode"] == m.target
    assert not m.owner.parked and m.owner.pending is None
    assert "_publish_quick_view_orbit_admission" in m.completed          # the ordinary mode completion ran


def test_negative_control_mode_only_without_the_table_entry_rebuilds(mrig, monkeypatch):
    m = mrig
    monkeypatch.setitem(live.APPEARANCE_TABLE, _SECTION, {"fullscreen_overlays": live.VISUALIZER_HUD})
    _mode_only_close(m)
    assert m.rig.stops == REBUILD and m.owner.controller.mode_id == m.running


# --- gate 2: the new mode runs with what a fresh start would ----------------------------------------------------------

def test_the_switched_mode_runs_with_a_fresh_starts_values(mrig):
    m = mrig
    _mode_only_close(m)
    m.owner.commit()
    assert asdict(m.owner.controller.settings_model) == _fresh_start_model(m.rig.manager)


def test_negative_control_a_switch_with_the_running_modes_model_differs_from_a_fresh_start(mrig, monkeypatch):
    m = mrig
    stale = m.rig.manager.resolve_visualizer_mode_activation(m.running)
    real = m.rig.manager.resolve_visualizer_mode_activation
    monkeypatch.setattr(m.rig.manager, "resolve_visualizer_mode_activation", lambda mode: stale if mode == m.target
                        else real(mode))
    _mode_only_close(m)
    m.owner.commit()
    assert asdict(m.owner.controller.settings_model) != _fresh_start_model(m.rig.manager)


# --- gate 3: a mode change and edits of that mode's values land on the same result --------------------------------------

def _mode_and_values_close(m):
    edits = _mode_edits(m.rig.manager, m.target)
    before = asdict(m.rig.manager.resolve_visualizer_mode_activation(m.target)[1])
    _open(m)
    m.rig.manager.set(f"{_SECTION}.mode", m.target)
    _write(m.rig.manager, edits, m.target)
    _deliver()
    _close(m.rig)
    return before


def test_a_mode_change_with_edits_of_that_mode_runs_the_edited_values(mrig):
    m = mrig
    before = _mode_and_values_close(m)
    assert m.rig.stops == [] and [e for e in m.owner.events if e[0] != "park"] == [("mode", m.target)]   # one fade
    m.owner.commit()
    held = asdict(m.owner.controller.settings_model)
    assert held == _fresh_start_model(m.rig.manager) and held != before


def test_negative_control_a_switch_resolved_from_the_session_start_misses_the_edits(mrig, monkeypatch):
    m = mrig
    snapshot = m.rig.manager.resolve_visualizer_mode_activation(m.target)        # the model a snapshot would hold
    real = m.rig.manager.resolve_visualizer_mode_activation
    monkeypatch.setattr(m.rig.manager, "resolve_visualizer_mode_activation", lambda mode: snapshot if mode == m.target
                        else real(mode))
    _mode_and_values_close(m)
    m.owner.commit()
    assert asdict(m.owner.controller.settings_model) != _fresh_start_model(m.rig.manager)


# --- gate 4: edits of a mode that is not running change nothing in the running one ------------------------------------

def _other_mode_edit_close(m):
    edits = _mode_edits(m.rig.manager, m.target)        # the target is NOT running in this session
    _open(m)
    _write(m.rig.manager, edits, m.target)
    _deliver()
    _close(m.rig)


def test_an_edit_of_a_mode_that_is_not_running_changes_nothing_running(mrig):
    m = mrig
    if any(live.visualizer_leaf_belongs_to_mode(leaf, m.running) for leaf in _mode_edits(m.rig.manager, m.target)):
        pytest.skip("a leaf is shared with the running mode")
    _other_mode_edit_close(m)
    assert m.rig.stops == [] and [e for e in m.owner.events if e[0] != "park"] == []
    assert m.owner.controller.mode_id == m.running and m.owner.controller.settings_model is None
    assert not m.owner.parked


def test_negative_control_every_leaf_counted_as_the_running_modes_reactivates_it(mrig, monkeypatch):
    m = mrig
    monkeypatch.setattr(live, "visualizer_leaf_belongs_to_mode", lambda leaf, mode: True)
    _other_mode_edit_close(m)
    assert [e for e in m.owner.events if e[0] != "park"] != []


# --- gate 5: a failed switch leaves the old mode running or a logged rebuild ---------------------------------------------

def test_a_refused_switch_is_a_logged_rebuild_from_the_parked_state(mrig, caplog):
    m = mrig
    m.owner.busy = True                                       # a transition in flight: the owner refuses
    with caplog.at_level(logging.WARNING):
        _mode_only_close(m)
    assert m.rig.stops == REBUILD
    assert any("refused the mode switch" in record.getMessage() for record in caplog.records)
    assert m.owner.parked and m.owner.controller.mode_id == m.running and m.owner.pending is None
    assert m.rig.engine._settings_session is None


def test_negative_control_a_swallowed_refusal_keeps_a_generation_that_runs_the_wrong_mode(mrig, monkeypatch):
    m = mrig
    m.owner.busy = True
    monkeypatch.setattr(m.manager, "request_live_visualizer_mode_switch",
                        lambda leaves=None: m.manager._request_quick_visualizer_mode(
                            m.rig.manager.get(f"{_SECTION}.mode")) or True)
    _mode_only_close(m)
    assert m.rig.stops != REBUILD                              # the gate's assertion fails on this path


def test_a_switch_the_owner_rolls_back_leaves_the_old_mode_running_unparked(mrig):
    m = mrig
    _mode_only_close(m)
    assert m.rig.stops == []
    m.owner.roll_back()
    assert m.owner.controller.mode_id == m.running and not m.owner.parked and m.owner.pending is None


def test_an_unavailable_stored_mode_rebuilds_so_the_fresh_start_resolves_it(mrig, monkeypatch):
    m = mrig
    from core.settings import visualizer_mode_registry as registry
    real = registry.is_mode_active
    monkeypatch.setattr(registry, "is_mode_active", lambda mode: mode != m.target and real(mode))
    _mode_only_close(m)
    assert m.rig.stops == REBUILD and m.owner.events.count(("mode", m.target)) == 0


# --- release: nothing of the session or the request outlives the close ---------------------------------------------------

def test_the_session_and_the_request_are_released_on_success_and_on_refusal(mrig):
    m = mrig
    _open(m)
    session = weakref.ref(m.rig.engine._settings_session)
    m.rig.manager.set(f"{_SECTION}.mode", m.target)
    _close(m.rig)
    m.owner.commit()
    gc.collect()
    assert session() is None and m.owner.pending is None and m.rig.engine._settings_session is None
    # refusal: the session ends and the refused request is not held anywhere
    m.owner.busy = True
    _open(m)
    session = weakref.ref(m.rig.engine._settings_session)
    m.rig.manager.set(f"{_SECTION}.mode", m.running)
    _close(m.rig)
    gc.collect()
    assert session() is None and m.owner.pending is None and m.rig.stops == REBUILD
