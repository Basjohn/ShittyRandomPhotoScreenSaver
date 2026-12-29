"""Files of many encoders for the second judge (``judge.py``), on GitHub's runner only.

The music is computed, so no file belongs to anybody. The encoders are those of the pinned FFmpeg package, on Windows also
Microsoft's own, and on Linux the usual programs in the versions Ubuntu 22.04 carries, among them an FFmpeg of 2021. Monkey's
Audio comes from its own SDK, through the core's test program.

Of that format there are also versions that no program writes any more; FFmpeg's own test files have them. Other people's
test files also have what no encoder here can be told to write: FLAC that changes on the way or has a wrong description, and the
MPEG vectors. ``tests/outside.json`` names them: they are fetched here, checked, listened to and forgotten. Some are songs, so they
are kept nowhere, nor is their sound.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

LAYOUTS = {1: "mono", 2: "stereo", 6: "5.1"}
MASKS = {1: 0x4, 2: 0x3, 6: 0x3F}
OUTSIDE = Path(__file__).resolve().parent / "tests" / "outside.json"
ROUNDS, PAUSE = 12, 20.0  # so often a file of others is asked for, and so many seconds lie between


@dataclass
class File:
    name: str
    path: Path
    encoder: str
    judge: str        # "same": as FFmpeg and as the original; "like": as FFmpeg; "cut": as FFmpeg up to where the file breaks
                      # off, which is told; "published": as FFmpeg's project says of its newest version; "frames" and
                      # "vectors": see judge_outside.py; "drawn", "lowest": see judge_drawn.py; "long": only how long the pass takes that
                      # measures it; or the lossy format, see TOLERANCES there; or what is refused, see REFUSED there
    sha256: str = ""  # of what a lossless file must give, as the core holds it
    frames: int = -1  # the original's length, where a lossy file tells it
    rate: int = 0     # of the original, where the encoder may have chosen another one
    md5: str = ""     # published: of the samples as 32 bit numbers
    says: str = ""    # what the core must say of it, word by word
    gaps: list[list[int]] = field(default_factory=list)   # vectors: where the core must be silent because a frame is broken
    references: list[Path] = field(default_factory=list)  # vectors, he_reference(_v2): the reference's own sound of each part; drawn: how
                                                          # far roundings move the song, and spoiled ones that must be refused;
                                                          # lowest: only these
    packet: int = 0   # drawn, lowest, he_reference: frames in a packet
    not_played: str = ""  # drawn, lowest: what the core must say of it from the beginning on
    original: np.ndarray | None = None  # HE-AAC: frames by channels, full scale being 1
    wishes: dict = field(default_factory=dict)  # notes: what the file was asked to say of itself (judge_notes.py)


@dataclass
class Music:
    """Sound as whole numbers of ``bits`` bits, or as floats of 32 or 64 bits."""
    rate: int
    bits: int
    data: np.ndarray              # frames by channels

    @property
    def channels(self) -> int:
        return self.data.shape[1]

    @property
    def is_float(self) -> bool:
        return self.data.dtype.kind == "f"

    def whole(self) -> np.ndarray:
        """With full scale at 1."""
        return self.data / (1 if self.is_float else 2 ** (self.bits - 1))

    def stored(self) -> np.ndarray:
        """As the core holds it: 16 or 32 bits with full scale at the type's full scale."""
        if self.is_float:
            return self.data
        if self.bits <= 16:
            return (self.data << (16 - self.bits)).astype(np.int16)
        return (self.data.astype(np.int64) << (32 - self.bits)).astype(np.int32)


def tune(rate: int, channels: int, seconds: float = 4.0, seed: int = 1) -> np.ndarray:
    """A little piece of computed music: a bass, chords, plucked notes with vibrato, drums, a rest and a soft end. Each
    voice stands somewhere else between the speakers."""
    random = np.random.default_rng(seed)
    frames = int(rate * seconds)
    mix = np.zeros((frames, channels))

    def play(at: float, length: float, voice) -> None:
        first = int(at * rate)
        t = np.arange(max(min(int(length * rate), frames - first), 0)) / rate
        mix[first:first + len(t)] += voice(t)[:, None] * random.uniform(0.15, 1.0, channels)

    def note(pitch: float, level: float, fall: float):
        def voice(t):
            phase = 2 * np.pi * pitch * (t + 0.0008 * np.sin(2 * np.pi * 5.5 * t))
            tone = sum((np.sin(k * phase) / k ** 1.4 for k in range(1, 9) if k * pitch < 0.45 * rate), np.zeros(len(t)))
            return level * tone * np.exp(-t * fall) * np.minimum(t * 300, 1.0)
        return voice

    def noise(level: float, fall: float):
        return lambda t: level * random.standard_normal(len(t)) * np.exp(-t * fall)

    chords = ((220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (164.81, 207.65, 246.94))
    for step in range(int(seconds / 0.25)):
        at, chord = step * 0.25, chords[step // 8 % 4]
        if step % 4 == 0:
            play(at, 0.5, lambda t: 0.6 * np.sin(2 * np.pi * (48 * t + 4 * (1 - np.exp(-t * 30)))) * np.exp(-t * 9))
            play(at, 1.0, note(chord[0] / 4, 0.35, 1.5))
        if step % 4 == 2:
            play(at, 0.3, noise(0.25, 18))
        if step % 8 == 0:
            for pitch in chord:
                play(at, 2.2, note(pitch, 0.08, 0.7))
        play(at, 0.08, noise(0.08, 70))
        play(at, 0.9, note(chord[int(random.integers(3))] * 2, 0.2, 3.5))
    mix[int(frames * 0.55):int(frames * 0.6)] = 0.0
    mix[int(frames * 0.85):] *= 0.01
    return mix * (0.9 / np.abs(mix).max())


def music(rate: int, channels: int, bits: int, seconds: float = 4.0) -> Music:
    return Music(rate, bits, np.rint(tune(rate, channels, seconds) * (2 ** (bits - 1) - 1)).astype(np.int32))


def floats(rate: int, channels: int, kind: str = "f4") -> Music:
    return Music(rate, 32 if kind == "f4" else 64, tune(rate, channels).astype(kind))


def write_wav(path: Path, sound: Music) -> Path:
    """In whole bytes, with the long description wherever the short one is not enough."""
    size = (sound.bits + 7) // 8
    if sound.is_float:
        body = sound.data.tobytes()
    else:
        whole = (sound.data << (size * 8 - sound.bits)) + (128 if size == 1 else 0)
        body = whole.astype("<i4").reshape(-1, 1).view(np.uint8)[:, :size].tobytes()
    frame, tag = size * sound.channels, 3 if sound.is_float else 1

    def le(value: int, n: int) -> bytes:
        return value.to_bytes(n, "little")

    long = sound.channels > 2 or sound.bits > 16
    form = (le(0xFFFE if long else tag, 2) + le(sound.channels, 2) + le(sound.rate, 4) + le(sound.rate * frame, 4)
            + le(frame, 2) + le(size * 8, 2))
    if long:
        form += (le(22, 2) + le(sound.bits, 2) + le(MASKS[sound.channels], 4) + le(tag, 2)
                 + bytes.fromhex("000000001000800000aa00389b71"))
    path.write_bytes(b"RIFF" + le(20 + len(form) + len(body), 4) + b"WAVEfmt " + le(len(form), 4) + form
                     + b"data" + le(len(body), 4) + body)
    return path


def with_ffmpeg(path: Path, codec: str, sound: Music, *, container: str | None = None, container_options: dict | None = None,
                options: dict | None = None, speakers: str = "", **settings) -> Path:
    """Through the pinned FFmpeg package. ``settings`` are set on the encoder. The lossless ones are told the sound's depth:
    left alone, an encoder takes the first one it knows."""
    layout, stored = speakers or LAYOUTS[sound.channels], sound.stored()
    form = {"int16": "s16", "int32": "s32", "float32": "flt", "float64": "dbl"}[stored.dtype.name]
    if codec in ("flac", "alac", "wavpack"):
        settings["format"] = form if codec == "flac" else form + "p"
        if form == "s32":
            settings["bits_per_raw_sample"] = sound.bits
    with av.open(str(path), "w", format=container, options=container_options or {}) as out:
        stream = out.add_stream(codec, rate=sound.rate, options=options or {}, layout=layout, **settings)
        for first in range(0, len(stored), 1024):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(stored[first:first + 1024]).reshape(1, -1), format=form,
                                               layout=layout)
            frame.sample_rate, frame.pts, frame.time_base = sound.rate, first, Fraction(1, sound.rate)
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return path


def told_by_mp4(data: bytes) -> dict:
    """In which units an MP4 file counts, and what its list of edits says in them: from where on and, in the whole file's own, how much."""
    found, places = {}, [(0, len(data))]
    while places:
        at, end = places.pop()
        while at + 8 <= end and (size := int.from_bytes(data[at:at + 4])) >= 8:
            kind = data[at + 4:at + 8]
            found[kind] = data[at + 8:at + size]
            if kind in (b"moov", b"trak", b"mdia", b"edts"):
                places.append((at + 8, at + size))
            at += size
    edits = found.get(b"elst", bytes(8))
    if edits[0]:  # numbers of 64 bits
        return {"units": "long", "edits": "long"}
    pieces = [edits[at:at + 12] for at in range(8, len(edits) - 11, 12)]
    return {"units": int.from_bytes(found[b"mdhd"][12:16]), "edits": [[int.from_bytes(one[4:8], signed=True), int.from_bytes(one[:4])] for one in pieces]}


def with_edits(path: Path, source: Path, sound: Music, delay: int) -> Path:
    """HE-AAC's packets as FFmpeg writes them into an MP4 file for libfdk: counted in frames of the whole sound, ``delay`` of which
    lie before its beginning."""
    with av.open(str(source)) as opened, av.open(str(path), "w", format="ipod") as out:
        stream = out.add_stream_from_template(opened.streams.audio[0])
        left = delay + len(sound.data)
        for number, packet in enumerate(opened.demux(opened.streams.audio[0])):
            if not packet.size or left <= 0:
                break
            packet.time_base, packet.pts, packet.dts = Fraction(1, sound.rate), number * 2048 - delay, number * 2048 - delay
            packet.duration, packet.stream = min(2048, left), stream
            left -= 2048
            out.mux(packet)
    return path


class Maker:
    """Makes the files one after another, and keeps going when one cannot be made: that is told, not hidden."""

    def __init__(self, folder: Path, only: str):
        self.folder, self.only = folder, only
        self.files: list[File] = []
        self.problems: list[str] = []
        self.absent: list[str] = []         # files of others whose server did not answer
        self.versions = {"FFmpeg package": f"av {av.__version__}, FFmpeg {getattr(av, 'ffmpeg_version_info', 'of a version it does not tell')}"}

    def add(self, name: str, encoder: str, judge: str, sound: Music, make, wishes: dict | None = None) -> None:
        """``make(path)`` writes the file; its name's ending is the format's."""
        if self.only not in name:
            return
        path = self.folder / name
        try:
            make(path)
        except (OSError, ValueError, subprocess.CalledProcessError, av.error.FFmpegError) as exc:
            said = exc.stderr[-300:] if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else ""
            self.problems.append(f"{name}: {encoder} could not make it: {type(exc).__name__}: {exc} {said}")
            return
        original = hashlib.sha256(sound.stored().tobytes()).hexdigest() if judge == "same" else ""
        told = (path.suffix == ".m4a" and judge == "aac" and name.startswith(("ffmpeg", "fdk"))
                and len(sound.data) * 1000 % sound.rate == 0)  # an edit list counts in milliseconds
        self.files.append(File(name, path, encoder, judge, original, len(sound.data) if told else -1,
                               original=sound.whole() if judge.startswith("he_aac") else None, wishes=wishes or {}))

    def ffmpeg(self, name: str, codec: str, judge: str, sound: Music, **settings) -> None:
        self.add(name, f"FFmpeg, {codec}", judge, sound, lambda path: with_ffmpeg(path, codec, sound, **settings))

    def program(self, name: str, judge: str, sound: Music, *command: str, wishes: dict | None = None) -> None:
        """``command`` with IN and OUT in it, each alone or at the end of an option."""
        def make(path: Path) -> None:
            source = write_wav(self.folder / "source.wav", sound)
            line = [re.sub(r"(^|:)(IN|OUT)$", lambda hit: hit[1] + str(source if hit[2] == "IN" else path).replace("\\", "/"), part)
                    for part in command]
            subprocess.run(line, check=True, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
            if not path.is_file():
                raise OSError("it wrote nothing")
        self.add(name, " ".join(part for part in command if not re.search(r"(^|:)(IN|OUT)$", part))[:200], judge, sound, make, wishes)

    def version(self, program: str, *command: str) -> None:
        if not shutil.which(program):
            self.problems.append(f"{program} is not on this runner")
            return
        done = subprocess.run([program, *command], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
        lines = [line.strip() for line in (done.stdout + done.stderr).splitlines() if line.strip()]
        self.versions[program] = lines[0][:120] if lines else "says nothing"


def make_everywhere(maker: Maker) -> None:
    """What the pinned FFmpeg package can write on every system."""
    cd, mono, deep = music(44100, 2, 16), music(22050, 1, 16), music(96000, 2, 24, 2.0)
    round_, small = music(48000, 6, 16, 3.0), music(8000, 1, 16)
    deep_round = music(48000, 6, 24, 2.0)

    for level in (0, 5, 8, 12):
        maker.ffmpeg(f"ffmpeg_level{level}.flac", "flac", "same", cd, options={"compression_level": str(level)})
    maker.ffmpeg("ffmpeg_cholesky.flac", "flac", "same", cd, options={"lpc_type": "cholesky", "lpc_passes": "3"})
    maker.ffmpeg("ffmpeg_mono.flac", "flac", "same", mono)
    maker.ffmpeg("ffmpeg_deep.flac", "flac", "same", deep)
    maker.ffmpeg("ffmpeg_round.flac", "flac", "same", deep_round)

    for name, sound in (("cd", cd), ("mono", mono), ("round", round_), ("8k", small)):
        maker.ffmpeg(f"ffmpeg_{name}.m4a", "alac", "same", sound, container="ipod")
    maker.ffmpeg("ffmpeg_deep.m4a", "alac", "same", deep, container="ipod")
    maker.ffmpeg("ffmpeg_deep_round.mov", "alac", "same", deep_round, container="mov")
    maker.ffmpeg("ffmpeg_tables_first.m4a", "alac", "same", cd, container="ipod", container_options={"movflags": "faststart"})
    maker.ffmpeg("ffmpeg_order30.m4a", "alac", "same", cd, container="ipod",
                 options={"min_prediction_order": "1", "max_prediction_order": "30"})

    for level in (0, 1, 3, 8):
        maker.ffmpeg(f"ffmpeg_level{level}.wv", "wavpack", "same", cd, options={"compression_level": str(level)})
    maker.ffmpeg("ffmpeg_mono.wv", "wavpack", "same", mono)
    maker.ffmpeg("ffmpeg_round.wv", "wavpack", "same", round_)
    maker.ffmpeg("ffmpeg_deep.wv", "wavpack", "same", deep)
    maker.ffmpeg("ffmpeg_float.wv", "wavpack", "same", floats(48000, 2))

    eight = music(44100, 2, 8)
    for codec, sound in (("pcm_u8", eight), ("pcm_s16le", cd), ("pcm_s24le", deep), ("pcm_s24le", deep_round),
                         ("pcm_s32le", music(48000, 2, 32)),
                         ("pcm_f32le", floats(44100, 2)), ("pcm_f64le", floats(44100, 1, "f8"))):
        maker.ffmpeg(f"ffmpeg_{codec}_{sound.channels}.wav", codec, "same", sound)
        maker.ffmpeg(f"ffmpeg_{codec}_{sound.channels}_rf64.wav", codec, "same", sound, container_options={"rf64": "always"})
    for codec, sound in (("pcm_s8", eight), ("pcm_s16be", cd), ("pcm_s24be", deep), ("pcm_s32be", music(48000, 2, 32)), ("pcm_s16le", cd),
                         ("pcm_f32be", floats(44100, 2)), ("pcm_f64be", floats(44100, 1, "f8"))):
        maker.ffmpeg(f"ffmpeg_{codec}.aiff", codec, "same", sound)
    # What the telephone laws lose is lost for both decoders alike, but the original is not what comes out.
    for law in ("pcm_alaw", "pcm_mulaw"):
        for ending in ("wav", "aiff"):
            maker.ffmpeg(f"ffmpeg_{law}.{ending}", law, "like", music(8000, 2, 16))

    for name, sound, settings in (
            ("cbr128", cd, {"bit_rate": 128000}), ("cbr320", cd, {"bit_rate": 320000}), ("mono", mono, {"bit_rate": 64000}),
            ("vbr2", cd, {"global_quality": 2 * 118, "qscale": True}), ("abr", cd, {"bit_rate": 160000, "options": {"abr": "1"}}),
            ("no_reservoir", cd, {"bit_rate": 192000, "options": {"reservoir": "0"}}), ("8k", small, {"bit_rate": 16000})):
        maker.ffmpeg(f"ffmpeg_lame_{name}.mp3", "libmp3lame", "mp3", sound, **settings)
    maker.ffmpeg("ffmpeg_lame_without_notes.mp3", "libmp3lame", "mp3", cd, bit_rate=192000,
                 container_options={"write_xing": "0", "id3v2_version": "0"})
    if sys.platform == "win32":
        for rate in (128000, 320000):
            maker.ffmpeg(f"microsoft_{rate // 1000}.mp3", "mp3_mf", "mp3", cd, bit_rate=rate)
        maker.ffmpeg("microsoft_mono.mp3", "mp3_mf", "mp3", music(48000, 1, 16), bit_rate=96000)

    for name, sound, settings in (("cd", cd, {"bit_rate": 128000}), ("48k", music(48000, 2, 16), {"bit_rate": 256000})):
        maker.ffmpeg(f"ffmpeg_own_{name}.ogg", "vorbis", "vorbis", sound, options={"strict": "experimental"}, **settings)

    whole = music(48000, 2, 16)
    for name, sound, settings in (
            ("music", whole, {"bit_rate": 128000}), ("low", whole, {"bit_rate": 32000}), ("mono", music(48000, 1, 16), {"bit_rate": 48000}),
            ("round", music(48000, 6, 16), {"bit_rate": 320000}), ("voice", music(48000, 1, 16), {"bit_rate": 16000, "options": {"application": "voip"}}),
            ("short", whole, {"bit_rate": 128000, "options": {"frame_duration": "2.5"}}),
            ("long", whole, {"bit_rate": 96000, "options": {"frame_duration": "60"}}),
            ("constant", whole, {"bit_rate": 160000, "options": {"vbr": "off"}})):
        maker.ffmpeg(f"ffmpeg_libopus_{name}.opus", "libopus", "opus", sound, **settings)
    maker.ffmpeg("ffmpeg_libopus_small_pages.opus", "libopus", "opus", whole, bit_rate=128000,
                 container_options={"page_duration": "20000"})

    # Left alone, this encoder turns what sounds like noise into noise.
    exact = {"aac_pns": "0"}
    for name, sound, bits, options in (
            ("cd.m4a", cd, 128000, {}), ("high.m4a", cd, 256000, {}), ("low.m4a", cd, 48000, {}), ("mono.m4a", mono, 48000, {}),
            ("fast.m4a", cd, 128000, {"aac_coder": "fast"}), ("plain.m4a", cd, 160000, {"aac_tns": "0", "aac_is": "0", "aac_ms": "0"}),
            ("adts.aac", cd, 160000, {}), ("adts_mono.aac", mono, 48000, {}), ("8k.m4a", small, 16000, {}),
            *((f"{rate}.m4a", music(rate, 2, 16, 2.0), min(rate * 3, 256000), {})
              for rate in (96000, 88200, 64000, 32000, 24000, 16000, 12000, 11025))):
        maker.ffmpeg(f"ffmpeg_aac_{name}", "aac", "aac", sound, bit_rate=bits, options=exact | options)
    # A length no edit list can say to the frame.
    maker.ffmpeg("ffmpeg_aac_odd.m4a", "aac", "aac", music(44100, 2, 16, 1.2345), bit_rate=128000, options=exact)
    # Most arrangements have a number in the format, the others are described element by element. That of 7.1 is too large
    # for a frame's header.
    for speakers in ("3.0", "4.0", "5.0", "5.1", "7.1(wide)", "quad", "5.1(side)", "6.1", "7.1"):
        channels = av.AudioLayout(speakers).nb_channels
        for ending in ("m4a",) if speakers == "7.1" else ("m4a", "aac"):
            maker.ffmpeg(f"ffmpeg_aac_{speakers.replace('(', '_').rstrip(')')}.{ending}", "aac", "aac", music(48000, channels, 16, 1.5),
                         speakers=speakers, bit_rate=64000 * channels, options=exact)
    for ending in ("m4a", "aac"):
        maker.ffmpeg(f"ffmpeg_aac_noise.{ending}", "aac", "aac", mono, bit_rate=32000)
    # In a file of frames Apple's encoder begins 5186 of them late: twice its 2112, and by what the upper half's filterbank adds.
    short = music(44100, 2, 16, 2.5)
    maker.add("ffmpeg_he_edits.m4a", "afconvert, in FFmpeg's own MP4 file", "he_aac", short,
              lambda path: with_edits(path, OUTSIDE.with_name("apple") / "he_aac_adts.aac", short, 5186))
    if sys.platform == "win32":
        for rate in (96000, 192000):
            maker.ffmpeg(f"microsoft_aac_{rate // 1000}.m4a", "aac_mf", "aac", cd, bit_rate=rate)
        maker.ffmpeg("microsoft_aac_mono.m4a", "aac_mf", "aac", music(48000, 1, 16), bit_rate=96000)


def make_with_programs(maker: Maker) -> None:
    """The formats' usual programs, from Ubuntu's packages; the workflow installs them on Linux."""
    for program, *command in (("flac", "--version"), ("lame", "--version"), ("oggenc", "--version"), ("opusenc", "--version"),
                              ("wavpack", "--version"), ("ffmpeg", "-version"), ("fdkaac", "-h"), ("faac", "-h"), ("xaacenc", "-h")):
        maker.version(program, *command)
    cd, mono, deep = music(44100, 2, 16), music(22050, 1, 16), music(96000, 2, 24, 2.0)
    round_, deep_round, high = music(48000, 6, 16, 3.0), music(48000, 6, 24, 2.0), music(192000, 2, 24, 1.0)

    for level in (0, 3, 5, 8):
        maker.program(f"flac_{level}.flac", "same", cd, "flac", "-s", f"-{level}", "-o", "OUT", "IN")
    for name, sound, options in (("hardest", cd, ["-8", "-e", "-p"]), ("wide", cd, ["--lax", "-l", "32", "-b", "16384"]),
                                 ("short", cd, ["-b", "192"]), ("mono", mono, []), ("deep", deep, []), ("round", round_, []),
                                 ("deep_round", deep_round, ["-8"]), ("high", high, ["--lax"]), ("no_table", cd, ["--no-seektable"]),
                                 ("much_room", cd, ["-P", "700000"])):
        maker.program(f"flac_{name}.flac", "same", sound, "flac", "-s", *options, "-o", "OUT", "IN")
    maker.program("flac_in_ogg.oga", "same", cd, "flac", "-s", "--ogg", "-o", "OUT", "IN")

    # Not free format: FFmpeg cannot read it. mpg123 judges it in mp3_test.cpp.
    for name, sound, options in (
            ("cbr128", cd, ["-b", "128"]), ("cbr320_stereo", cd, ["-b", "320", "-m", "s"]), ("v0", cd, ["-V", "0"]),
            ("v2", cd, ["-V", "2"]), ("v9", cd, ["-V", "9"]), ("old_vbr", cd, ["--vbr-old", "-V", "4"]), ("abr", cd, ["--abr", "150"]),
            ("mono", mono, ["-b", "56"]), ("downmix", cd, ["-m", "m", "-b", "96"]), ("mpeg25", cd, ["--resample", "11.025", "-b", "32"]),
            ("checksums", cd, ["-p", "-b", "160"]), ("no_notes", cd, ["-t", "-b", "192"]),
            ("tags", cd, ["--add-id3v2", "--pad-id3v2", "--tt", "a title", "--ta", "somebody"])):
        maker.program(f"lame_{name}.mp3", "mp3", sound, "lame", "--quiet", *options, "IN", "OUT")

    for name, sound, options in (
            ("q-1", cd, ["-q", "-1"]), ("q3", cd, ["-q", "3"]), ("q6", cd, ["-q", "6"]), ("q10", cd, ["-q", "10"]),
            ("managed", cd, ["--managed", "-b", "128"]), ("mono", mono, []), ("round", round_, []), ("deep", deep, ["-q", "8"])):
        maker.program(f"oggenc_{name}.ogg", "vorbis", sound, "oggenc", "-Q", *options, "-o", "OUT", "IN")

    for name, sound, options in (
            ("24", cd, ["--bitrate", "24"]), ("64", cd, ["--bitrate", "64"]), ("128", cd, ["--bitrate", "128"]),
            ("256_hard", cd, ["--bitrate", "256", "--hard-cbr"]), ("mono", mono, []), ("round", round_, ["--bitrate", "256"]),
            ("short", cd, ["--framesize", "2.5"]), ("long", cd, ["--framesize", "60"]), ("speech", mono, ["--bitrate", "12"]),
            ("deep", deep, [])):
        maker.program(f"opusenc_{name}.opus", "opus", sound, "opusenc", "--quiet", *options, "IN", "OUT")

    for name, sound, options in (
            ("fast", cd, ["-f"]), ("usual", cd, []), ("high", cd, ["-h"]), ("hardest", cd, ["-hh", "-x4"]), ("mono", mono, []),
            ("deep", deep, ["-x"]), ("round", round_, []), ("deep_round", deep_round, ["-h"]), ("high_rate", high, []),
            ("float", floats(48000, 2), []), ("no_joint", cd, ["-j0"]), ("32bit", music(48000, 2, 32), [])):
        maker.program(f"wavpack_{name}.wv", "same", sound, "wavpack", "-q", "-y", *options, "IN", "-o", "OUT")
    for name, options in (("lossy256", ["-b256"]), ("lossy384x", ["-b384", "-x3"]), ("lossy4bit", ["-b4", "-h"])):
        maker.program(f"wavpack_{name}.wv", "like", cd, "wavpack", "-q", "-y", *options, "IN", "-o", "OUT")

    for name, sound, options in (
            ("64.m4a", cd, ["-b", "64"]), ("128.m4a", cd, ["-b", "128"]), ("320.m4a", cd, ["-b", "320"]), ("vbr3.m4a", cd, ["-m", "3"]),
            ("vbr5.m4a", cd, ["-m", "5"]), ("mono.m4a", mono, ["-b", "40"]), ("round.m4a", round_, ["-b", "384"]),
            ("edits.m4a", cd, ["-b", "160", "-G", "1"]), ("both.m4a", cd, ["-b", "160", "-G", "2", "--moov-before-mdat"]),
            ("adts.aac", cd, ["-b", "160", "-f", "2"])):
        maker.program(f"fdk_{name}", "aac", sound, "fdkaac", "-S", *options, "-o", "OUT", "IN")
    make_high_efficiency(maker, cd, music(48000, 2, 16), round_)
    exact = ["--pns", "0"]  # left alone, it turns into noise what sounds like it
    for name, sound, options in (
            ("usual.m4a", cd, []), ("low.m4a", cd, ["-q", "30", *exact]), ("high.m4a", cd, ["-q", "400", *exact]),
            ("tns.m4a", cd, ["--tns", *exact]), ("long.m4a", cd, ["--shortctl", "1", *exact]),
            ("short.m4a", cd, ["--shortctl", "2", *exact]), ("two_sides.m4a", cd, ["--joint", "0", *exact]),
            ("middle.m4a", cd, ["--joint", "1", *exact]), ("one_sound.m4a", cd, ["--joint", "2", *exact]),
            ("mono.m4a", mono, []), ("round.m4a", round_, exact), ("mpeg2.aac", cd, ["--mpeg-vers", "2", *exact]),
            ("mpeg4.aac", cd, ["--mpeg-vers", "4"])):
        maker.program(f"faac_{name}", "aac", sound, "faac", "-v0", *options, "-o", "OUT", "IN")

    old = ("ffmpeg", "-v", "error", "-y", "-i", "IN")
    for name, judge, sound, options in (
            ("cd.flac", "same", cd, []), ("in_ogg.oga", "same", cd, ["-c:a", "flac"]), ("deep.flac", "same", deep, []),
            ("round.flac", "same", round_, ["-compression_level", "12"]),
            ("cd.m4a", "same", cd, ["-c:a", "alac"]), ("deep.m4a", "same", deep, ["-c:a", "alac"]), ("cd.wv", "same", cd, []),
            ("lame.mp3", "mp3", cd, ["-b:a", "192k"]), ("shine128.mp3", "mp3", cd, ["-c:a", "libshine", "-b:a", "128k"]),
            ("shine_mono.mp3", "mp3", music(32000, 1, 16), ["-c:a", "libshine", "-b:a", "64k"]),
            ("libvorbis.ogg", "vorbis", cd, ["-c:a", "libvorbis", "-q:a", "5"]),
            ("own_vorbis.ogg", "vorbis", cd, ["-c:a", "vorbis", "-strict", "-2", "-b:a", "128k"]),
            ("libopus.opus", "opus", music(48000, 2, 16), ["-c:a", "libopus", "-b:a", "96k"]),
            ("own_opus.opus", "opus", music(48000, 2, 16), ["-c:a", "opus", "-strict", "-2", "-b:a", "128k"]),
            ("aac.m4a", "aac", cd, ["-c:a", "aac", "-aac_pns", "0", "-b:a", "128k"]),
            ("aac.aac", "aac", cd, ["-c:a", "aac", "-aac_pns", "0", "-b:a", "192k"]),
            ("aac_noise.m4a", "aac", cd, ["-c:a", "aac", "-b:a", "64k"]),
            ("own_opus_mono.opus", "opus", music(48000, 1, 16), ["-c:a", "opus", "-strict", "-2", "-b:a", "64k"])):
        maker.program(f"ffmpeg4_{name}", judge, sound, *old, *options, "OUT")


def make_high_efficiency(maker: Maker, cd: Music, whole: Music, round_: Music) -> None:
    """HE-AAC by Fraunhofer's encoder and libxaac's. Apple's files are kept (apple_files.py). A file says in one of three
    ways that it is HE-AAC, or not at all, and an ADTS file never does."""
    one, low, slow, longer = music(44100, 1, 16), music(32000, 2, 16), music(22050, 1, 16), music(44100, 2, 16, 30.0)
    for name, judge, sound, options in (
            ("he_24.m4a", "he_aac", low, ["-b", "24"]), ("he_48.m4a", "he_aac", cd, ["-b", "48"]),
            ("he_64.m4a", "he_aac", whole, ["-b", "64"]), ("he_80.aac", "he_aac", cd, ["-b", "80", "-f", "2"]),
            ("he_vbr.m4a", "he_aac", cd, ["-m", "2"]), ("he_48.aac", "he_aac", cd, ["-b", "48", "-f", "2"]),
            ("he_silent.m4a", "he_aac", cd, ["-b", "48", "-s", "0"]), ("he_behind.m4a", "he_aac", cd, ["-b", "48", "-s", "1"]),
            ("he_in_front.m4a", "he_aac", cd, ["-b", "48", "-s", "2"]), ("he_edits.m4a", "he_aac", cd, ["-b", "48", "-G", "1"]),
            ("he_longer.m4a", "he_aac", longer, ["-b", "48"]), ("he_round.m4a", "he_aac", round_, ["-b", "160"]), ("he_round.aac", "he_aac", round_, ["-b", "160", "-f", "2"]),
            ("he_mono.m4a", "he_aac_mono", one, ["-b", "24"]), ("he_mono.aac", "he_aac_mono", one, ["-b", "32", "-f", "2"]),
            ("he_mono_22k.m4a", "he_aac_mono", slow, ["-b", "16"]),
            ("he2_24.m4a", "he_aac_v2", cd, ["-b", "24"]), ("he2_32.aac", "he_aac_v2", whole, ["-b", "32", "-f", "2"])):
        kind = "29" if judge == "he_aac_v2" else "5"
        maker.program(f"fdk_{name}", judge, sound, "fdkaac", "-S", "-p", kind, *options, "-o", "OUT", "IN")
    for name, judge, sound, bits in (
            ("he_48", "he_aac", cd, 48000), ("he_64", "he_aac", whole, 64000), ("he_32", "he_aac", low, 32000),
            ("he_longer", "he_aac", longer, 48000), ("he_round", "he_aac", round_, 192000), ("he_mono", "he_aac_mono", one, 32000), ("he2_32", "he_aac_v2", cd, 32000)):
        maker.program(f"xaac_{name}.aac", judge, sound, "xaacenc", "-ifile:IN", "-ofile:OUT",
                      f"-br:{bits}", f"-aot:{29 if judge == 'he_aac_v2' else 5}", "-adts:1")


def make_monkeys(maker: Maker, program: Path) -> None:
    """Monkey's Audio by its own SDK, which is compiled into the core's test program (tests/ape_sdk.cpp)."""
    cd, mono, deep = music(44100, 2, 16), music(22050, 1, 16), music(96000, 2, 24, 2.0)
    eight, deep_mono = music(44100, 2, 8), music(48000, 1, 24, 2.0)

    def add(name: str, level: int, sound: Music) -> None:
        def write(path: Path) -> None:
            source = write_wav(maker.folder / "source.wav", sound)
            subprocess.run([str(program), "--pack", str(source), "--to", str(path), "--level", str(level)], check=True,
                           capture_output=True, text=True, errors="replace")
        maker.add(name, f"Monkey's Audio's SDK, level {level}", "same", sound, write)

    for level in (1000, 2000, 3000, 4000, 5000):
        for name, sound in (("cd", cd), ("mono", mono), ("8bit", eight), ("deep", deep), ("deep_mono", deep_mono)):
            add(f"monkeys_{level}_{name}.ape", level, sound)
    add("monkeys_long.ape", 5000, music(44100, 1, 16, 30.0))  # longer than the longest packet


def make_drawn(maker: Maker, program: Path) -> None:
    """Songs in HE-AAC whose packets the core's test program draws at random (tests/sbr_test.cpp)."""
    if maker.only and "drawn" not in maker.only:
        return
    try:
        told = subprocess.run([str(program), "--draw", str(maker.folder)], check=True, capture_output=True, text=True, errors="replace")
        songs = json.loads(told.stdout)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        maker.problems.append(f"the drawn songs: {exc} {str(getattr(exc, 'stdout', ''))[-300:]}")
        return
    for name, about in songs.items():
        kind = about.get("judge", "drawn")
        sounds = [*([name.split(".")[0] + "_rounded"] if kind == "drawn" else []), *about.get("spoiled", [])]
        if maker.only in name:
            maker.files.append(File(name, maker.folder / name, "drawn at random", kind, rate=about["rate"], packet=about["packet"],
                                    not_played=about.get("not_played", ""),
                                    references=[maker.folder / f"{one}.raw" for one in sounds]))


def make_long(maker: Maker, program: Path) -> None:
    """Songs of four minutes in every format: how long does the pass take that measures one?"""
    def long(rate: int, bits: int) -> Music:
        short = music(rate, 2, bits)
        return Music(rate, bits, np.tile(short.data, (60, 1)))

    cd, whole, deep = long(44100, 16), long(48000, 16), long(96000, 24)
    for name, sound in (("cd", cd), ("deep", deep)):
        maker.add(f"long_{name}.wav", "none", "long", sound, lambda path, sound=sound: write_wav(path, sound))
        for ending, codec in (("flac", "flac"), ("wv", "wavpack")):
            maker.ffmpeg(f"long_{name}.{ending}", codec, "long", sound)
        maker.ffmpeg(f"long_{name}_alac.m4a", "alac", "long", sound, container="ipod")
        for level in (3000, 5000):
            def pack(path: Path, sound: Music = sound, level: int = level) -> None:
                source = write_wav(maker.folder / "source.wav", sound)
                subprocess.run([str(program), "--pack", str(source), "--to", str(path), "--level", str(level)], check=True,
                               capture_output=True, text=True, errors="replace")
            maker.add(f"long_{name}_{level}.ape", f"Monkey's Audio's SDK, level {level}", "long", sound, pack)
        maker.ffmpeg(f"long_{name}_aac.m4a", "aac", "long", sound, bit_rate=256000)
        maker.ffmpeg(f"long_{name}.ogg", "vorbis", "long", sound, options={"strict": "experimental"}, bit_rate=256000)
    maker.ffmpeg("long_cd.mp3", "libmp3lame", "long", cd, bit_rate=320000)
    maker.ffmpeg("long_48k.opus", "libopus", "long", whole, bit_rate=160000)


def fetch_outside(maker: Maker) -> None:
    """Files of others, each exactly the one that is pinned. What does not come is asked for again once the others are there:
    a server that is too busy refuses every second request, and does so for minutes."""
    sources = json.loads(OUTSIDE.read_text(encoding="utf-8"))["sources"]
    wanted = [(source["from"], name, about) for source in sources for name, about in source["files"].items() if maker.only in name]
    missing = {(source, one): sha256 for source, name, about in wanted
               for one, sha256 in {name: about["sha256"], **about.get("references", {})}.items()}
    paths: dict[tuple[str, str], Path] = {}
    problems: dict[tuple[str, str], str] = {}
    for turn in range(ROUNDS):
        if turn > 0:
            time.sleep(PAUSE)
        for (source, name), sha256 in list(missing.items()):
            try:
                request = urllib.request.Request(source + urllib.parse.quote(name), headers={"User-Agent": "audio-core-build/1"})
                with urllib.request.urlopen(request, timeout=60) as response:
                    data = response.read()
            except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
                problems[source, name] = str(exc)
                continue
            del missing[source, name]
            got = hashlib.sha256(data).hexdigest()
            if got != sha256:
                maker.problems.append(f"{name}: it is another file: {got}")
                continue
            paths[source, name] = maker.folder / name.replace("/", " ")
            paths[source, name].write_bytes(data)
        if not missing:
            break
    maker.absent += [f"{name}: {problems[source, name]}" for source, name in missing]
    for source, name, about in wanted:
        found = [paths.get((source, one)) for one in (name, *about.get("references", {}))]
        if all(found):
            maker.files.append(File(name, found[0], "outside", about["judge"], frames=about.get("frames", -1),
                                    md5=about.get("md5", ""), says=about.get("says", ""), gaps=about.get("gaps", []),
                                    references=found[1:], packet=about.get("packet", 0)))


def make(folder: Path, only: str, program: Path) -> Maker:
    folder.mkdir(parents=True, exist_ok=True)
    maker = Maker(folder, only)
    make_everywhere(maker)
    make_monkeys(maker, program)
    make_drawn(maker, program)
    make_long(maker, program)
    fetch_outside(maker)
    if sys.platform == "linux":
        make_with_programs(maker)
    return maker
