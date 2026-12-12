# N6.2 · Static geometry and materials

**Step 10.** Build retained geometry for an actual scene. `rendering/native/mode.py`,
`native/core/src/mesh_buffers.cpp` and the resource keys in `rendering/native/shockwave_grid_program.py`
show the mesh/upload seam. Preserve EB's accepted camera and framing. Later chamber or street consumers
do not justify building whole modes here.

- [ ] Choose world units, winding, normal/tangent and material inputs in a minimal floor/wall or well corner.
  Prove seams, bevel normals, roughness, contact shading and receiver coordinates at distance and grazing angles.
  Make the same construction usable for simple skyline or tunnel slices when admitted.
- [ ] Key immutable geometry by actual shape/detail inputs. Keep transforms, lighting and camera independent.
  In `mesh_buffer_check.py` or a small scene verify one build/upload, zero new mesh bytes on orbit, a bounded
  replacement on shape change and clean recreation after loss. Reverse winding or normals to expose bad lighting.

## Kelp Cathedral

- [ ] Place a seeded rooted habitat inside EB's scene coordinates. Attach tapered flexible stalks and individual
  translucent fronds to retained roots. Separate dynamic bend data from static geometry. Keep bubble corridors,
  local depth and the [shadow](N4_h_Shadows.md) and [shaft](N4_k_Shafts.md) inputs coherent.
- [ ] Provide coverage, form, material, participation, current, phrase bend and onset flutter controls.
  Probe anchored bases, moving tips, leaf attachment, spatial variation, lag and recovery. Inspect occlusion
  near and far while orbiting. Bound segments and shadow draws. Use [shared proof](README.md#shared-proof-for-primitive-sheets).
- [ ] Use existing native geometry for this step. Any later mesh-only enhancement needs explicit capability
  admission under [N6.7](N6_7_Mesh.md). Kelp does not bring that harness forward.
