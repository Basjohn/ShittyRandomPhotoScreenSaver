"""Border Studio's Showcase page: proposed slides to keep, swap and order, and one button for the finished WebP.

The page proposes more slides than a show needs (``tools/showcase_core.py``), each drawn from its parts in a moment. A
click on a slide's tick keeps it or leaves it out, dragging orders them, and the row below offers other wallpapers,
themes, presets or arrangements for the chosen one. ``Make the show`` starts one process (``showcase_core.py make
--webp``): the real saver on a private desktop, nothing on any display, no sound, no network, nothing uploaded.

The slides, their order and the wallpapers one never wants to see again are kept in ``page.json`` beside the shows
(``.artifacts/evidence/media/showcase/``); a new proposal avoids what the last shows used.

``CloseUpsPage`` is the other half of a release: every Visualizer preset that is new since the last one, each ticked, made
by ``showcase_closeups.py``.
"""
from __future__ import annotations

import dataclasses
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Sequence

from PySide6.QtCore import QModelIndex, QRect, QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths, showcase_core  # noqa: E402

SLIDE = Qt.ItemDataRole.UserRole
CAPTION = Qt.ItemDataRole.UserRole + 1
PICTURE = Qt.ItemDataRole.UserRole + 2
KEPT = Qt.ItemDataRole.UserRole + 3
TILE = QSize(320, 180)
SMALL_TILE = QSize(240, 135)
CAPTION_HEIGHT = 40
#: Proposed for every slide a show needs.
SPARE = 1.6
PART_BUTTONS = (("wallpaper", "Other wallpaper"), ("theme", "Other theme"), ("preset", "Other preset"),
                ("layout", "Other arrangement"))


def _start(command: list[str]) -> subprocess.Popen:
    """A console tool of this repository, without a window, its lines readable as they come."""
    return subprocess.Popen(
        command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        bufsize=1, env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)


def _run(command: list[str], notify: Callable[[str], None]) -> int:
    with _start(command) as process:
        for line in process.stdout:
            notify(line.rstrip())
    return process.returncode


class Showcase:
    """What the page asks of the core, off the GUI thread; one library and one judge for as long as the page lives."""

    def __init__(self, notify: Callable[[str], None]) -> None:
        self.library = showcase_core.Library(notify=notify)
        self.have = showcase_core.available_cards(self.library)
        undrawn = [preset.label for preset in self.library.presets.values() if preset.picture is None]
        if undrawn:
            notify(f"{len(undrawn)} presets have no picture yet: drawn once, a few seconds each")
            _run([sys.executable, str(ROOT / "tools" / "showcase_previews.py")], notify)
            self.library = showcase_core.Library(notify=notify)
        self.judge = showcase_core.Judge(self.library, self.have)

    def propose(self, count: int, taken: Sequence[showcase_core.Slide], refused: Sequence[str]) -> list:
        seed = random.randrange(1 << 30)
        layouts = showcase_core.default_layouts(self.library, count, random.Random(seed))
        history = [*showcase_core.past_shows()[:3], {"slides": [{"slide": {
            "wallpaper": path, "theme": "", "mode": "", "preset": "", "layout": ""}} for path in refused]}]
        return showcase_core.propose(self.library, layouts, have=self.have, seed=seed, history=history, taken=taken,
                                     judge=self.judge)

    def alternatives(self, slide, part: str, taken: Sequence[showcase_core.Slide]) -> list:
        return showcase_core.alternatives(self.judge, slide, part, taken=taken)

    def picture(self, slide) -> QImage:
        image = showcase_core.thumbnail(self.library, slide, self.have)
        return QImage(image.tobytes(), image.width, image.height, image.width * 3, QImage.Format.Format_RGB888).copy()

    def caption(self, slide) -> str:
        theme, preset = self.library.themes.get(slide.theme), self.library.presets.get((slide.mode, slide.preset))
        place = "display-wide" if slide.wide else f"layout {slide.layout}{', mirrored' if slide.mirror else ''}"
        return (f"{slide.mode.replace('_', ' ').title()}: {preset.label if preset else slide.preset}\n"
                f"{theme.name if theme else slide.theme} · {place}")

    def usable(self, slide) -> bool:
        """Whether a remembered slide can still be made."""
        try:
            showcase_core.check_slides(self.library, [slide])
        except showcase_core.ShowcaseError:
            return False
        return True


class _Work(QThread):
    """One question to the core: every picture is handed over as soon as it is drawn."""

    said = Signal(str)
    opened = Signal(object)
    drawn = Signal(int, object, object, str)           # this work's number, slide, picture, caption
    failed = Signal(str)

    def __init__(self, number: int, showcase: Showcase | None, make: Callable[[Callable[[str], None]], Showcase],
                 ask: Callable[[Showcase], Sequence]) -> None:
        super().__init__()
        self._number, self._showcase, self._make, self._ask = number, showcase, make, ask

    def run(self) -> None:
        try:
            if self._showcase is None:
                self._showcase = self._make(self.said.emit)
                self.opened.emit(self._showcase)
            for slide in self._ask(self._showcase):
                if self.isInterruptionRequested():
                    return
                self.drawn.emit(self._number, slide, self._showcase.picture(slide), self._showcase.caption(slide))
        except Exception as exc:                           # told on the page; the page stays usable
            self.failed.emit(str(exc) or repr(exc))


class _Making(QThread):
    """The process that makes the show; its lines go to the log, cancelling ends it with the saver it started."""

    said = Signal(str)
    ended = Signal(int)

    def __init__(self, command: list[str]) -> None:
        super().__init__()
        self._command, self._process = command, None

    def run(self) -> None:
        self._process = _start(self._command)
        for line in self._process.stdout:
            self.said.emit(line.rstrip())
        self.ended.emit(self._process.wait())

    def cancel(self) -> None:
        import psutil

        if self._process is None or self._process.poll() is not None:
            return
        try:
            own = psutil.Process(self._process.pid)
            family = [*own.children(recursive=True), own]
        except psutil.NoSuchProcess:
            return
        for process in family:
            try:
                process.terminate()
            except psutil.NoSuchProcess:
                pass


class _Maker(QGroupBox):
    """The last step of a page: its button, what the process says, the finished files and their ready lines."""

    settled = Signal()

    def __init__(self, title: str, button: str, *options: QWidget) -> None:
        super().__init__(title)
        self.finished: list[Path] = []
        self.image_lines: list[str] = []
        self._making: _Making | None = None
        rows = QVBoxLayout(self)
        line = QHBoxLayout()
        for widget in options:
            line.addWidget(widget)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(13)
        line.addWidget(self.progress, 1)
        self.make_btn = QPushButton(button)
        self.make_btn.setObjectName("primary")
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel)
        self.copy_btn = QPushButton("Copy <img> line")
        self.copy_btn.clicked.connect(lambda: QGuiApplication.clipboard().setText("\n".join(self.image_lines)))
        self.open_btn = QPushButton("Open folder")
        self.open_btn.clicked.connect(self._open_folder)
        for widget in (self.make_btn, self.cancel_btn, self.copy_btn, self.open_btn):
            line.addWidget(widget)
        rows.addLayout(line)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(120)
        rows.addWidget(self.log)

    def running(self) -> bool:
        return self._making is not None and self._making.isRunning()

    def settle(self, *, ready: bool, working: bool = False) -> None:
        self.make_btn.setEnabled(ready and not self.running())
        self.cancel_btn.setEnabled(self.running())
        self.copy_btn.setEnabled(bool(self.image_lines))
        self.open_btn.setEnabled(bool(self.finished))
        self.progress.setRange(0, 0 if working or self.running() else 100)

    def say(self, text: str) -> None:
        self.log.appendPlainText(text)

    def start(self, command: list[str], intro: str) -> None:
        self.finished, self.image_lines, self._began = [], [], time.monotonic()
        self.log.clear()
        self.say(intro)
        self._making = _Making(command)
        self._making.said.connect(self._line)
        self._making.ended.connect(self._ended)
        self._making.finished.connect(self.settled)
        self._making.start()

    def _line(self, line: str) -> None:
        path = Path(line.rpartition(" (")[0]) if ".webp (" in line else None
        if line.startswith("<img "):
            self.image_lines.append(line)
        elif path is not None and path.is_file():
            self.finished.append(path)
        self.say(line)

    def _ended(self, code: int) -> None:
        minutes = (time.monotonic() - self._began) / 60.0
        self.say(f"{len(self.finished)} finished in {minutes:.1f} minutes." if self.finished
                 else f"Nothing was finished (exit {code}); the lines above say why.")

    def cancel(self) -> None:
        if self._making is not None:
            self._making.cancel()

    def close_down(self) -> bool:
        self.cancel()
        return self._making is None or self._making.wait(8000)

    def _open_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        if self.finished:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.finished[0].parent)))


class _Tile(QStyledItemDelegate):
    """A slide: its picture, its place in the show or a dim face when it is left out, and what it is made of."""

    def __init__(self, size: QSize, *, ticks: bool) -> None:
        super().__init__()
        self._size, self._ticks = size, ticks

    def sizeHint(self, _option, _index: QModelIndex) -> QSize:
        return QSize(self._size.width() + 14, self._size.height() + CAPTION_HEIGHT + 14)

    def tick(self, item: QRect) -> QRect:
        return QRect(item.left() + 13, item.top() + 13, 26, 26)

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        cell = option.rect.adjusted(3, 3, -3, -3)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setPen(QPen(QColor("#8ab5e5"), 2))
            painter.setBrush(QColor("#2b3a52"))
            painter.drawRoundedRect(cell, 7, 7)
        kept = not self._ticks or bool(index.data(KEPT))
        face = QRect(cell.left() + 4, cell.top() + 4, self._size.width(), self._size.height())
        picture = index.data(PICTURE)
        if isinstance(picture, QPixmap):
            painter.setOpacity(1.0 if kept else 0.35)
            painter.drawPixmap(face, picture)
            painter.setOpacity(1.0)
        if self._ticks:
            box = self.tick(option.rect)
            painter.setPen(QPen(QColor("#8ab5e5"), 1))
            painter.setBrush(QColor("#365b82") if kept else QColor("#171b24"))
            painter.drawRoundedRect(box, 5, 5)
            if kept:
                place = sum(bool(index.sibling(row, 0).data(KEPT)) for row in range(index.row() + 1))
                font = QFont(option.font)
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(QColor("#f2f5ff"))
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(place))
        painter.setFont(option.font)
        lines = str(index.data(CAPTION) or "").split("\n")
        metrics = QFontMetrics(option.font)
        for number, line in enumerate(lines[:2]):
            painter.setPen(QColor("#e4e9f3" if number == 0 else "#a8b4c9"))
            row = QRect(face.left() + 1, face.bottom() + 4 + number * 17, face.width() - 2, 17)
            painter.drawText(row, Qt.AlignmentFlag.AlignVCenter,
                             metrics.elidedText(line, Qt.TextElideMode.ElideRight, row.width()))
        painter.restore()


class _Tiles(QListWidget):
    """A wrapping row of slides; with ``ticks`` they can be left out and dragged into order."""

    changed = Signal()

    def __init__(self, size: QSize, *, ticks: bool) -> None:
        super().__init__()
        self._tile = _Tile(size, ticks=ticks)
        self._ticks = ticks
        self.setItemDelegate(self._tile)
        self.setFlow(QListWidget.Flow.LeftToRight)
        self.setWrapping(ticks)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        if ticks:
            self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def add(self, slide, picture: QImage, caption: str, kept: bool = True) -> QListWidgetItem:
        item = QListWidgetItem()
        self.fill(item, slide, picture, caption)
        item.setData(KEPT, kept)
        self.addItem(item)
        return item

    @staticmethod
    def fill(item: QListWidgetItem, slide, picture: QImage, caption: str) -> None:
        item.setData(SLIDE, slide)
        item.setData(CAPTION, caption)
        item.setData(PICTURE, QPixmap.fromImage(picture))
        _Tiles.explain(item)

    @staticmethod
    def explain(item: QListWidgetItem) -> None:
        wallpaper = getattr(item.data(SLIDE), "wallpaper", "")
        item.setToolTip(f"{wallpaper}\n{item.data(CAPTION)}".strip())

    def slides(self, *, kept_only: bool = False) -> list:
        items = [self.item(row) for row in range(self.count())]
        return [item.data(SLIDE) for item in items if item.data(KEPT) or not kept_only]

    def toggle(self, item: QListWidgetItem) -> None:
        item.setData(KEPT, not item.data(KEPT))
        self.viewport().update()
        self.changed.emit()

    def mousePressEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        if self._ticks and item is not None and self._tile.tick(self.visualItemRect(item)).contains(event.position().toPoint()):
            self.toggle(item)
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        item = self.currentItem()
        if self._ticks and item is not None:
            if event.key() == Qt.Key.Key_Space:
                self.toggle(item)
                return
            if event.modifiers() == Qt.KeyboardModifier.AltModifier and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                self.move(self.currentRow(), self.currentRow() + (1 if event.key() == Qt.Key.Key_Right else -1))
                return
        super().keyPressEvent(event)

    def move(self, row: int, to: int) -> None:
        if 0 <= row < self.count() and 0 <= to < self.count():
            self.insertItem(to, self.takeItem(row))
            self.setCurrentRow(to)
            self.changed.emit()

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        self.changed.emit()


class ShowcasePage(QWidget):
    """See the module; ``make`` builds what the page asks (a stand-in in tests), ``memory`` is where it remembers."""

    def __init__(self, *, make: Callable[[Callable[[str], None]], Any] = Showcase, memory: Path | None = None) -> None:
        super().__init__()
        self._make = make
        self._memory = memory or artifact_paths.EVIDENCE_ROOT / "media" / "showcase" / "page.json"
        self._showcase: Any = None
        self._work: _Work | None = None
        self._number = 0
        self._target: Callable[[Any, QImage, str], None] | None = None
        self._awaited: dict[Any, bool] = {}               # slides of last time that are not back (yet)
        self._stored = self._read_memory()
        self.refused: list[str] = list(self._stored.get("refused", ()))
        self._build()

    # -- the page ------------------------------------------------------------------------------------------------------

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(10)

        slides = QGroupBox("1  ·  SLIDES")
        rows = QVBoxLayout(slides)
        head = QHBoxLayout()
        head.addWidget(QLabel("Slides in the show"))
        self.count = QSpinBox()
        self.count.setRange(2, 13)
        self.count.setValue(int(self._stored.get("count", 10)))
        head.addWidget(self.count)
        self.propose_btn = QPushButton("Propose a show")
        self.propose_btn.clicked.connect(lambda: self.propose())
        self.more_btn = QPushButton("Propose four more")
        self.more_btn.clicked.connect(lambda: self.propose(more=4))
        self.state = QLabel("")
        self.state.setObjectName("muted")
        for widget in (self.propose_btn, self.more_btn):
            head.addWidget(widget)
        head.addWidget(self.state, 1)
        rows.addLayout(head)
        self.slides = _Tiles(TILE, ticks=True)
        self.slides.currentItemChanged.connect(lambda *_items: self._chosen())
        self.slides.changed.connect(self._remember)
        rows.addWidget(self.slides, 1)
        hint = QLabel("Click a number to leave a slide out · Drag to order (Alt+←/→ moves too) · Drawn from their parts; "
                      "the show itself is the real saver")
        hint.setObjectName("muted")
        rows.addWidget(hint)
        outer.addWidget(slides, 5)

        swap = QGroupBox("2  ·  CHANGE THE CHOSEN SLIDE")
        rows = QVBoxLayout(swap)
        buttons = QHBoxLayout()
        self.part_btns: dict[str, QPushButton] = {}
        for part, label in PART_BUTTONS:
            button = self.part_btns[part] = QPushButton(label)
            button.clicked.connect(lambda _checked=False, part=part: self.show_alternatives(part))
            buttons.addWidget(button)
        self.mirror_btn = QPushButton("Mirror")
        self.mirror_btn.setToolTip("The same arrangement with left and right exchanged")
        self.mirror_btn.clicked.connect(self.mirror)
        self.never_btn = QPushButton("Never this wallpaper")
        self.never_btn.setToolTip("Takes the slide out; its wallpaper is not proposed again")
        self.never_btn.clicked.connect(self.never_again)
        buttons.addWidget(self.mirror_btn)
        buttons.addWidget(self.never_btn)
        buttons.addStretch(1)
        rows.addLayout(buttons)
        self.others = _Tiles(SMALL_TILE, ticks=False)
        self.others.setFixedHeight(SMALL_TILE.height() + CAPTION_HEIGHT + 34)
        self.others.itemClicked.connect(self._take)
        rows.addWidget(self.others)
        outer.addWidget(swap)

        self.name = QLineEdit(str(self._stored.get("name", "release")))
        self.name.setMaximumWidth(220)
        self.hold = QSpinBox()
        self.hold.setRange(1000, 10000)
        self.hold.setSingleStep(250)
        self.hold.setSuffix(" ms")
        self.hold.setValue(int(self._stored.get("hold_ms", 3000)))
        self.maker = _Maker("3  ·  THE SHOW", "Make the show", QLabel("Name"), self.name, QLabel("Hold each slide"), self.hold)
        self.maker.make_btn.clicked.connect(self.make_show)
        self.maker.settled.connect(self._settle)
        outer.addWidget(self.maker)
        self._settle()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._showcase is None and not self._busy():       # reading every wallpaper waits for the page to be opened
            self._bring_back()

    def _busy(self) -> bool:
        return self.maker.running() or self._work is not None and self._work.isRunning()

    def _settle(self) -> None:
        """What can be pressed now, and how many slides the show has."""
        asking = self._work is not None and self._work.isRunning()
        free, item = not self._busy(), self.slides.currentItem()
        kept = len(self.slides.slides(kept_only=True))
        for button in (self.propose_btn, self.more_btn):
            button.setEnabled(free)
        for button in (*self.part_btns.values(), self.never_btn):
            button.setEnabled(free and item is not None)
        self.mirror_btn.setEnabled(free and item is not None and not item.data(SLIDE).wide)
        self.maker.settle(ready=free and 2 <= kept <= self.count.maximum(), working=asking)
        self.state.setText(f"{kept} of {self.slides.count()} are in the show" if self.slides.count() else "")

    # -- questions to the core -----------------------------------------------------------------------------------------

    def _ask(self, question: Callable[[Any], Sequence], receive: Callable[[Any, QImage, str], None]) -> None:
        if self._busy():
            return
        self._number += 1
        self._target = receive
        self._work = _Work(self._number, self._showcase, self._make, question)
        self._work.said.connect(self.maker.say)
        self._work.opened.connect(self._opened)
        self._work.drawn.connect(self._drawn)
        self._work.failed.connect(self.maker.say)
        self._work.finished.connect(self._settle)
        self._work.start()
        self._settle()

    def _opened(self, showcase) -> None:
        self._showcase = showcase

    def _drawn(self, number: int, slide, picture: QImage, caption: str) -> None:
        if number == self._number and self._target is not None:
            self._target(slide, picture, caption)

    def _bring_back(self) -> None:
        """The slides of last time, as they were left; the first time a fresh proposal."""
        rows = self._stored.get("slides", ())
        if not rows:
            self.propose()
            return
        self._awaited = {showcase_core.Slide.from_json(row): bool(row.get("kept", True)) for row in rows}
        awaited = dict(self._awaited)

        def receive(slide, picture, caption):
            self.slides.add(slide, picture, caption, self._awaited.pop(slide))

        self._ask(lambda showcase: [slide for slide in awaited if showcase.usable(slide)], receive)

    def propose(self, *, more: int = 0) -> None:
        if self._busy():
            return
        taken = self.slides.slides() if more else []
        count = more or round(self.count.value() * SPARE)
        wanted = self.count.value()
        if not more:
            self.slides.clear()
            self.others.clear()
            self._awaited.clear()

        def receive(slide, picture, caption):
            self.slides.add(slide, picture, caption, len(self.slides.slides(kept_only=True)) < wanted)
            self._remember()

        refused = list(self.refused)
        self._ask(lambda showcase: showcase.propose(count, taken, refused), receive)

    def show_alternatives(self, part: str) -> None:
        item = self.slides.currentItem()
        if item is None or self._busy():
            return
        slide, taken = item.data(SLIDE), self.slides.slides()
        self.others.clear()
        self._ask(lambda showcase: showcase.alternatives(slide, part, taken), self.others.add)

    def mirror(self) -> None:
        item = self.slides.currentItem()
        if item is not None and not self._busy():
            slide = item.data(SLIDE)
            self._redraw(item, dataclasses.replace(slide, mirror=not slide.mirror))

    def _redraw(self, item: QListWidgetItem, slide) -> None:
        def receive(slide, picture, caption):
            self.slides.fill(item, slide, picture, caption)
            self._remember()

        self._ask(lambda _showcase: [slide], receive)

    def _take(self, other: QListWidgetItem) -> None:
        """The alternative takes the chosen slide's place; the old one stands in the row, so it can be taken back."""
        item = self.slides.currentItem()
        if item is None or self._busy():
            return
        for role in (SLIDE, CAPTION, PICTURE):
            mine, theirs = item.data(role), other.data(role)
            item.setData(role, theirs)
            other.setData(role, mine)
        for changed in (item, other):
            _Tiles.explain(changed)
        self._remember()

    def never_again(self) -> None:
        item = self.slides.currentItem()
        if item is None or self._busy():
            return
        self.refused.append(item.data(SLIDE).wallpaper)
        self.slides.takeItem(self.slides.row(item))
        self.others.clear()
        self._remember()

    def _chosen(self) -> None:
        if not self._busy():
            self.others.clear()
        self._settle()

    # -- making the show -----------------------------------------------------------------------------------------------

    def command(self, shots: Path) -> list[str]:
        return [sys.executable, str(ROOT / "tools" / "showcase_core.py"), "make", "--shots", str(shots), "--label",
                self.name.text().strip() or "release", "--webp", "--hold-ms", str(self.hold.value())]

    def make_show(self) -> None:
        slides = self.slides.slides(kept_only=True)
        if self._busy() or len(slides) < 2:
            return
        self._remember()
        shots = self._memory.with_name("shots.json")
        shots.write_text(json.dumps([dataclasses.asdict(slide) for slide in slides], indent=1), encoding="utf-8")
        self.maker.start(self.command(shots), f"{len(slides)} slides: the saver runs on a private desktop, nothing appears "
                                              "on a display.")
        self._settle()

    def close_down(self) -> bool:
        """Before the window closes: ends what runs. False while something could not be ended."""
        self._remember()
        if self._work is not None:
            self._work.requestInterruption()
        return self.maker.close_down() and (self._work is None or self._work.wait(8000))

    # -- memory --------------------------------------------------------------------------------------------------------

    def _read_memory(self) -> dict:
        try:
            return json.loads(self._memory.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _remember(self) -> None:
        items = [self.slides.item(row) for row in range(self.slides.count())]
        if not items and self._showcase is None:              # nothing was looked at yet: last time's stays
            return
        rows = [(item.data(SLIDE), bool(item.data(KEPT))) for item in items] + list(self._awaited.items())
        self._stored = {"slides": [{**dataclasses.asdict(slide), "kept": kept} for slide, kept in rows],
                        "refused": self.refused, "count": self.count.value(), "name": self.name.text(),
                        "hold_ms": self.hold.value()}
        self._memory.parent.mkdir(parents=True, exist_ok=True)
        self._memory.write_text(json.dumps(self._stored, indent=1), encoding="utf-8")
        self._settle()


class CloseUpsPage(QWidget):
    """Every preset that is new since the last release, ticked; ``find`` lists them (a stand-in in tests)."""

    def __init__(self, *, find: Callable[[Callable[[str], None]], Any] | None = None) -> None:
        super().__init__()
        self._find = find or _NewPresets
        self._work: _Work | None = None
        self._found = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(10)
        presets = QGroupBox("1  ·  PRESETS THAT ARE NEW SINCE THE LAST RELEASE")
        rows = QVBoxLayout(presets)
        self.presets = _Tiles(TILE, ticks=True)
        self.presets.changed.connect(self._settle)
        rows.addWidget(self.presets, 1)
        hint = QLabel("Click a number to leave one out · six seconds of recorded music each, rendered without a window")
        hint.setObjectName("muted")
        rows.addWidget(hint)
        outer.addWidget(presets, 1)
        self.behind = QComboBox()
        for label, value in (("A matching wallpaper each", "matching"), ("Usu's Underwater Lab", "lab"), ("Plain dark grey", "grey")):
            self.behind.addItem(label, value)
        self.orbit = QCheckBox("Let the camera circle where a mode can")
        self.border = QCheckBox("SRPSS border")
        self.maker = _Maker("2  ·  THE CLOSE-UPS", "Make the close-ups", QLabel("Behind them"), self.behind, self.orbit, self.border)
        self.maker.make_btn.clicked.connect(self.make)
        self.maker.settled.connect(self._settle)
        outer.addWidget(self.maker)
        self._settle()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._found and not self._busy():
            self._found = True
            self._work = _Work(0, None, self._find, lambda found: found.presets())
            self._work.said.connect(self.maker.say)
            self._work.failed.connect(self.maker.say)
            self._work.drawn.connect(lambda _number, preset, picture, caption: self.presets.add(preset, picture, caption))
            self._work.finished.connect(self._told)
            self._work.start()
            self._settle()

    def _told(self) -> None:
        if not self.presets.count():
            self.maker.say("No preset is new since the last release.")
        self._settle()

    def _busy(self) -> bool:
        return self.maker.running() or self._work is not None and self._work.isRunning()

    def _settle(self) -> None:
        self.maker.settle(ready=not self._busy() and bool(self.presets.slides(kept_only=True)), working=self._busy())

    def command(self) -> list[str]:
        return [sys.executable, str(ROOT / "tools" / "showcase_closeups.py"), "make", "--behind", self.behind.currentData(),
                *(["--orbit"] if self.orbit.isChecked() else []), *(["--border"] if self.border.isChecked() else []),
                "--only", *self.presets.slides(kept_only=True)]

    def make(self) -> None:
        chosen = self.presets.slides(kept_only=True)
        if chosen and not self._busy():
            self.maker.start(self.command(), f"{len(chosen)} close-ups, one after the other.")
            self._settle()

    def close_down(self) -> bool:
        if self._work is not None:
            self._work.requestInterruption()
        return self.maker.close_down() and (self._work is None or self._work.wait(8000))


class _NewPresets:
    """What the close-ups page asks the core; a preset is its ``mode/variant`` name."""

    def __init__(self, notify: Callable[[str], None]) -> None:
        self._library = showcase_core.Library(notify=notify)
        self._new = {f"{preset.mode}/{preset.variant}": preset for preset in showcase_core.new_presets(self._library)}

    def presets(self) -> list[str]:
        return list(self._new)

    def picture(self, name: str) -> QImage:
        preset = self._new[name]
        image = QImage(str(preset.picture)) if preset.picture else QImage()
        if image.isNull():                                    # not drawn yet: the name still says which it is
            image = QImage(TILE, QImage.Format.Format_RGB888)
            image.fill(QColor("#202836"))
        return image.scaled(TILE, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)

    def caption(self, name: str) -> str:
        preset = self._new[name]
        return f"{preset.label}\n{preset.mode.replace('_', ' ').title()}"
