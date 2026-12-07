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
  change), until it is reverted or the dialog closes, where the close decides as today. While such a key blocks, a
  drain that writes neither it nor a new key is skipped before any store read (``live_blocked``). A Widget theme change
  waits too (read after the classifier, the cheaper check).
* the Visualizer stays parked: the groups that need it running (``PARKED_DEFERRED_GROUPS``: the same-mode activation and
  the expanded overlays) and the coordinated Widget theme commit are held for the close; nothing here unparks or
  activates. Frame and shadow changes use the Visualizer card's scoped projection entry even while parked.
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
    applies_before = session.live_applies
    try:
        _apply_outstanding(engine, session, keys)
    except Exception as exc:
        # The planning or the bookkeeping raised (``apply_live_appearance`` catches its own errors). When it raised
        # after this drain's apply ran (recording ``presented``), the display may show values ``presented`` does not
        # name, so the close must rebuild; before it, nothing was applied and the close decides as L2-b's.
        if session.live_applies != applies_before:
            session.live_failed = session.live_failed or f"the per-edit bookkeeping failed: {type(exc).__name__}: {exc}"
        session.live_disabled = f"the per-edit planning failed: {type(exc).__name__}: {exc}"
        logger.warning("[SETTINGS_SESSION] Per-edit appearance apply stopped serial=%s: %s", session.serial,
                       session.live_disabled, exc_info=True)


def _refused_key(changes, why: str) -> str | None:
    """The change key the classifier's refusal names (it reports the first key it cannot place, as ``key: ...`` or
    ``key.leaf: ...``); None when the refusal names no single key."""
    for key in sorted(changes, key=len, reverse=True):
        if why.startswith(f"{key}:") or why.startswith(f"{key}."):
            return key
    return None


def _holds_presence_for_the_close(session: SettingsSession, plan: Any, changes: dict) -> bool:
    """L3-b/L3-a: an owner turned on or off is admitted or retired by the close only. Until then the per-edit path
    blocks on it as on a refused key, so no snapshot swap hands the geometry resolvers (or the Visualizer binding) an
    owner the display does not show; the close classifies the net change again."""
    from engine.settings_live_apply import PRESENCE_GROUPS, presence_change_key

    if not plan.groups & PRESENCE_GROUPS:
        return False
    blocker = presence_change_key(changes) or sorted(changes)[0]
    session.live_blocked = (blocker, frozenset(changes))
    logger.debug("[SETTINGS_SESSION] Edit held for the close serial=%s: %s turns an owner on or off",
                 session.serial, blocker)
    return True


def _apply_outstanding(engine: Any, session: SettingsSession, keys: set[str]) -> None:
    from engine.settings_live_apply import (
        HELD_FOR_CLOSE_GROUPS,
        RENEWED_FAMILY_READ,
        apply_live_appearance,
        classify_changes,
        presented_value,
        renewed_family_read_key,
        without_groups,
    )
    from engine.settings_session import _manager_is_the_sessions

    manager = getattr(engine, "display_manager", None)
    peek = getattr(getattr(engine, "settings_manager", None), "peek_store_key", None)
    if not callable(peek) or not _manager_is_the_sessions(manager, session):
        session.live_disabled = "no store to read or the display generation is not the session's"
        return
    blocked = session.live_blocked
    if blocked is not None and blocked[0] not in keys and set(keys) <= blocked[1]:
        # The key the classifier refused is unchanged since and nothing new is outstanding: the outcome is the same, so
        # neither the store nor the classifier is read again.
        return
    session.live_blocked = None
    changes = session.outstanding_changes(peek, set(keys) | session.live_outstanding)
    session.live_outstanding = set(changes)
    if not changes:
        return
    plan, why = classify_changes(changes)          # the cheap plain-data check first
    if plan is None:
        blocker = _refused_key(changes, why)
        if blocker is not None:
            session.live_blocked = (blocker, frozenset(changes))
        logger.debug("[SETTINGS_SESSION] Edit not applied live serial=%s: %s", session.serial, why)
        return
    if _holds_presence_for_the_close(session, plan, changes):
        return
    live_plan = without_groups(plan, HELD_FOR_CLOSE_GROUPS)
    if live_plan is None:
        return                             # only what the close applies (after the unpark, or the sources' rebuild)
    if RENEWED_FAMILY_READ in plan.groups and live_plan.restyles_families:
        # A family leaf held for the renewal is already in the store, so a family restyle (which projects every target
        # from the store's snapshot) would carry it: a family whose guard admits only its chrome fields refuses it (the
        # session would then rebuild), another would take it in place. The batch waits for the close, whose renewal
        # carries both, as a pending presence change does; edits that restyle no family still apply.
        session.live_blocked = (renewed_family_read_key(changes) or sorted(changes)[0], frozenset(changes))
        logger.debug("[SETTINGS_SESSION] Edit held for the close serial=%s: a family leaf the renewal carries is "
                     "outstanding", session.serial)
        return
    if session.widget_theme_changes():
        return                             # the families would project the new theme: one coordinated close commit
    session.live_applies += 1              # counted before it runs: a drain that raises after it knows it ran
    reason = apply_live_appearance(manager, live_plan, lambda: None)      # the Visualizer stays parked
    if reason is not None:
        session.live_failed = session.live_disabled = reason
        logger.warning("[SETTINGS_SESSION] Edit not applied live serial=%s keys=%s: %s; per-edit apply stopped, the close "
                       "rebuilds", session.serial, sorted(changes)[:12], reason)
        return
    for key, (shown, current) in changes.items():
        session.presented[key] = presented_value(key, shown, current, HELD_FOR_CLOSE_GROUPS)
    session.live_outstanding = set(session.outstanding_changes(peek, changes))
    logger.debug("[SETTINGS_SESSION] Edit applied live serial=%s groups=%s held=%s", session.serial,
                 sorted(live_plan.groups), sorted(session.live_outstanding))
