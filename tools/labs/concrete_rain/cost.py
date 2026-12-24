"""What Concrete Rain's frame costs the card, pass by pass, at moments of real music, through the product's own route.

  python tools/labs/concrete_rain/cost.py --preset 1 --size 3840x2160 rest=idle:9 loud=ragdoll_quiet_intro_loud_end1:19

Each moment is NAME=SONG:SECONDS ("idle" plays nothing): the frames from there on, a sixtieth apart, drawn over the street
marched whole. The card is held at its working clock by a known load before each frame; its clock, power and use are printed,
for a card shared with anything else tells little. ``--marching`` also times what a frame pays on top while the street is still
marched (the first minute or so after its view changed), each of the entries that march it by
itself; ``--step`` tries bands of another size, in megapixels. No picture is kept.
"""
from __future__ import annotations

import argparse
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from motion import Camera, parameters_of  # noqa: E402
from songs import heard, play  # noqa: E402

FRAMES = 90
#: Samples a place gets when marching is timed.
MARCHED = 8
#: The passes that march it.
MARCHES = ("rays", "rays_mirror", "stuff", "street", "mirror")
LOAD = dict(width=2048, height=2048, draws=60, iterations=64)


def card() -> str:
    asked = ["nvidia-smi", "--query-gpu=clocks.gr,clocks.mem,power.draw,utilization.gpu", "--format=csv,noheader"]
    return subprocess.run(asked, capture_output=True, text=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()


def moments(asked: list[str], street: str) -> dict[str, list]:
    """The snapshots of each moment: ``FRAMES`` of them from its second on."""
    out = {}
    for one in asked:
        name, _, what = one.partition("=")
        song, _, at = what.partition(":")
        first, last = float(at), float(at) + (FRAMES + 1) / 60.0
        steps = play(None, street, idle=last, rate=60) if song == "idle" else play(heard(song), street, start=0.0, seconds=last, rate=60)
        out[name] = [snapshot for _at, snapshot in steps][-FRAMES:]
    return out


def timed(camera: Camera, host, core, names: list[str], snapshots: list) -> tuple[dict[str, float], float]:
    """The median milliseconds of each pass and of all of them in a frame, over ``snapshots``."""
    host.gpu_samples()
    core.module.stage_control("time_scene_passes", True)
    spent: dict[int, dict[int, float]] = {}
    for snapshot in snapshots:
        camera.take(snapshot)
        for row in host.gpu_samples() or ():
            if row.kind == 5:
                parts = spent.setdefault(row.frame, {})
                parts[row.pass_index] = parts.get(row.pass_index, 0.0) + row.milliseconds
    core.module.stage_control("time_scene_passes", False)
    whole = [parts for parts in spent.values() if len(parts) == max(map(len, spent.values()))]
    each = {n: statistics.median(parts.get(n, 0.0) for parts in whole) for n in sorted({n for parts in whole for n in parts})}
    return ({names[n] if 0 <= n < len(names) else "-": v for n, v in each.items()}, statistics.median(sum(parts.values()) for parts in whole))


def marching(parameters: dict, size: tuple[int, int], snapshot, step: float | None = None) -> None:
    """Prints what a step of the street costs, whole and by its compute passes, in bands of ``step`` megapixels."""
    from rendering.native import concrete_rain_program as program, concrete_rain_values as values
    from rendering.quick import bootstrap

    kept, values.DETAIL = values.DETAIL, {name: (step or megapixels, MARCHED) for name, (megapixels, _samples) in values.DETAIL.items()}
    camera, rows, high = Camera(parameters, size), [], program.band_rows(size, values.detail(parameters)[0])
    try:
        host, core = bootstrap._owner.hidden_host, bootstrap.native_core()
        drawn, count = host.frames, 0

        def frames(*args, **named):
            nonlocal count
            count += 1
            if count % 200 == 0:                                                            # the core keeps so many times and no more
                rows.extend(host.gpu_samples() or ())
            return drawn(*args, **named)

        host.set_gpu_timer(True)
        host.set_load(**LOAD)
        host.frames = frames
        core.module.stage_control("time_scene_passes", True)
        camera.take(snapshot)
        rows.extend(host.gpu_samples() or ())
        core.module.stage_control("time_scene_passes", False)
        made = (camera._capture.route._content.item.state().get("program") or {}).get("passes") or []
        names = [one.get("name") if isinstance(one, dict) else str(one) for one in made]
        steps: dict[int, dict[str, float]] = {}
        for row in rows:
            if row.kind == 5 and 0 <= row.pass_index < len(names) and names[row.pass_index] in MARCHES:
                parts = steps.setdefault(row.frame, {})
                parts[names[row.pass_index]] = parts.get(names[row.pass_index], 0.0) + row.milliseconds
        spent = [{**parts, "a step": sum(parts.values())} for parts in steps.values() if sum(parts.values()) > 0.05]      # past the last one a step marches nothing
        for name in ("a step", *MARCHES):
            some = sorted(parts.get(name, 0.0) for parts in spent)
            print(f"marching, {high} rows, {name:11s}: median {statistics.median(some):.2f} ms, 95 % {some[int(0.95 * (len(some) - 1))]:.2f}, most {some[-1]:.2f}, on top of the frame, {len(some)} steps | card {card()}", flush=True)
        host.clear_load()
        host.set_gpu_timer(False)
    finally:
        host.__dict__.pop("frames", None)
        values.DETAIL = kept
        camera.close()


def main(argv: list[str] | None = None) -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--preset", type=int, default=1)
    ask.add_argument("--size", default="3840x2160")
    ask.add_argument("--rounds", type=int, default=2, help="how often all moments are timed, one after the other")
    ask.add_argument("--plain", action="store_true", help="every pixel shaded, without VRS (which is on by default in the app)")
    ask.add_argument("--marching", action="store_true", help="also the frames in which the street is still marched")
    ask.add_argument("--step", type=float, nargs="*", default=[], help="with --marching: bands of this many megapixels instead of the product's")
    ask.add_argument("moments", nargs="+")
    args = ask.parse_args(argv)
    size = tuple(int(v) for v in args.size.split("x"))
    parameters = {**parameters_of(args.preset), "scene3d_vrs": not args.plain}
    takes = moments(args.moments, parameters["concrete_rain_street"])
    if args.marching:
        for step in args.step or [None]:
            marching(parameters, size, next(iter(takes.values()))[0], step)
    camera = Camera(parameters, size)
    try:
        from rendering.quick import bootstrap

        host, core = bootstrap._owner.hidden_host, bootstrap.native_core()
        host.set_gpu_timer(True)
        camera.take(next(iter(takes.values()))[0])                                          # the street, whole
        def passes() -> list[str]:
            made = (camera._capture.route._content.item.state().get("program") or {}).get("passes") or []
            return [one.get("name") if isinstance(one, dict) else str(one) for one in made]

        names = passes()
        host.set_load(**LOAD)
        found: dict[str, list] = {}
        for _round in range(args.rounds):
            for name, snapshots in takes.items():
                each, whole = timed(camera, host, core, names, snapshots)
                found.setdefault(name, []).append((each, whole))
                print(f"preset {args.preset} {args.size} {'plain' if args.plain else 'VRS'} {name:8s} {whole:6.3f} ms | "
                      + ", ".join(f"{part} {v:.3f}" for part, v in each.items() if v >= 0.005) + f" | card {card()}", flush=True)
        for name, rounds in found.items():
            print(f"= preset {args.preset} {name}: {float(np.mean([whole for _each, whole in rounds])):.3f} ms")
        host.clear_load()
        host.set_gpu_timer(False)
    finally:
        camera.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
