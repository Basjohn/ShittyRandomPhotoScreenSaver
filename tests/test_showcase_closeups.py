"""Close-ups of new presets (``tools/showcase_closeups.py``). Nothing renders: the Capture Studio's call is a stand-in,
the wallpapers and presets are the test's own."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from tools import showcase_closeups, showcase_core, showcase_match, visualizer_capture_core


def _colours(rgb):
    return showcase_match.colours_of(np.full((8, 8, 3), rgb, dtype=np.uint8))


def _preset(mode, variant, rgb=(200, 60, 40)):
    return SimpleNamespace(mode=mode, variant=variant, label=variant.title(), colours=_colours(rgb), picture=None)


def _library(*walls):
    rows = {name: SimpleNamespace(path=name, colours=_colours(rgb), shape_ok=True) for name, rgb in walls}
    return SimpleNamespace(wallpapers=rows, read_wallpapers=lambda: None)


@pytest.fixture
def captured(monkeypatch, tmp_path):
    asked = []

    def capture(options, notify=None):
        asked.append(options)
        if options.variant == "broken":
            raise visualizer_capture_core.CaptureError("no frames")
        options.destination.mkdir(parents=True, exist_ok=True)
        made = options.destination / f"{options.identity}_{options.variant}.webp"
        made.write_bytes(b"picture")
        return {"output_path": str(made)}
    monkeypatch.setattr(visualizer_capture_core, "capture_webp", capture)
    return asked


def test_each_stands_on_a_wallpaper_of_its_own_colour_and_none_twice():
    library = _library(("teal.png", (20, 150, 160)), ("red.png", (190, 50, 40)), ("rust.png", (170, 80, 40)))
    presets = [_preset("bubble", "ember"), _preset("sphere", "coal"), _preset("sphere", "deep", (30, 140, 170))]
    chosen = [path.name for path in showcase_closeups.matching_wallpapers(library, presets)]
    assert set(chosen[:2]) == {"red.png", "rust.png"} and chosen[2] == "teal.png"


def test_one_that_fails_is_told_and_the_others_are_made(captured, tmp_path):
    told = []
    presets = [_preset("bubble", "one"), _preset("bubble", "broken"), _preset("bubble", "two")]
    made, failed = showcase_closeups.make(presets, [None] * 3, tmp_path / "out", recording=tmp_path / "m.jsonl", notify=told.append)
    assert [path.stem for path in made] == ["bubble_one", "bubble_two"]
    assert len(failed) == 1 and "no frames" in failed[0] and any("no frames" in line for line in told)
    assert sum(line.startswith("<img ") for line in told) == 2


def test_only_a_camera_that_can_circle_is_asked_to(captured, tmp_path):
    circling = showcase_closeups.orbiting_modes()
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    still = next(row.mode_id for row in iter_visualizer_mode_descriptors() if row.mode_id not in circling)
    presets = [_preset(sorted(circling)[0], "one"), _preset(still, "two")]
    showcase_closeups.make(presets, [None] * 2, tmp_path / "out", recording=tmp_path / "m.jsonl", orbit=0.0, notify=lambda _line: None)
    assert [options.orbit for options in captured] == [0.0, None]


def test_a_picture_that_is_not_there_is_told_before_anything_renders(captured, tmp_path):
    with pytest.raises(showcase_core.ShowcaseError, match="gone.png"):
        showcase_closeups.behind_each(_library(), [_preset("bubble", "one")], str(tmp_path / "gone.png"))
    assert not captured
