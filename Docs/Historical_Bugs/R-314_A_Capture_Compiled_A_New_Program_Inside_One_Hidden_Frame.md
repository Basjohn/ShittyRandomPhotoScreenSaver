# R-314: A capture compiled a new program inside one hidden frame, and the process ended under the driver (2026-12-24)

**Status:** fixed in `rendering/quick/visualizer/native_capture.py` (`capture_route_type`) and
`core/process_end.py`.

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

The capture's first record queues the compiles like every other. Once the core reports them done, what is left is made
in one record; every later build is treated the same. A process that let go of a wedged host ends itself with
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

## Lesson

A cache hides this kind of fault from every run but the first. A salted shader is a cold one, whenever it is wanted.

Python runs exit handlers last registered first. The first cure ended the process in the handler that closes the hosts,
registered late, and would have lost the user's last setting: whoever ends a process hard does it in the handler
registered first of all.
