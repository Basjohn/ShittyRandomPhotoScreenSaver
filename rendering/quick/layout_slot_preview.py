"""A layout slot's preview on one display: what it says, what its next press does, and how long it stays.

``LayoutSlotPreviewModel`` is the one owner of a display's preview. A digit shows a slot (``LOAD``), Shift+digit asks
before a used slot is replaced (``REPLACE``); the same press again while it stands is the second press
(``completes``). It closes ``GRACE_MS`` after it was last shown, or on Esc, and from that moment no press completes it,
though it is still sliding out. The scene (``LayoutSlotPreview.qml``) slides and fades by itself; this holds one
single-shot deadline while a preview stands, and nothing otherwise.

The sketch (``sketch_layout``) is what a slot without a picture shows: its cards' saved rectangles with their names.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QColor

from core.logging.logger import get_logger

logger = get_logger(__name__)

GRACE_MS = 4000             # operator, 23 Dec: "say a 4s grace period before sliding back away"

LOAD = "load"               # the same digit again loads
REPLACE = "replace"         # the same Shift+digit again saves over the slot
NOTE = "note"               # nothing to complete: an empty slot, a save's note

PICTURE_FRACTION = 0.25     # of the display's width, in device pixels
PICTURE_LEAST_PX = 640
_WARNING_CONTRAST = 5.9     # small text asks for 4.5 on a plain card; the rest is for one that shows the scene


def picture_width_px(display_width_px: int) -> int:
    """How wide a slot's picture is for a display this wide, in device pixels (never wider than half of it)."""
    wanted = max(PICTURE_LEAST_PX, round(display_width_px * PICTURE_FRACTION))
    return max(1, min(wanted, display_width_px // 2))


@dataclass(frozen=True, slots=True)
class LayoutSlotCard:
    """One preview's words and pictures."""

    kind: str
    slot_id: str
    heading: str
    names: str = ""
    keys: tuple[str, ...] = ()              # the next press ("Shift", "3"), drawn as keys; none: there is none
    then: str = ""                          # what it does ("again to load")
    aside: str = ""                         # beside that
    loses: bool = False                     # it warns: the next press destroys the only copy of this layout
    same_as: str = ""
    picture: str = ""                       # a file URL, or ""
    sketch: tuple[Mapping[str, Any], ...] = field(default=())
    awaited: bool = False                   # its picture is on its way (``set_picture``)

    @property
    def action(self) -> str:
        """The line that says what the next press does."""
        return f"Press {'+'.join(self.keys)} {self.then}" if self.keys else ""

    @property
    def pictured(self) -> bool:
        return bool(self.picture or self.sketch or self.awaited)


class LayoutSlotPreviewModel(QObject):
    """One display generation's preview."""

    cardChanged = Signal()                  # another card: the scene swaps its words
    pictureChanged = Signal()               # the same card's picture arrived
    shownChanged = Signal(bool)
    hidden = Signal()                       # it has slid out: the scene shows nothing of it
    lookChanged = Signal()
    pictureSizeChanged = Signal()

    def __init__(self, *, screen_index: int, runtime_generation: int | None,
                 single_shot: Callable[..., Any] | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.screen_index = int(screen_index)
        self._runtime_generation = runtime_generation
        self._single_shot = single_shot
        self._card: LayoutSlotCard | None = None
        self._picture = ""
        self._shown = False
        self._gone = True
        self._closed = False
        self._deadline: Any | None = None
        self._look: dict[str, Any] = {}
        self._picture_size = (0.0, 0.0)

    # The owner's side --------------------------------------------------------------------------------------------------
    @property
    def showing(self) -> bool:
        """It stands (or slides in): Esc closes it, and the same press again completes it."""
        return self._shown

    @property
    def on_screen(self) -> bool:
        """The scene may still show some of it (it stands, or slides out)."""
        return not self._gone

    @property
    def card(self) -> LayoutSlotCard | None:
        return self._card

    def completes(self, kind: str, slot_id: str) -> bool:
        """Whether this press is the second one of the preview that stands."""
        card = self._card
        return self._shown and card is not None and card.kind == kind and card.slot_id == slot_id

    def show(self, card: LayoutSlotCard) -> None:
        """Slide ``card`` in, or put it in the place of the one that stands; the grace period starts anew."""
        if self._closed:
            return
        self._cancel_deadline()
        self._card, self._picture, self._gone = card, card.picture, False
        self.cardChanged.emit()
        self.pictureChanged.emit()
        if not self._shown:
            self._shown = True
            self.shownChanged.emit(True)
        shot = self._single_shot
        if shot is None:
            from core.threading.manager import ThreadManager
            shot = ThreadManager.single_shot
        self._deadline = shot(GRACE_MS, self._grace_over)

    def set_display(self, width_px: int, height_px: int, pixel_ratio: float) -> None:
        """The display's own pixels: a picture taken on it is shown one to one."""
        if width_px > 0 and height_px > 0:
            width = picture_width_px(width_px)
            size = (width / pixel_ratio, max(1, round(height_px * width / width_px)) / pixel_ratio)
            if size != self._picture_size:
                self._picture_size = size
                self.pictureSizeChanged.emit()

    def set_picture(self, slot_id: str, url: str) -> None:
        """The picture of the slot on show (taken or written since it appeared)."""
        card = self._card
        if card is not None and card.slot_id == slot_id and card.pictured and url != self._picture:
            self._picture = url
            self.pictureChanged.emit()

    def dismiss(self) -> bool:
        """Slide it out now. False: nothing stood."""
        self._cancel_deadline()
        if not self._shown:
            return False
        self._shown = False
        self.shownChanged.emit(False)
        return True

    def close(self) -> None:
        """The display's generation ends: nothing more is shown."""
        self._closed = True
        self._cancel_deadline()
        if self._shown:
            self._shown = False
            self.shownChanged.emit(False)

    def set_look(self, look: Mapping[str, Any]) -> None:
        """The theme's card as this preview draws it (``resolve_layout_slot_look``)."""
        look = dict(look)
        if look != self._look:
            self._look = look
            self.lookChanged.emit()

    def _grace_over(self) -> None:
        self._deadline = None
        self.dismiss()

    def _cancel_deadline(self) -> None:
        deadline, self._deadline = self._deadline, None
        if deadline is not None:
            deadline.cancel()

    # The scene's side --------------------------------------------------------------------------------------------------
    @Slot()
    def slidOut(self) -> None:
        """The scene's slide out ended."""
        if not self._shown and not self._gone:
            self._gone = True
            self.hidden.emit()

    def _card_map(self) -> dict[str, Any]:
        card = self._card
        if card is None:
            return {}
        return {"slot": card.slot_id, "heading": card.heading, "names": card.names, "keys": list(card.keys),
                "then": card.then, "aside": card.aside, "replaces": card.kind == REPLACE, "loses": card.loses,
                "sameAs": card.same_as, "pictured": card.pictured, "sketch": [dict(row) for row in card.sketch]}

    content = Property("QVariantMap", _card_map, notify=cardChanged)
    picture = Property(str, lambda self: self._picture, notify=pictureChanged)
    shown = Property(bool, lambda self: self._shown, notify=shownChanged)
    look = Property("QVariantMap", lambda self: self._look, notify=lookChanged)
    pictureWidth = Property(float, lambda self: self._picture_size[0], notify=pictureSizeChanged)
    pictureHeight = Property(float, lambda self: self._picture_size[1], notify=pictureSizeChanged)


def _warning_on(card: QColor) -> QColor:
    """The app's warning colour, moved away from ``card``'s until small text in it reads there: one colour for all that
    a replace says, which each line's own correction (``ShadowedText``) would otherwise make two of."""
    from ui.settings_theme_runtime import get_active_settings_theme
    from ui.settings_theme_spec import Rgba
    from ui.theme_semantics import contrast_ratio

    colour = QColor(*get_active_settings_theme().color("popup.icon.warning").as_tuple())
    ground = Rgba(*card.getRgb()[:3], 255)
    for _step in range(16):
        if contrast_ratio(Rgba(*colour.getRgb()), ground) >= _WARNING_CONTRAST:
            break
        colour = colour.darker(106) if card.lightnessF() > 0.5 else colour.lighter(106)
    return colour


def resolve_layout_slot_look(widgets: Mapping[str, Any], shadow_values: Mapping[str, Any]) -> dict[str, Any]:
    """The widget cards' own card for the preview: the active theme's surface, border, corners, material and inks with
    the user's shared Style Overrides, and the shadow every card casts."""
    from core.settings.surface_opacity import adjusted_surface_density
    from ui.widget_theme_active import get_active_widget_theme

    from .context_menu import project_quick_context_menu_palette, project_quick_context_menu_shadow
    from core.settings.surface_materials import NORMAL
    from .widgets.surface_material import resolve_border_surface_mode, resolve_global_surface_material, \
        surface_text_color
    from .widgets.theme_projection import drawn_borderless, drawn_card_border_width_px, drawn_card_corners, \
        drawn_opacity_adjust, resolve_rgba_role, theme_surface_mode

    theme = get_active_widget_theme()
    menu = project_quick_context_menu_palette()
    material = resolve_global_surface_material(widgets)
    adjust = drawn_opacity_adjust(widgets, "widget")
    background, border = QColor(*theme.color("card.background").as_tuple()), QColor(*theme.color("card.border").as_tuple())
    if material == NORMAL:
        # It floats over other cards, as the context menu does: never less dense than that.
        background.setAlphaF(max(adjusted_surface_density(background.alphaF(), adjust),
                                 menu.menu_surface[3] / 255.0))
    borderless = drawn_borderless(widgets)
    if borderless:
        border.setAlpha(0)
    corners = drawn_card_corners("")
    text = QColor(*theme.color("card.text").as_tuple())

    def role(name: str, fallback: tuple[int, int, int, int]) -> QColor:
        return QColor(*resolve_rgba_role(name, local_roles=None, fallback=fallback))

    key = {name: role(f"header.{name}", fallback)
           for name, fallback in (("fill", (0, 0, 0, 60)), ("border", border.getRgb()), ("text", text.getRgb()))}
    if borderless:
        key["border"].setAlpha(0)
    shadow = project_quick_context_menu_shadow(shadow_values)
    # The sketch's ground and cards: the theme's own two surfaces, opaque, the ground the darker one.
    ground, face = role("widget.gradient.start", tuple(menu.menu_surface)), QColor(background)
    ground = ground.darker(150 if text.lightnessF() > 0.5 else 106)
    ground.setAlpha(255)
    face.setAlpha(255)
    return {
        "background": background, "border": border, "borderWidth": float(drawn_card_border_width_px(widgets)),
        "cornerRadius": float(corners["corner_radius"]), "cornerRadii": [float(value) for value in corners["corner_radii"]],
        "material": material, "opacityAdjust": float(adjust), "guard": bool(theme.value("card.guard")),
        "borderMode": theme_surface_mode(resolve_border_surface_mode(widgets), "card.border.material"),
        "borderOpacityAdjust": float(drawn_opacity_adjust(widgets, "border_surface")),
        "text": text, "surfaceText": surface_text_color(), "keyFill": key["fill"], "keyBorder": key["border"],
        "keyText": key["text"], "accent": role("widget.accent", border.getRgb()[:3] + (255,)),
        "warning": _warning_on(background),
        "sketchGround": ground, "sketchCard": face,
        "shadowEnabled": bool(shadow.enabled), "shadowColor": QColor(*shadow.color), "shadowBlur": float(shadow.blur),
        "shadowOffsetX": float(shadow.offset_x), "shadowOffsetY": float(shadow.offset_y),
        "shadowExtend": [float(shadow.extend_left), float(shadow.extend_top), float(shadow.extend_right),
                         float(shadow.extend_bottom)],
    }


# The sketch ------------------------------------------------------------------------------------------------------------

_CLOCKS = ("clock", "clock2", "clock3")
# How a card without a header of its own is told apart, and what a headed card holds.
_DRAWINGS = {"spotify_visualizer": "bars", "weather": "weather", "media": "player"}


def _entry_rect(entry: object) -> tuple[float, float, float, float] | None:
    rect = entry.get("rect") if isinstance(entry, Mapping) else None
    try:
        x, y, width, height = (float(rect[name]) for name in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    return (x, y, width, height) if width > 0.0 and height > 0.0 else None


def _visualizer_place(stored: Mapping[str, Any], display: str, mode: str) -> tuple[float, float, float, float] | None:
    """Where the app draws the Visualizer on ``display``. A framed one takes its height from its width and its world's
    shape (``resolve_visualizer_presentation``), not from the saved rectangle; a freeform stage is the rectangle."""
    from core.settings.visualizer_mode_registry import get_visualizer_geometry_kind
    from rendering.custom_layout_session import normalize_viewport_extent
    from widgets.spotify_visualizer.render_state import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    from .custom_layout_hydration import resolve_visualizer_custom_entry_for_aliases

    entry = resolve_visualizer_custom_entry_for_aliases(stored, (display,), mode)
    if entry is None:
        return None
    x, y, width, height = entry.rect.x, entry.rect.y, entry.rect.width, entry.rect.height
    if get_visualizer_geometry_kind(mode) != "freeform_3d":
        try:
            pixels = normalize_viewport_extent([entry.size_payload[name] for name in ("width", "height")])
            world = normalize_viewport_extent(entry.size_payload.get("viewport_extent")) \
                or CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE
        except (KeyError, TypeError, ValueError):
            return x, y, width, height          # no size in pixels to take a shape from
        height = min(1.0, height * (pixels[0] / pixels[1]) * (world[1] / world[0]))
    return x, max(0.0, min(y, 1.0 - height)), width, height


def sketch_layout(payload: Mapping[str, Any], widgets: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """The cards a stored slot shows, in miniature, on the display that shows the most of them: each one's place as
    fractions of that display, the title and logo of its header with the ``widgets`` settings of now, and what is drawn
    in it. Only cards with a saved rectangle: where the ordinary layout puts the others follows from their live sizes
    (``rendering/widget_stacking.py``), and a guess names the wrong corner."""
    from core.settings.layout_slots import layout_slot_cards
    from core.settings.widget_family_catalog import get_widget_member_label, given_widget_names
    from rendering.custom_layout_contract import normalize_screen_signature
    from rendering.widget_descriptors import is_custom_position_selected_for_widget

    from .custom_layout_hydration import clock_geometry_variant, geometry_variant_for_presentation
    from .widgets.clock import ClockPresentationConfig
    from .widgets.logos import widget_logo
    from .widgets.theme_projection import resolve_rgba_role

    layout = payload.get("custom_layout")
    bindings = payload.get("monitor_bindings")
    bindings = bindings if isinstance(bindings, Mapping) else {}
    displays = layout.get("displays") if isinstance(layout, Mapping) else None
    displays = displays if isinstance(displays, Mapping) else {}
    shown = layout_slot_cards(payload)
    sections = payload.get("widgets") or {}          # also the cards that are off: a second clock has the first one's face
    stored = {**sections, "custom_layout": layout}   # as the app reads them

    def bound_to(widget: str, section: Mapping[str, Any], display: str) -> bool:
        if str(section.get("monitor", "ALL")).strip().upper() == "ALL":
            return True
        binding = bindings.get(widget)
        screen = binding.get("screen") if isinstance(binding, Mapping) else None
        return not screen or normalize_screen_signature(str(screen)) == normalize_screen_signature(display)

    def variant(widget: str, display: str) -> str:
        if widget in _CLOCKS:
            return clock_geometry_variant(sections, widget, display)
        return geometry_variant_for_presentation(widget, None, sections)

    def place(widget: str, face: str, entries: object, display: str) -> tuple[float, float, float, float] | None:
        if widget == "spotify_visualizer":
            return _visualizer_place(stored, display, str(sections.get(widget, {}).get("mode") or "spectrum"))
        return _entry_rect(entries.get(face)) if isinstance(entries, Mapping) else None

    def dated(widget: str) -> bool:
        """A clock's day, date or timezone below its face, which takes that much room from it."""
        if widget not in _CLOCKS:
            return False
        config = ClockPresentationConfig.from_widgets_mapping(widget, sections, display_signature=None)
        return bool(config.show_day_of_week or config.show_date or config.show_timezone)

    best: list[tuple[str, Mapping[str, Any], str, tuple[float, float, float, float]]] = []
    for display, cards in displays.items():
        placed = []
        for widget, section in shown:
            entries = cards.get(widget) if isinstance(cards, Mapping) else None
            face = variant(widget, str(display))
            rect = place(widget, face, entries, str(display)) if entries \
                and is_custom_position_selected_for_widget(widget, sections) \
                and bound_to(widget, section, str(display)) else None
            if rect is not None:
                placed.append((widget, section, face, rect))
        if len(placed) > len(best):
            best = placed
    best.sort(key=lambda card: -card[3][2] * card[3][3])      # where two cards overlap, the smaller stays in sight
    names = given_widget_names(widgets)
    ink = resolve_rgba_role("header.text", local_roles=None, fallback=(255, 255, 255, 255))
    return tuple({
        "name": names.get(widget) or get_widget_member_label(widget), "logo": widget_logo(widget, widgets, ink),
        "drawing": face if widget in _CLOCKS else _DRAWINGS.get(widget, "lines"), "dated": dated(widget),
        # A 3D visual that stands free has no card either.
        "bare": section.get("show_background") is False or face.startswith("3d:"),
        "x": rect[0], "y": rect[1], "width": rect[2], "height": rect[3],
    } for widget, section, face, rect in best)


__all__ = ["GRACE_MS", "LOAD", "NOTE", "REPLACE", "LayoutSlotCard", "LayoutSlotPreviewModel", "picture_width_px",
           "resolve_layout_slot_look", "sketch_layout"]
