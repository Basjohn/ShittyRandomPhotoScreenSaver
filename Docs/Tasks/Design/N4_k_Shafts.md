# N4.k · One owner for light shafts

## Summary

Light shafts have a pass in Neon Lake and one in Extruded Bubble. What is left is one native owner for what the two
share, moved one caller at a time while both keep their own physical source, and the checks of the lake's crescent in
motion. Crescent Gap is built and waits to be accepted; the Blue Vault study is deferred.

## Index

- [Scope and status](#scope-and-status)
- [Two light sources](#two-light-sources)
- [Deferred: Blue Vault](#deferred-blue-vault)

## Scope and status

[Blue Vault concept](Mockups.md#extruded-bubble-studies) · [Crescent Gap](Mockups.md#crescent-gap)

Both modes have native passes. `rendering/native/shockwave_grid_program.py` resolves a scene shaft source and filters
half-size levels. `rendering/native/extruded_bubble_program.py` marches at half resolution and blurs before the
backdrop. Preserve both physical source models. Checked 16 Dec: neither shaft pass takes an occluder or a depth input,
so what interrupts EB's shafts is the light grid of the kelp's valley ([Kelp
Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)).

- [ ] Capture asymmetric source and receiver frames in each mode. Compare target sizing, content versus allocation,
  clamping, pass order, light coordinates, resolve and blending. Trace the original shared contract
  (`git show 09b9b2512:tools/gl_reference/shafts.py`) and [volume rules](../../Guides/Native_Port_Playbook.md#pb-e15).
- [ ] Factor the shared target, sampling and filtering declarations into one native program-building owner,
  moving one caller at a time. Keep source and final receiver inputs explicit. Resolve MSAA before source
  sampling. Any actual 3D volume uses a compute write in one pass, never slice rendering.
- [ ] Check `shafts_composite_check.py` plus EB and lake native frames, poisoned padding, offscreen light, zero
  intensity, odd sizes, overscan, glow combinations and source occlusion. Verify no stale rays on disable or resize and
  no double contribution. Compare stage counts, target bytes, timing and motion on Vulkan before and after; no picture
  changes.

## Two light sources

- [~] **Crescent Gap, built 22 Dec.** Stills beside the plate in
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
- [ ] Inspect the resolved source, filtered shafts and final composite at the same frame. The phase-masked arc is the
      bright seed, the gaps in the ridge silhouette break up the fan, and no hard shaft crosses a solid ridge. Compare a
      quarter turn and an odd-sized target to catch UV drift at the notch.
- [ ] Animate the disc across the gap and behind the ridge. Repeat with Moon Phase reversed so the
  illuminated side changes. Track the shaft origin relative to the bright arc and the reflected path.
  Reject emission from the dark disc, horizontal streaks through hills and stale shafts after full occlusion.
  Toggle Light Rays independently of the moon and its reflection.

## Deferred: Blue Vault

Deferred with the other studies (operator, 27 Dec: [Future
Work](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026)); no work now. [Picture, lower
right](Plates/EB_Studies.jpg). Sunlit Surface with BEAM coverage, a narrow Beam Width and a downward Ray Source → End;
Ray Fan Spread, Ray Softness and Haze balanced so that a few rising bubbles cross the blue opening. Compare EB's
half-size march with Light Rays off. Its underwater fan stays independent of the lake's projected source.
