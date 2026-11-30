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

The take plays from its first input (the arena's writes and the records every input); drawing starts ``--warm`` drawn
inputs before ``--start`` (the mode's GPU history: trails, compute state), then COST_SAMPLES drawn frames are timed per
unit (the core's ``time_scene_passes``: each pass, its resolves, mips, computes and chains, by pass name), then the same
count timed whole (the Surface figure, the per-unit control: no unit without the switch). nvidia-smi before and after,
the screens as Qt sees them, nothing kept but the report.
"""
from __future__ import annotations

import argparse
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
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "native" / "core" / "python"))
    from tools.visualizer_replay import native_stream_player as nsp

    api = args.api
    header, inputs, records_path = nsp.read_deliveries(Path(args.deliveries))
    nsp.delivery_presentation(header, args.scale)
    mode = header["mode"]
    report: dict = {"api": api, "mode": mode, "scale": args.scale, "deliveries": str(args.deliveries),
                    "start": args.start, "warm": args.warm, "samples": COST_SAMPLES}
    if api == "opengl":
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(reason="native-stream-cost")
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
    if api == "vulkan" and not core.vulkan_instance(validation=False).get("ok"):
        report["error"] = "the Vulkan instance failed"
        return report
    if not core.module.stage_control("time_scene_passes", False):
        report["error"] = "this module has no time_scene_passes"
        return report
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
    arena = module.Arena(header["arena"], Path(args.deliveries) / "geometry.bin") if header.get("arena") else None
    records = records_path.open("rb")
    blocks = {"units": [], "whole": []}
    scene = stream = None
    settings = card = sizes = current = variant = None
    drawn = counted = 0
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
            if "record" in line:
                offset, size = line["record"]
                records.seek(offset)
                current = records.read(size)
            if arena is not None and line.get("geometry"):
                arena.apply(line["geometry"])
            if not line["drawn"] or current is None or line["input"] < begin:
                continue
            shown, shown_sizes = rescale(card, sizes or {}, args.scale)
            if scene is None:
                host.set_device_pixel_ratio(float(shown["dpr"]))
                scene = base.Scene(core, engine, host)
                stream = base.Stream()
            entry = {"card": shown, "shown": shown, "settings": rescale_settings(settings, card, shown),
                     "sizes": shown_sizes, "variant": variant}
            placed_card = scene.place(entry, float(shown["dpr"]), stream)
            if drawn == 0 and arena is not None:
                scene.mode.geometry_arena(arena.name)
            timed = None
            if line["input"] >= args.start:
                timed = "units" if counted < COST_SAMPLES else "whole"
                if counted in (0, COST_SAMPLES):
                    # A block's edge: the last block's figures drained into it, the switch set, the timer on.
                    host.frames(2)
                    if counted:
                        blocks["units"].extend(host.gpu_samples())
                    core.module.stage_control("time_scene_passes", timed == "units")
                    host.set_gpu_timer(True)
                    host.gpu_samples()
                counted += 1
            stream.publish(current, float(line["input"]))
            scene.mode.update()
            host.frames(1)
            if timed is not None:
                blocks[timed].extend(host.gpu_samples())
            drawn += 1
            if counted >= 2 * COST_SAMPLES:
                break
        host.frames(4)
        blocks["whole"].extend(host.gpu_samples())
        # Units past the timer's per-frame scopes go untimed and are only counted (gpu_timer.h kMaxScopes).
        report["gpu_timer"] = {k: v for k, v in ((host.state().get("driver") or {}).get("gpu_timer") or {}).items()
                               if k != "config"}
        host.set_gpu_timer(False)
        core.module.stage_control("time_scene_passes", False)
        state = scene.mode.state() if scene is not None else {}
        passes = (state.get("program") or {}).get("passes") or []
        names = [p.get("name") if isinstance(p, dict) else str(p) for p in passes]
        report["error"] = state.get("error") or state.get("failure")
        report["last_refusal"] = state.get("last_refusal")
    finally:
        records.close()
        core.module.stage_control("time_scene_passes", False)
        if scene is not None:
            scene.close(app)
        if stream is not None:
            stream.close()
        if arena is not None:
            arena.close()
        host.frames(2)
        bootstrap.close_native_hidden_host()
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
        "units_timed": len(per_frame) >= COST_SAMPLES - 4,
        "whole_timed": report["whole_record"]["n"] >= COST_SAMPLES - 4,
        "units_replace_the_record": not any(s.kind == 2 for s in blocks["units"]),
        "whole_has_no_unit": not any(s.kind == 5 for s in blocks["whole"]),
        "every_unit_timed": int((report.get("gpu_timer") or {}).get("over_capacity", -1)) == 0,
        "no_error": not report.get("error") and not report.get("last_refusal")}
    report["pass"] = all(report["checks"].values())
    report["gpu_after"] = bubble_check._gpu_state()
    report["seconds"] = round(time.perf_counter() - started, 1)
    if api == "vulkan":
        report["teardown"] = core.destroy_vulkan_instance()
    del engine, app
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--deliveries", type=Path, required=True)
    parser.add_argument("--api", choices=("opengl", "vulkan"), required=True)
    parser.add_argument("--scale", choices=("card", *SCALES), default="card")
    parser.add_argument("--start", type=int, default=1200, help="the first timed input (default: 1200, ~13 s in)")
    parser.add_argument("--warm", type=int, default=60, help="drawn inputs before --start (the mode's GPU history)")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, default=None,
                        help="the report's folder under the evidence layout (default: print only)")
    args = parser.parse_args(argv)
    report = run(args)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"cost_{args.api}_{args.scale}.json").write_text(json.dumps(report, indent=1, default=str),
                                                                     encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in ("api", "scale", "item_pixels", "pass", "checks", "error",
                                                 "units_sum_per_frame", "whole_record", "seconds")}, default=str))
    return 0 if report.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
