# R-305: Bubbles behind a faded one turned into black discs (2026-12-17)

**Status:** fixed in Extruded Bubble's packs. Guard: `tests/test_native_eb_shaders.py`
(`test_what_overlaps_counts_by_how_solid_it_is`).

## What was seen

In Night Water, flat dark discs and dark strings hung in the water at the left, in a round area with a sharp edge. They
moved like bubbles. Found while the clear bubbles were being compared with the old ones; the operator had not reported
it.

## Cause

Overlapping glass is averaged, not sorted: each layer is weighted by how near it is (McGuire and Bavoil's blended
transparency, `SCENE_OIT_GLSL`). A bubble that comes to the eye hands over to the near layer and fades in the glass pass
until a few hundredths of it are left. Its weight did not fade with it: at the eye it reached 3000, against about 2 for
a bubble ten units off. The average therefore took its colour, which is almost none, from the faded giant, while the
coverage came from the solid bubble behind it. That is a dark disc the shape of the far bubble, everywhere inside the
giant's outline.

## Fix

A layer counts by how much of it there is: the weight is held to 60 and multiplied by the square of its alpha
(`_OWN_WEIGHT` in `rendering/native/extruded_bubble_shaders.py`, put into every transparent pack). The bubbles are back
where the discs were and nothing else in the frame moved. The sorted packs never had the fault: they do not average.

## Lesson

In a weighted average, a layer that is fading out must lose its weight faster than its coverage. `SCENE_OIT_GLSL` itself
is unchanged, so the Ribbons keep their look. A new mode that fades things at the eye needs the same weight.
