"""Authored retained-layout policy for Achievement Pulse."""

from __future__ import annotations

import math

from PySide6.QtCore import QSizeF

from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication


ACHIEVEMENT_PULSE_AUTHORED_SIZE = QSizeF(600.0, 290.0)
ACHIEVEMENT_PULSE_SQUARE_AUTHORED_SIZE = QSizeF(600.0, 318.0)
ACHIEVEMENT_PULSE_PORTRAIT_AUTHORED_SIZE = QSizeF(600.0, 334.0)
ACHIEVEMENT_PORTRAIT_ASPECT_RATIO = 1.4
ACHIEVEMENT_CAPSULE_BASE_HEIGHT = 26.0
ACHIEVEMENT_CAPSULE_BASE_GAP = 6.0


def _font_height(font: QFont) -> float:
    if isinstance(QGuiApplication.instance(), QGuiApplication):
        return QFontMetricsF(font).height()
    point_size = font.pointSizeF()
    return max(1.0, (point_size if point_size > 0 else 10.0) * 1.35)


def achievement_capsule_geometry(
    *,
    font_family: str,
    capsule_font_size: int,
) -> tuple[float, float]:
    """Return retained capsule height/gap that contains the chosen font."""

    text_height = _font_height(
        QFont(font_family, capsule_font_size, QFont.Weight.DemiBold)
    )
    return (
        max(
            ACHIEVEMENT_CAPSULE_BASE_HEIGHT,
            float(math.ceil(text_height + 8.0)),
        ),
        max(
            ACHIEVEMENT_CAPSULE_BASE_GAP,
            float(math.ceil(text_height * 0.25)),
        ),
    )


def achievement_field_rail_count(
    field_count: int,
    *,
    double_capsules: bool,
    columns: int = 3,
    shelf_style: bool = False,
) -> int:
    """Return whole-row rail occupancy for supporting fields.

    Progress Pulse reserves the left rail and therefore uses two supporting
    columns.  Shelf Style renders label/value on one ledger row and does not
    consume the second capsule rail.
    """

    resolved_columns = max(1, int(columns))
    compact_rows = max(1, (max(0, int(field_count)) + resolved_columns - 1) // resolved_columns)
    rail_stride = 1 if shelf_style else (2 if double_capsules else 1)
    return compact_rows * rail_stride


def achievement_pulse_authored_size(
    *,
    show_artwork: bool,
    artwork_shape: str,
    artwork_size: int,
    field_rail_count: int = 2,
    capsule_height: float = ACHIEVEMENT_CAPSULE_BASE_HEIGHT,
    capsule_gap: float = ACHIEVEMENT_CAPSULE_BASE_GAP,
) -> QSizeF:
    """Return the retained canvas for the selected artwork/capsule mode."""

    rail_count = max(1, int(field_rail_count))
    field_height = max(ACHIEVEMENT_CAPSULE_BASE_HEIGHT, float(capsule_height))
    field_gap = max(ACHIEVEMENT_CAPSULE_BASE_GAP, float(capsule_gap))
    baseline_block_height = (
        2.0 * ACHIEVEMENT_CAPSULE_BASE_HEIGHT + ACHIEVEMENT_CAPSULE_BASE_GAP
    )
    required_block_height = (
        rail_count * field_height + max(0, rail_count - 1) * field_gap
    )
    extra_height = max(0.0, required_block_height - baseline_block_height)
    if show_artwork and artwork_shape == "portrait":
        portrait_height = artwork_size * ACHIEVEMENT_PORTRAIT_ASPECT_RATIO
        required_height = (
            14.0
            + portrait_height
            + 6.0
            + 28.0
            + 12.0
            + required_block_height
            + 16.0
        )
        return QSizeF(
            ACHIEVEMENT_PULSE_PORTRAIT_AUTHORED_SIZE.width(),
            max(
                ACHIEVEMENT_PULSE_PORTRAIT_AUTHORED_SIZE.height(),
                required_height,
            ),
        )
    if show_artwork and artwork_shape == "square":
        return QSizeF(
            ACHIEVEMENT_PULSE_SQUARE_AUTHORED_SIZE.width(),
            ACHIEVEMENT_PULSE_SQUARE_AUTHORED_SIZE.height() + extra_height,
        )
    return QSizeF(
        ACHIEVEMENT_PULSE_AUTHORED_SIZE.width(),
        ACHIEVEMENT_PULSE_AUTHORED_SIZE.height() + extra_height,
    )


__all__ = [
    "ACHIEVEMENT_PULSE_AUTHORED_SIZE",
    "ACHIEVEMENT_PULSE_PORTRAIT_AUTHORED_SIZE",
    "ACHIEVEMENT_PULSE_SQUARE_AUTHORED_SIZE",
    "achievement_capsule_geometry",
    "achievement_field_rail_count",
    "achievement_pulse_authored_size",
]
