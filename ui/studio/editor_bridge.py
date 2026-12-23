"""What every Studio's QML shell talks to, whatever it edits.

``EditorBridge`` holds the parts of the QML-facing object that no edited thing changes: the retirement gate of its
slots, the edit history's header state, the values map, a drag's coalesced previews, the tabs, notices, questions, the
theme and the window chrome. ``ui.studio.controller.StudioBridge`` (Visualizers) and
``ui.studio.appearance.bridge.AppearanceBridge`` (appearance themes) add what they edit.

Slots are plain methods (no ``result=``): QML signal handlers connected to result slots crash PySide during Quick
layout in this project. A subclass's ``Property`` never names a signal of this class as its ``notify``: PySide crashes
when QML connects to it, so a subclass declares its own signal and relays (``headerChanged.connect(presetsChanged)``).
"""
from __future__ import annotations

import functools
from typing import Any, Callable, Mapping

from PySide6.QtCore import Property, QEventLoop, QObject, Signal, Slot
from PySide6.QtQml import QQmlPropertyMap

from core.logging.logger import get_logger

logger = get_logger(__name__)


class StudioValueMap(QQmlPropertyMap):
    """The inspector's displayed values, one QML property per property id.

    Each key notifies on its own, so a value that changes re-evaluates only the bindings that read that key: a
    drag of one slider never re-binds the whole inspector. Python reads it like a mapping."""

    def __init__(self, parent: QObject) -> None:
        import warnings
        with warnings.catch_warnings():
            # PySide binds only QQmlPropertyMap(QObject *parent), which Qt marks deprecated for subclasses.
            warnings.simplefilter("ignore", DeprecationWarning)
            super().__init__(parent)
        self._shown: dict[str, Any] = {}

    def __getitem__(self, key: str) -> Any:
        return self._shown[key]

    def __contains__(self, key: object) -> bool:
        return key in self._shown

    def get(self, key: str, default: Any = None) -> Any:
        return self._shown.get(key, default)

    def as_dict(self) -> dict[str, Any]:
        return dict(self._shown)

    def publish(self, values: Mapping[str, Any], *, only: frozenset[str] | None = None) -> int:
        """Show ``values`` (every key, or just ``only``); a key absent from ``values`` reads as undefined.
        Only keys whose value differs notify. Returns how many did."""
        keys = set(values) | set(self._shown) if only is None else only
        changed = 0
        for key in keys:
            if key in values:
                value = values[key]
                if key in self._shown and self._shown[key] == value:
                    continue
                self._shown[key] = value
                self.insert(key, value)
                changed += 1
            elif key in self._shown:
                del self._shown[key]
                self.clear(key)
                changed += 1
        return changed


def attached(method: Callable) -> Callable:
    """A QML entry point of a Studio bridge acts only while its bridge is the controller's: a retiring shell keeps its
    bridge until its engine is destroyed (R-200), and from retirement on nothing it calls may reach the session the
    controller holds then (the next mode's after a switch, a closed one after a close)."""

    @functools.wraps(method)
    def call(self, *args) -> None:
        if self._detached:
            logger.debug("[STUDIO] %s ignored: called on a retired shell's bridge", method.__name__)
            return None
        return method(self, *args)
    call.studio_attached = True
    return call


class EditorBridge(QObject):
    """The mode-neutral half of a Studio's bridge over ``controller`` (an ``EditorController`` with its session)."""

    headerChanged = Signal()
    workspaceChanged = Signal()
    messageChanged = Signal()
    questionChanged = Signal()
    themeChanged = Signal()
    closeRequested = Signal()

    def __init__(self, controller) -> None:
        super().__init__()
        self._c = controller
        # Set once, at the controller's retirement of this bridge's shell (``detach``): every slot is inert from then.
        self._detached = False
        self._values = StudioValueMap(self)
        # Previews a drag hands over between frames: (target id, endpoint) -> (kind, payload). The newest
        # replaces the older one; ``apply_pending_previews`` applies them once, at the next frame start.
        self._pending: dict[tuple[str, int], tuple[str, Any]] = {}
        self.previews_applied = 0
        self._message = ""
        self._message_action: tuple[str, Callable[[], Any] | None] = ("", None)
        self._message_until_edit = False
        self._waiting = False
        self._question: dict[str, Any] = {}
        self._answering: QEventLoop | None = None           # runs while a question waits for its answer
        self._answer = ("", "")
        self._theme: dict[str, str] = {}
        self.close_source = ""
        tabs = self.workspace_tabs()
        self._workspace = str(tabs[0]["id"]) if tabs else ""

    def detach(self) -> None:
        """The controller retired this bridge's shell. Its slots do nothing from now on; its properties still read
        (the retiring shell's bindings may re-evaluate until its engine is destroyed, and must never read null). A
        question nobody can answer any more ends unanswered."""
        self._detached = True
        if self._answering is not None:
            self._answering.quit()

    @property
    def detached(self) -> bool:
        return self._detached

    # ------------------------------------------------------------ header
    title = Property(str, lambda self: self.studio_title(), constant=True)
    dirty = Property(bool, lambda self: bool(self._c.session.dirty), notify=headerChanged)
    canUndo = Property(bool, lambda self: bool(self._c.session.undo_label), notify=headerChanged)
    canRedo = Property(bool, lambda self: bool(self._c.session.redo_label), notify=headerChanged)
    undoText = Property(str, lambda self: self._c.session.undo_label, notify=headerChanged)
    redoText = Property(str, lambda self: self._c.session.redo_label, notify=headerChanged)

    #: What Revert goes back to, and since when the edits are Modified.
    revertText = Property(str, lambda self: self.revert_text(), constant=True)
    modifiedText = Property(str, lambda self: self.modified_text(), constant=True)

    def revert_text(self) -> str:
        return "Revert: restore everything to the state the Studio opened with (undoable)"

    def modified_text(self) -> str:
        return "Modified since the Studio opened"

    def studio_title(self) -> str:
        """What this Studio calls itself (its help and its window)."""
        raise NotImplementedError

    # -------------------------------------------------------- tabs
    def workspace_tabs(self) -> list[dict]:
        """The shell's tabs: ``id``, ``title``, ``icon`` and ``help`` each. Read once more on every binding."""
        return []

    @property
    def workspace_id(self) -> str:
        """The shown tab, for Python (``workspace`` is QML's)."""
        return self._workspace

    def _on_workspace(self) -> None:
        """The tab changed (before ``workspaceChanged``): a subclass rebuilds what the tab shows."""

    workspaces = Property("QVariantList", lambda self: self.workspace_tabs(), constant=True)
    workspace = Property(str, lambda self: self._workspace, notify=workspaceChanged)

    @Slot(str)
    @attached
    def setWorkspace(self, workspace_id: str) -> None:
        if workspace_id == self._workspace or workspace_id not in {tab["id"] for tab in self.workspace_tabs()}:
            return
        self._workspace = workspace_id
        self._on_workspace()
        self.workspaceChanged.emit()

    # ---------------------------------------------------- coalesced drag previews
    values = Property(QObject, lambda self: self._values, constant=True)

    def _queue_preview(self, target_id: str, endpoint: int, kind: str, payload: Any) -> None:
        """A drag's newest value: kept until the next frame start, replacing any older one for the same target.
        However many moves arrive between two frames, one preview is applied per frame (latest wins)."""
        key = (str(target_id), int(endpoint))
        self._pending.pop(key, None)
        self._pending[key] = (kind, payload)
        self._c.request_preview_frame()

    @property
    def pending_previews(self) -> int:
        return len(self._pending)

    def _apply_preview(self, target_id: str, endpoint: int, kind: str, payload: Any) -> None:
        """Apply one held preview to the session (inside the guard)."""
        raise NotImplementedError

    def apply_pending_previews(self) -> None:
        """Frame start (and before anything that ends or replaces the gesture): apply the held previews."""
        while self._pending:
            (target_id, endpoint), (kind, payload) = next(iter(self._pending.items()))
            del self._pending[(target_id, endpoint)]
            self.previews_applied += 1
            self._guard(lambda: self._apply_preview(target_id, endpoint, kind, payload))

    def drop_pending_previews(self) -> None:
        self._pending.clear()

    # ------------------------------------------------------------ edits
    def _guard(self, action: Callable[[], Any]) -> None:
        try:
            action()
        except (ValueError, TypeError, KeyError) as exc:
            self._c.session.cancel_gesture()
            self.notify(f"Not applied: {exc}")

    def _finish_edit(self) -> None:
        self._c.session.end_gesture()

    @Slot()
    @attached
    def endEdit(self) -> None:
        self.apply_pending_previews()          # the release position is the committed one
        self._guard(self._finish_edit)

    @Slot()
    @attached
    def cancelEdit(self) -> None:
        self.drop_pending_previews()
        self._c.session.cancel_gesture()

    @Slot()
    @attached
    def undo(self) -> None:
        self.drop_pending_previews()
        self._guard(self._c.session.undo)

    @Slot()
    @attached
    def redo(self) -> None:
        self.drop_pending_previews()
        self._guard(self._c.session.redo)

    @Slot()
    @attached
    def revertAll(self) -> None:
        self._guard(self._c.session.revert_all)

    # ------------------------------------------------------------ close
    @Slot()
    @attached
    def requestClose(self) -> None:
        self.requestCloseFrom("close request")

    @Slot(str)
    @attached
    def requestCloseFrom(self, source: str) -> None:
        """A close asked for by the shell; ``source`` names the path (the Close button, Esc) for the log."""
        self.close_source = str(source) or "close request"
        self.closeRequested.emit()

    # ---------------------------------------------------------- notices/theme
    message = Property(str, lambda self: self._message, notify=messageChanged)
    # "" : the notice has no action
    messageAction = Property(str, lambda self: self._message_action[0], notify=messageChanged)

    def notify(self, text: str, action: str = "", callback: Callable[[], Any] | None = None, *,
               until_edit: bool = False) -> None:
        """Show a notice; with ``action`` the notice offers one button that runs ``callback`` (e.g. Retry).
        ``until_edit``: it says how the edits stand (Saved), so the next edit takes it away (``edited``)."""
        self._message = str(text)
        self._message_until_edit = until_edit
        self._message_action = (str(action), callback) if action and callback is not None else ("", None)
        self.messageChanged.emit()

    @Slot()
    @attached
    def runMessageAction(self) -> None:
        _label, callback = self._message_action
        self.notify("")
        if callback is not None:
            callback()

    @Slot()
    @attached
    def dismissMessage(self) -> None:
        self.notify("")

    def edited(self) -> None:
        """The edits are not what they were: a notice about them is out of date."""
        if self._message_until_edit:
            self.notify("")

    # ------------------------------------------------------------ questions (``qml/StudioQuestion.qml``)
    #: The Studio waits for an answer or a file dialog: it is dimmed and takes nothing else.
    waiting = Property(bool, lambda self: self._waiting, notify=questionChanged)
    #: What it asks now, for the shell; {} for nothing.
    question = Property("QVariantMap", lambda self: self._question, notify=questionChanged)

    def set_waiting(self, on: bool) -> None:
        self._waiting = on
        if not on:
            self._question = {}
        self.questionChanged.emit()

    def ask(self, title: str, text: str, *, buttons: tuple[tuple[str, ...], ...] = (("OK", "ok", "main"),), kind: str = "",
            entry: str | None = None, longest: int = 60) -> tuple[str, str]:
        """Ask over the Studio and wait: the value of the button that was chosen ("" when the question was put away or
        the Studio ended) and what was typed. While ``waiting``; the question stays up until that ends or the next one.

        ``buttons``: (label, value) each, and how it looks: ``main`` is filled and answers Return, ``apart`` stands on the
        other side, plain, for what cannot be taken back. ``entry``: the text a field starts with. ``text`` is styled
        text. An event loop runs until the answer, as in a modal dialog, so anything may have happened when it comes."""
        if self._detached:
            return "", ""
        self._question = {"title": title, "text": text, "kind": kind, "hasEntry": entry is not None, "entry": entry or "",
                          "longest": longest,
                          "buttons": [{"label": label, "value": value, "look": look[0] if look else ""}
                                      for label, value, *look in buttons]}
        self._answer = ("", entry or "")
        self._answering = QEventLoop()
        self.questionChanged.emit()
        try:
            self._answering.exec()
        finally:
            self._answering = None
        return self._answer

    @Slot(str, str)
    @attached
    def answer(self, value: str, typed: str) -> None:
        if self._answering is not None:
            self._answer = (value, typed)
            self._answering.quit()

    theme = Property("QVariantMap", lambda self: self._theme, notify=themeChanged)

    def set_theme(self, theme: Mapping[str, str]) -> None:
        self._theme = dict(theme)
        self.themeChanged.emit()

    # ------------------------------------------------------------ window chrome
    # The shell's custom title bar and edges act on the window through the surface (a hidden surface ignores them).
    windowStateChanged = Signal()

    def _surface_call(self, name: str, *args) -> Any:
        method = getattr(self._c.surface, name, None)
        return method(*args) if callable(method) else None

    windowMaximized = Property(bool, lambda self: bool(getattr(self._c.surface, "maximized", False)),
                               notify=windowStateChanged)

    @Slot()
    @attached
    def startWindowMove(self) -> None:
        self._surface_call("start_move")
        self.windowStateChanged.emit()          # a drag from maximised restores first

    @Slot(int)
    @attached
    def startWindowResize(self, edges: int) -> None:
        self._surface_call("start_resize", int(edges))

    @Slot()
    @attached
    def toggleMaximize(self) -> None:
        self._surface_call("toggle_maximize")
        self.windowStateChanged.emit()

    @Slot()
    @attached
    def minimizeWindow(self) -> None:
        self._surface_call("minimize")


__all__ = ["EditorBridge", "StudioValueMap", "attached"]
