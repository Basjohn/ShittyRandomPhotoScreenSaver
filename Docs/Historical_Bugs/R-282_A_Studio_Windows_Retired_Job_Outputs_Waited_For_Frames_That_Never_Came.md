# R-282: A Studio window's retired job outputs waited for frames that never came

Status: [~] fix candidate (ABI 63), proof pending. Plan: `Current_Plan.md` 13.1.

## Symptom (operator, 9 Dec)

Waveform fullscreen at 4K, the Studio opened, Custom changes made, then the return: the saver died before the return
fade completed. `native_faults.log` was clean. `screensaver.log`: `[LIFECYCLE_BARRIER] timeout
reason=settings_dialog_close ... native_work=[native_job_images_retiring: 3]`, then exit code 1
(`replacement_barrier_timeout`). Evidence `logs/evidence_chest/logsa1389a1fe52.zip`.

## Reproduction (12 Dec)

`tools/studio_harness.py --hidden --mode waveform_ribbon --switch-to none --workspace appearance --commit
waveform_ribbon_pulse_speed=12 --apply-preset "Sheet & Highlights=satin" --apply-preset "Sheet & Highlights=crystal"
--apply-preset "Sheet & Highlights=satin" --dwell 2.5 --setting widgets.spotify_visualizer.expanded_display_requested=true
--setting widgets.spotify_visualizer.preset_waveform_ribbon=7` times out the barrier on the same count of 3. The
harness's `native_in_flight` trace shows the 3 appear the instant the Studio window is destroyed and never drain
(`.artifacts/evidence/studio/harness/20261212_s131_trace2/`). The live Visualizer stays parked: not a collision.

## Cause

`ModeContent::releaseFront` (`native/core/src/mode_content.cpp`) retires a job output it showed into its window's
`WindowSurfaces`; the list is released at a later frame edge (`releaseRetired`) or, when the window's scene graph
goes, by an attached frame driver (`FrameDriver::onSceneGraphInvalidated`). The Studio's retirement detaches its
viewport's driver first (`disconnectEdges` drops that connection), then the window is destroyed: Qt deletes the nodes,
which retire their fronts, and no frame of that window follows. Nothing released the list, and the process-wide count
held the Settings close barrier, whose premise is that retiring work ends by itself
(`rendering/native/loader.py` `IN_FLIGHT_WORK`), to its timeout. Shared code: every mode whose content showed job
outputs (texture uploads) in a Studio window that retires this way.

## Fix

ABI 63: `WindowSurfaces::forWindow` connects the window's `sceneGraphInvalidated` (render thread, direct) and
`releaseAtInvalidation` releases the list there outside a frame after `QRhi::finish`, whether a driver is attached or
not. `job_counts` gains `job_images_released_at_invalidation`.

## Proof

- `native/core/python/job_service_check.py --rounds detached` (Vulkan): job-output fronts, the driver detached, the
  scene graph invalidated: the count released at invalidation grows and nothing is left retiring.
- The Studio harness's operator path in every job-output mode: `job_images_retiring` back to 0 at the Studio window's
  destruction and the Settings close barrier completes.
