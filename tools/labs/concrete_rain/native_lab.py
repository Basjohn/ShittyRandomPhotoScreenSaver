"""Concrete Rain through the native core, offscreen on Vulkan (step 3b, Docs/Tasks/Design/Concrete_Rain.md): the mode's own
program over records written here. For judging the picture and its cost before the mode is admitted.

  python tools/labs/concrete_rain/native_lab.py --size 2560x1440 --samples 96 --out <folder> [--frames 2.3,0.15,0.6 ...]
A frame is "time,rain,stir,haze,pour,steam". Writes frame_<n>.png and prints what the steps and the frames cost on the GPU."""
from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "native" / "core" / "python")]
from tools import artifact_paths, evidence_media  # noqa: E402
#: The focal length in widths each street was built to be seen with.
FOCAL = {"Corner": 0.72, "Alley": 0.62}


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--size", default="1920x1080")
    ask.add_argument("--samples", type=int, default=96)
    ask.add_argument("--megapixels", type=float, default=0.125, help="how much of the view one step marches")
    ask.add_argument("--frames", nargs="+", default=["2.3,0.15,0.6,0.1,0.3,0.6"])
    ask.add_argument("--early", type=int, nargs="*", default=[], help="also a picture after this many samples")
    ask.add_argument("--view", default="", help="yaw,pitch,x,y,z added to the home view (degrees, metres)")
    ask.add_argument("--beats", nargs="*", default=[], help="what the road holds of the music: seconds ago,height[,the voice's bend]")
    ask.add_argument("--hits", nargs="*", default=[], help="strikes: x,z,strength,age")
    ask.add_argument("--leaves", nargs=2, type=float, default=[0.5, 0.4], help="how many lie and float, how many are in the air (0..1)")
    ask.add_argument("--window", nargs=2, type=float, default=[0.0, 0.0], help="who stands in the lit window (the place in concrete_window.SILHOUETTES) and how far it leans, in degrees")
    ask.add_argument("--play", type=Path, help="a JSON list of whole frames, each {name, member: numbers}: drawn after --frames, the kept street the same")
    ask.add_argument("--cold", nargs="*", default=[], help="packs the driver must compile anew (a number of theirs changed), to time that")
    ask.add_argument("--method", choices=("dlss", "fsr"), help="the Render Method: drawn at two thirds and brought to size by it")
    ask.add_argument("--rate", nargs="*", default=[], help="passes shaded coarser (VRS): pass=2x1")
    ask.add_argument("--place", choices=("corner", "alley"), default="corner", help="which of the mode's streets")
    ask.add_argument("--parts", action="store_true", help="also what each pass costs in a standing frame, in one that marches a band and in one whose view moves, the card held at its working clock")
    ask.add_argument("--out", type=artifact_paths.evidence_arg, required=True, help="under .artifacts/evidence, or .artifacts/scratch/<owner>")
    args = ask.parse_args()
    evidence_media.redirect_output(args, "out", "concrete_rain_lab")
    size = tuple(int(v) for v in args.size.split("x"))
    from core.settings.concrete_rain_streets import HEARD_SAMPLES, HEARD_STEP, STREETS
    from core.settings.scene3d_quality_features import DLSS_MODEL, DLSS_MODEL_LETTERS
    street = args.place.capitalize()
    HOME = {"u_street_eye": [*STREETS[street].eye, FOCAL[street]], "u_street_aim": [STREETS[street].yaw, STREETS[street].pitch, 0.0, 0.0]}

    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication([sys.argv[0]])
    from PySide6.QtQml import QQmlEngine

    import compute_pass_check as host_scene
    import mesh_buffer_check as mbc
    import mesh_buffers
    import probe_rings
    from compute_passes import SceneSpec
    from rendering.gl_programs.concrete_water import STRIKES, lens
    from rendering.gl_programs.steady_clock import steady
    from rendering.native import concrete_rain_program as rain, load
    from PIL import Image

    core = load(ROOT / "release" / "native_module")
    made = core.vulkan_instance(validation=False)
    if not made.get("ok"):
        print("no Vulkan instance:", made)
        return 1
    with tempfile.TemporaryDirectory() as folder:
        salt = f"{1013904223 + 2 * (time.time_ns() % 1000003)}u"
        packs = {name: probe_rings.bake(text.replace("1013904223u", salt) if name in args.cold else text, f"concrete_{name}", Path(folder)) for name, text in rain.texts(street).items()}
    from core.visualizer_engine.concrete_rain_native_schema import MEMBERS as entries
    schema = mesh_buffers.schema("concrete_rain_lab", entries, tuple((name, "at_most", 1024) for name, kind, _n in entries if kind == "u32" and name != rain.STEP),
                                 code=226)
    heard = [[0.0] * 4 for _ in range(HEARD_SAMPLES)]
    for one in args.beats:      # each falls away over a tenth of a second, as the runtime's do
        ago, high, *bend = (float(v) for v in one.split(","))
        for n in range(HEARD_SAMPLES):
            since = ago - n * HEARD_STEP
            if since >= 0.0:
                heard[n][0] = max(heard[n][0], high * math.exp(-since / 0.10))
                heard[n][1] = heard[n][1] or (bend[0] * math.exp(-since / 0.10) if bend else 0.0)
    hits = [float(v) for one in args.hits for v in one.split(",")]
    rows = rain.band_rows(size, args.megapixels)
    record = {**rain.plan_values(size, rows, 1, args.samples), **HOME, "u_street_ground": [1.0, 0.0, 0.0, 0.0], "u_water": [1.0, 0.0, 0.0, 0.0],
              "u_pour": [0.0] * 4, "u_lamp_light": [1.0] * 32, "u_strikes": hits + [0.0] * (4 * STRIKES - len(hits)), "u_clock": [0.0] * 4, "u_flare": [0.0] * 8, "u_windows": [0.0] * 4, "u_heard": [v for row in heard for v in row], "u_waves": [0.0] * 4, "u_leaves": [*args.leaves, args.window[0], math.radians(args.window[1])], "u_show": [0.6, 0.085, 0.0, 0.0], rain.STEP: 0}
    if args.view:
        yaw, pitch, *moved = (float(v) for v in args.view.split(","))
        record["u_street_aim"] = [HOME["u_street_aim"][0] + math.radians(yaw), HOME["u_street_aim"][1] + math.radians(pitch), 0.0, 0.0]
        record["u_street_eye"] = [a + b for a, b in zip(HOME["u_street_eye"], moved)] + [HOME["u_street_eye"][3]]
    made = rain.program(packs, size, rows, args.method or None, model=DLSS_MODEL_LETTERS[DLSS_MODEL.off] if args.method == "dlss" else "")
    rates = dict(one.split("=") for one in args.rate)
    if rates.keys() - {one.name for one in made["passes"]}:
        ask.error(f"no such pass: {sorted(rates)}")
    made["passes"] = [replace(one, shading_rate=rates[one.name]) if one.name in rates else one for one in made["passes"]]
    spec = SceneSpec("concrete_rain", tuple(made["passes"]), tuple(made["targets"]), (), {"u_street_lens": lens(HOME["u_street_eye"][3], size[0] / size[1])} if args.method else {}, schema, record, images=made["images"])
    host_scene._scenes().CARD = size
    if args.method:
        core.module.upscale_prepare(args.method)
        core.module.stage_control("upscale_wait_ready", True)
    engine = QQmlEngine()
    host = mbc._host(core, card=size)
    scene = host_scene.Scene(core, engine, host, spec)
    scene.mode.card({**mbc._card(size, 1.0), "scene_item": [0.0, 0.0, *map(float, size)]})      # as the route's: what an upscaled scene is sized by
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        bands = -(-size[1] // rows)

        def picture(name: str, **changes) -> None:
            Image.fromarray(scene.pixels(app, **changes)[-size[1]:, :, :3]).save(args.out / f"{name}.png")

        def costs() -> list[float]:
            return [row.nanoseconds / 1e6 for row in (host.gpu_samples() or [])]

        host.set_gpu_timer(True)
        began = time.monotonic()
        scene.draw(1)
        while host_scene.host_check.build_warming(scene.mode.composite) and time.monotonic() - began < 180.0:
            scene.draw(1)
        print(f"built in {time.monotonic() - began:.1f} s; {scene.mode.state().get('last_reason') or 'no complaint'}")
        costs()
        step, began = 0, time.monotonic()
        for turn in range(args.samples):
            for _band in range(bands):
                step += 1
                scene.publish(**{rain.STEP: step})
                scene.mode.update()
                host.frames(1)
            if turn + 1 in args.early:
                picture(f"early_{turn + 1}")
        took = time.monotonic() - began
        marching = costs()
        print(f"{size[0]}x{size[1]}: {rows} rows a step, {bands} steps a sample, {step} steps in {took:.1f} s; "
              f"{scene.mode.state().get('last_reason') or 'no complaint'}")
        for n, frame in enumerate(args.frames):
            when, falls, stir, haze, pour, steam = (float(v) for v in frame.split(","))

            def weather(now: float, falls=falls, stir=stir, haze=haze, pour=pour, steam=steam) -> dict[str, list[float]]:
                return {"u_water": [falls, falls, stir, haze], "u_pour": [pour, steam, 0.0, haze], "u_clock": [*steady(now), *steady(now)], "u_waves": [0.0, 0.0, *steady(now)]}

            for _ in range(30):
                scene.publish(**weather(when - 0.5 + _ / 60.0))
                scene.mode.update()
                host.frames(1)
            picture(f"frame_{n}", **weather(when))
        for frame in json.loads(args.play.read_text(encoding="utf-8")) if args.play else ():
            picture(frame.pop("name"), **frame)
        if args.method:
            print("upscaler:", core.module.upscale_state()[:600])
        standing = costs()
        if args.parts:
            core.module.stage_control("time_scene_passes", True)
            host.set_load(width=2048, height=2048, draws=60, iterations=64)


            def told(state: str, n: int) -> dict[str, list[float] | int]:
                """What a frame of ``state`` has in its record beside the weather."""
                nonlocal step
                if state == "standing":
                    return {}
                step += 1
                if state == "marching":      # the last turned view, round after round once its small pictures are made
                    return {rain.STEP: step}
                aim = record["u_street_aim"]
                return {rain.STEP: step, "u_street_plan": [float(2 + n), *record["u_street_plan"][1:]], "u_street_aim": [aim[0] + 0.004 * n, *aim[1:]]}

            for state in ("standing", "moving", "marching"):
                parts: dict[int, dict[int, float]] = {}
                for n in range(90):
                    scene.publish(**weather(2.4 + n / 60.0), **told(state, n))
                    scene.mode.update()
                    host.frames(1)
                    for row in host.gpu_samples() or []:
                        if row.pass_index >= 0 and n >= 30:
                            spent = parts.setdefault(row.pass_index, {})
                            spent[row.frame] = spent.get(row.frame, 0.0) + row.milliseconds
                each = {made["passes"][n].name: statistics.median(spent.values()) for n, spent in sorted(parts.items())}
                dearest = {made["passes"][n].name: max(spent.values()) for n, spent in parts.items()}
                print(f"{state}:", ", ".join(f"{name} {spent:.2f}" + (f" (at most {dearest[name]:.2f})" if dearest[name] > 1.5 * spent + 0.1 else "") for name, spent in each.items()),
                      f"= {sum(each.values()):.2f} ms")
            print("card:", subprocess.run(["nvidia-smi", "--query-gpu=clocks.gr,power.draw,utilization.gpu", "--format=csv,noheader"], capture_output=True, text=True, check=False).stdout.strip())
            core.module.stage_control("time_scene_passes", False)
        for name, spent in (("marching", marching), ("standing", standing)):
            if spent:
                spent.sort()
                print(f"{name}: {len(spent)} frames, median {statistics.median(spent):.2f} ms, 95 % {spent[int(0.95 * (len(spent) - 1))]:.2f} ms")
    finally:
        host_scene._close(scene, host, app)
        host.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
