# R-282: The Studio's preset tiles left job outputs retiring in a host that renders only when asked

Status: Fixed (ABI 63), merged 12 Dec (`2b3634f39`; main's module built from `c20fca35`).

## Symptom (operator, 9 Dec)

Waveform fullscreen at 4K, the Studio opened, Custom changes made, then the return: the saver died before the return
fade completed. `native_faults.log` was clean. `screensaver.log`: `[LIFECYCLE_BARRIER] timeout
reason=settings_dialog_close ... native_work=[native_job_images_retiring: 3]`, then exit code 1
(`replacement_barrier_timeout`). Evidence `logs/evidence_chest/logsa1389a1fe52.zip`.

## Reproduction (12 Dec)

`tools/studio_harness.py --hidden --mode waveform_ribbon --switch-to none --workspace appearance --commit
waveform_ribbon_pulse_speed=12 --apply-preset "Sheet & Highlights=satin" --apply-preset "Sheet & Highlights=crystal"
--apply-preset "Sheet & Highlights=satin" --dwell 2.5 --setting
widgets.spotify_visualizer.expanded_display_requested=true --setting
widgets.spotify_visualizer.preset_waveform_ribbon=7` times out the barrier on the same count of 3. The harness's
`native_in_flight` trace shows the 3 appear the instant the Studio window is destroyed and never drain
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
  `window->rhi()`: the wrong registry (the stuck entries were the hidden host's, which never invalidates), so nothing
  was released (`20261212_s131_fixed_waveform`). It was then misread as a null `window->rhi()`; that reading was
  wrong (below).
- Second build (`cef21e9fc`): the QRhi of the window's last rendered frame was kept (`afterRendering`). Still the wrong
  registry, and that pointer could outlive its QRhi (an invalidation with an empty list returned before clearing it).
  Nothing keeps a QRhi across frames since.
- A hidden-host unit round (`job_service_check.py`, driver detached, `invalidate_scene_graph`) did not reproduce: its
  content's job images were released without passing through the retire list. Not kept.

## The access violation seen once on the second build

One of two runs on `cef21e9fc` died mid-session (around the Appearance workspace switch) with an access violation
inside Qt: `QByteArray::resizeForOverwrite` under `QRhi::beginFrame` on a Quick render thread, the bad pointer UTF-16
text (`python.exe.23136.dmp`, no SRPSS frame on the stack). That is QRhi completing a readback at the start of a frame
(Vulkan's `finishActiveReadbacks` resizes `result->data`) into a `QRhiReadbackResult` whose memory was freed and
reused: a readback dropped while in flight. The audit of every readback the core starts (12 Dec): the backdrop (an
orphan list), the scene targets (an in-flight list), the probe (finishes before release) and the hidden host (finished
in place) were safe; the storage readback, the display move's storage capture (N3.9, a product path) and the check were
held only by their source, so a replaced request or a source gone freed one under QRhi. Not proved to be that run's
readback (Qt ships no symbols); it is the only mechanism in the core that matches the signature. Fixed at one owner:
`keepReadbackUntilDone` (`rhi_owned.h`) keeps every readback from its start until QRhi completed it, whoever drops it;
the backdrop's and the scene targets' copies of that rule are deleted. `job_counts`' `readbacks_kept` shows it.

The QRhi at the invalidation, checked against Qt's source and binary (12 Dec). Sources: qtdeclarative 6.8,
`qsgthreadedrenderloop.cpp`, `qsgdefaultrendercontext.cpp` and `qquickwindow.cpp`. Binary: Qt 6.12.1's
`Qt6Quick.dll`. The window's `sceneGraphInvalidated` is a direct connection from its render context's `invalidated`.
`QSGDefaultRenderContext::invalidate` clears the context's own QRhi and then emits. The render thread's
`invalidateGraphics`, and `teardownGraphics` (device loss, destruction), destroy the QRhi only after that, and only
then clear the window's. `QQuickWindow::rhi()` reads that member, `QQuickWindowPrivate::rhi`, directly: the dll's code
is `mov rax,[rcx+8]; mov rax,[rax+3B0h]; ret`. So `window->rhi()` is alive in `sceneGraphInvalidated` on every path.
An earlier draft of this fix assumed it was null there, noted the QRhi at `sceneGraphAboutToStop` and passed that to
the frame driver. Both were redundant and are removed. The frame driver's own invalidation release
(`FrameDriver::onSceneGraphInvalidated`, N3.6) had the window's QRhi all along. The device-loss slot
(`host_adapter.cpp`) rests on the same fact.

## Fix (ABI 63)

- The owner: `HiddenHost::renderFrames` (`native/core/src/host_adapter.cpp`). Its frame is synchronous on every
  backend, so what its nodes retired in it is released at the frame's end, outside the frame
  (`WindowSurfaces::existing`, a lookup that never makes a registry).
- Every window: its registry releases its list at `sceneGraphInvalidated` with `window->rhi()` (alive there, above),
  after `QRhi::finish` (skipped on a lost device), driver or not; a retire after that edge goes to its service at once
  (as `~WindowSurfaces` leaves what it holds); a rendered frame clears that. A hidden window that keeps its registry no
  longer holds a barrier.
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
- `3d12af35` (the registry fixes), every job-output mode's Studio (`20261212_s131_final_*`: Waveform twice, Sphere,
  Extruded Spectrum, Neon Lake): each Studio window released its own job images at its invalidation (3, 3, 2, 2, 1),
  nothing stayed retiring, the barrier completed, exit 0, no fault.
- The readback keeper's build, the same five runs (`20261212_s131_keeper_*`): Waveform b hit R-283's harness defect (an
  access violation, not this bug). After that fix and with the redundant QRhi note removed (`385d1361`), the five runs
  `20261212_s131_dedup_*` all pass. Released at invalidation: 3, 3, 2, 2 and 1, the same as before, now through
  `window->rhi()` alone. Left to services: 0 in every sample.
- From main after the merge, on its own ABI 63 module (`c20fca35`): the same five runs (`20261212_s131_main_*`) complete
  with no failure and a header-only fault log, nothing took the foreground, and Waveform's canonical L and P runs are
  identical to the store (`.artifacts/evidence/native_core/fast_proof/20261212_abi63_main_canonical/`).

## Found later: the frame before was still the GPU's (23 Dec 2026, mended in ABI 88)

The release at the end of a hidden host's frame rested on "its frame is synchronous". That holds for the frame itself
only: the end of an offscreen frame waits for its own commands, and the frames before it are left to complete on their
own. A picture retired one frame after its last use was destroyed while that earlier frame still counted as running:
five of ten job-thread swaps in `job_service_check.py --rounds swap` raised `VUID-vkDestroyImage-image-01000`, always in
the frame after the handover, on ABI 87 and 88 alike. The runs between 12 and 23 Dec had no validation layer, so nobody
saw it. `HiddenHost::renderFrames` now calls `QRhi::finish` before it releases, and only when something is retiring.
Only hidden hosts were affected (Studio previews and captures); a real window releases after its frames in flight.
