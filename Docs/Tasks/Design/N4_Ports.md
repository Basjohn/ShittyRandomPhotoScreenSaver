# N4 · What the ported parts still lack

## Summary

Bubble's sampling, Waveform's ribbons and fog, the compacted populations, Neon Lake's terrain, the glass of Extruded
Bubble and the photo environments are all ported and shipped. What is left of them is here: the scenes their harnesses
do not have yet, each a box, and the notes of the study presets, which are deferred.

## Index

- [Scope and status](#scope-and-status)
- [Gaps in the harnesses](#gaps-in-the-harnesses)
- [Deferred studies](#deferred-studies)
  - [Cold Sparks](#cold-sparks)
  - [Bias Cut](#bias-cut)
  - [First Drops](#first-drops)
  - [Contour Map](#contour-map)
  - [Lightwell](#lightwell)
  - [Glass Choir](#glass-choir)
  - [Facet Atlas and Night Skyline](#facet-atlas-and-night-skyline)
  - [Fine fog and Veil Study](#fine-fog-and-veil-study)

## Scope and status

The parts themselves, their owners and their rules are in the [catalogue](../../Reference/Primitives.md) (E4, E10 to
E12, E15 to E18, E24) and the [playbook](../../Guides/Native_Port_Playbook.md). Wet receivers and the mirror have [a
sheet of their own](N4_d_Receivers.md). No box here holds up a preset: each is a check that is missing, taken when its
harness is open anyway or when somebody changes the part.

## Gaps in the harnesses

All of it is harness work on Vulkan, with the [shared proof](README.md#shared-proof-for-primitive-sheets)'s rules.
Harness names stand under `native/core/python/`.

- [ ] **Ribbons.** `waveform_check.py` holds only the `item` round. Give it the ribbon history at its wrap, one through
  several ribbons, repeated knots, steep turns and reversed travel; compare centre, edges and
  reflected positions, and look at the near end's joins in motion. Control: one continuous index shifted. The way there:
  `core/ribbon_packet.py`, `rendering/quick/scene3d/waveform_plan.py::frame_geometry`,
  `rendering/quick/visualizer/native_route.py::waveform_program`.
- [ ] **Compacted populations.** The command's count and the members' order against a CPU reference at no member, a few,
  all, and a number that is no multiple of the workgroup (`compute_pass_check.py`;
  `rendering/quick/transitions/native_scene.py::NativeScenePopulation`).
- [ ] **What compaction saves.** No figure exists at the same count: compacted indirect against the largest draw with
  culling in the vertex stage, one million sprites, same seed, same visible set and equal pixels; scan, scatter, draw
  and the whole. A new population is compacted only where such a figure pays for it.
- [ ] **Terrain.** `float_texture_check.py` has no ramp, corner spike or brush stroke across a tile's edge: check
  refinement borders, normals, reflections and the shoreline from above and from a grazing eye. Control: an axis
  reversed or the delta left out. The way there: `rendering/native/shockwave_grid_program.py::meshes`, `resources`,
  `shockwave_grid_values.py::terrain_textures`.
- [ ] **Fog.** Constant, empty and lopsided density slices against the component reference: transmittance and in-scatter
  from front to back, edges, depth limits, the mirrored view (`compute_pass_check.py` has the volume scene,
  `waveform_check.py` none). Control: the two views swapped. The way there: `waveform_program`'s medium and integrate
  pairs, `waveform_plan.py::fog_volume_values`.
- [ ] **Glass.** One sphere, near over far and a glancing camera over a lopsided bright and dark ground in
  `eb_core_check.py`: silhouette, what hides what, and light across the borders of the shell variants in motion.
  Control: a normal reversed.
- [ ] **Photo environments.** `n53_core_check.py` with two lopsided pictures, a fade between them, a change of size and
  one replaced in the middle of a fade: orientation, both ends, and no pixel of an older picture where the one before is
  missing. Control: the two slots swapped.

## Deferred studies

**Deferred** (operator, 27 Dec: [Future Work](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)).
None of this is work now; the notes are kept so that nothing has to be found again. What each must show: [the
matrix](ProofPresets.md#deferred) and [the gallery](Mockups.md). Notes of the others stand in their own sheets: [Probe
Room and Shoreline](N4_d_Receivers.md#deferred-views), [Blue Vault](N4_k_Shafts.md#deferred-blue-vault), [Smoke
Signals](N6_3_Smoke.md), [Violet Storm](N6_Parked.md).

### Cold Sparks

Bubble, [picture](Plates/Bubble_Sampling.jpg). White Outline Colour and Specular Colour, separate Big and Small Bubble
Border widths, a dark blue field, low Particle Density. Glow on, Glow Spread tuned until single points have a soft skirt
round a distinct core; Ghost Opacity low enough to tell faint rings apart. It needs no new effect: the pass already
reads `u_ambient_texture` (RGBA8 coverage) and `u_ambient_light` (RGBA16F radiance), both linearly. Hold seed and camera
still, switch Glow, then look at a fractional scale.

### Bias Cut

Waveform, [picture](Plates/Bias_Cut.jpg). An oblique Camera Position without Auto Orbit, Sheet Width wide, Local
Twisting and Depth Bending raised, Sheet Camber tuned until the broad near face is almost edge-on; ruby and champagne
Gradient Nodes; Rim Light and Filament Fineness against a dim mirror floor. `frame_geometry` serves both views, no new
strip type. Free Strands off, follow both edges through the twist and its reflection.

### First Drops

Neon Lake, [picture, top](Plates/Lake_Studies.jpg). A low red dotted bank from the terrain editor, Vertex Colour, a
restrained Shore Glow, Idle Swell reduced, enough open water for three staggered impacts from near to far. Its crowns,
rebound and spray exist: they are [Rainfall Echo](N6_1_Surface.md#rainfall-echo)'s rain
(`rendering/gl_programs/neon_rain.py`). Left is the preset, and a look at how the last drops go when births stop.

### Contour Map

Neon Lake, [picture, bottom](Plates/Lake_Studies.jpg). Opposing rounded shoulders in the terrain editor that form a
narrow S-shaped channel; the view raised, Water Colour dark, Contour Lines and Shore Glow tuned, terrain reaction off.
It uses `meshes` and `terrain_textures` as they are; sweep Surface Detail and Terrain Detail and watch each inside bend
for cracks and stray water.

### Lightwell

Waveform, [picture](Plates/Lightwell.jpg). A low gold band before two higher blue ones with Ribbon Cards, Ribbon
Separation, Depth Bending and an angled camera; Night Atmosphere on, Density, Ground Diffusion and Local Light tuned
until the far crests scatter blue and the near gold filaments stay sharp. No new fog producer. Compare main and mirror
at one held pose, then Local Light alone reduced, to tell a fault of density from one of light.

### Glass Choir

Extruded Bubble, [picture, upper right](Plates/EB_Studies.jpg). Near and far shells apart by Bubble Spread, Large Size
and Size Variety, a bright oblique beam across a dark Depth Colour, Clarity up, Rim Glow down. Follow one stripe through
`scene3d_optics.py` on each shell; with refraction off in the harness it straightens. The shell draws run through
`rendering/native/extruded_bubble_program.py`; their GLSL is assembled in `rendering/gl_programs/`
(`extruded_bubble_{water,shade,glass,populations}_glsl.py` with `scene3d_spheres.py`, `scene3d_optics.py`,
`scene3d_water.py`).

### Facet Atlas and Night Skyline

[Picture](Plates/Backdrops.jpg). Both modes share backdrop, pixels and crossfade
(`rendering/native/extruded_spectrum_values.py`, `Reflection`); neither study needs another environment or caster.

- **Facet Atlas,** Sphere: a diagonal red stripe and a pale strip on opposite sides of a dark test backdrop, the Sphere
  tilted, Polished, Mirror Cubes raised until both colours read on different faces. With Mirror Cubes at zero the
  backdrop stays and the reflected stripes go.
- **Night Skyline,** Extruded Spectrum: a lopsided blurred city photo, turned to show Bar Depth, three separate peaks,
  no Ghosting, Gloss and Mirror Faces raised, Reflection tuned by itself.

### Fine fog and Veil Study

Waveform, [picture](Plates/Veil_Study.jpg). The coarse fog exists; the fine one, a detail march at reduced size put back
together by depth, is not begun. Smoke does not stand on it. Its texts wait in `rendering/gl_programs/fog_volume.py`
(`fog_march_source`, `FOG_MARCH_*`, `FOG_COMPOSITE_*`, `fog_detail_noise`), the class that drew them in git
(`git show 09b9b2512:tools/gl_reference/fog_volume.py`, `FogMarch`); the core's level handling is in
`native/core/src/post_stages.cpp`, its depth in `scene_targets.cpp`.

1. **In a harness first:** depth limits and the mapping of content to allocation, the nearest surface at multisampled
   edges, valid texel centres for odd sizes and padded edges; resolve before sampling. A depth step beside a naive
   bilinear enlargement shows the leak it must not have.
2. **The march** into a bounded reduced target: the coarse medium and its steady share as they are (the steady share is
   never eroded, [E15](../../Reference/Primitives.md#e15)), integrated to the depth limit, in-scatter and transmittance
   rebuilt by depth, composited once. Clear air changes nothing, an opaque foreground stays clean, a thin moving strip
   has no halo and does not blink.
3. **The same rules for reduced bloom, reflection blur and wide glows** where they are touched, each layer checked by
   itself. Lines, dots, rims, particles and interface stay at full resolution. A cheaper level chain that exists is not
   replaced without measuring it.
4. **Cost:** time by stage, target bytes, bandwidth, the whole frame. A saving that only moves work to the composite, or
   thins steady fog, is refused.

**Veil Study itself:** a shallow camera above the wet floor, two Ribbon Cards crossing silver before broad blue
filaments, a warmer tint pushed into the haze by Gradient Nodes and Mist Gradient, a few sharp Sparks near the crossing.
If the haze's colour cannot be told apart with the controls there are, that is a finding of its own, not one about the
reconstruction.
