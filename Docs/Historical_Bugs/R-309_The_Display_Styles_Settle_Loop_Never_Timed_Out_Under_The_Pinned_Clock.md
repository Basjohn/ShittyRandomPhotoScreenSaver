# R-309: The display styles settle loop never timed out under the pinned clock (2026-12-19)

**Status:** fixed in `tools/expanded_display_styles_evidence.py` (`settle_style`). Regression:
`tests/test_spectrum_offline_geometry.py::test_style_settle_deadline_fires_under_the_replays_pinned_clock`.

## What was seen

`test_expanded_style_diagnostic_replaces_canonical_fact_before_input` blocked forever, alone and in the chunked suite
(batch 08 killed at its 900 s limit). The faulthandler stack ended in `settle_style`'s `time.sleep`, not in the native
core: the hidden host's `frames()` returned every time.

## Cause

`render_mode` runs each style inside `deterministic_clock()`, which pins `time.monotonic` and `time.time` to the clip's
frame time. `settle_style` took its 20 s deadline from `time.monotonic`, so the deadline never passed and a style that
did not settle (here a test host whose scene has no overlay stage) looped for ever instead of raising. Commit b097c7743
(settle on a condition, replacing a fixed frame count) introduced the loop.

## Fix

The deadline is on `time.perf_counter`, which the replay clock leaves alone. The test's fake scene declares itself
settled (`style_settled`), and a new test proves the deadline fires under the pinned clock.

## Lesson

Anything inside `deterministic_clock` that waits on wall time takes its deadline from `perf_counter`, never
`time.monotonic` or `time.time`.
