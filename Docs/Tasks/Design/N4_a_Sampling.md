# N4.a · Fullscreen sampling and textures

**Existing port.** The old N2.9 request is already represented in Bubble's pass. Binding 0 samples
`u_ambient_texture` (RGBA8 coverage) and binding 1 samples `u_ambient_light` (RGBA16F radiance), both
linearly. Use [playbook N4.a](../../Guides/Native_Port_Playbook.md) when changing this sampling path.
[Ice fragments](N6_8_Frost.md) belong exclusively to Extruded Bubble.

- [ ] Trace `rendering/quick/visualizer/native_route.py::bubble_program` through `PassSampler` to
  `native/core/src/gl_sampler_state.cpp` and the Vulkan binding. Distinguish the ambient image from the
  nearest-filtered tile mask. Inspect actual min/mag filters, wrap, content bounds and texture size.
- [ ] If a mismatch remains, isolate it in `fullscreen_pass_check.py` with alternating texels, asymmetric edges,
  non-integral scaling and poisoned padding. Force the wrong filter as a control. Check the consuming frame in
  `bubble_check.py` before changing a sampler declaration. Preserve other users of that texture.
- [ ] Compare edge pixels and sampler/bind counts on both APIs. Keep the existing fullscreen pass and image
  resources. A proven match ends this check without a renderer change.
