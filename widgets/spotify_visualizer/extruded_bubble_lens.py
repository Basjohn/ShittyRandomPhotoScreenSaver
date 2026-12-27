"""How near Extruded Bubble's bubbles may come to the camera: the one rule for the simulation, which moves them, and for the
drawing.

Two things happen to a bubble that comes near, both worked out here from its steady radius (never the one that swells with
the music, or a beat would switch them):

- **The hold** (``held_share``; the ice scene and the sunlit shelf): it is drawn smaller about its middle, the more the nearer,
  so none fills the view. The simulation has bubbles touch and join as they are drawn, not as large as they would be: until
  27 Dec two that looked well apart touched, and at once snapped together at another size.
- **The farewell** (``lets_go``; everywhere): one in the picture that would blur into a smear at the lens is let go. It fades out
  softly, begun early enough to be gone in time, and it never comes back; another sets out instead. The card's own fade there
  (``ebLens``) follows the bubble's place alone, so by itself it brought each one back as it left.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from core.constants.extruded_bubble_world import LENS_COVERS, LENS_FADE

#: Toward the picture's edge a bubble that is held small may be only this share as wide: the lens there stretches it.
EASED_FROM, EASED_TO, EASED = 0.50, 0.80, 0.25
#: A bubble let go at the lens is gone after so long, and so far ahead of its way it is looked for whether it will have to be
#: (seconds): gone when it would be a smear.
FAREWELL, FAREWELL_AHEAD = 0.55, 0.45
#: It is let go once the lens leaves less than this of it: one that only softens a little on its way past stays.
FAREWELL_FROM = 0.8


class Eye(NamedTuple):
    """The camera as the bubbles meet it: what the drawn card sees of the water (``extruded_bubble_values.eye_of``)."""

    at: tuple[float, float, float]
    right: tuple[float, float, float]
    up: tuple[float, float, float]
    back: tuple[float, float, float]
    wide: float                 # the lens's tangents, of half the picture's width and height
    high: float
    focus: float                # how far off what is nearer blurs, and how strongly
    aperture: float
    held: float = 0.0           # how much of the picture's height a held bubble covers at most; 0: none is held
    leads: float = 0.0          # the steady radius that may be seen that wide, a smaller one so much less; 0: all alike


def held_share(places, steady, at, tangent: float, widest: float, leads: float = 0.0, axes=None, aspect: float = 1.0):
    """How much of its own radius each bubble is drawn with (an array, 1 far from the eye): by its steady radius, how far off it
    is and where in the picture it stands (``axes``: the camera's right, up and back), so it never covers more of the picture's
    height than ``widest`` and its breath keeps its own share."""
    toward = places - np.asarray(at, dtype=places.dtype)
    away = np.sqrt((toward * toward).sum(1))
    if leads > 0.0:
        widest = widest * np.minimum(np.maximum((steady / leads) ** 0.8, 0.1), 1.0)
    if axes is not None:
        right, up, back = (toward @ np.asarray(axes, dtype=places.dtype).T).T
        out = np.maximum(np.abs(right) / aspect, np.abs(up)) / (np.maximum(-back, 0.05) * tangent)
        t = np.minimum(np.maximum((out - EASED_FROM) / (EASED_TO - EASED_FROM), 0.0), 1.0)
        widest = widest * (1.0 - (1.0 - EASED) * t * t * (3.0 - 2.0 * t))
    much = steady / np.maximum(away * tangent * widest, 1e-3)
    return (1.0 + much ** 3) ** (-1.0 / 3.0)


def _eased(low: float, high: float, value: float) -> float:
    t = min(max((value - low) / (high - low), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def covers(x: float, y: float, away: float, radius: float, wide: float, high: float) -> float:
    """How much of the picture a bubble covers, as the root of its share of both sides against the shorter one (``ebLens``)."""
    span = 1.0
    for middle, tangent in ((x, wide), (y, high)):
        if away > radius * 1.00001:
            under = away * away - radius * radius
            root = radius * math.sqrt(middle * middle + under)
            low, top = max((middle * away - root) / (under * tangent), -1.0), min((middle * away + root) / (under * tangent), 1.0)
        elif (off := math.hypot(middle, away)) <= radius:         # round the eye: all of the picture
            low, top = -1.0, 1.0
        else:                                                     # across the lens's plane beside it: by its angles
            aside, half, edge = math.atan2(middle, away), math.asin(radius / off), math.atan(tangent)
            low, top = (math.tan(min(max(v, -edge), edge)) / tangent for v in (aside - half, aside + half))
        span *= max(top - low, 0.0)
    return 0.5 * math.sqrt(span * wide / high) / min(wide / high, 1.0)


def nearness_circle(front: float, focus: float, aperture: float) -> float:
    """The lens circle of a front so far before the lens, as a share of the widest one."""
    return aperture / 4.8 * max(focus - front, 0.0) / max(front, 2.5)


def lets_go(eye: Eye, place, own: float, steady: float) -> float:
    """How much the lens leaves of a bubble at ``place``, 1 (whole) to 0. How near it is goes by its ``own`` radius, how wide it
    is seen by the ``steady`` one it is held to. One that is not in the picture is whole: it is asked about where it will be."""
    x, y, z = (p - e for p, e in zip(place, eye.at))
    side, rise, away = (x * axis[0] + y * axis[1] + z * axis[2] for axis in (eye.right, eye.up, eye.back))
    away = -away
    if (away + own <= 0.05 or abs(side) - eye.wide * away > own * math.hypot(1.0, eye.wide)
            or abs(rise) - eye.high * away > own * math.hypot(1.0, eye.high)):
        return 1.0
    share = covers(side, rise, away, steady, eye.wide, eye.high)
    circle = max(nearness_circle(away - own, eye.focus, eye.aperture), _eased(*LENS_COVERS, share))
    left = (1.0 - _eased(0.78, 1.0, share)) * _eased(0.06, 0.33, (math.sqrt(x * x + y * y + z * z) - own) / own)
    return left * (1.0 - _eased(*LENS_FADE, circle))


__all__ = ["EASED", "EASED_FROM", "EASED_TO", "Eye", "FAREWELL", "FAREWELL_AHEAD", "FAREWELL_FROM", "covers",
           "held_share", "lets_go", "nearness_circle"]
