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


def test_for_a_loop_the_camera_swings_out_and_back_to_where_it_stood():
    from tools.visualizer_replay.driver import replay_clip

    clip, film = _clip(3.4), 2.0
    options = release_media.orbit_options(_case(), clip, START_S, 12.0, film)
    frames = replay_clip(clip, MODE, settings=frozen_visualizer_settings(MODE), **options)["logical_series"]
    turns = [float(frame.mode_state.parameters[TURN]) for frame in frames]
    at = {second: turns[round((START_S + second) * 90)] for second in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5)}
    steady = _turns(12.0)[1]
    reach, step = max(turns) - min(turns), max(after - before for before, after in zip(steady, steady[1:]))
    assert at[1.0] - at[0.0] == pytest.approx(reach, rel=0.02) and reach > 20 * step
    assert at[2.0] == pytest.approx(at[0.0], abs=0.02 * reach) and at[2.5] == pytest.approx(at[0.5], abs=0.06 * reach)
    steps = [abs(after - before) for before, after in zip(turns, turns[1:])]
    assert max(steps) <= 1.1 * step                            # never faster than it was asked to circle

    options = release_media.orbit_options(_case(), clip, START_S, -12.0, film)
    frames = replay_clip(clip, MODE, settings=frozen_visualizer_settings(MODE), **options)["logical_series"]
    other = [float(frame.mode_state.parameters[TURN]) for frame in frames]
    assert [turn - other[0] for turn in other] == pytest.approx([turns[0] - turn for turn in turns], abs=0.02 * reach)
    with pytest.raises(ValueError, match="other side"):
        release_media.orbit_options(_case(), clip, START_S, -12.0)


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


def test_the_renderer_is_told_what_a_close_up_is(tmp_path, monkeypatch):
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

    def asked(**options):
        commands.clear()
        with pytest.raises(core.CaptureError):
            core.capture_webp(core.CaptureOptions(MODE, "any", recording, destination=tmp_path / "out", wallpaper=None, **options))
        return commands and [part for part in commands[0] if part.startswith(("--loop", "--edge", "--close"))]
    assert asked() == []
    assert asked(edge_to_edge=True, loop_ms=700) == ["--loop-ms", "--edge-to-edge"]
    assert asked(close_in=1.1) == ["--close-in"] and commands[0][commands[0].index("--close-in") + 1] == "1.1"
    assert asked(loop_ms=3000) == []                           # half of the film at most: refused before anything starts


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
