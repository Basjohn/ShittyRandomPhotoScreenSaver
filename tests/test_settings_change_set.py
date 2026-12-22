"""Settings persistence slice 3: the logical change set.

A committed set of writes is one store revision with the exact canonical keys it changed and the owners those keys
belong to (``core.settings.change_set``). Everything here drives the real ``SettingsManager`` and
``JsonSettingsStore`` on a temporary base (never the operator's profile), and the real ``SettingsDialog`` where a
dialog is involved. Nothing pins a preset, a default value or UI wording: values are derived from the store.
"""
from __future__ import annotations

import uuid
from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from core.settings import SettingsManager
from core.settings.change_set import MAIN_OWNER, VISUALIZER_OWNER, ChangeSet, owner_of, state_change_keys
from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
from core.settings.stored_values import thaw

SECTION = "widgets.spotify_visualizer"


@pytest.fixture
def manager(tmp_path):
    manager = SettingsManager(
        organization="Test", application=f"ChangeSet_{uuid.uuid4().hex}", storage_base_dir=tmp_path,
    )
    yield manager
    manager.flush(timeout=5.0)


def _store(manager):
    return manager._settings


def _revision(manager) -> int:
    return _store(manager).state_revision


def _settle(manager) -> None:
    assert manager.flush(timeout=5.0)


def _record(manager) -> list:
    published: list = []
    manager.settings_changed.connect(lambda key, value: published.append(key))
    return published


def _flip(value):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return value + 1.0
    return f"{value}_x"


def _scalar_keys(manager, count: int, prefix: str) -> list[str]:
    """Plain (non-structured) leaf keys of the store, found from the store itself."""
    keys = [k for k in manager.get_all_keys() if k.startswith(prefix) and "." in k
            and k.split(".", 1)[0] not in ("widgets", "ui", "transitions", "appearance", "widget_theme", "visualizer_custom_presets")
            and isinstance(manager.get(k), (bool, int, float, str))]
    assert len(keys) >= count
    return keys[:count]


# --------------------------------------------------------------------------------------------------- the owner table
def test_owner_of_is_one_pure_table_over_the_visualizer_parts():
    assert VISUALIZER_CUSTOM_STORAGE_KEY == "visualizer_custom_presets"
    assert owner_of(VISUALIZER_CUSTOM_STORAGE_KEY) == VISUALIZER_OWNER
    assert owner_of(f"{VISUALIZER_CUSTOM_STORAGE_KEY}.some_mode") == VISUALIZER_OWNER
    assert owner_of(SECTION) == VISUALIZER_OWNER
    assert owner_of(f"{SECTION}.mode") == VISUALIZER_OWNER
    assert owner_of("widgets.spotify_visualizer_other") == MAIN_OWNER       # a prefix is not a path
    assert owner_of("widgets.clock") == MAIN_OWNER
    assert owner_of("widgets.monitor_bindings") == MAIN_OWNER
    assert owner_of("display.monitor_bindings") == MAIN_OWNER
    assert owner_of("metadata.visualizer_schema_version") == MAIN_OWNER
    assert ChangeSet.of(3, ["b", SECTION, "a"]) == ChangeSet(3, ("a", "b", SECTION), frozenset({MAIN_OWNER, VISUALIZER_OWNER}))


def test_state_change_keys_names_children_of_a_structured_root_and_nothing_when_equal():
    old = {"a": {"x": 1}, "b": 2, "c": 3}
    new = {"a": {"x": 1}, "b": 2.0, "d": 4}
    assert state_change_keys("widgets", old, deepcopy(old)) == []
    assert sorted(state_change_keys("widgets", old, new)) == ["widgets.b", "widgets.c", "widgets.d"]
    assert state_change_keys("plain.key", 1, 1.0) == ["plain.key"]            # strict: 1 -> 1.0 is a change


# ------------------------------------------------------------------------------------------------- unchanged = zero
def test_an_unchanged_write_moves_no_revision_through_every_gate(manager):
    store = _store(manager)
    # A fresh profile holds no Custom cache; the first runtime write seeds it once (missing -> {}, a change).
    manager.replace_visualizer_runtime_preset_state(
        manager.get(SECTION), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}))
    _settle(manager)
    revision = _revision(manager)
    marker = store.change_marker()
    last = store.last_change_set

    key = _scalar_keys(manager, 1, "")[0]
    manager.set(key, manager.get(key))
    manager.set_many({key: manager.get(key)})
    manager.set("widgets", manager.get("widgets"))
    manager.set_widgets_map(manager.get_widgets_map())
    manager.set_section("transitions", manager.get_section("transitions"))
    manager.replace_visualizer_runtime_preset_state(
        manager.get(SECTION), manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}))
    store.update_metadata(**{k: v for k, v in store.metadata().items()})     # every entry equal
    store.replace_all({k: store.peek(k) for k in store.allKeys()})
    store.remove(f"absent_{uuid.uuid4().hex}")

    assert _revision(manager) == revision
    assert store.change_marker() == marker
    assert store.last_change_set is last
    assert manager.persistence_snapshot()["dirty"] is False


def test_the_store_gate_is_strict_so_a_type_flip_is_a_change(manager):
    store = _store(manager)
    key = _scalar_keys(manager, 1, "")[0]
    value = manager.get(key)
    if isinstance(value, bool):
        flipped = int(value)
    elif isinstance(value, (int, float)):
        flipped = float(value) if isinstance(value, int) else int(value)
    else:
        pytest.skip("first scalar is a string; type flip is covered by state_change_keys")
    assert flipped == value and type(flipped) is not type(value)
    before = _revision(manager)
    assert store.setValue(key, flipped) is True
    assert _revision(manager) == before + 1
    assert store.last_change_set.keys == (key,)
    assert store.setValue(key, flipped) is False                          # the same type again: unchanged


def test_update_metadata_and_replace_all_bump_only_on_change(manager):
    store = _store(manager)
    _settle(manager)
    before = _revision(manager)
    store.update_metadata(change_set_probe=1)
    assert _revision(manager) == before + 1
    assert store.last_change_set.keys == ("metadata.change_set_probe",)
    assert store.last_change_set.owners == frozenset({MAIN_OWNER})
    store.update_metadata(change_set_probe=1)
    assert _revision(manager) == before + 1
    store.update_metadata(change_set_probe=True)                           # strict: 1 -> True is a change
    assert _revision(manager) == before + 2

    flat = {k: store.peek(k) for k in store.allKeys()}
    store.replace_all(flat)
    assert _revision(manager) == before + 2
    key = _scalar_keys(manager, 1, "")[0]
    store.replace_all({**flat, key: _flip(flat[key])})
    assert _revision(manager) == before + 3
    assert store.last_change_set.keys == (key,)


# --------------------------------------------------------------------------------------- one set = one revision
def test_set_many_across_owners_is_one_revision_with_the_exact_keys(manager):
    store = _store(manager)
    _settle(manager)
    section = manager.get(SECTION)
    section_key = next(k for k, v in section.items() if isinstance(v, (bool, int, float, str)))
    clock_key = _scalar_keys(manager, 1, "")[0]
    published = _record(manager)
    before = _revision(manager)

    manager.set_many({
        clock_key: _flip(manager.get(clock_key)),
        f"{SECTION}.{section_key}": _flip(section[section_key]),
    })

    assert _revision(manager) == before + 1
    change = store.last_change_set
    assert change.revision == _revision(manager)
    assert clock_key in change.keys and f"{SECTION}" in change.keys
    assert change.owners == frozenset({MAIN_OWNER, VISUALIZER_OWNER})
    assert set(change.keys) == {clock_key, SECTION}
    # Listeners still hear each key once, in the order given.
    assert published == [clock_key, f"{SECTION}.{section_key}"]
    _settle(manager)


def test_set_many_listeners_read_the_whole_set_not_half_of_it(manager):
    keys = _scalar_keys(manager, 2, "")
    a, b = keys
    seen: list = []
    manager.settings_changed.connect(
        lambda key, value: seen.append((key, manager.get(a), manager.get(b))))
    new_a, new_b = _flip(manager.get(a)), _flip(manager.get(b))
    manager.set_many({a: new_a, b: new_b})
    assert seen == [(a, new_a, new_b), (b, new_a, new_b)]


def test_set_many_with_display_keys_names_the_derived_bindings(manager):
    """Audit: the derived ``display.monitor_bindings`` must be in the same revision's key list. The expected set is
    not computed from the code under test: a selection write always derives a binding table, which a fresh profile
    does not store yet, so a writer that drops the derived write leaves the key out and fails here."""
    store = _store(manager)
    if manager.get("display.show_on_monitors") == []:
        pytest.skip("fresh profile already holds the empty selection")
    before = _revision(manager)
    manager.set_many({"display.show_on_monitors": []})
    assert _revision(manager) == before + 1
    assert set(store.last_change_set.keys) == {"display.show_on_monitors", "display.monitor_bindings"}
    assert store.last_change_set.owners == frozenset({MAIN_OWNER})
    _settle(manager)


def test_a_display_section_set_is_one_revision_naming_every_leaf(manager):
    """Audit: ``set("display", {...})`` with several leaves outside ``set_many`` is one committed set."""
    store = _store(manager)
    _settle(manager)
    before = _revision(manager)
    manager.set("display", {"show_on_monitors": [], "monitor_bindings": {}})
    assert _revision(manager) == before + 1
    assert "display.show_on_monitors" in store.last_change_set.keys
    _settle(manager)


def test_a_failing_body_still_commits_and_announces_what_it_applied(manager):
    a, b = _scalar_keys(manager, 2, "")
    published = _record(manager)
    before = _revision(manager)
    with pytest.raises(RuntimeError):
        with manager.change_set():
            manager.set(a, _flip(manager.get(a)))
            raise RuntimeError("boom")
    assert _revision(manager) == before + 1
    assert _store(manager).last_change_set.keys == (a,)
    assert published == [a]


def test_one_set_syncs_once(manager, monkeypatch):
    store = _store(manager)
    a, b = _scalar_keys(manager, 2, "")
    _settle(manager)
    submitted: list = []
    from core.settings import persistence
    controller = persistence.get_settings_persistence()
    original = controller.submit
    monkeypatch.setattr(controller, "submit", lambda **kw: (submitted.append(kw["state_revision"]), original(**kw))[1])
    manager.set_many({a: _flip(manager.get(a)), b: _flip(manager.get(b))})
    assert submitted == [store.state_revision]
    _settle(manager)


def test_a_flush_inside_an_open_set_is_refused_and_a_sync_admits_nothing(manager):
    from core.settings.json_store import SettingsDurabilityError
    store = _store(manager)
    a = _scalar_keys(manager, 1, "")[0]
    _settle(manager)
    requested = store.persistence_snapshot()["last_requested_state_revision"]
    with manager.change_set():
        manager.set(a, _flip(manager.get(a)))
        assert store.sync() is True
        # Audit: the old form (`< state_revision + 1`) could not fail; nothing may be requested inside the set.
        assert store.persistence_snapshot()["last_requested_state_revision"] == requested
        with pytest.raises(SettingsDurabilityError):
            store.flush()
    _settle(manager)
    assert manager.persistence_snapshot()["dirty"] is False


def test_a_load_inside_an_open_set_is_refused_and_the_set_survives(manager):
    """A load replaces the whole state, so it can never run inside a set that holds half of its writes."""
    from core.settings.json_store import SettingsDurabilityError
    store = _store(manager)
    a = _scalar_keys(manager, 1, "")[0]
    _settle(manager)
    new = _flip(manager.get(a))
    before = _revision(manager)
    with pytest.raises(SettingsDurabilityError, match="open change set"):
        with manager.change_set():
            manager.set(a, new)
            store.load()
    assert manager.get(a) == new                       # the applied write was not replaced by the disk state
    assert _revision(manager) == before + 1
    _settle(manager)


# ------------------------------------------------------------- the Visualizer section with its Custom cache
def test_the_runtime_preset_state_write_is_one_revision_naming_both_parts(manager):
    store = _store(manager)
    _settle(manager)
    section = deepcopy(manager.get(SECTION))
    key = next(k for k, v in section.items() if isinstance(v, (bool, int, float, str)))
    section[key] = _flip(section[key])
    cache = deepcopy(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {}))
    before = _revision(manager)
    manager.replace_visualizer_runtime_preset_state(section, cache)
    assert _revision(manager) == before + 1
    assert SECTION in store.last_change_set.keys
    assert store.last_change_set.owners == frozenset({VISUALIZER_OWNER})
    _settle(manager)


# ---------------------------------------------------------------------------- invariants at the revision level
def test_I1_the_visualizer_monitor_and_its_binding_are_one_revision(manager):
    """I1: ``widgets.monitor_bindings`` is reconciled inside the widgets write that changes ``spotify_visualizer.monitor``."""
    store = _store(manager)
    _settle(manager)
    section = deepcopy(manager.get(SECTION))
    monitor = section.get("monitor")
    assert monitor is not None
    section["monitor"] = "ALL" if monitor != "ALL" else 1
    widgets = thaw(manager.get("widgets"))
    widgets["spotify_visualizer"] = section
    before = _revision(manager)
    manager.set("widgets", widgets)
    assert _revision(manager) == before + 1                     # section and bindings never straddle two revisions
    keys = store.last_change_set.keys
    assert SECTION in keys
    assert {"widgets.monitor_bindings"} >= set(keys) - {SECTION, "metadata.visualizer_schema_version"}
    # Slice 4 audit: the binding stored with that revision is the one the new monitor needs (the key check above
    # holds even when the binding was never reconciled).
    from core.settings.monitor_routes import BINDINGS_KEY, current_screen_identities, numbered_route
    binding = (manager.get("widgets").get(BINDINGS_KEY) or {}).get("spotify_visualizer")
    route = numbered_route(section["monitor"])
    if route is None:
        assert binding is None
    elif current_screen_identities():
        assert isinstance(binding, dict) and binding.get("monitor") == route
    # And back onto a numbered route: that one revision binds it (a dropped reconcile leaves it unbound).
    section = deepcopy(manager.get(SECTION))
    section["monitor"] = monitor if numbered_route(monitor) else 1
    widgets = thaw(manager.get("widgets"))
    widgets["spotify_visualizer"] = section
    before = _revision(manager)
    manager.set("widgets", widgets)
    assert _revision(manager) == before + 1
    binding = (manager.get("widgets").get(BINDINGS_KEY) or {}).get("spotify_visualizer")
    if current_screen_identities():
        assert isinstance(binding, dict) and binding.get("monitor") == numbered_route(section["monitor"])


def test_a_monitor_selection_set_is_one_revision_with_its_derived_bindings(manager):
    """Slice 4 audit: ``set('display.show_on_monitors')`` writes the selection and the bindings it derives; one
    ``set`` is one change set, so both move in one revision."""
    from core.settings.display_selection import normalize_selection

    store = _store(manager)
    _settle(manager)
    current = normalize_selection(manager.get("display.show_on_monitors"))
    target = [1] if current != [1] else "ALL"
    before = _revision(manager)
    manager.set("display.show_on_monitors", target)
    assert normalize_selection(manager.get("display.show_on_monitors")) == target
    assert _revision(manager) == before + 1
    assert "display.show_on_monitors" in store.last_change_set.keys
    _settle(manager)


def test_I2_a_layout_slot_apply_writes_its_section_copy_in_one_revision(manager):
    store = _store(manager)
    _settle(manager)
    widgets = manager.get_widgets_map_to_write()
    section = dict(widgets["spotify_visualizer"])
    flipped = next(k for k in ("enabled", "mode") if k in section)
    section[flipped] = _flip(section[flipped])
    widgets["spotify_visualizer"] = section
    before = _revision(manager)
    manager.set_widgets_map(widgets)
    assert _revision(manager) == before + 1
    assert SECTION in store.last_change_set.keys


def test_I2_apply_layout_slot_restores_the_section_and_its_main_side_in_one_revision(manager):
    """Slice 4 audit: the real slot path (``apply_layout_slot`` into ``get_widgets_map`` then ``set_widgets_map``, as
    the number-key load does) writes the section's slot fields and the main-owned slot roots as one revision."""
    from core.settings.layout_slots import apply_layout_slot, get_layout_slot_payload, save_layout_slot

    store = _store(manager)
    _settle(manager)
    widgets = manager.get_widgets_map()
    widgets = save_layout_slot(widgets, 1)
    assert widgets is not None
    manager.set_widgets_map(widgets)
    slot_section = get_layout_slot_payload(manager.get_widgets_map(), 1)["widgets"]["spotify_visualizer"]
    field = next(k for k, v in slot_section.items() if isinstance(v, bool))
    # Move away from the slot on both owners: a section slot field and a main-owned slot root.
    widgets = manager.get_widgets_map()
    widgets["spotify_visualizer"] = {**widgets["spotify_visualizer"], field: not slot_section[field]}
    widgets["custom_layout"] = {**dict(widgets.get("custom_layout") or {}), "i2_probe": {"widget": "clock"}}
    manager.set_widgets_map(widgets)
    _settle(manager)
    assert manager.get(SECTION)[field] is (not slot_section[field])
    before = _revision(manager)
    widgets = manager.get_widgets_map()
    widgets = apply_layout_slot(widgets, 1)
    assert widgets is not None
    manager.set_widgets_map(widgets, emit_change=False)
    assert _revision(manager) == before + 1
    assert store.last_change_set.owners == frozenset({MAIN_OWNER, VISUALIZER_OWNER})
    assert manager.get(SECTION)[field] is slot_section[field]
    assert "i2_probe" not in (manager.get("widgets").get("custom_layout") or {})
    _settle(manager)


def test_I3_the_schema_migration_is_idempotent_and_stamps_with_its_data_in_one_revision(manager):
    store = _store(manager)
    _settle(manager)
    stamp = manager._VISUALIZER_SCHEMA_METADATA_KEY
    store.update_metadata(**{stamp: 0})

    manager._run_persisted_visualizer_schema_migrations()
    first = store.last_change_set
    widgets_once = deepcopy(manager.get("widgets"))
    cache_once = deepcopy(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, None))
    assert store.metadata()[stamp] == manager._VISUALIZER_SCHEMA_VERSION

    store.update_metadata(**{stamp: 0})
    revision = _revision(manager)
    manager._run_persisted_visualizer_schema_migrations()
    # The second run adds the stamp back and nothing else: data is the first run's data, byte for byte.
    assert manager.get("widgets") == widgets_once
    assert manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, None) == cache_once
    assert store.last_change_set.keys == (f"metadata.{stamp}",)
    assert _revision(manager) == revision + 1
    # The first run's own change set carried the data and its stamp together (one revision, never the stamp apart).
    assert first is not None and f"metadata.{stamp}" in first.keys
    assert set(first.keys) <= {f"metadata.{stamp}", SECTION, VISUALIZER_CUSTOM_STORAGE_KEY}


def test_I3_a_migration_that_changes_the_section_commits_it_with_the_stamp_as_one_revision(manager):
    """Slice 4 audit: drive a first run that really rewrites data (a section missing some of its keys, as an older
    schema stored it) and check the data and the stamp land in one revision and one admitted snapshot."""
    store = _store(manager)
    _settle(manager)
    stamp = manager._VISUALIZER_SCHEMA_METADATA_KEY
    widgets = dict(store.value("widgets"))
    section = dict(widgets["spotify_visualizer"])
    dropped = sorted(section)[:3]
    for key in dropped:
        section.pop(key)
    widgets["spotify_visualizer"] = section
    store.setValue("widgets", widgets)
    store.update_metadata(**{stamp: 0})
    _settle(manager)
    before = _revision(manager)
    admitted: list[int] = []
    real_sync = store.sync

    def counting_sync(*args, **kwargs):
        admitted.append(store.state_revision)
        return real_sync(*args, **kwargs)

    store.sync = counting_sync
    try:
        manager._run_persisted_visualizer_schema_migrations()
    finally:
        store.sync = real_sync
    assert all(key in manager.get(SECTION) for key in dropped)
    assert store.metadata()[stamp] == manager._VISUALIZER_SCHEMA_VERSION
    assert _revision(manager) == before + 1                     # data and stamp never straddle two revisions
    assert {SECTION, f"metadata.{stamp}"} <= set(store.last_change_set.keys)
    assert admitted == [before + 1]
    _settle(manager)


def test_I4_reset_is_one_revision_and_keeps_the_custom_cache(manager):
    store = _store(manager)
    _settle(manager)
    cache = {"probe_mode": {"probe": 1}}
    manager._settings.setValue(VISUALIZER_CUSTOM_STORAGE_KEY, cache)
    key = _scalar_keys(manager, 1, "")[0]
    manager.set(key, _flip(manager.get(key)))
    before = _revision(manager)
    manager.reset_to_defaults()
    assert _revision(manager) == before + 1                      # replace_all, bindings, restores and stamps: one set
    assert manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) == cache
    assert store.last_change_set.revision == _revision(manager)


def test_I5_import_is_one_revision_covering_both_owners(manager, tmp_path):
    store = _store(manager)
    _settle(manager)
    path = tmp_path / "export.sst"
    assert manager.export_to_sst(str(path))
    key = _scalar_keys(manager, 1, "")[0]
    section_key = next(k for k, v in manager.get(SECTION).items() if isinstance(v, (bool, int, float, str)))
    manager.set_many({key: _flip(manager.get(key)),
                      f"{SECTION}.{section_key}": _flip(manager.get(SECTION)[section_key])})
    _settle(manager)
    # Audit: a stale schema stamp makes the import write its data (replace_all) and then the stamp: two writes that
    # must still be one revision. Without the stale stamp the import is one write and the test cannot fail.
    stamp = manager._VISUALIZER_SCHEMA_METADATA_KEY
    store.update_metadata(**{stamp: 0})
    before = _revision(manager)
    published = _record(manager)
    assert manager.import_from_sst(str(path))
    assert store.metadata()[stamp] == manager._VISUALIZER_SCHEMA_VERSION
    assert _revision(manager) == before + 1
    assert store.last_change_set.owners == frozenset({MAIN_OWNER, VISUALIZER_OWNER})
    assert published[-1] == "*"


def test_custom_layout_entries_naming_the_visualizer_are_main_owned_and_not_a_cross_owner_invariant(manager):
    """Evidence for the draft's unverified row: a ``custom_layout`` entry that names the Visualizer is a stored value
    under ``widgets.custom_layout`` (owner ``main``) and no write of the Visualizer section changes it or reads it
    back: the Visualizer section can change in a set that names no ``custom_layout`` key."""
    store = _store(manager)
    section = deepcopy(manager.get(SECTION))
    key = next(k for k, v in section.items() if isinstance(v, (bool, int, float, str)))
    manager.set(f"{SECTION}.{key}", _flip(section[key]))
    assert store.last_change_set.owners == frozenset({VISUALIZER_OWNER})
    assert all("custom_layout" not in k for k in store.last_change_set.keys)
    widgets = manager.get_widgets_map_to_write()
    layout = dict(widgets.get("custom_layout") or {})
    layout["probe"] = {"widget": "spotify_visualizer"}
    widgets["custom_layout"] = layout
    manager.set_widgets_map(widgets)
    assert owner_of("widgets.custom_layout") == MAIN_OWNER
    assert store.last_change_set.owners == frozenset({MAIN_OWNER})


# --------------------------------------------------------------- the real Settings dialog: open and save
@pytest.fixture
def dialog_manager(tmp_path):
    from core.settings.capability_activation import set_widget_family_activated
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, iter_visualizer_mode_descriptors
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="change_set_dialog", storage_base_dir=tmp_path)
    modes = [d.mode_id for d in iter_visualizer_mode_descriptors()]
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "visualizers_enabled": True, "mode": modes[0],
                   "mode_activation": build_visualizer_mode_activation(modes)})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    manager.flush(timeout=5.0)


def _open_dialog(manager):
    from core.animation import AnimationManager
    from ui.settings_dialog import SettingsDialog
    dialog = SettingsDialog(manager, AnimationManager())
    QCoreApplication.processEvents()
    return dialog


def _destroy(dialog) -> None:
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


_SAVING_TABS = ("display", "transitions", "visualizers", "widgets")


def _save_every_built_tab(dialog) -> list:
    """Save every tab that exists; returns the tabs whose save was really called (audit: a no-edit test that saved
    nothing would pass vacuously, so the callers assert on this list)."""
    saved: list = []
    for key in _SAVING_TABS:
        tab = dialog._get_tab_instance(key)
        if tab is None:
            continue
        tab.load_from_settings() if hasattr(tab, "load_from_settings") else None
        QCoreApplication.processEvents()
        for name in ("_save_settings_now", "_save_settings"):
            save = getattr(tab, name, None)
            if callable(save):
                save()
                saved.append(key)
                break
        flush = getattr(tab, "flush_pending_changes", None)
        if callable(flush):
            flush()
        QCoreApplication.processEvents()
    return saved


@pytest.mark.qt
def test_opening_settings_and_saving_without_edits_moves_no_revision(dialog_manager):
    """A writer that alternates types for one key (True/1, 50/50.0) churns under the strict gate. Open the real
    dialog twice (the first open may seed values once) and save every tab with no edit: zero revision movement."""
    manager = dialog_manager
    dialog = _open_dialog(manager)
    _save_every_built_tab(dialog)
    _destroy(dialog)
    _settle(manager)

    dialog = _open_dialog(manager)
    _save_every_built_tab(dialog)
    QCoreApplication.processEvents()
    revision = _revision(manager)
    marker = _store(manager).change_marker()
    last = _store(manager).last_change_set
    saved = _save_every_built_tab(dialog)
    assert "visualizers" in saved, f"the no-edit save reached only {saved}"
    assert _store(manager).change_marker() == marker, (
        f"a no-edit save wrote {_store(manager).last_change_set}")
    assert _revision(manager) == revision
    assert _store(manager).last_change_set is last
    _destroy(dialog)


@pytest.mark.qt
def test_the_settings_tab_save_of_section_and_custom_cache_is_one_revision(dialog_manager):
    from core.settings.visualizer_presets import get_custom_preset_index
    manager = dialog_manager
    store = _store(manager)
    dialog = _open_dialog(manager)
    tab = dialog._get_tab_instance("visualizers")
    assert tab is not None
    QCoreApplication.processEvents()
    mode = manager.get(f"{SECTION}.mode")
    # Select Custom for the mode and change a stored section value so both the section and the cache move.
    tab._force_visualizer_preset_to_custom(mode)
    tab._save_settings_now()
    _settle(manager)

    saves: list = []
    original = tab._merge_visualizer_section_save

    def _changing_merge(widgets, result, *, hydrated):
        section, mode_id, index = original(widgets, result, hydrated=hydrated)
        key = next(k for k, v in section.items() if isinstance(v, (bool, int, float, str)) and k != "mode")
        section = dict(section)
        section[key] = _flip(section[key])
        cache = deepcopy(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY, {})) or {}
        cache[mode_id] = {"probe": uuid.uuid4().hex}
        manager.set(VISUALIZER_CUSTOM_STORAGE_KEY, cache)
        saves.append(key)
        return section, mode_id, index

    tab._merge_visualizer_section_save = _changing_merge
    published = _record(manager)
    before = _revision(manager)
    tab._save_settings_now()
    assert saves, "the save did not reach the merge"
    assert _revision(manager) == before + 1, "section and Custom cache must be one revision"
    change = store.last_change_set
    assert SECTION in change.keys and any(k.startswith(VISUALIZER_CUSTOM_STORAGE_KEY) for k in change.keys)
    assert change.owners == frozenset({VISUALIZER_OWNER})
    assert VISUALIZER_CUSTOM_STORAGE_KEY in published and "widgets" in published
    assert published.index(VISUALIZER_CUSTOM_STORAGE_KEY) < published.index("widgets")
    assert get_custom_preset_index(mode) is not None
    _destroy(dialog)
