"""A control's cast is the same single region bordered and borderless; it never parts from the control.

Operator, 5 Dec 2026: under a field or a combo Borderless Settings showed two things, an offset box and a drop shadow
below it; bordered showed only the drop shadow. Measured cause: a style sheet fills only to the middle of a border whose
colour is not opaque, so once the border is projected to transparent the fill ends half the border width inside the
widget's rectangle and that ring is left bare. The cast was still cut from, and cast from, the full rectangle, so a ring
of bare backdrop sat between the fill and the cast: the "second box". Now the cast keeps the bordered cast's shape (same
offset, same far edge) and is cut by the visible fill, so it runs right up to the control.

Nothing here pins a size, an offset or a colour (themes and presets are mutable): every check compares one mode with
the other on the same control, and the previous behaviour (the cast cut by the full rectangle) is the negative control.
Rendered with ``QWidget.grab``; nothing is shown.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton, QSpinBox, QWidget

from tests._invisible_windows import keep_off_screen

pytestmark = pytest.mark.qt

_BACKDROP = 0x808080
_OFFSET = QPointF(6.0, 8.0)
# Every kind of control that casts: the body-shadow effect (fields, combos, steppers, pills) and the sibling overlay
# (panels, tabs, groups). Buckets share the effect path with pills.
_KINDS = ["field", "combo", "stepper", "pill", "panel"]


@pytest.fixture
def borderless():
    QApplication.instance() or QApplication([])
    from core.settings.surface_borders import BORDERLESS, THEME_BORDERS, project_settings_border_choice, stored_settings_border_choice

    before = stored_settings_border_choice()
    yield lambda on: project_settings_border_choice(BORDERLESS if on else THEME_BORDERS)
    project_settings_border_choice(before)


def _config():
    from ui.widgets.control_shadow import ShadowConfig

    return ShadowConfig(blur_radius=0.0, offset=_OFFSET, color=QColor(0, 0, 0, 200), disabled_alpha_scale=1.0)


def _scene(kind: str, border: str) -> tuple[QWidget, QWidget]:
    """A flat backdrop holding one control with an opaque fill, a 2 px border of ``border`` colour and a round corner."""
    from ui.widgets.control_shadow import _CastShadowHelper, attach_control_shadow

    parent = QWidget()
    parent.setObjectName("backdrop")
    parent.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    parent.resize(300, 140)
    widgets = {"field": QLineEdit, "combo": QComboBox, "stepper": QSpinBox, "pill": QPushButton}
    if kind in widgets:
        control = widgets[kind](parent)
        body = widgets[kind].__name__
    else:
        control = QWidget(parent)
        control.setObjectName("panel")
        control.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body = "#panel"
    # A combo's real style sheet keeps a margin round its frame (more below than above): the widget is taller than
    # the pill that is drawn, and the cast must fall from the pill.
    margin = "margin-top: 2px; margin-bottom: 12px; " if kind == "combo" else ""
    parent.setStyleSheet(f"#backdrop {{ background: #{_BACKDROP:06x}; }} "
                         f"{body} {{ background: #e0e0e0; {margin}border: 2px solid {border}; border-radius: 18px; }}")
    control.setGeometry(30, 20, 200, 44)
    if kind == "pill":                  # a button's cast reads the radius its own style sheet gives it
        control.setStyleSheet("QPushButton { border-radius: 18px; }")
    if kind in widgets:
        attach_control_shadow(control, _config())
    else:
        control._cast_helper = _CastShadowHelper(control, _config(), radius=18.0)
    return parent, control


class _Shot:
    """The scene as the widget grabs itself, sampled in device pixels (the machine's scale factor is not assumed)."""

    def __init__(self, parent: QWidget, control: QWidget) -> None:
        keep_off_screen(parent)
        parent.show()
        QApplication.processEvents()
        self.image = parent.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        self.scale = self.image.width() / parent.width()
        self.image.setDevicePixelRatio(1.0)
        s = self.scale
        self.left, self.top = int(round(control.x() * s)), int(round(control.y() * s))
        self.right = int(round((control.x() + control.width()) * s))
        self.bottom = int(round((control.y() + control.height()) * s))

    def bare(self, x: int, y: int) -> bool:
        return (self.image.pixel(x, y) & 0xFFFFFF) == _BACKDROP

    def gaps(self) -> int:
        """Bare-backdrop pixels enclosed between the control and its cast, along every row and column through them."""
        reach_x, reach_y = int((_OFFSET.x() + 6) * self.scale), int((_OFFSET.y() + 6) * self.scale)
        count = 0
        for x in range(self.left + 4, self.right + reach_x):         # columns: the body, then the cast below it
            marks = [y for y in range(self.top, self.bottom + reach_y) if not self.bare(x, y)]
            if marks:
                count += (marks[-1] - marks[0] + 1) - len(marks)
        for y in range(self.top + 4, self.bottom + reach_y):         # rows: the body, then the cast beside it
            marks = [x for x in range(self.left, self.right + reach_x) if not self.bare(x, y)]
            if marks:
                count += (marks[-1] - marks[0] + 1) - len(marks)
        return count

    def far_edge(self) -> tuple[int, int]:
        """How far the cast reaches below and to the right of the control, in device px."""
        mid_x, mid_y = (self.left + self.right) // 2, (self.top + self.bottom) // 2
        below = max((y for y in range(self.top, self.image.height()) if not self.bare(mid_x, y)), default=0)
        right = max((x for x in range(self.left, self.image.width()) if not self.bare(x, mid_y)), default=0)
        return below - self.bottom, right - self.right


@pytest.mark.parametrize("kind", _KINDS)
def test_the_cast_runs_up_to_the_control_borderless_as_it_does_bordered(borderless, kind) -> None:
    borderless(False)
    parent, control = _scene(kind, "#ff0000")
    assert _Shot(parent, control).gaps() == 0                # bordered: the stroke covers the band

    borderless(True)
    parent, control = _scene(kind, "transparent")
    assert _Shot(parent, control).gaps() == 0                # borderless: nothing parts the cast from the fill


@pytest.mark.parametrize("kind", [k for k in _KINDS if k != "combo"])   # the combo has its own negative control below
def test_the_previous_cast_left_a_bare_ring_beside_the_control(borderless, monkeypatch, kind) -> None:
    """Negative control: cut by the full rectangle (what the code did), the ring of bare backdrop is there."""
    import ui.widgets.control_shadow as control_shadow

    borderless(True)
    monkeypatch.setattr(control_shadow, "fill_band", lambda widget: 0.0)
    parent, control = _scene(kind, "transparent")
    assert _Shot(parent, control).gaps() > 0


def test_the_previous_combo_cast_fell_from_a_pill_that_is_not_there(borderless, monkeypatch) -> None:
    """Negative control, bordered: a combo's cast taken from the widget's rect (margins included) is detached from
    the visible pill by the margin, in either mode."""
    import ui.widgets.control_shadow as control_shadow

    borderless(False)
    monkeypatch.setattr(control_shadow, "visible_body", lambda widget: QRectF(widget.rect()))
    parent, control = _scene("combo", "#ff0000")
    assert _Shot(parent, control).gaps() > 0


@pytest.mark.parametrize("kind", _KINDS)
def test_the_borderless_cast_reaches_as_far_as_the_bordered_one(borderless, kind) -> None:
    """Same offset in both modes: the cast's far edge below and right of the control does not move (one device
    pixel of edge antialiasing aside)."""
    borderless(False)
    parent, control = _scene(kind, "#ff0000")
    bordered = _Shot(parent, control).far_edge()
    borderless(True)
    parent, control = _scene(kind, "transparent")
    now = _Shot(parent, control).far_edge()
    # there is a cast to compare (a combo's pill ends above its widget rect by the margin, so only its side is checked)
    assert bordered[1] > 0 and (kind == "combo" or bordered[0] > 0)
    assert all(abs(a - b) <= 1 for a, b in zip(now, bordered))
