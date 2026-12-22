"""What a page of the widgets view has open over its cards: the context menu, a card's own menu, PAUSED and the overlay
controls (preview process only).

All of it is the display scene's own. What opens at the pointer is opened by one: the window nobody sees is sent the
moves and presses it would get, so a row lights and a submenu stays open for the reason it does on a display.
"""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import Any, Final

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtQuick import QQuickItem
import shiboken6

#: Where the context menu opens, a share of the display: clear of the cards behind it, with room for its submenu.
_MENU_AT: Final = (0.33, 0.2)


def _items(root: QQuickItem) -> Iterator[QQuickItem]:
    stack = [root]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(item.childItems())


class OverCards:
    """Opens a page's part over the cards and holds it open."""

    def __init__(self, runtime: Any, window: Any, settings: Any) -> None:
        self._runtime = runtime
        self._window = window
        self._settings = settings
        self._root = runtime.scene_controller.scene_root
        self._named: dict[str, QQuickItem] = {}
        self._hold: Callable[[], None] | None = None
        self._openers: Mapping[str, Callable[[], Callable[[], None] | None]] = {
            "in_use": self._cards_in_use, "menu": self._menu, "submenu": self._submenu, "paused": self._paused}

    def open(self, page: str) -> None:
        """What ``page`` has over its cards, which are bound. Whatever another page had is gone."""
        self._dismiss()
        opener = self._openers.get(page)
        self._hold = opener() if opener is not None else None

    def hold(self) -> None:
        """Before each picture: a card that was built again since, or laid out anew, is under the pointer again."""
        if self._hold is not None:
            self._hold()

    def _dismiss(self) -> None:
        self._hold = None
        self._named.clear()
        QCoreApplication.sendEvent(self._window, QEvent(QEvent.Type.Leave))
        self._runtime.context_menu_model.dismiss()
        self._runtime.input_controller.set_interaction_mode_enabled(False)
        self._runtime.scene_controller.set_settings_paused_opacity(0.0)
        self._controls(0.0)

    # the pointer ----------------------------------------------------------------------------------------------------------
    def _item(self, name: str) -> QQuickItem | None:
        item = self._named.get(name)
        if item is None or not shiboken6.isValid(item):
            item = next((each for each in _items(self._root) if each.objectName() == name), None)
            if item is not None:
                self._named[name] = item
        return item

    def _send(self, kind: QEvent.Type, at: QPointF, button: Qt.MouseButton, held: Qt.MouseButton) -> None:
        QCoreApplication.sendEvent(self._window, QMouseEvent(kind, at, at, at, button, held,
                                                             Qt.KeyboardModifier.NoModifier))

    def _over(self, item: QQuickItem | None) -> QPointF | None:
        if item is None or item.width() <= 0.0:
            return None                                     # not laid out yet: the next picture finds it
        at = item.mapToScene(QPointF(item.width() / 2.0, item.height() / 2.0))
        self._send(QEvent.Type.MouseMove, at, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)
        return at

    def _tap(self, item: QQuickItem | None) -> None:
        at = self._over(item)
        if at is not None:
            left = Qt.MouseButton.LeftButton
            self._send(QEvent.Type.MouseButtonPress, at, left, left)
            self._send(QEvent.Type.MouseButtonRelease, at, left, Qt.MouseButton.NoButton)

    # what a page opens ----------------------------------------------------------------------------------------------------
    def _cards_in_use(self) -> Callable[[], None]:
        self._runtime.input_controller.set_interaction_mode_enabled(True)

        def hold() -> None:
            for popup, button in (("gmailActionPopup", "gmailMenuButton_0"),
                                  ("friendPulseActionPopup", "friendPulseMenuButton_0")):
                shown = self._item(popup)
                if shown is not None and not shown.isVisible():
                    self._tap(self._item(button))
            self._over(self._item("achievementConnectionInfo"))
        return hold

    def _open_menu(self) -> int:
        """The context menu is open. Which of its rows has the submenu of choices."""
        from core.settings.capability_activation import get_activated_transition_names
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor, resolve_effective_enabled_modes
        from rendering.quick.context_menu import build_quick_context_menu_entries

        transitions = get_activated_transition_names(self._settings.get("transitions"))
        modes = tuple((mode, get_visualizer_mode_descriptor(mode).display_name)
                      for mode in resolve_effective_enabled_modes(None))
        entries = build_quick_context_menu_entries(
            transition_names=transitions, current_transition=transitions[0], random_enabled=False, random_selectable=True,
            visualizer_modes=modes, current_visualizer=modes[0][0], visualizer_available=True, dimming_enabled=True,
            interaction_mode_enabled=False, interaction_mode_locked=False, edit_mode_active=False)
        model = self._runtime.context_menu_model
        model.replace_entries(entries)
        model.open_at(self._root.width() * _MENU_AT[0], self._root.height() * _MENU_AT[1])
        return next(at for at, entry in enumerate(entries) if any(child.checked for child in entry.children))

    def _menu_row(self, index: int) -> tuple[QQuickItem, QQuickItem] | None:
        """(a row of the menu, its submenu)."""
        surface = self._item("retainedContextMenuSurface")
        for item in _items(surface) if surface is not None else ():
            if item.objectName() == "retainedContextSubmenu" and item.parentItem().property("index") == index:
                return item.parentItem(), item
        return None

    def _menu(self) -> Callable[[], None]:
        """The pointer is on the row whose submenu is open."""
        index = self._open_menu()

        def hold() -> None:
            row = self._menu_row(index)
            if row is not None:
                self._over(row[0])
        return hold

    def _submenu(self) -> Callable[[], None]:
        """The pointer went on into the submenu, to a row that is not the chosen one."""
        index = self._open_menu()

        def hold() -> None:
            row = self._menu_row(index)
            if row is None:
                return
            if not row[1].isVisible():
                self._over(row[0])
            rows = [item for item in _items(row[1]) if item.property("modelData") is not None]
            rows.sort(key=lambda item: item.y())
            unchosen = [item for item in rows if not item.property("modelData")["checked"]]
            if unchosen:
                self._over(unchosen[len(unchosen) // 2])
        return hold

    def _paused(self) -> None:
        self._runtime.scene_controller.set_settings_paused_opacity(1.0)
        self._controls(1.0)

    def _controls(self, presence: float) -> None:
        """The corner's glyphs, as while the pointer is near them."""
        controls = self._item("overlayControls")
        if controls is not None:
            controls.setProperty("presence", presence)


__all__ = ["OverCards"]
