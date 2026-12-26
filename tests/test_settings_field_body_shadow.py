"""A Settings field's drop shadow is the body's, never a second copy of its text or box.

Defect (operator, 5 Dec 2026, "Pearl Blush [Three-Tone] [Frosted]"): the theme filter showed a second, offset copy of
its box and placeholder. ``QGraphicsDropShadowEffect`` casts the whole painted widget, so a translucent fill (every
light theme's fields) let the shadow of the placeholder text show through it. ``attach_control_shadow`` now casts the
body only: nothing is painted inside the body's own shape except the widget itself.

Rendered with ``QWidget.grab`` (never shown). The control is the old effect on the same widget, which does ghost.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QLineEdit, QVBoxLayout, QWidget

from tests._invisible_windows import keep_off_screen

pytestmark = pytest.mark.qt


def test_the_text_of_a_switched_off_editable_list_is_drawn(qt_app):
    """Steam's Pinned Game was an empty box: its text field had a shadow effect of its own inside the box's effect."""
    from ui.tabs import shared_styles
    from ui.widgets.control_shadow import apply_shadows_to_inputs
    from ui.widgets.styled_combo_box import StyledComboBox

    host = QWidget()
    shared_styles.bind_shared_styles(host, "COMBOBOX_STYLE", "SPINBOX_STYLE")
    layout = QVBoxLayout(host)
    boxes = []
    for words in ("", "Not set"):
        box = StyledComboBox()
        box.setEditable(True)
        box.addItem(words)
        box.use_bounded_width(20)
        box.setEnabled(False)
        layout.addWidget(box)
        boxes.append(box)
    keep_off_screen(host)
    host.show()
    try:
        apply_shadows_to_inputs(host)
        qt_app.processEvents()
        empty, named = (box.grab().toImage() for box in boxes)
        assert empty.size() == named.size() and empty != named
    finally:
        host.close()


def _field() -> QLineEdit:
    field = QLineEdit()
    field.setPlaceholderText("Filter by Name, Colour or Material")
    field.setStyleSheet("QLineEdit { background-color: rgba(255, 255, 255, 90); color: #202020; "
                        "placeholder-text-color: #202020; border: none; border-radius: 23px; padding: 0 16px; }")
    field.resize(320, 46)
    return field


def _config():
    from ui.widgets.control_shadow import ShadowConfig

    return ShadowConfig(blur_radius=0.0, offset=QPointF(4.0, 4.0), color=QColor(0, 0, 0, 200), disabled_alpha_scale=1.0)


def _interior_difference(a: QImage, b: QImage) -> int:
    """Pixels that differ well inside the body (clear of the rounded ends and the shadow's own reach)."""
    count = 0
    for y in range(6, a.height() - 6):
        for x in range(30, a.width() - 30):
            if a.pixel(x, y) != b.pixel(x, y):
                count += 1
    return count


def _grab(widget: QLineEdit) -> QImage:
    return widget.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)


def test_a_field_shadow_paints_nothing_inside_the_body() -> None:
    QApplication.instance() or QApplication([])
    from ui.widgets.control_shadow import _BodyShadowEffect, attach_control_shadow

    plain = _field()
    expected = _grab(plain)
    shadowed = _field()
    attach_control_shadow(shadowed, _config())
    assert isinstance(shadowed.graphicsEffect(), _BodyShadowEffect)
    assert _interior_difference(_grab(shadowed), expected) == 0


def test_the_old_whole_widget_effect_ghosts_the_text_through_the_fill() -> None:
    """Negative control: the same field with the old effect differs inside the body (the second copy)."""
    QApplication.instance() or QApplication([])
    config = _config()
    old = _field()
    effect = QGraphicsDropShadowEffect(old)
    effect.setBlurRadius(config.blur_radius)
    effect.setOffset(config.offset)
    effect.setColor(config.color)
    old.setGraphicsEffect(effect)
    assert _interior_difference(_grab(old), _grab(_field())) > 0


def test_the_cast_is_still_there_outside_the_body() -> None:
    """The shadow stays: the body's cast shows below and right of it (the offscreen widget reaches past its rect)."""
    QApplication.instance() or QApplication([])
    from ui.widgets.control_shadow import attach_control_shadow

    field = _field()
    attach_control_shadow(field, _config())
    effect = field.graphicsEffect()
    bounds = effect.boundingRectFor(field.rect().toRectF())
    assert bounds.right() > field.width() and bounds.bottom() > field.height()


def test_a_closed_bucket_casts_its_whole_shadow(qt_app):
    """It was cut off below the button: the bucket stood in a widget that was only as high as itself."""
    from ui.tabs.media.builder_scaffold import build_collapsible_bucket
    from ui.widgets.continuous_border import BucketToggle
    from ui.widgets.control_shadow import attach_control_shadow

    class Tab(QWidget):
        def get_visualizer_bucket_state(self, _mode, _bucket):
            return False

    tab, page = Tab(), QWidget()
    page.setStyleSheet("background-color: white;")
    layout = QVBoxLayout(page)
    for title in ("First", "Second"):
        build_collapsible_bucket(tab, layout, mode_key="x", bucket_key=title, title=title, helper_text="What it holds.")
    layout.addStretch()
    page.resize(400, 160)
    keep_off_screen(page)
    page.show()
    try:
        toggles = page.findChildren(BucketToggle)
        for toggle in toggles:
            attach_control_shadow(toggle, _config())
        qt_app.processEvents()
        image = page.grab().toImage()
        for toggle in toggles:
            right, bottom = (corner := toggle.mapTo(page, toggle.rect().bottomRight())).x() + 1, corner.y() + 1

            def light(x, y):
                return image.pixelColor(round(x * image.devicePixelRatio()), round(y * image.devicePixelRatio())).lightness()

            middle = right - toggle.width() // 2
            bare = light(middle, bottom + 8)
            assert light(right + 2, bottom - toggle.height() // 2) < bare / 2, toggle.text()
            assert light(middle, bottom + 2) < bare / 2, toggle.text()
    finally:
        page.close()


@pytest.mark.parametrize("styled", [False, True])
def test_a_groups_title_stands_above_its_frame_and_leaves_it_whole(qt_app, styled):
    """The frame's border was left out behind the title, corner included, and the fill ran up under its lower edge."""
    from PySide6.QtWidgets import QGroupBox

    from ui.settings_theme import _build_custom_styles
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.tabs.shared_styles import style_group_box

    host = QWidget()
    host.setStyleSheet(_build_custom_styles(get_active_settings_theme()))
    pictures = []
    for title in ("Jumping quickly", ""):
        box = QGroupBox(title, host)
        box.resize(300, 120)
        if styled:
            style_group_box(box)
        pictures.append(box.grab().toImage())
    titled, bare = pictures
    # The frame begins at the box's margin-top, where the untitled one draws its first line.
    top = next(y for y in range(bare.height()) if bare.pixel(150, y) != bare.pixel(150, 0))
    below = titled.rect().adjusted(0, top, 0, 0)
    assert top > 0 and titled.copy(below) == bare.copy(below)
    assert titled != bare
