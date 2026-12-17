# R-297: Neon Lake's crest lines swelled into solid patches (2026-12-17)

**Status:** fixed. Guard: `tests/test_neon_sky_map.py::test_the_look_ahead_keeps_the_points_column_of_the_screen`.

## What was seen

On Preset 3's and 5's near hills the glowing crest line swelled into solid patches with torn ends, and loose dashes lay
on the slopes below it. First noted as "thick solid streaks" on 17 Dec; the same patches were trimmed twice before (the
sixth and seventh fidelity passes) by narrowing the line and by pushing the copy back.

## Cause

The line is a second copy of the land, lifted a few pixels and hidden behind the real surface everywhere but at a crest.
To hide it on a slope, each point asks how much the land behind it rises on the screen. That look had two faults:

- it went one grid cell, and a broad near hill climbs the lift over several cells, so its face passed for a crest;
- it went along the camera's heading. Away from the middle of the picture, the land behind a point on the screen lies
  along that point's own column, which fans out: at the sides the look measured other land entirely.

Lengthening the look alone made the patches smaller and took real crests off Presets 1 and 2; only the direction
removed them.

## Fix

`basinColumnAway` gives each point its own column. Near land walks up to seven growing steps along it: past the lift,
the point is on a face (its copy is pushed behind and fades); over the top by more than half a lift, it is a crest and
keeps its line. Far land still looks once.

## Lesson

A test "in the view's direction" is right only in the middle of the picture. Take the point's own ray.
