"""What each Visualizer asks of the machine, side by side: the figures behind the load pill in Guided Setup.

    python -m tools.visualizer_replay.mode_load [--modes MODE ...] [--preset 1] [--size 2560x1440]
        [--details High Balanced ...] [--render-methods Native DLSS FSR] [--set KEY=VALUE ...] [--seconds 5]
        [--recording anything_mixed2]

One process a mode, 3D Quality and Render Method, one after another, drawn as the app draws it by default (Native;
Variable Rate Shading where a mode has it, unless ``--full-rate``). ``--render-methods`` names others; a mode without
that row is left out of them, and a run whose upscaler drew nothing is a failure. ``--set`` changes one of the mode's own
stored settings. Each plays a recorded song through the product's own steps and draws it with the native core on a hidden
host, nothing shown and nothing heard. Read for each mode:

* the graphics card's time for a whole record (the core's timer), and that time multiplied by the card's clock while it was
  taken: megacycles. ``at 2.5 GHz`` is the same figure as a time again. The card is read at its working clocks, held there
  by a known load of our own between the pictures (``Waker``), and its memory's clock stands beside the figure: at a low one
  the same picture takes several times the megacycles. A game may run beside it: what it held up is taken out (``work_of``);
* the processor's time for one step of the mode, with nothing drawn.

Run it through ``tools/run_turn.py --alone``. The figures are of this machine; what carries over is how the modes stand to
each other."""
from __future__ import annotations

import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WARM = 60                # frames drawn before the first is timed: a mode's once-only work and an upscaler's history
START_SECONDS = 8.0      # into the song: its passage is heard, trails and histories are full
WHOLE_RECORD = 2         # the timer's kind for a whole record (native_stream_cost.py)
KNOWN_LOAD = 3           # and for the core's known-cost pass
COMMON_GHZ = 2.5
IN_A_MOMENT = 10         # pictures on end that make a scene's heaviest moment


def clocks() -> Callable[[], tuple[int, int] | None]:
    """A reader of (the card's clock, its memory's) in MHz at this moment, through the driver's library; with several cards
    the fastest one's."""
    from core.gpu_load.nvml import NvmlGpu

    reader = NvmlGpu(log_tag=None)

    def read() -> tuple[int, int] | None:
        if reader.read_mhz() is None:
            return None
        found = []
        for device in reader._devices.values():
            memory = ctypes.c_uint(0)
            if reader._call("nvmlDeviceGetClockInfo", device, memory, 2) == 0:
                found.append((reader._read_clock(device)[1], int(memory.value)))
        return max(found, default=None)

    return read


class Waker:
    """The core's known-cost pass between the pictures, and no cost to speak of while one is drawn. It does two things:

    * it holds the card at its working clocks. A card with little to do saves power, its memory at a twenty-fifth of its
      speed, and what waits for memory then takes many times the cycles: the same picture read 2.7 to 10.4 megacycles;
    * it is the measure of what other programs take: its cost is known, so what it takes longer beside a game, the
      pictures take longer too (``work_of``)."""

    LOAD = {"width": 512, "height": 512, "draws": 384, "iterations": 64}
    ALONE = 7.11                                                                 # its megacycles with nothing beside it, RTX 4090
    ASIDE = {**LOAD, "draws": 1, "iterations": 1}                                # 0.003 ms: the target stays, nothing is made anew
    AWAKE_AFTER = 1.0                                                            # seconds; a sleeping card was up after 0.56 to 0.75
    SHARE = 0.4                                                                  # of a picture's own time; 0.25 is enough

    def __init__(self, host: Any) -> None:
        self.host, self.since = host, 0.0

    def run(self, seconds: float) -> None:
        self.host.set_load(**self.LOAD)
        until = time.perf_counter() + seconds
        while time.perf_counter() < until:
            self.host.frames(1)
        self.host.set_load(**self.ASIDE)
        self.since = time.perf_counter()

    def wake(self) -> None:
        self.run(self.AWAKE_AFTER)

    def between_pictures(self) -> None:
        self.run(min((time.perf_counter() - self.since) * self.SHARE, 0.1))


def work_of(pictures: list, known: list) -> tuple[float, float]:
    """(megacycles of the mean picture, how many times as long everything took because of other programs). Both lists hold
    (ms by the core's timer, MHz): the pictures', and those of the known load drawn between them.

    The timer runs on while the card serves another program (Ice Passage beside a game: 19 to 24 megacycles for 13). The
    known load is held up as the pictures are: how much its mean lies over what it costs alone is taken out of theirs. That
    cost is ``ALONE``, or less where its quickest tenth was quicker. So a figure is always given, whatever else runs, within
    an eighth beside a game and a sixth beside a program that fills the card. Windows' own count of a process's work is no
    help here: it said 50 to 69 % of a card that this process alone kept busy without a pause (27 Dec 2026)."""
    if not pictures:
        return 0.0, 1.0
    cycles, costs = [ms * mhz / 1000.0 for ms, mhz in pictures], sorted(ms * mhz / 1000.0 for ms, mhz in known)
    held_up = max(1.0, statistics.fmean(costs) / min(Waker.ALONE, costs[len(costs) // 10])) if costs else 1.0
    return statistics.fmean(cycles) / held_up, held_up


def heaviest_of(pictures: list, held_up: float) -> float:
    """Megacycles of the mean picture in the heaviest ninth of a second, ten pictures on end. A scene that swells with the
    music is far dearer there than its mean says: Night Water 71 % of the card for 46, and 20 before the bass set in."""
    cycles = [ms * mhz / 1000.0 / held_up for ms, mhz in pictures]
    return max((statistics.fmean(cycles[i:i + IN_A_MOMENT]) for i in range(max(1, len(cycles) - IN_A_MOMENT + 1))), default=0.0) if cycles else 0.0


def child(args) -> dict:
    import tempfile

    from tools.visualizer_live_check import isolate_profile_paths

    with tempfile.TemporaryDirectory(prefix="srpss_mode_load_", ignore_cleanup_errors=True) as folder:
        isolate_profile_paths(Path(folder))
        from core.settings.scene3d_quality_features import mode_quality_features, resolve_quality_feature
        from tools.visualizer_replay.driver import replay_clip
        from tools.visualizer_replay.light_flicker import draw_clip, resolved_settings
        from widgets.spotify_visualizer.feature_frame import FeatureClip, FeatureFrame
        from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

        mode = args.modes[0]
        size = tuple(int(v) for v in args.size.split("x"))
        own = {key: json.loads(value) for key, value in (item.split("=", 1) for item in args.set)}
        settings = resolved_settings(mode, args.preset, own)
        coarse = not args.full_rate and any(feature == "vrs" for feature, _recipe in mode_quality_features(mode)) and (
            resolve_quality_feature({}, mode, "vrs"))
        method = args.render_methods[0]
        quality = {"scene3d_detail": args.details[0], **({"scene3d_vrs": True} if coarse else {}),
                   **({"scene3d_render_method": method} if method != "Native" else {})}
        frames: list = []
        with (ROOT / "logs" / "visualizer_recordings" / f"{args.recording}.jsonl").open(encoding="utf-8") as song:
            for line in song:                                                    # only what is played of it
                frames.append(FeatureFrame.from_dict(json.loads(line)))
                if (frames[-1].timestamp_us - frames[0].timestamp_us) / 1e6 >= START_SECONDS + args.seconds:
                    break
        clip = FeatureClip(args.recording, tuple(frames))
        samples, known, seen, count, upscaled, waker, read = [], [], [], [0], [0], [], clocks()

        def on_frame(_index, _seconds, _rows) -> None:
            from rendering.quick import bootstrap

            host = bootstrap.native_hidden_host(*bootstrap.native_hidden_host_size()[:2])
            count[0] += 1
            module = bootstrap.native_core().module
            if count[0] == 1 and method != "Native":
                module.stage_control("upscale_wait_ready", True)     # the next frame is the upscaler's, no plain enlargement
            if count[0] == WARM:
                waker.append(Waker(host))
                waker[0].wake()
                host.set_gpu_timer(True)
                host.gpu_samples()
            elif count[0] > WARM:
                now = read()
                if now is not None:
                    seen.append(now)
                    for sample in host.gpu_samples():
                        if sample.kind == WHOLE_RECORD:
                            samples.append((sample.milliseconds, now[0]))
                        elif sample.kind == KNOWN_LOAD and sample.milliseconds > 0.1:      # not what is left of it in a picture
                            known.append((sample.milliseconds, now[0]))
                upscaled[0] = int(json.loads(module.upscale_state()).get("evaluated") or 0)
                waker[0].between_pictures()

        draw_clip(clip, mode, settings, start=START_SECONDS, seconds=args.seconds, size=size, on_frame=on_frame,
                  quality=quality)
        origin = clip.frames[0].timestamp_us
        short = FeatureClip(clip.name, tuple(f for f in clip.frames if (f.timestamp_us - origin) / 1e6 < START_SECONDS + args.seconds))
        before = time.process_time()
        replay_clip(short, mode, settings=settings, snapshots_at=(), on_snapshot=lambda *_: None, engine_class=ProductionLaneEngine)
        step = (time.process_time() - before) * 1000.0 / len(short.frames)
        if method != "Native" and upscaled[0] < len(samples):
            samples = []                                 # it was not the upscaler that drew them
        work, held_up = work_of(samples, known)
        clock, memory = (statistics.median(v) for v in zip(*seen)) if seen else (0, 0)
        gpu = work * 1000.0 / clock if clock else 0.0
        return {"mode": mode, "detail": args.details[0], "method": method, "coarse": coarse, "frames": len(samples), "gpu_ms": round(gpu, 3), "clock_mhz": clock,
                "memory_mhz": memory, "memory_lowest_mhz": min((m for _core, m in seen), default=0), "held_up": round(held_up, 3),
                "known_megacycles": round(statistics.median(ms * mhz for ms, mhz in known) / 1000.0, 3) if known else 0.0,
                "gpu_megacycles": round(work, 3), "heaviest_megacycles": round(heaviest_of(samples, held_up), 3), "step_ms": round(step, 3)}


def main(argv=None) -> int:
    from rendering.gl_programs.scene3d import SCENE3D_DETAIL_NAMES

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--modes", nargs="+")
    parser.add_argument("--preset", type=int, default=1)
    parser.add_argument("--size", default="2560x1440")
    parser.add_argument("--details", nargs="+", default=["High"], choices=SCENE3D_DETAIL_NAMES)
    parser.add_argument("--render-methods", nargs="+", default=["Native"], choices=("Native", "DLSS", "FSR"))
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a stored setting of the mode, the value as JSON")
    parser.add_argument("--full-rate", action="store_true", help="without Variable Rate Shading")
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--recording", default="anything_mixed2")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        print("RESULT " + json.dumps(child(args)), flush=True)
        return 0
    from core.settings.scene3d_quality_features import mode_quality_features
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    rows, failed = [], 0
    passed = ["--preset", str(args.preset), "--size", args.size, "--seconds", str(args.seconds),
              "--recording", args.recording, *(["--full-rate"] if args.full_rate else []),
              *(part for item in args.set for part in ("--set", item))]
    modes = args.modes or [d.mode_id for d in iter_all_visualizer_mode_descriptors()]
    for mode, detail, method in ((mode, detail, method) for mode in modes for detail in args.details
                                 for method in args.render_methods
                                 if method == "Native" or "render_method" in dict(mode_quality_features(mode))):
        run = subprocess.run([sys.executable, "-m", "tools.visualizer_replay.mode_load", "--child", "--modes", mode,
                              "--details", detail, "--render-methods", method, *passed],
                             cwd=ROOT, capture_output=True, text=True)
        line = next((x[7:] for x in run.stdout.splitlines() if x.startswith("RESULT ")), None)
        if line is None or not json.loads(line)["frames"]:
            failed += 1
            print(f"{mode} {detail} {method}: no figure (exit {run.returncode}) {(run.stderr or line or '')[-400:]}", flush=True)
            continue
        row = json.loads(line)
        rows.append(row)
        print(f"{mode:18} {detail:11} {method:6} {'coarse' if row['coarse'] else 'full  '} card {row['gpu_ms']:7.3f} ms at {row['clock_mhz']:4.0f} MHz, memory {row['memory_lowest_mhz']} = {row['gpu_megacycles']:7.3f} megacycles, "
              f"{row['gpu_megacycles'] / COMMON_GHZ:6.3f} ms at {COMMON_GHZ} GHz | step {row['step_ms']:6.3f} ms | {row['frames']} frames", flush=True)
    if rows:
        least = min(r["gpu_megacycles"] for r in rows)
        print("card, times the lightest: " + ", ".join(f"{r['mode']} {r['detail']} {r['method']} {r['gpu_megacycles'] / least:.1f}" for r in sorted(rows, key=lambda r: r["gpu_megacycles"])))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
