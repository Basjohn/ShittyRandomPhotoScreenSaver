# Native Core and Vulkan: Performance Research (30 Nov 2026)

## Summary

Research on why a fullscreen 4K saver costs GPU time and which per-frame cost levers are known: the Windows present
model and the RedirectedBlt copy, Qt RHI on Windows, GPU clocks at low load, Vulkan and QRhi traps, and a Vulkan
opportunity ladder with variable rate shading and subgroup operations. A hard rule bars any change to refresh, vsync,
the pacer or the 90 Hz cadence. Claims resting on one source are marked unverified and need proof on the real GPU.

## Index

- [Scope and status](#scope-and-status)
- [1. Summary](#1-summary)
- [2. Windows present models](#2-windows-present-models)
  - [2.1 What the flip model needs (Microsoft)](#21-what-the-flip-model-needs-microsoft)
  - [2.2 Why Vulkan on NVIDIA shows RedirectedBlt](#22-why-vulkan-on-nvidia-shows-redirectedblt)
  - [2.3 What else can force composition (check list, all cheap to
    read)](#23-what-else-can-force-composition-check-list-all-cheap-to-read)
  - [2.4 Experiments (present path)](#24-experiments-present-path)
- [3. Qt RHI on Windows](#3-qt-rhi-on-windows)
- [4. GPU clocks and the low-load penalty](#4-gpu-clocks-and-the-low-load-penalty)
- [5. Vulkan and QRhi traps mapped to the core](#5-vulkan-and-qrhi-traps-mapped-to-the-core)
- [6. Vulkan-specific opportunity ladder (operator research promotion, 4 Dec
  2026)](#6-vulkan-specific-opportunity-ladder-operator-research-promotion-4-dec-2026)
  - [6.1 Ranked admission](#61-ranked-admission)
  - [6.2 VRS architecture rule](#62-vrs-architecture-rule)
  - [6.3 VRS suitability matrix](#63-vrs-suitability-matrix)
  - [6.4 VRS proof packet](#64-vrs-proof-packet)
  - [6.5 Subgroup operations: targeted only](#65-subgroup-operations-targeted-only)
  - [6.6 Attachment liveness / load-store-resolve audit](#66-attachment-liveness--load-store-resolve-audit)
- [7. Ranked experiments to measure](#7-ranked-experiments-to-measure)
- [8. Not proposed (timing, or poor value)](#8-not-proposed-timing-or-poor-value)
- [9. Open caveats](#9-open-caveats)

## Scope and status

Scope: why a fullscreen 4K saver costs 10-25 % GPU, what the present path does, and which cost-per-frame levers are
known. Grounding: Docs/Tasks/Performance.md 8.0 ("The present", line 167), `rendering/quick/` window and bootstrap,
`native/core/src`. Nothing was run, opened or built for this document. Web findings are quoted from search summaries and
fetched pages; where a claim rests on one forum post or on memory of Qt's source, it is marked UNVERIFIED and must be
proven on the 4090 before anyone relies on it.

HARD RULE (operator): no change to refresh rate, swap interval, vsync/NoVSync, the pacer or render loop timing, or the
Visualizer's 90 Hz cadence. Every item below carries a "Timing" flag: NONE (cannot touch timing), WATCH (identical by
design but could change throttling, so the frame cadence must be diffed before and after), or OFF LIMITS (not proposed).

## 1. Summary

1. The `Blt | RedirectedBlt` present very probably comes from NVIDIA's "Vulkan/OpenGL present method" resolving to
   Native (a DWM-redirected blit) rather than the DXGI-layered flip path. Our swapchain is probably created without ever
   using FIFO (see 2.2), and one NVIDIA forum report ties exactly that to PresentMon's "Composed: Copy with GPU GDI".
2. The per-frame cost of that blit at 4K is not in our QRhi timestamps. Rough arithmetic: a 4K RGBA8 surface is 33.2 MB;
   a copy reads and writes 66 MB per frame, about 6 GB/s at 90 Hz, then DWM reads it again to compose. At a parked
   memory clock (405 MHz in the 8.0 notes) this is a meaningful slice of the 3D engine's time. This is an estimate, not
   a measurement. **Measured 21 Dec (elevated queue trace, Kelp display-wide at 4K on the TV):** the copy ends 0.006 ms
   after the frame it waits for (0.029 as a card), and DWM's own work is 0.4-0.8 ms a composed frame for the whole
   desktop. So E1 and E3 have at most part of DWM's share to win, not 0.2-0.55 ms of ours.
3. Qt Quick has no damage-region path: it redraws the whole window every frame. That is a design constant; only
   per-pixel cost inside the pass is ours to cut.
4. GPU % in Task Manager is relative to the current clock. At P5 the same work reads about 2.4x higher (2.76 ms vs 1.17
   ms, from 8.0), so judge by milliseconds at a pinned clock and by watts, not by the percentage.
5. **Variable Rate Shading (VRS) is the highest-value Vulkan-specific opportunity not yet promoted into the live
   optimisation queue.** Qt 6.12 exposes per-draw VRS and image-based shading-rate maps through QRhi on supporting
   Vulkan devices. It can reduce fragment-shader invocations while retaining the full-resolution target/geometry,
   making it a better first lossy experiment than whole-pass render scaling or temporal upscaling for broad smooth
   regions. It is explicitly **not** for lines, dots, particles, silhouettes, text/UI or other high-frequency content.
   Section 6 is the executable agent digest and admission matrix.

## 2. Windows present models

### 2.1 What the flip model needs (Microsoft)

Source: [For best performance, use DXGI flip
model](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model), [DXGI
flip model](https://devblogs.microsoft.com/directx/dxgi-flip-model/).

- Blt model ("DISCARD/SEQUENTIAL") copies each frame into a surface owned by the window or screen. Flip model shares the
  app's buffers with the compositor; Direct Flip and Independent Flip are optimisations of flip model only.
- DirectFlip: swapchain buffers equal the screen size and the client region covers the screen. Panel-fitter and MPO
  variants accept a scale factor. Once flipped, "the DWM can go to sleep" and frames reach the screen with the
  efficiency of exclusive fullscreen. If something lands on top, DWM composes, reverse-composes (FLIP_DISCARD only) or
  uses MPO.
- Microsoft says blt at 4K has extra cost (hybrid GPU case documented; the copy overhead is not quantified).
- Unthrottled present in flip model needs DXGI ALLOW_TEARING; relevant only to the D3D backends (section 3).

### 2.2 Why Vulkan on NVIDIA shows RedirectedBlt

- NVIDIA has two Vulkan/OpenGL windowed present paths, chosen by the driver setting "Vulkan/OpenGL present method"
  (Auto, Prefer Native, Prefer layered on DXGI Swapchain; NVAPI id `OGL_CPL_PREFER_DXPRESENT_ID` = 0x20D690F8,
  "Vulkan/OpenGL present method"; [NVAPI header](https://docs.nvidia.com/nvapi/NvApiDriverSettings_8h.html), added in
  driver 526.47 per [Ryujinx PR 6645](https://www.github.com/Ryujinx/Ryujinx/pull/6645)).
- A Khronos thread reports PresentMon "Composed: Copy with GPU GDI" for Native and "Hardware: Independent Flip" for
  Layered; NVIDIA's own description there says layered "can add minor memory and performance overhead"
  ([Khronos](https://community.khronos.org/t/vulkan-present-mode-preferred-native-vs-layered-on-dxgi-swapchain/112055)).
  "Copy with GPU GDI" is the PresentMon name for what our ETW trace calls `Blt | RedirectedBlt` (UNVERIFIED mapping, but
  the shapes match).
- Results are mixed in the wild: layered fixed stutter in one game, halved fps in an emulator's Vulkan renderer
  (MAILBOX), and reduced a 0.4 ms present to 0.02 ms in another when switching Auto to Native ([NVIDIA
  forum](https://forums.developer.nvidia.com/t/use-of-dxgi-swapchain-vulkan-opengl-present-method/329070), [xemu
  report](https://github-users.yhajoa.workers.dev/xemu-project/xemu/issues/2845)). Present-method effects are workload-
  and driver-specific: test, do not assume.
- Strong lead: [NVIDIA forum, Feb 2025, driver
  572.168](https://forums.developer.nvidia.com/t/copy-w-gpu-gdi-when-vulkan-swapchain-wasnt-ever-made-with-fifo-mode/325429):
  a window whose swapchains were never created with `VK_PRESENT_MODE_FIFO_KHR` presents as "Composed: Copy with GPU
  GDI"; once any swapchain for that window used FIFO (even if the live one is MAILBOX or IMMEDIATE) PresentMon reports
  "Hardware: Independent Flip". One user, one RTX 3060, no NVIDIA reply: UNVERIFIED.
- Why this matches us: the bootstrap sets `swapInterval` 0 (`rendering/quick/bootstrap.py:53`, applied at `:432`), and
  Qt maps swap interval 0 to `QRhiSwapChain::NoVSync` ([QTBUG-99950](https://bugreports-test.qt.io/browse/QTBUG-99950),
  which says both render loops do so). On Vulkan NoVSync selects a non-FIFO present mode (IMMEDIATE, else MAILBOX: from
  memory of `qrhivulkan.cpp`, UNVERIFIED because the source pages could not be read in full here). So no swapchain on
  our window is ever FIFO. We must not touch NoVSync, so the experiment in 2.4 keeps the live mode as is.
- Other Windows facts: `VK_EXT_full_screen_exclusive` would force a fullscreen-exclusive mode change (alt-tab,
  multi-display and saver-exit behaviour all change); Qt does not expose it; not proposed. `VK_KHR_present_wait` and
  `VK_EXT_present_timing` pace presents: OFF LIMITS.

### 2.3 What else can force composition (check list, all cheap to read)

Mapped to our code:

| Condition | Our state | File |
| --- | --- | --- |
| Window must cover the monitor, swapchain equal to the screen size | Window is placed to a device-exact native rect with `SetWindowPos`; check swapchain extent equals monitor size to the pixel on a 4K at 100 % and 150 % scale | `rendering/quick/window.py:985-1014`, `:1134-1138` |
| No `WS_EX_LAYERED` / opacity below 1 | Product window sets no opacity. Harness hosts and probes call `setOpacity(0.0)` (layered, which forces composition) | `native/core/python/host_check.py:536`, `native/spike_p1/python/run_n06.py:998` and its caveat at `:1198`, `tests/_quick_exit_route_probe.py:57`. So the "invisible check" RedirectedBlt may be partly this; the visible trace is the one that counts |
| Nothing on top (cursor, other windows, overlays) | Saver is topmost splash window; the cursor is blank and drawn by `cursor_controller.py` (QPainter at `:357`) in its own overlay if used | `rendering/quick/state.py:68-80`, `rendering/quick/cursor_controller.py` |
| Window type | `FramelessWindowHint | SplashScreen | WindowStaysOnTopHint`; SplashScreen exists for WM_APPCOMMAND per comment. What Qt maps SplashScreen to (WS_POPUP, tool-window bits) is UNVERIFIED and is not known to matter for flip eligibility | `rendering/quick/state.py:69-77`, `window.py:112` |
| Per-API opt-in | Windows 11 "optimizations for windowed games" targets DX10/11 flip upgrades only ([Microsoft](https://support.microsoft.com/topic/3f006843-2c7e-4ed0-9a5e-f9389e535952)); it does not apply to Vulkan | none |

### 2.4 Experiments (present path)

Each is measured with `tools/gpu_present_trace.py` (visible fullscreen run, operator-sanctioned) comparing present
method, frames per second, QRhi timestamps and 3D-engine milliseconds.

| # | Experiment | Expected win | Risk | Timing |
| --- | --- | --- | --- | --- |
| E1 | In NVIDIA Control Panel set Vulkan/OpenGL present method to Prefer layered on DXGI Swapchain for the saver's exe only (or via NVAPI DRS id 0x20D690F8 on a profile), then repeat the 8.0 trace. Zero code. | High if it flips to Independent Flip (removes the 4K blit and DWM compose, perhaps 0.2-0.55 ms plus DWM work) | Reports of halved frame rate under MAILBOX and of gutter/resize artefacts; frame cadence must be diffed | WATCH (layered path may throttle differently; verify swaps/s stays 89.7) |
| E2 | Same trace with "Prefer Native" explicitly (Auto may already pick it) as the control. | None (baseline) | None | NONE |
| E3 | FIFO-history test: before Qt creates its NoVSync swapchain on the window's `VkSurfaceKHR`, create and destroy a FIFO swapchain on the same surface, then let Qt proceed (live mode stays non-FIFO). Candidate home: the swapchain owner, between the core's device hand-over (D6) and first show. If Qt's swapchain already exists the test needs a separate throwaway window to see whether the history is per HWND (the report says per window). | Medium to high if the forum report generalises | Medium: touching the swapchain owner; extra surface lifetime; one anecdote only | WATCH (does not change the live present mode; confirm) |
| E4 | Dump `GWL_EXSTYLE` and `GWL_STYLE` of the visible window and PresentMon's mode on a clean desktop (nothing else visible, cursor hidden). If the mode is already "Composed: Copy with GPU GDI" on a perfectly clean fullscreen, window styles are not the cause and 2.2 stands. | Diagnostic | None | NONE |
| E5 | Same Qt Quick scene with `QSG_RHI_BACKEND=d3d11` (Qt Quick content only, no native core): does Qt's D3D11 swapchain land in Independent Flip on this display? Tells whether the display, DWM and window are eligible at all. | Diagnostic; sets the ceiling for the Vulkan fix | None (not shipped) | NONE (but see QTBUG-99949 below) |

## 3. Qt RHI on Windows

- D3D11: source summary shows the default swap effect is FLIP_DISCARD, with ALLOW_TEARING used when supported, a legacy
  blt path behind `QT_D3D_NO_FLIP` (history:
  [qrhid3d11.cpp](https://contribute.qt-project.org/doc/d4/d9b/qrhid3d11_8cpp_source.html), [commit
  log](https://code.qt.io/cgit/qt/qtbase.git/log/src/gui/rhi/qrhid3d11.cpp)). So Qt's D3D backends are the path with a
  guaranteed flip model. The native core is built around its own VkDevice (`native/core/src/vulkan_context.cpp:713`) and
  SPIR-V, so a D3D port is a large project and the plan names Vulkan as the main backend. Not proposed; E5 only
  measures.
- [QTBUG-99949](https://bugreports-test.qt.io/browse/QTBUG-99949): on Windows 10, NoVSync still throttles some frames on
  D3D. Any backend change must be cadence-diffed.
- Swapchain flags ([QRhiSwapChain](https://doc.qt.io/qt-6/qrhiswapchain.html)): `NoVSync` (OFF LIMITS),
  `MinimalBufferCount` (Vulkan; fewer buffers is memory only, but fewer buffers can change presentation throttling:
  WATCH, tiny win, not proposed), `UsedAsTransferSource` (readback only; a swapchain created with it can disable some
  compression: leave off in production, check), `SurfaceHasPreMulAlpha` (we are opaque, black `setColor` at
  `rendering/quick/window.py:109`; confirm the flag is unset so Vulkan `compositeAlpha` stays OPAQUE), `sRGB` (no).
- QSG knobs ([adaptations](https://doc.qt.io/qt-6/qtquick-visualcanvas-adaptations.html),
  [renderer](https://doc.qt.io/qt-6/qtquick-visualcanvas-scenegraph-renderer.html)): `QSG_RHI_BACKEND`, `QSG_INFO=1`,
  `QSG_RENDERER_DEBUG=render`, `QSG_RENDER_TIMING=1`, `QSG_VISUALIZE=overdraw|changes|batches`,
  `QSG_ANTIALIASING_METHOD` (vertex or msaa; make sure the window's own `QSurfaceFormat` samples is not above 0, or the
  swapchain is multisampled and resolved at 4K), `QSG_RENDERER_BUFFER_STRATEGY`. (The operator rule says no env flags
  for the product; these are for diagnostics only.) `QSG_RENDER_LOOP=threaded` is already fixed (`bootstrap.py:50`,
  `:368`); do not touch.
- Qt Quick damage: none. Qt builds and draws the full scene graph every frame and reports no damage rects ([Qt dev list,
  2022](https://lists.qt-project.org/pipermail/development/2022-June/042558.html),
  [QTBUG-101976](https://bugreports.qt.io/browse/QTBUG-101976) closed Won't Do, [KDE
  512338](https://bugs.kde.org/show_bug.cgi?id=512338)). `QSG_VISUALIZE=changes` only visualises. Consequence: a static
  window is cheap only because Qt skips the frame; with a 90 Hz Visualizer the full window is always redrawn.
  Mitigations are inside the frame: opaque items let early-z reject covered pixels ("opaque primitives are drawn
  front-to-back with depth test", Qt renderer doc; this is what 8.0 round 2's opaque cover already exploits, so a
  depth-less swapchain (`QSG_NO_DEPTH_BUFFER`) must stay off), `setColor` as the clear instead of a root Rectangle,
  hidden or `visible: false` items instead of covered ones, and `mutabilityGroup` so static content is not re-uploaded.
- Default render pass in QRhi Vulkan: colour LOAD_OP_CLEAR with STORE (DONT_CARE with MSAA); depth cleared and not
  stored. So Qt's own pass already clears; that is why `setColor` black is the cheapest background (sources:
  `createDefaultRenderPass` in qrhivulkan.cpp, summarised from the fetched page).
- Pipeline cache: Qt Quick can persist it
  ([QQuickGraphicsConfiguration](https://doc.qt.io/qt/qquickgraphicsconfiguration.html)); ours is already handled
  (`native/core/src/host_adapter.cpp:215`, `:332`; job service `:653-656`, `:753`). KWin disabled it because load and
  save sync the disk on the render thread ([KWin MR 5810](https://invent.kde.org/plasma/kwin/-/merge_requests/5810)):
  confirm our save never happens on the render thread mid-saver. No win expected, not an experiment.

## 4. GPU clocks and the low-load penalty

- No NVIDIA document gives P-state hysteresis for Ada. Facts available: "Prefer maximum performance" pins boost clocks
  at any load; Normal/Adaptive scales with load and ramps down slowly ([NVIDIA
  forum](https://forums.developer.nvidia.com/t/nvidia-driver-has-a-habit-of-keeping-my-gpu-at-the-highest-performance-level/118113/17),
  [FPS Review](https://www.thefpsreview.com/2019/12/04/nvidia-geforce-driver-power-mode-settings-compared/2)). A light
  load reads high GPU % exactly because the clock stays low; a per-app "maximum performance" profile would lower the %
  and raise the watts, which is the wrong fix for a screensaver. Not recommended.
- Proper A/B: pin clocks only to attribute (`nvidia-smi -lgc` / `-lmc`, administrator, measurement session only, then
  restore) and record watts (`nvidia-smi --query-gpu=power.draw`) alongside milliseconds. Task Manager % is a poor
  metric. Timing: NONE (it is a probe). This is an allowed experiment only with the operator's yes each time per the
  display-control rule, since it changes machine state.
- What low-load renderers do (from the 8.0 record and the Microsoft/NVIDIA guidance): fewer full-screen passes, skip or
  fold static layers, drop clears a later pass fully overwrites, render glow/bloom/blur intermediates below full
  resolution (lossy: operator's call), use RGBA8 where RGBA16F is not needed (halves bandwidth; 8.0 lever (c) already
  weighs this), avoid MSAA where an edge-only technique suffices (8.10).

## 5. Vulkan and QRhi traps mapped to the core

| Trap | Source | Where it matters in our code | Win / Risk / Timing |
| --- | --- | --- | --- |
| MSAA 4x at 4K: 8 B/sample for RGBA16F times 4 plus resolve; resolve and store of the multisampled image are the cost. Use a resolve target and do not store the MSAA colour or depth (`QRhiTextureRenderTarget` flags such as DoNotStoreDepthStencilContents exist in recent Qt: check the shipped Qt version) | Qt docs, NVIDIA general guidance (the NVIDIA page fetched here gave no MSAA text, so the claim is general, not NVIDIA's) | Neon Lake scene target, 4x, three colour outputs and depth (`native/core/src/scene_targets.cpp:106` sizes samples times bytes; plan 8.3, 8.10) | Medium-high / low / NONE |
| Colour attachment with `loadOp CLEAR` followed by a pass that overwrites every pixel is wasted bandwidth; with `DONT_CARE` (QRhi: skip clear via `PreserveColorContents` semantics or a non-clearing pass) the clear vanishes | NVIDIA [Vulkan dos and don'ts](https://developer.nvidia.com/blog/vulkan-dos-donts/): use `VK_IMAGE_LAYOUT_UNDEFINED` when prior contents are not needed | Plan 8.0(b) "drop clears a pass fully overwrites"; the 4K RGBA8 surface (`composite.cpp:930`) | Medium / low (exact when provably overwritten) / NONE |
| Depth compare flips (less to greater) disable Z-cull | NVIDIA dos and don'ts | Only if a mode flips depth func mid-frame; grep modes for reversed-Z mixing | Low / low / NONE |
| Barriers flush the pipeline; use one barrier set (synchronization2) | NVIDIA dos and don'ts | QRhi inserts its own barriers per pass; many tiny passes (Neon Lake: seven) multiply them: merge passes (plan 8.3) | Medium / low / NONE |
| Offscreen layers: each full-screen layer is a 4K write plus a 4K read in the composite | 8.0 measurements (1.9 ms expanded at 405 MHz memory) | `composite.cpp` surface and wallpaper composite; 4bbfa34e4 (discard zero texels) already queued | High, already in flight / low / NONE |
| Depth format: D24S8 or D32F; D32S8 is not optimal | NVIDIA dos and don'ts | Verify the format QRhi picks for scene targets with depth | Low / low / NONE |
| Pipeline creation hitch | NVIDIA: use a pipeline cache and create asynchronously | Already cached; check first-frame pipelines of a new mode during the saver (hitches, not steady-state cost) | Low / low / NONE |
| Memory budget: stay under `VK_EXT_memory_budget` or the driver demotes allocations | NVIDIA dos and don'ts | `native/core/src/scene_targets.cpp` allocations; many 4K RGBA16F targets (one is 66 MB) | Low (4090 has 24 GB) / low / NONE |
| Swapchain readback flag leaves compression off | Qt docs | `UsedAsTransferSource` is only for the harness; confirm the product swapchain never sets it | Low / none / NONE |

## 6. Vulkan-specific opportunity ladder (operator research promotion, 4 Dec 2026)

This section turns the previously scattered Vulkan capability notes into an **agent-executable optimisation digest**.
It does not authorize a visual downgrade. The global performance contract still applies: reproduce a measured cost,
finish exact work first, keep authored logical cadence/presentation timing unchanged, and require operator visual
acceptance for any lossy result.

Primary current sources:
- Qt 6.12 QRhi: `QRhi::VariableRateShading`, `QRhi::VariableRateShadingMap`,
  `QRhi::VariableRateShadingMapWithTexture`, `supportedShadingRates(sampleCount)`,
  `QRhiCommandBuffer::setShadingRate()`, `QRhi::ShadingRateImageTileSize` and
  `QRhiShadingRateMap` (Qt 6.9+, still present in 6.12).
- Vulkan `VK_KHR_fragment_shading_rate`: coarse shading allows multiple covered pixels to share one fragment
  invocation. It does **not** reduce target resolution or geometry/raster coverage.
- Vulkan subgroup operations: invocations in a subgroup can exchange/reduce/scan values efficiently, but subgroup
  size/support is queried capability, not a constant to assume.
- NVIDIA VRS guidance: blending still happens at full sample rate, so ROP/blend-bound passes may gain little;
  4x4 is not automatically faster than 2x4/4x2. Measure rather than escalating rate blindly.

### 6.1 Ranked admission

| Rank | Technique | Status / when admitted | Expected value for SRPSS | Stop condition |
| --- | --- | --- | --- | --- |
| **1** | **Variable Rate Shading (VRS)** | **Promote as the first Vulkan-specific lossy experiment after exact per-pass waste is removed.** Start with per-draw 2x2 on one proven smooth expensive pass; image-based VRS only after that earns its place. | Potentially high at 4K where fragment shading dominates broad smooth material/atmosphere. Full-resolution geometry, target, depth and cadence remain. | No material GPU-ms reduction, visible coarse blocks/shimmer/specular damage, unsupported rate at the pass's MSAA count, or pass is blend/ROP bound. |
| **2** | **Attachment liveness / load-store-resolve audit** | Exact, bounded audit. Fold into 8.0/8.3/8.4 rather than creating a renderer project. | Potentially high if any 4K/MSAA colour/depth attachment is loaded, stored or resolved after its last real use. | Inventory proves every operation is required. Record that and close it. |
| **3** | **Subgroup operations** | Consumer-specific only after profiling identifies shared-memory/barrier/reduction/scan/compaction cost in a compute/mesh primitive. Exact-output optimisation. | Medium for future N6.1 field reductions, population compaction, mesh/task culling or another demonstrably reduction-heavy kernel. Low for today's broad fragment-cost problem. | No measured compute bottleneck, no exact mirror/equivalence proof, or savings are swallowed by extra complexity/dispatch work. |
| **Do not promote generically** | Descriptor indexing/bindless, descriptor buffers, ray tracing, multithreaded command recording | Existing decision remains: wait for a real consumer/measured descriptor or draw-recording bottleneck. | Low today. | Do not invent a consumer to justify the API feature. |

### 6.2 VRS architecture rule

VRS is a **shading-density optimisation, not a new renderer and not a quality tier by itself**.

**Operator, 18 Dec 2026 (Waveform's 4K floor, Performance 8.V):** "Then it is a good idea either way. We can use
it to absorb costs here and other places when needed and remove contention when we find it as well." VRS is a standing
tool for absorbing fragment cost where this matrix allows it; it never replaces removing a contention or cost at its
source. The rules below still govern each use. **Its setting (operator, 18 Dec 2026):** "Important that VRS is a
toggle-able setting in 3D Quality. Default will be on though, even on high unless I say otherwise." One boolean in the
`scene3d` section on the 3D Quality tab, on by default at every tier, read live; a pass's coarse rate applies only
while it is on and the device supports the rate at the pass's sample count. It reaches Settings as the ownership rule
below requires: a shared 3D Quality feature, never a mode-local key or bespoke row.

**Product-surface ownership:** this document decides whether a renderer/pass earns VRS. User-facing persistence,
inheritance and Settings controls belong to `Docs/Future_Work/Scene3D_Quality_Architecture.md` / Current Plan 8.10.
Do not add a mode-local VRS key, Studio property or bespoke Settings row directly from a successful benchmark.
A mode may finish the renderer experiment first; it enters Settings only through the shared quality-feature registry
after 8.10a/b exists.

1. Query `QRhi::VariableRateShading` and `supportedShadingRates(sampleCount)` on the actual target/device. Never
   assume 2x2 or a coarser rate is legal with the pass's current MSAA count.
2. First experiment is deliberately simple: one existing expensive smooth pass, identical 4K target/camera/input,
   **1x1 control versus 2x2 per-draw shading rate**, no other optimisation mixed into the A/B.
3. Pipeline declares `QRhiGraphicsPipeline::UsesShadingRate`; set 1x1 explicitly again before subsequent sharp
   content so state cannot leak across draws.
4. Record pass GPU median/p90, whole Visualizer GPU median/p90, GPU clock/power, and the unchanged physical/logical
   cadence evidence. Compare full-resolution stills plus close crops at edges/highlights and real motion.
5. Reject a win that comes from lowering authored simulation/publication cadence, reducing render-target resolution,
   dropping geometry, changing MSAA, or changing the material. VRS is the only variable in the first A/B.
6. **Image-based VRS is phase two only.** It uses a persistent target-owned `R8UI` shading-rate texture sized from
   `ceil(target / ShadingRateImageTileSize)`. Attaching a map changes render-pass/pipeline compatibility in QRhi,
   so create/warm the compatible target/pipelines outside visible drawing; never rebuild them per frame.
7. A dynamic shading-rate map must cost materially less than the shading it saves. Prefer stable semantic masks
   (known atmosphere/interior/edge regions) or low-rate updates before proposing a full-frame analysis pass that
   merely moves the cost elsewhere.
8. When a shading-rate map and per-draw rate coexist, Qt uses the coarser result and exposes no combiner control.
   Do not stack them casually.
9. Treat VRS as **lossy** even when no difference is immediately visible. Operator visual acceptance is required
   before it becomes a product/default quality path.
   Waived for VRS by the operator, 18 Dec 2026: it ships as a 3D Quality toggle that turns it off
   ([Scene3D_Quality_Architecture 5.2](Scene3D_Quality_Architecture.md#52-initial-auto-policy)).

### 6.3 VRS suitability matrix

The words **DO NOT TRY** mean the content's identity is high-frequency enough that coarse fragment shading attacks
the feature we are trying to preserve. An agent must not burn a slot "just to see" unless new profiling evidence
shows a different pass structure than documented here.

| Mode / pass family | VRS verdict | Why / first experiment |
| --- | --- | --- |
| **Waveform Ribbon: ribbons, strands, sparks, thin emissive edges** | **DO NOT TRY** | The authored picture is thin, moving high-frequency geometry and highlights. Coarse shading risks broken widths, sparkle loss and temporal shimmer. Keep 1x1. |
| **Waveform Ribbon: mist / broad atmosphere** | **PRIME CANDIDATE** | Soft low-frequency field. Test 2x2 only if the pass is still full-resolution and materially expensive after N4.f2/reduced-resolution work; do not stack two lossy reductions without separate evidence. |
| **Waveform floor / broad wet material** | **CONDITIONAL** | Broad shading may benefit, but reflection edges and ribbon contact must remain clean. Prefer a separable broad-material pass or later image map; not a blanket 2x2 over sharp reflected ribbons. |
| **Extruded Bubble: bubble silhouettes, rims, thin-film/refraction highlights** | **DO NOT blanket per-draw 2x2** | Silhouette and rapidly changing optical highlights define the bubbles. A later map may keep 1x1 around edges/high-frequency regions and coarse-rate only broad interiors, but only after simpler candidates prove VRS. |
| **Extruded Bubble: broad water/background/atmospheric shading** | **GOOD CANDIDATE** | Large smooth regions can be fragment-heavy at 4K. Test a separable smooth pass first. |
| **Extruded Bubble: near-defocus / transparent blended layers** | **PROFILE FIRST** | Shader may be expensive and visually soft, but blending remains full-rate with VRS; if the pass is ROP/blend bound the gain may be negligible. Never infer value from softness alone. |
| **Neon Lake: wire terrain, contour/emissive lines** | **DO NOT TRY** | Line fidelity is the content. Keep 1x1. |
| **Neon Lake: broad water/reflection material** | **GOOD CANDIDATE if separable** | Smooth water/reflection regions are plausible 2x2 targets, but shorelines, crest edges and bright lines stay 1x1. Re-evaluate after 8.3's exact sky/reflection work because that may remove the cost first. |
| **Spectrum / Oscilloscope / Spline Curve** | **DO NOT TRY** | Primarily thin bars/curves/graticules/lines; already comparatively cheap and visually sensitive. |
| **Extruded Spectrum** | **DO NOT TRY initially** | Geometry/edges dominate and current GPU cost is already tiny. No reward. |
| **Sphere** | **DO NOT TRY initially** | Voxel/cube boundaries and edge treatment are high-frequency; current GPU cost is tiny. No reward. |
| **Bloom/glow reductions already running below full resolution** | **DO NOT stack by default** | Existing reduced-resolution treatment already attacks fragment count. Add VRS only if profiling proves substantial residual shader cost and a separate A/B proves no compounded quality loss. |
| **Native composite, rounded card edge, UI/HUD/text** | **DO NOT TRY** | Exact pixel edges, clipping, typography and UI chrome must stay full-rate; this is also the wrong architectural layer for an artistic-quality trade. |
| **Transitions** | **DO NOT TRY initially** | Short-lived and generally cheap; optimise persistent Visualizer 4K cost first. Reopen only with a measured expensive transition pass. |
| **Melt Pool: broad chamber concrete / subdued walls** | **PRIME FUTURE CANDIDATE** | Large low-frequency materials, especially away from silhouettes. Design the native mode so sharp and coarse-rate pass regions remain separable. |
| **Melt Pool: broad liquid interior** | **CONDITIONAL / likely map candidate** | Potentially expensive glossy material, but moving crest/specular structure matters. Keep crests/silhouettes/highlights 1x1; coarse-rate only demonstrably smooth interior regions. |
| **Melt Pool: crests, droplets, silhouette, narrow specular/emissive detail** | **DO NOT TRY** | These features communicate the liquid's shape and reaction. Full-rate shading is part of the art target. |
| **Concrete Rain: broad wet pavement / fog / subdued architecture** | **GOOD FUTURE CANDIDATE** | Broad smooth regions can tolerate lower fragment density if reflections/contact detail are protected. |
| **Concrete Rain: rain streaks, droplets, impact crowns/ripple edges** | **DO NOT TRY** | Thin transient geometry and impact detail are precisely what VRS damages. |

### 6.4 VRS proof packet

An agent claiming VRS value supplies one small packet, not a new benchmark framework:

- device/backend + queried VRS feature flags, shading-rate tile size and supported rates for the tested sample count;
- exact target/pass name, target resolution/format/MSAA and whether blending is enabled;
- 1x1 vs candidate rate, no other code/setting difference;
- pass and whole-scene GPU median/p90, GPU clock and power, frame/presentation cadence and logical revision rate;
- full-resolution before/after stills plus edge/highlight crops, and a short native motion capture if the pass moves;
- pixel-diff summary for information only, never an automatic artistic acceptance oracle;
- explicit verdict: **reject / conditional / operator-accepted**, with the rejected experiment removed cleanly;
- feature-off path allocates no VRS-only map/resource and restores exact original pixels;
- if operator-accepted, name the exact admitted mode/pass recipe for 8.10d; **do not implement its user-facing
  setting in this optimization slice** unless the shared 3D Quality feature architecture already exists.

### 6.5 Subgroup operations: targeted only

Subgroups are useful when a shader is spending measurable time on workgroup-shared communication, reductions, scans,
ballots or stream compaction. Vulkan defines them as efficiently communicating invocations below workgroup scope;
their size and supported operations are queried properties and may vary by implementation.

**Candidate consumers only after profiling:**
- N6.1 dynamic surface field reductions/min-max/active-cell bookkeeping if those kernels become material;
- bounded particle/population compaction or prefix scans;
- N6.7 mesh/task culling or work allocation;
- an existing tile/reduction kernel only if its current compute time is itself significant.

**Do not:**
- rewrite fragment shaders around subgroup tricks merely because the extension exists;
- hard-code subgroup size 32 because the development GPU is NVIDIA;
- assume one subgroup covers a whole workgroup;
- replace an already-cheap compute path without an isolated before/after GPU measurement;
- introduce divergent Vulkan-only semantics. Output/state must match the existing algorithm exactly.

A subgroup optimisation must have an exact CPU/reference or prior-GPU-output oracle, capability/size negatives, and
a non-subgroup fallback. If it cannot beat the existing kernel materially, delete it and retain the evidence note.

### 6.6 Attachment liveness / load-store-resolve audit

This is the **exact** Vulkan-side companion to the lossy VRS work and overlaps current 8.0/8.3/8.4. Do not build a
new frame graph to perform it. For each expensive 4K/MSAA native target, make a one-page table:

`attachment | format | samples | first writer | later readers | load required? | store required? | resolve required? | final lifetime`

Then verify the Vulkan/QRhi pass actually matches that liveness. Highest-value suspects are multisampled colour,
depth and MRT attachments at 4K. Remove only operations proven dead:
- no load/clear if the first writer fully overwrites the attachment;
- no store after the final use when the backend/QRhi target semantics allow discard;
- no resolve for an attachment nobody subsequently samples;
- no retained intermediate merely because an older pass graph once needed it.

If the inventory shows no redundant load/store/resolve, close the audit. **The correct result may be "nothing to
optimise."** Do not mutate attachment semantics to manufacture a win.


## 7. Ranked experiments to measure

1. E4 then E2: present method and window styles on a clean visible run (no code, certain to be informative).
2. E1: per-app "Prefer layered on DXGI Swapchain". Biggest potential. Gate on the swaps/s diff because layered MAILBOX
   cases have been reported to run slower (WATCH).
3. E5: Qt Quick on D3D11 for the flip ceiling, content only.
4. E3: FIFO-history swapchain at the swapchain owner. Only if E1 shows layered is costly or cannot be set from a
   product. A shipped product cannot rely on a control-panel setting; E3 or an NVAPI DRS profile written at install time
   are the only product routes (a DRS profile edit is a persistent driver change: needs the operator's explicit yes).
5. 8.0 round 2 follow-ons (already planned): fold or discard static 4K layers, no-clear passes, RGBA8 intermediates,
   MSAA resolve/store policy, 2x versus 4x (8.10), pass merging (8.3). Their win is exact and independent of the present
   path.
6. Pinned-clock A/B with watts to attribute governor versus our cost (measurement only).

## 8. Not proposed (timing, or poor value)

- NoVSync, swap interval, `QSG_RENDER_LOOP`, frame pacer, `VK_KHR_present_wait`, `VK_EXT_present_timing`,
  `VK_EXT_swapchain_maintenance1` present-fence tricks, `MinimalBufferCount` toggling, mailbox/immediate changes: all
  OFF LIMITS or WATCH-grade with negligible win.
- `VK_EXT_full_screen_exclusive`: changes window and mode semantics; Qt does not expose it.
- "Prefer maximum performance": hides the problem as watts.
- A D3D11/D3D12 port of the native core: out of scope; E5 measures the ceiling first.

## 9. Open caveats

- Present-mode selection in `qrhivulkan.cpp` (NoVSync to IMMEDIATE/MAILBOX, `minImageCount`) was not confirmed from
  source; log `vkCreateSwapchainKHR` parameters (presentMode, imageCount, compositeAlpha, imageExtent) once to settle
  it.
- The FIFO-history result is a single forum post; the layered-versus-native cost is workload-specific; the RedirectedBlt
  cost figures here are arithmetic, not measurements. 8.0's own ETW numbers remain the reference.
