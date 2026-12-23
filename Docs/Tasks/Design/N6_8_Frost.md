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
| Rime from one side, feathered edges, clear glass beyond; bubbles from all but clear to frozen all round in cells (1346,793) | Clear glass (Atmosphere) | **Frost map**: once, when the ice settles, a compute entry grows six-armed crystals and a fibrous mat over half a sphere (its other half the same, opposite; 2048 square, with smaller copies) and stores for each place how far the nearest branch is and *when* it gets there. A shell reads it through a turn of its own, with an amount round the music's level and an edge of its own *(lead)*, about the world's freeze direction, so more frost is crystals growing along their arms, never a mask sliding, and no two neighbours show the same crystals. The far wall's frost shows through the clear side; its crystals stand past the outline |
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

**Near glass** *(lead)*. The mock's near bubble is about 1500 pixels across in a picture 3840 wide, so the map is proven
at 1:1 on that bubble first. A whole sphere on 2048 texels would be 1.3 pixels a texel there; half a sphere is 0.9, and
the branches are stored as distances, which stay sharp when a texel is enlarged.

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
  in motion across near and small bubbles. Rotate the view to detect screen-locked growth. Keep unfrozen glass
  transmissive.
- [ ] **Ice sheet.** Build the broken underside and ice-to-water transition in world space. Align caustics,
  light openings and shafts through it. Probe moving light, grazing cuts, edge continuity and the view from
  above. Check camera travel reveals no hard plane boundary or unlit reverse side.

## Shell frost as built

A candidate since 23 Dec, off in every preset. Settings, in the Ice group: Ice, Frost (quiet to loud), Freeze Direction
(two rows in the Studio), Freeze Speed, Rime Sparkle, Rime Colour. `core/extruded_ice.py` holds how the music moves it,
`rendering/gl_programs/extruded_bubble_frost.py` the map and the look, `tests/test_extruded_bubble_ice.py` its guards.

- **The map** (2048 square, two smaller copies) is drawn once when the ice goes on: stars with six arms, needles that
  fork, a mat of fibres, veils, and the seams of a net. Lines are stored as distances, so they stay sharp on a bubble
  1800 pixels across.
- **Each bubble** has its own turn of the map, side, amount and edge. About one in four is clear ice in plates.
- **Threads of light** gather in the clear glass across from the sun: the net's seams on the far wall, read three times
  for their coloured edges. The smooth glass's own glints and smudges give way to them and to the rime, Lit Glass's too.
- **Near the eye** the lens rule of 14 Nov fades out a bubble over about 40 % of the picture's height. The mock's near
  bubble covers about 60 %, so `frosted_vertex` lifts the rule for iced glass, and only there.
- **DLSS and FSR** need no word of it: the glass is drawn after them, at the card's own size.

**Measured** (recorded songs, offscreen). Growth on a loud song: 0 to 0.56 in 8 s, 0.62 at most, back to 0.06 within 16
s of its end. Over 40 frames at 60 a second the near bubble's mean light moves at most 1.1 of 255 a frame while it grows
fastest, the whole scene's 0.18, idle's 0.01. The least light over 28 s into a pause is the same with and without ice.
Presets 1 to 10 and 12 draw the same pixels as before (22 of 22 pictures).

**Cost** at 3840 x 2160, the card shared and its clock moving, so read against the shafts' pass, which the ice does not
touch: about 0.2 ms more in a song's own scene, 0.3 with nine mid-sized bubbles, 1.2 to 1.5 for one near bubble that is
not drawn at all without ice. The map takes 13 to 22 ms, once: one late frame when the ice is switched on.

**Short of the mock**, worst first:

1. Mid-sized rime is a porous crust with a crumbled edge. The mock's is of long fibres, and its edge runs out in roots.
2. The near mat lies in separate pale patches with many small stars. The mock's is closed and streams one way, with a
   few large feathers at its edge.
3. The net of threads is wide-meshed and even. The mock's is finer, with bright knots, and lights the glass round it.
4. Small bubbles frozen all round still look a little like planets, and young rime comes in blotches, not needles.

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

- [ ] Match the [operator target](../../../references/EB%20Ice%20Primitives%20Goal%20Preset%20Mock.png)
  first with Camera Position, Sunlit Surface, Depth Colour, Haze, Light Rays and the existing diagonal
  Stream Source → End. Tune Clarity, Rim Glow, Bead/Wake Size and Wake Trails before adding ice.
- [ ] In `extruded_bubble_program.py` align the new sheet openings to the underwater light, grade shell-local
  frost against transparent glass and carry fractured facets through the lit stream. Suppress chunk births
  and watch the last fragments and dust clear. Disable the sheet and shell contributions independently,
  then compare all ice disabled with the original EB frame. Keep the full target in view during the final orbit.
