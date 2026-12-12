# R-283: The harness's frame grab freed its read-back under Qt (an access violation in QRhi::beginFrame)

Status: Fixed, merged 12 Dec (`2b3634f39`). Found while proving R-282 (12 Dec).

## Symptom

The Studio harness's operator path (`tools/studio_harness.py`, Waveform, the Appearance workspace, the Sheet &
Highlights presets) killed the saver with an access violation in 2 of 9 runs on R-282's branch (`cef21e9fc`, run
`20261212_s131_fixed2_waveform`; the keeper build, `20261212_s131_keeper_waveform_b`). It happened mid-session, at
the instant the third Vulkan device came up, which is the hidden host for the workspace's rendered cards
(`[VULKAN_DEVICE]` in `screensaver_qml.log`; the logs end that second). The GUI thread was idle in the event loop
(`native_faults.log`). It never happened in the product.

## Evidence

Minidumps `python.exe.23136.dmp` and `python.exe.2928.dmp`, read with `cdbX64.exe` (Qt ships no symbols, so names
are the nearest exports). Both crashed on a swapchain window's Quick render thread (`QThread::start`, Qt6Quick,
`QRhi::beginFrame`), in the same Qt6Gui function: Vulkan's `finishActiveReadbacks`, completing texture read-backs at
the start of a frame.
- Dump 1: `result->data.resizeForOverwrite(...)`, where the QByteArray's d-pointer was UTF-16 text
  (`0x0061006200320041`).
- Dump 2: Qt was copying `result->completed` into its callback list (64-byte elements; the std::function's impl
  pointer at `+0x38`), and the vtable read hit ASCII `#pragma ` (`0x20616d6761727023`).

In both, a `QRhiReadbackResult` had been freed and its memory reused (strings, shader text) while Qt still listed its
read-back. The core issued no read-back in those sessions: its keeper count `readbacks_kept` stayed 0 and probes were
off. So the result was Python's.

## Cause

`tools/d1_run.py` `_FrameGrab` reads a window's swap chain on its render thread (`afterRendering`). It records a
read-back with `request_back_buffer_read` and keeps the `QRhiReadbackResult` only as an attribute of the grab, until
a later frame of that window completes it. The Studio harness requests a grab every composite frame with a 1 s timeout
(`_request_studio_grab`) and drops the grab when it times out. When the Studio window rendered nothing for a while (its
own log: "preview gap 2352 ms ... window not rendering"), a grab timed out after recording its read-back. Python freed
the result, the hidden host's creation reused the memory, and the window's next frame completed the stale read-back
into it. This harness defect was there before R-282's branch; main simply did not hit it in 4 runs.

The core had the same lifetime hole: its storage read-back, the display move's storage capture (N3.9, a product path)
and its check read-back were held only by their source. See R-282's audit.

## Fix

- `tools/d1_run.py`: every result `request_back_buffer_read` records is kept in `_READBACKS_IN_FLIGHT` (under a lock)
  until Qt has filled it (a non-empty `pixelSize`), whoever drops the grab. `GRABS_ABANDONED_IN_FLIGHT` counts the
  old crash's precondition, and the Studio harness reports it as `grabs_abandoned_in_flight`.
- The core (`native/core/src/rhi_owned.h` `keepReadbackUntilDone`): every read-back the core starts is kept until QRhi
  completed it. This replaces the backdrop's orphan list and the scene targets' in-flight list, which were two copies of
  that rule, and covers the three read-backs that had none.

## Lesson

A `QRhiReadbackResult` belongs to Qt from the moment it is recorded until Qt completes it, at a later frame's
`beginFrame`, at `QRhi::finish`, or at the QRhi's destruction. An owner that can be dropped earlier, such as a request
object, a timeout, a replaced request or a dead source, must hand the result to a keeper rather than free it. A
freed-memory crash inside `QRhi::beginFrame` with text in the bad pointer is this defect.

## Proof

Thirteen runs in total, with no fault in any:
- Eight operator-path runs on the branch with `cdbX64` attached, set to write a full dump on a second-chance access
  violation (`20261212_s131_hunt_branch_0..7`). No dump was written. The old crash's trigger (a grab dropped while Qt
  held its read-back, `grabs_abandoned_in_flight`) fired in 4 of them.
- The five Studio runs on the cleaned core `385d1361` (`20261212_s131_dedup_*`), where the trigger fired once more.

Before the fix, the same path crashed 2 of 9 runs. From main after the merge, the five runs (`20261212_s131_main_*`)
are clean again, and the trigger fired in both Waveform runs.

The hunt also found the hidden Studio window taking the foreground: it asked for activation, which an empty region does
not prevent. It now carries `WindowDoesNotAcceptFocus`, and the dedup runs watched the foreground with no steal.
