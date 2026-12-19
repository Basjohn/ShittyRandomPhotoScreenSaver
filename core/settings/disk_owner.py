"""The settings package's one owner of file reads and writes once a process runs (Settings_Architecture_For_Growth.md,
proposal 8: no disk on the GUI thread).

Settings writes are the ordered writer's (``core.settings.persistence``); everything else goes through the thread here,
in order:

* the preset catalogue's folder checks and the reloads they find (``visualizer_presets.check_presets_on_disk``);
* the explicit file actions behind dialogs (Save To Preset, Save Preset As, import and export of settings snapshots
  and preset folders, the Settings close's durability wait): :func:`run_file_action`.

A file action asked from the GUI thread runs here while the GUI thread waits in a local event loop that keeps
painting, timers and queued notices going but holds user input back (no second click while the first save runs): the
UI is told when the action completes and continues exactly as before, with its result or its exception, so the
dialog code shows errors as it always did. From any other thread an action runs where it is asked (already off the
GUI thread). The startup load stays synchronous: it runs before any window shows.
"""
from __future__ import annotations

import functools
import queue
import threading
import time
from typing import Any, Callable, TypeVar

from core.logging.logger import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class SettingsDiskOwner:
    """One daemon thread running jobs in order; it starts with the first job and waits on its queue between them."""

    def __init__(self) -> None:
        self._jobs: "queue.SimpleQueue" = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def submit(self, job: Callable[[], Any]) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="SRPSSSettingsDisk", daemon=True)
                self._thread.start()
        self._jobs.put(job)

    def on_owner_thread(self) -> bool:
        return self._thread is not None and threading.current_thread() is self._thread

    def wait_idle(self, timeout: float = 30.0) -> bool:
        """Every job submitted so far has run (tests and tools; the GUI waits only through ``run_file_action``)."""
        if self.on_owner_thread():
            return True
        done = threading.Event()
        self.submit(done.set)
        return done.wait(timeout)

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                job()
            except Exception:
                logger.exception("[SETTINGS_DISK] Settings disk job failed")


DISK_OWNER = SettingsDiskOwner()


def _gui_thread_application():
    """The running Qt application when the caller is its thread, else None."""
    if threading.current_thread() is not threading.main_thread():
        return None
    try:
        from PySide6.QtCore import QCoreApplication, QThread
    except Exception:
        return None
    app = QCoreApplication.instance()
    if app is None or app.thread() != QThread.currentThread():
        return None
    return app


#: After this long a file action still running is reported: a log line and the notice the UI registered.
SLOW_ACTION_S = 10.0
_slow_notice: Callable[[str], Callable[[], None] | None] | None = None


def set_slow_file_action_notice(notice: Callable[[str], Callable[[], None] | None] | None) -> None:
    """The UI's notice for a file action still running after ``SLOW_ACTION_S`` (a stalled share, an antivirus scan):
    ``notice(message)`` shows it and may return a callable that takes it down when the action completes."""
    global _slow_notice
    _slow_notice = notice


def _input_holder():
    """An event filter for the wait, installed on every top-level window (where the window system delivers input and
    closes before a window hands them to its widgets): user input is dropped (a click or key during a save does
    nothing, as behind a busy cursor); a window's close (Alt+F4, the title bar, the taskbar) is refused and
    remembered, and run once the action completed. Only live windows are watched (an application-wide Python filter
    met objects being torn down)."""
    from PySide6.QtCore import QEvent, QObject

    held_types = {QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride, QEvent.Type.Shortcut,
                  QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
                  QEvent.Type.Wheel, QEvent.Type.ContextMenu, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate,
                  QEvent.Type.TouchEnd, QEvent.Type.TabletPress, QEvent.Type.TabletRelease}

    class _HoldInput(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.windows: list = []
            self.closes: list = []

        def watch(self) -> None:
            from PySide6.QtGui import QGuiApplication
            for window in QGuiApplication.topLevelWindows():
                window.installEventFilter(self)
                self.windows.append(window)

        def release(self) -> None:
            for window in self.windows:
                try:
                    window.removeEventFilter(self)
                except RuntimeError:            # closed and deleted during the wait
                    pass

        def eventFilter(self, watched, event):  # noqa: N802 (Qt)
            kind = event.type()
            if kind in held_types:
                return True
            if kind == QEvent.Type.Close:
                event.ignore()
                if not any(held is watched for held in self.closes):
                    self.closes.append(watched)
                return True
            return False

    return _HoldInput()


def _close_window(window) -> None:
    try:
        window.close()
    except RuntimeError:                        # gone meanwhile
        pass


def run_file_action(action: Callable[[], T]) -> T:
    """Run ``action`` (an explicit file action: a save, an import, an export) on the settings disk owner and return
    its result, or raise its exception, to the caller.

    On the GUI thread the caller waits in a local event loop, quit by the owner's completion notice. The loop paints
    and runs timers and queued calls (a queued settings change applies; the action touches files only, never the
    store), but holds user input (dropped) and window closes (run once the action completed): see
    ``_input_holder``. An action still running after ``SLOW_ACTION_S`` is logged and shown with the UI's notice
    (``set_slow_file_action_notice``) instead of holding input silently. After the application quit a nested loop
    returns at once, so the wait falls back to sleeping on the completion in short steps. Elsewhere (a worker, the
    owner itself, a process with no Qt application) the action runs in place.

    Never call a file action (or a ``@file_action`` function) from a timer or animation callback: a local event loop
    inside an animation tick stops every later animation of the process (Settings' close flush inside the close fade,
    19 Dec). Only a user's explicit request (a button, a menu, a dialog's answer) runs one; Qt gives no cheap way to
    tell a tick from those, so this is the caller's rule, not an assert."""
    if DISK_OWNER.on_owner_thread() or _gui_thread_application() is None:
        return action()
    from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal

    class _Completion(QObject):
        done = Signal()

    completion = _Completion()
    loop = QEventLoop()
    completion.done.connect(loop.quit, Qt.ConnectionType.QueuedConnection)
    finished = threading.Event()
    box: dict[str, Any] = {}

    def job() -> None:
        try:
            box["value"] = action()
        except BaseException as exc:                    # handed back to the caller, raised there
            box["error"] = exc
        finally:
            finished.set()
            try:
                completion.done.emit()
            except RuntimeError:
                pass

    holder = _input_holder()
    holder.watch()
    dismiss: list = []

    def slow() -> None:
        if finished.is_set() or dismiss:
            return
        logger.warning("[SETTINGS_DISK] A file action has run for %.0f s; the disk is not answering", SLOW_ACTION_S)
        notice = _slow_notice
        dismiss.append(None)
        if notice is not None:
            try:
                dismiss[0] = notice("Still working with the disk: it is not answering. "
                                    "This finishes on its own once it does.")
            except Exception:
                logger.exception("[SETTINGS_DISK] The slow file action notice failed")

    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(slow)
    watchdog.start(int(SLOW_ACTION_S * 1000))
    started = time.monotonic()
    try:
        DISK_OWNER.submit(job)
        while not finished.is_set():
            loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            if not finished.is_set():
                # The loop returned without the completion (the application quit, so a nested loop returns at once):
                # wait on the completion itself, in short steps, and still report a stall.
                finished.wait(0.01)
                if time.monotonic() - started >= SLOW_ACTION_S:
                    slow()
    finally:
        watchdog.stop()
        holder.release()
        if dismiss and dismiss[0] is not None:
            try:
                dismiss[0]()
            except Exception:
                logger.debug("[SETTINGS_DISK] The slow file action notice did not close", exc_info=True)
        for window in holder.closes:                    # a close asked during the wait runs once the caller is done
            QTimer.singleShot(0, lambda window=window: _close_window(window))
    if "error" in box:
        raise box["error"]
    return box["value"]


def file_action(func: Callable[..., T]) -> Callable[..., T]:
    """``func`` always runs as a file action (:func:`run_file_action`): on the owner when asked from the GUI thread."""
    @functools.wraps(func)
    def run(*args: Any, **kwargs: Any) -> T:
        return run_file_action(lambda: func(*args, **kwargs))
    return run


def wait_for_settings_disk_owner(timeout: float = 30.0) -> bool:
    """Every settings disk job submitted so far has run (tests and tools only)."""
    return DISK_OWNER.wait_idle(timeout)
