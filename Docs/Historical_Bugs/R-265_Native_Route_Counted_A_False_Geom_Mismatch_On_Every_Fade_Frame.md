# R-265 | Native route counted a false geom! mismatch on every fade frame

**Status:** fixed 29 Nov 2026 (Current_Plan N5.2h, native PERF HUD pass). Present since the Visualizer's native
route landed. Owner: `rendering/quick/scene_controller.py` (`_apply_visualizer_presentation_items`) and
`rendering/quick/visualizer/item.py` (`set_presentation`). The count is
`VisualizerSnapshotBridge.presentation_mismatch_count` (`widgets/spotify_visualizer/render_bridge.py`). Regression
bar: `tests/test_visualizer_native_presentation_one_sync.py` (restoring the old scene controller fails it on the
extra sync with the old record). Evidence: `.artifacts/evidence/performance/perf_hud_native/20261128_operator_2340/`.

## Symptom

On Vulkan, the PERF HUD's `geom!` count rose in steps (0 -> 39 -> 75 -> 115 -> 154 in the operator's 28 Nov run)
at each expanded-display toggle, with nothing wrong on screen. OpenGL never showed it.

## Cause

1. The scene handed the Visualizer item the new scene opacity first and the new layout record second.
2. On the native route every item update syncs at once on the GUI thread, so a sync ran between the two calls: new
   opacity against the old record, while the bridge already held the frame published for the new record.
3. The bridge refused that frame as a layout mismatch and counted it. Each frame of a fade-through cost one false
   `geom!` and one extra native sync. OpenGL's deferred update coalesced the two calls, which hid the order.

## Fix

`set_presentation(presentation, scene_opacity=...)` takes both in one sync. An opacity-only change on an equal record
still syncs once.

## Why it hid

- The native PERF HUD showed no values at all until the same pass, and `geom!` was read as noise from the mode switch.
- `tools/frame_trace_cadence.py` could not see native draws, so no trace tied the count to fade frames.

## Lessons

1. When an owner applies two linked values to an item that may sync immediately, hand them over in one call.
2. A diagnostic counter that rises with no visible defect is a defect in itself until it is attributed.
