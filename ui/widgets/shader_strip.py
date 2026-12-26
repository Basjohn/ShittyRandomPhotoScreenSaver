"""The strip in Settings' title bar that says Visualizers are being prepared: what for, how far, Pause and Go On.

It stands in the bar's free room between the title and the window's buttons, so it covers and moves nothing, and Guided
Setup, which replaces the pages below the bar, shows the same one. It fades in and out as a whole and is gone when nothing
is left. It is drawn like the load pill (``ui/widgets/load_pill.py``): the mode controls' surface and border, so that it
reads on clear glass too. It only shows a ``StripState``; ``ui/settings_preparation.py`` knows what is so. A press on it
that is not on its button is the bar's, which moves the window.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from core.settings.surface_borders import settings_corner_radius
from ui.tabs import shared_styles
from ui.widgets.continuous_border import rounded_border_path, theme_color

FADE_MS = 400
_BAR_HEIGHT = 6
_HEIGHT = 42
_BORDER = 1.5
_HOLLOW = 1.25
_HOLLOW_ALPHA = 0.6
_BUTTON = QSize(66, 26)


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
            f" border: 1px solid {colour('control.mode.border')}; border-radius: {shared_styles._corner(12, 13)};"
            f" padding: 0px; margin: 0px; min-height: {_BUTTON.height() - 2}px; max-height: {_BUTTON.height() - 2}px;"
            " font-size: 13px; font-weight: 600; }"
            f"QPushButton:hover {{ background-color: {colour('control.mode.hover_surface')}; color: {ink}; }}"
            f"QPushButton:pressed {{ background-color: {colour('control.mode.checked_surface')}; }}")


class ShaderStrip(QWidget):
    button_clicked = Signal()

    def __init__(self, parent: QWidget, texts: Iterable[str] = ()) -> None:
        """``texts``: all it may come to say; it is as wide as the longest from the start and never changes its width."""
        super().__init__(parent)
        self.setObjectName("shaderStrip")
        self._texts = tuple(texts)
        self._began_at = 0.0                    # what was done when it came: the bar begins empty
        self._state: StripState | None = None
        self.text = QLabel(self)
        self.text.setObjectName("shaderStripText")
        shared_styles.mark_label_annotation(self.text)
        shared_styles.bind_shared_styles(
            self.text, base_style="",
            trailing_style=lambda: f"color: {shared_styles._theme_qss_color('control.mode.text')};"
                                   "font-family: 'Jost', 'Segoe UI', 'Arial', 'Sans Serif';"
                                   "font-size: 13px; font-weight: 500; background: transparent;")
        self.bar = _Bar(self)
        self.button = QPushButton(self)
        self.button.setObjectName("shaderStripButton")          # casts no shadow (``control_shadow``): it lies in a plate
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedSize(_BUTTON)
        shared_styles.bind_shared_styles(self.button, base_style="", trailing_style=_button_style)
        self.button.clicked.connect(self.button_clicked)
        words = QVBoxLayout()
        words.setContentsMargins(0, 0, 0, 2)
        words.setSpacing(3)
        words.addStretch()
        words.addWidget(self.text)
        words.addWidget(self.bar)
        words.addStretch()
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 0, 10, 0)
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
        self.text.ensurePolished()
        metrics, margins = self.text.fontMetrics(), self.layout().contentsMargins()
        widest = max((metrics.horizontalAdvance(text) for text in self._texts), default=0)
        self.setFixedSize(margins.left() + widest + 2 + self.layout().spacing() + _BUTTON.width() + margins.right(), _HEIGHT)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange, QEvent.Type.PaletteChange):
            self._fit()
            self.update()                       # a theme change reaches a painted control as a style change
            self.bar.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect())
        radius = settings_corner_radius(bounds.height() / 2.0, bounds.height() / 2.0)
        body = QPainterPath()
        body.addRoundedRect(bounds, radius, radius)
        painter.fillPath(body, theme_color("control.mode.surface"))
        painter.setPen(QPen(theme_color("control.mode.border"), _BORDER))
        painter.drawPath(rounded_border_path(bounds, _BORDER, radius))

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
