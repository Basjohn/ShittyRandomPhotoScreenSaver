"""The built audio core's check, on GitHub's runner and on any machine that has the module: it loads through its one
importer, the player's two behind the gate, is refused where it must be, and plays a computed sound into memory, number for
number. It opens no device and makes no sound.

    python native/audio/check.py --smp --module-dir DIR --json FILE
    python native/audio/check.py --smp --module-dir DIR --json FILE --module _srpss_audio_listener     (the test player's)
    python native/audio/check.py --module-dir DIR --json FILE --module _srpss_app_sound                (the products')

Exit 0 when every check passes. The build's manifest is written from the JSON (``tools/audio_module_build.py``).
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import struct
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def crc(data: bytes, bits: int, poly: int) -> int:
    value = 0
    for byte in data:
        value ^= byte << (bits - 8)
        for _ in range(8):
            value = ((value << 1) ^ (poly if value >> (bits - 1) else 0)) & ((1 << bits) - 1)
    return value


def damaged_flac() -> bytes:
    """Three frames of 4096 equal numbers each, 44.1 kHz, mono, 16 bit. The second one's checksum is wrong."""
    packed = (44100 << 44) | (15 << 36) | (3 * 4096)
    song = b"fLaC" + bytes((0x80, 0, 0, 34)) + bytes((0x10, 0, 0x10, 0)) + bytes(6) + packed.to_bytes(8, "big") + bytes(16)
    for number in range(3):
        head = bytes((0xFF, 0xF8, 0xC9, 0x08, number))
        frame = head + bytes((crc(head, 8, 0x07), 0)) + (1000 * (number + 1)).to_bytes(2, "big")
        song += frame + (crc(frame, 16, 0x8005) ^ (number == 1)).to_bytes(2, "big")
    return song


def gaps(core, folder: Path) -> bool:
    file = folder / "audio_check.flac"
    file.write_bytes(damaged_flac())
    engine = core.module.Engine()
    try:
        engine.command(1, "track", track=9, path=str(file))
        engine.command(2, "play")
        engine.advance(3 * 4096 + 4410)
        state = engine.state()
    finally:
        engine.close()
        file.unlink()
    return (state["gaps"] == [(4096, 4096, True)] and state["results"][-1]["fault"] == "" and state["codec"] == "flac"
            and state["at"] == (9, 3 * 4096))


def play(core, folder: Path) -> dict[str, bool]:
    """A second of sound from a file of the check's own through the whole engine, and a file that is not there."""
    rate, file = 44100, folder / "audio_check.wav"
    samples = array.array("h", (round(12000 * math.sin(i * 0.03 * (1 + i % 2))) for i in range(2 * rate)))
    if sys.byteorder != "little":
        samples.byteswap()
    with wave.open(str(file), "wb") as song:
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(samples.tobytes())
    engine = core.module.Engine()
    try:
        engine.command(1, "track", track=7, path=str(file))
        engine.command(2, "play")
        sound = engine.advance(rate + 4410)
        state = engine.state()
        engine.command(3, "track", track=8, path=str(folder / "there is no such file.wav"))
        engine.advance(4410)
        after = engine.state()["results"][-1]
    finally:
        engine.close()
        file.unlink()
    try:
        engine.state()
        closed = False
    except RuntimeError:
        closed = True
    return {
        "plays every number": sound == samples.tobytes() + bytes(4410 * 4) and state["pure"],
        "tells how it ended": [(r["kind"], r["of"], r["fault"]) for r in state["results"]][-1] == ("track_ended", 7, ""),
        "the render thread keeps its rule": state["breaches"] == 0 and state["late"] == 0,
        "a missing file has its reason": (after["kind"], after["of"], after["fault"]) == ("track_failed", 8, "cannot_read"),
        "a closed engine refuses": closed,
    }


def shared(core, folder: Path) -> bool:
    """A second of one steady value at 44.1 kHz through an output that is always 48 kHz stereo: half as loud, then mute."""
    file = folder / "audio_check_shared.wav"
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(44100)
        song.writeframes((16384).to_bytes(2, "little") * 44100)
    engine = core.module.Engine(rate=48000)
    try:
        engine.command(1, "volume", level=0.5)
        engine.command(2, "track", track=5, path=str(file))
        engine.command(3, "play")
        heard = array.array("f", engine.advance(24000))
        half = engine.state()
        engine.command(4, "mute", on=True)
        engine.advance(12000)
        silent = engine.advance(4800)
        muted = engine.state()
    finally:
        engine.close()
        file.unlink()
    place, track, frame, rate = half["segments"][-1]
    return (len(heard) == 48000 and all(abs(value - 0.25) < 1e-6 for value in heard[2000:])
            and (half["volume"], half["muted"], half["pure"], half["output"]["rate"]) == (0.5, False, False, 48000)
            and (place, track, frame, rate) == (0, 5, 0, 44100)
            and (half["at"], half["codec"], half["not_played"]) == ((5, 22050), "pcm", "")
            and not any(silent) and (muted["volume"], muted["muted"]) == (0.5, True) and muted["breaches"] == 0
            and half["clock"]["pace"] == 48000.0 and half["clock"]["since"] == 0
            and half["device"] == dict(id="memory", name="Memory", alone=False, raw=False, effects="", naming="", ready=True,
                                       trouble="", gaps=0, delay=0, all=[("memory", "Memory", True)], known=False, later=0))


def followed(core, folder: Path) -> dict[str, bool]:
    """Two halves of a song one behind the other are the song. Its second half says that it is to be 20 dB quieter."""
    rate = 44100
    samples = [round(12000 * math.sin(i * 0.03)) for i in range(rate)]
    whole = array.array("h", samples).tobytes()
    text = b"\0REPLAYGAIN_TRACK_GAIN\0-20.00 dB"
    note = b"TXXX" + len(text).to_bytes(4, "big") + bytes(2) + text
    note = b"ID3\3\0\0" + bytes((0, 0, 0, len(note))) + note
    note = b"id3 " + len(note).to_bytes(4, "little") + note
    files = [folder / "audio_check_first.wav", folder / "audio_check_second.wav"]
    for file, part, behind in zip(files, (samples[:20001], samples[20001:]), (b"", note)):
        data = array.array("h", part).tobytes()
        inside = (b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data"
                  + len(data).to_bytes(4, "little") + data + behind)
        file.write_bytes(b"RIFF" + len(inside).to_bytes(4, "little") + inside)

    def play_both(**wish) -> tuple[bytes, dict, dict]:
        engine = core.module.Engine()
        try:
            engine.command(1, "sound", **wish)
            engine.command(2, "track", track=1, path=str(files[0]))
            engine.command(3, "next", track=2, path=str(files[1]), after=1)
            engine.advance(480)
            before = engine.state()
            engine.command(4, "play")
            return engine.advance(rate), before, engine.state()
        finally:
            engine.close()

    try:
        sound, before, after = play_both()
        quieter, _, gained = play_both(gain="track", preamp=6.0)
    finally:
        for file in files:
            file.unlink()
    second = array.array("h", quieter)[20001:]
    return {
        "two halves are the song": sound == whole and after["pure"] and (before["next"], after["next"]) == (2, 0)
        and [r["of"] for r in after["results"] if r["kind"] == "track_ended"] == [1, 2],
        "a song at the wished loudness": quieter[:30000] == whole[:30000]
        and all(abs(is_ - was * 10 ** (-14 / 20)) < 2 for is_, was in zip(second, samples[20001:]))
        and gained["sound"] == dict(gain="track", preamp=6.0, join="gapless", seconds=0.0, night=False, voice=False)
        and (gained["gain"]["source"], gained["gain"]["limit"]) == ("replaygain", "")
        and abs(gained["gain"]["given"] + 14) < 1e-9,
    }


def too_loud(core, folder: Path) -> bool:
    """A second of a tone in floats, for half of it 6 dB above full scale: nothing comes out higher than that."""
    rate, file = 48000, folder / "audio_check_loud.wav"
    tone = array.array("f", ((2.0 if i >= rate // 2 else 0.5) * math.sin(i * 0.05) for i in range(rate)))
    data = tone.tobytes()
    inside = b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 3, 1, rate, rate * 4, 4, 32) + b"data" + struct.pack("<I", len(data)) + data
    file.write_bytes(b"RIFF" + struct.pack("<I", len(inside)) + inside)
    engine = core.module.Engine(rate=rate)
    try:
        engine.command(1, "track", track=6, path=str(file))
        engine.command(2, "play")
        heard = array.array("f", engine.advance(rate))[::2]
        state = engine.state()
    finally:
        engine.close()
        file.unlink()
    return (heard[:23000] == tone[:23000] and 0.99 < max(map(abs, heard)) <= 1.0 and not state["pure"]
            and rate // 2 <= state["limited"] <= rate // 2 + 480)


def equalized(core, folder: Path) -> bool:
    """A tone at 1 kHz comes out as the curve and the gain before it say. Without a curve it is the file's own again, and
    what is no curve is refused with a sentence."""
    rate, file = 48000, folder / "audio_check_equalized.wav"
    tone = array.array("h", (round(8000 * math.sin(i * math.tau / 48)) for i in range(4 * rate)))
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(tone.tobytes())
    curve = {"sliders": [0, 0, 0, 0, 0, 6, 0, 0, 0, 0], "bands": [{"kind": "low_shelf", "frequency": 40, "gain": 12, "width": 2}],
             "pregain": -9}
    engine = core.module.Engine()
    try:
        engine.command(1, "sound", equalizer=curve)
        engine.command(2, "track", track=4, path=str(file))
        engine.command(3, "play")
        engine.advance(rate // 2)
        raised, is_ = array.array("h", engine.advance(rate // 2)), engine.state()
        engine.command(4, "sound")
        engine.advance(rate // 2)
        own, flat = engine.advance(rate // 2), engine.state()
        engine.command(5, "sound", equalizer={"bands": [{"kind": "bell", "frequency": 100, "gain": math.nan, "width": 1}]})
        engine.advance(480)
        answer = engine.state()["results"][-1]
    finally:
        engine.close()
        file.unlink()
    level = 20 * math.log10(max(raised) / 8000)
    return (abs(level + 3) < 0.01 and is_["equalizer"]["on"] and is_["equalizer"]["pregain"] == -9
            and abs(is_["equalizer"]["highest"] - 12) < 0.5 and not is_["pure"]
            and own == tone[3 * rate // 2:2 * rate].tobytes() and flat["pure"]
            and flat["equalizer"] == dict(on=False, highest=0.0, pregain=0.0)
            and (answer["kind"], answer["of"]) == ("refused", 5) and answer["reason"].startswith("A band lies between"))


def at_night(core, folder: Path) -> bool:
    """The soft half of a song is lifted by Night Mode, the loud one is as loud as the whole and stays, and a second after Night
    Mode has gone the song is the file's own again."""
    rate, file = 48000, folder / "audio_check_night.wav"
    loud, soft = (array.array("h", (round(height * math.sin(i * math.tau / 48)) for i in range(48))) for height in (8000, 800))
    tone = loud * (12 * rate // 48) + soft * (12 * rate // 48)
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(tone.tobytes())
    engine = core.module.Engine()
    try:
        found = core.module.Measure(str(file)).run()
        engine.command(1, "sound", night=True)
        engine.command(2, "track", track=4, path=str(file), measured={"line": found["line"]})
        engine.command(3, "play")
        lifted, on = array.array("h", engine.advance(18 * rate)), engine.state()
        engine.command(4, "sound")
        engine.advance(rate * 11 // 10)
        own, off = array.array("h", engine.advance(rate)), engine.state()
    finally:
        engine.close()
        file.unlink()
    begins = 18 * rate + rate * 11 // 10
    return (on["sound"]["night"] and not on["pure"] and len(found["line"]) == 2 * 48
            and max(lifted[:12 * rate]) == 8000 and 2 * 800 < max(lifted[17 * rate:]) < 4 * 800
            and off["pure"] and not off["sound"]["night"] and own == tone[begins:begins + rate])


def with_the_voice_forward(core, folder: Path) -> bool:
    """The line of a made voice says how high it is, and with Voice Boost it is louder. Without its line nothing is changed."""
    rate, file, height = 48000, folder / "audio_check_voice.wav", 300
    turn = [sum(math.sin(math.tau * i * k * height / rate) / k for k in range(1, 9)) for i in range(rate // height)]
    tone = array.array("h", (round(1500 * value) for value in turn)) * (6 * height)
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(tone.tobytes())

    def played(measured: dict[str, bytes]) -> tuple[array.array, dict]:
        engine = core.module.Engine()
        try:
            engine.command(1, "sound", voice=True)
            engine.command(2, "track", track=4, path=str(file), measured=measured)
            engine.command(3, "play")
            engine.advance(2 * rate)
            return array.array("h", engine.advance(rate)), engine.state()
        finally:
            engine.close()

    try:
        line = core.module.Measure(str(file)).run()["voice"]
        (own, plain), (raised, on) = played({}), played({"voice": line})
    finally:
        file.unlink()
    said = [90 * 2 ** ((number - 1) / 72) for number in line[200:400:2]]
    power = [sum(value * value for value in sound) for sound in (own, raised)]
    return (len(line) == 2 * 6 * 50 and all(abs(math.log2(one / height)) < 0.03 for one in said)
            and plain["pure"] and own == tone[2 * rate:3 * rate] and on["sound"]["voice"] and not on["pure"]
            and 3.0 < 10 * math.log10(power[1] / power[0]) < 7.0)


def with_its_beats(core, folder: Path) -> bool:
    """The beats of a made song are where they were put, a silent one has none, and measuring leaves the asking thread as it was."""
    rate, file, step = 48000, folder / "audio_check_beats.wav", 24000
    beat = [round(16000 * math.sin(math.tau * 60 * i / rate) * math.exp(-i / 3000)) for i in range(step)]
    high = [round(6000 * math.sin(math.tau * 2000 * i / rate) * math.exp(-i / 600)) for i in range(step)]
    bar = array.array("h", beat + high + beat + high)
    found = []
    for song in (bar * 10, array.array("h", bytes(2 * rate * 20))):
        with wave.open(str(file), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(song.tobytes())
        try:
            found.append(core.module.Measure(str(file)).run()["beats"])
        finally:
            file.unlink()
    beats, none = found
    times = [time / 1e4 for time in array.array("I", beats["times"])] if beats else []
    return (none is None and 38 <= len(times) <= 41 and all(abs(time - round(2 * time) / 2) < 0.015 for time in times)
            and len(beats["places"]) == len(beats["clear"]) == len(times) and beats["sure"] and 0 <= beats["speed"] <= 1 and beats["pulse"] == beats["times"])


def for_speakers(core, folder: Path) -> bool:
    """A sound on the left is heard from both right speakers of 5.1 where it is wished everywhere and the sides are changed
    over. Without a wish it is where it was, and what no room can be is refused with a sentence."""
    rate, file = 48000, folder / "audio_check_speakers.wav"
    left = [round(8000 * math.sin(i * math.tau / 48)) for i in range(4 * rate)]
    with wave.open(str(file), "wb") as song:
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(array.array("h", (value for one in left for value in (one, 0))).tobytes())
    engine = core.module.Engine(rate=rate, channels=6)

    def heard() -> list[bool]:
        """Which of the six channels have the sound to the bit. The others must be silent."""
        engine.advance(rate // 2)
        first = heard.first = heard.first + rate // 2
        sound = array.array("f", engine.advance(rate // 2))
        heard.first += rate // 2
        own, silence = [value / 32768 for value in left[first:first + rate // 2]], [0.0] * (rate // 2)
        channels = [sound[i::6].tolist() for i in range(6)]
        return [channel == own for channel in channels if channel in (own, silence)]

    heard.first = 0
    try:
        engine.command(1, "devices", other={"volume": 1.0, "speakers": {"upmix": "everywhere", "swapped": True}})
        engine.command(2, "track", track=4, path=str(file))
        engine.command(3, "play")
        everywhere, is_ = heard(), engine.state()
        engine.command(4, "devices", other={"volume": 1.0})
        own, off = heard(), engine.state()
        engine.command(5, "devices", other={"volume": 1.0, "speakers": {
            "kind": "2.1", "crossover": 80, "boosted": True, "balance": 0.5, "crossfeed": 0.5, "mono": True,
            "places": {"bass": {"level": -3, "distance": 2.5, "there": True}}}})
        engine.command(6, "devices", other={"volume": 1.0, "speakers": {"places": {"center": {"distance": math.nan}}}})
        engine.advance(rate // 2)
        last = engine.state()
    finally:
        engine.close()
        file.unlink()
    names, answer = ["front_left", "front_right", "center", "bass", "back_left", "back_right"], last["results"][-1]
    return (everywhere == [False, True, False, False, False, True] and is_["speakers"] == dict(on=True, there=names, quieter=0.0)
            and own == [True, False, False, False, False, False] and off["speakers"] == dict(on=False, there=names, quieter=0.0)
            and last["speakers"]["there"] == ["front_left", "front_right", "bass"] and last["speakers"]["quieter"] > 0
            and (answer["kind"], answer["of"]) == ("refused", 6) and answer["reason"].startswith("A speaker stands at most"))


def seen(core, folder: Path) -> dict[str, bool]:
    """Whoever looks into the ring finds what is heard at this moment, or what will be, and silence once the player stands."""
    from smp.audio.ring import RingGone, RingReader

    rate, file = 48000, folder / "audio_check_seen.wav"
    samples = array.array("h", (round(9000 * math.sin(i * 0.03 * (1 + i % 2))) for i in range(8 * rate)))
    with wave.open(str(file), "wb") as song:
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(samples.tobytes())
    engine = core.module.Engine(rate=rate)
    moved = 0

    def advance(frames: int) -> bytes:
        nonlocal moved
        moved += frames
        return engine.advance(frames)

    def now(later: float = 0.0) -> int:
        """In memory the time is what was played. The state's clock would not do: it stands with the player."""
        return round((moved / rate + later) * 1e9)

    try:
        engine.command(1, "ring", on=True)
        engine.command(2, "track", track=5, path=str(file))
        engine.command(3, "play")
        sound, first = advance(rate // 2), engine.state()
        with RingReader(first["ring"]) as reader:
            look, about = reader.heard(4800, now=now()), reader.about(now=now())
            coming = reader.heard(4800, ahead=0.3, now=now())
            came = advance(rate * 3 // 10)
            engine.command(4, "pause")
            advance(rate // 2)
            quiet = [reader.heard(4800, now=now(later)) for later in (0.0, 4.0)]
            engine.command(5, "ring", on=False)
            advance(480)
            last, gone = reader.heard(4800, now=now()), engine.state()["ring"]
        try:
            RingReader(first["ring"]).close()
            left = True
        except RingGone:
            left = False
    finally:
        engine.close()
        file.unlink()
    found = {
        "the ring has what is heard": look.sound.tobytes() == sound[-4800 * 8:] and look.sound.any()
        and (look.rate, look.layout, look.plays, look.open) == (rate, 3, True, True)
        and (about.track, about.frame, about.level) == (5, first["at"][1], 1.0) and look.place == first["at"][1],
        "and what will be heard": coming.sound.tobytes() == came[-4800 * 8:] and coming.sound.any(),
        "who stands is not seen": not any(one.sound.any() for one in quiet),
        "the ring goes when nobody wants it": not last.open and not last.plays and not last.sound.any() and gone == "" and not left,
    }
    return {name: bool(is_so) for name, is_so in found.items()}  # numpy has a truth of its own, and json does not know it


def measured(core, folder: Path) -> dict[str, bool]:
    """The tone of EBU Tech 3341 that is as loud as it is high, -23 dB on both sides, through the one pass: its numbers, the
    hash of its packets, and the song played with them."""
    from smp.audio.ring import RingReader

    rate, file = 48000, folder / "audio_check_measured.wav"
    tone = [round(32768 * 10 ** (-23 / 20) * math.sin(i * math.tau / 48)) for i in range(5 * rate)]
    samples = array.array("h", (value for one in tone for value in (one, one)))
    with wave.open(str(file), "wb") as song:
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(samples.tobytes())
    engine = core.module.Engine(rate=rate)
    try:
        found = core.module.Measure(str(file), places=10).run()
        stopped = core.module.Measure(str(file))
        stopped.stop()
        engine.command(1, "ring", on=True)
        engine.command(2, "sound", gain="track")
        engine.command(3, "track", track=6, path=str(file), measured={key: found[key] for key in ("loudness", "peak", "mixture", "line", "voice")})
        engine.command(4, "play")
        engine.advance(rate // 2)
        state = engine.state()
        with RingReader(state["ring"]) as reader:
            about = reader.about(now=round(5e8))
        nothing = stopped.run()
    finally:
        engine.close()
        file.unlink()
    missing = core.module.Measure(str(file)).run()
    height, level = 10 ** (-23 / 20), 10 ** (5 / 20)
    return {
        "a song is measured": abs(found["loudness"] + 23) < 0.1 and abs(found["peak"] / height - 1) < 0.01
        and found["mixture"] == found["peak"] and found["hash"] == hashlib.blake2b(samples.tobytes(), digest_size=16).hexdigest()
        and list(array.array("b", found["waveform"])) == [-127, 127] * 10
        and (found["frames"], found["format"]["rate"], found["codec"], found["not_played"], found["gaps"], found["fault"])
        == (5 * rate, rate, "pcm", "", [], "")
        and abs(core.module.album_loudness([found["blocks"]] * 3) + 23) < 0.1 and core.module.album_loudness([bytes(4000)]) is None
        and nothing is None and (missing["fault"], missing["format"]["rate"]) == ("cannot_read", 0)
        and found["measured_by"] == missing["measured_by"] == core.info["measured_by"] > 0
        and found["behind"] is missing["behind"] is True,
        "and played at the loudness that was found": state["gain"]["source"] == "measured" and abs(state["gain"]["given"] - 5) < 0.1
        and abs(about.level / level - 1) < 0.02 and abs(about.loudness - found["loudness"]) < 1e-4,
    }


def named(core, folder: Path) -> bool:
    """A file says what it is called and shows its cover, whose bytes come only when they are asked for. One that says nothing
    says that, and one that is not there says why."""
    rate, file = 48000, folder / "audio_check_named.wav"
    cover = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 300, 200) + bytes(5000)
    frames = b"".join(name + struct.pack(">I2x", len(body)) + body for name, body in (
        (b"TIT2", b"\1" + "\ufeffGr\u00fc\u00dfe \u266b".encode("utf-16-le")), (b"TPE1", b"\3One\0Two"), (b"TRCK", b"\0" b"3/12"),
        (b"APIC", b"\0image/png\0\3\0" + cover)))
    note = b"ID3\3\0\0" + bytes(len(frames) >> shift & 127 for shift in (21, 14, 7, 0)) + frames
    silence(file)
    bare = core.module.Probe(str(file)).run()
    sound = file.read_bytes()
    file.write_bytes(sound + b"id3 " + struct.pack("<I", len(note)) + note)
    try:
        said, shown = core.module.Probe(str(file)).run(), core.module.Probe(str(file), cover=True).run()
        stopped = core.module.Probe(str(file))
        stopped.stop()
        nothing = stopped.run()
    finally:
        file.unlink()
    missing = core.module.Probe(str(file)).run()
    picture = dict(kind="png", width=300, height=200, size=len(cover), front=True)
    kept = {key: said[key] for key in ("frames", "codec", "bit_rate", "not_played", "fault", "reason")}
    return ((said["title"], said["artists"], said["track"], said["tracks"], said["year"], said["album"])
            == ("Gr\u00fc\u00dfe \u266b", ["One", "Two"], 3, 12, None, "")
            and said["cover"] == {**picture, "data": None} and shown["cover"] == {**picture, "data": cover}
            and kept == dict(frames=rate, codec="pcm", bit_rate=16 * rate, not_played="", fault="", reason="")
            and (bare["title"], bare["artists"], bare["cover"], bare["track"], bare["frames"]) == ("", [], None, None, rate)
            and nothing is None and (missing["fault"], missing["format"]["rate"], missing["frames"]) == ("cannot_read", 0, None))


def told(core, folder: Path) -> bool:
    """A host that sleeps on the engine's event is woken by what changes, and by nothing while a song plays or stands."""
    from core.audio.news import wait

    rate, file = 48000, folder / "audio_check_told.wav"
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(b"\1\2" * 30 * rate)
    engine = core.module.Engine(rate=rate)

    def news(seconds: float) -> bool:
        """Whether there is any at the end of that time. The state is asked for only then."""
        engine.advance(round(seconds * rate))
        return wait(engine.event(), 0) and bool(engine.state())

    try:
        news(0.1)
        quiet = not wait(engine.event(), 0.05)
        engine.command(1, "track", track=1, path=str(file))
        engine.command(2, "play")
        woken = wait(engine.event(), 10)            # by the core's own threads: nobody moves its clock here
        begins, plays = news(2), news(20)
        engine.command(3, "pause")
        pauses, goes, stands = news(0.5), news(5), news(600)
    finally:
        engine.close()
        file.unlink()
    return (quiet, woken, begins, plays, pauses, goes, stands) == (True, True, True, False, True, True, False)


def nowhere_else(core) -> bool:
    """Memory is the one device there is, and what holds for it comes with the table, whole or not at all."""
    engine = core.module.Engine(alone=True, name="A check")
    row = dict(device="memory", volume=0.25, later=12)
    try:
        engine.command(1, "output", device="any")
        engine.command(2, "devices", devices=[row, dict(device="another", volume=0.5)], other=dict(volume=1.0))
        engine.command(3, "devices", devices=[row, row], other=dict(volume=1.0))
        engine.command(4, "volume", level=0.75, device="another")
        engine.command(5, "devices", devices=[row], other=dict(volume=1.0, alone=True))
        engine.advance(480)
        before = engine.state()
        engine.command(6, "volume", level=0.5)  # for the device that is heard, and so its row has it too
        engine.command(7, "devices", devices=[dict(row, volume=0.5)], other=dict(volume=0.1))
        engine.advance(480)
        state = engine.state()
    finally:
        engine.close()
    return ([answer["kind"] for answer in state["results"]] == ["refused", "done", "refused", "done", "refused",
                                                                         "done", "done"]
            and [(one["volume"], one["device"]["known"], one["device"]["later"]) for one in (before, state)]
            == [(0.25, True, 12), (0.5, True, 12)])


def hosted() -> bool:
    """One of GitHub's own machines, where nobody listens."""
    return (os.environ.get("GITHUB_ACTIONS"), os.environ.get("RUNNER_ENVIRONMENT")) == ("true", "github-hosted")


def silence(file: Path) -> None:
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(48000)
        song.writeframes(bytes(2 * 48000))


def soft(state: dict, most: float) -> bool:
    """A volume belongs to a device: on a machine that has none there is none."""
    return state["volume"] is None and not state["device"]["known"] if not state["device"]["id"] else 0 < state["volume"] <= most


def shut(core, folder: Path) -> bool:
    """The listener's engine on this computer's own devices: soft, and as nobody has pressed Play, it opens none."""
    file = folder / "audio_check_shut.wav"
    silence(file)
    engine = core.module.Engine(listener=True)
    try:
        engine.command(1, "track", track=3, path=str(file))
        engine.command(2, "play")
        until = time.monotonic() + 10
        while (state := engine.state())["results"][2:] == [] and time.monotonic() < until:
            time.sleep(0.01)
    finally:
        engine.close()
        file.unlink()
    last = state["results"][-1]
    return (soft(state, 0.01) and (last["kind"], last["of"], last["fault"]) == ("output_failed", 3, "device")
            and last["reason"].startswith("No device is opened") and not state["open"] and state["phase"] == "paused")


def only_read(core, folder: Path) -> bool:
    """An app's engine on this computer's own devices: at the volume it was given, and before its host says play it has read
    the file and opened nothing."""
    file = folder / "audio_check_read.wav"
    silence(file)
    engine = core.module.Engine(app="SRPSS check", volume=0.25)
    try:
        engine.command(1, "track", track=3, path=str(file))
        until = time.monotonic() + 10
        while (state := engine.state())["phase"] != "paused" and time.monotonic() < until:
            time.sleep(0.01)
    finally:
        engine.close()
        file.unlink()
    return (soft(state, 0.25) and (state["volume"] or 0.25, state["codec"], state["phase"], state["open"])
            == (0.25, "pcm", "paused", False))


#: The ways to a device that ask for no consent, and the module that has each.
ROADS = {"_srpss_audio_listener": dict(listener=True), "_srpss_app_sound": dict(app="SRPSS check", volume=0.0)}


def refused(core, **asked) -> bool:
    try:
        core.module.Engine(**asked).close()
    except ValueError:
        return True
    return False


def check(module_dir: Path, folder: Path, name: str) -> dict:
    from core.audio import core_module
    from core.smp import SMP_FLAG
    from smp.audio import loader

    checks: dict[str, bool] = {}
    report: dict = {"python": sys.version, "checks": checks, "ok": False}

    def load():
        return core_module.load(name, module_dir) if name == core_module.APP_SOUND else loader.load(module_dir, name)

    if name in loader.FOLDERS:
        argv, sys.argv = sys.argv, [arg for arg in sys.argv if arg != SMP_FLAG]
        try:
            load()
            checks["closed gate refuses"] = False
        except core_module.AudioCoreUnavailable:
            checks["closed gate refuses"] = name not in sys.modules
        finally:
            sys.argv = argv

    try:
        core = load()
    except core_module.AudioCoreUnavailable as exc:
        checks["loads"] = False
        report["reason"] = exc.reason
        return report
    checks["loads"] = True
    checks["loads once"] = load().module is core.module
    file = core_module.module_file(module_dir, name)
    checks["another ABI is refused"] = (core_module.refusal(core.info, file, name) is None
                                        and core_module.refusal(core.info, file, name, core_module.EXPECTED_ABI + 1) is not None)
    checks["no Qt in the process"] = not any(name.split(".")[0] in ("PySide6", "shiboken6") for name in sys.modules)
    checks.update(play(core, folder))
    checks["a damaged place is told"] = gaps(core, folder)
    checks["another rate, half as loud, then mute"] = shared(core, folder)
    checks.update(followed(core, folder))
    checks["nothing passes full scale"] = too_loud(core, folder)
    checks["the sound follows the equalizer's curve"] = equalized(core, folder)
    checks["Night Mode lifts what is soft and leaves nothing behind"] = at_night(core, folder)
    checks["Voice Boost follows a measured voice and raises it"] = with_the_voice_forward(core, folder)
    checks["the beats of a song are found when it is measured"] = with_its_beats(core, folder)
    checks["the sound is on the speakers that are wished for"] = for_speakers(core, folder)
    checks.update(seen(core, folder))
    checks.update(measured(core, folder))
    checks["a file says what it is called and shows its cover"] = named(core, folder)
    checks["a host is woken by what changes and by nothing else"] = told(core, folder)
    checks["memory is one device and takes the table of devices"] = nowhere_else(core)
    checks["it has no other module's way to a device"] = all(refused(core, **asked) for owner, asked in ROADS.items() if owner != name)
    if name == core_module.APP_SOUND:
        checks["an app has a name and a volume"] = all(refused(core, **asked) for asked in (
            dict(app=""), dict(app="SRPSS check"), dict(app="", volume=0.5), dict(app="SRPSS check", volume=1.1),
            dict(app="SRPSS check", volume=0.5, alone=True)))
    if name in ROADS and hosted():
        opens_none = {"_srpss_audio_listener": shut, "_srpss_app_sound": only_read}[name]
        checks["it opens nothing before it is told to"] = opens_none(core, folder)
    report["runtime_info"] = dict(core.info)
    report["module_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    report["ok"] = all(checks.values())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--smp", action="store_true", help="open the player's gate for this process: its two modules need it")
    parser.add_argument("--module-dir", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--module", default="_srpss_audio_core", choices=("_srpss_audio_core", *ROADS))
    args = parser.parse_args()
    args.json.parent.mkdir(parents=True, exist_ok=True)
    report = check(args.module_dir.resolve(), args.json.resolve().parent, args.module)
    text = json.dumps(report, indent=2) + "\n"
    print(text, end="")
    args.json.write_text(text, encoding="utf-8")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
