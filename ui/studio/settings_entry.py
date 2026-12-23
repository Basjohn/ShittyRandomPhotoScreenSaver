"""How a Studio opens from a Settings page and gives the user back to it, whatever it edits.

The page's own opener (``ui.studio.settings_link.open_mode_studio`` for Visualizers,
``ui.studio.appearance.settings_link.open_theme_studio`` for appearance themes) builds the controller; what is the same
for every one of them is here: which window is concealed and where the Studio opens, Window Motion, a Studio's chrome that
follows the Settings theme, the ways a session ends, and what the user is told when it could not start.
"""
from __future__ import annotations

from typing import Any, Callable
import weakref

from core.logging.logger import get_logger

logger = get_logger(__name__)


def settings_presence(page, *, refresh: Callable[[], None] | None = None):
    """The concealment of ``page``'s Settings window, which returns to the same scroll position. ``refresh``: what the
    page reads again when it comes back."""
    from ui.studio.presence import WindowPresence

    area = getattr(page, "_scroll_area", None)
    bar = area.verticalScrollBar() if area is not None else None
    return WindowPresence(page.window(), capture_view=(lambda: bar.value()) if bar is not None else None,
                          restore_view=(lambda value: bar.setValue(int(value))) if bar is not None else None,
                          refresh=refresh)


def settings_anchor(page):
    """Where the Studio opens: over Settings. While Settings slides in (Window Motion), the rect it settles on, never a
    point of its path."""
    dialog = page.window()
    settled = getattr(dialog, "settled_frame_geometry", None)
    return settled() if callable(settled) else dialog.frameGeometry()


def settings_motion(settings):
    """Window Motion for the Studio's fades (``Visualizer_Studio.md`` section 4); None: no motion."""
    if settings is None:
        return None
    from core.settings.window_motion import read_window_motion
    try:
        return read_window_motion(settings)
    except Exception:
        logger.exception("[STUDIO] Window Motion unreadable: the Studio opens without motion")
        return None


def open_from_settings(page, controller) -> Any:
    """Open ``controller`` over ``page``'s Settings window and hold it there (``page._studio_controller``) until it ends."""
    from PySide6.QtWidgets import QApplication

    from ui.studio.theme import subscribe_studio_theme

    app = QApplication.instance()
    dialog = page.window()
    # Everything below outlives the session's own references (theme listeners, and slots Qt holds strongly on the
    # controller's own signals), so it holds the controller weakly: a strong closure over it is a cycle through Qt
    # connections that the garbage collector cannot see, and kept every closed Studio alive for the process.
    session = weakref.ref(controller)

    def set_theme(theme) -> None:
        current = session()
        if current is not None and current.bridge is not None:
            current.bridge.set_theme(theme)
            update_surface = getattr(current.surface, "apply_settings_theme", None)
            if callable(update_surface):
                from ui.settings_theme_runtime import get_active_settings_theme
                update_surface(get_active_settings_theme())
    unsubscribe = subscribe_studio_theme(set_theme) if controller.FOLLOWS_SETTINGS_THEME else lambda: None

    def finished(*_args) -> None:
        unsubscribe()
        current = session()
        if current is None:
            return
        try:
            dialog.destroyed.disconnect(current.close_for_settings_gone)
        except (RuntimeError, TypeError, AttributeError):
            pass
        if app is not None:
            try:
                app.aboutToQuit.disconnect(current.close_for_quit)
            except (RuntimeError, TypeError):
                pass
        if getattr(page, "_studio_controller", None) is current:
            page._studio_controller = None

    def report(message: str) -> None:
        finished()
        logger.error("[STUDIO] %s", message)
        try:
            from ui.styled_popup import StyledPopup
            StyledPopup(dialog, "Studio Unavailable", f"The Studio could not open.\n{message}",
                        icon_type="error", buttons=[("OK", "ok")]).exec()
        except Exception:
            logger.exception("[STUDIO] Could not show the Studio error")

    controller.closed.connect(finished)
    controller.failed.connect(report)
    try:
        dialog.destroyed.connect(controller.close_for_settings_gone)
    except (RuntimeError, TypeError, AttributeError):
        pass
    page._studio_controller = controller
    if app is not None:
        app.aboutToQuit.connect(controller.close_for_quit)
    controller.open()
    return controller


__all__ = ["open_from_settings", "settings_anchor", "settings_motion", "settings_presence"]
