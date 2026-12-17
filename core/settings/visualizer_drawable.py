"""What of a Visualizer mode's settings and presets this run can draw (``Docs/Contracts.md``, "What this run can draw").

An effect says what it needs on the control that turns it on (``needs``, ``core.settings.graphics_abilities.Needs``).
Everything here follows from that and from what the run has: the values that run, the presets that are stepped over, and
the reasons Settings and the Studio show. Nothing here writes a setting, and no preset is tagged: what one needs is
worked out from the values it holds. The preset list is never shortened, because a stored choice is checked against the
whole list (``visualizer_preset_indices``): a missing one would read as deleted and be replaced at the next save.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from core.settings.default_contract import require_canonical_default
from core.settings.graphics_abilities import ability_unmet_reason
from core.settings.visualizer_mode_registry import get_preset_key
from core.settings.visualizer_mode_settings import control_condition, mode_settings, read_control_value


def _needing(mode: str) -> tuple:
    spec = mode_settings(mode)
    return () if spec is None else spec.needing_controls


def _waits_on(control) -> tuple:
    return control_condition(control, "enabled_when") + control_condition(control, "when")


def control_unmet_reason(spec, control) -> str:
    """Why this run cannot draw what ``control`` belongs to, or "": its own need, or that of a control it waits on."""
    if not spec.needing_controls:
        return ""
    needs = getattr(control, "needs", None)
    if needs is not None and (reason := ability_unmet_reason(needs.ability)):
        return reason
    for key, accepted in _waits_on(control):
        driver = next((other for other in spec.controls if other.key == key), None)
        if driver is None or driver is control:
            continue
        needed = getattr(driver, "needs", None)
        if needed is not None and needed.off in accepted:
            continue                                # offered while the effect is off: not part of it
        if reason := control_unmet_reason(spec, driver):
            return reason
    return ""


def drawn_settings(mode: str, config: Mapping[str, Any]) -> Mapping[str, Any]:
    """``config`` as this run draws it: every effect of ``mode`` it cannot draw at its undrawn value. The same object
    when there is none."""
    undrawn = {control.key: deepcopy(control.needs.off) for control in _needing(mode)
               if ability_unmet_reason(control.needs.ability)}
    return {**config, **undrawn} if undrawn else config


def _value(control, values: Mapping[str, Any]) -> Any:
    default = require_canonical_default(f"widgets.spotify_visualizer.{control.key}")
    return control.admit(read_control_value(control, values.get, default), default)


def _in_use(spec, control, values: Mapping[str, Any]) -> bool:
    """Whether ``values`` draw ``control``'s effect: it is not at its undrawn value and nothing it waits on holds it
    back."""
    if _value(control, values) == control.admit(control.needs.off, control.needs.off):
        return False
    by_key = {other.key: other for other in spec.controls}
    return all(_value(by_key[key], values) in accepted for key, accepted in _waits_on(control) if key in by_key)


def preset_unmet_reason(mode: str, index: int) -> str:
    """Why this run steps over preset ``index`` of ``mode``, or "". Custom is never stepped over."""
    unmet = [(control, reason) for control in _needing(mode)
             if not control.needs.optional and (reason := ability_unmet_reason(control.needs.ability))]
    if not unmet:
        return ""
    from core.settings.visualizer_presets import get_custom_preset_index, get_preset_settings

    if not 0 <= int(index) < get_custom_preset_index(mode):
        return ""
    spec, values = mode_settings(mode), get_preset_settings(mode, int(index))
    return next((reason for control, reason in unmet if _in_use(spec, control, values)), "")


def step_preset_index(mode: str, index: int, direction: int, count: int) -> int:
    """The next of ``mode``'s first ``count`` presets from ``index`` in ``direction`` that this run draws, wrapping;
    ``index`` itself when there is no other."""
    step = 1 if direction >= 0 else -1
    for distance in range(1, count):
        candidate = (index + step * distance) % count
        if not preset_unmet_reason(mode, candidate):
            return candidate
    return index


def drawable_preset_index(mode: str, index: int) -> int:
    """The preset that plays where ``index`` is chosen: itself where this run draws it, else the next authored one it
    draws. With none, ``index`` plays without its effects (``drawn_settings``)."""
    if not preset_unmet_reason(mode, index):
        return index
    from core.settings.visualizer_presets import get_custom_preset_index

    return step_preset_index(mode, index, 1, get_custom_preset_index(mode))


def with_drawable_preset(mode: str, section: Mapping[str, Any]) -> Mapping[str, Any]:
    """``section`` with the preset that plays selected, and that one's starting view when it is not the stored one. The
    same object when the stored one plays."""
    if not _needing(mode):
        return section
    from core.settings.visualizer_preset_indices import PRESET_REFERENCES_KEY, resolve_preset_index_from_mapping
    from core.settings.visualizer_presets import apply_preset_starting_view

    stored = resolve_preset_index_from_mapping(mode, section)
    plays = drawable_preset_index(mode, stored)
    if plays == stored:
        return section
    references = section.get(PRESET_REFERENCES_KEY)
    section = {**section, get_preset_key(mode): plays}
    if isinstance(references, Mapping):             # the stored one's name must not win over the one that plays
        section[PRESET_REFERENCES_KEY] = {key: value for key, value in references.items() if key != mode}
    return apply_preset_starting_view(mode, plays, section)


__all__ = ["control_unmet_reason", "drawable_preset_index", "drawn_settings", "preset_unmet_reason",
           "step_preset_index", "with_drawable_preset"]
