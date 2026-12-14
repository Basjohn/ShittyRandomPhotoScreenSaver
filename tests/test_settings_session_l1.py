"""L1 transactional Settings session: composable Visualizer parking, the store change filter, the route predicate.

Synthetic, test-owned values only (no user settings, no visible windows).
"""
from __future__ import annotations

import itertools
from types import SimpleNamespace

import pytest

from core.settings.json_store import JsonSettingsStore
from core.settings.session_changes import has_runtime_consumer, keys_needing_runtime_rebuild
from tests.test_display_power import _Engine, _owner
from widgets.spotify_visualizer.quick_display_visualizer_owner import (
    PARK_REASON_COVERED,
    PARK_REASON_DISPLAY_POWER,
    PARK_REASON_PAUSED,
    PARK_REASON_SETTINGS_SESSION,
    PARK_REASONS,
    SESSION_ENDING_PARK_REASONS,
)

REASONS = (PARK_REASON_PAUSED, PARK_REASON_DISPLAY_POWER, PARK_REASON_COVERED, PARK_REASON_SETTINGS_SESSION)


def _parked(owner) -> bool:
    return not owner.display_power_on


def test_the_reasons_are_exactly_the_ruled_ones_and_the_pauses_and_power_end_the_session():
    # 6B-1 (Pause_Controls_and_Hidden_Work.md decision 2): a pause and the displays' power end the session; the Settings
    # session parks warm (its close renews the Visualizer with everything else) and so does a covered display.
    assert set(PARK_REASONS) == {"paused", "display_power", "covered", "settings_session"}
    assert SESSION_ENDING_PARK_REASONS == {"paused", "display_power"}


@pytest.mark.parametrize("order", list(itertools.permutations(REASONS)))
def test_reasons_compose_in_every_add_and_clear_order(order):
    """Parked exactly while any reason is present; resumed only when the last one clears, in any order. Capture is
    released once and the session ended once (at the first session-ending reason, whatever came before it), and both
    are renewed once, at the last clear."""
    for clear_order in itertools.permutations(REASONS):
        engine = _Engine()
        owner, controller = _owner(engine)
        try:
            for index, reason in enumerate(order):
                owner.set_park_reason(reason, True)
                assert _parked(owner), (order, index)
                assert owner._session_ended == bool(set(order[:index + 1]) & SESSION_ENDING_PARK_REASONS)
            assert owner.park_reasons == frozenset(REASONS)
            assert engine.refs == 0 and engine.events.count("release") == 1
            assert engine.events.count("end_session") == 1
            for index, reason in enumerate(clear_order):
                owner.set_park_reason(reason, False)
                last = index == len(clear_order) - 1
                assert _parked(owner) == (not last), (order, clear_order, index)
                assert owner._session_ended == (not last), (order, clear_order, index)
            assert owner.park_reasons == frozenset()
            assert engine.refs == 1 and engine.events.count("acquire") == 2    # re-acquired once, on the last clear
            assert engine.events.count("end_session") == 1
        finally:
            controller.stop_logical_runtime()


@pytest.mark.parametrize("reason", [PARK_REASON_SETTINGS_SESSION, PARK_REASON_COVERED])
def test_a_warm_reason_alone_parks_and_resumes_without_ending_the_session(reason):
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        assert owner.set_park_reason(reason, True) is True
        assert _parked(owner) and engine.refs == 0 and not owner._session_ended
        assert owner.set_park_reason(reason, False) is True
        assert not _parked(owner) and engine.refs == 1 and "end_session" not in engine.events
    finally:
        controller.stop_logical_runtime()


def test_adding_a_present_reason_and_clearing_an_absent_one_change_nothing():
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        assert owner.set_park_reason(PARK_REASON_PAUSED, False) is False       # absent: nothing
        assert owner.set_park_reason(PARK_REASON_PAUSED, True) is True
        events = list(engine.events)
        assert events[-2:] == ["release", "end_session"]
        assert owner.set_park_reason(PARK_REASON_PAUSED, True) is False        # present: nothing
        assert engine.events == events and engine.refs == 0
        assert owner.set_park_reason(PARK_REASON_DISPLAY_POWER, True) is False   # a second reason: no 2nd release or end
        assert owner.park_reasons == frozenset({PARK_REASON_PAUSED, PARK_REASON_DISPLAY_POWER})
        assert engine.events == events
        assert owner.set_park_reason(PARK_REASON_PAUSED, False) is False       # still parked (and ended) by power
        assert _parked(owner) and engine.refs == 0 and owner._session_ended
        assert owner.set_park_reason(PARK_REASON_DISPLAY_POWER, False) is True
        assert not _parked(owner) and engine.refs == 1 and not owner._session_ended
    finally:
        controller.stop_logical_runtime()


def test_an_unknown_reason_is_refused_and_changes_nothing():
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        with pytest.raises(ValueError):
            owner.set_park_reason("because", True)
        assert owner.park_reasons == frozenset() and not _parked(owner)
    finally:
        controller.stop_logical_runtime()


def test_closing_settings_does_not_resume_displays_that_are_off():
    """The failing control is the single boolean: the Settings close would resume a Visualizer the console parked."""
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
        owner.set_display_power(False)                       # the console displays go off while Settings is open
        assert owner._session_ended and engine.events.count("end_session") == 1
        owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
        assert _parked(owner) and engine.refs == 0           # composed: still parked (and ended) for display power
        assert owner._session_ended
        owner.set_display_power(True)
        assert not _parked(owner) and engine.refs == 1 and not owner._session_ended
    finally:
        controller.stop_logical_runtime()


def test_display_power_edges_and_the_settings_reason_share_one_set():
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        owner.set_display_power(False)
        assert owner.park_reasons == frozenset({PARK_REASON_DISPLAY_POWER})
        owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
        assert owner.park_reasons == frozenset({PARK_REASON_DISPLAY_POWER, PARK_REASON_SETTINGS_SESSION})
    finally:
        controller.stop_logical_runtime()


def test_a_retired_owner_refuses_every_change():
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        owner._retired = True
        assert owner.set_park_reason(PARK_REASON_PAUSED, True) is False
        assert owner.park_reasons == frozenset()
    finally:
        controller.stop_logical_runtime()


# --- the change filter -------------------------------------------------------------------------------------------

def test_only_the_ui_bucket_has_no_runtime_consumer():
    assert not has_runtime_consumer("ui.last_tab_key")
    assert not has_runtime_consumer("ui.dialog_geometry.width")
    assert not has_runtime_consumer("ui")
    for key in ("widgets.clock.enabled", "display.sharpen_downscale", "sources.folders", "timing.interval",
                "uifoo.bar", "something.unknown"):
        assert has_runtime_consumer(key), key


def test_the_filter_lists_only_runtime_keys_sorted_and_unique():
    keys = ["ui.last_tab_index", "timing.interval", "ui.last_tab_key", "timing.interval", "accessibility.x"]
    assert keys_needing_runtime_rebuild(keys) == ["accessibility.x", "timing.interval"]
    assert keys_needing_runtime_rebuild(["ui.a", "ui.b"]) == []
    assert keys_needing_runtime_rebuild([]) == []


def _store(tmp_path):
    return JsonSettingsStore(storage_path=tmp_path / "settings.json", profile="TestL1Session")


def test_the_store_observer_sees_exact_keys_including_silent_writes_and_stops_when_removed(tmp_path):
    store = _store(tmp_path)
    seen = []
    remove = store.observe_changes(lambda keys, previous: seen.append(sorted(keys)))
    store.setValue("ui.last_tab_key", "synthetic")
    store.setValue("timing.interval", 17)
    store.setValue("timing.interval", 17)             # unchanged: not a change, not observed
    assert seen == [["ui.last_tab_key"], ["timing.interval"]]
    remove()
    store.setValue("timing.interval", 18)
    assert seen == [["ui.last_tab_key"], ["timing.interval"]]


def test_an_open_and_close_that_writes_nothing_records_no_key(tmp_path):
    store = _store(tmp_path)
    store.setValue("timing.interval", 9)
    seen = []
    remove = store.observe_changes(lambda keys, previous: seen.extend(keys))
    try:
        store.value("timing.interval")
        store.value("ui.last_tab_key", "")
        assert seen == [] and keys_needing_runtime_rebuild(seen) == []
        store.setValue("ui.last_tab_key", "x")
        assert seen == ["ui.last_tab_key"] and keys_needing_runtime_rebuild(seen) == []
        store.setValue("sources.folders", ["synthetic"])
        assert keys_needing_runtime_rebuild(seen) == ["sources.folders"]
    finally:
        remove()


# --- the route ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("dashboard", [False, True], ids=["saver", "dashboard"])
@pytest.mark.parametrize("diagnostic", [False, True], ids=["release", "diagnostic"])
@pytest.mark.parametrize("desktop", ["Default", "Winlogon", None])
def test_interactive_products_share_admission_and_excluded_routes_stay_legacy(
        monkeypatch, dashboard, diagnostic, desktop):
    import core.build_profile
    import core.dashboard
    import core.diagnostics.lifecycle_window as lifecycle_window
    from core.windows import desktop_context
    from engine import engine_handlers, settings_session
    import engine.runtime_destruction as destruction

    events = []
    native_check = desktop_context.is_interactive_user_desktop
    monkeypatch.setattr(desktop_context, "is_interactive_user_desktop",
                        lambda: native_check(SimpleNamespace(current_thread_desktop_name=lambda: desktop)))
    monkeypatch.setattr(core.dashboard, "is_dashboard_build", lambda: dashboard)
    monkeypatch.setattr(core.build_profile, "_DIAGNOSTIC_BUILD", False)
    if diagnostic:
        core.build_profile.activate_diagnostic_build()
    monkeypatch.setattr(settings_session, "open_session", lambda *a, **kw: events.append("session"))
    monkeypatch.setattr(engine_handlers, "log_lifecycle_resource_snapshot", lambda *a, **kw: None)
    monkeypatch.setattr(engine_handlers, "_record_diagnostic_stage", lambda *a, **kw: None)
    monkeypatch.setattr(lifecycle_window, "open_window", lambda *a, **kw: None)
    monkeypatch.setattr(destruction, "continue_after_runtime_destruction", lambda *a, **kw: events.append("barrier"))
    manager = SimpleNamespace(cancel_custom_layout_session=lambda: False, wake_media_runtime=lambda: None)
    engine = SimpleNamespace(display_manager=manager, _display_initialized=True,
                             _settings_session=None, _settings_dialog_active=False,
                             _pending_runtime_destruction_barrier=None,
                             stop=lambda **kw: events.append("stop"))
    engine_handlers.on_settings_requested(engine)
    assert events == (["session"] if desktop == "Default" and not diagnostic else ["stop", "barrier"])

def test_the_session_route_needs_a_live_display_manager(monkeypatch):
    import core.build_profile
    from core.windows import desktop_context
    monkeypatch.setattr(desktop_context, "is_interactive_user_desktop", lambda: True)
    from engine import settings_session

    def engine(**kw):
        base = dict(display_manager=SimpleNamespace(), _display_initialized=True, _settings_session=None)
        base.update(kw)
        return SimpleNamespace(**base)

    monkeypatch.setattr(core.build_profile, "_DIAGNOSTIC_BUILD", False)
    assert settings_session.use_session_route(engine()) is True
    assert settings_session.use_session_route(engine(display_manager=None)) is False
    assert settings_session.use_session_route(engine(_display_initialized=False)) is False


def test_unreadable_build_flavour_logs_legacy_route_without_admitting(monkeypatch, caplog):
    from core import build_profile
    from engine import settings_session

    def broken_identity():
        raise RuntimeError("flavour unavailable")

    monkeypatch.setattr(build_profile, "is_diagnostic_build", broken_identity)
    engine = SimpleNamespace(display_manager=SimpleNamespace(), _display_initialized=True)
    with caplog.at_level("ERROR"):
        assert not settings_session.use_session_route(engine)
    failure = next(r for r in caplog.records if "unreadable build flavour" in r.getMessage())
    assert "existing Settings route" in failure.getMessage() and failure.exc_info


def test_abort_without_a_session_is_a_no_op():
    from engine import settings_session as s

    s.abort_session(SimpleNamespace(_settings_session=None))        # (an abort with a session: test_settings_session_state_machine)


# --- the store's observer contract (audit E) ---------------------------------------------------------------------

def test_a_load_tells_observers_with_the_reload_sentinel(tmp_path):
    from core.settings.session_changes import STORE_RELOADED

    store = _store(tmp_path)
    store.setValue("timing.interval", 5)
    store.sync()
    seen = []
    remove = store.observe_changes(lambda keys, previous: seen.append(list(keys)))
    try:
        store.load()
    finally:
        remove()
    assert seen == [[STORE_RELOADED]]                              # `_notify_observers_locked([STORE_RELOADED])` in load
    assert keys_needing_runtime_rebuild(seen[0]) == [STORE_RELOADED]    # the sentinel has a runtime consumer: a rebuild


def test_an_observer_that_raises_never_leaves_a_change_unmarked(tmp_path, monkeypatch):
    from core.settings import json_store

    store = _store(tmp_path)
    store.sync()
    failures = []
    monkeypatch.setattr(json_store.logger, "exception", lambda *a, **k: failures.append(a))

    def bad(_keys, _previous):
        raise RuntimeError("observer failed")
    remove = store.observe_changes(bad)
    try:
        store.setValue("timing.interval", 11)                      # does not raise
    finally:
        remove()
    assert store.value("timing.interval") == 11
    assert store._dirty is True                                    # the try/except in _notify_observers_locked
    assert len(failures) == 1                                      # and the failure is logged


# --- state the runtime reads that never touches the store (audit D) ----------------------------------------------

def _notes_after(mark):
    from core.settings.session_changes import outside_store_changes_since
    return outside_store_changes_since(mark)


def _carried_after(mark):
    from core.settings.session_changes import outside_store_changes_renewal_carries
    return outside_store_changes_renewal_carries(mark)


def test_changing_the_active_widget_theme_is_no_longer_a_note_the_session_compares_it():
    import dataclasses
    from core.settings.session_changes import outside_store_change_mark
    from ui.widget_theme_active import DEFAULT_DARK_WIDGET_THEME, get_active_widget_theme, set_active_widget_theme

    original = get_active_widget_theme()
    other = dataclasses.replace(DEFAULT_DARK_WIDGET_THEME, name="Session Test Theme")
    try:
        mark = outside_store_change_mark()
        assert set_active_widget_theme(original) is False
        assert _notes_after(mark) == []
        assert set_active_widget_theme(other) is True
        assert _notes_after(mark) == []        # judged by identity at the close (test_settings_session_l2_journal), not noted
    finally:
        set_active_widget_theme(original)


def test_replacing_the_widget_theme_catalogue_is_no_longer_a_note_the_session_compares_it():
    import dataclasses
    from pathlib import Path
    from core.settings.session_changes import outside_store_change_mark
    from ui import widget_theme_catalog as cat

    original = cat.get_current_widget_theme_catalog()
    try:
        mark = outside_store_change_mark()
        cat.set_current_widget_theme_catalog(original)
        assert _notes_after(mark) == []
        cat.set_current_widget_theme_catalog(dataclasses.replace(original, canonical_default_path=Path("session-test")))
        assert _notes_after(mark) == []        # judged by identity at the close (test_settings_session_l2_journal), not noted
    finally:
        cat.set_current_widget_theme_catalog(original)


def test_writing_a_new_visualizer_preset_file_is_noted(tmp_path, monkeypatch):
    from core.settings import visualizer_preset_file as vpf
    from core.settings.session_changes import outside_store_change_mark

    monkeypatch.setattr(vpf, "check_preset_write_target", lambda *a, **k: None)
    mark = outside_store_change_mark()
    vpf.write_new_preset_file("bubble", tmp_path / "preset_9_session.json", {"preset_index": 9})
    assert _notes_after(mark) == ["visualizer preset file written: preset_9_session.json"]
    assert _carried_after(mark)                     # R-288: the renewal reads the catalogue as a rebuild would


def test_patching_a_curated_preset_file_is_noted_and_a_no_change_save_is_not(tmp_path, monkeypatch):
    import json
    from core.settings import visualizer_preset_file as vpf
    from core.settings import visualizer_presets as vp
    from core.settings.session_changes import outside_store_change_mark

    path = tmp_path / "preset_1.json"
    path.write_text(json.dumps({"mode": "bubble", "preset_index": 0}, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setattr(vp, "get_preset_file_path", lambda mode, index: path)
    monkeypatch.setattr(vp, "resolve_preset_payload_settings", lambda mode, payload: {})
    monkeypatch.setattr(vp, "replace_preset_from_saved_payload", lambda *a, **k: True)
    monkeypatch.setattr(vpf, "check_preset_write_target", lambda *a, **k: None)
    mark = outside_store_change_mark()
    assert vpf.save_changes_to_preset("bubble", 0, {}).written is False
    assert _notes_after(mark) == []
    assert vpf.save_changes_to_preset("bubble", 0, {}, starting_view={"yaw": 1}).written is True
    assert _notes_after(mark) == ["visualizer preset catalogue replaced: bubble 0"]     # the note in save_changes_to_preset
    assert _carried_after(mark)                     # R-288: a Studio's Save To Preset keeps the compositor


def test_importing_a_visualizer_preset_tree_is_noted(tmp_path, monkeypatch):
    from core.settings import visualizer_preset_transfer as transfer
    from core.settings import visualizer_presets as vp
    from core.settings.session_changes import outside_store_change_mark

    monkeypatch.setattr(transfer, "replace_curated_visualizer_preset_tree", lambda source, root: {})
    monkeypatch.setattr(vp, "reload_presets", lambda *a, **k: None)
    mark = outside_store_change_mark()
    transfer._replace_curated_tree(tmp_path, target_root=tmp_path)
    assert _notes_after(mark) == ["visualizer preset tree replaced by an import"]
    assert _carried_after(mark)


def test_notes_outside_the_store_are_counted_without_being_kept_for_the_life_of_the_process():
    from core.settings import session_changes as sc

    mark = sc.outside_store_change_mark()
    kept = sc._outside_recent.maxlen
    for index in range(kept * 3):
        sc.note_runtime_state_changed_outside_store(f"note {index}")
    since = sc.outside_store_changes_since(mark)
    assert len(sc._outside_recent) == kept                    # nothing accumulates per note
    assert since and len(since) <= kept + 1                   # still a rebuild reason, however many were made
    assert since[-1] == f"note {kept * 3 - 1}"
    assert sc.outside_store_changes_since(sc.outside_store_change_mark()) == []


def test_whether_the_renewal_carries_the_notes_holds_past_the_kept_reasons():
    """R-288: the position of the latest note the renewal does not carry decides, never the bounded reasons: a note it
    does not carry pushed out of them by carried ones still refuses, and carried ones alone never do."""
    from core.settings import session_changes as sc

    mark = sc.outside_store_change_mark()
    kept = sc._outside_recent.maxlen
    assert sc.outside_store_changes_renewal_carries(mark)                     # nothing noted
    for index in range(kept * 2):
        sc.note_runtime_state_changed_outside_store(f"carried {index}", renewal_carries=True)
    assert sc.outside_store_changes_renewal_carries(mark)
    sc.note_runtime_state_changed_outside_store("not carried")
    for index in range(kept * 2):
        sc.note_runtime_state_changed_outside_store(f"carried again {index}", renewal_carries=True)
    assert "not carried" not in sc.outside_store_changes_since(mark)          # out of the kept reasons
    assert not sc.outside_store_changes_renewal_carries(mark)
    assert sc.outside_store_changes_renewal_carries(sc.outside_store_change_mark())
