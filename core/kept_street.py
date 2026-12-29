"""How far a kept picture has been asked for (Concrete Rain's street: ``Docs/Tasks/Design/Concrete_Rain.md``).

The street stands still, so its expensive picture is made once: band after band is mixed into images that stay between
frames, and then nothing is marched any more. The GPU keeps which band is next (``concrete_past.progress_text``), so all
the record has to say is *one more step* until there were enough of them, and which *view* the steps belong to: another
number, and the images are filled anew, from what they held (``concrete_past``).

A step is used up only by a record that was drawn: one the core takes while its programs are still being built, or while
the item is hidden, marches nothing. Counted all the same, a first start that prepared for 17.6 s had none left and the
street stayed black (29 Dec 2026).

Pure and Qt-free: a step follows from the one before it, the view's key and how many steps the view wants.
``KeptStreet`` is the little state a drawn item keeps between its records.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Any, Hashable

#: Steps asked for past what a view wants: a draw seen late may have been of the record before. Past its end a view
#: marches nothing.
WARMING_STEPS = 900
#: ``step`` counts through this many values and round again (a compute entry's trigger only has to change).
STEPS = 1 << 30
#: View numbers: whole in the float of ``u_street_plan`` that carries them.
VIEWS = 1 << 20


@dataclass(frozen=True, slots=True)
class StreetStep:
    """``view``: the number of the view being marched. ``step``: what the compute entries are triggered by; it changes
    while the view still wants steps (``left``) and then stands still. ``key`` and ``build``: what it was counted for."""

    key: Hashable
    build: Any
    view: int
    step: int
    left: int

    @property
    def rests(self) -> bool:
        return self.left == 0

    @property
    def short(self) -> int:
        """Steps the picture still wants, had every record so far been drawn."""
        return max(0, self.left - WARMING_STEPS)


def view_number(key: Hashable, before: int | None = None) -> int:
    """``key``'s number, the same in every run; never ``before``, the number of the view it takes over from."""
    number = zlib.crc32(repr(key).encode("utf-8")) % VIEWS
    return number if number != before else (number + 1) % VIEWS


def next_step(before: StreetStep | None, key: Hashable, wanted: int, build: Any = None,
              drawn: bool = True) -> StreetStep:
    """The step after ``before`` for a view that wants ``wanted`` steps in all (``WARMING_STEPS`` go on top). Another
    ``key`` is another view and counts from its start; another ``build`` holds empty images, so the same view is counted
    again. ``drawn``: whether the item drew since ``before``; if not, that one marched nothing and is still wanted.
    ``step`` itself never goes back, or a new view could ask under the number the core saw last."""
    if int(wanted) < 1:
        raise ValueError(f"a view wants at least one step, not {wanted}")
    whole = int(wanted) + WARMING_STEPS
    if before is None:
        return StreetStep(key, build, view_number(key), 1, whole - 1)
    if before.key != key:
        return StreetStep(key, build, view_number(key, before.view), (before.step + 1) % STEPS, whole - 1)
    if before.build != build:
        return StreetStep(key, build, before.view, (before.step + 1) % STEPS, whole - 1)
    if before.rests:
        return before
    return StreetStep(key, build, before.view, (before.step + 1) % STEPS, before.left - int(drawn))


class KeptStreet:
    """One drawn item's kept street. Its images are the item's own, so it never moves to another item with a display
    move (``native_route.GENERIC_MODE_HELD``): the new item's street is marched from its start."""

    moves_with_display = False
    __slots__ = ("last", "_build", "_draws", "_drawn")

    def __init__(self) -> None:
        self.last: StreetStep | None = None
        self._build: Any = None
        self._draws: int | None = None
        self._drawn = True                                  # nobody follows a core: every record counts

    def follow_build(self, build: Any, draws: int) -> None:
        """The core's build that draws the item, and how many records it has drawn so far (the route's word before each
        record)."""
        self._build, self._drawn, self._draws = build, draws != self._draws, draws

    @property
    def records_short(self) -> int:
        """How many more drawn records of the same frame its picture wants (the route's ``records_short``)."""
        return 0 if self.last is None else self.last.short

    def advance(self, key: Hashable, wanted: int) -> StreetStep:
        self.last = next_step(self.last, key, wanted, self._build, self._drawn)
        return self.last


__all__ = ["KeptStreet", "STEPS", "StreetStep", "VIEWS", "WARMING_STEPS", "next_step", "view_number"]
