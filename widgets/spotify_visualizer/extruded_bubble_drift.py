"""Canonical EB physical drift field, shared by actors and bounded material paths.

The same expressions admit math scalars or NumPy arrays; GPU code only samples
frozen integrated displacement and never owns a second drift implementation.
"""
from __future__ import annotations
import math
from core.constants.extruded_bubble_world import WORLD_UNIT

# "wander" is the original per-bubble meander; the others steer the field and keep some meander so it is
# never robotic. Swirls orbit the stream axis and widen slowly, so BEAM births spiral out from the source.
DRIFT_DIRECTIONS = ("wander", "left", "right", "diagonal", "swish_across", "swish_depth", "random",
                    "swirl_cw", "swirl_ccw")
_STEER_SPEED = 0.10        # x WORLD_UNIT per second at full drift (left/right/diagonal)
_RANDOM_SPEED = 0.08
_SWISH_SPEED = 0.14
_SWISH_RATE = 0.55         # radians of motion phase per second of the shared swish carrier
_SWIRL_SPEED = 0.30        # tangential
_SWIRL_WIDEN = 0.06        # outward, so the orbit becomes a widening spiral
_STEERED_WANDER = 0.4      # share of the original meander kept under a steered direction
# Radians of motion phase per second of the meander's three carriers. With _SWISH_RATE they are the field's
# ever-growing phase arguments t x rate, which the drift log reduces mod 2 pi in float64 for the GPU solver.
_WANDER_RATE, _WANDER_RATE_2, _DEEP_RATE = .37, .83, .29
PHASE_RATES = (_WANDER_RATE, _WANDER_RATE_2, _DEEP_RATE, _SWISH_RATE)
def steer(kind: str, position, phase: float, t: float, direction, across, depth_axis, axis_origin,
                 amount: float, *, ops=math):
    """Extra drift velocity for a Drift Direction; ``amount`` is the musical drift in world units/s."""
    # Written out per component (no generators, sum() or closures): this runs once per bubble per logical tick.
    # Each expression keeps the original evaluation order, including sum()'s leading integer 0.
    if kind in ("swirl_cw", "swirl_ccw"):
        return _swirl(kind, position, phase, direction, across, depth_axis, axis_origin, amount, ops)
    if kind == "left":
        return _combine(amount, -_STEER_SPEED, 0.0, across, depth_axis)
    if kind == "right":
        return _combine(amount, _STEER_SPEED, 0.0, across, depth_axis)
    if kind == "diagonal":
        return _combine(amount, _STEER_SPEED * ops.sqrt(.5), _STEER_SPEED * ops.sqrt(.5), across, depth_axis)
    if kind == "random":  # a fixed heading per bubble, from its stable phase
        return _combine(amount, _RANDOM_SPEED * ops.cos(phase), _RANDOM_SPEED * ops.sin(phase), across, depth_axis)
    if kind in ("swish_across", "swish_depth"):
        # One shared carrier moves the field together; a small per-bubble lag keeps it organic.
        sway = _SWISH_SPEED * ops.sin(t * _SWISH_RATE - 0.35 * ops.sin(phase))
        return (_combine(amount, sway, 0.0, across, depth_axis) if kind == "swish_across"
                else _combine(amount, 0.0, sway, across, depth_axis))
    return (0.0, 0.0, 0.0)


def _combine(amount, a, b, across, depth_axis):
    """``amount`` x (a x across + b x depth_axis), per component."""
    return (amount * (a * across[0] + b * depth_axis[0]), amount * (a * across[1] + b * depth_axis[1]),
            amount * (a * across[2] + b * depth_axis[2]))


def _swirl(kind, position, phase, direction, across, depth_axis, axis_origin, amount, ops):
    """The swirls orbit the stream axis and widen slowly (the steer of ``swirl_cw`` / ``swirl_ccw``)."""
    d0, d1, d2 = direction
    r0, r1, r2 = position[0] - axis_origin[0], position[1] - axis_origin[1], position[2] - axis_origin[2]
    along = 0 + r0 * d0 + r1 * d1 + r2 * d2
    radial = (r0 - along * d0, r1 - along * d1, r2 - along * d2)
    distance = ops.sqrt(0 + radial[0] * radial[0] + radial[1] * radial[1] + radial[2] * radial[2])
    if ops is math:
        if distance < 1e-3 * WORLD_UNIT:
            cosine, sine = math.cos(phase), math.sin(phase)
            radial = (cosine * across[0] + sine * depth_axis[0], cosine * across[1] + sine * depth_axis[1],
                      cosine * across[2] + sine * depth_axis[2])
        else:
            radial = (radial[0] / distance, radial[1] / distance, radial[2] / distance)
    else:
        # These arrays are identical for all three vector components.
        # Reuse them without changing elementwise arithmetic or history.
        near_axis = distance < 1e-3 * WORLD_UNIT
        if not near_axis.any():
            # Nothing sits on the axis: the where() below would take a / distance for every record
            # (distance is then above the 1e-12 guard), so skip the fallback's trig and selects.
            radial = tuple(a / distance for a in radial)
        else:
            safe_distance = ops.maximum(distance, 1e-12)
            cosine, sine = ops.cos(phase), ops.sin(phase)
            radial = tuple(ops.where(near_axis,
                                    cosine * u + sine * v,
                                    a / safe_distance)
                           for a, u, v in zip(radial, across, depth_axis))
    # Counter-clockwise seen from the stream's end looking back at its source (right-hand rule).
    tangent = (direction[1] * radial[2] - direction[2] * radial[1],
               direction[2] * radial[0] - direction[0] * radial[2],
               direction[0] * radial[1] - direction[1] * radial[0])
    sign = 1.0 if kind == "swirl_ccw" else -1.0
    return (amount * (sign * _SWIRL_SPEED * tangent[0] + _SWIRL_WIDEN * radial[0]),
            amount * (sign * _SWIRL_SPEED * tangent[1] + _SWIRL_WIDEN * radial[1]),
            amount * (sign * _SWIRL_SPEED * tangent[2] + _SWIRL_WIDEN * radial[2]))


def velocity(kind, position, phase, t, direction, across, depth_axis, axis_origin, amount, *, ops=math):
    """Full calibrated ordinary drift, scalar or batched; never includes stream/Sway/push."""
    meander = 1.0 if kind == 'wander' else _STEERED_WANDER
    wander = meander * amount * .05 * (ops.sin(t * _WANDER_RATE + phase) + .6 * ops.sin(t * _WANDER_RATE_2 + 2.1 * phase))
    deep = meander * amount * .015 * ops.sin(t * _DEEP_RATE + 1.7 * phase)
    directed = steer(kind, position, phase, t, direction, across, depth_axis, axis_origin, amount, ops=ops)
    return (across[0] * wander + depth_axis[0] * deep + directed[0],
            across[1] * wander + depth_axis[1] * deep + directed[1],
            across[2] * wander + depth_axis[2] * deep + directed[2])


#: ``DriftCourse``: how far apart its places are, along the stream (units), and how many of them it keeps: as far back as the
#: slowest lump of ice takes across the water.
COURSE_STEP, COURSE_PLACES, COURSE_SUMS = 0.75, 113, 15
#: No nearer to the axis than this does a swirl take a body (units): there it would only spin.
COURSE_AXIS = 0.3


class DriftCourse:
    """Where the field has carried whatever drifts in it, for what is never stored (the ice's lumps, their dust and troughs, the
    finest bubbles): ``velocity`` summed step by step, against how far the stream has come.

    All of the field's kinds but the swirls are a few functions of the time, mixed by what a body has of its own, its phase. So
    those are summed once, for every body: how far one has been carried between two moments is the sums' difference, mixed by
    its phase (``carried``). The swirls go round by a way that is known in closed form from how far they have widened. A body
    that sets out, a grain it sheds and the trough behind it all ask the same sums, each for its own moment."""

    def __init__(self) -> None:
        import numpy as np

        self.reached, self._from = 0.0, 0.0                 # how far the stream has come, now and at the newest place kept
        self._now = [0.0] * COURSE_SUMS
        self._kept = np.zeros((COURSE_PLACES, COURSE_SUMS))  # newest first
        self._rows: bytes | None = None                      # those as the renderer's rows, worked out when one is added

    def advance(self, dt: float, reached: float, t: float, kind: str, amount: float) -> None:
        """A step of ``dt`` after which the stream has come to ``reached``; the rest as ``velocity`` takes it."""
        a, now = amount * dt, self._now
        if a != 0.0:
            wander = a * (1.0 if kind == "wander" else _STEERED_WANDER)
            now[0] += wander * .05 * math.sin(t * _WANDER_RATE)
            now[1] += wander * .05 * math.cos(t * _WANDER_RATE)
            now[2] += wander * .05 * .6 * math.sin(t * _WANDER_RATE_2)
            now[3] += wander * .05 * .6 * math.cos(t * _WANDER_RATE_2)
            now[4] += wander * .015 * math.sin(t * _DEEP_RATE)
            now[5] += wander * .015 * math.cos(t * _DEEP_RATE)
            if kind in ("left", "right"):
                now[6] += a * (_STEER_SPEED if kind == "right" else -_STEER_SPEED)
            elif kind == "diagonal":
                now[6] += a * _STEER_SPEED * math.sqrt(.5)
                now[7] += a * _STEER_SPEED * math.sqrt(.5)
            elif kind == "random":
                now[8] += a * _RANDOM_SPEED
            elif kind in ("swish_across", "swish_depth"):
                at = 9 if kind == "swish_across" else 11
                now[at] += a * _SWISH_SPEED * math.sin(t * _SWISH_RATE)
                now[at + 1] += a * _SWISH_SPEED * math.cos(t * _SWISH_RATE)
            elif kind in ("swirl_cw", "swirl_ccw"):
                now[13] += a * (_SWIRL_SPEED if kind == "swirl_ccw" else -_SWIRL_SPEED)
                now[14] += a * _SWIRL_WIDEN
        self.reached = float(reached)
        while self.reached - self._from >= COURSE_STEP:
            import numpy as np

            kept = self._kept
            on = COURSE_STEP / (self.reached - self._from)
            newest = kept[0] + (np.asarray(now) - kept[0]) * on
            kept[1:] = kept[:-1].copy()
            kept[0] = newest
            self._from += COURSE_STEP
            self._rows = None

    def steady(self) -> bool:
        """Whether Drift has gone one way for all of late, or outward (Left, Right, Diagonal, the swirls)."""
        return bool((self._kept[:, 6:8] != self._now[6:8]).any() or (self._kept[:, 14] != self._now[14]).any())

    def at(self, reached, sums=slice(None)):
        """The sums (those of ``sums``) when the stream had come to ``reached`` (one or more; what is still to come: as they are
        now)."""
        import numpy as np

        back = np.asarray(reached, float) - self._from
        ahead = self.reached - self._from
        # Now, then the places kept: a place among them is a whole number of rows and a part of one.
        table = np.vstack([np.asarray(self._now)[sums], self._kept[:, sums]])
        later = np.minimum(back / ahead, 1.0) if ahead > 0.0 else np.ones_like(back)
        place = np.where(back >= 0.0, 1.0 - later, 1.0 - np.maximum(back, -COURSE_STEP * (COURSE_PLACES - 1)) / COURSE_STEP)
        low = np.minimum(place.astype(int), COURSE_PLACES - 1)
        first = table[low]
        return first + (table[low + 1] - first) * (place - low)[..., None]

    def rows(self) -> bytes:
        """The renderer's rows (float32, four numbers each): how far the stream had come at the newest place kept (round after
        1024) and has come since, and how far apart they are; then four rows for now and four a place, newest first. All of
        them count from the newest place, so no number grows with the time."""
        import numpy as np

        base = self._kept[0]
        if self._rows is None:
            table = np.zeros((COURSE_PLACES, 16), np.float32)
            table[:, :COURSE_SUMS] = self._kept - base
            self._rows = table.tobytes()
        now = [float(v) - float(b) for v, b in zip(self._now, base)]
        head = np.array([self._from % 1024.0, self.reached - self._from, COURSE_STEP, 0.0, *now, 0.0], np.float32)
        return head.tobytes() + self._rows


def carried(sums, phase, across, deep):
    """How far (across the stream, and in depth) a body of ``phase`` is carried from where it stood, ``across`` and ``deep`` from
    the stream's axis, while the course's sums grew by ``sums`` (arrays). The shaders have the same (``DRIFT_COURSE_GLSL``)."""
    import numpy as np

    s = np.moveaxis(sums, -1, 0)
    lag = 0.35 * np.sin(phase)
    side = (s[0] * np.cos(phase) + s[1] * np.sin(phase) + s[2] * np.cos(2.1 * phase) + s[3] * np.sin(2.1 * phase)
            + s[6] + s[8] * np.cos(phase) + s[9] * np.cos(lag) - s[10] * np.sin(lag))
    down = (s[4] * np.cos(1.7 * phase) + s[5] * np.sin(1.7 * phase)
            + s[7] + s[8] * np.sin(phase) + s[11] * np.cos(lag) - s[12] * np.sin(lag))
    out = np.maximum(np.hypot(across, deep), COURSE_AXIS)
    wide = np.maximum(out + s[14], COURSE_AXIS) / out
    turns = np.abs(s[14]) > 1e-4
    angle = s[13] * np.where(turns, np.log(wide) / np.where(turns, s[14], 1.0), 1.0 / out)
    c, d = np.cos(angle) * wide - 1.0, np.sin(angle) * wide
    return side + across * c - deep * d, down + across * d + deep * c
