# R-282: The Studio's preset tiles left job outputs retiring in a host that renders only when asked

Status: [~] fix candidate (ABI 63), proof on its last build pending. Plan: `Current_Plan.md` 13.1.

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
`WindowSurfaces` (`native/core/src/surfaces.cpp`), released at a later frame edge of that window (`releaseRetired`) or
at its scene graph's invalidation by an attached frame driver. The 3 stuck entries were not the Studio window's: they
were the process's hidden host's. Waveform's preset tiles render through the Studio viewport's snapshot route
(`ui/studio/native_viewport.py` `request_snapshot`, a `NativeFrameCapture` whose items live in the hidden host,
`rendering/quick/visualizer/native_capture.py`). The Studio's retirement closes that capture: its items are deleted and
one host frame runs, in whose sync the nodes die and retire their fronts. A hidden host renders only when Python asks
(`HiddenHost::renderFrames`); `requestFrame`'s `update()` never reaches it, so its retire list waited for frames that
never came and the process-wide count held the Settings close barrier, whose premise is that retiring work ends by
itself (`rendering/native/loader.py` `IN_FLIGHT_WORK`), to its timeout. Only a Studio whose adapter draws tiles or
rendered cards through the snapshot route and whose mode shows job outputs reaches it: Waveform today (Extruded
Bubble's rendered card uses the route but its content uploads no job outputs).

Found with the trace counters below and a read-only audit of the teardown path (12 Dec).

## Rejected attempts

- ABI 63 first build (`d9322f854`): the Studio window's `sceneGraphInvalidated` released its list with
  `window->rhi()`. Qt's render context drops the QRhi before it signals, so that is null there: nothing released
  (`20261212_s131_fixed_waveform`). Wrong registry besides.
- Second build (`cef21e9fc`): the QRhi of the window's last rendered frame was kept (`afterRendering`). Still the wrong
  registry; and one of two runs died with an access violation inside Qt (`QByteArray::resizeForOverwrite` under
  `QRhi::beginFrame` on a Quick render thread, mid-session; `python.exe.23136.dmp`, no SRPSS frame on the stack). Not
  attributed; the prime suspect is that kept pointer: an invalidation with an empty list returned before clearing it,
  so a later invalidation before any new frame could finish a deleted QRhi. Nothing keeps a QRhi across frames since.
- A hidden-host unit round (`job_service_check.py`, driver detached, `invalidate_scene_graph`) did not reproduce: its
  content's job images were released without passing through the retire list. Not kept.

## Fix (ABI 63)

- The owner: `HiddenHost::renderFrames` (`native/core/src/host_adapter.cpp`). Its frame is synchronous on every
  backend, so what its nodes retired in it is released at the frame's end, outside the frame
  (`WindowSurfaces::existing`, a lookup that never makes a registry).
- Every window: its registry notes the QRhi at `sceneGraphAboutToStop` and releases its list at
  `sceneGraphInvalidated`, after `QRhi::finish` (skipped on a lost device), driver or not; a retire after that edge
  goes to its service at once (as `~WindowSurfaces` leaves what it holds); a rendered frame or a new scene graph clears
  both. A hidden window that keeps its registry no longer holds a barrier. The frame driver's own invalidation release
  (`FrameDriver::onSceneGraphInvalidated`, N3.6) now gets that QRhi: for a window it never had one and never ran.
- Side defects from the audit, at the same owner: a registry's window connections are cut when it goes (they piled up
  on a long-lived window that made a registry again) and dead entries leave the window map.
- `job_counts` gains `job_windows_invalidated`, `job_images_released_at_invalidation` and
  `job_images_retired_after_invalidation`; `tools/studio_harness.py` traces them with `IN_FLIGHT_WORK`
  (`native_in_flight` events).

## Proof

- Reproduced on ABI 62 (`20261212_s131_trace2`): `job_images_retiring` 3 right after `studio_window_gone`, never
  drained, barrier timeout, exit 1.
- The operator's path on the fix (`20261212_s131_fix4_waveform`): the Studio window's 3 released at its invalidation,
  nothing left retiring, `[LIFECYCLE_BARRIER] complete reason=settings_dialog_close`, exit 0.
- Final build, every job-output mode's Studio (Waveform twice, Sphere, Extruded Spectrum, Neon Lake): see the plan
  box's evidence line.
