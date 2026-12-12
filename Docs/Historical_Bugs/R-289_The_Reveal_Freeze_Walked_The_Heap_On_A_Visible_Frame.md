# R-289: The reveal's GC freeze walked the heap on a visible frame

Status: Fixed 12 Dec.

## Symptom

At the very end of every Settings exit's unpause the Visualizer stalled for a moment. The operator's 12 Dec run
(`--frame-trace`) shows a 341-352 ms frame gap (`[PERF_HUD] dt_max_ms`) in the same second as every reveal's
freeze (21:35:01, 21:35:38, 21:36:00, 21:37:24), right after `Exit reveal complete`. The start-up reveal ends with the
same freeze.

## Cause

`RuntimeGCPolicy.freeze_stable_generation` runs when the reveal ends, on the GUI thread, with the Visualizer presenting
again. `gc.freeze()` itself is O(1) (0.002 ms measured on 3.14.8), but the boundary then called `gc.get_freeze_count()`,
a walk of the whole permanent list: `freeze_boundary_ms=32.6` over the operator's ~816k-object heap (4-5 ms on a
compact synthetic heap of the same size; the real heap is fragmented). With `--frame-trace` the engine also took a heap
census before and after the freeze (`heap_census`: `gc.get_objects()` and a per-object type name, ~0.2-0.3 s), so the
diagnostic stalled the very frames the trace was recording.

## Fix

The freeze boundary is `gc.freeze()` and the threshold restore only. The frozen count is taken where the frozen set is
returned to the collector: at the thaw (behind the Settings exit's closed gates or inside a teardown) and at policy
stop; the `--frame-trace` census runs at the thaw too, after the unfreeze (the frozen set and its growth), and a failing
census is logged at debug, never raised into the teardown. No census exists without the trace. The rule's owner is
`Docs/Guardrails/Performance_Optimization_Contract.md` (the GC paragraph).

## Bar

`tests/test_runtime_perf_policy_contracts.py`: the freeze boundary calls only `gc.freeze` and `gc.set_threshold` (no
count), the thaw counts then unfreezes and reports the count; with the frame trace on, the engine's reveal freeze takes
no census and the thaw takes one; a re-freeze resets the count and a raising census leaves the thaw done. The in-situ
gap is read from the next run's `freeze_boundary_ms` and the reveal's `[PERF_HUD] dt_max_ms`.
