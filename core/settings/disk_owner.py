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


def run_file_action(action: Callable[[], T]) -> T:
    """Run ``action`` (an explicit file action: a save, an import, an export) on the settings disk owner and return
    its result, or raise its exception, to the caller.

    On the GUI thread the caller waits in a local event loop that excludes user input, quit by the owner's completion
    notice; elsewhere (a worker, the owner itself, a process with no Qt application) the action runs in place."""
    if DISK_OWNER.on_owner_thread() or _gui_thread_application() is None:
        return action()
    from PySide6.QtCore import QEventLoop, QObject, Qt, Signal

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

    DISK_OWNER.submit(job)
    while not finished.is_set():
        loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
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
