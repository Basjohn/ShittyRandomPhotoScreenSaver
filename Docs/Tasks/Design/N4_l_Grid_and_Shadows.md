# N4.l · Existing silhouette, grid and tile paths

## Summary

A set of separate conditional checks for existing silhouette, grid and tile paths. They apply only if a change touches
soft shadow silhouettes, the bendable grid behind Membrane and Page Curl, or Exploding Tiles. A later ruling supersedes
the proposed shared silhouette port, and a new caster needs its own admission.

## Index

- [Checks](#checks)

## Checks

**Shipped; nothing is owed.** The notes below apply only when a change touches the named part. The later N5.3 ruling
supersedes the proposed shared silhouette port. `rendering/native/extruded_spectrum_program.py` excludes cast shadows.
Sphere already uses `sphere_program.py` soft and shadow passes with depth clears. A new caster needs its own admission.

- If touching silhouettes, use `n53_core_check.py` to verify soft, opaque and disabled shadow variants,
  outtake and foreground occlusion. Omit a depth clear in a harness control. Check for discarded draw cost
  separately from visual correctness. Keep [directional maps](N4_h_Shadows.md) independent.
- If reusing the bendable grid, trace `rendering/quick/transitions/implementations/membrane.py` and
  `page_curl.py` to their mesh and native clip transforms. Exercise wide/tall, finest/coarsest, edge-on curl,
  front/back orientation and zero/end progress. Require continuous seams and no per-frame mesh rebuild.
- If touching Exploding Tiles, check `exploding_tiles.py` in that same directory. Its MIN-blended
  planar shadows and instanced sparks already ship. Test overlapping tile shadows, zero particles and a
  budget-limited blast. Inspect premultiplication, trails and detail gating through `transition_route_check.py`.
  Compare draw counts and timing for the affected transition on both APIs. No shared pass extraction without
  a second actual use.
