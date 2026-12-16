# N4.e · Authored heightfields and refined meshes

## Summary

The checklist for Neon Lake's authored heightfields and refined meshes. It traces the existing base, delta, reach and
refinement path, checks any new discrete field format on both graphics APIs, and measures construction and steady cost.
It also carries the Contour Map proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [Contour Map · bottom](#contour-map--bottom)

## Scope and status

[Contour Map concept](Mockups.md#neon-lake-studies) · [Rainfall Echo](Mockups.md#rainfall-echo)

**Neon Lake already has a native basin.** Start at `rendering/native/shockwave_grid_program.py::meshes`,
`resources`, `shockwave_grid_values.py::terrain_textures` and `shockwave_grid_shaders.py`.
Separate first-entry preparation in the optimisation plan from the grid reuse needed by [N6.1](N6_1_Surface.md).

- [ ] Trace authored base, delta, painted reach and refinement through resource keys, vertex sampling and
  mirrored passes. Preserve the current linear terrain sampler's format requirements. For a new discrete
  field use a supported R16F/R32F format, vertex-stage visibility and explicit texelFetch. Prove compute-write
  to vertex-read ordering on both APIs before sharing a grid.
- [ ] Add a synthetic ramp, corner spike and cross-tile brush stroke to `float_texture_check.py` (it has none). Check
  refinement boundaries, normals, edges, reflections and shoreline from above and grazing poses. Reverse an
  axis or omit the delta to show the check fails. Reject unsupported formats before drawing.
- [ ] Measure cold construction, retained bytes, uploads and steady draw cost. A camera orbit must not recreate
  unchanged terrain. Keep authored terrain independent of mutable water state. Apply [shared
  proof](README.md#shared-proof-for-primitive-sheets).

## [Contour Map · bottom](Plates/Lake_Studies.jpg)

- [ ] Carve opposing rounded shoulders in the terrain editor to form a narrow S-shaped channel. Raise
  the view, darken Water Colour, tune Contour Lines and Shore Glow and leave terrain reaction off.
- [ ] Use the existing `meshes` and `terrain_textures` path. Sweep Surface Detail and Terrain Detail,
  watching each inside bend for cracks and stray water. Only extend sampling if the authored land mask
  and refined bank demonstrably disagree. Reuse the proven coordinates in [Rainfall Echo](N6_1_Surface.md).
