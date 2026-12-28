"""The app's own two sounds (``core/audio/app_sounds.py``) and who may have them (``core/audio/admission.py``). Everything is
heard in memory: the module that these tests load has no way to a device without a consent, and nobody admits them."""
from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer

from core import smp as gate
from core.audio import admission, app_sounds as module
from core.audio.app_sounds import AppSounds
from core.audio.sound_paths import (
    DEFAULT_NOTIFICATION_SOUND_RELATIVE, default_jedi_mode_sound_path, resolve_notification_sound_path,
)
from smp.audio import loader

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = ROOT / loader.FOLDERS[loader.MODULE_NAME]
needs_module = pytest.mark.skipif(not INSTALLED.is_dir(), reason=f"this checkout has no {loader.FOLDERS[loader.MODULE_NAME]}")
RATE = 48000


class _Engine:
    """The core's engine in memory, with the volume the app's own begins at. It keeps what it was told, and may be stuck."""

    def __init__(self, engine, level: float | None) -> None:
        self._engine = engine
        self.level, self.told, self.closed = level, [], False
        self.deaf = False               # its file does not answer
        self.without_a_device = False
        self.holds = None               # an event: its close() waits for it
        self.closing = False
        self.opens = True               # its device does, as soon as it is told to play

    def command(self, number: int, kind: str, **wish) -> None:
        self.told.append((kind, wish))
        if not self.deaf:
            self._engine.command(number, kind, **wish)

    def state(self) -> dict:
        state = self._engine.state()
        if self.without_a_device and any(kind == "play" for kind, _wish in self.told):
            state["results"] = [{"of": 1, "kind": "output_failed", "fault": "device", "reason": "There is no sound device."}]
        return {**state, "open": self.opens and state["phase"] == "playing"}

    def heard(self, seconds: float) -> np.ndarray:
        return np.frombuffer(self._engine.advance(round(RATE * seconds)), np.float32).reshape(-1, 2)

    def close(self) -> None:
        self.closing = True
        if self.holds is not None:
            assert self.holds.wait(20)
        self.closed = True
        self._engine.close()

    def __getattr__(self, name):
        return getattr(self._engine, name)


class _Sounds(AppSounds):
    """The owner, with every engine it has made in ``engines``."""

    def __init__(self, core) -> None:
        self.engines: list[_Engine] = []
        self.next: dict = {}            # what is wrong with the engines made from now on
        self._core = core
        super().__init__(self._in_memory)

    def _in_memory(self, level: float | None) -> _Engine:
        made = _Engine(self._core.Engine(rate=RATE), level)
        for name, value in self.next.items():
            setattr(made, name, value)
        self.engines.append(made)
        return made


def _until(done, seconds: float = 10.0) -> None:
    loop, watch, end = QEventLoop(), QTimer(), QTimer()
    watch.timeout.connect(lambda: done() and loop.quit())
    end.setSingleShot(True)
    end.timeout.connect(loop.quit)
    watch.start(2)
    end.start(round(seconds * 1000))
    loop.exec()
    watch.stop()
    end.stop()
    assert done(), "it did not happen in time"


def _plays(engine: _Engine) -> bool:
    return any(kind == "play" for kind, _wish in engine.told)


@pytest.fixture
def sounds(qt_app, monkeypatch):
    if not INSTALLED.is_dir():
        pytest.skip(f"this checkout has no {loader.FOLDERS[loader.MODULE_NAME]}")
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    made = _Sounds(loader.load().module)
    yield made
    for engine in made.engines:
        if engine.holds is not None:
            engine.holds.set()
    made.end()


@pytest.fixture
def no_music(tmp_path) -> str:
    """A file of a kind that the core knows and does not play."""
    path = tmp_path / "mail.wma"
    path.write_bytes(bytes([0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11]) + bytes(4000))
    return str(path)


def _as_it_is(sounds: _Sounds, path: str, seconds: float) -> tuple[np.ndarray, int]:
    """The file itself through the same engine, and how many channels it has."""
    engine = sounds._core.Engine(rate=RATE)
    engine.command(1, "track", track=1, path=path)
    _until(lambda: engine.state()["phase"] == "paused")
    channels = engine.state()["format"]["channels"]
    engine.command(2, "play")
    sound = np.frombuffer(engine.advance(round(RATE * seconds)), np.float32).reshape(-1, 2).copy()
    engine.close()
    return sound, channels


def _mail_sound_path() -> Path:
    return resolve_notification_sound_path(DEFAULT_NOTIFICATION_SOUND_RELATIVE)


@pytest.mark.parametrize("ask, path, level", [
    (lambda sounds: sounds.mail("", 37), _mail_sound_path, 0.37),
    (lambda sounds: sounds.mail("resources/tutuogg.ogg", 100), _mail_sound_path, 1.0),
    (lambda sounds: sounds.jedi(), default_jedi_mode_sound_path, 0.70),
])
def test_a_sound_is_heard_from_its_first_frame_to_its_last_as_loud_as_it_was_asked_for(sounds, ask, path, level):
    file, channels = _as_it_is(sounds, str(Path(path()).resolve()), 4)
    assert np.abs(file).max() > 0.05 and np.abs(file[-RATE // 10:]).max() < 1e-3, "a sound of less than four seconds"
    ask(sounds)
    engine, = sounds.engines
    _until(lambda: _plays(engine))
    heard = engine.heard(4)
    # One channel comes out of two loudspeakers: together they are as loud as a file with the same sound in both would be.
    expected = file * level * (0.5 ** 0.5 if channels == 1 else 1.0)
    assert np.abs(heard - expected).max() < 10 ** (-90 / 20)
    _until(lambda: engine.closed)


def test_nothing_is_told_to_play_before_the_file_has_been_read(sounds):
    sounds.mail("", 50)
    engine, = sounds.engines
    _until(lambda: _plays(engine))
    kinds = [kind for kind, _wish in engine.told]
    assert kinds == ["track", "volume", "play"], "the volume is there before the sound"


def test_two_jedi_sounds_at_once_and_a_third_is_dropped_never_queued(sounds):
    for _ in range(5):
        sounds.jedi()
    first, second = sounds.engines
    _until(lambda: _plays(first) and _plays(second))
    first.heard(4)
    _until(lambda: first.closed)
    assert len(sounds.engines) == 2 and not second.closed
    sounds.jedi()
    assert len(sounds.engines) == 3


def test_a_mail_begins_the_sound_anew_and_jedi_mode_is_heard_beside_it(sounds):
    sounds.jedi()
    sounds.mail("", 50)
    jedi, first = sounds.engines
    _until(lambda: _plays(first) and _plays(jedi))
    first.heard(0.05)
    sounds.mail("", 50)
    second = sounds.engines[-1]
    _until(lambda: _plays(second))
    assert first.closed and not jedi.closed and not second.closed


def test_a_mail_that_comes_while_the_file_is_still_being_opened_waits_for_that_one(sounds):
    sounds.next = {"deaf": True}
    sounds.mail("", 50)
    sounds.mail("", 50)
    assert len(sounds.engines) == 1


@pytest.mark.parametrize("percent, level", [(-5, 0.0), (250, 1.0)])
def test_a_volume_beyond_the_ends_is_the_end(sounds, percent, level):
    sounds.mail("", percent)
    assert sounds.engines[0].level == level


@pytest.mark.parametrize("missing", [False, True])
def test_a_file_that_cannot_be_played_gives_way_to_the_default_one_and_says_why(sounds, no_music, tmp_path, caplog, missing):
    path = str(tmp_path / "gone.ogg") if missing else no_music
    said: list[str] = []
    with caplog.at_level(logging.WARNING):
        sounds.mail(path, 80, said.append)
        _until(lambda: len(sounds.engines) == 2 and _plays(sounds.engines[1]))
        assert sounds.engines[0].closed and not _plays(sounds.engines[0])
        assert sounds.engines[1].level == 0.8 and np.abs(sounds.engines[1].heard(4)).max() > 0.01
        assert len(said) == 1 and "default sound" in said[0]
        assert missing or "WMA" in said[0]
        sounds.mail(path, 80)
        _until(lambda: len(sounds.engines) == 4 and _plays(sounds.engines[3]))
    assert sum(Path(path).name in record.message for record in caplog.records) == 1, "said once, not with every mail"


def test_a_default_that_cannot_be_played_is_not_tried_again_and_again(sounds, no_music, monkeypatch):
    monkeypatch.setattr(module, "resolve_notification_sound_path", lambda _path: Path(no_music))
    said: list[str] = []
    sounds.mail("", 80, said.append)
    _until(lambda: bool(said))
    assert len(sounds.engines) == 1 and sounds.engines[0].closed and "default" not in said[0]


def test_a_file_is_checked_without_a_sound(sounds, no_music):
    said: list[str] = []
    sounds.check(no_music, said.append)
    _until(lambda: bool(said))
    assert "WMA" in said[0] and len(sounds.engines) == 1, "a check plays no default instead"
    sounds.check(default_jedi_mode_sound_path(), said.append)
    engine = sounds.engines[-1]
    _until(lambda: engine.closed)
    assert len(said) == 1 and engine.level is None and not _plays(engine)


def test_two_sides_that_are_played_as_one_are_as_loud_as_two(sounds):
    """A sound made in one channel is turned down, for it goes to both speakers whole. HE-AAC v2's one channel is not."""
    kept, given = ROOT / "native/audio/tests/apple", []
    for name in ("he_aac_v2.m4a", "he_aac.m4a"):                # the second is in stereo
        sounds.mail(str(kept / name), 80)
        engine = sounds.engines[-1]
        _until(lambda: any(kind == "volume" for kind, _wish in engine.told))
        given.append(next(wish["level"] for kind, wish in engine.told if kind == "volume"))
    assert given[0] == given[1]


def test_a_file_whose_stereo_is_narrower_than_it_was_made_is_taken_and_that_is_said_once(sounds):
    """Apple's encoder has made it: HE-AAC v2. Beside it one of version 1, of which everything is played."""
    said: list[str] = []
    kept = ROOT / "native/audio/tests/apple"
    sounds.check(str(kept / "he_aac_v2.m4a"), said.append)
    _until(lambda: sounds.engines[-1].closed)
    assert said == [module.NARROW]
    sounds.check(str(kept / "he_aac.m4a"), said.append)
    _until(lambda: sounds.engines[-1].closed)
    assert len(said) == 1 and not any(_plays(engine) for engine in sounds.engines)
    sounds.mail(str(kept / "he_aac_v2.m4a"), 80, said.append)
    engine = sounds.engines[-1]
    _until(lambda: _plays(engine))
    heard = engine.heard(3)
    assert np.abs(heard).max(axis=0).min() > 0.05 and (heard[:, 0] != heard[:, 1]).any(), "it is heard in both ears, and in stereo"
    assert len(said) == 1 and len(sounds.engines) == 3, "a mail says nothing of it and plays no other sound"


def test_a_sound_that_is_not_heard_in_time_is_given_up_and_never_comes(sounds, monkeypatch):
    monkeypatch.setattr(module, "JEDI_WITHIN", 60)
    sounds.next = {"deaf": True}
    sounds.jedi()
    sounds.jedi()
    _until(lambda: all(engine.closed for engine in sounds.engines))
    sounds.next = {}
    sounds.jedi()
    _until(lambda: _plays(sounds.engines[-1]))
    assert len(sounds.engines) == 3 and not any(_plays(engine) for engine in sounds.engines[:2])


def test_a_sound_that_is_heard_in_time_is_not_cut_off_by_it(sounds, monkeypatch):
    monkeypatch.setattr(module, "JEDI_WITHIN", 400)
    sounds.jedi()
    engine, = sounds.engines
    _until(lambda: _plays(engine))
    engine.heard(0.02)
    over = threading.Event()
    QTimer.singleShot(600, over.set)
    _until(over.is_set)
    assert not engine.closed


def test_a_device_that_takes_too_long_to_open_is_given_up_too(sounds, monkeypatch):
    """The core says "playing" as soon as it was told to, which is before the device is open."""
    monkeypatch.setattr(module, "MAIL_WITHIN", 400)
    said: list[str] = []
    sounds.next = {"opens": False}
    sounds.mail("", 50, said.append)
    engine, = sounds.engines
    _until(lambda: engine.closed)
    assert _plays(engine) and said == ["The sound device does not answer."]


def test_without_a_device_nothing_is_heard_later_and_no_other_file_is_tried(sounds):
    said: list[str] = []
    sounds.next = {"without_a_device": True}
    sounds.mail(default_jedi_mode_sound_path(), 80, said.append)
    engine, = sounds.engines
    _until(lambda: engine.closed)
    assert _plays(engine) and said == ["There is no sound device."] and len(sounds.engines) == 1


def test_at_the_end_what_is_heard_stops_and_nothing_is_taken_any_more(sounds):
    sounds.jedi()
    sounds.mail("", 50)
    _until(lambda: all(_plays(engine) for engine in sounds.engines))
    sounds.stop()                               # an event loop is over: Settings, that goes on into the saver
    assert all(engine.closed for engine in sounds.engines)
    sounds.jedi()
    _until(lambda: _plays(sounds.engines[-1]))
    sounds.end()                                # the program is over
    sounds.jedi()
    sounds.mail("", 50)
    sounds.check("x", print)
    assert len(sounds.engines) == 3 and all(engine.closed for engine in sounds.engines)


def test_behind_the_last_sound_nothing_is_left(sounds):
    app = QCoreApplication.instance()

    def listening() -> int:
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return sum(child.metaObject().className() in ("QWinEventNotifier", "QSocketNotifier") for child in app.children())

    before = listening()
    sounds.jedi()
    engine, = sounds.engines
    _until(lambda: _plays(engine))
    assert listening() == before + 1, "what hears the engine's event"
    engine.heard(4)
    _until(lambda: engine.closed)
    assert listening() == before and not sounds._sounds


@needs_module
def test_the_proof_of_a_product_plays_both_sounds_and_tells_of_one_that_does_not_play(monkeypatch, no_music):
    """``--app-sound-probe``, here with the module that every test has: they are the same but for the way to a device."""
    from core.audio import core_module, probe

    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    core = loader.load()
    monkeypatch.setattr(core_module, "load", lambda: core)
    report = probe.probe()
    assert report["ok"] and len(report["checks"]) == 3 and set(report["checks"].values()) == {"ok"}, report["checks"]
    monkeypatch.setattr(probe, "JEDI_MODE_SOUND_RELATIVE", no_music)
    report = probe.probe()
    assert not report["ok"] and [name for name, is_ in report["checks"].items() if is_ != "ok"] == [Path(no_music).name]
    assert "FAILED" in report["checks"][Path(no_music).name] and "[]" not in report["checks"][Path(no_music).name], report["checks"]


def test_a_dead_disk_holds_up_no_window_and_gets_no_more_than_a_few_engines(sounds, monkeypatch):
    """One thread of the manager's waits for the disk, however many engines are behind it: feeds and mail need the others."""
    from core.threading.manager import ThreadManager

    opened, before = threading.Event(), ThreadManager.get_app_shared()
    manager = ThreadManager()
    ThreadManager.set_app_shared(manager)
    try:
        monkeypatch.setattr(module, "JEDI_WITHIN", 20)
        sounds.next = {"deaf": True, "holds": opened}
        for _ in range(3):
            sounds.jedi()
            sounds.jedi()
            _until(lambda: not sounds._sounds)
        assert len(sounds.engines) == module.MOST_CLOSING and not any(engine.closed for engine in sounds.engines)
        assert [engine.closing for engine in sounds.engines] == [True, False, False, False]
        assert all(engine.told[-1][0] == "pause" for engine in sounds.engines[1:]), "nothing of them may still be heard"
        opened.set()
        _until(lambda: all(engine.closed for engine in sounds.engines) and not sounds._closes)
        sounds.next = {}
        sounds.jedi()
        _until(lambda: _plays(sounds.engines[-1]))
        assert len(sounds.engines) == module.MOST_CLOSING + 1
        sounds.end()
    finally:
        opened.set()
        manager.shutdown(wait=True)
        ThreadManager.set_app_shared(before)


def test_a_sound_may_be_asked_for_on_any_thread(sounds):
    asked = threading.Thread(target=sounds.jedi)
    asked.start()
    asked.join()
    _until(lambda: bool(sounds.engines) and _plays(sounds.engines[0]))


# ----------------------------------------------------------------------------------------------------------- who may have them

@pytest.mark.parametrize("compiled, desktop, wish, admitted", [
    (True, "Default", None, True),
    (True, "Screen-saver", None, True),         # the real screensaver, where a password is asked for on return
    (True, "Winlogon", None, True),
    (True, "unknown", None, True),
    (True, "session", None, True),              # Linux
    (True, "Default", False, False),            # started by one of our tools
    (True, "SRPSS_Harness_4711", None, False),
    (True, "SRPSS_Tests", None, False),
    (True, "srpss_tests", True, False),         # nobody hears it there, whatever was typed
    (False, "Default", None, False),
    (False, "Default", False, False),
    (False, "Default", True, True),             # a person has typed it
    (False, "SRPSS_Tests", True, False),
])
def test_who_has_the_sounds(compiled, desktop, wish, admitted):
    assert (admission.refusal(compiled=compiled, desktop=desktop, wish=wish) is None) is admitted


def test_a_test_has_none_and_loads_nothing_for_it(qt_app):
    assert admission.refused(), "nobody has admitted this process"
    said: list[str] = []
    real = AppSounds()
    real.mail("", 50, said.append)
    real.jedi()
    assert len(said) == 1 and "no sounds" in said[0]
    from core.audio.core_module import APP_SOUND

    assert APP_SOUND not in sys.modules
    real.end()


def test_it_is_decided_once_and_said_in_the_log(monkeypatch, caplog):
    monkeypatch.setattr(admission, "_refusal", "nobody has asked yet")
    monkeypatch.setattr(admission, "is_compiled_runtime", lambda: True)
    with caplog.at_level(logging.INFO):
        admission.admit("Screen-saver")
        assert admission.refused() is None
        admission.admit("SRPSS_Harness_1")
        assert "SRPSS_Harness_1" in admission.refused()
    said = [record.message for record in caplog.records if "[APP_SOUNDS]" in record.message]
    assert len(said) == 2 and said[0].endswith(" on") and "off: " in said[1]
