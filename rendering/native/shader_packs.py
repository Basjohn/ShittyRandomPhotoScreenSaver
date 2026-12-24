"""Baked shader packs (``.qsb``), read from disk once per file version.

A program build runs on the GUI thread when a preset or mode click applies its presentation; each mode's ``pack`` used
to resolve its own path (a ``realpath`` per call) and read the file every time (the operator's run, 18 Dec: a 109 ms
GUI stall inside Neon Lake's ``pack`` -> ``read_bytes``). The repository root is resolved once; a pack's bytes are kept
with its size and modification time, so the next build costs one ``stat`` and a rebaked pack is read again.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

#: The checkout (or frozen build) root the pack folders hang from, resolved once.
ROOT = Path(__file__).resolve().parents[2]

_PACKS: dict[Path, tuple[tuple[int, int], bytes]] = {}
_LOCK = threading.Lock()


def read_pack(path: Path, missing: str) -> bytes:
    """``path``'s bytes, from memory while its size and modification time are the ones read; ``missing`` is the
    message's remedy when the file does not exist."""
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        raise FileNotFoundError(f"{path.name} is missing: {missing}") from None
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _LOCK:
        known = _PACKS.get(path)
    if known is not None and known[0] == stamp:
        return known[1]
    data = path.read_bytes()
    with _LOCK:
        _PACKS[path] = (stamp, data)
    return data


def kept(path: Path) -> bool:
    """Whether ``path`` was read before (a warm-up's question: no file is touched)."""
    with _LOCK:
        return path in _PACKS


def folder_pack(folder: tuple[str, ...], name: str, missing: str) -> bytes:
    """``<name>.qsb`` of a pack folder under ``ROOT`` (``read_pack``)."""
    return read_pack(ROOT.joinpath(*folder, f"{name}.qsb"), missing)


__all__ = ["ROOT", "folder_pack", "kept", "read_pack"]
