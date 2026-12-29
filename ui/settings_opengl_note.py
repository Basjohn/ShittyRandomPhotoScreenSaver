"""A start that fell back to OpenGL says so at the top of Settings, never silently (operator, 29 Dec).

One quiet button in the title bar, beside the window's own: the words, the reason in its tooltip, and a click goes to the
Graphics Backend row by the search box's way there. It stands as long as the window is open. It is not made where OpenGL was
asked for, nor on Vulkan. It stores nothing and runs no timer.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from ui.settings_search_index import Entry, Target
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs import shared_styles
from ui.widgets.continuous_border import theme_color
from ui.widgets.shader_strip import PLATE_HEIGHT, ROOM, WORDS_STYLE, paint_plate, plate_radius, plate_rect

_WORDS = "Running on OpenGL"
_SIDE = 18                      # the words' room on the plate, the strip's own
_ROW = Entry("Graphics Backend", ("Display", "Quality"), Target("display", {"section": "quality"}, "render_backend_combo"))


def say_if_on_opengl(dialog: Any) -> None:
    from rendering.quick.bootstrap import active_quick_backend

    running = active_quick_backend()
    if running.fell_back:
        dialog.title_bar.add_status(OpenGLNote(dialog, running.reason))


class OpenGLNote(QPushButton):
    """Drawn as the strip beside it is (``ui/widgets/shader_strip.py``)."""

    def __init__(self, dialog: Any, reason: str) -> None:
        super().__init__(_WORDS, dialog.title_bar)
        self._search = dialog.search_box
        self.setObjectName("openglNote")                        # casts no shadow (``control_shadow``): its plate has one
        self.setToolTip(shared_styles.wrapped_tooltip(
            f"This start runs on OpenGL: {reason}. The next start tries Vulkan again. Click to go to the setting."))
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        shared_styles.bind_shared_styles(self, base_style="", trailing_style=lambda: f"QPushButton {{ {WORDS_STYLE} }}")
        QWidget.setTabOrder(dialog.title_bar.close_btn, self)
        self._search.installEventFilter(self)
        self.clicked.connect(self._lead)

    def _lead(self) -> None:
        self._search.go_to(_ROW)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        """Guided Setup stands in place of the pages: there is no row to go to meanwhile."""
        if watched is self._search and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            self.setEnabled(event.type() == QEvent.Type.Show)
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
        return super().eventFilter(watched, event)

    def sizeHint(self) -> QSize:  # noqa: N802
        self.ensurePolished()
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 2 * (ROOM + _SIDE) + 2, PLATE_HEIGHT + 2 * ROOM)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Where the bar has no room, its words are cut before the window's buttons are."""
        return QSize(2 * ROOM + PLATE_HEIGHT, self.sizeHint().height())

    def focus_body(self) -> tuple[QRectF, float]:
        body = plate_rect(self)
        return body, plate_radius(body)

    def hitButton(self, at: QPoint) -> bool:  # noqa: N802
        return plate_rect(self).contains(at)                    # beside the plate is the bar, which moves the window

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange, QEvent.Type.PaletteChange):
            self.updateGeometry()
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        state = "checked" if self.isDown() else "hover" if self.underMouse() and self.isEnabled() else ""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_plate(painter, self, theme_color(f"control.mode.{state}_surface" if state else "control.mode.surface"))
        painter.setPen(QColor(*get_active_settings_theme().mode_state_ink(state).as_tuple()) if state
                       else theme_color("control.mode.text"))
        words = plate_rect(self).adjusted(_SIDE, 0, -_SIDE, 0)
        painter.drawText(words, Qt.AlignmentFlag.AlignCenter,
                         self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, int(words.width()) + 1))


__all__ = ["OpenGLNote", "say_if_on_opengl"]
