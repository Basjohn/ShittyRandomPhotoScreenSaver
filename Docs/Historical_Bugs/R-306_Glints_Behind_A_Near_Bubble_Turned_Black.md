# R-306: Glints behind a near bubble turned black (2026-12-17)

**Status:** fixed in the native core's defocus step; needs a native module built after this commit. Guard:
`tests/test_native_post_stages.py`.

## What was seen

Columns of tiny black specks, some with an orange or yellow dot beside them, inside the largest bubble of Night Water
and other Extruded Bubble presets. They followed the strings of beads behind the bubble.

## Cause

A bubble close to the eye is drawn into a layer of its own, blurred by the lens, and laid over the scene as premultiplied
colour with "one minus alpha" of what lies behind. The blur adds up the shares of 64 wide and 32 fine taps. Where the
bubble covers a pixel fully, those shares come to a few hundredths more than one. What lies behind was then multiplied by
a small negative number. Ordinary water hides that, but a bead's glint is many times brighter than white, so it was taken
away several times over and the pixel went black, or kept one colour channel.

## Fix

The gathered cover is held to one (`defocus_gather.frag`, and the OpenGL copy in `rendering/quick/scene3d/defocus.py`).
The colour is left as it was, so nothing else in the layer moves.

## Lesson

A blur that estimates cover by sampling must not hand a cover above one to a blend. With light brighter than white in the
scene, an error of one hundredth is enough to show.
