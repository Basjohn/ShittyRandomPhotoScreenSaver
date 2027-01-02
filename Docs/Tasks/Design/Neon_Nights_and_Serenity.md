# Neon Nights and Serenity

## Summary

Build two presets for existing modes alongside the other [priority work](../../../Current_Plan.md#parallel-start). Start
Concrete Rain Preset 3 **Neon Nights** first, then Waveform Ribbon **Serenity**. One builder owns a picture at a time,
never a half of it, with a visual auditor of its own. An independent, critical Visual Auditor judges each result with
the lead. Keep unrelated work moving during builds, captures and review. All paths below start at the repository root.

## Index

- [Neon Nights](#neon-nights)
  - [Prove the third street first](#prove-the-third-street-first)
  - [Spend the render budget where it shows](#spend-the-render-budget-where-it-shows)
- [Serenity](#serenity)
- [Studio controls](#studio-controls)
- [Critical visual review](#critical-visual-review)

## Neon Nights

- [ ] Use `references/Concrete Rain Preset 3 Neon Nights Mock.png` (local, SHA-256 starts `833C34C1D6F3`). The older
  alley goal is now `references/Concrete Rain Preset 4 Mock.png` and stays separate. Keep Amber Night and Back Alley
  intact. Start the new street now, independently of the remaining all-angle work or disk cache experiment.
- [ ] Prove [the third street](#prove-the-third-street-first) before tuning the finished look.
- [ ] Match the whole frame first. Place the camera low over a narrow industrial street, with upright walls
  and a deep vanishing point. Frame the distant blue high-rise, two small receding tail-light pairs and
  rain haze between dark wet shutters, drainpipes, kerbs and grates. Separate cold cyan lamps on the left
  from pink windows and neon tubes on the right. Preserve dark intervals between lights.
- [ ] Give the near water almost half the frame. Break long, source-aligned reflections across wet concrete
  and individual puddles. Show fine backlit rain through the depth, thin overlapping impact rings in
  perspective, scattered crowns and still patches. Let music move the water. Keep the street lighting
  steady through quiet passages, beats, pause and resume. Check the low view and moved views.
- [ ] Follow the [street design](Concrete_Rain.md#two-streets-two-plates) and [handover](Concrete_Rain_Handover.md).
  Use the existing Street choice, the marched street text, shared lighting and water passes. Keep static work out of
  steady frames. Prove the look can be rebuilt in Studio and saved as **Neon Nights** in slot 3.

### Prove the third street first

- [ ] **Make a wrong street fail cheaply.** In `rendering/native/concrete_rain_program.py`, `texts()`
  currently sends every non-Corner street through `of_alley` with the alley's cables. An in-memory third
  no-pipe entry reproduced all 27 Alley texts, 16 under new filenames, and passed the existing all-street
  equality comparison. Give each street an explicit source route. Reject unknown streets. Keep shared
  passes shared. In `tests/test_concrete_rain_mode.py` compare each pair of streets per common pack for
  equal source versus equal pack name. Deliberately route Neon to Alley once to prove the check catches it.
  Also check a distinct landmark in direct, reflected and moving views. File counts alone cannot prove this.
- [ ] **Check the real route.** Include the Street choice label and applicable Studio controls. Check window figures and
  camera framing for the new street. The figure test lists only two texts. The cold-compile lab
  (`tools/labs/concrete_rain/native_lab.py`) has two place choices, fixed focal lengths and synthetic lighting. Extend
  its street selection before timing Neon. For the picture use the saved preset through `motion.py` and confirm the
  resolved street and lens. Follow the [bake and capture steps](Concrete_Rain_Handover.md#the-lab).
- [ ] **Block out the road before dressing it.** Establish the low eye, both kerbs, water mask, large light
  sources and their dark gaps together. Test the goal crop, a tall card and a short turn. Back Alley has
  continuous deep water without a kerb. In `concrete_water.py`, `STANDING` also changes wave shape, lamp
  streaks and the `gentle` limit near its doorway. The corner has grate-specific coordinates. Check both
  branches for inherited landmarks. Define the new shore, paved areas, puddle depths, kick lanes and snare
  rows together. Land crowns on dark water, clear of pavements, vehicles and saturated reflections.
- [ ] **Budget the light before adding lights.** Map the existing eight lamp slots to visible sources and
  fills. Check shader order against `Street.lamps`, spark eligibility and the index exclusions in the shaft
  and splash loops. Give every authored source its [Studio controls](#studio-controls). Test each against
  black and saturated settings. Keep every channel of the reference colour in `marched` positive because
  `lamp_colour` divides by it. Preserve the four packed W values in `u_lamp_light`. Check that cyan and
  magenta stay distinct in spray, glass and puddles without whitening the whole street or pulsing its base.
- [ ] **Keep the street still.** Start with stationary distant cars and paired tail lights. Prove their
  occlusion and reflected positions before adding detail. Omit the pipe passes through `pours=False`
  where absent. Separate changes that rebuild the kept images from live light and ripple controls.
  Check `street_values` and `KeptStreet` during slider drags. A live multiplier must leave a settled view
  settled. A changed baked input must invalidate the right view. Switch Corner → Neon → Alley → Neon
  during refinement and after settling. Inspect the first frame and exposed edges for stale light or geometry.

- [ ] <a id="a-modest-turn"></a>**The street holds in a modest turn to each side** (operator, 1 Jan: avoid what the
  earlier presets ran into). The camera offers 12° left and right, 4° up and down, and a little nearer, farther and
  aside (`core/settings/concrete_rain_camera.py`). At every end of that range, with the widest lens, in the card, a wide
  and a tall view:
  - *The place goes on.* The near walls, pavements, kerbs and the sky that only a turn shows are built and dressed like
    the rest: no bare wall, no open edge, no ground that stops, nothing made for the home view alone. Neon Lake's land
    and water ended where an orbit looked past them.
  - *Every light stays with its source,* and so do its haze and its column in the water. In Neon Lake's Crescent Gap the
    rays left the Moon as soon as the view turned.
  - *The moving view is clean.* No steps on thin things (the alley's cables), no comb along a lit wall's edge, no glow
    or dashes in the strip a post uncovers (both seen at the corner), no dark or grainy next angle.
  - *Proof:* film a slow turn from end to end through home and look at neighbouring frames at 3x, then at both ends at
    rest. A finished still hides these faults, and so does the home view.

- [ ] <a id="ripples"></a>**A ripple is a slope of the water and never a drawn line** (operator, 2 Jan: the worst part
  of the near water in the first composition). Each ring is one clean round curve in the road's perspective that turns
  fully at both sides, without corners, flat fronts or cuts by another wave. It shows only where its slope turns a light
  to the eye, in that light's colour, with a dark trough beside each crest. Hairlines, closer towards the middle, the
  outermost faint. So at every age from the hit to the last trace, for large and small ones, in motion and in a turned
  view. When a ring begins and how the music moves it stay as they are.

- [ ] <a id="shared-water"></a>**The floor is built on the accepted water** (operator, 2 Jan: why is the builder not
  "using any of the proven methods for other presets with things like water?"). `concrete_water.py` sums every wave's
  slope and lights it once; the corner's thin film and the alley's deep water (`STANDING`) are both tried untouched
  first, beside the mock. Own terms only where neither reaches it: columns as wide as their window with its bars, the
  kerb's beads. No second water. The same goes for walls, glass, lamps and rain: the other two places' way first. A
  floor of its own was tried and refused on 2 Jan (rings like wire, beads like confetti).

- [ ] <a id="done-before"></a>**Nothing solved for Preset 1 and 2 is solved a second time** (operator, 2 Jan: "make sure
  we are not ignoring hard work done in other areas of Preset 1 and 2 either. We've done this work before"). Read from
  the builders' texts that day; a row goes when its part is accepted. The rulings behind them are in [Concrete
  Rain](Concrete_Rain.md).

  | Part | What stands there already | Neon on 2 Jan |
  |---|---|---|
  | Water | `concrete_water`: every slope summed, lit once | Had its own; back on the alley's |
  | Kerb | Corner (`mapGround`, `stuffAt`, `wetHere`): stones with own height and tilt, chips, worn edge that shines in places, dark face, film on top; `spill` over it. The operator: handled "quite well" | A bare, even copy and a line of beads laid on it |
  | Pavement | Corner: each slab its tilt, cracks, joints with a wet lip, puddled film | Almost flat, no lip, no cracks |
  | Hits and splashes | `concrete_splash`: clear water that bends the street behind it, soft, no two alike ("our hard achieved splashes were/are good"; the mocks' crisp crown is not copied) | Replaced by threads of light: out again |
  | Colour of a hit | Corner: that of the lamps beside it. Alley: grey, by a rule of its own behind `STANDING` | Took the alley's grey; wants the corner's |
  | Where drops burst | Alley's `perch`: lids, feet of walls and posts | None; the pavements, boxes and sills want it |
  | Falling rain | `veil`, `shafts`, the streaks of `concrete_rain`: short drops at several depths, in gusts, denser with loudness, lit near a lamp (operator: "far superior in Preset 1 and 2") | In use for three rounds, but grey and even under this street's lamps; then rewritten instead of finding out why, without the gusts: long scratches, a curtain when loud. Theirs again, and the reason found |
  | Lit rain in the water | Alley's `litRain`: a shaft under each lamp, lit windows, a post's wet edge, all seen in the water | Empty. These are the mock's faint upright lines in the dark |
  | Thin wet lines | Alley's `softAt`: they climb without steps | 0 everywhere |
  | Drops on steel | Corner's `beads`, alley's `beads_`, `drops_`, `beadsAlong` | Its own `wetted`; compare |
  | How light falls on things | Corner: matter times relief times light (`rake`), two unseen fills, nothing that asks the eye | Soft blobs that ask the eye: [out](#light-is-traced) |
  | Wet walls | Corner's `stonework`, `spalls`, `pits`, soaked runs; alley's bricks | Its own render, accepted near by; compare the right-hand house |
  | Lit window | `concrete_window`: beat, figure, glow on wall and water, never white | In use at the lower right window |
  | Lamps and sparks, long waves, moving view, VRS on dry edges | Shared passes with their rulings | In use; waves come back with the water |

- [ ] <a id="one-code"></a>**Before the merge Neon is a place with values, as the alley is** ([the
  rule](README.md#how-a-primitives-gains-reach-the-other-presets)). The alley changes no shared pass. On 2 Jan Neon
  rewrote some 50 pieces of shared text (`TONES`, `FLOOR`, `LANDMARKS`). Each one left at the end becomes a named value
  that every street sets, or something the place itself answers (as `perch`, `litRain`), or it goes. The corner's own
  landmarks leave the shared text the same way. Preset 1 and 2 keep their pictures to the pixel. A test then holds every
  street's shared text to be the same but for its place, lamps and values.

- [ ] <a id="trails-off"></a>**A light in the water trails off, it is never cut** (operator, 2 Jan, of the columns'
  straight edges, worst on the right; "I'm wondering if the mock has this as a mistake as well given how lights trail
  off in water in the other presets"). Brightest along its middle, each column frays to both sides and at both ends into
  dashes, then beads. The mock's one straight edge, at the upper window's column, is not copied. Only the kerb's dark
  face breaks a column. Checked across each large column beside Preset 1's lamp and Preset 2's door.

- [ ] <a id="above-the-floor"></a>**Everything above the floor is a bar below the mock** (operator, 2 Jan, of the joined
  picture: "The wall textures, the metal pipe textures, lighting and dripping, the lamp dripping, the distant buildings
  of ours are low quality in comparison, our cars are weak and a bit too close, our sky is awful and generally the
  quality is a bar below on almost everything"). Beside each other at 2x:
  `.artifacts/evidence/visualizers/concrete_rain/20270102_beside_mock_loud/`.
  **The mock shows heavy rain.** It is compared with a loud passage only; rest and ordinary music are judged by what
  Preset 1 and 2 do in them (operator, the same day: "we have idle, slow and heavy rainfall like preset 1 and 2 already
  establish").
  **Floor and rain are the good part** ("the floor/rain is the only good one and that's because it came from preset 2").
  They stay as they are but for the floor's own boxes here, and they show the way: what Preset 1 and 2 already do well
  comes first.

  | Part | The mock | Ours on 2 Jan |
  |---|---|---|
  | Walls | Old render: pits, chips, cracks and stains that run down. Light from the side catches each one; single drops hang and run | Upright smears and even speckle. Flat pink and blue washes with no surface in them; the right pillar is noise |
  | Pipes | Round dark steel: one thin sharp highlight on the lit side, a fainter one on the other, flanged brackets with depth, a real bend, drops along it | A black strip with one painted line; brackets are two hairlines, the bend has corners |
  | Lamp ("also poor geometrically, light wise and texture wise") | Thick enamel shade, dark outside, bright inside, a bulb in it, arm and neck readable. Its light falls down in a cone, over the wall and into the rain. Water falls off its rim in lit strings | A flat pale disc with a white oval; the arm is lost, the light is an even haze, nothing drips |
  | Tube | In a fitting with an end cap. Drops hang along it; it lights the wall close by and that fades soon | A flat pink stick in a blotchy pink field |
  | Boxes, cables | Steel edges, rust, cables below | Blurred slabs |
  | Windows | Deep frames, six panes, runs of water, a room behind | Four blurred panes, flat colour |
  | Shutter | Round slats, each with a lit upper edge that breaks into drops, strong near the light | Loose dashes on black |
  | Far buildings | A tower with a body: floors, windows in groups, glow at its crown, a thin mast, its foot in haze. A second one behind, roofs, trees and masts on both sides | Windows in the air, a crooked crown, a sign in large pixels; the second is a red block |
  | Sky | Nearly black blue above, lit haze low in the street, violet to the right | One grey blue |
  | Cars | Small and far. Rounded roof, rear window, boot, mirrors, number plate, tyres, shaped lights, spray and light under them | Boxes one can see through, too near |

  **Of the first stage** (operator, the same day): "That neon light/sign geometry is bad but the light is decent. Our
  wall texture looks rotten compared to the mock instead of wet and aged, the metal sheet pan also looks rotten and
  burnt instead of just tarnished. Distant geometry and cars are still very poor. Our light bulb lamp is still pretty
  bad geometry and our left pair of poles have bad textures/lighting on them." The rain "looks milky". "Overall it is a
  big improvement but it must not be let to deliver a below par result." So: render is firm, grey and wet, with pits,
  cracks and runs, never mouldy; metal is whole and tarnished, never burnt. The rain is Preset 2's with its values
  (short strokes, none before the lens), and only its colour is this street's: the lamps'.

  **Of the second stage** (operator, the same day, of both halves): "the right metal shutter is still awful, bent and
  burnt, the neon light above it has bad geometry, distance geometry improved but still below par, left metal pipes
  angled slightly wrong, lamp light still has incorrect geometry and light shape as well as no dripping but that might
  be a motion thing. Floor is generally good but one of those mocks had worse reflections than the other." What the lead
  finds in it, mock beside both halves
  (`.artifacts/evidence/visualizers/concrete_rain/street/20270102_neon_lead_judgement/`):
  - *Shutter:* the mock has more, narrower, flatter laths, dead straight, with torn short glints of full pink. Ours are
    fat and round, under one clean pale pillar of light.
  - *Tube:* a lit core inside a housing with two rims, and a large drum at its end. Ours is a bare stick.
  - *Left pipes:* the mock's clamps run level, so the two pipes stand side by side across the view, not one behind the
    other along the wall. Its bend is shorter, with a round shoulder.
  - *Lamp:* its dome stays black and the light leaves only downwards, wider than the shade and soon gone. Ours spills
    over the dome, and the lit rain below is one even cylinder that hides the drops at the rim: they are drawn, and
    nobody sees them.
  - *Floor:* reflections are straight columns of hard level glints, with cores nearly white. Ours snake and are soft
    inside.
  - *All upright things:* ours share one even, matte, bumpy surface; the mock's are black and wet, with runs, strings of
    beads and glints.

  <a id="light-is-traced"></a>**Of the third stage** (operator, that day: "The entire right wall of the neon night is
  still terrible quality, the windows, the neon light, the wall texture and the METAL SHUTTERS. Like I said, it will
  keep giving the same failures"). The lead's pictures, mock on the left, lie in `third/` of the folder named above.
  **The cause is the method.**
  All three streets paint some light onto things (`s.glow`), Preset 2 nearly all of it. But Preset 1 paints matter
  *times relief times light*, so every pit has a lit and a dark side; neither preset lets painted light depend on where
  the eye is; and both keep two of the eight lamps as unseen fills. Neon painted soft blobs by hand, mirrored by
  formulas that ask the eye, on walls no lamp of its own reached: soft, wrong in a new way each time, and false as soon
  as the view turns. (The page first said that the other two leave all light to the tracer. They do not: [code audit of
  2 January](#order-after-the-method-audit).) So:

  1. **The right wall is lit by the tracer alone,** which learns two shapes of light beside the ball, a tube and a lit
     pane. That is new work and no proven way; it earns its place by the picture and the cost. Its first stage did by
     the picture: plain grey render under the tube measures like the mock. If a later stage cannot, Preset 1's way
     takes its place: `s.colour * rake`, without the eye. Preset 1 and 2 keep their pictures, to the pixel.
  2. **On that wall nothing shines by itself** but what is a light. Where the mock has light that no lamp there
     explains, an unseen lamp of a real size is put there.
  3. **Form first, then light, then matter, then water,** each judged by the lead before the next begins. A fault is
     found in the stage that makes it and is never covered by the next.
    4. The right wall comes alone and first. What it teaches goes to the left side, the lamp and the far end.

  <a id="right-wall-stages"></a>**Where the right wall stands** (`worktree-agent-a6bbb16f371a1202a`, `2f3b20759`; lead's
  verdict of 2 January; pictures and the builder's page:
  `.artifacts/evidence/visualizers/concrete_rain/street/20270102_right_wall_g1b/`):

  - *Light:* taken as the ground for what follows. Dark, lit wall, panes and the shutter's upright band measure near the
    mock; the band stands by a long leaning tube that nobody sees.
  - *Form, next, before any matter:*
    - the two pipes nearly vanish. The mock's have the strongest edges of the whole wall: both rims 110 to 160 of 255 on
      a body of 10 to 40, ours 35 to 70 and only one of them;
    - the tube's end is a black ball wider than its tray. The mock's is a small cap with edges, no wider than the tray,
      with a lit lip; its tube fills the tray; the lit wall reaches the lintel's edge and ends there, sharp;
    - laths: the mock's are finer and closer with black between them; ours lie 28 pixels apart in the crop and the
      shadow between them is grey. The blue strips at the lower left go;
    - the windows' reveal is as bright as the glass; the lower pane lacks the hot tubes behind it;
    - while the view turns the shutter runs together to an even pink (up to 53 of 255 wrong). A lath's gap and glint are
      worked out by numbers in `carry`, as Back Alley's cables are.
  - *The first compile* takes 15 s where the alley takes 7.5 s: explained and brought near the alley's before matter
    makes it longer. A marched record costs 1.81 ms, 1.6 is wanted.
  - *Matter,* then *water,* each on the lead's word: Preset 1's `spalls`, `grit`, `rake`, `soaked` as they stand, its
    `seams` Neon's own; drops by the alley's `beads_` and `drops_`.

  <a id="after-the-wet-wall"></a>**The operator's word of 2 January, after the matter** ("shaped up very nicely"):

  - The right wall becomes as wet and as good as the left. **From then on the mock is no longer the measure:** Neon is
    its own quality bar, held to its own best parts.
  - **Wet is not black** (14:55: past the poles the wall "becomes very bad", and a black wall beside a light "ends up
    looking burned/charred", a mistake made again and again). Wetting took half of the plaster's light and gave none
    back: between the poles and the low window its median went from 36, 38, 61 to 20, 17, 31, where the left wall has
    40, 33, 48. Water darkens a wall and pays it back as mirrored light: the windows and the tube spill along the wall
    beside them in soft areas with lanes in them, and seen so flatly the film mirrors the far lamps, the left wall's
    cold light and the sky, drawn out downwards. A wall within reach of a light is never black, over its whole length.
  - The lamp drips 30 % less busily: fewer drops and strings at a time, not fainter ones. It gets a Studio slider of its
    own (Rain), and today's amount less 30 % is where it starts.
  - The gaps of the distant city between the two main buildings are filled with geometry of its own, lower and farther,
    in the same mist.
  - **No time goes into speed before the look is accepted** (14:50): cost and compile are measured and brought down
    afterwards, as a stage of their own.
  - **The neon tube** hung skew on purpose (5 cm over its length): it hangs straight. It "lacks atmosphere a bit in
    terms of being affected by the weather": the rain in its light, the wet air round it, drops along its underside.
  - The sky is looked at with the view turned up a little: is its cloud cover good there, are stars needed, is anything
    empty or cut off? What is found wanting is built.
  - **The top of the far roof on the right "looks odd and out of place"** (14:50, after first "a weird gap … and sort of
    a charred roof"; the gap itself "is fine"; `street/20270102_right_wall_matter/roof_gap_4x.png`). All of it is in
    `farRoofs`, which stands on the right wall's line:
    - *What stands up there:* a tank, a hut, a rail and masts on a house of 8.75, whose bare end wall has the sky's own
      colour behind a low house of 7.45. They read as lumps. The roof line becomes that of plain buildings of this
      street: an end wall that is a wall, one thing on the roof that is known at a glance, or nothing.
    - *The charred roof:* the far eaves are plain boxes whose red light is broken into blotches. They become a gutter
      and a lip like the near one's, lit in one thin line that fades with the distance.
    - *The near eave's far end* crumbles in its last half metre before it stops in the air: it ends whole, at a wall.

  <a id="order-after-the-method-audit"></a>**What is put right, in this order** (audit of Neon's code against Preset 1
  and 2, 2 January: `.artifacts/evidence/audits/code/20270102_neon_method/`, with every line named). What mirrors or
  shows the rest comes after it:

  1. *Right wall* (running). Then its drops by the alley's `beads_` and `drops_`, its edges by `edgesAt` and `softAt`:
     four ways of its own to draw one water go, but for the strings.
  2. *The base, without look work:* paler colours for the lamps (a Studio colour multiplied a channel by 13); tail
     lights become far lights, and their two lamps unseen fills; `lapLight` and `kerbShine` weigh lamps by place and
     direction, not by their present light (dimming one window brightened the slabs); the large panes get the window's
     cap. Then Preset 1 and 2 are compared to the pixel and the cost measured: not done since the floor was joined.
  3. *Left side with the lamp:* pipes and arm as Preset 2's post (`concrete_alley.py`: an edge's thread, pits, wear, all
     from the relief), nothing that asks the eye. The red test of the view in motion turns green here.
    4. *Far end with the air:* torn, drifting mist and spray as in the other two, a darker ground. Neon's is still and
     even. With it the city's gaps, the gap and the charred roof on the right, the sky looked up at and the
     lamp's drip ([the operator's word](#after-the-wet-wall)): next after the right wall.

  5. *Floor:* level breaks in the columns (`GAPS` eats one side of them), the chop never calmed below half (`CALM` made
     them smooth), a limit on the long waves as both others have; kerb and slab from the corner's own functions.
  6. *Falling rain.* It is milky because the picture behind it is: two lamps over the vanishing point light the whole
     middle (`CATCHES`), and the threads show a bright, even haze.
  7. Kerb beads and drips in a pass of their own, and `STANDING` in the shared texts as named values.

  Each part takes the other two presets' way first ([the list](#done-before)) and is then brought to the mock. A part is
  done when its 3x crop stands beside the mock's without an excuse, in all three rainfalls and both modest turns.

### Spend the render budget where it shows

- [ ] Retain the [split compile and coarse later hops](Concrete_Rain_Handover.md#2-the-first-compile).
  Count actual storage images and bindings before adding a target. The existing renderer already reached
  the storage image limit. Keep rare effects out of the full-screen water fragment. Measure even small
  shader edits with real strikes. Do not reduce marching bands or ray counts on a still-frame result.
- [ ] Time cold compilation, first useful picture, refinement, settled playback and camera motion separately
  against both existing streets. Use [cost.py and motion.py](Concrete_Rain_Handover.md#the-lab) with the
  same idle, ordinary and loud passages. Feed all 90 recording ticks per second even when capturing at 60.
  Test VRS on and off at normal size at 1080p and 1440p as well as 4K. Inspect grilles, shutters and thin
  neon edges for steps and shimmer. Follow a newly exposed lamp or post for ten adjacent frames and check
  differences. Keep the [dry-edge correction and horizontal VRS](Concrete_Rain.md#budget). Compare full
  rate and supported upscalers. See [prior traps](Concrete_Rain_Handover.md#traps) before repeating a trial.

## Serenity

- [ ] Take this as the second visual assignment. Start when the heavy visual work slot is free, including
  while Neon Nights is under independent review. Second is the work order. Preserve Silk Bands and all
  other Waveform Ribbon presets. Use the next free preset slot at landing.
- [ ] Use `references/Waveform Ribbon Serenity Mock.png` (local, SHA-256 starts `CA382809CD79`).
  Start in the existing [Waveform Ribbon](../../Reference/Waveform_Ribbon.md) Studio. Try the light
  background, ribbon materials, Soft Mirror, Surface Brightness, Reflectivity, Wetness, Reflection Spread
  and Bloom before proposing any missing capability.
- [ ] Carry several translucent sheets from edge to edge across open pearl light. Keep a saturated cobalt
  strand legible among ice blue, white and lilac filaments. Vary crest height and phase. Keep the overlaps
  translucent and flowing. A fine luminous horizon separates the waves from a pale glossy floor. Mirror the
  actual moving curves, softer and quieter with distance. Look for lost whites, hard vertical streaks,
  clipping, crushed colour or a doubled image. Preserve the existing [motion and floor behaviour](../Waveform.md).

## Studio controls

- [ ] Inventory existing controls before authoring. Every new visual control belongs in its mode's Studio.
  Follow the [one-control rule](README.md#how-a-primitives-gains-reach-the-other-presets) and read
  [Settings architecture](../../Architecture/Settings_Architecture.md) before changing any keys.
  No preset-name branches, hidden tuning constants for artistic choices or new work for unrelated modes.
  Quality limits remain with 3D Quality. Use Vulkan and the native core for any new drawing.
- [ ] Account for **every light source**, including street lamps, window light, neon strips, vehicle lights,
  distant lights and any new ribbon or floor illumination. Expose colour and strength for each independently
  authored source. Keep its spill, haze and reflection consistent when it changes. Check each source in
  isolation and with the others. Keep the previous presets' values and appearance.
  For Neon Nights that is: the lamp on its post, the two far lamps, the cold window, the warm windows, the tube, the
  sign, the tower's windows, crown and mast, the cars' lights, the haze and the rain's own colour (operator, 2 Jan:
  "make sure it doesn't skimp on the studio additions"). It is a stage of its own with an audit of its own, after the
  two halves are joined. A light without its row in the Studio is not finished. Each builder hands over the list of
  lights and values it made.
- [ ] For Neon Nights, make vocal waves just a little easier to see. Start with Studio's **Rain → Voice Bends**
  (`concrete_rain_voice_ripples`). Tune the sideways sway of lamp reflections on syllables. Preserve dark gaps,
  rain, drops, impact rings, splashes and the modest kick, snare and beat lighting. Keep Amber Night and
  Back Alley unchanged. If the sway is masked, check reflection placement and the local `gentle` limit first.
  Keep new ripple strengths adjustable in Studio. Skip a separate depth slider if it complicates Studio or
  duplicates Voice Bends. The puddle geometry above does not require a depth slider.
- [ ] Compare matched hidden clips with Voice Bends at zero, the starting value and a small increase.
  Check exposed vocals and vocals in a loud mix, then drums alone and idle for unintended changes.
  Verify the saved setting survives reopening. Keep the existing audio response and timing.

## Critical visual review

- [ ] **At the end of every stage, not only of the whole** (operator, 2 Jan): once the builder is confident, a fresh
  critical Visual Auditor judges the picture cold. The builder has one extra agent for this and calls it itself, one at
  a time, two rounds for a stage at most; its brief says nothing of what the builder thinks of the picture. The lead
  then looks at the picture and at every finding. The builder compares with the goal at 3x after every step by itself.
- [ ] <a id="named-faults"></a>**The named faults of Neon Nights are judged first, one by one** (operator, 2 Jan: "be
  EXTREMELY critical when it comes to texture/geometry/rain quality, these are where it fails the most ... Most of what
  I said is wrong now will still be wrong next time it shows you, this is a pattern I have experienced before with P1
  and P2"). For each, the mock's crop, the last refused one and the new one stand side by side at 3x in loud rain, and
  the auditor answers one question: **would the person who named it still say it?** "Better" is no answer, doubt means
  yes, and one yes sends the stage back. Shape is judged in plain grey before any surface is looked at.

  | Named | Still true? |
  |---|---|
  | The rain is milky; blacks are grey in loud rain; streaks hang before the lens | |
  | Splashes and streaks differ from Preset 2's for no reason the mock gives | |
  | Walls look rotten, not wet and aged | |
  | Metal (shutters, sheets, boxes) looks burnt, not tarnished | |
  | The lamp's shape: post, arm, elbow, brace, collar, shade, bulb | |
  | The left pair of poles: surface and light | |
  | The tube and the sign: shape | |
  | Distant buildings: shape, windows, crown, mast | |
  | Cars: shape, black body, light | |
  | Sky: one flat tone | |
- [ ] Give a fresh Visual Auditor the named goal, the best previous attempt and matched hidden captures.
  Judge the whole composition first, then compare at 3x by region. Score material, light placement, depth,
  detail, movement and resemblance separately. Identify specific misses and the next correction. Recheck
  each correction against the best complete frame. A good still alone cannot pass.
- [ ] Replay the same local recording through idle, quiet, loud, pause and resume, in the card and fullscreen.
  Include a tall pane, a thin strip and a wide view. Use offscreen capture and memory audio. Check motion
  for brightness jumps, drift and flicker without exposing the operator. Follow the
  [proof guide](../../Guides/Visualizer_Proofs.md) for matched 4K costs, frame times, memory, queue depth,
  stale frames and recovery after switches. Compare older presets and a different mode before and after.
- [ ] **Accepted at parity with the mock or better, and not before** (operator, 2 Jan: so every other Concrete Rain
  preset turned out well, after many refusals of work and of shortcuts). An auditor's pass is advice. The lead judges
  the picture beside the mock before any merge, and sends it back as often as it takes.
- [ ] The lead checks the auditor's findings, evidence and Studio round trip. Keep an unaccepted candidate
  marked [~] with a concrete correction or test. Land each verified preset separately and retire its live
  boxes. Keep the local targets and evidence. Neither preset gates unrelated checkpoints.
