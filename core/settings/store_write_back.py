"""Write a set of stored values back through SettingsManager in one change set (the Settings dialog's Undo/Redo of a
store step, plan L2-e).

``values`` maps store change keys (the exact keys a store observer is handed: a flat key, or ``root.child`` of a
structured root) to the value each must hold again; ``session_changes.ABSENT`` removes the key. The grouping is the
one ``engine.settings_session.revert_session`` uses for its journal (it calls this inside its own change set): one write per structured root (the current root
with each child put back or removed), one per section the manager writes as one transaction, flat keys singly, so a
child written alone is never overwritten by the manager's normalisation of a sibling. Every write goes through the
manager's normal path, so its observers (the session journal) and notices see it like any edit.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from core.settings.session_changes import ABSENT
from core.settings.structured_roots import STRUCTURED_SETTINGS_ROOTS

#: Sections (not structured roots) whose manager write takes a partial mapping as one transaction and keeps the
#: monitor bindings it is given: ``SettingsManager.set("display", {...})``. A child written alone could be overwritten by
#: the manager's own normalisation of a sibling (``display.show_on_monitors`` rewrites ``display.monitor_bindings``).
SECTION_WRITE_ROOTS = frozenset({"display"})


def write_back_store_values(manager, values: Mapping[str, Any]) -> None:
    roots: dict[str, dict[str, Any]] = {}
    sections: dict[str, dict[str, Any]] = {}
    flat: dict[str, Any] = {}
    for key, value in values.items():
        root, _, name = key.partition(".")
        if name and root in STRUCTURED_SETTINGS_ROOTS:
            roots.setdefault(root, {})[name] = value
        elif name and root in SECTION_WRITE_ROOTS and value is not ABSENT:
            sections.setdefault(root, {})[name] = value
        else:
            flat[key] = value
    with manager.change_set():
        for root in sorted(roots):
            current = manager.get(root, None)
            mapping = dict(current) if isinstance(current, Mapping) else {}
            for name, value in roots[root].items():
                if value is ABSENT:
                    mapping.pop(name, None)
                else:
                    mapping[name] = deepcopy(value)
            manager.set(root, mapping)
        for section in sorted(sections):
            manager.set(section, {name: deepcopy(value) for name, value in sections[section].items()})
        for key in sorted(flat):
            if flat[key] is ABSENT:
                manager.remove(key)
            else:
                manager.set(key, deepcopy(flat[key]))


__all__ = ["SECTION_WRITE_ROOTS", "write_back_store_values"]
