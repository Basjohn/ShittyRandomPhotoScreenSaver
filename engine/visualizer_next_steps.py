"""What the next click on the Visualizer may ask for, resolved before it comes: the preset step either way, the next mode
of the cycle, and the modules of every mode the cycle holds.

After an activation, the first admission or a write of the Visualizer's settings a worker resolves them, and the click
takes them instead of resolving on the GUI thread (Performance.md, "A preset or mode click pays for what it changes";
``core.settings.visualizer_prepared_steps``). Best effort: a click that finds nothing prepared resolves as before."""
from __future__ import annotations

import weakref
from typing import Any

from PySide6.QtCore import QObject, Qt, Signal

from core.logging.logger import get_logger
from engine.edit_state import takeover_coordinator
from engine.pause_owner import PAUSE_SETTINGS_SESSION

logger = get_logger(__name__)

# Presented frames after a Visualizer activation before the next click's settings are prepared: the preparation is
# pure Python on a worker, and started at the completion it held the GIL against the GUI thread's own apply work in
# every click of the 19 Dec hidden run. Counting swaps waits out slow frames by itself (~0.5 s at 90 Hz).
SETTLE_FRAMES = 45

#: The stored inputs a prepared preset step is resolved from (``core.settings.visualizer_prepared_steps``): the Visualizer
#: section and the Custom cache, as the store names their changes (a structured root's changed child, or below it).
_INPUTS = ("widgets.spotify_visualizer", "visualizer_custom_presets")


def _touches_inputs(keys) -> bool:
    """Whether a store change named by ``keys`` replaced a prepared step's inputs (a reload, or a whole ``widgets`` root
    that was no mapping, replaced everything)."""
    from core.settings.session_changes import STORE_RELOADED

    return any(key in (STORE_RELOADED, "widgets") or any(key == name or key.startswith(name + ".") for name in _INPUTS)
               for key in keys)


class InputsWatch(QObject):
    """Settings proposal 2's first listener: every write that replaces a prepared step's inputs asks for the steps
    again, whatever wrote them (a Settings save, an orbit save, a route save that publishes no notice, a reset).

    ``observe`` is the store's change observer: it runs under the store's lock on the writing thread, so it only posts;
    ``posted`` is queued to the GUI thread, where the steps are prepared again once the window settles."""

    posted = Signal()

    def __init__(self, written: weakref.WeakMethod, parent: QObject) -> None:
        super().__init__(parent)
        self._written = written
        self.posted.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def observe(self, keys, _previous) -> None:
        if _touches_inputs(keys):
            self.posted.emit()

    def _run(self) -> None:
        written = self._written()
        if written is not None:
            written()


class PresentedFrameCountdown(QObject):
    """Calls ``fired`` once a window has presented ``count`` frames: one queued connection to its ``frameSwapped``
    while counting, dropped at zero or when disarmed or re-armed. An event count, never a timer or a poll; ``fired``
    is a weak method, so the countdown never keeps its owner alive. One class for every countdown: a class made per use
    is a Shiboken type the process keeps."""

    def __init__(self, fired: weakref.WeakMethod, parent: QObject) -> None:
        super().__init__(parent)
        self._fired = fired
        self._window: Any = None
        self._left = 0

    @property
    def armed(self) -> bool:
        return self._window is not None

    def arm(self, window: Any, count: int) -> bool:
        """Start the count on ``window``; False (nothing armed) when it has no frames to count."""
        self.disarm()
        signal = getattr(window, "frameSwapped", None)
        if signal is None:
            return False
        try:
            signal.connect(self.swapped, Qt.ConnectionType.QueuedConnection)
        except (RuntimeError, TypeError):
            return False                                    # the window went first
        self._window = window
        self._left = max(1, int(count))
        return True

    def disarm(self) -> None:
        window, self._window = self._window, None
        if window is not None:
            try:
                window.frameSwapped.disconnect(self.swapped)
            except (RuntimeError, TypeError):
                pass                                        # the window went first

    def swapped(self) -> None:
        if self._window is None:
            return                                          # a frame queued before the disarm
        self._left -= 1
        if self._left > 0:
            return
        self.disarm()
        fired = self._fired()
        if fired is not None:
            fired()


class VisualizerNextSteps:
    """One manager's preparation, from the Visualizer's admission to its end."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        self._running = False                       # one job at a time
        self._again = False                         # asked for while it ran: one more follows it
        self.countdown: PresentedFrameCountdown | None = None
        self.watch: tuple[InputsWatch, Any] | None = None       # and what ends the store's observing

    def begin(self) -> None:
        """A Visualizer is admitted: from now every write of a prepared step's inputs prepares again."""
        manager = self._manager_ref()
        observe = getattr(manager.settings_manager, "observe_store_changes", None)
        if self.watch is None and callable(observe):
            watch = InputsWatch(weakref.WeakMethod(self.settings_written), manager)
            self.watch = (watch, observe(watch.observe))

    def end(self) -> None:
        """The admission ended: a countdown still running never starts a job, and writes no longer prepare."""
        if self.countdown is not None:
            self.countdown.disarm()
        watch, self.watch = self.watch, None
        if watch is not None:
            if callable(watch[1]):
                watch[1]()
            watch[0].deleteLater()                          # the next admission makes its own

    def prepare(self) -> None:
        """Once the window has presented ``SETTLE_FRAMES`` frames, so the job never holds the GIL against an apply's own
        GUI work. Asked again meanwhile, the count starts over."""
        manager = self._manager_ref()
        if manager is None or manager._retired:
            return
        if self.countdown is None:
            self.countdown = PresentedFrameCountdown(weakref.WeakMethod(self._submit), manager)
        unit = manager._quick_visualizer_unit
        try:
            window = unit.runtime.window if unit is not None else None
        except (AttributeError, RuntimeError):
            window = None                                   # the unit's runtime or window has retired
        if not self.countdown.arm(window, SETTLE_FRAMES):
            self._submit()                                  # no window that presents: prepare now

    def display_changed(self) -> None:
        """The Visualizer stands on another display: a count that runs moves to its window."""
        if self.countdown is not None and self.countdown.armed:
            self.prepare()

    def settings_written(self) -> None:
        """Every prepared step was resolved from the old settings. Not while Settings is open: the Visualizer is parked
        and its exit admits a new one, which prepares at its admission."""
        manager = self._manager_ref()
        if (manager is not None and manager._quick_visualizer_owner is not None
                and PAUSE_SETTINGS_SESSION not in manager._pause_state.reasons):
            self.prepare()

    def _submit(self) -> None:
        manager = self._manager_ref()
        if manager is None or manager._retired:
            return
        owner, settings = manager._quick_visualizer_owner, manager.settings_manager
        submit = getattr(manager._thread_manager, "submit_compute_task", None)
        prepare_steps = getattr(settings, "prepare_visualizer_preset_steps", None)
        if owner is None or owner.is_retired or not callable(submit) or not callable(prepare_steps):
            return
        if self._running:
            self._again = True
            return
        mode, coming = str(owner.controller.mode_id), self._coming_modes(owner)
        # The expanded view's cycle skips modes it cannot expand; its next mode is not prepared.
        next_mode = coming[0] if coming and takeover_coordinator(manager) is None else None
        done_ref = weakref.WeakMethod(self._done)

        def prepare() -> None:
            from core.threading.manager import ThreadManager

            try:
                # The next mode first: its first read may load its preset list, which changes the catalogue the
                # preset steps are keyed by. Each half on its own: one failing never costs the other.
                for what, resolve, target in (("mode", settings.resolve_visualizer_mode_activation, next_mode),
                                              ("preset steps", prepare_steps, mode)):
                    if target is None:
                        continue
                    try:
                        resolve(target)
                    except Exception:
                        logger.warning("[VIS_PRESETS] Preparing the next %s failed mode=%s", what, target, exc_info=True)
            finally:
                ThreadManager.run_on_ui_thread(back)

        def back() -> None:
            done = done_ref()
            if done is not None:
                done(coming)

        self._running = True
        try:
            submit(prepare, category="visualizer_next_click")
        except Exception:
            self._running = False
            logger.debug("[VIS_PRESETS] Could not submit the next click's preparation", exc_info=True)

    @staticmethod
    def _coming_modes(owner: Any) -> list[str]:
        """Every mode a click may ask for, the next of the cycle first."""
        from rendering.quick.visualizer.double_click_admission import next_visualizer_mode_id

        mode = str(owner.controller.mode_id)
        activation = getattr(getattr(owner.controller, "settings_model", None), "mode_activation", None)
        coming, following = [], str(next_visualizer_mode_id(mode, activation))
        while following != mode and following not in coming:
            coming.append(following)
            following = str(next_visualizer_mode_id(following, activation))
        return coming

    def _done(self, coming: list[str]) -> None:
        """On the GUI thread. The coming modes' modules load after the job, not at the click: Extruded Bubble's take
        longer than the fade-out that ``prepare_mode`` has."""
        self._running = False
        manager = self._manager_ref()
        if manager is not None and not manager._retired:
            from rendering.quick.visualizer.native_route import load_ahead

            try:
                load_ahead(coming, manager._thread_manager)
            except Exception:
                logger.debug("[SPOTIFY_VIS] The coming modes are not loaded ahead", exc_info=True)
        if self._again:
            self._again = False
            if self.countdown is None or not self.countdown.armed:      # an armed count submits when it ends
                self._submit()


__all__ = ["InputsWatch", "PresentedFrameCountdown", "SETTLE_FRAMES", "VisualizerNextSteps"]
