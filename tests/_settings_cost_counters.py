"""Counted (never timed) costs of the Visualizer settings' hot paths: the instrument of the cost contracts
(``tests/test_settings_visualizer_route_write_cost.py``; Docs/Future_Work/Settings_Architecture_For_Growth.md,
proposal 10, and proposal 4's step 3: the costs are counted per slice).

What one path pays is counted per kind, on every thread:

* ``normalisations``: sections asked of the slice memo (``SliceMemo.slices``: a whole section, an activation's part or
  a mode payload), each answered slice by slice from what it remembers or by a pass: the stable count of a path, since
  which slices the memo remembers depends on what ran before;
* ``shared_passes``: passes of the shared slice (``sliced_roots._slice_pass``);
* ``own_passes``: passes of the slice of the mode the path is for (``since(..., own=...)``);
* ``other_passes``: passes of any other mode's slice;
* ``model_builds``: ``VisualizerSettings`` (the composite settings model) constructions;
* ``model_kwargs``: its ``kwargs()`` copies (what the activation hands the runtime);
* ``section_copies``: deep copies (``copy.deepcopy``, ``stored_values.thaw``) of a whole section (a mapping holding at
  least ``floor`` keys, or one holding such a mapping, or a settings model), each counted once at its outermost call.

The patches reach every loaded project module that bound the counted function by name, so run a path once before
counting it (its lazy imports and first-use caches are lifecycle costs, not the path's).
"""
from __future__ import annotations

import copy
import sys
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

_PROJECT_PREFIXES = ("core.", "engine.", "rendering.", "widgets.", "ui.")
_COUNTED = ("normalisations", "model_builds", "model_kwargs", "section_copies")
KINDS = ("normalisations", "shared_passes", "own_passes", "other_passes", "model_builds", "model_kwargs",
         "section_copies")


@dataclass
class Costs:
    floor: int
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_COUNTED, 0))
    passes: Counter = field(default_factory=Counter)
    _depth: threading.local = field(default_factory=threading.local)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {"counts": dict(self.counts), "passes": Counter(self.passes)}

    def since(self, before: Mapping[str, Any], own: Iterable[str] = ()) -> dict[str, int]:
        """What was spent since ``before``; ``own``: the mode slices the path is for (their passes are ``own_passes``,
        any other mode's ``other_passes``)."""
        from core.settings.sliced_roots import SHARED_SLICE
        now = self.snapshot()
        spent = {kind: now["counts"][kind] - before["counts"][kind] for kind in _COUNTED}
        passes = now["passes"] - before["passes"]
        own = set(own)
        return {
            "normalisations": spent["normalisations"],
            "shared_passes": passes[SHARED_SLICE],
            "own_passes": sum(count for slice_id, count in passes.items() if slice_id in own),
            "other_passes": sum(count for slice_id, count in passes.items()
                                if slice_id != SHARED_SLICE and slice_id not in own),
            "model_builds": spent["model_builds"],
            "model_kwargs": spent["model_kwargs"],
            "section_copies": spent["section_copies"],
        }

    def add(self, kind: str) -> None:
        with self._lock:
            self.counts[kind] += 1

    def add_pass(self, slice_id: str) -> None:
        with self._lock:
            self.passes[slice_id] += 1

    def whole(self, value: Any) -> bool:
        from core.settings.models.visualizer import VisualizerSettings
        if isinstance(value, VisualizerSettings):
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
    from core.settings import sliced_roots
    from core.settings.models.visualizer import VisualizerSettings

    costs = Costs(floor=int(floor))

    slices = sliced_roots.SliceMemo.slices

    def counted_slices(self, *args, **kwargs):
        costs.add("normalisations")
        return slices(self, *args, **kwargs)
    monkeypatch.setattr(sliced_roots.SliceMemo, "slices", counted_slices)

    slice_pass = sliced_roots._slice_pass

    def counted_pass(root, slice_id, *args, **kwargs):
        costs.add_pass(slice_id)
        return slice_pass(root, slice_id, *args, **kwargs)
    monkeypatch.setattr(sliced_roots, "_slice_pass", counted_pass)

    init = VisualizerSettings.__init__

    def counted_init(self, *args, **kwargs):
        costs.add("model_builds")
        return init(self, *args, **kwargs)
    monkeypatch.setattr(VisualizerSettings, "__init__", counted_init)

    kwargs_of = VisualizerSettings.kwargs

    def counted_kwargs(self, *args, **kwargs):
        costs.add("model_kwargs")
        return kwargs_of(self, *args, **kwargs)
    monkeypatch.setattr(VisualizerSettings, "kwargs", counted_kwargs)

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
