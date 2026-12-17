# N6.2 · Static geometry and materials

## Summary

The checklist for static geometry and materials (step 10), centred on the Kelp Cathedral habitat in Extruded Bubble. It
records that the retained-scene source proof covers uploads, resize and loss on both graphics APIs while API validation
and cost remain open. It then builds the rooted kelp, its bend controls and the stepped receiver shelves, and judges the
result against the operator-selected target.

## Index

- [Scope and status](#scope-and-status)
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
Growth settles its sites. EB has 10 of 48 passes, 3 of 16 storage buffers and all 8 meshes free. Preserve EB's accepted
camera and framing. Later chamber or street consumers do not justify building whole modes here.

- [ ] Rerun the static scene round with validation: `mesh_buffer_check.py --apis opengl vulkan --rounds static_scene
  --require-validation --layer-path
  D:\Temp\Scratch\SRPSS\native_spike\validation_layers\extracted` (the layer is on this machine; the stored run,
  `native_core/n3_2/20261212_n62_corner_final`, went without it). That run proves retained uploads, resize, loss/resend,
  orbit, contact shading and reversed normals/winding on both APIs. Record CPU and GPU median and p90 at card size and
  4K with it: no cost is stored yet.
- [ ] Reuse `core/scene_geometry.py`'s Y-up, CCW and unfolded-receiver conventions for the admitted
  consumer. Measure upload bytes, card and 4K performance at the selected detail tiers before integration.
  Extend the construction to skyline or tunnel slices only for a scheduled consumer.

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
`Kelp_CathedralOLD.png`, no longer a target).

- [ ] Match the upward view with Camera Position and Camera Field of View. Keep Sunlit Surface overhead with one small
  pale core just right of centre, its ripples falling to black before the corners. The water is deep teal in the middle
  and near black at the sides. The rays are a dim, broken fan that dissolves about two thirds of the way down.
- [ ] Bubbles stay small and single: about a dozen thin-rimmed ones (the largest about 3 % of the card's width) and some
  six thin chains of tiny beads, via Stream Source → End, Bubble Spread and Stream Lanes. No doublets and no large
  blurred bubble near the eye.
- [ ] In `rendering/native/extruded_bubble_program.py` add rough rock slopes climbing into both lower corners, with a
  low valley between them, nearly black with small wet highlights, and planted root zones on them. Kelp is slender, with
  long narrow ruffled blades: a few near stands at each side catch green light on their upper edges only, the stands
  behind are silhouettes that fade into the water, and short tufts stand on the valley floor. Leave the lit middle open
  and no leaf across the light. Check the rim light against the same water light, then orbit to verify depth,
  attachments and moving shadows.
- [ ] Most of the picture is dark: check the gradients for banding on an SDR display, and that silhouettes still
  separate from the water at card size.
- [ ] Capture habitat off and on with one seed and camera: off is pixel-identical to EB today. Judge the full
  composition against the PNG above. [Canopy Cut](N4_h_Shadows.md) isolates directional shadows only.
