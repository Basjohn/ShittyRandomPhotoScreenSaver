"""Extruded Bubble's framed camera: the first ``FramedCameraSpec`` of the shared standard (``framed_camera``).

The world stays fixed. A three-unit water clearance bounds the actual eye, not
the offset slider: it preserves the canonical home and guarantees at least that
much populated-domain path in every direction. This is geometry, not a promise
of perceptual density or readable subpixel materials.
"""
from __future__ import annotations

from collections.abc import Mapping

from core.constants.extruded_bubble_world import WORLD_CENTER, WORLD_HALF, WATER_SURFACE_Y
from core.extruded_shelf import SHELF_HEIGHT, SHELF_RISE, on_shelf
from core.settings import framed_camera as fc

ORBIT_DISTANCE = 15.0
ORBIT_PIVOT = WORLD_CENTER
CAMERA_CLEARANCE = 3.0
SEEN_THROUGH = 2.0 * ORBIT_DISTANCE     # what stands farther away is lost in the water

SPEC = fc.FramedCameraSpec(
    prefix='extruded_bubble_', pivot=ORBIT_PIVOT, orbit_distance=ORBIT_DISTANCE,
    # Looking up toward the surface by an authored 16 degrees; tilt +-0.5 pitches +-45 degrees beyond it.
    pitch_base_degrees=16.0, pitch_span_degrees=90.0, yaw_span=fc.math.pi, tilt_range=(-0.5, 0.5),
    eye_center=WORLD_CENTER, eye_half=WORLD_HALF, clearance=CAMERA_CLEARANCE, offset_scale=WORLD_HALF,
    travel_speed=5.5, surface_ceiling=WATER_SURFACE_Y - .5,
    surface_bound_hook='core.settings.extruded_bubble_camera:surface_bound', context_suffixes=('light_type',),
    open_world=True, lens_over_content=False, sight_hook='core.settings.extruded_bubble_camera:sight')
CAMERA_INPUT_KEYS = SPEC.input_keys


def surface_bound(values: Mapping[str, object]) -> bool:
    return values['extruded_bubble_light_type'] == 'Sunlit Surface'


def sight(values: Mapping[str, object], axes, eye, across: float, upward: float) -> float | None:
    """How far ahead the water's surface (where the light or the ice shows it) or the shelf stands; None elsewhere, and
    where the water hides it: what one takes hold of there drifts nearer, and is not asked."""
    way = tuple(across * axes[i] + upward * axes[3 + i] - axes[6 + i] for i in range(3))
    met = []
    if surface_bound(values) and way[1] > 0.0:
        met.append((WATER_SURFACE_Y - eye[1]) / way[1])
    if on_shelf(values):
        along_x, along_z = SHELF_RISE
        over = eye[1] - (SHELF_HEIGHT - 5.0 * along_z + along_x * eye[0] + along_z * eye[2])
        falls = along_x * way[0] + along_z * way[2] - way[1]
        if over > 0.0 and falls > 0.0:
            met.append(over / falls)
    return min((far for far in met if far <= SEEN_THROUGH), default=None)


def camera_axes(turn: float, tilt: float) -> tuple[float, ...]:
    return fc.camera_axes(SPEC, turn, tilt)


def camera_baseline(turn: float, tilt: float, scale: float = 1., pan_x: float = 0., pan_y: float = 0.,
                    fov_y_degrees: float = 45., surface_bound: bool = True, *, axes=None):
    """Orbit/pan reference before the independent XYZ offset; never a second eye."""
    return fc.camera_baseline(SPEC, turn, tilt, scale, pan_x, pan_y, fov_y_degrees,
                              SPEC.surface_ceiling if surface_bound else None, axes=axes)


def resolve_camera_position(turn: float, tilt: float, scale: float = 1., pan_x: float = 0., pan_y: float = 0.,
                            fov_y_degrees: float = 45., position_offset=(0., 0., 0.),
                            surface_bound: bool = True, *, axes=None):
    """Return bounded world eye AND its effective existing normalized offset."""
    return fc.resolve_camera_position(SPEC, turn, tilt, scale, pan_x, pan_y, fov_y_degrees, position_offset,
                                      SPEC.surface_ceiling if surface_bound else None, axes=axes)


def admit_camera_parameters(parameters: Mapping[str, object]) -> tuple[float, float, float]:
    """Joint admission; caller supplies the complete existing camera settings."""
    return fc.admit_camera_parameters(SPEC, parameters)
