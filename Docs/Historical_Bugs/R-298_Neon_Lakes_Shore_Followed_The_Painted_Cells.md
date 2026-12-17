# R-298: Neon Lake's shore followed the painted cells (2026-12-17)

**Status:** fixed. Guard: `tests/test_neon_shore.py`.

## What was seen

With the shore colours on, moving water on Presets 1 and 2 showed "sharp blocks instead of water like smooth curves"
(operator, 17 Dec). In stills: teeth along the far shore, a jagged bright patch at Preset 2's right end, and a ragged
line round Preset 3's and 4's coasts. The teeth had been noted as the open "far-shore sawtooth" since November.

## Cause

Four readers of the same land each found the water's edge their own way, all of them from the painted square cells:

- the glow and the waves' ease used the stored distance to the nearest painted cell above 0. That edge is square, and
  Preset 2 has wide land painted lower than the visible shoreline: covered by water, yet counted as bank;
- the line used a smoothed height contour, which still wobbled once a cell;
- the land's foot rose at the cells' own edge, a staircase of small walls. Seen low over the lake each one stood up as a
  tooth, and passing waves lit them in turn.

Earlier passes widened one reader's smoothing at a time, so the others still disagreed with it.

## Fix

One signed distance to one smooth shoreline (`rendering/gl_programs/neon_shore.py`), traced by three compute entries of
the native core once per land change and read by all of them. It averages the covered land under a wide bell, turns that
share back into a distance and is held within 0.4 of a cell of the painted contour, so no island or inlet is lost.

Two readers were nearly missed, and the older growth tests caught both: the Studio's terrain brush keeps its own copy of
the surface, and land past the authored grid took its foot from the grid's edge, which pressed far hills flat.

## Lesson

When several effects meet at one edge, give them one edge. Smoothing each reader apart leaves them disagreeing by less
than a cell, which low over the ground is many pixels.
