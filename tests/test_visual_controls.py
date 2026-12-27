"""Shared visual Settings controls (``ui/widgets/visual_controls.py``) and their spec types
(``Range``, ``Triangle``, ``Direction`` in ``core/settings/visualizer_mode_settings.py``): stored values are
repaired into range; real mouse and keyboard gestures move the value; each gesture or keyboard step saves once;
the spec builder builds, loads and collects them. Widgets are never shown on screen."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QVBoxLayout, QWidget

from core.settings.visualizer_mode_settings import Bucket, Direction, ModeSettings, Range, Triangle
from ui.widgets.visual_controls import DirectionMapper

pytestmark = pytest.mark.qt


# --- spec admission -------------------------------------------------------------------------------------------

def test_spec_types_repair_stored_values_into_their_range():
    span = Range("k", "Span:", 1.0, 50.0, integer=True, scale=1)
    assert span.admit([30, 3], [1, 2]) == [3, 30]                  # ordered
    assert span.admit([-5, 99], [1, 2]) == [1, 50]                 # clamped
    assert span.admit("junk", [5, 9]) == [5, 9]                    # unreadable: the default
    assert span.text(span.positions([3, 30])) == "3 – 30"
    shares = Triangle("t", "Mix:", ("Fuse", "Pop", "Bounce"))
    assert shares.admit([2, 1, 1], [1, 1, 1]) == [0.5, 0.25, 0.25]  # normalised
    assert shares.admit([-1, 1, 1], [1, 0, 0]) == [1.0, 0.0, 0.0]   # a negative share is not a mix
    assert shares.text([0.5, 0.3, 0.2]) == "Fuse 50% · Pop 30% · Bounce 20%"
    direction = Direction("d", "Dir:", 0.0, 90.0)
    assert direction.admit([200, 120], [0, 45]) == [-160.0, 90.0]  # around wraps, height clamps
    assert direction.admit(None, [10, 45]) == [10.0, 45.0]


# --- widgets ----------------------------------------------------------------------------------------------------

class _Recorder:
    def __init__(self, widget):
        self.changed, self.committed = [], []
        widget.valueChanged.connect(self.changed.append)
        widget.valueCommitted.connect(self.committed.append)


def _point(p: QPointF) -> QPoint:
    return QPoint(round(p.x()), round(p.y()))


def test_direction_mapper_reads_around_from_the_angle_and_height_from_the_radius(qt_app):
    mapper = DirectionMapper((0.0, 90.0), centre_text="Overhead", marker="light")
    mapper.resize(mapper.sizeHint())
    centre, radius = mapper.disc()
    QTest.mouseClick(mapper, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     _point(QPointF(centre.x() + radius, centre.y())))
    around, height = mapper.value()
    assert around == pytest.approx(90.0) and height == pytest.approx(0.0, abs=1.0)    # right rim: 90, horizon
    QTest.mouseClick(mapper, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     _point(QPointF(centre.x() + radius * 0.5 * 0.71, centre.y() - radius * 0.5 * 0.70)))
    around, height = mapper.value()
    assert around == pytest.approx(45.0) and height == pytest.approx(45.0, abs=2.0)   # snapped onto the spoke
    QTest.mouseClick(mapper, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _point(centre))
    assert mapper.value()[1] == 90.0                                                    # centre: overhead
    QTest.keyClick(mapper, Qt.Key.Key_Down)
    QTest.keyClick(mapper, Qt.Key.Key_Left)
    assert mapper.value() == (pytest.approx(40.0), 85.0)
    mapper.setValue((190.0, 200.0))
    assert mapper.value() == (pytest.approx(-170.0), 90.0)


def test_a_drag_commits_once_and_the_wheel_does_nothing(qt_app):
    mapper = DirectionMapper((0.0, 90.0))
    mapper.resize(mapper.sizeHint())
    centre, radius = mapper.disc()
    record = _Recorder(mapper)
    QTest.mousePress(mapper, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _point(QPointF(centre.x() + radius * 0.8, centre.y())))
    for step in range(1, 8):
        QTest.mouseMove(mapper, _point(QPointF(centre.x() + radius * (0.8 - 0.1 * step), centre.y() + radius * 0.1 * step)))
    assert len(record.changed) > 1 and record.committed == []
    QTest.mouseRelease(mapper, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, _point(QPointF(centre.x() + radius * 0.1, centre.y() + radius * 0.7)))
    assert record.committed == [mapper.value()]
    before = mapper.value()
    wheel = QWheelEvent(QPointF(centre), QPointF(centre), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    mapper.wheelEvent(wheel)
    assert mapper.value() == before and not wheel.isAccepted()


# --- spec builder ------------------------------------------------------------------------------------------------

_DEFAULTS = {"t_span": [3, 30], "t_mix": [0.5, 0.3, 0.2], "t_flow": [35.0, 10.0]}
_SPEC = ModeSettings("t_mode", (Bucket("b", "B"),), (
    Range("t_span", "Span:", 1.0, 50.0, bucket="b", scale=1, integer=True),
    Triangle("t_mix", "Collision:", ("Fuse", "Pop", "Bounce"), bucket="b"),
    Direction("t_flow", "Stream Direction:", -90.0, 90.0, centre_text="Into Scene", bucket="b"),
))


def _tab():
    saves = []
    tab = SimpleNamespace(_widget_default=lambda section, key: _DEFAULTS[key], _save_settings=lambda *a: saves.append(a),
                          _force_visualizer_preset_to_custom=lambda: None)
    return tab, saves


def test_a_collapsed_height_range_is_a_plain_angle_dial(qt_app):
    dial = DirectionMapper((0.0, 0.0))
    dial.resize(dial.sizeHint())
    centre, radius = dial.disc()
    QTest.mouseClick(dial, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     _point(QPointF(centre.x() - radius * 0.2, centre.y())))      # near the middle still reads the angle
    assert dial.value() == (pytest.approx(-90.0), 0.0)
    assert Direction("g", "Gradient:", 0.0, 0.0).text([45, 30]) == "45°"


@pytest.mark.parametrize("disable_combo", [False, True])
def test_compass_choice_dial_uses_the_existing_session_undo(qt_app, disable_combo):
    from ui.settings_undo import SettingsUndo
    from ui.widgets import StyledComboBox
    from ui.widgets.visual_controls import DirectionChoiceMapper

    host = QWidget()
    undo = SettingsUndo(host)
    layout = QVBoxLayout(host)
    combo = StyledComboBox()
    combo.addItems(["Top", "Right", "Bottom", "Left", "Random"])
    dial = DirectionChoiceMapper(combo)
    layout.addWidget(combo)
    layout.addWidget(dial)
    changes = []
    combo.currentTextChanged.connect(changes.append)
    QTest.keyClick(dial, Qt.Key_Right)
    assert combo.currentText() == "Right" and undo.can_undo
    combo.setCurrentText("Random")
    combo.setEnabled(not disable_combo)
    assert not dial.isEnabled()
    assert undo.undo() and combo.currentText() == "Top"
    assert undo.redo() and combo.currentText() == "Right"
    assert changes == ["Right", "Random", "Top", "Right"]
    host.deleteLater()
