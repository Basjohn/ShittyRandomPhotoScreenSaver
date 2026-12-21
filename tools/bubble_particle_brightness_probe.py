"""Isolated Bubble ambient radiance and final-pixel sweep through the hidden native product route.

No visible window, playback, reference writes, env configuration or synthetic clock owner. A diagnostic-only held
production envelope and one centred particle isolate emission from population, transport, hero masks and water.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def checked_gain(value):
    from core.settings.visualizer_mode_settings import require_mode_settings

    gain = float(value)
    control = require_mode_settings("bubble").control("bubble_particle_glow_brightness")
    if not math.isfinite(gain) or not control.low <= gain <= control.high:
        raise argparse.ArgumentTypeError(f"gain must be finite and in [{control.low}, {control.high}]")
    return gain


def preset_index(value):
    index = int(value)
    if index < 0:
        raise argparse.ArgumentTypeError("preset index must be nonnegative")
    return index


def loud_walk_points():
    """Six identical rest records, a 48-step subpixel walk across one texel, then six identical rest records."""
    base = held_point(3.0, 1.0)
    for index in range(60):
        offset = 0.0 if index < 6 else (index - 6) / 47.0 if index < 54 else 1.0
        yield base, offset


def held_point(intensity: float, envelope: float, *, reactivity: float = 3.0) -> tuple[float, ...]:
    """Production ambient emitter with one held, centred dot; envelope dynamics are deliberately not advanced."""
    from widgets.spotify_visualizer.bubble_ambient import BubbleAmbientSimulation, MAX_PARTICLES

    settings = {
        "bubble_microbubble_density": 0.0, "bubble_particle_density": 1.0 / MAX_PARTICLES,
        "bubble_particle_glow": True, "bubble_particle_glow_intensity": float(intensity),
        "bubble_particle_glow_reactivity": float(reactivity), "bubble_microbubble_size": 4.0,
        "bubble_particle_size": 4.0, "bubble_drift_direction": "none", "bubble_stream_direction": "none",
        "bubble_drift_amount": 0.0, "bubble_drift_speed": 0.0, "bubble_drift_frequency": 0.0,
    }
    simulation = BubbleAmbientSimulation()
    simulation.advance(0.0, settings, resolved_stream_velocity=0.0, small_bubble_breathing=envelope)
    assert len(simulation._particles) == 1
    dot = simulation._particles[0]
    dot.x = dot.y = 0.5
    dot.size_factor = dot.opacity = 1.0
    simulation._glow_envelope = float(envelope)
    return simulation.advance(0.0, settings, resolved_stream_velocity=0.0, small_bubble_breathing=envelope)


def linear_rgb(pixels):
    import numpy as np

    rgb = pixels[..., :3].astype(np.float64) / 255.0
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def measures(rgb, *, core_radius: float):
    import numpy as np

    rgb = np.asarray(rgb, dtype=np.float64)[..., :3]
    y, x = np.indices(rgb.shape[:2])
    radius = np.hypot(x + 0.5 - rgb.shape[1] / 2.0, y + 0.5 - rgb.shape[0] / 2.0)
    luma = rgb @ np.array((0.2126, 0.7152, 0.0722))
    core = radius <= core_radius
    return {
        "integrated_luminance": float(luma.sum()), "core_luminance": float(luma[core].sum()),
        "halo_luminance": float(luma[~core].sum()), "peak_luminance": float(luma.max()),
        "peak_rgb": [float(v) for v in rgb.reshape(-1, 3).max(axis=0)],
        "support_pixels": int(np.count_nonzero(luma > 0)),
        "finite": bool(np.isfinite(rgb).all()),
    }


def target_arrays(mode, host):
    import numpy as np

    mode.read_targets()
    mode.update()
    deadline = time.monotonic() + 10.0
    targets = None
    while targets is None and time.monotonic() < deadline:
        host.frames(1)
        targets = mode.target_pixels()
    if targets is None:
        raise RuntimeError("native ambient target readback did not complete")
    out = {}
    for target in targets:
        if target["name"] not in ("ambient.coverage", "ambient.light"):
            continue
        dtype = np.float16 if target["format"].lower() == "rgba16f" else np.uint8
        width, height = target["size"]
        content_width, content_height = target["content"]
        rows = np.frombuffer(target["data"], dtype=dtype).reshape(height, width, 4)
        out[target["name"]] = rows[height - content_height:, :content_width].copy()
    if set(out) != {"ambient.coverage", "ambient.light"}:
        raise RuntimeError(f"missing native ambient attachments: {tuple(out)}")
    return out


def run(out: Path, *, backend: str = "vulkan", size: int = 512, neutral: bool = False, gain: float = 1.0, preset: int | None = None, loud_walk: bool = False, roundtrip: bool = False) -> dict:
    import numpy as np
    from PIL import Image

    gain = checked_gain(gain)
    if preset is not None:
        preset = preset_index(preset)
    out.mkdir(parents=True, exist_ok=True)
    from tools.visualizer_live_check import isolate_profile_paths
    isolate_profile_paths(out)
    if preset is not None:
        from core.settings.visualizer_presets import get_presets
        catalogue = get_presets("bubble")
        if preset >= len(catalogue) or catalogue[preset].is_custom:
            raise ValueError("preset index must name an authored preset, not Custom")
    from rendering.quick import bootstrap
    bootstrap.configure_quick_graphics(reason="bubble-brightness-probe", backend=backend)
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication(["bubble-brightness-probe"])
    from tools.tool_backend import start_tool_backend

    start_tool_backend()
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture, reserve_hidden_host
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from widgets.spotify_visualizer.render_state import BubbleFrame, freeze_render_fields

    reserve_hidden_host(size, size)
    capture = NativeFrameCapture()
    values = dict(resolve_visualizer_activation_payload({"mode": "bubble"}, mode="bubble").resolved_config)
    values.update(bubble_particle_color=(180, 180, 180, 255) if neutral else (96, 196, 255, 255), bubble_particle_glow=True,
                  bubble_particle_glow_spread=1.0, bubble_ghosting_enabled=False, rainbow_enabled=False,
                  bubble_gradient_direction="top")
    values["bubble_particle_glow_brightness"] = float(gain)
    presentation = studio_presentation("bubble", (float(size), float(size)), None, (), dpr=1.0)
    identity = CaptureIdentity("bubble")
    revision = 0
    report = {"backend": backend, "size": [size, size], "colour": values["bubble_particle_color"],
              "gain": gain, "presentation": "baseline 1.5 aspect held in square host; lower backing is black",
              "diameter": 4.0, "core_measure_radius_px": 2.0, "cases": []}

    def draw(point, water):
        nonlocal revision
        revision += 1
        parameters = dict(values, bubble_gradient_light=water, bubble_gradient_dark=water)
        frame = BubbleFrame(ambient_points=point, parameters=freeze_render_fields(parameters))
        rows = capture.capture(studio_snapshot(frame, presentation, revision), identity, (size, size), dpr=1.0)
        # Read the held record while visible, then hide again; no new simulation or publication.
        capture._root.setVisible(True)
        try:
            targets = target_arrays(capture.route._content.item, capture._host)
        finally:
            capture._root.setVisible(False)
        return rows, targets

    try:
        if roundtrip:
            from tools.visualizer_replay.native_record_identity import DeliveryStream, NativeBlocks, MODES

            delivery = DeliveryStream(out / "deliveries", "bubble")
            block_packer = NativeBlocks(MODES["bubble"], bootstrap.native_core())
            programs = 1
            point = held_point(3.0, 1.0)
            water = (8, 12, 20, 255)
            values["bubble_particle_glow_brightness"] = 1.0
            first, _ = draw(point, water)
            item = capture.route._content.item
            original_program = item.program

            def counted_program(*args, **kwargs):
                nonlocal programs
                programs += 1
                return original_program(*args, **kwargs)

            item.program = counted_program
            try:
                for index, (name, brightness, enabled, quiet, expected_programs) in enumerate((
                        ("unity", 1.0, True, False, 1), ("boosted", 4.0, True, False, 2),
                        ("interior", 2.5, True, False, 2), ("quiet", 2.5, True, True, 2),
                        ("loud", 2.5, True, False, 2), ("disabled", 4.0, False, False, 3),
                        ("returned", 1.0, True, False, 3))):
                    values.update(bubble_particle_glow_brightness=brightness, bubble_particle_glow=enabled)
                    drawn_point = (*point[:4], 0.0, point[5]) if quiet else point
                    pixels, _ = draw(drawn_point, water)
                    content = capture.route._content
                    native = {"drawn": True, "record": content.encode(capture.route._snapshot)[0],
                              "settings": capture.route._settings, "card": capture.route._card,
                              "sizes": dict(content._sizes), "variant": content._program_variant,
                              "resource_owner": 1, "programs": {"1": programs}}
                    delivery.add(index, native)
                    assert programs == expected_programs, (name, programs, expected_programs)
                    assert native["variant"] is (True if enabled and brightness > 1.0 else None)
                    assert ("uGlowBrightness" in native["settings"]) == (native["variant"] is True)
                    blocks, sources = block_packer.native_blocks(native["record"], native["settings"],
                        native["card"], native["sizes"], native["variant"])
                    assert (sources.get("uGlowBrightness") == "settings") == (native["variant"] is True)
                    brightness_layout = block_packer.layouts["bubble_ambient_points"].get("uGlowBrightness")
                    assert (brightness_layout is not None) == (native["variant"] is True)
                    if brightness_layout is not None:
                        import struct

                        assert struct.unpack_from("<f", blocks["bubble_ambient_points"], brightness_layout[0])[0] == brightness
                    if name == "returned":
                        assert np.array_equal(pixels, first), "unity round trip changed native pixels"
                    Image.fromarray(pixels).save(out / f"{name}.png")
                    report["cases"].append({"case": name, "gain": brightness, "enabled": enabled,
                                            "quiet": quiet, "program_calls": programs,
                                            "variant": native["variant"],
                                            "block_sha256": {name: hashlib.sha256(data).hexdigest()
                                                             for name, data in blocks.items() if data is not None},
                                            "brightness_source": sources.get("uGlowBrightness"),
                                            "brightness_layout": brightness_layout,
                                            "sha256": hashlib.sha256(pixels.tobytes()).hexdigest()})
            finally:
                item.program = original_program
                delivery.close()
        for water_name, water in (() if preset is not None or roundtrip else (("dark", (8, 12, 20, 255)), ("bright", (128, 145, 160, 255)))):
            # Warm once with an ambient point so both readable attachments exist even at zero emission.
            base, _ = draw((0.5, 0.5, 4.0, 0.0, 0.0, 1.0), water)
            baseline_linear = linear_rgb(base)
            cases = [(f"record_{glow:g}", (0.5, 0.5, 4.0, 1.0, glow, 1.0), {"record_glow": glow})
                     for glow in (0.0, 1.0, 3.0, 6.0)]
            cases += [(f"i{intensity:g}_e{envelope:g}", held_point(intensity, envelope),
                       {"intensity": intensity, "held_envelope": envelope, "reactivity": 3.0})
                      for intensity in (0.0, 1.0, 3.0) for envelope in (0.0, 0.25, 0.5, 1.0)]
            if loud_walk:
                cases = [(f"loud_{index:03}", (point[0] + offset / size, *point[1:]),
                          {"loud_walk_index": index, "offset_px": offset, "held_envelope": 1.0})
                         for index, (point, offset) in enumerate(loud_walk_points())]
            for name, point, inputs in cases:
                pixels, targets = draw(point, water)
                light = targets["ambient.light"]
                item = {"case": f"{water_name}_{name}", "water": water, **inputs, "point": point,
                        "content_size": [light.shape[1], light.shape[0]],
                        "sha256": hashlib.sha256(pixels.tobytes()).hexdigest(),
                        "radiance_sha256": hashlib.sha256(light.tobytes()).hexdigest(),
                        "radiance": measures(light, core_radius=2.0),
                        "visible_above_water": measures(np.maximum(0.0, linear_rgb(pixels[:light.shape[0], :light.shape[1]]) - baseline_linear[:light.shape[0], :light.shape[1]]),
                                                         core_radius=2.0)}
                report["cases"].append(item)
                Image.fromarray(pixels).save(out / f"{water_name}_{name}.png")
                cy, cx = (light.shape[0] // 2, light.shape[1] // 2)
                Image.fromarray(pixels[cy - 64:cy + 64, cx - 64:cx + 64]).save(
                    out / f"{water_name}_{name}_crop.png")
                np.savez_compressed(out / f"{water_name}_{name}_targets.npz", **targets)
        if preset is not None:
            from ui.studio.registry import create_adapter
            from core.settings.visualizer_presets import get_presets, get_preset_file_path
            values = dict(resolve_visualizer_activation_payload({"mode": "bubble", "preset_bubble": preset},
                                                                 mode="bubble").resolved_config)
            # Deliberate opt-in for a bright preset whose authored ambient glow can be off; no preset file is edited.
            values["bubble_particle_glow"] = True
            values["bubble_particle_glow_brightness"] = gain
            report["preset"] = {"index": preset, "name": get_presets("bubble")[preset].name,
                                "glow_explicitly_enabled": True, "values": values}
            path = get_preset_file_path("bubble", preset)
            report["preset"]["author_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest() if path else None
            evaluator = create_adapter("bubble").create_evaluator()
            evaluator.select(evaluator.fixtures()[0].id)
            try:
                for index, seconds in enumerate((0.5, 1.0, 1.5, 2.0)):
                    frame = evaluator.evaluate(seconds, values)
                    snapshot = studio_snapshot(frame, presentation, index + 1)
                    pixels = capture.capture(snapshot, identity, (size, size), dpr=1.0)
                    name = f"preset_{preset}_{index}"
                    Image.fromarray(pixels).save(out / f"{name}.png")
                    report["cases"].append({"case": name, "time_s": seconds,
                                            "sha256": hashlib.sha256(pixels.tobytes()).hexdigest(),
                                            "point_bytes_sha256": hashlib.sha256(np.asarray(
                                                snapshot.logical.mode_state.ambient_points, dtype=np.float32).tobytes()).hexdigest()})
            finally:
                evaluator.release()
        core = bootstrap.native_core()
        report["module"] = {"path": str(core.path), "sha256": hashlib.sha256(core.path.read_bytes()).hexdigest(),
                            "abi": core.abi, "info": dict(core.info)}
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    finally:
        capture.close()
        bootstrap.close_native_hidden_host()


def main(argv=None):
    from tools import evidence_media
    from tools.artifact_paths import evidence_arg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=evidence_arg, required=True)
    parser.add_argument("--backend", choices=("opengl", "vulkan"), default="vulkan")
    parser.add_argument("--neutral", action="store_true")
    parser.add_argument("--gain", type=checked_gain, default=1.0)
    parser.add_argument("--preset", type=preset_index, help="zero-based live preset, real evaluator instead of isolated sweep")
    parser.add_argument("--loud-walk", action="store_true", help="held loud rest/subpixel-walk/rest diagnostic")
    parser.add_argument("--roundtrip", action="store_true", help="same-item unity/boost/interior/quiet/disabled/unity and replay deliveries")
    args = parser.parse_args(argv)
    if sum((args.preset is not None, args.loud_walk, args.roundtrip)) > 1:
        parser.error("--preset, --loud-walk and --roundtrip are mutually exclusive")
    destination = args.out
    # The stills (PNG) and the report are written into owner scratch and published to --out when the run succeeds.
    evidence_media.redirect_output(args, "out", "bubble_particle_brightness_probe")
    try:
        report = run(args.out, backend=args.backend, neutral=args.neutral, gain=args.gain, preset=args.preset,
                     loud_walk=args.loud_walk, roundtrip=args.roundtrip)
    except BaseException:
        evidence_media.finish(1)
        raise
    evidence_media.finish(0)
    print(json.dumps({"out": str(destination), "cases": len(report["cases"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
