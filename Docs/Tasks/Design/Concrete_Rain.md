# 7.3 · Concrete Rain, how it is built

## Summary

The first new mode: a night street in the rain where music changes the water and never the street. It is built on
Vulkan with the native core. This page holds what it must look like, how it is drawn, what the music does, what it costs
and what is left; [the handover](Concrete_Rain_Handover.md) says how it is wired, how it is measured and what is open.
The base idea: the street, its lights and mostly its camera stand still, so the expensive picture is made once and
refined, and each frame pays only for water.

## Index

- [The picture](#the-picture)
- [Two streets, two plates](#two-streets-two-plates)
- [The street is drawn once](#the-street-is-drawn-once)
- [The water is drawn every frame](#the-water-is-drawn-every-frame)
- [What the music does](#what-the-music-does)
- [Budget](#budget)
- [Order of work](#order-of-work)

## The picture

A low-angle night street: wet concrete and puddles, raindrop impacts and reflected city lights, from the operator's
package (`references/Concrete Rain V4 Annotated.zip`, `references/Low and High Reactivity Concrete Rain
Comparison.png`, both local) and the [plate](Plates/Concrete_Rain.jpg). In one glance: an amber street lamp and one warm
window against a black and blue night; their light drawn out in long broken columns over wet asphalt and a crosswalk; a
broken kerb with an iron grate near the eye; a downpipe that pours. The nearest third is texture (grit, seams, chips,
wet edges that catch amber), the far half is dark shapes, haze and out-of-focus lights. "Car lights over wet asphalt is
a very very good aesthetic for me" (operator, 22 Dec) is the measure of every choice.

It reads as **music changing the pavement's water** while the place stays. Binding:

- The same street, camera and lights at quiet and loud: two moments of a song show the same place with little or much
  rain. No teleporting camera, changing geometry or recomposed shot.
- Quiet: a steady drizzle, shallow lone ripple rings, low splashes, coherent reflections. Loud: denser and taller
  impacts, overlapping rings, more crowns and drops, more broken reflections.
- The wet look comes from the wet surface and its reflections, not from a painted trick that collapses when the camera
  or density changes. Keep the dark nocturne and the warm and cool mix; never daylight or flat blacks.
- No second renderer or reflection engine for this mode, no unbounded particles or fluid simulation without a measured
  reason, no anticipation of the song (current audio only), no second camera or input owner.

**The approved look is kept** (operator, 23 Dec: "in case there is negative drift"): both full renders of 22 Dec, the
hits, the splashes and a 4K pair, read-only in `references/Concrete Rain Approved/` of the main checkout (local, not in
Git) with a second copy in `D:/SRPSS_Keep/Concrete Rain Approved/`; `READ ME.txt` names what each is and the commit it
came from (`ffc8e83e8` the corner, `6c5229dd1` the alley, `2caf226a5` the splashes). Any change to this mode is judged
beside them, at the same size and at rest: buildings, lamps, colours, wet ground and splashes stay as they are there or
get better; only the rain's and the pour's amount follow the music.

## Two streets, two plates

Both plates are the operator's and both are reachable in Studio with settings alone (operator, 22 Dec).

- **Preset 1, the corner** ([plate](Plates/Concrete_Rain.jpg)): dark and gritty, no visible car (at most a soft light
  far off), the deepest distance blurred and misty, buildings that belong to the scene, a full distance, a real pour,
  thick rain that thickens with the music. The near street, the paving and the rainwater are liked: leave them.
- **Preset 2, the alley** ([plate](Plates/Concrete_Rain_Alley.webp)): nearly no colour. One cold white lamp on a banded
  post at the right, its cone full of rain; brick walls close on both sides; a barred warm window high at the left with
  rain on it; a fire escape above; a skip with a ribbed lid and a rubbish bag, both only wet edges; a worn poster; slack
  cables; a second white lamp and a lit doorway in the mist at the end; tall dark houses with tiny warm windows; the
  whole ground one sheet of black water with thin rings and small upright splashes. Contrast and wet edges carry it.
- **How:** the place is the setting **Street** (Street Corner, Back Alley), beside the lamps' colours, the rain and the
  haze. All that differs outside the drawing is one entry a street in `core/settings/concrete_rain_streets.py`: the
  camera's home, where kicks and snares land, which notes spark in each lamp and which setting colours it, whether a
  pipe pours. A third street is such an entry, its texts and its name. What is shared stays one text (light, lens, mist,
  rain, rings, splashes, tone); only the distance to the nearest thing, what it is made of, the lamps' places and the
  far lights are the street's own. Each street has its own packs, because both in one shader would double the build and
  the march; the eight packs whose text is the same are kept once.
- **Walls stand upright** in both plates: the lens is shifted down, as an architect's is, and tips only when the eye
  looks well down.

## The street is drawn once

- **Marched, not modelled** (lead, 22 Dec). A compute entry sends rays through one text that says how far the nearest
  thing is: worn slabs and kerbstones with their seams and chips, the bent kerb, the grate, the pipe, posts, walls,
  window frames, the road's crown, cracks and stones. Because nothing moves, each ray can be expensive: real area
  lights, shadows as soft as the lamp is large, one bounce, true discs of blur far away. Raster would need parts, shadow
  maps, a mirror pass and an ambient guess to reach less. The mode asks for no mesh shader; [N6.7](N6_7_Mesh.md)'s
  stones stay the answer where ground moves with a camera.
- **Only the eye's ray reads the fine grain.** Rays to a lamp and bounces run through two small volumes that hold the
  distance once (5 cm cells over the near 14 x 6 x 16 m, 20 cm over the rest), exact for their first centimetres; the
  ground is no part of them, because a coarse road shadows itself: two flat planes answer for it. A sample starts where
  the last one ended. Sixteen times faster than the plain march.
- **Kept images:** the street's light with the share of wet ground; normal, film and depth; how much each of eight lamps
  reaches a place (two images); and the street seen from under the road, half size, without the lamps' discs. Each new
  sample is mixed in; the trigger is a counter that stops at its last sample, so a still street costs nothing. A frame
  marches a band of rows its budget allows; a changed view starts over.
- **Lamps are weighed by the frame**, warm, cool and red ones each by itself, so any may breathe or fail without
  marching the street again.
- **All round.** The place is a small crossing: four corners of real parts, then cards of dark houses with windows, then
  haze. The orbit is the framed camera's, bounded to where that holds; every side is looked at before it is offered. A
  turn keeps its light from a copy of the finished street ([a moving view](Concrete_Rain_Handover.md#a-moving-view)).

## The water is drawn every frame

- **One full pass** over the kept images. The mirror part of the wet ground is left out of them and drawn here: each
  lamp by itself over the water's slope (this is what breaks the columns), everything else read from the picture under
  the road where that slope looks. At rest it equals the fully marched street; that pair is the proof to keep.
- **Rings are worked out, not simulated:** drops roll in three grids of ground cells, each a packet of waves with the
  short ones ahead, wobbly, fading where a wave is finer than a pixel. They stay sharp at any size, which no field of
  cells would. Hits ask for theirs in a short list. The [field](N6_1_Surface.md) stays the answer for water with edges.
- **The skin of the water** is eight waves of every length and side, each in patches of its own; more stir, more height.
- **Rain** is the [falling population](N6_1_Surface.md#rainfall-echo), seen where a lamp stands behind it and almost
  nowhere else.
- **Splashes vary and are soft** (operator, 22 Dec: "We want more variation and less sharpness to the splashes though
  than in the mocks"; the mocks' one crisp crown at several sizes is not to be copied). Impacts are rings and splashes
  that differ in height, lean, number of beads and softness; many are only a puff of spray. No crown twice, none crisp.
  A hit's crown stands in a whole ring, uneven, a finer lap inside it: torn into pieces it read as a ruled line through
  the foot. At the corner it takes the colour of the lamps beside it, held under its brightest without paling: an
  orange, never a yellow (operator, 23 Dec).
- **A splash is clear water, small, and judged at full size first** (operator, 23 Dec: "thin milk", then "large
  translucent hands"). `concrete_splash.py` works out how thick the water is, bends the lit street behind it through
  that slope and takes light only where it turns away or glints; light added to the picture can only look like milk. A
  kick's crown is a hand's width at the foot, a low ragged cup with short tips and loose drops; a harder hit throws more
  splashes round it (`STRIKE_SPLASHES`), a wider ring and more spray, never one bigger splash.
- **Far things in the water** follow one level of the lamps (`far` in `concrete_water.py`): between a near wall and the
  far end the picture's distance passes through places beside a lamp, which stood in the alley's water as an upright
  strip at every strong moment.
- **Running water** from the pipe and over the kerb is the [smoke's sheets](N6_3_Smoke.md) with weight instead of lift:
  lines let go from a lip, falling, torn into threads, bright where they turn their edge. All thick water (the pour, its
  mound, the kerb's runnels, the hits' crowns) is one [liquid body](../../Reference/Primitives.md#e30): drops on their
  own flights that join, bend the lit street behind them and part into beads; only the finest drops, churn and haze are
  strokes. Tried and not to come back: a marched body (looked like plastic), strands alone (a broom), a grid skin
  (cloth). The gutter's current is the field pushed toward the grate; steam from the grate is the smoke itself.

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

Every row is measured against recorded songs: right place, right moment, never pinned. Binding (operator):

- **A sustained passage still shows its changes** (22 Dec). While singing or a full mix goes on, a change of the voice
  or of the sound is seen. A held note or a wall of sound never leaves a light, the rain or the stir at its top.
- **A cold five seconds and a hot five are the same** (22 Dec). Nothing the mode hears adapts to the song: no dynamic
  floor, no adaptive sensitivity ("while they help a lot to give reactions they ... can make songs suddenly react in
  ways that don't make sense"). Voice, bass, middle and the passage are on fixed scales. A hit is as strong as its own
  part of the music jumps in it (`hit_strength`: bass for a kick, middle or top for a snare, above the lowest of the
  last 50 ms), weighed by how loud its passage is (`HIT_PASSAGE`), or a soft intro throws as much water as the beat
  after it.
- **The rain has its whole range** `[~]` (23 Dec: "rainlevel/water level is feeling pinned ... we should be 0.1-1.0").
  The bus's absolute level is read on one fixed scale (`rain_level`, 3.4 to 8.9): the same sound is the same rain
  whatever came before it, so a quietly recorded song rains less than a loud one. Over ten songs it runs .13 to .87 from
  the 5th to the 95th percentile and up to .93 in the loudest.
- **A lamp gives its whole light, always** (23 Dec: "both presets are constantly flickering and dimming the whole scene
  lighting ... don't degrade our lights from what we achieved, just rework the dimming aspect"). `Lamp.gives` is what
  each gave when the look was approved, and nothing heard reaches it
  (`test_a_lamp_gives_its_whole_light_whatever_plays_and_sparks_only_come_on_top`). Sparks come on top, in few pixels,
  never on walls or ground.
- **The beat turns up the lit windows** (24 Dec: pulses "should focus on beats/drums and have slower decay"; the depth
  of 23 Dec: "by up to 40%", "distant ones ... up to 20%"). They never give less than the approved light; what a window
  throws goes with it (the wall, its column in the water, the alley's glow); who stands in a window stays dark. A kick
  or snare stronger than .42 of the mode's scale is the beat. **Hardly a voice** ("their voice reaction keeps you from
  feeling the sync with the kicks/drums"): a snare counts by the weaker of its middle and top (`WINDOW_BOTH`), so no
  sung syllable passes for one and no hat; a click of the highest notes over a jump of the bass counts too
  (`WINDOW_BASS`, `WINDOW_CLICKS`, `CLICK_POWER`), and without a drum a voice carries them at .20 of a hit's light at
  most (`WINDOW_SINGS`). Against each song's own beat the windows answer 70 of 100 beats in one song and 63 in another.
  A rest between clicks, as the lamps have, lost the beat behind a weak click: they rise fewer than three times a second
  without one. Up in .045 s; what a hit left is mostly gone in .26 s and the window follows it at .17 s (`WINDOW_LEAST`,
  `WINDOW_STAYS`, `WINDOW_FOLLOW`).
- **The two fifths are what the picture shows, not the light** `[~]` (lead, 23 Dec: at 960x540 the window at the top of
  a phrase could not be told from between two). The light goes far higher (`Street.window`, `OTHER_WINDOWS`), a pane
  takes it only up to `PANE_MOST` so none turns white, bars, frame and figure take none (`sung`), and what the glass
  cannot show goes softly into what it lights (`windowGlow`, the wall, the column in the road).
- **Nothing stands at its top.** In the alley's loudest passage the middle of the picture is 1.7 times as light as at
  rest; of what is added, 76 % is falling rain lit by the lamp, 20 % the haze with it, 5 % sparks.

## Budget

At 4K on the 4090, as a direction and not a gate: **2.5 ms a frame** standing still, water and rain included; **4.5 ms**
while the camera turns; 350 MB of images at most. A lower 3D Quality keeps fewer and smaller images, never a different
scene.

Measured (4K, card held near 2750 MHz; `tools/labs/concrete_rain/cost.py`, whole frame, VRS on, rest / loudest):
corner 1.90 / 2.37 ms, alley 1.84 / 2.28 ms; since the water's cuts (27 Dec) .45 and .50 less. With DLSS or FSR at
Quality the frame is near the same.

- **Two pixels wide is the VRS rate** (the default) because this water's glints and rings lie along the rows: at 3x it
  is told from full rate only at slanted edges; two pixels tall or two by two visibly step the water. DLSS is softer, so
  the native size with VRS is the default. VRS stays on under DLSS and FSR: the pass that feeds the upscaler gives near,
  dry things their own pixels and lays a curve between the pairs
  ([times](../Performance.md#upscalers-that-do-not-save)).
- **What is near and dry keeps its own pixels under VRS**, or thin bright lines on the alley's dumpster and bags turn
  into staircases (operator, 24 Dec: "very aliased"). The pass notes in alpha how much of a dry place's own light ends
  in the picture and the full-width pass after it (`concrete_liquid.py`) gives each second pixel its own light. Test:
  `test_vrs_leaves_what_is_dry_and_near_its_own_light_pixel_by_pixel`.
- **What a big fragment carries costs every pixel, asked for or not.** The sparks' text in the water's fragment made it
  .3 ms dearer while no lamp sparked; rare things get a pass of their own.
- **Measure with real strikes.** Without them the water looks a millisecond cheaper than it is.
- **The water's price moves in steps of up to a third of a millisecond** (27 Dec) with how its text is put, and neither
  its length nor its registers say when: time every change of it. The driver writes out each loop whose end it can read;
  `LOOPED(n)` in `concrete_water.py` hides the end, so the loop stays one, and for the far places' and the shafts' that
  won the step. What the driver worked out ahead must then be told in the same rounding (`_far_places`, `CONES`).
- **A step of the street** on top of the frame (32 rows at 4K) lasts as long as its longest ray; its figures and the
  first compile's are in the handover's
  [6e](Concrete_Rain_Handover.md#1-a-frame-while-the-street-is-built-or-the-view-moves). The first seconds after a
  change of view march the street in half-height steps (`DETAIL`, .125 Mpx at High), fade in over two seconds and are
  sharp after some 12 s.
- **Images** take 430 MB kept and 285 MB drawn into at 4K in the corner (the alley 63 MB less), some 150 MB more under
  an upscaler: over the direction above. Cadence comes before memory (operator, 22 Dec); what costs no look may go.

## Order of work

Each step ends in pictures beside the plate, past the Visual Auditor, before the next. The numbers are cited by the
code.

- [x] 1. **Can the core do it:** yes. `StorageImage` stays between frames and is resized by `image_size`, a compute
  entry runs only when its counter changes, a pass is skipped by `when`.
- [~] 2 and 3. **The street at night, wet and still** (the [lab](../../../tools/labs/concrete_rain/lab.py)).
- [~] 3b. **Into the core:** `rendering/gl_programs/concrete_street.py` and `concrete_water.py`, the program
  `rendering/native/concrete_rain_program.py`, seen through `tools/labs/concrete_rain/native_lab.py`. The GPU keeps
  which band comes next, so a record never drawn loses nothing; while a place has few samples its light is shared with
  neighbours on the same thing.
- [~] 3c. **The mode's plumbing:** record, settings, Settings page, Studio, clip replay, Guided Setup preview, baked
  packs; off by default. Map: [Visualizer Reference](../../Reference/Visualizer_Reference.md), section 16F. A new block
  member is one line in the schema's `MEMBERS` and one in `concrete_rain_values.water_values`. A still (snapshot, paused
  Studio) waits until its street is whole.
- [~] 4. **Rain, rings, splashes** (`concrete_rain.py`): streaks and splashes rolled from the clock in the vertex stage,
  each lit by the lamps nearly behind it.
- [~] 5. **Pipe, kerb, grate and steam** (`concrete_liquid.py`, `concrete_thrown.py`).
- [~] 5b. **Autumn leaves** (`concrete_leaves.py`): maple, oak and birch, heaped at the kerb, floating to the grate and
  coming down through the rain. Grass at the wall's foot and seams is its own setting (0 to 4 tufts) and stands at 0
  (operator, 24 Dec: "kinda out of place but not worth throwing away entirely"); better grass is later work.
- [~] 6. **The music**, voices first, both streets ([above](#what-the-music-does)). Hits throw the heavy drop's crown
  (`great`) and up to seven small ones; a kick throws .40 to 1.75, a snare's drop .24 to .60, an equally strong kick
  always more, only a kick over `KICK_LEAST` stands as a tall crown, and what lies between two strong hits is kept small
  (`THROW_CURVE`). Rings fade by size (.55 to 2.2 s); `test_every_hit_lands_where_the_home_view_shows_it`. Every
  reaction has its own Studio row. Far lamps light only the air close by, never a roof or horizon.
- [~] 6h. **A few more controls** (operator, 25 Dec), each the same picture at its base value: Lamp Pulse (to 200 %),
  Lamp Brightness as one range (20 to 300 %, 100 % today's rest, 200 % today's strongest pulse), Rain Splashes (0 to 2),
  and the corner's gutter pipe 20 % darker. No lamp and no street may flash faster than before at any setting
  (`FLARE_RESTS`).
- [~] 6b. **Back to the plate**, the corner. **The operator approved Preset 1** (22 Dec: "visually it is impressive";
  the crossing's wear "is perfect"); what it looked like is `approved_hits.png` and `approved_quiet.png`
  (`.artifacts/evidence/visualizers/concrete_rain/native/20261222_liquid/`); upscalers and later work are held to it.
  Rules learned: one long house at the plate's angle and no blocks behind it on the left; a lens blur by depth from 15 m
  on, bright cores blurred apart so a lamp stays compact; falling water bends only what lies past 36 m (a bent house
  read as wobbly); an edge pixel keeps one side's depth and both sides' light, or every lamp gets an outline.
- [~] 6d. **Motion, for the upscalers and the orbit.** Render Method (Native, DLSS, FSR) on the mode's 3D Quality page.
  The street, water, air and mist are drawn at two thirds a side (`small.frag`, which also writes depth), `motion` and
  `lift` prepare the step; leaves, thick water, falling rain and bloom follow at full size. **Water keeps no past:**
  told to, both upscalers washed the rings out; flat wet ground is said to come from outside the picture (`openWater`)
  except within seven pixels of an edge, and `open.frag` enlarges the water itself after the step. No frame of a turn,
  zoom or new size is dark.
- [~] 6e. **The street built lightly, its text compiled quickly:** [the
  handover](Concrete_Rain_Handover.md#6e-step-by-step). The times are accepted and the bar of 1.5 ms over a standing
  frame is dropped (lead, 24 Dec). Preparing shaders ahead, with a visible step, is [planned](../QoL.md).
- [ ] 6c. **The alley** (Preset 2), `[~]`, held to "equal or better" than the plate (operator, 22 Dec: "moving slowly to
  the quality parity part now instead of 1:1 placement"; "a dark oppressive scene not a disco"; "Our windows are better
  than the mock now": leave their look; keep our colours). Left: the sky above the far building wants more mist and
  distortion. It is in the mode as Back Alley.
- [~] 6f. **Silhouettes in the lit windows** (optional, `concrete_window.py`). Studio Window panel: In the Window
  (Nobody, Human, SBR) and Slow Rock, a very slow lean that also runs while idle. The SBR shape is a cartoon box a
  little wider at the top, thin arms with round hands, two short legs with round feet, a rope tied round its lower third
  running straight up out of the window, swinging from its top (example:
  `.artifacts/evidence/visualizers/concrete_rain/alley/20261222_window_silhouettes/sbr_example.png`); the human stands
  without a rope and sways from its feet. Only a soft shadow on the glass, under the rain, never outside the window,
  drawn each frame and never baked; the room's light stays steady while it rocks (epilepsy rule).
- [~] 6g. **The first live run's faults** (operator, 23 Dec). **This mode is judged in motion only**
  (`tools/labs/concrete_rain/motion.py`: films, runs of neighbouring frames, light over time); the operator has not seen
  the last corrections. What binds a later change:
  - **Light:** every part of the picture is at least as light as at rest, whatever plays; walls and ground take no part.
    Sparks are a soft glow over the lamp and soft facets in its own column (`HEART`, `GLOW`, `GLINTS`), softened since
    the operator saw them live; no lamp or lamps standing together (`Street.together`) spark more than three times a
    second. A far lamp seen beside its place through falling water takes its spark with it (`swims`).
  - **Waves:** one history in the record (`u_heard`: 64 samples of height, bend and stir, 36 ms apart) and one function
    of place (`heardAge`, `heardSlope`). A front's way is uneven (`SLANT`), so a column snakes and stays whole. At the
    corner no two fronts share a line (`heardWave`; "always following a uniform shape? They feel a little forced"); a
    wave keeps at least part of the column and lifts it at most about twice (`WAVE_KEEPS`, `WAVE_LIFTS`), its sides
    ripple (`RIDES`), and before the alley's low, broad door it leans only as far as that light reaches (`gentle`;
    `test_in_the_alley_a_wave_bends_the_doors_light_and_never_cuts_it`).
  - **The splashes stay as they are** (operator: "our hard achieved splashes were/are good"): shape, size, number, clear
    water, orange light, breaking, speed and rings. Idle's slow pace never reaches a hit; in deep water a hit is grey
    however dim its lamps are (`test_a_hits_water_in_the_alley_is_grey_however_dim_the_lamps`). The harder it rains, the
    more small crowns.
  - **The kerb is stone:** road water ends at it, at the pole's foot, grate, building, alley walls, skip and bags
    (`test_music_never_darkens_the_street_and_its_waves_end_at_the_stone`).
  - **Idle is a light, steady drizzle** ("Light drizzle is important"): drops at .36 of their music speed, streaks .58
    of the length, brighter and more of them (`FALL_RESTS`, `DRIZZLE`); the weather has a clock of its own, so its pace
    changes without a jump. Zero Rain is dry air until music brings rain (`rain_hard`). The grate's steam is thin wisps
    and a plume only while music plays.
  - **Leaves:** every third leaf in the air at the corner crosses the whole view and never lands (`PASSES`;
    `test_a_leaf_the_wind_keeps_crosses_the_picture_and_never_lands_and_about_every_third_is_one`), fewer and slower at
    rest.
  - **Playing is seen within a second or two:** denser, longer, faster rain, the pipe, the first waves.
  - **Proof:** recorded songs, a pause, idle and the change to playing, both presets; the runtime hears every tick (90 a
    second, `tools/labs/concrete_rain/songs.py`; fed 60 it lost a third of the kicks); at rest both streets stand beside
    the approved renders.
  - Left: the operator's own eyes on the last corrections, the live check, and [what is
    open](Concrete_Rain_Handover.md#left-open).
- [ ] 7. **All round and above** (every side and from above, nothing missing from any turn), then more presets (neon
  side street, blue hour) and, once at its acceptance, the live check under the calibrated game load
  (`tools/visualizer_live_check.py --load game60`, budgets in the [change
  checklist](../../Guides/Visualizer_Change_Checklist.md) 1C). Registration, Settings, Studio and the two presets are
  in. Proof for all round: stills with orbit and occlusion, wet reflections from moved views, multi-view native
  captures, GPU cost and device and lifecycle checks, no runtime Blender dependency.
