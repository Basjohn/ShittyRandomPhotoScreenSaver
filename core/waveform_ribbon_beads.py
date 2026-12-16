"""Waveform's Bead (operator, 16 Dec): small glass spheres that travel down the ribbons, ahead of the cloth.

The logical owner of where every bead is. ``WaveformDynamics`` steps it on the sole logical clock with the snapshot it
just published, so a bead always sits on the cloth drawn that frame. All positions are on the history axis (the head at
+x, travelling toward -x): Travel Direction mirrors the beads at the world boundary exactly as it mirrors the ribbons.

A slot is one travelling bead with its echoes. Wn and Shuffle use one slot, All one per ribbon. Each tick a slot is
carried with the cloth (the stream's speed) and then runs along its ribbon's own curve by arc length at Bead Speed, so
it keeps an even pace over steep waves and never slips back against the cloth. Its echoes sit at equal arc lengths
behind it. A pass starts beyond the camera's visible entry edge and ends once the last echo has left the other edge.

Everything fades, nothing pops: a new pass, another ribbon, a lower Ribbon Count, the switch and idling all ease a share
of the bead's light and size. The music drives are memoryless functions of the current level on the fixed real-music
scale (``core.waveform_ribbon_dynamics`` MEMORYLESS), each through one follower with a fast attack and a slow decay.

The record (``payload``) is float32, ``STRIDE`` a bead: position (history-axis x, world y, z) and radius; the ribbon's
colour where the bead is and the bead's share of light; the glow drive, the glow's share (an echo's and an idle bead's
are lower), two reserved. How it looks (colours, glow strength, clarity) is the scene's (``BeadLook``), so an edit of it
never replays the history.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.ribbon_continuation import ANCHOR_INSET, _prepare_jet, cloth_points
from core.ribbon_packet import KNOT_ROWS
from core.waveform_ribbon_authoring import RIBBON_CAPACITY

PATHS = ('Shuffle', 'W1', 'W2', 'W3', 'W4', 'All')
MAX_ECHOES = 5
CAPACITY = RIBBON_CAPACITY * (1 + MAX_ECHOES)
STRIDE = 12
PAYLOAD_BYTES = CAPACITY * STRIDE * 4

# Each echo is this share of the one before it: five echoes shrink to a third of the bead, every step visible.
ECHO_SIZE, ECHO_GLOW = .8, .78
# Fades (seconds, one follower stage): a share that starts or ends, and the switch.
FADE = .22
# The music drives: fast attack, slow decay (operator: "always fast attack slow decay").
GLOW_ATTACK, GLOW_DECAY = .05, .9
PACE_ATTACK, PACE_DECAY = .1, 1.4
#: Speed Reactivity 1 at full level: the bead runs this many times faster on top of its own speed.
PACE_GAIN = 2.5
# The level both drives read: how much of it the passage, a hit and the swell under the bead may each fill alone.
LEVEL_SHARES = (.72, .55, .4)
# Idle: awake falls slowly, so a break inside a song does not put the bead to sleep.
WAKE, SLEEP = .35, 2.2
#: An idle bead's size, light, glow and speed against an awake one's ("a small modestly bright bead").
IDLE_SIZE, IDLE_LIGHT, IDLE_GLOW, IDLE_PACE = .62, .8, .45, .6
#: Past an edge of the view (bead radii): far enough that the glow has left too.
EDGE_RADII = 6.
#: A ribbon's history ends fade a bead over this length (world units) when a view is wide enough to show them.
END_FADE = 1.5
#: How All's beads are spread over their first pass (shares of the view), so they do not travel in a row.
STAGGER = (0., .55, .28, .8)
#: Without a camera span, the view the floor lift assumes.
DEFAULT_VIEW = (-32., 32.)
FLOOR_GAP = .06


@dataclass(frozen=True)
class BeadControls:
    """The settings that move beads (``BeadLook`` holds how they look)."""
    path: str = 'Shuffle'
    size: float = .8                # diameter, world units
    speed: float = 6.               # world units a second along the ribbon, on top of the stream
    speed_reactivity: float = .5
    echoes: int = 0
    echo_spacing: float = 1.6       # centre to centre, bead diameters
    idle: bool = True

    def __post_init__(self):
        if self.path not in PATHS:
            raise ValueError('Unknown bead path: ' + str(self.path))
        if not isinstance(self.echoes, int) or not 0 <= self.echoes <= MAX_ECHOES:
            raise ValueError('Bead echoes must be a whole number from 0 to 5')
        if not all(math.isfinite(v) and v >= 0. for v in (self.size, self.speed, self.speed_reactivity,
                                                         self.echo_spacing)) or self.size <= 0.:
            raise ValueError('Bead size, speed, reactivity and spacing must be finite and not negative')


def ease(value, target, dt, attack, decay):
    return value + (target - value) * (1. - math.exp(-dt / (attack if target > value else decay)))


def activity(power, hit, swell):
    """The level the drives read, 0..1: a passage, a hit and the swell under the bead each fill a share of what is
    left, so together they approach 1 and none of them alone pins it. A pure function of now."""
    left = 1.
    for share, value in zip(LEVEL_SHARES, (power, hit, swell)):
        left *= 1. - share * max(0., min(1., float(value)))
    return 1. - left


def _smooth(value):
    value = np.clip(value, 0., 1.)
    return value * value * (3. - 2. * value)


class _Ribbon:
    """One published ribbon's knots on the history axis, its arc length and its colours."""

    def __init__(self, path, origin):
        count, start, capacity = int(path[0, 0]), int(path[1, 1]), int(path[1, 2])
        knots, end = path[4:].reshape(-1, KNOT_ROWS, 4), start + count
        self.path, self.origin = path, origin
        self.knots = knots[start:end] if end <= capacity else np.concatenate((knots[start:capacity], knots[:end - capacity]))
        points = self.knots[:, 0, :3].astype(float)
        self.x = points[:, 0] + origin[0]
        steps = np.diff(points, axis=0)
        self.length = np.concatenate(((0.,), np.cumsum(np.sqrt(np.einsum('ij,ij->i', steps, steps)))))
        self.share = float(path[2, 3])            # the ribbon's own count and direction fade
        # The drawn history (its continuation beyond is an extension, not cloth that travels).
        self.first, self.last = float(self.x[ANCHOR_INSET]), float(self.x[-ANCHOR_INSET - 1])

    def at(self, x):
        """The arc length at history x; past either end it goes on at slope 1 (a bead leaves, its echoes follow)."""
        return float(np.interp(x, self.x, self.length)) + min(0., x - self.x[0]) + max(0., x - self.x[-1])

    def places(self, lengths):
        lengths = np.asarray(lengths, float)
        return (np.interp(lengths, self.length, self.x) + np.minimum(0., lengths)
                + np.maximum(0., lengths - self.length[-1]))

    def near(self, x):
        """The knots the cloth at ``x`` (ascending history x) is made of, with the ends' own rule kept intact."""
        low, high = np.searchsorted(self.x, (x[0], x[-1]))
        return self.knots[max(0, low - 3):high + 3]

    def colours(self, x):
        """The ribbon's published colour at ``x``, ungraded (the shader grades it as it grades the ribbon's)."""
        index = np.clip(np.searchsorted(self.x, x, side='right') - 1, 0, len(self.x) - 2)
        low, high = self.knots[index, 4], self.knots[index + 1, 4]
        along = np.clip((x - self.x[index]) / np.maximum(self.x[index + 1] - self.x[index], 1e-6), 0., 1.)[:, None]
        tint = low + (high - low) * along
        header = .5 * (self.path[2, :3] + self.path[3, :3])
        return header[None] * (1. - tint[:, 3:4]) + tint[:, :3] * tint[:, 3:4]


class WaveformBeads:
    def __init__(self):
        self.slots = [None] * RIBBON_CAPACITY     # each: [ribbon, x, share, glow drive]
        self.on = self.awake = self.pace = 0.
        self.serial = 0
        self.controls = None
        self.payload = b''
        self.count = 0

    def update(self, snapshot, controls, dt, *, ribbons, stream, power, hit, presence, swell, view, zoom=1.):
        """One logical step on the cloth ``snapshot`` publishes; returns False once the beads are switched off and
        have faded (the owner then drops them). ``controls``: ``BeadControls`` or None (switched off). ``ribbons``:
        how many are shown; ``swell``: the published pulse at a history x; ``view``: the history-axis span the camera
        shows, or None."""
        if controls is not None:
            self.controls = controls
        c = self.controls
        self.payload, self.count = b'', 0
        if c is None:
            return False
        self.on = ease(self.on, 0. if controls is None else 1., dt, FADE, FADE)
        if controls is None and self.on < .01:
            return False
        self.awake = ease(self.awake, max(0., min(1., float(presence))), dt, WAKE, SLEEP)
        self.pace = ease(self.pace, activity(power, hit, 0.), dt, PACE_ATTACK, PACE_DECAY)
        packet = snapshot.packet
        if not snapshot.ready or not packet.instances:
            return True
        awake = self.awake
        size = IDLE_SIZE + (1. - IDLE_SIZE) * awake
        radius = .5 * c.size * size
        speed = c.speed * (IDLE_PACE + (1. - IDLE_PACE) * awake) * (1. + c.speed_reactivity * PACE_GAIN * self.pace)
        spacing = max(1.02, c.echo_spacing) * c.size
        low, high = DEFAULT_VIEW if view is None else view
        middle, half = .5 * (low + high), .5 * (high - low) * max(1., float(zoom))
        margin = EDGE_RADII * .5 * c.size
        low, high = middle - half - margin, middle + half + margin
        data = np.frombuffer(packet.payload, np.float32).reshape(packet.instances, -1, 4)
        origin = np.asarray(packet.world_origin, float) + (snapshot.head_x - snapshot.travel, 0., 0.)
        shown = max(1, min(int(ribbons), packet.instances, RIBBON_CAPACITY))
        curves, prepared, placed = {}, [], []

        def curve(index):
            if index not in curves:
                curves[index] = _Ribbon(data[index], origin)
            return curves[index]

        for index in range(RIBBON_CAPACITY):
            wanted = self._wanted(c.path, index, shown)
            slot = self.slots[index]
            if slot is None:
                if wanted is None:
                    continue
                owner = self._shuffled(snapshot, shown, None) if wanted == 'any' else wanted
                first = min(high, curve(owner).last)
                slot = self.slots[index] = [owner, first - STAGGER[index] * (first - low), 0., 0.]
            stays = wanted is not None and (slot[0] < shown if wanted == 'any' else slot[0] == wanted)
            slot[2] = ease(slot[2], 1. if stays else 0., dt, FADE, FADE)
            if not stays and slot[2] < .02:
                if wanted is None:
                    self.slots[index] = None
                    continue
                # Another ribbon takes the bead where it was; it fades back in there.
                slot[0], slot[2] = (self._shuffled(snapshot, shown, slot[0]) if wanted == 'any' else wanted), 0.
            ribbon = curve(slot[0])
            # Carried with the cloth, then ahead of it along its own curve.
            slot[1] -= stream * dt
            here = ribbon.at(slot[1]) - speed * dt
            tail = here + c.echoes * spacing
            if float(ribbon.places(tail)) < max(low, ribbon.first):
                self.serial += 1
                if c.path == 'Shuffle':
                    slot[0] = self._shuffled(snapshot, shown, slot[0])
                    ribbon = curve(slot[0])
                slot[1], slot[2] = min(high, ribbon.last), 0.
                here = ribbon.at(slot[1])
            else:
                slot[1] = float(ribbon.places(here))
            slot[3] = ease(slot[3], activity(power, hit, float(swell(slot[1]))), dt, GLOW_ATTACK, GLOW_DECAY)
            order = np.arange(c.echoes + 1)
            xs = ribbon.places(here + order * spacing)
            fade = _smooth((xs - ribbon.first) / END_FADE) * _smooth((ribbon.last - xs) / END_FADE)
            light = self.on * slot[2] * ribbon.share * fade
            if c.idle:
                light = light * (IDLE_LIGHT + (1. - IDLE_LIGHT) * awake)
                light[1:] *= _smooth(1.6 * awake)          # idle is one small bead: its echoes wait for music
            else:
                light = light * float(_smooth(1.6 * awake))
            seen = np.flatnonzero((light > .002) & (xs < high + radius))
            if not len(seen):
                continue
            xs, order, light = xs[seen], order[seen], light[seen]
            prepared.append(_prepare_jet(ribbon.near(xs), xs - origin[0]))
            placed.append((ribbon, xs, order, light, slot[3]))
        if placed:
            self._pack(placed, prepared, origin, radius, awake)
        return True

    @staticmethod
    def _wanted(path, index, shown):
        """The ribbon a slot belongs on: None (no bead), 'any' (Shuffle chooses per pass) or its index. A ribbon
        beyond Ribbon Count is the last one shown."""
        if path == 'All':
            return index if index < shown else None
        if index:
            return None
        return 'any' if path == 'Shuffle' else min(PATHS.index(path) - 1, shown - 1)

    def _shuffled(self, snapshot, shown, last):
        """A pass's ribbon: drawn afresh each pass, never the same twice running while three or more are shown. The
        draw is seeded by the pass and where the history is, so a replay of the same music repeats it and another
        song does not."""
        seed = (self.serial * 2654435761 + int(snapshot.travel * 4096.)) & 0xffffffff
        seed = ((seed ^ (seed >> 15)) * 2246822519) & 0xffffffff
        seed = ((seed ^ (seed >> 13)) * 3266489917) & 0xffffffff
        choices = [index for index in range(shown) if index != last or shown < 3]
        return choices[(seed ^ (seed >> 16)) % len(choices)]

    def _pack(self, placed, prepared, origin, radius, awake):
        """Every visible bead's record, its height and depth the drawn cloth's, solved for all ribbons at once."""
        axial, values, xs = (np.concatenate([part[k] for part in prepared]) for k in range(3))
        centre = cloth_points(axial, values, xs)[:, :2] + origin[1:]
        out = np.zeros((len(xs), STRIDE), np.float32)
        order = np.concatenate([entry[2] for entry in placed])
        light = np.concatenate([entry[3] for entry in placed])
        # A fading bead shrinks a little as it dims, as a ribbon's width does on a count change.
        sizes = radius * ECHO_SIZE ** order * (.55 + .45 * light)
        # The floor is never entered: a soft lower bound one radius above it.
        rest = sizes + FLOOR_GAP
        above = centre[:, 0] - rest
        out[:, 0] = np.concatenate([entry[1] for entry in placed])
        out[:, 1] = rest + .5 * (above + np.sqrt(above * above + .01))
        out[:, 2] = centre[:, 1]
        out[:, 3] = sizes
        out[:, 4:7] = np.concatenate([entry[0].colours(entry[1]) for entry in placed])
        out[:, 7] = light
        out[:, 8] = np.concatenate([np.full(len(entry[1]), entry[4]) for entry in placed])
        out[:, 9] = light * ECHO_GLOW ** order * (IDLE_GLOW + (1. - IDLE_GLOW) * awake)
        self.count, self.payload = len(out), out.tobytes()


def dimmed(payload, share):
    """The records with every bead's light at ``share`` of itself (a Travel Direction change fades all actors)."""
    if not payload or share >= 1.:
        return payload
    records = np.frombuffer(payload, np.float32).reshape(-1, STRIDE).copy()
    records[:, 7] *= share
    records[:, 9] *= share
    return records.tobytes()


__all__ = ["BeadControls", "CAPACITY", "MAX_ECHOES", "PATHS", "PAYLOAD_BYTES", "STRIDE", "WaveformBeads", "activity",
           "dimmed"]
