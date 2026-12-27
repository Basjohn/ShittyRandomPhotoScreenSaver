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
  taken. A light load leaves a card at its idle clocks, where milliseconds say nothing; megacycles compare. ``at 2.5 GHz``
  is the same figure as a time again. A game may run beside it: only this process's own work counts (``work_of``);
* the processor's time for one step of the mode, with nothing drawn.

Run it through ``tools/run_turn.py --alone``. The figures are of this machine; what carries over is how the modes stand to
each other."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WARM = 60                # frames drawn before the first is timed: a mode's once-only work and an upscaler's history
START_SECONDS = 8.0      # into the song: its passage is heard, trails and histories are full
WHOLE_RECORD = 2         # the timer's kind for a whole record (native_stream_cost.py)
COMMON_GHZ = 2.5


def watch_card(stop: threading.Event, readings: list) -> None:
    """(when, the card's clock in MHz, this process's use of the card in percent of its time or ``None``), ten a second.
    Windows counts the use for each process while its own work runs, so another program's never falls into it."""
    from tools.visualizer_live_check import _ProcessGpu

    use = _ProcessGpu()
    while not stop.is_set():
        line = subprocess.run(["nvidia-smi", "--query-gpu=clocks.gr", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout.strip().splitlines()
        if line and line[0].strip().isdigit():
            readings.append((time.perf_counter(), int(line[0]), use.split({os.getpid()}, set()).get("tree_3d_pct")))
        stop.wait(0.1)


def work_of(samples: list, readings: list) -> tuple[float, float]:
    """(megacycles of the mean picture, MHz). ``samples`` are (when, ms by the core's timer), ``readings`` ``watch_card``'s.

    Two counts, each at the clock of its moment, and the smaller stands, because either can only be too high: the core's
    timer runs on while the card serves another program (Ice Passage beside a game: 19 to 24 megacycles for 13), and
    Windows' count of this process's own work holds the copy of each picture back to memory too. So a figure is always
    given, whatever else runs."""
    if not samples or not readings:
        return 0.0, 0.0
    timed = sum(ms * min(readings, key=lambda r: abs(r[0] - when))[1] for when, ms in samples) / len(samples) / 1000.0
    first, last = samples[0][0], samples[-1][0]
    spans = [(max(before[0], first), min(now[0], last), now[1], now[2]) for before, now in zip(readings, readings[1:])
             if now[2] is not None and now[0] > first and before[0] < last]
    held = sum(end - start for start, end, _mhz, _use in spans)
    counted = sum((end - start) * use / 100.0 * mhz for start, end, mhz, use in spans) * (last - first) / held if held > 0.0 else 0.0
    clock = sorted(r[1] for r in readings)[len(readings) // 2]
    return (min(timed, counted / (len(samples) - 1)) if counted > 0.0 and len(samples) > 1 else timed), clock


def child(args) -> dict:
    import tempfile

    from tools.visualizer_live_check import isolate_profile_paths

    with tempfile.TemporaryDirectory(prefix="srpss_mode_load_", ignore_cleanup_errors=True) as folder:
        isolate_profile_paths(Path(folder))
        from core.settings.scene3d_quality_features import mode_quality_features, resolve_quality_feature
        from tools.visualizer_replay.driver import replay_clip
        from tools.visualizer_replay.light_flicker import draw_clip, resolved_settings
        from widgets.spotify_visualizer.feature_frame import FeatureClip, load_jsonl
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
        clip = load_jsonl(ROOT / "logs" / "visualizer_recordings" / f"{args.recording}.jsonl")
        samples, readings, count, upscaled, stop = [], [], [0], [0], threading.Event()
        eyes = threading.Thread(target=watch_card, args=(stop, readings), daemon=True)

        def on_frame(_index, _seconds, _rows) -> None:
            from rendering.quick import bootstrap

            host = bootstrap.native_hidden_host(*bootstrap.native_hidden_host_size()[:2])
            count[0] += 1
            module = bootstrap.native_core().module
            if count[0] == 1 and method != "Native":
                module.stage_control("upscale_wait_ready", True)     # the next frame is the upscaler's, no plain enlargement
            if count[0] == WARM:
                host.set_gpu_timer(True)
                host.gpu_samples()
                eyes.start()
            elif count[0] > WARM:
                samples.extend((time.perf_counter(), s.nanoseconds / 1e6) for s in host.gpu_samples() if s.kind == WHOLE_RECORD)
                upscaled[0] = int(json.loads(module.upscale_state()).get("evaluated") or 0)

        draw_clip(clip, mode, settings, start=START_SECONDS, seconds=args.seconds, size=size, on_frame=on_frame,
                  quality=quality)
        stop.set()
        origin = clip.frames[0].timestamp_us
        short = FeatureClip(clip.name, tuple(f for f in clip.frames if (f.timestamp_us - origin) / 1e6 < START_SECONDS + args.seconds))
        before = time.process_time()
        replay_clip(short, mode, settings=settings, snapshots_at=(), on_snapshot=lambda *_: None, engine_class=ProductionLaneEngine)
        step = (time.process_time() - before) * 1000.0 / len(short.frames)
        if method != "Native" and upscaled[0] < len(samples):
            samples = []                                 # it was not the upscaler that drew them
        work, clock = work_of(samples, readings)
        gpu = work * 1000.0 / clock if clock else 0.0
        return {"mode": mode, "detail": args.details[0], "method": method, "coarse": coarse, "frames": len(samples), "gpu_ms": round(gpu, 3), "clock_mhz": clock,
                "gpu_megacycles": round(work, 3), "step_ms": round(step, 3)}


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
        print(f"{mode:18} {detail:11} {method:6} {'coarse' if row['coarse'] else 'full  '} card {row['gpu_ms']:7.3f} ms at {row['clock_mhz']:4.0f} MHz = {row['gpu_megacycles']:7.3f} megacycles, "
              f"{row['gpu_megacycles'] / COMMON_GHZ:6.3f} ms at {COMMON_GHZ} GHz | step {row['step_ms']:6.3f} ms | {row['frames']} frames", flush=True)
    if rows:
        least = min(r["gpu_megacycles"] for r in rows)
        print("card, times the lightest: " + ", ".join(f"{r['mode']} {r['detail']} {r['method']} {r['gpu_megacycles'] / least:.1f}" for r in sorted(rows, key=lambda r: r["gpu_megacycles"])))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
