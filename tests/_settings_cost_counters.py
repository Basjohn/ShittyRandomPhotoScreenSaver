"""Counted (never timed) costs of the Visualizer settings' hot paths: the instrument of the cost contracts
(``tests/test_settings_visualizer_route_write_cost.py``; Docs/Future_Work/Settings_Architecture_For_Growth.md,
proposal 10).

What one path pays is counted per kind, on every thread:

* ``normalisations``: whole-section normalisations, rebuilt or remembered (``whole_passes`` + ``canonical_hits``): the
  stable count of a path, since which of its normalisations the canonicaliser remembers depends on what ran before;
* ``whole_passes``: whole-section normalisations that rebuild (``_normalize_visualizer_section_whole``);
* ``canonical_hits``: normalisations answered by the canonicaliser's remembered outputs (a comparison and a copy);
* ``model_builds``: ``SpotifyVisualizerSettings`` constructions;
* ``model_asdicts``: whole-model ``dataclasses.asdict`` copies;
* ``section_copies``: deep copies (``copy.deepcopy``, ``stored_values.thaw``) of a whole section (a mapping holding at least ``floor`` keys, or one
  holding such a mapping, or a settings model), each counted once at its outermost call.

The patches reach every loaded project module that bound the counted function by name, so run a path once before
counting it (its lazy imports and first-use caches are lifecycle costs, not the path's).
"""
from __future__ import annotations

import copy
import dataclasses
import sys
import threading
from dataclasses import dataclass, field
from typing import Any, Mapping

_PROJECT_PREFIXES = ("core.", "engine.", "rendering.", "widgets.", "ui.")
_COUNTED = ("whole_passes", "canonical_hits", "model_builds", "model_asdicts", "section_copies")
KINDS = ("normalisations", *_COUNTED)


@dataclass
class Costs:
    floor: int
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_COUNTED, 0))
    _depth: threading.local = field(default_factory=threading.local)

    def snapshot(self) -> dict[str, int]:
        return dict(self.counts)

    def since(self, before: Mapping[str, int]) -> dict[str, int]:
        spent = {kind: self.counts[kind] - before[kind] for kind in _COUNTED}
        return {"normalisations": spent["whole_passes"] + spent["canonical_hits"], **spent}

    def add(self, kind: str) -> None:
        self.counts[kind] += 1

    def whole(self, value: Any) -> bool:
        from core.settings.models import SpotifyVisualizerSettings
        if isinstance(value, SpotifyVisualizerSettings):
            return True
        if not isinstance(value, Mapping):
            return False
        if len(value) >= self.floor:
            return True
        return any(isinstance(item, Mapping) and len(item) >= self.floor for item in value.values())


def _rebind_everywhere(monkeypatch, original: Any, replacement: Any) -> None:
    """Replace ``original`` in every loaded project module that holds it by any name."""
    for name, module in list(sys.modules.items()):
        if module is None or not name.startswith(_PROJECT_PREFIXES):
            continue
        try:
            names = [key for key, value in vars(module).items() if value is original]
        except TypeError:
            continue
        for key in names:
            monkeypatch.setattr(module, key, replacement)


def install(monkeypatch, floor: int) -> Costs:
    """Patch the counted entry points for the rest of the test; returns the live counts."""
    from core.settings import visualizer_settings_snapshot as snapshot_module
    from core.settings.models import SpotifyVisualizerSettings

    costs = Costs(floor=int(floor))

    whole = snapshot_module._normalize_visualizer_section_whole

    def counted_whole(*args, **kwargs):
        costs.add("whole_passes")
        return whole(*args, **kwargs)
    monkeypatch.setattr(snapshot_module, "_normalize_visualizer_section_whole", counted_whole)

    known = snapshot_module._known_canonical

    def counted_known(*args, **kwargs):
        result = known(*args, **kwargs)
        if result is not None:
            costs.add("canonical_hits")
        return result
    monkeypatch.setattr(snapshot_module, "_known_canonical", counted_known)

    init = SpotifyVisualizerSettings.__init__

    def counted_init(self, *args, **kwargs):
        costs.add("model_builds")
        return init(self, *args, **kwargs)
    monkeypatch.setattr(SpotifyVisualizerSettings, "__init__", counted_init)

    asdict = dataclasses.asdict

    def counted_asdict(obj, *args, **kwargs):
        if isinstance(obj, SpotifyVisualizerSettings):
            costs.add("model_asdicts")
        return asdict(obj, *args, **kwargs)
    monkeypatch.setattr(dataclasses, "asdict", counted_asdict)
    _rebind_everywhere(monkeypatch, asdict, counted_asdict)

    deepcopy = copy.deepcopy

    def counted_deepcopy(value, memo=None, *args):
        # Only the outermost call: the copy module's own recursion passes its memo, and a frozen value's deep copy is
        # its ``thaw`` (one copy, not two).
        if memo is None and costs.whole(value):
            costs.add("section_copies")
        depth = getattr(costs._depth, "thaw", 0)
        costs._depth.thaw = depth + 1
        try:
            return deepcopy(value, memo, *args)
        finally:
            costs._depth.thaw = depth
    monkeypatch.setattr(copy, "deepcopy", counted_deepcopy)
    _rebind_everywhere(monkeypatch, deepcopy, counted_deepcopy)

    from core.settings import stored_values
    thaw = stored_values.thaw

    def counted_thaw(value):
        # ``thaw`` recurses through its module name: only the outermost call counts.
        depth = getattr(costs._depth, "thaw", 0)
        if depth == 0 and costs.whole(value):
            costs.add("section_copies")
        costs._depth.thaw = depth + 1
        try:
            return thaw(value)
        finally:
            costs._depth.thaw = depth
    monkeypatch.setattr(stored_values, "thaw", counted_thaw)
    _rebind_everywhere(monkeypatch, thaw, counted_thaw)
    return costs
