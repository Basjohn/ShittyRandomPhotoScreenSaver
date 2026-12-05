"""Which store keys a Settings session's close must act on.

The Dashboard keeps its display runtime alive while Settings is open (``engine/settings_session.py``). At close the
runtime is rebuilt only if a key changed that something outside the Settings window reads. The ``ui`` bucket is
dialog state (the remembered tab, the window geometry, bucket open/closed states, the Settings theme and borders): per
``Docs/Future_Work/Live_Settings_L0_Impact_Map.md`` it is read by the Settings dialog, the Studio and onboarding only,
and a search of ``engine``, ``rendering`` and ``widgets`` finds no runtime reader. A new bucket enters this list only
with the same evidence; every other key counts, so an unknown key can only cause a rebuild, never skip one.
"""
from __future__ import annotations

from collections.abc import Iterable

#: Top-level store keys that only dialog windows read. ``ui`` is the whole list today.
NO_RUNTIME_CONSUMER_ROOTS = frozenset({"ui"})


def has_runtime_consumer(key: str) -> bool:
    """Whether a store key (``ui.dialog_geometry.width``, ``widgets.clock.enabled``, ``ui``) can change what runs."""
    root = str(key).split(".", 1)[0]
    return root not in NO_RUNTIME_CONSUMER_ROOTS


def keys_needing_runtime_rebuild(keys: Iterable[str]) -> list[str]:
    """The sorted keys of ``keys`` that have a runtime consumer (empty: nothing to rebuild)."""
    return sorted({str(key) for key in keys if has_runtime_consumer(str(key))})
