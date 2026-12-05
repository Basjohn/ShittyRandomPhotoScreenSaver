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
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QLineEdit

pytestmark = pytest.mark.qt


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
