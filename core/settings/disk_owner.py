"""The settings package's one owner of file reads and writes once a process runs (Settings_Architecture_For_Growth.md,
proposal 8: no disk on the GUI thread).

Settings writes are the ordered writer's (``core.settings.persistence``); everything else goes through the thread here,
in order:

* the preset catalogue's folder checks and the reloads they find (``visualizer_presets.check_presets_on_disk``);
* the explicit file actions behind dialogs (Save To Preset, Save Preset As, import and export of settings snapshots
  and preset folders): :func:`run_file_action`.

A file action asked from the GUI thread runs here while the GUI thread waits in a local event loop that keeps
painting, timers and queued notices going behind an invisible application-modal guard (Qt drops input to every other
window: no second click while the first save runs): the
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


class _ModalGuard:
    """Qt's own modality for the wait: an application-modal window that is never seen (fully transparent, passing
    input through, a tool window, one pixel). While it is shown Qt blocks input to every other window, including
    windows created during the wait, and refuses a blocked window's close (Alt+F4, the title bar, the taskbar)
    itself: nothing is queued for later, replayed or re-run. Without a GUI application (no windows) it does nothing."""

    def __init__(self) -> None:
        self._window = None
        try:
            from PySide6.QtGui import QGuiApplication, QWindow
            from PySide6.QtCore import Qt
        except Exception:
            return
        if not isinstance(QGuiApplication.instance(), QGuiApplication):
            return
        window = QWindow()
        window.setFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                        | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        window.setOpacity(0.0)
        window.setModality(Qt.WindowModality.ApplicationModal)
        window.resize(1, 1)
        self._window = window

    def show(self) -> None:
        if self._window is not None:
            self._window.show()

    def close(self) -> None:
        if self._window is not None:
            self._window.hide()
            self._window.destroy()
            self._window = None


def run_file_action(action: Callable[[], T]) -> T:
    """Run ``action`` (an explicit file action: a save, an import, an export) on the settings disk owner and return
    its result, or raise its exception, to the caller.

    On the GUI thread the caller waits in a local event loop, quit by the owner's completion notice, behind an
    invisible application-modal guard (``_ModalGuard``): the loop paints and runs timers and queued calls (a queued
    settings change applies; the action touches files only, never the store), while Qt's modality drops input to
    every other window, windows opened during the wait included, and refuses their closes. An action still running
    after ``SLOW_ACTION_S`` is logged and shown with the UI's notice (``set_slow_file_action_notice``) instead of
    holding input silently. After the application quit a nested loop returns at once, so the wait falls back to
    sleeping on the completion in short steps. Elsewhere (a worker, the owner itself, a process with no Qt
    application) the action runs in place.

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

    guard = _ModalGuard()
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(slow)
    started = time.monotonic()
    try:
        guard.show()
        watchdog.start(int(SLOW_ACTION_S * 1000))
        DISK_OWNER.submit(job)
        while not finished.is_set():
            loop.exec()
            if not finished.is_set():
                # The loop returned without the completion (the application quit, so a nested loop returns at once):
                # wait on the completion itself, in short steps, and still report a stall.
                finished.wait(0.01)
                if time.monotonic() - started >= SLOW_ACTION_S:
                    slow()
    finally:
        watchdog.stop()
        guard.close()
        if dismiss and dismiss[0] is not None:
            try:
                dismiss[0]()
            except Exception:
                logger.debug("[SETTINGS_DISK] The slow file action notice did not close", exc_info=True)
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
