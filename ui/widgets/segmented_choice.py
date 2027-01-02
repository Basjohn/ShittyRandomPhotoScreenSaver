"""The Settings segmented choice: one row of buttons, exactly one chosen, every option visible.

For a short list (a detail level, a render method) a combobox hides the options behind a click; this shows them all.
Every segment is the same width, and a divider sits exactly between two segments. Only where a label would not fit its share,
in a tight row, does its segment take what the label needs from the others. The track, the chosen segment and
the text take the Settings theme's mode-control tokens (``control.mode.*``: the opaque checked fill and its
readable ink, the same selected language as the Visualizers page's tabs; the left navigation's own selected fill is
translucent and vanishes on a light theme), the single outline is one continuous path so it stays seam-free on translucent themes
(``ui/widgets/continuous_border.py``), and the chosen segment is one filled segment clipped to the track's own corners
(no second outline). A segment can be disabled with its reason as the tooltip, and one can carry a marker, a dot beside
its label (the level this graphics card is recommended).
"""
from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.settings_theme_runtime import get_active_settings_theme
from ui.theme_typography import emphasized_font
from ui.widgets.continuous_border import rounded_border_path, theme_color
from ui.widgets.material_relief import lay_raised

HEIGHT = 32
_BORDER = 1.5
_PAD = 14
_MIN_PAD = 8          # the least padding a tight row keeps; a label that no longer fits is elided
_DISABLED_ALPHA = 0.5
_MARKER_RADIUS = 2.5
_MARKER_GAP = 7.0


def mode_ink(state: str) -> QColor:
    """The mode control's ink of ``state`` (``hover`` or ``checked``) in the active Settings theme."""
    return QColor(*get_active_settings_theme().mode_state_ink(state).as_tuple())


def paint_marker_dot(painter: QPainter, label_end: float, middle: float, ink: QColor) -> None:
    """The house's marker of one among several: a dot after the label, in the label's own ink."""
    dot = QColor(ink)
    dot.setAlphaF(dot.alphaF() * 0.9)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(dot)
    painter.drawEllipse(QPointF(label_end + _MARKER_GAP, middle), _MARKER_RADIUS, _MARKER_RADIUS)


class SegmentedChoice(QWidget):
    """Exactly one of ``items`` ((value, label) pairs) is chosen; ``value_changed`` carries the user's choice only."""

    value_changed = Signal(str)

    def __init__(self, items: Iterable[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values: list[str] = []
        self._labels: list[str] = []
        self._enabled: list[bool] = []
        self._tips: list[str] = []
        self._markers: dict[str, str] = {}
        for value, label in items:
            self._values.append(str(value))
            self._labels.append(str(label))
            self._enabled.append(True)
            self._tips.append("")
        if len(self._values) < 2 or len(set(self._values)) != len(self._values):
            raise ValueError("a segmented choice needs two or more distinct values")
        self._index = 0
        self._hover = -1
        self._pressed = -1
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._say()

    # ---- value ----------------------------------------------------------------------------

    def values(self) -> tuple[str, ...]:
        return tuple(self._values)

    def labels(self) -> tuple[str, ...]:
        return tuple(self._labels)

    def value(self) -> str:
        return self._values[self._index]

    def set_value(self, value: str) -> None:
        """The shown choice, with no ``value_changed`` (a reload of the stored value is not a user's change). A value
        the choice does not have leaves the shown one."""
        if value in self._values:
            self._index = self._values.index(value)
            self._say()
            self.update()

    def _say(self) -> None:
        """What is chosen, for a screen reader: a painted control has no value of its own to tell."""
        self.setAccessibleDescription(f"{self._labels[self._index]}, {self._index + 1} of {len(self._labels)}")

    def set_item_enabled(self, value: str, enabled: bool, reason: str = "") -> None:
        """A choice a device cannot run is disabled with ``reason`` as its tooltip."""
        index = self._values.index(value)
        self._enabled[index] = bool(enabled)
        self._tips[index] = "" if enabled else str(reason)
        self.update()

    def set_item_tip(self, value: str, tip: str) -> None:
        self._tips[self._values.index(value)] = str(tip)

    def set_marker(self, value: str | None, tip: str = "") -> None:
        """Mark one choice (the recommended level) with a dot; ``None`` clears it."""
        self._markers = {} if value is None else {value: str(tip)}
        self.update()

    def marker(self) -> str | None:
        return next(iter(self._markers), None)

    def item_tip(self, value: str) -> str:
        index = self._values.index(value)
        parts = [self._tips[index]] if self._tips[index] else []
        if value in self._markers and self._markers[value]:
            parts.append(self._markers[value])
        return "\n".join(parts)

    def is_item_enabled(self, value: str) -> bool:
        return self._enabled[self._values.index(value)]

    # ---- geometry -------------------------------------------------------------------------

    def _bold(self) -> QFont:
        return emphasized_font(self.font())

    def _segment_width(self) -> float:
        """The least width every segment needs: the widest label (in the chosen font) and its padding."""
        metrics = QFontMetrics(self._bold())
        return max(metrics.horizontalAdvance(label) for label in self._labels) + 2 * _PAD

    def sizeHint(self) -> QSize:  # type: ignore[override]
        return QSize(int(self._segment_width() * len(self._labels)) + 2 * int(_BORDER + 0.5), HEIGHT)

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        # Every label but the first fits whole (the first is the inherited entry, the longest: it may elide).
        metrics = QFontMetrics(self._bold())
        least = max(metrics.horizontalAdvance(label) for label in self._labels[1:]) + 2 * _MIN_PAD
        return QSize(int(least * len(self._labels)) + 2 * int(_BORDER + 0.5), HEIGHT)

    def _segments(self) -> list[QRectF]:
        out, left = [], _BORDER
        for width in self._widths(max(1.0, self.width() - 2.0 * _BORDER)):
            out.append(QRectF(left, _BORDER, width, self.height() - 2 * _BORDER))
            left += width
        return out

    def _widths(self, inner: float) -> list[float]:
        """Equal shares of ``inner``, or for a label longer than its share what it needs and for the others equal shares
        of the rest. Where even that leaves one too little, equal shares, and the longest is elided."""
        metrics = QFontMetrics(self._bold())
        needs = [metrics.horizontalAdvance(label) + 2 * _MIN_PAD + (2 * _MARKER_GAP if value in self._markers else 0) + 1
                 for value, label in zip(self._values, self._labels)]
        each = inner / len(needs)
        long = [need for need in needs if need > each]
        if not long or len(long) == len(needs):
            return [each] * len(needs)
        rest = (inner - sum(long)) / (len(needs) - len(long))
        if rest < max(need for need in needs if need <= each):
            return [each] * len(needs)
        return [need if need > each else rest for need in needs]

    def _index_at(self, x: float, y: float) -> int:
        for index, rect in enumerate(self._segments()):
            if rect.contains(x, y):
                return index
        return -1

    # ---- input ----------------------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        index = self._index_at(event.position().x(), event.position().y())
        if index != self._hover:
            self._hover = index
            self.update()
        self.setCursor(Qt.CursorShape.PointingHandCursor if index >= 0 and self._enabled[index]
                       else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._index_at(event.position().x(), event.position().y())
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        index = self._index_at(event.position().x(), event.position().y())
        pressed, self._pressed = self._pressed, -1
        if event.button() == Qt.MouseButton.LeftButton and index >= 0 and index == pressed:
            self._choose(index)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
            return
        index = self._index + step
        while 0 <= index < len(self._values):
            if self._enabled[index]:
                self._choose(index)
                break
            index += step
        event.accept()

    def _choose(self, index: int) -> None:
        if not self._enabled[index] or index == self._index:
            return
        self._index = index
        self._say()
        self.update()
        self.value_changed.emit(self._values[index])

    def event(self, event) -> bool:  # type: ignore[override]
        if event.type() == QEvent.Type.ToolTip:
            index = self._index_at(event.pos().x(), event.pos().y())
            tip = (self.item_tip(self._values[index]) if index >= 0 else "") or self.toolTip()
            if tip:
                QToolTip.showText(event.globalPos(), tip, self)
            else:
                QToolTip.hideText()
            return True
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.EnabledChange, QEvent.Type.PaletteChange):
            self.update()      # a theme change reaches a painted control as a style change
        return super().event(event)

    # ---- painting -------------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = self.isEnabled()
        radius = settings_corner_radius(9.0, self.height() / 2.0)
        bounds = QRectF(self.rect())
        track = QPainterPath()
        track.addRoundedRect(bounds, radius, radius)
        fill = theme_color("control.mode.surface")
        painter.fillPath(track, fill)
        lay_raised(painter, self, bounds, radius, fill)
        inner = QPainterPath()
        inner_radius = max(0.0, radius - _BORDER)
        inner.addRoundedRect(bounds.adjusted(_BORDER, _BORDER, -_BORDER, -_BORDER), inner_radius, inner_radius)
        segments = self._segments()
        bold = self._bold()
        for index, rect in enumerate(segments):
            enabled = whole and self._enabled[index]
            selected = index == self._index
            hovered = index == self._hover and enabled and not selected
            if selected or hovered:
                surface = theme_color("control.mode.checked_surface" if selected else "control.mode.hover_surface")
                surface.setAlphaF(surface.alphaF() * (1.0 if whole else _DISABLED_ALPHA))
                body = QPainterPath()
                body.addRect(rect)
                painter.save()
                painter.setClipPath(inner)                      # one segment, clipped to the track's corners
                painter.fillPath(body, surface)
                lay_raised(painter, self, rect, 0.0, surface)
                painter.restore()
            if index > 0 and index != self._index and index - 1 != self._index:
                divider = theme_color("control.mode.border")
                divider.setAlphaF(divider.alphaF() * 0.4)
                painter.setPen(QPen(divider, 1.0))
                painter.drawLine(QPointF(rect.left(), rect.top() + 7), QPointF(rect.left(), rect.bottom() - 7))
            ink = (mode_ink("checked") if selected else mode_ink("hover") if hovered
                   else theme_color("control.mode.text" if enabled else "control.mode.disabled_text"))
            if selected:
                ink.setAlphaF(ink.alphaF() * (1.0 if enabled else _DISABLED_ALPHA))
            painter.setFont(bold if selected else self.font())
            painter.setPen(ink)
            marked = self._values[index] in self._markers
            room = int(rect.width() - 2 * _MIN_PAD - (2 * _MARKER_GAP if marked else 0))
            shown = QFontMetrics(painter.font()).elidedText(self._labels[index], Qt.TextElideMode.ElideRight, room)
            painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), shown)
            if marked:
                text_width = QFontMetrics(painter.font()).horizontalAdvance(shown)
                paint_marker_dot(painter, rect.center().x() + text_width / 2.0, rect.center().y(), ink)
        outline = theme_color("control.mode.border")
        if not whole:
            outline.setAlphaF(outline.alphaF() * _DISABLED_ALPHA)
        painter.setPen(QPen(outline, _BORDER))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(rounded_border_path(bounds, _BORDER, radius))
        if self.hasFocus():
            painter.setPen(QPen(theme_color("control.mode.checked_border"), 2.0))
            painter.drawPath(rounded_border_path(bounds, 2.0, radius))
        painter.end()


__all__ = ["HEIGHT", "SegmentedChoice", "mode_ink", "paint_marker_dot"]
