"""The pill that says how hard a Visualizer works the computer: five small capsules, filled from the left.

One component for Guided Setup and Settings. Its value is ``scene3d_quality_features.estimated_system_load``: what the mode
was measured at (``Docs/Reference/Benchmarks.md``, "What each Visualizer costs"), one capsule less for each saving that is
on for it. It is drawn like the Settings switch
(``ui/widgets/toggle_switch.py``): the mode controls' surface and border, a filled capsule in the switch's On colour, an
empty one hollow, so the count reads by shape without any colour. The words are its tooltip and what a screen reader
says.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.settings.scene3d_quality_features import estimated_system_load
from core.settings.surface_borders import settings_corner_radius
from core.settings.visualizer_mode_registry import MAX_SYSTEM_LOAD
from ui.widgets.continuous_border import rounded_border_path, theme_color

#: What each value says, from 1 to ``MAX_SYSTEM_LOAD``.
LOAD_WORDS = (
    "Light on your system",
    "Fairly light on your system",
    "Some work for your system",
    "Heavy on your system",
    "Very heavy on your system",
)
#: The one line that explains the pill wherever a page shows several.
LOAD_LEGEND = "The five bars beside a Visualizer show how hard it works your computer: one is light, five is very heavy."

_CAPSULE = (8.0, 6.0)          # lying down: standing, the hollow ones read as noughts
_GAP = 2.5
_PAD = 7.5
_HEIGHT = 18
_BORDER = 1.5
_HOLLOW = 1.25
_HOLLOW_ALPHA = 0.6
_DISABLED_ALPHA = 0.45


def load_words(mode_id: str, scene3d: Mapping[str, Any]) -> str:
    """How heavy ``mode_id`` is with the ``scene3d`` section's choices, in words."""
    return LOAD_WORDS[estimated_system_load(scene3d, mode_id) - 1]


class LoadPill(QWidget):
    """How heavy the mode it was last given is; a click on it goes to what lies under it."""

    words_changed = Signal(str)

    WIDTH = round(2 * _PAD + MAX_SYSTEM_LOAD * _CAPSULE[0] + (MAX_SYSTEM_LOAD - 1) * _GAP)

    def __init__(self, mode_id: str, scene3d: Mapping[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_mode(mode_id, scene3d)

    def set_mode(self, mode_id: str, scene3d: Mapping[str, Any]) -> None:
        self._mode_id = mode_id
        self.set_scene3d(scene3d)

    def set_scene3d(self, scene3d: Mapping[str, Any]) -> None:
        """The same mode after a change of the ``scene3d`` section."""
        self._load = estimated_system_load(scene3d, self._mode_id)
        words = LOAD_WORDS[self._load - 1]
        self.setToolTip(f"{words} ({self._load} of {MAX_SYSTEM_LOAD})")
        self.setAccessibleName(words)
        self.words_changed.emit(words)
        self.update()

    def load(self) -> int:
        return self._load

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(self.WIDTH, _HEIGHT)

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.EnabledChange, QEvent.Type.PaletteChange):
            self.update()      # a theme change reaches a painted control as a style change

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(_DISABLED_ALPHA)
        bounds = QRectF(self.rect())
        radius = settings_corner_radius(bounds.height() / 2.0, bounds.height() / 2.0)
        body = QPainterPath()
        body.addRoundedRect(bounds, radius, radius)
        painter.fillPath(body, theme_color("control.mode.surface"))
        painter.setPen(QPen(theme_color("control.mode.border"), _BORDER))
        painter.drawPath(rounded_border_path(bounds, _BORDER, radius))
        filled = theme_color("control.mode.checked_border")
        filled.setAlpha(255)
        hollow = theme_color("control.mode.text")
        hollow.setAlphaF(hollow.alphaF() * _HOLLOW_ALPHA)
        width, height = _CAPSULE
        for index in range(MAX_SYSTEM_LOAD):
            capsule = QRectF(_PAD + index * (width + _GAP), (bounds.height() - height) / 2.0, width, height)
            if index < self._load:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(filled)
                painter.drawRoundedRect(capsule, height / 2.0, height / 2.0)
            else:
                painter.setPen(QPen(hollow, _HOLLOW))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(rounded_border_path(capsule, _HOLLOW, height / 2.0))
        painter.end()


__all__ = ["LOAD_LEGEND", "LOAD_WORDS", "LoadPill", "load_words"]
