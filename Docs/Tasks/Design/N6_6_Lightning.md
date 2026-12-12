# N6.6 · Procedural lightning and local light

**Parked.** No admitted consumer. Establish the need for both bolt geometry and light before scheduling.

- [ ] Define endpoints, branch budget, stroke width, lifetime, local light falloff and intensity limits for
  the actual consumer. Reuse the native mesh path and existing bloom in `native/core/src/post_stages.cpp`.
  Use [N4.f2](N4_f2_Reduced.md) only for soft contributions. Keep bolt edges at full resolution.
- [ ] Test a deterministic branching strike over near/far receivers. Verify endpoint attachment, depth
  occlusion, coincident light and decay without strobing. Offset the light or repeat a terminated event as
  controls. Avoid wide lines and an independent event clock.
- [ ] Measure peak branches, pass counts and GPU tails at the event cap. Ensure complete dormancy between
  effects where applicable and run [shared proof](README.md#shared-proof-for-primitive-sheets) after admission.
