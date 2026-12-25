# R-316: two modes drew nothing on Performance and KAK (2026-12-26)

**Status:** Fixed 26 Dec 2026 in main (`rendering/gl_programs/scene3d.py::scene_samples`). Not in 5.2.1 or older.
Regression: `test_every_3d_quality_builds_the_program...` in `tests/test_native_neon_lake_program.py` and
`tests/test_native_extruded_spectrum_program.py`, and `tests/test_native_scene_targets.py`.

## What was seen

Neon Lake and Extruded Spectrum showed an empty card with 3D Quality on Performance or KAK. Nobody had reported it; the
lead's load figures for Guided Setup found it, because they ask for every quality.

## Cause

Those two levels have no multisampling, and `scene_samples`, the one owner of that request, answered 0 for them. For the
old OpenGL renderer 0 meant "draw without". The native core's targets take 1 to 8, so the program was refused with "a
target requests 1 to 8 samples" and the card faded out. Extruded Bubble and Sphere had asked for "at least 1" each on
their own; the other two never did. A test held the wrong answer in place: it compared the request with the expression
it had before the core, not with what the core draws.

## The fix

The owner never answers below 1, and the "at least" is gone from its callers. The new tests build both modes' programs
at every quality; with the old answer put back, all 18 cases on Performance and KAK fail. Both modes were drawn and
looked at on High, Performance and KAK.

## Lesson

A value that means "none" for one renderer is not a value for the next. A choice a user has needs a test that takes
every one of its values through to a program, not only the default.
