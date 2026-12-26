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
the music (frost creeps and recedes with the passage, a hit cracks a chunk, high notes sparkle in the rime), with calm
between; idle is slow.

[Ice Passage proof preset](ProofPresets.md) · [Visual brief](Mockups.md#frost-and-ice)

## Handover

For a builder who has never seen this work. The first part, frost on the bubbles, is built and sits behind the Ice
switch, off in every preset; nothing else of the ice exists. How it works: [as built](#shell-frost-as-built).

**Accepted by the lead** (the operator has not seen it yet), so leave it alone: each shell keeps its own rime through a
fusing; the join freezes from the contact on and reaches the cap; the frozen side is the one turned from the light;
relief and fronds; the threads of light; the size of the bubbles; how growth moves.

**The round of 24 Dec** took the three points that were open, each at its cause. All three are nearer (`1` beside `1b`
and `3` beside `3b` in the evidence) and none is the mock's equal. The scores are the builder's own, of ten.

- *Film, 6.* The map let the sheet close by a noise, up to .34 radians late: those were the dark holes. It now closes by
  how far the nearest stem is, and a vein is only what stands over the mean of the rime round it. Closed and milky.
  Still short: the veins read as roots or the ribs of a leaf, thicker and denser than the mock's silky strokes and small
  stars (`4`), and broad caps show dark blue blotches.
- *One light, 6.* The glow was a sum of parts that every place had. It now gathers on the wall across from the sun and
  falls from there. From the rim inward, by tenths of the radius, the song's large bubble has 190, 178, 158, 126, 98 and
  55 of 255, the mock 199, 192, 167, 147, 125 and 108. Still short: the brightest tenth starts at 214, the mock's at
  251, and toward the front ours is too dark. Bubbles that turn their cap to the viewer stay blue: the fixed patch of
  the lab's bubble that `pair.py` measures has a median of 116, **darker than before the round** (141; the mock 188).
- *Front, 6.* A line one or two pixels wide on the sheet's own edge, in places, with twigs and tufts leaving it. Still
  short: the mock has more and longer tufts, with bright beads at their tips.

**The round of the three faults** (24 Dec, after that one; not yet accepted). What the auditor saw at normal size, each
at its cause. The scores are the builder's own, of ten, beside the mock.

- *Joins, 6.* The collar was .27 to .33 of the smaller shell wide, two to three times what the operator asked for, and
  was closed early, lit, thickened and given a hard edge by terms of its own. All of those are gone or small: it is the
  sheet's ice, .12 to .20 wide, thinnest where it ends, as wide on the one shell as on the other, and frozen all round.
  The white stroke along the rim in `6_fuse_far` was the same terms on the tongue to the cap. Still short: seen flat on,
  as on the right-hand pair of the song's scene, it is still a fluffy band, and where it meets the outline a wedge stays
  brighter than the rest.
- *Blue liquid, 7.* Dim rime had exactly the hue of the water by the surface (red over blue .31 in both; the mock's dim
  rime .41 to .43 beside water of .08 to .31). Its colour now keeps more of the red, and the lift that light water gives
  it starts at the light such water has. The level top came from the plane that keeps the lit half clear, on which a
  full cap ends; shallow bays now run in from it. That part does little: the longest level stretch of eight bubbles fell
  from .53 of the cap's width to .42, and with the sun straight above (`8`, middle) tops still lie nearly level.
- *Bare bubbles, 6.* At 9.5 s of the song nearly half of the bubbles have the middle of their cap more than 120 degrees
  from the eye: it is on the far wall, which was drawn as a stain of at most .17. The side that freezes is the
  operator's and stays; the far wall's rime is now drawn as rime (`frostFar`). Still short: on bubbles under some 200
  pixels it is an even, dull milk where the mock's is brighter with single strokes.

Three picture rounds were used. The third drew the join too narrow, bare in places, and the join's guard turned red;
that was put right by measuring alone. The pictures in the evidence are a fourth drawing, of that last state.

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
| Leaving out parts to save time | Each saves at most .14 ms on the 24 pairs and would be seen: none left out |

**At 3840 x 2160** (operator's card, 24 Dec, whole frame in ms, the mean of each frame's least; `cost7.py`, output in
the evidence). The states were drawn in turn.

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

**The round of the three faults** was timed on a card that mostly stayed near its idle clocks (630 to 1050 MHz, 62 to 84
W, load 28 to 56 %, next to nobody beside it; only the last three runs reached 1590 to 2760), so plain milliseconds say
nothing there. `cost9.py` therefore sets the glass against the light shafts of the very same frame, which are the same
work in every state. In the song's scene, five runs each in turn, the glass takes .76 of the shafts' time without ice,
.64 with the ice of before and .66 with this round: about .02 ms more at 2760 MHz, less than the spread of single runs.
On 24 fused pairs it takes 2.50, 2.49 and 2.57, single runs from 1.8 to 2.9: about .07 ms more, inside the noise. A
whole frame was not proven again.

By the figures of the round before, in the song's scene the ice costs .1 ms at most, and that round about .01 over the
body. On the 24 pairs it costs .6
to .8, that round no more than the noise over the body. Of the 2.5 ms the ice may cost in all, about 2.4 are left in a
song's scene and 1.7 on the 24 pairs for crystals, sheet and chunks. Whether the scene still meets its bar of 3.04 ms
(what it took without ice on 23 Dec, 2.66 with the ice of then) is **not shown**: without any ice it read 3.5 this time.

**To see it.** `tools/labs/extruded_bubble_ice_stage.py sheet group small levels sun views --out DIR` and
`fuse:both fuse:one fuse:far fuse:third --out DIR [--film]` draw everything but the song's own scene. That one, the pair
beside the mock, the comparison of the other presets with main, the timings and the guards' controls are small scripts
in the evidence folder's `tools/`; each says at its head what it takes, and they expect to lie in the scratch folder
named there (`S`). `look.py` and `round.py` bake and draw everything a round is judged by, `measure.py` sets the light
from rim to front beside the mock's, `cost7.py` times states of the code in turn.
`rig.py OUT --preset-file ice_proof.json --clip 1985_loud1 --at 9.5 --size 3840x2160 --label scene --set
frost=[0.05,0.75]`, then `pair.py OUT NAME 2580,550 3440,1720 330,570 760,1590 1720,1360 2950,1435` with the lab's
`sheet.png` beside it. For the comparison: `git archive --format=zip -o S/main_tree.zip main`, `main_copy.py`,
`against_main.py`.

**Evidence of the three faults' round** (local, `ice/20261224_film_three_faults/` beside the next): `1` beside the mock,
`2` before and now, `3a` to `3c` each fault three times enlarged with the mock's place first, `4` the fuses before and
now, `5` the four ways of fusing, `6` the group, `7` small bubbles, `8` the light from three sides, `9` five views, `10`
the motion page, and what the proofs and timings said. The state before it is main at b97fb45a0.

**Evidence of the round before** (local,
`.artifacts/evidence/visualizers/extruded_bubble/ice/20261224_shell_frost_fifth/`): `1` beside the mock and `1b` the
state before, `2` and `2b` the song's scene now and before, `3` and `4` with their `b` two places three times enlarged
beside the mock, `5` a join before and now, `6` the four ways of fusing, `7` the group, `8` the light from three sides,
`9` five views, `10` sixty bubbles, `11` the motion page, and what the proofs and timings said. The state before the
round is main at 43bb0f9fa, the state before the body d250b5ed8.

**The correction round** (25 Dec, from the parked branch of the round of the whole sheet). Order:

1. Merge main (steady clock, record version 12, core ABI 89); the only conflicts are baked packs, which are baked again.
2. The cost, measured by the lead alone on the card while the merge goes on. The parked round read dearer than main in
   all three turns on a shared card. If it is, that is mended before the look is taken further.
3. A small bubble keeps its drawing within a frame: `frostSmall(span)` takes its size at rest, not the beaten one.
4. Wood grain beside deep bays; more joins with a fern, without the ways that failed (the journal lists them).
5. The film again, the lead's look, the Visual Auditor, merge, then the operator sees it.

*Before it is sent off* (the lead's gate): bakes and pictures some 5 minutes a round, the film 12, the proofs with their
controls once at the end; three picture rounds at most. The everyday check is the ice's own test file and one picture of
the group. What cannot judge: the stored compare of Extruded Bubble, so the other presets are proven by pictures of both
trees, as before. No limit bends the design.

<a id="whole-scene-first"></a>

**What comes next: the whole scene first, rough** (lead, 26 Dec, when the operator asked why the ice takes so long). The
film took some ten drawn rounds while the sheet, the rays through its gap and everything adrift, which make up most of
the mock, had none. The crystals' page had said on 23 December that no film can have the mock's relief, and the film was
polished on. So:

1. The film's correction round is handed in as it stands and merged, off in every preset. It gets no round of its own
   any more.
2. **The whole scene, rough,** in the real mode at 4K: the preset's water, camera, stream and sun from what Extruded
   Bubble has; the [sheet](#research-and-isolated-proofs) with one gap and the shafts that start at it; the
   [lumps](#lumps-not-shards) on the stream, from the stones' body; the film on the bubbles. Each part in its simplest
   form that reads as ice. One picture beside the mock, and a short film, go to the operator at this point, not after.
3. **Then always the part that spoils the whole picture most,** at most two drawn rounds on it before the whole is
   judged again. [Standing crystals](N6_8_Crystals.md) come when the bubbles' frost is that part.
4. The break-up and its dust, then the [preset](#ice-passage-composition).

What a round owes: pictures and the guards of what it touched. The full set (every control, the other presets beside
main, the cost at 4K) is taken once for each part, when it is about to be merged.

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

**When bubbles fuse** *(operator, 23 Dec 2026)*. "For that one at least we need to keep the ice not regrow it. When they
fuse the fuse point should freeze a little bit too and connect to an already frozen part." So each shell keeps its own
rime for life, also when a third joins. The join freezes from the contact on as a narrow, uneven collar, a tenth to a
sixth of the smaller shell across, in 1.5 to 2.5 s at Freeze Speed 1, helped by hits, and reaches the nearest frozen
part. Two born joined come with it grown; with Frost at 0 there is none. This ring alone may lie in the lit half.

**Light on the frost** *(lead)*. Frost in the shade glows: the light reaches it through the clear glass, so it is
lightest at the rim and toward the light, its hollows a middling blue of the water's, never black. A white film is the
likely failure.

**Music.** Always from fixed scales, nothing learned from the song. The passage moves the frost's edge (seconds out,
slower back). A drum hit past a fixed strength cracks one chunk, a harder one a larger; at most one in about a second
and a half, so it stays an event, and the first strong hit is never delayed. Hits between two breaks light a few chunks
from within for a moment, small and soft, so the beat stays readable *(lead)*. High notes light single grains of the
rime. The voice moves the light in the sheet, up from its rest and never under it. The bubbles keep their own reactions.

**Settings**, in one Ice group under its own switch: Frost (quiet to loud), Freeze Speed, Rime Sparkle, Rime Colour
*(lead)*; Ice Sheet, Sheet Openings, Sheet Thickness, Trapped Light (quiet to loud, *lead*); Ice Chunks (quiet to loud),
Chunk Size (smallest to largest), Chunk Speed (quiet to loud), Chunk Melt, Chunk Rotation (0: they do not turn), Chunk
Break-up, Chill Glow, Ice Dust; Ice Colour. At 0 (Frost, Ice Sheet, Ice Chunks) a part is not in the program. Each joins
the settings with its part.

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
  when the sheet closes over it (first along the stems, last midway between them) and how far the nearest stem is. The
  music's level is only a threshold on those times: every edge at every moment is made of branch tips.
- **Made a part a frame.** All of it at once was one late frame of about 16 ms. `FROST_WORK` shares it out over 42 steps
  (0.7 s), which `IceClock` counts and the record carries as `frost_step`; the frost then comes into sight over 1.2 s. A
  step that no frame drew is made up for by the next. Switched off and on, it is made anew.
- **The rime's look.** The operator: "The ice is also a bit low fidelity on the bubbles?" It is a body with veins in it:
  a milky sheet, thickest where it is oldest and at the rim; veins a little lighter than the rime round them, lit on the
  side the light comes from; between the twigs before it a faint breath of the same; and where it ends a thin bright
  line, broken, from which the twigs leave. Dim rime is a grey blue, redder than the water it lies in (`RIME_KEEPS`).
  One light lies over the whole cap (`gathers` in `frostRime`): white on the wall across from the sun, falling to the
  water's blue at the front, never darker than the water behind.
- **Each bubble** has its own turn of the map, amount, bays and tongues, and its middle leans up to fifteen degrees from
  the way straight away from the light. When it is loudest the cap fills its half (`frostReach`); single tongues
  reach up to a fifth of the radius past the middle, none a quarter. One in ten shows faint plates in its rime.
- **On the far wall** (`frostFar`) the same rime of the same map is seen through the clear glass, lit straight by the
  sun: one reading for the ice, one toward the light for its relief, one for its mean. A bubble between the eye and the
  light shows its frost there. A small one shows the milk and few strokes. It ends, uneven, before a wall another shell
  took.
- **Its side for life.** `IceClock.shells` keeps where each bubble's way passes the middle of the water, and
  `away_from_light` takes the side from there. A bubble that passes the light does not drag its frost round itself.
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
third round's look (at most 0.11 of 255 a frame, 0.01 idle) and not since. In the motion page of 24 Dec the rime changes
less from frame to frame than before the round (8.6 of 255 beside 11.0, in the cut round the large pair); its one jump,
after frame 27, is the scene's and there on main with the ice off. All 37 controls, six of them for the three faults,
fail their guard when what it guards is broken, each run from a green start; that a rebuilt store receives only the
steps it is due has no test that could see it.

**The other presets.** Presets 1 to 12 at 4, 9 and 14 s of one song, 1280 x 720, the same record on main (b97fb45a0) and
on the branch of the three faults: 36 of 36 pictures the same to the bit, as main is with itself. Of main's 178 packs
168 are the same to the byte, the other 10 are all the frost's. No preset's file changed; Ice is off in each.

**Cost** at 3840 x 2160: see the [handover](#handover). Making the frost costs under 0.8 ms in most of its frames, 1.4
in the dearest.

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
  twig. Its bend is `bendAt(a, b, wayOf(leaves) * len, wayOf(arrives) * len, t)`, `len` from a to b, and the place at
  `t` freezes at `mix(starts, ends, t)`. All rows are whole once `frost_step` is 42.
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
- **Two traps.** The map's fourth channel is the distance to the nearest stem again, in radians and capped at `GAP`
  (.11). And the film is read with a wobble of up to .004 radians, so its line lies that much beside its twig.
- **The rig** is `tools/labs/extruded_bubble_ice_stage.py`: bubbles where one wants them in a real song's water.

## The scene as built, rough

**[~] 26 Dec 2026**, step 2 of [the whole scene first](#whole-scene-first): the sheet, the rays from its gap and the
lumps, off in every preset and not yet seen by the operator.

- **One body of light** (`extruded_bubble_ice_body.py`) for the floes and the lumps. Ice is clear: in it one sees the
  dark water behind, and light only where something sends it to the eye, a worn facet turned to the sun, a healed crack,
  the rim. So the body is darker and bluer than the water and its light is thin and hard. Two earlier forms, lit from
  outside and glowing all through, read as limestone and as soap.
- **The sheet** (`extruded_bubble_ice_sheet.py`) is one map of 48 by 48 units, 2048 a side, made once in 32 steps of the
  frost's trigger: how far inside a floe, the small worn hollows of its underside, the threads of light between them,
  how deep the floe lies. The floes are long thin plates with cracks and a few open leads between them, at most .62
  units deep, so nothing hangs down. Its gap lies round the light's place; on the side away from the light and past the
  map's edge is open water. The backdrop and the bubbles' cube march each ray through it. Ice Sheet moves the floes'
  edge and nothing is made again. It needs the Sunlit Surface and is not on the shelf.
- **The rays** start at the sheet's gaps and lean the way Light Source to End runs. Without the sheet they hang straight
  down from a fixed light, as they did, and over the kelp they still do: its shade is laid for that.
- **The lumps** (`extruded_bubble_ice_lumps.py`) are up to 72, about a third of them in the picture: a ball worn uneven
  by broad lobes and hollows, no flat face and no point. Nothing is stored: place, size and shape follow from a lump's
  number and the stream's travel. `core.extruded_ice` sums how long they have turned.
- **Their trail** is a second draw on the card with the other specks: 120 grains a lump, tiny bubbles among them and ten
  thin streaks. A grain stands where the lump's own path (`lumpPath`) ran when it was shed and stays there while the
  lump goes on, so the trail is right by construction when the path bends.
- **Controls:** Ice Sheet, Ice Chunks (quiet and loud), Chunk Rotation. A part at nothing is not in the program, and
  hands the core no value: the core refuses one that no pass reads.
- **Cost** at 4K, with and without ice in turn in one run, the card at 600 to 855 MHz: sheet and lumps .15 ms, the
  shafts through it .15, the bubbles' cube .12. The frost has no figure of its own here: a scene with it draws the clear
  glass, which is cheaper than the glass it replaces.
- **Open:** the lumps' and floes' edges are not smoothed; under the whole-scene upscale the lumps' own motion is not
  told to it; break-up, dust and the preset are still to come.

## Demonstration 7 · Ice chunks below the surface

### Lumps, not shards

**The operator, 25 Dec 2026:** "when ice chunks below the surface (not the surface) chunks are done they should differ
from the mock in that they aren't piercing shards but variant size disolving chunks of non-uniform shapes rotating
slowly and moving in the direction. (Rotation optional in Studio)". This stands above the mock for everything that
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
- **Size.** Many small ones and few large, between the two ends of Chunk Size. None grows by coming near the eye
  ([no near bubble](#how-the-mock-is-built) holds here too).
- **Dissolving** goes with the way a lump has come, not with time alone: whole at the stream's source, then its edges
  round off, hollows and thin places open, it shrinks, and it is gone before the stream ends, each at its own point. So
  no lump ever pops in or out, louder music melts it sooner because the stream runs faster, and nothing else has to
  retire it. Chunk Melt says how early; at its lowest they last to the end of the stream.
- **Turning.** Each about an axis of its own, once in 20 to 60 seconds, large ones slowest, never on a beat. Chunk
  Rotation scales it. The angle is summed up step by step, so moving the slider changes the speed and never makes a lump
  jump.
- **Travel** is the bubbles' own stream, Stream Source to End; turning the stream round turns them round.
- **Material.** Milky in the middle, clear where it is thin, brightest at the side toward the sun, light through the
  thin places. Broad soft sheen only: a turning lump must not glint on and off.
- **The music** still loosens one with a strong hit ([Music](#how-the-mock-is-built)), into smaller lumps. The
  operator's words do not touch the break-up; the pieces follow the same rule and are never splinters.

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

- [ ] Fill the picture by number and by spread in the middle distance. No value of this preset may bring a bubble near
  the eye; the mock's corner bubble is an example of one bubble's look, never of its place or size (operator, 23 Dec).
- [ ] Match the [operator target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png)
  first with Camera Position, Sunlit Surface, Depth Colour, Haze, Light Rays and the existing diagonal
  Stream Source → End. Tune Clarity, Rim Glow, Bead/Wake Size and Wake Trails before adding ice.
- [ ] In `extruded_bubble_program.py` align the new sheet openings to the underwater light, grade shell-local
  frost against transparent glass and carry the lumps through the lit stream. Suppress chunk births
  and watch the last fragments and dust clear. Disable the sheet and shell contributions independently,
  then compare all ice disabled with the original EB frame. Keep the full target in view during the final orbit.
