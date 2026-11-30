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


def speed_alpha(dt: float) -> float:
    """The movement low-pass's blend for one tick of ``dt`` seconds (the same for every bubble of the tick)."""
    return 1.0 - math.exp(-dt * 2.0 * math.pi * SPEED_CUTOFF_HZ)


def step(shown: float, latch: float, direction: int, speed: float, hold: float, target: float, base: float,
         amount: float, dt: float, band_ratio: float, move_alpha: float, pace: float = 1.0, floor: float = 0.0):
    """One tick of the filter for one bubble.

    ``shown``: the radius drawn last tick (> 0); ``latch``/``direction``/``speed``/``hold``: the filter's state
    (``latch`` 0 starts it from ``shown``; ``hold``: signed seconds a held reversal has stayed on one side);
    ``target``: this tick's radius; ``base``: the bubble's nominal radius (the band and the speed are measured in it);
    ``amount``: the smoothing setting, 0..1 (> 0); ``band_ratio``: the mode's deadband at an amount of 1, in base
    radii; ``move_alpha``: ``speed_alpha(dt)``; ``pace``: > 1 settles slower, < 1 faster.
    Returns (shown, latch, direction, speed, hold, holding), ``holding`` 1.0 while a reversal is held in the band.
    """
    band = band_ratio * amount * base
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


__all__ = ["MAX_CUTOFF_HZ", "MIN_CUTOFF_HZ", "SETTLE_AFTER_S", "SETTLE_HZ", "SPEED_BETA", "SPEED_CUTOFF_HZ",
           "speed_alpha", "step"]
