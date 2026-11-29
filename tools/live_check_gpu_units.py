"""The live check's per-pass GPU figures (``visualizer_live_check.py --gpu-units AT``; Current_Plan.md section 1 step 8,
GPU use per mode at 4K): the native core's GPU timer in the real saver, every drained sample kept with its pass.

The product's own admission (``--gpu-pass-timing`` with the frame trace, ``rendering.quick.bootstrap``) switches each
window host's timer on and drains it into the frame trace at the window's presented frames; the trace keeps a sample's
kind and time but not its pass. Runner side only (no product code changes), this:

- keeps every drained sample (``rendering.native.gpu_timing.write_to_frame_trace`` wrapped: the trace still gets
  them) with its kind, frame, pass index and part, stamped on ``perf_counter_ns`` (the frame trace's clock);
- AT seconds after the runner starts, switches the core's per-unit form on (``stage_control("time_scene_passes")``,
  as ``tools/visualizer_replay/native_stream_cost.py`` does): from then on a generic mode's surface figure (kind 2) is
  replaced by one figure per unit (kind 5: each pass, its resolves, mips, computes and chains). Before AT the run has
  the whole-surface figure, after it the units, so one run gives both;
  On Vulkan a scene run (consecutive passes into one target, one render pass) is one unit named by its first pass;
  on OpenGL ``time_scene_run_parts`` is switched on with it, so a run is its opening, each pass and its resolves;
- keeps each program a native mode item is given (its pass names, in the order the samples index them);
- creates each hosted window's QRhi with EnableTimestamps, so the timer also reports the whole window frame's GPU time
  (kind 0, ``frame``: Qt Quick's scene graph and every native pass in that frame's command buffer); the frame minus
  the surfaces, backdrops and probe is what Qt Quick itself drew.

At the runner's exit everything goes to ``gpu_samples.jsonl`` in the run's folder. ``summarise(out)`` (also
``python tools/live_check_gpu_units.py <run folder>``) reads it with the run's ``summary.json`` steady window and
writes ``gpu_units_summary.json``: per screen and kind, the median and p90 ms per presented frame before and after AT,
and per unit (``<pass index>:<pass name>:<part>``) its median, p90 and share of the units' per-frame sum.
"""
from __future__ import annotations

import atexit
import json
import statistics
import sys
import time
from pathlib import Path

ROWS_NAME = "gpu_samples.jsonl"
SUMMARY_NAME = "gpu_units_summary.json"
KINDS = {0: "frame", 1: "probe", 2: "surface", 3: "load", 4: "backdrop", 5: "scenepass"}
PARTS = {0: "unit", 1: "nearest", 2: "self_mips", 3: "chains", 4: "last_clear", 5: "run_open", 6: "run_draw",
         7: "run_resolve"}


def install(out: Path, units_at: float) -> None:
    """Runner side, before the application starts (``visualizer_live_check._runner``)."""
    from rendering.native import gpu_timing, mode
    from rendering.quick import bootstrap

    rows: list[dict] = []
    began = time.perf_counter()
    state = {"scheduled": False}
    write = gpu_timing.write_to_frame_trace

    def keeping(sink, samples, *, screen_index: int = -1) -> int:
        samples = tuple(samples)
        now = time.perf_counter_ns()
        for s in samples:
            rows.append({"ns": now, "screen": int(screen_index), "kind": int(s.kind), "frame": int(s.frame),
                         "read_at": int(s.read_at), "gpu_ns": int(s.nanoseconds), "pass": int(s.pass_index),
                         "part": int(s.part)})
        return write(sink, samples, screen_index=screen_index)

    gpu_timing.write_to_frame_trace = keeping

    def units_on() -> None:
        core = bootstrap._owner.core
        ok = bool(core is not None and core.module.stage_control("time_scene_passes", True))
        # OpenGL only: a scene run's opening, each of its passes and its resolves apart (gpu_timer.h GpuUnitPart);
        # on Vulkan a run stays one unit named by its first pass.
        parts = bool(ok and core.module.stage_control("time_scene_run_parts", True))
        rows.append({"ns": time.perf_counter_ns(), "event": "units_on", "ok": ok, "run_parts": parts})

    admit = bootstrap._admit_gpu_pass_timing

    def admitting(window, host) -> None:
        # The whole window frame's GPU time (kind 0, QRhi's lastCompletedGpuTime): the window's QRhi created with
        # EnableTimestamps. Admission runs as the window is hosted, before its scene graph creates the QRhi, so the
        # configuration still applies; everything else in it (the core's device extensions) is kept.
        config = window.graphicsConfiguration()
        if not config.timestampsEnabled():
            config.setTimestamps(True)
            window.setGraphicsConfiguration(config)
        rows.append({"ns": time.perf_counter_ns(), "event": "timestamps",
                     "enabled": bool(window.graphicsConfiguration().timestampsEnabled()),
                     "screen": int(getattr(window, "screen_index", -1))})
        admit(window, host)
        windows.append(window)
        if not state["scheduled"]:
            state["scheduled"] = True
            from PySide6.QtCore import QTimer

            QTimer.singleShot(max(0, int((units_at - (time.perf_counter() - began)) * 1000)), units_on)
            QTimer.singleShot(max(0, int((units_at - 2.0 - (time.perf_counter() - began)) * 1000)), scene_dump)

    windows: list = []

    def scene_dump() -> None:
        # What Qt Quick draws each frame: every visible item with contents (a node of its own) and its scene rect,
        # effective opacity and type, largest first, so a full-window layer redrawn each Visualizer frame shows.
        from PySide6.QtQuick import QQuickItem

        for window in windows:
            root = window.contentItem()
            area = max(1.0, float(window.width() * window.height()))
            items: list[dict] = []

            def walk(item, opacity: float, depth: int) -> None:
                if not item.isVisible():
                    return
                opacity *= float(item.opacity())
                if opacity <= 0.0:
                    return
                if item.flags() & QQuickItem.Flag.ItemHasContents:
                    rect = item.mapRectToScene(item.boundingRect())
                    items.append({"type": type(item).__name__, "meta": item.metaObject().className(),
                                  "name": item.objectName(), "x": round(rect.x(), 1), "y": round(rect.y(), 1),
                                  "w": round(rect.width(), 1), "h": round(rect.height(), 1),
                                  "share": round(rect.width() * rect.height() / area, 3), "opacity": round(opacity, 3),
                                  "z": float(item.z()), "depth": depth, "clip": bool(item.clip())})
                for child in sorted(item.childItems(), key=lambda c: c.z()):
                    walk(child, opacity, depth + 1)

            walk(root, 1.0, 0)
            rows.append({"ns": time.perf_counter_ns(), "event": "scene_items",
                         "screen": int(getattr(window, "screen_index", -1)),
                         "window": [int(window.width()), int(window.height())], "items": items})

    bootstrap._admit_gpu_pass_timing = admitting
    program = mode.NativeMode.program

    def programming(self, passes, *args, **kwargs):
        rows.append({"ns": time.perf_counter_ns(), "event": "program",
                     "passes": [str(getattr(p, "name", type(p).__name__)) for p in passes]})
        return program(self, passes, *args, **kwargs)

    mode.NativeMode.program = programming

    def dump() -> None:
        (Path(out) / ROWS_NAME).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    atexit.register(dump)


def _stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "median_ms": None, "p90_ms": None}
    ordered = sorted(values)
    return {"n": len(ordered), "median_ms": round(statistics.median(ordered), 4),
            "p90_ms": round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))], 4)}


def summarise(out: Path) -> dict:
    out = Path(out)
    rows = [json.loads(line) for line in (out / ROWS_NAME).read_text(encoding="utf-8").splitlines() if line.strip()]
    summary_path = out / "summary.json"
    window = json.loads(summary_path.read_text(encoding="utf-8")).get("steady_window_ns") if summary_path.exists() \
        else None
    start, stop = (window or [0, 1 << 62])
    switched = next((r["ns"] for r in rows if r.get("event") == "units_on" and r.get("ok")), None)
    programs = [r for r in rows if r.get("event") == "program"]
    names = programs[-1]["passes"] if programs else []
    samples = [r for r in rows if "kind" in r and start <= r["ns"] <= stop]
    result: dict = {"steady_window_ns": [start, stop], "units_on_ns": switched, "programs": len(programs),
                    "pass_names": names, "phases": {}}
    for phase, chosen in (("whole", [r for r in samples if switched is None or r["ns"] < switched]),
                          ("units", [r for r in samples if switched is not None and r["ns"] >= switched])):
        per_kind: dict = {}
        by_frame: dict = {}
        units: dict = {}
        for r in chosen:
            key = (r["screen"], r["kind"])
            by_frame.setdefault(key, {}).setdefault(r["frame"] if r["kind"] else r["read_at"], 0.0)
            by_frame[key][r["frame"] if r["kind"] else r["read_at"]] += r["gpu_ns"] / 1e6
            if r["kind"] == 5:
                name = names[r["pass"]] if 0 <= r["pass"] < len(names) else "-"
                units.setdefault(f"{r['pass']}:{name}:{PARTS.get(r['part'], r['part'])}", {}).setdefault(
                    r["frame"], 0.0)
                units[f"{r['pass']}:{name}:{PARTS.get(r['part'], r['part'])}"][r["frame"]] += r["gpu_ns"] / 1e6
        for (screen, kind), frames in sorted(by_frame.items()):
            per_kind[f"screen{screen}:{KINDS.get(kind, kind)}"] = _stats(list(frames.values()))
        phase_result: dict = {"per_frame_by_kind": per_kind}
        if units:
            totals = {key: sum(values.values()) for key, values in units.items()}
            whole = sum(totals.values()) or 1.0
            phase_result["units"] = {key: dict(_stats(list(values.values())),
                                               share=round(totals[key] / whole, 4))
                                     for key, values in sorted(units.items(), key=lambda kv: -totals[kv[0]])}
        result["phases"][phase] = phase_result
    (out / SUMMARY_NAME).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(summarise(Path(sys.argv[1])), indent=1))
