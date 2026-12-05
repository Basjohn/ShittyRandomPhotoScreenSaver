"""The Revert Changes control's link to the live Settings session (plan L2-d).

The session (``engine/settings_session.py``) keeps the revert journal and owns ``revert_session``; the dialog owns the
control. This link is the one thing between them: it is attached to the dialog only on the session route (the
Dashboard's engine-owned session), so a dialog without it (the ``/s`` saver's legacy route, CONFIG) shows no control,
exactly as a dialog without ``_session_exit_hook`` keeps its own exit.

What the control shows follows the journal through the store's own observer (``observe_store_changes``, which sees
every write, notice or not): every write posts ONE re-read for the next GUI turn (a burst costs one read), never a timer
and never a poll. A whole-store notice (``SettingsManager.settings_changed`` with ``'*'``: Reset to Defaults, Import
Settings, ``clear``) makes the journal not revertible; the reason is stored on the session (``revert_blocker``) like its
other reasons.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QMetaObject, QObject, Qt, Signal, Slot

from core.logging.logger import get_logger
from core.settings.session_changes import DERIVED_KEYS, UI_USER_SETTINGS, UNREADABLE
from core.settings.stored_values import same_stored_value

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine
    from engine.settings_session import RevertResult

logger = get_logger(__name__)

#: The session's reason after a whole-store notice (``SettingsManager`` publishes ``'*'`` for a reset, an import and a clear).
WHOLE_STORE_BLOCKER = "settings were reset or imported in this session"


@dataclass(frozen=True)
class RevertState:
    """What the control shows. ``count``: changed settings (leaves) the revert would return. ``blocker``: why the journal
    cannot be written back (the session's own reason, "" while it can); ``open``: a session this link belongs to is
    still open or opening."""

    count: int = 0
    blocker: str = ""
    open: bool = False

    @property
    def available(self) -> bool:
        return self.open and not self.blocker and self.count > 0


def _changed_leaves(current: Any, start: Any) -> int:
    """How many leaves differ between two stored values (a mapping on both sides is compared leaf by leaf)."""
    if same_stored_value(current, start):
        return 0
    if type(current) is dict and type(start) is dict:
        return sum(_changed_leaves(current.get(name, _MISSING), start.get(name, _MISSING))
                   for name in set(current) | set(start))
    return 1


_MISSING: Any = object()


def changed_setting_count(journal: dict[str, Any], peek) -> int:
    """The changed settings of a journal snapshot: the leaves whose stored value differs from the session's start,
    without the dialog's view state and without a derived key whose source changed too."""
    differing: dict[str, int] = {}
    for key, start in journal.items():
        if key.startswith("ui.") and key not in UI_USER_SETTINGS:
            continue
        current = peek(key)
        count = 1 if current is UNREADABLE else _changed_leaves(current, start)
        if count:
            differing[key] = count
    return sum(count for key, count in differing.items() if DERIVED_KEYS.get(key) not in differing)


class SessionRevertLink(QObject):
    """The dialog's handle on one session (by serial): its state, its revert, and a ``stateChanged`` notice.

    Parented to the dialog, so it dies with the dialog's tree and Qt drops its connection to the manager with it."""

    stateChanged = Signal()

    def __init__(self, engine: ScreensaverEngine, serial: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._serial = serial
        self._refresh_posted = False
        manager = getattr(engine, "settings_manager", None)
        # The store's observer sees every write, also those that publish no notice (``emit_change=False``: Widgets
        # tab resets, Edit-mode slot writes). It runs under the store lock on the writing thread, so it only posts the
        # queued, coalesced re-read. Removed when this link is destroyed (the remover holds the store lock, so no call
        # is in flight past it; Qt drops a posted event whose receiver is deleted).
        observe = getattr(manager, "observe_store_changes", None)
        remove = observe(self._on_store_write) if callable(observe) else None
        if callable(remove):
            self.destroyed.connect(lambda *_args, remove=remove: remove())
        self._remove_observer = remove
        # The whole-store notice ('*': reset, import, clear) only marks the journal not revertible.
        signal = getattr(manager, "settings_changed", None)
        if signal is not None:
            # Auto connection: a notice published on another thread reaches this slot on the GUI thread, queued.
            signal.connect(self._on_store_notice)

    def release(self) -> None:
        """Stop following the store (also done when the link is destroyed)."""
        remove, self._remove_observer = self._remove_observer, None
        if callable(remove):
            remove()

    def _on_store_write(self, _keys, _previous=None) -> None:
        try:
            self._post_refresh()
        except RuntimeError:          # the Qt object is already gone; its remover runs next
            pass

    def _session(self):
        session = getattr(self._engine, "_settings_session", None)
        if session is None or getattr(session, "serial", None) != self._serial:
            return None
        return session

    def state(self) -> RevertState:
        from engine.settings_session import OPEN, OPENING

        session = self._session()
        if session is None or session.state not in (OPEN, OPENING):
            return RevertState()
        manager = getattr(self._engine, "settings_manager", None)
        peek = getattr(manager, "peek_store_key", None)
        if not callable(peek) or not session.observed:
            return RevertState(open=True, blocker="the store keeps no change record")
        # One C-level copy: the observer may add a key on a writing thread meanwhile, never mid-copy.
        journal = dict(session.journal)
        return RevertState(changed_setting_count(journal, peek), session.revert_blocker, True)

    def revert(self) -> RevertResult:
        from engine.settings_session import RevertResult, revert_session

        if self._session() is None:
            return RevertResult(False, "no open Settings session")
        try:
            return revert_session(self._engine)
        finally:
            self._post_refresh()

    @Slot(str, object)
    def _on_store_notice(self, key: str, _value: object) -> None:
        if key != "*":
            return                    # every write already reached _on_store_write
        session = self._session()
        if session is not None and not session.revert_blocker:
            session.revert_blocker = WHOLE_STORE_BLOCKER
            logger.info("[SETTINGS_SESSION] revert blocked serial=%s: %s", session.serial, WHOLE_STORE_BLOCKER)
        self._post_refresh()

    def _post_refresh(self) -> None:
        if self._refresh_posted:
            return
        self._refresh_posted = True
        QMetaObject.invokeMethod(self, "_refresh", Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _refresh(self) -> None:
        self._refresh_posted = False
        self.stateChanged.emit()


def attach_revert_link(engine: ScreensaverEngine, session, dialog) -> None:
    """Give the session's dialog its Revert Changes link (a dialog without ``attach_session_revert`` is left alone)."""
    attach = getattr(dialog, "attach_session_revert", None)
    if not callable(attach):
        return
    parent = dialog if isinstance(dialog, QObject) else None
    attach(SessionRevertLink(engine, session.serial, parent))
