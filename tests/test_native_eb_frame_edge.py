"""A bubble's bent view that leaves the frame sees the frame's own broad light there, in every look of the glass
(operator, 21 Dec: Ember Drift's and Indie Gogo's bubbles lost the lens past a straight cut, as Kelp's had at the water
surface). The light is averaged once a frame into a small image (``eb_frame_edge``); no pixel averages it itself."""
from __future__ import annotations

import math

import pytest

from rendering.gl_programs.extruded_bubble_shade_glsl import (EB_FRAME_EDGE_SIZE, EB_FRAME_EDGE_STEP_GLSL, SHADE_GLSL)
from rendering.native import extruded_bubble_program as program, extruded_bubble_shaders as shaders


def _function(text: str, head: str) -> str:
    start = text.index(head)
    return text[start:text.index("\n}\n", start)]


#: Night Water's program, a clear bubble's, and one with the habitat.
VARIANTS = ((2, False, False), (2, False, True), (2, True, True))


@pytest.mark.parametrize("variant", VARIANTS)
def test_the_light_is_drawn_once_after_the_capture_and_every_glass_pass_reads_it(variant):
    built = program.program(variant)
    names = [p.name for p in built["passes"]]
    edge = built["passes"][names.index("frame_edge")]
    assert names.count("frame_edge") == 1 and edge.target == program.FRAME_EDGE
    glass = [p for p in built["passes"] if p.name in shaders.EDGED]
    assert {p.name for p in glass} == set(shaders.CLEAR if variant[2] else shaders.EDGED)
    assert names.index("background") < names.index("frame_edge") < min(names.index(p.name) for p in glass)
    readers = {p.name for p in built["passes"]
               if any(s.texture == f"{program.FRAME_EDGE}.colour" for s in getattr(p, "samplers", ()) or ())}
    assert readers == {p.name for p in glass}
    target = next(t for t in built["targets"] if t.name == program.FRAME_EDGE)
    # Its size is the lattice's, the same for every card: nothing to resize with one.
    assert target.size == EB_FRAME_EDGE_SIZE and target.allocation == "exact" and target.samples == 1


def test_the_packs_that_trace_glass_read_it_and_no_other():
    files = shaders.shader_files()
    readers = {name for name, text in files.items() if "#define EB_FRAME_EDGE\n" in text}
    looks = {p: ("", "_clear", *(["_clear_ledge"] if p in shaders.LEDGE else []), *(["_clear_frost"] if p in shaders.FROSTED else [])) for p in shaders.CLEAR}
    expected = {f"eb_{p}{look}{lit}{kind}.frag" for p in shaders.CLEAR for look in looks[p] for lit in ("", "_lanterns") for kind in ("", "_sorted")}
    assert readers == expected | {f"eb_{p}{lit}.frag" for p in ("near", "near_clusters") for lit in ("", "_lanterns")}


@pytest.mark.parametrize("frame", [(3840, 2160), (3812, 2132), (5120, 1440), (7680, 1080), (1080, 1920), (300, 200)])
def test_the_lattice_holds_every_point_a_glass_pixel_reads(frame):
    assert "max(size.y / 20.0, size.x / 70.0)" in EB_FRAME_EDGE_STEP_GLSL
    step = max(frame[1] / 20.0, frame[0] / 70.0)
    for length, held in zip(frame, EB_FRAME_EDGE_SIZE):
        # ``pastFrame``: the nearest lattice point of the farthest place it asks for, and the one beyond it.
        farthest = max(length / step - 0.55, 0.55)
        assert math.floor(farthest + 0.5) + 1 <= held - 1
        assert math.floor(0.55 + 0.5) - 1 >= 0


def test_both_looks_fall_back_to_it_wherever_the_view_leaves_the_frame():
    clear, first = _function(SHADE_GLSL, "vec4 clearGlass("), _function(SHADE_GLSL, "vec4 shadeBubbleRay(")
    # The clear glass: by what is missing alone. The Kelp fix asked first whether the pixel looked at the water surface,
    # so every other view kept its cut.
    assert "missing = (1.0 - trust) * lens;" in clear and "if (missing > 0.0) {" in clear
    assert "pastFrame(toView, px)" in clear and "uSurfaceY" not in clear
    # The traced look finds it once a pixel, and anew for each bubble of a cluster.
    assert "if (behind.a < 1.0 && !pastKnown) {" in first and first.count("pastFrame(") == 1
    assert "pastKnown = false;" in _function(SHADE_GLSL, "vec4 shadeBubble(")


def test_a_clear_pixel_looks_at_the_frame_once():
    """Its 48 looks serve both the view and what the frame's edge leaves of it; the broad light is nine reads."""
    clear, past = _function(SHADE_GLSL, "vec4 clearGlass("), _function(SHADE_GLSL, "vec3 pastFrame(")
    assert clear.count("i < 48; ++i") == 1 and clear.count("textureLod(uBackground") == 2   # and the pixel's own water
    assert "uBackground" not in past
    assert past.count("texelFetch(uFrameEdge") == 1


def test_no_look_through_the_glass_lands_past_the_frame():
    """The capture is a little larger than the frame, and what lies past the frame in it is empty."""
    first, clear = _function(SHADE_GLSL, "vec4 behindAt("), _function(SHADE_GLSL, "vec4 clearGlass(")
    assert "px = clamp(px, vec2(0.5), uFrameSize - 0.5);" in first
    # Each of its points is a pair of looks half a tap either way: the pair's own place keeps both inside.
    assert "clamp(px + vec2(cos(a), sin(a)) * r, vec2(0.5 + 0.5 * tap), uFrameSize - 0.5 - 0.5 * tap);" in first
    assert first.count("(at + vec2(-0.5, -0.5) * tap)") == first.count("(at + vec2(0.5, 0.5) * tap)") == 1
    assert "textureLod(uBackground, clamp(look, vec2(0.5), uFrameSize - 0.5) / uTargetSize, 0.0)" in clear
