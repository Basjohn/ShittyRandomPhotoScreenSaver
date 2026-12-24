"""``tools/song_look.py``: how a mode hears a song, as curves with the drums under them. Made-up curves and one shipped clip."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from tools import artifact_paths, evidence_media, song_look


def _lane(values, **more):
    times = np.arange(len(values)) / song_look.RATE
    return {"title": "Song   preset 1   Windows", "span": (0.0, float(times[-1])), "times": times, "values": np.asarray(values, float),
            "hits": [], **more}


def _coloured(page, colour) -> np.ndarray:
    return (np.asarray(page) == np.array(colour)).all(axis=2)


def test_a_high_signal_is_drawn_high_and_a_hit_stands_where_it_falls():
    low, high = (_coloured(song_look.page([_lane([value] * 120)]), song_look.CURVE) for value in (0.1, 0.9))
    assert np.argwhere(high)[:, 0].mean() < np.argwhere(low)[:, 0].mean() - 40
    lane = _lane([0.5] * 121, hits=[(0.5, "kick", 1.0), (1.5, "snare", 0.4)])
    kick, snare = (np.argwhere(_coloured(song_look.page([lane]), colour)) for colour in (song_look.KICK, song_look.SNARE))
    assert abs(kick[:, 1].mean() - song_look.WIDTH * 0.25) < 3 and abs(snare[:, 1].mean() - song_look.WIDTH * 0.75) < 3
    assert np.ptp(kick[:, 0]) > np.ptp(snare[:, 0])                  # the stronger hit is the taller mark


def test_an_earlier_run_lies_behind_and_a_signal_above_one_keeps_its_whole_curve():
    times = np.arange(120) / song_look.RATE
    page = song_look.page([_lane([0.8] * 120, before=(times, np.full(120, 0.2)))])
    assert np.argwhere(_coloured(page, song_look.BEFORE))[:, 0].mean() > np.argwhere(_coloured(page, song_look.CURVE))[:, 0].mean()
    tall = np.argwhere(_coloured(song_look.page([_lane(np.linspace(0.0, 8.0, 120))]), song_look.CURVE))
    assert tall[:, 0].min() > 15                                     # inside its lane, below the title


def test_swing_is_how_far_a_signal_moves_within_two_seconds():
    beat = np.tile(np.r_[np.linspace(1.0, 0.4, 30), np.linspace(0.4, 1.0, 30)], 6)
    assert song_look.swing(beat) == pytest.approx(0.6) and song_look.swing(np.full(300, 0.7)) == 0.0
    assert song_look.swing(np.linspace(0.0, 1.0, 1200)) == pytest.approx(0.1, abs=0.01)      # a slow rise is no swing


def test_a_song_goes_through_a_modes_own_step_and_the_drums_are_marked(qt_app, tmp_path):
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("visualizers/shared", "song_look", "test") / "page.png"
        kept = out.with_suffix(".npz")
        assert song_look.main(["--mode", "concrete_rain", "--clip", "human", "--to", "3", "--signal", "Windows", "--out", str(out),
                               "--keep", str(kept)]) == 0
        evidence_media.finish(0)
        (curve,) = np.load(kept).values()
        page = Image.open(out).convert("RGB")
        assert curve.shape == (2, 180) and np.ptp(curve[1]) > 0.1
        assert _coloured(page, song_look.KICK).any() or _coloured(page, song_look.SNARE).any()


def test_a_song_nobody_recorded_and_a_setting_nobody_has_are_refused(qt_app):
    with pytest.raises(SystemExit, match="no recorded song"):
        song_look.clips(["no such song at all"])
    with pytest.raises(SystemExit, match="no such setting"):
        song_look.settings_of("concrete_rain", 1, {"concrete_rain_nothing": 1})
