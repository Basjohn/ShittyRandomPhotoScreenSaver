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
#: The standards' own: 0.1 LU, and a true peak from 0.4 dB below to 0.2 dB above the real one, for each of the two.
LOUDNESS, PEAK = 0.1, 0.6
#: In LU. A piece of 0.4 seconds that is so near the gate may count for one of the two and not for the other.
NEAR = 0.2
#: In dB. FFmpeg tells a peak with three decimals, which is too coarse for one that is lower.
LOWEST = -26
NUMBERS = itertools.count()


def too_loud(rate: int) -> float:
    """By how many dB FFmpeg finds everything louder than at 48 kHz. The numerator of its second filter is 1, -2, 1 at every
    rate, and only at 48 kHz does the standard's gain come out of that."""
    def gain(at: int) -> float:
        k = math.tan(math.pi * 38.13547087602444 / at)
        return 1 + k / 0.5003270373238773 + k * k
    return 20 * math.log10(gain(rate) / gain(48000))


def told(text: str, whole: int, rate: int) -> tuple[tuple[float, float] | None, float]:
    """Out of what FFmpeg says at every tenth of a second, one before the music, ``whole`` in it and one at its end: the
    loudness in LUFS, from and to (see NEAR), and the true peak in dB."""
    said = [line.partition("=") for line in text.splitlines()]
    pieces = [float(value) for name, _, value in said if name == "lavfi.r128.M"]
    peak = max((float(value) for name, _, value in said if "true_peaks_ch" in name), default=0.0)
    if len(pieces) != whole + 2:
        raise ValueError(f"FFmpeg tells {len(pieces)} loudnesses, not {whole + 2}")
    loud = np.array(pieces[4:whole + 1])  # each is that of the 0.4 seconds up to there
    loud = loud[loud > -70]

    def mean(least: float) -> float:
        return 10 * math.log10(np.mean(10 ** (loud[loud > least] / 10)))

    between = [mean(mean(-70) - 10 + off) - too_loud(rate) for off in (-NEAR, NEAR)] if len(loud) else []
    return (min(between), max(between)) if between else None, 20 * math.log10(max(peak, 1e-9))


def ffmpeg(data: np.ndarray, rate: int, layout: int, scratch: Path) -> tuple[tuple[float, float] | None, float]:
    """As ``told``. One channel is played from both sides."""
    full = {"i": lambda: 2.0 ** (8 * data.dtype.itemsize - 1), "f": lambda: 1.0}[data.dtype.kind]()
    names = "+".join(name for i, name in enumerate(SPEAKERS) if layout >> i & 1)
    written = scratch.with_name(f"ebur128_{next(NUMBERS)}.txt")  # one for each: nobody says when FFmpeg lets go of it
    graph = av.filter.Graph()
    begin = graph.add_abuffer(sample_rate=rate, format="dbl", layout=names, time_base=Fraction(1, rate))
    meter = graph.add("ebur128", metadata="1", peak="true", dualmono="1")
    writer, end = graph.add("ametadata", mode="print", file=str(written), direct="1"), graph.add("abuffersink")
    for one, next_ in ((begin, meter), (meter, writer), (writer, end)):
        one.link_to(next_)
    graph.configure()

    def pull() -> None:
        try:
            while True:
                end.pull()
        except (BlockingIOError, EOFError):
            pass

    # The last tenth of a second is filled up with silence, or it would say nothing of that. One more stands in front: where a
    # rate has no whole tenth, its first 0.4 seconds are a few frames short, and it leaves them out.
    tenth = rate // 10
    whole = len(data) // tenth
    data = np.pad(data, ((tenth, (whole + 1) * tenth - len(data)), (0, 0)))
    for at in range(0, len(data), rate):
        part = data[at:at + rate].astype(np.float64) / full
        frame = av.AudioFrame.from_ndarray(part.reshape(1, -1), format="dbl", layout=names)
        frame.sample_rate, frame.pts, frame.time_base = rate, at, Fraction(1, rate)
        begin.push(frame)
        pull()
    begin.push(None)
    pull()
    return told(written.read_text(encoding="ascii"), whole, rate)


def wrong(mine: dict, other: tuple[tuple[float, float] | None, float]) -> list[str]:
    """What the pass says of a song that FFmpeg says otherwise."""
    said, (loudness, peak) = [], other
    if (mine["loudness"] is None) != (loudness is None):
        said.append(f"it is {mine['loudness']} LUFS loud, by FFmpeg {loudness}")
    elif loudness is not None and not loudness[0] - LOUDNESS <= mine["loudness"] <= loudness[1] + LOUDNESS:
        said.append(f"it is {mine['loudness']:.2f} LUFS loud, by FFmpeg {loudness[0]:.2f} to {loudness[1]:.2f}")
    own = 20 * math.log10(max(mine["peak"], 1e-9))
    # Where FFmpeg's figure is too coarse, ours has to be as low, no more. Said so that no number is wrong, too.
    if not (own <= LOWEST + PEAK if peak <= LOWEST else abs(own - peak) <= PEAK):
        said.append(f"it goes up to {own:.2f} dB, by FFmpeg {peak:.2f}")
    return said


def judged(mine: dict, data: np.ndarray, rate: int, layout: int, scratch: Path) -> dict:
    """The figures of one song, and under "wrong" everything that is. Then "unnoticed": what the judge would let pass."""
    layout = layout if layout.bit_count() == data.shape[1] else USUAL[data.shape[1]]
    if layout & 0x100 or (layout & 0x30 and layout & 0x600):
        return {}  # FFmpeg weighs a speaker behind the listener like one at the side, and the standard does not
    loudness, peak = other = ffmpeg(data, rate, layout, scratch)
    said = wrong(mine, other)
    spoiled = {}
    if loudness is None or loudness[1] - loudness[0] < 0.1:
        spoiled["a third of an LU louder"] = {**mine, "loudness": (mine["loudness"] or -70) + 1 / 3}
    if peak > LOWEST:
        spoiled["a dB and a half higher"] = {**mine, "peak": mine["peak"] * 1.19}
    figures = {"loudness": mine["loudness"], "peak": mine["peak"], "wrong": said,
               "unnoticed": [] if said else [name for name, one in spoiled.items() if not wrong(one, other)]}
    if loudness and mine["loudness"] is not None:
        figures["LU from FFmpeg"] = min((mine["loudness"] - one for one in loudness), key=abs)
    if peak > LOWEST:
        figures["dB from FFmpeg"] = 20 * math.log10(max(mine["peak"], 1e-9)) - peak
    return figures
