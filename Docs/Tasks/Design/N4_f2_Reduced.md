# N4.f2 · Reduced volumes and mixed-resolution soft layers

## Summary

The checklist for reduced-resolution volumes and mixed-resolution soft layers. It follows the fog volume sheet and
precedes Expanded Visualizer M6 (Smoke Signals no longer needs it: its smoke is moving sheets). The work is to port the
detail march to a bounded reduced target with depth-aware reconstruction, apply the same rules to bloom and glows where
touched, and compare against the reference. It also carries the Veil Study composition.

## Index

- [Scope and status](#scope-and-status)
- [Veil Study](#veil-study)

## Scope and status

[Veil Study concept](Mockups.md#veil-study)

After [N4.f1](N4_f1_Fog.md), before Expanded Visualizer M6. [Smoke](N6_3_Smoke.md) does not stand on it.
`rendering/quick/scene3d/fog_volume.py::FogMarch` and `rendering/gl_programs/fog_volume.py` supply the
reference. Inspect existing level handling in `native/core/src/post_stages.cpp` and depth in `scene_targets.cpp`.

- [ ] In a harness isolate depth limits and content/allocation mapping. Specify nearest-surface handling at
  multisampled silhouettes and valid texel centres for odd sizes and padded edges. Resolve before sampling.
  Compare a depth step with deliberately naive bilinear enlargement to expose foreground leakage.
- [ ] Port the detail march to a bounded reduced target. Reuse the coarse medium and steady share, integrate
  to the depth limit, reconstruct depth-aware in-scatter and transmittance and composite once. Verify clear
  air is identity, opaque foreground stays clean and a thin moving strip does not halo or blink.
- [ ] Apply the same coordinate and depth rules to reduced bloom, reflection blur and wide glows where
  touched. Check each layer independently. Preserve full-resolution lines, dots, rims, particles and UI.
  Do not replace an existing cheaper level chain without measuring it.
- [ ] In `post_stage_check.py` and the consumer harness compare reference and reduced detail at motion edges,
  grazing floors, bright emitters and changing resolutions. Record per-stage time, total bandwidth estimate,
  target bytes and end-to-end [cost and visual gates](README.md#shared-proof-for-primitive-sheets). Reject a
  saving that moves work to composition or erodes steady fog.

## [Veil Study](Plates/Veil_Study.jpg)

- [ ] Set a shallow camera above the wet floor. Use two Ribbon Cards and adjust Depth Bending and
  Ribbon Separation to form a silver foreground crossing against broad blue filaments. Use Gradient
  Nodes and Mist Gradient to push a warmer tint into the haze. Keep a few sharp Sparks near the crossing.
- [ ] Isolate the missing reduced detail march and depth-aware reconstruction above. Hold the same
  `FogMarch` inputs for a full-detail control. Inspect the moving white edge, points and reflected edge
  against the haze. If haze colour cannot be separated with existing palette controls, report the colour
  gap independently of reconstruction quality.
