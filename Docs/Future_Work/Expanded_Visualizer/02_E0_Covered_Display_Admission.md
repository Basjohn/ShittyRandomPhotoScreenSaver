# E0: the covered display's wallpaper

## Summary

What a display does with image changes while the fullscreen Visualizer covers it: it stays in every batch and changes by
a gentle Crossfade. Excluding it from the batch was built first and replaced. Plan 01 section E cites this page.

## Index

- [The constraint](#the-constraint)
- [Built: the covered display crossfades](#built-the-covered-display-crossfades)
- [Rejected](#rejected)
- [Cost](#cost)

## The constraint

One image change is one transaction across every selected display: the screensaver engine claims it, the queue moves,
and `DisplayManager` closes the batch only when every expected display has published and none is running. A display
cannot ignore `start_transition` or drop its completion, or the batch never closes; a running transition is never
cancelled. The expanded card is translucent, so the wallpaper under it is visible.

## Built: the covered display crossfades

Operator, 30 Nov: the backdrop under a translucent card should still change, gently.

- The covered display is an ordinary destination of every batch: the same edge, queue, decode, stagger, accounting,
  history and prefetch. On collapse the next batch runs the authored effect there.
- Only its effect differs: `DisplayManager._display_transition_spec` returns the batch's spec `as_crossfade()` for a
  screen in `_crossfade_only_screens()`, keeping the batch's duration, requested name and Random record.
- `crossfade_screens()` reads `ExpandedDisplayCoordinator.covered_unit` (one owner) and the pause owner (every selected
  screen while paused). It is frozen when a batch opens, so a cover edge never changes a running batch: a run started
  before the cover finishes under the card.
- Idle preparation warms Crossfade on the covered display and builds no authored run geometry for it.
- Each crossfaded screen logs `[TRANSITION][BATCH] covered screen=N runs Crossfade duration_ms=D (batch effect X)`
  (`paused` for `covered` while the saver is paused). It is a stated policy, not a silent fallback.
- Tests: `tests/test_expanded_visualizer_covered_crossfade.py`.

## Rejected

- **Excluding the covered display at batch admission** (built 8 Nov, replaced 30 Nov): it saved all work there, but left
  a static wallpaper under a translucent card. It needed a zero-target rule and a resume rule, and a Previous while
  covered rewound that display's history without changing its picture.
- **Publishing without an effect:** a hard cut under a translucent card.
- **Crossfade only as backdrop, decided by card opacity and material:** it needs a new owner of "is the wallpaper
  visible through the card", for at most 5 % duty.

## Cost

Measured 30 Nov on Display 1 at 3840x2160, expanded and covered: the Visualizer is untouched (90.0 revisions and 89.7
frames a second either way). A Crossfade runs the window at the display's refresh (about 163 frames a second against 93
at rest), which is the existing transition path. Over a 140 s interval with 7 s crossfades it adds about +0.3 to +1.1
points of 3D load on average. Evidence: `.artifacts/evidence/performance/expanded_crossfade/20261130_ab/`.
