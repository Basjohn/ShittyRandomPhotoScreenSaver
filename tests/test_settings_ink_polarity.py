"""Regression: impossible Glass desktop poles must not grey out authored ink.

Tests the actual Settings projection rather than the immutable theme catalogue.
Surface/blur calibration and feasible text corrections remain unchanged.
"""
import pytest

from tools.shipped_themes import theme_document
from ui.appearance_projection import project_appearance
from ui.settings_surface_composition import _correct_ink, project_settings_composition
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import composite_over, contrast_ratio


@pytest.mark.parametrize("foreground", [
    Rgba(255, 255, 255, 255),
    Rgba(204, 204, 204, 255),
    Rgba(35, 45, 55, 170),
    Rgba(215, 225, 235, 120),
])
def test_competing_desktop_extremes_preserve_authored_polarity(foreground):
    extremes = [(Rgba(0, 0, 0), 4.5), (Rgba(255, 255, 255), 4.5)]
    result = _correct_ink(foreground, extremes)
    assert result == Rgba(foreground.r, foreground.g, foreground.b, 255)


@pytest.mark.parametrize("adjustment", [-0.75, 0.0, 0.65])
def test_default_dark_glass_projection_keeps_active_labels_readable(adjustment):
    theme = project_appearance(theme_document("srpss:default-dark"))[0]
    assert theme.backdrop.mode == "glass"
    projected, native = project_settings_composition(theme, adjustment)
    assert native is None

    # These tokens feed page and group headings, inactive sidebar labels, and
    # small explanatory copy. The Nov 9 fallback made these grey on Glass.
    for token in ("text.primary", "text.secondary", "navigation.tab.text"):
        authored = theme.colors[token]
        derived = projected[token]
        # A denser/clearer override may legitimately brighten readable ink,
        # but must not invert this dark theme's light foreground to dark grey.
        assert min(derived.r, derived.g, derived.b) >= min(authored.r, authored.g, authored.b) - 12, (adjustment, token)
        assert derived.a == 255, (adjustment, token)
        if adjustment == 0.0 and token != "text.secondary":      # the small words get brighter on a backed panel (28 Dec)
            assert derived == authored, token

    # The fix never changes theme-authored data or controls' structural backdrop.
    assert theme.colors["text.primary"] == Rgba(255, 255, 255, 255)
    assert projected["window.dialog_glass"].r == theme.colors["window.dialog_glass"].r


def test_only_a_state_ink_may_flip_polarity_when_its_own_pole_cannot_read():
    # Dark mode text over a dark checked fill: black cannot reach the bar there.
    dark_fill = [(Rgba(64, 67, 70), 5.1), (Rgba(64, 67, 70), 5.1)]
    dark_text = Rgba(30, 32, 34)
    assert _correct_ink(dark_text, dark_fill) == dark_text          # ordinary ink keeps its polarity
    flipped = _correct_ink(dark_text, dark_fill, state_ink=True)
    assert flipped.r > 128 and contrast_ratio(flipped, Rgba(64, 67, 70)) >= 5.1
    # Where its own pole reads, a state ink still takes the least move toward it (no flip).
    light_fill = [(Rgba(236, 238, 240), 5.1)]
    midtone = Rgba(120, 122, 124)
    kept = _correct_ink(midtone, light_fill, state_ink=True)
    assert kept.r < midtone.r and contrast_ratio(kept, Rgba(236, 238, 240)) >= 5.1
    # Competing desktop extremes: no flip can serve both, so the authored ink stands.
    extremes = [(Rgba(0, 0, 0), 4.5), (Rgba(255, 255, 255), 4.5)]
    assert _correct_ink(Rgba(255, 255, 255), extremes, state_ink=True) == Rgba(255, 255, 255)


def test_feasible_alpha_and_dark_ink_corrections_still_work():
    dim_background = Rgba(23, 33, 43)
    translucent_ink = Rgba(196, 212, 228, 105)
    corrected = _correct_ink(translucent_ink, [(dim_background, 4.5)])
    assert corrected.as_tuple()[:3] == translucent_ink.as_tuple()[:3]
    assert translucent_ink.a < corrected.a <= 255
    assert contrast_ratio(composite_over(corrected, dim_background), dim_background) >= 4.5

    pale_background = Rgba(235, 237, 239)
    midtone_ink = Rgba(149, 151, 153)
    corrected = _correct_ink(midtone_ink, [(pale_background, 4.5)])
    assert all(a < b for a, b in zip(corrected.as_tuple()[:3], midtone_ink.as_tuple()[:3]))
    assert contrast_ratio(corrected, pale_background) >= 4.5


# The disabled action text (a disabled OutlinedButton's label) over a pale, opaque button fill: the authored shape that
# read 1.3:1 in the light themes (a mid-grey ink at 95/255 alpha). Test-owned colours on the code-owned default theme.
_PALE_BUTTON = Rgba(209, 230, 236, 255)
_FAINT_DISABLED = Rgba(131, 141, 147, 95)


def _disabled_theme(mode, disabled_ink):
    from dataclasses import replace

    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, NativeBackdropStyle

    colors = {**DEFAULT_DARK_SETTINGS_THEME.colors, "control.button.surface": _PALE_BUTTON,
              "control.ghost_action.disabled_text": disabled_ink}
    backdrop = NativeBackdropStyle(mode=mode, tint=DEFAULT_DARK_SETTINGS_THEME.backdrop.tint)
    return replace(DEFAULT_DARK_SETTINGS_THEME, backdrop=backdrop, colors=colors)


def _disabled_contrasts(projected, native):
    from ui.settings_surface_composition import DISABLED_ACTION_TEXT_ROLE, DISABLED_ACTION_TEXT_STACKS, _surface

    ink = projected[DISABLED_ACTION_TEXT_ROLE]
    return [contrast_ratio(composite_over(ink, surface), surface)
            for stack in DISABLED_ACTION_TEXT_STACKS for pole in (0, 255)
            for surface in (_surface(native, projected, stack, pole),)]


@pytest.mark.parametrize("mode", ["glass", "acrylic"])
def test_disabled_action_text_holds_its_floor_and_keeps_its_polarity(mode):
    from ui.settings_surface_composition import DISABLED_ACTION_TEXT_ROLE, DISABLED_TEXT_FLOOR
    from ui.theme_semantics import relative_luminance

    theme = _disabled_theme(mode, _FAINT_DISABLED)
    projected, native = project_settings_composition(theme, 0.0)
    surfaces_raw = {**projected, DISABLED_ACTION_TEXT_ROLE: _FAINT_DISABLED}
    # Precondition: the authored ink reproduces the defect on this fill.
    assert min(_disabled_contrasts(surfaces_raw, native)) < 1.5
    contrasts = _disabled_contrasts(projected, native)
    assert min(contrasts) >= DISABLED_TEXT_FLOOR
    ink = projected[DISABLED_ACTION_TEXT_ROLE]
    # Polarity kept: dark-on-pale stays darker than the fill; still well below enabled text's 4.5:1 bar.
    assert relative_luminance(Rgba(ink.r, ink.g, ink.b)) < relative_luminance(_PALE_BUTTON)
    assert max(contrasts) < 4.5
    # The theme's authored data is unchanged; only the projection derives the readable ink.
    assert theme.colors[DISABLED_ACTION_TEXT_ROLE] == _FAINT_DISABLED
    assert theme.color(DISABLED_ACTION_TEXT_ROLE) == ink


def test_a_disabled_menu_row_is_faint_and_reads_in_every_menu():
    """Settings' menu, the tray's and the saver's by one rule: the theme's own ink where it holds the floor, else the
    faintest of its colour that does, whatever the window's material is."""
    from dataclasses import replace

    from ui.settings_menu_style import build_settings_menu_stylesheet, build_tray_menu_stylesheet
    from ui.settings_surface_composition import DISABLED_TEXT_FLOOR, readable_disabled_ink
    from ui.settings_theme_qss import render_qss_rgba255
    from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME

    for ink, surface in ((Rgba(120, 120, 130, 90), Rgba(250, 250, 240, 235)), (Rgba(110, 120, 130, 150), Rgba(20, 22, 30, 120)),
                         (Rgba(255, 255, 255, 40), Rgba(10, 60, 40))):
        solid = Rgba(surface.r, surface.g, surface.b)
        drawn = readable_disabled_ink(ink, surface)
        assert contrast_ratio(composite_over(ink, solid), solid) < DISABLED_TEXT_FLOOR
        assert DISABLED_TEXT_FLOOR <= contrast_ratio(composite_over(drawn, solid), solid) < DISABLED_TEXT_FLOOR + 0.4
        assert readable_disabled_ink(drawn, surface) == drawn
        theme = replace(DEFAULT_DARK_SETTINGS_THEME, colors={
            **DEFAULT_DARK_SETTINGS_THEME.colors, "context.menu.disabled_text": ink, "context.menu.surface": surface})
        for build in (build_settings_menu_stylesheet, build_tray_menu_stylesheet):
            assert render_qss_rgba255(readable_disabled_ink(ink, theme.color("context.menu.surface"))) in build(theme)


def test_control_a_disabled_ink_that_already_reads_is_untouched():
    from ui.settings_surface_composition import DISABLED_ACTION_TEXT_ROLE

    readable = Rgba(70, 76, 80, 255)
    projected, _native = project_settings_composition(_disabled_theme("acrylic", readable), 0.0)
    assert projected[DISABLED_ACTION_TEXT_ROLE] == readable
    # An Off theme without an adjustment is authoring identity, its faint disabled ink included (its author owns it).
    projected, _native = project_settings_composition(_disabled_theme("off", _FAINT_DISABLED), 0.0)
    assert projected[DISABLED_ACTION_TEXT_ROLE] == _FAINT_DISABLED
