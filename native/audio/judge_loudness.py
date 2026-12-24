"""FFmpeg's ``ebur128`` filter as the second judge of the one pass that measures a song (``src/measure.h``). For ``judge.py``:
the pass goes through the file, and FFmpeg measures the sound that the core unpacks from it, which is judged there.
"""
from __future__ import annotations

import itertools
import math
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

SPEAKERS = ("FL", "FR", "FC", "LFE", "BL", "BR", "FLC", "FRC", "BC", "SL", "SR")
USUAL = {1: 0x4, 2: 0x3, 3: 0x7, 4: 0x33, 5: 0x37, 6: 0x3F, 7: 0x13F, 8: 0x63F}  # where a file names none
#: The standards' own: 0.1 LU, and a true peak from 0.4 dB below to 0.2 dB above the real one, for each of the two. Below
#: 16 kHz the shape of the filter that both use is no longer the one of the table for 48 kHz.
LOUDNESS, LOW_RATE, PEAK = 0.1, 0.25, 0.6
#: In dB. FFmpeg tells a peak with three decimals, which is too coarse for one that is lower.
LOWEST = -26
NUMBERS = itertools.count()


def ffmpeg(data: np.ndarray, rate: int, layout: int, scratch: Path) -> tuple[float | None, float]:
    """Loudness in LUFS, and the true peak in dB. One channel is played from both sides."""
    full = {"i": lambda: 2.0 ** (8 * data.dtype.itemsize - 1), "f": lambda: 1.0}[data.dtype.kind]()
    names = "+".join(name for i, name in enumerate(SPEAKERS) if layout >> i & 1)
    written = scratch.with_name(f"ebur128_{next(NUMBERS)}.txt")  # one for each: nobody says when FFmpeg lets go of it
    graph = av.filter.Graph()
    begin = graph.add_abuffer(sample_rate=rate, format="dbl", layout=names, time_base=Fraction(1, rate))
    meter = graph.add("ebur128", metadata="1", peak="true", dualmono="1")
    told, end = graph.add("ametadata", mode="print", file=str(written), direct="1"), graph.add("abuffersink")
    for one, next_ in ((begin, meter), (meter, told), (told, end)):
        one.link_to(next_)
    graph.configure()

    def pull() -> None:
        try:
            while True:
                end.pull()
        except (BlockingIOError, EOFError):
            pass

    for at in range(0, len(data), rate):
        part = data[at:at + rate].astype(np.float64) / full
        frame = av.AudioFrame.from_ndarray(part.reshape(1, -1), format="dbl", layout=names)
        frame.sample_rate, frame.pts, frame.time_base = rate, at, Fraction(1, rate)
        begin.push(frame)
        pull()
    begin.push(None)
    pull()
    found = dict(line.split("=", 1) for line in written.read_text(encoding="ascii").splitlines() if "=" in line)
    loudness, peak = float(found["lavfi.r128.I"]), max(float(value) for key, value in found.items() if "true_peaks_ch" in key)
    return (loudness if loudness > -70 else None), 20 * math.log10(max(peak, 1e-9))


def wrong(mine: dict, other: tuple[float | None, float], rate: int) -> list[str]:
    """What the pass says of a song that FFmpeg says otherwise."""
    said, (loudness, peak) = [], other
    if (mine["loudness"] is None) != (loudness is None):
        said.append(f"it is {mine['loudness']} LUFS loud, by FFmpeg {loudness}")
    elif loudness is not None and abs(mine["loudness"] - loudness) > (LOUDNESS if rate >= 16000 else LOW_RATE):
        said.append(f"it is {mine['loudness']:.2f} LUFS loud, by FFmpeg {loudness:.2f}")
    own = 20 * math.log10(max(mine["peak"], 1e-9))
    if peak > LOWEST and abs(own - peak) > PEAK:
        said.append(f"it goes up to {own:.2f} dB, by FFmpeg {peak:.2f}")
    return said


def judged(mine: dict, data: np.ndarray, rate: int, layout: int, scratch: Path) -> dict:
    """The figures of one song, and under "wrong" everything that is. Then "unnoticed": what the judge would let pass."""
    layout = layout if layout.bit_count() == data.shape[1] else USUAL[data.shape[1]]
    if layout & 0x100 or (layout & 0x30 and layout & 0x600):
        return {}  # FFmpeg weighs a speaker behind the listener like one at the side, and the standard does not
    other = ffmpeg(data, rate, layout, scratch)
    said = wrong(mine, other, rate)
    spoiled = {"a third of an LU louder": {**mine, "loudness": (mine["loudness"] or -70) + 1 / 3}}
    if other[1] > LOWEST:
        spoiled["a dB and a half higher"] = {**mine, "peak": mine["peak"] * 1.19}
    return {"loudness": mine["loudness"], "loudness of FFmpeg": other[0], "peak": mine["peak"], "peak of FFmpeg": 10 ** (other[1] / 20),
            "wrong": said, "unnoticed": [] if said else [name for name, one in spoiled.items() if not wrong(one, other, rate)]}
