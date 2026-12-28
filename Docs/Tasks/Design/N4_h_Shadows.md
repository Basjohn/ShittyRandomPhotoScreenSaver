# N4.h · Shared directional shadow map

## Summary

Shared directional shadows, built independent of any mode. Solid things cast through a depth map; see-through things
through a light map that keeps how much light gets past them and how high they stand. Both share one fit of the light.
Their two showcases, Shadow Theatre (Waveform's strands, see-through) and Canopy Cut (kelp on a shelf, solid), are built
and wait to be accepted. This page holds what is open, how the plates are read, the limits and what is built.

## Index

- [Scope and status](#scope-and-status)
- [Open](#open)
- [What waits to be accepted](#what-waits-to-be-accepted)
- [What the pictures ask for](#what-the-pictures-ask-for)
- [Limits and ceiling](#limits-and-ceiling)
- [What is built](#what-is-built)
- [Shadow Theatre, as built](#shadow-theatre-as-built)
- [Canopy Cut, as built](#canopy-cut-as-built)

## Scope and status

[Shadow Theatre concept](Mockups.md#shadow-theatre) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

Port rules: [playbook E21](../../Guides/Native_Port_Playbook.md#pb-e21), which also owns sphere silhouettes and tile
shadows; those cannot serve leaves. Extruded Spectrum's cast shadow is its own (strips on its floor), not a shadow map.
Kelp Cathedral does not use this map: its source is a broad opening, so it has a light grid of its own ([Kelp
Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)) that its surfaces and its rays share. How
Waveform's ribbons are drawn smooth and bright is in [Waveform
Ribbon](../../Reference/Waveform_Ribbon.md#lines-of-light).

## Open

**Shadow Theatre:**

- [ ] **At the narrow neck the shadow's outline is slightly lumpy** (auditor, 23 Dec; 4K, 20.50 s at 3150, 1010 and
  22.00 s at 3665, 890 of `1985_loud1`).
- [ ] **Several threaded ribbons cast one brown slab** (auditor, 23 Dec). Lighter and darker bands where they lie over
  one another would make it the ribbons' own shadow.
- [ ] **A crisp mirror on pale stone** (Shadow Theatre with Mirror at full strength, which no preset uses): a few
  mirrored edges stop short and are redder than the ribbon's own. Soft Mirror there is clean.

**Canopy Cut:**

- [ ] **Short of the plate:** the stand is fuller and its blades ripple less; the sunlit rock stands out less from the
  shade; the hero's bloom is weaker; the shadows' leaf shapes are less clear and the middle ribbons cross; the reef is a
  silhouette with no relief; no large clear windows of sky; a cream fleck left of the gap under the slabs.
- [ ] **Further gains, the first before the others:** the larger bubbles are too alike in size (40 to 65 px); the
  brightest water keeps an abrupt lower edge (`1985_loud1` at 34 s); bead columns rise from plain stone without a crack;
  blades pinch at too regular a distance; bubbles cast no shadow on the ledge.
- [ ] **FSR's pale fringes on blade edges,** and it loses faint moving threads of light far out on the rock.
- [ ] **The rays behind the leaves.** The shafts march through world space (`worldShafts`), so the shelf's one shadow
  map can darken them as well as the rock under them. Try it and look, before any second occluder is built
  ([N4.k](N4_k_Shafts.md)).

**Shared:**

- [ ] The shadow kept still under hand orbit, zoom and Auto Rotate in each host: caster off, receiver off, then both.
- [ ] The Linux module on Linux: `shadow_map_check.py` there.

## What waits to be accepted

- [~] **Shadow Theatre:** one soft shadow, darkest at the contact, lighter and softer with height; the cloth's folds,
  threads and rims without steps; the camera high, the ribbon in the upper half. The shipped look is the one a blind
  auditor chose in all six frames (22 Dec, `shadow_theatre/20261222_round22`, sets in `20261222_blind22`; the smooth
  edges 23 Dec).
- [~] **Canopy Cut** as it stands (23 Dec; the auditor: 8 of 10, fit for the product): judged in motion over songs, a
  pause and idle. Evidence: `.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/`.
- [~] **Cloth and Reflection Style on the Waveform presets** (operator, 22 Dec: cloth on 1, 2, 8, and 3 once its
  reflection is right; "either sharp or a clean Gaussian"; "keep all of these as reflection styles selectable in the
  studio", each on at least one preset), passed by the Visual Auditor: before and after in
  `.artifacts/evidence/visualizers/waveform_ribbon/reflection_styles/20261222/`. Night Drive (car-light trails on wet
  asphalt, Light Pools) is the look the operator wants more of, with rain later.
- [~] **Centre In** for pulses and beads (operator, 22 Dec: "Can light (pulses) and beads have a centre in option?"):
  from both ends, meeting and passing through each other (Pulse Direction's fourth way; Bead Direction has the same
  four). Audited 7 of 10. No preset uses it.
- [~] **Wide cards:** a slanted view turns back towards the ribbons as the card widens (`wide_card_pose`).

## What the pictures ask for

How the plates are read, before any code.

- **Shadow Theatre.** The shadow is see-through: light falls between the strands and draws them on the floor, two folds
  one over the other are darker than one, and nothing in it is black. It is sharp where the ribbon nearly touches the
  floor and soft where it is raised, in one shadow. The floor is flat, pale and matte, and nothing falls on the ribbon
  itself. A depth map answers only lit or unlit, so it cannot make this. The light map does: in the light's view each
  strand multiplies what is left of the light and adds how high it stands, and the floor reads it wider the higher the
  caster is. One RGBA16F target with a mip chain holds it (colour: heights added; alpha: light multiplied).
- **Canopy Cut.** Leaf shadows with edges, wide at the far end, over rock that has its own relief, with moving caustics
  that stay. Casters and receiver are solid and the rock stands in its own light, so this is the depth map's.
- **Both** need the same fit: the light's view laid round what casts and what receives, moved in whole texels so that
  nothing crawls when the camera orbits.
- **How Shadow Theatre is judged** (operator, 21 Dec): whole shape first; whatever Waveform needs for it becomes a
  control any preset can use, shown in the Studio. **Past the plate** ("From this point the visual audits shouldn't be
  against the mock but just against high fidelity/reactivity achievement. You've gotten close enough for that."): the
  auditor judges the frames on their own. Fidelity: smooth arcs, clean outlines, sheets that layer and shade as cloth, a
  shadow that belongs to them, no fault at true pixels. Reaction: quiet, medium and loud passages side by side differ
  clearly in size, width and light, and the curves stay curves. The plate is no target for camera, layout or tone.
- **The floor may mirror, as an option** (operator, 21 Dec: "is the light floor optionally reflective? Optionally, I
  don't intend for the showcase preset to have that."): off in Shadow Theatre.

## Limits and ceiling

| Host | Limits it takes | What the host has left | Ceiling at 4K, RTX 4090 |
| --- | --- | --- | --- |
| Waveform | 1 pass (2 with the strays), 1 target, 1 sampler on the floor | about 28 of 128 passes, 6 of 12 targets, 12 of 16 floor samplers | shadow 0.25 ms; the whole mode 2.4 ms |
| Extruded Bubble with kelp | 2 passes, 1 target, 2 samplers on the rock (compare, and plain for the blocker's distance): 6 of its 16 | 83 of 128 passes (it uses 45), 5 of 12 targets (10 of 12 with opaque bubbles and FSR) | shadow 0.35 ms; the whole mode 3.9 ms |

Off, neither host has the pass, the target or the sampler. Measured (21 to 23 Dec, 4K): Shadow Theatre 1.59 ms, its
shadow 0.25 to 0.27; Canopy Cut 4.8 ms, 5.1 at the 90th percentile
([Benchmarks](../../Reference/Benchmarks.md#what-each-visualizer-costs)), 5.8 in music with the card shared.

**The core's limits** (ABI 65; fields: ABI 84) were sized for all planned primitives in the fullest Extruded Bubble
scene: 128 passes (the missing-mesh mask is a bit set of that size, `PassMask`), 32 storage buffers, 12 targets, 16
storage images, 8 streams, 1024 record fields. They are caps: a program pays only for what it declares. The limits
within a pass are 8 compute bindings and 16 samplers.

## What is built

Vulkan only. A mode takes the pieces it needs; Waveform uses the light map, Extruded Bubble's shelf the depth map.

- **The core**: a target may hold a depth alone (`ModeTarget("map", (), size=..., depth=True, allocation="exact")`,
  cleared as its first run of a frame begins), a sampler may compare a depth (`PassSampler(..., compare="less_equal")`
  read by a `sampler2DShadow`: "reference <compare> stored", so `less_equal` is lit) and a pass may bias the depth it
  writes. The reasons it refuses with are the harness's `refusals`.
- **The light's view** (`rendering/native/light_fit.py`): laid round what casts, cut to where it can land. Its texel's
  size takes eight steps a doubling and its corner moves by whole texels, so nothing crawls as the camera
  turns or the bounds breathe. A map read through its levels moves by whole blocks of the coarsest level read
  (`light_block`): by single texels its soft edges crept by 3 % of full light.
- **Laid on a floor** (`fit_light(..., on_floor=True)`): for a map that shadows a level floor alone. Face-on to
  a low light each texel covers a floor strip 3 to 5 times longer than wide, which showed as teeth along an edge; laid
  on the floor itself the texels are square there. A wider least blur, and splitting a sheet's pieces where its edges
  cross, did not cure it.
- **Reading it** (`rendering/gl_programs/light_view_glsl.py`): `LIGHT_DEPTH_GLSL` for solid casters (each tap compared
  at the receiver's own depth there, so a surface needs no pipeline bias; the blocker's distance widens the edge) and
  `LIGHT_THROUGH_GLSL` for see-through ones (light left, and an edge as wide as its caster is high). Past the map's edge
  everything is lit. The light map is read as a smooth curve between its cells.
- **Proof** (`shadow_map_check.py`, half a minute): against rays cast at the same shapes, under four suns, three
  cameras, two map sizes, one tap and wide: 33 of 18 million lit pixels wrong and 1 of 1 million dark ones; without the
  receiver's slope 16,826 of 325,000 speckle. Six steps of breathing bounds change no pixel; an unsnapped view changes
  thousands.

## Shadow Theatre, as built

Its controls are in [Waveform
Ribbon](../../Reference/Waveform_Ribbon.md#folds-cloth-key-light-floor-water-stones-smoke-and-camera). Tests:
`tests/test_waveform_key_light.py`, `test_waveform_axial_projection.py`, `test_waveform_full_orbit.py`.

- **One shade, not layers.** The map holds how much of a place is covered and, apart from it, by how many sheets; the
  floor makes one shade of them (`lightSheetsLeft`). Fold Shade says how much of its own shade each sheet behind the
  first adds. The outline is read as wide as the height makes it, the number of sheets over the widest disc, small gaps
  shut in all round are filled (`CLOSED`), sheets count for more near the floor (`NEAR_LAYERS`), a thread's gleam blends
  into its neighbours' (`THREADS_BLEND`), high cloth is paled less (`HIGH_LIGHTER`). A light at 36 degrees keeps the
  throw short and dense at the contact. The widest edge is the same at every card size and quality
  (`SHADOW_SOFTEST`). Thread lines are drawn only where a single sheet shades (`lightThreads`), or two sheets' lines
  cross in a grid.
- **The ribbon leads, the shadow answers:** too heavy a shadow was refused twice.
- **Cloth:** the first ribbon is gauze and the rest close cloth, since two open patterns beat in rings. A small pass
  (`ribbon_front`) records which sheet is nearest; one behind it keeps its colour, light and rims and draws its weave
  evened out (`clothThreads`). Hiding the sheets behind altogether cured the weave and lost the look (operator, 21 Dec:
  "your most recent mocks look worse?").
- **The cloth's shape comes before its light** (operator: "Your cloth shaping is still extremely poor"): sheets roll
  evenly along their length, each a step behind the next, so edges cross and undersides show; a waist is a true knot,
  the sheets fan from it, and every second one may stay open.
- **Curves, never spikes, dents or blocks** (operator, 21 Dec: "We can still react heavily while being smoothly
  curved"):
  - Too few strips across a curled sheet make its outline hop: cloth takes 48 across and 3 along each knot, ribbons of
    light 16 by 4.
  - Variety belongs into each knot's depth and tightness and each fold's width and rise, never into fold lengths.
  - Width, height and light may follow the music hard; roll and fold length may not. The music's height sharpens
    nothing.
  - "Edge-on" by the eye's own ray is not where the picture draws it edge-on, because the axial projection bends the
    line of sight: `pictureSlant` takes it from the projection.
- **Edges of cloth** on a floor far above white, where half a covered pixel still shows white:
  - Cloth fades itself out over its last pixels, at its cut edges and where it folds away (`weaveOutline`); the distance
    is worked out from the curl itself, r s^2 / 2 inside the outline (`foldPixels`), not from how fast the slant changes
    from pixel to pixel.
  - Light and body fade at different rates (`EDGE_BODY`, `EDGE_LIGHT`), or a black fringe is left over a sheet behind;
    thin rims stand three pixels wide, because one of a single pixel vanishes in that fade.
  - `vFacing` is read inside the triangle; a thread's shading comes back to flat between threads; threads even out
    before they are three pixels apart; a sheet more than half gone at a pixel no longer counts as the nearest.
  - Rims fade in a fold's last pixels, and light painted on cloth levels off just above white before its outline fades
    (`CLOTH_PAINT_CEILING`); its halo keeps the full light.
- **Skipped where nothing shows:** the reflection of a floor that reflects nothing (`Floor.reflects`), the reflected
  light where cloth stands alone (`light_mirrored`). Both follow a setting's loud end, never the moment, so music
  passing through 0 resizes no target.
- **VRS is safe here:** it coarsens Waveform's floor alone (2x1), never the cloth. **DLSS does not pay on Waveform**
  (operator asked, 21 Dec): the smaller input saves 0.67 ms and its own evaluate took 0.94.

## Canopy Cut, as built

How the shelf works, its current, its slabs, crevices, bubbles and light: [The sunlit
shelf](../../Reference/Extruded_Bubble/Kelp_Habitat.md#the-sunlit-shelf). What the upscalers are told of it: [the
guide](../../Guides/Upscalers_DLSS_FSR.md#what-the-upscalers-are-told-of-motion-22-dec).

- **The light grid cannot hold a leaf's shadow.** Its columns fan from one place at 0.87 degrees each: on the shelf a
  column is 0.27 to 1.3 units wide and a blade about 0.9. Parallel columns over the ledge alone were readable but
  washed out, at about 0.8 ms. The depth map, 0.016 units a texel, holds the edge.
- **Only the sun's light is taken away;** the caustics lie in it, so they go on moving beside a shadow and stop in it.
- **Mesh shaders were weighed for the 14 slabs and left:** few, unchanging slabs give nothing to cull.
- **One current** (operator, 22 Dec): kelp, surface and bubbles go one way. The surface has a clock of its own ("the
  surface also still moves too fast regardless of music power"): slow at rest and barely quicker loud; the music moves
  swell height, glints and light. To measure the surface's speed, leave the bead columns out of the crop.
- **A trap:** rounding carried a dot product past 1 and an odd power of `1 - lean` was not a number: lone black pixels
  and holes in beads on every clear glass. Capped (`glassLean`, `sceneShade`, `sceneEnvironmentLight`, Extruded
  Spectrum's `fresnel`; tested).
