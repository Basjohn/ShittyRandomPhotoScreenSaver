"""The audio core's test player (``tools/smp_player.py``): its window on the real core, playing into memory only. No test
gives it a device; that none can is ``test_smp_no_sound_here.py``'s."""
from __future__ import annotations

import array
import importlib.util
import math
import sys
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QPushButton

from core import smp as gate
from smp.audio import loader
from tools import smp_player

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = ROOT / loader.FOLDERS[loader.LISTENER_NAME]
needs_module = pytest.mark.skipif(not INSTALLED.is_dir(), reason="this checkout has no test player's module (release/audio_listener)")


def _wav(path: Path, seconds: float, value: int = 16384, rate: int = 44100) -> Path:
    with wave.open(str(path), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(value.to_bytes(2, "little") * round(seconds * rate))
    return path


class _Heard:
    """The engine, and all that it played."""

    def __init__(self, engine) -> None:
        self._engine = engine
        self.sound = array.array("f")
        self.device: dict = {}                  # what it says of its device, in place of having none
        self.routes: list[dict] = []            # where the sound was sent

    def state(self) -> dict:
        state = self._engine.state()
        state["device"].update(self.device)
        return state

    def command(self, number: int, kind: str, **wish) -> None:
        if kind == "devices":
            self.routes.append({"raw": wish["other"]["raw"]})
        self._engine.command(number, kind, **wish)

    def advance(self, frames: int) -> bytes:
        sound = self._engine.advance(frames)
        self.sound.frombytes(sound)
        return sound

    def __getattr__(self, name):
        return getattr(self._engine, name)


@pytest.fixture
def player(monkeypatch, qt_app):
    """The window without its timer: ``wait`` lets time pass."""
    monkeypatch.setattr(sys, "argv", ["smp_player.py", gate.SMP_FLAG])
    now = [0.0]
    monkeypatch.setattr(smp_player, "time", SimpleNamespace(monotonic=lambda: now[0]))
    module = loader.load(name=loader.LISTENER_NAME).module
    engine = _Heard(module.Engine(rate=smp_player.MEMORY_RATE))
    window = smp_player.PlayerWindow(engine, module, memory=True)
    window.timer.stop()

    def wait(seconds: float) -> dict:
        for _ in range(round(seconds * 1000 / smp_player.TICK_MS)):
            now[0] += smp_player.TICK_MS / 1000
            window.tick()
        return window.songs.state

    yield SimpleNamespace(window=window, engine=engine, wait=wait)
    window.close()


def _ended(state: dict) -> list[int]:
    return [result["of"] for result in state["results"] if result["kind"] == "track_ended"]


@needs_module
def test_opening_files_plays_nothing_and_play_plays_them_one_after_the_other(player, tmp_path):
    window = player.window
    assert not window.play_button.isEnabled()
    window.open([_wav(tmp_path / f"{i}.wav", 0.4) for i in range(4)])
    state = player.wait(1)
    assert (state["phase"], state["open"], state["at"]) == ("paused", False, (1, 0)) and not any(player.engine.sound)
    window.play_button.click()
    state = player.wait(1)
    assert state["phase"] == "playing" and state["track"] == 3
    window.play_button.click()
    state = player.wait(4)
    assert (state["phase"], state["open"]) == ("paused", False) and state["track"] == 3       # the device is let go
    window.play_button.click()
    state = player.wait(5)
    assert _ended(state) == [1, 2, 3, 4] and (state["phase"], state["open"]) == ("ended", False)
    window.play_button.click()                                                              # once more, from the first
    assert player.wait(0.2)["phase"] == "playing"


@needs_module
def test_what_is_opened_in_silence_waits_for_the_next_press(player, tmp_path):
    window, song = player.window, _wav(tmp_path / "song.wav", 0.4)
    broken = tmp_path / "broken.flac"
    broken.write_bytes(b"no music")
    for before in ([song], [broken]):                   # played to its end, and refused altogether
        window.open(before)
        window.play_button.click()
        player.wait(1)
        window.open([song])
        state = player.wait(4)
        assert (state["phase"], state["open"], state["at"][1]) == ("paused", False, 0)


@needs_module
def test_a_file_dropped_while_another_plays_is_heard_in_its_place(player, tmp_path, qt_app):
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent

    window = player.window
    window.open([_wav(tmp_path / "long.wav", 30), _wav(tmp_path / "never.wav", 30)])
    window.play_button.click()
    player.wait(0.5)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(_wav(tmp_path / "dropped.wav", 30)))])
    drop = QDropEvent(QPointF(5, 5), Qt.DropAction.MoveAction | Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.ShiftModifier)
    window.dropEvent(drop)
    assert drop.isAccepted() and drop.dropAction() == Qt.DropAction.CopyAction              # "moved" would delete the file
    state = player.wait(0.5)
    assert state["phase"] == "playing" and state["at"][1] > 0 and "dropped.wav" in window.name.text()
    assert state["next"] == 0


@needs_module
def test_a_folder_is_all_its_music_in_order_and_one_without_music_says_so(player, tmp_path):
    album, empty = tmp_path / "album", tmp_path / "empty"
    (album / "cd2").mkdir(parents=True)
    empty.mkdir()
    (album / "cover.jpg").write_bytes(b"")
    songs = [_wav(album / name, 0.1) for name in ("01.wav", "02.WAV", "cd2/01.wav")]
    player.window.open([album])
    assert player.window.songs.files == songs
    player.window.open([empty])
    assert player.window.songs.files == songs and "empty" in player.window.notes.text()


@needs_module
def test_it_begins_softer_than_the_file_and_grows_louder_slowly_however_fast_the_hand(player, tmp_path):
    window, sound = player.window, player.engine.sound

    def loudest(seconds: float) -> float:
        """Of what is heard in this time, in dB of the file's own level."""
        before = len(sound)
        player.wait(seconds)
        return 20 * math.log10(max(map(abs, sound[before:])) / 0.5 + 1e-12)

    # At the memory's own rate: this file begins with an edge, and at another rate an edge rings.
    window.open([_wav(tmp_path / "steady.wav", 30, rate=smp_player.MEMORY_RATE)])
    window.play_button.click()
    first = smp_player.FIRST_DB
    assert first <= -10 and abs(loudest(0.5) - first) < 0.1
    window.volume.setValue(0)
    rising = [loudest(0.25) for _ in range(12)]
    steps = [later - before for before, later in zip([first, *rising], rising)]
    assert max(steps) <= 20 * 0.25 + 1 and abs(rising[-1]) < 0.01                           # the core's rule: 20 dB a second
    assert rising[0] < first / 2 + 1                                                        # a quarter of a second later it is on its way
    window.volume.setValue(window.volume.minimum())                                         # down at once, and silent
    player.wait(0.25)
    assert loudest(0.25) < -200


@needs_module
def test_a_curve_is_heard_at_once_and_flat_is_the_song_itself(player, tmp_path):
    window, sound = player.window, player.engine.sound
    assert [window.curve.itemText(i) for i in range(window.curve.count())] == list(smp_player.CURVES)
    assert window.curve.currentText() == "Flat" and not player.wait(0.1)["equalizer"]["on"]
    window.open([_wav(tmp_path / "steady.wav", 30, rate=smp_player.MEMORY_RATE)])
    window.play_button.click()
    player.wait(0.5)
    own = sound[-1]
    refused = 0
    for name in list(smp_player.CURVES)[1:]:
        window.curve.setCurrentText(name)
        state = player.wait(0.5)
        refused += sum(result["kind"] == "refused" for result in state["results"])
        told = state["equalizer"]
        assert told["on"] and told["highest"] > 1 and abs(told["pregain"] + told["highest"]) < 1e-9, name
        assert max(map(abs, sound[-4800:])) <= own * 1.001, name                                # never louder than before
    window.curve.setCurrentText("Deep bass")
    player.wait(1.0)
    assert abs(sound[-1] / own - 1) < 0.01                      # the file is one steady value, and all of the bass is its gain
    window.curve.setCurrentText("Voices")
    player.wait(1.0)
    assert sound[-1] < own / 3
    window.curve.setCurrentText("Flat")
    assert not player.wait(0.5)["equalizer"]["on"] and sound[-1] == own and not refused


@needs_module
def test_the_speakers_list_changes_what_is_heard_and_keeps_the_curve(player, tmp_path):
    window, sound = player.window, player.engine.sound
    assert [window.speakers.itemText(i) for i in range(window.speakers.count())] == list(smp_player.SPEAKERS)
    assert window.speakers.currentText() == "As recorded" and not player.wait(0.1)["speakers"]["on"]
    file = tmp_path / "left.wav"
    with wave.open(str(file), "wb") as song:                    # one steady value on the left, and nothing on the right
        song.setnchannels(2)
        song.setsampwidth(2)
        song.setframerate(smp_player.MEMORY_RATE)
        song.writeframes((16384).to_bytes(4, "little") * (30 * smp_player.MEMORY_RATE))
    window.open([file])
    window.play_button.click()
    window.curve.setCurrentText("Deep bass")
    player.wait(1.5)
    left, refused = sound[-2], 0
    assert left > 0 and sound[-1] == 0
    for name in list(smp_player.SPEAKERS)[1:]:
        window.speakers.setCurrentText(name)
        state = player.wait(1.0)
        refused += sum(result["kind"] == "refused" for result in state["results"])
        assert state["equalizer"]["on"], name
    assert state["speakers"]["on"] and state["speakers"]["there"] == ["front_left", "front_right"]
    assert 0.1 * left < sound[-1] < sound[-2] < left            # the other ear hears a part of it
    window.speakers.setCurrentText("As recorded")
    assert not player.wait(1.0)["speakers"]["on"] and abs(sound[-2] - left) < 1e-6 and sound[-1] == 0 and not refused


@needs_module
def test_night_mode_lifts_what_is_soft_and_comes_and_goes_without_a_jump(player, tmp_path):
    window, sound, rate = player.window, player.engine.sound, smp_player.MEMORY_RATE
    assert [window.night.itemText(i) for i in range(window.night.count())] == list(smp_player.NIGHTS)
    assert window.night.currentText() == "Off" and not player.wait(0.1)["sound"]["night"]
    file = tmp_path / "soft.wav"
    # A square wave, so that every number is as large: loud for five seconds, and soft from there on.
    turns = [1 if i // (rate // 1000) % 2 else -1 for i in range(30 * rate)]
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(array.array("h", (turn * (8000 if i < 5 * rate else 500) for i, turn in enumerate(turns))).tobytes())
    window.open([file])
    window.play_button.click()
    until = time.monotonic() + 30
    while not window.songs.measured and time.monotonic() < until:
        window.songs.read()
    player.wait(12)                                             # the loud place is over, and what follows it is one section
    soft = abs(sound[-1])
    window.night.setCurrentText("On")
    begins = len(sound)
    state = player.wait(4)
    heard = [abs(value) for value in sound[begins:]]
    assert state["sound"]["night"] and heard[-1] > 1.5 * soft
    assert heard[2 * rate:] == [heard[-1]] * (len(heard) - 2 * rate)            # it has one level
    assert max(heard) == heard[-1] and max(abs(b / a - 1.0) for a, b in zip(heard, heard[1:])) < 0.01
    window.night.setCurrentText("Off")
    state = player.wait(2)
    assert not state["sound"]["night"] and abs(abs(sound[-1]) / soft - 1.0) < 1e-3
    assert not [result for result in state["results"] if result["kind"] == "refused"]


@needs_module
def test_voice_boost_is_off_and_goes_by_what_measuring_the_song_has_found(player, tmp_path):
    window, sound, rate = player.window, player.engine.sound, smp_player.MEMORY_RATE
    assert [window.voice.itemText(i) for i in range(window.voice.count())] == list(smp_player.VOICES)
    assert window.voice.currentText() == "Off" and not player.wait(0.1)["sound"]["voice"]
    file, turns = tmp_path / "voice.wav", rate // 160
    turn = [round(1500 * sum(math.sin(math.tau * i * k / 160) / k for k in range(1, 9))) for i in range(160)]
    with wave.open(str(file), "wb") as song:
        song.setnchannels(1)
        song.setsampwidth(2)
        song.setframerate(rate)
        song.writeframes(array.array("h", turn * (12 * turns)).tobytes())
    window.open([file])
    window.play_button.click()
    until = time.monotonic() + 30
    while not window.songs.measured and time.monotonic() < until:
        window.songs.read()
    player.wait(3)
    power = lambda: sum(value * value for value in sound[-rate:])
    before = power()
    window.voice.setCurrentText("On")
    state = player.wait(3)
    assert state["sound"]["voice"] and 1.8 < power() / before < 4.5
    window.voice.setCurrentText("Off")
    state = player.wait(3)
    assert not state["sound"]["voice"] and abs(power() / before - 1.0) < 1e-3
    assert not [result for result in state["results"] if result["kind"] == "refused"]


@needs_module
def test_the_pcs_effects_can_be_skipped_only_where_the_device_offers_it(player, tmp_path):
    window, engine, skip = player.window, player.engine, player.window.skip
    assert [skip.itemText(i) for i in range(skip.count())] == list(smp_player.SKIPS) and skip.currentText() == "Off"
    engine.device = {"id": "", "all": []}
    player.wait(0.1)
    assert not skip.isEnabled() and skip.toolTip()                  # no device at all
    everything = [("a", "Headphones", True), ("b", "Loudspeakers", False)]
    engine.device = {"id": "a", "all": everything}
    player.wait(0.1)
    assert skip.isEnabled() and not skip.toolTip() and not engine.routes    # nobody has asked for anything yet
    skip.setCurrentText("On")
    assert engine.routes == [{"raw": True}]
    engine.device["raw"] = True
    player.wait(0.1)
    assert skip.isEnabled() and not window.notes.text()

    engine.device.update(raw=False, effects="It refused.")          # it plays on, and the listener is told
    player.wait(0.1)
    assert skip.isEnabled() and "It refused." in window.notes.text()
    skip.setCurrentText("Off")
    engine.device["effects"] = ""
    player.wait(0.1)
    assert engine.routes[1:] == [{"raw": False}] and not window.notes.text()

    engine.device.update(id="b", effects="Not with this one.")
    player.wait(0.1)
    assert not skip.isEnabled() and skip.toolTip() == "Not with this one." and not window.notes.text()


@needs_module
def test_songs_follow_each_other_as_the_list_says(player, tmp_path):
    """Two steady values. Without a gap nobody hears the join; a fade ends in silence; over each other they are stronger than one."""
    window, sound = player.window, player.engine.sound
    assert [window.join.itemText(i) for i in range(window.join.count())] == list(smp_player.JOINS)
    assert window.join.currentText() == "Gapless"
    # So soft that they have no loudness, and both stay as they are.
    files = [_wav(tmp_path / f"{i}.wav", 12, 32, smp_player.MEMORY_RATE) for i in range(2)]
    second, found = smp_player.MEMORY_RATE * 2, {}
    for name in smp_player.JOINS:
        window.join.setCurrentText(name)
        window.open(files)
        window.play_button.click()
        begins = len(sound)
        state = player.wait(30)
        assert _ended(state)[-2:] == [state["track"] - 1, state["track"]] and state["phase"] == "ended", name
        assert not [result for result in state["results"] if result["kind"] == "refused"], name
        heard = [abs(value) for value in sound[begins:]]
        own = heard[5 * second]                                  # there every song is alone
        long = sum(value > own / 1000 for value in heard) / second
        around = heard[second:round((long - 1) * second)]        # without the first and the last second of all
        found[name] = min(around) / own, max(around) / own, long
    assert found["Gapless"] == pytest.approx((1, 1, 24), abs=0.01)
    assert found["Fade 3 s"] == pytest.approx((0, 1, 24), abs=0.01)
    assert found["Crossfade 5 s"] == pytest.approx((1, math.sqrt(2), 19), abs=0.02)


@needs_module
def test_it_says_what_the_core_read_and_what_is_wrong_with_a_file(player, tmp_path):
    spec = importlib.util.spec_from_file_location("audio_core_check", ROOT / "native/audio/check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    damaged, broken = tmp_path / "damaged.flac", tmp_path / "broken.mp3"
    damaged.write_bytes(check.damaged_flac())
    broken.write_bytes(b"no music")
    window, gone = player.window, tmp_path / "gone.wav"
    window.open([damaged, broken, gone, _wav(tmp_path / "good.wav", 30)])
    window.play_button.click()
    state = player.wait(2)
    assert state["phase"] == "playing" and "good.wav" in window.name.text()                 # none of them stops the others
    assert all(word in window.facts.text() for word in ("PCM", "44.1", "16 bit", "mono", "0:01", "0:30"))
    lines = window.notes.text().splitlines()
    assert [line.split(": ")[0] for line in lines] == [damaged.name, broken.name, gone.name]
    assert all(len(line.split(": ", 1)[1]) > 10 for line in lines)


@needs_module
def test_a_song_is_shown_as_its_file_calls_it_and_by_the_file_s_name_when_that_says_nothing(player, tmp_path):
    def named(name: str, notes: list[tuple[bytes, str]]) -> Path:
        file, chunks = _wav(tmp_path / name, 1), b"INFO"
        for key, value in notes:
            said = value.encode() + b"\0"
            chunks += key + len(said).to_bytes(4, "little") + said + bytes(len(said) % 2)
        whole = file.read_bytes() + b"LIST" + len(chunks).to_bytes(4, "little") + chunks
        file.write_bytes(whole[:4] + (len(whole) - 8).to_bytes(4, "little") + whole[8:])
        return file

    window = player.window
    files = [named("1.wav", [(b"INAM", "Über allem"), (b"IART", "Eine")]), named("2.wav", [(b"IART", "Nobody")]),
             named("3.wav", [(b"INAM", "Alone")])]
    window.open(files)
    window.play_button.click()
    shown = []
    for _ in files:
        until = time.monotonic() + 30
        while window.songs.state["track"] not in window.songs.said and time.monotonic() < until:
            window.songs.read()
        player.wait(0.5)
        shown.append((window.name.text().split("   (")[0], window.facts.text().split(" · ")[0]))
        player.wait(0.5)
    assert shown == [("Über allem · Eine", "1.wav"), ("2.wav", "PCM"), ("Alone", "3.wav")]


def test_it_says_that_it_waits_for_the_drive_while_it_opens_a_song_and_while_it_plays():
    state = {"phase": "opening", "waiting": False, "format": {"rate": 0}}
    opening = smp_player.facts(state, None)
    assert smp_player.facts(state | {"waiting": True}, None) == f"{opening} · waiting for the drive"
    state |= {"phase": "playing", "format": {"rate": 48000, "channels": 2, "bits": 16, "type": "s16"}, "codec": "PCM", "not_played": "", "track": 1,
              "at": (1, 48000), "frames": 480000, "gain": {"source": "none", "given": 0.0, "limit": ""}}
    playing = smp_player.facts(state, None)
    assert "waiting" not in playing
    assert smp_player.facts(state | {"waiting": True}, None) == f"{playing} · waiting for the drive"
    assert "width" not in playing and "width" in smp_player.facts(state | {"not_played": "width"}, None)


@needs_module
def test_a_song_that_is_played_again_is_known_from_its_first_moment_on_until_its_file_changes(player, tmp_path, monkeypatch):
    window, sent = player.window, []
    send = window.songs.send
    monkeypatch.setattr(window.songs, "send", lambda kind, **wish: (sent.append((kind, wish)), send(kind, **wish))[1])
    file = tmp_path / "again.wav"

    def write(loud: int) -> None:
        with wave.open(str(file), "wb") as song:
            song.setnchannels(1)
            song.setsampwidth(2)
            song.setframerate(48000)
            song.writeframes(array.array("h", (round(loud * math.sin(i * math.tau / 48)) for i in range(96000 + loud))).tobytes())

    def measured() -> dict:
        until = time.monotonic() + 30
        while not window.songs.measured and time.monotonic() < until:
            window.songs.read()
        return next(iter(window.songs.measured.values()))

    write(8000)
    window.open([file])
    first = measured()
    assert [kind for kind, _ in sent if kind == "measured"] and "measured" not in dict(sent)["track"]
    sent.clear()
    window.open([file])
    player.wait(0.5)
    assert dict(sent)["track"]["measured"]["voice"] == first["voice"] and "measured" not in [kind for kind, _ in sent]
    assert not [result for result in window.songs.state["results"] if result["kind"] == "refused"]
    write(4000)
    sent.clear()
    window.open([file])
    assert "measured" not in dict(sent)["track"] and measured()["loudness"] < first["loudness"] - 5


def test_what_the_system_has_no_thread_for_is_asked_again_later_and_the_song_plays_on(monkeypatch, tmp_path):
    now, asked = [100.0], []
    monkeypatch.setattr(smp_player, "time", SimpleNamespace(monotonic=lambda: now[0]))
    found = {"format": {"rate": 48000}, "loudness": -10.0, "peak": 1.0, "mixture": 1.0, "line": b"", "voice": b""}

    class Question:
        said: dict = {}

        def __init__(self, path: str) -> None:
            pass

        def run(self) -> dict:
            asked.append(type(self))
            return self.said

        def stop(self) -> None:
            pass

    class Probe(Question):
        said = {"title": "", "artists": []}

    class Measure(Question):
        said = found

        def run(self) -> dict:
            if super().run() and asked.count(Measure) == 1:
                raise RuntimeError("the system has no thread for it")
            return self.said

    commands: list[str] = []
    state = {"phase": "playing", "track": 1, "results": [], "gaps": [], "format": {"rate": 48000}}
    engine = SimpleNamespace(command=lambda _number, kind, **_wish: commands.append(kind), state=lambda: state)
    songs = smp_player.Songs(engine, SimpleNamespace(Probe=Probe, Measure=Measure))

    def read() -> None:
        """Once all that was asked is answered: the helper is one thread, so what it does now came behind the questions."""
        songs._helper.submit(int).result(30)
        songs.read()

    try:
        songs.open([_wav(tmp_path / "song.wav", 0.1)])
        read()
        assert asked == [Probe, Measure] and songs.said and not songs.measured
        read()                                              # not at every step of the window
        assert asked == [Probe, Measure]
        now[0] += smp_player.AGAIN_SECONDS
        read()
        read()
        assert asked == [Probe, Measure, Measure]           # and only what is not known
        assert songs.measured[1] is found and commands[-1] == "measured"
        now[0] += smp_player.AGAIN_SECONDS
        read()
        assert len(asked) == 3
    finally:
        songs.close()


@needs_module
def test_a_song_that_follows_is_played_at_the_loudness_that_was_measured(player, tmp_path):
    """Two loud tones without a tag. The first one is heard at once and keeps its loudness, the second one's is known in time."""
    window, sound = player.window, player.engine.sound
    songs = [tmp_path / name for name in ("first.wav", "second.wav")]
    tone = array.array("h", (round(20000 * math.sin(i * math.tau / 48)) for i in range(3 * 48000))).tobytes()
    for file in songs:
        with wave.open(str(file), "wb") as song:
            song.setnchannels(1)
            song.setsampwidth(2)
            song.setframerate(48000)
            song.writeframes(tone)
    window.open(songs)
    window.play_button.click()
    player.wait(1.0)
    until = time.monotonic() + 30
    while len(window.songs.measured) < 2 and time.monotonic() < until:
        window.songs.read()
    first = player.wait(1.0)
    before = max(map(abs, sound[-4800:]))
    assert first["track"] == 1 and "LUFS" in window.facts.text()
    second = player.wait(2.0)
    assert second["track"] == 2 and second["gain"]["source"] == "measured" and "Measured" in window.facts.text()
    loudness = window.songs.measured[2]["loudness"]
    assert second["gain"]["given"] == pytest.approx(-18 - loudness) and second["gain"]["given"] < -5
    assert 20 * math.log10(max(map(abs, sound[-4800:])) / before) == pytest.approx(
        second["gain"]["given"] - first["gain"]["given"], abs=0.05)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' desktops")
def test_with_a_device_it_does_not_even_load_where_nobody_sits(monkeypatch):
    """The tests' desktop is not the user's. Control: with the memory it goes on to load its module."""
    asked = []

    def load(*_args, name):
        asked.append(name)
        raise loader.AudioCoreUnavailable("not in this test")

    monkeypatch.setattr(loader, "load", load)
    monkeypatch.setattr(sys, "argv", ["smp_player.py"])
    with pytest.raises(SystemExit):
        smp_player.main()
    assert asked == [] and gate.SMP_FLAG not in sys.argv
    monkeypatch.setattr(sys, "argv", ["smp_player.py", "--memory"])
    assert smp_player.main() == 1 and asked == [loader.LISTENER_NAME]


@needs_module
def test_a_switched_off_buttons_words_stand_apart_from_a_live_ones_in_every_shipped_theme(player, qt_app):
    from tests._tool_words import words_apart

    window = player.window
    window.play_button.setEnabled(False)
    live = next(button for button in window.findChildren(QPushButton) if button is not window.play_button)
    words_apart(window, live, window.play_button, "bucket.closed.surface")
