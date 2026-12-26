"""One GPU reading for a figure on screen: load, clock and watts, or nothing at all."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from core.gpu_load import nvml
from core.gpu_load.number import load_at_full_clock
from core.logging.logger import get_logger

logger = get_logger(__name__)

#: One failure may be a driver that was reset, and a fresh start of its library mends that. A second one is final, so a
#: row on screen never comes and goes.
_FRESH_STARTS = 1
_MOST_WATTS = 3000.0


@dataclass(frozen=True)
class GpuReading:
    #: What the card does, of what it could do: 0 to 100 (``core.gpu_load.number``).
    load_pct: float
    clock_mhz: int
    #: ``None`` where the driver does not tell; the other two are always there.
    power_w: float | None


class CardMemory:
    """What the readings taught. For the process: a reader ends whenever its figure leaves the screen, and the same load
    must not read otherwise when it comes back, nor a place be kept again for a figure that never came."""

    def __init__(self) -> None:
        #: Per card (the driver's number of it), the highest clock seen while nothing held it back.
        self.full_clock: dict[int, int] = {}
        #: The driver is there, and the last reader of it gave up.
        self.unreadable = False


process_memory = CardMemory()


class GpuLoadReader:
    """Reads the busiest card. ``None`` where anything needed does not read well, said once in the log with its reason.

    For a worker: the first ``read`` starts the driver's library. After ``close`` it reads nothing more.
    """

    def __init__(self, card: Callable[[], nvml.NvmlGpu] = lambda: nvml.NvmlGpu(log_tag=None), *,
                 memory: CardMemory = process_memory) -> None:
        self._make_card = card
        self._memory = memory
        #: The clocks of the last reading that nothing held, per card.
        self._unheld_before: dict[int, int] = {}
        self._card: nvml.NvmlGpu | None = None
        self._fresh_starts_left = _FRESH_STARTS
        self._over = False

    @property
    def ended(self) -> bool:
        """No reading comes from here on. Until then a missing one may be made up for by the next."""
        return self._over

    def _full_clock(self, card: nvml.CardFigures, before: dict[int, int]) -> int | None:
        """The clock this card runs at when nothing holds it, as far as it has been seen.

        One clock without a reason may be a card on its way up, so the first measure takes two readings in a row and at
        least half of the named highest. A higher one replaces it at once, held or not: it shows the first was too low.
        """
        seen = self._memory.full_clock.get(card.index)
        if card.clock_unheld and card.named_highest_mhz <= 2 * card.clock_mhz <= 4 * card.named_highest_mhz:
            self._unheld_before[card.index] = card.clock_mhz
            if seen is None and card.index in before:
                seen = before[card.index]
        if seen is not None and card.clock_mhz <= 2 * card.named_highest_mhz:
            self._memory.full_clock[card.index] = seen = max(seen, card.clock_mhz)
        return seen

    def read(self) -> GpuReading | None:
        if self._over:
            return None
        if self._card is None:
            self._card = self._make_card()
        figures = self._card.read_figures()
        reason = "" if figures else (self._card.reason or "no_card")
        best: GpuReading | None = None
        before, self._unheld_before = self._unheld_before, {}
        for one in figures:
            load = load_at_full_clock(one.busy_pct, one.clock_mhz, one.named_highest_mhz, one.clock_to_spare,
                                      self._full_clock(one, before))
            if load is None:
                reason = f"nonsense busy={one.busy_pct} clock={one.clock_mhz} highest={one.named_highest_mhz}"
            elif best is None or load > best.load_pct:
                watts = one.power_w if one.power_w is not None and 0.0 < one.power_w < _MOST_WATTS else None
                best = GpuReading(load, one.clock_mhz, watts)
        if best is None:
            self._failed(reason)
        else:
            self._memory.unreadable = False
        return best

    def _failed(self, reason: str) -> None:
        final = self._card is None or self._card.state == "unavailable" or self._fresh_starts_left == 0
        self._give_back()
        if final:
            self._over = self._memory.unreadable = True
            logger.info("[GPU_LOAD] no figure is shown from here on: %s", reason)
        else:
            self._fresh_starts_left -= 1
            logger.info("[GPU_LOAD] a reading failed (%s); one fresh start at the next", reason)

    def _give_back(self) -> None:
        card, self._card = self._card, None
        if card is not None:
            card.close()

    def close(self) -> None:
        self._over = True
        self._give_back()
