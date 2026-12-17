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
Preset: Kelp Cathedral. Milestones on the branch to go back to: tags `kelp-cathedral-milestone-1` and `-2`.

- **GPU ceiling, whole mode at 4K with the habitat on: 5.5 ms** median, timestamps over 240 frames. Measured 17 Dec at
  full clock: 5.09 ms, 90th percentile 5.65, against 3.99 without the habitat. Night Water's new look at its loudest
  moment: 9.50 ms against the shipped 9.33.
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
- [ ] **Operator's review of the clips, 17 Dec ("Very good work overall").** Night Water: haze and murk kept, the dark
  gaps gone. Three things to do before the merge:
  - **Deep Red Ocean:** an improvement, but the second glint on the far side of each bubble is nearly gone, "so it seems
    like it has less depth". Give `clearGlass` the light's second image back: deep in the glass opposite the light
    (about 0.6 of the radius), hot at its heart, in the light's own colour. It shows with a fire-coloured light and
    fades out with a pale one (`glassPale`), so the kelp's glass stays as it is.
  - **Kelp near the camera:** today what stands between the eye and the middle goes down with the rock (`kelpSeen`,
    `left`); it costs nothing and the operator finds it "a very interesting feature". Make it a choice in the Studio,
    **Near Kelp: Withers or Blurs**, and ship **two presets**, the same scene with each. Blurs: nobody shrinks; a plant
    nearer than about 7 units leaves the solid draws and is drawn with the glass instead (`GLASS`, weighted overlap),
    softened by itself like the clear bubbles: leaf and stalk strips widened by the lens circle, their cover worked out
    across the strip, fading to nothing close to the eye. Two more passes (47 of the core's 48), no gather over the
    frame. The light grid's count follows the same choice. Measure both against the 5.5 ms ceiling.
  - **More bubbles in the kelp:** about 10 % more big and small ones; first count them over the first minute, since the
    operator wonders whether the clip was simply too early.
- [ ] **In front, close to us, 2 or 3 big bubbles and 7 or 8 small ones, no more (operator, 17 Dec).** At the home view
  this holds at most moments; count it over a minute, and thin the dozen big ones that gather in views from the side.
- [ ] "You are FAR too quick to think you have parity in all respects!" Judge each area at 3x beside the picture, never
  only the whole frame, and have a second pair of eyes do it again before parity is claimed. The operator's own words
  for each: rays "broad with some parts of it being brighter", never separate streaks, with "a depth mist of sorts";
  leaves "worse than in the mock", "their details and colours"; bubbles must "take in the atmosphere".
- [ ] **Hold together while orbiting (operator, 17 Dec).** Four sides are drawn and hold: one opening, one fan, one
  surface, no rock before the eye. Left: the full turn and the tilt range in one clip, watched for pops.
- [ ] **What lands in older presets (operator, 17 Dec):** "the important thing is to show me the difference and I can
  approve or disapprove it with the webps". Night Water with the whole new look was refused ("generally a loss outside
  of the better surface"), so it is offered the fixed light with a wide opening, the Wavelets and Murk, tuned against
  the operator's own older clip: broad soft beams that neither stand out nor smudge, its own glass kept. **Nothing is
  merged or pushed before it is at Parity+** (operator, 17 Dec). Blind comparison of the settled version: ahead
of the shipped one in seven points, level in two, behind only in likeness to the old picture. The clips wait for the
operator's yes. Deep Red Ocean is offered Atmosphere ("no degradation",
  "possible gain even"). Both wait for a yes on their before and after WebPs; the other older presets follow the same
  way.
- [ ] Most of the picture is dark: check the gradients for banding on an SDR display, and that silhouettes still
  separate from the water at card size.
