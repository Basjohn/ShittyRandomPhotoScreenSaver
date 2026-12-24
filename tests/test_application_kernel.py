"""The application kernel by itself: no engine, no display (``Docs/Architecture/Application_Kernel.md``)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# What only a screensaver needs: displays, pictures, their sources, transitions, and the picture workers.
PICTURE_HALF = (
    "engine.screensaver_engine", "engine.engine_lifecycle", "engine.display_manager", "engine.image", "sources",
    "core.sources", "core.process.workers", "rendering.quick", "rendering.transition", "transitions", "utils.image",
    "widgets.spotify_visualizer", "PySide6.QtQuick",
)

_WHAT_IS_LOADED = """
import sys
half = {half!r}
def loaded():
    return sorted(name for name in sys.modules if name.startswith(half))
"""


def _picture_half_loaded_by(code: str) -> str:
    """Runs ``code`` in a fresh process; what it prints."""
    run = subprocess.run([sys.executable, "-c", _WHAT_IS_LOADED.format(half=PICTURE_HALF) + code], cwd=ROOT,
                         capture_output=True, text=True, timeout=120,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def test_importing_the_kernel_loads_no_display_picture_source_or_transition():
    assert _picture_half_loaded_by("import engine.application_kernel; print(loaded())") == "[]"


def test_the_engine_does_load_them():
    """What the check above looks for exists under these names."""
    loaded = _picture_half_loaded_by("import engine.screensaver_engine; print(loaded())")
    for name in ("engine.display_manager", "engine.image_queue", "sources", "core.process.workers", "rendering.quick",
                 "rendering.transition_registry", "utils.image_cache"):
        assert f"'{name}'" in loaded
