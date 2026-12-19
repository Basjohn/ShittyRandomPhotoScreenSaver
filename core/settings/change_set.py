"""The logical change set: what one committed revision of the settings store changed.

One committed set of writes is one store revision (``JsonSettingsStore.change_set``). The record of that revision
names the exact canonical keys that changed and the owners those keys belong to (``owner_of``). The owner table is
the one place that decides which stored part belongs to which owner: the owner files (``core.settings.owner_files``)
and the writer's commit (``core.settings.persistence``) both ask it, and the writer commits exactly this set.

Keys are the store's own canonical keys. A structured root (``widgets``, ``ui``, ``transitions``, ``widget_theme``,
``visualizer_custom_presets``) is named by the children of it that changed (``widgets.spotify_visualizer``), found
by identity after the store's structural sharing, so the cost is the number of children and not the size of the
root. Store metadata is named ``metadata.<entry>``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from core.settings.stored_values import changed_keys, same_stored_value
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS

__all__ = [
    "CARVED_LEAVES",
    "CarvedLeaf",
    "MAIN_OWNER",
    "METADATA_PREFIX",
    "TERRAIN_OWNER",
    "VISUALIZER_OWNER",
    "ChangeSet",
    "carved_leaf_values",
    "carved_leaves_differ",
    "is_missing",
    "leaf_at",
    "owner_of",
    "state_change_keys",
    "visualizer_differs_outside_carved",
    "visualizer_values",
]

MAIN_OWNER = "main"
VISUALIZER_OWNER = "visualizer"
TERRAIN_OWNER = "terrain"
METADATA_PREFIX = "metadata."

# The two stored parts the Visualizer owns: its section (a child of the ``widgets`` root) and the Custom cache (its
# own root; ``core.settings.visualizer_presets.VISUALIZER_CUSTOM_STORAGE_KEY`` is the same string, pinned by a test).
_VISUALIZER_PREFIXES = ("widgets.spotify_visualizer", "visualizer_custom_presets")

class CarvedLeaf(tuple):
    """One row of the carved-leaf table: the leaf's path (it is that tuple of names) and ``join_needs_parent``.

    ``join_needs_parent`` False: the join makes any missing container on the path (the Visualizer section holding only
    the sculpt is a valid section). True: the join places the leaf only into a parent that the other payloads already
    hold as a mapping; otherwise the leaf is not joined, no container is made, and the terrain file is owed so its next
    write drops the leaf (a Custom cache entry holding only the terrain is not a valid entry).
    """

    join_needs_parent: bool

    def __new__(cls, path: tuple[str, ...], *, join_needs_parent: bool = False) -> "CarvedLeaf":
        row = super().__new__(cls, path)
        row.join_needs_parent = join_needs_parent
        return row


# The carved leaves: exact leaf paths (nested keys of the store's image) stored in the ``terrain`` owner file instead of
# the Visualizer file. The Shockwave Grid terrain heightmap, in the Visualizer section and in that mode's Custom cache
# entry (``visualizer_custom_presets.<mode>.<key>``, bare keys). Another large leaf is one more row here.
CARVED_LEAVES: tuple[CarvedLeaf, ...] = (
    CarvedLeaf(("widgets", "spotify_visualizer", "shockwave_grid_terrain")),
    CarvedLeaf(("visualizer_custom_presets", "shockwave_grid", "shockwave_grid_terrain"), join_needs_parent=True),
)
_CARVED_KEYS = tuple(".".join(path) for path in CARVED_LEAVES)
_VISUALIZER_PATHS: tuple[tuple[str, ...], ...] = tuple(tuple(prefix.split(".")) for prefix in _VISUALIZER_PREFIXES)


def owner_of(key: str) -> str:
    """The owner of one canonical key: ``terrain`` for a carved leaf (or under one), ``visualizer`` for the rest of the
    Visualizer section and the Custom cache, else ``main``.

    Pure; the bare ``widgets`` root is named only when its value is not a mapping, and belongs to ``main`` (a change
    inside the root is named by its children, so a Visualizer change always carries a ``visualizer`` key). A key that
    contains a carved leaf (the section, the Custom cache) is still the Visualizer's: whether the terrain changed too
    is decided by value (``carved_leaves_differ``), never by the key.
    """
    for carved in _CARVED_KEYS:
        if key == carved or key.startswith(carved + "."):
            return TERRAIN_OWNER
    for prefix in _VISUALIZER_PREFIXES:
        if key == prefix or key.startswith(prefix + "."):
            return VISUALIZER_OWNER
    return MAIN_OWNER


_MISSING: Any = object()


def leaf_at(data: Mapping, path: tuple[str, ...]) -> Any:
    """The value at ``path`` in nested mappings, or the module's ``MISSING`` marker (``is_missing``) when absent."""
    node: Any = data
    for name in path:
        if not isinstance(node, Mapping) or name not in node:
            return _MISSING
        node = node[name]
    return node


def is_missing(value: Any) -> bool:
    return value is _MISSING


def carved_leaf_values(data: Mapping) -> dict[tuple[str, ...], Any]:
    """The carved leaves present in ``data`` (the store's image or a nested snapshot), by path. Values are the stored
    objects, not copies."""
    found = {}
    for path in CARVED_LEAVES:
        value = leaf_at(data, path)
        if value is not _MISSING:
            found[path] = value
    return found


def carved_leaves_differ(old: Mapping[tuple[str, ...], Any], new: Mapping[tuple[str, ...], Any]) -> bool:
    """Whether the carved leaves of two ``carved_leaf_values`` results differ (strictly: ``same_stored_value``)."""
    if old.keys() != new.keys():
        return True
    return not all(same_stored_value(old[path], new[path]) for path in new)


def visualizer_values(data: Mapping) -> dict[tuple[str, ...], Any]:
    """The Visualizer-owned stored parts of ``data`` (the section and the Custom cache) by path; absent ones omitted."""
    found = {}
    for path in _VISUALIZER_PATHS:
        value = leaf_at(data, path)
        if value is not _MISSING:
            found[path] = value
    return found


def _differs_outside_carved(old: Any, new: Any, path: tuple[str, ...]) -> bool:
    if old is new:
        return False
    if not (isinstance(old, dict) and isinstance(new, dict)):       # a stored mapping is a FrozenDict
        return not same_stored_value(old, new)
    names = set(changed_keys(new, old))
    names.update(name for name in old if name not in new)
    for name in names:
        child = path + (name,)
        if child in CARVED_LEAVES:
            continue
        if name in old and name in new:
            if any(carved[:len(child)] == child for carved in CARVED_LEAVES):
                if _differs_outside_carved(old[name], new[name], child):
                    return True
            elif not same_stored_value(old[name], new[name]):
                return True
        else:
            return True
    return False


def visualizer_differs_outside_carved(old: Mapping[tuple[str, ...], Any], new: Mapping[tuple[str, ...], Any]) -> bool:
    """Whether two ``visualizer_values`` results differ anywhere but in the carved leaves (those are the terrain's)."""
    if old.keys() != new.keys():
        return True
    return any(_differs_outside_carved(old[path], new[path], path) for path in new)


@dataclass(frozen=True)
class ChangeSet:
    """One revision's change: ``keys`` (sorted, exact canonical keys) and the ``owners`` they belong to."""

    revision: int
    keys: tuple[str, ...]
    owners: frozenset[str]

    @classmethod
    def of(cls, revision: int, keys: Iterable[str]) -> "ChangeSet":
        ordered = tuple(sorted(set(keys)))
        return cls(revision, ordered, frozenset(owner_of(key) for key in ordered))


def state_change_keys(key: str, old: Any, new: Any) -> list[str]:
    """The canonical keys that differ between ``old`` and ``new`` stored under ``key`` (missing is ``None`` here).

    ``new`` should share its unchanged parts with ``old`` (``share_unchanged``) so the children found by identity
    are the ones that changed. Empty when strictly equal (``same_stored_value``).
    """
    if same_stored_value(old, new):
        return []
    if key not in STRUCTURED_SETTINGS_ROOTS:
        return [key]
    old_map = old if isinstance(old, Mapping) else {}
    new_map = new if isinstance(new, Mapping) else {}
    names = set(changed_keys(dict(new_map), dict(old_map)))
    names.update(name for name in old_map if name not in new_map)
    keys = [f"{key}.{name}" for name in names if not (name in old_map and name in new_map
                                                       and same_stored_value(old_map[name], new_map[name]))]
    if (old is not None and not isinstance(old, Mapping)) or (new is not None and not isinstance(new, Mapping)):
        keys.append(key)
    if not keys:
        # Equal children but unequal wholes cannot happen for mappings; name the root rather than lose the change.
        keys.append(key)
    return keys
