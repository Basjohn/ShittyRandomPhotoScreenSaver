"""Input-only: stored leaves of the ordinary widgets that nothing reads any more are dropped (28 Dec 2026).

The Clock's ``shared_tick`` was read into the settings model and used by nothing; no card took these sizes (System Stats,
Achievement Pulse and Abandonment Issues say their own height, Friend Pulse counts its rows); ``metric_capacity`` could
only be 4. Dropped where a profile is loaded and a settings file is read, from the cards of now and from every stored
layout, so that no layout brings one back and the close of Settings never meets one.
"""
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

RETIRED_WIDGET_LEAVES: Mapping[str, frozenset[str]] = MappingProxyType({
    "clock": frozenset({"shared_tick"}),
    "abandonment_issues": frozenset({"preferred_width", "preferred_height"}),
    "achievement_pulse": frozenset({"preferred_width", "preferred_height"}),
    "friend_pulse": frozenset({"preferred_height"}),
    "system_stats": frozenset({"metric_capacity", "preferred_height"}),
})


def drop_retired_widget_leaves(widgets: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    """The ``widgets`` root (never changed itself) without them, and whether it held one."""
    kept = _without(widgets)
    stored = widgets.get("layout_slots")
    slots = stored.get("slots") if isinstance(stored, Mapping) else None
    if isinstance(slots, Mapping):
        cleaned = {slot_id: {**slot, "widgets": {**slot["widgets"], **changed}} for slot_id, slot in slots.items()
                   if isinstance(slot, Mapping) and isinstance(slot.get("widgets"), Mapping)
                   and (changed := _without(slot["widgets"]))}
        if cleaned:
            kept["layout_slots"] = {**stored, "slots": {**slots, **cleaned}}
    return {**widgets, **kept}, bool(kept)


def _without(sections: Mapping[str, Any]) -> dict[str, Any]:
    """The sections that held a retired leaf, without it."""
    return {name: {key: value for key, value in section.items() if key not in retired}
            for name, retired in RETIRED_WIDGET_LEAVES.items()
            if isinstance(section := sections.get(name), Mapping) and not retired.isdisjoint(section)}


__all__ = ["RETIRED_WIDGET_LEAVES", "drop_retired_widget_leaves"]
