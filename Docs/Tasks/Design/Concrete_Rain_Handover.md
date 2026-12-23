# Concrete Rain, handover for its next builder

## Summary

Written on 23 Dec by the builder of 6g, for whoever takes 6e: how music, lamps and water are wired, 6e step by step with
everything known so far, the lab's commands, the traps, and what the last audit left open. What the mode must be, its
budget and its boxes stay in [the construction plan](Concrete_Rain.md); its owners in [Visualizer
Reference](../../Reference/Visualizer_Reference.md), section 16F. "Read in the code" and "expected" below mean: not
measured.

## Index

- [Where it stands](#where-it-stands)
- [How it is wired](#how-it-is-wired)
  - [A moving view](#a-moving-view)
- [6e, step by step](#6e-step-by-step)
  - [Before the first change](#before-the-first-change)
  - [1. The 73 seconds of building](#1-the-73-seconds-of-building)
  - [2. The first compile](#2-the-first-compile)
- [The lab](#the-lab)
- [Traps](#traps)
- [Left open](#left-open)

## Where it stands

- 6g (the first live run's faults) is in main since `93c97ef78`. The operator tried it live the same day: "Waves and
  splashes are very good", with six corrections. Two are the view that turned dark ([a moving view](#a-moving-view));
  the other four came after it, each a commit of its own: softer sparks, windows that follow the voice, waves with a
  line of their own at the corner, leaves that pass. After those came the rain's whole range (the lead) and the windows'
  depth as the picture shows it. He has not seen any of these yet.
- **Approved, and not to be touched by 6e:** the finished still picture of both streets (`references/Concrete Rain
  Approved`, `READ ME.txt` first), the splashes as a whole, the lamps' steady light, the drizzle at rest, the crossing's
  wear, both windows.
- 6g's pictures, before and after, are in `.artifacts/evidence/visualizers/concrete_rain/live_faults/`
  (`20261223_second_report`, `20261223_last_corrections`); the windows' newest state, still and in motion, in
  `.artifacts/evidence/visualizers/concrete_rain/music/` (`20261223_windows_depth`).
- Every change of `STREET_GLSL` (`concrete_street.py`) or the alley's text costs each driver the long first compile: put
  all changes to them into one merge.
- "Keep what is built", once a part of 6e, is in since 23 Dec: [a moving view](#a-moving-view).

## How it is wired

One frame goes this way: the runtime hears, the values weigh it by the Settings, the record carries it, the shaders draw
it.

- **Hearing**, `widgets/spotify_visualizer/concrete_rain_frame_runtime.py`, `ConcreteRainFrameRuntime.advance`: called
  at every engine tick, 90 a second. Every number stands at the top of the file with its reason (a hit's strength and
  the voice's drive, which Neon Lake reads as well, in `heard_music.py`). Everything is on fixed
  scales; nothing adapts to the song. It gives a snapshot:
  - `past`: 64 samples, 36 ms apart, each how high the bass and the beat stood, how far the voice bent, and the stir;
    `past_age` is the age of the newest. This is the whole of what the road shows. `waves` says beside it how strong the
    hit was that each sample is of (`WAVE_STAYS`), which makes its front wide or narrow.
  - `strikes`: up to 32 hits as x, z, size (a snare's below 0), age. `hit_strength` weighs a hit by the jump in its own
    band, `HIT_PASSAGE` by how loud its passage is; where it lands comes from the street's lanes and rows.
  - `flares`: a spark for each of 8 lamps from six bands between 4 and 20 kHz, at most three a second (`FLARE_RISES`,
    `FLARE_RESTS`, `FLARE_JOINS`).
  - `window`: how far the voice turns the lit windows up (`_light`, `window_level`), 0 to nearly 1. It hears the middle
    of the last .12 s of the voice, or drums and the analysis' own unrest hold it up.
  - `heard` (does anything play), `loud` (how loud it is now, on one fixed scale: `rain_level`), `stir`, `voice`,
    `runoff`, `surge`, `glitter`, and three clocks: `time` is real, `weather` and `fall` run slower while nothing plays
    (`WEATHER_RESTS`, `FALL_RESTS`) and are summed here, so none jumps when its pace changes.
- **Weighing**, `rendering/native/concrete_rain_values.py`, `water_values`: each member of the record from the snapshot
  and the Settings. `u_heard` is `past` times Beat Waves, Voice Bends and Stir, with `waves` as its fourth number;
  `u_waves` counts the lines a front may take (`WAVE_LINES`); `u_water` holds the weather's clock, the rain, the stir at
  rest and the haze; `u_clock` the real clock, the drops' clock, `past_age` and how hard it rains; `u_pour` the pipe,
  the steam, the glitter; `u_flare` the sparks; `u_windows` what the voice adds to the street's own lit window
  (`Street.window`) and to every other one. The others are marked in the kept street, by a number below 0 where the
  ground has its film (`gPane`). The first is done in the water's text, with `concrete_window.py`: `windowShare` says
  how much of what a place shows is its glass, `sung` adds the voice to that and stops at `PANE_MOST`, before the
  picture's curve turns it white, and `windowGlow` is the light in the wet air round it. Its column and what stands
  about take more than the glass can show (`COLUMN`, `COLUMN_GLOW`, `THROWS`). In the picture under the road, the far
  road shows itself first and mirrors on: such a place counts as far off as the window, or the column ends in a hard
  line. All of it is 0 without a voice. `u_lamp_light[n]` is lamp n's colour times `Lamp.gives`, a constant: **nothing
  heard may reach it**. Its spare fourth numbers carry the kick's and the snare's size settings and `heard` (`PLAYS` in
  the shaders). The members are declared once, in `core/visualizer_engine/concrete_rain_native_schema.py`.
- **Streets**, `core/settings/concrete_rain_streets.py`: all that differs between them outside their drawing. Constants
  of their drawing stand at the top of `CORNER_GLSL` in `concrete_street.py` and in `concrete_alley.py`. `STANDING` (0
  corner, 1 alley) is the one the water's text asks most: the alley's ground is one deep water without a kerb.
- **Water**, `rendering/gl_programs/concrete_water.py`, one full pass over the kept images:
  - `heardAge(p)` says how long ago the music was heard that this place shows, `heardSlope(p)` turns the samples there
    into the water's slope. A front starts 14 m away, is at 4 m after 1.3 s and at the feet after 2. `SLANT` makes its
    way uneven, so columns snake and do not break into bars.
  - `heardWave` is that for the corner's open road: every front in a line, a pace and a width of its own (`ownLine`),
    drawn from the moment it was heard, which each place works out for itself. Within 1.5 m of stone it goes over into
    the common way, so kerb, pole and grate are as they were. The alley has only the common one.
  - What a wave may do to a lamp's column is held at both ends: `WAVE_KEEPS` (at least so much stays) and `WAVE_LIFTS`
    (at most so many times more). `RIDES` ripples a wave's sides, or they are grey sheets. `gentle` limits the lean
    before the alley's door.
  - `shoreAt` ends road water at stone; `heardUp` lets it run up the kerb and leaves it wet. `strikeSlope` draws a
    hit's rings, `standing` the rain's rings on deep water, `wisps` and `steam` the grate's steam.
  - `swims` moves what is past `BENDS` metres a little sideways behind falling water. Whoever draws on a far lamp must
    use it as well, or lands beside it.
- **Over the water**, each a pass of its own (the order is in `concrete_rain_program.program`): sparks
  (`concrete_sparks.py`), leaves (`concrete_leaves.py`; at the corner every third in the air never lands, `PASSES`), the
  pipe's thick water and the kerb's foam (`concrete_liquid.py`), thrown drops (`concrete_thrown.py`), splashes
  (`_SPLASHES` in `concrete_rain.py`, shaded by `concrete_splash.py`; clear water that bends the street behind it),
  falling streaks, glow, tone.
- **The kept street**, `core/kept_street.py` and `street_values`: each record asks for one more step until the view has
  all of them, the small pictures of a new view first ([a moving view](#a-moving-view)). The entries `progress`,
  `street` and `mirror` run only when `street_step` changes. The GPU counts the bands itself (`due` in
  `concrete_street.py`), so a record never drawn loses nothing.

### A moving view

Until 23 Dec a new view began with an empty street, so the scene was black for as long as the view moved. Now
(`rendering/gl_programs/concrete_past.py`; who does what is decided on the GPU, in `progress_text`):

- **A copy** of the finished street (light, skin, both reaches; 1920x1080, the picture under the road 960x540) is made
  at rounds 1, 2, 4 and so on to 96 (`keep_text`), with the eye it was seen by. Its size is its own, so neither a turn
  nor a drag of the card's edge drops it.
- **A new view first gets small pictures**, one a record, six after a change (sixteen after a start): the whole view
  with one step's groups. A place the copy knows takes the copy's light and needs none of its own; every other place
  gets one sample a record, gathered over the small pictures before it.
- **`carry_text` and `carry_mirror_text`** lay that out at full size. Then the steps go on as ever. The kept light's
  alpha says how many samples a place is worth (`LIVE_GLSL` in `concrete_view.py`), so a round mixes into a carried
  place and never replaces it by one raw sample, and only places nobody has seen are smoothed.
- **What hangs in the air** before a place (a lamp's glow, the far lights) is taken out as the copy's eye had it and put
  in as this eye has it (`aired`).

It takes 91 MB on the card, whatever the card's size. Look at stills of a turn beside the same frames finished
(`motion.py film --moves ... --finished
...`): the light of the whole picture stays at 1.0 even when the road is missing.

**Its cost is open.** At 4K, medians: a turning frame takes 16.0 ms in the corner and 9.8 in the alley, against 4.2 and
4.1 standing and 6.7 and 7.5 while a step is marched. The corner's small picture is 8.4 of that (its first rays march
the exact street from the eye on), the one from under the road 2.4. The bar is 1.5 ms over a standing frame. Tried and
put aside: first rays that go by the distance volumes, and no light of its own where the copy shows the picture under
the road. That brought the corner to some 7.4 ms, but **the volumes know no road** (`mapGround` leaves it out for the
coarse street, `seek` knows it as a plane): rays fell through it. With the ground as a plane, as every later ray has it,
the road was back but for a black hole round the grate, where the ray is to go exactly: there it must stop going by the
volumes before it reaches the ground. Part of the 7.4 ms was the road that was not drawn, so measure again. The patch:
`live_faults/20261223_turned_camera/moving_frame_cheaper_unfinished.patch`.

## 6e, step by step

### Before the first change

1. Run `cost.py --marching` for both presets with `run_turn.py --alone`, so your "before" is your own. Known, 4K, on top
   of a standing frame:

   | A step of 32 rows | Median | One in twenty | Most |
   |---|---|---|---|
   | Corner | 4.2 ms | 7.0 | 8.5 |
   | Alley | 2.3 ms | 4.5 | 5.8 |

   Half the rows cost 84 % of that in the corner and 64 % in the alley. So some 2.8 of the corner's 4.2 ms do not depend
   on the rows: a group waits for its longest ray, and a step for its slowest group. What counts is the longest ray in a
   band, not the mean.
2. Keep a finished picture of both streets at rest, 3840x2160 and 1920x1080. The random numbers come from the pixel and
   the round alone, so an unchanged text gives the same picture again and a difference picture shows only your change.

What a step is: `DETAIL` at High asks for .125 megapixels, which at 4K is 32 rows (`band_rows`); 68 bands make a round,
96 rounds the picture: 6,528 steps, one a drawn record, 73 s at 90 a second. After round 1 (.75 s) the street is there,
after round 16 (12 s) no grain is seen; the other 60 s only refine.

### 1. The 73 seconds of building

It comes first (lead, 23 Dec): most likely what the operator saw as 61 to 78 frames a second. Measure after each part.

- **Find the long rays.** A lab build of the street's text that writes how many steps each kind of ray took in place of
  light: a picture a street, and the slowest band by time beside it. Three places to look first, read in the code:
  - `seek` (rays to a lamp, and every bounce) goes at least `e` a step, 6 mm in the near volume and 30 mm in the far
    one, for 90 steps. A ray that runs flat along a wall, the kerb or the grate's bars creeps some half a metre that way
    and is then counted as having met something: dear, and a wrong shadow as well.
  - `mirror_text` starts every ray of every round at the road (`gFrom` stays .001). `street_text` starts each at the
    distance the round before found. The mirror keeps its distance too (alpha), but as a mean of its rounds, and the
    water reads it: take the least of the neighbours and a margin, and leave what alpha holds. This picture costs up to
    5 ms in a few rows of the corner and nearly nothing in the rest.
  - `march` (the eye's ray) takes up to 260 steps of .82 of the distance and counts the cap as met. From the second
    round on it starts near its end, so it should be dear only in round 1 and at the edges of things.
- **End them.** How near counts as arrived grows with the distance (a pixel's own width there); a later ray starts past
  its own surface (`startsPast` does it for lamps already); a ray that leaves the street's box upwards or sideways ends
  at once; what is still under way at the cap takes the haze's light, never black. Then the finished picture against
  your "before" and the approved renders, place by place.
- **Spread the rest.** Rounds 1 to 16 at a step a record as now, then one every third record, from round 48 on every
  sixth: a rate in `next_step`, no shader in it. The step simply stands still in between. The street and the picture
  under the road take turns, never both in one record; that needs a trigger and a progress of its own for `mirror`.
  **Mind the stills:** snapshots, preset tiles and a paused Studio offer their frame again as often as
  `KeptStreet.records_short` says. They must go on taking a step a record, or every snapshot takes several times as
  long.
- **Keep what is built:** done ([a moving view](#a-moving-view)). Open of it: what a moving frame costs.
- **Done when**, in both streets at 4K: no frame while building costs more than 1.5 ms over a standing one, one in
  twenty included; a drag of the card's edge never shows a dark or grainy street; the finished picture is the approved
  one. The live frame rate is the lead's to look at.

### 2. The first compile

It comes second (lead, 23 Dec): the two big compiles freeze nothing any more, they only delay the first picture, by some
40 s ([R-312](../../Historical_Bugs/R-312_A_Layout_Load_During_A_Heavy_Compile_Froze_Or_Ended_The_Saver.md)).

On a cold cache a driver takes 16 s each for `street.comp` and `mirror.comp`, the water 2.9 s (22 Dec, the corner:
`native_lab.py --cold street.comp`). It runs in the background and the old picture plays on; a still waits for it
(`native_capture.py`, `CAPTURE_FRAMES`).

- **Known:** without the materials (`stuffAt`) it is 8 s, not 18. Without the near or the far shapes, the air, the noise
  or two of the three bounces it stays at 15 to 19 s. Loops kept from being laid out flat change nothing or make it
  worse, but for the one in `normalAt`, which has to stay as it is.
- **The way:** marching and materials in passes of their own. Expected shape: one entry that only finds where rays end
  (`map` and the volumes), one that only asks what is there and rolls the next rays (`stuffAt`), with the rays of a band
  in a storage buffer between them, run once for each of the three bounces. The street and the picture under it then
  share both entries with a switch in place of `STREET_MIRROR`, so the materials are compiled once and not twice. It
  also lets the rays of part 1 be sorted: what has arrived waits for no other ray.
- Time each cut with `--cold` before you build the whole. Limits: 128 passes, 12 targets, 16 storage images, 8 storage
  bindings in one compute entry (the street uses 5).
- [Shaders that prepare themselves](../QoL.md) come after this: one shader is the smallest piece that can be stopped.

## The lab

In `tools/labs/concrete_rain/`; no sound, no device, no window. Every run takes a turn (`python tools/run_turn.py --
python <script> ...`, from the main checkout's `tools`; `--alone` for what measures time). Songs are read from
`logs/visualizer_recordings`; the first use of one takes a while and keeps a reduced copy in scratch.

```
motion.py film --preset 1 rest=idle:9:3 ordinary=human_heavy1:26:3 loud=ragdoll_quiet_intro_loud_end1:18:3 comes_in=thisisstan:0:3:2
motion.py sheet --name loud --crop 300,600,480,270 --every 2 --count 18 --grow 3 --out <evidence>.png      (--differs 8: against the frame before)
motion.py light --preset 2 --songs human_heavy1 thisisstan --pause 5 --out <evidence folder>
cost.py --preset 1 --size 3840x2160 [--marching] [--step 0.0625 0.125] rest=idle:9 loud=ragdoll_quiet_intro_loud_end1:19
native_lab.py --place alley --size 3840x2160 --cold street.comp --parts --out <evidence folder>
```

- `--set '{"haze": 0}'` changes settings of a film. A film is 6 MB a frame at 1080p: sixty takes were 50 GB, so delete
  each one when its question is answered.
- **Main beside your branch:** start the same lab by its path in the main checkout; it takes the code of the tree it
  lies in.
- **Packs:** `tools/concrete_rain_native_shaders.py --write`, then `--check` (41 packs, some 8 s). Pictures come from
  the packs, never from the texts: no bake, no change.
- **Tests:** `tests/test_concrete_rain_mode.py`, and `test_shader_packs.py` after a bake.
- **Counting the rain's crowns** (6g's figures): draw each moment twice, with and without the rain's own splashes, and
  count the patches that differ by 9 of 255 or more.

## Traps

- **Judge in motion.** All five faults of the first live run had passed on stills and charts. Film neighbouring frames,
  look at them at 3x, then look at the difference to the frame before.
- **The runtime hears every tick**, whatever the film's rate. Fed 60 times a second it lost a third of the kicks, and
  the pictures looked calm and right.
- **Judge at normal size, with VRS on, at 1080p and 1440p too.** The alley's dumpster passed on 4K pictures and on
  enlargements; the operator saw staircases in the full picture. An enlargement shows shapes and hides steps.
- **A guard needs a real song's record.** A smooth made-up one did not tell the cut door from the whole one; the test
  passed over the deliberate break. Always run the break.
- **A number that says "as many as before" does not say it is seen.** The crowns were counted equal while the still
  showed few. Look at the picture too.
- **What a big fragment carries costs every pixel, asked for or not.** An early question saved nothing. Rare things get
  a pass of their own. The sparks went from .3 ms to nearly nothing that way.
- **Smaller steps are a bad trade:** 16 rows cost 3.5 ms where 32 cost 4.2, for twice the time.
- **After a change of the street's text the first capture looks hung** for a minute: the driver compiles. Wait.
- **Texts are Python f-strings:** a lone `}` stops everything after it has waited for its turn. Import
  `rendering.native.concrete_rain_shaders` and call `shader_files()` first; that takes a second and no card.
- **Never change a shader text while a run of yours is reading it.**
- **Do not mend a lost light with a film of grey** (it washed the alley out) or by lifting everything: find the wave
  that took it. `atan` for a star's rays leaves a ruled line; noise bent hard leaves hard edges.
- **The alley is not the corner with other walls.** What looked right in one was often wrong in the other. Check both,
  at rest, in ordinary and in loud music.
- **Colours are cut at .74 a channel in a hit's light.** With one lamp colour the cut tints it (it had turned mint
  green): keep the light grey before it is cut (`concrete_rain.py`).

## Left open

From the auditor's last list and my own eyes, places at 1920x1080. None blocks 6e; the first five are the corner's.

- [ ] In loud music the second orange column has a black gap with a flat upper edge at about (1675, 780 to 818).
- [ ] The right blue column jumps sideways at (1870, 502) and (1880, 690).
- [ ] The orange patch by the kerb, (1073, 775), has swirls like a finger print and a cut lower edge at y 805. For all
      three, `gentle` is the idea to carry over: a limit on how far a wave leans before a light that stands low.
- [ ] The crossing at (620 to 1090, 440 to 600) dissolves into ripples in loud music. It did before 6g too.
- [ ] Hard orange specks beside the smeared far lamps ([side defect](../SideDefects.md), with the place in the code).
- [ ] Small sharp lights that are no spark and stayed as they were when the sparks were softened: the threads and beads
      of water on the alley's post and the beads on its wires (all still, in the kept street), and the grains of water
      at the corner's pole (`falls`).
- [ ] Alley: its ground shows music only after some .6 s; the start's rain is seen at once.
- [ ] Alley: the white column beside the door still dims to about .42 of what is round it, the street lamp's to .32 to
      .41 (as before 6g). In ragdoll at 19.0 s that column bends hard at its foot, x 1290 to 1340, y 1030.
- [ ] Thin bright things that are still steps or dots at normal size with VRS on (auditor, 24 Dec, places at 2560x1440;
      all older than the smooth edges of that day). Alley: the lamp pole's left edge is a hard speckled strip (2040 to
      2065, 200 to 1130); the window sill above the lid is broken into white dashes (369 to 506, 640 to 674); the lid's
      back edge is finely stepped (768 to 856, 809 to 843). Corner: the kerb's glints are blocky (1050 to 1100, 1180 to
      1260); comb lines behind the sign's pole (800 to 870, 800 to 815); a thin dotted orange line at the kerb's foot
      (1194, 1162 to 1106, 1303). `softAt` in the street's text is the tool: it spreads a sample over two pixels where a
      street asks for it. Best after 6e, whose shorter rays touch the same place.
- Settled, not open: in the alley the rain's own crowns are flat and faint beside the render of 22 Dec. They stay (lead,
  23 Dec; a brighter rim and more heavy drops were tried). Only the operator reopens it.
- [ ] The mode's clocks grow coarse after a day without a restart ([side defect](../SideDefects.md)).
- [ ] Not measured: the frame rate live; the frame's cost with the windows' depth (no pass and no sample more, a little
      arithmetic while a voice is heard); that depth under DLSS or FSR in motion; the frame's cost on an idle card (the
      corner's two passes differed by .25 to .4 ms beside another run); the light over whole songs since the last change
      to the water's text (`motion.py light`).
