"""The real Settings window drawn for the Theme Studio's stage (preview process only).

The window is the product's ``SettingsDialog`` over a profile of its own: its pages, its controls, its stylesheet. It is
shown to Qt and never to the screen (``WA_DontShowOnScreen``), and each frame is the window rendered at the stage's
scale, so its text and edges are drawn for the pixels they land on. Where the theme's material lets the desktop through,
the frame is see-through too; the Studio puts the backdrop photograph (or the real material) behind it.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

from ui.settings_dialog import SettingsDialog
from ui.studio.appearance.preview_protocol import ViewRequest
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

    def apply_theme(self, theme: Any) -> None:
        from ui.appearance_projection import project_settings_scope
        from ui.settings_theme_runtime import set_active_settings_theme

        set_active_settings_theme(project_settings_scope(theme.settings, name=theme.name))

    def show_page(self, request: ViewRequest) -> None:
        dialog = self._dialog
        index = dialog._tab_index_for_key(request.page)
        if index >= 0 and dialog.content_stack.currentIndex() != index:
            dialog._switch_tab(index, animate=False, remember=False)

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
        stage = QImage(width, height, QImage.Format.Format_RGBA8888_Premultiplied)
        stage.fill(0)
        painter = QPainter(stage)
        painter.drawImage((width - window.width()) // 2, (height - window.height()) // 2, window)
        painter.end()
        return stage

    def close(self) -> None:
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.close()


__all__ = ["SettingsPreview"]
