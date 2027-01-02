"""The Theme Studio's side of its preview process: starts it, says what to draw, takes its frames, ends it.

One process for one open Studio (``preview_host``). It lives in a private temporary folder (its profile, its artwork,
its per-user directories) that goes when it does; only its compiled shaders are kept, in the profile's cache, so the
next opening is quick. It never outlives this process (``worker_lifetime.WorkerTree``).

A theme is sent when the one before it has been answered, so a drag sends as many as the preview can draw and always
ends on the newest. Nothing here runs at rest: every step follows a message, a request or the process's own signals.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
from multiprocessing import shared_memory
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Final

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from core.logging.logger import get_logger
from core.process.messages import Nonsense, Reader, packed
from core.shader_preparation import running
from ui.studio.appearance.preview_protocol import Finding, FrameNotice, Search, ViewRequest
from ui.studio.appearance.preview_views import REST

logger = get_logger(__name__)

ROOT: Final = Path(__file__).resolve().parents[3]
#: A frozen build has no ``python -m``: the executable is its own preview process behind this flag (``main.main``).
PREVIEW_HOST_FLAG: Final = "--theme-preview-host"
#: A preview's folder is called this, its Studio's process and a random part.
_FOLDER_PREFIX: Final = "srpss_theme_preview_"
#: How long a preview process told to quit may take before it is ended (it saves its compiled shaders as it goes).
QUIT_BOUND_MS: Final = 4000
#: Links whose process is still ending; the reference that keeps its QProcess alive until ``finished``.
_ENDING: set["PreviewLink"] = set()


def host_command(start_file: Path) -> tuple[str, list[str]]:
    import sys

    from ui.studio.waveform_recorded_inputs import frozen_build

    if frozen_build():
        return sys.executable, [PREVIEW_HOST_FLAG, str(start_file)]
    return sys.executable, ["-m", "ui.studio.appearance.preview_host", str(start_file)]


def _clear_left_behind() -> None:
    """Remove the folders of Studios whose process was killed: it is in the folder's name, and nobody else would."""
    import psutil

    for folder in Path(tempfile.gettempdir()).glob(f"{_FOLDER_PREFIX}*"):
        owner = folder.name.removeprefix(_FOLDER_PREFIX).partition("_")[0]
        if owner.isdecimal() and not psutil.pid_exists(int(owner)):
            shutil.rmtree(folder, ignore_errors=True)


def end_all() -> None:
    """The application quits: the processes still ending are ended now."""
    for link in tuple(_ENDING):
        link.kill(at_quit=True)


@dataclass(frozen=True, slots=True)
class PreviewFrame:
    """One picture of the stage and what it is a picture of."""

    image: QImage
    request: ViewRequest
    revision: int
    settled: bool


@dataclass(frozen=True, slots=True)
class PreviewFinding:
    """What a search found: ``labels[y, x]`` is 0, or n for ``parts[n - 1]`` (a map), or 1 where the parts asked for are.
    ``page`` is "" and ``labels`` None when no page shows them."""

    view: str
    page: str
    state: str
    labels: Any
    parts: tuple[str, ...]


class PreviewLink(QObject):
    """The preview process of one Studio."""

    #: The process is up and takes requests.
    ready = Signal()
    #: A ``PreviewFrame``.
    frame = Signal(object)
    #: A ``PreviewFinding``: the answer to ``search``.
    found = Signal(object)
    #: The process lives but could not draw what it was asked for (its words).
    refused = Signal(str)
    #: The process did not start, ended or broke off (why). Nothing more comes from this link.
    lost = Signal(str)

    def __init__(self, *, pipeline_cache: Path, themes: Path, backend: str) -> None:
        super().__init__()
        self._pipeline_cache = Path(pipeline_cache)
        self._themes = Path(themes)
        self._backend = str(backend)
        self._folder: tempfile.TemporaryDirectory | None = None
        self._memory: shared_memory.SharedMemory | None = None
        self._memory_attached = False
        self._socket: QLocalSocket | None = None
        self._reader = Reader()
        self._is_ready = False
        self._closed = self._starting = False
        self._serial = 0
        self._requests: dict[int, ViewRequest] = {}         # asked and not yet answered by it or a later one
        self._wanted: ViewRequest | None = None
        self._theme: Callable[[], dict[str, Any]] | None = None     # makes the newest document, not sent yet
        self._sent_revision = self._answered_revision = 0
        self._search: Search | None = None                  # asked and not yet answered
        self._searches = 0
        self._last_words: list[str] = []
        from core.process.worker_lifetime import WorkerTree

        self._tree = WorkerTree()
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)
        self._process = QProcess(self)
        self._process.setWorkingDirectory(str(ROOT))
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._on_output)
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_process_error)
        self._quit_bound = QTimer(self)
        self._quit_bound.setSingleShot(True)
        self._quit_bound.setInterval(QUIT_BOUND_MS)
        self._quit_bound.timeout.connect(self._on_quit_bound)

    # start --------------------------------------------------------------------------------------------------------------
    def start(self) -> None:
        """Start the process; raises when it cannot be (nothing is left behind then, and ``lost`` says nothing)."""
        _clear_left_behind()
        self._folder = tempfile.TemporaryDirectory(prefix=f"{_FOLDER_PREFIX}{os.getpid()}_")
        folder = Path(self._folder.name)
        for name in ("profile", "art", "user"):
            (folder / name).mkdir()
        self._pipeline_cache.mkdir(parents=True, exist_ok=True)
        name = folder.name
        if not self._server.listen(name):
            raise RuntimeError(f"the preview's local socket did not open: {self._server.errorString()}")
        start_file = folder / "start.json"
        start_file.write_text(json.dumps({
            "server": self._server.fullServerName(), "backend": self._backend, "profile": str(folder / "profile"),
            "art": str(folder / "art"), "themes": str(self._themes), "pipeline_cache": str(self._pipeline_cache),
        }), encoding="utf-8")
        environment = QProcessEnvironment.systemEnvironment()
        for variable in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
            environment.insert(variable, str(folder / "user"))
        self._process.setProcessEnvironment(environment)
        running.tell(self, True, running.A_THEME_PREVIEW)   # whoever compiles ahead stops: they share a program's name
        self._starting = True                               # a process that cannot be started says so in here
        self._process.start(*host_command(start_file))
        self._starting = False
        if self._closed:
            raise RuntimeError(f"the preview process did not start: {self._process.errorString()}")
        pid = int(self._process.processId() or 0)
        if pid:
            self._tree.adopt(pid)
        logger.info("[THEME_STUDIO] preview process %d started", pid)

    # what the Studio asks ------------------------------------------------------------------------------------------------
    def open_view(self, *, view: str, page: str, width: int, height: int, dpr: float, backdrop: str, state: str = REST
                  ) -> None:
        """The stage shows this from now on (the newest call wins)."""
        if self._closed:
            return
        self._serial += 1
        self._wanted = ViewRequest(self._serial, view, page, int(width), int(height), float(dpr), backdrop, state)
        self._send_view()

    def set_theme(self, payload: Callable[[], dict[str, Any]]) -> None:
        """The stage is drawn with another theme from now on. ``payload`` makes its document when the preview is ready
        for it, so of a drag's many values only those that are drawn are ever built."""
        self._theme = payload
        self._send_theme()

    def search(self, parts: tuple[str, ...] = ()) -> None:
        """Find out where ``parts`` are in the picture on the stage, or without any whose every pixel is. ``found`` answers
        the newest search, about the newest view and theme."""
        self._searches += 1
        self._search = Search(self._searches, tuple(parts))
        self._send_search()

    def stop_searching(self) -> None:
        if self._search is not None:
            self._search = None
            if self._is_ready and not self._closed:
                self._say({"say": "rest"})

    def _send_search(self) -> None:
        if self._search is not None and self._is_ready and not self._closed:
            self._say(self._search.to_message())

    def _send_view(self) -> None:
        request = self._wanted
        if request is None or not self._is_ready:
            return
        self._provide_memory(request.width * request.height * 4)
        self._requests[request.serial] = request
        self._say(request.to_message())
        self._wanted = None

    def _send_theme(self) -> None:
        if self._theme is None or not self._is_ready or self._answered_revision < self._sent_revision:
            return
        payload, self._theme = self._theme, None
        self._sent_revision += 1
        self._say({"say": "theme", "revision": self._sent_revision, "theme": payload()})

    def _provide_memory(self, size: int) -> None:
        """The block the frames lie in: the largest screen's, so a resize never makes another."""
        if self._memory is not None and self._memory.size >= size:
            return
        for screen in QGuiApplication.screens():
            ratio = screen.devicePixelRatio()
            size = max(size, round(screen.size().width() * ratio) * round(screen.size().height() * ratio) * 4)
        self._release_memory()
        self._memory = shared_memory.SharedMemory(create=True, size=size, track=False)
        self._memory_attached = False
        self._say({"say": "memory", "name": self._memory.name, "size": size})

    def _release_memory(self) -> None:
        memory, self._memory = self._memory, None
        if memory is not None:
            memory.close()
            if not self._memory_attached:
                memory.unlink()

    def _say(self, message: dict[str, Any]) -> None:
        if self._socket is not None:
            self._socket.write(packed(message))

    # what the preview says --------------------------------------------------------------------------------------------------
    def _on_connection(self) -> None:
        socket = self._server.nextPendingConnection()
        if self._socket is not None or self._closed:
            socket.deleteLater()
            return
        self._server.close()                                # one process, one connection
        self._socket = socket
        socket.readyRead.connect(self._on_ready_read)
        socket.disconnected.connect(self._on_disconnected)
        self._on_ready_read()

    def _on_ready_read(self) -> None:
        if self._socket is None or self._closed:
            return
        try:
            for message in self._reader.feed(bytes(self._socket.readAll())):
                self._take(message)
        except Nonsense as error:
            self._break_off(f"the preview said something it never says: {error}")

    def _take(self, message: dict[str, Any]) -> None:
        said = message["say"]
        if said == "ready":
            self._is_ready = True
            self.ready.emit()
            self._send_theme()
            self._send_view()
            self._send_search()
        elif said == "found":
            self._take_finding(Finding.from_message(message))
        elif said == "frame":
            self._take_frame(FrameNotice.from_message(message))
        elif said == "failed":
            self._answered(self._sent_revision)
            self.refused.emit(str(message.get("reason") or "the preview failed"))
        else:
            raise Nonsense(f"it said {said!r}")

    def _answered(self, revision: int) -> None:
        self._answered_revision = max(self._answered_revision, revision)
        self._send_theme()

    def _take_frame(self, notice: FrameNotice) -> None:
        memory = self._memory
        if memory is None or notice.size > memory.size:
            raise Nonsense(f"a frame of {notice.size} bytes has no block")
        if not self._memory_attached:
            self._memory_attached = True
            memory.unlink()                                 # both ends hold it: its name can go (POSIX; else nothing)
        # Copied out before the block is given back; the picture then belongs to whoever shows it.
        image = QImage(memory.buf, notice.width, notice.height, notice.width * 4,
                       QImage.Format.Format_RGBA8888_Premultiplied).copy()
        request = self._requests.get(notice.serial)
        for serial in [serial for serial in self._requests if serial < notice.serial]:
            del self._requests[serial]
        self._say({"say": "taken"})
        self._answered(notice.revision)
        if request is not None:
            self.frame.emit(PreviewFrame(image, request, notice.revision, notice.settled))

    def _take_finding(self, finding: Finding) -> None:
        import numpy as np

        memory = self._memory
        if memory is None or finding.size > memory.size:
            raise Nonsense(f"an answer of {finding.size} bytes has no block")
        labels = None
        if finding.size:
            labels = np.frombuffer(memory.buf, np.uint8, finding.size).reshape(finding.height, finding.width).copy()
        self._say({"say": "taken"})
        if self._search is None or finding.ticket != self._search.ticket:
            return
        if finding.serial != self._serial or finding.revision != self._sent_revision or self._theme is not None:
            self._send_search()                             # about a picture that is gone: once more, about this one
            return
        self._search = None
        self.found.emit(PreviewFinding(finding.view, finding.page, finding.state, labels, finding.parts))

    # the end ----------------------------------------------------------------------------------------------------------------
    def _on_output(self) -> None:
        for line in bytes(self._process.readAllStandardOutput()).decode("utf-8", "replace").splitlines():
            if line.strip():
                self._last_words = [*self._last_words[-4:], line.strip()]
                logger.info("[THEME_STUDIO] preview: %s", line.rstrip())

    def _on_disconnected(self) -> None:
        if not self._closed and self._process.state() == QProcess.ProcessState.NotRunning:
            self._break_off(self._how_it_ended())

    def _on_process_error(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._forget()
            self._break_off(f"the preview process did not start: {self._process.errorString()}")

    def _on_finished(self, _code: int, _status) -> None:
        self._on_output()
        self._forget()
        if not self._closed:
            self._break_off(self._how_it_ended())

    def _how_it_ended(self) -> str:
        words = f": {self._last_words[-1]}" if self._last_words else ""
        return f"the preview process ended (code {self._process.exitCode()}){words}"

    def _break_off(self, reason: str) -> None:
        if self._closed:
            return
        self.close()
        if not self._starting:
            self.lost.emit(reason)

    def close(self) -> None:
        """No more frames; the process is asked to go and ended if it does not."""
        if self._closed:
            return
        self._closed = True
        self._theme = self._wanted = self._search = None
        self._requests.clear()
        self._server.close()
        if self._process.state() == QProcess.ProcessState.NotRunning:
            self._forget()
            return
        _ENDING.add(self)
        self._say({"say": "quit"})
        if self._socket is None:
            self.kill()                                     # it never connected: there is no one to ask
        else:
            self._quit_bound.start()

    def _on_quit_bound(self) -> None:
        logger.warning("[THEME_STUDIO] the preview process did not go when asked: it is ended")
        self.kill()

    def kill(self, *, at_quit: bool = False) -> None:
        """End the process now. ``at_quit``: no event loop will report its end, so that is waited for here (a killed
        process is gone within milliseconds) and its folder goes with it."""
        self._closed = True
        self._tree.terminate()
        if self._process.state() == QProcess.ProcessState.NotRunning:
            return
        _ENDING.add(self)
        self._process.kill()
        if at_quit:
            self._process.waitForFinished(1000)             # ``_on_finished`` runs inside it

    def _forget(self) -> None:
        """The process is gone: so are its block, its folder and the hold on this object."""
        running.tell(self, False, running.A_THEME_PREVIEW)
        self._quit_bound.stop()
        self._tree.close()
        self._release_memory()
        folder, self._folder = self._folder, None
        if folder is not None:
            try:
                folder.cleanup()
            except OSError as error:
                logger.warning("[THEME_STUDIO] the preview's folder stays behind: %s", error)
        QTimer.singleShot(0, lambda link=self: _ENDING.discard(link))      # never from inside its own signal

    @property
    def running(self) -> bool:
        return self._process.state() != QProcess.ProcessState.NotRunning

    @property
    def pid(self) -> int:
        return int(self._process.processId() or 0)


__all__ = ["PREVIEW_HOST_FLAG", "PreviewFrame", "PreviewLink", "end_all", "host_command"]
