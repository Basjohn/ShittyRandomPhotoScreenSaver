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
`meshes()` is the one precedent); shelf, stalk and frond builders in `core/scene_geometry.py`, which builds only a floor
and wall corner; and a choice about EB's probe, whose cube has no depth, so kelp would not show in reflections. Bend
state stays derived from the record: EB registers no `on_state_lost`. Preserve EB's accepted camera and framing. Later
chamber or street consumers do not justify building whole modes here.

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

## [Operator-selected primary goal · Kelp Cathedral](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral.png)

- [ ] Match the upward view with Camera Position and Camera Field of View. Keep Sunlit Surface overhead,
  light cyan water over darker depth, low Haze and a legible central shaft. Place the large doublets and
  fine bead streams via Stream Source → End, Bubble Spread and Stream Lanes. Use Focus and Aperture
  to soften only the nearest intercepted bubbles.
- [ ] In `rendering/native/extruded_bubble_program.py` add stepped receiver shelves and planted root zones
  to the lower corners. Vary stalk height and frond translucency. Sweep a few near leaves across the top,
  layer darker stands behind them and leave the illuminated middle open. Check the bright patterns on
  shelf and leaves against the same water light, then orbit to verify depth, attachments and moving shadows.
- [ ] Capture habitat off and on with one seed and camera: off is pixel-identical to EB today. Judge the full
  composition against the PNG above. [Canopy Cut](N4_h_Shadows.md) isolates directional shadows only.
