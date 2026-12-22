#!/usr/bin/env python3
"""Bounded, Qt-free EB camera/near-layer discontinuity probe on authored presets chosen per run.

    py -3.14 tools/visualizer_replay/extruded_bubble_projection_gate_probe.py
    py -3.14 tools/visualizer_replay/extruded_bubble_projection_gate_probe.py --json
    py -3.14 tools/visualizer_replay/extruded_bubble_projection_gate_probe.py \
        --visualizer-preset extruded_bubble=2 --visualizer-preset extruded_bubble=4

The presets are run options (``MODE=N``, N the number Settings shows); without one, the mode's default.

Mirrors the declared pinhole projection, tangent-cone silhouette and sceneNearCircle
primitive's authored focus component; footprint protection can supersede this scalar
gate and is tested natively. Checks source signatures before reporting. It does NOT render the full
scene, establish cause of a particular live judder, or accept any visual behavior.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def silhouette_aspect(angle_deg: float, *, fov_y_degrees=45.0, sphere_radius=0.4, distance=10.0, frame=(1600, 900), samples=1440):
    """Sample tangent rays to a physical sphere, project through production's FOV and convert to pixels."""
    assert 0 < sphere_radius < distance
    angle = math.radians(angle_deg)
    alpha = math.asin(sphere_radius / distance)
    axis = (math.sin(angle), 0.0, -math.cos(angle))
    sideways = (math.cos(angle), 0.0, math.sin(angle))
    tan_y = math.tan(math.radians(fov_y_degrees) / 2.0)
    tan_x = tan_y * frame[0] / frame[1]
    bounds = [float('inf'), float('-inf'), float('inf'), float('-inf')]
    for i in range(samples):
        p = 2.0 * math.pi * i / samples
        ray = [axis[k] * math.cos(alpha) + math.sin(alpha) * (sideways[k] * math.cos(p)
               + (1.0 if k == 1 else 0.0) * math.sin(p)) for k in range(3)]
        xx = (ray[0] / -ray[2] / tan_x + 1.0) * frame[0] * 0.5
        yy = (ray[1] / -ray[2] / tan_y + 1.0) * frame[1] * 0.5
        bounds = [min(bounds[0], xx), max(bounds[1], xx), min(bounds[2], yy), max(bounds[3], yy)]
    return {"off_axis_degrees": angle_deg,
            "pixel_width": round(bounds[1]-bounds[0], 4),
            "pixel_height": round(bounds[3]-bounds[2], 4),
            "width_to_height": round((bounds[1]-bounds[0]) / (bounds[3]-bounds[2]), 5)}


def near_circle(front_depth: float, focus: float, aperture: float, pixel_scale: float):
    """Exact scalar algebra of sceneNearCircle in scene3d_spheres.py."""
    return pixel_scale * (aperture / 3.0) * max(focus-front_depth, 0.0) / max(front_depth, 2.5)


# The looks this probe measures are run options, never named in code (presets are authored, mutable content):
# ``--visualizer-preset MODE=N`` with N the number Settings shows (1-based), as tools/onboarding_preview_foundry.py
# also takes it. Without one, the mode's default (its first preset) is measured.
DEFAULT_MODE = "extruded_bubble"


def parse_selection(values: list[str] | None) -> list[tuple[str, int]]:
    """``MODE=N`` options -> [(mode, N)] in the order given; one mode may be measured at several numbers."""
    from tools.onboarding_preview_foundry import parse_preset_choices

    selection: list[tuple[str, int]] = []
    for value in values or ():
        for mode, number in parse_preset_choices([value]).items():
            if not isinstance(number, int):
                raise ValueError(f"--visualizer-preset expects MODE=N with N >= 1, got {value!r}")
            selection.append((mode, number))
    return selection or [(DEFAULT_MODE, 1)]


def parameters(mode: str, number: int) -> tuple[str, dict]:
    """(preset display name, resolved settings) of preset ``number`` of ``mode``, through the preset owner.

    A number past the mode's catalogue is this run's own choice, so it fails loudly."""
    from core.settings import visualizer_presets as vp

    if not 1 <= number <= vp.get_custom_preset_index(mode):
        raise LookupError(f"{mode} has no preset {number} in the curated catalogue")
    activation = vp.resolve_visualizer_activation_payload({"mode": mode, f"preset_{mode}": number - 1}, mode=mode)
    return activation.preset_name, activation.resolved_config


def check_owners():
    scene = (ROOT / "rendering/gl_programs/extruded_bubble_scene.py").read_text(encoding="utf-8")
    spheres = (ROOT / "rendering/gl_programs/scene3d_spheres.py").read_text(encoding="utf-8")
    # The assembler and the GLSL modules its bodies live in.
    programs = ROOT / "rendering/gl_programs"
    shaders = "\n".join(path.read_text(encoding="utf-8") for path in
                        [programs / "extruded_bubble_program.py", *sorted(programs.glob("extruded_bubble_*_glsl.py"))])
    # The Python renderer is gone (5a023f75b): the native values are the owner of the camera, lens shift and near CoC
    # (the terms module keeps LENS_SHIFT).
    renderer = (ROOT / "rendering/native/extruded_bubble_values.py").read_text(encoding="utf-8")
    terms = (ROOT / "rendering/quick/visualizer/implementations/extruded_bubble.py").read_text(encoding="utf-8")
    assert "FOV_Y_DEGREES = 45.0" in scene
    # The camera is the scene's one assembly (``parameter_camera``, N0.4), the physical camera at the
    # authored lens with the surface bound from the light type.
    assert 'parameter_camera(parameters, card_w / card_h' in renderer   # the card's aspect (a scaled scene keeps it)
    assert 'fov_y_degrees=float(_p(parameters, "camera_fov")),' in scene
    assert 'surface_bound=_LIGHT_TYPES[str(_p(parameters, "light_type"))] == "surface"' in scene
    assert 'return physical_camera(' in scene
    assert 'camera_look_pan(' not in renderer
    assert 'uEye' in shaders and 'aSphere.xyz - uEye' in shaders
    assert 'LENS_SHIFT: tuple[float, float] = (0.0, 0.0)' in terms and 'shift = tuple(float(v) for v in eb.LENS_SHIFT)' in renderer
    assert "float sceneNearCircle(float frontDepth, float focus, float aperture, float pixelScale)" in spheres
    assert "sceneNearCircle(depth - sphere.w, focus, aperture, circleScale)" in shaders
    assert "ebLens(vec4(centre, aLensRadius), uProjection, uFrameSize," in shaders
    assert "bool near_ = aExtra.y < 0.5 && coc > 1.5;" in shaders
    assert "(coc > 1.5) != (uNearLayer > 0.5)" in shaders  # clusters too
    assert 'near_coc, near_max = 22.0 * card_optical / 941.0' in renderer   # the near layer's, on the card (e7e8ada2b)


def inspect(selection: list[tuple[str, int]] | None = None):
    check_owners()
    projection = [silhouette_aspect(a) for a in (0, 15, 30, 40)]
    # Compare the same pixel position with the narrower DEFAULT FOV and the
    # previous wide FOV: the off-axis ray angles are different. At the same
    # FIXED angle a rectilinear projection's elongation is independent of FOV.
    fov_comparison = {}
    for fov in (62.0, 45.0):
        xy = 0.75  # 75% of the positive half-width from centre
        angle = math.degrees(math.atan(xy * (1600 / 900) * math.tan(math.radians(fov) / 2.0)))
        result = silhouette_aspect(angle, fov_y_degrees=fov)
        fov_comparison[f"FOV{int(fov)}"] = {"screen_half_width_fraction": xy,
                                            "off_axis_degrees": round(angle, 4),
                                            "width_to_height": result["width_to_height"]}
    gates = {}
    for mode, number in selection or parse_selection(None):
        preset_name, p = parameters(mode, number)
        focus = 2.5+3*float(p[f'{mode}_focus'])
        aperture = 0.3+2.7*float(p[f'{mode}_aperture'])
        # 941px tall, scene camera scale=1; threshold invert when front depth >=2.5.
        scale = 22.0
        factor = scale * aperture / 3.0
        critical = focus * factor/(factor+1.5)
        assert critical >= 2.5 and abs(near_circle(critical, focus, aperture, scale) - 1.5) < 1e-9
        # Physical centre held fixed, changing true bubble size +/- 2% about r=1.
        depth = critical + 1.0
        states = [{"physical_radius": round(r, 3),
                   "circle_px": round(near_circle(depth-r, focus, aperture, scale), 4),
                   "focus_component_above_gate": near_circle(depth-r, focus, aperture, scale) > 1.5}
                  for r in (0.98, 1.0, 1.02)]
        gates[f'{mode}={number}'] = {"preset_name": preset_name,
                            "focus": round(focus, 4), "aperture": round(aperture, 4),
                            "critical_front_depth": round(critical, 5),
                            "held_centre_depth": round(depth, 5), "states": states}
    return {"claim_scope": "analytic geometry and focus component only; footprint protection can supersede this gate; not native pixels or judder causation",
            "projection": projection, "fov_comparison": fov_comparison, "near_layer_gate": gates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--visualizer-preset', action='append', metavar='MODE=N',
                        help='a preset to measure, by the number Settings shows (repeatable; default: '
                             f'{DEFAULT_MODE}=1, the mode\'s default)')
    args = parser.parse_args()
    try:
        selection = parse_selection(args.visualizer_preset)
    except ValueError as exc:
        parser.error(str(exc))
    result = inspect(selection)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('Physical sphere under 45-degree default rectilinear EB camera, 1600x900:')
        for item in result['projection']:
            print(f" off-axis {item['off_axis_degrees']:2d} deg: {item['width_to_height']:.4f} horizontal:vertical pixel span")
        for key, value in result['fov_comparison'].items():
            print(f" screen x=75% of half-width: {key} at {value['off_axis_degrees']:.2f}° from centre -> "
                  f"{value['width_to_height']:.3f}:1 aspect")
        for slot, item in result['near_layer_gate'].items():
            print(f" {slot} ({item['preset_name']}): CoC 1.5px boundary at front depth {item['critical_front_depth']:.4f},"
                  f" focus {item['focus']:.3f}, aperture {item['aperture']:.3f}")
            for state in item['states']:
                print(f"  radius {state['physical_radius']:.2f} -> CoC {state['circle_px']:.4f} px"
                      f" -> focus component {'above' if state['focus_component_above_gate'] else 'below'} gate (footprint may override)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
