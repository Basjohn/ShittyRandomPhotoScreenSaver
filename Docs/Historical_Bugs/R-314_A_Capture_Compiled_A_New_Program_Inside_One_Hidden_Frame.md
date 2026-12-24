# R-314: A capture compiled a new program inside one hidden frame, and the process ended under the driver (2026-12-24)

**Status:** fixed in `rendering/quick/visualizer/native_capture.py`, `rendering/quick/bootstrap.py`
(`_hold_windows_to_vulkan`) and `core/process_end.py`. The first cure left one way open, closed the same day: see
[Again](#again-a-plain-scripts-capture).

## Seen

23 Dec, the first run of `tests/test_concrete_rain_mode.py` after a new bake: its eight picture tests failed, then the
process ended with an access violation (0xC0000005) and nothing in Windows' event log. The next run passed 46 of 46. It
never came back, because only a program the driver has never seen brings it.

## Cause

Two faults in a row.

1. A capture asked the core for all of a program in one record, from its first record on. That record does not wait for
   the core's own compile threads, so the render thread compiled every shader itself, inside one hidden frame, while the
   threads compiled the same ones. Concrete Rain's street takes 16 s of it on a quiet machine and more after a bake that
   changed them all. Past 60 s the frame wedges its host, and the process has only that one: every later capture
   refused.
2. A wedged host cannot be joined, its render thread is still inside the driver. The process then unloaded the driver
   under it.

R-312 had taught the product to wait for the compile threads. The capture's route was the one left out.

## Fix

The capture's first record queues the compiles like every other. Once the core reported them done, what was left was
made in one record; that half is gone again (below). A process that let go of a wedged host ends itself with
exit code 3 (`WEDGED_EXIT_CODE`) and without unloading the driver, as its very last act: `core/process_end.py`
registers its exit handler before any other of ours, so the settings writer, the workers and the log have closed.

## Proof

Cold without touching the driver's cache: the mode's own shader, baked with a number no driver has seen.

- `tests/test_native_capture_cold_build.py`: Bubble's fragment. Before, the render thread's longest create was 322 ms of
  a compile of 301; now it is under a quarter of it.
- Concrete Rain's street, by hand, a frame allowed 2 s. Before: wedged at the second frame, and the process ended with
  0xC0000005, the crash of 23 Dec. Now: drawn after 6.4 s, 16.4 s of compiling on the core's threads, the longest hidden
  frame 0.14 s.
- `tests/test_native_hidden_frame_deadline.py`: a process whose render thread never came back ends without waiting for
  it, its report printed and a settings write that was under way on disk. The same by hand with the thread inside the
  driver's compile, whichever of Qt and the settings writer was imported first.

## Again: a plain script's capture

**Seen**, 24 Dec, after that fix: a script that started the backend with `tools.tool_backend.start_tool_backend()` and
captured Concrete Rain ended every time with "frame 3 did not finish within 60 s", the graphics card idle. Through the
tests' fixture the same capture took 5 to 11 s.

**Causes**, two that needed each other:

1. The script never called `configure_quick_graphics()`. Qt's windows then have the API Qt picks, Direct3D 11 on
   Windows, while the backend's owner reported Vulkan. On Direct3D the core has no compile threads.
2. The first cure read "nothing is left to compile" from a count of zero, which is also what a core without compile
   threads reports. So it asked for all 29 waiting programs in one record, and the render thread compiled them in that
   one frame. Nothing kept what it had compiled, so the next start was as cold.

**Fix.** The Vulkan start puts Qt's windows on Vulkan itself and logs a warning where the process had not; if a window
exists on another API already, it refuses with that reason. A capture never asks for a whole build in one record: it is
made a record's budget at a time, as on the screen, and `capture()` waits as long as units are being made. That holds
wherever the core has no compile threads, OpenGL and a card with one queue among them.

**Who was hit.** Scripts only. The saver, the Studio and the showcase tool configure the graphics before the
application, and the Studio's own route never asked for a build in one record.

**Proof.**

- The script that stalled, unchanged: both streets' 70 frames each in 8.3 and 7.9 s, the start of Python included.
- A plain start with an empty cache file of its own: drawn 4.7 s after the script began with both streets, the longest
  create in a frame 25 ms. The driver's own store knew the shaders by then; a driver that knows none of them is what
  the salted shader stands for.
- What the one record was worth: nothing. The same frames made both ways are the same to the bit (Concrete Rain, the
  Waveform and Bubble on Vulkan, Bubble on OpenGL), and only the Waveform's first capture is slower, by 0.1 to 0.4 s.
- `tests/test_quick_backend_owner.py` (a start nobody configured; a window made first) and
  `tests/test_native_capture_cold_build.py` (the core is watched through a cold capture; the limit is renewed by each
  unit). All four fail on the sources before the change.

**Not covered:** the pipeline of the Waveform's stones is still made in a frame, by the core
([side defect](../Tasks/SideDefects.md)). The replay tools still ask for a build in one record, on purpose: their hashes
must not follow the cache.

## Lesson

A count of zero says "done" and "never begun" alike. Whoever reads it as "done" has to know that the counting took
place.

A cache hides this kind of fault from every run but the first. A salted shader is a cold one, whenever it is wanted.

Python runs exit handlers last registered first. The first cure ended the process in the handler that closes the hosts,
registered late, and would have lost the user's last setting: whoever ends a process hard does it in the handler
registered first of all.
