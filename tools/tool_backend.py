"""How a tool or a test process starts the Quick backend: the product's own start, with the pipeline caches of its own.

Qt Quick and the native core each keep a pipeline cache file and rewrite it whole when the process ends. The saver's is
small and its own. Every process run from source shared one more, under ``%LOCALAPPDATA%/Python``, which kept the
pipelines of every shader version ever tried: 84 MB by 21 Dec 2026, written to the system SSD again by every single
capture and test process. Tools and tests keep theirs in owner scratch (``.artifacts/scratch``, off the SSDs on the
operator's machine) and start a file afresh once it has outgrown ``MOST_BYTES``.

``tests/test_tool_backend.py`` keeps every tool on this start.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

#: The most a cache file may hold when a process starts; a bigger one is mostly pipelines of shaders that are gone.
MOST_BYTES = 16 * 1024 * 1024


def pipeline_cache_home() -> Path:
    """The tools' pipeline cache directory, made, with any file that has outgrown ``MOST_BYTES`` removed."""
    from tools.artifact_paths import scratch_root

    home = scratch_root("pipeline_cache")
    home.mkdir(parents=True, exist_ok=True)
    for file in home.iterdir():
        try:
            if file.is_file() and file.stat().st_size > MOST_BYTES:
                file.unlink()
        except OSError:             # another process reads or replaces it: the next start gets it
            continue
    return home


def keep_pipelines_in_scratch(core: Any) -> None:
    """``core``'s devices made from now on, and the windows hosted on them, load and save their caches in scratch."""
    if core is not None:
        core.pipeline_cache_directory(pipeline_cache_home())


def take_the_core(folder: Path, salt: int = 0, cores: list | None = None) -> None:
    """For a process that runs the product itself, before it loads its core: the core's files (its caches, and beside them
    the lists of what to prepare ahead) lie in ``folder`` and not in the user's, and ``salt`` makes every shader new to the
    driver. The core goes into ``cores`` once it is loaded."""
    from rendering.native import loader

    checked = loader.checked
    taken = [] if cores is None else cores

    def ours(*args: Any, **kwargs: Any) -> Any:
        core = checked(*args, **kwargs)
        if core not in taken:
            Path(folder).mkdir(parents=True, exist_ok=True)
            core.pipeline_cache_directory(folder)
            if salt:
                core.pipelines.salt(salt)
            taken.append(core)
        return core

    loader.checked = ours


def start_tool_backend(**start: Any) -> Any:
    """``rendering.quick.bootstrap.start_quick_backend`` for a process that is not the product."""
    from rendering.quick import bootstrap

    backend = bootstrap.start_quick_backend(**start)
    keep_pipelines_in_scratch(bootstrap.native_core())
    return backend
