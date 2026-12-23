# N4.k · One owner for light shafts

## Summary

The checklist for giving light shafts one native owner. Neon Lake and Extruded Bubble each have their own pass, so the
work is to compare them, factor shared target and filtering declarations one caller at a time, and keep both physical
source models. It also carries the Blue Vault and Crescent Gap compositions, including the moon-phase shaft source.

## Index

- [Scope and status](#scope-and-status)
- [Two light sources](#two-light-sources)

## Scope and status

[Blue Vault concept](Mockups.md#extruded-bubble-studies) · [Crescent Gap](Mockups.md#crescent-gap)

Both modes have native passes. `rendering/native/shockwave_grid_program.py` resolves a scene shaft source and filters
half-size levels. `rendering/native/extruded_bubble_program.py` marches at half resolution and blurs before the
backdrop. Preserve both physical source models. Checked 16 Dec: neither shaft pass takes an occluder or a depth input,
so shafts interrupted by kelp are new work in EB's pass (they read
Kelp's light grid, [Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)). Kelp
needs no factoring into one owner, only EB's shaft stage cost recorded before it changes.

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
- [~] **Built 22 Dec, a candidate: Preset 8 Crescent Gap.** Stills beside the plate in
  `.artifacts/evidence/visualizers/shockwave_grid/crescent_gap/20261222_fourth/`. Audited in four rounds, the last 7/10
  against the plate and 8/10 on its own; older presets 1-6 none worse. What it taught:
  - The plate's fan is light **carried**: rays gathered as a plain mean end at the skyline. Separate Beams makes it
    carry.
  - A dark Moon is not a hole in the light. Rays read through its face start where its light stands.
  - A light path of stacked bars reads as bars. Real wavelets answering the Moon's angle read as water, and where they
    are finer than a pixel the finest that can be drawn stand for them, so a far path keeps dark water in it.
  - A mirrored skyline drawn on still water is a ring on the lake. The wavelets lean the mirror, so it lies in flecks.
  - Older presets took the new water and the ring-free rays (Parity+); Rainfall Echo is identical.
  - Left: flecks nearest the eye that join into white patches, haze between the ranges, longer and thinner lit clouds,
    folds as steep as the plate's, and the moving checks below.
- [~] **Rebuilt 23 Dec after the operator saw it** (a cut in the Moon's dark side, rays of another colour and from all
  round, the desktop through the water, water that barely answers loud music). Pictures of each round in
  `.artifacts/evidence/visualizers/shockwave_grid/crescent_gap/20261223_*`; how it works now is in [Neon
  Lake](../../Reference/Neon_Lake_Basin.md), under Moon Style and Water Swell. What it taught:
  - Rays gathered in the picture cannot lie on the land. The ground works out the same beams at its own place, so they
    hang behind crests, bend on waves and stop where something stands.
  - `PassageIntensity` is full through a whole loud chorus. What must still move there reads the loudness itself.
  - A picture can be right and its motion wrong: a crest line seen edge-on burnt a white disc for one frame. Every
    frame of two songs is redrawn and compared with its neighbour before a round is shown.
  - Threads in the sky's mirror, facets under a beam and a colour cut channel by channel each looked like a fault of
    the water. Switching layers off one at a time found all three.
  - The plate's rays sweep down and right, behind the dark limb. In motion that read as light from the dark side, so
    the operator's sentence won over the plate: they lead on the lit side.
  - A light that dies out by its own distance needs no mask. Every wedge or half plane laid over the disc's glow showed
    as a cut once the picture was eight times brighter, which is how a dark room shows it.
  - Two lines close together read as a made thing (a pipe, a ladder, a blind). Water has one crest, and uneven strokes.
  - A shader branch that is never taken is not free: the other presets paid up to 9 % for this one until they got builds
    without its code. Measure the neighbours too, not only the preset at work.
  - What varies a wave by its place comes back at that place. Tie it to the crest instead.
  - The dark side needed no light of its own: its waves mirror the Moon, and only what they show beyond flat water
    counts.
  - Left for later: short barred strips to the left and right of the ring for a frame or two of a lone hit (7.82 to
    7.84 s of the single hit).
- [ ] **[Crescent Gap](Plates/Crescent_Gap.png), its authoring notes.** Set Body to Moon, choose a slim Moon Phase and
  position the disc near (0.24, 0.25) in the 16:9 view, measured from the top left. Place the lit edge on the left and
  the lower arc just above the ridge notch. Keep the central disc black. Use Ray Spread for the short fan to the left
  and Ray Length for the longer streaks sweeping down-right through the gap. Keep the far-right wave crests crisp. Tune
  Sun / Moon Path for a narrow broken silver reflection beneath the crescent, independent of the diagonal fan. Read 17
  Dec: the source already knows the phase. `basinShaftSource` takes only the lit side of the Disc, or the Crescent's own
  shape, masked by the terrain before filtering, and Moon Style's Crescent is the plate's arc (its gap shows sky, so a
  black middle needs a black sky there or the Disc). Check them against this plate first. Let the filtered scattering
  soften over the foreground without projecting a hard shaft through a solid ridge. Keep this a screen-space effect.
- [ ] Inspect the resolved source, filtered shafts and final composite at the same frame. Use the
  phase-masked arc as the bright seed and the gaps in the ridge silhouette to break up the fan.
  Test whether the existing radial filter preserves a short side fan and longer lower rays before
  adding controls. Compare a quarter turn and an odd-sized target to catch UV drift at the notch.
- [ ] Animate the disc across the gap and behind the ridge. Repeat with Moon Phase reversed so the
  illuminated side changes. Track the shaft origin relative to the bright arc and the reflected path.
  Reject emission from the dark disc, horizontal streaks through hills and stale shafts after full occlusion.
  Toggle Light Rays independently of the moon and its reflection.
