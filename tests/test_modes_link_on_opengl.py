"""R-255: every Visualizer mode OpenGL has can be drawn there. OpenGL is the fallback nobody looks at, and one program it
refuses empties the whole card: Waveform had none there from 22 to 24 December while every picture of it was Vulkan's.

- Every program of every such mode at its default settings is linked by the driver, by the core's own OpenGL warmer in a
  child process (``native_gl_warm_child.py``, ``modes``): no window, no picture. Control in the same child: a vertex stage
  with another mode's fragment stage is reported as refused.
- No vertex and fragment pack of a mode number two different blocks alike, whatever variant pairs them: the baked texts.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import pytest

from tests.test_native_eb_shaders import _gl_globals


def _numbered(pack: bytes) -> dict[str, str]:
    """The blocks a pack's OpenGL texts name by a number alone (they had no instance name), and their types."""
    return {name: kind for name, kind in _gl_globals(pack).items() if re.fullmatch(r"\d+:_\d+", name)}


def _alike(vertices: dict[str, dict], fragments: dict[str, dict]) -> list[str]:
    return sorted(f"{v} + {f}: {name} is {kind} and {those[name]}" for v, these in vertices.items()
                  for f, those in fragments.items() for name, kind in these.items() if those.get(name, kind) != kind)


def test_no_two_stages_of_a_mode_number_two_blocks_alike():
    pytest.importorskip("PySide6")
    from widgets.spotify_visualizer import shaders

    root = Path(shaders.__file__).resolve().parent
    modes: dict[str, tuple[dict, dict]] = defaultdict(lambda: ({}, {}))
    for path in root.rglob("*.qsb"):
        stage = (".vert.qsb", ".frag.qsb").index(path.name[-9:]) if path.name.endswith((".vert.qsb", ".frag.qsb")) else None
        if stage is None:
            continue
        mode = path.parent.name if path.parent != root else re.match(r"[a-z]+", path.name).group(0)
        modes[mode][stage][path.name] = _numbered(path.read_bytes())
    assert len(modes) > 5
    assert not [line for vertices, fragments in modes.values() for line in _alike(vertices, fragments)], (
        "give these blocks an instance name (extruded_bubble_shaders.instance_name, R-255)")
    # Control: Waveform's cloth_mirror as it was baked on 22 December.
    was = ({"cloth_mirror.vert": {"460:_19": "SrpssConventions"}}, {"cloth_mirror.frag": {"460:_19": "WaveformClothMirror"}})
    assert _alike(*was) == ["cloth_mirror.vert + cloth_mirror.frag: 460:_19 is SrpssConventions and WaveformClothMirror"]


def test_every_program_of_every_mode_links_on_opengl():
    from core.settings.visualizer_mode_registry import is_mode_available_on_backend, iter_visualizer_mode_descriptors
    from tests.test_native_gl_warm import _child

    found = _child("modes")
    expected = {d.mode_id for d in iter_visualizer_mode_descriptors() if is_mode_available_on_backend(d.mode_id, "opengl")}
    assert set(found["modes"]) == expected == {name.split("/")[0] for name in found["linked"]}
    assert found["refused"]
    assert not [name for name, ok in found["linked"].items() if not ok]
