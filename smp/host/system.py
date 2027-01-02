"""What the system tells the music's process, and what the process asks of it. The session ends, an installer wants the program
closed: save and go. The PC goes to sleep: pause, and waking starts nothing. While music plays the PC stays awake, its
displays not (``Docs/Future_Work/ShittyMusicPlayer/Hosts.md``, 8.7).

Windows says it to a top-level window that is never shown. On Linux logind says it on the system's bus, heard by a helper
thread, because our D-Bus package blocks while it waits; the session's end is the ordinary signal to end.
"""
from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QSocketNotifier

from core.logging.logger import get_logger

logger = get_logger(__name__)


class _Windows:
    _CLOSE, _END_SESSION, _POWER = 0x0010, 0x0016, 0x0218
    _SUSPENDS = 0x0004
    _CONTINUOUS, _SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __init__(self, ends: Callable[[], None], sleeps: Callable[[], None]) -> None:
        import ctypes

        from core.windows.message_window import HiddenTopLevelWindow

        self._ends, self._sleeps = ends, sleeps
        self._awake = ctypes.WinDLL("kernel32").SetThreadExecutionState
        self._awake.argtypes, self._awake.restype = (ctypes.c_uint32,), ctypes.c_uint32
        self._window = HiddenTopLevelWindow("SRPSS_Music", self._heard, label="[MUSIC]")
        if not self._window.open():
            logger.warning("[MUSIC] no window for the system's messages: a sign-out, sleep and an update are not heard")

    def _heard(self, message: int, wparam: int, _lparam: int) -> int | None:
        if message == self._CLOSE or message == self._END_SESSION and wparam:
            self._ends()                                      # all of it before this returns: Windows may end us right after
            return 0
        if message == self._POWER and wparam == self._SUSPENDS:
            self._sleeps()
            return 1
        return None

    def keep_awake(self, on: bool) -> None:
        self._awake(self._CONTINUOUS | (self._SYSTEM_REQUIRED if on else 0))

    def close(self) -> None:
        self.keep_awake(False)
        self._window.close()


class _Linux:
    def __init__(self, ends: Callable[[], None], sleeps: Callable[[], None]) -> None:
        import signal
        import socket

        self._ends, self._sleeps = ends, sleeps
        self._told, tell = socket.socketpair()
        self._tell = tell
        for end in (self._told, tell):
            end.setblocking(False)
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(number, lambda *_heard: None)       # Python's own handler only has to be there
        signal.set_wakeup_fd(tell.fileno())                   # and this one wakes the event loop
        self._notifier = QSocketNotifier(self._told.fileno(), QSocketNotifier.Type.Read)
        self._notifier.activated.connect(self._heard)
        self._over = False
        self._bus = None
        self._inhibitor: int | None = None
        self._asker = ThreadPoolExecutor(1, "music asks logind")
        self._listener = threading.Thread(target=self._listen, name="music hears logind", daemon=True)
        self._listener.start()

    def _heard(self) -> None:
        said = self._told.recv(64)
        if b"\0" in said:
            self._sleeps()
        if said.strip(b"\0"):
            self._ends()

    @staticmethod
    def _logind(method: str = "", signature: str = "", *body: str):
        from jeepney import DBusAddress, new_method_call

        address = DBusAddress("/org/freedesktop/login1", "org.freedesktop.login1", "org.freedesktop.login1.Manager")
        return new_method_call(address, method, signature, body)

    def _listen(self) -> None:
        try:
            from jeepney import MatchRule, message_bus, new_method_call
            from jeepney.io.blocking import open_dbus_connection

            said = {"type": "signal", "interface": "org.freedesktop.login1.Manager", "member": "PrepareForSleep",
                    "path": "/org/freedesktop/login1"}
            # The bus is told whose word counts. What comes then names its sender by a number, so this side does not ask again.
            asked, rule = MatchRule(sender="org.freedesktop.login1", **said), MatchRule(**said)
            with open_dbus_connection(bus="SYSTEM") as self._bus:
                self._bus.send_and_get_reply(new_method_call(message_bus, "AddMatch", "s", (asked.serialise(),)), timeout=5)
                with self._bus.filter(rule) as told:
                    while not self._over:
                        self._bus.recv_messages()
                        while told:
                            if told.popleft().body[0]:
                                self._tell.send(b"\0")
        except Exception as exc:
            if not self._over:
                logger.info("[MUSIC] logind does not say when the PC goes to sleep: %s", exc)

    def keep_awake(self, on: bool) -> None:
        """The PC does not go to sleep by itself. Somebody who sends it to sleep is not refused, as on Windows. The lock is an
        open file that logind gives, asked for on the helper: the answer may take."""
        self._asker.submit(self._inhibit, on)

    def _inhibit(self, on: bool) -> None:
        held, self._inhibitor = self._inhibitor, None
        if held is not None:
            os.close(held)
        if not on:
            return
        try:
            from jeepney.io.blocking import open_dbus_connection

            with open_dbus_connection(bus="SYSTEM", enable_fds=True) as bus:
                asked = self._logind("Inhibit", "ssss", "idle", "SRPSS", "Music plays", "block")
                self._inhibitor = bus.send_and_get_reply(asked, timeout=1).body[0].to_raw_fd()
        except Exception as exc:
            logger.info("[MUSIC] logind does not keep the PC awake: %s", exc)

    def close(self) -> None:
        import signal
        import socket

        self._over = True
        self.keep_awake(False)
        signal.set_wakeup_fd(-1)
        self._notifier.setEnabled(False)
        if self._bus is not None:
            try:
                self._bus.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._listener.join(2)
        self._asker.shutdown(wait=True)
        self._told.close()
        self._tell.close()


#: ``System(ends, sleeps)``: what is to be done when the session ends, all of it before the call returns, and when the PC sleeps.
System = _Windows if sys.platform == "win32" else _Linux


def outlives_its_starter() -> tuple[bool, str]:
    """Whether the system lets this process live when its starter is gone, and how that was seen. A program may have put the
    starter into a job that nothing leaves, and Windows does not always say so when it refuses the way out."""
    if sys.platform != "win32":
        return True, "no death signal was asked for"
    import ctypes
    from ctypes import wintypes

    from core.process.worker_lifetime import job_ends_with_its_owner

    inside = wintypes.BOOL()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.IsProcessInJob.argtypes = (wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL))
    if not kernel32.IsProcessInJob(kernel32.GetCurrentProcess(), None, ctypes.byref(inside)):
        return False, f"Windows does not say whether it is in a job ({ctypes.get_last_error()})"
    if not inside:
        return True, "it is in no job"
    ends = job_ends_with_its_owner()
    return not ends, "it is in a job that ends it with its owner" if ends else "the job it is in leaves it alone"
