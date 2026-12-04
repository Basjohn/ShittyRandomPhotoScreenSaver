"""The logical change set: what one committed revision of the settings store changed.

One committed set of writes is one store revision (``JsonSettingsStore.change_set``). The record of that revision
names the exact canonical keys that changed and the owners those keys belong to (``owner_of``). The owner table is
the one place that decides which stored part belongs to which owner; the file layout does not read it yet (the
profile is still one ``settings_v2.json``), it exists so the owner-scoped persistence slice commits exactly this set.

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
    "MAIN_OWNER",
    "METADATA_PREFIX",
    "VISUALIZER_OWNER",
    "ChangeSet",
    "owner_of",
    "state_change_keys",
]

MAIN_OWNER = "main"
VISUALIZER_OWNER = "visualizer"
METADATA_PREFIX = "metadata."

# The two stored parts the Visualizer owns: its section (a child of the ``widgets`` root) and the Custom cache (its
# own root; ``core.settings.visualizer_presets.VISUALIZER_CUSTOM_STORAGE_KEY`` is the same string, pinned by a test).
_VISUALIZER_PREFIXES = ("widgets.spotify_visualizer", "visualizer_custom_presets")


def owner_of(key: str) -> str:
    """The owner of one canonical key: ``visualizer`` for the Visualizer section and the Custom cache, else ``main``.

    Pure; the bare ``widgets`` root is named only when its value is not a mapping, and belongs to ``main`` (a change
    inside the root is named by its children, so a Visualizer change always carries a ``visualizer`` key).
    """
    for prefix in _VISUALIZER_PREFIXES:
        if key == prefix or key.startswith(prefix + "."):
            return VISUALIZER_OWNER
    return MAIN_OWNER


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
