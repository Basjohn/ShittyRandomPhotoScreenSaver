"""
Settings Dialog for screensaver configuration.

Features gorgeous UI with:
- Custom title bar (no native window border)
- Drop shadow effect
- Resizable window
"""
import sys
import time
import os
import weakref
from functools import partial
from typing import Dict, Optional, Any
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QPushButton,
    QLabel, QStackedWidget, QGraphicsDropShadowEffect, QSizeGrip,
    QFileDialog, QMenu, QScrollArea, QStyle, QStyleOptionButton,
    QStylePainter,
)
from PySide6.QtCore import Qt, QPoint, QRect, QRectF, Signal, QEvent, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QGuiApplication, QPainterPath

from core.logging.logger import get_log_dir, get_logger, is_perf_metrics_enabled
from core.build_profile import is_diagnostic_build
from core.settings.settings_manager import SettingsManager
from core.settings.capability_activation import is_widget_family_activated
from core.settings.surface_borders import settings_corner_radius
from core.threading.manager import ThreadManager
from core.settings.visualizer_preset_transfer import (
    export_visualizer_presets_zip,
    import_visualizer_preset_json_files,
    import_visualizer_presets_archive,
    import_visualizer_presets_folder,
)
from core.product import current_product
from core.windows.secure_url_launcher import open_url
from ui.settings_tabs import (
    settings_tab_descriptor,
    settings_tab_descriptors,
    settings_tab_pill,
)
from ui.styled_popup import StyledPopup
from ui.tabs import shared_styles
from ui.widgets.control_shadow import (
    apply_shadows_to_existing,
    apply_shadows_to_inputs,
    watchers_rest,
)
from ui.widgets.keyboard_focus import show_keyboard_focus
from ui.widgets.window_button import WindowButton
from ui.settings_theme import TAB_BUTTON_MARGIN
from ui.widgets.material_relief import lay_raised
from ui.settings_menu_style import build_settings_menu_stylesheet
from ui.settings_theme_runtime import (
    get_active_settings_theme,
    subscribe_settings_theme,
)
from ui.settings_theme_spec import SettingsThemeSpec
from ui.settings_launch_targets import resolve_settings_launch_target
from ui.settings_opengl_note import say_if_on_opengl
from ui.settings_unseen import bring_up_to_date, waits_unseen
from ui.settings_window_placement import settle_settings_rect
from ui.theme_typography import apply_settings_typography

logger = get_logger(__name__)
# One [PLATFORM] announcement per process for the non-Windows material underlay.
_MATERIAL_UNDERLAY_ANNOUNCED = False


def _record_diagnostic_stage(stage: str, **fields: object) -> None:
    """Record native Settings presentation boundaries only for diagnostics."""

    if not is_diagnostic_build():
        return
    from core.logging.crash_capture import record_diagnostic_stage

    record_diagnostic_stage(stage, **fields)

_SETTINGS_THEME = get_active_settings_theme()
_LIVE_SETTINGS_DIALOGS: weakref.WeakSet = weakref.WeakSet()


def _theme_qcolor(
    token: str,
    theme: SettingsThemeSpec | None = None,
) -> QColor:
    """Convert one semantic Settings theme colour into Qt's QColor."""

    resolved_theme = theme or _SETTINGS_THEME
    value = resolved_theme.color(token)
    return QColor(*value.as_tuple())


# Fragile rounded-edge geometry remains renderer-owned by design: the rounded
# outer border is the window's silhouette and everything outside it is left
# see-through. The geometry and the painter live in ui/settings_window_edge.py,
# shared with the Studio's frameless window.
from ui.settings_window_edge import (  # noqa: E402
    SETTINGS_OUTER_BORDER_WIDTH,
    SETTINGS_OUTER_CORNER_RADIUS,
    ForgedWindowEdgeOverlay,
    paint_material_underlay,
)

# Settings-only refinement; the Studio's shared edge retains its original
# 4.0 logical-pixel stroke and 6.5 radius.
SETTINGS_DIALOG_BORDER_WIDTH = SETTINGS_OUTER_BORDER_WIDTH + 1.25
SETTINGS_DIALOG_CORNER_RADIUS = SETTINGS_OUTER_CORNER_RADIUS - 0.25
SETTINGS_OUTER_BORDER_COLOR = _theme_qcolor("chrome.outer_border")


def _dialog_corner_radius() -> float:
    """The window's corner radius: rounder while Borderless Settings is on (one source: surface_borders)."""
    return settings_corner_radius(SETTINGS_DIALOG_CORNER_RADIUS)


# Four invisible resize grips sit just inside the rounded border (logical px).
SETTINGS_SIZE_GRIP_INSET = 4


def _settings_count_text(count: int) -> str:
    return "1 setting" if count == 1 else f"{count} settings"


def _install_settings_dialog_theme(theme: SettingsThemeSpec) -> None:
    """Install live shell colours without altering the edge geometry."""

    global _SETTINGS_THEME
    global SETTINGS_OUTER_BORDER_COLOR

    _SETTINGS_THEME = theme
    SETTINGS_OUTER_BORDER_COLOR = _theme_qcolor("chrome.outer_border", theme)


class CustomTitleBar(QWidget):
    """Custom title bar for frameless window."""
    
    # Signals
    close_clicked = Signal()
    minimize_clicked = Signal()
    maximize_clicked = Signal()
    
    def __init__(self, parent: Optional[QWidget] = None):
        """
        Initialize custom title bar.
        
        Args:
            parent: Parent widget
        """
        super().__init__(parent)
        
        self._drag_pos = QPoint()
        self._dragging = False
        self._did_drag = False
        self._setup_ui()
        
    def _setup_ui(self) -> None:
        """Setup title bar UI."""
        self.setFixedHeight(40)
        self.setObjectName("customTitleBar")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)
        
        # Title
        self.title_label = QLabel("SRPSS SETTINGS")
        self.title_label.setObjectName("titleBarLabel")
        title_font = QFont("Jost", 15)
        title_font.setFamilies(["Jost", "Segoe UI", "Arial", "Sans Serif"])
        title_font.setWeight(QFont.Weight.Bold)
        self.title_label.setFont(title_font)
        # Subtle drop shadow so the title reads crisply against bright
        # backgrounds without overwhelming the frame shadow.
        title_shadow = QGraphicsDropShadowEffect(self)
        title_shadow.setBlurRadius(8)
        title_shadow.setOffset(0, 1)
        title_shadow.setColor(QColor(100, 100, 100, 70))
        self.title_label.setGraphicsEffect(title_shadow)
        
        # Buttons
        self.minimize_btn = WindowButton("minimize")
        self.minimize_btn.clicked.connect(self.minimize_clicked.emit)
        self.maximize_btn = WindowButton("maximize")
        self.maximize_btn.clicked.connect(self.maximize_clicked.emit)
        self.close_btn = WindowButton("close")
        self.close_btn.clicked.connect(self.close_clicked.emit)

        # Layout
        layout.addWidget(self.title_label)
        layout.addStretch()
        # In the middle of the title's capitals, which stand a pixel below the bar's own.
        self._buttons = QHBoxLayout()
        self._buttons.setContentsMargins(0, 2, 0, 0)
        self._buttons.setSpacing(layout.spacing())
        for button in (self.minimize_btn, self.maximize_btn, self.close_btn):
            self._buttons.addWidget(button)
        layout.addLayout(self._buttons)

    def add_button(self, button: WindowButton) -> None:
        """Left of the window's own buttons, as one of them."""
        self._buttons.insertWidget(0, button)
        QWidget.setTabOrder(button, self.minimize_btn)

    def add_status(self, widget: QWidget) -> None:
        """Into the free room left of the window's buttons and of what was put there before, which stay where they are."""
        self.layout().insertWidget(2, widget, 0, Qt.AlignmentFlag.AlignVCenter)      # behind the title and the free room

    def mousePressEvent(self, event):
        """Handle mouse press for window dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            self._dragging = True
            self._did_drag = False
            event.accept()

    def mouseMoveEvent(self, event):
        """Handle mouse move for window dragging."""
        if self._dragging and event.buttons() == Qt.MouseButton.LeftButton:
            position = event.globalPosition().toPoint() - self._drag_pos
            if position != self.window().frameGeometry().topLeft():
                self._did_drag = True
                self.window().move(position)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            if self._did_drag:
                settle = getattr(self.window(), "_settle_window_placement", None)
                if callable(settle):
                    settle()
            self._did_drag = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Toggle maximize on double-click."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.maximize_clicked.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class _SettingsTabVectorIcon(QWidget):
    """Small wireframe icon that inherits the tab's semantic text colour."""

    _STROKE_WIDTH = 1.7

    def __init__(self, icon_name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._icon_name = icon_name
        self._color = _theme_qcolor("navigation.tab.text")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedSize(26, 26)

    def set_icon_color(self, color: QColor) -> None:
        resolved = QColor(color)
        if resolved == self._color:
            return
        self._color = resolved
        self.update()

    def _draw_folder(self, painter: QPainter, rect: QRectF) -> None:
        path = QPainterPath()
        path.moveTo(rect.left() + 1.0, rect.top() + rect.height() * 0.42)
        path.lineTo(rect.left() + rect.width() * 0.26, rect.top() + rect.height() * 0.42)
        path.lineTo(rect.left() + rect.width() * 0.38, rect.top() + rect.height() * 0.26)
        path.lineTo(rect.left() + rect.width() * 0.58, rect.top() + rect.height() * 0.26)
        path.lineTo(rect.right() - 1.0, rect.top() + rect.height() * 0.26)
        path.lineTo(rect.right() - 1.0, rect.bottom() - 1.0)
        path.lineTo(rect.left() + 1.0, rect.bottom() - 1.0)
        path.closeSubpath()
        painter.drawPath(path)

    def _draw_display(self, painter: QPainter, rect: QRectF) -> None:
        screen = rect.adjusted(1.5, 2.0, -1.5, -6.0)
        painter.drawRoundedRect(screen, 2.2, 2.2)
        center_x = rect.center().x()
        stand_top = screen.bottom() + 1.5
        painter.drawLine(QPointF(center_x, stand_top), QPointF(center_x, stand_top + 3.3))
        painter.drawLine(
            QPointF(center_x - 4.8, stand_top + 4.6),
            QPointF(center_x + 4.8, stand_top + 4.6),
        )

    def _draw_transitions(self, painter: QPainter, rect: QRectF) -> None:
        cx = rect.center().x()
        cy = rect.center().y()
        painter.drawLine(QPointF(cx, rect.top() + 1.5), QPointF(cx, rect.bottom() - 1.5))
        painter.drawLine(QPointF(rect.left() + 1.5, cy), QPointF(rect.right() - 1.5, cy))
        painter.drawLine(QPointF(cx - 4.2, cy - 4.2), QPointF(cx + 4.2, cy + 4.2))
        painter.drawLine(QPointF(cx + 4.2, cy - 4.2), QPointF(cx - 4.2, cy + 4.2))
        painter.drawLine(
            QPointF(rect.right() - 5.0, rect.top() + 2.8),
            QPointF(rect.right() - 2.0, rect.top() + 5.8),
        )
        painter.drawLine(
            QPointF(rect.right() - 3.5, rect.top() + 1.3),
            QPointF(rect.right() - 3.5, rect.top() + 7.3),
        )

    def _draw_widgets(self, painter: QPainter, rect: QRectF) -> None:
        cell_w = rect.width() * 0.36
        cell_h = rect.height() * 0.28
        left = rect.left() + rect.width() * 0.08
        top = rect.top() + rect.height() * 0.12
        gap_x = rect.width() * 0.12
        gap_y = rect.height() * 0.12
        for row in range(2):
            for col in range(2):
                x = left + col * (cell_w + gap_x)
                y = top + row * (cell_h + gap_y)
                painter.drawRoundedRect(QRectF(x, y, cell_w, cell_h), 1.8, 1.8)

    def _draw_visualizers(self, painter: QPainter, rect: QRectF) -> None:
        base = rect.bottom() - 2.0
        bar_w = rect.width() * 0.12
        left = rect.left() + rect.width() * 0.12
        heights = (0.32, 0.62, 0.9, 0.54, 0.76)
        gap = rect.width() * 0.08
        for index, factor in enumerate(heights):
            x = left + index * (bar_w + gap)
            height = max(4.0, rect.height() * factor)
            painter.drawRoundedRect(QRectF(x, base - height, bar_w, height), 1.1, 1.1)

    def _draw_scene3d(self, painter: QPainter, rect: QRectF) -> None:
        # A wireframe cube: front square, back square up and right, joined at the corners.
        size = rect.width() * 0.62
        depth = rect.width() * 0.26
        front = QRectF(rect.left() + 1.5, rect.bottom() - 1.5 - size, size, size)
        back = front.translated(depth, -depth)
        painter.drawRect(front)
        painter.drawRect(back)
        for corner in ("topLeft", "topRight", "bottomLeft", "bottomRight"):
            painter.drawLine(getattr(front, corner)(), getattr(back, corner)())

    def _draw_accessibility(self, painter: QPainter, rect: QRectF) -> None:
        center_x = rect.center().x()
        head_center = QPointF(center_x, rect.top() + 4.5)
        painter.drawEllipse(head_center, 2.2, 2.2)
        painter.drawLine(QPointF(center_x, rect.top() + 7.5), QPointF(center_x, rect.bottom() - 4.0))
        painter.drawLine(
            QPointF(center_x - 6.0, rect.top() + 11.0),
            QPointF(center_x + 6.0, rect.top() + 11.0),
        )
        painter.drawLine(
            QPointF(center_x, rect.top() + 14.0),
            QPointF(center_x - 5.0, rect.bottom() - 1.5),
        )
        painter.drawLine(
            QPointF(center_x, rect.top() + 14.0),
            QPointF(center_x + 5.0, rect.bottom() - 1.5),
        )

    def _draw_themes(self, painter: QPainter, rect: QRectF) -> None:
        path = QPainterPath()
        path.moveTo(rect.left() + rect.width() * 0.54, rect.top() + 1.5)
        path.cubicTo(
            rect.left() + rect.width() * 0.18, rect.top() + 1.5,
            rect.left() + 1.5, rect.top() + rect.height() * 0.38,
            rect.left() + 1.5, rect.top() + rect.height() * 0.6,
        )
        path.cubicTo(
            rect.left() + 1.5, rect.bottom() - 1.5,
            rect.left() + rect.width() * 0.34, rect.bottom() - 1.5,
            rect.left() + rect.width() * 0.46, rect.bottom() - 3.8,
        )
        path.cubicTo(
            rect.left() + rect.width() * 0.56, rect.bottom() - 6.0,
            rect.left() + rect.width() * 0.7, rect.bottom() - 5.8,
            rect.left() + rect.width() * 0.78, rect.bottom() - 4.0,
        )
        path.cubicTo(
            rect.right() - 1.5, rect.bottom() - 6.2,
            rect.right() - 1.5, rect.top() + rect.height() * 0.28,
            rect.left() + rect.width() * 0.72, rect.top() + 6.0,
        )
        path.cubicTo(
            rect.left() + rect.width() * 0.66, rect.top() + 2.8,
            rect.left() + rect.width() * 0.6, rect.top() + 1.5,
            rect.left() + rect.width() * 0.54, rect.top() + 1.5,
        )
        painter.drawPath(path)
        for cx, cy in ((0.36, 0.46), (0.54, 0.34), (0.6, 0.56)):
            painter.drawEllipse(
                QPointF(rect.left() + rect.width() * cx, rect.top() + rect.height() * cy),
                1.0,
                1.0,
            )

    def _draw_layout(self, painter: QPainter, rect: QRectF) -> None:
        # A screen split into panes: a header strip over one tall pane and two stacked ones.
        frame = rect.adjusted(1.0, 1.5, -1.0, -1.5)
        painter.drawRoundedRect(frame, 2.2, 2.2)
        header_y = frame.top() + frame.height() * 0.30
        split_x = frame.left() + frame.width() * 0.42
        middle_y = header_y + (frame.bottom() - header_y) * 0.5
        painter.drawLine(QPointF(frame.left(), header_y), QPointF(frame.right(), header_y))
        painter.drawLine(QPointF(split_x, header_y), QPointF(split_x, frame.bottom()))
        painter.drawLine(QPointF(split_x, middle_y), QPointF(frame.right(), middle_y))

    def _draw_quick_start(self, painter: QPainter, rect: QRectF) -> None:
        painter.drawEllipse(rect.adjusted(1, 1, -1, -1))
        center = rect.center()
        painter.drawLine(QPointF(center.x()-5, center.y()+5), QPointF(center.x()+5, center.y()-5))
        painter.drawLine(QPointF(center.x()+5, center.y()-5), QPointF(center.x()+1, center.y()-4))
        painter.drawLine(QPointF(center.x()+5, center.y()-5), QPointF(center.x()+4, center.y()-1))

    def _draw_about(self, painter: QPainter, rect: QRectF) -> None:
        painter.drawEllipse(rect.adjusted(1.5, 1.5, -1.5, -1.5))
        center_x = rect.center().x()
        painter.drawEllipse(QPointF(center_x, rect.top() + 6.0), 0.9, 0.9)
        painter.drawLine(QPointF(center_x, rect.top() + 10.0), QPointF(center_x, rect.bottom() - 5.0))
        painter.drawLine(QPointF(center_x - 2.2, rect.bottom() - 5.0), QPointF(center_x + 2.2, rect.bottom() - 5.0))

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._color)
        pen.setWidthF(self._STROKE_WIDTH)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        rect = QRectF(self.rect()).adjusted(3.0, 3.0, -3.0, -3.0)
        icon_name = self._icon_name.strip().lower()
        if icon_name == "sources":
            self._draw_folder(painter, rect)
        elif icon_name == "display":
            self._draw_display(painter, rect)
        elif icon_name == "transitions":
            self._draw_transitions(painter, rect)
        elif icon_name == "widgets":
            self._draw_widgets(painter, rect)
        elif icon_name == "layout":
            self._draw_layout(painter, rect)
        elif icon_name == "visualizers":
            self._draw_visualizers(painter, rect)
        elif icon_name == "scene3d":
            self._draw_scene3d(painter, rect)
        elif icon_name == "accessibility":
            self._draw_accessibility(painter, rect)
        elif icon_name == "themes":
            self._draw_themes(painter, rect)
        elif icon_name == "quick_start":
            self._draw_quick_start(painter, rect)
        elif icon_name == "about":
            self._draw_about(painter, rect)
        else:
            self._draw_about(painter, rect)


class TabButton(QPushButton):
    """Navigation tab with a retained vector icon and renderer-owned text."""

    _ICON_HOST_SIZE = 30
    _TEXT_POINT_SIZE = 12.25  # 15px at 96 DPI is 11.25pt: requested +1pt.
    # The one height of every sidebar button (tabs and Quick Start). The #tabButton sheet's padding and font made
    # them 54 px (above the old 52 px minimum); the operator asked for them 5 % smaller (L2-d): 54 * 0.95 = 51.
    _HEIGHT = 51
    TEXT_WEIGHT_CSS = 600  # the label's resting weight (QFont.DemiBold), for sidebar controls that are not tabs

    def __init__(
        self,
        text: str,
        icon_name: str = "",
        parent: Optional[QWidget] = None,
    ):
        """Initialize the tab button using a semantic vector icon name."""
        super().__init__(parent)

        self._tab_icon_name = icon_name
        self.setText(text)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setObjectName("tabButton")
        self.setFixedHeight(self._HEIGHT)

        content_layout = QHBoxLayout(self)
        content_layout.setContentsMargins(23, 0, 20, 0)
        content_layout.setSpacing(6)

        self._tab_icon_host: Optional[QWidget] = None
        self._tab_icon_widget: Optional[_SettingsTabVectorIcon] = None
        if icon_name:
            self._tab_icon_host = QWidget(self)
            self._tab_icon_host.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                True,
            )
            self._tab_icon_host.setFixedSize(
                self._ICON_HOST_SIZE,
                self._ICON_HOST_SIZE,
            )

            icon_layout = QHBoxLayout(self._tab_icon_host)
            icon_layout.setContentsMargins(0, 0, 0, 0)
            icon_layout.setSpacing(0)
            self._tab_icon_widget = _SettingsTabVectorIcon(icon_name, self._tab_icon_host)
            self._tab_icon_widget.setProperty("settingsNavIcon", True)
            icon_layout.addStretch()
            icon_layout.addWidget(self._tab_icon_widget, 0, Qt.AlignmentFlag.AlignCenter)
            icon_layout.addStretch()

            content_layout.addWidget(
                self._tab_icon_host,
                0,
                Qt.AlignmentFlag.AlignVCenter,
            )

        self._tab_text_label = QLabel(text, self)
        self._tab_text_label.setObjectName("tabButtonText")
        self._tab_text_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            True,
        )
        self._tab_text_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        text_font = QFont("Jost")
        text_font.setFamilies(["Jost", "Segoe UI", "Arial", "Sans Serif"])
        text_font.setPointSizeF(self._TEXT_POINT_SIZE)
        text_font.setWeight(QFont.Weight.DemiBold)
        self._tab_text_label.setFont(text_font)
        content_layout.addWidget(
            self._tab_text_label,
            1,
            Qt.AlignmentFlag.AlignVCenter,
        )

        self.toggled.connect(self._sync_content_style)
        self._sync_content_style()

    def _sync_content_style(self, *_args) -> None:
        if not self.isEnabled():
            token = "text.disabled"
            weight = QFont.Weight.DemiBold
        elif self.isChecked():
            token = "navigation.tab.selected_text"
            weight = QFont.Weight.Bold
        elif self.underMouse():
            token = "navigation.tab.hover_text"
            weight = QFont.Weight.DemiBold
        else:
            token = "navigation.tab.text"
            weight = QFont.Weight.DemiBold

        color = _SETTINGS_THEME.color(token)
        resolved_qcolor = QColor(color.r, color.g, color.b, color.a)
        self._tab_text_label.setStyleSheet(
            "background: transparent; border: none; padding: 0px; margin: 0px;"
            f" color: rgba({color.r}, {color.g}, {color.b}, {color.a});"
        )
        if self._tab_icon_widget is not None:
            self._tab_icon_widget.set_icon_color(resolved_qcolor)
        font = self._tab_text_label.font()
        font.setWeight(weight)
        self._tab_text_label.setFont(font)
        # The light theme's ink is an axis of its own, measured from the weight: a new weight wants a new one.
        apply_settings_typography(self._tab_text_label, get_active_settings_theme())

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._sync_content_style()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        super().enterEvent(event)
        self._sync_content_style()

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        super().leaveEvent(event)
        self._sync_content_style()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        """Paint only the native/QSS button chrome; children paint the content."""
        del event
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        painter = QStylePainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        state = "selected_surface" if self.isChecked() else "hover_surface" if self.underMouse() else "surface"
        left, top, right, bottom = TAB_BUTTON_MARGIN
        lay_raised(painter, self, QRectF(self.rect()).adjusted(left + 1.5, top + 1.5, -right - 1.5, -bottom - 1.5),
                   settings_corner_radius(6.0) - 1.5,
                   QColor(*get_active_settings_theme().color(f"navigation.tab.{state}").as_tuple()))


class CornerSizeGrip(QSizeGrip):
    """Invisible native resize hit-target for each corner of the frameless Settings window.

    QSizeGrip chooses the resize direction from its position relative to the
    top-level window.  No diagonal scratch marks obscure the material or border.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("cornerSizeGrip")
        self.setFixedSize(20, 20)
        self.setToolTip("Drag to resize Settings")

    def paintEvent(self, event) -> None:  # type: ignore[override]
        # Keep the existing QSizeGrip hit testing and resize behaviour, but
        # remove its decorative strokes in every corner.
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            # One adjustment after the native resize gesture, not while its
            # mouse-move stream is active. No event-loop timer is introduced.
            settle = getattr(self.window(), "_settle_window_placement", None)
            if callable(settle):
                settle()


class SettingsDialog(QDialog):
    """
    Main settings dialog with gorgeous UI.
    
    Features:
    - Custom title bar (frameless)
    - Drop shadow
    - Resizable
    - Tabs whose pages change at once
    - Dark theme
    - Sidebar tabs including Themes between Accessibility and About
    """

    def __init__(self, settings_manager: SettingsManager,
                 parent: Optional[QWidget] = None,
                 *,
                 runtime_generation: object | None = None,
                 themes_directory: str | os.PathLike[str] | None = None,
                 initial_target: str | None = None):
        """
        Initialize settings dialog.
        
        Args:
            settings_manager: Settings manager instance
            parent: Parent widget
            themes_directory: Optional caller-resolved packaged themes directory.
                When omitted, the temporary path seam uses its build-replace
                stub and then the repository-local themes/ fallback.
        """
        # Resolve the final persisted selection before this QWidget or any
        # Settings child exists. There is no intermediate Default Dark
        # activation before a valid custom theme, so this cannot create a
        # Default->custom first-paint flash.
        appearance_catalog = None
        try:
            from ui.appearance_selection import activate_persisted_appearance

            appearance_catalog = activate_persisted_appearance(settings_manager, themes_directory)
        except Exception:
            # Runtime activation is transactional; cold startup already owns
            # compiled Default Dark, so disk themes can never leave Settings
            # without a valid style.
            logger.warning(
                "Failed to activate the stored Appearance Theme before UI construction",
                exc_info=True,
            )

        super().__init__(parent)
        from ui import settings_disk_notice
        settings_disk_notice.install()          # a file action waiting on a stalled disk says so (proposal 8)
        if appearance_catalog is not None:
            # The catalogue this dialog opened leaves with it: only the active theme outlives the dialog.
            from ui.appearance_catalog import release_appearance_catalog
            def _release_theme_catalog(*_args, _catalog=appearance_catalog) -> None:
                release_appearance_catalog(_catalog)         # captures the catalogue only, never the dialog

            self.destroyed.connect(_release_theme_catalog)
        # Ctrl+Z / Ctrl+Y over this session's slider and visual-editor edits, theme clicks and Arrange Apply (memory
        # only). A theme or Arrange step is put back in the store; the controls then re-read it on the reset/import edge.
        from ui.settings_undo import SettingsUndo
        # settle: a tab's pending coalesced save is written before a store step is checked, so it counts as newer.
        self._settings_undo = SettingsUndo(self, settings=settings_manager, reread=self._reload_all_tab_settings,
                                           settle=self.settle_pending_tab_saves)

        self._runtime_generation = runtime_generation
        self._launch_target = resolve_settings_launch_target(initial_target)
        if initial_target and self._launch_target is None:
            logger.warning(
                "Unknown Settings launch target %r; falling back to persisted navigation",
                initial_target,
            )
        self._settings = settings_manager
        self._is_maximized = False
        self._drag_pos = QPoint()
        self._dragging = False
        self._drag_did_move = False
        self._tab_widgets: Dict[str, QWidget] = {}
        self._tab_builders: Dict[str, Any] = {}
        self._built_tab_indices: set[int] = set()
        self._styled_tabs: set[int] = set()
        self._background_build_scheduled = False
        self._background_tab_queue: list[int] = []
        self._background_hydration_started = False
        # Every tab-shaped list derives from the one tab registry
        # (ui/settings_tabs.py), filtered by the product once per dialog.
        # Warm only cheap, frequently navigated configuration owners after first
        # paint (descriptor ``warm_in_background``). Dormant tabs remain lazy;
        # their constructors must never be required to keep runtime
        # settings/themes valid.
        self._tab_descriptors = settings_tab_descriptors(current_product())
        self._background_warm_tab_keys = frozenset(
            descriptor.key for descriptor in self._tab_descriptors if descriptor.warm_in_background
        )
        self._background_hydration_delay_ms = 1500
        self._background_hydration_step_delay_ms = 150
        # Idle work after the open (plan 13.2t), ahead of the warm tabs and in the same queue: short steps, one per
        # slice, each returning whether it has more to do. First what the first Studio open would import and derive
        # (ui/studio/warm_up.py; only where the Visualizers tab is offered), then the rest of the theme
        # catalogue (ui/appearance_catalog.py, "Reading"). A close drops what is left.
        self._idle_steps: list = []
        # Over 20 ms: Qt makes every shorter wait a precise timer, and Windows has 16 of those for the whole process.
        self._idle_step_delay_ms = 24
        self._closing = False
        self._no_sources_decision_pending = True
        self._guided_setup_panel = None
        # Set by Guided Setup's Finish & Run; a Settings-only launch then starts RUN.
        self.run_requested = False
        self._guided_setup_host = None
        # Window Motion (ui/settings_window_motion.py; Spec.md "Window Motion"): the fade and slide are set up at a
        # show; the open's popups wait for its end (settled); an interactive close (close_interactively, or a native
        # close) fades out after its prompts.
        from ui.settings_window_motion import SettingsWindowMotion
        self._window_motion = SettingsWindowMotion(self, settings_manager)
        self._window_motion.settled.connect(self._on_window_motion_settled)
        self._close_interactively = False
        # The application ends around Settings (``close_for_exit``, a logoff): the close saves edits, but it is not the
        # user's, so it chooses no Visualizer.
        self._application_ending = False
        # Tabs entered in this visit to Settings: a tab's entry rule picks its page once, then the page one left stands.
        self._entered_tabs: set[str] = set()
        self._backdrop_applied = False
        # Native backdrop state is dialog-owned. Acrylic and Glass both use one
        # AccentPolicy owner; the target state replaces the previous one directly,
        # while same-mode Glass changes stay native no-ops because Qt owns tint.
        self._native_backdrop_mode: str | None = None
        # Platforms without native Glass/Acrylic paint an opaque theme-derived
        # underlay instead (ui/settings_material_underlay.py); never on Windows.
        self._material_underlay: QColor | None = None
        # Navigation persistence restores semantic location (tab / section), not
        # arbitrary pixel offsets. Every restored section opens at its top so a
        # runtime -> Settings -> runtime round-trip is deterministic even after
        # lazy hydration changes content height. ``ui.last_tab_scroll`` remains
        # a tolerated legacy schema member but is intentionally ignored.
        self._tab_keys = [descriptor.key for descriptor in self._tab_descriptors]
        self._tab_state_cache: Dict[str, Dict[str, Any]] = {}
        self._page_to_remember: str | None = None       # the tab last chosen; written at the close
        self._tab_scroll_widgets: Dict[int, Optional[QScrollArea]] = {}
        self._tab_button_by_key: Dict[str, TabButton] = {}
        stored_states = self._settings.get('ui.tab_state', {})
        if isinstance(stored_states, dict):
            for key, value in stored_states.items():
                if isinstance(value, dict):
                    try:
                        self._tab_state_cache[str(key)] = dict(value)
                    except Exception:
                        logger.debug("Invalid stored tab state for %s", key)
        self._normal_geometry = None

        self._preparation = None                # ``attach_shader_preparation``

        # CONFIG mode has no runtime, so no app-shared ThreadManager: Settings
        # owns the one helper manager its tabs' background work uses, registered
        # before any tab exists and retired with the dialog. Under a runtime the
        # engine's registered manager is borrowed and left alone.
        self._owned_helper_threads = self._register_config_helper_threads()

        shared_styles.ensure_custom_fonts()
        self._apply_application_font()

        self._setup_window()
        self._load_theme()
        self._determine_initial_tab()
        # One remembered editing path, scoped to the admitted initial tab/pill.
        # Prune legacy states *before* lazy Qt bodies read their expanded flags.
        from core.settings.ui_bucket_state import project_settings_bucket_context
        initial_key = self._tab_key_for_index(self._initial_tab_index)
        initial_pill = settings_tab_pill(initial_key, self._initial_view_state_for_tab(initial_key))
        # Explicit launch targets and capability redirects must not resurrect a
        # previously inactive tab's old buckets from a legacy profile.
        remembered_key = self._tab_key_for_index(self._read_persisted_tab_index())
        if remembered_key != initial_key:
            project_settings_bucket_context(self._settings, "", "")
        else:
            project_settings_bucket_context(self._settings, initial_key, initial_pill)
        _ui_start = time.perf_counter()
        self._setup_ui()
        self._log_perf_event("SettingsDialog._setup_ui", _ui_start)
        self._apply_circle_checkbox_style()
        self._connect_signals()
        self._restore_geometry()
        self._restore_last_tab_selection()
        self._apply_initial_launch_target_focus()

        # Register only after the complete Settings hierarchy exists. Runtime
        # theme callbacks hold weak references and cannot extend dialog life.
        _LIVE_SETTINGS_DIALOGS.add(self)

        from ui.settings_wallpaper_seed import SettingsWallpaperSeed
        self._wallpaper_seed = SettingsWallpaperSeed(self)

        # Ctrl+\ saves the whole display Settings is on (script runs only; nothing installed in a frozen release).
        from rendering.quick.diagnostic_capture import attach_screen_capture_shortcut
        self._screen_capture_shortcut = attach_screen_capture_shortcut(self)

        logger.info("Settings dialog created")

    def _register_config_helper_threads(self) -> ThreadManager | None:
        """Own the app-shared helper ThreadManager when no runtime registered one.

        Settings-only (CONFIG) sessions have no engine, so Settings is the
        widest live owner: one narrow helper manager is registered through
        ``ThreadManager.set_app_shared`` for the dialog's lifetime and its
        helper sites (cache clearing, feeds, Gmail, Steam, geocoding, Guided
        Setup) look it up instead of building private managers. It is released
        when the dialog is destroyed. Returns the owned manager, or None when a
        runtime's manager is borrowed.
        """
        if ThreadManager.get_app_shared() is not None:
            return None
        from core.resources.manager import ResourceManager
        manager = ThreadManager.create_helper_manager(
            resource_manager=ResourceManager.get_app_shared(),
        )
        ThreadManager.set_app_shared(manager)

        def _release(_obj=None, owned=manager) -> None:
            if ThreadManager.get_app_shared() is owned:
                ThreadManager.set_app_shared(None)
            owned.shutdown(wait=False)

        # Bound to the manager, never to the dialog: the slot must not keep
        # the dying dialog reachable.
        self.destroyed.connect(_release)
        return manager

    def _log_perf_event(self, label: str, start_time: float) -> None:
        if not is_perf_metrics_enabled():
            return
        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        logger.info("[PERF][SETTINGS] %s in %.1f ms", label, elapsed_ms)

    # Pre-Themes sidebar order (it still included Visualizers): the semantic
    # meaning of ``ui.last_tab_index`` for profiles that predate the stable
    # ``ui.last_tab_key``. The index is written from the key through this same
    # table, never from a content-stack position.
    _LEGACY_TAB_INDEX_KEYS = (
        "sources", "display", "transitions", "widgets",
        "visualizers", "accessibility", "about",
    )

    def _persisted_tab_key(self) -> str:
        """The remembered tab key, whether or not this profile shows that tab.

        A key the registry does not know (a retired tab) falls back to the
        legacy index, as before the registry.
        """
        stored_key = self._settings.get('ui.last_tab_key', None)
        if isinstance(stored_key, str) and settings_tab_descriptor(stored_key) is not None:
            return stored_key
        stored = self._settings.get('ui.last_tab_index', 0)
        try: legacy_index = int(stored)
        except Exception: legacy_index = 0
        if legacy_index < 0 or legacy_index >= len(self._LEGACY_TAB_INDEX_KEYS): legacy_index = 0
        return self._LEGACY_TAB_INDEX_KEYS[legacy_index]

    def _read_persisted_tab_index(self) -> int:
        """Map the remembered tab key to this dialog's position (0 when absent here)."""
        index = self._tab_index_for_key(self._persisted_tab_key())
        return index if index >= 0 else 0

    def _determine_initial_tab(self) -> None:
        target = self._launch_target
        if target is not None and target.tab_key in self._tab_keys:
            index = self._tab_keys.index(target.tab_key)
        else:
            index = self._read_persisted_tab_index()
        if index < 0 or index >= len(self._tab_keys):
            index = 0
        self._initial_tab_index = self._admit_top_level_tab_index(index)

    def _visualizers_tab_eligibility(self) -> tuple[bool, str]:
        """Return capability admission + user-facing reason without owning it."""
        # The two activation leaves only: never the whole widgets root (a deep copy per call).
        # An absent leaf stays absent, so the family's canonical default decides it as before.
        stored = {family: self._settings.get(f"widgets.family_activation.{family}") for family in ("media", "visualizers")}
        widgets = {"family_activation": {family: value for family, value in stored.items() if value is not None}}
        if not is_widget_family_activated(widgets, "media"):
            return False, "Enable Media In Widgets"
        if not is_widget_family_activated(widgets, "visualizers"):
            return False, "Enable Visualizers In Widgets"
        return True, ""

    def _admit_top_level_tab_index(self, index: int) -> int:
        """Reject capability-disabled top-level tabs before construction."""
        if index < 0 or index >= len(self._tab_keys):
            return 0
        available, _tooltip = self._visualizers_tab_eligibility()
        if self._tab_keys[index] == "visualizers" and not available:
            widgets_index = self._tab_index_for_key("widgets")
            return widgets_index if widgets_index >= 0 else 0
        return index

    def _refresh_visualizers_tab_eligibility(self) -> None:
        """Mirror Widgets capability state without acquiring activation authority."""
        available, tooltip = self._visualizers_tab_eligibility()
        button = getattr(self, "visualizers_tab_btn", None)
        if button is not None:
            button.setEnabled(available)
            button.setToolTip(tooltip)
        tab = self.__dict__.get("visualizers_tab")
        if tab is not None:
            tab.set_family_capability_available(available)

    def _on_settings_capability_changed(self, key: str, _value: object) -> None:
        # Each reads only the leaves it shows, and only for a notice that can have changed them (a Visualizer leaf
        # notice, one per saved camera value, changes neither).
        from core.settings.notice_keys import notice_touches
        opacity_key = "widgets.global.settings_opacity_adjust"
        if notice_touches(key, opacity_key):
            from core.settings.surface_opacity import resolve_opacity_adjust
            from ui.settings_theme_runtime import apply_settings_opacity_adjust

            apply_settings_opacity_adjust(resolve_opacity_adjust(
                {"global": {"settings_opacity_adjust": self._settings.get(opacity_key)}}, "settings"))
        if any(notice_touches(key, f"widgets.family_activation.{family}") for family in ("media", "visualizers")):
            self._refresh_visualizers_tab_eligibility()
    
    def _setup_window(self) -> None:
        """Setup window properties."""
        # Frameless dialog — Dialog type avoids creating a premature taskbar
        # entry during construction (Window type does), which prevents the
        # ghost-frame / taskbar flash on Windows.  All custom chrome (title
        # bar, resize grip, drag, acrylic) is independent of native flags.
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.FramelessWindowHint
        )
        
        # Enable transparency for drop shadow
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Prevent accidental early activation from producing ghost frames.
        # Cleared in showEvent so exec() can properly activate the window.
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        
        # Minimum size tuned to the reference layout so that all tabs
        # (especially About/Widgets) render without clipping. The width
        # is intentionally generous so the About header artwork and
        # blurb/buttons fit side-by-side without crowding. The height is
        # slightly taller than the original 610px baseline so the About
        # card and hotkeys section have comfortable breathing room even
        # immediately after a Reset To Defaults.
        self.setMinimumSize(1280, 760)
        
        # Check if we have saved geometry first; if not, create the dialog at
        # the designed minimum size so layout matches the reference exactly.
        saved_geometry = self._settings.get('ui.dialog_geometry', {})
        
        if saved_geometry and 'width' in saved_geometry and 'height' in saved_geometry:
            # Use saved geometry (will be applied in _restore_geometry()).
            pass
        else:
            self.resize(self.minimumWidth(), self.minimumHeight())
            logger.debug(
                "No saved geometry - defaulting to minimum size: %sx%s",
                self.minimumWidth(),
                self.minimumHeight(),
            )
        
        # Improve text antialiasing (smoother rendering without changing fonts)
        font = self.font()
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        font.setStyleStrategy(
            QFont.StyleStrategy.PreferAntialias
            | QFont.StyleStrategy.PreferQuality
        )
        self.setFont(font)

    def _load_theme(self) -> None:
        """Delegates to ui.settings_theme."""
        from ui.settings_theme import load_theme
        load_theme(self)

    def while_restyled(self):
        """What ``ui.settings_theme`` puts this window's own sheet on in."""
        return watchers_rest(self)

    def _apply_native_backdrop_theme(
        self,
        theme: SettingsThemeSpec,
    ) -> bool:
        """Apply one theme's native backdrop through one AccentPolicy owner.

        Acrylic and Glass now share the same Windows composition mechanism.
        Applying a new AccentPolicy state atomically replaces the old one, so
        cross-mode theme changes do not need a disable/re-enable sequence.
        Glass-to-Glass remains a native no-op because its theme-specific colour
        and opacity live entirely in Qt semantic surfaces.
        """

        from core import platform_paths

        if not platform_paths.IS_WINDOWS:
            return self._apply_material_underlay(theme)

        # Mode ``off`` has no material behind the window, so its body paints opaque (below); only the
        # margin outside the rounded edge stays see-through.
        self._material_underlay = self._opaque_body_underlay(theme)
        self.update()
        try:
            hwnd = int(self.winId())
            backdrop = theme.backdrop
            mode = backdrop.mode
            native_mode, tint = theme.native_backdrop_request()
            previous_mode = self._native_backdrop_mode

            if (
                native_mode == "glass"
                and previous_mode not in (None, "off")
                and self._backdrop_applied
            ):
                logger.info(
                    "Native Settings blur request unchanged; "
                    "skipping redundant AccentPolicy rewrite"
                )
                native_enabled = True
            else:
                # The one mode -> AccentPolicy mapping, shared with the Studio window.
                from core.windows.dwm_blur import apply_backdrop

                native_enabled = apply_backdrop(hwnd, native_mode, tint)

            applied = mode == "off" or bool(native_enabled)
            self._backdrop_applied = applied
            if applied:
                self._native_backdrop_mode = mode

            return bool(native_enabled)
        except Exception:
            self._backdrop_applied = False
            logger.debug("Native Settings backdrop not available", exc_info=True)
            return False

    @staticmethod
    def _opaque_body_underlay(theme: SettingsThemeSpec) -> QColor | None:
        """The window body's opaque base for a theme with no backdrop material (mode ``off``).

        The shell surface's own colour at full alpha, painted beneath everything: the surface above it is then the
        same colour, so the look is unchanged except that the desktop no longer shows through (unblurred). Any theme
        with a material gets ``None`` here: its look is the native blur or the platform material underlay."""
        if theme.backdrop.mode != "off":
            return None
        surface = theme.window_surface()
        return QColor(surface.r, surface.g, surface.b, 255)

    def _apply_material_underlay(self, theme: SettingsThemeSpec) -> bool:
        """Paint the opaque material substitute where no native backdrop exists.

        Returns False: no native composition was enabled. The underlay is the
        explicit platform substitute, announced once per process.
        """

        from ui.settings_material_underlay import material_underlay

        mode = theme.backdrop.mode
        if mode == "off":
            self._material_underlay = self._opaque_body_underlay(theme)
        else:
            underlay = material_underlay(theme)
            self._material_underlay = QColor(underlay.r, underlay.g, underlay.b, 255)
            global _MATERIAL_UNDERLAY_ANNOUNCED
            if not _MATERIAL_UNDERLAY_ANNOUNCED:
                _MATERIAL_UNDERLAY_ANNOUNCED = True
                logger.info(
                    "[PLATFORM] Native Settings Glass/Acrylic backdrop is Windows-only; "
                    "painting the opaque theme material underlay instead (mode=%s)",
                    mode,
                )
        self._backdrop_applied = True
        self._native_backdrop_mode = mode
        self.update()
        return False

    def _refresh_live_shell_theme(self, theme: SettingsThemeSpec) -> None:
        """Refresh shell-owned visuals on an already-built Settings dialog."""

        for button in getattr(self, "tab_buttons", ()):
            sync_content = getattr(button, "_sync_content_style", None)
            if callable(sync_content):
                sync_content()

        size_grip = getattr(self, "size_grip", None)
        if size_grip is not None:
            size_grip.update()

        # paintEvent and the forged-edge overlay consume the live globals installed above.
        self.update()
        forged_edge = getattr(self, "_forged_edge", None)
        if forged_edge is not None:
            forged_edge.update()

        # Hidden dialogs use the latest ThemeSpec when shown. Visible dialogs
        # update native acrylic immediately through the exact same DWM path.
        if self.isVisible():
            self._apply_native_backdrop_theme(theme)
        else:
            self._backdrop_applied = False

    def _setup_ui(self) -> None:
        """Setup dialog UI."""
        # Main container (for rounded corners and shadow)
        container = QWidget()
        container.setObjectName("dialogContainer")
        
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Custom title bar
        self.title_bar = CustomTitleBar(self)
        # CustomTitleBar is also used by small popup dialogs and still carries
        # their legacy local title shadow. The main Settings title is centrally
        # shadow-managed, so remove that inherited effect before first paint.
        self.title_bar.title_label.setGraphicsEffect(None)

        # Establish the approved main-title geometry before the window can ever
        # paint.  Shadow discovery must not mutate typography/layout later.
        title_font = self.title_bar.title_label.font()
        title_font.setPointSizeF(19.0)
        self.title_bar.title_label.setFont(title_font)
        self.title_bar.setFixedHeight(52)

        # The content row puts the sidebar frame at +10px. The title QLabel
        # already owns 10px of left QSS padding, so remove only this main
        # title bar's extra 10px layout inset. Popup title bars are unaffected.
        title_layout = self.title_bar.layout()
        if title_layout is not None:
            margins = title_layout.contentsMargins()
            title_layout.setContentsMargins(
                0,
                margins.top(),
                margins.right() + 2,            # the last button ends where the page below it does
                margins.bottom(),
            )
        main_layout.addWidget(self.title_bar)
        
        # Content area
        content_layout = QHBoxLayout()
        content_layout.setContentsMargins(10, 10, 12, 9)
        content_layout.setSpacing(10)
        
        # Left sidebar with tabs
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(200)
        
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 10, 10, 10)
        sidebar_layout.setSpacing(5)
        
        # Tab buttons, one per available registry descriptor (``<key>_tab_btn``).
        self._tab_button_by_key = {}
        for descriptor in self._tab_descriptors:
            button = TabButton(descriptor.label, descriptor.key)
            setattr(self, f"{descriptor.key}_tab_btn", button)
            self._tab_button_by_key[descriptor.key] = button
        self.tab_buttons = [self._tab_button_by_key[key] for key in self._tab_keys]

        for descriptor in self._tab_descriptors:
            if not descriptor.pinned_bottom:
                sidebar_layout.addWidget(self._tab_button_by_key[descriptor.key])
        # Quick Start sits under the tabs behind a wider gap than theirs. 12 px (16 before L2-d): with the buttons
        # 5 % smaller that is what lets Revert Changes fit below at the dialog's minimum height (760 px).
        sidebar_layout.addSpacing(12)
        for descriptor in self._tab_descriptors:
            if descriptor.pinned_bottom:
                sidebar_layout.addWidget(self._tab_button_by_key[descriptor.key])
        sidebar_layout.addStretch()
        # Revert Changes at the bottom of the sidebar (plan L2-d; hidden unless a live session attaches).
        self._build_revert_control()
        sidebar_layout.addLayout(self.revert_changes_row)
        
        # Right content area with stacked widget
        from ui.widgets.continuous_border import OutlinedStackedWidget
        self.content_stack = OutlinedStackedWidget()
        self.content_stack.setObjectName("contentArea")
        
        # Create actual tabs lazily. Descriptor builders parent each tab to the
        # stacked widget immediately so constructors never run as transient
        # top-level windows.
        self._tab_builders = {
            descriptor.key: (lambda build=descriptor.build: build(self))
            for descriptor in self._tab_descriptors
        }
        for key in self._tab_keys:
            placeholder = QWidget()
            placeholder.setObjectName(f"{key}_placeholder")
            self.content_stack.addWidget(placeholder)
            self._tab_widgets[key] = placeholder

        self._refresh_visualizers_tab_eligibility()
        self._initial_tab_index = self._admit_top_level_tab_index(self._initial_tab_index)
        # Opening on the tab is its visit, which restores the page below.
        self._ensure_tab_built(self._initial_tab_index, visit=True)
        self._hydrate_remaining_tabs_async()

        content_layout.addWidget(sidebar)
        content_layout.addWidget(self.content_stack, 1)

        # Guided Setup temporarily replaces the sidebar + tab area inside this
        # same window (same backdrop, theme, title bar and lifetime).
        self._shell_content = QWidget()
        self._shell_content.setLayout(content_layout)
        self._shell_stack = QStackedWidget()
        self._shell_stack.addWidget(self._shell_content)
        main_layout.addWidget(self._shell_stack, 1)
        from ui.settings_search import SettingsSearch
        self.search_box = SettingsSearch(self)

        # Bottom margin placeholder (separator line painted in paintEvent)
        bottom_spacer = QWidget()
        bottom_spacer.setFixedHeight(9)
        main_layout.addWidget(bottom_spacer)

        # Size grip for resizing
        self.corner_size_grips = {
            corner: CornerSizeGrip(container)
            for corner in ("top_left", "top_right", "bottom_left", "bottom_right")
        }
        # Preserve the existing public alias for Settings/Studio tests and
        # callers that inspect the established lower-right grip.
        self.size_grip = self.corner_size_grips["bottom_right"]
        for corner, grip in self.corner_size_grips.items():
            grip.setObjectName(f"settingsGrip_{corner}")
            grip.setCursor(Qt.CursorShape.SizeFDiagCursor if corner in
                ("top_left", "bottom_right") else Qt.CursorShape.SizeBDiagCursor)
            grip.raise_()
        
        # Set main layout
        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.addWidget(container)
        # The forged edge paints over every other child (the shell surfaces fill the window).
        self._forged_edge = ForgedWindowEdgeOverlay(
            self, self._forged_edge_state,
            border_width=SETTINGS_DIALOG_BORDER_WIDTH,
            corner_radius=_dialog_corner_radius,
        )
        
        self.tab_buttons[self._initial_tab_index].setChecked(True)
        self.content_stack.setCurrentIndex(self._initial_tab_index)
        # Opening on a tab is a visit: its entry rule picks the page, else the remembered one (once; the build
        # restored nothing).
        initial_widget = self.content_stack.widget(self._initial_tab_index)
        self._restore_tab_view_state(self._initial_tab_index, initial_widget, entering=True)
        self._reset_scroll_for_tab(self._initial_tab_index, initial_widget)

        # The initial tab was constructed before the finished dialog hierarchy
        # existed, so its tab-scoped pass cannot reliably reach shell siblings.
        # Apply the fully assembled existing tree synchronously now: title,
        # sidebar, nav content, scrollbars and current-tab controls are shadowed
        # before the first visible frame. Lazy children still use their normal
        # watcher when they are actually created later.
        say_if_on_opengl(self)
        apply_shadows_to_existing(self)
        show_keyboard_focus(self)


    def _create_quick_start_tab(self) -> QWidget:
        from ui.onboarding.quick_start import QuickStartPage
        return QuickStartPage(self._settings, self.run_guided_setup, parent=self.content_stack)

    def _create_layout_tab(self) -> QWidget:
        from ui.onboarding.layout_page import LayoutPage
        page = LayoutPage(self._settings, parent=self.content_stack)
        page.widgetsWritten.connect(self._reload_widgets_tab_after_write)
        page.widgetsWritten.connect(self._reload_visualizers_tab_after_layout_write)
        return page

    def _create_themes_tab(self) -> QWidget:
        from ui.tabs.themes_tab import ThemesTab
        page = ThemesTab(self._settings, parent=self.content_stack)
        page.style_overrides.widgetsWritten.connect(self._reload_widgets_tab_after_write)
        return page

    def _reload_widgets_tab_after_write(self) -> None:
        """Another page wrote what the Widgets page shows (Layout: positions and routes, 1D.12 A; Style Overrides: the
        widgets' own colours): one built earlier follows it.

        Without this the built page kept its old position combo (a moved widget never read CUSTOM, a reset one
        kept reading it) and the page's next save wrote that stale position back over the Layout tab's.
        """
        self._reload_built_tab("widgets")

    def _reload_visualizers_tab_after_layout_write(self) -> None:
        """Layout wrote whether the Visualizer shows (a slot, or a card taken off or put on in Arrange): a tab built
        earlier follows it, or its next save wrote its old Enable Visualizer back. Its next entry comes back to the
        page one left."""
        self._reload_built_tab("visualizers")

    def _reload_built_tab(self, key: str) -> None:
        tab = self.__dict__.get(f"{key}_tab")  # the built tab only; never construct it here
        reload = getattr(tab, "load_from_settings", None)
        if callable(reload):
            reload()

    def run_guided_setup(self) -> None:
        """Show Guided Setup in place of the sidebar and tabs (never a second window)."""
        if self._guided_setup_panel is not None or self._closing:
            return
        if not self._resolve_pending_arrange() or not self._resolve_leaving_widget_page():
            return
        # A tab's coalesced edit still waiting for the store is written now: the draft reads the store through, and
        # its Finish commits whole sections, so nothing typed may land under it later.
        self.settle_pending_tab_saves()
        from ui.onboarding.wizard import GuidedSetupPanel
        host = QWidget()
        layout = QVBoxLayout(host)
        # Same insets as the normal sidebar/content row.
        layout.setContentsMargins(10, 10, 12, 9)
        panel = GuidedSetupPanel(self._settings, host)
        layout.addWidget(panel)
        panel.finished.connect(self._end_guided_setup)
        panel.runRequested.connect(self.request_run_after_close)
        self._guided_setup_panel = panel
        self._guided_setup_host = host
        self._sync_revert_control()             # disabled while Guided Setup is up
        self._shell_stack.addWidget(host)
        self._shell_stack.setCurrentWidget(host)
        # The watcher variant: wizard pages are built lazily after this call.
        apply_shadows_to_inputs(host)

    def request_run_after_close(self) -> None:
        """Close Settings so the screensaver starts with the saved settings.

        A running saver or a RUN launch waiting on this dialog resumes on close
        by itself; a Settings-only (CONFIG) launch reads ``run_requested`` and
        continues into RUN. Staying at a close prompt cancels the request.
        """
        self.run_requested = True
        if not self.close() and not self._wallpaper_seed.close_pending:
            self.run_requested = False

    def _resolve_pending_arrange(self) -> bool:
        """Apply/Discard/Stay for an unapplied Layout Arrange draft; False = stay."""
        # The built tab, never its construction placeholder in _tab_widgets.
        layout = self.__dict__.get("layout_tab")
        resolve = getattr(layout, "resolve_pending_arrange", None)
        return resolve() if callable(resolve) else True

    def _resolve_leaving_widget_page(self) -> bool:
        """Leaving a widget's page (tab, Guided Setup, closing Settings): Switch For Me or Trust
        Me Bro for its widgets only a disabled display would show; False = stay."""
        index = self.content_stack.currentIndex()
        key = self._tab_keys[index] if 0 <= index < len(self._tab_keys) else None
        # The built tab, never its construction placeholder in _tab_widgets.
        tab = self.__dict__.get(f"{key}_tab") if key in ("widgets", "visualizers") else None
        resolve = getattr(tab, "resolve_leave_display_routes", None)
        # A switched display changes no page: closing here still counts as closing on it.
        return resolve(on_switched=partial(self._reload_all_tab_settings, keep_pages=True)) if callable(resolve) else True

    def _end_guided_setup(self, _completed: bool = False) -> None:
        host = self._guided_setup_host
        self._guided_setup_panel = None
        self._guided_setup_host = None
        self._sync_revert_control()             # Revert Changes follows the journal again
        if host is None:
            return
        self._shell_stack.setCurrentWidget(self._shell_content)
        self._shell_stack.removeWidget(host)
        host.deleteLater()
        self._reload_all_tab_settings()
        for key in ("quick_start", "layout"):
            refresh = getattr(self.__dict__.get(f"{key}_tab"), "refresh", None)
            if callable(refresh):
                refresh()
        if _completed:
            self._wallpaper_seed.schedule()

    def _after_the_open(self) -> None:
        """What waits for the open's motion: now, or at its end."""
        self._schedule_no_sources_decision()
        if self._preparation is not None and not self._window_motion.opening:
            self._preparation.begin()

    def attach_shader_preparation(self) -> None:
        """Visualizers are prepared while this dialog is open, and its title bar says so. Asked for by whoever opens it
        for a user, before it shows; a dialog made by a tool or a test prepares nothing."""
        from ui.settings_preparation import SettingsPreparation

        self._preparation = SettingsPreparation(self, self._settings)

    def _on_visualizer_page_opened(self, mode_id: str) -> None:
        if self._preparation is not None:
            self._preparation.show_mode(mode_id)

    def _schedule_no_sources_decision(self) -> None:
        """The show's no-sources decision (whether Guided Setup opens), once, after the open's motion (Spec.md
        "Window Motion": the open's popups run once its motion ends)."""
        if not self._no_sources_decision_pending or self._window_motion.opening:
            return
        self._no_sources_decision_pending = False
        self._schedule_runtime_single_shot(0, self._decide_no_sources_after_show)

    def _on_window_motion_settled(self) -> None:
        if self.isVisible() and not self._closing:
            self._after_the_open()

    def _decide_no_sources_after_show(self) -> None:
        if self._closing or not self.isVisible():
            return
        self._show_visualizer_quarantine_notice()
        if self._closing or not self.isVisible() or self._has_image_sources():
            return
        self.run_guided_setup()

    def _create_about_tab(self) -> QWidget:
        """Create about tab. Delegates to ui.settings_about_tab."""
        from ui.settings_about_tab import build_about_tab
        return build_about_tab(self)

    def __getattr__(self, name: str):
        if name.endswith("_tab"):
            key = name[:-4]
            if key in getattr(self, "_tab_keys", []):
                tab = self._get_tab_instance(key)
                if key == "widgets" and tab is not None:
                    ensure_media = getattr(tab, "ensure_programmatic_media_sections_built", None)
                    if callable(ensure_media):
                        ensure_media()
                if tab is not None:
                    return tab
        raise AttributeError(f"{type(self).__name__!s} object has no attribute {name!r}")

    def _get_tab_instance(self, key: str) -> Optional[QWidget]:
        index = self._tab_index_for_key(key)
        if index < 0:
            return None
        self._ensure_tab_built(index)
        return self.__dict__.get(f"{key}_tab")

    def _tab_index_for_key(self, key: str) -> int:
        try:
            return self._tab_keys.index(key)
        except ValueError:
            return -1

    def _ensure_tab_built(self, index: int, *, visit: bool = False) -> None:
        """Build a tab once. ``visit``: the caller is opening the tab, and its visit restores the page (once,
        ``entering``) right after; the build then restores nothing itself (plan 13.2t: restoring at the build and
        again at the visit hydrated the Visualizers page twice, and could build a body the visit then left)."""
        if index in self._built_tab_indices:
            return
        if index < 0 or index >= len(self._tab_keys):
            return
        key = self._tab_key_for_index(index)
        if key == "visualizers":
            available, _tooltip = self._visualizers_tab_eligibility()
            if not available:
                return
        widget = self._build_tab_by_key(key, index, restore_view=not visit)
        self._built_tab_indices.add(index)
        self._style_tab_widget(widget)

    def _build_tab_by_key(self, key: str, index: int, *, restore_view: bool = True) -> QWidget:
        builder = self._tab_builders.get(key)
        if builder is None:
            return self._tab_widgets.get(key)

        build_start = time.perf_counter()
        widget = builder()

        placeholder = self.content_stack.widget(index)
        if placeholder is not None:
            self.content_stack.removeWidget(placeholder)
            # Deleted now, never deferred: a placeholder awaiting deleteLater is still a child, and a findChildren walk
            # over the dialog meanwhile (the shadow pass, at construction) makes PySide keep its wrapper after the
            # widget is gone, one per Settings session (tests/test_settings_session_wrapper_retention.py).
            import shiboken6
            shiboken6.delete(placeholder)
            del placeholder
        self._tab_widgets[key] = widget
        self.content_stack.insertWidget(index, widget)
        waits_unseen(widget)
        self._register_tab_scroll_area(index, widget)
        setattr(self, f"{key}_tab", widget)

        # Disable opaque auto-fill on scroll area viewports so the acrylic
        # blur-behind can show through semi-transparent backgrounds.
        for scroll in widget.findChildren(QScrollArea):
            scroll.viewport().setAutoFillBackground(False)

        # Restore semantic view state as soon as the tab exists (unless a visit
        # restores it right after), then anchor the selected section at its top.
        # Pixel scroll offsets are never restored.
        if restore_view:
            self._restore_tab_view_state(index, widget)
        self._reset_scroll_for_tab(index, widget)

        if is_perf_metrics_enabled():
            elapsed_ms = (time.perf_counter() - build_start) * 1000.0
            logger.info(
                "[PERF][SETTINGS] Tab '%s' built in %.1f ms",
                key,
                elapsed_ms,
            )

        return widget

    def _hydrate_remaining_tabs_async(self) -> None:
        # The initial/restored tab was built synchronously. After the idle steps
        # (see ``_idle_steps``), only Display and
        # Transitions are subsequently warmed, staggered and cancellable; their
        # presentation-only subscriptions benefit from being ready on first
        # switch. Theme selection is activated before QWidget construction.
        # All other hidden pages build only when visited, with no lost settings:
        # SettingsManager owns persistence, reset/import, and global activation.
        remaining = [
            i
            for i in range(len(self._tab_keys))
            if i not in self._built_tab_indices
            and self._tab_key_for_index(i) in self._background_warm_tab_keys
        ]
        self._background_tab_queue.extend(remaining)
        self._idle_steps.extend(self._idle_steps_after_open())
        if not (self._background_tab_queue or self._idle_steps):
            return
        if self.isVisible():
            self._start_background_tab_hydration()

    def _idle_steps_after_open(self) -> list:
        steps: list = []
        if "visualizers" in self._tab_keys and self._visualizers_tab_eligibility()[0]:
            from ui.studio.warm_up import studio_warm_up_steps
            steps.extend(studio_warm_up_steps(self._settings.get("widgets.spotify_visualizer.mode")))
        from ui.appearance_catalog import complete_appearance_catalog_step
        steps.append(complete_appearance_catalog_step)
        return steps

    def _start_background_tab_hydration(self) -> None:
        if (self._closing or self._background_hydration_started
                or not (self._background_tab_queue or self._idle_steps)):
            return
        self._background_hydration_started = True
        hydration_start = time.perf_counter()

        def _run():
            if self._closing:
                return
            self._log_perf_event("SettingsDialog.background_hydration_delay", hydration_start)
            self._schedule_next_background_build()

        self._schedule_runtime_single_shot(
            self._background_hydration_delay_ms,
            _run,
        )

    def _schedule_next_background_build(self) -> None:
        if (self._closing or self._background_build_scheduled
                or not (self._background_tab_queue or self._idle_steps)):
            return
        self._background_build_scheduled = True
        idle = bool(self._idle_steps)

        def _run():
            self._background_build_scheduled = False
            if self._closing:
                self._background_tab_queue.clear()
                self._idle_steps.clear()
                return
            if self._idle_steps:
                step = self._idle_steps[0]
                try:
                    more = bool(step())
                except Exception:
                    logger.debug("[SETTINGS] Idle step failed; the work it prepares runs when it is needed",
                                 exc_info=True)
                    more = False
                if not more and self._idle_steps and self._idle_steps[0] is step:
                    self._idle_steps.pop(0)
            elif self._background_tab_queue:
                index = self._background_tab_queue.pop(0)
                self._ensure_tab_built(index)
            self._schedule_next_background_build()

        self._schedule_runtime_single_shot(
            self._idle_step_delay_ms if idle else self._background_hydration_step_delay_ms,
            _run,
        )

    def _schedule_runtime_single_shot(
        self,
        delay_ms: int,
        callback,
    ) -> None:
        """Track dialog-owned delayed work through the runtime scheduler."""

        # Python bound-method objects do not allow arbitrary attributes.  Wrap
        # every callback in a plain function so lifecycle ownership metadata is
        # attached consistently for both bound methods and local closures.
        def _run_callback():
            callback()

        _run_callback._srpss_timer_owner = self
        _run_callback._srpss_runtime_generation = self._runtime_generation
        ThreadManager.single_shot(delay_ms, _run_callback)

    def _style_tab_widget(self, widget: Optional[QWidget]) -> None:
        if widget is None:
            return
        idx = self.content_stack.indexOf(widget)
        if idx < 0 or idx in self._styled_tabs:
            return
        try:
            apply_shadows_to_inputs(widget)
        except Exception:
            logger.debug("Failed to apply tab control shadows", exc_info=True)
            return
        self._styled_tabs.add(idx)

    def _update_about_header_images(self) -> None:
        """Scale About header images responsively. Delegates to ui.settings_about_tab."""
        from ui.settings_about_tab import update_about_header_images
        update_about_header_images(self)
    
    def _connect_signals(self) -> None:
        """Connect signals to slots."""
        # Title bar
        self.title_bar.close_clicked.connect(self.close_interactively)
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.maximize_clicked.connect(self._toggle_maximize)
        
        # Tab buttons (indices match content_stack order)
        for key in self._tab_keys:
            btn = self._tab_button_by_key.get(key)
            if btn is None:
                continue
            index = self._tab_index_for_key(key)
            btn.clicked.connect(lambda _checked=False, idx=index: self._switch_tab(idx))
        self._settings.settings_changed.connect(self._on_settings_capability_changed)
        # Qt sends this before it closes the windows of a session that ends (a logoff, a shutdown).
        app = QGuiApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._on_application_ending)
        

    def _switch_tab(self, index: int, *, remember: bool = True) -> None:
        """
        Switch to a tab: its page stands before this returns.

        Args:
            index: Tab index
            remember: Persist the tab as the remembered one (False only when
                restoring onto a fallback because the remembered tab is absent
                in this profile, so its memory survives).
        """
        if index < 0 or index >= len(self.tab_buttons):
            return
        if self._admit_top_level_tab_index(index) != index:
            return
        layout_index = self._tab_index_for_key("layout")
        if (
            self.content_stack.currentIndex() == layout_index
            and index != layout_index
            and self.isVisible()
            and not self._resolve_pending_arrange()
        ):
            # Stay in Arrange: keep Layout's button the checked one.
            for position, button in enumerate(self.tab_buttons):
                button.setChecked(position == layout_index)
            return
        current_index = self.content_stack.currentIndex()
        if index != current_index and self.isVisible() and not self._resolve_leaving_widget_page():
            # Stay on the widget page: keep its button the checked one.
            for position, button in enumerate(self.tab_buttons):
                button.setChecked(position == current_index)
            return
        # Build the admitted target before mutating the current editing context:
        # a failed lazy builder must not discard the user's remembered bucket.
        # The switch restores the page itself, below.
        self._ensure_tab_built(index, visit=True)
        previous_index = self.content_stack.currentIndex()
        if previous_index >= 0:
            self._capture_tab_view_state(previous_index)
        if previous_index >= 0 and previous_index != index:
            retiring = self.content_stack.widget(previous_index)
            retire = getattr(retiring, "retire_bucket_context", None)
            if callable(retire):
                retire()
            else:
                shared_styles.collapse_settings_bucket_tree(retiring)
            from core.settings.ui_bucket_state import retire_settings_bucket_context
            retire_settings_bucket_context(self._settings)
        if index < 0 or index >= len(self.tab_buttons):
            return
        # Uncheck all buttons
        for btn in self.tab_buttons:
            btn.setChecked(False)
        
        # Check selected button
        self.tab_buttons[index].setChecked(True)
        
        bring_up_to_date(self.content_stack.widget(index))
        self.content_stack.setCurrentIndex(index)
        current_widget = self.content_stack.currentWidget()
        if index == self._tab_index_for_key("about"):
            try:
                self._about_last_card_width = 0
            except Exception:
                logger.debug("[SETTINGS] Exception suppressed")
            try:
                self._update_about_header_images()
            except Exception:
                logger.debug("[SETTINGS] Exception suppressed")
        self._restore_tab_view_state(index, current_widget, entering=True)
        self._reset_scroll_for_tab(index, current_widget)
        self._style_tab_widget(current_widget)
        if remember:
            self._page_to_remember = self._tab_key_for_index(index)
        logger.debug(f"Switched to tab {index}")

    def _apply_application_font(self) -> None:
        font = QFont("Jost", 11)
        font.setFamilies(["Jost", "Segoe UI", "Arial", "Sans Serif"])
        font.setWeight(QFont.Weight.Normal)
        QGuiApplication.setFont(font)

    def _apply_circle_checkbox_style(self) -> None:
        try:
            self.setStyleSheet(self.styleSheet() + shared_styles.CIRCLE_CHECKBOX_STYLE)
        except Exception:
            logger.debug("Failed to append circle checkbox stylesheet", exc_info=True)

    def _register_tab_scroll_area(self, index: int, tab_widget: QWidget) -> None:
        """Associate a scroll area with a tab for persistence."""
        if index < 0:
            return
        scroll: Optional[QScrollArea]
        if isinstance(tab_widget, QScrollArea):
            scroll = tab_widget
        else:
            scroll = tab_widget.findChild(QScrollArea)
        self._tab_scroll_widgets[index] = scroll

    def _capture_tab_view_state(self, index: int) -> None:
        if index < 0:
            return
        widget = self.content_stack.widget(index)
        if widget is None:
            return
        getter = getattr(widget, "get_view_state", None)
        if not callable(getter):
            return
        try:
            view_state = getter()
        except Exception:
            logger.debug("Failed to capture view state for tab %s", index, exc_info=True)
            return
        key = self._tab_key_for_index(index)
        if view_state in (None, {}):
            entry = dict(self._tab_state_cache.get(key, {}))
            if 'view_state' in entry:
                entry.pop('view_state')
            if entry:
                self._tab_state_cache[key] = entry
            elif key in self._tab_state_cache:
                self._tab_state_cache.pop(key, None)
            return
        entry = dict(self._tab_state_cache.get(key, {}))
        entry['view_state'] = view_state
        self._tab_state_cache[key] = entry

    def _restore_tab_view_state(self, index: int, widget: Optional[QWidget], *, entering: bool = False) -> None:
        """Restore a tab's remembered page. On the tab's first entry of this visit to Settings (``entering``: a tab
        switch, or Settings opening on the tab) its entry rule may choose another (the Visualizers tab: the chosen
        mode's); a build alone never asks it, and a later entry comes back to the page one left, unless the tab says
        that page is outdated (``entry_outdated``). A launch target's page stands at the first entry."""
        if widget is None or index < 0:
            return
        key = self._tab_key_for_index(index)
        visited = key in self._entered_tabs
        outdated = getattr(widget, "entry_outdated", None) if entering and visited else None
        first_entry = entering and (not visited or (callable(outdated) and outdated()))
        if entering:
            self._entered_tabs.add(key)
        entry = self._tab_state_cache.get(key, {})
        view_state = entry.get('view_state')
        chooser = getattr(widget, "entry_view_state", None) if first_entry else None
        if callable(chooser):
            try:
                view_state = chooser(dict(view_state) if isinstance(view_state, dict) else None)
            except Exception:
                logger.debug("Failed to choose the entry view for tab %s", key, exc_info=True)
        if not visited and self._launch_target is not None and self._launch_target.tab_key == key:
            if self._launch_target.studio_mode:
                return                              # the Studio's own opening builds the page (``open_initial_studio``)
            view_state = dict(self._launch_target.view_state)
        if not view_state:
            return
        restorer = getattr(widget, "restore_view_state", None)
        if not callable(restorer):
            return
        try:
            restorer(view_state)
        except Exception:
            logger.debug("Failed to restore tab view state for tab %s", key, exc_info=True)

    def _tab_key_for_index(self, index: int) -> str:
        if 0 <= index < len(self._tab_keys):
            return self._tab_keys[index]
        return f"tab_{index}"

    def _reset_scroll_for_tab(self, index: int, widget: Optional[QWidget]) -> None:
        """Open the selected semantic section at its top.

        Synchronous on purpose: 0 survives the switch's later layout pass (a
        range change only clamps values above the new maximum), so a deferred
        timer reset would do no extra work.
        """

        if index < 0:
            return
        if self._tab_scroll_widgets.get(index) is None and widget is not None:
            self._register_tab_scroll_area(index, widget)
        scroll = self._tab_scroll_widgets.get(index)
        if scroll is not None:
            scroll.verticalScrollBar().setValue(0)

    def _store_where_it_was(self) -> None:
        """The page it closes on and what each tab showed, in one write: going from page to page writes nothing."""
        values: Dict[str, Any] = {'ui.tab_state': dict(self._tab_state_cache)}
        key = self._page_to_remember
        if key is not None:
            values['ui.last_tab_key'] = key
            if key in self._LEGACY_TAB_INDEX_KEYS:      # as it was before the Themes page: read only without a key
                values['ui.last_tab_index'] = self._LEGACY_TAB_INDEX_KEYS.index(key)
        self._settings.set_many(values)

    def _initial_view_state_for_tab(self, tab_key: str) -> Dict[str, Any] | None:
        """Resolve one lazy tab's initial view without creating a second owner."""

        target = self._launch_target
        if target is not None and target.tab_key == str(tab_key):
            return dict(target.view_state)
        state = self._tab_state_cache.get(str(tab_key), {}).get("view_state", {})
        return dict(state) if isinstance(state, dict) else None

    def navigate_to_launch_target(self, target_id: str) -> bool:
        """Navigate an explicit repeat request in this dialog through its existing editing gates."""
        target = resolve_settings_launch_target(target_id)
        if target is None or self._closing or self._guided_setup_panel is not None:
            logger.info("[SETTINGS] Target navigation refused: invalid target, closing or Guided Setup active target=%s",
                        target_id)
            return False
        index = self._tab_index_for_key(target.tab_key)
        if index < 0 or self._admit_top_level_tab_index(index) != index:
            logger.info("[SETTINGS] Target navigation refused: unavailable tab target=%s", target_id)
            return False
        # A section change inside Widgets also leaves the active widget page. Cross-tab changes already use this
        # gate (and Layout's Arrange gate) in _switch_tab; do not ask twice for the same navigation.
        if index == self.content_stack.currentIndex() and not self._resolve_leaving_widget_page():
            return False
        previous = self._launch_target
        self._launch_target = target
        try:
            self._switch_tab(index)
            if self.content_stack.currentIndex() != index:
                self._launch_target = previous
                return False
            tab = self._get_tab_instance(target.tab_key)
            tab.restore_view_state(dict(target.view_state))
            admitted_view = tab.get_view_state()
            if any(admitted_view.get(key) != value for key, value in target.view_state.items()):
                self._launch_target = previous
                logger.info("[SETTINGS] Target navigation refused by section capability admission target=%s view=%s",
                            target_id, admitted_view)
                return False
            self._apply_initial_launch_target_focus()
            if target.studio_mode:
                self.open_initial_studio()
            return True
        except Exception:
            self._launch_target = previous
            raise

    def open_initial_studio(self) -> None:
        """One-shot deferred Studio launch after Settings is visible and the runtime is destroyed."""
        target = self._launch_target
        if target is None or not target.studio_mode or self._closing:
            return
        tab = self.__dict__.get("visualizers_tab")
        if tab is None or not tab.isEnabled():
            logger.warning("Studio launch target has no available Visualizers page: %s", target.studio_mode)
            return
        try:
            # The central Studio entry point admits and constructs the selected lazy body, even when
            # Settings already restored this mode's id without materialising its value cache.
            from ui.studio.settings_link import open_mode_studio
            open_mode_studio(tab, target.studio_mode, initial_pose=target.studio_pose)
        except Exception:
            logger.exception("Could not open Studio from runtime for %s", target.studio_mode)

    def _apply_initial_launch_target_focus(self) -> None:
        """Focus a semantic target only after its lazy page has been constructed."""

        target = self._launch_target
        if target is None or not target.focus_attr:
            return
        tab = self.__dict__.get(f"{target.tab_key}_tab")
        if tab is None:
            logger.warning(
                "Settings launch target %s could not resolve built tab %s",
                target.target_id,
                target.tab_key,
            )
            return
        control = getattr(tab, target.focus_attr, None)
        if control is None:
            logger.warning(
                "Settings launch target %s could not resolve control %s",
                target.target_id,
                target.focus_attr,
            )
            return
        try:
            control.setFocus(Qt.FocusReason.OtherFocusReason)
            select_all = getattr(control, "selectAll", None)
            if callable(select_all):
                select_all()
        except Exception:
            logger.debug(
                "Failed to focus Settings launch target %s",
                target.target_id,
                exc_info=True,
            )

    def _restore_last_tab_selection(self) -> None:
        if self._launch_target is not None:
            return
        index = self._read_persisted_tab_index()
        if index < 0 or index >= len(self.tab_buttons):
            index = 0
        index = self._admit_top_level_tab_index(index)
        # A remembered tab this profile does not show keeps its memory.
        self._switch_tab(
            index,
            remember=self._persisted_tab_key() in self._tab_keys,
        )

    def close_interactively(self) -> bool:
        """The user's own close (the title bar's close, Esc or Enter): with Fade on it fades out after its prompts
        (Spec.md "Window Motion"); a programmatic ``close()`` cuts. Returns what ``close()`` returns (False while a
        fade-out runs: the dialog closes at its end)."""
        self._close_interactively = True
        try:
            return self.close()
        finally:
            self._close_interactively = False

    def close_for_exit(self) -> bool:
        """The application's own end (the engine's terminal exit) closes Settings: edits are saved as at any close, but
        no Visualizer is chosen, since nobody closed Settings on its page."""
        self._on_application_ending()
        return self.close()

    def _on_application_ending(self) -> None:
        self._application_ending = True

    def settle_window_motion(self) -> None:
        """The open's motion ends now, at full opacity on the settled rect (the Studio's presence calls this before it
        conceals Settings, so the geometry and opacity it saves and restores are the final ones)."""
        self._window_motion.settle()

    def settled_frame_geometry(self) -> QRect:
        """The frame rect Settings settles on: while it slides, the slide's end (the Studio anchors on it)."""
        settled = self._window_motion.settled_rect()
        return QRect(*settled) if settled is not None else self.frameGeometry()

    def closeEvent(self, event):
        fade = self._window_motion
        interactive = bool(self._close_interactively or event.spontaneous())
        if fade.faded_out:
            # The close at the end of an interactive fade-out: its checks ran before the fade.
            self._finish_close(event)
            return
        if fade.fading_out:
            if interactive:
                event.ignore()      # the fade-out's own close follows
                return
            fade.cut()              # a programmatic close (e.g. the terminal exit) ends the fade and closes now
            self._finish_close(event)
            return
        # Geometry is saved here, first, on every close attempt (including one the
        # no-sources prompt refuses); there is no resize/move save timer.
        try:
            self._save_geometry()
        except Exception:
            logger.debug("Failed to save dialog geometry on close", exc_info=True)
        self._closing = True
        self._background_tab_queue.clear()
        self._idle_steps.clear()
        self._background_build_scheduled = False
        # Guided Setup's unsaved changes are resolved first: a source added there exists only once it is kept, so
        # the no-sources prompt below must not judge the store before the user has chosen Keep or Discard.
        panel = self._guided_setup_panel
        if panel is not None and panel.has_unsaved_changes() and not panel.request_close():
            self._closing = False
            event.ignore()
            return
        # Check if user has configured any image sources
        if not self._has_image_sources():
            if not self.isVisible():
                if self._wallpaper_seed.retire_for_close():
                    event.ignore()
                    return
                event.accept()
                return
            self._closing = False
            event.ignore()
            self._show_no_sources_popup()
            return
        if self._guided_setup_panel is not None:
            # Keep/discard the wizard's unsaved changes; "Stay In Setup" cancels the close.
            if not self._guided_setup_panel.request_close():
                self._closing = False
                event.ignore()
                return
        if self.isVisible() and not self._resolve_pending_arrange():
            # An unapplied Arrange draft: "Stay In Arrange" cancels the close.
            self._closing = False
            event.ignore()
            return
        if self.isVisible() and not self._resolve_leaving_widget_page():
            # A widget only a disabled display would show: closing the popup stays.
            self._closing = False
            event.ignore()
            return

        if self._wallpaper_seed.retire_for_close():
            event.ignore()
            return
        if interactive and fade.fade_out_then_close():
            event.ignore()
            return
        self._finish_close(event)

    def _finish_close(self, event) -> None:
        """The close past its checks (and past an interactive fade-out): the view state, the tab saves, the durability
        flush, the backdrop, then Qt's close."""
        try:
            current_index = self.content_stack.currentIndex()
            if current_index >= 0:
                self._capture_tab_view_state(current_index)
            self._store_where_it_was()
        except Exception:
            logger.debug("Failed to remember the page on close", exc_info=True)
        
        # First let already-built tabs commit any tab-local coalesced edits.
        self.settle_pending_tab_saves()
        # Then the Visualizer whose page is showing, before the flush and before a session works out its changes.
        self._choose_shown_visualizer()

        # Settings completion is an explicit durability boundary.  Routine
        # control changes only enqueue persistence; one bounded close flush
        # prevents the standalone config process or a runtime rebuild from
        # observing an acknowledged Settings session that never reached disk.
        try:
            flush = getattr(self._settings, "flush", None)
            if callable(flush) and not flush(timeout=2.0):
                logger.warning(
                    "[SETTINGS_PERSIST] Settings close durability flush timed out"
                )
        except Exception:
            logger.exception("[SETTINGS_PERSIST] Settings close flush failed")
        
        # Disable native backdrop
        try:
            from core.windows.dwm_blur import disable_blur
            disable_blur(int(self.winId()))
        except Exception:
            pass
        super().closeEvent(event)
        if event.isAccepted():
            # Closed, faded or cut: every motion stops, the hidden dialog is back at full opacity on its settled rect,
            # and a later show of this dialog runs its motion again.
            self._window_motion.reset_after_close()

    def _choose_shown_visualizer(self) -> None:
        """Settings closing on a Visualizer's own page chooses that one (operator, 24 Dec); closing anywhere else, or
        because the application ends, leaves the chosen one, and so does a choice made elsewhere since the page was
        opened. A close in Guided Setup has ended it by now, and its reload left no Visualizer's page showing
        (``_end_guided_setup``)."""
        if self._application_ending or self._tab_key_for_index(self.content_stack.currentIndex()) != "visualizers":
            return
        choose = getattr(self.__dict__.get("visualizers_tab"), "choose_shown_visualizer", None)
        if not callable(choose):
            return
        try:
            choose()
        except Exception:
            logger.exception("[SETTINGS_PERSIST] The shown Visualizer could not be stored at the close")

    def settle_pending_tab_saves(self, *, cancel: bool = False) -> list:
        """Every built tab's coalesced edit still waiting for the store: written now (close, the durability boundary)
        or dropped (``cancel``: Revert Changes, before its write-back, so a stale edit cannot land after it).

        Never uses _get_tab_instance: a dormant tab is not constructed merely to settle it (it has nothing pending).
        Visualizers uses this boundary for slider chatter (for example Rainbow Speed) that may still be inside its
        short UI coalescer. A tab that can only flush is flushed on cancel too: that write precedes the write-back,
        so the session's journal (first old value per key) still returns it.

        Returns the tabs whose pending edit a cancel dropped (their controls still show it): a revert that is then
        refused writes those back with ``flush_pending_changes(force=True)``, so nothing the user typed is lost.
        """
        dropped = []
        for key in self._tab_keys:
            tab = self.__dict__.get(f"{key}_tab")
            if tab is None:
                continue
            settle = getattr(tab, "cancel_pending_changes", None) if cancel else None
            if not callable(settle):
                settle = getattr(tab, "flush_pending_changes", None)
            if not callable(settle):
                continue
            try:
                if settle() is True:
                    dropped.append(tab)
            except Exception:
                logger.exception("[SETTINGS_PERSIST] Failed to %s built tab %s", "cancel" if cancel else "flush", key)
        return dropped

    # --- Revert Changes (plan L2-d): only on the engine-owned session route --------------------------------------

    def _build_revert_control(self) -> None:
        """The Revert Changes control at the bottom of the sidebar: hidden until a live Settings session attaches
        (``attach_session_revert``). Its insets match the tab buttons' chrome; its text has their weight.

        A blocked revert keeps the button disabled and gives the session's reason as its tooltip (Qt shows tooltips on
        disabled widgets) and accessible description: at the minimum height there is no row left for a caption."""
        from ui.widgets.outlined_button import OutlinedButton
        # A row of the sidebar's own layout, not a wrapper widget: the button's parent is the sidebar, so its cast
        # (the tab buttons' one, ``control_shadow``) falls in the sidebar's margin as theirs does, with no room added.
        row = QVBoxLayout()
        row.setContentsMargins(3, 0, 5, 0)           # the #tabButton margin (3px left, 5px right)
        self.revert_changes_btn = OutlinedButton("Revert Changes", role="secondary",
                                                 font_weight=TabButton.TEXT_WEIGHT_CSS)
        self.revert_changes_btn.setObjectName("revertChangesButton")
        self.revert_changes_btn.setProperty("settingsNavCast", True) # the sidebar buttons' cast (control_shadow)
        self.revert_changes_btn.setEnabled(False)
        self.revert_changes_btn.setVisible(False)
        self.revert_changes_btn.clicked.connect(self._on_revert_changes_clicked)
        row.addWidget(self.revert_changes_btn)
        self.revert_changes_row = row
        self._revert_link = None
        self._revert_popup = None
        self._revert_confirmed_count = None     # the count the open confirmation states

    def attach_session_revert(self, link) -> None:
        """The live Settings session's link (``engine/settings_session_revert.py``): the control appears and follows it."""
        self._revert_link = link
        link.stateChanged.connect(self._sync_revert_control)
        self.revert_changes_btn.setVisible(True)
        self._sync_revert_control()

    def _sync_revert_control(self) -> None:
        link = getattr(self, "_revert_link", None)
        if link is None:
            return
        state = link.state()
        button = self.revert_changes_btn
        busy = self._revert_popup is not None
        guided = self._guided_setup_panel is not None
        button.setEnabled(state.available and not busy and not guided and not self._closing)
        if state.blocker:
            tip = f"Revert is not available: {state.blocker}."
        elif not state.open:
            tip = "Settings is closing."
        elif guided:
            tip = "Revert is not available during Guided Setup."
        elif state.count:
            tip = f"Return the {_settings_count_text(state.count)} changed since Settings opened."
        else:
            tip = "Nothing has changed since Settings opened."
        button.setToolTip(tip)
        button.setAccessibleDescription(tip)

    def _revert_confirmation_message(self, count: int) -> str:
        return (
            f"Return the {_settings_count_text(count)} changed since Settings opened to the values they had "
            "then?<br><br>"
            "This cannot undo saved preset and theme files, account sign-ins, cache clears or folder scans."
        )

    def build_revert_confirmation(self, count: int) -> StyledPopup:
        """The confirmation, the dialog's own styled popup (Keep Changes is the default answer)."""
        return StyledPopup(
            self,
            "Revert Changes",
            self._revert_confirmation_message(count),
            icon_type="warning",
            buttons=[("Revert", "revert"), ("Keep Changes", "keep")],
            default_button_index=1,
        )

    def _on_revert_changes_clicked(self) -> None:
        link = self._revert_link
        if link is None or self._revert_popup is not None or self._closing or self._guided_setup_panel is not None:
            return
        state = link.state()
        if not state.available:
            self._sync_revert_control()
            return
        popup = self.build_revert_confirmation(state.count)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._revert_popup = popup
        self._revert_confirmed_count = state.count
        self.revert_changes_btn.setEnabled(False)
        # open(), not exec(): window modal over Settings, no nested event loop under the live display generation.
        popup.finished.connect(self._on_revert_confirmation_finished)
        popup.open()

    def _on_revert_confirmation_finished(self, _result: int = 0) -> None:
        popup, self._revert_popup = self._revert_popup, None
        confirmed = popup is not None and popup.result_value == "revert"
        if confirmed and not self._closing:
            self.revert_session_changes()
        self._sync_revert_control()

    def revert_session_changes(self):
        """Cancel the tabs' pending coalesced saves, write the session's journal back, re-read every control from the
        store, and say plainly what did not return. Returns the session's ``RevertResult`` (None without a session).

        Pending saves are cancelled only when the session says a revert is available; a revert refused anyway (nothing
        written) writes the dropped edits back, so nothing typed is lost. After a revert, no Undo step from before it
        may write over what it returned: the dialog's undo history is cleared."""
        from engine.settings_session import RevertResult

        link = self._revert_link
        if link is None:
            return None
        stated, self._revert_confirmed_count = self._revert_confirmed_count, None
        state = link.state()
        if not state.available:
            self.settle_pending_tab_saves()
            result = RevertResult(False, state.blocker or ("Settings is closing" if not state.open
                                                         else "nothing has changed since Settings opened"))
        else:
            dropped = self.settle_pending_tab_saves(cancel=True)
            count = link.state().count          # the real count now (a write may have landed while confirming)
            result = link.revert()
            if not result.reverted and not result.unrestored:
                for tab in dropped:             # refused before writing: what the user typed goes to the store
                    try:
                        tab.flush_pending_changes(force=True)
                    except Exception:
                        logger.exception("[SETTINGS_PERSIST] A dropped edit could not be written back")
            else:
                undo = getattr(self, "_settings_undo", None)
                if undo is not None:
                    undo.clear()
                try:
                    self._reload_after_revert()
                except Exception:
                    logger.exception("[SETTINGS] Controls could not be re-read after Revert Changes")
            if result.reverted and not result.unrestored and stated is not None and count != stated:
                self._show_revert_outcome(
                    "Revert Changes",
                    f"{_settings_count_text(count).capitalize()} returned to the values they had when Settings "
                    f"opened (not {stated}: {'a setting' if abs(count - stated) == 1 else 'settings'} changed while "
                    "the confirmation was open).",
                    "info")
        if not result.reverted:
            self._show_revert_outcome(
                "Revert Failed",
                f"Nothing was reverted: {result.reason}." if not result.unrestored else
                f"The revert stopped part-way ({result.reason}).<br><br>"
                f"{_settings_count_text(len(result.unrestored)).capitalize()} kept "
                f"{'its' if len(result.unrestored) == 1 else 'their'} changed value: "
                f"{', '.join(result.unrestored[:8])}{' …' if len(result.unrestored) > 8 else ''}.",
                "error")
        elif result.unrestored:
            self._show_revert_outcome(
                "Revert Incomplete",
                f"{_settings_count_text(len(result.unrestored)).capitalize()} could not be returned: "
                f"{', '.join(result.unrestored[:8])}{' …' if len(result.unrestored) > 8 else ''}.",
                "warning")
        self._sync_revert_control()
        return result

    def _show_revert_outcome(self, title: str, message: str, icon: str) -> None:
        popup = StyledPopup(self, title, message, icon_type=icon)
        popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._revert_outcome_popup = popup
        popup.open()

    def _reload_after_revert(self) -> None:
        """Every control follows the store again: the built tabs (themes re-derived first), Layout, Arrange and Quick
        Start; tabs not built yet read the store when they are built."""
        self._reload_all_tab_settings()
        layout = self.__dict__.get("layout_tab")
        for refresh in (getattr(layout, "refresh", None),
                        getattr(getattr(layout, "arrange", None), "refresh", None),   # keeps an unapplied draft
                        getattr(self.__dict__.get("quick_start_tab"), "refresh", None)):
            if callable(refresh):
                refresh()

    def _has_image_sources(self) -> bool:
        """Check if user has configured at least one image source (folder or RSS feed)."""
        from core.sources.readiness import has_image_sources
        return has_image_sources(self._settings)

    def _show_visualizer_quarantine_notice(self) -> None:
        """Say once that old Visualizer input was set aside at load (``SettingsManager`` keeps it in the quarantine);
        taking the notice clears it, so the next open is quiet."""
        take = getattr(self._settings, "take_visualizer_quarantine_notice", None)
        message = take() if callable(take) else None
        if message:
            StyledPopup.show_warning(self, "Old Visualizer Settings Set Aside", message)

    def _show_no_sources_popup(self) -> None:
        """Use the central themed popup when no image source is configured."""
        popup = StyledPopup(
            self,
            "No Image Sources",
            "You haven't configured any image sources!<br><br>"
            "The screensaver needs at least one folder or wallpaper feed to display "
            "images.<br><br>What would you like to do?",
            icon_type="warning",
            buttons=[
                ("Just Make It Work", "defaults"),
                ("Ehhhh", "exit"),
            ],
            default_button_index=0,
        )
        popup.exec()
        if popup.result_value == "defaults":
            self._on_add_default_sources()
        elif popup.result_value == "exit":
            self._on_exit_without_sources()
    
    def _reload_all_tab_settings(self, *, keep_pages: bool = False) -> None:
        """Reload settings in already-built tabs after preset change/reset/import.

        This is the reset/import edge: the active Settings and Widget themes are re-derived from persistence first
        (AC-19), so the window, the reloaded tabs and the runtime rebuilt after close all see the stored choice. The
        reloaded tabs begin anew: their next entry is a first one. ``keep_pages``: the store changed under the pages
        only (a widget moved to a display that is on), so the page in front comes back and no other begins anew.
        """
        try:
            from ui.appearance_selection import rederive_active_appearance
            rederive_active_appearance(self._settings)
        except Exception:
            logger.warning("[SETTINGS] Could not re-derive the active themes after a reload", exc_info=True)
        current = self.content_stack.currentWidget()
        tab_key = self._tab_key_for_index(self.content_stack.currentIndex())
        view_getter = getattr(current, "get_view_state", None)
        view = view_getter() if callable(view_getter) else {}
        pill = settings_tab_pill(tab_key, view)
        from core.settings.ui_bucket_state import project_settings_bucket_context
        project_settings_bucket_context(self._settings, tab_key, pill)
        for descriptor in self._tab_descriptors:
            if not descriptor.reloads_with_settings:
                continue
            key = descriptor.key
            tab = self.__dict__.get(f"{key}_tab")
            if tab is None:
                continue
            if hasattr(tab, 'load_from_settings'):
                try:
                    tab.load_from_settings()
                except Exception as e:
                    logger.debug("[SETTINGS] Failed to reload tab %s: %s", key, e)
            elif hasattr(tab, 'refresh'):
                try:
                    tab.refresh()
                except Exception as e:
                    logger.debug("[SETTINGS] Failed to refresh tab %s: %s", key, e)
            if key != tab_key and not keep_pages:
                self._entered_tabs.discard(key)
        if keep_pages and callable(view_getter) and view_getter() != view:
            current.restore_view_state(view)

        self._refresh_visualizers_tab_eligibility()
        logger.debug("[SETTINGS] Reloaded tab settings after preset change")
    
    def _on_add_default_sources(self) -> None:
        """Open the same staged pool selector as Sources and Guided Setup."""
        try:
            from ui.wallpaper_pool_popup import choose_wallpaper_pools
            if not choose_wallpaper_pools(self, self._settings):
                return

            # Reload sources tab if it exists
            tab = self._get_tab_instance('sources')
            if tab and hasattr(tab, '_load_settings'):
                tab._load_settings()
            from core.sources.readiness import has_image_sources
            if not has_image_sources(self._settings):
                return
            
            logger.info("[WALLPAPER_POOLS] Updated selection from no-source recovery")
            
            # Now close the dialog
            self.close()
        except Exception:
            logger.exception("Failed to add default sources")
    
    def _on_exit_without_sources(self) -> None:
        """User chose to exit the application without sources."""
        logger.info("User chose to exit without configuring sources")
        session_exit = getattr(self, "_session_exit_hook", None)
        if callable(session_exit):
            session_exit()      # a live Settings session: the engine's terminal exit, after this frame returns
            return
        sys.exit(0)

    def _on_reset_to_defaults_clicked(self) -> None:
        """Reset all application settings back to defaults and show a styled notice."""
        try:
            self._settings.reset_to_defaults()

            # Reload already-built tabs only. In particular, do not construct a
            # dormant Visualizers tab merely because defaults were reset; if it
            # already exists its explicit load_from_settings path returns it to
            # SETUP while preserving the lazy-body contract.
            try:
                self._reload_all_tab_settings()
            except Exception:
                logger.debug("Failed to reload settings tabs after reset_to_defaults", exc_info=True)

            try:
                notice = getattr(self, "reset_notice_label", None)
                if notice is not None:
                    notice.setText("Settings Reverted to Defaults!")
                    notice.setVisible(True)

                    def _hide_notice() -> None:
                        notice.setVisible(False)

                    self._schedule_runtime_single_shot(2000, _hide_notice)
            except Exception:
                logger.debug("Failed to show reset notice label", exc_info=True)
        except Exception as exc:
            logger.exception("Failed to reset settings to defaults: %s", exc)
            StyledPopup.show_error(
                self,
                "Error",
                "Failed to reset settings to defaults.\nSee log for details.",
            )

    def _on_export_visualizers_clicked(self) -> None:
        """Export the active curated visualizer presets to a zip archive."""
        try:
            try:
                base_dir = Path.home() / "Documents"
            except Exception as e:
                logger.debug("[SETTINGS] Exception suppressed: %s", e)
                base_dir = Path.cwd()
            if not base_dir.exists():
                base_dir = Path.cwd()

            default_path = str(base_dir / "SRPSS_Visualizer_Presets.zip")
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Export Visualizer Presets",
                default_path,
                "Visualizer Preset Archive (*.zip);;All Files (*)",
            )
            if not file_path:
                return

            path = Path(file_path)
            if path.suffix.lower() != ".zip":
                path = path.with_suffix(".zip")

            result = export_visualizer_presets_zip(path)
            StyledPopup.show_success(
                self,
                "Export Complete",
                f"Exported {result.files} visualizer preset file(s) to:\n{path.name}",
            )
        except Exception as exc:
            logger.exception("Failed to export visualizer presets: %s", exc)
            StyledPopup.show_error(
                self,
                "Export Failed",
                "Failed to export visualizer presets.\nSee log for details.",
            )

    def _show_import_visualizers_menu(self) -> None:
        """Show visualizer import choices for archives/files or whole folders."""
        menu = QMenu(self)
        menu.setStyleSheet(build_settings_menu_stylesheet())

        files_action = menu.addAction("Import Zip Or JSON Files...")
        files_action.triggered.connect(self._on_import_visualizer_files_clicked)

        folder_action = menu.addAction("Import Presets Folder...")
        folder_action.triggered.connect(self._on_import_visualizer_folder_clicked)

        btn = self.import_visualizers_btn
        menu.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _on_import_visualizer_files_clicked(self) -> None:
        """Import a visualizer preset zip archive or loose JSON preset files."""
        try:
            try:
                base_dir = Path.home() / "Documents"
            except Exception as e:
                logger.debug("[SETTINGS] Exception suppressed: %s", e)
                base_dir = Path.cwd()
            if not base_dir.exists():
                base_dir = Path.cwd()

            file_paths, _ = QFileDialog.getOpenFileNames(
                self,
                "Import Visualizer Presets",
                str(base_dir),
                "Visualizer Presets (*.zip *.json);;All Files (*)",
            )
            if not file_paths:
                return

            paths = [Path(p) for p in file_paths]
            zip_paths = [p for p in paths if p.suffix.lower() == ".zip"]
            json_paths = [p for p in paths if p.suffix.lower() == ".json"]

            if len(zip_paths) == 1 and len(paths) == 1:
                result = import_visualizer_presets_archive(zip_paths[0])
            elif json_paths and len(json_paths) == len(paths):
                result = import_visualizer_preset_json_files(json_paths)
            else:
                StyledPopup.show_error(
                    self,
                    "Import Failed",
                    "Select one .zip archive or one or more .json preset files.",
                )
                return

            self._refresh_visualizer_import_state()
            StyledPopup.show_success(
                self,
                "Import Complete",
                f"Imported {result.files} visualizer preset file(s).",
            )
        except Exception as exc:
            logger.exception("Failed to import visualizer presets: %s", exc)
            StyledPopup.show_error(
                self,
                "Import Failed",
                "Failed to import visualizer presets.\nSee log for details.",
            )

    def _on_import_visualizer_folder_clicked(self) -> None:
        """Import a whole visualizer preset folder as the active curated tree."""
        try:
            try:
                base_dir = Path.home() / "Documents"
            except Exception as e:
                logger.debug("[SETTINGS] Exception suppressed: %s", e)
                base_dir = Path.cwd()
            if not base_dir.exists():
                base_dir = Path.cwd()

            folder_path = QFileDialog.getExistingDirectory(
                self,
                "Import Visualizer Presets Folder",
                str(base_dir),
            )
            if not folder_path:
                return

            result = import_visualizer_presets_folder(folder_path)
            self._refresh_visualizer_import_state()
            StyledPopup.show_success(
                self,
                "Import Complete",
                f"Imported {result.files} visualizer preset file(s).",
            )
        except Exception as exc:
            logger.exception("Failed to import visualizer preset folder: %s", exc)
            StyledPopup.show_error(
                self,
                "Import Failed",
                "Failed to import the visualizer preset folder.\nSee log for details.",
            )

    def _refresh_visualizer_import_state(self) -> None:
        # V7 moved Visualizer preset presentation out of Widgets. Refresh the
        # top-level owner only if it already exists; importing presets must not
        # defeat lazy top-level admission by constructing a dormant tab.
        try:
            tab = self.__dict__.get('visualizers_tab')
            if tab is not None:
                reload_settings = getattr(tab, 'load_from_settings', None)
                if callable(reload_settings):
                    reload_settings()
        except Exception:
            logger.debug("Failed to reload Visualizers tab after visualizer import", exc_info=True)

        try:
            notice = getattr(self, "reset_notice_label", None)
            if notice is not None:
                notice.setText("Visualizer presets imported!")
                notice.setVisible(True)

                def _hide_notice() -> None:
                    notice.setVisible(False)

                self._schedule_runtime_single_shot(2000, _hide_notice)
        except Exception:
            logger.debug("Failed to show visualizer import notice label", exc_info=True)
    
    def make_more_options_menu(self) -> QMenu:
        """The more options menu, not opened."""
        menu = QMenu(self)
        menu.setStyleSheet(build_settings_menu_stylesheet())
        
        # Open logs folder
        logs_action = menu.addAction("Open Logs Folder")
        logs_action.triggered.connect(self._open_logs_folder)
        
        # Open settings folder
        settings_action = menu.addAction("Open Settings Folder")
        settings_action.triggered.connect(self._open_settings_folder)
        
        menu.addSeparator()
        
        # GitHub link
        github_action = menu.addAction("GitHub Repository")
        github_action.triggered.connect(lambda: open_url(
            "https://github.com/Basjohn/ShittyRandomPhotoScreenSaver", prefer_direct=True, source="settings_menu"))
        return menu

    def _show_more_options_menu(self) -> None:
        """Show the more options context menu below its button."""
        btn = self.more_options_btn
        self.make_more_options_menu().exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _open_folder(self, folder: Path) -> None:
        from core.windows.secure_url_launcher import open_folder

        message = open_folder(folder)
        if message:
            StyledPopup.show_info(self, "Open Folder", message)

    def _open_logs_folder(self) -> None:
        """Open the logs folder in file explorer."""
        try:
            logs_path = get_log_dir()
            if not logs_path.exists():
                logs_path.mkdir(parents=True, exist_ok=True)
            self._open_folder(logs_path)
        except Exception:
            logger.debug("Failed to open logs folder", exc_info=True)
    
    def _open_settings_folder(self) -> None:
        """Open the settings folder in file explorer."""
        try:
            settings_path = self._settings.get_settings_dir()
            if not settings_path.exists():
                settings_path.mkdir(parents=True, exist_ok=True)
            self._open_folder(settings_path)
        except Exception:
            logger.debug("Failed to open settings folder", exc_info=True)

    def _on_export_settings_clicked(self) -> None:
        """Export the current settings profile to an SST snapshot file."""

        try:
            # Prefer the user's Documents folder as a sensible default
            # location for human-edited snapshots; fall back to CWD.
            try:
                base_dir = Path.home() / "Documents"
            except Exception as e:
                logger.debug("[SETTINGS] Exception suppressed: %s", e)
                base_dir = Path.cwd()

            if not base_dir.exists():
                base_dir = Path.cwd()

            profile = self._settings.get_application_name().replace(" ", "_")
            default_path = str(base_dir / f"SRPSS_Settings_{profile}.sst")
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "Export Settings Snapshot",
                default_path,
                "Settings Snapshot (*.sst *.json);;All Files (*)",
            )

            if not file_path:
                return

            ok = False
            try:
                ok = bool(self._settings.export_to_sst(file_path))
            except Exception:
                logger.exception("Export to SST failed")
                ok = False

            if not ok:
                StyledPopup.show_error(
                    self,
                    "Export Failed",
                    "Failed to export settings snapshot.\nSee log for details.",
                )
            else:
                StyledPopup.show_success(
                    self,
                    "Export Complete",
                    f"Settings exported to:\n{Path(file_path).name}",
                )
        except Exception as exc:
            logger.exception("Unexpected error during settings export: %s", exc)
            StyledPopup.show_error(
                self,
                "Export Failed",
                "Failed to export settings snapshot.\nSee log for details.",
            )

    def _on_import_settings_clicked(self) -> None:
        """Import all of a snapshot or chosen categories, then refresh every tab."""

        from ui.settings_import import run_settings_import
        try:
            if not run_settings_import(self, self._settings):
                return
        except Exception as exc:
            logger.exception("Unexpected error during settings import: %s", exc)
            StyledPopup.show_error(self, "Import Failed", "Failed to import settings snapshot.\nSee log for details.")
            return
        try:
            self._reload_all_tab_settings()
        except Exception:
            logger.debug("Failed to reload settings tabs after SST import", exc_info=True)

    def _toggle_maximize(self) -> None:
        """Toggle window maximize state manually."""
        if self._is_maximized:
            self._restore_from_maximize()
        else:
            self._apply_maximized_geometry()

    def _screen_available_rect(self) -> QRect:
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else self.geometry()

    def _apply_maximized_geometry(self) -> None:
        # A slide still running ends first: the normal rect kept for the restore is the settled one (Window Motion).
        self._window_motion.settle()
        self._normal_geometry = self.geometry()
        self._is_maximized = True
        self.title_bar.maximize_btn.set_restores(True)
        available = self._screen_available_rect()
        # Reduce by a pixel to avoid overlapping taskbar bounds on some DPIs
        available.adjust(0, 0, -1, -1)
        self.setGeometry(available)
        self._update_shell_chrome()

    def _restore_from_maximize(self) -> None:
        target = self._normal_geometry
        self._is_maximized = False
        self.title_bar.maximize_btn.set_restores(False)
        if target is not None:
            self.setGeometry(target)
        self._normal_geometry = self.geometry()
        self._update_shell_chrome()

    def _update_shell_chrome(self) -> None:
        """Adjust layout margins and shadow visibility for current state."""
        if hasattr(self, "_outer_layout"):
            self._outer_layout.setContentsMargins(0, 0, 0, 0)
        for grip in getattr(self, "corner_size_grips", {}).values():
            grip.setVisible(not self._is_maximized)
        self._round_native_corners()

    def _round_native_corners(self) -> None:
        """Windows 11 rounds the window itself, square while maximised: only it can clip the blur behind it."""
        from core.windows.dwm_corners import round_window
        round_window(int(self.winId()), not self._is_maximized)
    
    def resizeEvent(self, event):
        """Handle resize event to position size grip and save geometry."""
        super().resizeEvent(event)
        forged_edge = getattr(self, "_forged_edge", None)
        if forged_edge is not None:
            forged_edge.track_parent()


        # Four independent invisible corner grips; QSizeGrip supplies the
        # native corner direction, including opposite-edge anchoring.
        try:
            grips = getattr(self, "corner_size_grips", {})
            if grips:
                parent = self.size_grip.parentWidget() or self
                pw, ph = parent.width(), parent.height()
                inset = 0 if self._is_maximized else SETTINGS_SIZE_GRIP_INSET
                for corner, grip in grips.items():
                    x = inset if corner.endswith("left") else pw - grip.width() - inset
                    y = inset if corner.startswith("top") else ph - grip.height() - inset
                    grip.move(x, y)
                    grip.raise_()
        except Exception as e:
            logger.debug("[SETTINGS] Exception suppressed: %s", e)
        
        # Geometry is saved once, on close: every exit path closes the dialog.
        
        # Keep About header images scaled appropriately for the current
        # dialog width, but guard in case the About tab has not been
        # constructed yet.
        try:
            self._update_about_header_images()
        except Exception as e:
            logger.debug("[SETTINGS] Exception suppressed: %s", e)
    
    def showEvent(self, event):
        show_start = time.perf_counter()
        _record_diagnostic_stage("settings_show_event_begin")
        if not event.spontaneous():
            # Before the native show, once until a close: Windows' transition off while Fade or Slide is on; Fade
            # starts at opacity 0, Slide past its edge (never from a maximized Settings).
            self._window_motion.prepare_show(slide_allowed=not self._is_maximized)
            self._round_native_corners()
            self.setFocus(Qt.FocusReason.OtherFocusReason)      # else Qt gives it to Minimise, and Space minimises
        super().showEvent(event)
        _record_diagnostic_stage("settings_show_event_after_super")
        # Clear the construction-time activation guard so the window can
        # receive focus normally now that it has visible content.
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        _record_diagnostic_stage("settings_show_event_activation_enabled")
        self._start_background_tab_hydration()
        self._wallpaper_seed.schedule()
        self._after_the_open()


        # AccentPolicy is the native composition contract for this layered
        # QWidget. Apply the selected material once during the normal first-show
        # lifecycle; unlike the discarded DWM system-backdrop experiment it does
        # not depend on a redirection-bitmap/expose boundary.
        if not self._backdrop_applied:
            blur_start = time.perf_counter()
            self._apply_native_backdrop_theme(_SETTINGS_THEME)
            self._log_perf_event("SettingsDialog.showEvent.blur", blur_start)

        # Reset cached width so images rescale on every show
        try:
            self._about_last_card_width = 0
        except Exception:
            pass
        # Defer image scaling until after Qt processes layout geometry
        try:
            self._schedule_runtime_single_shot(
                0,
                self._update_about_header_images,
            )
        except Exception as e:
            logger.debug("[SETTINGS] Exception suppressed: %s", e)
        self._log_perf_event("SettingsDialog.showEvent.total", show_start)
        _record_diagnostic_stage("settings_show_event_complete")
    
    def paintEvent(self, event):
        """Paint the opaque material underlay, if any, beneath the content.

        The forged rounded edge (shared with the Studio's frameless window) is painted over the content by
        ``self._forged_edge`` (``ui/settings_window_edge.py``)."""
        if self._material_underlay is None:
            return
        painter = QPainter(self)
        paint_material_underlay(painter, QRectF(self.rect()), maximized=self._is_maximized,
                                underlay=self._material_underlay,
                                corner_radius=_dialog_corner_radius())
        painter.end()

    def _forged_edge_state(self) -> tuple[bool, QColor]:
        return self._is_maximized, SETTINGS_OUTER_BORDER_COLOR

    def keyPressEvent(self, event):
        """Enter/Return/Escape close through closeEvent (never a bare hide or minimize)."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            # Escape too: QDialog's default reject() would hide the dialog without
            # closeEvent (no unsaved-changes prompts, no close flush). A key held down closes nothing: its first press
            # may have been a button's, which moved the focus on.
            if event.isAutoRepeat():
                return
            self.close_interactively()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        """Handle mouse press for window dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            # The four native grips own their corner hit areas; Settings drag
            # starts only outside those areas.
            for grip in getattr(self, "corner_size_grips", {}).values():
                rect = QRect(grip.mapTo(self, QPoint(0, 0)), grip.size())
                if rect.contains(event.pos()):
                    super().mousePressEvent(event)
                    return
            
            if self._is_maximized:
                cursor_ratio = 0.5
                if self.width() > 0:
                    cursor_ratio = max(0.05, min(0.95, event.position().x() / self.width()))
                self._restore_from_maximize()
                # Position window so cursor stays over same relative spot
                new_x = int(event.globalPosition().x() - self.width() * cursor_ratio)
                new_y = int(event.globalPosition().y() - self.title_bar.height() // 2)
                self.move(new_x, new_y)
                self._normal_geometry = self.geometry()
            
            # Otherwise, dragging
            self._dragging = True
            self._drag_did_move = False
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        """Handle mouse move for window dragging."""
        if self._dragging and event.buttons() == Qt.MouseButton.LeftButton:
            position = event.globalPosition().toPoint() - self._drag_pos
            if position != self.frameGeometry().topLeft():
                self._drag_did_move = True
                self.move(position)
            event.accept()

    def mouseReleaseEvent(self, event):
        """Handle mouse release to stop dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            was_dragging = self._dragging
            self._dragging = False
            event.accept()
            if was_dragging and not self._is_maximized and self._drag_did_move:
                screen = QGuiApplication.screenAt(event.globalPosition().toPoint())
                if screen is None:
                    screen = QGuiApplication.primaryScreen()
                if screen is not None:
                    top_threshold = screen.availableGeometry().top() + 5
                    if event.globalPosition().toPoint().y() <= top_threshold:
                        self._apply_maximized_geometry()
                if not self._is_maximized:
                    self._settle_window_placement()
            self._drag_did_move = False

    @staticmethod
    def _rect_tuple(rect: QRect) -> tuple[int, int, int, int]:
        return rect.x(), rect.y(), rect.width(), rect.height()

    def _placement_screen(self):
        """Choose the screen containing the largest area of the window.

        Crossing monitors works normally while dragging; on release the window
        settles into whichever screen contains most of it (the primary one when
        none does). By geometry, never ``self.screen()`` (R-278).
        """
        from ui.widget_screen import screen_for_rect

        return screen_for_rect(self.frameGeometry())

    def _settle_window_placement(self) -> None:
        """Snap/clamp once at gesture completion; never on live mouse moves."""
        if self._is_maximized:
            return
        screen = self._placement_screen()
        if screen is None:
            return
        rect = self._rect_tuple(self.geometry())
        settled = settle_settings_rect(
            rect,
            self._rect_tuple(screen.availableGeometry()),
            (self.minimumWidth(), self.minimumHeight()),
        )
        if settled != rect:
            self.setGeometry(*settled)

    def _save_geometry(self):
        """Save window geometry to settings (while Settings slides, the rect it settles on)."""
        if not self._is_maximized:
            settled = self._window_motion.settled_rect()
            x, y, width, height = settled if settled is not None else (self.x(), self.y(), self.width(), self.height())
            self._settings.set('ui.dialog_geometry', {
                'x': x,
                'y': y,
                'width': width,
                'height': height
            })
            self._settings.save()
    
    def _restore_geometry(self):
        """Restore window geometry from settings."""
        geometry = self._settings.get('ui.dialog_geometry', {})
        if geometry:
            x_saved = int(geometry.get('x', 100))
            y_saved = int(geometry.get('y', 100))
            w_saved = int(geometry.get('width', 1000))
            h_saved = int(geometry.get('height', 760))

            # Find which screen the saved position belongs to
            target_screen = QGuiApplication.screenAt(QPoint(x_saved, y_saved))
            
            # Fallback to primary if off-screen or monitor unplugged
            if target_screen is None:
                target_screen = QGuiApplication.primaryScreen()

            if target_screen is not None:
                available = target_screen.availableGeometry()

                # Same containment policy as manual placement, without
                # proximity snapping during session restore.
                x, y, width, height = settle_settings_rect(
                    (x_saved, y_saved, w_saved, h_saved),
                    self._rect_tuple(available),
                    (self.minimumWidth(), self.minimumHeight()),
                    snap_distance=0,
                )

                self.resize(width, height)
                self.move(x, y)
                logger.debug(
                    "Restored dialog geometry: x=%s, y=%s, w=%s, h=%s (Screen: %s)",
                    x, y, width, height, target_screen.name()
                )
            else:
                # Last resort fallback
                self.move(x_saved, y_saved)
                self.resize(w_saved, h_saved)
                logger.debug("Restored dialog geometry (no screen info): %s", geometry)

def _refresh_live_settings_dialogs(theme: SettingsThemeSpec) -> None:
    """Refresh all live Settings shells after the active ThemeSpec changes."""

    _install_settings_dialog_theme(theme)
    for dialog in tuple(_LIVE_SETTINGS_DIALOGS):
        try:
            dialog._refresh_live_shell_theme(theme)
        except RuntimeError:
            # Qt can delete the C++ object just before its Python weakref clears.
            continue


# settings_theme.py owns root QSS; control_shadow.py owns shadow refreshes.
_THEME_UNSUBSCRIBE = subscribe_settings_theme(_refresh_live_settings_dialogs)
