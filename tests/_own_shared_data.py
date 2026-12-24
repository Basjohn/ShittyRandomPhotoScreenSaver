"""``%ProgramData%`` of one test process: a folder of its own, empty when it begins and gone with it."""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path

import psutil


def shared_data_for_this_process(parent: Path) -> Path:
    """A new folder below ``parent``, named after this process. A living process's folder is never touched; whatever
    else lies there was left by one that was killed, and goes."""
    parent.mkdir(parents=True, exist_ok=True)
    for left in parent.iterdir():
        process = left.name.partition("_")[0]
        if not (process.isdigit() and psutil.pid_exists(int(process))):
            shutil.rmtree(left, ignore_errors=True)
    own = Path(tempfile.mkdtemp(prefix=f"{os.getpid()}_", dir=parent))
    atexit.register(shutil.rmtree, own, ignore_errors=True)
    return own
