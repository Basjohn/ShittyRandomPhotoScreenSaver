"""The order in which the lists are compiled: what is open now first."""
from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass

from core.shader_preparation.labels import PHOTO, TRANSITION, VISUALIZER, parts
from core.shader_preparation.lists import Entry


@dataclass(frozen=True)
class Order:
    """The open mode and its open preset, the modes the saver cycles through, and those that are turned off. Whoever
    starts the preparer knows them; it reads no settings itself."""

    mode: str = ""
    preset: str = ""
    cycle: tuple[str, ...] = ()
    off: tuple[str, ...] = ()

    def text(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_text(cls, text: str) -> Order:
        given = json.loads(text)
        return cls(str(given.get("mode", "")), str(given.get("preset", "")),
                   tuple(str(mode) for mode in given.get("cycle", ())), tuple(str(mode) for mode in given.get("off", ())))

    def _rank(self, label: str) -> int | None:
        """Smaller goes first; None: nobody needs it for this."""
        kind, mode, preset = parts(label)
        after = 2 + len(self.cycle)
        if kind == PHOTO:
            return 0
        if kind == TRANSITION:
            return after
        if kind != VISUALIZER:
            return after + 1
        if mode in self.off:
            return None
        if mode == self.mode:
            return 0 if preset == self.preset else 1
        return 2 + self.cycle.index(mode) if mode in self.cycle else after + 1

    def arrange(self, entries: Mapping[bytes, Entry]) -> list[Entry]:
        """The open preset's, its mode's, the cycle's, the transitions', the rest. An entry goes with the first of those
        that need it; one that only turned-off modes need is left out. One without a label is drawn by the display itself, at
        every start."""
        ranked = []
        for entry in entries.values():
            ranks: Iterable[int | None] = [self._rank(label) for label in entry.labels] or [0]
            needed = [rank for rank in ranks if rank is not None]
            if needed:
                ranked.append((min(needed), entry))
        return [entry for _rank, entry in sorted(ranked, key=lambda pair: pair[0])]
