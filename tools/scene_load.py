"""How much of this computer a scene takes, in shares a person can weigh: the whole graphics card, the whole processor.

    .venv/Scripts/python tools/run_turn.py --alone --what "scene load" -- .venv/Scripts/python tools/scene_load.py \\
        extruded_bubble:13 concrete_rain:1 [--app] [--size 3840x2160] [--set KEY=JSON] [--seconds N] [--label NAME]

Each ``MODE:PRESET`` is drawn from the middle of a recorded song (``visualizer_replay/mode_load.py``: the song's first
eight seconds run through the mode undrawn, then two are drawn on a hidden host at 4K), so its bubbles, trails and light
are there from the first picture and every run sees the same moment. The card is held at its working clocks meanwhile, by a
known load of our own between the pictures, so the same scene reads the same within a point; the clocks it was read at stand
beside the figure. A game may run beside it: what it held up is taken out. *Its heaviest moment* is the ninth of a second
that costs most: a scene that swells with the music is weighed by that too.

``--app`` plays it in the real app instead, unseen (``tools/visualizer_live_check.py``: Display 1, no sound), for what a
clip cannot tell: the processor's whole part, and whether the app keeps its rate. That can be missed with a small load:
Rain Slick drew 49 pictures a second because the interface's thread worked most of a picture's time for each (mended 27
Dec). Of its 16 seconds some ten are read; their mean lies within two points of a longer run's. ``--card`` leaves the scene
in its card, ``--after`` leaves out the first seconds (Concrete Rain works on its street for some 100 s after a start; a
clip has it finished).

A clip's share is of the card at its full clocks, core and memory: what weighs one scene against another. The app's is of
the card as it is then: it counts the core's clock and not the memory's, which sleeps under a light scene and makes it
look several times heavier. *A fifth as fast* is that share on such a card, over 100 % when it cannot keep the picture's rate: what the
load pill's five steps are made for (``Docs/Reference/Benchmarks.md``)."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SLOWER = 5.0
RATE = 90.0
DISPLAY_WIDE = "widgets.spotify_visualizer.expanded_display_requested=true"


def row_of(scene: str, summary: dict) -> dict:
    """What a run's summary says of the load. The card's share is brought to the full rate: a run that drew fewer pictures
    than 90 a second did not ask for less."""
    process, rate = summary.get("process") or {}, summary.get("frames_per_s") or 0.0
    card, processor, heavy = (process.get(k) for k in ("card_share_pct", "processor_share_pct", "card_share_heavy_pct"))
    if card is None or processor is None or rate <= 0.0:
        raise ValueError(f"{scene}: the run has no reading of card or processor")
    missed = max(1.0, RATE / rate)
    card, heavy = card * missed, (heavy or card) * missed
    return {"scene": scene, "card_pct": round(card, 1), "heavy_pct": round(heavy, 1), "slower_card_pct": round(card * SLOWER),
            "processor_pct": processor, "of_one_thread_pct": process["cpu_core_pct"], "pictures_a_second": rate,
            "shown_by_task_manager_pct": process.get("tree_3d_pct"), "clock_mhz": process.get("gpu_clock_mhz")}


def clip_row_of(scene: str, result: dict) -> dict:
    """What a clip run's result says: the card's work for one picture against all it can do in the time of one."""
    from tools.visualizer_live_check import FULL_CLOCK_MHZ

    if not result.get("gpu_megacycles"):
        raise ValueError(f"{scene}: the run has no reading of the card")
    whole = FULL_CLOCK_MHZ / RATE
    card, heavy = (100.0 * result.get(k, result["gpu_megacycles"]) / whole for k in ("gpu_megacycles", "heaviest_megacycles"))
    return {"scene": scene, "card_pct": round(card, 1), "heavy_pct": round(heavy, 1), "slower_card_pct": round(card * SLOWER),
            "of_one_thread_pct": round(result["step_ms"] * RATE / 10.0, 1), "pictures": result["frames"],
            "clock_mhz": result["clock_mhz"], "memory_mhz": result.get("memory_lowest_mhz"), "held_up": result.get("held_up")}


def clip_table(rows: list[dict]) -> str:
    lines = ["| Scene | Whole card | Its heaviest moment | A card a fifth as fast | Its music work, of one processor thread | Read at, core and memory |",
             "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {r['scene']} | {r['card_pct']:.0f} % | {r['heavy_pct']:.0f} % | {r['slower_card_pct']} % | {r['of_one_thread_pct']:.0f} % | "
              f"{r['clock_mhz']:.0f}, {r['memory_mhz'] or 0:.0f} MHz |"
              for r in sorted(rows, key=lambda r: -r["card_pct"])]
    return "\n".join(lines)


def table(rows: list[dict]) -> str:
    lines = ["| Scene | Whole card | Its heaviest moments | A card a fifth as fast | Whole processor | Pictures a second |",
             "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {r['scene']} | {r['card_pct']:.0f} % | {r['heavy_pct']:.0f} % | {r['slower_card_pct']} % | {r['processor_pct']:.1f} % | "
              f"{r['pictures_a_second']:.0f} |" for r in sorted(rows, key=lambda r: -r["card_pct"])]
    return "\n".join(lines)


def run_clip(scene: str, args) -> dict:
    mode, _, preset = scene.partition(":")
    command = [sys.executable, "-m", "tools.visualizer_replay.mode_load", "--child", "--modes", mode, "--preset", preset or "1",
               "--size", args.size, "--seconds", str(args.seconds or 2.0), *(part for item in args.set for part in ("--set", item))]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    line = next((x[7:] for x in done.stdout.splitlines() if x.startswith("RESULT ")), None)
    if line is None:
        raise ValueError(f"{scene}: no result (exit {done.returncode}) {(done.stdout + done.stderr)[-400:]}")
    return clip_row_of(scene, json.loads(line))


def run(scene: str, args) -> dict:
    from tools.artifact_paths import evidence_dir

    mode, _, preset = scene.partition(":")
    out = evidence_dir("performance", "scene_load", args.label) / f"{mode}_{preset or 1}{'_card' if args.card else ''}"
    command = [sys.executable, str(ROOT / "tools" / "visualizer_live_check.py"), "--mode", mode, "--preset", preset or "1",
               "--display", "1", "--seconds", str(args.seconds or 16.0), "--process-samples", "--no-updates", "--out", str(out),
               *([] if args.card else ["--setting", DISPLAY_WIDE]), *(part for item in args.set for part in ("--set", item))]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    summary = out / "summary.json"
    if not summary.is_file():
        raise ValueError(f"{scene}: no result (exit {done.returncode}) {(done.stdout + done.stderr)[-400:]}")
    result = json.loads(summary.read_text(encoding="utf-8"))
    if args.after:
        from tools.visualizer_live_check import summarise_process_samples

        start, stop = result["steady_window_ns"]
        samples = [json.loads(line) for line in (out / "power_samples.jsonl").read_text(encoding="utf-8").splitlines()]
        result["process"] = summarise_process_samples(samples, (start + int(args.after * 1e9), stop), result.get("frames_per_s"))
    return row_of(scene, result)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("scenes", nargs="+", metavar="MODE:PRESET")
    parser.add_argument("--app", action="store_true", help="in the real app, not from a clip")
    parser.add_argument("--size", default="3840x2160", help="of a clip's picture")
    parser.add_argument("--card", action="store_true", help="--app: in the size of the card, not over the whole display")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a stored setting of the mode")
    parser.add_argument("--seconds", type=float, help="2 for a clip, 16 for the app")
    parser.add_argument("--after", type=float, default=0.0, help="--app: seconds of the steady part to leave out")
    parser.add_argument("--label", default="scenes")
    args = parser.parse_args(argv)
    rows, failed = [], 0
    for scene in args.scenes:
        try:
            rows.append((run if args.app else run_clip)(scene, args))
            print(json.dumps(rows[-1]), flush=True)
        except ValueError as exc:
            failed += 1
            print(exc, flush=True)
    print((table if args.app else clip_table)(rows))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
