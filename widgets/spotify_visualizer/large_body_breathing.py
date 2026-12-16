"""How a large body breathes with the music: Extruded Bubble's large bubbles, and Waveform's Bead (operator, 16 Dec:
the Bead's breathing follows "the same musical data as EB's low latency smoothed breathing does").

``LargeBodyBreath`` is the one owner of the follower. It reads a mode's fixed-scale body lanes (bass, mid, treble; no
learned level) and follows how full the passage is, with a swell on every real change. ``reaction_scale`` turns that
into a size. ``BeadBreathing`` is both at the settings of Extruded Bubble's Preset 1 as the operator chose them, with
its display smoothing: a rise arrives at once, wobble never does, and a fall sags. """
from __future__ import annotations

import math

from widgets.spotify_visualizer import display_radius_filter

# (musical expansion, deepest rest) of a large body; see ``reaction_scale``.
LARGE_REACTION = (4.0, 0.13)
# Large held-body knee/span on the fixed-scale EB body feed (beat_engine.get_extruded_bubble_body_bands):
# about p25 and p95 of bass + .28 mid + .10 high pooled over four full songs (2026-10-24). A p10 knee held
# large bubbles open through nearly all music (p95/p05 ~1.8x vs accepted 2D's 2.6-9x); a p40 knee
# collapsed a quieter-captured song. The knee is a fixed real level, never learned from the track.
LARGE_HELD_KNEE = 0.55
LARGE_HELD_SPAN = 0.52
LARGE_HELD_SOFTNESS = 0.08
_MINIMUM_REACTION_RADIUS = .13
_QUIET_DEPTH_FULL = 0.5   # Breathing / Small Bubble Pulse quiet handle at which the class reaches its deepest rest


def soft_top(value: float, top: float = 1.0, knee: float = 0.8) -> float:
    """``value`` unchanged below ``knee`` x ``top``, then easing toward ``top`` without ever flattening on it."""
    start = knee * top
    if value <= start:
        return value
    room = top - start
    return start + room * (1.0 - math.exp(-(value - start) / room))


def _softplus(x: float) -> float:
    return x + math.log1p(math.exp(-x)) if x > 0.0 else math.log1p(math.exp(x))


def smooth_above(value: float, knee: float, softness: float) -> float:
    """``max(0, value - knee)`` with a softplus corner ``softness`` wide, exactly 0 at value 0."""
    return max(0.0, softness * (_softplus((value - knee) / softness) - _softplus(-knee / softness)))


def follow(current: float, target: float, dt: float, attack: float, release: float) -> float:
    tau = attack if target > current else release
    return target + (current - target) * math.exp(-dt / max(tau, 1e-4))


def body_level(bass: float, mid: float, high: float) -> tuple[float, float]:
    """(the bass-led sum a large body follows, the level that decides how quiet it is), from body lanes in 0..1."""
    return bass + 0.28 * mid + 0.10 * high, min(1.0, max(bass, 0.70 * mid + 0.35 * high))


def reaction_scale(pair: tuple[float, float], drive: float, expansion: float, deepest: float) -> float:
    """Authored strength spans contracted rest and musical expansion; zero disables both.

    Base radius is nominal size, not an uncontractable lower bound. A silent/held
    input converges to one size; no clock or independent oscillator creates pulses.
    """
    # Silence belongs to the quiet handle alone: a contraction depth, monotonic from the nominal size (0) to the
    # class's deepest rest (_QUIET_DEPTH_FULL, half way), eased (square root) so its low part still reads. It never
    # feeds expansion. The deepest rest sits half way, not at the end: the slider's handles cannot cross, so a rest
    # authored at the far end forced the loud handle (the crest) to its maximum with it.
    strength = max(0.0, min(1.0, pair[0] / _QUIET_DEPTH_FULL))
    rest = 1.0 - (1.0 - deepest) * math.sqrt(strength)
    # Keep the response shape separate from the resting radius: simply lifting
    # rest makes a larger share of the remaining motion quadratic, accelerating
    # the perceived release despite unchanged followers. Normalize the existing
    # .13-reference curve, then span the independently authored rest and crest.
    reference_rest_span = 1.0 - _MINIMUM_REACTION_RADIUS
    reference_span = reference_rest_span + expansion * pair[1]
    response = (reference_rest_span * drive + expansion * pair[1] * drive * drive) / reference_span
    return rest + (1.0 - rest + expansion * pair[1]) * response


class LargeBodyBreath:
    """The follower. Extruded Bubble's simulation reads its parts too: ``held`` (how full the passage is), ``sustain``
    (a passage held for seconds) and ``settling`` (the first tick after the source's own start ramp)."""

    def __init__(self) -> None:
        self.envelope = 0.0               # 0 at rest, toward 1 at the fullest swell
        self.sustain = 0.0
        self.held = 0.0
        self.settling = False
        self.reference = 0.0              # what the body has been lately, so a change stands out from it
        self._last: float | None = None
        self._ramping = False
        self._edge = 0.0

    def advance(self, dt: float, body_sum: float, intensity: float, sustained: float, playing: bool,
                ramping: bool) -> float:
        """One tick: ``body_level``'s two values, the mode's Sustained share, and whether the source is playing and
        still in its start ramp. Returns the envelope."""
        body = soft_top(body_sum)
        self.sustain = follow(self.sustain, max(0.0, min(1.0, (intensity - 0.35) / 0.5)), dt, 1.2, 2.0)
        # Clean body-delta authority opens each lane on actual phrase changes, not
        # a kick/snare tail that keeps the field inflated between attacks.
        # Activation may join music already playing: its first valid bands are NOT a new onset.
        # Separately, the engine's legitimate quadratic play-ramp arrives as many small rises;
        # treating each of those as a fresh transient makes a giant swell then a yank-down.
        # A genuinely sudden musical step still gets the original fast, full-size response.
        self.settling = settling = self._ramping and not ramping
        self._ramping = bool(playing and ramping)
        if playing and (self._last is None or ramping or settling):
            self.reference = body
        rising_step = max(0.0, body - (self._last if self._last is not None else body))
        abrupt_step = not (ramping or settling) and rising_step > max(0.05, 2.0 * dt)
        self._last = body if playing else None
        self.reference = follow(self.reference, body, dt, 0.45 if abrupt_step else 0.10, 0.25)
        change = max(0.0, body - self.reference)
        if abrupt_step:
            self._edge = max(self._edge, rising_step)
        self._edge = follow(self._edge, 0.0, dt, 0.01, 0.25)
        if ramping or settling:
            self._edge = 0.0
            change = 0.0
        else:
            # An edge can support the current positive body change, never
            # survive it: the old independent tail stayed hot through actual
            # falling bass/body and stacked consecutive rises into inflation.
            change = min(0.11, change) + min(self._edge, change)
        # Large bodies carry the phrase, not the beat: release over ~0.3 s inside
        # music like accepted 2D's large decay (2.85-3.85/s), so kick-rate body
        # changes no longer wobble them near the top. Silence settles over seconds.
        quiet = max(0.0, 1.0 - intensity / 0.10)
        release = 0.30 + 1.20 * quiet * quiet
        # Held body spans the passage, as accepted 2D's sustained knee does: softer
        # phrases (body below the knee) contract and full ones expand. The knee is
        # smooth (softplus), so steady quiet music still sits just above silence
        # without lifting louder levels. It reads the unsquashed body sum;
        # ``body``'s soft top compresses its upper half.
        self.held = held = soft_top(smooth_above(body_sum, LARGE_HELD_KNEE, LARGE_HELD_SOFTNESS) / LARGE_HELD_SPAN)
        # Phrase changes swell in proportion to how full the passage is: in a soft
        # passage a kick no longer refills the envelope (that pump kept p05 near
        # mid-size), while full passages crest further.
        self.envelope = follow(self.envelope,
            soft_top((0.45 + 0.55 * (self.sustain * sustained)) * held + 3.0 * change * (0.15 + 0.85 * held)),
            dt, 0.12, release)
        return self.envelope


class BeadBreathing:
    """Waveform's Bead breathing as Extruded Bubble's Preset 1 does (the operator's example): its Breathing, Sustained,
    Smoothing and Decay. ``place`` is where a breath stands, 0 at rest and 1 at its fullest, 0.5 near the nominal size:
    by ratio, as a size reads."""

    BREATHING, SUSTAINED, SMOOTHING, DECAY = (.3, .6), .6, .55, .8
    REVERSAL_BAND = .35       # Extruded Bubble's own, base radii at a Smoothing of 1

    def __init__(self) -> None:
        self._breath = LargeBodyBreath()
        self._rest, self._top = (reaction_scale(self.BREATHING, drive, *LARGE_REACTION) for drive in (0., 1.))
        self._shown = self._filtered = self._rest
        self._latch = self._speed = self._hold = 0.
        self._direction = 0

    def advance(self, dt: float, bands: tuple[float, float, float], playing: bool, ramping: bool) -> float:
        bands = tuple(max(0., min(1., float(v))) if playing else 0. for v in bands)
        drive = self._breath.advance(dt, *body_level(*bands), self.SUSTAINED, playing, ramping)
        if dt > 0.:
            step = min(.05, max(1. / 240., dt))
            (self._filtered, self._latch, self._direction, self._speed, self._hold, _held) = display_radius_filter.step(
                self._filtered, self._latch, self._direction, self._speed, self._hold,
                reaction_scale(self.BREATHING, drive, *LARGE_REACTION), 1., self.SMOOTHING, step, self.REVERSAL_BAND,
                display_radius_filter.speed_alpha(step), 1., 1e-6)
            self._shown = display_radius_filter.decay_step(self._shown, self._filtered, step, self.DECAY)
        return max(0., min(1., math.log(self._shown / self._rest) / math.log(self._top / self._rest)))


__all__ = ["BeadBreathing", "LARGE_REACTION", "LargeBodyBreath", "body_level", "follow", "reaction_scale",
           "smooth_above", "soft_top"]
