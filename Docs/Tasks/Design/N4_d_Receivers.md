# N4.d · Planar reflection, probe and wet receivers

## Summary

The checklist for planar reflection, the probe and wet receivers. It reuses Waveform's mipped mirror and Extruded
Bubble's six-face probe, closes missing evidence first, then adds an optional floor-space wet mask. It also carries the
Rain-Slick Floor, Probe Room and Shoreline proof-preset compositions.

## Index

- [Scope and status](#scope-and-status)
- [Rain-Slick Floor](#rain-slick-floor)
- [Views to reproduce](#views-to-reproduce)

## Scope and status

[Rain-Slick Floor concept](Mockups.md#rain-slick-floor) · [Probe Room](Mockups.md#extruded-bubble-studies) ·
[Shoreline](Mockups.md#neon-lake-studies)

**Reuse** Waveform's mipped mirror in `rendering/quick/visualizer/native_route.py::waveform_program`,
`rendering/quick/scene3d/waveform_plan.py::floor_values` and EB's six-face probe in
`rendering/native/extruded_bubble_program.py` with `native/core/src/cube_prefilter.cpp`.
[Playbook E13/E14](../../Guides/Native_Port_Playbook.md#pb-e13) owns the coordinate and filter rules.

- [ ] Close missing evidence first. Sweep a coloured strip across the plane, clip the wrong half and check
  reversed winding, grazing angles, receiver UV from the main clip position and Y orientation. Resize across
  allocation boundaries, refuse an invalid target and ensure no stale mirror survives.
  `waveform_check.py` holds only the `item` round now, so these scenes are new harness work.
- [ ] For probe changes, run `eb_core_check.py --rounds probe` on both backends. Read every face and mip,
  check seam rays, swapped faces and a deliberately wrong roughness chain. Keep cone prefiltering for cubes.
- [ ] Add an optional floor-space wet mask and continuous film, roughness and normal terms at the receiver.
  Separate fixed seeded geography from time-varying disturbance. Invalidate static data only on its real
  dependencies. Exercise reflection-strength and roughness extremes, dry edges and sharp pools. Share only
  relevant optical terms with N6.1 and N6.8. Neon Lake keeps its analytic basin reflection.

## Rain-Slick Floor

- [ ] Implement the [demonstration controls and review](README.md#shared-proof-for-primitive-sheets) for wet/dry
  material, placement, quality and independent sustained/transient breakup. Prove moving ribbons change their
  reflections while puddles stay fixed through pan and music. Reject sliding highlights, black mirror patches
  and lost dry texture. Compare cache rebuilds, mirror bandwidth and total cost with the dry reference.

## Views to reproduce

- [ ] **[Rain-Slick Floor](Plates/Rain_Slick_Floor.jpg).** Aim Camera Position low along two ribbons.
  Push Ribbon Separation and Depth Bending to reveal successive arcs. Use lime and violet Gradient Nodes,
  dark Surface Tint and short Streak Length. Tune Wetness and Reflectivity before adding the missing
  patch mask to `floor_values` and the floor shader. Orbit and mute only the mask to isolate fixed dry edges.
- [ ] **[Probe Room · lower left](Plates/EB_Studies.jpg).** Use Deep Light, dark Depth Colour, a warm
  Light Colour, sparse Large Bubbles and close Focus. Raise Lit Glass while restraining Sparkle. Follow
  one warm source through EB's existing probe and prefilter. Remove it and inspect the curved highlight
  across mips. Change the probe only if a stale face or incorrect roughness is demonstrated.
- [ ] **[Shoreline · middle](Plates/Lake_Studies.jpg).** Sculpt a single offset blue summit with Contour
  Lines against a dark sky. Use Water Reflection and gentle Wave Height. Check the existing analytic path
  in `rendering/native/shockwave_grid_shaders.py` before feeding in N6.1 normals. Zero Water Reflection,
  then restore it. The distorted inverted summit must disappear and return without moving the bank.
