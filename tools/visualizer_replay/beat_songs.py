"""Made songs for the beat yardstick: drums, bass and a voice-like line at known places, from numpy alone.

Nobody's music is in them. A song is seeded and exact to the sample; ``clip_of`` turns it into a recording the replays
read, through the path a recorded take goes: the same ``FeatureFrame``s at the recorder's 90 Hz with the capture history
on every frame, and the spectrum bars the recorder's engine (Sphere's set-up) would have stored. The analysis itself runs
on that sound when a mode replays it (``feature_replay.ProductionLaneEngine``). No device is opened and nothing plays.

``beats`` are the places the song is counted at. A song without a beat has none.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

RATE = 48000
FRAMES_PER_SECOND = 90
#: The capture history a recorded frame carries (``feature_frame.CAPTURE_HISTORY_MAX_SAMPLES``).
HISTORY = 4096
#: The recorder stamps its first frame one second in.
START_S = 1.0


@dataclass(frozen=True)
class Song:
    name: str
    pcm: np.ndarray
    beats: tuple          # seconds
    kicks: tuple = ()
    snares: tuple = ()
    bass: tuple = ()
    voice: tuple = ()     # (start, end) seconds
    beats_per_bar: int = 4

    @property
    def seconds(self) -> float:
        return len(self.pcm) / RATE


def _kick(rng) -> np.ndarray:
    t = np.arange(int(0.25 * RATE)) / RATE
    phase = 2 * np.pi * np.cumsum(45.0 + 75.0 * np.exp(-t / 0.03)) / RATE
    return np.sin(phase) * np.exp(-t / 0.09) * np.minimum(1.0, t / 0.002)


def _snare(rng) -> np.ndarray:
    t = np.arange(int(0.2 * RATE)) / RATE
    noise = rng.standard_normal(len(t))
    noise = noise - np.convolve(noise, np.ones(24) / 24, "same")      # the rattle, without its low end
    return (0.6 * noise * np.exp(-t / 0.05) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.04)) * np.minimum(
        1.0, t / 0.001)


def _bass(rng) -> np.ndarray:
    t = np.arange(int(0.18 * RATE)) / RATE
    pitch = rng.choice((55.0, 65.4, 73.4, 82.4))
    tone = sum(np.sin(2 * np.pi * pitch * h * t) / h for h in (1, 2, 3))
    return tone / 1.8 * np.minimum(1.0, t / 0.006) * np.minimum(1.0, (t[-1] - t) / 0.03)


def _sung(rng, seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    pitch = rng.choice((220.0, 247.0, 294.0, 330.0)) * (1 + 0.012 * np.sin(2 * np.pi * 5.5 * t))
    phase = 2 * np.pi * np.cumsum(pitch) / RATE
    # harmonics weighted toward two vowel-like bumps
    tone = sum(np.sin(h * phase) * (np.exp(-((h * 270 - 700) / 300) ** 2) + 0.6 * np.exp(-((h * 270 - 1900) / 400) ** 2)
                                    + 0.15) / h for h in range(1, 13))
    return tone / 2.0 * np.minimum(1.0, t / 0.06) * np.minimum(1.0, (t[-1] - t) / 0.1)


def _add(pcm: np.ndarray, at: float, sound: np.ndarray, level: float) -> None:
    start = int(round(at * RATE))
    end = min(len(pcm), start + len(sound))
    if 0 <= start < end:
        pcm[start:end] += level * sound[:end - start]


def _bed(rng, seconds: float) -> np.ndarray:
    return 0.004 * rng.standard_normal(int(seconds * RATE))


def _voice_line(rng, pcm: np.ndarray, seconds: float, level: float) -> tuple:
    """Sung notes at places that have nothing to do with the beat."""
    spans, at = [], 2.0 + rng.uniform(0.0, 0.4)
    while at + 1.5 < seconds:
        length = rng.uniform(0.35, 1.1)
        _add(pcm, at, _sung(rng, length), level)
        spans.append((round(at, 4), round(at + length, 4)))
        at += length + rng.uniform(0.15, 0.8)
    return tuple(spans)


def _places(seconds: float, tempo) -> list:
    """Beat places from 0.5 s on; ``tempo`` is beats a minute, or (first, second) with the change half way."""
    first, second = tempo if isinstance(tempo, tuple) else (tempo, tempo)
    places, at = [], 0.5
    while at < seconds - 0.4:
        places.append(round(at * RATE) / RATE)
        at += 60.0 / (first if at < seconds / 2 else second)
    return places


def _band_song(name: str, rng, seconds: float, tempo, *, beats_per_bar: int = 4, bass: str = "on",
               voice: bool = True, drums: bool = True) -> Song:
    pcm, beats = _bed(rng, seconds), _places(seconds, tempo)
    kicks, snares, notes = [], [], []
    for i, beat in enumerate(beats):
        in_bar = i % beats_per_bar
        if drums:
            kick = in_bar == 0 if beats_per_bar == 3 else True
            snare = in_bar in (1, 2) if beats_per_bar == 3 else in_bar in (1, 3)
            if kick:
                _add(pcm, beat, _kick(rng), 0.5)
                kicks.append(beat)
            if snare:
                _add(pcm, beat, _snare(rng), 0.28)
                snares.append(beat)
        if bass != "off":
            at = beat if bass == "on" else (beat + (beats[i + 1] if i + 1 < len(beats) else beat + 60.0 / (
                tempo if not isinstance(tempo, tuple) else tempo[1]))) / 2
            at = round(at * RATE) / RATE
            if at < seconds - 0.2:
                _add(pcm, at, _bass(rng), 0.28)
                notes.append(at)
    spans = _voice_line(rng, pcm, seconds, 0.10) if voice else ()
    return Song(name, np.clip(pcm, -1.0, 1.0).astype(np.float32), tuple(beats), tuple(kicks), tuple(snares),
                tuple(notes), spans, beats_per_bar)


def _no_beat(name: str, rng, seconds: float) -> Song:
    """Slow chords fading in and out over hiss: sound that moves, with nothing to count."""
    pcm = _bed(rng, seconds) * 2.0
    at = 0.0
    while at < seconds:
        length = rng.uniform(2.5, 5.0)
        t = np.arange(int(length * RATE)) / RATE
        root = rng.choice((110.0, 130.8, 146.8, 164.8))
        chord = sum(np.sin(2 * np.pi * root * r * t + rng.uniform(0, 6.3)) for r in (1.0, 1.5, 2.0, 2.5))
        _add(pcm, at, chord * np.sin(np.pi * t / length) ** 2, 0.06)
        at += length * rng.uniform(0.4, 0.8)
    return Song(name, np.clip(pcm, -1.0, 1.0).astype(np.float32), ())


SONGS = {
    "steady120": lambda rng, s: _band_song("steady120", rng, s, 120.0),
    "slow90": lambda rng, s: _band_song("slow90", rng, s, 90.0),
    "fast160": lambda rng, s: _band_song("fast160", rng, s, 160.0),
    "tempo_change": lambda rng, s: _band_song("tempo_change", rng, s, (100.0, 132.0)),
    "waltz": lambda rng, s: _band_song("waltz", rng, s, 138.0, beats_per_bar=3),
    "no_beat": lambda rng, s: _no_beat("no_beat", rng, s),
    # the bass question: kicks on the beat, bass notes half way between them, and each of the two alone
    "bass_between": lambda rng, s: _band_song("bass_between", rng, s, 120.0, bass="between", voice=False),
    "kicks_only": lambda rng, s: _band_song("kicks_only", rng, s, 120.0, bass="off", voice=False),
    "bass_only": lambda rng, s: _band_song("bass_only", rng, s, 120.0, bass="between", voice=False, drums=False),
}


def make_song(name: str, seconds: float = 30.0, seed: int = 1) -> Song:
    return SONGS[name](np.random.default_rng([seed, sum(name.encode())]), float(seconds))


def _zero_frame(k: int, pcm: np.ndarray, bars=None):
    from widgets.spotify_visualizer.feature_frame import (
        BandEnergy, CaptureHistory, EnergyLanes, FeatureFrame, REAL_SCALE_SCHEMA_VERSION, RealScaleLanes,
        TransientEnergy,
    )

    end = max(1, round(k * RATE / FRAMES_PER_SECOND))
    history = CaptureHistory(pcm[max(0, end - HISTORY):end].tobytes(), capture_serial=k + 1, sample_rate=RATE)
    zero = BandEnergy(0.0, 0.0, 0.0, 0.0)
    return FeatureFrame(
        timestamp_us=int(round((START_S + k / FRAMES_PER_SECOND) * 1e6)),
        energy=EnergyLanes(zero, zero, zero, TransientEnergy(0.0, 0.0, 0.0, 0.0, False, "", 0.0)),
        raw_bars=bars or (0.0,) * 32, waveform=(0.0,) * 64, playing=True, visible=True, mode="sphere",
        schema_version=REAL_SCALE_SCHEMA_VERSION, capture_history=history,
        real=RealScaleLanes(live=(0.0,) * 4, musical_level=(0.0, 0.0), analysis_spectrum=()))


def _recorder_bars(frames) -> list:
    """The bars the recorder would have stored: its engine is set up as Sphere's (``record._configured_engine``)."""
    from tools.freeze_visualizer_settings import load_frozen
    from widgets.spotify_visualizer.feature_replay import (
        ReplayBeatEngine, configure_offline_controller, deterministic_clock,
    )
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController

    out = []
    with deterministic_clock() as clock:
        engine = ReplayBeatEngine(32)
        controller = VisualizerRuntimeController(runtime_generation=0, initial_mode="sphere",
                                                 engine_factory=lambda _count: engine)
        controller.engine = engine
        configure_offline_controller(controller, "sphere", settings=load_frozen("sphere"))
        try:
            for frame in frames:
                clock[0] = frame.timestamp_us / 1e6
                engine.accept_feature_frame(frame)
                bars = engine._replay_shaped or [0.0]
                at = np.linspace(0.0, len(bars) - 1, 32)
                out.append(tuple(float(v) for v in np.clip(np.interp(at, np.arange(len(bars)), bars), 0.0, 1.0)))
        finally:
            controller.close_render_admission()
            engine.deleteLater()
    return out


def clip_of(song: Song):
    """``song`` as a recording (a ``FeatureClip``)."""
    from widgets.spotify_visualizer.feature_frame import FeatureClip

    count = int(song.seconds * FRAMES_PER_SECOND)
    frames = [_zero_frame(k, song.pcm) for k in range(count)]
    bars = _recorder_bars(frames)
    return FeatureClip(name=song.name, frames=tuple(_zero_frame(k, song.pcm, bars[k]) for k in range(count)))
