# R-NEW: a transition was first seen on its way (2026-12-27)

**Status:** [~] Fixed 27 Dec 2026 on the branch of ABI 98 (`rendering/quick/transitions/state.py`, `controller.py`,
`rendering/quick/render/native_background.py`, `transition_rehearsal.py`). In every build since the native core draws
the transitions (28 Nov), 5.2.1 too. Regression: `tests/test_native_background_layer.py`,
`tests/test_qtquick_transition_controller.py`, `tests/test_transition_rehearsal.py`,
`tests/test_qtquick_runtime_reality.py`.

## What was seen

Nothing anybody reported. The core's audit of 24 Dec read it in the code: the first frame of a transition's effect was
already some way into its course. Measured at 4K, with runs of 2 s: 1.6 to 3.4 % with the driver's pipelines stored, 2
to 12 % after an update or a new driver, and up to 18 % in the start's own transition. A soft beginning was cut away,
more of it the heavier the effect.

## Cause

A run's clock started when it was asked for. The core then uploaded the photo and made the effect's pipelines, and kept
the old photo on screen until they stood, as it should. Nobody told the clock. Only the runs with fields waited for
those, and they paid for it at their end, because the controller ended every run by the time it was asked for. No
picture was ever wrong, so no picture check saw it: they all set the place themselves.

## The fix

A run waits at its first place until the core says that its program was drawn; its course and its whole duration begin
there. Beside it the next run is drawn once, small and out of sight, while the photo before it stands, so the wait is
short. The photos' copies on the GUI thread went with it.

## Lesson

What waits for the graphics card must tell the clock it holds up. And a check that sets the place in a run cannot see
when the run is first seen: measure the first frame that was drawn, in the product.
