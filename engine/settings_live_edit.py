"""L2-c: an appearance edit shows on the kept display generation while Settings is still open.

The trigger is the store's observer, the one the session's revert journal already uses (``SettingsSession.record``):
every committed write reaches it, the ``emit_change=False`` ones included (readiness D2), never the ``settings_changed``
notice. The observer runs on the WRITING thread under the store lock, so it only records the keys and posts ONE drain to
the GUI thread (a queued signal of a QObject created on the GUI thread at open: an event post, no timer, no polling).
Everything written before the drain runs is one apply: the store's change sets and the tabs' delayed saves coalesce.
The drain reads the store, which waits for any change set another thread still holds open, so it only ever sees
committed values.

One drain, on the GUI thread, for the open session only:

* the outstanding change is what the store holds against what the display PRESENTS (``SettingsSession.
  outstanding_changes``: a live apply's value, else the start value), over the keys just written and the ones still
  outstanding. A key with no runtime consumer is not looked at.
* it goes through L2-b's classifier unchanged. Anything it does not name, or a mix, is not applied and touches nothing:
  it stays outstanding, so later edits wait too (their apply would otherwise carry a snapshot holding the unapplied
  change), until it is reverted or the dialog closes, where the close decides as today. A Widget theme change waits too.
* the Visualizer stays parked: the groups that need it running (``PARKED_DEFERRED_GROUPS``: the same-mode activation and
  the expanded overlays) are held for the close; nothing here unparks or activates. A frame or shadow change the
  admitted Visualizer card refuses (it takes them at construction) is held as well.
* the rest is L2-b's ``apply_live_appearance`` with a resume that does nothing, so only the change's own groups and
  families are touched. On success the display presents the new values (``presented``); a failure (an exception or a
  refusing owner, possibly part-way) is logged once, ends the per-edit applies for the session (no retry) and makes the
  close rebuild. Nothing raises out of the drain.

Plan: Current_Plan.md section 1B.8 "L2-c"; Docs/Future_Work/Live_Settings_L2_Readiness.md "L2-c as built".
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt, Signal

from core.logging.logger import get_logger

if TYPE_CHECKING:
    from engine.screensaver_engine import ScreensaverEngine
    from engine.settings_session import SettingsSession

logger = get_logger(__name__)


class _LiveEditPost(QObject):
    """Lives on the GUI thread; ``posted.emit()`` from any thread queues one ``drain`` call there."""

    posted = Signal()

    def __init__(self, engine: Any, serial: int) -> None:
        super().__init__()
        self._engine = engine
        self._serial = serial
        self.posted.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self) -> None:
        drain(self._engine, self._serial)


def attach(engine: ScreensaverEngine, session: SettingsSession) -> None:
    """Give ``session`` its drain post (called on the GUI thread at open, before the store is observed)."""
    poster = _LiveEditPost(engine, session.serial)
    session.live_poster = poster
    session.attach_live_post(poster.posted.emit)


def drain(engine: Any, serial: int) -> None:
    """The queued drain (GUI thread). Never raises: a failure is logged once and the close decides."""
    session = getattr(engine, "_settings_session", None)
    if session is None or session.serial != serial or session.live_disabled:
        return
    from engine.settings_session import OPEN, OPENING
    if session.state == OPENING:
        session.defer_live_keys()          # the open posts them again once the session is OPEN
        return
    keys = session.take_live_keys()
    if session.state != OPEN:
        return                             # closing: the close decides from the same journal and presented values
    try:
        _apply_outstanding(engine, session, keys)
    except Exception as exc:               # nothing of the apply ran (it catches its own): stop, the close decides
        session.live_disabled = f"the per-edit planning failed: {type(exc).__name__}: {exc}"
        logger.warning("[SETTINGS_SESSION] Per-edit appearance apply stopped serial=%s: %s", session.serial,
                       session.live_disabled, exc_info=True)


def _apply_outstanding(engine: Any, session: SettingsSession, keys: set[str]) -> None:
    from engine.settings_live_apply import (
        PARKED_DEFERRED_GROUPS,
        apply_live_appearance,
        classify_changes,
        presented_value,
        without_groups,
    )
    from engine.settings_session import _manager_is_the_sessions

    manager = getattr(engine, "display_manager", None)
    peek = getattr(getattr(engine, "settings_manager", None), "peek_store_key", None)
    if not callable(peek) or not _manager_is_the_sessions(manager, session):
        session.live_disabled = "no store to read or the display generation is not the session's"
        return
    changes = session.outstanding_changes(peek, set(keys) | session.live_outstanding)
    session.live_outstanding = set(changes)
    if not changes:
        return
    if session.widget_theme_changes():
        return                             # the families would project the new theme: the close rebuilds for it
    plan, why = classify_changes(changes)
    if plan is None:
        logger.debug("[SETTINGS_SESSION] Edit not applied live serial=%s: %s", session.serial, why)
        return
    live_plan = without_groups(plan, PARKED_DEFERRED_GROUPS)
    if live_plan is None:
        return                             # only what the close applies after the unpark
    if live_plan.needs_no_visualizer_card and manager.has_visualizer_card():
        return                             # the card takes its frame and shadow at construction: the close decides
    reason = apply_live_appearance(manager, live_plan, lambda: None)      # the Visualizer stays parked
    if reason is not None:
        session.live_failed = session.live_disabled = reason
        logger.warning("[SETTINGS_SESSION] Edit not applied live serial=%s keys=%s: %s; per-edit apply stopped, the close "
                       "rebuilds", session.serial, sorted(changes)[:12], reason)
        return
    for key, (shown, current) in changes.items():
        session.presented[key] = presented_value(key, shown, current, PARKED_DEFERRED_GROUPS)
    session.live_outstanding = set(session.outstanding_changes(peek, changes))
    session.live_applies += 1
    logger.debug("[SETTINGS_SESSION] Edit applied live serial=%s groups=%s held=%s", session.serial,
                 sorted(live_plan.groups), sorted(session.live_outstanding))
