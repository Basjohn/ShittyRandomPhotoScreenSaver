"""Which wallpaper, theme and Visualizer preset belong together, and where a wallpaper leaves room.

Plain colour arithmetic on small copies of the pictures; no model, no dependency beyond NumPy and Pillow.

**Colours.** Every colour is taken to OKLab, where equal distances look equally different. A picture's ``Colours`` are its
hue profile (36 bins of ten degrees, each pixel counted by how colourful it is, softened over its neighbours), its mean
colourfulness and its mean lightness. A theme's come from the colours its cards draw (surface, border, header, accent), a
preset's from its picture (``tools/showcase_previews.py``). ``agreement`` compares two: how much of the two hue profiles
is common, or, worth less, how much of one is opposite the other (the accent that sets a picture off). The less colourful
of the two decides how much hue counts at all: against a grey wallpaper every theme is merely acceptable.

**Room.** ``subject_map`` marks what the eye goes to in a wallpaper: where a small patch differs from the picture's mean
colour and where there is fine detail, both compared with the rest of the picture, with a mild preference for the middle.
``covered`` is the share of that which an arrangement's cards would hide. A figure is ruined by a card over its head far
more than by one over its feet, so ``head_map`` keeps the upper end of the subject alone and ``room`` counts it for more
than half; a subject that runs out of the picture's top edge (a body without a head) costs room too. An arrangement may
be used mirrored (every card at the same distance from the other side), so the cards can go where the subject is not.

**Taste.** ``taste_cost`` is how far a theme's cards are from the lightness of the themes the operator has starred: pale
cards over a dark picture match by hue and still are not what they choose.

``tools/showcase_core.py`` (``propose``) adds it up over every wallpaper, theme and preset; ``WEIGHTS`` says what counts
how much.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import numpy as np

HUES = 36
#: A mean chroma from here on counts as fully colourful.
FULL_CHROMA = 0.075
#: How much an opposite hue is worth against a shared one.
OPPOSITE = 0.62
WEIGHTS = {"wallpaper_preset": 1.0, "wallpaper_theme": 0.85, "theme_preset": 0.65, "room": 2.4, "taste": 1.3,
           "wide_edge": 0.9}
#: What a theme's cards draw, and how much of the card each colour is.
THEME_PARTS = {"card.background": 0.40, "card.border": 0.20, "header.fill": 0.12, "widget.accent": 0.18,
               "media.progress.fill": 0.10}
MAP_SIZE = (48, 27)
#: Of ``room``: the head's share against the whole subject's, and what a subject cut off at the top costs.
HEAD, CUT_OFF = 0.55, 0.45
#: Cards this much lighter or darker than the starred ones are still to the operator's taste.
TASTE_MARGIN = 0.06


@dataclass(frozen=True)
class Colours:
    hues: tuple[float, ...]        # sums to 1 (0 everywhere for a grey picture)
    chroma: float
    light: float

    def as_json(self) -> dict:
        return {"hues": [round(value, 5) for value in self.hues], "chroma": round(self.chroma, 5),
                "light": round(self.light, 5)}

    @classmethod
    def from_json(cls, stored: Mapping) -> "Colours":
        return cls(tuple(stored["hues"]), float(stored["chroma"]), float(stored["light"]))


def oklab(rgb: np.ndarray) -> np.ndarray:
    """sRGB bytes (or 0..255 floats), last axis RGB, as OKLab."""
    value = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4)
    cone = np.cbrt(linear @ np.array([[0.4122214708, 0.2119034982, 0.0883024619],
                                      [0.5363325363, 0.6806995451, 0.2817188376],
                                      [0.0514459929, 0.1073969566, 0.6299787005]]))
    return cone @ np.array([[0.2104542553, 1.9779984951, 0.0259040371],
                            [0.7936177850, -2.4285922050, 0.7827717662],
                            [-0.0040720468, 0.4505937099, -0.8086757660]])


def colours_of(rgb: np.ndarray, weights: np.ndarray | None = None) -> Colours:
    lab = oklab(np.asarray(rgb).reshape(-1, 3))
    share = np.ones(len(lab)) if weights is None else np.asarray(weights, dtype=np.float64).reshape(-1)
    share = share / share.sum()
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = np.mod(np.degrees(np.arctan2(lab[:, 2], lab[:, 1])), 360.0)
    # A faint tint is no hue: only what is clearly coloured counts, and strong colour counts more than its area.
    count = share * np.clip(chroma - 0.015, 0.0, None)
    profile = np.bincount((hue / (360.0 / HUES)).astype(int) % HUES, weights=count, minlength=HUES)
    softened = sum(np.roll(profile, step) * part for step, part in ((-2, .1), (-1, .22), (0, .36), (1, .22), (2, .1)))
    total = softened.sum()
    return Colours(tuple((softened / total if total > 0 else softened).tolist()), float((share * chroma).sum()),
                   float((share * lab[:, 0]).sum()))


def theme_colours(document: Mapping) -> Colours:
    colours = document["widgets"]["colors"]
    parts = [(colours[key][:3], share) for key, share in THEME_PARTS.items() if key in colours]
    return colours_of(np.array([part[0] for part in parts], dtype=np.float64), np.array([part[1] for part in parts]))


def agreement(first: Colours, second: Colours) -> float:
    """0 (they fight) to 1 (they belong together)."""
    a, b = np.array(first.hues), np.array(second.hues)
    shared = float(np.minimum(a, b).sum())
    opposite = float(np.minimum(a, np.roll(b, HUES // 2)).sum())
    hue = max(shared, OPPOSITE * opposite)
    colourful = min(1.0, min(first.chroma, second.chroma) / FULL_CHROMA)
    return colourful * hue + (1.0 - colourful) * 0.45


# -- room --------------------------------------------------------------------------------------------------------------

def subject_map(rgb: np.ndarray) -> np.ndarray:
    """``MAP_SIZE`` cells (rows, columns) summing to 1: how much the eye goes there. ``rgb`` is the picture as shown."""
    columns, rows = MAP_SIZE
    lab = oklab(rgb)
    height, width = lab.shape[0] // rows * rows, lab.shape[1] // columns * columns
    lab = lab[:height, :width]

    def cells(values: np.ndarray) -> np.ndarray:
        return values.reshape(rows, height // rows, columns, width // columns).mean(axis=(1, 3))

    small = np.stack([cells(lab[..., channel]) for channel in range(3)], axis=-1)
    different = np.linalg.norm(small - small.mean(axis=(0, 1)), axis=-1)
    light = lab[..., 0]
    detail = np.zeros_like(light)
    detail[:, 1:] += np.abs(np.diff(light, axis=1))
    detail[1:, :] += np.abs(np.diff(light, axis=0))
    fine = cells(detail)
    down, across = np.mgrid[0:rows, 0:columns]
    middle = np.exp(-(((across + .5) / columns - .5) ** 2 / 0.16 + ((down + .5) / rows - .47) ** 2 / 0.20))

    def rise(values: np.ndarray) -> np.ndarray:
        low, high = np.percentile(values, (35, 97))
        return np.clip((values - low) / max(high - low, 1e-6), 0.0, 1.0)

    found = (0.5 * rise(different) + 0.5 * rise(fine)) * (0.35 + 0.65 * middle)
    for axis in (0, 1):                                      # a subject is a region, not single cells
        padded = np.concatenate([found.take([0], axis), found, found.take([-1], axis)], axis)
        found = (padded.take(range(0, found.shape[axis]), axis) + 2 * found
                 + padded.take(range(2, found.shape[axis] + 2), axis)) / 4
    total = found.sum()
    return found / total if total > 0 else np.full((rows, columns), 1.0 / (rows * columns))


Rect = tuple[float, float, float, float]


def card_mask(rects: Iterable[tuple[Rect, float]]) -> np.ndarray:
    """How much of each map cell the cards hide; each rect (x, y, width, height; 0..1) with its opacity."""
    columns, rows = MAP_SIZE
    fine = 4
    down, across = np.mgrid[0:rows * fine, 0:columns * fine]
    x, y = (across + .5) / (columns * fine), (down + .5) / (rows * fine)
    hidden = np.zeros_like(x)
    for (left, top, width, height), opacity in rects:
        inside = (x >= left) & (x < left + width) & (y >= top) & (y < top + height)
        hidden = np.where(inside, np.maximum(hidden, opacity), hidden)
    return hidden.reshape(rows, fine, columns, fine).mean(axis=(1, 3))


def covered(subject: np.ndarray, mask: np.ndarray) -> float:
    return float((subject * mask).sum())


def _figure(subject: np.ndarray) -> np.ndarray:
    """The strongest fifth of the map, near its own middle column: the figure, if the picture has one."""
    core = np.where(subject >= np.percentile(subject, 80), subject, 0.0)
    across = core.sum(axis=0)
    middle = int(np.searchsorted(np.cumsum(across), across.sum() / 2))
    return np.where(np.abs(np.arange(subject.shape[1]) - middle) <= round(0.15 * subject.shape[1]), core, 0.0)


def head_map(subject: np.ndarray) -> np.ndarray:
    """The figure's upper end, summing to 1."""
    figure = _figure(subject)
    down = np.cumsum(figure.sum(axis=1))
    top = int(np.searchsorted(down, 0.03 * down[-1]))
    head = np.zeros_like(figure)
    head[top:top + round(0.28 * len(figure))] = figure[top:top + round(0.28 * len(figure))]
    return head / head.sum()


def cut_off(subject: np.ndarray) -> float:
    """How much of the figure's width still stands at the picture's top edge, 0..1."""
    figure = _figure(subject)
    columns = figure.sum(axis=0) > 0
    return float((figure[:2].max(axis=0) > 0)[columns].mean()) if columns.any() else 0.0


def room(subject: np.ndarray, mask: np.ndarray) -> float:
    """0 (the cards hide what the picture is about) to 1 (they leave it free)."""
    hidden = HEAD * covered(head_map(subject), mask) + (1.0 - HEAD) * covered(subject, mask)
    return max(0.0, 1.0 - hidden - CUT_OFF * cut_off(subject))


def taste_cost(card_light: float, starred: Sequence[float]) -> float:
    """0 for a card about as light as one of the starred themes' cards, growing with the distance."""
    return max(0.0, min((abs(card_light - light) for light in starred), default=0.0) - TASTE_MARGIN)


# -- the pictures' facts, kept -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class WallpaperFacts:
    path: str
    size: tuple[int, int]
    colours: Colours
    subject: np.ndarray
    barred: bool = False

    @property
    def shape_ok(self) -> bool:
        """Fills a 16:9 display without losing much and without black bars, and not blown up from less than 1440p."""
        width, height = self.size
        return 1.6 <= width / height <= 1.95 and width >= 2560 and height >= 1300 and not self.barred


def barred(shown: np.ndarray) -> bool:
    """Whether the picture has black bars of its own at an edge: black lines that end at once, not a dark sky."""
    light = shown.astype(np.float64).max(axis=2)
    for lines in (light, light[::-1], light.T, light.T[::-1]):
        black = (lines < 14.0).mean(axis=1) > 0.985
        width = int(np.argmin(black))
        if width and lines[width + 1:width + 4].mean() - lines[:width].mean() > 14.0:
            return True
    return False


def _shown(image, size=(480, 270)):
    """The picture as Fill shows it on a 16:9 display, small."""
    from PIL import Image

    image.draft("RGB", (size[0] * 2, size[1] * 2))
    image = image.convert("RGB")
    scale = max(size[0] / image.width, size[1] / image.height)
    image = image.resize((max(size[0], round(image.width * scale)), max(size[1], round(image.height * scale))),
                         Image.Resampling.BOX)
    left, top = (image.width - size[0]) // 2, (image.height - size[1]) // 2
    return np.asarray(image.crop((left, top, left + size[0], top + size[1])))


def read_wallpaper(path: str | Path) -> WallpaperFacts:
    from PIL import Image

    with Image.open(path) as image:
        size = image.size
        shown = _shown(image)
    return WallpaperFacts(str(path), size, colours_of(shown[::2, ::2]), subject_map(shown), barred(shown))


class FactsStore:
    """Facts by file and its size and time, in one JSON file: 560 wallpapers are read once, not at every start."""

    VERSION = 2

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._rows: dict[str, dict] = {}
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            if stored.get("version") == self.VERSION:
                self._rows = stored["rows"]
        except (OSError, ValueError, KeyError):
            pass

    @staticmethod
    def _stamp(path: Path) -> str:
        stat = path.stat()
        return hashlib.sha256(f"{path}|{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest()[:20]

    def known(self, path: Path) -> WallpaperFacts | None:
        row = self._rows.get(self._stamp(path))
        if row is None or "size" not in row:
            return None
        subject = np.array(row["subject"], dtype=np.float64).reshape(MAP_SIZE[1], MAP_SIZE[0])
        return WallpaperFacts(str(path), tuple(row["size"]), Colours.from_json(row["colours"]),
                              subject / max(subject.sum(), 1e-9), bool(row["barred"]))

    def keep(self, facts: WallpaperFacts) -> None:
        peak = float(facts.subject.max()) or 1.0
        self._rows[self._stamp(Path(facts.path))] = {
            "size": list(facts.size), "colours": facts.colours.as_json(), "barred": facts.barred,
            "subject": np.round(facts.subject.reshape(-1) / peak * 255).astype(int).tolist()}

    def refused(self, path: Path) -> bool:
        """Whether it is known to be no picture: told once, not at every start."""
        return self._rows.get(self._stamp(path)) == {}

    def refuse(self, path: Path) -> None:
        self._rows[self._stamp(path)] = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"version": self.VERSION, "rows": self._rows}), encoding="utf-8")


def wallpaper_facts(paths: Sequence[Path], store: FactsStore, *, workers: int = 4, notify=None
                    ) -> tuple[list[WallpaperFacts], list[str]]:
    """The facts of every readable picture, and the names of those that turned out not to be readable now."""
    from concurrent.futures import ThreadPoolExecutor

    facts, unreadable, todo = [], [], []
    for path in paths:
        try:
            if store.refused(Path(path)):
                continue
            known = store.known(Path(path))
        except OSError:
            unreadable.append(str(path))
            continue
        (facts if known is not None else todo).append(known if known is not None else Path(path))

    def read(path: Path):
        try:
            return read_wallpaper(path)
        except Exception as exc:                             # damaged or no picture; one that is only locked is tried again
            if getattr(exc, "errno", None) is None:
                store.refuse(path)
            return str(path)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for number, found in enumerate(pool.map(read, todo), 1):
            if isinstance(found, str):
                unreadable.append(found)
            else:
                store.keep(found)
                facts.append(found)
            if notify is not None and (number % 50 == 0 or number == len(todo)):
                notify(f"wallpapers read: {number} of {len(todo)}")
    if todo:
        store.save()
    return facts, unreadable


@lru_cache(maxsize=512)
def picture_colours(path: str, _stamp: int) -> Colours:
    from PIL import Image

    with Image.open(path) as image:
        return colours_of(np.asarray(image.convert("RGB"))[::2, ::2])
