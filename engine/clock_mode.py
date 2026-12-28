"""What a double click on a Clock leaves behind: the face it shows on this display, and in Custom that face's own place.

``display_mode`` stays what the user set for the clock everywhere; the click stores this display's own word beside it,
and in Custom the rectangle and font size the new face was given, under that face. Only these two values are written."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

from core.logging.logger import get_logger

logger = get_logger(__name__)
_CLOCKS = ("clock", "clock2", "clock3")


def with_clock_mode(modes: Mapping[str, Any], display_identity: str, mode: str) -> dict[str, Any] | None:
    """A Clock's stored faces by display (``display_mode_overrides``) with ``mode`` on this one, under its present name
    alone; None when that is what they say. The other displays' stay, so one can show analogue beside digital."""
    from rendering.custom_layout_contract import normalize_screen_signature, saved_screen_signature_aliases

    identity = normalize_screen_signature(display_identity)
    older = [name for name in saved_screen_signature_aliases((identity,), modes) if name != identity and name in modes]
    if modes.get(identity) == mode and not older:
        return None
    return {**{name: value for name, value in modes.items() if name not in older}, identity: mode}


def store_clock_mode(manager: Any, widget_id: str, display_identity: str, mode: str,
                     geometry: Any | None = None, size_payload: Mapping[str, object] | None = None) -> None:
    from rendering.custom_layout_contract import CUSTOM_LAYOUT_SETTINGS_KEY
    from rendering.quick.widgets.clock import normalize_clock_display_mode
    from rendering.widget_descriptors import is_custom_position_selected_for_widget

    settings = manager.settings_manager
    if manager._retired or settings is None or widget_id not in _CLOCKS or not display_identity:
        return
    mode = normalize_clock_display_mode(mode)
    widgets = settings.get("widgets", {})
    section = widgets.get(widget_id, {})
    changed: dict[str, Any] = {}
    modes = with_clock_mode(section.get("display_mode_overrides", {}), display_identity, mode)
    if modes is not None:
        changed[f"{widget_id}.display_mode_overrides"] = modes
        section = {**section, "display_mode_overrides": modes}
    # An open Edit owns the working places. Its overlay takes the double clicks; should one come through, nothing goes
    # past its Save and Cancel.
    if (geometry is not None and is_custom_position_selected_for_widget(widget_id, widgets)
            and not manager._quick_custom_layout_owner.is_active):
        layout = _with_place(widgets, widget_id, display_identity, mode, geometry, size_payload or {})
        if layout is not None:
            changed[CUSTOM_LAYOUT_SETTINGS_KEY] = layout
    if not changed:
        return
    with settings.change_set():
        for key, value in changed.items():
            settings.set(f"widgets.{key}", value, emit_change=False)
    settings.save()
    # What this generation goes by, so that nothing it does later brings the older face back.
    shown = {**manager._widgets_config_snapshot, widget_id: section}
    if CUSTOM_LAYOUT_SETTINGS_KEY in changed:
        shown[CUSTOM_LAYOUT_SETTINGS_KEY] = changed[CUSTOM_LAYOUT_SETTINGS_KEY]
    manager._widgets_config_snapshot = shown
    logger.info("[CLOCK] %s shows %s on %s%s", widget_id, mode, display_identity,
                ", with its own place" if CUSTOM_LAYOUT_SETTINGS_KEY in changed else "")


def _with_place(widgets: Mapping[str, Any], widget_id: str, display_identity: str, mode: str, geometry: Any,
                size_payload: Mapping[str, object]) -> dict[str, Any] | None:
    """The stored Custom layout with this face's place in it; None when its display is not there any more."""
    from rendering.custom_layout_contract import (
        CustomLayoutEntry,
        canonicalize_screen_layout_bucket,
        clamp_local_rect_to_bounds,
        get_screen_signature,
        load_custom_layout_map,
        normalize_local_rect,
        set_screen_layout_entry,
    )

    screen = next((each for each in QGuiApplication.screens() if get_screen_signature(each) == display_identity), None)
    if screen is None:
        logger.warning("[CLOCK] %s has no place stored for %s: display %s is gone", widget_id, mode, display_identity)
        return None
    size = screen.geometry().size()
    place = clamp_local_rect_to_bounds(
        QRect(round(geometry.x), round(geometry.y), max(1, round(geometry.width)), max(1, round(geometry.height))), size)
    layout = load_custom_layout_map(widgets)
    set_screen_layout_entry(
        layout, canonicalize_screen_layout_bucket(layout, screen) or display_identity, widget_id,
        CustomLayoutEntry(widget_id=widget_id, geometry_variant=mode, rect=normalize_local_rect(place, size),
                          size_payload=dict(size_payload), resize_mode="clock_font"))
    return layout


__all__ = ["store_clock_mode", "with_clock_mode"]
