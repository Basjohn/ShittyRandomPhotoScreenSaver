"""Every part of a theme as the Theme Studio lists it: where it belongs, what it is called and what it takes. Qt-free.

A part is one key of the draft (``ui.studio.appearance.draft``). Its place comes from the longest entry of the table
below its key starts with, its name from the words that are left; so a role added to a theme appears by itself, in the
bucket of its neighbours. What a part inherits from is read from the tables the product resolves it with
(``ui.widget_visual_roles``, ``ui.appearance_roles``) and stated nowhere else.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from ui.appearance_roles import DEFAULT_SETTINGS_VALUES, DEFAULT_WIDGET_VALUES, LIGHT_WIDGET_VALUES
from ui.settings_theme_spec import Rgba
from ui.studio.appearance.draft import BACKDROP, COLOURS, GRADIENTS, ID, KEYS, NAME, ROLES, SHADOWS, SPARSE, split_key
from ui.studio.appearance.preview_views import DISABLED, HOVER, PRESSED, REST
from ui.theme_semantics import is_light
from ui.widget_visual_roles import WIDGET_VISUAL_ROLE_PARENTS

SETTINGS_SCOPE: Final = "settings"
WIDGETS_SCOPE: Final = "widgets"
SCOPE_TITLES: Final[Mapping[str, str]] = MappingProxyType({SETTINGS_SCOPE: "Settings", WIDGETS_SCOPE: "Widgets"})

COLOUR, SHADOW, GRADIENT, WINDOW_MATERIAL = "colour", "shadow", "gradient", "window material"


@dataclass(frozen=True, slots=True)
class Bucket:
    bucket_id: str
    scope: str
    title: str
    icon: str                       # a ``StudioIcon`` name


@dataclass(frozen=True, slots=True)
class Part:
    key: str
    title: str
    group: str                      # "" where the bucket is one group
    bucket: Bucket
    kind: str                       # one of the four above, or an ``AppearanceRole`` kind

    @property
    def scope(self) -> str:
        return self.bucket.scope

    @property
    def full_title(self) -> str:
        """The part's name where nothing around it says what it belongs to."""
        return f"{self.group}: {self.title}" if self.group and self.group != self.title else self.title


#: Bucket (scope, title, icon) -> what belongs in it: the start of a key after its scope's first word, and its group.
_PLACES: Final = (
    (SETTINGS_SCOPE, "Window", "window", {
        "backdrop": "Window", "colors.window": "Window", "roles.window": "Window", "roles.border": "Window",
        "colors.content": "Window", "colors.chrome": "Window", "shadows.shell": "Window",
        "colors.window.titlebar": "Title Bar", "shadows.text.title": "Title Bar",
    }),
    (SETTINGS_SCOPE, "Text", "text", {"colors.text": "", "roles.text": "", "shadows.text": "", "colors.control.checkbox": ""}),
    (SETTINGS_SCOPE, "Navigation", "menu", {
        "colors.navigation.sidebar": "Side Bar", "colors.navigation.tab": "Page Buttons",
        "shadows.navigation.tab": "Page Buttons", "colors.navigation.subtab": "Pills",
    }),
    (SETTINGS_SCOPE, "Sections", "copy", {
        "colors.panel": "Panels", "roles.panel": "Panels", "shadows.panel": "Panels", "colors.bucket.closed": "Closed Buckets",
        "shadows.bucket.closed": "Closed Buckets", "colors.bucket.open": "Open Buckets", "shadows.bucket.open": "Open Buckets",
    }),
    (SETTINGS_SCOPE, "Buttons", "button", {
        "colors.control.button": "Buttons", "shadows.button": "Buttons", "colors.control.ghost_action": "Buttons",
        "colors.control.setup_action": "Setup Buttons", "colors.control.mode": "Mode Buttons",
    }),
    (SETTINGS_SCOPE, "Fields & Lists", "edit", {
        "colors.control.input": "Fields", "shadows.input": "Fields", "colors.control.stepper": "Field Arrows",
        "colors.control.list": "Lists", "colors.combo.popup": "Open Lists",
    }),
    (SETTINGS_SCOPE, "Sliders", "slider", {
        "colors.slider": "Slider", "colors.slider.groove": "Groove", "gradients.slider.groove": "Groove",
        "colors.slider.fill": "Fill", "gradients.slider.fill": "Fill", "colors.slider.handle": "Handle",
        "gradients.slider.handle": "Handle",
    }),
    (SETTINGS_SCOPE, "Popups & Tooltips", "speech", {
        "colors.popup.container": "Popup", "shadows.popup": "Popup", "colors.popup": "Popup",
        "colors.popup.input": "Studio Fields", "colors.popup.icon": "Popup Icons",
        "colors.tooltip": "Tooltips", "colors.context.menu": "Menus",
    }),
    (SETTINGS_SCOPE, "Colour Pickers", "palette", {
        "colors.swatch": "Colour Buttons", "colors.color_picker": "Colour Dialog", "colors.shadow.direction": "Shadow Direction",
    }),
    (SETTINGS_SCOPE, "Sources & About Pages", "help", {
        "colors.sources.ratio": "Source Balance", "colors.sources.rss_input": "Feed Address", "colors.about": "About",
        "colors.about.art": "About", "colors.about.card": "About Card", "colors.about.link": "About Links",
        "colors.about.more": "About More", "colors.about.notice": "About Notice", "colors.about.hotkeys": "About",
        "colors.about.blurb": "About",
    }),
    (WIDGETS_SCOPE, "Cards", "copy", {
        "colors.card": "", "roles.card": "", "roles.border": "", "roles.text": "",
    }),
    (WIDGETS_SCOPE, "Shared Details", "sparkle", {"colors.widget": "", "colors.widget.gradient": "Gradient"}),
    (WIDGETS_SCOPE, "Headers", "header", {"colors.header": "", "roles.header": ""}),
    (WIDGETS_SCOPE, "Media", "play", {
        "roles.media.card": "Card", "colors.media.header": "Header", "colors.media.transport": "Control Bar",
        "roles.media.transport": "Control Bar", "colors.media.mute": "Mute Button", "colors.media.volume": "Volume",
        "roles.media.volume": "Volume", "colors.media.progress": "Seek Bar",
    }),
    (WIDGETS_SCOPE, "Clock", "clock", {"colors.clock": "", "roles.clock.card": "Card"}),
    (WIDGETS_SCOPE, "Weather", "cloud", {"colors.weather": "", "roles.weather.card": "Card"}),
    (WIDGETS_SCOPE, "Reddit", "speech", {
        "colors.reddit": "Reddit", "colors.reddit2": "Reddit 2", "colors.reddit.header": "Header",
        "colors.reddit2.header": "Reddit 2 Header", "roles.reddit.card": "Card",
    }),
    (WIDGETS_SCOPE, "Gmail", "mail", {
        "colors.gmail": "Messages", "colors.gmail.header": "Header", "colors.gmail.action": "Buttons",
        "roles.gmail.card": "Card",
    }),
    (WIDGETS_SCOPE, "Feeds", "news", {
        "roles.feeds.card": "Card", "colors.feeds_custom_1.header": "Feed 1 Header",
        "colors.feeds_custom_2.header": "Feed 2 Header", "colors.feeds_custom_3.header": "Feed 3 Header",
        "colors.feeds_custom_4.header": "Feed 4 Header", "colors.feeds_news_world.header": "World News Header",
        "colors.feeds_news_us.header": "US News Header", "colors.feeds_news_politics.header": "Politics Header",
        "colors.feeds_news_gaming.header": "Gaming Header", "colors.feeds_news_tech.header": "Tech Header",
        "colors.feeds_news_anime.header": "Anime Header",
    }),
    (WIDGETS_SCOPE, "Steam", "gamepad", {
        "roles.steam.card": "Card", "colors.steam": "Panels", "colors.steam.panel": "Panels", "colors.steam.badge": "Badges",
        "colors.steam.gradient": "Gradient", "colors.steam.info": "Info Label", "colors.steam.tooltip": "Tooltip",
        "colors.steam.artwork": "Artwork", "colors.steam.artwork.gradient": "Artwork Gradient",
        "colors.steam.progress": "Progress", "colors.steam.metric": "Figures",
        "colors.steam.friend_pulse": "Friend Pulse", "colors.friend_pulse.header": "Friend Pulse Header",
        "colors.achievement_pulse.header": "Achievement Pulse Header", "colors.steam_progress.header": "Games You Follow Header",
        "colors.abandonment_issues": "Abandonment Issues", "colors.abandonment_issues.header": "Abandonment Issues Header",
    }),
    (WIDGETS_SCOPE, "System Stats", "chip", {
        "roles.system_stats.card": "Card", "colors.system_stats.header": "Header", "colors.system_stats.cpu": "Figures",
        "colors.system_stats.ram": "Figures", "colors.system_stats.metric": "Figures",
    }),
    (WIDGETS_SCOPE, "Volume Display", "speaker", {"colors.system_audio_osd": "", "roles.system_audio_osd.card": "Card"}),
    (WIDGETS_SCOPE, "Context Menu", "menu", {
        "colors.context.menu": "Menu", "roles.context.menu": "Menu", "colors.context.menu.indicator": "Menu Check Box",
        "colors.context.submenu": "Submenu", "colors.context.submenu.indicator": "Submenu Check Box",
    }),
    (WIDGETS_SCOPE, "Overlays", "eye", {"colors.overlay.paused": "Paused", "colors.overlay.control": "Controls",
                                        "roles.overlay.control": "Controls"}),
)

_SETTINGS_COLOURS: Final = "settings.colors."
_WIDGETS_COLOURS: Final = "widgets.colors."
#: What the format of a theme has a place for and nothing SRPSS draws takes: a theme keeps what it says there, and nobody
#: is asked for it. (Every control has another role by now; ``Docs/Tasks/SideDefects.md`` lists them.)
WITHOUT_EFFECT: Final = frozenset({"settings.shadows.scrollbar", *(_WIDGETS_COLOURS + role for role in (
    "gmail.action.hover", "media.mute.border", "media.mute.inner_border", "media.transport.separator",
    "steam.panel.alt_surface", "steam.artwork.surface", "steam.artwork.stripe", "system_audio_osd.icon", "context.menu.disabled_text",
    "context.submenu.checked_surface")), *(_SETTINGS_COLOURS + role for role in (
    "chrome.size_grip", "text.helper_disabled", "panel.group.title_text", "slider.recommended_mark",
    "control.ghost_action.surface", "control.ghost_action.hover_surface", "control.ghost_action.pressed_surface",
    "control.ghost_action.disabled_surface", "control.ghost_action.border", "control.ghost_action.hover_border",
    "control.ghost_action.text",
    *(f"control.checkbox.{box}.{part}" for box in ("indicator", "checked")
      for part in ("surface", "highlight_border", "right_shadow_border", "bottom_shadow_border")),
    "popup.container.border", "popup.button.surface", "popup.button.hover_surface", "popup.button.pressed_surface",
    "popup.button.border", "popup.button.text", "popup.input.surface", "popup.input.border", "popup.input.text",
    "popup.icon.info", "popup.icon.question",
    "context.submenu.surface", "context.submenu.selected_surface", "context.submenu.checked_surface", "context.submenu.border",
    "context.submenu.text", "context.submenu.checked_text",
    "color_picker.base", "color_picker.text", "color_picker.button", "color_picker.button_text"))})
#: What no page of the stage shows, and where it is.
ELSEWHERE: Final[Mapping[str, str]] = MappingProxyType({
    _WIDGETS_COLOURS + "media.mute.muted_icon": "on the mute button while the sound is off"} | {
    _SETTINGS_COLOURS + role: where for role, where in {
    "panel.group.text": "in Guided Setup",
    "popup.input.focus_border": "in the Visualizer Studio", "window.titlebar.surface": "in the Visualizer Studio",
    "sources.ratio.disabled_surface": "on the Sources page while only folders or only feeds are used",
    "sources.ratio.disabled_border": "on the Sources page while only folders or only feeds are used",
}.items()})
#: What a page shows only in some themes, by how the key ends, and when.
ONLY_WHEN: Final[Mapping[str, str]] = MappingProxyType({
    ".guard": "behind a see-through surface", ".backing": "on see-through panels",
    ".panel.group.surface": "in Guided Setup, in the Visualizer Studio and behind the smallest lines over clear glass",
    ".text.ring": "around words on clear glass", ".border.opacity": "with a see-through border",
    **{f"settings.shadows.text.{words}": "where the glass is not clear, or with Ring on Clear Glass at 0 %"
       for words in ("title", "page", "section")},
    ".progress.disc": "with a see-through card",
})

#: What a key is called where its own words would not say it.
_NAMES: Final[Mapping[str, str]] = MappingProxyType({
    BACKDROP: "Material",
    "settings.colors.window.dialog_glass": "Surface", "settings.colors.window.titlebar.button.surface": "Button",
    "settings.roles.border.shown": "Borders", "settings.colors.content.surface": "Page Surface",
    "settings.colors.about.blurb.text": "Blurb", "settings.colors.about.hotkeys.text": "Hotkeys",
    "settings.colors.chrome.outer_border": "Outer Border", "settings.colors.control.checkbox.text": "Check Box Label",
    "settings.shadows.shell.panel": "Panel Shadow", "settings.shadows.text.title": "Title Shadow",
    "settings.shadows.text.page": "Page Title Shadow", "settings.shadows.text.section": "Section Title Shadow",
    "settings.roles.text.tone": "Tone", "settings.roles.text.ring": "Ring on Clear Glass", "settings.roles.panel.backing": "Text Backing", "settings.shadows.navigation.tab": "Shadow",
    "settings.shadows.panel.group": "Shadow", "settings.shadows.bucket.closed": "Shadow",
    "settings.shadows.bucket.open": "Shadow", "settings.shadows.button.pill": "Shadow",
    "settings.shadows.input.spin_combo": "Shadow",
    "settings.shadows.popup.dialog": "Shadow",
    "widgets.roles.border.shown": "Borders", "widgets.roles.text.tone": "Text Tone",
    "widgets.roles.card.guard": "Text Backing", "widgets.roles.header.guard": "Text Backing",
    "widgets.roles.context.menu.guard": "Text Backing", "widgets.roles.media.transport.guard": "Icon Backing",
    "widgets.roles.media.volume.guard": "Backing",
    **{f"widgets.roles.{family}.card.guard": "Text Backing"
       for family in ("clock", "weather", "media", "reddit", "gmail", "feeds", "steam", "system_stats")},
    "widgets.colors.widget.panel": "Panel", "widgets.colors.widget.panel.alt": "Panel, Second",
    "widgets.colors.steam.panel.alt_surface": "Surface, Second", "widgets.colors.steam.separator": "Separator",
    "widgets.colors.system_stats.cpu.accent": "CPU", "widgets.colors.system_stats.ram.accent": "RAM",
    "widgets.colors.gmail.boundary_separator": "Separator, List Edge",
})
#: State words of a role, in the order a control goes through them.
_STATES: Final[Mapping[str, str]] = MappingProxyType({
    "hover": "Hover", "focus": "Focused", "pressed": "Pressed", "active": "Last Moved", "selected": "Selected",
    "checked": "Checked", "read": "Read", "disabled": "Disabled",
})
#: Those of them the stage shows its controls in on request; in the others something always is.
_SHOWN_IN: Final[Mapping[str, str]] = MappingProxyType({
    "hover": HOVER, "focus": PRESSED, "pressed": PRESSED, "disabled": DISABLED})
_NOUNS: Final = ("material", "opacity", "surface", "fill", "background", "border", "borders", "outline", "text", "start",
                 "middle", "end")


def _name(key: str, rest: str) -> tuple[str, int]:
    """What ``rest`` (the words of ``key`` its place does not say) is called, and where in its group it stands."""
    states, words = [], []
    for word in rest.replace(".", "_").split("_"):
        (states if word in _STATES else words).append(word)
    title = _NAMES.get(key) or " ".join(word.capitalize() for word in words)
    said = title.split(",")[0].lower().split(" ")
    noun = said[0] if said[0] in _NOUNS else said[-1]           # Border Material stands with the border's own
    order = (_NOUNS.index(noun) if noun in _NOUNS else len(_NOUNS)) * 10
    if states and key not in _NAMES:
        shown = [_STATES[word] for word in states]
        title = f"{title}, {' '.join(shown)}" if title else shown[0]
        order += 1 + list(_STATES).index(states[-1])
    return title, order


def _kind(key: str) -> str:
    kind, role = split_key(key)
    if key == BACKDROP:
        return WINDOW_MATERIAL
    if kind in COLOURS:
        return COLOUR
    return {SHADOWS: SHADOW, GRADIENTS: GRADIENT}.get(kind) or ROLES[kind][role].kind


def _all_parts() -> dict[str, Part]:
    places: dict[str, tuple[int, int, Bucket, str]] = {}
    for at, (scope, title, icon, starts) in enumerate(_PLACES):
        bucket = Bucket(f"{scope}/{title}", scope, title, icon)
        groups = list(dict.fromkeys(starts.values()))
        for start, group in starts.items():
            places[f"{scope}.{start}"] = (at, groups.index(group), bucket, group)
    found = []
    for key in KEYS - {ID, NAME} - WITHOUT_EFFECT:
        start = key
        while start not in places:
            start, dot, _ = start.rpartition(".")
            if not dot:
                raise LookupError(f"{key} has no place in the Theme Studio's list")
        at, group_at, bucket, group = places[start]
        title, order = _name(key, key[len(start) + 1:])
        found.append(((at, group_at, order, title), Part(key, title or group, group, bucket, _kind(key))))
    return {part.key: part for _order, part in sorted(found, key=lambda item: item[0])}


#: Every part, in the order it is listed.
PARTS: Final[Mapping[str, Part]] = MappingProxyType(_all_parts())
BUCKETS: Final[tuple[Bucket, ...]] = tuple(dict.fromkeys(part.bucket for part in PARTS.values()))


def state_of(key: str) -> str:
    """The state of the stage's controls that shows a part."""
    words = key.replace(".", "_").split("_")
    return next((state for word, state in _SHOWN_IN.items() if word in words), REST)


# where a value comes from ------------------------------------------------------------------------------------------------------

def _parent(key: str) -> str | None:
    if key not in SPARSE:
        return None
    kind, role = split_key(key)
    parent = WIDGET_VISUAL_ROLE_PARENTS.get(role) if kind in COLOURS else ROLES[kind][role].parent
    return None if parent is None or parent.startswith("local.") else f"{kind}.{parent}"


PARENTS: Final[Mapping[str, str]] = MappingProxyType(
    {key: parent for key in sorted(KEYS) if (parent := _parent(key)) is not None})
#: What inherits from a part directly, in the listed order.
FOLLOWERS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {parent: tuple(key for key in PARTS if PARENTS.get(key) == parent) for parent in set(PARENTS.values())})
#: A colour no theme of the chain gives is made by the card itself (``local.*``). The core colour it is nearest to is
#: where an edit starts from.
_LOCAL_START: Final = {"surface": "card.background", "fill": "card.background", "border": "card.border",
                       "separator": "card.border", "outline": "card.border"}

OWN, INHERITED, DEFAULT, CARD = "own", "inherited", "default", "card"


@dataclass(frozen=True, slots=True)
class Resolved:
    """What a part is worth in a draft. ``source``: the part that says it ("" when no part does)."""

    value: Any
    source: str
    origin: str                     # OWN, INHERITED, DEFAULT (the product's own value) or CARD (each card makes its own)


#: What says whether a draft is a light theme, and what a light theme's defaults are other ones for.
_TONE_PARTS: Final = ("widgets.colors.card.text", "widgets.colors.card.background", "widgets.roles.text.tone")
_TONED: Final = tuple(f"widgets.roles.{role}" for role, value in LIGHT_WIDGET_VALUES.items()
                      if value != DEFAULT_WIDGET_VALUES[role])


def _widget_defaults(values: Mapping[str, Any]) -> Mapping[str, Any]:
    text, card, tone = (values[key] for key in _TONE_PARTS)
    return LIGHT_WIDGET_VALUES if is_light(tone, Rgba(*text), Rgba(*card)) else DEFAULT_WIDGET_VALUES


def resolved(values: Mapping[str, Any], key: str, *, without_own: bool = False) -> Resolved:
    """``key``'s value the way the product finds it. ``without_own``: what it would be if the draft said nothing itself."""
    if values[key] is not None and not without_own:
        return Resolved(values[key], key, OWN)
    source = PARENTS.get(key)
    while source is not None:
        if values[source] is not None:
            return Resolved(values[source], source, INHERITED)
        source = PARENTS.get(source)
    kind, role = split_key(key)
    if kind in ROLES:
        value = (DEFAULT_SETTINGS_VALUES if kind == "settings.roles" else _widget_defaults(values))[role]
        return Resolved(list(value) if isinstance(value, tuple) else value, "", DEFAULT)
    end = role
    while not end.startswith("local."):
        end = WIDGET_VISUAL_ROLE_PARENTS[end]
    nearest = next((core for word, core in _LOCAL_START.items() if word in end), "card.text")
    return Resolved(values[f"{kind}.{nearest}"], "", CARD)


def affected(keys: frozenset[str]) -> frozenset[str]:
    """``keys`` and everything whose value may come from them."""
    found, waiting = set(), list(keys)
    while waiting:
        key = waiting.pop()
        if key in found:
            continue
        found.add(key)
        waiting.extend(FOLLOWERS.get(key, ()))
        if key in _TONE_PARTS:
            waiting.extend(_TONED)
        if key in ("widgets.colors.card.background", "widgets.colors.card.border", "widgets.colors.card.text"):
            waiting.extend(part for part in PARTS if part in SPARSE and part.startswith("widgets.colors."))
    return frozenset(found)


__all__ = ["BUCKETS", "Bucket", "CARD", "COLOUR", "DEFAULT", "ELSEWHERE", "FOLLOWERS", "GRADIENT", "INHERITED", "ONLY_WHEN", "OWN", "PARENTS",
           "PARTS", "Part", "Resolved", "SCOPE_TITLES", "SETTINGS_SCOPE", "SHADOW", "WIDGETS_SCOPE", "WINDOW_MATERIAL",
           "WITHOUT_EFFECT",
           "affected", "resolved", "state_of"]
