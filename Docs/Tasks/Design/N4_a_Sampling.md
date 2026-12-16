# N4.a · Fullscreen sampling and textures

## Summary

The checklist for Bubble's fullscreen sampling and textures. The ambient coverage and radiance samplers already exist in
Bubble's pass, so the work is to trace the sampler path, test for a mismatch in the harness, and end with no renderer
change if they match. It also carries the Cold Sparks proof-preset composition.

## Index

- [Scope and status](#scope-and-status)
- [Cold Sparks](#cold-sparks)

## Scope and status

[Bubble sampling concept](Mockups.md#bubble) · [Dedicated proof presets](ProofPresets.md)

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

## [Cold Sparks](Plates/Bubble_Sampling.jpg)

- [ ] Use white Outline Colour and Specular Colour with separate Big Bubble Border and Small Bubble Border
  widths over a dark blue field. Keep Particle Density low. Enable Glow and tune Glow Spread until isolated
  points have a soft skirt around a distinct core. Keep Ghost Opacity low enough to separate faint rings.
- [ ] Reuse the two ambient samplers in `bubble_program`. No new effect is needed. Hold the particle seed
  and camera still, toggle Glow, then compare a fractional scale. Look for a stable core and clean borders.
