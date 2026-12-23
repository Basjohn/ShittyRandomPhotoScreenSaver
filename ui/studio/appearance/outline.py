"""Where parts of a theme are on the stage, as rectangles to draw a line around: one for all of a part that belongs
together, a line of text or a card, whatever is drawn inside it. Pieces of two parts never share one, however they touch:
a menu's border over a card's is two rectangles."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Final

import numpy as np

from ui.studio.appearance.spotlight import near, pooled

Box = tuple[float, float, float, float]                 # x, y, width, height, in logical pixels of the frame

#: How far apart in logical pixels, down and across, two pieces still belong together (half of it): the words of a line
#: do, two buttons side by side do not.
_JOINED: Final = (2, 3)
#: From this height and width on (logical pixels) a piece stands alone, however near its neighbour: a card, not a letter.
_ALONE: Final = 30
#: The least share of a piece's room that is the part itself. A photograph's stray pixels stay under it, thin type is over.
_DENSE: Final = 0.05
_MOST: Final = 200


def _islands(field: np.ndarray) -> list[list[int]]:
    """[top, bottom, left, right] (past the end) of everything in ``field`` (booleans) that hangs together."""
    height, width = field.shape
    edges = np.empty((height, width + 1), bool)
    edges[:, 0], edges[:, 1:-1], edges[:, -1] = field[:, 0], field[:, 1:] != field[:, :-1], field[:, -1]
    rows, across = np.divmod(np.flatnonzero(edges), width + 1)
    rows, starts, ends = rows[::2], across[::2], across[1::2]           # a row's edges are a run's start and end by turns
    owner: list[int] = []
    boxes: list[list[int]] = []

    def root(at: int) -> int:
        while owner[at] != at:
            owner[at] = owner[owner[at]]
            at = owner[at]
        return at

    above: list[tuple[int, int, int]] = []              # the row before's runs: start, end, whose
    line: list[tuple[int, int, int]] = []
    row_now = -2
    for row, start, end in zip(rows.tolist(), starts.tolist(), ends.tolist()):
        if row != row_now:
            above, line = (line if row == row_now + 1 else []), []
            row_now = row
        mine = -1
        for from_, to, whose in above:
            if from_ < end and to > start:
                whose = root(whose)
                if mine < 0:
                    mine = whose
                elif whose != mine:                     # one run holds two pieces together
                    owner[whose] = mine
                    kept, gone = boxes[mine], boxes[whose]
                    kept[0], kept[2], kept[3] = min(kept[0], gone[0]), min(kept[2], gone[2]), max(kept[3], gone[3])
        if mine < 0:
            mine = len(owner)
            owner.append(mine)
            boxes.append([row, row + 1, start, end])
        else:
            box = boxes[mine]
            box[1], box[2], box[3] = row + 1, min(box[2], start), max(box[3], end)
        line.append((start, end, mine))
    return [box for at, box in enumerate(boxes) if owner[at] == at]


def _pieces(mask: np.ndarray, dpr: float, unit: int) -> list[tuple[int, int, int, int]]:
    """(left, top, right, bottom) of one part's pieces, in ``unit``s of frame pixels."""
    # Only where the part is, with the room its pieces reach over; from a corner both grids below share.
    rows, columns = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not len(rows):
        return []
    around = (max(_JOINED) + 1) * unit
    y0, x0 = (max(0, int(at[0]) - around) // (2 * unit) * (2 * unit) for at in (rows, columns))
    small = pooled(mask[y0:int(rows[-1]) + 1 + around, x0:int(columns[-1]) + 1 + around], unit)
    y0, x0 = y0 // unit, x0 // unit
    found: list[tuple[int, int, int, int]] = []

    def add(area: tuple[slice, slice]) -> None:
        part = small[area]
        rows, columns = np.flatnonzero(part.any(axis=1)), np.flatnonzero(part.any(axis=0))
        found.append((area[1].start + int(columns[0]), area[0].start + int(rows[0]),
                      area[1].start + int(columns[-1]) + 1, area[0].start + int(rows[-1]) + 1))

    for top, bottom, left, right in _islands(pooled(small, 2)):     # by twos: a page of type has a quarter of the pieces
        if 2 * min(bottom - top, right - left) >= _ALONE * dpr / unit:
            add((slice(2 * top, 2 * bottom), slice(2 * left, 2 * right)))
    small = small.copy()
    for left, top, right, bottom in found:
        small[top:bottom, left:right] = False               # what is in it is left out below, so nobody joins it
    room = near(small, *_JOINED)
    for top, bottom, left, right in _islands(room):
        area = slice(top, bottom), slice(left, right)
        if small[area].sum() >= _DENSE * room[area].sum():
            add(area)
    return [(x0 + left, y0 + top, x0 + right, y0 + bottom) for left, top, right, bottom in found]


def part_boxes(masks: Iterable[np.ndarray], dpr: float) -> tuple[Box, ...]:
    """The rectangles around the parts in ``masks`` (booleans, frame pixels, one of each part), largest first; one inside
    another is left out."""
    unit = max(1, round(dpr))
    height = width = 0
    found: list[tuple[int, int, int, int]] = []
    for mask in masks:
        height, width = mask.shape
        found += _pieces(mask, dpr, unit)
    found.sort(key=lambda box: (box[0] - box[2]) * (box[3] - box[1]))
    outermost: list[tuple[int, int, int, int]] = []
    for box in found:
        if len(outermost) < _MOST and not any(o[0] <= box[0] and o[1] <= box[1] and o[2] >= box[2] and o[3] >= box[3]
                                              for o in outermost):
            outermost.append(box)
    step = unit / dpr
    return tuple((x * step, y * step, min(right * step, width / dpr) - x * step, min(bottom * step, height / dpr) - y * step)
                 for x, y, right, bottom in outermost)


__all__ = ["Box", "part_boxes"]
