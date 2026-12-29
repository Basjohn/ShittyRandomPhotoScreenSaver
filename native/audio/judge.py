"""FFmpeg as the second judge of every decoder, on GitHub's runner only (``.github/workflows/audio-module.yml``).

``judge_files.py`` makes files with many encoders. Each is unpacked twice: by the core, through its test program, and by
the pinned FFmpeg package. FFmpeg is a judge here and nothing else: it is never linked and never shipped.

Lossless files must be the same sample by sample, as FFmpeg's and as the original. Two correct decoders of a lossy format
agree within a tolerance; the table below says how far and why. Length, start, level, speakers and rate must agree in every
format. For the first file of each kind the judge also spoils the core's sound in several ways and must notice every one. Of a
file that breaks off the core must play every whole packet, not one frame more, fade out and say that it is cut short.

Opus is judged twice. FFmpeg's libopus decoder has to agree in all of the format's modes. FFmpeg's own decoder shares no
line with it, but turns speech into 48 kHz with another filter than the format's reference. So it is asked for music only,
and what it says goes through the format's own conformance tool (RFC 6716, 6.1).

AAC may tell of a band that it is noise, and how loud. Which noise is free, so two decoders never agree there. The core
unpacks each file twice, with other noise the second time, and what differs then is noise. There FFmpeg's sound may be as far
from the core's as the core's two are from each other, and must be as loud. Everywhere else it is held to the same tolerance.

Files that change on the way or are wrong about themselves are judged in ``judge_outside.py``, part by part. How loud and
how high every whole file is, by the core's one pass over it, is judged in ``judge_loudness.py``.

HE-AAC is judged by its original too: where a file tells the encoder's delay, the core has to begin and to end with it to the
frame, which FFmpeg does not (it leaves the upper half's delay in). FFmpeg's sound is held against it from where the core begins,
sample by sample and band by band. ``judge_drawn.py`` does the same with songs that the core's test program draws at random, and
published files bring the sound of the format's own decoder.

HE-AAC v2 has two sides. The core places its sounds between them and leaves out how wide they are, which it must say. So FFmpeg's sides are no
measure for ours as they stand, and the core's test program writes three copies of each file. In one it crosses out what makes two sides of it:
that channel is judged sample by sample. In the second it leaves out how alike the sides are: then FFmpeg's, too, differ in nothing but their
loudness. The format cuts the lowest bands finer than ours all the same, so in the third they have one level each, and there both sides are
judged to rounding, in every band (``in_two``). The file itself, as FFmpeg plays it, has to have in each band the mean power that the core's
sound has, and on neither side more than a late copy of the sound can add.

What the songs say of themselves (title, artists, cover, ...) is read by both as well: ``judge_notes.py``.

    python native/audio/judge.py --program FILE --opus-compare FILE --work DIR --json FILE [--only WORD]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache, partial
from pathlib import Path

import av
import numpy as np

import apple_files
import judge_drawn
import judge_files
import judge_loudness
import judge_notes
import judge_outside

TYPES = {"s16": np.int16, "s32": np.int32, "f32": np.float32, "f64": np.float64}
SPEAKERS = {"FL": 0x1, "FR": 0x2, "FC": 0x4, "LFE": 0x8, "BL": 0x10, "BR": 0x20, "FLC": 0x40, "FRC": 0x80, "BC": 0x100,
            "SL": 0x200, "SR": 0x400, "NONE": 0}  # FFmpeg says NONE where a file names no speakers
#: Files of encoders these runners do not have (apple_files.py).
KEPT = Path(__file__).resolve().parent / "tests" / "apple"
#: What the core does not play. It must say so in plain words, and not play half of what is there.
REFUSED = {"old_ape", "refused"}
#: HE-AAC. In mono FFmpeg gives two equal sides, because a file may turn out to be of the second version.
HIGH = ("he_aac", "he_aac_mono", "he_aac_v2")
PIECE = 8192  # frames at each end of a song that are held against its original
MOST_KEPT = 10  # refused files that go beside the report
#: The largest mean error and the largest single one, full scale being 1. MP3: ISO 11172-4 and 13818-4, for a decoder of
#: full accuracy. Nobody publishes one for Vorbis, and the one for Opus is made for the ear. But decoders that all compute
#: in 32 bit floats or finer, AAC's too, differ by their rounding only: one step of 24 bit sound in the mean, eight at the
#: furthest. The way to HE-AAC's upper half is longer: Docs/Future_Work/ShittyMusicPlayer/07_HE_AAC.md computes it.
TOLERANCES = {"mp3": (2 ** -15 / math.sqrt(12), 2 ** -14), "vorbis": (2 ** -23, 2 ** -20), "opus": (2 ** -23, 2 ** -20),
              "aac": (2 ** -23, 2 ** -20), "he_aac": (2 ** -21, 2 ** -19), "he_aac_mono": (2 ** -21, 2 ** -19),
              "he_aac_v2": (2 ** -21, 2 ** -19)}
#: The published HE-AAC songs come in 16 bits, with a noise of up to a step on them or cut off: in steps, in the mean and at most.
REFERENCE = 0.51, 1.51
#: Noise, in decibels: how much further FFmpeg's sound may be from the core's than the core's is from itself with other noise,
#: in any band of 1 kHz and any half second; and how far all noise together may be off in loudness.
FURTHER, LOUDNESS = 20, 0.5


#: What the limiter does to each file on a shared device: percent of its frames, decibels at the deepest, milliseconds at the longest.
#: First as if only the samples counted, then as it is.
TURNED: dict[str, list[list[float]]] = {}


@dataclass
class Unpacked:
    rate: int
    layout: int
    data: np.ndarray    # frames by channels
    told: int = -1      # frames, before anything was unpacked
    said: str = ""
    speech: bool = False  # Opus: some of it is packed as speech
    noise: np.ndarray | None = None  # AAC: what changes when the core draws other noise, if anything does
    measured: dict | None = None     # what the one pass over the file finds out
    needs: int = -1   # HE-AAC: packets that must be unpacked before the hungriest one, to sound as it does without a jump
    rounds: Callable[[], np.ndarray] | None = None  # HE-AAC: what 32 bit roundings make of this very file, by rounds, frames and channels


def asked(program: Path, file: Path, scratch: Path, jumps: int = 0, again: Path | None = None, part: int = 0) -> dict:
    """What the core says about a file, or about the part of it that begins at the byte ``part``; the sound goes into
    ``scratch``, and with other noise into ``again``."""
    more = ["--again", str(again)] if again else ["--part", str(part)]
    done = subprocess.run([str(program), "--unpack", str(file), "--to", str(scratch), "--jumps", str(jumps), *more],
                          capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise ValueError(f"the core's program ends with {done.returncode}: {(done.stdout + done.stderr).strip()[:500]}")
    told = json.loads(done.stdout)
    if told.get("turned"):
        TURNED[file.name] = told["turned"]
    return told


def ours(program: Path, file: Path, scratch: Path, jumps: int, is_aac: bool, is_cut: bool = False, *, not_played: str = "", says: str = "") -> Unpacked:
    """``says``: what the core must say at the end though nothing is damaged; ``not_played``: and what from the beginning on."""
    again = scratch.with_name("again.raw") if is_aac else None
    told = asked(program, file, scratch, jumps, again)
    if "rate" not in told:
        raise ValueError(f"the core refuses it: {told['fault']}: {told['reason']}")
    data = np.fromfile(scratch, TYPES[told["type"]]).reshape(-1, told["channels"])
    scratch.unlink()
    if told["fault"] != ("cut_short" if is_cut else "unsupported" if says else "") or told["gaps"] or (says and told["reason"] != says):
        raise ValueError(f"the core finds something wrong: {told['fault']} {told['reason']} gaps {told['gaps']}")
    if not told["not_played"] == told["measured"]["not_played"] == not_played:
        raise ValueError(f"of what is not played it says {told['not_played']!r} and {told['measured']['not_played']!r}, not {not_played!r}")
    if told["next"]:
        raise ValueError(f"the core finds a further part at the byte {told['next']}")
    noise = None
    if again:
        other = np.fromfile(again, TYPES[told["type"]]).reshape(-1, told["channels"])
        again.unlink()
        noise = None if np.array_equal(data, other) else data.astype(np.float64) - other
    if not is_cut and told["measured"]["frames"] != len(data):  # of a cut one the pass tells the length that was promised
        raise ValueError(f"the pass that measures it finds {told['measured']['frames']} frames, not {len(data)}")
    return Unpacked(told["rate"], told["layout"], data, -1 if is_cut else told["told"], f"{told['type']}, {told['bits']} bit",
                    noise=noise, measured=told["measured"], needs=told["needs"])


def rounded(program: Path, file: Path, scratch: Path, channels: int) -> np.ndarray:
    """What 32 bit roundings make of an encoder's file, by the format's plain formulas (tests/rounded.cpp). They must also give the core's
    own sound, but for the one rounding at its end: a fault of ours is no rounding."""
    made = scratch.with_name("rounded.raw")
    done = subprocess.run([str(program), "--rounded", str(file), str(made)], capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise ValueError(f"the core's program cannot compute it: {(done.stdout + done.stderr).strip()[:500]}")
    told = json.loads(done.stdout)
    if not told["from the formulas"] <= 2 ** -24 * max(told["loudest"], 1):
        raise ValueError(f"the core is {told['from the formulas']:.2e} from the format's formulas")
    data = np.fromfile(made, "<f4").reshape(judge_drawn.ROUNDS, -1, channels).astype(np.float64)
    made.unlink()
    return data


def in_parts(program: Path, file: judge_files.File, scratch: Path) -> tuple[list[Unpacked], list[int]]:
    """Every part of a file whose sound changes on the way, and the byte at which each begins."""
    parts, places, place = [], [], 0
    while not places or place:
        told = asked(program, file.path, scratch, 0 if file.gaps or file.says else 8, part=place)
        if "rate" not in told:
            raise ValueError(f"the core refuses part {len(parts) + 1}: {told['fault']}: {told['reason']}")
        data = np.fromfile(scratch, TYPES[told["type"]]).reshape(-1, told["channels"])
        scratch.unlink()
        if told["reason"] != file.says or told["gaps"] != file.gaps:
            raise ValueError(f"part {len(parts) + 1}: it says {told['reason']!r} with gaps {told['gaps']}, "
                             f"not {file.says!r} with {file.gaps}")
        parts.append(Unpacked(told["rate"], told["layout"], data, told["told"], f"{told['type']}, {told['bits']} bit"))
        places.append(place)
        place = told["next"]
    return parts, places


def odd(program: Path, file: judge_files.File, scratch: Path, spoiled: dict[str, list[str]]) -> dict:
    """A file that is judged in ``judge_outside.py``: the figures, and under "wrong" everything that is."""
    parts, places = in_parts(program, file, scratch)
    whole = file.path.read_bytes()
    if file.judge == "frames":
        others = judge_outside.flac_parts(whole)

        def verdict(mine: list[Unpacked]) -> dict:
            return {"wrong": judge_outside.frames_agree(mine, others)}
    else:
        references = [np.fromfile(path, "<i2").astype(np.float64) for path in file.references]

        def verdict(mine: list[Unpacked]) -> dict:
            if not references:  # there is none of this file: only what the core says of it counts
                return {"wrong": []}
            if len(mine) != len(references):
                return {"wrong": [f"{len(mine)} parts, there are {len(references)}"]}
            all_ = [judge_outside.vector_agrees(one, whole[place:], reference, file.gaps, bool(file.says))
                    for one, place, reference in zip(mine, places, references)]
            return {name: max(one[name] for one in all_) for name in ("mean", "furthest")} \
                | {"wrong": [text for one in all_ for text in one["wrong"]]}
    figures = verdict(parts)
    last = parts[-1]
    if not figures["wrong"] and file.judge not in spoiled and last.data.shape[1] == 2 and len(parts) > (file.judge == "frames"):
        def change(**what) -> list[Unpacked]:
            return [*parts[:-1], replace(last, **what)]
        data, one = last.data, last.data.copy()
        one[len(one) // 2, 1] = one[len(one) // 2, 1] / 2 + (100 if data.dtype.kind != "f" else 2 ** -12)
        bad = {"a frame late": change(data=np.concatenate([data[:1], data[:-1]])),
               "a frame short": change(data=data[:-1], told=-1),
               "one percent quieter": change(data=(data * 0.99).astype(data.dtype)),
               "another rate": change(rate=last.rate + 1),
               "left and right changed": change(data=data[:, ::-1]),
               "one sample wrong": change(data=one),
               "a part too many": [*parts, last],
               **{name: change(data=sound) for name, sound in no_numbers(data).items()}}
        spoiled[file.judge] = [name for name, mine in bad.items() if not verdict(mine)["wrong"]]
        figures["wrong"] += [f"the judge would not notice: {name}" for name in spoiled[file.judge]]
    return {"encoder": file.encoder, "ours": " and ".join(dict.fromkeys(one.said for one in parts)),
            "parts": [[one.rate, one.data.shape[1], len(one.data)] for one in parts], "says": file.says, **figures}


def drawn(program: Path, file: judge_files.File, scratch: Path, spoiled: dict[str, list[str]]) -> dict:
    """A song that the core's test program has drawn: its sound must be FFmpeg's."""
    unpacked = ours(program, file.path, scratch, 0, False, not_played=file.not_played)
    mine, channels = unpacked.data.astype(np.float64), unpacked.data.shape[1]
    other = theirs(file.path)
    rounded, *bad = (np.fromfile(path, "<f4").astype(np.float64).reshape(-1, channels) for path in file.references)
    names = [path.stem.replace("_", " ") for path in file.references[1:]]
    wrong = [] if unpacked.rate == other.rate == file.rate else [f"rate {unpacked.rate}, FFmpeg {other.rate}, drawn {file.rate}"]
    data = other.data.astype(np.float64)
    if channels == 1 and data.shape[1] == 2:  # FFmpeg keeps room for a second side, which is not in the file
        if not np.array_equal(data[:, 0], data[:, 1]):
            wrong.append("FFmpeg's two sides are not the same")
        data = data[:, :1]
    if mine.shape != data.shape:
        return {"encoder": file.encoder, "wrong": [*wrong, f"{mine.shape} frames and channels, FFmpeg {data.shape}"]}
    figures = judge_drawn.judged(mine, data, rounded, file.packet, {**dict(zip(names, bad)), **no_numbers(mine)} if bad else {})
    if bad:
        spoiled.setdefault("drawn", []).extend(name for name, one in figures["refused"].items() if not one["missed"])
    for path in file.references:
        path.unlink()
    return {"encoder": file.encoder, "rate": file.rate, "channels": channels, "frames": len(mine),
            **figures, "wrong": wrong + figures["wrong"]}


def lowest(program: Path, file: judge_files.File, scratch: Path, spoiled: dict[str, list[str]]) -> dict:
    """A drawn song of HE-AAC v2 in which each of the lowest bands has a level of its own: whether the core puts them where FFmpeg does."""
    mine = ours(program, file.path, scratch, 0, False, not_played=file.not_played).data.astype(np.float64)
    other = theirs(file.path).data.astype(np.float64)
    if mine.shape != other.shape or mine.shape[1] != 2:
        return {"encoder": file.encoder, "wrong": [f"{mine.shape} frames and channels, FFmpeg {other.shape}"]}
    figures = judge_drawn.by_lowest(mine, other, file.packet)
    bad = {"grouped otherwise": np.fromfile(file.references[0], "<f4").reshape(-1, 2).astype(np.float64)[:len(mine)], **no_numbers(mine)}
    figures["refused"] = {name: judge_drawn.by_lowest(sound, other, file.packet) for name, sound in bad.items()}
    missed = [name for name, one in figures["refused"].items() if not one["wrong"]]
    spoiled.setdefault("lowest", []).extend(missed)
    file.references[0].unlink()
    return {"encoder": file.encoder, "rate": file.rate, "channels": 2, "frames": len(mine), **figures,
            "wrong": figures["wrong"] + [f"the judge would not notice: {name}" for name in missed]}


def referenced(program: Path, file: judge_files.File, scratch: Path, spoiled: dict[str, list[str]]) -> dict:
    """HE-AAC with the sound of the format's own decoder beside it, in 16 bits. What is too soft for those is held against FFmpeg's, band
    by band."""
    mine = ours(program, file.path, scratch, 0, False)  # their headers change on the way: behind a jump other noise is as right
    reference = np.fromfile(file.references[0], "<i2").reshape(-1, mine.data.shape[1]).astype(np.float64)
    other = theirs(file.path, is_all=True).data.astype(np.float64)
    figures = {"encoder": file.encoder, "rate": mine.rate, "channels": mine.data.shape[1], "frames": len(mine.data)}

    def verdict(data: np.ndarray) -> dict:
        if not data.shape == reference.shape == other.shape:
            return {"wrong": [f"{data.shape} frames and channels, the reference {reference.shape}, FFmpeg {other.shape}"]}
        off = data * 32768.0 - reference
        off -= np.rint(off.mean() * 2) / 2  # one that is cut off lies half a step lower
        found = {"mean": float(np.sqrt(np.mean(off ** 2))), "furthest": float(np.abs(off).max())}
        good = found["mean"] <= REFERENCE[0] and found["furthest"] <= REFERENCE[1]
        wrong = [] if good else [f"mean {found['mean']:.3f}, furthest {found['furthest']:.3f} steps from the reference"]
        bands = judge_drawn.agrees(data, other, None, file.packet)
        if bands["missed"]:
            wrong.append(judge_drawn.missed(bands))
        return found | {"bands": bands["over"], "wrong": wrong}

    data = mine.data.astype(np.float64)
    figures |= verdict(data)
    if figures["wrong"]:
        return figures
    figures["furthest from FFmpeg"] = float(np.abs(data - other).max())
    one, late = data.copy(), data.copy()
    one[len(one) // 2, -1] += 2 ** -13
    # Where the two decoders are furthest apart, a fault must not hide behind that; nor where there is hardly any sound.
    at, channel = np.unravel_index(int(np.abs(data - other).argmax()), data.shape)
    number = at // file.packet
    late[number * file.packet + 1:(number + 1) * file.packet, channel] = data[number * file.packet:(number + 1) * file.packet - 1, channel]
    piece = slice(number * file.packet, (number + 1) * file.packet)
    furthest = int(judge_drawn.energies(data[piece] - other[piece], file.packet)[0, :, channel].argmax())
    bands = judge_drawn.energies(other, file.packet)[1:-1]
    bands[bands <= bands.max(axis=(1, 2), keepdims=True) * judge_drawn.SOUNDING] = np.inf
    softest = np.unravel_index(int(bands.argmin()), bands.shape)
    bad = {"a frame late": np.concatenate([data[:1], data[:-1]]), "a frame short": data[:-1], "one percent quieter": data * 0.99,
           "one sample wrong": one, "left and right changed": data[:, [1, 0, *range(2, data.shape[1])]],
           "a frame late where FFmpeg's is furthest": late,
           "a level one step off where FFmpeg's is furthest": judge_drawn.louder(data, file.packet, number, furthest, channel),
           "a level one step off where it is softest": judge_drawn.louder(data, file.packet, softest[0] + 1, softest[1], softest[2]),
           **no_numbers(data)}
    missed = [name for name, sound in bad.items() if not verdict(sound)["wrong"]]
    spoiled[file.judge] = spoiled.get(file.judge, []) + missed
    return figures | {"wrong": [f"the judge would not notice: {name}" for name in missed]}


@dataclass
class Copies:
    """An HE-AAC v2 file as the core's test program writes it anew (tests/crossed.cpp)."""
    one: Path    # nothing in it says that there are two sides
    alike: Path  # nor in this one how alike they are: only how loud each is
    even: Path   # and in this one each band of the filterbank has one level, so that the format cuts none into pieces
    later: Path  # a file of the packets from the first one on that says something of two sides, unless it is one of frames already
    first: int   # the number of that one


def crossed(program: Path, file: Path, scratch: Path) -> Copies:
    """In every packet what is said of the two sides must end to the bit where the packet says that it does: so it was read as it was meant."""
    one, alike, even, later = (scratch.with_name(f"{name}_{file.name}").with_suffix(suffix)
                               for name, suffix in (("one", file.suffix), ("alike", file.suffix), ("even", file.suffix), ("later", ".aac")))
    copies = (file, one, alike, even, *([] if file.suffix == ".aac" else [later]))
    done = subprocess.run([str(program), "--cross-out", *map(str, copies)], capture_output=True, text=True, errors="replace")
    if done.returncode or not (told := json.loads(done.stdout))["marks"]:
        raise ValueError(f"nothing is crossed out in it: {(done.stdout + done.stderr).strip()[:500]}")
    if told["ends"] != told["marks"]:
        raise ValueError(f"in {told['marks'] - told['ends']} of {told['marks']} packets what is said of the two sides ends elsewhere than it says")
    return Copies(one, alike, even, later, told["first"])


def placed(program: Path, file: Path, folder: Path) -> dict[str, np.ndarray]:
    """What the core's test program computes of an HE-AAC v2 file's two sides by the formulas (tests/rounded.cpp): that the core's are the same, and
    sounds that turn them into others."""
    folder.mkdir(exist_ok=True)
    done = subprocess.run([str(program), "--placed", str(file), str(folder)], capture_output=True, text=True, errors="replace")
    if done.returncode:
        raise ValueError(f"the core's program cannot compute its sides: {(done.stdout + done.stderr).strip()[:500]}")
    told = json.loads(done.stdout)
    if not told["from the formulas"] <= 2 ** -24 * max(told["loudest"], 1):
        raise ValueError(f"its sides are {told['from the formulas']:.2e} from the formulas")
    return {name: np.fromfile(folder / f"{name}.raw", "<f4").reshape(-1, 2) for name in told["sounds"]}


def in_two(program: Path, file: Path, scratch: Path, mine: np.ndarray, copies: Copies, first: int, noticed: dict[str, bool],
           reference: np.ndarray | None = None) -> dict:
    """HE-AAC v2: the core's two sides, which begin at the frame ``first`` of the coded sound. Those of the copy EVEN are FFmpeg's to rounding. Of the
    file itself they are the formulas' only, for FFmpeg cuts its lowest bands finer; how far the two are apart is told. ``reference``: the
    sides as the format's own decoder makes them, of all the coded sound. ``noticed`` learns which misplaced sounds were refused."""
    folder, packet, end = scratch.with_name("placed"), 2048, first + len(mine)
    begin = max(-(-first // packet), judge_drawn.SETTLED) * packet
    sounds = {"song": theirs(file, is_all=True).data, "alike": theirs(copies.alike, is_all=True).data, "way": placed(program, file, folder)["straight"],
              "even": theirs(copies.even, is_all=True).data, **placed(program, copies.even, folder)}
    ours_even = ours(program, copies.even, scratch, 0, False, not_played="width").data
    if len(ours_even) != len(mine) or min(map(len, sounds.values())) < end or end - begin < 4 * packet:
        raise ValueError(f"{len(mine)} frames in two channels, {len(ours_even)} of the copy, FFmpeg {len(sounds['song'])}")
    mine, mine_even = (sound[begin - first:].astype(np.float64) for sound in (mine, ours_even))
    sounds = {name: sound[begin:end].astype(np.float64) for name, sound in sounds.items()}
    song, alike, way, even, straight = (sounds.pop(name) for name in ("song", "alike", "way", "even", "straight"))

    def verdict(sound: np.ndarray) -> dict:
        return judge_drawn.by_levels(sound, even, straight, packet)
    figures = verdict(mine_even)
    figures["apart"] = {"by the width": judge_drawn.side_by_side(alike, song, packet),
                        "by the way between two levels": judge_drawn.side_by_side(mine, mine + way, packet),
                        "by the lowest bands": judge_drawn.side_by_side(mine + way, alike, packet),
                        "all together": judge_drawn.side_by_side(mine, song, packet)}
    for name, sides in {"FFmpeg": song, **({} if reference is None else {"the format's own decoder": reference[begin:end]})}.items():
        figures[f"louder than {name}"] = louder = judge_drawn.louder_sides(sides, alike, packet)
        if not louder <= judge_drawn.MOMENT:
            figures["wrong"].append(f"a side of {name}'s is {louder:.1f} dB louder than its level and a late copy make it")
        name = f"the other side's levels, beside {name}"
        noticed[name] = noticed.get(name, False) or not judge_drawn.louder_sides(sides[:, ::-1], alike, packet) <= judge_drawn.MOMENT
    late = np.concatenate([mine_even[:1], mine_even[:-1]])
    bad = {"the sides swapped": mine_even[:, ::-1], "two sides a frame late": late, "two sides one percent quieter": mine_even * 0.99,
           **no_numbers(mine_even), **{name.replace("_", " "): mine_even + off for name, off in sounds.items()}}
    for name, sound in bad.items():
        refused = bool(verdict(sound)["wrong"])
        noticed[name] = noticed.get(name, False) or refused
        if not refused and np.abs(sound - mine_even).max() > 1e-3:  # where nothing moves the packet before is as good
            figures["wrong"].append(f"the judge would not notice: {name}")
    return figures


def two_sides(mine: np.ndarray, two: np.ndarray, packet: int, noticed: dict[str, bool]) -> dict:
    """HE-AAC v2: the core's one channel beside both sides as another decoder makes them. ``noticed`` learns which sounds that are
    not the core's were refused. Not in every song do they differ from it, but each has to be refused in one of them."""
    figures = judge_drawn.as_two(mine, two, packet)
    louder, lines = mine[:, 0].copy(), np.fft.rfft(mine[:, 0])
    band = np.arange(len(lines)) * 2 * packet // len(mine) // (2 * judge_drawn.LINES)
    louder += np.fft.irfft(np.where(band == figures["loudest"], lines, 0), len(mine)) * (10 ** (1.5 / 20) - 1)
    hole, whole = mine.copy(), len(mine) // packet
    hole[packet * int((mine[:whole * packet, 0].reshape(whole, packet) ** 2).sum(axis=1).argmax()):][:packet] = 0
    always = {"silence": mine * 0, "a hole of one packet": hole, "a band one step of its level louder": louder[:, None],
              "3 dB louder": mine * math.sqrt(2), "its lower half alone": np.fft.irfft(np.where(band < packet // judge_drawn.LINES // 4, lines, 0), len(mine))[:, None], **no_numbers(mine)}
    for name, sound in {**always, "the left side alone": two[:, :1], "the right side alone": two[:, 1:],
                        "the sum of both sides": two.mean(axis=1, keepdims=True)}.items():
        refused = bool(judge_drawn.as_two(sound, two, packet)["wrong"])
        noticed[name] = noticed.get(name, False) or refused
        if name in always and not refused:
            figures["wrong"].append(f"the judge would not notice: {name}")
    return figures


def theirs(file: Path, decoder: str = "", is_cut: bool = False, is_all: bool = False) -> Unpacked:
    """By FFmpeg's usual decoder for the format, or by the one named. Of a cut file what it has until it gives up. ``is_all``:
    with what an encoder put in front and behind."""
    parts, speech = [], False
    with av.open(str(file)) as opened:
        stream = opened.streams.audio[0]
        codec = stream.codec_context
        if decoder:
            codec = av.CodecContext.create(decoder, "r")
            codec.extradata = stream.codec_context.extradata
            codec.options = {"request_sample_fmt": "flt"}
        elif is_all:
            codec.options = {"flags2": "+skip_manual"}
        for packet in opened.demux(stream):
            speech = speech or (packet.size > 0 and stream.codec_context.name == "opus" and bytes(packet)[0] >> 3 < 16)
            try:
                frames = codec.decode(packet)
            except av.error.InvalidDataError:
                if not is_cut:
                    raise
                break
            for frame in frames:
                part = frame.to_ndarray()
                parts.append(part.T if frame.format.is_planar else part.reshape(-1, frame.layout.nb_channels))
                rate, layout = frame.sample_rate, sum(SPEAKERS[one.name] for one in frame.layout.channels)
        said = codec.codec.name
    if not parts:
        raise ValueError("FFmpeg finds no sound in it")
    data = np.concatenate(parts)
    if data.dtype == np.uint8:
        data = (data.astype(np.int16) - 128) << 8
    return Unpacked(rate, layout, data, said=said, speech=speech)


def referenced_as_one(program: Path, file: judge_files.File, scratch: Path, noticed: dict[str, bool]) -> dict:
    """A published song of HE-AAC v2, with both sides as the format's own decoder makes them beside it. It becomes that only on its way, so
    the core plays one channel. Its packets from there on are judged as a file of their own, in two."""
    mine, copies = ours(program, file.path, scratch, 0, False, says=file.says), crossed(program, file.path, scratch)
    data, other = mine.data.astype(np.float64), theirs(copies.one, is_all=True).data.astype(np.float64)
    reference = np.fromfile(file.references[0], "<i2").reshape(-1, 2) / 32768.0
    two = theirs(file.path, is_all=True).data.astype(np.float64)
    figures = {"encoder": file.encoder, "rate": mine.rate, "channels": data.shape[1], "frames": len(data), "says": file.says, "wrong": []}
    if not (data.shape[1] == 1 and len(data) == len(reference) == len(two) == len(other)):
        return figures | {"wrong": [f"{data.shape} frames and channels, the reference {reference.shape}, FFmpeg {two.shape}"]}

    def verdict(sound: np.ndarray) -> dict:
        off = sound - other[:, :1]
        found = {"mean": float(np.sqrt(np.mean(off ** 2))), "furthest": float(np.abs(off).max())}
        mean, furthest = TOLERANCES["he_aac_v2"]
        good = found["mean"] <= mean and found["furthest"] <= furthest
        bands = judge_drawn.agrees(sound, other[:, :1], None, file.packet)
        return found | {"bands": bands["over"], "wrong": ([] if good else [f"mean {found['mean']:.2e}, furthest {found['furthest']:.2e} from FFmpeg's one channel"])
                        + ([judge_drawn.missed(bands)] if bands["missed"] else [])}
    figures |= verdict(data)
    if not np.array_equal(other[:, 0], other[:, -1]):
        figures["wrong"].append("FFmpeg's two sides are not the same")
    bad = {"a frame late": np.concatenate([data[:1], data[:-1]]), "one percent quieter": data * 0.99, **no_numbers(data)}
    figures["wrong"] += [f"the judge would not notice: {name}" for name, sound in bad.items() if not verdict(sound)["wrong"]]
    for name, sides in (("the reference", reference), ("FFmpeg", two)):
        figures[f"beside {name}"] = found = two_sides(data, sides, file.packet, noticed)
        figures["wrong"] += [f"{name}: {one}" for one in found.pop("wrong")]
    both, first = ours(program, copies.later, scratch, 0, False, not_played="width"), copies.first
    figures["in two"] = found = in_two(program, copies.later, scratch, both.data, crossed(program, copies.later, scratch), 0, noticed,
                                       reference[first * file.packet:])
    figures["wrong"] += [f"in two channels: {one}" for one in found.pop("wrong")]
    return figures


def shift(one: np.ndarray, other: np.ndarray) -> int:
    """By how many frames the first begins later than the second."""
    n = min(len(one), len(other), 1 << 17)
    size = 2 * n
    match = np.fft.irfft(np.fft.rfft(one[:n].sum(1), size) * np.conj(np.fft.rfft(other[:n].sum(1), size)), size)
    best = int(np.argmax(match))
    return best if best < n else best - size


def lateness(sound: np.ndarray, original: np.ndarray) -> list[float]:
    """By how many frames a sound is later than its original, at the original's beginning and at its end, finer than one frame. By
    what lies below 5 kHz at 44.1: that is the same in every packing."""
    whole = shift(sound, original)
    found = []
    for at in (0, len(original) - PIECE):
        one, two = (np.fft.rfft(np.take(data, range(first, first + PIECE), axis=0, mode="clip") * np.hanning(PIECE)[:, None], 2 * PIECE, axis=0)
                    for data, first in ((sound, at + whole), (original, at)))
        cross = (one * np.conj(two)).sum(1)
        cross[:len(cross) // 80] = cross[len(cross) // 4:] = 0
        match = np.fft.irfft(cross, 16 * PIECE)
        best = int(np.argmax(match))
        found.append(whole + (best if best < 8 * PIECE else best - 16 * PIECE) / 8)
    return found


def out_of_place(file: judge_files.File, late: list[float], rate: int, units: int | None) -> str:
    """What is wrong with where a sound lies on its original: ``late`` frames behind it, at the beginning and at the end."""
    tells = file.path.suffix == ".m4a"  # a file of frames cannot tell the encoder's delay, so all of it is played
    # fdkaac counts its delay in the lower half's frames and tells one too few: such a file begins up to one and a half early. Every other
    # one is exact.
    early = 1.5 if file.encoder.startswith("fdkaac") and units == rate // 2 else 0.5
    good = abs(late[1] - late[0]) <= 0.5 and (not tells or -early <= late[0] <= 0.5)
    return "" if good else f"begins {late[0]:+.2f} frames later than the original and ends {late[1]:+.2f} later"


def cut_wrongly(file: judge_files.File, mine: Unpacked, other: Unpacked, figures: dict) -> list[str]:
    """What the judge would let pass, did the core cut one frame more or less off an exact file. FFmpeg's sound is all there is."""
    first, channels = figures["in FFmpeg's from"], mine.data.shape[1]
    passed = []
    for name, step in (("one frame more cut off at the beginning", 1), ("one frame less cut off at the beginning", -1)):
        sound = other.data[first + step:first + step + len(mine.data), :channels].astype(np.float64)
        if not out_of_place(file, lateness(sound, file.original), mine.rate, figures.get("units")):
            passed.append(name)
    return passed


def beside_original(file: judge_files.File, mine: Unpacked, other: Unpacked, figures: dict) -> Unpacked:
    """HE-AAC: whether the core's sound lies on the original, and FFmpeg's from where the core begins on."""
    wrong, sound = figures["wrong"], mine.data.astype(np.float64)
    tells = file.path.suffix == ".m4a"
    figures["later than the original"] = lateness(sound, file.original)
    if off := out_of_place(file, figures["later than the original"], mine.rate, figures.get("units")):
        wrong.append(off)
    if tells and len(sound) != len(file.original):
        wrong.append(f"{len(sound)} frames, the original {len(file.original)}")
    data = other.data
    if mine.data.shape[1] == 1 and data.shape[1] == 2:
        if not np.array_equal(data[:, 0], data[:, 1]):
            wrong.append("FFmpeg's two sides are not the same")
        data, other = data[:, :1], replace(other, layout=mine.layout)
    first = figures["in FFmpeg's from"] = -shift(sound, data.astype(np.float64))
    if first < 0 or (first and not tells):
        wrong.append(f"begins at the frame {first} of FFmpeg's")
    return replace(other, data=data[max(first, 0):max(first, 0) + len(sound) if tells else None])


def energy(data: np.ndarray, many: int, wide: int) -> np.ndarray:
    """In pieces of ``many`` times 1024 frames and bands of ``wide`` lines, 1024 of which reach up to half the rate. The last
    piece ends where the sound does."""
    window = np.hanning(2048)[:, None]
    blocks = np.stack([np.abs(np.fft.rfft(data[at:at + 2048] * window, axis=0)) ** 2
                       for at in (*range(0, len(data) - 2048, 1024), len(data) - 2048)])
    return np.add.reduceat(np.add.reduceat(blocks, np.arange(0, len(blocks), many), axis=0), np.arange(0, 1025, wide), axis=1)


def beside_noise(one: np.ndarray, noise: np.ndarray, other: np.ndarray, rate: int, mean: float) -> tuple[float, float | None]:
    """In decibels: how much further FFmpeg's sound is from the core's than the core's from itself with other noise, at the
    worst place, and how much louder the core's noise is than FFmpeg's, in the mean of all places that are nothing
    else. None: too few. ``mean``: of what rounding does."""
    rounding = np.random.default_rng(1).normal(0, mean, one.shape)  # all that may be where no noise is
    own, apart, least = (energy(data, max(rate // 2048, 1), max(round(2048000 / rate), 1)) for data in (noise, one - other, rounding))
    further = float(10 * np.log10(((apart + least) / (own + least)).max()))
    apart, mine, its = (energy(data, 1, 8) for data in (one - other, one, other))
    pure = apart > (mine + its) / 2  # nothing but noise: two of a kind are twice as far apart as each is loud
    return further, float(10 * np.log10(mine[pure] / its[pure]).mean()) if pure.sum() >= 200 else None


def opus_quality(compare: Path, mine: np.ndarray, other: np.ndarray, scratch: Path) -> str | None:
    """The verdict of Opus' own conformance tool for each pair of channels; None: it passes."""
    n = min(len(mine), len(other))
    for first in range(0, mine.shape[1], 2):
        names = []
        for name, data in (("other", other), ("mine", mine)):
            pair = data[:n, [first, min(first + 1, data.shape[1] - 1)]]
            names.append(scratch.with_name(f"{name}.sw"))
            np.clip(np.rint(pair * 32768), -32768, 32767).astype("<i2").tofile(names[-1])
        done = subprocess.run([str(compare), "-s", *map(str, names)], capture_output=True, text=True, errors="replace")
        for name in names:
            name.unlink()
        if done.returncode:
            return f"Opus' own tool on FFmpeg's own decoder: {done.stderr.strip()[-200:]} ({done.returncode})"
    return None


def compared(file: judge_files.File, mine: Unpacked, other: Unpacked) -> dict:
    """The figures, and under "wrong" everything that is."""
    wrong: list[str] = []
    figures: dict = {"encoder": file.encoder, "ours": mine.said, "decoder": other.said, "rate": mine.rate,
                     "channels": mine.data.shape[1], "frames": len(mine.data), "wrong": wrong}
    if file.judge in HIGH:
        figures |= {"needs": mine.needs, **(judge_files.told_by_mp4(file.path.read_bytes()) if file.path.suffix == ".m4a" else {})}
        other = beside_original(file, mine, other, figures)
    if mine.rate != other.rate:
        wrong.append(f"rate {mine.rate}, FFmpeg {other.rate}")
    if other.layout and mine.layout != other.layout:
        wrong.append(f"speakers {mine.layout:#x}, FFmpeg {other.layout:#x}")
    if mine.told not in (-1, len(mine.data)):
        wrong.append(f"{mine.told} frames were promised")
    # FFmpeg takes off what an encoder put in front, but not always what it put behind.
    original = round(file.frames * mine.rate / (file.rate or mine.rate))
    if file.frames >= 0 and len(mine.data) != original:
        wrong.append(f"{len(mine.data)} frames, the original {original}")
    whole = file.frames < 0 or file.judge == "published"
    if len(mine.data) > len(other.data) or (whole and len(mine.data) != len(other.data)):
        wrong.append(f"{len(mine.data)} frames, FFmpeg {len(other.data)}")
    if file.sha256 and hashlib.sha256(mine.data.tobytes()).hexdigest() != file.sha256:
        wrong.append("not the original")
    if file.judge == "published":  # the pinned FFmpeg is older than what its project knows of these files
        if hashlib.md5(mine.data.tobytes()).hexdigest() != file.md5:
            wrong.append("not what FFmpeg's project publishes of it")
        return figures
    n = min(len(mine.data), len(other.data))
    if file.judge == "cut" and mine.data.shape == other.data[:n].shape:
        n = max(n - mine.rate // 100, 0)  # behind that it fades
        if (np.abs(mine.data[n:].astype(np.int64)) > np.abs(other.data[n:len(mine.data)].astype(np.int64))).any():
            wrong.append("its end does not fade")
    if mine.data.shape[1] != other.data.shape[1] or not n:
        return figures
    if file.judge in ("same", "like", "cut"):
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
    if not math.isfinite(figures["mean"]):  # every limit below would let it pass
        wrong.append("some of it is no number")
    if mine.noise is not None and not np.isfinite(mine.noise).all():  # it tells how far apart two sounds may be
        wrong.append("some of what the core gave the second time is no number")
        return figures
    figures["shift"] = shift(one, two)
    if figures["shift"]:
        wrong.append(f"begins {figures['shift']} frames later than FFmpeg's")
    if mine.noise is not None:
        figures["further"], louder = beside_noise(one, mine.noise[:n], two, mine.rate, TOLERANCES[file.judge][0])
        if not figures["further"] <= FURTHER:
            wrong.append(f"somewhere {figures['further']:.1f} dB further from FFmpeg's than noise explains")
        if louder is not None:
            figures["louder"] = louder
        if abs(louder or 0) > LOUDNESS:
            wrong.append(f"its noise is {louder:.2f} dB louder than FFmpeg's")
        return figures
    if abs(figures["level"] - 1) > 0.001:
        wrong.append(f"its level is {figures['level']:.5f} of FFmpeg's")
    mean, furthest = TOLERANCES[file.judge]
    begin = -figures.get("in FFmpeg's from", 0) % 2048  # the pieces are the packets
    bands = judge_drawn.agrees(one[begin:], two[begin:], None, 2048) if file.judge in HIGH and n - begin >= 2048 else None
    if bands:
        figures["bands"] = bands["over"]
    far = ~(np.abs(off) <= furthest)
    # A file that breaks a limit is asked what roundings make of itself, and just there it may differ by so much. The mean stays.
    if mine.rounds and bands and (far.any() or bands["missed"]) and figures["mean"] <= mean:
        rounds = mine.rounds()[:, :n]
        explained = figures["rounded"] = {"places": bands["missed"], "samples": int(far.sum())}
        far &= ~(off ** 2 <= judge_drawn.ABOVE_ROUNDING * (rounds ** 2).mean(axis=0))
        number = bands["at"][0] if bands["missed"] else (int((off[begin:] ** 2).max(axis=1).argmax()) // 2048)
        after = np.concatenate([one[begin:] for one in rounds])
        bands = judge_drawn.agrees(one[begin:], two[begin:], after, 2048)
        explained |= {"at worst": bands["over"], "unjudged": bands["unjudged"] / max(bands["places"], 1), "packet": number,
                      "softest": judge_drawn.softest(two[begin:], after, 2048, number)}
        if explained["unjudged"] > judge_drawn.UNJUDGED:
            wrong.append(f"{explained['unjudged']:.1%} of its places prove nothing beside their rounding")
    if figures["mean"] > mean or far.any():
        wrong.append(f"mean error {figures['mean'] * 32768:.4f}, furthest {figures['furthest'] * 32768:.4f} of 16 bit steps")
    if bands and bands["missed"]:
        wrong.append(judge_drawn.missed(bands))
    return figures


def beside_two(figures: dict) -> str:
    text = "".join(f"  {name} at most {one['moment']:.2f} dB at a moment, {one['song']:.2f} dB in a band of the song"
                   for name, one in figures.items() if name.startswith("beside "))
    if two := figures.get("in two"):
        text += f"\n        in two channels: {two['over']:+.1f} dB of what may differ, {two['places']} places"
        text += "".join(f"\n        apart {name}: {one['mean']:.2f} dB in the mean, {one['moment']:.2f} at a moment, {one['song']:.2f} in a band of the song"
                        for name, one in two["apart"].items() if one)
        text += "".join(f"\n        a side {name}: {one:+.2f} dB" for name, one in two.items() if name.startswith("louder than"))
    return text


def no_numbers(data: np.ndarray) -> dict[str, np.ndarray]:
    """The same sound with a last sample that is none."""
    spoiled = {}
    for name, value in (("a sample that is no number", np.nan), ("a sample without end", np.inf)) if data.dtype.kind == "f" else ():
        spoiled[name] = data.copy()
        spoiled[name][-1, 0] = value
    return spoiled


def kind_of(file: judge_files.File) -> str:
    """What is compared with FFmpeg in the same way is one kind."""
    return "same" if file.judge in ("like", "cut", "published") else "he_aac" if file.judge in HIGH else file.judge


def unnoticed(file: judge_files.File, mine: Unpacked, other: Unpacked, figures: dict) -> list[str]:
    """What the judge would let pass, were the core's sound spoiled so. Must be nothing."""
    data = mine.data
    one = data.copy()
    place = np.unravel_index(int(np.abs(data[len(data) // 4:].astype(np.float64)).argmax()), data[len(data) // 4:].shape)
    one[len(data) // 4 + place[0], place[1]] -= 1 if data.dtype.kind != "f" else 2 ** -13 if mine.noise is None else 2 ** -10
    spoiled = {"a frame late": replace(mine, data=np.concatenate([data[:1], data[:-1]])),
               "a frame short": replace(mine, data=data[:-1], told=-1),
               "one percent quieter": replace(mine, data=(data * 0.99).astype(data.dtype)),
               "another rate": replace(mine, rate=mine.rate + 1),
               "one sample wrong": replace(mine, data=one),
               **{name: replace(mine, data=sound) for name, sound in no_numbers(data).items()}}
    if data.shape[1] == other.data.shape[1]:  # of HE-AAC in mono FFmpeg says that it is stereo
        spoiled["another speaker"] = replace(mine, layout=mine.layout ^ 0x600)
    if data.shape[1] > 1:
        spoiled["left and right changed"] = replace(mine, data=data[:, [1, 0, *range(2, data.shape[1])]])
    if explained := figures.get("rounded"):  # in the packet that is let through a wrong level must still be heard
        if not explained["softest"]:
            return [f"any level in the packet {explained['packet']}"]
        begin = -figures["in FFmpeg's from"] % 2048
        wrong = data.astype(np.float64)
        wrong[begin:] = judge_drawn.louder(wrong[begin:], 2048, explained["packet"], *explained["softest"])
        spoiled["a level one step off in the packet that needs its rounding"] = replace(mine, data=wrong)
    if mine.noise is not None:  # the mean of two noises is 3 dB quieter than each, and all the rest is as it was
        spoiled["its noise too quiet"] = replace(mine, data=(data - mine.noise / 2).astype(data.dtype))
        spoiled |= {name + ", the second time": replace(mine, noise=sound) for name, sound in no_numbers(mine.noise).items()}
    # By FFmpeg alone, as where the original is not known; and by the original alone, where FFmpeg errs in the same way.
    alone = replace(file, sha256="")
    missed = [name for name, bad in spoiled.items() if not compared(alone, bad, other)["wrong"]]
    if file.sha256 and not compared(file, replace(mine, data=one), replace(other, data=one))["wrong"]:
        missed.append("one sample wrong in both")
    return missed


def keep_refused(files: list[judge_files.File], results: dict[str, dict], folder: Path) -> None:
    """Some encoders run on GitHub's machines only, so a refused file has to come with the report or nobody can look at it. Files of others are
    kept nowhere."""
    refused = [file.path for file in files if results[file.name]["wrong"] and file.encoder != "outside" and file.path.is_file()]
    for path in refused[:MOST_KEPT]:
        folder.mkdir(exist_ok=True)
        shutil.copy(path, folder / path.name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--program", type=Path, required=True, help="srpss_audio_tests")
    parser.add_argument("--opus-compare", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--only", default="", help="files whose name contains this")
    parser.add_argument("--absent-allowed", action="store_true",
                        help="a file of others whose server does not answer is no failure (a product's build)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")        # what songs are called; Windows' runner has another one
    program, compare = (Path(shutil.which(str(path.absolute())) or path) for path in (args.program, args.opus_compare))
    av.logging.set_libav_level(av.logging.ERROR)  # what FFmpeg has to say about a failure belongs into the log
    av.logging.restore_default_callback()
    maker = judge_files.make(args.work, args.only, program)
    judge_notes.make(maker, sys.platform == "linux")
    if (KEPT / "apple.json").is_file():
        kept = json.loads((KEPT / "apple.json").read_text(encoding="utf-8"))
        maker.versions["Apple"] = kept["system"]
        originals = {name: sound.whole() for name, judge, sound, _ in apple_files.wishes() if judge in HIGH}
        maker.files += [judge_files.File(name, KEPT / name, about["encoder"], about["judge"], about.get("sha256", ""),
                                         about["frames"] if about["judge"] == "aac" and name.endswith(".m4a") else -1,
                                         about["rate"], original=originals.get(name))
                        for name, about in kept["files"].items() if args.only in name]
    results: dict[str, dict] = {}
    spoiled: dict[str, list[str]] = {}
    noticed: dict[str, bool] = {}  # HE-AAC v2: whether a sound that is not the core's was refused in some file
    scratch = args.work / "unpacked.raw"
    for file in maker.files:
        try:
            if file.judge in REFUSED:
                told = asked(program, file.path, scratch)
                refused = "rate" not in told and bool(told["reason"]) and told["reason"] == (file.says or told["reason"])
                results[file.name] = {"encoder": file.encoder, "says": told["reason"],
                                      "wrong": [] if refused else [f"must be refused in plain words {file.says!r}, but: {told}"]}
                print(f"{'refused' if refused else 'WRONG  '} {file.name}  [{file.encoder}]  {told['reason']}", flush=True)
                continue
            if file.judge == "notes":
                results[file.name] = figures = judge_notes.judged(program, file, scratch)
                print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]  {figures['notes']} notes", flush=True)
                for problem in figures["wrong"]:
                    print(f"        {problem}", flush=True)
                continue
            if file.judge == "long":
                told = asked(program, file.path, scratch)
                scratch.unlink(missing_ok=True)
                took, seconds = told["measured"]["seconds"], told["measured"]["frames"] / told["rate"]
                results[file.name] = {"encoder": file.encoder, "bytes": file.path.stat().st_size, "seconds to measure it": took,
                                      "wrong": [] if 239 < seconds < 241 else [f"{seconds:.1f} s of sound are found"]}
                print(f"{'WRONG ' if results[file.name]['wrong'] else 'took  '}  {file.name}  [{file.encoder}]  {took:.2f} s to measure "
                      f"four minutes, {file.path.stat().st_size / 1e6:.1f} MB", flush=True)
                file.path.unlink()
                continue
            if file.judge == "drawn":
                results[file.name] = figures = drawn(program, file, scratch, spoiled)
                told = f"  at worst {-figures['over']:.1f} dB below what may differ" if "over" in figures else ""
                print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]{told}", flush=True)
                for name, one in figures.get("refused", {}).items() if len(file.references) > 2 else ():
                    print(f"        with {name}: wrong at {one['missed']} places, by up to {one['over']:.1f} dB", flush=True)
                for problem in figures["wrong"]:
                    print(f"        {problem}", flush=True)
                continue
            if file.judge == "lowest":
                results[file.name] = figures = lowest(program, file, scratch, spoiled)
                told = f"  {figures['lowest']:.2f} dB, grouped otherwise {figures['refused']['grouped otherwise']['lowest']:.2f}" if "lowest" in figures else ""
                print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]{told}", flush=True)
                for problem in figures["wrong"]:
                    print(f"        {problem}", flush=True)
                continue
            if file.judge in ("frames", "vectors", "he_reference", "he_reference_v2"):
                how = {"he_reference": referenced, "he_reference_v2": referenced_as_one}.get(file.judge, odd)
                results[file.name] = figures = how(program, file, scratch, noticed if file.judge == "he_reference_v2" else spoiled)
                told = "".join(f"  {name} {figures[name]:.3g}" for name in ("mean", "furthest", "bands", "furthest from FFmpeg") if name in figures) + beside_two(figures)
                print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]{told}", flush=True)
                for problem in figures["wrong"]:
                    print(f"        {problem}", flush=True)
                continue
            # Opus carries its past in every packet, so only the C++ tests look at its jumps, and at those in cut files.
            opus = file.judge == "opus"
            cut = file.judge == "cut"
            whole, copies = file, crossed(program, file.path, scratch) if file.judge == "he_aac_v2" else None
            if copies:  # first its one channel, as every other file's
                file = replace(whole, path=copies.one)
            mine = ours(program, file.path, scratch, 0 if opus or cut else 40 if file.judge in HIGH else 8, file.judge in ("aac", *HIGH), cut)
            if file.judge in HIGH:
                mine = replace(mine, rounds=cache(partial(rounded, program, file.path, scratch, mine.data.shape[1])))
            if cut and not file.frames:  # not one whole packet: nothing to compare
                wrong = [f"{len(mine.data)} frames of a packet that is not all there"] if len(mine.data) else []
                results[file.name] = {"encoder": file.encoder, "ours": mine.said, "wrong": wrong}
                print(f"{'WRONG ' if wrong else 'agrees'}  {file.name}  [{file.encoder}]  cut short before its first packet ends", flush=True)
                continue
            other = theirs(file.path, "libopus" if opus else "", cut, file.judge in HIGH)
            figures = compared(file, mine, other)
            sound = mine  # what is heard
            if copies and not figures["wrong"]:
                first = figures["in FFmpeg's from"]
                two = theirs(whole.path, is_all=True).data.astype(np.float64)[first:]
                figures["beside FFmpeg"] = found = two_sides(mine.data[:len(two)].astype(np.float64), two[:len(mine.data)], 2048, noticed)
                figures["wrong"] += found.pop("wrong")
                sound = ours(program, whole.path, scratch, 40, False, not_played="width")
                figures["in two"] = found = in_two(program, whole.path, scratch, sound.data, copies, first, noticed)
                figures["wrong"] += [f"in two channels: {one}" for one in found.pop("wrong")]
            if opus and not other.speech and (verdict := opus_quality(compare, mine.data, theirs(file.path).data, scratch)):
                figures["wrong"].append(verdict)
            if heard := judge_loudness.judged(sound.measured, sound.data, sound.rate, sound.layout, scratch):
                figures["wrong"] += heard.pop("wrong")
                figures["wrong"] += [f"the judge would not notice: {name}" for name in heard.pop("unnoticed")]
                figures["measured"] = heard
            if file.judge in HIGH and not figures["wrong"] and file.path.suffix == ".m4a" and not file.encoder.startswith("fdkaac"):
                figures["wrong"] += [f"the judge would not notice: {name}" for name in cut_wrongly(file, mine, other, figures)]
            kind = "aac with noise" if mine.noise is not None else kind_of(file)
            fit = mine.data.shape[1] > 1 if mine.noise is None else "louder" in figures
            fit = fit and (kind != "same" or bool(file.sha256)) and kind not in spoiled
            if not figures["wrong"] and other.layout and (fit or "rounded" in figures):
                passed = unnoticed(file, mine, other, figures)
                figures["wrong"] += [f"the judge would not notice: {name}" for name in passed]
                if fit:
                    spoiled[kind] = passed
        except (OSError, ValueError, KeyError, av.error.FFmpegError) as exc:
            figures = {"encoder": file.encoder, "wrong": [f"{type(exc).__name__}: {exc}"]}
        results[file.name] = figures
        told = "".join(f"  {name} {figures[name]:.3g}" for name in ("mean", "furthest", "further", "louder", "bands") if name in figures)
        if explained := figures.get("rounded"):
            told += (f", {explained['places']} places and {explained['samples']} samples beyond; with this file's own rounding {explained['at worst']:.3g},"
                     f" {explained['unjudged']:.2%} of it prove nothing")
        if "later than the original" in figures:
            told += "  later than the original " + " and ".join(f"{one:+.2f}" for one in figures["later than the original"])
            told += f"  needs {figures['needs']} packets" + (f"  units {figures['units']} edits {figures['edits']}" if "units" in figures else "")
        told += beside_two(figures)
        if (heard := figures.get("measured")) and "LU from FFmpeg" in heard and "dB from FFmpeg" in heard:
            told += f"  {heard['loudness']:.2f} LUFS ({heard['LU from FFmpeg']:+.2f}), {heard['peak']:.4f} high ({heard['dB from FFmpeg']:+.2f} dB)"
        print(f"{'WRONG ' if figures['wrong'] else 'agrees'}  {file.name}  [{file.encoder}]{told}", flush=True)
        for problem in figures["wrong"]:
            print(f"        {problem}", flush=True)
    keep_refused(maker.files, results, args.json.parent / "refused")
    for problem in maker.problems:
        print(f"NOT MADE  {problem}", flush=True)
    for problem in maker.absent:
        print(f"NOT THERE  {problem}", flush=True)
    for figures in results.values():
        figures["agrees"] = not figures["wrong"]
    good = sum(figures["agrees"] for figures in results.values())
    unproven = set() if args.only else ({kind_of(file) for file in maker.files} | {"aac with noise"}) - REFUSED - {"long", "notes", "he_reference_v2"} - set(spoiled)
    if not args.only:
        unproven |= {f"HE-AAC v2: {name}" for name, was in (noticed or {"any": False}).items() if not was}
    measured = [figures["measured"] for figures in results.values() if "measured" in figures]
    apart = [max((abs(one[name]) for one in measured if name in one), default=math.nan) for name in ("LU from FFmpeg", "dB from FFmpeg")]
    if not measured and not args.only:
        unproven.add("loudness")
    if unproven:
        print(f"NOT SHOWN  that the judge notices faults in {sorted(unproven)}")
    songs = [figures for figures in results.values() if "places" in figures]
    if songs and (weak := judge_drawn.too_few(songs)):
        maker.problems.append(weak)
        print(f"TOO WEAK  {weak}")
    ok = (bool(results) and good == len(results) and not maker.problems and not unproven
          and (args.absent_allowed or not maker.absent))
    args.json.write_text(json.dumps({"ok": ok, "versions": maker.versions, "problems": maker.problems,
                                     "absent": maker.absent, "files": results, "turned down": TURNED,
                                     "shown to notice faults in": sorted(spoiled)}, indent=2) + "\n", encoding="utf-8")
    print(f"{good} of {len(results)} files agree; {len(maker.problems)} could not be made, {len(maker.absent)} did not come; "
          f"faults noticed in {sorted(spoiled)}")
    print(f"{len(measured)} are measured, at most {apart[0]:.2f} LU and {apart[1]:.2f} dB from FFmpeg")
    print("\n".join(f"{name}: {version}" for name, version in maker.versions.items()))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
