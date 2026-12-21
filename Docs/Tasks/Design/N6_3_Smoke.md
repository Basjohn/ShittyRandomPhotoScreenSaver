# N6.3 · Advected smoke and haze

## Summary

The checklist for advected smoke and haze (step 10), built on the fog and reduced-detail sheets. It specifies a bounded
world volume with injection, advection and dissipation, proves it against known flows, marches it through the reduced
path, and emits from ribbon positions for Smoke Signals. The evolving density stays separate from the view-dependent
fog.

## Index

- [Scope and status](#scope-and-status)
- [Smoke Signals](#smoke-signals)
- [Smoke Signals composition](#smoke-signals-composition)

## Scope and status

[Smoke Signals concept](Mockups.md#smoke-signals)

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

- [ ] Emit from selected [ribbon](N4_b_Ribbons.md) positions, in a compute entry that reads the `ribbon_knots` stream
  the strips are drawn from (as the floor's give does), and inherit local velocity only at birth. Use
  `rendering/quick/scene3d/waveform_plan.py::frame_geometry` and `native_route.py::waveform_program` to align real and
  reflected views. Prevent history wrap or reversed travel from respawning old plumes.
- [ ] Expose emitter geometry, optical appearance and flow, then independent sustained emission, ascent, curl, accent
  and recovery mappings. Review lingering wisps over quiet passages and legibility on peaks. Reject flat sprites,
  banding and general fog recolouring under [shared proof](README.md#shared-proof-for-primitive-sheets).

## [Smoke Signals composition](Plates/Smoke_Signals.jpg)

- [ ] Use two Ribbon Cards, coral and lavender Gradient Nodes and a low frontal Camera Position. Combine
  a steep Local Twisting and Vertical Lift response with a quieter return. Keep identifiable filaments,
  sparse Sparks, Free Strands, dark Night Atmosphere and a textured reflection across the bottom third.
  Match this smoke-free frame first. The floor and sky remain owned by Waveform.
- [ ] Attach two small emitters to the rising coral edge. Carry the initial strip velocity into a rising
  lateral flow, grade peach density toward lavender as it ages and tune curl before raising emission.
  Integrate the same world volume into the mirrored view. Stop births during travel, check older vortices
  drift away, then disable smoke. Both the direct and reflected ribbons must match the smoke-free frame.
