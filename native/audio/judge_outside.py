"""The second judge (``judge.py``) of files whose sound changes on the way, or whose head says something else than it is.

FLAC (``frames``): FFmpeg stops where the rate, the channels or the width change. So the judge follows the frames by itself,
hands FFmpeg each stretch of one kind with a description of its own, and puts together what comes out. The core must find the
same parts and the same samples. What the file's own description says counts for nobody.

MPEG (``vectors``): these files come with the sound of the format's own reference decoder, in 16 bits, so FFmpeg is not asked.
The measure is that of ISO 11172-4 for a decoder of full accuracy: 2^-15 / sqrt(12) in the mean and 2^-14 at the furthest, full
scale being 1. The reference is rounded to 16 bits, which alone uses up the whole mean. So only what lies beyond half a step
counts here. It is also cut off at full scale, and loud files go beyond that, so the core's sound is cut there, too. Where a
frame cannot be unpacked the reference leaves it out, while the core is silent for as long and says so: those places are taken
out, and the 10 ms in which it fades beside them. A last frame that has none behind it is not in some references.
"""
from __future__ import annotations

from dataclasses import dataclass

import av
import numpy as np

FULL = 32767 / 32768
MEAN, FURTHEST = 2 ** -15 / np.sqrt(12), 2 ** -14


@dataclass
class Frame:
    rate: int
    channels: int
    bits: int
    samples: int
    counts_samples: bool
    number: int
    data: bytes = b""

    @property
    def kind(self) -> tuple[int, int, int]:
        return self.rate, self.channels, self.bits


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else crc << 1
    return crc


def flac_head(data: bytes, at: int, usual: tuple[int, int]) -> Frame | None:
    """A frame's header (RFC 9639, 9.1), if one stands there. ``usual``: the rate and width a header may leave to the file."""
    head = data[at:at + 16]
    if len(head) < 6 or head[0] != 0xFF or head[1] & 0xFE != 0xF8:
        return None
    size, rate, channels, width = head[2] >> 4, head[2] & 15, head[3] >> 4, head[3] >> 1 & 7
    length = 1 if head[4] < 0x80 else 8 - (head[4] ^ 0xFF).bit_length()  # as in UTF-8
    if size == 0 or rate == 15 or channels > 10 or width == 3 or head[3] & 1 or not (length == 1 or 2 <= length <= 7):
        return None
    number = head[4] & (0x7F if length == 1 else 0x7F >> length)
    for byte in head[5:4 + length]:
        number = number << 6 | byte & 0x3F
    end = 4 + length

    def more(n: int) -> int:
        nonlocal end
        end += n
        return int.from_bytes(head[end - n:end], "big")

    samples = 192 if size == 1 else 576 << size - 2 if size < 6 else more(size - 5) + 1 if size < 8 else 256 << size - 8
    rates = (usual[0], 88200, 176400, 192000, 8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000)
    found = rates[rate] if rate < 12 else more(1) * 1000 if rate == 12 else more(2) * (10 if rate == 14 else 1)
    if end >= len(head) or crc8(head[:end]) != head[end]:
        return None
    bits = (usual[1], 8, 12, 0, 16, 20, 24, 32)[width]
    return Frame(found, channels + 1 if channels < 8 else 2, bits, samples, bool(head[1] & 1), number)


def flac_frames(data: bytes) -> list[Frame]:
    """All frames of a file. One ends where the next one begins, which has the number behind its own."""
    usual = (0, 0)
    if data[:4] == b"fLaC":
        at, last = 4, False
        while not last and at + 38 <= len(data):
            last, kind, size = data[at] >= 128, data[at] & 127, int.from_bytes(data[at + 1:at + 4], "big")
            if kind == 0 and size == 34:
                packed = int.from_bytes(data[at + 14:at + 22], "big")
                usual = packed >> 44, (packed >> 36 & 31) + 1
                break
            at += 4 + size

    def follows(frame: Frame, at: int) -> int:
        while (at := data.find(b"\xff", at)) >= 0:
            behind = flac_head(data, at, usual)
            if behind and behind.counts_samples == frame.counts_samples \
                    and behind.number == frame.number + (frame.samples if frame.counts_samples else 1):
                return at
            at += 1
        return -1

    frames, at = [], 0
    while (at := data.find(b"\xff", at)) >= 0:
        frame = flac_head(data, at, usual)
        if frame and (frames or follows(frame, at + 6) >= 0):
            end = follows(frame, at + 6)
            frame.data = data[at:end if end >= 0 else len(data)]
            frames.append(frame)
            if end < 0:
                break
            at = end
        else:
            at += 1
    return frames


def flac_by_ffmpeg(frames: list[Frame]) -> np.ndarray:
    """The sound of frames that are all of one kind."""
    rate, channels, bits = frames[0].kind
    largest = max(max(frame.samples for frame in frames), 16)
    codec = av.CodecContext.create("flac", "r")
    codec.extradata = (largest.to_bytes(2, "big") * 2 + bytes(6)
                       + (rate << 44 | channels - 1 << 41 | bits - 1 << 36).to_bytes(8, "big") + bytes(16))
    parts = []
    for one in [*frames, None]:
        for frame in codec.decode(av.Packet(one.data) if one else None):
            part = frame.to_ndarray()
            parts.append(part.T if frame.format.is_planar else part.reshape(-1, frame.layout.nb_channels))
    return np.concatenate(parts)


def flac_parts(data: bytes) -> list[tuple[int, np.ndarray]]:
    """The rate and the sound of each part, as FFmpeg unpacks them. What is narrower keeps its size in the wider numbers."""
    stretches: list[list[Frame]] = []
    for frame in flac_frames(data):
        if not stretches or stretches[-1][0].kind != frame.kind:
            stretches.append([])
        stretches[-1].append(frame)
    parts: list[tuple[int, list[np.ndarray]]] = []
    for index, stretch in enumerate(stretches):
        if not index or stretches[index - 1][0].kind[:2] != stretch[0].kind[:2]:
            parts.append((stretch[0].rate, []))
        parts[-1][1].append(flac_by_ffmpeg(stretch))
    return [(rate, np.concatenate([one if one.dtype == widest else one.astype(np.int32) << 16 for one in sounds]))
            for rate, sounds in parts for widest in [max((one.dtype for one in sounds), key=lambda kind: kind.itemsize)]]


def frames_agree(mine: list, others: list[tuple[int, np.ndarray]]) -> list[str]:
    """What is wrong. ``mine``: the core's parts, ``judge.Unpacked`` each."""
    if len(mine) != len(others):
        return [f"{len(mine)} parts, there are {len(others)}"]
    wrong = []
    for number, (one, (rate, data)) in enumerate(zip(mine, others), 1):
        where = f"part {number}: "
        if one.rate != rate:
            wrong.append(f"{where}rate {one.rate}, it is {rate}")
        if one.told not in (-1, len(one.data)):
            wrong.append(f"{where}{one.told} frames were promised, {len(one.data)} came")
        if one.data.shape != data.shape or one.data.dtype != data.dtype:
            wrong.append(f"{where}{one.data.shape} {one.data.dtype}, FFmpeg {data.shape} {data.dtype}")
        elif not np.array_equal(one.data, data):
            wrong.append(f"{where}not the same as FFmpeg's from frame {int(np.argmax((one.data != data).any(1)))} on")
    return wrong


def mpeg_head(data: bytes, at: int) -> tuple[int, int, int, int] | None:
    """Of a frame of layer III: its rate, samples, channels and bytes; a free frame does not say how many it has: 0."""
    head = data[at:at + 4]
    if len(head) < 4 or head[0] != 0xFF or head[1] & 0xE6 != 0xE2:
        return None
    version, bits, rate = head[1] >> 3 & 3, head[2] >> 4, head[2] >> 2 & 3
    if version == 1 or bits == 15 or rate == 3:
        return None
    sizes = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320) if version == 3 \
        else (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
    rate, samples = (44100, 48000, 32000)[rate] >> (3 - version if version else 2), 1152 if version == 3 else 576
    length = samples // 8 * sizes[bits] * 1000 // rate + (head[2] >> 1 & 1) if bits else 0
    return rate, samples, 1 if head[3] >> 6 == 3 else 2, length


def mpeg_heads(data: bytes, count: int, channels: int) -> tuple[int, int, np.ndarray]:
    """The rate, the samples of a frame, and how many channels each frame has that ``count`` samples need. Where they cannot be
    followed one by one, because of a free or a damaged one, all have ``channels``."""
    heads = [at for at in range(len(data)) if data[at] == 0xFF and mpeg_head(data, at)]
    at = next((at for at in heads if mpeg_head(data, at + mpeg_head(data, at)[3])), heads[0])  # the first with one behind it
    first = mpeg_head(data, at)
    found: list[int] = []
    while (head := mpeg_head(data, at)) and head[3] and len(found) * first[1] < count:
        found.append(head[2])
        at += head[3]
    if len(found) * first[1] < count:
        found = [channels] * -(-count // first[1])
    return first[0], first[1], np.array(found)


def vector_agrees(mine, file: bytes, reference: np.ndarray, gaps: list[list[int]], cut: bool) -> dict:
    """The figures, and under "wrong" what is. ``mine``: ``judge.Unpacked``. ``file``: from the part's first byte on.
    ``reference``: the numbers of all channels in a row. ``gaps``: where the core is silent because a frame cannot be
    unpacked."""
    count, channels = mine.data.shape
    rate, samples, each = mpeg_heads(file, count, channels)
    counts, fades, at = np.ones(count, bool), np.zeros(count, bool), mine.rate // 100
    for first, length in gaps:
        counts[first:first + length] = False
        fades[max(first - at, 0):first + length + at] = True
    if cut:
        fades[max(count - at, 0):] = True
    width = np.repeat(each, samples)[:count][counts]  # of what the reference has
    missing = int(width.sum()) - len(reference)
    wrong = [] if mine.rate == rate else [f"rate {mine.rate}, it is {rate}"]
    if mine.told not in (-1, count):
        wrong.append(f"{mine.told} frames were promised, {count} came")
    if not np.isfinite(mine.data).all():  # what is left out below, too
        wrong.append("some of it is no number")
    if missing not in (0, samples * int(each[-1])):
        wrong.append(f"{len(reference)} numbers in the reference, {missing} fewer than the core's")
    if missing > 0:
        width = width[:len(width) - samples]
    n = min(int(width.sum()), len(reference))
    ends = np.cumsum(width)
    width = width[:int(np.searchsorted(ends, n, "right"))]
    starts = np.cumsum(width) - width
    other = np.stack([reference[starts + np.minimum(side, width - 1)] for side in range(channels)], 1) / 32768
    data = np.clip(mine.data[counts][:len(width)].astype(np.float64), -FULL, FULL)
    off = np.maximum(np.abs(data - np.clip(other, -FULL, FULL)) - 2 ** -16, 0)[~fades[counts][:len(width)]]
    figures = {"mean": float(np.sqrt(np.mean(off ** 2))), "furthest": float(off.max()), "wrong": wrong}
    if figures["mean"] > MEAN or figures["furthest"] > FURTHEST:
        wrong.append(f"mean error {figures['mean'] * 32768:.4f}, furthest {figures['furthest'] * 32768:.4f} of 16 bit steps "
                     "beyond the reference's own rounding")
    return figures
