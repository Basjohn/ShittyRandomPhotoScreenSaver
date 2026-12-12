# N4.m · Bounded soft-light array

**Harness first.** `rendering/gl_programs/lighting.py::SOFT_LIGHT_GLSL` is the lab reference for unshadowed
irradiance from up to 96 sources. Preserve squared radius, integrated RGB flux and the regularised distance term.

- [ ] Convert the loose arrays to the production pass-block layout using existing packing and reflection.
  Verify vec3 stride, shader offsets, total range and active count through `native/core/src/program_blocks.cpp`.
  Refuse invalid counts and non-finite inputs. Check zero, one, last slot and full capacity on both APIs.
- [ ] Compare a receiver grid to a CPU calculation for facing, grazing, back-facing, coincident and distant
  lights. Change one radius and poison unused entries. Measure block traffic and fragment cost by count,
  deriving quality caps before enabling any scene.

## Abyssal Lanterns

- [ ] Add stable drifting colony identities to EB's scene, using [N4.c](N4_c_Populations.md) only if justified.
  Couple local emission to [actual bubble shading](N4_g_Optics.md). Treat reflection and transmission separately
  from diffuse irradiance. Test near versus far shells, moving highlights and energy under overlapping clusters.
- [ ] Expose grouping, placement, movement, colour, radius, falloff, receiver and quality controls plus
  independent sustained phrase travel and selected transient pulses with recovery. Reject scene-wide exposure
  or stationary overlay light. Require [Studio, motion and performance review](README.md#shared-proof-for-primitive-sheets).
