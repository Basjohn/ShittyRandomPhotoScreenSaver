"""Extruded Bubble's world seen from its physical camera: camera space, the ordinary frustum's candidates and a
sphere's projected screen circle (``eb_screen_stats``, ``extruded_bubble_forensics``).

The probe's contact sheet of a frozen world through a full camera turn was drawn by the Python renderer and went with
it (the one renderer); a native still is ``native_record_identity.py``'s.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def camera_space(points, parameters, size):
    """Use the renderer's physical eye/lens, not the lab's legacy origin camera."""
    import numpy as np
    from rendering.gl_programs.extruded_bubble_scene import physical_camera

    _, world_to_view, eye, tan, _ = physical_camera(
        float(parameters['extruded_bubble_turn']), float(parameters['extruded_bubble_tilt']),
        size[0] / size[1], float(parameters['extruded_bubble_scene_scale']),
        pan_x=float(parameters['extruded_bubble_scene_pan_x']),
        pan_y=float(parameters['extruded_bubble_scene_pan_y']),
        position_offset=tuple(parameters['extruded_bubble_camera_position']),
        fov_y_degrees=float(parameters['extruded_bubble_camera_fov']),
        surface_bound=parameters['extruded_bubble_light_type'] == 'Sunlit Surface')
    view = (np.asarray(points) - np.asarray(eye)) @ np.asarray(world_to_view).reshape(3, 3)
    return view, eye, tan


def _side_bounds(depth, radius, span):
    return (span[0]*depth+radius*math.sqrt(1.+span[0]**2),
            span[1]*depth+radius*math.sqrt(1.+span[1]**2))


def frustum_candidates(view, radii, tan):
    """Conservative sphere/side-plane intersection, not segmented visibility."""
    import numpy as np

    depth = -view[:, 2]
    x,y=_side_bounds(depth,radii,tan)
    return ((depth + radii > .05) &
            (np.abs(view[:, 0]) < x) & (np.abs(view[:, 1]) < y))


def projected_sphere(view, radius, span, size):
    """Forward sphere estimate using the renderer's resolved aperture, never a second camera.

    Perspective radii are the forensic tool's first-order estimate. Near-plane crossings
    need native pixels, not this estimate.
    """
    depth = -float(view[2])
    if depth <= float(radius) + .05:
        return None
    factor = depth
    x,y=_side_bounds(depth,radius,span)
    candidate=abs(float(view[0]))<x and abs(float(view[1]))<y
    return {'projected_radius_px':float(radius)/(span[1]*factor)*size[1]/2,
            'frustum_candidate':bool(candidate),
            'screen_xy':[(float(view[0])/(span[0]*factor)+1)*size[0]/2,
                         (1-float(view[1])/(span[1]*factor))*size[1]/2]}
