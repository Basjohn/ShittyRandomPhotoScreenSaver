"""Each widget's Settings, declared once: every key its section stores, and its page.

From a widget's spec come its page (``ui/tabs/spec_page.py``: the rows, what they show, and the write of the one key a
control stands for), what its card reads (``read``), and which keys the close of Settings renews the card for
(``renewed_keys``, ``engine/settings_live_apply.py``). Adding a setting is its canonical default and one control here.
Defaults never live here (``core/settings/default_settings.py``); free of Qt.

A widget without a spec still has a page of its own (``ui/tabs/widgets_tab_<widget>.py``); they come over one by one
(``Docs/Tasks/DeadCode.md``, 5b).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Any, Union

from core.settings.controls import Choice, Colour, FontFamily, Range, Slider, Toggle
from core.settings.default_contract import require_canonical_default

Control = Union[Slider, Toggle, Choice, Colour, Range, FontFamily]


@dataclass(frozen=True)
class Place:
    """Where the card stands: its position and its display, side by side. The placement owners admit and apply them
    (``rendering/widget_descriptors.py``, ``core/settings/monitor_routes.py``)."""


#: What the placement owners read of a card: the two that ``Place`` shows, and the margin from the display's edge. Clock,
#: Media, Gmail and Feeds have a row for the margin; no spec has needed one yet, so ``Place`` does not draw it.
PLACE_KEYS = ("position", "monitor", "margin")

#: One row of a page: a control, or two that belong together side by side.
Row = Union[Place, Control, tuple[Control, Control]]


@dataclass(frozen=True)
class WidgetSettings:
    """``switch`` turns the widget on; ``rows`` are shown while it is. ``offpage``: keys that are stored and read but
    have no row here (colours are the Theme Studio's). ``sizes``: the keys whose place Edit takes over while the card
    stands where Edit put it; the first one carries the note that says so."""

    widget_id: str
    title: str
    switch: Toggle
    rows: tuple[Row, ...]
    offpage: tuple[Control, ...] = ()
    sizes: tuple[str, ...] = ()

    @cached_property
    def page_controls(self) -> tuple[Control, ...]:
        """The controls with a place on the page, in its order; ``Place`` is not one of them."""
        rows = (row if isinstance(row, tuple) else (row,) for row in self.rows if not isinstance(row, Place))
        return (self.switch, *(control for row in rows for control in row))

    @cached_property
    def keys(self) -> tuple[str, ...]:
        """Every key the widget's section stores."""
        return (*(control.key for control in (*self.page_controls, *self.offpage)), *PLACE_KEYS)

    @property
    def renewed_keys(self) -> frozenset[str]:
        """What the card reads when it is made. The switch and the place have owners of their own."""
        return frozenset(self.keys) - {self.switch.key, *PLACE_KEYS}

    def read(self, widgets: Mapping[str, Any]) -> dict[str, Any]:
        """The widget's values out of the ``widgets`` section, each admitted; the canonical default where there is
        none. ``Place`` is not among them."""
        stored = widgets.get(self.widget_id)
        stored = stored if isinstance(stored, Mapping) else {}
        defaults = require_canonical_default(f"widgets.{self.widget_id}")
        return {control.key: control.admit(stored.get(control.key, defaults[control.key]), defaults[control.key])
                for control in (*self.page_controls, *self.offpage)}

    def control_attr(self, key: str) -> str:
        """The name a page's control has on the Widgets tab."""
        return f"{self.widget_id}_{'monitor_combo' if key == 'monitor' else key}"

    @property
    def page_attr(self) -> str:
        return f"{self.widget_id}_page"

    @property
    def control_attrs(self) -> tuple[str, ...]:
        placed = PLACE_KEYS[:2] if any(isinstance(row, Place) for row in self.rows) else ()
        return tuple(self.control_attr(key) for key in (*(control.key for control in self.page_controls), *placed))


def _number(key: str, label: str, low: int, high: int, *, step: int = 1, suffix: str = " px") -> Slider:
    """A whole number, shown as a number box."""
    return Slider(key, label, low, high, scale=1, decimals=0, suffix=suffix, integer=True, step=step)


SYSTEM_AUDIO_OSD = WidgetSettings(
    "system_audio_osd",
    "System Volume / Mute OSD",
    Toggle("enabled", "", "Enable System Volume OSD",
           "Show master-volume and mute changes from the shared Windows audio source. "
           "Independent of Media; no OSD polling."),
    rows=(
        Place(),
        _number("inactivity_ms", "Hide After:", 500, 12000, step=100, suffix=" ms"),
        Choice("text_position", "Text:", ("left_of_bar", "inside_bar", "right_of_bar", "none", "numbers_only"),
               labels=("Left of Bar", "Inside Bar", "Right of Bar", "No Text", "Numbers Only")),
        (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 11, 56)),
        (_number("preferred_width", "Width:", 180, 900, step=10), _number("preferred_height", "Height:", 48, 220, step=4)),
        _number("bar_thickness", "Bar Height:", 3, 32),
    ),
    offpage=(
        Toggle("show_background", "", "Card"),
        Colour("bg_color", "Card", "Card Colour"),
        Colour("border_color", "Border", "Border Colour"),
        Colour("color", "Text", "Text Colour"),
        Colour("accent_color", "Bar", "Bar Colour"),
        Colour("track_color", "Track", "Track Colour"),
    ),
    sizes=("preferred_width", "font_size", "preferred_height", "bar_thickness"),
)

WIDGET_SETTINGS: Mapping[str, WidgetSettings] = MappingProxyType({spec.widget_id: spec for spec in (SYSTEM_AUDIO_OSD,)})

__all__ = ["Control", "PLACE_KEYS", "Place", "Row", "SYSTEM_AUDIO_OSD", "WIDGET_SETTINGS", "WidgetSettings"]
