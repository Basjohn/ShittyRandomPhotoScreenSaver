"""The preparer's process with a driver that only takes time (``tests/test_shader_preparer.py``).

    FOLDER compile MS COUNT    compiles COUNT entries of MS milliseconds, says each, and ends as the product's does
    FOLDER deadly              the driver takes the process with it at the second entry
    FOLDER parent READY        starts the first one under a ``WorkerTree``, says its PID in READY and dies at once
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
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


def main(argv: list[str]) -> int:
    from core import process_end
    from core.process.worker_lifetime import WorkerTree, die_with_parent
    from core.shader_preparation import ending
    from core.shader_preparation.lists import Store
    from core.shader_preparation.preparer import Preparation
    from core.shader_preparation.shader_index import ShaderIndex

    folder, what, *rest = argv
    if what == "parent":
        child = subprocess.Popen([sys.executable, __file__, folder, "compile", "400", "500"], stdout=subprocess.PIPE)
        tree = WorkerTree()
        tree.adopt(child.pid)
        first = child.stdout.readline().decode().strip()                # its PID, once it compiles
        Path(rest[0]).write_text(first, encoding="utf-8")
        os._exit(0)
    die_with_parent()
    ms, count = (10.0, 5) if what == "deadly" else (float(rest[0]), int(rest[1]))

    def compile_one(listed):
        if what == "deadly" and listed.recipe == b"recipe 1":
            process_end.end_now(5)
        print(os.getpid(), listed.recipe.decode(), flush=True)
        time.sleep(ms / 1000.0)
        return SimpleNamespace(state="made", ms=ms, why="")

    store = Store(Path(folder), "python.exe")
    preparation = Preparation(SimpleNamespace(head=DEVICE, prepare=compile_one), store, ShaderIndex({}))

    def told() -> None:
        preparation.told_to_end()
        process_end.end_now(0)

    if not ending.listen(store.folder, told):
        return 7
    preparation.run(entries(count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
