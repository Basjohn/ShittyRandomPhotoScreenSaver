# N6.3 · Smoke sheets

## Summary

Smoke as moving surfaces (step 10), for Smoke Signals and later any 3D mode. An emitter lays a fresh line of points
every thirtieth of a second; a compute entry of the native core carries each point through a flow of its own; the lines
drawn together are thin sheets of smoke that stretch, fold and roll. This page holds the design, why it is not a grid
volume, the budget and what remains.

## Index

- [Why sheets and not a volume](#why-sheets-and-not-a-volume)
- [The design](#the-design)
- [Limits and budget](#limits-and-budget)
- [What remains](#what-remains)
- [Smoke Signals composition](#smoke-signals-composition)

## Why sheets and not a volume

[Smoke Signals concept](Mockups.md#smoke-signals). The first plan (a grid of density, stepped and marched through a
reduced target, on [N4.f1](N4_f1_Fog.md) and [N4.f2](N4_f2_Reduced.md)) was dropped by the lead on 22 Dec, before any
code. What the plate shows is filaments a few pixels wide and folds that burn where a sheet turns edge-on. A grid that
holds them over a scene twenty units wide needs a cell of about .02, some half a billion of them; one that fits (192 x
96 x 48) blurs them away with every step, and the march, its reconstruction and the mirrored view each cost again. A
sheet is exact where it is thin, costs what its points cost, and the mirror draws it like any other mesh. It is real
smoke in the sense the catalogue asks for: it lives in the world, takes the ribbon's light at birth, stretches, thins
and goes on when the ribbon has left. Broad haze stays the fog volume's.

N4.f2 is therefore no longer a forerunner of this sheet; it keeps its other customers (Expanded Visualizer M6, Veil
Study).

## The design

- **Points.** An emitter keeps `ROWS` lines (the ring's newest is born every second step, `STEPS_PER_SECOND` 60) of
  `COLUMNS` points in one storage buffer: place, how much smoke, drift, birth step, colour. Points
  never need a neighbour to move, so one dispatch runs every step that is due and any frame rate gives the same smoke.
  Births a long frame missed are laid between the ribbon's last place and this one.
- **A wick rides the ribbon.** Waves run through a place that stands still, and smoke let go there is thrown up and down
  with them in spikes. So a wick starts on the crest nearest its spot, rides along with the ribbon for about six units
  of its way (four seconds at a usual speed) and fades out; a spot has two, half a ride apart, so it never stops. Its
  height follows the ribbon's with a lag of .4 s: a wick that bobs with every wave lets its lines go in zigzags. It lies
  across the ribbon from edge to edge: the sheet begins as the ribbon's own threads.
- **Nothing is inherited of the ribbon's speed.** That jumps with the music, and lines let go at different speeds pile
  up in bars. The amount is eased as well: what feeds it can drop out for a single frame.
- **It trails.** Wind and Source Place are told from the ribbons' travel, not from left and right: smoke that drifts the
  way its ribbon goes is never stretched and falls into puffs. Turning Travel Direction mirrors the whole picture.
- **Flow.** The wind at once, the lift and a curl of noise in three sizes as the smoke ages (it slides off along the
  ribbon, then rises and rolls up), and up to four slow whirls. A hit lets one go in the heart of the smoke; it drifts
  with it and winds it into a spiral, at least two seconds after the last: few and large reads, many small ones do not.
  Whirls are state of the frame's own clock, in the record. The flow has no divergence: a sheet thins by stretching
  only.
- **How thick it looks.** A sheet holds a fixed amount of smoke for each piece of its line and time. What a pixel sees
  is that amount over the area it now covers on screen: `1 / |(dP/du x dP/dt) . view|`, softened by the sheet's own
  thickness, which grows with age (diffusion). Stretched smoke thins and folds seen edge-on burn, both without a rule
  for either. Fine strands are density that varies along the emitter and slowly in time, so they run where the smoke
  ran; they blur with age and fade out before they are finer than a pixel. Sides, starts and ends are eaten away
  unevenly by the same grain, so no sheet ends in a line. Where a sheet turns its edge to the eye it burns up to there
  and goes out softly, because the last of it is thinner than a pixel; and a sheet crushed along its flow counts as no
  smaller than .6, or it would be a white block. Values are read `centroid`: past a sliver's edge they run on to
  anything.
- **Colour and light.** Born in the ribbon's colour at that place and as bright as its light, it cools to its own
  colour with age. It hides a little of what is behind it (Body), so it is smoke and not only light.
- **Seen from anywhere.** Drawn in the scene against its depth, in the floor's reflection through the mirrored camera,
  and through the fog's own veil.
- **Shared.** `core/smoke_sheets.py` holds the arithmetic and numbers, `rendering/gl_programs/smoke_sheets.py` the
  compute and draw text over a mode's own `smokeWick` (where a wick is, its colour) and
  `smokeClip`. Waveform's half is `waveform_smoke.py`. Concrete Rain's steam and Melt Pool take the same two files.
- **Off costs nothing.** With Smoke off no entry is dispatched, no draw is made and the buffer is one point.

**Settings** (Waveform's Smoke section, World page): Smoke, Threads, Body, Light, Cooling, Smoke Colour, Lifetime, Wind,
Source Place, Source Length; and with the music: Amount, Rise and Curl from quiet to loud, Whirls On Hits.

## Limits and budget

- Two spots of two wicks, 384 lines of 64 points each (12.7 s of smoke): 98,304 points, 48 bytes each, 4.7 MB.
- Passes: two compute entries (the wicks, the points), one draw in the scene, one in the reflection.
- **Ceiling at 4K: .6 ms** on the 4090. **Measured (22 Dec, steady load, 89 frames): about .1 ms**, the whole scene 2.1
  ms (then with 256 lines a wick; the draw is most of it); none of it while Smoke is off.

## What remains

- [~] The primitive, Waveform's half and `tests/test_waveform_smoke.py`: the same clock and the same picture at any
  frame rate, a spot never stops, a dropped frame leaves no gap, and with Smoke off its other settings change no pixel.
- [~] Controls, their needs and the Studio's section; Smoke Signals (Waveform Preset 13) authored beside its plate.
  Three audits: 6, 7, then 7.5 against the plate and 8 on its own. Mended since the second: a
  fold fades over most of its bend, a wick whose ribbon is gone dies down instead of stopping, and the floor is one wet
  road (Puddles at full now covers all of the ground).
- [ ] Crumpled folds finer than a pixel sparkle a little at 1600 x 900 (4K is clean): many small faces fall on one pixel
  and each burns by itself. Fading the threads squeezed along the flow changed nothing.
- [x] Cost at 4K (above).
- [x] The older presets' stores: every record and all 5,479 pictures of both branches and the canonical run identical.
- [x] Travel both ways, travel stopped, a resize, a hitch and a very long gap: no sheet is drawn from an old place to a
  new one (a wick that jumps skips a line; past two seconds the smoke starts afresh).
- [ ] What the older presets could take from it, and Concrete Rain's steam noted in its plan.

## [Smoke Signals composition](Plates/Smoke_Signals.jpg)

- Two ribbons, coral and lavender, seen from low in front; a steep fold left of the middle and a quieter return; fine
  strands, few sparks, a dark night and a wet textured floor over the bottom third. This frame first, without smoke.
- Two emitters on the rising coral fold: a broad one from its crest that arcs right and winds into one large spiral, and
  a smaller, lower one. Peach where it leaves the ribbon, lavender as it cools. Old whirls drift out of the frame.
