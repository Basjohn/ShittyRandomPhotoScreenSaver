"""The preparer's process as the product runs it (``prepare_shaders.serve``), with a core that only takes time
(``tests/test_shader_preparer.py``, ``tests/test_shaders_ahead.py``).

    FOLDER compile MS COUNT    compiles COUNT entries of MS milliseconds, and says its PID and each before it does
    FOLDER deadly              the driver takes the process with it at the second entry
    FOLDER slow                its Vulkan instance takes a minute
    FOLDER hold                takes the program's name, says whether it has it, and keeps it until its input ends
    FOLDER parent READY        starts the first one under a ``WorkerTree``, says its PID in READY and dies at once
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEVICE = {"backend": "vulkan", "device_name": "a card", "vendor_id": 1, "device_id": 2, "driver_version": 1}


def entries(count: int, ms: float = 500.0) -> list:
    import hashlib

    from core.shader_preparation.lists import Entry

    recipes = [f"recipe {number}".encode() for number in range(count)]
    return [Entry(hashlib.blake2b(recipe, digest_size=32).digest(), recipe, (), (), ms) for recipe in recipes]


def said(line: str) -> tuple[int, str] | None:
    """(PID, recipe) of a compile that begins; None for what the product's own lines say."""
    pid, _, recipe = line.strip().partition(" ")
    return (int(pid), recipe) if pid.isdigit() else None


def core_of(folder: Path, compile_one, instance=lambda: {"ok": True}):
    """What the preparer needs of the native core. Its lists lie in ``folder``."""
    pipelines = SimpleNamespace(core_shader_names=dict,
                                preparer=lambda: nullcontext(SimpleNamespace(head=DEVICE, prepare=compile_one)))
    return SimpleNamespace(pipelines=pipelines, pipeline_cache_directory=lambda: str(folder.parent),
                           vulkan_instance=instance, destroy_vulkan_instance=lambda: None)


def main(argv: list[str]) -> int:
    from core import process_end
    from core.process.worker_lifetime import WorkerTree, die_with_parent
    from core.shader_preparation import holding, lists
    from core.shader_preparation.order import Order
    from core.shader_preparation.preparer import COUNT
    from rendering.native import prepare_shaders

    only_count = COUNT in argv
    folder, what, *rest = [each for each in argv if each != COUNT]
    if what == "parent":
        child = subprocess.Popen([sys.executable, __file__, folder, "compile", "400", "500"], stdout=subprocess.PIPE,
                                 text=True)
        tree = WorkerTree()
        tree.adopt(child.pid)
        first = next(filter(None, map(said, child.stdout)))                     # once it compiles
        Path(rest[0]).write_text(str(first[0]), encoding="utf-8")
        os._exit(0)
    die_with_parent()
    if what == "hold":
        print(holding.hold(Path(folder), "python.exe"), flush=True)
        sys.stdin.read()
        return 0
    ms, count = (float(rest[0]), int(rest[1])) if what == "compile" else (10.0, 5)

    def compile_one(listed):
        if what == "deadly" and listed.recipe == b"recipe 1":
            process_end.end_now(5)
        print(os.getpid(), listed.recipe.decode(), flush=True)
        time.sleep(ms / 1000.0)
        return SimpleNamespace(state="made", ms=ms, why="")

    def instance():
        if what == "slow":
            time.sleep(60.0)
        return {"ok": True}

    lists.shipped = lambda: {entry.key: entry for entry in entries(count)}
    return prepare_shaders.serve(core_of(Path(folder), compile_one, instance), "python.exe", Order(),
                                 logging.getLogger(__name__), only_count=only_count)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
