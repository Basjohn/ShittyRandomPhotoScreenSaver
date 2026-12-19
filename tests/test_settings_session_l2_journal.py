"""L2-a: the store hands old values to its observers, the session keeps a revert journal, the close judges the NET change.

Synthetic keys and values only (never a real preset, default or theme value); offscreen, no visible window. Every test
names the line it guards; the audit round ran each mutation (disable the line, see the test fail, restore).
"""
from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import session_changes
from core.settings.json_store import JsonSettingsStore
from core.settings.session_changes import ABSENT, STORE_RELOADED
from core.settings.stored_values import StoredValueReadOnly
from engine import settings_session as s
from tests.test_settings_session_state_machine import _Rig


def _store(tmp_path):
    return JsonSettingsStore(storage_path=tmp_path / "settings.json", profile="TestL2Journal")


def _watch(store):
    calls = []
    remove = store.observe_changes(lambda keys, previous: calls.append((sorted(keys), dict(previous))))
    return calls, remove


# --- the store hands out old values ----------------------------------------------------------------------------------

def test_set_hands_out_the_old_value_and_the_absent_sentinel_for_a_new_key(tmp_path):
    """`_record_change_locked(..., ({key: old} if present else {}) ...)` in setValue."""
    store = _store(tmp_path)
    calls, remove = _watch(store)
    store.setValue("synth.alpha", 1)
    store.setValue("synth.alpha", 2)
    store.setValue("synth.alpha", 2)                       # unchanged: nothing handed out
    remove()
    assert calls == [(["synth.alpha"], {"synth.alpha": ABSENT}), (["synth.alpha"], {"synth.alpha": 1})]


def test_an_explicit_null_is_a_value_not_an_absent_key(tmp_path):
    store = _store(tmp_path)
    store.setValue("synth.nullable", None)
    calls, remove = _watch(store)
    store.setValue("synth.nullable", 3)
    remove()
    assert calls[0][1] == {"synth.nullable": None} and calls[0][1]["synth.nullable"] is not ABSENT


def test_a_whole_root_write_hands_out_the_exact_leaves_that_changed(tmp_path):
    """`_state_leaf` resolving `root.child` against the state the write replaced."""
    store = _store(tmp_path)
    store.setValue("ui", {"keep": 1, "move": {"n": 1}, "drop": 5})
    calls, remove = _watch(store)
    store.setValue("ui", {"keep": 1, "move": {"n": 2}, "added": "x"})
    remove()
    (keys, previous), = calls
    assert keys == ["ui.added", "ui.drop", "ui.move"]
    assert previous == {"ui.added": ABSENT, "ui.drop": 5, "ui.move": {"n": 1}}


def test_a_first_write_of_a_structured_root_hands_out_absent_for_every_child(tmp_path):
    store = _store(tmp_path)
    calls, remove = _watch(store)
    store.setValue("ui", {"a": 1, "b": 2})
    remove()
    (keys, previous), = calls
    assert keys == ["ui.a", "ui.b"] and previous == {"ui.a": ABSENT, "ui.b": ABSENT}


def test_remove_hands_out_the_removed_value_flat_and_structured(tmp_path):
    """`{key: old}` in remove."""
    store = _store(tmp_path)
    store.setValue("synth.beta", [1, 2])
    store.setValue("ui", {"a": {"n": 1}, "b": 2})
    calls, remove_observer = _watch(store)
    store.remove("synth.beta")
    store.remove("ui")
    store.remove("synth.never_there")                      # nothing removed: nothing handed out
    remove_observer()
    assert calls == [
        (["synth.beta"], {"synth.beta": [1, 2]}),
        (["ui.a", "ui.b"], {"ui.a": {"n": 1}, "ui.b": 2}),
    ]


def test_clear_hands_out_every_old_leaf(tmp_path):
    """`old if self._change_observers` in clear."""
    store = _store(tmp_path)
    store.setValue("synth.one", 1)
    store.setValue("ui", {"x": 7})
    calls, remove = _watch(store)
    store.clear()
    remove()
    (keys, previous), = calls
    assert {"synth.one": 1, "ui.x": 7}.items() <= previous.items() and set(keys) == set(previous)


def test_replace_all_hands_out_old_values_and_absent_for_new_keys(tmp_path):
    """`before, self._data = self._data, new` in replace_all."""
    store = _store(tmp_path)
    store.setValue("synth.same", 1)
    store.setValue("synth.change", 1)
    store.setValue("synth.gone", 1)
    calls, remove = _watch(store)
    store.replace_all({"synth.same": 1, "synth.change": 2, "synth.new": 3})
    remove()
    (keys, previous), = calls
    assert keys == ["synth.change", "synth.gone", "synth.new"]
    assert previous == {"synth.change": 1, "synth.gone": 1, "synth.new": ABSENT}


def test_metadata_old_values_are_handed_out_under_the_metadata_prefix(tmp_path):
    store = _store(tmp_path)
    store.update_metadata(synth_entry="first")
    calls, remove = _watch(store)
    store.update_metadata(synth_entry="second", synth_new=1)
    remove()
    (keys, previous), = calls
    assert keys == ["metadata.synth_entry", "metadata.synth_new"]
    assert previous == {"metadata.synth_entry": "first", "metadata.synth_new": ABSENT}


def test_each_write_in_an_open_change_set_hands_out_its_own_old_value(tmp_path):
    store = _store(tmp_path)
    store.setValue("synth.alpha", 1)
    calls, remove = _watch(store)
    with store.change_set():
        store.setValue("synth.alpha", 2)
        store.setValue("synth.alpha", 3)
    remove()
    assert [c[1] for c in calls] == [{"synth.alpha": 1}, {"synth.alpha": 2}]


def test_a_load_hands_out_no_values_with_the_reload_sentinel(tmp_path):
    """`_notify_observers_locked([STORE_RELOADED], {})` in load."""
    store = _store(tmp_path)
    store.setValue("synth.alpha", 1)
    store.sync()
    calls, remove = _watch(store)
    store.load()
    remove()
    assert calls == [([STORE_RELOADED], {})]


def test_a_handed_out_value_is_the_stored_object_and_read_only(tmp_path):
    """`PreviousValues.__getitem__` hands out the old stored value itself (proposal 3): no copy, and an observer that
    tries to change what it was given raises instead of reaching it. Negative control: a store that keeps plain values
    fails the read-only check."""
    store = _store(tmp_path)
    store.setValue("ui", {"leaf": {"n": [1, 2]}})
    stored_before = store.peek("ui")["leaf"]
    seen = []
    remove = store.observe_changes(lambda keys, previous: seen.append(previous["ui.leaf"]))   # read during the call
    store.setValue("ui", {"leaf": {"n": [1, 3]}})
    remove()
    handed = seen[0]
    assert handed is stored_before and handed == {"n": [1, 2]}
    with pytest.raises(StoredValueReadOnly):
        handed["n"].append("tampered")                      # an observer that keeps and changes what it was given
    assert stored_before == {"n": [1, 2]}


def test_an_idle_store_builds_no_old_values(tmp_path, monkeypatch):
    """`if self._change_observers:` in `_record_change_locked` (and the same guard at each write site)."""
    store = _store(tmp_path)
    built = []
    real = store._previous_values
    monkeypatch.setattr(store, "_previous_values", lambda *a, **k: built.append(1) or real(*a, **k))
    handed = []
    real_record = store._record_change_locked
    monkeypatch.setattr(store, "_record_change_locked",
                        lambda keys, before_state=None, before_meta=None: handed.append((before_state, before_meta))
                        or real_record(keys, before_state, before_meta))
    store.setValue("synth.alpha", 1)
    store.setValue("ui", {"a": 1})
    store.remove("synth.alpha")
    store.update_metadata(synth_entry=1)
    store.replace_all({"synth.z": 1})
    store.clear()
    assert built == [] and handed and all(entry == (None, None) for entry in handed)   # the write sites build no state either
    handed.clear()
    remove = store.observe_changes(lambda keys, previous: None)
    store.setValue("synth.alpha", 2)
    remove()
    assert built == [1] and handed[0][0] is not None


def test_an_observer_that_raises_costs_the_other_observers_nothing_and_the_write_stands(tmp_path, monkeypatch):
    """the try/except per observer in `_notify_observers_locked`, now with the old values."""
    from core.settings import json_store

    store = _store(tmp_path)
    store.sync()
    monkeypatch.setattr(json_store.logger, "exception", lambda *a, **k: None)
    good = []

    def bad(keys, previous):
        raise RuntimeError("boom")
    r1 = store.observe_changes(bad)
    r2 = store.observe_changes(lambda keys, previous: good.append(dict(previous)))
    store.setValue("synth.alpha", 1)
    store.setValue("synth.alpha", 2)
    r1()
    r2()
    assert good == [{"synth.alpha": ABSENT}, {"synth.alpha": 1}]
    assert store.value("synth.alpha") == 2 and store._dirty is True


def test_peek_state_key_names_flat_structured_and_metadata_values(tmp_path):
    store = _store(tmp_path)
    store.setValue("synth.alpha", 4)
    store.setValue("ui", {"leaf": 5})
    store.update_metadata(synth_entry=6)
    assert store.peek_state_key("synth.alpha") == 4
    assert store.peek_state_key("ui.leaf") == 5
    assert store.peek_state_key("metadata.synth_entry") == 6
    assert store.peek_state_key("synth.missing") is ABSENT
    assert store.peek_state_key("ui.missing") is ABSENT


# --- the session journal and the net-change close ----------------------------------------------------------------------

@pytest.fixture
def rig(monkeypatch, settings_manager):
    rig = _Rig(monkeypatch)
    rig.engine.settings_manager = settings_manager          # the real manager over a real store: the journal is fed by it
    rig.manager = settings_manager
    rig.rederived = []
    from ui import settings_theme_selection
    monkeypatch.setattr(settings_theme_selection, "rederive_active_themes", lambda m: rig.rederived.append(m))
    return rig


def _close(rig):
    rig.dialog.finished.emit(0)
    rig.drain()


def test_the_journal_keeps_the_first_value_of_a_key_only(rig):
    """`if key not in self.journal:` in `SettingsSession.record`."""
    rig.manager.set("synth_l2.alpha", 1)
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 2)
    rig.manager.set("synth_l2.alpha", 3)
    rig.manager.set("synth_l2.fresh", "x")
    assert session.journal == {"synth_l2.alpha": 1, "synth_l2.fresh": ABSENT}
    rig.manager.set("synth_l2.alpha", 1)
    assert session.journal["synth_l2.alpha"] == 1


def test_open_phase_writes_are_journaled_like_session_writes(rig):
    """the open phase counts as before: `record` makes no phase distinction for the journal."""
    rig.manager.set("synth_l2.alpha", 1)
    wrote = {}
    rig.dialog_hook = lambda r: (r.manager.set("synth_l2.alpha", 5), wrote.setdefault("s", r.engine._settings_session))
    rig.open()
    assert wrote["s"].journal == {"synth_l2.alpha": 1}


def test_a_key_written_and_returned_to_its_start_value_keeps_the_generation(rig):
    """`same_stored_value(peek(key), start)` in `net_changed_keys`."""
    rig.manager.set("synth_l2.alpha", {"n": 1})
    rig.open()
    rig.manager.set("synth_l2.alpha", {"n": 2})
    rig.manager.set("synth_l2.alpha", {"n": 1})
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_a_key_created_and_removed_again_keeps_the_generation(rig):
    rig.open()
    rig.manager.set("synth_l2.fresh", 1)
    rig.manager.remove("synth_l2.fresh")
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_a_key_whose_value_really_differs_still_rebuilds(rig):
    rig.manager.set("synth_l2.alpha", 1)
    rig.open()
    rig.manager.set("synth_l2.alpha", 2)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.park == [True]


def test_a_value_back_at_the_start_with_another_type_still_rebuilds(rig):
    """the strict `same_stored_value` rule of the store: 1 and 1.0 are different stored states."""
    rig.manager.set("synth_l2.alpha", 1)
    rig.open()
    rig.manager.set("synth_l2.alpha", 1.0)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_a_net_zero_key_beside_a_real_change_rebuilds_for_the_real_one_only(rig):
    rig.manager.set("synth_l2.alpha", 1)
    rig.manager.set("synth_l2.beta", 1)
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 2)
    rig.manager.set("synth_l2.alpha", 1)
    rig.manager.set("synth_l2.beta", 2)
    assert session.net_changed_keys(rig.manager) == ["synth_l2.beta"]


def test_ui_keys_never_force_a_rebuild_whatever_they_do(rig):
    rig.open()
    rig.manager.set("ui.synth_l2_leaf", "x")
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_a_reload_forces_the_rebuild_and_blocks_the_revert(rig):
    """`if key == STORE_RELOADED:` in `record`."""
    rig.open()
    session = rig.engine._settings_session
    rig.engine.settings_manager._settings.load()
    assert STORE_RELOADED in session.unjournaled and session.revert_blocker == "the store was reloaded"
    result = s.revert_session(rig.engine)
    assert result == s.RevertResult(False, "the store was reloaded")
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_a_write_that_came_without_its_old_value_counts_and_blocks_the_revert(rig):
    """`previous is None or key not in previous` in `record` (the observer of an older store, or a test double)."""
    rig.open()
    session = rig.engine._settings_session
    session.record(["synth_l2.alpha"])
    assert "synth_l2.alpha" in session.net_changed_keys(rig.manager) and session.revert_blocker
    assert s.revert_session(rig.engine).reverted is False


def test_metadata_changes_block_the_revert(rig):
    rig.open()
    rig.manager._settings.update_metadata(synth_entry=1)
    assert s.revert_session(rig.engine) == s.RevertResult(False, "store metadata changed")


# --- outside-store state with an identity -------------------------------------------------------------------------------

def _other_theme():
    from ui.widget_theme_active import DEFAULT_DARK_WIDGET_THEME
    return dataclasses.replace(DEFAULT_DARK_WIDGET_THEME, name="Synthetic L2 Theme")


def test_a_theme_click_and_return_keeps_the_generation(rig):
    """`widget_theme_changes` compares the active theme with the reading taken before the dialog was built."""
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    original = get_active_widget_theme()
    try:
        rig.open()
        set_active_widget_theme(_other_theme())
        set_active_widget_theme(original)
        _close(rig)
    finally:
        set_active_widget_theme(original)
    assert rig.stops == [] and rig.park == [True, False]


def test_a_theme_metadata_change_keeps_the_generation(rig):
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    original = get_active_widget_theme()
    try:
        rig.open()
        set_active_widget_theme(_other_theme())
        _close(rig)
    finally:
        set_active_widget_theme(original)
    assert rig.stops == []


def test_catalogue_replacement_without_changed_presentation_keeps_the_generation(rig):
    from ui import widget_theme_catalog as cat

    original = cat.get_current_widget_theme_catalog()
    other = dataclasses.replace(original, canonical_default_path=Path("synthetic-l2"))
    try:
        rig.open()
        cat.set_current_widget_theme_catalog(other)
        cat.set_current_widget_theme_catalog(original)
        _close(rig)
        assert rig.stops == [] and rig.park == [True, False]
        rig.stops.clear()
        rig.open()
        cat.set_current_widget_theme_catalog(other)
        _close(rig)
        assert rig.stops == []
    finally:
        cat.set_current_widget_theme_catalog(original)


def test_the_begin_reading_is_taken_before_the_dialog_is_constructed(rig):
    """`session.read_begin_state()` before the observer and the dialog in `open_session`: a constructor that
    re-activates the theme is a change the close sees."""
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    original = get_active_widget_theme()
    from tests.test_settings_live_theme_l4 import _light_theme
    rig.dialog_hook = lambda r: set_active_widget_theme(_light_theme())     # what the real constructor does
    try:
        rig.open()
        _close(rig)
    finally:
        set_active_widget_theme(original)
    # This bare session rig has no theme entries: the changed input is detected, then recovery is logged.
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_a_note_without_an_identity_still_forces_the_rebuild(rig):
    rig.open()
    session_changes.note_runtime_state_changed_outside_store("synthetic preset file written")
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


# --- revert -----------------------------------------------------------------------------------------------------------------

def test_revert_restores_values_removes_new_keys_in_one_change_set_and_the_close_keeps(rig):
    """`with manager.change_set():` in `revert_session`; the journal then leaves nothing for the close to count."""
    manager = rig.manager
    manager.set("synth_l2.alpha", {"n": 1})
    rig.open()
    session = rig.engine._settings_session
    manager.set("synth_l2.alpha", {"n": 2})
    manager.set("synth_l2.fresh", "x")
    manager.set("ui.synth_l2_leaf", 7)
    store = manager._settings
    revision = store.state_revision
    result = s.revert_session(rig.engine)
    assert result == s.RevertResult(True, "", ())
    assert store.state_revision == revision + 1                                 # one change set, one revision
    assert store.last_change_set.keys == ("synth_l2.alpha", "synth_l2.fresh", "ui.synth_l2_leaf")
    assert manager.get("synth_l2.alpha") == {"n": 1}
    assert not manager.contains("synth_l2.fresh") and not manager.contains("ui.synth_l2_leaf")
    assert session.journal == {}                                                # nothing left to count
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_revert_re_derives_the_process_local_themes_with_the_manager(rig):
    """`rederive_active_themes(manager)` in `revert_session`."""
    rig.open()
    rig.manager.set("synth_l2.alpha", 1)
    assert s.revert_session(rig.engine).reverted
    assert rig.rederived == [rig.manager]


def test_revert_refuses_without_an_open_session_and_writes_nothing(rig):
    assert s.revert_session(rig.engine) == s.RevertResult(False, "no open Settings session")
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 1)
    session.state = s.CLOSING
    revision = rig.manager._settings.state_revision
    assert s.revert_session(rig.engine).reverted is False
    assert rig.manager._settings.state_revision == revision and rig.rederived == []


def test_revert_keeps_a_key_it_could_not_restore_in_the_journal(rig, monkeypatch):
    """`unrestored` in `revert_session`: a key not exactly back still counts at the close."""
    rig.manager.set("synth_l2.alpha", 1)
    rig.open()
    rig.manager.set("synth_l2.alpha", 2)
    with monkeypatch.context() as local:
        local.setattr(type(rig.manager), "set", lambda self, key, value, **k: None)     # a write that does not land
        result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ("synth_l2.alpha",)
    assert rig.engine._settings_session.journal == {"synth_l2.alpha": 1}
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


# --- the journal never outlives the session ---------------------------------------------------------------------------------

def test_the_journal_is_empty_after_a_kept_close_and_after_a_rebuild_close(rig):
    """`session.discard_journal()` in the `finally` of `decide_close`."""
    for write in (False, True):
        rig.stops.clear()
        rig.open()
        session = rig.engine._settings_session
        rig.manager.set("synth_l2.gamma", 1 if write else None)
        rig.manager.remove("synth_l2.gamma")
        if write:
            rig.manager.set("synth_l2.gamma", 5)
        _close(rig)
        assert session.journal == {} and session.unjournaled == set()
        assert bool(rig.stops) is write


def test_the_journal_is_empty_after_an_abandoned_open(rig):
    """`session.end()` in `_abandon_open`."""
    seen = []

    def boom(r):
        session = r.engine._settings_session
        r.manager.set("synth_l2.alpha", 1)
        seen.append(session)
        raise RuntimeError("constructor failed")
    rig.dialog_hook = boom
    rig.open()
    assert seen and seen[0].journal == {} and rig.engine._settings_session is None


def test_the_journal_is_empty_after_an_abort_and_the_abort_leaves_the_dialog_gate_for_the_exit_to_clear(rig):
    """`session.end()` in `abort_session`; the dialog-active gate stays set until `engine_lifecycle.stop` clears it."""
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 1)
    assert session.journal
    assert rig.engine._settings_dialog_active is True
    s.abort_session(rig.engine)
    assert session.journal == {} and rig.engine._settings_dialog_active is True
    assert rig.engine._active_settings_dialog is not None          # the exit's own close still needs it (engine_lifecycle.stop)
    assert s.revert_session(rig.engine).reverted is False          # no session: nothing to revert


def test_a_session_ended_for_a_replacement_that_may_not_run_discards_the_journal(rig, monkeypatch):
    """`session.end()` in `_finish_close` when `qt_replacement_may_run` is false."""
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 1)
    import engine.runtime_destruction as rd
    monkeypatch.setattr(rd, "qt_replacement_may_run", lambda eng: False)
    rig.dialog.finished.emit(0)
    rig.drain()
    assert session.journal == {} and rig.engine._settings_session is None


# --- inert leaves inside a structured change key ------------------------------------------------------------------------

def test_only_the_settings_opacity_leaf_moved_keeps_the_generation(rig):
    """`INERT_LEAVES` / `same_ignoring_inert_leaves` in the net comparison."""
    rig.open()
    rig.manager.set("widgets.global.settings_opacity_adjust", 0.5)
    assert "widgets.global" in rig.engine._settings_session.journal
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_the_settings_opacity_leaf_with_a_sibling_leaf_rebuilds(rig):
    rig.open()
    rig.manager.set("widgets.global.settings_opacity_adjust", 0.5)
    rig.manager.set("widgets.global.synth_l2_sibling", 1)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_an_unknown_leaf_of_the_global_map_still_counts_and_the_table_names_only_that_leaf(rig):
    assert session_changes.INERT_LEAVES["widgets.global"] == frozenset({"settings_opacity_adjust"})
    rig.open()
    rig.manager.set("widgets.global.synth_l2_sibling", 1)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


# --- audit rulings -----------------------------------------------------------------------------------------------------

class _Counted:
    """A stored value whose copies are counted by tag (``copies``); a copy keeps the tag."""

    copies: list = []

    def __init__(self, tag):
        self.tag = tag

    def __deepcopy__(self, memo):
        _Counted.copies.append(self.tag)
        return _Counted(self.tag)

    def __eq__(self, other):
        return other is self

    def __hash__(self):
        return id(self)


def _bare_session():
    return s.SettingsSession(1, "gen", "", 0.0, 0, 0)


def test_previous_is_lazy_and_a_read_copies_nothing(tmp_path):
    """`PreviousValues.__getitem__` reads the old stored value itself (frozen, proposal 3: the store copied an
    opaque value once, when it kept it); `if key not in self.journal` guards the read in `record`."""
    store = _store(tmp_path)
    session = _bare_session()
    store.setValue("synth.obj", _Counted("A"))
    held = store.peek("synth.obj")
    remove = store.observe_changes(session.record)
    _Counted.copies.clear()
    store.setValue("synth.obj", _Counted("B"))          # first write of the key: reads previous, no copy of A
    first = list(_Counted.copies)
    _Counted.copies.clear()
    store.setValue("synth.obj", _Counted("C"))          # journaled: previous is never read
    remove()
    assert "A" not in first and "A" not in _Counted.copies
    assert session.journal["synth.obj"] is held


def test_the_lazy_previous_is_a_read_only_mapping_with_cheap_membership(tmp_path):
    store = _store(tmp_path)
    store.setValue("synth.obj", _Counted("A"))
    seen = {}

    def observer(keys, previous):
        _Counted.copies.clear()
        seen["in"] = "synth.obj" in previous and "other" not in previous
        seen["keys"] = list(previous.keys()), len(previous)
        seen["no_copy"] = list(_Counted.copies)
        with pytest.raises(TypeError):
            previous["synth.obj"] = 1
        with pytest.raises(KeyError):
            previous["other"]
    remove = store.observe_changes(observer)
    store.setValue("synth.obj", _Counted("B"))
    remove()
    assert seen == {"in": True, "keys": (["synth.obj"], 1), "no_copy": []}


def test_root_keys_are_reported_when_the_old_root_was_not_a_mapping_and_when_the_new_one_is_not(tmp_path):
    """the root key `state_change_keys` appends reaches the observers with the old value."""
    store = _store(tmp_path)
    store.setValue("ui", "scalar")
    calls, remove = _watch(store)
    store.setValue("ui", {"a": 1})
    store.setValue("ui", "again")
    remove()
    assert calls == [(["ui", "ui.a"], {"ui": "scalar", "ui.a": ABSENT}),
                     (["ui", "ui.a"], {"ui": {"a": 1}, "ui.a": 1})]


def test_the_cannot_say_answer_is_not_absent_and_counts_as_changed(rig):
    """`current is UNREADABLE` in `net_changed_keys`; `UNREADABLE` in `peek_store_key`."""
    from core.settings.session_changes import UNREADABLE
    from core.settings.settings_manager import SettingsManager

    assert SettingsManager.peek_store_key(SimpleNamespace(_settings=object()), "synth_l2.x") is UNREADABLE
    assert UNREADABLE is not ABSENT
    session = _bare_session()
    session.journal["synth_l2.fresh"] = ABSENT          # started absent
    silent = SimpleNamespace(peek_store_key=lambda key: UNREADABLE)
    assert session.net_changed_keys(silent) == ["synth_l2.fresh"]
    assert session.net_changed_keys(SimpleNamespace(peek_store_key=lambda key: ABSENT)) == []


def test_a_key_set_to_null_where_it_did_not_exist_is_a_change(rig):
    """absent and an explicit null are different starts: the `ABSENT` fallback of `_state_leaf`."""
    rig.open()
    rig.manager.set("synth_l2.nullable", None)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_a_metadata_entry_returned_to_its_start_keeps_and_a_changed_one_rebuilds(rig):
    """metadata keys are journaled and compared through `peek_state_key` at the close."""
    store = rig.manager._settings
    store.update_metadata(synth_entry="start")
    rig.open()
    store.update_metadata(synth_entry="other")
    store.update_metadata(synth_entry="start")
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]
    rig.open()
    store.update_metadata(synth_entry="changed")
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_the_close_decision_discards_the_journal_in_after_dialog_destroyed_too(rig, monkeypatch):
    """`session.end()` for a replacement that may no longer run, in `_after_dialog_destroyed` (not `_finish_close`)."""
    import engine.runtime_destruction as rd
    answers = iter([True, False])                       # allowed when the close starts, refused once the tree is gone
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 1)
    monkeypatch.setattr(rd, "qt_replacement_may_run", lambda eng: next(answers))
    _close(rig)
    assert session.journal == {} and rig.engine._settings_session is None and rig.stops == []


def test_callbacks_that_cannot_be_cancelled_end_the_session_and_exit(rig, monkeypatch):
    """the `except RuntimeError` exit of `_finish_close`: `session.end()` and the cleared engine fields."""
    import engine.runtime_destruction as rd
    exits = []
    monkeypatch.setattr(rd, "exit_application_after_quick_release", lambda *a, **k: exits.append(a))
    rig.open()
    session = rig.engine._settings_session
    rig.manager.set("synth_l2.alpha", 1)

    def refuse(generation):
        raise RuntimeError("not on the UI thread")
    monkeypatch.setattr(s.ThreadManager, "cancel_scheduled_single_shots", staticmethod(refuse))
    _close(rig)
    assert exits and session.journal == {} and rig.engine._settings_session is None
    assert rig.engine._settings_dialog_active is False and rig.engine._active_settings_dialog is None


def test_the_exit_clears_the_dialog_gate_only_after_the_dialog_closed(monkeypatch):
    """`engine._settings_dialog_active = False` after the dialog close in `engine_lifecycle.stop`: the dialog's closeEvent
    can flush a sources save, which must still be deferred."""
    from engine import engine_lifecycle
    from engine.screensaver_engine import EngineState, ScreensaverEngine
    import engine.runtime_destruction as rd

    monkeypatch.setattr(rd, "request_application_quit", lambda reason: None)
    engine = ScreensaverEngine()
    engine._state = EngineState.STOPPED
    seen = []
    engine._settings_dialog_active = True
    engine._active_settings_dialog = SimpleNamespace(close=lambda: seen.append(engine._settings_dialog_active))
    engine_lifecycle.stop(engine, exit_app=True)
    assert seen == [True]
    assert engine._settings_dialog_active is False and engine._active_settings_dialog is None


def test_a_revert_failing_mid_change_set_keeps_the_journal_rederives_the_themes_and_says_so(rig, monkeypatch):
    """`finally:` around the change set in `revert_session`; the failure is a refused `RevertResult`, never silent."""
    manager = rig.manager
    manager.set("synth_l2.alpha", 1)
    manager.set("synth_l2.beta", 1)
    rig.open()
    manager.set("synth_l2.alpha", 2)
    manager.set("synth_l2.beta", 2)
    session = rig.engine._settings_session
    real_set = type(manager).set
    calls = []

    def flaky(self, key, value, **kw):
        calls.append(key)
        if len(calls) == 2:
            raise RuntimeError("synthetic write failure")
        return real_set(self, key, value, **kw)
    with monkeypatch.context() as local:
        local.setattr(type(manager), "set", flaky)
        result = s.revert_session(rig.engine)
    assert result.reverted is False and "synthetic write failure" in result.reason
    assert set(result.unrestored) == {"synth_l2.alpha", "synth_l2.beta"} and set(session.journal) == set(result.unrestored)
    assert rig.rederived == [manager]
    _close(rig)                                          # the journal still decides: beta is still changed
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]


def test_a_revert_restores_authored_monitor_bindings_with_the_selection(rig):
    """one `display` section write in `revert_session`: a single `display.show_on_monitors` write would replace the
    bindings with positional ones."""
    manager = rig.manager
    manager.set("display.show_on_monitors", [1, 2])
    manager.set("display.monitor_bindings", {"1": "synthetic-screen-b", "2": "synthetic-screen-a"})
    start_selection = manager.get("display.show_on_monitors")
    start_bindings = manager.get("display.monitor_bindings")
    rig.open()
    manager.set("display.show_on_monitors", [1])
    session = rig.engine._settings_session
    assert {"display.show_on_monitors", "display.monitor_bindings"} <= set(session.journal)
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert manager.get("display.show_on_monitors") == start_selection
    assert manager.get("display.monitor_bindings") == start_bindings


def test_a_structured_child_created_in_the_session_is_removed_by_the_revert(rig):
    rig.open()
    rig.manager.set("ui.synth_l2_child", {"n": 1})
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert not rig.manager.contains("ui.synth_l2_child")


def test_a_widgets_child_is_restored_by_the_revert(rig):
    """the whole current `widgets` root is written back with the journaled child put back."""
    manager = rig.manager
    start = manager.get("widgets.global")
    rig.open()
    manager.set("widgets.global.synth_l2_leaf", 3)
    assert "synth_l2_leaf" in manager.get("widgets.global")
    result = s.revert_session(rig.engine)
    assert result.reverted and result.unrestored == ()
    assert manager.get("widgets.global") == start
    _close(rig)
    assert rig.stops == [] and rig.park == [True, False]


def test_the_check_and_the_pop_run_under_the_stores_one_lock(rig, monkeypatch):
    """`manager.peek_store_key` is first called while the store lock is held (inside `manager.change_set()`)."""
    store = rig.manager._settings
    rig.open()
    rig.manager.set("synth_l2.alpha", 1)
    held = []
    real = type(rig.manager).peek_store_key

    def spy(self, key):
        held.append(store._lock._is_owned())
        return real(self, key)
    with monkeypatch.context() as local:
        local.setattr(type(rig.manager), "peek_store_key", spy)
        assert s.revert_session(rig.engine).reverted
    assert held and all(held)
    assert rig.manager._lock is store.manager_operation_lock()


def test_a_revert_writes_one_map_per_structured_root_and_flat_keys_singly(rig, monkeypatch):
    """the `roots` grouping in `revert_session`: two children of `ui` are one `set("ui", ...)`."""
    manager = rig.manager
    manager.set("synth_l2.alpha", 1)
    rig.open()
    manager.set("ui.synth_l2_a", 1)
    manager.set("ui.synth_l2_b", 2)
    manager.set("synth_l2.alpha", 2)
    written = []
    real_set = type(manager).set

    def spy(self, key, value, **kw):
        written.append(key)
        return real_set(self, key, value, **kw)
    with monkeypatch.context() as local:
        local.setattr(type(manager), "set", spy)
        assert s.revert_session(rig.engine).reverted
    assert sorted(written) == ["synth_l2.alpha", "ui"]
