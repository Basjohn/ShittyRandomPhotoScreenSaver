"""The real Settings window drawn for the Theme Studio's stage (preview process only).

The window is the product's ``SettingsDialog`` over a profile of its own: its pages, its controls, its stylesheet. It is
shown to Qt and never to the screen (``WA_DontShowOnScreen``), and each frame is the window rendered at the stage's
scale, so its text and edges are drawn for the pixels they land on. It stands on the backdrop photograph as it would on
the desktop: blurred behind it where Windows blurs (``preview_material``), cut to Windows' own round corners.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QBrush, QImage, QPainter, QTransform
from PySide6.QtWidgets import QWidget

from core import platform_paths
from core.windows.dwm_corners import SYSTEM_CORNER_RADIUS, system_rounds_corners
from ui.settings_dialog import SettingsDialog
from ui.studio.appearance.preview_material import BLUR_SIGMA, behind_window
from ui.studio.appearance.preview_protocol import ViewRequest
from ui.studio.appearance.preview_scene import backdrop_image
from ui.widgets.control_shadow import render_window

#: Room kept around the window, as a share of the stage's smaller side.
_MARGIN = 0.03
#: Where the window says it is: Qt lights what lies under the pointer from its position alone, on screen or not.
_OUT_OF_REACH = (-30000, -30000)


class _PreviewDialog(SettingsDialog):
    """``SettingsDialog`` without what it does for a session: no pages or Studio modules warmed behind the shown one."""

    def _start_background_tab_hydration(self) -> None:
        return None


class SettingsPreview:
    """One Settings window for the life of the preview process."""

    def __init__(self, settings: Any, themes_directory: Any) -> None:
        from core.animation.animator import AnimationManager
        from core.settings.window_motion import FADE_KEY, SLIDE_KEY

        settings.set_many({FADE_KEY: False, SLIDE_KEY: False})      # it opens where it is put, at once
        self._animations = AnimationManager()
        dialog = _PreviewDialog(settings, self._animations, themes_directory=themes_directory)
        self._animations.setParent(dialog)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        dialog.show()
        dialog.move(*_OUT_OF_REACH)
        if dialog.windowHandle() is not None:       # a window never on screen does not pass its place on by itself
            dialog.windowHandle().setPosition(*_OUT_OF_REACH)
        self._dialog = dialog
        self._parked: dict[int, QWidget] = {}
        self._sees_blur = False                     # Windows blurs what this theme's window lets through
        self._photograph: tuple[Any, QImage] | None = None
        self._behind: tuple[Any, QImage] | None = None

    def apply_theme(self, theme: Any) -> None:
        from ui.appearance_projection import project_settings_scope
        from ui.settings_theme_runtime import set_active_settings_theme

        window = project_settings_scope(theme.settings, name=theme.name)
        self._sees_blur = platform_paths.IS_WINDOWS and window.backdrop.mode != "off"
        set_active_settings_theme(window)

    def show_page(self, request: ViewRequest) -> None:
        dialog = self._dialog
        index, shown = dialog._tab_index_for_key(request.page), dialog.content_stack.currentIndex()
        if index < 0 or index == shown:
            return
        if index in self._parked:
            self._swap(index, self._parked.pop(index)).deleteLater()
        dialog._switch_tab(index, animate=False, remember=False)
        self._parked[shown] = self._swap(shown, QWidget())

    def _swap(self, index: int, page: QWidget) -> QWidget:
        """Put ``page`` in the window at ``index``; what was there is out of it. A theme change restyles every widget in
        the window: with the pages not shown outside of it, a colour being dragged costs one page, not all opened ones."""
        stack = self._dialog.content_stack
        before = stack.widget(index)
        stack.insertWidget(index, page)
        stack.removeWidget(before)
        before.setParent(None)
        return before

    def unsettled(self) -> bool:
        return False                # a widget paints what it is; what still loads repaints within the settle window

    def frame(self, request: ViewRequest) -> QImage:
        """The stage's pixels with the window centred in it, at most as large as on this screen."""
        dialog = self._dialog
        width, height = request.width, request.height
        room = min(width, height) * _MARGIN
        scale = min(request.dpr, (width - 2 * room) / dialog.width(), (height - 2 * room) / dialog.height())
        window = QImage(round(dialog.width() * scale), round(dialog.height() * scale),
                        QImage.Format.Format_RGBA8888_Premultiplied)
        window.fill(0)
        window.setDevicePixelRatio(scale)
        render_window(dialog, window)
        window.setDevicePixelRatio(1.0)
        rect = QRect((width - window.width()) // 2, (height - window.height()) // 2, window.width(), window.height())
        stage = self._ground(request)
        body = self._behind_window(request, rect, scale)
        painter = QPainter(body)
        painter.drawImage(0, 0, window)
        painter.end()
        radius = SYSTEM_CORNER_RADIUS * scale if system_rounds_corners() else 0.0
        painter = QPainter(stage)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        picture = QBrush(body)
        picture.setTransform(QTransform.fromTranslate(rect.x(), rect.y()))
        painter.setBrush(picture)
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()
        return stage

    def _ground(self, request: ViewRequest) -> QImage:
        """The photograph filling the stage, one of its own to draw on."""
        key = (request.backdrop, request.width, request.height)
        if self._photograph is None or self._photograph[0] != key:
            picture = backdrop_image(*key).convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
            self._photograph = (key, picture)
        return self._photograph[1].copy()

    def _behind_window(self, request: ViewRequest, rect: QRect, scale: float) -> QImage:
        """What lies behind the window, as the desktop shows it there."""
        ground = self._ground(request)
        if not self._sees_blur:
            return ground.copy(rect)
        key = (self._photograph[0], rect.getRect(), scale)
        if self._behind is None or self._behind[0] != key:
            picture = behind_window(ground, rect, BLUR_SIGMA * scale)
            self._behind = (key, picture.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied))
        return self._behind[1].copy()

    def close(self) -> None:
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.close()
        for page in self._parked.values():
            page.deleteLater()
        self._parked.clear()


__all__ = ["SettingsPreview"]
