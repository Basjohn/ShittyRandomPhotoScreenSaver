"""A field's corner has one source, and the combo dot sits at the middle of the body that is drawn.

Operator, 5 Dec 2026: Borderless fields showed a cast cut as a pill under a body whose style radius is smaller (a dark
sliver at each corner), and the combo dots sat off the body's middle. Both came from a second, guessed number: the cast
assumed half the height, and the dot was placed from the widget's rectangle less an offset guessed from its width.

Nothing here names a radius, a size or a colour: the checks move the shared number and watch both consumers follow, and
compare the dot with the body Qt itself reports. Rendered offscreen; nothing is shown.
"""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QSpinBox, QWidget

from tests._invisible_windows import keep_off_screen
from ui.tabs import shared_styles
from ui.widgets.combo_knob_overlay import ComboKnobOverlay
from ui.widgets.control_shadow import _body_radius, visible_body
from ui.widgets.styled_combo_box import StyledComboBox

pytestmark = pytest.mark.qt
VARIANTS = ("regular", "compact", "mini", "hero")


def _pump(qt_app, count=6):
    for _ in range(count):
        qt_app.processEvents()


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_cast_and_the_style_sheet_take_a_combo_corner_from_the_same_number(qt_app, monkeypatch, variant):
    combo = StyledComboBox(size_variant=variant)
    try:
        key = f"combo.{variant}"
        tall = 10_000.0                                   # tall enough that half the height never caps the radius
        for value in (shared_styles.FIELD_RADIUS_PX[key], shared_styles.FIELD_RADIUS_PX[key] + 3):
            monkeypatch.setitem(shared_styles.FIELD_RADIUS_PX, key, value)
            assert _body_radius(combo, tall) == float(value)                      # the cast follows the number ...
            assert f"border-radius: {value}px" in shared_styles._build_combobox_style()   # ... and so does the sheet
        # A body shorter than twice the radius is a pill in the sheet and in the cast alike.
        assert _body_radius(combo, 4.0) == 2.0
    finally:
        combo.deleteLater()


@pytest.mark.parametrize("kind, key", ((QSpinBox, "spin"), (QLineEdit, "line")))
def test_the_cast_of_a_stepper_and_a_text_field_follows_the_shared_number(qt_app, monkeypatch, kind, key):
    widget = kind()
    try:
        moved = shared_styles.FIELD_RADIUS_PX[key] + 5
        monkeypatch.setitem(shared_styles.FIELD_RADIUS_PX, key, moved)
        assert _body_radius(widget, 10_000.0) == float(moved)
    finally:
        widget.deleteLater()


def test_a_combo_the_shared_sheets_do_not_style_keeps_a_pill_cast(qt_app):
    from PySide6.QtWidgets import QComboBox
    plain = QComboBox()
    try:
        assert shared_styles.field_radius_px(plain) is None
        assert _body_radius(plain, 30.0) == 15.0
    finally:
        plain.deleteLater()


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("text", ("a", "a considerably longer entry than the short one"))
def test_the_combo_dot_is_centred_on_the_visible_body(qt_app, variant, text):
    host = QWidget()
    shared_styles.bind_shared_styles(host, "COMBOBOX_STYLE")
    layout = QHBoxLayout(host)
    combo = StyledComboBox(host, size_variant=variant)
    combo.addItem(text)
    layout.addWidget(combo)
    layout.addStretch()
    host.resize(900, 160)
    keep_off_screen(host)
    host.show()
    _pump(qt_app)
    try:
        overlays = [o for o in host.window().findChildren(ComboKnobOverlay) if o._host is combo]
        assert len(overlays) == 1
        overlay = overlays[0]
        # The overlay is a child of the window (it is never clipped by the combo): compare in window coordinates.
        dot = overlay._paint_rect.translated(overlay.pos())
        body = visible_body(combo).translated(combo.mapTo(host.window(), combo.rect().topLeft()))
        middle = body.top() + body.height() / 2.0
        assert abs(dot.center().y() - middle) <= 0.75, (dot, body)           # whole-pixel placement at most
        # The body is not the widget's rectangle here (the style's margins): the widget's own middle is elsewhere
        # for at least one variant, which is what the old placement started from.
        assert body.height() <= combo.height()
        assert body.left() <= dot.left() and dot.right() <= body.right()
    finally:
        host.close()
        host.deleteLater()
        _pump(qt_app)
