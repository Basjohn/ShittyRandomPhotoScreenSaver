"""Every button, tab, folding heading and segment of Settings shows its part of one sheet of the theme's material that
lies across its page (operator, 28 Dec: "a dense readable one"; a light of its own on each: "makes them look cheap";
the plain fill: "lacking material entirely"). In every shipped theme their words stay readable on it."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QAbstractButton, QCheckBox, QRadioButton, QWidget

from ui.settings_surface_composition import _CONTENT, _SIDEBAR, _SUBSECTION, _surface
from ui.settings_theme_spec import Rgba
from ui.theme_semantics import composite_over, contrast_ratio
from ui.widgets import material_relief
from ui.widgets.material_relief import RAISED, RaisedButton, body_of, body_share, deeper_under, panel_share, sheet_shares

ROOT = Path(__file__).resolve().parents[1]
#: (fill, words, what lies under it)
WORDS = (("control.button.surface", "control.button.text", _SUBSECTION),
         ("control.setup_action.surface", "control.setup_action.text", _SUBSECTION),
         ("control.mode.surface", "control.mode.text", _SUBSECTION),
         ("control.mode.checked_surface", "", _SUBSECTION),
         ("about.link.surface", "about.link.text", _SUBSECTION),
         ("navigation.tab.surface", "navigation.tab.text", _SIDEBAR),
         ("navigation.tab.selected_surface", "navigation.tab.selected_text", _SIDEBAR),
         ("navigation.subtab.surface", "navigation.subtab.text", _CONTENT),
         ("navigation.subtab.selected_surface", "navigation.subtab.text", _CONTENT),
         ("bucket.closed.surface", "bucket.closed.text", _SUBSECTION),
         ("bucket.open.surface", "bucket.open.text", _SUBSECTION))


def _themes():
    from tools.shipped_themes import shipped_themes
    return [entry.theme for entry in shipped_themes(ROOT / "themes")]


@lru_cache(maxsize=None)
def _ends_of(mode: str, fill: tuple[int, int, int, int]) -> tuple[QColor, QColor]:
    """The darkest and the lightest place of a material's body, each as large as a letter's stroke and its surroundings."""
    tile = body_of(RAISED[mode], QColor(*fill))
    small = tile.scaled(tile.width() // 6, tile.height() // 6, Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
    places = [small.pixelColor(x, y) for y in range(small.height()) for x in range(small.width())]
    return tuple(end(places, key=lambda place: place.alphaF() * (2 * place.lightnessF() - 1)) for end in (min, max))


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_the_words_stay_readable_on_it(theme):
    raised = RAISED.get(theme.backdrop.mode)
    if raised is None:
        return                                              # a flat theme has none
    colors = {role: theme.color(role) for stack in (_SUBSECTION, _SIDEBAR, _CONTENT) for role in stack}

    def reads(fill, ink, stack, *lays):
        worst = 99.0
        for desktop in (0, 255):
            ground = composite_over(fill, _surface(theme.material_tint(), colors, stack, desktop))
            for lay in lays:
                ground = composite_over(lay, ground)
            worst = min(worst, contrast_ratio(composite_over(ink, ground), ground))
        return worst

    for role, words, stack in WORDS:
        fill, ink = theme.color(role), theme.color(words) if words else theme.mode_state_ink("checked")
        shown = QColor(*fill.as_tuple())
        light, deep = sheet_shares(raised, shown)
        plain, turns = reads(fill, ink, stack), [turn for _at, turn in raised.sheet]
        for turn, end in ((min(turns), 0), (max(turns), 1)):
            lays = [Rgba(255, 255, 255, round(255 * light * turn)) if turn > 0 else Rgba(0, 0, 0, round(-255 * deep * turn))]
            if raised.body:
                place = _ends_of(theme.backdrop.mode, fill.as_tuple())[end]
                lays += [Rgba(0, 0, 0, round(255 * deeper_under(raised, shown))),
                         Rgba(place.red(), place.green(), place.blue(), round(255 * place.alphaF() * body_share(raised, shown)))]
            assert reads(fill, ink, stack, *lays) >= min(.97 * plain, 4.4), role


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_the_small_words_on_a_panel_lose_nothing_by_its_material(theme):
    """It lies under the panel's fill, on every panel."""
    from ui.settings_surface_composition import _GROUP

    raised = RAISED.get(theme.backdrop.mode)
    if raised is None or not raised.body:
        return
    fill, ink = theme.color("panel.group.surface"), theme.color("text.secondary")
    shown, colors = QColor(*fill.as_tuple()), {role: theme.color(role) for role in _GROUP}
    share, below = panel_share(shown), _GROUP[:_GROUP.index("panel.group.surface")]

    def reads(place):
        worst = 99.0
        for desktop in (0, 255):
            ground = _surface(theme.material_tint(), colors, below, desktop)
            if place is not None:
                ground = composite_over(Rgba(0, 0, 0, round(255 * min(1.0, deeper_under(raised, shown) * share))), ground)
                ground = composite_over(Rgba(place.red(), place.green(), place.blue(),
                                             round(255 * place.alphaF() * min(1.0, body_share(raised, shown) * share))), ground)
            ground = composite_over(fill, ground)
            worst = min(worst, contrast_ratio(composite_over(ink, ground), ground))
        return worst

    for place in _ends_of(theme.backdrop.mode, fill.as_tuple()):
        assert reads(place) >= min(.96 * reads(None), 4.4)


def test_each_material_is_told_from_every_other_on_the_same_button(qt_app, monkeypatch):
    """Operator, 29 Dec: "the surface is always frosted regardless". No material's pattern is another's, only stronger or
    weaker, which is what one common sheet for all five made of them."""

    owner, cuts = QWidget(), {}
    owner.resize(220, 34)
    for mode in RAISED:
        monkeypatch.setattr(material_relief, "get_active_settings_theme",
                            lambda mode=mode: SimpleNamespace(backdrop=SimpleNamespace(mode=mode)))
        image = _laid(owner)
        light = [pixel.alphaF() * (pixel.redF() - .16) for y in range(6, 28) for x in range(8, 212)
                 for pixel in [image.pixelColor(x, y)]]
        mean = sum(light) / len(light)
        cuts[mode] = [one - mean for one in light]

    def alike(first, second):
        mine, other = (sum(one * one for one in cut) for cut in (first, second))
        if min(mine, other) < 1e-6 * len(first):                    # a flat one: like another flat one only
            return float(max(mine, other) < 1e-6 * len(first))
        return sum(a * b for a, b in zip(first, second)) / (mine * other) ** .5

    pairs = {(a, b): round(alike(cuts[a], cuts[b]), 2) for a in cuts for b in cuts if a < b}
    assert max(pairs.values()) < .6, pairs


@pytest.fixture
def glass(monkeypatch):
    """The active theme with a material."""
    from dataclasses import replace

    from ui.settings_theme_runtime import get_active_settings_theme
    theme = get_active_settings_theme()
    theme = replace(theme, backdrop=replace(theme.backdrop, mode="glass"))
    monkeypatch.setattr(material_relief, "get_active_settings_theme", lambda: theme)


def _laid(owner: QWidget, fill: QColor = QColor(40, 40, 40)) -> QImage:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter
    image = QImage(owner.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    material_relief.lay_raised(painter, owner, QRectF(owner.rect()), 6.0, fill)
    painter.end()
    return image


@pytest.mark.parametrize("mode", tuple(RAISED))
def test_two_buttons_show_two_parts_of_one_sheet_which_scrolls_with_them(qt_app, monkeypatch, mode):
    from PySide6.QtWidgets import QScrollArea

    monkeypatch.setattr(material_relief, "get_active_settings_theme",
                        lambda: SimpleNamespace(backdrop=SimpleNamespace(mode=mode)))
    scroll, page = QScrollArea(), QWidget()
    first, second = QWidget(page), QWidget(page)
    page.resize(900, 2000), first.setGeometry(20, 20, 200, 32), second.setGeometry(228, 20, 200, 32)
    scroll.setWidget(page)
    scroll.resize(920, 300)
    try:
        before = _laid(first)
        assert before != _laid(second) and before != _laid(first, QColor(120, 120, 120))
        scroll.verticalScrollBar().setValue(120)
        assert material_relief._page_place(first) == QPointF(20, 20) and _laid(first) == before
        # Where the second begins, the first one's sheet goes on: a wider first button shows it.
        first.resize(408, 32)
        row, wide = _laid(second), _laid(first)
        # Check above and below the words too. A reflection starting afresh on each
        # control can leave the middle of the row unchanged.
        assert all(abs(row.pixelColor(x, y).alpha() - wide.pixelColor(208 + x, y).alpha()) <= 4
                   for y in (4, 10, 16, 24, 27) for x in range(20, 180))
    finally:
        scroll.deleteLater()


def test_every_button_of_every_page_has_it(qt_app, tmp_path, glass, monkeypatch):
    from core.settings.settings_manager import SettingsManager
    from ui import settings_dialog as module
    from ui.widgets import continuous_border, segmented_choice, shader_strip, two_line_button
    from ui.styled_popup import _ColorPickerDialog
    from ui.widgets.window_button import WindowButton

    laid, real = set(), material_relief.lay_raised

    def spy(painter, owner, rect, *rest):
        if rect.width() > .8 * owner.width():               # all of it, not only the chosen part of a row
            laid.add(owner)
        real(painter, owner, rect, *rest)

    for holder in (material_relief, module, continuous_border, segmented_choice, shader_strip, two_line_button):
        monkeypatch.setattr(holder, "lay_raised", spy)
    dialog = module.SettingsDialog(SettingsManager(application="raised", storage_base_dir=tmp_path))
    dialog.resize(1300, 780)
    picker = _ColorPickerDialog(QColor(200, 40, 40), None, "One", False)

    def plain(window):
        window.grab(), window.grab()
        return [(type(control).__name__, control.toolTip()) for control in window.findChildren(QWidget)
                if isinstance(control, (QAbstractButton, segmented_choice.SegmentedChoice)) and control.isVisibleTo(window)
                and control.isEnabled() and control.width() > 6 and control not in laid
                and not isinstance(control, (QCheckBox, QRadioButton, WindowButton))]

    try:
        for key, view in (("sources", None), ("display", None), ("widgets", {"subtab_id": "setup"}),
                          ("widgets", {"subtab_id": "defaults"}), ("visualizers", None), ("scene3d", None), ("themes", None),
                          ("about", None)):
            dialog._switch_tab(dialog._tab_index_for_key(key))
            if view is not None:
                dialog._tab_widgets[key].restore_view_state(view)
                for heading in dialog._tab_widgets[key].findChildren(continuous_border.BucketToggle):
                    if heading.isVisibleTo(dialog):
                        heading.setChecked(True)
            assert not plain(dialog), (key, view)
        assert not plain(picker)
    finally:
        dialog.deleteLater()
        picker.deleteLater()


def test_what_is_switched_off_is_plain(qt_app, glass):
    button = RaisedButton("Enable All", "control.setup_action", (8.0, 15.0))
    button.resize(80, 32)
    nothing = QImage(button.size(), QImage.Format.Format_ARGB32_Premultiplied)
    nothing.fill(Qt.GlobalColor.transparent)
    assert _laid(button) != nothing
    button.setEnabled(False)
    assert _laid(button) == nothing
    button.deleteLater()


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_slider_stands_out_from_its_panel_and_more_than_one_that_is_off(theme):
    from ui.settings_surface_composition import (
        _SUBSECTION, SLIDER_FILL_FLOOR, SLIDER_HANDLE_EDGES, SLIDER_HANDLE_FLOOR, SWITCHED_OFF_FRAMES, _surface,
        project_settings_composition)
    from ui.theme_semantics import composite_over, contrast_ratio

    surfaces = [_surface(theme.material_tint(), {role: theme.color(role) for role in _SUBSECTION}, _SUBSECTION, desktop)
                for desktop in (0, 255)]

    def stands(color):
        return min(contrast_ratio(composite_over(color, surface), surface) for surface in surfaces)

    assert SLIDER_FILL_FLOOR > SWITCHED_OFF_FRAMES[0][1]
    assert max(stands(stop.color) for stop in theme.gradient("slider.fill.surface").stops) >= SLIDER_FILL_FLOOR - .02
    assert all(stands(theme.color(role)) >= SLIDER_HANDLE_FLOOR - .02 for role in SLIDER_HANDLE_EDGES)
    # Without edges the handle's own fill is what is seen.
    colors, _native = project_settings_composition(theme, 0.0, borderless=True)
    for role in SLIDER_HANDLE_EDGES:
        fill = role.replace("border", "surface")
        drawn = colors.get(f"@{fill}") or [stop.color for stop in theme.gradients[fill].stops]
        assert colors[role].a == 0 and max(map(stands, drawn)) >= SLIDER_HANDLE_FLOOR - .02, role


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_switched_off_row_is_one_clear_step_down_in_every_theme(theme):
    from ui.settings_surface_composition import _GROUP, _SUBSECTION, SWITCHED_OFF_WORDS, _is_light_ink

    own = 0 if _is_light_ink(theme.colors["text.primary"]) else 255
    colors = {role: theme.color(role) for role in (*_GROUP, *_SUBSECTION)}
    panels = [_surface(theme.material_tint(), colors, stack, desktop)
              for stack in (_GROUP, _SUBSECTION) for desktop in (own, 128)]

    def stands(role):
        return min(contrast_ratio(composite_over(theme.color(role), panel), panel) for panel in panels)

    for role in SWITCHED_OFF_WORDS:
        assert 2.9 <= stands(role) <= 3.4, role                                 # read, and no stronger
        assert stands("control.checkbox.text") >= 1.8 * stands(role), role      # and plainly not a live row's words


@pytest.mark.parametrize("theme", _themes(), ids=lambda theme: theme.name)
def test_a_popups_main_button_is_filled_apart_from_the_other_and_reads(theme):
    from tools.showcase_match import oklab
    from ui.settings_surface_composition import MAIN_BUTTON_FILL

    for body in ("popup.container.surface", "color_picker.window"):
        for desktop in (0, 255):
            ground = composite_over(theme.color(body), Rgba(desktop, desktop, desktop))
            main, other = (composite_over(fill, ground) for fill in (
                theme.derived_color(MAIN_BUTTON_FILL[1:]), theme.color("control.button.surface")))
            one, two = (oklab([fill.r, fill.g, fill.b]) for fill in (main, other))
            assert sum((a - b) ** 2 for a, b in zip(one, two)) ** .5 >= .08, body
            ink = theme.derived_color("popup.main.text")
            assert contrast_ratio(composite_over(ink, main), main) >= 4.5, body


def test_the_main_button_of_a_popup_is_drawn_filled(qt_app):
    from ui.styled_popup import StyledPopup
    from ui.widgets.outlined_button import OutlinedButton

    popup = StyledPopup(None, "Title", "Words", buttons=[("No", "no"), ("No", "yes")], default_button_index=1)
    other, main = popup.findChildren(OutlinedButton)
    for button in (other, main):
        button.resize(96, 32)
    from tools.showcase_match import oklab

    seen = [oklab([place.red(), place.green(), place.blue()])
            for place in (button.grab().toImage().pixelColor(12, 16) for button in (main, other))]
    assert sum((a - b) ** 2 for a, b in zip(*seen)) ** .5 >= .08      # by the fill: the words and the line are elsewhere
    popup.deleteLater()


def test_a_popups_main_button_reads_and_takes_the_keyboards_marker_as_it_is_drawn(qt_app):
    """On the drawn material, whose light a flat fill does not know: words at 4.5:1, the marker at 3:1."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QDialogButtonBox
    from tools.shipped_themes import shipped_themes
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.styled_popup import StyledPopup, _ColorPickerDialog
    from ui.widgets.outlined_button import OutlinedButton

    def drawn(window, button):
        window.resize(window.sizeHint())
        window.layout().activate()
        qt_app.processEvents()
        picture = window.grab().toImage()
        scale, at, high = picture.devicePixelRatio(), button.mapTo(window, QPoint(0, 0)), button.height()
        places = (picture.pixelColor(round((at.x() + x) * scale), round((at.y() + y) * scale))
                  for x in range(6, 13) for y in range(high // 2 - 5, high // 2 + 6))
        return [Rgba(place.red(), place.green(), place.blue()) for place in places]

    before, misses = get_active_settings_theme(), []
    try:
        for entry in shipped_themes(Path(__file__).resolve().parents[1] / "themes", builtin=True):
            theme = entry.theme
            set_active_settings_theme(theme, force_refresh=True)
            popup = StyledPopup(None, "Title", "Words", buttons=[("No", "no"), ("Yes", "yes")], default_button_index=1)
            dialog = _ColorPickerDialog(QColor("red"), None, "Colour", True)
            ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            ink = theme.derived_color("popup.main.text")
            edge, halo = theme.focus_edge("main", True)
            for window, button in ((popup, next(b for b in popup.findChildren(OutlinedButton) if b.main)), (dialog, ok)):
                fills = drawn(window, button)
                words = min(contrast_ratio(composite_over(ink, fill), fill) for fill in fills)
                grounds = [Rgba(halo.r, halo.g, halo.b)] if halo.a else fills
                mark = min(contrast_ratio(composite_over(edge, ground), ground) for ground in grounds)
                if words < 4.5 or mark < 3.0:
                    misses.append((entry.name, type(window).__name__, round(words, 2), round(mark, 2)))
                window.deleteLater()
            qt_app.processEvents()
    finally:
        set_active_settings_theme(before)
    assert not misses


def test_a_switched_off_segments_words_are_drawn_as_other_switched_off_words_are(qt_app):
    from PySide6.QtCore import QPoint
    from tools.shipped_themes import shipped_themes
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.widgets.segmented_choice import SegmentedChoice

    def picture(theme, word):
        choice = SegmentedChoice([("a", "High"), ("b", word)])
        choice.resize(240, 32)
        choice.set_item_enabled("b", False)
        image = QImage(480, 64, QImage.Format.Format_ARGB32)
        image.setDevicePixelRatio(2.0)
        panel = _surface(theme.material_tint(), {role: theme.color(role) for role in _SUBSECTION}, _SUBSECTION, 0)
        image.fill(QColor(panel.r, panel.g, panel.b))
        choice.render(image, QPoint())
        choice.deleteLater()
        return image

    def rgba(color):
        return Rgba(color.red(), color.green(), color.blue())

    before, misses = get_active_settings_theme(), []
    try:
        for entry in shipped_themes(Path(__file__).resolve().parents[1] / "themes", builtin=True):
            set_active_settings_theme(entry.theme, force_refresh=True)
            worded, blank = picture(entry.theme, "MMMM"), picture(entry.theme, " ")
            # Where the word covers most, and what lies under it there.
            ink, ground = max(((rgba(worded.pixelColor(x, y)), rgba(blank.pixelColor(x, y)))
                               for x in range(280, 440) for y in range(16, 48)),
                              key=lambda pair: contrast_ratio(*pair))
            meant = composite_over(entry.theme.color("control.mode.disabled_text"), ground)
            drawn, wanted = contrast_ratio(ink, ground), contrast_ratio(meant, ground)
            if abs(drawn - wanted) > .15 * wanted:
                misses.append((entry.name, round(drawn, 2), round(wanted, 2)))
    finally:
        set_active_settings_theme(before)
    assert not misses, (len(misses), misses[:6])


@pytest.mark.parametrize("words", ("Short.", "A line that makes the popup a good deal wider than that. " * 3))
def test_a_popups_buttons_catch_the_light_of_glass_at_any_size(qt_app, monkeypatch, words):
    """A small window could lie whole in the dark between two reflections, and its buttons were plain brown then."""
    from tests._invisible_windows import keep_off_screen
    from ui.styled_popup import StyledPopup
    from ui.widgets.outlined_button import OutlinedButton

    popup = keep_off_screen(StyledPopup(None, "Title", words, buttons=[("No", "no"), ("Yes", "yes")]))
    popup.resize(popup.sizeHint())
    popup.show()                                    # the buttons get their places
    qt_app.processEvents()
    monkeypatch.setattr(material_relief, "get_active_settings_theme",
                        lambda: SimpleNamespace(backdrop=SimpleNamespace(mode="glass")))
    try:
        for button in popup.findChildren(OutlinedButton):
            cut, middle = _laid(button), button.height() // 2
            places = [cut.pixelColor(x, middle) for x in range(8, button.width() - 8)]
            lit = sum(place.red() > 128 and place.alpha() >= 9 for place in places) / len(places)
            assert lit > .25, (button.text(), lit)
    finally:
        monkeypatch.undo()
        popup.deleteLater()


def test_the_colour_dialogs_buttons_have_their_whole_shadow_and_end_with_its_fields(qt_app):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QDialogButtonBox, QSpinBox
    from ui.styled_popup import _ColorPickerDialog
    from tests._invisible_windows import keep_off_screen
    from ui.settings_theme_runtime import get_active_settings_theme

    dialog = _ColorPickerDialog(QColor("red"), None, "Colour", True)
    dialog.resize(dialog.sizeHint())
    keep_off_screen(dialog).show()                  # Qt takes the box's layout anew when it is first shown
    qt_app.processEvents()
    box = dialog.findChild(QDialogButtonBox)
    ok, cancel = (box.button(getattr(QDialogButtonBox.StandardButton, name)) for name in ("Ok", "Cancel"))
    shadow = get_active_settings_theme().shadow("button.pill")
    try:
        assert box.height() - max(ok.geometry().bottom(), cancel.geometry().bottom()) > shadow.offset_y
        first, second = sorted((ok.geometry(), cancel.geometry()), key=lambda place: place.left())
        assert second.left() - first.right() > shadow.offset_x
        ends = {max(thing.mapTo(dialog, QPoint(thing.width(), 0)).x() for thing in things)
                for things in ((ok, cancel), dialog.findChildren(QSpinBox))}
        assert len(ends) == 1, ends
    finally:
        dialog.deleteLater()
