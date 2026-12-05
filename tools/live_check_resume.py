"""The L2 resume check: after Settings sessions that keep the display, is the Visualizer as it was before them?

``--settings-session ...,resume=SECONDS`` measures two stretches of the run's own frame trace and usage samples (nothing is
added to the product; every figure is read from data the live check already collects):

* BEFORE: the ``resume`` seconds that end at the first session's request (so the run's ``first=`` must leave room for the
  startup, ``SETTLE_AFTER_STARTUP_S`` and the stretch: ``first >= startup + 2 + resume``).
* AFTER: ``resume`` seconds from ``SKIP_AFTER_SETTLE_S`` after the last session's settle (the engine idle again, the
  Visualizer resumed). The run must outlast the last settle by about ``resume + SKIP_AFTER_SETTLE_S`` (plus up to one
  loop length when the recording is aligned, below).

**Same part of the recording.** On the engine-worker path with a ``--clip`` the worker plays the clip's first
``loop_s`` seconds in a loop on its own clock, so the AFTER stretch starts at the first instant at or after the settle
whose distance from the BEFORE start is a whole number of loops: the same passage of music. That is arithmetic on the
trace's clock; the worker's own phase is not observable (a worker session that restarts its playback on resume would
shift it, and nothing here can tell). In process, or with ``--clip none``, nothing loops: the stretches are compared
unaligned and the summary says ``aligned: false``.

**Figures per stretch** (``stretch_figures``; ``None`` when the stretch has too little data):

* ``frame_ms_p50/p90/p99``: the gaps between consecutive swaps of the display (``FRAME_SWAP`` and the native swap records,
  per screen), from the frame trace.
* ``tick_to_publish_ms_p50/p90``: each ``LOGICAL_PUBLISH`` record's time minus its own logical timestamp (the tick's
  authored now), from the frame trace; values outside 0..1000 ms are dropped, as ``analyse_trace`` does.
* ``revisions_per_s``: the revision advance of the stretch's publish records over their span (``revision_rate``).
* ``private_mb``: the process tree's private memory at the stretch's end, the last once-a-second usage sample inside
  ``PRIVATE_SAMPLE_AGE_S`` before it (needs ``--process-samples``; without it the figure is missing: NOT_PROVEN).

**The gate** (``judge_resume``): per figure ``after`` is compared to ``before`` by ``RESUME_TOLERANCES``; the summary
carries both stretches, every ratio and every verdict. PASS when every figure is within its tolerance, FAIL when any is
outside it, NOT_PROVEN when none failed and a figure (or a window) is missing. Both fail the run.
"""
from __future__ import annotations

import math
from pathlib import Path

from tools.live_check_settings_session import EV_PUBLISH, SWAP_KINDS, percentiles

PASS, FAIL, NOT_PROVEN = "pass", "fail", "not_proven"

#: The first frames after the startup record are not a steady state (the saver's own 2 s, ``STEADY_AFTER_STARTUP_NS``).
SETTLE_AFTER_STARTUP_S = 2.0
#: The AFTER stretch starts this long after the last session's settle (the existing pacing gate's skip).
SKIP_AFTER_SETTLE_S = 1.0
#: A stretch needs this many swap gaps / publishes for its frame and tick figures to count.
MIN_RECORDS = 50
#: The private-bytes sample used is the last one this close before the stretch's end (the usage samples are once a second).
PRIVATE_SAMPLE_AGE_S = 5.0
LIFECYCLE_BEGIN, LIFECYCLE_END = 62, 63

#: figure -> (worse direction, relative tolerance, absolute slack in the figure's unit, reason). ``after`` passes when it
#: is no worse than ``before * (1 + rel) + slack`` ("higher": a larger value is worse), no lower than
#: ``before * (1 - rel) - slack`` ("lower"), or within ``before * rel + slack`` of ``before`` ("either"). The slack keeps a
#: small baseline (a 0.2 ms tick) from failing on measurement noise alone. One table, so a tolerance is never buried in a gate.
RESUME_TOLERANCES = {
    "frame_ms_p50": ("higher", 0.10, 0.5, "the typical frame must come back at its old pace; 10% is above the run-to-run "
                                           "spread of a median"),
    "frame_ms_p90": ("higher", 0.20, 1.0, "the slow tenth is noisier than the median, so a wider band"),
    "frame_ms_p99": ("higher", 0.50, 3.0, "the tail depends on single hitches (a GC pass, another process); only a clear "
                                          "rise fails"),
    "tick_to_publish_ms_p50": ("higher", 0.25, 0.3, "the tick's cost is small, so a relative band with a floor; a kept "
                                                    "session must not leave it heavier"),
    "tick_to_publish_ms_p90": ("higher", 0.40, 0.6, "the tick's slow tail varies more than its median"),
    "revisions_per_s": ("lower", 0.10, 1.0, "the publication rate follows the tick cadence; a drop means the Visualizer "
                                            "resumed slower or not at all"),
    "private_mb": ("higher", 0.05, 20.0, "the tree's private memory may settle a little higher (caches a first Settings "
                                         "open fills) but not keep growing; 5% plus 20 MB"),
}


# -- reading ---------------------------------------------------------------------------------------------------------------

def read_trace_records(path: Path) -> list | None:
    """The run's frame trace as ``(ts, kind, screen, revision, logical_ns, aux)`` records, time ordered; None when absent."""
    path = Path(path)
    if not path.exists():
        return None
    from tools.frame_trace_report import HEADER, RECORD, _read_trace_chain

    raw, _segments = _read_trace_chain(path)
    records = []
    for index in range((len(raw) - HEADER.size) // RECORD.size):
        ts, kind, screen, revision, logical, aux = RECORD.unpack_from(raw, HEADER.size + index * RECORD.size)
        records.append((int(ts), int(kind), int(screen), int(revision), int(logical), int(aux)))
    records.sort(key=lambda item: item[0])
    return records


# -- one stretch -----------------------------------------------------------------------------------------------------------

def _revision_rate(publishes: list[tuple[int, int]]) -> float | None:
    """The revision advance over the span of time-ordered ``(ts, revision)`` publish records (a step back adds nothing)."""
    if len(publishes) < 2:
        return None
    advance = sum(max(0, b[1] - a[1]) for a, b in zip(publishes, publishes[1:]))
    span = (publishes[-1][0] - publishes[0][0]) / 1e9
    return round(advance / span, 2) if span > 0 else None


def stretch_figures(records, start_ns: int, stop_ns: int, samples=None) -> dict:
    """The figures of ``[start_ns, stop_ns)`` (see the module docstring). ``None`` marks a figure the data cannot give."""
    swaps: dict[tuple, list[int]] = {}
    publishes: list[tuple[int, int]] = []
    ticks: list[float] = []
    for ts, kind, screen, revision, logical, _aux in records:
        if ts < start_ns:
            continue
        if ts >= stop_ns:
            break
        if kind in SWAP_KINDS:
            swaps.setdefault((kind, screen), []).append(ts)
        elif kind == EV_PUBLISH:
            publishes.append((ts, revision))
            if logical > 0:
                value = (ts - logical) / 1e6
                if 0.0 <= value < 1000.0:
                    ticks.append(value)
    gaps = [(b - a) / 1e6 for stamps in swaps.values() for a, b in zip(stamps, stamps[1:])]
    frame = percentiles(gaps) if len(gaps) >= MIN_RECORDS else {}
    tick = percentiles(ticks) if len(ticks) >= MIN_RECORDS else {}
    figures = {"frame_ms_p50": frame.get("p50"), "frame_ms_p90": frame.get("p90"), "frame_ms_p99": frame.get("p99"),
               "tick_to_publish_ms_p50": tick.get("p50"), "tick_to_publish_ms_p90": tick.get("p90"),
               "revisions_per_s": _revision_rate(publishes) if len(publishes) >= MIN_RECORDS else None,
               "private_mb": None}
    recent = [s for s in samples or () if stop_ns - int(PRIVATE_SAMPLE_AGE_S * 1e9) <= s.get("perf_ns", -1) <= stop_ns
              and s.get("private_mb") is not None]
    if recent:
        figures["private_mb"] = max(recent, key=lambda s: s["perf_ns"])["private_mb"]
    return {"start_ns": start_ns, "stop_ns": stop_ns, "seconds": round((stop_ns - start_ns) / 1e9, 2),
            "swap_gaps": len(gaps), "publishes": len(publishes), "tick_samples": len(ticks), "figures": figures}


# -- the windows -----------------------------------------------------------------------------------------------------------

def resume_windows(records, cycles: list, resume_s: float, loop_s: float = 0.0) -> dict:
    """``{"before": (start, stop), "after": (start, stop), "aligned": bool, "notes": [...]}`` or ``{"error": reason}``."""
    if not records:
        return {"error": "no frame trace"}
    started = [c["request_perf_ns"] for c in cycles if "request_perf_ns" in c]
    settled = [c["settled_perf_ns"] for c in cycles if c.get("completed") and "settled_perf_ns" in c]
    if not started or not settled:
        return {"error": "no completed session recorded its request and settle stamps"}
    length = int(resume_s * 1e9)
    startup_end = next((r[0] for r in records if r[1] == LIFECYCLE_END), None)
    notes = []
    if startup_end is None:
        startup_end = records[0][0]
        notes.append("no startup-end record in the trace: the first record stands for it")
    teardown = next((r[0] for r in records if r[1] == LIFECYCLE_BEGIN and r[0] > startup_end), records[-1][0])
    before_stop = min(started)
    before_start = before_stop - length
    earliest = startup_end + int(SETTLE_AFTER_STARTUP_S * 1e9)
    if before_start < earliest:
        return {"error": f"the first session starts {(before_stop - startup_end) / 1e9:.1f} s after the startup record: the "
                         f"before stretch needs {resume_s:g} s plus {SETTLE_AFTER_STARTUP_S:g} s settling (raise first=)"}
    after_start = max(settled) + int(SKIP_AFTER_SETTLE_S * 1e9)
    aligned = False
    if loop_s > 0:
        loop_ns = int(loop_s * 1e9)
        shifted = after_start + (-(after_start - before_start)) % loop_ns
        if shifted + length <= teardown:
            after_start, aligned = shifted, True
        else:
            notes.append(f"the run ends before an after stretch aligned to the {loop_s:g} s recording loop fits "
                         f"(needs {(shifted + length - teardown) / 1e9:.1f} s more): compared unaligned")
    if after_start + length > teardown:
        return {"error": f"only {max(0.0, (teardown - after_start) / 1e9):.1f} s of trace follow the last settle: the after "
                         f"stretch needs {resume_s:g} s (lengthen --seconds)"}
    if loop_s <= 0:
        notes.append("no recording loop (in process, or --clip none): the stretches are not the same passage of music")
    return {"before": (before_start, before_stop), "after": (after_start, after_start + length), "aligned": aligned,
            "notes": notes}


# -- the gate --------------------------------------------------------------------------------------------------------------

def _limit(direction: str, rel: float, slack: float, before: float) -> tuple[str, float]:
    if direction == "higher":
        return "max", before * (1.0 + rel) + slack
    if direction == "lower":
        return "min", before * (1.0 - rel) - slack
    return "band", before * rel + slack


def judge_resume(before: dict, after: dict) -> dict:
    """Per figure ``{before, after, ratio, limit, status}`` and the overall status from the two figure dicts."""
    rows, statuses = {}, []
    for name, (direction, rel, slack, reason) in RESUME_TOLERANCES.items():
        b, a = before.get(name), after.get(name)
        row = {"before": b, "after": a, "ratio": None, "direction": direction, "tolerance": rel, "slack": slack}
        if b is None or a is None or not (math.isfinite(b) and math.isfinite(a)):
            row["status"], row["detail"] = NOT_PROVEN, f"{name} is missing from the " + (
                "before" if b is None else "after") + " stretch"
        else:
            row["ratio"] = round(a / b, 3) if b else None
            kind, limit = _limit(direction, rel, slack, b)
            ok = (a <= limit) if kind == "max" else (a >= limit) if kind == "min" else abs(a - b) <= limit
            row["limit"] = round(limit, 3)
            row["status"] = PASS if ok else FAIL
            row["detail"] = "" if ok else (f"{name} {a} after against {b} before (limit {round(limit, 2)}; {reason})")
        rows[name] = row
        statuses.append(row["status"])
    status = FAIL if FAIL in statuses else NOT_PROVEN if NOT_PROVEN in statuses else PASS
    return {"status": status, "figures": rows}


def analyse_resume(records, cycles: list, samples, resume_s: float, loop_s: float = 0.0) -> dict:
    """The whole ``resume`` gate: windows, both stretches, the verdicts. ``status`` is pass, fail or not_proven."""
    windows = resume_windows(records, cycles, resume_s, loop_s)
    if "error" in windows:
        return {"status": NOT_PROVEN, "resume_s": resume_s, "detail": windows["error"], "problems": [windows["error"]]}
    before = stretch_figures(records, *windows["before"], samples)
    after = stretch_figures(records, *windows["after"], samples)
    verdict = judge_resume(before["figures"], after["figures"])
    problems = [row["detail"] for row in verdict["figures"].values() if row["status"] != PASS]
    return {"status": verdict["status"], "resume_s": resume_s, "aligned": windows["aligned"], "loop_s": loop_s,
            "notes": windows["notes"], "before": before, "after": after, "figures": verdict["figures"],
            "ratios": {name: row["ratio"] for name, row in verdict["figures"].items()}, "problems": problems}


def resume_failures(summary: dict) -> list[str]:
    """The run's failure lines for the gate (a gate that is not proven also fails the run)."""
    prefix = {FAIL: "FAIL", NOT_PROVEN: "NOT PROVEN"}.get(summary["status"])
    return [f"{prefix} resume: {problem}" for problem in summary.get("problems", ())] if prefix else []


def resume_lines(summary: dict) -> list[str]:
    lines = [f"settings session resume: {summary['status']} (stretches of {summary['resume_s']:g} s"
             + (f", aligned to the {summary['loop_s']:g} s recording loop" if summary.get("aligned") else ", not aligned")
             + ")"]
    for name, row in (summary.get("figures") or {}).items():
        lines.append(f"settings session resume {name}: before {row['before']} after {row['after']} ratio {row['ratio']} "
                     f"{row['status']}")
    lines += [f"settings session resume note: {note}" for note in summary.get("notes", ())]
    if not summary.get("figures"):
        lines.append(f"settings session resume: {summary.get('detail')}")
    return lines


def attach_resume(result: dict, state: dict | None, spec: dict, trace_records, samples, loop_s: float) -> dict:
    """Add the ``resume`` gate to an analysed session (``result``): ``gates["resume"]``, its failures, and (an edit run) its
    verdict row. ``resume=0`` (the default) adds nothing."""
    resume_s = float(spec.get("resume_s", 0) or 0)
    if resume_s <= 0 or state is None:
        return result
    if trace_records is None:
        summary = {"status": NOT_PROVEN, "resume_s": resume_s, "detail": "no frame trace", "problems": ["no frame trace"]}
    else:
        summary = analyse_resume(trace_records, state.get("cycles", []), samples, resume_s, loop_s)
    result.setdefault("gates", {})["resume"] = summary
    result["failures"] = list(result.get("failures", [])) + resume_failures(summary)
    verdicts = result["gates"].get("verdicts")
    if isinstance(verdicts, dict) and result.get("edit") is not None:
        verdicts["resume"] = {"status": summary["status"], "evidence": summary.get("problems", [])}
    return result
