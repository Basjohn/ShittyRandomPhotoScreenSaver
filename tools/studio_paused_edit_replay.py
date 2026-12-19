"""Measure the GUI-thread cost of a Studio edit made while paused, Bubble / Sphere / Extruded Bubble, headless.

The longest shipped clip ("Human") is replayed to 6 s under frozen canonical settings (never a preset, never the
operator's profile), then one logical control is edited and the evaluator is driven as the Studio drives it (one
``evaluate`` per frame until ``converging`` clears; DeferredDelete delivered each frame, R-175's lesson). Reports the
longest single evaluation (the GUI-thread block) and the total replay time, and checks the landed frame against a
fresh unbudgeted replay of the edited values. ``--budget 0`` measures the former route (one evaluation replays it all).
Never shows a window.

    .venv\\Scripts\\python.exe tools/studio_paused_edit_replay.py --mode bubble --budget 0.008 --out <json>
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402

AT = 6.0


def _admitted(mode: str):
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_mode_settings import require_mode_settings
    values = dict(require_canonical_default("widgets.spotify_visualizer"))
    for control in require_mode_settings(mode).body_controls:
        values[control.key] = control.admit(values[control.key], values[control.key])
    return values


def _edit(mode: str, values: dict) -> dict:
    from core.settings.visualizer_mode_settings import require_mode_settings
    if mode == "extruded_bubble":
        low, high = values["extruded_bubble_large_bubbles"]
        return {**values, "extruded_bubble_large_bubbles": [max(0, low - 2), max(0, high - 4)]}
    key = {"bubble": "bubble_big_bass_pulse", "sphere": "sphere_fragment_strength"}[mode]
    control = require_mode_settings(mode).control(key)
    return {**values, key: control.high if values[key] != control.high else control.low}


def _modules(mode: str):
    if mode == "bubble":
        from ui.studio import bubble_adapter as adapter, bubble_recorded_inputs as recorded
        return adapter.BubbleStudioEvaluator, recorded
    if mode == "sphere":
        from ui.studio import sphere_adapter as adapter, sphere_recorded_inputs as recorded
        return adapter.SphereStudioEvaluator, recorded
    from ui.studio import extruded_bubble_adapter as adapter, extruded_bubble_recorded_inputs as recorded
    return adapter.ExtrudedBubbleStudioEvaluator, recorded


def _digest(recorded, frame) -> str:
    return recorded.frame_digest(frame.mode_state if hasattr(frame, "mode_state") else frame)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=("bubble", "sphere", "extruded_bubble"), required=True)
    parser.add_argument("--budget", type=float, default=0.008, help="seconds per evaluation; 0 = unbounded (old route)")
    parser.add_argument("--clip", default="Human")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, default=None)
    args = parser.parse_args(argv)
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from ui.studio.waveform_recorded_inputs import shipped_clips
    clip = next(c for c in shipped_clips() if c.label.lower() == args.clip.lower())
    evaluator_type, recorded = _modules(args.mode)
    values = _admitted(args.mode)
    edited = _edit(args.mode, values)
    data = recorded.extract(clip.description, values, seconds=None)
    inputs = recorded.to_inputs(data, replace(clip, duration=float(data["duration"])))

    def make():
        evaluator = evaluator_type()
        evaluator.add_recorded(inputs)
        evaluator.select(clip.id)
        return evaluator

    def pump():
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()

    fresh = make()
    expected = _digest(recorded, fresh.evaluate(AT, edited))
    fresh.release()
    pump()

    evaluator = make()
    evaluator.evaluate(AT, values)                                   # the shown 6 s frame (unbudgeted)
    pump()
    evaluator.set_frame_budget(args.budget or None)
    times, started = [], time.perf_counter()
    frame = None
    while True:
        begin = time.perf_counter()
        frame = evaluator.evaluate(AT, edited, revision="edit")
        times.append((time.perf_counter() - begin) * 1000.0)
        pump()
        if not evaluator.converging or len(times) > 100000:
            break
    total = (time.perf_counter() - started) * 1000.0
    exact = _digest(recorded, frame) == expected
    report = {"mode": args.mode, "clip": clip.label, "at_s": AT, "budget_s": args.budget, "evaluations": len(times),
              "longest_block_ms": round(max(times), 2), "total_ms": round(total, 1), "exact": bool(exact)}
    print(json.dumps(report))
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    evaluator.release()
    pump()
    return 0 if exact else 1


if __name__ == "__main__":
    raise SystemExit(main())
