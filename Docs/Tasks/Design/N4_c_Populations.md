# N4.c · Compacted sprites and streaks

## Summary

The checklist for compacted sprites and streaks. The indirect draw path already ships for two transitions, so the work
is to prove it on both graphics APIs, find or produce same-count cost evidence, and add a count/scan/scatter pool for
Rainfall Echo or lanterns only where pool size pays for it. It also carries the First Drops proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [First Drops · top](#first-drops--top)

## Scope and status

[First Drops concept](Mockups.md#neon-lake-studies) · [Rainfall Echo](Mockups.md#rainfall-echo)

**The indirect path ships.** `rendering/quick/transitions/native_scene.py::NativeScenePopulation` binds
Disintegrate and Volumetric Dissolve. `native/core/src/mesh_buffers.cpp` supplies the device facts and
`mode_content.cpp` refuses an unavailable indirect draw. Keep that refusal. The historical cull comparison
belongs in the harness, without introducing a production fallback.

- [ ] Run `compute_pass_check.py --rounds indirect` on both APIs, recording DrawIndirect and DrawIndirectMulti.
  Hide support, require a specific refusal and no indirect pixels, then restore it. Confirm command count
  and order against a CPU reference at zero, sparse, full and non-workgroup-aligned populations.
- [ ] Check for existing same-count cost evidence. If missing, compare compacted indirect to maximum draw
  with vertex culling at one fixed population (playbook E11's million sprites). Use the same seed and visible
  set. Require equal pixels and record scan, scatter, draw and total cost. Do not infer this from direct equality alone.
- [ ] For Rainfall Echo or optional lanterns, expose the count/scan/scatter recipe only where pool size pays
  for it. Bound emission, age, recycling, command and storage sizes. Test an expired pool, burst overflow and
  two simultaneous emitters for stale members or out-of-range writes. Check both transitions with
  `transition_route_check.py` if shared data changes. Apply [shared proof](README.md#shared-proof-for-primitive-sheets).

## [First Drops · top](Plates/Lake_Studies.jpg)

- [ ] Frame a low red dotted bank with the terrain editor, Vertex Colour and a restrained Shore Glow.
  Reduce Idle Swell. Leave enough open water to follow three staggered impacts from near to far.
- [ ] In `rendering/native/shockwave_grid_program.py` consume the new [N6.1](N6_1_Surface.md) strike
  positions and times for crowns, rebound and spray. Cull against the same shoreline mask. Stop births
  with several droplets still airborne and verify that each retires once. Compare cost before adopting indirect draws.
