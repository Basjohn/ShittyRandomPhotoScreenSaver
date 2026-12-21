"""Layer C for a delivered take (N5.6 "Open code"): the native item's GPU time per pass, median and p90 of at least 240
frames, drawn by the native stream player's harness (``native_stream_player.py``) from a delivery folder
(``native_record_identity.py --deliveries``) on a hidden host, at a chosen card size, on one backend.

    python tools/visualizer_replay/native_stream_cost.py --deliveries <folder> --api opengl|vulkan
        --scale card|1440p|4k [--start N] [--out <folder>]

``--scale``: ``card`` draws the delivered card as delivered; ``1440p`` and ``4k`` the expanded card filling a 2560 x
1440 or 3840 x 2160 display at the delivered ratio (item 2560 x 1408 or 3840 x 2112 device pixels, the shell's inset
kept: Current_Plan's 4K expanded card), its shafts targets at half the item (the delivered rule: 315 x 210 for 630 x
420), its probe as delivered, an item-local content rect (Bubble's) scaled onto the card. The other delivered settings
are kept as they are: the card-derived ones (the defocus radius
and level, the bloom's radius in pixels) are the delivered card's, so a rescaled run times the rescaled targets with the
delivered card's blur radii (stated in the report).

The take plays from its first input (the arena's writes and the records every input); drawing starts ``--warm`` raw
input positions before ``--start`` (undrawn positions do not warm GPU history; the report counts actual warm draws),
then COST_SAMPLES drawn frames are timed per
unit (the core's ``time_scene_passes``: each pass, its resolves, mips, computes and chains, by pass name), then the same
count timed whole (the Surface figure, the per-unit control: no unit without the switch). nvidia-smi before and after,
the screens as Qt sees them, nothing kept but the report.
Spectrum's dedicated content has no generic pass scopes: its report explicitly offers whole-record timing only.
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402

COST_SAMPLES = 240
SCALES = {"1440p": (2560, 1408), "4k": (3840, 2112)}


def _stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "median_ms": None, "p90_ms": None}
    ordered = sorted(values)
    return {"n": len(values), "median_ms": round(statistics.median(values), 4),
            "p90_ms": round(ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))], 4),
            "max_ms": round(ordered[-1], 4)}


def _screens(app) -> list:
    return [{"name": s.name(), "geometry": [s.geometry().x(), s.geometry().y(), s.geometry().width(),
                                            s.geometry().height()],
             "dpr": s.devicePixelRatio(), "refresh_hz": round(s.refreshRate(), 2)} for s in app.screens()]


def rescale(card: dict, sizes: dict, scale: str) -> tuple[dict, dict]:
    """The card and the target sizes at ``scale`` (``SCALES``; "card": as delivered)."""
    if scale == "card":
        return card, sizes
    dpr = float(card["dpr"])
    pixels = SCALES[scale]
    item = [pixels[0] / dpr, pixels[1] / dpr]
    quarters = int(card.get("quarters", 0)) & 1
    card = dict(card, item_size=item, oriented_size=item[::-1] if quarters else item)
    half = [pixels[0] // 2, pixels[1] // 2]
    sizes = dict(sizes, **{key: half for key in sizes if key.startswith("shafts")})
    if "bubble_tiles" in sizes:                     # Bubble's tile grid covers the rescaled card (Current_Plan.md 8.2)
        from rendering.quick.visualizer.native_route import bubble_tile_target_size

        sizes["bubble_tiles"] = list(bubble_tile_target_size(pixels))
    return card, sizes


def rescale_settings(settings: dict | None, delivered: dict, shown: dict) -> dict | None:
    """The delivered settings with the item-local content rect (``u_content_rect``, Bubble's) moved onto the rescaled
    card, so a rescaled run draws the content over the whole card, not in the delivered card's corner (8.2: at 4K the
    unscaled rect left Bubble's pass at ~0.1 ms). Every other setting is kept as delivered."""
    if not settings or "u_content_rect" not in settings or shown is delivered:
        return settings
    sx = float(shown["oriented_size"][0]) / max(float(delivered["oriented_size"][0]), 1e-6)
    sy = float(shown["oriented_size"][1]) / max(float(delivered["oriented_size"][1]), 1e-6)
    x, y, w, h = (float(v) for v in settings["u_content_rect"])
    return dict(settings, u_content_rect=[x * sx, y * sy, w * sx, h * sy])


def run(args) -> dict:
    with contextlib.ExitStack() as cleanup:
        return _run(args, cleanup)


def _run(args, cleanup) -> dict:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "native" / "core" / "python"))
    from tools.visualizer_replay import native_stream_player as nsp

    api = args.api
    header, inputs, records_path = nsp.read_deliveries(Path(args.deliveries))
    nsp.delivery_presentation(header, args.scale)
    from tools.visualizer_replay.native_stream_resources import ResourceReplay
    from tools.visualizer_replay.native_stream_adapters import (
        native_item, prepare, scene_key, scene_units_available, warm_policy,
    )

    resources = ResourceReplay(Path(args.deliveries), header, inputs)
    mode = header["mode"]
    units_available = scene_units_available(mode)
    report: dict = {"api": api, "mode": mode, "scale": args.scale, "deliveries": str(args.deliveries),
                    "start": args.start, "warm": args.warm, "samples": COST_SAMPLES,
                    "warm_policy": warm_policy(mode), "scene_units_available": units_available}
    if not units_available:
        report["scene_units_unavailable_reason"] = "SpectrumContent has no generic scene-pass timing scopes"
    if api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="native-stream-cost")
        from PySide6.QtWidgets import QApplication

        app = QApplication([sys.argv[0]])
    else:
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication([sys.argv[0]])
    import bubble_check
    from PySide6.QtQml import QQmlEngine

    from rendering.native import load
    from rendering.native.gpu_timing import GPU_UNIT_PARTS

    report["screens"] = _screens(app)
    report["gpu_before"] = bubble_check._gpu_state()
    core = load(ROOT / "release" / "native_module")
    report["runtime"] = dict(core.info)
    if api == "vulkan":
        # The hidden host is the process owner's (facts J1), and on Vulkan the owner makes it only on its started
        # backend: start it with this module, so the instance is the owner's, never a second one beside it.
        from rendering.quick import bootstrap

        from tools.tool_backend import start_tool_backend

        if start_tool_backend(load_core=lambda: core).api != "vulkan" or bootstrap.native_core() is not core:
            report["error"] = "the Vulkan instance failed"
            return report
    if api == "vulkan":
        def retire_instance(_app=app):
            report["teardown"] = core.destroy_vulkan_instance()
            if not report["teardown"].get("ok"):
                raise RuntimeError("native cost Vulkan instance teardown failed")
        cleanup.callback(retire_instance)
    if not core.module.stage_control("time_scene_passes", False):
        report["error"] = "this module has no time_scene_passes"
        return report
    # Opt-in core stage controls (harness diagnostics such as skip_defocus_sprites), on for the whole run and off
    # again at teardown; one the module does not know is refused.
    for control in getattr(args, "stage_control", None) or ():
        if not core.module.stage_control(control, True):
            report["error"] = f"this module has no stage control {control!r}"
            return report
        cleanup.callback(core.module.stage_control, control, False)
    report["stage_controls"] = list(getattr(args, "stage_control", None) or ())
    # The timed frames are DLSS's (ABI 74 initialises NGX off the frame and lifts meanwhile).
    if not core.module.stage_control("upscale_wait_ready", True):
        report["error"] = "this module has no upscale_wait_ready"
        return report
    cleanup.callback(core.module.stage_control, "upscale_wait_ready", False)
    module, base = nsp._harness(mode)
    nsp._configure(module, inputs)
    base.SCENE_QML = nsp.SCENE_QML % {b"margin": base.MARGIN}
    first_card = next(line["card"] for line in inputs if "card" in line)
    dpr0 = float(first_card["dpr"])
    widest = SCALES.get(args.scale, (int(math.ceil(first_card["item_size"][0] * dpr0)),
                                     int(math.ceil(first_card["item_size"][1] * dpr0))))
    host_pixels = (max(base.HOST_PIXELS[0], int(math.ceil(widest[0] + 2 * base.MARGIN * dpr0))),
                   max(base.HOST_PIXELS[1], int(math.ceil(widest[1] + 2 * base.MARGIN * dpr0))))
    engine = QQmlEngine()
    from rendering.quick import bootstrap

    host = bootstrap.native_hidden_host(*host_pixels)      # the owner's one host (facts J1)
    cleanup.callback(lambda _app=app, _engine=engine: bootstrap.close_native_hidden_host())
    acquired = cleanup.enter_context(contextlib.ExitStack())
    arena = module.Arena(header["arena"], Path(args.deliveries) / "geometry.bin") if header.get("arena") else None
    if arena is not None:
        acquired.callback(arena.close)
    records = records_path.open("rb")
    acquired.callback(records.close)
    blocks = {"units": [], "whole": []}
    scene = stream = None
    placed_key = programs = None
    timed_key = None
    settings = card = sizes = current = variant = None
    drawn = counted = 0
    warm_drawn = 0
    begin = args.start - args.warm
    names: list = []
    placed_card = None
    started = time.perf_counter()
    try:
        for line in inputs:
            settings = line.get("settings", settings)
            card = line.get("card", card)
            variant = line.get("variant", variant)
            sizes = line.get("sizes", sizes)
            programs = line.get("programs", programs)
            resources.fence_programs(programs)
            if "record" in line:
                offset, size = line["record"]
                records.seek(offset)
                current = records.read(size)
                if len(current) != size:
                    raise ValueError("truncated delivery record; regenerate deliveries")
            if arena is not None and line.get("geometry"):
                arena.apply(line["geometry"])
            if not line["drawn"] or current is None or line["input"] < begin:
                resources.advance(line)
                continue
            shown, shown_sizes = rescale(card, sizes or {}, args.scale)
            key = scene_key(shown, variant, line.get("resource_owner"), programs)
            fresh = scene is None or key != placed_key
            if fresh:
                resources.detach()
                if scene is not None:
                    old_scene, old_stream = scene, stream
                    scene = stream = None
                    with contextlib.ExitStack() as old:
                        old.callback(old_stream.close)
                        old.callback(old_scene.close, app)
                host.set_device_pixel_ratio(float(shown["dpr"]))
                scene = base.Scene(core, engine, host)
                stream = base.Stream()
                placed_key = key
                resources.attach(native_item(scene), line.get("resource_owner"), key[3])
            resources.advance(line)
            entry = {"card": shown, "shown": shown, "settings": rescale_settings(settings, card, shown),
                     "sizes": shown_sizes, "variant": variant}
            placed_card = scene.place(entry, float(shown["dpr"]), stream)
            if fresh:
                prepare(scene)
            if fresh and arena is not None:
                native_item(scene).geometry_arena(arena.name)
            timed = None
            if line["input"] >= args.start:
                if counted and key != timed_key:
                    raise ValueError("cost sampling crossed a program/DPR/item change; select a stable --start/--warm span")
                timed_key = key
                timed = "units" if units_available and counted < COST_SAMPLES else "whole"
                if counted == 0 or units_available and counted == COST_SAMPLES:
                    # A block's edge: the last block's figures drained into it, the switch set, the timer on.
                    host.frames(2)
                    if counted:
                        blocks["units"].extend(host.gpu_samples())
                    core.module.stage_control("time_scene_passes", timed == "units")
                    host.set_gpu_timer(True)
                    host.gpu_samples()
                counted += 1
            stream.publish(current, float(line["input"]))
            native_item(scene).update()
            before = native_item(scene).composite.content_status()
            if before is None:
                raise RuntimeError(f"native cost content status unavailable before input {line['input']}")
            host.frames(1)
            after = native_item(scene).composite.content_status()
            if after is None or after.draws != before.draws + 1:
                raise RuntimeError(f"native cost draw was not recorded exactly once at input {line['input']}: "
                                   f"{before} -> {after}; native_state="
                                   f"{json.dumps(nsp.draw_failure_state(native_item(scene)), default=str)}")
            if timed is not None:
                blocks[timed].extend(host.gpu_samples())
            drawn += 1
            if line["input"] < args.start:
                warm_drawn += 1
            if counted >= (2 if units_available else 1) * COST_SAMPLES:
                break
        host.frames(4)
        blocks["whole"].extend(host.gpu_samples())
        # Units past the timer's per-frame scopes go untimed and are only counted (gpu_timer.h kMaxScopes).
        report["gpu_timer"] = {k: v for k, v in ((host.state().get("driver") or {}).get("gpu_timer") or {}).items()
                               if k != "config"}
        host.set_gpu_timer(False)
        core.module.stage_control("time_scene_passes", False)
        state = native_item(scene).state() if scene is not None else {}
        passes = (state.get("program") or {}).get("passes") or []
        names = [p.get("name") if isinstance(p, dict) else str(p) for p in passes]
        report["error"] = state.get("error") or state.get("failure")
        report["last_refusal"] = state.get("last_refusal")
    finally:
        # Every owner retires even if a preceding close refuses; the outer stack always closes host then instance.
        with contextlib.ExitStack() as retiring:
            retiring.callback(host.frames, 2)
            retiring.callback(acquired.close)
            if stream is not None:
                retiring.callback(stream.close)
            if scene is not None:
                retiring.callback(scene.close, app)
            retiring.callback(core.module.stage_control, "time_scene_passes", False)
    grouped: dict = {}
    per_frame: dict = {}
    for s in blocks["units"]:
        if s.kind != 5:
            continue
        name = names[s.pass_index] if 0 <= s.pass_index < len(names) else "-"
        grouped.setdefault(f"{s.pass_index}:{name}:{GPU_UNIT_PARTS.get(s.part, s.part)}", []).append(
            s.nanoseconds / 1e6)
        per_frame[s.frame] = per_frame.get(s.frame, 0.0) + s.nanoseconds / 1e6
    report["item_pixels"] = None if placed_card is None else [
        int(round(v * float(placed_card["dpr"]))) for v in placed_card["item_size"]]
    report["host_pixels"] = list(host_pixels)
    report["pass_names"] = names
    report["units"] = {key: _stats(values) for key, values in sorted(
        grouped.items(), key=lambda kv: (int(kv[0].split(":")[0]), kv[0]))}
    report["units_sum_per_frame"] = _stats(list(per_frame.values()))
    report["whole_record"] = _stats([s.nanoseconds / 1e6 for s in blocks["whole"] if s.kind == 2])
    report["checks"] = {
        "whole_timed": report["whole_record"]["n"] >= COST_SAMPLES - 4,
        "whole_has_no_unit": not any(s.kind == 5 for s in blocks["whole"]),
        "every_unit_timed": int((report.get("gpu_timer") or {}).get("over_capacity", -1)) == 0,
        "no_error": not report.get("error") and not report.get("last_refusal")}
    if units_available:
        report["checks"].update(units_timed=len(per_frame) >= COST_SAMPLES - 4,
                                units_replace_the_record=not any(s.kind == 2 for s in blocks["units"]))
    report["pass"] = all(report["checks"].values())
    report["warm_drawn"] = warm_drawn
    report["gpu_after"] = bubble_check._gpu_state()
    report["seconds"] = round(time.perf_counter() - started, 1)
    del engine, app
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--deliveries", type=Path, required=True)
    parser.add_argument("--api", choices=("opengl", "vulkan"), required=True)
    parser.add_argument("--scale", choices=("card", *SCALES), default="card")
    parser.add_argument("--start", type=int, default=1200, help="the first timed input (default: 1200, ~13 s in)")
    parser.add_argument("--warm", type=int, default=60,
                        help="raw input span before --start; actual drawn warm inputs are counted in the report")
    parser.add_argument("--stage-control", action="append", default=[],
                        help="a core stage control set on for the run (repeatable; diagnostics, e.g. "
                             "skip_defocus_sprites)")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, default=None,
                        help="the report's folder under the evidence layout (default: print only)")
    args = parser.parse_args(argv)
    report = run(args)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"cost_{args.api}_{args.scale}.json").write_text(json.dumps(report, indent=1, default=str),
                                                                     encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in ("api", "scale", "item_pixels", "pass", "checks", "error",
                                                 "scene_units_available", "scene_units_unavailable_reason",
                                                 "units_sum_per_frame", "whole_record", "seconds")}, default=str))
    return 0 if report.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
