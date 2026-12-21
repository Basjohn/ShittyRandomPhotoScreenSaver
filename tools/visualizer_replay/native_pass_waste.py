"""What each pass of a delivered take works on, against what of it reaches the picture (the waste audit of 21 Dec 2026).

    python tools/visualizer_replay/native_pass_waste.py --deliveries <folder> --at 500 [900 ...] --out <evidence dir>

The take (``native_record_identity.py --delivery-only``) is played on the module's hidden Vulkan host as
``native_stream_cost.py`` plays it. At each ``--at`` input that one frame is drawn again and again, and per pass of the
program the report says:

- ``ms``: the GPU time of the render run the pass opens, as the product merges its passes (``time_scene_passes``);
- ``fragments``, ``samples_passed``, ``primitives``: what the pass shades and leaves standing, each pass a run of its own
  (``count_scene_passes`` with ``split_scene_runs``: the same picture; the split run's own times are not reported);
- ``pixels_changed``: how many pixels of the finished frame change when that pass alone draws nothing
  (``skip_scene_passes``), and ``changed_over_1``: by more than one level of 255;
- ``ms_saved``: how much shorter the frame is without it (medians, drawn in turn with the whole frame).

A pass with many fragments and few changed pixels is a suspect, never a verdict: a pass may be read by later ones, and
what another frame needs may be invisible in this one. The frame is checked to draw the same twice before anything is
skipped. Hidden only, one process, nothing kept but the report. Never with an upscale step (its commands are the SDK's).

``--scale tiny`` draws the same frames at 320 x 180: what a pass still costs there is its geometry's own work, not its
pixels'. Read the time, not the picture: a mode whose record places its ground for the delivered card (Neon Lake) draws it
off screen there, its vertices worked on all the same. ``--cpu N`` instead plays N inputs from each ``--at`` one by one and reports the render thread's own time a frame
from the core's counters (``mesh_buffers_*_ns``): the values packed into the passes' blocks, then the record. Its scale
does not matter to the processor, so tiny spares the card.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT, ROOT / "native" / "core" / "python"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
from tools import artifact_paths  # noqa: E402

TINY = (320, 180)
CPU_COUNTERS = {"pack": "mesh_buffers_pack_ns", "pack_values": "mesh_buffers_pack_values_ns",
                "record": "mesh_buffers_record_ns", "stream_writes": "mesh_buffers_stream_write_ns"}
NOT_SKIPPED = ("bloom", "environment")      # steps that are chains of passes of their own
CONTROLS = ("time_scene_passes", "count_scene_passes", "split_scene_runs")


class Take:
    """The delivery stream on the hidden host, one input at a time, the held frame drawn as often as asked."""

    def __init__(self, folder: Path, cleanup, scale: str = "card") -> None:
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        from rendering.native import load
        from rendering.quick import bootstrap
        from tools.visualizer_replay import native_stream_player as nsp
        from tools.visualizer_replay.native_stream_resources import ResourceReplay

        self.header, self.inputs, records_path = nsp.read_deliveries(folder)
        nsp.delivery_presentation(self.header, "card")
        if scale == "tiny":
            shrink(self.inputs)
        self.mode = self.header["mode"]
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        self.app = QGuiApplication([sys.argv[0]])
        self.core = load(ROOT / "release" / "native_module")
        from tools.tool_backend import start_tool_backend

        if start_tool_backend(load_core=lambda: self.core).api != "vulkan":
            raise RuntimeError("the Vulkan instance failed")
        cleanup.callback(self.core.destroy_vulkan_instance)
        self.module, self.base = nsp._harness(self.mode)
        nsp._configure(self.module, self.inputs)
        self.base.SCENE_QML = nsp.SCENE_QML % {b"margin": self.base.MARGIN}
        first = next(line["card"] for line in self.inputs if "card" in line)
        dpr = float(first["dpr"])
        pixels = [max(self.base.HOST_PIXELS[i], int(math.ceil(first["item_size"][i] * dpr + 2 * self.base.MARGIN * dpr)))
                  for i in (0, 1)]
        self.engine = QQmlEngine()
        self.host = bootstrap.native_hidden_host(*pixels)
        cleanup.callback(lambda _keep=(self.app, self.engine): bootstrap.close_native_hidden_host())
        self.resources = ResourceReplay(folder, self.header, self.inputs)
        self.arena = (self.module.Arena(self.header["arena"], folder / "geometry.bin")
                      if self.header.get("arena") else None)
        if self.arena is not None:
            cleanup.callback(self.arena.close)
        self.records = records_path.open("rb")
        cleanup.callback(self.records.close)
        self.scene = self.stream = self.key = self.placed = None
        self.held: dict = {}
        self.next = 0
        self.at = 0.0
        cleanup.callback(self._close_scene)
        cleanup.callback(self.controls_off)

    def _close_scene(self) -> None:
        if self.scene is not None:
            self.resources.detach()
            self.scene.close(self.app)
            self.stream.close()
            self.scene = self.stream = None

    def control(self, name: str, value) -> None:
        if not self.core.module.stage_control(name, value):
            raise RuntimeError(f"this module has no stage control {name!r}: rebuild the native module")

    def controls_off(self) -> None:
        for name in CONTROLS:
            self.core.module.stage_control(name, False)
        self.core.module.stage_control("skip_scene_passes", [])

    @property
    def item(self):
        from tools.visualizer_replay.native_stream_adapters import native_item

        return native_item(self.scene)

    def play_to(self, target: int, warm: int) -> None:
        """Every input up to ``target`` applied in order, the last ``warm`` of them drawn."""
        from tools.visualizer_replay.native_stream_adapters import prepare, scene_key

        while self.next < len(self.inputs) and self.inputs[self.next]["input"] <= target:
            line = self.inputs[self.next]
            self.next += 1
            self.held.update({k: line[k] for k in ("settings", "card", "sizes", "variant", "programs") if k in line})
            programs = self.held.get("programs")
            self.resources.fence_programs(programs)
            if "record" in line:
                offset, size = line["record"]
                self.records.seek(offset)
                self.held["record"] = self.records.read(size)
            if self.arena is not None and line.get("geometry"):
                self.arena.apply(line["geometry"])
            if not line["drawn"] or "record" not in self.held or line["input"] <= target - warm:
                self.resources.advance(line)
                continue
            card = self.held["card"]
            key = scene_key(card, self.held.get("variant"), line.get("resource_owner"), programs)
            fresh = self.scene is None or key != self.key
            if fresh:
                self._close_scene()
                self.host.set_device_pixel_ratio(float(card["dpr"]))
                self.scene = self.base.Scene(self.core, self.engine, self.host)
                self.stream = self.base.Stream()
                self.key = key
                self.resources.attach(self.item, line.get("resource_owner"), key[3])
            self.resources.advance(line)
            entry = {"card": card, "shown": card, "settings": self.held.get("settings"),
                     "sizes": self.held.get("sizes") or {}, "variant": self.held.get("variant")}
            self.placed = self.scene.place(entry, float(card["dpr"]), self.stream)
            if fresh:
                prepare(self.scene)
                if self.arena is not None:
                    self.item.geometry_arena(self.arena.name)
            self.at = float(line["input"])
            self.draw(1)

    def _publish(self) -> None:
        # The held record again: a stream's item records only a frame it has not taken (an item at rest costs nothing).
        self.at += 1e-4
        self.stream.publish(self.held["record"], self.at)
        self.item.update()

    def draw(self, frames: int) -> None:
        for _ in range(frames):
            before = self.item.composite.content_status()
            self._publish()
            self.host.frames(1)
            after = self.item.composite.content_status()
            if after is None or before is None or after.draws != before.draws + 1:
                raise RuntimeError(f"the held frame was not drawn again: {before} -> {after}")

    def picture(self):
        self._publish()
        return self.scene.read(self.placed).copy()

    def program(self) -> dict:
        return self.item.state().get("program") or {}

    def surface(self, frames: int) -> list:
        """The frame's Surface figure over ``frames`` drawings (the whole record, no unit apart)."""
        self.host.frames(2)
        self.host.gpu_samples()
        self.draw(frames)
        self.host.frames(4)
        return [s.nanoseconds / 1e6 for s in self.host.gpu_samples() if s.kind == 2][-frames:]

    def units(self, frames: int) -> list:
        self.host.frames(2)
        self.host.gpu_samples()
        self.draw(frames)
        self.host.frames(4)
        return [s for s in self.host.gpu_samples() if s.kind == 5]


def shrink(inputs: list) -> None:
    """Every delivered card, its targets and its item-local content rect at ``TINY`` (``native_stream_cost.rescale``)."""
    from tools.visualizer_replay import native_stream_cost as cost

    held = cost.SCALES.get("tiny")
    cost.SCALES["tiny"] = TINY
    try:
        delivered: dict = {}                      # a line names only what changed: the rest is the last one's
        for line in inputs:
            fresh = {k: line[k] for k in ("card", "sizes", "settings") if k in line}
            delivered.update(fresh)
            if not fresh or "card" not in delivered:
                continue
            line["card"], line["sizes"] = cost.rescale(delivered["card"], delivered.get("sizes") or {}, "tiny")
            if "settings" in delivered:
                line["settings"] = cost.rescale_settings(delivered["settings"], delivered["card"], line["card"])
    finally:
        if held is None:
            del cost.SCALES["tiny"]
        else:
            cost.SCALES["tiny"] = held


def frame_costs(before: dict, after: dict) -> dict | None:
    """One frame's render-thread microseconds by step, None when it recorded nothing."""
    if after.get(CPU_COUNTERS["record"], 0) <= before.get(CPU_COUNTERS["record"], 0):
        return None
    return {step: (after[key] - before[key]) / 1e3 for step, key in CPU_COUNTERS.items() if key in after and key in before}


def cpu(take: Take, start: int, count: int, warm: int) -> dict:
    """The render thread's time a frame over ``count`` inputs from ``start`` (``CPU_COUNTERS``), microseconds."""
    take.play_to(start, warm)
    steps: dict = {}
    before = json.loads(take.core.module.composite_live())
    for at in range(start + 1, start + 1 + count):
        take.play_to(at, 1)
        after = json.loads(take.core.module.composite_live())
        for step, value in (frame_costs(before, after) or {}).items():
            steps.setdefault(step, []).append(value)
        before = after
    return {step: {"frames": len(v), "p50": round(statistics.median(v), 1), "p95": round(sorted(v)[int(0.95 * (len(v) - 1))], 1)}
            for step, v in steps.items()}


def card_load() -> str:
    """The card's own load, clock and power as nvidia-smi reads them: a time without its clock says little."""
    import subprocess

    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,clocks.gr,power.draw", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=5, creationflags=getattr(
                                  subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unread: {exc}"


def _median(values):
    return round(statistics.median(values), 4) if values else None


def measure(take: Take, frames: int, rounds: int, passes: list | None) -> dict:
    import numpy as np

    from rendering.native.gpu_timing import GPU_UNIT_PARTS

    program = take.program()
    passes_of = program.get("passes") or []
    names = [p.get("name") if isinstance(p, dict) else str(p) for p in passes_of]
    whole = take.picture()
    again = take.picture()
    report: dict = {"pixels": int(whole.shape[0] * whole.shape[1]), "same_twice": bool((whole == again).all()),
                    "passes": {}}
    take.host.set_gpu_timer(True)
    take.draw(4)
    report["surface_ms"] = _median(take.surface(frames))
    report["card_while_drawing"] = card_load()
    # The merged runs' times, then every pass apart for its counts.
    take.control("time_scene_passes", True)
    runs: dict = {}
    for s in take.units(frames):
        runs.setdefault((s.pass_index, s.part), []).append(s.nanoseconds / 1e6)
    take.control("split_scene_runs", True)
    take.control("count_scene_passes", True)
    counts: dict = {}
    for s in take.units(3):
        if s.counts is not None:
            counts[(s.pass_index, s.part)] = s.counts
    split = take.picture()
    report["split_is_the_same_picture"] = bool((whole == split).all())
    for name in CONTROLS:
        take.control(name, False)
    report["units"] = {f"{p}:{names[p] if 0 <= p < len(names) else '-'}:{GPU_UNIT_PARTS.get(part, part)}": _median(v)
                       for (p, part), v in sorted(runs.items())}
    report["counted"] = {f"{p}:{names[p] if 0 <= p < len(names) else '-'}:{GPU_UNIT_PARTS.get(part, part)}":
                         dict(vars(c)) for (p, part), c in sorted(counts.items())}
    for index, name in enumerate(names):
        if passes and name not in passes:
            continue
        row: dict = {}
        c = counts.get((index, 0))
        if c is not None:
            row.update(fragments=c.fragments, samples_passed=c.samples_passed, primitives=c.primitives,
                       vertices=c.vertices, compute=c.compute)
        entry = passes_of[index] if isinstance(passes_of[index], dict) else {}
        if entry.get("compute") or entry.get("capture") or entry.get("prefilter") or entry.get("stage") in NOT_SKIPPED:
            report["passes"][f"{index}:{name}"] = row      # never skipped by the control: its counts only
            continue
        take.control("skip_scene_passes", [name])
        without = take.picture()
        difference = np.abs(whole.astype(np.int16) - without.astype(np.int16)).max(axis=2)
        row["pixels_changed"] = int((difference > 0).sum())
        row["changed_over_1"] = int((difference > 1).sum())
        row["largest_change"] = int(difference.max())
        if row.get("fragments") or row.get("compute"):
            saved = []
            for _ in range(rounds):
                short = take.surface(frames)
                take.control("skip_scene_passes", [])
                full = take.surface(frames)
                take.control("skip_scene_passes", [name])
                if short and full:
                    saved.append(statistics.median(full) - statistics.median(short))
            row["ms_saved"] = _median(saved)
        take.control("skip_scene_passes", [])
        report["passes"][f"{index}:{name}"] = row
    report["same_after"] = bool((whole == take.picture()).all())
    take.host.set_gpu_timer(False)
    return report


def _per(row: dict, key: str, pixels: int) -> str:
    return f"{row[key] / pixels:.3f}" if row.get(key) is not None else "-"


def table(at: dict) -> str:
    lines = [f"surface {at['surface_ms']} ms, same twice {at['same_twice']}, split same {at['split_is_the_same_picture']}, "
             f"same after {at['same_after']}; card {at['card_while_drawing']}",
             f"{'pass':34} {'frag/px':>8} {'pass/px':>8} {'changed%':>9} {'>1%':>7} {'max':>4} {'saved ms':>9} {'prims':>9}"]
    pixels = at["pixels"]
    for name, row in at["passes"].items():
        if "pixels_changed" not in row:
            lines.append(f"{name[:34]:34} {_per(row, 'fragments', pixels):>8} {_per(row, 'samples_passed', pixels):>8} "
                         f"{'(step)':>9}")
            continue
        lines.append(f"{name[:34]:34} {_per(row, 'fragments', pixels):>8} {_per(row, 'samples_passed', pixels):>8} "
                     f"{100 * row['pixels_changed'] / pixels:9.2f} {100 * row['changed_over_1'] / pixels:7.2f} "
                     f"{row['largest_change']:4d} {str(row.get('ms_saved', '-')):>9} {str(row.get('primitives', '-')):>9}")
    lines.append("units: " + ", ".join(f"{k}={v}" for k, v in at["units"].items() if v and v >= 0.02))
    return "\n".join(lines)


def run(args) -> dict:
    started = time.perf_counter()
    report: dict = {"deliveries": str(args.deliveries), "at": {}}
    with contextlib.ExitStack() as cleanup:
        take = Take(Path(args.deliveries), cleanup, args.scale)
        report["mode"] = take.mode
        report["runtime"] = dict(take.core.info)
        for at in sorted(args.at):
            if args.cpu:
                report.setdefault("cpu_us", {})[str(at)] = costs = cpu(take, at, args.cpu, args.warm)
                print(f"{take.mode} inputs {at}-{at + args.cpu}, render thread us a frame: "
                      + ", ".join(f"{k} p50 {v['p50']} p95 {v['p95']}" for k, v in costs.items()), flush=True)
                continue
            take.play_to(at, args.warm)
            if take.scene is None:
                raise RuntimeError(f"nothing was drawn by input {at}")
            if any(p.get("upscale") for p in take.program().get("passes") or [] if isinstance(p, dict)):
                raise RuntimeError("the take has an upscale step: record it without one")
            report["at"][str(at)] = measured = measure(take, args.frames, args.rounds, args.passes)
            report["item"] = [round(v * float(take.placed["dpr"])) for v in take.placed["item_size"]]
            print(f"\n{take.mode} input {at}, {report['item']}\n{table(measured)}", flush=True)
        report["program"] = take.program()
        report["state"] = {k: v for k, v in take.item.state().items() if k != "program"}
    report["seconds"] = round(time.perf_counter() - started, 1)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--deliveries", type=Path, required=True)
    parser.add_argument("--at", type=int, nargs="+", default=[700], help="the inputs to take apart (default: 700)")
    parser.add_argument("--warm", type=int, default=40, help="inputs drawn before each")
    parser.add_argument("--frames", type=int, default=12, help="drawings per timed block")
    parser.add_argument("--rounds", type=int, default=3, help="with-and-without pairs per pass")
    parser.add_argument("--passes", nargs="+", default=None, help="only these passes")
    parser.add_argument("--scale", choices=("card", "tiny"), default="card", help="tiny: 320 x 180, geometry's work alone")
    parser.add_argument("--cpu", type=int, default=0, metavar="N", help="the render thread's time over N inputs instead")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, default=None)
    args = parser.parse_args(argv)
    report = run(args)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "pass_waste.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    print(f"{report['seconds']} s")
    ok = all(a["same_twice"] and a["split_is_the_same_picture"] and a["same_after"] for a in report["at"].values())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
