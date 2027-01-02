"""A switched-off field steps back but stays readable, and status words can be read, in every shipped theme.

The frame of a switched-off field was the brightest thing in its row in many themes (bright gold round words of 2.2 to 1),
and "Will Stack with ..." reached 4.0 to 1 in light themes. No colour is named: expectations derive from each theme.
"""
from __future__ import annotations

from pathlib import Path

from dataclasses import replace

import pytest

from ui.settings_surface_composition import FIELD_STACKS, STATUS_TEXT_ROLES, STATUS_TEXT_STACKS, _surface
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
from ui.theme_semantics import composite_over, contrast_ratio, relative_luminance

ROOT = Path(__file__).resolve().parents[1]


def _themes():
    from tools.shipped_themes import shipped_themes
    return [DEFAULT_DARK_SETTINGS_THEME, *(entry.theme for entry in shipped_themes(ROOT / "themes"))]


def _own_desktop(theme) -> int:
    """The desktop a theme is made for: black behind light words, white behind dark ones."""
    return 0 if relative_luminance(theme.colors["text.primary"]) >= .18 else 255


def _contrast(theme, role, stack, desktop):
    ink = theme.color(role) if isinstance(role, str) else role
    surface = _surface(theme.material_tint(), {name: theme.color(name) for name in stack}, stack, desktop)
    return contrast_ratio(composite_over(ink, surface), surface)


def _on_fields(theme, role, pick):
    return pick(_contrast(theme, role, stack, _own_desktop(theme)) for stack in FIELD_STACKS)


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_switched_off_field_is_quiet_and_readable(theme):
    words = _on_fields(theme, "control.input.disabled_text", min)
    assert words >= 2.95                                                     # rounding of 8-bit channels
    assert words < _on_fields(theme, "control.input.text", min)              # and never like one that can be used
    frame = _on_fields(theme, "control.input.disabled_border", max)
    assert frame < 2.0 and frame < words
    assert frame <= _on_fields(theme, "control.input.border", max) + .05     # quieter than the frame of its neighbour
    # Opaque: a style sheet draws a rounded border in pieces, and their joints show in a translucent colour.
    assert theme.colors["control.input.disabled_border"].a == 0 or theme.color("control.input.disabled_border").a == 255


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_status_words_reach_the_text_bar(theme):
    for kind in STATUS_TEXT_ROLES:
        ink = theme.status_text(kind)
        for stack in STATUS_TEXT_STACKS:
            assert _contrast(theme, ink, stack, _own_desktop(theme)) >= 4.45, kind


def test_a_theme_that_already_reads_well_keeps_its_own_status_colours():
    """Where no panel covers for its words: on one that does they are raised with them (``test_words_on_clear_glass``)."""
    theme = replace(DEFAULT_DARK_SETTINGS_THEME, values={**DEFAULT_DARK_SETTINGS_THEME.values, "panel.backing": 0.0})
    for kind, role in STATUS_TEXT_ROLES.items():
        assert theme.status_text(kind).as_tuple()[:3] == theme.colors[role].as_tuple()[:3]
    with pytest.raises(KeyError):
        theme.status_text("unknown")


def test_a_link_in_a_note_is_as_readable_as_the_text_and_follows_the_theme(qt_app):
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.tabs import shared_styles

    before = get_active_settings_theme()
    light = next(theme for theme in _themes() if _own_desktop(theme) == 255)
    note = shared_styles.LinkNote("<a href='https://example.org'>nothing but a link</a>")
    shared_styles.apply_shared_label_style(note, "INFO_LABEL_STYLE")
    note.ensurePolished()

    def drawn() -> set[tuple[int, int, int]]:
        """The picture's colours: Qt draws a link in the application's colour, whatever the label's palette says."""
        image = note.grab().toImage()
        return {image.pixelColor(x, y).getRgb()[:3] for x in range(image.width()) for y in range(image.height())}

    try:
        for theme in (before, light, before):
            set_active_settings_theme(theme)
            assert tuple(theme.color("text.primary").as_tuple())[:3] in drawn()
            assert note.palette().link().color().getRgb()[:3] not in drawn()
    finally:
        set_active_settings_theme(before)
        note.deleteLater()


def test_a_label_built_while_two_styles_look_alike_still_follows_the_next_theme(qt_app):
    """"Show Screensaver On:" kept the ink of the theme it was built in: there, words that are switched off had the
    colour of the others, so nobody could tell from its style which of the two it was (28 Dec)."""
    from dataclasses import replace

    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.tabs import shared_styles

    before, page = get_active_settings_theme(), QWidget()
    opaque = replace(before, backdrop=replace(before.backdrop, mode="off"))
    # Live words in the ink switched-off words are held to: the one way left for the two to look alike.
    ink = opaque.color("text.disabled")
    alike = replace(opaque, colors={**opaque.colors, "text.primary": ink, "text.disabled": ink})
    try:
        set_active_settings_theme(alike)
        assert shared_styles.FORM_ROW_LABEL_STYLE == shared_styles.FORM_ROW_LABEL_STYLE_DISABLED
        usual = shared_styles.add_section_label(QVBoxLayout(page), "A row")
        off = shared_styles.add_section_label(page.layout(), "A row that is off", disabled=True)
        light = next(theme for theme in _themes() if _own_desktop(theme) == 255)
        set_active_settings_theme(light)
        assert usual.styleSheet() == shared_styles.FORM_ROW_LABEL_STYLE != shared_styles.FORM_ROW_LABEL_STYLE_DISABLED
        assert off.styleSheet() == shared_styles.FORM_ROW_LABEL_STYLE_DISABLED
    finally:
        set_active_settings_theme(before)
        page.deleteLater()


def test_a_status_line_follows_the_theme_while_it_is_shown(qt_app):
    """Steam's and Gmail's lines had fixed colours made for a dark window."""
    from PySide6.QtWidgets import QLabel
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.tabs import shared_styles
    from ui.settings_theme_qss import render_qss_color

    before = get_active_settings_theme()
    light = next(theme for theme in _themes() if _own_desktop(theme) == 255)
    label = QLabel("Conflicts with Media!")
    try:
        for kind in ("success", "warning", "error", "pending"):
            shared_styles.show_status(label, kind)
            shown = label.styleSheet()
            set_active_settings_theme(light)
            assert label.styleSheet() != shown, kind
            if kind != "pending":
                assert render_qss_color(light.status_text(kind)) in label.styleSheet()
            set_active_settings_theme(before)
            assert label.styleSheet() == shown
    finally:
        set_active_settings_theme(before)
        label.deleteLater()
