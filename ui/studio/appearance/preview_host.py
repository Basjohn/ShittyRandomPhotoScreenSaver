"""The Theme Studio's preview process: the product's own surfaces drawn with the draft theme, one frame at a time.

``python -m ui.studio.appearance.preview_host <start file>`` from source, the executable itself behind
``PREVIEW_HOST_FLAG`` in a frozen build (``main.py``); ``preview_link.PreviewLink`` starts it and says what to draw
(``preview_protocol``). It has an application of its own because a theme is active for a whole process, and per-user
folders of its own (the Studio points them at a private directory), so nothing it opens can read or change the user's
settings, credentials or caches. It never shows a window.

It works only when told to: a request or a theme is drawn, then drawn again until nothing in it moves (a fade, an
image still decoding), and then it waits; the first time that happens it makes the other surface ready. A frame is written only after the Studio took the one before; a theme that
arrives meanwhile replaces one not drawn yet.
"""
from __future__ import annotations

from dataclasses import replace
import json
import logging
from multiprocessing import shared_memory
from pathlib import Path
import sys
import time
from typing import Any, Final, Mapping

ROOT: Final = Path(__file__).resolve().parents[3]
#: How long after a change its frames are drawn again: at least (an animation may start late), and at most.
SETTLE_LEAST_S: Final = 0.45
SETTLE_MOST_S: Final = 4.0
SETTLE_STEP_MS: Final = 33

logger = logging.getLogger("ui.studio.appearance.preview_host")


def sample_settings(folder: str) -> dict[str, Any]:
    """What the preview's own profile holds: its sources, so that nothing asks for some and the Sources page has a list.
    Nothing is fetched from them (``preview_settings._PreviewDialog``)."""
    return {"sources.folders": [folder],
            "sources.rss_feeds": ["https://example.com/wallpapers.rss", "https://example.org/photographs/feed"]}


def _build_host(start: Mapping[str, Any]) -> Any:
    from PySide6.QtCore import QObject, QTimer
    from PySide6.QtNetwork import QLocalSocket

    from core.process.messages import Reader, packed
    from ui.studio.appearance.preview_protocol import Finding, FrameNotice, Search, ViewRequest
    from ui.studio.appearance.preview_views import DISPLAY, REST, VIEWS, preview_view

    class PreviewHost(QObject):
        """The process's one owner: the socket, the surfaces built so far and what is on the stage."""

        def __init__(self) -> None:
            super().__init__()
            self._surfaces: dict[str, Any] = {}
            self._drawn_theme: dict[str, int] = {}          # surface -> the revision it is drawn with
            self._settings: Any = None
            self._theme: Any = None                         # the newest document, read when it is drawn
            self._revision = 0
            self._request: ViewRequest | None = None
            self._memory: shared_memory.SharedMemory | None = None
            self._waiting = False                           # a frame lies in the block, not taken yet
            self._due = False                               # something changed since the last drawn frame
            self._changed_at = 0.0
            self._planned = False
            self._last: bytes | None = None
            self._last_key: tuple[int, int] | None = None
            self._reader = Reader()
            self._next = QTimer(self)
            self._next.setSingleShot(True)
            self._next.timeout.connect(self._draw)
            # What the Studio wants to know of the settled picture, its work so far (``preview_search``: a picture a turn),
            # and the answer until the block is free.
            self._search: Search | None = None
            self._work: Any = None
            self._answer: tuple[Finding, bytes] | None = None
            self._search_turn = QTimer(self)
            self._search_turn.setSingleShot(True)
            self._search_turn.setInterval(0)
            self._search_turn.timeout.connect(self._search_on)
            # The surface not asked for yet, made in steps once the asked one stands still: opening it is then quick.
            self._ahead: list[tuple[Any, Any]] = []
            self._ahead_turn = QTimer(self)
            self._ahead_turn.setSingleShot(True)
            self._ahead_turn.setInterval(0)
            self._ahead_turn.timeout.connect(self._work_ahead)
            self._socket = QLocalSocket(self)
            self._socket.readyRead.connect(self._on_ready_read)
            self._socket.disconnected.connect(self._on_disconnected)
            self._socket.connectToServer(str(start["server"]))
            if not self._socket.waitForConnected(5000):
                raise RuntimeError(f"no Theme Studio at {start['server']}: {self._socket.errorString()}")

        # what the Studio says ------------------------------------------------------------------------------------------
        def _on_ready_read(self) -> None:
            for message in self._reader.feed(bytes(self._socket.readAll())):
                self._take(message)

        def _take(self, message: Mapping[str, Any]) -> None:
            said = message["say"]
            if said == "memory":
                self._release_memory()
                self._memory = shared_memory.SharedMemory(name=str(message["name"]), track=False)
            elif said == "view":
                self._request = ViewRequest.from_message(message)
                self._change()
            elif said == "theme":
                self._theme, self._revision = message["theme"], int(message["revision"])
                self._change()
            elif said == "search":
                self._drop_search()
                self._search = Search.from_message(message)
                self._schedule()
            elif said == "rest":
                self._drop_search()
                self._schedule()
            elif said == "taken":
                self._waiting = False
                self._schedule()
            elif said == "quit":
                self._quit()
            else:
                raise RuntimeError(f"the Theme Studio said {said!r}")

        def _change(self) -> None:
            self._leave_work()                              # it looked at another picture: it starts again on this one
            self._due = True
            self._changed_at = time.monotonic()
            self._schedule()

        def _schedule(self) -> None:
            if self._waiting or self._request is None or self._theme is None or self._memory is None:
                return
            if self._due:
                self._next.start(0)
            elif not self._settled():
                self._next.start(SETTLE_STEP_MS)
            elif self._answer is not None:
                self._give_answer()
            elif self._search is not None:
                self._search_turn.start()
            elif self._ahead:
                self._ahead_turn.start()

        def _on_disconnected(self) -> None:
            self._quit()

        def _quit(self) -> None:
            from PySide6.QtWidgets import QApplication

            self._next.stop()
            self._ahead_turn.stop()
            self._drop_search()
            self._request = None
            for surface in self._surfaces.values():
                try:
                    surface.close()
                except Exception:
                    logger.exception("a preview surface did not close")
            self._surfaces.clear()
            self._release_memory()
            QApplication.quit()

        def _release_memory(self) -> None:
            memory, self._memory = self._memory, None
            if memory is not None:
                memory.close()

        # drawing -------------------------------------------------------------------------------------------------------
        def _surface(self, request: ViewRequest) -> tuple[Any, bool]:
            """What draws ``request``, in the newest theme and with its page open; whether it had to open it."""
            owner = preview_view(request.view).owner
            surface = self._built(owner)
            self._style(owner)
            return surface, surface.show_page(request)

        def _style(self, owner: str) -> None:
            from ui.appearance_theme import appearance_from_payload

            if self._drawn_theme.get(owner) != self._revision:
                self._surfaces[owner].apply_theme(appearance_from_payload(self._theme))
                self._drawn_theme[owner] = self._revision

        def _built(self, owner: str) -> Any:
            surface = self._surfaces.get(owner)
            if surface is None:
                began = time.perf_counter()
                if self._settings is None:
                    from core.settings.settings_manager import SettingsManager

                    self._settings = SettingsManager(application="theme-preview", storage_base_dir=Path(start["profile"]))
                    self._settings.set_many(sample_settings(str(start["profile"])))
                if owner == DISPLAY:
                    from ui.studio.appearance.preview_display import DisplayPreview

                    surface = DisplayPreview(self._settings, Path(start["art"]))
                else:
                    from ui.studio.appearance.preview_settings import SettingsPreview

                    surface = SettingsPreview(self._settings, start["themes"])
                self._surfaces[owner] = surface
                logger.info("%s surface built in %.0f ms", owner, (time.perf_counter() - began) * 1000.0)
            return surface

        # searching -----------------------------------------------------------------------------------------------------
        def _drop_search(self) -> None:
            self._search = None
            self._leave_work()

        def _leave_work(self) -> None:
            self._search_turn.stop()
            self._answer = None
            work, self._work = self._work, None
            if work is not None:
                work.close()

        def _draw_values(self, request: ViewRequest, values: Mapping[str, Any]) -> Any:
            """The pixels of ``request`` with ``values`` in place of the draft's (``preview_search.Draw``)."""
            import numpy as np

            from ui.studio.appearance.draft import draft_theme

            owner = preview_view(request.view).owner
            surface = self._built(owner)
            slow = surface.apply_theme(draft_theme(values))
            self._drawn_theme[owner] = -1                   # the next frame of it is drawn with the draft again
            slow |= surface.show_page(request) and surface.COMES_IN_SLOWLY
            yield

            def drawn() -> Any:
                image = surface.frame(request)
                return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4).copy()

            pixels, since = drawn(), time.monotonic()
            while slow and (waited := time.monotonic() - since) < SETTLE_MOST_S:
                yield
                before, pixels = pixels, drawn()
                if waited >= SETTLE_LEAST_S and not surface.unsettled() and np.array_equal(before, pixels):
                    break
            return pixels

        def _start_search(self, search: Search) -> Any:
            from ui.appearance_theme import appearance_from_payload
            from ui.studio.appearance.draft import draft_values, split_key
            from ui.studio.appearance.parts import PARTS, state_of
            from ui.studio.appearance.preview_search import find_parts, map_parts

            request, values = self._request, draft_values(appearance_from_payload(self._theme))
            shown = preview_view(request.view)
            if not search.parts:
                return map_parts(self._draw_values, request, values, shown.scope)
            scope = PARTS[search.parts[0]].scope
            # The picture on the stage first, then every page in the state the parts are of, the likeliest first.
            states = dict.fromkeys(state_of(key) for key in search.parts)
            roles = [split_key(key)[1] for key in search.parts]
            others = [replace(request, view=view.view_id, page=page.page_id, state=state if state in view.states else REST)
                      for state in states for view in sorted(VIEWS, key=lambda view: view is not shown)
                      if view.scope == scope
                      for page in sorted(view.pages, key=lambda page: (-max(map(page.suits, roles)),
                                                                       page.page_id != request.page))]
            requests = dict.fromkeys([request, *others] if shown.scope == scope else others)
            return find_parts(self._draw_values, tuple(requests), values, search.parts, on_stage=request)

        def _search_on(self) -> None:
            search, request = self._search, self._request
            if search is None or self._due or not self._settled():
                return                                      # the settled frame of what came between starts it again
            try:
                if self._work is None:
                    self._work = self._start_search(search)
                next(self._work)
            except StopIteration as done:
                first, second = done.value
                if search.parts:                            # (request, mask)
                    found, labels, parts = first, second, search.parts
                else:                                       # (labels, keys)
                    found, labels, parts = request, first, second
            except Exception:
                logger.exception("the search failed")
                found, labels, parts = None, None, ()
            else:
                self._search_turn.start()
                return
            self._search = self._work = None
            view, page, state = (found.view, found.page, found.state) if found is not None else ("", "", REST)
            self._answer = (Finding(search.ticket, request.serial, self._revision, view, page, request.width, request.height,
                                    tuple(parts), state), b"" if labels is None else labels.astype("u1").tobytes())
            self._schedule()

        def _give_answer(self) -> None:
            (finding, labels), self._answer = self._answer, None
            if finding.size > self._memory.size:
                logger.warning("an answer of %d bytes does not fit the block of %d", finding.size, self._memory.size)
                return
            self._memory.buf[:finding.size] = labels
            self._waiting = True
            self._say(finding.to_message())
            # The draft and its page again: what comes next is an edit of it. A page that had to be opened again comes in anew.
            _surface, opened = self._surface(self._request)
            self._due = self._due or opened

        # ahead of requests -----------------------------------------------------------------------------------------------
        def _plan_ahead(self) -> None:
            """The asked view stands still: a surface no view was asked of yet is built and opened on its first page, at this
            stage's size. Once a process, in steps; a request comes before the next one."""
            if not self._planned:
                self._planned = True
                self._ahead = [(step, view) for view in VIEWS for step in (self._build_ahead, self._open_ahead)]

        def _build_ahead(self, view: Any) -> None:
            self._built(view.owner)

        def _open_ahead(self, view: Any) -> None:
            if view.owner not in self._drawn_theme:         # else it was asked for meanwhile
                self._surface(replace(self._request, view=view.view_id, page=view.pages[0].page_id, state=view.states[0]))

        def _work_ahead(self) -> None:
            if not self._ahead or self._due or not self._settled() or self._search is not None:
                return                                      # once what came between is done with, it goes on
            step, view = self._ahead.pop(0)
            try:
                step(view)
            except Exception:
                logger.exception("the %s preview could not be made ahead of its request", view.view_id)
                self._ahead.clear()                         # the request itself will say what is wrong
            self._schedule()

        def _settled(self) -> bool:
            return self._changed_at == 0.0

        def _draw(self) -> None:
            request, memory = self._request, self._memory
            if request is None or memory is None or self._waiting:
                return
            due, self._due = self._due, False
            revision = self._revision
            try:
                surface, _opened = self._surface(request)
                image = surface.frame(request)
                quiet = not surface.unsettled()
            except Exception as error:
                logger.exception("the %s preview failed", request.view)
                self._changed_at = 0.0
                self._say({"say": "failed", "reason": f"{type(error).__name__}: {error}"})
                self._schedule()                            # a search that waits for this picture gets its answer
                return
            notice = FrameNotice(request.serial, revision, image.width(), image.height(), False)
            if notice.size > memory.size:
                logger.warning("a frame of %d bytes does not fit the block of %d", notice.size, memory.size)
                self._changed_at = 0.0
                return
            if due:
                self._changed_at = time.monotonic()         # what moves, moves from here: building it took its own time
            pixels = bytes(image.constBits())
            key = (request.serial, revision)
            same = not due and key == self._last_key and pixels == self._last
            since = time.monotonic() - self._changed_at
            settled = (same and quiet and since >= SETTLE_LEAST_S) or since >= SETTLE_MOST_S
            if settled:
                self._changed_at = 0.0
                self._plan_ahead()
            if same and not settled:
                self._schedule()                            # nothing new to show: look again a little later
                return
            self._last, self._last_key = pixels, key
            memory.buf[:notice.size] = pixels
            self._waiting = True
            self._say(FrameNotice(notice.serial, revision, notice.width, notice.height, settled).to_message())

        def _say(self, message: Mapping[str, Any]) -> None:
            self._socket.write(packed(message))
            self._socket.flush()                            # before whatever this turn does next

        def begin(self) -> None:
            self._say({"say": "ready"})

    return PreviewHost()


def main(argv: list[str]) -> int:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from core.process.worker_lifetime import die_with_parent

    die_with_parent()
    start = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    logger.setLevel(logging.INFO)
    from rendering.quick import bootstrap

    bootstrap.configure_quick_graphics(reason="theme-preview", backend=str(start["backend"]))
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    # Windows' unrolling effect draws a popup in a second window, which shows although the popup itself is kept off screen.
    for effect in (Qt.UIEffect.UI_AnimateTooltip, Qt.UIEffect.UI_FadeTooltip, Qt.UIEffect.UI_AnimateCombo):
        app.setEffectEnabled(effect, False)
    bootstrap.start_quick_backend()                         # never the app's: it takes no program's name (``running``)
    core = bootstrap.native_core()
    if core is not None:
        core.pipeline_cache_directory(str(start["pipeline_cache"]))
    from rendering.image_decode import configure_qt_decode_cap
    from ui.font_registration import ensure_custom_fonts

    configure_qt_decode_cap()
    ensure_custom_fonts()                                   # as every start does, before anything measures text
    host = _build_host(start)
    host.begin()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
