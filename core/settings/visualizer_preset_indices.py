"""Shared visualizer preset-index resolution helpers.

Missing/invalid persisted selection repairs to the canonical per-mode selection: the mode's first preset, whichever
that is now, or the one the canonical defaults name. The user-authored preset registry owns runtime slot availability;
authored file slot numbers may be sparse and are compacted for the slider.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from typing import Any, Dict

from core.logging.logger import get_logger
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_registry import (
    VISUALIZER_MODE_IDS,
    coerce_visualizer_mode_id,
    get_preset_key,
)

logger = get_logger(__name__)

#: The live section's stored preset references: ``{mode: {"preset": identity, "catalogue": signature}}``.
PRESET_REFERENCES_KEY = "preset_references"
_SECTION = "widgets.spotify_visualizer"


def _get_visualizer_presets_module():
    from core.settings import visualizer_presets as _visualizer_presets

    return _visualizer_presets


def get_custom_preset_index(mode: str) -> int:
    """Return the trailing Custom slot index for *mode*."""
    module = _get_visualizer_presets_module()
    return module.get_custom_preset_index(mode)


def get_missing_preset_fallback_index(mode: str) -> int:
    """The slot *mode*'s default preset has in the catalogue loaded now.

    It is the mode's first preset, whichever stands there now: swapping or adding presets needs no edit anywhere. A
    mode whose canonical default names one (``preset_references``) has that one, wherever it now sits, while a preset of
    that name exists. Never Custom: product defaults select authored content."""
    mode = coerce_visualizer_mode_id(mode)
    authored = _catalogue_identities(mode)[:-1]
    if not authored:
        raise RuntimeError(f"visualizer mode {mode!r} has no authored presets")
    name = require_canonical_default(f"{_SECTION}.{PRESET_REFERENCES_KEY}").get(mode, {}).get("preset")
    return authored.index(name) if name in authored else 0


def with_default_choices(section: Mapping[str, Any]) -> Mapping[str, Any]:
    """``section`` with the default preset, slot and name together, of every mode it holds no slot for (``section``
    itself when it holds them all).

    The two are filled as one: the default's name beside a slot the section already holds would rename that choice, and
    a name the section holds without its slot says nothing about the default's."""
    missing = [mode for mode in VISUALIZER_MODE_IDS if get_preset_key(mode) not in section]
    if not missing and PRESET_REFERENCES_KEY in section:
        return section
    slots = {get_preset_key(mode): require_canonical_default(f"{_SECTION}.{get_preset_key(mode)}") for mode in missing}
    named = require_canonical_default(f"{_SECTION}.{PRESET_REFERENCES_KEY}")
    held = section.get(PRESET_REFERENCES_KEY)
    kept = {mode: entry for mode, entry in held.items() if mode not in missing} if isinstance(held, Mapping) else {}
    return {**section, **slots, PRESET_REFERENCES_KEY: {**kept, **{mode: named[mode] for mode in missing if mode in named}}}


_CUSTOM_IDENTITY = "Custom"
_SLOT_PREFIX = re.compile(r"^\s*preset\s*\d+\s*", re.IGNORECASE)
# (mode, stored reference, catalogue) already reported: the resolver runs on every read, the log line once.
_REPORTED: set[tuple[str, str, str]] = set()


def preset_identity(name: str) -> str:
    """The identity of a preset across catalogue changes: its authored name without the slot number.

    "Preset 7 (Prism)" and "Preset 5 (Prism)" are the same preset moved to another slot (both "Prism");
    "Custom" is the user's own slot wherever it sits. A name with no parenthesised part is its own identity."""
    text = str(name or "").strip()
    if text.lower() == _CUSTOM_IDENTITY.lower():
        return _CUSTOM_IDENTITY
    rest = _SLOT_PREFIX.sub("", text, count=1).strip()
    if rest.startswith("(") and rest.endswith(")"):
        rest = rest[1:-1].strip()
    return rest or text


def _catalogue_identities(mode: str) -> list[str]:
    from core.settings.visualizer_presets import get_preset_names
    return [preset_identity(name) for name in get_preset_names(mode)]


def catalogue_state() -> tuple[tuple[str, ...], ...]:
    """Every registered mode's catalogue identities in slot order, as loaded: all that index resolution reads of the
    presets. The key of results derived from the catalogue (the normaliser's outputs, a store's write pairs), so it
    reads no folder: an unread mode answers its Custom-only seed, and its first read changes the key (asking every
    mode for its names read all nine on the first normalisation, ~0.7 s; the worker's first configure reads one)."""
    from core.settings.visualizer_presets import get_loaded_preset_names
    return tuple(tuple(preset_identity(name) for name in get_loaded_preset_names(mode))
                 for mode in VISUALIZER_MODE_IDS)


def catalogue_signature(identities: list[str]) -> str:
    """A short signature of one mode's catalogue (its identities in slot order, Custom last)."""
    return hashlib.sha1("\n".join(identities).encode("utf-8")).hexdigest()[:12]


def _stored_reference(data: Mapping[str, Any], mode: str, prefix: str) -> tuple[str, str, int | None] | None:
    names = data.get(PRESET_REFERENCES_KEY, data.get(f"{prefix}.{PRESET_REFERENCES_KEY}"))
    entry = names.get(mode) if isinstance(names, Mapping) else None
    if not isinstance(entry, Mapping):
        return None
    identity, signature = entry.get("preset"), entry.get("catalogue")
    if not isinstance(identity, str) or not identity or not isinstance(signature, str):
        return None
    slot = entry.get("slot")
    return identity, signature, (slot if isinstance(slot, int) and not isinstance(slot, bool) else None)


def _report(mode: str, stored: str, signature: str, message: str, *args: Any) -> None:
    key = (mode, stored, signature)
    if key in _REPORTED:
        return
    _REPORTED.add(key)
    logger.info("[VIS_PRESETS] " + message, *args)


def resolve_preset_index_from_mapping(
    mode: str,
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> int:
    """Resolve a mode's preset index from a sparse mapping.

    The stored reference is the slot index plus, once written by this build, the preset's identity and the
    catalogue it was chosen from (``preset_references``). While the catalogue is the one the reference was written
    against, the index is the user's choice. When the catalogue changed since (presets removed, renamed or
    renumbered), the identity decides: the preset of the same name wherever it now sits, Custom as Custom, and the
    mode's default when no preset of that name exists any more. A reference without an identity (a profile written
    before 11 Nov 2026) keeps its index while that index exists. Every fallback logs one line and raises nothing;
    the next save stores the resolved reference (``stamp_preset_references``)."""
    mode = coerce_visualizer_mode_id(mode)
    if not isinstance(data, Mapping):
        return get_missing_preset_fallback_index(mode)

    key = get_preset_key(mode)
    try:
        idx = int(data.get(key, data.get(f"{prefix}.{key}")))
    except (TypeError, ValueError):
        return get_missing_preset_fallback_index(mode)

    custom_idx = get_custom_preset_index(mode)
    reference = _stored_reference(data, mode, prefix)
    if reference is not None:
        identity, signature, slot = reference
        identities = _catalogue_identities(mode)
        current = catalogue_signature(identities)
        # A writer that chose another slot after the reference was written (a selection made against the catalogue
        # this process holds now) owns the index; the reference describes only the slot it was written with.
        chosen_since = slot is not None and slot != idx and 0 <= idx <= custom_idx
        if not chosen_since and (signature != current or not 0 <= idx <= custom_idx):
            if 0 <= idx <= custom_idx and identities[idx] == identity:
                return idx
            if identity in identities:
                found = identities.index(identity)
                _report(mode, f"{idx}:{identity}", current,
                        "%s preset %r moved from slot %d to slot %d after the preset catalogue changed",
                        mode, identity, idx + 1, found + 1)
                return found
            fallback = get_missing_preset_fallback_index(mode)
            _report(mode, f"{idx}:{identity}", current,
                    "%s preset %r no longer exists; %r selected instead",
                    mode, identity, identities[fallback])
            return fallback
    if idx < 0 or idx > custom_idx:
        fallback = get_missing_preset_fallback_index(mode)
        _report(mode, str(idx), catalogue_signature(_catalogue_identities(mode)),
                "%s preset slot %d no longer exists; slot %d selected instead", mode, idx + 1, fallback + 1)
        return fallback
    return idx


def preset_reference(mode: str, index: int, names: Sequence[str] | None = None) -> dict[str, Any]:
    """The stored reference for slot ``index`` of ``names`` (the list the choice was made from; ``mode``'s current
    catalogue by default)."""
    identities = _catalogue_identities(mode) if names is None else [preset_identity(name) for name in names]
    index = max(0, min(len(identities) - 1, int(index)))
    return {"preset": identities[index], "catalogue": catalogue_signature(identities), "slot": index}


def preset_choice(section: Mapping[str, Any], mode: str, index: int,
                  names: Sequence[str] | None = None) -> dict[str, Any]:
    """The entries that store slot ``index`` as ``mode``'s preset in ``section``: the slot and, beside it, which preset
    that is. The one way a choice is written: a slot written alone cannot be told from the choice already stored when a
    preset saved or imported meanwhile took that slot, so the old choice's name answered for it."""
    mode = coerce_visualizer_mode_id(mode)
    reference = preset_reference(mode, index, names)
    return {get_preset_key(mode): reference["slot"], **_joined_references(section, {mode: reference})}


def _joined_references(section: Mapping[str, Any], references: Any) -> dict[str, Any]:
    held = section.get(PRESET_REFERENCES_KEY)
    return {PRESET_REFERENCES_KEY: {**(held if isinstance(held, Mapping) else {}),
                                    **(references if isinstance(references, Mapping) else {})}}


def with_section_edits(section: Mapping[str, Any], edits: Mapping[str, Any]) -> dict[str, Any]:
    """``section`` with a page's ``edits`` over it. A page names the choices of the modes it has built only, so its
    references join the stored ones."""
    merged = {**section, **edits}
    if PRESET_REFERENCES_KEY in edits:
        merged.update(_joined_references(section, edits[PRESET_REFERENCES_KEY]))
    return merged


def stamp_preset_references(indices: Mapping[str, Any]) -> dict[str, dict[str, str]]:
    """``preset_references`` for resolved per-mode indices (``{preset_key: index}``), every registered mode."""
    references = {}
    for mode in VISUALIZER_MODE_IDS:
        value = indices.get(get_preset_key(mode))
        if value is None:
            continue
        references[mode] = preset_reference(mode, int(value))
    return references


def repair_preset_references(section: Mapping[str, Any]) -> dict[str, Any]:
    """A flat live section with every mode's preset index resolved against the current catalogue and its stored
    reference written beside it (the settings load's one repair; a second run changes nothing)."""
    repaired = dict(section)
    indices = resolve_all_preset_indices_from_mapping(section)
    repaired.update(indices)
    repaired[PRESET_REFERENCES_KEY] = stamp_preset_references(indices)
    return repaired


def normalize_preset_references(value: Any) -> dict[str, dict[str, str]]:
    """Admit a stored ``preset_references`` mapping: registered modes, string identity and signature only."""
    if not isinstance(value, Mapping):
        return {}
    admitted = {}
    for mode, entry in value.items():
        if mode not in VISUALIZER_MODE_IDS or not isinstance(entry, Mapping):
            continue
        identity, signature = entry.get("preset"), entry.get("catalogue")
        if isinstance(identity, str) and identity and isinstance(signature, str) and signature:
            admitted[str(mode)] = {"preset": identity, "catalogue": signature}
            slot = entry.get("slot")
            if isinstance(slot, int) and not isinstance(slot, bool):
                admitted[str(mode)]["slot"] = slot
    return admitted


def resolve_all_preset_indices_from_mapping(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = "widgets.spotify_visualizer",
) -> Dict[str, int]:
    return {
        get_preset_key(mode): resolve_preset_index_from_mapping(mode, data, prefix=prefix)
        for mode in VISUALIZER_MODE_IDS
    }
