# 7.3 · Concrete Rain, how it is built

## Summary

The construction plan of the first new mode: a night street in the rain where music changes the water and never the
street. The [brief](../../Future_Work/Concrete_Rain.md) holds what it must be; this page holds how it is drawn, what it
costs, what the music does and in which order it is built; [the handover](Concrete_Rain_Handover.md) says how it is
wired, how it is measured and what is open. Its base idea: the street, its lights and mostly its camera
stand still, so the expensive picture is made once and refined, and each frame pays only for water.

## Index

- [The picture](#the-picture)
- [Two streets, two plates](#two-streets-two-plates)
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

**The approved look is kept** (operator, 23 Dec: "in case there is negative drift"): both full renders of 22 Dec, the
hits, the splashes and a 4K pair, read-only in `references/Concrete Rain Approved/` of the main checkout (local, not in
Git) with a second copy in `D:/SRPSS_Keep/Concrete Rain Approved/`; `READ ME.txt` names what each is and the commit it
came from (`ffc8e83e8` the corner, `6c5229dd1` the alley, `2caf226a5` the splashes). Any change to this mode is judged
beside them, at the same size and at rest: buildings, lamps, colours, wet ground and splashes stay as they are there or
get better; only the rain's and the pour's amount follow the music.

## Two streets, two plates

Both plates are the operator's and both must be reachable in Studio with settings alone, no separate build (operator,
22 Dec).

- **Preset 1, the corner** ([plate](Plates/Concrete_Rain.jpg)). The operator's verdict of the first builds: every part
  of the plate beats ours, except its splashes, which are too alike and too spiky. What was asked for since: dark and
  gritty, no visible car (at most a soft light far off), the deepest distance blurred and misty, buildings that belong
  to the scene, a full distance, a real pour, thick rain that thickens with the music. The near street, the paving and
  the rainwater are liked as they are: leave them.
- **Preset 2, the alley** ([plate](Plates/Concrete_Rain_Alley.webp)). Nearly no colour: one cold white lamp on a banded
  post at the right, its cone full of rain; brick walls close on both sides; a barred warm window high at the left with
  rain on it; a fire escape above; a skip with a ribbed lid and a rubbish bag, both only wet edges; a worn poster; slack
  cables across; a second white lamp and a lit doorway in the mist at the end; tall dark houses with tiny warm windows;
  the whole ground one sheet of black water with thin rings and small upright splashes. Contrast and wet edges carry it.
- **How (built, 22 Dec):** the place is a setting, **Street** (Street Corner, Back Alley), beside the lamps' colours,
  the rain and the haze. All that differs outside the drawing is one entry a street in
  `core/settings/concrete_rain_streets.py`: the camera's home, where kicks and snares land, which notes spark in each
  lamp and which setting colours it, whether a pipe pours. A third street is such an entry, its texts and its name. What
  is shared stays one text (light, lens, mist, rain, rings, splashes, tone); only the distance to the nearest thing,
  what it is made of, the lamps' places and the far lights are the street's own. Each street has its own packs, because
  both in one shader would double the build and the march; the eight packs whose text is the same are kept once.
- **Walls stand upright** in both plates: the lens is shifted down, as an architect's is, and tips only when the eye
  looks well down.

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
  only a puff of spray. No crown twice, none crisp (operator, 22 Dec). A hit's crown stands in a whole ring, uneven, a
  finer lap inside it: torn into pieces it was read as a ruled line through the foot. At the corner it takes the
  colour of the lamps beside it, held under its brightest without paling: an orange, never a yellow (operator, 23 Dec).
- **A splash is clear water, small, and judged at full size first** (operator, 23 Dec: "thin milk", then "large
  translucent hands"). It has its own fragment (`splashes.frag`, `concrete_splash.py`), drawn over the street and not
  added to it: it works out how thick the water is, bends the lit street behind it through that slope, and takes light
  only where it turns away or glints. Light added to the picture can only ever look like milk. A kick's crown is a
  hand's width across at the foot, a low ragged cup with short tips and loose drops; a harder hit throws **more**
  splashes round it (`STRIKE_SPLASHES`), a wider ring and more spray, never one bigger splash.
- **Far things in the water** follow one level of the lamps (`far` in `concrete_water.py`), as the end wall itself does:
  between a near wall and the far end the picture's distance passes through places beside a lamp, and that sliver stood
  in the alley's water as an upright strip at every strong moment.
- **Running water** from the pipe and over the kerb is the [smoke's sheets](N6_3_Smoke.md) with weight instead of lift:
  lines let go from a lip, falling, torn into threads, bright where they turn their edge. The gutter's current is the
  field pushed toward the grate. **Steam** from the grate is the smoke itself.
- **Leaves and small things** wait until all of it stands.

## What the music does

No anticipation, and nothing waits for a drop to fall: a hit is water that lands now.

| Heard | Seen | Speed |
|---|---|---|
| Loudness now | How hard it rains, how long and fast its drops fall; then how full the pipe runs and how much light the air holds | The rain within .1 s up and .3 s down, the pipe and the air some three times slower |
| **Bass and the beat** | The road is a record of the last two seconds, running from the lamps to the eye: how high the water stood is what the bass and the beat did that long ago, how steep a front is how suddenly it came. A held bass is a long swell, a pause flat water | A front starts 14 m away in the frame it is heard, is 4 m away 1.3 s later and at the feet after some 2 s |
| Kick | Also one heavy drop on dark water between two lamps' streaks, larger than any snare's as strong and a tall crown once the kick is a real one, with its own rings. The pipe surges just after | On the frame, .3 s tail |
| **Voice** | Bends the lamps' columns to the side, as far as it is loud, each syllable the other way: a column is a trace of what was sung, and straight again after a phrase | On the same way down the road |
| Snare and claps | Half a kick's front, and three to six small crowns swept in one bowed row across the near water | On the frame |
| **The highest notes** | Sparks: a small uneven star in a lamp and the brightest of the glints in its column, on top of its steady light. Six bands from 4 to 20 kHz, each with lamps of its own | Up in a frame or two, gone within .2 s, at most three a second |
| Hats and air | The falling rain glitters where the light falls | Frames |
| Silence | A light, slow, steady drizzle, a string of water from the pipe, straight columns, wisps of steam | Seconds |

Every one is measured against recorded songs as Sphere's zones were: right place, right moment, never pinned. The
operator's bar for it (22 Dec):

- **A sustained passage still shows its changes.** While singing or a full mix goes on, a change of the voice or of the
  sound is seen.
- **Nothing pins on what is held.** A held note or a wall of sound never leaves a light, the rain or the stir at its
  top.
- **A cold five seconds and a hot five are the same.** Nothing the mode hears adapts to the song: no dynamic floor, no
  adaptive sensitivity ("while they help a lot to give reactions they ... can make songs suddenly react in ways that
  don't make sense"). Voice, bass, middle and the passage are on fixed scales. Kicks and snares were weighed against the
  song's own last six seconds (`MusicalOnset.presence`) and the detector's adaptive threshold (`magnitude`); a hit is
  now as strong as its own part of the music jumps in it (`hit_strength`: bass for a kick, middle or top for a snare,
  above the lowest of the last 50 ms, fixed scale). The two scales are fitted on 3134 hits of seven songs, so the usual
  hit shows as it did in the approved version. **And it weighs what its passage is loud** (`HIT_PASSAGE`, the fixed
  `PassageIntensity`): a soft bass note is as loud for a moment as a drum, so before that a soft intro threw as much
  water as the beat after it. Measured (22 Dec), one passage cold and right after a loud song, from 1.5 s in: voice,
  kicks and snares differ by 0, stir by .02 and hats by .08 at most.
- **The rain has its whole range** `[~]` (operator, 23 Dec, live: "rainlevel/water level is feeling pinned. It feels
  like idle->100. Not granular ... we should be 0.1-1.0"). Measured over the ten songs: .05 at rest, then a level of its
  own for each song (.37 to .76) that moved by .03 to .09 within five seconds and never passed .79. The passage's
  intensity hardly moves inside a song, it was followed twice over seconds, and a quarter of the rain came with any
  music at all. Now the bus's absolute level is read on one fixed scale (`rain_level`, 3.4 to 8.9): the same sound is
  the same rain whatever came before it. The same songs: .13 to .87 from the 5th to the 95th percentile, .2 to .6 within
  five seconds, up to .93 in the loudest and never a stop at the top. A quietly recorded song rains less than a loud
  one. The pipe moves three times as far as before. Waves, drops, stir and hits hear what they heard.

- **A lamp gives its whole light, always** (operator, 23 Dec, first live run: "both presets are constantly flickering
  and dimming the whole scene lighting ... This gives the impression you are physically blinking"; "don't degrade our
  lights from what we achieved, just rework the dimming aspect"). Until then playing brought every lamp down so that
  music could sing it up again. `Lamp.gives` is what each gave in ordinary music when the look was approved, and nothing
  that is heard reaches it (`test_a_lamp_gives_its_whole_light_whatever_plays_and_sparks_only_come_on_top`). Sparks come
  on top of it, in few pixels, never on the walls or the ground.
- **The beat turns up the lit windows** (operator, 24 Dec, after seeing it live: the pulses "should focus on beats/drums
  and have slower decay"; the depth is theirs of 23 Dec: "by up to 40%", the "distant ones ... up to 20%"). They never
  give less than the approved light. What a window throws goes with it: the wall round it, its column in the water, the
  alley's glow. Who stands in a window stays as dark. A kick or a snare stronger than .42 of the mode's own scale is the
  beat; what comes between its hits stays out, or the light would never sink. **Hardly a voice** (the same day, after an
  hour with it: "their voice reaction keeps you from feeling the sync with the kicks/drums"): it was not the voice's own
  share, which carried them none of the time in two songs, but sung syllables, which the analysis hears as snares; in
  Same Sea six hits a second lit them. A snare sounds in the middle and at the top at once, a syllable in the middle
  alone, a hat at the top alone: the windows take the weaker of the two (`WINDOW_BOTH`). That alone also cost beats, for
  most beats of a dense song are no hit of their own to the analysis. The lamps, the operator's example, answer them by
  the click at the top; so a click **over a jump of the bass** lights the windows too, by the height of both
  (`WINDOW_BASS`, `WINDOW_CLICKS`, `CLICK_POWER`): a hat has no bass under it, a voice neither. Against each song's own
  beat the windows answer 70 of 100 beats in Thisisstan (47 before) and 63 in 1985 (20), with darker gaps; in Same Sea,
  whose beat is hardly to be found, as many as before. A rest between clicks like the lamps' lost the beat behind a weak
  click (80 to 40 in 1985): none, they rise fewer than three times a second. Drops, waves and sparks hear what they
  heard. Up in .045 s; what a hit left is most of the way gone in .26 s and the window follows it at .17 s, so it sinks
  well more slowly than it did after a voice, and is down before the next beat (`WINDOW_LEAST`, `WINDOW_STAYS`,
  `WINDOW_FOLLOW`). Where no drum plays a voice carries them, at .20 of a hit's light at most (`WINDOW_SINGS`), or a
  song without drums would leave them still. Fixed scales alone, nothing adaptive. For a day the voice drove them (its
  middle over .12 s, .25 s down).
- **The two fifths are what the picture shows, not the light** `[~]` (lead, 23 Dec: at 960x540 the corner's window at
  the top of a phrase could not be told from the same window between two). The picture's curve takes most of what is
  added to a bright pane: 1.39 times the light showed as 1.24 times the values. So the light goes far higher
  (`Street.window`, `OTHER_WINDOWS`), but a pane takes it only up to `PANE_MOST`: none turns white, the amber stays, and
  bars, frame and figure take none (`sung`). What the glass cannot show goes into what it lights, all of it soft: the
  wet air round it (`windowGlow`), the wall, and at the corner the whole column in the road, 1.3 to 1.4 times at the
  top. In the alley skip and bag stand before that column, so the skip's lid and the water before the bag take the warm
  light. Filmed over 20 s of one song while the voice still drove it, the glass moves by 29 % (corner) and 28 % (alley)
  within two seconds, where it moved by 17 and 11 (with the listening of before), and nothing rises by a tenth more than
  three times in any second. Without a voice the picture is the approved one. The glass is near its most now: more depth
  would only make the street round it brighter. Not looked at again: the other nine songs at this depth, the live
  picture. Evidence: `music/20261223_windows_depth`.
- **Nothing stands at its top.** In the alley's loudest passage the middle of the picture is 1.7 times as light as at
  rest. Of what is added there, 76 % is falling rain lit by the lamp, 20 % the haze that comes with it, 5 % sparks; the
  lamp itself adds nothing and no pixel of it is at the display's top, so a spark still doubles its core.

## Budget

At 4K on the 4090, as a direction and not a gate: **2.5 ms a frame** standing still, water and rain included; **4.5 ms**
while the camera turns; 350 MB of images at most. A lower 3D Quality keeps fewer and smaller images, never a different
scene.

**Measured (22 Dec, 4K at native size, 22 strikes of a real song in the water, clock 2760 to 2775 MHz, helpers'
offscreen tests beside it):**

| | Alley: water / whole frame | Corner: water / whole frame |
|---|---|---|
| Every pixel shaded | 3.3 to 3.6 / 4.2 to 4.7 ms | 3.05 / 3.8 ms |
| **VRS, two pixels wide (the default)** | **1.75 / 2.7 ms** | **1.67 / 2.4 ms** |
| VRS, two pixels tall | 1.70 / 2.6 ms | 1.65 / 2.4 ms |
| VRS, two by two | 1.25 / 2.1 ms | 1.08 / 1.8 ms |
| DLSS Quality, every pixel shaded | whole frame 3.9 ms | not measured |

- **Two pixels wide is the rate** because this water's glints and rings lie along the rows: at 3x it is told from full
  rate only at slanted edges. Two pixels tall or two by two visibly step the water
  (`.artifacts/evidence/visualizers/concrete_rain/vrs/20261222_4k/`). DLSS is softer, so the native size with VRS is the
  default. VRS stays on under DLSS and FSR as well (26 Dec; until then the product never drew it here at all): the pass
  that feeds the upscaler gives near, dry things their own pixels and lays a curve between the pairs, or they stood as
  columns in the glitter ([times](../Performance.md#upscalers-that-do-not-save)).
- **What is near and dry keeps its own pixels under VRS (24 Dec).** The pass two pixels wide reads the left pixel of
  each pair of the kept street; thin bright lines on the alley's dumpster and bags became staircases (operator: "very
  aliased"). It now says in its alpha how much of a dry place's own light ends in the picture, and the full-width pass
  after it (`concrete_liquid.py`) gives each second pixel its own light for its neighbour's. Against the picture without
  VRS: clearly different pixels 12 934 to 2 048 in the alley at 1080p, 30 131 to 25 022 at the corner (its wet ground).
  Without VRS the corner is the same to the pixel. In the alley as well: the wet edges (`rimNear`) are gathered from the
  pixels round them and held near white (`EDGE_MOST`), lid and bags gather past a pixel's own edges (`softAt`), and the
  water on bag, lid and rim stands in longer, softer beads. 4K at rest: alley 1.81 to 1.93 ms, corner 2.06 to 2.09.
  Test: `test_vrs_leaves_what_is_dry_and_near_its_own_light_pixel_by_pixel`.
- **Measured again on 23 Dec** with the water's record of the music (`tools/labs/concrete_rain/cost.py`, 4K, VRS on, 90
  frames of rest and of the loudest passage, card held at 2745 to 2760 MHz, one or two other runs beside; main's
  figures by the same tool, back to back):

  | Whole frame, rest / loudest | Main, 23 Dec | Now |
  |---|---|---|
  | Corner | 1.95 / 2.37 ms | 1.90 / 2.37 ms |
  | Alley | 1.92 / 2.32 ms | 1.84 / 2.28 ms |

  Once more after the last corrections to the water's text, two passes each, one other run beside it (2760 MHz):
  the corner 1.91 and 2.30 at rest, 2.62 and 2.37 in the loudest passage; the alley 1.85 and 1.86, 2.29 and 2.40.
  The lower pass of each is the table's figure; the corner's other pass is .25 to .4 dearer, in the water or the
  falling rain by turns, most likely the shared card. Not repeated on an idle one.

  With the operator's four corrections (sparks, windows, waves, leaves; 23 Dec, same tool, back to back with main's
  code, other work holding the card at 40 to 85 %, so every figure is dearer than the table's and only the difference
  counts): the corner 4.4 and 4.6 ms at rest against main's 5.0, 5.6 and 5.7 in the loudest passage against 5.7; the
  alley 2.4 against 2.4, 3.0 and 2.7 against 2.7 and 2.9. No added cost is seen; under .3 ms would not be.

- **A step of the street on top of that frame** (32 rows at 4K, median, one in twenty): .7 and 1.2 ms in the corner,
  .7 and 1.3 in the alley since 6e (4.2 and 6.7, 2.3 and 4.3 before). It lasts as long as its longest ray:
  [what a step is](Concrete_Rain_Handover.md#1-a-frame-while-the-street-is-built-or-the-view-moves).
- **What a big fragment carries costs every pixel, asked for or not.** The sparks' text in the water's fragment made it
  .3 ms dearer while no lamp sparked; asking first whether one does, or telling the compiler to keep the branch, changed
  nothing. Rare things get a pass of their own.
- **Measure with real strikes.** Without them the water looked a millisecond cheaper than it is.
- **The first seconds after a change of view** march the street, now in steps half as high (`DETAIL`, .125 Mpx at High):
  timed in turn with the old size on a busy card, the slowest 5 % of frames fell from 14 to 16 ms to about 11 ms in the
  corner and from 13 to 7 ms in the alley (a 90 Hz frame is 11.1 ms). The picture fades in over two seconds, and the
  filter that hides early grain is gone after 16 passes, so it is sharp after 12 s (18 s before); 16 passes show no
  grain.
- **What the parts of the water cost** (4K, VRS on; each switched off in turn): the alley's own air .33 ms, the strikes
  .1 to .2, the far smear about .1, all else under .1. A cheaper form of the air's integral gave the same picture and no
  gain; keeping the smear in memory is not worth 66 MB.
- **Images** take 430 MB kept (105 of them since 6e: the exact street's volumes, where each ray stands, what a step's
  rays have met) and 285 MB drawn into at 4K in the corner (the alley 63 MB less), some 150 MB more under an upscaler:
  over the direction above. Cadence comes before memory here (operator, 22 Dec); what costs no look may go.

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
  fits together: [Visualizer Reference](../../Reference/Visualizer_Reference.md), section 16F. A new block member is one
  line in the schema's `MEMBERS` and one in `concrete_rain_values.water_values`. A still (a snapshot, a paused Studio)
  waits until its street is whole. Each lamp's colour is a setting. Left: no reactivity baseline until step 6. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/plumbing/20261222_end_to_end/`.
- [~] 4. **Rain, rings, splashes** (22 Dec, `rendering/gl_programs/concrete_rain.py`): streaks and splashes rolled from
  the clock in the vertex stage, each lit by the lamps nearly behind it; a splash asks the kept picture where the ground
  is. Audit of the first pair: quiet 8 and 8, heavy 7.5 and 7.5.
- [~] 5. **Pipe, kerb, grate and steam** (22 Dec): all thick water is one [liquid
  body](../../Reference/Primitives.md#e30) (`rendering/gl_programs/concrete_liquid.py`): the pour, the mound it breaks
  into, the kerb's runnels and the hits' crowns are drops on their own flights that join, bend the lit street behind
  them and part into beads. Only the finest drops, the churn and the haze are strokes (`concrete_thrown.py`). A marched
  body looked like plastic, strands alone like a broom, a grid skin like cloth: none of the three is to come back.
- [~] 5b. **Autumn leaves** (operator, 22 Dec; `concrete_leaves.py`): maple, oak and birch, heaped where the kerb stops
  them, lying about, floating to the grate and coming down through the rain. The **grass** at the wall's foot and in the
  seams is a setting of its own (Grass, 0 to 4 tufts) and stands at 0 (operator, 24 Dec: "kinda out of place but not
  worth throwing away entirely"); more and better grass is a later piece of work. Settings: Leaves, Drifting Leaves (0:
  none).
- [~] 6. **The music**, over seven recorded songs, voices first, in both streets (22 Dec). Pictures, both presets at the
  same moments: `.artifacts/evidence/visualizers/concrete_rain/music/20261222_ten_songs/` (a calm and a strong moment of
  each of ten songs).
  - **Voice** (as of 22 Dec, replaced since: the voice now bends the lamps' reflections, Voice Bends, and changes no
    lamp's light; `VOICE_STEEP` is gone). The lamps followed it at r .67 to .83 over all ten songs, some 50 ms behind.
    Its curve is steep in the middle (`VOICE_STEEP`): a quiet song and a held passage stay well under a loud voice (the
    middle of a song .4 to .7 of the way up), and within four seconds the light moves by .38 to .65 of its range (.21 to
    .44 before the lamps were made quicker). No song reaches the top; the longest any song holds a light within .08 is
    2.1 s.
  - **Hits** throw the heavy drop's crown (`great` in `concrete_splash.py`) and up to seven small ones about it; the old
    mesh crown and its ring of dots are gone, 13 thousand pieces a frame less. A kick throws .40 to 1.75, a snare's drop
    .24 to .60, and an equally strong kick always more; only a kick over `KICK_LEAST` stands up as a tall crown, so a
    soft one stays a small drop. What lies between two strong hits is kept small (`THROW_CURVE`), so the beat stands
    out. A strike's rings last by its size (.55 to 2.2 s) and fade out: before, all 32 places were always taken and old
    rings were cut off while still seen. `test_every_hit_lands_where_the_home_view_shows_it` keeps every place inside
    the picture.
  - **Lamps and air.** What is far keeps the night's own glow: a lamp there lights the air close by, never a whole roof
    or the horizon (`breath`, `far_`). In the alley the air breathes with the lamps that light the air (`airOf`,
    `AIR_OWN`): the kept light of a wall and of the mist before it were dimmed as one, so the wall's shadows cut
    straight edges into the lamp's glow.
  - **All ten recorded songs** (22 Dec; the mode was fitted on seven): 161 to 255 kicks, 138 to 219 snares and 151 to
    212 waves a minute; after a song's first seconds no gap without a drop or a wave is longer than 1.5 s. A song
    recorded quieter (1985, Cindarella Man) keeps its strong hits since the passage's window was narrowed to .36 to .46.
  - **ThisisStan, once, as a torture test** (operator, 22 Dec: soft start, the beat at about 30 s seen as regular
    reactions, the voice at about 50 s still told from an unchanged beat). It found the three faults named above (soft
    hits as large as the beat's, the beat's coming unseen, rings cut off). Now kicks throw .59 on average in the first
    20 s, .84 from 20 to 30 s and .90 after; the strong snares sit on the song's .375 s grid (r .75); from 45 to 58 s
    the voice's lamp moves between .38 and .82, r .43 with the voice and .05 with the beat's lamp. What is left is the
    song's: its kicks are syncopated, and soft bass notes are heard as kicks.
  - **Every reaction has its own row in Studio** (22 Dec): Rain Reactivity, Stir, Kick and Snare Splashes, Voice Ripples
    (now Voice Bends), Hi-Hat Glitter, Pipe Surge (the corner). The rows of light are today Lamp Pulse, Lamp Brightness
    and Window Beat; Voice, Kick and Snare Light are gone.
- [~] 6h. **A few more controls, nothing else changes** (operator, 25 Dec). At their base values, which are what we have
  now, every picture is the same to the bit, but for the pipe. Kept small on purpose, because Concrete Rain's tasks take
  exceptionally long.
  - [~] *Lamp Pulse:* how strongly the street's lamps answer. Lamp Sparks ends at 100 %, which is today's strength; it
    goes on to 200 % and keeps its stored value.
  - [~] *Lamp Brightness, lowest and highest:* one range control: what a lamp gives while it rests (100 % is today's),
    and the most it may reach at its strongest pulse (its base is today's strongest). The light reaches the shaders
    through `u_lamp_light` and `u_flare`, which `concrete_rain_values.py` works out each frame, so the street is neither
    marched nor baked again. The rest between two pulses of a lamp (`FLARE_RESTS`) stays: at any setting no lamp and no
    street may flash faster than today.
  - [~] *Rain Splashes:* the size of the splashes the falling rain itself makes, 0 to 2, base 1. Kick and Snare Splashes
    exist already and stay. It needs one number in the splashes' vertex stage (`gl_programs/concrete_rain.py`), a light
    text.
  - [~] *The gutter pipe in Preset 1 is 20 % darker* (operator): the material `ZINC` of the corner's street, colour and
    glow alike. The one change that bakes and compiles the street's text again, so it is made once, last, and judged by
    one picture beside the old one.
  - *Built 26 Dec:* one scale for Lamp Brightness, 100 % today's rest and 200 % today's strongest pulse, 20 to 300 %;
    Lamp Pulse over 100 % shows its whole strength only with the highest raised too. The pipe's material gives 0.56 of
    its light, which the picture shows as a fifth darker. At base values Preset 2 is the same to the bit; in Preset 1
    some pixels beside the pipe differ by 1 or 2 of 255, the newly compiled text's rounding. Both presets hold the new
    keys at those base values. Evidence `.artifacts/evidence/visualizers/concrete_rain/20261226_small_controls/`.
  - *Before it is sent off* (the lead's gate): one bake; proof by one frame of each preset before and after at base
    values, no recordings replayed, no new captures. The likeliest waste is a look at the whole street again.
- [~] 6b. **Back to the plate** (operator, 22 Dec: the plate is still better in everything but its splashes). Rebuilt:
  the corner house and nine blocks behind it with cut windows, lamps with hoods, soft far lights, a cold night with
  amber only near a lamp, spray hanging over the road, a veil of far rain, a steel pipe with one bend; all thick water
  is the liquid body. Then light and air as one (operator: items outside the atmosphere, thin rain, a house no light
  reaches, the left side): the house stands turned with its lit side open to the eye, the air is dark and neutral and
  blue only round the blue lights (`cool`), rain is lit in each lamp's cone (`shafts`), the wall and pipe take one amber
  light from the street, every slab has its own wet face, a hit has two to four rings and none on stone. Strict audits,
  plate then own: ninth 6 and 7, tenth 6.5 and 7, eleventh 7 and 7.5 (quiet 8). Rounds of 22 Dec evening, on the
  operator's eye: the pour runs to the kerb in arms with stone between and foam only under them; the left pier is
  weathered granite. **One long house** at the plate's angle, no blocks behind it on the left, of the pier's own granite
  (`grit`, `bare`) coarser for its distance, soaked and dark; its windows by `windowAt` and `litAt`. The **crossing**
  runs from our kerb to that front; the snare's rows lie on its stripes. The **pole** is a plain dark pipe with torn
  pale bands, crusted and rusting, a cold edge and a beaded warm one, and stands in its own reflection. **Distance**
  (`concrete_water.py`): a lens blur by depth from 15 m on (5 px at the house, 16 px at 90 m, at 1440p), bright cores
  blurred apart so a lamp stays compact; the falling water bends only what lies past 36 m (a bent house read as wobbly,
  22 Dec); mist in four banks between the rows (`banks`). An edge pixel keeps one side's depth and both sides' light, so
  the blur asks the nearest depth round each tap; without that every lamp had outlines round it. Audits, plate then own:
  fifteenth and sixteenth 7.5 and 8, seventeenth (harsher) 7 and 7.5, eighteenth 7.5 and 8. **The operator approved
  Preset 1 (22 Dec: "visually it is impressive"; the crossing's wear "is perfect").** What it looked like is
  `approved_hits.png` and `approved_quiet.png`; the upscaler and all later work are held to it. The last rounds: the
  front in courses of blocks with fine grain (a coarse grain blurred to blotches), small hooded lamps, bars laid as the
  front lies, narrow columns on the road. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/native/20261222_liquid/`.
- [~] 6d. **Motion, for the upscalers and for the orbit** (operator, 22 Dec: built with motion vectors in mind). The
  upscalers' half is built: Render Method (Native, DLSS, FSR) on this mode's 3D Quality page. The street, its water, air
  and mist are drawn at two thirds a side (`small.frag`, which also writes depth); `motion` and `lift` prepare the step;
  leaves, thick water, falling rain and bloom follow at full size. Audited beside the approved picture (22 Dec): Native
  9.8, DLSS 9.0, FSR 8.8, all to ship. Evidence
  `.artifacts/evidence/visualizers/concrete_rain/native/20261222_upscalers/`.
  - **Falling rain** bends what is behind it, so the water pass writes what a streak shows as a second image and the
    liquid's surface pass lays it over the upscaled street, sharp at every method.
  - **Water keeps no past.** Told to keep it, both methods washed the rings out and dulled the sparkle. Flat wet ground
    is said to come from outside the picture (`openWater`), except within seven pixels of an edge: with three, FSR took
    the water's motion for the joints beside it and dotted them. A stone in the road is no edge: an edge meets four or
    more of the 25 places looked at. With no past, either method only enlarges, and FSR made round beads of the glints
    and DLSS dim ones, so `open.frag` enlarges the water itself, after the step (.1 ms at 4K).
  - **Found on the way, for every method:** the air was computed twice a pixel, and the noise is now two small tables
    made once (`noise`, `noise_deep`). Standing at 4K: 6.8 ms before, now Native 3.5, DLSS 3.2, FSR 2.8. At 1440p 1.6,
    1.5 and 1.3. No part of the water costs more than .4 now, so this is where it stops: **2.5 ms is a direction, not
    a gate**, and the picture is never thinned for it.
  - **A moving view keeps its light** `[~]` (23 Dec, after the operator's live test: "the entire scene goes dark/black
    before slowly lighting up"). A copy of the finished street is looked up from the new eye, and what the copy never
    saw gets light of its own from the first record on, so no moment of a turn, a zoom or a new size is dark. How: [a
    moving view](Concrete_Rain_Handover.md#a-moving-view). 91 MB more on the card. What a
    turning frame costs is 6e's. Evidence `live_faults/20261223_turned_camera`.
- [~] 6e. **The street built lightly, and its text compiled quickly.** Built on 24 Dec, both parts and the drag; what
  was done, every figure and how the mode is wired: [the handover](Concrete_Rain_Handover.md).
  1. **A frame while the street is built or the view moves** (lead, 23 Dec: first). `[~]` since 24 Dec, hand-ins 1a and
     1b: at 4K over a standing frame, one frame in twenty, building cost 2.6 ms in the corner (6.7 before) and 2.4 in
     the alley (4.3), turning 4.9 (12.4) and 2.8 (5.6), and part 2 made it less again (building 1.2 and 1.3, turning
     3.3 and 3.4); the finished picture and the turn are those from before. How, and what is left: [the
     handover](Concrete_Rain_Handover.md#1-a-frame-while-the-street-is-built-or-the-view-moves).
     **Decided by the lead, 24 Dec:** these times are accepted and the bar of 1.5 ms over a standing frame is dropped.
     A view turns only while somebody turns it, and what would win more turns the lit wall's edge into a comb. **A drag
     of the card's edge** is on film since 24 Dec, both streets: no dark and no grainy frame, soft where the old shape
     showed nothing.
  2. **The first compile**, `[~]`: where the eye's rays end, what is there and the light are compute entries of their
     own. On a cold cache the first whole picture comes after 5 to 6 s in the corner (22 to 25 before) and 6 to 11 in
     the alley (19 to 21), with the same picture and the same standing frame. Preparing shaders ahead, with a visible
     step, is [planned](../QoL.md) on top of it. It delays the first picture and freezes nothing since ABI 88
     ([R-312](../../Historical_Bugs/R-312_A_Layout_Load_During_A_Heavy_Compile_Froze_Or_Ended_The_Saver.md)).
- [ ] 6c. **The alley** (Preset 2), same bar, `[~]`. **The operator, 22 Dec:** first "quite a bit of oversharpening ...
      aggressive lights where slightly softer ones would do. Remember it's a dark oppressive scene not a disco"; then
      "some of our areas are genuinely better than the mock now but continue until you are satisfied that our overall
      quality is equal or superior ... moving slowly to the quality parity part now instead of 1:1 placement", about 80
      % there. So the auditor now asks "equal or better", not "same place", and every item he named stays open until it
      holds. **The window is done:** "Our windows are better than the mock now I'd say"; leave its look alone. After
      round seven: "It's close to perfect ... nothing else feels weak to me at this stage" but the sky above the far
      building (more mist and distortion), and "your colours are better": keep them. Round eight's auditor: equal to the
      mock overall, the torn cloud better, crowns equal. Its two changes are in: the far roofs a faint step darker than
      the cloud, the crowns flared. Pictures: `.artifacts/evidence/visualizers/concrete_rain/alley/
      20261222_rebuild/r8_full.png`. **In the mode since 22 Dec:** Street in Settings and Studio, Preset 2 "Back Alley", its
      music (6). At every end of the camera's range nothing outside the scene shows. Leaves, off in the preset, float:
      gathered along the skip and round the post, or drifting across. 4K with loud rain, median of a standing frame on
      the 4090: 2.98 ms native, 3.23 DLSS, 2.81 FSR (the corner 3.60, 3.30, 2.88); marching 7 to 9 ms for the first
      seconds after a change of view.
- [~] 6f. **Silhouettes in the lit windows** (22 Dec, both streets, optional; built, `concrete_window.py`). The
      Studio's Window panel: In the Window (Nobody, Human, SBR; a table of shapes, as more may follow) and Slow Rock, a
      very slow lean left and right that also runs while idle. Rules:
  - The SBR shape is a cartoon box, not a person: a box a little wider at the top, thin arms hanging with round hands,
    two short legs with round feet, a rope tied round its lower third (its waist) and running straight up out of the
    window. It swings from the top of that rope. His example: `.artifacts/evidence/visualizers/concrete_rain/alley/
    20261222_window_silhouettes/sbr_example.png`.
  - The human stands and has no rope; it sways from its feet.
  - Only a shadow on the glass: soft-edged, a little behind the panes, under the rain on them, never outside the window.
    Drawn in the window's own plane, so each street's angle comes out right by itself.
  - It moves, so it is drawn each frame over the kept street and never baked into it. The room's light stays steady
    while it rocks (epilepsy rule).
  - Checked: switching one on changes nothing in the picture outside its own shape, at both windows.
  - **Found on the way:** on dark figures the rain drew yellow-green ticks. It read its light from the street some ten
    pixels off, because the kept image is larger than the picture; it now reads the very pixel it hangs in front of.
    The approved corner changes in its falling rain only (2 to 3 % of its pixels by more than 2 of 255).
- [~] 6g. **The first live run's faults** (operator, 23 Dec, run of 01:50, both presets; blocks the next builds). In the
  operator's words: "Idle state much too fast and active"; "Going into playing doesn't noticably improve rain or water
  flow"; "Light should have a fairly bright minimum and flare/spark a little from the highest octaves/notes, never
  pinning and never dimming"; "the waves are constant and don't feel like they carry any musical pattern to them or
  their force or shaping"; in Preset 1 "the waves seem to think the kerb is flat and draw over it making the geometry
  seem fake ... much worse in motion". All of it had passed here on stills and song charts: **this mode is judged in
  motion only** (`tools/labs/concrete_rain/motion.py`: films, runs of neighbouring frames, light over time). Built and
  passed by the lead and the Visual Auditor on films; the operator has not seen it yet. What the music does stands
  [above](#what-the-music-does); this is what binds a later change:
  - **Light.** Every part of the picture is at least as light as at rest, whatever plays (the least any ninth of it
    falls to is .97, over three songs and a pause); the kept light of walls and ground takes no part in the music.
    Sparks are a soft glow over the lamp and soft facets in its own column (`HEART`, `GLOW`, `GLINTS`), never the whole
    column: that beat with a third of the picture. They were thin rays until the operator saw them live ("should be
    softened, pulses kept"; 23 Dec), and go out a fifth slower since. No lamp, and no lamps that stand together
    (`Street.together`), spark more than three times a second. A far lamp is seen a little beside its place through
    falling water, and its spark goes with it (`swims`).
  - **Waves.** One history in the record (`u_heard`: 64 samples of height, bend and stir, 36 ms apart) and one function
    of place that reads it (`heardAge`, `heardSlope`), in place of numbered waves. A front's way is uneven across it
    (`SLANT`), so a column snakes and stays whole and never breaks into stacked bars. At the corner no two fronts share
    a line since the live test ("always following a uniform shape? They feel a little forced"; `heardWave`): what was
    heard together runs in a line of its own, bowed, slanting or broken in two, sooner or later; a weak hit takes a part
    of the street, a strong one all of it. How much the road moves is as before, and along stone all run as the kerb
    takes them; a wave leaves nearly half of what
    a column shows without it (`WAVE_KEEPS`) and shows at most about twice of it (`WAVE_LIFTS`); its sides carry the
    water's small ripples (`RIDES`), or they are flat grey sheets. Before a broad, low and far light, the alley's
    door, a wave leans only so far as that light reaches (`gentle`): it had turned past it and cut its column into
    black slabs. The darkest bar across it is now .6 of the column round it (.26 to .34 before), and it bends still
    (`test_in_the_alley_a_wave_bends_the_doors_light_and_never_cuts_it`).
  - **The splashes stayed** (operator: "our hard achieved splashes were/are good, lets not damage those but still deal
    with all the problems"): shape, size, number, clear water, orange light, breaking and speed of every hit's splash,
    and its rings where it fell. Idle's slow pace never reaches a hit. In deep water a hit is grey however dim its
    lamps are (`test_a_hits_water_in_the_alley_is_grey_however_dim_the_lamps`); it had turned mint green.
  - **The harder it rains, the more small crowns.** Seen in one picture of the alley, main against now, same songs and
    seconds: in ordinary music 81 and 83, in loud music 104 and 105, in soft music 52 and 44, at rest 46 and 11 (a
    drizzle). While it pours they take a little more light than before; at rest and in the corner they are unchanged.
    They are flat and small beside the upright jets of the render of 22 Dec, which is older than the splashes the
    operator approved.
  - **The kerb is stone.** Road water ends at it: a wave runs up its face a little, wets it and goes back; the same at
    the pole's foot, the grate, the building and in the alley at walls, skip and bags
    (`test_music_never_darkens_the_street_and_its_waves_end_at_the_stone`).
  - **Idle is a light, steady drizzle** (operator: "Light drizzle is important"). Its drops fall at .36 of their speed
    in music and draw streaks of .58 of the length, a little brighter and more of them so that they are seen without
    searching (`FALL_RESTS`, `DRIZZLE`). The weather has a clock of its own, summed in the runtime, so its pace changes
    without a jump. One curve says what Rain means, and zero is dry air until music brings rain (`rain_hard`). The
    grate's steam is a few thin wisps out of its slots, soft at both sides and thinner towards their ends, and a plume
    only while music plays. Foam stands at the kerb only where water comes over it, so none at rest.
  - **Leaves.** At the corner every third leaf in the air crosses the whole view and never lands, high or low, two to
    eight metres off, tumbling, and the others fly a third farther before they come down (operator, 23 Dec: they "should
    sometimes float across the view without landing, current landing behaviour is good"; `PASSES`). Most of them were
    too small and dark to be seen without being told, so they came nearer and are as large as those that land. At rest
    fewer than half of those pass, and slower. One in twenty of those that land had so far to fall that it faded away in
    the air, in the middle of the picture; it comes quicker now and lies for a while like the rest. Guarded:
    `test_a_leaf_the_wind_keeps_crosses_the_picture_and_never_lands_and_about_every_third_is_one`.
  - **Playing is seen within the first second or two**: denser, longer, faster rain, the pipe, the first waves.
  - **Proof.** Over recorded songs, a pause, idle and the change to playing, both presets. The runtime hears every tick
    of a recording, 90 a second as in the app, whatever the film's rate (`tools/labs/concrete_rain/songs.py`): fed 60 a
    second it lost a third of the kicks. At rest, both streets stand beside the approved renders
    (`references/Concrete Rain Approved`). Evidence: `live_faults/20261223_first_report`, `20261223_second_report`,
    `20261223_last_corrections`.
  - **Cost.** The frame costs what it did before, at rest and in the loudest passage (4K, VRS on): the corner 1.90 and
    2.37 ms against 1.95 and 2.37, the alley 1.84 and 2.28 against 1.92 and 2.32 (table and method [below](#budget)).
    The sparks had cost the corner .3 to .37 ms, also while no lamp sparked: they are a small pass of their own now
    (`concrete_sparks.py`). What makes the corner dear is its street while it is marched, for some 73 s after a view or
    a size changed: 4.2 ms on top of a frame (one in twenty 7.0) against the alley's 2.3 (4.5). Half the rows in a step
    save only .7 ms of that and take twice the time, so the step is as it was. Most of a step does not depend on its
    rows, likely a few rays that march very long; that is for [6e](#order-of-work), which changes that text anyway. Not
    checked: the frame rate live.
  - **The operator's live test** (23 Dec): "Waves and splashes are very good", and six corrections, all built `[~]`: the
    view that turned dark (6d), softer sparks, waves with a line of their own and leaves that pass (each above), and the
    [windows that follow the voice](#what-the-music-does) (the drums since 24 Dec). Evidence:
    `live_faults/20261223_turned_camera`, `music/20261223_samesea_b`, `music/20261223_windows_depth`.
  - Left: the operator's own eyes on those, the live check, and [what the audit left
    open](Concrete_Rain_Handover.md#left-open).
- [ ] 7. **All round and above**, then more presets (neon side street, blue hour), the live check. Registration,
  Settings, Studio and two presets (Amber Night, Back Alley) are in.

Step 2 touches no file of another mode, so it can run beside the last primitives of step 10.
