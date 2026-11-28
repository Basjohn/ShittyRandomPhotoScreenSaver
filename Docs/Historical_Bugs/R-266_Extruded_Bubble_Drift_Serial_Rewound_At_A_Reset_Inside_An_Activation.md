# R-266 | Extruded Bubble's drift serial rewound at a reset inside an activation

**Status:** fixed 29 Nov 2026 (operator's 28 Nov 23:40 Vulkan run). Present since the drift step log (N5.6's compute
streams) met the native route's per-activation projector. Owner: `widgets/spotify_visualizer/extruded_bubble_simulation.py`
(`ExtrudedBubbleSimulation.reset`) and `widgets/spotify_visualizer/extruded_bubble_drift_log.py` (`DriftLog`). The
refusal is `DriftRecordProjector.project` (`core/visualizer_engine/extruded_bubble_native_schema.py`). Regression bar:
`tests/test_extruded_bubble_drift_serial_across_reset.py` (the old simulation fails it with the operator's exact
error). Evidence: `.artifacts/evidence/performance/perf_hud_native/20261128_operator_2340/`.

## Symptom

At the Waveform Ribbon to Extruded Bubble switch (23:43:45, activation 3), the native route failed three times with
NativeSchemaError "Extruded Bubble's drift serial went backwards within an activation" and the native item faded out,
then back in.

## Cause

1. The capture (`ExtrudedBubbleFrameRuntime.advance`) resets its simulation when its (render identity, source identity)
   token changes or its clock steps back. A new activation's first frames are captured before the audio source
   catches up, so the catch-up resets the simulation inside the same render activation.
2. The reset built a fresh `DriftLog`, whose step serial restarted at 1.
3. The native route keeps one projector per stream and activation, and it refuses any record whose last step serial
   is below the last one it projected. Every record failed until the new steps passed the old ones; with a short
   pre-catch-up run that was three records.

## Fix

A reset continues the old log's serial (`DriftLog(serial)`). The old families end and new ones are born at the next
step, exactly as a family admitted mid-stream is; their revisions were already globally unique.

## Why it hid

- It needs a reset after the native route has already projected drift steps of the same activation. The run's first
  switch into the mode (activation 1) did not fail, and why is not established; the switch back (activation 3) did.
- The failure lasts a few frames and the route fades back in, so it reads as a switch glitch.

## Lessons

1. A serial that consumers order by belongs to the stream, not to the object that happens to produce it: resetting
   the producer must not rewind it.
2. Test resets inside an activation, not only across activations.
