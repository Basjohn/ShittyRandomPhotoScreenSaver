"""The Visualizer settings' hot paths pay what their cost contracts allow (Settings_Architecture.md,
proposal 10, counted per slice since proposal 4's step 3), and a widgets write pays only the slices it changed.

The cost contracts (``CONTRACTS``, below) name, per hot path, how many sections it may ask of the slice memo, how many
passes of the shared slice, of its own mode's slice and of any other mode's slice, settings-model builds, ``kwargs()``
copies and whole-section copies it may pay, counted (``tests/_settings_cost_counters.py``), never timed. They are the
counts step 3 reached (Performance.md, box "A preset or mode click pays for what it changes"): a path that pays more
fails here, and each contract has its controls (one more shared pass at the store write, one more pass of a slice the
path does not own, one more section copy; a slice memo that remembers nothing). A path made cheaper lowers its
contract.

A display move's Save writes the whole widgets map from the GUI thread at the fade's midpoint. Each write re-ran the
whole Visualizer section's normalisation (15-27 ms on a real profile) although the move changes only the widget's
route. The route keys are in the shared slice: the write pays one shared-slice pass, and every mode slice it holds is
the stored one (identity checks). The keys and values here come from the canonical owners, never from preset or
default values.
"""
from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import settings_manager as settings_manager_module
from core.settings import sliced_roots
from core.settings import visualizer_preset_indices as indices_module
from core.settings import visualizer_settings_snapshot as snapshot_module
from core.settings.json_store import JsonSettingsStore
from core.settings.models.visualizer import VISUALIZER_ROUTE_SETTINGS, visualizer_section_order
from core.settings.settings_manager import SettingsManager
from core.settings.sliced_roots import SHARED_SLICE, normalize_sliced_section, slice_members
from core.settings.stored_values import StoredValueReadOnly, freeze, same_stored_value, thaw
from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, VISUALIZER_SLICED_ROOT
from core.settings.visualizer_settings_snapshot import normalize_visualizer_section_mapping
from tests import _settings_cost_counters as cost_counters

# Values of every type a route key may be handed (each key's coercion decides what it stores).
_PROBE_VALUES = (True, False, 0, 1, 2, "1", "2", "ALL", "Custom", "", None)
_EVERY_SLICE = 1 + len(VISUALIZER_SLICED_ROOT.slice_ids)


def _manager(tmp_path: Path) -> SettingsManager:
    return SettingsManager(organization="TestOrg", application=f"TestApp_{uuid.uuid4().hex}",
                           storage_base_dir=tmp_path / uuid.uuid4().hex)


def _full(section):
    """The reference: every slice normalised alone, nothing remembered, joined in stored order."""
    joined = normalize_sliced_section(VISUALIZER_SLICED_ROOT, deepcopy(dict(section)), resolve_preset_indices=True)
    return {key: freeze(joined[key]) for key in visualizer_section_order()}


@pytest.fixture(autouse=True)
def _fresh_memo():
    """The slice memo is the process's: each test starts and ends with nothing remembered (a store's load seeds it)."""
    snapshot_module.forget_canonical_visualizer_sections()
    yield
    snapshot_module.forget_canonical_visualizer_sections()


@pytest.fixture
def passes(monkeypatch):
    """The slice passes run, by slice id."""
    counted: Counter = Counter()
    original = sliced_roots._slice_pass

    def counting(root, slice_id, *args, **kwargs):
        counted[slice_id] += 1
        return original(root, slice_id, *args, **kwargs)
    monkeypatch.setattr(sliced_roots, "_slice_pass", counting)
    return counted


def _other_route_value(key, current):
    from core.settings.models.visualizer import visualizer_route_value
    return next(value for value in _PROBE_VALUES
                if not same_stored_value(visualizer_route_value(key, value), current))


def _catalogue(monkeypatch, state):
    """The preset catalogue the store and the slice memo read: ``state()``."""
    monkeypatch.setattr(indices_module, "catalogue_state", state)


def test_a_route_value_of_any_type_is_stored_as_the_reference_normalises_it(tmp_path):
    manager = _manager(tmp_path)
    canonical = _full(manager.get_widgets_map()["spotify_visualizer"])
    assert VISUALIZER_ROUTE_SETTINGS and set(VISUALIZER_ROUTE_SETTINGS) <= set(canonical)
    for key in VISUALIZER_ROUTE_SETTINGS:
        for value in _PROBE_VALUES:
            incoming = dict(canonical)
            incoming[key] = value
            assert same_stored_value(normalize_visualizer_section_mapping(incoming), _full(incoming)), (key, value)


def test_a_route_only_widgets_write_pays_one_shared_pass(tmp_path, passes):
    """Before 1C.2 every widgets write normalised the whole section; R-212 derived a route write from the stored
    section; now the route's slice (the shared one) is the only slice that differs."""
    manager = _manager(tmp_path)
    for key in VISUALIZER_ROUTE_SETTINGS:
        widgets = manager.get_widgets_map()
        section = widgets["spotify_visualizer"]
        section[key] = _other_route_value(key, section[key])
        expected = _full(section)
        passes.clear()
        manager.set_widgets_map(widgets, emit_change=False)
        assert passes == Counter({SHARED_SLICE: 1}), key
        assert same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected), key


def test_the_first_route_write_after_load_pays_one_shared_pass(tmp_path, passes):
    """The load normalises the stored section once (a lifecycle cost: its canonical slices are remembered), so the
    session's first write (a display move's Save) pays the route's slice alone, even when the stored section was not
    yet canonical."""
    base = tmp_path / uuid.uuid4().hex
    application = f"TestApp_{uuid.uuid4().hex}"
    first = SettingsManager(organization="TestOrg", application=application, storage_base_dir=base)
    widgets = first.get_widgets_map()
    route = VISUALIZER_ROUTE_SETTINGS[0]
    # A stored section that is not canonical (as an older build's profile can be): one key it no longer stores.
    raw = dict(widgets["spotify_visualizer"])
    raw["a_retired_key_from_an_older_build"] = 1
    with first._lock:
        widgets_raw = dict(first._settings.value("widgets"))
        widgets_raw["spotify_visualizer"] = raw
        first._settings.setValue("widgets", widgets_raw)
    snapshot_module.forget_canonical_visualizer_sections()
    first._seed_visualizer_slice_memo()
    widgets = first.get_widgets_map()
    widgets["spotify_visualizer"][route] = _other_route_value(route, widgets["spotify_visualizer"][route])
    expected = _full(widgets["spotify_visualizer"])
    passes.clear()
    first.set_widgets_map(widgets, emit_change=False)
    assert passes == Counter({SHARED_SLICE: 1})
    stored = first.get_widgets_map()["spotify_visualizer"]
    assert "a_retired_key_from_an_older_build" not in stored
    assert same_stored_value(stored, expected)


def test_a_changed_preset_catalogue_pays_every_slice(tmp_path, passes, monkeypatch):
    manager = _manager(tmp_path)
    route = VISUALIZER_ROUTE_SETTINGS[0]
    current = indices_module.catalogue_state()
    _catalogue(monkeypatch, lambda: current + (("another",),))
    widgets = manager.get_widgets_map()
    widgets["spotify_visualizer"][route] = _other_route_value(route, widgets["spotify_visualizer"][route])
    passes.clear()
    manager.set_widgets_map(widgets, emit_change=False)
    assert sum(passes.values()) == _EVERY_SLICE and set(passes) == {SHARED_SLICE, *VISUALIZER_MODE_IDS}


def test_the_writer_never_changes_the_stored_values_it_shares(tmp_path):
    """The store hands the writer a shallow snapshot; a dotted key beside a stored mapping of the same section must
    be written into the writer's own container. Negative control: the pre-change writer added the dotted key to the
    store's own mapping (seen with the shallow snapshot and the old writer)."""
    store = JsonSettingsStore(storage_path=tmp_path / "settings_v2.json", profile="writer-probe")
    store.setValue("probe_section", {"kept": 1})
    store.setValue("probe_section.added", 2)
    assert store.flush(timeout=5.0)
    assert store.peek("probe_section") == {"kept": 1}


def _changed_mode_key(section):
    """A section with one of its mode's own numeric settings moved (so it is not the stored section)."""
    from core.settings.visualizer_mode_settings import Slider, require_mode_settings
    mode = section["mode"]
    control = next(control for control in require_mode_settings(mode).controls if isinstance(control, Slider))
    changed = dict(section)
    changed[control.key] = control.admit(control.low + 0.31 * (control.high - control.low), section[control.key])
    assert not same_stored_value(changed[control.key], section[control.key])
    return changed, mode


def test_a_prepared_merge_pays_its_changed_slice_once_and_hands_out_no_caller_owned_values(tmp_path, passes):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    section, mode = _changed_mode_key(widgets["spotify_visualizer"])
    passes.clear()
    prepared = manager.prepare_visualizer_section_for_write(section)
    assert passes == Counter({mode: 1})
    expected = deepcopy(prepared)
    widgets["spotify_visualizer"] = prepared
    passes.clear()
    manager.set_widgets_map(widgets, emit_change=False)
    assert not passes                                          # the write holds the prepared slices
    # A nested value of the returned section is read-only (proposal 3), and replacing it after writing cannot reach
    # the store or memo.
    nested = next(key for key, value in prepared.items() if isinstance(value, dict) and value)
    with pytest.raises(StoredValueReadOnly):
        prepared[nested].clear()
    prepared[nested] = {}
    assert same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected)
    widgets["spotify_visualizer"] = expected
    manager.set_widgets_map(widgets, emit_change=False)
    assert not passes


@pytest.mark.parametrize("mutation", ["nested", "number_type", "sequence_type", "added"])
def test_preparation_does_not_trust_mutated_or_retyped_caller_values(tmp_path, passes, mutation):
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
                   if type(value) is int and key not in VISUALIZER_ROUTE_SETTINGS)
        prepared[key] = float(prepared[key])
    elif mutation == "sequence_type":
        key = next(key for key, value in prepared.items() if isinstance(value, dict) and value)
        prepared[key] = tuple(prepared[key].items())
    else:
        key = "unadmitted_key"
        prepared[key] = True
    expected = _full(prepared)
    owner = VISUALIZER_SLICED_ROOT.slice_of_key(key) or SHARED_SLICE
    passes.clear()
    widgets["spotify_visualizer"] = prepared
    manager.set_widgets_map(widgets, emit_change=False)
    assert passes[owner] == 1                                  # the slice it changed is normalised again
    assert same_stored_value(manager.get_widgets_map()["spotify_visualizer"], expected)


@pytest.mark.parametrize("during", [False, True])
def test_a_catalogue_change_after_or_during_a_preparation_pays_every_slice_at_the_write(
        tmp_path, passes, monkeypatch, during):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    section, _mode = _changed_mode_key(widgets["spotify_visualizer"])
    catalogue = indices_module.catalogue_state()
    changed = catalogue + (("changed_for_test",),)
    state = [catalogue]
    reads = []

    def current():
        reads.append(1)
        if during and len(reads) == 2:                         # the preparation's pass ends under another catalogue
            state[0] = changed
        return state[0]
    _catalogue(monkeypatch, current)
    widgets["spotify_visualizer"] = manager.prepare_visualizer_section_for_write(section)
    state[0] = changed
    passes.clear()
    manager.set_widgets_map(widgets, emit_change=False)
    assert sum(passes.values()) == _EVERY_SLICE


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_a_catalogue_that_cannot_be_read_labels_nothing(tmp_path, passes, monkeypatch, fail_at):
    manager = _manager(tmp_path)
    widgets = manager.get_widgets_map()
    section, _mode = _changed_mode_key(widgets["spotify_visualizer"])
    catalogue = indices_module.catalogue_state()
    calls = []

    def state():
        calls.append(1)
        if len(calls) == fail_at:
            raise OSError("test catalogue unavailable")
        return catalogue
    _catalogue(monkeypatch, state)
    widgets["spotify_visualizer"] = manager.prepare_visualizer_section_for_write(section)
    manager.set_widgets_map(widgets, emit_change=False)
    assert same_stored_value(manager.get_widgets_map()["spotify_visualizer"], _full(section))
    memo = snapshot_module.visualizer_slice_memo()
    assert all(entry.token == catalogue for entries in memo._entries.values() for entry in entries)


# --- A runtime preset step (a middle-click) pays for the slices it changes, once (Performance.md, "A preset or mode
# click pays for what it changes"). The step resolves its section through the store's preparation and the
# completion's write holds the prepared slices; the stored result equals the old path's (normalise in the step, again
# in the completion, again in the store write) value for value and type for type. Fresh default stores only: no
# preset contents are named or pinned.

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
def test_a_runtime_preset_step_pays_its_changed_slices_once_from_click_to_stored_write(tmp_path, passes, mode):
    """The step's preset changes the selection (shared) and the mode's slice: no other slice is passed, and neither
    twice (the completion's unresolved pass and the store write hold the prepared slices). The mode's first step,
    which seeds its Custom snapshot, is run first."""
    manager = _manager(tmp_path)
    manager.set("widgets.spotify_visualizer.mode", mode)
    _step(manager, mode, through_store=True)
    for _step_number in range(3):
        passes.clear()
        _step(manager, mode, through_store=True)
        assert set(passes) <= {SHARED_SLICE, mode} and max(passes.values(), default=0) <= 1, passes


@pytest.mark.parametrize("mode", _steppable_modes())
def test_a_runtime_preset_step_through_the_store_stores_what_the_old_path_stored(tmp_path, mode):
    old_section, old_cache = _step(_manager(tmp_path), mode, through_store=False)
    new_section, new_cache = _step(_manager(tmp_path), mode, through_store=True)
    assert same_stored_value(new_section, old_section)
    assert same_stored_value(new_cache, old_cache)


@pytest.mark.parametrize("mode", _steppable_modes()[:1])
def test_a_catalogue_change_between_the_click_and_its_write_stores_what_the_old_path_stores(
        tmp_path, monkeypatch, mode):
    """The click resolves through the store; its completion runs after a visible transition. A catalogue that
    changed in between voids the remembered slices, and the write pays every slice again."""
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    from core.settings.visualizer_runtime_preset_cycle import resolve_next_visualizer_runtime_preset
    old_section, old_cache = _step(_manager(tmp_path), mode, through_store=False)
    manager = _manager(tmp_path)
    target = resolve_next_visualizer_runtime_preset(
        manager.get("widgets.spotify_visualizer"), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), mode=mode,
        direction=1, normalize_section=manager.prepare_visualizer_section_for_write)
    current = indices_module.catalogue_state()
    _catalogue(monkeypatch, lambda: current + (("another",),))
    manager.replace_visualizer_runtime_preset_state(target.visualizer_config, target.custom_presets)
    _catalogue(monkeypatch, lambda: current)
    assert same_stored_value(manager.get_widgets_map()["spotify_visualizer"], old_section)
    assert same_stored_value(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}), old_cache)


# --- Cost contracts (proposal 10) ---------------------------------------------------------------------------------
# Per hot path, what one operation may pay (``tests/_settings_cost_counters.py``): sections asked of the slice memo
# (the stable count), passes of the shared slice, of the path's own mode slice and of any other mode's slice,
# composite-model builds, their ``kwargs()`` copies, whole-section copies. Ceilings at the counts step 3 reached (19 Dec,
# fresh default stores, every steppable mode and both directions): a path that pays more fails; a path made cheaper
# lowers its line. No path copies a whole section since the store, the memos and the notices hold and hand out frozen
# values (proposal 3). Each path is run once before it is counted (its lazy imports and first-use caches are lifecycle
# costs). The click paths are the display manager's own (``_request_quick_*`` with the owner's completion), the
# preparation off the GUI thread excluded; a step that leaves or lands on Custom restores or captures the mode's Custom
# snapshot and has its own line.
CONTRACTS: dict[str, dict[str, int]] = {
    # A display move's Save: the route keys are the shared slice's, so the write pays that slice (R-212's key-local
    # derivation, deleted, paid comparisons; a shared pass is ~0.4 ms where the whole section was 7 ms and more).
    "route_write": dict(normalisations=1, shared_passes=1, own_passes=0, other_passes=0, model_builds=0,
                        model_kwargs=0, section_copies=0),
    # A middle-click preset step the worker prepared, onto or off Custom too: the completion's two sections asked of
    # the memo (its unresolved pass, the store write) hold the prepared slices (identity checks); the two ``kwargs()``
    # are the owner's logical and presentation values. No pass, no model build, no copy.
    "preset_step_prepared": dict(normalisations=2, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                                 model_kwargs=2, section_copies=0),
    # A mode's first prepared step on a profile with no Custom snapshot for it: the worker seeded the snapshot, and
    # the completion's check of it is a third section asked, answered from the memo.
    "preset_step_prepared_first": dict(normalisations=3, shared_passes=0, own_passes=0, other_passes=0,
                                       model_builds=0, model_kwargs=2, section_copies=0),
    # The same click with nothing prepared (the first click, a write since the preparation, Select Preset): the step
    # pays the mode's slice when its preset's values were not seen before, and builds the activation's model once.
    "preset_step_cold": dict(normalisations=5, shared_passes=0, own_passes=1, other_passes=0, model_builds=1,
                             model_kwargs=2, section_copies=0),
    # Onto Custom (Select Preset, or a step): the mode's Custom snapshot is restored into the section (its shared
    # slice is passed once: the restored Rainbow members change the mirrors).
    "preset_step_cold_onto_custom": dict(normalisations=6, shared_passes=1, own_passes=1, other_passes=0,
                                         model_builds=1, model_kwargs=2, section_copies=0),
    # Off Custom: the stored Custom snapshot is checked and the outgoing section captured as the new one.
    "preset_step_cold_off_custom": dict(normalisations=8, shared_passes=0, own_passes=0, other_passes=0,
                                        model_builds=1, model_kwargs=2, section_copies=0),
    # A double-click mode step with the next mode's activation prepared: the completion's write of ``mode`` holds the
    # shared slice the worker's activation normalised (it paid the whole section, 7 ms, before step 3).
    "mode_step_prepared": dict(normalisations=1, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                               model_kwargs=2, section_copies=0),
    # Nothing prepared: the activation's shared slice with the new mode (and, when its preset's overlay changes the
    # mode's Rainbow members, again for the mirrors), the mode's slice, and its model.
    "mode_step_cold": dict(normalisations=4, shared_passes=2, own_passes=1, other_passes=0, model_builds=1,
                           model_kwargs=2, section_copies=0),
    # A Studio body edit on Custom (``VisualizerSettingsStore.commit``): the tab's save, then the Studio's snapshot;
    # the edited mode's slice once.
    "studio_edit": dict(normalisations=2, shared_passes=0, own_passes=1, other_passes=0, model_builds=0,
                        model_kwargs=0, section_copies=0),
    # A Studio lens edit (view keys only): the view write, no section asked.
    "studio_view_edit": dict(normalisations=0, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                             model_kwargs=0, section_copies=0),
    # A Settings edit: the Visualizers tab's save of one changed control; the edited mode's slice once.
    "settings_edit": dict(normalisations=2, shared_passes=0, own_passes=1, other_passes=0, model_builds=0,
                          model_kwargs=0, section_copies=0),
    # Looking at another mode's page on the Visualizers tab: its values are read, nothing is written.
    "visualizer_page_look": dict(normalisations=0, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                                 model_kwargs=0, section_copies=0),
    # Settings closing on another mode's page: one write of ``mode``, which the shared slice holds.
    "visualizer_page_choice": dict(normalisations=1, shared_passes=1, own_passes=0, other_passes=0, model_builds=0,
                                   model_kwargs=0, section_copies=0),
    # A Style Override on the Themes page (a surface, an opacity, the border width: one leaf of ``widgets.global``), and
    # its Reset All Colours to Theme (one write of the map, however many widgets had colours of their own). The
    # Visualizer section beside them is the stored one, which the memo knows by identity.
    "style_override_edit": dict(normalisations=1, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                                model_kwargs=0, section_copies=0),
    # A tick, a slider let go or a new place on an ordinary widget's page, with every page of the tab visited: one leaf of
    # ``widgets`` (and with a place the map Reset reads), the Visualizer section beside it known by identity. It was four
    # copies of the whole section and a normalisation until 28 Dec.
    "widget_tick": dict(normalisations=1, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                        model_kwargs=0, section_copies=0),
    "widget_place": dict(normalisations=2, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                         model_kwargs=0, section_copies=0),
    # A layout slot's load up to its first fade: the key press (the slot laid over the stored root, one write) and the
    # reading of what it changed on screen. The slot holds the Visualizer's route, never a mode's own values: the one
    # section asked is remembered (a route not seen lately pays the shared slice, as a move's Save), and neither the
    # stored root nor a section beside those the slot writes is copied.
    "layout_slot_load": dict(normalisations=1, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                             model_kwargs=0, section_copies=0),
    # What Settings tells whoever prepares Visualizers ahead (``ui/settings_preparation.py``), at its opening, at another
    # mode's page and at every stored change of what it follows: single leaves are read, none is copied or normalised,
    # and nothing is written. What a preset click or a look at a page pays stays theirs.
    "preparation_order": dict(normalisations=0, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                              model_kwargs=0, section_copies=0),
    # "Prepare Visualizers Ahead" switched on the Visualizers' page: a leaf of ``ui``, which no Visualizer section is
    # beside, and what follows from it.
    "prepare_ahead_switch": dict(normalisations=0, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                                 model_kwargs=0, section_copies=0),
    # Every load's Visualizer migration (proposal 5), saver launches included, on a profile already current: it reads
    # the stored section and Custom cache without copying them, migrates nothing and writes nothing (the Custom
    # entry's own copy is under the floor). Measured on the frozen profiles: about 1 ms of a 12 ms load (evidence
    # settings/migrations_at_load/20261219_load_migration_cost).
    "load_migration_current": dict(normalisations=0, shared_passes=0, own_passes=0, other_passes=0, model_builds=0,
                                   model_kwargs=0, section_copies=0),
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
            if _visualizer_write(key, value):
                copy.deepcopy(value["spotify_visualizer"])
            return original(self, key, value)
        monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    return install


def _breaks(path: str, spent: dict[str, int], kinds) -> bool:
    return any(item.split()[0] in kinds for item in _over_contract(path, spent))


def _visualizer_write(key, value):
    return key == "widgets" and isinstance(value, Mapping) and isinstance(value.get("spotify_visualizer"), Mapping)


@pytest.fixture
def one_more_pass(monkeypatch):
    """The pass controls: every ``widgets`` store write pays one more pass of the shared slice (``"shared"``), as a
    path that re-normalised its section at the store would, or of a mode's slice the write is not for (``"other"``:
    neither the stored mode nor the written one, nor one of ``own``, the page's), as a path that normalised every slice
    would."""
    def install(which, own=()):
        original = JsonSettingsStore.setValue

        def setValue(self, key, value):
            if _visualizer_write(key, value):
                section = value["spotify_visualizer"]
                members = slice_members(VISUALIZER_SLICED_ROOT, section)
                shared = snapshot_module.canonical_visualizer_slices(section, only=())[SHARED_SLICE]
                if which == "shared":
                    sliced_roots._slice_pass(VISUALIZER_SLICED_ROOT, SHARED_SLICE, members[SHARED_SLICE], members)
                else:
                    stored = (self.peek("widgets") or {}).get("spotify_visualizer") or {}
                    other = next(mode for mode in VISUALIZER_MODE_IDS
                                 if mode not in (section.get("mode"), stored.get("mode"), *own))
                    sliced_roots._slice_pass(VISUALIZER_SLICED_ROOT, other, members[other], shared)
            return original(self, key, value)
        monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    return install


@pytest.fixture
def memo_off(monkeypatch):
    """The memo control: the slice memo remembers nothing (every section asked pays every slice it gives)."""
    def install():
        monkeypatch.setattr(sliced_roots.SliceMemo, "_candidates", lambda self, slice_id, token, options: [])
    return install


def _control(control, one_more_pass, one_more_section_copy, memo_off, own=()):
    """Install ``control``; returns the kinds its break shows in. ``own``: the page's mode, when another is chosen."""
    if control == "shared_pass":
        one_more_pass("shared")
        return ("shared_passes",)
    if control == "other_pass":
        one_more_pass("other", own)
        return ("other_passes",)
    if control == "section_copy":
        one_more_section_copy()
        return ("section_copies",)
    memo_off()
    return ("shared_passes", "own_passes", "other_passes")


_CONTROLS = ("shared_pass", "other_pass", "section_copy", "memo_off")


def _default_activation():
    from core.settings.defaults import get_default_settings
    return get_default_settings("Screensaver")["widgets"]["spotify_visualizer"].get("mode_activation")


class _ClickOwner:
    """The admitted owner's request seam: records each preset or mode request; ``complete`` finishes the latest."""

    def __init__(self, mode: str) -> None:
        from tests._display_manager_doubles import visualizer_owner_double
        self.requests: list[dict] = []
        self.controller = SimpleNamespace(mode_id=mode, settings_model=SimpleNamespace(
            mode_activation=_default_activation()))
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
    for part, name in ((saver.context_menus, "refresh_all"), (saver.visualizer_edit_frame, "refresh"),
                       (saver.visualizer_change, "_tell_takeover"),
                       (saver.visualizer_view, "publish_admission")):
        setattr(part, name, lambda *_args, **_kwargs: None)
    return saver, owner, compute


def _preset_click(store, saver, owner, compute, mode, direction, costs, *, prepared: bool, index: int | None = None):
    """One display-manager preset click (a step in ``direction``, or Select Preset ``index``) and its completion,
    counted; returns (contract path, spent)."""
    from core.settings.visualizer_presets import get_active_preset_index, get_custom_preset_index
    compute.run()
    if prepared:
        saver.visualizer_next_steps.prepare()
        compute.run()
    else:
        settings_manager_module._VISUALIZER_PREPARED_STEPS.pop(store._settings, None)
    source = get_active_preset_index(store, mode)
    before = costs.snapshot()
    assert saver.visualizer_change.request_preset(direction, index=index) is True
    owner.complete()
    spent = costs.since(before, own=(mode,))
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


def test_a_first_prepared_step_with_the_memo_off_breaks_its_contract(tmp_path, monkeypatch, qt_app, memo_off):
    """The control: the completion finds the seeded snapshot's slices in the memo; without it they are passed again."""
    memo_off()
    path, spent = _first_prepared_step(tmp_path, monkeypatch, _steppable_modes()[0])
    assert _breaks(path, spent, ("shared_passes", "own_passes")), spent


@pytest.mark.parametrize("control", _CONTROLS)
def test_a_preset_click_with_a_control_breaks_its_contract(tmp_path, monkeypatch, qt_app, one_more_pass,
                                                          one_more_section_copy, memo_off, control):
    mode = _steppable_modes()[0]
    store, saver, owner, compute, costs = _warm_store(tmp_path, monkeypatch, mode)
    kinds = _control(control, one_more_pass, one_more_section_copy, memo_off)
    broken: dict[str, bool] = {}
    for path, spent in _preset_clicks(store, saver, owner, compute, mode, costs):
        broken[path] = broken.get(path, False) or _breaks(path, spent, kinds)
    assert {"preset_step_prepared", "preset_step_cold_onto_custom", "preset_step_cold_off_custom"} <= set(broken)
    assert all(broken.values()), broken


def _mode_pairs():
    """(mode, next mode) pairs the double-click cycle makes on a fresh default store and this run can draw."""
    from core.settings.visualizer_mode_registry import mode_unmet_reason, resolve_effective_enabled_modes
    from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id
    enabled = resolve_effective_enabled_modes(_default_activation())
    pairs = []
    for mode in _steppable_modes():
        # As the saver's preparation picks it: the cycle passes over the modes a fresh store has off.
        target = next_visualizer_mode_id(mode, _default_activation())
        if target != mode and {mode, target} <= set(enabled) and not mode_unmet_reason(target):
            pairs.append((mode, target))
    return pairs


def _mode_click(store, saver, owner, compute, target, costs, *, prepared: bool):
    compute.run()
    if prepared:
        saver.visualizer_next_steps.prepare()
        compute.run()
    else:
        settings_manager_module._VISUALIZER_ACTIVATION_MEMOS.pop(store._settings, None)
    before = costs.snapshot()
    assert saver.visualizer_change.request_mode(target) is True
    owner.complete()
    spent = costs.since(before, own=(target,))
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


@pytest.mark.parametrize("control", _CONTROLS)
@pytest.mark.parametrize("prepared", (True, False))
def test_a_mode_click_with_a_control_breaks_its_contract(tmp_path, monkeypatch, qt_app, one_more_pass,
                                                        one_more_section_copy, memo_off, control, prepared):
    """The clicks of the contract test, a control installed: some click of the path breaks its contract (a ceiling
    is the most a click of the path pays, so a control shows on the click that pays it)."""
    costs = None
    broken = []
    for mode, target in _mode_pairs():
        store = _manager(tmp_path)
        store.set("widgets.spotify_visualizer.mode", mode)
        saver, owner, compute = _saver(store, mode)
        if costs is None:
            _mode_click(store, saver, owner, compute, target, cost_counters.Costs(floor=1), prepared=prepared)
            costs = cost_counters.install(monkeypatch, _floor(store))
            kinds = _control(control, one_more_pass, one_more_section_copy, memo_off)
            continue
        path, spent = _mode_click(store, saver, owner, compute, target, costs, prepared=prepared)
        broken.append(_breaks(path, spent, kinds))
    assert broken and any(broken), broken


def _route_write(manager, key) -> None:
    """A display move's Save: the root read without copying, the route changed, the silent write and its sync."""
    widgets = manager.get_widgets_map_to_write()
    section = widgets["spotify_visualizer"]
    section[key] = _other_route_value(key, section[key])
    manager.set_widgets_map(widgets, emit_change=False)
    manager.save()


@pytest.mark.parametrize("control", (None, *_CONTROLS))
def test_a_route_write_pays_what_its_contract_allows(tmp_path, monkeypatch, one_more_pass, one_more_section_copy,
                                                     memo_off, control):
    manager = _manager(tmp_path)
    _route_write(manager, VISUALIZER_ROUTE_SETTINGS[0])
    costs = cost_counters.install(monkeypatch, _floor(manager))
    kinds = _control(control, one_more_pass, one_more_section_copy, memo_off) if control else ()
    # The first key last: each write is a route the store has not held before (flipping the first key back first
    # would be the loaded section again, remembered).
    for key in (*VISUALIZER_ROUTE_SETTINGS[1:], VISUALIZER_ROUTE_SETTINGS[0]):
        before = costs.snapshot()
        _route_write(manager, key)
        spent = costs.since(before)
        if control:
            assert _breaks("route_write", spent, kinds), spent
        else:
            _assert_contract("route_write", spent, key)


@pytest.mark.parametrize("kind", ("model_builds", "model_kwargs", "section_copies"))
def test_a_route_write_with_one_more_model_kwargs_or_copy_breaks_its_contract(tmp_path, monkeypatch, kind):
    """The controls for the counts beside the passes: the store write builds one more composite settings model,
    takes one more ``kwargs()`` copy or copies the whole section once more."""
    import copy
    from core.settings.models.visualizer import VisualizerSettings
    manager = _manager(tmp_path)
    _route_write(manager, VISUALIZER_ROUTE_SETTINGS[0])
    model = VisualizerSettings.from_mapping(manager.get("widgets")["spotify_visualizer"])
    costs = cost_counters.install(monkeypatch, _floor(manager))
    original = JsonSettingsStore.setValue
    built = {mode: model.mode_model(mode) for mode in model.modes}
    extra = {"model_builds": lambda section: VisualizerSettings(model.shared, built),
             "model_kwargs": lambda section: model.kwargs(),
             "section_copies": lambda section: copy.deepcopy(section)}[kind]

    def setValue(self, key, value):
        if _visualizer_write(key, value):
            extra(value["spotify_visualizer"])
        return original(self, key, value)
    monkeypatch.setattr(JsonSettingsStore, "setValue", setValue)
    before = costs.snapshot()
    _route_write(manager, VISUALIZER_ROUTE_SETTINGS[0])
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

    def build(mode, chosen=None):
        """The tab on ``mode``'s page, with ``chosen`` (``mode`` when not given) the Visualizer the saver shows."""
        manager = _manager(tmp_path)
        manager.set("widgets", {"spotify_visualizer": {
            "enabled": True, "mode": chosen or mode,
            "mode_activation": build_visualizer_mode_activation([mode, *([chosen] if chosen else ())]),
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


@pytest.mark.parametrize("another_is_chosen", (False, True))
@pytest.mark.parametrize("control", (None, *_CONTROLS))
def test_a_studio_or_settings_edit_pays_what_its_contract_allows(visualizers_tab, monkeypatch, one_more_pass,
                                                                   one_more_section_copy, memo_off, control,
                                                                   another_is_chosen):
    """An edit of a page costs the same whichever Visualizer the saver shows."""
    from ui.studio.settings_link import VisualizerSettingsStore
    mode, chosen = _steppable_modes()[:2]
    tab = visualizers_tab(mode, chosen if another_is_chosen else None)
    store = VisualizerSettingsStore(tab, mode)
    edits = _SliderEdits(mode)
    _studio_edit(store, edits)
    _settings_edit(tab, mode, store, edits)()
    costs = cost_counters.install(monkeypatch, _floor(tab._settings))
    kinds = _control(control, one_more_pass, one_more_section_copy, memo_off, own=(mode,)) if control else ()
    broken: dict[str, bool] = {}
    for _round in range(2):
        before = costs.snapshot()
        _studio_edit(store, edits)
        studio = costs.since(before, own=(mode,))
        save = _settings_edit(tab, mode, store, edits)
        before = costs.snapshot()
        save()
        settings = costs.since(before, own=(mode,))
        for path, spent in (("studio_edit", studio), ("settings_edit", settings)):
            if control:
                broken[path] = broken.get(path, False) or _breaks(path, spent, kinds)
            else:
                _assert_contract(path, spent)
    assert not control or (set(broken) == {"studio_edit", "settings_edit"} and all(broken.values())), broken


@pytest.mark.parametrize("control", (None, "saved_at_the_click", *_CONTROLS))
def test_a_look_at_a_page_and_its_choice_at_the_close_pay_what_their_contracts_allow(
        visualizers_tab, monkeypatch, one_more_pass, one_more_section_copy, memo_off, control):
    """The look writes nothing, so the controls at the store's write cannot reach it: its control is the save that stood
    at the end of a pill's click until 26 December (and the memo's, for what the page reads)."""
    mode, chosen = _steppable_modes()[:2]
    tab = visualizers_tab(mode, chosen)
    tab._select_mode_page(chosen)                           # both bodies stand: a look builds nothing
    costs = cost_counters.install(monkeypatch, _floor(tab._settings))
    if control == "saved_at_the_click":
        select = tab._select_mode_page
        monkeypatch.setattr(tab, "_select_mode_page", lambda target: (select(target), tab._save_settings_now()))
        kinds = ("normalisations",)
    else:
        kinds = _control(control, one_more_pass, one_more_section_copy, memo_off) if control else ()
    before = costs.snapshot()
    tab._select_mode_page(mode)
    look = costs.since(before, own=(mode,))
    before = costs.snapshot()
    assert tab.choose_shown_visualizer()
    choice = costs.since(before, own=(mode,))
    if control == "saved_at_the_click":
        assert _breaks("visualizer_page_look", look, kinds), look
    elif control:
        assert _breaks("visualizer_page_choice", choice, kinds), choice
    else:
        _assert_contract("visualizer_page_look", look)
        _assert_contract("visualizer_page_choice", choice)


@pytest.mark.parametrize("control", (None, "asks_the_memo", "copies_the_section"))
def test_what_settings_tells_whoever_prepares_ahead_pays_what_its_contracts_allow(
        visualizers_tab, app_shared_thread_manager, qtbot, monkeypatch, control):
    """Neither path writes a Visualizer section, so the controls at the store's write cannot reach them: theirs sit where
    the order is read."""
    from tests.test_settings_preparation import _Ahead, _Dialog, _Power
    from ui.settings_preparation import SettingsPreparation
    mode, chosen = _steppable_modes()[:2]
    tab = visualizers_tab(mode, chosen)
    settings, dialog, ahead = tab._settings, _Dialog(), _Ahead()
    preparation = SettingsPreparation(dialog, settings, ahead=ahead, power=lambda _parent: _Power())
    try:
        preparation.begin()
        qtbot.waitUntil(lambda: len(ahead.orders) == 1)
        preparation.show_mode(mode)
        qtbot.waitUntil(lambda: len(ahead.orders) == 2)
        costs = cost_counters.install(monkeypatch, _floor(settings))
        if control:
            now = preparation._now

            def dearer():
                section = settings.get("widgets.spotify_visualizer")
                (settings.prepare_visualizer_section_for_write if control == "asks_the_memo" else deepcopy)(section)
                return now()
            monkeypatch.setattr(preparation, "_now", dearer)
        spent = {}
        before = costs.snapshot()
        preparation.show_mode(chosen)
        qtbot.waitUntil(lambda: len(ahead.orders) == 3)
        spent["preparation_order"] = costs.since(before, own=(mode, chosen))
        before = costs.snapshot()
        tab.prepare_ahead_checkbox.setChecked(False)
        assert ahead.orders[-1] is None
        tab.prepare_ahead_checkbox.setChecked(True)
        qtbot.waitUntil(lambda: ahead.orders[-1] is not None)
        spent["prepare_ahead_switch"] = costs.since(before, own=(mode, chosen))
        for path, paid in spent.items():
            if control:
                assert _breaks(path, paid, ("normalisations" if control == "asks_the_memo" else "section_copies",)), paid
            else:
                _assert_contract(path, paid)
    finally:
        dialog.done(0)
        dialog.deleteLater()


@pytest.mark.parametrize("mutation", (None, "shared_pass", "other_pass", "section_copy"))
def test_a_studio_view_edit_pays_what_its_contract_allows(visualizers_tab, monkeypatch, one_more_pass,
                                                            one_more_section_copy, memo_off, mutation):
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
        return None if before is None else costs.since(before, own=(mode,))
    costs = None
    lens_edit(0.3)
    costs = cost_counters.install(monkeypatch, _floor(tab._settings))
    kinds = _control(mutation, one_more_pass, one_more_section_copy, memo_off) if mutation else ()
    for fraction in (0.45, 0.6):
        spent = lens_edit(fraction)
        if mutation:
            assert _breaks("studio_view_edit", spent, kinds), spent
        else:
            _assert_contract("studio_view_edit", spent, fraction)


@pytest.mark.parametrize("control", (None, "shared_pass", "other_pass", "section_copy"))
def test_a_style_override_pays_what_its_contract_allows(tmp_path, monkeypatch, qt_app, one_more_pass,
                                                        one_more_section_copy, memo_off, control):
    from ui.tabs.style_overrides import StyleOverrides, reset_widget_colours
    manager = _manager(tmp_path)
    page = StyleOverrides(manager)

    def surface():
        combo = page.materials["header_surface_mode"]
        combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())

    def opacity():
        slider = page.opacities["widget"]
        slider.setValue(slider.value() + (5 if slider.value() < 50 else -5))

    def width():
        spin = page.border_width_spin
        spin.setValue(spin.value() + (1 if spin.value() < spin.maximum() else -1))

    def own_colours():
        manager.set_many({f"widgets.{name}.color": [1, 2, 3, 255] for name in ("clock", "weather", "media")})

    def reset():
        assert len(reset_widget_colours(manager)) == 3

    edits = (surface, opacity, width, reset)
    try:
        own_colours()
        for edit in edits:
            edit()
        own_colours()
        costs = cost_counters.install(monkeypatch, _floor(manager))
        kinds = _control(control, one_more_pass, one_more_section_copy, memo_off) if control else ()
        for edit in edits:
            before = costs.snapshot()
            edit()
            spent = costs.since(before)
            if control:
                assert _breaks("style_override_edit", spent, kinds), (edit.__name__, spent)
            else:
                _assert_contract("style_override_edit", spent, edit.__name__)
    finally:
        page.deleteLater()


@pytest.mark.parametrize("control", (None, "shared_pass", "other_pass", "section_copy"))
def test_a_widgets_page_pays_what_its_contracts_allow(tmp_path, monkeypatch, qt_app, one_more_pass, one_more_section_copy,
                                                      memo_off, control):
    from ui.tabs.widgets_tab import WidgetsTab
    manager = _manager(tmp_path)
    tab = WidgetsTab(manager)

    def tick():
        tab.weather_show_forecast.setChecked(not tab.weather_show_forecast.isChecked())
        tab.flush_pending_changes()

    def slider():
        tab.weather_bg_opacity.setValue(40 if tab.weather_bg_opacity.value() != 40 else 50)
        tab.flush_pending_changes()

    def place():
        combo = tab.weather_position
        combo.setCurrentText("Top Left" if combo.currentText() != "Top Left" else "Top Right")
        tab.flush_pending_changes()

    def spec_tick():                                        # Media's page is made from a declaration, Weather's by hand
        tab.media_show_album.setChecked(not tab.media_show_album.isChecked())
        tab.flush_pending_changes()

    def spec_slider():
        tab.media_bg_opacity.setValue(40 if tab.media_bg_opacity.value() != 40 else 50)
        tab.flush_pending_changes()

    def spec_place():
        combo = tab.media_position
        combo.setCurrentText("Top Left" if combo.currentText() != "Top Left" else "Top Right")
        tab.flush_pending_changes()

    edits = ((tick, "widget_tick"), (slider, "widget_tick"), (place, "widget_place"),
             (spec_tick, "widget_tick"), (spec_slider, "widget_tick"), (spec_place, "widget_place"))
    try:
        for edit, _path in edits:
            edit()
        costs = cost_counters.install(monkeypatch, _floor(manager))
        kinds = _control(control, one_more_pass, one_more_section_copy, memo_off) if control else ()
        for edit, path in edits:
            before = costs.snapshot()
            edit()
            spent = costs.since(before)
            if control:
                assert _breaks(path, spent, kinds), (edit.__name__, spent)
            else:
                _assert_contract(path, spent, edit.__name__)
    finally:
        tab.deleteLater()


def _slot_loads(tmp_path):
    """A display manager over a store with two slots that differ in places, in what is on and in the Visualizer's route;
    ``load(slot)`` is the key press and the reading of what it changed (``engine.layout_load.plan_layout_load``)."""
    from engine.layout_load import plan_layout_load
    from tests._display_manager_doubles import bare_display_manager
    store = _manager(tmp_path)
    asked = []
    saver = bare_display_manager(
        settings_manager=store, _runtime_generation=1, _instance_identity="slots",
        _quick_custom_layout_owner=SimpleNamespace(is_direct=False, is_active=False, take_stored_before_write=lambda: None))
    saver.custom_layout_reload_requested.connect(lambda kind, *_rest: asked.append(kind))
    assert saver.layout_slots.save("1")
    route = store.get_widgets_map()["spotify_visualizer"]
    store.set_many({"widgets.media.position": "Bottom Left", "widgets.clock.enabled": False,
                    "widgets.spotify_visualizer.monitor": _other_route_value("monitor", route["monitor"])})
    assert saver.layout_slots.save("2")

    def load(slot):
        assert saver.layout_slots.load(slot) and asked.pop() == "slot_load"
        plan, refusal = plan_layout_load(saver)
        saver.layout_shown = None
        return plan, refusal
    return store, load


@pytest.mark.parametrize("control", (None, "shared_pass", "other_pass", "section_copy", "whole_root_copy"))
def test_a_layout_slots_load_pays_what_its_contract_allows(tmp_path, monkeypatch, qt_app, one_more_pass,
                                                           one_more_section_copy, memo_off, control):
    store, load = _slot_loads(tmp_path)
    for slot in ("1", "2"):
        plan, refusal = load(slot)
        assert plan is not None and refusal == ""
    costs = cost_counters.install(monkeypatch, _floor(store))
    if control == "whole_root_copy":                    # as the load read its map before: a copy of the stored root
        monkeypatch.setattr(SettingsManager, "peek_store_key", lambda self, key: self.get_widgets_map())
        kinds = ("section_copies",)
    else:
        kinds = _control(control, one_more_pass, one_more_section_copy, memo_off) if control else ()
    for slot in ("1", "2"):
        before = costs.snapshot()
        load(slot)
        spent = costs.since(before)
        if control:
            assert _breaks("layout_slot_load", spent, kinds), (slot, spent)
        else:
            _assert_contract("layout_slot_load", spent, slot)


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
        assert _breaks("load_migration_current", spent, ("normalisations",)), spent
    else:
        _assert_contract("load_migration_current", spent, mode)
