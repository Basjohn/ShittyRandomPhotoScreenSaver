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
    PARK_REASON_SETTINGS_SESSION,
    PARK_REASONS,
)

REASONS = (PARK_REASON_SETTINGS_SESSION, PARK_REASON_DISPLAY_POWER, PARK_REASON_COVERED)


def _parked(owner) -> bool:
    return not owner.display_power_on


def test_the_reasons_are_exactly_the_three_ruled_ones():
    assert set(PARK_REASONS) == {"settings_session", "display_power", "covered"}


@pytest.mark.parametrize("order", list(itertools.permutations(REASONS)))
def test_reasons_compose_in_every_add_and_clear_order(order):
    """Parked exactly while any reason is present; resumed only when the last one clears, in any order."""
    for clear_order in itertools.permutations(REASONS):
        engine = _Engine()
        owner, controller = _owner(engine)
        try:
            for index, reason in enumerate(order):
                owner.set_park_reason(reason, True)
                assert _parked(owner), (order, index)
            assert owner.park_reasons == frozenset(REASONS)
            assert engine.refs == 0                                  # capture released once, whatever the count
            for index, reason in enumerate(clear_order):
                owner.set_park_reason(reason, False)
                assert _parked(owner) == (index < len(clear_order) - 1), (order, clear_order, index)
            assert owner.park_reasons == frozenset()
            assert engine.refs == 1                                  # re-acquired exactly once on the last clear
        finally:
            controller.stop_logical_runtime()


def test_adding_a_present_reason_and_clearing_an_absent_one_change_nothing():
    engine = _Engine()
    owner, controller = _owner(engine)
    try:
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False) is False       # absent: nothing
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True) is True
        events = list(engine.events)
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True) is False        # present: nothing
        assert engine.events == events and engine.refs == 0
        assert owner.set_park_reason(PARK_REASON_DISPLAY_POWER, True) is False           # a second reason: no 2nd release
        assert owner.park_reasons == frozenset({PARK_REASON_SETTINGS_SESSION, PARK_REASON_DISPLAY_POWER})
        assert engine.events == events
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False) is False       # still parked by power
        assert _parked(owner) and engine.refs == 0
        assert owner.set_park_reason(PARK_REASON_DISPLAY_POWER, False) is True
        assert not _parked(owner) and engine.refs == 1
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
        owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, False)
        assert _parked(owner) and engine.refs == 0           # composed: still parked for display power
        owner.set_display_power(True)
        assert not _parked(owner) and engine.refs == 1
    finally:
        controller.stop_logical_runtime()


def test_a_single_boolean_is_the_failing_control():
    """The rejected design: one flag. The same sequence resumes while the displays are still off."""

    class SingleBoolean:
        parked = False

        def set(self, on: bool) -> None:
            self.parked = on

    flag = SingleBoolean()
    flag.set(True)               # Settings opens
    flag.set(True)               # displays go off
    flag.set(False)              # Settings closes
    assert flag.parked is False  # it resumed although the displays are off: the defect the reason set prevents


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
        assert owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True) is False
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
    remove = store.observe_changes(lambda keys: seen.append(sorted(keys)))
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
    remove = store.observe_changes(seen.extend)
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

def test_the_session_route_needs_the_dashboard_build_and_a_live_display_manager(monkeypatch):
    import core.dashboard
    from engine import settings_session

    def engine(**kw):
        base = dict(display_manager=SimpleNamespace(), _display_initialized=True, _settings_session=None)
        base.update(kw)
        return SimpleNamespace(**base)

    monkeypatch.setattr(core.dashboard, "is_dashboard_build", lambda: True)
    assert settings_session.use_session_route(engine()) is True
    assert settings_session.use_session_route(engine(display_manager=None)) is False
    assert settings_session.use_session_route(engine(_display_initialized=False)) is False
    monkeypatch.setattr(core.dashboard, "is_dashboard_build", lambda: False)
    assert settings_session.use_session_route(engine()) is False        # the saver, CONFIG and Standard stay legacy


def test_session_is_open_only_while_opening_or_open():
    from engine import settings_session as s

    for state, expected in ((s.OPENING, True), (s.OPEN, True), (s.CLOSING, False), (s.ABORTED, False)):
        assert s.session_is_open(SimpleNamespace(_settings_session=SimpleNamespace(state=state))) is expected
    assert s.session_is_open(SimpleNamespace(_settings_session=None)) is False


def test_abort_without_a_session_is_a_no_op_and_with_one_ends_it_without_a_close_decision(monkeypatch):
    from engine import settings_session as s
    from engine import engine_handlers as h
    from ui import settings_owner

    s.abort_session(SimpleNamespace(_settings_session=None))                      # nothing to do
    calls = []
    monkeypatch.setattr(h, "_retire_settings_service_leases", lambda eng, gen: calls.append(("leases", gen)))
    monkeypatch.setattr(settings_owner, "set_owner_window", lambda w: calls.append(("owner", w)))
    barrier = SimpleNamespace(cancel_for_terminal_shutdown=lambda: calls.append("barrier"))
    session = SimpleNamespace(state=s.OPEN, dialog=None, dialog_generation=987654, serial=1, barrier=barrier,
                              stop_observing=lambda: calls.append("stop"))
    eng = SimpleNamespace(_settings_session=session)
    try:
        s.abort_session(eng)
    except Exception as exc:     # the abort may touch more of the engine than this double; report which
        pytest.fail(f"abort_session needs more of the engine than the double provides: {exc!r}")
    assert session.state == s.ABORTED and eng._settings_session is None
    assert "stop" in calls and ("owner", None) in calls and ("leases", 987654) in calls and "barrier" in calls
