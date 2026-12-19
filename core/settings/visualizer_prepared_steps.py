"""A preset step's settings work, prepared off the GUI thread before the click that asks for it.

A middle-click preset step resolved its target section, its activation and its settings model on the GUI thread:
~31 ms on a quiet machine, 50-97 ms beside the render threads (hidden D1 run, 19 Dec), and no window renders while the
GUI thread is busy (Performance.md, box "A preset or mode click pays for what it changes"; R-308). What a step resolves
is a pure function of its inputs: the stored Visualizer section, the stored Custom cache, the mode, the direction, the
preset catalogue and the run's drawing abilities (``visualizer_mode_activation.inputs_token``). So after each completed
activation a worker prepares the steps the next click may make (``SettingsManager.prepare_visualizer_preset_steps``),
and the click takes one while those inputs are still the ones it was prepared from
(``SettingsManager.take_prepared_visualizer_preset_step``); otherwise the click resolves as it always did.

* The stored inputs are compared by identity: a stored value is never changed in place (``JsonSettingsStore.peek``)
  and every write replaces the object, so the same objects are the same settings. The catalogue and abilities are
  compared by identity too (``same_inputs_token``).
* An entry is taken once: its section, Custom cache and settings pass to that click and its write, never to a second
  caller, so nothing a click or the runtime changes can reach a later click.
* A step is kept per whole stored section (every slice's identity), not per the slices it read: its write carries the
  whole target section, so a step resolved before another slice changed would write that slice back. Every write
  that can come between a preparation and its click on the saver (a view save, a route save, a mode write) changes
  the shared or the active slice anyway.
* The step's section holds the slice memo's own canonical slices (``visualizer_settings_snapshot``), so its write
  costs identity checks.
"""
from __future__ import annotations

from typing import Any, Mapping, NamedTuple

from core.settings.visualizer_mode_activation import same_inputs_token

__all__ = ["PreparedPresetStep", "PreparedPresetSteps"]


class PreparedPresetStep(NamedTuple):
    """One preset step resolved ahead of its click: what the click's resolve, activation and model build return."""

    target: Any                 # VisualizerRuntimePresetCycleTarget: the click's own section and Custom cache
    activation: Any             # VisualizerActivationPayload of ``target``
    model: Any                  # VisualizerSettings the activation draws (``VisualizerSettings.for_activation``)


class PreparedPresetSteps:
    """The steps prepared from one set of inputs, by (mode, direction). Every method runs under the store's lock."""

    __slots__ = ("_section", "_custom", "_token", "_entries")

    def __init__(self) -> None:
        self._section: Mapping[str, Any] | None = None
        self._custom: Mapping[str, Any] | None = None
        self._token: tuple = ()
        self._entries: dict[tuple[str, int], PreparedPresetStep] = {}

    def _current(self, section: Mapping[str, Any], custom: Mapping[str, Any], token: tuple) -> bool:
        return (self._section is not None and section is self._section and custom is self._custom
                and same_inputs_token(token, self._token))

    def missing(self, section: Mapping[str, Any], custom: Mapping[str, Any], token: tuple, mode: str,
                directions: tuple[int, ...]) -> tuple[int, ...]:
        """The directions of ``mode`` with no step prepared from these inputs."""
        if not self._current(section, custom, token):
            return tuple(directions)
        return tuple(direction for direction in directions if (mode, direction) not in self._entries)

    def offer(self, section: Mapping[str, Any], custom: Mapping[str, Any], token: tuple, mode: str, direction: int,
              step: PreparedPresetStep) -> None:
        """Keep ``step``, prepared from these inputs (the caller has checked they are the store's current ones)."""
        if not self._current(section, custom, token):
            self._section, self._custom, self._token, self._entries = section, custom, token, {}
        self._entries[(mode, direction)] = step

    def take(self, section: Mapping[str, Any], custom: Mapping[str, Any], token: tuple, mode: str,
             direction: int) -> PreparedPresetStep | None:
        """The step prepared for (mode, direction) from these inputs, removed; None when there is none. Inputs that
        changed drop every entry."""
        if not self._current(section, custom, token):
            self.clear()
            return None
        return self._entries.pop((mode, direction), None)

    def clear(self) -> None:
        self._section = None
        self._custom = None
        self._token = ()
        self._entries = {}
