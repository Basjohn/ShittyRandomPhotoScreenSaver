"""The shipped themes are their own source, and ``tools/ship_theme.py`` is the way in.

Themes are authored content: what every one of them holds is asked here, never a value or a name of one.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from tools.ship_theme import choice_faults, falls_on_clear_glass, legibility_faults, main, pack_faults, shadow_faults
from tools.shipped_themes import shipped_themes
from ui.appearance_catalog import AppearanceFolders, appearance_filename, build_appearance_catalog, shipped_appearance_id
from ui.appearance_projection import project_appearance
from ui.appearance_theme import load_appearance_file, save_appearance_file
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import settings_theme_is_light

THEMES = Path(__file__).resolve().parents[1] / "themes"


@pytest.fixture(scope="module")
def shipped():
    return [theme.document for theme in shipped_themes(THEMES)]


def _painted(theme, *, window=None, cards=None, **settings):
    """``theme`` with some of its colours changed: a user's own, as the Studio exports it."""
    return replace(theme, theme_id="user:0123456789ab",
                   settings=replace(theme.settings, colors={**theme.settings.colors, **(window or {})}, **settings),
                   widgets=replace(theme.widgets, colors={**theme.widgets.colors, **(cards or {})}))


def _on(shipped, *modes):
    return next(theme for theme in shipped if theme.settings.backdrop.mode in modes)


def test_every_shipped_theme_is_fit_to_ship_and_in_the_file_of_its_name(shipped):
    catalog = build_appearance_catalog(AppearanceFolders(THEMES))
    assert catalog.issues == () and {"frosted", "mica", "smoked"} <= {theme.settings.backdrop.mode for theme in shipped}
    for entry in catalog.entries:
        if entry.source_path is not None:
            assert entry.theme_id == shipped_appearance_id(entry.name), entry.name
            assert entry.source_path.name == appearance_filename(entry.theme_id)
            assert pack_faults(entry.theme) == [], entry.name


def test_the_compiled_theme_holds_the_rules_for_shadows_and_for_what_is_chosen():
    [compiled] = [theme for theme in shipped_themes(THEMES, builtin=True) if theme.source_path is None]
    assert shadow_faults(compiled.theme) == [] and choice_faults(compiled.theme) == []


def test_a_theme_exported_from_the_studio_becomes_a_shipped_one(shipped, tmp_path):
    source, themes = tmp_path / "my night.srappearance", tmp_path / "themes"
    themes.mkdir()
    theme = replace(_on(shipped, "mica"), theme_id="user:0123456789ab", name="My Night!  Sky")
    save_appearance_file(theme, source)
    assert main([str(source), "--themes", str(themes)]) == 1 and not list(themes.iterdir())        # no style in the name
    assert main([str(source), "--themes", str(themes), "--name", "My Night Sky [Two-Tone] [Glass]"]) == 0
    [written] = themes.iterdir()
    assert written.name == "my-night-sky.srappearance"
    assert load_appearance_file(written) == replace(theme, theme_id="srpss:my-night-sky", name="My Night Sky [Two-Tone] [Mica]")
    [entry] = [entry for entry in build_appearance_catalog(AppearanceFolders(themes)).entries if entry.source_path]
    assert entry.source_path == written and not entry.user_owned


def test_a_shipped_theme_is_written_over_only_when_that_is_asked(shipped, tmp_path):
    theme = _on(shipped, "smoked")
    there = save_appearance_file(theme, tmp_path / appearance_filename(theme.theme_id))
    before = there.read_bytes()
    edited = _painted(theme, cards={"card.border": Rgba(9, 8, 7, 255)})
    source = save_appearance_file(edited, tmp_path / "edited.srappearance")
    assert main([str(source), "--themes", str(tmp_path)]) == 1 and there.read_bytes() == before
    assert main([str(source), "--themes", str(tmp_path), "--replace"]) == 0
    assert load_appearance_file(there) == replace(edited, theme_id=theme.theme_id)


def _unreadable(shipped):
    return "{"


def _weak_window(shipped):
    white = Rgba(255, 255, 255, 255)
    return _painted(_on(shipped, "mica"), window={"text.primary": white, "panel.group.surface": white})


def _weak_card(shipped):
    theme = _on(shipped, "mica")
    return _painted(theme, cards={"card.text": theme.widgets.colors["card.background"]})


def _shadow(theme, token, colour):
    shadows = theme.settings.shadows
    return _painted(theme, shadows={**shadows, token: replace(shadows[token], color=colour)})


def _pale_shadow(shipped):
    """As strong as it was, in the colour of what it falls on: drawn, and not to be seen."""
    theme = _on(shipped, "mica")
    panel, strength = theme.settings.colors["panel.group.surface"], theme.settings.shadows["button.pill"].color.a
    return _shadow(theme, "button.pill", replace(panel, a=strength))


def _faint_shadow(shipped):
    return _shadow(_on(shipped, "mica"), "bucket.open", Rgba(0, 0, 0, 2))


def _heavy_shadow(shipped):
    """Near-solid black, which is what a dark desktop asks for, on a window that shows a bright one."""
    return _shadow(next(theme for theme in shipped if falls_on_clear_glass(project_appearance(theme)[0], "button.pill")),
                   "button.pill", Rgba(0, 0, 0, 235))


def _chosen_like_the_rest(role, other):
    def damage(shipped):
        theme = _on(shipped, "mica")
        return _painted(theme, window={role: theme.settings.colors[other]})
    return damage


def _material(theme, window, cards):
    return replace(theme, settings=replace(theme.settings, backdrop=replace(theme.settings.backdrop, mode=window)),
                   widgets=replace(theme.widgets, roles={**theme.widgets.roles, "card.material": cards}))


def _two_materials(shipped):
    return _material(_on(shipped, "mica"), "mica", "smoked")


def _light_on_clear_glass(shipped):
    return _material(next(theme for theme in shipped if settings_theme_is_light(project_appearance(theme)[0])), "glass", "glass")


@pytest.mark.parametrize("damage, says", [
    (_unreadable, "does not read"), (_weak_window, "window text"), (_weak_card, "card text"),
    (_pale_shadow, "shadow button.pill"), (_faint_shadow, "shadow bucket.open"),
    (_heavy_shadow, "over a bright desktop"),
    (_chosen_like_the_rest("navigation.tab.selected_surface", "navigation.tab.surface"), "navigation.tab.selected_surface is"),
    (_chosen_like_the_rest("navigation.subtab.selected_surface", "navigation.subtab.surface"),
     "navigation.subtab.selected_surface is"),
    (_chosen_like_the_rest("control.stepper.hover_surface", "control.input.surface"), "control.stepper.hover_surface is"),
    (_chosen_like_the_rest("control.stepper.pressed_surface", "control.input.focus_surface"),
     "control.stepper.pressed_surface is"),
    (_two_materials, "one material"), (_light_on_clear_glass, "tinted material"),
])
def test_a_theme_that_is_not_fit_is_refused_and_nothing_is_written(shipped, tmp_path, capsys, damage, says):
    source, themes = tmp_path / "x.srappearance", tmp_path / "themes"
    themes.mkdir()
    damaged = damage(shipped)
    source.write_text(damaged, encoding="utf-8") if isinstance(damaged, str) else save_appearance_file(damaged, source)
    assert main([str(source), "--themes", str(themes), "--name", "Quiet Harbour [Single]"]) == 1
    assert says in capsys.readouterr().err and not list(themes.iterdir())


def test_weak_window_text_on_a_window_that_shows_the_desktop_is_noted_and_not_refused(shipped, tmp_path, capsys):
    theme = _painted(next(theme for theme in shipped if theme.settings.backdrop.mode == "glass" and legibility_faults(theme)[1]))
    source = save_appearance_file(theme, tmp_path / "x.srappearance")
    assert main([str(source), "--themes", str(tmp_path), "--name", "Quiet Harbour [Single]"]) == 0
    assert "window text" in capsys.readouterr().out and (tmp_path / "quiet-harbour.srappearance").is_file()
