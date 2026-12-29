"""Concrete Rain's framed camera: a small orbit round the near road (``Docs/Tasks/Design/Concrete_Rain.md``).

There is one camera for every street (``concrete_rain_streets``): each is set down before it with its own home view where
the first one's is, so the same settings move the view alike in all of them.

The street is a stage of real parts on one side and dark cards behind them, so the view may only turn as far as that
holds: every bound of it is a constant here and nowhere else, to be widened once more of the street is built.

The shared framed camera (``framed_camera``) looks along -z with z toward the eye; the street's own space looks along
+z, and its pitch is counted downward. ``street_view`` is the one place that turns the one into the other.
"""
from __future__ import annotations

import math
from collections.abc import Mapping

from core.settings import framed_camera as fc
from core.settings.concrete_rain_streets import NAMES, STREETS

#: The home view in the first street's space: the eye (metres), its pitch down (radians) and its focal length in widths.
HOME_EYE = STREETS[NAMES[0]].eye
HOME_PITCH = STREETS[NAMES[0]].pitch
HOME_FOCAL = 0.72
#: How far the orbit goes to each side and up and down, how near and far the eye comes, how far the view may be moved.
YAW_LIMIT_DEG = 12.0
PITCH_LIMIT_DEG = 4.0
DOLLY_RANGE = (0.85, 1.2)
PAN_LIMIT = 0.1
#: Metres from the home eye to what it turns about: the wet road between the grate and the crosswalk.
ORBIT_DISTANCE = 5.0
FOV_RANGE = (30.0, 55.0)
#: One unit of turn or tilt is ten degrees.
UNIT_DEG = 10.0
TURN_RANGE = (-YAW_LIMIT_DEG / UNIT_DEG, YAW_LIMIT_DEG / UNIT_DEG)
TILT_RANGE = (-PITCH_LIMIT_DEG / UNIT_DEG, PITCH_LIMIT_DEG / UNIT_DEG)

SPEC = fc.FramedCameraSpec(
    prefix="concrete_rain_",
    pivot=(HOME_EYE[0], HOME_EYE[1] - ORBIT_DISTANCE * math.sin(HOME_PITCH), -ORBIT_DISTANCE * math.cos(HOME_PITCH)),
    orbit_distance=ORBIT_DISTANCE, pitch_base_degrees=-math.degrees(HOME_PITCH), pitch_span_degrees=UNIT_DEG,
    yaw_span=math.radians(UNIT_DEG), tilt_range=TILT_RANGE,
    # Where the eye itself may stand: over the road, off the ground, before the grate and the wall at the left.
    eye_center=(1.25, 1.15, 0.1), eye_half=(1.55, 0.85, 1.3), clearance=0.2, offset_scale=(1.0, 1.0, 1.0),
    travel_speed=0.6, fov_range=FOV_RANGE, lens_over_content=False, sight_hook="core.settings.concrete_rain_camera:sight")


def street_view(values: Mapping[str, object], aspect: float, aperture: float = 1.0) -> tuple[tuple[float, ...],
                                                                                           tuple[float, ...]]:
    """The admitted camera in the street's space for a card of ``aspect``: (eye x, y, z, focal length in widths) and
    (yaw, pitch down), as ``u_street_eye`` and ``u_street_aim`` hold them."""
    axes, eye, _offset = fc.resolve_camera_frame(SPEC, values)
    tan_x, _tan_y = fc.viewport_tangents(float(values[SPEC.key("camera_fov")]), aspect, aperture, SPEC.fov_range)
    back = axes[6:9]
    yaw, pitch = math.atan2(-back[0], back[2]), math.asin(max(-1.0, min(1.0, back[1])))
    street = STREETS[str(values[SPEC.key("street")])]
    across, away = eye[0] - HOME_EYE[0], -eye[2] - HOME_EYE[2]
    right, ahead = (math.cos(street.yaw), -math.sin(street.yaw)), (math.sin(street.yaw), math.cos(street.yaw))
    return ((street.eye[0] + across * right[0] + away * ahead[0], street.eye[1] + eye[1] - HOME_EYE[1],
             street.eye[2] + across * right[1] + away * ahead[1], 0.5 / tan_x),
            (street.yaw + yaw, street.pitch + pitch - HOME_PITCH))


def sight(values: Mapping[str, object], _axes, _eye, _across: float, upward: float) -> float | None:
    """How far ahead the road lies there; None over the horizon. The lens is shifted, not tipped (``concrete_view``), so
    that is counted along the level."""
    eye, (_yaw, down) = street_view(values, 1.0)
    falls = math.tan(down) - upward
    return eye[1] / falls if falls > 1e-6 else None


__all__ = ["DOLLY_RANGE", "FOV_RANGE", "HOME_EYE", "HOME_FOCAL", "HOME_PITCH", "ORBIT_DISTANCE", "PAN_LIMIT",
           "PITCH_LIMIT_DEG", "SPEC", "TILT_RANGE", "TURN_RANGE", "YAW_LIMIT_DEG", "sight", "street_view"]
