"""Activation-fenced authored state for the Voxel Sphere mode.

Sphere is deliberately isolated from the accepted visualizers.  This runtime owns
only Sphere's logical envelopes and consumes immutable/public audio seams; it does
not add a timer, poller, worker, alternate audio capture owner, or shared visualizer
reactivity rule.

The response hierarchy is intentionally split by timescale:

* fragmentation is a *punch* reward in many small places (``sphere_zones``). The analysis spectrum (temporally
  unsmoothed, pre-shape, pre-AGC) is read as five lanes by frequency; each lane finds its own onsets (a rise over its own
  last tenth of a second, ``_spectral_onset``) and answers in the frame the rise is heard: one of its patches
  rises, two at a hard hit in loud music, where the viewer sees it and nothing else stands out (``_patches_for``). A typed
  kick, snare or vocal swell belongs to its lane. No lane can delay, outrank or silence another, so a bass line never
  takes the voice's turn. Crest and sustained level author nothing;
* singing is a phrase, not a punch (``_hear_voice``): an onset of the voice opens one, at a place of its own on the side
  of the ball that faces the viewer, away from the last phrase's; it turns with the ball, rises and falls with the voice,
  holds between syllables and eases home slowly when the phrase ends;
* only a truly big moment (``_BIG_*``: several lanes struck hard at once, very loud, rarely) raises half of all patches at once;
* ``size_pulse`` is the body's growth: it follows the loudness itself on one rising curve, up with a
  crest and gently down after it.  Despite the historical field name it is not a beat pulse;
* ``tracer_drive``/``tracer_phase`` are event-owned. Each accepted onset queues a
  small amount of tracer travel; there is no free-running tracer clock;
* optional fragment interpolation is visual-only: a zone's target still lands on the
  exact event frame while rendered displacement remains position/velocity-continuous;
* whole-shell rotation follows current articulation with a short release rather than
  holding near maximum for the duration of active playback;
* everything ramps with the music (operator 2026-10-04: "fast ramp up, gentle ramp down"): the
  passage intensity (``BeatEngine.get_musical_intensity``, where the music sits in the track's own
  dynamic range, 0..1) sets how *often* fragments, particle cohorts and tracer steps may fire
  (``_ramp_interval``) and, with the shared near-silence rule (``musical_weight``) and how far the
  event stands above the track's usual level, how much each earns (fragment amplitude, cohort
  strength/population/velocity, tracer step and speed) and how fast the shell spins. Quiet
  passages fire rarely and small, loud ones often and full. The live pre-AGC lane, clamped at 2.5
  and pinned through ordinary music, cannot tell these apart. Both energy floors gate on the
  intensity.

The accepted stable-face/bevel renderer contract is independent of all of this and
must remain anchored to each cube's unrotated local face identity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from core.logging.logger import get_logger, is_viz_diagnostics_enabled
from widgets.spotify_visualizer.frame_runtime_lifecycle import RetirableFrameRuntime, retirement_fenced
from widgets.spotify_visualizer.render_state import (
    FrozenFields,
    SphereParticleCohort,
    VisualizerEnergyState,
    VisualizerTransientState,
)
from widgets.spotify_visualizer.transient_bus import (
    MUSICAL_USUAL_LOUDNESS,
    musical_weight,
    passage_ramp,
)
from widgets.spotify_visualizer.sphere_blocks import TRACER_OUT, TracerBlocks, VoiceBlocks
from widgets.spotify_visualizer.sphere_zones import (
    AIR, LANES, LANE_ZONES, LOW, MID, SHELL_ZONES, SNAP, SUNG_LANES, VOICE_ZONES, VOWEL, ZONE_COUNT, ZONE_DIRECTIONS,
    LIGHT_BY_STRENGTH, SPIN_AXES, SPIN_DEFAULT, ZONE_LANES, alignment_row, lane_bands, open_voice_place, patch_blocks, picture_on_shell, seen_on_shell, zone_bands,
)

logger = get_logger(__name__)


SECTION_COUNT = ZONE_COUNT

_SPHERE_INCOMING_MIN_INTERVAL_S = 0.26
# Playing-state silence is not permission to author new incoming voxels.  This
# hysteretic gate uses the same live pre-AGC lane that already owns Sphere
# fullness; it is a bug fix/guardrail and is always active.  The accepted
# four-corner pass was subsequently calibrated ~20% less eager without changing
# event ownership or the four-corner participation floor.
_INCOMING_GATE_OPEN = 0.090
_INCOMING_GATE_CLOSE = 0.042
_INCOMING_TYPED_FORCE_FLOOR = 0.075
# Even while the hysteretic gate is still open from recent real material, current
# near-silence is never permission to author another detached cohort. Typed events
# retain a narrow 0.075 -> 0.090 force window for isolated real attacks, but cannot
# bypass this absolute Sphere-local presence floor.
_INCOMING_AUTHOR_FLOOR = 0.075
# Qualified-event population is intentionally *not* owned by absolute passage
# loudness. Loud beds routinely saturate the live pre-AGC lane and previously made
# every admitted cohort full-density. Keep the accepted visible four-corner floor,
# then let event confidence + the already-granular Sphere-local motion evidence
# decide how much of that stable population participates. The convex curve makes
# 100% population genuinely exceptional rather than a normal loud-passage state.
_INCOMING_DENSITY_MIN_ACTIVE = 0.28
_INCOMING_DENSITY_EVENT_WEIGHT = 0.45
_INCOMING_DENSITY_CURVE = 1.80
# Optional transient velocity is a cohort accent, not a continuously modulated
# global particle speed.  Strong events return faster initially, then settle
# toward the existing comfortable landing speed.
# Preserve admission at the existing typed-event thresholds, but make the
# optional speed accent wait until ~20% farther through each event's usable
# strength range. This is presentation calibration only: it does not suppress
# the event/cohort itself.
# Real Sphere-local travel cohorts replace the old single exponential
# ``incoming_drive`` decay. Event strength is admission/confidence, not travel
# authority: the shared transient bus legitimately clamps strong events to 1.0,
# so Sphere derives a separate continuous *motion intensity* from local acoustic
# contrast (positive live pre-AGC jump + raw-spectrum flux-over-threshold).
# Intake intentionally has a gentler ordinary return than outtake; strong real
# attacks may still earn the same fast endpoint.
_PARTICLE_COHORT_COUNT = 4
_INCOMING_TRAVEL_FIXED_S = 1.42
_INCOMING_TRAVEL_NORMAL_S = 1.90
_INCOMING_TRAVEL_FAST_S = 0.84
_OUTTAKE_TRAVEL_FIXED_S = 1.12
_OUTTAKE_TRAVEL_NORMAL_S = 1.45
_OUTTAKE_TRAVEL_FAST_S = 0.82
_INCOMING_RECYCLE_PROGRESS = 0.90
_INTAKE_IMPACT_BASELINE_S = 0.48
_INTAKE_IMPACT_ENERGY_LOW = 0.040
_INTAKE_IMPACT_ENERGY_HIGH = 0.62
_INTAKE_IMPACT_FLUX_RATIO_LOW = 0.88
_INTAKE_IMPACT_FLUX_RATIO_HIGH = 2.20
_SPHERE_MAX_STEP_S = 0.05

# The body follows how loud the music is now: up with a crest, gently down after it, never a beat pulse.
_SUSTAINED_ATTACK_S = 0.15
_SUSTAINED_RELEASE_S = 0.50
# (loudness, fullness): the body on the fixed loudness scale, straight between these. It keeps rising through the
# loudest music (the passage intensity is full from about 10.7 and held the recordings at one size), and its top is
# half as large again as the old one, so a crest is as large as it was and still nowhere near the end.
_BODY_TOP_SHARE = 1.45
_BODY_CURVE = ((3.0, 0.0), (6.0, 0.08), (8.5, 0.335), (11.0, 0.72), (14.0, 0.79), (24.0, 1.0))

# Rotation/tracer respond quickly but are allowed to fall again during active
# music.  The rejected runtime's ~0.93 average rotation drive is explicitly not
# the target architecture.
_SPHERE_ROTATION_ATTACK_S = 0.040
_SPHERE_ROTATION_RELEASE_S = 0.34
_TRACER_ATTACK_S = 0.08
_TRACER_RELEASE_S = 0.50
_TRACER_EVENT_DEBOUNCE_S = 0.090
# The travel one event queues (radians round the ball, as the viewer sees it) and the most that waits: a lap takes four
# to five seconds of loud music. Every hit speeds it up and it slows between them, down to this share of its speed; it
# leaves and arrives softly, for its speed follows what still waits.
_TRACER_STEP_MIN = 0.42
_TRACER_STEP_MAX = 0.80
_TRACER_MAX_BACKLOG = 1.60
_TRACER_SPEED = 1.90
_TRACER_BETWEEN = 0.40
_TRACER_ARRIVES_S = 0.45
_TRACER_LEAVES_S = 0.09
_TRACER_SETTLE_EPS = 0.012

# Optional visual-only interpolation for detached fragment geometry.  Audio
# admission and packet amplitude remain immediate; only the rendered section
# displacement follows the target through a short critically-damped response.
_FRAGMENT_VISUAL_SMOOTH_TIME_S = 0.017
# A place that lets go takes at least this long to lose two thirds of its height, whatever its target does: a release
# is seen to ease over several pictures. The way up knows nothing of it.
_ZONE_HOME_S = 0.065

# Support-aware reactive energy supplies contour/articulation only.  It is never
# sufficient by itself to author detached geometry.
_BASS_FAST_S = 0.030
_BASS_SLOW_S = 0.260
_VOCAL_FAST_S = 0.034
_VOCAL_SLOW_S = 0.300
_BASS_ACTIVITY_GAIN = 7.0
_VOCAL_ACTIVITY_GAIN = 8.5
_ACTIVITY_DEAD_ZONE = 0.045

_VOCAL_PRESENCE_LOW = 0.035
_VOCAL_PRESENCE_HIGH = 0.115
_BASS_PRESENCE_LOW = 0.045
_BASS_PRESENCE_HIGH = 0.150

# The whole spectrum's half-wave flux against its own recent mean: how sharp an admitted
# event is (an incoming cohort's speed and population), never whether anything fires.
_FLUX_MEAN_RISE_S = 2.4
_FLUX_MEAN_FALL_S = 0.85
_FLUX_DEV_S = 1.8
_FLUX_THRESHOLD_SIGMA = 1.45
_FLUX_MIN_THRESHOLD = 0.040

# The lanes' onsets (``sphere_zones.LANES``: low, mid, vowel, snap, air). A lane's level is the mean of
# its bands on the fixed analysis scale (about 0..5, recorded music); its rise is that level over the
# lane's own follower. An onset is a rise past _LANE_RISE, full size at _LANE_FULL times that; a softer
# passage asks for less (down to _LANE_QUIET_SHARE of it, by the loudness now, never by the track).
# The sizes come from the nine recordings: a lane fires on its real attacks, not on its flicker.
_LANE_RISE = (0.40, 0.33, 0.34, 0.20, 0.12)
_LANE_FULL = 4.2
_LANE_QUIET_SHARE = 0.45
_LANE_FOLLOW_UP_S = 0.10
_LANE_FOLLOW_DOWN_S = 0.05
_LANE_REARM = 0.55
# An onset is answered at once and grows with the attack while that still rises, this long.
_LANE_ATTACK_S = 0.05
# A low hit is broadband: this share of its rise is taken off the voice's, so a drum does not sing.
_LANE_BLEED = 0.35
# The gap between a lane's own onsets, loud passage and quiet (``_ramp_interval``).
_LANE_GAP_S = (0.12, 0.11, 0.11, 0.12, 0.12)
_LANE_QUIET_GAP_S = (0.90, 0.45, 0.45, 0.90, 0.90)
# The passage intensity from which on a lane answers as often as in the loudest music.
_LANE_OFTEN = 0.6
# The most the voice's place rises in one frame (a quarter of a block's width).
_ZONE_STEP = 0.17
# A hit is there at once: its first frame has this share of its drive (more than half of its height, ``PATCH_RISE``), its
# next the rest, but none more than this: a high one takes a few frames, for a jerk grows as the largest step does
# (0.45 here: half of any hit in the first frame, and twice the jerk).
_HIT_FIRST = 0.46
_HIT_MOST = 0.17
# A place's light answers its hit with it: it swells in two stages of this long each, so it is nearly whole after some 45 ms
# and never there in one frame, and dims over this long, so the next hit there finds it low enough to be seen. What a hit
# adds is a share of what the place still lacks (``_light_from``): one struck again while it glows brightens too. (At six
# times and three times as long, 22 Dec, the hits no longer lit their blocks.) The voice's, white, the brightest and the
# inner glow's too, comes a little softer and holds longer: it breathes with the syllables and never blinks.
_LIGHT_SWELL_S = 0.012
_LIGHT_DIMS_S = 0.28
_VOICE_LIGHT_SWELL_S = 0.028
_VOICE_LIGHT_DIMS_S = 0.45
# A patch struck again while it still stands out answers with its light and this small push from where it has sunk to: it
# goes on falling between its hits, and never stands still out there.
_AGAIN_PUSH = 0.10
# How fast a place eases home, and how much sooner while the music falls away: the rate grows by this much per unit of
# loudness below its own last moment. The voice's place always takes its own time.
_LANE_RELEASE_S = (0.18, 0.18, 0.10, 0.20, 0.18)
_HOME_SOONER = 0.3
# The voice's place when its phrase is over: slowly home, so singing that moves on is seen to leave.
_VOICE_LEAVES_S = 0.15
# What "its own last moment" is: the loudness averaged over this long.
_RECENT_S = 0.5
# Singing: the vowel lane's level and this share of the mid lane's, where a voice has its lowest notes, while the vowel
# lane is heard at all (whole from this level of it: a guitar alone does not sing). Together they follow the recordings'
# own 300-3400 Hz band at r +0.79..+0.97, and at +0.64..+0.94 while the bass is loud (the vowel lane alone:
# +0.55..+0.91). From where it is heard to where it is full, on the fixed analysis scale, in a straight line: whatever
# bends it follows the voice less.
_SUNG_MID = 0.5
_SUNG_VOWEL = 1.0
_SUNG_LEVEL = (1.6, 6.4)
_SUNG_RISE_S = 0.012
_SUNG_FALL_S = 0.02
# How a held note eases off after the voice's last onset, and the travel a full voice takes at a Vocal Response of 1.
_SUNG_HOLD_S = 3.0
_SUNG_SHARE = 0.80
# Between two syllables a place holds at least this share of the phrase's own recent height, which fades over this long:
# it sinks and rises with the singing and is never seen to blink, and a phrase that has gone quiet lets go.
_VOICE_HOLD = 0.14
_VOICE_HOLD_S = 0.4
# In quiet music the voice stands this much of its height, rising to all of it between these (recent) loudnesses: a soft
# passage stays calmer than a loud one, whoever sings.
_SUNG_QUIET = 0.60
_SUNG_LOUDNESS = (4.0, 7.0)
# An onset of the voice strikes its place this hard, whatever the level says yet.
_VOICE_STRIKE = 0.20
# Singing eases towards this height and never reaches it, so the loudest still has somewhere to go.
_VOICE_KNEE = 0.66
_VOICE_TOP = 0.90
# A phrase ends after this long without voice; in an unbroken one an onset starts the next after this long.
_PHRASE_REST_S = 0.40
_PHRASE_LONGEST_S = 2.4
# A phrase opens where it will still be seen this much later; a place still standing this high is never moved elsewhere.
_PHRASE_AHEAD_S = 1.5
_VOICE_HOME = 0.03
# A place this near the ball's edge (the cosine of its angle from the viewer) sings no further: the voice's next onset
# opens another, in view.
_VOICE_AWAY = 0.20
# A hit takes one patch of its lane, a hard one in loud music (from this amplitude) a second one. It is one that faces
# the viewer (_VIEW_SAY: the nearer to the middle of the ball's face the better, there a hit is a cluster, at the edge a
# snout), that has rested (counted up to so many seconds; one struck less than _PATCH_AGAIN_S ago is taken last), where
# nothing else stands out (a patch at more than _PATCH_OUT, or struck less than _PATCH_RISES_S ago and still to rise, so
# what sounds together lies apart), and with some say by how loud its own band is in the sound.
# The second one stands lower at the edge, down to a share of _SECOND_EDGE, whole from where it is seen this well.
_SECOND_PATCH = 0.85
_SECOND_SHARE = 0.80
_PATCH_RESTS_S = 1.6
_PATCH_AGAIN_S = 0.7
_PATCH_VIEW = (0.10, 0.85)
_PATCH_OUT = 0.15
_VIEW_SAY = 6.0
_SECOND_VIEW = 0.40
_SECOND_EDGE = 0.75
_CROWD_SAY = 8.0
_PATCH_RISES_S = 0.10
# Near the ball's outline (from the second of these cosines to the viewer, all of it from the first) a patch eases from the
# first of the _EDGE_STANDS heights towards the second instead of its own: there a full one is a snout or a tail.
_OUTLINE = (0.60, 0.85)
_EDGE_STANDS = (0.28, 0.50)
# At the lower outline (from the first of these cosines to the picture's down, wholly from the second) a patch of few
# blocks (from the first of these counts, wholly at the second) hangs as a tail: there it stands lower still, by these,
# and is taken later than another of its lane, by this much.
_LOW = (0.15, 0.50)
_NARROW = (9, 5)
_NARROW_STANDS = (0.16, 0.31)
_TAIL_SAY = 10.0
# And louder is still the higher there: this much of what it rises beyond.
_NARROW_RISES = 0.06
# Places between these cosines of one another are neighbours, the nearer the more.
_BESIDE = (0.58, 0.82)


def _beside(alignment: float) -> float:
    """How near two places at this cosine stand: 0 where they are no neighbours, 1 where they join."""
    far, near = _BESIDE
    return min(1.0, max(0.0, (alignment - far) / (near - far)))


# Each patch's neighbours, and how near each stands.
_NEIGHBOURS = tuple(tuple((other, _beside(at)) for other, at in enumerate(alignment_row(zone))
                          if other != zone and _beside(at) > 0.0) for zone in range(SHELL_ZONES))
# Beside the singing it is quiet: a patch within this cosine of a place that sings is taken last, the nearer the later,
# and from _BESIDE_ON it has only this share of its travel.
_VOICE_CLEAR = 0.45
_CLEAR_SAY = 6.0
_BESIDE_ON = 0.80
_BESIDE_SHARE = 0.40
_BAND_SAY = 0.5
# A patch whose own band is silent in that sound has this share of the travel, the one with the loudest all of it.
_BAND_LEAST = 0.70
# An onset's size at the threshold and how it grows to full: a slight one is already plain to see.
_LANE_LEAST = 0.70
_LANE_GROWTH = 0.60
# A zone's travel is its amplitude up to _ZONE_KNEE, then eases toward _ZONE_TOP: loud music keeps its
# differences and nothing reaches the end of its travel.
_ZONE_KNEE = 0.55
_ZONE_TOP = 0.86
# The rare moment that raises more of every lane's patches: this many lanes struck this hard within the window, this
# loud, this far apart; how many more each, and their share of the travel.
_BIG_PATCHES = 2
_BIG_LANES = 4
_BIG_STRENGTH = 0.55
_BIG_WINDOW_S = 0.07
_BIG_LOUDNESS = 12.0
_BIG_GAP_S = 6.0
_BIG_SHARE = 0.62
# The ramp (intensity 0 -> 1): the longest gap between cohorts / tracer steps in a quiet passage,
# falling to the accepted loud-passage minimum; the reward's quiet-passage share.
_INCOMING_QUIET_INTERVAL_S = 1.6
_TRACER_QUIET_DEBOUNCE_S = 0.8
_RAMP_QUIET_REWARD = 0.2
# A packet whose musically weighted amplitude falls below this is not emitted (no flicker of
# barely-moved sections in near-silence).
_PACKET_MIN_AMPLITUDE = 0.05
_TRANSIENT_BASELINE_S = 0.42
_TYPED_VOCAL_MIN_STRENGTH = 0.12
_TYPED_KICK_MIN_STRENGTH = 0.16
_TYPED_SNARE_MIN_STRENGTH = 0.17
_ONSET_MIN_STRENGTH = 0.18

# Incoming sparse blocks are a secondary form of strong local fallout, never an
# ambient particle system.
_INCOMING_VOCAL_MIN = 0.48
_INCOMING_KICK_MIN = 0.48
_INCOMING_SNARE_MIN = 0.52
_INCOMING_ONSET_MIN = 0.58

# Sustained body weight uses the existing pre-AGC lane, whose purpose is to
# preserve real song loudness variance.  The dynamic floor/peak remain Sphere
# local and intentionally very slow to erase historical quiet/heavy contrast.
_FULLNESS_FLOOR_FALL_S = 0.65
_FULLNESS_FLOOR_RISE_S = 120.0
_FULLNESS_PEAK_RISE_S = 0.28
_FULLNESS_PEAK_FALL_S = 24.0

_DIAG_INTERVAL_S = 0.50


@dataclass(frozen=True, slots=True)
class SphereResolvedFrame:
    authored_time: float
    size_pulse: float
    rotation_drive: float
    rotation_phase: float
    tracer_drive: float
    tracer_phase: float
    section_drives: tuple[float, ...]
    voice_places: tuple[float, ...]
    voice_blocks: tuple[float, ...]
    tracer_blocks: tuple[float, ...]
    zone_lights: tuple[float, ...]
    incoming_drive: float
    incoming_density: float
    particle_cohorts: tuple[SphereParticleCohort, ...]
    parameters: FrozenFields
    energy: VisualizerEnergyState
    transient: VisualizerTransientState
    changed: bool


def _clamp01(value: object) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if 0.0 < number < 1.0:
        return number
    return 1.0 if 1.0 <= number < math.inf else 0.0


def _bounded_nonnegative(value: object, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if 0.0 < number < maximum:
        return number
    return max(0.0, float(maximum)) if maximum <= number < math.inf else 0.0


def _ema(current: float, target: float, dt: float, tau: float) -> float:
    if dt <= 0.0:
        return target
    alpha = 1.0 - math.exp(-dt / max(1.0e-6, tau))
    return current + (target - current) * alpha


def _decay(current: float, dt: float, tau: float) -> float:
    if current <= 0.0:
        return 0.0
    if dt <= 0.0:
        return current
    value = current * math.exp(-dt / max(1.0e-6, tau))
    return 0.0 if value < 1.0e-5 else value


def _critical_damp(values: list[float], velocities: list[float], targets, dt: float, smooth_time: float,
                   most: float, kept: float) -> None:
    """Stable critically-damped visual follower for the zones, in place; no value rises more than ``most`` or falls to
    less than its share ``kept``. A patch rises by ``_HIT_FIRST`` and ``_HIT_MOST``: there a velocity above 0 marks a
    rise under way.

    This is presentation interpolation only: a target may jump on the exact audio frame while its
    value keeps position/velocity continuous.
    """
    omega = 2.0 / max(1.0e-4, float(smooth_time))
    x = omega * dt
    # Unity-style rational approximation of exp(-x), stable for long frames.
    decay = 1.0 / (1.0 + x + 0.48 * x * x + 0.235 * x * x * x)
    for index, target in enumerate(targets):
        current, velocity = values[index], velocities[index]
        if target == 0.0 and current < 1.0e-5:
            values[index] = velocities[index] = 0.0
            continue
        if target > current and index < SHELL_ZONES:
            values[index] = current + min(_HIT_MOST, (target - current) * (1.0 if velocity > 0.0 else _HIT_FIRST))
            velocities[index] = 1.0e-6 if values[index] < target else 0.0
            continue
        change = current - target
        temp = (velocity + omega * change) * dt
        velocity = (velocity - omega * temp) * decay
        value = target + (change + temp) * decay
        if value <= 0.0:
            value, velocity = 0.0, max(0.0, velocity)
        elif value >= 1.0:
            value, velocity = 1.0, min(0.0, velocity)
        if value < current * kept:
            value = current * kept
            velocity = (value - current) / dt
        values[index] = min(value, current + most)
        velocities[index] = velocity


def _smooth_gate(value: float, low: float, high: float) -> float:
    if value <= low:
        return 0.0
    if value >= high:
        return 1.0
    x = (value - low) / max(1.0e-6, high - low)
    return x * x * (3.0 - 2.0 * x)


def _ramp_interval(quiet_s: float, loud_s: float, intensity: float) -> float:
    """The minimum gap between two firings at passage ``intensity``: ``quiet_s`` in the track's
    quietest passage, ``loud_s`` (the accepted loud-passage cadence) in its loudest."""
    return quiet_s + (loud_s - quiet_s) * _clamp01(intensity)


def _ramp_reward(intensity: float, gate: float, standout: float) -> float:
    """What a firing earns, 0..1: the near-silence ``gate`` (``musical_weight``) times the passage
    ramp (``_RAMP_QUIET_REWARD`` in the quietest passage, 1 in the loudest, convex) times how far
    the event stands above the track's usual level (``standout``, 0.6..1.4)."""
    ramp = passage_ramp(intensity, _RAMP_QUIET_REWARD)
    return _clamp01(_clamp01(gate) * ramp * max(0.6, min(1.4, float(standout))))


def _incoming_motion_intensity(event_strength: float, acoustic_impact: float) -> float:
    """Continuous cohort motion authority, deliberately separate from admission.

    The shared transient/event lanes clamp sufficiently strong events to 1.0.  A
    clamped event is still excellent evidence that *something happened*, but it
    cannot tell Sphere whether that event was a mild flat-passage transient or a
    large kick/vocal jump.  Keep only a modest event-confidence floor and let the
    Sphere-local acoustic contrast own the rest of the 0..1 travel range.
    """

    event = _clamp01(event_strength)
    impact = _clamp01(acoustic_impact)
    confidence_floor = 0.07 + 0.19 * event
    return _clamp01(confidence_floor + (1.0 - confidence_floor) * pow(impact, 1.16))


def _incoming_density_from_event(event_strength: float, motion_intensity: float) -> float:
    """Return qualified-cohort population without using ambient passage loudness.

    Admission remains owned by typed/onset evidence plus the Sphere-local silence
    gate. Population is a separate reward: motion evidence supplies most of the
    drive while event confidence provides a modest multiplier. A barely qualified
    event therefore remains visible, a strong kick/vocal over a loud bed remains
    strongly reactive, and 100% density requires both authorities to reach their
    maximum rather than merely playing inside loud material.
    """

    event = _clamp01(event_strength)
    motion = _clamp01(motion_intensity)
    event_multiplier = (1.0 - _INCOMING_DENSITY_EVENT_WEIGHT) + _INCOMING_DENSITY_EVENT_WEIGHT * event
    drive = _clamp01(motion * event_multiplier)
    shaped = pow(drive, _INCOMING_DENSITY_CURVE)
    return _clamp01(
        _INCOMING_DENSITY_MIN_ACTIVE
        + (1.0 - _INCOMING_DENSITY_MIN_ACTIVE) * shaped
    )


def _clean_spectrum(spectrum: tuple[float, ...]) -> tuple[float, ...]:
    """The analysis spectrum, itself unless a band is not a finite non-negative number."""
    if not spectrum or (math.isfinite(sum(spectrum)) and min(spectrum) >= 0.0):
        return spectrum
    return tuple(_bounded_nonnegative(value, 1.0e6) for value in spectrum)


def _soft_top(value: float) -> float:
    """A zone's travel for an amplitude: itself up to the knee, then easing toward the top without reaching it."""
    if value <= _ZONE_KNEE:
        return max(0.0, value)
    room = _ZONE_TOP - _ZONE_KNEE
    return _ZONE_KNEE + room * (1.0 - math.exp(-(value - _ZONE_KNEE) / room))


def _body_fullness(loudness: float) -> float:
    """How full the body stands at ``loudness`` (``_BODY_CURVE``)."""
    below = _BODY_CURVE[0]
    if loudness <= below[0]:
        return below[1]
    for above in _BODY_CURVE[1:]:
        if loudness < above[0]:
            return below[1] + (above[1] - below[1]) * (loudness - below[0]) / (above[0] - below[0])
        below = above
    return below[1]


def body_top(size_response: float) -> float:
    """The largest growth of the body, reached only by the loudest music, for a Size Response."""
    return _BODY_TOP_SHARE * min(0.42, 0.040 + 0.150 * max(0.0, min(2.54, float(size_response))))


def _voice_ease(drive: float) -> float:
    """``drive`` itself up to ``_VOICE_KNEE``, then easing towards ``_VOICE_TOP``, which it never reaches."""
    if drive <= _VOICE_KNEE:
        return drive
    room = _VOICE_TOP - _VOICE_KNEE
    return _VOICE_KNEE + room * (1.0 - math.exp(-(drive - _VOICE_KNEE) / room))


def _motion_activity(fast: float, slow: float, gain: float) -> float:
    raw = abs(float(fast) - float(slow)) * float(gain)
    if raw <= _ACTIVITY_DEAD_ZONE:
        return 0.0
    return _clamp01((raw - _ACTIVITY_DEAD_ZONE) / (1.0 - _ACTIVITY_DEAD_ZONE))


def _consume_event(scheduler: Any, event_type: str, *, max_age_s: float):
    if scheduler is None:
        return None
    consume = getattr(scheduler, "consume_next", None)
    if not callable(consume):
        return None
    try:
        return consume(event_type, max_age_s=max_age_s)
    except Exception:
        return None


def _event_strength(event: object | None) -> float:
    return _clamp01(getattr(event, "strength", 0.0) if event is not None else 0.0)


def _event_packet(strength: float, *, floor: float = 0.0) -> float:
    s = _clamp01(strength)
    if s <= 0.0:
        return 0.0
    return _clamp01(float(floor) + (1.0 - float(floor)) * math.sqrt(s))


@dataclass(slots=True)
class _LaneOnsets:
    """One lane of the spectrum: its follower, its current attack and the patches that answer it, each with its share."""

    level: float = 0.0
    follower: float = 0.0
    armed: bool = True
    started: float = -1.0e9
    strength: float = 0.0
    struck: tuple[tuple[int, float], ...] = ()

    def restart(self) -> None:
        """A new source: nothing to rise over yet (the walk goes on)."""
        self.level = self.follower = self.strength = 0.0
        self.armed = True
        self.started = -1.0e9


@dataclass(slots=True)
class _ParticleCohort:
    active: bool = False
    progress: float = 1.0
    duration: float = _INCOMING_TRAVEL_NORMAL_S
    strength: float = 0.0
    density: float = 0.0
    section: int = 0
    lane: int = 0
    velocity_accent: float = 0.0
    vocal_bounce: float = 0.0
    outtake: bool = False


class SphereFrameRuntime(RetirableFrameRuntime):
    """Own Sphere-only packet, sustained, tracer and rotation envelopes."""

    def __init__(self) -> None:
        super().__init__()
        self._activation_identity: tuple[int, int, int] | None = None
        self._started_at = 0.0
        self._last_ts = 0.0
        self._size_pulse = 0.0
        self._sustained_drive = 0.0
        self._rotation_drive = 0.0
        self._rotation_phase = 0.0
        self._tracer_drive = 0.0
        self._tracer_phase = 0.0
        self._section_targets = [0.0] * SECTION_COUNT
        self._section_drives = [0.0] * SECTION_COUNT
        self._section_velocities = [0.0] * SECTION_COUNT
        self._incoming_drive = 0.0
        self._incoming_density = 1.0
        self._incoming_gate_open = False
        self._last_incoming_ts = -1.0e9
        self._intake_energy_slow = 0.0
        self._last_intake_motion_intensity = 0.0
        self._particle_cohorts = [_ParticleCohort() for _ in range(_PARTICLE_COHORT_COUNT)]

        self._bass_fast = 0.0
        self._bass_slow = 0.0
        self._vocal_fast = 0.0
        self._vocal_slow = 0.0
        self._shape_slow = [0.5, 0.5]
        self._transient_slow = [0.0, 0.0, 0.0]
        self._prev_spectrum: tuple[float, ...] = ()
        self._flux_mean = 0.0
        self._flux_dev = 0.0
        self._lanes = [_LaneOnsets() for _ in LANES]
        self._lanes_primed = False
        self._last_big_ts = -1.0e9
        self._sung = 0.0
        self._recent = 0.0
        self._heard: tuple[float, ...] = ()
        self._bands: tuple[int, ...] = ()
        self._patch_struck = [-1.0e9] * SHELL_ZONES
        self._light_targets = [0.0] * ZONE_COUNT
        self._light_from = [0.0] * SHELL_ZONES
        self._light_swells = [0.0] * ZONE_COUNT
        self._zone_lights = [0.0] * ZONE_COUNT
        many, few = _NARROW
        self._narrow = [_clamp01((many - blocks) / (many - few)) for blocks in patch_blocks()]
        self._stands_from = [_EDGE_STANDS[0] - _NARROW_STANDS[0] * narrow for narrow in self._narrow]
        self._voice_places = [0.0] * (3 * len(VOICE_ZONES))
        self._voice_slot = -1
        self._voice_blocks, self._tracer_blocks = VoiceBlocks(), TracerBlocks()
        self._tracer_travelled = 0.0
        self._voice_peak = 0.0
        self._parameters, self._fields = FrozenFields(), {}
        self._view = (0.0, 0.0)
        self._turning = 0.0
        self._phrase_open = False
        self._phrase_started = -1.0e9
        self._phrase_heard = -1.0e9
        self._tracer_queued = self._tracer_speed = 0.0
        self._tracer_impulse = 0.0
        self._last_tracer_event_ts = -1.0e9
        self._fullness_floor = 0.0
        self._fullness_peak = 0.0
        self._fullness_initialized = False
        self._source_active = False
        self._last_reward = 0.0
        self._intensity_now = 0.0

        self._last_diag_ts = 0.0
        self._packets_since_diag = 0
        self._packet_sources_since_diag = {
            "vocal": 0,
            "spectral": 0,
            "kick": 0,
            "snare": 0,
            "onset": 0,
            "big": 0,
        }

        self._latest = SphereResolvedFrame(
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            tuple(0.0 for _ in range(SECTION_COUNT)),
            tuple(self._voice_places),
            (),
            (),
            tuple(self._zone_lights),
            0.0,
            1.0,
            (),
            FrozenFields(),
            VisualizerEnergyState(),
            VisualizerTransientState(),
            False,
        )

    @retirement_fenced
    def rebase_clock(self) -> None:
        """Display power resumed after a park: the next step integrates no parked gap (state stays warm)."""
        if self._activation_identity is not None:
            self._last_ts = None

    def reset(self) -> None:
        self.__init__()

    def _lane_onset(self, lane: int, *, now: float, strength: float, gap: float) -> bool:
        """Offer ``lane`` an onset of ``strength``: a new one takes patches of the lane, the same attack
        still rising (``_LANE_ATTACK_S``) only grows. True when it is a new one."""
        state = self._lanes[lane]
        age = now - state.started
        if age < gap:
            if age <= _LANE_ATTACK_S:
                state.strength = max(state.strength, strength)
            return False
        if lane != VOWEL:
            state.struck = self._patches_for(lane, now=now, count=2 if strength * self._last_reward >= _SECOND_PATCH else 1)
        state.started = now
        state.strength = strength
        return True

    def _viewer(self) -> tuple[float, float, float]:
        """The shell's direction that faces the viewer now."""
        return self._picture()[2]

    def _downward(self) -> tuple[float, float, float]:
        """The shell's direction that is the picture's down now."""
        x, y, z = self._picture()[1]
        return -x, -y, -z

    def _picture(self) -> tuple[tuple[float, float, float], ...]:
        return picture_on_shell(self._rotation_phase, str(self._fields.get("sphere_spin_direction", "")), *self._view)

    def _patches_for(self, lane: int, *, now: float, count: int) -> tuple[tuple[int, float, float], ...]:
        """The patches of ``lane`` that answer the sound striking it now, each with its share and the most it may rise to
        (one that still stands out: ``_AGAIN_PUSH``): a hit is always seen, in a place that stood still before it, away
        from what still stands out."""
        zones, viewer, down = LANE_ZONES[lane], self._viewer(), self._downward()
        levels = [self._heard[self._bands[zone]] for zone in zones] if self._bands else [1.0] * len(zones)
        loudest = max(max(levels), 1.0e-6)
        far, near = _PATCH_VIEW
        out = [self._section_drives[zone] > _PATCH_OUT or now - self._patch_struck[zone] < _PATCH_RISES_S
               for zone in range(SHELL_ZONES)]
        singing = [tuple(self._voice_places[3 * at:3 * at + 3]) for at, zone in enumerate(VOICE_ZONES)
                   if self._section_drives[zone] > _VOICE_HOME]
        worth, shares, views = {}, {}, {}
        for zone, level in zip(zones, levels):
            x, y, z = ZONE_DIRECTIONS[zone]
            seen = _clamp01((x * viewer[0] + y * viewer[1] + z * viewer[2] - far) / (near - far))
            views[zone] = seen
            since = now - self._patch_struck[zone]
            rested = min(1.0, since / _PATCH_RESTS_S) - (_VIEW_SAY + _CROWD_SAY if since < _PATCH_AGAIN_S else 0.0)
            crowd = max((share for other, share in _NEIGHBOURS[zone] if out[other]), default=0.0)
            hangs = self._narrow[zone]
            if hangs > 0.0:
                hangs *= _smooth_gate(x * down[0] + y * down[1] + z * down[2], *_LOW)
            if hangs > 0.0:
                hangs *= 1.0 - _smooth_gate(x * viewer[0] + y * viewer[1] + z * viewer[2], *_OUTLINE)
            worth[zone] = (_VIEW_SAY * seen - _TAIL_SAY * hangs + 2.2 * rested + _BAND_SAY * level / loudest
                           - _CROWD_SAY * crowd)
            beside = max((x * a + y * b + z * c for a, b, c in singing), default=-1.0)
            worth[zone] -= _CLEAR_SAY * max(0.0, beside - _VOICE_CLEAR)
            shares[zone] = ((_BAND_LEAST + (1.0 - _BAND_LEAST) * level / loudest)
                            * (1.0 - (1.0 - _BESIDE_SHARE) * _clamp01((beside - _VOICE_CLEAR) / (_BESIDE_ON - _VOICE_CLEAR))))
        taken = []
        for _ in range(count):
            best = max((zone for zone in zones if zone not in taken), key=lambda zone: (worth[zone], -zone))
            taken.append(best)
            self._patch_struck[best] = now
            self._light_from[best] = self._zone_lights[best]
            for zone, near_it in _NEIGHBOURS[best]:
                if zone in worth:
                    worth[zone] -= _CROWD_SAY * near_it
        return tuple((zone, shares[zone] * (_SECOND_SHARE * (_SECOND_EDGE + (1.0 - _SECOND_EDGE)
                                                              * min(1.0, views[zone] / _SECOND_VIEW)) if index else 1.0),
                      self._section_drives[zone] + _AGAIN_PUSH if self._section_drives[zone] > _PATCH_OUT else 1.0)
                     for index, zone in enumerate(taken))

    def _eased_at_the_outline(self) -> tuple[float, ...]:
        """The drives as drawn: near the outline a patch stays lower (``_EDGE_STANDS``), a louder one still the higher.
        Only one above the first of those heights is looked at: below it nothing changes."""
        viewer = down = None
        drawn = list(self._section_drives)
        for zone, drive, least in zip(range(SHELL_ZONES), drawn, self._stands_from):
            if drive <= least:
                continue
            if viewer is None:
                viewer = a, b, c = self._viewer()
            x, y, z = ZONE_DIRECTIONS[zone]
            toward = x * a + y * b + z * c
            if toward >= _OUTLINE[1]:
                continue
            (knee, top), hangs = _EDGE_STANDS, self._narrow[zone]
            if hangs > 0.0:
                down = down or self._downward()
                hangs *= _smooth_gate(x * down[0] + y * down[1] + z * down[2], *_LOW)
                knee, top = knee - _NARROW_STANDS[0] * hangs, top - _NARROW_STANDS[1] * hangs
            if drive > knee:
                eased = (knee + (top - knee) * (1.0 - math.exp((knee - drive) / (top - knee)))
                         + _NARROW_RISES * hangs * (drive - knee))
                drawn[zone] = eased + (drive - eased) * _smooth_gate(toward, *_OUTLINE)
        return tuple(drawn)

    def _ease_lights(self, dt: float) -> None:
        """Every place's light one frame on: towards what its last hit (or the voice) asks for, through two equal stages,
        so it neither starts nor stops at once."""
        if dt <= 0.0:
            return
        hit, sung = 1.0 - math.exp(-dt / _LIGHT_SWELL_S), 1.0 - math.exp(-dt / _VOICE_LIGHT_SWELL_S)
        swells, lights = self._light_swells, self._zone_lights
        for zone, target in enumerate(self._light_targets):
            step = hit if zone < SHELL_ZONES else sung
            swell = swells[zone] = swells[zone] + step * (target - swells[zone])
            light = lights[zone] + step * (swell - lights[zone])
            lights[zone] = light if light > 1.0e-5 or target > 0.0 else 0.0

    def _resting_patch(self, lane: int) -> int:
        """The patch of ``lane`` struck longest ago."""
        return min(LANE_ZONES[lane], key=lambda zone: (self._patch_struck[zone], zone))

    def _struck_patch(self, lane: int) -> int:
        """The patch ``lane`` struck last; the voice's, the one its phrase stands on."""
        if lane != VOWEL or self._voice_slot < 0:
            return max(LANE_ZONES[AIR if lane == VOWEL else lane], key=lambda zone: (self._patch_struck[zone], -zone))
        place = self._voice_places[3 * self._voice_slot:3 * self._voice_slot + 3]
        return max(range(SHELL_ZONES), key=lambda zone: sum(a * b for a, b in zip(ZONE_DIRECTIONS[zone], place)))

    def _voice_turned_away(self) -> bool:
        """Whether the ball has carried the singing place to its edge as the viewer sees it."""
        x, y, z = self._viewer()
        at = 3 * self._voice_slot
        return x * self._voice_places[at] + y * self._voice_places[at + 1] + z * self._voice_places[at + 2] < _VOICE_AWAY

    def _open_phrase(self) -> None:
        """Give the phrase that begins now its place (``open_voice_place``), in the slot longest home; while none is home
        it goes on where the last one sang."""
        home = [at for at, zone in enumerate(VOICE_ZONES) if self._section_drives[zone] <= _VOICE_HOME]
        if not home:
            return
        slot = min(home, key=lambda at: self._zone_lights[VOICE_ZONES[at]])     # its light, too, is gone: none leaps
        places = [tuple(self._voice_places[3 * at:3 * at + 3]) for at in range(len(VOICE_ZONES))]
        spin, (turn, tilt) = str(self._fields.get("sphere_spin_direction", "")), self._view
        ahead = self._rotation_phase + self._turning * _PHRASE_AHEAD_S
        self._voice_places[3 * slot:3 * slot + 3] = open_voice_place(
            places[self._voice_slot] if self._voice_slot >= 0 else None,
            [place for place, zone in zip(places, VOICE_ZONES) if self._section_drives[zone] > _VOICE_HOME],
            lambda seen: seen_on_shell(seen, self._rotation_phase, spin, turn, tilt),
            lambda seen: seen_on_shell(seen, ahead, spin, turn, tilt))
        self._section_targets[VOICE_ZONES[slot]] = 0.0
        self._voice_blocks.go_to(tuple(self._voice_places[3 * slot:3 * slot + 3]))
        self._voice_slot = slot
        self._voice_peak = 0.0

    def _hear_voice(self, *, now: float, dt: float, loudness: float, response: float, weight: float) -> float:
        """The singing place's drive this frame, 0..1, keeping the phrase: an onset of the voice opens one (level alone
        never does), a rest ends it, a held note eases off.
        ``response`` is the Vocal Response, ``weight`` the music's (0: too quiet to move anything, or below the
        authored floor)."""
        low, full = _SUNG_LEVEL
        vowel = self._lanes[VOWEL].level
        level = vowel + _SUNG_MID * self._lanes[MID].level * min(1.0, vowel / _SUNG_VOWEL)
        level = _clamp01((level - low) / (full - low))
        self._sung = _ema(self._sung, level, dt, _SUNG_RISE_S if level > self._sung else _SUNG_FALL_S)
        self._recent = _ema(self._recent, loudness, dt, _RECENT_S)
        onset = max(self._lanes[lane].started for lane in SUNG_LANES)
        if level > 0.04:
            self._phrase_heard = now
        elif now - self._phrase_heard > _PHRASE_REST_S:
            self._phrase_open = False
        if onset == now and weight > 0.0 and (
                not self._phrase_open or now - self._phrase_started > _PHRASE_LONGEST_S or self._voice_turned_away()):
            self._phrase_open = True
            self._phrase_started = self._phrase_heard = now
            self._open_phrase()
        if not self._phrase_open:
            return 0.0
        quiet, loud = _SUNG_LOUDNESS
        size = _SUNG_QUIET + (1.0 - _SUNG_QUIET) * _clamp01((self._recent - quiet) / (loud - quiet))
        voice = _voice_ease(_SUNG_SHARE * self._sung * math.exp(-max(0.0, now - onset) / _SUNG_HOLD_S)
                            * response * weight * size)
        self._voice_peak = max(voice, _decay(self._voice_peak, dt, _VOICE_HOLD_S))
        return max(voice, _VOICE_HOLD * self._voice_peak)

    def _sing(self, zone: int, amplitude: float) -> None:
        """The voice at its place, its height and its light."""
        if amplitude >= _PACKET_MIN_AMPLITUDE:
            high = _soft_top(amplitude)
            self._light_targets[zone] = max(self._light_targets[zone], high)
            self._section_targets[zone] = max(self._section_targets[zone], high)

    def _strike(self, zone: int, amplitude: float, most: float) -> None:
        """A hit on a patch: its light, more of it than was there, and its height up to ``most``."""
        if amplitude >= _PACKET_MIN_AMPLITUDE:
            high = _soft_top(amplitude)
            glowed = self._light_from[zone]
            self._light_targets[zone] = max(self._light_targets[zone], glowed + (1.0 - glowed) * high ** LIGHT_BY_STRENGTH)
            self._section_targets[zone] = max(self._section_targets[zone], min(high, most))

    def _move_lanes(self, *, now: float, reward: float, sung: float, vocal_response: float) -> None:
        """This frame's places: the phrase's stands at least at the voice itself (``sung``), and every lane whose attack
        is under way holds its patches at what each has earned of it: the voice's lane the phrase's place."""
        singing = VOICE_ZONES[max(0, self._voice_slot)]
        if self._phrase_open:
            self._sing(singing, sung)
        for lane, state in enumerate(self._lanes):
            if now - state.started > _LANE_ATTACK_S or state.strength <= 0.0:
                continue
            amplitude = state.strength * reward
            if lane == VOWEL:
                if self._phrase_open:
                    self._sing(singing, amplitude * vocal_response * _VOICE_STRIKE)
                continue
            for zone, share, most in state.struck:
                self._strike(zone, amplitude * share, most)

    def _big_moment(self, *, now: float, loudness: float, reward: float) -> bool:
        """The rare moment that raises ``_BIG_PATCHES`` more of every lane's patches: ``_BIG_LANES`` lanes struck hard
        together in very loud music."""
        struck = [state for state in self._lanes
                  if now - state.started <= _BIG_WINDOW_S and state.strength >= _BIG_STRENGTH]
        if len(struck) < _BIG_LANES or loudness < _BIG_LOUDNESS or now - self._last_big_ts < _BIG_GAP_S:
            return False
        self._last_big_ts = now
        for lane in range(len(LANES)):
            if lane != VOWEL:
                for zone, _share, most in self._patches_for(lane, now=now, count=_BIG_PATCHES):
                    self._strike(zone, _BIG_SHARE * reward, most)
        return True

    def _advance_particle_cohorts(self, dt: float) -> None:
        """Advance bounded detached-voxel cohorts without changing audio authority."""

        if dt <= 0.0:
            return
        for cohort in self._particle_cohorts:
            if not cohort.active:
                continue
            cohort.progress = min(1.0, cohort.progress + dt / max(1.0e-6, cohort.duration))
            if cohort.progress >= 1.0:
                cohort.active = False
                cohort.progress = 1.0

        active = [cohort for cohort in self._particle_cohorts if cohort.active]
        if active:
            # The aggregate fields are for the tools and the Studio's readings; the cohorts
            # alone are drawn.
            self._incoming_drive = max(
                cohort.strength * (1.0 - cohort.progress) for cohort in active
            )
            newest = min(active, key=lambda cohort: cohort.progress)
            self._incoming_density = newest.density
        else:
            self._incoming_drive = 0.0

    def _particle_cohort_snapshot(self) -> tuple[SphereParticleCohort, ...]:
        return tuple(
            SphereParticleCohort(
                progress=_clamp01(cohort.progress),
                strength=_clamp01(cohort.strength),
                density=_clamp01(cohort.density),
                section=int(cohort.section) % SECTION_COUNT,
                lane=int(cohort.lane) & 3,
                velocity_accent=_clamp01(cohort.velocity_accent),
                vocal_bounce=_clamp01(cohort.vocal_bounce),
                outtake=bool(cohort.outtake),
            )
            for cohort in self._particle_cohorts
            if cohort.active
        )

    def _author_incoming(
        self,
        *,
        now: float,
        zone: int,
        strength: float,
        density: float,
        velocity_accent: float,
        velocity_response_enabled: bool,
        source: str,
        outtake: bool,
        min_interval: float = _SPHERE_INCOMING_MIN_INTERVAL_S,
    ) -> None:
        if now - self._last_incoming_ts < min_interval:
            return
        value = _clamp01(strength)
        if value <= 0.0:
            return

        # Reuse an inactive slot first. If all four are still travelling, only
        # recycle only a cohort already visually at the settle boundary. Otherwise
        # the detached layer is visibly full and this secondary reward may coalesce
        # rather than teleport an in-flight population.
        slot = next((item for item in self._particle_cohorts if not item.active), None)
        if slot is None:
            oldest = max(self._particle_cohorts, key=lambda item: item.progress)
            if oldest.progress < _INCOMING_RECYCLE_PROGRESS:
                self._last_incoming_ts = now
                return
            slot = oldest

        velocity = _clamp01(velocity_accent) if velocity_response_enabled else 0.0
        # Duration carries the primary velocity semantics.  Curve velocity rather
        # than linearly mapping it so moderate events occupy the middle of the
        # range instead of visually collapsing toward the fast endpoint.
        speed_mix = pow(velocity, 1.35)
        if outtake:
            duration = (
                _OUTTAKE_TRAVEL_NORMAL_S
                + (_OUTTAKE_TRAVEL_FAST_S - _OUTTAKE_TRAVEL_NORMAL_S) * speed_mix
                if velocity_response_enabled
                else _OUTTAKE_TRAVEL_FIXED_S
            )
            minimum_duration = _OUTTAKE_TRAVEL_FAST_S
        else:
            duration = (
                _INCOMING_TRAVEL_NORMAL_S
                + (_INCOMING_TRAVEL_FAST_S - _INCOMING_TRAVEL_NORMAL_S) * speed_mix
                if velocity_response_enabled
                else _INCOMING_TRAVEL_FIXED_S
            )
            minimum_duration = _INCOMING_TRAVEL_FAST_S

        # The cohort is blocks of the shell round ``zone`` (``sphere_zones.FLOW_REACH``).
        slot_index = self._particle_cohorts.index(slot)
        slot.active = True
        slot.progress = 0.0
        slot.duration = max(minimum_duration, float(duration))
        # Keep every admitted event visibly reactive, but let flat transients use
        # modestly less travel amplitude than a genuine acoustic jump.  Bounce is
        # intentionally independent below so vocal recoil keeps its full reward.
        slot.strength = value * (0.76 + 0.24 * velocity) if velocity_response_enabled else value
        slot.density = _clamp01(density)
        slot.section = int(zone) % SECTION_COUNT
        # Fixed lane partitions make overlapping cohorts genuinely independent:
        # each active cohort owns a disjoint quarter of the stable eligible
        # population instead of repeatedly resetting the same 46% foundation.
        slot.lane = slot_index & 3
        slot.velocity_accent = velocity
        # Preserve the physically liked vocal return: a vocal-owned incoming
        # cohort gets one modest late-flight outward recoil before settling.
        slot.vocal_bounce = _clamp01(value if source == "vocal" else 0.0)
        slot.outtake = bool(outtake)

        self._incoming_drive = max(self._incoming_drive, value)
        self._incoming_density = slot.density
        self._last_incoming_ts = now

    def _transient_crest(self, transient: VisualizerTransientState) -> tuple[float, tuple[float, float, float]]:
        raw = (
            _bounded_nonnegative(transient.bass, 3.0),
            _bounded_nonnegative(transient.mid, 3.0),
            _bounded_nonnegative(transient.high, 3.0),
        )
        components: list[float] = []
        for value, baseline in zip(raw, self._transient_slow):
            # Baseline-relative headroom preserves a real edge when the shared
            # transient bus is hot or even pinned at 2.5, then naturally tends
            # back to zero while that plateau remains held.
            denominator = max(0.18, 0.26 + baseline * 0.24)
            components.append(_clamp01(max(0.0, value - baseline) / denominator))
        # Bass is useful for one-hit kicks, while mid/high are slightly preferred
        # so vocals and piano attacks do not have to compete with a hot low-end bed.
        score = _clamp01(max(components[0] * 0.90, components[1] * 0.98, components[2]))
        return score, (components[0], components[1], components[2])

    def _spectral_onset(
        self,
        *,
        now: float,
        dt: float,
        spectrum: tuple[float, ...],
        fft_bins: int,
        loudness: float,
        intensity: float,
    ) -> float:
        """Each lane's own onset in the raw analysis spectrum, answered in the frame its rise is heard; returns
        the strongest one that began now (0: none).

        ``spectrum`` is published at the verified FFT commit boundary before Spectrum shape,
        temporal bar smoothing and AGC, already banded: Sphere adds no FFT or worker.
        """
        if len(spectrum) < 8:
            self._lanes_primed = False
            self._bands = ()
            return 0.0
        self._heard, self._bands = spectrum, zone_bands(len(spectrum), fft_bins)
        ease = _LANE_QUIET_SHARE + (1.0 - _LANE_QUIET_SHARE) * _clamp01(loudness / MUSICAL_USUAL_LOUDNESS)
        rises = []
        for state, (first, stop) in zip(self._lanes, lane_bands(len(spectrum), fft_bins)):
            state.level = sum(spectrum[first:stop]) / (stop - first) if stop > first else 0.0
            if not self._lanes_primed:
                state.follower = state.level
            rises.append(state.level - state.follower)
        self._lanes_primed = True
        for lane in SUNG_LANES:
            rises[lane] -= _LANE_BLEED * max(0.0, rises[LOW]) * _LANE_RISE[lane] / _LANE_RISE[LOW]
        shares = [rise / (least * ease) for rise, least in zip(rises, _LANE_RISE)]
        strongest = 0.0
        for lane, state in enumerate(self._lanes):
            share = shares[lane]
            if share >= 1.0:
                grown = _clamp01((share - 1.0) / (_LANE_FULL - 1.0)) ** _LANE_GROWTH
                strength = _LANE_LEAST + (1.0 - _LANE_LEAST) * grown
                if state.armed:
                    if self._lane_onset(lane, now=now, strength=strength, gap=_ramp_interval(
                            _LANE_QUIET_GAP_S[lane], _LANE_GAP_S[lane], intensity / _LANE_OFTEN)):
                        state.armed = False
                        strongest = max(strongest, strength)
                elif now - state.started <= _LANE_ATTACK_S:
                    state.strength = max(state.strength, strength)
            elif share < _LANE_REARM:
                state.armed = True
            state.follower = _ema(state.follower, state.level, dt,
                                  _LANE_FOLLOW_UP_S if state.level > state.follower else _LANE_FOLLOW_DOWN_S)
        return strongest

    def _spectral_flux(self, *, dt: float, spectrum: tuple[float, ...]) -> tuple[float, float, float]:
        """(flux, its threshold, the spectrum's mean level): the whole spectrum's half-wave flux.

        Positive log-ratio movement with a support gate: attacks in quiet and loud songs read
        alike without letting tiny near-zero noise bins win merely because their relative ratio
        is large.
        """
        current = spectrum
        spectrum_level = sum(current) / max(1, len(current))
        threshold = max(_FLUX_MIN_THRESHOLD, self._flux_mean + _FLUX_THRESHOLD_SIGMA * self._flux_dev)
        previous, self._prev_spectrum = self._prev_spectrum, current
        if len(current) < 8 or len(previous) != len(current):
            return 0.0, threshold, spectrum_level
        previous_level = sum(previous) / max(1, len(previous))
        epsilon = max(1.0e-8, min(spectrum_level, previous_level) * 0.012)
        support_scale = max(1.0e-8, spectrum_level * 0.34)
        count = len(current)
        low_end = max(1, int(count * 0.23))
        mid_end = max(low_end + 1, int(count * 0.68))
        weighted: list[float] = []
        for index, (value, prior) in enumerate(zip(current, previous)):
            if value <= prior or value <= 0.0:
                weighted.append(0.0)
                continue
            weight = 0.88 if index < low_end else (1.08 if index < mid_end else 1.16)
            weighted.append(math.log((value + epsilon) / (prior + epsilon)) * value / (value + support_scale) * weight)
        top_count = max(3, count // 10)
        flux = sum(weighted) / count * 0.40 + sum(sorted(weighted)[-top_count:]) / top_count * 0.60
        if dt > 0.0:
            old_mean = self._flux_mean
            self._flux_mean = _ema(old_mean, flux, dt, _FLUX_MEAN_RISE_S if flux > old_mean else _FLUX_MEAN_FALL_S)
            self._flux_dev = _ema(self._flux_dev, abs(flux - old_mean), dt, _FLUX_DEV_S)
        return flux, threshold, spectrum_level

    def _trigger_tracer(self, *, now: float, strength: float, debounce: float = _TRACER_EVENT_DEBOUNCE_S) -> None:
        value = _clamp01(strength)
        if value <= 0.0 or now - self._last_tracer_event_ts < debounce:
            return
        step = _TRACER_STEP_MIN + (_TRACER_STEP_MAX - _TRACER_STEP_MIN) * value
        self._tracer_queued = min(_TRACER_MAX_BACKLOG, self._tracer_queued + step)
        # The tracer's light follows what the step earned (it used to start at 0.72 whatever the
        # music, and with steps every ~0.3 s sat pinned near 1).
        self._tracer_impulse = max(self._tracer_impulse, 0.30 + 0.70 * value)
        self._last_tracer_event_ts = now

    def _tracer_on_its_blocks(self) -> tuple[float, ...]:
        """The tracer's three blocks, on by what it travelled this frame; none while it is out."""
        travelled, self._tracer_travelled = self._tracer_travelled, 0.0
        if self._tracer_drive <= TRACER_OUT:
            self._tracer_blocks.rest()
            return ()
        return self._tracer_blocks.step(travelled, self._viewer(), self._voice_blocks.blocks)

    @retirement_fenced
    def resolve(
        self,
        *,
        now_ts: float,
        runtime_generation: int,
        engine_generation: int,
        activation_id: int,
        source_active: bool,
        energy: VisualizerEnergyState,
        reactive_energy: VisualizerEnergyState,
        presence_energy: VisualizerEnergyState,
        musical_level: tuple[float, float],
        musical_intensity: float,
        transient: VisualizerTransientState,
        analysis_spectrum: tuple[float, ...],
        event_scheduler: Any,
        parameters: FrozenFields,
        analysis_fft_bins: int = 0,
        view: tuple[float, float] = (0.0, 0.0),
    ) -> SphereResolvedFrame | None:
        """``musical_level`` is the transient bus's (loudness, presence) for this frame
        (``BeatEngine.get_musical_level``), ``musical_intensity`` how loud the passage is on the
        fixed scale (``BeatEngine.get_musical_intensity``), ``analysis_fft_bins`` the block the
        spectrum was analysed over (``BeatEngine.get_analysis_fft_bins``; 0: the reference block), ``view`` the
        camera's (turn, tilt) as drawn: a phrase opens where the viewer sees it."""
        if not isinstance(parameters, FrozenFields):
            raise TypeError("Sphere runtime requires configure-owned FrozenFields")
        for value, name in (
            (energy, "energy"),
            (reactive_energy, "reactive energy"),
            (presence_energy, "presence energy"),
        ):
            if not isinstance(value, VisualizerEnergyState):
                raise TypeError(f"Sphere runtime requires VisualizerEnergyState for {name}")
        if not isinstance(transient, VisualizerTransientState):
            raise TypeError("Sphere runtime requires VisualizerTransientState")
        if not isinstance(analysis_spectrum, tuple):
            raise TypeError("Sphere runtime requires immutable pre-AGC analysis spectrum tuple")
        if not isinstance(musical_level, tuple) or len(musical_level) != 2:
            raise TypeError("Sphere runtime requires the (loudness, presence) musical level")

        now = float(now_ts)
        active = bool(source_active)
        identity = (int(runtime_generation), int(engine_generation), int(activation_id))
        first_identity = identity != self._activation_identity
        if first_identity:
            self._activation_identity = identity
            self._started_at = now
            self._last_ts = now
            self._size_pulse = 0.0
            self._sustained_drive = 0.0
            self._rotation_drive = 0.0
            self._rotation_phase = 0.0
            self._tracer_drive = 0.0
            self._tracer_phase = 0.0
            self._section_targets = [0.0] * SECTION_COUNT
            self._section_drives = [0.0] * SECTION_COUNT
            self._light_targets = [0.0] * ZONE_COUNT
            self._light_from = [0.0] * SHELL_ZONES
            self._light_swells = [0.0] * ZONE_COUNT
            self._zone_lights = [0.0] * ZONE_COUNT
            self._section_velocities = [0.0] * SECTION_COUNT
            self._incoming_drive = 0.0
            self._incoming_density = 1.0
            self._incoming_gate_open = False
            self._last_incoming_ts = -1.0e9
            self._particle_cohorts = [_ParticleCohort() for _ in range(_PARTICLE_COHORT_COUNT)]

            bass_now = _clamp01(reactive_energy.bass) if active else 0.0
            mid_now = _clamp01(reactive_energy.mid) if active else 0.0
            high_now = _clamp01(reactive_energy.high) if active else 0.0
            vocal_now = mid_now * 0.66 + high_now * 0.34
            self._bass_fast = self._bass_slow = bass_now
            self._vocal_fast = self._vocal_slow = vocal_now
            shape_total = max(1.0e-6, mid_now + high_now)
            self._shape_slow = [mid_now / shape_total, high_now / shape_total]
            self._transient_slow = [
                _bounded_nonnegative(transient.bass, 3.0) if active else 0.0,
                _bounded_nonnegative(transient.mid, 3.0) if active else 0.0,
                _bounded_nonnegative(transient.high, 3.0) if active else 0.0,
            ]
            self._prev_spectrum = tuple(_bounded_nonnegative(value, 1.0e6) for value in analysis_spectrum) if active else ()
            self._flux_mean = 0.0
            self._flux_dev = 0.0
            self._lanes = [_LaneOnsets() for _ in LANES]
            self._lanes_primed = False
            self._last_big_ts = -1.0e9
            self._sung = self._voice_peak = self._turning = 0.0
            self._voice_slot = -1
            self._voice_blocks, self._tracer_blocks = VoiceBlocks(), TracerBlocks()
            self._recent = _bounded_nonnegative(musical_level[0], 1.0e6) if active else 0.0
            self._phrase_open = False
            self._phrase_started = -1.0e9
            self._phrase_heard = -1.0e9
            self._tracer_queued = self._tracer_speed = 0.0
            self._tracer_impulse = 0.0
            self._last_tracer_event_ts = -1.0e9
            initial_live_bass = _bounded_nonnegative(presence_energy.bass, 2.5) if active else 0.0
            initial_live_mid = _bounded_nonnegative(presence_energy.mid, 2.5) if active else 0.0
            initial_live_high = _bounded_nonnegative(presence_energy.high, 2.5) if active else 0.0
            initial_fullness = (
                initial_live_bass * 0.18
                + initial_live_mid * 0.58
                + initial_live_high * 0.24
            ) if active else 0.0
            self._intake_energy_slow = max(
                initial_fullness,
                initial_live_bass * 0.55,
                initial_live_mid * 0.70,
                initial_live_high * 0.70,
            ) if active else 0.0
            self._last_intake_motion_intensity = 0.0
            self._fullness_floor = initial_fullness
            self._fullness_peak = initial_fullness
            self._fullness_initialized = bool(active)
            self._source_active = active
            self._last_reward = 0.0
            self._intensity_now = 0.0
            self._last_diag_ts = now
            self._packets_since_diag = 0
            for key in self._packet_sources_since_diag:
                self._packet_sources_since_diag[key] = 0
            dt = 0.0
        else:
            dt = 0.0 if self._last_ts is None else max(0.0, min(_SPHERE_MAX_STEP_S, now - self._last_ts))
            self._last_ts = now

        if parameters is not self._parameters:
            self._parameters, self._fields = parameters, dict(parameters.entries)
        fields, self._view = self._fields, view         # (the frozen fields are looked up by a walk through them)
        # Existing detached cohorts are presentation state and finish naturally
        # even when the source becomes quiet or inactive. Playback state only
        # controls whether another cohort may be authored.
        self._advance_particle_cohorts(dt)

        bass_now = _clamp01(reactive_energy.bass) if active else 0.0
        mid_now = _clamp01(reactive_energy.mid) if active else 0.0
        high_now = _clamp01(reactive_energy.high) if active else 0.0
        vocal_now = mid_now * 0.66 + high_now * 0.34

        live_bass = _bounded_nonnegative(presence_energy.bass, 2.5) if active else 0.0
        live_mid = _bounded_nonnegative(presence_energy.mid, 2.5) if active else 0.0
        live_high = _bounded_nonnegative(presence_energy.high, 2.5) if active else 0.0
        presence_bass = _clamp01(live_bass)
        presence_mid = _clamp01(live_mid)
        presence_high = _clamp01(live_high)
        presence_vocal = (presence_mid * 0.68 + presence_high * 0.32) if active else 0.0
        loudness_now = (
            live_bass * 0.18 + live_mid * 0.58 + live_high * 0.24
        ) if active else 0.0
        bass_presence_gate = _smooth_gate(presence_bass, _BASS_PRESENCE_LOW, _BASS_PRESENCE_HIGH)
        vocal_presence_gate = _smooth_gate(
            presence_vocal,
            _VOCAL_PRESENCE_LOW,
            _VOCAL_PRESENCE_HIGH,
        )
        # Intake authority is intentionally separate from playback state.  The
        # max-lane term keeps a real isolated kick/vocal eligible while true PCM
        # silence (all live pre-AGC lanes ~0) closes the gate deterministically.
        intake_energy = max(
            loudness_now,
            live_bass * 0.55,
            live_mid * 0.70,
            live_high * 0.70,
        ) if active else 0.0
        # What an admitted event earns this frame (0..1): the shared musical rule.
        level_loudness, level_presence = (
            (_bounded_nonnegative(musical_level[0], 1.0e6), _bounded_nonnegative(musical_level[1], 1.0e6))
            if active else (0.0, 0.0)
        )
        musical = musical_weight(level_loudness, level_presence)
        intensity = _clamp01(musical_intensity) if active else 0.0
        # How far this hit stands out, on the fixed loudness scale (never a learned usual level).
        standout = level_loudness / MUSICAL_USUAL_LOUDNESS
        reward = _ramp_reward(intensity, musical, standout)
        self._last_reward = reward
        self._intensity_now = intensity
        if not active:
            self._incoming_gate_open = False
        elif self._incoming_gate_open:
            if intake_energy <= _INCOMING_GATE_CLOSE:
                self._incoming_gate_open = False
        elif intake_energy >= _INCOMING_GATE_OPEN:
            self._incoming_gate_open = True

        if dt > 0.0:
            sooner = 1.0 + _HOME_SOONER * max(0.0, self._recent - level_loudness)
            kept = [math.exp(-dt * (1.0 if lane == VOWEL else sooner) / release)
                    for lane, release in enumerate(_LANE_RELEASE_S)]
            leaves = math.exp(-dt / _VOICE_LEAVES_S)
            singing = VOICE_ZONES[self._voice_slot] if self._phrase_open else -1
            self._section_targets = [
                0.0 if target < 1.0e-5 else target * (leaves if lane == VOWEL and zone != singing else kept[lane])
                for zone, (target, lane) in enumerate(zip(self._section_targets, ZONE_LANES))]
            dims, sung_dims = math.exp(-dt / _LIGHT_DIMS_S), math.exp(-dt / _VOICE_LIGHT_DIMS_S)
            self._light_targets = [0.0 if target < 1.0e-5 else target * (dims if zone < SHELL_ZONES else sung_dims)
                                   for zone, target in enumerate(self._light_targets)]

        if not active:
            self._bass_fast = self._bass_slow = 0.0
            self._vocal_fast = self._vocal_slow = 0.0
            self._shape_slow = [0.5, 0.5]
            self._transient_slow = [0.0, 0.0, 0.0]
            self._prev_spectrum = ()
            self._lanes_primed = False
            for state in self._lanes:
                state.restart()
            self._sung = self._recent = self._voice_peak = 0.0
            self._phrase_open = False
            self._flux_mean = 0.0
            self._flux_dev = 0.0
            self._tracer_impulse = self._tracer_queued = 0.0
            self._incoming_gate_open = False
            self._intake_energy_slow = 0.0
            self._last_intake_motion_intensity = 0.0
            self._fullness_floor = 0.0
            self._fullness_peak = 0.0
            self._fullness_initialized = False
            self._source_active = False
            bass_activity = vocal_activity = 0.0
            gated_bass_activity = gated_vocal_activity = 0.0
            spectral_onset_strength = 0.0
            spectral_flux = spectral_threshold = spectrum_level = 0.0
            kick_event_strength = vocal_event_strength = snare_event_strength = 0.0
            onset_strength = 0.0
            shape_change = envelope_change = 0.0
            crest_score = 0.0
            crest_components = (0.0, 0.0, 0.0)
            articulation_score = 0.0
            sustained_target = 0.0
            fullness = 0.0
            relative_fullness = 0.0
            staged_growth = 0.0
            rotation_target = 0.0
            acoustic_impact = 0.0
        else:
            if not self._source_active:
                self._bass_fast = self._bass_slow = bass_now
                self._vocal_fast = self._vocal_slow = vocal_now
                self._transient_slow = [
                    _bounded_nonnegative(transient.bass, 3.0),
                    _bounded_nonnegative(transient.mid, 3.0),
                    _bounded_nonnegative(transient.high, 3.0),
                ]
                self._prev_spectrum = tuple(_bounded_nonnegative(value, 1.0e6) for value in analysis_spectrum)
                self._lanes_primed = False
                self._recent = level_loudness           # music that resumes has not fallen away
                self._flux_mean = 0.0
                self._flux_dev = 0.0
                initial_fullness = loudness_now
                self._intake_energy_slow = intake_energy
                self._last_intake_motion_intensity = 0.0
                self._fullness_floor = initial_fullness
                self._fullness_peak = initial_fullness
                self._fullness_initialized = True
                self._source_active = True
            elif dt > 0.0:
                self._bass_fast = _ema(self._bass_fast, bass_now, dt, _BASS_FAST_S)
                self._bass_slow = _ema(self._bass_slow, bass_now, dt, _BASS_SLOW_S)
                self._vocal_fast = _ema(self._vocal_fast, vocal_now, dt, _VOCAL_FAST_S)
                self._vocal_slow = _ema(self._vocal_slow, vocal_now, dt, _VOCAL_SLOW_S)

            bass_activity = _motion_activity(self._bass_fast, self._bass_slow, _BASS_ACTIVITY_GAIN)
            vocal_activity = _motion_activity(self._vocal_fast, self._vocal_slow, _VOCAL_ACTIVITY_GAIN)
            gated_bass_activity = bass_activity * bass_presence_gate
            gated_vocal_activity = vocal_activity * vocal_presence_gate
            analysis_spectrum = _clean_spectrum(analysis_spectrum)
            spectral_flux, spectral_threshold, spectrum_level = self._spectral_flux(
                dt=dt, spectrum=analysis_spectrum)
            spectral_onset_strength = self._spectral_onset(
                now=now, dt=dt, spectrum=analysis_spectrum, fft_bins=int(analysis_fft_bins),
                loudness=level_loudness, intensity=intensity)

            kick_event_strength = _event_strength(
                _consume_event(event_scheduler, "kick", max_age_s=0.28)
            )
            vocal_event_strength = _event_strength(
                _consume_event(event_scheduler, "vocal_swell", max_age_s=0.32)
            )
            snare_event_strength = _event_strength(
                _consume_event(event_scheduler, "snare", max_age_s=0.22)
            )
            onset_strength = (
                _clamp01(transient.onset_strength)
                if transient.onset_detected
                else 0.0
            )

            # Spectral-shape and envelope movement remain useful *articulation*
            # evidence for tracer/rotation.  They are explicitly not packet
            # candidates anymore.
            vocal_shape_total = max(1.0e-6, mid_now + high_now)
            shape_now = (mid_now / vocal_shape_total, high_now / vocal_shape_total)
            shape_delta = (
                abs(shape_now[0] - self._shape_slow[0]) * 1.35
                + abs(shape_now[1] - self._shape_slow[1]) * 1.55
            )
            shape_change = _clamp01(shape_delta * 2.75)
            envelope_change = _clamp01(
                abs(self._vocal_fast - self._vocal_slow)
                / max(0.075, 0.13 + self._vocal_slow)
            )
            if dt > 0.0:
                for idx, value in enumerate(shape_now):
                    self._shape_slow[idx] = _ema(self._shape_slow[idx], value, dt, 0.36)

            crest_score, crest_components = self._transient_crest(transient)
            # Update the transient baseline *after* measuring the rising crest.
            # A held 2.5 plateau therefore converges to zero crest and cannot keep
            # authoring packets just because the shared bus remains saturated.
            if dt > 0.0:
                raw_transient = (
                    _bounded_nonnegative(transient.bass, 3.0),
                    _bounded_nonnegative(transient.mid, 3.0),
                    _bounded_nonnegative(transient.high, 3.0),
                )
                for idx, value in enumerate(raw_transient):
                    self._transient_slow[idx] = _ema(
                        self._transient_slow[idx], value, dt, _TRANSIENT_BASELINE_S
                    )

            vocal_response = max(0.0, min(1.35, float(fields["sphere_vocal_response"])))
            # A typed event is its lane's onset, heard by the shared classifier: it joins the attack the
            # spectrum already found or starts one. No lane waits for another.
            typed = []
            if vocal_response > 0.0 and vocal_event_strength >= _TYPED_VOCAL_MIN_STRENGTH:
                typed.append((VOWEL, "vocal", 0.46 + 0.54 * math.sqrt(vocal_event_strength)))
            if kick_event_strength >= _TYPED_KICK_MIN_STRENGTH:
                typed.append((LOW, "kick", 0.55 + 0.45 * math.sqrt(kick_event_strength)))
            if snare_event_strength >= _TYPED_SNARE_MIN_STRENGTH:
                typed.append((SNAP, "snare", 0.46 + 0.54 * math.sqrt(snare_event_strength)))
            if onset_strength >= _ONSET_MIN_STRENGTH:
                kind = str(transient.onset_type)
                typed.append((LOW if kind in ("kick", "bass") else SNAP if kind == "snare" else VOWEL,
                              "onset", 0.46 + 0.46 * math.sqrt(onset_strength)))
            sources = ["spectral"] if spectral_onset_strength > 0.0 else []
            for lane, source, strength in typed:
                fresh = self._lane_onset(lane, now=now, strength=strength, gap=_ramp_interval(
                    _LANE_QUIET_GAP_S[lane], _LANE_GAP_S[lane], intensity))
                if fresh:
                    sources.append(source)

            # Authored acoustic floors are post-qualification admission gates. Below the fragments' own nothing of
            # theirs moves: neither a hit nor the singing.
            fragment_energy_floor = _clamp01(float(fields.get("sphere_fragment_energy_floor", 0.0)))
            admitted = musical > 0.0 and intensity >= fragment_energy_floor
            sung = self._hear_voice(now=now, dt=dt, loudness=level_loudness, response=vocal_response,
                                    weight=musical if admitted else 0.0)
            if admitted:
                self._move_lanes(now=now, reward=reward, sung=sung, vocal_response=vocal_response)
                big = self._big_moment(now=now, loudness=level_loudness, reward=reward)
                if reward >= _PACKET_MIN_AMPLITUDE:
                    for source in (*sources, *(("big",) if big else ())):
                        self._packets_since_diag += 1
                        self._packet_sources_since_diag[source] += 1

            # Density and velocity are captured per cohort on its event frame.
            # They do not continuously modulate already travelling voxels.
            density_enabled = bool(fields["sphere_incoming_density_response_enabled"])
            velocity_enabled = bool(fields["sphere_incoming_transient_velocity_enabled"])
            outtake_enabled = bool(fields["sphere_particle_outtake_enabled"])

            # Incoming fallout is independently owned by strong typed/onset
            # events. A rise packet winning the fragmentation race must not hide a
            # real vocal/kick arrival, and generic crest/shape activity can never
            # turn this into an ambient particle emitter.
            #
            # Crucially, event strength is *not* velocity strength. The shared
            # transient bus clamps large events to 1.0, which is correct for event
            # confidence but previously made quiet/flat and huge attacks travel at
            # effectively the same speed. Derive a continuous Sphere-local acoustic
            # impact from positive live-pre-AGC jump plus raw-spectrum flux ratio.
            positive_jump = max(0.0, intake_energy - self._intake_energy_slow)
            jump_impact = _smooth_gate(
                positive_jump, _INTAKE_IMPACT_ENERGY_LOW, _INTAKE_IMPACT_ENERGY_HIGH
            )
            flux_ratio = spectral_flux / max(_FLUX_MIN_THRESHOLD, spectral_threshold)
            flux_impact = _smooth_gate(
                flux_ratio, _INTAKE_IMPACT_FLUX_RATIO_LOW, _INTAKE_IMPACT_FLUX_RATIO_HIGH
            )
            acoustic_impact = _clamp01(max(jump_impact, flux_impact))
            if dt > 0.0:
                self._intake_energy_slow = _ema(
                    self._intake_energy_slow, intake_energy, dt, _INTAKE_IMPACT_BASELINE_S
                )

            # The voice outranks the drums it arrives with (guide section 2C); the drums' blocks come with
            # their next hit.
            travels = bool(fields["sphere_fade_incoming_blocks"])       # off: none is drawn, none is authored
            incoming_candidates: list[tuple[float, str, int, float, float]] = []
            for source, lane, event, least, priority, (floor, span) in () if not travels else (
                    ("vocal", VOWEL, vocal_event_strength,
                     _INCOMING_VOCAL_MIN, 1.0, (0.34, 0.46)),
                    ("kick", LOW, kick_event_strength, _INCOMING_KICK_MIN, 0.12, (0.38, 0.42)),
                    ("snare", SNAP, snare_event_strength, _INCOMING_SNARE_MIN, 0.10, (0.30, 0.38)),
                    ("onset", AIR, onset_strength, _INCOMING_ONSET_MIN, 0.06, (0.26, 0.38))):
                if event >= least:
                    # Fragments break off where their sound struck; those that come home land where it is calm.
                    zone = (self._struck_patch(lane) if outtake_enabled
                            else self._resting_patch(AIR if lane == VOWEL else lane))
                    incoming_candidates.append((event + priority, source, zone,
                                                floor + span * math.sqrt(event), event))
            particle_energy_floor = _clamp01(float(fields.get(
                "sphere_particle_energy_floor", _INCOMING_AUTHOR_FLOOR
            )))
            # Real PCM silence cannot author a detached cohort whatever the slider: the live
            # lane's absolute authoring floor stays the presence guard. The authored floor
            # tunes cohort admission on the musical weight, independently of fragmentation.
            authoring_presence = intake_energy >= _INCOMING_AUTHOR_FLOOR
            typed_force_gate = bool(incoming_candidates and authoring_presence)
            musically_present = musical > 0.0 and intensity >= particle_energy_floor
            if (incoming_candidates and authoring_presence and musically_present
                    and (self._incoming_gate_open or typed_force_gate)):
                _incoming_priority, incoming_source, incoming_zone, incoming_strength, event_confidence = max(
                    incoming_candidates, key=lambda item: item[0]
                )
                # A softer-than-usual event earns a smaller, sparser, slower cohort.
                incoming_strength *= reward
                event_confidence *= reward
                motion_intensity = _incoming_motion_intensity(event_confidence, acoustic_impact * reward)
                self._last_intake_motion_intensity = motion_intensity
                if density_enabled:
                    incoming_density = _incoming_density_from_event(
                        event_confidence, motion_intensity
                    )
                else:
                    incoming_density = 1.0
                self._author_incoming(
                    now=now,
                    zone=incoming_zone,
                    strength=incoming_strength,
                    density=incoming_density,
                    velocity_accent=motion_intensity if velocity_enabled else 0.0,
                    velocity_response_enabled=velocity_enabled,
                    source=incoming_source,
                    outtake=outtake_enabled,
                    min_interval=_ramp_interval(_INCOMING_QUIET_INTERVAL_S, _SPHERE_INCOMING_MIN_INTERVAL_S, intensity),
                )
            elif not incoming_candidates:
                self._last_intake_motion_intensity = 0.0

            # Sustained passage weight follows the passage (fast up / gentle down): a loud one still
            # breathes instead of holding the largest body.
            fullness = _body_fullness(level_loudness) * musical
            sustained_target = fullness
            if not self._fullness_initialized:
                self._fullness_floor = fullness
                self._fullness_peak = fullness
                self._fullness_initialized = True
            elif dt > 0.0:
                floor_tau = (
                    _FULLNESS_FLOOR_FALL_S
                    if fullness < self._fullness_floor
                    else _FULLNESS_FLOOR_RISE_S
                )
                peak_tau = (
                    _FULLNESS_PEAK_RISE_S
                    if fullness > self._fullness_peak
                    else _FULLNESS_PEAK_FALL_S
                )
                self._fullness_floor = _ema(
                    self._fullness_floor, fullness, dt, floor_tau
                )
                self._fullness_peak = _ema(
                    self._fullness_peak, fullness, dt, peak_tau
                )

            articulation_score = _clamp01(max(
                crest_score,
                _event_packet(kick_event_strength) * 0.98,
                _event_packet(vocal_event_strength) * 0.92,
                _event_packet(snare_event_strength) * 0.90,
                onset_strength * 0.92,
                gated_vocal_activity * 0.72,
                gated_bass_activity * 0.34,
                shape_change * 0.34 * vocal_presence_gate,
                envelope_change * 0.56 * vocal_presence_gate,
            ))
            # One event stream owns tracer travel. Spectral and typed evidence
            # are coalesced so one sound cannot queue several copies of itself.
            tracer_enabled = bool(fields["sphere_light_tracer_enabled"])
            tracer_event_strength = _clamp01(max(
                spectral_onset_strength,
                _event_packet(kick_event_strength),
                _event_packet(vocal_event_strength) * 0.92,
                _event_packet(snare_event_strength) * 0.94,
                onset_strength * 0.92,
            ))
            tracer_event_strength *= reward
            if tracer_enabled and tracer_event_strength > 0.0:
                self._trigger_tracer(now=now, strength=tracer_event_strength, debounce=_ramp_interval(
                    _TRACER_QUIET_DEBOUNCE_S, _TRACER_EVENT_DEBOUNCE_S, intensity))

            rotation_target = _clamp01(max(
                articulation_score * 0.76,
                crest_score * 0.92,
                _event_packet(kick_event_strength) * 0.86,
                _event_packet(vocal_event_strength) * 0.76,
                onset_strength * 0.74,
                sustained_target * 0.08 * max(bass_presence_gate, vocal_presence_gate),
            )) * passage_ramp(intensity, 0.30) * _clamp01(musical / 0.5)

        relative_fullness = 0.0
        staged_growth = 0.0
        if dt > 0.0:
            sustained_tau = (
                _SUSTAINED_ATTACK_S
                if sustained_target > self._sustained_drive
                else _SUSTAINED_RELEASE_S
            )
            self._sustained_drive = _ema(
                self._sustained_drive,
                sustained_target,
                dt,
                sustained_tau,
            )
            # Near silence the body stays small.
            relative_fullness = staged_growth = (
                _clamp01(self._sustained_drive) * _smooth_gate(self._sustained_drive, 0.02, 0.10))
            self._size_pulse = body_top(fields["sphere_size_response"]) * relative_fullness

            self._tracer_travelled = 0.0
            tracer_enabled = active and bool(fields["sphere_light_tracer_enabled"])
            if not tracer_enabled:
                self._tracer_impulse = self._tracer_queued = self._tracer_speed = 0.0
                tracer_target = 0.0
            else:
                moving = self._tracer_queued > _TRACER_SETTLE_EPS
                if moving:
                    wanted = min(_TRACER_SPEED * (0.5 + 0.5 * self._intensity_now)
                                 * (_TRACER_BETWEEN + (1.0 - _TRACER_BETWEEN) * self._tracer_impulse),
                                 self._tracer_queued / _TRACER_ARRIVES_S)
                    self._tracer_speed = _ema(self._tracer_speed, wanted, dt, _TRACER_LEAVES_S)
                    travelled = min(self._tracer_queued, self._tracer_speed * dt)
                    self._tracer_queued -= travelled
                    self._tracer_travelled = travelled
                    self._tracer_phase += travelled
                    tracer_target = max(0.30 + 0.42 * self._intensity_now, self._tracer_impulse)
                else:
                    self._tracer_queued = self._tracer_speed = 0.0
                    tracer_target = self._tracer_impulse
                # The light's impulse fades while the tracer travels too: with steps queued it is
                # rarely at rest, and an impulse that only faded at rest held the brightest step
                # ever reached (recorded music: ~0.9-1.0 in every passage).
                self._tracer_impulse = _decay(self._tracer_impulse, dt, 0.30)
            tracer_tau = _TRACER_ATTACK_S if tracer_target > self._tracer_drive else _TRACER_RELEASE_S
            self._tracer_drive = _ema(self._tracer_drive, tracer_target, dt, tracer_tau)

            rotation_tau = (
                _SPHERE_ROTATION_ATTACK_S
                if rotation_target > self._rotation_drive
                else _SPHERE_ROTATION_RELEASE_S
            )
            self._rotation_drive = _ema(self._rotation_drive, rotation_target, dt, rotation_tau)

            base_rotation_speed = max(0.0, min(0.5, float(fields["sphere_base_rotation_speed"])))
            velocity_reaction = max(0.0, min(2.0, float(fields["sphere_rotation_speed"])))
            rotation_velocity = base_rotation_speed + velocity_reaction * self._rotation_drive
            self._rotation_phase += rotation_velocity * dt
            if self._tracer_queued > 0.0:
                # The ball turns the other way under it, as fast in loud music as it used to travel: it stood still in the
                # picture for seconds. While it travels it goes with the viewer, not with the ball; at rest it lies on
                # its blocks and turns with them.
                self._tracer_phase += SPIN_AXES.get(
                    str(fields.get("sphere_spin_direction", "")), SPIN_DEFAULT)[1] * rotation_velocity * dt
            self._turning = rotation_velocity
        else:
            base_rotation_speed = max(0.0, min(0.5, float(fields["sphere_base_rotation_speed"])))
            velocity_reaction = max(0.0, min(2.0, float(fields["sphere_rotation_speed"])))
            rotation_velocity = base_rotation_speed + velocity_reaction * self._rotation_drive

        targets = self._section_targets
        # Audio packets always update ``_section_targets`` immediately.  The
        # optional visual interpolation changes only rendered geometry continuity;
        # it never delays/filters onset detection or lowers authored packet strength.
        interpolate_fragments = bool(fields["sphere_fragment_interpolation_enabled"])
        if interpolate_fragments and dt > 0.0:
            _critical_damp(self._section_drives, self._section_velocities, targets, dt,
                           _FRAGMENT_VISUAL_SMOOTH_TIME_S, _ZONE_STEP, math.exp(-dt / _ZONE_HOME_S))
        else:
            self._section_drives = list(targets)
            self._section_velocities = [0.0] * SECTION_COUNT
        self._ease_lights(dt)

        authored_time = max(0.0, now - self._started_at)
        section_tuple = self._eased_at_the_outline()
        zone_lights = tuple(self._zone_lights)
        voice_places = tuple(self._voice_places)
        voice_blocks = self._voice_blocks.step(dt)
        tracer_blocks = self._tracer_on_its_blocks()
        particle_cohorts = self._particle_cohort_snapshot()
        resolved = SphereResolvedFrame(
            authored_time,
            self._size_pulse,
            self._rotation_drive,
            self._rotation_phase,
            self._tracer_drive,
            self._tracer_phase,
            section_tuple,
            voice_places,
            voice_blocks,
            tracer_blocks,
            zone_lights,
            self._incoming_drive,
            self._incoming_density,
            particle_cohorts,
            parameters,
            energy,
            transient,
            resolved_differs(
                self._latest,
                authored_time,
                self._size_pulse,
                self._rotation_drive,
                self._rotation_phase,
                self._tracer_drive,
                self._tracer_phase,
                section_tuple,
                zone_lights,
                self._incoming_drive,
                self._incoming_density,
                particle_cohorts,
                parameters,
                energy,
                transient,
            ),
        )
        self._latest = resolved

        if is_viz_diagnostics_enabled() and now - self._last_diag_ts >= _DIAG_INTERVAL_S:
            logger.debug(
                "[SPHERE_AUDIO] active=%s reactive=%.3f/%.3f/%.3f live=%.3f/%.3f/%.3f presence=%.3f/%.3f "
                "activity=%.3f/%.3f spectrum=%.5f flux=%.4f threshold=%.4f spectral_evt=%.3f crest=%.3f crest_bmh=%.3f/%.3f/%.3f shape=%.3f envelope=%.3f "
                "events=%.3f/%.3f/%.3f onset=%.3f loudness=%.3f floor=%.3f peak=%.3f sustained=%.3f relative=%.3f stage=%.3f body=%.3f tracer=%.3f tracer_phase=%.3f tracer_target=%.3f tracer_remaining=%.3f rotation=%.3f target=%.3f velocity=%.4f phase=%.3f intake=%.3f gate=%s density=%.3f impact=%.3f motion=%.3f cohorts=%d in/out=%d/%d progress=%.3f-%.3f cohort_v=%.3f-%.3f incoming=%.3f section_target=%.3f section_visual=%.3f active_sections=%d packets=%d packet_src=%d/%d/%d/%d/%d/%d "
                "musical=%.3f/%.3f standout=%.3f intensity=%.3f reward=%.3f",
                active,
                bass_now,
                mid_now,
                high_now,
                live_bass,
                live_mid,
                live_high,
                presence_bass,
                presence_vocal,
                gated_bass_activity,
                gated_vocal_activity,
                spectrum_level,
                spectral_flux,
                spectral_threshold,
                spectral_onset_strength,
                crest_score,
                crest_components[0],
                crest_components[1],
                crest_components[2],
                shape_change,
                envelope_change,
                kick_event_strength,
                vocal_event_strength,
                snare_event_strength,
                onset_strength,
                fullness,
                self._fullness_floor,
                self._fullness_peak,
                self._sustained_drive,
                relative_fullness,
                staged_growth,
                self._size_pulse,
                self._tracer_drive,
                self._tracer_phase,
                self._tracer_phase + self._tracer_queued,
                self._tracer_queued,
                self._rotation_drive,
                rotation_target,
                rotation_velocity,
                self._rotation_phase,
                intake_energy,
                self._incoming_gate_open,
                self._incoming_density,
                acoustic_impact,
                self._last_intake_motion_intensity,
                len(particle_cohorts),
                sum(1 for cohort in particle_cohorts if not cohort.outtake),
                sum(1 for cohort in particle_cohorts if cohort.outtake),
                min((cohort.progress for cohort in particle_cohorts), default=1.0),
                max((cohort.progress for cohort in particle_cohorts), default=1.0),
                min((cohort.velocity_accent for cohort in particle_cohorts), default=0.0),
                max((cohort.velocity_accent for cohort in particle_cohorts), default=0.0),
                self._incoming_drive,
                max(self._section_targets, default=0.0),
                max(section_tuple, default=0.0),
                sum(1 for value in section_tuple if value > 0.08),
                self._packets_since_diag,
                self._packet_sources_since_diag["vocal"],
                self._packet_sources_since_diag["spectral"],
                self._packet_sources_since_diag["kick"],
                self._packet_sources_since_diag["snare"],
                self._packet_sources_since_diag["onset"],
                self._packet_sources_since_diag["big"],
                level_loudness,
                level_presence,
                level_loudness / MUSICAL_USUAL_LOUDNESS,
                self._intensity_now,
                reward,
            )
            self._last_diag_ts = now
            self._packets_since_diag = 0
            for key in self._packet_sources_since_diag:
                self._packet_sources_since_diag[key] = 0

        return resolved


def resolved_differs(
    previous: SphereResolvedFrame,
    time_value: float,
    size_pulse: float,
    rotation_drive: float,
    rotation_phase: float,
    tracer_drive: float,
    tracer_phase: float,
    section_drives: tuple[float, ...],
    zone_lights: tuple[float, ...],
    incoming_drive: float,
    incoming_density: float,
    particle_cohorts: tuple[SphereParticleCohort, ...],
    parameters: FrozenFields,
    energy: VisualizerEnergyState,
    transient: VisualizerTransientState,
) -> bool:
    return (
        previous.authored_time != time_value
        or previous.size_pulse != size_pulse
        or previous.rotation_drive != rotation_drive
        or previous.rotation_phase != rotation_phase
        or previous.tracer_drive != tracer_drive
        or previous.tracer_phase != tracer_phase
        or previous.section_drives != section_drives
        or previous.zone_lights != zone_lights
        or previous.incoming_drive != incoming_drive
        or previous.incoming_density != incoming_density
        or previous.particle_cohorts != particle_cohorts
        or previous.parameters != parameters
        or previous.energy != energy
        or previous.transient != transient
    )


__all__ = [
    "SECTION_COUNT",
    "SphereFrameRuntime",
    "SphereResolvedFrame",
]
