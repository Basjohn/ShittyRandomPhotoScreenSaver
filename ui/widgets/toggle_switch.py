"""The Settings on/off switch: a painted track and knob for a setting with only two states.

A combobox for On/Off hides the value behind a click; this shows it. The track, knob and outline take the Settings
theme's mode-control tokens (``control.mode.*``), the outline is stroked as one continuous path so it stays seam-free on
translucent themes (``ui/widgets/continuous_border.py``), and the knob takes the mode control's text / checked ink, so
it contrasts with the track in a light theme as in a dark one. An optional label is drawn at the left and the whole
widget is the click target (a switch in a row is the row's control, not a small target at its end).
"""
from __future__ import annotations

from PySide6.QtCore import Property, QEvent, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ui.widgets.continuous_border import rounded_border_path, theme_color

TRACK_SIZE = (42, 22)
_BORDER = 1.5
_KNOB_MARGIN = 3.5
_LABEL_GAP = 14
_SLIDE_MS = 110
_DISABLED_ALPHA = 0.45


def _faded(color: QColor, scale: float) -> QColor:
    faded = QColor(color)
    faded.setAlphaF(faded.alphaF() * scale)
    return faded


class ToggleSwitch(QAbstractButton):
    """A checkable switch; ``toggled`` (Qt's) carries the user's change, ``set_on`` moves it without a signal."""

    changed = Signal(bool)          # the user's change only (a click or the space key)

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding if text else QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._slide = 0.0                       # 0 = knob at the off end, 1 = at the on end
        self._animation = QPropertyAnimation(self, b"slide", self)
        self._animation.setDuration(_SLIDE_MS)
        self.toggled.connect(self._follow)
        self.clicked.connect(lambda _checked=False: self.changed.emit(self.isChecked()))

    # ---- value ----------------------------------------------------------------------------

    def is_on(self) -> bool:
        return self.isChecked()

    def set_on(self, on: bool) -> None:
        """The shown value, with no ``changed`` (a reload of the stored value is not a user's change)."""
        previous = self.blockSignals(True)
        try:
            self.setChecked(bool(on))
        finally:
            self.blockSignals(previous)
        self._animation.stop()
        self._set_slide(1.0 if self.isChecked() else 0.0)

    def _follow(self, on: bool) -> None:
        target = 1.0 if on else 0.0
        if not self.isVisible():
            self._set_slide(target)
            return
        self._animation.stop()
        self._animation.setStartValue(self._slide)
        self._animation.setEndValue(target)
        self._animation.start()

    def _get_slide(self) -> float:
        return self._slide

    def _set_slide(self, value: float) -> None:
        self._slide = float(value)
        self.update()

    slide = Property(float, _get_slide, _set_slide)

    # ---- geometry -------------------------------------------------------------------------

    def _track_rect(self) -> QRectF:
        width, height = TRACK_SIZE
        top = (self.height() - height) / 2.0
        left = self.width() - width if self.text() else (self.width() - width) / 2.0
        return QRectF(left, top, width, height)

    def sizeHint(self) -> QSize:  # type: ignore[override]
        width, height = TRACK_SIZE
        text_width = QFontMetrics(self.font()).horizontalAdvance(self.text()) + _LABEL_GAP if self.text() else 0
        return QSize(text_width + width, max(height + 6, QFontMetrics(self.font()).height() + 6))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]
        return self.sizeHint()

    # ---- painting -------------------------------------------------------------------------

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.EnabledChange, QEvent.Type.PaletteChange):
            self.update()      # a theme change reaches a painted control as a style change

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        fade = 1.0 if enabled else _DISABLED_ALPHA
        track = self._track_rect()
        radius = track.height() / 2.0
        # The mode control's pairs: its checked fill and ink, and its resting fill and text, are held readable against
        # each other by the theme's own projection, so the knob always contrasts with its track.
        off_fill, on_fill = theme_color("control.mode.surface"), theme_color("control.mode.checked_surface")
        off_edge, on_edge = theme_color("control.mode.border"), theme_color("control.mode.checked_border")
        off_knob, on_knob = theme_color("control.mode.text"), _ink_checked()
        mix = self._slide
        fill = _blend(off_fill, on_fill, mix)
        edge = _blend(off_edge, on_edge, mix)
        if self.underMouse() and enabled:
            edge = _blend(edge, theme_color("control.mode.checked_border"), 0.5)
        body = QPainterPath()
        body.addRoundedRect(track, radius, radius)
        painter.fillPath(body, _faded(fill, fade))
        painter.setPen(QPen(_faded(edge, fade), _BORDER))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(rounded_border_path(track, _BORDER, radius))

        knob_d = track.height() - 2 * _KNOB_MARGIN
        travel = track.width() - knob_d - 2 * _KNOB_MARGIN
        knob = QRectF(track.left() + _KNOB_MARGIN + travel * mix, track.top() + _KNOB_MARGIN, knob_d, knob_d)
        knob_color = _blend(off_knob, on_knob, mix)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_faded(knob_color, fade))
        painter.drawEllipse(knob)
        if self.hasFocus():
            ring = rounded_border_path(track.adjusted(-2, -2, 2, 2), 1.5, radius + 2)
            painter.setPen(QPen(_faded(theme_color("control.mode.checked_border"), fade), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(ring)
        if self.text():
            painter.setPen(theme_color("control.checkbox.text") if enabled else theme_color("text.disabled"))
            label = QRectF(0, 0, track.left() - _LABEL_GAP, self.height())
            painter.drawText(label, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                             QFontMetrics(self.font()).elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                                                  int(label.width())))
        painter.end()


def _ink_checked() -> QColor:
    from ui.settings_theme_runtime import get_active_settings_theme

    return QColor(*get_active_settings_theme().mode_state_ink("checked").as_tuple())


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t), round(a.alpha() + (b.alpha() - a.alpha()) * t))


__all__ = ["TRACK_SIZE", "ToggleSwitch"]
