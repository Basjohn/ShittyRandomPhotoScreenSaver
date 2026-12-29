"""The one way a framed 3D Visualizer is panned: the picture follows the pointer (operator, 29 Dec 2026).

The held right button, Alt and the right button (``engine/visualizer_view.py``) and the Studio's viewport
(``ui/studio/controller.py``) take hold of a place when the button goes down (``take_hold``) and carry it with every
step of the pointer (``carried``); ``scene_pan_delta`` is the rule between them. How far away the thing under the pointer
is, is worked out once, at the press, from the scene's own geometry where its camera's spec can say (``sight_hook``), else
from the point one turns about. What is carried is the camera's place in a scene that goes on (``open_world``) and Pan X
and Y, inside their ends, in a scene with a middle. A grounded camera keeps looking at that middle, so there a pan is a
share of the card.

Each step starts from where the view stands and not from the press: past an end there is no way to make up before the
picture answers again. Pure: no Qt, nothing is stored here.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any, NamedTuple

from core.settings import framed_camera as fc
from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
from widgets.spotify_visualizer.presentation_orientation import logical_rect_from_physical_rect, oriented_size

#: In shares of the camera's own distance: the nearest thing one takes hold of (a drag against a wall still moves), how far
#: the point one turns about counts at least (one may stand in it), and how many times farther than that point anything
#: counts at most, so that far water never throws the camera.
NEAREST, MIDDLE_LEAST, FARTHEST = 0.1, 0.25, 2.0
_HALVINGS = 6                       # how near to the ground a step ends that it stops: a 64th of the step


class Hold(NamedTuple):
    """What the pointer has hold of."""

    mode_id: str
    quarters: int                       # how the content is turned in its card
    size: tuple[float, float]           # what the lens covers, in the turned content's pixels
    per_pixel: float                    # how wide a pixel is, a unit away; 0 for a grounded camera
    distance: float                     # how far away what is held is, along the view; 0 for a grounded camera


def scene_pan_delta(dx: float, dy: float, per_pixel: float, distance: float) -> tuple[float, float]:
    """The camera's way (to its right, up) that keeps what is ``distance`` away under a pointer that went ``(dx, dy)``
    pixels to the right and down."""
    reach = float(per_pixel) * float(distance)
    return -float(dx) * reach, float(dy) * reach


def _upright(presentation: Any) -> tuple[Any, tuple[float, float], tuple[float, float, float, float]]:
    """(the card's record as its content sees it, its size, its content's rect inside it)."""
    left, top, width, height = presentation.outer_rect
    x, y, *content = presentation.content_rect
    quarters = presentation.content_rotation_quarters
    size = oriented_size((width, height), quarters)
    rect = logical_rect_from_physical_rect((x - left, y - top, *content), physical_size=(width, height),
                                           content_rotation_quarters=quarters)
    return replace(presentation, outer_rect=(0.0, 0.0, *size), content_rect=rect, content_rotation_quarters=0,
                   viewport_extent=presentation.logical_viewport_extent), size, rect


def take_hold(mode_id: str, values: Mapping[str, Any], presentation: Any, point: tuple[float, float]) -> Hold | None:
    """What lies under ``point`` (pixels from the card's corner) for the view ``values``, the mode's whole settings.
    None: this mode has no pan, or the card no size."""
    from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale

    spec = fc.spec_for_mode(mode_id)
    if spec is None or min(presentation.content_rect[2:]) <= 0.0:
        return None
    quarters = presentation.content_rotation_quarters
    card, size, content = _upright(presentation)
    left, top, width, height = content if spec.lens_over_content else (0.0, 0.0, *size)
    if spec.grounded_orbit is not None:
        return Hold(mode_id, quarters, (width, height), 0.0, 0.0)
    tan_x, tan_y = fc.viewport_tangents(float(values[spec.key("camera_fov")]), width / height,
                                        framed_aperture_scale(card, content=spec.lens_over_content), spec.fov_range)
    x, y, _w, _h = logical_rect_from_physical_rect((*point, 0.0, 0.0), physical_size=presentation.outer_rect[2:],
                                                   content_rotation_quarters=quarters)
    across, upward = (2.0 * (x - left) / width - 1.0) * tan_x, (1.0 - 2.0 * (y - top) / height) * tan_y
    axes, eye, _offset = fc.resolve_camera_frame(spec, values)
    middle = max(abs(sum((e - p) * b for e, p, b in zip(eye, spec.pivot, axes[6:9]))), MIDDLE_LEAST * spec.orbit_distance)
    seen = spec.sight(values, axes, eye, across, upward)
    distance = middle if seen is None else max(
        NEAREST * spec.orbit_distance, min(FARTHEST * max(middle, spec.orbit_distance), seen))
    return Hold(mode_id, quarters, (width, height), 2.0 * tan_y / height, distance)


def _within(value: float, now: float, low: float, high: float) -> float:
    """``value`` inside its ends; a view that already stands past one (stored so) is not pulled back by a touch."""
    return max(min(low, now), min(max(high, now), value))


def carried(hold: Hold, values: Mapping[str, Any], dx: float, dy: float) -> dict[str, Any]:
    """The settings a step of ``(dx, dy)`` pixels changes from the view ``values``, the eye inside its own bounds."""
    from widgets.spotify_visualizer.config_applier import presentation_setting_range
    from widgets.spotify_visualizer.view_orbit import bounded_scene_pan

    spec, descriptor = fc.spec_for_mode(hold.mode_id), get_visualizer_mode_descriptor(hold.mode_id)
    dx, dy = ((dx, dy), (dy, -dx), (-dx, -dy), (-dy, dx))[hold.quarters]
    if spec.grounded_orbit is not None:
        step = dx / hold.size[0], dy / hold.size[1]
    else:
        right, up = scene_pan_delta(dx, dy, hold.per_pixel, hold.distance)
        if spec.open_world:
            axes, key = fc.camera_axes(spec, values[spec.key("turn")], values[spec.key("tilt")]), spec.key("camera_position")
            to = [float(at) + (right * axes[i] + up * axes[3 + i]) / spec.offset_scale[i] for i, at in enumerate(values[key])]
            return {key: list(fc.admit_camera_parameters(spec, {**values, key: to}))}
        # Pan is counted in heights of the authored lens at the point one turns about (``framed_camera.camera_baseline``).
        whole = (2.0 * fc.tan_half_fov(values[spec.key("camera_fov")], spec.fov_range) * spec.orbit_distance
                 / max(float(values[spec.key("scene_scale")]), 1e-3))
        step = -right / whole, up / whole
    scale_key, *keys = descriptor.scene_transform_settings
    ends = [bounded_scene_pan(descriptor.scene_pan_envelope, float(values[scale_key]), far, far) for far in (-1e9, 1e9)]
    out = {}
    for i, key in enumerate(keys):
        (low, high), now = presentation_setting_range(key), float(values[key])
        out[key] = _within(now + step[i], now, max(low, ends[0][i]), min(high, ends[1][i]))
    if spec.grounded_orbit is not None:
        return out
    key, up_key, now, to = spec.key("camera_position"), keys[1], float(values[keys[1]]), out[keys[1]]

    def eye_at(height: float) -> tuple[tuple[float, ...], bool]:
        eye = fc.admit_camera_parameters(spec, {**values, **out, up_key: height})
        return eye, max(abs(a - b) for a, b in zip(eye, values[key])) > 1e-6
    eye, stopped = eye_at(to)
    if stopped:
        # The ground or the eye's box stops it: up and down go as far as they can and count no further, or the view would
        # come back higher.
        least, most = 0.0, 1.0
        for _ in range(_HALVINGS):
            share = 0.5 * (least + most)
            least, most = (least, share) if eye_at(now + share * (to - now))[1] else (share, most)
        out[up_key] = now + least * (to - now)
        eye, stopped = eye_at(out[up_key])
        if stopped:                         # sideways it goes on over the ground
            out[key] = list(eye)
    return out


__all__ = ["Hold", "carried", "scene_pan_delta", "take_hold"]
