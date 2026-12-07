"""Seam-free painted borders for shared Settings action buttons (offscreen, never shown on screen)."""
from __future__ import annotations

import pytest
from PySide6.QtGui import QColor

from ui.settings_theme_runtime import get_active_settings_theme
from ui.widgets.outlined_button import _ROLES, BORDER_WIDTH, OutlinedButton


@pytest.mark.parametrize("role,token", [("secondary", "control.button.border"),
                                        ("standard", "control.button.border"),
                                        ("source", "control.button.border")])
def test_border_is_painted_as_one_continuous_stroke(qt_app, role, token) -> None:
    button = OutlinedButton("Apply", role=role)
    button.resize(160, 36)
    try:
        assert "solid transparent" in button.styleSheet()  # the stylesheet no longer draws it
        image = button.grab().toImage()
        expected = QColor(*get_active_settings_theme().color(token).as_tuple())
        # The stroke's outer pixel row must carry border alpha along the whole
        # straight top edge: continuous, with no gap or doubled segment.
        alphas = [image.pixelColor(x, 0).alpha() for x in range(24, 136)]
        assert min(alphas) > 0
        assert max(alphas) - min(alphas) <= 12
        assert BORDER_WIDTH >= 2.0 and _ROLES[role][2] >= 1.5  # thin strokes seam less but still must paint
        assert expected.alpha() > 0
    finally:
        button.deleteLater()


def test_font_px_enlarges_only_that_button_keeping_its_role_style(qt_app) -> None:
    """A launcher's larger text outranks its role's shared size (the bound bundle's own font-size), and the
    stylesheet border stays the role's transparent one; a plain button of the same role keeps the role size."""
    plain, larger = OutlinedButton("Apply"), OutlinedButton("Apply", font_px=20)
    try:
        for button in (plain, larger):
            button.ensurePolished()
        assert "solid transparent" in larger.styleSheet()
        assert larger.font().pixelSize() == 20
        assert 0 < plain.font().pixelSize() < 20                       # negative control: the role's own size
        assert larger.sizeHint().height() > plain.sizeHint().height()
    finally:
        plain.deleteLater()
        larger.deleteLater()


def test_unknown_role_is_rejected(qt_app) -> None:
    with pytest.raises(ValueError):
        OutlinedButton("x", role="nope")


_DISABLED_RULE_START = "QPushButton:disabled {"


def _root_host(*, without_disabled_rule: bool = False):
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from ui.settings_theme import _build_settings_root_stylesheet

    sheet = _build_settings_root_stylesheet(get_active_settings_theme())
    if without_disabled_rule:
        start = sheet.index(_DISABLED_RULE_START)
        sheet = sheet[:start] + sheet[sheet.index("}", start) + 1:]
    host = QWidget()
    host.setStyleSheet(sheet)
    return host, QVBoxLayout(host)


def _disabled_and_enabled_text(button):
    from PySide6.QtGui import QPalette

    button.ensurePolished()
    palette = button.palette()
    return (palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText),
            palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText))


@pytest.mark.parametrize("role", sorted(_ROLES))
def test_every_role_dims_its_disabled_text_to_the_disabled_action_role(qt_app, role) -> None:
    """The styled roles carry their own disabled rule; the standard role takes the root sheet's (7 Dec: it kept the
    enabled colour, so a disabled Authorize or Sign Out read as clickable)."""
    host, layout = _root_host()
    button = OutlinedButton("Sign Out", role=role)
    layout.addWidget(button)
    try:
        button.setEnabled(False)
        host.ensurePolished()
        disabled, enabled = _disabled_and_enabled_text(button)
        expected = QColor(*get_active_settings_theme().color("control.ghost_action.disabled_text").as_tuple())
        assert disabled == expected
        assert enabled != disabled
    finally:
        host.deleteLater()


def test_negative_control_without_the_root_disabled_rule_a_standard_button_keeps_its_enabled_colour(qt_app) -> None:
    host, layout = _root_host(without_disabled_rule=True)
    button = OutlinedButton("Sign Out", role="standard")
    layout.addWidget(button)
    try:
        button.setEnabled(False)
        host.ensurePolished()
        disabled, enabled = _disabled_and_enabled_text(button)
        assert disabled == enabled
    finally:
        host.deleteLater()


def test_a_button_with_its_own_disabled_rule_keeps_it_under_the_root_sheet(qt_app) -> None:
    from PySide6.QtWidgets import QPushButton

    from ui.tabs import shared_styles

    host, layout = _root_host()
    button = QPushButton("Mode")
    button.setCheckable(True)
    shared_styles.bind_shared_styles(button, "MODE_TOGGLE_BUTTON_STYLE")
    layout.addWidget(button)
    try:
        button.setEnabled(False)
        host.ensurePolished()
        disabled, _enabled = _disabled_and_enabled_text(button)
        assert disabled == QColor(*get_active_settings_theme().color("control.mode.disabled_text").as_tuple())
    finally:
        host.deleteLater()
