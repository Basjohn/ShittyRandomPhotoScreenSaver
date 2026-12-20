"""Canonical normalisation of Visualizer section mappings, slice by slice (Settings_Architecture_For_Growth, proposals
1 and 4, step 3).

A section is its shared slice and one slice per mode (``VISUALIZER_SLICED_ROOT``). Each slice is normalised alone by
its model and remembered (``sliced_roots.SliceMemo``, one for the Visualizer, per preset catalogue): a slice that is one
of its last canonical forms costs a comparison, so a write, a preset step or an activation pays the slices it changed.
The whole section's canonical form is the join, in the order the section has always been written
(``visualizer_section_order``). Nothing here migrates: old input is migrated once where it is loaded
(``core.settings.visualizer_migrations``) and refused by the slice that holds it."""
from __future__ import annotations

import threading
from typing import Any, Dict, Mapping

from core.settings.sliced_roots import SHARED_SLICE, SliceMemo
from core.settings.stored_values import FrozenDict, same_stored_value
from core.settings.visualizer_mode_registry import (
    VISUALIZER_SLICED_ROOT,
    coerce_visualizer_mode_id,
    get_borrowed_setting_keys,
    visualizer_setting_slice,
)

_PREFIX = "widgets.spotify_visualizer"

#: The legacy shared Rainbow keys of a canonical section: mirrors of the active mode's own Rainbow keys, derived by the
#: shared slice's normalisation from the active slice. No normalisation reads them back from its input, so with
#: ``mode`` they are the shared keys a mode write changes that no activation depends on (``visualizer_mode_activation``).
ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS: tuple[str, ...] = ("rainbow_enabled", "rainbow_speed")

_MEMO_LOCK = threading.Lock()
_MEMO: SliceMemo | None = None


def visualizer_slice_memo() -> SliceMemo:
    """The Visualizer's slice memo (one per process: a slice's canonical form is a pure function of the slice, the
    slices its normalisation reads and the preset catalogue)."""
    global _MEMO
    if _MEMO is None:
        with _MEMO_LOCK:
            if _MEMO is None:
                _MEMO = SliceMemo(VISUALIZER_SLICED_ROOT, size=16, fixed_under=_fixed_under)
    return _MEMO


def _fixed_under(options: Mapping[str, Any]) -> tuple[Mapping[str, Any], ...]:
    """A section canonical with preset indices resolved is its own normalisation without (the activation's second
    pass and a runtime preset write run without; ``test_visualizer_canonical_outputs`` proves it per mode)."""
    if options.get("resolve_preset_indices", True):
        return ({"resolve_preset_indices": False},)
    return ()


def forget_canonical_visualizer_sections() -> None:
    """Drop every remembered slice (tests that change what normalisation reads, e.g. canonical defaults)."""
    visualizer_slice_memo().clear()


class _UnreadCatalogue:
    """The token of a catalogue that could not be read: equal to nothing, so nothing is remembered or answered."""

    __slots__ = ()


def visualizer_catalogue_token() -> Any:
    """The token the slice memo keeps entries under: the preset catalogue (index resolution reads it)."""
    try:
        from core.settings.visualizer_preset_indices import catalogue_state
        return catalogue_state()
    except Exception:
        return _UnreadCatalogue()


def visualizer_slices_known_canonical(slices: Mapping[str, Mapping[str, Any]]) -> bool:
    """Whether the memo holds every one of ``slices`` as canonical under the current catalogue (with preset indices
    resolved): what a patch of admitted values needs before it may label the patched section canonical."""
    token = visualizer_catalogue_token()
    if isinstance(token, _UnreadCatalogue):
        return False
    return visualizer_slice_memo().knows_canonical(slices, token=token, resolve_preset_indices=True)


def remember_canonical_visualizer_slices(slices: Mapping[str, Mapping[str, Any]]) -> None:
    """Remember ``slices``, the slices of a section a store keeps after a normalised write (canonical with preset
    indices resolved, so without too), so the next pass over the very same objects costs identity checks."""
    token = visualizer_catalogue_token()
    if not isinstance(token, _UnreadCatalogue):
        visualizer_slice_memo().remember(slices, token=token, resolve_preset_indices=True)


def _plain_section(data: Mapping[str, Any], prefix: str) -> Mapping[str, Any]:
    from core.settings.models.visualizer.composite import _plain_keys

    return _plain_keys(data, prefix)


def canonical_visualizer_slices(
    data: Mapping[str, Any],
    *,
    prefix: str = _PREFIX,
    apply_preset_overlay: bool = False,
    resolve_preset_indices: bool = True,
    only: tuple[str, ...] | None = None,
) -> Dict[str, FrozenDict]:
    """``data``'s canonical slices by id, the shared one first (``only``: the mode slices wanted, all by default), each
    remembered or normalised alone. With ``apply_preset_overlay`` the selected preset's values (and its lenders')
    override the stored ones first."""
    raw = _plain_section(data, prefix)
    if apply_preset_overlay:
        from core.settings.models.visualizer import visualizer_default
        from core.settings.visualizer_preset_indices import resolve_preset_index_from_mapping
        from core.settings.visualizer_presets import apply_lender_presets_to_config, apply_preset_to_config

        mode = coerce_visualizer_mode_id(raw.get("mode", visualizer_default("mode")))
        raw = apply_preset_to_config(mode, resolve_preset_index_from_mapping(mode, raw), dict(raw))
        raw = apply_lender_presets_to_config(mode, raw)
    token = visualizer_catalogue_token()
    return visualizer_slice_memo().slices(raw, token=token, token_now=visualizer_catalogue_token, only=only,
                                          resolve_preset_indices=bool(resolve_preset_indices))


def join_visualizer_slices(slices: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    """The slices as one section in stored order (the keys of the slices given; their values as they are)."""
    from core.settings.models.visualizer import visualizer_section_order

    merged: Dict[str, Any] = {}
    for values in slices.values():
        merged.update(values)
    joined = {key: merged[key] for key in visualizer_section_order() if key in merged}
    if len(joined) != len(merged):                  # a key the stored order does not name keeps its place at the end
        joined.update((key, value) for key, value in merged.items() if key not in joined)
    return joined


def normalize_visualizer_section_mapping(
    data: Mapping[str, Any] | None,
    *,
    prefix: str = _PREFIX,
    apply_preset_overlay: bool = False,
    resolve_preset_indices: bool = True,
) -> Dict[str, Any]:
    """Return a canonical spotify_visualizer section mapping: its top level the caller's own, every nested value
    frozen (``stored_values.FrozenDict``/``FrozenList``; a caller that changes one takes a ``thaw`` of it).

    Unknown/obsolete keys are intentionally dropped so reset/import/export and repair-style flows all converge on the
    same persisted schema. Each slice is answered from the slice memo or normalised alone
    (``canonical_visualizer_slices``)."""
    if not isinstance(data, Mapping):
        return {}
    return join_visualizer_slices(canonical_visualizer_slices(
        data, prefix=prefix, apply_preset_overlay=apply_preset_overlay,
        resolve_preset_indices=resolve_preset_indices))


def activation_visualizer_section(
    data: Mapping[str, Any],
    mode: str,
    *,
    resolve_preset_indices: bool = True,
    borrowed_as_given: bool = False,
) -> Dict[str, Any]:
    """The part of ``data``'s canonical section an activation of ``mode`` reads, in stored order: the shared slice
    (its ``mode`` as ``data`` holds it), the mode's slice and its lenders' (``activation_modes``), and the keys of
    another slice it borrows (``get_borrowed_setting_keys``). ``borrowed_as_given``: ``data`` is such a part already
    (an activation's overlaid config), whose borrowed keys are canonical and are kept as they are (a preset overlays
    only its own mode's keys), instead of normalising their slice from them alone."""
    from core.settings.models.visualizer import activation_modes

    mode_id = coerce_visualizer_mode_id(mode)
    wanted = activation_modes(mode_id)
    borrowed = tuple(key for key in get_borrowed_setting_keys(mode_id) if visualizer_setting_slice(key) not in wanted)
    owners = () if borrowed_as_given else tuple(dict.fromkeys(visualizer_setting_slice(key) for key in borrowed))
    slices = canonical_visualizer_slices(data, resolve_preset_indices=resolve_preset_indices,
                                         only=tuple(dict.fromkeys((*wanted, *owners))))
    read: Dict[str, Mapping[str, Any]] = {slice_id: slices[slice_id] for slice_id in (SHARED_SLICE, *wanted)}
    read["borrowed"] = {key: (data[key] if borrowed_as_given else slices[visualizer_setting_slice(key)][key])
                        for key in borrowed}
    return join_visualizer_slices(read)


def normalize_visualizer_mode_payload(
    mode: str,
    data: Mapping[str, Any] | None,
    *,
    prefix: str = _PREFIX,
) -> Dict[str, Any]:
    """Return a canonical mode-scoped payload for presets/custom snapshots: the mode's own slice (its view pose keys
    aside), then ``mode``.

    Widget admission, routing, and outer geometry stay in the live section and are not preset/Custom payload state.
    The payload costs the shared slice and the mode's slice (each remembered as any slice is)."""
    if not isinstance(data, Mapping):
        return {}
    canonical_mode = coerce_visualizer_mode_id(mode)
    slices = canonical_visualizer_slices(data, prefix=prefix, resolve_preset_indices=False, only=(canonical_mode,))

    from core.settings.visualizer_presets import _filter_settings_for_mode

    filtered = _filter_settings_for_mode(canonical_mode, join_visualizer_slices({canonical_mode: slices[canonical_mode]}))
    filtered["mode"] = canonical_mode
    return filtered


def same_canonical_section(data: Mapping[str, Any], canonical: Mapping[str, Any]) -> bool:
    """Whether ``data`` is ``canonical`` value for value and type for type (a plain dict with the same keys; the very
    objects are compared first)."""
    if not isinstance(data, dict) or not isinstance(canonical, dict) or data.keys() != canonical.keys():
        return False
    return all(value is canonical[key] or same_stored_value(value, canonical[key]) for key, value in data.items())


__all__ = [
    "ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS",
    "activation_visualizer_section",
    "canonical_visualizer_slices",
    "forget_canonical_visualizer_sections",
    "join_visualizer_slices",
    "normalize_visualizer_mode_payload",
    "normalize_visualizer_section_mapping",
    "remember_canonical_visualizer_slices",
    "visualizer_slices_known_canonical",
    "same_canonical_section",
    "visualizer_catalogue_token",
    "visualizer_slice_memo",
]
