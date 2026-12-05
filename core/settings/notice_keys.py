"""Which store change notices can change a stored value (listeners that read leaves, not a root).

A notice names the key that changed (``widgets.spotify_visualizer.<leaf>`` for one leaf, ``widgets.global`` for a
section, ``widgets`` for a whole root, ``*`` for a reset or import). A listener that shows one stored leaf is told
by :func:`notice_touches` whether the notice can have changed that leaf, so it reads that leaf (never the root) and
only when it can.
"""
from __future__ import annotations


def notice_touches(notice_key: object, leaf_key: str) -> bool:
    """Whether a change notice for ``notice_key`` can change the stored value at dotted ``leaf_key``: the notice is
    for the leaf itself, for a section or root above it, or for everything (``*``)."""
    key = str(notice_key or "")
    return key == "*" or key == leaf_key or leaf_key.startswith(key + ".")


__all__ = ["notice_touches"]
