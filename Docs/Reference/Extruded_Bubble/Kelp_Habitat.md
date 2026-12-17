# Extruded Bubble: the Kelp Habitat

## Summary

Rock slopes with rooted kelp at both sides of an open valley, standing in the mode's own water. It is off by default and
turned on by Kelp Habitat (Settings, Kelp Habitat bucket). The native core makes all of it: two compute entries settle
the ground and the plants once a change, three draws bend and light them each frame. It is Vulkan only; on OpenGL the
mode draws as it always did and the control says why. The goal picture, the open work and the checks are in
[N6.2](../../Tasks/Design/N6_2_Geometry.md).

## Index

- [Who does what](#who-does-what)
- [The ground](#the-ground)
- [The plants](#the-plants)
- [The current](#the-current)
- [Light and water](#light-and-water)
- [Order in the frame](#order-in-the-frame)
- [Controls](#controls)
- [Rules for changing it](#rules-for-changing-it)

## Who does what

| Piece | Owner |
| --- | --- |
| Shader texts, grid and counts | `rendering/gl_programs/extruded_bubble_habitat.py` |
| Packs (`eb_kelp_*.qsb`), member names (one name, `habitat`, for all three draws) | `rendering/native/extruded_bubble_shaders.py`; bake with `tools/eb_native_shaders.py --write` |
| Passes, buffers, the variant with and without it | `rendering/native/extruded_bubble_program.py` (`variant_of`: samples, habitat) |
| Settings to values, the layout key, the current | `rendering/native/extruded_bubble_values.py` (`kelp_layout`, `kelp_current`, `kelp_counts`) |
| Record fields (version 3) | `core/visualizer_engine/extruded_bubble_native_schema.py` |
| Tests | `tests/test_extruded_bubble_kelp.py` |

Python sends the layout key, the current's four numbers and the settings. It builds no geometry and sends no mesh. With
the habitat off the program has none of its passes or buffers, and the record's habitat fields are declared unread.

## The ground

One height function of the fixed world (`kelpHeight`): a valley that wanders along the view, a climb at each side that
never reaches the surface, ledges, and rounded stones packed in warped cells at three sizes. The `ground` entry samples
it on a 384 x 320 grid, fine where the bubbles are and wide beyond them, and keeps each node's height, normal and how
hollow it lies. The draw reads that buffer as strips, with the back faces culled, so an eye inside a slope sees the
water.

A bowl of open water is kept round the home view in every layout: the camera can stand no lower than -5 and the ground
there stays below -5.5.

## The plants

Plants come in stands. A stand picks its place from a seeded sequence, its plants theirs round it, and each keeps the
first place that is a root zone: not too steep, not too high, out of the open corridor, not in the home view's face.
Three kinds share one record: tall kelp beside the corridor, low kelp in the valley (one stand in four) and tufts, half
of them fine wiry growth. Kelp Density draws the stands one after another, the newest part grown, so moving it never
pops one in.

A stalk is a ribbon that faces the eye and is shaded round. A leaf is a strip five points wide in closed form: it leaves
the stalk upward, arches over and hangs, with margins that ruffle. Its base is the stalk's own bent point, so a leaf
cannot come loose whatever the current does.

## The current

`kelpStem` bends the rest pose each frame from four numbers: the sway's phase (the scene's own motion phase, so the kelp
rests when the scene does), the lean (Current, and Phrase Bend with the held passages), the sway's width and the flutter
(Hit Flutter with the hits). A root never moves, the tip moves most and latest, the length is kept, and kelp that would
break the surface trails along under it. Nothing here feeds back into the bubbles, and no existing follower was changed.

## Light and water

Everything is lit from the bright window in the surface over the valley (the emitter itself under Deep Light), so both
sides are lit from the middle. The light comes in slow patches, so a few leaves catch it while their neighbours stay
dark. A leaf is thin: light behind it comes through it, most at its margins and least at its midrib (Leaf Glow). Rock is
nearly black with small wet points. The water between the eye and a surface veils it through `basinMedium`, the one
function the backdrop draws its own water with, and the light shafts gather in front of it with distance.

## Order in the frame

Backdrop, rock, stalks, leaves, specks, then the capture, the glass and the near layer. The habitat replaces the water
behind it and its glow, and writes the scene's depth. With it drawn, the specks are tested against that depth, as the
glass always was. The bubbles' mirror cube has no depth, so the kelp is not reflected in them, and the blurred near
layer is laid over the scene, so a near bubble always covers a leaf.

## Controls

Kelp Habitat (on or off), Kelp Density, Kelp Height, Leaf Size, Kelp Colour, Leaf Glow, Current, Phrase Bend, Hit
Flutter, Rock Slopes, Boulders and Layout (24 arrangements). Only Layout, Rock Slopes, Boulders and Kelp Height settle
the habitat again; the rest are read as it is drawn.

## Rules for changing it

- What decides a shape belongs to the two entries, never to Python.
- A value that moves with the music never joins `kelp_layout_values`: the habitat would settle every frame.
- A new way for a plant to move goes into `kelpStem`, so stalk and leaves stay one.
- Keep the program without the habitat free of its passes: `test_without_the_habitat_the_program_has_none_of_it`.
- The 17 October ruling against a seabed (T7 in [Target](Target.md)) stands for the mode without the habitat; the kelp
  goal picture is the operator's later, separate choice.
