"""The strip in Settings' title bar that says Visualizers are being prepared: what for, how far, Pause and Go On.

It stands in the bar's free room between the title and the window's buttons, so it covers and moves nothing, and Guided
Setup, which replaces the pages below the bar, shows the same one. It fades in and out as a whole and is gone when nothing
is left. It is drawn like the buttons below it: the mode controls' surface and outline, so that it reads on clear glass too,
and their cast, as far as the bar has room. Nothing in it changes its place or its width from state to state. It only shows a ``StripState``; ``ui/settings_preparation.py`` knows what is so. A press on it
that is not on its button is the bar's, which moves the window.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.tabs import shared_styles
from ui.widgets import control_shadow
from ui.widgets.continuous_border import rounded_border_path, theme_color
from ui.widgets.material_relief import lay_raised

FADE_MS = 400
_BAR_HEIGHT = 6
PLATE_HEIGHT = 36
_TOP = 9                        # in Settings' 52 pixels: level with the window's buttons, clear of its edge
ROOM = 8                        # round the plate, for its cast
_BORDER = 2.0
_HOLLOW = 1.25
_HOLLOW_ALPHA = 0.6
_BUTTON_HEIGHT = 24
_BUTTON_PADDING = 13
#: How words on a plate of the title bar are set.
WORDS_STYLE = ("font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif'; font-size: 13px; font-weight: 500;"
               " background: transparent;")


def plate_rect(widget: QWidget) -> QRectF:
    """What is seen of ``widget``, a plate in the title bar, but for its cast."""
    return QRectF(ROOM, _TOP, widget.width() - 2 * ROOM, PLATE_HEIGHT)


def plate_radius() -> float:
    """The corners of Settings' buttons (operator, 29 Dec: rounder ones stick out)."""
    return settings_corner_radius(8.0, 15.0)


def paint_plate(painter: QPainter, widget: QWidget, fill: QColor) -> None:
    """The mode controls' surface and outline, and their cast as far as the bar has room."""
    bounds = plate_rect(widget)
    radius = plate_radius()
    cast = control_shadow.PILL_BUTTON_SHADOW
    offset = QPointF(min(ROOM, max(-ROOM, cast.offset.x())),
                     min(2 * ROOM - _TOP, max(-_TOP / 2.0, cast.offset.y())))
    painter.fillPath(control_shadow.cast_shadow_path(bounds, radius, offset), cast.color)
    body = QPainterPath()
    body.addRoundedRect(bounds, radius, radius)
    painter.fillPath(body, fill)
    lay_raised(painter, widget, bounds, radius, fill)
    painter.setPen(QPen(theme_color("control.mode.border"), _BORDER))
    painter.drawPath(rounded_border_path(bounds, _BORDER, radius))


class StripState(NamedTuple):
    text: str
    button: str                 # "" where nothing can be chosen
    done_ms: float
    left_ms: float
    tip: str = ""


class _Bar(QWidget):
    """A hollow capsule, filled from the left as far as the work is done."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._share = 0.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(120, _BAR_HEIGHT)

    @property
    def share(self) -> float:
        return self._share

    def set_share(self, share: float) -> None:
        share = min(1.0, max(0.0, share))
        if share != self._share:
            self._share = share
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        whole = QRectF(self.rect())
        capsule = QPainterPath()
        capsule.addRoundedRect(whole, whole.height() / 2.0, whole.height() / 2.0)
        done = QRectF(whole)
        done.setWidth(whole.width() * self._share)
        filled = theme_color("control.mode.checked_border")
        filled.setAlpha(255)
        painter.save()
        painter.setClipRect(done)
        painter.fillPath(capsule, filled)
        painter.restore()
        hollow = theme_color("control.mode.text")
        hollow.setAlphaF(hollow.alphaF() * _HOLLOW_ALPHA)
        painter.setPen(QPen(hollow, _HOLLOW))
        painter.drawPath(rounded_border_path(whole, _HOLLOW, whole.height() / 2.0))


def _button_style() -> str:
    colour = shared_styles._theme_qss_color
    ink = shared_styles.render_qss_color(shared_styles._SETTINGS_THEME.mode_state_ink("hover"))
    return (f"QPushButton {{ background-color: transparent; color: {colour('control.mode.text')};"
            f" border: 1px solid {colour('control.mode.border')}; border-radius: {shared_styles._corner(4, 10)};"
            f" padding: 0px; margin: 0px; min-height: {_BUTTON_HEIGHT - 2}px; max-height: {_BUTTON_HEIGHT - 2}px;"
            " font-size: 13px; font-weight: 600; }"
            f"QPushButton:hover {{ background-color: {colour('control.mode.hover_surface')}; color: {ink}; }}"
            f"QPushButton:pressed {{ background-color: {colour('control.mode.checked_surface')}; }}")


class ShaderStrip(QWidget):
    button_clicked = Signal()

    def __init__(self, parent: QWidget, texts: Iterable[str] = (), buttons: Iterable[str] = ()) -> None:
        """``texts`` and ``buttons``: all it may come to say. It has room for the longest of each from the start."""
        super().__init__(parent)
        self.setObjectName("shaderStrip")
        self._texts, self._buttons = tuple(texts), tuple(buttons)
        self._began_at = 0.0                    # what was done when it came: the bar begins empty
        self._state: StripState | None = None
        self.text = QLabel(self)
        self.text.setObjectName("shaderStripText")
        shared_styles.mark_label_annotation(self.text)
        shared_styles.bind_shared_styles(
            self.text, base_style="",
            trailing_style=lambda: f"color: {shared_styles._theme_qss_color('control.mode.text')}; {WORDS_STYLE}")
        self.bar = _Bar(self)
        self.button = QPushButton(self)
        self.button.setObjectName("shaderStripButton")          # casts no shadow (``control_shadow``): it lies in a plate
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = self.button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)                    # without it the bar would grow and its progress jump
        self.button.setSizePolicy(policy)
        shared_styles.bind_shared_styles(self.button, base_style="", trailing_style=_button_style)
        self.button.clicked.connect(self.button_clicked)
        words = QVBoxLayout()
        words.setContentsMargins(0, 0, 0, 2)                   # the letters' own room above, the same below the bar
        words.setSpacing(2)
        words.addStretch()
        words.addWidget(self.text)
        words.addWidget(self.bar)
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(ROOM + 18, _TOP, ROOM + 8, 2 * ROOM - _TOP)
        row.setSpacing(14)
        row.addLayout(words, 1)
        row.addWidget(self.button, 0, Qt.AlignmentFlag.AlignVCenter)
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(FADE_MS)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._fade.valueChanged.connect(self._opacity.setOpacity)
        self._fade.finished.connect(self._faded)
        self._fit()
        self.setVisible(False)

    def _fit(self) -> None:
        def widest(widget: QWidget, texts: tuple[str, ...]) -> int:
            widget.ensurePolished()
            return max((widget.fontMetrics().horizontalAdvance(text) for text in texts), default=0)

        margins = self.layout().contentsMargins()
        self.button.setFixedSize(widest(self.button, self._buttons) + 2 * _BUTTON_PADDING, _BUTTON_HEIGHT)
        self.setFixedSize(margins.left() + widest(self.text, self._texts) + 2 + self.layout().spacing()
                          + self.button.width() + margins.right(), PLATE_HEIGHT + 2 * ROOM)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange, QEvent.Type.PaletteChange):
            self._fit()
            self.update()                       # a theme change reaches a painted control as a style change
            self.bar.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_plate(painter, self, theme_color("control.mode.surface"))

    @property
    def plate(self) -> QRectF:
        """What is seen of it but for its cast."""
        return plate_rect(self)

    @property
    def state(self) -> StripState | None:
        """What it says; None: nothing, and it is gone or going."""
        return self._state

    def show_state(self, state: StripState | None) -> None:
        if state == self._state:
            return
        before, self._state = self._state, state
        if state is None:
            self.bar.set_share(1.0)
            self._fade_to(0.0)
            return
        if before is None:
            self._began_at = state.done_ms
            self.setVisible(True)
            self._fade_to(1.0)
        whole = state.done_ms - self._began_at + state.left_ms
        self.bar.set_share((state.done_ms - self._began_at) / whole if whole > 0.0 else 0.0)
        if self.text.text() != state.text:
            self.text.setText(state.text)
        self.setToolTip(state.tip)
        self.setAccessibleName(state.text)
        self.button.setText(state.button)
        self.button.setVisible(bool(state.button))

    def _fade_to(self, opacity: float) -> None:
        self._fade.stop()
        self._opacity.setEnabled(True)
        self._fade.setStartValue(self._opacity.opacity())
        self._fade.setEndValue(opacity)
        self._fade.start()

    def _faded(self) -> None:
        if self._state is None:
            self.setVisible(False)
        else:
            self._opacity.setEnabled(False)                     # drawn directly again: sharp text, no copy a repaint
