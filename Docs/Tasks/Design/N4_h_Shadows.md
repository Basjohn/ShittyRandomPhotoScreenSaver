# N4.h · Shared directional shadow map

## Summary

Shared directional shadows, built harness first and independent of any mode (landed 21 Dec). Shadow Theatre and Canopy
Cut are built and candidates. Solid things cast through a depth map (a depth-only target, a compare sampler, a pass's
depth bias: ABI 83); see-through things through a light map that keeps how much light gets past them and how high they
stand. Both share one fit of the light. Shadow Theatre (Waveform's strands, see-through) and Canopy Cut (kelp on a
shelf, solid) are the first consumers. How every Waveform preset's ribbons are drawn smooth and as bright as before is
here too ([lines of light](#lines-of-light), 23 Dec).

## Index

- [Scope and status](#scope-and-status)
- [Open steps, in order](#open-steps-in-order)
- [What the pictures ask for](#what-the-pictures-ask-for)
- [Limits and ceiling](#limits-and-ceiling)
- [What is built](#what-is-built)
- [Shadow Theatre](#shadow-theatre)
- [Lines of light](#lines-of-light)
- [Two directional studies](#two-directional-studies)
  - [Canopy Cut, fourth stage](#canopy-cut-fourth-stage)
  - [Canopy Cut, fifth round](#canopy-cut-fifth-round)
  - [Canopy Cut, sixth round](#canopy-cut-sixth-round)
  - [Canopy Cut, seventh round](#canopy-cut-seventh-round)
  - [Canopy Cut, eighth round](#canopy-cut-eighth-round)
  - [Canopy Cut, ninth round](#canopy-cut-ninth-round)

## Scope and status

[Shadow Theatre concept](Mockups.md#shadow-theatre) · [Canopy Cut](Mockups.md#extruded-bubble-studies)

**Harness first**, independent of any mode. Follow [playbook E21](../../Guides/Native_Port_Playbook.md#pb-e21). Sphere
silhouettes and tile shadows remain [N4.l](N4_l_Grid_and_Shadows.md). Extruded Spectrum's cast shadow is its own (strips
on its floor, 22 Dec), not a shadow map.

Sphere's and Exploding Tiles' silhouette shadows cannot be reused for leaf shadows. Counted 17 Dec: Extruded Bubble
already declares all 6 targets a program may hold (`kMaxSceneTargets`, `MAX_TARGETS`), so a shadow target there needs
that limit raised in the same core change. With Kelp it is also at all 48 passes (with Atmosphere at 0) and all 16
storage buffers. Raised in one ABI step (65, 18 Dec), sized for the planned work and not on today's scene: shadows
(about 7 passes and a depth target), N6.1's surface field (about 5 passes, 3 images), N6.3's smoke (about 5 passes, a
half-resolution target, 3 volume images; built on 22 Dec as sheets: 2 draws, 2 compute entries, 2 buffers, no target),
N6.8's frost and chunks (about 4 passes, 2 buffers) and N4.k (1 or 2 passes) take the fullest Extruded Bubble scene to
about 71 passes, 21 buffers, 9 targets and 12 storage images (6 of 9 today). So passes went to 128 (the missing-mesh
mask, one 64-bit word in `mode_program.h`, is now a bit set of the pass limit, `PassMask`), buffers to 32, targets to 12
and storage images to 16; streams stay at 8 (5 used). These are caps: a program pays only for what it declares, and the
per-pass limits (8 compute bindings, 16 samplers) do not move. Its shafts march through world space (`worldShafts`), so
the one shadow map can darken the rays behind the leaves as well as the rocks under them: judge that before any second
occluder is built ([N4.k](N4_k_Shafts.md)).

Decided 17 Dec: Kelp Cathedral does not wait for this map. Its source is a broad opening, so it has a light grid of its
own ([Kelp Habitat](../../Reference/Extruded_Bubble/Kelp_Habitat.md#light-and-water)) that its surfaces and its rays
share. Decided 21 Dec (lead; replaces the 17 Dec line that judged Canopy Cut with that grid): Canopy Cut's sun is narrow
and its leaves have edges, so the grid is tried first, on the plate's own area at 3x, and the depth map is used if the
grid cannot hold an edge. The grid has 160 columns over about 140 degrees, near a degree each.

## Open steps, in order

- [~] **One soft shadow in Shadow Theatre** in place of stacked layers with hard cores (21 Dec). Each sheet used to
  multiply the light left, so every one's outline showed inside the shadow. The map now holds how much of a place is
  covered and by how many sheets apart from it, and the floor makes one shade of them: **Fold Shade** (new control,
  `key_layers`) says how much of its own shade each sheet behind the first adds. A shadow is deepest where the ribbon
  nearly touches and lighter and softer with height, and its softness levels off so a loud passage keeps its shape
  (`lightSheetsLeft`, proven in `shadow_map_check.py`'s `through` round). Three blind audits: the shadow 6.5, then 5.5
  from a stricter eye (its weight too far from the ribbon), then 6 with the light raised from 18 to 27 degrees, better
  in all six frames; then 6 again with a deeper contact, and 7 with nothing rejected once the folds inside became tone
  without edges of their own: the outline is read as wide as the height makes it, the number of sheets over the widest
  disc, and small gaps shut in all round are filled (`CLOSED`). Since then each sheet counts for more near the floor
  (`NEAR_LAYERS`), so the contact is the darkest place, and a thread's gleam blends into its neighbours', which was a
  comb of bright and black lines (`THREADS_BLEND`). Costs 0.27 ms, 0.02 over the shadow's limit, in a frame of 1.60.
  **22 Dec: the light at 36 degrees, Fold Shade 50 %, high cloth paled less (`HIGH_LIGHTER` 0.25).** A shorter throw
  that stays by the ribbon and is dense at the contact: blind, beside the committed look and a darker one, it won all
  six frames and is the one the auditor would ship (`shadow_theatre/20261222_round22`, sets in `20261222_blind22`).
  Left, all taste or enlarged only: broad middles could show more fold tone, a pale lip at the contacts, two true
  openings in the loudest frame, dotted rims. Timing not repeated: the passes are the same.
- [~] **Official cost at 4K** (21 Dec, two rounds in turn at one moment of `human_heavy1`, card at 2.6-2.8 GHz,
  `cost/20261221_shadow_4k`): Shadow Theatre 1.59 ms (limit 2.4), without shadow 1.34 (the shadow is 0.25, at its
  limit), without cloth 1.38, from the side 1.39, preset 1 1.71 (1.98 with cloth), preset 5 1.81. A second moment is in
  the files but not used: the card's clock fell to about 1 GHz under it.
- [~] **DLSS measured on Waveform at 4K, and it does not pay** (operator asked for the check, 21 Dec). Drawn at DLSS
  Quality's input size the whole frame saves 0.67 ms on Shadow Theatre, 0.53 with the reflective floor and 0.54 on
  preset 1 with cloth; DLSS Quality's own evaluate took 0.94 ms the same evening. FSR Quality's is 0.53, so it could net
  at most 0.14 ms before its motion vectors and jitter.
- [~] **The optional reflective floor was over the limit** (3.16 ms against 2.4). Its cost was not the cloth's mirror
  (about 0.2) but the pass that works out reflected light, 1.43 ms, black where cloth stands alone: cloth has a mirror
  image of its own. It is skipped there now (`light_mirrored`), pixel for pixel the same; mist, strands, sparks, a Bead
  or ribbons of light bring it back. Timed after it, two rounds: **1.64 ms**, and Shadow Theatre without it 1.54 to 1.59
  with the raised light (the shadow 0.25 to 0.26; `cost/20261221_shadow_4k_after`).
- [~] **Wide cards lost the ribbon** (21 Dec, stills at the operator's card sizes): seen at a slant it climbed out of
  the top right on every card wider than 16:9. Its slant is a fixed share of the width, so no zoom could help: the view
  now turns back towards the ribbons as the card widens (`wide_card_pose`), nearly all of it to 30 degrees and none from
  the side, so the orbit still goes all the way round, never twice as fast (at 45 degrees a very wide card's ribbons
  still climb up to 1.8 times as far). What the music's motion is sized to turns with it on those cards. Presets seen
  square on keep every pixel. The loudest crests still touch the top of the widest cards.
- [ ] **Close out**. Done 22 Dec: `shadow_map_check.py` on ABI 84 with validation (every round passes), key light tests
  (45), the docs, the operator's card sizes (783x1046 rotated, 979x409, 2285x409, 2294x265, 1993x437: presets 1, 3, 8
  and 9 at a quiet and a loud moment, no ribbon off its card, every shadow attached; `card_sizes/20261222`). Left: the
  casting program's branch sentinel (once the operator settles the look), the Linux module on Linux (on the operator's
  yes), related tests only (operator, 21 Dec: no whole suite).
- [~] **The independent read of the diff** (22 Dec) found seven faults; all are fixed the same day, tested, and leave
  every still from the front as it was (Presets 1 and 3 to the byte, Preset 9 within one step of 255):
  - The floor lift read a ribbon's history by fixed columns, but the history is a ring whose slots turn. It now starts
    at the oldest knot, follows the sliding anchor the drawn curve starts from, and counts the knots about to become
    that end. On loud music the drawn-on end passes its clearance 2 % of the time on Preset 10 (12 % before) and 5 %
    on Preset 8, whose Floor Give caps the lift. 0.017 ms a tick where the history fills the view, 0.07 ms where not.
  - Frozen Past's held offsets read the same ring out of order.
  - A shadow's widest edge was 96 texels, so Shadow Quality and the card's width changed how soft it was (0.97 units on
    an 800 pixel card, 1.63 at 1600). It is 1.63 units everywhere (`SHADOW_SOFTEST`).
  - Light Pools were laid out by the radius of the moment, so every lamp slid as the music grew; the loud end lays them
    out now. Soft Mirror with a quiet spread of 0 stepped in brightness as it left 0.
  - From behind the ribbons Soft Mirror was crisp, and neither the picture nor the columns faded toward the viewer.
  - Light Pools' picture shows ribbons of light, not cloth: right as it is (a lamp is many strands wide), the comment
    was wrong.
- [~] **Canopy Cut** ([study](#two-directional-studies)): built on the depth map, with controls and a preset; third
      stage merged as a candidate and timed at 4K (22 Dec). The fourth stage is open: [what both audits asked
      for](#canopy-cut-fourth-stage).
- [~] **Cloth and Reflection Style on the Waveform presets** (operator, 22 Dec: cloth on 1, 2, 8, and 3 once its
  reflection is right; "either sharp or a clean Gaussian"; "keep all of these as reflection styles selectable in the
  studio", each on at least one preset). Built 22 Dec, passed by the Visual Auditor after four rounds, before and after
  in `.artifacts/evidence/visualizers/waveform_ribbon/reflection_styles/20261222/`; waits for the operator's eye.
  - Cloth: 10 Complete Scene and 8 with their columns (Streaks), 2 with Soft Mirror, 3 with Mirror. 6 keeps its ribbons,
    with Soft Mirror. New: **1 Night Drive** (car-light trails on wet asphalt, Light Pools; the look the operator wants
    more of, with rain later; made Preset 1 on 22 Dec, changing places with Complete Scene) and **11 Aurora Lake**
    (Mirror). 4, 5, 7 and 9 are unchanged.
  - The cloth uses no Key Light there: it lit the bare stone, which was the floor too light in the first round.
  - Cost on the card at 4K, the whole picture, median: 3 from 1.8 to 2.6 ms; 2 from 3.6 to 4.1; Night Drive 4.3, of
    which its pools 0.7. Light Pools was tried on 8 and left: its floor followed the music less than its columns do.
  - Ideas, not promised: a Cloth starting tile in the Studio's materials; colour rows that carry their opacity on one
    line; curve editors using the free height below them.
- [ ] **A crisp mirror on pale stone** (found 22 Dec, Shadow Theatre with Mirror at full strength, which no preset
  uses): a few mirrored edges stop short and are redder than the ribbon's own. Soft Mirror there is clean.
- [~] **The core's limit of 256 fields a mode**: Waveform filled it exactly. 1024 since ABI 84 (built 22 Dec, Windows
  and Linux), held by the layout's own builder too, so a record past it fails where it is written, not where it is
  drawn.
- [~] **Centre In** for pulses and beads (operator, 22 Dec: "Can light (pulses) and beads have a centre in option?"):
  from both ends, meeting and passing through each other. Built 22 Dec: Pulse Direction's fourth way, and Bead Direction
  with the same four. Beads now also run to the card's edge where a ribbon's history ends short of it (slow presets, for
  their first minute). Audited the same day (7/10): it reads at a glance and every bead sits on its ribbon. Its one
  fault was older and is fixed: on slow presets the floor lift counted only a ribbon's recorded history, so a loud swell
  drawn on past it was cut flat at the floor for the first minute. No preset uses it yet; waits for the operator's eye.
- [ ] **Orbit leftovers**: judged moving with music (Auto Orbit at 180, held key, drag), whether the key light reads
  from behind, wide cards, the end-on pinch.

## What the pictures ask for

Read from the plates on 21 Dec, before any code.

- **Shadow Theatre.** The shadow is see-through: light falls between the strands and draws them on the floor, two folds
  one over the other are darker than one, and nothing in it is black. It is sharp where the ribbon nearly touches the
  floor and soft where it is raised, in one shadow. The floor is flat, pale and matte, and nothing falls on the ribbon
  itself. A depth map answers only lit or unlit, so it cannot make this. The light map does: in the light's view each
  strand multiplies what is left of the light and adds how high it stands, and the floor reads it wider the higher the
  caster is. One RGBA16F target with a mip chain holds it (colour: heights added; alpha: light multiplied), which the
  core can already draw.
- **Canopy Cut.** Leaf shadows with edges, wide at the far end, over rock that has its own relief, with moving caustics
  that stay. Casters and receiver are solid and the rock stands in its own light, so this is the depth map's.
- **Both** need the same fit: the light's view laid round what casts and what receives, moved in whole texels so that
  nothing crawls when the camera orbits.

## Limits and ceiling

| Host | Limits it takes | What the host has left | Ceiling at 4K, RTX 4090 |
| --- | --- | --- | --- |
| Waveform | 1 pass (2 with the strays), 1 target, 1 sampler on the floor | about 28 of 128 passes, 6 of 12 targets, 12 of 16 floor samplers | shadow 0.25 ms; the whole mode 2.4 ms, today's dearest preset |
| Extruded Bubble with kelp | 2 passes, 1 target, 2 samplers on the rock (compare, and plain for the blocker's distance): 6 of its 16 | 83 of 128 passes (it uses 45), 5 of 12 targets (10 of 12 with opaque bubbles and FSR) | shadow 0.35 ms; the whole mode 3.9 ms, today's Kelp Soft Focus at its busiest |

Off, neither host has the pass, the target or the sampler.

## What is built

Landed 21 Dec, Vulkan only, both modules at ABI 83. A mode takes the pieces it needs; Waveform uses the light map.

- **The core**: a target may hold a depth alone (`ModeTarget("map", (), size=..., depth=True, allocation="exact")`,
  cleared as its first run of a frame begins), a sampler may compare a depth (`PassSampler(..., compare="less_equal")`
  read by a `sampler2DShadow`: "reference <compare> stored", so `less_equal` is lit) and a pass may bias the depth it
  writes. The reasons it refuses with are the harness's `refusals`.
- **The light's view** (`rendering/native/light_fit.py`): laid round what casts, cut to where it can land. Its texel's
  size takes eight steps a doubling and its corner moves by whole texels, so nothing crawls as the camera
  turns or the bounds breathe. A map read through its levels moves by whole blocks of the coarsest level read
  (`light_block`): by single texels its soft edges crept by 3 % of full light.
- **Laid on a floor** (`fit_light(..., on_floor=True)`, 21 Dec): for a map that shadows a level floor alone. Face-on to
  a low light each texel covers a floor strip 3 to 5 times longer than wide, which showed as teeth along an edge; laid
  on the floor itself the texels are square there. Same map size, teeth gone and single threads readable. Tried first
  and taken out: a wider least blur, and splitting a sheet's pieces where its edges cross.
- **Reading it** (`rendering/gl_programs/light_view_glsl.py`): `LIGHT_DEPTH_GLSL` for solid casters (each tap compared
  at the receiver's own depth there, so a surface needs no pipeline bias; the blocker's distance widens the edge) and
  `LIGHT_THROUGH_GLSL` for see-through ones (light left, and an edge as wide as its caster is high). Past the map's edge
  everything is lit.
- **Proof** (`shadow_map_check.py`, half a minute): against rays cast at the same shapes, under four suns, three
  cameras, two map sizes, one tap and wide: 33 of 18 million lit pixels wrong and 1 of 1 million dark ones; without the
  receiver's slope 16,826 of 325,000 speckle. Six steps of breathing bounds change no pixel; an unsnapped view changes
  thousands.

- [ ] In the first mode that uses each: the cost at 4K against the ceiling above, by map size, and the shadow kept still
  under hand orbit, zoom and Auto Rotate. Caster off, receiver off, then both.
  Keep [Kelp](N6_2_Geometry.md) admission separate.

## Shadow Theatre

The operator's direction (21 Dec): the plate is the bar for the ribbon, the shadow and the camera together, and the
whole shape comes first. Whatever Waveform needs to reach it becomes a control any preset can use, shown in the Studio;
the new preset is its showcase. A very critical Visual Auditor judges every round against the plate, blind and whole
shape first, before the operator sees it, and its score goes with the picture.

**Past the plate (operator, 21 Dec: "From this point the visual audits shouldn't be against the mock but just against
high fidelity/reactivity achievement. You've gotten close enough for that."):** the auditor now judges the frames on
their own. Fidelity: smooth arcs, clean outlines, sheets that layer and shade as cloth, a shadow that belongs to them,
no fault at true pixels. Reaction: quiet, medium and loud passages side by side differ clearly in size, width and light,
and the curves stay curves. The plate is no longer a target for camera, layout or tone.

What the plate turned out to need (built, not accepted yet: `[~]`):

- [~] **Cloth** (Filament Body, Gaps, Sheen): the first ribbon is gauze and the rest close cloth, since two open
  patterns beat in rings. Cloth takes the key light and paints its own glow, and hides what is behind it.
- [~] **Threads on the nearest sheet only** (21 Dec): two close sheets' threads beat in a basket weave. One small pass
  (`ribbon_front`, into `cloth_front`: one number a pixel, one texel without cloth) records which sheet is nearest and
  how solid it is there; a sheet behind it keeps its colour, light and rims and draws its weave evened out
  (`clothThreads`). Tried first and taken out: hiding the sheets behind altogether, by depth (wedges with hard ends
  where two pass through each other) or in a fixed order. Both cured the weave and lost the look: no folds or rims
  showing through, a flat solid ribbon (operator, 21 Dec: "your most recent mocks look worse?").
- [~] **No jagged threads or rims** (operator, 21 Dec: "And the ribbons are jagged"). Stray pixels a 4K frame, counted:
  about 620 before, about 220 now, most of those thin clean lines. The causes:
  - A thread's shading leaned one way up to the middle of the space beside it and the other way from there: one hard
    step along every thread. It now comes back to flat in between.
  - Threads under three pixels apart were drawn sharp until under two; they even out earlier.
  - Light and body fade at an edge at different rates: a rim is far brighter than what it borders and still looks whole
    at half, while the body fading much slower than its light leaves a black fringe over a sheet behind
    (`EDGE_BODY`, `EDGE_LIGHT`). A rim of one pixel vanishes in that fade, so thin rims stand three wide. (Cloth only:
    ribbons of light end as [lines of light](#lines-of-light) do.)
  - A sliver of a fold seen edge-on is shaded at a pixel's middle, outside its own triangle: red specks (it took in both
    rims) and black ones (its slant ran on past 0). `vFacing` is read inside the triangle.
  - The fade at a fold took its distance from how fast the slant changes from pixel to pixel: a different guess in every
    triangle, so the outline frayed. It is now worked out from the curl itself: an arc of radius r seen at a slant s
    stands r s^2 / 2 inside its outline (`foldPixels`). The stray-pixel count no longer judges outlines: it counts the
    half tones of a smooth one too (2964 against 1778 a round, and the smoother is the 2964).
  - A dotted dark line along some rims, at true pixels: a near sheet's fading edge still counted as the nearest one, and
    hid the sheet that evens out what lies behind them both. A sheet more than half gone at a pixel no longer counts
    (`RIBBON_FRONT_FRAGMENT`). Fading its weight in the blend instead changed nothing.
- [~] **No grid in the shadow** (audit of 21 Dec): where two sheets shade one place their thread lines crossed in a fine
  grid. Thread lines are now drawn only where a single sheet shades, read from the light map's own sums
  (`lightThreads`).
- [~] **The ribbon leads, the shadow answers** (two audits called the shadow too heavy): Shadow 0.52 to 0.40, Softness
  0.07 to 0.13, so it is sharp at the waist and visibly softer where the cloth is high.
- [~] **The cloth's shape comes before its light** (operator, 21 Dec: "Your cloth shaping is still extremely poor"): the
  sheets were flat leaves, each turned face-on through its fold and spun over at the waist. They now roll evenly along
  their length, each a step behind the next, so their edges cross and undersides show. A waist is a true knot (a
  sixteenth of the width, its neck round), the sheets fan from it, and every second one may stay open (Open Crossings)
  and up.
- [~] **Curves, never spikes, dents or blocks** (operator, 21 Dec: "We can still react heavily while being smoothly
  curved"). What broke a curve, and what mends it:
  - Too few strips across a curled sheet: its outline hops from strip to strip where it rolls over. In 8 it was all
    corners, in 24 it had bumps of 2 to 4 px every 90 at 4K. Cloth now takes 48 across and 3 along each knot (a tight
    crest is a pixel off with 2), a quarter fewer points than 24 by 8. Ribbons of light bend mostly across: 16 by 4
    instead of 8 by 8, the same number, and a third of a pixel off the curve where it was nearly four.
  - Dark cloth on a floor far above white: half a pixel covered still shows white, so the scene's samples smooth
    nothing. Cloth fades itself out over its last pixels, at its cut edges and where it folds away from the eye
    (`weaveOutline`).
  - "Edge-on" by the eye's own ray is not where the picture draws it edge-on: the axial projection bends the line of
    sight. Judged by the eye, the fade tore slits across open sheets and the lit side changed along a line inside them.
    `pictureSlant` takes the line of sight from the projection itself.
  - Folds stretched to half and one and a half times their length (the old Fold Variety) ran straight in one place and
    spiked in the next. Variety is now in each knot's depth and tightness and each fold's width and rise; lengths differ
    by a tenth. Across an open crossing the folds rise in one round sweep, not level.
  - The music's height does not sharpen anything: from none to twice the loud height, the share of tight bends moved by
    one point in a hundred. Width, height and light may follow the music hard; roll and fold length may not.
- [~] **Folds** (Gather, Open Crossings, Fold Length, Turn, Variety, Lean, Fan, Arch, Waist Sink): sheets draw together
  at waists, fan apart between them, and every second waist comes down to the floor, where the shadow starts.
- [~] **The cloth hears the music as before**: with and without it, presets 1, 6 and 8 answer quiet, medium and loud
  passages with the same light and near the same height; width keeps its proportions, about a third narrower for the
  knots.
- [~] **Key Light may be switched on while drawing**: the program that casts is another one, and the route now rebuilds
  for it before sizing its targets (`program_changed`); before, the first frame failed.
- [~] **Camera** (Look Down, Frame Shift, Perspective): high, with the ribbon in the upper half and the floor below it.
- [~] **The shadow**: threads are solid, so at a slant only the spaces between them close (letting the threads stop more
  light at a slant made every sheet opaque under a low light). The gauze's thread lines go in the light map's spare
  channel and are read sharper than the shadow's own edge, so soft edges keep them.
- [~] **Smooth shadow edges** (operator, 22 Dec: "blocky/smudgy extra around edges"): the light map is read as a smooth
  curve between its cells instead of straight from one to the next. The auditor prefers the new edges (23 Dec).
- [ ] **At the narrow neck the shadow's outline is slightly lumpy** (auditor, 23 Dec; 4K, 20.50 s at 3150, 1010 and
  22.00 s at 3665, 890 of `1985_loud1`).
- [~] **The wide dark neck at the right edge is true** (22.00 s, 1845-1920, 385-430 at 1080p): read with hard edges the
  map shows two ribbons over each other there and one alone right under the ribbon. The read before `65c8caf98` had
  shrunk the neck and lightened that piece. The number of strips changes nothing in it.
- [ ] **Several threaded ribbons cast one brown slab** (auditor, 23 Dec). Lighter and darker bands where they lie over
  one another would make it the ribbons' own shadow.
- [ ] A branch sentinel for the program that casts (`reactivity_store.SENTINELS`, `waveform_ribbon`), captured once the
  preset's look is settled: until then `uncovered_variants` names that program.
- [~] Presets 1 to 8 draw as before: 30 of 32 frames the same, the other two one pixel by one level.
- [~] **VRS is safe here** (21 Dec): it coarsens Waveform's floor alone (2x1), never the cloth. On this shadow, at 4K,
  0.14 % of the pixels change by more than two levels and the most by 17, all along soft edges.

- [~] **The floor reflects the ribbons themselves, as an option** (operator, 21 Dec: "is the light floor optionally
  reflective? Optionally, I don't intend for the showcase preset to have that."). Off in Shadow Theatre. Since 22 Dec it
  is Reflection Style, for cloth and light alike (the [reference](../../Reference/Visualizer_Reference.md) says what
  each does).
  - **What was wrong**: the floor mirrored the ribbons' light alone, so on a pale floor the dark cloth had no reflection
    and its glow, drawn out into a column, was the red patch with a visible end.
  - The ribbons are drawn through the mirrored camera (`cloth_sheets`) and made one picture (`cloth_picture`, at most
    720 rows) that the floor reads. The softness follows the exact height of the ribbons' axis; a map of heights, tried
    first, stepped at its edges.
  - Tried first: blurring the added sheets directly. The nearest sheet's faint fringe painted over what lay behind it in
    steps, so the picture is made before the blur. Bright rims are held back while blurring, or they leave red blots.
- [~] **Pan Up/Down did nothing in Waveform** (found 21 Dec, older than this work): its camera holds the eye's height.
  It slides the picture now, as Frame Shift does (built 21 Dec with the full orbit).
- [~] **A pale floor stepped in faint stripes** (found 21 Dec): the final pass dithered only where glow was added, and a
  pale floor has none, so its slow gradient showed one-level steps with their colours apart. An HDR scene (Waveform,
  Extruded Bubble) is dithered wherever it has light now. Seen gone in the build of 1497b68a3 (18x contrast, before
  and after: `20261221_build84/stripes_before_after.png`).
- [~] **A floor that reflects nothing drew its whole reflection** (found 21 Dec with `native_pass_waste.py`): the
  mirrored view and the reflection pass, all multiplied by Reflectivity 0, were nearly half of Shadow Theatre at 4K (1.4
  of 3.0 ms, rough). Skipped now (`Floor.reflects`), pixel for pixel the same. It and `Recipe.cloth` follow the
  setting's loud end, never the moment, so music passing through a quiet end of 0 resizes no target.
- [~] **Rows of red dots along folds** (operator, 21 Dec: "the ribbons are jagged"; the audits' stair-steps): a cut edge
  lying in a fold's last pixels was a lit rim in some and none in others, and a rim many times brighter than white
  showed whole where a quarter of a pixel held it. Rims fade in a fold's last pixels, and the light painted on cloth
  levels off just above white before its outline fades (`CLOTH_PAINT_CEILING`); its halo keeps the full light.
- **Blind audit of the livelier Shadow Theatre, 21 Dec** (`shadow_theatre/20261221_round14`, before the dots were
  fixed): reaction range 7, cloth shape 6, composition 6, surface 5, shadow 4; four stills ACCEPT WITH FIXES, the two
  loudest REJECT. Its first wish is one coherent soft shadow in place of stacked layers with hard cores.
- **Blind audit, 21 Dec** (`shadow_theatre/20261221_round13`): cloth on a wet night floor ACCEPT; the polished pale
  floor ACCEPT WITH FIXES (it reads the contact line as hard: it is where the cloth touches); six turns of Shadow
  Theatre REJECT, chiefly because an endless ribbon leaves the frame between front and side. The edges it called stepped
  are clean at true pixels but for stray dots along the thinnest folds.

- [ ] Admit the current [Waveform strip](N4_b_Ribbons.md) as caster and the floor as receiver. Preserve floor
  lighting and reflections. Move music-driven geometry while holding the light fixed and verify corresponding
  silhouette travel. Check that floor caching cannot freeze the shadow.
- [ ] Expose participation, direction, reach, colour, opacity, bounded bias, falloff and independent
  emphasis/softness mappings. Verify quiet and accent motion, close overlap and near-flat tilt through
  [Studio, visual and cost review](README.md#shared-proof-for-primitive-sheets).

## Lines of light

- [~] **Lines of light without stairs, as strong as before** (operator, 23 Dec: "The rim light should be restored but
  the smoothness of these ribbons maintained"). Every Waveform preset; threads, rims, folds and free strands. A line
  many times brighter than white is white at half its light too, so a soft edge of the usual kind still comes out as a
  hard step. What it took:
  - **A thread is round in section** (`threadLight`): a Gaussian as wide as the thread and the pixel together, with the
    light a thread of its width has.
  - **An edge is counted in pixels along the bow itself** (`bowOutline`, `ribbonEdges`), not from how fast the numbers
    change from pixel to pixel, which says nothing near a fold. The sheet is drawn a pixel wider on each side for the
    soft foot.
  - **Each colour channel fades by its own brightness** (`lightLeft`). Under white over exactly one pixel; above it from
    further out, the excess first. Faded by the brightest channel alone, a hot orange rim came out thin and deep red.
  - **A rim is as wide on a slope as on the flat** (`RIM_LEAST` along the rows and the columns), a little stronger where
    its edge lies a few pixels behind a fold, and a fold is outlined however far away its edge has gone: those three
    were the light the first smooth version had lost. The light of every preset lies within 2 % of before; rims' peaks
    too, spread evenly along the line instead of in bright and dark pixels.
  - **Free strands** (`strayRound`) ended at a quad's edge where their halo still had a third of its strength: along a
    rim they were a row of dots (Violet Ice).
  - *Judged in motion:* 40 neighbouring frames at 60 a second of Night Drive, Violet Ice and Rain Slick, old over new
    (`.artifacts/evidence/visualizers/waveform/ribbon_rims/strips/`). The old rims' dots hop along the line from frame
    to frame; the new lines neither shimmer nor crawl.
  - *Tests:* `tests/test_ribbon_lines.py`, each seen failing with its cause put back. *Cost at 4K:* 1985_loud1 from 22.0
    s, on the same machine back to back: preset 5 2.06 ms before and 2.11 after (2595 MHz); preset 1 the same work (4.36
    ms at 2595 MHz, 4.86 at 2310); Rain Slick 15.9 ms before and about 8.5 after, at 1785 MHz against 2775 (its
    [stones](N6_7_Mesh.md#stones-its-first-use) no longer shade what hides them). Without stones it is 4.03 before and
    4.07 after: threads, rims and water cost nothing measurable.

## Two directional studies

- [ ] **[Shadow Theatre](Plates/Shadow_Theatre.jpg).** Use a high oblique Camera Position, broad Sheet
  Width, Local Twisting, scarlet Gradient Nodes and a dim Body Tint with bright rims. Select a pale
  Surface Tint, raise Surface Brightness and reduce Wetness and Reflectivity. Check that the existing
  floor can sustain this contrast before extending its material. Feed current ribbon geometry into the
  new depth pass in `native_route.py::waveform_program`. Compare casting off, then sweep the key across
  a low fold and a high crest to see contact sharpen and the long shadow soften.
- [ ] **[Canopy Cut · upper left](Plates/EB_Studies.jpg).** In `extruded_bubble_program.py` reuse a single shelf and a
  sparse patch of [Kelp Cathedral](N6_2_Geometry.md). Set a raking Light Source → End and restrain Haze. Try the light
  grid first ([why](#scope-and-status)); with the depth map, pass the same bent fronds to both the depth and visible
  draws. Disable frond casting, retaining the water caustics. This isolates moving leaf silhouettes. Judge the full
  habitat against the [operator-selected
  goal](../../Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png).
- [~] **Canopy Cut, first stage** (21 Dec, a candidate: the depth map, judged at 3x beside the plate, no official
  timing). Its verdict on the light grid stands; its look is replaced by the second stage below. Stills and the 3x
  sheet: `.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/20261221_first_picture/`.
  - **Today's light grid cannot hold a leaf's shadow.** Its columns fan from one place at 0.87 degrees each: on the
    shelf, 17.5 units below, a column is 0.27 units straight down, 0.53 where the light leans 45 degrees and 1.3 where
    it rakes in at 27. A blade is about 0.9 units wide. At 3x the shelf shows two pale smudges and no blade.
  - **The cheapest better grid is readable but soft.** Parallel columns along the sun over the 28-unit ledge alone, 320
    a side (0.088 units each), every blade filled with points: the shapes come through, their edges are washed out and
    one blade breaks up. That is drawing by hand what a depth pass draws. By scaling from today's 0.2 ms at 160 it costs
    about 0.8 ms (not measured) and a 20 MB counting buffer. The limit is 0.35 ms.
  - **The depth map holds the edge**: the same bent stalks and blades drawn from the sun into a 2048 x 2048 depth, 0.016
    units a texel. Two passes, one target, two samplers on the rock: one compares, one finds how far off the blade
    stands, so an edge widens with that distance. The rock then reads 7 of 16 samplers (5 without the shelf), the
    program has 51 passes and 8 targets (49 and 7). Only the sun's light is taken away; the caustics lie in it, so they
    go on moving beside a shadow and stop in it.
  - **Off, nothing is added**: the 70 pack texts and 72 program variants of before are the same to the byte, and all ten
    presets draw the same to the pixel.
  - **Against the plate, still short**: no sun glow or bright surface at the upper left (one sun lights water and rock,
    and a sun in the frame would throw the shadows at the camera); the plate's shadows curve and spread, ours run
    straighter and closer together; the caustics on the rock are paler; blades are darker and less yellow; the sun
    stands at 21 degrees, lower than refraction allows (about 41). The rock and the tufts do not cast.
- [~] **Canopy Cut, second stage** (21 Dec, a candidate: judged at 3x beside the plate, no official timing). How it
  works: [The sunlit shelf](../../Reference/Extruded_Bubble/Kelp_Habitat.md#the-sunlit-shelf). Stills and sheets:
  `.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/20261221_second_stage/`.
  - **Controls:** Ground (Valley or Shelf), then Sun Height, Leaf Shadows, Shadow Softness, Stone Colour, Caustics and
    Caustic Size with the shelf alone. Ledge Clearness was dropped: Haze already does it. Preset "Canopy Cut" is
    authored; it reacts through the mode's bubbles, rays and current as they were.
  - **Closed:** the sun's glow and the bright surface; blades that wind, spread and are lit through; curving
    shadows that fan over the ledge; brighter caustics; warm pale stone; a broken front edge.
  - **Cost by count:** the light grid's two passes are gone, the map's two come in. Leaf Shadows at 0 leaves no map,
    pass or sampler. The ten earlier presets draw the same to the pixel.
  - **Still short of the plate:** our shadows are thinner and fewer, so the ledge's middle stays emptier; our blades are
    wider and fewer to a stalk, with plainer veins; the surface has no large clear windows of sky (tried as flat
    patches: they read as ice floes); the ledge's far end sinks into the water sooner; the big bubble's rim is thinner
    and less bright; the bead columns are finer and more even. The rock itself does not cast.
- [~] **Canopy Cut, third stage** (22 Dec, a candidate, after both audits rejected the second; its own were passed as a
  candidate). **4K timing:** 4.4 to 4.7 ms a frame, p90 5.1 to 5.6 (Vulkan, 3840 x 2160, `anything_mixed2`,
  `native_stream_cost.py`, two rounds in turn), beside Kelp Cathedral's 4.8 and 5.5 on the same take. Stills and crops
  before and after: `.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/20261222_third_stage/`.
  - **Shelf with DLSS or FSR was refused by the core**: its settings named a pass its program lacks. Fixed where they
    are made, and either ground is now admitted by the core at every render method in a test.
  - **The picture**: one stand from one crevice, stalks unbroken into their blades; shadows in broad lenses that fan
    from its foot, blue-grey; a few chipped slabs and boulders with stone that is not drawn out down their sides; a
    clean far edge with no band behind it; the shadow on a blade smooth.
  - **Causes removed**: dark rhombi were cracks narrower than the ground's grid, one node each; glowing dots were the
    preset's few specks and the leaves' margin beads; hairlines were the stone tile's straight splits.
  - **Controls**: the Studio hides on the shelf what it does not read, and shows the valley's rows under Deep Light.
  - **Still short of the plate**: caustics are a more regular net; the surface has no large clear windows; the big
    bubble's rim is thinner; the bead columns are finer; the shadows run flatter than the plate's wide fan; the ledge's
    far right fades into the water; our blades twist less. The rock itself does not cast.
  - **Left in the picture**: a small serrated patch in the shaded rock fold near (830, 2060) of the 4K still, and a fine
    dither in the shadows' soft edges at 3x.
  - **Side defect, cause not found**: lone pure black pixels, 2 in one turned view at 1672 x 936, none there with Bead
    Chains at 0, none in the final 4K still. The beads' glass is suspected; it is shared with the other presets, where
    this was not looked for beyond one still of the valley (none).

### Canopy Cut, fourth stage

From the two independent audits of the third (22 Dec), most important first. Scores against the plate: far edge and
light shafts 7, rooting 7.5, plant colour 6.5, blades and shadows 6, caustics 5.5, front rock and water surface 5.

- [~] **FSR broke the picture; DLSS held** (candidate, 22 Dec, a commit of its own, every scene that upscales). Four
  causes, all gone: last frame's projection was jittered, FSR's jitter sign was fitted round that, neither upscaler knew
  the kelp moves by itself, and DLSS read its inputs rows off (the core's, ABI 85). [How, and the table of all scenes
  against Native](../../Guides/Upscalers_DLSS_FSR.md#what-the-upscalers-are-told-of-motion-22-dec). Its cost is not
  measured yet.
- [~] **The operator's motion notes** (22 Dec, a candidate). Kelp, surface and bubbles go one way, up and to the right,
  from one current (Stream Direction's). The surface travels at 0.6 of its old speed ([measured
  again](#canopy-cut-fifth-round)), to the right where it went left. Bubbles fade in clear of the ledge and are never
  cut by it. The light net on the ledge was slowed and turned with the surface. The valley had the same disagreement:
  turned in the fifth round.
- [~] **Caustics** (22 Dec, a candidate): the light is traced through the surface's own waves (`sunGathered`), so it
  comes in broken threads and bunches with calm ground between them; the closed net is gone. Fainter on the whole than
  the plate's.
- [~] **Water surface** (22 Dec, a candidate): longer swells (`shelfSwell`), and the sky seen only through faces turned
  to the eye past water's mirror angle. A few bright windows in calm water, no speckle. The plate's upper right is
  darker.
- [~] **The stand's silhouette and its shadow** (22 Dec, a candidate): blades roll past edge-on, each at its own rate,
  so they pinch and open along their length; one or two tips leave the top of the frame, not two or three. The shadows
  are separate lenses, one group up the ledge and one to the lower right. The stand is still fuller than the plate's.
- [~] **Front ledge** (22 Dec, partly done): larger blocks with worn lips and a warmer stone; the serrated fold is gone.
  It came from sides so steep that they crossed about one cell of the ground's grid. **Still short of the plate**: no
  undercut (a height for each place cannot hold one), little layering, and the pitting is still faint.
- [~] **Hero bubble and bead columns** (22 Dec, a candidate): one of about 9 % of the frame's width against dark water
  at the still's moment, not 11; fewer, looser columns. How large and where is the music's and the moment's. **For the
  audit to judge**: under the loudest test music a bubble over 3 units in radius is alive in all of 161 frames, against
  34 with the old values (the largest 5.1 units, against 3.1); on the screen it passes as an arc near the eye now and
  then.
- [~] **Water Surface no longer changes what the bubbles mirror on the shelf** (22 Dec): the cube has the shelf's own
  water, wavelets whatever the stored style; tested.
- [~] **Shadow taps on blades and stalks follow 3D Detail** (22 Dec): at the lowest tier 6 look the same as 16 at 3x.
- [~] **The map's fit counts the fan for the whole blade, to either side** (22 Dec). The merged third stage lost part of
  a blade's shadow at the map's border under 8 of 216 tried suns, now none does; Canopy Cut's own texel is unchanged.
- [~] **Lone black pixels** (22 Dec, every preset with clear glass, not this one alone). Where a place on a bubble's
  face lay exactly toward the light, rounding carried a dot product past 1 and an odd power of `1 - lean` was not a
  number: a black pixel, or a hole in a bead. Capped (`glassLean`, tested); the same in the kelp's and rock's wet shine
  and in the mist's haze. **Not fixed, other modes'**: the same form in `scene3d.py` (`sceneShade`,
  `sceneEnvironmentLight`) and `extruded_spectrum_program.py` (its `fresnel`).
- [~] A pale shell stood outside the block's right edge, seen from behind; not seen since the fifth round's new edge.
  Looked at on 22 Dec and left: only a view turned right round shows it. It is neither the lens (the same with Aperture
  at 0) nor the edge's own winding (the same with a straight one), but far rock in the haze beyond the near corner;
  which rock was not found (`from_behind.png`).

### Canopy Cut, fifth round

From the audit of the fourth stage (6 of 10 against the plate), in the order a viewer notices. All candidates of 22 Dec,
for the independent audit to score.

- [~] **A bubble near the eye** is drawn smaller the nearer it comes (`held_small`), so it stays whole and bright and
  covers at most 22.5 % of the picture's height at rest (27 % under the loudest test music); it was a ghost ring.
- [~] **Caustics** are a light map: a joined net with soft edges, moving with the surface's longest swell.
- [~] **Nothing printed on the rock**: beads are not drawn while the ledge is behind them.
- [~] **The ledge's front** is 14 slabs with beds, undercuts, flakes and pits, plain vertex geometry settled once by
  compute. Mesh shaders were weighed and left: the slabs never change once settled and are few, so there is nothing to
  cull or refine that would repay a second path for cards without them. Past the last slab the ground eases into a long
  slope; the loose stones are flatter, which ended the teeth at their feet.
- [~] **The far edge** goes into haze, with a reef behind it.
- [~] **Hero and small bubbles**: a full bright rim and four glints; each bead has its own light and ring.
- [~] **Blades** are longer, turn over in folds and let the sun through; the surface's whites are graded.
- [~] **DLSS and FSR**: folds and veins hold under DLSS at 3x. **FSR is not clean yet**: a pale broken fringe on some
      blade edges, most where one blade crosses another, and it loses faint moving threads of light far out on the rock
      and some of its grain.
- [ ] **Still short of the plate**: the stand is fuller and its blades ripple less; the sunlit rock stands out less from
      the shade; the hero's bloom is weaker.
- [ ] **Cost of this round at 4K**: not measured in quiet; the last readings were taken with other work on the card.
- [~] **The surface's 40 %, measured again.** The third stage's surface goes 5.27 units of the world a unit of travel,
  today's 3.18: 0.60. The fourth stage's figures (5.00 and 3.06) came from a tool that did not separate the water from
  what else moves; they are replaced. The audit read about 13 pixels in both rows, most likely off the bead columns:
  they rise at one speed in both, and with them in the frame today's picture reads 11. With the beads left out the same
  crop goes 54 pixels a step before, 34 now.
- [~] **The valley's surface goes its kelp's way** (Kelp Cathedral and its soft-focus twin; every other preset draws the
  same to the pixel). It came straight at the eye (0.00, +0.13) while the kelp leans right, and now goes right (+0.13,
  0.00), as fast as before. The note that it went left was read from the text of another kind of water.
- [~] **For their own modes**: done in the [sixth round](#canopy-cut-sixth-round).

### Canopy Cut, sixth round

From the audit of the fifth round (6.5 of 10 against the plate, 7 on its own). All candidates of 22 Dec.

- [~] **The stand is six slender ribbons in a fan**, each a true helix, longer and half as wide, with open water between
  them. Each has its place in the fan (`stand`), from nearly upright to far down the current, so none bows against it at
  3, 6 or 12 s or under the loud test music. The sun through them is olive and gold, their folds dark.
- [~] **Their shadows fan out from the foot**, in the lenses the twist itself makes (finished in the
  [seventh round](#canopy-cut-seventh-round)).
- [~] **The ledge is one rock**; its joints were painted lines and are replaced in the seventh round. The light on it is
  warmer, its hollows darker.
- [~] **Gone**: the black rectangle under the middle slab (its points missed the hollowed foot and closed over nothing);
  streaks down the slabs' lips (fine relief where the sun only grazes); dark specks along a shadow's edge (stone read
  as shading itself); beads drawn as tilted ellipses at the picture's edge; the one line all bead chains began along.
- [~] **The far reef** is a long broken ridge that runs out instead of ending, deeper in the haze.
- [~] **The sun** is small, with the surface dark and glittering round it.
- [~] **A dot product past 1** no longer blackens a pixel in `sceneShade`, `sceneEnvironmentLight` and Extruded
  Spectrum's `fresnel`. Exploding Tiles at seven moments and Extruded Spectrum's resting bars in four presets draw the
  same to the pixel, as do Extruded Bubble's presets 1 to 10.
- [ ] **Still short of the plate**: the middle ribbons cross each other low down; the reef is a silhouette with no
  relief of its own.
- [ ] **FSR's pale fringes on blade edges** are as they were: recorded, not worked on.
- [~] **Side defect, not from this work**: `_on_finished` in `ui/studio/waveform_recorded_inputs.py` read a `QProcess`
  that had gone with the application, a traceback when a tool quit while a clip was being analysed. It has its sibling's
  guard now, with a test, in a commit of its own.

### Canopy Cut, seventh round

From the audit of the sixth (6.5 against the plate, 7 on its own, nothing that blocks shipping). Candidates of 22 Dec.

- [~] **Three crevices in place of the painted joints** (`ledgeCut`). Each is a V with two walls, found along the eye's
  own way down between them: wide and narrow along its run, nothing at both ends, the rock's grain on its walls, a lit
  lip toward the sun, dark by its depth and its own shade, no net of light in it. They leave the gaps between the slabs.
  The blocks behind the front are gone; the rock there is whole and rough.
- [~] **The shadows** are darker and crisper and fan from the clump's foot, one of them to the viewer's lower right. The
  broken front turned toward the viewer (it ran away under any such shadow), the stand moved in a little, and the view
  tips down, so its foot is no longer at the picture's lower edge. A stalk's short second blade casts none.
- [~] **A bubble near the picture's edge** is eased smaller (`EASED`), so one the music swells there stays whole.
- [~] **Bubbles** have brighter rims; the bead chains are strings, with less scatter and wander.
- [~] **Gone with the new front**: the cream shard under the middle slab and the slats below the joint.
- [~] **Left then**, taken up in the [eighth round](#canopy-cut-eighth-round): hard facets under the nearest slab's lip,
  and shadows that were longer and more even bands than the plate's.
- [x] **Cost at 4K:** the whole picture 4.8 and 5.1 ms with everything up to today ([26
  Dec](../../Reference/Benchmarks.md#what-each-visualizer-costs)); the rounds are not timed one by one. The rock no
  longer looks for its joints in two rounds of nine cells a pixel, only for three lines; beads are some more, blades and
  passes the same.

### Canopy Cut, eighth round

Two gains asked for after the audit of the seventh (7 against the plate, 7.5 on its own). Candidates of 22 Dec.

- [~] **The shadows leave the stalks' feet.** Each was turned about its root, deep in the crevice, so it came down on
  the ledge up to three units to the side; it is turned about where the stalk leaves the rock (`SHADOW_FOOT`). The fan
  is wider, more of it to the viewer, and a stalk's shadow twice as thick. Hard where it touches, wider and paler with
  the distance to what casts it, and the water's blue in place of grey-green.
- [~] **Six uneven columns of beads** (`COLUMN`, `IN_COLUMN`), some full, some thin, with travelling gaps, unlike
  spacing, a few beads that catch the light, and a gentler lean to the right that differs a little from one to the next.
  They read as rain because the path's own scatter stayed on after the lanes had gathered the chains, one line a chain.
  Lane Count still says how many stand, up to six.
- [~] **The outlined facets under the slabs' lips** were a step in the shade where a face turns from the sun, not only
  the points' jump: the step is gone, a few soft folds are left.
- [ ] **Left**: the cream fleck at the left of the gap under the slabs, a sunlit scrap of the slab behind with a ragged
  edge; the shadows' leaf shapes are less clear than the plate's; the middle ribbons still cross.
- [x] **Cost at 4K:** in the same figure as the seventh round's. No pass and no tap was added; a shadow's edge is looked
  for over a wider disc (`WIDEST`), and each bead's place takes a few more sums.

### Canopy Cut, ninth round

From the operator's live run of 23 Dec. Judged in motion, over songs, a pause and idle, never on stills alone.

- [~] **The surface is still too fast** ("the surface also still moves too fast regardless of music power"). The 0.6 of
  22 Dec scales a clock that itself runs with the music (`_motion_rate`: about .5 at rest, over 2 when loud), so loud
  music takes it far past what was slowed. Here the surface gets a clock of its own, summed as the other is: slow at
  rest, and only a little quicker at the loudest; what the music moves is the height of its swells, its glints and the
  light through it. The net of light on the ledge keeps going with it. Kelp and the other scenes keep their pace.
  *Built 23 Dec:* `_advance_surface` (the simulation) and one record field (`shelf_surface`). Seen overhead, in a
  picture 1672 wide: 360 pixels a second in loud music before, 29 now; 8 at rest before, 14 now. The swells rise in a
  third of a second and settle in over one, so they follow the passage and no beat shakes them; the light in the
  surface's window goes from 154 to 181 of 255 in loud music and never below what it is at rest.
- [~] **Bubbles through the whole water** ("the bubbles are sparse and all concentrated near the camera"; "bubble
  placement and fill rework"). They are born in one narrow patch near the eye. They should fill the picture from the
  near water to the haze: large ones few and well apart, many middling and small ones farther off, paler and slower with
  distance, in loose groups with open water between, right side and behind the kelp included, and never a wall before
  the stand. How many are seen follows the music as in the other scenes. The bead columns stay.
  *Built 23 Dec:* they rise from all of the ledge (`open_water`, `_over_floor`), a new group where the home view has the
  most room. Seen a frame in music: 34 to 36 (6 before), about 10 at the left, 14 in the middle, 10 to 12 at the right
  (0, 5 and 0.5 before), over half of them more than 20 units off (a quarter before). At rest 23 to 28 (4 to 5 before).
  About 0.8 ms more at 3840 x 2160 in music, all of it in the bubbles' own pass.
- [~] **A little more push to the right** ("bubbles need more force to the right as well, just a bit"): they rise more
  slantwise, with the kelp's lean and the surface's way. A bit: still rising far more than drifting. *23 Dec:* 19
  degrees from upright, where it was 11.5 (the preset's stream).
- [~] **What the lead and the auditor found in it** (23 Dec, 7 of 10 against 6.5 before), put right the same evening:
  - *Bubbles crossed like linked rings.* Two at about one depth hardly ever cross now: they are born apart by the sum of
    their radii and keep that on the rise with the drift they have. Crossing pairs a frame in music: 2.2 to 3.1 before,
    0.07 at most now; in a pause none. Bubbles at clearly different depths still cover each other.
  - *One giant took the middle.* The largest is bounded against the view; a hard hit sends up four to six bubbles
    instead. Largest against the middle one of its frame, by area: 7 to 11 times before, 3.5 now.
  - *The bright water was a flat white slab with a straight edge.* It keeps its ripples to its brightest place, and its
    edge breaks up into the pattern below it.
  - *The glare round the sun grew with the music.* Most of that is gone, not all. Burnt out in the sun's corner (0-480,
    0-300; every channel 245 and more) in music: 21 to 26 % before the round, 32 to 34 % in it, 27 to 29 % now. At rest
    it is 27 % too, so the music no longer adds to it.
  - *The bead columns' feet hung 10 to 50 pixels over the ledge.* They ended at the ledge's far edge as it is worked
    out, and the water takes the rock before that; they end at the outline that is seen, and past the edge they come up
    from behind it. Their gaps close toward the foot.
  - *Bubbles near the right edge were ovals.* Over the ledge each is drawn round wherever it stands in the frame, from
    packs of its own (`EB_LEDGE`): in the shared text the same line, never taken, changed a few pixels of every other
    scene with clear glass.
  - Unchanged by it: the surface's speed (30/19/15 pixels a second overhead, midway and far in loud music, 14/9/7 at
    rest) and all 22 pictures of the mode's eleven other presets, to the pixel. 5.8 ms at 3840 x 2160 in music, the card
    shared with another run.
- **In main since 23 Dec; the auditor: 8 of 10, fit for the product.** Remaining gains, not in this round, the first
  before the others: the larger bubbles are too alike in size (40 to 65 px), a few clearly nearer ones would give depth;
  the brightest water keeps an abrupt lower edge (1985_loud1 at 34 s, 480-780, 0-40); the bead columns rise from plain
  stone without a crack; the kelp's blades pinch at too regular a distance; bubbles cast no shadow on the ledge.
