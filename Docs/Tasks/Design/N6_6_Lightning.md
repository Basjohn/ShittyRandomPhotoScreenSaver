# N6.6 · Procedural lightning and local light

## Summary

A parked checklist for procedural lightning and local light. No consumer is admitted, and the need for both bolt
geometry and light must be established before scheduling. The Violet Storm example for Neon Lake is illustrative only
and creates no lightning path.

## Index

- [Scope and status](#scope-and-status)
- [Violet Storm · parked example](#violet-storm--parked-example)

## Scope and status

[Violet Storm concept, illustrative only](Mockups.md#violet-storm)

**Parked.** No admitted consumer. Establish the need for both bolt geometry and light before scheduling.

- [ ] Define endpoints, branch budget, stroke width, lifetime, local light falloff and intensity limits for
  the actual consumer. Reuse the native mesh path and existing bloom in `native/core/src/post_stages.cpp`.
  Use [N4.f2](N4_f2_Reduced.md) only for soft contributions. Keep bolt edges at full resolution.
- [ ] Test a deterministic branching strike over near/far receivers. Verify endpoint attachment, depth
  occlusion, coincident light and decay without strobing. Offset the light or repeat a terminated event as
  controls. Avoid wide lines and an independent event clock.
- [ ] Measure peak branches, pass counts and GPU tails at the event cap. Ensure complete dormancy between
  effects where applicable and run [shared proof](README.md#shared-proof-for-primitive-sheets) after admission.

## [Violet Storm · parked example](Plates/Lightning.jpg)

- [ ] Only if admitted for Neon Lake, sculpt a steep right bank. Pair low Water Reflection with violet
  Vertex Colour, dark Volumetric Clouds and the Celestial Body off. Leave most of the frame to the sky.
- [ ] In that case, attach a short-lived branching stroke to a sampled ridge position in
  `rendering/native/shockwave_grid_program.py`. Share the strike event with terrain and water lighting.
  Mute the local flash while keeping the bolt to detect a missing receiver response. Restore both and
  verify a dark interval after decay. No lightning path exists by virtue of this example.
