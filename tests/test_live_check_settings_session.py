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


def _cycle(index, base_ns, *, change=False, marker_after=(5, 7), private_after=500.0):
    before, after = _snapshot(), _snapshot(token=2 if change else 1, marker=marker_after, private=private_after)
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
    return analyse_settings_session(_state(cycles, window_swaps=kwargs.get("window_swaps", "default")),
                                    spec=spec or SPEC, returncode=0,
                                    trace_events=kwargs.get("trace_events", _events(cycles)), samples=None)


def _with_z(cycle, **z):
    z = {"owner_is_display": True, "dialog_owner": 7, "z_order_top_first": ["dialog", "display:7"],
         "foreground_is": "other", **z}
    cycle["z"] = z
    return cycle


def _clean():
    return [_cycle(i, 20_000 * MS + i * 8_000 * MS) for i in range(3)]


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
