"""What a resize costs with an upscaler drawing the scene: every frame of a scripted drag and a scripted wheel, timed.

    python tools/visualizer_replay/upscale_resize_cost.py [--rounds 4] [--size 2560 1440] [--out <evidence dir>]

Extruded Bubble at its product settings on the hidden Vulkan host, one route a method: Native, DLSS, DLSS lifted
(``upscale_lift_only``: the same program without NGX's work, so what a resize would cost if no feature were made) and FSR.
A round plays one script with each method in turn, in another order each round:

- ``rest``: frames of one size (the ground every other part is read against);
- ``drag``: each frame 1 % wider than the one before;
- ``wheel``: notches of 2.5 % down, ``NOTCH_FRAMES`` frames apart;
- ``after``: frames of the last size.

``ms`` is the wall time of one hidden frame, its sync, record and GPU work together and nothing read back; the evaluator's
and the route's Python runs outside it. ``evaluated`` and ``lifted`` count what the upscale step did in the part, ``made``
the features it made where the module says so. The machine is shared: read a method against Native of its own round
(``ratio``), never one run's milliseconds against another's. The graphics clock before and after each script is in the
report; a round whose clocks differ much is worth less.

Never ``upscale_wait_ready``: the methods are ready when their first frames say so. Hidden only, nothing kept but the report.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402

MODE = "extruded_bubble"
#: name -> (Render Method, ``upscale_lift_only``)
METHODS = {"Native": ("Native", False), "DLSS": ("DLSS", False), "DLSS lifted": ("DLSS", True), "FSR": ("FSR", False)}
REST, DRAG, NOTCHES, NOTCH_FRAMES, AFTER = 40, 40, 8, 8, 60
READY_SECONDS = 120.0


def script(size: tuple[int, int]) -> list[tuple[str, tuple[int, int]]]:
    """(part, card size) of every frame."""
    width, height = map(float, size)
    frames = [("rest", size)] * REST
    for _ in range(DRAG):
        width, height = width * 1.01, height * 1.01
        frames.append(("drag", (round(width), round(height))))
    for _ in range(NOTCHES):
        width, height = width / 1.025, height / 1.025
        frames += [("wheel", (round(width), round(height)))] * NOTCH_FRAMES
    return frames + [("after", (round(width), round(height)))] * AFTER


def gpu_clock() -> dict:
    """Graphics clock (MHz) and use (%) of the card now; empty without ``nvidia-smi``."""
    with contextlib.suppress(OSError, subprocess.SubprocessError, ValueError):
        said = subprocess.run(["nvidia-smi", "--query-gpu=clocks.gr,utilization.gpu", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=10, check=True).stdout
        clock, used = said.splitlines()[0].split(",")
        return {"clock_mhz": int(clock), "used_percent": int(used)}
    return {}


def summary(ms: list[float]) -> dict:
    ordered = sorted(ms)
    return {"frames": len(ms), "median": round(statistics.median(ms), 2),
            "p95": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 2), "longest": round(ordered[-1], 2)}


class Player:
    """One method's route and evaluator on the kept hidden host. ``settings`` go over the product's of ``mode``, one that
    offers a Render Method."""

    def __init__(self, name: str, core, mode: str = MODE, settings: dict | None = None) -> None:
        from core.settings.visualizer_presets import resolve_visualizer_activation_payload
        from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
        from ui.studio.registry import create_adapter

        self.name, self.core, self.mode = name, core, mode
        self.method, self.lift_only = METHODS[name]
        self.values = {**resolve_visualizer_activation_payload({"mode": mode}, mode=mode).resolved_config, **(settings or {}),
                       "scene3d_render_method": self.method}
        self.identity = CaptureIdentity(mode)
        self.capture = NativeFrameCapture()
        self.evaluator = create_adapter(mode).create_evaluator()
        self.evaluator.select(self.evaluator.fixtures()[0].id)
        self.count = 0

    def frame(self, size: tuple[int, int], shown: list | None = None, rest: float = 0.0) -> float:
        """Draws the next frame on a card of ``size``; the hidden frame's milliseconds. ``shown`` takes its picture.
        ``rest``: seconds of hidden frames after it with nothing published, as a paused card has them."""
        from PySide6.QtCore import QCoreApplication

        from ui.studio.adapter import fill_extent
        from ui.studio.native_viewport import studio_presentation, studio_snapshot
        from widgets.spotify_visualizer.presentation_geometry import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

        self.count += 1
        extent = fill_extent(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE, size[0] / size[1])
        presentation = studio_presentation(self.mode, tuple(map(float, size)), extent, (), dpr=1.0)
        snapshot = studio_snapshot(self.evaluator.evaluate(2.0 + self.count / 90.0, self.values), presentation, self.count)
        capture = self.capture
        capture.begin(snapshot, self.identity, size, dpr=1.0)
        identity = capture._frames.identity(self.identity)
        capture._frames.offer(snapshot)
        capture.route.sync(bridge=capture._frames, identity=identity, presentation=presentation, authority=True)
        if capture.route.failed:
            raise RuntimeError(f"{self.name}: the route failed")
        started = time.perf_counter()
        capture._host.frames(1)
        ms = (time.perf_counter() - started) * 1000.0
        while time.perf_counter() - started < rest:
            QCoreApplication.processEvents()         # a record the core asks for is queued to the item's thread
            capture._host.frames(1)
        if shown is not None:                        # before the end hides the scene: the read draws it once more
            shown.append(capture._host.read())
        capture._end()
        return ms

    def counts(self) -> dict:
        state = json.loads(self.core.module.upscale_state())
        return {key: int(state[key]) for key in ("evaluated", "lifted", "made", "refusals") if key in state}

    def reason(self) -> str:
        composite = self.capture.route.trace_composite
        state = composite.state() if composite is not None else {}
        return str(state.get("last_reason") or (state.get("mode") or {}).get("last_reason") or "")

    def make_ready(self, size: tuple[int, int]) -> None:
        """Frames until the program is whole and its method draws (NGX and FFX start beside the frames)."""
        self.core.module.stage_control("upscale_lift_only", self.lift_only)
        deadline = time.monotonic() + READY_SECONDS
        steady = 0
        while steady < 10:
            before = self.counts()
            self.frame(size)
            self.core.wait_jobs_idle(2000)
            composite = self.capture.route.trace_composite
            status = composite.content_status() if composite is not None else None
            after = self.counts()
            wanted = "lifted" if self.lift_only else "evaluated"
            drawing = self.method == "Native" or after[wanted] > before[wanted]
            steady = steady + 1 if status is not None and status.draws and not status.warm_pending and drawing else 0
            if time.monotonic() > deadline:
                raise RuntimeError(f"{self.name} did not become ready: {self.core.module.upscale_state()} {self.reason()}")

    def play(self, frames: list[tuple[str, tuple[int, int]]]) -> dict:
        """One script; each part's times and counts."""
        self.core.module.stage_control("upscale_lift_only", self.lift_only)
        clocks = [gpu_clock()]
        parts: dict[str, dict] = {}
        for part in dict.fromkeys(name for name, _size in frames):
            before, ms = self.counts(), []
            for _name, size in (row for row in frames if row[0] == part):
                ms.append(self.frame(size))
            after = self.counts()
            parts[part] = {**summary(ms), **{key: after[key] - before[key] for key in after}, "ms": [round(m, 2) for m in ms]}
        clocks.append(gpu_clock())
        return {"parts": parts, "clocks": clocks, "reason": self.reason()}

    def picture(self, size: tuple[int, int]) -> dict:
        """That the timed frames show the scene: one frame's mean brightness and how much the frames after it differ (0..255,
        the larger of two: the evaluator steps more slowly than these frames come, so now and then two are the same)."""
        import numpy

        shown: list = []
        for _ in range(3):
            self.frame(size, shown)
        first, second, third = (numpy.frombuffer(read.rgba, dtype=numpy.uint8).reshape(read.height, read.width, 4)[..., :3]
                                .astype(numpy.int16) for read in shown)
        moved = max(float(numpy.abs(after - before).mean()) for before, after in ((first, second), (second, third)))
        return {"mean": round(float(first.mean()), 3), "moved": round(moved, 4)}

    def close(self) -> None:
        self.capture.close()
        self.evaluator.release()


def rounds_of(core, count: int, size: tuple[int, int], pictures: dict) -> list[dict]:
    from rendering.quick.visualizer.native_capture import reserve_hidden_host

    frames = script(size)
    reserve_hidden_host(max(s[0] for _p, s in frames), max(s[1] for _p, s in frames))
    players, played = [Player(name, core) for name in METHODS], []
    try:
        for player in players:
            player.make_ready(size)
            pictures[player.name] = player.picture(size)
            if pictures[player.name]["mean"] < 0.5 or not pictures[player.name]["moved"]:
                raise RuntimeError(f"{player.name} shows no moving scene: {pictures[player.name]}")
        print(f"pictures: {json.dumps(pictures)}", flush=True)
        for number in range(count):
            order = players[number % len(players):] + players[:number % len(players)]
            started = time.monotonic()
            played.append({"order": [player.name for player in order],
                           "methods": {player.name: player.play(frames) for player in order}})
            played[-1]["seconds"] = round(time.monotonic() - started, 1)
            print(table(number, played[-1]), flush=True)
    finally:
        core.module.stage_control("upscale_lift_only", False)
        for player in players:
            player.close()
    return played


def table(number: int, round_: dict) -> str:
    lines = [f"round {number + 1}, {round_['seconds']} s, {' > '.join(round_['order'])}",
             f"{'':12} {'part':6} {'median':>8} {'p95':>8} {'longest':>8} {'p95 ratio':>10}  evaluated lifted made  clock"]
    for name, method in round_["methods"].items():
        for part, row in method["parts"].items():
            ratio = row["p95"] / round_["methods"]["Native"]["parts"][part]["p95"]
            lines.append(f"{name:12} {part:6} {row['median']:8.2f} {row['p95']:8.2f} {row['longest']:8.2f} {ratio:10.2f}  "
                         f"{row['evaluated']:9} {row['lifted']:6} {row.get('made', '-'):>4}  "
                         f"{'/'.join(str(c.get('clock_mhz', '?')) for c in method['clocks'])}")
        if method["reason"]:
            lines.append(f"{name:12} refused: {method['reason'][:160]}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("performance", "upscalers", "resize"),
                        help="the evidence folder the report goes to")
    parser.add_argument("--rounds", type=int, default=4, help="four put each method in each place once")
    parser.add_argument("--size", type=int, nargs=2, default=(2560, 1440), metavar=("W", "H"),
                        help="the card at rest, in pixels; the drag ends half as wide again")
    args = parser.parse_args(argv)
    out = artifact_paths.checked_output(args.out)

    from PySide6.QtGui import QGuiApplication
    from rendering.quick import bootstrap
    from tools.tool_backend import start_tool_backend

    bootstrap.configure_quick_graphics(backend="vulkan", reason="upscale-resize-cost")
    app = QGuiApplication([sys.argv[0]])
    start_tool_backend()
    core = bootstrap.native_core()
    pictures: dict[str, dict] = {}
    try:
        played = rounds_of(core, max(1, args.rounds), tuple(args.size), pictures)
    finally:
        bootstrap.close_native_hidden_host()
    out.mkdir(parents=True, exist_ok=True)
    report = {"mode": MODE, "size": list(args.size), "abi": dict(core.module.runtime_info()).get("abi"),
              "pictures": pictures, "rounds": played}
    (out / "upscale_resize_cost.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"report: {out / 'upscale_resize_cost.json'}")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
