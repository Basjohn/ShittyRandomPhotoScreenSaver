"""Files of many encoders for the second judge (``judge.py``), on GitHub's runner only.

The music is computed, so no file belongs to anybody. The encoders are those of the pinned FFmpeg package, on Windows also
Microsoft's own, and on Linux the usual programs in the versions Ubuntu 22.04 carries, among them an FFmpeg of 2021.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np

LAYOUTS = {1: "mono", 2: "stereo", 6: "5.1"}
MASKS = {1: 0x4, 2: 0x3, 6: 0x3F}


@dataclass
class File:
    name: str
    path: Path
    encoder: str
    judge: str        # "same": as FFmpeg and as the original; "like": as FFmpeg; or the format: "mp3", "vorbis", "opus", "aac"
    sha256: str = ""  # of what a lossless file must give, as the core holds it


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
                options: dict | None = None, **settings) -> Path:
    """Through the pinned FFmpeg package. ``settings`` are set on the encoder. The lossless ones are told the sound's depth:
    left alone, an encoder takes the first one it knows."""
    layout, stored = LAYOUTS[sound.channels], sound.stored()
    form = {"int16": "s16", "int32": "s32", "float32": "flt", "float64": "dbl"}[stored.dtype.name]
    if codec in ("flac", "alac", "wavpack"):
        settings["format"] = form if codec == "flac" else form + "p"
        if form == "s32":
            settings["bits_per_raw_sample"] = sound.bits
    with av.open(str(path), "w", format=container, options=container_options or {}) as out:
        stream = out.add_stream(codec, rate=sound.rate, options=options or {}, layout=layout, **settings)
        for first in range(0, len(stored), 10007):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(stored[first:first + 10007]).reshape(1, -1), format=form,
                                               layout=layout)
            frame.sample_rate = sound.rate
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return path


class Maker:
    """Makes the files one after another, and keeps going when one cannot be made: that is told, not hidden."""

    def __init__(self, folder: Path, only: str):
        self.folder, self.only = folder, only
        self.files: list[File] = []
        self.problems: list[str] = []
        self.versions = {"FFmpeg package": f"av {av.__version__}, FFmpeg {getattr(av, 'ffmpeg_version_info', 'of a version it does not tell')}"}

    def add(self, name: str, encoder: str, judge: str, sound: Music, make) -> None:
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
        self.files.append(File(name, path, encoder, judge, original))

    def ffmpeg(self, name: str, codec: str, judge: str, sound: Music, **settings) -> None:
        self.add(name, f"FFmpeg, {codec}", judge, sound, lambda path: with_ffmpeg(path, codec, sound, **settings))

    def program(self, name: str, judge: str, sound: Music, *command: str) -> None:
        """``command`` with IN and OUT in it."""
        def make(path: Path) -> None:
            source = write_wav(self.folder / "source.wav", sound)
            line = [str(source) if part == "IN" else str(path) if part == "OUT" else part for part in command]
            subprocess.run(line, check=True, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
            if not path.is_file():
                raise OSError("it wrote nothing")
        self.add(name, " ".join(part for part in command if part not in ("IN", "OUT")), judge, sound, make)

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
            maker.ffmpeg(f"ffmpeg_{law}.{ending}", law, "like", small)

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

    for name, sound, settings in (
            ("cd.m4a", cd, {"bit_rate": 128000}), ("high.m4a", cd, {"bit_rate": 256000}), ("low.m4a", cd, {"bit_rate": 48000}),
            ("mono.m4a", mono, {"bit_rate": 48000}), ("round.m4a", round_, {"bit_rate": 384000}), ("8k.m4a", small, {"bit_rate": 16000}),
            ("fast.m4a", cd, {"bit_rate": 128000, "options": {"aac_coder": "fast"}}), ("adts.aac", cd, {"bit_rate": 160000})):
        maker.ffmpeg(f"ffmpeg_aac_{name}", "aac", "aac", sound, **settings)
    if sys.platform == "win32":
        for rate in (96000, 192000):
            maker.ffmpeg(f"microsoft_aac_{rate // 1000}.m4a", "aac_mf", "aac", cd, bit_rate=rate)
        maker.ffmpeg("microsoft_aac_mono.m4a", "aac_mf", "aac", music(48000, 1, 16), bit_rate=96000)


def make_with_programs(maker: Maker) -> None:
    """The formats' usual programs, from Ubuntu's packages; the workflow installs them on Linux."""
    for program, *command in (("flac", "--version"), ("lame", "--version"), ("oggenc", "--version"), ("opusenc", "--version"),
                              ("wavpack", "--version"), ("ffmpeg", "-version")):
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
            ("own_opus_mono.opus", "opus", music(48000, 1, 16), ["-c:a", "opus", "-strict", "-2", "-b:a", "64k"])):
        maker.program(f"ffmpeg4_{name}", judge, sound, *old, *options, "OUT")


def make(folder: Path, only: str) -> Maker:
    folder.mkdir(parents=True, exist_ok=True)
    maker = Maker(folder, only)
    make_everywhere(maker)
    if sys.platform == "linux":
        make_with_programs(maker)
    return maker
