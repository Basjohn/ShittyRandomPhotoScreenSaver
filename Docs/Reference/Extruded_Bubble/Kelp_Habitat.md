# Extruded Bubble: the Kelp Habitat

## Summary

Rock slopes with rooted kelp at both sides of an open valley, standing in the mode's own water. A scene has it while its
control Kelp Habitat is on (the Studio, Particles & Kelp page). The native core makes all of it: compute entries settle
the ground, the plants and their fine relief once a change, two more work out each frame how much light arrives where,
and three draws bend and light everything. It is Vulkan only; on OpenGL the mode draws without it and the control says
why.

## Index

- [Who does what](#who-does-what)
- [The ground](#the-ground)
- [The plants](#the-plants)
- [The current](#the-current)
- [Light and water](#light-and-water)
- [The bubbles in it](#the-bubbles-in-it)
- [Kelp before the eye](#kelp-before-the-eye)
- [The sunlit shelf](#the-sunlit-shelf)
- [Order in the frame](#order-in-the-frame)
- [Controls](#controls)
- [Cost](#cost)
- [What others can take](#what-others-can-take)
- [Rules for changing it](#rules-for-changing-it)

## Who does what

| Piece | Owner |
| --- | --- |
| Shader texts, grid and counts | `rendering/gl_programs/extruded_bubble_habitat.py` |
| The stone's and the blade's fine relief | `rendering/gl_programs/extruded_bubble_relief.py` |
| The light grid, and the fixed light's height and width | `rendering/gl_programs/extruded_bubble_light_grid.py` |
| Fixed Light Place: surface, rays, murk; the clear glass | `rendering/gl_programs/extruded_bubble_water_glsl.py` (`waveletSurface`, `placedShafts`, `placedMurk`); `extruded_bubble_shade_glsl.py` (`clearGlass`) |
| Packs (`eb_kelp_*.qsb`, `eb_shafts_kelp`, `eb_*_clear*`), member names (one name, `habitat`, for all four draws) | `rendering/native/extruded_bubble_shaders.py`; bake with `tools/eb_native_shaders.py --write` |
| Passes, buffers, images, the variants | `rendering/native/extruded_bubble_program.py` (`variant_of`: samples, habitat, clear bubbles) |
| Settings to values, the layout key, the current | `rendering/native/extruded_bubble_values.py` (`kelp_layout`, `kelp_current`, `kelp_counts`, `_placed_light`) |
| The camera as the bubbles meet it | `rendering/gl_programs/extruded_bubble_scene.py` (`eye_of`) |
| The sunlit shelf: its texts, its net of light, its slabs; its settings, sun, map and passes | `rendering/gl_programs/extruded_bubble_shelf.py`, `extruded_bubble_shelf_net.py`, `extruded_bubble_shelf_slabs.py`; `rendering/native/extruded_bubble_shelf.py` (`shelf_of`) |
| Whether a scene stands on the shelf, its ground and the water over it, for the steps too | `core/extruded_shelf.py` (`shelf_shadow`, `ledge`, `open_water`) |
| Record fields, and their version (`VERSION`) | `core/visualizer_engine/extruded_bubble_native_schema.py` |
| Tests | `tests/test_extruded_bubble_kelp.py`, `tests/test_extruded_bubble_shelf.py`, `tests/test_extruded_bubble_shelf_current.py`, `tests/test_native_eb_shaders.py`, `tests/test_eb_native_placement.py` |

Python sends the layout key, the current's four numbers and the settings. It builds no geometry and sends no mesh. With
the habitat off the program has none of its passes, buffers or images, and the record's habitat fields are declared
unread. Atmosphere at 0 brings the near layer's three passes. The whole program stays within the core's limit
(`MAX_PASSES`), which `tests/test_extruded_bubble_kelp.py` holds.

## The ground

One height function of the fixed world, in two parts. `kelpBank` is the valley that wanders along the view and the climb
at each side; the middle of the scene lies deepest, so every side looks over a rim and down. `kelpRocks` is what lies on
it: boulders at four sizes, each with a top plane of its own and one sheared side, packed in warped cells, with low
steps of bedding and wear. The `ground` entry samples both on a 768 x 768 grid, fine where the bubbles are and wide
beyond them, and keeps each node's bank, boulders, slopes and how hollow it lies (a crest is the opposite of a hollow).

The bank and the boulders are kept apart so that the bank can give way under the eye and along its line to the middle:
no view, from any side, starts inside a slope. Back faces are culled.

## The plants

Plants come in stands. A stand picks its place from a seeded sequence, its plants theirs round it, and each keeps the
first place that is a root zone: not too steep, not too high, out of the open corridor, not in the home view's face.
Three kinds share one record: tall kelp beside the corridor, young kelp in the valley (every other stand) and tufts,
most of them wiry weed and the rest small kelp. Kelp Density draws the stands one after another, the newest part grown,
so moving it never pops one in.

A stalk is a ribbon that faces the eye and is shaded round, thicker at each knot where a leaf leaves it. A leaf is a
strip five points wide in closed form: it leaves the stalk upward, arches over and hangs, with margins that ruffle. Its
base is the stalk's own bent point, so a leaf cannot come loose whatever the current does. A thread of weed is the same
strip, a hundredth as wide, winding from a spot of its own in the tangle.

## The current

`kelpStem` bends the rest pose each frame from four numbers: the sway's phase (the scene's own motion phase at one pace,
so the kelp rests when the scene does and never jumps as Current moves), the lean (Current, and Phrase Bend with the
held passages), the sway's width and the flutter (Hit Flutter with the hits). A root never moves, the tip moves most and
latest, the length is kept, and kelp that would break the surface trails along under it. Nothing here feeds back into
the bubbles, and no existing follower was changed.

DLSS and FSR are told how far each stalk and leaf has moved: the same vertex text runs twice, with this frame's current
and the last one's (`extruded_bubble_motion`;
[what they are told](../../Guides/Upscalers_DLSS_FSR.md#what-the-upscalers-are-told-of-motion-22-dec)).

## Light and water

**One light with a place.** Fixed Light Place (light bucket, its own setting) stands the opening over one place of the
water. Surface, rays, habitat and bubbles all take that place, so the scene holds together from every side. The rays are
one body of light with brighter parts in it, worked out along the view ray and never drawn in screen space. With the
habitat, mist hangs low over the rock; in open water the preset's Haze brings it.

**Opening Width** says how wide the light comes in. The kelp's narrow one (1x) is a close light: crisp slivers over it,
thin beams, points of light inside the glass. A wide one lies under a farther light. Its beams run wider and more alike,
the surface is long, calm waves with soft edges, its bright heart hardly grows, and each bubble's glint moves out to the
rim. That last part decides whether an older preset keeps its character: lit from close by, a bubble shows two points
inside, like eyes. Ray Softness past a third takes the thin threads and the fine grain out of the beams. A
bubble more than eight radii from a fixed light is aimed at it once, from its centre (`glassAim`): aiming every
reflected path from its own exit cost 0.8 ms at 4K and looked the same.

**The surface and the murk** serve either light. Under a light with a place, Wavelets bring the kelp's own look: white
slivers gathered over the opening (`waveletSurface`). Under the far sun they are only better-shaped waves
(`waveletNormal`) and the light through them is the ripples' (`sunThrough`), so a preset keeps its colour, its calm and
its narrow band. Murk at four depths of the world dims and clears the rays as the view turns; the eye reads a volume of
light by its unevenness, and without it the same rays looked like cartoon streaks. Under a wide light it falls along the
beams and stays gentle: patches going their own way cut dark smudges into broad light (operator, 17 Dec: keep the haze
and the murk, lose the gaps).

**How much arrives.** The light grid is a 3D image whose columns follow the light from where the rays meet, through the
opening, down. Each record `shade_count` lays the bent leaves and stalks into it and `shade_sweep` runs down every
column; rock stops the light for good. Rock, stalks, leaves and rays read that one image, so a shaded leaf and the gap
in the rays beside it always agree.

**What each surface does with it.** A blade is dark olive, lit in patches: the moving surface gathers the light into a
net that slides over it, light behind it comes through gold (Leaf Glow), and the crests of its gathered margin carry
points. A few blades take most of it. Rock has black faces; only its backs and crests, where they turn up toward the
light, carry fine points of its grain. Small bright points say wet and detailed; light spread over a face reads as
plastic. Both have relief tiles the core works out once a change (one entry, `relief`, for stone and blade), each with
smaller copies, so detail never shimmers with distance.

**The water between.** `habitatWrite` veils every surface through `basinMedium`, the one function the backdrop draws its
own water with. Silt hangs low: the water thickens toward the floor, and under the opening the light stands in it.

## The bubbles in it

Atmosphere (glass bucket, its own setting) makes the bubbles belong to the water. They are packs of their own
(`eb_shells_clear` and the rest, `EB_CLEAR_GLASS`), so a scene without it runs the text it always ran. A clear bubble
shows what stands behind it, softened by its own width, with an uneven rim of what stands beside it and torn glints of
the opening. It dims away from the light, is veiled by distance, and takes the colour of the light it stands in. It
softens near the eye by itself, so a clear scene has no near layer and is cheaper for it.

Nothing in a clear bubble steps from one pixel to the next: a step shows as a hard dark sliver inside the rim, and never
comes from the reflection probe, which is free of seams. Its rim's noise is read by angle
through `glassAround`, which joins atan's cut straight out left of the middle. Its lens view eases into the mirrored
view over the last pixels before the angle where light stops passing (`glassBent`). Where that view leaves the frame,
it eases over a few pixels of the bubble, however fast the lens sweeps it, into the frame's own broad light there
(`pastFrame`, from the small image `eb_frame_edge` makes once a frame) and the part of its disc still inside the frame.
Every look of the glass does this, in every scene, Atmosphere at 0 included.

The glass covers the glow behind it by the share it covers of the scene, since what it shows of a glint is its
own bent view of it. The glow's alpha is 1 until the glass, and each glass pass multiplies it by what it lets through,
which comes out the same in any order. The bloom reads a copy of the glow from before the glass, less what was covered,
plus the glass's own (`_glow_files`: `glow_behind`, `glow_shown`, and `glow_near` for the near layer). Light that covers
nothing (snow, Lit Glass) leaves the glow behind it whole.

A coloured light's glint burns in that light's colour, its heart hotter the nearer the bubble is to the light
(`glassHeat`, `glassFire`), so it turns from ember toward white heat as the bubble moves; the light stands in the glass
a second time, deep inside and across from where it enters. A pale light keeps its white glint and its ordinary far one
(`glassPale`). Iridescence turns a thin band inside the rim through the soap film's colours.

The home view stands at the camera's own limit, three units inside the edge of the bubbles' world, and an orbit keeps
that distance (15 units) all round. The presets store the camera position as the camera admits it: a larger one gives
the same home view, but a turn applied to the stored value would swing the eye out along the limit.

One lens serves all: the same focus and aperture soften near leaves. `habitatWrite` keeps the blur in the scene's alpha
and the edge pass spreads it. A surface the lens will spread shows no detail finer than its spread (`lensSoft`): the
spreading looks in few places, and a fleck between them came out as a pattern of dots.

## Kelp before the eye

Kelp stands all round the bubbles, so an eye that circles them passes through it. **Near Kelp** says what it does there:

- **Withers:** a plant within three units of the line from the eye to the middle shrinks into the rock and grows back
  behind the eye (`kelpSeen`). It costs nothing: no second draw, fewer leaves.
- **Blurs:** it keeps its place and its crown; only its foot follows the rock down (`sunk`). What stands nearer than
  Focus leaves the scene's own draws (`kelpSharp`) and is drawn with the glass, in one pass of soft strips
  (`NEAR_VERTEX`, `NEAR_FRAGMENT`). Each strip is widened by the lens's disc at its distance and its cover worked out
  across it, so a stalk thinner than the disc lets the scene through. No pass reads the whole frame. Both draws share
  one shading (`stemLight`, `leafLight`), and past the focus the two overlap without a seam.

  A plant standing at the lens, and a leaf that would cover more than about a tenth of the frame, fade out whole and
  are then not drawn (operator, 17 Dec: the closest should be culled if they take up most of the screen). It costs 0.1
  ms at 4K.

The rock gives way under the eye in both.

## The sunlit shelf

Ground's second choice (a candidate; [N4.h](../../Tasks/Design/N4_h_Shadows.md), Canopy Cut): a pale ledge with
one sparse stand of long winding blades, whose shadows lie across it with edges. It needs Sunlit Surface; under Deep
Light the valley is drawn. The habitat's own texts are used with these parts of their own:

- **Ground and stand.** `ground` and `plants` run the shelf's `kelpBank` (a ledge that rises gently away from the eye to
  a worn far edge in bays, then goes down in steps to a reef far out) and `kelpRocks` (the ground's fall behind the
  broken front, and the rubble there). Up to 24 stalks grow from the one crevice there, two blades each at most, and
  Kelp Density covers that stand (the preset grows six). Each has a place in the stand's fan (`stand`, 0 upright to 1
  furthest over), which sets its lean, its curl and which way its shadow turns, so the ribbons keep apart and all go
  down the current. A stalk runs on up into its first blade and is that blade's midrib (`stalkAt`), so nothing can come
  apart between them. A blade is a narrow helix that dwells a little on its broad side, so it is a twisting ribbon with
  folds in it.
- **The broken front is slabs, not ground** (`extruded_bubble_shelf_slabs`, 14 of them, `SLAB_LIST`). A height field has
  one height a place: no undercut, and every upright face drawn out into streaks. Each slab is a field in space (six
  worn faces, beds set back one from another, a hollowed foot, flakes, pits) whose surface one compute entry finds along
  rays from outside when the habitat settles, with its normal and how open it lies. The draws read those points: the
  scene's with the ground's own fragment, whose noises and relief are laid on from three sides, and the map's. Past
  the last slab the ground eases into a long slope: a steep side of it would be a bare, streaked wall. Detail
  finer than the points' spacing round a slab (about 3 cm) belongs in the fragment, or it comes out as flutes.
- **Crevices** (`CUTS`, `ledgeCut`): three lines that leave the gaps between the slabs and run into the whole rock.
  Their walls are the draw's, not the ground's, whose grid is 0.06 apart: a step or groove narrower than about 0.3 comes
  out as teeth there. Inside one, the rock's fragment finds where the eye's ray meets a wall of the V, reads the grain
  at that place, turns the normal to the wall, asks whether the other lip hides the sun, and shuts out the open water by
  depth. The front runs from `FRONT_CORNER` along `FRONT_WAY`; the slabs' places in `SLAB_LIST` follow it by hand.
- **One current** (`current_way`, a candidate): where Stream Direction carries the bubbles across the world,
  or to the right when the stream rises straight up. The kelp leans and trails down it, the surface's waves travel down
  it, in the picture and in the bubbles' mirror cube (`uSurfaceWay`), and so does the net of light on the ledge. Nothing
  else may give one of them a way of its own. Current still sets how far the kelp leans. The surface and the light it
  gathers run by a clock of their own (`_advance_surface`): a slow one, only a little quicker at the loudest.
  What the music moves is how high the swells stand, how much light comes through and how the surface glints
  (`shelf_surface`), each from a least it never goes under. The kelp and the beams keep the scene's pace. The valley's
  one way is `CURRENT_WAY`, and its surface
  goes down it too (`current_surface`, `eb_kelp_backdrop`, `eb_kelp_probe_backdrop`). Both kinds
  of water read it: the far sun's waves and those under Fixed Light Place, which drift by an expression of their own.
- **The bubbles rise from the ledge** (`ledge`: its height over its swells and its slopes, the simulation's `floor`),
  and from all of it that the home view sees (`open_water`): near the eye to the haze, to both sides and behind
  the stand, few before it, the large ones never far off. They rise in loose groups, each new one where that view has
  the most room, and the haze pales them with their distance (`paled`). Bubble Spread draws them in to the Source below
  1 and loosens the groups above it. A
  birth under it is carried up the stream until its foot is clear, so its fade-in is seen whole. One that the music
  swells while still low is lifted by the ground, and one that sinks starts to leave as it touches it. The bead chains
  come in over the first 0.9 units above it (`uBirthFloor`) and stand in up to six uneven columns (Lane Count,
  `COLUMN`), placed in a block of their own in `beadInstance`: the lanes' sums before it are shared with other presets,
  and a branch inside them changes how those round. Off the shelf there is no floor: the bubbles rise out of
  the deep.
- **Two directions of one sun.** What casts stands behind the ledge, to the side Light Source sets and as high as Sun
  Height says. The water, rays and glass are lit from nearer the middle of the view and lower (`GLARE_TURN`,
  `GLARE_HEIGHT`). With one real sun in the frame every shadow would run at the eye.
- **What casts is not quite what stands there.** A far sun lays every shadow the same way and as narrow as the blade;
  seen low over the ledge that is a bundle of lines. So each plant's shadow turns its own way round its foot, where it
  leaves the rock and not where its root is (`SHADOW_FAN`, `SHADOW_FOOT`), and each blade's is wider than the blade, in
  lenses (`SHADOW_BROAD`). Both start from nothing at the foot. The edge widens and the shade pales with the distance to
  what casts it (`shelfLit`), and what is left in it is the water's blue. A stalk's second blade casts none, so light is
  left between them. A shadow toward the home view is only seen while the stand's foot is well above the picture's lower
  edge and the ledge runs out under it.
- **The light on the ledge** is a light map (`extruded_bubble_shelf_net`, 768 x 768, its smaller copies the core's).
  Once a frame a sheet of surface points is carried down to the ledge, each bent by eighteen waves, and drawn there with
  the light it brought spread over the room it lands on. Its folds are the threads, so the net is always joined. Every
  wave fits the square whole, so it repeats without a seam; the rock mixes two depths of water, bends the square, reads
  it smaller for the chop and larger for the bunches, and moves it as the surface's longest swell goes (`NET_PACE`). The
  blades read the same map, softly. The valley keeps `waterCaustics`.
- **Haze** (`_CLEAR`): the shelf is seen through a little of the water near the stand and through nearly all of it far
  out, so its far edge goes into the water's blue and the reef is a shape in it.
- **Bubbles near the eye** (`held_small`, the rule in `extruded_bubble_lens.py`): none covers more than `WIDEST_SEEN` of
  the picture's height. A nearer one is drawn smaller about its middle, by its steady radius, its distance and its place
  in the picture, so it stays a whole bright bubble and its breathing keeps its share. Toward the picture's edge that
  limit comes down (`EASED`), or the music would swell one there past the frame. Beads are not drawn against the ledge
  (`uBirthEdge`): a speck before the rock looks printed on it. `uOpenSun` gives the glass a bright edge and more glints
  here, and each bead a light of its own.
- **The surface seen from below** (`shelfSwell`) is seven octaves of long swell. The sky comes through only where a face
  is turned to the eye past the angle at which water mirrors, judged on a calmer copy of the waves so that chop breaks a
  window's edge and does not cut it up, and dimmer toward that edge. All else mirrors the water and the ledge.
- **The depth map** (2048 x 2048 at High 3D Detail, 1024 at the lowest, its taps fewer too; `shelf_map`) takes the place
  of the light grid. Three passes draw the slabs and the same bent stalks and blades from the sun. The rock reads it
  twice, once compared and once for how far off the blade stands, so an edge widens with that distance; blades and
  stalks compare only, with the tier's taps too. Its fit takes settings alone, so nothing crawls with the camera or the
  music, and it covers a blade's shadow at every slope and turned to either side.
- **Full shading rate** for the rock: a shadow's edge is a pixel wide.
- **Relief tiles of its own**: the habitat's without the stone's few straight splits, which are long dark hairlines on
  pale rock in open sun.
- **DLSS and FSR** draw it as they draw the valley. The settings of the blurred near kelp stay out: it has no such pass,
  and the core refuses a program with a setting for one.
- **What it does not read** is hidden in the Studio while the shelf is drawn: Near Kelp, Rock Slopes, Fixed Light Place,
  Opening Width and Water Surface (`extruded_bubble_adapter._extra_conditions`). Its water is wavelets whatever Water
  Surface holds, in the picture and in the bubbles' mirror cube.

With Leaf Shadows at 0 the shelf has no depth map, none of its passes and no sampler of it.

## Order in the frame

The light grid (on the shelf the three passes into its depth map and its net of light), then leaves, stalks, rock (the
shelf's slabs before its ground), the backdrop, specks and the
captured copy. `kelp_edges` then reads that copy, softens what is close to the eye and smooths the outlines, and the
glass is drawn over it. Near things come first because each writes its depth, and the backdrop (surface, rays and all)
is then worked out only where nothing stands. Among the valley's stalks the nearest is drawn first; the shelf draws its
few in the order they stand in (the light grid's first entry works the order out each frame, behind the plants in their
buffer), and the rock's rows start from the eye's side. The blurred kelp comes last among the glass. The target is
larger than the scene, so the edge pass keeps every look inside the scene's own rectangle (`u_scene_item`). The bubbles'
mirror cube has no depth, so the kelp is not in it; a clear bubble mirrors the captured frame beside it instead.

## Controls

Kelp Habitat (on or off), Kelp Density, Kelp Height, Leaf Size, Kelp Colour, Leaf Glow, Current, Phrase Bend, Hit
Flutter, Near Kelp, Rock Slopes, Boulders and Layout (24 arrangements). Only Layout, Rock Slopes, Boulders and Kelp
Height settle the habitat again; the rest are read as it is drawn.

Ground (Valley or Shelf) also settles it. Shelf has six more, shown only with it: Sun Height, Leaf Shadows, Shadow
Softness, Stone Colour, Caustics and Caustic Size. Under Deep Light the valley is drawn whatever Ground holds, so its
Near Kelp and Rock Slopes show there.

Made for it and open to every preset, each on its own: Fixed Light Place and its Opening Width (light), Water Surface
and Murk (water), Atmosphere (glass), Lane Count and Stream Wander (bubbles). None switches another on; the kelp's
preset simply holds a value for each.

## Cost

- **GPU ceiling, whole mode at 4K with the habitat on: 5.5 ms** median, timestamps over 240 frames. Measured 17 Dec at
  full clock, median and 90th percentile. Withering: 4.97 and 5.54 at home, 4.88 and 5.47 a quarter round, 5.20 and 5.86
  on the far side. Blurred: 4.61 and 5.17, 5.59 and 6.16, 6.48 and 7.43. Without the habitat 3.5 to 4.7. The blurred far
  side stays over the ceiling: what it costs is rock, leaves and water in plain sight plus 0.8 for the near layer, so
  less of it would be a plainer look. Night Water's new look at its loudest moment: 9.50 against the shipped 9.33; Deep
  Red Ocean 6.26 against 9.04.
- Atmosphere below 0.5 draws both glass looks and blends them (`shadeBubble`): measured 18 Dec at 4K, Ember Drift's
  shells take 5.9 ms with its look against 2.8 without, less the near layer's 1.5 that variant does not run, so about
  1.6 ms more in all. Twelve soft taps instead of 48 (`behindSoft`) would save about 1.0, the clear glass alone 3.6;
  both change pixels, so neither is taken without a look check. A first measurement (16.3 against 13.6) was taken with
  the GPU below its steady clock.
- Mesh-only detail stays out: it needs a capability admission under [N6.7](../../Tasks/Design/N6_7_Mesh.md), which the
  kelp does not bring forward.

Presets: Kelp Cathedral and Kelp Cathedral Soft Focus. Milestones to go back to: tags `kelp-cathedral-milestone-1` and
`-2`.

## What others can take

Each part below is Extruded Bubble's own today. Move one out when a second mode asks for it, not before, and say then
which of its assumptions go with it.

| Part | What it does | What ties it here |
| --- | --- | --- |
| Light grid (`extruded_bubble_light_grid.py`, `kelp_shade_*`) | Soft shadows of thousands of moving things from one broad opening, shared by surfaces and rays, 0.2 ms | the fan stands under the water's surface; what is laid in it is kelp |
| Relief tiles (`extruded_bubble_relief.py`) | Fine detail worked out once, with smaller copies that get rougher instead of smoother | nothing but the two recipes: the nearest to a shared primitive |
| Near layer (`NEAR_*`) | Solid things before the focus, blurred at their own place without a second scene | strips with a known half width |
| Grown plants (`kelp_plants`, `kelpStem`, `kelpLeaf`) | A population settled in compute once and bent in the vertex stage; nothing is sent per frame but the current | the rock's shape, the corridor the bubbles keep |

## Rules for changing it

- What decides a shape belongs to the compute entries, never to Python.
- A value that moves with the music never joins `kelp_layout_values`: the habitat would settle every frame.
- A new way for a plant to move goes into `kelpStem`, so stalk, leaves and light grid stay one.
- Keep the program without the habitat free of its passes: `test_without_the_habitat_the_program_has_none_of_it`.
- Anything new that lights or hides must hold from every side: no screen-space light, nothing that follows the camera.
- What a primitive makes better is offered to the older presets, shown as before and after clips first.
- The 17 October ruling against a seabed (T7 in [Target](Target.md)) stands for the mode without the habitat; the kelp
  goal picture is the operator's later, separate choice.
