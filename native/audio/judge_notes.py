"""What a song says of itself, read by the core and by FFmpeg: title, artists, album, numbers, date, genre, composer, comment, cover and
length. Part of ``judge.py``, on GitHub's runner only.

Each format's usual program writes the notes, and FFmpeg's writers do once more. Both readers have to find what was asked for,
word by word. Where a program or FFmpeg has no word for a note, the file's wishes leave it out (``without``).
"""
from __future__ import annotations

import base64
import json
import re
import struct
import subprocess
import zlib
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

import judge_files

NOTES = {"title": "Über allem – 夜の歌", "artists": ["Søren Ægir", "Zoë & Čapek"], "album": "Второй альбом", "album_artists": ["Various Årtists"],
         "track": 3, "tracks": 12, "disc": 1, "discs": 2, "date": "2004-05-17", "genres": ["Trip-Hop"], "composers": ["J. S. Bäch"],
         "comment": "It's \"quoted\"; and it goes on."}
#: FFmpeg's word for each, and how it writes two numbers in one.
WORDS = {"title": "title", "artists": "artist", "album": "album", "album_artists": "album_artist", "date": "date", "genres": "genre",
         "composers": "composer", "comment": "comment"}
#: And what it leaves as an APE tag has it.
ALSO = {"album_artists": "album artist", "date": "year"}
NUMBERS = {"track": ("track", "tracks", ("tracktotal", "totaltracks")), "disc": ("disc", "discs", ("disctotal", "totaldiscs"))}
LENGTH = 0.08       # seconds that the two may tell a length apart: FFmpeg counts an MP3's own padding in some files


def png(width: int = 48, height: int = 32) -> bytes:
    """A little cover, made here."""
    rows = b"".join(b"\0" + bytes((x * 5 % 256, y * 7 % 256, (x ^ y) * 9 % 256) [i] for x in range(width) for i in range(3)) for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def wished(*without: str, cover: bool = True) -> dict:
    return {name: value for name, value in NOTES.items() if name not in without} | ({"cover": png()} if cover else {})


def _comments(notes: dict) -> list[str]:
    """As the comments of FLAC, Vorbis and Opus have them: an artist each."""
    lines = [f"TITLE={notes['title']}", *(f"ARTIST={one}" for one in notes["artists"]), f"ALBUM={notes['album']}",
             *(f"ALBUMARTIST={one}" for one in notes["album_artists"]), f"TRACKNUMBER={notes['track']}", f"TRACKTOTAL={notes['tracks']}",
             f"DISCNUMBER={notes['disc']}", f"DISCTOTAL={notes['discs']}", f"DATE={notes['date']}", *(f"GENRE={one}" for one in notes["genres"]),
             *(f"COMPOSER={one}" for one in notes["composers"]), f"COMMENT={notes['comment']}"]
    return lines


def _picture_block() -> str:
    data = png()
    kind = b"image/png"
    return base64.b64encode(struct.pack(">II", 3, len(kind)) + kind + struct.pack(">IIIIII", 0, 48, 32, 24, 0, len(data)) + data).decode()


def written_by_ffmpeg(path: Path, codec: str, sound: judge_files.Music, notes: dict, container: str | None, options: dict) -> None:
    words = {WORDS[name]: ";".join(value) if isinstance(value, list) else value for name, value in notes.items() if name in WORDS}
    for name, (word, most, _) in NUMBERS.items():
        if name in notes:
            words[word] = f"{notes[name]}/{notes[most]}" if most in notes else str(notes[name])
    stored = sound.stored()
    with av.open(str(path), "w", format=container, options=options) as out:
        stream = out.add_stream(codec, rate=sound.rate, layout="stereo", options={"strict": "experimental"} if codec == "vorbis" else {})
        out.metadata.update(words)
        planar = np.ascontiguousarray(stored.reshape(1, -1))
        fifo = av.AudioFifo()
        whole = av.AudioFrame.from_ndarray(planar, format="s16", layout="stereo")
        whole.sample_rate, whole.pts, whole.time_base = sound.rate, 0, Fraction(1, sound.rate)
        resampler = av.AudioResampler(format=stream.codec_context.format, layout="stereo", rate=sound.rate)
        for frame in resampler.resample(whole):
            fifo.write(frame)
        size = stream.codec_context.frame_size or 1024
        while (frame := fifo.read(size, partial=True)) is not None:
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))


def make(maker: judge_files.Maker, on_linux: bool) -> None:
    sound = judge_files.music(44100, 2, 16, 2.0)
    opus_sound = judge_files.music(48000, 2, 16, 2.0)
    cover = maker.folder / "cover.png"
    cover.write_bytes(png())

    def ffmpeg(name: str, codec: str, *without: str, container: str | None = None, options: dict | None = None, sound=sound) -> None:
        notes = wished(*without, cover=False)
        notes["artists"] = [";".join(notes["artists"])]     # it writes one text, and nobody may guess that these are two
        maker.add(f"notes_ffmpeg_{name}", f"FFmpeg, {codec}", "notes", sound,
                  lambda path: written_by_ffmpeg(path, codec, sound, notes, container, options or {}), wishes=notes)

    ffmpeg("flac.flac", "flac")
    ffmpeg("vorbis.ogg", "vorbis")
    ffmpeg("opus.opus", "libopus", sound=opus_sound)
    ffmpeg("v23.mp3", "libmp3lame", options={"id3v2_version": "3"})
    ffmpeg("v24.mp3", "libmp3lame", options={"id3v2_version": "4"})
    ffmpeg("aac.m4a", "aac")
    ffmpeg("alac.m4a", "alac")
    ffmpeg("wavpack.wv", "wavpack")
    ffmpeg("aiff.aiff", "pcm_s16be", options={"write_id3v2": "1"})
    ffmpeg("info.wav", "pcm_s16le", "album_artists", "composers", "disc", "discs")   # RIFF's chunks have no word for these
    if not on_linux:
        return

    def program(name: str, *command: str, without: tuple[str, ...] = (), with_cover: bool = True, sound=sound) -> None:
        maker.program(f"notes_{name}", "notes", sound, *command, wishes=wished(*without, cover=with_cover))

    note, comments = NOTES, _comments(NOTES)
    program("flac.flac", "flac", "-s", *(f"--tag={line}" for line in comments), f"--picture={cover}", "-o", "OUT", "IN")
    program("oggenc.ogg", "oggenc", "-Q", *(part for line in comments for part in ("-c", line)), "-c",
            f"METADATA_BLOCK_PICTURE={_picture_block()}", "-o", "OUT", "IN")
    program("opusenc.opus", "opusenc", "--quiet", *(part for line in comments for part in ("--comment", line)), "--picture", str(cover),
            "IN", "OUT", sound=opus_sound)
    lame = ["--tt", note["title"], "--ta", " / ".join(note["artists"]), "--tl", note["album"], "--ty", note["date"][:4], "--tn", "3/12",
            "--tg", note["genres"][0], "--tc", note["comment"], "--tv", f"TPE2={note['album_artists'][0]}", "--tv", "TPOS=1/2",
            "--tv", f"TCOM={note['composers'][0]}", "--ti", str(cover)]
    maker.program("notes_lame.mp3", "notes", sound, "lame", "--quiet", "--id3v2-only", "--id3v2-utf16", *lame, "IN", "OUT",
                  wishes=wished() | {"artists": [" / ".join(note["artists"])], "date": note["date"][:4], "unheard": ("comment",)})
    ape = {"Title": note["title"], "Artist": note["artists"][0], "Album": note["album"], "Album Artist": note["album_artists"][0],
           "Track": "3/12", "Disc": "1/2", "Year": note["date"], "Genre": note["genres"][0], "Composer": note["composers"][0],
           "Comment": note["comment"]}
    maker.program("notes_wavpack.wv", "notes", sound, "wavpack", "-q", "-y", *(part for word, text in ape.items() for part in ("-w", f"{word}={text}")),
                  "--write-binary-tag", f"Cover Art (Front)=@{cover}", "IN", "-o", "OUT", wishes=wished() | {"artists": note["artists"][:1]})
    maker.program("notes_fdkaac.m4a", "notes", sound, "fdkaac", "-S", "-b", "128", "--title", note["title"], "--artist", note["artists"][0],
                  "--album", note["album"], "--album-artist", note["album_artists"][0], "--genre", note["genres"][0], "--date", note["date"],
                  "--composer", note["composers"][0], "--comment", note["comment"], "--track", "3/12", "--disk", "1/2",
                  "--tag-from-file", f"covr:{cover}", "-o", "OUT", "IN", wishes=wished() | {"artists": note["artists"][:1]})


def ours(program: Path, file: Path, scratch: Path) -> dict:
    """What the core finds, as Python gets it from ``Probe``; the cover's bytes come by way of ``scratch``."""
    scratch.unlink(missing_ok=True)
    done = subprocess.run([str(program), "--tell", str(file), "--to", str(scratch)], capture_output=True, encoding="utf-8")
    if done.returncode:
        raise ValueError(f"the core's program ends with {done.returncode}: {(done.stdout + done.stderr).strip()[:500]}")
    told = json.loads(done.stdout)
    if told.pop("fault"):
        raise ValueError(f"the core refuses it: {told['reason']}")
    found = {name: value for name, value in told.items() if name in (*NOTES, "seconds") and value not in ("", [], -1)}
    if told["cover"]:
        found["cover"] = scratch.read_bytes()
        scratch.unlink()
    return found


def theirs(file: Path) -> dict:
    """What FFmpeg finds, in the core's words."""
    with av.open(str(file)) as opened:
        stream = opened.streams.audio[0]
        said = {word.lower(): text for one in (opened, stream) for word, text in one.metadata.items()}
        found: dict = {name: text for name, word in WORDS.items() if (text := said.get(word) or said.get(ALSO.get(name, "")))}
        for name, (word, most, totals) in NUMBERS.items():
            first, _, last = said.get(word, "").partition("/")
            last = last or next((said[total] for total in totals if total in said), "")
            found |= {key: int(number) for key, number in ((name, first), (most, last)) if number}
        length = stream.duration * stream.time_base if stream.duration else Fraction(opened.duration or 0, av.time_base)
        found["seconds"] = float(length)
        if pictures := opened.streams.video:
            found["cover"] = next(bytes(packet) for packet in opened.demux(pictures[0]) if packet.size)
    return found


def _alike(name: str, one, other) -> bool:
    """FFmpeg has one text where there are several names."""
    if name == "seconds":
        return abs(one - other) <= LENGTH
    if isinstance(one, list) != isinstance(other, list):
        joined, text = (one, other) if isinstance(one, list) else (other, one)
        return joined == [part.strip() for part in re.split(r"[;\0]", text)] or [text] == joined
    return one == other


def differences(wishes: dict, mine: dict, other: dict) -> list[str]:
    """Where the core, FFmpeg and what was asked for are not all of one mind. FFmpeg may say nothing of ``wishes["unheard"]``."""
    unheard = wishes.get("unheard", ())
    def shown(value) -> str:
        return f"{len(value)} bytes" if isinstance(value, bytes) else repr(value)

    wrong = []
    for name in (*NOTES, "cover", "seconds"):
        want = mine.get(name) if name == "seconds" else wishes.get(name)
        found = [f"{who} finds {shown(notes[name]) if name in notes else 'nothing'}" for who, notes in (("the core", mine), ("FFmpeg", other))
                 if not (notes is other and name in unheard and name not in notes)
                 and ((name in notes) != (want is not None) or (want is not None and not _alike(name, notes[name], want)))]
        if found:
            wrong.append(f"{name}: {shown(want) if want is not None else 'nothing'} is meant, " + " and ".join(found))
    return wrong


def judged(program: Path, file: judge_files.File, scratch: Path) -> dict:
    mine, other = ours(program, file.path, scratch), theirs(file.path)
    wrong = differences(file.wishes, mine, other)
    if not wrong:       # and each note, changed a little, is noticed
        for name, value in mine.items():
            changed = {str: lambda v: v + "x", list: lambda v: v[::-1] + ["x"], int: lambda v: v + 1, float: lambda v: v + 1, bytes: lambda v: v[:-1]}
            if not differences(file.wishes, mine | {name: changed[type(value)](value)}, other):
                wrong.append(f"the judge would not notice: another {name}")
    return {"encoder": file.encoder, "notes": len(mine), "wrong": wrong}
