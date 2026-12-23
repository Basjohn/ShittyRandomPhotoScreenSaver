"""Close-ups of new presets (``tools/showcase_closeups.py``). Nothing renders: the Capture Studio's call is a stand-in,
the wallpapers and presets are the test's own."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from tools import showcase_closeups, showcase_core, showcase_match, visualizer_capture_core
from tools.showcase_subjects import Box, Subjects


def _colours(rgb):
    return showcase_match.colours_of(np.full((8, 8, 3), rgb, dtype=np.uint8))


def _preset(mode, variant, rgb=(200, 60, 40), scene=False):
    return SimpleNamespace(mode=mode, variant=variant, label=variant.title(), colours=_colours(rgb), picture=None, scene=scene,
                           case=variant)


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


def test_nobody_stands_behind_the_mode(tmp_path):
    walls = {}
    for name, rgb in (("singer.png", (190, 50, 40)), ("unseen.png", (188, 52, 40)), ("edge.png", (170, 80, 40)), ("sea.png", (20, 150, 160))):
        (tmp_path / name).write_bytes(name.encode())
        walls[name] = (str(tmp_path / name), rgb)
    library, subjects = _library(*walls.values()), Subjects(tmp_path / "subjects.json")
    subjects.put(walls["singer.png"][0], [Box("figure", 0.4, 0.2, 0.6, 1.0)])
    subjects.put(walls["edge.png"][0], [Box("figure", 0.0, 0.4, 0.15, 1.0)])
    subjects.put(walls["sea.png"][0], [])
    presets = [_preset("sphere", "ember"), _preset("sphere", "coal")]
    chosen = showcase_closeups.matching_wallpapers(library, presets, subjects)
    assert [path.name for path in chosen] == ["edge.png", "sea.png"]


def test_a_whole_scene_needs_no_wallpaper_behind_it():
    library = _library(("teal.png", (20, 150, 160)), ("red.png", (190, 50, 40)))
    presets = [_preset("ribbon", "lake", scene=True), _preset("sphere", "coal"), _preset("rain", "street", scene=True)]
    assert showcase_closeups.behind_each(library, presets, "matching") == [None, Path("red.png"), None]
    assert showcase_closeups.behind_each(library, presets[:1], "matching") == [None]


def test_one_that_fails_is_told_and_the_others_are_made(captured, tmp_path):
    told = []
    presets = [_preset("bubble", "one"), _preset("bubble", "broken"), _preset("bubble", "two")]
    made, failed = showcase_closeups.make(presets, [None] * 3, tmp_path / "out", recording=tmp_path / "m.jsonl", seconds=31.0,
                                          notify=told.append)
    assert {options.start_seconds for options in captured} == {31.0}
    assert [path.stem for path in made] == ["bubble_one", "bubble_two"]
    assert len(failed) == 1 and "no frames" in failed[0] and any("no frames" in line for line in told)
    assert sum(line.startswith("<img ") for line in told) == 2


def test_only_a_camera_that_can_circle_is_asked_to(captured, tmp_path):
    circling = showcase_closeups.orbiting_modes()
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    still = next(row.mode_id for row in iter_visualizer_mode_descriptors() if row.mode_id not in circling)
    presets = [_preset(sorted(circling)[0], "one"), _preset(still, "two")]
    showcase_closeups.make(presets, [None] * 2, tmp_path / "out", recording=tmp_path / "m.jsonl", orbit=0.0, seconds=9.0,
                           notify=lambda _line: None)
    assert [options.orbit for options in captured] == [0.0, None]


def test_the_camera_swings_so_that_the_light_stays_in_the_picture(captured, tmp_path):
    presets = []
    for name, column in (("left", 20), ("right", 130)):
        picture = np.full((90, 160), 40, dtype=np.uint8)
        picture[10:30, column:column + 15] = 255
        Image.fromarray(picture).save(tmp_path / f"{name}.png")
        presets.append(_preset(sorted(showcase_closeups.orbiting_modes())[0], name))
        presets[-1].picture = tmp_path / f"{name}.png"
    showcase_closeups.make(presets, [None] * 2, tmp_path / "out", recording=tmp_path / "m.jsonl", orbit=12.0, seconds=9.0,
                           notify=lambda _line: None)
    assert [options.orbit for options in captured] == [-12.0, 12.0]


def test_the_camera_of_a_film_moves_faster_than_one_that_stands_by(captured, tmp_path, monkeypatch):
    from core.settings.default_settings import DEFAULT_SETTINGS
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors

    def standing_by(node, name):
        found = [node[name]] if name in node else []
        return found + [rate for value in node.values() if isinstance(value, dict) for rate in standing_by(value, name)]
    rates = [rate for row in iter_visualizer_mode_descriptors() if row.view_auto_rotate_settings
             for rate in standing_by(DEFAULT_SETTINGS, row.view_auto_rotate_settings[-1])]
    presets = [_preset(sorted(showcase_closeups.orbiting_modes())[0], "one")]
    monkeypatch.setattr(showcase_core, "Library", lambda **_kwargs: None)
    monkeypatch.setattr(showcase_core, "new_folder", lambda *_names: tmp_path / "out")
    monkeypatch.setattr(showcase_closeups, "_choose", lambda *_args: presets)
    monkeypatch.setattr(showcase_closeups, "_with_pictures", lambda _library, chosen: chosen)
    monkeypatch.setattr(showcase_closeups, "behind_each", lambda *_args: [None])
    monkeypatch.setattr(showcase_closeups.showcase_previews, "recording_path", lambda _name: tmp_path / "m.jsonl")
    monkeypatch.setattr(showcase_closeups.showcase_previews, "recording_seconds", lambda _path: 60.0)
    assert showcase_closeups.main(["make", "--seconds", "9", "--orbit"]) == 0
    assert rates and abs(captured[0].orbit) >= 2 * max(rates)


def test_a_picture_that_is_not_there_is_told_before_anything_renders(captured, tmp_path):
    with pytest.raises(showcase_core.ShowcaseError, match="gone.png"):
        showcase_closeups.behind_each(_library(), [_preset("bubble", "one")], str(tmp_path / "gone.png"))
    assert not captured


def test_all_have_one_size_and_no_frame_and_a_loop_that_is_closed(captured, tmp_path):
    presets = [_preset("ribbon", "lake", scene=True), _preset("sphere", "coal"), _preset("sphere", "plain")]
    showcase_closeups.make(presets, [Path("sea.png"), Path("red.png"), None], tmp_path / "out", recording=tmp_path / "m.jsonl",
                           seconds=9.0, notify=lambda _line: None)
    scene, figure, on_grey = captured
    assert scene.edge_to_edge and scene.wallpaper is None and scene.close_in is None
    for close in (figure, on_grey):
        assert not close.edge_to_edge and close.close_in > 1.0
    assert figure.wallpaper == Path("red.png") and on_grey.wallpaper is None
    assert len({(row.output_width, row.duration_seconds, row.fps) for row in captured}) == 1
    assert all(500 <= row.loop_ms <= 750 for row in captured)


def test_each_shows_its_own_strongest_seconds_unless_a_second_is_given(captured, tmp_path, monkeypatch):
    levels = {"early": [0.1] * 16 + [0.9] * 40 + [0.1] * 60, "late": [0.1] * 70 + [0.9] * 46}

    def liveliness(case, _recording):
        if case == "mute":
            raise RuntimeError("no picture")
        return levels[case]
    monkeypatch.setattr(showcase_closeups.showcase_previews, "liveliness", liveliness)
    presets = [_preset("bubble", name) for name in ("early", "mute", "late")]
    made, failed = showcase_closeups.make(presets, [None] * 3, tmp_path / "out", recording=tmp_path / "m.jsonl",
                                          notify=lambda _line: None)
    begins = [options.start_seconds for options in captured]
    assert len(made) == 2 and "no picture" in failed[0]
    assert 4.0 <= begins[0] <= 14.0 - 6.7 + 0.3 and begins[1] >= 17.5
    showcase_closeups.make(presets[:1], [None], tmp_path / "out", recording=tmp_path / "m.jsonl", seconds=2.0, notify=lambda _line: None)
    assert captured[-1].start_seconds == 2.0


def test_the_strongest_passage_ends_as_it_begins():
    from tools.showcase_previews import LOOK_S, strong_passage

    fading = [1.0 - number / 40 for number in range(40)]       # begins at its strongest and dies away
    steady = [0.6] * 40
    begin = strong_passage([0.0] * 16 + fading + steady, 6.0)
    assert begin >= (16 + 40) * LOOK_S - 1.0


def test_a_film_whose_loop_jumps_is_told(captured, tmp_path, monkeypatch):
    plain = visualizer_capture_core.capture_webp
    seams = iter(((2.0, 3.0), (9.0, 3.0)))

    def capture(options, notify=None):
        jump, largest = next(seams)
        return {**plain(options, notify), "loop_jump": jump, "largest_step": largest, "usual_step": 1.0}
    monkeypatch.setattr(visualizer_capture_core, "capture_webp", capture)
    told = []
    showcase_closeups.make([_preset("bubble", "one"), _preset("bubble", "two")], [None] * 2, tmp_path / "out",
                           recording=tmp_path / "m.jsonl", seconds=9.0, notify=told.append)
    assert ["JUMPS" in line for line in told if line.startswith("the loop")] == [False, True]


def test_a_presets_picture_is_drawn_anew_when_its_modes_shaders_change(tmp_path, monkeypatch):
    from tools import showcase_previews

    preset = tmp_path / "preset_1.json"
    preset.write_text("{}", encoding="utf-8")
    (tmp_path / "ribbon.frag").write_text("one", encoding="utf-8")
    (tmp_path / "rain.frag").write_text("one", encoding="utf-8")
    monkeypatch.setattr(showcase_previews, "SHADERS", tmp_path)

    def path():
        showcase_previews._digest.cache_clear()
        showcase_previews._shaders.cache_clear()
        return showcase_previews.picture_path(SimpleNamespace(preset_file=str(preset), identity="ribbon", variant="lake"))
    first = path()
    (tmp_path / "rain.frag").write_text("two", encoding="utf-8")
    assert path() == first
    (tmp_path / "ribbon.frag").write_text("two", encoding="utf-8")
    assert path() != first
    showcase_previews._digest.cache_clear()
    showcase_previews._shaders.cache_clear()
