"""The player's window (``Docs/Architecture/Player_Window.md``): a plain window like any application's, in the SMP build and
in the Dashboard's Full view. This is its life: it opens once and whole where it was left, is moved, sized and changes its
state by our bar as by the system, and ends from the event loop. What state it is in the system is asked (``WindowsStates``,
``QtStates``); where it stands is kept for Small and for Full each (``place.py``).

What is to stand in it goes into the shell's item ``playerContent``. Its owner hears ``closeRequested`` and decides what a
close means: the window never ends by itself.
"""
from __future__ import annotations

import sys
import weakref
from pathlib import Path
from typing import Any, NamedTuple

from PySide6.QtCore import Property, QObject, QPoint, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QGuiApplication
from PySide6.QtQuick import QQuickItem, QQuickWindow

from core.logging.logger import get_logger
from smp.window.place import FULL_SCREEN, MAXIMISED, MINIMISED, NORMAL, Places, centred_on, ground_under, place_on, rect_on
from ui.quick_shell import QuickShellHost
from ui.window_life import FirstShow, end_window

logger = get_logger(__name__)

TITLE = "ShittyMusicPlayer"


class View(NamedTuple):
    """Small or Full: its least size, and its size and state at its first time; in logical pixels."""
    minimum: tuple[int, int]
    size: tuple[int, int]
    state: str


SMALL, FULL = "small", "full"
VIEWS = {SMALL: View((320, 160), (640, 280), NORMAL), FULL: View((960, 600), (1500, 870), MAXIMISED)}


class PlayerShell(QuickShellHost):
    qml_dir = Path(__file__).resolve().parent / "qml"
    qml = "PlayerShell.qml"
    bridge_name = "player"


class _Window(QQuickWindow):
    closeRequested = Signal()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        """Never accepted: Qt would destroy the native window at once, under what still draws in it."""
        event.ignore()
        self.closeRequested.emit()


class _Bridge(QObject):
    """What the QML sees. The engine outlives the window for a moment and keeps this with it, so it holds the window only
    as long as that lives."""

    themeChanged = Signal()
    stateChanged = Signal()

    def __init__(self, owner: "PlayerWindow", theme: dict) -> None:
        super().__init__()
        self._owner = weakref.ref(owner)
        self._theme, self._state = theme, NORMAL

    def set_theme(self, theme: dict) -> None:
        self._theme = theme
        self.themeChanged.emit()

    def set_state(self, state: str) -> None:
        self._state = state
        self.stateChanged.emit()

    title = Property(str, lambda self: TITLE, constant=True)
    theme = Property("QVariant", lambda self: self._theme, notify=themeChanged)
    state = Property(str, lambda self: self._state, notify=stateChanged)

    def _ask(self, name: str, *values) -> None:
        owner = self._owner()
        if owner is not None:
            getattr(owner, name)(*values)

    @Slot()
    def moveAsked(self) -> None:
        self._ask("start_move")

    @Slot(int)
    def resizeAsked(self, edges: int) -> None:
        self._ask("start_resize", edges)

    @Slot()
    def minimiseAsked(self) -> None:
        self._ask("minimise")

    @Slot()
    def maximiseAsked(self) -> None:
        self._ask("toggle_maximised")

    @Slot()
    def fullScreenAsked(self) -> None:
        self._ask("toggle_full_screen")

    @Slot()
    def closeAsked(self) -> None:
        owner = self._owner()
        if owner is not None:
            # From the event loop: whoever hears it ends the engine this call comes from.
            QTimer.singleShot(0, owner, owner.closeRequested.emit)


class PlayerWindow(QObject):
    presented = Signal()                # its first frame is drawn
    revealed = Signal()                 # and it stands on the screen
    stateChanged = Signal(str)
    closeRequested = Signal()
    lost = Signal()                     # the window is gone without ``end``
    failed = Signal(str)

    #: So long it stands still before its place is written: a hand that drags it writes once.
    AT_REST_MS = 1000
    #: How long a first frame may take. After it the window stands there as it is: late, never invisible.
    REVEAL_CEILING_MS = 5000

    def __init__(self, settings: Any, *, view: str = FULL) -> None:
        """``settings``: the app's own, where the places are kept."""
        super().__init__()
        from rendering.quick import bootstrap
        from ui.app_icon import apply_application_icon
        from ui.studio.theme import studio_theme, subscribe_studio_theme

        bootstrap.start_app_backend()
        self.view = view
        self._places = Places(settings)
        self._state: str | None = None
        self._presented = self._revealed = self._ended = self._looking = False
        self._at_rest = QTimer(self, singleShot=True, interval=self.AT_REST_MS)
        self._at_rest.timeout.connect(self._remember)
        self.window = window = _Window()
        window.setTitle(TITLE)
        apply_application_icon(window)
        window.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        window.setPersistentSceneGraph(False)       # let go of in the hide, not in a destruction that comes later
        window.setPersistentGraphics(False)
        self._first_show = FirstShow(window, on_screen=self._on_screen, refused=self._on_refused)
        theme = studio_theme()
        window.setColor(QColor(theme["bg"]))
        hosted = bootstrap.host_or_quit_quick_window(window, reason="player_window",
                                                     degraded="the player's window has no Visualizer")
        self._links: list[tuple[Any, Any]] = []
        self.host = None
        try:
            self.host = PlayerShell.build(window, _Bridge(self, theme))
            self._states = self._make_states(bootstrap.native_core() if hosted is not None else None)
            self._states.hold_minimum(VIEWS[view].minimum)
        except BaseException:
            if self.host is not None:
                end_window(window, self.host)
            else:
                window.deleteLater()
            self.deleteLater()
            raise
        self.content = self.host.root.findChild(QQuickItem, "playerContent")
        self._unsubscribe = subscribe_studio_theme(self._set_theme)
        self._follow()

    def _make_states(self, core: Any) -> Any:
        if sys.platform != "win32":
            from smp.window.qt_states import QtStates

            return QtStates(self.window)
        if core is None:
            raise RuntimeError("the player's window has its frame from the native core, and there is none")
        from smp.window.windows_states import WindowsStates

        bar = self.host.root.findChild(QQuickItem, "playerTitleBar")
        states = WindowsStates(self.window, core, grip=bar.property("grip"), corner=bar.property("corner"))
        button = next(item for item in _items(bar) if item.property("action") == "maximize")
        states.set_maximise_button(button)
        return states

    def _follow(self) -> None:
        """Every sign that its place, its state or the monitors have changed. Each asks for one look from the event loop,
        however many come together."""
        window, app = self.window, QGuiApplication.instance()
        links = [(window.frameSwapped, self._on_swapped, Qt.ConnectionType.QueuedConnection),
                 (window.closeRequested, self.closeRequested.emit), (window.sceneGraphError, self._on_scene_error),
                 (window.destroyed, self._on_destroyed), (window.activeChanged, self._on_active),
                 (app.screenAdded, self._on_screens), (app.screenRemoved, self._on_screens)]
        links += [(signal, self._look_soon) for signal in (
            window.xChanged, window.yChanged, window.widthChanged, window.heightChanged, window.windowStateChanged,
            window.screenChanged)]
        links += [(signal, self._moved) for signal in (
            window.xChanged, window.yChanged, window.widthChanged, window.heightChanged)]
        for signal, slot, *kind in links:
            signal.connect(slot, *kind)
            self._links.append((signal, slot))
        self._followed: list = []
        self._on_screens()

    # ------------------------------------------------------------------------------------------- it opens

    def open(self, near: QPoint | None = None) -> None:
        """Where it was left. The first time on the monitor of ``near`` (the card that was clicked); without one, and where
        its monitor is gone, on the one the mouse is on."""
        rect, state = self._where(self.view, near)
        window, states = self.window, self._states
        states.before_the_show(rect, state)
        states.dress(state)
        cloaked = self._first_show.cloak()
        window.show()
        states.shown(rect, state)
        if not cloaked:
            window.requestActivate()
        self._look()
        QTimer.singleShot(self.REVEAL_CEILING_MS, self, self._reveal_at_last)

    def _where(self, view: str, near: QPoint | None) -> tuple[tuple[int, int, int, int], str]:
        grounds, look, place = self._states.grounds(), VIEWS[view], self._places.of(view)
        ground = next((one for one in grounds if place is not None and one.name == place.monitor), None)
        if ground is None:
            at = near if near is not None and place is None else QCursor.pos()
            screen = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
            corner = screen.geometry().topLeft()
            ground = ground_under((corner.x(), corner.y(), corner.x() + 1, corner.y() + 1), grounds)
        if place is None:
            return centred_on(ground, look.size, look.minimum), look.state
        return rect_on(ground, place, look.minimum), place.state

    def _on_swapped(self) -> None:
        if self._ended:
            return
        if not self._presented:
            self._presented = True
            self.presented.emit()
            if not self._ended:
                self._first_show.reveal()
        else:
            self._first_show.swapped()

    def _reveal_at_last(self) -> None:
        if not self._ended and not self._revealed:
            logger.warning("[PLAYER WINDOW] No frame for %d ms: it is shown as it is", self.REVEAL_CEILING_MS)
            self._first_show.reveal(now=True)

    def _on_screen(self) -> None:
        if not self._revealed:
            self._revealed = True
            self.revealed.emit()

    def _on_refused(self) -> None:
        self.failed.emit("the player's window could not be put on the screen")

    # -------------------------------------------------------------------------------------- its state, its place

    def state(self) -> str:
        """``normal``, ``maximised``, ``full screen`` or ``minimised``: what the system says now."""
        return self._states.state()

    def minimise(self) -> None:
        self._states.minimise()

    def toggle_maximised(self) -> None:
        self._states.toggle_maximised()
        self._look_soon()

    def toggle_full_screen(self) -> None:
        self._states.toggle_full_screen()
        self._look_soon()

    def come_forward(self) -> None:
        """Before the others and active, also out of the taskbar. One that is still coming up comes up so by itself."""
        if not self._ended and not self._first_show.cloaked:
            self._states.come_forward()

    def change_view(self, view: str) -> None:
        """Small or Full, each where it was left."""
        if view == self.view:
            return
        self._remember()
        rect, state = self._where(view, self.window.geometry().center())
        self.view = view
        self._states.hold_minimum(VIEWS[view].minimum)
        self._states.stand(rect, state)
        self._look_soon()

    def start_move(self) -> None:
        """Out of a maximised window the system brings it under the hand itself. In full screen it stays."""
        if self.state() != FULL_SCREEN:
            self.window.startSystemMove()

    def start_resize(self, edges: int) -> None:
        if self.state() == NORMAL:
            self.window.startSystemResize(Qt.Edge(int(edges)))

    def _look_soon(self, *_what) -> None:
        if not self._looking and not self._ended:
            self._looking = True
            QTimer.singleShot(0, self, self._look)

    def _look(self) -> None:
        self._looking = False
        if self._ended:
            return
        self._states.settle()
        state = self._states.state()
        if state == self._state:
            return
        self._state = state
        if state != MINIMISED:
            self._states.dress(state)
            self.host.bridge.set_state(state)
        if self._revealed:
            self._remember()
        self.stateChanged.emit(state)

    def _on_screens(self, *_screen) -> None:
        # From the application's own list, never the window's ``screen()`` (R-278).
        for screen in QGuiApplication.screens():
            if not any(one is screen for one in self._followed):
                self._followed.append(screen)
                for signal in (screen.geometryChanged, screen.availableGeometryChanged):
                    signal.connect(self._look_soon)
                    self._links.append((signal, self._look_soon))
        self._look_soon()

    def _moved(self, *_what) -> None:
        """Its place is written when it has come to rest, whoever moved it: a hand, a key of the system's, a monitor that
        went. And at once when its state changes, when it is left for another window and at its end."""
        if self._revealed and not self._ended:
            self._at_rest.start()

    def _on_active(self) -> None:
        if self._revealed and not self._ended and not self.window.isActive():
            self._remember()

    def _remember(self) -> None:
        self._at_rest.stop()
        rect, state, seen = self._states.standing()
        grounds = self._states.grounds()
        ground, on = ground_under(rect, grounds), ground_under(seen, grounds)
        if ground is not None:
            self._places.keep(self.view, place_on(ground, rect, state, monitor=on.name))

    # ------------------------------------------------------------------------------------------------- it ends

    def _set_theme(self, theme: dict) -> None:
        self.window.setColor(QColor(theme["bg"]))
        self.host.bridge.set_theme(theme)

    def _on_scene_error(self, _error, message: str) -> None:
        if not self._ended:
            self.failed.emit(f"Scene graph error: {message}")

    def _let_go(self) -> None:
        self._ended = True
        self._at_rest.stop()
        self._first_show.give_up()
        self._unsubscribe()
        links, self._links = self._links, []
        for signal, slot in links:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass                                            # its sender is gone: a monitor, the window itself

    def end(self) -> None:
        """Its place is kept, then it is hidden and destroyed from the event loop (``ui.window_life``)."""
        if self._ended:
            return
        if self._revealed:
            self._remember()
        self._let_go()
        end_window(self.window, self.host)
        self.deleteLater()

    def _on_destroyed(self, *_args) -> None:
        if self._ended:
            return
        self._let_go()
        self.lost.emit()
        self.host.retire()
        self.host.release_engine()
        self.deleteLater()


def _items(item: QQuickItem):
    for child in item.childItems():
        yield child
        yield from _items(child)


__all__ = ["FULL", "PlayerShell", "PlayerWindow", "SMALL", "TITLE", "VIEWS", "View"]
