# N4.g · Edge and propagation fields

## Summary

The checklist for the edge and propagation fields used by the ported Edge Bloom and Capillary Bloom transitions. Changes
are limited to a demonstrated consumer defect. The sheet traces recipe inputs and readiness, probes edge cases, and
checks stale-job cancellation and cost at 4K.

## Index

- [Checks](#checks)

## Checks

**Shipped; nothing is owed.** The notes below apply only when a demonstrated consumer defect touches it. The independent
EB work is [optics](N4_g_Optics.md). See [playbook E16/E17](../../Guides/Native_Port_Playbook.md#pb-e16).

- Trace Edge Bloom's `edge_field_recipe` and Capillary Bloom's `propagation_recipe` in
  `rendering/quick/scene3d/native_fields.py` through `native/core/src/field_recipe.cpp` and `job_service.cpp`.
  Keep recipe inputs and readiness scoped to the actual source, target size and transition generation.
- For edges, probe blank, asymmetric and thin diagonal images, including border seeds. For propagation,
  compare origin, forward/back relaxation and final extent on a tiny asymmetric cost field. Change the
  source mid-build and prove the earlier job cannot publish. Exercise resize and cancellation.
- Use `tests/test_native_field_recipe.py`, `field_check.py` and the affected `transition_route_check.py`
  cases. Check first revealed and final pixels, one build per valid input, retained memory and worst frame
  at 4K. Keep Vulkan job and OpenGL in-frame evidence distinct. No new field owner.
