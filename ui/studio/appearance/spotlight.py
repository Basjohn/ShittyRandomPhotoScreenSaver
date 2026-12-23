"""Showing a part of a theme on the stage: everything else dimmed, a line in the accent colour around what is not thin.

The picture the stage draws over its frame has one pixel for two logical ones each way, whatever the display: it follows
the pointer from part to part, and its line is smoothed for being shown larger.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Final

import numpy as np
from PySide6.QtGui import QColor, QImage

_DIM: Final = 0.62                  # how dark the rest gets
#: In the picture's own pixels: room above and beside the part, gaps closed then (the letters of a line are one lit field;
#: two buttons side by side are not), how far its corners are rounded, and half the line's width.
_ROOM, _CLOSE, _ROUND, _LINE = (2, 1), 1, 2, 0.75
#: Half thicknesses the line comes in with, up to a button's: text and borders are lit without one, for two lines beside a
#: border would hide it.
_THICK = (4, 5, 6)


def _sums(field: np.ndarray, reach: int, axis: int) -> np.ndarray:
    """At every pixel the sum of ``field`` within ``reach`` along ``axis``."""
    padding = [(0, 0), (0, 0)]
    padding[axis] = (reach + 1, reach)
    total = np.cumsum(np.pad(field, padding), axis=axis, dtype=np.float32)
    ends = [slice(None), slice(None)]
    starts = list(ends)
    ends[axis], starts[axis] = slice(2 * reach + 1, None), slice(None, -2 * reach - 1)
    return total[tuple(ends)] - total[tuple(starts)]


def near(field: np.ndarray, down: int, across: int) -> np.ndarray:
    """Where ``field`` (booleans) holds within that many pixels, a few of them."""
    for reach, one_way, other_way in ((down, lambda at: np.s_[at:], lambda at: np.s_[:-at]),
                                      (across, lambda at: np.s_[:, at:], lambda at: np.s_[:, :-at])):
        spread = field.copy()
        for at in range(1, reach + 1):
            spread[one_way(at)] |= field[other_way(at)]
            spread[other_way(at)] |= field[one_way(at)]
        field = spread
    return field


def _smooth(field: np.ndarray, reach: int) -> np.ndarray:
    """``field`` averaged twice: at a straight edge it passes one half with a known slope."""
    for _again in range(2):
        field = _sums(_sums(field, reach, 0), reach, 1) / (2 * reach + 1) ** 2
    return field


def pooled(mask: np.ndarray, pool: int) -> np.ndarray:
    """``mask`` with one pixel for ``pool`` ones each way: whether any of them holds."""
    height, width = mask.shape
    small = np.zeros((-(-height // pool), -(-width // pool)), bool)
    for row in range(pool):
        for column in range(pool):
            part = mask[row::pool, column::pool]
            small[:part.shape[0], :part.shape[1]] |= part
    return small


def _closed(field: np.ndarray, down: int, across: int) -> np.ndarray:
    """``field`` with every gap filled that is no wider than twice the reach."""
    padded = np.pad(field, ((down, down), (across, across)))
    return ~near(~near(padded, down, across), down, across)[down:-down, across:-across]


def _light(mask: np.ndarray, dpr: float) -> tuple[np.ndarray, np.ndarray]:
    """For each of the picture's pixels: how far inside the lit field around ``mask`` (booleans, frame pixels) it is,
    near its edge (positive is lit), and how strongly the line is drawn there."""
    small = pooled(mask, max(1, round(2 * dpr)))
    depth, strength = np.full(small.shape, -0.5 * (2 * _ROUND + 1), np.float32), np.zeros(small.shape, np.float32)
    rows, columns = np.flatnonzero(small.any(axis=1)), np.flatnonzero(small.any(axis=0))
    if not rows.size:
        return depth, strength
    # Only as far around the part as the light reaches: a small part costs next to nothing.
    margin = max(_ROOM) + 2 * _ROUND + 1
    around = tuple(slice(max(0, found[0] - margin), found[-1] + margin + 1) for found in (rows, columns))
    field = _closed(near(small[around], *_ROOM), _CLOSE, _CLOSE)
    depth[around] = (_smooth(field, _ROUND) - 0.5) * (2 * _ROUND + 1)
    for reach in _THICK:                        # what stays of the field when everything thinner is worn away
        down, across = reach + _ROOM[0] - 1, reach + _ROOM[1] - 1
        thick = near(~near(~field, down, across), down, across)
        strength[around] += _smooth(near(thick, _ROUND, _ROUND), _ROUND) / len(_THICK)
    return depth, strength


def spotlight(mask: np.ndarray, dpr: float, accent: str) -> QImage:
    """The picture that lights ``mask``: premultiplied, clear on the part."""
    depth, strength = _light(mask, dpr)
    line = np.clip(_LINE + 0.5 - np.abs(depth), 0.0, 1.0) * strength
    dark = np.clip(0.5 - depth, 0.0, 1.0) * _DIM * (1.0 - line)
    colour = QColor(accent)
    picture = np.empty((*depth.shape, 4), np.uint8)
    for channel, level in enumerate((colour.red(), colour.green(), colour.blue())):
        picture[:, :, channel] = line * level
    picture[:, :, 3] = (line + dark) * 255
    height, width = depth.shape
    return QImage(picture.tobytes(), width, height, width * 4, QImage.Format.Format_RGBA8888_Premultiplied).copy()


class PartsMap:
    """What the preview found out about one frame: whose every pixel is. ``size``: that frame's, in device pixels."""

    def __init__(self, labels: np.ndarray, keys: tuple[str, ...]) -> None:
        self.labels, self.keys = labels, keys
        self._areas = np.bincount(labels.ravel(), minlength=len(keys) + 1)

    def at(self, x: float, y: float, reach: float) -> str:
        """The part at a pixel ("" for none): of those within ``reach`` the smallest, for a line of text or a border is
        hard to hit and a surface is not."""
        height, width = self.labels.shape
        if not (0 <= x < width and 0 <= y < height):
            return ""
        near = self.labels[max(0, int(y - reach)):int(y + reach) + 1, max(0, int(x - reach)):int(x + reach) + 1]
        found = [int(label) for label in np.unique(near) if label]
        return self.keys[min(found, key=lambda label: self._areas[label]) - 1] if found else ""

    def mask(self, key: str) -> np.ndarray:
        return self.labels == self.keys.index(key) + 1

    def masks(self, keys: Iterable[str]) -> Iterator[np.ndarray]:
        """Where each of ``keys`` is, of those that paint anything."""
        for key in keys:
            if key in self.keys and self._areas[self.keys.index(key) + 1]:
                yield self.mask(key)


__all__ = ["PartsMap", "near", "pooled", "spotlight"]
