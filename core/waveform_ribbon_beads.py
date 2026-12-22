"""Waveform's Bead (operator, 16 Dec): small glass spheres that travel down the ribbons, ahead of the cloth.

The logical owner of where every bead is. ``WaveformDynamics`` steps it on the sole logical clock with the snapshot it
just published, so a bead always sits on the cloth drawn that frame. All positions are on the history axis (the head at
+x, travelling toward -x): Travel Direction mirrors the beads at the world boundary exactly as it mirrors the ribbons.

A slot is one travelling bead with its echoes, or a pair of them (Bead Direction's two Centre ways). Wn and Shuffle use
one slot, All one per ribbon. Each tick a bead is carried with the cloth (the stream's speed) and then runs along its
ribbon's own curve by arc length at Bead Speed, so it keeps an even pace over steep waves and never slips back against
the cloth; one that runs toward the head goes against the stream by as much, so a pair keeps one pace and meets in the
middle. Its echoes sit at equal arc lengths behind it. A pass starts beyond the camera's visible entry edge, or in the
middle for Centre Out, and ends once the last echo has left the other edge; a pair starts together, on one ribbon.

Everything fades, nothing pops: a new pass, another ribbon, a lower Ribbon Count, the switch and idling all ease a share
of the bead's light and size. The music drives are memoryless functions of the current level on the fixed real-music
scale (``core.waveform_ribbon_dynamics`` MEMORYLESS), each through one follower with a fast attack and a slow decay.

The record (``payload``) is float32, ``STRIDE`` a bead: the cloth's centre (history-axis x, world y, z) and the bead's
radius; the ribbon's colour where the bead is and the bead's share of light; the glow drive, the glow's share (an echo's
and an idle bead's are lower), the sheet's roll there (radians) and its half width. With the scene's camber ``standing``
keeps a bead on the waveform: in the middle of the band its ribbon shows there, and no larger than that band. How it
looks (colours, glow strength, clarity) is the scene's (``BeadLook``), so an edit of it never replays the history.

Breathing (operator, 16 Dec) swells every bead by its intensity times ``BREATH`` either way with ``breath``, where
Extruded Bubble's large bubbles would stand in the same music (``widgets.spotify_visualizer.large_body_breathing``): 0
at rest, 1 at their fullest. ``standing`` still bounds the swollen bead.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.ribbon_continuation import ANCHOR_INSET, _prepare_jet, cloth_points, reaching
from core.ribbon_packet import KNOT_ROWS
from core.waveform_ribbon_authoring import RIBBON_CAPACITY
from core.waveform_ribbon_scene import TRAVEL_WAYS

PATHS = ('Shuffle', 'W1', 'W2', 'W3', 'W4', 'All')
MAX_ECHOES = 12
#: Each way's beads: (where it starts, as a share of the view from its middle; which way along the history axis).
WAYS = dict(zip(TRAVEL_WAYS, (((1., -1.),), ((-1., 1.),), ((0., -1.), (0., 1.)), ((1., -1.), (-1., 1.)))))
CAPACITY = RIBBON_CAPACITY * 2 * (1 + MAX_ECHOES)
STRIDE = 12
PAYLOAD_BYTES = CAPACITY * STRIDE * 4

# Each echo is this share of the one before it, every step visible; a longer train shrinks more gently, so its last echo
# still has this share of the bead.
ECHO_SIZE, ECHO_GLOW = .85, .82
LAST_SIZE, LAST_GLOW = .32, .25
# The largest bead, as a share of the half height of the band its ribbon shows, and the smallest that share leaves it.
BAND_SHARE, BAND_LEAST = .8, .12
# A bead's lowest place: this far off the floor, with a soft approach.
FLOOR_GAP, FLOOR_SOFT = .05, .004
# Breathing at intensity 1 (100 %): 75 % of the bead's size at rest, 125 % at the fullest breath.
BREATH = .25
#: The highest intensity, read by its slider and the motion alike: 62.5 % to 137.5 % of the bead's size.
MOST_BREATHING = 1.5
#: The closest echoes may sit (bead diameters): at intensity 1 even at their fullest breath two beads do not touch.
#: ``least_spacing`` keeps that distance in proportion above it.
MIN_SPACING = 1.3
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
#: An idle bead's size, light and glow against an awake one's ("a small modestly bright bead"); its speed is its own
#: setting.
IDLE_SIZE, IDLE_LIGHT, IDLE_GLOW = .62, .8, .45
#: Past an edge of the view (bead radii): far enough that the glow has left too.
EDGE_RADII = 6.
#: A ribbon's history ends fade a bead over this length (world units) when a view is wide enough to show them.
END_FADE = 1.5
#: How All's beads are spread over their first pass (shares of the view), so they do not travel in a row.
STAGGER = (0., .55, .28, .8)
#: Without a camera span, the view the floor lift assumes.
DEFAULT_VIEW = (-32., 32.)


@dataclass(frozen=True)
class BeadControls:
    """The settings that move beads (``BeadLook`` holds how they look)."""
    path: str = 'Shuffle'
    size: float = .45               # diameter, world units
    speed: float = 6.               # world units a second along the ribbon, on top of the stream
    speed_reactivity: float = .5
    echoes: int = 0
    echo_spacing: float = 1.6       # centre to centre, bead diameters
    idle: bool = True
    idle_speed: float = 3.6         # an idle bead's ``speed``; read while ``idle`` is on
    breathing: float = 0.           # 0 (steady), 1 (the whole of ``BREATH``), up to ``MOST_BREATHING``
    direction: str = TRAVEL_WAYS[0]

    def __post_init__(self):
        if self.path not in PATHS:
            raise ValueError('Unknown bead path: ' + str(self.path))
        if self.direction not in WAYS:
            raise ValueError('Unknown bead direction: ' + str(self.direction))
        if not isinstance(self.echoes, int) or not 0 <= self.echoes <= MAX_ECHOES:
            raise ValueError(f'Bead echoes must be a whole number from 0 to {MAX_ECHOES}')
        if not all(math.isfinite(v) and v >= 0. for v in (self.size, self.speed, self.speed_reactivity,
                                                         self.echo_spacing, self.idle_speed,
                                                         self.breathing)) or self.size <= 0.:
            raise ValueError('Bead size, speeds, reactivity, spacing and breathing must be finite and not negative')


def ease(value, target, dt, attack, decay):
    return value + (target - value) * (1. - math.exp(-dt / (attack if target > value else decay)))


def activity(power, hit, swell):
    """The level the drives read, 0..1: a passage, a hit and the swell under the bead each fill a share of what is
    left, so together they approach 1 and none of them alone pins it. A pure function of now."""
    left = 1.
    for share, value in zip(LEVEL_SHARES, (power, hit, swell)):
        left *= 1. - share * max(0., min(1., float(value)))
    return 1. - left


def taper(echoes):
    """(size, glow) of each echo as a share of the one before it, for a train of ``echoes``."""
    count = max(1, echoes)
    return max(ECHO_SIZE, LAST_SIZE ** (1. / count)), max(ECHO_GLOW, LAST_GLOW ** (1. / count))


def least_spacing(breathing):
    """The closest echoes may sit (bead diameters) at a breathing intensity: ``MIN_SPACING`` up to 1, and above it
    wider in proportion to the bead's fullest size. It follows the intensity, never the breath."""
    return MIN_SPACING * max(1., (1. + BREATH * breathing) / (1. + BREATH))


def _smooth(value):
    value = np.minimum(np.maximum(value, 0.), 1.)
    return value * value * (3. - 2. * value)


class _Ribbon:
    """One published ribbon's knots on the history axis, its arc length and its colours."""

    def __init__(self, path, origin, low, high):
        count, start, capacity = int(path[0, 0]), int(path[1, 1]), int(path[1, 2])
        knots, end = path[4:].reshape(-1, KNOT_ROWS, 4), start + count
        self.path, self.origin = path, origin
        knots = knots[start:end] if end <= capacity else np.concatenate((knots[start:capacity], knots[:end - capacity]))
        # To both ends of the view: past its history a ribbon is drawn on by its continuation, and a bead rides that too.
        self.knots = reaching(knots, float(path[1, 3]), low - origin[0], high - origin[0],
                              float(path[3, 3]))
        points = self.knots[:, 0, :3].astype(float)
        self.x = points[:, 0] + origin[0]
        steps = np.diff(points, axis=0)
        self.length = np.concatenate(((0.,), np.cumsum(np.sqrt(np.einsum('ij,ij->i', steps, steps)))))
        self.share = float(path[2, 3])            # the ribbon's own count and direction fade
        self.roll = float(path[1, 0])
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
        along = (x - self.x[index]) / np.maximum(self.x[index + 1] - self.x[index], 1e-6)
        along = np.minimum(np.maximum(along, 0.), 1.)[:, None]
        tint = low + (high - low) * along
        header = .5 * (self.path[2, :3] + self.path[3, :3])
        return header[None] * (1. - tint[:, 3:4]) + tint[:, :3] * tint[:, 3:4]


class WaveformBeads:
    def __init__(self):
        self.slots = [None] * RIBBON_CAPACITY     # each: [ribbon, travellers, share, direction],
        # a traveller: [x, way, where it was born in the view or None, glow drive]
        self.on = self.awake = self.pace = self.breathing = 0.
        self.breath = .5
        self.idling = None                        # how far Bead While Idle is on, faded when switched
        self.serial = 0
        self.controls = None
        self.payload = b''
        self.count = 0

    def update(self, snapshot, controls, dt, *, ribbons, stream, power, hit, presence, swell, view, zoom=1.,
               breath=.5):
        """One logical step on the cloth ``snapshot`` publishes; returns False once the beads are switched off and
        have faded (the owner then drops them). ``controls``: ``BeadControls`` or None (switched off). ``ribbons``:
        how many are shown; ``swell``: the published pulse at a history x; ``view``: the history-axis span the camera
        shows, or None; ``breath``: how full the music's breath is, read while Breathing is on."""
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
        self.breathing = ease(self.breathing, min(MOST_BREATHING, c.breathing), dt, FADE, FADE)
        self.idling = float(c.idle) if self.idling is None else ease(self.idling, float(c.idle), dt, FADE, FADE)
        if controls is not None and c.breathing:
            self.breath = max(0., min(1., float(breath)))      # switched off: the last breath fades with it
        packet = snapshot.packet
        if not snapshot.ready or not packet.instances:
            return True
        awake = self.awake
        size = IDLE_SIZE + (1. - IDLE_SIZE) * awake
        radius = .5 * c.size * size * (1. + self.breathing * BREATH * (2. * self.breath - 1.))
        # Without an idle bead, the one that fades out in silence keeps its speed.
        rest = self.idling * c.idle_speed + (1. - self.idling) * c.speed
        speed = (rest + (c.speed - rest) * awake) * (1. + c.speed_reactivity * PACE_GAIN * self.pace)
        spacing = max(least_spacing(self.breathing), c.echo_spacing) * c.size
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
                curves[index] = _Ribbon(data[index], origin, low - 2. * END_FADE, high + 2. * END_FADE)
            return curves[index]

        def start(ribbon, direction, along):
            """A pass's travellers; ``along``: how far into it they already are (a share of the view)."""
            beads = []
            for place, way in WAYS[direction]:
                born = middle if place == 0. else None
                x = middle if place == 0. else min(high, ribbon.last) if place > 0. else max(low, ribbon.first)
                end = high if way > 0. else low
                beads.append([x + along * (end - x), way, born, 0.])
            return beads

        def gone(ribbon, way, here, train):
            tail = float(ribbon.places(here - way * train))
            return tail < max(low, ribbon.first) if way < 0. else tail > min(high, ribbon.last)

        for index in range(RIBBON_CAPACITY):
            wanted = self._wanted(c.path, index, shown)
            slot = self.slots[index]
            if slot is None:
                if wanted is None:
                    continue
                owner = self._shuffled(snapshot, shown, None) if wanted == 'any' else wanted
                slot = self.slots[index] = [owner, start(curve(owner), c.direction, STAGGER[index]), 0., c.direction]
            stays = (wanted is not None and slot[3] == c.direction
                     and (slot[0] < shown if wanted == 'any' else slot[0] == wanted))
            slot[2] = ease(slot[2], 1. if stays else 0., dt, FADE, FADE)
            if not stays and slot[2] < .02:
                if wanted is None:
                    self.slots[index] = None
                    continue
                # Another ribbon takes the bead where it was; it fades back in there. Another direction starts a pass.
                if slot[3] != c.direction:
                    slot[1], slot[3] = start(curve(slot[0]), c.direction, STAGGER[index]), c.direction
                if wanted != 'any' or slot[0] >= shown:
                    slot[0] = self._shuffled(snapshot, shown, slot[0]) if wanted == 'any' else wanted
                slot[2] = 0.
            ribbon = curve(slot[0])
            # While idle no echo shows, so the next pass does not wait for them.
            train = (c.echoes if _smooth(1.6 * awake) > .01 else 0) * spacing
            heres = [self._run(ribbon, bead, stream * dt, speed * dt) for bead in slot[1]]
            if all(gone(ribbon, bead[1], here, train) for bead, here in zip(slot[1], heres)):
                self.serial += 1
                if c.path == 'Shuffle':
                    slot[0] = self._shuffled(snapshot, shown, slot[0])
                    ribbon = curve(slot[0])
                drives = [bead[3] for bead in slot[1]]
                slot[1], slot[2] = start(ribbon, slot[3], 0.), 0.
                for bead, drive in zip(slot[1], drives):
                    bead[3] = drive
                heres = [ribbon.at(bead[0]) for bead in slot[1]]
            else:
                for bead, here in zip(slot[1], heres):
                    bead[0] = float(ribbon.places(here))
            # Idle is one small bead: its echoes wait for music, and so does the bead itself with Bead While Idle off.
            music, resting = float(_smooth(1.6 * awake)), IDLE_LIGHT + (1. - IDLE_LIGHT) * awake
            for bead, here in zip(slot[1], heres):
                bead[3] = ease(bead[3], activity(power, hit, float(swell(bead[0]))), dt, GLOW_ATTACK, GLOW_DECAY)
                way, born = bead[1], bead[2]
                order = np.arange(c.echoes + 1)
                xs = ribbon.places(here - way * order * spacing)
                fade = _smooth((xs - ribbon.first) / END_FADE) * _smooth((ribbon.last - xs) / END_FADE)
                if born is not None:       # born in the middle of the view: it, and each echo after it, comes up there
                    fade = fade * _smooth(way * (xs - born) / END_FADE)
                light = self.on * slot[2] * ribbon.share * fade
                light[:1] *= self.idling * resting + (1. - self.idling) * music
                light[1:] *= (self.idling * resting + (1. - self.idling)) * music
                entered = xs < high + radius if way < 0. else xs > low - radius
                seen = np.flatnonzero((light > .002) & entered)
                if not len(seen):
                    continue
                seen = seen[::int(-way)]   # in the order of the history axis
                xs, order, light = xs[seen], order[seen], light[seen]
                prepared.append(_prepare_jet(ribbon.near(xs), xs - origin[0]))
                placed.append((ribbon, xs, order, light, bead[3]))
        if placed:
            self._pack(placed, prepared, origin, radius, awake, taper(c.echoes))
        return True

    @staticmethod
    def _run(ribbon, bead, carried, run):
        """The arc length a traveller reaches: carried with the cloth (against it, toward the head), then along its curve."""
        bead[0] += bead[1] * carried
        return ribbon.at(bead[0]) + bead[1] * run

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

    def _pack(self, placed, prepared, origin, radius, awake, shares):
        """Every visible bead's record, its place, width and roll the drawn cloth's, solved for all ribbons at once."""
        axial, values, xs = (np.concatenate([part[k] for part in prepared]) for k in range(3))
        cloth = cloth_points(axial, values, xs)
        roll = cloth[:, 3] + np.concatenate([np.full(len(entry[1]), entry[0].roll) for entry in placed])
        out = np.zeros((len(xs), STRIDE), np.float32)
        order = np.concatenate([entry[2] for entry in placed])
        light = np.concatenate([entry[3] for entry in placed])
        # A fading bead shrinks a little as it dims, as a ribbon's width does on a count change.
        sizes = radius * shares[0] ** order * (.55 + .45 * light)
        out[:, 0] = np.concatenate([entry[1] for entry in placed])
        out[:, 1:3] = cloth[:, :2] + origin[1:]
        out[:, 3] = sizes
        out[:, 4:7] = np.concatenate([entry[0].colours(entry[1]) for entry in placed])
        out[:, 7] = light
        out[:, 8] = np.concatenate([np.full(len(entry[1]), entry[4]) for entry in placed])
        out[:, 9] = light * shares[1] ** order * (IDLE_GLOW + (1. - IDLE_GLOW) * awake)
        out[:, 10] = np.remainder(roll, 2. * math.pi)
        out[:, 11] = cloth[:, 2]
        self.count, self.payload = len(out), out.tobytes()


def visible_band(half_width, roll, camber):
    """(height of its middle above the path, its half height) of the band a cambered sheet shows a camera that looks
    along the depth axis. Across the sheet, q from -1 to 1, its height is half_width times
    q cos(roll) - camber sin(roll)(1 - q^2): the edges bound it, until the bow stands out past one of them."""
    edge = np.abs(np.cos(roll))
    bow = np.maximum(camber * np.abs(np.sin(roll)), 1e-9)
    crown = np.where(2. * bow > edge, bow + edge * edge / (4. * bow), edge)
    return -np.sign(np.sin(roll)) * half_width * .5 * (crown - edge), half_width * .5 * (crown + edge)


def standing(payload, camber):
    """The records as drawn: every bead in the middle of the band its ribbon shows, on the drawn sheet (which bows
    toward or away from the camera), its size eased under that band's, and off the floor. ``camber``: the scene's Sheet
    Camber."""
    if not payload:
        return payload
    records = np.frombuffer(payload, np.float32).reshape(-1, STRIDE).copy()
    roll, half_width = records[:, 10].astype(float), records[:, 11].astype(float)
    middle, half = visible_band(half_width, roll, float(camber))
    most = np.maximum(BAND_SHARE * half, BAND_LEAST * half_width)
    radius = records[:, 3].astype(float)
    radius = radius * most / (radius ** 4 + most ** 4) ** .25
    low = radius + FLOOR_GAP
    above = records[:, 1] + middle - low
    records[:, 1] = low + .5 * (above + np.sqrt(above * above + FLOOR_SOFT))
    records[:, 2] += float(camber) * half_width * np.cos(roll)
    records[:, 3] = radius
    return records.tobytes()


def dimmed(payload, share):
    """The records with every bead's light at ``share`` of itself (a Travel Direction change fades all actors)."""
    if not payload or share >= 1.:
        return payload
    records = np.frombuffer(payload, np.float32).reshape(-1, STRIDE).copy()
    records[:, 7] *= share
    records[:, 9] *= share
    return records.tobytes()


__all__ = ["BeadControls", "CAPACITY", "MAX_ECHOES", "MIN_SPACING", "MOST_BREATHING", "PATHS", "PAYLOAD_BYTES",
           "STRIDE", "WaveformBeads", "activity", "dimmed", "least_spacing", "standing", "taper", "visible_band"]
