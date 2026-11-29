"""One row order for every native program (Current_Plan.md NF, "One row-order convention again"; ABI 51).

Every program draws its scene top row first, the scene at its bucket's bottom left (``mode_content.cpp`` sceneAnchor),
and the core's composite and defocus gather read it so. No program can declare another row order: the composite step
has no ``scene_rows``, the core has no ``u_scene_rows_up`` member and refuses the key, and no product source names
either.
"""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
_TOKENS = re.compile(r"scene_rows|u_scene_rows_up|sceneRowsUp")
# The product's program declarations, the core that reads them and the core's harness scripts.
_SOURCES = (("rendering", ("*.py",)), ("native/core/src", ("*.cpp", "*.h")),
            ("native/core/shaders", ("*.frag", "*.vert", "*.comp", "*.glsl")), ("native/core/python", ("*.py",)),
            ("widgets/spotify_visualizer/shaders", ("*.frag", "*.vert", "*.glsl")))
# The ABI's changelog keeps its history (entries 40 and 47 name what 51 removed).
_HISTORY = {Path("native/core/src/abi.h")}


def test_a_composite_step_declares_no_row_order():
    from rendering.native.mode import CompositeStep

    assert "scene_rows" not in {f.name for f in dataclasses.fields(CompositeStep)}
    with pytest.raises(TypeError):
        CompositeStep("show", "overlay_glow", "scene.colour", "bloom.glow", scene_rows="up")


def test_the_core_has_no_row_order_member():
    from rendering.native.mode import MODE_CORE_MEMBERS

    assert "u_scene_rows_up" not in MODE_CORE_MEMBERS
    content = (CORE / "src" / "mode_content.cpp").read_text(encoding="utf-8")
    # The composite step's keys are counted, so an undeclared "scene_rows" is refused as an unknown key.
    assert "o.size() != 3 + (withGlow ? 1 : 0) + (withFrame ? 1 : 0) + (withShafts ? 1 : 0)" in content


def test_no_product_source_names_another_row_order():
    found = []
    for folder, patterns in _SOURCES:
        for pattern in patterns:
            for path in sorted((ROOT / folder).rglob(pattern)):
                if path.relative_to(ROOT) in _HISTORY:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                found += [f"{path.relative_to(ROOT)}:{text.count(chr(10), 0, m.start()) + 1}"
                          for m in _TOKENS.finditer(text)]
    assert found == []


def test_the_own_camera_programs_composite_top_first():
    """Waveform's and Extruded Bubble's scenes are drawn from their own OpenGL-form cameras: their vertex stages turn
    the clip top-first into the bucket's bottom-left share (``conventions.srpssTargetClip``) and their fragments read
    their pixel in OpenGL's form from there (``srpssGlFragPixel``)."""
    from rendering.gl_programs.conventions import SRPSS_TARGET_CLIP_GLSL

    clip = SRPSS_TARGET_CLIP_GLSL[SRPSS_TARGET_CLIP_GLSL.index("vec4 srpssTargetClip("):]
    clip = clip[:clip.index("\n}\n")]
    # Placed in the share first, then turned: the share stays at the bucket's bottom left in top-first rows.
    assert clip.index("clip.xy = clip.xy * s + clip.w * (s - 1.0);") < clip.index("clip.y = -clip.y;")
    assert "targetPx.y - p.y" in SRPSS_TARGET_CLIP_GLSL
