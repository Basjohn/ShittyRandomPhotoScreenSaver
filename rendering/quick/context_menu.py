"""Retained Quick context-menu state and semantic action admission."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor

from core.settings.context_menu_rows import CONTEXT_MENU_SECTIONS
from core.settings.shadow_direction import (
    resolve_directional_extensions,
    resolve_signed_offset,
)
from rendering.quick.menu_icons import menu_icon_payload
from rendering.quick.shadow_snapshot import QuickShadowSnapshot
from ui.settings_surface_composition import readable_disabled_ink
from ui.settings_theme_spec import Rgba
from ui.widget_theme_active import get_active_widget_theme
from ui.widget_visual_roles import resolve_widget_visual_color


_CONTEXT_MENU_SHADOW_BASE = (4.0, 4.0)


def _bounded_float(value: object, default: float, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = float(default)
    return max(low, min(high, parsed))


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    return default if value is None else bool(value)


def _shadow_rgba(value: object) -> tuple[int, int, int, int]:
    if isinstance(value, QColor):
        color = QColor(value)
    elif isinstance(value, (tuple, list)) and len(value) in {3, 4}:
        channels = list(value)
        if len(channels) == 3:
            channels.append(255)
        try:
            color = QColor(*(max(0, min(255, int(v))) for v in channels))
        except (TypeError, ValueError):
            color = QColor(0, 0, 0, 255)
    else:
        color = QColor(str(value)) if value is not None else QColor()
    if not color.isValid():
        color = QColor(0, 0, 0, 255)
    return color.red(), color.green(), color.blue(), color.alpha()


@dataclass(frozen=True, slots=True)
class QuickContextMenuShadowStyle:
    """Generation-scoped projection of the canonical widget shadow controls."""

    enabled: bool
    color: tuple[int, int, int, int]
    blur: float
    offset_x: float
    offset_y: float
    extend_left: float
    extend_top: float
    extend_right: float
    extend_bottom: float


def project_quick_context_menu_shadow(
    shadow_values: Mapping[str, object],
) -> QuickContextMenuShadowStyle:
    """Project global Card shadow semantics onto the retained context menu.

    The context menu is a runtime overlay, so it follows the same Card shadow
    direction/opacity/blur/Extra Offset contract as widgets. Direction and Extra
    Offset are asymmetric geometry; Qt's effect offset stays zero so the opposite
    edge never loses coverage.
    """

    shadow = QuickShadowSnapshot.from_mapping(shadow_values)
    rgba = list(shadow.color)
    rgba[3] = max(
        0, min(255, int(round(rgba[3] * shadow.frame_opacity)))
    )
    offset_x, offset_y = resolve_signed_offset(
        shadow.direction, *_CONTEXT_MENU_SHADOW_BASE
    )
    left, top, right, bottom = resolve_directional_extensions(
        shadow.direction, shadow.frame_extra_offset
    )
    return QuickContextMenuShadowStyle(
        enabled=shadow.enabled,
        color=tuple(rgba),
        blur=shadow.blur_radius,
        offset_x=float(offset_x),
        offset_y=float(offset_y),
        extend_left=float(left),
        extend_top=float(top),
        extend_right=float(right),
        extend_bottom=float(bottom),
    )


@dataclass(frozen=True, slots=True)
class QuickContextMenuPaletteStyle:
    """Generation-scoped semantic palette for the retained Context Menu."""

    menu_surface: tuple[int, int, int, int]
    menu_border: tuple[int, int, int, int]
    menu_text: tuple[int, int, int, int]
    menu_selected_surface: tuple[int, int, int, int]
    menu_separator: tuple[int, int, int, int]
    menu_indicator_border: tuple[int, int, int, int]
    menu_indicator_fill: tuple[int, int, int, int]
    # No arrow colour: the submenu arrow takes the label's ink (menu_text); the theme's
    # former ``context.menu.arrow`` role (1.7-3.6:1 on light themes) is retired.
    submenu_surface: tuple[int, int, int, int]
    submenu_border: tuple[int, int, int, int]
    submenu_text: tuple[int, int, int, int]
    submenu_selected_surface: tuple[int, int, int, int]
    submenu_checked_text: tuple[int, int, int, int]
    submenu_indicator_border: tuple[int, int, int, int]
    submenu_indicator_fill: tuple[int, int, int, int]
    # What a row that cannot be used keeps of its ink. (A chosen row has no surface of its own: beside the pointer's bar
    # it read as a second pointer. The theme's ``context.submenu.checked_surface`` draws nothing.)
    menu_disabled_opacity: float
    submenu_disabled_opacity: float


#: What a disabled row keeps of its ink, where that reads (``readable_disabled_ink``); more where it does not.
_DISABLED_SHARE = 0.45


def _disabled_opacity(ink: tuple[int, int, int, int], surface: tuple[int, int, int, int]) -> float:
    faint = readable_disabled_ink(Rgba(*ink[:3], round(ink[3] * _DISABLED_SHARE)), Rgba(*surface))
    return min(1.0, faint.a / ink[3]) if ink[3] else 1.0


def project_quick_context_menu_palette() -> QuickContextMenuPaletteStyle:
    """Resolve the active Widget Theme once for one display generation.

    The Context Menu has no per-family override layer, so its palette consumes the
    active Widget Theme directly. Default Dark materializes the physically accepted
    current menu pixels, while sparse schema-v2 detail roles inherit through the
    shared semantic role graph. No Settings or catalogue read occurs here.
    """

    theme = get_active_widget_theme()

    def resolved(role: str, fallback: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        return resolve_widget_visual_color(
            theme,
            role,
            fallback=Rgba(*fallback),
        ).color.as_tuple()

    menu_surface, menu_text = resolved("context.menu.surface", (27, 29, 36, 242)), resolved("context.menu.text", (246, 248, 255, 255))
    submenu_surface = resolved("context.submenu.surface", (27, 29, 36, 242))
    submenu_text = resolved("context.submenu.text", (246, 248, 255, 255))
    return QuickContextMenuPaletteStyle(
        menu_surface=menu_surface,
        menu_border=resolved("context.menu.border", (216, 243, 255, 255)),
        menu_text=menu_text,
        menu_selected_surface=resolved(
            "context.menu.selected_surface", (119, 185, 232, 79)
        ),
        menu_separator=resolved("context.menu.separator", (89, 119, 138, 255)),
        menu_indicator_border=resolved(
            "context.menu.indicator.border", (185, 234, 255, 255)
        ),
        menu_indicator_fill=resolved(
            "context.menu.indicator.fill", (130, 205, 255, 255)
        ),
        submenu_surface=submenu_surface,
        submenu_border=resolved("context.submenu.border", (216, 243, 255, 255)),
        submenu_text=submenu_text,
        submenu_selected_surface=resolved(
            "context.submenu.selected_surface", (119, 185, 232, 79)
        ),
        submenu_checked_text=resolved(
            "context.submenu.checked_text", (185, 234, 255, 255)
        ),
        submenu_indicator_border=resolved(
            "context.submenu.indicator.border", (185, 234, 255, 255)
        ),
        submenu_indicator_fill=resolved(
            "context.submenu.indicator.fill", (130, 205, 255, 255)
        ),
        menu_disabled_opacity=_disabled_opacity(menu_text, menu_surface),
        submenu_disabled_opacity=_disabled_opacity(submenu_text, submenu_surface),
    )


@dataclass(frozen=True, slots=True)
class QuickContextMenuEntry:
    """One immutable menu row or submenu descriptor. ``glyph`` names the icon drawn in a box of its own before the label
    (``rendering/quick/menu_icons.py``); a character typed into the label would push it about. ``needs_card``: it shows
    only over a card, and the row's label is the model's ``cardLabel``."""

    action_id: str
    label: str
    payload: str = ""
    kind: str = "action"
    enabled: bool = True
    checked: bool = False
    glyph: str = ""
    children: tuple["QuickContextMenuEntry", ...] = ()
    needs_card: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "actionId": self.action_id,
            "label": self.label,
            "icon": menu_icon_payload(self.glyph),
            "payload": self.payload,
            "kind": self.kind,
            "enabled": self.enabled,
            "checked": self.checked,
            "children": [child.as_dict() for child in self.children],
            "needsCard": self.needs_card,
        }


def build_quick_context_menu_entries(
    *,
    transition_names: Iterable[str],
    current_transition: str,
    random_enabled: bool,
    random_selectable: bool,
    visualizer_modes: Iterable[tuple[str, str]],
    current_visualizer: str,
    visualizer_available: bool,
    dimming_enabled: bool,
    interaction_mode_enabled: bool,
    interaction_mode_locked: bool,
    edit_mode_active: bool,
    layout_actions_available: bool = True,
    settings_available: bool = True,
    layout_reset_available: bool = True,
    preset_entries: tuple[QuickContextMenuEntry, ...] = (),
    layout_slot_entries: tuple[QuickContextMenuEntry, ...] = (),
    pause_available: bool = True,
    pause_resumes: bool = False,
    hidden_rows: Collection[str] = (),
    card_row: bool = False,
) -> tuple[QuickContextMenuEntry, ...]:
    """The one composition of the menu: the saver's displays and the preview in Settings both call it.

    The rows and their order are ``CONTEXT_MENU_SECTIONS``; ``hidden_rows`` are the ids the user turned off. A row with
    nothing to show (no Visualizer, no preset to pick, no saved slot) is left out like a hidden one, and a separator
    stands only between two sections that both show something. ``preset_entries`` are Select Preset's rows
    (``QuickPresetMenuRows``), ``layout_slot_entries`` Select Layout Slot's (``QuickLayoutSlotMenuRows``).
    ``pause_resumes``: the Pause row ends a pause (a user or AUTO-PAUSE one) instead of starting it.
    ``card_row``: a pointer can be over a card (a display outside Edit, never a preview): the row of that card's settings
    is there, and the model shows it over a card alone (``QuickContextMenuModel.set_card``)."""

    transitions = (
        QuickContextMenuEntry(
            "transition",
            "Random",
            payload="Random",
            kind="choice",
            enabled=bool(random_selectable),
            checked=bool(random_enabled),
        ),
        *(
            QuickContextMenuEntry(
                "transition",
                str(name),
                payload=str(name),
                kind="choice",
                checked=(not random_enabled and str(name) == current_transition),
            )
            for name in transition_names
        ),
    )
    visualizers = tuple(
        QuickContextMenuEntry(
            "visualizer",
            str(label),
            payload=str(mode_id),
            kind="choice",
            checked=str(mode_id) == current_visualizer,
        )
        for mode_id, label in visualizer_modes
    )
    layout_entries = ()
    if layout_actions_available:
        layout_entries = (
            (
                QuickContextMenuEntry("save_layout", "Save Widget Layout", glyph="check"),
                QuickContextMenuEntry("cancel_layout", "Cancel Widget Layout", glyph="undo"),
                *((QuickContextMenuEntry("reset_layout", "Reset To Saved Layout", glyph="revert"),)
                  if layout_reset_available else ()),
            )
            if edit_mode_active
            else (QuickContextMenuEntry("edit_layout", "Edit Widget Layout", glyph="move"),)
        )
    # Image actions share one submenu; its rows route through the same
    # requestAction -> admitted action path (and click-through guard) as any row.
    images = (
        QuickContextMenuEntry("previous", "Previous Image", glyph="previous"),
        QuickContextMenuEntry("next", "Next Image", glyph="next"),
        # Always offered: checking the image's source per open would add work.
        QuickContextMenuEntry("save_image", "Save Image", glyph="save"),
        QuickContextMenuEntry("ban_image", "Ban Image", glyph="ban"),
        QuickContextMenuEntry("clear_image_bans", "Clear Image Bans", glyph="revert"),
    )
    def submenu(glyph: str, label: str, children: tuple[QuickContextMenuEntry, ...]) -> tuple[QuickContextMenuEntry, ...]:
        return (QuickContextMenuEntry("", label, glyph=glyph, kind="submenu", children=children),) if children else ()

    runs = bool(visualizer_available and visualizers)
    rows: dict[str, tuple[QuickContextMenuEntry, ...]] = {
        "images": submenu("images", "Images", images),
        "transition": submenu("change", "Change Transition", transitions),
        "visualizer": submenu("change", "Change Visualizer", visualizers if runs else ()),
        "preset": submenu("change", "Select Preset", tuple(preset_entries) if runs else ()),
        "layout_slot": submenu("change", "Select Layout Slot", tuple(layout_slot_entries)),
        "card_settings": ((QuickContextMenuEntry(CARD_SETTINGS_ACTION, "", glyph="settings", needs_card=True),)
                          if card_row else ()),
        "settings": (QuickContextMenuEntry("settings", "Settings", glyph="settings", enabled=bool(settings_available)),),
        "layout": layout_entries,
        "pause": (QuickContextMenuEntry(
            PAUSE_ACTION, "Resume" if pause_resumes else "Pause", glyph="resume" if pause_resumes else "pause",
            enabled=bool(pause_available)),),
        "dimming": (QuickContextMenuEntry(
            "toggle_dimming", "Background Dimming", glyph="dimming", kind="toggle", checked=bool(dimming_enabled)),),
        "interaction": (QuickContextMenuEntry(
            "toggle_interaction", "Interaction Mode", glyph="pointer", kind="toggle", enabled=not interaction_mode_locked,
            checked=True if interaction_mode_locked else bool(interaction_mode_enabled)),),
        "exit": (QuickContextMenuEntry("exit", "Exit Screensaver", glyph="close"),),
    }
    entries: list[QuickContextMenuEntry] = []
    for section in CONTEXT_MENU_SECTIONS:
        shown = [entry for row in section if row.row_id not in hidden_rows for entry in rows[row.row_id]]
        if shown and entries:
            of_card = any(all(entry.needs_card for entry in side) for side in (shown, entries))
            entries.append(QuickContextMenuEntry("", "", kind="separator", needs_card=of_card))
        entries.extend(shown)
    return tuple(entries)


#: The Pause row's action: the Pause glyph's and P's toggle (``DisplayManager._toggle_user_pause``).
PAUSE_ACTION = "toggle_pause"
#: The card's own Settings row: the model hands on the id of the card it was opened over.
CARD_SETTINGS_ACTION = "card_settings"
#: Select Layout Slot's action: its payload is the slot's id.
SELECT_LAYOUT_SLOT_ACTION = "layout_slot"
#: Select Preset's action: its payload is ``"<mode>:<index>"``, so a pick made after the mode changed is refused.
SELECT_PRESET_ACTION = "visualizer_preset"


def parse_preset_menu_payload(payload: str) -> tuple[str, int] | None:
    """The mode and preset index a Select Preset row names, or None for a malformed payload."""
    mode, separator, index = str(payload or "").rpartition(":")
    if not separator or not mode or not index.isdigit():
        return None
    return mode, int(index)


class QuickPresetMenuRows:
    """Select Preset's rows for the running mode, in Settings' order (the curated presets, then Custom), the active one
    checked and the ones this run cannot draw disabled (``visualizer_drawable``).

    Built from the preset owner's cached catalogue and rebuilt only when that catalogue (``catalogue_token``: a reload
    replaces a mode's list), the mode, the active preset or what this run draws with changes (``quick_backend_abilities``:
    a Vulkan device's abilities are learned at its first hosted window, after a menu may have been built): a menu
    opened with nothing changed builds nothing.
    The catalogue changes often, so nothing here names or counts presets. A mode without a preset to pick (no authored
    preset, or Custom alone) has no rows."""

    __slots__ = ("_key", "_rows")

    def __init__(self) -> None:
        self._key: tuple[str, tuple, int, frozenset[str]] | None = None
        self._rows: tuple[QuickContextMenuEntry, ...] = ()

    def _current(self, mode: str, active_index: int) -> bool:
        from core.settings.visualizer_presets import catalogue_token
        from rendering.quick.bootstrap import quick_backend_abilities

        key = self._key
        return (key is not None and key[0] == mode and key[2] == active_index and key[3] == quick_backend_abilities()
                and all(a is b for a, b in zip(key[1], catalogue_token(), strict=True)))

    def rows(self, mode: str, active_index: int) -> tuple[QuickContextMenuEntry, ...]:
        mode, active_index = str(mode), int(active_index)
        if self._current(mode, active_index):
            return self._rows
        from core.settings.visualizer_drawable import preset_unmet_reason
        from core.settings.visualizer_presets import NoAuthoredPresets, catalogue_token, get_presets
        from rendering.quick.bootstrap import quick_backend_abilities

        abilities = quick_backend_abilities()

        try:
            presets = get_presets(mode)
        except (NoAuthoredPresets, KeyError):
            presets = ()
        self._rows = tuple(
            QuickContextMenuEntry(
                SELECT_PRESET_ACTION,
                str(preset.name),
                payload=f"{mode}:{index}",
                kind="choice",
                enabled=not preset_unmet_reason(mode, index),
                checked=index == active_index,
            )
            for index, preset in enumerate(presets)
        ) if len(presets) > 1 else ()
        # After the read: a first read replaces the seed list.
        self._key = (mode, catalogue_token(), active_index, abilities)
        return self._rows


class QuickLayoutSlotMenuRows:
    """Select Layout Slot's rows: every slot that holds a layout, in the number keys' order, each with the widgets it
    shows. Built again only when the stored slots are another object (the store keeps a value's identity while nothing
    in it changes), a card's given name changed or loading is refused (``enabled``, Fullscreen Edit). No slot is marked
    as the current one: nothing records which was loaded, and the layout may have been edited since."""

    __slots__ = ("_key", "_rows")

    def __init__(self) -> None:
        self._key: tuple[object, bool, Mapping[str, str]] | None = None
        self._rows: tuple[QuickContextMenuEntry, ...] = ()

    def rows(self, stored_slots: object, *, names: Mapping[str, str] | None = None,
             enabled: bool = True) -> tuple[QuickContextMenuEntry, ...]:
        key, names = self._key, names or {}
        if key is None or key[0] is not stored_slots or key[1:] != (bool(enabled), names):
            from core.settings.layout_slots import describe_layout_slots

            self._rows = tuple(
                QuickContextMenuEntry(SELECT_LAYOUT_SLOT_ACTION, f"{slot.slot_id}  ·  {slot.summary(widgets=2)}",
                                      payload=slot.slot_id, enabled=bool(enabled))
                for slot in describe_layout_slots(stored_slots, names))
            self._key = (stored_slots, bool(enabled), names)
        return self._rows


class QuickContextMenuModel(QObject):
    """Own one display generation's retained menu state and action admission."""

    stateChanged = Signal()
    entriesChanged = Signal()
    anchorChanged = Signal()
    cardChanged = Signal()
    visibilityChanged = Signal(bool)

    def __init__(
        self,
        *,
        screen_index: int,
        runtime_generation: int | None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._screen_index = int(screen_index)
        self._runtime_generation = (
            None if runtime_generation is None else int(runtime_generation)
        )
        self._entries: tuple[QuickContextMenuEntry, ...] = ()
        self._entries_payload: list[dict[str, Any]] = []
        # Whether QML has been told about the current entries. A hidden menu's rows are rebuilt when it next opens,
        # not when its entries change (see ``replace_entries``).
        self._entries_published = True
        self._visible = False
        self._anchor_x = 0.0
        self._anchor_y = 0.0
        self._card_id = self._card_label = ""
        self._admission_open = True
        self._action_handler: Callable[[str, str], bool] | None = None

    @Property("QVariantList", notify=entriesChanged)
    def entries(self) -> list[dict[str, Any]]:
        return list(self._entries_payload)

    @Property("QVariant", constant=True)
    def submenuArrowIcon(self) -> dict[str, object] | None:
        return menu_icon_payload("submenu")

    @Property(bool, notify=visibilityChanged)
    def menuVisible(self) -> bool:
        return self._visible

    @Property(float, notify=anchorChanged)
    def anchorX(self) -> float:
        return self._anchor_x

    @Property(float, notify=anchorChanged)
    def anchorY(self) -> float:
        return self._anchor_y

    @Property(str, notify=cardChanged)
    def cardLabel(self) -> str:
        """What the card's own Settings row says; empty away from every card, and the row is not there."""
        return self._card_label

    @property
    def card_id(self) -> str:
        return self._card_id

    def set_card(self, card_id: str, label: str) -> bool:
        """The card the menu stands over, or two empty strings. A value of its own and not part of the entries: other
        entries make QML build every row and submenu row anew at the open (16 ms against 0.6, measured 27 Dec)."""
        card = (str(card_id), str(label)) if card_id and label else ("", "")
        if card == (self._card_id, self._card_label):
            return False
        self._card_id, self._card_label = card
        self.cardChanged.emit()
        if self._visible and not self._shows_anything():
            self.dismiss()
        return True

    def _shows_anything(self) -> bool:
        return any(self._card_id or not entry.needs_card for entry in self._entries)

    @property
    def screen_index(self) -> int:
        return self._screen_index

    @property
    def runtime_generation(self) -> int | None:
        return self._runtime_generation

    def replace_entries(self, entries: Iterable[QuickContextMenuEntry]) -> bool:
        normalized = tuple(entries)
        if not all(isinstance(entry, QuickContextMenuEntry) for entry in normalized):
            raise TypeError("Quick context menu entries must be QuickContextMenuEntry")
        if normalized == self._entries:
            return False
        self._entries = normalized
        self._entries_payload = [entry.as_dict() for entry in normalized]
        # ``entriesChanged`` makes the QML Repeater rebuild every row and submenu row. While the menu is hidden that
        # waits for ``open_at``: each Visualizer mode change used to rebuild every display's menu at once, 50-85 ms of
        # GUI block per switch (audit G3a part 3), for menus nobody had open.
        self._entries_published = False
        if self._visible:
            self._publish_entries()
            if not self._shows_anything():      # every row was turned off under an open menu
                self.dismiss()
        self.stateChanged.emit()
        return True

    def _publish_entries(self) -> None:
        if self._entries_published:
            return
        self._entries_published = True
        self.entriesChanged.emit()

    def set_action_handler(
        self,
        handler: Callable[[str, str], bool] | None,
    ) -> None:
        self._action_handler = handler

    def open_at(self, x: float, y: float) -> bool:
        if not self._admission_open or not self._shows_anything():
            return False
        # The rows are current before the menu shows (a no-op when nothing changed since the last open).
        self._publish_entries()
        next_x = float(x)
        next_y = float(y)
        anchor_changed = next_x != self._anchor_x or next_y != self._anchor_y
        self._anchor_x = next_x
        self._anchor_y = next_y
        visibility_changed = not self._visible
        if visibility_changed:
            self._visible = True
            self.visibilityChanged.emit(True)
        if anchor_changed:
            self.anchorChanged.emit()
        if visibility_changed or anchor_changed:
            self.stateChanged.emit()
        return True

    @Slot(result=bool)
    def dismiss(self) -> bool:
        if not self._visible:
            return False
        self._visible = False
        self.stateChanged.emit()
        self.visibilityChanged.emit(False)
        return True

    @Slot(str, str, bool, result=bool)
    def requestAction(self, action_id: str, payload: str, checked: bool) -> bool:
        normalized_action = str(action_id or "")
        normalized_payload = str(payload or "")
        entry = self._find_admitted_entry(normalized_action, normalized_payload)
        if entry is None:
            return False
        if entry.kind == "toggle":
            normalized_payload = "true" if bool(checked) else "false"
        elif entry.needs_card:
            normalized_payload = self._card_id
        handler = self._action_handler
        accepted = bool(
            handler is not None and handler(normalized_action, normalized_payload)
        )
        if accepted:
            self.dismiss()
        return accepted

    def close(self) -> bool:
        if not self._admission_open:
            return False
        self.dismiss()
        self._admission_open = False
        had_entries = bool(self._entries_payload)
        self._entries = ()
        self._entries_payload = []
        self._entries_published = True
        self._action_handler = None
        if had_entries:
            self.entriesChanged.emit()
        self.stateChanged.emit()
        return True

    def describe(self) -> dict[str, object]:
        return {
            "screen_index": self._screen_index,
            "runtime_generation": self._runtime_generation,
            "admission_open": self._admission_open,
            "visible": self._visible,
            "anchor": [self._anchor_x, self._anchor_y],
            "entry_count": len(self._entries),
        }

    def _find_admitted_entry(
        self,
        action_id: str,
        payload: str,
    ) -> QuickContextMenuEntry | None:
        if not self._admission_open or not self._visible or not action_id:
            return None

        def walk(
            entries: tuple[QuickContextMenuEntry, ...],
        ) -> QuickContextMenuEntry | None:
            for entry in entries:
                if (
                    entry.action_id == action_id
                    and entry.payload == payload
                    and entry.enabled
                    and (self._card_id or not entry.needs_card)
                    and entry.kind not in {"separator", "submenu"}
                ):
                    return entry
                nested = walk(entry.children)
                if nested is not None:
                    return nested
            return None

        return walk(self._entries)


def enforce_single_visible_context_menu(
    models: Iterable["QuickContextMenuModel"],
    opened_model: "QuickContextMenuModel",
) -> list["QuickContextMenuModel"]:
    """Dismiss every retained menu model except the one that just opened.

    There is exactly one product context menu globally: opening one display's
    menu must retire any menu still visible on another display. This is a pure
    coordination helper over the per-generation menu models the cross-display
    owner already holds; it creates no new menu, window or surface. A model whose
    C++ object has already retired is skipped rather than raising. Returns the
    models that were actually dismissed by this call.
    """

    dismissed: list["QuickContextMenuModel"] = []
    for model in models:
        if model is opened_model:
            continue
        try:
            if model.dismiss():
                dismissed.append(model)
        except RuntimeError:
            # A concurrently retiring generation's model may already be gone;
            # single-menu enforcement must never fault on a dead sibling.
            continue
    return dismissed


__all__ = [
    "CARD_SETTINGS_ACTION",
    "QuickContextMenuEntry",
    "QuickContextMenuPaletteStyle",
    "QuickContextMenuShadowStyle",
    "QuickContextMenuModel",
    "QuickLayoutSlotMenuRows",
    "QuickPresetMenuRows",
    "PAUSE_ACTION",
    "SELECT_LAYOUT_SLOT_ACTION",
    "SELECT_PRESET_ACTION",
    "build_quick_context_menu_entries",
    "enforce_single_visible_context_menu",
    "project_quick_context_menu_palette",
    "project_quick_context_menu_shadow",
    "parse_preset_menu_payload",
]
