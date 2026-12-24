"""What the Studio adapters' fixture inputs share: the beat pattern of the synthetic passages, and recorded steps read up
to an instant (a mode says what a step holds, and how one is moved a whole loop on)."""
from __future__ import annotations

from typing import Iterable

from ui.studio import clip_loop
from ui.studio.adapter import StudioFixture

_ACCENTS = (1.0, .55, .8, .45)


def beats(period: float, start: float, end: float, kind: str, strength: float, offset: int = 0) -> list[tuple]:
    """One hit every ``period`` as ``(time, kind, magnitude)``, accented over a bar of four from ``offset`` on."""
    count = int((end - start) / period) + 1
    return [(start + i * period, kind, strength * _ACCENTS[(i + offset) % len(_ACCENTS)]) for i in range(count)]


class RecordedSteps:
    """Steps a production replay extracted from a recording, each with its time ``now``."""

    def __init__(self, fixture: StudioFixture, steps: tuple, origin: float, period: float = 0.0) -> None:
        self.fixture = fixture
        self._steps = steps
        self._origin = origin              # the first source time whose frame is ready; Studio time 0
        self.period = float(period)        # > 0: a seamless loop (``ui/studio/clip_loop.py``)

    def steps(self, until: float) -> Iterable:
        limit = self._origin + until + 1e-9
        for step in self._steps:
            if step.now > limit:
                return
            yield step


class RecordedTicks(RecordedSteps):
    """Recorded steps that carry their own clock and typed events (``clip_loop.shift_clock_tick``)."""

    def shifted(self, tick, cycle: int):
        """``tick`` ``cycle`` whole passes on."""
        return clip_loop.shift_clock_tick(tick, cycle * self.period)
