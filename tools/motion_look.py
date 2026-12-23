"""Motion as one still page, for a judge who sees only stills (an agent gets the first frame of a film and no more).

    python tools/motion_look.py FILM --out PAGE.png [--crop X,Y,W,H] [--row Y ...] [--column X ...] [--fps 60] [--jumps 3]

FILM: an animated WebP or GIF, a folder of numbered pictures, a ``frames.npy`` (frames, height, width, 3) or its folder.
The page, from the top:

- **Overview**: eight frames spread over the film.
- **Jumps**: six neighbouring frames round each of the largest changes from one frame to the next, cut to where it happened.
- **Slices**: one row of pixels with time running down, one column with time running right. Smooth motion draws smooth curves;
  a pop is a hard edge across, a stutter is stairs, a pattern that repeats is a regular weave, a thing that stands still
  is a straight line. Without ``--row``/``--column`` the liveliest are taken.
- **Lines**: the whole picture's brightness (cyan, 0 to its own maximum) and how much each frame differs from the last
  (orange). A dip of the cyan line is a scene that sinks dark.

It judges nothing and has no thresholds: it is there to be looked at. It opens no window and plays nothing. The page goes
into the evidence layout of the tree the tool lies in (``tools/artifact_paths.py``).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import artifact_paths, evidence_media  # noqa: E402

WIDTH, GAP, GROUND = 1800, 4, (24, 24, 28)
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def frames_of(source: Path) -> np.ndarray:
    """Every frame of ``source`` as (frames, height, width, 3) bytes; a ``.npy`` stays on the disk."""
    from PIL import Image

    if source.is_dir() and (source / "frames.npy").exists():
        source = source / "frames.npy"
    if source.suffix == ".npy":
        return np.load(source, mmap_mode="r")
    if source.is_dir():
        files = sorted(p for p in source.iterdir() if p.suffix.lower() in PICTURES)
        return np.stack([np.asarray(Image.open(p).convert("RGB")) for p in files])
    film, frames = Image.open(source), []
    for number in range(getattr(film, "n_frames", 1)):
        film.seek(number)
        frames.append(np.asarray(film.convert("RGB")).copy())
    return np.stack(frames)


def small(frames: np.ndarray, side: int = 160) -> np.ndarray:
    """Grey frames of at most ``side`` pixels across, each the mean of its cell: what the page's choices are made on."""
    step = max(1, -(-max(frames.shape[1:3]) // side))
    height, width = (n // step * step for n in frames.shape[1:3])
    return np.stack([one[:height, :width].astype(np.float32).mean(axis=2).reshape(height // step, step, width // step, step)
                     .mean(axis=(1, 3)) for one in frames])


def largest_jumps(change: np.ndarray, count: int, apart: int = 6) -> list[int]:
    """The frames after which the most changes, largest first, no two within ``apart`` frames."""
    found: list[int] = []
    for at in np.argsort(change)[::-1]:
        if len(found) < count and change[at] > 0 and all(abs(int(at) - other) >= apart for other in found):
            found.append(int(at))
    return found


def place_of(difference: np.ndarray, step: int, frames: np.ndarray, part: float = 0.34) -> tuple[int, int, int, int]:
    """x, y, width, height round where one frame differs most from the last."""
    height, width = frames.shape[1:3]
    w, h = int(width * part), int(height * part)
    window = np.cumsum(np.cumsum(np.pad(difference, ((1, 0), (1, 0))), axis=0), axis=1)
    sh, sw = max(1, min(difference.shape[0], h // step)), max(1, min(difference.shape[1], w // step))
    sums = window[sh:, sw:] - window[:-sh, sw:] - window[sh:, :-sw] + window[:-sh, :-sw]
    y, x = np.unravel_index(int(sums.argmax()), sums.shape)
    return min(int(x) * step, width - w), min(int(y) * step, height - h), w, h


def page(frames: np.ndarray, *, fps: float, jumps: int = 3, rows: list[int] | None = None, columns: list[int] | None = None) -> Any:
    from PIL import Image, ImageDraw, ImageFont

    count, height, width = frames.shape[:3]
    if count < 2:
        raise ValueError(f"a film has at least two frames, not {count}")
    grey = small(frames)
    step = height // grey.shape[1]
    differences = np.abs(np.diff(grey, axis=0))
    change, light = differences.mean(axis=(1, 2)), grey.mean(axis=(1, 2))
    lively = differences.mean(axis=0)
    rows = rows or [int(lively.sum(axis=1).argmax()) * step + step // 2]
    columns = columns or [int(lively.sum(axis=0).argmax()) * step + step // 2]
    parts: list[Any] = []

    def say(text: str) -> None:
        line = Image.new("RGB", (WIDTH, 24), GROUND)
        ImageDraw.Draw(line).text((4, 2), text, font=font, fill=(255, 255, 255))
        parts.append(line)

    def lay(tiles: list[np.ndarray], labels: list[str], across: int) -> None:
        wide = WIDTH // across - GAP
        tall = max(1, round(tiles[0].shape[0] * wide / tiles[0].shape[1]))
        block = Image.new("RGB", (WIDTH, -(-len(tiles) // across) * (tall + GAP)), GROUND)
        draw = ImageDraw.Draw(block)
        for n, (tile, label) in enumerate(zip(tiles, labels)):
            at = (n % across * (wide + GAP), n // across * (tall + GAP))
            block.paste(Image.fromarray(np.ascontiguousarray(tile)).resize((wide, tall), Image.LANCZOS), at)
            draw.text((at[0] + 5, at[1] + 3), label, font=font, fill=(255, 230, 90), stroke_width=2, stroke_fill=(0, 0, 0))
        parts.append(block)

    def label(n: int) -> str:
        return f"{n}  {n / fps:.2f} s"

    font = ImageFont.load_default(size=16)
    say(f"Overview: {count} frames of {width}x{height}, {count / fps:.2f} s at {fps:g} a second")
    spread = sorted({round(n * (count - 1) / 7) for n in range(8)})
    lay([frames[n] for n in spread], [label(n) for n in spread], 4)
    for at in largest_jumps(change, jumps):
        x, y, w, h = place_of(differences[at], step, frames)
        near = range(max(0, at - 2), min(count, at + 4))
        say(f"Jump after frame {at}: {change[at]:.1f} of 255 on average, {change[at] / max(float(np.median(change)), 1e-6):.1f} times the usual; "
            f"cut {x},{y},{w},{h}")
        lay([frames[n][y:y + h, x:x + w] for n in near], [label(n) for n in near], 6)
    tall = min(480, max(160, count * 3))
    for row in rows:
        say(f"Row {row}, time runs down {count / fps:.2f} s")
        parts.append(Image.fromarray(np.stack([one[row] for one in frames])).resize((WIDTH, tall), Image.BOX if count > tall else Image.NEAREST))
    for column in columns:
        say(f"Column {column}, time runs right {count / fps:.2f} s")
        parts.append(Image.fromarray(np.stack([one[:, column] for one in frames], axis=1)).resize((WIDTH, 480), Image.BOX if count > WIDTH else Image.NEAREST))
    say(f"Brightness of the whole (cyan: {light.min():.1f} to {light.max():.1f} of 255), change from frame to frame (orange: up to {change.max():.1f})")
    lines = Image.new("RGB", (WIDTH, 160), (10, 10, 12))
    draw = ImageDraw.Draw(lines)
    for values, colour in ((change, (255, 160, 40)), (light, (60, 230, 230))):
        top = max(float(values.max()), 1e-6)
        draw.line([(n * (WIDTH - 1) / max(1, len(values) - 1), 156 - 150 * float(v) / top) for n, v in enumerate(values)], fill=colour, width=2)
    parts.append(lines)
    whole = Image.new("RGB", (WIDTH, sum(part.height for part in parts)), GROUND)
    top = 0
    for part in parts:
        whole.paste(part, (0, top))
        top += part.height
    return whole


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("film", type=Path)
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True, help="the page, in the evidence layout or scratch")
    parser.add_argument("--crop", default="", help="x,y,w,h: look at this part only")
    parser.add_argument("--row", type=int, action="append", help="a row to slice, of the cropped picture; again for more")
    parser.add_argument("--column", type=int, action="append", help="a column to slice, of the cropped picture; again for more")
    parser.add_argument("--fps", type=float, default=60.0, help="frames a second, for the labels")
    parser.add_argument("--jumps", type=int, default=3)
    args = parser.parse_args(argv)
    evidence_media.redirect_output(args, "out", "motion_look")
    frames = frames_of(args.film)
    if args.crop:
        x, y, w, h = (int(v) for v in args.crop.split(","))
        frames = frames[:, y:y + h, x:x + w]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    page(frames, fps=args.fps, jumps=args.jumps, rows=args.row, columns=args.column).save(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
