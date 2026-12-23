"""The Visualizer Capture Studio's orbit option (operator, 18 Dec: "very nice ... when appropriate"): the mode's own
Auto Rotate, started at the capture's first frame, offered only where a mode has one. The clip is synthetic and the
settings are the frozen fixture, so no authored look decides."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests._visualizer_frozen_settings import frozen_visualizer_settings
from tools import release_media, visualizer_capture_core as core
from widgets.spotify_visualizer.feature_frame import (BandEnergy, EnergyLanes, FeatureClip, FeatureFrame, RealScaleLanes,
                                                      TransientEnergy)

MODE, TURN = "shockwave_grid", "shockwave_grid_turn"
START_S = 0.5


def _clip(seconds: float = 1.5) -> FeatureClip:
    band = BandEnergy(0.4, 0.4, 0.2, 0.4)
    lanes = EnergyLanes(band, band, band, TransientEnergy(0, 0, 0, 0, False, "", 0))
    real = RealScaleLanes((1.2, 1.2, 0.6, 1.2), (7.0, 1.0), (3.0,) * 64)
    return FeatureClip("steady", tuple(
        FeatureFrame(timestamp_us=1_000_000 + index * 11_111, energy=lanes, raw_bars=(0.4,) * 32, waveform=(0.0,) * 64,
                     playing=True, visible=True, mode=MODE, schema_version=2, real=real)
        for index in range(round(seconds * 90))))


def _case(mode: str = MODE) -> release_media.MediaCase:
    return next(case for case in release_media.catalogue() if case.kind == "visualizer" and case.identity == mode)


def _turns(orbit) -> tuple[list[float], list[float]]:
    """The view's turn before and after the capture's first frame."""
    from tools.visualizer_replay.driver import replay_clip

    clip = _clip()
    options = release_media.orbit_options(_case(), clip, START_S, orbit)
    frames = replay_clip(clip, MODE, settings=frozen_visualizer_settings(MODE), **options)["logical_series"]
    turns = [float(frame.mode_state.parameters[TURN]) for frame in frames]
    first = next(index for index, frame in enumerate(clip.frames)
                 if frame.timestamp_us >= clip.frames[0].timestamp_us + START_S * 1e6)
    return turns[:first], turns[first:]


def test_the_camera_stands_until_the_capture_begins_and_then_turns_steadily():
    before, after = _turns(12.0)
    assert len(set(before)) == 1 and after[0] == pytest.approx(before[0], abs=1e-6)
    steps = [b - a for a, b in zip(after, after[1:])]
    assert min(steps) > 0.0 and max(steps) < 3.0 * min(steps)


def test_a_faster_orbit_turns_further_and_none_leaves_the_view_alone():
    reach = {speed: _turns(speed)[1][-1] - _turns(speed)[1][0] for speed in (6.0, 24.0)}
    assert reach[24.0] > 2.0 * reach[6.0] > 0.0
    before, after = _turns(None)
    assert len(set(before + after)) == 1


def test_a_mode_whose_camera_cannot_circle_is_refused():
    still = next(case for case in release_media.catalogue() if case.kind == "visualizer" and not release_media.orbits(case))
    with pytest.raises(ValueError, match="no camera that circles"):
        release_media.orbit_options(still, _clip(), START_S, 0.0)


@pytest.mark.parametrize("orbit", [None, 0.0, 12.0], ids=["standing", "own-speed", "chosen"])
def test_the_renderer_is_told_how_the_camera_circles(tmp_path, monkeypatch, orbit):
    recording = tmp_path / "music.jsonl"
    recording.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(core, "RECORDINGS", tmp_path)
    monkeypatch.setattr(core, "repo_python", lambda: Path("python"))
    monkeypatch.setattr(core, "ROOT", tmp_path)
    commands = []

    def start(command, **_kwargs):
        commands.append(command)
        raise OSError("stop here")
    monkeypatch.setattr(core.subprocess, "Popen", start)
    with pytest.raises(core.CaptureError, match="stop here"):
        core.capture_webp(core.CaptureOptions(MODE, "any", recording, destination=tmp_path / "out", wallpaper=None, orbit=orbit))
    told = [part for part in commands[0] if part.startswith("--orbit")]
    assert told == ([] if orbit is None else [f"--orbit={orbit:g}"])


def test_the_window_offers_the_orbit_only_where_there_is_one(qt_app, monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(core.ROOT / "tools"))
    monkeypatch.setitem(sys.modules, "visualizer_capture_core", core)
    from tools import visualizer_capture_studio as studio

    monkeypatch.setattr(studio.MainWindow, "refresh_catalogue", lambda self: None)
    window = studio.MainWindow()
    try:
        window._catalogue_ready([
            {"identity": "circling", "variant": "a", "label": "A", "preset": 0, "orbits": True},
            {"identity": "standing", "variant": "b", "label": "B", "preset": 0, "orbits": False}])
        window.mode_combo.setCurrentIndex(window.mode_combo.findData("circling"))
        assert window.orbit.isEnabled() and window.orbit_degrees() is None
        window.orbit.setChecked(True)
        window.orbit_speed.setValue(12)
        assert window.orbit_degrees() == 12
        window.mode_combo.setCurrentIndex(window.mode_combo.findData("standing"))
        assert not window.orbit.isEnabled() and window.orbit_degrees() is None
    finally:
        window.deleteLater()
