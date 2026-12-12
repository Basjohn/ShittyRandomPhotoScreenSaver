# N4.f1 · Fog volume

**Existing native producer.** `rendering/quick/visualizer/native_route.py::waveform_program` declares the main
and mirrored medium/integrate compute pairs. `rendering/quick/scene3d/waveform_plan.py` owns grid and depth
mapping. Extend these only for a demonstrated [N4.f2](N4_f2_Reduced.md) need.

- [ ] Trace each camera's grid, focus depth and receiver sampling from `fog_volume_values` to the native
  dispatch. Document which quantity carries steady density and which can receive detail. Preserve the minimum
  steady share when detail is zero or sparse.
- [ ] Compare synthetic constant, empty and asymmetric density slices against the component reference.
  Check front-to-back transmittance and in-scatter, edges, depth limits and mirrored orientation. Deliberately
  swap the views to detect a bad binding. Use `compute_pass_check.py` and `waveform_check.py` as applicable.
- [ ] Check single-sample 3D storage, one compute dispatch per volume operation, clamped sampling on all
  axes and no per-slice rendering. Compare workgroup and allocation counts before [shared proof](README.md#shared-proof-for-primitive-sheets).
  The detail march belongs solely to the reduced path.
