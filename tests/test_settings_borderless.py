"""Borderless Settings: one stored switch, off unchanged, on removes the decorative borders, rails stay.

Behaviour only: the default comes from the canonical defaults, the themes are every catalogue entry (never named),
and expectations derive from the theme's own colours.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from core.settings import surface_borders
from core.settings.surface_borders import (
    SETTINGS_BORDERLESS_KEY, is_decorative_border_role, project_settings_borderless, resolve_settings_borderless,
    settings_borderless,
)
from ui.settings_surface_composition import (
    BORDERLESS_FIELD_CONTRAST, BORDERLESS_FIELD_ROLES, BUCKET_RAIL_ROLE, project_settings_composition,
)
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _flag_off():
    project_settings_borderless(False)
    yield
    project_settings_borderless(False)


def _themes():
    from ui.settings_theme_catalog import build_settings_theme_catalog
    entries = [e.theme for e in build_settings_theme_catalog(ROOT / "themes").entries]
    assert len(entries) >= 3
    return entries


def test_the_stored_setting_defaults_off_from_the_canonical_defaults(tmp_path):
    from core.settings.settings_manager import SettingsManager
    manager = SettingsManager(application="borderless_default", storage_base_dir=tmp_path)
    try:
        assert SETTINGS_BORDERLESS_KEY == "ui.settings_borderless"
        assert manager.get(SETTINGS_BORDERLESS_KEY) is False
        assert resolve_settings_borderless(manager.get("ui")) is False
        assert resolve_settings_borderless(None) is False
        assert resolve_settings_borderless({"settings_borderless": "yes"}) is False
        assert resolve_settings_borderless({"settings_borderless": True}) is True
    finally:
        manager.flush(timeout=5.0)


def test_off_projects_every_colour_exactly_as_before():
    for theme in _themes():
        base, _ = project_settings_composition(theme, 0.0)
        off, _ = project_settings_composition(theme, 0.0, borderless=False)
        assert off == base
        for role, colour in theme.colors.items():
            if is_decorative_border_role(role):
                assert base[role] == colour, role          # a border role is never touched while off


def test_on_removes_every_decorative_border_and_keeps_the_rest():
    for theme in _themes():
        off, _ = project_settings_composition(theme, 0.0)
        on, _ = project_settings_composition(theme, 0.0, borderless=True)
        borders = [r for r in theme.colors if is_decorative_border_role(r)]
        assert borders
        for role in borders:
            assert on[role].a == 0 and on[role].as_tuple()[:3] == off[role].as_tuple()[:3], role
        for role in theme.colors:
            if not is_decorative_border_role(role) and role not in BORDERLESS_FIELD_ROLES \
                    and role != "control.input.text":
                assert on[role] == off[role], role
        # Focus feedback and the colour-swatch frame are not decoration.
        assert not is_decorative_border_role("swatch.border")
        assert not any(is_decorative_border_role(r) for r in theme.colors if r.endswith("focus_border"))


def test_the_rails_are_their_own_role_and_survive_borderless():
    for theme in _themes():
        on, _ = project_settings_composition(theme, 0.0, borderless=True)
        off, _ = project_settings_composition(theme, 0.0)
        assert BUCKET_RAIL_ROLE not in theme.colors and not is_decorative_border_role(BUCKET_RAIL_ROLE)
        assert on[BUCKET_RAIL_ROLE] == off[BUCKET_RAIL_ROLE] == theme.colors["bucket.open.border"]
        assert on[BUCKET_RAIL_ROLE].a > 0
        assert on["bucket.open.border"].a == 0      # the header border they used to share is gone


def test_fields_keep_a_readable_shape_without_their_edge():
    from ui.settings_surface_composition import _GROUP, _SUBSECTION, _surface
    from ui.theme_semantics import contrast_ratio
    for theme in _themes():
        on, native = project_settings_composition(theme, 0.0, borderless=True)
        off, _ = project_settings_composition(theme, 0.0)
        for role in BORDERLESS_FIELD_ROLES:
            if role not in on or on[role].a == 0:
                continue
            worst = max(contrast_ratio(_surface(native, on, _SUBSECTION, pole),
                                       _surface(native, on, (*_SUBSECTION, role), pole)) for pole in (0, 255))
            before = max(contrast_ratio(_surface(native, off, _SUBSECTION, pole),
                                        _surface(native, off, (*_SUBSECTION, role), pole)) for pole in (0, 255))
            # A field that already stood apart is left alone; one that did not now reaches the floor.
            assert on[role] == off[role] if before >= BORDERLESS_FIELD_CONTRAST else worst >= BORDERLESS_FIELD_CONTRAST - .02
        from ui.theme_semantics import composite_over

        def text_contrast(colours):
            ink = colours["control.input.text"]
            return min(contrast_ratio(composite_over(ink, s), s)
                       for s in (_surface(native, colours, (*parent, "control.input.surface"), pole)
                                 for parent in (_GROUP, _SUBSECTION) for pole in (0, 255)))
        # The value text on a moved field stays as legible as the theme made it (capped at the AA bar).
        assert text_contrast(on) >= min(4.5, text_contrast(off)) - .01


def test_spec_reprojects_when_the_switch_changes_and_the_runtime_notifies_listeners():
    from ui.settings_theme_runtime import apply_settings_borderless, subscribe_settings_theme
    theme = DEFAULT_DARK_SETTINGS_THEME
    border = next(r for r in theme.colors if is_decorative_border_role(r) and theme.colors[r].a > 0)
    assert theme.color(border).a > 0
    seen = []
    unsubscribe = subscribe_settings_theme(lambda active: seen.append(active.color(border).a))
    try:
        assert apply_settings_borderless(True) is True
        assert settings_borderless() is True and seen[-1] == 0 and theme.color(border).a == 0
        assert apply_settings_borderless(True) is False      # unchanged: no refresh
        assert apply_settings_borderless(False) is True
        assert seen[-1] > 0 and theme.color(border).a == theme.colors[border].a
        assert len(seen) == 2
    finally:
        unsubscribe()


def test_a_failing_renderer_rolls_the_switch_back():
    from ui.settings_theme_runtime import apply_settings_borderless, subscribe_settings_theme

    def broken(_theme):
        raise RuntimeError("renderer failed")
    unsubscribe = subscribe_settings_theme(broken)
    try:
        with pytest.raises(RuntimeError):
            apply_settings_borderless(True)
        assert settings_borderless() is False
    finally:
        unsubscribe()
