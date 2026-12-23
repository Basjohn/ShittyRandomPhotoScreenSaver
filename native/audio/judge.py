"""FFmpeg as the second judge of every decoder, on GitHub's runner only (``.github/workflows/audio-module.yml``).

``judge_files.py`` makes files with many encoders. Each is unpacked twice: by the core, through its test program, and by
the pinned FFmpeg package. FFmpeg is a judge here and nothing else: it is never linked and never shipped.

Lossless files must be the same sample by sample, as FFmpeg's and as the original. Two correct decoders of a lossy format
agree within a tolerance; the table below says how far and why. Length, start, level, speakers and rate must agree in every
format. For the first file of each kind the judge also spoils the core's sound in several ways and must notice every one.

    python native/audio/judge.py --program FILE --opus-compare FILE --work DIR --json FILE [--only WORD]
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

import av
import numpy as np

import judge_files

TYPES = {"s16": np.int16, "s32": np.int32, "f32": np.float32, "f64": np.float64}
SPEAKERS = {"FL": 0x1, "FR": 0x2, "FC": 0x4, "LFE": 0x8, "BL": 0x10, "BR": 0x20, "FLC": 0x40, "FRC": 0x80, "BC": 0x100,
            "SL": 0x200, "SR": 0x400}
#: The largest mean error and the largest single one, full scale being 1. MP3: ISO 11172-4 and 13818-4, for a decoder of
#: full accuracy. Vorbis has no such figure in its specification and is held to the same.
TOLERANCES = {"mp3": (2 ** -15 / math.sqrt(12), 2 ** -14), "vorbis": (2 ** -15 / math.sqrt(12), 2 ** -14)}


@dataclass
class Unpacked:
    rate: int
    layout: int
    data: np.ndarray    # frames by channels
    told: int = -1      # frames, before anything was unpacked
    said: str = ""


def ours(program: Path, file: Path, scratch: Path, jumps: int) -> Unpacked:
    done = subprocess.run([str(program), "--unpack", str(file), "--to", str(scratch), "--jumps", str(jumps)],
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise ValueError(f"the core's program ends with {done.returncode}: {(done.stdout + done.stderr).strip()[:500]}")
    told = json.loads(done.stdout)
    if "rate" not in told:
        raise ValueError(f"the core refuses it: {told['fault']}: {told['reason']}")
    data = np.fromfile(scratch, TYPES[told["type"]]).reshape(-1, told["channels"])
    scratch.unlink()
    if told["fault"] or told["gaps"]:
        raise ValueError(f"the core finds something wrong: {told['fault']} {told['reason']} {told['gaps']} gaps")
    return Unpacked(told["rate"], told["layout"], data, told["told"], f"{told['type']}, {told['bits']} bit")


def theirs(file: Path) -> Unpacked:
    parts = []
    with av.open(str(file)) as opened:
        stream = opened.streams.audio[0]
        for frame in opened.decode(stream):
            part = frame.to_ndarray()
            parts.append(part.T if frame.format.is_planar else part.reshape(-1, frame.layout.nb_channels))
            rate, layout = frame.sample_rate, sum(SPEAKERS[one.name] for one in frame.layout.channels)
        said = stream.codec_context.codec.name
    if not parts:
        raise ValueError("FFmpeg finds no sound in it")
    data = np.concatenate(parts)
    if data.dtype == np.uint8:
        data = (data.astype(np.int16) - 128) << 8
    return Unpacked(rate, layout, data, said=said)


def shift(one: np.ndarray, other: np.ndarray) -> int:
    """By how many frames the first begins later than the second."""
    n = min(len(one), len(other), 1 << 17)
    size = 2 * n
    match = np.fft.irfft(np.fft.rfft(one[:n].sum(1), size) * np.conj(np.fft.rfft(other[:n].sum(1), size)), size)
    best = int(np.argmax(match))
    return best if best < n else best - size


def opus_quality(compare: Path, mine: np.ndarray, other: np.ndarray, scratch: Path) -> str | None:
    """The verdict of Opus' own conformance tool (RFC 6716, 6.1) for each pair of channels; None: it passes."""
    for first in range(0, mine.shape[1], 2):
        names = []
        for name, data in (("other", other), ("mine", mine)):
            pair = data[:, [first, min(first + 1, data.shape[1] - 1)]]
            names.append(scratch.with_name(f"{name}.sw"))
            np.clip(np.rint(pair * 32768), -32768, 32767).astype("<i2").tofile(names[-1])
        done = subprocess.run([str(compare), "-s", *map(str, names)], capture_output=True, text=True, errors="replace")
        for name in names:
            name.unlink()
        if done.returncode:
            return f"Opus' own tool: {done.stderr.strip()[-200:]} ({done.returncode})"
    return None


def compared(file: judge_files.File, mine: Unpacked, other: Unpacked, compare: Path, scratch: Path) -> dict:
    """The figures, and under "wrong" everything that is."""
    wrong: list[str] = []
    figures: dict = {"encoder": file.encoder, "ours": mine.said, "decoder": other.said, "rate": mine.rate,
                     "channels": mine.data.shape[1], "frames": len(mine.data), "wrong": wrong}
    if mine.rate != other.rate:
        wrong.append(f"rate {mine.rate}, FFmpeg {other.rate}")
    if mine.layout != other.layout:
        wrong.append(f"speakers {mine.layout:#x}, FFmpeg {other.layout:#x}")
    if mine.told not in (-1, len(mine.data)):
        wrong.append(f"{mine.told} frames were promised")
    if len(mine.data) != len(other.data):
        wrong.append(f"{len(mine.data)} frames, FFmpeg {len(other.data)}")
    if file.original is not None and not np.array_equal(mine.data, file.original):
        wrong.append("not the original")
    n = min(len(mine.data), len(other.data))
    if mine.data.shape[1] != other.data.shape[1] or not n:
        return figures
    if file.judge in ("same", "like"):
        if mine.data.dtype != other.data.dtype:
            wrong.append(f"FFmpeg gives {other.data.dtype}")
        elif not np.array_equal(mine.data[:n], other.data[:n]):
            wrong.append(f"not the same as FFmpeg's from frame {int(np.argmax((mine.data[:n] != other.data[:n]).any(1)))} on")
        return figures
    one, two = mine.data[:n].astype(np.float64), other.data[:n].astype(np.float64)
    off = one - two
    figures["mean"] = float(np.sqrt(np.mean(off ** 2)))
    figures["furthest"] = float(np.abs(off).max())
    figures["level"] = float((one * two).sum() / max((two * two).sum(), 1e-30))
    figures["shift"] = shift(one, two)
    if figures["shift"]:
        wrong.append(f"begins {figures['shift']} frames later than FFmpeg's")
    if abs(figures["level"] - 1) > 0.001:
        wrong.append(f"its level is {figures['level']:.5f} of FFmpeg's")
    if file.judge == "opus":
        if verdict := opus_quality(compare, one, two, scratch):
            wrong.append(verdict)
    else:
        mean, furthest = TOLERANCES[file.judge]
        if figures["mean"] > mean or figures["furthest"] > furthest:
            wrong.append(f"mean error {figures['mean'] * 32768:.4f}, furthest {figures['furthest'] * 32768:.4f} of 16 bit steps")
    return figures


def unnoticed(file: judge_files.File, mine: Unpacked, other: Unpacked, compare: Path, scratch: Path) -> list[str]:
    """What the judge would let pass, were the core's sound spoiled so. Must be nothing."""
    data = mine.data
    one = data.copy()
    place = np.unravel_index(int(np.abs(data[len(data) // 4:].astype(np.float64)).argmax()), data[len(data) // 4:].shape)
    one[len(data) // 4 + place[0], place[1]] -= 2 ** -13 if data.dtype.kind == "f" else 1
    spoiled = {"a frame late": replace(mine, data=np.concatenate([data[:1], data[:-1]])),
               "a frame short": replace(mine, data=data[:-1], told=-1),
               "one percent quieter": replace(mine, data=(data * 0.99).astype(data.dtype)),
               "another speaker": replace(mine, layout=mine.layout ^ 0x600),
               "another rate": replace(mine, rate=mine.rate + 1)}
    if file.judge != "opus":  # its tolerance is for the ear, not for one sample
        spoiled["one sample wrong"] = replace(mine, data=one)
    if data.shape[1] > 1:
        spoiled["left and right changed"] = replace(mine, data=data[:, [1, 0, *range(2, data.shape[1])]])
    return [name for name, bad in spoiled.items() if not compared(file, bad, other, compare, scratch)["wrong"]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--program", type=Path, required=True, help="srpss_audio_tests")
    parser.add_argument("--opus-compare", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--only", default="", help="files whose name contains this")
    args = parser.parse_args()
    program, compare = (Path(shutil.which(str(path.absolute())) or path) for path in (args.program, args.opus_compare))
    maker = judge_files.make(args.work, args.only)
    results: dict[str, dict] = {}
    spoiled: dict[str, list[str]] = {}
    scratch = args.work / "unpacked.raw"
    for file in maker.files:
        try:
            # Opus carries its past in every packet, so only the C++ tests look at its jumps.
            mine, other = ours(program, file.path, scratch, 0 if file.judge == "opus" else 8), theirs(file.path)
            figures = compared(file, mine, other, compare, scratch)
            if not figures["wrong"] and mine.data.shape[1] > 1 and file.judge not in spoiled:
                spoiled[file.judge] = unnoticed(file, mine, other, compare, scratch)
                figures["wrong"] += [f"the judge would not notice: {name}" for name in spoiled[file.judge]]
        except (OSError, ValueError, KeyError, av.error.FFmpegError) as exc:
            figures = {"encoder": file.encoder, "wrong": [f"{type(exc).__name__}: {exc}"]}
        results[file.name] = figures
        told = "".join(f"  {name} {figures[name]:.3g}" for name in ("mean", "furthest") if name in figures)
        print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]{told}", flush=True)
        for problem in figures["wrong"]:
            print(f"        {problem}", flush=True)
    for problem in maker.problems:
        print(f"NOT MADE  {problem}", flush=True)
    good = sum(not figures["wrong"] for figures in results.values())
    ok = bool(results) and good == len(results) and not maker.problems
    args.json.write_text(json.dumps({"ok": ok, "versions": maker.versions, "problems": maker.problems, "files": results,
                                     "shown to notice faults in": sorted(spoiled)}, indent=2) + "\n", encoding="utf-8")
    print(f"{good} of {len(results)} files agree, {len(maker.problems)} could not be made; faults noticed in {sorted(spoiled)}")
    print("\n".join(f"{name}: {version}" for name, version in maker.versions.items()))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
