# N6.7 · Dense procedural geometry

## Summary

The checklist for dense procedural geometry using Vulkan mesh shaders (the last of step 10's primitives), proved by a
native harness. It verifies capability plumbing and refusal, adds mesh and task shader compilation, owns the pipeline
inside the existing frame graph, and runs a deterministic triangle-count scene. Concrete Rain is the first new mode that
may use it and Melt Pool follows.

## Index

- [Scope and status](#scope-and-status)
- [Hand-off to Melt Pool](#hand-off-to-melt-pool)
- [New-mode views after harness admission](#new-mode-views-after-harness-admission)

## Scope and status

[Molten Crown concept](Mockups.md#melt-pool) · [Kerbside](Mockups.md#concrete-rain)

**Step 10 closes with this native harness (operator, 16 Dec: every planned primitive before Melt Pool).** [Concrete
Rain](../../Future_Work/Concrete_Rain.md) is the first new mode (operator, 22 Dec) and may use it where the street gains
from it; [Melt Pool](../../Future_Work/Melt_Pool.md) follows. Preserve the separate compatibility cases in
[Primitives](../../Reference/Primitives.md). Fidelity can justify admission.

- [ ] Verify existing capability plumbing in `native/core/src/vulkan_context.cpp`, `host_adapter.cpp` and
  the mesh round of `device_loss_check.py`. Distinguish advertised, enabled, command-resolved and usable.
  Check actual output and workgroup limits. Require mesh support, and task support only for a task stage.
  Use `device_without_mesh_shader` to prove refusal before any raw pipeline creation.
- [ ] Give the product the answer before a device exists: today it comes from the first hosted window's device, so
  Settings opened on its own cannot grey a mesh shader control until a Studio or display window has run. The core reads
  it from the chosen physical device when the instance starts; `quick_backend_abilities` in
  `rendering/quick/bootstrap.py` is the one reader.
- [ ] Add Vulkan-only GLSL .mesh and optional .task compilation to SPIR-V with SPV_EXT_mesh_shader,
  validation and embedded native packs. Include an intentionally invalid source and an over-limit declaration.
  Keep ordinary .vert/.frag/.comp QSB validation unchanged. Check the packaged shader identity.
- [ ] In the existing `frame_driver.cpp` and `mode_content.cpp` pass graph, own pipeline/layout, descriptors,
  compatible render pass and deferred retirement on the core device. Warm outside visible draws. Declare
  ExternalContent, call beginExternal(), then obtain the current command buffer. Record, endExternal() and
  prove the next ordinary pass still draws. No extra device, window or submit loop.
- [ ] Run one deterministic triangle-count scene with distinguishable output regions. Check expected coverage,
  empty and boundary workgroups, invalid dispatch refusal and clean Vulkan validation. Record CPU preparation,
  GPU median/p90 and tail, output density and memory. Retain the failure controls with the harness.

## Hand-off to Melt Pool

- [ ] Prove real producer/consumer barriers, bounds, resize, retirement, device loss/recovery and fidelity
  against its authored goal with the mode. Show a precise availability reason on unsupported devices.
  New modes and effects need no OpenGL twin. An acceleration of existing rendering leaves today's route in place for
  devices without mesh shaders. A new optional effect may be unavailable while the base mode stays intact.

## New-mode views after harness admission

The shared camera and Settings owners already exist. Neither new mode supplies a current production
control set. Register the following mode-specific controls through the typed route in
[shared proof](README.md#shared-proof-for-primitive-sheets) when its mode is admitted.

- [ ] **[Molten Crown · Melt Pool](Plates/Melt_Pool.jpg).** Build the circular rim, pillars and chamber
  as [retained geometry](N6_2_Geometry.md). Frame the liquid low enough for a distinct front lip. Use
  [surface state](N6_1_Surface.md) for a bounded viscous mound, direct N6.7 detail to its thin crests
  and add sparse detached droplets. Expose damping, crest limit, emission tint, roughness and onset
  threshold. Hold camera and chamber fixed. Remove transient input and verify the crest rejoins the
  pool without seams, displaced reflections or a new background. Follow [mode gates](../../Future_Work/Melt_Pool.md).
- [ ] **[Kerbside · Concrete Rain](Plates/Concrete_Rain.jpg).** Frame a raised kerb, drain, downpipe
  and crosswalk in a bounded street. Keep warm windows and cool distant lights fixed. Use N6.7 where
  close relief or crown silhouettes warrant it. Vary [wet receivers](N4_d_Receivers.md) by surface,
  connect local impulses to crown, rebound and ripples, then expose density, impact energy, damping and
  reflection disturbance separately. Compare quiet and busy impacts, suppress bursts with gutter flow
  intact, then orbit to check depth and reflected light against the [street brief](../../Future_Work/Concrete_Rain.md).
