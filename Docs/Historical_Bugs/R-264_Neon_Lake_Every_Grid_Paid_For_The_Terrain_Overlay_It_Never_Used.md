# R-264 | Neon Lake: every grid paid for the terrain overlay it never used

**Status:** fixed 28 Nov 2026 (Current_Plan 1C.10 a, N5.5). Present since 1B.5 made all visible land paintable
(11 Nov 2026: the grid grows under a stroke, and cells past the authored origin are an overlay on the generated
landscape). Owner: `rendering/gl_programs/neon_lake_basin_program.py` (`_GRID_GLSL`'s `basinGrown()` and
`NEON_TERRAIN_ORIGIN`, `neon_program`); the renderer picks a build in
`rendering/quick/visualizer/implementations/shockwave_grid.py` (`_adopt_terrain`, `_program`). Regression bar:
`tests/test_neon_ungrown_programs.py` (the overlay's uniform is live in the program an ungrown grid draws with
before the fix, not after; the ungrown build draws the grown build's pixels, with a control that an inset origin
does change them). Evidence: `.artifacts/evidence/visualizers/shockwave_grid/dormancy/20261128_ungrown/`.

## Symptom

1B.5's own measurement (12 Nov) found React to Music off about 10% dearer than before 1B.5 (0.80 -> 0.89 ms
Preset 1, 1.60 -> 1.78 Preset 3), on terrains that never grew and with nothing painted. Five GL calls per frame were
also left unexplained.

## Cause

1. The overlay is chosen at run time: `basinGrown()` compared the `uTerrainOrigin` uniform with the whole grid, and
   the height, curve and base functions (`basinOriginHeight`, `basinOriginCurve`, `basinBase`, `basinCurve`)
   branched on it for every fragment and vertex.
2. A uniform branch is cheap, but the compiler cannot remove the code behind it. Registers and scheduling were sized
   for the overlay path, so every grid paid for it, grown or not. No shipped terrain is grown.
3. The five GL calls were 1B.5's per-frame `uTerrainOrigin` (x3 programs) and `uTerrainDelta` (x2) uploads. N1.6
   (change-only loose uniforms) had already removed them; today's frame issues neither.

## Fix

A grid that never grew (`terrain["delta"] is None`) draws builds of the same basin, sky and skyline sources with one
`#define NEON_LAKE_UNGROWN` after `#version`. In that build the origin is the constant whole grid and `basinGrown()`
is a constant false, so the compiler drops the overlay. A grown grid draws the old builds. Programs and their uniform
caches are keyed per build; layouts and values stay keyed by name.

Alternated in one PairedBench session (RTX 4090, 1300x750, 24 frames, 3/3 admitted): Preset 1 React to Music off
0.973 -> 0.867 ms, on 1.071 -> 0.942; Preset 3 off 1.833 -> 1.636, on 1.986 -> 1.759 (-11%, the gap 1B.5 opened).
CPU about the same. Pixels: before vs after stays within the MSAA repeat floor (a few thousand of 975k pixels at
1/255, as two renders of the same build).

## Why it hid

- The overlay was proved "invisible" by pixels, and pixels were the same. Its cost was measured once in a noisy
  session and noted, not attributed.
- The NVIDIA driver reports the `uTerrainDelta` sampler as active even in a build that never reads it, so a probe on
  that name says nothing. `uTerrainOrigin`'s liveness is the reliable signal.

## Lessons

1. A feature that only some data uses (a grown grid) belongs in a compile-time variant, not a uniform branch, when
   it sits in a per-fragment function.
2. Measure a dormancy claim alternated in one session, and attribute every new GL call when it appears.
