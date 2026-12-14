"""System tray integration for ShittyRandomPhotoScreenSaver.

Provides a small, themed tray icon with a context menu for
opening Settings and exiting the screensaver when Interaction Mode
is enabled, and for restoring the displays after the overlay's Minimize
(a double click on the icon, or Restore, which shows only while minimized).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.logging.logger import get_logger
from core.resources.manager import ResourceManager
from core.resources.types import ResourceType
from ui.settings_menu_style import build_tray_menu_stylesheet


logger = get_logger(__name__)

class ScreensaverTrayIcon(QSystemTrayIcon):
    """Minimal system tray icon for the screensaver.

    Exposes high-level signals so the main entry point
    can wire Restore / Settings / Exit behaviour without this class
    needing additional dependencies.
    
    The tooltip is intentionally static; diagnostics belong to opt-in sidecars.
    """

    restore_requested = Signal()
    settings_requested = Signal()
    exit_requested = Signal()

    def __init__(self, app: QApplication, icon: Optional[QIcon] = None) -> None:
        # QSystemTrayIcon requires a QApplication to exist first; the
        # caller (main.py) guarantees this.
        super().__init__(parent=app)

        # Use provided icon if non-null; otherwise fall back to the
        # application icon so taskbar/systray stay consistent.
        tray_icon = icon or app.windowIcon()
        if not tray_icon.isNull():
            self.setIcon(tray_icon)

        self.setToolTip("SRPSS")

        # Build a small context menu through the narrow Settings-theme menu
        # renderer.  The tray no longer loads the legacy base stylesheet.
        menu = QMenu()

        try:
            menu.setStyleSheet(build_tray_menu_stylesheet())
        except Exception:
            logger.debug("Failed to apply semantic tray menu style", exc_info=True)

        restore_action = QAction("Restore", menu)
        restore_action.setVisible(False)       # only while minimized (set_restorable)
        settings_action = QAction("Settings", menu)
        exit_action = QAction("Exit", menu)

        restore_action.triggered.connect(self.restore_requested)
        settings_action.triggered.connect(self.settings_requested)
        exit_action.triggered.connect(self.exit_requested)

        menu.addAction(restore_action)
        menu.addAction(settings_action)
        menu.addSeparator()
        menu.addAction(exit_action)

        self.setContextMenu(menu)
        self._restore_action = restore_action
        self.activated.connect(self._on_activated)
        
        # Only show the icon if the system tray is available; if not,
        # log and leave the instance inert.
        if QSystemTrayIcon.isSystemTrayAvailable():
            try:
                self.show()
            except Exception:
                logger.debug("Failed to show system tray icon", exc_info=True)
        else:
            logger.info("System tray not available; skipping tray icon")

        # Register with the centralized ResourceManager so the icon is cleaned
        # up on shutdown with other Qt resources.
        try:
            manager = ResourceManager.get_or_create_app_shared()
            manager.register_qt(
                self,
                resource_type=ResourceType.GUI_COMPONENT,
                description="Screensaver system tray icon",
                group="qt",
            )
        except Exception:
            # Never let tray registration failure affect startup.
            logger.debug("Failed to register tray icon with ResourceManager", exc_info=True)

    def set_restorable(self, restorable: bool) -> None:
        """Show Restore while the displays are minimized (the ``minimized`` pause reason's edges). Parked with the
        Minimize glyph (``Docs/Future_Work/Minimize_Options.md``): nothing sets the reason, so Restore stays hidden."""
        self._restore_action.setVisible(bool(restorable))

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """A double click on the icon restores the displays (the engine ignores it unless they are minimized)."""
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.restore_requested.emit()
