# N6.3 · Advected smoke and haze

**Step 10.** Build on [fog](N4_f1_Fog.md) and [reduced detail](N4_f2_Reduced.md). Keep evolving world
density separate from the view-dependent integrated fog. Use `rendering/native/mode.py` compute/storage
declarations and `native/core/src/compute_passes.cpp`.

- [ ] Specify bounded world volume, injection radius, velocity and density units, lifetime, diffusion,
  buoyancy and dissipation. Advance read/write volumes on the host clock. Clamp edge samples, bound substeps
  and prove a repeated draw or mirror view cannot advance the simulation twice.
- [ ] Measure a seeded pulse in still air and a known flow. Check centroid travel, diffusion and eventual
  clearance. Freeze emission and orbit to expose camera-locked density. Test overlapping sources, a large
  gap, changed quality, boundary escape and restart. Verify finite values and no residual volume on disable.
- [ ] March through N4.f2 with actual foreground depth, lighting and softer edge transitions. Compare
  front/back emitters, thin occluders and dense intersections against a reference. Measure voxel memory,
  injection, advection, reconstruction and total GPU cost independently.

## Smoke Signals

- [ ] Emit from selected [ribbon](N4_b_Ribbons.md) positions and inherit local velocity only at birth.
  Use `rendering/quick/scene3d/waveform_plan.py::frame_geometry` and `native_route.py::waveform_program`
  to align real and reflected views. Prevent history wrap or reversed travel from respawning old plumes.
- [ ] Expose emitter geometry, optical appearance, flow and quality, then independent sustained emission,
  ascent, curl, accent and recovery mappings. Review lingering wisps over quiet passages and legibility on
  peaks. Reject flat sprites, banding and general fog recolouring under [shared proof](README.md#shared-proof-for-primitive-sheets).
