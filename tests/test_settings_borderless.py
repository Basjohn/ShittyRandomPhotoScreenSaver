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
    BORDERLESS_FIELD_CONTRAST, BORDERLESS_FIELD_ROLES, BORDERLESS_STEPPER_ROLES, BUCKET_RAIL_ROLE,
    project_settings_composition,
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
                    and role not in BORDERLESS_STEPPER_ROLES and role != "control.input.text":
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


def _stepper_worst(colors, native, stepper, fields):
    from ui.settings_surface_composition import _SUBSECTION, _surface
    from ui.theme_semantics import composite_over, contrast_ratio
    return min(contrast_ratio(composite_over(colors[stepper], s), s)
               for r in fields for pole in (0, 255)
               for s in (_surface(native, colors, (*_SUBSECTION, r), pole),))


@pytest.mark.parametrize("borderless", (False, True))
def test_stepper_dots_and_knobs_stay_visible_on_the_field_with_or_without_edges(borderless):
    """The spin-box dots and the combo knob keep the non-text contrast floor against the resting field fill in both
    modes (they vanished into the field in many themes, 5 Dec), and against every fill Borderless moved."""
    from ui.settings_surface_composition import (
        BORDERLESS_STEPPER_CONTRAST, RESTING_STEPPER_ROLES, STEPPER_FIELD_ROLES,
    )
    checked = 0
    for theme in _themes():
        colors, native = project_settings_composition(theme, 0.0, borderless=borderless)
        fields = [r for r in STEPPER_FIELD_ROLES if r in colors]
        for stepper in RESTING_STEPPER_ROLES:
            worst = _stepper_worst(colors, native, stepper, fields)
            # Reaches the floor, or is the best a move toward black or white can reach on this fill.
            raw = {**colors, stepper: theme.colors[stepper]}
            assert worst >= BORDERLESS_STEPPER_CONTRAST - .02 or worst > _stepper_worst(raw, native, stepper, fields), (
                theme.name, stepper, worst)
            checked += 1
    assert checked


def test_a_stepper_authored_in_its_field_colour_is_moved_and_a_readable_one_is_left_alone():
    """Control: a dot authored as the field's own colour is invisible until the projection moves it; one that
    already stands apart keeps its authored colour."""
    from dataclasses import replace
    from ui.settings_surface_composition import BORDERLESS_STEPPER_CONTRAST, STEPPER_FIELD_ROLES
    from ui.settings_theme_spec import Rgba
    base = DEFAULT_DARK_SETTINGS_THEME
    field = base.colors["control.input.surface"]
    hidden = replace(base, colors={**base.colors, "control.stepper.surface": Rgba(field.r, field.g, field.b, 255)})
    colors, native = project_settings_composition(hidden, 0.0)
    raw = {**colors, "control.stepper.surface": hidden.colors["control.stepper.surface"]}
    assert _stepper_worst(raw, native, "control.stepper.surface", STEPPER_FIELD_ROLES) < BORDERLESS_STEPPER_CONTRAST
    assert _stepper_worst(colors, native, "control.stepper.surface", STEPPER_FIELD_ROLES) >= BORDERLESS_STEPPER_CONTRAST - .02
    far = Rgba(*(0 if c >= 128 else 255 for c in (field.r, field.g, field.b)), 255)
    apart = replace(base, colors={**base.colors, "control.stepper.surface": far})
    kept, _ = project_settings_composition(apart, 0.0)
    assert (kept["control.stepper.surface"].r, kept["control.stepper.surface"].g, kept["control.stepper.surface"].b) == (far.r, far.g, far.b)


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


def _open_dialog(tmp_path, *, stored=None):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication
    from core.animation import AnimationManager
    from core.settings.settings_manager import SettingsManager
    from ui.settings_dialog import SettingsDialog
    from tests._invisible_windows import keep_off_screen
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="borderless_dialog", storage_base_dir=tmp_path)
    manager.set("sources.folders", [str(tmp_path)])      # a configured source: closing never asks about one
    if stored is not None:
        manager.set(SETTINGS_BORDERLESS_KEY, stored)
    dialog = SettingsDialog(manager, AnimationManager())
    keep_off_screen(dialog)
    dialog._switch_tab(dialog._tab_index_for_key("themes"), animate=False)
    for _ in range(6):
        QCoreApplication.processEvents()
    return manager, dialog


def _close_dialog(manager, dialog):
    from PySide6.QtCore import QCoreApplication, QEvent
    dialog.close()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    manager.flush(timeout=5.0)


def test_the_two_borderless_buttons_are_one_shared_two_line_treatment(tmp_path):
    from ui.tabs import shared_styles
    from ui.widgets.two_line_button import TwoLineButton
    manager, dialog = _open_dialog(tmp_path)
    try:
        themes = dialog.themes_tab
        pair = (themes.borderless_settings_btn, themes.borderless_btn)
        for button in pair:
            assert isinstance(button, TwoLineButton) and button.isCheckable()
            first, second = button.lines()
            assert button.text() == f"{first}\n{second}"             # one button, two lines
            assert button.accessibleName() == f"{first} {second}"
            assert button.height() > button.fontMetrics().height() * 1.8      # room for both lines, laid out
        assert pair[0].lines()[0] == pair[1].lines()[0] and pair[0].lines()[1] != pair[1].lines()[1]
        assert pair[0].styleSheet() == pair[1].styleSheet() != ""
        assert themes._page_stack.widget(0).isAncestorOf(pair[0])
        assert themes._page_stack.widget(1).isAncestorOf(pair[1])
    finally:
        _close_dialog(manager, dialog)


def _ink_in_bands(button):
    """Pixels per label line that differ visibly from the button's own fill, read from real painted pixels."""
    image = button.grab().toImage()
    fill = image.pixelColor(10, button.height() // 2)

    def luma(c):
        return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    h1, h2 = button._line_heights()
    top = (button.height() - (h1 + h2 - 2)) // 2
    bands = ((top, top + h1 - 2), (top + h1 - 2, top + h1 - 2 + h2))
    counts = []
    for y0, y1 in bands:
        counts.append(sum(1 for y in range(y0, y1) for x in range(20, image.width() - 20)
                          if abs(luma(image.pixelColor(x, y)) - luma(fill)) > 40))
    return counts


def test_the_two_line_label_paints_both_lines_in_every_state_and_the_row_is_one_band(tmp_path):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtCore import Qt
    manager, dialog = _open_dialog(tmp_path)
    try:
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)    # laid out, never on a real screen
        dialog.resize(1280, 760)
        dialog.show()
        for _ in range(6):
            QCoreApplication.processEvents()
        themes = dialog.themes_tab
        for button, link, filt in ((themes.borderless_settings_btn, themes.settings_keep_synced, themes.settings_theme_filter),
                                   (themes.borderless_btn, themes.widget_keep_synced, themes.widget_theme_filter)):
            themes._select_page(0 if button is themes.borderless_settings_btn else 1)
            QCoreApplication.processEvents()
            # One band: the Linked button, the two-line button and the filter share one height.
            assert link.height() == button.height() == filt.height()
            # The label is painted by the button itself: no child that could take a click.
            assert not [c for c in button.children() if c.isWidgetType()]
            for state in ("resting", "checked", "disabled"):
                button.setChecked(state == "checked")
                button.setEnabled(state != "disabled")
                QCoreApplication.processEvents()
                first, second = _ink_in_bands(button)
                assert first > 10 and second > 10, (state, first, second)
            button.setEnabled(True)
            button.setChecked(False)
    finally:
        _close_dialog(manager, dialog)


def test_pressing_the_button_stores_and_applies_live_and_unpressing_restores(tmp_path):
    from PySide6.QtCore import QCoreApplication
    from ui.settings_theme_runtime import get_active_settings_theme
    manager, dialog = _open_dialog(tmp_path)
    try:
        button = dialog.themes_tab.borderless_settings_btn
        theme = get_active_settings_theme()
        border = next(r for r in theme.colors if is_decorative_border_role(r) and theme.colors[r].a > 0)
        assert not button.isChecked() and manager.get(SETTINGS_BORDERLESS_KEY) is False
        assert theme.color(border).a > 0
        button.click()
        QCoreApplication.processEvents()
        assert manager.get(SETTINGS_BORDERLESS_KEY) is True and settings_borderless()
        assert get_active_settings_theme().color(border).a == 0
        button.click()
        QCoreApplication.processEvents()
        assert manager.get(SETTINGS_BORDERLESS_KEY) is False and not settings_borderless()
        assert get_active_settings_theme().color(border).a > 0
    finally:
        _close_dialog(manager, dialog)


def test_a_stored_on_value_is_applied_when_the_dialog_opens_and_the_button_shows_it(tmp_path):
    manager, dialog = _open_dialog(tmp_path, stored=True)
    try:
        assert settings_borderless() and dialog.themes_tab.borderless_settings_btn.isChecked()
    finally:
        _close_dialog(manager, dialog)


def test_on_paints_no_bucket_header_border_but_the_rails_still_paint(tmp_path):
    """Native pixels of the real bucket header and rail body: the header's stroke goes, the rails stay."""
    from PySide6.QtCore import QCoreApplication, QPoint
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from tests._invisible_windows import keep_off_screen
    from ui.tabs.shared_styles import build_bucket_toggle
    from ui.settings_theme_runtime import apply_settings_borderless
    from PySide6.QtWidgets import QApplication, QLabel
    QApplication.instance() or QApplication([])
    host = QWidget()
    layout = QVBoxLayout(host)
    toggle, body, children = build_bucket_toggle(layout, "Parent", expanded=True)
    children.addWidget(QLabel("A row"))
    host.resize(500, 240)
    keep_off_screen(host).show()
    try:
        def settle():
            for _ in range(4):
                QCoreApplication.processEvents()

        def header_edge_and_rail():
            image = host.grab().toImage()
            dpr = image.devicePixelRatio()
            top_left = toggle.mapTo(host, QPoint(0, 0))
            edge = image.pixelColor(round((top_left.x() + toggle.width() / 2) * dpr),
                                    round((top_left.y() + 0.5) * dpr))
            inside = image.pixelColor(round((top_left.x() + toggle.width() / 2) * dpr),
                                      round((top_left.y() + 4) * dpr))
            x = round(body.mapTo(host, QPoint(0, 0)).x() + body.layout().contentsMargins().left() / 2.0)
            y = round(body.mapTo(host, QPoint(0, 0)).y() + 3)
            rail = image.pixelColor(round(x * dpr), round(y * dpr))
            beside = image.pixelColor(round((x + 4) * dpr), round(y * dpr))
            return edge, inside, rail, beside
        settle()
        off_edge, inside, off_rail, beside = header_edge_and_rail()
        assert off_rail != beside                                  # off: a rail is painted
        apply_settings_borderless(True)
        settle()
        on_edge, inside, on_rail, beside = header_edge_and_rail()
        assert on_edge != off_edge                                 # on: the header's stroke is gone
        assert on_rail == off_rail and on_rail != beside           # the rail is unchanged and still painted
    finally:
        project_settings_borderless(False)
        host.close()
        host.deleteLater()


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
