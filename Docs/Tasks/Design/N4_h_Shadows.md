# N4.h · Shared directional shadow map

**Harness first**, independent of any mode. Follow [playbook E21](../../Guides/Native_Port_Playbook.md#pb-e21).
Sphere silhouettes and tile shadows remain [N4.l](N4_l_Grid_and_Shadows.md). Keep rejected Extruded cast shadows off.

- [ ] Trace `rendering/native/mode.py` target, sampler and pass declarations through
  `native/core/src/mode_schema.cpp`, `mode_content.cpp` and `scene_targets.cpp`. Add the smallest missing
  depth-only D32F target and single linear compare sampler support. Prove one-texel compare direction and
  near/far conventions on OpenGL and Vulkan before relying on them. Reject invalid target/sampler combinations.
- [ ] Fit one directional light frustum to admitted caster/receiver bounds, stabilise its texel origin and
  handle outside coordinates explicitly. Measure per-backend pipeline depth bias and bounded softness taps
  on sloped, touching and separated geometry. Compare resolution tiers, depth memory and caster cost.
- [ ] Sweep light, zoom and orbit through overlapping casters. Require a stable contact edge, no acne,
  detached shadow, frustum-edge strip or crawl. Disable a caster and a receiver independently, then all.
  Keep [Kelp](N6_2_Geometry.md) admission separate.

## Shadow Theatre

- [ ] Admit the current [Waveform strip](N4_b_Ribbons.md) as caster and the floor as receiver. Preserve floor
  lighting and reflections. Move music-driven geometry while holding the light fixed and verify corresponding
  silhouette travel. Check that floor caching cannot freeze the shadow.
- [ ] Expose participation, direction, reach, colour, opacity, bounded bias, falloff, quality and independent
  emphasis/softness mappings. Verify quiet and accent motion, close overlap and near-flat tilt through
  [Studio, visual and cost review](README.md#shared-proof-for-primitive-sheets).
