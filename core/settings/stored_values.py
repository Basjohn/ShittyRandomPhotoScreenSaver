"""Stored settings values: strict equality and structural sharing between a stored value and its replacement.

A value the settings store holds is frozen (``FrozenDict``/``FrozenList`` below: proposal 3, a mutation in place
raises), and every reader receives it with no copy; a caller that edits takes ``thaw`` of it. A write therefore need not
copy the whole value it is handed: the parts equal to the stored value can be the stored value's own objects, and
only the containers on a changed path are new. That keeps a write that changes one route of a 300 KB widgets root
as cheap as the change (Current_Plan 1C.2: a whole-root ``deepcopy`` on the GUI thread, inflated by every GIL
hand-off to the render threads, stalled a display move's fade).

The scans below find the values that are not the same objects with C iterators (``map``/``compress`` over
``operator.is_not``), so the Python-level work is proportional to what changed, not to the size of the value.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from itertools import chain, compress, repeat
from operator import is_, is_not
from typing import Any

__all__ = [
    "FrozenDict", "FrozenList", "SlicedSection", "StoredValueReadOnly", "changed_keys", "freeze", "same_stored_value",
    "share_unchanged", "thaw",
]

_MISSING: Any = object()
_EMPTY: dict = {}
_SCALARS = (str, int, float, bool, type(None), bytes)


class StoredValueReadOnly(TypeError):
    """A stored settings value was changed in place: ``thaw()`` it (a plain deep copy) and change the copy."""


def _read_only(self: Any, *_args: Any, **_kwargs: Any) -> Any:
    raise StoredValueReadOnly(
        f"a stored settings {type(self).__name__} is read-only: change a thaw() of it (core.settings.stored_values)")


class FrozenDict(dict):
    """A stored mapping: a ``dict`` (equal to the plain one, JSON-serialisable as it is) whose mutators raise.
    ``copy.copy`` is a plain shallow copy, ``copy.deepcopy`` a plain deep one (``thaw``)."""

    __slots__ = ()
    __setitem__ = __delitem__ = __ior__ = _read_only
    clear = pop = popitem = setdefault = update = _read_only

    def copy(self) -> dict:
        return dict(self)

    def __copy__(self) -> dict:
        return dict(self)

    def __deepcopy__(self, memo: dict) -> dict:
        return thaw(self)

    def __reduce__(self) -> tuple:
        return (FrozenDict, (dict(self),))

    def __repr__(self) -> str:
        return dict.__repr__(self)


class FrozenList(list):
    """A stored sequence: a ``list`` whose mutators raise (``FrozenDict``'s rules)."""

    __slots__ = ()
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _read_only
    append = extend = insert = pop = remove = clear = sort = reverse = _read_only

    def copy(self) -> list:
        return list(self)

    def __copy__(self) -> list:
        return list(self)

    def __deepcopy__(self, memo: dict) -> list:
        return thaw(self)

    def __reduce__(self) -> tuple:
        return (FrozenList, (list(self),))

    def __repr__(self) -> str:
        return list.__repr__(self)


class SlicedSection(FrozenDict):
    """The stored section of a sliced root (``core.settings.sliced_roots``, proposal 1): the frozen flat section every
    reader sees, which also carries ``slices`` (slice id -> ``FrozenDict`` of that slice's keys, over the same value
    objects). Only ``sliced_roots`` builds one. It copies, thaws and pickles as the flat section (the slices are the
    store's index of it), and ``slices`` cannot be replaced."""

    __slots__ = ("slices",)
    __setattr__ = __delattr__ = _read_only

    @classmethod
    def of(cls, flat: Mapping, slices: "FrozenDict") -> "SlicedSection":
        section = cls(flat)
        object.__setattr__(section, "slices", slices)
        return section


_FROZEN = (FrozenDict, FrozenList, SlicedSection)
_FROZEN_DICTS = (FrozenDict, SlicedSection)
# The type a stored value compares as: a frozen container is its plain kind.
_KIND = {FrozenDict: dict, FrozenList: list, SlicedSection: dict}


def freeze(value: Any) -> Any:
    """``value`` as the store keeps it: every mapping a ``FrozenDict``, every list a ``FrozenList``, a tuple a tuple of
    frozen items. A frozen container is returned as it is (whatever holds one froze it whole)."""
    cls = type(value)
    if cls in _SCALARS or cls in _FROZEN:
        return value
    if isinstance(value, Mapping):
        return FrozenDict({key: freeze(item) for key, item in value.items()})
    if cls is list or isinstance(value, list):
        return FrozenList([freeze(item) for item in value])
    if cls is tuple:
        return tuple(freeze(item) for item in value)
    return deepcopy(value)


def thaw(value: Any) -> Any:
    """A plain deep copy of a stored value, for a caller that changes it."""
    cls = type(value)
    if cls in _SCALARS:
        return value
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, list):
        return [thaw(item) for item in value]
    if cls is tuple:
        return tuple(thaw(item) for item in value)
    return deepcopy(value)


def changed_keys(new: dict, old: dict) -> list:
    """Keys of ``new`` whose values are not the very objects ``old`` holds under them (missing keys included)."""
    return list(compress(new, map(is_not, new.values(), map(old.get, new, repeat(_MISSING)))))


def _changed_indices(new: list | tuple, old: list | tuple) -> list:
    return list(compress(range(len(new)), map(is_not, new, chain(old, repeat(_MISSING)))))


def same_stored_value(a: Any, b: Any) -> bool:
    """Equal and of the same types throughout (``1 == 1.0`` but they are stored differently).

    Objects shared by both sides are skipped without a look inside, so comparing a value with one derived from it
    costs what differs between them.
    """
    if a is b:
        return True
    cls = _KIND.get(type(a), type(a))
    if cls is not _KIND.get(type(b), type(b)):
        return False
    if cls is dict:
        if a.keys() != b.keys():
            return False
        return all(same_stored_value(a[key], b[key]) for key in changed_keys(a, b))
    if cls is list or cls is tuple:
        if len(a) != len(b):
            return False
        return all(same_stored_value(a[i], b[i]) for i in _changed_indices(a, b))
    return a == b


def share_unchanged(old: Any, new: Any) -> Any:
    """A frozen value strictly equal to ``new`` (``same_stored_value``) that holds none of ``new``'s plain containers.

    Every part of ``new`` strictly equal to the matching part of ``old`` is ``old``'s own object (``old`` itself when
    the whole is unchanged); only the containers on a changed path are new, and everything under a new key is a
    fresh copy. Pass ``old`` only when nothing changes it in place (a stored value). Types other than plain JSON
    containers and scalars are deep-copied, as a store write always did.
    """
    if new is old:
        return old if type(old) in _SCALARS or type(old) in _FROZEN or type(old) is tuple else freeze(new)
    cls = _KIND.get(type(new), type(new))
    if cls in _SCALARS:
        return old if type(old) is cls and old == new else new
    old_kind = _KIND.get(type(old), type(old))
    if type(new) in _FROZEN and _KIND[type(new)] is not old_kind:
        return new                      # frozen already and nothing of ``old`` to share: kept as it is
    if cls is dict:
        base = old if old_kind is dict else _EMPTY
        result = dict(new)
        for key in changed_keys(new, base):
            result[key] = share_unchanged(base.get(key, _MISSING), new[key])
        if (base is old and type(old) in _FROZEN_DICTS and result.keys() == old.keys()
                and all(map(is_, result.values(), map(old.get, result)))):
            return old
        return FrozenDict(result)
    if cls is list or cls is tuple:
        base_seq = old if old_kind is cls else ()
        items = list(new)
        for index in _changed_indices(new, base_seq):
            items[index] = share_unchanged(base_seq[index] if index < len(base_seq) else _MISSING, new[index])
        if (base_seq is old and (cls is tuple or type(old) is FrozenList) and len(items) == len(old)
                and all(map(is_, items, old))):
            return old
        return FrozenList(items) if cls is list else tuple(items)
    if isinstance(new, Mapping):
        return freeze(new)
    return deepcopy(new)
