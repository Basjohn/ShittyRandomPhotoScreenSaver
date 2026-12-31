# Concrete Rain, handover for its next builder

## Summary

How music, lamps and water are wired, what a turning view and a build cost and why, the lab's commands, the traps and
what is open. What the mode must be, its budget and its boxes are in [the construction plan](Concrete_Rain.md); its
owners in [Visualizer Reference](../../Reference/Visualizer_Reference.md), section 16F. "Read in the code" and
"expected" below mean: not measured.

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

- **Approved, and not to be touched by cost work:** the finished still picture of both streets
  (`references/Concrete Rain Approved`, `READ ME.txt` first), the splashes as a whole, the lamps' steady light, the
  drizzle at rest, the crossing's wear, both windows.
- The operator's live test of 23 Dec ("Waves and splashes are very good") brought six corrections; all are built and the
  operator has not seen them.
- Every change of `STREET_GLSL` (`concrete_street.py`) or the alley's text makes each driver compile most of the mode's
  packs again (5 to 11 s to the first picture): put changes to them into one merge.

## How it is wired

One frame goes this way: the runtime hears, the values weigh it by the Settings, the record carries it, the shaders draw
it.

- **Hearing**, `widgets/spotify_visualizer/concrete_rain_frame_runtime.py`, `ConcreteRainFrameRuntime.advance`: called
  at every engine tick, 90 a second. Every number stands at the top of the file with its reason (a hit's strength and
  the voice's drive, which Neon Lake reads as well, in `heard_music.py`). Everything is on fixed scales. It gives a
  snapshot:
  - `past`: 64 samples, 36 ms apart, each how high the bass and the beat stood, how far the voice bent, and the stir;
    `past_age` is the age of the newest. This is the whole of what the road shows. `waves` says how strong the hit was
    that each sample is of (`WAVE_STAYS`), which makes its front wide or narrow.
  - `strikes`: up to 32 hits as x, z, size (a snare's below 0), age. `hit_strength` weighs a hit by the jump in its own
    band, `HIT_PASSAGE` by how loud its passage is; where it lands comes from the street's lanes and rows.
  - `flares`: a spark for each of 8 lamps from six bands between 4 and 20 kHz, at most three a second (`FLARE_RISES`,
    `FLARE_RESTS`, `FLARE_JOINS`).
  - `window`: how far the drums turn the lit windows up (`_light`, `window_hit`), 0 to nearly 1 (`WINDOW_BOTH`,
    `WINDOW_BASS`; without a drum a voice carries them a little, `window_voice`, from the middle of the last .12 s).
  - `heard`, `loud` (`rain_level`), `stir`, `voice`, `runoff`, `surge`, `glitter`, and three clocks: `time` is real,
    `weather` and `fall` run slower while nothing plays (`WEATHER_RESTS`, `FALL_RESTS`) and are summed here, so none
    jumps when its pace changes.
- **Weighing**, `rendering/native/concrete_rain_values.py`, `water_values`: each member of the record from the snapshot
  and the Settings. The members are declared once, in `core/visualizer_engine/concrete_rain_native_schema.py`: `u_heard`
  (`past` times Beat Waves, Voice Bends and Stir, `waves` fourth), `u_waves` (lines a front may take, `WAVE_LINES`),
  `u_water` (weather clock, rain, stir at rest, haze), `u_clock` (real clock, drops' clock, `past_age`, how hard it
  rains), `u_pour` (pipe, steam, glitter), `u_flare` (sparks), `u_windows` (`window_light`: what the beat and Window
  Brightness above 100% add to the street's own lit window, `Street.window`; what the beat adds to every other one; how
  much less than its own the first gives below 100%, which also dims its lamp, `Street.window_lamp`). `u_lamp_light[n]`
  is lamp n's colour times `Lamp.gives`, a constant: **nothing heard may reach it**. Its spare fourth numbers carry the
  kick's and snare's size settings and `heard` (`PLAYS` in the shaders).
  - The windows: the kept street marks them by a number below 0 where the ground has its film (`gPane`); the water's
    text with `concrete_window.py` does the rest. `windowShare` says how much of a place is glass, `sung` dims it or
    adds the beat's light to it and stops at `PANE_MOST`, before the tone curve turns it white, `windowGlow` is the
    light in the wet air round it, and the column takes more than the glass can show (`COLUMN`, `COLUMN_GLOW`,
    `THROWS`). In the picture under the road a far place counts as far off as the window, or the column ends in a hard
    line.
- **Streets**, `core/settings/concrete_rain_streets.py`: all that differs between them outside their drawing. Constants
  of their drawing stand at the top of `CORNER_GLSL` in `concrete_street.py` and in `concrete_alley.py`. `STANDING` (0
  corner, 1 alley) is the one the water's text asks most: the alley's ground is one deep water without a kerb.
- **Water**, `rendering/gl_programs/concrete_water.py`, one full pass over the kept images:
  - `heardAge(p)` says how long ago the music was heard that this place shows, `heardSlope(p)` turns the samples there
    into the water's slope. A front starts 14 m away, is at 4 m after 1.3 s and at the feet after 2. `SLANT` makes its
    way uneven, so columns snake and do not break into bars.
  - `heardWave` is that for the corner's open road: every front in a line, a pace and a width of its own (`ownLine`),
    drawn from the moment it was heard, which each place works out for itself. Within 1.5 m of stone it goes over into
    the common way. The alley has only the common one.
  - What a wave may do to a lamp's column is held at both ends: `WAVE_KEEPS` and `WAVE_LIFTS`; `RIDES` ripples a wave's
    sides; `gentle` limits the lean before the alley's door.
  - `shoreAt` ends road water at stone; `heardUp` lets it run up the kerb and leaves it wet. `strikeSlope` draws a hit's
    rings, `standing` the rain's rings on deep water, `wisps` and `steam` the grate's steam.
  - `swims` moves what is past `BENDS` metres a little sideways behind falling water. Whoever draws on a far lamp must
    use it as well, or lands beside it.
- **Over the water**, each a pass of its own (the order is in `concrete_rain_program.program`): sparks
  (`concrete_sparks.py`), leaves (`concrete_leaves.py`), the pipe's thick water and the kerb's foam
  (`concrete_liquid.py`), thrown drops (`concrete_thrown.py`), splashes (`_SPLASHES` in `concrete_rain.py`, shaded by
  `concrete_splash.py`), falling streaks, glow, tone.
- **The kept street**, `core/kept_street.py` and `street_values`: each record asks for one more step until the view has
  all of them, the small pictures of a new view first. The entries that march run only when `street_step` changes, in
  this order (`concrete_rain_program.program`; the texts are in `concrete_street.py` and `concrete_past.py`): `progress`
  decides what this record does (the GPU counts the bands, `due`, so a record never drawn loses nothing); `keep` makes
  the copy at its rounds; `rays` and `rays_mirror` find where the eye's rays through the band end, `stuff` what is there
  for both, `street` and `mirror` its light by two more hops, with one image between them, `hits`, as large as a band
  (`HITS_GLSL`; 18 MB at 4K); `carry_mirror` and `carry` lay a small picture out at full size.

### A moving view

A new view never starts empty (`rendering/gl_programs/concrete_past.py`; the GPU decides who does what,
`progress_text`):

- **A copy** of the finished street (light, skin, both reaches; 1920x1080, the picture under the road 960x540) is made
  at rounds 1, 2, 4 and so on to 96 (`keep_text`), with the eye it was seen by. Its size is its own, so neither a turn
  nor a drag of the card's edge drops it.
- **A new view first gets small pictures**, one a record, six after a change (sixteen after a start). A place the copy
  knows takes its light and needs none of its own; every other place gets one sample a record.
- **`carry_text` and `carry_mirror_text`** lay that out at full size, then the steps go on as ever. The kept light's
  alpha says how many samples a place is worth (`LIVE_GLSL` in `concrete_view.py`), so a round mixes into a carried
  place and never replaces it by one raw sample; only places nobody has seen are smoothed.
- **The alley's cables** are thinner than the small picture's places and stood in steps, so `carry_text` draws them by
  their own numbers (`CABLES` in `concrete_alley.py`, which the street has too): each hangs in an upright plane a
  pixel's ray meets once; the small picture's places on a cable are left out. .2 ms at 4K while the view moves. Guessing
  the edge from the small picture or the copy left steps or pale patches; anything else that thin wants the same way
  (`test_a_turning_view_shows_the_alleys_cables_where_they_hang`).
- **What hangs in the air** before a place is taken out as the copy's eye had it and put in as this eye has it
  (`aired`).

It takes 91 MB on the card. Look at stills of a turn beside the same frames finished (`motion.py film --moves ...
--finished ...`): the light of the whole picture stays at 1.0 even when the road is missing.

## 6e, step by step

### 1. A frame while the street is built or the view moves

At 4K, High, in ms over a standing frame (2.1 corner, 1.9 alley), median / one frame in twenty (24 Dec, 2745 to 2775
MHz): corner turning 2.7 / 3.3 (8.2 / 12.4 before the work), building .7 / 1.2 (4.2 / 6.7); alley turning 2.9 / 3.4
(5.0 / 5.6), building .7 / 1.3 (2.3 / 4.3). These times are accepted and the bar of 1.5 ms over standing is dropped
(lead, 24 Dec). The last rounds come a third later (97 s at 90 a second); after round 16, some 12 s, no grain is seen.

A step: `DETAIL` at High asks for .125 megapixels, 32 rows at 4K (`band_rows`); 68 bands a round, 96 samples the
picture, in up to 128 rounds (`concrete_past.LATE`), a step a drawn record. **A step lasts as long as its single longest
ray from the eye**, so the work made such rays look less often (`concrete_street.py`):

- **The volumes hold the street twice** along z, coarse for the later rays and exact but for the road for the eye's
  (`clearOf`, `ALL_OF_IT`); a ray asks the exact street for the last centimetres only; the road is met by a formula
  (`roadAlong`). `map` asks only for what can be nearest (`gNear`).
- **Sixteen looks a record** (`gMost`). A ray that is not done says where it stands (`left`, `left_mirror`, packed by
  `leftOf`) and goes on in the next round; after seven stops it ends where it was about to meet something, or goes on by
  the volume alone. Where all round a pixel lies in one plane seen flat, it starts just above it (`gOnPlane`).
- **A moving view** asks the copy where a ray should end and the street once whether it does (`gTry`); only a ray that
  finds nothing marches (`SMALL_LOOKS`: 72 looks, 12 under the road).
- **A ray out of looks can end in mid-air** and nothing tells a direction there, so such a place faces up (`normalAt`):
  one place with no number is a black square of some 170 pixels in the bloom for a frame.

At 4K places with all 96 samples: corner 99.5 %, alley 99.0 %, none under 8; under the road 99.1 and 92.5 %.

**Tried and dropped:** 24 looks in a moving view (the fire escape's post and the kerb's edge went; 48 nearly); the slope
of the distance to tell a brushing ray from an arriving one (rays went through walls); starting right on the plane (a
chip's ridge was leapt over); no step past what counts as met (four times as many late places); `street` and `mirror` in
one compute pass (no gain); two looks that guess the third (four times as many wrong distances). **A trade not taken:**
32 looks with the surface named by the copy save .5 / .9 ms of the corner's turn, but the lit wall's edge at the
corner's left turns into a comb in some frames.

**Left, by size, in a turn** (corner; alley, ms): the small picture's rays (.65; .8), laying both out (`carry`, .8; .5),
the water (.5 more than at rest), the light (.17; .24), what is there (.12), the picture under the road (.3; .6).

**A dragged card edge** (264 frames, a new size each): no dark and no grainy frame; the picture's light stays within 1.2
% of the finished one; what the old shape did not show is soft until the hand rests. In one frame a dozen single bright
pixels stand beside the alley's post, with or without the split.

**Faults left in a turn:** in the strip a post has just uncovered at the far pavement, two weak glows on the house and
dashes in its left third (corner, frame 172); the wall's edge above. Which of the march's ways out does it is not
proven.

### 2. The first compile

On a cold cache the first whole picture comes after 5 to 6 s in the corner and 6 to 11 in the alley (22 to 25 and 19 to
21 before the split), the same picture. It compiles in the background and the old picture plays on; a still waits for it
(`native_capture.py`, `CAPTURE_FRAMES`).

- **What made it long** is not any one part: the march .5 s, the direction .5, the light rays .1, the air .1, the
  materials 4; together they grow (12 s with one hop, 20 with the entry round it). So they are entries of their own,
  handing on numbers of 32 bits, and the lot (`gSeed`) goes on where the ray left it.
- **The later hops must say that they are coarse where they ask** (`gCoarse = true` in `trace`, twice), or `street`
  alone takes 12 to 19 s again. After a change of the light's text, time it:
  `native_lab.py --cold street.comp mirror.comp stuff.comp`.
- The longest entry left is `stuff`, the materials. A storage buffer or hops as rounds of the same entries are not
  needed; the first hop out of the loop took 20 s, all hops laid out 27.
- **Limits:** 128 passes, 12 targets, 16 storage images (all 16 used here), 8 storage bindings in one compute entry
  (`street` uses 7), a flat image's side 16384 (`band_rows` holds the rows for it), a deep one's 2048.
- [Shaders that prepare themselves](../../Architecture/Shader_Preparation.md) compile these entries ahead.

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
- **Packs:** `tools/concrete_rain_native_shaders.py --write`, then `--check`. Use `shader_files()` for the current inventory.
  Product captures use the baked packs. The cold-compile lab bakes its own inputs.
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
- The one that is real, and tiny, the orange dashes beside the corner's far lamps, is a [side
  defect](../SideDefects.md#orange-dashes).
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
- [ ] **What a new size costs today comes first** (lead, 27 Dec). In a drag at 1440 x 810 a frame takes 23 to 31 ms
      at Native (95th percentile 74 to 77), 20 to 32 with DLSS and 20 to 28 with FSR; Extruded Bubble takes 3 to 4 at
      Native in the same drag. First suspect: the wet street, which is marched again for each new size
      (`core/kept_street.py`). Second, read in the code and not measured: `ModeStorage` empties every image of a
      new size by an upload of zeros, some 341 MB at 4K, though the first record fills them anyway. Fullscreen and card
      pay it once at each swap. Measured first. If it is the zeros, Concrete Rain asks for images that are not emptied,
      each by its name in its own program, and its progress row stays emptied; the core goes on emptying everybody
      else's, because Extruded Bubble fills its images in parts over many steps and would show what lay there before
      (plan audit, 27 Dec).
- [ ] Not measured: the frame rate live; the frame's cost with the windows' depth (no pass and no sample more, a little
      arithmetic while a voice is heard); that depth under DLSS or FSR in motion; the frame's cost on an idle card (the
      corner's two passes differed by .25 to .4 ms beside another run); the light over whole songs since the last change
      to the water's text (`motion.py light`).
