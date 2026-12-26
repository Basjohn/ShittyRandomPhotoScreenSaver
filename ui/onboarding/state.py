"""Cheap Guided Setup state projections; no provider/runtime admission."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from core.product import effective_interaction_mode
from core.settings.capability_activation import is_widget_family_effective, is_widget_switched_on
from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes
from core.settings.widget_family_catalog import get_widget_family_catalog


def _widgets(settings) -> Mapping[str, Any]:
    value = settings.get("widgets", {})
    return value if isinstance(value, Mapping) else {}


def route_widgets_to_single_display(settings) -> bool:
    """With exactly one display selected, keep every widget on it.

    The saver shows no other display, so a widget routed elsewhere would be
    invisible in the saver and in Arrange. Writes the draft only on a change.
    """

    from rendering.widget_descriptors import route_widgets_to_single_monitor
    from core.settings.monitor_routes import current_screen_identities

    from core.settings.display_selection import normalize_selection, resolve_monitor_numbers
    authored = normalize_selection(settings.get("display.show_on_monitors"))
    if not isinstance(authored, list) or len(authored) != 1:
        return False
    selected = resolve_monitor_numbers(settings)
    if len(selected) != 1:
        return False
    widgets = settings.get("widgets", {})
    if not isinstance(widgets, Mapping):
        return False
    routed = deepcopy(dict(widgets))
    route_widgets_to_single_monitor(routed, next(iter(selected)), screen_identities=current_screen_identities())
    if routed == widgets:
        return False
    settings.set("widgets", routed)
    return True


def selected_setup_dependencies(settings) -> tuple[str, ...]:
    """Return selected effective setup dependencies in wizard order."""
    widgets = _widgets(settings)
    selected: list[str] = []
    for family_id, dependency in (("clocks", "clocks"), ("weather", "weather"), ("steam", "steam"), ("gmail", "gmail"), ("reddit", "reddit"), ("feeds", "feeds")):
        if not is_widget_family_effective(widgets, family_id):
            continue
        family = next((entry for entry in get_widget_family_catalog() if entry.family_id == family_id), None)
        if family is None:
            continue
        if any(is_widget_switched_on(widgets, member) for member in family.member_widget_ids):
            if dependency == "reddit":
                selected.extend(
                    item for item in ("reddit", "reddit2")
                    if is_widget_switched_on(widgets, item)
                )
            else:
                selected.append(dependency)
    return tuple(selected)


def saved_account_states(settings) -> dict[str, bool]:
    """Read only persisted, non-secret account hints; never test/decrypt/connect."""
    from core.settings.storage_paths import get_app_data_dir
    from core.steam.credentials import get_storage_status
    get_root = getattr(settings, "get_storage_root", None)
    root = get_root() if callable(get_root) else None
    steam = get_storage_status(profile=root)
    app_data = get_app_data_dir(root)
    return {
        "steam": bool(steam.has_credentials and steam.storage_available is not False),
        "gmail": bool((app_data / "gmail_imap_creds.enc").exists() or (app_data / "gmail_token.enc").exists()),
    }


PAUSE_PREFIX = "accessibility.pause."


def auto_pause_choice(settings, *, master: bool | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """What pauses the saver by itself and what resumes it, in a few words each; empty where nothing does. The same
    gates as the runtime's (``engine.auto_pause``): nothing without Auto-Pause, no resume without Auto-Resume.
    ``master`` answers as if Auto-Pause were on or off."""
    def on(leaf: str) -> bool:
        return _on(settings, PAUSE_PREFIX + leaf)

    def minutes(leaf: str) -> str:
        value = int(settings.get(PAUSE_PREFIX + leaf))
        return f"{value} minute" + ("" if value == 1 else "s")

    if not (on("auto_enabled") if master is None else master):
        return (), ()
    pauses = [text for leaf, text in (
        ("auto_idle_enabled", f"{minutes('auto_idle_minutes')} idle"),
        ("auto_time_enabled", f"{minutes('auto_time_minutes')} after it starts"),
        ("auto_display_enabled", "A display disconnects")) if on(leaf)]
    resumes = [text for leaf, text in (
        ("auto_resume_activity_enabled", "You are back"),
        ("auto_resume_display_enabled", "Your displays are back")) if on("auto_resume_enabled") and on(leaf)]
    return tuple(pauses), tuple(resumes)


def _on(settings, key: str) -> bool:
    from core.settings.settings_manager import SettingsManager

    return SettingsManager.to_bool(settings.get(key))


def current_setup_summary(settings) -> dict[str, object]:
    from sources.rss.pools import online_source_count
    widgets = _widgets(settings)
    from core.sources.readiness import has_image_sources
    sources = has_image_sources(settings)  # the one shared readiness rule
    enabled = sum(
        1 for family in get_widget_family_catalog()
        if is_widget_family_effective(widgets, family.family_id)
        and any(is_widget_switched_on(widgets, member) for member in family.member_widget_ids)
    )
    visualizer = widgets.get("spotify_visualizer", {})
    modes = resolve_admissible_enabled_modes(visualizer.get("mode_activation") if isinstance(visualizer, Mapping) else None)
    transitions = settings.get("transitions", {})
    activation = transitions.get("activation", {}) if isinstance(transitions, Mapping) else {}
    from core.settings.display_selection import normalize_selection, resolve_monitor_numbers
    authored = normalize_selection(settings.get("display.show_on_monitors"))
    resolved = resolve_monitor_numbers(settings)
    display = authored if authored in ("ALL", "NONE") else sorted(resolved)
    unavailable_displays = max(0, len(authored) - len(resolved)) if isinstance(authored, list) else 0
    visualizer_active = (
        isinstance(visualizer, Mapping)
        and bool(visualizer.get("enabled"))
        and is_widget_family_effective(widgets, "visualizers")
    )
    from core.settings.models import WHEN_NOTHING_PLAYS_PAUSE, normalize_when_nothing_plays
    pauses_in_silence = (isinstance(visualizer, Mapping) and
                         normalize_when_nothing_plays(visualizer.get("when_nothing_plays")) == WHEN_NOTHING_PLAYS_PAUSE)
    from core.settings.surface_borders import widgets_border_choice
    return {"sources": sources, "borders": widgets_border_choice(widgets), "folders": len(settings.get("sources.folders") or ()), "feeds": online_source_count(settings), "displays": display, "picture_fit": str(settings.get("display.mode")), "same_picture": _on(settings, "display.same_image_all_monitors"), "oled": _on(settings, "accessibility.pixel_shift.enabled"), "quality_3d": str(settings.get("scene3d.detail")), "unavailable_displays": unavailable_displays, "interaction": effective_interaction_mode(settings.get("input.interaction_mode")), "auto_pause": auto_pause_choice(settings), "families": enabled, "accounts": saved_account_states(settings), "visualizer_modes": modes if visualizer_active else (), "visualizer_pauses": pauses_in_silence, "transitions": sum(bool(value) for value in activation.values()) if isinstance(activation, Mapping) else 0}
