# Concrete Rain, handover for its next builder

## Summary

Written on 23 Dec by the builder of 6g and kept by the builder of 6e: how music, lamps and water are wired, 6e step by
step with what is done and what is known, the lab's commands, the traps, and what the last audit left open. What the
mode must be, its budget and its boxes stay in [the construction plan](Concrete_Rain.md); its owners in [Visualizer
Reference](../../Reference/Visualizer_Reference.md), section 16F. "Read in the code" and "expected" below mean: not
measured.

## Index

- [Where it stands](#where-it-stands)
- [How it is wired](#how-it-is-wired)
  - [A moving view](#a-moving-view)
- [6e, step by step](#6e-step-by-step)
  - [1. A frame while the street is built or the view moves](#1-a-frame-while-the-street-is-built-or-the-view-moves)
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
- 6e is done `[~]` (24 Dec): what a turn, a build and the first compile cost now, and how, is [below](#6e-step-by-step).
- Every change of `STREET_GLSL` (`concrete_street.py`) or the alley's text makes each driver compile most of the mode's
  packs again (5 to 11 s to the first picture): put changes to them into one merge.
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
  - `window`: how far the drums turn the lit windows up (`_light`, `window_hit`), 0 to nearly 1. A snare counts there by
    the weaker of its two parts (`WINDOW_BOTH`), so no syllable passes for one, and a click of the highest notes over a
    jump of the bass counts too (`WINDOW_BASS`). Without a drum a voice carries them a little (`window_voice`): it hears
    the middle of the last .12 s, or a drum in the voice's range would count twice.
  - `heard` (does anything play), `loud` (how loud it is now, on one fixed scale: `rain_level`), `stir`, `voice`,
    `runoff`, `surge`, `glitter`, and three clocks: `time` is real, `weather` and `fall` run slower while nothing plays
    (`WEATHER_RESTS`, `FALL_RESTS`) and are summed here, so none jumps when its pace changes.
- **Weighing**, `rendering/native/concrete_rain_values.py`, `water_values`: each member of the record from the snapshot
  and the Settings. `u_heard` is `past` times Beat Waves, Voice Bends and Stir, with `waves` as its fourth number;
  `u_waves` counts the lines a front may take (`WAVE_LINES`); `u_water` holds the weather's clock, the rain, the stir at
  rest and the haze; `u_clock` the real clock, the drops' clock, `past_age` and how hard it rains; `u_pour` the pipe,
  the steam, the glitter; `u_flare` the sparks; `u_windows` what the beat adds to the street's own lit window
  (`Street.window`) and to every other one. The others are marked in the kept street, by a number below 0 where the
  ground has its film (`gPane`). The first is done in the water's text, with `concrete_window.py`: `windowShare` says
  how much of what a place shows is its glass, `sung` adds the beat's light to that (a voice's, weaker, where no drum
  plays) and stops at `PANE_MOST`, before the picture's curve turns it white, and `windowGlow` is the light in the wet
  air round it. Its column and what stands about take more than the glass can show (`COLUMN`, `COLUMN_GLOW`, `THROWS`).
  In the picture under the road, the far road shows itself first and mirrors on: such a place counts as far off as the
  window, or the column ends in a hard line. All of it is 0 while neither a drum nor a voice has turned the windows up.
  `u_lamp_light[n]` is lamp n's colour times `Lamp.gives`, a constant: **nothing heard may reach it**. Its spare fourth
  numbers carry the kick's and the snare's size settings and `heard` (`PLAYS` in the shaders). The members are declared
  once, in `core/visualizer_engine/concrete_rain_native_schema.py`.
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
  all of them, the small pictures of a new view first ([a moving view](#a-moving-view)). The entries that march run
  only when `street_step` changes, in this order (`concrete_rain_program.program`; the texts are in `concrete_street.py`
  and `concrete_past.py`):
  - `progress` decides what this record does; the GPU counts the bands itself (`due`), so a record never drawn loses
    nothing. `keep` makes the copy, at its rounds.
  - `rays` and `rays_mirror` find where the eye's rays through the band end, `stuff` what is there for both at once,
    `street` and `mirror` the light of it, by two more hops. Between them lies one image, `hits`, as large as a band
    (`HITS_GLSL` says what stands where; 18 MB at 4K).
  - `carry_mirror` and `carry` lay a small picture out at full size.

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
- **The alley's cables** are thinner than the small picture's places (464 across at 4K, so 8 pixels each) and stood in
  steps, the thinnest in pieces: the whole time of a turn, .5 s after it, 1 s after a new size. Since 27 Dec
  `carry_text` draws them by their own numbers (`CABLES` in `concrete_alley.py`, which the street has too): each hangs
  in an upright plane, which a pixel's ray meets once. The small picture's places on a cable are left out, so the wall
  behind keeps its own light. .2 ms at 4K, only while the view moves; the corner's text is unchanged. Tried before it
  and dropped: guessing the edge from the small picture or from the copy, four ways; each left steps or put pale patches
  on the wall. Anything else that thin wants the same way. Test:
  `test_a_turning_view_shows_the_alleys_cables_where_they_hang`.
- **What hangs in the air** before a place (a lamp's glow, the far lights) is taken out as the copy's eye had it and put
  in as this eye has it (`aired`).

It takes 91 MB on the card, whatever the card's size. Look at stills of a turn beside the same frames finished
(`motion.py film --moves ... --finished
...`): the light of the whole picture stays at 1.0 even when the road is missing.

**What it costs** is in [6e's table](#1-a-frame-while-the-street-is-built-or-the-view-moves).

## 6e, step by step

### 1. A frame while the street is built or the view moves

At 4K, High, in ms over a standing frame (2.1 in the corner, 1.9 in the alley), the least of three passes over the same
frames; median, one frame in twenty, most (24 Dec, card at 2745 to 2775 MHz; "6e.1" beside "Before" in one run, "Now"
beside "6e.1" in another, which found the alley's turn at 6e.1 .6 dearer than the first had):

| | Before | 6e.1 | Now: split in entries `[~]` |
|---|---|---|---|
| Corner, turning | 8.2 / 12.4 / 13.3 | 4.0 / 4.9 / 5.0 | 2.7 / 3.3 / 3.4 |
| Corner, building | 4.2 / 6.7 / 9.4 | 1.8 / 2.6 / 3.7 | .7 / 1.2 / 3.5 |
| Alley, turning | 5.0 / 5.6 / 5.9 | 2.6 / 2.8 / 2.9 | 2.9 / 3.4 / 3.5 |
| Alley, building | 2.3 / 4.3 / 6.1 | 1.7 / 2.4 / 3.1 | .7 / 1.3 / 3.5 |

In that second run the alley's turn went from 3.2 / 3.7 / 3.8 to 2.9 / 3.4 / 3.5. The most of a build is its small
pictures, as in a turn. Part 1's times were accepted by the lead on 24 Dec and the bar of 1.5 ms over standing was
dropped; the last column came of [the split](#2-the-first-compile) unasked. The picture is the one from before; the last
rounds come a third later (97 s at 90 a second, not 73; after round 16, some 12 s, no grain is seen in either).

What a step is: `DETAIL` at High asks for .125 megapixels, which at 4K is 32 rows (`band_rows`); 68 bands make a round,
96 samples the picture, in up to 128 rounds (`concrete_past.LATE`), a step a drawn record.

**A step lasts as long as its single longest ray from the eye**, and that ray as long as it looks at the exact street
(`map`; some .03 ms a look before the split; less since, not counted by the look). So everything that was done makes
such rays look less often (`concrete_street.py`):

- **The volumes hold the street twice** along z: coarse, for the later rays, and exact but for the road, for the eye's
  (`clearOf`: how far nothing can be; `ALL_OF_IT` opens the street's own short cuts while they are made). A ray runs
  through them and asks the exact street for the last centimetres only. The road is met by a formula (`roadAlong`).
- **`map` asks only for what can be nearest** (`gNear`, from the volumes).
- **Sixteen looks a record** (`gMost`). A ray that is not done says where it stands (`left`, and `left_mirror` for the
  picture under the road: samples of its own, stops, the way, packed in bits by `leftOf`) and goes on in the next round.
  So every place has a count of its own, and the rounds past the 96th are for the late ones. After seven stops a ray
  ends where it was about to meet something, or goes on by the volume alone.
- **Where all round a pixel lies in one plane, seen flat, the ray starts just above that plane** (`gOnPlane`): slabs and
  walls seen flat were the late places before.
- **A moving view** asks the copy where a ray should end, and the street once whether it does (`gTry`); only a ray that
  finds nothing there marches, 72 looks at most (`SMALL_LOOKS`), 12 in the picture from under the road.
- **A ray that is out of looks can end in mid-air.** There nothing tells a direction; such a place faces up
  (`normalAt`). One place that holds no number is a black square of some 170 pixels in the bloom, for one frame.

Counted at 4K, places with all 96 samples: corner 99.5 %, alley 99.0 %, none under 8. The picture under the road (half
size): 99.1 and 92.5 %.

What was tried and dropped: 24 looks in a moving view (the fire escape's post and the kerb's edge went; 48 nearly); the
slope of the distance to tell a ray that brushes past from one that arrives (rays went through walls); starting right on
the plane (a chip's ridge was leapt over); no step past what counts as met (four times as many late places); the two
entries `street` and `mirror` in one compute pass, so that they run at the same time (24 Dec: 4.19 / 5.11 apart, 4.23 /
5.08 together, the alley the same: no change to the core); two looks that guess the third (four times as many wrong
distances).

**A trade, not taken:** the copy and the last small picture name the surface a ray will meet, and 32 looks do. That
takes some .5 / .9 ms off the corner's turn and nothing off the alley's. The rays cut off are those along the lit wall
at the corner's left, seen edge-on: its outer edge turns into a comb in some frames (10.2 steps a frame over the turn;
now 9.5, before 6e 9.0, by a true march none).

**Left, by size, in a turn** (corner; alley): the small picture's rays (.65, one in twenty .9; .8, .95), laying both out
(`carry`, .8; .5), the water (.5 more than at rest), the light (.17; .24) and what is there (.12), the picture under the
road in both its entries (.3; .6). Rays, what is there and light together were 2.3 and 1.5 in one entry. Nothing marched
and nothing lit, the small picture costs .03 ms.

**The card's edge dragged** (24 Dec, `drag.py` of that day; 264 frames, a new size each, both streets; right edge, lower
edge, corner, with rests): no dark and no grainy frame. The whole picture's light stays within 1.2 % of the same size's
finished picture, and no block of 16 pixels is ever without light. What the old shape did not show is soft: the alley's
left wall has some half of its glints there (4 levels of 255 for 19 at the worst place) until the hand rests. In one
frame a dozen single bright pixels stand in the shadow beside the alley's post. It is the same without the split: filmed
with main's code too, a pixel differs by .06 of 255 (corner) and .00 (alley) in the mean.

**Faults left in a turn, all there before 6e too:** in the strip a post has just uncovered at the far pavement, two weak
glows on the house and dashes in its left third (corner, frame 172); the wall's edge above. Rays that brush past end
wrongly there; which of the march's ways out does it is not proven.

### 2. The first compile

`[~]` since 24 Dec. On a cold cache, from the packs to the first whole picture (480x270, two samples, on this PC with
other work beside it; the core compiles on up to three threads): **the corner 5 to 6 s (22 to 25 before), the alley 6 to
11 (19 to 21)**. Each entry alone, in seconds (corner; alley; two tries or more each: on a busy machine one takes up to
twice the other):

| | One entry each | Split |
|---|---|---|
| The street | 20 to 21; 20 to 22 | `rays` 1.2; 1.4 to 1.9. `street` 1.7; 2.1 to 4.5 |
| Under the road | 14 to 18; 17 to 18 | `rays_mirror` .6; .9 to 1.1. `mirror` 1.2; 1.8 to 3.1 |
| Both | | `stuff` 2.3 to 2.6; 2.9 to 5.0 |

It runs in the background and the old picture plays on; a still waits for it (`native_capture.py`, `CAPTURE_FRAMES`).

- **What made it long** is not any one part: alone, the march took .5 s, the direction .5, the light rays .1, the air
  .1, the materials 4. Together they grow: with one hop 12 s, with three 13, with the entry round it 20. So they are
  entries of their own now, handing on numbers of 32 bits, and the lot (`gSeed`) goes on where the ray left it: the
  picture is the same but for rounding (finished stills: a pixel differs by .02 of 255 in the corner, .00 in the alley,
  a block of 16 by .4 at most).
- **The later hops must say that they are coarse where they ask** (`gCoarse = true` in `trace`, twice). The compiler
  cannot see that a second hop never needs the fine grain; without those two words `street` alone takes 12 to 19 s
  again. After a change of the light's text, time it: `native_lab.py --cold street.comp mirror.comp stuff.comp`.
- **Not done, not needed:** a storage buffer, or the hops as rounds of the same entries: the longest left is `stuff`,
  the materials themselves. The first hop taken out of the loop, in one entry: 20 s; all hops laid out: 27.
- **Limits:** 128 passes, 12 targets, 16 storage images (all 16 used in this mode), 8 storage bindings in one compute
  entry (`street` uses 7), a flat image's side 16384 (`band_rows` holds the rows for it), a deep one's 2048.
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
native_lab.py --place alley --size 3840x2160 --cold stuff.comp street.comp --parts --out <evidence folder>
```

- `--set '{"haze": 0}'` changes settings of a film. A film is 6 MB a frame at 1080p: sixty takes were 50 GB, so delete
  each one when its question is answered.
- **Main beside your branch:** start the same lab by its path in the main checkout; it takes the code of the tree it
  lies in.
- **Packs:** `tools/concrete_rain_native_shaders.py --write`, then `--check` (47 packs, some 8 s). Pictures come from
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
- **Smaller steps are a bad trade:** half the rows cost .73 of a step, for twice the time.
- **A fault of a moving view hides in the finished picture.** Film the same turn in both states, take the blocks that
  differ most for a moment, and follow such a place through ten frames: a post had a blob of light beside it for a
  quarter of a second that no still and no mean showed.
- **After a change of the street's text the first capture looks hung** for some ten seconds: the driver compiles. Wait.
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

From the auditor's last list and my own eyes, places at 1920x1080.

- **Settled, no faults, and nobody mends them** (27 Dec). This list called six things faults that are only light on
  moving water. The operator said it of the first: "That is how actual light works and how a highly reactive scene would
  look." The lead looked at the others in loud music, twelve moments of each street
  (`.artifacts/evidence/visualizers/concrete_rain/listed_faults/20261227_lead_look/`):
  - corner: the crossing's white stripes break up under strong waves; a column has a dark gap; a piece of the blue one
    stands to the side; the window's light by the kerb curls and ends at a wave's edge;
  - alley: the columns dim and bend as a wave passes; the ground shows a beat some .6 s later than the rain, because its
    waves set out 14 m away and run to the eye (`heardAge`), which is what this road is.

  The cure named here, a limit on how far a wave leans, would have made the scene react less.
- **Taken off as well** (lead, same look, 2560x1440): the "thin bright things that are steps or dots" of both streets
  and the "small sharp lights" of post, wires and pole. At normal size they are wet metal, wood and stone, part of the
  still picture the operator approved; only at 2x do single steps show, on the alley pole's left edge and the lid's back
  edge. Stills only: whether such an edge shimmers in motion was not looked at.
- [ ] The one that is real, and tiny: beside the corner's far orange lamps stand dashes of 1 to 4 pixels in fixed
      places, and the upper one's core has stepped edges ([side defect](../SideDefects.md), with the place in the code).
      It goes along when the water's text is next opened.
- [ ] In a turn the corner's far pavement breaks into dark dashes, and two orange glows hang above it that the finished
      view does not have (1920x1080, some (440 to 640, 360 to 440), at the end of the turn to the right). Seen 24 Dec in
      the state before 6e as well; expected: the small picture's own light for far lamps, one sample a record. The lead
      wants nothing more spent on it (24 Dec).
- Settled, not open: in the alley the rain's own crowns are flat and faint beside the render of 22 Dec. They stay (lead,
  23 Dec; a brighter rim and more heavy drops were tried). Only the operator reopens it.
- [ ] **The finished street kept on the disk, so that a start does not march it again** (lead, 27 Dec, from the
      operator's question what can make this mode lighter; [the figures](../Performance.md#upscalers-that-do-not-save)).
      A start marches for some 97 s and takes about 35 % of the operator's card at 4K for it, against 26 % finished.
  - What is kept: `street`, `skin`, `reach_a`, `reach_b` and `mirror`, 282 MB at 4K, 125 at 1440p, 71 at 1080p before
    packing. How far they pack is not measured. The rest is made at once or not needed any more.
  - What it hangs on is `street_values`' key: street, size in pixels, eye and aim, wetness, grass, quality; with the
    version of the street's texts added. Lamps, colours, rain and music are laid on later and change nothing in it. It
    does not hang on the card's maker: the same sums, apart from rounding.
  - **Worked out on each PC and not shipped:** it is exact only for one size and one view. Two streets at the three
    usual sizes are 956 MB before packing, beside an installer of 185, and any other card size or view would march all
    the same.
  - **Nothing may get worse than today** (operator, 27 Dec). It is built on a branch and comes in only if every line
    below holds, measured beside today's code; else it stays out.
    1. *The next angle after a load must not be dark.* A turn takes its light from the copy (`past`), and the marching
       makes that copy. A street from the disk has none, so the first turn after it would start dark, which the operator
       has complained about before. So the copy is made from the loaded street first, and the row in `progress` that
       says how far everything is gets written with it.
    2. *The start waits for nothing.* The street is marched as today while the file is read, unpacked and sent to the
       card beside it. Only a whole one takes over, faded in. If the view changed meanwhile, or the marching was done
       first, the file is dropped.
    3. *Music goes on: no long frame.* The core reads nothing back in the product (D16, point 8), and the tools' way
       takes every image in one frame, 282 MB at 4K. So it goes out in bands over some seconds, and comes in by the job
       service. Both are new work in the core. For a moment it needs the street's memory twice; where the card has not
       got it, nothing is loaded.
    4. *Fullscreen and card are two sizes, so two files.* The change fades out, swaps the size once and fades in
       (`set_expanded_display`). It goes as today, from the copy, and then takes the file of that size, if there is one.
    5. *Dragging an edge, turning the view or moving a slider* writes and reads nothing. A view is read once it stands
       still, and written only when its last round is done.
    6. *A file for each angle would wear the disk:* 282 MB each at 4K. Only a saved view is written, no Studio preview;
       none is written twice; the oldest go at a fixed limit.
    7. *Several displays:* each has a street of its own, often of another size. Two of one size, or saver and Dashboard
       at once, may finish the same file together: each writes under a name of its own and renames it when whole.
    8. *The wrong street is worse than a slow one.* The whole key stands in the file and is compared, with the texts'
       own and a checksum; never the view's 20-bit number, which two views can share.
    9. *A full disk, a slow one, no right to write, the saver ended in the middle:* street as today, no message, no
       later exit.
    10. *Tools and tests never read it unasked.* Otherwise a lab that times a start would time a file, and an old
        picture would pass for the new code's.
  - Proof: a start from the file is the same picture to the bit as the finished one it was written from; the longest
    frame while it is written, read and taken over beside today's; a turn straight after a load beside today's; card to
    fullscreen and back with music, both streets; two displays of different sizes; Windows and Linux.
- [ ] **What a new size costs today comes first** (lead, 27 Dec). A drag takes 23 to 31 ms a frame ([side
      defect](../SideDefects.md)). Suspect, read in the code and not measured: `ModeStorage` empties every image of a
      new size by an upload of zeros, some 341 MB at 4K, though the first record fills them anyway. Fullscreen and card
      pay it once at each swap. Measured first. If it is the zeros, Concrete Rain asks for images that are not emptied,
      each by its name in its own program, and its progress row stays emptied; the core goes on emptying everybody
      else's, because Extruded Bubble fills its images in parts over many steps and would show what lay there before
      (plan audit, 27 Dec).
- [ ] The mode's clocks grow coarse after a day without a restart ([side defect](../SideDefects.md)).
- [ ] Not measured: the frame rate live; the frame's cost with the windows' depth (no pass and no sample more, a little
      arithmetic while a voice is heard); that depth under DLSS or FSR in motion; the frame's cost on an idle card (the
      corner's two passes differed by .25 to .4 ms beside another run); the light over whole songs since the last change
      to the water's text (`motion.py light`).
