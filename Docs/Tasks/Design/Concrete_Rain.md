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
- **Refined while it stands.** The entry mixes each new sample into images that stay: the street's light, its normal
  with roughness and height, its depth, and the street seen in the road's mirror. Its trigger is a counter that stops at
  its last sample: a still street costs nothing at all. A changed view starts the counter over at half size, and a frame
  marches only as many tiles as its budget allows, so no card ever waits on one long job.
- **Two lights kept apart**, the warm and the cool, in images of their own. The frame weighs them, so a lamp may breathe
  or fail without marching the street again.
- **All round.** The place is a small crossing: four corners of real parts, then cards of dark houses with windows, then
  haze. The orbit is the framed camera's, bounded to where that holds; every side is looked at before it is offered.

## The water is drawn every frame

- **One full pass** reads the kept images and lays water over them. Its slope comes from the shared
  [field](N6_1_Surface.md) of rings on the road, wavelets of the running gutter and a fine shiver of drizzle; it bends
  where the mirror is read and how wide. Light columns break by themselves, because every slope that points the lamp at
  the eye lights up. Paint, slabs and road differ in how much water stands on them.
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
- [ ] 2. **The dry street at night**, refined, from the plate's view: slabs, kerb, grate, pipe, corner house, lamp,
  window, crosswalk. Stop unless it is a place without a drop of water in it.
- [ ] 3. **Wet and still:** the mirror and its columns. This is where the mode is won; it gets the most rounds.
- [ ] 4. **Rain, rings, splashes**, quiet and loud beside the operator's low and high pictures.
- [ ] 5. **Pipe, kerb, grate and steam.**
- [ ] 6. **The music**, over six recorded songs, voices first.
- [ ] 7. **All round and above**, then registration, Settings, Studio, two or three presets (amber night, neon side
  street, blue hour), cost, the live check.

Step 2 touches no file of another mode, so it can run beside the last primitives of step 10.
