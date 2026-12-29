"""Draws what a setting of the player's audio core does to songs: the waveform without it, the waveform with it, and how
loud both are over time. For hearing with the eyes, before or after a listening test.

It plays into memory only. No sound device is opened and nothing can be heard. Every song is brought to one level by its
measured loudness, as in the audio core's test player, and played at full volume.

    python tools/smp_sound_picture.py night song.mp3 other.flac       Night Mode, off and on
    python tools/smp_sound_picture.py voice song.mp3                  Voice Boost, the same
"""
from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RATE = 48000
HOP = RATE // 10                               # everything is looked at in tenths of a second
SHORT = 30                                     # how loud it is, is said of the last three seconds
# What can be compared: its name in the picture, and what the core's ``sound`` command is told.
WISHES: dict[str, tuple[str, dict[str, Any]]] = {"night": ("Night Mode", {"night": True}), "voice": ("Voice Boost", {"voice": True})}


def _weight(size: int) -> np.ndarray:
    """What the ear makes of every frequency (ITU-R BS.1770 at 48 kHz), as a factor on the power."""
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(size))
    head = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z * z) / (1 - 1.69065929318241 * z + 0.73248077421585 * z * z)
    low = (1 - 2 * z + z * z) / (1 - 1.99004745483398 * z + 0.99007225036621 * z * z)
    return np.abs(head * low) ** 2


def loudness(sound: np.ndarray) -> np.ndarray:
    """In LUFS, of the last three seconds, for every tenth of one. ``sound``: frames by channels, in stereo."""
    window = np.hanning(HOP)
    pieces = sound[: len(sound) // HOP * HOP].reshape(-1, HOP, sound.shape[1])
    power = np.abs(np.fft.rfft(pieces * window[None, :, None], axis=1)) ** 2 * _weight(HOP)[None, :, None]
    each = power.sum((1, 2)) * 2 / (HOP * (window**2).sum())
    return -0.691 + 10 * np.log10(np.convolve(each, np.ones(SHORT) / SHORT, "valid") + 1e-12)


def span(loud: np.ndarray) -> float:
    """The loudness range of EBU Tech 3342: from the tenth to the 95th of a hundred, without the quietest."""
    heard = loud[loud > -70]
    if not len(heard):
        return 0.0
    heard = heard[heard > 10 * np.log10(np.mean(10 ** (heard / 10))) - 20]
    return float(np.percentile(heard, 95) - np.percentile(heard, 10))


def _play(module: Any, song: Path, found: dict[str, Any], wish: dict[str, Any]) -> np.ndarray:
    engine = module.Engine(rate=RATE)          # the memory output, in stereo
    try:
        engine.command(1, "sound", gain="track", **wish)
        engine.command(2, "volume", level=1.0)
        engine.command(3, "track", track=1, path=str(song), measured={key: found[key] for key in ("loudness", "peak", "mixture", "line", "voice")})
        engine.command(4, "play")
        limit = time.monotonic() + 20
        while engine.state()["phase"] != "playing":
            if time.monotonic() > limit:
                raise TimeoutError(f"{song} does not begin")
            time.sleep(0.01)
        most = int(found["frames"] / found["format"]["rate"] * RATE) // HOP + 20
        out = []
        for _ in range(most):
            out.append(np.frombuffer(engine.advance(HOP), np.float32))
            if engine.state()["phase"] == "ended":
                break
        return np.concatenate(out).reshape(-1, 2)
    finally:
        engine.close()


def look(song: str, wish: str) -> dict[str, Any]:
    """One song, played twice."""
    from core.smp import SMP_FLAG
    from smp.audio import loader

    if SMP_FLAG not in sys.argv:
        sys.argv.append(SMP_FLAG)              # the player's gate, for this process alone
    module = loader.load().module
    found = module.Measure(song).run()
    if not found["format"]["rate"] or found["loudness"] is None:
        return {"song": song, "reason": found["reason"] or "nothing in it is loud enough"}
    both = []
    for told in ({}, WISHES[wish][1]):
        sound = _play(module, Path(song), found, told)
        pieces = sound[: len(sound) // HOP * HOP].reshape(-1, HOP * sound.shape[1])
        loud = loudness(sound)
        both.append({"low": pieces.min(1), "high": pieces.max(1), "loud": loud, "span": span(loud)})
    return {"song": song, "reason": "", "both": both}


WIDE, HIGH, ROOM = 820, 400, 28                # one song, and what lies between two
GROUND, INK, FAINT, GRID, COLOURS = "#191919", "#efefef", "#9c9c9c", "#383838", ("#338ced", "#e76624")
LOUDEST, LEAST = -10, -50                      # LUFS


def picture(seen: list[dict[str, Any]], wish: str, path: Path) -> None:
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen, QPolygonF

    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])      # fonts need one
    columns, rows, name = min(len(seen), 2), (len(seen) + 1) // 2, WISHES[wish][0]
    image = QImage(ROOM + columns * (WIDE + ROOM), 64 + rows * (HIGH + ROOM), QImage.Format.Format_RGB32)
    image.fill(QColor(GROUND))
    paint = QPainter(image)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    left, centre, right = (Qt.AlignmentFlag.AlignVCenter | side for side in (
        Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight))

    def text(what: str, box: QRectF, colour: str = FAINT, size: int = 15, where: Any = left, bold: bool = False) -> None:
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        paint.setFont(font)
        paint.setPen(QColor(colour))
        paint.drawText(box, int(where), what)

    x = float(ROOM)
    for colour, what in zip(COLOURS, (f"{name} off", f"{name} on")):
        paint.fillRect(QRectF(x, 26, 16, 16), QColor(colour))
        text(what, QRectF(x + 24, 18, 200, 32), INK, 17)
        x += 200
    for number, one in enumerate(seen):
        x, y = ROOM + number % 2 * (WIDE + ROOM), 64 + number // 2 * (HIGH + ROOM)
        spans = [f"{form['span']:.1f}" for form in one["both"]]
        text(Path(one["song"]).stem, QRectF(x, y, WIDE - 330, 30), INK, 18, bold=True)
        text(f"quiet to loud: {spans[0]} LU, now {spans[1]} LU", QRectF(x + WIDE - 330, y, 330, 30), INK, 16, right)
        start, width = x + 44, WIDE - 44
        tenths = max(len(form["low"]) for form in one["both"])
        most = max(float(np.abs(form[key]).max()) for form in one["both"] for key in ("low", "high"))
        for form, colour, what, top in zip(one["both"], COLOURS, ("off", "on"), (y + 36, y + 122)):
            text(what, QRectF(x, top, 40, 80), where=left)
            edges = np.linspace(0, tenths, int(width) + 1).astype(int)
            for i, (begin, end) in enumerate(zip(edges[:-1], edges[1:])):
                low, high = form["low"][begin:max(end, begin + 1)], form["high"][begin:max(end, begin + 1)]
                if len(low):
                    up, down = 40 * float(high.max()) / most, 40 * float(low.min()) / most
                    paint.fillRect(QRectF(start + i, top + 40 - up, 1, max(up - down, 1)), QColor(colour))
        top, tall = y + 216, 150
        for level in range(LEAST, LOUDEST + 1, 10):
            at = top + tall * (LOUDEST - level) / (LOUDEST - LEAST)
            paint.setPen(QPen(QColor(GRID), 1))
            paint.drawLine(QPointF(start, at), QPointF(start + width, at))
            text(str(level), QRectF(x, at - 10, 36, 20), size=14, where=right)
        for minute in range(tenths // 600 + 1):
            text(f"{minute}:00", QRectF(start + width * minute * 600 / tenths - 30, top + tall + 6, 60, 20), size=14, where=centre)
        for form, colour in zip(one["both"], COLOURS):
            points = [QPointF(start + width * (i + SHORT) / tenths,
                              top + tall * (LOUDEST - float(np.clip(level, LEAST, LOUDEST))) / (LOUDEST - LEAST))
                      for i, level in enumerate(form["loud"])]
            paint.setPen(QPen(QColor(colour), 2))
            paint.drawPolyline(QPolygonF(points))
    text("Lines: how loud it is in LUFS, of the last three seconds. Waveforms: one scale for both forms of a song.",
         QRectF(ROOM + 420, 18, image.width() - 2 * ROOM - 420, 32), where=right)
    paint.end()
    if not image.save(str(path)):
        raise OSError(f"{path} cannot be written")


def main() -> int:
    from tools.artifact_paths import evidence_dir
    from tools.evidence_media import evidence_workspace

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("wish", choices=WISHES)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--label", default="songs", help="the last word of the evidence folder's name")
    args = parser.parse_args()
    with ProcessPoolExecutor(min(3, len(args.files))) as pool:
        seen = list(pool.map(look, map(str, args.files), [args.wish] * len(args.files)))
    for one in seen:
        told = one["reason"] or " to ".join(f"{form['span']:.1f}" for form in one["both"]) + " LU from quiet to loud"
        print(f"{Path(one['song']).stem}: {told}")
    good = [one for one in seen if not one["reason"]]
    if good:
        folder, name = evidence_dir("media", f"sound_{args.wish}", args.label), f"{args.wish}_off_and_on.png"
        with evidence_workspace("sound_picture", folder) as work:
            work.mkdir(parents=True)
            picture(good, args.wish, work / name)
        print(folder / name)
    return 0 if len(good) == len(seen) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")       # into a file or a pipe Windows would write its old code page, which lacks many names
    raise SystemExit(main())
