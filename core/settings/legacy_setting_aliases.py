"""Retired dotted Settings names accepted only at persisted/import boundaries."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from core.settings.transition_retired import RETIRED_ROOT_SETTING_KEYS


LEGACY_DOTTED_SETTING_ALIASES = {
    "input.hard_exit": "input.interaction_mode",
}

# Settings whose consumer no longer exists. They are removed from persisted
# profiles at load (``SettingsManager.validate_and_repair``) and skipped at SST
# import, so older exports cannot bring them back. The RSS worker process was
# registered but never started (wallpaper feeds run in-process on the shared
# feed core), and no FFT worker ever existed.
RETIRED_SETTING_KEYS = frozenset({
    "display.use_lanczos",
    "transitions.detail_3d",
    "workers.rss.enabled",
    "workers.fft.enabled",
    "accessibility.pause.opacity",       # folded into the text and border opacities first (fold_paused_opacity)
    "sources.guided_setup_silenced",     # with no picture source Settings always opens Guided Setup (26 Dec)
}) | frozenset(RETIRED_ROOT_SETTING_KEYS)  # transitions.direction (SC1)

#: The overall Paused Opacity, retired 12 Dec (operator: "The overall is a silly overcomplication"): the text and border
#: opacities are the two controls. A stored value is folded into them before the key is dropped.
RETIRED_PAUSED_OPACITY_KEY = "accessibility.pause.opacity"
PAUSED_TEXT_OPACITY_KEY = "accessibility.pause.text_opacity"
PAUSED_BORDER_OPACITY_KEY = "accessibility.pause.border_opacity"
_PAUSED_TEXT_OPACITY_FLOOR = 10     # the Paused Text Opacity slider's minimum: PAUSED stays readable


def fold_paused_opacity(opacity: Any, text_opacity: Any, border_opacity: Any) -> tuple[int, int] | None:
    """The retired overall Paused Opacity (percent) multiplied into the text and border opacities (percent) that replace
    it, so a profile that lowered it keeps its look: ``(text, border)``, or None when there is nothing to fold (absent,
    unreadable, or 100). The text keeps its slider's floor of 10; only an overall below that floor's share moves."""
    try:
        overall = float(opacity)
        text = float(text_opacity)
        border = float(border_opacity)
    except (TypeError, ValueError):
        return None
    if overall >= 100.0:
        return None
    share = max(0.0, overall) / 100.0
    return (max(_PAUSED_TEXT_OPACITY_FLOOR, min(100, round(text * share))), max(0, min(100, round(border * share))))


def fold_paused_opacity_in_section(accessibility: Mapping[str, Any]) -> dict[str, Any] | None:
    """The same fold inside one imported ``accessibility`` section, whether it holds the pause dotted
    (``pause.opacity``) or nested (``pause: {opacity: ...}``): the section folded, or None when it carries no retired
    overall opacity. The retired member is removed; a text or border opacity the section does not carry is read as its
    canonical default. ``accessibility`` is never changed (settings proposal 3): the result is a new top level (and a
    new ``pause`` when the pause is nested), every other value shared."""
    from core.settings.default_contract import require_canonical_default

    section = dict(accessibility)
    nested = section.get("pause")
    if isinstance(nested, Mapping) and "opacity" in nested:
        holder = section["pause"] = dict(nested)
        prefix = ""
    elif "pause.opacity" in section:
        holder, prefix = section, "pause."
    else:
        return None
    overall = holder.pop(f"{prefix}opacity")

    def current(leaf: str, key: str) -> Any:
        value = holder.get(f"{prefix}{leaf}")
        return require_canonical_default(key) if value is None else value

    folded = fold_paused_opacity(overall, current("text_opacity", PAUSED_TEXT_OPACITY_KEY),
                                 current("border_opacity", PAUSED_BORDER_OPACITY_KEY))
    if folded is not None:
        holder[f"{prefix}text_opacity"], holder[f"{prefix}border_opacity"] = folded
    return section


def promote_dashboard_section(data: Mapping[str, Any], *, nested: bool = False) -> tuple[dict[str, Any], bool]:
    """Move the retired product section at input boundaries; current values win."""
    result = dict(data)
    changed = False
    if nested:
        old = result.get("mc")
        if isinstance(old, Mapping):
            result.pop("mc")
            current = result.get("dashboard")
            if "dashboard" not in result or isinstance(current, Mapping):
                merged = dict(current) if isinstance(current, Mapping) else {}
                for key, value in old.items():
                    merged.setdefault(key, deepcopy(value))
                result["dashboard"] = merged
            changed = True
    else:
        for key in list(result):
            if str(key).startswith("mc."):
                result.setdefault("dashboard." + str(key)[3:], result[key])
                del result[key]
                changed = True
    return result, changed


def is_legacy_setting_alias(key: object) -> bool:
    return str(key) in LEGACY_DOTTED_SETTING_ALIASES


def promote_legacy_section_aliases(
    section: str,
    values: Mapping[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Promote retired dotted aliases inside one nested SST section.

    Current names always win when both representations are supplied. The
    retired member is removed from the projected mapping so later coercion and
    persistence consume current schema only.
    """

    section_name = str(section)
    projected = deepcopy(dict(values))
    changed = False
    prefix = f"{section_name}."
    for legacy_key, current_key in LEGACY_DOTTED_SETTING_ALIASES.items():
        if not legacy_key.startswith(prefix) or not current_key.startswith(prefix):
            continue
        legacy_member = legacy_key[len(prefix):]
        current_member = current_key[len(prefix):]
        if legacy_member not in projected:
            continue
        if current_member not in projected:
            projected[current_member] = deepcopy(projected[legacy_member])
        projected.pop(legacy_member, None)
        changed = True
    return projected, changed


__all__ = [
    "LEGACY_DOTTED_SETTING_ALIASES",
    "RETIRED_SETTING_KEYS",
    "RETIRED_PAUSED_OPACITY_KEY",
    "fold_paused_opacity",
    "fold_paused_opacity_in_section",
    "is_legacy_setting_alias",
    "promote_legacy_section_aliases",
]
