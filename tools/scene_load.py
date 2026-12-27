"""How much of this computer a scene takes, in shares a person can weigh: the whole graphics card, the whole processor.

    .venv/Scripts/python tools/run_turn.py --alone --what "scene load" -- .venv/Scripts/python tools/scene_load.py \\
        extruded_bubble:13 concrete_rain:1 [--card] [--set KEY=JSON] [--seconds 40] [--after 0] [--label NAME]

Each ``MODE:PRESET`` plays in the real app, unseen (``tools/visualizer_live_check.py``: Display 1, recorded music, no
sound), over the whole display or, with ``--card``, in the size it has as a card. A share of the card counts its clock:
Task Manager's figure reads several times too high while a lightly loaded card saves power at a low clock. *A fifth as
fast* is that share on such a card, over 100 % when it cannot keep the picture's rate: what the load pill's five steps
are made for (``Docs/Reference/Benchmarks.md``). The processor's part is every thread of the app together. ``--after``
leaves out that many seconds of the steady part: Concrete Rain works on its street for some 100 s after a start."""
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


def table(rows: list[dict]) -> str:
    lines = ["| Scene | Whole card | Its heaviest moments | A card a fifth as fast | Whole processor | Pictures a second |",
             "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {r['scene']} | {r['card_pct']:.0f} % | {r['heavy_pct']:.0f} % | {r['slower_card_pct']} % | {r['processor_pct']:.1f} % | "
              f"{r['pictures_a_second']:.0f} |" for r in sorted(rows, key=lambda r: -r["card_pct"])]
    return "\n".join(lines)


def run(scene: str, args) -> dict:
    from tools.artifact_paths import evidence_dir

    mode, _, preset = scene.partition(":")
    out = evidence_dir("performance", "scene_load", args.label) / f"{mode}_{preset or 1}{'_card' if args.card else ''}"
    command = [sys.executable, str(ROOT / "tools" / "visualizer_live_check.py"), "--mode", mode, "--preset", preset or "1",
               "--display", "1", "--seconds", str(args.seconds), "--process-samples", "--no-updates", "--out", str(out),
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
    parser.add_argument("--card", action="store_true", help="in the size of the card, not over the whole display")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a stored setting of the mode")
    parser.add_argument("--seconds", type=float, default=40.0)
    parser.add_argument("--after", type=float, default=0.0, help="seconds of the steady part to leave out")
    parser.add_argument("--label", default="scenes")
    args = parser.parse_args(argv)
    rows, failed = [], 0
    for scene in args.scenes:
        try:
            rows.append(run(scene, args))
            print(json.dumps(rows[-1]), flush=True)
        except ValueError as exc:
            failed += 1
            print(exc, flush=True)
    print(table(rows))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
