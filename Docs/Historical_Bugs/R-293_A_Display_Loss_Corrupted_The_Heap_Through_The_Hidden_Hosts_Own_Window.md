# R-293: A display loss corrupted the heap, because the native core's hidden host owned a window on its render thread

Status: fixed in the core 16 Dec (commit `be90f68a7`, no ABI change) and proven on real display losses.

## Symptom

A test process of the full suite died with `0xC0000374` (heap corruption) in Qt's event processing, 5 s after the TV
left the desktop (16 Dec, 03:54; `logs/evidence_chest/12_16_batch13_heap_corruption/`). The same files passed without a
loss.

Who could meet it: a process that has a hidden host (Settings, the Visualizer Studio, captures) **on OpenGL** when a
display leaves. On Vulkan, the default, the hidden host makes no window. It is not the cause of the operator's black
screen of 15 Dec (R-292).

## Cause

Windows sends a display change to every thread that owns a top-level window, and Qt's window procedure handles it on
that thread. An OpenGL QRhi needs a surface to be current on, which is a hidden window on Windows. Qt's threaded render
loop makes it on the GUI thread; a bare `QQuickRenderControl` makes its own wherever `initialize()` runs, and the core
ran that on `srpss-core-hidden-render`. So at a loss Qt removed and deleted the `QScreen` on the render thread. Every
slot of `screenRemoved` that lives on the GUI thread (Settings' Display tab, `DisplayManager`) was queued with a pointer
that was dead by the time it ran. It needs the GUI thread to be busy at that moment, which is why it was rare.

## Fix

`HiddenHost` (`native/core/src/host_adapter.cpp`) makes the surface on the GUI thread, lends it to the render control
for each `initialize()` and takes it back, so the device-loss rebuild (`resetRhi` deletes the surface it holds, on the
render thread) keeps the same one. It is deleted on the GUI thread after the QRhi. Same code on Linux, where X11 makes a
window too.

Rule: a thread of ours never owns a Qt window. Qt says so itself (`QOffscreenSurface::create`: "Expect failures").

## Proof

- The exact repeat, the TV lost for 8 s while one test blocks the GUI thread: the old core died in all five runs, the
  new core passed both (374 tests each).
- A widget's slot on a process with a live hidden host: both signals are now raised on the GUI thread, with a live
  `QScreen`.
- `tests/test_native_hidden_host_owns_no_window.py`: Windows' own list of the render thread's windows is empty after the
  first frame, after a forced device loss and on a second host. On the old core it names three.

## Method (`tools/display_loss_run.py`)

1. Times on every test line gave the test that ran at the loss: one that blocks the GUI thread for 8 s.
2. The loss aimed at that moment repeated the fault at the first try. No single earlier file was needed.
3. Under `cdb` the fault was an access violation in `QObject::property` from PySide's signal delivery, in a queued call:
   a queued `screenRemoved` can only come from another thread.
4. A direct slot on the raising thread named that thread, its three windows and its stack through `opengl32.dll`.
