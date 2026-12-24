"""Input-only compatibility for the Steam switch (``widgets.steam.enabled``, "Enable Steam Widget").

Until 24 Dec 2026 the switch governed Friend Pulse alone: Games You Follow, Achievement Pulse and Abandonment Issues
were shown by their own switch, whatever it said. It governs all four now. ``widgets.steam.switch_version`` marks a
profile written since; one without it is brought in line once, before defaults merge: where one of the three is on and
the switch is off, the switch goes on, so the card stays. Friend Pulse, which the switch was hiding there, goes off by
its own switch, so nothing appears unasked. A stored layout slot holds both kinds of switch and is read the same way.
A settings file may hold a part of a profile: the cards of now are touched only where the file states the switch, for
otherwise the switch is the importing profile's own.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.logging.logger import get_logger
from core.settings.normalization import normalize_bool

logger = get_logger(__name__)

STEAM_SWITCH_VERSION_KEY = "switch_version"
STEAM_SWITCH_VERSION = 1
_SHOWN_WITHOUT_IT = ("steam_progress", "achievement_pulse", "abandonment_issues")


def bridge_steam_switch(widgets: Mapping[str, Any], *, a_file: bool = False) -> tuple[dict[str, Any], bool]:
    """Return the ``widgets`` root (never changed itself) in the current meaning, and whether it changed."""
    steam = _section(widgets, "steam")
    if STEAM_SWITCH_VERSION_KEY in steam:
        return dict(widgets), False
    changed_now = _in_line(widgets) if "enabled" in steam or not a_file else {}
    stored = _section(widgets, "layout_slots")
    changed_slots = {slot_id: changed for slot_id, slot in _section(stored, "slots").items()
                     if isinstance(slot, Mapping) and (changed := _in_line(_section(slot, "widgets")))}
    if not (steam or changed_now or changed_slots):
        return dict(widgets), False     # nothing of Steam in it: the defaults bring the mark
    bridged = {**widgets, **changed_now}
    if changed_slots:
        slots = {slot_id: {**stored["slots"][slot_id], "widgets": {**stored["slots"][slot_id]["widgets"], **changed}}
                 for slot_id, changed in changed_slots.items()}
        bridged["layout_slots"] = {**stored, "slots": {**stored["slots"], **slots}}
    if "steam" in bridged:
        bridged["steam"] = {**_section(bridged, "steam"), STEAM_SWITCH_VERSION_KEY: STEAM_SWITCH_VERSION}
    places = {**({"the cards of now": changed_now} if changed_now else {}),
              **{f"layout {slot_id}": changed for slot_id, changed in changed_slots.items()}}
    if places:
        hidden = [place for place, changed in places.items() if "friend_pulse" in changed]
        logger.info("[STEAM] %s from before the Steam switch governed every Steam card: switched on for %s%s",
                    "A settings file" if a_file else "A profile", ", ".join(places),
                    f"; Friend Pulse, which it was hiding, switched off for {', '.join(hidden)}" if hidden else "")
    return bridged, True


def _in_line(sections: Mapping[str, Any]) -> dict[str, Any]:
    """The sections that change so that what is shown stays: {} where the switch already agrees with the cards."""
    if _on(sections, "steam") or not any(_on(sections, card) for card in _SHOWN_WITHOUT_IT):
        return {}
    changed = {"steam": {**_section(sections, "steam"), "enabled": True}}
    if _on(sections, "friend_pulse"):
        changed["friend_pulse"] = {**_section(sections, "friend_pulse"), "enabled": False}
    return changed


def _section(root: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = root.get(name)
    return value if isinstance(value, Mapping) else {}


def _on(sections: Mapping[str, Any], name: str) -> bool:
    return normalize_bool(_section(sections, name).get("enabled"), False)       # all five were off by default


__all__ = ["STEAM_SWITCH_VERSION", "STEAM_SWITCH_VERSION_KEY", "bridge_steam_switch"]
