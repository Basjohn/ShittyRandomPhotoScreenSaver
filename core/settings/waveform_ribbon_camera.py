"""Waveform Ribbon's fixed floor and forward clipping contract for the shared framed camera.

Its framed camera ``SPEC`` (pivot, distances, eye bounds) is not here: it lives in ``core/waveform_ribbon_scene.py``
(the descriptor's ``framed_camera``); see ``Docs/Reference/Naming.md``.

The spec remains with the authored scene. Admission, flight and raster rendering
all consume this floor through its spec hook. Perspective (the only projection)
retains positive clips; the infinite ground has its own world-plane intersection.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from core.settings.framed_camera import GroundedOrbitSpec

FLOOR_Y = 0.0
NEAR = 0.3
FAR = 200.0
FOV_RANGE = (2.,35.)
# One unit of turn is 35 degrees: the whole orbit until 21 Dec, and what stored views are written in. The range is the
# full circle and wraps.
YAW_SPAN = math.radians(35.)
FULL_TURN = 180./35.
# Auto Orbit's reach to each side in degrees: at 180 it goes round and round.
ORBIT_WIDTH_RANGE = (10., 180.)
# Look Down (N4.h, Shadow Theatre): degrees the whole finished pose turns about the pivot, up and over the ribbons. The
# grounded orbit, its tilt, its bounds and flight stay as they are underneath it; at 0 the pose is untouched.
RAISE_KEY, RAISE_RANGE = 'waveform_ribbon_camera_raise', (0., 60.)
# Frame Shift: how far up the frame the ribbons stand, in shares of the frame's height, the same at every card size. The
# grounded orbit holds the eye's height, so its pan moves nothing vertically; this slides the finished pose along its own
# up, eye and aim together. The eye stays SHIFT_EYE_FLOOR above the floor, so a level view has little room for it. A
# vertical pan (a drag) is the same movement on top of it, and both together stay inside SHIFT_MOST.
SHIFT_KEY, SHIFT_RANGE = 'waveform_ribbon_camera_shift', (-.4, .4)
SHIFT_EYE_FLOOR = 1.
SHIFT_MOST = .5
# Perspective: the finished pose comes in toward the pivot while its lens widens by as much, so what stands at the pivot
# keeps its size in the frame and only the depth changes: near folds grow, far ones shrink. 0 is the long, flat lens the
# orbit's 64 to 104 units ask for; at 1 the camera stands this share of its distance away.
DEPTH_KEY, DEPTH_RANGE, DEPTH_NEAREST = 'waveform_ribbon_camera_depth', (0., 1.), .18
# Low grounded eye with a physical near-level tilt endpoint; keep the floor in view.
# The closer radius also stays outside the maximum deformed sheet's transverse domain at either yaw limit.
GROUNDED_ORBIT = GroundedOrbitSpec(radius_range=(64.,104.),eye_height=4.5,minimum_downward_pitch_degrees=.5)


def floor_height(x: float, z: float) -> float:
    return FLOOR_Y


def floor(values):
    """The fixed world floor, independent of viewport, camera and audio."""
    return floor_height


# Auto-Zoom (step 9, operator 11 Dec; Waveform_Ribbon_Migration_Plan.md § Auto-Zoom): one Choice under the former
# Dynamic Zoom toggle's key, with Zoom Amount (both options) and Focus (Follow Pulse).
AUTO_ZOOM_MODES = ('Off', 'Follow Loudness', 'Follow Pulse')
AUTO_ZOOM_KEY, ZOOM_AMOUNT_KEY, ZOOM_FOCUS_KEY = ('waveform_ribbon_dynamic_zoom', 'waveform_ribbon_zoom_amount',
                                                  'waveform_ribbon_zoom_focus')
ZOOM_AMOUNT_RANGE, ZOOM_FOCUS_RANGE = (.05, .5), (.1, 1.)


def auto_zoom_mode(value):
    """The Auto-Zoom Choice's admission (its spec normalizer): a stored bool is the former Dynamic Zoom toggle, on
    becoming Follow Loudness and off becoming Off, so stored profiles and presets keep their look unrewritten."""
    if isinstance(value, bool):
        return AUTO_ZOOM_MODES[1] if value else AUTO_ZOOM_MODES[0]
    return value


@dataclass(frozen=True)
class AutoZoom:
    """What ``WaveformDynamics.advance(auto_zoom=)`` reads: the option, the Zoom Amount and the Focus (admitted)."""

    mode: str
    amount: float
    focus: float

    def __post_init__(self):
        mode = auto_zoom_mode(self.mode)
        if mode not in AUTO_ZOOM_MODES:
            raise ValueError(f'unknown Auto-Zoom option {self.mode!r}')
        amount, focus = float(self.amount), float(self.focus)
        if not (ZOOM_AMOUNT_RANGE[0] <= amount <= ZOOM_AMOUNT_RANGE[1]
                and ZOOM_FOCUS_RANGE[0] <= focus <= ZOOM_FOCUS_RANGE[1]):
            raise ValueError('Auto-Zoom amount or focus is outside its admitted range')
        object.__setattr__(self, 'mode', mode)
        object.__setattr__(self, 'amount', amount)
        object.__setattr__(self, 'focus', focus)


AUTO_ZOOM_OFF = AutoZoom('Off', ZOOM_AMOUNT_RANGE[0], ZOOM_FOCUS_RANGE[1])   # Off reads neither


def auto_zoom(values):
    """The ``AutoZoom`` of a Waveform settings mapping (its admitted values; no Auto-Zoom key reads as Off)."""
    mode = auto_zoom_mode(values.get(AUTO_ZOOM_KEY, AUTO_ZOOM_MODES[0]))
    if mode == AUTO_ZOOM_MODES[0]:
        return AUTO_ZOOM_OFF
    return AutoZoom(mode, values[ZOOM_AMOUNT_KEY], values[ZOOM_FOCUS_KEY])
