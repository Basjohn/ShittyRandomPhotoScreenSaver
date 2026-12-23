"""Where people are in a wallpaper: boxes round faces and figures, drawn once by hand, so no card lands on them.

A box is ``face`` or ``figure`` (a whole person, an animal, a sign that belongs to the scene: whatever a card would ruin) or
``writing`` (a web address, a title, somebody's signature: a wallpaper that has one is never proposed), in parts of the
picture as Fill shows it on a 16:9 display (0..1 from its top left corner). They are drawn with the mouse on Border
Studio's Showcase page and kept in one file beside the shows, ``.artifacts/evidence/media/showcase/subjects.json``: local,
never committed. A wallpaper is known by its file's name and size, so moving the folder keeps the boxes. One that was
looked at and has nobody in it is kept with no box, which is not the same as one nobody looked at.

``verdict`` is the rule for one arrangement: no card and no clock on a face; no clock on a figure; a figure stays more than
half visible and in one piece, so no head or feet look out between cards. ``tools/showcase_core.py`` never proposes what it
refuses, and ranks the rest by how much of the figures is left.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Iterable, Sequence

import numpy as np

from tools import artifact_paths

KINDS = ("face", "figure", "writing")
#: The rule's grid: cells across and down the display.
GRID = (192, 108)
#: Of a face, this share may lie under a card's rim (a box drawn by hand is not exact).
FACE_RIM = 0.02
#: Of a clock, this share may lie on a figure's box: its corners are empty.
CLOCK_RIM = 0.05
#: A figure shows at least this share of itself, and at most ``STRAY`` of it apart from the rest.
FIGURE_SHOWN, STRAY = 0.55, 0.08
#: Below this share of the display a figure without a face is a detail: it may be hidden, but not cut.
DETAIL = 0.02
#: This near to an edge a face counts as cut (a song's cover).
CUT = 0.02

Rect = tuple[float, float, float, float]           # left, top, width, height


@dataclass(frozen=True)
class Box:
    kind: str
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"a box is one of {KINDS}, not {self.kind!r}")
        if not (0.0 <= self.left < self.right <= 1.0 and 0.0 <= self.top < self.bottom <= 1.0):
            raise ValueError(f"not a box inside the picture: {self}")

    def as_json(self) -> list:
        return [self.kind, *(round(value, 4) for value in (self.left, self.top, self.right, self.bottom))]

    @property
    def area(self) -> float:
        return (self.right - self.left) * (self.bottom - self.top)

    def holds(self, other: "Box") -> bool:
        """Whether the middle of ``other`` lies in this box."""
        x, y = (other.left + other.right) / 2, (other.top + other.bottom) / 2
        return self.left <= x <= self.right and self.top <= y <= self.bottom


def store_path() -> Path:
    return artifact_paths.EVIDENCE_ROOT / "media" / "showcase" / "subjects.json"


class Subjects:
    """The boxes by wallpaper; ``of`` is None for one nobody looked at."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else store_path()
        self._rows: dict[str, tuple[Box, ...]] = {}
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        self._rows = {key: tuple(Box(*row) for row in rows) for key, rows in stored["wallpapers"].items()}

    @staticmethod
    def key(picture: str | Path) -> str:
        path = Path(picture)
        return f"{path.name}|{path.stat().st_size}"

    def of(self, picture: str | Path) -> tuple[Box, ...] | None:
        try:
            return self._rows.get(self.key(picture))
        except OSError:                                      # not there any more
            return None

    def put(self, picture: str | Path, boxes: Iterable[Box]) -> None:
        self._rows[self.key(picture)] = tuple(boxes)

    def __len__(self) -> int:
        return len(self._rows)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"wallpapers": {key: [box.as_json() for box in boxes] for key, boxes in sorted(self._rows.items())}},
                          indent=0, ensure_ascii=False)
        self.path.write_text(text + "\n", encoding="utf-8")


def _cells(left: float, top: float, right: float, bottom: float) -> tuple[slice, slice]:
    columns, rows = GRID
    return (slice(round(top * rows), max(round(top * rows) + 1, round(bottom * rows))),
            slice(round(left * columns), max(round(left * columns) + 1, round(right * columns))))


def _covered(rects: Iterable[Rect]) -> np.ndarray:
    hidden = np.zeros((GRID[1], GRID[0]), dtype=bool)
    for left, top, width, height in rects:
        hidden[_cells(max(0.0, left), max(0.0, top), min(1.0, left + width), min(1.0, top + height))] = True
    return hidden


def _pieces(shown: np.ndarray) -> list[np.ndarray]:
    """The connected parts of ``shown``, each as a mask of its own."""
    left, found = shown.copy(), []
    while left.any():
        piece = np.zeros_like(left)
        piece[np.unravel_index(int(np.argmax(left)), left.shape)] = True
        while True:
            grown = piece.copy()
            grown[1:] |= piece[:-1]
            grown[:-1] |= piece[1:]
            grown[:, 1:] |= piece[:, :-1]
            grown[:, :-1] |= piece[:, 1:]
            grown &= left
            if (grown == piece).all():
                break
            piece = grown
        found.append(piece)
        left &= ~piece
    return found


def written(boxes: Iterable[Box] | None) -> bool:
    return any(box.kind == "writing" for box in boxes or ())


def covered_share(rects: Iterable[Rect]) -> float:
    """How much of the display lies under these cards."""
    return float(_covered(rects).mean())


def free_share(boxes: Iterable[Box], rects: Iterable[Rect]) -> float:
    """How much of all faces and figures no card lies on: also for an arrangement ``verdict`` refuses."""
    subject = np.zeros((GRID[1], GRID[0]), dtype=bool)
    for box in boxes:
        if box.kind != "writing":
            subject[_cells(box.left, box.top, box.right, box.bottom)] = True
    return 1.0 - float(_covered(rects)[subject].mean()) if subject.any() else 1.0


def verdict(boxes: Sequence[Box], rects: Sequence[tuple[str, Rect]], clocks: Collection[str],
            glass: Collection[str] = ()) -> tuple[float, str]:
    """How much of the figures an arrangement leaves, 0..1, and what is wrong with it ("" when it may be used). ``glass``:
    cards one sees through, which hide nothing wholly (bars without a picture of their own behind them)."""
    cards = _covered(rect for card, rect in rects if card not in clocks)
    faces = [box for box in boxes if box.kind == "face"]
    everything = cards | _covered(rect for card, rect in rects if card in clocks)
    for face in faces:
        if everything[_cells(face.left, face.top, face.right, face.bottom)].mean() > FACE_RIM:
            return 0.0, "a card or the clock lies on a face"
    figures = [box for box in boxes if box.kind == "figure"]
    for card, rect in rects:
        if card not in clocks:
            continue
        own = _covered([rect])
        for figure in figures:
            at = _cells(figure.left, figure.top, figure.right, figure.bottom)
            if own[at].sum() > CLOCK_RIM * own.sum():
                return 0.0, "the clock lies on a figure"
    left, weight = 0.0, 0.0
    solid = _covered(rect for card, rect in rects if card not in clocks and card not in glass)
    for figure in figures:
        at = _cells(figure.left, figure.top, figure.right, figure.bottom)
        shown = ~cards[at]
        share = float(shown.mean())
        inside = [face for face in faces if figure.holds(face)]
        if figure.area < DETAIL and not inside and solid[at].mean() > 0.97:
            continue                                         # wholly behind a card: nothing of it looks out
        if share < FIGURE_SHOWN:
            return 0.0, "too little of a figure is left"
        whole = max((int(piece.sum()) for piece in _pieces(shown[::3, ::3])), default=0)
        if 1.0 - whole / max(1, int(shown[::3, ::3].sum())) > STRAY:
            return 0.0, "a figure is cut into pieces"
        left += share * figure.area
        weight += figure.area
    return (left / weight if weight else 1.0), ""
