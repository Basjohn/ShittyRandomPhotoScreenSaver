# R-268 | Qt Quick's Vulkan pipeline cache was never written

**Status:** fixed 29 Nov 2026 (found by the lead 22 Nov, after the operator asked "No Vulkan pipeline cache?").
Present since the first Vulkan window: Qt's automatic cache never ran for an SRPSS window. Owner:
`native/core/src/pipeline_cache.cpp` (`useQtQuickPipelineCacheFile`), called by `VulkanDevice::applyTo`
(`vulkan_context.cpp`) for every window the core hosts. Regression bars:
`tests/test_native_core_pipeline_cache.py::test_qt_quicks_own_file_is_named_on_the_configuration_absent_present_and_unusable`
(on the built module, with Qt's own configuration as the control) and
`::test_every_hosted_vulkan_window_names_qt_quicks_own_file` (the wiring, with three negative controls). Evidence:
`.artifacts/evidence/visualizers/spectrum/live_check/20261129_n36_{cold,warm,control}/`.

## Symptom

`%LOCALAPPDATA%/ShittyRandomPhotoScreenSaver/SRPSS/cache/qtpipelinecache-x86_64-little_endian-llp64/` held the core's
job-thread file `srpss_core_vulkan` but never `qqpc_vulkan`. Every pipeline built on Qt Quick's QRhi, which is nearly
every mode and transition pipeline, was compiled again on each Vulkan launch.

## Cause

1. Qt Quick skips its automatic pipeline cache for a window whose flags contain `Qt::Dialog` or `Qt::Popup` bits
   (Qt 6.12 `qsgrhisupport.cpp:991-995`; loading is skipped for `Qt::SplashScreen` too, `:986-989`).
2. Every SRPSS display window carries those bits: `rendering/quick/state.py`'s `QuickWindowPolicy` gives it
   `Qt::SplashScreen` or `Qt::Tool`.
3. So the window's QRhi was made without `QRhi::EnablePipelineCacheDataSave` (`:1137-1161`), its
   `pipelineCacheData()` was empty (`qrhivulkan.cpp:5757`), and Qt's teardown removed the automatic file instead of
   writing it (`:1064-1078`).

## Fix

Explicit file names are not subject to the window's flags (`:1009`, `:1054`, `:1137`). Before a hosted window's QRhi
exists, the core names Qt's own file, `<pipelineCacheDirectory()>/qqpc_vulkan`, as both the save file and the load
file on the window's `QQuickGraphicsConfiguration`. It makes the directory and creates the file empty if it is absent
(`QIODevice::NewOnly`, never truncating it). If the directory cannot be made, it sets nothing. Qt still does all the
checks and the write itself: it refuses a blob from another driver, vendor, device or cache UUID, saves only at an
orderly QRhi teardown (never after a device loss), and writes through `QSaveFile`. The window's host state reports
what was named (`qt_pipeline_cache`).

Proof (29 Nov, three invisible 20 s Vulkan live checks, Spectrum preset 1):

- Cold, with the file deleted: `qqpc_vulkan` was written at exit, 557,824 bytes.
- Warm: it was loaded and saved again at exit, with the same size.
- Control, deleted again: it was written again.

Launch to first frame was about 4 s in all three runs at the log's 1 s resolution. On this machine the driver's own
shader cache seems to absorb most of the compile cost, so no launch-time gain is claimed.

## Why it hid

- The core's own file sat in the same folder, so the folder looked populated.
- Qt removes its automatic file instead of leaving a stale one, so nothing showed that a write had been skipped.
- The flags that turn the cache off are window policy, set far away in Python, not anything in the Vulkan setup.

## Lessons

1. Qt features keyed on the window type (`Qt::Dialog`, `Qt::Popup`, `Qt::SplashScreen`) follow every window that
   borrows those bits for its stacking. Name explicitly what an automatic path would have chosen.
2. To check that a cache works, look for its own file by name, not for a populated folder.

## Not fixed

- OpenGL display windows have the same flags, so they get no automatic `qqpc_opengl` either. The file seen on 22 Nov
  is gone today, which fits Qt's teardown removing it. OpenGL is leaving at NF, so it was not fixed.
- Several displays share one file, and the last window to close wins, as with Qt's automatic file.
