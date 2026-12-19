"""The notice shown when a settings file action (a save, an import, an export) waits on a disk that is not answering
(``core.settings.disk_owner``): Settings' own prompt, shown without a modal loop of its own and taken down when the
action completes."""
from __future__ import annotations

from typing import Callable

from core.logging.logger import get_logger
from core.settings.disk_owner import set_slow_file_action_notice

logger = get_logger(__name__)


def show_slow_disk_notice(message: str) -> Callable[[], None] | None:
    from PySide6.QtWidgets import QApplication
    from ui.styled_popup import StyledPopup
    parent = QApplication.activeWindow()
    popup = StyledPopup(parent, "Still Working", message, icon_type="warning", buttons=[])
    popup.setModal(False)
    popup.show()
    logger.info("[SETTINGS_DISK] Slow disk notice shown")

    def dismiss() -> None:
        popup.close()
        popup.deleteLater()
    return dismiss


def install() -> None:
    set_slow_file_action_notice(show_slow_disk_notice)
