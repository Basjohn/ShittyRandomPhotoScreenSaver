"""Where the Visualizers' sound comes from (``SpotifyVisualizerAudioWorker.set_sound_source``), and what a change of it
while they run is: one step on the capture lane, nothing of the old source after it, the floor begun anew once, and no
jump of what is shown. The sources here are stand-ins that open nothing; the music player's own is
``test_smp_visualizer_sound.py``'s. Every promise has a control that breaks it."""
from __future__ import annotations

import numpy as np
import pytest

from tests._visualizer_frozen_settings import frozen_visualizer_settings
from tests.test_p2_audio_capture_lane import _QueuedLane
from utils.audio_capture import AudioCaptureBackend, SoundSource
from widgets.spotify_visualizer import audio_worker
from widgets.spotify_visualizer.audio_worker import SYSTEM_SOUND, SpotifyVisualizerAudioWorker
from widgets.spotify_visualizer.beat_engine import _SpotifyBeatEngine

BLOCK = 512


class _Stand(AudioCaptureBackend):
    """A source's stream: it notes when it opens and closes, and delivers when a test says so."""

    def __init__(self, name: str, log: list, opens: bool = True) -> None:
        self.name, self.log, self.opens = name, log, opens
        self.callback = self.last = None
        self._negotiated_block_size = BLOCK

    def start(self, callback) -> bool:
        self.log.append(f"{self.name} opens")
        if self.opens:
            self.callback = self.last = callback
        return self.opens

    def stop(self) -> None:
        self.log.append(f"{self.name} closes")
        self.callback = None

    def restart(self) -> bool:
        self.log.append(f"{self.name} again")
        return True

    def is_running(self) -> bool:
        return self.callback is not None

    sample_rate = 48000
    channels = 1


class _Lane(_QueuedLane):
    def stop(self, wait: bool = False) -> None:
        """What was admitted still runs, when the test says so."""


class _Rig:
    """One engine as Spectrum configures it. Its capture lane runs when the test says so, its analysis inside ``tick``, and
    its clock is the test's."""

    def __init__(self, clock: list) -> None:
        from widgets.spotify_visualizer.feature_replay import configure_offline_controller
        from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

        self.clock, self.log, self.lane = clock, [], _Lane()
        self.streams: dict[str, _Stand] = {}
        self.engine = _SpotifyBeatEngine(32)
        controller = VisualizerRuntimeController(runtime_generation=0, initial_mode="spectrum",
                                                 engine_factory=lambda _count: self.engine)
        controller.engine = self.engine
        configure_offline_controller(controller, "spectrum", 0, None, frozen_visualizer_settings("spectrum"))
        self.engine._audio_worker.set_capture_lane(self.lane)
        self.engine._capture_lane = self.lane
        self.engine.acquire()
        self.engine._capture_keepalive_deadline = 1.0        # no ramp at the start: the bars are the music's own
        self.engine.set_playback_state(True)
        self.phase, self.beats = 0, True

    def source(self, name: str, *, delivers: bool = True, opens: bool = True) -> SoundSource:
        def open_(_config):
            self.streams[name] = _Stand(name, self.log, opens)
            return self.streams[name]

        return SoundSource(name, open_, delivers)

    def hear(self, name: str, *, now: bool = True, **kwargs) -> None:
        self.engine.set_sound_source(self.source(name, **kwargs))
        if now:
            self.run_lane()

    def run_lane(self) -> None:
        while self.lane.jobs:
            self.lane.run_next()

    def music(self, loud: float) -> np.ndarray:
        at = (np.arange(BLOCK) + self.phase) / 48000
        self.phase += BLOCK
        beat = 1.0 if not self.beats or (self.phase // 12000) % 2 else 0.3
        return (loud * beat * (np.sin(at * 440) + 0.5 * np.sin(at * 5000) + 0.3 * np.sin(at * 30000))).astype(np.float32)

    def step(self, name: str | None, loud: float = 0.3, seconds: float = 1 / 90) -> dict:
        """What the modes read after one step in which that source delivered a block."""
        self.clock[0] += seconds
        if name is not None:
            self.streams[name].last(self.music(loud))
        self.engine.tick()
        return self.shown()

    def shown(self) -> dict:
        engine = self.engine
        return {"bars": tuple(engine.get_smoothed_bars()), "bands": engine.get_pre_agc_energy_bands(),
                "live": engine.get_live_pre_agc_energy_bands(), "bubble": engine.get_bubble_energy_bands(),
                "level": engine.get_musical_level(), "intensity": engine.get_musical_intensity(),
                "commits": engine.get_authoritative_frame_commit_seq()}


@pytest.fixture
def rig(qt_app, monkeypatch):
    from widgets.spotify_visualizer.feature_replay import deterministic_clock

    monkeypatch.setattr(audio_worker, "create_audio_capture", lambda _config: pytest.fail("a test opened an audio device"))
    with deterministic_clock() as clock:
        clock[0] = 100.0
        made = _Rig(clock)
        yield made
        made.engine.force_stop()
        made.run_lane()
        made.engine.deleteLater()


def test_a_change_closes_the_old_source_before_it_opens_the_new_one_in_one_step(rig):
    rig.hear("first")
    rig.step("first")
    assert rig.log == ["first opens"]
    rig.hear("second", now=False)
    assert len(rig.lane.jobs) == 1 and rig.log == ["first opens"]       # admitted, and nobody waited for it
    rig.lane.run_next()
    assert rig.log == ["first opens", "first closes", "second opens"] and not rig.lane.jobs
    assert rig.engine.is_capture_running()
    # Whoever changes his mind twice before the lane gets to it opens only the last one.
    rig.hear("third", now=False)
    rig.hear("fourth", now=False)
    rig.run_lane()
    assert rig.log[3:] == ["second closes", "fourth opens"]
    # The one that is heard already is no change.
    same = rig.engine._audio_worker._sound_source
    rig.engine.set_sound_source(same)
    assert not rig.lane.jobs and len(rig.log) == 5


@pytest.mark.parametrize("fenced", (True, False), ids=("fenced", "control"))
def test_nothing_of_the_old_source_counts_after_the_change(rig, monkeypatch, fenced):
    if not fenced:
        monkeypatch.setattr(_SpotifyBeatEngine, "_admit_sound", lambda *_args: True)
    rig.hear("first")
    before = rig.step("first")
    engine, late = rig.engine, rig.streams["first"].last
    late(rig.music(0.9))                                                # delivered, and not yet consumed
    published = engine.capture_publications()
    rig.hear("second", now=False)
    late(rig.music(0.9))                                                # its driver's last word, before it was closed ...
    rig.run_lane()
    late(rig.music(0.9))                                                # ... and after
    assert engine.capture_publications() == published
    after = rig.step(None)
    assert (after["commits"] == before["commits"]) is fenced
    if fenced:
        assert after == before
        assert rig.step("second")["commits"] == before["commits"] + 1


def test_the_floor_begins_anew_once_and_the_modes_never_see_it_empty(rig, monkeypatch):
    resets, reset = [], SpotifyVisualizerAudioWorker.reset_reactivity_state
    monkeypatch.setattr(SpotifyVisualizerAudioWorker, "reset_reactivity_state", lambda state: (resets.append(state), reset(state))[1])
    rig.hear("first")
    for _ in range(60):
        before = rig.step("first")
    assert not resets                                                   # the first source changes nothing
    engine = rig.engine
    worker, identity = engine._audio_worker, (engine.get_generation_id(), engine.get_activation_id())
    floor, onsets = worker._applied_noise_floor, engine.get_onset_events()
    assert before["intensity"] > 0.0 and max(before["bars"]) > 0.1 and onsets
    rig.hear("second")
    for _ in range(5):                                                  # it is open, and its first block is still to come
        assert rig.step(None) == before
    assert not resets
    first = rig.step("second", loud=0.15)
    assert len(resets) == 1 and resets[0] is not worker                 # in the analysis' own copy
    assert first["commits"] == before["commits"] + 1
    # What the music is stays known: it is the same Visualizer that hears something else.
    assert abs(first["intensity"] - before["intensity"]) < 0.05
    for _ in range(30):
        rig.step("second", loud=0.15)
    assert len(resets) == 1
    assert (engine.get_generation_id(), engine.get_activation_id()) == identity
    assert all(event.serial > onsets[-1].serial for event in engine.get_onset_events())
    # And the floor is the one that this source alone would have had, not one that remembers the other.
    alone = _Rig(rig.clock)
    try:
        alone.hear("second")
        alone.phase = rig.phase - 31 * BLOCK
        for _ in range(31):
            alone.step("second", loud=0.15)
        assert worker._applied_noise_floor == pytest.approx(alone.engine._audio_worker._applied_noise_floor, rel=1e-6) != floor
    finally:
        alone.engine.force_stop()
        alone.run_lane()


@pytest.mark.parametrize("kept", (True, False), ids=("smoothed", "control"))
def test_the_bars_go_over_from_where_they_stand_however_long_the_new_source_took(rig, monkeypatch, kept):
    if not kept:                                                        # the engine without its own part of a change
        monkeypatch.setattr(_SpotifyBeatEngine, "_admit_sound", lambda *_args: True)
    rig.beats = False
    rig.hear("first")
    for _ in range(60):
        before = max(rig.step("first")["bars"])
    rig.hear("second", now=False)
    for _ in range(30):                                                 # a driver that takes its time: they fall, as in silence
        rig.step(None, seconds=0.1)
    rig.run_lane()
    rise = [max(rig.step("second")["bars"]) for _ in range(30)]
    assert (rise[0] < 0.5 * before) is kept
    assert rise[-1] == pytest.approx(before, rel=0.05)


@pytest.mark.parametrize("delivers", (True, False), ids=("a device", "one that is asked"))
def test_only_a_source_that_delivers_by_itself_can_be_dead(rig, delivers):
    rig.hear("one", delivers=delivers)
    rig.step("one")
    engine = rig.engine
    engine.set_playback_state(False)
    rig.clock[0] += 4.0                                                 # a pause, shorter than capture is kept warm
    assert engine._audio_worker.is_capture_stale() is delivers
    engine.wake()                                                       # Media's play edge
    engine.set_playback_state(True)
    rig.run_lane()
    assert rig.log == ["one opens"] + ["one again"] * delivers
    rig.clock[0] += 4.0
    assert engine.restart_stale_capture() is (True if delivers else None)


def test_one_that_is_asked_is_asked_in_the_engines_own_step_and_only_while_music_plays(rig):
    rig.hear("one", delivers=False)
    asked = []
    rig.streams["one"].pull = lambda: asked.append(rig.clock[0]) or rig.streams["one"].last(rig.music(0.3))
    before = rig.shown()["commits"]
    assert rig.step(None)["commits"] == before + 1                      # what it gives is analysed in the same step
    rig.engine.set_playback_state(False)
    for _ in range(5):
        rig.step(None)
    assert len(asked) == 1
    rig.hear("two")                                                     # and a device is never asked
    rig.streams["two"].pull = lambda: pytest.fail("a device was asked")
    rig.engine.set_playback_state(True)
    rig.step("two")
    assert len(asked) == 1


def test_after_one_that_did_not_open_the_next_one_does(rig):
    rig.hear("broken", opens=False)
    engine = rig.engine
    assert not engine.is_capture_running() and rig.log == ["broken opens", "broken closes"]
    rig.hear("other")
    assert engine.is_capture_running() and rig.log[2:] == ["other opens"]
    # Nobody opens anything while nothing plays.
    engine.set_playback_state(False)
    engine.release()
    rig.run_lane()
    rig.hear("third")
    assert rig.log[3:] == ["other closes"] and not engine.is_capture_running()


def test_the_system_is_heard_unless_somebody_says_otherwise(rig):
    engine = _SpotifyBeatEngine(8)
    try:
        assert engine._audio_worker._sound_source is SYSTEM_SOUND and SYSTEM_SOUND.delivers
        assert engine._audio_worker.sound_serial == 0
    finally:
        engine.deleteLater()
