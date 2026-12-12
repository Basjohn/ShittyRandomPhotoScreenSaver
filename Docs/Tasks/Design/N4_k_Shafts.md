# N4.k · One owner for light shafts

Both modes have native passes. `rendering/native/shockwave_grid_program.py` resolves a scene shaft source
and filters half-size levels. `rendering/native/extruded_bubble_program.py` marches at half resolution and
blurs before the backdrop. Preserve both physical source models.

- [ ] Capture asymmetric source and receiver frames in each mode. Compare target sizing, content versus
  allocation, clamping, pass order, light coordinates, resolve and blending. Trace the original shared
  `rendering/quick/scene3d/shafts.py` contract and [volume rules](../../Guides/Native_Port_Playbook.md#pb-e15).
- [ ] Factor the shared target, sampling and filtering declarations into one native program-building owner,
  moving one caller at a time. Keep source and final receiver inputs explicit. Resolve MSAA before source
  sampling. Any actual 3D volume uses a compute write in one pass, never slice rendering.
- [ ] Check `shafts_composite_check.py` plus EB and lake native frames, poisoned padding, offscreen light,
  zero intensity, odd sizes, overscan, glow combinations and source occlusion. Verify no stale rays on
  disable or resize and no double contribution. Compare stage counts, target bytes, timing and motion on
  both APIs before [Kelp](N6_2_Geometry.md) or [ice](N6_8_Frost.md) changes.
