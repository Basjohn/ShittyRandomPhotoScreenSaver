"""Activation-fenced authored state for the Voxel Sphere mode.

Sphere is deliberately isolated from the accepted visualizers.  This runtime owns
only Sphere's logical envelopes and consumes immutable/public audio seams; it does
not add a timer, poller, worker, alternate audio capture owner, or shared visualizer
reactivity rule.

The response hierarchy is intentionally split by timescale:

* detached cube fragmentation is a *punch* reward in small zones (``sphere_zones``). The
  analysis spectrum (temporally unsmoothed, pre-shape, pre-AGC) is read as five lanes by
  frequency, half of the shell the voice's; each lane finds its own onsets (a rise over its own
  last tenth of a second, ``_spectral_onset``), answers in the frame the rise is heard, and moves
  the next of its own places. A typed kick, snare or vocal swell belongs to its lane. No lane can
  delay, outrank or silence another, so a bass line never takes the voice's turn. Crest and
  sustained level author nothing;
* singing is a phrase, not a punch (``_hear_voice``): an onset of the voice opens one, and while it lasts
  a pair of places on opposite sides rises and falls with the voice itself, easing off under a
  held note; the next phrase has the next pair. The singing spreads from there pair after pair over the
  voice's other places, a pair that has been out long goes home and rests, and louder music around the
  voice makes them all reach further;
* only a truly big moment (``_BIG_*``: several lanes struck hard at once, very loud, rarely) moves
  a whole side of the shell;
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
from widgets.spotify_visualizer.sphere_zones import (
    AIR, LANES, LANE_ZONES, LOW, SNAP, VOICE, VOICE_LANES, VOWEL, ZONE_COUNT, ZONE_LANES, alignment_row,
    lane_bands,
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
# Ingress dominance is visual state, not a new audio authority.  The stable
# 46% population never changes identity; only the 24% dominant fringe crosses
# between corners over this short presentation interval.
_SPHERE_INCOMING_DOMINANCE_BLEND_S = 0.11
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
_TRACER_ATTACK_S = 0.045
_TRACER_RELEASE_S = 0.34
_TRACER_EVENT_DEBOUNCE_S = 0.090
_TRACER_TARGET_STEP_MIN = 0.28
_TRACER_TARGET_STEP_MAX = 0.44
_TRACER_MAX_BACKLOG = 1.05
_TRACER_PHASE_SPEED_MIN = 0.38
_TRACER_PHASE_SPEED_MAX = 0.78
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

# The lanes' onsets (``sphere_zones.LANES``: low, voice, vowel, snap, air). A lane's level is the mean of
# its bands on the fixed analysis scale (about 0..5, recorded music); its rise is that level over the
# lane's own follower. An onset is a rise past _LANE_RISE, full size at _LANE_FULL times that; a softer
# passage asks for less (down to _LANE_QUIET_SHARE of it, by the loudness now, never by the track).
# The sizes come from the nine recordings: a lane fires on its real attacks, not on its flicker.
_LANE_RISE = (0.60, 0.50, 0.34, 0.30, 0.17)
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
_LANE_GAP_S = (0.16, 0.13, 0.11, 0.18, 0.18)
_LANE_QUIET_GAP_S = (0.90, 0.45, 0.45, 0.90, 0.90)
# The most a place rises in one frame: a hit is up in a few pictures and never starts with a jolt, nor can a late
# frame throw it.
_ZONE_STEP = 0.13
# How fast a place eases home, and how much sooner while the music falls away: the rate grows by this much per unit of
# loudness below its own last moment.
_LANE_RELEASE_S = (0.24, 0.20, 0.09, 0.18, 0.14)
_HOME_SOONER = 0.3
# Singing: the vowel lane's level (it follows the recordings' own 300-3400 Hz band at r +0.60..+0.96, bass
# loud or not) from where it is heard to where it is full, on the fixed analysis scale; how it is eased;
# how a held note eases off after the voice's last onset; the travel it may take.
_SUNG_LEVEL = (1.2, 2.3)
# The voice is as loud as its music, so that scale shrinks and grows with the loudness, between these shares: loud
# singing still rises and falls instead of standing at its full size.
_SUNG_LEAST = 0.70
_SUNG_MOST = 0.9
_SUNG_RISE_S = 0.012
_SUNG_FALL_S = 0.02
_SUNG_HOLD_S = 1.4
_SUNG_PASSAGE_POWER = 1.5
_SUNG_SHARE = 0.75
# Loud music sets the voice's peaks further apart from its dips (a quieter passage needs all of a soft voice): the
# power its level is raised to, (loudness, power) at both ends of a line.
_SUNG_POWER = ((6.5, 1.0), (9.0, 2.8))
# Under the leading pair the voice's places sing too, pair after pair (``_spread_voice``): this share of the voice, to
# this power, so they move with its peaks and not with its murmur.
_CHOIR_SHARE = 1.2
_CHOIR_POWER = 1.8
# A pair rises this fast (drive per second) once the pair before it stands _CHOIR_LAG above it, and creeps until then:
# the singing is seen to travel, and never lifts all eight places in one moment.
_CHOIR_RISE_PER_S = 2.7
_CHOIR_LAG = 0.15
_CHOIR_CREEP_PER_S = 0.3
# The leading pair falls with the voice; the pairs behind it ease off over this long, so a gap between two syllables
# does not drop them.
_CHOIR_FALL_S = 0.08
# A pair out this long goes home and rests; it is home once its own places stand below _PAIR_OUT.
_PAIR_LONGEST_S = 1.2
_PAIR_OUT = 0.28
# Each phrase's swell eases with its own age, so singing without a rest never holds the places out.
_CHOIR_HOLD_S = 8.5
# How high the swell stands in music this loud (its soft top would hide it): (loudness, share) at both ends of a line.
# The line is shallow on purpose: steep, the swell follows the loudness and not the voice (dontyouseemetrying, whose
# loudness does not go with its singing).
_CHOIR_LEVEL = ((5.6, 0.18), (11.0, 1.1))
# The places that do not sing breathe a little with a crest: this much drive per unit of loudness above its own last
# moment (an average over _BREATH_S), at most _BREATH_MOST, and as slowly as a swell.
_BREATH_S = 0.5
_BREATH_SHARE = 0.015
_BREATH_MOST = 0.12
_BREATH_RISE_PER_S = 0.12
_BREATH_FALL_S = 0.30
# An onset of the voice stands on this share of the swell, so it still shows in full singing.
_CHOIR_UNDER = 0.5
# Singing eases towards this height and never reaches it, so the loudest still has somewhere to go.
_VOICE_KNEE = 0.50
_VOICE_TOP = 0.86
# Louder music around the voice makes its places reach further: (loudness, reach) at both ends of a straight line.
_VOICE_REACH = ((6.0, 0.60), (13.0, 1.9))
# A phrase ends after this long without voice; an unbroken one hands over to the next pair after this long, or once
# its pair has been out for the longest a pair may.
_PHRASE_REST_S = 0.28
_PHRASE_LONGEST_S = 2.5
_PHRASE_PLACES = 2
_CHOIR_PAIRS = len(LANE_ZONES[VOWEL]) // _PHRASE_PLACES
# A place counts as moving above this drive, and is clear of it where their directions align less than this.
_PLACE_BUSY = 0.10
_PLACE_CLEAR = 0.30
# A lane's own share of the travel: the voice leads, the bass is kept but never the largest.
_LANE_SHARE = (0.90, 1.0, 0.95, 0.86, 0.72)
# A hit that sounds in every lane moves the place of the lane it is strongest in: another lane keeps none
# of its onset where its rise (each in its own threshold) is this share of the strongest one's or less,
# easing to all of it at the strongest. The voice yields far less than the rest, so nothing drowns it.
_LANE_YIELD = (0.50, 0.25, 0.10, 0.50, 0.50)
# Of the lanes that strike within this long of one another the voice's and then the strongest keep their size, this
# many in all, and the voice alone when it strikes at least _CROWD_VOICE_LEADS as hard as the strongest (a bass hit
# that only leaks into the voice's bands keeps its own place); the rest answer at this share, so a full band moves its
# few places and not a third of the shell, and the voice has the room.
_CROWD_WINDOW_S = 0.09
_CROWD_LANES = 2
_CROWD_WITH_VOICE = 1
_CROWD_VOICE_LEADS = 0.25
_CROWD_SHARE = 0.10
# An onset's size at the threshold and how it grows to full: a slight one barely stirs its place.
_LANE_LEAST = 0.12
_LANE_GROWTH = 0.75
# A zone's travel is its amplitude up to _ZONE_KNEE, then eases toward _ZONE_TOP: loud music keeps its
# differences and nothing reaches the end of its travel.
_ZONE_KNEE = 0.55
_ZONE_TOP = 0.86
# The rare whole-side moment: this many lanes struck this hard within the window, this loud, this far
# apart; its reach over the shell and its share of the travel.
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
_FULLNESS_MIN_SPAN = 0.10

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
    incoming_drive: float
    incoming_density: float
    incoming_section: int
    incoming_previous_section: int
    incoming_blend: float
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
    if not math.isfinite(number):
        return 0.0
    return max(0.0, min(1.0, number))


def _bounded_nonnegative(value: object, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return max(0.0, min(float(maximum), number))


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
    less than its share ``kept``.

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


def _between(ends: tuple[tuple[float, float], tuple[float, float]], loudness: float) -> float:
    """The value at ``loudness`` on the straight line between two (loudness, value) ends, held past them."""
    (quiet, least), (loud, most) = ends
    return least + (most - least) * _clamp01((loudness - quiet) / (loud - quiet))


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
    """One lane of the spectrum: its follower, its current attack and its place in the walk over its zones."""

    level: float = 0.0
    follower: float = 0.0
    armed: bool = True
    started: float = -1.0e9
    strength: float = 0.0
    step: int = -1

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
        self._incoming_section = 0
        self._incoming_previous_section = 0
        self._incoming_blend = 1.0
        self._incoming_sequence = 0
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
        self._choir = [0.0] * _CHOIR_PAIRS
        self._pair_home = [-1.0e9] * _CHOIR_PAIRS
        self._recent = 0.0
        self._breath = 0.0
        self._phrase = -1
        self._phrase_open = False
        self._phrase_started = -1.0e9
        self._phrase_heard = -1.0e9
        self._tracer_target_phase = 0.0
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
            0.0,
            1.0,
            0,
            0,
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
        """Offer ``lane`` an onset of ``strength``: a new one steps to the lane's next place, the same attack
        still rising (``_LANE_ATTACK_S``) only grows. True when it is a new one."""
        state = self._lanes[lane]
        age = now - state.started
        if age < gap:
            if age <= _LANE_ATTACK_S:
                state.strength = max(state.strength, strength)
            return False
        if lane != VOWEL:
            state.step = self._free_step(lane, now=now)
        state.started = now
        state.strength = strength
        return True

    def _free_step(self, lane: int, *, now: float) -> int:
        """The lane's next place: the first of its walk that nothing moving now touches, or the clearest one, so
        sounds that strike together move places apart instead of merging into one large one."""
        moving = [(zone, light) for zone, light in enumerate(self._section_targets) if light > _PLACE_BUSY]
        moving += [(self._lane_place(other), 1.0) for other, state in enumerate(self._lanes)
                   if other not in (lane, VOWEL) and now - state.started <= _LANE_ATTACK_S]
        if self._phrase_open:
            moving += [(zone, 1.0) for zone in self._phrase_places()]
        zones, step = LANE_ZONES[lane], self._lanes[lane].step
        best, least = step, math.inf
        for ahead in range(1, len(zones) + 1):
            candidate = (step + ahead) % len(zones)
            reach = alignment_row(zones[candidate])
            crowd = max((light * max(0.0, reach[zone] - _PLACE_CLEAR) for zone, light in moving), default=0.0)
            if crowd < least:
                best, least = candidate, crowd
                if crowd <= 0.0:
                    break
        return best

    def _lane_place(self, lane: int) -> int:
        """The zone of ``lane``'s latest onset."""
        return LANE_ZONES[lane][max(0, self._lanes[lane].step)]

    def _phrase_places(self) -> tuple[int, ...]:
        """The zones the current phrase sings from."""
        zones = LANE_ZONES[VOWEL]
        start = max(0, self._phrase) * _PHRASE_PLACES % len(zones)
        return tuple(zones[(start + place) % len(zones)] for place in range(_PHRASE_PLACES))

    def _hear_voice(self, *, now: float, dt: float, loudness: float, response: float, weight: float) -> float:
        """The leading pair's drive this frame, 0..1 (and the choir's and the breath's), keeping the phrase: an
        onset of the voice opens one (level alone never does), a rest or a long run ends it, a held note eases off.
        Singing never stands taller than the passage it is heard in, so a quiet one stays calmer than a loud one.
        ``response`` is the Vocal Response, ``weight`` the music's (0: too quiet to move anything, or below the
        authored floor; the swell and the breath then go home, and rise again from there)."""
        scale = max(_SUNG_LEAST, min(_SUNG_MOST, loudness / MUSICAL_USUAL_LOUDNESS))
        low, full = (edge * scale for edge in _SUNG_LEVEL)
        level = min(_clamp01((self._lanes[VOWEL].level - low) / (full - low)),
                    _clamp01(loudness / MUSICAL_USUAL_LOUDNESS) ** _SUNG_PASSAGE_POWER)
        self._sung = _ema(self._sung, level, dt, _SUNG_RISE_S if level > self._sung else _SUNG_FALL_S)
        onset = max(self._lanes[lane].started for lane in VOICE_LANES)
        if level > 0.04:
            self._phrase_heard = now
        elif now - self._phrase_heard > _PHRASE_REST_S:
            self._phrase_open = False
        out = now - self._pair_home[self._leading_pair()]
        if onset == now and (not self._phrase_open or now - self._phrase_started > _PHRASE_LONGEST_S
                             or out > _PAIR_LONGEST_S):
            self._phrase += 1
            self._phrase_open = True
            self._phrase_started = self._phrase_heard = now
        lead = 0.0
        if self._phrase_open:
            lead = (self._sung ** _between(_SUNG_POWER, loudness) * math.exp(-max(0.0, now - onset) / _SUNG_HOLD_S)
                    * _between(_VOICE_REACH, loudness) * response * weight)
        self._recent = _ema(self._recent, loudness, dt, _BREATH_S)
        breath = min(_BREATH_MOST, max(0.0, loudness - self._recent) * _BREATH_SHARE) if weight > 0.0 else 0.0
        self._breath = (min(breath, self._breath + _BREATH_RISE_PER_S * dt) if breath > self._breath
                        else _ema(self._breath, breath, dt, _BREATH_FALL_S))
        tired = math.exp(-max(0.0, now - self._phrase_started) / _CHOIR_HOLD_S)
        swell = _voice_ease(lead * _CHOIR_SHARE) ** _CHOIR_POWER * tired * _between(_CHOIR_LEVEL, loudness)
        self._spread_voice(swell, now=now, dt=dt)
        return _voice_ease(lead * _SUNG_SHARE)

    def _leading_pair(self) -> int:
        return max(0, self._phrase) % _CHOIR_PAIRS

    def _spread_voice(self, swell: float, *, now: float, dt: float) -> None:
        """The singing travels from the leading pair to the next, and the next: each pair rises at its full pace once
        the one before it stands clearly above it, and eases off after the voice. A pair that has been out for
        ``_PAIR_LONGEST_S`` is sent home and may rise again once its places have come home; the spread passes it by."""
        before = math.inf
        for behind in range(_CHOIR_PAIRS):
            pair = (self._leading_pair() + behind) % _CHOIR_PAIRS
            place = pair * _PHRASE_PLACES
            if max(self._section_drives[zone] for zone in LANE_ZONES[VOWEL][place:place + _PHRASE_PLACES]) < _PAIR_OUT:
                self._pair_home[pair] = now
            resting = now - self._pair_home[pair] >= _PAIR_LONGEST_S
            high = 0.0 if resting else swell
            stood = self._choir[pair]
            if high >= stood:
                rate = _CHOIR_RISE_PER_S if before >= min(swell, stood + _CHOIR_LAG) else _CHOIR_CREEP_PER_S
                stood = min(high, stood + rate * dt)
            else:
                stood = _ema(stood, high, dt, _CHOIR_FALL_S) if behind else high
            self._choir[pair] = stood
            if high:
                before = stood

    def _light(self, zone: int, amplitude: float) -> None:
        if amplitude >= _PACKET_MIN_AMPLITUDE:
            self._section_targets[zone] = max(self._section_targets[zone], _soft_top(amplitude))

    def _move_lanes(self, *, now: float, reward: float, sung: float, vocal_response: float) -> None:
        """This frame's places: each pair of the voice's stands at least at its own swell, the phrase's leading pair at
        the voice itself (``sung``), and every lane whose attack is under way holds its place at what the attack has
        earned. Of the lanes that struck together the voice's and the strongest other one keep their size
        (``_CROWD_LANES``), or the voice alone when it truly strikes with them (``_CROWD_WITH_VOICE``); the rest
        answer at ``_CROWD_SHARE`` of it."""
        for place, zone in enumerate(LANE_ZONES[VOWEL]):
            self._light(zone, self._choir[place // _PHRASE_PLACES])
        for zone in self._phrase_places():
            self._light(zone, sung)
        struck = sorted((lane for lane, state in enumerate(self._lanes) if now - state.started <= _CROWD_WINDOW_S),
                        key=lambda lane: (lane not in VOICE_LANES, -self._lanes[lane].strength))
        under = self._choir[self._leading_pair()] * _CHOIR_UNDER
        strongest = max((self._lanes[lane].strength for lane in struck), default=0.0)
        led = bool(struck) and struck[0] in VOICE_LANES and (
            self._lanes[struck[0]].strength >= _CROWD_VOICE_LEADS * strongest)
        kept = _CROWD_WITH_VOICE if led else _CROWD_LANES
        for rank, lane in enumerate(struck):
            state = self._lanes[lane]
            if now - state.started > _LANE_ATTACK_S or state.strength <= 0.0:
                continue
            amplitude = state.strength * _LANE_SHARE[lane] * reward
            if rank >= kept:
                amplitude *= _CROWD_SHARE
            if lane in VOICE_LANES:
                amplitude *= vocal_response
            for zone in self._phrase_places() if lane == VOWEL else (self._lane_place(lane),):
                self._light(zone, amplitude + (under if lane == VOWEL else 0.0))

    def _big_moment(self, *, now: float, loudness: float, reward: float) -> bool:
        """The rare moment that moves a whole side: ``_BIG_LANES`` lanes struck hard together in very loud music."""
        struck = [state for state in self._lanes
                  if now - state.started <= _BIG_WINDOW_S and state.strength >= _BIG_STRENGTH]
        if len(struck) < _BIG_LANES or loudness < _BIG_LOUDNESS or now - self._last_big_ts < _BIG_GAP_S:
            return False
        self._last_big_ts = now
        for zone, near in enumerate(alignment_row(self._lane_place(LOW))):
            self._light(zone, _BIG_SHARE * reward * max(0.0, near))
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

        # The cohort belongs to the zone its sound struck: most of its voxels come home
        # there, a few from everywhere else (``sphere_zones.FLOW_*``). The quarter walk
        # below only feeds the frame's aggregate fields; no shader draws from them.
        next_section = (self._incoming_section + 1 + (self._incoming_sequence & 1)) % 4
        self._incoming_sequence = (self._incoming_sequence + 1) % 4
        if next_section != self._incoming_section:
            self._incoming_previous_section = self._incoming_section
            self._incoming_section = next_section
            self._incoming_blend = 0.0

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
            return 0.0
        ease = _LANE_QUIET_SHARE + (1.0 - _LANE_QUIET_SHARE) * _clamp01(loudness / MUSICAL_USUAL_LOUDNESS)
        rises = []
        for state, (first, stop) in zip(self._lanes, lane_bands(len(spectrum), fft_bins)):
            state.level = sum(spectrum[first:stop]) / (stop - first) if stop > first else 0.0
            if not self._lanes_primed:
                state.follower = state.level
            rises.append(state.level - state.follower)
        self._lanes_primed = True
        for lane in VOICE_LANES:
            rises[lane] -= _LANE_BLEED * max(0.0, rises[LOW]) * _LANE_RISE[lane] / _LANE_RISE[LOW]
        shares = [rise / (least * ease) for rise, least in zip(rises, _LANE_RISE)]
        dominant = max(shares)
        strongest = 0.0
        for lane, state in enumerate(self._lanes):
            share = shares[lane]
            if share >= 1.0:
                grown = _clamp01((share - 1.0) / (_LANE_FULL - 1.0)) ** _LANE_GROWTH
                strength = (_LANE_LEAST + (1.0 - _LANE_LEAST) * grown) * _smooth_gate(
                    share / dominant, _LANE_YIELD[lane], 1.0)
                if state.armed:
                    if self._lane_onset(lane, now=now, strength=strength, gap=_ramp_interval(
                            _LANE_QUIET_GAP_S[lane], _LANE_GAP_S[lane], intensity)):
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
        step = _TRACER_TARGET_STEP_MIN + (
            _TRACER_TARGET_STEP_MAX - _TRACER_TARGET_STEP_MIN
        ) * value
        remaining = max(0.0, self._tracer_target_phase - self._tracer_phase)
        queued = min(_TRACER_MAX_BACKLOG, remaining + step)
        self._tracer_target_phase = self._tracer_phase + queued
        # The tracer's light follows what the step earned (it used to start at 0.72 whatever the
        # music, and with steps every ~0.3 s sat pinned near 1).
        self._tracer_impulse = max(self._tracer_impulse, 0.30 + 0.70 * value)
        self._last_tracer_event_ts = now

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
    ) -> SphereResolvedFrame | None:
        """``musical_level`` is the transient bus's (loudness, presence) for this frame
        (``BeatEngine.get_musical_level``), ``musical_intensity`` how loud the passage is on the
        fixed scale (``BeatEngine.get_musical_intensity``), ``analysis_fft_bins`` the block the
        spectrum was analysed over (``BeatEngine.get_analysis_fft_bins``; 0: the reference block)."""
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
            self._section_velocities = [0.0] * SECTION_COUNT
            self._incoming_drive = 0.0
            self._incoming_density = 1.0
            self._incoming_gate_open = False
            self._incoming_section = 0
            self._incoming_previous_section = 0
            self._incoming_blend = 1.0
            self._incoming_sequence = 0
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
            self._sung = self._breath = 0.0
            self._choir = [0.0] * _CHOIR_PAIRS
            self._pair_home = [now] * _CHOIR_PAIRS
            self._recent = _bounded_nonnegative(musical_level[0], 1.0e6) if active else 0.0
            self._phrase = -1
            self._phrase_open = False
            self._phrase_started = -1.0e9
            self._phrase_heard = -1.0e9
            self._tracer_target_phase = 0.0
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
            for lane, zones in enumerate(LANE_ZONES):
                kept = math.exp(-dt * sooner / _LANE_RELEASE_S[lane])
                for zone in zones:
                    eased = self._section_targets[zone] * kept
                    self._section_targets[zone] = 0.0 if eased < 1.0e-5 else eased
            if self._incoming_blend < 1.0:
                self._incoming_blend = min(
                    1.0,
                    self._incoming_blend + dt / _SPHERE_INCOMING_DOMINANCE_BLEND_S,
                )

        if not active:
            self._bass_fast = self._bass_slow = 0.0
            self._vocal_fast = self._vocal_slow = 0.0
            self._shape_slow = [0.5, 0.5]
            self._transient_slow = [0.0, 0.0, 0.0]
            self._prev_spectrum = ()
            self._lanes_primed = False
            for state in self._lanes:
                state.restart()
            self._sung = self._recent = self._breath = 0.0
            self._choir = [0.0] * _CHOIR_PAIRS
            self._pair_home = [now] * _CHOIR_PAIRS
            self._phrase_open = False
            self._flux_mean = 0.0
            self._flux_dev = 0.0
            self._tracer_impulse = 0.0
            self._tracer_target_phase = self._tracer_phase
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
                self._recent = level_loudness           # music that resumes is no crest to breathe with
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

            vocal_response = max(0.0, min(1.35, float(parameters["sphere_vocal_response"])))
            # A typed event is its lane's onset, heard by the shared classifier: it joins the attack the
            # spectrum already found or starts one. No lane waits for another.
            typed = []
            if vocal_response > 0.0 and vocal_event_strength >= _TYPED_VOCAL_MIN_STRENGTH:
                voice_lane = max(VOICE_LANES, key=lambda lane: self._lanes[lane].started)
                typed.append((voice_lane, "vocal", 0.46 + 0.54 * math.sqrt(vocal_event_strength)))
            if kick_event_strength >= _TYPED_KICK_MIN_STRENGTH:
                typed.append((LOW, "kick", 0.55 + 0.45 * math.sqrt(kick_event_strength)))
            if snare_event_strength >= _TYPED_SNARE_MIN_STRENGTH:
                typed.append((SNAP, "snare", 0.46 + 0.54 * math.sqrt(snare_event_strength)))
            if onset_strength >= _ONSET_MIN_STRENGTH:
                kind = str(transient.onset_type)
                typed.append((LOW if kind in ("kick", "bass") else SNAP if kind == "snare" else VOICE,
                              "onset", 0.46 + 0.46 * math.sqrt(onset_strength)))
            sources = ["spectral"] if spectral_onset_strength > 0.0 else []
            for lane, source, strength in typed:
                fresh = self._lane_onset(lane, now=now, strength=strength, gap=_ramp_interval(
                    _LANE_QUIET_GAP_S[lane], _LANE_GAP_S[lane], intensity))
                if fresh:
                    sources.append(source)

            # Authored acoustic floors are post-qualification admission gates. Below the fragments' own nothing of
            # theirs moves: neither a hit nor the singing nor the breath.
            fragment_energy_floor = _clamp01(float(parameters.get("sphere_fragment_energy_floor", 0.0)))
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
            density_enabled = bool(parameters["sphere_incoming_density_response_enabled"])
            velocity_enabled = bool(parameters["sphere_incoming_transient_velocity_enabled"])
            outtake_enabled = bool(parameters["sphere_particle_outtake_enabled"])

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
            incoming_candidates: list[tuple[float, str, int, float, float]] = []
            for source, lane, event, least, priority, (floor, span) in (
                    ("vocal", VOWEL, vocal_event_strength,
                     _INCOMING_VOCAL_MIN, 1.0, (0.34, 0.46)),
                    ("kick", LOW, kick_event_strength, _INCOMING_KICK_MIN, 0.12, (0.38, 0.42)),
                    ("snare", SNAP, snare_event_strength, _INCOMING_SNARE_MIN, 0.10, (0.30, 0.38)),
                    ("onset", AIR, onset_strength, _INCOMING_ONSET_MIN, 0.06, (0.26, 0.38))):
                if event >= least:
                    zone = self._phrase_places()[0] if lane == VOWEL else self._lane_place(lane)
                    incoming_candidates.append((event + priority, source, zone,
                                                floor + span * math.sqrt(event), event))
            particle_energy_floor = _clamp01(float(parameters.get(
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
            tracer_enabled = bool(parameters["sphere_light_tracer_enabled"])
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
            self._size_pulse = body_top(parameters["sphere_size_response"]) * relative_fullness

            tracer_enabled = active and bool(parameters["sphere_light_tracer_enabled"])
            if not tracer_enabled:
                self._tracer_impulse = 0.0
                self._tracer_target_phase = self._tracer_phase
                tracer_target = 0.0
            else:
                remaining = max(0.0, self._tracer_target_phase - self._tracer_phase)
                moving = remaining > _TRACER_SETTLE_EPS
                if moving:
                    backlog = _clamp01(remaining / _TRACER_MAX_BACKLOG)
                    phase_speed = (_TRACER_PHASE_SPEED_MIN + (
                        _TRACER_PHASE_SPEED_MAX - _TRACER_PHASE_SPEED_MIN
                    ) * backlog) * (0.5 + 0.5 * self._intensity_now)
                    self._tracer_phase += min(remaining, phase_speed * dt)
                    tracer_target = max(0.30 + 0.42 * self._intensity_now, self._tracer_impulse)
                else:
                    self._tracer_phase = self._tracer_target_phase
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

            base_rotation_speed = max(0.0, min(0.5, float(parameters["sphere_base_rotation_speed"])))
            velocity_reaction = max(0.0, min(2.0, float(parameters["sphere_rotation_speed"])))
            rotation_velocity = base_rotation_speed + velocity_reaction * self._rotation_drive
            self._rotation_phase += rotation_velocity * dt
        else:
            base_rotation_speed = max(0.0, min(0.5, float(parameters["sphere_base_rotation_speed"])))
            velocity_reaction = max(0.0, min(2.0, float(parameters["sphere_rotation_speed"])))
            rotation_velocity = base_rotation_speed + velocity_reaction * self._rotation_drive

        targets = self._section_targets
        if active and self._breath > 0.0:
            breath = self._breath
            targets = [target if lane == VOWEL else target + breath * (1.0 - target)
                       for target, lane in zip(targets, ZONE_LANES)]
        # Audio packets always update ``_section_targets`` immediately.  The
        # optional visual interpolation changes only rendered geometry continuity;
        # it never delays/filters onset detection or lowers authored packet strength.
        interpolate_fragments = bool(parameters["sphere_fragment_interpolation_enabled"])
        if interpolate_fragments and dt > 0.0:
            _critical_damp(self._section_drives, self._section_velocities, targets, dt,
                           _FRAGMENT_VISUAL_SMOOTH_TIME_S, _ZONE_STEP, math.exp(-dt / _ZONE_HOME_S))
        else:
            self._section_drives = list(targets)
            self._section_velocities = [0.0] * SECTION_COUNT

        authored_time = max(0.0, now - self._started_at)
        section_tuple = tuple(self._section_drives)
        particle_cohorts = self._particle_cohort_snapshot()
        resolved = SphereResolvedFrame(
            authored_time,
            self._size_pulse,
            self._rotation_drive,
            self._rotation_phase,
            self._tracer_drive,
            self._tracer_phase,
            section_tuple,
            self._incoming_drive,
            self._incoming_density,
            self._incoming_section,
            self._incoming_previous_section,
            self._incoming_blend,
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
                self._incoming_drive,
                self._incoming_density,
                self._incoming_section,
                self._incoming_previous_section,
                self._incoming_blend,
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
                "events=%.3f/%.3f/%.3f onset=%.3f loudness=%.3f floor=%.3f peak=%.3f sustained=%.3f relative=%.3f stage=%.3f body=%.3f tracer=%.3f tracer_phase=%.3f tracer_target=%.3f tracer_remaining=%.3f rotation=%.3f target=%.3f velocity=%.4f phase=%.3f intake=%.3f gate=%s density=%.3f impact=%.3f motion=%.3f cohorts=%d in/out=%d/%d progress=%.3f-%.3f cohort_v=%.3f-%.3f incoming=%.3f/%d<-%d@%.2f section_target=%.3f section_visual=%.3f active_sections=%d packets=%d packet_src=%d/%d/%d/%d/%d/%d "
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
                self._tracer_target_phase,
                max(0.0, self._tracer_target_phase - self._tracer_phase),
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
                self._incoming_section,
                self._incoming_previous_section,
                self._incoming_blend,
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
    incoming_drive: float,
    incoming_density: float,
    incoming_section: int,
    incoming_previous_section: int,
    incoming_blend: float,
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
        or previous.incoming_drive != incoming_drive
        or previous.incoming_density != incoming_density
        or previous.incoming_section != incoming_section
        or previous.incoming_previous_section != incoming_previous_section
        or previous.incoming_blend != incoming_blend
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
