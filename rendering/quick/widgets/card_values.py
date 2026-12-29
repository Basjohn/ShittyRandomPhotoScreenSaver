"""A stored colour as a card draws it."""

from __future__ import annotations

from PySide6.QtGui import QColor


def with_alpha(
    channels: tuple[int, int, int, int],
    scale: float,
) -> QColor:
    color = QColor(*channels)
    color.setAlpha(max(0, min(255, int(round(color.alpha() * scale)))))
    return color
