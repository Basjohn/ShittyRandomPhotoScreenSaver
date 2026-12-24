# N6.2 · Static geometry and materials

## Summary

The checklist for static geometry and materials (step 10). Its first consumer, the Kelp Cathedral habitat in Extruded
Bubble, is **done** (18 Dec; see [Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md)). What is left is the
retained mesh route's own proof (API validation and cost), which waits for the first consumer that sends a mesh: Kelp
uses compute buffers, not that route.

## Index

- [Scope and status](#scope-and-status)
- [Concrete Rain's street: what others can use](#concrete-rains-street-what-others-can-use)
- [Kelp Cathedral](#kelp-cathedral)
- [Operator-selected primary goal · Kelp Cathedral](#operator-selected-primary-goal--kelp-cathedral)

## Scope and status

[Kelp Cathedral concept](Mockups.md#kelp-cathedral) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Step 10.** Extruded Bubble's habitat is worked out in the core's compute entries and drawn from their buffers, so it
uses none of the retained mesh route. The two boxes here are that route's own open proof, held until the first consumer
that sends a mesh (none is scheduled; not on the primitives' path) (`core/scene_geometry.py`,
`native/core/src/mesh_buffers.cpp`). Later chamber or street consumers do not justify building whole modes here.

- [ ] Rerun the static scene round with validation: `mesh_buffer_check.py --apis vulkan --rounds static_scene
  --require-validation --layer-path
  D:\Temp\Scratch\SRPSS\native_spike\validation_layers\extracted` (the layer is on this machine; the stored run,
  `native_core/n3_2/20261212_n62_corner_final`, went without it). That run proves retained uploads, resize, loss/resend,
  orbit, contact shading and reversed normals/winding. Record CPU and GPU median and p90 at card size and
  4K with it: no cost is stored yet.
- [ ] Reuse `core/scene_geometry.py`'s Y-up, CCW and unfolded-receiver conventions for the admitted
  consumer. Measure upload bytes, card and 4K performance at the selected detail tiers before integration.
  Extend the construction to skyline or tunnel slices only for a scheduled consumer.

## Concrete Rain's street: what others can use

The operator asked on 24 Dec whether the mode's mechanisms were adopted or left "one offing ... in some dirty corner".
Read in the code that day: the foundations it needed are the core's and every mode's, the street itself is its own.

| Mechanism | Where | Who can use it today |
|---|---|---|
| Heavy shaders compiled on threads of their own while the old picture stays; up to 16 images in a pass; a compute pass that writes its own depth into the scaled scene | native core (ABI 84 to 88) | every native mode |
| Whole-scene DLSS and FSR for a scene that is one full-screen pass, with motion vectors for what moves on it | core and [the guide](../../Guides/Upscalers_DLSS_FSR.md) | every native mode |
| How strong a hit is and how loud a voice sings, on fixed scales | `heard_music.py` | shared: Neon Lake takes it |
| Thick liquid that necks, joins and lets drops go | `liquid_body.py` ([E30](../../Reference/Primitives.md)) | written for any mode; Concrete Rain is the only one yet |
| A place marched once over many frames and kept, a view that moves without starting from the dark (`concrete_past.py`, the bands in `concrete_street.py`, the steps in `concrete_rain_program.py`) | the mode's own files | nobody: the parts are general, their names, sizes and lamps are the street's |
| Wet ground: reflected light in long columns, puddles, running waves, struck rings (`concrete_water.py`) | the mode's own files | nobody |
| Rain lit by the lamps behind it, splashes, a window with a figure behind the blind | the mode's own files | nobody |

- [ ] **Lift, when the second user comes and not before** (each piece moves as it is, Concrete Rain drawn to the byte as
  before): first the wet ground, whose next user is Smoke Signals' floor (a soft reflection of a city at night); then
  the marched and kept place, with the first new mode or preset that is a place; the lit rain with the first scene that
  wants weather. A shared text without a second user would be shaped by guessing.
- [ ] **Shared helpers that still live in Extruded Bubble's files** (`_ByIdentity`, `_ReadMemo`, `member_name`,
  `instance_name`, `upscale_method`; five modes take them from there): move them to a module of their own under
  `rendering/native/`, when the ice's builder is out of those files.

## Kelp Cathedral

How the habitat is made, its controls and its rules: [Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md).
Presets: Kelp Cathedral and Kelp Cathedral Soft Focus. Milestones on the branch to go back to: tags
`kelp-cathedral-milestone-1` and `-2`.

- **GPU ceiling, whole mode at 4K with the habitat on: 5.5 ms** median, timestamps over 240 frames. Measured 17 Dec at
  full clock, median and 90th percentile. Withering: 4.97 and 5.54 at home, 4.88 and 5.47 a quarter round, 5.20 and 5.86
  on the far side. Blurred: 4.61 and 5.17, 5.59 and 6.16, 6.48 and 7.43. Without the habitat 3.5 to 4.7. The blurred far
  side stays over the ceiling: what it costs is rock, leaves and water in plain sight plus 0.8 for the near layer, so
  less of it would be a plainer look. Night Water's new look at its loudest moment: 9.50 against the shipped 9.33; Deep
  Red Ocean 6.26 against 9.04.
- Atmosphere below 0.5 draws both glass looks and blends them (`shadeBubble`): measured 18 Dec at 4K, Ember Drift's
  shells take 5.9 ms with its look against 2.8 without, less the near layer's 1.5 that variant does not run, so about
  1.6 ms more in all. Twelve soft taps instead of 48 (`behindSoft`) would save about 1.0, the clear glass alone 3.6;
  both change pixels, so neither is taken without a look check. A first measurement (16.3 against 13.6) was taken with
  the GPU below its steady clock.
- Mesh-only detail stays out: it needs a capability admission under [N6.7](N6_7_Mesh.md), which Kelp does not bring
  forward. [N4.h](N4_h_Shadows.md)'s depth map stays for its own consumers; the light grid serves Kelp.

## [Operator-selected primary goal · Kelp Cathedral](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png)

- [x] **Done (18 Dec; the operator, 20 Dec: long done).** It shipped as Kelp Cathedral
  and Kelp Cathedral Soft Focus (Preset 2, the operator's Auto Rotate speed and saved camera), and its uplift reached
  the older presets: Night Water, Deep Red Ocean and both kelp presets (accepted 17 Dec), presets 2 to 5 and 7 and Ember
  Drift (18 Dec). The 17 Dec scorecard and its open sub-items were left unticked here after that, so this page named
  Kelp as the next work on 20 Dec; the history is in git.
