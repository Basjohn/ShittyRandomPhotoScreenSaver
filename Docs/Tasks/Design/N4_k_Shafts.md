# N4.k · One owner for light shafts

[Blue Vault concept](Mockups.md#extruded-bubble-studies) · [Crescent Gap](Mockups.md#crescent-gap)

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

## Two light sources

- [ ] **[Blue Vault · lower right](Plates/EB_Studies.jpg).** Use Sunlit Surface with BEAM coverage, a
  narrow Beam Width and a downward Ray Source → End. Balance Ray Fan Spread, Ray Softness and Haze
  so a few rising bubbles cross the blue opening. Compare EB's half-size march with Light Rays off.
  Keep its underwater fan independent of the lake's projected source.
- [ ] **[Crescent Gap](Plates/Lake_Shafts.jpg).** Set Body to Moon, choose a slim Moon Phase and position
  it above a notch between two emerald point-grid ridges. Widen Ray Spread and adjust Ray Length until
  a broad broken fan lights the mist through the gap and sweeps towards the viewer over the water.
  Tune Sun / Moon Path for a visible reflection under the bright arc.
  Check `shockwave_grid_values.py::_shaft`, `shockwave_grid.py::_shaft_light` and the resolved source mask
  against the lit crescent. The projected body position alone cannot distinguish the dark side. Derive
  the direct source from the visible illuminated limb in the same projected coordinates. Apply the
  moon phase and terrain masks before filtering. Let the filtered scattering soften over the foreground
  without projecting a hard shaft through a solid ridge. Keep this a screen-space effect.
- [ ] Animate the disc across the gap and behind the ridge. Repeat with Moon Phase reversed so the
  illuminated side changes. Track the shaft origin relative to the bright arc and the reflected path.
  Reject emission from the dark disc, horizontal streaks through hills and stale shafts after full occlusion.
  Toggle Light Rays independently of the moon and its reflection.
