# N4.g · Sphere impostors, optics and underwater light

## Summary

The checklist for Extruded Bubble's sphere impostors, optics and underwater light, shared by the frost and lantern work.
It maps shell-local terms across shell variants, probes single and overlapping spheres with negative controls, and
measures cost per effect. It also carries the Glass Choir proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [Glass Choir · upper right](#glass-choir--upper-right)

## Scope and status

[Glass Choir concept](Mockups.md#extruded-bubble-studies) · [Abyssal Lanterns](Mockups.md#abyssal-lanterns)

EB's shell draws already run through `rendering/native/extruded_bubble_program.py`. Follow
`extruded_bubble_shaders.py::_texts` to `rendering/gl_programs/extruded_bubble_program.py` (the assembler; its GLSL
bodies are in `extruded_bubble_{water,shade,glass,populations}_glsl.py`) and the `scene3d_spheres.py`,
`scene3d_optics.py` and `scene3d_water.py` sources before extending a term.

- [ ] For [frost](N6_8_Frost.md) and [lanterns](N4_m_Lights.md), map shell-local hit, normal, thickness,
  view ray and transmitted/reflected light across near shells, clusters, sorted and transparent variants.
  Reuse the shader source and pack generator. Keep derivatives in their legal stages.
- [ ] With `eb_core_check.py`, probe a single sphere, overlapping near/far spheres and a glancing camera
  over asymmetric bright/dark backgrounds. Reverse a normal or change a refraction lookup as a control.
  Check silhouette, occlusion and energy across variant boundaries in motion.
- [ ] Measure additional samples and branch cost with only one effect active, then both off. Require base
  parity and unchanged drift/defocus timing under [shared proof](README.md#shared-proof-for-primitive-sheets).

## [Glass Choir · upper right](Plates/EB_Studies.jpg)

- [ ] Frame separated near and far shells with Bubble Spread, Large Size and Size Variety. Aim a bright
  oblique beam across dark Depth Colour. Raise Clarity and reduce Rim Glow to see stripe distortion.
  Use a striped input in the harness if the natural shaft pattern is too diffuse for a precise comparison.
- [ ] Trace the same stripe through `scene3d_optics.py` on each shell. Disable refraction in the harness
  and verify the stripe straightens. Preserve the current optical model unless a specific error remains.
  [Lanterns](N4_m_Lights.md) adds moving local illumination separately.
