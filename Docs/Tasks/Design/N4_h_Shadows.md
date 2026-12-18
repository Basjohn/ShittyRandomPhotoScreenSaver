# N4.h · Shared directional shadow map

## Summary

The checklist for one shared directional shadow map, built harness first and independent of any mode. It adds the
smallest missing depth target and compare sampler, fits and stabilises the light frustum, and proves bias, acne and
crawl behaviour on Vulkan. Waveform strip shadows (Shadow Theatre) and Kelp leaf shadows (Canopy Cut) are
the first consumers.

## Index

- [Scope and status](#scope-and-status)
- [Shadow Theatre](#shadow-theatre)
- [Two directional studies](#two-directional-studies)

## Scope and status

[Shadow Theatre concept](Mockups.md#shadow-theatre) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Harness first**, independent of any mode. Follow [playbook E21](../../Guides/Native_Port_Playbook.md#pb-e21).
Sphere silhouettes and tile shadows remain [N4.l](N4_l_Grid_and_Shadows.md). Keep rejected Extruded cast shadows off.

Checked 16 Dec: a scene target already carries a D32F depth a pass can sample, with the core's nearest resolve. Missing
in the core: a depth-only target (a target needs 1 to 4 colour attachments) and a comparison sampler. The light's
frustum fit, bias and softening are new too. Sphere's and Exploding Tiles' silhouette shadows cannot be reused for leaf
shadows. Counted 17 Dec: Extruded Bubble already declares all 6 targets a program may hold (`kMaxSceneTargets`,
`MAX_TARGETS`), so a shadow target there needs that limit raised in the same core change. With Kelp it is also at all 48
passes (with Atmosphere at 0) and all 16 storage buffers. Raised in one ABI step (65, 18 Dec), sized for the planned
work and not on today's scene: shadows (about 7 passes and a depth target), N6.1's surface field (about 5 passes, 3
images), N6.3's smoke (about 5 passes, a half-resolution target, 3 volume images), N6.8's frost and chunks (about 4
passes, 2 buffers) and N4.k (1 or 2 passes) take the fullest Extruded Bubble scene to about 71 passes, 21 buffers, 9
targets and 12 storage images (6 of 9 today). So passes went to 128 (the missing-mesh mask, one 64-bit word in
`mode_content.h`, is now a bit set of the pass limit, `PassMask`), buffers to 32, targets to 12 and storage images to
16; streams stay at 8 (5 used). These are caps: a program pays only for what it declares, and the per-pass limits (8
compute bindings, 16 samplers) do not move. Its shafts march through world space (`worldShafts`), so the one shadow map
can darken the rays behind the leaves as well as the rocks under them: judge that before any second occluder is built
([N4.k](N4_k_Shafts.md)).

Decided 17 Dec: Kelp Cathedral does not wait for this map. Its source is a broad opening, so it has a light grid of its
own ([Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)) that its surfaces and its rays
share. Canopy Cut is judged with that grid; this map stays for Shadow Theatre and other narrow lights.

- [ ] Trace `rendering/native/mode.py` target, sampler and pass declarations through
  `native/core/src/mode_schema.cpp`, `mode_content.cpp` and `scene_targets.cpp`. Add the smallest missing
  depth-only D32F target and single linear compare sampler support. Prove one-texel compare direction and
  near/far conventions on Vulkan before relying on them. Reject invalid target/sampler combinations.
- [ ] Fit one directional light frustum to admitted caster/receiver bounds, stabilise its texel origin and
  handle outside coordinates explicitly. Measure pipeline depth bias and bounded softness taps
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

## Two directional studies

- [ ] **[Shadow Theatre](Plates/Shadow_Theatre.jpg).** Use a high oblique Camera Position, broad Sheet
  Width, Local Twisting, scarlet Gradient Nodes and a dim Body Tint with bright rims. Select a pale
  Surface Tint, raise Surface Brightness and reduce Wetness and Reflectivity. Check that the existing
  floor can sustain this contrast before extending its material. Feed current ribbon geometry into the
  new depth pass in `native_route.py::waveform_program`. Compare casting off, then sweep the key across
  a low fold and a high crest to see contact sharpen and the long shadow soften.
- [ ] **[Canopy Cut · upper left](Plates/EB_Studies.jpg).** In `extruded_bubble_program.py` reuse a single
  shelf and a sparse patch of [Kelp Cathedral](N6_2_Geometry.md). Set a raking Light Source → End and
  restrain Haze. Pass the same bent fronds to both the depth and visible draws. Disable frond casting,
  retaining the water caustics. This isolates moving leaf silhouettes. Judge the full habitat against
  the [operator-selected goal](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png).
