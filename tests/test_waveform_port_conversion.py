"""What Waveform's shader texts keep to for the native core (Native_Port_Playbook.md, checklist 16):

- The floor's and the reflection's anisotropy is the shader's taps (``rendering.gl_programs.anisotropic``), the
  samplers at 1x (QRhi's sampler has none).
- Every fragment takes its derivatives before any lane can leave (Vulkan's discard ends the lane, R-210).
- Every ribbon and stray draw counts from vertex 0, its moving first vertex a block member (``uVertexBase``): the
  core's draw is a count (D15 point 6).
"""
from __future__ import annotations

import re


# ------------------------------------------------------------------------------------------------ the anisotropy

def test_the_floor_reads_its_maps_and_the_reflection_through_the_taps():
    from rendering.gl_programs import reflection, waveform_ribbon
    from rendering.gl_programs.anisotropic import ANISOTROPIC_GLSL

    floor = waveform_ribbon.FLOOR_FRAGMENT
    assert floor.count("vec4 srpssAnisotropic(") == 1 and ANISOTROPIC_GLSL in reflection.PLANAR_REFLECTION_UNIFORMS
    for sampler in ("uAlbedo", "uRoughness", "uSlope"):
        # Every read of a map with mips is a tapped read or an explicit level (the 1x1 mean).
        reads = re.findall(rf"(\w+)\(\s*{sampler}\b", floor)
        assert reads and set(reads) <= {"mapRead", "textureLod"}, (sampler, reads)
    column = floor.split("vec3 columnReflection(")[1].split("\n}\n")[0]
    assert "srpssAnisotropic(uReflection" in column and not re.search(r"textureGrad\(\s*uReflection", column)
    # Negative control: the former implicit read is seen.
    assert set(re.findall(r"(\w+)\(\s*uAlbedo\b", "texture(uAlbedo,uv,uHot.w)")) - {"mapRead", "textureLod"}


# ------------------------------------------------------------------------------------------------- the derivatives

def _waveform_fragments() -> dict[str, str]:
    from rendering.gl_programs import ribbon, ribbon_bursts, waveform_atmosphere, waveform_ribbon

    return {"floor": waveform_ribbon.FLOOR_FRAGMENT, "sky": waveform_atmosphere.SKY_FRAGMENT,
            "body": ribbon.RIBBON_BODY_FRAGMENT, "light": ribbon.RIBBON_LIGHT_FRAGMENT,
            "strays": ribbon.RIBBON_COHORT_STRAY_FRAGMENT, "bursts": ribbon_bursts.FRAGMENT}


def test_every_waveform_fragment_takes_its_derivatives_before_any_lane_leaves():
    from tests.test_shader_derivatives import late_derivatives

    for name, source in _waveform_fragments().items():
        assert late_derivatives(source) == [], name
    # Negative control: the floor as it was, the miss discarded before its gradients and map reads.
    floor = _waveform_fragments()["floor"]
    early = floor.replace("    bool hit=floorWorldHit(vWorldPos,groundDepth);\n",
                          "    bool hit=floorWorldHit(vWorldPos,groundDepth);\n    if(!hit)discard;\n", 1)
    assert early != floor and late_derivatives(early)


# ------------------------------------------------------------------------------------------- the draws from vertex 0


def test_every_ribbon_draw_counts_from_vertex_zero():
    from rendering.gl_programs import ribbon

    # The body and both extensions are one draw: consecutive parts, each with its first vertex in the culled strip.
    continuous = ribbon.RIBBON_CONTINUOUS_VERTEX
    for member in ("uDrawCounts", "uDrawBases", "uContinuationBefore", "uContinuationAfter"):
        assert member in continuous, member
    assert "uContinuation;" not in continuous and continuous.count("int vertexId=drawnVertex;") == 2
    # The strays keep one draw with their first vertex in the block.
    assert "int vertexId=srpssVertexIndex+uVertexBase;" in ribbon.RIBBON_COHORT_STRAY_VERTEX
