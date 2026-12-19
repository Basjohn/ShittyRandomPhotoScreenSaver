"""One Visualizer mode's activation from the stored section, resolved once per set of inputs.

A mode switch (a double-click cycle, a context-menu choice) asks for the stored section's canonical activation with
the target mode active, and the settings it draws. Its inputs are what that activation reads of the stored section
(settings proposals 1 and 4, step 3): the shared slice *except its ``mode``* (the request replaces it with the target)
and the active mode's Rainbow mirrors (``ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS``, derived again from the target's
slice), the target's slice and its lenders', the keys it borrows from another slice, and the preset catalogue and the
run's drawing abilities. ``VisualizerModeActivationMemo`` keeps each mode's result while those hold:

* each slice it read is the stored one it was resolved from, or holds the same values (a stored value is never changed
  in place, ``JsonSettingsStore.peek``, so the store's own slice objects decide it by identity: a write that changed
  nothing in a slice keeps that slice, ``sliced_roots.split_section``);
* every mode's preset list is the object it was (``visualizer_presets.catalogue_token``: a reload or a Studio save
  replaces a mode's list), and the run draws with the same abilities (known once its first window has a device).

So cycling modes (the completion writes ``mode``) and an edit of another mode keep a mode's result; a change of the
shared slice or of what the mode reads drops it, and a catalogue or abilities change drops every mode's. The owner is
``SettingsManager.resolve_visualizer_mode_activation``, under its lock, per store.
"""
from __future__ import annotations

from dataclasses import replace
from operator import is_
from typing import Any, Mapping, NamedTuple

from core.settings.stored_values import same_stored_value

__all__ = [
    "ResolvedModeActivation",
    "VisualizerModeActivationMemo",
    "inputs_token",
    "resolve_visualizer_mode_activation",
    "same_inputs_token",
]


class ResolvedModeActivation(NamedTuple):
    """A mode's canonical activation payload and the settings it draws (``VisualizerSettings.for_activation`` of its
    resolved config: the shared model, the mode's model and its lenders').

    Shared with every later request for the same inputs: read both, never change them (the runtime records its own
    copies, ``VisualizerRuntimeController.settings_model`` / ``record_resolved_activation``)."""

    activation: Any
    model: Any


def resolve_visualizer_mode_activation(section: Mapping[str, Any], mode: str) -> ResolvedModeActivation:
    """What runs for ``section`` with ``mode`` active (uncached): the one way from stored settings to a running mode.
    ``section`` must be the caller's own copy.

    A preset or effect this run cannot draw is settled here and nowhere later (``visualizer_drawable``): the next
    preset that draws plays instead, and an undrawn effect is off in what the runtime and the engine worker get. The
    stored section is not changed."""
    from core.settings import visualizer_presets
    from core.settings.models.visualizer import VisualizerSettings
    from core.settings.visualizer_drawable import drawn_settings, with_drawable_preset

    candidate = dict(section)
    candidate["mode"] = mode
    activation = visualizer_presets.resolve_visualizer_activation_payload(with_drawable_preset(mode, candidate))
    drawn = drawn_settings(activation.mode, activation.resolved_config)
    if drawn is not activation.resolved_config:
        activation = replace(activation, resolved_config=drawn)
    return ResolvedModeActivation(activation, VisualizerSettings.for_activation(activation.resolved_config))


def _mode_write_keys() -> frozenset[str]:
    from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS

    return frozenset(("mode", *ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS))


class _Reads(NamedTuple):
    """What an activation of one mode read of a stored section: the shared slice, each slice it builds a model of and
    the values of the keys it borrows from another slice."""

    shared: Mapping[str, Any]
    slices: tuple
    borrowed: tuple


def _reads(section: Mapping[str, Any], mode: str) -> _Reads:
    from core.settings.models.visualizer import activation_modes
    from core.settings.sliced_roots import SHARED_SLICE, slice_members
    from core.settings.stored_values import SlicedSection
    from core.settings.visualizer_mode_registry import (
        VISUALIZER_SLICED_ROOT,
        get_borrowed_setting_keys,
        visualizer_setting_slice,
    )

    slices = section.slices if isinstance(section, SlicedSection) else slice_members(VISUALIZER_SLICED_ROOT, section)
    built = activation_modes(mode)
    borrowed = tuple((key, slices[visualizer_setting_slice(key)].get(key)) for key in get_borrowed_setting_keys(mode)
                     if visualizer_setting_slice(key) not in built)
    return _Reads(slices[SHARED_SLICE], tuple((slice_id, slices[slice_id]) for slice_id in built), borrowed)


def _same_slice(current: Mapping[str, Any], previous: Mapping[str, Any], ignored: frozenset[str] = frozenset()) -> bool:
    if current is previous:
        return True
    if current.keys() != previous.keys():
        return False
    return all(key in ignored or value is previous[key] or same_stored_value(value, previous[key])
               for key, value in current.items())


def _same_reads(current: _Reads, previous: _Reads) -> bool:
    """Whether a section's reads are those a result was resolved from: its shared slice but ``mode`` and the mirrors,
    each slice it built and each borrowed value."""
    return (_same_slice(current.shared, previous.shared, _mode_write_keys())
            and len(current.slices) == len(previous.slices)
            and all(slice_id == before_id and _same_slice(values, before)
                    for (slice_id, values), (before_id, before) in zip(current.slices, previous.slices))
            and len(current.borrowed) == len(previous.borrowed)
            and all(key == before_key and same_stored_value(value, before)
                    for (key, value), (before_key, before) in zip(current.borrowed, previous.borrowed)))


def inputs_token() -> tuple:
    """What a result depends on besides the section, compared by identity."""
    from core.settings.visualizer_presets import catalogue_token
    from rendering.quick.bootstrap import quick_backend_abilities

    return (*catalogue_token(), quick_backend_abilities())


def same_inputs_token(a: tuple, b: tuple) -> bool:
    """Whether two ``inputs_token`` results hold the same objects (the same catalogue lists and abilities)."""
    return len(a) == len(b) and all(map(is_, a, b))


class VisualizerModeActivationMemo:
    """Each mode's ``ResolvedModeActivation``, kept while what it read of the stored section and the preset catalogue
    and abilities are the same."""

    __slots__ = ("_token", "_entries")

    def __init__(self) -> None:
        self._token: tuple = ()
        self._entries: dict[str, tuple[_Reads, ResolvedModeActivation]] = {}

    def lookup(self, section: Mapping[str, Any], mode: str) -> ResolvedModeActivation | None:
        """``mode``'s result while what it read of ``section`` (the stored one) and the catalogue are its inputs, else
        None (a stale entry of that mode is dropped; another mode's stays)."""
        entry = self._entries.get(mode)
        if entry is None:
            return None
        if not same_inputs_token(inputs_token(), self._token):
            self.clear()
            return None
        reads, resolved = entry
        if not _same_reads(_reads(section, mode), reads):
            del self._entries[mode]
            return None
        # The preset's file path is the catalogue's record (``get_preset_file_path``), the same while the token is.
        return resolved

    def remember(self, section: Mapping[str, Any], mode: str, resolved: ResolvedModeActivation, *,
                 token: tuple | None = None) -> None:
        """Keep ``resolved``, resolved from ``section`` (the stored object) under ``token``: the inputs read before
        the resolution (``inputs_token()``), or those loaded now."""
        token = inputs_token() if token is None else token
        if not same_inputs_token(token, self._token):
            self._entries = {}
        self._token = token
        self._entries[mode] = (_reads(section, mode), resolved)

    def clear(self) -> None:
        self._token = ()
        self._entries = {}
