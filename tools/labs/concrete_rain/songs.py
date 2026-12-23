"""Recorded songs as Concrete Rain hears them, and the mode's own runtime played over them frame by frame.

A recording (``tools/music_recorder.py``) holds the whole capture. ``heard`` keeps of it what the mode asks the engine for
at every tick, once, in this lab's scratch: the musical intensity and level, the body bands, the analysis spectrum and the
onsets. ``play`` steps the runtime at a display's rate over that, with idle before the song and a pause wherever one is
wanted, and gives each frame's snapshot. No sound is made and no device is opened.
"""
from __future__ import annotations

import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OWNER = "rain_live"
#: The songs the mode is judged on (``logs/visualizer_recordings``): loud, mixed, heavy, soft, sustained.
SONGS = ("1985_loud1", "anything_mixed2", "cindarellaman_heavy2", "dontyouseemetrying_mixed", "growingpains_triplehitbeat",
         "human_heavy1", "nightsolong_acousticsoft1", "ragdoll_quiet_intro_loud_end1", "samesea_sustainedchallenge", "thisisstan")
KINDS = ("kick", "snare", "vocal_swell", "other")


@dataclass(frozen=True)
class Heard:
    """One song's ticks: ``when`` seconds from its start, what the engine answered, and the onsets by tick."""
    name: str
    when: np.ndarray
    intensity: np.ndarray
    level: np.ndarray
    bands: np.ndarray
    bins: np.ndarray
    spectrum: np.ndarray
    onsets: dict[int, tuple]

    @property
    def seconds(self) -> float:
        return float(self.when[-1])


def _reduced(name: str, into: Path) -> None:
    """The recording ``name`` through the production analysis, kept as the few numbers a tick this mode reads."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import replay_clip
    from tools.visualizer_replay.vocal_tracking import recordings_folder
    from widgets.spotify_visualizer.feature_frame import load_jsonl
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

    rows, spectra, onsets = [], [], []

    class Listening(ProductionLaneEngine):
        last = 0

        def accept_feature_frame(self, frame):
            taken = super().accept_feature_frame(frame)
            bands = self.get_waveform_ribbon_body_bands()
            spectrum = self.get_pre_agc_analysis_spectrum()
            rows.append((frame.timestamp_us / 1e6, float(frame.playing), self.get_musical_intensity(), self.get_musical_level()[0],
                         bands.bass, bands.mid, bands.high, self.get_analysis_fft_bins(), 0.0))
            spectra.append(tuple(spectrum) if spectrum else None)
            for one in self.get_onset_events(self.last):
                self.last = one.serial
                onsets.append((len(rows) - 1, KINDS.index(one.kind) if one.kind in KINDS else 3, one.strength, one.magnitude,
                               one.loudness, one.presence))
            return taken

    settings = resolve_visualizer_activation_payload({"mode": "concrete_rain", "preset_concrete_rain": 0}, mode="concrete_rain").resolved_config
    replay_clip(load_jsonl(recordings_folder() / f"{name}.jsonl"), "concrete_rain", settings=settings, engine_class=Listening)
    count = max(len(one) for one in spectra if one)
    into.parent.mkdir(parents=True, exist_ok=True)
    np.savez(into, rows=np.array(rows), ons=np.array(onsets),
             spec=np.array([one if one and len(one) == count else (0.0,) * count for one in spectra], np.float32))


def heard(name: str) -> Heard:
    from tools import artifact_paths

    kept = artifact_paths.scratch_root(OWNER) / "songs" / f"{name}.npz"
    if not kept.is_file():
        _reduced(name, kept)
    held = np.load(kept)
    rows, by = held["rows"], {}
    for serial, one in enumerate(held["ons"], 1):
        by.setdefault(int(one[0]), []).append(types.SimpleNamespace(
            serial=serial, kind=KINDS[int(one[1])], magnitude=float(one[3]), loudness=float(one[4]), presence=float(one[5])))
    return Heard(name, rows[:, 0] - rows[0, 0], rows[:, 2], rows[:, 3], rows[:, 4:7], rows[:, 7].astype(int), held["spec"],
                 {tick: tuple(some) for tick, some in by.items()})


def play(song: Heard | None, street: str, *, start: float = 0.0, seconds: float | None = None, rate: float = 60.0,
         idle: float = 0.0, pauses: tuple[tuple[float, float], ...] = (), runtime: Any = None) -> Iterator[tuple[float, Any]]:
    """(seconds from the song's start, snapshot) a frame at ``rate``: ``idle`` seconds of nothing playing, then ``song``
    from ``start``. In each (from, for) of ``pauses`` nothing plays and the song stands still. No song: idle alone.

    The runtime hears every tick of the recording at its own time, as in the app (90 a second), however few frames are asked
    for: fed only at 60 a second it lost a third of the kicks, and what the road does with them."""
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import ConcreteRainFrameRuntime, flare_levels
    from widgets.spotify_visualizer.heard_music import music_drive_target

    run = runtime or ConcreteRainFrameRuntime()
    now, step = 1.0, 1.0 / rate

    def advance(tick: int | None, onsets: tuple = (), ago: float = 0.0):
        live = tick is not None
        return run.advance(
            onsets=onsets, now_ts=now - ago, playing=live, identity=(1, 1, 1), source_identity=(1, 1),
            intensity=float(song.intensity[tick]) if live else 0.0, level=float(song.level[tick]) if live else 0.0,
            body_bands=tuple(float(v) for v in song.bands[tick]) if live else (0.0, 0.0, 0.0),
            voice=music_drive_target(tuple(song.spectrum[tick]), int(song.bins[tick]), float(song.level[tick])) if live else 0.0,
            tops=flare_levels(tuple(song.spectrum[tick]), int(song.bins[tick])) if live else (0.0,) * 6, street=street)

    for n in range(int(round(idle * rate))):
        yield (n - round(idle * rate)) * step, advance(None)
        now += step
    if song is None:
        return
    at, last, waiting = start, int(np.searchsorted(song.when, start)), list(pauses)
    end = song.seconds if seconds is None else min(song.seconds, start + seconds)
    while at < end:
        if waiting and at >= waiting[0][0]:
            for _ in range(int(round(waiting.pop(0)[1] * rate))):
                yield at, advance(None)
                now += step
        tick = max(0, int(np.searchsorted(song.when, at, side="right")) - 1)
        for n in range(last, tick + 1):
            advance(n, song.onsets.get(n, ()), at - float(song.when[n]))
        last = max(last, tick + 1)
        yield at, advance(tick)
        now += step
        at += step


__all__ = ["Heard", "KINDS", "OWNER", "SONGS", "heard", "play"]
