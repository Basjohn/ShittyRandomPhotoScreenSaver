"""Sliced settings roots: a stored section held as shared keys plus one slice per member (settings proposal 1).

A sliced root is data. A ``SlicedRoot`` declaration names where its section is stored, its slice ids, the function
that gives each key's slice (a key no slice claims is in the shared slice) and each slice's model. The store keeps the
value at that path as a ``SlicedSection`` (``stored_values``): the flat frozen section every reader sees, carrying
``.slices``, one ``FrozenDict`` per slice over the same value objects.

The slice normaliser is the slice's model (``normalize_slice``). The shared slice is normalised first: its model is
handed the raw member slices, of which it reads those it declares. Each member slice is then normalised alone against
the canonical shared slice, and a whole section's canonical form is the join (``normalize_sliced_section``). The
mechanism builds and stores a slice without knowing what the slice is.

A store write splits the new flat section once (a lookup per key). A slice whose members are the very objects the
previous section's slice held is that slice, so a slice nothing changed keeps its identity across writes (the store's
``share_unchanged`` has already made every unchanged value the stored object). The flat view keeps the written
section's key order.

This owner imports no root's module and the store names none: each declaration is listed in ``ROOT_DECLARATIONS``
("module:attribute") and read once, on first use. The Visualizer's (``visualizer_mode_registry``) is the first root;
another root (SMP, proposal 9) adds its line here and its declaration beside its own registry.
"""
from __future__ import annotations

import importlib
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from operator import is_
from typing import Any, Callable

from core.settings.stored_values import FrozenDict, SlicedSection

__all__ = [
    "ROOT_DECLARATIONS",
    "SHARED_SLICE",
    "SlicedRoot",
    "normalize_sliced_section",
    "slice_members",
    "slice_stored",
    "sliced_roots",
    "split_section",
]

SHARED_SLICE = "shared"

ROOT_DECLARATIONS: tuple[str, ...] = ("core.settings.visualizer_mode_registry:VISUALIZER_SLICED_ROOT",)

_EMPTY: Mapping = FrozenDict()


@dataclass(frozen=True)
class SlicedRoot:
    """One sliced section. ``path``: the store key that holds it, then the mapping keys down to it
    (``("widgets", "spotify_visualizer")``). ``slice_ids``: its slices beside the shared one. ``slice_of_key(key)``:
    the id of the slice that holds ``key``, None for the shared slice. ``slice_model(slice_id)``: the slice's model,
    whose ``normalize_slice`` is the slice normaliser: ``(shared, members, **options)`` for the shared slice
    (``members``: the raw member slices by id), ``(values, shared)`` for a member slice (``shared``: the canonical
    shared slice)."""

    path: tuple[str, ...]
    slice_ids: tuple[str, ...]
    slice_of_key: Callable[[str], str | None]
    slice_model: Callable[[str], Any]

    def __post_init__(self) -> None:
        if len(self.path) < 2:
            raise ValueError(f"a sliced root lies inside a stored mapping: {self.path!r}")
        if SHARED_SLICE in self.slice_ids or len(set(self.slice_ids)) != len(self.slice_ids):
            raise ValueError(f"slice ids must be unique and not {SHARED_SLICE!r}: {self.slice_ids!r}")


def slice_members(root: SlicedRoot, flat: Mapping[str, Any]) -> dict[str, dict]:
    """``flat``'s keys by slice: every slice id (the shared one first), each with its keys in ``flat``'s order."""
    members: dict[str, dict] = {slice_id: {} for slice_id in (SHARED_SLICE, *root.slice_ids)}
    slice_of = root.slice_of_key
    for key, value in flat.items():
        members[slice_of(key) or SHARED_SLICE][key] = value
    return members


def normalize_sliced_section(root: SlicedRoot, flat: Mapping[str, Any], **options: Any) -> dict[str, Any]:
    """The canonical form of a whole section: its shared slice normalised (``options`` are the shared model's), then
    each member slice normalised alone against it; the join, the shared keys first."""
    members = slice_members(root, flat)
    shared = root.slice_model(SHARED_SLICE).normalize_slice(members[SHARED_SLICE], members, **options)
    joined = dict(shared)
    for slice_id in root.slice_ids:
        joined.update(root.slice_model(slice_id).normalize_slice(members[slice_id], shared))
    return joined


def split_section(root: SlicedRoot, flat: Mapping[str, Any], previous: Any = None) -> SlicedSection:
    """``flat`` (frozen values) as its ``SlicedSection``: the same keys in the same order, and its slices, each the
    ``previous`` section's own slice when that one holds the very same objects under the same keys."""
    members = slice_members(root, flat)
    before_slices = previous.slices if isinstance(previous, SlicedSection) else _EMPTY
    slices = {}
    for slice_id, items in members.items():
        before = before_slices.get(slice_id)
        if (before is not None and before.keys() == items.keys()
                and all(map(is_, items.values(), map(before.get, items)))):
            slices[slice_id] = before
        else:
            slices[slice_id] = FrozenDict(items)
    return SlicedSection.of(flat, FrozenDict(slices))


def slice_stored(key: str, old: Any, new: Any) -> Any:
    """``new``, the frozen value the store keeps under ``key``, with each sliced section under it a ``SlicedSection``.
    ``old`` is the value it replaces (None for none): its slices are kept where nothing in them changed."""
    roots = _roots_by_store_key().get(key)
    if not roots:
        return new
    for root in roots:
        new = _slice_at(root, root.path[1:], old, new)
    return new


def _slice_at(root: SlicedRoot, rest: tuple[str, ...], old: Any, new: Any) -> Any:
    if not isinstance(new, Mapping):
        return new
    if not rest:
        return new if isinstance(new, SlicedSection) else split_section(root, new, old)
    name = rest[0]
    if name not in new:
        return new
    child = new[name]
    sliced = _slice_at(root, rest[1:], old.get(name) if isinstance(old, Mapping) else None, child)
    if sliced is child:
        return new
    return FrozenDict({**new, name: sliced})


_ROOTS_LOCK = threading.Lock()
_ROOTS: dict[str, tuple[SlicedRoot, ...]] | None = None


def sliced_roots() -> tuple[SlicedRoot, ...]:
    """Every declared sliced root (each declaration is read once; the store calls this before it takes its lock)."""
    return tuple(root for roots in _roots_by_store_key().values() for root in roots)


def _roots_by_store_key() -> dict[str, tuple[SlicedRoot, ...]]:
    global _ROOTS
    if _ROOTS is None:
        with _ROOTS_LOCK:
            if _ROOTS is None:
                by_key: dict[str, list[SlicedRoot]] = {}
                for entry in ROOT_DECLARATIONS:
                    module_name, _, attribute = entry.partition(":")
                    root = getattr(importlib.import_module(module_name), attribute)
                    by_key.setdefault(root.path[0], []).append(root)
                _ROOTS = {key: tuple(roots) for key, roots in by_key.items()}
    return _ROOTS
