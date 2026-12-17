# N6.2 · Static geometry and materials

## Summary

The checklist for static geometry and materials (step 10), centred on the Kelp Cathedral habitat in Extruded Bubble. It
records that the retained-scene source proof covers uploads, resize and loss on both graphics APIs while API validation
and cost remain open. It then builds the rooted kelp, its bend controls and the stepped receiver shelves, and judges the
result against the operator-selected target.

## Index

- [Scope and status](#scope-and-status)
- [Habitat design (17 Dec)](#habitat-design-17-dec)
- [Kelp Cathedral](#kelp-cathedral)
- [Operator-selected primary goal · Kelp Cathedral](#operator-selected-primary-goal--kelp-cathedral)

## Scope and status

[Kelp Cathedral concept](Mockups.md#kelp-cathedral) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Step 10.** Build retained geometry for an actual scene. `rendering/native/mode.py`, `native/core/src/mesh_buffers.cpp`
and the resource keys in `rendering/native/shockwave_grid_program.py` show the mesh/upload seam. What Kelp adds (checked
16 Dec): EB's first retained mesh, its keys and its own geometry pass (EB draws only streams today, Neon Lake's
`meshes()` is the one precedent); rock slope, stalk and frond builders in `core/scene_geometry.py`, which builds only a
floor and wall corner; and a choice about EB's probe, whose cube has no depth, so kelp would not show in reflections.
Bend state stays derived from the record: EB registers no `on_state_lost`. To settle before code (17 Dec): those
builders would make the habitat in Python, which the [native core first](../../Guardrails.md#non-negotiable-boundaries)
rule does not allow. A small fixed template mesh sent once is data; where the rock rises, where a root stands and how a
stalk curves and bends are the core's, worked out once a change and bent from the record's few numbers, as Neon Lake's
Growth settles its sites. EB has 10 of 48 passes, 3 of 16 storage buffers and all 8 meshes free. Kelp is Vulkan only:
its enable control names the need, and on OpenGL EB draws as it does today. Preserve EB's accepted camera and framing.
Later chamber or street consumers do not justify building whole modes here.

- [ ] Rerun the static scene round with validation: `mesh_buffer_check.py --apis vulkan --rounds static_scene
  --require-validation --layer-path
  D:\Temp\Scratch\SRPSS\native_spike\validation_layers\extracted` (the layer is on this machine; the stored run,
  `native_core/n3_2/20261212_n62_corner_final`, went without it). That run proves retained uploads, resize, loss/resend,
  orbit, contact shading and reversed normals/winding on both APIs. Record CPU and GPU median and p90 at card size and
  4K with it: no cost is stored yet.
- [ ] Reuse `core/scene_geometry.py`'s Y-up, CCW and unfolded-receiver conventions for the admitted
  consumer. Measure upload bytes, card and 4K performance at the selected detail tiers before integration.
  Extend the construction to skyline or tunnel slices only for a scheduled consumer.

## Habitat design (17 Dec)

Settled before code, against the goal picture and Extruded Bubble's own frame (drawn 17 Dec with the goal's camera: its
surface, window of light and rays already carry the picture's water; it is too bright and has no ground).

- **Who does what.** Two compute entries settle the habitat once a change: the ground (a world grid's heights and
  normals) and the plants (each root stands on that ground). The vertex stages draw rock, stalks and blades straight
  from those two buffers, with no mesh, and bend them each frame. Python sends one layout key, the draw counts and the
  current's phase, bend and flutter: at most eight fields, all read from followers the simulation already has. No new
  simulation and no change to the bubbles' music response.
- **Ground.** One height function in the fixed world: a valley under the open middle, slopes climbing at both sides,
  boulders and ledges from warped noise. The grid is fixed in the world, denser inside the tank, so nothing swims when
  the camera moves. Back faces are culled, so a camera inside a slope sees the water.
- **Plants.** A seeded sequence tries places until one is admitted by slope, root zone and the open corridor. A stalk
  is a ribbon shaded round. A blade is a strip four columns wide, curved in closed form, ruffled more toward its
  margins and attached at its stalk's own bent point, so it can never come loose. Tufts are plants without a stalk.
- **Light.** Everything is lit from the bright window in the surface, so both sides are lit from the middle, as in the
  goal. A blade is thin: light behind it comes through yellow-green, its margins and ripples brightest, its midrib dark.
  Rock is near black with small wet highlights. Water between the eye and a surface veils it toward the same water
  colour and rays the backdrop draws, from one shared function.
- **Order in the frame.** After the backdrop and before the specks, writing the scene's depth: specks, glass and trails
  then test against it, and the glass refracts the habitat. With the habitat off the program is today's, to the pass.
- **Core limits.** One of each is left over on purpose. Passes: 5 of the 10 free (two compute, three draws), leaving
  5 for the shadow map (N4.h). Storage buffers: 2 of the 3 free. Targets: none (a shadow target needs the limit
  raised). Meshes: none. No C++ change for this step.
- **Known gaps.** The bubbles' mirror cube has no depth, so kelp is not reflected in them; the blurred near layer is
  composed after the scene, so a near bubble always covers a leaf. Judge both on the finished picture first.
- **Blocked light (17 Dec, after the operator's "still cartoonish and amateurish compared to the mock").** Nothing in
  the scene shadowed anything: a leaf was lit through the leaves over it, the rays went through the stands. The source
  is an opening several units wide a few units up, so its shadows are soft by nature and a depth map's hard edge would
  have to be blurred away again. Kelp therefore gets a **light grid**: a 3D image whose columns follow the light from
  where the rays meet, through the opening, down. Each record one compute entry lays the bent leaves, stalks and tufts
  into it, a second runs down every column (rock blocks too) and leaves how much light arrives at each place. Rock,
  stalks, leaves and the rays all read that one image, so they always agree. Compute, storage images and their sampling
  exist (the Ribbons' fog): no core change. [N4.h](N4_h_Shadows.md)'s depth map stays for its own consumers.
- **Relief worked out once (17 Dec).** Per-pixel noise cannot carry enough sizes of detail without shimmer and cost.
  The stone's and the leaf's fine relief are tiles the core computes once a change, each with its smaller copies, read
  by the draws; their shine comes from that relief and not from drawn lines.
- [ ] Record the mode's cost today at 4K, then set the whole mode's **GPU ceiling** with the habitat on here.

## Kelp Cathedral

- [ ] Place a seeded rooted habitat inside EB's scene coordinates. Attach tapered flexible stalks and individual
  translucent fronds to retained roots. Separate dynamic bend data from static geometry. Keep bubble corridors,
  local depth and the [shadow](N4_h_Shadows.md) and [shaft](N4_k_Shafts.md) inputs coherent.
- [ ] Provide coverage, form, material, participation, current, phrase bend and onset flutter controls. Probe anchored
  bases, moving tips, leaf attachment, spatial variation, lag and recovery. Inspect occlusion near and far while
  orbiting. Bound segments and shadow draws. Use [shared proof](README.md#shared-proof-for-primitive-sheets).
- [ ] Use existing native geometry for this step. Any later mesh-only enhancement needs explicit capability
  admission under [N6.7](N6_7_Mesh.md). Kelp does not bring that harness forward.

## [Operator-selected primary goal · Kelp Cathedral](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png)

The operator replaced the first, brighter goal with this darker one on 16 Dec (the old picture is kept as
`Kelp_CathedralOLD.png`, no longer a target). Operator, 17 Dec: hold it strictly to the picture's fidelity in the end;
its one flaw is that a few bubbles are missing close to us (below).

- [ ] Match the upward view with Camera Position and Camera Field of View. Keep Sunlit Surface overhead with one small
  pale core just right of centre, its ripples falling to black before the corners. The water is deep teal in the middle
  and near black at the sides. The rays are a dim, broken fan that dissolves about two thirds of the way down.
- [ ] In the water behind, bubbles stay small and single: about a dozen thin-rimmed ones (the largest about 3 % of the
  card's width) and some six thin chains of tiny beads, via Stream Source → End, Bubble Spread and Stream Lanes. **In
  front, close to us, add what the picture lacks (operator, 17 Dec): 2 or 3 big bubbles and 7 or 8 small ones, no
  more.** They are the same clear, thin-rimmed glass, sharp enough to read, off the lit middle, and at different depths.
  No doublets.
- [ ] In `rendering/native/extruded_bubble_program.py` add rough rock slopes climbing into both lower corners, with a
  low valley between them, nearly black with small wet highlights, and planted root zones on them. Kelp is slender, with
  long narrow ruffled blades: a few near stands at each side catch green light on their upper edges only, the stands
  behind are silhouettes that fade into the water, and short tufts stand on the valley floor. Leave the lit middle open
  and no leaf across the light. Check the rim light against the same water light, then orbit to verify depth,
  attachments and moving shadows.
- [ ] **Hold together while orbiting (operator, 17 Dec).** "The light rays are inconsistent when you orbit as is the
  surface view and even bubble emission. The first and last presets of EB look very good but only if you do not orbit
  them because then everything falls apart. Ideally Kelp Cathedral will not have these weaknesses." Test: one held
  moment drawn round a full turn and over the tilt range. The rays leave the same window and cross the same water, the
  surface is one plane with one bright opening, and the stream rises through the same places, from every side.
- [ ] **Bubbles belong to the water (operator, 17 Dec).** They "don't feel like they take in the atmosphere or overall
  lighting". A shell shows the water, kelp and rock round it, takes the light's colour and patches where it stands, and
  fades into the haze with distance as a leaf beside it does. No bright ring where the water round it is dark.
- [ ] **Match the mock close up (operator, 17 Dec, from the frames).** Judge each at 3x beside the mock, never only the
  whole frame:
  - rays: "You cannot compromise coverage or quality of rays." "Light is broad with some parts of it being brighter
    making streaks seem to appear but not compromising coverage, it also has a depth mist of sorts the deeper you go
    into the distance." One unbroken volume of light, brighter in parts, never separate streaks with dark gaps; the
    water veils what stands further off;
  - leaves: "worse than in the mock on the leaves, their details and colours. Their shape and lighting has a lot of
    room to improve." A clean lance shape with a long tip, finely scalloped lit margins, one dark midrib, veins sweeping
    forward, deep green to yellow-green where light comes through;
  - microbubble streams: the mode's own, at least four dense columns of small rings;
  - rock: rounded near-black boulders, light only in fine points along the wet lips, weed on the tops.
  - "You are FAR too quick to think you have parity in all respects!" Before parity is claimed, a critical second pair
    of eyes (the operator asked for one) compares the frame with the mock area by area; its findings are worked off
    here.
- [ ] **Before the merge (operator, 17 Dec): "if your merges would change existing effects you must show me and get me
  to accept a webp of Preset 1 and Preset 8 first with those changes."** And: "Older presets differing is not bad", "the
  important thing is to show me the difference and I can approve or disapprove it with the webps". Offered to the older
  presets as uplift: Fixed Light Place with its murky water and sliver surface, Atmosphere (clear bubbles that soften by
  themselves) and Lanes. Shown as before and after WebPs of Presets 1 and 8; nothing of it lands in an older preset
  before the operator's yes.
- [ ] Most of the picture is dark: check the gradients for banding on an SDR display, and that silhouettes still
  separate from the water at card size.
- [ ] Capture habitat off and on with one seed and camera: off draws EB as it does today. Judge the full composition
      against the PNG above. [Canopy Cut](N4_h_Shadows.md) isolates directional shadows only.
