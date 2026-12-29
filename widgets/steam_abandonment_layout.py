"""Family-authored Abandonment layout policy shared during retained cutover."""

from __future__ import annotations

from PySide6.QtCore import QSizeF

from core.settings.default_contract import require_canonical_default


_ABANDONMENT_DEFAULTS = require_canonical_default("widgets.abandonment_issues")
if not isinstance(_ABANDONMENT_DEFAULTS, dict):
    raise TypeError("Canonical Abandonment defaults must be a mapping")

ABANDONMENT_AUTHORED_SIZE = QSizeF(600.0, 300.0)
ABANDONMENT_FIELD_DEFAULTS: dict[str, bool] = {
    field_id: bool(_ABANDONMENT_DEFAULTS[f"show_{field_id}"])
    for field_id in (
        "playtime",
        "achievements",
        "last_unlock",
        "last_played",
        "archive_class",
        "queue",
        "source",
        "pinned",
    )
}
ABANDONMENT_LEDGER_ROW_HEIGHT = 31.0


def abandonment_authored_size(
    *,
    show_artwork: bool,
    artwork_shape: str,
    artwork_size: int,
    field_count: int = 4,
) -> QSizeF:
    """Grow the canvas for portrait artwork and every enabled ledger row."""

    field_rows = max(0, (max(0, int(field_count)) + 1) // 2)
    ledger_height = ABANDONMENT_AUTHORED_SIZE.height() + (
        max(0, field_rows - 2) * ABANDONMENT_LEDGER_ROW_HEIGHT
    )
    if show_artwork and artwork_shape == "portrait":
        required_height = 76.0 + artwork_size * 1.4 + 22.0
        return QSizeF(
            ABANDONMENT_AUTHORED_SIZE.width(),
            max(ledger_height, required_height),
        )
    return QSizeF(ABANDONMENT_AUTHORED_SIZE.width(), ledger_height)


__all__ = [
    "ABANDONMENT_AUTHORED_SIZE",
    "ABANDONMENT_FIELD_DEFAULTS",
    "ABANDONMENT_LEDGER_ROW_HEIGHT",
    "abandonment_authored_size",
]
