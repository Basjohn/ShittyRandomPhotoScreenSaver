# N6.2 · Static geometry and materials

## Summary

The checklist for static geometry and materials (step 10), centred on the Kelp Cathedral habitat in Extruded Bubble. The
habitat is built and described in [Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md); what is left here is
closing its distance to the operator's goal picture, its cost and its proof. The retained-scene source proof covers
uploads, resize and loss on both graphics APIs; API validation and cost remain open.

## Index

- [Scope and status](#scope-and-status)
- [Kelp Cathedral](#kelp-cathedral)
- [Operator-selected primary goal · Kelp Cathedral](#operator-selected-primary-goal--kelp-cathedral)

## Scope and status

[Kelp Cathedral concept](Mockups.md#kelp-cathedral) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Step 10.** Extruded Bubble's habitat is worked out in the core's compute entries and drawn from their buffers, so it
uses none of the retained mesh route. The two boxes here are that route's own open proof, for the first consumer that
sends a mesh (`core/scene_geometry.py`, `native/core/src/mesh_buffers.cpp`). Later chamber or street consumers do not
justify building whole modes here.

- [ ] Rerun the static scene round with validation: `mesh_buffer_check.py --apis vulkan --rounds static_scene
  --require-validation --layer-path
  D:\Temp\Scratch\SRPSS\native_spike\validation_layers\extracted` (the layer is on this machine; the stored run,
  `native_core/n3_2/20261212_n62_corner_final`, went without it). That run proves retained uploads, resize, loss/resend,
  orbit, contact shading and reversed normals/winding on both APIs. Record CPU and GPU median and p90 at card size and
  4K with it: no cost is stored yet.
- [ ] Reuse `core/scene_geometry.py`'s Y-up, CCW and unfolded-receiver conventions for the admitted
  consumer. Measure upload bytes, card and 4K performance at the selected detail tiers before integration.
  Extend the construction to skyline or tunnel slices only for a scheduled consumer.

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
- [ ] **Atmosphere's cost in the shells pass** (measured 18 Dec at 4K, full clock, one loud moment, 150 frames): on
      Ember Drift's dense bubbles Atmosphere adds about 6 ms to `shells` (8.9 against 3.0 with it off), and Lit Glass
      2.7 more on top of it (11.6). Ember Drift's audited new look (Atmosphere 0.4, Lit Glass 0.4, Stream Wander 0.5)
      therefore costs 16.3 ms against the shipped 13.6 and waits for this cut; presets 2 to 5 and 7 took their new looks
      at 2.3 to 7.8 ms less than before. Find what Atmosphere computes per shell fragment and cut it with the look
      unchanged (pixels against before); it is the first suspect for Soft Focus's blurred far side too. Then give Ember
      Drift its look.
- Mesh-only detail stays out: it needs a capability admission under [N6.7](N6_7_Mesh.md), which Kelp does not bring
  forward. [N4.h](N4_h_Shadows.md)'s depth map stays for its own consumers; the light grid serves Kelp.

## [Operator-selected primary goal · Kelp Cathedral](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png)

The operator replaced the first, brighter goal with this darker one on 16 Dec (the old picture is kept as
`Kelp_CathedralOLD.png`, no longer a target). Operator, 17 Dec: hold it strictly to the picture's fidelity in the end;
its one flaw is that a few bubbles are missing close to us (below).

- [ ] **Distance still open against the picture (fifth critical comparison, 17 Dec; 10 is the picture itself):** light
  and rays 7, surface 6, depth 7, rock 5, leaves 5, stalks 5, undergrowth 5, far kelp 7, bubbles 7, microbubbles 5,
  colour 7, composition 7, other sides 6. Worked on since: the opening broken into slivers, blades lit in patches,
  knots in the stalks, lit silt over the floor, fewer stands before the eye. Open, most valuable first:
  - rock: smooth slabs where the picture has craggy rounded boulders, every fleck of light leaning the same way, and the
    right-hand boulder still behind leaves;
  - leaves: broad twisted ribbons with a plain midrib, one or two of them the brightest things in the frame;
  - microbubbles: clustered strands that wobble, with small rings among the dots;
  - stalks: thicker, waving, with sheaths; rays: mottled, wider, reaching two thirds of the way down.
- [ ] **In front, close to us, 2 or 3 big bubbles and 7 or 8 small ones, no more (operator, 17 Dec).** At the home view
  this holds at most moments; count it over a minute, and thin the dozen big ones that gather in views from the side.
- [ ] **The other older presets have had no offer yet** (Deep Water, Soft Rays, Abyss, Looking Down, Ember Drift, Indie
      Gogo; [how](README.md#how-a-primitives-gains-reach-the-other-presets)). Accepted and merged 17 Dec ("Fantastic
      work from the stills I've seen"): Night Water with the fixed wide light, Wavelets and Murk; Deep Red Ocean with
      Atmosphere; both kelp presets.
- [ ] "You are FAR too quick to think you have parity in all respects!" Judge each area at 3x beside the picture, never
  only the whole frame, and have a second pair of eyes do it again before parity is claimed. The operator's own words
  for each: rays "broad with some parts of it being brighter", never separate streaks, with "a depth mist of sorts";
  leaves "worse than in the mock", "their details and colours"; bubbles must "take in the atmosphere".
- [ ] **Hold together while orbiting (operator, 17 Dec).** Four sides are drawn and hold: one opening, one fan, one
  surface, no rock before the eye. Left: the full turn and the tilt range in one clip, watched for pops.
- [ ] Most of the picture is dark: check the gradients for banding on an SDR display, and that silhouettes still
  separate from the water at card size.
