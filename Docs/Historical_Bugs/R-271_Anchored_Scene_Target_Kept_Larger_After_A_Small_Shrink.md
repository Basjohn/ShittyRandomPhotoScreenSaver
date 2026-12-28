# R-271 | An anchored scene kept a larger target after a small shrink: Extruded Bubble's bubbles cut flat after an Edit Save

**Status:** fixed 6 Dec 2026 in the native core (`141d4c721`). Verified on the hidden host: kept and fresh routes
pixel-identical after the shrink and the overshoot (`.artifacts/evidence/settings/eb_viewport_shrink_fix_20261206/`).
Owners: `native/core/src/scene_targets.cpp` `anchoredAllocation` and `SceneTargets::sync`, `native/core/src/
mode_program.cpp` `sceneAnchor`; the core answers for it (`scene_target_next_allocation(...,
anchored=True)`). Regression bar: `tests/test_visualizer_edit_save_resize_refresh.py` (the target after an Edit drag
equals a fresh activation's; control: the shrink rule keeps a target a bucket taller). Operator evidence:
`.artifacts/evidence/settings/operator_run_20261206_134954_viewport/` (screenshot, logs, SHA-256 manifest).

## Symptom

After an Edit Save made the Visualizer card a little shorter, Extruded Bubble drew its bubbles cut flat and lost its
small ones. It stayed broken until the mode was switched or the app restarted. The logged geometry was correct: the
parent rects matched before and after and the geometry-mismatch counter stayed at 0.

## Cause

`sceneAnchor` tells every pass of an anchored scene (a program with a composite step) that its target is the item's
64 px bucket (`u_target_px`), and the passes place the scene and read their captures over that bucket. The shared
target rule `nextAllocation` grows to the needed bucket but shrinks only once the needed size falls two or more
buckets below. That hysteresis is right for the free-standing targets it was written for. After a shrink of less
than two buckets (900 -> 883, or 742 -> 900 -> 883 on the hidden host), the allocation stayed a bucket larger than
the bucket the passes were told. They drew and sampled over rows the composite never shows, and the bubbles' lower
parts fell outside it.

A mode switch repaired it because it makes a new allocation. A same-mode re-activation did not, because it keeps
the allocation.

## Fix

An anchored scene's surface-sized targets take `anchoredAllocation`: exactly the needed size's bucket, in both
directions, as a fresh activation allocates them. Other targets keep `nextAllocation`.

## Why it hid

- Every geometry reading agreed (parent rects, HUD mismatch counter, logged extents), because the fault sat below
  them, in the gap between the allocation and the bucket the passes were told.
- It needed a shrink of less than two buckets. Growth, fresh activations and larger shrinks were whole.
- The first assumption was that Settings caused it. The log timing ruled that out (the Save at 13:49:00 came before
  either Settings visit).

## Lessons

- Two owners of one size (the allocation rule and the anchor that tells passes the size) must not disagree. Where a
  pass is told its target size, the allocation must be that size.
- "A full reinit fixes it" means retained state differs from fresh state. Compare a kept route with a fresh one at
  the same size before tuning the mode.
- Matching geometry logs do not prove the rendered content is right. Compare pixels (kept vs fresh) on the hidden host.
