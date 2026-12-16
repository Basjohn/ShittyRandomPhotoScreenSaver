# N6.5 · Opt-in deformable sheet

## Summary

A parked checklist for an opt-in deformable sheet. No consumer is admitted, and the existing Membrane and Page Curl do
not require a simulation. It requires a concrete deformation the existing grid cannot produce, then tests and measures
it, and would be applied only upon admission.

## Index

- [Checks](#checks)

## Checks

**Parked.** No admitted consumer. Existing Membrane and Page Curl do not by themselves require a simulation.

- [ ] Require a concrete deformation that the [N4.l grid](N4_l_Grid_and_Shadows.md) and
  [N4.e sampling](N4_e_Terrain.md) cannot already produce. Define the minimum surface state, constraints,
  fixed boundary points, quality bound and reset rules for that consumer.
- [ ] With `native/core/src/mesh_buffers.cpp` and the existing compute seam, test a flat sheet, one displaced
  point and pinned edge, then a large time gap. Check continuity, normal orientation and depth in motion.
  Release a pin deliberately to demonstrate detection. Do not alter existing transitions.
- [ ] Record worst-case mesh and state bytes, update/draw cost and off-state resource counts. Apply
  [shared proof](README.md#shared-proof-for-primitive-sheets) only upon admission.
