"""The Revert Changes control's link to the live Settings session (plan L2-d).

The session (``engine/settings_session.py``) keeps the revert journal and owns ``revert_session``; the dialog owns the
control. This link is the one thing between them: it is attached to the dialog only on the session route (the
Dashboard's engine-owned session), so a dialog without it (the ``/s`` saver's legacy route, CONFIG) shows no control,
exactly as a dialog without ``_session_exit_hook`` keeps its own exit.

What the control shows follows the journal through the store's existing change notices
(``SettingsManager.settings_changed``): every notice posts ONE re-read for the next GUI turn (a burst of notices costs one
read), never a timer and never a poll. A whole-store notice (``'*'``: Reset to Defaults, Import Settings, ``clear``)
makes the journal not revertible; the reason is stored on the session (``revert_blocker``) like its other reasons.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QMetaObject, QObject, Qt, Signal, Slot

from core.logging.logger import get_logger
from core.settings.session_changes import UNREADABLE
from core.settings.stored_values import same_stored_value

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine
    from engine.settings_session import RevertResult

logger = get_logger(__name__)

#: The session's reason after a whole-store notice (``SettingsManager`` publishes ``'*'`` for a reset, an import and a clear).
WHOLE_STORE_BLOCKER = "settings were reset or imported in this session"

#: ``ui`` leaves that are user settings (the Settings theme group of Live_Settings_L2_Readiness sec. 2). Every other
#: ``ui`` leaf is the dialog's own view state (remembered tab, geometry, bucket open states): the revert writes it back
#: like any journaled key, but it is not a "changed setting" and alone it does not enable the control.
UI_USER_SETTINGS = frozenset({"ui.settings_theme_selection", "ui.settings_borderless", "ui.theme_favourites"})

#: A key the manager derives from another one in the same write: counted only when its source did not change too.
DERIVED_KEYS = {"display.monitor_bindings": "display.show_on_monitors"}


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
        signal = getattr(manager, "settings_changed", None)
        if signal is not None:
            # Auto connection: a notice published on another thread reaches this slot on the GUI thread, queued.
            signal.connect(self._on_store_notice)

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
        if key == "*":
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
