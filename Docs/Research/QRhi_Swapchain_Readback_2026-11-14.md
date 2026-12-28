# QRhi swap chain read-back on Vulkan (2026-11-14)

**Rule: never `QRhi::finish()` in a frame that is then presented.** On Vulkan the window stays black on the compositor
for the rest of the run. `finish()` splits the presented frame into two submissions with a queue wait and a
transfer-layout round trip on the presented image, and Qt Quick's own grab only ever does it in an extra frame it never
presents (partly inferred from Qt 6.12's sources; why the compositor then shows black does not follow from them).

Safe form: queue `readBackTexture(QRhiReadbackDescription(), result)` on the frame's command buffer after the pass
(`afterRendering`), keep the result alive and read it in a later frame, when its `pixelSize` is set (about two frames on
Vulkan). Applied in `tools/d1_run.py` `request_back_buffer_read` and `rendering/quick/scene_picture.py`.
