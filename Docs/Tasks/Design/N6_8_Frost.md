# N6.8 · Extruded Bubble frost and ice

## Summary

The checklist for Extruded Bubble frost and ice, the step 10 exit review. Ice belongs to Extruded Bubble only and
ordinary Bubble stays untouched. It starts with isolated proofs for shell frost and the broken ice sheet, then
dissolving chunks and their break-up, then assembly and a whole-scene Ice Passage preset judged against the operator's
mock, with any remaining gap kept explicit.

## Index

- [Scope and status](#scope-and-status)
- [Handover](#handover)
- [How the mock is built](#how-the-mock-is-built)
- [Research and isolated proofs](#research-and-isolated-proofs)
- [Shell frost as built](#shell-frost-as-built)
- [For the builder of the crystals](#for-the-builder-of-the-crystals)
- [The scene as built, rough](#the-scene-as-built-rough)
- [Demonstration 7 · Ice chunks below the surface](#demonstration-7--ice-chunks-below-the-surface)
  - [Lumps, not shards](#lumps-not-shards)
  - [The work](#the-work)
- [Integration and judgement](#integration-and-judgement)
- [Ice Passage composition](#ice-passage-composition)

## Scope and status

**Step 10 exit review and demonstration 7.** Ice chunks, fragments and their wakes belong exclusively to **Extruded
Bubble**. Use the operator's [existing EB ice
mock](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png) (local, outside Git), the [whole-scene
target](../../Reference/Extruded_Bubble/Target.md) and the [art
direction](../../Reference/Primitives.md#n68-frost-and-ice-and-n67-dense-procedural-geometry-design-and-operator-wording).
Keep ordinary Bubble's simulation, shaders, controls and presets untouched by this feature.

**Resumed 24 Dec 2026** with step 1 of the [handover's](#handover) order, which is handed in. Begun 23 Dec (operator: "I
just realised we never did the ice primitive and preset for EB! That is a very valuable goal"), by one builder, after
[Canopy Cut's ninth round](N4_h_Shadows.md#canopy-cut-ninth-round). Order: the mock marked up part by part, then shell
frost, then the sheet, then chunks and their break-up, then the preset. What the live runs of 23 Dec taught holds here
too: every part is judged in motion; light has its minimum and is never dimmed to be brightened again; the ice carries
the music by the mode's own ranges, with calm between; idle is slow.

[Ice Passage proof preset](ProofPresets.md) · [Visual brief](Mockups.md#frost-and-ice)

## Handover

For a builder who has never seen this work. The first part, frost on the bubbles, is built and sits behind the Ice
switch, on in Ice Passage alone. How it works: [as built](#shell-frost-as-built). The sheet, the lumps and their dust
stand as a candidate: [the scene as built](#the-scene-as-built-rough).

**The ice ceiling, where it stands (26 Dec, ninth round).** It is floes drawn with mesh shaders, no longer a closed
cover in the water's own text. How it works: [the scene as built](#the-scene-as-built-rough). The operator on the way
there: "Ice lacks translucency and proper light diffusion, is not broken up in any areas, is too patterned and does not
feel like genuine geometry floating on the surface"; then "Yes the sun does not just suddenly stop existing, it exists
on the whole surface, just brighter at points"; then of a later look "is already a positive improvement". Not accepted
yet: `[~]`, on in Ice Passage alone. The operator on this round's pictures: generally the right direction; the light on
the surface and the floating pieces are good and stay as they are; the film on the bubbles lay on wrong sides, mended
since (the side that freezes, below).

- **The bar** is the state called f6 (`8143258de`), home view at 12 s. Every later change is laid beside it at the same
  view and moment.
- **The rule of the light**: the sun lights the whole surface, floes and water, in every view, also with the sun behind.
  Where it stands it is only brighter. No falloff ends it. If the far left of the surface or the view from the back gets
  darker, the change does not go in. `test_drawn_the_sun_lights_the_whole_ceiling_and_is_only_brighter_where_it_stands`
  holds it.
- **Words that stay in force**: the plates have no second, simpler form for a device without mesh shaders, and nothing
  that exists is taken away for it: the stones' vertex form, which OpenGL draws, stays.
- **What did not work**: a closed cover marched in the water's text (great folds, like rock); lens bodies with a plain
  light (plastic); one repeated lobe or cup size (a pattern at once); white ice without pits (porcelain); glints that
  the small waves bend strongly (their edges flicker); a daylight that ends away from the sun (refused).
- **Tools**, local, in `.artifacts/handover/ice_tools/`: `lay_masses.py` lays the floes (its output is `MASSES`);
  `study.py LABEL AT` draws home, left and back; `beside_f6.py LABEL` compares its light with f6; `page.py LABEL OUT`
  makes the page with the mock and f6; `ice_rig.py` is under both, `--steady S` gives the cost by pass, `--birth N` what
  making the maps takes, `--film S` the film that `strobe.py` reads; `ice_off.py` and `same.py` compare everything
  without ice with another checkout. Pictures:
  `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_ice_clear_nine/`.

**Next: the preset, as one finished scene** ([Ice Passage composition](#ice-passage-composition); operator, 26 Dec).
Rounds on single parts have ended: one thing got better while another got worse, and the film alone took days. The ice
on the bubbles gets at most one more pass, inside the preset. Everything below waits behind it, and a point comes
forward only where it spoils the preset as a whole.

1. The faults of the ceiling, [worst first](#the-scene-as-built-rough).
2. The water (part B): the shafts start at the open places by the sun and carry its light down, no glow stands alone and
   no upright beam has a hard side at the right; the water round a lump is disturbed; lumps never stand in one another;
   faint slanted currents; trails finer and denser at the head.
3. **Owed before the merge counts as finished**:
   - [ ] What the floes and the [stones](N6_7_Mesh.md) share (what is seen, how finely a body is divided, how patches
     are laid) becomes one text without a mode's name.
   - [ ] The [proofs owed with a mode](N6_7_Mesh.md#proofs-owed-with-a-mode), now for the ceiling too.
   - [ ] When Ice Sheet leaves 0 the shafts and Light Veils change from the open water's to the ice's in one step, a
     quite different picture (45 of 255 apart on average). The water, the sun and the floes no longer do. It belongs to
     part B, which makes the shafts anew.
   - [ ] On the beat at 28.4 s of the song the large bubble's swelling changes a hundredth of the picture by up to 82 %
     within a tenth of a second, once. The ceiling does not take part (11 %). Known since the eighth round; reactivity
     is not touched without the operator's word.
   - [ ] *A whole bubble dims and comes back* (found 26 Dec, older than the open bowls): the large low ball of the
     orbit's view 7 loses about a third of its light and has it back within .65 s, from 12 s on. No strobe, but it draws
     the eye. Ruled out by reading: for a ball alone the fade near the lens takes its steady size (`aLensRadius`), so
     swelling cannot do it. Look first at whether that ball belongs to a fused group there: a group's fade
     (`lensFade` in `extruded_bubble_glass_glsl.py`) takes the size that swells with the music, and it should take the
     steady one too. Mend it by the size it reads, never by easing the swelling.

**Asked for next on the bubbles (operator, 26 Dec, after the orbit of round nine):** the tall bowls on the large
bubbles, which read as one solid pale sheet low down, open into finer branches. This must not cost the ice as a whole:
the general coverage stays close to what it is now.

- [~] Finer branches in the tall bowls ([as built](#shell-frost-as-built), the point on open bowls). Measure the covered
  share of each bubble before and after, at the same view and moment, and keep it close; no bubble goes bare, small ones
  least of all. The openings show water between twigs, never a thinner film. Only the inside of the bowl changes: its
  place, its climb on the side opposite the sun, the torn edge and the joins stay. Laid beside `orbit_3_12s.png` and
  `orbit_3_28s.png` of `20261226_ice_clear_nine`, all eight views.
  - *What closes them, proved by switching each part off:* the map itself. Every twig goes on widening behind the front
    for ever, so half a radian on the fine ones fill all between them, and the mat's own time has run out there too. The
    film that depth lays over it (`mat_`, the evened height, the halved slope, the added density) only pales it: with
    all of it off, and even with no mat, the bowl stays closed. Behind it lies the far wall's ice.
  - *Shares kept,* at 12 s and 1920 x 1080, places more than half covered by either wall inside today's outline (in
    brackets the mean cover): view 7 low left .89 (.86), under the sun .88 (.86); view 6 low .93 (.88), its upper one
    .90 (.87); view 0 .91 (.90); view 4 .90 (.89). Five small ones .998 to 1.
  - *Judged (26 Dec):* the lead, and an auditor who did not know which was which, both put it before the closed bowls;
    no ball is bare and nothing outside the ice differs. Built in as round one. **The operator on these pictures: not
    perfect, the right direction.**
  - *Short, worst first:* many openings are round pocks and not long slots between branches (of those of 6 pixels and
    more 32 % long, 25 % round); the ball under the sun is still pale over much of its bowl, for its ice and the bright
    water are nearly one tone; at 1920 x 1080 the finest twigs are about a pixel, so between the glades their pieces
    still read as solid.
  - *Round two made slots of them and did not go in:* 42 % long and 19 % round, but in view 6 they read as cracks in a
    sheet, and both balls of view 7 closed again (under the sun .93 covered). Not plainly better, so round one stands;
    its branch `worktree-agent-a8423f4f434e40d6f` is kept. Tried there and no use: openings where the stems lie farther
    off than a slowly changing width (a few bays, for the widest place between stems is a blob); slots with sides of
    their own (stamped); single barbs missing with all that springs from them (wide holes, .75 kept). No third round
    without the operator's word: what is left is a matter of taste.
  - *Pictures:* `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_finer_branches/`, `1_named_real_size.png`
    first.

**The ice on the bubbles and in their joins is the one of 23 Dec 2026** (`98ae1a2e9`; operator, 26 Dec, before the four
rounds side by side: "The first image is better than all the work any of you have done"). It is the bar, and it stands:
rough, separate, white crystals that branch, torn tips with water between them, on the caps and in a join alike. Its
pictures, local: `.artifacts/evidence/visualizers/extruded_bubble/ice/20261223_shell_frost_fourth/`.

**What went wrong after it, so that it is not done again.** On the morning of 24 Dec the rime was "closed to a milky
sheet" to come nearer to the mock's tone. Every round since, the lead's own of 26 Dec among them, polished that sheet:
veins, one large light, a narrow join, a thin line, ferns, a white strip. Each was judged against the round before it
and by scores the builders gave themselves, never against the picture that was already right. They are dropped, with
their guards and their figures; branches `worktree-agent-aa33b6eefd6bf4bb4` and `worktree-agent-a895027f0e4436cca` keep
them.

**So from here on:** nobody changes the look of the ice on the bubbles without the operator's word. On their word of 26
Dec its *place* changed (the side that freezes, below); the crystals are the same. A change that has to touch it (cost,
a defect) is shown beside the pictures of 23 Dec at the same places, and if it is not plainly as good it does not go in.
Checked when it came back (26 Dec, on core ABI 91): the four joins and the song's scene at 9.5 s are the pictures of 23
Dec again, .03 to .15 of 255 apart on average.

**What went out with the milky ice** (checked change by change, 26 Dec, because the operator warned that a blanket
reversion can lose planned work). Only the frost's shader text went back. How the ice grows, draws back, keeps its side
for life, is kept when bubbles fuse and freezes at a join is in `core/extruded_ice.py` and was never touched; its tests
pass. The scene's whole-tick clocks, the sheet and the lumps are untouched too. Still wanted, each shown beside the
pictures of 23 Dec before it goes in:

- [ ] **A full cap under a high sun ends level,** like water in a glass, because it ends on the plane that keeps the lit
  half clear. The milky version's bays hardly helped (.53 of the cap's width to .42). Look first how often the ice of
  23 Dec shows it in the song's scene; no work if it does not.
- [ ] **The ice takes the lanterns' light.** The frost, the joins, the sheet and the lumps are lit by the scene's own
  sun and water, each by its bubble's share of it. Beside Abyssal Lanterns only the glass mirrors them: the light is
  laid over the picture as if no ice were there, and the rime itself stays unlit. Wanted: rime, joins, sheet and lumps
  take the [soft lights](N4_m_Lights.md) as kelp and rock do (`IRRADIANCE_GLSL`), and the mirror image on the glass is
  dulled where rime covers it. Only in the packs with lanterns, so without them every picture stays the same.

Not wanted back: the greyer dim rime, the narrow join, the light gathered at the rim, the line at the edge. They were
the milky look. The film branch's cure for strokes that changed when a beat swelled a small bubble belongs to strokes
the ice of 23 Dec does not have.

**Tried, and what came of it.**

| Tried | Outcome |
| --- | --- |
| Rime cut out of noise | Looks like moss and slides instead of growing. Replaced by the tree of twigs |
| One sheet of rime over a fused pair | Each bubble's own rime had to go first and grow back: the operator refused it |
| Frozen from a chosen side, frozen all round in plates | Went with the light rule; the plates are a faint pattern in one bubble of ten |
| Relief with strong contrast | Two tones and one-pixel grain. The slope now reaches over 1.4 pixels and the noise is quiet |
| The same relief everywhere | An even texture like cloth, small caps lost, loose scraps. Rime now lies in areas, fronds lead |
| Darker hollows and rim | Too blue, darkest where the mock is lightest. The rim is now the lightest |
| A body with veins, one light, a front line | The first form of what is there now; held back by the map's own holes and by a glow every place got |
| The sheet closed by the nearest stem, one even milk | No holes, but a flat white plate that ends like a coastline |
| Its lag from a sharp, coarse noise | Tears the front into lobes like a cabbage. The noise is soft now and varies round the ball, hardly outward |
| A join closed to its very edge | A smooth ribbon with round lobes, its twigs gone. The join keeps its ragged edge and only got light |
| The far half of a join's ring, drawn on the far wall | Stands in the large bubble as a feather, and as a second circle in small ones. The rime there now ends uneven before the join |
| Deep bays in every cap | Took frost from caps that never reach the plane. Now only where a cap would end on it |
| A join with parts as narrow as its floor of .10 radians | Bare there: the map's sheet closes from about .19 on. The floor is .25 |
| The rime closed to a milky sheet with veins (24 to 26 Dec) | Smooth, like a leaf or a skin. The operator: the ice of 23 Dec is better than all of it. Taken out whole |
| Tall bowls opened by taking the depth's film off | Hardly a change: the map closes them. Opened by leaving out whole twigs instead |
| Leaving out parts to save time | Each saves at most .14 ms on the 24 pairs and would be seen: none left out |

**At 3840 x 2160** (operator's card, 24 Dec, whole frame in ms, the mean of each frame's least; `cost7.py`, output in
the evidence). The states were drawn in turn; "Relief and body" is the ice of 23 Dec that stands now, the last column is
dropped.

| Whole frame, ms | No ice, main | No ice, branch | Relief | Relief and body | The round of 24 Dec |
| --- | --- | --- | --- | --- | --- |
| The song's scene; 3 runs | 3.51 | 3.49 | (3.80) | 3.53 | 3.59 |
| 24 fused pairs at once, which no song makes; 3 runs | 5.96 | 5.78 | 6.73 | 6.46 | 6.55 |

The card was never quiet and its clock never fixed, so read it like this. The table's runs had 2760 MHz and about 290 W,
with the operator's dashboard and a virtual machine on the card beside them (up to 59 % and 34 %). The first two columns
are the same work: their distance, .02 and .18, is what the figures can tell apart. Two of relief's three runs of the
song's scene fell to 1875 and 2010 MHz, so its figure there counts for nothing. A second series of six runs, with next
to nobody beside it, mostly sat near 650 MHz: useless as milliseconds, good for comparing. Of its runs between 620 and
690 MHz the glass alone, scaled to 2760, took .58 to .66 ms without ice, .50 to .51 with relief, .51 to .52 with the
body and .52 with that round.

## How the mock is built

The builder's plan (23 Dec), accepted by the lead the same day with the changes marked *(lead)*. All of it is in packs
of its own, as Abyssal Lanterns are: with the ice off a scene runs the program, packs and simulation it runs now.

| In the mock | EB has | New |
| --- | --- | --- |
| Deep blue-green water, dark corners, the diagonal stream | Depth Colour, Haze, Stream Source to End, bubble sizes | Nothing: the preset |
| Rime from one side, feathered edges, clear glass beyond; bubbles from all but clear to frozen all round in cells (1346,793) | Clear glass (Atmosphere) | **Frost map**: once, when the ice settles, a compute entry grows six-armed crystals and a fibrous mat over half a sphere (its other half the same, opposite; 2048 square, with smaller copies) and stores for each place how far the nearest branch is and *when* it gets there. A shell reads it through a turn of its own, with an amount round the music's level and an edge of its own *(lead)*, about the side turned from the light (operator, below), so more frost is crystals growing along their arms, never a mask sliding, and no two neighbours show the same crystals. The far wall's frost shows through the clear side |
| Threads of light in the glass, with coloured edges | The shelf's traced net of light | The same net read on the far wall, three times for its colours |
| Thick broken sheet, scalloped, full of trapped light, open water and the sun in a gap | Sunlit Surface, its waves, glare and sun | **Sheet map** (once): floes, gaps, the underside's scallops, cracks. One pass follows each ray through that layer in the world, so it has a real underside, thick edges and depth; the light in it is the net at two depths under its skin |
| Rays through the gap, light on the water below it | World shafts | The shafts' march asks the sheet's map what the ice lets through, so every ray starts at a gap |
| Below the sheet, long pointed crystals and two spiky white clumps | The glass's target, its picture of what lies behind | **Not as the mock** *(operator, 25 Dec)*: [dissolving lumps](#lumps-not-shards) of uneven shape and size, up to 48, placed on the stream by a compute entry |

| A chunk breaking up (not in the mock) | | It comes apart where it has melted thinnest, into smaller lumps with soft edges, never splinters. Before they part the pieces *are* the chunk, to the pixel; then they drift on with its travel, turn slowly and melt |
| A trail of ice dust and tiny bubbles behind each | Wake Trails and their beads | **Dust**: grains placed on the path their bubble or chunk came by, thrown aside, glinting as they turn |
| Soft veils of current | Haze's murk | Long faint threads along the stream in the water behind, in the backdrop's pack |

**Order.** [The whole scene first, rough](#whole-scene-first), then the part that spoils it most. Before a part is
merged it is judged over two songs, a pause and idle, and from the side, below and above.

**Limits taken.** About 5 compute entries (2 of them once), the shelf's 1 or 2 net passes, 3 draws, 3 buffers, 2 images
with their copies (at most 8 of the 16) and no new target but the net's. The core needs no change as far as the plan
shows.

**Cost.** At 3840 x 2160 on the operator's card: frost 0.6 ms, sheet 1.0, shafts through it 0.2, chunks 0.4, dust 0.3,
2.5 together at most, and 6.5 for the whole mode with it on: a ceiling, not a target *(lead)*. Low 3D Detail halves the
sheet's steps and the dust.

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

**Music:** as built, in [Ice Passage composition](#ice-passage-composition). The plan of 23 Dec that stood here gave
each effect an instrument of its own. It was never built, contradicts how the mode reacts, and is withdrawn (26 Dec).

**Settings, as built** (26 Dec, read from the defaults): Frost, Freeze Speed, Rime Sparkle, Rime Colour, Ice Sheet, Ice
Chunks, Chunk Rotation, Ice Dust. At 0 Frost, Ice Sheet, Ice Chunks and Ice Dust are not in the program. Planned once
and not built: Sheet Openings, Sheet Thickness, Trapped Light, Chunk Size, Speed, Melt and Break-up, Chill Glow, Ice
Colour.

**Judged** *(lead)*: each part still and in 40 consecutive frames, from the side, below and above.

## Research and isolated proofs

- [~] Before coding, mark up the goal by contribution ([done](#how-the-mock-is-built)). Map [probe and rough
  receiver](N4_d_Receivers.md), [environment](N4_j_Environment.md), [surface field](N6_1_Surface.md), [shell
  optics](N4_g_Optics.md), [shafts](N4_k_Shafts.md) and existing EB stream to it. Record where composition suffices,
  which new primitives remain and their per-tier cost bounds. Test each missing capability in isolation first.
- [~] **Shell frost** ([built, not yet accepted](#shell-frost-as-built)). Grow directional rime in shell-local
  coordinates. Couple crystal density, normals, scatter and sparkle to coverage. Compare zero, partial and full freeze
  in motion across mid-sized and small bubbles. Rotate the view to detect screen-locked growth. Keep unfrozen glass
  transmissive.
- [ ] **Ice sheet.** Build the broken underside and ice-to-water transition in world space. Align caustics,
  light openings and shafts through it. Probe moving light, grazing cuts, edge continuity and the view from
  above. Check camera travel reveals no hard plane boundary or unlit reverse side.

## Shell frost as built

A candidate since 23 Dec, off in every preset. What is accepted and what is open is in the [handover](#handover).
Settings, in the Ice group: Ice, Frost (quiet to loud), Freeze Speed, Rime Sparkle, Rime Colour. `core/extruded_ice.py`
holds how the music moves it, `rendering/gl_programs/extruded_bubble_frost.py` the map and the look,
`tests/test_extruded_bubble_ice.py` its guards.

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

**Measured** (recorded song, offscreen). In a nine-second film of a pair that fuses the whole picture's mean light stays
between 71.5 and 72.2 of 255: no flash. How the scene's light moves with music and at idle was last measured on the
third round's look (at most 0.11 of 255 a frame, 0.01 idle) and not since.

**The other presets.** Ice is off in each, and only the frost's own packs changed when the ice of 23 Dec came back
(26 Dec): every other pack is the same to the byte, so no other preset's picture can differ.

**Cost** at 3840 x 2160: see the [handover](#handover). Making the frost costs under 0.8 ms in most of its frames, 1.4
in the dearest. The open bowls cost nothing that can be measured (26 Dec, view 7 of the orbit, drawn in turn with the
closed ones): the pass of the balls took 2.33 to 2.32 ms and 2.14 to 2.23. Making the whole map at once took 4.9 and 5.1
ms, before it 6.1 and 8.9 on the same busy card: no dearer.

**Short of the mock**, worst first:

1. Nothing stands up out of the glass: no crystal hides another or passes the outline. That is the
   [crystals'](N6_8_Crystals.md) work.
2. The mock's threads of light are brighter and gather to a broad, dazzling net near the wall; ours are thin and of even
   strength.
3. Its rim is thick glass: two lines with light between them that spills a little over the outline. Ours is one hairline
   with streaks inside it, and low on a small fused pair these break into short pieces.
4. Its rime is lighter. The figures are in the [handover](#handover). The mock lights its rime from the front, ours
   hangs in the shade.

## For the builder of the crystals

In `rendering/gl_programs/extruded_bubble_frost.py` unless another file is named.

- **A twig's row** in the buffer `frost_twigs` is two `vec4`, at `2 * (FIRST[level] + y * CELLS[level] + x)`; 16, 32,
  64, 128 and 256 cells a side. The first: where it starts and where it ends, in the map's flat plane. The second: the
  angle it leaves at, the angle it arrives at, when its start freezes, when its end does; `NEVER` (90) there means no
  twig. The way it leaves by has `FRAIL` (four whole turns, so it is the same way) added when an open bowl leaves the
  twig out, the way it arrives by when it stands among many. Its bend is
  `bendAt(a, b, wayOf(leaves) * len, wayOf(arrives) * len, t)`, `len` from a to b, and the place at `t` freezes at
  `mix(starts, ends, t)`. All rows are whole once `frost_step` is 42.
- **From the plane to the bubble:** `world = capWay(p) * own.turn`, with `own = frostSettle(who, away)`. The rows of
  `turn` hold the bubble's turn, mirror and side (it takes the world to the map). `who` and `away`, the way from the
  light, come in the shell's own row (`aAway`; for a formation `aAway0` to `2`).
- **When it is there:** `frostReach(own, world) + acos(dot(world, own.side))` is the bubble's level at that place, in
  radians as the times are. It is frozen when its time is less; the difference is how far the front has gone on since,
  so a splinter's height grows from that. A join lays the same twigs round the way to the other shell, with a level of
  its own (`frostJoin`, and how `frostRime` calls `frostLay`).
- **Onto a fused pair:** the joined skin is only a distance, `sceneClusterDistance` (`scene3d_spheres.py`), and
  `clusterNormal` says which way is up (`extruded_bubble_glass_glsl.py`). Start on the shell's own ball and step along
  the normal by that distance three or four times; in the groove the skin stands outside both balls. Drop a foot whose
  nearest shell is another: the union has swallowed it. This way is worked out, not yet tried.
- **Two traps.** Since the ice of 23 Dec is back (26 Dec) the map's fourth channel says how thick the mat is, no longer
  how far the nearest stem is: what needs that distance works it out for itself, in a map of its own, and leaves the
  film's map as it is. And the film is read with a small wobble, so its line lies that much beside its twig.
- **The rig** is `tools/labs/extruded_bubble_ice_stage.py`: bubbles where one wants them in a real song's water.

## The scene as built, rough

**[~] 26 Dec 2026**, step 2 of [the whole scene first](#whole-scene-first), ninth round (the ceiling; the shafts, the
water round the lumps and the trails follow), not accepted: off in every preset. The operator during the
third: "more ice on surface should be blocking [the sun] and letting the light diffuse through it"; "Surface ice should
be across the whole surface, chunks need more turbulence showing they actually move water, bubbles need more size
variations and microbubble particles spread throughout the scene at different distances. Scene needs to be check from
different orbit angles"; and of the version after that: "The light is uneven, it does not feel like a real scene, most
orbit angles look poor and isolate the light, the objects interfere with each other rather than complimenting them. It
is messy. The surface ice is low quality and low light diffusion quality."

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
- **The lumps** (`extruded_bubble_ice_lumps.py`), up to 72, are melting ice from a grain to nearly the size of the
  bubble that leads, worn round and uneven, so no outline runs straight. They are pale and clear: a piece as small as
  this takes hardly any light away (`PALE`), so it is lighter than the water behind it. The heart is milk, the sides
  show the water, the ridges of the few wide cups and the rim are thin and white, and all of it is brighter toward the
  sun. A quarter turn takes 3 to 7 seconds.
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

**Measured** (26 Dec, ninth round, at 4K, the card at 2,760 to 2,775 MHz, the least fifth of the draws, for other work
ran beside it).

| | With ice | Without | |
| --- | --- | --- | --- |
| The song's scene, all passes, ms | 6.2 | 4.0 | all ice 2.2, limit 2.5 |
| The run of the water and the floes, ms | 3.1 | 2.3 | |
| Shafts, ms | 1.7 | 0.9 | |

- The map takes 2.3 ms once, spread over its steps, at most .33 in a frame; its light 1.9 once, at most .44.
- Over 235: .2 to 1.6 % of the picture. By fifths of the surface, in three views at two moments, it is as bright as f6
  within 3 of 255.
- Strobe, a film of 8 s at 30 pictures a second from 20 s, without bubbles: an area of a hundredth changes by at most
  11 % in a tenth of a second, none over a fifth. 4 of 69,120 points of the ceiling turn more than twice a second, at
  most 2.12 times. With bubbles, lumps and music (8 s from 24 s) the ceiling's areas stay at 11 %; .04 % of its points,
  which now have bubbles and grains passing before them, turn more than twice, at most 2.88 times.
- With the ice off all 82 programs and 12 presets are the same as on the main branch.

**The light of the floes is closed (operator, 26 Dec):** it is extremely important to them and is not to be ruined.
Nobody changes how the floes are lit, by the sun or elsewhere, without their word: not to come nearer to the mock, not
for more contrast, not for speed. Where the list below names pale, hazy or flat floes, that is a remark and not a task.

**No part of the ice is worked on by itself any more** (operator, 26 Dec): what follows is a list of remarks. A point is
taken up only where it spoils the finished [preset](#ice-passage-composition) as a whole.

**Open, worst first.** Round the sun the floes are pale and hazy; the mock's stay dark with hard white lines, and have
deep water between them. The far floes under the sun are flat, faint patches. The mock's floes are cut finer, with
thinner edges that glow. The strongest glints on the water are still flat, like scraps of paper. Some floes' lines are a
little like a web, and one end at the left at 28 s has upright stripes. Edges are ragged by a pixel at 1080. The shafts
begin under the ceiling and not at the openings by the sun. The lumps carry their net at one strength all over; a trail
that passes before another lump lies on that one's face. Under the whole-scene upscale neither the lumps' nor the floes'
own motion is told to it, so both may smear with DLSS or FSR (read by the code's auditor, not seen). One lump grows a
stretched, glassy neck (back view at 28 s, 1470-1540 x 760-835). Two values go to the card and nobody reads them:
`SHEET_DEEP` in `ice_sheet` and the snow in the light map's last channel. Break-up and the preset are still to come.

## Demonstration 7 · Ice chunks below the surface

### Lumps, not shards

**The operator, 25 Dec 2026:** the chunks below the surface (not the surface itself) differ from the mock: no
piercing shards but dissolving chunks of varied size and uneven shape, turning slowly while they move in their
direction; the turning can be switched off in the Studio. This stands above the mock for everything that
drifts under the sheet: its nine long crystals and its two spiky clumps, at (697,155) and (640,777). The sheet itself,
with its broken floes, stays as the mock shows it. From the mock the lumps keep their light, their glassiness and their
trails.

**The operator, 26 Dec 2026:** "And the Ice Lumps need a sense of travelling in the water around them, not to simply
exist."

- [~] In motion one sees where each larger lump came from and where it is going: it goes with the bubbles' stream at a
      pace of its own by its size, sways a little, turns slowly, and leaves fine bubbles, dust and thin streaks behind
      it along the way it really went. Built 26 Dec, not yet seen by the operator.

How it is built *(lead, 25 Dec)*:

- **Shape.** An uneven lump with worn edges, no point anywhere, at most about 1.6 times as long as wide; no two
  neighbours alike. The stones' cut ball was tried for it and dropped: its flat faces read as chips of stone, so a lump
  has a shape of its own and Waveform's stones are untouched.
- **Size.** Many small ones and few large, fixed by the lump's number (`lumpLarge`); there is no setting for it. None
  grows by coming near the eye ([no near bubble](#how-the-mock-is-built) holds here too).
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

Proved in this order, each alone before the next:

- [ ] One lump, still, about 300 pixels across, in the scene's light, beside two or three photographs of melting ice
  under water that the builder collects (outside Git): shape and material.
- [ ] The same lump at eight points of its way, whole to gone, then in 40 neighbouring frames: no step, no pop.
- [ ] Forty-eight on the stream with bubbles before and behind them, turning and with Chunk Rotation at 0, with the
  stream reversed, and the slider moved while they turn.
- [ ] The break-up, last.

### The work


- [ ] Trace `widgets/spotify_visualizer/extruded_bubble_simulation.py`, `extruded_bubble_frame_runtime.py`,
  `extruded_bubble_drift.py` and `core/visualizer_engine/extruded_bubble_native_schema.py`. Bind thin volumes to the
  same diagonal stream as the bubbles. The chunks, fragments and dust are a population of the core's, moved by compute
  entries on the drift's logical steps as the beads are; the Python simulation gains no chunk loop, only the few numbers
  that drive them (the fracture's onset among them). Keep stable seeds, identity, bounded populations, one logical step
  and a single fracture per parent. Preserve existing bubble, particle and wake behaviour.
- [ ] Show the [lumps](#lumps-not-shards) with slight translucency and an independently switchable subtle chill glow
  over bright and dark backgrounds. Inspect real shape bounds, edges, shell occlusion and lighting through the camera's
  orbit. Reject points, blades, screen-aligned pieces and incorrect depth ordering.
- [ ] Break a moving chunk into visible fragments with inherited travel, separation and particle shedding.
  Trail ice dust and microbubbles. Reverse the flow, overlap and recycle chunks. Track birth, decay and
  retirement under varied presentation rates, repeated frames, silence, bursts, capacity, resize and replay.
  Reject double fractures, detached wakes, abrupt replacement and stale dust.
- [ ] Exercise EB Studio shape variation, transmission, glow, fragmentation and shedding with separate
  drift and fracture response. Prove the entire break-up sequence in the same EB ice preset. Check off-state
  costs, frame-to-frame motion and the existing temporal fidelity gates in the EB harnesses below.

## Integration and judgement

- [ ] Assemble through `rendering/native/extruded_bubble_program.py`, its shader/value owners and the EB simulation and
  drift path. Expose every effect through typed EB Studio controls, including freeze speed and amount (the side is the
  light's to say), chunk count, size, independent reactivity and Stream Speed-style speed. Verify existing bodies
  respond and timing survives changing presentation. Use `eb_core_check.py` and `eb_stream_check.py`.
- [ ] Compare incremental costs per contribution and combined peaks. Use [shared
  proof](README.md#shared-proof-for-primitive-sheets) and author a new whole-scene ice preset. Judge 4K stills beside
  the mock, including crops of crystals, wakes, broken sheet, caustics and shafts; the lumps are judged by [the
  operator's words](#lumps-not-shards) instead. Compare four sides, above, below and travelled positions plus showcase
  WebPs over bright and dark wallpaper. Record each shortfall and iterate to parity or better. A remaining gap stays
  explicit for lead review, even after the best achievable attempt.

## Ice Passage composition

**The order (operator, 26 Dec):** bring the ice into a proper preset, audit it as a whole until it is as appealing as we
can get it, with motion and reactivity in all the right places. The scene of that evening (`20261226_finer_branches`)
was to them not perfect and the right direction.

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
- **Not in it yet:** standing crystals; the chunks' break-up is in [what comes
  next](#what-comes-next-on-top-of-the-checkpoint).

#### What comes next, on top of the checkpoint

The operator (26 Dec, evening) had seen round two: generally good, into main as a checkpoint, and refined from there,
not danced over. Their list, in the order it is worked:

**The ice ends with the drift, the growth and the dissolve** (operator, 27 Dec: "let it finish what it's done now, merge
it in and correct any real problems or blatant performance issues, otherwise cap it"). Every other open box of this page
is [deferred](../../../Future_Work.md#primitives-after-the-ice-deferred-27-dec-2026) and scheduled nowhere.

*What a preset can do, the Studio can do* (operator, 26 Dec): nothing below is fixed up inside this preset. Each part
gets its control, works live and in every preset, and the preset only holds the values.

- [x] **The hitch** (26 Dec): a step in which a bubble sets out costs no more than with round one's order (*Cost*
      below). The choice of a place is the same to the bit, written out and held against what a step keeps; the first
      water is chosen over several steps. Night Water and Kelp make the same bubbles to the bit as before the ice's
      order.
- [x] **Tails and microbubbles, side by side** (26 Dec; pictures and films:
      `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_ice_tails_and_microbubbles/`).
- [~] **Microbubbles are in, and the usual wake trails, at 25 % opacity** (operator, 26 Dec, after the comparison: the
      microbubbles make the preset look much better; the trails are mixed, "I'd put them on at 15% opacity"; and "Give
      it that slider!". Then 25 %, once the soft tails were back beside them; they tune it further in the Studio).
      Pictures and film, at .15:
      `.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_microbubbles_and_trails/`.
      - *Microbubbles:* the thin strings of the comparison (Bead Chains 2 to 3, Bead Size 1.3, Bead Scatter .08, Stream
        Wander .4).
      - *Trails:* the usual ones, Wake Trails .4, with a setting of their own, Trail Opacity (`trail_opacity`, 1 by
        default, .25 here), under Wake Trails in the Studio. It acts on the sheet of water and its strands, never on the
        beads in them. Wake Trails keeps its part in the strength.
      - *Soft tails, beside them:* the scene's soft tail had been taken out for the wake trails; nobody had asked for
        that, and it is back, a draw of its own (`soft_tails`, packs `eb_soft_tails`) with a slider of its own, Soft
        Tails, under Trail Opacity: 0 in every other preset and then not in the program, .65 here, which gives as many
        bubbles a tail, and as strong a one, as before. It hangs neither on Wake Trails nor on Ice Dust. Pictures and
        film of each alone and both:
        `.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_soft_tail_beside_trails/`.
      - *How the trails show:* at .15 only the leader's and a long one now and then show, as fine lines; a small
        bubble's shows from about .35 (the picture beside it). The value is the operator's.
      - *Strings and floes:* two causes. The string that crossed the floes in the picture was not among them: it passed
        three units before the eye, its beads up to 80 pixels wide. Eight far ones did rise into the ice. In a scene
        with floes a string now fades from height 3 and is gone at 6, where the floes end; in the whole ice scene it
        also fades from 6 units before the eye to 3, as the lumps do.
      - *Beads near the eye* are held small in the ice scene (`uBeadsUnderIce`, `beadHeld`), a string's and a trail's.
        The ring left of the leader was a bead in its own trail, so that also settles Bead Size 1.3 inside the trails.
      - *Cost at 4K:* 6.65 to 6.69 ms (6.63 to 6.66 before), and 6.6 with main's cuts of ABI 96; the soft tails beside
        them take .06 ms more. Every other preset is the same to the bit.
- [~] **Everything follows the drift controls** (built 27 Dec; films of before and after:
      `.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_drift_growth_dissolve/`).
      - *The control:* Ice Chunk Drift (`drift_ice`) in Population Drift, beside the other shares, -1 to 2, 1 by
        default. It moves the lumps, their dust and troughs and the finest free bubbles of Ice Dust. The large lumps
        are carried a little less, and each keeps the small sway of its own.
      - *How:* none of these is stored, so no place of theirs could be summed. All kinds of Drift are a few functions of
        the time that a body mixes by its phase, so the simulation sums those once for all (`DriftCourse` in
        `extruded_bubble_drift.py`), kept against how far the stream has come, as far back as the slowest lump travels.
        A lump asks it for now and for when it set out, a grain of its dust for when it was shed. The record carries it
        as `ice_course`; the shader has the same (`DRIFT_COURSE_GLSL`), so where a lump was a frame ago comes from the
        same rows with that frame's `ice_drift`.
      - *No side runs empty:* under Left, Right, Diagonal and the two swirls a lump sets out as far up the way, or as
        much nearer to the axis, as Drift will take it in half its time.
      - *Behind a bubble:* dust and soft tail lay straight down the stream and pointed another way than the wake trail
        as soon as Drift was up. They now lie along the way Drift took the bubble (`leans`).
      - *Left as it is:* the strings of beads have their own share, Free Microbubble Drift, which is 0 in every preset
        that never raised it, this one too. With Drift high they go straight on while all else drifts.
      - *Cost:* none to be measured at 4K. Other presets are the same to the bit. A step of the simulation takes 1.07
        ms for .90 (mean of 5456, with growth and dissolve; the slowest hundredth 2.4 for 1.9).
- [~] **The ice grows as a bubble travels** (built 27 Dec; film and stills in the same folder).
      - *The control:* Grows On The Way (`frost_grows`), on the Ice page under Frost, from 0 (every bubble arrives as
        frozen as the rest, the default) to 1 (it sets out as bare glass); .85 here.
      - *How:* `IceClock.shells` gives a fourth number a bubble: how far it has frozen, by the way it has come down the
        stream. It is whole after .6 of the way it had before it, at any speed of the stream, and it never thaws by
        this. Freeze Speed scales it. A bubble that is there from the first is as old as its place. The front of its
        frost comes on by that number (`frostSettle`), so the same twigs grow on; the level itself is not scaled, for
        below .04 the bowl would come at once. A join has no more ice than the younger of its two shells.
      - *The music's part* is as it was: how much a passage opens, the surges with each hit, drawing back in quiet.
      - *Left as it is:* a bubble that is still bare sheds as much ice dust as a frozen one.
      - *Cost:* none to be measured. Other presets are the same to the bit.
- [~] **A bubble dissolves from its least frozen point when it meets the surface** (built 27 Dec; films and stills in
      the same folder).
      - *The control:* Dissolve At The Surface (`dissolve`), in Water & Glass under Glass, off by default and on here.
        It works in every scene with a Sunlit Surface; [Box 13](../VisualImprovements.md#the-boxes) is about the others.
      - *How:* the simulation says how much of a bubble is gone (`dissolved`), which is what its fade was, so when it
        leaves and how long it takes are as before. The glass's row carries it in its opacity (`surface_opacity`), and
        the glass cuts itself there (`DISSOLVE_GLSL`), with a wet edge. Bare glass goes from its top down. Frosted glass
        starts where it is least frozen, at the side of the surface and the sun; its bowl follows over the whole time,
        and the deepest ice is last (`_THAWS`). One that froze little goes nearly as bare glass does. A formation has
        one edge.
      - *Left as it is:* fading in, popping, and leaving at a side keep the even fade. In this preset most bubbles, the
        one that leads among them, leave at the right side, so few dissolve in sight.
      - *Cost:* none to be measured. Of 24 pictures of the other presets 22 are the same to the bit; in Night Water's
        two at most 0.0014 % of the pixels differ, by one step of 255: the glass's text is new for all, and the driver
        rounds it otherwise.
- [ ] **Lumps fall apart as they travel,** with settings in the Studio for how much and how often. *As built:* they wear
      away and shrink, none breaks, and there is no setting. Pieces are lumps by the same rule, never splinters; they
      inherit the travel and shed dust.
- [~] **The bubble that leads can be switched off** (built 27 Dec; operator: "Leading bubble absolutely needs be turn
      offable at least"). *The control:* One Bubble Leads (`leader`), in the Studio's Bubbles panel. It is on by
      default, which changes nothing where no bubble could lead: it needs Ice, Scene as the emission geometry (greyed
      with that reason otherwise) and a sheet or lumps. Off, bubbles come as in a scene without ice, and none keeps
      clear of another's way or of the lumps. Switched while bubbles are under way, each goes on as it is; only the next
      ones follow the switch (`ice_leads`). How wide a bubble near the eye may be seen does not go by the switch
      (`ice_ordered`), or it would jump. *Deferred:* its size (`LEADS`) has no control.
- [ ] **Atmosphere works over its whole length on frosted bubbles** (found by the lead, 26 Dec). *As built:* frost needs
      the clear glass, and the clear glass is only whole from an Atmosphere of .4 (`EB_CLEAR_WHOLE`), so with Frost on
      everything below that draws the same (`glass_atmosphere`). Its tooltip says so since 26 Dec. *Wanted:* which glass
      is drawn and how much the water dims and veils it are two numbers, so the slider does what it says from 0 on. Ice
      Passage stands at .5 and looks as it does; every preset without frost stays the same to the bit.
- [ ] **Bubbles that turn as they move, optional** (the operator asked on 26 Dec whether they should, and at what cost;
      behind all of the above, which it must not hold up). *As built:* each bubble has a turn of its own for its ice,
      drawn once and kept for life (`frostSettle`), and its ice stays over the bottom and up the side opposite the sun
      (`away_from_light`). So a turn that changes with time asks for one more angle a bubble and no new pass; the cost
      is to be measured. *Decided (operator, 26 Dec):* a slight, slow turn about the upright axis, without rocking. They
      would like a full tumble, but doubt that the ice could thaw and freeze in time to be believed, so not for now. A
      setting of its own, 0 in every other preset, where clear glass hardly shows it.

- [~] **The preset: Ice Passage, slot 13** (26 Dec, round two; in main as a checkpoint the operator calls generally
  good), made of values. It began from the test look (`.artifacts/handover/ice_tools/ice_passage.json`, local). Haze
  stays 0 and Light Rays at .05 to .25: more of either whitens the surface. Round two changed only how many bubbles
  there are and how large (Large Bubbles 14 to 19, Mid Bubbles 28 to 50, Large Size 1.8, Small Size 1.25, Size Variety
  1); every strength of a reaction is round one's.
  - *One bubble leads* in 89 % of 153 moments of three songs (round one 73 %), the next one 2.9 times smaller (median).
    Between the leader and the tiny ones there are now middle sizes: 3.9 of 30 to 55 pixels in the picture (2.3).
  - *What the music shows,* on recorded songs, rest to loud: the stream .23 to 1.71 of its pace; a large bubble .54 to
    1.39 of its size, a small one .67 to 1.63; the shafts .05 to .18; the ice from bare to about two thirds of its range
    within some 8 s, and slowly back after the player stops. *Not to be seen:* Particles (.03 to .12), and the number of
    bubbles, which follows the passage only over tens of seconds since they live long. Once it plays, a soft song and a
    loud one lie close together, for the level is evened out: the plain steps are silence, the song's start and the
    stop.
  - *Strobe,* the loudest 10 s at 30 pictures a second, home and toward the sun: an area of a hundredth turns by more
    than a fifth at most four times in the ten seconds, always where the bubble that leads swells on a beat; the ceiling
    changes by at most 10 %.
  - *Cost* at 4K, 2,775 MHz: 6.05 ms with ice, 4.37 without, so all ice 1.7 (limit 2.5). A step of the simulation, over
    one song in the app's own tick: .9 ms in the middle, 2.2 at the 99th of a hundred, 3.6 at the most, and 4.8 the
    first one; with round one's order 1.3, 1.7, 3.6 and 13. Round two had it at 7.6 and 32 before. The step runs on the
    engine worker's own logical thread, so no picture waits for it, but one that takes long is a step the bubbles stand
    still.
  - *Short, worst first:* toward the sun bubbles and lumps still pass before one another for some seconds, since places
    are chosen for the home view alone; there two that lead can be in sight at once; for a few seconds between two
    leaders (home, 12 s) none is much larger than the rest. The water is paler and the shafts softer than the mock's.
  - *Pictures:* `.artifacts/evidence/visualizers/extruded_bubble/ice/20261226_ice_passage_two/`, `1_beside.png` first.
- [~] **Nothing large stands in anything else,** as the home view sees it. Two causes lay behind it. Some large bubbles
  were one body: they set out side by side with the room they need at rest, and the first loud beat fused them. The
  others, and the lump that rode on a bubble, only covered each other in the picture, two to eight units apart in the
  water, and went on together at nearly one pace. Night Water does nothing about it (clear glass may overlap); the shelf
  refuses such places. The ice scene now does its own (`_led_place`, `_led_rooms`): each bubble takes the roomiest of
  fourteen places, by how large it and all others, lumps too, are seen on their whole way at their fullest, or waits.
  `LumpsUnderWay` is the lumps' path on the CPU, held to the shader's by a drawn test. The first water, a hundred
  choices, is chosen over some fifteen steps (a sixth of a second, `_LED_FILL`), the one that leads first. What is much
  smaller may still pass before or behind a large one. Fused pairs of large ones: none in 153 moments (.24 a moment
  before); a bubble and a lump before one another .12 a moment, by a stricter measure than round one's .88.
- [~] **A bubble's trail is its dust over a soft tail, with the usual wake trail faintly beside them.** The soft tail is
  drawn from the wake trail's text without walls (`extruded_bubble_soft_tail`): brightest at the bubble, soon gone. Two
  in five of a trail's grains are the finest and stay in its first third, so it is finer and denser at the head. Dust
  and soft tail lie straight down the stream; the wake trail follows the way its bubble came, sway and drifting water
  with it. The soft tail's fine lines are a pixel wide at any size, so behind a large bubble they were scratches: only
  narrow tails keep them.
- [~] **A trail is as long as its lump is large:** 9.2 of its half widths. Before, every lump had 2.4 units of trail and
  some more for its size, so a tiny one dragged a loose worm of dust. As a lump wears away its trail ends sooner and is
  gone before it is. A tiny bubble's trail is shorter in the same way.
- [~] **A bubble that comes near is held small whole,** in the ice scene: its tail and beads with it, and a fused one by
  its largest body. By a small first body the large one outgrew the hold on a beat, and the lens let it vanish until the
  next.
  - [ ] The [shelf](N6_7_Mesh.md)'s presets still hold a fused one by its first body and leave tails at full width (read
    in `_held_small`, not seen there). Look at Kelp near the eye before taking the ice's rule over.
- [~] Fill the picture by number and by spread in the middle distance. No value of this preset may bring a bubble near
  the eye; the mock's corner bubble is an example of one bubble's look, never of its place or size (operator, 23 Dec).
- [~] Match the [operator target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png)
  first with Camera Position, Sunlit Surface, Depth Colour, Haze, Light Rays and the existing diagonal
  Stream Source → End. Tune Clarity, Rim Glow, Bead/Wake Size and Wake Trails before adding ice.
- [ ] In `extruded_bubble_program.py` align the new sheet openings to the underwater light, grade shell-local
  frost against transparent glass and carry the lumps through the lit stream. Suppress chunk births
  and watch the last fragments and dust clear. Disable the sheet and shell contributions independently,
  then compare all ice disabled with the original EB frame. Keep the full target in view during the final orbit.
