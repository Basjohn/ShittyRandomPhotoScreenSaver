"""What the saver's right-click menu is composed from, as far as the settings say it.

The running displays (``DisplayManager._refresh_quick_context_menu``) and the preview in Settings (Layout, Context Menu)
ask the same functions here and hand the answers to the one composition function
(``context_menu.build_quick_context_menu_entries``). The display manager adds what only a running saver knows (the
running mode, an open Edit, a pause); the preview takes the store's own answer for those. Each call reads the settings'
memory; nothing here writes.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.settings.context_menu_rows import (
    CONTEXT_MENU_ROW_IDS,
    CONTEXT_MENU_SECTIONS,
    HIDDEN_ROWS_KEY,
    ContextMenuRow,
    hidden_context_menu_rows,
)
from rendering.quick.context_menu import (
    QuickContextMenuEntry,
    QuickLayoutSlotMenuRows,
    QuickPresetMenuRows,
    build_quick_context_menu_entries,
)


def transition_menu_state(settings: Any) -> tuple[Mapping[str, Any], str, bool, bool]:
    """The stored transitions, the current one, whether Random is on, and whether Random can be picked."""
    from core.settings.capability_activation import get_effective_random_pool
    from core.settings.defaults import get_default_setting
    from core.settings.settings_manager import SettingsManager
    from rendering.transition_registry import canonicalize_transition_name, is_transition_available_for_hw

    defaults = get_default_setting("transitions")
    transitions = settings.get("transitions") if settings is not None else defaults
    if not isinstance(transitions, dict):
        transitions = dict(defaults) if isinstance(defaults, dict) else {}
    canonical_type = defaults.get("type")
    canonical_random = defaults.get("random_always")
    canonical_hw = get_default_setting("display.hw_accel", missing=None)
    if not isinstance(canonical_type, str) or not canonical_type:
        raise KeyError("canonical transition defaults missing type")
    if not isinstance(canonical_random, bool):
        raise KeyError("canonical transition defaults missing random_always")
    if not isinstance(canonical_hw, bool):
        raise KeyError("canonical display defaults missing hw_accel")
    current = canonicalize_transition_name(
        transitions.get("type", canonical_type), fallback=canonicalize_transition_name(canonical_type, fallback=""))
    random_enabled = SettingsManager.to_bool(transitions.get("random_always", canonical_random), canonical_random)
    hw_enabled = settings.get_bool("display.hw_accel") if settings is not None else canonical_hw
    random_selectable = any(is_transition_available_for_hw(name, hw_enabled)
                            for name in get_effective_random_pool(transitions))
    return transitions, current, random_enabled, random_selectable


def visualizer_menu_modes(mode_activation: Any) -> tuple[tuple[str, str], ...]:
    """The enabled modes this run can draw (V3): neither a disabled nor an undrawable mode is reachable by the menu."""
    from core.settings.visualizer_mode_registry import (
        get_visualizer_mode_descriptor,
        is_mode_available_on_backend,
        resolve_effective_enabled_modes,
    )

    return tuple((mode_id, get_visualizer_mode_descriptor(mode_id).display_name)
                 for mode_id in resolve_effective_enabled_modes(mode_activation) if is_mode_available_on_backend(mode_id))


def stored_menu_facts(settings: Any) -> dict[str, Any]:
    """The composition's arguments the settings alone answer (``None``: the product defaults)."""
    from core.product import current_product, effective_interaction_mode
    from core.settings.capability_activation import get_activated_transition_names
    from core.settings.default_contract import require_canonical_default
    from rendering.transition_registry import is_transition_available_on_backend

    def flag(key: str) -> bool:
        return settings.get_bool(key) if settings is not None else bool(require_canonical_default(key))

    transitions, current, random_enabled, random_selectable = transition_menu_state(settings)
    return {
        "transition_names": tuple(name for name in get_activated_transition_names(transitions)
                                  if is_transition_available_on_backend(name)),
        "current_transition": current,
        "random_enabled": random_enabled,
        "random_selectable": random_selectable,
        "dimming_enabled": flag("accessibility.dimming.enabled"),
        "interaction_mode_enabled": effective_interaction_mode(flag("input.interaction_mode")),
        "interaction_mode_locked": current_product().interaction_mode_forced,
        "hidden_rows": hidden_context_menu_rows(settings.get(HIDDEN_ROWS_KEY)) if settings is not None else frozenset(),
    }


def _stored_visualizer_facts(settings: Any, preset_rows: QuickPresetMenuRows) -> dict[str, Any]:
    """The Visualizer a start from this store would run, by the rules its admission asks
    (``VisualizerHostBinding.construct``)."""
    from core.settings.capability_activation import is_widget_family_effective
    from core.settings.visualizer_mode_registry import resolve_backend_mode
    from core.settings.visualizer_presets import get_active_preset_index

    widgets = settings.get("widgets")
    section = widgets.get("spotify_visualizer") if isinstance(widgets, Mapping) else None
    mode = None
    if (isinstance(section, Mapping) and is_widget_family_effective(widgets, "visualizers")
            and section.get("enabled") and section.get("visualizers_enabled")):
        mode = resolve_backend_mode(section.get("mode"), section.get("mode_activation"))
    if mode is None:
        return {"visualizer_modes": (), "current_visualizer": "", "visualizer_available": False}
    return {
        "visualizer_modes": visualizer_menu_modes(section.get("mode_activation")),
        "current_visualizer": mode,
        "visualizer_available": True,
        "preset_entries": preset_rows.rows(mode, get_active_preset_index(settings, mode)),
    }


class StoredContextMenu:
    """The menu a start from this store would open: running, nothing being edited, not paused (the Settings preview).
    ``read`` composes it; ``entries`` are its rows and ``absent`` the rows left on that have nothing to show. It stands
    over no card, so the card's own row is in neither."""

    entries: tuple[QuickContextMenuEntry, ...] = ()
    absent: tuple[ContextMenuRow, ...] = ()

    def __init__(self) -> None:
        self._preset_rows = QuickPresetMenuRows()
        self._slot_rows = QuickLayoutSlotMenuRows()

    def read(self, settings: Any) -> "StoredContextMenu":
        facts = {
            **stored_menu_facts(settings),
            **_stored_visualizer_facts(settings, self._preset_rows),
            "layout_slot_entries": self._slot_rows.rows(settings.get("widgets.layout_slots")),
            "edit_mode_active": False,
        }
        self.entries = build_quick_context_menu_entries(**facts)
        every = frozenset(CONTEXT_MENU_ROW_IDS)
        self.absent = tuple(
            row for section in CONTEXT_MENU_SECTIONS for row in section
            if row.row_id not in facts["hidden_rows"]
            and not build_quick_context_menu_entries(
                **{**facts, "card_row": True, "hidden_rows": every - {row.row_id}}))
        return self


__all__ = ["StoredContextMenu", "stored_menu_facts", "transition_menu_state", "visualizer_menu_modes"]
