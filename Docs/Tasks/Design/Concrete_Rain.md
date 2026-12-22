# 7.3 · Concrete Rain, how it is built

## Summary

The construction plan of the first new mode: a night street in the rain where music changes the water and never the
street. The [brief](../../Future_Work/Concrete_Rain.md) holds what it must be; this page holds how it is drawn, what it
costs, what the music does and in which order it is built. Its base idea: the street, its lights and mostly its camera
stand still, so the expensive picture is made once and refined, and each frame pays only for water.

## Index

- [The picture](#the-picture)
- [The street is drawn once](#the-street-is-drawn-once)
- [The water is drawn every frame](#the-water-is-drawn-every-frame)
- [What the music does](#what-the-music-does)
- [Budget](#budget)
- [Order of work](#order-of-work)

## The picture

Written by the lead on 22 Dec from the operator's package (`references/Concrete Rain V4 Annotated.zip`) and the
[plate](Plates/Concrete_Rain.jpg). In one glance: an amber street lamp and one warm window against a black and blue
night; their light drawn out in long broken columns over wet asphalt and a crosswalk; a broken kerb with an iron grate
near the eye; a downpipe that pours. The nearest third is texture (grit, seams, chips, wet edges that catch amber), the
far half is dark shapes, haze and out-of-focus lights. "Car lights over wet asphalt is a very very good aesthetic for
me" (operator, 22 Dec) is the measure of every choice below.

## The street is drawn once

- **Marched, not modelled** (lead, 22 Dec, after reading what the core holds). A compute entry sends rays through one
  text that says how far the nearest thing is: worn slabs and kerbstones with their seams and chips, the bent kerb, the
  grate, the pipe, posts, walls, window frames, the road's crown, cracks and stones. Because nothing moves, each ray can
  be expensive: real area lights, shadows as soft as the lamp is large, one bounce, true discs of blur far away. Raster
  would need parts, shadow maps, a mirror pass and an ambient guess to reach less. It asks for no mesh shader, so every
  Vulkan card can have the mode; N6.7's stones stay the answer where ground moves with a camera.
- **Its own ray sees everything, the others little.** Only the eye's ray reads the street's fine grain. Rays to a lamp
  and bounces run through two small volumes that hold the distance once (5 cm cells over the near 14 x 6 x 16 m, 20 cm
  over the rest), exact for their first centimetres; the ground is no part of them, because a coarse road shadows
  itself: two flat planes answer for it. A sample starts where the last one ended. Sixteen times faster than the plain
  march.
- **Kept images**: the street's light with the share of wet ground; normal, film and depth; how much each of eight lamps
  reaches a place (two images); and the street seen from under the road, half size, without the lamps' discs. Each new
  sample is mixed in; the trigger is a counter that stops at its last sample, so a still street costs nothing. A frame
  marches a band of rows its budget allows; a changed view starts over.
- **Lamps are weighed by the frame**, warm, cool and red ones each by itself, so any may breathe or fail without
  marching the street again.
- **All round.** The place is a small crossing: four corners of real parts, then cards of dark houses with windows, then
  haze. The orbit is the framed camera's, bounded to where that holds; every side is looked at before it is offered.

## The water is drawn every frame

- **One full pass** over the kept images. The mirror part of the wet ground is left out of them and drawn here: each
  lamp by itself over the water's slope (this is what breaks the columns), everything else read from the picture under
  the road where that slope looks. At rest it equals the fully marched street; that pair is the proof to keep.
- **Rings are worked out, not simulated:** drops roll in three grids of ground cells, each a packet of waves with the
  short ones ahead, wobbly, fading where a wave is finer than a pixel. They stay sharp at any size, which no field of
  cells would. Hits ask for theirs in a short list. The [field](N6_1_Surface.md) stays the answer for water with edges.
- **The skin of the water** is eight waves of every length and side, each in patches of its own; more stir, more height.
- **Rain** is the [falling population](N6_1_Surface.md#rainfall-echo) of Rainfall Echo, seen where a lamp stands behind
  it and almost nowhere else.
- **Impacts** are rings in the field and splashes that differ in height, lean, number of beads and softness; many are
  only a puff of spray. No crown twice, none crisp (operator, 22 Dec).
- **Running water** from the pipe and over the kerb is the [smoke's sheets](N6_3_Smoke.md) with weight instead of lift:
  lines let go from a lip, falling, torn into threads, bright where they turn their edge. The gutter's current is the
  field pushed toward the grate. **Steam** from the grate is the smoke itself.
- **Leaves and small things** wait until all of it stands.

## What the music does

No anticipation, and nothing waits for a drop to fall: a hit is water that lands now.

| Heard | Seen | Speed |
|---|---|---|
| Loudness of the passage | How hard it rains; how stirred the reflections are at rest | Seconds |
| Kick and bass hits | A few heavy drops land near the eye, in zones that move about: rings, a tall splash. The pipe surges just after | On the frame, .3 s tail |
| **Voice** | The warm light: the voice draws waves through the window's and the lamp's columns, a syllable a wave, running toward the eye | On the frame |
| Snare and claps | Rows of splashes along the kerb and on the crosswalk | On the frame |
| Hats and air | Fine drizzle that glitters where the light falls | Frames |
| Silence | Last drops, slow rings, still columns, steam | Seconds |

Every one is measured against recorded songs as Sphere's zones were: right place, right moment, never pinned.

## Budget

At 4K on the 4090: **2.5 ms a frame** standing still, water and rain included; **4.5 ms** while the camera turns; 350 MB
of images at most. A lower 3D Quality keeps fewer and smaller images, never a different scene.

## Order of work

Each step ends in pictures beside the plate, past the Visual Auditor, before the next begins.

- [x] 1. **Can the core do it:** yes, as it is (22 Dec). `StorageImage` stays between frames and is resized by
  `image_size`, a compute entry runs only when its counter changes, and a pass is skipped by `when`.
- [~] 2. **The street at night** and 3. **wet and still**, together in the
  [lab](../../../tools/labs/concrete_rain/lab.py) (22 Dec): the plate's view with slabs, broken kerb, grate, setts,
  pipe, corner house, lamps, crosswalk, and a parked car's tail lights in the haze. Audits 5 and 6, then 6.5 and 7
  (against the plate, on its own), and a third after more work. Marching costs 70 ms a sample at 1440p and wants about
  100: bands of a few ms settle in some seconds. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/lab/20261222_*/`.
- [~] 3b. **Into the core** (22 Dec): the texts are `rendering/gl_programs/concrete_street.py` and `concrete_water.py`,
  the program `rendering/native/concrete_rain_program.py`, seen through `tools/labs/concrete_rain/native_lab.py`. The
  GPU keeps which band comes next, so a record never drawn loses nothing. While a place has few samples its light is
  shared with neighbours on the same thing: four samples (0.7 s) already show the street, 96 take 7 s at 1440p. The tone
  is one curve for all colours. Standing it costs 0.5 ms at 1440p. Left: an orbit is a wipe of bands while the first
  sample is made; the texts baked to packs; the 4K figures. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/native/20261222_first/`.
- [~] 3c. **The mode's plumbing** (22 Dec): `concrete_rain` runs end to end on Vulkan, off by default. It has its
  record, settings, Settings page, Studio, clip replay and Guided Setup preview; the texts are baked to packs. How it
  fits together: [Visualizer Reference](../../Reference/Visualizer_Reference.md), section 16E. A new block member is one
  line in the schema's `MEMBERS` and one in `concrete_rain_values.water_values`. The music's part is plain on purpose
  (step 6). A still (a snapshot, a paused Studio) waits until its street is whole. Lamp Warmth tints the amber lamps and
  the window through `u_lamp_light`. Left: no reactivity baseline until step 6. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/plumbing/20261222_end_to_end/`.
- [~] 4. **Rain, rings, splashes** (22 Dec, `rendering/gl_programs/concrete_rain.py`): streaks and splashes rolled from
  the clock in the vertex stage, each lit by the lamps nearly behind it; a splash asks the kept picture where the ground
  is. Audit of the first pair: quiet 8 and 8, heavy 7.5 and 7.5.
- [~] 5. **Pipe, kerb, grate and steam** (22 Dec): strands thrown from the lip whose pattern falls with the water, waves
  along the gutter, a marched plume. Slope finer than a pixel becomes roughness, so columns run unbroken into the
  distance. All of it costs 1.0 ms a frame at 1440p; a cold build of the pipelines 9 s (29 before the shader asked for
  the street in one place). The view holds from 24 degrees left to 30 right and from 7 up to 10 down. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/native/20261222_pour/`. Left: steam is weak, the run over the slabs
  hardly shows.
- [ ] 6. **The music**, over six recorded songs, voices first.
- [ ] 7. **All round and above**, then registration, Settings, Studio, two or three presets (amber night, neon side
  street, blue hour), cost, the live check.

Step 2 touches no file of another mode, so it can run beside the last primitives of step 10.
