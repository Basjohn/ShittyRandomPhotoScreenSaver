"""Display-only smoothing of a drawn radius, shared by Bubble and Extruded Bubble.

Two stages per bubble. A reversal deadband first: while the target keeps moving the way the drawn radius last moved it
is followed at once (a swell on a beat is never held back), and it may turn back only once the target has reversed by
more than the band, so frame-to-frame wobble never reaches the screen. Then a speed-aware low-pass (the One Euro
filter): heavy while the size barely changes, letting fast changes (beats, Play/Pause edges) through almost at once.

It replaced filters that bought calm with delay (operator, 30 Nov: "70ms lateness for zero judder though?"): Bubble's
error-proportional hero smoother (p90 onset lag 155-187 ms, about 11 % of quick rises lost) and Extruded Bubble's
exponential follower (p90 55-65 ms on rises, falls about twice as slow). Nothing here touches audio, physics or
contacts; an amount of 0 draws the target exactly.
"""
from __future__ import annotations

import math

# The low-pass sits at MIN_CUTOFF_HZ while the size is still (MAX_CUTOFF_HZ near an amount of 0) and opens by
# SPEED_BETA Hz per base radius a second of movement, the movement itself low-passed at SPEED_CUTOFF_HZ.
MIN_CUTOFF_HZ = 3.0
MAX_CUTOFF_HZ = 30.0
SPEED_BETA = 1.0
SPEED_CUTOFF_HZ = 8.0
# A reversal held inside the band settles once the target has stayed on one side of it for SETTLE_AFTER_S: the held
# radius then eases toward the target at SETTLE_HZ, so a pause or a sag smaller than the band still reaches its rest.
# Wobble changes side every frame and never starts it.
SETTLE_AFTER_S = 0.10
SETTLE_HZ = 1.0
# Extra Calm (optional, 0 = off): the band widens by the size of the target's recent reversals (``wobble_step``), up to
# the mode's own band again. Each raw reversal's step, counted at a WOBBLE_TICK_S tick (the Visualizer's 90 Hz) so the
# estimate does not depend on the frame rate, is followed at WOBBLE_RISE_HZ; between reversals it fades at
# WOBBLE_DECAY_HZ. Beats move one way for several ticks, so they barely feed it: a swell still arrives at once.
WOBBLE_TICK_S = 1.0 / 90.0
WOBBLE_RISE_HZ = 2.8
WOBBLE_DECAY_HZ = 0.7
# Decay (optional, 0 = off): after the filter, the drawn radius follows any rise of the filter's output at once and falls
# toward it with a time constant of up to DECAY_MAX_S (operator, 30 Nov: "Slowing decay or adding an option to control
# decay speed might also help"). A beat is never held back; the down-and-up churn between beats becomes a gentle sag.
DECAY_MAX_S = 0.35
# Soft Fall (optional, 0 = off; Extruded Bubble's large ones): the deadband holds a size until the music has clearly
# fallen and Decay then lets it go at its full speed: a small jerk, the larger the bubble is seen (operator, 27 Dec:
# "judders on the way down"). With it a fall gathers its speed over up to SOFT_FALL_MAX_S. The filter before it is the same,
# band and all: without the band every small tremor of the music came through and each swell ended in a corner.
SOFT_FALL_MAX_S = 0.24


def speed_alpha(dt: float) -> float:
    """The movement low-pass's blend for one tick of ``dt`` seconds (the same for every bubble of the tick)."""
    return 1.0 - math.exp(-dt * 2.0 * math.pi * SPEED_CUTOFF_HZ)


def wobble_step(wobble: float, previous: float, raw_direction: int, target: float, base: float, dt: float):
    """One tick of the wobble estimate for Extra Calm. ``wobble``: the estimate, base radii per 90 Hz tick;
    ``previous``: last tick's target; ``raw_direction``: the way the target last moved. Returns (wobble,
    raw_direction)."""
    move = target - previous
    direction = 1 if move > 0.0 else (-1 if move < 0.0 else raw_direction)
    if raw_direction != 0 and direction != raw_direction:
        size = abs(move) / base * (WOBBLE_TICK_S / dt)
        wobble += (size - wobble) * (1.0 - math.exp(-dt * 2.0 * math.pi * WOBBLE_RISE_HZ))
    else:
        wobble *= math.exp(-dt * 2.0 * math.pi * WOBBLE_DECAY_HZ)
    return wobble, direction


def calm_band(wobble: float, calm: float, gain: float, cap: float, band_ratio: float, amount: float) -> float:
    """The band Extra Calm adds, base radii: ``gain`` x ``calm`` (0..1) x the wobble, the wobble at most ``cap`` x the
    mode's band at this amount."""
    return gain * calm * min(wobble, cap * band_ratio * amount)


def decay_step(drawn: float, filtered: float, dt: float, decay: float) -> float:
    """The radius to draw after Decay (0..1): ``filtered`` (the filter's output) when it is at or above ``drawn``
    (last tick's drawn radius) or Decay is 0, else ``drawn`` falling toward it with a DECAY_MAX_S x ``decay`` time
    constant."""
    if decay <= 0.0 or drawn <= 0.0 or filtered >= drawn or dt <= 0.0:
        return filtered
    return drawn + (filtered - drawn) * (1.0 - math.exp(-dt / (DECAY_MAX_S * min(1.0, decay))))


def soft_fall(drawn: float, speed: float, filtered: float, dt: float, decay: float, soft: float) -> tuple[float, float]:
    """``decay_step`` with a fall that begins gently: (the radius to draw, how fast it falls now, a second). ``soft``: 0..1
    (> 0). A rise is drawn at once, as ever. It never falls faster than Decay alone: carried past that, the drawn size caught
    the filter's up, and from then on every small rise in a fall showed (audit, 27 Dec)."""
    if filtered >= drawn or dt <= 0.0:
        return filtered, 0.0
    wanted = (drawn - decay_step(drawn, filtered, dt, decay)) / dt
    if wanted > speed:
        speed += (wanted - speed) * (1.0 - math.exp(-dt / (SOFT_FALL_MAX_S * min(1.0, soft))))
    else:
        speed = wanted
    return drawn - speed * dt, speed


def step(shown: float, latch: float, direction: int, speed: float, hold: float, target: float, base: float,
         amount: float, dt: float, band_ratio: float, move_alpha: float, pace: float = 1.0, floor: float = 0.0,
         extra: float = 0.0):
    """One tick of the filter for one bubble.

    ``shown``: the radius drawn last tick (> 0); ``latch``/``direction``/``speed``/``hold``: the filter's state
    (``latch`` 0 starts it from ``shown``; ``hold``: signed seconds a held reversal has stayed on one side);
    ``target``: this tick's radius; ``base``: the bubble's nominal radius (the band and the speed are measured in it);
    ``amount``: the smoothing setting, 0..1 (> 0); ``band_ratio``: the mode's deadband at an amount of 1, in base
    radii; ``move_alpha``: ``speed_alpha(dt)``; ``pace``: > 1 settles slower, < 1 faster.
    Returns (shown, latch, direction, speed, hold, holding), ``holding`` 1.0 while a reversal is held in the band.
    """
    band = (band_ratio * amount + extra) * base
    if latch <= 0.0:
        latch = shown
    error = target - latch
    holding = 0.0
    if (direction >= 0 and error >= 0.0) or (direction <= 0 and error <= 0.0):
        latch = target
        if error > 0.0:
            direction = 1
        elif error < 0.0:
            direction = -1
    elif abs(error) > band:
        latch = target - math.copysign(band, error)
        direction = 1 if error > 0.0 else -1
    else:
        holding = 1.0
        side = 1.0 if error > 0.0 else -1.0
        hold = hold + side * dt if hold * side > 0.0 else side * dt
        if abs(hold) > SETTLE_AFTER_S:
            latch += error * (1.0 - math.exp(-dt * 2.0 * math.pi * SETTLE_HZ))
    if not holding:
        hold = 0.0
    speed += ((latch - shown) / (dt * base) - speed) * move_alpha
    cutoff = (MAX_CUTOFF_HZ + (MIN_CUTOFF_HZ - MAX_CUTOFF_HZ) * amount + SPEED_BETA * abs(speed)) / pace
    alpha = 1.0 - math.exp(-dt * 2.0 * math.pi * cutoff)
    return max(floor, shown + (latch - shown) * alpha), latch, direction, speed, hold, holding


__all__ = ["DECAY_MAX_S", "MAX_CUTOFF_HZ", "MIN_CUTOFF_HZ", "SETTLE_AFTER_S", "SETTLE_HZ", "SOFT_FALL_MAX_S", "SPEED_BETA",
           "SPEED_CUTOFF_HZ", "WOBBLE_DECAY_HZ", "WOBBLE_RISE_HZ", "WOBBLE_TICK_S", "calm_band", "decay_step", "soft_fall",
           "speed_alpha", "step", "wobble_step"]
