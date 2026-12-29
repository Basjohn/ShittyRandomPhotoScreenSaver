"""Border Studio's Showcase page: proposed slides to keep, swap and order, and one button for the finished WebP.

The page proposes more slides than a show needs (``tools/showcase_core.py``), each drawn from its parts in a moment. A
click on a slide's tick keeps it or leaves it out and dragging orders them. The panel beside them changes the chosen one:
its Visualizer and preset (picked from their pictures), its recording and how many seconds in the picture is taken, with
"Try another moment" for the seconds round it; other wallpapers, themes, presets or arrangements, a card more or less; and
boxes round the wallpaper's subject (``tools/showcase_subject_editor.py``), which no card may cover. A row of pictures
need not be waited for: a click on one takes it, "Stop" or anything else that is pressed ends the drawing of the rest, and
a proposal that is stopped keeps the slides it has found. A slide's second line
says what the tool did on its own: another second than the usual one and why, cards that were left out. ``Make the show``
starts one process
(``showcase_core.py make --webp``): the real saver on a private desktop, nothing on any display, no sound, no network,
nothing uploaded. Only "Fetch fresh headlines" goes to the network, once, when it is pressed.

The slides, their order, the ticked extra sources and the wallpapers one never wants to see again are kept in
``page.json`` beside the shows (``.artifacts/evidence/media/showcase/``); a new proposal avoids what the last shows used.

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
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple, Sequence

from PySide6.QtCore import QModelIndex, QRect, QSignalBlocker, QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
                               QPushButton, QSpinBox, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths, showcase_core, showcase_match, showcase_previews, showcase_subjects  # noqa: E402
from tools.showcase_subject_editor import SubjectEditor  # noqa: E402

SLIDE = Qt.ItemDataRole.UserRole
CAPTION = Qt.ItemDataRole.UserRole + 1
PICTURE = Qt.ItemDataRole.UserRole + 2
KEPT = Qt.ItemDataRole.UserRole + 3
TILE = QSize(320, 180)
SMALL_TILE = QSize(208, 117)
CAPTION_HEIGHT, MARGIN = 57, 14
#: Between two settings of a row; a setting's own name stands closer to it.
APART, BESIDE = 20, 6
#: Every field and button of a settings row is this high.
FIELD = 31
#: Proposed for every slide a show needs.
SPARE = 1.6
PART_BUTTONS = (("preset", "Other Visualizers"), ("wallpaper", "Other wallpaper"), ("theme", "Other theme"),
                ("layout", "Other arrangement"), ("cards", "Other cards"))


def _start(command: list[str]) -> subprocess.Popen:
    """A console tool of this repository, without a window, its lines readable as they come."""
    return subprocess.Popen(
        command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        bufsize=1, env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)


def _end(process: subprocess.Popen | None) -> None:
    """End a process and all it started."""
    import psutil

    if process is None or process.poll() is not None:
        return
    try:
        own = psutil.Process(process.pid)
        family = [*own.children(recursive=True), own]
    except psutil.NoSuchProcess:
        return
    for member in family:
        try:
            member.terminate()
        except psutil.NoSuchProcess:
            pass


class Halt:
    """Ends what the page is drawing at once: the page asks, whoever draws looks."""

    def __init__(self) -> None:
        self._lock, self._process, self._asked = threading.Lock(), None, False

    def begin(self) -> None:
        self._asked = False

    def ask(self) -> None:
        with self._lock:
            self._asked = True
            process = self._process
        _end(process)

    def asked(self) -> bool:
        return self._asked

    def run(self, command: list[str], notify: Callable[[str], None]) -> int | None:
        """The command's exit code; None when it was not begun, for a stop was already asked for."""
        with self._lock:
            if self._asked:
                return None
            process = self._process = _start(command)
        with process:
            for line in process.stdout:
                notify(line.rstrip())
        return process.returncode


class Drawn(NamedTuple):
    """An answer that brings its own picture."""

    slide: Any
    picture: QImage
    caption: str


def mode_name(mode: str) -> str:
    """A Visualizer's name as the app shows it."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    try:
        return get_visualizer_mode_descriptor(mode).display_name
    except (KeyError, ValueError):
        return mode.replace("_", " ").title()


def _setting(name: str, *widgets: QWidget) -> QHBoxLayout:
    """A setting with its name before it, on one middle line."""
    line = QHBoxLayout()
    line.setSpacing(BESIDE)
    if name:
        line.addWidget(QLabel(name), 0, Qt.AlignmentFlag.AlignVCenter)
    for widget in widgets:
        widget.setFixedHeight(FIELD)
        line.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
    return line


def _qimage(image) -> QImage:
    return QImage(image.tobytes(), image.width, image.height, image.width * 3, QImage.Format.Format_RGB888).copy()


class Showcase:
    """What the page asks of the core, off the GUI thread; one library and one judge for as long as the page lives."""

    def __init__(self, notify: Callable[[str], None], halt: Halt | None = None) -> None:
        self._notify, self._halt = notify, halt or Halt()
        self.library = showcase_core.Library(notify=notify)
        undrawn = [preset.label for preset in self.library.presets.values() if preset.picture is None]
        if undrawn:
            notify(f"{len(undrawn)} presets have no picture yet: drawn once, a few seconds each")
            self._draw()
            self.library = showcase_core.Library(notify=notify)
        self.judge = None
        self.use(())

    def _draw(self, *arguments: str) -> None:
        self._halt.run([sys.executable, str(ROOT / "tools" / "showcase_previews.py"), *arguments], self._notify)

    # -- the text on the cards -----------------------------------------------------------------------------------------

    def use(self, also: Iterable[str]) -> None:
        """Count the headlines again, with these left-out sources ticked."""
        self.also = set(also)
        self.stock = showcase_core.available_stock(self.library, self.also)
        self.have = self.stock.cards()
        if self.judge is None:
            self.judge = showcase_core.Judge(self.library, self.have)
        elif self.judge.have != self.have:
            self.judge.have = self.have
            self.judge.redraw()

    def left_out(self) -> dict[str, str]:
        return dict(self.stock.left_out)

    def fetch(self) -> None:
        self._halt.run([sys.executable, str(ROOT / "tools" / "showcase_headlines.py"), "--also", *sorted(self.also)], self._notify)
        self.use(self.also)
        self._notify(f"{sum(len(pool.rows) for pool in self.stock.pools)} headlines are fit for a public picture.")

    # -- slides --------------------------------------------------------------------------------------------------------

    def propose(self, count: int, taken: Sequence[showcase_core.Slide], refused: Sequence[str], show: int) -> list:
        """``count`` slides, the first ``show`` of them in the order of a show."""
        seed = random.randrange(1 << 30)
        layouts = showcase_core.default_layouts(self.library, count, random.Random(seed))
        history = [*showcase_core.past_shows()[:3], {"slides": [{"slide": {
            "wallpaper": path, "theme": "", "mode": "", "preset": "", "layout": ""}} for path in refused]}]
        return showcase_core.propose(self.library, layouts, have=self.have, seed=seed, history=history, taken=taken,
                                     judge=self.judge, look=showcase_core.Looks(self.library, self._look), show=show,
                                     stopped=self._halt.asked)

    def _look(self, preset, recording: str, seconds: Sequence[float], world) -> None:
        self._draw("--moments", f"{preset.mode}/{preset.variant}", "--recording", recording, "--world", str(world), "--at",
                   *(f"{second:g}" for second in seconds))

    def alternatives(self, slide, part: str, taken: Sequence[showcase_core.Slide]) -> list:
        return showcase_core.alternatives(self.judge, slide, part, taken=taken)

    @staticmethod
    def wallpapers(paths: Sequence[str]) -> Iterable[Drawn]:
        """Wallpapers by themselves, each with its name; one that is gone keeps its name."""
        from PIL import Image

        for path in paths:
            try:
                with Image.open(path) as image:
                    image.draft("RGB", (TILE.width() * 2, TILE.height() * 2))
                    small = image.convert("RGB")
                    small.thumbnail((TILE.width() * 2, TILE.height() * 2))
                    picture = _qimage(small)
            except OSError:
                picture = QImage()
            yield Drawn(path, picture, f"{Path(path).name}\n{Path(path).parent.name}")

    def modes(self) -> list[tuple[str, str]]:
        """The Visualizers: (id, name)."""
        return [(mode, mode_name(mode)) for mode in dict.fromkeys(mode for mode, _ in self.library.presets)]

    def presets(self, slide, mode: str) -> Iterable[Drawn]:
        """``slide`` with every preset of ``mode``, each with the preset's own picture."""
        for preset in self.library.presets.values():
            if preset.mode == mode:
                yield Drawn(slide.showing(mode, preset.variant),
                            QImage(str(preset.picture)) if preset.picture else QImage(),
                            f"{preset.label}\n{showcase_previews.SECONDS:g} s in")

    def recordings(self) -> list[str]:
        """Every recording's name, the one a slide starts with first."""
        found = list(showcase_previews.recordings())
        return sorted(found, key=lambda name: name != showcase_previews.DEFAULT_RECORDING)

    @staticmethod
    def _own_moment(slide) -> bool:
        return bool(slide.recording) or slide.seconds != showcase_previews.SECONDS

    def _moments(self, slide) -> list[tuple[float, Path]]:
        """The seconds round the slide's with their pictures, drawn for the slide's own card where one lacks."""
        world = showcase_core.hero_world(self.library, slide)
        row = showcase_previews.moments(self.library.presets[slide.mode, slide.preset].case, slide.recording, slide.seconds,
                                        world)
        case = self.library.presets[slide.mode, slide.preset].case
        if not all(showcase_previews.is_drawn(case, path) for _second, path in row):
            self._notify(f"drawing the seconds round {slide.seconds:g} of {slide.recording or 'the usual recording'} ...")
            self._draw("--moments", f"{slide.mode}/{slide.preset}", "--recording", slide.recording, "--seconds",
                       f"{slide.seconds:g}", "--world", str(world))
        return row

    def moments(self, slide) -> Iterable[Drawn]:
        """The seconds round the slide's own; the fullest picture is marked, choosing stays with the operator."""
        row = self._moments(slide)
        there = [(second, path) for second, path in row if path.is_file()]
        fullest = max(there, key=lambda entry: showcase_previews.fullness(entry[1]), default=(None, None))[0]
        for second, path in there:
            yield Drawn(dataclasses.replace(slide, seconds=second, moved=""), QImage(str(path)),
                        f"{second:g} s in{' (now)' if abs(second - slide.seconds) < 0.05 else ''}\n"
                        f"{'the liveliest of them' if second == fullest else ''}")

    def picture(self, slide) -> QImage:
        """The slide from its parts; its Visualizer is drawn for it where the usual picture would not do: at a second of
        its own, or where it stands on the wallpaper without a card."""
        preset = self.library.presets[slide.mode, slide.preset]
        if self._own_moment(slide) or showcase_previews.stands_free(slide.mode):
            world = showcase_core.hero_world(self.library, slide)
            if not showcase_previews.is_drawn(preset.case, showcase_previews.picture_path(
                    preset.case, slide.recording, slide.seconds, world)):
                self._look(preset, slide.recording, [slide.seconds], world)
        return _qimage(showcase_core.thumbnail(self.library, slide, self.have))

    def caption(self, slide) -> str:
        """What a slide is made of, and what the tool did to it on its own."""
        from core.settings.widget_family_catalog import get_widget_member_label

        theme, preset = self.library.themes.get(slide.theme), self.library.presets.get((slide.mode, slide.preset))
        place = "display-wide" if slide.wide else f"layout {slide.layout}{', mirrored' if slide.mirror else ''}"
        said = []
        if slide.moved:
            said.append(f"moved to {slide.seconds:g} s: {slide.moved} at {showcase_previews.SECONDS:g} s")
        elif self._own_moment(slide):
            said.append(f"{slide.seconds:g} s in")
        if slide.without:
            said.append(f"without {', '.join(map(get_widget_member_label, slide.without))}")
        crossing = () if slide.wide else self.judge.arrangement(slide).in_the_way
        if crossing:
            said.append(f"{', '.join(map(get_widget_member_label, crossing))} left out: on another card in this layout")
        if self.judge.refused(slide):
            said.append("a card is on the subject")
        boxes = self.judge.subjects.of(slide.wallpaper)
        if showcase_subjects.written(boxes):
            said.append("writing on the wallpaper")
        if boxes is None:
            said.append("nobody marked its subject yet")
        if preset is not None and preset.wanders:
            said.append("its colours wander: the show's may be others")
        return (f"{mode_name(slide.mode)}: {preset.label if preset else slide.preset}\n"
                + " · ".join([theme.name if theme else slide.theme, place]) + "\n" + " · ".join(said)).strip()

    def usable(self, slide) -> bool:
        """Whether a remembered slide can still be made."""
        try:
            showcase_core.check_slides(self.library, [slide])
        except showcase_core.ShowcaseError:
            return False
        return True

    # -- the wallpaper's subject ---------------------------------------------------------------------------------------

    def subject(self, slide) -> tuple[QImage, list, list]:
        """The slide's wallpaper as a display shows it, its boxes, and the cards that stand over it."""
        import numpy as np
        from PIL import Image

        with Image.open(slide.wallpaper) as image:
            picture = _qimage(Image.fromarray(np.asarray(showcase_match._shown(image, (1280, 720)))))
        cards = [] if slide.wide else [rect for _card, rect in showcase_core.arrange(
            self.library, slide.layout, slide.mode, mirror=slide.mirror, have=self.have, without=slide.without).rects]
        return picture, list(self.judge.subjects.of(slide.wallpaper) or ()), cards

    def mark(self, slide, boxes: Sequence) -> None:
        self.judge.subjects.put(slide.wallpaper, boxes)
        self.judge.subjects.save()
        self.judge.redraw()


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
            for answer in self._ask(self._showcase) or ():
                if self.isInterruptionRequested():
                    return
                if not isinstance(answer, Drawn):
                    answer = Drawn(answer, self._showcase.picture(answer), self._showcase.caption(answer))
                self.drawn.emit(self._number, *answer)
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
        _end(self._process)


class _Maker(QGroupBox):
    """The last step of a page: its button, what the process says, the finished files and their ready lines."""

    settled = Signal()

    def __init__(self, title: str, button: str, *options: QHBoxLayout | QWidget) -> None:
        super().__init__(title)
        self.finished: list[Path] = []
        self.image_lines: list[str] = []
        self._making: _Making | None = None
        rows = QVBoxLayout(self)
        line = QHBoxLayout()
        line.setSpacing(8)
        for option in options:
            if isinstance(option, QWidget):
                line.addWidget(option, 0, Qt.AlignmentFlag.AlignVCenter)
            else:
                line.addLayout(option)
            line.addSpacing(APART - line.spacing())
        if len(options) > 3:                                  # a row of their own
            line.addStretch(1)
            rows.addLayout(line)
            line = QHBoxLayout()
            line.setSpacing(8)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(13)
        policy = self.progress.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.progress.setSizePolicy(policy)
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
        self.log.textChanged.connect(self._fit_log)
        rows.addWidget(self.log)
        self._fit_log()

    def _fit_log(self) -> None:
        """Nothing is said: no log; else as high as its lines, at most five of them."""
        said = 0 if self.log.document().isEmpty() else self.log.blockCount()
        self.log.setVisible(said > 0)
        frame = 2 * self.log.document().documentMargin() + 14
        self.log.setFixedHeight(round(min(max(said, 1), 5) * QFontMetrics(self.log.font()).lineSpacing() + frame))

    def running(self) -> bool:
        return self._making is not None and self._making.isRunning()

    def settle(self, *, ready: bool, working: bool = False) -> None:
        self.make_btn.setEnabled(ready and not self.running())
        self.cancel_btn.setEnabled(self.running())
        self.copy_btn.setEnabled(bool(self.image_lines))
        self.open_btn.setEnabled(bool(self.finished))
        busy = working or self.running()
        self.progress.setVisible(busy)
        self.progress.setRange(0, 0 if busy else 100)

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

    def resize(self, size: QSize) -> None:
        self._size = size

    def sizeHint(self, _option, _index: QModelIndex) -> QSize:
        return QSize(self._size.width() + MARGIN, self._size.height() + CAPTION_HEIGHT + MARGIN)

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
            shown = picture.size().scaled(face.size(), Qt.AspectRatioMode.KeepAspectRatio)
            painter.drawPixmap(QStyle.alignedRect(Qt.LayoutDirection.LeftToRight, Qt.AlignmentFlag.AlignCenter, shown, face),
                               picture)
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
        for number, line in enumerate(lines[:3]):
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
        self.setWrapping(True)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._least = size
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)   # its room is kept: the rows never jump
        if ticks:
            self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def resizeEvent(self, event) -> None:
        """The pictures are as large as fills the row, never smaller than the size this list was made for."""
        room = self.viewport().width() - 2
        beside = max(1, room // (self._least.width() + MARGIN))
        width = max(self._least.width() // 2, room // beside - MARGIN)
        self._tile.resize(QSize(width, round(width * 9 / 16)))
        super().resizeEvent(event)
        self.scheduleDelayedItemsLayout()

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
        item.setData(PICTURE, QPixmap.fromImage(picture) if not picture.isNull() else None)
        _Tiles.explain(item)

    @staticmethod
    def explain(item: QListWidgetItem) -> None:
        slide = item.data(SLIDE)
        wallpaper = slide if isinstance(slide, str) else getattr(slide, "wallpaper", "")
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

    said = Signal(str)

    def __init__(self, *, make: Callable[[Callable[[str], None], Halt], Any] = Showcase, memory: Path | None = None) -> None:
        super().__init__()
        self._make = make
        self._halt = Halt()
        self._row = False                                 # the work fills the row under the panel: anything may end it
        self._next: Callable[[], None] | None = None      # what was pressed meanwhile, done as soon as it has ended
        self._memory = memory or artifact_paths.EVIDENCE_ROOT / "media" / "showcase" / "page.json"
        self._showcase: Any = None
        self._work: _Work | None = None
        self._number = 0
        self._target: Callable[[Any, QImage, str], None] | None = None
        self._afterwards: Callable[[], None] | None = None
        self._awaited: dict[Any, bool] = {}               # slides of last time that are not back (yet)
        self._stored = self._read_memory()
        self.refused: list[str] = list(self._stored.get("refused", ()))
        self._extras: dict[str, QCheckBox] = {}
        self._whole = True
        self._allowing = False                            # the row under the panel shows refused wallpapers
        self._build()

    # -- the page ------------------------------------------------------------------------------------------------------

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(8)
        upper = QHBoxLayout()
        upper.setSpacing(10)
        upper.addWidget(self._slides_box(), 1)
        upper.addWidget(self._chosen_box())
        outer.addLayout(upper, 1)

        self.name = QLineEdit(str(self._stored.get("name", "release")))
        self.name.setMaximumWidth(200)
        self.hold = QSpinBox()
        self.hold.setRange(1000, 10000)
        self.hold.setSingleStep(250)
        self.hold.setSuffix(" ms")
        self.hold.setValue(int(self._stored.get("hold_ms", 3000)))
        self.maker = _Maker("3  ·  THE SHOW", "Make the show", _setting("Name", self.name), _setting("Hold each slide", self.hold))
        self.maker.make_btn.clicked.connect(self.make_show)
        self.maker.settled.connect(self._settle)
        self.said.connect(self.maker.say)
        self.maker.layout().insertLayout(0, self._text_row())
        outer.addWidget(self.maker)
        self._settle()

    def _slides_box(self) -> QGroupBox:
        box = QGroupBox("1  ·  SLIDES")
        rows = QVBoxLayout(box)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.count = QSpinBox()
        self.count.setRange(2, 13)
        self.count.setValue(int(self._stored.get("count", 10)))
        head.addLayout(_setting("Slides in the show", self.count))
        head.addSpacing(APART - head.spacing())
        self.propose_btn = QPushButton("Propose a show")
        self.propose_btn.clicked.connect(lambda: self.propose())
        self.more_btn = QPushButton("Propose four more")
        self.more_btn.clicked.connect(lambda: self.propose(more=4))
        self.state = QLabel("")
        self.state.setObjectName("muted")
        self.stop_btn = self._stop_button("Ends the drawing; the slides found so far stay")
        for widget in (self.propose_btn, self.more_btn, self.stop_btn):
            head.addWidget(widget)
        head.addWidget(self.state, 1)
        rows.addLayout(head)
        self.slides = _Tiles(TILE, ticks=True)
        self.slides.currentItemChanged.connect(lambda *_items: self._chosen())
        self.slides.changed.connect(self._remember)
        hint = QLabel("Click a number to leave a slide out · Drag to order (Alt+←/→ moves too) · Drawn from their parts; "
                      "the show itself is the real saver")
        hint.setObjectName("muted")
        listed = QWidget()
        column = QVBoxLayout(listed)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.slides, 1)
        column.addWidget(hint)
        self.editor = SubjectEditor()
        self.editor.done.connect(self._marked)
        self.editor.left.connect(self._leave_editor)
        self.stage = QStackedWidget()
        self.stage.addWidget(listed)
        self.stage.addWidget(self.editor)
        rows.addWidget(self.stage, 1)
        return box

    def _chosen_box(self) -> QGroupBox:
        box = QGroupBox("2  ·  THE CHOSEN SLIDE")
        box.setFixedWidth(2 * (SMALL_TILE.width() + 14) + 80)    # two tiles beside each other, and the scroll bar
        rows = QVBoxLayout(box)
        form = QGridLayout()
        form.setColumnStretch(1, 1)
        self.mode = QComboBox()
        self.mode.setToolTip("Which Visualizer the slide shows; its presets appear below, each with its picture")
        self.mode.activated.connect(lambda _row: self.show_presets())
        self.presets_btn = QPushButton("Its presets")
        self.presets_btn.setToolTip("Every preset of this Visualizer with its picture")
        self.presets_btn.clicked.connect(self.show_presets)
        self.recording = _recording_box()
        self.recording.activated.connect(lambda _row: self._moment_changed())
        self.seconds = _seconds_box()
        self.seconds.valueChanged.connect(lambda _value: self._moment_changed())
        self.moment_btn = QPushButton("Try another moment")
        self.moment_btn.setToolTip("Small pictures of the seconds round this one; a click takes one")
        self.moment_btn.clicked.connect(self.show_moments)
        for number, (name, widgets) in enumerate((("Visualizer", (self.mode, self.presets_btn)), ("Recording", (self.recording,)),
                                                  ("Seconds in", (self.seconds, self.moment_btn)))):
            form.addWidget(QLabel(name), number, 0, Qt.AlignmentFlag.AlignVCenter)
            line = QHBoxLayout()
            for widget in widgets:
                widget.setFixedHeight(FIELD)
                line.addWidget(widget, 1 if widget in (self.mode, self.recording, self.moment_btn) else 0)
            form.addLayout(line, number, 1)
        rows.addLayout(form)
        grid = QGridLayout()                                  # twelve narrow columns: rows of two and of three buttons
        self.part_btns: dict[str, QPushButton] = {}
        for part, label in PART_BUTTONS:
            button = self.part_btns[part] = QPushButton(label)
            button.clicked.connect(lambda _checked=False, part=part: self.show_alternatives(part))
        self.part_btns["cards"].setToolTip("The same slide with one card more or one less")
        for number, button in enumerate(list(self.part_btns.values())[:4]):
            grid.addWidget(button, number // 2, number % 2 * 6, 1, 6)
        self.mirror_btn = QPushButton("Mirror")
        self.mirror_btn.setToolTip("The same arrangement with left and right exchanged")
        self.mirror_btn.clicked.connect(self.mirror)
        self.mark_btn = QPushButton("Mark the subject")
        self.mark_btn.setToolTip("Draw boxes round faces and figures of the wallpaper: no card covers them again")
        self.mark_btn.clicked.connect(self.mark_subject)
        for column, button in enumerate((self.part_btns["cards"], self.mirror_btn, self.mark_btn)):
            grid.addWidget(button, 2, column * 4, 1, 4)
        rows.addLayout(grid)
        rows.addSpacing(8)
        self.never_btn = QPushButton("Never this wallpaper")
        self.never_btn.setToolTip("Takes the slide out; no show is proposed with its wallpaper again until you allow it")
        self.never_btn.clicked.connect(self.never_again)
        self.allow_btn = QPushButton()
        self.allow_btn.setToolTip("Shows the wallpapers you never want; a click on one allows it again")
        self.allow_btn.clicked.connect(self.show_refused)
        line = QHBoxLayout()
        for button in (self.never_btn, self.allow_btn):
            button.setObjectName("quiet")
            line.addWidget(button, 1)
        rows.addLayout(line)
        self.offer = QLabel("")
        self.offer.setObjectName("muted")
        self.enough_btn = self._stop_button("Ends the drawing of the rest; a click on a picture takes it at once")
        line = QHBoxLayout()
        line.addWidget(self.offer, 1)
        line.addWidget(self.enough_btn)
        rows.addLayout(line)
        self.others = _Tiles(SMALL_TILE, ticks=False)
        self.others.itemClicked.connect(lambda item: self._allow(item) if self._allowing else self._take(item))
        rows.addWidget(self.others, 1)
        return box

    def _stop_button(self, says: str) -> QPushButton:
        """A Stop that is there only while there is something to stop, and keeps its place."""
        button = QPushButton("Stop")
        button.setToolTip(says)
        policy = button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        button.setSizePolicy(policy)
        button.clicked.connect(self.stop)
        return button

    def _text_row(self) -> QHBoxLayout:
        """What the cards may say: the sources left out of a public picture, each with a tick, and the one fetch."""
        self.extras_row = QHBoxLayout()
        self.extras_row.setSpacing(APART)
        self.fetch_btn = QPushButton("Fetch fresh headlines")
        self.fetch_btn.setToolTip("Reads the gaming, tech and anime feeds chosen in the app once, into this tool's own folder")
        self.fetch_btn.clicked.connect(self.fetch)
        self.extras_label = QLabel("Cards show gaming, tech and anime news")
        self.extras_label.setObjectName("muted")
        self.extras_row.addWidget(self.fetch_btn)
        self.extras_row.addWidget(self.extras_label)
        self.extras_row.addStretch(1)
        return self.extras_row

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._showcase is None and not self._busy():       # reading every wallpaper waits for the page to be opened
            self._bring_back()

    def _asking(self) -> bool:
        return self._work is not None and self._work.isRunning()

    def _busy(self) -> bool:
        return self.maker.running() or self._asking()

    def _later(self, action: Callable[[], None]) -> bool:
        """Whether ``action`` cannot be done now. While only a row of pictures is being drawn, that ends and ``action``
        follows at once; other work is not disturbed."""
        if self._asking() and self._row and not self.maker.running():
            self._next = action
            self.stop()
            return True
        return self._busy()

    def stop(self) -> None:
        """End the drawing. A row keeps the pictures it has; a proposal shows the slides it has found."""
        if self._asking():
            if self._row:
                self._work.requestInterruption()
                self._target = None
            self._halt.ask()

    def _slide(self):
        item = self.slides.currentItem()
        return None if item is None else item.data(SLIDE)

    def _settle(self) -> None:
        """What can be pressed now, and how many slides the show has."""
        asking = self._asking()
        free, slide = (not self._busy() or asking and self._row) and self.stage.currentIndex() == 0, self._slide()
        self.stop_btn.setVisible(asking and not self._row)
        self.enough_btn.setVisible(asking and self._row)
        kept = len(self.slides.slides(kept_only=True))
        for button in (self.propose_btn, self.more_btn):
            button.setEnabled(free)
        for widget in (*self.part_btns.values(), self.never_btn, self.mark_btn, self.mode, self.presets_btn, self.recording,
                       self.seconds, self.moment_btn):
            widget.setEnabled(free and slide is not None)
        for button in (self.mirror_btn, self.part_btns["cards"]):
            button.setEnabled(free and slide is not None and not slide.wide)
        self.allow_btn.setText(f"Allow one again ({len(self.refused)})" if self.refused else "Allow one again")
        self.allow_btn.setEnabled(free and bool(self.refused))
        for widget in (self.fetch_btn, *self._extras.values()):
            widget.setEnabled(free and self._showcase is not None)
        self.maker.settle(ready=free and 2 <= kept <= self.count.maximum(), working=asking)
        self.state.setText(f"{kept} of {self.slides.count()} are in the show" if self.slides.count() else "")

    # -- questions to the core -----------------------------------------------------------------------------------------

    def _ask(self, question: Callable[[Any], Iterable | None], receive: Callable[[Any, QImage, str], None] | None = None,
             afterwards: Callable[[], None] | None = None, *, row: bool = False) -> None:
        """``row``: the answers only fill the row under the panel, so whatever is pressed next may end it."""
        if self._busy():
            return
        self._halt.begin()
        self._row = row
        self._number += 1
        self._target, self._afterwards = receive, afterwards
        self._work = _Work(self._number, self._showcase, lambda _said: self._make(self.said.emit, self._halt), question)
        self._work.opened.connect(self._opened)
        self._work.drawn.connect(self._drawn)
        self._work.failed.connect(self.maker.say)
        self._work.finished.connect(self._answered)
        self._work.start()
        self._settle()

    def _opened(self, showcase) -> None:
        self._showcase = showcase
        with QSignalBlocker(self.mode), QSignalBlocker(self.recording):
            for mode, label in showcase.modes():
                self.mode.addItem(label, mode)
            self.recording.addItems(showcase.recordings())
        self._show_extras()
        self._chosen()

    def _drawn(self, number: int, slide, picture: QImage, caption: str) -> None:
        if number == self._number and self._target is not None:
            self._target(slide, picture, caption)

    def _answered(self) -> None:
        self._settle()
        done, self._afterwards = self._afterwards, None
        if done is not None:
            done()
        follows, self._next = self._next, None
        if follows is not None:
            follows()

    def _bring_back(self) -> None:
        """The slides of last time, as they were left; the first time a fresh proposal."""
        rows, also = self._stored.get("slides", ()), list(self._stored.get("also", ()))
        if not rows:
            self.propose()
            return
        self._awaited = {showcase_core.Slide.from_json(row): bool(row.get("kept", True)) for row in rows}
        awaited = dict(self._awaited)

        def ask(showcase):
            showcase.use(also)
            return [slide for slide in awaited if showcase.usable(slide)]

        def receive(slide, picture, caption):
            self.slides.add(slide, picture, caption, self._awaited.pop(slide))

        self._ask(ask, receive)

    def propose(self, *, more: int = 0) -> None:
        if self._later(lambda: self.propose(more=more)):
            return
        taken = self.slides.slides() if more else []
        count = more or round(self.count.value() * SPARE)
        wanted = self.count.value()
        if not more:
            self.slides.clear()
            self._offer("")
            self._awaited.clear()

        def receive(slide, picture, caption):
            self.slides.add(slide, picture, caption, len(self.slides.slides(kept_only=True)) < wanted)
            self._remember()

        refused = list(self.refused)
        self._ask(lambda showcase: showcase.propose(count, taken, refused, 0 if more else wanted), receive)

    # -- the chosen slide ----------------------------------------------------------------------------------------------

    def _offer(self, what: str, *, whole: bool = True, allowing: bool = False) -> None:
        """Clear the row for ``what``; ``whole``: its pictures are whole slides, not the Visualizer alone; ``allowing``:
        they are wallpapers one never wanted to see again."""
        self._whole, self._allowing = whole, allowing
        self.others.clear()
        self.offer.setText(what)

    def show_alternatives(self, part: str) -> None:
        slide = self._slide()
        if slide is None or self._later(lambda: self.show_alternatives(part)):
            return
        taken = self.slides.slides()
        self._offer("One card more or one less · click one to take it" if part == "cards" else
                    f"{dict(PART_BUTTONS)[part]}: the best matches first · click one")
        self._ask(lambda showcase: showcase.alternatives(slide, part, taken), self.others.add, row=True)

    def show_presets(self) -> None:
        slide, mode = self._slide(), self.mode.currentData()
        if slide is None or mode is None or self._later(self.show_presets):
            return
        self._offer(f"{self.mode.currentText()}'s presets · click one to take it", whole=False)
        self._ask(lambda showcase: showcase.presets(slide, mode), self.others.add, row=True)

    def show_moments(self) -> None:
        slide = self._slide()
        if slide is None or self._later(self.show_moments):
            return
        self._offer("The seconds round this one · click one to take it", whole=False)
        self._ask(lambda showcase: showcase.moments(slide), self.others.add, row=True)

    def _moment_changed(self) -> None:
        item, slide = self.slides.currentItem(), self._slide()
        if item is None or self._later(self._moment_changed):
            return
        usual = self.recording.itemText(0)
        name = self.recording.currentText()
        self._redraw(item, dataclasses.replace(slide, recording="" if name == usual else name,
                                               seconds=round(self.seconds.value(), 1), moved=""))

    def mirror(self) -> None:
        item = self.slides.currentItem()
        if item is not None and not self._later(self.mirror):
            slide = item.data(SLIDE)
            self._redraw(item, dataclasses.replace(slide, mirror=not slide.mirror))

    def _redraw(self, item: QListWidgetItem, slide) -> None:
        def receive(slide, picture, caption):
            self.slides.fill(item, slide, picture, caption)
            self._remember()

        self._ask(lambda _showcase: [slide], receive, self._show_choice)

    def _take(self, other: QListWidgetItem) -> None:
        """The alternative takes the chosen slide's place; the old one stands in the row, so it can be taken back."""
        item = self.slides.currentItem()
        if item is None or self._later(lambda: self._take(other)):
            return
        if not self._whole:
            self._redraw(item, other.data(SLIDE))
            return
        for role in (SLIDE, CAPTION, PICTURE):
            mine, theirs = item.data(role), other.data(role)
            item.setData(role, theirs)
            other.setData(role, mine)
        for changed in (item, other):
            _Tiles.explain(changed)
        self._remember()
        self._show_choice()

    def never_again(self) -> None:
        item = self.slides.currentItem()
        if item is None or self._later(self.never_again):
            return
        wallpaper = item.data(SLIDE).wallpaper
        if wallpaper not in self.refused:
            self.refused.append(wallpaper)
        self.slides.takeItem(self.slides.row(item))
        self._offer(f"{Path(wallpaper).name} is not proposed again · \"Allow one again\" undoes it")
        self._remember()

    def show_refused(self) -> None:
        if not self.refused or self._later(self.show_refused):
            return
        refused = list(reversed(self.refused))
        self._offer("Wallpapers you never want · click one to allow it again", allowing=True)
        self._ask(lambda showcase: showcase.wallpapers(refused), self.others.add, row=True)

    def _allow(self, item: QListWidgetItem) -> None:
        self.refused = [path for path in self.refused if path != item.data(SLIDE)]
        self.others.takeItem(self.others.row(item))
        self._remember()

    def _chosen(self) -> None:
        if self._asking() and self._row:                      # that row was for the slide chosen before
            self._next = None
            self.stop()
        if not self._busy() or self._row:
            self._offer("")
        self._show_choice()
        self._settle()

    def _show_choice(self) -> None:
        """The panel says what the chosen slide is made of."""
        slide = self._slide()
        if slide is None:
            return
        with QSignalBlocker(self.mode), QSignalBlocker(self.recording), QSignalBlocker(self.seconds):
            self.mode.setCurrentIndex(self.mode.findData(slide.mode))
            self.recording.setCurrentIndex(max(0, self.recording.findText(slide.recording)))
            self.seconds.setValue(slide.seconds)

    # -- the wallpaper's subject ---------------------------------------------------------------------------------------

    def mark_subject(self) -> None:
        slide = self._slide()
        if slide is None or self._later(self.mark_subject):
            return
        self._ask(lambda showcase: [Drawn(showcase.subject(slide), QImage(), "")],
                  lambda found, _picture, _caption: self._open_editor(*found))

    def _open_editor(self, picture: QImage, boxes: list, cards: list) -> None:
        self.stage.setCurrentIndex(1)
        self.editor.open(picture, boxes, cards)

    def _leave_editor(self) -> None:
        self.stage.setCurrentIndex(0)
        self._settle()

    def _marked(self, boxes: list) -> None:
        self._leave_editor()
        item, slide = self.slides.currentItem(), self._slide()
        if item is None:
            return

        def ask(showcase):
            showcase.mark(slide, boxes)
            return [slide]

        self._ask(ask, lambda slide, picture, caption: self.slides.fill(item, slide, picture, caption))

    # -- the text on the cards -----------------------------------------------------------------------------------------

    def also(self) -> list[str]:
        """The keys of the ticked sources; before the page has asked what there is, last time's."""
        if self._showcase is None:
            return list(self._stored.get("also", ()))
        return [key for key, box in self._extras.items() if box.isChecked()]

    def _show_extras(self) -> None:
        ticked = set(self._stored.get("also", ())) | {key for key, box in self._extras.items() if box.isChecked()}
        for key, label in self._showcase.left_out().items():
            if key in self._extras:
                continue
            box = self._extras[key] = QCheckBox(label)
            box.setToolTip("Left out of public pictures; ticked, its card and headlines are used too")
            box.setChecked(key in ticked)
            box.toggled.connect(lambda _on: self._use_extras())
            self.extras_row.insertWidget(self.extras_row.count() - 1, box)
        self.extras_label.setText("Cards show gaming, tech and anime news and r/games. Also show:" if self._extras
                                  else "Cards show gaming, tech and anime news")

    def _use_extras(self) -> None:
        self._remember()
        if self._later(self._use_extras):
            return
        also = self.also()
        self._ask(lambda showcase: showcase.use(also))

    def fetch(self) -> None:
        if self._showcase is None or self._later(self.fetch):
            return
        self._ask(lambda showcase: showcase.fetch(), afterwards=self._show_extras)

    # -- making the show -----------------------------------------------------------------------------------------------

    def command(self, shots: Path) -> list[str]:
        return [sys.executable, str(ROOT / "tools" / "showcase_core.py"), "make", "--shots", str(shots), "--label",
                self.name.text().strip() or "release", "--webp", "--hold-ms", str(self.hold.value()),
                *(["--also", *self.also()] if self.also() else [])]

    def make_show(self) -> None:
        slides = self.slides.slides(kept_only=True)
        if len(slides) < 2 or self._later(self.make_show):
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
        self._next = None
        if self._work is not None:
            self._work.requestInterruption()
            self._halt.ask()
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
                        "refused": self.refused, "also": self.also(), "count": self.count.value(), "name": self.name.text(),
                        "hold_ms": self.hold.value()}
        self._memory.parent.mkdir(parents=True, exist_ok=True)
        self._memory.write_text(json.dumps(self._stored, indent=1), encoding="utf-8")
        self._settle()


def _recording_box() -> QComboBox:
    box = QComboBox()
    box.setToolTip("The music the Visualizer hears (logs/visualizer_recordings)")
    box.setMinimumContentsLength(16)
    return box


def _seconds_box() -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(1.0, 600.0)
    box.setDecimals(1)
    box.setSuffix(" s")
    box.setValue(showcase_previews.SECONDS)
    box.setKeyboardTracking(False)                            # a typed number counts when it is finished
    box.setToolTip("How far into the recording the picture is taken; the music starts some seconds before it")
    return box


class CloseUpsPage(QWidget):
    """Every preset that is new since the last release, ticked; ``find`` lists them (a stand-in in tests)."""

    def __init__(self, *, find: Callable[[Callable[[str], None]], Any] | None = None,
                 recordings: Callable[[], Iterable[str]] = showcase_previews.recordings) -> None:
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
        hint = QLabel("Click a number to leave one out · six seconds of recorded music each, closed to a loop, rendered "
                      "without a window")
        hint.setObjectName("muted")
        rows.addWidget(hint)
        outer.addWidget(presets, 1)
        self.behind = QComboBox()
        for label, value in (("A matching wallpaper, where one shows", "matching"), ("Usu's Underwater Lab", "lab"),
                             ("Plain dark grey", "grey")):
            self.behind.addItem(label, value)
        self.recording, self.seconds = _recording_box(), _seconds_box()
        self.recording.addItems(sorted(recordings(), key=lambda name: name != showcase_previews.DEFAULT_RECORDING))
        self.strongest = QCheckBox("Each one's strongest six seconds")
        self.strongest.setToolTip("Every preset is looked through once and shows where it is liveliest from beginning to end")
        self.strongest.setChecked(True)
        self.strongest.toggled.connect(lambda _on: self._settle())
        self.orbit = QCheckBox("Let the camera circle where a mode can")
        self.border = QCheckBox("SRPSS border")
        self.maker = _Maker("2  ·  THE CLOSE-UPS", "Make the close-ups", _setting("Behind them", self.behind),
                            _setting("Recording", self.recording), self.strongest, _setting("or from", self.seconds),
                            self.orbit, self.border)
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
        self.seconds.setEnabled(not self.strongest.isChecked())
        self.maker.settle(ready=not self._busy() and bool(self.presets.slides(kept_only=True)), working=self._busy())

    def command(self) -> list[str]:
        return [sys.executable, str(ROOT / "tools" / "showcase_closeups.py"), "make", "--behind", self.behind.currentData(),
                *(["--recording", self.recording.currentText()] if self.recording.currentText() else []),
                *([] if self.strongest.isChecked() else ["--seconds", f"{self.seconds.value():g}"]),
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
        return f"{preset.label}\n{mode_name(preset.mode)}"
