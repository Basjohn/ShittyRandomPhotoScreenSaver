"""Each widget's Settings, declared once: every key its section stores, and its page.

From a widget's spec come its page (``ui/tabs/spec_page.py``: the rows, what they show, and the write of the one key a
control stands for), what its card reads (``read``), and which keys the close of Settings renews the card for
(``renewed_keys``, ``engine/settings_live_apply.py``). Adding a setting is its canonical default and one control here.
Defaults never live here (``core/settings/default_settings.py``); free of Qt.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from importlib import import_module
from types import MappingProxyType
from typing import Any, Union

from core.feeds.news import NEWS_CATEGORIES, news_category, news_providers_for
from core.gpu_load import GPU_LOAD_EXPLAINED
from core.settings.controls import (
    Choice, Colour, EnabledWhen, FontFamily, Range, Slider, Text, Toggle, When, name_of, names_beside,
)
from core.settings.default_contract import frozen_canonical_default
from core.settings.surface_materials import INHERIT, SURFACE_MATERIALS, SURFACE_MATERIAL_LABELS
from core.settings.widget_capacity_policy import LIST_WIDGET_MAX_CAPACITY, LIST_WIDGET_MIN_CAPACITY

@dataclass(frozen=True)
class Kept:
    """A name whose list is not the spec's to say (the players differ by system, a timezone can be one the system found):
    an unknown one is kept as it is stored and never becomes the default. ``admitted_by``: ``module:function`` of
    ``(value, default=...)``, where the name has other spellings. ``offered_by``: ``module:function`` that gives the list,
    ``(words, name)`` each; without it the widget's own code makes the row (``Own``)."""

    key: str
    label: str
    admitted_by: str = ""
    offered_by: str = ""
    tooltip: str = ""

    def admit(self, value: object, default: object) -> str:
        if not self.admitted_by:
            return (value.strip() if isinstance(value, str) else "") or str(default)
        module, _, name = self.admitted_by.partition(":")
        return getattr(import_module(module), name)(value, default=str(default))


@dataclass(frozen=True)
class ByDisplay:
    """One of ``choices`` for each display that was given one, under the display's own identity. The card's to change,
    never a page's."""

    key: str
    choices: tuple[str, ...]

    def admit(self, value: object, default: object) -> dict[str, str]:
        said = {str(display or "").strip(): str(one or "").strip().lower()
                for display, one in (value if isinstance(value, Mapping) else default).items()}
        return {display: one for display, one in said.items() if display and one in self.choices}


@dataclass(frozen=True)
class Several:
    """Any number of ``choices``, always in their order; a name that is none of them is ignored. None at all is a choice
    too. ``names``: what each is called on the page."""

    key: str
    choices: tuple[str, ...]
    names: tuple[str, ...] = ()
    label: str = ""
    tooltip: str = ""

    def admit(self, value: object, default: object) -> list[str]:
        said = {str(one).strip() for one in (value if isinstance(value, (list, tuple)) else default)}
        return [choice for choice in self.choices if choice in said]


@dataclass(frozen=True)
class Game:
    """A Steam game by its number, or none; ``several``: a list of them, in the order they were named."""

    key: str
    label: str
    tooltip: str = ""
    placeholder: str = ""
    several: bool = False
    enabled_when: EnabledWhen = ()

    def admit(self, value: object, default: object) -> int | list[int] | None:
        from core.steam.abandonment_issues import parse_appid_list

        games = list(parse_appid_list(value))
        return games if self.several else games[0] if len(games) == 1 else None


Control = Union[Slider, Toggle, Choice, Colour, Range, FontFamily, Text, Kept, ByDisplay, Several, Game]


@dataclass(frozen=True)
class Place:
    """Where the card stands: its position and its display, side by side. The placement owners admit and apply them
    (``rendering/widget_descriptors.py``, ``core/settings/monitor_routes.py``). ``stacks``: the card stands in line with
    the others of its corner, and the row says what it runs into (``ui/widget_stack_predictor.py``); these are the keys
    that change the card's size there, so the row is asked anew for them, the switch and the place alone. None: it stands
    for itself.
    ``position_tip`` and ``display_tip``: the tooltips of the two boxes."""

    stacks: tuple[str, ...] | None = None
    position_tip: str = ""
    display_tip: str = ""


#: What the placement owners read of a card: the two that ``Place`` shows, and the margin from the display's edge, which
#: has a row where the page has a ``Margin``.
PLACE_KEYS = ("position", "monitor", "margin")

@dataclass(frozen=True)
class Note:
    """Words that stand on the page. ``look``: ``info`` explains, ``good`` says that something is as it should be,
    ``aside`` is smaller and quieter, about the rows under it. ``wraps``: a text longer than the page is wide goes on in
    the next line."""

    words: str
    look: str = "info"
    wraps: bool = False


@dataclass(frozen=True)
class Explained:
    """A control, and behind it on the same line the words that explain it."""

    control: Control
    words: str


@dataclass(frozen=True)
class Checks:
    """Switches of one kind in ``columns``, under a line that says what they choose (none: without one)."""

    says: str
    toggles: tuple[Toggle, ...]
    columns: int = 2


@dataclass(frozen=True)
class Margin:
    """How far the card stands from the display's edge: a number the placement owners read."""

    box: Slider


@dataclass(frozen=True)
class Strength:
    """A colour and how much of it, on one row: a swatch, then a slider and its percent."""

    label: str
    colour: Colour
    opacity: Slider


@dataclass(frozen=True)
class Own:
    """A place on the page that the widget's own code fills, for what no other widget has. ``built_by``:
    ``module:function`` of ``(page, rows, control)``, which returns the control's ``Field``. ``words``: the controls
    elsewhere on the page whose tooltips and greying are that code's to say. What is no setting (an account) has no
    ``control``; its code returns what is called each time the page shows what is stored."""

    control: Control | None
    built_by: str
    words: tuple[str, ...] = ()


@dataclass(frozen=True)
class Line:
    """A section in short: its switch, its position and its display in one line behind ``label``, and one control more under
    it."""

    label: str
    control: Control


#: One row of a page: words, a control, or two that belong together side by side; or another section, whose rows stand
#: there (``WidgetSettings.sections``).
Row = Union[Place, Margin, Note, Explained, Control, tuple[Control | Margin, Control | Margin], Checks, Strength, Own, Line, "WidgetSettings"]


@dataclass(frozen=True)
class Rows:
    """Rows that another control hides (``when``) or greys (``enabled_when``) as one. A single control that another one
    greys says so itself (``enabled_when`` of its kind); inside such rows it needs both. ``or_when``: what shows them all
    the same, where ``when`` would hide them. ``while_on``: the page's
    sections any one of which keeps them there while it is on, as a heading's (``Folded``); for rows that stand under
    no heading."""

    rows: tuple[Row, ...]
    when: When = ()
    or_when: When = ()
    enabled_when: EnabledWhen = ()
    while_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class Folded:
    """Rows under a heading that opens and closes. ``key``: under it the page remembers that it was open.

    ``while_on``: the page's sections any one of which keeps the heading on the page while it is on. Without it that is
    the section it belongs to; empty: the heading always stays. ``words``: what stands beside it while it is closed, where
    the names of its rows would say it badly."""

    key: str
    title: str
    rows: tuple[Row | Rows | Folded, ...]
    while_on: tuple[str, ...] | None = None
    words: str = ""


@dataclass(frozen=True)
class WhileOff:
    """A switch that stays on the page while the widget is off, greyed, and ``reason`` with it: something else shows by
    it what the widget has (``engine/settings_live_apply.py`` names who applies it)."""

    toggle: Toggle
    reason: str


def words_of(folded: Folded) -> str:
    """What stands beside a closed heading: the names of what is in it, in the order of its page."""
    if folded.words:
        return folded.words
    own = [row for row in folded.rows if isinstance(row, WidgetSettings) and row.title == folded.title]
    return names_beside(_names_in(own[0].rows if own else folded.rows))


def _names_in(rows: tuple[Row | Rows | Folded, ...]) -> Iterator[str]:
    for row in rows:
        if isinstance(row, (Folded, Rows)):
            yield from _names_in(row.rows)
        elif isinstance(row, WidgetSettings):
            yield row.title
        elif isinstance(row, Place):
            yield from ("Position", "Display")
        elif isinstance(row, Margin):
            yield "Margin"
        elif isinstance(row, tuple):
            yield from _names_in(row)
        elif isinstance(row, Own) and isinstance(row.control, Several):
            yield from row.control.names
        else:
            yield from map(name_of, _controls_of((row,)))


def _controls_of(rows: tuple[Row | Rows | Folded, ...]) -> Iterator[Control]:
    for row in rows:
        if isinstance(row, (Folded, Rows)):
            yield from _controls_of(row.rows)
        elif isinstance(row, Strength):
            yield from (row.colour, row.opacity)
        elif isinstance(row, (Own, Line, Explained)):
            yield from (row.control,) if row.control else ()
        elif isinstance(row, Checks):
            yield from row.toggles
        elif isinstance(row, tuple):
            yield from _controls_of(row)
        elif not isinstance(row, (Place, Margin, Note, WidgetSettings)):
            yield row


def _sections_in(rows: tuple[Row | Rows | Folded, ...]) -> Iterator[WidgetSettings]:
    for row in rows:
        if isinstance(row, WidgetSettings):
            yield from row.sections
        elif isinstance(row, (Folded, Rows)):
            yield from _sections_in(row.rows)


def _first(kind: type, rows: tuple[Row | Rows | Folded, ...]) -> Any:
    """The page's one row of that kind, or none."""
    for row in rows:
        found = row if isinstance(row, kind) else _first(kind, row.rows) if isinstance(row, (Folded, Rows)) \
            else _first(kind, row) if isinstance(row, tuple) else None
        if found is not None:
            return found
    return None


@dataclass(frozen=True)
class WidgetSettings:
    """One stored section, and the page it opens. ``switch`` turns the widget on (None: what cards share, nothing to turn
    on); ``rows`` are shown while it is, ``while_off`` always. ``offpage``: keys that are stored and read but have no row here (colours are the Theme
    Studio's). ``sizes``: the keys whose place Edit takes over while the card stands where Edit put it; the first one
    carries the note that says so. ``markers``: what the load writes for itself in the section, no setting and read by
    nobody else.

    A section can stand among another one's rows: its switch and its rows are drawn there, and it stays a section of its
    own. Rows without headings are shown whether it is on or not, headings go with its switch unless they say otherwise
    (``Folded.while_on``). ``read``, ``keys`` and all
    else here are this section's alone."""

    widget_id: str
    title: str
    switch: Toggle | None
    rows: tuple[Row | Rows | Folded, ...]
    while_off: tuple[WhileOff, ...] = ()
    offpage: tuple[Control, ...] = ()
    sizes: tuple[str, ...] = ()
    foot: int = 8                               # the room under the last heading
    markers: tuple[str, ...] = ()

    @cached_property
    def page_controls(self) -> tuple[Control, ...]:
        """The controls with a place on the page, in its order; ``Place`` is not one of them."""
        return (*((self.switch,) if self.switch else ()), *(row.toggle for row in self.while_off), *_controls_of(self.rows))

    @cached_property
    def sections(self) -> tuple[WidgetSettings, ...]:
        """The sections whose rows the page shows: this one, then those among its rows."""
        return (self, *_sections_in(self.rows))

    @cached_property
    def line(self) -> Line | None:
        return _first(Line, self.rows)

    @cached_property
    def place(self) -> Place | None:
        return _first(Place, self.rows)

    @cached_property
    def margin(self) -> Margin | None:
        return _first(Margin, self.rows)

    @cached_property
    def own(self) -> Own | None:
        return _first(Own, self.rows)

    @cached_property
    def keys(self) -> tuple[str, ...]:
        """Every key the section stores; one without a place is no card's."""
        return (*(control.key for control in (*self.page_controls, *self.offpage)), *self.markers,
                *(PLACE_KEYS if self.place or self.line else ()))

    @property
    def renewed_keys(self) -> frozenset[str]:
        """What the card reads when it is made. The switches and the place have owners of their own."""
        switches = {self.switch.key} if self.switch else set()
        return frozenset(self.keys) - {*switches, *(row.toggle.key for row in self.while_off), *PLACE_KEYS, *self.markers}

    def read(self, widgets: Mapping[str, Any]) -> dict[str, Any]:
        """The widget's values out of the ``widgets`` section, each admitted; the canonical default where there is
        none. ``Place`` is not among them."""
        return self._admitted(widgets, (*self.page_controls, *self.offpage))

    def value(self, widgets: Mapping[str, Any], key: str) -> Any:
        """One of them, for who needs no other."""
        wanted = (control for control in (*self.page_controls, *self.offpage) if control.key == key)
        return self._admitted(widgets, (next(wanted),))[key]

    def _admitted(self, widgets: Mapping[str, Any], controls: tuple[Control, ...]) -> dict[str, Any]:
        stored = widgets.get(self.widget_id)
        stored = stored if isinstance(stored, Mapping) else {}
        defaults = frozen_canonical_default(f"widgets.{self.widget_id}")
        return {control.key: control.admit(stored.get(control.key, defaults[control.key]), defaults[control.key])
                for control in controls}

    def control_attr(self, key: str) -> str:
        """The name a page's control has on the Widgets tab."""
        return f"{self.widget_id}_{'monitor_combo' if key == 'monitor' else key}"

    @property
    def page_attr(self) -> str:
        return f"{self.widget_id}_page"

    @cached_property
    def stack_keys(self) -> frozenset[str]:
        """The keys that can move the line under the place (``Place.stacks``); none where the card stands for itself."""
        if self.line:                           # its size is the first section's to say
            return frozenset((self.switch.key, *PLACE_KEYS[:2]))
        if self.place is None and self.switch:  # no card, but its switch is every card's among its rows
            return frozenset((self.switch.key,) if any(card.stack_keys for card in self.sections[1:]) else ())
        stacks = self.place.stacks if self.place else None
        return frozenset((self.switch.key, *PLACE_KEYS[:2], *stacks)) if stacks is not None else frozenset()

    @property
    def stack_status_attr(self) -> str:
        """The line under the place that says what the card runs into (``Place.stacks``)."""
        return f"{self.widget_id}_stack_status"

    @property
    def control_attrs(self) -> tuple[str, ...]:
        placed = (*(PLACE_KEYS[:2] if self.place or self.line else ()), *(("margin",) if self.margin else ()))
        return tuple(self.control_attr(key) for key in (*(control.key for control in self.page_controls), *placed))


def _number(key: str, label: str, low: int, high: int, *, step: int = 1, suffix: str = " px", tooltip: str = "",
            reads: tuple[int, int] | None = None, enabled_when: EnabledWhen = (),
            accelerated: bool = False, lowest: str = "") -> Slider:
    """A whole number, shown as a number box. ``reads``: the wider limits the card takes from a profile, where the box
    offers less."""
    return Slider(key, label, low, high, tooltip, scale=1, decimals=0, suffix=suffix, integer=True, step=step,
                  enabled_when=enabled_when, accelerated=accelerated, lowest=lowest,
                  admission_low=reads and reads[0], admission_high=reads and reads[1])


def small_letters(value: object) -> str:
    """A name typed by hand, as the names of a ``Choice`` are written (its ``normalizer``)."""
    return str(value).strip().lower()


def first_letter_large(value: object) -> str:
    return str(value).strip().capitalize()


def abandonment_artwork_shape(value: object) -> str:
    """Portrait was called square once."""
    shape = small_letters(value)
    return "portrait" if shape == "square" else shape


#: What a card's surface, or a part's own, can be, as the page calls them.
_SURFACE_NAMES = ("Inherit", *(SURFACE_MATERIAL_LABELS[material] for material in SURFACE_MATERIALS))


def _surface_material() -> Choice:
    """This card's own surface, or the one the cards share."""
    return Choice("surface_material", "Surface Material:", (INHERIT, *SURFACE_MATERIALS),
                  "This card's surface. Inherit follows the Cards surface under Themes > Style Overrides "
                  "(by default the theme's own material); any other choice wins for this card only.",
                  labels=_SURFACE_NAMES,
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
            Place(stacks=("font_size", "show_cpu", "show_gpu", "show_memory", "show_uptime", "show_network")),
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

def _strength(label: str, name: str, colour: str, opacity: str) -> Strength:
    return Strength(label, Colour(colour, label, f"Choose {name} {label} Colour"),
                    Slider(opacity, f"{label} Opacity", 0.0, 1.0, percent=True, tick=10))


_BAR_ON = ("playback_progress_enabled", True)

MEDIA = WidgetSettings(
    "media",
    "Media Widget",
    Toggle("enabled", "", "Enable Media Widget"),
    rows=(
        Folded("provider_layout", "Provider & Layout", (
            Own(Kept("provider", "Provider:", "core.media.provider_registry:preserve_provider_setting"),
                "ui.tabs.media_player_row:add_player_row",
                words=("enabled", "provider", "mute_button_enabled", "spotify_volume_enabled")),
            Place(stacks=("font_size", "artwork_size")),
            (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 10, 72, reads=(8, 256), accelerated=True)),
            Margin(_number("margin", "Margin:", 0, 100, accelerated=True)),
        )),
        Folded("appearance", "Appearance", (
            Colour("color", "Text Colour:", "Choose Spotify Text Colour"),
            Checks("", (
                Toggle("show_album", "", "Show Album Line"),
                Toggle("show_playback_state", "", "Show Playback State Line",
                       "Shows the Playing/Paused state line beneath the track metadata."),
                Toggle("show_header_frame", "", "Show Header Pill (Logo + Title)"),
            )),
            (Toggle("show_background", "", "Show Background Frame"), _surface_material()),
            Rows((
                _strength("Background", "Spotify", "bg_color", "bg_opacity"),
                _strength("Border", "Spotify", "border_color", "border_opacity"),
            ), when=("show_background", True)),
        )),
        Folded("artwork_header", "Artwork", (
            (_number("artwork_size", "Artwork Size:", 100, 300, reads=(48, 512), accelerated=True),
             Toggle("rounded_artwork_border", "", "Rounded Artwork Border")),
        )),
        Folded("controls", "Transport Controls", (
            Checks("", (
                Toggle("show_controls", "", "Show Transport Controls"),
                Toggle("mute_button_enabled", "", "Enable System Mute Button"),
            )),
        )),
        Folded("seek_bar", "Seek Bar", (
            (Toggle("playback_progress_enabled", "", "Show Playback Progress Bar",
                    "Draws the interactive playback/seek pill from the existing Media runtime snapshot. "
                    "It adds no timer, polling cadence, or independent media request."),
             _number("playback_progress_height", "Bar Height:", 3, 18, enabled_when=_BAR_ON)),
            Rows((
                (Colour("playback_progress_track_color", "Track Colour:", "Choose Media Seek Track Colour"),
                 Colour("playback_progress_fill_color", "Fill Colour:", "Choose Media Playback Progress Fill Colour")),
                (Toggle("playback_progress_shadow_enabled", "", "Progress Bar Shadow"),
                 Colour("playback_progress_shadow_color", "Shadow Colour:", "Choose Media Seek Shadow Colour",
                        enabled_when=(_BAR_ON, ("playback_progress_shadow_enabled", True)))),
                (Toggle("playback_progress_glow_enabled", "", "Progress Bar Glow"),
                 Colour("playback_progress_glow_color", "Glow Colour:", "Choose Media Playback Progress Glow Colour",
                        enabled_when=(_BAR_ON, ("playback_progress_glow_enabled", True)))),
            ), enabled_when=_BAR_ON),
        )),
        Folded("volume_control", "Volume Control", (
            Toggle("spotify_volume_enabled", "", "Enable App Volume Slider"),
            (Colour("spotify_volume_track_color", "Track Colour:", "Choose App Volume Track Colour"),
             Colour("spotify_volume_fill_color", "Fill Colour:", "Choose Spotify Volume Fill Colour")),
            (Colour("spotify_volume_border_color", "Outline Colour:", "Choose Spotify Volume Outline Colour"),
             Slider("spotify_volume_border_width_px", "Outline Width:", 0.0, 8.0, scale=10, decimals=1, suffix=" px",
                    step=5)),
        )),
    ),
    offpage=tuple(control for control in _CARD_COLOURS if control.key.startswith("header_")),
    sizes=("font_size", "artwork_size", "playback_progress_height"),
    foot=12,
)

WEATHER = WidgetSettings(
    "weather",
    "Weather Widget",
    Toggle("enabled", "", "Enable Weather Widget"),
    rows=(
        Folded("source_layout", "Location & Layout", (
            Note("\u2713 Uses Open-Meteo API (Free, No API Key Required)", "good"),
            Text("location", "Location:", "City name...", helped_by="ui.widgets.geocode_completer:GeocodeCompleter"),
            Place(stacks=("font_size", "show_forecast")),
            (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 12, 72, reads=(8, 256), accelerated=True)),
            Margin(_number("margin", "Margin:", 0, 200, tooltip="Distance from screen edge in pixels")),
        )),
        Folded("content", "Forecast Content", (
            Checks("", (
                Toggle("show_forecast", "", "Show Forecast Line", "Display tomorrow's forecast below current weather"),
                Toggle("show_five_day_forecast", "", "Show 5-Day Forecast",
                       "Show five daily icons and short weekday labels when the card has vertical room"),
                Toggle("show_details_row", "", "Show Details (Rain/Humidity/Wind)", "Display weather detail metrics with icons"),
                Toggle("show_condition_icon", "", "Show Weather Icon",
                       "Display weather condition icon (clear, cloudy, rain, etc.)"),
            )),
            Rows((
                (Choice("icon_alignment", "Icon Position:", ("LEFT", "RIGHT"), uppercase=True, labels=("Left", "Right")),
                 _number("icon_size", "Icon Size:", 32, 192, reads=(32, 256))),
            ), when=("show_condition_icon", True)),
        )),
        Folded("appearance", "Appearance", (
            Colour("color", "Text Colour:", "Choose Weather Text Colour"),
            (Toggle("show_background", "", "Show Background Frame"), _surface_material()),
            Rows((
                _strength("Background", "Weather", "bg_color", "bg_opacity"),
                _strength("Border", "Weather", "border_color", "border_opacity"),
            ), when=("show_background", True)),
        )),
    ),
    sizes=("font_size", "icon_size"),
    foot=12,
)

_ZONE = Kept("timezone", "Timezone:", offered_by="widgets.timezone_utils:get_common_timezones")
_FACE = Choice("display_mode", "Use Analogue Clock", ("digital", "analog"),
               "Render the main clock as an analogue clock face with hour/minute/second hands.")
#: A double click on a clock changes its face on that display alone (``engine/clock_mode.py``).
_FACES = ByDisplay("display_mode_overrides", _FACE.choices)
_DAY_OR_DATE = ((("show_day_of_week", "show_date"), True),)


def _further_clock(number: int) -> WidgetSettings:
    """A clock that looks like the first one: its own are its switch, its place, its timezone and its faces."""
    return WidgetSettings(f"clock{number}", f"Clock {number}", Toggle("enabled", "", "Enable"),
                          rows=(Line(f"Clock {number}:", _ZONE),), offpage=(_FACES,))


#: What the clocks share stays on the page while any of them is on.
_ANY_CLOCK = ("clock", "clock2", "clock3")
#: What is the first card's alone goes with it, though the rows around it stay for the further ones.
_FIRST_ON = ("enabled", True)

CLOCK = WidgetSettings(
    "clock",
    "Clock Widget",
    Toggle("enabled", "", "Enable Clock"),
    rows=(
        Folded("time", "Time Content", (
            (Choice("format", "Format:", ("12h", "24h"), labels=("12 Hour", "24 Hour")),
             Toggle("show_seconds", "", "Show Seconds")),
            Rows((Own(_ZONE, "ui.tabs.clock_rows:add_zone_row"),), when=_FIRST_ON),
            Toggle("show_timezone", "", "Show Timezone Abbreviation"),
            Checks("", (
                Toggle("show_day_of_week", "", "Show Day of the Week", "Show the timezone-aware weekday below the clock."),
                Toggle("show_date", "", "Show Date", "Show the timezone-aware date as DD/MM/YYYY."),
            )),
            Rows((
                Rows((
                    Choice("calendar_layout", "Day / Date Layout:", ("shared_line", "two_lines"),
                           "Shared Line: WEDNESDAY - 01/01/2026. Two Lines: one row for each.",
                           labels=("Shared Line", "Two Lines")),
                ), when=(("show_day_of_week", True), ("show_date", True))),
                _number("calendar_font_size", "Day / Date Font Size:", 8, 96, reads=(8, 256), accelerated=True),
            ), when=_DAY_OR_DATE),
            Own(_FACE, "ui.tabs.clock_rows:add_face_tick"),
            Rows((
                Checks("", (
                    Toggle("analog_face_shadow", "", "Analogue Face Shadow",
                           "Enable a subtle drop shadow under the analogue clock face and hands."),
                    Toggle("show_numerals", "", "Show Hour Numerals"),
                )),
            ), when=("display_mode", "analog")),
            (Toggle("show_separator", "", "Show Separator Above Day / Date",
                    "Draw the shared horizontal separator between the clock face/time and optional day/date text.",
                    enabled_when=_DAY_OR_DATE),
             _number("separator_thickness", "Separator Thickness:", 1, 8, accelerated=True,
                     tooltip="Thickness of the shared analogue/digital separator line in logical pixels.",
                     enabled_when=(*_DAY_OR_DATE, ("show_separator", True)))),
        ), while_on=_ANY_CLOCK),
        Folded("layout", "Layout", (
            Rows((
                Place(stacks=("font_size", "calendar_font_size", "calendar_layout", "display_mode", "show_date",
                              "show_day_of_week", "show_seconds", "show_timezone")),
            ), when=_FIRST_ON, or_when=("position", "Custom")),     # Edit places them all, and here is the way back
            (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 12, 144, reads=(8, 512), accelerated=True)),
            Rows((Margin(_number("margin", "Margin:", 0, 100, accelerated=True)),), when=_FIRST_ON),
        ), while_on=_ANY_CLOCK),
        Folded("appearance", "Appearance", (
            Colour("color", "Text Colour:", "Choose Clock Colour"),
            (Toggle("show_background", "", "Show Background Frame"), _surface_material()),
            _strength("Background", "Clock", "bg_color", "bg_opacity"),
            _strength("Border", "Clock", "border_color", "border_opacity"),
        ), while_on=_ANY_CLOCK),
        Folded("additional", "Additional Clocks", (
            Note("Additional Clocks (Optional, Share Style with Main Clock)"),
            _further_clock(2),
            _further_clock(3),
        ), while_on=()),
    ),
    offpage=(_FACES,),
    sizes=("font_size", "calendar_font_size"),
    foot=12,
)


def _subreddit(placeholder: str, *stacks: str) -> tuple[Row, ...]:
    """What each Reddit card has for itself: whose posts, how many, and where it stands."""
    return (
        (Text("subreddit", "Subreddit:", placeholder, "Enter the subreddit name (without r/ prefix)"),
         _number("limit", "Items:", LIST_WIDGET_MIN_CAPACITY, LIST_WIDGET_MAX_CAPACITY, suffix="", reads=(1, 25),
                 accelerated=True, tooltip="Number of Reddit posts to display in the widget")),
        Place(stacks=("limit", *stacks), position_tip="Screen position for the Reddit widget (9-grid layout)",
              display_tip="Which monitor(s) to show the Reddit widget on"),
    )


#: What the two cards share stays on the page while either is on.
_ANY_REDDIT = ("reddit", "reddit2")

#: The second card. It looks like the first one (``reddit_card``).
REDDIT2 = WidgetSettings(
    "reddit2",
    "Reddit 2",
    Toggle("enabled", "", "Enable Reddit 2",
           "Shows a second list of posts, with a subreddit and a place of its own. Reddit 1 can be on or off."),
    rows=_subreddit("e.g. earthporn"),
)

REDDIT = WidgetSettings(
    "reddit",
    "Reddit",
    Toggle("enabled", "", "Enable Reddit 1",
           "Shows a small list of posts from a subreddit using the selected Reddit provider. Reddit 2 has a tick of its "
           "own under its heading."),
    rows=(
        Rows((Explained(Choice("provider", "Shared Provider:", ("arctic_shift", "rss", "html", "pullpush", "public_json"),
                               "Shared post source for Reddit 1 and Reddit 2. Arctic Shift lists newest archived posts; indexing "
                               "may lag Reddit. Saved provider selections are respected.",
                               labels=("Arctic Shift (Archive)", "Reddit RSS (Live)", "Reddit HTML (Direct)",
                                       "PullPush (Hosted)", "Reddit Public JSON")),
                        "Shared by Reddit 1 and Reddit 2."),), while_on=_ANY_REDDIT),
        Folded("reddit1", "Reddit 1", _subreddit("e.g. wallpapers", "font_size")),
        Folded("secondary", "Reddit 2", (
            Note("Reddit 2 Inherits Typography and Appearance from Reddit 1.", "aside"),
            REDDIT2,
        ), while_on=()),
        Folded("interaction", "Link Behaviour", (
            Note("Links open in your browser and only respond while Ctrl-held or Interaction Mode interaction modes are "
                 "active.", wraps=True),
            Toggle("exit_on_click", "", "Exit Screensaver When Reddit Links Are Opened",
                   "On: a click opens the link in your browser and ends the screensaver.\n"
                   "Off: the screensaver stays, so you can open several links and read them later."),
        ), while_on=_ANY_REDDIT),
        Folded("shared_layout", "Shared Layout", (
            (FontFamily("font_family", "Font", "Font family for Reddit post titles"),
             _number("font_size", "Font Size", 10, 72, reads=(8, 96), accelerated=True,
                     tooltip="Font size for Reddit post titles (10-72px)")),
            Rows((Margin(_number("margin", "Margin:", 0, 100, accelerated=True)),), when=_FIRST_ON),
        ), while_on=_ANY_REDDIT),
        Folded("shared_appearance", "Shared Appearance", (
            Colour("color", "Text Colour:", "Choose Reddit Text Colour"),
            Checks("", (
                Toggle("show_separators", "", "Show Separator Lines between Posts"),
                Toggle("show_refresh_spiral", "", "Show Refresh Spiral"),
            )),
            (Toggle("show_background", "", "Show Background Frame"), _surface_material()),
            _strength("Background", "Reddit", "bg_color", "bg_opacity"),
            _strength("Border", "Reddit", "border_color", "border_opacity"),
        ), while_on=_ANY_REDDIT),
    ),
    offpage=tuple(control for control in _CARD_COLOURS if control.key.startswith("header_")),
    sizes=("font_size",),
    foot=12,
)


def reddit_card(widgets: Mapping[str, Any], widget_id: str) -> dict[str, Any]:
    """What a Reddit card is drawn with. Reddit 2 takes from Reddit 1 what it has no setting for: its whole look."""
    return {**REDDIT.read(widgets), **WIDGET_SETTINGS[widget_id].read(widgets)}


_CARD_SIZE_TIP = (
    "How {what} the card is until you drag one of its sides in Edit Widget Layout. The square corners there make the "
    "whole card larger or smaller, with everything in it, and leave this number as it is.")


def _feed_card(widget_id: str, title: str, source: Folded, counts: str) -> WidgetSettings:
    """One Feed card, its own feed's or a news category's: they differ in ``source`` alone. ``counts``: its key there
    without which the card does not appear."""
    fold = _feed_fold(widget_id)
    return WidgetSettings(
        widget_id,
        title,
        Toggle("enabled", "", f"Enable {title}"),
        rows=(
            source,
            Folded(f"{fold}_content", "Content", (
                (Choice("view_mode", "Display Type:", ("grid", "list", "compact"), labels=("Grid", "List", "Compact Headlines")),
                 _number("item_limit", "Max Items:", 3, 40, suffix="")),
                Checks("", (
                    Toggle("show_images", "", "Show Locally Cached Article Images"),
                    Toggle("show_subtitle", "", "Show Feed Subtitle",
                           "Show the feed/publisher title as small metadata below the branded header when it differs from "
                           "the configured name."),
                )),
            )),
            Folded(f"{fold}_layout", "Layout", (
                Place(stacks=("font_size", "preferred_width", "preferred_height", counts)),
                Margin(_number("margin", "Margin:", 0, 300)),
                (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 8, 48)),
                (_number("preferred_width", "Card Width:", 320, 1600, tooltip=_CARD_SIZE_TIP.format(what="wide")),
                 _number("preferred_height", "Card Height:", 180, 1800, tooltip=_CARD_SIZE_TIP.format(what="tall"))),
            )),
            Folded(f"{fold}_appearance", "Appearance", (
                (Toggle("show_background", "", "Show Card Background"), _surface_material()),
                Slider("bg_opacity", "Background Opacity:", 0.0, 1.0, percent=True, tick=10),
                Slider("border_opacity", "Border Opacity:", 0.0, 1.0, percent=True, tick=10),
            )),
        ),
        offpage=tuple(control for control in _CARD_COLOURS if control.key in ("color", "bg_color", "border_color")),
        sizes=("preferred_width", "preferred_height", "font_size"),
    )


def _feed_fold(widget_id: str) -> str:
    """Under what the page remembers the card's heading; the ones inside it go on from there."""
    return widget_id.removeprefix("feeds_")


def _own_feed(number: int) -> WidgetSettings:
    widget_id = f"feeds_custom_{number}"
    return _feed_card(widget_id, f"Custom {number}", Folded(f"{_feed_fold(widget_id)}_source", "Source", (
        Text("name", "Name:", tooltip="The card's header title.", longest=80, wide=True),
        Own(Text("feed_url", "Feed URL:", "Feed or website address",
                 "An RSS, Atom or JSON Feed address, or a website address whose feed is found automatically. Nothing is "
                 "fetched while you type; TEST FEED checks it now.\nTwo slots with the same address share one fetch.",
                 longest=8192, wide=True),
            "ui.tabs.feed_rows:add_address"),
    )), "feed_url")


def _news_feed(widget_id: str) -> WidgetSettings:
    providers = news_providers_for(widget_id)
    publishers = Several("providers", tuple(one.provider_id for one in providers), tuple(one.display_name for one in providers))
    return _feed_card(widget_id, news_category(widget_id).label, Folded(f"{_feed_fold(widget_id)}_source", "Sources", (
        Own(publishers, "ui.tabs.feed_rows:add_publishers"),)), "providers")


OWN_FEEDS = tuple(_own_feed(number) for number in range(1, 5))
NEWS_FEEDS = tuple(_news_feed(category.widget_id) for category in NEWS_CATEGORIES)

#: What all the Feed cards share. It is no card and has no switch: each card has its own.
FEEDS = WidgetSettings(
    "feeds",
    "Feeds",
    None,
    rows=(
        _number("refresh_minutes", "Refresh:", 5, 24 * 60, suffix=" min",
                tooltip="How often every enabled Feeds card checks its sources. All sources are checked together in one "
                        "pass; an unchanged feed costs one small conditional request. A failing source waits out its own "
                        "backoff instead."),
        *(Folded(key, title, (Note(words, wraps=True), *(Folded(_feed_fold(card.widget_id), card.title, (card,)) for card in cards)))
          for key, title, words, cards in (
              ("news", "News", "Built-in news categories from official publisher feeds that need no account.", NEWS_FEEDS),
              ("custom", "Custom", "Up to four custom feeds, each an RSS, Atom or JSON Feed address or a website address whose "
                                   "feed is found automatically.", OWN_FEEDS))),
    ),
)


_TIMED = ("show_timestamp", True)
_WORD_LIMIT_TIP = ("A column you have resized on the card itself, in Edit,\n"
                   "shows every word it has room for instead.")

GMAIL = WidgetSettings(
    "gmail",
    "Gmail Widget",
    Toggle("enabled", "", "Enable Gmail Widget"),
    rows=(
        Folded("backend", "Backend", (Own(None, "ui.tabs.gmail_account:add_account"),),
               words="How the widget signs in, and to which account."),
        Folded("layout", "Layout", (
            Place(stacks=("font_size", "limit", "width")),
            (_number("width", "Width:", 200, 1200, step=10, accelerated=True),
             Margin(_number("margin", "Margin:", 0, 100, accelerated=True))),
            (_number("limit", "Max Emails:", LIST_WIDGET_MIN_CAPACITY, LIST_WIDGET_MAX_CAPACITY, suffix="",
                     reads=(1, LIST_WIDGET_MAX_CAPACITY), accelerated=True),
             _number("refresh_minutes", "Refresh:", 1, 60, suffix=" min", reads=(1, 24 * 60), accelerated=True)),
            (Text("filter_label", "Label Filter:", "e.g. INBOX, CATEGORY_PRIMARY"),
             _number("account_slot", "Account Slot:", 0, 9, suffix="", reads=(0, 99), accelerated=True,
                     tooltip="Which account your browser opens mails and the inbox in, if several are signed in to Gmail "
                             "there: 0 is the first one signed in, 1 the second.")),
        )),
        Folded("appearance", "Appearance", (
            (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 8, 48, reads=(8, 96), accelerated=True)),
            Checks("", (
                Toggle("show_sender", "", "Show Sender Name"),
                Toggle("show_subject", "", "Show Subject Line"),
                Toggle("show_envelope_icon", "", "Show Envelope Icon"),
                Toggle("show_three_dot_menu", "", "Show Action Menu (Three-Dot)"),
                Toggle("show_refresh_spiral", "", "Show Refresh Spiral"),
                Toggle("show_unread_count_in_header", "", "Show Unread Count in Header"),
                Toggle("show_header_border", "", "Show Header Border"),
                Toggle("desaturate_when_no_unread", "", "Desaturate Logo When No Unread"),
            )),
            (Toggle("show_timestamp", "", "Show Time Received"),
             Choice("date_display_mode", "Date Style:", ("relative", "numeric", "words"),
                    labels=("Relative", "Numerical", "Words"), enabled_when=_TIMED,
                    normalizer="core.settings.widget_settings:small_letters")),
            Toggle("group_threads", "", "Group Similar Email Threads"),
            Checks("", (
                Toggle("auto_title_case", "", "Auto Title-Case Subjects"),
                Toggle("clean_sender_names", "", "Clean Up Sender Names"),
            )),
            (_number("max_sender_words", "Max Sender Words:", 0, 20, suffix="", lowest="Off", accelerated=True,
                     tooltip=_WORD_LIMIT_TIP),
             _number("max_subject_words", "Max Subject Words:", 0, 30, suffix="", lowest="Off", accelerated=True,
                     tooltip=_WORD_LIMIT_TIP)),
            Own(_number("sender_subject_ratio", "Text Balance:", 10, 80, suffix="%", reads=(10, 90),
                        tooltip="Move left for more sender space or right for more subject space. The split is applied only "
                                "after timestamp, icon, menu, and spacing reserves."),
                "ui.tabs.gmail_rows:add_text_balance"),
            Colour("color", "Text Colour:", "Choose Gmail Text Colour"),
            (Toggle("show_background", "", "Show Background Frame"), _surface_material()),
            _strength("Background", "Gmail", "bg_color", "bg_opacity"),
            _strength("Border", "Gmail", "border_color", "border_opacity"),
        ), words="What each line shows, Date Style, Text Balance, Text Colour and more"),
        Folded("separators", "Separators", (
            Toggle("show_separators", "", "Show Separator Lines"),
            (Colour("separator_color", "Separator Colour:", "Choose Separator Colour"),
             _number("separator_thickness", "Separator Thickness:", 1, 4, reads=(0, 12), accelerated=True)),
            (Colour("boundary_separator_color", "Boundary Colour:", "Choose Boundary Separator Colour"),
             _number("boundary_separator_thickness", "Boundary Thickness:", 1, 6, reads=(0, 12), accelerated=True)),
        ), words="Separator Lines, their colours and thicknesses"),
        Folded("sound", "Notification Sound", (
            Toggle("play_sound_on_new_mail", "", "Play Sound on New Mail"),
            Own(Text("sound_file_path", "Sound File:", "Path to a sound file"), "ui.tabs.gmail_rows:add_sound_file"),
            Slider("sound_volume_percent", "Sound Volume:", 0, 100, scale=1, decimals=0, suffix="%", integer=True, tick=10),
        )),
    ),
    offpage=tuple(control for control in _CARD_COLOURS if control.key.startswith("header_")),
    sizes=("font_size",),
    foot=12,
)


_SHOWS_ART = ("show_artwork", True)
_PULSES = ("progress_pulse", True)
_CAPSULES = ("shelf_style", False)
_LATEST = ("show_latest", True)
_SHAPES = {"wide": "Wide", "square": "Square", "portrait": "Portrait"}


def _shape(*shapes: str, normalizer: str = "small_letters", enabled_when: EnabledWhen = ()) -> Choice:
    return Choice("artwork_shape", "Artwork Shape:", shapes, labels=tuple(_SHAPES[shape] for shape in shapes),
                  normalizer=f"core.settings.widget_settings:{normalizer}", enabled_when=enabled_when)


def _pulse_surface(key: str, label: str, tooltip: str, *also: tuple[str, bool]) -> Choice:
    """A surface of the progress ring's own: not the card's, which it follows until one is chosen."""
    return Choice(key, label, (INHERIT, *SURFACE_MATERIALS), tooltip, labels=_SURFACE_NAMES, enabled_when=(_PULSES, *also),
                  normalizer="core.settings.surface_materials:child_surface_material")


def _steam_card(widget_id: str, title: str, *, place: Place, layout: tuple[Row, ...] = (), appearance: tuple[Row, ...],
                content: tuple[Row, ...] = (), offpage: tuple[Control, ...], sizes: tuple[str, ...] = (),
                reads: tuple[int, int] = (8, 96)) -> WidgetSettings:
    """One Steam card. Its rows stay on the page while the card is off."""
    def fold(name: str, rows: tuple[Row, ...]) -> Folded:
        return Folded(f"{widget_id}_{name.lower()}", name, rows, while_on=())

    return WidgetSettings(
        widget_id,
        title,
        Toggle("enabled", "", f"Enable {title}", f"Show the {title} card."),
        rows=(
            fold("Layout", (place, *layout)),
            fold("Appearance", (
                _surface_material(),
                (FontFamily("font_family", "Font"), _number("font_size", "Font Size", 8, 40, reads=reads)),
                *appearance)),
            *((fold("Content", content),) if content else ()),
        ),
        offpage=offpage,
        sizes=sizes,
    )


STEAM_PROGRESS = _steam_card(
    "steam_progress",
    "Games You Follow",
    place=Place(stacks=()),
    layout=(
        _number("story_cap", "Visible News Stories:", 1, 8, suffix="",
                tooltip="Maximum displayed stories. Additional source stories remain available and X/Y reflow may show fewer "
                        "without refetching."),
    ),
    appearance=(
        Checks("", (Toggle("show_artwork", "", "Show Game Artwork"),
                    Toggle("show_refresh_frame", "", "Frame Around Refresh Control"))),
        _shape("wide", "square", "portrait"),
        (Choice("headline_alignment", "Headline Alignment:", ("left", "center", "right"), labels=("Left", "Center", "Right")),
         _number("headline_truncation_chars", "Headline Limit:", 48, 300, suffix=" chars")),
    ),
    offpage=(
        *(control for control in _CARD_COLOURS if not control.key.startswith("header_")),
        _number("preferred_width", "Width", 180, 1600),
        _number("preferred_height", "Height", 130, 2000),
    ),
    reads=(8, 40),
)

ACHIEVEMENT_PULSE = _steam_card(
    "achievement_pulse",
    "Achievement Pulse",
    place=Place(stacks=()),
    appearance=(
        Toggle("show_artwork", "", "Show Artwork"),
        (_shape("wide", "square", "portrait", enabled_when=_SHOWS_ART),
         _number("square_artwork_size", "Artwork Width:", 140, 190, accelerated=True,
                 enabled_when=(_SHOWS_ART, ("artwork_shape", ("square", "portrait"))))),
        Checks("", (
            Toggle("progress_pulse", "", "Progress Pulse",
                   "Replace the Total percentage capsule with a circular progress display. "
                   "When the numeric percentage changes on an existing refresh/update, the "
                   "circle and number gently pulse once; unchanged values stay completely idle."),
            Toggle("progress_circle_material", "", "Material Progress Circle",
                   "Adds the card's active theme material to the progress circle's inside, as an option. "
                   "The ring itself always follows the card's material, tinted by its colour; "
                   "the percentage and pulse remain unchanged. "
                   "Normal cards keep the original fill and ring; no separate backdrop is captured.", enabled_when=_PULSES),
        )),
        (_pulse_surface("progress_ring_surface_material", "Progress Ring Material:",
                        "The pulse ring's own surface. Inherit follows the card's material; any other choice "
                        "applies to the ring only and never changes the card."),
         _pulse_surface("progress_circle_surface_material", "Progress Circle Material:",
                        "The material inside the ring when Material Progress Circle is on. Inherit follows "
                        "the card's material; any other choice applies to the circle only.", ("progress_circle_material", True))),
        Toggle("shelf_style", "", "Shelf Style",
               "Render supporting Achievement Pulse fields using the compact Abandonment-style "
               "ledger shelf instead of rounded capsules. Capsule-only choices are retained "
               "and become active again when Shelf Style is disabled."),
        # the shelf has no capsules, but the pulse's circle is filled with their colour too
        (Colour("capsule_fill_color", "Capsule Fill:", "Choose Achievement Capsule Fill Colour", enabled_when=_CAPSULES,
                or_enabled_when=_PULSES),
         Colour("capsule_border_color", "Capsule Border:", "Choose Achievement Capsule Border Colour")),
        (Toggle("double_capsules", "", "Enable Double Capsules",
                "Give every displayed supporting field a centered label capsule and a separate value capsule.",
                enabled_when=_CAPSULES),
         _number("capsule_font_size", "Capsule Font Size:", 8, 32,
                 tooltip="Capsule label/value text size. The authored card and capsule rails grow as needed.")),
    ),
    content=(
        Own(Choice("selection_mode", "Game Selection:", ("most_recent", "recent_2", "recent_3", "recent_4", "recent_5", "custom"),
                   labels=("Most Recent", "Recent #2", "Recent #3", "Recent #4", "Recent #5", "Custom App ID")),
            "ui.tabs.steam_rows:add_recent_games"),
        Game("custom_appid", "Custom App ID:"),
        (Toggle("show_latest", "", "Show Latest Unlocks"),
         _number("latest_unlock_count", "Unlocks Shown:", 1, 5, suffix="", enabled_when=_LATEST)),
        Toggle("show_latest_achievement_artwork", "", "Show Latest Achievement Artwork",
               "Show the newest unlocked achievement's 40px Steam icon when its schema provides one.", enabled_when=_LATEST),
        Checks("Displayed Fields:", (
            Toggle("show_total", "", "Show Completion"),
            Toggle("show_playtime", "", "Show Playtime"),
            Toggle("show_previous", "", "Show Previous Game"),
            Toggle("show_source", "", "Show Source"),
            Toggle("show_selected", "", "Show Selection"),
        ), columns=3),
    ),
    offpage=_CARD_COLOURS,
    sizes=("font_size", "artwork_shape", "square_artwork_size"),
)

ABANDONMENT_ISSUES = _steam_card(
    "abandonment_issues",
    "Abandonment Issues",
    place=Place(stacks=()),
    appearance=(
        Toggle("show_artwork", "", "Show Game Artwork"),
        (_shape("portrait", "wide", normalizer="abandonment_artwork_shape", enabled_when=_SHOWS_ART),
         _number("artwork_size", "Artwork Size:", 110, 180, enabled_when=_SHOWS_ART,
                 tooltip="Portrait covers grow the authored card height as needed so artwork never clips.")),
        Colour("accent_color", "Backlog Accent:", "Choose Abandonment Backlog Accent"),
        (Toggle("guilt_desaturater", "", "Guilt Desaturater (Older Artwork)",
                "Apply a smooth capped artwork-only desaturation curve from verified inactivity.", enabled_when=_SHOWS_ART),
         _number("guilt_desaturation_strength", "Maximum Desaturation:", 0, 100, suffix=" %",
                 enabled_when=(_SHOWS_ART, ("guilt_desaturater", True)))),
    ),
    content=(
        Choice("selection_mode", "Selection:", ("smart_rotation", "pinned_game"), labels=("Smart Rotation", "Pinned Game")),
        Own(Game("pinned_appid", "Pinned Game:", enabled_when=("selection_mode", "pinned_game")),
            "ui.tabs.steam_rows:add_pinned_game"),
        _number("minimum_playtime_minutes", "Ignore Sessions Under:", 0, 120, suffix=" min", reads=(0, 1_000_000),
                tooltip="Filter accidental launches while still allowing genuinely forgotten short starts."),
        (_number("preferred_max_playtime_hours", "Prefer Playtime Under:", 1, 1_000, suffix=" h", reads=(1, 100_000),
                 tooltip="Rank shorter starts first without forbidding games above this playtime."),
         _number("preferred_max_unlocked_achievements", "Prefer Unlocks Up To:", 0, 100, suffix="", reads=(0, 100_000),
                 tooltip="Use only existing local Achievement Pulse cache. Unknown counts stay neutral; this never requests "
                         "achievements.")),
        (_number("minimum_inactivity_weeks", "Minimum Inactivity:", 1, 1_000, suffix=" wk", reads=(0, 100_000),
                 tooltip="Only source-verified last-played timestamps older than this threshold qualify."),
         _number("preferred_minimum_inactivity_weeks", "Prefer Inactive For:", 1, 1_000, suffix=" wk", reads=(0, 100_000),
                 tooltip="Rank games with verified last-played age beyond this point first. Steam purchase date is not "
                         "available.")),
        Own(Game("never_show_appids", "Never Show App IDs:", several=True, placeholder="Example: 440, 570, 730",
                 tooltip="Valid text is a comma, semicolon, space, or line-separated list of positive Steam app IDs."),
            "ui.tabs.steam_rows:add_never_shown"),
        Own(None, "ui.tabs.steam_rows:add_library_refresh"),
        Toggle("show_rediscovery_message", "", "Show Rediscovery Message",
               "Show the stable per-game rediscovery line beneath the game title."),
        Checks("Displayed Ledger Fields:", (
            Toggle("show_playtime", "", "Show Total Playtime", "Total owned-library playtime for the selected game."),
            Toggle("show_achievements", "", "Show Achievements",
                   "Unlocked and total achievements from a cached successful snapshot."),
            Toggle("show_last_unlock", "", "Show Last Unlock",
                   "Time since the latest cached achievement unlock, or No Unlocks when proven."),
            Toggle("show_last_played", "", "Show Last Played Date", "Exact UTC date from Steam's verified last-played timestamp."),
            Toggle("show_archive_class", "", "Show Backlog Class",
                   "A non-judgmental engagement-depth label derived from playtime and cached achievements."),
            Toggle("show_queue", "", "Show Shelf Position", "Selection position within the current eligible backlog."),
            Toggle("show_source", "", "Show Source", "Whether the displayed library snapshot came from cache or Steam."),
            Toggle("show_pinned", "", "Show Selection Mode", "Whether this game is pinned or selected by Smart Rotation."),
        ), columns=3),
    ),
    offpage=_CARD_COLOURS,
    sizes=("font_size", "artwork_shape", "artwork_size"),
)

FRIEND_PULSE = _steam_card(
    "friend_pulse",
    "Friend Pulse",
    place=Place(stacks=("view_mode", "visible_row_capacity")),
    layout=(
        (Choice("view_mode", "View:", ("grid", "rows"),
                "Avatar Grid dynamically spaces the visible friends; Activity Rows uses a compact list. Privacy Mode still owns "
                "names and avatars.", labels=("Avatar Grid", "Activity Rows"),
                normalizer="core.settings.widget_settings:small_letters"),
         _number("visible_row_capacity", "Visible Friends:", 1, 24, suffix="",
                 tooltip="Number of friend slots visible without scrolling. Every online friend "
                         "remains in the roster; offline friends fill unused leading slots.")),
    ),
    appearance=(
        (Toggle("show_names", "", "Show Names under Avatars",
                "Show privacy-permitted friend names centered below each avatar in "
                "Avatar Grid view. Strict privacy remains anonymous."),
         _number("name_font_size", "Name Font Size:", 8, 18, tooltip="Friend-name size in Avatar Grid view.")),
        Toggle("show_online_count", "", "Show Friends Online Count",
               "Show X FRIENDS ONLINE in the top-right Friend Pulse summary area."),
    ),
    offpage=(*_CARD_COLOURS, Colour("accent_color", "Accent", "Accent Colour"), _number("preferred_width", "Width", 420, 900)),
    sizes=("font_size", "name_font_size", "visible_row_capacity"),
)

#: The account, what all four cards share, and the cards.
STEAM = WidgetSettings(
    "steam",
    "Steam Widget",
    Toggle("enabled", "", "Enable Steam Widget",
           "Master switch for the Steam widget family. Turning it off disables every Steam card and hides all Steam settings."),
    rows=(
        Folded("connection", "Connection & Privacy", (
            Note("Games You Follow uses your existing linked Steam identity to show public news "
                 "from followed games. Opening Settings reads only encrypted-storage availability "
                 "and bounded cached records; network refreshes run only while an enabled card is active.", wraps=True),
            Own(None, "ui.tabs.steam_account:add_account"),
            Choice("privacy_mode", "Privacy Mode:", ("Strict", "Balanced", "Rich"),
                   normalizer="core.settings.widget_settings:first_letter_large"),
            _number("refresh_minutes", "Steam Refresh Interval:", 5, 240, suffix=" min", reads=(5, 24 * 60),
                    tooltip="The shared freshness window for ordinary Steam data and the exact "
                            "Abandonment Issues automatic game-change cadence. Long-lived sources keep "
                            "their documented TTL; game rotation itself is cache-only."),
            Toggle("show_connection_info_icon", "", "Show Stale Connection Info Icon",
                   "Show a small orange info icon when cached Steam data is at least one day stale and the connection needs "
                   "attention."),
            Own(None, "ui.tabs.steam_account:add_status"),
        ), words="Your Steam account, its key and what the cards may read."),
        *(Folded(card.widget_id, card.title, (card,)) for card in (
            STEAM_PROGRESS, ACHIEVEMENT_PULSE, ABANDONMENT_ISSUES, FRIEND_PULSE)),
    ),
    markers=("switch_version",),
    foot=12,
)


WIDGET_SETTINGS: Mapping[str, WidgetSettings] = MappingProxyType(
    {section.widget_id: section for page in (CLOCK, FEEDS, GMAIL, MEDIA, REDDIT, STEAM, SYSTEM_AUDIO_OSD, SYSTEM_STATS, WEATHER)
     for section in page.sections})

__all__ = ["ByDisplay", "CLOCK", "Checks", "Control", "Explained", "FEEDS", "Folded", "GMAIL", "Game", "Kept", "Line", "MEDIA", "Margin",
           "NEWS_FEEDS", "Note", "OWN_FEEDS", "Own", "PLACE_KEYS", "Place", "REDDIT", "REDDIT2", "Row", "Rows", "STEAM", "Several", "Strength", "SYSTEM_AUDIO_OSD", "SYSTEM_STATS",
           "WEATHER", "WIDGET_SETTINGS", "WhileOff", "WidgetSettings", "reddit_card"]
