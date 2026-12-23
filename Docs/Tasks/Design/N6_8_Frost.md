# N6.8 · Extruded Bubble frost and ice

## Summary

The checklist for Extruded Bubble frost and ice, the step 10 exit review. Ice belongs to Extruded Bubble only and
ordinary Bubble stays untouched. It starts with isolated proofs for shell frost and the broken ice sheet, then faceted
chunks and fracture, then assembly and a whole-scene Ice Passage preset judged against the operator's mock, with any
remaining gap kept explicit.

## Index

- [Scope and status](#scope-and-status)
- [How the mock is built](#how-the-mock-is-built)
- [Research and isolated proofs](#research-and-isolated-proofs)
- [Shell frost as built](#shell-frost-as-built)
- [Demonstration 7 · Faceted chunks and fracture](#demonstration-7--faceted-chunks-and-fracture)
- [Integration and judgement](#integration-and-judgement)
- [Ice Passage composition](#ice-passage-composition)

## Scope and status

**Step 10 exit review and demonstration 7.** Ice chunks, fragments and their wakes belong exclusively to **Extruded
Bubble**. Use the operator's [existing EB ice
mock](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png) (local, outside Git), the [whole-scene
target](../../Reference/Extruded_Bubble/Target.md) and the [art
direction](../../Reference/Primitives.md#n68-frost-and-ice-and-n67-dense-procedural-geometry-design-and-operator-wording).
Keep ordinary Bubble's simulation, shaders, controls and presets untouched by this feature.

**Under way since 23 Dec** (operator: "I just realised we never did the ice primitive and preset for EB! That is a very
valuable goal"), by one builder, after [Canopy Cut's ninth round](N4_h_Shadows.md#canopy-cut-ninth-round). Order: the
mock marked up part by part, then shell frost, then the sheet, then chunks and their break-up, then the preset. What the
live runs of 23 Dec taught holds here too: every part is judged in motion; light has its minimum and is never dimmed to
be brightened again; the ice carries the music (frost creeps and recedes with the passage, a hit cracks a chunk, high
notes sparkle in the rime), with calm between; idle is slow.

[Ice Passage proof preset](ProofPresets.md) · [Visual brief](Mockups.md#frost-and-ice)

## How the mock is built

The builder's plan (23 Dec), accepted by the lead the same day with the changes marked *(lead)*. All of it is in packs
of its own, as Abyssal Lanterns are: with the ice off a scene runs the program, packs and simulation it runs now.

| In the mock | EB has | New |
| --- | --- | --- |
| Deep blue-green water, dark corners, the diagonal stream | Depth Colour, Haze, Stream Source to End, bubble sizes | Nothing: the preset |
| Rime from one side, feathered edges, clear glass beyond; bubbles from all but clear to frozen all round in cells (1346,793) | Clear glass (Atmosphere) | **Frost map**: once, when the ice settles, a compute entry grows six-armed crystals and a fibrous mat over half a sphere (its other half the same, opposite; 2048 square, with smaller copies) and stores for each place how far the nearest branch is and *when* it gets there. A shell reads it through a turn of its own, with an amount round the music's level and an edge of its own *(lead)*, about the world's freeze direction, so more frost is crystals growing along their arms, never a mask sliding, and no two neighbours show the same crystals. The far wall's frost shows through the clear side |
| Threads of light in the glass, with coloured edges | The shelf's traced net of light | The same net read on the far wall, three times for its colours |
| Thick broken sheet, scalloped, full of trapped light, open water and the sun in a gap | Sunlit Surface, its waves, glare and sun | **Sheet map** (once): floes, gaps, the underside's scallops, cracks. One pass follows each ray through that layer in the world, so it has a real underside, thick edges and depth; the light in it is the net at two depths under its skin |
| Rays through the gap, light on the water below it | World shafts | The shafts' march asks the sheet's map what the ice lets through, so every ray starts at a gap |
| Clear faceted chunks, long and blunt, with bright inner cracks | The glass's target, its picture of what lies behind | **Chunks**: a compute entry places up to 48 on the stream from seeds and a clock. Each is a solid of 8 to 14 planes met exactly in the fragment, refracted in and out, edges and cracks lit |
| White, crumbly ones | | The same solid with a rough skin of rime, thicker and opaque |
| A chunk breaking up (not in the mock) | | Its cracks are the cuts: each piece is the solid less its neighbours' sides, so before they part the pieces *are* the chunk, to the pixel. They fly on with its travel, turn, shed dust and melt |
| A trail of ice dust and tiny bubbles behind each | Wake Trails and their beads | **Dust**: grains placed on the path their bubble or chunk came by, thrown aside, glinting as they turn |
| Soft veils of current | Haze's murk | Long faint threads along the stream in the water behind, in the backdrop's pack |

**Order.** Frost, then the sheet with its shafts, then chunks, then their break-up and dust, then the preset. Each is
judged alone over two songs, a pause and idle, and from the side, below and above.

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

**Light on the frost** *(lead)*. As on everything else: the sunlit side bright, hollows in the water's own dark blue,
light through thin rime at the rim. A white film is the likely failure.

**Music.** Always from fixed scales, nothing learned from the song. The passage moves the frost's edge (seconds out,
slower back). A drum hit past a fixed strength cracks one chunk, a harder one a larger; at most one in about a second
and a half, so it stays an event, and the first strong hit is never delayed. Hits between two breaks light the inner
cracks of a few chunks for a moment, so the beat stays readable *(lead)*. High notes light single grains of the rime.
The voice moves the light in the sheet, up from its rest and never under it. The bubbles keep their own reactions.

**Settings**, in one Ice group under its own switch: Frost (quiet to loud), Freeze Direction, Freeze Speed, Rime
Sparkle, Rime Colour *(lead)*; Ice Sheet, Sheet Openings, Sheet Thickness, Trapped Light (quiet to loud, *lead*); Ice
Chunks (quiet to loud), Chunk Size, Chunk Speed (quiet to loud), Chunk Break-up, Chill Glow, Ice Dust; Ice Colour. At 0
(Frost, Ice Sheet, Ice Chunks) a part is not in the program. Each joins the settings with its part.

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

A candidate since 23 Dec, off in every preset. Settings, in the Ice group: Ice, Frost (quiet to loud), Freeze Direction
(two rows in the Studio), Freeze Speed, Rime Sparkle, Rime Colour. `core/extruded_ice.py` holds how the music moves it,
`rendering/gl_programs/extruded_bubble_frost.py` the map and the look, `tests/test_extruded_bubble_ice.py` its guards.

- **Growth.** The first round cut its rime out of noise, and no tuning of that grows. Now a branching tree of twigs is
  worked out once, when the ice goes on, from coarse to fine in five steps (`FROST_GROW`): each twig springs from the
  nearest one a step coarser and carries the time it froze, so no iteration is needed. The map (2048 square over the
  frozen side, laid flat with equal areas, with five smaller copies) keeps for each place when it freezes, how high its
  fibres stand, when the mat reaches it and how dense that is. The music's level is only a threshold on those times:
  every edge at every moment is made of branch tips.
- **Made a part a frame.** All of it at once was one late frame of about 16 ms. `FROST_WORK` shares it out over 42 steps
  (0.7 s), which `IceClock` counts and the record carries as `frost_step`; the frost then comes into sight over 1.2 s. A
  step that no frame drew is made up for by the next. Switched off and on, it is made anew.
- **The rime's look** is measured on the mock's corner bubble: a smooth ground of ice in the water's blue, cloudy and
  thinner in places, and on it few needles with white crests, brightest at its young edge, with six-armed crystals among
  them. A small bubble shows no needle, so its ground is paler.
- **Each bubble** has its own turn of the map, side, amount and edge, with bays and tongues: a cap of a quarter to two
  fifths of the ball, at most about half when it is loudest. One in ten is clear ice in plates, all round: cloudy, its
  seams showing only here and there.
- **Fused bubbles** wear one sheet of rime that runs over all their shells from the side. While two draw together each
  keeps its own rime, which draws back; then the sheet grows over both (`_FUSED`, from how near they are). For this a
  bubble's seed is one of 256 and the formation's row carries its members' seeds in a number that was unused. In the
  groove between two shells the surface turns many times faster than a ball's: nothing finer is drawn there.
- **Threads of light** are light thrown by a rippled sheet: 4096 x 4096 rays, bent a little differently for three
  colours, are counted where they land (`FROST_PHOTONS`). They are fine blue lines with an orange edge and white knots,
  low on the side away from the light and in a small patch under the glare. A small bubble shows only the glow.
- **The glass** under the ice is as light as the water straight behind it and of its colour (`iceBehind`). Far-side rime
  is always paler than that water. In place of the smooth glass's and Lit Glass's own lights it has a thin outline, many
  short streaks in a prism's colours along its wall, a blaze low on the far side, a long white glare close to the
  outline, and up to nine small glints round the rim, a small bubble only the strongest. They run on over the rime.
- **DLSS and FSR** need no word of it: the glass is drawn after them, at the card's own size.
- **The other presets draw with the glass they had** (operator, 23 Dec: "Don't mess with the other presets"). The ice's
  glass is that same text with its changes put in by `frosted_glass`, in packs of its own; there is no second copy. A
  mend for bright specks, which print as a lattice of dots behind clear glass, is among those changes and stays there.

**Measured** (recorded song, offscreen). Over 40 frames at 60 a second the scene's mean light moves at most 0.11 of 255
a frame while music plays, also on one bubble while its rime grows, and 0.01 when idle. Over 28 s of song and pause the
scene runs from 54.5 to 71.4, without ice from 54.7 to 77.0, and swings less from beat to beat (biggest change in a
quarter of a second 4.9 against 7.8). Two bubbles that fuse do so without a flash. The clear glass is 91 to 112 % as
light as the water beside it. The rime's colour on mid-sized bubbles is 83, 131, 159 (the mock's corner bubble 72, 124,
158; its others 83 to 100, 136 to 146, 161 to 176). All 18 guards fail when what they guard is broken; that a rebuilt
store receives only the steps it is due has no test that could see it.

**The other presets.** Presets 1 to 12 at 4, 9 and 14 s of one song, 1280 x 720, the same record on main (b4df0f279) and
on this branch: 36 of 36 pictures the same to the bit, as main is with itself. All 155 packs without frost are main's to
the byte. Their files gained the six ice keys with Ice off; no stored value changed.

**Cost** at 3840 x 2160, with ice and without in turn, frames of the same clock against each other. The ice costs
nothing, it saves: its glass leaves out the smooth glass's own lights. Each frame's least of six to eight runs, since
other work held the card at up to 100 % for much of the time: the whole frame of the song's scene 2.66 ms with ice and
3.04 without, of nine mid-sized bubbles 2.77 and 3.58; the glass alone in the scene 0.56 and 0.85. Making the frost
costs under 0.8 ms in most of its frames, 1.4 in the dearest.

**Short of the mock**, worst first:

1. The mock's threads of light are brighter and gather to a broad, dazzling net near the wall; ours are thin and of even
   strength.
2. Its rim is thick glass: two lines with light between them that spills a little over the outline. Ours is one hairline
   with streaks inside it, and low on a small fused pair these break into short pieces.
3. Its rime is whitest at the top, where the light meets it, and shows relief there. Ours is evenly lit and flatter, and
   pale against the bright surface high in the picture.
4. The sheet over a fused pair is drawn in at the join; when a third shell joins, the sheet changes at once (rare).

## Demonstration 7 · Faceted chunks and fracture

- [ ] Trace `widgets/spotify_visualizer/extruded_bubble_simulation.py`, `extruded_bubble_frame_runtime.py`,
  `extruded_bubble_drift.py` and `core/visualizer_engine/extruded_bubble_native_schema.py`. Bind thin volumes to the
  same diagonal stream as the bubbles. The chunks, fragments and dust are a population of the core's, moved by compute
  entries on the drift's logical steps as the beads are; the Python simulation gains no chunk loop, only the few numbers
  that drive them (the fracture's onset among them). Keep stable seeds, identity, bounded populations, one logical step
  and a single fracture per parent. Preserve existing bubble, particle and wake behaviour.
- [ ] Show irregular silhouettes, refracting facets, slight translucency and independently switchable subtle
  chill glow over bright and dark backgrounds. Inspect real shape bounds, edges, shell occlusion and lighting
  through the camera's orbit. Reject screen-aligned shards and incorrect depth ordering.
- [ ] Break a moving chunk into visible fragments with inherited travel, separation and particle shedding.
  Trail ice dust and microbubbles. Reverse the flow, overlap and recycle chunks. Track birth, decay and
  retirement under varied presentation rates, repeated frames, silence, bursts, capacity, resize and replay.
  Reject double fractures, detached wakes, abrupt replacement and stale dust.
- [ ] Exercise EB Studio shape variation, transmission, glow, fragmentation and shedding with separate
  drift and fracture response. Prove the entire break-up sequence in the same EB ice preset. Check off-state
  costs, frame-to-frame motion and the existing temporal fidelity gates in the EB harnesses below.

## Integration and judgement

- [ ] Assemble through `rendering/native/extruded_bubble_program.py`, its shader/value owners and the EB
  simulation and drift path. Expose every effect through typed EB Studio controls, including freeze direction,
  speed and amount, chunk count, size, independent reactivity and Stream Speed-style speed. Verify existing
  bodies respond and timing survives changing presentation. Use `eb_core_check.py` and `eb_stream_check.py`.
- [ ] Compare incremental costs per contribution and combined peaks. Use [shared
  proof](README.md#shared-proof-for-primitive-sheets) and author a new whole-scene ice preset. Judge 4K stills beside
  the mock, including crops of crystals, refracting facets, wakes, broken sheet, caustics and shafts. Compare four
  sides, above, below and travelled positions plus showcase WebPs over bright and dark wallpaper. Record each shortfall
  and iterate to parity or better. A remaining gap stays explicit for lead review, even after the best achievable
  attempt.

## Ice Passage composition

- [ ] Fill the picture by number and by spread in the middle distance. No value of this preset may bring a bubble near
  the eye; the mock's corner bubble is an example of one bubble's look, never of its place or size (operator, 23 Dec).
- [ ] Match the [operator target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png)
  first with Camera Position, Sunlit Surface, Depth Colour, Haze, Light Rays and the existing diagonal
  Stream Source → End. Tune Clarity, Rim Glow, Bead/Wake Size and Wake Trails before adding ice.
- [ ] In `extruded_bubble_program.py` align the new sheet openings to the underwater light, grade shell-local
  frost against transparent glass and carry fractured facets through the lit stream. Suppress chunk births
  and watch the last fragments and dust clear. Disable the sheet and shell contributions independently,
  then compare all ice disabled with the original EB frame. Keep the full target in view during the final orbit.
