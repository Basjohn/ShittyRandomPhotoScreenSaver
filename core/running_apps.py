"""Which of our apps run right now: the Screensaver, the Dashboard, the player. Told, never asked for.

Each app that shows something listens under a name of its own that says what it is and which process, connects once, at
its start, to every one already there, and keeps the connection open. **An open connection means "is running".** The
system closes it when a process ends, crashes or is killed, so the others hear of it at once: no timer, no polling, no
file that outlives a crash.

* It carries one line, who is calling, and takes no commands. Nothing is trusted but that the app runs. An app's role is
  its product's name (``core.product``). The process that holds the player's music is no product and says ``Music``
  (``core.music_link.words.ROLE``).
* Only the same user can connect, and only apps with the same data folder see each other (the name holds a digest of
  it): a test, a tool on a copied profile and another user's app are strangers to the ones on the screen.
* Two apps starting at the same moment may connect both ways. An app counts while any connection to it stands.
* Windows' pipes reach across desktops, so a saver on the secure desktop and a Dashboard on the user's see each other.
* If any of it fails, the others are merely unknown and each app does what it did before.

The application kernel owns the one instance (``engine.application_kernel``), beside the display power authority. What
an app does with the answer is its own matter: the Dashboard pauses while a Screensaver runs
(``engine.pause_owner.PAUSE_SAVER``).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import sys
from typing import Final

from PySide6.QtCore import QObject, QStandardPaths, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from core.logging.logger import get_logger

logger = get_logger(__name__)

_PREFIX: Final = "SRPSS-runs"
_WINDOWS_PIPES: Final = "//./pipe/"
_ROLE: Final = re.compile(r"[A-Za-z]{1,32}")
_HELLO: Final = re.compile(rb"([A-Za-z]{1,32}) (\d{1,10})\n")
_HELLO_MOST: Final = 64


def shared_realm() -> str:
    """What our apps of one user have in common: a digest of the data folder they share."""
    from core.settings.storage_paths import resolve_app_data_dir

    folder = os.path.normcase(str(resolve_app_data_dir()))
    return hashlib.sha256(folder.encode("utf-8", "surrogatepass")).hexdigest()[:16]


class RunningApps(QObject):
    """This app's own sign and what it knows of the others. GUI thread."""

    #: An app came or went: its role.
    changed = Signal(str)

    def __init__(self, role: str, *, realm: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        if not _ROLE.fullmatch(role):
            raise ValueError(f"an app's role is a plain word, not {role!r}")
        self.role = role
        self._realm = realm
        self._server: QLocalServer | None = None
        self._folder: Path | None = None                    # Linux: where the sockets are files
        self._connections: dict[QLocalSocket, tuple[str, int] | None] = {}   # None: has not said who it is yet

    # what is known -----------------------------------------------------------------------------------------------------
    def is_running(self, role: str) -> bool:
        """Whether another app of that role runs."""
        return any(who is not None and who[0] == role for who in self._connections.values())

    # its life ----------------------------------------------------------------------------------------------------------
    def start(self) -> bool:
        """Say that this app runs and find those that do. Whether it could be said."""
        if self._server is not None:
            return True
        try:
            start = f"{_PREFIX}.{self._realm or shared_realm()}."
            if sys.platform != "win32":
                self._folder = socket_folder()
            server = QLocalServer(self)
            server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
            server.newConnection.connect(self._on_callers)
            own = f"{start}{self.role}.{os.getpid()}.{id(self):x}"
            if not server.listen(self._address(own)):
                logger.warning("[RUNNING_APPS] cannot say that this app runs: %s", server.errorString())
                server.deleteLater()
                return False
            self._server = server
            for name in self._names():                      # after listening: of two starting together one finds the other
                if name.startswith(start) and name != own:
                    self._call(name, name[len(start):])
        except Exception:
            logger.exception("[RUNNING_APPS] could not start; the other apps stay unknown")
            counted = {who[0] for who in self._connections.values() if who}
            self.close()
            for role in sorted(counted):                    # told as here a moment ago: a pause of theirs ends
                self.changed.emit(role)
            return False
        logger.info("[RUNNING_APPS] %s runs; already here: %s", self.role,
                    ", ".join(sorted({who[0] for who in self._connections.values() if who})) or "none")
        return True

    def close(self) -> None:
        """This app is gone for the others. Tells nobody here anything (idempotent)."""
        server, self._server = self._server, None
        connections, self._connections = self._connections, {}
        for socket in connections:
            socket.disconnected.disconnect(self._on_gone)
            socket.abort()
            socket.deleteLater()
        if server is not None:
            server.close()
            server.deleteLater()

    # the others --------------------------------------------------------------------------------------------------------
    def _names(self) -> list[str]:
        return os.listdir(_WINDOWS_PIPES if self._folder is None else self._folder)

    def _address(self, name: str) -> str:
        return name if self._folder is None else str(self._folder / name)

    def _call(self, name: str, who: str) -> None:
        role, _, rest = who.partition(".")
        pid = rest.partition(".")[0]
        if not _ROLE.fullmatch(role) or not pid.isdecimal():
            return
        if self._folder is None and not pipe_answers(name):
            return
        socket = QLocalSocket(self)
        socket.connectToServer(self._address(name))
        if socket.state() != QLocalSocket.LocalSocketState.ConnectedState:     # answered at once, or nobody is there
            if self._folder is not None and socket.error() == QLocalSocket.LocalSocketError.ConnectionRefusedError:
                QLocalServer.removeServer(self._address(name))      # the file a killed app left behind
            socket.deleteLater()
            return
        socket.write(f"{self.role} {os.getpid()}\n".encode("ascii"))
        self._keep(socket, (role, int(pid)))

    def _on_callers(self) -> None:
        while self._server is not None and (socket := self._server.nextPendingConnection()) is not None:
            socket.setReadBufferSize(_HELLO_MOST)
            socket.readyRead.connect(self._on_hello)
            self._keep(socket, None)
            self._read_hello(socket)

    def _keep(self, socket: QLocalSocket, who: tuple[str, int] | None) -> None:
        self._connections[socket] = who
        socket.disconnected.connect(self._on_gone)
        if who is not None:
            self._tell(who, came=True)
        if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            self._forget(socket)

    def _on_hello(self) -> None:
        self._read_hello(self.sender())

    def _read_hello(self, socket: QLocalSocket) -> None:
        if socket not in self._connections or not socket.canReadLine() and socket.bytesAvailable() < _HELLO_MOST:
            return
        hello = _HELLO.fullmatch(socket.readAll().data())
        if hello is None or self._connections[socket] is not None:      # not one of ours: they say one line, once
            logger.warning("[RUNNING_APPS] a caller that is not one of our apps; not counted")
            self._forget(socket)
            socket.abort()
            return
        who = (hello[1].decode("ascii"), int(hello[2]))
        self._connections[socket] = who
        self._tell(who, came=True)

    def _on_gone(self) -> None:
        self._forget(self.sender())

    def _forget(self, socket: QLocalSocket) -> None:
        if socket not in self._connections:
            return
        who = self._connections.pop(socket)
        socket.deleteLater()
        if who is not None:
            self._tell(who, came=False)

    def _tell(self, who: tuple[str, int], *, came: bool) -> None:
        """One word for each app that came or went, however many connections it has."""
        if sum(other == who for other in self._connections.values()) == (1 if came else 0):
            logger.info("[RUNNING_APPS] %s %s (pid %d)", who[0], "is here" if came else "is gone", who[1])
            self.changed.emit(who[0])


def pipe_answers(name: str) -> bool:
    """Windows: whether a caller would be let in at once. Of an app that hung through some fifty starts every place at
    its pipe is taken, and Qt then waits five seconds for one, on the GUI thread."""
    import ctypes

    return bool(ctypes.windll.kernel32.WaitNamedPipeW(ctypes.c_wchar_p(f"\\\\.\\pipe\\{name}"), 1))      # milliseconds


def socket_folder() -> Path:
    """Linux: the user's own runtime folder, readable by nobody else, cleared at log-out."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
    if not base:
        raise RuntimeError("this session has no runtime folder")
    folder = Path(base) / "srpss"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


__all__ = ["RunningApps", "pipe_answers", "shared_realm", "socket_folder"]
