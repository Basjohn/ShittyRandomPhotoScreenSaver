"""Sliced settings roots: a stored section held as shared keys plus one slice per member (settings proposal 1).

A sliced root is data. A ``SlicedRoot`` declaration names where its section is stored, its slice ids, the function
that gives each key's slice (a key no slice claims is in the shared slice) and each slice's model. The store keeps the
value at that path as a ``SlicedSection`` (``stored_values``): the flat frozen section every reader sees, carrying
``.slices``, one ``FrozenDict`` per slice over the same value objects.

The slice normaliser is the slice's model (``normalize_slice``). The shared slice is normalised first: its model is
handed the raw member slices, of which it reads those it declares. Each member slice is then normalised alone against
the canonical shared slice, and a whole section's canonical form is the join (``normalize_sliced_section``). The
mechanism builds and stores a slice without knowing what the slice is.

A ``SliceMemo`` remembers each slice's last canonical forms, so a section pays a pass only for the slices that differ
from them; a store that keeps a canonical section remembers its own slices, so the next pass over the same objects
costs identity checks.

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

from core.settings.stored_values import FrozenDict, SlicedSection, freeze, same_stored_value

__all__ = [
    "ROOT_DECLARATIONS",
    "SHARED_SLICE",
    "SliceMemo",
    "SlicedRoot",
    "normalize_sliced_section",
    "slice_members",
    "slice_stored",
    "sliced_roots",
    "keys_of_changed_slices",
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
    shared slice). The shared model names what it reads of the members with ``read_keys(shared)``, ((member id,
    key), ...); a ``SliceMemo`` remembers no shared slice whose model does not."""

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
    each member slice normalised alone against it; the join, the shared keys first. Nothing is remembered (the
    reference the memo is proved against: ``SliceMemo``)."""
    members = slice_members(root, flat)
    shared = _slice_pass(root, SHARED_SLICE, members[SHARED_SLICE], members, **options)
    joined = dict(shared)
    for slice_id in root.slice_ids:
        joined.update(_slice_pass(root, slice_id, members[slice_id], shared))
    return joined


def _slice_pass(root: SlicedRoot, slice_id: str, values: Mapping[str, Any], *args: Any, **options: Any) -> dict:
    """One slice normalised by its model: the one place a slice pass runs (the cost contracts count it here)."""
    return root.slice_model(slice_id).normalize_slice(values, *args, **options)


_MISSING = object()


def _holds(values: Mapping[str, Any], known: Mapping[str, Any]) -> bool:
    """Whether ``values`` is ``known``: the same keys, each the very object or the same value and type
    (``same_stored_value``). The objects are compared first, so a slice built from the store's own costs a lookup per
    key."""
    if len(values) != len(known):
        return False
    get = known.get
    differing = []
    for key, value in values.items():
        other = get(key, _MISSING)
        if other is value:
            continue
        if other is _MISSING:
            return False
        differing.append((value, other))
    return all(same_stored_value(value, other) for value, other in differing)


@dataclass(frozen=True)
class _Entry:
    token: Any
    options: tuple
    given: Mapping[str, Any]            # the slice as it was given, frozen
    canonical: FrozenDict               # its canonical form
    reads: tuple                        # the shared slice's: ((member id, key, the value it read or _MISSING), ...)
    shared: Any                         # a member slice's: the canonical shared slice it was normalised against


class SliceMemo:
    """A sliced root's slices, each normalised once while it holds the same values: the last few canonical forms used of
    every slice, per preset catalogue or other ``token`` the caller names. An answer keeps its form among them: a form
    prepared for a click is still held at the click, whatever else was normalised before it was asked for again.

    A slice is answered from an entry when it is the entry's canonical form, or the slice the entry was given and
    everything that pass read is the same:
    * a member slice's canonical form is its own normalisation whatever the shared slice is (it holds every key it
      stores, so nothing falls back to the shared slice: proved per mode by ``test_visualizer_slice_models``); a member
      slice given in another form is answered only against the same canonical shared slice;
    * the shared slice's entry names what its model read of the member slices (``read_keys``: each key and the value
      it held, or that it was missing), and is answered only while each holds the same value, under the same options.

    ``fixed_under(options)`` names the other option sets under which a canonical shared slice of ``options`` is its
    own normalisation (the Visualizer's: a section canonical with preset indices resolved is canonical without); the
    canonical form is kept under those too (as itself only: an input form is answered only under its own options).

    A pass runs outside the lock; an entry is kept only while ``token_now()`` (when given) is still the ``token`` the
    pass ran under, so a catalogue that changed during it labels nothing. Entries are frozen and handed out as they
    are: a caller that changes one takes a ``thaw`` of it."""

    def __init__(self, root: SlicedRoot, *, size: int = 6,
                 fixed_under: Callable[[Mapping[str, Any]], tuple[Mapping[str, Any], ...]] | None = None) -> None:
        self._root = root
        self._size = int(size)
        self._fixed_under = fixed_under
        self._lock = threading.Lock()
        self._entries: dict[str, list[_Entry]] = {}

    def slices(
        self,
        flat: Mapping[str, Any],
        *,
        token: Any = None,
        token_now: Callable[[], Any] | None = None,
        only: tuple[str, ...] | None = None,
        **options: Any,
    ) -> dict[str, FrozenDict]:
        """``flat``'s canonical slices by id, the shared one first: each from the memo or normalised alone (``only``:
        the member slices wanted, every one by default)."""
        members = slice_members(self._root, flat)
        shared = self._shared(members, token, token_now, options)
        result = {SHARED_SLICE: shared}
        for slice_id in (self._root.slice_ids if only is None else only):
            result[slice_id] = self._member(slice_id, members[slice_id], shared, token, token_now)
        return result

    def remember(self, slices: Mapping[str, Mapping[str, Any]], *, token: Any = None, **options: Any) -> None:
        """Keep canonical ``slices`` (the ones a store holds after a normalised write), each as its own canonical form,
        so the next pass over the very same objects costs identity checks."""
        shared = slices.get(SHARED_SLICE)
        if shared is None:
            return
        reads = _reads(self._root, shared, slices)
        if reads is None:
            return
        canonical = _frozen(shared)
        self._keep_shared(_Entry(token, _options_key(options), shared, canonical, reads, None), options)
        for slice_id in self._root.slice_ids:
            values = slices.get(slice_id)
            if values is not None:
                self._keep(slice_id, _Entry(token, (), values, _frozen(values), (), None))

    def knows_canonical(self, slices: Mapping[str, Mapping[str, Any]], *, token: Any = None, **options: Any) -> bool:
        """Whether every one of ``slices`` is a canonical form this memo keeps under ``token`` (the shared slice under
        ``options``, with each member value its model read the same). False for anything the memo does not hold,
        evicted entries included: a caller then labels nothing and the next pass pays."""
        shared = slices.get(SHARED_SLICE)
        if shared is None:
            return False
        if not any(_holds(shared, entry.canonical)
                   and all(_same_read(slices.get(member, _EMPTY).get(key, _MISSING), value)
                           for member, key, value in entry.reads)
                   for entry in self._candidates(SHARED_SLICE, token, _options_key(options))):
            return False
        for slice_id in self._root.slice_ids:
            values = slices.get(slice_id)
            if values is None or not any(_holds(values, entry.canonical)
                                         for entry in self._candidates(slice_id, token, ())):
                return False
        return True

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def _shared(self, members: Mapping[str, Mapping[str, Any]], token: Any, token_now: Any, options: dict) -> FrozenDict:
        values = members[SHARED_SLICE]
        key = _options_key(options)
        for entry in self._candidates(SHARED_SLICE, token, key):
            if ((_holds(values, entry.canonical) or _holds(values, entry.given))
                    and all(_same_read(members.get(member, _EMPTY).get(key, _MISSING), value)
                            for member, key, value in entry.reads)):
                return self._used(SHARED_SLICE, entry)
        canonical = _frozen(_slice_pass(self._root, SHARED_SLICE, values, members, **options))
        reads = _reads(self._root, values, members)
        if reads is not None and (token_now is None or token_now() == token):
            # The given slice is kept frozen: a caller that later changes its own objects in place is answered by
            # value, never by the stale identity of a list it mutated.
            self._keep_shared(_Entry(token, key, _frozen(values), canonical, reads, None), options)
        return canonical

    def _keep_shared(self, entry: _Entry, options: Mapping[str, Any]) -> None:
        self._keep(SHARED_SLICE, entry)
        for other in (self._fixed_under(options) if self._fixed_under is not None else ()):
            self._keep(SHARED_SLICE, _Entry(entry.token, _options_key(other), entry.canonical, entry.canonical,
                                            entry.reads, None))

    def _member(self, slice_id: str, values: Mapping[str, Any], shared: FrozenDict, token: Any,
                token_now: Any) -> FrozenDict:
        for entry in self._candidates(slice_id, token, ()):
            if (_holds(values, entry.canonical)
                    or (entry.shared is not None and (entry.shared is shared or _holds(shared, entry.shared))
                        and _holds(values, entry.given))):
                return self._used(slice_id, entry)
        canonical = _frozen(_slice_pass(self._root, slice_id, values, shared))
        if token_now is None or token_now() == token:
            self._keep(slice_id, _Entry(token, (), _frozen(values), canonical, (), shared))
        return canonical

    def _candidates(self, slice_id: str, token: Any, options: tuple) -> list[_Entry]:
        with self._lock:
            entries = self._entries.get(slice_id, ())
            return [entry for entry in reversed(entries) if entry.options == options and entry.token == token]

    def _used(self, slice_id: str, entry: _Entry) -> FrozenDict:
        """``entry``'s canonical form, its entries (one for each option set it is kept under) now the newest."""
        with self._lock:
            entries = self._entries.get(slice_id, [])
            if not entries or entries[-1] is not entry:
                same = [kept for kept in entries if kept.canonical is entry.canonical and kept.token == entry.token]
                rest = [kept for kept in entries if not any(kept is other for other in same)]
                self._entries[slice_id] = [*rest, *same]
        return entry.canonical

    def _keep(self, slice_id: str, entry: _Entry) -> None:
        """Keep ``entry`` as the newest; an entry of the same canonical object under the same token and options
        (a store remembering what it keeps again) is replaced, not doubled."""
        with self._lock:
            entries = [kept for kept in self._entries.get(slice_id, ())
                       if not (kept.canonical is entry.canonical and kept.token == entry.token
                               and kept.options == entry.options)]
            entries.append(entry)
            self._entries[slice_id] = entries[-self._size:]


def _reads(root: SlicedRoot, shared: Mapping[str, Any], members: Mapping[str, Mapping[str, Any]]) -> tuple | None:
    """What the shared slice's normalisation reads of ``members``: (member id, key, value or ``_MISSING``) for each
    key its model declares (``read_keys``); None when the model declares none (never remembered then)."""
    read_keys = getattr(root.slice_model(SHARED_SLICE), "read_keys", None)
    if read_keys is None:
        return None
    return tuple((member, key, members.get(member, _EMPTY).get(key, _MISSING)) for member, key in read_keys(shared))


def _same_read(current: Any, remembered: Any) -> bool:
    if current is remembered:
        return True
    return current is not _MISSING and remembered is not _MISSING and same_stored_value(current, remembered)


def _options_key(options: Mapping[str, Any]) -> tuple:
    return tuple(sorted(options.items()))


def _frozen(values: Mapping[str, Any]) -> FrozenDict:
    return values if isinstance(values, FrozenDict) and not isinstance(values, SlicedSection) else freeze(dict(values))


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


def keys_of_changed_slices(old: Any, new: Any) -> set[str] | None:
    """The keys a compare of two stored sections of one sliced root needs to look at: those of every slice whose object
    differs between them (both sides' keys of it). A slice the store kept is the same object, so nothing in it changed
    and none of its keys is named. None when either side is not a ``SlicedSection`` or their slice ids differ: the
    caller compares every key."""
    if not (isinstance(old, SlicedSection) and isinstance(new, SlicedSection)):
        return None
    before, after = old.slices, new.slices
    if before.keys() != after.keys():
        return None
    keys: set[str] = set()
    for slice_id, values in after.items():
        previous = before[slice_id]
        if values is not previous:
            keys.update(values)
            keys.update(previous)
    return keys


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
