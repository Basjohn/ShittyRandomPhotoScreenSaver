"""Where a Visualizer mode's own drawing lives, for the tests that read its source text."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: Modes not named after their file, and the modes that began on the native core and have no Python renderer.
_ELSEWHERE = {
    "sphere": "rendering/quick/visualizer/implementations/sphere_voxel.py",
    "concrete_rain": "rendering/native/concrete_rain_values.py",
}


def mode_source_path(mode_id: str) -> Path:
    return ROOT / _ELSEWHERE.get(mode_id, f"rendering/quick/visualizer/implementations/{mode_id}.py")
