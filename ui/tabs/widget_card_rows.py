"""Rows every widget page has: the page around its box, the card's frame, its background and its border.

Built in one place, so that no page's card differs from the next one's. The controls are the tab's own, under the names
its load and save code reads (``<section>_bg_color_btn``, ``<section>_bg_opacity``, ...).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGroupBox, QLabel, QSlider, QVBoxLayout, QWidget

from ui.styled_popup import ColorSwatchButton
from ui.tabs.shared_styles import NoWheelSlider, add_aligned_row, add_colour_strength_row, add_pair_row
from ui.tabs.widget_surface_material_row import add_surface_material_row

if TYPE_CHECKING:
    from ui.tabs.widgets_tab import WidgetsTab


def page_around(group: QGroupBox) -> QWidget:
    """The page that holds a widget's box: the box starts at the same height on every page. Call it while the box is still
    empty: a filled one is styled again, widget by widget, when it is moved (30 ms on the Steam page)."""
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 20, 0, 0)
    layout.addWidget(group)
    return page


def add_frame_row(tab: "WidgetsTab", layout: QVBoxLayout, show_frame: QCheckBox, section: str) -> None:
    """The card's frame and what it is made of."""
    frame_half, material_half = add_pair_row(layout)
    frame_half.addWidget(show_frame)
    row, _label = add_aligned_row(material_half, "Surface Material:")
    add_surface_material_row(tab, row, section)


def add_card_colour_rows(tab: "WidgetsTab", layout: QVBoxLayout, section: str, *, title: str) -> None:
    """Background and border: each a colour and how much of it. ``title`` names the card in the colour picker."""
    for part, colour, opacity in (("Background", "bg_color", "bg_opacity"), ("Border", "border_color", "border_opacity")):
        swatch = ColorSwatchButton(title=f"Choose {title} {part} Colour")
        swatch.set_color(getattr(tab, f"_{section}_{colour}"))
        swatch.color_changed.connect(
            lambda chosen, attr=f"_{section}_{colour}": (setattr(tab, attr, chosen), tab._save_settings())
        )
        slider = NoWheelSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        percent = int(round(tab._default_float(section, opacity) * 100))
        slider.setValue(percent)
        slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        slider.setTickInterval(10)
        slider.valueChanged.connect(tab._save_settings)
        value = QLabel(f"{percent}%")
        value.setMinimumWidth(50)
        slider.valueChanged.connect(lambda shown, label=value: label.setText(f"{shown}%"))
        setattr(tab, f"{section}_{colour}_btn", swatch)
        setattr(tab, f"{section}_{opacity}", slider)
        setattr(tab, f"{section}_{opacity}_label", value)
        add_colour_strength_row(layout, part, swatch, slider, value)
