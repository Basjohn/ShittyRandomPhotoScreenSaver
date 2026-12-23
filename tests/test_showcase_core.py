"""What a showcase proposes and refuses (``tools/showcase_core.py``, ``tools/showcase_match.py``): no saver, no GUI."""
from __future__ import annotations

import io
import json
import sys
import time
import weakref
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from tools import showcase_core as core
from tools import showcase_match as match
from tools import showcase_previews, showcase_session
from tools.showcase_subjects import Box, Subjects, verdict

ORANGE, BLUE, TEAL = (230, 120, 40), (40, 90, 220), (30, 170, 160)


def _figure(left: float, top: float, *, tint=BLUE, size=(480, 270)) -> np.ndarray:
    """A calm picture of one tint with one busy, bright figure 14 % wide, from ``top`` down to nine tenths."""
    picture = np.full((size[1], size[0], 3), tint, dtype=np.uint8) // 3
    rows, columns = slice(round(top * size[1]), round(.9 * size[1])), slice(round(left * size[0]), round((left + .14) * size[0]))
    patch = picture[rows, columns]
    patch[:] = np.where((np.indices(patch.shape[:2]).sum(axis=0) // 3 % 2)[..., None], 250, 60)
    return picture


def _facts(name: str, picture: np.ndarray, size=(3840, 2160)) -> match.WallpaperFacts:
    return match.WallpaperFacts(name, size, match.colours_of(picture[::2, ::2]), match.subject_map(picture))


def _plain(rgb) -> match.Colours:
    return match.colours_of(np.full((4, 4, 3), rgb, dtype=np.uint8))


# -- colours and room --------------------------------------------------------------------------------------------------

def test_a_picture_agrees_with_its_own_colour_more_than_with_a_strange_one():
    assert match.agreement(_plain(ORANGE), _plain(ORANGE)) > match.agreement(_plain(ORANGE), _plain(TEAL))
    assert match.agreement(_plain(BLUE), _plain(ORANGE)) > match.agreement(_plain(BLUE), _plain((60, 200, 60)))


def test_cards_beside_the_figure_leave_more_room_than_cards_on_it():
    subject = match.subject_map(_figure(0.2, 0.2))
    on_it, beside = (match.card_mask([((x, 0.1, 0.35, 0.8), 1.0)]) for x in (0.1, 0.6))
    assert match.room(subject, beside) > match.room(subject, on_it) + 0.3


def test_a_card_over_the_head_costs_more_than_one_over_the_feet_though_it_hides_less():
    subject = match.subject_map(_figure(0.43, 0.15))
    head, feet = (match.card_mask([((0.3, y, 0.4, height), 1.0)]) for y, height in ((0.13, 0.2), (0.55, 0.4)))
    assert match.covered(subject, feet) > match.covered(subject, head)
    assert match.room(subject, feet) > match.room(subject, head)


def test_a_figure_cut_off_at_the_top_has_less_room():
    none = match.card_mask([])
    assert match.room(match.subject_map(_figure(0.43, 0.25)), none) > match.room(match.subject_map(_figure(0.43, 0.0)), none)


def test_a_picture_with_black_bars_of_its_own_does_not_fill_a_display(tmp_path):
    night = np.clip(np.linspace(-20.0, 200.0, 270)[:, None, None] * np.ones((270, 480, 3)), 0, 255).astype(np.uint8)
    boxed = night.copy()
    boxed[-12:] = 0
    for name, picture in (("night", night), ("boxed", boxed)):
        Image.fromarray(picture).resize((2560, 1440)).save(tmp_path / f"{name}.png")
    read = {name: match.read_wallpaper(tmp_path / f"{name}.png") for name in ("night", "boxed")}
    assert read["night"].shape_ok and not read["boxed"].shape_ok
    store = match.FactsStore(tmp_path / "facts.json")
    for facts in read.values():
        store.keep(facts)
    store.save()
    again = match.FactsStore(tmp_path / "facts.json")
    assert again.known(tmp_path / "night.png").shape_ok and not again.known(tmp_path / "boxed.png").shape_ok


def test_a_damaged_picture_is_told_once_and_one_that_is_locked_is_tried_again(tmp_path, monkeypatch):
    Image.fromarray(_figure(0.2, 0.2)).resize((1920, 1080)).save(tmp_path / "good.png")
    (tmp_path / "damaged.jpg").write_bytes(b"no picture")
    (tmp_path / "locked.png").write_bytes((tmp_path / "good.png").read_bytes())
    read, asked = match.read_wallpaper, []

    def reading(path):
        asked.append(Path(path).name)
        if len(asked) <= 3 and Path(path).name == "locked.png":
            raise PermissionError(13, "in use")
        return read(path)
    monkeypatch.setattr(match, "read_wallpaper", reading)

    def look():
        facts, unreadable = match.wallpaper_facts(sorted(tmp_path.glob("*.*g")), match.FactsStore(tmp_path / "facts.json"))
        return {Path(row.path).name for row in facts}, [Path(name).name for name in unreadable]
    assert look() == ({"good.png"}, ["damaged.jpg", "locked.png"])
    assert look() == ({"good.png", "locked.png"}, [])
    assert sorted(asked) == ["damaged.jpg", "good.png", "locked.png", "locked.png"]


def test_the_operators_starred_themes_decide_how_light_a_card_may_be():
    assert match.taste_cost(0.9, [0.28, 0.31]) > match.taste_cost(0.3, [0.28, 0.31]) == 0.0
    assert match.taste_cost(0.9, []) == 0.0


# -- proposals ---------------------------------------------------------------------------------------------------------

def _layout(x: float) -> dict:
    def place(left, top, width, height):
        return {"rect": {"x": left, "y": top, "width": width, "height": height}}

    return {"widgets": {"spotify_visualizer": {"enabled": True, "mode": "bubble"}},
            "custom_layout": {"displays": {"screen": {"spotify_visualizer": {"card": place(x, 0.05, 0.45, 0.9)}}}}}


@pytest.fixture
def library(monkeypatch, tmp_path):
    from core.settings import visualizer_mode_registry

    monkeypatch.setattr(core.showcase_subjects, "store_path", lambda: tmp_path / "subjects.json")
    monkeypatch.setattr(visualizer_mode_registry, "get_visualizer_layout_profile", lambda _mode: "card")
    walls = [_facts(f"{name}.png", _figure(left, 0.2, tint=tint)) for name, left, tint in (
        ("orange", 0.2, ORANGE), ("blue", 0.2, BLUE), ("teal", 0.2, TEAL), ("orange2", 0.2, ORANGE))]
    themes = [core.Theme(name, name, _plain(tint), (*(value // 4 for value in tint), 200), (*tint, 255), (*tint, 255))
              for name, tint in (("t-orange", ORANGE), ("t-blue", BLUE), ("t-teal", TEAL))]
    presets = [core.Preset(mode, "p", "p", 0, None, _plain(tint), scene)
               for mode, tint, scene in (("bubble", ORANGE, True), ("spectrum", BLUE, False), ("sphere", TEAL, False))]
    return SimpleNamespace(
        wallpapers={wall.path: wall for wall in walls}, themes={theme.theme_id: theme for theme in themes},
        presets={(preset.mode, preset.variant): preset for preset in presets}, slots={"1": _layout(0.02), "2": _layout(0.53)},
        widgets={}, starred=[], display_key=lambda _slot: "screen", notify=lambda _text: None)


def test_a_show_repeats_no_wallpaper_theme_or_preset_and_keeps_colours_together(library):
    slides = core.propose(library, ["1", "2", core.WIDE], have=set(), history=[])

    for part in ("wallpaper", "theme", "mode"):
        assert len({getattr(slide, part) for slide in slides}) == 3
    tint = {"bubble": "orange", "spectrum": "blue", "sphere": "teal"}
    assert all(slide.theme == f"t-{tint[slide.mode]}" and slide.wallpaper.startswith(tint[slide.mode]) for slide in slides)


def test_where_every_colour_is_alike_no_part_comes_twice_all_the_same(library):
    walls = [_facts(f"{number}.png", _figure(0.2, 0.2, tint=ORANGE)) for number in range(4)]
    library.wallpapers = {wall.path: wall for wall in walls}
    library.themes = {key: replace(theme, colours=_plain(ORANGE)) for key, theme in library.themes.items()}
    library.presets = {("bubble", key): replace(preset, mode="bubble", variant=key, colours=_plain(ORANGE))
                       for key, preset in zip("pqr", library.presets.values())}
    slides = core.propose(library, ["1", "2", "1"], have=set(), history=[])
    for part in ("wallpaper", "theme", "preset"):
        assert len({getattr(slide, part) for slide in slides}) == 3


def test_the_clock_stands_where_the_layouts_display_shows_it(library, monkeypatch):
    """Each display can show another face than the clock's own setting says, and each face has a place of its own."""
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    layout = library.slots["1"]
    layout["custom_layout"]["displays"]["screen"]["clock"] = {
        "analog": {"rect": {"x": 0.8, "y": 0.0, "width": 0.1, "height": 0.2}},
        "digital": {"rect": {"x": 0.1, "y": 0.5, "width": 0.1, "height": 0.1}}}
    for overrides, left in (({}, 0.8), ({"screen": "digital"}, 0.1), ({"another": "digital"}, 0.8)):
        layout["widgets"]["clock"] = {"enabled": True, "display_mode": "analog", "display_mode_overrides": overrides}
        rects = dict(core.arrange(library, "1", "bubble", mirror=False, have=set()).rects)
        assert rects["clock"][0] == left


def test_an_arrangement_is_mirrored_away_from_the_figure(library):
    on_the_figure, beside_it = core.propose(library, ["1", "2"], have=set(), history=[])
    assert on_the_figure.mirror and not beside_it.mirror


def _seen(tmp_path, **boxes) -> Subjects:
    """Boxes for wallpapers that are really there."""
    subjects = Subjects(tmp_path / "subjects.json")
    for name, rows in boxes.items():
        (tmp_path / f"{name}.png").write_bytes(name.encode())
        subjects.put(tmp_path / f"{name}.png", rows)
    return subjects


def test_no_card_lands_on_a_marked_face_and_a_wallpaper_that_leaves_no_room_is_not_taken(library, tmp_path):
    wide_face, right_face = Box("face", 0.1, 0.2, 0.9, 0.6), Box("face", 0.6, 0.2, 0.7, 0.4)
    subjects = _seen(tmp_path, full=[wide_face], beside=[right_face], other=[right_face])
    library.wallpapers = {path: _facts(path, _figure(0.2, 0.2, tint=ORANGE))
                          for path in (str(tmp_path / f"{name}.png") for name in ("full", "beside", "other"))}
    judge = core.Judge(library, set(), subjects)
    slides = core.propose(library, ["1", "2"], have=set(), history=[], judge=judge)
    assert not any(judge.refused(slide) for slide in slides)
    assert {Path(slide.wallpaper).stem for slide in slides} == {"beside", "other"}
    assert [slide.mirror for slide in slides] == [False, True]      # layout 2 stands on the right: over the face
    others = core.alternatives(judge, slides[0], "wallpaper", taken=slides)
    assert "full" not in {Path(slide.wallpaper).stem for slide in others}


CARD, CLOCK = ("card", (0.0, 0.0, 0.3, 0.5)), ("clock", (0.5, 0.0, 0.2, 0.3))


@pytest.mark.parametrize("boxes, wrong", [
    ([Box("face", 0.4, 0.6, 0.6, 0.9)], ""),
    ([Box("face", 0.2, 0.4, 0.4, 0.6)], "face"),                    # half under the card
    ([Box("face", 0.6, 0.1, 0.8, 0.4)], "face"),                    # under the clock
    ([Box("figure", 0.6, 0.1, 0.8, 0.9)], "clock"),
    ([Box("figure", 0.2, 0.4, 0.45, 0.9)], ""),                     # a corner of it under the card
    ([Box("figure", 0.05, 0.1, 0.25, 0.7)], "too little"),
    ([Box("figure", 0.02, 0.1, 0.05, 0.2)], ""),                    # a detail that is wholly hidden
    ([], "")])
def test_what_the_boxes_of_a_wallpaper_forbid(boxes, wrong):
    shown, why = verdict(boxes, [CARD, CLOCK], {"clock"})
    assert (wrong in why) if wrong else not why
    assert (shown > 0) == (not wrong)


def test_a_figure_may_not_look_out_on_both_sides_of_a_card():
    figure = Box("figure", 0.4, 0.0, 0.6, 1.0)
    assert not verdict([figure], [("card", (0.0, 0.7, 1.0, 0.3))], ())[1]
    assert "pieces" in verdict([figure], [("card", (0.0, 0.5, 1.0, 0.2))], ())[1]


def test_a_wallpaper_with_nobody_in_it_is_not_one_nobody_looked_at(tmp_path):
    subjects = _seen(tmp_path, empty=[], somebody=[Box("face", 0.1, 0.1, 0.2, 0.2)])
    subjects.save()
    again = Subjects(tmp_path / "subjects.json")
    (tmp_path / "new.png").write_bytes(b"new")
    assert again.of(tmp_path / "empty.png") == ()
    assert again.of(tmp_path / "somebody.png") == (Box("face", 0.1, 0.1, 0.2, 0.2),)
    assert again.of(tmp_path / "new.png") is None and again.of(tmp_path / "gone.png") is None
    moved = tmp_path / "elsewhere"
    moved.mkdir()
    (tmp_path / "somebody.png").rename(moved / "somebody.png")
    assert again.of(moved / "somebody.png")


def test_a_songs_cover_shows_whole_faces_or_none(library, tmp_path):
    whole, spread = Box("face", 0.7, 0.3, 0.8, 0.5), [Box("face", 0.05, 0.3, 0.15, 0.5), Box("face", 0.8, 0.3, 0.9, 0.5)]
    subjects = _seen(tmp_path, whole=[whole], spread=spread, cut=[Box("face", 0.4, 0.0, 0.6, 0.3)])
    picture = np.full((900, 1600, 3), 60, np.uint8)
    picture[270:450, 1120:1280] = 255                               # the face
    library.wallpapers = {}
    for name in ("spread", "cut", "whole"):
        path = str(tmp_path / f"{name}.png")
        Image.fromarray(picture).save(path)
        subjects.put(path, subjects.of(path) or {"whole": [whole], "spread": spread}.get(name, [Box("face", 0.4, 0.0, 0.6, 0.3)]))
        library.wallpapers[path] = _facts(path, _figure(0.4, 0.2, tint=ORANGE), size=(1600, 900))
    slide = core.Slide("elsewhere.png", "t-orange", "bubble", "p", "1")
    (cover,) = core.choose_covers(library, [slide], subjects)
    assert Path(cover.path).stem == "whole"
    square = np.asarray(Image.open(io.BytesIO(core.cover_picture(cover, subjects.of(cover.path)))).convert("L"))
    bright = (square > 200).sum() / square.size
    assert bright == pytest.approx(180 * 160 / 900 ** 2, rel=0.05)


def test_bars_are_proposed_only_where_no_other_mode_has_the_colours(library):
    orange = library.presets["bubble", "p"].colours
    library.presets["spectrum", "p"] = replace(library.presets["spectrum", "p"], colours=orange)
    library.presets["bubble", "p"] = replace(library.presets["bubble", "p"], scene=False)
    library.wallpapers = {name: wall for name, wall in library.wallpapers.items() if name.startswith("orange")}
    for seed in range(4):
        assert core.propose(library, ["1"], have=set(), history=[], seed=seed)[0].mode != "spectrum"


# -- the moment --------------------------------------------------------------------------------------------------------

RATE = 1000


@pytest.fixture
def recording(monkeypatch):
    """A minute of music whose every sample says which second it belongs to."""
    from tools.visualizer_replay import live_audio

    def recorded_pcm(_path, *, start=0.0, seconds=None):
        end = 60.0 if seconds is None else min(60.0, start + seconds)
        return np.arange(round((start - 0.05) * RATE), round(end * RATE), dtype=np.float32) / RATE, RATE

    monkeypatch.setattr(live_audio, "recorded_pcm", recorded_pcm)


@pytest.mark.parametrize("seconds", (3.0, 20.0, 41.5))
def test_the_music_runs_in_before_the_chosen_second_and_is_at_it_when_the_picture_is_taken(recording, seconds):
    samples, rate, lead = core.slide_music(Path("music.jsonl"), seconds)
    assert samples[round(lead * rate)] == pytest.approx(seconds, abs=0.01)
    run_in = showcase_previews.RUN_IN_S
    assert run_in - 0.1 < lead < run_in + showcase_previews.MARK_S + 0.1 and len(samples) / rate > lead + 3
    if seconds < run_in:                                            # the recording begins later than the run-in
        assert not samples[:round((run_in - seconds) * rate) - 60].any()


def test_a_moments_picture_and_its_slide_begin_the_music_at_the_same_place(recording, monkeypatch, tmp_path):
    from PIL import Image

    from tools import release_media

    @dataclass
    class Clip:
        frames: tuple

    drawn = []

    def capture_frames(_case, folder, *, clip, start_seconds, duration_ms, **_kwargs):
        folder.mkdir(parents=True)
        paths = []
        for second in range(duration_ms // 1000):
            drawn.append((clip.frames[0].timestamp_us / 1e6, clip.frames[0].timestamp_us / 1e6 + start_seconds + second))
            paths.append(folder / f"{second}.png")
            Image.new("RGB", (8, 8)).save(paths[-1])
        return paths

    frames = tuple(SimpleNamespace(timestamp_us=tick * 100_000) for tick in range(601))
    monkeypatch.setattr(release_media, "load_recording", lambda *_args, **_kwargs: Clip(frames))
    monkeypatch.setattr(release_media, "capture_frames", capture_frames)
    monkeypatch.setattr(showcase_previews, "cache_folder", lambda: tmp_path)
    (tmp_path / "preset.json").write_text("{}")
    case = SimpleNamespace(identity="bubble", variant="p", preset_file=tmp_path / "preset.json")
    wanted = [31.0, 32.0, 33.0, 34.0, 35.5]
    showcase_previews._captured(case, tmp_path / "work", Path("music.jsonl"), wanted, None)
    begins = {second: begin for begin, second in reversed(drawn)}
    for second in wanted:
        samples, rate, lead = core.slide_music(Path("music.jsonl"), second)
        assert showcase_previews.picture_path(case, "music", second).is_file()
        assert samples[round((lead - (second - begins[second])) * rate)] == pytest.approx(begins[second], abs=0.01)
        assert samples[0] == pytest.approx(begins[second], abs=0.1)


def test_the_music_begins_with_the_first_sound_a_session_hears_and_the_session_is_let_go(monkeypatch, tmp_path):
    from widgets.spotify_visualizer import engine_worker_link, runtime_controller

    class Controller:
        def publish_render_snapshot(self, logical, presentation, *, logical_revision):
            return logical, presentation, logical_revision

    def frame(captured):
        logical = SimpleNamespace(source_timestamp=captured)
        assert Controller().publish_render_snapshot(logical, "card", logical_revision=3) == (logical, "card", 3)

    monkeypatch.setattr(runtime_controller, "VisualizerRuntimeController", Controller)

    class Link:
        def start(self, playing, *, on_failed=None):
            return ("started", playing)

        def set_playing(self, playing, *, on_reply=None):
            return ("set", playing)

    monkeypatch.setattr(engine_worker_link, "EngineWorkerLink", Link)
    session = showcase_session.ShowcaseSession({"slides": []}, out=tmp_path, driver=None)
    session._note_when_the_music_begins()
    first = Link()
    assert first.start(False, on_failed=None) == ("started", False) and session._asked is None
    before = time.monotonic()
    frame(before)
    assert first.set_playing(True, on_reply=None) == ("set", True)
    for silent in (None, 0.0, before):                              # a frame of the time before, or without a sound
        frame(silent)
        assert session._music_began is None
    began = time.monotonic() + 0.4
    frame(began)
    first.set_playing(True)
    frame(began + 1.0)
    assert session._music_began == began
    gone = weakref.ref(first)
    del first
    assert gone() is None                                           # the display it belonged to can be replaced
    second = Link()
    second.start(True)
    assert session._player() is second and session._music_began is None      # its own first sound is still to come


def test_a_moment_that_has_passed_is_waited_for_when_it_comes_round_again():
    assert showcase_session.next_moment(114.0, 20.0, 100.0) == 114.0
    assert showcase_session.next_moment(114.0, 20.0, 114.5) == 134.0
    assert showcase_session.next_moment(114.0, 20.0, 155.0) == 174.0


def test_the_moments_offered_stand_round_the_chosen_one_and_inside_the_recording():
    middle = showcase_previews.moments_round(20.0, 120.0)
    assert 20.0 in middle and len(middle) == len(showcase_previews.STEPS) and min(middle) < 20.0 < max(middle)
    for seconds in (1.0, 119.0):
        row = showcase_previews.moments_round(seconds, 120.0)
        assert len(row) >= 6 and all(1.0 <= second <= 118.5 for second in row)


def test_a_moments_picture_has_the_shape_of_the_slides_visualizer(library, tmp_path, monkeypatch):
    monkeypatch.setattr(showcase_previews, "cache_folder", lambda: tmp_path)
    (tmp_path / "preset.json").write_text("{}")
    case = SimpleNamespace(identity="bubble", variant="p", preset_file=tmp_path / "preset.json")
    usual = tmp_path / "usual.png"
    library.presets["bubble", "p"] = replace(library.presets["bubble", "p"], case=case, picture=usual)
    upright = core.Slide("w.png", "t-blue", "bubble", "p", "1", seconds=31.0)          # 0.45 wide and 0.9 high of a display
    world = core.hero_world(library, upright)
    assert world.width / world.height == pytest.approx(8 / 9, abs=0.01)
    wide = core.hero_world(library, replace(upright, layout=core.WIDE))
    assert wide.width / wide.height == pytest.approx(16 / 9) and wide.height == pytest.approx(world.height)
    assert world.size()[1] == pytest.approx(0.9 * wide.size()[1], abs=2) and wide.size() == (2560, 1440)      # as they stand there
    assert core.moment_picture(library, upright) == usual
    showcase_previews.picture_path(case, "", 31.0).write_bytes(b"")                    # of that second, but a display's shape
    assert core.moment_picture(library, upright) == usual
    own = showcase_previews.picture_path(case, "", 31.0, world)
    own.write_bytes(b"")
    assert core.moment_picture(library, upright) == own
    assert showcase_previews.World.parse(str(showcase_previews.World(783.0, 1320.0, 3, 573))) == (783.0, 1320.0, 3, 573)
    for wanted in (world, showcase_previews.World(3420.0, 285.0, 0, 2502)):
        for width, height in (wanted.size(), showcase_previews.picture_size(wanted.size())):
            assert width / height == pytest.approx(wanted.width / wanted.height, rel=0.02)


def test_another_proposal_brings_other_wallpapers_of_the_same_colours(library, monkeypatch):
    orange = next(wall for name, wall in library.wallpapers.items() if name.startswith("orange"))
    blue = {name: wall for name, wall in library.wallpapers.items() if name.startswith("blue")}
    library.wallpapers = {f"orange{n}.png": replace(orange, path=f"orange{n}.png") for n in range(8)} | blue
    monkeypatch.setattr(core.Judge, "room", lambda self, _layout, _mirror: -0.04 * np.arange(len(self.walls)))      # each a little worse
    library.presets = {key: preset for key, preset in library.presets.items() if key[0] == "bubble"}
    library.themes = {key: theme for key, theme in library.themes.items() if key != "t-blue"}
    first = {core.propose(library, ["1"], have=set(), history=[], seed=seed)[0].wallpaper for seed in range(8)}
    assert len(first) >= 4 and all(name.startswith("orange") for name in first)


def test_the_last_shows_wallpapers_are_not_proposed_again(library):
    first = core.propose(library, ["1"], have=set(), history=[])[0]
    only_that = {"wallpaper": first.wallpaper, "theme": "", "mode": "", "preset": "", "layout": ""}
    history = [{"slides": [{"slide": only_that}]}]
    assert core.propose(library, ["1"], have=set(), history=history)[0].wallpaper != first.wallpaper


def test_of_presets_in_the_same_colours_display_wide_takes_the_one_that_draws_a_whole_scene(library):
    alike = library.presets["spectrum", "p"].colours
    library.presets = {key: replace(preset, colours=alike) for key, preset in library.presets.items()}
    for seed in range(12):
        slide = core.propose(library, [core.WIDE], have=set(), history=[], seed=seed)[0]
        assert library.presets[slide.mode, slide.preset].scene


def test_display_wide_the_toasts_edge_goes_with_the_picture_though_two_themes_are_alike_otherwise(library):
    amber = library.themes["t-orange"]
    library.themes = {"salmon": replace(amber, theme_id="salmon", border=(*BLUE, 255)), "amber": replace(amber, theme_id="amber")}
    (slide,) = core.propose(library, [core.WIDE], have=set(), history=[])
    assert (slide.mode, slide.theme) == ("bubble", "amber")


def _full(cards: int, shift: float = 0.0) -> dict:
    layout = _layout(0.02)
    names = ["weather", "media", "reddit", "gmail", "system_stats", "feeds_custom_1", "feeds_news_gaming", "feeds_news_tech",
             "achievement_pulse", "friend_pulse", "steam_progress", "games_you_follow"][:cards]
    for number, name in enumerate(names):
        layout["widgets"][name] = {"enabled": True}
        layout["custom_layout"]["displays"]["screen"][name] = {
            "card": {"rect": {"x": 0.5 + shift, "y": number / 20, "width": 0.2, "height": 0.04}}}
    layout["widgets"]["clock2"] = {"enabled": False}
    layout["custom_layout"]["displays"]["screen"]["clock2"] = {"card": {"rect": {"x": 0, "y": 0, "width": 0.1, "height": 0.1}}}
    return layout


def test_a_show_opens_with_an_arrangement_that_reads_and_not_with_the_fullest(library, monkeypatch):
    import random

    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    library.slots = {"1": _full(12), "2": _full(4), "3": _full(5), "4": _full(5), "5": _full(3, 0.1)}
    for seed in range(12):
        order = [slot for slot in core.default_layouts(library, 6, random.Random(seed)) if slot != core.WIDE]
        assert set(order[:3]) in ({"2", "5", "3"}, {"2", "5", "4"})             # 3 and 4 are alike: one of them waits
        assert "1" in order[3:]
    library.slots = {"1": _full(11), "2": _full(10)}                            # none of them reads: still not the fullest
    assert {core.default_layouts(library, 2, random.Random(seed))[0] for seed in range(12)} == {"2"}


def test_the_time_zone_is_never_shown(library):
    library.slots["1"]["widgets"]["clock"] = {"enabled": True, "show_timezone": True}
    cards = core.arrange(library, "1", "bubble", mirror=False, have=set()).payload["widgets"]
    assert [cards[clock]["show_timezone"] for clock in core.CLOCKS] == [False] * 3
    assert library.slots["1"]["widgets"]["clock"]["show_timezone"]              # the operator's own stays as it is


def test_one_part_is_swapped_and_the_rest_stays_as_it_was(library):
    slides = core.propose(library, ["1", "2"], have=set(), history=[])
    judge = core.Judge(library, set())
    for part, names in (("wallpaper", {"wallpaper"}), ("theme", {"theme"}), ("preset", {"mode", "preset"}),
                        ("layout", {"layout", "mirror"})):
        found = core.alternatives(judge, slides[0], part, taken=slides)
        assert found and slides[0] not in found
        for other in found:
            assert {name for name, value in vars(other).items() if value != getattr(slides[0], name)} <= names
            if part != "layout":                             # a saved arrangement may stand in a show twice
                assert any(getattr(other, name) != getattr(slides[1], name) for name in names)


def test_a_preset_that_was_only_renumbered_is_not_new():
    released = [("bubble", "preset_1_deep"), ("bubble", "preset_2_calm")]
    now = [("bubble", "preset_1_new"), ("bubble", "preset_2_deep"), ("bubble", "preset_3_calm"), ("sphere", "preset_1_deep")]
    assert core.new_since(now, released) == [("bubble", "preset_1_new"), ("sphere", "preset_1_deep")]


# -- what is refused ---------------------------------------------------------------------------------------------------

def test_what_a_slide_lacks_is_named_before_a_run_is_spent(library, tmp_path, monkeypatch):
    gone = tmp_path / "gone.jpg"
    music = tmp_path / "music.jsonl"
    music.write_text("".join(json.dumps({"timestamp_us": round(second * 1e6)}) + "\n" for second in range(61)))
    monkeypatch.setattr(showcase_previews, "recordings", lambda: {showcase_previews.DEFAULT_RECORDING: music})
    slide = core.Slide(str(gone), "t-blue", "bubble", "p", "1")
    with pytest.raises(core.ShowcaseError, match="slide 1.*gone.jpg"):
        core.check_slides(library, [slide])
    Image.new("RGB", (8, 8)).save(gone)
    core.check_slides(library, [slide])
    with pytest.raises(core.ShowcaseError, match="no recording lost"):
        core.check_slides(library, [replace(slide, recording="lost")])
    with pytest.raises(core.ShowcaseError, match="60 s long"):
        core.check_slides(library, [slide, replace(slide, seconds=75.0)])


@pytest.fixture
def stills(tmp_path):
    chance = np.random.default_rng(0)
    folder = tmp_path / "show"
    folder.mkdir()
    for number in range(2):
        clouds = Image.fromarray(chance.integers(0, 256, (36, 64, 3), dtype=np.uint8)).resize((640, 360), Image.BICUBIC)
        grain = chance.normal(0, 5, (360, 640, 3))
        Image.fromarray(np.clip(np.asarray(clouds) + grain, 0, 255).astype(np.uint8)).save(folder / f"{number}.png")
    return folder, sorted(folder.glob("*.png"))


def test_the_finished_picture_keeps_under_its_limit(stills):
    folder, files = stills
    free = core.make_webp(folder, files, hold_ms=400, fade_ms=200, notify=lambda _text: None).stat().st_size
    limit = free // 2
    picture = core.make_webp(folder, files, hold_ms=400, fade_ms=200, limit=limit, notify=lambda _text: None)
    assert 0 < picture.stat().st_size <= limit
    assert picture.name in core.image_line(picture)


def test_every_slide_fades_into_the_next_and_the_last_into_the_first_with_few_pictures(stills):
    folder, files = stills
    files = files + [folder / "third.png"]
    Image.open(files[0]).rotate(180).save(files[2])
    shown, held = [], []
    with Image.open(core.make_webp(folder, files, hold_ms=1000, notify=lambda _text: None)) as film:
        for number in range(film.n_frames):
            film.seek(number)
            film.load()
            shown.append(np.asarray(film.convert("RGB"), dtype=np.float32))
            held.append(film.info["duration"])
    slides = [number for number, duration in enumerate(held) if duration == 1000]
    fades = [slides[1] - slides[0] - 1, slides[2] - slides[1] - 1, len(shown) - slides[2] - 1]
    assert len(slides) == 3 and fades == [fades[0]] * 3 and 1 <= fades[0] <= 4

    def apart(one, other):
        return float(np.abs(shown[one] - shown[other]).mean())
    assert max(apart(-1, 0), apart(-1, slides[2])) < apart(slides[2], 0)


def test_a_show_is_finished_while_its_lines_go_to_a_file_that_knows_no_arrows(stills, monkeypatch):
    folder, files = stills
    (folder / "slides").mkdir()
    for path in files:
        path.replace(folder / "slides" / path.name)
    written = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(written, encoding="cp1252"))
    assert core.main(["webp", "--show", str(folder), "--hold-ms", "1000"]) == 0
    sys.stdout.flush()
    assert "<img " in written.getvalue().decode("utf-8") and list(folder.glob("*.webp"))


def test_a_picture_that_cannot_fit_is_told_and_leaves_nothing(stills):
    folder, files = stills
    with pytest.raises(core.ShowcaseError, match="size cap"):
        core.make_webp(folder, files, hold_ms=400, fade_ms=2000, limit=100_000, notify=lambda _text: None)
    assert not list(folder.glob("*.webp"))
    with pytest.raises(core.ShowcaseError, match="lost.png"):
        core.make_webp(folder, [folder / "lost.png", *files], notify=lambda _text: None)


def test_the_library_reads_the_profile_without_touching_it(tmp_path):
    profile = tmp_path / "Roaming" / "SRPSS_Dashboard"
    profile.mkdir(parents=True)
    (profile / "settings_v3.json").write_text(json.dumps({"snapshot": {}}), encoding="utf-8")
    before = {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in Path(tmp_path).rglob("*") if path.is_file()}

    library = core.Library(appdata=tmp_path / "Roaming", notify=lambda _text: None)

    assert library.themes and library.presets
    assert {path: (path.stat().st_mtime_ns, path.read_bytes())
            for path in Path(tmp_path).rglob("*") if path.is_file()} == before
