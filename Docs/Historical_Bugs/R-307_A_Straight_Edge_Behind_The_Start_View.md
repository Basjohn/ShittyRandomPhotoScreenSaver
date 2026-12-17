# R-307: A straight edge behind the start view (2026-12-18)

**Status:** fixed in the Extruded Bubble backdrop (`rendering/gl_programs/extruded_bubble_program.py`). Evidence:
`.artifacts/evidence/visualizers/extruded_bubble/20261217_kelp_habitat/r307_seam_before_after.png` (left before, right
after; Ember Drift at the seam above, Deep Red Ocean turned half round below).

## What was seen

Turning Ember Drift or Deep Red Ocean round showed a straight vertical edge in the glowing smoke, with the clouds cut
off on one side of it. It sat directly behind the start view, so the home view never showed it.

## Cause

The smoke, its streaks, Ember Grain's grit and the haze's drift are laid out by the angle round the scene,
`atan(ray.x, -ray.z)`. That angle jumps from +pi to -pi directly behind the start view, so the noise read on either side
of that line came from places far apart.

## Fix

Near that line the patterns are read a second time with the angle counted on past pi (`aroundOn`) and the two readings
are blended (`aroundBehind`, both in the shared `COMMON` text). Everywhere else the first reading is kept as it was.
Deep Red Ocean's home view is pixel-identical. The smoke and grit patterns are each one function (`dustNoise`,
`emberGrainAt`), so the second reading uses the same code.

## Lesson

A pattern laid out by an angle round the viewer needs either a period that fits the circle or a blend over the wrap.
Orbiting makes every direction a view someone will see.
