"""One connection to the music's process, from its first word to its last. What is true only as long as it stands, lies here and
goes with it: what has come in, the numbers of the wishes, and which of them have no answer yet."""
from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QEventLoop, QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket

from core.logging.logger import get_logger
from core.music_link.frames import Nonsense, Reader, packed
from core.music_link.where import WINDOWS, pipe_name
from core.running_apps import pipe_answers

logger = get_logger(__name__)


class Connection(QObject):
    #: A message. An answer's ``n`` is the sender's own number for the wish, and ``None`` for one that is nobody's.
    said = Signal(object)
    #: It is over, and nothing is heard any more: why, where the other side spoke nonsense.
    lost = Signal(str)

    def __init__(self, socket: QLocalSocket, parent: QObject) -> None:
        super().__init__(parent)
        socket.setParent(self)
        self._socket, self._reader, self._last, self._over = socket, Reader(), 0, False
        self._open: dict[int, tuple[int | None, float | None]] = {}       # by number on the pipe: whose wish, and since when it waits
        socket.readyRead.connect(self._on_bytes)
        socket.disconnected.connect(self._on_disconnected)

    @classmethod
    def to_the_music(cls, parent: QObject) -> Connection | None:
        """Tried once. None: nobody is there."""
        try:
            name = pipe_name()
        except (OSError, RuntimeError) as exc:
            logger.warning("[MUSIC_LINK] the music cannot be looked for: %s", exc)
            return None
        if WINDOWS and not pipe_answers(name):
            return None
        socket = QLocalSocket()
        socket.connectToServer(name)
        if socket.state() != QLocalSocket.LocalSocketState.ConnectedState:
            return None
        return cls(socket, parent)

    def say(self, message: dict[str, Any]) -> None:
        if not self._over:
            self._socket.write(packed(message))

    def wish(self, wish: dict[str, Any], n: int | None = None, *, waits: bool = True) -> int:
        """It gets its number on the pipe here and nowhere else, for those only rise, in the order in which they are written.
        ``n``: the sender's own. ``waits``: its answer is the process's own and comes at once, so a late one means something."""
        self._last += 1
        self._open[self._last] = n, time.monotonic() if waits else None
        self.say({"say": "wish", **wish, "n": self._last})
        return self._last

    @property
    def unanswered(self) -> list[int]:
        return [n for n, _ in self._open.values() if n is not None]

    @property
    def waits_since(self) -> float | None:
        """When the oldest wish went whose answer should have come at once."""
        return min((since for _, since in self._open.values() if since is not None), default=None)

    def say_goodbye(self, seconds: float) -> bool:
        """"I close", and its answer is waited for. Whether it came. An event loop waits for it and not ``waitForReadyRead``: that
        one never returns when the other side dies meanwhile (Qt 6.12.1 on Windows, in ``consumePendingAndEmit``)."""
        loop, goodbye, heard = QEventLoop(), self.wish({"do": "close"}), []
        self._socket.disconnected.connect(loop.quit)

        def listen(message: dict[str, Any]) -> None:
            if message.get("on_pipe") == goodbye:
                heard.append(message)
                loop.quit()

        self.said.connect(listen)
        patience = QTimer(loop, singleShot=True)
        patience.timeout.connect(loop.quit)
        patience.start(round(seconds * 1000))
        if not self._over:
            loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        return bool(heard)

    def close(self) -> None:
        """This side has enough. ``lost`` is not told."""
        if not self._over:
            self._over = True
            self._socket.disconnected.disconnect(self._on_disconnected)
            self._socket.abort()
            self.deleteLater()

    def _on_disconnected(self) -> None:
        self._end("")

    def _end(self, why: str) -> None:
        if not self._over:
            self.close()
            self.lost.emit(why)

    def _on_bytes(self) -> None:
        try:
            for message in self._reader.feed(self._socket.readAll().data()):
                if message["say"] == "answer":
                    number = message.get("n")
                    message = {**message, "n": self._open.pop(number, (None, None))[0], "on_pipe": number}
                self.said.emit(message)
                if self._over:
                    return
                if message["say"] == "end":                   # what may come behind it is nobody's
                    return self._end("")
        except Nonsense as exc:
            logger.warning("[MUSIC_LINK] nonsense from the music's process: %s", exc)
            self._end(str(exc))


__all__ = ["Connection"]
