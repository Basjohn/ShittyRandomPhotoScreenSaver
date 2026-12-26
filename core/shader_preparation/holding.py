"""Which running process has a program name's store: NVIDIA's driver gives it to the first one of the name, from its Vulkan
instance on, and any other one meanwhile another, in which nothing is ready and nothing helps later (measured,
``Docs/Tasks/Design/Shader_Preparation.md``, "Two of one name").

So whoever wants to judge what is ready, or to prepare more, first holds the name: a lock of the system's beside the lists,
taken before the instance is made and kept until the process ends, however it ends. Who does not get it does neither, and
draws the same.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core.utils.file_locks import path_key, system_lock

_held: dict[str, Any] = {}


def hold(folder: Path, program: str, *, wait: float = 0.0) -> bool:
    """Whether this process has the name, now or already. One try, answered at once; ``wait`` (seconds) is for whoever saw
    the one that had it end: the system may close its line before its lock."""
    path = _path(folder, program)
    key = path_key(path)
    if key not in _held:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = system_lock(path, wait=wait)
        try:
            lock.__enter__()                    # never left: the process's end does it
        except TimeoutError:
            return False
        _held[key] = lock
    return True


def holds(folder: Path, program: str) -> bool:
    return path_key(_path(folder, program)) in _held


def _path(folder: Path, program: str) -> Path:
    return Path(folder) / f"running-{program}.lock"
