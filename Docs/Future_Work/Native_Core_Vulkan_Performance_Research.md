# Native Core and Vulkan: Performance Research (30 Nov 2026)

Scope: why a fullscreen 4K saver costs 10-25 % GPU, what the present path does, and which cost-per-frame levers are known.
Grounding: Current_Plan.md 8.0 ("The present", line 167), `rendering/quick/` window and bootstrap, `native/core/src`.
Nothing was run, opened or built for this document. Web findings are quoted from search summaries and fetched pages; where a
claim rests on one forum post or on memory of Qt's source, it is marked UNVERIFIED and must be proven on the 4090 before
anyone relies on it.

HARD RULE (operator): no change to refresh rate, swap interval, vsync/NoVSync, the pacer or render loop timing, or the
Visualizer's 90 Hz cadence. Every item below carries a "Timing" flag: NONE (cannot touch timing), WATCH (identical by design
but could change throttling, so the frame cadence must be diffed before and after), or OFF LIMITS (not proposed).

## 1. Summary

1. The `Blt | RedirectedBlt` present very probably comes from NVIDIA's "Vulkan/OpenGL present method" resolving to
   Native (a DWM-redirected blit) rather than the DXGI-layered flip path. Our swapchain is probably created without ever
   using FIFO (see 2.2), and one NVIDIA forum report ties exactly that to PresentMon's "Composed: Copy with GPU GDI".
2. The per-frame cost of that blit at 4K is not in our QRhi timestamps. Rough arithmetic: a 4K RGBA8 surface is 33.2 MB; a
   copy reads and writes 66 MB per frame, about 6 GB/s at 90 Hz, then DWM reads it again to compose. At a parked memory clock
   (405 MHz in the 8.0 notes) this is a meaningful slice of the 3D engine's time. This is an estimate, not a measurement.
3. Qt Quick has no damage-region path: it redraws the whole window every frame. That is a design constant; only per-pixel
   cost inside the pass is ours to cut.
4. GPU % in Task Manager is relative to the current clock. At P5 the same work reads about 2.4x higher (2.76 ms vs 1.17 ms,
   from 8.0), so judge by milliseconds at a pinned clock and by watts, not by the percentage.

## 2. Windows present models

### 2.1 What the flip model needs (Microsoft)

Source: [For best performance, use DXGI flip model](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model),
[DXGI flip model](https://devblogs.microsoft.com/directx/dxgi-flip-model/).

- Blt model ("DISCARD/SEQUENTIAL") copies each frame into a surface owned by the window or screen. Flip model shares the app's
  buffers with the compositor; Direct Flip and Independent Flip are optimisations of flip model only.
- DirectFlip: swapchain buffers equal the screen size and the client region covers the screen. Panel-fitter and MPO variants
  accept a scale factor. Once flipped, "the DWM can go to sleep" and frames reach the screen with the efficiency of exclusive
  fullscreen. If something lands on top, DWM composes, reverse-composes (FLIP_DISCARD only) or uses MPO.
- Microsoft says blt at 4K has extra cost (hybrid GPU case documented; the copy overhead is not quantified).
- Unthrottled present in flip model needs DXGI ALLOW_TEARING; relevant only to the D3D backends (section 3).

### 2.2 Why Vulkan on NVIDIA shows RedirectedBlt

- NVIDIA has two Vulkan/OpenGL windowed present paths, chosen by the driver setting "Vulkan/OpenGL present method"
  (Auto, Prefer Native, Prefer layered on DXGI Swapchain; NVAPI id `OGL_CPL_PREFER_DXPRESENT_ID` = 0x20D690F8, "Vulkan/OpenGL
  present method"; [NVAPI header](https://docs.nvidia.com/nvapi/NvApiDriverSettings_8h.html), added in driver 526.47 per
  [Ryujinx PR 6645](https://www.github.com/Ryujinx/Ryujinx/pull/6645)).
- A Khronos thread reports PresentMon "Composed: Copy with GPU GDI" for Native and "Hardware: Independent Flip" for Layered;
  NVIDIA's own description there says layered "can add minor memory and performance overhead"
  ([Khronos](https://community.khronos.org/t/vulkan-present-mode-preferred-native-vs-layered-on-dxgi-swapchain/112055)).
  "Copy with GPU GDI" is the PresentMon name for what our ETW trace calls `Blt | RedirectedBlt` (UNVERIFIED mapping, but the
  shapes match).
- Results are mixed in the wild: layered fixed stutter in one game, halved fps in an emulator's Vulkan renderer (MAILBOX),
  and reduced a 0.4 ms present to 0.02 ms in another when switching Auto to Native
  ([NVIDIA forum](https://forums.developer.nvidia.com/t/use-of-dxgi-swapchain-vulkan-opengl-present-method/329070),
  [xemu report](https://github-users.yhajoa.workers.dev/xemu-project/xemu/issues/2845)). Present-method effects are
  workload- and driver-specific: test, do not assume.
- Strong lead: [NVIDIA forum, Feb 2025, driver 572.168](https://forums.developer.nvidia.com/t/copy-w-gpu-gdi-when-vulkan-swapchain-wasnt-ever-made-with-fifo-mode/325429):
  a window whose swapchains were never created with `VK_PRESENT_MODE_FIFO_KHR` presents as "Composed: Copy with GPU GDI";
  once any swapchain for that window used FIFO (even if the live one is MAILBOX or IMMEDIATE) PresentMon reports
  "Hardware: Independent Flip". One user, one RTX 3060, no NVIDIA reply: UNVERIFIED.
- Why this matches us: the bootstrap sets `swapInterval` 0 (`rendering/quick/bootstrap.py:53`, applied at `:432`), and Qt maps
  swap interval 0 to `QRhiSwapChain::NoVSync` ([QTBUG-99950](https://bugreports-test.qt.io/browse/QTBUG-99950), which says both
  render loops do so). On Vulkan NoVSync selects a non-FIFO present mode (IMMEDIATE, else MAILBOX: from memory of
  `qrhivulkan.cpp`, UNVERIFIED because the source pages could not be read in full here). So no swapchain on our window is ever
  FIFO. We must not touch NoVSync, so the experiment in 2.4 keeps the live mode as is.
- Other Windows facts: `VK_EXT_full_screen_exclusive` would force a fullscreen-exclusive mode change (alt-tab, multi-display and
  saver-exit behaviour all change); Qt does not expose it; not proposed. `VK_KHR_present_wait` and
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

Each is measured with `tools/gpu_present_trace.py` (visible fullscreen run, operator-sanctioned) comparing present method,
frames per second, QRhi timestamps and 3D-engine milliseconds.

| # | Experiment | Expected win | Risk | Timing |
| --- | --- | --- | --- | --- |
| E1 | In NVIDIA Control Panel set Vulkan/OpenGL present method to Prefer layered on DXGI Swapchain for the saver's exe only (or via NVAPI DRS id 0x20D690F8 on a profile), then repeat the 8.0 trace. Zero code. | High if it flips to Independent Flip (removes the 4K blit and DWM compose, perhaps 0.2-0.55 ms plus DWM work) | Reports of halved frame rate under MAILBOX and of gutter/resize artefacts; frame cadence must be diffed | WATCH (layered path may throttle differently; verify swaps/s stays 89.7) |
| E2 | Same trace with "Prefer Native" explicitly (Auto may already pick it) as the control. | None (baseline) | None | NONE |
| E3 | FIFO-history test: before Qt creates its NoVSync swapchain on the window's `VkSurfaceKHR`, create and destroy a FIFO swapchain on the same surface, then let Qt proceed (live mode stays non-FIFO). Candidate home: the swapchain owner, between the core's device hand-over (D6) and first show. If Qt's swapchain already exists the test needs a separate throwaway window to see whether the history is per HWND (the report says per window). | Medium to high if the forum report generalises | Medium: touching the swapchain owner; extra surface lifetime; one anecdote only | WATCH (does not change the live present mode; confirm) |
| E4 | Dump `GWL_EXSTYLE` and `GWL_STYLE` of the visible window and PresentMon's mode on a clean desktop (nothing else visible, cursor hidden). If the mode is already "Composed: Copy with GPU GDI" on a perfectly clean fullscreen, window styles are not the cause and 2.2 stands. | Diagnostic | None | NONE |
| E5 | Same Qt Quick scene with `QSG_RHI_BACKEND=d3d11` (Qt Quick content only, no native core): does Qt's D3D11 swapchain land in Independent Flip on this display? Tells whether the display, DWM and window are eligible at all. | Diagnostic; sets the ceiling for the Vulkan fix | None (not shipped) | NONE (but see QTBUG-99949 below) |

## 3. Qt RHI on Windows

- D3D11: source summary shows the default swap effect is FLIP_DISCARD, with ALLOW_TEARING used when supported, a legacy
  blt path behind `QT_D3D_NO_FLIP` (history: [qrhid3d11.cpp](https://contribute.qt-project.org/doc/d4/d9b/qrhid3d11_8cpp_source.html),
  [commit log](https://code.qt.io/cgit/qt/qtbase.git/log/src/gui/rhi/qrhid3d11.cpp)). So Qt's D3D backends are the path with a
  guaranteed flip model. The native core is built around its own VkDevice (`native/core/src/vulkan_context.cpp:713`) and
  SPIR-V, so a D3D port is a large project and the plan names Vulkan as the main backend. Not proposed; E5 only measures.
- [QTBUG-99949](https://bugreports-test.qt.io/browse/QTBUG-99949): on Windows 10, NoVSync still throttles some frames on D3D.
  Any backend change must be cadence-diffed.
- Swapchain flags ([QRhiSwapChain](https://doc.qt.io/qt-6/qrhiswapchain.html)): `NoVSync` (OFF LIMITS), `MinimalBufferCount`
  (Vulkan; fewer buffers is memory only, but fewer buffers can change presentation throttling: WATCH, tiny win, not
  proposed), `UsedAsTransferSource` (readback only; a swapchain created with it can disable some compression: leave off in
  production, check), `SurfaceHasPreMulAlpha` (we are opaque, black `setColor` at `rendering/quick/window.py:109`; confirm the
  flag is unset so Vulkan `compositeAlpha` stays OPAQUE), `sRGB` (no).
- QSG knobs ([adaptations](https://doc.qt.io/qt-6/qtquick-visualcanvas-adaptations.html),
  [renderer](https://doc.qt.io/qt-6/qtquick-visualcanvas-scenegraph-renderer.html)): `QSG_RHI_BACKEND`, `QSG_INFO=1`,
  `QSG_RENDERER_DEBUG=render`, `QSG_RENDER_TIMING=1`, `QSG_VISUALIZE=overdraw|changes|batches`, `QSG_ANTIALIASING_METHOD`
  (vertex or msaa; make sure the window's own `QSurfaceFormat` samples is not above 0, or the swapchain is multisampled and
  resolved at 4K), `QSG_RENDERER_BUFFER_STRATEGY`. (The operator rule says no env flags for the product; these are for
  diagnostics only.) `QSG_RENDER_LOOP=threaded` is already fixed (`bootstrap.py:50`, `:368`); do not touch.
- Qt Quick damage: none. Qt builds and draws the full scene graph every frame and reports no damage rects
  ([Qt dev list, 2022](https://lists.qt-project.org/pipermail/development/2022-June/042558.html),
  [QTBUG-101976](https://bugreports.qt.io/browse/QTBUG-101976) closed Won't Do,
  [KDE 512338](https://bugs.kde.org/show_bug.cgi?id=512338)). `QSG_VISUALIZE=changes` only visualises. Consequence: a static
  window is cheap only because Qt skips the frame; with a 90 Hz Visualizer the full window is always redrawn. Mitigations are
  inside the frame: opaque items let early-z reject covered pixels ("opaque primitives are drawn front-to-back with depth
  test", Qt renderer doc; this is what 8.0 round 2's opaque cover already exploits, so a depth-less swapchain
  (`QSG_NO_DEPTH_BUFFER`) must stay off), `setColor` as the clear instead of a root Rectangle, hidden or `visible: false`
  items instead of covered ones, and `mutabilityGroup` so static content is not re-uploaded.
- Default render pass in QRhi Vulkan: colour LOAD_OP_CLEAR with STORE (DONT_CARE with MSAA); depth cleared and not stored.
  So Qt's own pass already clears; that is why `setColor` black is the cheapest background (sources: `createDefaultRenderPass`
  in qrhivulkan.cpp, summarised from the fetched page).
- Pipeline cache: Qt Quick can persist it ([QQuickGraphicsConfiguration](https://doc.qt.io/qt/qquickgraphicsconfiguration.html));
  ours is already handled (`native/core/src/host_adapter.cpp:215`, `:332`; job service `:653-656`, `:753`). KWin disabled it
  because load and save sync the disk on the render thread ([KWin MR 5810](https://invent.kde.org/plasma/kwin/-/merge_requests/5810)):
  confirm our save never happens on the render thread mid-saver. No win expected, not an experiment.

## 4. GPU clocks and the low-load penalty

- No NVIDIA document gives P-state hysteresis for Ada. Facts available: "Prefer maximum performance" pins boost clocks at
  any load; Normal/Adaptive scales with load and ramps down slowly ([NVIDIA forum](https://forums.developer.nvidia.com/t/nvidia-driver-has-a-habit-of-keeping-my-gpu-at-the-highest-performance-level/118113/17),
  [FPS Review](https://www.thefpsreview.com/2019/12/04/nvidia-geforce-driver-power-mode-settings-compared/2)). A light load
  reads high GPU % exactly because the clock stays low; a per-app "maximum performance" profile would lower the % and raise
  the watts, which is the wrong fix for a screensaver. Not recommended.
- Proper A/B: pin clocks only to attribute (`nvidia-smi -lgc` / `-lmc`, administrator, measurement session only, then
  restore) and record watts (`nvidia-smi --query-gpu=power.draw`) alongside milliseconds. Task Manager % is a poor metric.
  Timing: NONE (it is a probe). This is an allowed experiment only with the operator's yes each time per the display-control
  rule, since it changes machine state.
- What low-load renderers do (from the 8.0 record and the Microsoft/NVIDIA guidance): fewer full-screen passes, skip or fold
  static layers, drop clears a later pass fully overwrites, render glow/bloom/blur intermediates below full resolution (lossy:
  operator's call), use RGBA8 where RGBA16F is not needed (halves bandwidth; 8.0 lever (c) already weighs this), avoid
  MSAA where an edge-only technique suffices (8.10).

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

## 6. Ranked experiments to measure

1. E4 then E2: present method and window styles on a clean visible run (no code, certain to be informative).
2. E1: per-app "Prefer layered on DXGI Swapchain". Biggest potential. Gate on the swaps/s diff because layered MAILBOX
   cases have been reported to run slower (WATCH).
3. E5: Qt Quick on D3D11 for the flip ceiling, content only.
4. E3: FIFO-history swapchain at the swapchain owner. Only if E1 shows layered is costly or cannot be set from a product.
   A shipped product cannot rely on a control-panel setting; E3 or an NVAPI DRS profile written at install time are the only
   product routes (a DRS profile edit is a persistent driver change: needs the operator's explicit yes).
5. 8.0 round 2 follow-ons (already planned): fold or discard static 4K layers, no-clear passes, RGBA8 intermediates,
   MSAA resolve/store policy, 2x versus 4x (8.10), pass merging (8.3). Their win is exact and independent of the present path.
6. Pinned-clock A/B with watts to attribute governor versus our cost (measurement only).

## 7. Not proposed (timing, or poor value)

- NoVSync, swap interval, `QSG_RENDER_LOOP`, frame pacer, `VK_KHR_present_wait`, `VK_EXT_present_timing`,
  `VK_EXT_swapchain_maintenance1` present-fence tricks, `MinimalBufferCount` toggling, mailbox/immediate changes: all
  OFF LIMITS or WATCH-grade with negligible win.
- `VK_EXT_full_screen_exclusive`: changes window and mode semantics; Qt does not expose it.
- "Prefer maximum performance": hides the problem as watts.
- A D3D11/D3D12 port of the native core: out of scope; E5 measures the ceiling first.

## 8. Open caveats

- Present-mode selection in `qrhivulkan.cpp` (NoVSync to IMMEDIATE/MAILBOX, `minImageCount`) was not confirmed from source;
  log `vkCreateSwapchainKHR` parameters (presentMode, imageCount, compositeAlpha, imageExtent) once to settle it.
- The FIFO-history result is a single forum post; the layered-versus-native cost is workload-specific; the RedirectedBlt
  cost figures here are arithmetic, not measurements. 8.0's own ETW numbers remain the reference.
