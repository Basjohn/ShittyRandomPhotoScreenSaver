# N6.8 · Extruded Bubble frost and ice

## Summary

Frost on the shells, the floe ceiling, the drifting lumps, their dust and the preset Ice Passage are built, and the ice
is closed. This page says what binds a correction, how each part is made and what is deferred. Ice belongs to
**Extruded Bubble** only; ordinary Bubble's simulation, shaders, controls and presets stay untouched.

## Index

- [Handover](#handover)
- [What the operator decided about the frost](#what-the-operator-decided-about-the-frost)
- [Shell frost as built](#shell-frost-as-built)
- [The scene as built](#the-scene-as-built)
- [Lumps, not shards](#lumps-not-shards)
- [Ice Passage composition](#ice-passage-composition)
- [What comes next, on top of the checkpoint](#what-comes-next-on-top-of-the-checkpoint)

## Handover

**The ice is closed (operator, 27 Dec 2026):** "let it finish what it's done now, merge it in and correct any real
problems or blatant performance issues, otherwise cap it". Corrections go on; everything else is the one deferred list,
[what comes next](#what-comes-next-on-top-of-the-checkpoint).

Targets: the operator's [ice mock](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png) (local, outside
Git), the [whole-scene target](../../Reference/Extruded_Bubble/Target.md) and the [art
direction](../../Reference/Primitives.md#n68-frost-and-ice-and-n67-dense-procedural-geometry-design-and-operator-wording).
[Visual brief](Mockups.md#frost-and-ice).

What binds a correction:

- **The ice on the bubbles and in their joins is the one of 23 Dec 2026** (`98ae1a2e9`): rough, separate, white crystals
  that branch, torn tips with water between them, on the caps and in a join alike. The rule that nobody changes it
  without the operator's word, and how a change that has to touch it is shown, stands on the [builder's
  page](../../Reference/Extruded_Bubble/README.md#what-it-must-be). Rime closed to a milky sheet, with veins, one large
  light, a narrow join, a thin line at the edge or ferns, is not wanted back. Judge against the picture that is right,
  never against the round before: that is how four rounds polished the wrong ice.
- **The bar of the ceiling** is the state called f6 (`8143258de`), home view at 12 s. Every later change is laid beside
  it at the same view and moment.
- **The rule of the light**: the sun lights the whole surface, floes and water, in every view, also with the sun behind.
  Where it stands it is only brighter. No falloff ends it. If the far left of the surface or the view from the back gets
  darker, the change does not go in. `test_drawn_the_sun_lights_the_whole_ceiling_and_is_only_brighter_where_it_stands`
  holds it. The operator: "Ice lacks translucency and proper light diffusion, is not broken up in any areas, is too
  patterned and does not feel like genuine geometry floating on the surface"; then "Yes the sun does not just suddenly
  stop existing, it exists on the whole surface, just brighter at points". On the ninth round's pictures: generally the
  right direction; the light on the surface and the floating pieces are good and stay as they are.
- **The light of the floes is closed (operator, 26 Dec):** it is extremely important to them and is not to be ruined.
  Nobody changes how the floes are lit, by the sun or elsewhere, without their word: not to come nearer to the mock, not
  for more contrast, not for speed. Where the deferred list names pale, hazy or flat floes, that is a remark and not a
  task.
- **No part of the ice is worked on by itself any more** (operator, 26 Dec). A point is taken up only where it spoils
  the finished [preset](#ice-passage-composition) as a whole.
- **What a preset can do, the Studio can do** (operator, 26 Dec): nothing is fixed up inside one preset.
- **Words that stay in force**: the plates have no second, simpler form for a device without mesh shaders, and nothing
  that exists is taken away for it: the stones' vertex form, which OpenGL draws, stays.

What did not work, so that nobody tries it again:

- *Frost:* rime cut out of noise (moss that slides instead of growing); one sheet over a fused pair, each bubble's own
  rime gone first (the operator refused it); the same relief everywhere (cloth, loose scraps); darker hollows and rim
  (too blue); a sharp, coarse noise in its lag (lobes like a cabbage); a join closed to its edge (a smooth ribbon), or
  narrower than .19 radians (bare); leaving out parts to save time (at most .14 ms each, and it would be seen).
- *Ceiling:* a closed cover marched in the water's text (great folds, like rock); lens bodies with a plain light
  (plastic); one repeated lobe or cup size (a pattern at once); white ice without pits (porcelain); glints that the
  small waves bend strongly (their edges flicker); a daylight that ends away from the sun (refused).

**Tools**, local, in `.artifacts/handover/ice_tools/`: `lay_masses.py` lays the floes (its output is `MASSES`);
`study.py LABEL AT` draws home, left and back; `beside_f6.py LABEL` compares its light with f6; `page.py LABEL OUT`
makes the page with the mock and f6; `ice_rig.py` is under both, `--steady S` gives the cost by pass, `--birth N` what
making the maps takes, `--film S` the film that `strobe.py` reads; `ice_off.py` and `same.py` compare everything without
ice with another checkout. Pictures: `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_ice_clear_nine/`.

## What the operator decided about the frost

**No near bubble** *(operator, 23 Dec 2026)*. The mock's corner bubble stands over half the picture's height. The
operator: "No keep it small, it is merely an example of a potential bubble. Force near/near-field bubbles suck". So
[R-219](../../Historical_Bugs/R-219_Extruded_Bubble_Drew_Near_Lens_Blobs.md) holds for iced glass too, without a switch,
and nothing pushes bubbles toward the camera. What that bubble shows (its frost, its rim, its clear glass) belongs on
the ordinary mid-sized bubbles, and the look is judged there. The map's 2048 texels over half a sphere are plenty for
them.

**The side that freezes** *(operator, 23 Dec 2026)*. "Freezing should always happen away from the light source in
direction. So if it rising to the surface and the surface is the light source only the bottom section gains freeze. I'm
hoping these conditions don't kill performance." This stands above the mock, whose rime faces the light: the frozen side
is the one turned from the scene's own light, in the world; the half that faces it stays clear at any Frost value;
moving the light moves the frost; nothing slides over a bubble while it travels. There is no Freeze Direction.

*Made exact by the operator (26 Dec 2026), and this is what counts:*

- The [whole surface](#handover) is the light, so the film lies over the whole round bottom of every ball. From every
  orbit angle it looks so, on the wall near the eye and on the far one.
- The sun is the brightest spot of that surface and shines from its side, so from the bottom the ice climbs up the side
  opposite the sun. With the sun at the upper left it stands higher on the right.
- Never toward the sun above the bottom bowl, never on top. No bubble stands bare beside the others.

How it is made: `away_from_light` gives each bubble the side opposite the sun, at most 60 degrees from the bottom
(`FROST_LEAN`); `frostSettle` finds the bottom from there, and `frostReach` lays one bowl from the bottom to that side.
What did not work: turned from the sun's place alone, the ice came out toward the eye or on top; a bowl at the bottom
alone looked as if the sun shone from nowhere; the sun averaged with the surface (36 degrees) was lost in the noise of
the bowl's own edge.

**When bubbles fuse** *(operator, 23 Dec 2026)*. "For that one at least we need to keep the ice not regrow it. When they
fuse the fuse point should freeze a little bit too and connect to an already frozen part." So each shell keeps its own
rime for life, also when a third joins. The join freezes from the contact on as a narrow, uneven collar, a tenth to a
sixth of the smaller shell across, in 1.5 to 2.5 s at Freeze Speed 1, helped by hits, and reaches the nearest frozen
part. Two born joined come with it grown; with Frost at 0 there is none. This ring alone may lie in the lit half.

**Light on the frost** *(lead)*. Frost in the shade glows: the light reaches it through the clear glass, so it is
lightest at the rim and toward the light, its hollows a middling blue of the water's, never black. A white film is the
likely failure.

## Shell frost as built

On in Ice Passage alone. Settings, in the Ice group: Ice, Frost (quiet to loud), Grows On The Way, Freeze Speed, Rime
Sparkle, Rime Colour, and for the scene Ice Sheet, Ice Chunks, Chunk Rotation and Ice Dust. At 0 Frost, Ice Sheet, Ice
Chunks and Ice Dust are not in the program. `core/extruded_ice.py` holds how the music moves the frost,
`rendering/gl_programs/extruded_bubble_frost.py` the map and the look, `tests/test_extruded_bubble_ice.py` its guards.
All of the ice is in packs of its own: with it off a scene runs the program, packs and simulation it runs without this
work.

- **Growth.** Rime cut out of noise does not grow, however it is tuned. A branching tree of twigs is worked out once,
  when the ice goes on, from coarse to fine in five steps (`FROST_GROW`): each twig springs from the nearest one a step
  coarser and carries the time it froze, so nothing is iterated. The map (2048 square over the frozen side, laid flat
  with equal areas, with five smaller copies) keeps for each place when a twig freezes it, how high the rime stands,
  when the mat between the twigs reaches it and how thick that is. The
  music's level is only a threshold on those times: every edge at every moment is made of branch tips.
- **Made a part a frame.** All of it at once was one late frame of about 16 ms. `FROST_WORK` shares it out over 42 steps
  (0.7 s), which `IceClock` counts and the record carries as `frost_step`; the frost then comes into sight over 1.2 s. A
  step that no frame drew is made up for by the next. Switched off and on, it is made anew.
- **The rime's look** is that of 23 Dec, the operator's choice (see the [handover](#handover)): twigs that branch and
  stand apart, white where they are lit, hollows and water between them, torn tips at the edge; pale and thick only
  where it is oldest and at the rim. It is never closed to a smooth sheet.
- **A large ball's bowl opens** (26 Dec, `[~]`). Which twigs are missing is told when they grow: in glades of unlike
  size (`inGlade`) most of the two finest levels and a few of the third, each with all that springs from it, so an
  opening ends in twig tips and branches cross it. A map of its own (`frost_gaps`, with smaller copies) holds how far a
  place is from the ice that stays; `frostStays` makes twigs thicker with depth, `frostOpens` brings it in with the
  ball's radius on screen, from a twentieth of the picture's height to an eighth, and behind the torn edge alone. The
  far wall opens less and stands in the near ice's shade; where no ice lies behind, the near twigs are a little thicker.
  Joins do not open. Smaller balls read none of it.
- **Each bubble** has its own turn of the map, amount, bays and tongues, and its climb leans up to five degrees its own
  way. The noise shapes the fringe alone: a bowl of about four fifths of the front is always whole, so none is bare
  while Frost is above 0. When it is loudest the cap fills its half (`frostReach`); nothing stands more than 17 degrees
  above the ball's middle. One in ten shows faint plates in its rime.
- **On the far wall** it is the same rime, its ridges, hollows and gaps, seen through the glass, a little dimmer
  (`FAR_RIME`; lead, 26 Dec). As a stain of at most .17 it stood in the glass like dirt.
- **Its side for life.** `IceClock.shells` keeps where each bubble's way passes the middle of the water, and
  `away_from_light` takes the side from there. A bubble that
  passes the light does not drag its frost round itself.
- **Fused bubbles** keep each its own rime (`frostOf`, `_FUSED`). `IceClock.shells` counts how far each join has frozen
  since the contact, 2.4 s at Freeze Speed 1 and sooner with hits; `frostJoin` turns that into the collar and, where the
  cap is near, a tongue to it. How wide the collar is, is told by the way round the join and by who the two are, so both
  shells agree. The rows carry both; one field of a stream then holds whole rows of the glass with ice
  and without (`_rows_of_either`). In the groove the surface turns many times faster than a ball's: nothing finer than a
  pixel is drawn there.
- **Threads of light** are light thrown by a rippled sheet: 4096 x 4096 rays, bent a little differently for three
  colours, are counted where they land (`FROST_PHOTONS`). They are fine blue lines with an orange edge and white knots,
  in the clear glass just before the cap and in a small patch under the glare. A small bubble shows only the glow.
- **The glass** under the ice is as light as the water straight behind it and of its colour (`iceBehind`). In place of
  the smooth glass's and Lit Glass's own lights it has a thin outline, many short streaks in a prism's colours along its
  wall, a blaze low on the far side, a long white glare close to the outline, and up to nine small glints round the rim,
  a small bubble only the strongest. They run on over the rime.
- **DLSS and FSR** need no word of it: the glass is drawn after them, at the card's own size.
- **The other presets draw with the glass they had** (operator, 23 Dec: "Don't mess with the other presets"). The ice's
  glass is that same text with its changes put in by `frosted_glass`, in packs of its own; there is no second copy. A
  mend for bright specks, which print as a lattice of dots behind clear glass, is among those changes and stays there.
- **Grows On The Way** (`extruded_bubble_frost_grows`): from 0, every bubble arrives as frozen as the rest (the
  default), to 1, it sets out as bare glass; .85 in Ice Passage. `IceClock.shells` gives each bubble how far it has
  frozen, by the way it has come down the stream: whole after .6 of the way it had before it, at any speed, and never
  thawing by this. Freeze Speed scales it. A join has no more ice than the younger of its two shells. The music's part
  is untouched. A bubble that is still bare sheds as much ice dust as a frozen one.

**Cost** at 3840 x 2160: the song's scene takes the same with the frost as without, within .1 ms; 24 fused pairs at
once, which no song makes, .7 more (24 Dec, operator's card). Making the frost costs under 0.8 ms in most of its frames,
1.4 in the dearest; the open bowls cost nothing that can be measured. In a nine-second film of a pair that fuses the
whole picture's mean light stays between 71.5 and 72.2 of 255: no flash.

## The scene as built

A candidate, on in Ice Passage alone. The operator while it was made: "more ice on surface should be blocking [the sun]
and letting the light diffuse through it"; "Surface ice should be across the whole surface, chunks need more turbulence
showing they actually move water, bubbles need more size variations and microbubble particles spread throughout the
scene at different distances. Scene needs to be check from different orbit angles"; "The light is uneven, it does not
feel like a real scene, most orbit angles look poor and isolate the light, the objects interfere with each other rather
than complimenting them. It is messy. The surface ice is low quality and low light diffusion quality."

- **The ceiling is floes** (`MASSES` in `extruded_bubble_ice_masses.py`): 95 bodies in a square of 48 by 48 units that
  repeats, 8 great, 15 middle and 72 small, over .55 of the water. The great and middle ones run one way, from home a
  diagonal, each of its own length and bend; round each is open water. One pass, `ice_masses`: the task stage leaves out
  floes that are not seen and picks how finely each is divided by its size on the picture, the mesh stage builds it.
- **A floe's shape**: a rim in lobes with bites (`rimAt`), a wall worn round below the water line, a belly thin at the
  edge (`bellyAt`), and cups the water has worn that meet in sharp ridges (`cupsAt`). These are real corners of the
  mesh; only the finest cups are drawn on.
- **Clear and white ice.** Each floe is of its own kind, and has places of the other (`milk`). In clear ice the sight
  bends at the wet face and goes on to the floe's top, out into the day, or to its side, out into the water; the way
  through takes red first. The light that came in above lies in it in threads. White ice glows blue where it is far to
  the open, and its skin is pitted. Ridges, the rim and faces turned to the sun carry the hard light.
- **The day lies over the whole surface** (`farDay`, and `day`, `sun` and `lies_in` in the floes' text); round the sun
  there is more. The open water has glints everywhere, large near the sun, small sparks farther off (`sunBlaze`).
- **Ice Sheet** is how much ice there is (`iceCover`). With less, floes shrink one after the other, and the water goes
  back to what it is without ice (`iceComes`); at 0 none of it is in the program.
- **The map** (`SHEET_COMPUTE` in `extruded_bubble_ice_masses.py`), 2048 a side, asks the floes' own shape how thick the
  ice is at each place. The light and the shafts read it. It is made once, in 32 steps.
- **One light for all of it** (`SHEET_LIGHT_COMPUTE` in `extruded_bubble_ice_sheet.py`). The day comes down through the
  whole sheet. How much of it passes each place is made once from the map and spread at three widths, 512 a side, in the
  eight steps after the map. The far ceiling and the rays read it.
- **The shafts** (`iceShafts`). One stands under each open place of a loose grid that goes with the ice: how open the
  ice is there (`sheetLight`) says how strong it is. Width, strength and reach are its own, fine fibres run along it,
  and it loses itself in the depth. Each is measured exactly along the sight, not marched, so there is no weave (its
  strongest single wave .006 of 255; the march had .18). Where many overlap they do not add up to a wall. A faint mist
  from the wide light lies between them.
- **It travels** with the stream at half its pace (`SHEET_PACE`, member `ice_sheet_way`): floes, map and light go
  together, the sun keeps its place, and the map goes round without a jump. 
- **Order** (`led` in the simulation, only with a sheet or lumps and bubbles all through the water). One bubble leads:
  always of the same size, through the middle of the water, so in the middle distance from every side, about a sixth of
  the picture's width; the next one is under way before it leaves. A smaller bubble may be seen only so much smaller,
  also near the eye (`held_small`, `leads`). Bubbles and lumps go on ways of their own round the stream (`own_way`),
  each at the roomiest place.
- **The lumps** (`rendering/gl_programs/extruded_bubble_ice_lumps.py`), up to 72, are melting ice from a grain to nearly
  the size of the bubble that leads, worn round and uneven, so no outline runs straight. They are pale and clear: a
  piece as small as this takes hardly any light away (`PALE`), so it is lighter than the water behind it. The heart is
  milk, the sides show the water, the ridges of the few wide cups and the rim are thin and white, and all of it is
  brighter toward the sun. A quarter turn takes 3 to 7 seconds.
- **The water a lump moves** (`ice_troughs`) is a trough behind it that winds and closes. It bends the water, its rays
  and its surface, read from a copy taken before any lump or dust is drawn (`ice_water`), so it never shows a lump or a
  grain a second time, and it darkens nothing.
- **Ice Dust** (0 by default) is the trail behind each lump and each bubble: dense fine streams (`streamAt`, eleven for
  a lump, seven for a bubble) that begin round the body's lee side, curl and cross, and are rolled up by eddies. They
  stay in the water where they were left. A grain is a flake that lies any way, the largest are little bubbles. Breaths
  of mist go with them (`mist`). None of a lump's own dust lies on its face; a bubble's trail may pass before a lump.
  The tiny bubbles all through the water come with it (stream `ice_wakes`, schema 14): points in clouds, dense here and
  rare there, with few that shine, and near the eye a few soft ones.
- **Light Veils under ice** are the water's own long currents (`currents`): the open water's net of light costs some 3
  ms at 4K.
- **Gaps** straight overhead show the sky, broken by the waves in them, as far as Ice Sheet closes the water. Their
  tint ends well above the horizon: below it the water is as it is without ice.
- **Upscalers** are told how floes and lumps move (`rendering/gl_programs/extruded_bubble_motion.py`,
  `rendering/native/extruded_bubble_upscale.py`).
- **Drift** (Ice Chunk Drift, `drift_ice`, -1 to 2, 1 by default) moves the lumps, their dust and troughs and the finest
  free bubbles. No place of theirs is stored: the simulation sums the kinds of Drift once for all (`DriftCourse` in
  `extruded_bubble_drift.py`), the record carries it as `ice_course`, the shader reads the same (`DRIFT_COURSE_GLSL`).
  Under Left, Right, Diagonal and the swirls a lump sets out as far up the way as Drift will take it in half its time,
  so no side runs empty. Dust and soft tail lie along the way Drift took the bubble (`leans`). Strings of beads have
  their own share, Free Microbubble Drift.

**Measured** (26 Dec, at 4K, 2,760 to 2,775 MHz, other work beside it): the song's scene takes 6.2 ms with ice and 4.0
without, so all ice 2.2, limit 2.5. The map takes 2.3 ms once, at most .33 in a frame; its light 1.9, at most .44.
Strobe, 8 s at 30 pictures a second: an area of a hundredth of the ceiling changes by at most 11 % in a tenth of a
second, with bubbles, lumps and music too. With the ice off all programs and presets are the same as without it.

## Lumps, not shards

**The operator, 25 Dec 2026:** the chunks below the surface (not the surface itself) differ from the mock: no
piercing shards but dissolving chunks of varied size and uneven shape, turning slowly while they move in their
direction; the turning can be switched off in the Studio. This stands above the mock for everything that
drifts under the sheet: its nine long crystals and its two spiky clumps, at (697,155) and (640,777). The sheet itself,
with its broken floes, stays as the mock shows it. From the mock the lumps keep their light, their glassiness and their
trails.

**The operator, 26 Dec 2026:** "And the Ice Lumps need a sense of travelling in the water around them, not to simply
exist."

How it is built *(lead, 25 Dec)*:

- **Shape.** An uneven lump with worn edges, no point anywhere, at most about 1.6 times as long as wide; no two
  neighbours alike. The stones' cut ball was tried for it and dropped: its flat faces read as chips of stone, so a lump
  has a shape of its own and Waveform's stones are untouched.
- **Size.** Many small ones and few large, fixed by the lump's number (`lumpLarge`); there is no setting for it. None
  grows by coming near the eye ([no near bubble](#what-the-operator-decided-about-the-frost) holds here too).
- **Dissolving** goes with the way a lump has come, not with time alone: whole at the stream's source, then its edges
  round off, hollows and thin places open, it shrinks, and it is gone before the stream ends, each at its own point. So
  no lump ever pops in or out, louder music melts it sooner because the stream runs faster, and nothing else has to
  retire it. Each is gone at 62 to 97 % of its way; there is no setting for it.
- **Turning.** Each about an axis of its own, once in 12 to 30 seconds, large ones slowest, never on a beat. Chunk
  Rotation scales it. The angle is summed up step by step, so moving the slider changes the speed and never makes a lump
  jump.
- **Travel** is the bubbles' own stream, Stream Source to End; turning the stream round turns them round.
- **Material.** Milky in the middle, clear where it is thin, brightest at the side toward the sun, light through the
  thin places. Broad soft sheen only: a turning lump must not glint on and off.
- **The music** changes how many lumps there are (Ice Chunks, by the frost's level) and how fast the stream carries
  them, nothing else. A hit that loosens one into smaller lumps is planned, not built; its pieces would follow the same
  rule and never be splinters.

## Ice Passage composition

**The order (operator, 26 Dec):** bring the ice into a proper preset, audit it as a whole until it is as appealing as we
can get it, with motion and reactivity in all the right places. The preset is in main as a checkpoint the operator calls
generally good. It is made of values, and none of them may bring a bubble near the eye.

- **Judged whole, never by parts:** each round is one look at the scene, still and in motion with music, loud and quiet,
  beside the round before and the target. A change that helps one thing and hurts another goes out. Two rounds without a
  clear win end it.
- **The music: Extruded Bubble's own reaction, nothing beside it** (operator, 26 Dec: a table of one instrument for each
  effect was not how this mode works). No new reaction is built and none is changed.
- **Where the music shows,** as built and as `3_reactions.png` has it (from fixed scales, up from a rest and never under
  it). *Each beat:* the bubbles swell and fall back, the large ones by their own, slower way, the small ones quicker and
  further. *The passage:* the stream runs faster and sways a little more, the shafts in the water grow stronger, the ice
  in the bubbles climbs and draws back over seconds. *Idle:* everything drifts slowly and nothing stands still. The
  floes brighten a little with the music, and that is as built; their light is closed. There is no burst of dust and no
  glint on high notes: neither is built, and none is to be added.
- **Haze stays 0 and Light Rays at .05 to .25:** more of either whitens the surface.
- **Microbubbles and trails** (operator, 26 and 27 Dec): the microbubbles make the preset look much better; the usual
  wake trails first "at 15% opacity", "Give it that slider!", then 25 %, once the soft tails were back beside them.
  Trail Opacity (`trail_opacity`) acts on the sheet of water and its strands, never on the beads in them; Soft Tails
  (`soft_tails`, packs `eb_soft_tails`) is a draw of its own that hangs neither on Wake Trails nor on Ice Dust.
- **Strings and beads in the ice scene:** a string fades from height 3 and is gone at 6, where the floes end, and from 6
  units before the eye to 3. Beads near the eye are held small (`uBeadsUnderIce`, `beadHeld`), a string's and a trail's.
- **A bubble's trail** is its dust over a soft tail, with the wake trail faintly beside them. Two in five of a trail's
  grains are the finest and stay in its first third. **A lump's trail** is 9.2 of its half widths, ends sooner as the
  lump wears away and is gone before it is.
- **A bubble that comes near is held small whole,** its tail and beads with it ([the
  rule](../../Reference/Extruded_Bubble/README.md#contracts-that-hold)).
- **At the surface** a bubble goes from its top down, by the controls every scene with a Sunlit Surface has ([the
  rule](../../Reference/Extruded_Bubble/README.md#contracts-that-hold)); here the soft fade is on. Frosted glass
  dissolves from its top as bare glass does (operator, 27 Dec), a little sooner on its side to the sun, and the deepest
  ice is last (`_THAWS`).
- **One Bubble Leads** (`leader`, in the Studio's Bubbles panel; operator: "Leading bubble absolutely needs be turn
  offable at least"), on by default. It needs Ice, Scene as the emission geometry and a sheet or lumps. Off, bubbles
  come as in a scene without ice. Switched while bubbles are under way, only the next ones follow it (`ice_leads`).
- **Nothing large stands in anything else,** as the home view sees it (`_led_place`, `_led_rooms`): each bubble takes
  the roomiest of fourteen places, by how large it and all others, lumps too, are seen on their whole way at their
  fullest, or waits. `LumpsUnderWay` (`widgets/spotify_visualizer/extruded_bubble_ice_lumps.py`) is the lumps' path on
  the CPU, held to the shader's by a drawn test. The first water is chosen over some fifteen steps (`_LED_FILL`), the
  one that leads first.

**Measured** (26 Dec, recorded songs): one bubble leads in 89 % of 153 moments. Rest to loud the stream runs at .23 to
1.71 of its pace, a large bubble has .54 to 1.39 of its size, a small one .67 to 1.63; the ice goes from bare to about
two thirds of its range within some 8 s. At 4K the preset takes 6.6 ms with trails and soft tails; a step of the
simulation 1.07 ms (mean), on the engine worker's own thread, so no picture waits for it. Pictures:
`.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_ice_passage_two/` (`1_beside.png` first),
`20261227_microbubbles_and_trails/`, `20261227_soft_tail_beside_trails/`, `20261227_drift_growth_dissolve/` and
`20261227_swell_and_surface/` beside it.

- [~] The preset with what came last: look at it in motion for the trails at 25 % beside the soft tails, dust and lumps
  that follow Drift, ice that grows on the way, bubbles that go into the surface from their tops, and the leading bubble
  switched off.

## What comes next, on top of the checkpoint

Deferred: the one list of what the ice could still get. None of it is scheduled, so none has a box. A change to the look
of the ice on the bubbles or to the floes' light needs the operator's word.

- **Lumps fall apart as they travel,** with settings in the Studio for how much and how often. *As built:* they wear
  away and shrink, none breaks. *Wanted:* a lump comes apart where it has melted thinnest, into smaller lumps by the
  same rule, never splinters; before they part the pieces are the lump, to the pixel; they inherit the travel and shed
  dust. It is bound to the bubbles' stream and the core's population (no Python loop, one fracture a parent, stable
  seeds) and proved with the stream reversed, silence, bursts, resize and replay.
- **A size for the bubble that leads** (`LEADS`).
- **Atmosphere works over its whole length on frosted bubbles** (lead, 26 Dec). *As built:* frost needs the clear glass,
  which is only whole from an Atmosphere of .4 (`EB_CLEAR_WHOLE`), so with Frost on everything below that draws the same
  (`glass_atmosphere`); its tooltip says so. *Wanted:* which glass is drawn and how much the water dims and veils it are
  two numbers. Ice Passage stands at .5 and looks as it does; every preset without frost stays the same to the bit.
- **Bubbles that turn as they move, optional.** *Decided (operator, 26 Dec):* a slight, slow turn about the upright
  axis, without rocking. They would like a full tumble, but doubt that the ice could thaw and freeze in time to be
  believed, so not for now. A setting of its own, 0 in every other preset. *As built:* each bubble has a turn of its own
  for its ice, kept for life (`frostSettle`), and its ice stays over the bottom and up the side opposite the sun, so a
  turn asks for one more angle a bubble and no new pass; the cost is to be measured.
- **The ice takes the lanterns' light.** Beside Abyssal Lanterns only the glass mirrors them and the rime stays unlit.
  Rime, joins, sheet and lumps would take the [soft lights](N4_m_Lights.md) as kelp and rock do (`IRRADIANCE_GLSL`), the
  mirror image dulled under rime; only in the packs with lanterns.
- **A full cap under a high sun ends level,** like water in a glass, because it ends on the plane that keeps the lit
  half clear. Look first how often the song's scene shows it; no work if it does not.
- **Finer branches in the tall bowls.** The operator (26 Dec) wanted them opened without costing the ice as a whole; of
  what is in: not perfect, the right direction. Many openings are round pocks, not long slots between branches. The map
  closes the bowls: every twig widens behind the front for ever. A round with slots read as cracks (branch
  `worktree-agent-a8423f4f434e40d6f`). No use: openings far from the stems, slots with their own sides, barbs left out
  with all that springs from them, taking the depth's film off. Another round needs the operator's word.
- **The water:** shafts that start at the open places by the sun and carry its light down; the water round a lump
  disturbed; faint slanted currents. Toward the sun bubbles and lumps pass before one another for some seconds, since
  places are chosen for the home view alone.
- **Remarks on the pictures, no tasks:** round the sun the floes are pale and hazy, the mock's stay dark with hard white
  lines; the far floes under the sun are flat; the strongest glints are flat, like scraps of paper; one floe end at the
  left at 28 s has upright stripes; edges are ragged by a pixel at 1080; a trail that passes before another lump lies on
  that one's face. On the glass the mock's threads of light are brighter and its rim is thicker. At 28.4 s the large
  bubble's swelling changes a hundredth of the picture by up to 82 % within a tenth of a second, once: that is
  reactivity, untouched without the operator's word.
- **Two values go to the card and nobody reads them:** the depth in `ice_sheet` and the snow in the light map's last
  channel.

Elsewhere: standing [crystals](N6_8_Crystals.md) (deferred), [one shared body](N6_7_Mesh.md#the-ice-its-second-use) for
floes and stones, the [proofs owed](N6_7_Mesh.md#proofs-owed-with-a-mode) for the ceiling.
