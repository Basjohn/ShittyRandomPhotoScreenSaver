"""Quick overhead baseline: every showcase transition, offscreen, before/after.

Record one before and one after any major architecture addition (a shared primitive, a new
pass, a host change) and compare: an addition should leave everything that does not use it
unchanged. Transitions are drawn by the native core as the product draws them (``tools/native_transition_capture.py``, no
window): their release-showcase cases (canonical settings at High detail, fixture photographs), one wall-time figure
per frame relative to the native Crossfade control. How to run it, read it and what to expect:
``Docs/Reference/Benchmarks.md``. Baselines from before 28 Nov 2026 measured the Python renderers, which are gone; a
comparison names their cases and judges none of them. A Visualizer mode's cost:
``tools/visualizer_replay/native_stream_cost.py``.

Each pass measures a native Crossfade control and rotates the order of the transition cases.

    python tools/overhead_baseline.py                       # writes tools/baselines/overhead/<date>_<sha>.json
    python tools/overhead_baseline.py --compare OLD.json    # also compares against an older baseline
    python tools/overhead_baseline.py --compare-only OLD.json NEW.json
    python tools/overhead_baseline.py --match liquid_lens --compare OLD.json   # one effect, quickly
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.native_transition_capture import NativeTransitionCapture  # noqa: E402

OUT = ROOT / "tools" / "baselines" / "overhead"
NOT_COMPARABLE = -1

NATIVE_NOISE_FLAG = (0.20, 2.0)     # a transition is flagged above 20% of its control-relative cost and 2x its noise
NATIVE_CONTROL_FRAMES = 6


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def measure_transitions(capture: NativeTransitionCapture, frames: int, passes: int, match: str | None) -> dict[str, dict[str, float]]:
    """Every showcase transition case (release-showcase settings, fixture photographs), drawn by the native core as
    the product draws it (``NativeTransitionCapture``: the native background layer in the process's hidden host).

    The figure is the frame's wall milliseconds (draw, submit and readback, ``NativeTransitionCapture.render``), not a
    GPU query: the core draws in its own context and thread. Each pass measures the native Crossfade control first and
    every case after it (round-robin, the order rotating each pass); a case's ``native_rel`` is its median over that
    pass's control median, so a busy machine moves case and control alike. The best (lowest) pass is kept and
    ``native_noise`` is the spread of the passes' relative figures. The core's own GPU cost is the reference checks'
    ``--cost`` rounds (``native/core/python/transition_route_check.py``)."""
    from tools.release_media import catalogue

    keys = [c for c in catalogue() if c.kind == "transition" and (not match or match in f"{c.identity}/{c.variant}")]
    if not keys:
        raise SystemExit(f"no transition's name contains {match!r} (a Visualizer mode: "
                         f"tools/visualizer_replay/native_stream_cost.py)")
    samples: dict[str, list[tuple[float, float, float, float]]] = {}
    control = capture.production_run("crossfade", 1000, {}, run_id=1)
    runs = {f"{c.identity}/{c.variant}": capture.production_run(c.identity, c.duration_ms, c.settings,
                                                                run_id=index) for index, c in
            enumerate(keys, start=2)}
    progresses = [0.05 + 0.9 * index / max(1, frames - 1) for index in range(frames)]
    for pass_index in range(passes):
        capture.render(control, 0.5)                                     # the control's run started, untimed
        control_ms = _median([capture.render(control, 0.5)[1] for _ in range(NATIVE_CONTROL_FRAMES)])
        order = list(runs)
        offset = pass_index % max(1, len(order))
        for key in order[offset:] + order[:offset]:
            run = runs[key]
            for progress in (0.2, 0.5, 0.8):                             # the run started and its state built, untimed
                capture.render(run, progress)
            times = [capture.render(run, progress)[1] for progress in progresses]
            ordered = sorted(times)
            median, p90 = _median(times), ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))]
            samples.setdefault(key, []).append((median / control_ms if control_ms > 0 else 0.0, median, p90, control_ms))
            print(f"  transition {key:34s} pass {pass_index + 1}: {median:7.2f} ms ({median / control_ms:5.2f}x control)",
                  flush=True)
    results: dict[str, dict[str, float]] = {}
    for key, rows in samples.items():
        best = min(rows)
        rels = [row[0] for row in rows]
        results[key] = {"native_rel": best[0], "native_ms": best[1], "native_p90_ms": best[2], "control_ms": best[3],
                        "native_noise": (max(rels) - min(rels)) / best[0] if best[0] > 0 else 0.0, "passes": len(rows)}
    return results


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def compare(old: dict, new: dict) -> int:
    """Print per-case deltas; return how many rows are flagged, or ``NOT_COMPARABLE`` when no case can be judged.

    Only the native core's figures are compared: a baseline of the Python renderers (before 28 Nov 2026) timed other code
    with another clock, so its cases are named and left out, never judged."""
    print(f"\nCompare {old.get('commit')} ({old.get('date')}) -> {new.get('commit')} ({new.get('date')}), "
          f"{new.get('size')}, {new.get('renderer')}")
    if old.get("size") != new.get("size") or old.get("renderer") != new.get("renderer"):
        print("  WARNING: different size or GPU; deltas are not comparable")
    rows_old, rows_new = old.get("transitions", {}), new.get("transitions", {})
    if new.get("match"):            # a partial run: only the cases it measured
        rows_old = {key: row for key, row in rows_old.items() if key in rows_new}
    ratio, noise_factor = NATIVE_NOISE_FLAG
    flagged = judged = 0
    for key in sorted(set(rows_old) | set(rows_new)):
        if key not in rows_old or key not in rows_new:
            print(f"  {key:34s} {'added' if key in rows_new else 'removed'}")
            continue
        before, after = rows_old[key], rows_new[key]
        if "native_rel" not in before or "native_rel" not in after:
            print(f"  {key:34s} not comparable: only native figures are, and one side has none")
            continue
        judged += 1
        a, b = before["native_rel"], after["native_rel"]
        noisy = noise_factor * max(before.get("native_noise", 0.0), after.get("native_noise", 0.0)) * a
        if b - a > max(ratio * a, noisy):
            flagged += 1
            print(f"  {key:34s} SLOWER: native frame {a:.2f}x->{b:.2f}x of the control "
                  f"({before['native_ms']:.2f}->{after['native_ms']:.2f} ms)")
    if not judged:
        print("  NOTHING COMPARED: record the older commit again with this tool")
        return NOT_COMPARABLE
    print(f"  {flagged} of {judged} flagged" if flagged else f"  no regressions in {judged} case(s)")
    return flagged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--passes", type=int, default=3, help="admitted passes each transition needs")
    parser.add_argument("--max-rounds", type=int, default=12,
                        help="round-robin rounds before giving up on a quiet pass (busy machine)")
    parser.add_argument("--only", choices=("transitions",), help="the one section (kept for callers)")
    parser.add_argument("--match", help="measure only cases whose key contains this text (e.g. liquid_lens); "
                                        "the file is named after it and comparisons cover only those cases")
    parser.add_argument("--compare", type=Path, help="older baseline to compare the new one against")
    parser.add_argument("--compare-only", nargs=2, type=Path, metavar=("OLD", "NEW"))
    parser.add_argument("--out", type=Path, help="write the baseline here instead of tools/baselines/overhead/ "
                                                 "(tools/preflip_pack.py reads its session control from a run of this)")
    args = parser.parse_args()
    if args.compare_only:
        old, new = (json.loads(p.read_text(encoding="utf-8")) for p in args.compare_only)
        return 1 if compare(old, new) else 0

    width, height = (int(v) for v in args.size.lower().split("x"))
    size = (width, height)
    data = {"commit": _commit(), "date": _dt.datetime.now().isoformat(timespec="seconds"), "size": args.size,
            "frames": args.frames, "passes": args.passes, "match": args.match}
    capture = NativeTransitionCapture(*size)
    try:
        print("Transitions")
        data["transitions"] = measure_transitions(capture, args.frames, args.passes, args.match)
        data["load"] = {}  # Native passes have no paired GL query samples.
        state = capture.host.state()
        data["renderer"] = f"{state['backend']} {state['device_name']}"
    finally:
        capture.close()
    print(f"  {data['renderer']}: native wall time only. GL load and query timings unavailable.")
    suffix = f"_{''.join(c if c.isalnum() else '-' for c in args.match)}" if args.match else ""
    from tools import artifact_paths

    path = (artifact_paths.checked_output(args.out) if args.out is not None
            else OUT / f"{_dt.date.today().isoformat()}_{data['commit']}{suffix}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(f"\nwrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    if args.compare:
        return 1 if compare(json.loads(args.compare.read_text(encoding="utf-8")), data) else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
