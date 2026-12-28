"""What opens over the Settings window, for the Theme Studio's stage (preview process only): popups, an open list, a menu,
a tooltip, the colour dialog.

They are the product's own windows, made by its own code and never on the screen. A popup or a dialog takes its colours
when it is made, so a page's guests are made anew for every theme.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QComboBox, QToolTip, QWidget
import shiboken6

#: Longer than a Studio stays open (ms).
_FOR_EVER: Final = 2**30


@dataclass(frozen=True, slots=True)
class Guest:
    window: QWidget
    at: QPoint                      # its top left corner in the Settings window


def _centred(window: QWidget, across: float, down: float, on: QWidget) -> Guest:
    """``window`` with its middle at these shares of ``on``, and inside it."""
    left, top = round(on.width() * across - window.width() / 2), round(on.height() * down - window.height() / 2)
    return Guest(window, QPoint(max(0, min(left, on.width() - window.width())), max(0, min(top, on.height() - window.height()))))


def popups(dialog: Any) -> list[Guest]:
    from ui.styled_popup import StyledPopup

    question = StyledPopup(dialog, "Reset Widget Positions",
                           "This puts every widget back where it was placed at first.<br>Your other settings stay as they are.",
                           "warning", buttons=[("Reset", "yes"), ("Cancel", "no")], default_button_index=1)
    done = StyledPopup(dialog, "Export Complete", "Exported 24 files to Presets.zip", "success")
    failed = StyledPopup(dialog, "Import Failed", "That file is not a settings snapshot.", "error")
    return [_centred(window, across, 0.70, dialog) for window, across in ((question, 0.33), (done, 0.59), (failed, 0.84))]


def _open_list(combo: QComboBox, dialog: Any) -> Guest:
    """``combo``'s list as it opens. Laid out by opening it, and closed again at once: an open one would hold the pointer."""
    window = combo.view().window()
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    combo.showPopup()
    combo.hidePopup()
    return Guest(window, combo.mapTo(dialog, QPoint(0, combo.height())))


def _widget(watched: Any) -> QWidget:
    """The widget that a filter was handed. A layout item that Python still holds from a page that is gone stands in its
    place when the new widget was made at the same address: that is let go, and the widget asked for again."""
    if isinstance(watched, QObject):
        return watched
    address = shiboken6.getCppPointer(watched)[0]
    shiboken6.invalidate(watched)
    return shiboken6.wrapInstance(address, QWidget)


def _tooltip(text: str, owner: QWidget, dialog: Any) -> Guest:
    """The application's tooltip over ``owner``. Qt makes it and shows it in one call: it is caught in between."""

    class Catcher(QObject):
        caught: QWidget | None = None

        def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt override
            if event.type() == QEvent.Type.Polish and (widget := _widget(watched)).metaObject().className() == "QTipLabel":
                widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
                self.caught = widget
            return False

    QToolTip.hideText()
    catcher = Catcher()
    app = QApplication.instance()
    app.installEventFilter(catcher)
    try:
        QToolTip.showText(owner.mapToGlobal(QPoint(0, 0)), text, owner, QRect(), _FOR_EVER)
    finally:
        app.removeEventFilter(catcher)
    if catcher.caught is None:
        raise RuntimeError("Qt made no tooltip")
    app.removeEventFilter(catcher.caught)                   # it would go, and delete itself, at the next press or focus
    return Guest(catcher.caught, owner.mapTo(dialog, QPoint(owner.width() // 2, owner.height() + 6)))


def lists_and_menus(dialog: Any) -> list[Guest]:
    tab = dialog.display_tab
    menu = dialog.make_more_options_menu()
    actions = menu.actions()
    actions[1].setEnabled(False)                            # no entry of it ever is; those of other menus are
    menu.adjustSize()
    menu.setActiveAction(actions[0])
    return [_open_list(tab.resample_filter_combo, dialog), Guest(menu, QPoint(round(dialog.width() * 0.62), round(dialog.height() * 0.34))),
            _tooltip("What the screensaver draws with.", tab.render_backend_combo, dialog)]


def colour_dialog(dialog: Any) -> list[Guest]:
    from ui.styled_popup import StyledColorPicker

    window = StyledColorPicker.make_dialog(QColor(122, 47, 143), dialog, "Choose Shared Widget Card Surface")
    window.adjustSize()
    return [_centred(window, 0.735, 0.52, dialog)]


GUESTS: Final[Mapping[str, Callable[[Any], list[Guest]]]] = {
    "popups": popups, "menus": lists_and_menus, "colours": colour_dialog,
}


def dismiss(guests: list[Guest]) -> None:
    """Every guest goes but an open list, which is its combo's own."""
    for guest in guests:
        if shiboken6.isValid(guest.window) and not isinstance(guest.window.parentWidget(), QComboBox):
            shiboken6.delete(guest.window)                  # at once: Qt would show its next tooltip in the one going


__all__ = ["GUESTS", "Guest", "dismiss"]
