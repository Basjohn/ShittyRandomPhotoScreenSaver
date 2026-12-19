"""One Visualizer mode's activation from the stored section, resolved once per set of inputs.

A mode switch (a double-click cycle, a context-menu choice) asks for the stored section's canonical activation with
the target mode active, and the settings model built from it: ~45 ms of pure Python on a real profile (two whole-
section normalisations and a model build). Its inputs are the stored section *except its ``mode``* (the request
replaces the mode with the target) and the preset catalogue. Neither changes when the operator cycles modes (the
completion writes ``mode``; the store's normalisation then rewrites only the legacy shared Rainbow mirrors of the
active mode, ``ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS``, which no normalisation reads back), so
``VisualizerModeActivationMemo`` keeps each mode's result while both hold:

* the stored section is the one it was resolved from, or differs from it only in ``mode`` and those mirrors (a
  stored value is never changed in place, ``JsonSettingsStore.peek``, so identity and ``same_stored_value`` over the
  keys whose objects changed decide it in what changed, not a walk of the section);
* every mode's preset list is the object it was (``visualizer_presets.catalogue_token``: a reload or a Studio save
  replaces a mode's list), and the run draws with the same abilities (known once its first window has a device).

Any other change (a Settings edit, a preset selection, a profile reload or import whose section differs) drops every
mode's result. The owner is ``SettingsManager.resolve_visualizer_mode_activation``, under its lock, per store.
"""
from __future__ import annotations

from dataclasses import replace
from operator import is_
from typing import Any, Mapping, NamedTuple

from core.settings.stored_values import changed_keys, same_stored_value

__all__ = [
    "ResolvedModeActivation",
    "VisualizerModeActivationMemo",
    "inputs_token",
    "resolve_visualizer_mode_activation",
    "same_inputs_token",
]


class ResolvedModeActivation(NamedTuple):
    """A mode's canonical activation payload and the settings model built from its resolved config.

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
    from core.settings.models import SpotifyVisualizerSettings
    from core.settings.visualizer_drawable import drawn_settings, with_drawable_preset

    candidate = dict(section)
    candidate["mode"] = mode
    activation = visualizer_presets.resolve_visualizer_activation_payload(with_drawable_preset(mode, candidate))
    drawn = drawn_settings(activation.mode, activation.resolved_config)
    if drawn is not activation.resolved_config:
        activation = replace(activation, resolved_config=drawn)
    model = SpotifyVisualizerSettings.from_mapping(
        activation.resolved_config,
        apply_preset_overlay=False,
        resolve_preset_indices=False,
    )
    return ResolvedModeActivation(activation, model)


def _mode_write_keys() -> frozenset[str]:
    from core.settings.visualizer_settings_snapshot import ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS

    return frozenset(("mode", *ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS))


def _differs_only_in_mode(current: Mapping[str, Any], previous: Mapping[str, Any]) -> bool:
    """Whether ``current`` is ``previous`` but for what a mode write changes: ``mode`` and its mirrors."""
    if type(current) is not dict or type(previous) is not dict or current.keys() != previous.keys():
        return False
    ignored = _mode_write_keys()
    return all(key in ignored or same_stored_value(current[key], previous[key])
               for key in changed_keys(current, previous))


def inputs_token() -> tuple:
    """What a result depends on besides the section, compared by identity."""
    from core.settings.visualizer_presets import catalogue_token
    from rendering.quick.bootstrap import quick_backend_abilities

    return (*catalogue_token(), quick_backend_abilities())


def same_inputs_token(a: tuple, b: tuple) -> bool:
    """Whether two ``inputs_token`` results hold the same objects (the same catalogue lists and abilities)."""
    return len(a) == len(b) and all(map(is_, a, b))


def _with_current_preset_path(mode: str, activation: Any) -> Any:
    """The preset file is looked up on disk at each request (``get_preset_file_path`` checks it exists), as before."""
    if activation.is_custom:
        return activation
    from core.settings.visualizer_presets import get_preset_file_path

    path = get_preset_file_path(mode, activation.preset_index)
    path = str(path) if path is not None else None
    return activation if path == activation.preset_path else replace(activation, preset_path=path)


class VisualizerModeActivationMemo:
    """Each mode's ``ResolvedModeActivation`` for one stored section (modulo ``mode``) and preset catalogue."""

    __slots__ = ("_section", "_token", "_entries")

    def __init__(self) -> None:
        self._section: Mapping[str, Any] | None = None
        self._token: tuple = ()
        self._entries: dict[str, ResolvedModeActivation] = {}

    def lookup(self, section: Mapping[str, Any], mode: str) -> ResolvedModeActivation | None:
        """``mode``'s result while ``section`` (the stored one) and the catalogue are its inputs, else None."""
        if self._section is None:
            return None
        if section is not self._section:
            if not _differs_only_in_mode(section, self._section):
                self.clear()
                return None
            self._section = section          # the next lookup is an identity check again
        if not same_inputs_token(inputs_token(), self._token):
            self.clear()
            return None
        hit = self._entries.get(mode)
        if hit is None:
            return None
        return ResolvedModeActivation(_with_current_preset_path(mode, hit.activation), hit.model)

    def remember(self, section: Mapping[str, Any], mode: str, resolved: ResolvedModeActivation, *,
                 token: tuple | None = None) -> None:
        """Keep ``resolved``, resolved from ``section`` (the stored object) under ``token``: the inputs read before
        the resolution (``inputs_token()``), or those loaded now."""
        token = inputs_token() if token is None else token
        if (self._section is None or not same_inputs_token(token, self._token)
                or (section is not self._section and not _differs_only_in_mode(section, self._section))):
            self._entries = {}
        self._section = section
        self._token = token
        self._entries[mode] = resolved

    def clear(self) -> None:
        self._section = None
        self._token = ()
        self._entries = {}
