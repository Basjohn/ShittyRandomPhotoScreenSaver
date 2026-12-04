"""The Studio's cards, controls and header zone carry less material than the theme's own (more of the backdrop shows)
while their text stays legible over the lightest and the darkest backdrop. Asserts the rule, not any value."""
from pathlib import Path

import pytest

from ui.studio import theme as studio_theme_module

POLES = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))


def _rgba(text):
    text = text.lstrip("#")
    alpha = int(text[:2], 16) / 255 if len(text) == 8 else 1.0
    text = text[2:] if len(text) == 8 else text
    return tuple(int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)), alpha


def _over(top, alpha, base):
    return tuple(t * alpha + b * (1 - alpha) for t, b in zip(top, base))


def _translucent_themes():
    from ui.settings_theme_io import load_settings_theme_file
    found = [load_settings_theme_file(path) for path in sorted(Path("themes").glob("*.srtheme"))]
    found = [theme for theme in found if theme.backdrop.mode != "off"]
    if not found:
        pytest.skip("no translucent theme file")
    return found


def _alphas(tokens):
    return {"card": float(tokens["panelAlpha"]), "input": _rgba(tokens["input"])[1],
            "button": _rgba(tokens["panelRaised"])[1], "toolbar": _rgba(tokens["header"])[1]}


def test_chrome_roles_carry_less_material_but_stay_legible(monkeypatch):
    from core import platform_paths
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", True)
    thinner = 0
    for theme in _translucent_themes():
        with monkeypatch.context() as undo:
            undo.setattr(studio_theme_module, "MATERIAL_DENSITY", 1.0)
            full = studio_theme_module.studio_theme(theme)
        tokens = studio_theme_module.studio_theme(theme)
        before, after = _alphas(full), _alphas(tokens)
        assert all(after[role] <= before[role] + 2 / 255 for role in after), (before, after)
        thinner += sum(after[role] < before[role] - 1e-9 for role in after)
        # The outer window material is the reference and does not change.
        assert tokens["windowSurface"] == full["windowSurface"]
        text, dim = _rgba(tokens["text"])[0], _rgba(tokens["textDim"])[0]
        for pole in POLES:
            window, window_alpha = _rgba(tokens["windowSurface"])
            base = _over(window, window_alpha, pole)
            panel = _over(_rgba(tokens["panel"])[0], float(tokens["panelAlpha"]), base)
            for role in ("input", "panelRaised"):
                colour, alpha = _rgba(tokens[role])
                surface = _over(colour, alpha, panel)
                assert studio_theme_module.contrast(text, surface) >= 4.5, (role, pole)
                assert studio_theme_module.contrast(dim, surface) >= 3.0, (role, pole)
            colour, alpha = _rgba(tokens["header"])
            assert studio_theme_module.contrast(text, _over(colour, alpha, base)) >= 4.5, ("header", pole)
            assert studio_theme_module.contrast(text, panel) >= 4.5, ("card", pole)
    assert thinner, "no role became less dense"
