"""Extruded Bubble's own logical simulation: the large and mid bubbles of a framed 3D volume.

A real mode of its own (original Bubble is only a guideline for gradients, drift, breathing motion and visual
smoothing). Advanced once per logical capture with dt from the sole Visualizer clock and the existing audio feeds; it
adds no clock, DSP or floor and never touches Qt or GL. Deterministic: the same inputs give the same frames.

**World.** Positions and radii are physical world units in the fixed water domain.
The camera never participates in spawning, movement, contacts or instance placement.

**What it owns.** What music and collisions move: up to ``MAX_BUBBLES`` large and mid bubbles, each with an identity, position, velocity, base radius, a breathing response, a fade, and fuse-cluster membership. Bead chains,
fizz and particulate are procedural on the GPU from the snapshot's scalars (stream, speed, level, flash).

**Music.** The existing full-dynamic bass/mid/high bands drive separate large and mid envelopes;
the passage-presence scalar is diagnostic only. Clean body changes drive size; discrete events
accent motion/light instead of holding bodies inflated. Authored reaction strengths span contracted rest and musical expansion,
with quick attack and slower release. Sustained Response strengthens held body support and motion
through this same production path. No independent oscillator manufactures size changes.
Drift and stream speed settle slowly to very low resting motion. Particle emission retains its
authored quiet amount; render-only size/glow carry its idle contraction. Sway, surface motion and shimmer use integrated musical phases, never raw time
multiplied by a changing rate. Playback stopping clears the input, then lets the followers release;
idle size converges to a contracted constant rather than continuing periodic breathing.

**Collisions.** Overlapping bubbles admitted by ``collision_scope`` resolve once per contact, chosen by the
Fuse / Pop / Bounce shares from the pair's identities: Fuse joins them into a cluster (at most ``CLUSTER_MAX``
members) that then moves, pops and retires as one; Pop fades the smaller one (its whole formation) out softly;
Bounce sends them apart along the contact normal with a decaying separation velocity. A popping bubble keeps its
space until its fade ends, so neither the survivor nor a third bubble slides through it; no pair is left grinding
against another.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from widgets.spotify_visualizer import display_radius_filter
from widgets.spotify_visualizer.extruded_bubble_drift import (
    DRIFT_DIRECTIONS, DriftCourse, _STEERED_WANDER, steer as _drift_steer, velocity as drift_velocity,
)

from core.settings.visualizer_paths import direction_of, world_point
from itertools import chain

from core.abyssal_lanterns import LanternControls
from core.extruded_ice import IceControls, own_way
from core.constants.extruded_bubble_world import LENS_COVERS, WAKE_POINTS
from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAIN_FADE_RATE, CHAINS_PER_STEP
from widgets.spotify_visualizer.large_body_breathing import (
    LARGE_REACTION as _LARGE_REACTION, LargeBodyBreath, body_level, follow as _follow,
    reaction_scale as _reaction_scale, soft_top as _soft_top,
)
from widgets.spotify_visualizer.extruded_bubble_lens import (
    FAREWELL,
    FAREWELL_AHEAD,
    FAREWELL_FROM,
    Eye,
    held_share,
    lets_go,
)
from widgets.spotify_visualizer.extruded_bubble_wake import WakeField, trails as wake_trails
from widgets.spotify_visualizer.extruded_bubble_geometry import (
    WORLD_CENTER, WORLD_HALF, WORLD_MARGIN, WORLD_UNIT, WATER_SURFACE_Y, OpenWater, stream_basis,
    upstream_source, box_entry, scene_track_length, scene_source_face_weights, scene_mean_passage,
)

MAX_BUBBLES = 192
CLUSTER_MAX = 3
BUBBLE_STRIDE = 8          # x, y, z, radius, alpha, breath, identity, cluster (-1: none)
CLUSTER_STRIDE = 4         # members, then up to three member slots (indices into the bubble records), -1 if unused
_FADE_IN = 0.6             # seconds
FADE_OUT_SECONDS = 0.9     # the mode's fade-out: a bubble's, and a drift layer that cannot advance (the renderer's)
_CHAIN_FADE_IN = 0.35       # free-chain opacity only; preserve the existing logical-level release
_CHAIN_DRIVE_ATTACK, _CHAIN_DRIVE_RELEASE = 1.5, 3.0  # the chain drive follows phrases, not beats
_STREAM_DRIVE_MIDPOINT = 0.68  # fixed midpoint of the combined stream body signal
_STREAM_SPEED_ATTACK = 0.22    # seconds, with a continuous rise even on a full-energy step
_POP_SECONDS = 2.4         # extremely gentle opacity retirement, never geometric implosion
_PUSH_EASES = 0.60         # seconds over which a breath's push reaches the bubble: about as long as a big one takes to shrink
_PUSHED_BY_THEN = 1.0 - math.exp(-FAREWELL_AHEAD / _PUSH_EASES)      # how much of what is owed has come when the farewell looks ahead
# Contact separation: a bounced (or popped) pair moves apart along its contact normal with a decaying
# separation velocity, and any remaining overlap is corrected within about a tenth of a second.
_SEPARATION_SPEED = (0.15, 0.6)   # x WORLD_UNIT per second, scaled by overlap
_SEPARATION_DECAY = 0.45          # seconds
_OVERLAP_CORRECTION = 0.10        # seconds
# A fused pair draws together from where it touched (separation ratio ~1: two shells pressed surface to surface,
# which read as rubbing) to a visible merge, over about this long.
_FUSE_RATIO = 0.72                 # centre distance / (sum of the members' displayed radii) once merged
_FUSE_SECONDS = 0.35
# Drift Direction, in the stream's own frame (across = sideways, depth = toward/away from the stream's side).
_LARGE_RADIUS = (0.075 * WORLD_UNIT, 0.16 * WORLD_UNIT)
_MID_RADIUS = (0.025 * WORLD_UNIT, 0.07 * WORLD_UNIT)
# (musical expansion, deepest rest); the large class's is ``large_body_breathing.LARGE_REACTION``. The quiet handle is
# a contraction depth: 0 keeps the nominal size at rest, 1 rests at the class's deepest size (large at the old .13
# minimum; smalls keep a readable shell). Until 2026-10-24 it was a slope that saturated at .15 and also fed expansion,
# so raising it ABOVE .15 made quiet bubbles bigger. These are response calibrations, not optical/physical constants or
# 2D mechanics.
_SMALL_REACTION = (4.0, 0.35)
# Per-identity excursion (amplitude at the class's smallest size, spread to its largest):
# large 1.12 -> 0.88, small 1.18 -> 0.82, around the authored class response.
_PER_ID_LARGE = (1.12, 0.24)
_PER_ID_SMALL = (1.18, 0.36)
_LANE = 0.26 * WORLD_UNIT  # fixed world spacing transverse to the stream
_WAKE_RETIRE_SECONDS = 1.1  # front-to-tail dissolve of a wake whose emitter pops, merges or exits
_NO_WAKE_PATH = (0.0,) * (6 + 3 * WAKE_POINTS)   # trails and the trail's fields: a bubble without a trail


@dataclass(frozen=True, slots=True)
class ExtrudedBubbleControls:
    """The simulation's inputs from the mode's Settings (ranges are (quiet, loud))."""

    large_count: tuple[float, float] = (6.0, 14.0)
    mid_count: tuple[float, float] = (20.0, 48.0)
    large_size: float = 1.0                # physical-radius multiplier; existing controls preserve 1.0
    small_size: float = 1.0                # independent mid population radius multiplier
    size_variety: float = 0.6               # 0 all alike .. 1 strongly varied (biased small)
    doublets: float = 0.0                   # chance a birth rises already fused with a smaller companion (or two)
    wake_trails: float = 0.0                # share of bubbles trailing a wake of the water they pass through
    soft_tails: float = 0.0                 # share of bubbles with a soft tail: their way is kept for its length
    columns: float = 0.0                    # 0..1 share of bubbles that rise in lines along the stream
    stream_lanes: float = 0.0               # SCENE: 0 whole inlet faces .. 1 births gathered toward the stream's axis
    bubble_spread: float = 1.0               # source-patch width; independent from Columns and particle width
    emission_geometry: str = "BEAM"           # BEAM authored patch / SCENE all physical upstream faces
    surface_scene: bool = False              # authored Sunlit Surface light mode; only governs real water-plane retirement
    floor: tuple[float, float, float] | None = None      # the ground bubbles rise from: height, rise along x and z (None: the deep)
    open_water: OpenWater | None = None      # with a floor, BEAM: they rise from all of it, in loose groups (None: round the Source)
    stream_direction: tuple[float, float] = (0.0, 0.0)   # legacy angle for standalone callers
    stream_path: tuple[float, ...] | None = None       # normalized source/end xyz, authoritative when supplied
    stream_speed: tuple[float, float] = (0.05, 0.16)     # authored normalized length/s, converted once to physical world units
    # Each procedural layer's (quiet, loud) multiple of the stream's speed, placed where Stream Speed's handles are:
    # the particles (specks, bands, marine snow) and the microbubbles (free bead chains, plumes, wake fizz).
    particle_reactivity: tuple[float, float] = (1.0, 1.0)
    microbubble_reactivity: tuple[float, float] = (1.0, 1.0)
    drift: tuple[float, float] = (0.3, 0.8)  # lateral wander 0..1 at quiet, loud
    drift_direction: str = "wander"          # one of DRIFT_DIRECTIONS
    drift_large: tuple[float, float] = (1.0, 1.0)
    drift_small: tuple[float, float] = (1.0, 1.0)
    drift_fused: tuple[float, float] = (1.0, 1.0)
    drift_chains: tuple[float, float] = (0.0, 0.0)
    drift_snow: tuple[float, float] = (0.0, 0.0)
    drift_specks: tuple[float, float] = (0.0, 0.0)
    particle_spread: float = 1.0
    bead_chains: tuple[float, float] = (1.0, 1.0)
    sway: float = 0.4                       # 0..1 side-to-side swing
    emission: tuple[float, float] = (0.3, 1.0)   # particle emission (specks, dust, trails) 0..1 at quiet, loud
    idle: float = 0.5                       # 0..1 gentle resting motion; never a size oscillator
    breathing: tuple[float, float] = (0.0355, 0.18)      # large: quiet contraction depth, loud expansion
    small_pulse: tuple[float, float] = (0.001, 0.10)     # mid: quiet contraction depth, loud expansion
    sustained: float = 0.6                  # 0..1 loud-passage large support and change response; no held-small inflation
    smoothing: float = 0.5                  # 0 snappy .. 1 soft; DISPLAYED radius only, not audio/physics
    extra_calm: float = 0.0                 # 0 off .. 1: small bubbles' band widens with their recent wobble (displayed only)
    decay: float = 0.0                      # 0 off .. 1: the drawn radius falls slower, rises at once (displayed only)
    collision: tuple[float, float, float] = (0.4, 0.3, 0.3)   # Fuse, Pop, Bounce shares
    collision_scope: str = "all"            # "all", "big", "small" or "off"
    lanterns: LanternControls | None = None  # Abyssal Lanterns' clock (the frame runtime's); None: off
    ice: IceControls | None = None           # the ice's, the same way
    led: bool = False                        # the ice scene's order: one bubble leads, the rest keep ways of their own
    drift_ice: tuple[float, float] | None = None   # Drift's share for the ice's lumps and its finest bubbles; None: there are none
    soft_fall: float = 0.0                  # how gently a big bubble begins to shrink after a swell; 0: at full speed
    swell_push: float = 0.0                 # how much of a big bubble's breath carries it on: at 1 its front edge hardly comes back as it shrinks
    swell_pace: float = 0.0                 # how much faster it goes the larger the music makes it: at 1 as much as it grows
    dissolves: bool = False                  # a bubble that meets the surface dissolves there and does not fade
    fades_down: bool = False                 # or it fades there from its top down, and not all of it alike
    leaves_below: float = 0.0                # how far under the surface it goes, by its top (0: when its middle is there), world units
    surface_seconds: float = FADE_OUT_SECONDS    # and how long it takes, by either way
    leans: bool = False                      # something straight lies behind the bubbles (dust, soft tails): how Drift leans it
    lumps: float = 0.0                       # with that order, the loud handle of Ice Chunks: the bubbles set out clear of the lumps


@dataclass(frozen=True, slots=True)
class MusicInput:
    dt: float
    playing: bool
    intensity: float = 0.0                  # passage intensity 0..1
    onsets: tuple[tuple[str, float], ...] = ()   # (kind, weight 0..1) taken this step
    body_bands: tuple[float, float, float] = (0.0, 0.0, 0.0)  # existing full-dynamic bass/mid/high feed
    play_ramping: bool = False               # existing BeatEngine AGC warmup, NOT a new clock


@dataclass(frozen=True, slots=True)
class ExtrudedBubbleSnapshot:
    time: float = 0.0
    bubbles: tuple[float, ...] = ()         # BUBBLE_STRIDE floats each
    clusters: tuple[float, ...] = ()        # CLUSTER_STRIDE floats each
    level: float = 0.0
    flash: float = 0.0
    stream: tuple[float, float, float] = (0.0, 1.0, 0.0)
    stream_speed: float = 0.0
    drift: float = 0.0
    emission: float = 0.0
    sustain: float = 0.0
    travel: float = 0.0                     # how far the stream has carried the water (physical world units, ever rising)
    rays: float = 0.0                       # the light rays' driver (0..1, eased below the top: never pinned)
    shimmer: float = 0.0                    # the rays' shimmer phase (ever rising, faster on the hits)
    motion_phase: float = 0.0              # Integrated music-owned phase for surface, veils, rays and ambient effects
    wakes: tuple[float, ...] = ()          # stable live/retiring emitter records; immutable, wake-only, 8 floats each
    passage: float = 0.0                   # how loud the passage is (0 quiet .. 1 loud): where every Range sits
    chain_activity: float = 0.0            # visibility envelope, independent of movement and shared audio response
    drift_families: tuple = ()             # live DriftFamily descriptors (extruded_bubble_drift_log)
    drift_steps: bytes = b""               # the last STEP_HISTORY float64 drift steps, oldest first
    chain_drive: float = 0.0               # where the free chains sit in their Bead Chains Range (slow, rate-capped)
    drift_knots: bytes = b""               # beside drift_steps: each step's free-chain knot decisions
    particle_travel: float = 0.0           # the particles' own travel (Particle Reactivity x the stream), world units
    microbubble_travel: float = 0.0        # the microbubbles' own travel (Microbubble Reactivity x the stream)
    lanterns: tuple[float, ...] = ()       # Abyssal Lanterns' clock, put here by the frame runtime; empty while off
    ice: tuple[float, ...] = ()            # the ice's, the same way,
    ice_ways: tuple[float, ...] = ()       # with each bubble's place on its way and how far it has frozen there
    ice_joins: tuple[float, ...] = ()      # and how far a formation's joins have frozen
    ice_course: bytes = b""                # what Drift has done to the lumps and the finest bubbles (``DriftCourse.rows``)
    dissolved: tuple[float, ...] = ()      # of each bubble how much is gone at the surface, from its top, and 1 where its fade is that; none while none goes
    leans: tuple[float, ...] = ()          # each bubble's lean by Drift, those just gone too: who, and three numbers
    surface: tuple[float, ...] = ()        # over a floor: the surface's own travel, its swells' height, its glints (0..1)

    @property
    def count(self) -> int:
        return len(self.bubbles) // BUBBLE_STRIDE


@dataclass(slots=True)
class _Bubble:
    ident: int
    large: bool
    x: float
    y: float
    z: float
    radius: float
    phase: float
    current_radius: float = 0.0  # physical target
    touch: float = 0.0           # and with ``hold`` on it, as it is seen: contacts and collision authority
    visual_radius: float = 0.0   # display-only drawn radius per stable ID (display_radius_filter)
    display_latch: float = 0.0   # the filter's reversal deadband: its held radius
    display_dir: int = 0         # the way the drawn radius last moved (+1 grow, -1 shrink)
    display_speed: float = 0.0   # low-passed drawn movement, base radii per second
    display_hold: float = 0.0    # signed seconds a held reversal has stayed on one side
    display_wobble: float = 0.0  # Extra Calm's wobble estimate (display_radius_filter.wobble_step)
    display_target_dir: int = 0  # the way the physical target last moved (Extra Calm)
    display_filtered: float = 0.0  # the filter's own output before Decay (display_radius_filter.decay_step)
    display_fall: float = 0.0    # how fast it shrinks now, under Soft Fall (display_radius_filter.soft_fall)
    alpha: float = 0.0
    lean: tuple[float, float, float] | None = None   # how far aside Drift takes it a unit of the stream, of late
    leaving: bool = False
    dissolves: bool = False     # it leaves at the surface and was whole then: its fade is how much of it still stands
    cut: float = 0.0            # how much of it stood above the surface as it began to
    pace: float = 1.0           # how much faster than the water its swell carries it (``swell_push``, ``swell_pace``)
    owed: float = 0.0           # how far its breath has still to push it, world units
    popping: float = -1.0       # seconds into its pop, -1 when not popping
    pop_alpha: float = 1.0
    hold: float = 1.0           # the share of its radius it is drawn with, held small near the camera (extruded_bubble_lens)
    fades: float = FADE_OUT_SECONDS      # how long its fade takes once it leaves
    cluster: int = -1
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0)   # from its cluster's centre
    push: tuple[float, float, float] = (0.0, 0.0, 0.0)     # decaying contact separation velocity
    # The motion loop's per-bubble constants of ``phase`` (_phase_terms), kept with the phase they came from.
    phase_terms: tuple | None = field(default=None, compare=False, repr=False)


# Display-only radius smoothing (display_radius_filter) at a Smoothing of 1: a reversal must exceed this share of the
# bubble's nominal radius before the drawn radius turns back. Wider than Bubble's .08: EB's sizes swing 30-70 % of the
# radius on a beat, so at the presets' .55 this keeps the old follower's calm (visible flips about equal on three takes)
# with p90 rise lag 11-23 ms instead of 55-65 ms and falls as quick as rises (operator, 30 Nov).
DISPLAY_REVERSAL_BAND = 0.35
# Extra Calm, small bubbles only: the band widens by up to DISPLAY_CALM_GAIN x the recent wobble, the
# wobble at most DISPLAY_CALM_CAP x the band. Gentler than Bubble's (2.0, 1.0): EB's band is already wide. samesea and
# human_heavy1 replayed 60 s each (Preset 1, Smoothing .5) at full Extra Calm: small bubbles' visible flips down 18-19 %,
# medians unchanged, p90 rise and fall at most one 90 Hz tick (10-12 ms) later on samesea and unchanged on human_heavy1, no
# swell missed (a gain of 1.0 cost samesea two ticks). Big bubbles gained nothing (flips within 5 %) for a tick of lag,
# so they keep the plain filter.
DISPLAY_CALM_GAIN = 0.75
DISPLAY_CALM_CAP = 0.5

_LANE_GATHER = 0.6   # Stream Lanes 1: births keep 40% of their distance from the stream's axis

# Over a floor the surface has a clock of its own: slow at rest and a little quicker at the loudest, both of the resting
# rate (``idle_rate``). The music moves how high its swells stand (from and to which level, and how fast they rise and
# settle: a swell, never a beat) and how much it glints (that quicker, a few points of light).
_SURFACE_PACE = (1.1, 1.5)
_SURFACE_SWELLS = (0.38, 0.74)
_SURFACE_RISES, _SURFACE_SETTLES = 0.35, 1.2
_SURFACE_GLINTS, _SURFACE_DIMS = 0.10, 0.55
# Its bubbles rise in loose groups: how many to one, how far they stand apart (world units, near the view), and the share
# that rises alone. A new group, as each large bubble, takes the roomiest of a few places, as they are seen.
_GROUP, _GROUP_WIDE, _ALONE, _PLACES = (3, 6), (1.2, 2.3), 0.24, 9
_CLEAR = {True: 2.5, False: 4.0}          # neither stands right before the eye: how far off its nearest place
# None ever looks larger than this share of its distance (its radius at its fullest), so no one bubble takes the view. Two
# closer in depth than this share of their distance never cross on their way up: born so far apart, and those of one group
# drift as one (their phases this close). The gap left between any two for their drift, in world units.
_LARGEST_SEEN, _ONE_DEPTH, _AS_ONE, _DRIFT_GAP = 0.068, 0.40, 0.12, 0.15
# A hit that stands out sends up a flock of small ones beside those that rise anyway: from what accent on, how many, how
# long from one to the next, and the least from flock to flock (seconds).
_FLOCK_FROM, _FLOCK, _FLOCK_STEP, _FLOCK_EVERY = 0.45, (4, 6), (0.03, 0.13), 1.1


# The ice scene's order (``led``). One bubble leads: its radius (world units, at Large Size 1), its way through the middle of
# the water, so it is in the middle distance from every side, how far along the next one may set out behind it, and how far it
# waits for a way that is free. The other large ones are any share of it between two (less varied: the larger) and go so far
# beside its way, near enough to be seen and never in it.
LEADS = 0.216 * WORLD_UNIT
_LED_MIDDLE, _LED_PAST, _LED_LATE, _LED_NEXT, _LED_WITHIN = (2.4, 2.6), -4.0, 4.0, (0.24, 0.56), (6.4, 12.0)
# Ice is not clear as glass is, so no two of a like size cover each other, a bubble and a lump no more than two bubbles, as the
# scene's home view sees them (its eye) and at their fullest, now and on their way: each new one takes the roomiest of a few
# places, seen at so many steps so far apart, and waits where even that is less than so much room (1: they touch). What is less
# than a share of the other's size may pass before it (a lump a far smaller one: it goes nearly the bubbles' pace, and hung on
# the one that leads), and two that are both seen narrower than so much of their distance pass
# as they like. None is seen wider than the last (the hold near the eye). At their fullest is as a loud song swells them (the
# drive it reaches), and what is wider than so much then passes the eye no nearer than so far: the middle sizes stand in the
# middle distance too.
_LED_EYE, _LED_PLACES, _LED_STEPS, _LED_ROOM = (0.0, -0.18, 15.0), 14, (7, 5.5), 0.95
_LED_LIKE, _LED_FREE, _LED_SEEN, _LED_DRIVE, _LED_NEAR = (0.30, 0.12), 0.028, 0.20, 0.75, (0.40, 8.0)
# At activation every bubble of the water has its place chosen, a hundred choices and more: so many in the first step, the one that
# leads and the large ones before the others, and so many in each step after it (a sixth of a second), so that none is long.
_LED_FILL = (18, 5)


class _LedSeen:
    """What an ordered scene's places are held against, as the home view sees it now and on its way: of each body, by step (the
    last axis is the body, the lumps first), the way to it from the eye, how wide it is seen, and how wide one must be seen to
    be held against it (``least``) and it to be against one, in that one's widths (``like``)."""

    __slots__ = ("way", "to", "wide", "least", "like", "many", "lumps", "read")

    def __init__(self, way, to, wide, least, like) -> None:
        self.way, self.to, self.wide, self.least, self.like = way, to, wide, least, like
        self.many = self.lumps = self.read = 0       # bodies there, how many of them lumps, and bubbles of the simulation's read

    def add(self, off, radius, most, like: float) -> None:
        """``off``: from the eye, by step and body; ``most``: none is seen wider than this (the hold near the eye)."""
        import numpy as np

        far = np.sqrt(np.maximum(np.einsum("sbk,sbk->sb", off, off), 1e-6))
        wide = np.minimum(radius / far, most)
        new = slice(self.many, self.many + wide.shape[1])
        self.to[:, :, new], self.wide[:, new], self.like[new] = (off / far[..., None]).swapaxes(1, 2), wide, like
        self.least[:, new] = np.where(wide > _LED_FREE, like * wide, np.maximum(like * wide, _LED_FREE))
        self.many = new.stop


def under_floor(point, radius: float, floor) -> float:
    """How far a bubble's foot lies under the ground (``ExtrudedBubbleControls.floor``); at most 0 clear of it."""
    return floor[0] + floor[1] * point[0] + floor[2] * point[2] + radius - point[1]


def clear_of_floor(point, direction, radius: float, floor):
    """A birth under the ground carried up the stream until its foot is clear, so all of its fading in is seen and none
    of it breaks through; straight up where the stream climbs too slowly for that."""
    deep = under_floor(point, radius, floor)
    if deep <= 0.0:
        return point
    climb = direction[1] - floor[1] * direction[0] - floor[2] * direction[2]
    if climb < 0.3:
        return point[0], point[1] + deep, point[2]
    return tuple(p + d * deep / climb for p, d in zip(point, direction))


def _crosses(point, radius: float, other, other_radius: float, eye, direction) -> bool:
    """Whether two bubbles carried by one stream cover each other, seen from ``eye``, here or on the way to the surface;
    never when one of them stands clearly behind the other."""
    a, b = (tuple(p - e for p, e in zip(at, eye)) for at in (point, other))
    if abs(math.hypot(*a) - math.hypot(*b)) > _ONE_DEPTH * min(math.hypot(*a), math.hypot(*b)):
        return False
    rise = max(0.0, WATER_SURFACE_Y - max(point[1], other[1])) / direction[1]
    for way in (0.0, 0.5 * rise, rise):
        u, v = (tuple(p + d * way for p, d in zip(at, direction)) for at in (a, b))
        far_u, far_v = math.hypot(*u), math.hypot(*v)
        apart = math.dist(tuple(p / far_u for p in u), tuple(p / far_v for p in v))
        if apart < (radius + 0.5 * _DRIFT_GAP) / far_u + (other_radius + 0.5 * _DRIFT_GAP) / far_v:
            return True
    return False


def _rises_from_all_of_it(controls, direction) -> bool:
    """Whether bubbles rise from all of the floor (``open_water``): BEAM, with a stream that climbs."""
    return (controls.open_water is not None and controls.floor is not None and controls.stream_path is not None
            and controls.emission_geometry != "SCENE" and direction[1] > 0.3)


def gather_toward_stream_axis(point, direction, stream_path, amount: float):
    """Stream Lanes for ordinary SCENE births: the inlet point drawn toward the stream's authored axis (the line along
    ``direction`` through the Source -> End midpoint, the axis the bead lanes and the Ember Band share), keeping its
    place along the stream. Deterministic (no random draw), so Stream Lanes 0 leaves the population untouched."""
    source, end = world_point(stream_path[:3], WORLD_HALF), world_point(stream_path[3:], WORLD_HALF)
    axis = tuple(0.5 * (s + e) for s, e in zip(source, end))
    rel = tuple(p - a for p, a in zip(point, axis))
    along = sum(r * d for r, d in zip(rel, direction))
    keep = 1.0 - _LANE_GATHER * max(0.0, min(1.0, float(amount)))
    return tuple(a + d * along + (r - d * along) * keep for a, d, r in zip(axis, direction, rel))


def _phase_terms(phase: float) -> tuple[float, float, float, float, float]:
    """(phase, sway rate, sway offset, wander offset, deep offset): the parts of the free motion's sines that depend
    on the bubble's stable phase alone, as the motion loop wrote them (the same values, so the same results)."""
    return phase, 1.1 + 0.5 * math.sin(phase), 3.0 * phase, 2.1 * phase, 1.7 * phase


@dataclass(slots=True)
class _Cluster:
    ident: int
    x: float
    y: float
    z: float
    members: list[int] = field(default_factory=list)
    # Connected tree: stable member IDs, admitted world direction and distance / summed radii.
    edges: list[tuple[int, int, tuple[float, float, float], float]] = field(default_factory=list)
    push: tuple[float, float, float] = (0.0, 0.0, 0.0)
    pace: float = 1.0           # as a bubble's own
    owed: float = 0.0


#: Over how much of the stream a bubble's lean settles (units), and the most it leans: what lies behind it swings, never snaps.
_LEANS_OVER, _LEANS_MOST = 3.0, 1.2


def _leaning(speed: float, dt: float) -> tuple[float, float, float]:
    """What a step makes of a lean: how much of it stays, how much of the drift's speed is added, and what one that begins has."""
    return math.exp(-max(0.0, speed) * dt / _LEANS_OVER), dt / _LEANS_OVER, 1.0 / max(speed, 1e-3)


def _leant(lean, drift, leaning) -> tuple[float, float, float]:
    keep, more, begins = leaning
    x, y, z = ((drift[0] * begins, drift[1] * begins, drift[2] * begins) if lean is None else
               (lean[0] * keep + drift[0] * more, lean[1] * keep + drift[1] * more, lean[2] * keep + drift[2] * more))
    long = math.sqrt(x * x + y * y + z * z)
    return (x, y, z) if long <= _LEANS_MOST else (x * _LEANS_MOST / long, y * _LEANS_MOST / long, z * _LEANS_MOST / long)


def _carried(body, way, swell: float, breathed: float, controls, dt: float) -> tuple[float, float, float]:
    """How much farther than the water a big body goes in a step because the music swells it. A swell grows it to all sides
    alike, so its rear edge came back as fast as the stream took it on, and held large it went slowly for its size: it seemed
    to stand (operator, 27 Dec). Shrinking pulls its front edge back in the same way, which read as a judder on a large one: so
    it is carried on by both, and over as long as it takes to shrink, never in a jolt that is spent before that (operator, the
    same day: "too fast to decay"). ``way``: its own velocity, stream and drift; ``swell``: how large it is drawn, of its
    nominal radius; ``breathed``: how far its edge went, either way, since the step before, world units."""
    body.owed += controls.swell_push * breathed
    given = body.owed * (1.0 - math.exp(-dt / _PUSH_EASES))
    body.owed -= given
    fast = math.sqrt(way[0] * way[0] + way[1] * way[1] + way[2] * way[2])
    if fast < 1e-6 or dt <= 0.0:
        body.pace = 1.0
        return 0.0, 0.0, 0.0
    more = controls.swell_pace * max(0.0, swell - 1.0) + given / (fast * dt)
    body.pace = 1.0 + more
    return way[0] * more * dt, way[1] * more * dt, way[2] * more * dt


def stream_vector(around: float, height: float) -> tuple[float, float, float]:
    """Fixed world direction: around 0 is +Y, height tips toward world -Z."""
    a, h = math.radians(around), math.radians(height)
    return math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), -math.sin(h)


def _lerp(pair: tuple[float, float], t: float) -> float:
    return pair[0] + (pair[1] - pair[0]) * t


def idle_activity(level: float) -> float:
    """Existing quiet-band visibility/particle response; no independent clock."""
    amount = max(0.0, min(1.0, float(level) / 0.1))
    return amount * amount * (3.0 - 2.0 * amount)


def share_at_rest(breathing: tuple[float, float], small_pulse: tuple[float, float]) -> float:
    """The least of its own radius any bubble rests at, large or small."""
    return min(_reaction_scale(breathing, 0.0, *_LARGE_REACTION), _reaction_scale(small_pulse, 0.0, *_SMALL_REACTION))


def _passage_curve(intensity: float) -> float:
    """EB's body-derived passage intensity (0 near-silence, ~0.65 a usual passage, 1 loud) as where a Range sits: a usual
    passage a little past the middle, the quietest music near the quiet handle, the loudest at the loud one."""
    value = max(0.0, min(1.0, float(intensity)))
    return value * value * (3.0 - 2.0 * value)


def _stream_drive(intensity: float) -> float:
    """Spread the musical middle of the fixed body scale without flattening either end."""
    value = max(0.0, min(1.0, intensity))
    rise = (value / _STREAM_DRIVE_MIDPOINT) ** 5
    rest = ((1.0 - value) / (1.0 - _STREAM_DRIVE_MIDPOINT)) ** 5
    return rise / (rise + rest)


def _shown_radius(bubble) -> float:
    """The radius the bubble is drawn with (its smoothed display radius, held small near the camera), for laying out fused
    shapes."""
    return (bubble.visual_radius if bubble.visual_radius > 0.0 else bubble.current_radius) * bubble.hold


def _decayed(vector: tuple[float, float, float], dt: float) -> tuple[float, float, float]:
    if vector == (0.0, 0.0, 0.0):
        return vector
    k = math.exp(-dt / _SEPARATION_DECAY)
    out = tuple(v * k for v in vector)
    return (0.0, 0.0, 0.0) if sum(v * v for v in out) < (1e-4 * WORLD_UNIT) ** 2 else out


def _contact_candidates(members: list, cell: float) -> list:
    """Every pair of ``members`` in the same or a neighbouring ``cell``-wide grid cell, lower identity first, frozen
    before any contact response moves a member or changes cluster ownership.

    The order is the cell-by-cell scan's: cells in the order their first member appears, a cell's members in list
    order, then each member's neighbours by cell offset (dx, dy, dz, each -1, 0, 1) and list order. Columns (x, y)
    are looked up once each and a cell's depth neighbours only in its occupied neighbour columns; a neighbourhood
    holding one bubble has no pairs and is skipped.
    """
    floor = math.floor
    columns: dict[tuple[int, int], dict[int, list]] = {}
    cells: list[tuple[tuple[int, int], int, list]] = []      # in first-member order
    for b in members:
        key, cz = (floor(b.x / cell), floor(b.y / cell)), floor(b.z / cell)
        column = columns.get(key)
        if column is None:
            bucket = [b]
            columns[key] = {cz: bucket}
            cells.append((key, cz, bucket))
        elif (bucket := column.get(cz)) is None:
            bucket = column[cz] = [b]
            cells.append((key, cz, bucket))
        else:
            bucket.append(b)
    get = columns.get
    around = {}
    for (cx, cy), column in columns.items():       # occupied neighbour columns, in (dx, dy) order
        around[(cx, cy)] = [found for found in (get((cx - 1, cy - 1)), get((cx - 1, cy)), get((cx - 1, cy + 1)),
                                                get((cx, cy - 1)), column, get((cx, cy + 1)),
                                                get((cx + 1, cy - 1)), get((cx + 1, cy)), get((cx + 1, cy + 1)))
                            if found is not None]
    candidates = []
    for key, cz, bucket in cells:
        neighbours: list = []
        for column in around[key]:
            if (near := column.get(cz - 1)) is not None:
                neighbours += near
            if (near := column.get(cz)) is not None:
                neighbours += near
            if (near := column.get(cz + 1)) is not None:
                neighbours += near
        if len(neighbours) < 2:
            continue
        for a in bucket:
            ident = a.ident
            for b in neighbours:
                if b.ident > ident:
                    candidates.append((a, b))
    return candidates


def _pair_choice(a: int, b: int) -> float:
    """A stable 0..1 number for a pair of identities (the same pair always resolves the same way)."""
    low, high = (a, b) if a < b else (b, a)
    value = (low * 0x9E3779B1 ^ high * 0x85EBCA77) & 0xFFFFFFFF
    value = (value ^ (value >> 15)) * 0x2C1B3C6D & 0xFFFFFFFF
    return ((value ^ (value >> 12)) & 0xFFFFFF) / float(0x1000000)


class ExtrudedBubbleSimulation:
    """The large and mid bubbles of the framed volume, advanced on the logical clock."""

    def __init__(self, seed: int = 0x5EB0) -> None:
        self._seed = int(seed)
        self.reset()

    def reset(self) -> None:
        self._rng = random.Random(self._seed)
        self._bubbles: list[_Bubble] = []
        self._clusters: dict[int, _Cluster] = {}
        self._contacts: dict[tuple[int, int], str] = {}
        self._next_ident = 1
        self._asked = 0               # which third of the bubbles the lens is asked about (``_let_go``)
        self._leader = 0              # which bubble leads (``led``); 0: none yet
        self._led_lumps = None        # the ice scene's lumps, and what its places are held against within a step (``_led_all``)
        self._led_seen: _LedSeen | None = None
        self._led_asked = 0           # how many places have been chosen for it in this step
        self._led_fill = {}           # what of its first water is still to come, by kind
        self._time = 0.0
        self._level = 0.0
        self._chain_activity = 0.0
        self._chain_drive = 0.0       # where the free chains sit in their Range (see advance)
        from widgets.spotify_visualizer.extruded_bubble_drift_log import DriftLog
        # The free chains/snow/specks step log the GPU solver integrates. A reset continues the old log's serial (its
        # families end; new ones are born at the next step, as a family admitted mid-stream is): never a rewind.
        previous = getattr(self, "_drift_log", None)
        self._drift_log = DriftLog(previous.serial if previous is not None else 0)
        self._flash = 0.0
        self._surge = 0.0             # the flow's beat surge: a quick push on each onset, released over half a second
        self._onset_mean = 0.0        # the recent onsets' usual weight, so only accents push the flow
        self._surge_target = 0.0
        self._drift_shown = 0.0       # drift with its surge, as the bubbles move by it
        self._breath = LargeBodyBreath()    # the large bubbles' breathing, its sustain and held body
        self._travel = 0.0
        self._course = DriftCourse()  # what Drift has done to the ice, whose lumps and finest bubbles are never stored
        self._leans: dict[int, tuple[float, float, float]] = {}   # the bubbles' leans, by who; one just gone keeps its own
        self._particle_travel = 0.0   # each procedural layer's own travel: its Reactivity x the stream's speed
        self._microbubble_travel = 0.0
        self._layer_place: float | None = None   # where the layers sit between their quiet and loud handles
        self._motion_phase = 0.0
        self._motion_rate: float | None = None
        self._body_small_envelope = 0.0
        self._surface = (0.0, 0.0, 0.0)   # over a floor: the surface's travel, swells and glints (_advance_surface)
        self._flock, self._flock_at, self._flock_next = 0, 0.0, 0.0   # over open water: a hit's own bubbles still to come
        self._group: tuple | None = None  # over a floor: the loose group being born: its place, width, how far up, phase, how many more
        self._flow_body = 0.0
        self._population_drive = 0.0  # separate audio-owned occupancy eligibility; no display Smoothing
        self._passage = 0.0           # the passage drive every quiet-to-loud Range ramps on (see advance)
        self._small_body_reference = 0.0
        self._last_small_body: float | None = None
        self._ray_lift = 0.0
        self._rays = 0.0
        self._shimmer = 0.0
        self._speed: float | None = None
        self._drift: float | None = None
        self._emission: float | None = None
        self._filled = False
        self._applied_sizes = {True: 1.0, False: 1.0}   # live edits scale SAME-ID radii at the logical owner
        self._spawn_credit = {True: 0.0, False: 0.0}
        self._wake_live: dict[int, tuple[float, ...]] = {}
        self._wake_retiring: dict[int, tuple[float, ...]] = {}
        self._wake_field = WakeField(2 * MAX_BUBBLES)   # trailing bubbles' wakes (live and retiring), by identity
        self._wake_share = (0.0, 0.0)
        self._wake_chosen: dict[int, int] = {}          # 0 neither, 1 a soft tail alone, 2 a wake trail

    @property
    def time(self) -> float:
        return self._time

    # -- population ------------------------------------------------------------------------------------------------

    def _radius(self, large: bool, variety: float) -> float:
        low, high = _LARGE_RADIUS if large else _MID_RADIUS
        mid = (low + high) * 0.5
        # Strong variation with a slight bias to small: a skewed draw widened by the variety.
        draw = self._rng.random() ** 1.6
        return max(low * 0.6, mid + (low + (high - low) * draw - mid) * (0.25 + 0.75 * variety) * 1.4)

    def _somewhere(self, water: OpenWater, large: bool, lean: float, *, clear: float = 0.0) -> tuple[float, float]:
        """A place (x, z) on the floor under the open water, ``clear`` of the view's nearest: as many to a patch of it
        anywhere, so most stand far off; the large ones no farther than its middle. ``lean``: how far the stream carries a
        bubble across on its way up, which begins that much sooner."""
        rng = self._rng
        far = 0.5 * (water.near + water.far) + 2.0 if large else water.far
        for _ in range(16):
            away = rng.uniform(water.near + clear, far)
            side = min(water.broad * away, water.most)
            x = max(-water.most, min(water.most, rng.uniform(-side, side) - 0.5 * lean))
            # Few pass before the stand, and none of them large.
            crowds = x < water.stand[0] and away < water.stand[1] and (large or rng.random() < 0.8)
            if rng.random() * water.most <= side and not crowds:
                break
        return x, water.eye - away

    def _over_floor(self, large: bool, controls: ExtrudedBubbleControls, direction) -> tuple[float, float, float]:
        """Where the next bubble rises over a floor with open water: its place (x, z) and how much of the way up a mature
        population would have it (used at activation alone). Bubble Spread draws the places in to the Source below 1 and
        loosens the groups above it."""
        rng, water = self._rng, controls.open_water
        lean = direction[0] / direction[1] * (WATER_SURFACE_Y - controls.floor[0])

        def seen(x, z):                                     # which way it lies from the view, and how far off
            away = max(water.eye - z, 1.0)
            return x / away, away / 11.0

        def roomiest():
            taken = [seen(b.x, b.z) for b in self._bubbles if b.large is large]
            places = [self._somewhere(water, large, lean, clear=_CLEAR[large]) for _ in range(_PLACES)]
            return max(places, key=lambda p: min((math.dist(seen(p[0] + 0.5 * lean, p[1]), q) for q in taken), default=1.0))

        if large:
            x, z = roomiest()
            up = rng.uniform(0.0, 0.9)
        elif self._group is None and rng.random() < _ALONE:
            x, z = self._somewhere(water, False, lean)
            up = rng.uniform(0.0, 0.94)
        else:
            if self._group is None:
                place = roomiest()
                wide = rng.uniform(*_GROUP_WIDE) * max(1.0, controls.bubble_spread) * (0.7 + 0.02 * (water.eye - place[1]))
                self._group = (place, wide, rng.uniform(0.0, 0.9), rng.uniform(0.0, math.tau), rng.randint(*_GROUP))
            (x, z), wide, up, _phase, _more = self._group
            x, z, up = x + rng.gauss(0.0, wide), z + 0.8 * rng.gauss(0.0, wide), up + 0.05 * rng.uniform(-1.0, 1.0)
        share = max(0.0, min(1.0, controls.bubble_spread))
        source = world_point(controls.stream_path[:3], WORLD_HALF)
        return source[0] + (x - source[0]) * share, source[2] + (z - source[2]) * share, max(0.0, min(0.95, up))

    def _led_on(self, direction, past: float = _LED_PAST) -> bool:
        """Whether the bubble that leads is still on its way through the picture (``past``: so far along the stream)."""
        return any(b.ident == self._leader and b.popping < 0 and not b.leaving
                   and sum((p - c) * d for p, c, d in zip((b.x, b.y, b.z), WORLD_CENTER, direction)) < past for b in self._bubbles)

    def _led_all(self, controls, direction, full):
        """The bubbles and the lumps an ordered scene's places are held against, kept for as long as a step of the simulation
        lasts: what sets out in it is added."""
        import numpy as np

        seen, leader = self._led_seen, LEADS * self._applied_sizes[True]
        if seen is None:
            steps = np.arange(_LED_STEPS[0]) * _LED_STEPS[1]
            many = (_LED_STEPS[0], len(self._bubbles) + MAX_BUBBLES + 80)
            seen = self._led_seen = _LedSeen(steps[:, None, None] * np.array(direction) - _LED_EYE, np.empty((many[0], 3, many[1])), np.empty(many), np.empty(many), np.empty(many[1]))
            if controls.lumps > 0.0:
                if self._led_lumps is None or self._led_lumps.asked != (tuple(direction), controls.lumps):
                    from widgets.spotify_visualizer.extruded_bubble_ice_lumps import LumpsUnderWay

                    self._led_lumps = LumpsUnderWay(direction, controls.lumps)
                at, half = self._led_lumps.at(self._travel + steps, None if controls.drift_ice is None else self._course)
                seen.add(at - _LED_EYE, half, np.minimum(_LED_SEEN * np.minimum(half / leader, 1.0) ** 0.8, self._led_lumps.most), _LED_LIKE[1])
                seen.lumps = seen.many
        rows = [(b.x, b.y, b.z, b.radius * full[b.large]) for b in self._bubbles[seen.read:] if b.popping < 0]
        seen.read = len(self._bubbles)
        if rows:
            others = np.array(rows)
            seen.add(others[:, :3] + seen.way, others[:, 3], _LED_SEEN * np.minimum(others[:, 3] / leader, 1.0) ** 0.8, _LED_LIKE[0])
        return seen

    def _led_rooms(self, places, fullest: float, controls, direction, full):
        """Of each place, how much room a bubble that sets out there has to all of a like size, in the picture and on its way,
        in the two's own radii; how far off as it is seen the next one is; and whether it comes into the picture at all. Of
        places that are not in it as the first is, only that is asked."""
        import numpy as np

        seen = self._led_all(controls, direction, full)
        off = np.array(places) + seen.way
        far = np.sqrt(np.einsum("spk,spk->sp", off, off))
        ahead = -off[..., 2]
        shown = (np.abs(off[..., 0]) < 1.15 * ahead) & (np.abs(off[..., 1]) < 0.75 * ahead) & (ahead > 0.5 * far)
        comes, rooms, spread = shown.any(0), np.full(len(places), 9.0), np.full(len(places), 9.0)
        first = 0 if comes[0] else seen.lumps            # the lumps are asked for the room alone, and out of the picture there is room
        if seen.many == first:
            return rooms, spread, comes
        like = comes == comes[0]
        if not like.all():
            off, far, shown = off[:, like], far[:, like], shown[:, like]
        away = 1.0 - (off / far[..., None]) @ seen.to[:, :, first:seen.many]           # half the square of how far apart
        if seen.many > seen.lumps:
            spread[like] = np.sqrt(np.maximum(2.0 * away[..., seen.lumps - first:].min((0, 2)), 0.0))
        if comes[0]:
            wide = np.minimum(fullest / far, _LED_SEEN * min(fullest / (LEADS * self._applied_sizes[True]), 1.0) ** 0.8)
            mine, theirs = np.where(shown, wide, 0.0)[..., None], seen.wide[:, None, :seen.many]     # out of the picture it is held against none
            counts = (mine > seen.least[:, None, :seen.many]) & (theirs > seen.like[:seen.many] * mine)
            both = mine + theirs
            both *= both
            least = np.min(np.divide(away, both, where=counts, out=np.full(away.shape, 40.5)), (0, 2))
            rooms[like] = np.sqrt(np.maximum(2.0 * least, 0.0))
        return rooms, spread, comes

    def _led_place(self, large: bool, leads: bool, radius: float, controls, direction, faces, anywhere: bool, full):
        """Where the next bubble of an ordered scene comes in (or, at activation, is under way): the one that leads through
        the middle, every other on the ways of its kind (``own_way``), at the roomiest of a few places as they are seen; None
        where all of them are taken. ``full``: how much of its radius a bubble of each kind swells to at its fullest.

        Each place is ``upstream_source``, ``box_entry`` and ``scene_track_length`` written out, the same draws and the same
        numbers: a choice makes many, and at activation every bubble chooses."""
        self._led_asked += 1
        draw, hypot = self._rng.random, math.hypot
        across, deep = stream_basis(direction)
        (ax, ay, az), (ex, ey, ez), (dx, dy, dz) = across, deep, direction
        (cx, cy, cz), (hx, hy, hz) = WORLD_CENTER, WORLD_HALF
        weights = [max(0.0, float(weight)) for weight in faces]
        whole = sum(weights)
        # Of each axis: the face a line comes in by, the one it goes out by, and how much of the way goes along it (a line that
        # goes along none of it is between the two or never in the water).
        still = [abs(d) < 1e-12 for d in direction]
        inlets = tuple(c - math.copysign(h, d) for c, h, d in zip(WORLD_CENTER, WORLD_HALF, direction))
        (ix, ox, sx), (iy, oy, sy), (iz, oz, sz) = (((-math.inf, math.inf, 1.0) if at_rest else (inlet, c + math.copysign(h, d), d))
                                                    for at_rest, inlet, c, h, d in zip(still, inlets, WORLD_CENTER, WORLD_HALF, direction))
        still = [axis for axis in range(3) if still[axis]]
        eye = tuple(p - c for p, c in zip(_LED_EYE, WORLD_CENTER))
        eye_u, eye_v = (sum([r * a for r, a in zip(eye, axis)]) for axis in (across, deep))
        close = radius * full[large] > _LED_NEAR[0]
        places = []
        for _ in range(_LED_PLACES):
            choice, face = draw() * whole, 2
            for axis, weight in enumerate(weights):
                choice -= weight
                if choice <= 0.0 and weight > 0.0:
                    face = axis
                    break
            point = [cx + (-hx + 2.0 * hx * draw()), cy + (-hy + 2.0 * hy * draw()), cz + (-hz + 2.0 * hz * draw())]
            if leads:
                u, v = -_LED_MIDDLE[0] + 2.0 * _LED_MIDDLE[0] * draw(), -_LED_MIDDLE[1] + 2.0 * _LED_MIDDLE[1] * draw()
            else:
                point[face] = inlets[face]
                x, y, z = point
                x, y, z = x - cx, y - cy, z - cz
                u, v = own_way(sum((x * ax, y * ay, z * az)), sum((x * ex, y * ey, z * ez)), False)
                if large and not _LED_WITHIN[0] < hypot(u, v) < _LED_WITHIN[1]:
                    continue
                if close and hypot(u - eye_u, v - eye_v) < _LED_NEAR[1]:
                    continue
            x, y, z = point = cx + ax * u + ex * v, cy + ay * u + ey * v, cz + az * u + ez * v
            enter = max((ix - x) / sx, (iy - y) / sy, (iz - z) / sz)
            if enter > min((ox - x) / sx, (oy - y) / sy, (oz - z) / sz) or any([abs(point[axis] - WORLD_CENTER[axis]) > WORLD_HALF[axis] for axis in still]):
                continue
            x, y, z = x + dx * enter, y + dy * enter, z + dz * enter
            if anywhere:
                near, by = (0.35, 0.55) if leads else (0.025, 0.965)
                on = max(0.0, min((ox - x) / sx, (oy - y) / sy, (oz - z) / sz)) * (near + (by - near) * draw())
                x, y, z = x + dx * on, y + dy * on, z + dz * on
            places.append((x, y, z))
        if not places:
            return None
        rooms, spread, shown = (v.tolist() for v in self._led_rooms(places, radius * full[large], controls, direction, full))
        # As many go where the home view never looks as were drawn there: the water is as full from every other side.
        best = max((i for i in range(len(places)) if shown[i] == shown[0]), key=lambda i: (min(rooms[i], 1.3), spread[i]))
        late = leads and (anywhere or not self._led_on(direction, _LED_LATE))
        return places[best] if late or rooms[best] >= _LED_ROOM else None

    def _spawn(self, large: bool, controls: ExtrudedBubbleControls, direction, *, anywhere: bool) -> None:
        rng = self._rng
        # Columns are localized BEAM authoring; SCENE has whole-face physical
        # distribution rather than assembling lane stripes at the inlet.
        column = (controls.emission_geometry != "SCENE" and controls.columns > 0.0
                  and rng.random() < controls.columns)
        # Admit a prospective PHYSICAL shell, not an arbitrary fixed-size dot.
        # The R42 1.8-world-unit spacing cap was smaller than the sum of two
        # reacted large radii, so apparently well-separated births still clipped
        # and stacked into dense bands on the very next frame.
        radius = self._radius(large, controls.size_variety) * self._applied_sizes[large]
        led = controls.led and controls.emission_geometry == "SCENE" and controls.stream_path is not None
        leads = led and large and not self._led_on(direction)
        if led and large:
            radius = LEADS * self._applied_sizes[large] * (1.0 if leads else _LED_NEXT[1] - (_LED_NEXT[1] - _LED_NEXT[0]) * controls.size_variety * rng.random())
        envelope = self._breath.envelope if large else self._body_small_envelope
        strength = controls.breathing if large else controls.small_pulse
        prospective = radius * _reaction_scale(strength, envelope, *(_LARGE_REACTION if large else _SMALL_REACTION))
        scene = controls.emission_geometry == "SCENE"
        face_weights = (scene_source_face_weights(controls.stream_path[:3], direction)
                        if scene and controls.stream_path is not None else None)
        # BEAM uses an authored local patch; SCENE samples all real upstream
        # faces, weighted by their physical projected areas. Never spawn
        # against the camera and never clamp a rejected birth to a wall.
        # Resample in the world domain. A crowded inlet MUST defer admission,
        # never force a mid-volume birth or manufacture a hidden backlog.
        ledge = _rises_from_all_of_it(controls, direction)
        if ledge or led:
            fullest = {kind: (_PER_ID_LARGE if kind else _PER_ID_SMALL)[0] * _reaction_scale(
                controls.breathing if kind else controls.small_pulse, _LED_DRIVE if led else 1.0, *(_LARGE_REACTION if kind else _SMALL_REACTION))
                for kind in (True, False)}
        if ledge:
            eye = (0.0, 0.0, controls.open_water.eye)
            drawn, swell = radius, prospective / radius
        for _ in range((3 if anywhere or leads else 1) if led else 32):
            if ledge:
                x, z, up = self._over_floor(large, controls, direction)
                point = (x, controls.floor[0] + controls.floor[1] * x + controls.floor[2] * z, z)
                radius = min(drawn, _LARGEST_SEEN * math.dist(point, eye) / fullest[large])
                prospective = radius * swell
            elif led:
                point = self._led_place(large, leads, radius, controls, direction, face_weights, anywhere, fullest)
                if point is None:
                    continue
            elif scene:
                point = upstream_source(rng, direction, face_weights)
                if anywhere:
                    # At activation only: a mature tank, not an instant column
                    # in front of the eye. After startup, births use the same
                    # source-only admission as BEAM.
                    fraction = rng.uniform(0.025, 0.965)
                    distance = scene_track_length(point, direction)
                    point = tuple(p + d * distance * fraction for p, d in zip(point, direction))
                if controls.stream_lanes > 0.0 and controls.stream_path is not None:
                    point = gather_toward_stream_axis(point, direction, controls.stream_path, controls.stream_lanes)
            elif controls.stream_path is not None:
                across, deep_axis = stream_basis(direction)
                anchor = world_point(controls.stream_path[:3], WORLD_HALF)
                noise_a = rng.uniform(-0.55, 0.55) * WORLD_UNIT * max(0.0, controls.bubble_spread)
                noise_b = rng.uniform(-0.55, 0.55) * WORLD_UNIT * max(0.0, controls.bubble_spread)
                point = tuple(anchor[i] + across[i] * noise_a + deep_axis[i] * noise_b for i in range(3))
            else:
                point = (tuple(WORLD_CENTER[i] + rng.uniform(-WORLD_HALF[i], WORLD_HALF[i]) for i in range(3))
                         if anywhere else upstream_source(rng, direction))
            if column:
                across, _ = stream_basis(direction)
                distance = sum(p * a for p, a in zip(point, across))
                lane = round(distance / _LANE) * _LANE + rng.gauss(0.0, _LANE * .06)
                point = tuple(p + a * (lane - distance) for p, a in zip(point, across))
            if controls.stream_path is None and not anywhere and not scene:
                point = box_entry(point, direction)
                if point is None:
                    continue
            elif any(abs(p-c) > h + 1e-8 for p, c, h in zip(point, WORLD_CENTER, WORLD_HALF)):
                continue
            if not anywhere:
                point = tuple(p - d * .08 * WORLD_UNIT for p, d in zip(point, direction))
            if controls.floor is not None:
                point = clear_of_floor(point, direction, prospective, controls.floor)
            if ledge and anywhere:                          # at activation: a mature water, some of them well up already
                rise = up * (WATER_SURFACE_Y - point[1]) / direction[1]
                point = tuple(p + d * rise for p, d in zip(point, direction))
            # Entry spacing is independent of musical count changes and camera.
            # A new bubble cannot materialize already overlapping a recent birth.
            # If every bounded candidate is crowded, defer admission to a later
            # logical capture instead of forcing an intersecting spawn or burst.
            if not anywhere or scene or ledge:
                # Never clip newly admitted bubbles through already visible ones.
                # Also keep mature SCENE startup shells from intersecting.
                # Existing BEAM legacy startup distribution is unchanged.
                # Use the physical radius and the displayed shell's current size;
                # downstream Smoothing must not affect the musical admission rate.
                # An ordered scene's large ones keep apart from all others at their fullest: at rest side by side, they were one at
                # the first loud beat.
                if any(sum((p-q)**2 for p, q in zip(point, (b.x, b.y, b.z))) <
                       (radius * fullest[large] + b.radius * fullest[b.large] if led and (large or b.large) else
                        prospective + max(b.current_radius, b.radius * 0.35) + WORLD_UNIT * .08)**2
                       for b in self._bubbles if b.popping < 0 and not b.leaving):
                    continue
            if ledge and any(_crosses(point, radius * fullest[large], (b.x, b.y, b.z), b.radius * fullest[b.large], eye, direction)
                             for b in self._bubbles if b.popping < 0):
                continue
            break
        else:
            self._group = None
            return False  # crowded inlet: no queued burst and no fake mid-volume birth
        phase = None
        if ledge and not large and self._group is not None:
            place, wide, up, together, more = self._group
            phase = together + _AS_ONE * rng.uniform(-1.0, 1.0)
            self._group = (place, wide, up, together, more - 1) if more > 1 else None
        bubble = _Bubble(self._next_ident, large, *point,
                         radius, rng.uniform(0.0, math.tau) if phase is None else phase,
                         current_radius=prospective, visual_radius=prospective,
                         alpha=1.0 if anywhere else 0.0)
        if leads:
            self._leader = bubble.ident
        self._next_ident += 1
        self._bubbles.append(bubble)
        # Never draw from the stream when Doublets is 0: the population stays exactly what it was.
        if controls.doublets > 0.0 and rng.random() < controls.doublets:
            self._companions(bubble, prospective, controls.floor)
        return True

    def _companions(self, parent: _Bubble, prospective: float, floor) -> None:
        """A birth that rises already fused: one smaller companion touching it (now and then a second), merged as a
        contact fuse merges them (the goals' doublets and triplets). Physical births at the parent, never placed by
        the camera; a crowded spot simply leaves the parent single."""
        rng = self._rng
        for _ in range(1 if rng.random() < 0.8 else 2):
            if len(self._bubbles) >= MAX_BUBBLES:
                return
            share = rng.uniform(0.3, 0.85)
            current = prospective * share
            gap = (prospective + current) * rng.uniform(0.8, 0.95)
            theta, z = rng.uniform(0.0, math.tau), rng.uniform(-1.0, 1.0)
            ring = math.sqrt(max(0.0, 1.0 - z * z))
            axis = (ring * math.cos(theta), ring * math.sin(theta), z)
            point = tuple(p + a * gap for p, a in zip((parent.x, parent.y, parent.z), axis))
            # Inlet births sit on a face: the companion may lie as far outside as the pair's own span, entering with it.
            if any(abs(p - c) > h + gap + current for p, c, h in zip(point, WORLD_CENTER, WORLD_HALF)):
                continue
            if floor is not None and under_floor(point, current, floor) > 0.0:
                continue
            family = set(self._clusters[parent.cluster].members) if parent.cluster >= 0 else {parent.ident}
            if any(sum((p - q) ** 2 for p, q in zip(point, (b.x, b.y, b.z))) <
                   (current + max(b.current_radius, b.radius * 0.35) + WORLD_UNIT * .08) ** 2
                   for b in self._bubbles if b.ident not in family and b.popping < 0 and not b.leaving):
                continue
            companion = _Bubble(self._next_ident, parent.large, *point, parent.radius * share,
                                rng.uniform(0.0, math.tau), current_radius=current, visual_radius=current,
                                alpha=parent.alpha)
            self._next_ident += 1
            self._bubbles.append(companion)
            if not self._fuse(parent, companion):
                self._bubbles.pop()
                return

    # -- one step ----------------------------------------------------------------------------------------------------

    def advance(self, music: MusicInput, controls: ExtrudedBubbleControls, eye: Eye | None = None) -> ExtrudedBubbleSnapshot:
        """``eye``: the camera of the card that is drawn, which holds bubbles small and lets them go; None: there is none."""
        dt = max(0.0, min(0.1, float(music.dt)))
        self._time += dt
        # Musical analysis, activity, flow, emission, and contacts must NEVER use the display smoother.
        # The earlier `soft` multiplier cascaded into already-AGC-processed audio.
        soft = 1.0

        # One band-driven path for live capture and tests. The presence scalar is diagnostic:
        # it can remain at 1 through music and must not manufacture body motion or an idle sine.
        bass, mid, high = (max(0.0, min(1.0, float(v))) if music.playing else 0.0
                           for v in music.body_bands)
        body_sum, intensity = body_level(bass, mid, high)   # population/motion retain their existing normalized driver
        vocal_body = 0.70 * mid + 0.35 * high
        small_body = _soft_top(vocal_body)
        self._level = _follow(self._level, intensity, dt, 0.08 * soft, 0.45 * soft)
        chain_target = idle_activity(self._level)
        # Gentle reappearance even when capture is warm and audio rises at once.
        # Falling visibility keeps the previous quiet-band release exactly;
        # this follower never feeds back into sound, motion or other particles.
        self._chain_activity = min(chain_target, _follow(self._chain_activity, chain_target, dt, _CHAIN_FADE_IN, 0.45)
                                   if music.playing else self._chain_activity)
        # Where every quiet-to-loud Range sits: the runtime derives one fixed-scale
        # passage from the same EB body tuple used above. Shape and follow it here
        # so a phrase, not a beat, moves the endpoints; onsets still add motion on top.
        passage_target = _passage_curve(music.intensity) if music.playing else 0.0
        # Activation can join music already playing: the first fill starts at the passage heard, not at silence.
        self._passage = (passage_target if not self._filled else
                         _follow(self._passage, passage_target, dt, 0.6 * soft, 1.5 * soft))
        passage = self._passage
        # Where the free chains sit in their Bead Chains Range: the passage swung a little by the beat follower, but
        # followed slowly and moved at most CHAIN_FADE_RATE chains a second. Read straight from the beat follower,
        # the fill swung across the chain at its edge on every beat and that whole column blinked off and on.
        drive_target = min(1.0, passage * (0.8 + 0.4 * self._level))
        if not self._filled:
            self._chain_drive = drive_target
        else:
            followed = _follow(self._chain_drive, drive_target, dt, _CHAIN_DRIVE_ATTACK, _CHAIN_DRIVE_RELEASE)
            span = abs(float(controls.bead_chains[1]) - float(controls.bead_chains[0])) * CHAINS_PER_STEP
            if span > 0.0:
                step = CHAIN_FADE_RATE * dt / span
                followed = max(self._chain_drive - step, min(self._chain_drive + step, followed))
            self._chain_drive = followed
        onsets = music.onsets if music.playing else ()
        if onsets:
            self._flash = max(self._flash, max(w for _kind, w in onsets))
        self._flash = _follow(self._flash, 0.0, dt, 0.02, 0.6 * soft)

        level = self._level
        # The large bubbles' envelope, with the sustain and held body the rest of the field reads.
        breath = self._breath
        breath.advance(dt, body_sum, intensity, controls.sustained, music.playing, music.play_ramping)
        sustain = breath.sustain * controls.sustained
        finishing_source_ramp = breath.settling
        # Silence still settles over seconds. Blend into that release continuously;
        # the previous .01 threshold abruptly changed release by 7.5x inside music.
        quiet = max(0.0, 1.0 - intensity / 0.10)
        body_release = (0.10 + 1.40 * quiet * quiet) * soft
        # Small bubbles open on changing vocal/body energy, with restrained held support.
        # A hot mid/high plateau must not inflate the whole small field to hero size.
        # The small lane had the same zero-reference hot-start problem as large,
        # amplified by its 6x clean-change coefficient. During the engine's actual
        # playback warmup, track the source's ramped body without manufacturing
        # repeated vocal onsets; ordinary musical changes keep the original gain.
        if music.playing and (self._last_small_body is None or music.play_ramping or finishing_source_ramp):
            self._small_body_reference = small_body
        self._last_small_body = small_body if music.playing else None
        self._small_body_reference = _follow(self._small_body_reference, small_body, dt, 0.55 * soft, 0.25 * soft)
        small_change = 0.0 if (music.play_ramping or finishing_source_ramp) else max(0.0, small_body - self._small_body_reference)
        # The passage scales the small swell (x0.7 quiet .. x1.3 loud): vocal CHANGE thins out in a loud, held
        # passage, so without it soft songs breathed less as they got louder (audit 2026-10-25). Never a held
        # passage term: a hot vocal plateau must not inflate the whole small field.
        self._body_small_envelope = _follow(self._body_small_envelope,
            _soft_top((0.18 * small_body + (6.0 + 2.0 * sustain) * small_change) * (0.7 + 0.6 * passage)),
            dt, 0.06 * soft, body_release)
        # Counts describe passage occupancy. Motion phase, light and emission must still express
        # changing vocals while that occupancy is held high by bass. Reuse the
        # existing clean small-body envelope; no second band read or response clock.
        # The passage part is the large lane's held body (same fixed-scale knee), eased
        # so flow follows passages, not beats. Level instead sat ~0.7 in ordinary music
        # on the fixed scale and held speed/drift at their loud ends (p05..p95 0.13..0.21
        # of a 0.06..0.20 range on four songs).
        self._flow_body = _follow(self._flow_body, breath.held, dt, 0.35 * soft, 1.0 * soft)
        change_drive = _soft_top(0.70 * self._flow_body + 0.30 * self._body_small_envelope + 0.15 * self._flash)
        # Resting phases barely advance. Sway and shader animation share this integrated musical time.
        idle_rate = 0.03 + 0.06 * max(0.0, min(1.0, controls.idle))
        # Operator-requested +10% RESTING activity for moving actors, NOT for
        # water/surface time or the musical bands. Keep the shared motion_phase
        # untouched: the ocean surface consumes it and must remain unchanged.
        rest_motion_boost = 1.0 + 0.10 * quiet
        motion_target = idle_rate + 1.10 * level + 1.10 * self._body_small_envelope + 0.22 * self._flash + 0.20 * sustain
        if self._motion_rate is None:
            self._motion_rate = motion_target
        self._motion_rate = _follow(self._motion_rate, motion_target, dt, 0.24 * soft, 1.1 * soft)
        self._motion_phase += dt * self._motion_rate
        if controls.floor is not None:
            self._advance_surface(dt, idle_rate)
        # Absolute held energy supports the rays throughout a passage. A positive
        # difference against a learning reference used to fade away even while
        # the body stayed loud, only rebuilding on a dip/recovery.
        ray_body = 0.34 * bass + 0.46 * mid + 0.20 * high
        # Discrete musical event lifts have their own short life; following the
        # already-smoothed flash twice blended successive beats into a bright
        # plateau. Admit the real onset weight once, then decay continuously.
        if onsets and not music.play_ramping:
            self._ray_lift = max(self._ray_lift, min(1.0, max(w for _kind, w in onsets)))
        self._ray_lift = _follow(self._ray_lift, 0.0, dt, 0.08, 0.42)
        # A small, explicitly transient onset accent is separate from the held
        # body. No adaptive reference can consume the sustained contribution.
        ray_target = _soft_top(passage * (0.6 + 0.4 * ray_body + 0.2 * self._ray_lift))
        ray_release = 0.58 + 0.25 * quiet * quiet
        self._rays = _follow(self._rays, ray_target, dt, 0.12,
                             ray_release + min(0.15, 0.20 * ray_release))
        # Integrated phase keeps the shimmer pattern continuous. The transient
        # brightening above is separate from this cosmetic shimmer; no flashing.
        self._shimmer += dt * (idle_rate * rest_motion_boost + 0.6 * change_drive + 1.4 * self._ray_lift)
        direction = (direction_of(controls.stream_path, WORLD_HALF) if controls.stream_path is not None
                     else stream_vector(*controls.stream_direction))
        # Idle still carries a slow stream and drift while paused.
        rest_activity = (0.15 + 0.45 * max(0.0, min(1.0, controls.idle))) * rest_motion_boost
        activity = min(1.0, max(idle_rate * rest_motion_boost + 1.6 * level, rest_activity))
        # Drift's base uses the quiet/loud field strengths. Activity only bounds
        # its transient accent, and idle slowdown applies while paused.
        drift_target = _lerp(controls.drift, passage) * (1.0 if music.playing else rest_activity)
        # Particles have no beat surge: they keep the full passage share.
        emission_target = _soft_top(_lerp(controls.emission, passage * (0.7 + 0.6 * change_drive))
                                    + 0.2 * (controls.emission[1] - controls.emission[0]) * self._flash * passage)
        if self._drift is None:
            self._drift, self._emission = drift_target, emission_target
        self._drift = _follow(self._drift, drift_target, dt, 0.20 * soft, (0.35 + 2.15 * quiet * quiet) * soft)
        emission_release = (0.25 + 1.25 * quiet * quiet) * soft
        self._emission = _follow(self._emission, emission_target, dt, 0.08 * soft,
                                 emission_release + min(0.15, 0.20 * emission_release))
        # A shared beat accent pushes the stream and drift toward their loud handles
        # and lets go over about half a second.
        # Only onsets that stand out from the recent ones push (music sends ~10 a second: every one pushing held the
        # surge as a constant offset, not pulses).
        accent = 0.0
        if onsets and not music.play_ramping:
            weight = min(1.0, max(w for _kind, w in onsets))
            accent = 1.6 * max(0.0, weight - 1.15 * self._onset_mean) / max(0.25, 1.0 - self._onset_mean)
            self._onset_mean = _follow(self._onset_mean, weight, dt, 1.5, 1.5)
            self._surge_target = max(self._surge_target, min(1.0, accent))
        self._surge_target = _follow(self._surge_target, 0.0, dt, 0.02, 0.32)
        # Eased in over about a tenth of a second: a push, never a step in velocity.
        self._surge = _follow(self._surge, self._surge_target, dt, 0.1, 0.05)
        push = self._surge * (0.25 + 0.75 * passage)
        # The stream reads the existing ramped body input before the shared passage follower.
        # The bass-led body sum keeps vocal and body changes legible inside a held passage.
        # The beat spends only remaining headroom. Smooth the combined target once, with the
        # established gentle release into silence. Only paused motion uses the idle factor.
        if music.playing:
            drive = _stream_drive(0.70 * music.intensity + 0.30 * min(1.0, body_sum))
            place_target = drive + (1.0 - drive) * push
            speed_target = _lerp(controls.stream_speed, place_target)
        else:
            place_target = 0.0
            speed_target = controls.stream_speed[0] * rest_activity
        if self._speed is None:
            self._speed = speed_target
        self._speed = _follow(self._speed, speed_target, dt, _STREAM_SPEED_ATTACK,
                              0.65 + 2.35 * quiet * quiet)
        # The layers' place between their handles: Stream Speed's own place (quiet 0 .. loud 1, the quiet end while
        # paused), followed as the stream's speed is, so a layer's handles act where Stream Speed's do even when
        # Stream Speed's handles are equal.
        if self._layer_place is None:
            self._layer_place = place_target
        self._layer_place = _follow(self._layer_place, place_target, dt, _STREAM_SPEED_ATTACK,
                                    0.65 + 2.35 * quiet * quiet)
        drift_live = self._drift + max(0.0, controls.drift[1] * activity - self._drift) * push
        self._drift_shown = drift_live
        speed = self._speed * WORLD_UNIT
        # The procedural layers move by their own travel, never by time x a changing speed, so a change of speed never
        # makes them jump: each is the stream's speed times its Reactivity at the layers' place (1x on both handles is
        # exactly the stream's travel).
        self._travel += speed * dt
        if controls.drift_ice is not None:
            self._course.advance(dt, self._travel, self._motion_phase, controls.drift_direction,
                                 drift_live * max(-1.0, min(2.0, _lerp(controls.drift_ice, passage))) * WORLD_UNIT)
        particle_speed = speed * _lerp(controls.particle_reactivity, self._layer_place)
        microbubble_speed = speed * _lerp(controls.microbubble_reactivity, self._layer_place)
        self._particle_travel += particle_speed * dt
        self._microbubble_travel += microbubble_speed * dt

        # Nominal sizes belong to the physical simulation. Changing Settings acts on existing stable IDs,
        # and is reflected in contacts, wakes, and rendering; no camera-dependent scaling or respawn.
        for large, requested in ((True, controls.large_size), (False, controls.small_size)):
            target_size = max(0.5, min(2.0, requested))
            previous = self._applied_sizes[large]
            if target_size != previous:
                ratio = target_size / previous
                for bubble in self._bubbles:
                    if bubble.large is large:
                        bubble.radius *= ratio
                self._applied_sizes[large] = target_size

        # Population is a distinct, slowly settling music consumer. The earlier max-band
        # `level` jumped to its ceiling on a single normalized bass/vocal band and
        # handed BOTH populations their authored loud-end counts almost continuously.
        # Broad-body eligibility must be strong to reach that endpoint; unlike a binary
        # gate, the monotonic curve remains responsive throughout the range. The
        # follower shares this logical tick and is deliberately independent of the
        # display-radius Smoothing setting.
        breadth = passage * (0.8 + 0.4 * (0.42 * bass + 0.39 * mid + 0.19 * high))
        population_target = max(0.0, min(1.0, breadth))
        self._population_drive = (population_target if not self._filled else
                                  _follow(self._population_drive, population_target, dt, 0.28, 1.05))
        # Preserve authored quiet/loud endpoints, operator's identity/fade semantics,
        # and the existing bounded entry/retirement path. No burst from audio peaks.
        targets = {True: int(round(min(MAX_BUBBLES, _lerp(controls.large_count, self._population_drive)))),
                   False: int(round(min(MAX_BUBBLES, _lerp(controls.mid_count, self._population_drive))))}
        if targets[True] + targets[False] > MAX_BUBBLES:
            targets[False] = MAX_BUBBLES - targets[True]
        live = {True: [b for b in self._bubbles if b.large and not b.leaving and b.popping < 0],
                False: [b for b in self._bubbles if not b.large and not b.leaving and b.popping < 0]}
        present_large = sum(b.large for b in self._bubbles)
        present = {True: present_large, False: len(self._bubbles) - present_large}
        limits = {True: min(MAX_BUBBLES, round(max(controls.large_count))),
                  False: min(MAX_BUBBLES, round(max(controls.mid_count)))}
        ledge = _rises_from_all_of_it(controls, direction)
        carries = controls.swell_push > 0.0 or controls.swell_pace > 0.0
        self._led_seen, self._led_asked = None, 0
        if controls.led and not self._filled and controls.emission_geometry == "SCENE":
            self._led_fill = dict(targets)
        if ledge and accent > _FLOCK_FROM and self._flock <= 0 and self._time >= self._flock_next:
            self._flock, self._flock_next, self._flock_at, self._group = (
                self._rng.randint(*_FLOCK), self._time + _FLOCK_EVERY, self._time, None)
        for large in (True, False):
            if self._led_fill.get(large):
                while self._led_fill[large] and self._led_asked < _LED_FILL[self._filled]:
                    self._led_fill[large] -= 1
                    if present[large] >= targets[large]:
                        self._led_fill[large] = 0
                    elif len(self._bubbles) < MAX_BUBBLES:
                        present[large] += bool(self._spawn(large, controls, direction, anywhere=True))
                continue
            if not self._filled:
                # A physical Source node does not imply a mature population has
                # magically appeared halfway through its journey on startup.
                # Admit it using the same bounded inflow as later music changes.
                if (controls.stream_path is None or controls.emission_geometry == "SCENE"
                        or ledge):
                    for _ in range(targets[large]):
                        # Finite attempts; never weaken spacing just to reach
                        # authored occupancy or allocate beyond MAX_BUBBLES.
                        # Fused companions count toward the occupancy they join.
                        if sum(1 for b in self._bubbles if b.large == large) >= targets[large]:
                            break
                        self._spawn(large, controls, direction, anywhere=True)
                continue
            if ledge and not large and self._flock > 0 and self._time >= self._flock_at:
                if present[large] < min(MAX_BUBBLES - present[True], limits[large] + _FLOCK[1]):
                    self._flock, self._flock_at = self._flock - 1, self._time + self._rng.uniform(*_FLOCK_STEP)
                    present[large] += bool(self._spawn(large, controls, direction, anywhere=False))
                    continue                                # at most one birth a class and step, here too
                self._flock = 0                             # no room: it goes with its hit, never later
            shortage = targets[large] - len(live[large])
            # The one that leads comes when its turn is, in a quiet passage too: one more for as long as it takes.
            due = controls.led and large and targets[large] > 0 and not self._led_on(direction)
            if due or (shortage > 0 and present[large] < limits[large]):
                # Population handles are an OCCUPANCY ceiling, not permission to
                # generate an entire deficit in a few frames. The old threshold
                # 1/target made the inlet deliver O(target) bubbles per second,
                # causing musical and startup bands even with large Spread.
                # Admit by actual stream throughput (distance/s) over authored
                # path length, with a small resting inlet. No new timer/clock.
                if controls.emission_geometry == "SCENE":
                    # One finite physical tank. Distributed births admit at
                    # the faces, never through a screen-space viewport.
                    faces = (scene_source_face_weights(controls.stream_path[:3], direction)
                             if controls.stream_path is not None else None)
                    passage = max(WORLD_UNIT, scene_mean_passage(direction, faces))
                elif ledge:
                    passage = max(WORLD_UNIT, (WATER_SURFACE_Y - controls.floor[0]) / direction[1])
                elif controls.stream_path is not None:
                    source = world_point(controls.stream_path[:3], WORLD_HALF)
                    end = world_point(controls.stream_path[3:], WORLD_HALF)
                    passage = max(WORLD_UNIT, math.dist(source, end))
                else:
                    passage = 2.0 * WORLD_HALF[1]
                # Big ones that their swell carries on are through sooner, so the next come sooner too.
                paces = [b.pace for b in live[large]] if large and carries else ()
                goes = max(0.0, speed) * (sum(paces) / len(paces) if paces else 1.0)
                inlet_per_second = min(12.0, 0.4 + goes * targets[large] / passage)
                self._spawn_credit[large] = min(1.0, self._spawn_credit[large] + dt * inlet_per_second)
                # At most one birth per logical capture; never accumulate a
                # multi-birth burst while Source is blocked.
                if self._spawn_credit[large] >= 1.0 and len(self._bubbles) < MAX_BUBBLES:
                    self._spawn_credit[large] -= 1.0
                    if self._spawn(large, controls, direction, anywhere=False):
                        present[large] += 1
                    else:
                        self._spawn_credit[large] = 0.0
            elif shortage < 0:
                self._spawn_credit[large] = 0.0
                # Reduced musical occupancy closes the inlet; it must NOT kill
                # already travelling identities midstream. They continue to
                # their physical end/boundary and release there. The next high
                # passage opens the same inlet again, without scene-wide pops.
                # Counts can temporarily exceed the musical target during this
                # physical drain. MAX_BUBBLES/limits still bound total residency.
        self._filled = True

        # Shared forward stream transport, with independent drift and sway across it.
        across, depth_axis = stream_basis(direction)
        big_scale = _reaction_scale(controls.breathing, self._breath.envelope, *_LARGE_REACTION)
        small_scale = _reaction_scale(controls.small_pulse, self._body_small_envelope, *_SMALL_REACTION)
        # Authored rest (drive 0): per-identity variation never moves it.
        big_rest = _reaction_scale(controls.breathing, 0.0, *_LARGE_REACTION)
        small_rest = _reaction_scale(controls.small_pulse, 0.0, *_SMALL_REACTION)
        # Authored loud handle = the class's maximum expansion; per-identity excursion
        # eases toward it and never passes it.
        big_top = _reaction_scale(controls.breathing, 1.0, *_LARGE_REACTION)
        small_top = _reaction_scale(controls.small_pulse, 1.0, *_SMALL_REACTION)
        self._hold(eye)
        # Per-identity visual radius is display-only (display_radius_filter: a reversal deadband, then a speed-aware
        # low-pass): no oscillators, no smoothing of music or of the instantaneous physical collision radius.
        visual_smoothing = max(0.0, min(1.0, float(controls.smoothing)))
        smoothing_on = visual_smoothing > 0.001
        filter_dt = min(0.05, max(1.0 / 240.0, dt))
        move_alpha = display_radius_filter.speed_alpha(filter_dt)
        filter_step = display_radius_filter.step
        calm = max(0.0, min(1.0, float(controls.extra_calm)))
        decay = max(0.0, min(1.0, float(controls.decay)))
        decay_step, soft_fall = display_radius_filter.decay_step, display_radius_filter.soft_fall
        soft = max(0.0, min(1.0, float(controls.soft_fall)))
        # Per class, the factors each bubble's expressions below would otherwise rebuild (same values, same order).
        classes = {large: (self._applied_sizes[large], low, high - low, amplitude, spread, rest, class_scale - rest,
                           top, top - rest)
                   for large, (low, high), (amplitude, spread), (class_scale, rest, top) in (
                       (True, _LARGE_RADIUS, _PER_ID_LARGE, (big_scale, big_rest, big_top)),
                       (False, _MID_RADIUS, _PER_ID_SMALL, (small_scale, small_rest, small_top)))}
        drawn_before = {b.ident: b.visual_radius for b in self._bubbles if b.large} if carries else {}
        for b in self._bubbles:
            # Per-identity response, as accepted 2D sizes each bubble's sensitivity and
            # timing by its own size: within its class a smaller bubble swings a little
            # further above the authored rest and settles a little faster, so identities
            # stop breathing in lockstep. The rest itself is shared and unchanged.
            # Deterministic from nominal size; no oscillator or randomness.
            applied, low, span, amplitude, spread, rest, swell, top, headroom = classes[b.large]
            size_t = max(0.0, min(1.0, (b.radius / applied - low) / span))
            scale = rest + swell * (amplitude - spread * size_t)
            if scale > rest and top > rest:
                scale = rest + _soft_top(scale - rest, headroom, 0.85)
            previous_target = b.current_radius
            current = b.current_radius = b.radius * scale
            b.touch = current * b.hold
            shown = b.visual_radius
            if shown <= 0.0 or not smoothing_on:
                b.visual_radius = b.display_latch = b.display_filtered = current
                b.display_dir = b.display_target_dir = 0
                b.display_speed = b.display_hold = b.display_wobble = b.display_fall = 0.0
            elif dt > 0.0:
                extra = 0.0
                if calm > 0.0 and not b.large:
                    b.display_wobble, b.display_target_dir = display_radius_filter.wobble_step(
                        b.display_wobble, previous_target, b.display_target_dir, current, b.radius, filter_dt)
                    extra = display_radius_filter.calm_band(b.display_wobble, calm, DISPLAY_CALM_GAIN, DISPLAY_CALM_CAP,
                                                            DISPLAY_REVERSAL_BAND, visual_smoothing)
                elif b.display_target_dir:
                    b.display_target_dir = 0
                    b.display_wobble = 0.0
                # A smaller bubble settles a little faster (pace), so identities stop breathing in lockstep.
                filtered = b.display_filtered if b.display_filtered > 0.0 else shown
                (filtered, b.display_latch, b.display_dir, b.display_speed, b.display_hold,
                 _held) = filter_step(filtered, b.display_latch, b.display_dir, b.display_speed, b.display_hold, current,
                                      b.radius, visual_smoothing,
                    filter_dt, DISPLAY_REVERSAL_BAND, move_alpha, 0.75 + 0.5 * size_t, 1e-6, extra)
                b.display_filtered = filtered
                if soft > 0.0 and b.large:
                    b.visual_radius, b.display_fall = soft_fall(shown, b.display_fall, filtered, filter_dt, decay, soft)
                else:
                    b.visual_radius, b.display_fall = decay_step(shown, filtered, filter_dt, decay), 0.0
        t = self._motion_phase
        steering = controls.drift_direction if controls.drift_direction in DRIFT_DIRECTIONS else "wander"
        meander = 1.0 if steering == "wander" else _STEERED_WANDER
        axis_origin = (world_point(controls.stream_path[:3], WORLD_HALF)
                       if controls.stream_path is not None and controls.emission_geometry != "SCENE"
                       else WORLD_CENTER)
        self._advance_free_drift(controls, direction, across, depth_axis, axis_origin, drift_live,
                                 (microbubble_speed, particle_speed), dt)
        large_drift, small_drift, group_drift = (
            drift_live * max(-1., min(2., _lerp(pair, self._passage)))
            for pair in (controls.drift_large, controls.drift_small, controls.drift_fused))
        # drift_velocity written out for the per-bubble loop: each left-to-right product's per-tick head is computed
        # once (same values, same order), and a heading that ignores position and phase is steered once per class.
        # A slowly changing sine can still be a fast velocity; its amplitude must settle too.
        sway = controls.sway * WORLD_UNIT * 0.06 * min(1.0, self._motion_rate) * rest_motion_boost
        # Stream Speed is shared physical transport, independent of size,
        # birth opacity and fusion. Drift/sway/contact pushes remain additive.
        stream = (direction[0] * speed, direction[1] * speed, direction[2] * speed)
        t37, t83, t29 = t * .37, t * .83, t * .29
        fixed_heading = steering in ("wander", "left", "right", "diagonal")
        actors = {}
        for large, actor_drift in ((True, large_drift), (False, small_drift)):
            amount = actor_drift * WORLD_UNIT
            heading = (_drift_steer(steering, WORLD_CENTER, 0.0, t, direction, across, depth_axis, axis_origin, amount)
                       if fixed_heading else None)
            actors[large] = (amount, meander * amount * .05, meander * amount * .015, heading)
        (a0, a1, a2), (e0, e1, e2) = across, depth_axis
        leaning = _leaning(speed, dt) if controls.leans else None
        for b in self._bubbles:
            if b.cluster >= 0:
                continue
            amount, wander_scale, deep_scale, heading = actors[b.large]
            phase = b.phase
            terms = b.phase_terms
            if terms is None or terms[0] is not phase:
                terms = b.phase_terms = _phase_terms(phase)
            _phase, sway_rate, sway_offset, wander_offset, deep_offset = terms
            swing = sway * math.sin(t * sway_rate + sway_offset)
            wander = wander_scale * (math.sin(t37 + phase) + .6 * math.sin(t83 + wander_offset))
            deep = deep_scale * math.sin(t29 + deep_offset)
            if heading is None:
                heading = _drift_steer(steering, (b.x, b.y, b.z), phase, t, direction, across, depth_axis,
                                       axis_origin, amount)
            push = b.push
            b.x += dt * (stream[0] + a0 * swing + push[0] + (a0 * wander + e0 * deep + heading[0]))
            b.y += dt * (stream[1] + a1 * swing + push[1] + (a1 * wander + e1 * deep + heading[1]))
            b.z += dt * (stream[2] + a2 * swing + push[2] + (a2 * wander + e2 * deep + heading[2]))
            if push != (0.0, 0.0, 0.0):
                b.push = _decayed(push, dt)
            if carries and b.large:
                x, y, z = _carried(b, tuple(stream[k] + across[k] * swing + (across[k] * wander + depth_axis[k] * deep + heading[k])
                                            for k in range(3)),
                                   b.visual_radius / b.radius, abs(b.visual_radius - drawn_before[b.ident]) * b.hold, controls, dt)
                b.x += x
                b.y += y
                b.z += z
            if leaning is not None:
                b.lean = _leant(b.lean, (a0 * wander + e0 * deep + heading[0], a1 * wander + e1 * deep + heading[1],
                                         a2 * wander + e2 * deep + heading[2]), leaning)
        if self._clusters:
            self._advance_clusters(steering, meander, group_drift, t, direction, across, depth_axis, axis_origin,
                                   speed, dt, leaning, (controls, drawn_before) if carries else None)

        self._collide(controls, dt)
        if controls.floor is not None:
            self._stand(controls.floor, rising=direction[1] > 0.1)

        # In Sunlit Surface, let the bubble visibly REACH the ACTUAL water plane
        # before starting its EOL fade. R42 triggered on the upper rim, then
        # spent the entire 0.9 s fade while the centre was still submerged.
        # At low stream speed that looked like an early death far below the sky. In Deep Light, retain the finite authored
        # End plane (including horizontal / descending streams) exactly as before.
        # Neither camera pose nor musical occupancy can trigger retirement.
        if controls.surface_scene and direction[1] > 0.1:
            self._meet_surface(controls)
        elif controls.emission_geometry == "SCENE":
            # SCENE's exit is the far physical box face for each individual
            # track, not the global End dot acting as a sink. The ordinary
            # world-boundary EOL below already handles this, and retains
            # stable identities through their gentle fade.
            pass
        elif controls.stream_path is not None:
            end = world_point(controls.stream_path[3:], WORLD_HALF)
            for b in self._bubbles:
                if b.popping >= 0.0 or b.leaving:
                    continue
                passed_end = sum((p - stop) * axis for p, stop, axis in
                                 zip((b.x, b.y, b.z), end, direction))
                if passed_end >= 0.0:
                    b.leaving = True

        if eye is not None:
            self._let_go(eye, stream, controls)

        # Fades, pops and leaving.
        kept: list[_Bubble] = []
        # _outside(b), written out with its per-axis bounds (each `half + WORLD_MARGIN`, as summed there) hoisted.
        (cx, cy, cz), surface_scene = WORLD_CENTER, controls.surface_scene
        bx, by, bz = (h + WORLD_MARGIN for h in WORLD_HALF)
        # A formation is one body (operator, 8 Dec: formations never unfuse, so pops and lifetime are shared): a member
        # that pops (a Pop collision picks one member) or leaves (water surface, end plane, world edge: per member)
        # takes every member with it at this same step, so no fused surface ever fades on one side. A leaving formation's
        # members fade in proportion (a member fuses at alpha >= 0.6, maybe still fading in): every one reaches zero at
        # the same step, never the dimmer one pruned while its partner still shows.
        by_ident = {b.ident: b for b in self._bubbles} if self._clusters else {}
        leave_share: dict[int, float] = {}
        for cluster in self._clusters.values():
            members = [by_ident[i] for i in cluster.members if i in by_ident]
            popping = max((m.popping for m in members), default=-1.0)
            if popping >= 0.0:
                for m in members:
                    if m.popping < 0.0:
                        m.pop_alpha, m.popping = m.alpha, popping
            elif any(m.leaving or abs(m.x - cx) > bx + (r := m.current_radius) or abs(m.y - cy) > by + r
                     or abs(m.z - cz) > bz + r or (surface_scene and m.y - r > WATER_SURFACE_Y) for m in members):
                lead = max(m.alpha for m in members)
                for m in members:
                    m.leaving = True
                    if 0.0 < m.alpha < lead:
                        leave_share[m.ident] = m.alpha / lead
        for b in self._bubbles:
            if b.popping >= 0.0:
                b.popping += dt
                t = min(1.0, b.popping / _POP_SECONDS)
                b.alpha = b.pop_alpha * (1.0 - t * t * (3.0 - 2.0 * t))
            elif b.leaving or (abs(b.x - cx) > bx + (r := b.current_radius) or abs(b.y - cy) > by + r
                               or abs(b.z - cz) > bz + r or (surface_scene and b.y - r > WATER_SURFACE_Y)):
                b.leaving = True
                share = leave_share.get(b.ident)
                b.alpha = max(0.0, b.alpha - dt / b.fades if share is None else b.alpha - dt / b.fades * share)
            else:
                b.alpha = min(1.0, b.alpha + dt / _FADE_IN)
            if b.alpha > 0.0 or (b.popping < 0.0 and not b.leaving):
                kept.append(b)
            else:
                self._contacts = {pair: response for pair, response in self._contacts.items() if b.ident not in pair}
        self._bubbles = kept
        self._prune_clusters()
        return self._snapshot(direction, speed, controls, dt)

    def _hold(self, eye: Eye | None) -> None:
        """How small each bubble is held near the camera: it touches and joins others as it is drawn."""
        if eye is None or eye.held <= 0.0 or not self._bubbles:
            for b in self._bubbles:
                b.hold = 1.0
            return
        import numpy as np

        rows = np.array([(b.x, b.y, b.z, b.radius) for b in self._bubbles])
        held = held_share(rows[:, :3], rows[:, 3], eye.at, eye.high, eye.held, eye.leads, (eye.right, eye.up, eye.back), eye.wide / eye.high)
        for b, share in zip(self._bubbles, held.tolist()):
            b.hold = share

    def _let_go(self, eye: Eye, stream: tuple[float, float, float], controls: ExtrudedBubbleControls) -> None:
        """A bubble that the lens would blur into a smear, now or a moment on, fades out for good: it leaves, as one at the end
        of its way does. A formation is one body and goes as one. A third of the bubbles is asked each step: it is early enough."""
        ex, ey, ez = eye.at
        far = tuple(FAREWELL_AHEAD * v for v in stream)
        reach, widest = math.hypot(*far), 1.0 + 1.0 / (LENS_COVERS[0] * min(eye.wide, eye.high))

        def farther(b) -> float:
            """How many times as far as the water a swell takes it until then: by the pace it holds and by what is left of a push,
            never by a push's own speed, which is over long before: a beat would decide who goes."""
            more = controls.swell_pace * max(0.0, b.visual_radius / b.radius - 1.0) if b.large else 0.0
            owed = _PUSHED_BY_THEN * (self._clusters[b.cluster] if b.cluster >= 0 else b).owed if controls.swell_push > 0.0 else 0.0
            return 1.0 + more + (owed / reach if reach > 0.0 else 0.0)

        on = eye.focus + reach * max(map(farther, self._bubbles), default=1.0)
        self._asked = (self._asked + 1) % 3
        for b in self._bubbles[self._asked::3]:
            x, y, z, near = b.x - ex, b.y - ey, b.z - ez, on + widest * b.radius
            if b.leaving or x * x + y * y + z * z > near * near:      # farther off the lens leaves all of it
                continue
            place, own, held, ahead = (b.x, b.y, b.z), b.radius, b.radius * b.hold, tuple(v * farther(b) for v in far)
            if (lets_go(eye, place, own, held) >= FAREWELL_FROM
                    and lets_go(eye, tuple(p + a for p, a in zip(place, ahead)), own, held) >= 0.5):
                continue
            for m in self._bubbles if b.cluster >= 0 else (b,):
                if m is b or m.cluster == b.cluster:
                    m.leaving, m.popping, m.fades = True, -1.0, FAREWELL

    def _meet_surface(self, controls: ExtrudedBubbleControls) -> None:
        """Which bubbles begin to go at the surface. From below it looks as if a bubble were there long before it is, and a
        large one stood half out of the water for seconds (operator, 27 Dec): ``leaves_below`` lets it go that much sooner, by its
        top, which is where it goes first (a large one fully so from a third of its radius on: 0 is its middle, with no step
        between). By its steady radius, so no beat decides it."""
        below = controls.leaves_below
        for b in self._bubbles:
            if b.popping >= 0.0 or b.leaving or b.y + below + min(3.0 * below, b.radius * b.hold) < WATER_SURFACE_Y:
                continue
            b.leaving = True
            body = [m for m in self._bubbles if m.cluster == b.cluster] if b.cluster >= 0 else (b,)
            cut = 0.0
            if controls.dissolves or controls.fades_down:
                # A body that is still coming into sight fades as it is, and one that already leaves goes on as it does.
                if all(m.alpha >= 1.0 and m.popping < 0.0 for m in body):
                    cut = self._above_surface(body)
                    for m in body:
                        m.dissolves, m.cut = True, cut
            for m in body:
                m.fades = max(controls.surface_seconds * (1.0 - cut), 1e-3)     # the edge goes on at its pace from where the water has it

    @staticmethod
    def _above_surface(body) -> float:
        """How much of a body's height, as it is drawn, stands above the surface."""
        top = max(m.y + _shown_radius(m) for m in body)
        if top <= WATER_SURFACE_Y:
            return 0.0
        return min(1.0, (top - WATER_SURFACE_Y) / max(top - min(m.y - _shown_radius(m) for m in body), 1e-6))

    def _gone_at_surface(self, controls: ExtrudedBubbleControls) -> tuple[float, ...]:
        """Of each bubble how much is gone, from its top down, and 1 where its fade is that alone. What stands above the surface
        is gone, and once it leaves the edge runs on from there. A formation has one edge."""
        if not controls.surface_scene or not (controls.dissolves or controls.fades_down):
            return ()
        bodies: dict[int, list[_Bubble]] = {}
        for b in self._bubbles:
            if b.cluster >= 0:
                bodies.setdefault(b.cluster, []).append(b)
        above = {who: self._above_surface(body) for who, body in bodies.items()}
        gone = []
        for b in self._bubbles:
            cut = above[b.cluster] if b.cluster >= 0 else self._above_surface((b,))
            gone.append((b.cut + (1.0 - b.cut) * (1.0 - b.alpha), 1.0) if b.dissolves else (cut, 0.0))     # going, it only goes
        return tuple(chain.from_iterable(gone)) if any(share > 0.0 for share, _whole in gone) else ()

    def _advance_surface(self, dt: float, idle_rate: float) -> None:
        """The surface over a floor: its travel by its own slow clock, its swells' height after the level, its glints after
        the hits. They have a least of their own (0: the surface at rest) and only rise from it."""
        travel, swells, glints = self._surface
        low, high = _SURFACE_SWELLS
        t = max(0.0, min(1.0, (self._level - low) / (high - low)))
        high_water = t * t * (3.0 - 2.0 * t)
        self._surface = (travel + dt * idle_rate * _lerp(_SURFACE_PACE, self._passage),
                         _follow(swells, high_water, dt, _SURFACE_RISES, _SURFACE_SETTLES),
                         _follow(glints, min(1.0, self._flash) * (0.4 + 0.6 * self._passage), dt, _SURFACE_GLINTS, _SURFACE_DIMS))

    def _advance_clusters(self, steering, meander, group_drift, t, direction, across, depth_axis, axis_origin,
                          speed, dt, leaning=None, carries=None) -> None:
        """Fused clusters move as one body (stream, group wander and steer, decaying push), their edges draw in to
        the merged ratio and their members are laid out around the moved centre. ``carries``: the controls and how large each
        big bubble was drawn before, where a swell carries them on: a formation goes by its largest."""
        by_ident = {b.ident: b for b in self._bubbles}
        # The per-cluster expressions below, with their per-tick left-to-right heads computed once (same values).
        wander_head = meander * group_drift * WORLD_UNIT * 0.04
        group_amount = group_drift * WORLD_UNIT
        t31 = t * 0.31
        forward0, forward1, forward2 = direction[0] * speed, direction[1] * speed, direction[2] * speed
        merge = 1.0 - math.exp(-dt / _FUSE_SECONDS)
        for c in self._clusters.values():
            members = [m for i in c.members if (m := by_ident.get(i)) is not None]
            if not members:
                continue
            wander = wander_head * math.sin(t31 + c.ident)
            steer = _drift_steer(steering, (c.x, c.y, c.z), 1.3 * c.ident, t, direction, across, depth_axis,
                                 axis_origin, group_amount)
            push = c.push
            c.x += dt * (forward0 + across[0] * wander + push[0] + steer[0])
            c.y += dt * (forward1 + across[1] * wander + push[1] + steer[1])
            c.z += dt * (forward2 + across[2] * wander + push[2] + steer[2])
            c.push = _decayed(push, dt)
            if carries is not None and (big := max(members, key=lambda m: m.radius)).large:
                x, y, z = _carried(c, (forward0 + across[0] * wander + steer[0], forward1 + across[1] * wander + steer[1],
                                       forward2 + across[2] * wander + steer[2]), big.visual_radius / big.radius,
                                   abs(big.visual_radius - carries[1][big.ident]) * big.hold, carries[0], dt)
                c.x += x
                c.y += y
                c.z += z
                for m in members:
                    m.pace = c.pace
            if leaning is not None:
                goes = tuple(across[k] * wander + steer[k] for k in range(3))
                for m in members:
                    m.lean = _leant(m.lean, goes, leaning)
            # A merged edge (ratio at or under _FUSE_RATIO) keeps its ratio exactly (ratio + 0.0 * merge), so only a
            # cluster still drawing in rebuilds its edges.
            if any(edge[3] > _FUSE_RATIO for edge in c.edges):
                c.edges = [(left, right, axis, ratio + (min(ratio, _FUSE_RATIO) - ratio) * merge)
                           for left, right, axis, ratio in c.edges]
            self._place_cluster(c, members)

    def _stand(self, floor, *, rising: bool) -> None:
        """The ground under the stream (``ExtrudedBubbleControls.floor``): a bubble the music swells while it is still low
        is lifted by what it stands on, a fused body whole; where the stream sinks, what touches the ground leaves."""
        bodies: dict[int, list[_Bubble]] = {}
        for b in self._bubbles:
            if b.popping < 0.0 and not b.leaving and under_floor((b.x, b.y, b.z), b.visual_radius, floor) > 0.0:
                bodies.setdefault(b.cluster if b.cluster >= 0 else -1 - b.ident, []).append(b)
        for body, low in bodies.items():
            if not rising:
                for b in low:
                    b.leaving = True
                continue
            lift = max(under_floor((b.x, b.y, b.z), b.visual_radius, floor) for b in low)
            if body >= 0:
                self._clusters[body].y += lift
                low = [b for b in self._bubbles if b.cluster == body]
            for b in low:
                b.y += lift

    # -- collisions --------------------------------------------------------------------------------------------------

    def _find(self, ident: int) -> _Bubble | None:
        for b in self._bubbles:
            if b.ident == ident:
                return b
        return None

    def _admitted(self, b: _Bubble, scope: str) -> bool:
        if scope == "off" or b.popping >= 0.0 or b.leaving or b.alpha < 0.6:
            return False
        return scope == "all" or (scope == "big") == b.large

    def _obstacle(self, b: _Bubble, scope: str) -> bool:
        """A popping bubble fades for seconds: it still occupies space (no new event, separation only)."""
        if scope == "off" or b.popping < 0.0 or b.leaving or b.alpha <= 0.05:
            return False
        return scope == "all" or (scope == "big") == b.large

    def _collide(self, controls: ExtrudedBubbleControls, dt: float) -> None:
        scope = controls.collision_scope
        fuse, pop, bounce = controls.collision
        total = fuse + pop + bounce
        if scope == "off" or total <= 0.0:
            self._contacts.clear()
            return
        fuse, pop = fuse / total, pop / total
        # Neighboring cells suffice only when a cell covers the largest contact diameter.
        cell = max(.1, 2.0 * max((b.touch for b in self._bubbles), default=0.0))
        every, big = scope == "all", scope == "big"
        candidates = _contact_candidates(
            # _admitted(b) or _obstacle(b), written out: a live bubble needs alpha >= 0.6, a fading pop alpha > 0.05.
            [b for b in self._bubbles if not b.leaving and (every or big == b.large)
             and (b.alpha >= 0.6 if b.popping < 0.0 else b.alpha > 0.05)], cell)
        touching: set[tuple[int, int]] = set()
        contacts = self._contacts
        for a, b in candidates:
            # Most candidates are apart. Beyond even the re-contact reach (1.03 x the summed radii) no branch below can
            # respond, since each needs an overlap first (a pop's separation too): skip them before any other work.
            dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
            distance2 = dx * dx + dy * dy + dz * dz
            reach = a.touch + b.touch
            wide = reach * 1.03
            if distance2 >= wide * wide:
                continue
            if a.popping >= 0.0 or b.popping >= 0.0:
                # A fading pop keeps its space until it is gone; the survivor and any third bubble
                # are separated from it instead of sliding through it.
                if self._obstacle(a, scope) or self._obstacle(b, scope):
                    if all(self._admitted(m, scope) or self._obstacle(m, scope) for m in (a, b)) \
                            and not (a.cluster >= 0 and a.cluster == b.cluster) and self._bounce(a, b, dt):
                        touching.add((a.ident, b.ident))
                continue
            # Three side-effect-free rejections; the distance test goes first because most candidates are apart.
            pair = (a.ident, b.ident)
            if pair in contacts:
                reach = wide  # avoid reselecting an event at a grazing numerical boundary
            if distance2 >= reach * reach:
                continue
            if not self._admitted(a, scope) or not self._admitted(b, scope):
                continue
            if a.cluster >= 0 and a.cluster == b.cluster:
                continue
            touching.add(pair)
            if pair not in self._contacts:
                choice = _pair_choice(*pair)
                if choice < fuse:
                    response = "fuse" if self._fuse(a, b) else "bounce"
                elif choice < fuse + pop:
                    loser = a if a.touch < b.touch else b
                    loser.pop_alpha = loser.alpha
                    loser.popping = 0.0
                    response = "pop"
                else:
                    response = "bounce"
                self._contacts[pair] = response
            if self._contacts[pair] in ("bounce", "pop"):
                self._bounce(a, b, dt)
        # Contacts end when the pair separates (so a later meeting resolves anew).
        if any(pair not in touching for pair in self._contacts):
            by_ident = {b.ident: b for b in self._bubbles}
            self._contacts = {pair: response for pair, response in self._contacts.items()
                              if pair in touching or self._clustered(pair, by_ident)}

    def _clustered(self, pair: tuple[int, int], by_ident: dict[int, _Bubble]) -> bool:
        a, b = by_ident.get(pair[0]), by_ident.get(pair[1])
        return a is not None and b is not None and a.cluster >= 0 and a.cluster == b.cluster

    def _fuse(self, a: _Bubble, b: _Bubble) -> bool:
        members_a = self._clusters[a.cluster].members if a.cluster >= 0 else [a.ident]
        members_b = self._clusters[b.cluster].members if b.cluster >= 0 else [b.ident]
        if len(members_a) + len(members_b) > CLUSTER_MAX:
            return False
        bubbles = [self._find(i) for i in members_a + members_b]
        bubbles = [m for m in bubbles if m is not None]
        weight = sum(m.radius ** 3 for m in bubbles)
        cx, cy, cz = (sum(getattr(m, axis) * m.radius ** 3 for m in bubbles) / weight for axis in ("x", "y", "z"))
        # Preserve the exact admitted layout, including existing edges when adding a third member.
        edges = [edge for ident in {a.cluster, b.cluster} - {-1} for edge in self._clusters[ident].edges]
        dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        axis = (dx / distance, dy / distance, dz / distance) if distance > 1e-9 else (1.0, 0.0, 0.0)
        edges.append((a.ident, b.ident, axis, distance / (_shown_radius(a) + _shown_radius(b))))
        # The joined body keeps its members' mass-weighted separation velocity.
        pushes = [self._clusters[m.cluster].push if m.cluster >= 0 else m.push for m in bubbles]
        push = tuple(sum(v[i] * m.radius ** 3 for v, m in zip(pushes, bubbles)) / weight for i in range(3))
        still_owed = {old: self._clusters[old].owed for old in {a.cluster, b.cluster} - {-1}}
        for old in {a.cluster, b.cluster} - {-1}:
            self._clusters.pop(old, None)
        ident = min(m.ident for m in bubbles)
        owed = sum((still_owed[m.cluster] if m.cluster >= 0 else m.owed) * m.radius ** 3 for m in bubbles) / weight
        cluster = _Cluster(ident, cx, cy, cz, [m.ident for m in bubbles], edges, push, owed=owed)
        self._clusters[ident] = cluster
        for m in bubbles:
            m.cluster = ident
            m.offset = (m.x - cx, m.y - cy, m.z - cz)
            m.push, m.owed = (0.0, 0.0, 0.0), 0.0
        return True

    def _place_cluster(self, cluster: _Cluster, members: list[_Bubble]) -> None:
        """Connected offsets follow the members' displayed (smoothed) radii; preserve nominal mass center.

        The layout is the shape you see: the instantaneous physical radius jumps with every beat, and laying members
        out from it shoved two smoothly drawn shells back and forth along their contact ~15 times a second."""
        # Written out (runs for every cluster on every tick): the same arithmetic, in the same order, as the
        # generator form; sum() is kept for its own (compensated) float summation. Placement stops once every
        # member is placed, where further passes over the edges change nothing.
        by_id = {m.ident: m for m in members}
        positions = {members[0].ident: (0.0, 0.0, 0.0)}
        everyone = len(members)
        for _ in range(CLUSTER_MAX - 1):
            if len(positions) == everyone:
                break
            for left, right, axis, ratio in cluster.edges:
                first, second = by_id.get(left), by_id.get(right)
                if first is None or second is None:
                    continue
                start, end = positions.get(left), positions.get(right)
                if (start is None) == (end is None):
                    continue
                length = ratio * (_shown_radius(first) + _shown_radius(second))
                if end is None:
                    positions[right] = (start[0] + axis[0] * length, start[1] + axis[1] * length,
                                        start[2] + axis[2] * length)
                else:
                    positions[left] = (end[0] - axis[0] * length, end[1] - axis[1] * length,
                                       end[2] - axis[2] * length)
        cubes = [m.radius ** 3 for m in members]
        weight = sum(cubes)
        placed = [positions[m.ident] for m in members]
        cx = sum([p[0] * cube for p, cube in zip(placed, cubes)]) / weight
        cy = sum([p[1] * cube for p, cube in zip(placed, cubes)]) / weight
        cz = sum([p[2] * cube for p, cube in zip(placed, cubes)]) / weight
        ox, oy, oz = cluster.x, cluster.y, cluster.z
        for m, (px, py, pz) in zip(members, placed):
            m.offset = offset = (px - cx, py - cy, pz - cz)
            m.x, m.y, m.z = ox + offset[0], oy + offset[1], oz + offset[2]

    def _bounce(self, a: _Bubble, b: _Bubble, dt: float) -> bool:
        """Drive an overlapping pair apart; False once they no longer overlap.

        Motion is kinematic (stream, drift, sway), so a bounce needs its own separation velocity:
        the old positional nudge (0.35 s, capped at 0.2 units/s) was slower than the flow and
        breathing that close a gap, and pairs ground against each other instead of bouncing away.
        """
        dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        overlap = (a.touch + b.touch) - distance
        if overlap <= 0.0:
            return False
        groups = [([m for m in (self._find(i) for i in self._clusters[bubble.cluster].members) if m is not None]
                   if bubble.cluster >= 0 else [bubble]) for bubble in (a, b)]
        weights = [sum(m.radius ** 3 for m in group) for group in groups]
        move = min(overlap * (1.0 - math.exp(-dt / _OVERLAP_CORRECTION)), WORLD_UNIT * 1.5 * dt)
        axis = (dx / distance, dy / distance, dz / distance) if distance > 1e-8 else (1.0, 0.0, 0.0)
        low, high = _SEPARATION_SPEED
        speed = WORLD_UNIT * max(low, min(high, overlap / (0.3 * WORLD_UNIT)))
        for bubble, group, sign, share in ((a, groups[0], -1.0, weights[1] / sum(weights)),
                                          (b, groups[1], 1.0, weights[0] / sum(weights))):
            delta = tuple(sign * move * share * v for v in axis)
            for m in group:
                m.x += delta[0]; m.y += delta[1]; m.z += delta[2]
            owner = self._clusters[bubble.cluster] if bubble.cluster >= 0 else bubble
            if bubble.cluster >= 0:
                owner.x += delta[0]; owner.y += delta[1]; owner.z += delta[2]
            # Raise (never lower) the outward component of the separation velocity while touching.
            outward = sum(p * sign * v for p, v in zip(owner.push, axis))
            needed = speed * share
            if outward < needed:
                owner.push = tuple(p + sign * (needed - outward) * v for p, v in zip(owner.push, axis))
        return True

    def _prune_clusters(self) -> None:
        live = {b.ident: b for b in self._bubbles}
        for ident in list(self._clusters):
            cluster = self._clusters[ident]
            previous = len(cluster.members)
            cluster.members = [m for m in cluster.members if m in live]
            cluster.edges = [edge for edge in cluster.edges if edge[0] in cluster.members and edge[1] in cluster.members]
            if len(cluster.members) == 2 and not cluster.edges:
                # Losing a tree's middle member may separate the remaining surfaces.
                a, b = (live[i] for i in cluster.members)
                distance = math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
                if distance < a.touch + b.touch:
                    axis = tuple((v - u) / distance for u, v in zip((a.x, a.y, a.z), (b.x, b.y, b.z))) \
                        if distance > 1e-9 else (1., 0., 0.)
                    cluster.edges.append((a.ident, b.ident, axis, distance / (_shown_radius(a) + _shown_radius(b))))
                else:
                    for m in cluster.members:
                        live[m].cluster = -1
                    del self._clusters[ident]
                    continue
            if len(cluster.members) < 2:
                for m in cluster.members:
                    live[m].cluster = -1
                del self._clusters[ident]
            elif previous != len(cluster.members):
                members = [live[m] for m in cluster.members]
                weight = sum(m.radius ** 3 for m in members)
                cluster.x, cluster.y, cluster.z = (sum(getattr(m, axis) * m.radius ** 3 for m in members) / weight
                                                   for axis in ("x", "y", "z"))

    # -- snapshot ----------------------------------------------------------------------------------------------------

    def _advance_free_drift(self, controls, direction, across, depth_axis, origin, amount, speeds, dt):
        """Record this tick's free-drift step for the GPU solver (``extruded_bubble_drift_log``): the chains,
        snow and specks are integrated on the GPU from this log, never here. ``speeds``: the microbubbles' and the
        particles' speeds this tick (the chains ride the first, snow and specks the second)."""
        from widgets.spotify_visualizer.extruded_bubble_drift_log import chain_lifetime, cloud_lifetime
        from widgets.spotify_visualizer.extruded_bubble_material_paths import chain_geometry, cloud_geometry, drawable_chains
        from core.constants.extruded_bubble_world import SPECKS_FULL, SNOW_FULL, particle_amount, speck_density
        log = self._drift_log
        amounts, counts, chain_rows = {}, {}, 0
        for family,pair in (('chains',controls.drift_chains),('snow',controls.drift_snow),('specks',controls.drift_specks)):
            # Clouds use the actual emission follower, including musical lifts
            # and Settings-reduction tails. Authored-off is not yet invisible.
            disabled=(max(controls.bead_chains)<=0. if family=='chains' else
                      max(controls.emission)<=0. and self._emission<1e-9)
            if disabled:
                log.retire(family)
                continue  # fully disabled populations retain no hidden solve/upload work
            gain = max(-1., min(2., _lerp(pair, self._passage)))
            if log.family(family) is None and (gain == 0. or amount == 0. or dt <= 0.):
                continue
            if family=='chains':
                # Only the chains the Bead Chains Range can ever draw: the rest are never read.
                count=drawable_chains(controls.bead_chains)
            else:
                cap=SNOW_FULL if family=='snow' else SPECKS_FULL
                required=math.ceil(cap*(particle_amount(self._emission) if family=='snow' else speck_density(self._emission)))
                count=min(cap,max(64,1<<(max(required,1)-1).bit_length()))
            if controls.stream_path is None:
                raise ValueError('Procedural drift requires an admitted physical stream path')
            key=(controls.stream_path,direction,controls.emission_geometry,controls.particle_spread)
            current=log.family(family)
            capacity=count if current is None or current.capacity<count or family=='chains' else current.capacity
            weights=lambda:scene_source_face_weights(controls.stream_path[:3],direction)
            log.admit(family,key,capacity,
                      (lambda rows:chain_geometry(controls,direction,across,depth_axis,weights(),paths=rows))
                      if family=='chains' else
                      (lambda rows,family=family:cloud_geometry(controls,direction,across,depth_axis,weights(),family,rows)),
                      chain_lifetime if family=='chains' else cloud_lifetime)
            signed=amount*gain
            amounts[family]=signed*WORLD_UNIT
            if family=='chains':
                chain_rows=count
            else:
                counts[family]=count
            if log.zero_gain(family,self._microbubble_travel if family=='chains' else self._particle_travel,signed==0.):
                log.retire(family)
                amounts.pop(family);counts.pop(family,None)
                if family=='chains':
                    chain_rows=0
        log.record(dt=dt,phase=self._motion_phase,chain=(self._microbubble_travel,speeds[0]),
                   cloud=(self._particle_travel,speeds[1]),kind=controls.drift_direction,
                   amounts=amounts,counts=counts,chain_rows=chain_rows,direction=direction,across=across,
                   depth_axis=depth_axis,origin=origin)

    def _wakes(self, dt: float, share: float, tails: float = 0.0) -> tuple[float, ...]:
        """Logical emitter identity survives compaction, fusion, pop and surface exit.

        Retiring wakes retain their last *own* physical world source, never rebind to the shell currently occupying
        the old GPU instance slot. The shader wipes each wake from the travel-facing head backwards over its life.
        A trailing bubble's path is the water it has passed through (``WakeField``), drifting on after it is gone.
        One with only a soft tail (``tails``, the share of those) has its path kept too, and is marked as without a trail.
        """
        field = self._wake_field
        field.flow(dt, self._motion_phase)
        if (share, tails) != self._wake_share:           # the trailing sets are chosen once per value of the two settings
            self._wake_share, self._wake_chosen = (share, tails), {}
        current: dict[int, tuple[float, ...]] = {}
        chosen_by_ident, retiring = self._wake_chosen, self._wake_retiring
        for b in self._bubbles:
            if b.cluster < 0 and b.popping < 0 and not b.leaving and b.alpha > 0.02:
                ident = b.ident
                chosen = chosen_by_ident.get(ident)
                if chosen is None:
                    chosen = chosen_by_ident[ident] = 2 if wake_trails(ident, share) else int(wake_trails(ident, tails))
                trailing = ident in field                # kept current below rather than asked again
                if not chosen and not trailing:
                    # Most bubbles trail no wake: the same record the branches below end in, built directly.
                    current[ident] = (b.x, b.y, b.z, b.visual_radius, ident, -1.0, b.alpha, b.radius) + _NO_WAKE_PATH
                    continue
                head = (b.x, b.y, b.z)
                if chosen and trailing and ident in retiring:
                    field.remove(ident)                  # back from a fusion: its old wake stays behind, a new one starts
                    trailing = False
                if chosen and not trailing:
                    trailing = field.add(ident, b.radius, head)
                elif not chosen and trailing:
                    field.remove(ident)
                    trailing = False
                if trailing:
                    field.follow(ident, head, b.visual_radius, dt, max(4.0 * b.radius, 0.1 * WORLD_UNIT))
                    current[ident] = (b.x, b.y, b.z, b.visual_radius, ident, -1.0, b.alpha, b.radius,
                                      1.0 if chosen == 2 else 0.0, *field.record(ident, head))
                else:
                    current[ident] = (b.x, b.y, b.z, b.visual_radius, ident, -1.0, b.alpha, b.radius,
                                      *_NO_WAKE_PATH)
        # Advance existing tombstones on the sole logical tick, never in the renderer; a retiring wake's water keeps
        # drifting as it dissolves.
        retained = {}
        for ident, old in self._wake_retiring.items():
            age = old[5] + dt / _WAKE_RETIRE_SECONDS
            if age < 1.0:
                retained[ident] = ((*old[:5], age, *old[6:9], *field.record(ident, old[:3])) if ident in field
                                   else (*old[:5], age, *old[6:]))
        # Begin retirement immediately when pop/fuse/exit takes its source out of the free population.
        for ident, old in self._wake_live.items():
            if ident not in current and ident not in retained:
                retained[ident] = (*old[:5], 0.0, *old[6:])
        # The total lifetime history is bounded as well as its GPU upload: intense collisions cannot grow it.
        if len(retained) > MAX_BUBBLES:
            retained = dict(sorted(retained.items(), key=lambda item: item[1][5])[:MAX_BUBBLES])
        self._wake_live, self._wake_retiring = current, retained
        for ident in field.idents():
            if ident not in current and ident not in retained:
                field.remove(ident)
        if len(self._wake_chosen) > 4 * MAX_BUBBLES:
            self._wake_chosen = {ident: self._wake_chosen[ident] for ident in current if ident in self._wake_chosen}
        records = list(current.values())[:MAX_BUBBLES]
        records.extend(retained.values())
        return tuple(chain.from_iterable(records))

    def _leans_now(self) -> tuple[float, ...]:
        """How each bubble leans by Drift, and as it last did one that is gone and still has its wake."""
        held = self._leans
        self._leans = {ident: held[ident] for ident in self._wake_retiring if ident in held}
        self._leans.update((b.ident, b.lean) for b in self._bubbles if b.lean is not None)
        return tuple(v for ident, lean in self._leans.items() for v in (float(ident), *lean))

    def _snapshot(self, direction, speed, controls: ExtrudedBubbleControls, dt: float) -> ExtrudedBubbleSnapshot:
        level = self._level
        bubbles = tuple(chain.from_iterable([(b.x, b.y, b.z, b.visual_radius, b.alpha, b.visual_radius / b.radius - 1.0,
                                              float(b.ident), float(b.cluster)) for b in self._bubbles]))
        clusters: list[float] = []
        if self._clusters:
            index = {b.ident: i for i, b in enumerate(self._bubbles)}
            for cluster in self._clusters.values():
                slots = [float(index[m]) for m in cluster.members if m in index][:CLUSTER_MAX]
                clusters.extend((float(len(slots)), *slots, *([-1.0] * (CLUSTER_MAX - len(slots)))))
        return ExtrudedBubbleSnapshot(self._time, bubbles, tuple(clusters), level,
                                      self._flash, direction, speed, self._drift_shown, self._emission,
                                      self._breath.sustain,
                                      self._travel, self._rays, self._shimmer, self._motion_phase,
                                      self._wakes(dt, controls.wake_trails, controls.soft_tails), self._passage, self._chain_activity,
                                      self._drift_log.families, self._drift_log.steps,
                                      chain_drive=self._chain_drive, drift_knots=self._drift_log.knots,
                                      particle_travel=self._particle_travel,
                                      microbubble_travel=self._microbubble_travel,
                                      ice_course=b"" if controls.drift_ice is None else self._course.rows(),
                                      dissolved=self._gone_at_surface(controls),
                                      leans=self._leans_now() if controls.leans else (),
                                      surface=self._surface if controls.floor is not None else ())


__all__ = ["BUBBLE_STRIDE", "CLUSTER_MAX", "CLUSTER_STRIDE", "ExtrudedBubbleControls", "ExtrudedBubbleSimulation",
           "ExtrudedBubbleSnapshot", "MAX_BUBBLES", "MusicInput", "share_at_rest", "stream_vector"]
