# Qt 6.12 / PySide6 6.12: what it gives SRPSS

## Summary

What is still worth using from Qt and PySide 6.12, what to watch after the upgrade, and what could not be read (Qt's
documentation and changelogs, 12 Nov 2026). A reference, not a work queue.

## Index

- [Worth using](#worth-using)
  - [Watch](#watch)
  - [Could not confirm](#could-not-confirm)

## Worth using

Qt's full `changes-6.12.0` files for qtbase and qtdeclarative were unreachable; this is from What's New, class pages,
the PySide changelog and the release post. Indirect and multi-draw, device-fault reporting and VRS are used by the core
(`Docs/Tasks/NativeCore.md`, the [performance research](Native_Core_Vulkan_Performance_Research.md)).

1. `QQuickWindow::devicePixelRatio` and `devicePixelRatioChanged` (6.11) for mixed-DPR logic;
   `QQuickGraphicsConfiguration::setTimestamps` with `QRhi::EnableTimestamps` for benchmarks.
2. `ShapePath.strokeGradient` as an optional Studio or Settings border technique (still passes the seam and zoom check).
3. QML hot reload (`qmlpreview`) for Studio QML; `QtQmlFeatures` (reactive properties) is new and unproven.
4. Windows system backdrops have no Qt API: a desktop window seen through would be our own `DwmSetWindowAttribute` call
   (a "phantom white box" is reported with Mica in Qt Quick): prototype early.

## Watch
- QSGRenderNode GL state: the 6.12 scene graph sync changes `GL_ARRAY_BUFFER` binding (observed locally); S6 documents
  "assume no state" and has no 6.12 note, so keep restoring/measuring inherited state. Cause
  unconfirmed.
- `@Slot(result=...)` from QML signals: no PySide 6.12 fix mentioned; the crash rule stays in force.
- Windows screen colour space from ICC profile: wide-gamut monitors may render image colours differently
  (screenshot/pixel oracles).
- DirectWrite GASP antialiasing: text pixels in Settings/Studio and pixel-compared captures may shift.
- Required-property errors in QML (previously silent).
- PySide6 `QMetaObject::className()` format change for nested classes; new unknown-signal-parameter warning.
- `QRhi::DrawIndirect` is "expected" everywhere but OpenGL ES < 3.1: still query the flag at runtime on every backend.
- Backdrop/Mica: no Qt API; any SMP desktop-through-material window is a project-owned `DwmSetWindowAttribute` plus
  window-attribute combination, with a known "phantom white box" class of problems in Qt Quick (see the Qt Centre
  thread). Prototype early.

## Could not confirm
- Full `dist/changes-6.12.0` files for qtbase and qtdeclarative (code.qt.io returned 404 for both tried URLs): so
  threaded render loop, layers, ShaderEffect, QQuickRenderControl, D3D12, Windows platform-plugin, DPI and DWM changelog
  items are unread. Only What's New, class pages, the PySide changelog and the release post were read.
- Why the GL array-buffer binding changed in 6.12.
- The `IndirectDrawBuffer` enum/usage flag exact location and `QRhiIndirectDrawCommand` field layout (S3/S4 link but did
  not show them).
- Python 3.14 status for PySide6 6.12 (settled: the venv on CPython 3.14 imports PySide6 6.12), startup-time changes,
  and per-backend `DrawIndirectMulti` actual support on this hardware.
- Any 6.12 change to HDR swapchains, translucent/alpha swapchains, DirectComposition, mipmap/readback, compute, formats
  or multiview (none tagged 6.12 on the pages read).
- The Phoronix beta article (403) and Qt 6.9 vblank-thread note (secondary source only).
