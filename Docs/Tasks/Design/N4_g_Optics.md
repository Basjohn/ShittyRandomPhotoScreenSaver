# N4.g · Sphere impostors, optics and underwater light

EB's shell draws already run through `rendering/native/extruded_bubble_program.py`. Follow
`extruded_bubble_shaders.py::_texts` to `rendering/gl_programs/extruded_bubble_program.py` and the
`scene3d_spheres.py`, `scene3d_optics.py` and `scene3d_water.py` sources before extending a term.

- [ ] For [frost](N6_8_Frost.md) and [lanterns](N4_m_Lights.md), map shell-local hit, normal, thickness,
  view ray and transmitted/reflected light across near shells, clusters, sorted and transparent variants.
  Reuse the shader source and pack generator. Keep derivatives in their legal stages.
- [ ] With `eb_core_check.py`, probe a single sphere, overlapping near/far spheres and a glancing camera
  over asymmetric bright/dark backgrounds. Reverse a normal or change a refraction lookup as a control.
  Check silhouette, occlusion and energy across variant boundaries in motion.
- [ ] Measure additional samples and branch cost with only one effect active, then both off. Require base
  parity and unchanged drift/defocus timing under [shared proof](README.md#shared-proof-for-primitive-sheets).
