# N4.d · Planar reflection, probe and wet receivers

**Reuse** Waveform's mipped mirror in `rendering/quick/visualizer/native_route.py::waveform_program`,
`rendering/quick/scene3d/waveform_plan.py::floor_values` and EB's six-face probe in
`rendering/native/extruded_bubble_program.py` with `native/core/src/cube_prefilter.cpp`.
[Playbook E13/E14](../../Guides/Native_Port_Playbook.md#pb-e13) owns the coordinate and filter rules.

- [ ] Close missing evidence first. Sweep a coloured strip across the plane, clip the wrong half and check
  reversed winding, grazing angles, receiver UV from the main clip position and Y orientation. Resize across
  allocation boundaries, refuse an invalid target and ensure no stale mirror survives. Use `waveform_check.py`.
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
