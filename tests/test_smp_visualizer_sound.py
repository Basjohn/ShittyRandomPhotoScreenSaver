"""The Visualizers hear the music player's own sound out of its ring (``smp/audio/visualizer_sound.py``): what is heard now,
at the level and rate the modes are tuned to, block by block, and silence when the player stands or is gone. Then the way
there: the ring's name in the play messages, a change from the system's sound and back in a running session, and a real
engine worker process that hears the real engine play into memory. No device is opened and nothing sounds. Every promise
has a control that breaks it."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from core import smp as gate
from smp.audio import loader, ring_layout as layout, visualizer_sound
from tests.test_smp_ring import SECOND, Host
from tests.test_visualizer_engine_worker_device import (
    _closed, _device_session, _no_worker_failure, _Outputs, _publishing, _until, _wait_steps,
)
from utils.audio_capture import AudioCaptureConfig, mixed_to_mono

RATE = visualizer_sound.RATE
STEP = SECOND // 90
INSTALLED = Path(__file__).resolve().parents[1] / loader.FOLDERS[loader.MODULE_NAME]
needs_module = pytest.mark.skipif(not INSTALLED.is_dir(), reason="this checkout has no audio core (release/audio_module)")


@pytest.fixture(autouse=True)
def _the_gate_is_open_and_no_device_is(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture",
                        lambda _config=None: pytest.fail("a test opened an audio device"))


class _Tones(Host):
    """A writer whose frames are tones: at any rate the same sound at the same moment, on both sides."""

    TONES = ((0.2, 97.0), (0.15, 997.0), (0.1, 6007.0), (0.05, 14983.0))
    beyond = 0.0                                          # a loud one that no 48 kHz stream could carry

    def sound(self, at: np.ndarray) -> np.ndarray:
        mono = sum(level * np.sin(2 * np.pi * pitch * at) for level, pitch in self.TONES)
        return mono + self.beyond * np.sin(2 * np.pi * 31013.0 * at)

    def value(self, first: int, count: int) -> np.ndarray:
        return np.repeat(self.sound(np.arange(first, first + count) / self.lane["rate"])[:, None], self.channels, 1).astype(np.float32)


class _Ear:
    """A source at a writer's ring, on a clock of the test's own, and the blocks it handed over."""

    def __init__(self, monkeypatch, host: Host, size: int = 512, *, start: bool = True) -> None:
        self.now, self.host, self.blocks = 100 * SECOND, host, []
        monkeypatch.setattr(visualizer_sound, "time", SimpleNamespace(perf_counter_ns=lambda: self.now))
        self.source = visualizer_sound.player_sound(host.name).open(AudioCaptureConfig(block_size=size))
        self.begin = self.now
        if start:
            assert self.source.start(self.blocks.append)

    def place(self, now: int) -> int:
        return (now - self.begin) * self.host.lane["rate"] // SECOND + 20000

    def step(self, passed: int = STEP, **says) -> list[np.ndarray]:
        self.now += passed
        self.host.tell(**{"frame": self.place(self.now), "heard": self.now, **says})
        had = len(self.blocks)
        self.source.pull()
        return self.blocks[had:]


@pytest.fixture
def listening(monkeypatch):
    made = []

    def make(kind=Host, size: int = 512, blocks: int = 400, beyond: float = 0.0, **kwargs) -> _Ear:
        host = kind(**kwargs)
        made.append(host)
        host.beyond = beyond
        host.write(0, blocks)
        ear = _Ear(monkeypatch, host, size)
        made.append(ear.source)
        return ear

    yield make
    for one in reversed(made):
        (one.close if isinstance(one, Host) else one.stop)()


# ------------------------------------------------------------------------------------------------------- the sound


@pytest.mark.parametrize("size", (0, 128, 256, 512))
@pytest.mark.parametrize("channels", (1, 2, 6))
def test_every_frame_that_is_heard_comes_once_in_the_modes_own_blocks(listening, size, channels):
    ear = listening(size=size, channels=channels)
    wanted = size or 480                                                # Auto: a device's usual 10 ms
    for passed in (STEP, STEP, STEP // 7, 3 * STEP, STEP, 5 * STEP, *(STEP,) * 20):
        for block in ear.step(passed):
            assert block.shape == (wanted,) and block.dtype == np.float32
    assert ear.source._negotiated_block_size == wanted
    host, sound = ear.host, np.concatenate(ear.blocks)
    # Channel c of frame f holds a number of its own, so the first one says which frame it is.
    if channels <= 2:
        first = round((float(sound[0]) / visualizer_sound.LEVEL - (channels + 1) / 2) / channels)
        assert first % wanted == 0                                      # the blocks begin where the stream's own do
        assert np.array_equal(sound, mixed_to_mono(np, host.value(first, len(sound))) * np.float32(visualizer_sound.LEVEL))
    else:                                                               # of more channels it hears what it always heard
        block, places = ear.blocks[0], np.arange(0, 60000, wanted)
        assert any(np.array_equal(block, mixed_to_mono(np, host.value(first, wanted)) * np.float32(visualizer_sound.LEVEL)) for first in places)


def _from_the_ear(ear: _Ear) -> list[float]:
    """After every step, how much later than now the newest frame is heard that was handed over, in seconds."""
    found = []
    for _ in range(90):
        blocks = ear.step()
        if blocks:
            last = round(float(blocks[-1][-1]) / visualizer_sound.LEVEL / 2 - 0.75)
            found.append((last + 1 - ear.place(ear.now)) / RATE)
    return found


@pytest.mark.parametrize("size", (0, 128, 256, 512))
def test_what_is_analysed_is_what_is_heard(listening, monkeypatch, size):
    away = _from_the_ear(listening(size=size))
    assert len(away) > 60 and max(abs(seconds) for seconds in away) < 0.006
    # Control: another lead is another moment, by just as much.
    monkeypatch.setattr(visualizer_sound, "LEAD_S", 0.025)
    later = _from_the_ear(listening(size=size))
    assert max(later) > 0.010 and np.mean(later) - np.mean(away) == pytest.approx(0.020, abs=0.001)


@pytest.mark.parametrize("rate", (44100, 48000, 88200, 96000, 192000))
def test_at_every_rate_the_analysis_gets_the_same_sound(listening, monkeypatch, rate):
    """The same tones at the same moments, as a 48 kHz stream has them. What only a higher rate can carry is gone and does not
    come back as another tone. Control: frames of another rate that are taken as they are."""
    def error(ear: _Ear) -> float:
        host, size = ear.host, 512
        for _ in range(30):
            ear.step()
        first = ear.source._next - len(ear.blocks)
        at = (first * size + np.arange(len(ear.blocks) * size)) / RATE
        clean = host.sound(at) - host.beyond * np.sin(2 * np.pi * 31013.0 * at)
        return float(np.abs(np.concatenate(ear.blocks) - clean * visualizer_sound.LEVEL).max())

    kwargs = dict(kind=_Tones, blocks=2000 * rate // 192000, rate=rate, beyond=0.2 if rate > 70000 else 0.0)
    assert error(listening(**kwargs)) < 2e-4
    if rate != RATE:
        ring = SimpleNamespace(rate=rate, reach=0, frames=lambda place: place, begin=lambda frame: frame,
                               block=lambda sound, origin, frame, count: sound[frame - origin:frame - origin + count, 0] * 0.8)
        monkeypatch.setattr(visualizer_sound, "ToAnalysis", lambda *_rates: ring)
        assert error(listening(**kwargs)) > 0.05


# ----------------------------------------------------------------------------------------------- silence and changes


@pytest.mark.parametrize("what", ("stands", "nobody renews it", "nobody writes any more"))
def test_a_player_that_stands_or_is_gone_is_silence_that_goes_on(listening, what):
    ear = listening()
    for _ in range(20):
        ear.step()
    assert all(block.any() for block in ear.blocks)
    kept, handed, stood = dict(ear.host.now), ear.source._next * 512, ear.now
    says = {"stands": {"pace": 0.0, "frame": kept["frame"]}, "nobody writes any more": {"open": 0}}.get(what, {})
    quiet = []
    for _ in range(180):
        if what == "nobody renews it":
            says = {"frame": kept["frame"], "heard": kept["heard"], "renewed": kept["heard"]}
        quiet += ear.step(**says)
    sounding = [block for block in quiet if block.any()]
    # A killed player is heard to its end as far as it had said, for a quarter of a second; whoever stands, not at all.
    assert len(sounding) * 512 / RATE <= (layout.DEAD_AFTER / 1e9 + 0.02 if what == "nobody renews it" else 0.0)
    silent = quiet[len(sounding):]
    assert not any(block.any() for block in silent)
    assert (len(silent) + len(sounding)) * 512 / RATE == pytest.approx(2.0, abs=0.03)     # as long as it lasts, and no longer
    if what == "stands":                                                # and it goes on where it stood, with no frame twice
        ear.begin += ear.now - stood
        again = np.concatenate([block for _ in range(9) for block in ear.step(pace=float(RATE))])
        assert np.array_equal(again, mixed_to_mono(np, ear.host.value(handed, len(again))) * np.float32(visualizer_sound.LEVEL))
        assert len(again) / RATE == pytest.approx(0.1, abs=0.02)


def test_after_a_break_nobody_hears_what_is_long_over(listening):
    ear = listening()
    ear.step()
    late = ear.step(2 * SECOND)
    assert 0.08 <= sum(map(len, late)) / RATE <= visualizer_sound.BACKLOG_S
    assert round(float(late[-1][-1]) / visualizer_sound.LEVEL / 2 - 0.75) == pytest.approx(ear.place(ear.now), abs=600)


def test_another_stream_begins_from_its_own_begin(listening):
    ear = listening(_Tones, blocks=400)
    for _ in range(10):
        ear.step()
    host = ear.host
    host.lane.update(rate=96000)
    host.write(0, 400)
    ear.begin = ear.now
    fresh = [block for _ in range(20) for block in ear.step(epoch=2, pace=96000.0)]
    first = ear.source._next - len(fresh)
    at = (first * 512 + np.arange(len(fresh) * 512)) / RATE
    assert len(fresh) > 15 and np.abs(np.concatenate(fresh) - host.sound(at) * visualizer_sound.LEVEL).max() < 2e-4


def test_a_ring_that_is_not_there_does_not_open(monkeypatch):
    source = visualizer_sound.player_sound("srpss_audio_" + "0" * 32).open(AudioCaptureConfig())
    assert not source.start(lambda _block: None) and not source.is_running()
    source.pull()                                                       # and nobody who asks it is hurt
    source.stop()
    assert not source.restart()


def test_a_look_that_fails_never_reaches_the_engines_step(listening, monkeypatch, caplog):
    ear = listening()
    ear.step()
    heard = ear.source._reader.heard
    monkeypatch.setattr(ear.source._reader, "heard", lambda *_args, **_kwargs: 1 / 0)
    assert ear.step() == [] and "ZeroDivisionError" in caplog.text
    monkeypatch.setattr(ear.source._reader, "heard", heard)
    assert ear.step(3 * STEP)


def test_the_same_ring_is_the_same_source():
    one = visualizer_sound.player_sound("srpss_audio_a")
    assert one == visualizer_sound.player_sound("srpss_audio_a") != visualizer_sound.player_sound("srpss_audio_b")
    assert not one.delivers                                             # its silence is no dead device


# ---------------------------------------------------------------------------------------------- a running session


class _Playing(_Tones):
    """A writer that plays by the computer's clock for a few seconds without anybody's help."""

    def __init__(self) -> None:
        super().__init__()
        self.write(0, 1900)
        self.play()

    def play(self, **says) -> None:
        now = time.perf_counter_ns()
        self.tell(**{"frame": 20000, "heard": now, "renewed": now + 60 * SECOND, "pace": float(RATE), **says})


@pytest.fixture
def session(qt_app, monkeypatch):
    outputs = _Outputs()
    made = _device_session(monkeypatch, outputs, watch=True)
    yield SimpleNamespace(session=made[0], ended=made[3], devices=made[4], outputs=outputs)
    _closed(*made[:3])


def _bars(session) -> float:
    return max(session._engine.get_smoothed_bars())


@pytest.mark.qt
def test_a_running_visualizer_goes_over_to_the_player_and_back(session, monkeypatch):
    """One step each way, in the same activation; a player that stands is never opened again, and the system's device is not
    open while the player is heard."""
    here, outputs, host = session.session, session.outputs, _Playing()
    engine = here._engine
    try:
        here.start(True)
        assert _until(lambda: outputs.opened == ["A"]) and _publishing(here) and _until(lambda: _bars(here) > 0.1)
        identity = here.identity
        here.set_playing(True, host.name)
        assert _until(lambda: not session.devices[0].is_running() and engine.is_capture_running())
        assert _publishing(here) and _until(lambda: _bars(here) > 0.1)
        assert isinstance(engine._audio_worker._backend, visualizer_sound.PlayerSound)
        here.set_playing(True, host.name)                               # said again, it is no change
        assert engine._audio_worker.sound_serial == 1
        host.play(pace=0.0)
        assert _until(lambda: _bars(here) < 0.01)
        _wait_steps(here, 120)                                          # four times what a silent device is given
        assert _publishing(here) and here.capture_reopens == 0
        host.play()
        assert _until(lambda: _bars(here) > 0.1)
        here.set_playing(True)
        assert _until(lambda: outputs.opened == ["A", "A"]) and _publishing(here) and _until(lambda: _bars(here) > 0.1)
        assert here.identity == identity and not here.capture_failed
        _no_worker_failure(here, session.ended)
    finally:
        host.close()


@pytest.mark.qt
def test_a_ring_that_is_gone_is_told_and_the_system_is_heard_again(session):
    here, outputs = session.session, session.outputs
    here.start(True)
    assert _until(lambda: outputs.opened == ["A"]) and _publishing(here)
    here.set_playing(True, "srpss_audio_" + "0" * 32)
    assert _until(lambda: here.capture_failed) and not session.devices[0].is_running()
    _wait_steps(here, 60)
    _no_worker_failure(here, session.ended)
    here.set_playing(True)
    assert _until(lambda: outputs.opened == ["A", "A"]) and _publishing(here) and _until(lambda: not here.capture_failed)


@pytest.mark.qt
def test_with_the_gate_shut_a_session_refuses_the_ring_and_hears_what_it_heard(session, monkeypatch):
    here, outputs = session.session, session.outputs
    here.start(True)
    assert _until(lambda: outputs.opened == ["A"])
    monkeypatch.setattr(sys, "argv", ["main.py"])
    with pytest.raises(RuntimeError, match=gate.SMP_FLAG):
        here.set_playing(True, "srpss_audio_" + "0" * 32)
    assert here._controller.ring is None and _publishing(here) and outputs.opened == ["A"]


# ------------------------------------------------------------------------------------------- the way of its name


@pytest.mark.qt
def test_the_owner_tells_every_session_whose_sound_it_is(qt_app, monkeypatch):
    """The name goes as plain data in the play messages, to the session that runs, to the one that takes a lost one's place, and
    to the engine in this process when the worker is given up. Without the player the messages are what they always were."""
    from core.process.types import MessageType
    from tests.test_visualizer_owner_engine_worker import _InProcessSupervisor, _pump
    from tools.visualizer_replay import owner_worker_gate
    from widgets.spotify_visualizer import engine_worker_link
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", lambda _config=None: None)
    engine_worker_link.reset_run_state_for_testing()
    supervisor, host = _InProcessSupervisor(), _Playing()
    rig = owner_worker_gate.OwnerRig("bubble", worker=True, supervisor=supervisor, cadence="thread")
    edges = (MessageType.VIS_START, MessageType.VIS_SET_PLAYING)

    def said() -> list:
        return [payload for kind, payload in supervisor.sent if kind in edges]

    try:
        owner = rig.build()
        assert isinstance(owner, QuickDisplayVisualizerOwner)
        owner.set_playing(False)
        owner.set_playing(True)
        _pump(rig, 0.1)
        assert said() == [{"playing": True}, {"playing": False}, {"playing": True}]
        owner.hear(host.name)
        owner.hear(host.name)
        assert said()[3:] == [{"playing": True, "ring": host.name}]
        first = supervisor.worker._session
        assert _until(lambda: isinstance(first._engine._audio_worker._backend, visualizer_sound.PlayerSound))
        owner._on_engine_worker_failed("the test's own word")
        assert _until(lambda: _pump(rig, 0.02) or supervisor.worker._session not in (None, first) and len(said()) == 5)
        assert supervisor.sent[-1][0] in (*edges, MessageType.VIS_SET_VIEW) and said()[4] == {"playing": True, "ring": host.name}
        owner._fall_back_in_process("the test's own word again")
        engine = owner.controller.engine
        assert _until(lambda: isinstance(engine._audio_worker._backend, visualizer_sound.PlayerSound))
        owner.hear(None)
        assert owner.controller.ring is None and engine._audio_worker._sound_source.delivers
    finally:
        rig.close()
        supervisor.close()
        host.close()
        engine_worker_link.reset_run_state_for_testing()


def test_a_recording_is_never_exchanged_for_the_player():
    from core.visualizer_engine.engine_worker import EngineSession

    session = SimpleNamespace(_device=False, _controller=SimpleNamespace(ring=None))
    with pytest.raises(ValueError, match="nothing else"):
        EngineSession._hear(session, "srpss_audio_a")
    assert EngineSession._hear(session, None) is False


# -------------------------------------------------------------------------------------------- the real thing, in memory


@pytest.fixture(scope="module")
def song(tmp_path_factory):
    """Six seconds of the shipped clip, as a file for the player."""
    from tools.visualizer_replay import live_engine_gate, player_sound_gate

    pcm, rate = live_engine_gate.paced_pcm(6.0)
    assert rate == RATE
    pcm = np.asarray(pcm, dtype=np.float32)
    return SimpleNamespace(pcm=pcm, folder=tmp_path_factory.mktemp("player"), gate=player_sound_gate)


@needs_module
@pytest.mark.parametrize("rate", (44100, 48000, 96000))
def test_the_player_and_the_recording_give_every_mode_the_same(song, qt_app, monkeypatch, rate):
    """The real engine plays the shipped clip into memory. At 48 kHz every mode reads the very same numbers, at the others far
    less apart than the same recording heard half a block later. Control: a ring without its constant level."""
    modes = ("spectrum", "extruded_bubble", "waveform_ribbon")
    found = song.gate.both_ways(song.pcm, rate, modes, 5.0, song.folder)
    assert song.gate.problems(found) == []
    assert all(row["ring"]["onsets"]["all"] > 5 for row in found["modes"].values())
    if rate == RATE:
        assert all(look["same"] for look in found["looks"].values())
        heard = visualizer_sound.player_sound
        monkeypatch.setattr(song.gate.visualizer_sound, "player_sound", lambda name: _Loud(heard(name)))
        assert song.gate.problems(song.gate.both_ways(song.pcm, rate, modes[:1], 5.0, song.folder))


@needs_module
def test_a_song_of_any_known_loudness_gives_every_mode_the_same(song, qt_app):
    """The same clip as a loud master, and as one that is just right. At -18 LUFS the modes read the very same numbers as when
    nobody knows anything. Control: the loud one, of which nobody has told the player."""
    modes = ("spectrum", "extruded_bubble", "waveform_ribbon")
    right = song.gate.both_ways(song.pcm, RATE, modes, 5.0, song.folder, song.gate.RING_LUFS)
    assert song.gate.problems(right) == [] and all(look["same"] for look in right["looks"].values())
    loud = song.gate.both_ways(song.pcm, RATE, modes, 5.0, song.folder, -8.5)
    assert song.gate.problems(loud) == [] and all(look["most apart"] < 1e-6 for look in loud["looks"].values())
    assert song.gate.problems(song.gate.both_ways(song.pcm, RATE, modes[:1], 5.0, song.folder, -8.5, told=False))


class _Loud:
    """A source whose blocks come without the constant."""

    def __init__(self, source) -> None:
        self._source = source

    def open(self, config):
        backend = self._source.open(config)
        start = backend.start
        backend.start = lambda callback: start(lambda block: callback(block / np.float32(visualizer_sound.LEVEL)))
        return backend


@needs_module
def test_a_real_worker_process_shows_what_the_player_plays(song, qt_app):
    """Two processes and a name between them: bars while it plays, none while it stands, and bars again."""
    file = song.gate.write_song(song.folder / "worker.wav", np.tile(song.pcm, 4), RATE)
    found = song.gate.in_a_worker(file, RATE, "spectrum", seconds=2.0)
    assert np.median(found["playing"]) > 0.05 and np.median(found["again"]) > 0.05
    assert len(found["standing"]) > 20 and max(found["standing"]) < 0.01
    report = found["report"]
    assert report["cadence"]["step_failures"] == 0 and report["engine"]["capture_reopens"] == 0
