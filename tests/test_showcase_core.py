"""What a showcase proposes and refuses (``tools/showcase_core.py``, ``tools/showcase_match.py``): no saver, no GUI."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from tools import showcase_core as core
from tools import showcase_match as match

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
def library(monkeypatch):
    from core.settings import visualizer_mode_registry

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


def test_an_arrangement_is_mirrored_away_from_the_figure(library):
    on_the_figure, beside_it = core.propose(library, ["1", "2"], have=set(), history=[])
    assert on_the_figure.mirror and not beside_it.mirror


def test_the_last_shows_wallpapers_are_not_proposed_again(library):
    first = core.propose(library, ["1"], have=set(), history=[])[0]
    only_that = {"wallpaper": first.wallpaper, "theme": "", "mode": "", "preset": "", "layout": ""}
    history = [{"slides": [{"slide": only_that}]}]
    assert core.propose(library, ["1"], have=set(), history=history)[0].wallpaper != first.wallpaper


def test_of_presets_in_the_same_colours_display_wide_takes_the_one_that_draws_a_whole_scene(library):
    alike = library.presets["spectrum", "p"].colours
    library.presets = {key: replace(preset, colours=alike) for key, preset in library.presets.items()}
    slide = core.propose(library, [core.WIDE], have=set(), history=[])[0]
    assert library.presets[slide.mode, slide.preset].scene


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

def test_a_wallpaper_that_is_gone_is_named_before_a_run_is_spent(library, tmp_path):
    gone = tmp_path / "gone.jpg"
    slide = core.Slide(str(gone), "t-blue", "bubble", "p", "1")
    with pytest.raises(core.ShowcaseError, match="slide 1.*gone.jpg"):
        core.check_slides(library, [slide])
    Image.new("RGB", (8, 8)).save(gone)
    core.check_slides(library, [slide])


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
