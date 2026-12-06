"""The Settings-session live check's analyzer: gates pass on a clean synthetic record and fail, one named failure each,
on every fault the gate table lists. Synthetic, test-owned figures only (no preset, no default value)."""
from __future__ import annotations

import copy

import pytest

from tools.live_check_settings_session import (
    analyse_settings_session, parse_settings_session, publish_to_swap_ms, visualizer_activity,
)

MS = 1_000_000
SPEC = {"cycles": 3, "expect": "preserved", "negative": ""}


def _display(screen=0, token=1):
    return {"screen_index": screen, "unit": 10 + token, "runtime": 20 + token, "window": 30 + token, "hwnd": 40 + token,
            "window_object": 50 + token, "scene_controller": 60 + token, "presenter": 70 + token,
            "visualizer_owner": 80 + token, "runtime_controller": 90 + token, "engine_worker_link": 100 + token,
            "background_items": [110 + token], "native": {"enabled": True}}


def _snapshot(token=1, marker=(5, 7), private=500.0, tracked=100_000, frozen=900_000, generation=3, dialog_left=None):
    return {"displays": [_display(0, token)],
            "process": {"engine": 1, "settings_manager": 2, "application_services": 3, "display_manager": 4 + token,
                        "gc_policy": 5, "beat_engine": 6, "audio_capture_owner": 7, "engine_worker_retirements": 0,
                        "child_processes": [(900, "worker", 1.0)]},
            "counters": {"engine_runtime_generation": generation, "manager_runtime_generation": generation,
                         "store_change_marker": list(marker), "settings_dialog_active": False, "settings_session": None},
            "memory": {"rss_mb": private + 100.0, "private_mb": private},
            "ownership": {"scheduled_by_generation": dialog_left or {}, "queued_by_generation": {},
                          "resources_by_dialog_generation": 0},
            "gc": {"tracked": tracked, "frozen": frozen, "collections": [10, 5, 2]},
            "windows_total": {"gui_windows": 4, "top_level_widgets": 3, "all_widgets": 40},
            "dialog_ref_alive": False, "dialogs_alive": 0}


def _census(timers=6):
    return {"native_qt": {"app_tree_qobjects": 900, "top_level_widgets": 3, "all_widgets": 40, "windows": 4,
                          "children_by_class": {"QTimer": timers}},
            "retired_survivors": {}}


def _renew(after, index):
    """The exit's gentle partial rebuild (operator, 6 Dec): the close keeps the compositor and replaces the Visualizer
    owner, its controller and its engine-worker link (and retires the old link)."""
    for row in after["displays"]:
        for key in ("visualizer_owner", "runtime_controller", "engine_worker_link"):
            row[key] = row[key] + 1_000 * (index + 1)
    after["process"]["engine_worker_retirements"] += 1


def _cycle(index, base_ns, *, change=False, marker_after=(5, 7), private_after=500.0):
    before, after = _snapshot(), _snapshot(token=2 if change else 1, marker=marker_after, private=private_after)
    if not change:
        _renew(after, index)
    opened = _snapshot()
    opened["dialogs_alive"] = 1
    opened["windows"] = [{"screen": 0, "native": {"enabled": True}}]
    return {"index": index, "completed": True, "before": before, "open": opened, "after": after, "census": _census(),
            "dialog": {"generation": f"g{index}", "modal": True, "native": {}}, "dialog_at_close": f"g{index}",
            "request_perf_ns": base_ns, "open_perf_ns": base_ns + 100 * MS, "close_perf_ns": base_ns + 4_000 * MS,
            "settled_perf_ns": base_ns + 6_000 * MS, "total_ms": 6000.0}


def _events(cycles, *, park=True, stale=False, slow_after=False):
    """A 60 fps Visualizer with a gap while parked, then a current (or stale) first frame after each close."""
    events, revision = [], 0
    def frame(ts, rev):
        events.extend([(ts, 1, 0, rev, 0), (ts + 2 * MS, 4, 0, rev, 0), (ts + 6 * MS, 6, 0, rev, 0)])
    parked = [(c["open_perf_ns"], c["close_perf_ns"]) for c in cycles]
    t, end = 0, cycles[-1]["settled_perf_ns"] + 14_000 * MS
    while t < end:
        if not (park and any(a <= t < b for a, b in parked)):
            revision += 1
            frame(t, revision)
        t += 16 * MS
    if stale:
        events.append((cycles[0]["close_perf_ns"] + 1 * MS, 4, 0, 1, 0))     # an old revision consumed first
        events.sort()
    if slow_after:
        events = [(ts, k, s, r, a) if ts < cycles[-1]["settled_perf_ns"] or k != 6 else (ts + 12 * MS, k, s, r, a)
                  for ts, k, s, r, a in events]
        events.sort()
    return events


def _swaps(cycles, *, stop_during_open=False, stop_after_close=False):
    """The display window's own frameSwapped stamps: 60/s throughout, none while any dialog is open, or none from a
    cycle's close to its settle."""
    done = [c for c in cycles if "settled_perf_ns" in c]
    end = done[-1]["settled_perf_ns"] + 14_000 * MS
    spans = [(c["open_perf_ns"], c["close_perf_ns"]) for c in done]
    after = [(c["close_perf_ns"], c["settled_perf_ns"]) for c in done]
    return {1: [t for t in range(0, end, 16 * MS)
                if not (stop_during_open and any(a <= t < b for a, b in spans))
                and not (stop_after_close and any(a <= t < b for a, b in after))]}


def _state(cycles, gc_slow=(), events=(), window_swaps="default"):
    swaps = _swaps(cycles) if window_swaps == "default" else window_swaps
    return {"cycles": cycles, "events": list(events), "gc_slow_collections": list(gc_slow), "popups": [],
            "window_swaps": swaps}


def _run(cycles, spec=None, **kwargs):
    events = _mixed_gc_events(cycles) if (spec or {}).get("mix") else ()
    return analyse_settings_session(_state(cycles, events=events, window_swaps=kwargs.get("window_swaps", "default")),
                                    spec=spec or SPEC, returncode=0,
                                    trace_events=kwargs.get("trace_events", _events(cycles)), samples=None)


def _with_z(cycle, **z):
    z = {"owner_is_display": True, "dialog_owner": 7, "z_order_top_first": ["dialog", "display:7"],
         "foreground_is": "other", **z}
    cycle["z"] = z
    return cycle


def _clean():
    return [_cycle(i, 20_000 * MS + i * 8_000 * MS) for i in range(3)]


def test_mixed_spec_is_bounded_and_owns_each_recipe():
    from tools.live_check_settings_session import MIXED_RECIPES

    spec = parse_settings_session("mix=1,still=0")
    assert spec["cycles"] == len(MIXED_RECIPES) <= 10
    assert parse_settings_session(f"mix=1,cycles={len(MIXED_RECIPES)}") == parse_settings_session("mix=1")
    for suffix in ("cycles=10", "negative=rebuild", "edit=look,expect=close-apply", "exit=1", "control=1", "mix=2"):
        with pytest.raises(ValueError):
            parse_settings_session("mix=1," + suffix)


def _mixed_cycles():
    from tests.test_live_check_settings_edits import _closeapply, _edit_cycle, _made, _view, _rebuild
    from tools.live_check_settings_session import MIXED_RECIPES

    cycles = []
    for index, recipe in enumerate(MIXED_RECIPES):
        name = recipe["name"]
        if name == "appearance":
            cycle = _closeapply(index)
        elif name.startswith("capability-"):
            new = name == "capability-on"
            made = _made("capability", "widgets.family_activation.clocks", "widgets.family_activation", old=not new, new=new)
            cycle = _edit_cycle(index, [made], drain=_view(outstanding=["widgets.family_activation"]))
        elif name == "mode":
            made = _made("mode", "widgets.spotify_visualizer.mode", "widgets.spotify_visualizer", old="a", new="b")
            cycle = _edit_cycle(index, [made], drain=_view(outstanding=["widgets.spotify_visualizer"]))
            cycle["after"]["displays"][0]["render_identity"] = {"mode_id": "b"}      # the renewed owner's mode
        elif name == "forced-rebuild":
            cycle = _rebuild(index)
        else:
            cycle = _cycle(index, 20_000 * MS + index * 8_000 * MS)
        cycle["recipe"] = dict(recipe)
        if recipe["edit"]:
            cycle["writes_observed"] = True
            cycle["writes"] = {"open": [key for made in cycle["edits"]["made"] for key in made["observed_keys"]]}
        if name == "runtime-edit":
            cycle["runtime_edit"] = {"started": True, "active_before_request": True, "active_at_open": False,
                                     "owner": 77, "owner_at_open": 77}
        cycles.append(cycle)
    return cycles


def test_mixed_private_rebuild_diagnostic_does_not_hide_the_whole_run_growth_failure():
    cycles = _mixed_cycles()
    cycles[6]["after"]["memory"]["private_mb"] += 700
    result = _run(cycles, parse_settings_session("mix=1,still=0"))
    diagnostic = result["gates"]["A1"]["private_diagnostics"]
    assert diagnostic["kept_slope_mb_per_cycle"] == 0
    assert result["gates"]["A1"]["private_slope_mb_per_cycle"] > 0.3
    assert any("private memory grows" in failure for failure in result["failures"])


def test_mixed_run_reuses_edit_and_nochange_gates_and_records_honest_resource_gaps():
    cycles = _mixed_cycles()
    result = _run(cycles, parse_settings_session("mix=1,still=0"))
    assert result["failures"] == []
    assert result["expect"] == "mixed"
    assert result["acceptance"]["scope"] == "implemented_gates"
    assert result["acceptance"]["resource_proof"] == "incomplete"
    assert {"gpu_total_bytes", "beat_engine_instances", "capture_instances"} <= set(result["acceptance"]["missing"])
    fallback = result["gates"]["recipes"][-2]
    assert fallback["identity_negative_control"] == {"identities_preserved": False, "detected": True}
    assert fallback["gates"]["verdicts"]["close"]["status"] == "pass"
    trend = result["gates"]["resources"]
    assert trend["warmed"]["tracked"] == cycles[0]["after"]["gc"]["tracked"]
    assert trend["cycles"][-1]["delta_from_warm"]["tracked"] == 0
    assert trend["cycles"][-1]["after"]["threads"] is None
    assert "threads" in trend["cycles"][-1]["missing"]
    assert trend["cycles"][-1]["instance_count_status"] == "not_proven"


@pytest.mark.parametrize("phase", ["requested", "open", "closing"])
def test_mixed_edited_cycle_rejects_unrelated_runtime_writes_in_every_phase(phase):
    cycles = _mixed_cycles()
    # The per-edit observer captured only the declared Visualizer write. The outer cycle observer also sees this.
    cycles[1]["writes"].setdefault(phase, []).append("accessibility.dimming.opacity")
    result = _run(cycles, parse_settings_session("mix=1,still=0"))
    assert any("runtime writes outside the declared recipe edits" in failure and phase in failure
               for failure in result["failures"])
    assert result["cycles"][1]["unattributed_runtime_writes"] == {phase: ["accessibility.dimming.opacity"]}


def test_mixed_attribution_accepts_canonical_root_and_leaf_notifications_but_requires_outer_observer():
    cycles = _mixed_cycles()
    expected_leaf = cycles[1]["edits"]["made"][0]["key"]
    cycles[1]["writes"] = {"open": [expected_leaf, "widgets.spotify_visualizer", "ui.dialog_geometry"]}
    assert _run(cycles, parse_settings_session("mix=1,still=0"))["failures"] == []
    cycles[1]["writes_observed"] = False
    result = _run(cycles, parse_settings_session("mix=1,still=0"))
    assert any("NOT PROVEN" in failure and "cycle-wide store observer" in failure for failure in result["failures"])
    assert result["acceptance"]["resource_proof"] == "incomplete"


def test_mixed_warm_cycle_allows_only_runtime_inert_ui_initialization():
    cycles = _mixed_cycles()
    cycles[0]["writes"] = {"requested": ["ui.last_tab_key", "ui.last_tab_index"], "closing": ["ui.dialog_geometry"]}
    cycles[0]["writes_observed"] = True
    cycles[0]["after"]["counters"]["store_change_marker"] = [8, 9]
    assert _run(cycles, parse_settings_session("mix=1,still=0"))["failures"] == []
    cycles[0]["writes"]["requested"].append("widgets.clock")
    assert any("writes with a runtime consumer" in failure
               for failure in _run(cycles, parse_settings_session("mix=1,still=0"))["failures"])


def test_ui_writes_after_warmup_and_unattributed_warm_revisions_still_fail():
    cycles = _mixed_cycles()
    cycles[-1]["writes"] = {"closing": ["ui.dialog_geometry"]}
    assert _run(cycles, parse_settings_session("mix=1,still=0,browse=0"))["failures"]
    cycles = _mixed_cycles()
    cycles[0]["after"]["counters"]["store_change_marker"] = [8, 9]
    assert any("with no attributed write" in failure
               for failure in _run(cycles, parse_settings_session("mix=1,still=0"))["failures"])


def test_the_first_plain_close_may_save_the_geometry_the_driver_placed_and_nothing_else():
    """The driver centres the dialog on screen N before its first show, so the first close saves that geometry."""
    cycles = _mixed_cycles()
    for cycle in cycles:
        cycle["writes"] = {}                                  # plain visits: the mixed run's edits are not part of this
    cycles[0]["writes"] = {"closing": ["ui.dialog_geometry"]}
    plain = parse_settings_session("cycles=%d,browse=0" % len(cycles))
    assert not [f for f in _run(cycles, plain)["failures"] if "wrote to the store" in f]
    cycles[0]["writes"] = {"closing": ["ui.dialog_geometry", "widgets.clock"]}
    assert any("wrote to the store {'closing': ['widgets.clock']}" in f for f in _run(cycles, plain)["failures"])
    cycles[0]["writes"], cycles[1]["writes"] = {}, {"closing": ["ui.dialog_geometry"]}
    assert any("cycle 1:" in f and "ui.dialog_geometry" in f for f in _run(cycles, plain)["failures"])  # the first close only


def _mixed_gc_events(cycles):
    events = []
    for cycle in cycles:
        index = cycle["index"]
        events.extend([{"event": "close_called", "index": index},
                       {"event": "dialog_close_accepted", "generation": cycle["dialog_at_close"]}])
        if cycle.get("recipe", {}).get("expect") == "rebuild":
            events.extend([{"event": "reveal_freeze_edge", "session_open": True, "at": 1.0},
                           {"event": "freeze", "result": True, "session_open": True, "phase": "closing", "at": 1.1}])
        else:
            events.append({"event": "collect_closed_settings_session", "ms": 5.0, "session_open": True})
        events.append({"event": "cycle_complete", "index": index})
    return events


def _mixed_gc_recovery_state():
    cycles = _mixed_cycles()
    events = _mixed_gc_events(cycles)
    slow = [{"generation": 2, "ms": 77.0, "phase": "collect_retired_generations", "session_open": True,
             "perf_ns": cycles[6]["close_perf_ns"] + MS}]
    return _state(cycles, events=events, gc_slow=slow)


def test_mixed_declared_rebuild_gc_recovery_is_distinct_from_the_seven_kept_closes():
    state = _mixed_gc_recovery_state()
    result = analyse_settings_session(state, spec=parse_settings_session("mix=1,still=0"), returncode=0,
                                      trace_events=_events(state["cycles"]))
    assert result["failures"] == []
    gc_gate = result["gates"]["A9"]
    assert gc_gate["close_collections_ms"] == [5.0] * 7
    assert gc_gate["slow_collections_while_open"] == 0
    assert gc_gate["declared_rebuild_recovery"]["cycles"] == [6]
    assert gc_gate["declared_rebuild_recovery"]["slow_collections"][0]["ms"] == 77.0


@pytest.mark.parametrize("fault", ["freeze-open", "freeze-before-accepted-close", "slow-open", "wrong-slow-phase",
                                  "kept-freeze", "kept-close-too-slow", "missing-kept-collection", "all-collections-missing",
                                  "wrong-close-generation"])
def test_mixed_rebuild_gc_exclusion_cannot_hide_open_gc_or_kept_close_faults(fault):
    state = _mixed_gc_recovery_state()
    events, cycles = state["events"], state["cycles"]
    close = next(i for i, event in enumerate(events) if event["event"] == "close_called" and event["index"] == 6)
    if fault in ("freeze-open", "freeze-before-accepted-close", "kept-freeze"):
        position = close if fault == "freeze-open" else close + 1 if fault == "freeze-before-accepted-close" else 2
        events.insert(position, {"event": "freeze", "result": True, "session_open": True, "at": 0.5,
                                 "phase": "open" if fault == "freeze-open" else "closing"})
    elif fault == "slow-open":
        state["gc_slow_collections"][0]["perf_ns"] = cycles[6]["close_perf_ns"] - MS
    elif fault == "wrong-slow-phase":
        state["gc_slow_collections"][0]["phase"] = "open"
    elif fault == "kept-close-too-slow":
        from tools.live_check_settings_session import CLOSE_COLLECTION_LIMIT_MS
        next(event for event in events if event["event"] == "collect_closed_settings_session")["ms"] = CLOSE_COLLECTION_LIMIT_MS
    elif fault == "missing-kept-collection":
        events.remove(next(event for event in events if event["event"] == "collect_closed_settings_session"))
    elif fault == "all-collections-missing":
        events[:] = [event for event in events if event["event"] != "collect_closed_settings_session"]
    else:
        events[close + 1]["generation"] = "wrong-dialog"
    result = analyse_settings_session(state, spec=parse_settings_session("mix=1,still=0"), returncode=0,
                                      trace_events=_events(cycles))
    assert result["gates"]["A9"]["failures"]
    if fault == "all-collections-missing":
        assert any("0 close collections for 7 kept closes" in failure for failure in result["gates"]["A9"]["failures"])


def test_a_worker_revision_restart_is_attributed_to_its_current_publish():
    from tools.live_check_settings_session import _gate_resume_and_pacing

    cycles = _clean()
    events = _events(cycles)
    reset = cycles[-1]["close_perf_ns"]
    first_revision = next(rev for ts, kind, _s, rev, *_r in events if kind == 1 and ts >= reset)
    events = [(ts, kind, screen, rev if ts < reset else rev - first_revision + 1, *rest)
              for ts, kind, screen, rev, *rest in events]
    failures, gates = [], {"A1": {}}
    _gate_resume_and_pacing(cycles, events, [], gates, failures.append)
    assert failures == []
    assert all(row["revision_published_after_close"] for row in gates["A1"]["resume"])
    assert max(publish_to_swap_ms(events, reset, events[-1][0])) == 6.0


@pytest.mark.parametrize("fault", ["missing-recipe", "missing-edit", "kept-fallback", "edit-never-active",
                                  "edit-not-canceled", "mode-wrong-target", "capability-wrong-direction",
                                  "final-write", "park-broken", "warm-tracked-growth"])
def test_mixed_actions_and_shared_gates_cannot_silently_pass(fault):
    cycles = _mixed_cycles()
    if fault == "missing-recipe":
        del cycles[1]["recipe"]
    elif fault == "missing-edit":
        del cycles[1]["edits"]
    elif fault == "kept-fallback":
        cycles[-2]["after"] = copy.deepcopy(cycles[-2]["before"])
    elif fault == "edit-never-active":
        cycles[5]["runtime_edit"]["active_before_request"] = False
    elif fault == "edit-not-canceled":
        cycles[5]["runtime_edit"]["active_at_open"] = True
    elif fault == "mode-wrong-target":
        cycles[4]["after"]["displays"][0]["render_identity"] = {"mode_id": "wrong"}
    elif fault == "capability-wrong-direction":
        cycles[2]["edits"]["made"][0]["new"] = True
    elif fault == "final-write":
        cycles[-1]["writes"] = {"open": ["widgets.clock"]}
    elif fault == "park-broken":
        cycles[1]["park_calls"].append({"parked": False, "phase": "open"})
    else:
        from tools.live_check_settings_session import TRACKED_RETURN_TOLERANCE
        cycles[-1]["before"]["gc"]["tracked"] += TRACKED_RETURN_TOLERANCE + 1
        cycles[-1]["after"]["gc"]["tracked"] += TRACKED_RETURN_TOLERANCE + 1
    assert _run(cycles, parse_settings_session("mix=1,still=0"))["failures"]


def test_runtime_edit_recipe_starts_the_display_managers_real_owner_and_records_refusal():
    from types import SimpleNamespace
    from tools.live_check_settings_session import SettingsSessionDriver

    owner = SimpleNamespace(is_active=False)
    seen = []
    display = object()
    def start(unit):
        seen.append(unit)
        owner.is_active = True
        return True
    manager = SimpleNamespace(displays=[display], _quick_custom_layout_owner=owner,
                              _start_quick_custom_layout_session=start)
    record = {}
    SettingsSessionDriver._start_runtime_edit(SimpleNamespace(display_manager=manager), record)
    assert seen == [display] and record["runtime_edit"]["active_before_request"] is True
    manager.displays = []
    record = {}
    SettingsSessionDriver._start_runtime_edit(SimpleNamespace(display_manager=manager), record)
    assert "no display" in record["runtime_edit"]["error"]


def test_parse_takes_keys_and_rejects_unknown_ones():
    spec = parse_settings_session("cycles=7,dwell=400,reopen=1,negative=freeze,expect=full-stop")
    assert (spec["cycles"], spec["dwell_ms"], spec["reopen"], spec["negative"], spec["expect"]) == (
        7, 400, 1, "freeze", "full-stop")
    with pytest.raises(ValueError):
        parse_settings_session("cycles=2,speed=3")
    with pytest.raises(ValueError):
        parse_settings_session("negative=nothing")


def test_clean_record_passes_every_gate():
    summary = _run(_clean())
    assert summary["failures"] == []
    assert summary["gates"]["verdicts"] == {"A1": True, "A9": True}


def test_a_replaced_display_window_fails_a1():
    cycles = _clean()
    cycles[1] = _cycle(1, cycles[1]["request_perf_ns"], change=True)
    assert any("identities differ after the close" in f for f in _run(cycles)["failures"])


def test_a_moved_settings_revision_fails_a1():
    cycles = _clean()
    cycles[2] = _cycle(2, cycles[2]["request_perf_ns"], marker_after=(6, 8))
    assert any("revisions moved" in f for f in _run(cycles)["failures"])


def test_a_visualizer_that_keeps_running_while_open_fails_a1():
    cycles = _clean()
    failures = _run(cycles, trace_events=_events(cycles, park=False))["failures"]
    assert any("not parked" in f for f in failures)


def test_a_stale_first_frame_after_resume_fails_a1():
    cycles = _clean()
    failures = _run(cycles, trace_events=_events(cycles, stale=True))["failures"]
    assert any("stale" in f for f in failures)


def _with_exit_fade_out(cycles, *, stale_until_ms, finished_ms=600):
    """Each close fades the old layer out (``fade_out_for_settings_exit``): the parked Visualizer's old revision is drawn
    from the close until ``stale_until_ms`` after it, the fade-out's end is noted at ``finished_ms``."""
    events = _events(cycles)
    for cycle in cycles:
        close = cycle["close_perf_ns"]
        cycle["exit_fade_out"] = [{"edge": "start", "result": True, "perf_ns": close + MS},
                                  {"edge": "finished", "perf_ns": close + finished_ms * MS}]
        events.extend((ts, 4, 0, 1, 0) for ts in range(close + MS, close + stale_until_ms * MS, 16 * MS))
    events.sort()
    return events


def test_the_exit_fade_outs_old_frame_is_allowed_until_the_fade_out_ends():
    cycles = _clean()
    summary = _run(cycles, trace_events=_with_exit_fade_out(cycles, stale_until_ms=640))
    assert not [f for f in summary["failures"] if "stale" in f or "current" in f]
    resume = summary["gates"]["A1"]["resume"][0]
    assert resume["stale_consumes_in_fade_out"] > 30 and resume["first_current_consume_after_close_ms"] is not None


def test_a_stale_frame_after_the_exit_fade_out_ends_fails_a1():
    cycles = _clean()
    failures = _run(cycles, trace_events=_with_exit_fade_out(cycles, stale_until_ms=900))["failures"]
    assert any("after the exit fade-out ended" in f for f in failures)


def test_pacing_that_degrades_after_the_cycles_fails_a1():
    cycles = _clean()
    failures = _run(cycles, trace_events=_events(cycles, slow_after=True))["failures"]
    assert any("publish-to-swap" in f for f in failures)


def test_private_memory_growth_fails_a1():
    cycles = _clean()
    for index, cycle in enumerate(cycles):
        cycle["after"]["memory"]["private_mb"] = 500.0 + 30.0 * (index + 1)
        cycle["before"]["memory"]["private_mb"] = 500.0 + 30.0 * index
    failures = _run(cycles)["failures"]
    assert any("private memory" in f for f in failures)


def test_a_surviving_dialog_generation_fails_a1():
    cycles = _clean()
    cycles[0]["census"]["retired_survivors"] = {"dialog:g0": {"qobject_wrappers_alive": {"SettingsDialog": 1},
                                                              "native_total": 1}}
    cycles[1]["after"]["dialog_ref_alive"] = True
    failures = _run(cycles)["failures"]
    assert any("still have objects alive" in f for f in failures) and any("still alive" in f for f in failures)


def test_a_freeze_while_open_and_a_slow_collection_fail_a9():
    cycles = _clean()
    state = _state(cycles, gc_slow=[{"ms": 31.0, "generation": 2, "phase": "open", "session_open": True}],
                   events=[{"event": "freeze", "at": 25.0, "session_open": True, "result": True, "phase": "open"}])
    summary = analyse_settings_session(state, spec=SPEC, returncode=0, trace_events=_events(cycles), samples=None)
    assert summary["gates"]["A9"]["failures"] and len(summary["gates"]["A9"]["failures"]) == 2


def test_the_reveal_freeze_inside_a_long_settle_is_judged_by_the_dialog_not_the_drivers_window():
    cycles = _clean()
    gone = {"session_open": True, "result": True, "phase": "closing", "dialog_alive": False,
            "engine_dialog_active": False}
    state = _state(cycles, events=[{"event": "reveal_freeze_edge", "at": 27.7, **gone},
                                   {"event": "freeze", "at": 27.8, **gone}])
    summary = analyse_settings_session(state, spec=SPEC, returncode=0, trace_events=_events(cycles), samples=None)
    assert not [f for f in summary["gates"]["A9"]["failures"] if "freeze" in f]
    assert summary["gates"]["A9"]["freezes_in_settle_after_the_dialog"] == 2


@pytest.mark.parametrize("alive", [{"dialog_alive": True}, {"engine_dialog_active": True}])
def test_a_freeze_while_the_dialog_can_still_be_alive_fails_a9(alive):
    cycles = _clean()
    event = {"event": "freeze", "at": 25.0, "session_open": True, "result": True, "phase": "closing",
             "dialog_alive": False, "engine_dialog_active": False, **alive}
    summary = analyse_settings_session(_state(cycles, events=[event]), spec=SPEC, returncode=0,
                                       trace_events=_events(cycles), samples=None)
    assert any("GC freeze ran" in f for f in summary["gates"]["A9"]["failures"])


def test_the_unfrozen_tracked_count_must_return_after_each_close():
    cycles = _clean()
    cycles[1]["after"]["gc"]["tracked"] = 150_000
    summary = _run(cycles)
    assert any("unfrozen tracked count" in f for f in summary["failures"])


@pytest.mark.parametrize("negative", ["rebuild", "freeze", "collect", "retain"])
def test_a_negative_control_that_no_gate_catches_fails_the_run(negative):
    summary = analyse_settings_session(_state(_clean()), spec={**SPEC, "negative": negative}, returncode=0,
                                       trace_events=_events(_clean()), samples=None)
    assert any("negative control" in f and "cannot fail" in f for f in summary["failures"])


def test_a_caught_negative_control_passes_the_run():
    cycles = _clean()
    cycles[0]["after"]["dialog_ref_alive"] = True              # the retained dialog
    summary = analyse_settings_session(_state(cycles), spec={**SPEC, "negative": "retain"}, returncode=0,
                                       trace_events=_events(cycles), samples=None)
    assert summary["failures"] == [] and summary["gates"]["negative_control"]["detected"]


def test_full_stop_expectation_requires_the_identities_to_change():
    changed = [_cycle(i, 20_000 * MS + i * 8_000 * MS, change=True) for i in range(3)]
    spec = {**SPEC, "expect": "full-stop"}
    assert _run(changed, spec=spec)["failures"] == []
    unchanged = analyse_settings_session(_state(_clean()), spec=spec, returncode=0, trace_events=None, samples=None)
    assert any("expected the full stop" in f for f in unchanged["failures"])


def test_incomplete_runs_and_exit_codes_are_failures():
    cycles = _clean()
    cycles[2] = {"index": 2, "timed_out": "closing"}
    summary = analyse_settings_session(_state(cycles), spec=SPEC, returncode=1, trace_events=None, samples=None)
    assert any("only 2 of 3 cycles" in f for f in summary["failures"]) and any("exited with code" in f for f in summary["failures"])
    assert analyse_settings_session(None, spec=SPEC, returncode=0)["failures"]


def test_trace_helpers_count_the_visualizers_work_in_a_window():
    events = [(10, 1, 0, 1, 0), (12, 4, 0, 1, 0), (16, 6, 0, 1, 0), (500, 1, 0, 2, 0)]
    assert visualizer_activity(events, 0, 100)["total"] == 3
    assert visualizer_activity(events, 100, 1000)["publishes"] == 1
    assert publish_to_swap_ms(events, 0, 100) == [pytest.approx(6e-6)]
    assert copy.deepcopy(events) == events


def test_unpark_is_a_negative_control_the_park_gate_catches():
    cycles = _clean()
    summary = analyse_settings_session(_state(cycles), spec={**SPEC, "negative": "unpark"}, returncode=0,
                                       trace_events=_events(cycles, park=False), samples=None)
    assert summary["gates"]["negative_control"]["detected"] is True
    assert "A1" in summary["gates"]["negative_control"]["gate_failed"]
    assert parse_settings_session("negative=unpark")["negative"] == "unpark"


def test_a_missing_photo_background_counter_or_one_that_never_returns_after_a_close_fails_a1():
    cycles = _clean()
    assert any("frameSwapped" in f for f in _run(cycles, window_swaps={})["failures"])
    silent = _swaps(cycles, stop_after_close=True)
    assert any("did not come back" in f for f in _run(cycles, window_swaps=silent)["failures"])


def test_no_frames_while_the_session_is_open_is_the_parked_visualizer_not_a_failure():
    # Live, Display 1, bubble (20261205_r1_repro): 0, 0 and 2 swaps while open, 76 to 85 per second with the park off
    # and before the request: the parked Visualizer is the window's only animator. Judged by the return after the close.
    cycles = _clean()
    summary = _run(cycles, window_swaps=_swaps(cycles, stop_during_open=True))
    assert not any("presented a frame" in f or "did not come back" in f for f in summary["failures"])
    assert summary["gates"]["A1"]["photo_background_open_total"] == 0


def test_a_dialog_not_owned_by_or_below_a_display_window_fails_a1():
    cycles = _clean()
    _with_z(cycles[0], owner_is_display=False, dialog_owner=None)
    assert any("not owned by a display window" in f for f in _run(cycles)["failures"])
    cycles = _clean()
    _with_z(cycles[1], z_order_top_first=["display:7", "dialog"])
    assert any("below its owner" in f for f in _run(cycles)["failures"])
    cycles = _clean()
    _with_z(cycles[2])
    assert _run(cycles)["failures"] == []


def test_runtime_key_writes_and_any_write_with_browse_zero_fail_a1():
    cycles = _clean()
    cycles[1]["writes"] = {"session": ["timing.interval"]}
    cycles[1]["writes_observed"] = True
    assert any("runtime consumer" in f for f in _run(cycles)["failures"])
    cycles = _clean()
    cycles[0]["writes"] = {"session": ["ui.last_tab_key"]}
    cycles[0]["writes_observed"] = True
    assert any("browse=0" in f for f in _run(cycles, spec={**SPEC, "browse": 0})["failures"])
    assert not any("browse=0" in f for f in _run(cycles, spec={**SPEC, "browse": 2})["failures"])


# -- a photo transition presenting while the dialog is held open ----------------------------------------------------

TRANSITION_SPEC = {**SPEC, "transition": 1}


def _held(runs=True, changed=True, swaps="default", hold=True):
    """Three clean cycles; cycle 1 held open, with a transition run inside its window and the displayed images."""
    cycles = _clean()
    if hold:
        cycles[1]["hold_ms"] = 3_000
    base = cycles[1]["open_perf_ns"]
    photo = {"runs": [], "displayed": [{"perf_ns": 1 * MS, "screen": 0, "path": "a.jpg", "session_open": False}]}
    if runs:
        photo["runs"] = [{"perf_ns": base + 1_500 * MS, "event": "start", "run_id": 7, "transition_id": "t",
                          "duration_ms": 1000, "session_open": True},
                         {"perf_ns": base + 2_500 * MS, "event": "end", "run_id": None, "transition_id": None,
                          "duration_ms": None, "session_open": True}]
        photo["displayed"].append({"perf_ns": base + 2_500 * MS, "screen": 0, "path": "b.jpg" if changed else "a.jpg",
                                   "session_open": True})
    state = _state(cycles, window_swaps=_swaps(cycles) if swaps == "default" else swaps)
    state["photo"] = photo
    return cycles, analyse_settings_session(state, spec=TRANSITION_SPEC, returncode=0, trace_events=_events(cycles),
                                            samples=None)


def test_parse_takes_the_hold_and_transition_keys():
    spec = parse_settings_session("cycles=2,hold=20000,hold_cycle=1,transition=1")
    assert (spec["hold_ms"], spec["hold_cycle"], spec["transition"]) == (20000, 1, 1)


def test_a_transition_in_the_held_dialog_with_swaps_and_a_changed_image_passes():
    _cycles, result = _held()
    assert result["failures"] == []
    gate = result["gates"]["A1"]["photo_transition"]
    assert gate["status"] == "pass" and gate["runs_started"] == 1 and gate["image_changes"]


def test_no_transition_in_the_held_dialog_is_not_proven_and_never_a_pass():
    _cycles, result = _held(runs=False)
    gate = result["gates"]["A1"]["photo_transition"]
    assert gate["status"] == "not_proven" and gate["reason"] == "no transition occurred"
    assert any(f.startswith("NOT PROVEN: no transition occurred") for f in result["failures"])


def test_a_run_without_a_hold_cycle_is_not_proven():
    _cycles, result = _held(hold=False)
    assert result["gates"]["A1"]["photo_transition"]["status"] == "not_proven"
    assert any(f.startswith("NOT PROVEN") for f in result["failures"])


def test_a_transition_that_presented_no_frames_or_changed_no_image_fails():
    _c, result = _held(swaps={1: []})
    assert result["gates"]["A1"]["photo_transition"]["status"] == "fail"
    assert any("fewer than" in f for f in result["failures"])
    _c, result = _held(changed=False)
    assert result["gates"]["A1"]["photo_transition"]["status"] == "fail"
    assert any("did not change" in f for f in result["failures"])


def test_the_browse_census_reports_each_cycles_tab_and_close_decision_without_failing_a_keep():
    cycles = _clean()
    cycles[0].update(tab_key="themes", browsed=[3], close_decision={"decision": "keep", "sources_changed": False,
                                                                     "reasons": []})
    cycles[1].update(tab_key="widgets", browsed=[4], close_decision={"decision": "rebuild", "sources_changed": False,
                                                                      "reasons": ["widgets.theme"]})
    result = _run(cycles, spec={**SPEC, "census": 1, "tab_first": 3})
    census = result["gates"]["browse_census"]
    assert [(c["tab_key"], c["close"]["decision"]) for c in census[:2]] == [("themes", "keep"), ("widgets", "rebuild")]
    assert census[1]["close"]["reasons"] == ["widgets.theme"]
    assert result["failures"] == []


def test_parse_takes_the_census_keys():
    spec = parse_settings_session("cycles=4,census=1,tab_first=2")
    assert (spec["census"], spec["tab_first"]) == (1, 2)


def _exit_run(*, returncode=0, hook=True, atexit_ran=True, call_to_exit=1.0, **evidence):
    base = {"seconds": 70.0, "log_reason": True, "crash_files": [], "fault_log_extra": [], "orphans": [],
            "runner_tracebacks": 0}
    base.update(evidence)
    cycle = {"index": 0, "exit_called": {"perf_ns": 1, "wall": 1000.0, "at": 24.0, "session_exit_hook": hook}}
    state = {"cycles": [cycle], "events": [], "popups": [], "gc_slow_collections": []}
    if atexit_ran:
        state["exit"] = {"at": 25.0, "wall": 1000.0 + call_to_exit}
    return analyse_settings_session(state, spec={**SPEC, "cycles": 1, "exit": 1}, returncode=returncode,
                                    exit_evidence=base)


def test_a_clean_exit_without_sources_passes_and_each_fault_fails_it():
    assert _exit_run()["failures"] == []
    assert any("exited with code 3" in f for f in _exit_run(returncode=3)["failures"])
    assert any("no session exit hook" in f or "sys.exit" in f for f in _exit_run(hook=False)["failures"])
    assert any("normal interpreter exit" in f for f in _exit_run(atexit_ran=False)["failures"])
    assert any("to end after Exit" in f for f in _exit_run(call_to_exit=60.0)["failures"])
    assert any("request_terminal_exit" in f for f in _exit_run(log_reason=False)["failures"])
    assert any("crash dump" in f for f in _exit_run(crash_files=["logs/x.dmp"])["failures"])
    assert any("native fault log" in f for f in _exit_run(fault_log_extra=["Windows fatal exception"])["failures"])
    assert any("traceback" in f for f in _exit_run(runner_tracebacks=1)["failures"])
    assert any("still alive" in f for f in _exit_run(orphans=[{"pid": 5}])["failures"])
    assert any("too close" in f for f in _exit_run(seconds=25.0)["failures"])


def test_exit_evidence_finds_crash_files_fault_entries_and_a_surviving_process(tmp_path):
    import os

    import psutil

    from tools.live_check_settings_session import exit_evidence

    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "screensaver.log").write_text("x reason=settings_exit_without_sources", encoding="utf-8")
    (logs / "native_faults.log").write_text("native fault capture enabled\nWindows fatal exception: access violation\n"
                                            "native fault capture closed\n", encoding="utf-8")
    (logs / "saver.dmp").write_text("", encoding="utf-8")
    (tmp_path / "runner.txt").write_text("Traceback (most recent call last)\n", encoding="utf-8")
    me = os.getpid()
    found = exit_evidence(tmp_path, {me: psutil.Process(me).create_time(), 2_000_000_000: 1.0}, seconds=70.0, wait_s=0.1)
    assert found["log_reason"] and found["crash_files"] == [os.path.join("logs", "saver.dmp")]
    assert found["fault_log_extra"] == ["Windows fatal exception: access violation"]
    assert [o["pid"] for o in found["orphans"]] == [me] and found["runner_tracebacks"] == 1


def test_parse_takes_the_exit_key():
    assert parse_settings_session("cycles=1,exit=1")["exit"] == 1


def test_the_transition_gate_is_off_unless_asked():
    cycles = _clean()
    result = analyse_settings_session(_state(cycles), spec=SPEC, returncode=0, trace_events=_events(cycles), samples=None)
    assert "photo_transition" not in result["gates"]["A1"]


@pytest.mark.parametrize("fault", ["kept-owner", "lost-owner", "child-accumulated"])
def test_a_close_that_does_not_renew_the_visualizer_fails_the_preserved_gate(fault):
    """The exit renews the Visualizer at every kept close: an owner kept through the close (a warm resume), none after
    it, or an accumulated child process fails the run, while the kept compositor still compares equal."""
    cycles = [_cycle(i, i * 10_000 * MS) for i in range(3)]
    after = cycles[1]["after"]
    if fault == "kept-owner":
        after["displays"][0]["visualizer_owner"] = cycles[1]["before"]["displays"][0]["visualizer_owner"]
    elif fault == "lost-owner":
        after["displays"][0]["visualizer_owner"] = None
    else:
        after["process"]["child_processes"] = [*after["process"]["child_processes"], (901, "worker", 2.0)]
    failures = analyse_settings_session(_state(cycles), spec=SPEC, returncode=0)["failures"]
    assert any("cycle 1: the close did not renew the Visualizer" in f for f in failures)
    assert not any("identities differ after the close" in f for f in failures)


def test_identities_are_the_objects_own_serials_never_their_reusable_addresses():
    """6 Dec: identities were ``id()``; a renewed Visualizer owner allocated at its freed predecessor's address read as
    "kept through the close" in one cycle of six. They are serials stamped on the object at first sight now, so a new
    object never inherits an old one's identity whatever address it gets; ``id()`` only where no attribute can be set."""
    from tools.live_check_settings_session import _ident

    class _Owner:
        pass

    first, second = _Owner(), _Owner()
    old = _ident(first)
    assert _ident(first) == old == first._live_check_ident and _ident(None) is None
    assert _ident(second) not in (old, id(second)) and old != id(first)
    sentinel = object()                                   # takes no attribute: its address, as before
    assert _ident(sentinel) == id(sentinel)


def _kept_close_collections(cycles, *, ms, ends_after_reveal=False):
    """One close collection per cycle, ``ms`` long, run 315 ms after the exit fade-out ended (as on 6 Dec), with the
    exit reveal starting 560 ms after the fade-out (or before the collection ends)."""
    events = []
    for cycle in cycles:
        close = cycle["close_perf_ns"]
        fade_end, start = close + 640 * MS, close + 955 * MS
        end = start + int(ms * MS)
        reveal = start + 10 * MS if ends_after_reveal else close + 1_200 * MS
        cycle["exit_fade_out"] = [{"edge": "start", "perf_ns": close + 25 * MS}, {"edge": "finished", "perf_ns": fade_end}]
        cycle["exit_reveal"] = [{"edge": "start", "perf_ns": reveal}]
        events.append({"event": "collect_closed_settings_session", "at": 1.0, "ms": ms, "session_open": True,
                       "perf_ns": start, "end_perf_ns": end})
    return events


def _a9(cycles, events):
    summary = analyse_settings_session(_state(cycles, events=events), spec=SPEC, returncode=0,
                                       trace_events=_with_exit_fade_out(cycles, stale_until_ms=600), samples=None)
    return summary["gates"]["A9"]


def test_a_close_collection_behind_the_closed_gates_is_judged_by_its_own_bound():
    cycles = _clean()
    a9 = _a9(cycles, _kept_close_collections(cycles, ms=70.0))
    assert a9["close_collections_behind_closed_gates"] == [True, True, True]
    assert not [f for f in a9["failures"] if "close collection" in f]


def test_a_shown_close_collection_still_has_the_67_ms_limit_and_a_hidden_one_150():
    cycles = _clean()
    shown = _a9(cycles, _kept_close_collections(cycles, ms=70.0, ends_after_reveal=True))
    assert shown["close_collections_behind_closed_gates"] == [False, False, False]
    assert any("limit 67" in f for f in shown["failures"])
    cycles = _clean()
    long_hidden = _a9(cycles, _kept_close_collections(cycles, ms=160.0))
    assert any("behind the closed gates took 160.0 ms" in f for f in long_hidden["failures"])


def test_the_identity_rows_never_use_a_bare_id():
    """The census5 rerun still read a renewed Visualizer owner as kept: ``display_identities`` called ``id()`` itself."""
    import ast
    from pathlib import Path

    import tools.live_check_settings_session as tool

    tree = ast.parse(Path(tool.__file__).read_text(encoding="utf-8"))
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name in ("display_identities", "process_identities", "counters"):
        bare = [call.lineno for call in ast.walk(functions[name]) if isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name) and call.func.id == "id"]
        assert not bare, f"{name} uses id() at {bare}: identities are _ident serials"


def test_a_short_single_shot_in_flight_at_a_census_is_not_qtimer_growth():
    from tools.live_check_settings_session import _lasting_qtimers

    base = {"QTimer[360000ms single active] < QApplication": 1, "QTimer[50ms active] < EventLoopStallRecorder": 1}
    assert _lasting_qtimers({"qtimer_owners": {**base, "QTimer[2500ms single active] < QApplication": 1}}) == 2
    assert _lasting_qtimers({"qtimer_owners": {**base, "QTimer[840807ms single active] < QApplication": 1}}) == 3
    assert _lasting_qtimers({"children_by_class": {"QTimer": 7}}) == 7          # a census without owner chains


def _with_frozen_after(cycles, frozen_after):
    for cycle, frozen in zip(cycles, frozen_after):
        cycle["after"]["gc"]["frozen"] = frozen
    return cycles


def test_the_reveal_refreeze_moving_the_frozen_count_is_not_a_failure():
    """The close thaws at the renewal and the exit reveal refreezes at its end: the frozen count rises at every close by
    design (the retired per-cycle "frozen count moved" gate failed every kept close on it)."""
    summary = _run(_with_frozen_after(_clean(), [900_400, 900_300, 900_500]))
    assert not [f for f in summary["gates"]["A9"]["failures"] if "frozen" in f or "heap" in f]
    assert [size for _index, size in summary["gates"]["A9"]["heap_after_close"]] == [1_000_400, 1_000_300, 1_000_500]


def test_the_collectors_heap_growing_across_warm_exits_fails_a9():
    from tools.live_check_settings_session import TRACKED_RETURN_TOLERANCE

    summary = _run(_with_frozen_after(_clean(), [900_000, 900_000, 900_001 + TRACKED_RETURN_TOLERANCE]))
    assert any("heap after a close" in f for f in summary["gates"]["A9"]["failures"])


def test_the_census_records_kept_every_exit_are_not_charged_to_the_products_heap():
    """The runner keeps a record per exit (its rows, the probe's observations), and they are in tracked + frozen: the
    7 Dec runs charged them to the product as about 560 objects an exit. The gate subtracts the measured records; the
    same growth without them fails (control)."""
    from tools.live_check_settings_session import TRACKED_RETURN_TOLERANCE

    grown = 900_001 + TRACKED_RETURN_TOLERANCE
    records = _with_frozen_after(_clean(), [900_000, 900_000, grown])
    for cycle, own in zip(records, [1_000, 1_000, 1_001 + TRACKED_RETURN_TOLERANCE]):
        cycle["after"]["gc"]["own"] = own
    summary = _run(records)
    assert not [f for f in summary["gates"]["A9"]["failures"] if "heap after a close" in f]
    assert summary["gates"]["A9"]["census_own_after_close"] == [1_000, 1_000, 1_001 + TRACKED_RETURN_TOLERANCE]
    control = _with_frozen_after(_clean(), [900_000, 900_000, grown])
    for cycle in control:
        cycle["after"]["gc"]["own"] = 1_000
    assert any("heap after a close" in f for f in _run(control)["gates"]["A9"]["failures"])


def _with_heap(cycles, private, before, after, free):
    for cycle, private_mb, before_mb, after_mb, free_mb in zip(cycles, private, before, after, free):
        cycle["before"]["memory"].update(heap_allocated_mb=before_mb, heap_free_mb=30.0)
        cycle["after"]["memory"].update(private_mb=private_mb, heap_allocated_mb=after_mb, heap_free_mb=free_mb)
    return cycles


def test_a1_judges_the_heaps_allocated_bytes_not_the_free_space_it_keeps():
    """An exit frees one renewed generation and builds the next: the heap keeps the freed space (private +25 MB an
    exit here) while its allocated bytes stay flat, apart from a photo decode in flight at one after-close reading
    (+60 MB, gone by the next request). Not a failure, per exit or against the pre-cycle level; allocated bytes rising
    1 MB an exit between exits fail (control)."""
    private, free = [520.0, 545.0, 570.0, 595.0], [50.0, 75.0, 100.0, 125.0]
    kept = _run(_with_heap(_four(), private, [400.0, 400.1, 400.0, 400.2], [400.0, 460.2, 399.9, 400.1], free),
                spec={**SPEC, "cycles": 4})
    a1 = kept["gates"]["A1"]
    assert not [f for f in kept["failures"] if "grow" in f or "exceeds the pre-cycle" in f]
    assert a1["private_slope_mb_per_cycle"] == 25.0 and a1["heap_allocated_slope_mb_per_cycle"] < 0.5
    assert a1["heap_allocated_resting_mb"] == [400.0, 399.9, 400.1]
    assert a1["private_less_heap_free_mb_baseline_vs_last"] == (470.0, 470.0)
    leaking = _run(_with_heap(_four(), private, [400.0, 400.0, 401.0, 402.0], [400.0, 401.0, 402.0, 403.0], free),
                   spec={**SPEC, "cycles": 4})
    assert any("the default heap's allocated bytes grow 1.0 MB per cycle" in f for f in leaking["failures"])


def _with_products(cycles, *series):
    for cycle, counts in zip(cycles, series):
        cycle["census"]["product_instances"] = counts
    return cycles


def _four():
    return [_cycle(i, 20_000 * MS + i * 8_000 * MS) for i in range(4)]


def test_a_product_class_gaining_the_same_instances_at_every_warm_exit_fails_a1():
    name = "core.visualizer_engine.extruded_bubble_native_schema.DriftRecordProjector"
    cycles = _with_products(_four(), {name: 1}, {name: 2}, {name: 3}, {name: 4})
    summary = _run(cycles, spec={**SPEC, "cycles": 4})
    assert any(f"1 more {name} instance(s) at every warm exit (2 exits)" in f for f in summary["failures"])


def test_an_uneven_rise_is_recorded_not_failed_and_a_fluctuating_count_is_ignored():
    filling, fluctuating = "core.feeds.models.FeedItem", "widgets.example.Row"
    cycles = _with_products(_four(), {filling: 40, fluctuating: 5}, {filling: 80, fluctuating: 5},
                            {filling: 100, fluctuating: 7}, {filling: 130, fluctuating: 6})
    summary = _run(cycles, spec={**SPEC, "cycles": 4})
    assert summary["gates"]["A1"]["product_instances_rising_every_warm_exit"] == {"exact": {}, "steady": {filling: [20, 30]}}
    assert not [f for f in summary["failures"] if "at every warm exit" in f]
