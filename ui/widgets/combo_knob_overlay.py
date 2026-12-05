"""Self-contained overlay that paints the StyledComboBox knob crisply at runtime."""
from __future__ import annotations

from typing import Literal

from PySide6.QtCore import QObject, QEvent, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget
from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.weak_widget_slot import WeakWidgetSlot

KnobState = Literal["normal", "hover", "pressed", "disabled"]


class ComboKnobOverlay(QWidget):
    """Paints a single circular indicator matching the spinbox dots."""

    # The combo keeps the controller (``_knob_overlay``) and the controller keeps this overlay, so a
    # strong host reference would leave a parentless combo to the cycle collector (``WeakWidgetSlot``).
    _host = WeakWidgetSlot()

    _SPINBOX_DOT_DIAMETER = 10.0
    _DOT_SCALE = 1.2  # 20% larger than spinbox dots
    _DOT_DIAMETER = _SPINBOX_DOT_DIAMETER * _DOT_SCALE
    _RIGHT_PADDING = 14.0
    _VERTICAL_MARGIN = 3.0
    _MIN_CLEARANCE = 2.0
    _CLIP_GUARD = 1.0  # pixel padding so antialiased edge never hits widget bounds

    def __init__(self, host: QWidget) -> None:
        parent = host.window() if host.window() is not None else host
        super().__init__(parent)
        self._host = host
        self._state: KnobState = "normal"
        self._paint_rect = QRectF()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_state(self, state: KnobState) -> None:
        if state == self._state:
            return
        self._state = state
        self.update()

    def set_paint_rect(self, rect: QRectF) -> None:
        if rect == self._paint_rect:
            return
        self._paint_rect = rect
        self.update()

    # ------------------------------------------------------------------
    # QWidget overrides
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        if self._paint_rect.isEmpty():
            return

        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform,
            True,
        )
        self._paint_custom_knob(painter, self._paint_rect)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _paint_custom_knob(self, painter: QPainter, rect: QRectF) -> None:
        if rect.isEmpty():
            return

        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform,
            True,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._resolve_color())
        painter.drawEllipse(rect)

    def _resolve_color(self) -> QColor:
        host = getattr(self, "_host", None)
        # Opt-in tool-local colour override: Foundries preview selected themes
        # without changing SRPSS's active application theme.
        key = {"normal": "Normal", "hover": "Hover", "pressed": "Pressed", "disabled": "Disabled"}
        state = self._state if host is not None and host.isEnabled() else "disabled"
        authored = host.property(f"previewKnob{key[state]}") if host is not None else None
        if isinstance(authored, str) and QColor(authored).isValid():
            return QColor(authored)
        role = "surface" if state == "normal" else state + "_surface"
        return QColor(*get_active_settings_theme().color("control.stepper." + role).as_tuple())


class ComboKnobController(QObject):
    """Attaches the overlay to any combobox-like widget and keeps it in sync."""

    # Held weakly: the host keeps this controller as an attribute (see ``ComboKnobOverlay._host``).
    _host = WeakWidgetSlot()

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self._host = host
        self._overlay = ComboKnobOverlay(host)
        self._overlay.show()
        self._hovered = False
        self._pressed = False
        host.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        host.installEventFilter(self)
        self._position_overlay()
        self._update_state()

    # ------------------------------------------------------------------
    # Event handling
    # ------------------------------------------------------------------
    def eventFilter(self, watched, event):  # type: ignore[override]
        # A late Qt event can reach this override after Python-side teardown has
        # cleared the tracked host (terminal Exit / Settings teardown). Read the
        # host through a guarded local reference so the override can never raise
        # during retirement.
        host = getattr(self, "_host", None)
        if host is None or watched is not host:
            return super().eventFilter(watched, event)

        etype = event.type()
        if etype == QEvent.Type.Resize:
            self._position_overlay()
        elif etype == QEvent.Type.HoverEnter:
            self._hovered = True
            self._update_state()
        elif etype == QEvent.Type.HoverLeave:
            self._hovered = False
            self._update_state()
        elif etype == QEvent.Type.FocusIn:
            self._hovered = True
            self._update_state()
        elif etype == QEvent.Type.FocusOut:
            self._hovered = False
            self._pressed = False
            self._update_state()
        elif etype == QEvent.Type.EnabledChange:
            self._pressed = False
            self._update_state()
        elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._update_state()
        elif etype == QEvent.Type.MouseButtonRelease:
            self._pressed = False
            self._update_state()
        elif etype == QEvent.Type.Hide:
            self._overlay.hide()
        elif etype == QEvent.Type.Show:
            self._overlay.show()
            self._position_overlay()
            self._update_state()

        return super().eventFilter(watched, event)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _position_overlay(self) -> None:
        host = self._host
        if host is None or not host.isVisible():
            return

        host_rect: QRect = host.rect()
        if host_rect.height() <= 0:
            return

        diameter = min(
            self._overlay._DOT_DIAMETER,
            host_rect.height() - (self._overlay._VERTICAL_MARGIN * 2),
        )
        diameter = max(8.0, diameter)  # guard for very small combos

        # Centred on the visible body (the widget is taller than its drawn pill by the style's margins). It used to
        # be the widget's centre less an offset guessed from the width, which left the dot about 2 px low on a
        # narrow combo and 1 px high on a wide one.
        from ui.widgets.control_shadow import visible_body
        body = visible_body(host)
        x_host = host_rect.width() - diameter - self._overlay._RIGHT_PADDING
        y_host = body.top() + (body.height() - diameter) / 2

        parent = self._overlay.parentWidget()
        if parent is None:
            return

        host_top_left: QPoint = host.mapTo(parent, QPoint(0, 0))
        x = host_top_left.x() + x_host
        y = host_top_left.y() + y_host

        geom = QRectF(x, y, diameter, diameter)
        guard = self._overlay._CLIP_GUARD
        self._overlay.setGeometry(
            int(round(geom.x() - guard)),
            int(round(geom.y() - guard)),
            max(1, int(round(geom.width() + guard * 2))),
            max(1, int(round(geom.height() + guard * 2))),
        )
        self._overlay.set_paint_rect(QRectF(guard, guard, geom.width(), geom.height()))
        self._overlay.raise_()

    def _update_state(self) -> None:
        host = self._host
        if host is None:
            return
        if not host.isEnabled():
            state: KnobState = "disabled"
        elif self._pressed:
            state = "pressed"
        elif self._hovered:
            state = "hover"
        else:
            state = "normal"
        self._overlay.set_state(state)


__all__ = ["ComboKnobController"]
