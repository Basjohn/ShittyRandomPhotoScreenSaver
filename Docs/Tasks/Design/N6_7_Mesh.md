# N6.7 · Dense procedural geometry

**Step 12 opens with a native harness.** [Melt Pool](../../Future_Work/Melt_Pool.md) is the preferred first
production consumer, [Concrete Rain](../../Future_Work/Concrete_Rain.md) follows. Preserve the separate
compatibility cases in [Primitives](../../Reference/Primitives.md). Fidelity can justify admission.

- [ ] Verify existing capability plumbing in `native/core/src/vulkan_context.cpp`, `host_adapter.cpp` and
  the mesh round of `device_loss_check.py`. Distinguish advertised, enabled, command-resolved and usable.
  Check actual output and workgroup limits. Require mesh support, and task support only for a task stage.
  Use `device_without_mesh_shader` to prove refusal before any raw pipeline creation.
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
  New Vulkan-only modes need no invented OpenGL twin. An acceleration of existing rendering must retain an
  equivalent non-mesh route. A genuinely new optional effect may be unavailable while the base mode stays intact.
