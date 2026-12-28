"""Each widget's Settings, declared once: every key its section stores, and its page.

From a widget's spec come its page (``ui/tabs/spec_page.py``: the rows, what they show, and the write of the one key a
control stands for), what its card reads (``read``), and which keys the close of Settings renews the card for
(``renewed_keys``, ``engine/settings_live_apply.py``). Adding a setting is its canonical default and one control here.
Defaults never live here (``core/settings/default_settings.py``); free of Qt.

A widget without a spec still has a page of its own (``ui/tabs/widgets_tab_<widget>.py``); they come over one by one
(``Docs/Tasks/DeadCode.md``, 5b).
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Any, Union

from core.gpu_load import GPU_LOAD_EXPLAINED
from core.settings.controls import Choice, Colour, FontFamily, Range, Slider, Toggle
from core.settings.default_contract import require_canonical_default
from core.settings.surface_materials import INHERIT, SURFACE_MATERIALS, SURFACE_MATERIAL_LABELS

Control = Union[Slider, Toggle, Choice, Colour, Range, FontFamily]


@dataclass(frozen=True)
class Place:
    """Where the card stands: its position and its display, side by side. The placement owners admit and apply them
    (``rendering/widget_descriptors.py``, ``core/settings/monitor_routes.py``). ``stacks``: the card stands in line with
    the others of its corner, and the row says what it runs into (``ui/widget_stack_predictor.py``)."""

    stacks: bool = False


#: What the placement owners read of a card: the two that ``Place`` shows, and the margin from the display's edge. Clock,
#: Media, Gmail and Feeds have a row for the margin; no spec has needed one yet, so ``Place`` does not draw it.
PLACE_KEYS = ("position", "monitor", "margin")

@dataclass(frozen=True)
class Checks:
    """Switches of one kind in columns, under a line that says what they choose."""

    says: str
    toggles: tuple[Toggle, ...]


#: One row of a page: a control, or two that belong together side by side.
Row = Union[Place, Control, tuple[Control, Control], Checks]


@dataclass(frozen=True)
class Folded:
    """Rows under a heading that opens and closes. ``key``: under it the page remembers that it was open."""

    key: str
    title: str
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class WhileOff:
    """A switch that stays on the page while the widget is off, greyed, and ``reason`` with it: something else shows by
    it what the widget has (``engine/settings_live_apply.py`` names who applies it)."""

    toggle: Toggle
    reason: str


def _controls_of(rows: tuple[Row | Folded, ...]) -> Iterator[Control]:
    for row in rows:
        if isinstance(row, Folded):
            yield from _controls_of(row.rows)
        elif isinstance(row, Checks):
            yield from row.toggles
        elif isinstance(row, tuple):
            yield from row
        elif not isinstance(row, Place):
            yield row


def _place_of(rows: tuple[Row | Folded, ...]) -> Place | None:
    for row in rows:
        found = _place_of(row.rows) if isinstance(row, Folded) else row if isinstance(row, Place) else None
        if found is not None:
            return found
    return None


@dataclass(frozen=True)
class WidgetSettings:
    """``switch`` turns the widget on; ``rows`` are shown while it is, ``while_off`` always. ``offpage``: keys that are stored and read but
    have no row here (colours are the Theme Studio's). ``sizes``: the keys whose place Edit takes over while the card
    stands where Edit put it; the first one carries the note that says so."""

    widget_id: str
    title: str
    switch: Toggle
    rows: tuple[Row | Folded, ...]
    while_off: tuple[WhileOff, ...] = ()
    offpage: tuple[Control, ...] = ()
    sizes: tuple[str, ...] = ()

    @cached_property
    def page_controls(self) -> tuple[Control, ...]:
        """The controls with a place on the page, in its order; ``Place`` is not one of them."""
        return (self.switch, *(row.toggle for row in self.while_off), *_controls_of(self.rows))

    @cached_property
    def place(self) -> Place | None:
        return _place_of(self.rows)

    @cached_property
    def keys(self) -> tuple[str, ...]:
        """Every key the widget's section stores."""
        return (*(control.key for control in (*self.page_controls, *self.offpage)), *PLACE_KEYS)

    @property
    def renewed_keys(self) -> frozenset[str]:
        """What the card reads when it is made. The switches and the place have owners of their own."""
        return frozenset(self.keys) - {self.switch.key, *(row.toggle.key for row in self.while_off), *PLACE_KEYS}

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
    def stack_status_attr(self) -> str:
        """The line under the place that says what the card runs into (``Place.stacks``)."""
        return f"{self.widget_id}_stack_status"

    @property
    def control_attrs(self) -> tuple[str, ...]:
        placed = PLACE_KEYS[:2] if self.place else ()
        return tuple(self.control_attr(key) for key in (*(control.key for control in self.page_controls), *placed))


def _number(key: str, label: str, low: int, high: int, *, step: int = 1, suffix: str = " px", tooltip: str = "",
            reads: tuple[int, int] | None = None) -> Slider:
    """A whole number, shown as a number box. ``reads``: the wider limits the card takes from a profile, where the box
    offers less."""
    return Slider(key, label, low, high, tooltip, scale=1, decimals=0, suffix=suffix, integer=True, step=step,
                  admission_low=reads and reads[0], admission_high=reads and reads[1])


def _surface_material() -> Choice:
    """This card's own surface, or the one the cards share."""
    return Choice("surface_material", "Surface Material:", (INHERIT, *SURFACE_MATERIALS),
                  "This card's surface. Inherit follows the Cards surface under Themes > Style Overrides "
                  "(by default the theme's own material); any other choice wins for this card only.",
                  labels=("Inherit", *(SURFACE_MATERIAL_LABELS[material] for material in SURFACE_MATERIALS)),
                  normalizer="core.settings.surface_materials:card_surface_material")


#: The colours and opacities of a card, which every card with a header has (the Theme Studio's, not a page's).
_CARD_COLOURS = (
    Toggle("show_background", "", "Card"),
    Colour("bg_color", "Card", "Card Colour"),
    Slider("bg_opacity", "Card Opacity", 0.0, 1.0),
    Colour("border_color", "Border", "Border Colour"),
    Slider("border_opacity", "Border Opacity", 0.0, 1.0),
    Colour("color", "Text", "Text Colour"),
    Colour("header_fill_color", "Header", "Header Colour"),
    Colour("header_border_color", "Header Border", "Header Border Colour"),
    Colour("header_text_color", "Header Text", "Header Text Colour"),
)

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

SYSTEM_STATS = WidgetSettings(
    "system_stats",
    "System Stats",
    Toggle("enabled", "", "Enable System Stats", "Show CPU, memory, uptime, network throughput and GPU load."),
    while_off=(WhileOff(
        Toggle("show_over_fullscreen", "", "Show Over Fullscreen Visualizer",
               "Show the same rows over the Visualizer while it fills the display. Their corner, card and size are under "
               "Visualizers, Fullscreen Mode; Edit moves and sizes them there too."),
        "Needs System Stats turned on."),),
    rows=(
        Folded("sampling", "Sampling", (
            _number("sample_interval_seconds", "Update Interval:", 10, 3600, suffix=" sec",
                    tooltip="How often System Stats updates. Minimum 10 seconds."),
        )),
        Folded("metrics", "Metrics", (
            Checks("Choose Which Metrics Appear on the Card.", (
                Toggle("show_cpu", "", "CPU Load"),
                Toggle("show_gpu", "", "GPU Load",
                       f"{GPU_LOAD_EXPLAINED}\nShown on NVIDIA cards. On others the row stays away."),
                Toggle("show_memory", "", "Memory"),
                Toggle("show_uptime", "", "Uptime"),
                Toggle("show_network", "", "Network Throughput"),
            )),
        )),
        Folded("layout", "Layout", (
            Place(stacks=True),
            (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 10, 72, reads=(8, 96))),
        )),
        Folded("appearance", "Appearance", (_surface_material(),)),
    ),
    offpage=(
        *_CARD_COLOURS,
        Colour("cpu_accent_color", "CPU", "CPU Colour"),
        Colour("ram_accent_color", "Memory", "Memory Colour"),
        _number("preferred_width", "Width", 440, 900),
    ),
    sizes=("font_size",),
)

WIDGET_SETTINGS: Mapping[str, WidgetSettings] = MappingProxyType(
    {spec.widget_id: spec for spec in (SYSTEM_AUDIO_OSD, SYSTEM_STATS)})

__all__ = ["Checks", "Control", "Folded", "PLACE_KEYS", "Place", "Row", "SYSTEM_AUDIO_OSD", "SYSTEM_STATS",
           "WIDGET_SETTINGS", "WhileOff", "WidgetSettings"]
