"""Who compiles what the app will draw with, while Settings is open: the one owner that chooses, for the whole process
(``shaders_ahead()``; GUI thread).

- **A window of the app runs** and the process has its program's name (``core/shader_preparation/holding.py``): the app
  itself, in small helpings on that window's compile threads (``helpings.py``), where they give way to all it draws. Never
  while a Visualizer of it runs (``core/shader_preparation/running.py``): Settings parks the saver's, a playing Studio is
  one. Nor while Theme Studio's preview lives.
- **The process has no Vulkan instance**, which is Settings by itself and Guided Setup before its first run: a process of
  its own (``rendering/native/prepare_shaders.py``), which the app's start ends.
- **An instance and no window that could take a helping**, another process of the name, or OpenGL: nobody, and nothing is
  shown. It is tried again when Settings says anew what is open.

Whoever opens Settings says what goes first (``prepare``), and ``rest`` when it closes. Nothing here waits: what is being
compiled ends by itself and counts. While a reason holds it back from the start (a battery), it is only counted once how
much is left, so that Settings can say it.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QObject, QProcess, Signal

from core.logging.logger import get_logger
from core.process.worker_lifetime import WorkerTree
from core.shader_preparation import ending, running
from core.shader_preparation.helpings import Helpings
from core.shader_preparation.order import Order
from core.shader_preparation.preparer import COUNT, FLAG, LISTENS, Progress
from core.threading.manager import ThreadManager
from rendering.quick import shader_notes

logger = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[2]
#: A window's list calls nobody (Shader_Preparation.md, "Where the core differs"), so a helping that is out is asked for.
_ASKED_EVERY_MS = 250
#: So often a process that ended without a word is started again: a key that ends it is left out after two.
_MOST_STARTS = 4
#: Why nothing is compiled though something is left, as ``held_back`` says it.
PAUSE = "pause"
ON_BATTERY = "battery"
A_VISUALIZER_RUNS = running.A_VISUALIZER
A_THEME_PREVIEW_RUNS = running.A_THEME_PREVIEW
_NOTHING = Progress(0, 0, 0.0, 0.0)


def process_command() -> tuple[str, list[str]]:
    """The preparer has this program's file name: the driver keeps what it compiles by that."""
    from core.build_profile import is_compiled_runtime
    from core.shader_preparation.program import program_name, program_path

    if is_compiled_runtime():
        return program_path(), [FLAG, "--program", program_name()]
    return sys.executable, ["-m", "rendering.native.prepare_shaders", "--program", program_name()]


class ShadersAhead(QObject):
    #: ``progress``, ``held_back`` or ``at_work`` says something else than before.
    changed = Signal()

    def __init__(self, parent: QObject | None = None, *,
                 command: Callable[[], tuple[str, list[str]]] | None = None) -> None:
        super().__init__(parent)
        self._command = command or process_command
        self._order: Order | None = None            # None: Settings is closed
        self._reasons: set[str] = running.all_that_run()
        #: For a test's own: the product's one listens to its process's end, also after Settings' event loop, whose
        #: ``aboutToQuit`` Guided Setup's Finish & Run follows with the saver's.
        self._hear_no_more = running.on_change(lambda what, runs: (self.hold_back if runs else self.go_on)(what))
        self._progress = _NOTHING
        self._done = False                          # nothing is left for this order
        self._known = False                         # what is left was said since Settings opened
        self._why_not = ""
        self._helpings: Helpings | None = None
        self._arranged: Order | None = None         # the order the helpings go by
        self._stepping = False
        self._asks_again = False                    # a step is due by itself
        self._taken_back = False                    # what no thread has begun of the helping that is out
        self._process: QProcess | None = None
        self._listens: Path | None = None           # where the process can be told to end, once it has said so
        self._process_order: Order | None = None
        self._told = False
        self._counts = False                        # the process says how much is left and compiles nothing
        self._tree: WorkerTree | None = None
        self._starts = 0
        application = QCoreApplication.instance()
        if application is not None:
            application.aboutToQuit.connect(self._leave)

    # ------------------------------------------------------------------------------------------- what is asked of it

    def prepare(self, order: Order) -> None:
        """Settings is open and shows ``order``'s mode and preset. Said again whenever that changes."""
        if order == self._order:
            return
        if self._order is None:                     # the lists may have grown meanwhile
            self._arranged = None
        if not self._covers(order, self._order):
            self._done, self._known, self._starts = False, False, 0
        self._order = order
        self._go()

    @staticmethod
    def _covers(order: Order, former: Order | None) -> bool:
        """Whether ``order`` asks for nothing that ``former`` did not."""
        return former is not None and set(order.off) >= set(former.off)

    def rest(self) -> None:
        """Settings is closed, or the user wants nothing prepared."""
        self._order = None
        self._go()
        self.changed.emit()

    def hold_back(self, reason: str) -> None:
        self._reasons.add(reason)
        self._go()
        self.changed.emit()

    def go_on(self, reason: str) -> None:
        self._reasons.discard(reason)
        self._go()
        self.changed.emit()

    @property
    def progress(self) -> Progress:
        return self._progress

    @property
    def held_back(self) -> frozenset[str]:
        return frozenset(self._reasons)

    @property
    def at_work(self) -> bool:
        """Something is left, and somebody compiles it or will as soon as nothing holds it back."""
        return self._order is not None and not self._done and not self._why_not and self._progress.left > 0

    # ----------------------------------------------------------------------------------------------- who compiles

    def _go(self) -> None:
        """Brings what runs in line with what is wanted. Called at every change of either."""
        wanted, to_count = self._wanted, self._to_count
        if self._process is not None:
            if self._process_order != self._order or not (wanted or self._counts):
                self._tell()                        # its end comes back here
            return
        if self._stepping:
            return                                  # its end comes back here
        if self._helpings is not None and self._helpings.is_out:
            if not wanted:
                self._step()                        # it takes back what no thread has begun
            return
        if not wanted and not to_count:
            return
        self._why_not = self._start()
        if self._why_not:
            logger.info("[SHADERS] Nothing is prepared now: %s", self._why_not)
            self.changed.emit()

    @property
    def _wanted(self) -> bool:
        return self._order is not None and not self._reasons and not self._done

    @property
    def _to_count(self) -> bool:
        return self._order is not None and bool(self._reasons) and not self._done and not self._known

    def _start(self) -> str:
        """"" or why nobody compiles."""
        from rendering.quick import bootstrap

        followed = shader_notes.followed()
        if bootstrap.quick_backend_api() != "vulkan":
            return "the app does not draw on Vulkan"
        if followed is not None:
            if not followed.holds:
                return "another program of this name runs"
            if self._helpings is None:
                self._helpings = Helpings(followed.pipelines, followed.store, followed.device, followed.index)
            self._step()
            return ""
        if bootstrap.backend_started():
            return "no window of the app runs"
        return self._start_a_process()

    def _set(self, progress: Progress, *, done: bool) -> None:
        self._progress, self._done, self._known = progress, done, True
        self.changed.emit()

    # ------------------------------------------------------------------------------------------------ the app itself

    def _step(self) -> None:
        if self._stepping:
            return
        self._stepping = True
        to_count = self._to_count and not self._helpings.is_out
        order = self._order if self._wanted or to_count else None
        anew = order != self._arranged
        try:
            shader_notes.on_the_pool(lambda: self._on_the_pool(order, anew, to_count))
            self._taken_back = order is None
        except Exception as error:
            self._stepping = False
            self._why_not = str(error)
            logger.warning("[SHADERS] No pool took the preparing", exc_info=True)

    def _on_the_pool(self, order: Order | None, anew: bool, to_count: bool) -> None:
        why, helpings = "", self._helpings
        try:
            if order is None:
                helpings.take_back()
            elif not helpings.over():
                order = None                        # still asked for later, and arranged then
            else:
                if anew:
                    helpings.arrange(order)
                if not to_count:
                    why = helpings.hand_over(lambda: self._wanted)
            helpings.stand()
        except Exception as error:
            logger.warning("[SHADERS] Nothing more is prepared in this run", exc_info=True)
            why = str(error) or type(error).__name__
        ThreadManager.run_on_ui_thread(self._stepped, order, helpings.progress, why)

    def _ask_again(self) -> None:
        self._asks_again = False
        if self._helpings.is_out:
            self._step()

    def _stepped(self, order: Order | None, progress: Progress, why: str) -> None:
        self._stepping = False
        self._why_not = why
        if order is not None:
            self._arranged = order
        self._set(progress, done=order is not None and progress.left == 0 and self._order is not None
                  and self._covers(self._order, order))
        if self._helpings.is_out and not self._wanted and not self._taken_back:
            self._step()
        elif self._helpings.is_out:
            if not self._asks_again:
                self._asks_again = True
                ThreadManager.single_shot(_ASKED_EVERY_MS, self._ask_again)
        elif not why and self._order is not None:
            self._go()                              # another order, or Go On, while this one was at it

    # ------------------------------------------------------------------------------------------ a process of its own

    def _start_a_process(self) -> str:
        if self._starts >= _MOST_STARTS:
            return "the preparer ended again and again"
        self._starts += 1
        self._told, self._listens, self._process_order = False, None, self._order
        self._counts = not self._wanted
        program, arguments = self._command()
        if self._counts:
            arguments = [*arguments, COUNT]
        process = self._process = QProcess(self)
        process.setWorkingDirectory(str(ROOT))
        process.readyReadStandardOutput.connect(self._read)
        process.finished.connect(self._ended)
        process.errorOccurred.connect(self._failed)
        process.started.connect(self._bind)
        process.start(program, [*arguments, "--order", self._order.text()])
        return ""

    def _bind(self) -> None:
        """Its life is this process's."""
        self._tree = WorkerTree()
        self._tree.adopt(int(self._process.processId()))

    def _read(self) -> None:
        while self._process is not None and self._process.canReadLine():
            try:
                said = json.loads(bytes(self._process.readLine().data()))
                if LISTENS in said:
                    self._listens = Path(said[LISTENS])
                    if self._told:
                        ending.tell(self._listens)
                    continue
                progress = Progress(**said)
            except (TypeError, ValueError):
                continue
            self._set(progress, done=progress.left == 0)

    def _tell(self) -> None:
        """Not killed: that would be held against what it compiles. Before it listens it compiles nothing, and is told as
        soon as it does."""
        if not self._told:
            self._told = True
            if self._listens is not None:
                ending.tell(self._listens)

    def _failed(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._starts = _MOST_STARTS
            self._ended(2, QProcess.ExitStatus.NormalExit)

    def _ended(self, code: int, status: QProcess.ExitStatus) -> None:
        if self._process is None:
            return
        self._read()
        process, self._process = self._process, None
        said = bytes(process.readAllStandardError().data()).decode("utf-8", "replace").strip()
        process.deleteLater()
        if self._tree is not None:
            self._tree.close()
            self._tree = None
        logger.info("[SHADERS] The preparer ended with %d%s", code, f": {said.splitlines()[-1]}" if said else "")
        if self._told or self._counts:
            self._starts -= 1
            self._known = self._known or self._counts           # it had its try
            self._go()
        elif code == 0 and status == QProcess.ExitStatus.NormalExit:
            if not self._done:
                self._stand("the preparer was told to end")
        elif code == 2:
            self._stand("the preparer may not compile here")
        else:
            self._go()                              # the driver took it along; it goes on behind that key

    def _stand(self, why: str) -> None:
        self._why_not = why
        self.changed.emit()

    # --------------------------------------------------------------------------------------------------- the app's end

    def _leave(self) -> None:
        self._order = None
        if self._helpings is not None:
            self._helpings.left_behind()
        if self._process is not None:
            self._tell()
            if self._listens is None:
                self._process.kill()
            self._process.waitForFinished(int(ending.GONE_WITHIN_S * 1000))


_ahead: ShadersAhead | None = None


def shaders_ahead() -> ShadersAhead:
    global _ahead
    if _ahead is None:
        _ahead = ShadersAhead(QCoreApplication.instance())
    return _ahead
