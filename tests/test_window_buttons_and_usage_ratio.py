"""The window's buttons are seen over any desktop, and Usage Ratio is a panel whose figures are read on and off, in every
shipped theme.

White strokes on clear glass vanished over a bright wallpaper, and a switched-off Usage Ratio stood in the theme's accent
with words of 2.2 to 1 on it. No colour is named: every expectation derives from the theme.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent, QImage, QPainter

from ui.settings_surface_composition import (
    DISABLED_TEXT_FLOOR, QUIET_WORDS_SHARE, TITLEBAR_STROKE_FLOOR, _SHELL, _SUBSECTION, _surface,
)
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME, Rgba
from ui.theme_semantics import composite_over, contrast_ratio, relative_luminance

ROOT = Path(__file__).resolve().parents[1]
ROUNDING = .05                                  # of 8-bit channels


def _themes():
    from tools.shipped_themes import shipped_themes
    return [DEFAULT_DARK_SETTINGS_THEME, *(entry.theme for entry in shipped_themes(ROOT / "themes"))]


def _worst(theme, stack, ink, *fills):
    """``ink`` on ``fills`` on the window's glass, over the worse of a black and a white desktop."""
    ratios = []
    for desktop in (0, 255):
        surface = _surface(theme.material_tint(), {name: theme.color(name) for name in stack}, stack, desktop)
        for fill in fills:
            surface = composite_over(fill, surface)
        ratios.append(contrast_ratio(composite_over(ink, surface), surface))
    return min(ratios)


def _bare(theme) -> float:
    return _worst(theme, _SHELL, theme.color("window.titlebar.text"), theme.color("window.titlebar.button.surface"))


def _look(theme, part) -> Rgba:
    return theme.derived_color(f"titlebar.button.{part}")


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_the_windows_buttons_are_seen_over_any_desktop(theme):
    """Strokes in the title's ink on the bare glass; where that is too clear for them, a shadow that can carry them."""
    ink, halo = _look(theme, "text"), _look(theme, "halo")
    assert ink == theme.color("window.titlebar.text")
    assert bool(halo.a) is (_bare(theme) < TITLEBAR_STROKE_FLOOR)
    solid = Rgba(halo.r, halo.g, halo.b)
    if halo.a:
        assert contrast_ratio(Rgba(ink.r, ink.g, ink.b), solid) >= TITLEBAR_STROKE_FLOOR
    edge = _look(theme, "focus")
    seen = (contrast_ratio(Rgba(edge.r, edge.g, edge.b), solid) if halo.a
            else _worst(theme, _SHELL, edge, theme.color("window.titlebar.button.surface")))
    assert seen >= TITLEBAR_STROKE_FLOOR - ROUNDING


def _shot(kind, dots=1.0, **state):
    """The button alone as it is drawn at ``dots`` device pixels to a logical one."""
    from ui.widgets.window_button import paint_window_button
    image = QImage(round(40 * dots), int(30 * dots), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QPainter(image)
    painter.scale(dots, dots)
    paint_window_button(painter, 40, 30, kind, **state)
    painter.end()
    return image


KINDS = ("find", "minimize", "maximize", "close", "fullscreen")


@pytest.fixture
def in_theme(monkeypatch):
    from ui.widgets import window_button
    return lambda theme: monkeypatch.setattr(window_button, "get_active_settings_theme", lambda: theme)


def _of_material(mode):
    return next(theme for theme in _themes() if theme.backdrop.mode == mode)


def test_a_box_stands_only_under_the_pointer_and_in_the_themes_own_colours(qt_app, in_theme):
    from ui.widgets.window_button import fill_role
    theme = _of_material("mica")
    in_theme(theme)
    assert [fill_role(kind, over=False, pressed=False) for kind in KINDS] == ["window.titlebar.button.surface"] * len(KINDS)
    assert theme.color("window.titlebar.button.surface").a == 0
    for kind in KINDS:
        assert _shot(kind).pixelColor(6, 15).alpha() == 0
        for state in ({"over": True}, {"over": True, "pressed": True}):
            own = theme.color(fill_role(kind, over=True, pressed="pressed" in state))
            drawn = _shot(kind, **state).pixelColor(6, 15)
            assert max(abs(a - b) for a, b in zip(drawn.getRgb()[:3], own.as_tuple())) <= 24, (kind, state)


@pytest.mark.parametrize("dots", [1.0, 1.25, 1.5, 1.75, 2.0])
@pytest.mark.parametrize("at", [(0.0, 0.0), (0.0, 5.0), (10.3, 5.5)])
def test_a_box_ends_on_whole_pixels_and_its_corners_are_alike(qt_app, in_theme, dots, at):
    """The operator, 28 Dec: "corner issues, bleed for the boxes": the bottom row was half a pixel of colour."""
    in_theme(_of_material("off"))
    from ui.widgets.window_button import paint_window_button
    whole = QImage(round((at[0] + 40) * dots) + 4, round((at[1] + 30) * dots) + 4, QImage.Format.Format_ARGB32_Premultiplied)
    whole.fill(0)
    painter = QPainter(whole)
    painter.scale(dots, dots)
    painter.translate(*at)
    paint_window_button(painter, 40, 30, "minimize", over=True)
    painter.end()
    left, top, right, bottom = _box(whole, lambda colour: colour.alpha() > 0)
    assert left >= at[0] * dots - .02 and right + 1 <= (at[0] + 40) * dots + .02                # inside its button
    assert top >= at[1] * dots - .02 and bottom + 1 <= (at[1] + 30) * dots + .02
    image = whole.copy(left, top, right - left + 1, bottom - top + 1)
    wide, high = image.width(), image.height()
    assert wide > 40 * dots - 2 and high > 30 * dots - 2
    full = image.pixelColor(wide // 5, high // 2).alpha()
    assert full > 0
    for middle in ((wide // 2, 0), (wide // 2, high - 1), (0, high // 2), (wide - 1, high // 2)):
        assert image.pixelColor(*middle).alpha() == full, middle
    reach = round(5 * dots)
    corners = [[image.pixelColor(x if left else wide - 1 - x, y if top else high - 1 - y).alpha()
                for y in range(reach) for x in range(reach)] for left in (True, False) for top in (True, False)]
    assert all(max(abs(a - b) for a, b in zip(corners[0], other)) <= 3 for other in corners[1:])
    assert corners[0][0] < full / 4                                                     # round, and nothing past it


@pytest.mark.parametrize("mode", ["glass", "acrylic", "frosted", "mica", "smoked"])
def test_a_box_wears_the_themes_material(qt_app, mode):
    """Each by what it is known for, against the plain box in the same colour."""
    from ui.widgets.window_button import material_box
    fill = (90, 110, 130, 200)
    box, plain = (material_box(80, 60, 8.0, fill, name, False) for name in (mode, "off"))
    light = lambda image, x, y: image.pixelColor(x, y).lightness()                       # noqa: E731
    assert [box.pixelColor(x, y).alpha() for x in (0, 2, 40) for y in (0, 30)] == [
        plain.pixelColor(x, y).alpha() for x in (0, 2, 40) for y in (0, 30)]             # the glass shows through as much
    assert light(box, 40, 0) > light(box, 40, 30) >= light(box, 40, 59)                  # lit from above
    row = [light(box, x, 30) for x in range(10, 70)]
    assert (sum(abs(a - b) for a, b in zip(row, row[1:])) > 60) is (mode in ("acrylic", "frosted", "smoked"))   # grain
    if mode == "glass":
        assert light(box, 8, 8) > light(box, 70, 50) + 20                                # light falling across
    if mode == "frosted":
        assert sum(row) > sum(light(plain, x, 30) for x in range(10, 70))                # milky
    if mode == "smoked":
        assert sum(row) < sum(light(plain, x, 30) for x in range(10, 70))                # dark
    pressed = material_box(80, 60, 8.0, fill, mode, True)
    assert light(pressed, 40, 59) > light(pressed, 40, 0)                                # pushed in


def _box(image, where):
    dots = [(x, y) for y in range(image.height()) for x in range(image.width()) if where(image.pixelColor(x, y))]
    return min(x for x, _ in dots), min(y for _, y in dots), max(x for x, _ in dots), max(y for _, y in dots)


def _clear_and_solid():
    """A theme whose strokes need the shadow and one whose strokes do not, both with light ink."""
    light = [theme for theme in _themes() if relative_luminance(theme.color("window.titlebar.text")) > .5]
    return [next(theme for theme in light if (_bare(theme) < TITLEBAR_STROKE_FLOOR) is clear) for clear in (True, False)]


@pytest.mark.parametrize("dots", [1.0, 1.25, 1.5, 1.75, 2.0])
def test_the_strokes_stand_in_the_middle_of_their_button(qt_app, in_theme, dots):
    """The operator, 28 Dec: "misaligned glyphs"."""
    in_theme(_clear_and_solid()[1])
    for kind in KINDS:
        image = _shot(kind, dots)
        left, top, right, bottom = _box(image, lambda colour: colour.alpha() > 127 and colour.lightness() > 127)
        assert abs(left - (image.width() - 1 - right)) <= 1 and abs(top - (image.height() - 1 - bottom)) <= 1, kind
        assert right - left >= 10 * dots


@pytest.mark.parametrize("dots", [1.0, 1.5, 2.0])
def test_into_and_out_of_full_screen_are_four_corners_that_stand_apart(qt_app, in_theme, dots):
    """Turned inward they ran into one blot. Control: the square of the maximise button is one piece."""
    in_theme(_clear_and_solid()[1])

    def pieces(kind: str, **state) -> int:
        image = _shot(kind, dots, on_glass=False, **state)
        left = {(x, y) for x in range(image.width()) for y in range(image.height())
                if image.pixelColor(x, y).alpha() > 127 and image.pixelColor(x, y).lightness() > 127}
        count = 0
        while left:
            count, found = count + 1, [left.pop()]
            while found:
                x, y = found.pop()
                for at in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if at in left:
                        left.remove(at)
                        found.append(at)
        return count

    assert pieces("fullscreen") == pieces("fullscreen", restores=True) == 4 and pieces("maximize") == 1


@pytest.mark.parametrize("clear", [True, False])
def test_a_tight_shadow_carries_the_strokes_only_where_the_glass_is_clear(qt_app, in_theme, clear):
    in_theme(_clear_and_solid()[0 if clear else 1])
    for kind in KINDS:
        image = _shot(kind)
        dark = [(x, y) for y in range(image.height()) for x in range(image.width())
                if image.pixelColor(x, y).alpha() and image.pixelColor(x, y).lightness() < 60]
        left, top, _right, _bottom = _box(image, lambda colour: colour.alpha() > 127 and colour.lightness() > 127)
        # The title's cast falls to the lower right; the tight one lies all around.
        assert dark and bool([1 for x, y in dark if y < top]) is clear and bool([1 for x, y in dark if x < left]) is clear
        middle = image.width() // 2, image.height() // 2
        assert max(abs(x - middle[0]) for x, _ in dark) <= 13 and max(abs(y - middle[1]) for _, y in dark) <= 13


def test_on_the_studios_solid_bar_the_strokes_cast_nothing(qt_app, in_theme):
    for theme in _clear_and_solid():
        in_theme(theme)
        for kind in KINDS:
            image = _shot(kind, on_glass=False)
            assert not [1 for y in range(image.height()) for x in range(image.width())
                        if image.pixelColor(x, y).alpha() and image.pixelColor(x, y).lightness() < 60]


@pytest.mark.parametrize("clear", [True, False])
def test_keyboard_focus_is_an_edge_around_the_same_strokes(qt_app, in_theme, clear):
    in_theme(_clear_and_solid()[0 if clear else 1])
    for kind in KINDS:
        resting, focused = _shot(kind), _shot(kind, focused=True)
        wide, high = resting.width(), resting.height()
        for side in ([(wide // 2, d) for d in range(7)], [(wide // 2, high - 1 - d) for d in range(7)],
                     [(d, high // 2) for d in range(7)], [(wide - 1 - d, high // 2) for d in range(7)]):
            assert sum(focused.pixelColor(*at).alpha() > 200 and focused.pixelColor(*at).lightness() > 90
                       and resting.pixel(*at) != focused.pixel(*at) for at in side) >= 2
        rim = [(x, y) for x in range(wide) for y in (0, high - 1)] + [(x, y) for y in range(high) for x in (0, wide - 1)]
        assert all(focused.pixelColor(*at).alpha() < 40 for at in rim)              # nothing is cut off at the button's end


def test_the_buttons_answer_the_pointer_the_keyboard_and_a_screen_reader(qt_app, monkeypatch):
    from ui.settings_dialog import CustomTitleBar
    from ui.widgets import window_button
    drawn = []
    monkeypatch.setattr(window_button, "paint_window_button",
                        lambda _painter, _w, _h, kind, **state: drawn.append((kind, {k for k, on in state.items() if on})))
    bar = CustomTitleBar()
    try:
        bar.resize(600, 40)
        buttons = (bar.minimize_btn, bar.maximize_btn, bar.close_btn)
        assert [button.accessibleName() for button in buttons] == ["Minimise", "Maximise", "Close"]
        for button, kind in zip(buttons, KINDS[1:4]):
            assert not button.text() and not button.focusPolicy() & Qt.FocusPolicy.ClickFocus   # a click leaves no edge
            QCoreApplication.sendEvent(button, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
            button.grab()
            assert drawn[-1] == (kind, {"over"})
            QCoreApplication.sendEvent(button, QEvent(QEvent.Type.Leave))
            button.grab()
            assert drawn[-1] == (kind, set())
        bar.maximize_btn.set_restores(True)
        bar.maximize_btn.grab()
        assert drawn[-1] == ("maximize", {"restores"}) and bar.maximize_btn.accessibleName() == "Restore"
    finally:
        bar.deleteLater()


def test_the_buttons_stand_in_line_with_the_title_and_the_page(qt_app, settings_manager):
    """The operator, 28 Dec: "weak and misplaced"."""
    from PySide6.QtGui import QFontMetrics
    from ui.settings_dialog import SettingsDialog

    settings_manager.set("sources.folders", ["C:/Wallpapers"])
    dialog = SettingsDialog(settings_manager)
    try:
        dialog.show()
        QCoreApplication.processEvents()
        bar, title = dialog.title_bar, dialog.title_bar.title_label
        words = title.contentsRect()
        metrics = QFontMetrics(title.font())
        baseline = words.top() + (words.height() - metrics.height()) / 2 + metrics.ascent()
        capitals = title.mapTo(dialog, QPoint(0, 0)).y() + baseline - metrics.capHeight() / 2
        for button in (bar.minimize_btn, bar.maximize_btn, bar.close_btn):
            assert abs(button.mapTo(dialog, QPoint(0, 0)).y() + button.height() / 2 - capitals) <= 1
        page = dialog.content_stack
        assert bar.close_btn.mapTo(dialog, QPoint(40, 0)).x() == page.mapTo(dialog, QPoint(page.width(), 0)).x()
    finally:
        dialog.close()
        dialog.deleteLater()


def test_settings_opens_with_no_window_button_in_focus(qt_app, settings_manager):
    from PySide6.QtCore import QCoreApplication
    from ui.settings_dialog import SettingsDialog

    settings_manager.set("sources.folders", ["C:/Wallpapers"])
    dialog = SettingsDialog(settings_manager)
    try:
        dialog.show()
        dialog.activateWindow()
        QCoreApplication.processEvents()
        bar = dialog.title_bar
        assert dialog.focusWidget() not in (bar.minimize_btn, bar.maximize_btn, bar.close_btn)
    finally:
        dialog.close()
        dialog.deleteLater()


def test_both_kinds_of_theme_are_shipped():
    assert len({_bare(theme) < TITLEBAR_STROKE_FLOOR for theme in _themes()}) == 2


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_what_is_off_on_a_panel_is_read_and_quieter_than_what_is_on(theme):
    words, quiet = (_worst(theme, _SUBSECTION, ink) for ink in (theme.color("text.primary"), theme.derived_color("panel.off_text")))
    assert min(DISABLED_TEXT_FLOOR, words * QUIET_WORDS_SHARE) - ROUNDING <= quiet <= words * .9
    fill = Rgba(*theme.color("panel.subsection.surface").as_tuple()[:3])
    assert contrast_ratio(theme.derived_color("panel.off_line"), fill) < 2.0                    # and no bright slider


def test_usage_ratio_is_a_panel_like_the_group_boxes(qt_app, settings_manager):
    """It was a solid slab in colours of its own among panels that let the material through (operator, 28 Dec)."""
    from PySide6.QtWidgets import QGroupBox, QVBoxLayout, QWidget
    from ui.tabs import shared_styles
    from ui.tabs.sources_tab import SourcesTab
    from ui.widgets.control_shadow import GROUP_FRAME_SHADOW, apply_shadows_to_existing

    tab, box = SourcesTab(settings_manager), QGroupBox("One")
    try:
        shared_styles.style_group_box(box)
        QVBoxLayout(host := QWidget()).addWidget(box)
        for root in (tab, host):
            apply_shadows_to_existing(root)
        frame = tab.ratio_frame
        assert shared_styles.SUBSECTION_DIVIDER_STYLE in frame.styleSheet() and shared_styles.SUBSECTION_DIVIDER_STYLE in box.styleSheet()
        ours, theirs = frame._settings_cast_shadow_helper, box._settings_cast_shadow_helper
        assert ours.panel and theirs.panel and ours.radius == theirs.radius and ours.config == theirs.config == GROUP_FRAME_SHADOW
    finally:
        tab.deleteLater()
        host.deleteLater()


def test_the_page_draws_them_and_says_why_it_is_off(qt_app, settings_manager):
    from sources.rss.pools import WallpaperPoolSelection, write_pool_selection
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.settings_theme_qss import render_qss_color
    from ui.tabs.sources_tab import SourcesTab

    write_pool_selection(settings_manager, WallpaperPoolSelection(False, (), "latest"))
    settings_manager.set("sources.rss_feeds", ["https://example.test/feed.xml"])
    tab = SourcesTab(settings_manager)
    theme = get_active_settings_theme()
    try:
        for folders in (["C:/Wallpapers"], [], ["C:/Wallpapers"]):
            settings_manager.set("sources.folders", folders)
            tab._load_sources()
            ink = render_qss_color(theme.color("text.primary") if folders else theme.derived_color("panel.off_text"))
            for figure in (tab.local_ratio_label, tab.rss_ratio_label):
                assert f"color: {ink};" in figure.styleSheet()
            quiet = render_qss_color(theme.derived_color("panel.off_line"))
            assert (quiet in tab.ratio_frame.styleSheet()) is not bool(folders)
            assert tab.ratio_slider.isEnabled() is bool(folders)
            assert tab.ratio_reason.isHidden() is bool(folders)
    finally:
        tab.deleteLater()
