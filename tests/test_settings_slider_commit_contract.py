"""A settings slider that is dragged and let go is saved: once, with its last value, and not before (its page's label
follows the drag meanwhile). Real sliders on real pages, under a real mouse."""
from __future__ import annotations

from importlib import import_module

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QStyle, QStyleOptionSlider

from ui.tabs.shared_styles import NoWheelSlider

LEFT = Qt.MouseButton.LeftButton
PAGES = {"accessibility_tab": "AccessibilityTab", "display_tab": "DisplayTab", "sources_tab": "SourcesTab",
         "transitions_tab": "TransitionsTab"}


@pytest.fixture
def page(qapp, settings_manager):
    made = []

    def build(module: str):
        widget = getattr(import_module(f"ui.tabs.{module}"), PAGES[module])(settings_manager)
        widget.resize(900, 900)
        widget.ensurePolished()
        made.append(widget)
        return widget

    yield build
    for widget in made:
        widget.deleteLater()


def _sliders(widget) -> dict[str, NoWheelSlider]:
    return {name: control for name, control in vars(widget).items() if isinstance(control, NoWheelSlider)}


def _handle(slider) -> QPoint:
    option = QStyleOptionSlider()
    slider.initStyleOption(option)
    return slider.style().subControlRect(QStyle.ComplexControl.CC_Slider, option,
                                         QStyle.SubControl.SC_SliderHandle, slider).center()


@pytest.mark.parametrize("module", PAGES)
def test_a_dragged_slider_is_saved_once_when_let_go_and_with_its_last_value(page, settings_manager, module):
    widget, last = page(module), {}
    saves = []
    settings_manager.settings_changed.connect(lambda key, _value: saves.append(key))
    for name, slider in _sliders(widget).items():
        slider.setEnabled(True)                                  # a row its own switch holds back has the same slider
        slider.resize(400, 30)
        start, grip = slider.value(), _handle(slider)
        way = 1 if start < (slider.minimum() + slider.maximum()) / 2 else -1
        QTest.mousePress(slider, LEFT, pos=grip)
        for step in (40, 90, 140):
            QTest.mouseMove(slider, grip + QPoint(way * step, 0))
        assert slider.value() != start and saves == [], f"{name} is not saved while it is dragged"
        QTest.mouseRelease(slider, LEFT, pos=grip + QPoint(way * 140, 0))
        assert saves and len(saves) == len(set(saves)), f"{name} is saved once: {saves}"
        saves.clear()
        last[name] = slider.value()
    assert last
    assert {name: slider.value() for name, slider in _sliders(page(module)).items()} == last


def test_a_click_beside_the_handle_and_a_press_that_moves_it_are_saved_once_when_let_go(qapp):
    slider, committed = NoWheelSlider(Qt.Orientation.Horizontal), []
    slider.setRange(0, 1000)
    slider.setSingleStep(1)
    slider.setPageStep(100)
    slider.resize(400, 30)
    slider.setValue(503)
    slider.valueCommitted.connect(committed.append)
    for beside in (QPoint(0, 0), QPoint(3, 0), QPoint(120, 0), QPoint(-120, 0)):
        at, before = _handle(slider) + beside, slider.value()
        QTest.mousePress(slider, LEFT, pos=at)
        assert committed == [], "nothing is saved while the button is down"
        QTest.mouseRelease(slider, LEFT, pos=at)
        assert committed == ([slider.value()] if slider.value() != before else [])
        committed.clear()
    before = slider.value()
    QTest.keyClick(slider, Qt.Key.Key_Right)
    assert committed == [slider.value()] and slider.value() != before, "a key step is saved at once"
