"""How an app starts the music's process: outside any job, without a death signal, so that it outlives its starter, and with an
ear for its exit code. ``core/process/worker_lifetime.py`` is the opposite of this and is not used."""
from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject

from core.diagnostics.experiment_flags import APP_SOUNDS_FLAG, parse_experiment_flags
from core.logging.logger import get_logger
from core.music_link import words
from core.smp import SMP_FLAG

logger = get_logger(__name__)

WINDOWS = sys.platform == "win32"
_ENTRY = Path(__file__).resolve().parents[2] / "main_player.py"
#: What was said to the app counts for its music as well: what is logged, and where. And that nobody is to hear this run.
_HANDED_ON = ("--debug", "-d", "--verbose", "-v", "--lifecycle")


def command(product: str) -> list[str]:
    """The program and its arguments. From source it is the player's entry file, whichever app asks."""
    handed = [one for one in sys.argv[1:] if one in _HANDED_ON or one.startswith("--log-dir=")]
    if parse_experiment_flags(sys.argv).app_sounds is False:             # what the app has understood, and not the word it was given
        handed.append(f"{APP_SOUNDS_FLAG}=off")
    python = getattr(sys, "_base_executable", "") if WINDOWS else ""
    return [python or sys.executable, str(_ENTRY), SMP_FLAG, words.START_FLAG,
            f"{words.STARTER_FLAG}={product}", *handed]


class Started(QObject):
    """The process as its starter knows it. ``over(code)`` is told once, by the event loop and never in the middle of a call."""

    def __init__(self, call: list[str], over: Callable[[int], None], parent: QObject | None = None) -> None:
        """Raises ``OSError`` where the system starts nothing."""
        super().__init__(parent)
        self._over = over
        environment = dict(os.environ)
        if call[0] != sys.executable:
            # The interpreter itself and not the launcher of a virtual environment, which would be a process more and keep
            # it in a job of its own. This is how it still finds the environment; multiprocessing starts its workers so.
            environment["__PYVENV_LAUNCHER__"] = sys.executable
        nothing = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "env": environment}
        if WINDOWS:
            from PySide6.QtCore import QWinEventNotifier
            from shiboken6 import VoidPtr

            flags = subprocess.CREATE_NO_WINDOW
            try:
                self.process = subprocess.Popen(call, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **nothing)
            except PermissionError:                          # a job that nothing may leave. The process says so in its log
                self.process = subprocess.Popen(call, creationflags=flags, **nothing)
            self._notifier = QWinEventNotifier(VoidPtr(int(self.process._handle)), self)
        else:
            from PySide6.QtCore import QSocketNotifier

            self.process = subprocess.Popen(call, start_new_session=True, **nothing)
            self._pidfd = os.pidfd_open(self.process.pid)
            self._notifier = QSocketNotifier(self._pidfd, QSocketNotifier.Type.Read, self)
        self._notifier.activated.connect(lambda: self._ended())
        logger.info("[MUSIC_LINK] the music's process is started (pid %d)", self.process.pid)

    def _ended(self) -> None:
        self._notifier.setEnabled(False)
        code = self.process.wait()
        if not WINDOWS:
            os.close(self._pidfd)
        logger.info("[MUSIC_LINK] the process that was started has ended: %d", code)
        self._over(code)

    def forget(self) -> None:
        """This app goes, and the process may stay."""
        self._notifier.setEnabled(False)
        self.process.returncode = self.process.returncode or 0       # Python would warn of a process nobody waits for


def let_come_forward(state: dict[str, Any] | None, show: str) -> None:
    """Windows lets a program come to the front only if the one in front has allowed it: this app, whose user has just asked for
    that. The one the music's process will ask is the newest that can show it."""
    others = [one["process"] for one in (state or {}).get("windows", ()) if show in one["shows"] and one["process"] != os.getpid()]
    if WINDOWS and others:
        import ctypes

        ctypes.WinDLL("user32").AllowSetForegroundWindow(ctypes.c_uint32(others[-1]))


def end_process(pid: int) -> bool:
    """Ends the music's process because its user asked for that: it does not answer any more. Whether it is gone."""
    if not WINDOWS:
        import select
        import signal

        try:
            watched = os.pidfd_open(pid)
        except ProcessLookupError:
            return True
        try:
            signal.pidfd_send_signal(watched, signal.SIGKILL)
            return bool(select.select([watched], [], [], 1)[0])
        except OSError as exc:
            logger.warning("[MUSIC_LINK] the music's process cannot be ended: %s", exc)
            return False
        finally:
            os.close(watched)
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    for name in ("TerminateProcess", "CloseHandle"):
        getattr(kernel32, name).argtypes = (wintypes.HANDLE, wintypes.UINT)[:2 if name == "TerminateProcess" else 1]
    process = kernel32.OpenProcess(0x00100001, False, pid)           # SYNCHRONIZE | PROCESS_TERMINATE
    if not process:
        error = ctypes.get_last_error()
        if error != 87:                                              # there is no such process any more
            logger.warning("[MUSIC_LINK] the music's process cannot be ended: error %d", error)
        return error == 87
    try:
        kernel32.TerminateProcess(process, 1)
        return kernel32.WaitForSingleObject(process, 1000) == 0
    finally:
        kernel32.CloseHandle(process)
