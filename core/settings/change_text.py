"""The verbose log's text for a settings change: the paths that changed with their old and new values, bounded.

Logging a whole section's before and after (the widgets map, the Visualizer section's ~774 keys) cost the GUI thread
up to ~100 ms per write in the logger's record snapshot, which walks and stringifies every leaf before the writer
thread formats it (SideDefects, the operator's run of 18-19 Dec: an Arrange layout load). The changed paths are what a
reader of the log needs; equal subtrees are skipped by one C-level comparison each.
"""

from __future__ import annotations

import reprlib
from collections.abc import Mapping
from typing import Any

__all__ = ["describe_change"]

_MISSING = object()
_REPR = reprlib.Repr(maxlevel=3, maxdict=8, maxlist=8, maxtuple=8, maxset=8, maxstring=120, maxother=120)


def describe_change(old: Any, new: Any, *, limit: int = 48) -> str:
    """``path: old -> new`` for each changed leaf (at most ``limit``, then a count of the rest); a value that is not a
    mapping on both sides is one leaf. Values are shortened (``reprlib``)."""

    changes: list[str] = []
    more = _collect(old, new, "", changes, limit)
    if not changes:
        return "no change"
    text = "; ".join(changes)
    return f"{text}; +{more} more" if more else text


def _collect(old: Any, new: Any, path: str, out: list[str], limit: int) -> int:
    """Append changed leaves under ``path``; return how many did not fit."""

    if old is new:
        return 0
    if isinstance(old, Mapping) and isinstance(new, Mapping):
        more = 0
        for key in list(old.keys()) + [key for key in new.keys() if key not in old]:
            before, after = old.get(key, _MISSING), new.get(key, _MISSING)
            if before is after:
                continue
            try:
                if before == after:
                    continue
            except Exception:
                pass                                        # an uncomparable value counts as changed
            more += _collect(before, after, f"{path}.{key}" if path else str(key), out, limit)
        return more
    try:
        if old == new:
            return 0
    except Exception:
        pass
    if len(out) >= limit:
        return 1
    out.append(f"{path or '<value>'}: {_text(old)} -> {_text(new)}")
    return 0


def _text(value: Any) -> str:
    if value is _MISSING:
        return "<absent>"
    try:
        return _REPR.repr(value)
    except Exception:
        return f"<{type(value).__name__}>"
