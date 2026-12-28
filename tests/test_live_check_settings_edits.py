"""The Settings-session live check's edit script (``tools/live_check_settings_edits.py``): the spec, each named edit
against a real ``SettingsManager``, the driver's orchestration with doubles, and the gates on synthetic cycle records
(each with its "not proven" case). Synthetic, test-owned figures only; no window is shown."""
from __future__ import annotations

import copy
import gc
import types
import weakref

import pytest

from tests.test_live_check_settings_session import MS, _cycle, _events
from tests.test_settings_chosen_visualizer_two_owners import opened, profile  # noqa: F401  (fixtures)
from tools import live_check_settings_edits as edits
from tools.live_check_settings_session import (
    SettingsSessionDriver, analyse_settings_session, parse_settings_session,
)


# --- the spec ----------------------------------------------------------------------------------------------------------

def test_edit_names_parse_with_revert_last_and_reject_unknown_or_repeated_names():
    assert edits.parse_edit_names("revert+family+dimming") == ["family", "dimming", "revert"]
    assert edits.parse_edit_names("") == []
    with pytest.raises(ValueError):
        edits.parse_edit_names("family+sparkle")
    with pytest.raises(ValueError):
        edits.parse_edit_names("family+family")


def test_the_session_spec_takes_edit_still_and_drain_and_keeps_the_old_expects():
    spec = parse_settings_session("cycles=2,edit=revert+family,expect=live,still=0,drain=250")
    assert (spec["edit"], spec["still"], spec["drain_ms"], spec["expect"]) == ("family+revert", 0, 250, "live")
    assert parse_settings_session("expect=full-stop")["edit"] == ""
    assert parse_settings_session("cycles=1")["drain_ms"] == edits.DEFAULT_DRAIN_MS


def test_pill_names_the_mode_only_the_modepill_edit_clicks():
    spec = parse_settings_session("cycles=1,edit=modepill,pill=waveform_ribbon,expect=close-apply")
    assert (spec["edit"], spec["pill"]) == ("modepill", "waveform_ribbon")
    assert parse_settings_session("cycles=1,edit=modepill,expect=close-apply")["pill"] == ""
    with pytest.raises(ValueError):
        parse_settings_session("cycles=1,edit=family,pill=waveform_ribbon,expect=rebuild")


@pytest.mark.parametrize("text", [
    "expect=live",                                    # an edit expectation needs an edit script
    "edit=family",                                    # an edit script needs an edit expectation
    "edit=family,expect=preserved",
    "edit=look,expect=live",                          # a held edit is not live
    "edit=family,expect=close-apply",
    "edit=family+unknown,expect=rebuild",             # unknown stands alone
    "edit=unknown+look,expect=rebuild",
    "edit=unknown+revert,expect=rebuild",
    "edit=revert,expect=live",                        # nothing to revert
    "edit=family,expect=live,negative=rebuild",
    "edit=family,expect=live,exit=1",
    "edit=family,expect=live,drain=-5",
])
def test_inconsistent_edit_specs_are_refused(text):
    with pytest.raises(ValueError):
        parse_settings_session(text)


@pytest.mark.parametrize("text", [
    "edit=family+chrome+dimming,expect=live", "edit=look+otherlook,expect=close-apply", "edit=unknown,expect=rebuild",
    "edit=modepill,expect=close-apply",
    "edit=look+revert,expect=close-apply", "edit=unknown+revert,expect=live", "edit=family+revert,expect=live",
])
def test_the_consistent_edit_specs_parse(text):
    assert parse_settings_session(text)["edit"]


def test_derive_value_moves_from_the_stored_value_and_never_stays_put():
    assert edits.derive_value(True) is False and edits.derive_value(False) is True
    colour = edits.derive_value([10, 20, 30, 40])
    assert colour != [10, 20, 30, 40] and colour[1:] == [20, 30, 40] and all(isinstance(c, int) for c in colour)
    assert edits.derive_value([250, 1, 2]) != [250, 1, 2]                    # wraps instead of overflowing
    assert edits.derive_value(0.45, bounds=(0.0, 1.0), delta=0.1) == 0.55
    assert edits.derive_value(0.95, bounds=(0.0, 1.0), delta=0.1) == 0.85    # up would leave the bounds
    assert edits.derive_value(95, bounds=(0, 100), delta=10) == 85
    assert edits.derive_value("b", options=["a", "b", "c"]) == "a"
    with pytest.raises(edits.EditUnavailable):
        edits.derive_value("b")


# --- each named edit against the real manager --------------------------------------------------------------------------

REAL_EDITS = ("family", "chrome", "dimming", "look", "otherlook", "unknown", "capability", "mode")


@pytest.mark.parametrize("name", REAL_EDITS)
def test_a_named_edit_derives_from_the_stored_value_and_writes_one_change_set(name, settings_manager):
    first = edits.make_edit(name, settings_manager)
    assert "error" not in first, first
    key = first["key"]
    assert first["old"] != first["new"] and first["changed"] is True
    assert settings_manager.get(key) == first["new"] == first["stored_after"]
    assert first["revisions_moved"] == 1 and first["write_batches"] == 1
    assert first["observed_keys"] and all(key == k or key.startswith(k + ".") for k in first["observed_keys"])
    # Derived from what is stored NOW: the second edit starts from the first one's new value, so it is not a fixed target.
    second = edits.make_edit(name, settings_manager)
    assert second["key"] == key and second["old"] == first["new"] and second["new"] != first["new"]


def test_family_picks_an_enabled_family_and_fails_closed_when_none_is(settings_manager):
    settings_manager.set("widgets.clock.enabled", False)
    record = edits.make_edit("family", settings_manager)
    assert record["key"] != "widgets.clock.color" and record["key"].endswith(".color")
    for family in ("clock", "media", "weather", "reddit", "gmail"):
        settings_manager.set(f"widgets.{family}.enabled", False)
    marker = settings_manager._store_state_revision()
    refused = edits.make_edit("family", settings_manager)
    assert "no enabled" in refused["error"] and "key" not in refused
    assert settings_manager._store_state_revision() == marker                 # nothing was written


def test_mode_edit_uses_canonical_activation_and_backend_admission(settings_manager, monkeypatch):
    from core.settings import visualizer_mode_registry as registry

    active = [d.mode_id for d in registry.iter_all_visualizer_mode_descriptors() if registry.is_mode_active(d.mode_id)]
    first, second, third = active[:3]
    settings_manager.set("widgets.spotify_visualizer.mode", first)
    settings_manager.set("widgets.spotify_visualizer.mode_activation", registry.build_visualizer_mode_activation([first, second, third]))
    monkeypatch.setattr(registry, "is_mode_available_on_backend", lambda mode: mode == third)
    record = edits.make_edit("mode", settings_manager)
    assert record["new"] == third and record["changed"] and record["revisions_moved"] == 1
    monkeypatch.setattr(registry, "is_mode_available_on_backend", lambda mode: False)
    marker = settings_manager._store_state_revision()
    assert "no other admitted" in edits.make_edit("mode", settings_manager)["error"]
    assert settings_manager._store_state_revision() == marker


def test_capability_toggles_the_canonical_family_switch_twice(settings_manager):
    first = edits.make_edit("capability", settings_manager)
    second = edits.make_edit("capability", settings_manager)
    assert first["key"] == "widgets.family_activation.clocks"
    assert second["old"] is first["new"] and second["new"] is first["old"]
    assert first["write_batches"] == second["write_batches"] == 1


def test_look_is_a_leaf_of_the_current_mode_and_otherlook_of_another(settings_manager):
    from engine.settings_live_apply import visualizer_leaf_belongs_to_mode as belongs

    mode = settings_manager.get("widgets.spotify_visualizer.mode")
    look = edits.make_edit("look", settings_manager)
    other = edits.make_edit("otherlook", settings_manager)
    prefix = "widgets.spotify_visualizer."
    assert look["key"].startswith(prefix) and belongs(look["key"][len(prefix):], mode)
    assert other["key"].startswith(prefix) and not belongs(other["key"][len(prefix):], mode)
    assert other["mode"] != mode == look["mode"]


def test_look_follows_a_changed_current_mode(settings_manager):
    from engine.settings_live_apply import visualizer_leaf_belongs_to_mode as belongs

    modes = edits._registered_modes()
    current = settings_manager.get("widgets.spotify_visualizer.mode")
    target = next(m for m in modes if m != current)
    settings_manager.set("widgets.spotify_visualizer.mode", target)
    record = edits.make_edit("look", settings_manager)
    assert record["mode"] == target and belongs(record["key"].rsplit(".", 1)[1], target)


def test_unknown_is_unknown_to_the_classifier_but_consumed_at_runtime(settings_manager):
    from core.settings.session_changes import keys_needing_runtime_rebuild
    from engine.settings_live_apply import classify_changes

    record = edits.make_edit("unknown", settings_manager)
    section = "widgets.clock"
    assert keys_needing_runtime_rebuild([section])
    start = {**settings_manager.get(section), record["key"].rsplit(".", 1)[1]: record["old"]}
    plan, _why = classify_changes({section: (start, dict(settings_manager.get(section)))})
    assert plan is None


def test_chrome_dimming_and_family_are_the_classifiers_live_groups(settings_manager):
    from engine.settings_live_apply import CHROME, FAMILY, HUD_DIMMING, classify_changes

    chrome = edits.make_edit("chrome", settings_manager)
    dimming = edits.make_edit("dimming", settings_manager)
    family = edits.make_edit("family", settings_manager)
    assert chrome["key"].startswith("widgets.global.") and dimming["key"] == "accessibility.dimming.opacity"
    start = {chrome["key"].rsplit(".", 1)[1]: chrome["old"]}
    now = {chrome["key"].rsplit(".", 1)[1]: chrome["new"]}
    assert classify_changes({"widgets.global": ({**settings_manager.get("widgets.global"), **start},
                                                {**settings_manager.get("widgets.global"), **now})})[0].groups == {CHROME}
    assert classify_changes({"accessibility.dimming.opacity": (dimming["old"], dimming["new"])})[0].groups == {HUD_DIMMING}
    family_section = family["key"].rsplit(".", 1)[0]
    now_section = dict(settings_manager.get(family_section))
    plan, why = classify_changes({family_section: ({**now_section, "color": family["old"]}, now_section)})
    assert plan is not None and plan.groups == {FAMILY}, why


def test_a_write_that_the_store_does_not_take_is_reported_not_changed(settings_manager, monkeypatch):
    monkeypatch.setattr(type(settings_manager), "set", lambda self, key, value, **kw: None)
    record = edits.make_edit("dimming", settings_manager)
    assert record["changed"] is False


# --- revert through the product's own function -------------------------------------------------------------------------

class _Engine:
    """A weak-referenceable engine double (the driver holds its engine by weak reference)."""

    def __init__(self, **fields):
        self.__dict__.update(fields)


def _session_engine(manager):
    from engine.settings_session import OPEN, SettingsSession

    session = SettingsSession(1, "dialog-1", "", 0.0, id(manager), 0)
    session.state = OPEN
    session._remove_observer = manager.observe_store_changes(session.record)
    session.observed = True
    return _Engine(_settings_session=session, settings_manager=manager), session


def test_revert_calls_the_products_revert_for_the_session_and_the_store_returns(settings_manager, qt_app):
    engine, session = _session_engine(settings_manager)
    try:
        record = edits.make_edit("dimming", settings_manager)
        assert "accessibility.dimming.opacity" in session.journal
        result = edits.revert_edit(engine)
        assert result == {"name": "revert", "reverted": True, "reason": "", "unrestored": []}
        assert settings_manager.get("accessibility.dimming.opacity") == record["old"]
    finally:
        session.stop_observing()


def test_revert_without_an_open_session_is_a_recorded_refusal():
    result = edits.revert_edit(types.SimpleNamespace(_settings_session=None, settings_manager=None))
    assert result["reverted"] is False and "no open Settings session" in result["reason"]


def test_session_view_is_plain_data_of_the_sessions_bookkeeping(settings_manager):
    engine, session = _session_engine(settings_manager)
    try:
        session.live_applies, session.live_failed = 2, ""
        session.presented = {"widgets.clock": {}}
        session.live_outstanding = {"widgets.spotify_visualizer"}
        view = edits.session_view(engine)
        assert view["live_applies"] == 2 and view["presented"] == ["widgets.clock"]
        assert view["outstanding"] == ["widgets.spotify_visualizer"] and view["blocked"] is None
        assert edits.session_view(types.SimpleNamespace(_settings_session=None)) == {"session": None}
    finally:
        session.stop_observing()


# --- the driver's orchestration (doubles for the engine and the stills) ------------------------------------------------

class _Stills:
    def __init__(self, window="window"):
        self.window, self.grabs, self.stills = window, [], []

    def _window(self, _engine):
        return self.window

    def grab(self, window, at, k):
        self.grabs.append((window, at, k))
        self.stills.append({"at": at, "k": k, "saved": True, "size": [4, 3]})

    def finish(self):
        pass


def _driver(spec_text, manager):
    spec = parse_settings_session(spec_text)
    driver = SettingsSessionDriver(spec, began=0.0, state_path=None, memory=lambda: {})
    engine, session = _session_engine(manager)
    engine.real_session = session
    driver._engine_ref = weakref.ref(engine)
    driver._current = {"index": 0, "browsed": []}
    driver.cycles.append(driver._current)
    driver._stills = _Stills()
    driver.scheduled = []
    driver._later = lambda ms, callback: driver.scheduled.append((ms, callback))
    return driver, engine, session


def _run_scheduled(driver):
    while driver.scheduled:
        _ms, callback = driver.scheduled.pop(0)
        if getattr(callback, "func", None) is not None and callback.func.__name__ == "_close":
            return callback
        callback()
    return None


def test_the_driver_makes_the_edits_waits_for_the_drain_and_reads_the_session(settings_manager, qt_app):
    driver, engine, session = _driver("cycles=1,edit=dimming+revert,expect=live,drain=123,dwell=77", settings_manager)
    try:
        driver._begin_edits(0, ["dimming", "revert"], 77)
        record = driver._current["edits"]
        assert [m["name"] for m in record["made"]] == ["dimming"] and driver.scheduled[0][0] == 123
        _run_scheduled(driver)
        assert record["after_drain"]["journal"] == ["accessibility.dimming.opacity"]
        assert record["revert"]["reverted"] is True and record["after_revert"]["journal"] == []
        assert sorted(record["stills"]) == ["open", "reverted"] and record["stills"]["open"]["at"] == 1001.0
        assert driver._stills.grabs == [("window", 1001.0, 0), ("window", 1002.0, 0)]
        driver._current["index"] = 2
        driver._still(engine, driver._current, "after")
        assert driver._current["edits"]["stills"]["after"]["file"] == "stills/still_3003s_0.png"
        assert driver.scheduled == [] or driver.scheduled[0][0] == 77            # the close is the dwell away
    finally:
        session.stop_observing()


def test_the_driver_takes_no_stills_when_asked_not_to_and_records_a_missing_window(settings_manager, qt_app):
    driver, engine, session = _driver("cycles=1,edit=dimming,expect=live,still=0", settings_manager)
    try:
        driver._begin_edits(0, ["dimming"], 10)
        _run_scheduled(driver)
        assert driver._current["edits"]["stills"] == {} and driver._stills.grabs == []
        driver.spec["still"] = 1
        driver._stills.window = None
        driver._still(engine, driver._current, "open")
        assert "no live Quick display window" in driver._current["edits"]["stills"]["open"]["error"]
    finally:
        session.stop_observing()


def test_observed_park_and_activation_calls_are_recorded_with_the_phase(monkeypatch):
    from engine.displays_pause import DisplaysPause
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    monkeypatch.setattr(DisplaysPause, "apply_pause_state", lambda _displays, _state, _previous: True)  # the real name

    class Manager:
        def _on_image_displayed(self, *a): ...

    class Owner(QuickDisplayVisualizerOwner):
        def __init__(self):
            pass

        def _request_visualizer_activation(self, **kwargs):
            return kwargs["target_mode"] in ("bubble", "target")

    class Engine:
        def initialize(self, *a): ...
        def _freeze_revealed_generation(self): ...

    class Policy:
        def freeze_stable_generation(self): ...
        def thaw_for_runtime_retirement(self): ...

    class Scene:
        def set_transition_run(self, run): ...

    class Barrier:
        def _run_continuation(self): ...
        def _on_timeout(self): ...

    module = types.SimpleNamespace(decide_close=lambda *a, **k: (False, False, []))
    driver = SettingsSessionDriver({"cycles": 1}, began=0.0, state_path=None, memory=lambda: {})
    try:
        driver.install(engine_class=Engine, policy_class=Policy, barrier_class=Barrier, scene_class=Scene,
                       manager_class=Manager, session_module=module, owner_class=Owner)
        driver._current = {}
        driver.phase = "open"
        from engine.pause_owner import PAUSE_SETTINGS_SESSION, PauseState
        DisplaysPause(Manager()).apply_pause_state(PauseState(), PauseState(reasons=frozenset({PAUSE_SETTINGS_SESSION})))
        driver.phase = "closing"
        activation = {"settings_model": 1, "resolved_activation": 1, "technical_cache": {},
                      "logical_kwargs": {}, "presentation_kwargs": {}}
        Owner().request_preset_change("bubble", **activation)
        Owner().request_mode_change(target_mode="target", **activation)
        current = driver._current
        assert [(c["parked"], c["phase"]) for c in current["park_calls"]] == [(False, "open")]
        assert [(c["layer"], c["phase"], c["result"]) for c in current["activation_calls"]] == [
            ("owner", "closing", True), ("owner", "closing", True)]
        assert current["activation_calls"][0]["mode"] == "bubble" and driver._owner_hooked
        assert current["activation_calls"][1]["mode"] == "target" and driver._mode_owner_hooked
        assert current["activation_calls"][1]["kind"] == "mode"
    finally:
        if driver._gc_callback in gc.callbacks:
            gc.callbacks.remove(driver._gc_callback)


# --- the gates on synthetic cycles -------------------------------------------------------------------------------------

def _made(name, key, root, **extra):
    return {"name": name, "key": key, "old": 1, "new": 2, "changed": True, "observed_keys": [root], "revisions_moved": 1,
            "write_batches": 1, **extra}


FAMILY = _made("family", "widgets.clock.color", "widgets.clock")
DIMMING = _made("dimming", "accessibility.dimming.opacity", "accessibility.dimming.opacity")
CHROME = _made("chrome", "widgets.global.widget_opacity_adjust", "widgets.global")
LOOK = _made("look", "widgets.spotify_visualizer.bubble_x", "widgets.spotify_visualizer", mode="bubble")
OTHER = _made("otherlook", "widgets.spotify_visualizer.spectrum_x", "widgets.spotify_visualizer", mode="spectrum")
UNKNOWN = _made("unknown", "widgets.clock.show_seconds", "widgets.clock")


def _view(presented=(), outstanding=(), applies=0, failed="", journal=()):
    return {"session": True, "state": "open", "live_applies": applies, "live_failed": failed, "live_disabled": failed,
            "presented": list(presented), "outstanding": list(outstanding), "blocked": None, "journal": list(journal),
            "revert_blocker": ""}


def _edit_cycle(index, made, *, names=None, drain=None, revert=None, after_revert=None, decision="keep", reasons=(),
                replaced=False, activations=(), parks=True, observed=True):
    base = 20_000 * MS + index * 8_000 * MS
    cycle = _cycle(index, base, change=replaced)
    if replaced:
        for part in ("engine_runtime_generation", "manager_runtime_generation"):
            cycle["after"]["counters"][part] = 4
    cycle["close_decision"] = {"decision": decision, "reasons": list(reasons), "sources_changed": False}
    if parks:
        cycle["park_calls"] = [{"parked": True, "phase": "requested"}, {"parked": False, "phase": "closing"}]
    cycle["activation_calls"] = list(activations)
    cycle["edits"] = {"names": names or [m["name"] for m in made], "made": made, "after_drain": drain,
                      "revert": revert, "after_revert": after_revert, "activation_observed": observed,
                      "stills": {label: {"at": 1000.0 * (index + 1) + slot, "file": f"stills/still_{slot}.png"}
                                 for label, slot in (("open", 1), ("after", 3))}}
    return cycle


def _stills(cycles):
    return [{"at": e["at"], "saved": True, "size": [8, 6]} for c in cycles
            for e in c.get("edits", {}).get("stills", {}).values()]


def _analyse(cycles, expect, *, edit, trace=True, stills="auto", **spec_extra):
    spec = {"cycles": len(cycles), "expect": expect, "edit": edit, "negative": "", "still": 1, **spec_extra}
    state = {"cycles": cycles, "events": [], "gc_slow_collections": [], "popups": [], "window_swaps": {},
             "stills": _stills(cycles) if stills == "auto" else stills}
    return analyse_settings_session(state, spec=spec, returncode=0, trace_events=_events(cycles) if trace is True else trace,
                                    samples=None)


def _statuses(summary):
    return {gate: entry["status"] for gate, entry in summary["gates"]["verdicts"].items()}


def _two(builder):
    return [builder(index) for index in range(2)]


OWNER_AT_CLOSE = {"layer": "owner", "phase": "closing", "result": True, "mode": "bubble"}


def _live(index):
    return _edit_cycle(index, [FAMILY, DIMMING], drain=_view(["widgets.clock", "accessibility.dimming.opacity"], applies=1))


def _closeapply(index, **kw):
    """A held look edit: the close renews the Visualizer (no activation on an owner; a manager-layer call is ignored)."""
    return _edit_cycle(index, [LOOK], drain=_view(outstanding=["widgets.spotify_visualizer"]),
                       activations=[{"layer": "manager", "phase": "closing", "result": True}], **kw)


def _rebuild(index):
    return _edit_cycle(index, [UNKNOWN], drain=_view(outstanding=["widgets.clock"]), decision="rebuild",
                       reasons=["widgets.clock"], replaced=True)


def test_a_live_cycle_passes_every_gate_and_records_what_was_made():
    summary = _analyse(_two(_live), "live", edit="family+dimming")
    assert summary["failures"] == [] and set(_statuses(summary).values()) == {"pass"}
    assert set(_statuses(summary)) == {"edits_made", "while_open", "visualizer_parked", "close", "stills"}
    row = summary["cycles"][0]
    assert [e["key"] for e in row["edits"]] == ["widgets.clock.color", "accessibility.dimming.opacity"]
    assert row["after_drain"]["live_applies"] == 1 and row["generation"] == (3, 3)


def test_capability_is_held_while_open_then_keeps_the_generation_without_activation():
    capability = _made("capability", "widgets.family_activation.clocks", "widgets.family_activation", old=True, new=False)
    cycle = _edit_cycle(0, [capability], drain=_view(outstanding=["widgets.family_activation"]))
    assert _analyse([cycle], "close-apply", edit="capability")["failures"] == []
    cycle["edits"]["after_drain"] = _view(["widgets.family_activation"], applies=1)
    assert _statuses(_analyse([cycle], "close-apply", edit="capability"))["while_open"] == "fail"


def test_a_record_without_the_renewed_owners_mode_is_not_proven():
    mode = _made("mode", "widgets.spotify_visualizer.mode", "widgets.spotify_visualizer", old="a", new="b")
    cycle = _edit_cycle(0, [mode], drain=_view(outstanding=["widgets.spotify_visualizer"]))
    result = _analyse([cycle], "close-apply", edit="mode")
    assert _statuses(result)["close"] == "not_proven"
    assert any("NOT PROVEN close" in failure for failure in result["failures"])


@pytest.mark.parametrize("running, status", [("b", "pass"), ("a", "fail")])
def test_a_mode_edit_passes_only_when_the_renewed_owner_runs_the_new_mode(running, status):
    mode = _made("mode", "widgets.spotify_visualizer.mode", "widgets.spotify_visualizer", old="a", new="b")
    cycle = _edit_cycle(0, [mode], drain=_view(outstanding=["widgets.spotify_visualizer"]))
    cycle["after"]["displays"][0]["render_identity"] = {"mode_id": running}
    assert _statuses(_analyse([cycle], "close-apply", edit="mode"))["close"] == status


def _pill_cycle(index, *, stored, chosen, view=None, preset_row=1, stored_preset=1, running=None, looked=True, outstanding=(),
                before=(1, [10.0, 20.0, 300.0, 60.0]), after=(1, [10.0, 20.0, 300.0, 60.0])):
    """A ``modepill`` cycle: the visit's entry view over the stored mode, the page the pill showed (nothing written until
    the close), the renewed owner and the Visualizer's display and card geometry before the session and after the close."""
    pill = {"name": "modepill", "key": "widgets.spotify_visualizer.mode", "old": stored, "new": chosen, "mode": chosen,
            "looked": looked, "stored_after": stored, "observed_keys": [], "view_after": {"page": "mode", "mode_id": chosen},
            "entry": {"stored_mode": stored, "stored_preset": stored_preset, "preset_row": preset_row,
                      "view": view if view is not None else {"page": "mode", "mode_id": stored}}}
    cycle = _edit_cycle(index, [pill], drain=_view(outstanding=outstanding))
    for side, (screen, geometry) in (("before", before), ("after", after)):
        row = cycle[side]["displays"][0]
        row["screen_index"], row["visualizer_card"] = screen, {"geometry": geometry}
    cycle["after"]["displays"][0]["render_identity"] = {"mode_id": running or chosen}
    return cycle


def test_a_pill_choice_passes_with_the_entry_view_the_renewed_mode_and_the_placement_kept():
    """Operator, 8 Dec: Settings opens on the live mode and preset; another mode chosen there runs after the close at
    the same placement; the next visit opens on the choice."""
    cycles = [_pill_cycle(0, stored="shockwave_grid", chosen="waveform_ribbon"),
              _pill_cycle(1, stored="waveform_ribbon", chosen="bubble")]
    statuses = _statuses(_analyse(cycles, "close-apply", edit="modepill"))
    assert {statuses[g] for g in ("entry_view", "placement", "close", "edits_made", "while_open")} == {"pass"}


@pytest.mark.parametrize("change, gate", [
    ({"view": {"page": "mode", "mode_id": "bubble"}}, "entry_view"),       # the 8 Dec defect: another mode's page
    ({"preset_row": 0}, "entry_view"),                                      # the preset row is not the stored one
    ({"running": "shockwave_grid"}, "close"),                               # the renewal kept the old mode
    ({"after": (0, [10.0, 20.0, 300.0, 60.0])}, "placement"),               # another display
    ({"after": (1, [0.0, 20.0, 300.0, 60.0])}, "placement"),                # another rect
    ({"looked": False}, "edits_made"),                                      # the click itself chose the mode
    ({"outstanding": ["widgets.spotify_visualizer"]}, "while_open"),        # the session holds a mode nobody chose yet
])
def test_a_pill_cycle_fails_its_gate_on_each_fault(change, gate):
    cycle = _pill_cycle(0, stored="shockwave_grid", chosen="waveform_ribbon", **change)
    assert _statuses(_analyse([cycle], "close-apply", edit="modepill"))[gate] == "fail"


def test_the_pill_edit_looks_at_a_page_and_leaves_the_store_to_the_close(opened):  # noqa: F811
    """Over the real dialog; the control clicks a pill that stores the mode at once, as it did until 26 December."""
    dialog, tab, manager = opened("bubble")
    looked = edits.make_pill_edit(dialog, manager, "spectrum")
    assert looked["looked"] and looked["stored_after"] == "bubble" and looked["entry"]["view"]["mode_id"] == "bubble"
    tab._mode_pills["shockwave_grid"].clicked.connect(
        lambda: manager.set("widgets.spotify_visualizer.mode", "shockwave_grid"))
    assert not edits.make_pill_edit(dialog, manager, "shockwave_grid")["looked"]


def test_a_later_visit_must_find_the_previous_choice_stored():
    cycles = [_pill_cycle(0, stored="shockwave_grid", chosen="waveform_ribbon"),
              _pill_cycle(1, stored="shockwave_grid", chosen="bubble")]     # the choice did not survive the close
    assert _statuses(_analyse(cycles, "close-apply", edit="modepill"))["entry_view"] == "fail"


def test_a_pill_cycle_without_a_recorded_placement_is_not_proven():
    cycle = _pill_cycle(0, stored="shockwave_grid", chosen="waveform_ribbon")
    cycle["after"]["displays"][0]["visualizer_card"] = None
    assert _statuses(_analyse([cycle], "close-apply", edit="modepill"))["placement"] == "not_proven"


def test_a_live_edit_that_was_held_or_failed_while_open_fails():
    held = _analyse([_edit_cycle(0, [FAMILY], drain=_view(outstanding=["widgets.clock"]))], "live", edit="family")
    assert _statuses(held)["while_open"] == "fail"
    failed = _analyse([_edit_cycle(0, [DIMMING], drain=_view(["accessibility.dimming.opacity"], applies=1, failed="refused"))],
                      "live", edit="dimming")
    assert _statuses(failed)["while_open"] == "fail"


def test_a_live_close_that_rebuilds_or_activates_fails():
    rebuilt = _edit_cycle(0, [FAMILY], drain=_view(["widgets.clock"], applies=1), decision="rebuild", reasons=["x"], replaced=True)
    assert _statuses(_analyse([rebuilt], "live", edit="family"))["close"] == "fail"
    activated = _edit_cycle(0, [FAMILY], drain=_view(["widgets.clock"], applies=1), activations=[OWNER_AT_CLOSE])
    assert _statuses(_analyse([activated], "live", edit="family"))["close"] == "fail"


def test_chrome_is_recorded_applied_or_failed_and_a_failed_apply_must_rebuild():
    applied = _analyse([_edit_cycle(0, [CHROME], drain=_view(["widgets.global"], applies=1))], "live", edit="chrome")
    assert applied["failures"] == [] and applied["cycles"][0]["chrome_outcome"] == "applied"
    refused = _edit_cycle(0, [CHROME], drain=_view(outstanding=["widgets.global"], applies=1, failed="a bound family has no live entry"),
                          decision="rebuild", reasons=["widgets.global", "<a live apply failed: x>"], replaced=True)
    summary = _analyse([refused], "live", edit="chrome")
    assert summary["failures"] == [] and summary["cycles"][0]["chrome_outcome"].startswith("failed")
    kept = copy.deepcopy(refused)
    kept["close_decision"]["decision"] = "keep"
    kept["after"] = copy.deepcopy(kept["before"])
    assert _statuses(_analyse([kept], "live", edit="chrome"))["close"] == "fail"


def test_chrome_that_shows_nothing_in_the_session_is_not_proven():
    summary = _analyse([_edit_cycle(0, [CHROME], drain=_view())], "live", edit="chrome")
    assert _statuses(summary)["while_open"] == "not_proven" and any(f.startswith("NOT PROVEN") for f in summary["failures"])


def test_a_close_apply_cycle_passes_with_a_renewed_owner_and_no_activation_at_close():
    summary = _analyse(_two(_closeapply), "close-apply", edit="look")
    assert summary["failures"] == [] and set(_statuses(summary).values()) == {"pass"}


def test_look_applied_while_open_an_activation_at_close_or_a_kept_owner_fails():
    applied = _edit_cycle(0, [LOOK], drain=_view(["widgets.spotify_visualizer"], applies=1))
    assert _statuses(_analyse([applied], "close-apply", edit="look"))["while_open"] == "fail"
    activated = _closeapply(0)
    activated["activation_calls"].append(OWNER_AT_CLOSE)
    assert _statuses(_analyse([activated], "close-apply", edit="look"))["close"] == "fail"
    kept = _closeapply(0)
    kept["after"]["displays"][0].update({key: kept["before"]["displays"][0][key] for key in
                                         ("visualizer_owner", "runtime_controller", "engine_worker_link")})
    assert _statuses(_analyse([kept], "close-apply", edit="look"))["close"] == "fail"       # a warm resume
    counted = _edit_cycle(0, [LOOK], drain=_view(outstanding=["widgets.spotify_visualizer"], applies=1))
    assert _statuses(_analyse([counted], "close-apply", edit="look"))["while_open"] == "fail"


def test_otherlook_passes_with_no_activation_and_fails_with_one():
    clean = _edit_cycle(0, [OTHER], drain=_view(outstanding=["widgets.spotify_visualizer"]),
                        activations=[{"layer": "manager", "phase": "closing", "result": True}])
    assert _analyse([clean], "close-apply", edit="otherlook")["failures"] == []
    noisy = _edit_cycle(0, [OTHER], drain=_view(outstanding=["widgets.spotify_visualizer"]), activations=[OWNER_AT_CLOSE])
    assert _statuses(_analyse([noisy], "close-apply", edit="otherlook"))["close"] == "fail"


def test_a_rebuild_cycle_passes_and_fails_when_the_generation_is_kept_or_no_reason_names_the_key():
    assert _analyse(_two(_rebuild), "rebuild", edit="unknown")["failures"] == []
    kept = _edit_cycle(0, [UNKNOWN], drain=_view(outstanding=["widgets.clock"]))
    assert _statuses(_analyse([kept], "rebuild", edit="unknown"))["close"] == "fail"
    unnamed = _edit_cycle(0, [UNKNOWN], drain=_view(outstanding=["widgets.clock"]), decision="rebuild",
                          reasons=["something.else"], replaced=True)
    assert _statuses(_analyse([unnamed], "rebuild", edit="unknown"))["close"] == "fail"
    applied = _edit_cycle(0, [UNKNOWN], drain=_view(["widgets.clock"], applies=1), decision="rebuild",
                          reasons=["widgets.clock"], replaced=True)
    assert _statuses(_analyse([applied], "rebuild", edit="unknown"))["while_open"] == "fail"


def _reverted(index, **kw):
    revert = kw.pop("revert", {"name": "revert", "reverted": True, "reason": "", "unrestored": []})
    after = kw.pop("after_revert", _view(applies=2))
    return _edit_cycle(index, [FAMILY], names=["family", "revert"], drain=_view(["widgets.clock"], applies=1),
                       revert=revert, after_revert=after, **kw)


def test_a_revert_cycle_keeps_the_generation_and_activates_nothing():
    assert _analyse(_two(_reverted), "live", edit="family+revert")["failures"] == []
    look = _edit_cycle(0, [LOOK], names=["look", "revert"], drain=_view(outstanding=["widgets.spotify_visualizer"]),
                       revert={"name": "revert", "reverted": True, "reason": "", "unrestored": []}, after_revert=_view())
    assert _analyse([look], "close-apply", edit="look+revert")["failures"] == []
    activated = copy.deepcopy(look)
    activated["activation_calls"] = [OWNER_AT_CLOSE]
    assert _statuses(_analyse([activated], "close-apply", edit="look+revert"))["close"] == "fail"


def test_a_refused_or_partial_revert_or_outstanding_state_after_it_fails():
    refused = _reverted(0, revert={"name": "revert", "reverted": False, "reason": "no open Settings session", "unrestored": []})
    assert _statuses(_analyse([refused], "live", edit="family+revert"))["revert"] == "fail"
    partial = _reverted(0, revert={"name": "revert", "reverted": True, "reason": "", "unrestored": ["widgets.clock"]})
    assert _statuses(_analyse([partial], "live", edit="family+revert"))["revert"] == "fail"
    pending = _reverted(0, after_revert=_view(outstanding=["widgets.clock"]))
    assert _statuses(_analyse([pending], "live", edit="family+revert"))["revert"] == "fail"
    missing = _reverted(0, after_revert=None)
    assert _statuses(_analyse([missing], "live", edit="family+revert"))["revert"] == "not_proven"


def test_unparking_or_activating_while_open_fails_and_a_missing_record_is_not_proven():
    cycle = _live(0)
    cycle["park_calls"].insert(1, {"parked": False, "phase": "open"})
    assert _statuses(_analyse([cycle], "live", edit="family+dimming"))["visualizer_parked"] == "fail"
    activated = _live(0)
    activated["activation_calls"] = [{"layer": "owner", "phase": "open", "result": True}]
    assert _statuses(_analyse([activated], "live", edit="family+dimming"))["visualizer_parked"] == "fail"
    unrecorded = _live(0)
    del unrecorded["park_calls"]
    assert _statuses(_analyse([unrecorded], "live", edit="family+dimming"))["visualizer_parked"] == "not_proven"


def test_a_visualizer_that_keeps_working_in_the_frame_trace_fails_and_no_trace_is_not_proven():
    cycles = _two(_live)
    assert _statuses(_analyse(cycles, "live", edit="family+dimming", trace=_events(cycles, park=False)))[
        "visualizer_parked"] == "fail"
    summary = _analyse(cycles, "live", edit="family+dimming", trace=None)
    assert _statuses(summary)["visualizer_parked"] == "not_proven" and summary["failures"]


def test_edits_that_were_not_made_or_did_not_move_the_value_fail_and_a_missing_script_is_not_proven():
    unmoved = _edit_cycle(0, [{**FAMILY, "changed": False, "stored_after": 1}], drain=_view(["widgets.clock"], applies=1))
    summary = _analyse([unmoved], "live", edit="family")
    assert _statuses(summary)["edits_made"] == "fail" and _statuses(summary)["close"] == "not_proven"
    errored = _edit_cycle(0, [{"name": "family", "error": "no enabled ordinary family with a colour leaf"}], drain=_view())
    assert _statuses(_analyse([errored], "live", edit="family"))["edits_made"] == "fail"
    two_sets = _edit_cycle(0, [{**FAMILY, "revisions_moved": 2}], drain=_view(["widgets.clock"], applies=1))
    assert _statuses(_analyse([two_sets], "live", edit="family"))["edits_made"] == "fail"
    bare = _live(0)
    del bare["edits"]
    assert _statuses(_analyse([bare], "live", edit="family+dimming"))["edits_made"] == "not_proven"
    short = _edit_cycle(0, [FAMILY], names=["family", "dimming"], drain=_view(["widgets.clock"], applies=1))
    assert _statuses(_analyse([short], "live", edit="family+dimming"))["edits_made"] == "not_proven"


def test_no_session_view_or_no_close_decision_is_not_proven():
    no_view = _edit_cycle(0, [FAMILY], drain={"session": None})
    assert _statuses(_analyse([no_view], "live", edit="family"))["while_open"] == "not_proven"
    no_decision = _live(0)
    del no_decision["close_decision"]
    assert _statuses(_analyse([no_decision], "live", edit="family+dimming"))["close"] == "not_proven"
    nothing_recorded = _edit_cycle(0, [FAMILY], drain=_view())
    assert _statuses(_analyse([nothing_recorded], "live", edit="family"))["while_open"] == "not_proven"


def test_stills_must_be_read_back_and_saved_or_are_not_proven_and_still_zero_skips_them():
    cycles = _two(_live)
    summary = _analyse(cycles, "live", edit="family+dimming", stills=[])
    assert _statuses(summary)["stills"] == "not_proven" and summary["failures"]
    errored = _two(_live)
    errored[0]["edits"]["stills"]["open"]["error"] = "no live Quick display window to read back"
    assert _statuses(_analyse(errored, "live", edit="family+dimming"))["stills"] == "fail"
    unsaved = [{**s, "saved": False, "error": "TimeoutError()"} for s in _stills(cycles)]
    assert _statuses(_analyse(cycles, "live", edit="family+dimming", stills=unsaved))["stills"] == "not_proven"
    saved = _analyse(cycles, "live", edit="family+dimming")
    claims = [row["detail"] for row in saved["gates"]["verdicts"]["stills"]["evidence"]]
    assert claims and all("saved" in c and "Visualizer scene only" in c and "no widgets or dimming" in c for c in claims)
    skipped = _analyse(cycles, "live", edit="family+dimming", stills=[], still=0)
    assert "stills" not in _statuses(skipped) and skipped["failures"] == []


def test_general_run_failures_still_fail_an_edit_run():
    cycles = _two(_live)
    state = {"cycles": cycles, "events": [], "gc_slow_collections": [], "popups": [{"title": "Reset"}], "window_swaps": {},
             "stills": _stills(cycles)}
    spec = {"cycles": 3, "expect": "live", "edit": "family+dimming", "negative": "", "still": 1}
    summary = analyse_settings_session(state, spec=spec, returncode=0, trace_events=_events(cycles), samples=None)
    assert any("only 2 of 3 cycles" in f for f in summary["failures"]) and any("popup" in f for f in summary["failures"])


def test_the_parent_forwards_the_edit_spec_to_the_runner_unchanged():
    from tools.visualizer_live_check import _session_text

    spec = parse_settings_session("cycles=2,edit=chrome+family+revert,expect=live,still=0,drain=250")
    assert parse_settings_session(_session_text(spec)) == spec
    plain = parse_settings_session("expect=full-stop")
    assert parse_settings_session(_session_text(plain)) == plain
