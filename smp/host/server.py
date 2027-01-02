"""The process's end of the pipe: who is connected, what is said to them, and nothing of what it means (``process.py``).

Nobody who does not read holds up the others: of the state only the newest waits for a window, and a window with 4 MB unread is
let go. Whoever speaks nonsense is let go as well, with one line in the log.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from core.logging.logger import get_logger
from core.music_link import words
from core.music_link.frames import Nonsense, Reader, packed
from core.product import product_named

logger = get_logger(__name__)

UNREAD_MOST = 4 << 20
#: So many news are kept for a window that comes back.
NEWS_KEPT = 64


class Window:
    """One connection, and who is behind it."""

    def __init__(self, socket: QLocalSocket) -> None:
        self.socket, self.reader = socket, Reader()
        self.product, self.process = "", 0
        self.said_hello = False
        self.is_app = False              # a window of the Dashboard or the player: the music lives as long as one is there
        self.full = False                # it speaks the full language
        self.shows: tuple[str, ...] = ()
        self.shows_player = 0            # since when, by order; 0: not
        self.closes = False              # it has said "I close"
        self.last = 0                    # the number of its last wish
        self.behind = False              # it has not been told the newest state

    def __str__(self) -> str:
        return f"{self.product or 'a caller'} ({self.process})"


class Pipe(QObject):
    """``state()`` gives the newest one. ``came`` and ``gone`` hear of a window, ``wished`` of each wish that can be looked at;
    it answers by ``answer``, at once or later. ``answered(window, n, answer)``: what a window says to an ``ask``."""

    def __init__(self, *, hello: dict[str, Any], state: Callable[[], dict[str, Any]], came: Callable[[Window], None],
                 gone: Callable[[Window], None], wished: Callable[[Window, dict[str, Any]], None],
                 answered: Callable[[Window, dict[str, Any]], None]) -> None:
        super().__init__()
        self.windows: dict[QLocalSocket, Window] = {}
        self._hello, self._state = hello, state
        self._came, self._gone, self._wished, self._answered = came, gone, wished, answered
        self._news: deque[dict[str, Any]] = deque(maxlen=NEWS_KEPT)
        self._news_number = 0
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_callers)

    def listen(self, name: str) -> str | None:
        """Why it cannot; None: it does. Whoever has the lock may clear away what a dead one left under this name."""
        QLocalServer.removeServer(name)
        return None if self._server.listen(name) else self._server.errorString()

    def stop_listening(self) -> None:
        self._server.close()

    def known(self) -> list[Window]:
        return [window for window in self.windows.values() if window.said_hello]

    # said -------------------------------------------------------------------------------------------------------------------
    def say(self, window: Window, message: dict[str, Any]) -> None:
        if window.socket not in self.windows:
            return
        window.socket.write(packed(message))
        if window.socket.bytesToWrite() > UNREAD_MOST:
            logger.warning("[MUSIC] %s does not read: its connection is closed", window)
            self.let_go(window)

    def answer(self, window: Window, n: int, reason: str | None = None, **more: Any) -> None:
        self.say(window, {"say": "answer", "n": n, "done": reason is None, "reason": reason or "", **more})

    def tell_state(self) -> None:
        for window in self.known():
            window.behind = True
            self._catch_up(window)

    def _catch_up(self, window: Window) -> None:
        if window.behind and not window.socket.bytesToWrite():
            window.behind = False
            state = self._state()
            self.say(window, state if window.full else words.basic_state(state))

    def tell_news(self, what: str, **more: Any) -> None:
        self._news_number += 1
        news = {"say": "news", "number": self._news_number, "what": what, **more}
        self._news.append(news)
        for window in self.known():
            self.say(window, news)

    def let_go(self, window: Window) -> None:
        window.socket.abort()
        self._forget(window.socket)

    # heard ------------------------------------------------------------------------------------------------------------------
    def _on_callers(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            window = self.windows[socket] = Window(socket)
            socket.readyRead.connect(lambda window=window: self._read(window))
            socket.bytesWritten.connect(lambda _bytes, window=window: self._catch_up(window))
            socket.disconnected.connect(lambda socket=socket: self._forget(socket))
            self.say(window, {**self._hello, "news": self._news_number})
            self._read(window)
            if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                self._forget(socket)

    def _read(self, window: Window) -> None:
        if window.socket not in self.windows:
            return
        try:
            for message in window.reader.feed(window.socket.readAll().data()):
                self._take(window, message)
                if window.socket not in self.windows:
                    return
        except Nonsense as exc:
            logger.warning("[MUSIC] nonsense from %s, its connection is closed: %s", window, exc)
            self.let_go(window)

    def _take(self, window: Window, message: dict[str, Any]) -> None:
        if not window.said_hello:
            if not words.is_hello(message):
                raise Nonsense("it did not say hello")
            self._meet(window, message)
        elif message["say"] == "wish":
            if type(message.get("n")) is not int or message["n"] <= window.last:
                raise Nonsense(f"a wish with the number {message.get('n')!r} behind {window.last}")
            window.last = message["n"]
            refused = words.refusal(message, basic=not window.full)
            self.answer(window, message["n"], refused) if refused else self._wished(window, message)
        elif message["say"] == "answer" and type(message.get("n")) is int:
            self._answered(window, message)
        # Anything else is a word of a later version: it means nothing here.

    def _meet(self, window: Window, hello: dict[str, Any]) -> None:
        window.said_hello, window.product, window.process = True, hello["product"], hello["process"]
        product = product_named(window.product)
        window.is_app = product is not None and product.starts_the_music
        window.full = window.is_app and hello["full"] == words.FULL
        if window.is_app:
            window.shows = tuple(one for one in words.SHOWS if one in hello.get("shows", ()))
        logger.info("[MUSIC] %s is here, version %s, language %d", window, hello["version"], hello["full"])
        heard = hello.get("heard")
        if isinstance(heard, list) and len(heard) == 2 and heard[0] == self._hello["run"] and type(heard[1]) is int:
            for news in self._news:
                if news["number"] > heard[1]:
                    self.say(window, news)
        self._came(window)
        window.behind = True
        self._catch_up(window)

    def _forget(self, socket: QLocalSocket) -> None:
        window = self.windows.pop(socket, None)
        if window is None:
            return
        socket.deleteLater()
        if window.said_hello:
            logger.info("[MUSIC] %s is gone%s", window, "" if window.closes else " without a word")
            self._gone(window)
