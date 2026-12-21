# N4.h · Shared directional shadow map

## Summary

Shared directional shadows, built harness first and independent of any mode (landed 21 Dec); two pictures are next.
Solid things cast through a depth map (a depth-only target, a compare sampler, a pass's depth bias: ABI 83); see-through
things through a light map that keeps how much light gets past them and how high they stand. Both share one fit of the
light. Shadow Theatre (Waveform's strands, see-through) and Canopy Cut (kelp on a shelf, solid) are the first consumers.

## Index

- [Scope and status](#scope-and-status)
- [What the pictures ask for](#what-the-pictures-ask-for)
- [Limits and ceiling](#limits-and-ceiling)
- [What is built](#what-is-built)
- [Shadow Theatre](#shadow-theatre)
- [Two directional studies](#two-directional-studies)

## Scope and status

[Shadow Theatre concept](Mockups.md#shadow-theatre) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Harness first**, independent of any mode. Follow [playbook E21](../../Guides/Native_Port_Playbook.md#pb-e21).
Sphere silhouettes and tile shadows remain [N4.l](N4_l_Grid_and_Shadows.md). Keep rejected Extruded cast shadows off.

Sphere's and Exploding Tiles' silhouette shadows cannot be reused for leaf shadows. Counted 17 Dec: Extruded Bubble
already declares all 6 targets a program may hold (`kMaxSceneTargets`, `MAX_TARGETS`), so a shadow target there needs
that limit raised in the same core change. With Kelp it is also at all 48 passes (with Atmosphere at 0) and all 16
storage buffers. Raised in one ABI step (65, 18 Dec), sized for the planned work and not on today's scene: shadows
(about 7 passes and a depth target), N6.1's surface field (about 5 passes, 3 images), N6.3's smoke (about 5 passes, a
half-resolution target, 3 volume images), N6.8's frost and chunks (about 4 passes, 2 buffers) and N4.k (1 or 2 passes)
take the fullest Extruded Bubble scene to about 71 passes, 21 buffers, 9 targets and 12 storage images (6 of 9 today).
So passes went to 128 (the missing-mesh mask, one 64-bit word in `mode_content.h`, is now a bit set of the pass limit,
`PassMask`), buffers to 32, targets to 12 and storage images to 16; streams stay at 8 (5 used). These are caps: a
program pays only for what it declares, and the per-pass limits (8 compute bindings, 16 samplers) do not move. Its
shafts march through world space (`worldShafts`), so the one shadow map can darken the rays behind the leaves as well as
the rocks under them: judge that before any second occluder is built ([N4.k](N4_k_Shafts.md)).

Decided 17 Dec: Kelp Cathedral does not wait for this map. Its source is a broad opening, so it has a light grid of its
own ([Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)) that its surfaces and its rays
share. Decided 21 Dec (lead; replaces the 17 Dec line that judged Canopy Cut with that grid): Canopy Cut's sun is narrow
and its leaves have edges, so the grid is tried first, on the plate's own area at 3x, and the depth map is used if the
grid cannot hold an edge. The grid has 160 columns over about 140 degrees, near a degree each.

## What the pictures ask for

Read from the plates on 21 Dec, before any code.

- **Shadow Theatre.** The shadow is see-through: light falls between the strands and draws them on the floor, two folds
  one over the other are darker than one, and nothing in it is black. It is sharp where the ribbon nearly touches the
  floor and soft where it is raised, in one shadow. The floor is flat, pale and matte, and nothing falls on the ribbon
  itself. A depth map answers only lit or unlit, so it cannot make this. The light map does: in the light's view each
  strand multiplies what is left of the light and adds how high it stands, and the floor reads it wider the higher the
  caster is. One RGBA16F target with a mip chain holds it (colour: heights added; alpha: light multiplied), which the
  core can already draw.
- **Canopy Cut.** Leaf shadows with edges, wide at the far end, over rock that has its own relief, with moving caustics
  that stay. Casters and receiver are solid and the rock stands in its own light, so this is the depth map's.
- **Both** need the same fit: the light's view laid round what casts and what receives, moved in whole texels so that
  nothing crawls when the camera orbits.

## Limits and ceiling

| Host | Limits it takes | What the host has left | Ceiling at 4K, RTX 4090 |
| --- | --- | --- | --- |
| Waveform | 1 pass (2 with the strays), 1 target, 1 sampler on the floor | about 28 of 128 passes, 6 of 12 targets, 12 of 16 floor samplers | shadow 0.25 ms; the whole mode 2.4 ms, today's dearest preset |
| Extruded Bubble with kelp | 1 or 2 passes, 1 target, 1 sampler a receiver | 49 of 128 passes, 6 of 12 targets | shadow 0.35 ms; the whole mode 3.9 ms, today's Kelp Soft Focus at its busiest |

Off, neither host has the pass, the target or the sampler.

## What is built

Landed 21 Dec, Vulkan only, both modules at ABI 83. A mode takes the pieces it needs; no mode uses one yet.

- **The core**: a target may hold a depth alone (`ModeTarget("map", (), size=..., depth=True, allocation="exact")`,
  cleared as its first run of a frame begins), a sampler may compare a depth (`PassSampler(..., compare="less_equal")`
  read by a `sampler2DShadow`: "reference <compare> stored", so `less_equal` is lit) and a pass may bias the depth it
  writes. The reasons it refuses with are the harness's `refusals`.
- **The light's view** (`rendering/native/light_fit.py`): laid round what casts, cut to where it can land. Its texel's
  size takes eight steps a doubling and its corner moves by whole texels, so nothing crawls as the camera
  turns or the bounds breathe. A map read through its levels moves by whole blocks of the coarsest level read
  (`light_block`): by single texels its soft edges crept by 3 % of full light.
- **Reading it** (`rendering/gl_programs/light_view_glsl.py`): `LIGHT_DEPTH_GLSL` for solid casters (each tap compared
  at the receiver's own depth there, so a surface needs no pipeline bias; the blocker's distance widens the edge) and
  `LIGHT_THROUGH_GLSL` for see-through ones (light left, and an edge as wide as its caster is high). Past the map's edge
  everything is lit.
- **Proof** (`shadow_map_check.py`, half a minute): against rays cast at the same shapes, under four suns, three
  cameras, two map sizes, one tap and wide: 33 of 18 million lit pixels wrong and 1 of 1 million dark ones; without the
  receiver's slope 16,826 of 325,000 speckle. Six steps of breathing bounds change no pixel; an unsnapped view changes
  thousands.

- [ ] In the first mode that uses each: the cost at 4K against the ceiling above, by map size, and the shadow kept still
  under hand orbit, zoom and Auto Rotate. Caster off, receiver off, then both.
  Keep [Kelp](N6_2_Geometry.md) admission separate.

## Shadow Theatre

- [ ] Admit the current [Waveform strip](N4_b_Ribbons.md) as caster and the floor as receiver. Preserve floor
  lighting and reflections. Move music-driven geometry while holding the light fixed and verify corresponding
  silhouette travel. Check that floor caching cannot freeze the shadow.
- [ ] Expose participation, direction, reach, colour, opacity, bounded bias, falloff and independent
  emphasis/softness mappings. Verify quiet and accent motion, close overlap and near-flat tilt through
  [Studio, visual and cost review](README.md#shared-proof-for-primitive-sheets).

## Two directional studies

- [ ] **[Shadow Theatre](Plates/Shadow_Theatre.jpg).** Use a high oblique Camera Position, broad Sheet
  Width, Local Twisting, scarlet Gradient Nodes and a dim Body Tint with bright rims. Select a pale
  Surface Tint, raise Surface Brightness and reduce Wetness and Reflectivity. Check that the existing
  floor can sustain this contrast before extending its material. Feed current ribbon geometry into the
  new depth pass in `native_route.py::waveform_program`. Compare casting off, then sweep the key across
  a low fold and a high crest to see contact sharpen and the long shadow soften.
- [ ] **[Canopy Cut · upper left](Plates/EB_Studies.jpg).** In `extruded_bubble_program.py` reuse a single shelf and a
  sparse patch of [Kelp Cathedral](N6_2_Geometry.md). Set a raking Light Source → End and restrain Haze. Try the light
  grid first ([why](#scope-and-status)); with the depth map, pass the same bent fronds to both the depth and visible
  draws. Disable frond casting, retaining the water caustics. This isolates moving leaf silhouettes. Judge the full
  habitat against the [operator-selected
  goal](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png).
