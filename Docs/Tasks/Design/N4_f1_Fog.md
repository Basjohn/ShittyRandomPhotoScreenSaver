# N4.f1 · Fog volume

## Summary

The checklist for Waveform's fog volume. The native producer already exists, so the work is to trace grid and depth
mapping, compare synthetic density slices with the reference, and check storage and dispatch counts. Fine detail is
routed to the reduced-volume sheet. It also carries the Lightwell proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [Lightwell](#lightwell)

## Scope and status

[Lightwell concept](Mockups.md#lightwell) · [Smoke Signals](Mockups.md#smoke-signals)

**Existing native producer.** `rendering/quick/visualizer/native_route.py::waveform_program` declares the main
and mirrored medium/integrate compute pairs. `rendering/quick/scene3d/waveform_plan.py` owns grid and depth
mapping. Extend these only for a demonstrated [N4.f2](N4_f2_Reduced.md) need.

- [ ] Trace each camera's grid, focus depth and receiver sampling from `fog_volume_values` to the native
  dispatch. Document which quantity carries steady density and which can receive detail. Preserve the minimum
  steady share when detail is zero or sparse.
- [ ] Compare synthetic constant, empty and asymmetric density slices against the component reference. Check
  front-to-back transmittance and in-scatter, edges, depth limits and mirrored orientation. Deliberately swap the views
  to detect a bad binding. `compute_pass_check.py` has the volume scene; `waveform_check.py` holds only the `item` round
  now, so these scenes are new harness work.
- [ ] Check single-sample 3D storage, one compute dispatch per volume operation, clamped sampling on all axes and no
  per-slice rendering. Compare workgroup and allocation counts before [shared
  proof](README.md#shared-proof-for-primitive-sheets). The detail march belongs solely to the reduced path.

## [Lightwell](Plates/Lightwell.jpg)

- [ ] Frame a low gold band in front of two higher blue bands with Ribbon Cards, Ribbon Separation,
  Depth Bending and an angled camera. Enable Night Atmosphere. Tune Density, Ground Diffusion and Local
  Light until the far crests scatter blue light and the near gold filaments stay sharp. Retain Reflectivity.
- [ ] Compare main and mirror `fog_volume_values` at one held pose. Disable Night Atmosphere, then restore
  it and reduce Local Light alone. Separate density errors from lighting errors. Route only unresolved
  fine detail to [N4.f2](N4_f2_Reduced.md). No new fog producer is needed.
