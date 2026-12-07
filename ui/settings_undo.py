"""Undo / redo of the edits made in one Settings session: slider and visual-editor gestures, theme clicks, Arrange Apply.

One owner per Settings dialog (``SettingsUndo``) keeps a short history of user edits across every page: Ctrl+Z
undoes the most recent, Ctrl+Y / Ctrl+Shift+Z redoes it. Memory only, for this session: nothing persists and the
history ends with the dialog.

Controls record **user gestures only** (``record_edit``: a drag from press to release, a key step, a picked colour,
a terrain stroke, a camera gesture), never values set by loading, presets or an undo itself, so undo can apply the old
value the same way a user edit would (the page saves it, switches to Custom and so on as for any edit). Controls
outside a Settings dialog (Guided Setup and the like) record nothing. Text fields keep their own native Ctrl+Z while
focused.

A **store step** (``store_step``: a Settings or Widget theme click, an Arrange Apply) has no control to replay, so it is
captured from the store itself: while the click runs, the store's change observer hands over every key it writes and
that key's value before the first write; afterwards each key's stored value is read. Undo writes the "before" values
back (Redo the "after" values) through ``SettingsManager`` in one change set, so the session journal sees them as any
edit, then the dialog re-reads its controls (the reset/import reload edge, which also re-derives the active themes) and
the step's own owner follows (Arrange shows the store). Only keys whose value really changed are kept; a click that
changed nothing is no step. Writes of another thread during the click are not part of it.

A store step puts back whole child sections (``widgets.clock``, ``widget_theme.<child>``), so it is applied only while
the store still holds exactly what the step left there: every key must equal the step's "after" side for an Undo (its
"before" side for a Redo). Anything else wrote those keys since (a tab edit that is not a step, a Card Surface edit, a
Reset, an Import, a Revert, another thread), so the step is refused: nothing is written, the step is dropped (for a
Redo the whole redo history, which was built on it), and the refusal is logged once at info (the dialog has no
transient notice). While an Arrange draft is unapplied no store step runs at all (it would rewrite the layout under
the draft); the step stays and the refusal is logged. Pending coalesced tab saves are settled first (``settle``).

While Guided Setup is up no Undo or Redo runs at all, of either kind: it replaces the tabs (the edit would land on a
page the user cannot see) and writes only to its draft, which commits each recorded key whole at Finish, so a value an
Undo put back under it would be overwritten silently. The history stays and the refusal is logged once at info.
"""
from __future__ import annotations

import threading
import weakref
from collections import deque
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from core.logging.logger import get_logger

logger = get_logger(__name__)

SETTINGS_UNDO_DEPTH = 30
SETTINGS_UNDO_ATTR = "settings_undo"


@dataclass(frozen=True)
class _Edit:
    owner: QWidget
    before: Any
    after: Any
    apply: Callable[[Any], None]


@dataclass(frozen=True)
class _StoreStep:
    """A store step: store key -> value before the click (``before``) and after it (``after``); ``ABSENT``: no key."""
    owner: QWidget
    before: dict
    after: dict
    restored: Callable[[], None] | None


_STORE_STEP_HELD = "an unapplied Arrange draft is open"
_GUIDED_SETUP_HELD = "Guided Setup is open (its draft commits whole sections at Finish)"


def _weak_callable(function: Callable[[], None] | None) -> Callable[[], Callable[[], None] | None]:
    """A getter for ``function`` that does not keep a bound method's object alive (the dialog owns this owner)."""
    if function is None:
        return lambda: None
    if getattr(function, "__self__", None) is not None:
        return weakref.WeakMethod(function)
    return lambda: function


def _guided_setup_open(dialog) -> bool:
    """The dialog shows Guided Setup in place of its tabs (cleared as it ends, before its host is deleted)."""
    return getattr(dialog, "_guided_setup_panel", None) is not None


def _unapplied_arrange_draft(dialog) -> bool:
    from ui.onboarding.arrange import ArrangePage
    return any(_alive(page) and page.model is not None and page.model.pending
               for page in dialog.findChildren(ArrangePage))


def _alive(widget) -> bool:
    try:
        from shiboken6 import isValid
        return bool(isValid(widget))
    except Exception:
        return widget is not None


class SettingsUndo(QObject):
    """A Settings dialog's undo/redo of user edits (see the module doc)."""

    def __init__(self, dialog: QWidget, depth: int = SETTINGS_UNDO_DEPTH, *, settings=None,
                 reread: Callable[[], None] | None = None, settle: Callable[[], None] | None = None) -> None:
        super().__init__(dialog)
        self.settings = settings     # the dialog's SettingsManager: store steps are taken on it only
        # Held weakly (the dialog owns this object): the dialog's re-read of its controls after a store step is put
        # back, and its settle of pending coalesced tab saves before a store step is checked and written.
        self._reread = _weak_callable(reread)
        self._settle = _weak_callable(settle)
        self._undo: deque[_Edit] = deque(maxlen=depth)
        self._redo: deque[_Edit] = deque(maxlen=depth)
        self._applying = False
        self.generation = 0          # bumped by every undo/redo: a gesture it interrupts records nothing
        setattr(dialog, SETTINGS_UNDO_ATTR, self)
        self._shortcuts = []
        for sequence, action in ((QKeySequence.StandardKey.Undo, self.undo),
                                 (QKeySequence.StandardKey.Redo, self.redo),
                                 (QKeySequence("Ctrl+Shift+Z"), self.redo)):
            shortcut = QShortcut(QKeySequence(sequence), dialog)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(action)
            self._shortcuts.append(shortcut)

    @property
    def can_undo(self) -> bool:
        return any(_alive(edit.owner) for edit in self._undo)

    @property
    def can_redo(self) -> bool:
        return any(_alive(edit.owner) for edit in self._redo)

    def record(self, owner: QWidget, before, after, apply: Callable[[Any], None]) -> None:
        """A user edit on ``owner``: ``apply(state)`` puts ``before`` / ``after`` back as a user edit would."""
        if self._applying or before == after:
            return
        self._undo.append(_Edit(owner, before, after, apply))
        self._redo.clear()

    def record_store_step(self, owner: QWidget, before: dict, after: dict,
                          restored: Callable[[], None] | None = None) -> None:
        if self._applying or before == after:
            return
        self._undo.append(_StoreStep(owner, before, after, restored))
        self._redo.clear()

    def undo(self) -> bool:
        return self._step(self._undo, self._redo, "before")

    def redo(self) -> bool:
        return self._step(self._redo, self._undo, "after")

    @property
    def applying(self) -> bool:
        return self._applying

    def _write_store_step(self, step: _StoreStep, field: str) -> str:
        """Put ``step``'s ``field`` side back, only if every key still holds the other side; "" when written, else why
        not. The check and the write share one change set (the manager's and the store's lock)."""
        from core.settings.store_write_back import write_back_store_values
        from core.settings.stored_values import same_stored_value
        expected = step.after if field == "before" else step.before
        with self.settings.change_set():
            moved = sorted(key for key, value in expected.items()
                           if not same_stored_value(self.settings.peek_store_key(key), value))
            if moved:
                return "changed since: " + ", ".join(moved[:6]) + (" ..." if len(moved) > 6 else "")
            write_back_store_values(self.settings, getattr(step, field))
        return ""

    def clear(self) -> None:
        """Forget every step (Revert Changes: no step from before it may write over what it returned)."""
        self._undo.clear()
        self._redo.clear()
        self.generation += 1             # a gesture the revert interrupted records nothing either

    def _step(self, source: deque, target: deque, field: str) -> bool:
        if source and _guided_setup_open(self.parent()):
            logger.info("[SETTINGS_UNDO] %s refused: %s; the history is kept",
                        "Undo" if field == "before" else "Redo", _GUIDED_SETUP_HELD)
            return False
        while source:
            edit = source[-1]
            if not _alive(edit.owner):
                source.pop()             # its page was rebuilt or closed: that edit is gone
                continue
            store = isinstance(edit, _StoreStep)
            if store:
                settle = self._settle()
                if settle is not None:
                    settle()
                if _unapplied_arrange_draft(self.parent()):
                    logger.info("[SETTINGS_UNDO] %s refused: %s; the step is kept",
                                "Undo" if field == "before" else "Redo", _STORE_STEP_HELD)
                    return False
            source.pop()
            self._applying = True
            self.generation += 1
            try:
                if store:
                    refusal = self._write_store_step(edit, field)
                    if refusal:
                        if field == "after":
                            source.clear()           # every later redo was built on the refused one
                        logger.info("[SETTINGS_UNDO] %s refused, the settings it would restore were %s; the step is "
                                    "dropped", "Undo" if field == "before" else "Redo", refusal)
                        return False
                    reread = self._reread()
                    if reread is not None:
                        reread()
                    if edit.restored is not None:
                        edit.restored()
                else:
                    edit.apply(getattr(edit, field))
            finally:
                self._applying = False
            target.append(edit)
            return True
        return False


def settings_undo_for(widget) -> SettingsUndo | None:
    """The undo owner of the Settings dialog ``widget`` lives in, if any."""
    if widget is None or not _alive(widget):
        return None
    window = widget.window()
    return getattr(window, SETTINGS_UNDO_ATTR, None) if window is not None else None


def record_edit(widget, before, after, apply: Callable[[Any], None]) -> None:
    """Record a user edit made with ``widget`` (a no-op outside a Settings dialog)."""
    owner = settings_undo_for(widget)
    if owner is not None:
        owner.record(widget, before, after, apply)


@contextmanager
def store_step(widget, settings, *, restored: Callable[[], None] | None = None) -> Iterator[None]:
    """Make the store writes inside the block one undoable step of ``widget`` (see the module doc).

    ``restored`` runs after an Undo/Redo of the step wrote its values back and the dialog re-read them (the owner's own
    working state follows the store). Nothing is recorded outside a Settings dialog, for any ``settings`` that is not the
    dialog's manager (a Guided Setup draft), while an undo/redo runs, or when a written key came without its old value.
    """
    owner = settings_undo_for(widget)
    observe = getattr(settings, "observe_store_changes", None)
    if owner is None or owner.applying or settings is None or settings is not owner.settings or not callable(observe):
        yield
        return
    from core.settings.session_changes import STORE_RELOADED, UNREADABLE
    from core.settings.stored_values import same_stored_value
    thread = threading.get_ident()
    before: dict[str, Any] = {}
    blocked: list[str] = []

    def _observe(keys, previous=None) -> None:
        # Runs under the store lock on the writing thread: record only (no store calls, Qt or logging).
        if threading.get_ident() != thread:
            return
        for raw in keys:
            key = str(raw)
            if key == STORE_RELOADED or previous is None or key not in previous:
                blocked.append(key)
            elif key not in before:
                before[key] = previous[key]

    remove = observe(_observe)
    if remove is None:
        yield
        return
    try:
        yield
    finally:
        remove()
    if blocked or not before:
        return
    after = {key: settings.peek_store_key(key) for key in before}
    if any(value is UNREADABLE for value in after.values()):
        return
    changed = sorted(key for key in before if not same_stored_value(before[key], after[key]))
    if changed:
        owner.record_store_step(widget, {key: deepcopy(before[key]) for key in changed},
                                {key: deepcopy(after[key]) for key in changed}, restored)


_PRESSES = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.KeyPress)
_RELEASES = (QEvent.Type.MouseButtonRelease, QEvent.Type.KeyRelease)
_MODIFIER_KEYS = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta}


def gesture_event(widget, event, base_event: Callable[[QEvent], bool], state: Callable[[], Any],
                  apply: Callable[[Any], None]) -> bool:
    """A control's ``event()``: a mouse or key press opens a gesture (``state()`` before it); its release records
    the edit, if the state changed. Only user input opens gestures, so loading, presets and undo record nothing."""
    kind = event.type()
    keyed = kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease)
    if keyed and event.key() in _MODIFIER_KEYS:
        return base_event(event)
    if kind in _PRESSES and getattr(widget, "_undo_gesture", None) is None:
        owner = settings_undo_for(widget)
        widget._undo_gesture = (state(), owner.generation) if owner is not None else None
    handled = base_event(event)
    if kind in _RELEASES and not (keyed and event.isAutoRepeat()):
        gesture, widget._undo_gesture = getattr(widget, "_undo_gesture", None), None
        owner = settings_undo_for(widget) if gesture is not None else None
        if owner is not None and owner.generation == gesture[1]:
            owner.record(widget, gesture[0], state(), apply)
    return handled


__all__ = ["SETTINGS_UNDO_DEPTH", "SettingsUndo", "gesture_event", "record_edit", "settings_undo_for", "store_step"]
