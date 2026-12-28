"""The Clock page's own rows (``Own`` in ``core/settings/widget_settings.py``): the first clock's timezone with its button
that finds this computer's, and the face, which is one of two words and stands on the page as a tick."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QCheckBox, QVBoxLayout

from ui.tabs.shared_styles import add_aligned_row
from ui.widgets.outlined_button import OutlinedButton
from widgets.timezone_utils import get_local_timezone

if TYPE_CHECKING:
    from core.settings.controls import Choice
    from core.settings.widget_settings import Kept
    from ui.tabs.spec_page import Field, SpecPage


def add_zone_row(page: "SpecPage", rows: QVBoxLayout, control: "Kept") -> "Field":
    zones = page.make(control)
    line, _label = add_aligned_row(rows, control.label)
    line.addWidget(zones.widget)

    def detect() -> None:
        """The change of the list is what stores it."""
        found = get_local_timezone()
        if zones.widget.findData(found) < 0:
            zones.widget.addItem(f"Detected: {found}", found)
        zones.show(found)

    button = OutlinedButton("Auto-Detect", role="standard")
    button.clicked.connect(detect)
    line.addWidget(button)
    line.addStretch()
    return zones


def add_face_tick(_page: "SpecPage", rows: QVBoxLayout, control: "Choice") -> "Field":
    from ui.tabs.spec_page import Field

    tick = QCheckBox("Use Analogue Clock")
    tick.setProperty("circleIndicator", True)
    tick.setToolTip(control.tooltip)
    rows.addWidget(tick)
    return Field(tick, tick.toggled, lambda face: tick.setChecked(face == "analog"),
                 lambda: "analog" if tick.isChecked() else "digital")


__all__ = ["add_face_tick", "add_zone_row"]
