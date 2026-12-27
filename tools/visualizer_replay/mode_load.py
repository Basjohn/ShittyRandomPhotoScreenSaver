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
  is the same figure as a time again. What other programs take of the card meanwhile is left out by this process's part
  of its use, so a game may run beside it;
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


def watch_clock(stop: threading.Event, seen: list, use_of_card: list) -> None:
    """The card's clock, and beside it (this process's use of the card, every program's), in percent of its time."""
    from tools.visualizer_live_check import _ProcessGpu

    use = _ProcessGpu()
    while not stop.is_set():
        line = subprocess.run(["nvidia-smi", "--query-gpu=clocks.gr", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout.strip().splitlines()
        if line and line[0].strip().isdigit():
            seen.append((time.perf_counter(), int(line[0])))
        split = use.split({os.getpid()}, set())
        if split.get("all_3d_pct") is not None:
            use_of_card.append((split["tree_3d_pct"], split["all_3d_pct"]))
        stop.wait(0.1)


def own_part(use_of_card: list) -> float:
    """This process's part of all the work the card did meanwhile (1 when nothing else used it). The core's timer runs on
    while the card serves another program, so a picture's time beside a game holds the game's part too; the scene's own
    is the time by this part. Whatever else runs, a figure is given."""
    own, everyone = sum(o for o, _ in use_of_card), sum(a for _, a in use_of_card)
    return min(1.0, own / everyone) if own > 0.0 and everyone > 0.0 else 1.0


def work_of(samples: list, clocks: list, part: float = 1.0) -> tuple[float, float, float]:
    """(ms, MHz, megacycles) of the usual picture, by the process's own ``part`` of the card. ``samples`` are (when, ms), ``clocks`` (when, MHz): each picture counts
    at the clock read nearest to it, for a card changes its clock within the two seconds of a run, and the middle of the
    times with the middle of the clocks is no picture that was drawn."""
    import statistics

    if not samples or not clocks:
        return 0.0, 0.0, 0.0
    paired = [(ms * part, min(clocks, key=lambda c: abs(c[0] - when))[1]) for when, ms in samples]
    return (statistics.median(ms for ms, _ in paired), statistics.median(mhz for _, mhz in paired),
            statistics.median(ms * mhz / 1000.0 for ms, mhz in paired))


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
        samples, clocks, use_of_card, count, upscaled, stop = [], [], [], [0], [0], threading.Event()
        eyes = threading.Thread(target=watch_clock, args=(stop, clocks, use_of_card), daemon=True)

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
        part = own_part(use_of_card)
        gpu, clock, work = work_of(samples, clocks, part)
        return {"mode": mode, "detail": args.details[0], "method": method, "coarse": coarse, "frames": len(samples), "gpu_ms": round(gpu, 3), "clock_mhz": clock,
                "gpu_megacycles": round(work, 3), "own_part": round(part, 3),
                "step_ms": round(step, 3)}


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
