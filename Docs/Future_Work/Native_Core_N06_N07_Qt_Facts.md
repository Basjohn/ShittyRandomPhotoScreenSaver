# N0.6 / N0.7 facts: our own Vulkan device under Qt Quick 6.12, and a job thread beside it

## Summary

Qt and Vulkan facts the core's device code rests on; code comments cite them as "facts A7", "facts C2" and so on.
The rules are D6 and D9 of [the decisions page](Native_Core_P3_Decisions.md); what was measured under validation is in
section I, what a host's create-and-destroy cycle keeps in section J.

## Index

- [Scope and status](#scope-and-status)
- [A. Bringing our own Vulkan device to Qt Quick](#a-bringing-our-own-vulkan-device-to-qt-quick)
- [B. `QRhi::setQueueSubmitParams`](#b-qrhisetqueuesubmitparams)
- [C. A second QRhi on the same VkDevice, on another queue](#c-a-second-qrhi-on-the-same-vkdevice-on-another-queue)
- [D. Translucent Vulkan windows on Windows](#d-translucent-vulkan-windows-on-windows)
- [E. Validation layers with an imported device](#e-validation-layers-with-an-imported-device)
- [I. Measured under validation: whose each finding is (N0.7, 12 Nov 2026; added by the
  N0.7…](#i-measured-under-validation-whose-each-finding-is-n07-12-nov-2026-added-by-the-n07-agent)
- [J. What a host's create-and-destroy cycle keeps, by owner (N2.2 lifecycle, 13 Nov
  2026…](#j-what-a-hosts-create-and-destroy-cycle-keeps-by-owner-n22-lifecycle-13-nov-2026-added-by-the-n22-agent)

## Scope and status

Read in Qt's 6.12 source (`[SRC]`: QTDECL `qtdeclarative`, QTBASE `qtbase`), Qt's documentation (`[DOC]`) and the
Vulkan reference (`[KHR]`); `[DERIVED]` is a reading of them. Recheck at a Qt upgrade (D11). The longer research,
with its quotations, is in git (`git show 65476be36:Docs/Future_Work/Native_Core_N06_N07_Qt_Facts.md`).

## A. Bringing our own Vulkan device to Qt Quick

**A1. The call.** `QQuickGraphicsDevice::fromDeviceObjects(physDev, dev, family, index)` only stores the four values;
`QQuickWindow::setGraphicsDevice()` takes it, before the scene graph initialises (before the first `show()`; with a
render control, right before `initialize()`). Qt owns none of it. `QQuickGraphicsConfiguration`'s device-creation
parts are then ignored.

**A2. What Qt does with it.** `createRhi` creates its own QRhi with the handles, `rhiParams.inst =
window->vulkanInstance()` and no `vmemAllocator` (Qt makes its own on our device); `destroyRhi` deletes the QRhi.

**A3. The instance.** Every Vulkan `QWindow` needs a `QVulkanInstance` (`setVulkanInstance` before show; a render
control gets none by itself). We create the `VkInstance` ourselves and adopt it with `setVkInstance()` before
`create()`: Qt does not query it, so `setLayers()` and `setExtensions()` must say exactly what we enabled
(`VK_KHR_surface`, `VK_KHR_win32_surface`, `VK_EXT_debug_utils`, `VK_KHR_get_physical_device_properties2`,
`VK_EXT_swapchain_colorspace`).

**A4. API version.** An unset `QVulkanInstance` version means 1.0, and QRhi then treats the device as 1.0: call
`setApiVersion(QVersionNumber(1, 2))`.

**A5. What Qt requires of an imported device.** A graphics queue family index (the queue must also be able to present;
nothing checks it for an imported device until swapchain creation). Enable
`QRhiVulkanInitParams::preferredExtensionsForImportedDevice()` (swapchain, vertex attribute divisor, renderpass2,
depth-stencil resolve, fragment shading rate) where the device reports them: Qt assumes they are there and claims
`vertexAttribDivisor` and `deviceFault` true without checking.

**A6. Imported against Qt-created.**
1. Qt's own device enables every supported feature except `robustBufferAccess` and `robustImageAccess`.
2. **QRhi derives its capability flags from what the physical device supports, not from what our device enabled**, so
   our device must enable the same set, or QRhi reports capabilities it cannot use (`DrawIndirectMulti`, wide lines,
   shading rate).
3. After our `vkDestroyDevice`, call `QVulkanInstance::resetDeviceFunctions(device)`: QRhi does not for an imported
   device, and a reused handle would get a stale function table.
4. The pipeline cache and its file logic are the QRhi's, whoever owns the device.

**A7. Lifetime and teardown.** A hide keeps the QRhi (persistent scene graph); the device must outlive the
`QQuickWindow` object. `QRhi::destroy` waits idle on its own queue only, so the order is: quiesce our job thread,
close and destroy the window (Qt's scene graph, swapchain, QRhi), `vkDeviceWaitIdle` (covers the job queue), destroy
our objects, `resetDeviceFunctions`, `vkDestroyDevice`, then the instance.

**A8. Threads.** `QVulkanInstance::deviceFunctions` locks its cache; one instance serving several render threads is
what Qt itself does.

## B. `QRhi::setQueueSubmitParams`

Qt's frame submit can wait on semaphores we supply, binary only, at `COLOR_ATTACHMENT_OUTPUT`, the list cleared after
every submit. It cannot protect a job result that the same frame's shaders sample (D6 point 6, D9 point 4).

## C. A second QRhi on the same VkDevice, on another queue

**C1. Allowed.** A QRhi is used from one thread only and shares no resources; importing our device into a second QRhi
with another queue is a supported path that nothing forbids (proved clean under synchronisation validation). Do not
share an allocator between the two: Qt's has no mutex.

**C2. What the job QRhi does.** No window; offscreen frames. `endOffscreenFrame` waits only when a readback is
pending, so the completion edge is `QRhi::finish()` (submit, `vkQueueWaitIdle` of its own queue, deferred releases).
A job result crosses to Qt's QRhi as the native object: `nativeTexture()` from the job QRhi, `createFrom` and
`setNativeLayout` on Qt's (which tracks from the layout we tell it).

**C3. Queue families.** QRhi creates everything exclusive and records no ownership transfer, so job outputs sampled by
Qt's queue come from a job queue in the same family; another family needs raw resources with
`VK_SHARING_MODE_CONCURRENT`.

## D. Translucent Vulkan windows on Windows

Qt's swapchain asks `PRE_MULTIPLIED` composite alpha for a window with an alpha format; NVIDIA on Windows reports
`OPAQUE` and `PRE_MULTIPLIED` and see-through works, with the Windows plugin's blur-behind (measured: D6, D7 point 8).

## E. Validation layers with an imported device

**E1.** `QQuickGraphicsConfiguration::setDebugLayer` and `deviceExtensions` do nothing with our own instance and
imported device. Layers and extensions are ours. No environment variable (`QSG_RHI_DEBUG_LAYER`, `QT_VULKAN_*`): the
harness records that none is set.

**E2. In code.** `VK_LAYER_KHRONOS_validation` in the instance's `enabledLayerNames` (then tell `QVulkanInstance` the
same lists); synchronisation validation by `VkValidationFeaturesEXT` or layer settings chained on our instance create
info. A missing layer fails the run. Qt's debug callback hides two known false positives ("Mapping an image with
layout ..." and `VUID-VkDescriptorSetAllocateInfo-descriptorPool-00307`); the counter must hide no more. The layer is
in the Vulkan SDK, not the driver.

## I. Measured under validation: whose each finding is (N0.7, 12 Nov 2026; added by the N0.7 agent)

Measured with the Khronos validation layer and synchronisation validation (the lead's install, found through
`--layer-path`), Qt 6.12.0 (PySide6's), NVIDIA 617.42. Every message is kept with its phase, the instance that
reported it (ours, or the validated reference instance on which Qt creates its own device), the calling thread and
the caller's stack (module+offset); Qt's QRhi names its objects (debug markers) and ours are named. Evidence: build
round 2 (`71cac383`), `.artifacts/evidence/native_core/n06/20261112_n06_{device,lifecycle,translucent}_attrib/`
and `n07/20261112_n07_{jobs,rest,measure,retire}_validated/`. Sources read at the tag `v6.12.0` this time (the
module's Qt), and the `6.12` head where they differ. The harness classifies these four (`run_n06.py`
`QT_DEFECTS`, `classify_group`) and excuses them only where it says; anything else fails `validation_clean`.

**A. `VUID-VkImageCreateInfo-initialLayout-12478` (PREINITIALIZED with OPTIMAL tiling): Qt's QRhi, fixed after 6.12.0.**
Every QRhi texture on Vulkan: callers `Qt6Gui.dll` (QRhi) from our `createOffscreenTarget`, from the job service's
bodies, on both devices alike. [SRC] `v6.12.0` `QVkTexture::create`: `imageInfo.tiling = VK_IMAGE_TILING_OPTIMAL;
imageInfo.initialLayout = VK_IMAGE_LAYOUT_PREINITIALIZED;` and `prepareCreate` tracks
`usageState.layout = VK_IMAGE_LAYOUT_PREINITIALIZED`. The released Qt 6.12.1 tag uses `UNDEFINED` for optimal tiling.
Retire the exception only after D11's upgrade reruns every gate with the matching PySide6 wheels. Until then excused by
id and the Qt caller only. [Qt 6.12.1 source](https://github.com/qt/qtbase/blob/v6.12.1/src/gui/rhi/qrhivulkan.cpp). The
native core does not work around it (it would mean creating every image raw); D9's slots already read the true initial
layout from `nativeTexture()`.

**B. `SYNC-HAZARD-WRITE-AFTER-WRITE` at `vkCmdBeginRenderPass` (a target rendered every frame): Qt's QRhi, triggered by
a target that does not keep its contents.** On Qt's own device and ours alike (device round, lifecycle round); callers
`Qt6Gui.dll` (QRhiVulkan's submit) from `Qt6Quick.dll`. [SRC] `QRhiVulkan::createOffscreenRenderPass` (head and tag):
without `PreserveColorContents` the colour attachment's `initialLayout` is `UNDEFINED` and no `VK_SUBPASS_EXTERNAL`
dependency is added (a comment says the barriers come from resource tracking and `activateTextureRenderTarget`); the
tracker's write-after-write barrier ends at `COLOR_ATTACHMENT_OUTPUT`, which does not order the render pass's own layout
transition. Harness: every host target now keeps its contents (the scene covers it, pixel-identical); the device round
keeps a pair of non-preserving hosts as evidence, where B must appear on both devices and only there. Route for the
native core: its own texture render targets are created with `PreserveColorContents` and primed once (C); a target that
must be cleared is cleared by the core's first draw or a clear pass, not by `UNDEFINED`. One exception since ABI 62
(8.3): the hidden host's Qt Quick target does not preserve (Qt Quick's pass clears it, as a window's swapchain image),
so B appeared on every hidden-host frame after the first (19 Dec, the Waveform round); the host primes it before every
frame's Qt Quick pass (`targets.cpp` `primeColorForClear`: first scope `ALL_COMMANDS`/`MEMORY_WRITE`, second scope
`ALL_COMMANDS`, which orders the pass's own layout transition, as the resolves' and the depth clear's primes). Qt
Quick's own layers (`layer.enabled`, `ShaderEffectSource`) would show B; none exists in the native surfaces. Worth a Qt
bug report with the one-line fix (an external dependency with `srcAccessMask` `COLOR_ATTACHMENT_WRITE`).

**C. `SYNC-HAZARD-READ-AFTER-WRITE` at `vkCmdBeginRenderPass` with `loadOp LOAD` (the first frame of a preserving
target): Qt's QRhi.** On both devices, once per target. [SRC] `v6.12.0` `toVkAccess(TexColorOutput)` returns
`VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT` only, and `recordTransitionPassResources` sets `barrier.dstAccessMask` from it,
so any transition to `COLOR_ATTACHMENT_OPTIMAL` does not make the image visible to the pass's load (a read). It
happens on a target's first frame and again on the first frame after any other use of it: build round 3's device
round showed it once more on our device's host, on the frame after the negative control's readback (the readback
had moved the target to `TRANSFER_SRC_OPTIMAL`; the host on Qt's own device, which reads back only on its last
frame, stayed clean). Harness fix (ours, `quick_offscreen.cpp` `primeColorTargetForLoad`): at creation and after
every readback of the target, in an offscreen frame of the same QRhi, the harness records the transition itself
(`beginExternal`, a barrier to `COLOR_ATTACHMENT_OPTIMAL`, first scope `ALL_COMMANDS`/`MEMORY_WRITE`, second scope
`COLOR_ATTACHMENT_READ | WRITE`), then `setNativeLayout`. Never excused. The native core's route: each of its render
targets is primed at creation, and a target read back or sampled is primed again before its next loading pass (or
the readback reads a copy).

**D. `SYNC-HAZARD-WRITE-AFTER-PRESENT`, `SYNC-HAZARD-WRITE-AFTER-READ` and
`UNASSIGNED-non-acquired-swapchain-image-used` (real windows): Qt Quick's `grabWindow` on Vulkan, with Qt's QRhi.** Only
in the translucent round's grab phases, on Qt's own device and ours alike; every show, present, backdrop and teardown
phase is clean. Callers `Qt6Gui.dll` from `Qt6Quick.dll` on `QSGRenderThread`. [SRC] `QTDECL`
`QSGRhiSupport::grabAndBlockInCurrentFrame` reads back the swapchain image and calls `rhi->finish()` inside the frame;
`v6.12.0` `QRhiVulkan::finish` submits the swapchain frame's command buffer, which already rendered into the acquired
image, with no wait semaphore (`endAndSubmitPrimaryCommandBuffer(cb, VK_NULL_HANDLE, nullptr, nullptr)`), so the acquire
semaphore is never waited on before the image is written. Route: the product never grabs a Vulkan window (only tools and
the hidden harness do); the core reads pixels back from its own targets, never from the swapchain. Excused only in grab
phases.

**E. `QRhiTexture::sRGB` is ignored by QRhi's OpenGL backend for uncompressed formats: Qt 6.12.0's (N0.3 run 1, added 12
Nov by the N0.3 agent).** Not a validation message (OpenGL has none here) but a Qt behaviour the convention scenes
measured: an RGBA8 texture created with the `sRGB` flag samples on OpenGL as the raw byte over 255 (max difference 3e-8
across all 256 values, identical to the unflagged copy), while Vulkan, D3D11 and D3D12 decode it (bit-identical to each
other, 8 significant bits; evidence `.artifacts/evidence/native_core/n0_3/20261112_n03_scenes_reanalysed/`). A hidden
probe through PySide6's QRhi read `GL_TEXTURE_INTERNAL_FORMAT` = `GL_RGBA` (0x1908) for the flagged texture and for the
unflagged one. [SRC] `v6.12.0` `src/gui/rhi/qrhigles2.cpp`: `toGlTextureFormat(format, caps, ...)` takes no flags (RGBA8
gives `GL_RGBA8` or `GL_RGBA`), and the flag is read only in `toGlCompressedTextureFormat` (the BC, ETC2 and ASTC sRGB
variants); `QGles2Texture::create` allocates uncompressed storage at once with that format. No excuse id is needed
(nothing is reported); the route is decision F4 (`Native_Core_P3_Decisions.md`, N0.3): the one sRGB asset is plain RGBA8
decoded in its shader by the include's `srgbToLinear` on every backend, so nothing relies on the flag. Worth a Qt bug
report (`GL_SRGB8_ALPHA8` for RGBA8 with the flag, as the other backends do).

**F. Qt's thread pool started from the job thread (owners round): ours, through QPainter.** (Lettered E until 12 Nov,
when Qt's sRGB behaviour took E beside Qt's A to D.) The extra +4 handles and +1 thread of the retire round were
`Qt6Core.dll` threads named "Thread (pooled)" (+1 Thread, +1 IoCompletion, Events), appearing in the step where the job
thread generated a photo (service start: the edge field's photograph; the upload job). Reproduced in a plain process:
QPainter's antialiased fills of more than 2^17 pixels into a non-premultiplied image (RGBA8888) start four pooled
threads; aliased fills, small fills or premultiplied targets do not. [SRC] `v6.12` `qdrawhelper.cpp`
`QT_THREAD_PARALLEL_FILLS` (`blend_color_generic` and the other generic blends split spans across
`QGuiApplicationPrivate::qtGuiThreadPool()` from `MinParallelSolidPixels = 1 << 17`). The threads persist while reused
(QThreadPool's default expiry is 30 s idle), so the count plateaus at the pool's peak; not a leak, but a job thread must
use no other thread. Fix: the harness's photo generator writes pixels itself. Rule for the native core: no QPainter and
no QImage conversion on the job thread or the render thread.

**Conditions seen.** A third-party graphics hook, `we-graphics-hook64.dll`, is injected into the Python process and
sits in the call chain of `vkCmdBeginRenderPass` (it shows above `Qt6Gui.dll` in finding C's stacks); it owns none
of the findings, but it is part of every measurement on this machine and is recorded as such. `windhawk.dll` is
injected too (one thread). The one-time thread step in the first cycles of the owners and retire rounds (+23
threads) is numpy's OpenBLAS pool (`libscipy_openblas64_*.dll`), started by the harness's own census on its first
numpy use, plus one `WINMM.dll` timer thread; both before the baseline, neither ours in the product sense.

**U1 and U3 under validation.** No message names the second QRhi, the job queue or the latch path in the validated
jobs, rest, measure and retire rounds: a second QRhi on our VkDevice on the second queue is clean (U1), and the job's
writes followed by its host-side completion edge and Qt's queue reading the slot (copy and readback) raise no
synchronisation hazard (U3). Build round 3 (`3bd851cd`, C primed): the validated jobs, retire and rest rounds have
no message but A (10, 60 and 10, all QRhi texture creations).

---

## J. What a host's create-and-destroy cycle keeps, by owner (N2.2 lifecycle, 13 Nov 2026; added by the N2.2 agent)

Measured on the product module (`native/core`, build of `14b04b15`) through `rendering.native`, Qt 6.12.0, RTX 4090,
NVIDIA 617.42, one process per graphics API, counters after every cycle (`process_counters`: handles, USER objects,
threads, private bytes). Round 2 of `native/core/python/host_check.py` failed three lifecycle checks, each with an
absolute threshold and Qt-only windows as the only reference
(`.artifacts/evidence/native_core/n2_2/20261113_n22_hosts/`). Each was attributed with a per-API control doing the same
thing without the core (`.artifacts/evidence/native_core/n2_2/20261113_n22_lifecycle_attribution/`: `attrib.py` and one
JSON per API, 24 cycles per kind). None is the core's.

**J1. OpenGL, Qt's threaded render control keeps 2 process handles and 1 USER object per create and destroy.** Qt alone,
with no native core in the process: a `QQuickRenderControl` prepared for a QThread, initialised there (QRhi on OpenGL
creates its context on that thread), invalidated there, its context handed back to the GUI thread and the control
deleted on the GUI thread (the order the threaded render-control pattern requires). Over 24 cycles handles rise +2.0 per
cycle and USER objects +1 per cycle, exactly linear, with or without frames (Qt alone threaded, no frames: 492 to 538;
with 5 frames: 550 to 596). The same render control on the GUI thread: 0 and 0 (481 flat). The core's hidden host
gives the same numbers (threaded: +2.0 and +1; with `threaded=False`: 0 and 0), and so do its no-frame, plain and full
cycles. Qt Quick windows with Qt's own threaded render loop keep no handle (0 per cycle) and the same +1 USER object
per window on OpenGL whether the core is attached or not. Whether the 2 handles and the USER object are Qt's or the
OpenGL driver's is not separated (a context made current on a thread that then exits, its fallback surface); neither is
the core's. Consequence: a hidden host on OpenGL is created once and kept (the product's hidden hosts are long-lived:
the Studio's preview, capture tools), never one per use; at 10,000 USER objects per process that is the bound.

**J2. D3D12, the runtime and driver commit private bytes in 8 MiB steps for the first render controls of a process, then
plateau.** Qt alone on the GUI thread, first in its process: 865 to 948 MiB over 16 cycles in 8 MiB steps, flat
afterwards; Qt's threaded control after it released about 145 MiB (to 803) and stayed flat; the core's plain hidden
host after that rose back to 960 to 968 MiB and stayed flat for its last 8 cycles; its full cycle then drifted down
(1007 to 984 over 24 cycles). Over 72 cycles of the core the process stayed within 1009 MiB. Handles and USER objects
flat throughout. Round 2's `hidden_host` failure (956 to 989.6 over 8 cycles, flattening at 989.2, 989.3, 989.6) was
this pool's first fill: the hidden host was the first render control in that process.

**J3. Vulkan, private bytes move by whole 32 and 64 MiB blocks, and NVIDIA keeps 3 handles per VkDevice.** Every kind,
the Qt-only window included: handles +3.0 per cycle (one device per cycle, ours or Qt's; N0.6 round 5's finding), and
private bytes alternating by about 64 MiB from one cycle to the next (Qt-only window over 24 cycles: 353, 419, 354, 419,
...; range 92 MiB, slope -0.35; `.artifacts/evidence/native_core/n2_2/20261113_n22_vulkan_lifecycle_24/`). The core's
hidden host over 144 cycles of six kinds stays inside a band (about 1050 to 1250 MiB) and returns to its troughs (about
1080 MiB) after 130 cycles; no kind has a trend in its troughs. Round 2's `window_with_core` failure was 8 cycles
sampled from that alternation (first-third minimum 1114.6, last 1146.1); over 24 cycles its slope is +0.15 MiB per cycle
against the control's -0.35. The resolution of process counters on Vulkan is therefore one 32 MiB block: a smaller
per-host leak would not show there, which is why the core's own objects are counted exactly (the probe pass's live
resources return to 0 at every release, checked in every cycle).

**J4. numpy's first import costs the harness about 750 MiB of private bytes and 23 threads** (12 to 759 MiB and 5 to
28 threads in a plain interpreter; N0.7's OpenBLAS pool note). Any harness that imports numpy partway through a series
sees it as one step; `host_check.py` imports it in its first round, before any lifecycle reading.

**The lifecycle check since (`host_check.py`, `round_lifecycle`).** Each kind of the core runs right after its control,
in the same process state, after 8 warm-up cycles, then 16 measured: the window with the core against the Qt-only
window; the hidden host against Qt's threaded render control in the same sequence (on Vulkan, where PySide6 has no
`QVulkanInstance` to give a render control, against the Qt-only window, which also makes one device per cycle). The
core may add no handle and no USER object per cycle over its control (tolerance 0.25), no trough growth of private bytes
over the control's (tolerance the control's own range on that API, at least 16 MiB), and no thread. Rerun on the same
build: PASS on OpenGL, Vulkan (validation clean, A excused 10 times), D3D11 and D3D12
(`.artifacts/evidence/native_core/n2_2/20261113_n22_hosts_controls/`).

**J5. D3D11 and D3D12 windows stop presenting while the display shows nothing; OpenGL and Vulkan windows do not (N2.6
build round 1, 13 Nov 2026; added by the N2.6 agent).** Every D3D window round of host_check, composite_check and
timer_check got 2 frame edges and no more. In a plain process with the native module never loaded, an off-screen Qt
Quick window (the harnesses' invisible pattern, content animating) presented 2 frames in 2 s on D3D11 and on D3D12 and
139 on OpenGL, on the same machine within the same minute (one monitor attached, desktop unlocked, no screen saver
running). The likely cause is DXGI reporting the output occluded (the display powered down) and Qt's D3D swapchains
then pausing (*unverified*: not read in Qt's source, the monitor's power state not queried); the other two backends keep
going. Either way it is the environment's, not the core's: the D3D window rounds passed on the N2.2 and N2.4 builds when
the display was on. Since then every window round is preceded by that control
(`host_check.qt_alone_window_frames`, at least 10 frames in 1 s); fewer puts "environment" first in the verdict
(`.artifacts/evidence/native_core/n2_2/20261113_n22_environment_recheck/`).
