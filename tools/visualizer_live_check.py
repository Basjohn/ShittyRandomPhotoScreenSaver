"""Live-shape check for a Visualizer mode: the real Dashboard saver, invisible, optionally under a game-like load.

    .venv/Scripts/python tools/visualizer_live_check.py --mode extruded_bubble --preset 1 --load game60
    .venv/Scripts/python tools/visualizer_live_check.py --mode shockwave_grid --preset 2 --seconds 90 --load none

Offline harnesses time a renderer or a logical tick on its own. They cannot show what only the live process does:
Qt's threaded render loop holding the GUI thread in its sync request while the previous frame renders (which made EB
draw a revision ~20 ms old, 2026-10-31), or the render and GUI threads stalling behind the logical thread's GIL-held
Python (every GL call hands the GIL over; while the logical tick runs, the render thread gets about one call through
per 5 ms switch interval). This runs the real ``main_dashboard.py`` and reports that whole chain, so a new or changed mode
meets it before the operator does.

* **Display 0 is never used (prevention, ``tools/live_check_display_guard.py``):** a visible run is refused (exit 8,
  before any window, QML engine or display manager exists) unless ``--display N`` names a screen that is not the
  primary one, the primary asked of Qt; a run on Qt's offscreen platform shows nothing and is allowed. Every display
  generation, rebuilt ones included, is confined to N by the saver's ``--only-display``; the Settings dialog is placed
  on N before its first show (``tools/live_check_settings_session.py``).
* **Settings:** one frozen set, never the operator's profile (operator, 12 Dec): a COPY of
  ``tests/fixtures/saver_frozen_profile`` (``tools/freeze_saver_profile.py``) with the mode's Visualizer from the
  reactivity proofs' frozen set as its Custom snapshot; ``--preset N`` takes that curated preset instead, and
  ``--profile-source`` another profile root (``%APPDATA%`` only to reproduce the operator's own setup).
* **Display safety:** the saver runs from that COPY (mode, preset and ``--set`` overrides are
  written into the copy only) with its display windows given an empty window region (no pixel and no click, yet presented as an ordinary window: opacity 0 or click-through would make it layered), never topmost and never focused. A guard
  checks every visible window of the run once a second and kills the run if any is not; ``--visible`` opts out (an
  ordinary Dashboard run, one display).
* **Music:** ``--clip`` (default a ~2 min mixed real-music recording) is played as the loopback in real time
  (``tools/visualizer_replay/live_audio.py``): the whole live audio path runs on recorded music, every run hears the
  same passages, and playback is reported as playing whatever the machine itself plays. ``--clip none`` uses the
  machine's own audio and Media state.
* **Load:** ``--load game60`` (the reference case) starts ``tools/gpu_load_generator.py`` and waits for its calibrated
  ``ready`` line before the saver starts; ``--load none`` for an idle or operator-supplied load. Conditions are
  sampled throughout and recorded with the result.
* **Settings round trips:** ``--settings-roundtrip 60,300`` drives the engine's real Settings path at those times
  (``tools/live_check_settings_roundtrip.py``): stop, teardown, barriers, the real dialog (never shown) and the
  replacement up to its reveal, with per-trip timings, generations, memory and the GC thaw/re-freeze; any barrier
  timeout, missing re-freeze or early process exit fails the run (exit 3). The steady figures cover the time before
  the first round trip.
* **Mode switches:** ``--mode-switch 30,42`` makes the production cycle gesture (double-click / context menu: the next
  enabled mode) at those times and records each completion (``tools/live_check_mode_switch.py``); a switch that never
  completes fails the run (exit 3).
* **Experiment admissions:** ``--app-arg=<token>`` adds that token to the saver's argv (only
  ``core.diagnostics.experiment_flags`` tokens are accepted). The Visualizer runs on the engine worker by default
  (Windows); ``--app-arg=--viz-in-process`` runs the in-process control (``engine_worker_path``). On the worker with a ``--clip``, the
  worker plays the same recording (its first ``WORKER_PCM_LOOP_S`` seconds, looped, on the worker's own audio clock:
  the link's recorded-capture control, as its gates use it) and never opens the loopback device.
* **Resource readings:** ``--resource-readings`` reads the saver's process tree from outside (this parent: psutil,
  handles by object type, section views, the session's named ``srpss_viz_`` mappings) every second and ``--settle``
  seconds after each reveal or completed mode switch (``tools/live_check_resources.py``): a per-cycle table, slopes and
  a growth verdict (``resource_summary.json``; growth fails the run, exit 4).
* **Displays:** a run refuses to start while Windows reports the displays off or dimmed (exit 5; the saver would
  park the Visualizer), and holds them on until it ends (``displays_off_reason``; ``tools/d1_run.py`` refuses too).
* **Output** goes to ``.artifacts/evidence/visualizers/<mode>/live_check/<YYYYMMDD>_<label>/``
  (``tools/artifact_paths.py``; an explicit ``--out`` inside the repository must follow that layout). The profile
  copy lives only while the run needs it: at the end of every run, failures included, its settings are kept beside
  the results as ``run_settings_v3.json`` and ``run_settings_v3.visualizer.json`` (``SRPSS``; ``..._dashboard`` for
  ``SRPSS_Dashboard``; a one-file profile the run never migrated keeps its ``run_settings_v2`` name) and the
  ``profile/`` copy (Steam image cache, backups, encrypted credentials) is deleted.
* **Report** (``summary.json`` and a table, steady window only: startup and teardown are reported apart): logical
  tick time and its share of its thread's time, revisions/s, the age chain (publish -> sync -> render -> swap, the
  consumed revision's age at sync and how many newer ones were waiting), render-mode time, swap pacing, the first 2 s
  after startup, the HUD age, the native route's take of each published frame (``tools/eb_live_phases.py``), and
  ``core_work``, what the native core recorded on each screen, its usual frame and all of them
  (``rendering.native.frame_work``; counted, never timed: the usual frame is the same whatever the machine does).
  Lines starting ``FLAG`` name a known trap; see ``Docs/Guides/Visualizer_Change_Checklist.md`` "Live-shape
  performance".
  On the engine worker the same age chain is read from the worker's own publish stamps (each frame
  slot's ``publish_ns``, on the clock every process shares; the main side records a frame's publish when it takes
  it), and the tick and main's per-frame work are labelled by process and by what was measured (``tick_shares``):
  ``tick_process``, ``tick_to_publish_ms`` and ``tick_wall_share`` (both paths, from the trace), ``main_wall_share``
  and ``main_cpu_share`` (in process the logical tick's, on the worker path the frame take's) and ``worker_tick_ms`` /
  ``worker_tick_wall_share`` (the worker's own process). A wall share is wall time per call times calls per second,
  an upper bound on GIL hold, never the hold itself; the CPU share excludes waits. The count of revisions waiting at
  sync is not measured on the worker path (main records only the frames it took), and ``audio_delivery`` states how
  the recording reached the engine (the worker's is phase-locked to its tick, the in-process run's device-like). A
  worker run with no publish records fails. A Waveform run with a ``--clip`` fails unless the recording reached the live body
  (``waveform_pcm_receipt``): in process from the body's input rows, on the worker path from the frames main rendered
  (a live body with passage above zero; ``waveform_frame_receipt``).

* **Pre-flip reference pack** (``tools/preflip_pack.py`` drives this tool per row): ``--display N`` runs on one screen
  (a measured size), ``--setting DOTTED.KEY=JSON`` writes any persisted setting into the copy, ``--no-updates`` keeps
  the network out, ``--mode none`` measures the saver without a Visualizer figure, and ``--process-samples`` adds
  ``summary['process']`` (CPU of a core, GPU engine utilisation, RSS and private memory of the tree, steady window).

Runs take ``--seconds`` plus ~30 s (profile copy, load calibration, startup, teardown). **Run deadline:** a saver
still running ``run_deadline_s`` after its start (``--seconds`` + 90 s startup + 45 s teardown) is taken as hung: its
process tree is killed, ``deadline.json`` written and the run fails (exit 7), never waited on. Stop strays by exact PID.
"""
from __future__ import annotations

import argparse
import atexit
import bisect
import ctypes
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.live_check_settings_roundtrip import (  # noqa: E402  (stdlib-only at import)
    analyse_settings_roundtrips, gc_policy_lines, parse_roundtrip_memory, parse_settings_roundtrip,
    print_settings_roundtrips,
)
from tools.live_check_mode_switch import (  # noqa: E402  (stdlib-only at import)
    analyse_mode_switches, parse_mode_switch, print_mode_switches,
)
from tools.live_check_view_orbit import (  # noqa: E402  (stdlib-only at import)
    analyse_view_orbit, parse_orbit_reset, print_view_orbit,
)
from tools.live_check_settings_session import (  # noqa: E402  (stdlib-only at import)
    OPTIONS as SETTINGS_SESSION_OPTIONS, analyse_settings_session, parse_settings_session, print_settings_session,
)
from tools.live_check_stills import analyse_stills, parse_stills, print_stills  # noqa: E402  (stdlib-only at import)
from tools import live_check_display_guard  # noqa: E402  (stdlib-only at import)
from tools import live_check_resources  # noqa: E402  (stdlib-only at import)
from tools import live_check_transition_session  # noqa: E402  (stdlib-only at import)
from tools.live_check_transition_session import parse_session_names  # noqa: E402
from tools import artifact_paths  # noqa: E402
DEFAULT_CLIP = ROOT / "logs" / "visualizer_recordings" / "anything_mixed2.jsonl"    # mixed real music, ~2 min
STEADY_AFTER_STARTUP_NS = 2_000_000_000
LATE_MS = 25.0
WORKER_PCM_LOOP_S = 20.0      # the engine worker's recorded stream (looped): a few MB in each VIS_CONFIGURE
ENGINE_WORKER_ARG = "--viz-engine-worker"
IN_PROCESS_ARG = "--viz-in-process"


def engine_worker_path(app_args) -> bool:
    """Whether the saver runs its Visualizer on the engine worker: as ``core.diagnostics.experiment_flags`` resolves
    the run's tokens (the product's default; ``--app-arg=--viz-in-process`` for the in-process control)."""
    from core.diagnostics.experiment_flags import parse_experiment_flags, visualizer_engine_worker_platform_default

    chosen = parse_experiment_flags(list(app_args)).visualizer_engine_worker
    return visualizer_engine_worker_platform_default() if chosen is None else bool(chosen)


def run_backend_request(app_args, out: Path) -> str:
    """The Qt Quick backend the run's saver asks for, as its product start resolves it: the switch in ``app_args``
    (``--app-arg=--graphics-backend=<name>``), else the Graphics Backend setting of the
    run's profile copy (``<out>/profile``). What it actually ran after a start-up fallback is in its log."""
    from core.diagnostics.experiment_flags import parse_experiment_flags
    from core.settings.render_backend import read_render_backend_setting

    requested = parse_experiment_flags(list(app_args)).graphics_backend
    return requested or read_render_backend_setting(storage_base_dir=(out / "profile").resolve())

# Guide numbers for a 60 Hz panel and the ~90 Hz authored cadence (flags, not pass/fail gates).
_FLAGS = (
    ("publish_to_swap_ms", 20.0, "publish -> swap median over 20 ms: the frame age budget is gone"),
    ("revisions_waiting_at_sync", 0.0, "the sync consumed a stale revision while newer ones waited"),
    ("logical_tick_wall_share", 0.30, "the logical tick occupies its thread over 30% of the time in main (wall time: "
                                      "an upper bound on its GIL hold): render/GUI threads stall behind it"),
    ("main_wall_share", 0.30, "main's per-frame Visualizer work occupies its thread over 30% of the time (wall time: "
                              "an upper bound on its GIL hold): render/GUI threads stall behind it"),
    ("render_mode_ms", 8.0, "render-mode time over 8 ms: the frame no longer fits half a 60 Hz period"),
    ("steady_late_pct", 10.0, "over 10% of steady frames later than 25 ms"),
    ("post_startup_late_pct", 20.0, "over 20% of the first 2 s after startup later than 25 ms"),
    ("hitches_per_min", 0.5, "steady frames over 50 ms: a visible hitch (periodic ones point at a timer-driven GIL holder)"),
    ("usage_collect_ms", 40.0, "a usage sample takes over 40 ms of its worker thread (wall time; the per-process "
                               "working-set walk no longer holds the GIL, the rest of the sample can): check the "
                               "hitches at the sample's 15 s phase before blaming it"),
)


def _pct(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else None


def _stats(values):
    return {"median": round(statistics.median(values), 2), "p90": round(_pct(values, 0.9), 2)} if values else None


# -- analysis -----------------------------------------------------------------------------------------------------

def revision_rate(publishes: list[tuple[int, int]]) -> float | None:
    """Publications per second from the revision numbering of ``(ts, revision)`` publish records in time order: the
    sum of each step's revision advance over the time they span. On the engine-worker path the main process records
    only the frames it takes, and their revisions are the worker's publication count (``PacketMailbox``: the slot
    sequence), so this is the worker's own publication rate; a step that goes back (a new session) adds nothing."""
    if len(publishes) < 2:
        return None
    advance = sum(max(0, b[1] - a[1]) for a, b in zip(publishes, publishes[1:]))
    span = (publishes[-1][0] - publishes[0][0]) / 1e9
    return round(advance / span, 1) if span > 0 else None


def _native_swap_window(native_draws, native_swaps, begin: int, end: int) -> tuple[int, list[float]]:
    """Count swaps and measure gaps between drawn cycles on each display generation within this window."""
    by_display = {}
    for key, swap in native_swaps.items():
        screen, generation, _cycle = key
        if begin <= native_draws[key] <= swap < end:
            by_display.setdefault((screen, generation), []).append(swap)
    gaps = [(b - a) / 1e6 for times in by_display.values() for a, b in zip(times, times[1:])]
    return sum(map(len, by_display.values())), gaps


def analyse_trace(path: Path, *, steady_stop_ns: int | None = None, worker_path: bool = False) -> dict:
    """The steady window's age chain from the frame trace. ``worker_path`` (the engine worker admitted): the publish
    records are the frames the main process took, each at the worker's own publish time (``PacketMailbox`` records them
    from the slot's ``publish_ns``, on the clock every process shares), so revisions/s comes from their revision
    numbering (``revision_rate``), ``publish_records_per_s`` counts them, and the waiting count and newest age at sync see only
    newer frames that main later took (lower bounds). Native draw/swap cycle IDs are separate
    from logical revision IDs and contribute only draw counts, correlated swap counts and cadence."""
    sys.path.insert(0, str(ROOT))
    from core.performance.frame_trace import FrameTraceEvent
    from rendering.native.frame_work import work_between
    from tools.frame_trace_report import HEADER, RECORD, _read_trace_chain

    raw, _segments = _read_trace_chain(path)
    events: list[tuple[int, int, int]] = []
    logical: dict[tuple[int, int], int] = {}          # (ts, revision) of a publish -> its logical timestamp (ns)
    native_draws = {}
    native_swap_events = []
    native_work = []
    for i in range((len(raw) - HEADER.size) // RECORD.size):
        ts, event, screen, revision, logical_ns, aux = RECORD.unpack_from(raw, HEADER.size + i * RECORD.size)
        events.append((ts, event, revision))
        if event == 1:
            logical[(ts, revision)] = logical_ns
        elif event == FrameTraceEvent.NATIVE_VISUALIZER_DRAW:
            native_draws[(screen, aux, revision)] = ts
        elif event == FrameTraceEvent.NATIVE_VISUALIZER_SWAP:
            native_swap_events.append((ts, (screen, aux, revision)))
        elif event == FrameTraceEvent.NATIVE_FRAME_WORK:
            native_work.append((ts, screen, revision, aux))
    native_swaps = {}
    for ts, key in sorted(native_swap_events):
        if key in native_draws and native_draws[key] <= ts:
            native_swaps.setdefault(key, ts)
    events.sort()
    begins = [ts for ts, e, _ in events if e == 62]
    ends = [ts for ts, e, _ in events if e == 63]
    startup_end = ends[0] if ends else events[0][0]
    teardown = next((ts for ts in begins if ts > startup_end), events[-1][0])
    start, stop = startup_end + STEADY_AFTER_STARTUP_NS, teardown
    if steady_stop_ns is not None:
        stop = min(stop, int(steady_stop_ns))   # --display-off: the steady window ends at the first off edge
    published = {r: ts for ts, e, r in events if e == 1}
    pub_times = sorted((ts, r) for ts, e, r in events if e == 1)
    pub_ts = [t for t, _ in pub_times]
    steady = [(ts, e, r) for ts, e, r in events if start <= ts < stop]
    seconds = max((stop - start) / 1e9, 1e-9)
    consumed, newest_age, waiting = [], [], []
    for ts, e, r in steady:
        if e != 4 or r not in published:
            continue
        k = bisect.bisect_right(pub_ts, ts) - 1
        consumed.append((ts - published[r]) / 1e6)
        newest_age.append((ts - pub_ts[k]) / 1e6)
        waiting.append(pub_times[k][1] - r)
    swaps = [ts for ts, e, _ in steady if e == 6]
    gaps = [(b - a) / 1e6 for a, b in zip(swaps, swaps[1:])]
    native_swap_count, native_gaps = _native_swap_window(native_draws, native_swaps, start, stop)
    gaps.extend(native_gaps)
    first_swap: dict[int, int] = {}
    for ts, e, r in steady:
        if e == 6 and r not in first_swap:
            first_swap[r] = ts
    to_swap = [(ts - published[r]) / 1e6 for r, ts in first_swap.items() if r in published]
    begin_mode: dict[int, int] = {}
    render_mode = []
    for ts, e, r in steady:
        if e == 12:
            begin_mode[r] = ts
        elif e == 13 and r in begin_mode:
            render_mode.append((ts - begin_mode.pop(r)) / 1e6)
    # Quick's own render phase (before_rendering -> after_rendering): the render time of a frame whatever it draws, so
    # a saver without a Visualizer (a transition row) still has one; ``render_mode_ms`` is the Visualizer's own draw.
    quick_render, quick_begin = [], None
    for ts, e, _ in steady:
        if e == 51:
            quick_begin = ts
        elif e == 54 and quick_begin is not None:
            quick_render.append((ts - quick_begin) / 1e6)
            quick_begin = None
    early = [ts for ts, e, _ in events if e == 6 and startup_end <= ts < start]
    early_gaps = [(b - a) / 1e6 for a, b in zip(early, early[1:])]
    early_native_count, early_native_gaps = _native_swap_window(native_draws, native_swaps, startup_end, start)
    early_gaps.extend(early_native_gaps)
    steady_publishes = [(ts, r) for ts, e, r in steady if e == 1]
    # The tick's own time: its logical timestamp (the tick's authored now, ``perf_counter``) to its publish, both on
    # the publishing process's clock (in process: main; worker path: the worker's stamp). Async-resolved modes carry
    # the resolved frame's time, so theirs includes the resolve.
    tick = [(ts - logical[(ts, r)]) / 1e6 for ts, r in steady_publishes if logical.get((ts, r), 0) > 0]
    tick = [value for value in tick if 0.0 <= value < 1000.0]
    records_per_s = round(len(steady_publishes) / seconds, 1)
    return {
        "path": "engine_worker" if worker_path else "in_process",
        "publish_records": ("frames main took, at the worker's publish stamp" if worker_path
                            else "every publication, at its publish"),
        "steady_seconds": round(seconds, 1),
        "revisions_per_s": revision_rate(steady_publishes) if worker_path else records_per_s,
        "publish_records_per_s": records_per_s,
        "steady_publish_count": len(steady_publishes),
        "tick_to_publish_ms": _stats(tick),
        "frames_per_s": round((len(swaps) + native_swap_count) / seconds, 1),
        "steady_visualizer_swap_count": len(swaps) + native_swap_count,
        "native_visualizer_draws": sum(start <= ts < stop for ts in native_draws.values()),
        "native_visualizer_swaps": native_swap_count,
        "consumed_age_at_sync_ms": _stats(consumed),
        "newest_age_at_sync_ms": _stats(newest_age),
        # On the worker path main records a publish only for a frame it took, so a newer frame it never took is
        # invisible here and the count would be zero by construction: not measured, rather than a measured zero.
        "revisions_waiting_at_sync": None if worker_path else _stats(waiting),
        "revisions_waiting_at_sync_note": ("not measured on the engine worker: main records only the frames it took"
                                           if worker_path else "newer publications than the one the sync consumed"),
        "publish_to_swap_ms": _stats(to_swap),
        "render_mode_ms": _stats(render_mode),
        "quick_render_ms": _stats(quick_render),
        "steady_window_ns": [start, stop],
        "swap_gap_ms": _stats(gaps),
        "steady_late_pct": round(100.0 * sum(g > LATE_MS for g in gaps) / max(len(gaps), 1), 1),
        "hitches_per_min": round(60.0 * sum(g > 50.0 for g in gaps) / seconds, 2),
        "post_startup_frames": len(early) + early_native_count,
        "post_startup_late_pct": round(100.0 * sum(g > LATE_MS for g in early_gaps) / max(len(early_gaps), 1), 1),
        "sync_admissions_per_s": round(sum(1 for _, e, _ in steady if e == 74) / seconds, 1),
        "core_work": work_between(sorted(native_work), start, stop),
    }


#: The clock this machine's card holds at full load (MHz): what a share of its whole capacity is counted against.
FULL_CLOCK_MHZ = 2775.0


def summarise_process_samples(samples: list[dict], window_ns: tuple[int, int] | None, fps: float | None) -> dict | None:
    """The saver tree's own cost from the parent's once-a-second samples (``--process-samples``), steady window only.

    ``cpu_core_pct`` is the tree's CPU time as a percentage of one core (100 = one core busy), ``gpu_pct`` the tree's
    GPU engine utilisation (Windows ``GPU Engine`` counters, summed over engines and processes), ``rss_mb`` and
    ``private_mb`` the tree's totals. ``gpu_ms_per_frame`` is derived, not measured per frame: the median utilisation
    over the median frame period; None where the counters are unavailable (it is a share of wall time summed over
    engines, an estimate to compare runs by, never an exact frame cost). ``card_share_pct`` is the tree's part of all the
    card can do at ``FULL_CLOCK_MHZ``: a utilisation alone reads three times too high while the card saves power at a low
    clock. ``processor_share_pct`` is its part of all the processor's threads together."""
    chosen = [s for s in samples if window_ns is None or window_ns[0] <= s["perf_ns"] < window_ns[1]]
    if not chosen:
        return None

    def column(name):
        return [s[name] for s in chosen if s.get(name) is not None]

    def median(name):
        values = column(name)
        return round(statistics.median(values), 2) if values else None

    gpu, cpu = median("gpu_pct"), median("cpu_core_pct")
    shares = [s["tree_3d_pct"] * s["gpu_clock_mhz"] / FULL_CLOCK_MHZ for s in chosen
              if s.get("tree_3d_pct") is not None and s.get("gpu_clock_mhz")]
    return {"samples": len(chosen), "cpu_core_pct": cpu, "gpu_pct": gpu,
            # The mean and the heaviest tenth: a scene swings with its music, so a middle reading falls on either side.
            "card_share_pct": round(statistics.fmean(shares), 1) if shares else None,
            "card_share_heavy_pct": round(sorted(shares)[int(0.9 * (len(shares) - 1))], 1) if shares else None,
            "processor_share_pct": round(cpu / (os.cpu_count() or 1), 1) if cpu is not None else None,
            "gpu_ms_per_frame": round(gpu / 100.0 * 1000.0 / fps, 3) if gpu is not None and fps else None,
            # The 3D engine alone: the saver tree's, the compositor's and every process's (Task Manager's 3D graph),
            # with the GPU clock each sample ran at (a low clock inflates a %).
            "tree_3d_pct": median("tree_3d_pct"), "dwm_3d_pct": median("dwm_3d_pct"),
            "all_3d_pct": median("all_3d_pct"), "gpu_clock_mhz": median("gpu_clock_mhz"),
            "rss_mb": median("rss_mb"), "private_mb": median("private_mb"),
            "rss_mb_max": max(column("rss_mb"), default=None), "private_mb_max": max(column("private_mb"), default=None)}


#: How the recorded clip reaches the engine on each path (the tick's cost depends on it: phase-locked blocks never
#: arrive mid-tick, a capture thread's do).
AUDIO_DELIVERY = {
    True: (f"the clip's first {WORKER_PCM_LOOP_S:g} s, looped, handed to the engine in whole blocks at the worker's own "
           "cadence edges (PacedPcmSource): phase-locked to the tick, not a device's callback timing"),
    False: "the whole clip replayed as the loopback from a capture thread in real time (device-like callback timing)",
}


def tick_shares(summary: dict, *, worker_path: bool) -> dict:
    """The tick's and main's per-frame work as shares of their threads' time, labelled by process and by what was
    measured (gate 3 compares them in process and on the engine worker).

    A ``*_wall_share`` is the work's wall time per call (median) times its calls per second: how much of the time the
    thread is inside that work. It is **not** GIL hold time: it includes the time the thread waited for the GIL or
    was descheduled inside the call (at 87% system CPU most of an 11 ms tick can be waiting), and time inside C
    calls that release the GIL. A ``*_cpu_share`` is the thread's own CPU time inside the work (mean per call, from
    ``time.thread_time`` around every call, exact over a run though coarse per call) times its calls per second: what
    the thread actually ran, waits excluded. Python exposes no GIL hold time; the hold lies at or below the wall share
    and, where the work is pure Python, near the CPU share.

    ``tick_process``: where the logical tick ran. ``tick_to_publish_ms`` (from the trace, on that process's clock) is
    the tick's start (its authored now) to its publish record, before the wake; ``tick_wall_share`` is that times
    revisions/s, the same figure on both paths, in the process named by ``tick_process``.
    ``main_per_frame_work``: what the main process does per Visualizer frame; in process the logical tick
    (``logical_tick_ms``: ``_publish_logical_state``, capture + publish + the GUI wake), on the worker path the frame
    take (``frame_take_ms``: slot copy, decode and the owner's completion). ``main_wall_share`` / ``main_cpu_share``
    are its shares of its thread. ``worker_tick_ms`` / ``worker_tick_wall_share``: the engine worker's own tick in its
    own process (it never stalls main's threads; its CPU time is not read from here); None in process.
    ``audio_delivery``: how the recording reached the engine on this path."""
    def share(stats, rate, key="median"):
        value = (stats or {}).get(key)
        return round(value * rate / 1000.0, 2) if value is not None and rate else None

    tick_share = share(summary.get("tick_to_publish_ms"), summary.get("revisions_per_s"))
    if worker_path:
        take, rate = summary.get("frame_take_ms"), summary.get("publish_records_per_s")
        return {"tick_process": "engine_worker", "tick_wall_share": tick_share,
                "main_per_frame_work": "frame take (slot copy, decode, completion)",
                "main_wall_share": share(take, rate), "main_cpu_share": share(take, rate, "cpu_mean"),
                "worker_tick_ms": summary.get("tick_to_publish_ms"), "worker_tick_wall_share": tick_share,
                "audio_delivery": AUDIO_DELIVERY[True]}
    tick, rate = summary.get("logical_tick_ms"), summary.get("revisions_per_s")
    return {"tick_process": "main", "tick_wall_share": tick_share,
            "main_per_frame_work": "logical tick (_publish_logical_state: capture, publish, wake)",
            "main_wall_share": summary.get("logical_tick_wall_share"), "main_cpu_share": share(tick, rate, "cpu_mean"),
            "worker_tick_ms": None, "worker_tick_wall_share": None, "audio_delivery": AUDIO_DELIVERY[False]}


def waveform_pcm_receipt(phases: dict, *, recorded: bool, worker_path: bool) -> dict:
    """Fail closed unless the recorded PCM reached the live Waveform body, on whichever process ran it.

    In process the main side sees the body's own inputs (``eb_live_phases``' ``waveform_signals``: rows from
    ``WaveformRibbonFrameRuntime.advance``), and one row must carry bands above zero while playing with the body's own
    source identity. On the engine-worker path the body runs in the worker and main records no input rows; the receipt
    is then the frames main rendered (``waveform_frame_receipt``, ``eb_live_phases.note_waveform_frame``): at least one
    from a live body (playing, its source identity its own) whose published passage is above zero, which only audible
    input reaching that body moves (the worker plays the recording and refuses the device for its life). Input rows on
    the worker path mean the body ran in main (the run left the worker), so they fail too. No evidence on either path
    is an error. Without a recording (``--clip none``) nothing is required."""
    signals = phases.get("waveform_signals", [])
    receipt = phases.get("waveform_frame_receipt") or {}
    result = {"waveform_pcm_evidence": None, "waveform_signal_samples": len(signals),
              "waveform_burst_serial": max((row["bursts"] for row in signals), default=receipt.get("burst_serial", 0)),
              "waveform_frame_receipt": receipt or None}
    if not recorded:
        return result
    if worker_path:
        if signals:
            raise RuntimeError("Engine-worker run: the Waveform body ran in the main process "
                               f"({len(signals)} input rows); the run left the worker")
        if not receipt.get("rendered_frames"):
            raise RuntimeError("Recorded PCM never reached the engine worker's Waveform body "
                               "(no rendered frame from a live body with audible input)")
        result["waveform_pcm_evidence"] = "rendered worker frames (live body, passage > 0)"
        return result
    if not any(max(row["bands"]) > 0. and row["playing"] and row["source_identity"] == row["identity"][1:]
               for row in signals):
        raise RuntimeError("Recorded PCM never reached the live Waveform body")
    result["waveform_pcm_evidence"] = "body input rows (bands > 0, playing, own source)"
    return result


def hud_ages(perf_log: Path, mode: str) -> dict | None:
    ages = [float(m.group(1)) for line in perf_log.read_text(encoding="utf-8", errors="replace").splitlines()
            if f"viz_mode={mode} " in line and (m := re.search(r"viz_age_ms=([\d.]+)", line))]
    return _stats(ages[3:-2]) if len(ages) > 6 else None


# -- display power (--display-off) ---------------------------------------------------------------------------------
# The real Windows notification is injected through the production seam: the saver's own display-power window
# procedure receives WM_POWERBROADCAST / PBT_POWERSETTINGCHANGE with a GUID_CONSOLE_DISPLAY_STATE payload, exactly as
# Windows sends it. The panels are never powered off and no power setting changes.

POWER_SETTLE_S = 3.0          # seconds after each edge left out of a window's figures
RESUME_WINDOW_NS = 2_000_000_000


def parse_display_off(text: str) -> list[tuple[float, float]]:
    """``AT:FOR[,AT:FOR...]`` seconds after the runner starts -> sorted (off_at, on_at) pairs."""
    pairs = []
    for part in str(text).split(","):
        at, _, duration = part.partition(":")
        off_at, length = float(at), float(duration)
        if off_at <= 0.0 or length <= 0.0:
            raise ValueError(f"--display-off needs positive AT:FOR seconds, got {part!r}")
        pairs.append((off_at, off_at + length))
    pairs.sort()
    for (_, on_at), (next_off, _) in zip(pairs, pairs[1:]):
        if next_off < on_at:
            raise ValueError("--display-off windows overlap")
    return pairs


def send_display_state(state: int) -> tuple[bool, bool]:
    """In the saver's process: one console display state (0 off, 1 on, 2 dimmed) through its own power window's real
    procedure, as Windows sends it. (Whether the process has that window, whether the message was delivered.)"""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowExW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                           wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    from core.windows.display_power_notifier import (
        PBT_POWERSETTINGCHANGE, WINDOW_CLASS_PREFIX, WM_POWERBROADCAST, display_state_payload,
    )

    own, hwnd = os.getpid(), None
    while True:
        hwnd = user32.FindWindowExW(wintypes.HWND(-3), hwnd, None, None)    # HWND_MESSAGE children
        if not hwnd:
            return False, False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, name, 256)
        if pid.value == own and name.value.startswith(WINDOW_CLASS_PREFIX):
            break
    payload, result = display_state_payload(state), ctypes.c_size_t()
    return True, bool(user32.SendMessageTimeoutW(hwnd, WM_POWERBROADCAST, PBT_POWERSETTINGCHANGE,
                                                 ctypes.addressof(payload), 0x2, 5000, ctypes.byref(result)))


def _inject_display_power(out: Path, schedule: list[tuple[float, float]]) -> None:
    """Child side: send the console display state to the saver's own power window at the scheduled times."""
    began, log = time.monotonic(), (out / "power_edges.jsonl").open("a", encoding="utf-8")

    def send(state: int) -> None:
        listener, delivered = send_display_state(state)
        log.write(json.dumps({"state": state, "perf_ns": time.perf_counter_ns(), "wall": time.time(),
                              "listener": listener, "delivered": delivered}) + "\n")
        log.flush()

    def run() -> None:
        for off_at, on_at in schedule:
            for at, state in ((off_at, 0), (on_at, 1)):
                time.sleep(max(0.0, began + at - time.monotonic()))
                send(state)

    threading.Thread(target=run, name="srpss-live-check-display-power", daemon=True).start()


class _ProcessGpu:
    """Per-process GPU engine utilisation (Windows ``GPU Engine`` counters, summed over a process tree)."""

    def __init__(self) -> None:
        self._pdh = ctypes.WinDLL("pdh")
        self._query, self._counter = ctypes.c_void_p(), ctypes.c_void_p()
        ok = (self._pdh.PdhOpenQueryW(None, None, ctypes.byref(self._query)) == 0
              and self._pdh.PdhAddEnglishCounterW(self._query, r"\GPU Engine(*)\Utilization Percentage", None,
                                                 ctypes.byref(self._counter)) == 0)
        self.available = ok and self._pdh.PdhCollectQueryData(self._query) == 0

    def _readings(self) -> list[tuple[str, float]] | None:
        if not self.available or self._pdh.PdhCollectQueryData(self._query) != 0:
            return None

        class Item(ctypes.Structure):
            _fields_ = [("name", ctypes.c_wchar_p), ("status", wintypes.DWORD), ("value", ctypes.c_double)]

        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        self._pdh.PdhGetFormattedCounterArrayW(self._counter, 0x200, ctypes.byref(size), ctypes.byref(count), None)
        buffer = ctypes.create_string_buffer(size.value)
        if self._pdh.PdhGetFormattedCounterArrayW(self._counter, 0x200, ctypes.byref(size), ctypes.byref(count),
                                                   buffer) != 0:
            return None
        items = ctypes.cast(buffer, ctypes.POINTER(Item))
        return [(items[i].name, items[i].value) for i in range(count.value) if items[i].name]

    def sample(self, pids: set[int]) -> float | None:
        readings = self._readings()
        if readings is None:
            return None
        prefixes = tuple(f"pid_{pid}_" for pid in pids)
        return round(sum(value for name, value in readings if name.startswith(prefixes)), 2)

    def split(self, pids: set[int], dwm_pids: set[int]) -> dict:
        """One reading split by owner: the tree's every engine (``gpu_pct``, as ``sample``), and the 3D engine alone
        for the tree, for ``dwm.exe`` and summed over every process (what Task Manager's 3D graph shows)."""
        readings = self._readings()
        if readings is None:
            return {"gpu_pct": None}
        tree = tuple(f"pid_{pid}_" for pid in pids)
        dwm = tuple(f"pid_{pid}_" for pid in dwm_pids) or ("\0",)
        three_d = [(name, value) for name, value in readings if name.endswith("engtype_3D")]
        return {"gpu_pct": round(sum(v for n, v in readings if n.startswith(tree)), 2),
                "tree_3d_pct": round(sum(v for n, v in three_d if n.startswith(tree)), 2),
                "dwm_3d_pct": round(sum(v for n, v in three_d if n.startswith(dwm)), 2),
                "all_3d_pct": round(sum(v for _n, v in three_d), 2)}

    def by_pid(self) -> dict[int, float] | None:
        """GPU engine utilisation summed per process id (every process on the machine), None when unavailable."""
        readings = self._readings()
        if readings is None:
            return None
        totals: dict[int, float] = {}
        for name, value in readings:
            match = re.match(r"pid_(\d+)_", name)
            if match:
                totals[int(match.group(1))] = totals.get(int(match.group(1)), 0.0) + value
        return {pid: round(value, 2) for pid, value in totals.items()}


def _dwm_pids() -> set[int]:
    """The desktop compositor's process ids (``dwm.exe``; one per session)."""
    import psutil
    found = set()
    for process in psutil.process_iter(["name"]):
        if (process.info.get("name") or "").lower() == "dwm.exe":
            found.add(process.pid)
    return found


def _tree_cpu_seconds(pids: set[int]) -> float:
    import psutil
    total = 0.0
    for pid in pids:
        try:
            times = psutil.Process(pid).cpu_times()
            total += times.user + times.system
        except psutil.Error:
            continue
    return total


def analyse_display_power(trace: Path, edges: list[dict], samples: list[dict]) -> dict:
    """Off-state cost and resume shape, per edge pair, from the frame trace and per-second process samples."""
    sys.path.insert(0, str(ROOT))
    from tools.frame_trace_report import HEADER, RECORD, _read_trace_chain

    raw, _segments = _read_trace_chain(trace)
    events = sorted(RECORD.unpack_from(raw, HEADER.size + i * RECORD.size)[:2]
                    for i in range((len(raw) - HEADER.size) // RECORD.size))
    settle = int(POWER_SETTLE_S * 1e9)

    def window(begin_ns: int, end_ns: int) -> dict:
        seconds = max((end_ns - begin_ns) / 1e9, 1e-9)
        chosen = [s for s in samples if begin_ns <= s["perf_ns"] < end_ns]
        cpu = [s["cpu_core_pct"] for s in chosen if s.get("cpu_core_pct") is not None]
        gpu = [s["gpu_pct"] for s in chosen if s.get("gpu_pct") is not None]
        others = [s["cpu_others"] for s in chosen if "cpu_others" in s]
        count = lambda kind: sum(1 for ts, e in events if e == kind and begin_ns <= ts < end_ns)
        return {"seconds": round(seconds, 1), "swaps_per_s": round(count(6) / seconds, 2),
                "publishes_per_s": round(count(1) / seconds, 2), "saver_cpu_core_pct": _stats(cpu),
                "saver_gpu_pct": _stats(gpu), "others_cpu_pct": _stats(others), "samples": len(chosen)}

    pairs, offs = [], [e for e in edges if e["state"] == 0]
    for off in offs:
        on = next((e for e in edges if e["state"] == 1 and e["perf_ns"] > off["perf_ns"]), None)
        if on is None:
            continue
        # Windows never reach into a neighbouring pair (bursts): before ends at this OFF, after at the next OFF.
        previous_on = max((e["perf_ns"] for e in edges if e["state"] == 1 and e["perf_ns"] < off["perf_ns"]),
                          default=None)
        next_off = min((e["perf_ns"] for e in offs if e["perf_ns"] > on["perf_ns"]), default=None)
        before_start = max(off["perf_ns"] - (on["perf_ns"] - off["perf_ns"]), off["perf_ns"] - 30_000_000_000,
                           previous_on if previous_on is not None else 0)
        after_end = on["perf_ns"] + min(on["perf_ns"] - off["perf_ns"], 30_000_000_000)
        resume_end = on["perf_ns"] + RESUME_WINDOW_NS
        if next_off is not None:
            after_end, resume_end = min(after_end, next_off), min(resume_end, next_off)
        swaps_after = [ts for ts, e in events if e == 6 and ts >= on["perf_ns"]]
        resume = [ts for ts in swaps_after if ts < resume_end]
        gaps = [(b - a) / 1e6 for a, b in zip(resume, resume[1:])]
        # The logical side of resume: a hole here (rather than in swaps) is a time-gap / cadence failure.
        published = [ts for ts, e in events if e == 1 and on["perf_ns"] <= ts < resume_end]
        publish_gaps = [(b - a) / 1e6 for a, b in zip(published, published[1:])]
        pairs.append({
            "listener": bool(off.get("listener")), "delivered": bool(off.get("delivered") and on.get("delivered")),
            "on_before": window(before_start + settle, off["perf_ns"]),
            "off": window(off["perf_ns"] + settle, on["perf_ns"]),
            "on_after": window(on["perf_ns"] + settle, after_end),
            "first_swap_after_on_ms": round((swaps_after[0] - on["perf_ns"]) / 1e6, 1) if swaps_after else None,
            "resume_2s": {"seconds": round((resume_end - on["perf_ns"]) / 1e9, 2),
                          "frames": len(resume), "swap_gap_ms": _stats(gaps),
                          "late_pct": round(100.0 * sum(g > LATE_MS for g in gaps) / max(len(gaps), 1), 1),
                          "max_gap_ms": round(max(gaps), 1) if gaps else None,
                          "publishes": len(published), "publish_gap_ms": _stats(publish_gaps),
                          "max_publish_gap_ms": round(max(publish_gaps), 1) if publish_gaps else None,
                          "first_publish_after_on_ms": (round((published[0] - on["perf_ns"]) / 1e6, 1)
                                                        if published else None)},
        })
    return {"edges": edges, "pairs": pairs}


# -- the invisible runner (child process) -------------------------------------------------------------------------
# The three runner-side pieces below are shared with ``tools/d1_run.py`` (the lead's Display 1 run harness).

def isolate_profile_paths(out: Path) -> None:
    """Runner side: the saver reads and writes ``<out>/profile`` and logs to ``<out>/logs``.

    Explicit path injection, no process environment edits; both resolvers are installed before application imports
    can retain their path functions.
    """
    from core.settings import storage_paths, json_store
    profile_root=(out/'profile').resolve()
    storage_paths._appdata_root=lambda:profile_root
    json_store._default_appdata_dir=lambda:profile_root
    from core.logging import logger
    logs=(out/'logs').resolve()
    logger._FORCED_LOG_DIR=logs
    # The Diagnostic flavour does not read the forced folder (it logged into the checkout's own ``logs``).
    logger._select_diagnostic_log_dir=lambda _exe_path:logger._select_log_dir(logs, logger._BASE_DIR)


def install_invisible_windows(screens: set[int] | None = None) -> None:
    """Runner side: every saver display window (or, with ``screens``, the windows on those screen indices) is
    presented, yet shows no pixel and takes no click.

    Invisible but presented like a visible window: an empty window region clips every pixel and every click, while
    the window stays an ordinary (non-layered) one, so its swap is paced by its own display. Opacity 0 or
    WindowTransparentForInput would make it layered, and a layered window's swap is not vsync-paced (it ran at the
    90 Hz publication rate on a 60 Hz panel). ``screens`` (``tools/d1_run.py --with-hidden-display``): the other
    windows stay exactly as the product makes them.
    """
    from PySide6.QtCore import Qt
    from rendering.quick import state, window

    def invisible(window_flags):
        return ((window_flags & ~Qt.WindowType.WindowStaysOnTopHint) | Qt.WindowType.Tool
                | Qt.WindowType.WindowDoesNotAcceptFocus)

    from tools.hidden_window_region import set_empty_region

    queue_meta_call = window.QuickDisplayWindow._queue_meta_call
    chosen = None if screens is None else {int(index) for index in screens}

    def hidden(quick_window) -> bool:
        return chosen is None or int(quick_window.screen_index) in chosen

    def invisible_queue(self, method):
        # show_on_screen has committed screen/geometry before reaching this edge. Guard before the queued
        # invocation exists: an exception after queueing cannot retract a show already handed to Qt.
        if method in ("show", "showFullScreen") and hidden(self):
            set_empty_region(int(self.winId()))
        return queue_meta_call(self, method)

    if chosen is None:
        flags = state.QuickWindowPolicy.flags
        state.QuickWindowPolicy.flags = lambda self: invisible(flags(self))
    else:
        # The policy does not know its screen; the window does, once constructed (before it is shown).
        construct = window.QuickDisplayWindow.__init__

        def construct_hidden(self, *args, **kwargs):
            construct(self, *args, **kwargs)
            if hidden(self):
                self.setFlags(invisible(self.flags()))

        window.QuickDisplayWindow.__init__ = construct_hidden
    window.QuickDisplayWindow._queue_meta_call = invisible_queue


def install_recorded_music(stack, clip: Path | None, *, clip_start: float, seconds: float, app_args) -> None:
    """Runner side: recorded music where the loopback would deliver it, and playback truth to match. ``clip`` None:
    silence, and playback as the system reports it; no sound device is opened either way.

    The whole live audio path runs (capture callback, mono mix, DSP, analysis lane) whatever the machine is playing.
    """
    from tools.visualizer_replay.live_audio import RecordedLoopback, recorded_pcm
    from widgets.spotify_visualizer import audio_worker
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    if clip is None:
        import numpy as np

        pcm, rate = np.zeros(int(48000 * WORKER_PCM_LOOP_S), np.float32), 48000
    else:
        pcm, rate = recorded_pcm(clip, start=clip_start, seconds=seconds + 60.0)
        set_playing = QuickDisplayVisualizerOwner.set_playing
        QuickDisplayVisualizerOwner.set_playing = (
            lambda self, _playing, *, observed_ts=None: set_playing(self, True, observed_ts=observed_ts))
    audio_worker.create_audio_capture = lambda config=None: RecordedLoopback(config, pcm, rate)
    if engine_worker_path(app_args):
        # The engine worker captures in its own process: every session it hosts plays the same recording on the
        # worker's audio clock and refuses the device (the link's recorded-capture control, as its gates use it).
        from widgets.spotify_visualizer import engine_worker_link

        stack.enter_context(engine_worker_link.recorded_capture_for_testing(
            pcm=pcm[: int(rate * WORKER_PCM_LOOP_S)], pcm_rate=int(rate)))


def _discard_perf_hud_text(scene) -> None:
    """Consume sampled HUD text without dirtying the QML labels in the timing control."""
    scene._perf_hud_pending = None


def saver_argv(seconds: float, display: int | None, no_updates: bool, app_args) -> list[str]:
    """The saver's argv. ``--only-display`` is the product's process-wide admission (``core.diagnostics.experiment_flags``):
    ``DisplayManager._get_allowed_screen_indices`` reads it on every display generation the run builds, a Settings
    rebuild included, in place of the profile's selected displays."""
    return [str(ROOT / "main_dashboard.py"), "--perf", "--usage", "--frame-trace", "--exit-after", str(int(seconds)),
            *(["--noupdates"] if no_updates else []), *(["--only-display", str(display)] if display is not None else []),
            *app_args, "/s"]


def _runner(out: Path, seconds: float, visible: bool, clip: Path | None, clip_start: float, mode: str,
            display_off: list[tuple[float, float]] | None = None,
            settings_roundtrip: list[float] | None = None, roundtrip_memory: tuple[str, ...] = (),
            app_args: tuple[str, ...] = (), mode_switch: list[float] | None = None, display: int | None = None,
            settings: tuple[tuple[str, object], ...] = (), no_updates: bool = False,
            transition_session: list[str] | None = None, no_perf_hud_text: bool = False,
            orbit_reset: list[float] | None = None, stills: list[float] | None = None,
            gpu_units: float | None = None, still_frames: int = 4, still_gap_ms: int = 17,
            settings_session: dict | None = None) -> None:
    import contextlib

    began = time.monotonic()
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    if roundtrip_memory:
        from tools.live_check_settings_roundtrip import RoundTripMemoryProbe

        RoundTripMemoryProbe.start_tracing(roundtrip_memory)     # before the application's imports
    from tools import eb_live_phases as phases

    isolate_profile_paths(out)
    # --usage as the operator always runs: its sampler is part of the live shape (a 15 s GIL-held hitch, 2026-10-31).
    # ``display``: the product's RUN flag naming one screen (the saver's logs number them), so a run measures one size.
    sys.argv = saver_argv(seconds, display, no_updates, app_args)
    phases.production_startup()
    from tools import tool_backend

    tool_backend.take_the_core(tool_backend.pipeline_cache_home())
    if gpu_units is not None:
        from tools import live_check_gpu_units

        live_check_gpu_units.install(out, gpu_units)
    if settings:
        # Written through the real SettingsManager of the copied profile and read back, as ``tools/d1_run.py`` does.
        from tools.d1_run import apply_settings

        try:
            applied = apply_settings(list(settings), application="Dashboard")
        except (KeyError, ValueError, RuntimeError) as exc:
            (out / "settings_refused.txt").write_text(str(exc), encoding="utf-8")
            print(f"REFUSED setting: {exc}", file=sys.stderr)
            raise SystemExit(6) from None
        (out / "applied_settings.json").write_text(json.dumps(applied, indent=1, default=str), encoding="utf-8")
    if not visible:
        install_invisible_windows()
    stack = contextlib.ExitStack()
    if no_perf_hud_text:
        from unittest.mock import patch

        from rendering.quick.scene_controller import QuickSceneController

        stack.enter_context(patch.object(QuickSceneController, "_write_perf_hud_text", _discard_perf_hud_text))
    if clip is not None:
        install_recorded_music(stack, clip, clip_start=clip_start, seconds=seconds, app_args=app_args)
    phases._install()
    if engine_worker_path(app_args):
        phases._install_frame_take()          # main's per-frame cost on the worker path (the tick runs in the worker)
    if mode=='waveform_ribbon':phases._install_waveform()
    if display_off:
        _inject_display_power(out, display_off)
    if settings_roundtrip:
        # The engine's real Settings path at each time; the dialog never shows (tools/live_check_settings_roundtrip.py).
        from tools.live_check_settings_roundtrip import RoundTripMemoryProbe, SettingsRoundTripDriver

        probe = RoundTripMemoryProbe(roundtrip_memory, out_dir=out) if roundtrip_memory else None
        driver = SettingsRoundTripDriver(settings_roundtrip, began=began, state_path=out / "settings_roundtrip.json",
                                         memory_probe=probe)
        driver.install()
        atexit.register(driver.finish)
    still_driver = None
    if stills:
        # Full-resolution grabs of the shown display (tools/live_check_stills.py): a stills run, never T's. One driver
        # a run: a Settings session's own stills go through it too, so one stills.json lists both (installed below, in
        # its place among the engine patches).
        from tools.live_check_stills import StillsDriver

        still_driver = StillsDriver(stills, began=began, out_dir=out, frames=still_frames, gap_ms=still_gap_ms)
    if settings_session:
        # Open/browse/close cycles on the real Settings path, nothing patched out (tools/live_check_settings_session.py).
        from tools.live_check_settings_roundtrip import RoundTripMemoryProbe
        from tools.live_check_settings_session import SettingsSessionDriver

        probe = RoundTripMemoryProbe(roundtrip_memory, out_dir=out) if roundtrip_memory else None
        session_runner = SettingsSessionDriver(settings_session, began=began, state_path=out / "settings_session.json",
                                               out_dir=out, memory_probe=probe, display=display, stills=still_driver)
        session_runner.install()
        atexit.register(session_runner.finish)
    if mode_switch:
        # The production cycle gesture at each time, one at a time (tools/live_check_mode_switch.py).
        from tools.live_check_mode_switch import ModeSwitchDriver

        from tools.live_check_settings_roundtrip import RoundTripMemoryProbe

        # --roundtrip-memory without round trips classifies at each completed switch instead (same probe, R-175).
        probe = (RoundTripMemoryProbe(roundtrip_memory, out_dir=out)
                 if roundtrip_memory and not settings_roundtrip else None)
        switcher = ModeSwitchDriver(mode_switch, began=began, state_path=out / "mode_switch.json", memory_probe=probe)
        switcher.install()
        atexit.register(switcher.finish)
    if orbit_reset:
        # The production orbit drag and release, then the camera reset (tools/live_check_view_orbit.py).
        from tools.live_check_view_orbit import ViewOrbitDriver

        orbiter = ViewOrbitDriver(orbit_reset, began=began, state_path=out / "view_orbit.json")
        orbiter.install()
        atexit.register(orbiter.finish)
    if still_driver is not None:
        still_driver.install()
        atexit.register(still_driver.finish)
    if transition_session:
        # One transition per image change in a fixed order; each run is recorded with its id (the parent cuts windows).
        session_driver = live_check_transition_session.TransitionSessionDriver(
            transition_session, began=began, state_path=out / "transition_session.json")
        session_driver.install()
    atexit.register(lambda: (out / "phases.json").write_text(json.dumps(phases._summary(), indent=1), encoding="utf-8"))
    atexit.register(_write_native_live, out)
    import runpy
    with stack:
        runpy.run_path(str(ROOT / "main_dashboard.py"), run_name="__main__")


def _write_native_live(out: Path) -> None:
    """At the runner's exit: the native core's process-wide counters (``composite_live``: compute dispatches, skipped
    entries, the ABI 46 ``compute_geometry_holds``), when the run loaded the core (the native route); nothing else."""
    try:
        from rendering.quick.bootstrap import native_core

        core = native_core()
        if core is not None:
            (out / "native_live.json").write_text(json.dumps(core.composite_live(), indent=1), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - a report extra, never the run's verdict
        (out / "native_live_error.txt").write_text(repr(exc), encoding="utf-8")


# -- parent: profile, load, guard, report -------------------------------------------------------------------------

# Windows-only harness; the module still imports elsewhere so its portable helpers stay testable.
if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
else:
    _user32 = _EnumWindowsProc = None


def _visible_window_violations(pids: set[int]) -> list[str]:
    """Visible windows of ``pids`` that could show a pixel or take a click: anything but a non-topmost window
    with an empty window region (or one fully transparent, click-through and layered)."""
    found: list[str] = []

    def check(hwnd, _lparam):
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and _user32.IsWindowVisible(hwnd):
            shows = window_could_show(hwnd)
            if shows is not None:
                found.append(shows)
        return True

    _user32.EnumWindows(_EnumWindowsProc(check), 0)
    return found


def window_could_show(hwnd) -> str | None:
    """A description of a visible window that could show a pixel or take a click, or None when it cannot (a
    non-topmost window with an empty window region, or one fully transparent, click-through and layered)."""
    gdi32 = ctypes.WinDLL("gdi32")
    style = _user32.GetWindowLongW(hwnd, -20)                       # GWL_EXSTYLE
    region = gdi32.CreateRectRgn(0, 0, 0, 0)
    empty = _user32.GetWindowRgn(hwnd, region) == 1                 # NULLREGION
    gdi32.DeleteObject(region)
    alpha, flags, key = ctypes.c_ubyte(), wintypes.DWORD(), wintypes.DWORD()
    layered = _user32.GetLayeredWindowAttributes(hwnd, ctypes.byref(key), ctypes.byref(alpha), ctypes.byref(flags))
    transparent = (style & 0x80000 and style & 0x20 and layered and flags.value & 2 and alpha.value == 0)
    if style & 0x8 or not (empty or transparent):
        title, name = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(hwnd, title, 256)
        _user32.GetClassNameW(hwnd, name, 256)
        return f"hwnd {hwnd} '{title.value}' class {name.value} exstyle {style:#x} alpha {alpha.value}"
    return None


def usage_summary(usage_log: Path) -> dict | None:
    """The usage sampler's cost and what it walks (the operator always runs with --usage)."""
    if not usage_log.exists():
        return None
    rows = re.findall(r"collect_ms=([\d.]+).*?processes=(\d+) children=(\d+).*?threads_app=(\d+) handles_app=(\d+)",
                      usage_log.read_text(encoding="utf-8", errors="replace"))[1:]  # the first sample primes caches
    if not rows:
        return None
    column = lambda i: [float(row[i]) for row in rows]
    return {"samples": len(rows), "collect_ms": _stats(column(0)), "processes": statistics.median(column(1)),
            "threads": statistics.median(column(3)), "handles": statistics.median(column(4))}


def _tree_snapshot(pid: int) -> list[dict]:
    """Name, thread count and command of every process in the saver's tree (what the usage sampler walks)."""
    import psutil
    snapshot = []
    try:
        processes = [psutil.Process(pid), *psutil.Process(pid).children(recursive=True)]
    except psutil.Error:
        return snapshot
    for process in processes:
        try:
            snapshot.append({"pid": process.pid, "parent": process.ppid(), "name": process.name(),
                             "threads": process.num_threads(), "cmd": " ".join(process.cmdline())[:200]})
        except psutil.Error:
            continue
    return snapshot


def _process_tree(pid: int) -> set[int]:
    import psutil
    try:
        process = psutil.Process(pid)
        return {pid, *(child.pid for child in process.children(recursive=True))}
    except psutil.Error:
        return {pid}


def _tree_create_times(pid: int) -> dict[int, float]:
    import psutil
    found: dict[int, float] = {}
    try:
        for process in [psutil.Process(pid), *psutil.Process(pid).children(recursive=True)]:
            try:
                found[process.pid] = process.create_time()
            except psutil.Error:
                continue
    except psutil.Error:
        pass
    return found


def _kill_tree(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def frozen_profile_overrides(mode: str) -> dict:
    """The mode's Visualizer settings from the reactivity proofs' frozen set (a key the spec gained later resolves to
    its canonical default): the values a frozen run writes as the mode's Custom snapshot."""
    from core.settings.visualizer_presets import build_normalized_custom_snapshot
    from tests._visualizer_frozen_settings import frozen_visualizer_settings

    snapshot = build_normalized_custom_snapshot(mode, dict(frozen_visualizer_settings(mode)))
    snapshot.pop("mode", None)
    return snapshot


def _prepare_profile(out: Path, mode: str | None, preset: int | None, overrides: dict, *, appdata_root=None,
                     settings_folder: str = "SRPSS_Dashboard") -> Path:
    """Copy Dashboard's settings profile (``SRPSS_Dashboard``) and the shared data root (``SRPSS``); edit only the copy.

    The source is the one frozen set (``tests/fixtures/saver_frozen_profile``) unless ``appdata_root`` names another
    root; on the frozen set a mode with no ``preset`` runs its frozen Visualizer settings as the Custom snapshot, with
    ``overrides`` on top. An explicit root keeps its own Visualizer, as before.

    ``settings_folder`` is the profile whose Visualizer is set (``SRPSS`` for the ordinary saver, ``tools/d1_run.py``
    ``--entry main``); ``mode=None`` copies without touching the Visualizer.
    """
    frozen = appdata_root is None
    appdata = FROZEN_PROFILE if frozen else Path(appdata_root)
    if frozen:
        from tools.freeze_saver_profile import WALLPAPER_FOLDER
        if not Path(WALLPAPER_FOLDER).is_dir():
            raise FileNotFoundError(f"the frozen set's wallpaper folder is missing: {WALLPAPER_FOLDER}")
        if mode is not None and preset is None:
            overrides = {**frozen_profile_overrides(mode), **overrides}
    profile = out / "profile"
    shutil.copytree(appdata / "SRPSS", profile / "SRPSS")
    for name in ("SRPSS_MC", "SRPSS_Dashboard"):
        source = appdata / name
        if source.exists():
            shutil.copytree(source, profile / name)
    # Resolve on the disposable copy: the canonical migration owns conflicts
    # and failures, without ever moving the operator's real directory.
    from core.settings.json_store import determine_storage_path
    determine_storage_path("Dashboard", base_dir=profile)
    if not (profile / "SRPSS_Dashboard").is_dir():
        raise FileNotFoundError(f"Dashboard settings profile missing in {appdata}")
    if mode is None:
        return out / "profile"
    # The copy is edited through the store's public calls (the profile is the v3 owner files, or a one-file profile
    # the manager migrates): never by reading or writing a profile file here.
    from core.settings import SettingsManager
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, resolve_effective_enabled_modes
    from core.settings.visualizer_presets import VISUALIZER_CUSTOM_STORAGE_KEY
    folder = profile / settings_folder
    if not any((folder / name).is_file() for name in ("settings_v3.json", "settings_v2.json")):
        raise FileNotFoundError(f"settings profile missing in {folder}")
    application = "Dashboard" if settings_folder == "SRPSS_Dashboard" else "Screensaver"
    manager = SettingsManager(application=application, storage_base_dir=profile)
    visualizer = dict(manager.get("widgets.spotify_visualizer") or {})
    visualizer["mode"] = mode
    # A mode the profile has switched off would start another one in its place (the product's rule), so it is on here.
    visualizer["mode_activation"] = build_visualizer_mode_activation(
        [*resolve_effective_enabled_modes(visualizer.get("mode_activation")), mode])
    if preset is not None:
        visualizer[f"preset_{mode}"] = preset - 1
    if overrides:
        from core.settings.visualizer_presets import (
            resolve_visualizer_activation_payload, get_custom_preset_index,
            build_normalized_custom_snapshot,
        )
        # Curated artwork owns its settings and would overwrite raw --set values
        # at activation. Resolve it first, then use the real Custom authority in
        # this disposable profile. Never edit a user's authored preset file.
        visualizer.update(resolve_visualizer_activation_payload(visualizer,mode=mode).resolved_config)
        visualizer.update(overrides)
        visualizer[f"preset_{mode}"] = get_custom_preset_index(mode)
        cache = dict(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {})
        cache[mode] = build_normalized_custom_snapshot(mode,visualizer)
    else:
        cache = dict(manager.get(VISUALIZER_CUSTOM_STORAGE_KEY) or {})
    # The section and the Custom cache are one change set, one commit across the two owner files.
    manager.replace_visualizer_runtime_preset_state(visualizer, cache)
    if not manager.flush(timeout=10.0):
        raise RuntimeError("the copied profile's settings did not reach disk")
    return out / "profile"


#: The one frozen settings set every saver run uses unless a profile root is named (``tools/freeze_saver_profile.py``).
FROZEN_PROFILE = ROOT / "tests" / "fixtures" / "saver_frozen_profile"

# The profile folders' settings, kept beside the results once the copy is deleted.
#: Per profile folder, the tag its kept files carry; each profile file found (the v3 owner files, or a one-file
#: ``settings_v2.json`` the run never migrated) is kept as ``run_<stem><tag>.<rest>`` (``run_settings_v3_dashboard
#: .visualizer.json``).
RUN_SETTINGS = (("SRPSS", ""), ("SRPSS_Dashboard", "_dashboard"))
from tools.profile_copy import PROFILE_FILES  # noqa: E402  (the one list of the profile's files; stdlib-only at import)


def retire_profile_copy(out: Path) -> list[Path]:
    """Keep the run's settings files beside the results, then delete ``<out>/profile`` (every run, every path).

    The copy holds the shared data root too (Steam image cache, backups, encrypted Gmail credentials): 9.8 GB
    over 36 runs before this. Nothing the summary or the reports read lives in it.
    """
    profile = out / "profile"
    kept: list[Path] = []
    for folder, tag in RUN_SETTINGS:
        for file_name in PROFILE_FILES:
            source = profile / folder / file_name
            if file_name == "settings_v2.json" and (profile / folder / "settings_v3.json").is_file():
                continue                                    # the older copy of a profile that now is the v3 set
            if source.is_file():
                stem, _, rest = file_name.partition(".")
                target = out / f"run_{stem}{tag}.{rest}"
                shutil.copyfile(source, target)
                kept.append(target)
    if profile.exists():
        shutil.rmtree(profile)
    return kept


#: The run deadline's graces around ``--seconds`` (the saver's ``--exit-after``), as ``tools/d1_run.py``'s watchdog.
RUN_STARTUP_GRACE_S = 90.0
RUN_TEARDOWN_GRACE_S = 45.0
#: The exit code of a run whose saver outlived its deadline (killed, never waited on).
EXIT_DEADLINE = 7


def run_deadline_s(seconds: float) -> float:
    """How long the parent waits for the runner from its start: ``--exit-after`` plus the startup and teardown
    graces. Past it the saver is taken as hung: its tree is killed and the run fails (``EXIT_DEADLINE``)."""
    return RUN_STARTUP_GRACE_S + float(seconds) + RUN_TEARDOWN_GRACE_S


def _start_load(profile: str, seconds: float, out: Path) -> subprocess.Popen:
    process = subprocess.Popen([sys.executable, str(ROOT / "tools" / "gpu_load_generator.py"), "--seconds",
                                str(seconds), "--profile", profile], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, cwd=ROOT)
    log = (out / "load.txt").open("w", encoding="utf-8")
    ready = threading.Event()

    def pump():
        for line in process.stdout:
            log.write(line)
            log.flush()
            if "ready" in line:
                ready.set()
    threading.Thread(target=pump, daemon=True).start()
    if not ready.wait(90):
        _kill_tree(process.pid)
        raise RuntimeError("the load generator never reported ready (see load.txt)")
    return process


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", required=True,
                        help="a Visualizer mode id, or 'none': the profile's Visualizer is left as it is and no "
                             "Visualizer figure is required (a transition row; pair it with --setting "
                             "widgets.spotify_visualizer.enabled=false)")
    parser.add_argument("--display", type=int, metavar="N",
                        help="run on screen N only (the product's --only-display, windows still invisible): one "
                             "measured size. REQUIRED and never the primary screen, unless the run is on Qt's offscreen "
                             "platform; a refused run exits 8 before anything is created "
                             "(tools/live_check_display_guard.py)")
    parser.add_argument("--setting", action="append", default=[], type=parse_setting, metavar="DOTTED.KEY=JSON",
                        help="any persisted setting, written to the copied profile through SettingsManager and read "
                             "back (as tools/d1_run.py --setting); a refused key fails the run (exit 6)")
    parser.add_argument("--no-updates", action="store_true",
                        help="the saver's --noupdates: cached feeds, mail and weather, no live network")
    parser.add_argument("--profile-source", type=Path, metavar="APPDATA_ROOT",
                        help="copy profiles from this explicit root instead of the frozen set (tests/fixtures/"
                             "saver_frozen_profile): a test-owned root for synthetic lifecycle checks, or %%APPDATA%% "
                             "only to reproduce the operator's own setup (no fallback if missing)")
    parser.add_argument("--no-perf-hud-text", action="store_true",
                        help="suppress PERF HUD text writes for a timing control while retaining PERF sampling")
    parser.add_argument("--process-samples", action="store_true",
                        help="sample the saver tree once a second (CPU of a core, GPU engine utilisation, RSS and "
                             "private memory) and report the steady window as summary['process']")
    parser.add_argument("--preset", type=int, help="curated preset, 1-based (default: the frozen set's settings for the mode; with a named "
                             "profile, that profile's own)")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON",
                        help="visualizer setting override, written into the copied profile only")
    parser.add_argument("--seconds", type=float, default=120.0)
    parser.add_argument("--load", default="none", help="gpu_load_generator profile (e.g. game60: lead only, after the operator's yes), or 'none' (default)")
    parser.add_argument("--visible", action="store_true", help="an ordinary visible Dashboard run (takes one display)")
    parser.add_argument("--clip", default=str(DEFAULT_CLIP),
                        help="recorded-music JSONL replayed as the loopback, or 'none' for the machine's own audio")
    parser.add_argument("--clip-start", type=float, default=0.0, help="seconds into the recording")
    parser.add_argument("--out", type=artifact_paths.evidence_arg,
                        help="output folder (default .artifacts/evidence/visualizers/<mode>/live_check/"
                             "<YYYYMMDD>_<label>; inside the repository it must follow that layout)")
    parser.add_argument("--label", help="run label for the default output folder (default p<preset>_<time>)")
    parser.add_argument("--display-off", metavar="AT:FOR[,AT:FOR]",
                        help="inject the console display OFF at AT s after the runner starts and ON again FOR s later, "
                             "through the saver's own WM_POWERBROADCAST window procedure (panels are never touched)")
    parser.add_argument("--settings-roundtrip", metavar="AT[,AT]", type=parse_settings_roundtrip,
                        help="drive the engine's real Settings path (stop, teardown, barriers, dialog, replacement) "
                             "AT s after the runner starts; the dialog never shows. Fails the run on a barrier "
                             "timeout, a reveal without a GC re-freeze or a process exit")
    parser.add_argument("--roundtrip-memory", metavar="census[,collect][,tracemalloc][,map][,heap]", type=parse_roundtrip_memory,
                        default=(), help="with --settings-roundtrip: classify what each round trip leaves behind "
                                         "at every reveal; with --mode-switch alone, at every completed switch "
                                         "(runner only; settings_roundtrip_memory.json)")
    parser.add_argument("--settings-session", metavar="KEY=VALUE[,KEY=VALUE]", type=parse_settings_session,
                        help="open, browse and close the REAL Settings dialog (nothing patched out; invisible via an "
                             "empty window region) cycles=N times from first=S s, recording every display, owner and "
                             "counter identity, the census and the GC record per open/close "
                             "(tools/live_check_settings_session.py: cycles, dwell, settle, browse, first, reopen, "
                             "negative=rebuild|freeze|collect|retain, expect=preserved|full-stop; "
                             "edit=family+chrome+dimming+look+otherlook+unknown+revert with expect=live|close-apply|"
                             "rebuild makes named edits in the open session: tools/live_check_settings_edits.py; "
                             "resume=SECONDS compares a stretch before the first session with one after the last "
                             "(with --process-samples): tools/live_check_resume.py); a gate that "
                             "fails, or a negative control it does not catch, fails the run")
    parser.add_argument("--mode-switch", metavar="AT[,AT]", type=parse_mode_switch,
                        help="make the production mode-cycle gesture AT s after the runner starts (one at a time); "
                             "a switch that never completes fails the run")
    parser.add_argument("--orbit-reset", metavar="ORBIT_AT,RESET_AT", type=parse_orbit_reset,
                        help="make the production camera orbit (a short drag and its release: the view saved) at "
                             "ORBIT_AT s and the camera reset at RESET_AT s after the runner starts, and time each "
                             "write's GUI commit against the trace's swaps (view_orbit_summary.json); a write that "
                             "never commits fails the run")
    parser.add_argument("--stills", metavar="AT[,AT]", type=parse_stills,
                        help="grab the shown display's window at full resolution AT s after the runner starts, "
                             "4 consecutive grabs each (stills/, stills_summary.json); a grab holds its frame, so a "
                             "stills run is never T's; a time with no grab fails the run")
    parser.add_argument("--still-frames", type=int, default=4,
                        help="grabs per --stills time (a burst: frame-to-frame flicker and judder in sequence); each "
                             "grab holds its full-resolution frame until the exit, so keep bursts short")
    parser.add_argument("--still-gap-ms", type=int, default=17, help="milliseconds between a burst's grabs")
    parser.add_argument("--transition-session", metavar="NAME[,NAME]", type=parse_session_names,
                        help="cycle these transitions (setting names) in this fixed order, one per image change, and "
                             "report each one's window cut from the frame trace as summary['transition_session'] "
                             "(tools/live_check_transition_session.py); a transition with no complete window fails the run")
    parser.add_argument("--app-arg", action="append", default=[], type=parse_app_arg, metavar="=TOKEN",
                        help="an experiment-flag token added to the saver's argv, e.g. --app-arg=--viz-in-process "
                             "(the in-process control; the engine worker is the default)")
    parser.add_argument("--resource-readings", action="store_true",
                        help="read the saver's process tree from outside every second and --settle s after each "
                             "reveal / completed mode switch; growth fails the run (resource_summary.json)")
    parser.add_argument("--settle", type=float, default=live_check_resources.DEFAULT_SETTLE_S,
                        help="seconds after a lifecycle edge before its resource reading (default %(default)s)")
    parser.add_argument("--gpu-units", type=float, default=None, metavar="AT",
                        help="the native core's GPU timer in the saver (adds --app-arg=--gpu-pass-timing), every "
                             "sample kept with its pass, and AT s after start its per-unit form "
                             "(tools/live_check_gpu_units.py: gpu_samples.jsonl, gpu_units_summary.json)")
    parser.add_argument("--runner", action="store_true", help=argparse.SUPPRESS)
    return parser


def parse_setting(text: str) -> tuple[str, object]:
    """``DOTTED.KEY=JSON`` -> (key, value)."""
    key, separator, raw = str(text).partition("=")
    if not separator or not key.strip():
        raise argparse.ArgumentTypeError(f"expected KEY=JSON, got {text!r}")
    try:
        return key.strip(), json.loads(raw)
    except json.JSONDecodeError:
        raise argparse.ArgumentTypeError(f"{key}: the value must be JSON (e.g. 5, true, \"text\"), got {raw!r}") from None


VISUALIZER_SECTION = "widgets.spotify_visualizer."


def split_mode_settings(mode: str, settings, overrides: dict) -> tuple[list[tuple[str, object]], dict]:
    """Route ``--setting`` keys that are a Visualizer mode's spec'd settings into the Custom-slot overrides.

    A key written beside a curated preset slot is replaced by the slot's values when the mode activates (the same
    reason ``--set`` goes through the Custom authority), so the log said "applied" while the preset drew. Both the
    bare spec key and its ``widgets.spotify_visualizer.`` form reach the real owner this way; everything else stays
    a plain persisted setting.
    """
    from core.settings.visualizer_mode_settings import spec_control

    rest: list[tuple[str, object]] = []
    merged = dict(overrides)
    for key, value in settings:
        bare = key[len(VISUALIZER_SECTION):] if key.startswith(VISUALIZER_SECTION) else key
        if mode != "none" and "." not in bare and spec_control(bare) is not None:
            merged[bare] = value
        else:
            rest.append((key, value))
    return rest, merged


def parse_app_arg(text: str) -> str:
    """An experiment admission for the saver's argv (``core.diagnostics.experiment_flags``); nothing else reaches it
    (a mode, display or log-root token could make the run visible or move its logs away from the report)."""
    from core.diagnostics.experiment_flags import ONLY_DISPLAY_FLAG, experiment_flag_tokens

    token = str(text)
    if token == "--gui-stall-stacks":            # the frame trace's separate stack admission (a diagnostic, log-dir only)
        return token
    needs_value =("--abc-drive", "--abc-layout-slot", "--abc-exclude-seconds")      # only their "=" form is one token
    if (experiment_flag_tokens([token]) != (token,) or token.startswith(("--log-dir=", ONLY_DISPLAY_FLAG))
            or token in needs_value):
        raise ValueError(f"--app-arg takes one experiment-flag token (e.g. --viz-in-process), got {token!r}")
    return token


def _session_text(spec: dict) -> str:
    """The parsed ``--settings-session`` spec as the option text the runner parses again."""
    names = {field: option for option, (field, _kind) in SETTINGS_SESSION_OPTIONS.items()}
    return ",".join(f"{names[key]}={value}" for key, value in spec.items())


def runner_command(args, out: Path, clip: Path | None) -> list[str]:
    """The child command line: every option the runner needs, forwarded as given."""
    return ([sys.executable, str(Path(__file__).resolve()), "--runner", "--mode", args.mode, "--seconds",
             str(args.seconds), "--out", str(out), "--clip", str(clip or "none"), "--clip-start",
             str(args.clip_start)] + (["--visible"] if args.visible else [])
            + (["--display", str(args.display)] if args.display is not None else [])
            + (["--no-updates"] if args.no_updates else [])
            + (["--no-perf-hud-text"] if args.no_perf_hud_text else [])
            + [f"--setting={key}={json.dumps(value)}" for key, value in args.setting]
            + (["--display-off", args.display_off] if args.display_off else [])
            + (["--settings-roundtrip", ",".join(f"{at:g}" for at in args.settings_roundtrip)]
               if args.settings_roundtrip else [])
            + (["--roundtrip-memory", ",".join(args.roundtrip_memory)]
               if (args.settings_roundtrip or args.mode_switch or args.settings_session) and args.roundtrip_memory else [])
            + ([f"--settings-session={_session_text(args.settings_session)}"] if args.settings_session else [])
            + (["--mode-switch", ",".join(f"{at:g}" for at in args.mode_switch)] if args.mode_switch else [])
            + (["--transition-session", ",".join(args.transition_session)] if args.transition_session else [])
            + (["--orbit-reset", ",".join(f"{at:g}" for at in args.orbit_reset)] if args.orbit_reset else [])
            + (["--stills", ",".join(f"{at:g}" for at in args.stills), f"--still-frames={args.still_frames}",
                f"--still-gap-ms={args.still_gap_ms}"] if args.stills else [])
            + (["--gpu-units", f"{args.gpu_units:g}"] if args.gpu_units is not None else [])
            + [f"--app-arg={token}" for token in args.app_arg])


def default_out(args) -> Path:
    label = args.label or artifact_paths.run_label(f"p{args.preset}" if args.preset else "profile")
    area = "performance" if args.mode == "none" else f"visualizers/{args.mode}"
    return artifact_paths.evidence_dir(area, "live_check", artifact_paths.slug(label))


ES_CONTINUOUS, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000002


def displays_off_reason(*, hold: bool = True) -> str | None:
    """Why a measured run cannot start now, or None; when it can, the displays are kept on until this process ends.

    The saver parks the Visualizer while Windows reports the console displays off or dimmed, so a run started then
    (or that crosses the power plan's display timeout) measures a parked Visualizer: about 3 fps and no native draws.
    One query at start (about 10 ms), then ``SetThreadExecutionState`` holds the displays on for this process's life
    (Windows drops the hold when the process exits). A scheduled ``--display-off`` is injected into the saver and is
    unaffected. The idle pause counts a held display as activity (``core.user_activity``), so a run about it passes
    ``hold=False``."""
    if sys.platform != "win32":
        return None
    sys.path.insert(0, str(ROOT))
    from core.windows.display_power_notifier import CONSOLE_DISPLAY_ON, read_console_display_state

    state = read_console_display_state()
    if state is not None and state != CONSOLE_DISPLAY_ON:
        return (f"Windows reports the displays {'off' if state == 0 else 'dimmed'} (console display state {state}); "
                "the saver would park the Visualizer. Wake the displays and run again.")
    if hold:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_DISPLAY_REQUIRED)
    return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    clip = None if args.clip == "none" else Path(args.clip).resolve()
    if args.gpu_units is not None and "--gpu-pass-timing" not in args.app_arg:
        args.app_arg.append("--gpu-pass-timing")
    # Before any window, QML engine or display manager exists, in the parent AND in the hidden --runner entry (a direct
    # runner call must not bypass the parent's gate): a visible run needs a named, non-primary screen.
    gate = live_check_display_guard.guard_runner_entry if args.runner else live_check_display_guard.guard_visible_run
    refused = gate(args.display, tool="tools/visualizer_live_check.py")
    if refused:
        return refused
    if args.runner:
        _runner(args.out, args.seconds, args.visible, clip, args.clip_start, args.mode,
                parse_display_off(args.display_off) if args.display_off else None, args.settings_roundtrip,
                args.roundtrip_memory if (args.settings_roundtrip or args.mode_switch or args.settings_session) else (),
                tuple(args.app_arg),
                args.mode_switch, args.display, tuple(args.setting), args.no_updates, args.transition_session,
                no_perf_hud_text=args.no_perf_hud_text, orbit_reset=args.orbit_reset, stills=args.stills,
                gpu_units=args.gpu_units, still_frames=args.still_frames, still_gap_ms=args.still_gap_ms,
                settings_session=args.settings_session)
        return 0
    out = artifact_paths.checked_output(args.out) if args.out is not None else default_out(args)
    if clip is not None and not clip.exists():
        raise SystemExit(f"recording not found: {clip}")
    reason = displays_off_reason()
    if reason:
        print(f"REFUSED: {reason}")
        return 5
    out.mkdir(parents=True, exist_ok=True)
    try:
        return _measure(args, out, clip)
    finally:
        kept = retire_profile_copy(out)
        print(f"profile copy deleted; kept {', '.join(path.name for path in kept) or 'no settings'}")


def _measure(args, out: Path, clip: Path | None) -> int:
    sys.path.insert(0, str(ROOT))
    from tools.bench_stability import SystemSampler, summarise_environment

    overrides = {key: json.loads(value) for key, value in (item.split("=", 1) for item in args.set)}
    args.setting, overrides = split_mode_settings(args.mode, args.setting, overrides)
    _prepare_profile(out, None if args.mode == "none" else args.mode, args.preset, overrides,
                     appdata_root=args.profile_source)
    if overrides:
        (out / "applied_overrides.json").write_text(json.dumps(overrides, indent=1), encoding="utf-8")
    load =None if args.load == "none" else _start_load(args.load, args.seconds + 60, out)
    command = runner_command(args, out, clip)
    if args.display_off:
        parse_display_off(args.display_off)
    sampler, conditions = SystemSampler(), []
    sampled = bool(args.display_off or args.process_samples)
    gpu, power_samples, cpu_previous = (_ProcessGpu() if sampled else None), [], None
    runner = subprocess.Popen(command, cwd=ROOT, stdout=(out / "runner.txt").open("w"),
                              stderr=subprocess.STDOUT)
    violation, overdue, tree, started = None, None, None, time.monotonic()
    exit_run = bool(args.settings_session and args.settings_session.get("exit"))
    seen_tree: dict[int, float] = {}                  # an Exit run: every process of the tree, to find what outlives it
    deadline_s = run_deadline_s(args.seconds)
    resources = (live_check_resources.TreeResourceSampler(runner.pid, out, settle_s=args.settle)
                 if args.resource_readings else None)
    try:
        while runner.poll() is None:
            time.sleep(1.0)
            if time.monotonic() - started > deadline_s:
                # A saver that stopped answering (the Vulkan --stills deadlock, 29 Nov) never reaches --exit-after.
                overdue = round(time.monotonic() - started, 1)
                _kill_tree(runner.pid)
                break
            conditions.append(sampler.sample())
            if exit_run:
                seen_tree.update(_tree_create_times(runner.pid))
            if resources is not None:
                resources.poll(live_check_resources.recorded_edges(out))
            if gpu is not None:
                pids = _process_tree(runner.pid)
                now_ns, cpu_now = time.perf_counter_ns(), _tree_cpu_seconds(pids)
                row = {"perf_ns": now_ns, **gpu.split(pids, _dwm_pids()), "cpu_others": conditions[-1]["cpu_others"],
                       "gpu_clock_mhz": conditions[-1].get("gpu_clock_mhz")}
                if args.process_samples:
                    memory = [r for r in (live_check_resources._process_row(p)
                                          for p in live_check_resources._tree(runner.pid)) if r]
                    row["rss_mb"] = round(sum(r["rss_mb"] for r in memory), 1)
                    row["private_mb"] = round(sum(r["private_mb"] for r in memory), 1)
                if cpu_previous is not None:
                    row["cpu_core_pct"] = round(100.0 * (cpu_now - cpu_previous[1])
                                                / max((now_ns - cpu_previous[0]) / 1e9, 1e-9), 1)
                cpu_previous = (now_ns, cpu_now)
                power_samples.append(row)
            if tree is None and time.monotonic() - started > min(30.0, args.seconds / 2):
                tree = _tree_snapshot(runner.pid)
            if not args.visible:
                found = _visible_window_violations(_process_tree(runner.pid))
                if found:
                    violation = found
                    _kill_tree(runner.pid)
                    break
    finally:
        if runner.poll() is None:
            _kill_tree(runner.pid)
        if load is not None:
            _kill_tree(load.pid)
        if resources is not None:
            resources.close()
    if violation:
        print("STOPPED: a saver window was visible:", *violation, sep="\n  ")
        return 2
    if overdue is not None:
        (out / "deadline.json").write_text(json.dumps({"deadline_s": deadline_s, "killed_at_s": overdue,
                                                       "runner_pid": runner.pid}, indent=1), encoding="utf-8")
        print(f"FAILED: the saver did not end within its run deadline ({deadline_s:g} s: --seconds "
              f"{args.seconds:g} + {RUN_STARTUP_GRACE_S:g} s startup + {RUN_TEARDOWN_GRACE_S:g} s teardown); its "
              f"process tree (PID {runner.pid}) was killed at {overdue:g} s. See {out / 'runner.txt'}")
        return EXIT_DEADLINE
    switches = None
    if args.mode_switch:
        from tools.live_check_view_orbit import trace_swaps

        state_path, trace = out / "mode_switch.json", out / "logs" / "screensaver_frame_trace.bin"
        # Step 6 (ABI 53): each switch's native warm-up reading (the runner's) beside its largest swap gap (the
        # trace's), in mode_switch_summary.json and summary.json's mode_switch_native.
        switches = analyse_mode_switches(json.loads(state_path.read_text(encoding="utf-8"))
                                         if state_path.exists() else None,
                                         times=args.mode_switch, returncode=runner.returncode,
                                         swaps_by_screen=trace_swaps(trace) if trace.exists() else None)
        (out / "mode_switch_summary.json").write_text(json.dumps(switches, indent=1), encoding="utf-8")
        print_mode_switches(switches)
    resource_summary = None
    if resources is not None:
        kinds = (("settings_reveal",) if args.settings_roundtrip else ()) + (("mode_switch",) if args.mode_switch
                                                                             else ())
        resource_summary = live_check_resources.analyse_resource_readings(
            out, kinds=kinds or ("settings_reveal", "startup_reveal"))
        (out / "resource_summary.json").write_text(json.dumps(resource_summary, indent=1), encoding="utf-8")
        live_check_resources.print_resource_table(resource_summary)
    if switches is not None and switches["failures"]:
        print(f"FAILED: {len(switches['failures'])} mode switch failure(s); see {out / 'mode_switch_summary.json'}")
        return 3
    if args.orbit_reset:
        from tools.live_check_view_orbit import trace_swaps

        state_path, trace = out / "view_orbit.json", out / "logs" / "screensaver_frame_trace.bin"
        orbit = analyse_view_orbit(json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None,
                                   trace_swaps(trace) if trace.exists() else {}, late_ms=LATE_MS,
                                   returncode=runner.returncode)
        (out / "view_orbit_summary.json").write_text(json.dumps(orbit, indent=1), encoding="utf-8")
        print_view_orbit(orbit)
        if orbit["failures"]:
            print(f"FAILED: {len(orbit['failures'])} view orbit failure(s); see {out / 'view_orbit_summary.json'}")
            return 3
    if args.stills:
        state_path = out / "stills.json"
        still_summary = analyse_stills(json.loads(state_path.read_text(encoding="utf-8"))
                                       if state_path.exists() else None)
        (out / "stills_summary.json").write_text(json.dumps(still_summary, indent=1), encoding="utf-8")
        print_stills(still_summary)
        if still_summary["failures"]:
            print(f"FAILED: {len(still_summary['failures'])} stills failure(s); see {out / 'stills_summary.json'}")
            return 3
    if args.settings_session:
        from tools.live_check_settings_session import exit_evidence, read_trace_events_safe

        state_path, trace = out / "settings_session.json", out / "logs" / "screensaver_frame_trace.bin"
        resume_records, resume_loop_s = None, 0.0
        if args.settings_session.get("resume_s"):
            # The resume gate (tools/live_check_resume.py): the six-field trace records, and the recording's loop length
            # when the engine worker loops it (so the after stretch can cover the same passage as the before stretch).
            from tools.live_check_resume import read_trace_records

            resume_records = read_trace_records(trace)
            resume_loop_s = WORKER_PCM_LOOP_S if clip is not None and engine_worker_path(args.app_arg) else 0.0
        session = analyse_settings_session(
            json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None,
            spec=args.settings_session, returncode=runner.returncode,
            trace_events=read_trace_events_safe(trace), samples=power_samples or None,
            exit_evidence=exit_evidence(out, seen_tree, seconds=args.seconds) if exit_run else None,
            trace_records=resume_records, loop_s=resume_loop_s)
        (out / "settings_session_summary.json").write_text(json.dumps(session, indent=1, default=str), encoding="utf-8")
        # summary.json: the run's one headline record (the gates, the failures, the options), as every other run writes.
        (out / "summary.json").write_text(json.dumps({
            "kind": "settings_session", "mode": args.mode, "seconds": args.seconds, "expect": session.get("expect"),
            "spec": args.settings_session, "runner_returncode": runner.returncode, "passed": not session["failures"],
            "acceptance": session.get("acceptance", {"scope": "implemented_gates"}),
            "failures": session["failures"], "gates": session.get("gates"),
            "process_samples": len(power_samples or ()), "detail": "settings_session_summary.json"},
            indent=1, default=str), encoding="utf-8")
        print_settings_session(session)
        if session["failures"]:
            print(f"FAILED: {len(session['failures'])} Settings session failure(s); see "
                  f"{out / 'settings_session_summary.json'} and {out / 'runner.txt'}")
            return 3
        return 0
    roundtrips = None
    if args.settings_roundtrip:
        state_path = out / "settings_roundtrip.json"
        roundtrips = analyse_settings_roundtrips(
            json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None,
            times=args.settings_roundtrip, returncode=runner.returncode, gc_lines=gc_policy_lines(out / "logs"))
        (out / "settings_roundtrip_summary.json").write_text(json.dumps(roundtrips, indent=1), encoding="utf-8")
        print_settings_roundtrips(roundtrips)
        if roundtrips["failures"]:
            print(f"FAILED: {len(roundtrips['failures'])} Settings round-trip failure(s); "
                  f"see {out / 'settings_roundtrip_summary.json'} and {out / 'runner.txt'}")
            return 3
    if runner.returncode != 0:
        raise RuntimeError(f'Live runner exited {runner.returncode}; see {out / "runner.txt"}')
    result = _report(args, out, clip, overrides, summarise_environment(conditions), power_samples, tree, roundtrips,
                     switches)
    if resource_summary is not None and (resource_summary["growth"] or resource_summary["exact_not_flat"]):
        print(f"FAILED: resource growth {resource_summary['growth']}, exact counts not flat "
              f"{resource_summary['exact_not_flat']}; see {out / 'resource_summary.json'}")
        return 4
    return result


def _report(args, out: Path, clip: Path | None, overrides: dict, conditions: dict, power_samples: list,
            tree, roundtrips, switches=None) -> int:
    trace = out / "logs" / "screensaver_frame_trace.bin"
    if not trace.exists():
        print(f"no frame trace; see {out / 'runner.txt'}")
        return 1
    summary = {"mode": args.mode, "preset": args.preset, "overrides": overrides, "load": args.load,
               "clip": clip.name if clip else None, "clip_start": args.clip_start,
               "visible": args.visible, "perf_hud_text": not args.no_perf_hud_text, "conditions": conditions}
    edges_path = out / "power_edges.jsonl"
    edges = ([json.loads(line) for line in edges_path.read_text(encoding="utf-8").splitlines() if line.strip()]
             if edges_path.exists() else [])
    worker_path = engine_worker_path(args.app_arg)
    summary.update(analyse_trace(trace, steady_stop_ns=edges[0]["perf_ns"] if edges else None,
                                 worker_path=worker_path))
    start_ns, stop_ns = summary["steady_window_ns"]
    measure_visualizer = args.mode != "none" and start_ns < stop_ns
    if measure_visualizer:
        if worker_path and not summary["steady_publish_count"]:
            summary["visualizer_timing_failure"] = (
                "engine-worker run recorded no publish in the steady window (no publish_ns reached the main side)"
            )
        elif not summary["steady_visualizer_swap_count"]:
            summary["visualizer_timing_failure"] = "no correlated Visualizer swaps in the steady window"
    if args.display_off or args.process_samples:
        (out / "power_samples.jsonl").write_text("".join(json.dumps(row) + "\n" for row in power_samples),
                                                 encoding="utf-8")
    if args.display_off:
        summary["display_power"] = analyse_display_power(trace, edges, power_samples)
    if args.process_samples:
        summary["process"] = summarise_process_samples(power_samples, tuple(summary["steady_window_ns"]),
                                                       summary["frames_per_s"])
    if args.transition_session:
        state_path = out / "transition_session.json"
        summary["transition_session"] = live_check_transition_session.analyse_session(
            live_check_transition_session.read_trace_events(trace),
            json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None,
            args.transition_session, samples=power_samples if args.process_samples else None,
            process_summary=summarise_process_samples)
    summary["hud_age_ms"] = hud_ages(out / "logs" / "screensaver_perf.log", args.mode)
    usage = usage_summary(out / "logs" / "screensaver_usage.log")
    summary["usage"] = usage
    summary["usage_collect_ms"] = usage["collect_ms"] if usage else None
    summary["process_tree"] = tree
    if roundtrips is not None:
        summary["settings_roundtrip"] = {k: v for k, v in roundtrips.items() if k != "gc_policy_lines"}
    if switches is not None:
        summary["mode_switch_native"] = [{key: row.get(key) for key in ("index", "from", "to", "total_ms", "expanded",
                                                                       "native_warm", "largest_swap_gap")}
                                         for row in switches["switches"]]
    phases_path = out / "phases.json"
    # Waveform's receipts (the frames main published to the native route, the admitted configuration, the PCM), on
    # either API: the core draws every mode on both.
    waveform_receipts = (measure_visualizer and "visualizer_timing_failure" not in summary
                         and args.mode == 'waveform_ribbon')
    if waveform_receipts and not phases_path.exists():
        raise RuntimeError('Waveform run has no phase/admission receipt')
    if phases_path.exists():
        phases = json.loads(phases_path.read_text(encoding="utf-8"))
        actual=phases.get('waveform_configuration')
        if waveform_receipts:
            if not phases.get('route_take'):raise RuntimeError('Waveform run has no steady route measurements')
            if not actual:raise RuntimeError('Waveform run did not admit a configured logical scene')
            mismatch={key:(value,actual.get(key)) for key,value in overrides.items()
                      if key not in actual or actual[key]!=value}
            if mismatch:raise RuntimeError(f'Runtime overrides did not reach Waveform: {mismatch}')
            summary['actual_waveform_configuration']=actual
            summary.update(waveform_pcm_receipt(phases, recorded=clip is not None, worker_path=worker_path))
        tick = phases.get("logical_publish")
        summary["logical_tick_ms"] = tick
        if tick:
            summary["logical_tick_wall_share"] = round(tick["median"] * summary["revisions_per_s"] / 1000.0, 2)
        summary["frame_take_ms"] = phases.get("frame_take")
        summary["render_stages_ms"] = {k: v for k, v in phases.items()
                                       if isinstance(v, dict) and k not in ("logical_publish", "frame_take")}
    summary.update(tick_shares(summary, worker_path=worker_path))
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    for key, value in summary.items():
        if key not in ("render_stages_ms", "process_tree", "actual_waveform_configuration", "display_power",
                       "settings_roundtrip", "steady_window_ns", "transition_session", "mode_switch_native"):
            print(f"{key:28s} {value}")
    for key, limit, message in _FLAGS:
        if key == "main_wall_share" and summary.get("tick_process") == "main":
            continue                                   # in process it is logical_tick_wall_share, flagged above
        value = summary.get(key)
        value = value["median"] if isinstance(value, dict) else value
        if value is not None and value > limit:
            print(f"FLAG {key} = {value}: {message}")
    for index, pair in enumerate((summary.get("display_power") or {}).get("pairs", ())):
        print(f"display power pair {index}: listener={pair['listener']} delivered={pair['delivered']} "
              f"first_swap_after_on_ms={pair['first_swap_after_on_ms']} resume_2s={pair['resume_2s']}")
        for name in ("on_before", "off", "on_after"):
            print(f"  {name:9s} {pair[name]}")
    for failure in (summary.get("transition_session") or {}).get("failures", ()):
        print(f"FAIL transition session: {failure}")
    timing_failure = summary.get("visualizer_timing_failure")
    if timing_failure:
        print(f"FAIL Visualizer timing: {timing_failure}")
    print(f"written {out / 'summary.json'}")
    return 3 if timing_failure or (summary.get("transition_session") or {}).get("failures") else 0


if __name__ == "__main__":
    raise SystemExit(main())
