"""Input-only: stored leaves of the ordinary widgets that nothing reads any more are dropped (28 Dec 2026), and the one
of them that says something, the Media bar's surface, is said by its present key first.

The Clock's ``shared_tick`` was read into the settings model and used by nothing; no card took these sizes (System Stats,
Achievement Pulse and Abandonment Issues say their own height, Friend Pulse counts its rows); ``metric_capacity`` could
only be 4. Clocks 2 and 3 stored a look of their own and were drawn with the first clock's; Weather's ``detail_icon_size``
stood at 16, no page, Edit or layout ever wrote another, and the card draws 30 at least. Reddit 2 has the first
one's look and provider, as its page says; no page ever offered it one of its own. All Feed cards refresh together, by
``feeds.refresh_minutes``; each had a number of its own once. Gmail's ``width`` and its share of the text took the place of ``min_width`` and
``sender_column_width``, which its page alone still looked at. Dropped where a profile is loaded
and a settings file is read, from the cards of now and from every stored
layout, so that no layout brings one back and the close of Settings never meets one.

Media's ``controls_surface_material`` stood in for ``global.media_controls_surface_mode`` while that was absent. A layout
never carried it, so a stored one only loses it.
"""
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from core.settings.surface_materials import INHERIT, NORMAL, card_surface_material
from core.settings.widget_family_catalog import get_widget_family_descriptor

_BAR_SURFACE_THEN, _BAR_SURFACE = "controls_surface_material", "media_controls_surface_mode"

#: Clocks 2 and 3 are drawn with the first clock's.
_FIRST_CLOCKS = frozenset({"color", "display_mode", "font_family", "font_size", "format", "show_numerals", "show_seconds",
                           "show_timezone"})

RETIRED_WIDGET_LEAVES: Mapping[str, frozenset[str]] = MappingProxyType({
    "clock": frozenset({"shared_tick"}),
    "clock2": _FIRST_CLOCKS,
    "clock3": _FIRST_CLOCKS,
    "abandonment_issues": frozenset({"preferred_width", "preferred_height"}),
    "achievement_pulse": frozenset({"preferred_width", "preferred_height"}),
    "friend_pulse": frozenset({"preferred_height"}),
    **dict.fromkeys(get_widget_family_descriptor("feeds").member_widget_ids, frozenset({"refresh_minutes"})),
    "gmail": frozenset({"min_width", "sender_column_width"}),
    "media": frozenset({_BAR_SURFACE_THEN}),
    "reddit2": frozenset({"bg_color", "bg_opacity", "border_color", "border_opacity", "color", "font_family", "font_size",
                          "provider", "show_background", "show_refresh_spiral", "show_separators"}),
    "system_stats": frozenset({"metric_capacity", "preferred_height"}),
    "weather": frozenset({"detail_icon_size"}),
})


def drop_retired_widget_leaves(widgets: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    """The ``widgets`` root (never changed itself) without them, and whether it held one."""
    kept = {**_without(widgets), **_bar_surface_moved(widgets)}
    stored = widgets.get("layout_slots")
    slots = stored.get("slots") if isinstance(stored, Mapping) else None
    if isinstance(slots, Mapping):
        cleaned = {slot_id: {**slot, "widgets": {**slot["widgets"], **changed}} for slot_id, slot in slots.items()
                   if isinstance(slot, Mapping) and isinstance(slot.get("widgets"), Mapping)
                   and (changed := _without(slot["widgets"]))}
        if cleaned:
            kept["layout_slots"] = {**stored, "slots": {**slots, **cleaned}}
    return {**widgets, **kept}, bool(kept)


def _bar_surface_moved(widgets: Mapping[str, Any]) -> dict[str, Any]:
    """The ``global`` section with the older choice of the Media bar's surface, where it was the one that counted."""
    media, shared = widgets.get("media"), widgets.get("global")
    shared = shared if isinstance(shared, Mapping) else {}
    if not isinstance(media, Mapping) or _BAR_SURFACE in shared:
        return {}
    stored = str(media.get(_BAR_SURFACE_THEN) or INHERIT).strip().lower()
    chosen = NORMAL if stored == "flat" else card_surface_material(stored)      # "flat": its name before Normal
    return {} if chosen == INHERIT else {"global": {**shared, _BAR_SURFACE: chosen}}


def _without(sections: Mapping[str, Any]) -> dict[str, Any]:
    """The sections that held a retired leaf, without it."""
    return {name: {key: value for key, value in section.items() if key not in retired}
            for name, retired in RETIRED_WIDGET_LEAVES.items()
            if isinstance(section := sections.get(name), Mapping) and not retired.isdisjoint(section)}


__all__ = ["RETIRED_WIDGET_LEAVES", "drop_retired_widget_leaves"]
