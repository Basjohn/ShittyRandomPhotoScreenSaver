"""The L2 resume check's stretch arithmetic, windows and gate (``tools/live_check_resume.py``) on synthetic traces.

No window is shown and no session runs: every input is a list of trace records, cycle stamps and usage samples.
"""
from __future__ import annotations

import pytest

from tests.test_live_check_settings_edits import _live, _two
from tools import live_check_resume as resume
from tools.live_check_settings_session import analyse_settings_session, parse_settings_session

S = 1_000_000_000
MS = 1_000_000
R = 10.0


def _trace(spans, *, startup=1.0, teardown=50.0):
    """``(ts, kind, screen, revision, logical, aux)`` records: a publish and a swap per frame inside each span
    ``(start_s, stop_s, frame_ms, tick_ms)``, nothing outside them (the parked time)."""
    records = [(int(startup * S), resume.LIFECYCLE_END, 0, 0, 0, 0), (int(teardown * S), resume.LIFECYCLE_BEGIN, 0, 0, 0, 0)]
    revision = 0
    for start, stop, frame_ms, tick_ms in spans:
        ts, step = int(start * S), int(frame_ms * MS)
        while ts < int(stop * S):
            revision += 1
            records.append((ts, 1, 0, revision, ts - int(tick_ms * MS), 0))
            records.append((ts + 5 * MS, 6, 0, revision, 0, 0))
            ts += step
    records.sort(key=lambda item: item[0])
    return records


def _cycles(request=20.0, settled=28.0, count=1):
    return [{"index": i, "completed": True, "request_perf_ns": int((request + 10 * i) * S),
             "settled_perf_ns": int((settled + 10 * i) * S)} for i in range(count)]


def _samples(before_mb, after_mb, split=25.0, end=50):
    return [{"perf_ns": int(t * S), "private_mb": before_mb if t < split else after_mb} for t in range(end)]


def _healthy(frame_ms=16.0, tick_ms=2.0, after_frame=None, after_tick=None):
    return _trace([(2, 20, frame_ms, tick_ms), (29, 49, after_frame or frame_ms, after_tick or tick_ms)])


# -- one stretch -----------------------------------------------------------------------------------------------------------

def test_stretch_figures_are_read_from_the_trace_and_the_samples():
    records = _trace([(2, 20, 16.0, 2.0)])
    out = resume.stretch_figures(records, 10 * S, 20 * S, _samples(300.0, 310.0, split=12.0))
    figures = out["figures"]
    assert figures["frame_ms_p50"] == figures["frame_ms_p90"] == figures["frame_ms_p99"] == 16.0
    assert figures["tick_to_publish_ms_p50"] == figures["tick_to_publish_ms_p90"] == 2.0
    assert figures["revisions_per_s"] == pytest.approx(1000.0 / 16.0, rel=0.01)
    assert figures["private_mb"] == 310.0                       # the last sample before the stretch's end
    assert out["seconds"] == 10.0 and out["swap_gaps"] > 500


def test_the_percentiles_follow_the_distribution_not_the_mean():
    records = _trace([(2, 20, 16.0, 2.0)])
    # every 20th swap is missing (a two-frame gap): p50 stays 16, p99 shows it
    swaps = [i for i, r in enumerate(records) if r[1] == 6 and r[0] >= 10 * S]
    dropped = {index for n, index in enumerate(swaps) if n % 20 == 0}
    records = [r for i, r in enumerate(records) if i not in dropped]
    figures = resume.stretch_figures(records, 10 * S, 20 * S)["figures"]
    assert figures["frame_ms_p50"] == pytest.approx(16.0, abs=0.01)
    assert figures["frame_ms_p99"] == pytest.approx(32.0, abs=0.01)


def test_a_stretch_with_too_little_data_has_no_figure_and_no_private_sample_means_none():
    out = resume.stretch_figures(_trace([(10, 10.2, 16.0, 2.0)]), 10 * S, 20 * S)
    assert out["figures"] == {name: None for name in resume.RESUME_TOLERANCES}


def test_tick_values_outside_zero_to_a_second_are_dropped():
    records = _trace([(2, 20, 16.0, 2.0)])
    records = [(ts, k, s, r, (ts + 5 * S if k == 1 else lg), a) for ts, k, s, r, lg, a in records]   # logical in the future
    assert resume.stretch_figures(records, 10 * S, 20 * S)["figures"]["tick_to_publish_ms_p50"] is None


# -- the windows -----------------------------------------------------------------------------------------------------------

def test_the_after_stretch_is_shifted_by_whole_loops_onto_the_same_passage():
    windows = resume.resume_windows(_healthy(), _cycles(), R, loop_s=20.0)
    (b0, b1), (a0, a1) = windows["before"], windows["after"]
    assert windows["aligned"] and b1 == 20 * S and b1 - b0 == a1 - a0 == int(R * S)
    assert (a0 - b0) % (20 * S) == 0
    assert a0 >= 29 * S                                         # not before the settle plus the skip


def test_without_a_loop_the_after_stretch_starts_right_after_the_settle_and_says_so():
    windows = resume.resume_windows(_healthy(), _cycles(), R, loop_s=0.0)
    assert not windows["aligned"] and windows["after"][0] == 29 * S
    assert any("not the same passage" in note for note in windows["notes"])


def test_an_aligned_stretch_that_does_not_fit_falls_back_to_unaligned_with_a_note():
    windows = resume.resume_windows(_trace([(2, 49, 16.0, 2.0)], teardown=39.5), _cycles(), R, loop_s=20.0)
    assert "error" not in windows and not windows["aligned"] and windows["after"][0] == 29 * S
    assert any("unaligned" in note for note in windows["notes"])


@pytest.mark.parametrize("cycles, teardown, text", [
    (_cycles(request=8.0, settled=14.0), 50.0, "raise first"),
    (_cycles(), 36.0, "lengthen --seconds"),
    ([], 50.0, "no completed session"),
])
def test_a_run_that_cannot_hold_both_stretches_is_refused_with_the_reason(cycles, teardown, text):
    windows = resume.resume_windows(_trace([(2, 49, 16.0, 2.0)], teardown=teardown), cycles, R, loop_s=0.0)
    assert text in windows["error"]


# -- the gate --------------------------------------------------------------------------------------------------------------

def _analyse(records, samples=None, **kw):
    return resume.analyse_resume(records, _cycles(), _samples(300.0, 300.0) if samples is None else samples, R, **kw)


def test_the_same_music_and_state_after_the_sessions_passes_with_every_ratio_recorded():
    summary = _analyse(_healthy(), loop_s=20.0)
    assert summary["status"] == resume.PASS and summary["aligned"] and summary["problems"] == []
    assert set(summary["ratios"]) == set(resume.RESUME_TOLERANCES)
    assert all(ratio == pytest.approx(1.0, abs=0.02) for ratio in summary["ratios"].values())
    assert summary["before"]["figures"] and summary["after"]["figures"]


def test_negative_control_worse_latency_after_the_sessions_fails():
    summary = _analyse(_healthy(after_tick=6.0), loop_s=20.0)
    assert summary["status"] == resume.FAIL
    assert summary["figures"]["tick_to_publish_ms_p50"]["status"] == resume.FAIL
    assert summary["figures"]["frame_ms_p50"]["status"] == resume.PASS
    assert any("tick_to_publish_ms_p50" in problem for problem in resume.resume_failures(summary)[0:1])


def test_negative_control_slower_frames_fail_and_so_does_a_lower_publish_rate():
    summary = _analyse(_healthy(after_frame=24.0), loop_s=20.0)
    assert summary["status"] == resume.FAIL
    assert summary["figures"]["frame_ms_p50"]["status"] == resume.FAIL
    assert summary["figures"]["revisions_per_s"]["status"] == resume.FAIL


def test_negative_control_private_memory_that_stays_higher_fails():
    summary = _analyse(_healthy(), samples=_samples(300.0, 400.0), loop_s=20.0)
    assert summary["status"] == resume.FAIL and summary["figures"]["private_mb"]["status"] == resume.FAIL


def test_a_small_rise_inside_the_tolerance_passes_and_a_better_after_passes():
    assert _analyse(_healthy(after_tick=2.2), samples=_samples(300.0, 310.0), loop_s=20.0)["status"] == resume.PASS
    assert _analyse(_healthy(after_tick=1.0, after_frame=15.0), loop_s=20.0)["status"] == resume.PASS


def test_a_missing_figure_is_not_proven_and_a_failure_outranks_it():
    no_samples = resume.analyse_resume(_healthy(), _cycles(), [], R, loop_s=20.0)
    assert no_samples["status"] == resume.NOT_PROVEN and no_samples["figures"]["private_mb"]["status"] == resume.NOT_PROVEN
    assert resume.resume_failures(no_samples)[0].startswith("NOT PROVEN resume")
    both = resume.analyse_resume(_healthy(after_tick=6.0), _cycles(), [], R, loop_s=20.0)
    assert both["status"] == resume.FAIL


def test_an_unmeasurable_run_is_not_proven_with_its_reason():
    summary = resume.analyse_resume(_trace([(2, 49, 16.0, 2.0)], teardown=36.0), _cycles(), [], R)
    assert summary["status"] == resume.NOT_PROVEN and "lengthen" in summary["detail"]


def test_every_figure_has_one_tolerance_row_with_a_reason():
    figures = resume.stretch_figures(_trace([(2, 20, 16.0, 2.0)]), 10 * S, 20 * S)["figures"]
    assert set(figures) == set(resume.RESUME_TOLERANCES)
    for direction, rel, slack, reason in resume.RESUME_TOLERANCES.values():
        assert direction in ("higher", "lower", "either") and rel > 0 and slack >= 0 and reason.strip()


# -- the session spec and the hook -----------------------------------------------------------------------------------------

def test_the_spec_takes_resume_and_refuses_it_with_a_negative_control_or_exit():
    assert parse_settings_session("cycles=2")["resume_s"] == 0.0
    assert parse_settings_session("cycles=2,resume=12.5")["resume_s"] == 12.5
    for text in ("resume=-1", "resume=5,negative=rebuild", "resume=5,exit=1"):
        with pytest.raises(ValueError):
            parse_settings_session(text)


def _edit_run(records, samples, **kw):
    cycles = _two(_live)                                         # request 20 s and 28 s, settled 26 s and 34 s
    state = {"cycles": cycles, "events": [], "gc_slow_collections": [], "popups": [], "window_swaps": {}, "stills": []}
    spec = {"cycles": 2, "expect": "live", "edit": "family+dimming", "negative": "", "still": 0, "resume_s": R}
    return analyse_settings_session(state, spec=spec, returncode=0, trace_events=[], samples=samples,
                                    trace_records=records, **kw)


def test_the_hook_adds_the_gate_and_its_failure_to_an_analysed_run_and_only_when_asked():
    ok = _edit_run(_healthy(), _samples(300.0, 300.0))
    assert ok["gates"]["resume"]["status"] == resume.PASS
    assert ok["gates"]["verdicts"]["resume"]["status"] == resume.PASS
    assert not any("resume" in failure for failure in ok["failures"])
    bad = _edit_run(_healthy(after_tick=6.0), _samples(300.0, 300.0))
    assert bad["gates"]["resume"]["status"] == resume.FAIL
    assert any(failure.startswith("FAIL resume") for failure in bad["failures"])
    state = {"cycles": _two(_live), "events": [], "gc_slow_collections": [], "popups": [], "window_swaps": {}, "stills": []}
    off = analyse_settings_session(state, spec={"cycles": 2, "expect": "live", "edit": "family+dimming", "negative": "",
                                                "still": 0}, returncode=0, trace_events=[], samples=None)
    assert "resume" not in off["gates"]


def test_without_a_trace_the_hook_reports_not_proven():
    summary = _edit_run(None, None)
    assert summary["gates"]["resume"]["status"] == resume.NOT_PROVEN
    assert any(failure.startswith("NOT PROVEN resume") for failure in summary["failures"])
