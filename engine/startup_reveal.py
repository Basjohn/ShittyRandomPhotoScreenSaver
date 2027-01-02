"""How one generation's displays come up: the desktop, the first wallpaper, then the widgets and the Visualizer together.

* A run's first displays start on a picture of the desktop (``seed_from_desktop``), so the first wallpaper crossfades
  out of what was on the screen (``desktop_crossfade``).
* Every widget and Visualizer waits behind its display's closed gate (``set_gates``). Once the displays are ready one
  shared fade opens them, 300 ms later. A display that stalls holds the others at most
  ``QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS``; it gets a fade of its own when it is ready.

A display is ready once its first authored wallpaper was displayed, its scene has presented a frame and its background
drew a photo (N5.2h audit item 1): without the last two the widgets would fade in over black or the desktop. A start that
finds no picture at all stops waiting for one (``go_without_a_wallpaper``): the displays go dark, for the desktop is no
picture to leave on show, and the widgets come. The first wallpaper, whenever it comes, crossfades in beneath them.

``DisplayManager`` holds the owner and tells it what happens to its displays; a later renewal closes and opens the same
gates (``engine.renewal_fades``). GUI thread only; the one deadline is the generation's, and nothing polls."""
from __future__ import annotations

import weakref
from collections.abc import Iterable
from typing import Any

from core.logging.logger import get_logger
from engine.generation_fade import generation_fade
from rendering.quick.startup_desktop_capture import capture_startup_desktop_pixmap
from rendering.quick.startup_reveal import (
    QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS,
    QUICK_STARTUP_REVEAL_DELAY_MS,
    QUICK_STARTUP_REVEAL_DURATION_MS,
    QuickStartupRevealCoordinator,
)
from rendering.quick.state import QuickSceneReadiness
from rendering.quick.transitions.request_resolution import ResolvedQuickTransitionSpec

logger = get_logger(__name__)

# Once one display of a generation is reveal-ready, a sibling that has not
# reached its first frame within this bound no longer holds every other
# display's widgets behind the closed startup gate. Healthy staggered displays
# become ready within ~2 s of each other (100 ms show stagger, 200 ms image
# stagger, 1.3 s desktop crossfade), so the bound only ever expires for a stall.
QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS = 6000


def desktop_crossfade() -> ResolvedQuickTransitionSpec:
    """The first wallpaper's fixed transition out of the desktop's picture, whatever the settings say."""
    return ResolvedQuickTransitionSpec(
        transition_id="crossfade", requested_name="Crossfade", selected_from_random=False,
        duration_ms=QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS, direction=None, parameters=())


class StartupReveal:
    """One manager's start-up reveal. Screens are the displays' ``screen_index``."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self.shared: QuickStartupRevealCoordinator | None = None
        self._late: dict[int, QuickStartupRevealCoordinator] = {}
        self._deadline: Any = None
        self._gates: dict[int, float] = {}              # where each screen's gate stands, whatever Z does over it
        self.shown = 1.0                                # over all gates (``engine.hidden_widgets``)
        self._forget()

    def _forget(self) -> None:
        #: Screens that still show the desktop's picture, or the dark after it: no wallpaper, and never queue, history or current-image truth.
        self.desktop_screens: set[int] = set()
        self._without_wallpaper = False         # a start that found no picture (``go_without_a_wallpaper``)
        self.first_frames_shown = False                 # on every awaited display (``authoritative_first_frames_ready``)
        self.is_complete = False                        # the shared fade has ended (``startup_reveal_completed``)
        self._ready: set[int] = set()
        self._failed: set[int] = set()                  # readiness failed: they can never present, so nobody waits
        self._started = False
        #: What the shared fade drives, fixed when it starts: every awaited display, or only the ready ones after the
        #: stall deadline. None while it primes: every gate closes.
        self._cohort: frozenset[int] | None = None

    def _live_manager(self) -> Any | None:
        manager = self._manager_ref()
        return None if manager is None or manager._retired else manager

    # The desktop ----------------------------------------------------------------------------------------------------------
    def seed_from_desktop(self, displays: Iterable[Any]) -> None:
        """Capture the visible desktop once and seed each hidden scene with it. The windows are still hidden, so
        ``QScreen.grabWindow(0)`` captures what the operator is looking at and never our own picture. The first
        transition releases the capture. A failed one is told, and that display's first image comes without a fade."""
        self.desktop_screens.clear()
        for display in displays:
            if display.is_retired:
                continue
            screen, desktop = display.runtime.window.bound_screen, None
            try:
                desktop = screen.grabWindow(0) if screen is not None else None
            except Exception:
                logger.error("[STARTUP_DESKTOP] Desktop capture raised screen=%s", display.screen_index, exc_info=True)
            if desktop is None or desktop.isNull() or desktop.width() <= 0 or desktop.height() <= 0:
                logger.error("[STARTUP_DESKTOP] No picture of the desktop screen=%s qscreen=%s; the first image comes "
                             "without a fade", display.screen_index, screen is not None)
                continue
            try:
                display.present_captured_image(capture_startup_desktop_pixmap(
                    desktop, screen_index=int(display.screen_index)))
            except Exception:
                logger.exception("[STARTUP_DESKTOP] The desktop's picture was refused screen=%s; the first image comes "
                                 "without a fade", display.screen_index)
                continue
            self.desktop_screens.add(int(display.screen_index))
            logger.info("[STARTUP_DESKTOP] Seeded hidden Quick scene screen=%s pixels=%sx%s dpr=%.3f",
                        display.screen_index, desktop.width(), desktop.height(), float(desktop.devicePixelRatio()))

    # The gates --------------------------------------------------------------------------------------------------------------
    def set_gates(self, opacity: float, *, screens: frozenset[int] | None = None) -> int:
        """The gate of ``screens`` (all displays when None), and how many roots it moved. Family-authored fades are never
        rewritten; each display's host stores its own gate, so a root admitted later inherits that display's value."""
        manager = self._manager_ref()
        chosen = [display for display in (tuple(manager.displays) if manager is not None else ())
                  if screens is None or int(display.screen_index) in screens]
        self._gates.update({int(display.screen_index): float(opacity) for display in chosen})
        return self._project(chosen)

    def gate(self, screen: int) -> float:
        """Where the gate of ``screen`` stands. What is seen through it is this times ``shown``."""
        return self._gates.get(int(screen), 1.0)

    def set_shown(self, shown: float) -> int:
        """How much of every display's layer is shown through its gate, and how many roots that moved."""
        self.shown, manager = float(shown), self._manager_ref()
        return self._project(manager.displays if manager is not None else ())

    def _project(self, displays: Iterable[Any]) -> int:
        affected = 0
        for display in tuple(displays):
            if display.is_retired:
                continue
            opacity = self.gate(display.screen_index) * self.shown
            affected += len(display.presenter.set_startup_reveal_opacity(opacity))
            try:
                surface = display.runtime.scene_controller.visualizer_surface
                affected += bool(surface.set_startup_reveal_opacity(opacity))
            except (RuntimeError, TypeError, ValueError):
                logger.warning("[STARTUP_REVEAL] Failed visualizer startup gate screen=%s", display.screen_index,
                               exc_info=True)
        return affected

    def prime(self) -> None:
        """Close every gate before the first display shows."""
        self.cancel()
        manager = self._live_manager()
        if manager is None:
            return
        # Priming closes every display; once started, the shared fade drives only its cohort, never a stalled sibling.
        self.shared = generation_fade(manager, lambda _manager, value: self.set_gates(value, screens=self._cohort),
                                      QUICK_STARTUP_REVEAL_DURATION_MS, QUICK_STARTUP_REVEAL_DELAY_MS,
                                      lambda _generation: self.complete())
        logger.info("[STARTUP_REVEAL] Primed generation=%s displays=%d families=%d", manager._runtime_generation,
                    len(manager.displays), self.shared.prime())

    # What the displays tell -------------------------------------------------------------------------------------------------
    def _awaited_screens(self, manager: Any) -> set[int]:
        return {int(display.screen_index) for display in manager.displays} - self._failed

    def readiness_changed(self, screen: int, readiness: QuickSceneReadiness) -> None:
        """A display's scene moved on; its reveal starts with its first drawn wallpaper, here or in
        ``wallpaper_displayed``, whichever comes last."""
        screen = int(screen)
        if not (readiness.scene_presentable and readiness.frame_presented and (
                self._without_wallpaper or readiness.background_drawn
                and screen in self._manager_ref().current_images)):
            return
        if screen not in self._ready and not self._without_wallpaper:
            from rendering.quick.bootstrap import quick_backend_api

            logger.info("[STARTUP_REVEAL] Display ready: its first wallpaper is displayed and its background drew it "
                        "screen=%s backend=%s", screen, quick_backend_api())
        self.display_ready(screen)

    def wallpaper_displayed(self, screen: int, readiness: QuickSceneReadiness | None) -> None:
        """An authored image is fully displayed on ``screen``, whose scene stands at ``readiness``."""
        self.desktop_screens.discard(int(screen))
        self._tell_first_frames()
        if readiness is not None:
            self.readiness_changed(screen, readiness)

    def go_without_a_wallpaper(self) -> None:
        """No picture was found and none is on its way: the widgets wait no longer."""
        manager = self._live_manager()
        if manager is None or self._without_wallpaper or self.is_complete or self._started:
            return
        self._without_wallpaper = True
        logger.info("[STARTUP_REVEAL] No wallpaper to wait for: the widgets come without one")
        # Dark is no wallpaper: the first one still comes out of it by the desktop's crossfade.
        left = [display for display in tuple(manager.displays) if not display.is_retired
                and (int(display.screen_index) in self.desktop_screens or display.current_image() is None)]
        manager.image_batch.fade_to([(display, self._dark(display)) for display in left])
        self.desktop_screens.update(int(display.screen_index) for display in left)
        for screen, readiness in tuple(manager._quick_readiness_by_screen.items()):
            self.readiness_changed(screen, readiness)

    @staticmethod
    def _dark(display: Any) -> Any:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage

        from rendering.quick.image_boundary import capture_qimage

        dark = QImage(display.target_size(), QImage.Format.Format_RGB32)
        dark.fill(Qt.GlobalColor.black)
        name = f"__startup_dark_screen_{int(display.screen_index)}__"
        return capture_qimage(dark, identity=f"{name}@{dark.width()}x{dark.height()}", source_path=name,
                              device_pixel_ratio=float(display.runtime.window.bound_screen.devicePixelRatio()))

    def display_failed(self, screen: int) -> None:
        """``screen`` cannot present this generation: its siblings stop waiting for it."""
        self._failed.add(int(screen))
        self.displays_changed()

    def displays_changed(self) -> None:
        """A display left the manager or the wait: those that remain may be complete now."""
        self._tell_first_frames()
        self._evaluate()

    def _tell_first_frames(self) -> None:
        manager = self._manager_ref()
        awaited = self._awaited_screens(manager) if manager is not None else set()
        if not self.first_frames_shown and awaited and awaited <= manager.current_images.keys():
            self.first_frames_shown = True
            manager.authoritative_first_frames_ready.emit(int(manager._runtime_generation or 0))

    def display_ready(self, screen: int) -> None:
        """Start the shared fade once every awaited display is ready. One that becomes ready after it started without it
        gets its own one-shot fade instead of joining, or restarting, the shared one."""
        self._ready.add(int(screen))
        if self._started:
            self._reveal_late(int(screen))
        else:
            self._evaluate()

    # The fades ----------------------------------------------------------------------------------------------------------------
    def _evaluate(self, *, deadline_expired: bool = False) -> None:
        manager = self._live_manager()
        if manager is None or self.is_complete or self._started:
            return
        awaited = self._awaited_screens(manager)
        ready = awaited & self._ready
        if not ready:
            return
        stalled = awaited - ready
        if stalled and not deadline_expired:
            self._arm_deadline(manager)
            return
        if stalled:
            logger.warning("[STARTUP_REVEAL][FALLBACK] Revealing ready displays without a stalled sibling "
                           "generation=%s ready=%s stalled=%s deadline_ms=%d", manager._runtime_generation,
                           sorted(ready), sorted(stalled), QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS)
        self._drop_deadline()
        self._started, self._cohort = True, frozenset(ready)
        if self.shared is None:
            self.complete()             # nothing was primed: completion still follows readiness, never one display
            return
        logger.info("[STARTUP_REVEAL] Starting generation=%s displays=%d families=%d", manager._runtime_generation,
                    len(awaited), self.shared.target_count)
        self.shared.start()

    def _arm_deadline(self, manager: Any) -> None:
        if self._deadline is not None:
            return
        reveal_ref = weakref.ref(self)

        def _expired() -> None:
            reveal = reveal_ref()
            if reveal is not None:
                reveal._evaluate(deadline_expired=True)

        _expired._srpss_runtime_generation = manager._runtime_generation
        from core.threading.manager import ThreadManager

        scheduler = manager._thread_manager or ThreadManager
        self._deadline = scheduler.single_shot(QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS, _expired)

    def _drop_deadline(self) -> None:
        deadline, self._deadline = self._deadline, None
        if deadline is not None:
            deadline.cancel()

    def _reveal_late(self, screen: int) -> None:
        """One display that missed the shared fade gets its own, once: the same coordinator and length on its gate alone.
        The shared fade and its completion are not touched."""
        manager = self._live_manager()
        if manager is None or self.shared is None or self._cohort is None or screen in self._cohort or screen in self._late:
            return
        screens = frozenset({screen})
        self._late[screen] = late = generation_fade(
            manager, lambda _manager, value: self.set_gates(value, screens=screens), QUICK_STARTUP_REVEAL_DURATION_MS,
            QUICK_STARTUP_REVEAL_DELAY_MS,
            lambda generation: logger.info("[STARTUP_REVEAL] Late display revealed generation=%s screen=%s", generation,
                                           screen))
        logger.info("[STARTUP_REVEAL] Late display ready; starting its own reveal generation=%s screen=%s cohort=%s",
                    manager._runtime_generation, screen, sorted(self._cohort))
        late.start()

    def complete(self) -> None:
        """The shared fade has ended, or a renewal's reveal that took it over has: told once."""
        manager = self._live_manager()
        if manager is None or self.is_complete:
            return
        self.is_complete = True
        manager._on_startup_revealed()

    # Ends -----------------------------------------------------------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        """The shared fade or a late one drives gates now."""
        return bool(self._late) or self.shared is not None and self.shared.is_started and not self.shared.is_completed

    @property
    def is_waiting(self) -> bool:
        """Primed, and its displays are not ready yet: it opens the gates when they are."""
        return self.shared is not None and not self.shared.is_started

    def cancel(self) -> None:
        """Drop the shared fade and the late ones where the gates stand, without telling completion."""
        self._drop_deadline()
        running = (self.shared, *self._late.values())
        self.shared, self._late, self._cohort = None, {}, None
        for coordinator in running:
            if coordinator is not None:
                coordinator.cancel()
                coordinator.deleteLater()

    def end(self) -> None:
        """The generation's displays end, and everything known of them with them."""
        self.cancel()
        self._gates.clear()
        self._forget()


__all__ = ["StartupReveal", "desktop_crossfade"]
