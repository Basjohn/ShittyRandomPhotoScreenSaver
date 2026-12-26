"""The life of one Studio window, whatever it edits.

``EditorController`` is the single-instance owner of one authoring session: it has its subclass build the edit session
and the bridge, presents the Studio surface, conceals the originating Settings window only once the surface shows its
content, and on every exit path retires the bridge, the preview's work, the window and the models, revealing the *same*
Settings window first. One Studio of any kind is open at a time.

``ui.studio.controller.StudioController`` (Visualizers) and ``ui.studio.appearance.controller.AppearanceController``
(appearance themes) say what is edited: they build the session, bridge and models (``_build_session``), wire their
surface (``_surface_built``, ``_surface_signals``), name what the reveal waits for (``_reveal_without_content``) and
stop and release their own work at retirement (``_stop_work``, ``_cancel_jobs``, ``_release_models``).
"""
from __future__ import annotations

import time
from typing import Any, Callable, ClassVar, Mapping

import shiboken6
from PySide6.QtCore import QObject, QTimer, Signal

from core.logging.logger import get_logger

logger = get_logger(__name__)


class EditorController(QObject):
    """One authoring session from open to the Settings reveal."""

    presented = Signal()
    closed = Signal()
    failed = Signal(str)

    #: The one open Studio, of whichever kind (read and written on this class only).
    _active: ClassVar["EditorController | None"] = None
    # The content-ready reveal's bound: a window whose preview has not drawn this long after its first frame (a cold
    # pipeline compile) is revealed anyway, with its Preparing badge.
    REVEAL_BOUND_MS: ClassVar[int] = 1500
    # From the show, whatever happened since (no first frame, a stalled swap): the window is uncloaked.
    REVEAL_CEILING_MS: ClassVar[int] = 5000
    # The user's own ways out: these ask what to do with unsaved edits. Every other exit (quit, Settings going away, a
    # lost window, a failure, a programmatic close) never asks.
    INTERACTIVE_CLOSES: ClassVar[frozenset[str]] = frozenset(
        {"close button", "escape", "title bar close", "window close (X / Alt+F4)"})
    #: Whether its chrome wears the Settings theme in use, and changes with it.
    FOLLOWS_SETTINGS_THEME: ClassVar[bool] = True

    @classmethod
    def active(cls) -> "EditorController | None":
        return cls._active

    def __init__(self, presence, surface_factory, *, theme_provider: Callable[[], Mapping[str, str]] | None = None,
                 motion=None) -> None:
        super().__init__()
        # Window Motion (core.settings.window_motion.WindowMotion, read when Settings opens the Studio; None: no
        # motion): the window surface reads its Fade and Slide (Visualizer_Studio.md section 4, Studio fades).
        self.motion = motion
        self.presence = presence
        self._surface_factory = surface_factory
        self._theme_provider = theme_provider
        self.session = None
        self.bridge = None
        self.surface = None
        self._shell_ends_bridge = False      # a shell holds ``bridge`` and ends it with its engine
        self.state = "idle"           # idle -> opening -> presented -> closed
        # The content-ready reveal (Visualizer_Studio.md section 4): the window is put on screen, and Settings
        # concealed, once the preview has drawn, or at the bound after the first frame.
        self.revealed = False
        self._shown_in_full = False   # revealed and its fade-in (if any) ended: Settings concealed, presented emitted
        self._content_drawn = False
        self._reveal_reason: str | None = None
        self._outgoing = None         # the surface this session replaces, held on screen until this one is revealed
        self._opened_at = 0.0
        self._reveal_bound = QTimer(self)
        self._reveal_bound.setSingleShot(True)
        self._reveal_bound.setInterval(self.REVEAL_BOUND_MS)
        self._reveal_bound.timeout.connect(self._on_reveal_bound)
        # The last fallback: however far the window got, it is uncloaked this long after its show (never an invisible
        # modal window).
        self._reveal_ceiling = QTimer(self)
        self._reveal_ceiling.setSingleShot(True)
        self._reveal_ceiling.setInterval(self.REVEAL_CEILING_MS)
        self._reveal_ceiling.timeout.connect(self._on_reveal_ceiling)
        self._unsubscribe = None
        self.close_timings: dict[str, float] = {}
        self.close_failures: tuple[str, ...] = ()

    # ------------------------------------------------------- what a Studio of a kind supplies
    def subject(self) -> str:
        """What this session edits, for the log (``mode=bubble``)."""
        raise NotImplementedError

    def _build_session(self) -> None:
        """Build ``self.session`` and ``self.bridge`` (and whatever models they need)."""
        raise NotImplementedError

    def _surface_built(self) -> None:
        """``self.surface`` exists and its lifecycle signals are connected; it is not shown yet."""

    def _surface_signals(self, surface) -> list[tuple[Any, Any]]:
        """This kind's own ``(signal, slot)`` pairs on ``surface``, disconnected with the lifecycle's."""
        return []

    def _bridge_signals(self, bridge) -> list[tuple[Any, Any]]:
        """This kind's own ``(signal, slot)`` pairs on ``bridge``, disconnected when the shell retires."""
        return []

    def _reveal_without_content(self) -> str | None:
        """The reveal reason when this session has no preview to wait for; None waits for ``content_drawn``."""
        return None

    def _on_session_changed(self, reason: str) -> None:
        if self.bridge is not None:
            self.bridge.on_session_changed(reason)

    def on_frame(self) -> None:
        """Quick frame start (GUI thread): a drag's newest value, once per frame."""
        if self.state in ("opening", "presented") and self.bridge is not None:
            self.bridge.apply_pending_previews()

    def _before_close(self) -> None:
        """A close was asked for (input state a window close leaves without a key-up is dropped here)."""

    def settle_draft(self, *, interactive: bool) -> bool:
        """Edits the user has not kept are settled before the session ends. False: the user chose to stay."""
        return True

    def _start_work(self) -> None:
        """Work that need not wait for the window starts; raising fails the opening."""

    def _stop_work(self) -> None:
        """Playback and preview work stops (Settings is still concealed)."""

    def _cancel_jobs(self) -> None:
        """Background jobs are cancelled (Settings is already back)."""

    def _release_models(self) -> None:
        """The models go last, after the window."""

    # ---------------------------------------------------------------- open
    def open(self) -> bool:
        """Create and show the Studio. Settings stays visible until the first presented frame."""
        current = EditorController._active
        if current is not None and current is not self:
            current.raise_surface()
            return False
        if self.state != "idle":
            return False
        EditorController._active = self
        self.state = "opening"
        self.revealed = False
        self._shown_in_full = False
        self._content_drawn = False
        self._reveal_reason = None
        self._opened_at = time.perf_counter()
        logger.info("[STUDIO] open %s", self.subject())
        try:
            self._build_session()
            self._shell_ends_bridge = False          # its bridge is new: no shell has taken it yet
            if self._theme_provider is not None:
                self.bridge.set_theme(self._theme_provider())
            self._unsubscribe = self.session.subscribe(self._on_session_changed)
            self.bridge.closeRequested.connect(self._on_bridge_close)
            self._start_work()
            self.surface = self._surface_factory(self)
            self._shell_ends_bridge = callable(
                getattr(getattr(self.surface, "host", None), "release_engine", None))
            for signal, slot in self._lifecycle_signals(self.surface):
                signal.connect(slot)
            if self._outgoing is not None and callable(getattr(self.surface, "inherit_placement", None)):
                self.surface.inherit_placement(self._outgoing)     # a mode switch opens where the old window is
            self._surface_built()
            self.surface.show()
            if getattr(self.surface, "awaits_content", False):
                self._reveal_ceiling.start()
            logger.info("[STUDIO] shown %s", self.subject())
        except Exception as exc:
            logger.exception("[STUDIO] Studio failed to open")
            self._fail(f"{type(exc).__name__}: {exc}")
            return False
        return True

    def _lifecycle_signals(self, surface) -> list[tuple[Any, Any]]:
        pairs = [(surface.frameStarted, self.on_frame), (surface.presented, self._on_presented),
                 (surface.closeRequested, self._on_window_close), (surface.lost, self._on_surface_lost),
                 (surface.failed, self._fail)]
        revealed = getattr(surface, "revealed", None)
        if revealed is not None:
            pairs.append((revealed, self._on_revealed))
        faded = getattr(surface, "faded", None)
        if faded is not None:
            pairs.append((faded, self._on_shown_in_full))
        return pairs

    def request_preview_frame(self) -> None:
        """A drag handed over a value: the next frame start applies it."""
        if self.surface is not None:
            self.surface.request_frame()

    def raise_surface(self) -> None:
        if self.surface is not None:
            self.surface.raise_()

    # -------------------------------------------------------------- reveal
    def _since_open(self) -> float:
        return (time.perf_counter() - self._opened_at) * 1000.0

    def content_drawn(self) -> None:
        """The preview drew: the reveal, if it waited for that, runs now."""
        self._content_drawn = True
        if self.state == "presented" and not self.revealed:
            self._request_reveal("drawn")

    def _on_presented(self) -> None:
        """The window's first frame (cloaked where it awaits content): reveal now, or once the preview has drawn, or at
        the bound."""
        if self.state != "opening":
            return
        self.state = "presented"
        logger.info("[STUDIO] presented %s first frame %.0f ms after open", self.subject(), self._since_open())
        if self.revealed:
            return                                   # the ceiling already put it on screen
        without_content = self._reveal_without_content()
        if not getattr(self.surface, "awaits_content", False):
            self._request_reveal("first frame")
        elif without_content is not None:
            self._request_reveal(without_content)
        elif self._content_drawn:
            self._request_reveal("drawn")
        else:
            self._reveal_bound.start()

    def _on_reveal_bound(self) -> None:
        if self.state == "presented" and not self.revealed:
            self._force_reveal("bound")

    def _on_reveal_ceiling(self) -> None:
        if self.state in ("opening", "presented") and not self.revealed:
            self._force_reveal("ceiling")

    def _request_reveal(self, reason: str) -> None:
        """Ask the surface for its reveal (at its swapped frames). The bound and the ceiling stay armed until
        ``revealed``: a request that never completes is forced."""
        if self.revealed or self._reveal_reason is not None or self.surface is None:
            return
        self._reveal_reason = reason
        reveal = getattr(self.surface, "reveal", None)
        if callable(reveal):
            reveal()
        else:
            self._on_revealed()

    def _force_reveal(self, reason: str) -> None:
        """Uncloak now, without waiting for swaps (a stalled or absent frame shows the shell late, never nothing)."""
        if self.revealed or self.surface is None:
            return
        if self._reveal_reason is None and reason == "bound":
            self._reveal_reason = reason             # the ordinary bound: no draw yet (a cold compile)
        else:
            stalled = self._reveal_reason or "no reveal requested"
            self._reveal_reason = reason if self._reveal_reason is None else f"{self._reveal_reason}, forced at the {reason}"
            logger.warning("[STUDIO] reveal forced at the %s %s (%s)", reason, self.subject(), stalled)
        reveal = getattr(self.surface, "reveal", None)
        if callable(reveal):
            reveal(force=True)
        else:
            self._on_revealed()

    def _on_revealed(self) -> None:
        """The window is on screen: Settings is concealed (no-op when a mode switch kept it so), the old mode's window
        goes, and the line ``[STUDIO] live`` records when."""
        if self.revealed or self.state not in ("opening", "presented"):
            return
        self.revealed = True
        self._reveal_bound.stop()
        self._reveal_ceiling.stop()
        logger.info("[STUDIO] live %s %.0f ms after open (%s)", self.subject(), self._since_open(),
                    self._reveal_reason or "first frame")
        if getattr(self.surface, "fading_in", False):
            return                                   # Settings and the old window stay until the fade-in ends
        self._on_shown_in_full()

    def _on_shown_in_full(self) -> None:
        """The window is fully visible (its fade-in ended, or it cut in): Settings is concealed, the old mode's window
        goes, and ``presented`` is emitted."""
        if self._shown_in_full or not self.revealed or self.state not in ("opening", "presented"):
            return
        self._shown_in_full = True
        logger.info("[STUDIO] shown in full %s %.0f ms after open (%s)", self.subject(), self._since_open(),
                    "fade" if getattr(self.surface, "fades", False) else "cut")
        try:
            self.presence.conceal()
        except Exception:
            logger.exception("[STUDIO] Could not conceal Settings; it stays visible")
        self._retire_outgoing()
        self.presented.emit()

    # ------------------------------------------------- a replaced window, held until the next is revealed
    def _hold_outgoing(self) -> None:
        """Detach the current surface from this controller but keep it on screen (its last frame, no input): the next
        mode's window replaces it at its reveal. A window not yet revealed, or not on screen at all (the hidden host),
        has nothing worth holding: it is retired with the session, as before."""
        surface = self.surface
        if surface is None:
            return
        if self._outgoing is not None and not self.revealed:
            # A switch during a switch coalesces: the held window stays on screen, only the unrevealed one goes (with
            # the session) and the latest pick is built.
            return
        self._retire_outgoing()                      # never more than one held window
        on_screen = getattr(surface, "covering_window", None)
        try:
            shown = callable(on_screen) and on_screen() is not None
        except Exception:
            shown = False
        if not self.revealed or not shown or not callable(getattr(surface, "hold", None)):
            return
        self._let_go_of_surface()
        self._disconnect_surface(surface)
        surface.closeRequested.connect(self._on_window_close)
        surface.lost.connect(self._on_outgoing_lost)
        surface.hold()
        self._outgoing = surface

    def _let_go_of_surface(self) -> None:
        """Forget the surface and every reference into it (its items die with its window)."""
        self.surface = None

    @staticmethod
    def _disconnect(pairs) -> None:
        for signal, slot in pairs:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _disconnect_surface(self, surface) -> None:
        self._disconnect(self._lifecycle_signals(surface) + self._surface_signals(surface))

    def _on_outgoing_lost(self) -> None:
        self._outgoing = None

    def _retire_outgoing(self) -> None:
        surface, self._outgoing = self._outgoing, None
        if surface is None:
            return
        self._disconnect(((surface.closeRequested, self._on_window_close), (surface.lost, self._on_outgoing_lost)))
        try:
            surface.retire()
            logger.info("[STUDIO] the previous mode's window retired")
        except Exception:
            logger.exception("[STUDIO] Retiring the previous mode's window failed")

    def _fail(self, message: str) -> None:
        """Opening or presenting failed: retire everything, keep/restore Settings, report."""
        logger.error("[STUDIO] failed %s state=%s: %s", self.subject(), self.state, message)
        try:
            self._retire(reveal=self.state == "presented" or bool(getattr(self.presence, "concealed", False)))
        finally:
            self._end()
            try:
                self.failed.emit(str(message))
            finally:
                self._go_with_the_bridge()

    def _end(self) -> None:
        self.state = "closed"
        if EditorController._active is self:
            EditorController._active = None

    def _go_with_the_bridge(self) -> None:
        """The session is over and said so. Controller and bridge refer to each other, so the last reference to them is
        never dropped: both would be left to Python's collector, on whichever thread it runs (R-318). The controller
        becomes the bridge's child (a retiring shell still reads through the bridge), and the bridge goes with the
        shell's engine, or by itself when no shell took it."""
        bridge = self.bridge
        if bridge is None or not shiboken6.isValid(bridge):
            self.deleteLater()
            return
        self.setParent(bridge)
        if not self._shell_ends_bridge:
            bridge.deleteLater()

    # ---------------------------------------------------------------- close
    def close(self) -> None:
        self.close_from("close()")

    def _on_bridge_close(self) -> None:
        self.close_from(self.bridge.close_source or "close request")

    def _on_window_close(self) -> None:
        self.close_from("window close (X / Alt+F4)")

    def close_for_quit(self, *_args) -> None:
        self.close_from("application quit")

    def close_for_settings_gone(self, *_args) -> None:
        self.close_from("Settings destroyed")

    def close_from(self, source: str) -> None:
        """Every exit path (Close, Esc, window X / Alt+F4, a lost window, app quit, Settings going away) ends
        here. Settings is revealed *before* anything is torn down, so no teardown failure or hang can keep it
        hidden, and the controller always ends closed."""
        if self.state not in ("opening", "presented"):
            return
        self._before_close()
        if not self.settle_draft(interactive=source in self.INTERACTIVE_CLOSES):
            logger.info("[STUDIO] close via %s kept open: unsaved changes not settled", source)
            return
        if self.state not in ("opening", "presented"):
            return                                   # the question was still open when another way out finished
        reveal = self.state == "presented" or bool(getattr(self.presence, "concealed", False))
        logger.info("[STUDIO] close requested %s via %s (state=%s, reveal=%s)", self.subject(), source, self.state,
                    reveal)
        try:
            # The request is on disk before any teardown runs (a native fault or hang leaves this trace).
            from core.logging.logger import flush_logging
            flush_logging(0.25)
        except Exception:
            pass
        try:
            # Fade on: the user's own ways out fade the window out; quit, loss and Settings going away cut.
            self._retire(reveal=reveal, fade_out=source in self.INTERACTIVE_CLOSES)
        finally:
            self._end()
            try:
                self.closed.emit()
            except Exception:
                logger.exception("[STUDIO] closed notification failed")
            self._go_with_the_bridge()

    def _on_surface_lost(self) -> None:
        """The window disappeared without our close (crash/destroy): recover Settings."""
        if self.state in ("opening", "presented"):
            self._let_go_of_surface()
            self.close_from("window lost")

    def _retire(self, *, reveal: bool, keep_outgoing: bool = False, fade_out: bool = False) -> None:
        """Retire in a fixed order and record each step's cost (``close_timings``, milliseconds).

        Each step is isolated: a failing step is logged and the next one still runs. Settings is revealed
        right after the edit and playback stop, *before* the background jobs, the window and the models are retired,
        and again (idempotently) in ``finally``, so neither a failing nor a hanging teardown step can leave
        Settings concealed. ``keep_outgoing``: a mode switch's retirement, which leaves the held old window on screen
        for the next session's reveal; every other retirement retires it too. ``fade_out``: a close (never a failure);
        a window on screen whose surface fades (Fade on) fades out before its own retirement."""
        timings: dict[str, float] = {}
        failures: list[str] = []
        mark = time.perf_counter()
        self._reveal_bound.stop()
        self._reveal_ceiling.stop()
        outgoing = None if keep_outgoing else self._outgoing
        # One transition out: while the Studio's window is still on screen, Settings is revealed beneath it (shown and
        # painted, not activated) and comes forward once the window is gone. Raising and activating it over the still
        # shown application-modal window made Settings and the Studio swap places twice (the 8 Nov double flicker).
        # A window still cloaked is not on screen: the held old window (a switch not yet revealed) covers instead.
        covering = None
        if reveal:
            for candidate in (self.surface, outgoing):
                find = getattr(candidate, "covering_window", None)
                try:
                    covering = find() if callable(find) else None
                except Exception:
                    logger.exception("[STUDIO] Could not read the Studio window's state; Settings comes forward at once")
                if covering is not None:
                    break
        awaiting_window = False

        def reveal_settings() -> None:
            if not getattr(self.presence, "concealed", True) and covering is not None:
                # Never concealed (closed before the reveal): nothing to show, but Settings still comes forward
                # once the Studio window is gone.
                hold = getattr(self.presence, "forward_after_covering", None)
                if callable(hold):
                    hold()
            elif covering is not None:
                self.presence.reveal(beneath=covering)
            else:
                self.presence.reveal()

        def step(name: str, action: Callable[[], Any] | None = None) -> None:
            nonlocal mark
            if action is not None:
                try:
                    action()
                except Exception:
                    failures.append(name)
                    logger.exception("[STUDIO] retire step %s failed", name)
            now = time.perf_counter()
            timings[name] = round((now - mark) * 1000.0, 2)
            mark = now
            logger.info("[STUDIO] retire step %s %s %.1f ms", name, "failed" if name in failures else "done",
                        timings[name])

        def cancel_jobs() -> None:
            try:
                self._cancel_jobs()
            finally:
                unsubscribe, self._unsubscribe = self._unsubscribe, None
                if unsubscribe is not None:
                    unsubscribe()

        def cut_off_bridge() -> None:
            # The shell keeps its bridge until its engine is destroyed (R-200); from here nothing it calls reaches the
            # controller, whose session is the next mode's after a switch.
            bridge = self.bridge
            if bridge is None:
                return
            bridge.detach()
            self._disconnect([(bridge.closeRequested, self._on_bridge_close), *self._bridge_signals(bridge)])

        def retire_surface() -> None:
            nonlocal awaiting_window
            surface = self.surface
            self._let_go_of_surface()
            window = getattr(surface, "window", None) if surface is not None else None
            # The window Settings waits for: the one covering it, else this session's.
            awaited = covering if covering is not None else window
            watch = getattr(self.presence, "watch", None)
            if watch is not None and watch.active and awaited is not None:
                awaited.destroyed.connect(lambda *_a: watch.note("studio window destroyed"))
            forward = (getattr(self.presence, "bring_forward", None)
                       or getattr(self.presence, "repaint_revealed", None))
            if reveal and forward is not None and awaited is not None and (
                    getattr(self.presence, "reveal_count", 0) or getattr(self.presence, "forward_pending", False)):
                # Once the modal Studio window is gone, Settings comes forward (when it was revealed beneath it) and
                # repaints once more (see WindowPresence.bring_forward / repaint_revealed).
                awaited.destroyed.connect(lambda *_a: forward())
                awaiting_window = True
            if outgoing is not None:
                self._retire_outgoing()             # a close or failure during a mode switch retires both windows
            if surface is None:
                return
            self._disconnect_surface(surface)
            fade = getattr(surface, "fade_out_and_retire", None)
            if fade_out and covering is not None and covering is window and callable(fade):
                fade()                              # the user's exit with Fade on: out in 150 ms, then the retirement
            else:
                surface.retire()

        try:
            session = self.session
            step("bridge", cut_off_bridge)              # first: nothing the retiring shell calls acts from here
            step("gesture", session.cancel_gesture if session is not None else None)   # a drag is not a save
            step("transport", self._stop_work)
            step("settings", reveal_settings if reveal else None)                       # Settings back first
            step("jobs", cancel_jobs)
            step("surface", retire_surface)
            step("evaluator", self._release_models)
        finally:
            if EditorController._active is self:
                EditorController._active = None
            if reveal and getattr(self.presence, "concealed", False):
                step("settings_retry", self.presence.reveal)   # the first reveal raised before un-concealing
            forward = getattr(self.presence, "bring_forward", None)
            if reveal and covering is not None and callable(forward) and (not awaiting_window or "surface" in failures):
                # Revealed beneath a window whose going is not awaited (or whose retirement failed, so it may stay):
                # Settings comes forward now, never left behind it.
                step("settings_forward", forward)
            timings["total"] = round(sum(timings.values()), 2)
            self.close_timings = timings
            self.close_failures = tuple(failures)
            logger.info("[STUDIO] retire reveal=%s %s%s", reveal,
                        " ".join(f"{k}={v}ms" for k, v in timings.items()),
                        f" failed={','.join(failures)}" if failures else "")


__all__ = ["EditorController"]
