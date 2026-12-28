"""What the monitors do while SRPSS runs: one comes, goes, wakes, or changes its size, scale or place.

Qt tells of it by many signals, a whole burst at a wake, and Windows may keep the same ``QScreen`` or put a new one with
the same facts in its place. So every signal only asks for one look, ``SETTLE_MS`` later (``look_again``). That look
decides (``Docs/Contracts.md``, "Runtime replacement and monitor topology"):

* nothing changed: after a resume the windows are put back where they belong;
* every display it is shown on is still the same, also where another monitor came or went, or the desktop moved it or
  made it primary: the running displays stay (``DisplayManager.displays_kept``);
* anything else: the engine rebuilds the generation (``DisplayManager.monitors_changed``).

A display SRPSS is shown on that is gone is told at once, and by the look when there are fewer screens than before
(``DisplayManager.display_lost``).

``DisplayManager`` holds the owner, a ``QObject`` under it, so its timer belongs to that generation. Nothing polls."""
from __future__ import annotations

import weakref
from collections.abc import Iterable
from typing import Any

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QGuiApplication, QScreen

from core.logging.logger import get_logger
from core.screen_labels import screen_labels
from rendering.custom_layout_contract import get_screen_signature, normalize_screen_signature, screen_presence_key

logger = get_logger(__name__)

SETTLE_MS = 250
_SCREEN_SIGNALS = ("geometryChanged", "availableGeometryChanged", "virtualGeometryChanged", "logicalDotsPerInchChanged",
                   "physicalDotsPerInchChanged")


def _scale(screen: QScreen) -> float:
    return round(float(screen.devicePixelRatio()), 3)


def screen_facts(index: int, screen: QScreen, is_primary: bool) -> tuple[object, ...]:
    """What of one screen asks for a rebuild when it changes: its place in the list, what it is, whether it is primary,
    its geometry and its scale. Never its work area: a taskbar that moves changes no window, and each window follows its
    own screen's (that signal still asks for a look)."""
    try:
        labels, geometry = screen_labels(screen), screen.geometry()
        return (index, labels.name, labels.manufacturer, labels.model, labels.serial, is_primary,
                (geometry.x(), geometry.y(), geometry.width(), geometry.height()), _scale(screen))
    except RuntimeError:
        return (index, "gone")                      # deleted by Qt under our hands: a change like any other


def _own_facts(screen: QScreen) -> tuple[str, int, int, float]:
    """What is a display's own: identity, size and scale. Its place in the list, its position and which one is
    primary are not: a monitor SRPSS is not shown on moves them."""
    geometry = screen.geometry()
    return (normalize_screen_signature(get_screen_signature(screen)), int(geometry.width()), int(geometry.height()),
            _scale(screen))


def _present_keys() -> set[str]:
    keys = set()
    for screen in QGuiApplication.screens():
        try:
            keys.add(screen_presence_key(get_screen_signature(screen)))
        except RuntimeError:
            pass                                    # deleted by Qt under our hands: it is not there
    return keys


def _current_signature() -> tuple[tuple[object, ...], ...]:
    primary = QGuiApplication.primaryScreen()
    return tuple(screen_facts(index, screen, screen is primary)
                 for index, screen in enumerate(QGuiApplication.screens()))


class MonitorWatch(QObject):
    """One manager's watch over the monitors, from its construction to ``stop``."""

    def __init__(self, manager: Any) -> None:
        super().__init__(manager)
        self._manager_ref = weakref.ref(manager)
        #: ``screen_facts`` of every screen, as the last look found them.
        self.signature: tuple[tuple[object, ...], ...] = ()
        #: ``_own_facts`` of the screens this generation was built on, by the index its displays carry.
        self._built_on: tuple[tuple[str, int, int, float], ...] = ()
        #: Their identities, once a change left the running displays alone: their numbers are no longer the live list's,
        #: so a route goes by the list they came from. None: the live list.
        self.kept_identities: tuple[str, ...] | None = None
        self._screens: list[QScreen] = []           # whose signals are connected
        self._is_pending = False
        self._has_resumed = False                   # kept apart from the first signal's reason: a resume may come second
        self._app = QGuiApplication.instance()
        if self._app is None:
            return
        for name, slot in self._app_routes():
            getattr(self._app, name).connect(slot)
        self._follow_screens()                      # before the first signature: no change may fall between the two
        self.signature = _current_signature()
        logger.info("Monitor detection enabled (%d screens)", len(self.signature))

    def stop(self) -> None:
        """Let go of every signal; a look that is still waiting does nothing."""
        app, self._app = self._app, None
        self._is_pending = self._has_resumed = False
        if app is None:
            return
        for name, slot in self._app_routes():
            self._disconnect(app, name, slot)
        for screen in tuple(self._screens):
            self._let_go(screen)

    def built_on(self, screens: Iterable[QScreen]) -> None:
        """The displays are being built on ``screens``, the live list."""
        self._built_on = tuple(_own_facts(screen) for screen in screens)

    # The signals ------------------------------------------------------------------------------------------------------
    def _app_routes(self) -> tuple[tuple[str, Any], ...]:
        return (("screenAdded", self._screen_added), ("screenRemoved", self._screen_removed),
                ("primaryScreenChanged", self._primary_changed), ("applicationStateChanged", self._state_changed))

    @staticmethod
    def _disconnect(owner: Any, name: str, slot: Any) -> None:
        try:
            getattr(owner, name).disconnect(slot)
        except (RuntimeError, TypeError, AttributeError):
            pass                                    # the screen is gone, and its connections with it

    def _follow(self, screen: QScreen) -> None:
        if any(followed is screen for followed in self._screens):
            return
        try:
            for name in _SCREEN_SIGNALS:
                getattr(screen, name).connect(self._metrics_changed)
        except RuntimeError:
            return                                  # deleted by Qt under our hands; its removal asks for a look
        self._screens.append(screen)

    def _let_go(self, screen: QScreen) -> None:
        for name in _SCREEN_SIGNALS:
            self._disconnect(screen, name, self._metrics_changed)
        self._screens = [followed for followed in self._screens if followed is not screen]

    def _follow_screens(self) -> None:
        current = QGuiApplication.screens()
        for screen in tuple(self._screens):
            if not any(screen is live for live in current):
                self._let_go(screen)
        for screen in current:
            self._follow(screen)

    def _metrics_changed(self, *_args: object) -> None:
        self.look_again("screenMetricsChanged")

    def _primary_changed(self, _screen: QScreen | None) -> None:
        self._follow_screens()
        self.look_again("primaryScreenChanged")

    def _state_changed(self, state: object) -> None:
        if state == Qt.ApplicationState.ApplicationActive:      # back from sleep, or only to the front
            self._has_resumed = True
            self.look_again("applicationStateChanged")

    def _screen_added(self, screen: QScreen) -> None:
        size = screen.geometry().size()
        logger.info("Screen added: %s (%dx%d)", screen_labels(screen).name, size.width(), size.height())
        self._follow(screen)
        self.look_again("screenAdded")

    def _screen_removed(self, screen: QScreen) -> None:
        logger.info("Screen removed: %s", screen_labels(screen).name)
        key = screen_presence_key(get_screen_signature(screen))
        if key in self._shown_keys():               # only a display SRPSS is shown on counts (decision 19)
            self._manager_ref().display_lost.emit(key)
        self._let_go(screen)
        self.look_again("screenRemoved")

    # The look ---------------------------------------------------------------------------------------------------------
    def look_again(self, reason: str) -> None:
        """Ask for the one look after this burst. Screens are still the old ones while a wake's first signals come."""
        if self._app is None or self._is_pending:
            return
        threads = self._manager_ref()._thread_manager
        try:
            if threads is None:
                raise RuntimeError("no ThreadManager")
            self._is_pending = True
            if not getattr(threads.single_shot(SETTLE_MS, self._look, reason), "active", True):
                raise RuntimeError("the timer was refused")
        except Exception:
            self._is_pending = self._has_resumed = False
            logger.warning("[DISPLAY_MANAGER][FALLBACK] A monitor change could not be followed reason=%s", reason,
                           exc_info=True)

    def _look(self, reason: str) -> None:
        manager = self._manager_ref()
        if self._app is None or manager is None:
            return
        self._is_pending, resumed, self._has_resumed = False, self._has_resumed, False
        self._follow_screens()
        before, now = self.signature, _current_signature()
        # Qt may have put another object with the same facts in a screen's place. The display that was bound to the old
        # one has closed for good; equal facts do not make it usable again.
        unbound = [unit.screen_index for unit in manager._live_quick_units() if unit.runtime.binding_loss is not None]
        if now == before and not unbound:
            if resumed:
                self._put_windows_back()
            logger.debug("[DISPLAY_MANAGER] Monitors as before reason=%s count=%d", reason, len(now))
            return
        self.signature = now
        if not unbound and self._shown_displays_unchanged():
            self.kept_identities = tuple(facts[0] for facts in self._built_on)
            logger.info("[DISPLAY_MANAGER] Monitor change left the running displays alone reason=%s shown=%s before=%s "
                        "now=%s", reason, [unit.screen_index for unit in manager.displays], before, now)
            self._put_windows_back()                # to the position their screens have now
            manager.displays_kept.emit()
            return
        if len(now) < len(before):
            for key in sorted(self._shown_keys() - _present_keys()):
                manager.display_lost.emit(key)
        logger.info("[DISPLAY_MANAGER] Monitors changed reason=%s before=%s now=%s binding_loss_screens=%s",
                    reason, before, now, unbound)
        manager.monitors_changed.emit(len(now))

    def _shown_displays_unchanged(self) -> bool:
        """Whether the displays the selection asks for now are exactly the ones running. The caller has ruled out one
        that lost its screen."""
        manager = self._manager_ref()
        units = manager._live_quick_units()
        if not units or len(units) != len(manager.displays):
            return False
        try:
            shown = {self._built_on[unit.screen_index] for unit in units}
            screens = [_own_facts(screen) for screen in QGuiApplication.screens()]
            wanted = [screens[index] for index in manager._get_allowed_screen_indices(len(screens))]
        except Exception:
            logger.warning("[DISPLAY_MANAGER] Screen facts unreadable; the displays are rebuilt", exc_info=True)
            return False
        return len(wanted) == len(units) and set(wanted) == shown

    def _shown_keys(self) -> set[str]:
        """The displays SRPSS is shown on, by the CUSTOM layout's screen key less geometry (``screen_presence_key``)."""
        return {screen_presence_key(str(unit.runtime.display_identity.screen_key))
                for unit in self._manager_ref()._live_quick_units()}

    def _put_windows_back(self) -> None:
        """Give each window its own screen's geometry again: a resume can end on the same facts and leave a borderless
        window somewhere else on the desktop."""
        for unit in self._manager_ref()._live_quick_units():
            runtime = unit.runtime
            try:
                if runtime.binding_loss is None:
                    runtime.window.revalidate_bound_screen_geometry()
                if runtime.binding_loss is None:    # found by that call, it asks for a look of its own
                    unit.reanchor_for_current_bounds()
            except Exception:
                logger.warning("[DISPLAY_MANAGER] A window could not be put back screen=%s", unit.screen_index,
                               exc_info=True)
