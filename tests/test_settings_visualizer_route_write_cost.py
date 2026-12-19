"""The Visualizer settings' hot paths pay what their cost contracts allow (Settings_Architecture_For_Growth.md,
proposal 10), and a widgets write that changes only the Visualizer's route re-normalises only that route (Current_Plan
1C.2).

The cost contracts (end of this file, ``CONTRACTS``) name, per hot path, how many whole-section passes, remembered
canonical outputs, settings-model builds, whole-model ``asdict`` copies and whole-section copies it may pay, counted
(``tests/_settings_cost_counters.py``), never timed. They are the counts the 18-19 Dec work reached (Performance.md,
box "A preset or mode click pays for what it changes"; R-308): a new path that pays the whole section fails here, and
each contract has a mutation control (one more whole pass at the store write fails it). A path made cheaper lowers
its contract.

A display move's Save writes the whole widgets map from the GUI thread at the fade's midpoint. Each write re-ran the
whole Visualizer section's normalisation (15-27 ms on a real profile) although the move changes only the widget's
route. The store's own canonical section is remembered per preset catalogue, and a write differing from it only in
key-local settings derives its section from it; the result is the full normalisation's, value for value and type
for type. The keys and values here come from the canonical owners, never from preset or default values.
"""
from __future__ import annotations

import uuid
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import settings_manager as settings_manager_module
from core.settings import visualizer_settings_snapshot as snapshot_module
from core.settings.json_store import JsonSettingsStore
from core.settings.models._spotify_visualizer import KEY_LOCAL_VISUALIZER_SETTINGS
from core.settings.settings_manager import SettingsManager
from core.settings.stored_values import StoredValueReadOnly, thaw
from tests import _settings_cost_counters as cost_counters
from core.settings.visualizer_settings_snapshot import (
    _same_stored_value,
    normalize_visualizer_section_from_canonical,
    normalize_visualizer_section_mapping,
)

# Values of every type a route key may be handed (each key's coercion decides what it stores).
_PROBE_VALUES = (True, False, 0, 1, 2, "1", "2", "ALL", "Custom", "", None)


def _manager(tmp_path: Path) -> SettingsManager:
    return SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}",
                           storage_base_dir=tmp_path / uuid.uuid4().hex)


def _full(section):
    return normalize_visualizer_section_mapping(section, apply_preset_overlay=False)


@pytest.fixture
def counted(monkeypatch):
    """Counts the manager's whole-section normalisations."""
    calls = []
    original = settings_manager_module.normalize_visualizer_section_mapping

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(settings_manager_module, "normalize_visualizer_section_mapping", counting)
    return calls


def _other_route_value(key, current):
    return next(value for value in _PROBE_VALUES
                if not _same_stored_value(_full_value(key, value), current))


def _full_value(key, value):
    from core.settings.models._spotify_visualizer import normalize_key_local_visualizer_value
    return normalize_key_local_visualizer_value(key, value)


def test_the_key_local_settings_are_derived_exactly_as_the_whole_normaliser_writes_them(tmp_path):
    manager = _manager(tmp_path)
    canonical = _full(manager.get_widgets_map()["spotify_visualizer"])
    assert KEY_LOCAL_VISUALIZER_SETTINGS and set(KEY_LOCAL_VISUALIZER_SETTINGS) <= set(canonical)
    assert _same_stored_value(_full(canonical), canonical), "the normaliser is idempotent"
    for key in KEY_LOCAL_VISUALIZER_SETTINGS:
        for value in _PROBE_VALUES:
            incoming = dict(canonical)
            incoming[key] = value
            derived = normalize_visualizer_section_from_canonical(canonical, canonical, incoming)
            assert derived is not None, (key, value)
            assert _same_stored_value(derived, _full(incoming)), (key, value)


def test_any_other_difference_is_left_to_the_whole_normaliser(tmp_path):
    manager = _manager(tmp_path)
    canonical = _full(manager.get_widgets_map()["spotify_visualizer"])
    other = next(key for key in sorted(canonical) if key not in KEY_LOCAL_VISUALIZER_SETTINGS)
    changed = dict(canonical)
    changed[other] = ["not", "the", "stored", "value"]
    assert normalize_visualizer_section_from_canonical(canonical, canonical, changed) is None
    added = dict(canonical)
    added["an_unknown_key"] = 1
    assert normalize_visualizer_section_from_canonical(canonical, canonical, added) is None
    removed = dict(canonical)
    removed.pop(KEY_LOCAL_VISUALIZER_SETTINGS[0])
    assert normalize_visualizer_section_from_canonical(canonical, canonical, removed) is None
    retyped = dict(canonical)        # equal but stored differently (1 == 1.0): not the same section
    number = next(key for key in sorted(canonical)
                  if type(canonical[key]) is int and key not in KEY_LOCAL_VISUALIZER_SETTINGS)
    retyped[number] = float(canonical[number])
    assert normalize_visualizer_section_from_canonical(canonical, canonical, retyped) is None


def test_a_route_only_widgets_write_does_not_renormalise_the_whole_section(tmp_path, counted):
    """Negative control: before 1C.2 every widgets write normalised the whole section (one call per write here)."""
    manager = _manager(tmp_path)
    for key in KEY_LOCAL_VISUALIZER_SETTINGS:
        widgets = manager.get_widgets_map()
        section = widgets["spotify_visualizer"]
        section[key] = _other_route_value(key, section[key])
        expected = _full(dict(section))
        calls_before = len(counted)
        manager.set_widgets_map(widgets, emit_change=False)
        assert len(counted) == calls_before, key
        assert _same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected), key


def test_the_first_route_write_after_load_derives_from_the_stored_section(tmp_path, counted):
    """The load remembers the stored section's normalisation once (a lifecycle cost), so the session's first write
    (a display move's Save) derives too, even when the stored section was not yet canonical."""
    base = tmp_path / uuid.uuid4().hex
    application = f"TestApp_{uuid.uuid4().hex}"
    first = SettingsManager(organization="TestOrg", application=application, storage_base_dir=base)
    widgets = first.get_widgets_map()
    route = KEY_LOCAL_VISUALIZER_SETTINGS[0]
    # A stored section that is not canonical (as an older build's profile can be): one key it no longer stores.
    raw = dict(widgets["spotify_visualizer"])
    raw["a_retired_key_from_an_older_build"] = 1
    with first._lock:
        widgets_raw = dict(first._settings.value("widgets"))
        widgets_raw["spotify_visualizer"] = raw
        first._settings.setValue("widgets", widgets_raw)
    settings_manager_module._VISUALIZER_NORMALIZATION_MEMOS.pop(first._settings, None)
    first._seed_visualizer_normalization_memo()
    calls_before = len(counted)
    widgets = first.get_widgets_map()
    widgets["spotify_visualizer"][route] = _other_route_value(route, widgets["spotify_visualizer"][route])
    expected = _full(dict(widgets["spotify_visualizer"]))
    first.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == calls_before
    stored = first.get_widgets_map()["spotify_visualizer"]
    assert "a_retired_key_from_an_older_build" not in stored
    assert _same_stored_value(stored, expected)


def test_a_changed_preset_catalogue_renormalises_the_whole_section(tmp_path, counted, monkeypatch):
    manager = _manager(tmp_path)
    route = KEY_LOCAL_VISUALIZER_SETTINGS[0]
    current = settings_manager_module.catalogue_state()
    monkeypatch.setattr(settings_manager_module, "catalogue_state", lambda: current + (("another",),))
    widgets = manager.get_widgets_map()
    widgets["spotify_visualizer"][route] = _other_route_value(route, widgets["spotify_visualizer"][route])
    calls_before = len(counted)
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == calls_before + 1


def test_the_writer_never_changes_the_stored_values_it_shares(tmp_path):
    """The store hands the writer a shallow snapshot; a dotted key beside a stored mapping of the same section must
    be written into the writer's own container. Negative control: the pre-change writer added the dotted key to the
    store's own mapping (seen with the shallow snapshot and the old writer)."""
    store = JsonSettingsStore(storage_path=tmp_path / "settings_v2.json", profile="writer-probe")
    store.setValue("probe_section", {"kept": 1})
    store.setValue("probe_section.added", 2)
    assert store.flush(timeout=5.0)
    assert store.peek("probe_section") == {"kept": 1}


def test_prepared_merge_normalizes_once_and_has_no_caller_owned_memo_values(tmp_path, counted):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    section = widgets["spotify_visualizer"]
    before = len(counted)
    prepared = manager.prepare_visualizer_section_for_write(section)
    assert len(counted) == before + 1
    expected = deepcopy(prepared)
    widgets["spotify_visualizer"] = prepared
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == before + 1
    # A nested value of the returned section is read-only (proposal 3), and replacing it after writing cannot reach
    # the store or memo.
    nested = next(key for key, value in prepared.items() if isinstance(value, dict) and value)
    with pytest.raises(StoredValueReadOnly):
        prepared[nested].clear()
    prepared[nested] = {}
    assert _same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected)
    widgets["spotify_visualizer"] = expected
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == before + 1


@pytest.mark.parametrize("mutation", ["nested", "number_type", "sequence_type", "added"])
def test_preparation_does_not_trust_mutated_or_retyped_caller_values(tmp_path, counted, mutation):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    prepared = manager.prepare_visualizer_section_for_write(widgets["spotify_visualizer"])
    if mutation == "nested":                             # changed as a caller does: a thaw of it, put back
        key = next(key for key, value in prepared.items() if isinstance(value, dict) and value)
        changed = thaw(prepared[key])
        changed.clear()
        prepared[key] = changed
    elif mutation == "number_type":
        key = next(key for key, value in prepared.items()
                   if type(value) is int and key not in KEY_LOCAL_VISUALIZER_SETTINGS)
        prepared[key] = float(prepared[key])
    elif mutation == "sequence_type":
        key = next(key for key, value in prepared.items() if isinstance(value, dict) and value)
        prepared[key] = tuple(prepared[key].items())
    else:
        prepared["unadmitted_key"] = True
    expected = _full(prepared)
    before = len(counted)
    widgets["spotify_visualizer"] = prepared
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == before + 1
    assert _same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected)


@pytest.mark.parametrize("during", [False, True])
def test_prepared_merge_invalidates_when_catalogue_changes(tmp_path, counted, monkeypatch, during):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    catalogue = settings_manager_module.catalogue_state()
    changed = catalogue + (("changed_for_test",),)
    state = [catalogue]
    monkeypatch.setattr(settings_manager_module, "catalogue_state", lambda: state[0])
    original = settings_manager_module.normalize_visualizer_section_mapping

    def normalize(*args, **kwargs):
        result = original(*args, **kwargs)
        if during:
            state[0] = changed
        return result
    monkeypatch.setattr(settings_manager_module, "normalize_visualizer_section_mapping", normalize)
    widgets["spotify_visualizer"] = manager.prepare_visualizer_section_for_write(widgets["spotify_visualizer"])
    state[0] = changed
    before = len(counted)
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == before + 1


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_prepared_merge_cannot_reuse_when_catalogue_lookup_fails(tmp_path, counted, monkeypatch, fail_at):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    catalogue = settings_manager_module.catalogue_state()
    calls = []

    def state():
        calls.append(1)
        if len(calls) == fail_at:
            raise OSError("test catalogue unavailable")
        return catalogue
    monkeypatch.setattr(settings_manager_module, "catalogue_state", state)
    before = len(counted)
    widgets["spotify_visualizer"] = manager.prepare_visualizer_section_for_write(widgets["spotify_visualizer"])
    manager.set_widgets_map(widgets, emit_change=False)
    assert len(counted) == before + 2


# --- A runtime preset step (a middle-click) pays for one whole-section pass (Performance.md, "A preset or mode click
# pays for what it changes", 18 Dec). The step resolves its section through the store's preparation and the
# completion's write derives from it; the stored result equals the old path's (normalise in the step, again in the
# completion, again in the store write) value for value and type for type. Fresh default stores only: no preset
# contents are named or pinned.

def _steppable_modes():
    from core.settings.visualizer_mode_registry import is_mode_active
    from core.settings.visualizer_preset_indices import VISUALIZER_MODE_IDS
    from core.settings.visualizer_presets import get_preset_count
    return [mode for mode in VISUALIZER_MODE_IDS if is_mode_active(mode) and get_preset_count(mode) >= 2]


def _step(manager, mode, *, through_store):
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
    target = resolve_next_visualizer_runtime_preset(
        manager.get("widgets.spotify_visualizer"), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), mode=mode,
        direction=1, normalize_section=manager.prepare_visualizer_section_for_write if through_store else None)
    manager.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)
    return deepcopy(manager.get_widgets_map()["spotify_visualizer"]), deepcopy(
        manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}))


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_runtime_preset_step_normalises_the_whole_section_once_from_click_to_stored_write(
        tmp_path, counted, monkeypatch, mode):
    from core.settings import visualizer_runtime_preset_cycle as cycle_module
    original = cycle_module.normalize_visualizer_section_mapping

    def counting(*args, **kwargs):
        counted.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(cycle_module, "normalize_visualizer_section_mapping", counting)
    manager = _manager(tmp_path)
    before = len(counted)
    _step(manager, mode, through_store=True)
    assert len(counted) == before + 1


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_runtime_preset_step_through_the_store_stores_what_the_old_path_stored(tmp_path, mode):
    old_section, old_cache = _step(_manager(tmp_path), mode, through_store=False)
    new_section, new_cache = _step(_manager(tmp_path), mode, through_store=True)
    assert _same_stored_value(new_section, old_section)
    assert _same_stored_value(new_cache, old_cache)


@pytest.mark.parametrize("mode", _steppable_modes()[:1])
def test_a_catalogue_change_between_the_click_and_its_write_stores_what_the_old_path_stores(
        tmp_path, monkeypatch, mode):
    """The click resolves through the store; its completion runs after a visible transition. A catalogue that
    changed in between voids the remembered pass, and the write falls back to the whole normalisation."""
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
    old_section, old_cache = _step(_manager(tmp_path), mode, through_store=False)
    manager = _manager(tmp_path)
    target = resolve_next_visualizer_runtime_preset(
        manager.get("widgets.spotify_visualizer"), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), mode=mode,
        direction=1, normalize_section=manager.prepare_visualizer_section_for_write)
    current = settings_manager_module.catalogue_state()
    monkeypatch.setattr(settings_manager_module, "catalogue_state", lambda: current + (("another",),))
    manager.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)
    monkeypatch.setattr(settings_manager_module, "catalogue_state", lambda: current)
    assert _same_stored_value(manager.get_widgets_map()["spotify_visualizer"], old_section)
    assert _same_stored_value(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), old_cache)


# --- Cost contracts (proposal 10) ---------------------------------------------------------------------------------
# Per hot path, what one operation may pay (``tests/_settings_cost_counters.py``): whole-section normalisations (the
# stable count), of them the passes that rebuild and the answers from the canonicaliser's remembered outputs (which of
# the two depends on what ran before), settings-model builds, whole-model ``asdict`` copies, whole-section copies.
# Ceilings at today's counts (19 Dec, fresh default stores, every steppable mode and both directions): a path that pays
# more fails; a path made cheaper lowers its line. No path copies a whole section since the store, the memos and the
# notices hold and hand out frozen values (proposal 3: every ``section_copies`` line went to 0, each guarded by the
# one-more-copy control). Each path is run once before it is counted (its lazy imports and
# first-use caches are lifecycle costs). The click paths are the display manager's own (``_request_quick_*`` with the
# owner's completion), the preparation off the GUI thread excluded; a step that leaves or lands on Custom restores or
# captures the mode's Custom snapshot and has its own line.
CONTRACTS: dict[str, dict[str, int]] = {
    # A display move's Save: the route is key-local (R-212).
    "route_write": dict(normalisations=0, whole_passes=0, canonical_hits=0, model_builds=0, model_asdicts=0,
                        section_copies=0),
    # A middle-click preset step the worker prepared, onto or off Custom too: its resolve, activation and write derive
    # from the prepared step (the two asdicts are the owner's logical and presentation kwargs). It copies no section:
    # the notices hand out the stored, frozen values and the display manager's snapshot shares them (proposal 3).
    "preset_step_prepared": dict(normalisations=0, whole_passes=0, canonical_hits=0, model_builds=0, model_asdicts=2,
                                 section_copies=0),
    # A mode's first prepared step on a profile with no Custom snapshot for it: the worker seeds the snapshot with the
    # step and the completion finds it among the payloads the normaliser remembered (a comparison and a new top level
    # over one mode's frozen payload, no pass, model build or copy: 19 Dec).
    "preset_step_prepared_first": dict(normalisations=1, whole_passes=0, canonical_hits=1, model_builds=0,
                                       model_asdicts=2, section_copies=0),
    # The same click with nothing prepared (the first click, a write since the preparation, Select Preset): one pass
    # for the step at the store, the activation's re-check answered by the remembered output.
    "preset_step_cold": dict(normalisations=2, whole_passes=1, canonical_hits=1, model_builds=2, model_asdicts=2,
                             section_copies=0),
    # Onto Custom (Select Preset, or a step): the mode's Custom snapshot is restored into the section, the snapshot's
    # re-check answered by the remembered payload.
    "preset_step_cold_onto_custom": dict(normalisations=3, whole_passes=1, canonical_hits=2, model_builds=2,
                                         model_asdicts=2, section_copies=0),
    # Off Custom: the stored Custom snapshot is re-checked (the remembered payload answers) and the outgoing section
    # captured as the new one.
    "preset_step_cold_off_custom": dict(normalisations=5, whole_passes=2, canonical_hits=3, model_builds=3,
                                        model_asdicts=2, section_copies=0),
    # A double-click mode step with the next mode's activation prepared: the completion's store write of ``mode``
    # still normalises the section (``mode`` is not key-local; proposal 2).
    "mode_step_prepared": dict(normalisations=1, whole_passes=1, canonical_hits=0, model_builds=1, model_asdicts=2,
                               section_copies=0),
    # Nothing prepared: the activation resolves (two normalisations), then the completion's write.
    "mode_step_cold": dict(normalisations=3, whole_passes=3, canonical_hits=1, model_builds=4, model_asdicts=2,
                           section_copies=0),
    # A Studio body edit on Custom (``VisualizerSettingsStore.commit``): the tab's save, then the Studio's snapshot.
    "studio_edit": dict(normalisations=1, whole_passes=1, canonical_hits=0, model_builds=1, model_asdicts=0,
                        section_copies=0),
    # A Studio lens edit (view keys only): the view write, no section pass.
    "studio_view_edit": dict(normalisations=0, whole_passes=0, canonical_hits=0, model_builds=0, model_asdicts=0,
                             section_copies=0),
    # A Settings edit: the Visualizers tab's save of one changed control.
    "settings_edit": dict(normalisations=1, whole_passes=1, canonical_hits=0, model_builds=1, model_asdicts=0,
                          section_copies=0),
    # Every load's Visualizer migration (proposal 5), saver launches included, on a profile already current: it reads
    # the stored section and Custom cache without copying them, migrates nothing and writes nothing (the Custom
    # entry's own copy is under the floor). Measured on the frozen profiles: about 1 ms of a 12 ms load (evidence
    # settings/migrations_at_load/20261219_load_migration_cost).
    "load_migration_current": dict(normalisations=0, whole_passes=0, canonical_hits=0, model_builds=0,
                                   model_asdicts=0, section_copies=0),
}


def _over_contract(path: str, spent: dict[str, int]) -> list[str]:
    allowed = CONTRACTS[path]
    return [f"{kind} {spent[kind]} > {allowed[kind]}" for kind in cost_counters.KINDS if spent[kind] > allowed[kind]]


def _assert_contract(path: str, spent: dict[str, int], case: object = "") -> None:
    over = _over_contract(path, spent)
    assert not over, f"{path} {case}: pays more than its contract: {', '.join(over)} (spent {spent})"


def _floor(manager: SettingsManager) -> int:
    return len(manager.get_widgets_map()["spotify_visualizer"]) // 2


@pytest.fixture
def one_more_section_copy(monkeypatch):
    """The copy control: every ``widgets`` store write copies the Visualizer section once (``copy.deepcopy``, the
    counted copy), as a path that copied its section defensively would."""
    def install():
        import copy
        original = JsonSettingsStore.setValue

        def setValue(self, key, value):
            if key == "widgets" and isinstance(value, Mapping) and isinstance(value.get("spotify_visualizer"), Mapping):
                copy.deepcopy(value["spotify_visualizer"])
            return original(self, key, value)
        monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    return install


def _copies_break(path: str, spent: dict[str, int]) -> bool:
    return any(item.startswith("section_copies") for item in _over_contract(path, spent))


@pytest.fixture
def one_more_whole_pass(monkeypatch):
    """The mutation control: every ``widgets`` store write pays one more whole pass (an overlay pass, which the
    canonicaliser never remembers), as a path that re-normalised its section at the store would."""
    def install():
        original = JsonSettingsStore.setValue

        def setValue(self, key, value):
            if key == "widgets" and isinstance(value, Mapping) and isinstance(value.get("spotify_visualizer"), Mapping):
                normalize_visualizer_section_mapping(dict(value["spotify_visualizer"]), apply_preset_overlay=True)
            return original(self, key, value)
        monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    return install


class _ClickOwner:
    """The admitted owner's request seam: records each preset or mode request; ``complete`` finishes the latest."""

    def __init__(self, mode: str) -> None:
        from tests._display_manager_doubles import visualizer_owner_double
        self.requests: list[dict] = []
        self.controller = SimpleNamespace(mode_id=mode, settings_model=None)
        self.double = visualizer_owner_double(self.controller, request_preset_change=self._request,
                                              request_mode_change=self._request)

    def _request(self, target_mode, **kwargs):
        self.requests.append({"mode": target_mode, **kwargs})
        return True

    def complete(self) -> None:
        request = self.requests[-1]
        self.controller.mode_id = request["mode"]
        request["on_complete"](request["mode"])


class _DeferredCompute:
    """The thread manager's COMPUTE seam: jobs wait until ``run`` (the preparation is the worker's, never counted)."""

    def __init__(self) -> None:
        self.jobs: list = []

    def submit_compute_task(self, func, *args, category=None, **kwargs):
        self.jobs.append((func, args, kwargs))
        return "task"

    def run(self) -> None:
        while self.jobs:
            func, args, kwargs = self.jobs.pop(0)
            func(*args, **kwargs)


def _saver(store: SettingsManager, mode: str):
    from tests._display_manager_doubles import bare_display_manager
    owner = _ClickOwner(mode)
    compute = _DeferredCompute()
    saver = bare_display_manager(_quick_visualizer_owner=owner.double, settings_manager=store,
                                 _thread_manager=compute,
                                 _quick_custom_layout_owner=SimpleNamespace(is_direct=False, is_active=False))
    for name in ("_refresh_all_quick_context_menus", "_refresh_quick_visualizer_edit_content_envelope",
                 "_announce_quick_visualizer_activation_to_takeover", "_publish_quick_view_orbit_admission"):
        setattr(saver, name, lambda *_args, **_kwargs: None)
    return saver, owner, compute


def _preset_click(store, saver, owner, compute, mode, direction, costs, *, prepared: bool, index: int | None = None):
    """One display-manager preset click (a step in ``direction``, or Select Preset ``index``) and its completion,
    counted; returns (contract path, spent)."""
    from core.settings.visualizer_presets import get_active_preset_index, get_custom_preset_index
    compute.run()
    if prepared:
        saver._prepare_quick_visualizer_next_steps()
        compute.run()
    else:
        settings_manager_module._VISUALIZER_PREPARED_STEPS.pop(store._settings, None)
    source = get_active_preset_index(store, mode)
    before = costs.snapshot()
    assert saver._request_quick_visualizer_preset_change(direction, index=index) is True
    owner.complete()
    spent = costs.since(before)
    target = owner.requests[-1]["resolved_activation"].preset_index
    compute.run()
    if prepared and index is None:
        return "preset_step_prepared", spent
    custom = get_custom_preset_index(mode)
    return ("preset_step_cold_onto_custom" if target == custom else "preset_step_cold_off_custom" if source == custom
            else "preset_step_cold"), spent


def _warm_store(tmp_path, monkeypatch, mode):
    """A fresh default store on ``mode`` after one click each way and a round trip through Custom (the mode's Custom
    snapshot exists, every lazy import is done), with the counters installed."""
    from core.settings.visualizer_presets import get_custom_preset_index
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", mode)
    saver, owner, compute = _saver(store, mode)
    unused = cost_counters.Costs(floor=1)
    for direction in (1, -1):
        _preset_click(store, saver, owner, compute, mode, direction, unused, prepared=True)
    _preset_click(store, saver, owner, compute, mode, 1, unused, prepared=False, index=get_custom_preset_index(mode))
    _preset_click(store, saver, owner, compute, mode, 1, unused, prepared=True)
    return store, saver, owner, compute, cost_counters.install(monkeypatch, _floor(store))


def _preset_clicks(store, saver, owner, compute, mode, costs):
    """Every kind of preset click: steps prepared and not, either way, Select Preset onto Custom, and steps off it."""
    from core.settings.visualizer_presets import get_active_preset_index, get_custom_preset_index
    custom = get_custom_preset_index(mode)
    for prepared in (True, False):
        for direction in (1, -1, 1):
            yield _preset_click(store, saver, owner, compute, mode, direction, costs, prepared=prepared)
        if get_active_preset_index(store, mode) == custom:
            yield _preset_click(store, saver, owner, compute, mode, 1, costs, prepared=prepared)
        yield _preset_click(store, saver, owner, compute, mode, 1, costs, prepared=False, index=custom)
        yield _preset_click(store, saver, owner, compute, mode, 1, costs, prepared=prepared)


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_preset_click_pays_what_its_contract_allows(tmp_path, monkeypatch, qt_app, mode):
    store, saver, owner, compute, costs = _warm_store(tmp_path, monkeypatch, mode)
    paths = set()
    for path, spent in _preset_clicks(store, saver, owner, compute, mode, costs):
        _assert_contract(path, spent, mode)
        paths.add(path)
    assert {"preset_step_prepared", "preset_step_cold_onto_custom", "preset_step_cold_off_custom"} <= paths


def _first_prepared_step(tmp_path, monkeypatch, mode):
    """A mode's first preset step on a fresh default store (no Custom snapshot for it yet), prepared: what the click
    pays on the GUI thread."""
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", mode)
    assert mode not in (store.get("visualizer_custom_presets") or {})
    saver, owner, compute = _saver(store, mode)
    costs = cost_counters.install(monkeypatch, _floor(store))
    path, spent = _preset_click(store, saver, owner, compute, mode, 1, costs, prepared=True)
    assert path == "preset_step_prepared"
    assert mode in store.get("visualizer_custom_presets")      # the step seeded the mode's Custom snapshot
    return "preset_step_prepared_first", spent


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_modes_first_prepared_step_pays_no_pass_for_its_seeded_custom_snapshot(tmp_path, monkeypatch, qt_app,
                                                                                mode):
    """The worker seeds the snapshot with the step; the completion finds it canonical (the payload memo), not a
    whole pass and a model build at the click's write (side defect of 19 Dec)."""
    path, spent = _first_prepared_step(tmp_path, monkeypatch, mode)
    _assert_contract(path, spent, mode)


def test_a_first_prepared_step_without_the_payload_memo_breaks_its_contract(tmp_path, monkeypatch, qt_app):
    """Mutation control: the completion normalising the seeded snapshot again is one pass over the contract."""
    known = snapshot_module._known_canonical

    def no_payloads(params, catalogue, data, *, outputs=None):
        return None if outputs is snapshot_module._CANONICAL_PAYLOADS else known(params, catalogue, data)
    monkeypatch.setattr(snapshot_module, "_known_canonical", no_payloads)
    path, spent = _first_prepared_step(tmp_path, monkeypatch, _steppable_modes()[0])
    assert _breaks(path, spent), spent


def _breaks(path: str, spent: dict[str, int]) -> bool:
    return any(item.startswith(("normalisations", "whole_passes")) for item in _over_contract(path, spent))


@pytest.mark.parametrize("control", ("whole_pass", "section_copy"))
def test_a_preset_click_with_one_more_whole_pass_or_copy_breaks_its_contract(tmp_path, monkeypatch, qt_app,
                                                                               one_more_whole_pass,
                                                                               one_more_section_copy, control):
    mode = _steppable_modes()[0]
    store, saver, owner, compute, costs = _warm_store(tmp_path, monkeypatch, mode)
    (one_more_whole_pass if control == "whole_pass" else one_more_section_copy)()
    broken = _breaks if control == "whole_pass" else _copies_break
    paths = set()
    for path, spent in _preset_clicks(store, saver, owner, compute, mode, costs):
        assert broken(path, spent), (path, spent)
        paths.add(path)
    assert {"preset_step_prepared", "preset_step_cold_onto_custom", "preset_step_cold_off_custom"} <= paths


def _mode_pairs():
    """(mode, next mode) pairs the double-click cycle makes on a fresh default store and this run can draw."""
    from core.settings.visualizer_mode_registry import mode_unmet_reason, resolve_effective_enabled_modes
    from core.settings.defaults import get_default_settings
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id
    enabled = resolve_effective_enabled_modes(
        get_default_settings("Screensaver")["widgets"]["spotify_visualizer"].get("mode_activation"))
    pairs = []
    for mode in _steppable_modes():
        # As the saver's preparation picks it (the owner's model carries no activation here: every active mode).
        target = next_visualizer_mode_id(mode, None)
        if target != mode and {mode, target} <= set(enabled) and not mode_unmet_reason(target):
            pairs.append((mode, target))
    return pairs


def _mode_click(store, saver, owner, compute, target, costs, *, prepared: bool):
    compute.run()
    if prepared:
        saver._prepare_quick_visualizer_next_steps()
        compute.run()
    else:
        settings_manager_module._VISUALIZER_ACTIVATION_MEMOS.pop(store._settings, None)
    before = costs.snapshot()
    assert saver._request_quick_visualizer_mode(target) is True
    owner.complete()
    spent = costs.since(before)
    compute.run()
    return ("mode_step_prepared" if prepared else "mode_step_cold"), spent


@pytest.mark.parametrize("prepared", (True, False))
def test_a_mode_click_pays_what_its_contract_allows(tmp_path, monkeypatch, qt_app, prepared):
    pairs = _mode_pairs()
    assert pairs, "no mode the double-click cycle reaches on this run"
    costs = None
    for mode, target in pairs:
        store = _manager(tmp_path)
        store.set("widgets.spotify_visualizer.mode", mode)
        saver, owner, compute = _saver(store, mode)
        if costs is None:              # the first pair warms the path before anything is counted
            _mode_click(store, saver, owner, compute, target, cost_counters.Costs(floor=1), prepared=prepared)
            costs = cost_counters.install(monkeypatch, _floor(store))
            continue
        path, spent = _mode_click(store, saver, owner, compute, target, costs, prepared=prepared)
        _assert_contract(path, spent, (mode, target))


@pytest.mark.parametrize("control", ("whole_pass", "section_copy"))
def test_a_mode_click_with_one_more_whole_pass_or_copy_breaks_its_contract(tmp_path, monkeypatch, qt_app,
                                                                             one_more_whole_pass,
                                                                             one_more_section_copy, control):
    (mode, target), *_rest = _mode_pairs()
    store = _manager(tmp_path)
    store.set("widgets.spotify_visualizer.mode", mode)
    saver, owner, compute = _saver(store, mode)
    _mode_click(store, saver, owner, compute, target, cost_counters.Costs(floor=1), prepared=True)
    costs = cost_counters.install(monkeypatch, _floor(store))
    (one_more_whole_pass if control == "whole_pass" else one_more_section_copy)()
    broken = _breaks if control == "whole_pass" else _copies_break
    for prepared in (True, False):
        other = mode if owner.controller.mode_id == target else target     # back and forth between the pair
        path, spent = _mode_click(store, saver, owner, compute, other, costs, prepared=prepared)
        assert broken(path, spent), (path, spent)


def _route_write(manager, key) -> None:
    """A display move's Save: the root read without copying, the route changed, the silent write and its sync."""
    widgets = manager.get_widgets_map_to_write()
    section = widgets["spotify_visualizer"]
    section[key] = _other_route_value(key, section[key])
    manager.set_widgets_map(widgets, emit_change=False)
    manager.save()


@pytest.mark.parametrize("mutated", (False, True))
def test_a_route_write_pays_what_its_contract_allows(tmp_path, monkeypatch, one_more_whole_pass, mutated):
    manager = _manager(tmp_path)
    _route_write(manager, KEY_LOCAL_VISUALIZER_SETTINGS[0])
    costs = cost_counters.install(monkeypatch, _floor(manager))
    if mutated:
        one_more_whole_pass()
    for key in KEY_LOCAL_VISUALIZER_SETTINGS:
        before = costs.snapshot()
        _route_write(manager, key)
        spent = costs.since(before)
        if mutated:
            assert _breaks("route_write", spent), spent
        else:
            _assert_contract("route_write", spent, key)


@pytest.mark.parametrize("kind", ("model_builds", "model_asdicts", "section_copies"))
def test_a_route_write_with_one_more_model_asdict_or_copy_breaks_its_contract(tmp_path, monkeypatch, kind):
    """Mutation control for the counts beside the passes: the store write builds one more settings model, takes one
    more whole-model ``asdict`` or copies the whole section once more."""
    import copy
    import dataclasses
    from core.settings.models import SpotifyVisualizerSettings
    manager = _manager(tmp_path)
    _route_write(manager, KEY_LOCAL_VISUALIZER_SETTINGS[0])
    model = SpotifyVisualizerSettings.from_mapping(manager.get("widgets")["spotify_visualizer"])
    costs = cost_counters.install(monkeypatch, _floor(manager))
    original = JsonSettingsStore.setValue
    extra = {"model_builds": lambda section: dataclasses.replace(model),
             "model_asdicts": lambda section: dataclasses.asdict(model),
             "section_copies": lambda section: copy.deepcopy(section)}[kind]

    def setValue(self, key, value):
        if key == "widgets" and isinstance(value, Mapping) and isinstance(value.get("spotify_visualizer"), Mapping):
            extra(value["spotify_visualizer"])
        return original(self, key, value)
    monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    before = costs.snapshot()
    _route_write(manager, KEY_LOCAL_VISUALIZER_SETTINGS[0])
    spent = costs.since(before)
    assert any(item.startswith(kind) for item in _over_contract("route_write", spent)), spent


# Studio and Settings edits: the real Visualizers tab in a never-shown dialog, on a fresh default store on Custom.

@pytest.fixture
def visualizers_tab(qt_app, tmp_path):
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from core.settings.visualizer_presets import get_custom_preset_index
    from ui.tabs.visualizers_tab import VisualizersTab
    built = []

    def build(mode):
        manager = _manager(tmp_path)
        manager.set("widgets", {"spotify_visualizer": {
            "enabled": True, "visualizers_enabled": True, "mode": mode,
            "mode_activation": build_visualizer_mode_activation([mode]),
            f"preset_{mode}": get_custom_preset_index(mode)}})
        dialog = QDialog()
        QVBoxLayout(dialog).addWidget(tab := VisualizersTab(manager))
        tab._select_mode_page(mode)
        built.append((dialog, manager))
        return tab
    yield build
    for dialog, _manager_ in built:
        dialog.deleteLater()
    qt_app.processEvents()
    for _dialog, manager in built:
        manager.flush(timeout=5.)


class _SliderEdits:
    """Moves one of the mode's own sliders (not a view key) to a value not set before in this test, so no edit is
    answered by an earlier edit's remembered output."""

    def __init__(self, mode: str) -> None:
        from core.settings.visualizer_mode_settings import Slider, require_mode_settings
        from core.settings.visualizer_view_orbit import visualizer_view_keys
        view = set(visualizer_view_keys(mode))
        self.control = next(control for control in require_mode_settings(mode).controls
                            if isinstance(control, Slider) and control.key not in view)
        self.round = 0

    def __call__(self, values):
        self.round += 1
        moved = dict(values)
        control = self.control
        moved[control.key] = control.admit(control.low + (control.high - control.low) * (0.1 + 0.07 * self.round),
                                           moved[control.key])
        assert moved[control.key] != values[control.key]
        return moved


def _studio_edit(store, edits):
    values = edits(store.snapshot())
    store.commit(values, frozenset((edits.control.key,)))


def _settings_edit(tab, mode, store, edits):
    from ui.tabs.media.spec_mode_builder import load_spec_mode_settings
    previous = tab._loading
    tab._loading = True                        # a control moved: the body's value cache holds the new value
    try:
        load_spec_mode_settings(tab, mode, edits(store.snapshot()))
    finally:
        tab._loading = previous
    return lambda: tab._save_settings_now()     # the tab's save of the edit (what the coalesced save runs)


@pytest.mark.parametrize("mutated", (False, "whole_pass", "section_copy"))
def test_a_studio_or_settings_edit_pays_what_its_contract_allows(visualizers_tab, monkeypatch, one_more_whole_pass,
                                                                   one_more_section_copy, mutated):
    from ui.studio.settings_link import VisualizerSettingsStore
    mode = _steppable_modes()[0]
    tab = visualizers_tab(mode)
    store = VisualizerSettingsStore(tab, mode)
    edits = _SliderEdits(mode)
    _studio_edit(store, edits)
    _settings_edit(tab, mode, store, edits)()
    costs = cost_counters.install(monkeypatch, _floor(tab._settings))
    if mutated:
        (one_more_whole_pass if mutated == "whole_pass" else one_more_section_copy)()
    broken = _breaks if mutated == "whole_pass" else _copies_break
    for _round in range(2):
        before = costs.snapshot()
        _studio_edit(store, edits)
        studio = costs.since(before)
        save = _settings_edit(tab, mode, store, edits)
        before = costs.snapshot()
        save()
        settings = costs.since(before)
        for path, spent in (("studio_edit", studio), ("settings_edit", settings)):
            if mutated:
                assert broken(path, spent), (path, spent)
            else:
                _assert_contract(path, spent)


@pytest.mark.parametrize("mutated", (False, "whole_pass", "section_copy"))
def test_a_studio_view_edit_pays_what_its_contract_allows(visualizers_tab, monkeypatch, one_more_whole_pass,
                                                            one_more_section_copy, mutated):
    from core.settings.framed_camera import spec_for_mode
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.settings.visualizer_preset_indices import VISUALIZER_MODE_IDS
    from ui.studio.settings_link import VisualizerSettingsStore
    mode = next(mode for mode in VISUALIZER_MODE_IDS if spec_for_mode(mode) is not None)
    tab = visualizers_tab(mode)
    store = VisualizerSettingsStore(tab, mode)
    camera = spec_for_mode(mode)
    key = camera.key("camera_fov")
    control = require_mode_settings(mode).control(key)
    low, high = camera.fov_range

    def lens_edit(fraction):
        values = dict(store.snapshot())
        values[key] = float(control.admit(low + (high - low) * fraction, values[key]))
        before = costs.snapshot() if costs is not None else None
        store.commit(values, frozenset((key,)))
        return None if before is None else costs.since(before)
    costs = None
    lens_edit(0.3)
    costs = cost_counters.install(monkeypatch, _floor(tab._settings))
    if mutated:
        (one_more_whole_pass if mutated == "whole_pass" else one_more_section_copy)()
    broken = _breaks if mutated == "whole_pass" else _copies_break
    for fraction in (0.45, 0.6):
        spent = lens_edit(fraction)
        if mutated:
            assert broken("studio_view_edit", spent), spent
        else:
            _assert_contract("studio_view_edit", spent, fraction)


_FROZEN = Path(__file__).resolve().parent / "fixtures" / "visualizer_frozen_settings"


def _frozen_profile(tmp_path: Path, mode: str) -> SettingsManager:
    """A temporary profile holding a frozen section as stored (old input) and its Custom entry, loaded once: the
    load that migrated it. What it returns is the profile every later load finds."""
    import json
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    frozen = json.loads((_FROZEN / f"{mode}.json").read_text(encoding="utf-8"))
    base, app = tmp_path / uuid.uuid4().hex, f"LoadMigration_{uuid.uuid4().hex}"
    seed = SettingsManager(organization="TestOrg", application=app, storage_base_dir=base)
    seed._settings.setValue("widgets", {**dict(seed._settings.value("widgets")), "spotify_visualizer": dict(frozen)})
    seed._settings.setValue(VISUALIZER_CUSTOM_STORAGE_KEY, {mode: dict(frozen)})
    seed._settings.sync(wait=True)
    return SettingsManager(organization="TestOrg", application=app, storage_base_dir=base)


@pytest.mark.parametrize("mutated", (False, True))
@pytest.mark.parametrize("mode", sorted(path.stem for path in _FROZEN.glob("*.json")))
def test_a_load_migration_on_a_current_profile_pays_what_its_contract_allows(tmp_path, monkeypatch, mode, mutated):
    from core.settings import visualizer_migrations
    manager = _frozen_profile(tmp_path, mode)
    writes = []
    original_set = JsonSettingsStore.setValue

    def counting_set(self, key, value):
        changed = original_set(self, key, value)
        if changed:
            writes.append(key)
        return changed
    monkeypatch.setattr(JsonSettingsStore, "setValue", counting_set)
    costs = cost_counters.install(monkeypatch, _floor(manager))
    if mutated:
        # The mutation control: a migration step that grew a whole normalisation of what it returns.
        migrate = visualizer_migrations.migrate_visualizer_section

        def grown(*args, **kwargs):
            result = migrate(*args, **kwargs)
            normalize_visualizer_section_mapping(dict(result), apply_preset_overlay=True)
            return result
        monkeypatch.setattr(visualizer_migrations, "migrate_visualizer_section", grown)
    before = costs.snapshot()
    manager._migrate_visualizer_inputs_before_defaults()
    spent = costs.since(before)
    assert not writes, f"a current profile's load migration wrote {writes}"
    if mutated:
        assert _breaks("load_migration_current", spent), spent
    else:
        _assert_contract("load_migration_current", spent, mode)
