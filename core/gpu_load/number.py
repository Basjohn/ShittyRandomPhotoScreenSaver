"""The load at full clock: how much of what a graphics card can do is being done. No library, no state.

The busy % every tool shows counts time, and a card with little to do lowers its clock until that time is long: the same
picture reads 40 % at 825 MHz and 12 % at 2775. So busy time is weighed with the clock it was counted at:

    load = busy % x clock / the clock the card runs at when nothing holds it

That last clock is not the highest one the driver names. An RTX 4090 names 3135 MHz and runs a full load at 2775, and
would never read over 88. The driver also says why the clock is what it is, and that settles it (some 4,130 readings of
25 and 26 Dec 2026, from 210 to 2775 MHz):

* held for lack of work (every reading from 210 to 2595 MHz): the clock would rise with work, so it is weighed;
* not held, or held by a power or heat limit: this is what the card can run at now, so busy time is the load as it is.
  Busy all the time reads 100.

A clock nothing held is remembered by the reader and is the measure from then on (``seen_unheld_mhz``), once it was seen
at two readings in a row and is no mere fraction of the named one: a card that is just speeding up is not held either.
Until then the named one stands in, which reads low by the same share each time (an eighth on that card).
"""
from __future__ import annotations


def load_at_full_clock(busy_pct: float, clock_mhz: float, named_highest_mhz: float, clock_to_spare: bool,
                       seen_unheld_mhz: float | None = None) -> float | None:
    """0 to 100, or ``None`` when the numbers cannot be a card's."""
    if not (0.0 <= busy_pct <= 100.0 and 0.0 < clock_mhz <= 2.0 * named_highest_mhz):
        return None
    if not clock_to_spare:
        return float(busy_pct)
    return busy_pct * min(1.0, clock_mhz / (seen_unheld_mhz or named_highest_mhz))
