"""The Dashboard and interactive saver's live Settings session: Settings opens over the running display generation.

The legacy route of ``engine_handlers.on_settings_requested`` stops the engine, destroys every display window, builds
Settings inside ``QDialog.exec()`` and rebuilds the whole runtime at close. A session keeps the display generation
alive instead:

* open  -> build the dialog (an asynchronous ``show()``, no ``exec()``), own it by a display window, PARK the Visualizer
  (reason ``settings_session``: no tick, no GPU render, no capture lease, its last frame stays), observe the store;
* the session also keeps a REVERT JOURNAL (and nothing else): per key first written in this session, its value when the
  session began. It is not a settings model: it holds old values only, nothing reads settings from it, and it is gone
  when the session ends. The close decision judges the NET change (a key written and returned to its start value does
  not force a rebuild); ``revert_session`` writes the journal back through SettingsManager.
* close -> the dialog's ``finished`` defers one GUI turn (R-53/56/59: never retire inside the frame it ends), retires
  only the dialog's QObject tree behind a ``RuntimeDestructionBarrier``, and then either
    - nothing with a runtime consumer changed: collect the dialog's garbage once, resume the Visualizer; or
    - something changed (or the sources changed): today's full stop and rebuild (``_restart_after_settings_dialog_
      destroyed``), unchanged.

One session per engine (``engine._settings_session``), one dialog, one generation key (``dialog_generation``) for its
callbacks and service leases. Diagnostic and restricted/unknown desktops keep legacy admission. CONFIG has no display
runtime to host a session.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QCoreApplication, QObject

from core.logging.logger import get_logger
from core.settings.session_changes import (
    ABSENT,
    STORE_RELOADED,
    UNREADABLE,
    keys_needing_runtime_rebuild,
    outside_store_change_mark,
    outside_store_changes_renewal_carries,
    outside_store_changes_since,
    same_ignoring_inert_leaves,
)
from core.settings.stored_values import same_stored_value
from core.settings.store_write_back import SECTION_WRITE_ROOTS, write_back_store_values  # noqa: F401 (re-export)
from core.threading.manager import ThreadManager
from engine.pause_owner import PAUSE_SETTINGS_SESSION

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine

logger = get_logger(__name__)

OPENING = "opening"
OPEN = "open"
CLOSING = "closing"
ABORTED = "aborted"

#: Store writes made while the dialog was being built and shown ("open") and afterwards ("session").
PHASE_OPEN = "open"
PHASE_SESSION = "session"


# ``SECTION_WRITE_ROOTS`` (sections the manager writes as one transaction) is owned by ``core.settings.store_write_back``,
# the one write-back shared with the dialog's Undo.

_UNREAD: Any = object()      # a begin reading that could not be taken: the close then counts it as changed


@dataclass(frozen=True)
class RevertResult:
    """What ``revert_session`` did. ``reverted`` False: nothing was written and ``reason`` says why. ``unrestored``: journal
    keys whose stored value still differs from the session's start after the write (they stay in the journal, so the
    close still counts them)."""

    reverted: bool
    reason: str = ""
    unrestored: tuple[str, ...] = ()


class SettingsSession:
    """State of one open Settings session; plain data plus the dialog tree it owns."""

    def __init__(self, serial: int, dialog_generation: str, target: str, request_start: float,
                 manager_identity: int, runtime_generation: int) -> None:
        self.serial = serial
        self.dialog_generation = dialog_generation
        self.target = target
        self.request_start = request_start
        self.opened_at = 0.0
        self.manager_identity = manager_identity
        self.runtime_generation = runtime_generation
        self.state = OPENING
        self.stall_heartbeat = None     # attribution runs only (``_stall_heartbeat``)
        self.dialog = None
        self.animations = None
        self.barrier = None
        self.phase = PHASE_OPEN
        self.observed = False
        self.finished_early = False        # the dialog finished while OPENING: the open ends the session instead
        self.outside_mark = 0              # position in core.settings.session_changes' notes when the session opened
        self.sources_deferred_at_open = False   # L3-c audit M2: the engine's source flag when the session opened
        self.sources_applied = False           # acknowledged in-place source stage, even if a later appearance fails
        self.writes: dict[str, set[str]] = {PHASE_OPEN: set(), PHASE_SESSION: set()}
        self._remove_observer = None
        # The revert journal: key -> its value when the session began (the FIRST old value handed to ``record``;
        # ``ABSENT``: the key did not exist). ``unjournaled`` are keys written without one (a reload, a store that gave
        # no previous values): they always count at the close. ``revert_blocker`` is why the journal cannot be written
        # back ("" while it can).
        self.journal: dict[str, Any] = {}
        self.unjournaled: set[str] = set()
        self.revert_blocker = ""
        # Outside-store state with an identity, read BEFORE the dialog is constructed (its constructor re-activates the
        # themes): the close compares resolved presentation inputs instead of counting notes.
        self.begin_widget_theme: Any = _UNREAD
        # Set by ``decide_close`` (L2-b): the appearance-only plan the kept generation could take in place instead of the
        # rebuild (None: none, ``live_refusal`` says why), taken from the journal before it is discarded.
        self.live_plan = None
        self.live_refusal = ""
        # Set once the close's fade-out of the old layer has been asked for (it runs once per close).
        self.exit_faded_out = False
        self.theme_resolution_failure = ""
        # L2-c, the per-edit apply while the dialog is open (``engine.settings_live_edit``). ``presented``: per key a live
        # apply presented, the stored value the display now shows (a key not in it shows its journal start value).
        # ``live_outstanding``: keys whose stored value the display does not show yet (withheld or held for the close).
        # ``live_failed``: why an apply failed part-way (the close then rebuilds); ``live_disabled``: why no further
        # per-edit apply runs this session. The pending keys are filled by ``record`` on the writing thread.
        self.presented: dict[str, Any] = {}
        self.live_outstanding: set[str] = set()
        self.live_failed = ""
        self.live_disabled = ""
        self.live_applies = 0
        # ``(key, outstanding keys)`` while a key the classifier refuses blocks the per-edit apply: a drain that writes
        # neither that key nor a key outside the set cannot change the outcome and is skipped without reading the store.
        self.live_blocked: tuple[str, frozenset[str]] | None = None
        self.live_poster = None
        self._live_post = None
        self._live_lock = threading.Lock()
        self._live_pending: set[str] = set()
        self._live_posted = False

    def read_begin_state(self) -> None:
        try:
            from ui.widget_theme_active import get_active_widget_theme
            self.begin_widget_theme = get_active_widget_theme()
        except Exception:
            logger.debug("[SETTINGS_SESSION] The begin Widget theme state could not be read", exc_info=True)

    def record(self, keys, previous=None) -> None:
        """Store observer ``(keys, previous)``: runs under the store lock on the writing thread, so it only records.
        ``previous`` maps each key to its value before the write (``ABSENT``: it did not exist)."""
        for raw in keys:
            key = str(raw)
            self.writes[self.phase].add(key)
            if key == STORE_RELOADED:
                self.unjournaled.add(key)
                self.revert_blocker = self.revert_blocker or "the store was reloaded"
            elif previous is None or key not in previous:
                self.unjournaled.add(key)
                self.revert_blocker = self.revert_blocker or "a write came without its previous value"
            else:
                if key not in self.journal:
                    self.journal[key] = previous[key]
                if key.startswith("metadata."):
                    self.revert_blocker = self.revert_blocker or "store metadata changed"
        self.note_live_keys(keys)

    # --- L2-c: the per-edit apply's bookkeeping (the apply itself is ``engine.settings_live_edit``) -------------------
    def attach_live_post(self, post) -> None:
        """``post()`` asks the GUI thread for one drain (a queued signal emission: it posts, it never runs the drain)."""
        self._live_post = post

    def note_live_keys(self, keys) -> None:
        """Observer side (writing thread, store lock held): remember the keys and post ONE drain for everything that
        arrives before it runs. Records only: no store call, no logging; the post is a queued emission."""
        post = self._live_post
        if post is None or self.live_disabled:
            return
        with self._live_lock:
            self._live_pending.update(str(key) for key in keys)
            if self._live_posted:
                return
            self._live_posted = True
        post()

    def post_live_if_pending(self) -> None:
        """Keys that arrived while the session was not OPEN yet (the open phase) get their drain now."""
        post = self._live_post
        if post is None or self.live_disabled:
            return
        with self._live_lock:
            if not self._live_pending or self._live_posted:
                return
            self._live_posted = True
        post()

    def defer_live_keys(self) -> None:
        """GUI side, before OPEN: keep the keys; ``post_live_if_pending`` posts their drain when the session opens."""
        with self._live_lock:
            self._live_posted = False

    def take_live_keys(self) -> set[str]:
        """GUI side: the keys noted since the last drain (the next note posts a new drain)."""
        with self._live_lock:
            keys, self._live_pending = self._live_pending, set()
            self._live_posted = False
        return keys

    def detach_live(self) -> None:
        self._live_post = None
        self.live_poster = None
        with self._live_lock:
            self._live_pending.clear()
            self._live_posted = False

    def outstanding_changes(self, peek, keys) -> dict[str, tuple[Any, Any]]:
        """``{key: (what the display presents, what is stored)}`` for the keys of ``keys`` with a runtime consumer whose
        stored value the display does not show. The display shows ``presented[key]`` after a live apply, else the
        session's start value (the journal). A key with no start value counts (``UNREADABLE``: it never classifies);
        a key that is neither presented nor journaled (a revert restored it and the display never left it) does not.

        ``presented`` (and the values returned here) hold the store's own objects by reference, not copies. That is safe
        only because the store never mutates a stored value in place: every write replaces the object under its key."""
        changes: dict[str, tuple[Any, Any]] = {}
        for key in keys_needing_runtime_rebuild(keys):
            if key in self.presented:
                shown = self.presented[key]
            elif key in self.journal:
                shown = self.journal[key]
            elif key in self.unjournaled:
                shown = UNREADABLE
            else:
                continue
            current = peek(key)
            if shown is not UNREADABLE and current is not UNREADABLE and same_ignoring_inert_leaves(key, current, shown):
                continue
            changes[key] = (shown, current)
        return changes

    def display_stale_keys(self, settings_manager) -> list[str]:
        """Presented keys whose stored value moved away from what a live apply presented (a later edit the per-edit
        path did not apply, a revert that restored a key the display had left): the close must act on them even when
        the journal no longer names them."""
        peek = getattr(settings_manager, "peek_store_key", None)
        if not self.presented:
            return []
        if not callable(peek):
            return sorted(self.presented)
        return sorted(key for key, shown in self.presented.items()
                      if not same_ignoring_inert_leaves(key, peek(key), shown))

    def net_changed_keys(self, settings_manager) -> list[str]:
        """The written keys with a runtime consumer whose stored value now differs from the session's start (sorted).
        A key that has no journal entry, or a manager that cannot say what is stored, counts."""
        peek = getattr(settings_manager, "peek_store_key", None)
        changed = set(self.unjournaled)
        for key, start in self.journal.items():
            if not callable(peek):
                changed.add(key)
                continue
            try:
                current = peek(key)
            except Exception:
                current = UNREADABLE   # an unreadable journal key is changed; recovery must still retire the dialog
            if current is UNREADABLE or not same_ignoring_inert_leaves(key, current, start):
                changed.add(key)
        return keys_needing_runtime_rebuild(changed)

    def widget_theme_changes(self) -> list[str]:
        """Resolved presentation inputs that differ from the session's begin reading.

        Catalogue identity and selection metadata do not present pixels. The active immutable theme is the existing
        selection owner's resolved result, so replacing a catalogue with the same active inputs needs no display work.
        """
        try:
            from ui.widget_theme_active import get_active_widget_theme
            theme = get_active_widget_theme()
            before = self.begin_widget_theme
            if before is _UNREAD:
                return ["<Widget theme state unreadable>"]
            changed = theme.colors != before.colors or theme.surface_material != before.surface_material
        except Exception:
            return ["<Widget theme state unreadable>"]
        return ["active Widget theme changed"] if changed else []

    def discard_journal(self) -> None:
        self.journal.clear()
        self.unjournaled.clear()
        self.presented.clear()
        self.live_outstanding.clear()
        self.live_blocked = None
        self.begin_widget_theme = _UNREAD

    def end(self) -> None:
        """The session ends without (or after) a decision: stop observing and discard the journal."""
        self.stop_observing()
        self.discard_journal()

    def all_written_keys(self) -> set[str]:
        return set().union(*self.writes.values())

    def stop_observing(self) -> None:
        """No more store records and no more per-edit applies (a drain already posted finds nothing to do)."""
        remove, self._remove_observer = self._remove_observer, None
        if remove is not None:
            remove()
        self.detach_live()


_serial = 0


def use_session_route(engine: ScreensaverEngine) -> bool:
    """A live Dashboard or ordinary saver on the user desktop; Diagnostic keeps its existing route."""
    try:
        from core.build_profile import is_diagnostic_build
        if is_diagnostic_build():
            logger.info("[SETTINGS_SESSION] Session route refused: Diagnostic build; existing Settings route")
            return False
    except Exception:
        logger.exception("[SETTINGS_SESSION] Session route refused: unreadable build flavour; existing Settings route")
        return False
    manager = getattr(engine, "display_manager", None)
    if manager is None or not bool(getattr(engine, "_display_initialized", False)):
        return False
    from core.windows.desktop_context import is_interactive_user_desktop

    if not is_interactive_user_desktop():
        logger.info("[SETTINGS_SESSION] Session route refused: restricted or unknown desktop; existing Settings route")
        return False
    return True


def refocus_session(engine: ScreensaverEngine, *, target: str = "") -> bool:
    """A second request while a session is open re-focuses the one dialog; never a second Settings window. One that
    arrives while the session closes is kept (the latest wins) and opens Settings once the kept close completes
    (``replay_deferred_settings_request``): the close's fade-out, renewal and collection take about a second, and a
    press in it was dropped."""
    session = getattr(engine, "_settings_session", None)
    if session is not None and session.state == CLOSING:
        engine._settings_request_after_close = str(target or "")
        logger.info("[SETTINGS_SESSION] Request during the close serial=%s target=%s: Settings opens once the close "
                    "completes", session.serial, target or "-")
        return True
    dialog = getattr(session, "dialog", None)
    if session is None or session.state != OPEN or dialog is None:
        return False
    from engine.engine_handlers import _qobject_wrapper_is_valid
    if isinstance(dialog, QObject) and not _qobject_wrapper_is_valid(dialog):
        return False
    try:
        from ui.studio.controller import StudioController

        studio = StudioController.active()
        if studio is not None and getattr(studio.presence, "widget", None) is dialog:
            studio.raise_surface()
            if target:
                logger.info("[SETTINGS_SESSION] Target request refused while the owned Studio is active serial=%s "
                            "target=%s; Studio raised, close it before navigating Settings", session.serial, target)
                return False
            logger.info("[SETTINGS_SESSION] Request raised the owned Studio serial=%s; Settings stays concealed",
                        session.serial)
            return True
        if dialog.isMinimized():
            dialog.showNormal()
        dialog.raise_()
        dialog.activateWindow()
        if target and not dialog.navigate_to_launch_target(target):
            logger.info("[SETTINGS_SESSION] Target request refused by the open dialog serial=%s target=%s",
                        session.serial, target)
            return False
    except Exception:
        logger.exception("[SETTINGS_SESSION] Request on the open dialog failed serial=%s target=%s",
                         session.serial, target or "<generic>")
        return False
    logger.info("[SETTINGS_SESSION] Settings request re-focused the open dialog serial=%s", session.serial)
    return True


def _set_display_band(engine: ScreensaverEngine, *, lowered: bool) -> None:
    setter = getattr(getattr(engine, "display_manager", None), "set_settings_session_lowered", None)
    if not callable(setter):
        return
    try:
        setter(lowered)
    except Exception:
        logger.exception("[SETTINGS_SESSION] Display band edge failed lowered=%s", lowered)


def _hold_session_windows(engine: ScreensaverEngine) -> None:
    """The session's window stack begins (R-279): the display windows leave the topmost band first, then the display
    window on the primary screen becomes the owner of Settings and the Studio. An interactive session behaves like any
    application: Settings comes over the paused displays, and what it opens in other programs (Gmail's Authorize
    browser, the About links, Explorer) comes over both. Should the band not move, the owned windows still take their
    owner's topmost band (``settings_owner.own_window``)."""
    from ui import settings_owner

    _set_display_band(engine, lowered=True)
    settings_owner.set_owner_window(_display_owner_window(engine.display_manager))


def _release_session_windows(engine: ScreensaverEngine) -> None:
    """The session's window stack ends, on every path (close, abandoned open, abort): no owner, and the display windows
    back in their topmost band, covering everything again. Repeating it changes nothing."""
    from ui import settings_owner

    settings_owner.set_owner_window(None)
    _set_display_band(engine, lowered=False)


def _display_owner_window(manager):
    """The display window Settings opens on: the one on the primary screen, else the first."""
    windows = []
    for unit in list(getattr(manager, "displays", ()) or ()):
        try:
            windows.append(unit.runtime.window)
        except Exception:
            continue
    if not windows:
        return None
    try:
        from PySide6.QtGui import QGuiApplication
        primary = QGuiApplication.primaryScreen()
        for window in windows:
            if window.screen() == primary:
                return window
    except Exception:
        logger.debug("[SETTINGS_SESSION] Primary display window lookup failed", exc_info=True)
    return windows[0]


def _stall_heartbeat(engine: ScreensaverEngine, session: SettingsSession):
    """Attribution runs only (``--frame-trace --gui-stall-stacks``, Current_Plan 13.2t): a GUI-thread heartbeat for
    this session, which releases the Visualizer whose wakes feed the stall sampler. It ends itself at the first beat
    after the session is no longer the engine's (every close path), never kept alive by either."""
    import weakref

    try:
        from core.performance.gui_stall_sampler import start_gui_heartbeat
        engine_ref, session_ref = weakref.ref(engine), weakref.ref(session)

        def alive() -> bool:
            held = engine_ref()
            current = session_ref()
            return held is not None and current is not None and getattr(held, "_settings_session", None) is current
        return start_gui_heartbeat("settings_session", alive)
    except Exception:
        logger.debug("[SETTINGS_SESSION] stall heartbeat not started", exc_info=True)
        return None


def open_session(engine: ScreensaverEngine, *, target: str = "") -> None:
    """Open Settings over the running display generation through ``on_settings_requested``'s session route."""
    from engine import engine_handlers as h

    global _serial
    if getattr(engine, "_settings_session", None) is not None:
        refocus_session(engine, target=target)
        return
    engine._settings_request_after_close = None      # this open answers any request kept during an earlier close
    app = QCoreApplication.instance()
    manager = engine.display_manager
    if app is None or manager is None:
        return
    _serial += 1
    request_start = time.perf_counter()
    dialog_generation = (
        f"settings-dialog:{getattr(engine, '_runtime_generation', 'unknown')}:{time.monotonic_ns()}"
    )
    session = SettingsSession(
        _serial, dialog_generation, str(target or "").strip(), request_start,
        id(manager), int(getattr(manager, "_runtime_generation", -1)),
    )
    # L3-c audit M2: a source change already pending when the session opens is not this session's to settle.
    session.sources_deferred_at_open = bool(getattr(engine, "_sources_changed_during_settings", False))
    engine._settings_session = session
    session.stall_heartbeat = _stall_heartbeat(engine, session)
    engine._settings_dialog_active = True       # the existing admission gate: duplicate requests, source deferral, CUSTOM reload
    logger.info("[SETTINGS_SESSION] open serial=%s generation=%s target=%s", session.serial, dialog_generation,
                session.target or "<generic>")
    h._record_diagnostic_stage("settings_session_open_begin", generation=dialog_generation)
    try:
        if manager.cancel_custom_layout_session():
            logger.info("Settings requested during active CUSTOM edit session; cancelled session before opening")
    except Exception:
        logger.debug("Failed to cancel CUSTOM edit session before settings", exc_info=True)
    try:
        manager.wake_media_runtime()
    except Exception as e:
        logger.debug("[ENGINE] Failed to wake Media runtime from idle: %s", e)

    session.read_begin_state()
    try:
        from engine import settings_live_edit
        settings_live_edit.attach(engine, session)      # L2-c: the observer's records post one GUI-thread drain
    except Exception:
        logger.warning("[SETTINGS_SESSION] Per-edit appearance apply unavailable serial=%s; the close decides", session.serial,
                       exc_info=True)
    try:
        removed = engine.settings_manager.observe_store_changes(session.record)
        session._remove_observer = removed
        session.observed = removed is not None
        # Pause (the pause owner's settings_session reason: the Visualizer is released, its still kept, widget work and
        # provider cadences stop, transitions become the Crossfade), then the displays' PAUSED overlay fades in FIRST
        # (operator, 6 Dec: "The pause fade can be first"): the dialog is built and shown once it is up, so its
        # construction never shares the GUI thread with the fade. A manager without the fade (or nothing to fade) builds
        # at once.
        _set_session_pause(engine, True)
        fade_in = getattr(manager, "fade_in_settings_paused", None)
        if not (callable(fade_in) and fade_in(partial(_build_after_the_pause_fade, engine, session))):
            _build_and_show(engine, session)
    except Exception:
        logger.exception("[SETTINGS_SESSION] Settings could not open; the display runtime keeps running")
        _abandon_open(engine, session)


def _set_session_pause(engine: ScreensaverEngine, active: bool) -> bool:
    """The session's one pause entry: the engine's pause owner's ``settings_session`` reason. Whether the live
    generation's Visualizer was released or admitted (another reason still present keeps it released)."""
    return bool(engine.pause_owner.set_reason(PAUSE_SETTINGS_SESSION, bool(active)))


def _build_after_the_pause_fade(engine: ScreensaverEngine, session: SettingsSession) -> None:
    """The PAUSED overlay is up: build and show the dialog, unless the session ended meanwhile (an abort for exit)."""
    if getattr(engine, "_settings_session", None) is not session or session.state != OPENING:
        return
    try:
        _build_and_show(engine, session)
    except Exception:
        logger.exception("[SETTINGS_SESSION] Settings could not open; the display runtime keeps running")
        _abandon_open(engine, session)


def _build_and_show(engine: ScreensaverEngine, session: SettingsSession) -> None:
    from engine import engine_handlers as h
    from engine.runtime_destruction import RuntimeDestructionBarrier, qobject_descendants
    from ui import settings_owner

    SettingsDialog = h._settings_dialog_class()
    dialog_generation = session.dialog_generation
    admit_generation = getattr(getattr(engine, "application_services", None), "admit_generation", None)
    if callable(admit_generation):
        admit_generation(dialog_generation)
    try:
        animations = h.AnimationManager(
            resource_manager=engine.resource_manager, owner="settings:dialog", runtime_generation=dialog_generation)
    except TypeError:
        animations = h.AnimationManager(resource_manager=engine.resource_manager, owner="settings:dialog")
    session.animations = animations

    h._record_diagnostic_stage("settings_dialog_constructor_begin", generation=dialog_generation)
    init_start = time.perf_counter()
    dialog = SettingsDialog(
        engine.settings_manager, animations, runtime_generation=dialog_generation,
        initial_target=session.target or None,
    )
    session.dialog = dialog
    engine._active_settings_dialog = dialog      # the terminal exit closes it (engine_lifecycle.stop)
    h._record_diagnostic_stage("settings_dialog_constructor_complete", generation=dialog_generation)
    try:
        dialog.setAttribute(h.Qt.WidgetAttribute.WA_DeleteOnClose, True)
    except Exception:
        logger.debug("Settings dialog delete-on-close attribute unavailable", exc_info=True)

    if isinstance(dialog, QObject) or isinstance(animations, QObject):
        barrier = RuntimeDestructionBarrier(engine, reason="settings_dialog_close", retiring_generation=dialog_generation)
        session.barrier = barrier
        if isinstance(dialog, QObject):
            if not h._qobject_wrapper_is_valid(dialog):
                raise RuntimeError("SettingsDialog wrapper became invalid before it was shown")
            barrier.watch_qobject(dialog, label="SettingsDialog")
            for child in qobject_descendants(dialog):       # never findChildren: it keeps pending-delete wrappers
                barrier.watch_qobject(child)
        if isinstance(animations, QObject):
            if not h._qobject_wrapper_is_valid(animations):
                raise RuntimeError("Settings AnimationManager wrapper became invalid before it was shown")
            barrier.watch_qobject(animations, label="SettingsAnimationManager")
            timer = getattr(animations, "_timer", None)
            if isinstance(timer, QObject) and h._qobject_wrapper_is_valid(timer):
                barrier.watch_qobject(timer, label="SettingsAnimationTimer")
    logger.info("Settings dialog instantiated in %.1f ms (%.1f ms since request)",
                (time.perf_counter() - init_start) * 1000, (time.perf_counter() - session.request_start) * 1000)

    # Owned by the display window it opens on (Qt transient parent): above it, once the displays left the topmost band
    # (R-279, _hold_session_windows). own_window makes the dialog's native window.
    _hold_session_windows(engine)
    dialog.setModal(True)                        # application modal, as exec() was; no nested event loop
    try:
        settings_owner.own_window(dialog)
    except Exception:
        logger.debug("[SETTINGS_SESSION] The dialog could not be owned by a display window", exc_info=True)
    # "Exit" in the no-sources popup must leave through the engine's terminal exit (the tray's Exit), never sys.exit.
    dialog._session_exit_hook = partial(request_terminal_exit, engine)
    from engine.settings_session_revert import attach_revert_link
    attach_revert_link(engine, session, dialog)       # Revert Changes exists only on this route (plan L2-d)
    serial = session.serial
    dialog.finished.connect(lambda _result, _engine=engine, _serial=serial: _on_dialog_finished(_engine, _serial))
    h._record_diagnostic_stage("settings_session_show", generation=dialog_generation)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    if session.target.startswith("studio:") and callable(getattr(dialog, "open_initial_studio", None)):
        ThreadManager.single_shot(0, dialog.open_initial_studio)
    if session.state == ABORTED:
        # The process began exiting while the dialog was showing (abort_session ended this session): never revive it.
        for name in ("close", "deleteLater"):
            try:
                getattr(dialog, name)()
            except Exception:
                logger.debug("[SETTINGS_SESSION] Dialog %s after an abort failed", name, exc_info=True)
        return
    if session.finished_early:
        raise RuntimeError("the Settings dialog finished while it was opening")
    session.outside_mark = outside_store_change_mark()      # notes from here on are this session's
    session.state = OPEN
    session.phase = PHASE_SESSION
    session.opened_at = time.perf_counter()
    session.post_live_if_pending()
    logger.info("[SETTINGS_SESSION] open complete serial=%s ms=%.1f open_writes=%d", session.serial,
                (session.opened_at - session.request_start) * 1000, len(session.writes[PHASE_OPEN]))


def request_terminal_exit(engine: ScreensaverEngine) -> None:
    """The dialog asked to exit the application (no sources, user chose Exit): the engine's terminal stop, the one the tray's
    Exit uses, one GUI turn later so the dialog's closeEvent frame has returned. Never ``sys.exit`` with live windows."""
    ThreadManager.single_shot(0, partial(engine.stop, reason="settings_exit_without_sources"))


def _retire_animations(session: SettingsSession) -> None:
    """The dialog's AnimationManager: its timer is registered under the dialog generation until this runs."""
    from engine import engine_handlers as h

    animations, session.animations = session.animations, None
    if animations is None:
        return
    if isinstance(animations, QObject) and not h._qobject_wrapper_is_valid(animations):
        return
    try:
        animations.cleanup()
    except Exception:
        logger.debug("Settings dialog AnimationManager cleanup failed", exc_info=True)
    if not isinstance(animations, QObject) or h._qobject_wrapper_is_valid(animations):
        delete_animations = getattr(animations, "deleteLater", None)
        if callable(delete_animations):
            try:
                delete_animations()
            except Exception:
                logger.debug("Settings AnimationManager deleteLater failed", exc_info=True)


def _abandon_open(engine: ScreensaverEngine, session: SettingsSession) -> None:
    """The dialog could not be built or shown: tear down what exists; the display runtime was never touched."""
    from engine import engine_handlers as h

    session.state = ABORTED
    session.end()
    _release_session_windows(engine)
    dialog = session.dialog
    if dialog is not None:
        try:
            dialog.close()
            dialog.deleteLater()
        except Exception:
            logger.debug("[SETTINGS_SESSION] Abandoned dialog close failed", exc_info=True)
    _retire_animations(session)
    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.critical("[SETTINGS_SESSION] Callbacks of an abandoned dialog could not be cancelled", exc_info=True)
    if session.barrier is not None:
        session.barrier.cancel_for_terminal_shutdown()
    try:
        _set_session_pause(engine, False)
    except Exception:
        logger.debug("[SETTINGS_SESSION] Unpark after an abandoned open failed", exc_info=True)
    engine._active_settings_dialog = None
    engine._settings_session = None
    engine._settings_dialog_active = False
    replay_deferred_monitor_change(engine)
    replay_deferred_runtime_reload(engine)


def replay_deferred_settings_request(engine: ScreensaverEngine) -> None:
    """A Settings request kept during the close (``refocus_session``) goes through the ordinary request path once, now
    that the kept close is complete."""
    target = getattr(engine, "_settings_request_after_close", None)
    engine._settings_request_after_close = None
    if target is None or getattr(engine, "_settings_session", None) is not None:
        return
    from engine import engine_handlers as h

    logger.info("[SETTINGS_SESSION] Opening the Settings request kept during the close target=%s", target or "-")
    h.request_settings_requested(engine, target=target)


def drop_deferred_settings_request(engine: ScreensaverEngine, reason: str) -> None:
    if getattr(engine, "_settings_request_after_close", None) is not None:
        logger.info("[SETTINGS_SESSION] Settings request kept during the close dropped: %s", reason)
    engine._settings_request_after_close = None


def replay_deferred_monitor_change(engine: ScreensaverEngine) -> None:
    """A monitor change that arrived during the session runs now, once, on the display generation the session kept."""
    count = getattr(engine, "_deferred_monitor_count", None)
    engine._deferred_monitor_count = None
    if count is None or getattr(engine, "_settings_session", None) is not None:
        return
    ThreadManager.single_shot(0, partial(engine._on_monitors_changed, count))


def replay_deferred_runtime_reload(engine: ScreensaverEngine) -> None:
    """A failure's runtime reconstruction asked for during the session (``engine_handlers.SETTINGS_DEFERRED_RELOAD_KINDS``:
    the released Visualizer's rebuild raised, or its owner refused the release) is asked for again now, once, through
    the ordinary request, which fences it to the generation that asked and queues it."""
    request = getattr(engine, "_deferred_runtime_reload", None)
    engine._deferred_runtime_reload = None
    if request is None or getattr(engine, "_settings_session", None) is not None:
        return
    from engine import engine_handlers as h
    h.on_custom_layout_reload_requested(engine, *request)


def abort_session(engine: ScreensaverEngine) -> None:
    """The process is exiting: the session ends without a close decision (``engine_lifecycle.stop(exit_app=True)``)."""
    session = getattr(engine, "_settings_session", None)
    if session is None:
        return
    from engine import engine_handlers as h

    session.state = ABORTED
    session.end()
    _release_session_windows(engine)
    engine._settings_session = None
    # The dialog stays in ``_active_settings_dialog`` and the dialog-active gate stays set: ``engine_lifecycle.stop`` closes
    # the dialog right after this call (its closeEvent can flush a sources save, which must still be deferred) and then
    # clears both.
    engine._deferred_monitor_count = None       # the process is exiting: no rebuild follows
    engine._deferred_runtime_reload = None
    drop_deferred_settings_request(engine, "the process is exiting")
    _retire_animations(session)
    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.debug("[SETTINGS_SESSION] Callbacks could not be cancelled while exiting", exc_info=True)
    if session.barrier is not None:
        session.barrier.cancel_for_terminal_shutdown()
    logger.info("[SETTINGS_SESSION] aborted for exit serial=%s", session.serial)


def revert_session(engine: ScreensaverEngine) -> RevertResult:
    """Write the session's journal back (plan L2): every key this session changed returns to its start value, through
    SettingsManager's normal path and in ONE change set (a key that did not exist is removed), then the process-local
    Settings and Widget themes follow what is stored (``rederive_active_themes``, as the dialog's own rollback does).

    Only while the session is OPEN and the journal can be written back; otherwise nothing is written and the result says
    why. It touches no file (Visualizer preset files, theme files) and does not restore anything it did not journal.
    A key that is not exactly back afterwards stays in the journal, so the close still counts it; the others leave it,
    and a full revert leaves the journal empty (the close then decides "no net change").
    """
    session = getattr(engine, "_settings_session", None)
    if session is None or session.state != OPEN:
        return RevertResult(False, "no open Settings session")
    if session.revert_blocker:
        return RevertResult(False, session.revert_blocker)
    manager = getattr(engine, "settings_manager", None)
    if manager is None or not session.observed:
        return RevertResult(False, "the store keeps no change record")
    pending = dict(session.journal)
    ordered = sorted(pending)
    unrestored: tuple[str, ...] = ()
    failure = ""
    try:
        with manager.change_set():          # the manager's and the store's one lock, held through the check and the pop
            # One write per structured root, one per section, flat keys singly (``write_back_store_values``).
            write_back_store_values(manager, pending)
            unrestored = tuple(key for key in ordered if not same_stored_value(manager.peek_store_key(key), pending[key]))
            for key in ordered:
                if key not in unrestored:
                    session.journal.pop(key, None)
    except Exception as exc:
        logger.exception("[SETTINGS_SESSION] The revert failed part-way; the journal is kept")
        failure = f"the revert failed part-way: {type(exc).__name__}: {exc}"
    finally:
        # Whatever was written (a change set commits what it applied) the process-local themes follow the store.
        try:
            from ui.settings_theme_selection import rederive_active_themes
            rederive_active_themes(manager)
        except Exception:
            logger.exception("[SETTINGS_SESSION] The active themes could not follow the reverted settings")
    if failure:
        return RevertResult(False, failure, tuple(sorted(session.journal)))
    logger.info("[SETTINGS_SESSION] reverted serial=%s keys=%d unrestored=%d", session.serial, len(ordered), len(unrestored))
    return RevertResult(True, "", unrestored)


def _on_dialog_finished(engine: ScreensaverEngine, serial: int) -> None:
    """``finished`` is emitted inside the dialog's own close frame: only primitive identity crosses to the next turn."""
    session = getattr(engine, "_settings_session", None)
    if session is not None and session.serial == serial and session.state == OPENING:
        session.finished_early = True      # _build_and_show sees it and ends the session through _abandon_open
        return
    if session is None or session.serial != serial or session.state != OPEN:
        return
    session.state = CLOSING
    callback = partial(_finish_close, engine, serial)
    callback._srpss_runtime_generation = session.dialog_generation     # cancelled with the dialog generation
    ThreadManager.single_shot(0, callback)


def _finish_close(engine: ScreensaverEngine, serial: int) -> None:
    """Retire the dialog's QObject tree, then decide between the full rebuild and the cheap resume."""
    from engine import engine_handlers as h
    from engine.runtime_destruction import qt_replacement_may_run

    session = getattr(engine, "_settings_session", None)
    if session is None or session.serial != serial or session.state != CLOSING:
        return
    # The store is observed (and sources deferred) until the dialog tree is destroyed: the second closeEvent below can
    # still flush tabs and write. The close decision is taken in _after_dialog_destroyed, at the last moment.
    exec_ms = (time.perf_counter() - session.opened_at) * 1000
    h._record_diagnostic_stage("settings_session_close_begin", generation=session.dialog_generation)

    dialog, barrier = session.dialog, session.barrier
    replacement_allowed = qt_replacement_may_run(engine)
    continuation = partial(_after_dialog_destroyed, engine, serial, exec_ms) if replacement_allowed else None

    _retire_animations(session)

    if dialog is not None:
        if isinstance(dialog, QObject):
            if h._qobject_wrapper_is_valid(dialog):
                dialog.close()
                _settle_themes_before_dialog_retirement(engine, session)
                if h._qobject_wrapper_is_valid(dialog):
                    dialog.deleteLater()
        else:
            close = getattr(dialog, "close", None)
            if callable(close):
                close()
            _settle_themes_before_dialog_retirement(engine, session)
            delete = getattr(dialog, "deleteLater", None)
            if callable(delete):
                delete()

    h._retire_settings_service_leases(engine, session.dialog_generation)
    try:
        ThreadManager.cancel_scheduled_single_shots(session.dialog_generation)
    except RuntimeError:
        logger.critical("[LIFECYCLE] Settings callbacks could not be cancelled on the UI thread", exc_info=True)
        session.end()
        if barrier is not None:
            barrier.cancel_for_terminal_shutdown()
        _release_session_windows(engine)
        engine._active_settings_dialog = None
        engine._settings_session = None
        engine._settings_dialog_active = False
        from engine.runtime_destruction import exit_application_after_quick_release
        exit_application_after_quick_release(1, "settings_callbacks_not_cancelled", engine=engine)
        return

    _release_session_windows(engine)
    engine._active_settings_dialog = None
    # Nothing of the dialog may stay reachable from here: the close collection runs while this session object lives.
    session.dialog = None
    dialog = None
    if continuation is None:
        session.end()
        if barrier is not None:
            barrier.cancel_for_terminal_shutdown()
        engine._settings_session = None
        engine._settings_dialog_active = False
        return
    if barrier is None:
        continuation()
        return
    engine._pending_runtime_destruction_barrier = barrier
    h._record_diagnostic_stage("settings_dialog_barrier_seal", generation=session.dialog_generation)
    barrier.seal()
    barrier.then(continuation)


def _settle_themes_before_dialog_retirement(engine, session: SettingsSession) -> None:
    """Settle written selections after close flush, while the dialog's catalogues are still available."""
    try:
        keys = session.all_written_keys()
        written = any(key == "ui.settings_theme_selection" or key == "widget_theme" or key.startswith("widget_theme.")
                      for key in keys)
        if "ui" in keys and not written:
            from collections.abc import Mapping

            before = session.journal.get("ui", UNREADABLE)
            peek = getattr(engine.settings_manager, "peek_store_key", None)
            current = peek("ui") if callable(peek) else UNREADABLE
            # A whole-ui notice may contain only dialog view state. Compare its canonical selector, never trigger theme
            # resolution for a tab/geometry write. An unreadable root cannot prove that the selector stayed unchanged.
            written = not (isinstance(before, Mapping) and isinstance(current, Mapping) and same_stored_value(
                before.get("settings_theme_selection", ABSENT), current.get("settings_theme_selection", ABSENT)))
        if not written:
            return
        # The catalogue is trimmed by dialog destruction. Resolve through the same Reset/Import/Revert entry before
        # deleteLater, so a store-only linked selection can still find its previously inactive disk-backed theme.
        from ui.settings_theme_selection import rederive_active_themes
        rederive_active_themes(engine.settings_manager)
    except Exception as exc:
        logger.exception("[SETTINGS_SESSION] Persisted themes could not be resolved before dialog retirement")
        session.theme_resolution_failure = f"theme resolution failed: {type(exc).__name__}: {exc}"


def decide_close(engine: ScreensaverEngine, session: SettingsSession) -> tuple[bool, bool, list[str]]:
    """The close decision, taken once the dialog tree is destroyed and nothing can write any more: stop observing, then
    ``(rebuild, sources_changed, reasons)`` from the NET change of the written store keys (current value against the
    value the session began with), a store that kept no record, the Widget theme state against its begin reading, notes of
    state changed outside the store that have no identity to compare, and the sources deferred while Settings was open."""
    session.stop_observing()
    try:
        settings_manager = getattr(engine, "settings_manager", None)
        # L2-c: a key a live apply presented counts while its stored value differs from what is presented, even when it
        # is back at its start value (a revert of a live-applied edit whose drain has not run).
        reasons = keys_needing_runtime_rebuild(
            set(session.net_changed_keys(settings_manager)) | set(session.display_stale_keys(settings_manager)))
        net_keys = list(reasons)
        if not session.observed:
            reasons.append("<store keeps no change record>")
        if session.live_failed:
            # The display may hold part of a failed apply: only the full rebuild is known to end it.
            reasons.append(f"<a live apply failed: {session.live_failed}>")
        if session.theme_resolution_failure:
            reasons.append(f"<{session.theme_resolution_failure}>")
        reasons.extend(session.widget_theme_changes())
        outside = outside_store_changes_since(session.outside_mark)
        reasons.extend(outside)
        # The trailing notes, when the exit's renewal carries every one (R-288: Visualizer preset writes).
        renewal_carried = len(outside) if outside and outside_store_changes_renewal_carries(session.outside_mark) else 0
        sources_changed = _image_sources_changed(engine, session, net_keys)
        try:
            _plan_live_apply(engine, session, net_keys, reasons, sources_changed, renewal_carried=renewal_carried)
        except Exception as exc:         # a failed plan is "no plan": the close rebuilds, as it did before L2-b
            logger.warning("[SETTINGS_SESSION] Appearance plan failed serial=%s: %s; full rebuild", session.serial, exc,
                           exc_info=True)
            session.live_plan, session.live_refusal = None, f"the plan failed: {type(exc).__name__}: {exc}"
    finally:
        session.discard_journal()      # the decision is the journal's last use on every path
    return bool(reasons) or sources_changed, sources_changed, reasons


def _image_sources_changed(engine, session: SettingsSession, net_keys: list[str]) -> bool:
    """L3-c: whether the close must rebuild the engine's image sources. The engine's source route defers every
    ``sources`` write while Settings is open (``_sources_changed_during_settings``); with a change record the NET keys
    decide instead (a reverted folder edit, or a dialog-only key such as ``sources.mode``, leaves the running sources
    what the store names), and the deferral is then settled here. Without a record the deferral stands.

    L3-c audit: a store reload counts as a source change (S1). The deferral is settled only when the session set it
    (M2: a flag already set at the open means the running sources were behind the store before this session; it is
    handed on, never cleared unserved) and every net key is one the classifier names (S1: an unknown key or a sentinel
    leaves it standing, and the close then takes the rebuild with it)."""
    from engine.settings_live_apply import changes_image_sources, table_names_key

    deferred = bool(getattr(engine, "_sources_changed_during_settings", False))
    if not session.observed:
        return deferred
    if getattr(engine, "_image_sources_waiting_for_display", False):
        # No source initialisation has run for this generation yet (no display, or a suspended selection): the one that
        # will run reads the store and consumes the flag. Nothing is rebuilt here; a source write keeps the flag set.
        if deferred:
            logger.info("[SETTINGS_SESSION] Source change handed on serial=%s: the image sources wait for their first "
                        "initialisation", session.serial)
        return False
    if any(key == STORE_RELOADED or changes_image_sources(key) for key in net_keys):
        return True
    if not deferred:
        return False
    unknown = sorted(key for key in net_keys if not table_names_key(key))
    if unknown:
        logger.info("[SETTINGS_SESSION] Deferred source change kept serial=%s: net keys the classifier does not name %s",
                    session.serial, unknown[:6])
        return True
    if session.sources_deferred_at_open:
        # The running sources were behind the store before this session opened: served here (rebuilt in place at this
        # close, or the rebuild with the flag handed on), never cleared unserved.
        logger.info("[SETTINGS_SESSION] Source change pending since before the session serial=%s: served at this close",
                    session.serial)
        return True
    engine._sources_changed_during_settings = False
    logger.info("[SETTINGS_SESSION] Deferred source change settled serial=%s: no source key the engine reads is net "
                "changed", session.serial)
    return False


def _plan_live_apply(engine, session: SettingsSession, net_keys: list[str], reasons: list[str],
                     sources_changed: bool, *, renewal_carried: int = 0) -> None:
    """Whether the rebuild this close would take can be an in-place appearance apply instead (L2-b): only when every
    reason is a net changed store key, resolved Widget theme input or one of the ``renewal_carried`` trailing
    outside-store notes the exit's renewal carries (no unrecorded store or other outside-store note), and the exact
    keys and leaves classify as appearance. A sources change (L3-c) adds the ``SOURCES`` group: the in-place apply
    rebuilds the image sources first. Reads the journal, which the caller discards after."""
    from engine.settings_live_apply import SOURCES

    from engine.settings_live_apply import LiveApplyPlan

    session.live_plan, session.live_refusal = None, ""
    _plan_appearance(engine, session, net_keys, reasons, renewal_carried)
    plan = session.live_plan
    if plan is None and sources_changed and not reasons:
        # L3-c audit M2: a source change pending since before the session, with nothing else changed, is served here.
        plan = LiveApplyPlan(frozenset(), frozenset(), ())
    if plan is None:
        return                             # the rebuild, which hands any source change on to the fresh start
    # The SOURCES group is the decision's, not the classifier's: added when the sources must be rebuilt (a pending change
    # has no net key), removed when they must not (the image sources wait for their first initialisation).
    groups = plan.groups | {SOURCES} if sources_changed else plan.groups - {SOURCES}
    from dataclasses import replace

    session.live_plan = replace(plan, groups=groups)


def _plan_appearance(engine, session: SettingsSession, net_keys: list[str], reasons: list[str],
                     renewal_carried: int = 0) -> None:
    from dataclasses import replace
    from engine.settings_live_apply import LiveApplyPlan, THEME, classify_changes

    # The trailing outside-store notes the exit's renewal carries need no owner of their own: every kept close renews
    # (``apply_live_appearance(renew=True)``), and the renewed Visualizer reads the preset catalogue as a rebuilt one
    # would.
    considered = reasons[:len(reasons) - renewal_carried]
    theme_changed = "active Widget theme changed" in considered[len(net_keys):]
    if theme_changed:
        # This resolved identity has an in-place owner path. Unreadable state, a failed live apply and every unknown
        # outside-store note still refuse the plan below, preserving the logged generation recovery boundary.
        reasons_without_theme = [reason for reason in considered if reason != "active Widget theme changed"]
    else:
        reasons_without_theme = considered

    if not reasons_without_theme:
        if session.live_applies or theme_changed or renewal_carried:
            # L2-c: nothing is net changed, but live applies swapped the widgets snapshot while open, possibly to a value
            # a later edit took back (a held look leaf read into the snapshot by a chrome drain, then reverted). The empty
            # plan replaces the snapshot from the final store and unparks, so a kept generation never keeps a stale one.
            session.live_plan = LiveApplyPlan(frozenset({THEME}) if theme_changed else frozenset(), frozenset(), ())
        return
    if len(net_keys) != len(reasons_without_theme):
        session.live_refusal = "a reason other than a changed store key: " + "; ".join(reasons_without_theme[len(net_keys):][:3])
        return
    peek = getattr(getattr(engine, "settings_manager", None), "peek_store_key", None)
    if not callable(peek):
        session.live_refusal = "the store cannot be read for the current values"
        return
    # Each key is compared with what the display PRESENTS (L2-c: a live apply's value, else the start value), so what
    # the per-edit path already applied is neither applied again nor missed. Nothing outstanding: the empty plan (the
    # snapshot and the unpark only) keeps the generation.
    changes = session.outstanding_changes(peek, net_keys)
    if not changes:
        session.live_plan = LiveApplyPlan(frozenset({THEME}) if theme_changed else frozenset(), frozenset(), tuple(net_keys))
        return
    session.live_plan, session.live_refusal = classify_changes(changes)
    if session.live_plan is not None:
        groups = session.live_plan.groups | {THEME} if theme_changed else session.live_plan.groups - {THEME}
        session.live_plan = replace(session.live_plan, groups=groups)


def _manager_is_the_sessions(manager, session: SettingsSession) -> bool:
    return manager is not None and id(manager) == session.manager_identity and int(
        getattr(manager, "_runtime_generation", -1)) == session.runtime_generation


def _collect_closed_dialog(engine) -> float | None:
    """The dialog's one garbage collection of a kept close (milliseconds; None when there is no policy or it failed)."""
    policy = getattr(engine, "_gc_policy", None)
    collect = getattr(policy, "collect_closed_settings_session", None)
    if not callable(collect):
        return None
    started = time.perf_counter()
    try:
        collect()
    except Exception:
        logger.debug("[SETTINGS_SESSION] Close collection failed", exc_info=True)
        return None
    return (time.perf_counter() - started) * 1000


def _thaw_for_the_renewal(engine) -> bool:
    """The Settings exit's renewal retires the revealed generation's widgets and Visualizer, so the frozen heap goes back
    to the collector first (``thaw_for_runtime_retirement``): their cycles are then collected after the retirements,
    and the freeze after the close takes in the renewed ones (a freeze is a no-op while the generation is still frozen,
    which would leave every renewed owner in each later gen2 scan). True when it thawed."""
    policy = getattr(engine, "_gc_policy", None)
    thaw = getattr(policy, "thaw_for_runtime_retirement", None)
    if not callable(thaw):
        return False
    try:
        return bool(thaw())
    except Exception:
        logger.debug("[SETTINGS_SESSION] Thaw before the renewal failed", exc_info=True)
        return False


def _apply_appearance_in_place(engine, session: SettingsSession):
    """The kept close (L2-b), the Settings exit's gentle partial rebuild (operator, 6 Dec): ONE apply call on the kept
    generation (``engine.settings_live_apply.apply_live_appearance`` with ``renew``), which replaces every family
    instance from the store while the Visualizer is released, then unparks at its own point in the order, which admits a
    fresh Visualizer. The frozen heap is thawed first and the close's one collection runs after the retirements (the
    caller freezes again once the session is gone). ``(collect_ms, resumed, thawed)`` when it all applied; None when
    anything refused or failed (logged once, with the reason): the caller then takes the full rebuild, which replaces
    whatever the apply had already presented.

    L3-c: a plan with ``SOURCES`` rebuilds the engine's image sources first, while the Visualizer is still released (the
    sources touch no display state; the next rotation draws from the new queue)."""
    from engine.settings_live_apply import SOURCES, apply_live_appearance

    manager = getattr(engine, "display_manager", None)
    plan = session.live_plan
    if not _manager_is_the_sessions(manager, session):
        logger.warning("[SETTINGS_SESSION] Appearance not applied in place serial=%s: the display generation is not the "
                       "session's; full rebuild", session.serial)
        return None
    collect_ms = None
    if SOURCES in plan.groups and not _reinitialize_sources(engine, session):
        return None
    thawed = _thaw_for_the_renewal(engine)
    resumed = {"value": False, "ran": False}

    def resume() -> None:
        nonlocal collect_ms
        collect_ms = _collect_closed_dialog(engine)         # the close's one collection, after the renewal's retirements
        resumed["ran"] = True
        resumed["value"] = _set_session_pause(engine, False)

    reason = apply_live_appearance(manager, plan, resume, renew=True)
    if reason is not None:
        logger.warning("[SETTINGS_SESSION] Appearance not applied in place serial=%s keys=%s: %s; full rebuild",
                       session.serial, list(plan.keys)[:12], reason)
        if resumed["ran"]:
            # The ordinary changed close stops with the Visualizer released: the fallback rebuild starts from that
            # state, not from a freshly admitted (possibly mid-activation) owner.
            try:
                _set_session_pause(engine, True)
            except Exception:
                logger.debug("[SETTINGS_SESSION] Re-park before the fallback failed", exc_info=True)
        return None
    return collect_ms, resumed["value"], thawed


def _freeze_after_the_renewal(engine, manager) -> None:
    """Freeze the generation again once the renewed layer's reveal ends (``DisplayManager.call_after_settings_exit_reveal``:
    the exit's coordinated reveal), as a fresh start freezes at its reveal's completion (``_on_startup_reveal_completed``),
    so the renewed owners' warm-up is in the frozen set and no freeze lands inside the fade. Fenced to this generation (a
    replacement freezes at its own reveal). An engine that is not RUNNING then does not freeze; it is recorded like the
    open-session skip, so the next kept close retries it. With no reveal pending, one GUI turn later."""
    freeze_revealed = getattr(engine, "_freeze_revealed_generation", None)
    if not callable(freeze_revealed):
        return
    generation = getattr(engine, "_runtime_generation", None)

    def freeze() -> None:
        if getattr(engine, "display_manager", None) is not manager or getattr(engine, "_runtime_generation", None) != generation:
            return
        state = getattr(getattr(engine, "_get_state", lambda: None)(), "name", "")
        if state != "RUNNING":
            engine._reveal_freeze_skipped_for_session = True
            logger.info("[SETTINGS_SESSION] Freeze after the renewal deferred: the engine is %s", state or "unknown")
            return
        try:
            freeze_revealed()
        except Exception:
            logger.debug("[SETTINGS_SESSION] Freeze after the renewal failed", exc_info=True)

    freeze._srpss_runtime_generation = generation          # cancelled with the generation's scheduled callbacks
    after_reveal = getattr(manager, "call_after_settings_exit_reveal", None)
    if callable(after_reveal) and after_reveal(freeze):
        return
    ThreadManager.single_shot(0, freeze)


def _reinitialize_sources(engine, session: SettingsSession) -> bool:
    """L3-c: the image sources, queue, prefetcher and background refresh rebuilt in place from the store
    (``engine_handlers.reinitialize_sources_in_place``). False (logged once): the close takes the labelled rebuild with
    the source change handed on, so the fresh start initialises the store's sources."""
    from engine import engine_handlers as h

    try:
        rebuilt = bool(h.reinitialize_sources_in_place(engine))
        why = "no valid sources or no queue from the stored sources"
    except Exception as exc:
        logger.debug("[SETTINGS_SESSION] Source rebuild raised", exc_info=True)
        rebuilt, why = False, f"{type(exc).__name__}: {exc}"
    if not rebuilt:
        engine._sources_changed_during_settings = True
        logger.warning("[SETTINGS_SESSION] Sources not reinitialized in place serial=%s: %s; full rebuild",
                       session.serial, why)
        return False
    engine._sources_changed_during_settings = False
    session.sources_applied = True
    logger.info("[SETTINGS_SESSION] Sources reinitialized in place serial=%s", session.serial)
    return True


def _after_dialog_destroyed(engine: ScreensaverEngine, serial: int, exec_ms: float) -> None:
    """The dialog's tree is gone. The old layer fades out behind the PAUSED dim first (``DisplayManager.
    fade_out_for_settings_exit``, operator 6 Dec: "Fade out before the dim fades out? Gently."), and this runs again once
    it has: the close is decided then, at the last moment, and renews (or rebuilds) behind the closed gates."""
    from engine import engine_handlers as h
    from engine.runtime_destruction import continue_after_runtime_destruction, qt_replacement_may_run

    session = getattr(engine, "_settings_session", None)
    if session is None or session.serial != serial or session.state != CLOSING:
        return
    if not qt_replacement_may_run(engine):
        session.end()
        engine._settings_session = None
        engine._settings_dialog_active = False
        return
    if not session.exit_faded_out:
        session.exit_faded_out = True
        manager = getattr(engine, "display_manager", None)
        fade_out = getattr(manager, "fade_out_for_settings_exit", None) if _manager_is_the_sessions(manager, session) else None
        if callable(fade_out) and fade_out(partial(_after_dialog_destroyed, engine, serial, exec_ms)):
            return
    rebuild, sources_changed, reasons = decide_close(engine, session)
    if not rebuild and session.live_plan is None and _manager_is_the_sessions(
            getattr(engine, "display_manager", None), session):
        # Operator, 6 Dec: every Settings exit is the gentle partial rebuild, a visit that changed nothing too. Its empty
        # plan refreshes the snapshot and renews the presentation (``_apply_appearance_in_place``).
        from engine.settings_live_apply import LiveApplyPlan

        session.live_plan = LiveApplyPlan(frozenset(), frozenset(), ())
    # The candidate route, not the outcome: a planned live apply below usually keeps the generation. The outcome is
    # logged once it is known ("closed ... kept the display generation", or "outcome=rebuild" with its reason).
    candidate = "live_apply" if session.live_plan is not None else ("rebuild" if rebuild else "keep")
    logger.info(
        "[SETTINGS_SESSION] close serial=%s open_s=%.2f written=%d (open phase %d) reasons=%s sources_changed=%s "
        "candidate=%s written_keys=%s live_apply=%s",
        session.serial, exec_ms / 1000.0, len(session.all_written_keys()), len(session.writes[PHASE_OPEN]),
        reasons[:12], sources_changed, candidate,
        sorted(session.all_written_keys())[:12],
        "planned" if session.live_plan is not None else (session.live_refusal or "n/a"),
    )
    h._record_diagnostic_stage("settings_retired_runtime_destroyed", generation=session.dialog_generation)

    # L2-b: a close whose whole net change is appearance is applied to the kept generation; any refusal is logged once
    # and the full rebuild below runs unchanged.
    # A close with no reason carries a plan only when live applies ran (L2-c): its empty plan refreshes the snapshot, and
    # if even that refuses, the full rebuild is the one route known to end the stale state.
    applied_live = None
    if session.live_plan is not None:
        applied_live = _apply_appearance_in_place(engine, session)
        rebuild = applied_live is None
        # A successful source stage already acknowledged the change. A later appearance refusal must not resurrect
        # that stale request and rescan/recreate the same sources during the display reconstruction.
        sources_changed = sources_changed and not session.sources_applied

    if rebuild:
        logger.info("[SETTINGS_SESSION] close serial=%s outcome=rebuild reason=%s", session.serial,
                    "live apply refused (logged above)" if session.live_plan is not None
                    else (session.live_refusal or (reasons[0] if reasons else "unclassified")))
        # Today's full-stop route, unchanged: the session ends first so the replacement generation freezes normally.
        engine._settings_session = None
        engine._deferred_monitor_count = None      # the rebuild reads the current topology itself
        engine._deferred_runtime_reload = None     # the rebuild is the reconstruction
        # The full-stop rebuild refuses Settings requests until its replacement runs (``request_settings_requested``).
        drop_deferred_settings_request(engine, "the close rebuilds the display generation")
        from core.diagnostics import lifecycle_window
        lifecycle_window.open_window("settings")      # closed by the replacement's reveal
        try:
            engine.stop(exit_app=False, reason="settings")
            # The retired generation left the pause owner in its teardown, still paused, as the full stop always took
            # it; the replacement binds unpaused.
            _set_session_pause(engine, False)
        except Exception:
            engine._settings_dialog_active = False
            logger.critical("[LIFECYCLE] Settings close aborted because runtime teardown failed", exc_info=True)
            h._exit_after_lifecycle_failure(engine, "settings_teardown_failed")
            return
        continue_after_runtime_destruction(
            engine,
            partial(h._restart_after_settings_dialog_destroyed, engine, session.request_start, exec_ms, sources_changed),
        )
        return

    # The generation was kept: the renewal applied in place (it collected and unpaused in its own order). Every close on
    # the session's own generation carries a plan (the empty one above), so without one the generation is not the
    # session's: deferred rebuilds make that unreachable; if it ever happens the new generation was bound paused by the
    # pause owner, and the session's reason ends here with no renewal.
    manager = getattr(engine, "display_manager", None)
    resumed = thawed = False
    try:
        if applied_live is not None:
            collect_ms, resumed, thawed = applied_live
        else:
            collect_ms = _collect_closed_dialog(engine)
            if manager is not None:
                logger.critical("[SETTINGS_SESSION] The display generation changed during the session serial=%s; its "
                                "pause ends without a renewal", session.serial)
            resumed = _set_session_pause(engine, False)
    finally:
        engine._settings_session = None
        engine._settings_dialog_active = False
    replay_deferred_runtime_reload(engine)
    # When the renewal thawed the generation, or this session made the reveal's freeze return early (the engine records
    # it at that early return): once, at the renewed layer's reveal end. Never a blanket call at every kept close.
    if thawed or getattr(engine, "_reveal_freeze_skipped_for_session", False):
        _freeze_after_the_renewal(engine, manager)
    replay_deferred_monitor_change(engine)
    from rendering.runtime_input import suppress_runtime_pointer_input
    suppress_runtime_pointer_input(700, reason="settings_session_close")
    replay_deferred_settings_request(engine)
    logger.info("[SETTINGS_SESSION] closed serial=%s kept the display generation collect_ms=%s visualizer_resumed=%s "
                "appearance_applied_in_place=%s",
                session.serial, "n/a" if collect_ms is None else f"{collect_ms:.1f}", resumed, applied_live is not None)
    h._record_diagnostic_stage("settings_session_closed", generation=session.dialog_generation)
