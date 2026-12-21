# N4.m · Bounded soft-light array

## Summary

The checklist for a bounded soft-light array of up to 96 sources. It is harness first: move the loose arrays into a
storage buffer the core fills, compare against a CPU calculation, and derive quality caps by measured cost. The Abyssal
Lanterns scene then drives it in Extruded Bubble.

## Index

- [Scope and status](#scope-and-status)
- [Abyssal Lanterns](#abyssal-lanterns)
- [Abyssal Lanterns lighting study](#abyssal-lanterns-lighting-study)

## Scope and status

[Abyssal Lanterns concept](Mockups.md#abyssal-lanterns)

**Harness first.** `rendering/gl_programs/lighting.py::SOFT_LIGHT_GLSL` is the lab reference for unshadowed
irradiance from up to 96 sources. Preserve squared radius, integrated RGB flux and the regularised distance term.

- [ ] Move the loose arrays into a storage buffer. A scene's lights are placed and moved by a compute entry ([native
  core first](../../Guardrails.md#non-negotiable-boundaries)); Python sends the few numbers that drive them, never a
  list of lights. Verify stride, offsets, total range and active count. Refuse invalid counts and non-finite inputs.
  Check zero, one, last slot and full capacity on Vulkan.
- [ ] Compare a receiver grid to a CPU calculation for facing, grazing, back-facing, coincident and distant
  lights. Change one radius and poison unused entries. Measure block traffic and fragment cost by count,
  deriving quality caps before enabling any scene.

## Abyssal Lanterns

- [ ] Add stable drifting colony identities to EB's scene, grown and moved in the core from a seed and the stream's
  clock, using [N4.c](N4_c_Populations.md) only if justified. Couple local emission to [actual bubble
  shading](N4_g_Optics.md). Treat reflection and transmission separately from diffuse irradiance. Test near versus far
  shells, moving highlights and energy under overlapping clusters.
- [ ] Expose grouping, placement, movement, colour, radius, falloff and receiver controls plus independent
  sustained phrase travel and selected transient pulses with recovery. Reject scene-wide exposure or stationary overlay
  light. Require [Studio, motion and performance review](README.md#shared-proof-for-primitive-sheets).

## [Abyssal Lanterns lighting study](Plates/Abyssal_Lanterns.jpg)

- [ ] Start with dark Water Colour and Depth Colour, restrained Surface Brightness, a few large doublets
  and separate bead streams. Reduce broad Rim Glow and Particle Glow so local light remains identifiable.
- [ ] Carry one warm colony near a shell and smaller cool groups farther back. Their compute entry writes world
      positions, radii and flux into the light buffer `rendering/native/extruded_bubble_program.py` declares. In the
      shell shader mute only that buffer. Compare the adjacent rim and a distant shell while the visible emitters keep
      moving.
