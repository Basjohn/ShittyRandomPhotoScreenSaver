"""The Render Methods under the Vulkan validation layer, its shader accesses and synchronisation checked: Concrete Rain's
corner and Extruded Bubble's ice, drawn the product's way (its route, its programs, VRS on) on a card of odd size.

Each method runs in a hidden process of its own, one after the other. The layer reports a message id at most ten times an
instance, so in one process the first method to use an id up would silence the others.

  native       no upscaler.
  dlss         DLSS as the app draws it, with its light model. NVIDIA's library breaks a rule on an image of its own there,
               which uses that id up. Where the layer sees it as the library records it, it is excused
               (``vk_validation.LIBRARY_DEFECTS`` "N"); where it sees it at Qt's submit a frame later, it is counted.
  transformer  DLSS with the library's transformer, which the app does not offer. It breaks no rule, and the core's own
               barriers are the same, so a hazard of ours that the light model's message hides is seen here.
  fsr          FSR.

A method passes when the layer loaded with its shader-access checks, the method itself drew both scenes (DLSS with the model
asked for), every device ended, and no error is left that is not excused. Warnings are told and not judged: AMD's library
gives one of its own. Without the layer nothing is proven, so that is a FAIL.

Usage (repository venv, from the checkout holding the built module; an RTX card, two minutes):
  python native/core/python/upscale_layer_check.py --layer-path D:\\SRPSS_Keep\\vulkan_validation_layers
      [--module-dir release/native_module] [--methods native dlss transformer fsr] [--label upscale_layer]
Evidence: .artifacts/evidence/native_core/upscale_layer/<date>_<label>/summary.json. The verdict is the last line.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _path in (str(HERE), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import vk_validation  # noqa: E402

#: name -> (Render Method, the letter of DLSS's model where it is not the app's own)
METHODS = {"native": ("Native", None), "dlss": ("DLSS", None), "transformer": ("DLSS", "k"), "fsr": ("FSR", None)}
#: name -> (mode, the settings that make the scene out of the product's own)
SCENES = {
    "rain": ("concrete_rain", {"concrete_rain_street": "Corner"}),
    "ice": ("extruded_bubble", {"extruded_bubble_light_type": "Sunlit Surface", "extruded_bubble_ice": True,
                                "extruded_bubble_ice_sheet": 0.7, "extruded_bubble_ice_chunks": [0.4, 0.8],
                                "extruded_bubble_ice_dust": 0.6}),
}
CARD = (1531, 867)
FRAMES = 12
CHILD_TIMEOUT_S = 600


def _child(name: str, module_dir: Path) -> dict:
    from rendering.quick import bootstrap

    bootstrap.configure_quick_graphics(reason="upscale-layer-check", backend="vulkan")
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    from rendering import native
    from rendering.native import mode
    from rendering.quick.visualizer.native_capture import reserve_hidden_host
    from tools.tool_backend import start_tool_backend
    from tools.visualizer_replay.upscale_resize_cost import Player

    method, model = METHODS[name]
    if model is not None:
        mode.DLSS_MODEL = model
    core = native.load(module_dir)
    plain, instance = type(core).vulkan_instance, {}

    def under_the_layer(self) -> dict:                 # the product's start asks for its instance: this one has the layer
        instance.update(plain(self, validation=True, shader_accesses=True))
        return instance

    type(core).vulkan_instance = under_the_layer
    record: dict = {"scenes": {}}
    if start_tool_backend(load_core=lambda: core).api != "vulkan":
        return {**record, "error": f"no Vulkan here: {instance.get('error') or instance}"}
    told = instance.get("instance") or {}
    record["layer"] = {"loaded": bool(told.get("validation_layer_loaded")),
                       "shader_accesses": bool(told.get("synchronisation_shader_accesses"))}
    try:
        reserve_hidden_host(*CARD)
        for scene, (mode_id, settings) in SCENES.items():
            core.set_vulkan_phase(f"{scene} {name}")
            player = Player(method, core, mode_id, {**settings, "scene3d_vrs": True})
            try:
                player.make_ready(CARD)                # it waits until the method itself draws, and says why where it does not
                before = player.counts()
                for _ in range(FRAMES):
                    player.frame(CARD)
                after = player.counts()
                record["scenes"][scene] = {"upscaled": after["evaluated"] - before["evaluated"],
                                           "lifted": after["lifted"] - before["lifted"], **player.picture(CARD)}
            finally:
                player.close()
        if method == "DLSS":
            state = json.loads(core.module.upscale_state())["dlss_model"]
            record["model"] = {"wanted": mode.DLSS_MODEL, **state}
    except Exception:
        record["error"] = traceback.format_exc()
    finally:
        bootstrap.close_native_hidden_host()
    teardown = core.destroy_vulkan_instance()
    messages = teardown.pop("messages", {})
    summary = vk_validation.validation_summary(messages)
    record["teardown"] = teardown
    record["validation"] = {"per_phase": messages.get("per_phase"), **summary}
    del app
    return record


def judged(name: str, record: dict) -> list[str]:
    """What failed under one method."""
    failed = str(record.get("error") or "").strip().splitlines()[-1:]
    layer = record.get("layer") or {}
    if not (layer.get("loaded") and layer.get("shader_accesses")):
        failed.append("the validation layer did not load with its shader-access checks, so nothing is proven")
    upscales = METHODS.get(name, ("", None))[0] != "Native"
    for scene in SCENES:
        drawn = (record.get("scenes") or {}).get(scene)
        if not drawn:
            failed.append(f"{scene} was not drawn")
        elif drawn["mean"] < 0.5 or not drawn["moved"] or drawn["lifted"] or (drawn["upscaled"] >= FRAMES) != upscales:
            failed.append(f"{scene} was not drawn as asked: {drawn}")
    model = record.get("model")
    if model and not model.get("wanted") == model.get("asked") == model.get("runs"):
        failed.append(f"DLSS drew with another model: {model}")
    validation = record.get("validation") or {}
    ours = [group for group in validation.get("groups") or [] if group["severity"] == "error" and not group["excused"]]
    failed += [f"{group['id']} in '{group['phase']}' ({group['count']}, called from {(group['caller_modules'] or ['?'])[0]})"
               for group in ours]
    if "unexplained_errors" not in validation:
        failed.append("the layer's messages were not read")
    elif validation["unexplained_errors"] > sum(group["count"] for group in ours):
        failed.append("errors beyond those the core keeps: not one of them is known")
    if (record.get("teardown") or {}).get("ok") is not True:
        failed.append("the instance was not ended: a device still lives")
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--module-dir", default="release/native_module")
    parser.add_argument("--methods", nargs="+", default=list(METHODS), choices=list(METHODS))
    parser.add_argument("--label", default="upscale_layer")
    parser.add_argument("--layer-path", type=Path, default=None, help="the folder of the Vulkan validation layer")
    parser.add_argument("--child", choices=list(METHODS), help=argparse.SUPPRESS)
    parser.add_argument("--child-json", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.child:
        try:
            record = _child(args.child, (ROOT / args.module_dir).resolve())
        except Exception:
            record = {"error": traceback.format_exc()}
        args.child_json.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
        return 0

    from tools import artifact_paths

    allowed: set[str] = set()
    vk_validation.use_layer_path(args.layer_path, allowed)
    environment = vk_validation.environment_record(allowed)
    out = artifact_paths.evidence_dir("native_core", "upscale_layer", args.label)
    out.mkdir(parents=True, exist_ok=True)
    results, failed = {}, []
    if not environment["clean"]:
        failed.append(f"variables that change Qt or Vulkan are set: {environment['contaminating_set']}")
    for name in args.methods:
        path = out / f"child_{name}.json"
        path.unlink(missing_ok=True)
        try:
            ended = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", name, "--module-dir", args.module_dir,
                                    "--child-json", str(path)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", errors="replace", timeout=CHILD_TIMEOUT_S,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            code, said = ended.returncode, ended.stderr
        except subprocess.TimeoutExpired:
            code, said = None, f"it had not ended after {CHILD_TIMEOUT_S} s"
        record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"error": "the process left no record"}
        path.unlink(missing_ok=True)
        record["exit_code"] = code
        bad = judged(name, record) + ([] if code == 0 else [f"its process ended with {code}"])
        if bad:
            record["stderr_tail"] = (said or "")[-4000:]
        results[name] = {**record, "failed": bad}
        failed += [f"{name}: {line}" for line in bad]
        validation = record.get("validation") or {}
        print(f"{name:12} {'FAIL' if bad else 'pass'}  errors not excused {validation.get('unexplained_errors')}, excused "
              f"{validation.get('recorded_qt_defects_excused')}, warnings {validation.get('warnings_total')}", flush=True)
    (out / "summary.json").write_text(json.dumps({"environment": environment, "results": results, "failed": failed}, indent=2,
                                                 default=str), encoding="utf-8")
    print("UPSCALE LAYER VERDICT " + ("PASS" if not failed else "FAIL: " + "; ".join(line[:400] for line in failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
