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
from tools.showcase_subjects import Box, Subjects, covered_share, verdict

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

    return {"widgets": {"spotify_visualizer": {"enabled": True, "mode": "bubble"}, "steam": {"enabled": True}},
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
        "digital": {"rect": {"x": 0.6, "y": 0.5, "width": 0.1, "height": 0.1}}}
    for overrides, left in (({}, 0.8), ({"screen": "digital"}, 0.6), ({"another": "digital"}, 0.8)):
        layout["widgets"]["clock"] = {"enabled": True, "display_mode": "analog", "display_mode_overrides": overrides}
        rects = dict(core.arrange(library, "1", "bubble", mirror=False, have=set()).rects)
        assert rects["clock"][0] == left


def test_an_arrangement_is_mirrored_away_from_the_figure(library):
    slides = core.propose(library, ["1", "2"], have=set(), history=[])
    assert {slide.layout: slide.mirror for slide in slides} == {"1": True, "2": False}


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
    assert {slide.layout: slide.mirror for slide in slides} == {"1": False, "2": True}     # 2 stands on the right: over the face
    others = core.alternatives(judge, slides[0], "wallpaper", taken=slides)
    assert "full" not in {Path(slide.wallpaper).stem for slide in others}


CARD, CLOCK = ("card", (0.0, 0.0, 0.3, 0.5)), ("clock", (0.5, 0.0, 0.2, 0.3))


@pytest.mark.parametrize("boxes, wrong", [
    ([Box("writing", 0.0, 0.0, 0.2, 0.3)], ""),                     # nobody misses it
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


def test_somebody_small_may_stand_behind_a_card_but_not_behind_bars_one_sees_through(library, tmp_path):
    small, cards = Box("figure", 0.1, 0.3, 0.16, 0.45), [("spotify_visualizer", (0.0, 0.2, 0.4, 0.4)), ("card", (0.6, 0.2, 0.3, 0.4))]
    assert not verdict([small], cards, ())[1]
    assert "too little" in verdict([small], cards, (), core.GLASS)[1]
    assert not verdict([replace(small, left=0.65, right=0.71)], cards, (), core.GLASS)[1]     # behind the other card

    subjects = _seen(tmp_path, sits=[replace(small, left=0.2, right=0.26)])
    path = str(tmp_path / "sits.png")
    library.wallpapers = {path: _facts(path, _figure(0.2, 0.2, tint=ORANGE))}
    judge = core.Judge(library, set(), subjects)
    assert library.presets["bubble", "p"].scene and not library.presets["sphere", "p"].scene
    behind = [core.Slide(path, "t-orange", mode, "p", "1") for mode in ("bubble", "sphere")]
    assert [judge.refused(slide) for slide in behind] == [False, True]
    worth = judge.worth("1", False)[0, 0]
    modes = [preset.mode for preset in judge.presets]
    assert worth[modes.index("bubble")] - worth[modes.index("sphere")] > core.REFUSED / 2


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


def test_a_show_gives_no_mode_more_than_two_slides_while_another_has_one_left(library):
    """Also where every wallpaper asks for that one mode's colours; with nothing else left it is used again."""
    orange = library.presets["bubble", "p"]
    for variant in "qrst":
        library.presets["bubble", variant] = replace(orange, variant=variant)
    library.wallpapers = {name: wall for name, wall in library.wallpapers.items() if name.startswith("orange")}
    for seed in range(3):
        modes = [slide.mode for slide in core.propose(library, ["1"] * 4, have=set(), history=[], seed=seed)]
        assert modes.count("bubble") <= core.MODE_SLIDES, modes
    for key in [key for key in library.presets if key[0] != "bubble"]:
        del library.presets[key]
    assert [slide.mode for slide in core.propose(library, ["1"] * 3, have=set(), history=[], seed=0)] == ["bubble"] * 3


def test_a_show_does_not_start_the_profiles_own_visualizer(tmp_path):
    """It would run for a second only, and five runs that began in Concrete Rain ended at the first slide's reload."""
    arguments = core._run_arguments(tmp_path / "plan.json", tmp_path, tmp_path / "run", 60.0, tmp_path)
    assert "--setting=widgets.spotify_visualizer.enabled=false" in arguments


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
    monkeypatch.setattr(core.Judge, "room", lambda self, _layout, _mirror, _glass=(): -0.04 * np.arange(len(self.walls)))      # each a little worse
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


def test_a_layout_whose_visualizer_is_hardly_seen_is_only_used_when_it_is_chosen(library):
    import random

    small = _layout(0.02)
    small["custom_layout"]["displays"]["screen"]["spotify_visualizer"]["card"]["rect"].update(width=0.1, height=0.35)
    library.slots = {"1": _layout(0.02), "2": _layout(0.53), "3": small}
    assert "3" not in {slot for seed in range(8) for slot in core.default_layouts(library, 12, random.Random(seed))}
    library.slots = {"3": small}                                                # better a small one than none
    assert "3" in core.default_layouts(library, 4, random.Random(0))


def _shaped(library, width: float, height: float) -> None:
    library.slots["1"]["custom_layout"]["displays"]["screen"]["spotify_visualizer"]["card"]["rect"].update(
        x=0.02, width=width, height=height)


def test_a_figure_that_stands_alone_gets_a_place_of_its_own_shape(library):
    """The sphere has the colours; in a place as wide as the display it would be a dot in an empty card."""
    library.wallpapers = {name: wall for name, wall in library.wallpapers.items() if name.startswith("teal")}
    library.presets["sphere", "p"] = replace(library.presets["sphere", "p"], figure=1.0)
    for (width, height), stands in (((0.3, 0.5), True), ((0.9, 0.2), False), ((0.06, 0.9), False)):
        _shaped(library, width, height)
        (slide,) = core.propose(library, ["1"], have=set(), history=[])
        assert (slide.mode == "sphere") == stands, (width, height)


def _look(colours, small: bool = False, seconds: float = 20.0, why: str = "") -> core.Look:
    return core.Look(seconds, why, small, colours)


def test_the_colours_a_preset_shows_in_its_card_decide_and_not_those_of_its_usual_picture(library):
    library.wallpapers = {name: wall for name, wall in library.wallpapers.items() if name.startswith("orange")}
    library.presets["spectrum", "p"] = replace(library.presets["spectrum", "p"], colours=_plain((150, 70, 30)))
    assert core.propose(library, ["1"], have=set(), history=[])[0].mode == "bubble"
    seen: list[str] = []

    def look(slide):                                         # the bubbles come out blue at that second
        seen.append(slide.mode)
        return _look(_plain(BLUE if slide.mode == "bubble" else ORANGE))

    (slide,) = core.propose(library, ["1"], have=set(), history=[], look=look)
    assert slide.mode != "bubble" and slide.mode in seen and len(seen) == len(set(seen))


def test_a_preset_that_is_seen_to_stand_small_or_cannot_be_drawn_is_not_proposed(library):
    first = core.propose(library, ["1"], have=set(), history=[])[0].mode
    for answer in (_look(library.presets[first, "p"].colours, small=True), None):
        (slide,) = core.propose(library, ["1"], have=set(), history=[],
                                look=lambda slide: answer if slide.mode == first else _look(library.presets[slide.mode, "p"].colours))
        assert slide.mode != first


def test_colours_that_go_round_with_the_clock_are_not_proposed(library):
    first = core.propose(library, ["1"], have=set(), history=[])[0].mode
    library.presets[first, "p"] = replace(library.presets[first, "p"], wanders=True)
    assert core.propose(library, ["1"], have=set(), history=[])[0].mode != first
    assert core._wanders({"a": [{"bubble_rainbow_enabled": True}]}) and not core._wanders({"a": {"bubble_rainbow_enabled": False}})


@pytest.fixture
def drawn(library, monkeypatch, tmp_path):
    """The library's bubbles as pictures the test draws: {second: grey, 0 to 255}, 90 where it says nothing."""
    monkeypatch.setattr(showcase_previews, "cache_folder", lambda: tmp_path / "previews")
    monkeypatch.setattr(showcase_previews, "recording_path", lambda _name="": tmp_path / "usual.jsonl")
    monkeypatch.setattr(showcase_previews, "recording_seconds", lambda _path: 120.0)
    (tmp_path / "preset.json").write_text("{}")
    (tmp_path / "previews").mkdir()
    case = SimpleNamespace(identity="bubble", variant="p", preset_file=tmp_path / "preset.json")
    library.presets = {("bubble", "p"): replace(library.presets["bubble", "p"], case=case)}
    levels: dict[float, int] = {}
    drawings: list[tuple] = []

    def draw(preset, recording, seconds, world):
        drawings.append(tuple(seconds))
        for second in seconds:
            picture = np.zeros((90, 160, 3), dtype=np.uint8)
            picture[:, ::2] = levels.get(second, 90)
            picture[:, 1::2] = np.array(ORANGE) if second not in levels else levels[second]
            Image.fromarray(picture).save(showcase_previews.picture_path(preset.case, recording, second, world))

    return SimpleNamespace(library=library, levels=levels, drawings=drawings, look=core.Looks(library, draw))


def test_what_a_preset_draws_may_not_be_lost_in_its_card(drawn, monkeypatch):
    slide = core.Slide("w.png", "t-orange", "bubble", "p", "1")

    def small(across: float, down: float, *, figure: float) -> bool:
        monkeypatch.setattr(showcase_previews, "figure_box", lambda _picture: (across, down))
        drawn.library.presets["bubble", "p"] = replace(drawn.library.presets["bubble", "p"], figure=figure)
        return drawn.look(slide).small

    assert not small(0.5, 0.4, figure=1.0) and small(0.5, 0.2, figure=1.0) and small(0.1, 0.6, figure=1.0)
    assert not small(0.9, 0.4, figure=0.0)
    assert small(0.35, 0.95, figure=0.0)                     # a line that stands in the middle third of its card


def test_a_proposal_takes_another_second_only_where_the_usual_one_is_spoilt_and_says_so(drawn):
    def proposed():
        return core.propose(drawn.library, ["1"], have=set(), history=[], look=drawn.look)[0]

    slide = proposed()
    assert (slide.seconds, slide.moved) == (20.0, "") and len(drawn.drawings) == 1
    assert proposed() == slide and len(drawn.drawings) == 1                     # looked at once, then kept
    for spoilt, seconds, why in (({20.0: 255}, (19.0, 21.0), "blown out"), ({20.0: 3, 19.0: 3, 21.0: 255}, (18.0, 22.0), "empty")):
        for path in showcase_previews.cache_folder().glob("*.png"):
            path.unlink()
        drawn.levels.clear()
        drawn.levels.update(spoilt)
        slide = proposed()
        assert slide.seconds in seconds and why in slide.moved


def test_a_thing_before_the_lens_covers_the_view_at_its_own_second_only(tmp_path):
    rows, columns = np.indices((180, 320))

    def pictures(name, draw):
        paths = {float(second): tmp_path / f"{name}{second}.png" for second in range(16, 24)}
        for second, path in paths.items():
            picture = np.full((180, 320, 3), (40, 30, 110), dtype=np.uint8)
            picture[draw(second)] = (150, 120, 230)
            Image.fromarray(picture).save(path)
        return showcase_previews.faults(paths)

    def ring(row, column, radius):
        return np.abs(np.hypot(rows - row, columns - column) - radius) < 8

    small = pictures("small", lambda second: ring(90, 20 * (second - 15), 20))
    large = pictures("large", lambda second: ring(150, 90, 85) if second == 20 else ring(90, 20 * (second - 15), 20))
    curve = pictures("curve", lambda second: np.abs(rows - 90 - 60 * np.sin(columns / 30 + second)) < 14)      # never where it was
    assert not any(small.values()) and not any(curve.values())
    assert [second for second, why in large.items() if why] == [20.0] and large[20.0] == "covered"


def test_a_second_that_was_taken_for_one_preset_does_not_stay_with_the_next(library):
    moved = core.Slide("w.png", "t", "bubble", "p", "1", seconds=23.0, moved="blown out")
    assert (moved.showing("sphere", "p").seconds, moved.showing("sphere", "p").moved) == (showcase_previews.SECONDS, "")
    by_hand = replace(moved, moved="")
    assert by_hand.showing("sphere", "p").seconds == 23.0                       # the operator's own second stays


# -- the order of a show, and what stays away from a slide -------------------------------------------------------------

def test_a_show_opens_strong_ends_display_wide_and_has_no_two_of_a_kind_side_by_side(library, monkeypatch):
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    library.slots = {"1": _full(4), "2": _full(5), "3": _full(12)}
    rows = [("bubble", "3", 9.0), ("bubble", "1", 8.0), ("bubble", "2", 7.0), ("sphere", "1", 6.0), ("sphere", "2", 5.0),
            ("bubble", core.WIDE, 1.0), ("devcurve", core.WIDE, 2.0), ("shockwave_grid", core.WIDE, 0.5), ("devcurve", "1", 4.0)]
    slides = [core.Slide(f"{n}.png", f"t{n}", mode, "p", layout) for n, (mode, layout, _worth) in enumerate(rows)]
    show = core.in_order(library, slides, [worth for _mode, _layout, worth in rows])

    assert sorted(show, key=slides.index) == slides
    assert show[0] == slides[1]                              # the strongest is the fullest: the next one opens
    assert show[-1] == slides[6]                             # the best of the display-wide ones
    for one, other in zip(show, show[1:]):
        assert one.mode != other.mode and not (one.wide and other.wide) and one.layout != other.layout


def test_an_arrangement_saved_twice_does_not_stand_beside_itself(library, monkeypatch):
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    library.slots = {"1": _full(4), "5": _full(4, 0.01), "2": _full(4, 0.1), "3": _full(5)}
    assert core.alike(library, "1", "5") and not any(core.alike(library, "1", other) for other in ("2", "3", core.WIDE))
    slides = [core.Slide(f"{n}.png", "t", mode, "p", layout) for n, (mode, layout) in enumerate(
        [("bubble", "1"), ("sphere", "5"), ("devcurve", "2")])]
    assert [slide.layout for slide in core.in_order(library, slides, [3.0, 2.0, 1.0])] == ["1", "2", "5"]


def test_a_show_plays_no_song_twice_while_there_are_others():
    slides = [core.Slide("w.png", "t", "bubble", "p", "1", song=song) for song in (3, 1, 3, 4, 1)]
    assert core.songs_of(slides, 6) == [3, 1, 4, 5, 2]       # its own where no earlier slide has it, else the next free one
    assert set(core.songs_of(slides, 4)) == {0, 1, 2, 3}     # more slides than songs: every one is heard


def test_where_a_kind_cannot_be_kept_apart_the_show_still_has_every_slide(library):
    slides = [core.Slide(f"{n}.png", "t", "bubble", "p", "1") for n in range(4)] + [core.Slide("w.png", "t", "bubble", "p", core.WIDE)]
    show = core.in_order(library, slides, [1.0, 2.0, 3.0, 4.0, 5.0])
    assert [slide.wallpaper for slide in show] == ["3.png", "2.png", "1.png", "0.png", "w.png"]


def test_a_wallpaper_with_writing_is_never_proposed_but_can_be_chosen(library, tmp_path):
    address, nobody = [Box("writing", 0.8, 0.95, 1.0, 1.0)], []
    subjects = _seen(tmp_path, signed=address, clean=nobody)
    signed, clean = (str(tmp_path / f"{name}.png") for name in ("signed", "clean"))
    library.wallpapers = {signed: _facts(signed, _figure(0.2, 0.2, tint=ORANGE)), clean: _facts(clean, _figure(0.2, 0.2, tint=BLUE))}
    library.presets = {("bubble", "p"): library.presets["bubble", "p"]}                  # orange: the signed one matches
    judge = core.Judge(library, set(), subjects)
    for seed in range(6):
        (slide,) = core.propose(library, ["1"], have=set(), history=[], judge=judge, seed=seed)
        assert slide.wallpaper == clean
    assert [other.wallpaper for other in core.alternatives(judge, slide, "wallpaper")] == [signed]
    subjects.put(signed, nobody)                             # its writing was marked by mistake
    judge.redraw()
    assert core.propose(library, ["1"], have=set(), history=[], judge=judge)[0].wallpaper == signed


def test_a_wallpaper_nobody_has_looked_at_is_the_last_choice(library, tmp_path):
    subjects = _seen(tmp_path, clean=[], face=[Box("face", 0.0, 0.0, 1.0, 1.0)])
    new, clean, face = (str(tmp_path / f"{name}.png") for name in ("new", "clean", "face"))
    Path(new).write_bytes(b"new")
    facts = {new: _facts(new, _figure(0.2, 0.2, tint=ORANGE)), clean: _facts(clean, _figure(0.2, 0.2, tint=BLUE)),
             face: _facts(face, _figure(0.2, 0.2, tint=ORANGE))}
    library.presets = {("bubble", "p"): library.presets["bubble", "p"]}                  # orange: the new one matches
    for there, taken in (((new, clean), clean), ((new, face), new)):
        library.wallpapers = {path: facts[path] for path in there}
        for seed in range(6):
            (slide,) = core.propose(library, ["1"], have=set(), history=[], judge=core.Judge(library, set(), subjects), seed=seed)
            assert slide.wallpaper == taken


@pytest.fixture
def crowded(library, monkeypatch, tmp_path):
    """One layout of twelve cards and the player, over a wallpaper whose figure stands where two of them lie."""
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    layout = _layout(0.02)
    places = layout["custom_layout"]["displays"]["screen"]
    places["spotify_visualizer"]["card"]["rect"].update(x=0.0, y=0.0, width=0.3, height=0.3)
    names = ["media", "weather", "gmail", "system_stats", "achievement_pulse", "friend_pulse", "steam_progress",
             "abandonment_issues", "clock"]
    for number, name in enumerate(names):
        layout["widgets"][name] = {"enabled": True}
        places[name] = {"default": {"rect": {"x": 0.33 + 0.22 * (number % 3), "y": 0.32 * (number // 3), "width": 0.2, "height": 0.3}}}
    library.slots = {"1": layout}
    figure = Box("figure", 0.56, 0.0, 0.74, 0.94)            # behind the middle column
    subjects = _seen(tmp_path, stands=[figure], empty=[])
    library.wallpapers = {path: _facts(path, _figure(0.6, 0.2, tint=ORANGE)) for path in (
        str(tmp_path / f"{name}.png") for name in ("stands", "empty"))}
    return SimpleNamespace(library=library, judge=core.Judge(library, set(), subjects), figure=figure,
                           slide=core.Slide(str(tmp_path / "stands.png"), "t-orange", "bubble", "p", "1"))


def test_cards_are_left_out_until_the_subject_breathes(crowded, monkeypatch):
    monkeypatch.setattr(core, "CROWDED", 1.0)
    assert crowded.judge.refused(crowded.slide)
    without = core.leave_out(crowded.judge, crowded.slide)
    assert set(without) <= {"weather", "achievement_pulse", "abandonment_issues"} and len(without) >= 2      # the middle column
    slide = replace(crowded.slide, without=without)
    rects = crowded.judge.arrangement(slide).rects
    assert not crowded.judge.refused(slide) and not {card for card, _rect in rects} & set(without)
    assert verdict([crowded.figure], rects, core.SEE_THROUGH)[0] >= core.BREATHES
    assert "media" in dict(rects) and "clock" in dict(rects)
    payload = crowded.judge.arrangement(slide).payload["widgets"]
    assert not any(payload[card]["enabled"] for card in without)

    calm = replace(crowded.slide, wallpaper=crowded.slide.wallpaper.replace("stands", "empty"))
    everything = covered_share(rect for _card, rect in crowded.judge.arrangement(calm).rects)
    monkeypatch.setattr(core, "CROWDED", everything + 0.01)
    assert core.leave_out(crowded.judge, calm) == ()
    monkeypatch.setattr(core, "CROWDED", everything - 0.05)
    assert len(core.leave_out(crowded.judge, calm)) == 1
    monkeypatch.setattr(core, "READABLE_CARDS", 6)
    assert len(core.leave_out(crowded.judge, calm)) == 4


def test_cards_left_out_for_one_wallpaper_come_back_for_the_next_and_the_operators_own_choice_stays(crowded, monkeypatch):
    monkeypatch.setattr(core, "CROWDED", 1.0)
    judge, slide = crowded.judge, replace(crowded.slide, without=core.leave_out(crowded.judge, crowded.slide))
    assert slide.without and [other.without for other in core.alternatives(judge, slide, "wallpaper")] == [()]
    by_hand = replace(slide, without=("gmail",))
    assert [other.without for other in core.alternatives(judge, by_hand, "wallpaper")] == [("gmail",)]
    one_more_or_less = core.alternatives(judge, by_hand, "cards")
    assert one_more_or_less[0].without == () and all(len(other.without) == 2 for other in one_more_or_less[1:])
    assert {card for other in one_more_or_less[1:] for card in other.without} == {
        card for card in crowded.library.slots["1"]["widgets"] if card not in ("spotify_visualizer", "steam")}


def test_nothing_takes_the_place_of_a_card_that_is_left_out(library, monkeypatch):
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    layout = _layout(0.02)
    layout["widgets"]["feeds_news_world"] = {"enabled": True}
    layout["custom_layout"]["displays"]["screen"]["feeds_news_world"] = {"default": {
        "rect": {"x": 0.6, "y": 0.1, "width": 0.2, "height": 0.3}, "size_payload": {"_custom_resize_scale": 0.5}}}
    library.slots["1"] = layout
    whole = core.arrange(library, "1", "bubble", mirror=False, have={"feeds_custom_1"})
    assert [card for card, _rect in whole.rects] == ["spotify_visualizer", "feeds_custom_1"]
    assert whole.stands_for == {"feeds_custom_1": "feeds_news_world"}
    assert whole.authored("feeds_custom_1")[2:] == (0.4, 0.6)                   # made half as large by hand, its rows too
    less = core.arrange(library, "1", "bubble", mirror=False, have={"feeds_custom_1"}, without=("feeds_news_world",))
    assert [card for card, _rect in less.rects] == ["spotify_visualizer"]

    layout["widgets"]["feeds_custom_1"] = {"enabled": True}  # a card of the layout's own that the operator took away
    layout["custom_layout"]["displays"]["screen"]["feeds_custom_1"] = {"default": {
        "rect": {"x": 0.6, "y": 0.6, "width": 0.2, "height": 0.3}}}
    less = core.arrange(library, "1", "bubble", mirror=False, have={"feeds_custom_1"}, without=("feeds_custom_1",))
    assert [card for card, _rect in less.rects] == ["spotify_visualizer"]


def test_a_slide_comes_back_from_a_file_as_it_was():
    slide = core.Slide("w.png", "t", "bubble", "p", "1", seconds=23.0, moved="covered", without=("gmail", "reddit"))
    again = core.Slide.from_json(json.loads(json.dumps(core.dataclasses.asdict(slide))))
    assert again == slide and hash(again) == hash(slide)


def test_the_time_zone_is_never_shown(library):
    library.slots["1"]["widgets"]["clock"] = {"enabled": True, "show_timezone": True}
    cards = core.arrange(library, "1", "bubble", mirror=False, have=set()).payload["widgets"]
    assert [cards[clock]["show_timezone"] for clock in core.CLOCKS] == [False] * 3
    assert library.slots["1"]["widgets"]["clock"]["show_timezone"]              # the operator's own stays as it is


def test_one_part_is_swapped_and_the_rest_stays_as_it_was(library):
    slides = core.propose(library, ["1", "2"], have=set(), history=[])
    judge = core.Judge(library, set())
    for part, names in (("wallpaper", {"wallpaper"}), ("theme", {"theme"}), ("preset", {"mode", "preset"}),
                        ("layout", {"layout", "mirror", "without"})):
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


class _App:
    """The engine as far as a slide asks it: which wallpaper is up, whether a transition runs, and to show the next."""

    def __init__(self, shown: str) -> None:
        self.display_manager = SimpleNamespace(current_images={1: shown}, has_running_transition=lambda: self.running)
        self.running, self.asked = False, 0

    def _show_next_image(self, *, origin: str) -> bool:
        self.asked += 1
        return True


def _session(tmp_path, monkeypatch, slides):
    """A session whose timers are kept in a list instead of running."""
    session = showcase_session.ShowcaseSession({"slides": [{"wallpaper": "mine.jpg"}] * slides}, out=tmp_path, driver=None)
    waiting: list = []
    monkeypatch.setattr(session, "_after", lambda seconds, action: waiting.append((seconds, action)))
    monkeypatch.setattr(session, "_end", lambda: setattr(session, "_done", True))
    session.index = 0
    return session, waiting


def test_a_scene_that_is_back_before_its_music_waits_for_the_first_sound(tmp_path, monkeypatch):
    session, waiting = _session(tmp_path, monkeypatch, 2)
    session._on_reveal(_App("mine.jpg"))                         # nothing may be raised into the app's own reveal
    assert session._music_began is None and session.failure is None
    waiting.pop()[1]()                                           # still no sound: it asks again
    assert waiting and not session._done
    session._lead_s, session._loop_s, session._music_began = 1.0, 20.0, time.monotonic()
    waiting.pop()[1]()
    assert waiting.pop()[1] == session._grab_when_full


def test_no_picture_is_taken_before_the_slides_own_wallpaper_stands_still(tmp_path, monkeypatch):
    session, waiting = _session(tmp_path, monkeypatch, 2)
    session._lead_s, session._loop_s, session._music_began = 1.0, 20.0, time.monotonic()
    app = _App("the_last_slides.jpg")
    session._on_reveal(app)
    waiting.pop()[1]()
    assert app.asked == 1                                        # asked for once, not at every look
    app.running, app.display_manager.current_images[1] = True, "mine.jpg"
    waiting.pop()[1]()
    assert len(waiting) == 1 and waiting[-1][1] != session._grab_when_full
    app.running = False
    waiting.pop()[1]()
    assert waiting.pop()[1] == session._grab_when_full


def test_one_failed_slide_costs_itself_and_two_in_a_row_end_the_show(tmp_path, monkeypatch):
    session, waiting = _session(tmp_path, monkeypatch, 4)
    session._guarded(session._never_revealed)
    assert not session._done and waiting.pop()[1] == session._next_slide
    session.results.append({"slide": 1, "ok": True})
    session._guarded(lambda: session._never_ready(True))
    assert not session._done
    session._guarded(session._never_revealed)
    assert session._done and [row["ok"] for row in session.results] == [False, True, False, False]


def test_every_slide_plays_a_real_song_of_its_own_whose_cover_suits_it(library, tmp_path):
    def song(name: str, artist: str, colour: tuple) -> dict:
        Image.new("RGB", (300, 300), colour).save(tmp_path / f"{name}.png")
        return {"title": name, "artist": artist, "album": "x", "seconds": 200, "at": 0.4,
                "cover_file": str(tmp_path / f"{name}.png")}

    slide = core.propose(library, ["wide"], have=set(), seed=1)[0]
    songs = [song("grey", "A", (90, 90, 90)), song("red", "B", (220, 30, 20)), song("blue", "C", (20, 60, 220)),
             song("blue2", "C", (20, 60, 220))]
    near = library.presets[slide.mode, slide.preset].colours or library.themes[slide.theme].colours
    best = max(songs, key=lambda row: match.agreement(match.picture_colours(row["cover_file"], 0), near))
    dealt = core.deal_songs(library, [slide] * 3, songs)
    assert dealt[0]["title"] == best["title"]
    assert {row["artist"] for row in dealt} == {"A", "B", "C"}               # everyone once before anyone twice
    assert len({row["title"] for row in core.deal_songs(library, [slide] * 4, songs)}) == 4
    assert core.deal_songs(library, [slide] * 5, songs) is None              # too few: the made-up ones, and it is told


def test_no_card_lies_on_the_visualizer_or_on_another_card(library, monkeypatch):
    from core.settings import capability_activation

    monkeypatch.setattr(capability_activation, "is_widget_family_effective", lambda _widgets, _family: True)
    layout = library.slots["1"]                               # its Visualizer stands from 0.02 to 0.47
    places = layout["custom_layout"]["displays"]["screen"]
    for card, x, y in (("weather", 0.40, 0.1), ("media", 0.5, 0.1), ("gmail", 0.5, 0.35), ("system_stats", 0.5, 0.45),
                       ("friend_pulse", 0.471, 0.7)):
        layout["widgets"][card] = {"enabled": True}
        places[card] = {"default": {"rect": {"x": x, "y": y, "width": 0.2, "height": 0.2}}}
    for mirror in (False, True):
        laid = core.arrange(library, "1", "bubble", mirror=mirror, have=set())
        assert laid.in_the_way == ("weather", "system_stats")            # one on the Visualizer; one of two on each other
        assert {card for card, _rect in laid.rects} == {"spotify_visualizer", "media", "gmail", "friend_pulse"}
        assert [laid.payload["widgets"][card]["enabled"] for card in ("weather", "system_stats", "gmail")] == [False, False, True]
    del layout["widgets"]["media"]["enabled"]                 # nothing on it any more but the Visualizer's own neighbour
    layout["widgets"]["media"]["enabled"] = True
    places["media"]["default"]["rect"]["y"] = 0.4             # the player stays, whatever lies on it goes
    assert "media" in dict(core.arrange(library, "1", "bubble", mirror=False, have=set()).rects)


def test_a_show_has_an_upright_visualizer_among_its_first_arrangements(library):
    import random

    def shaped(number: int, width: float, height: float) -> dict:
        layout = _layout(0.02 + 0.03 * number)
        layout["custom_layout"]["displays"]["screen"]["spotify_visualizer"]["card"]["rect"].update(width=width, height=height)
        return layout

    library.slots = {str(number): shaped(number, 0.6, 0.3) for number in range(6)} | {"upright": shaped(7, 0.2, 0.7)}
    for seed in range(12):
        slots = [slot for slot in core.default_layouts(library, 10, random.Random(seed)) if slot != core.WIDE]
        assert "upright" in slots[:core.UPRIGHT_BY] and set(slots) == set(library.slots)


def test_the_other_visualizers_are_offered_once_each(library):
    for name in ("q", "r"):
        library.presets["sphere", name] = replace(library.presets["sphere", "p"], variant=name)
        library.presets["bubble", name] = replace(library.presets["bubble", "p"], variant=name)
    slide = core.Slide("orange.png", "t-orange", "bubble", "p", "1")
    assert sorted(other.mode for other in core.alternatives(core.Judge(library, set()), slide, "preset")) == ["spectrum", "sphere"]


def test_a_stopped_proposal_is_what_was_found_so_far(library):
    seen = []

    def look(slide):
        seen.append(slide)
        return _look(library.presets[slide.mode, slide.preset].colours)

    whole = core.propose(library, ["1", "2", "1"], have=set(), history=[], look=look, show=0)
    for enough in (0, 1, 2):
        seen.clear()
        found = core.propose(library, ["1", "2", "1"], have=set(), history=[], look=look, show=0, stopped=lambda: len(seen) > enough)
        assert len(found) <= enough and len(seen) == enough + 1 and set(found) <= set(whole)


def test_a_visualizer_without_a_card_is_shown_on_the_slides_own_wallpaper(library, tmp_path):
    black, white = Image.new("RGB", (64, 36), (0, 0, 0)), Image.new("RGB", (64, 36), (255, 255, 255))
    for ground in (black, white):
        ground.paste((200, 100, 50), (24, 10, 40, 26))        # a figure that hides what is behind it
    cut = showcase_previews.cut_out(black, white, (64, 36))
    assert cut.getpixel((32, 18)) == (200, 100, 50, 255) and cut.getpixel((2, 2))[3] == 0
    dim = showcase_previews.cut_out(Image.new("RGB", (8, 8), (50, 50, 50)), Image.new("RGB", (8, 8), (178, 178, 178)), (4, 4))
    assert dim.getpixel((1, 1)) == pytest.approx((100, 100, 100, 127), abs=2)            # half seen through

    usual = tmp_path / "sphere.png"
    Image.new("RGB", (64, 36), showcase_previews.GROUND).save(usual)
    library.presets["sphere", "p"] = replace(library.presets["sphere", "p"], picture=usual)
    Image.new("RGB", (160, 90), (0, 0, 240)).save(tmp_path / "blue.png")
    wide = core.Slide(str(tmp_path / "blue.png"), "t-blue", "sphere", "p", core.WIDE)
    assert max(core.thumbnail(library, wide, set()).getpixel((40, 40))) < 40             # nothing to lay on it yet
    cut.save(showcase_previews.cut_path(usual))
    shown = core.thumbnail(library, wide, set())
    assert shown.getpixel((40, 40))[2] > 150 and shown.getpixel((320, 180))[0] > 150     # the wallpaper, and the figure on it
    placed = core.thumbnail(library, replace(wide, layout="1"), set())
    assert placed.getpixel((20, 40))[2] > 150                                            # in the corner of its place as well
