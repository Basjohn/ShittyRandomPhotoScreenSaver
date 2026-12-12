"""The PAUSED indicator's look owner (Current_Plan 13.6; design decisions 5 and 10): defaults, the resolution-scaled border
thickness (6 / 8 / 12 device pixels at 1080 / 1440 / 2160), and the precedence user value > Widget Theme role > default."""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default
from rendering.quick.paused_look import resolve_paused_look, thickness_for_height
from ui.settings_theme_spec import Rgba


def _store(**values):
    def get(key: str):
        leaf = key.rsplit(".", 1)[1]
        return values.get(leaf, require_canonical_default(key))
    return get


class _Theme:
    """A stand-in theme whose roles come from a mapping; the real resolver reads ``theme`` through its own accessors."""


def test_the_scaled_thickness_is_6_8_12_at_1080_1440_2160_and_clamped():
    assert [thickness_for_height(h) for h in (1080, 1440, 2160)] == [6, 8, 12]
    assert thickness_for_height(720) == 6 and thickness_for_height(4320) == 12
    assert thickness_for_height(1080) != thickness_for_height(2160)         # negative control: height matters


def test_the_defaults_are_the_decision_5_look():
    look = resolve_paused_look(_store())
    assert look.text_color == (255, 255, 255, 255) and look.text_opacity == pytest.approx(0.8)
    assert look.border_enabled and look.border_color == (255, 255, 255, 255) and look.border_opacity == pytest.approx(0.8)
    assert look.border_scale_with_resolution is True
    assert look.dim_opacity == pytest.approx(require_canonical_default("accessibility.pause.dim_opacity") / 100.0)


def test_a_user_value_beats_the_default_and_is_clamped():
    look = resolve_paused_look(_store(text_opacity=40, border_radius=999, border_thickness=0, font_size=2000))
    assert look.text_opacity == pytest.approx(0.4)
    assert look.border_radius == 50 and look.border_thickness == 1 and look.font_size == 400


def test_a_bad_stored_colour_falls_back_to_the_default():
    assert resolve_paused_look(_store(text_color="nope")).text_color == (255, 255, 255, 255)


def _themed(monkeypatch, text=None, border=None):
    import ui.widget_visual_roles as roles

    table = {"overlay.paused.text": text, "overlay.paused.border": border}

    def resolve(theme, role, *, local_roles=None, fallback=None, explicit=None):
        color = table.get(role)
        from types import SimpleNamespace
        return SimpleNamespace(color=color if color is not None else fallback)

    monkeypatch.setattr(roles, "resolve_widget_visual_color", resolve)
    return _Theme()


def test_the_theme_role_applies_when_the_user_left_the_default(monkeypatch):
    theme = _themed(monkeypatch, text=Rgba(10, 20, 30, 255), border=Rgba(200, 100, 50, 255))
    look = resolve_paused_look(_store(), theme=theme)
    assert look.text_color == (10, 20, 30, 255) and look.border_color == (200, 100, 50, 255)


def test_the_users_value_beats_the_theme_role(monkeypatch):
    theme = _themed(monkeypatch, text=Rgba(10, 20, 30, 255), border=Rgba(200, 100, 50, 255))
    look = resolve_paused_look(_store(text_color=[1, 2, 3, 255]), theme=theme)
    assert look.text_color == (1, 2, 3, 255)                                # the user's own
    assert look.border_color == (200, 100, 50, 255)                         # still the theme's


def test_negative_control_without_a_theme_the_default_stays():
    assert resolve_paused_look(_store(), theme=None).text_color == (255, 255, 255, 255)


def test_the_real_active_theme_without_the_paused_roles_keeps_the_default_look():
    from ui.widget_theme_active import get_active_widget_theme

    look = resolve_paused_look(_store(), theme=get_active_widget_theme())
    assert look.text_color == (255, 255, 255, 255) and look.border_color == (255, 255, 255, 255)
