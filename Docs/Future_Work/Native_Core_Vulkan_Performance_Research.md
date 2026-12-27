# Native Core and Vulkan: performance research

## Summary

What is known about the frame cost that is not in our passes (the Windows present path, driver traps) and about the
Vulkan-only levers: variable rate shading, attachment liveness, subgroups. VRS is built for three modes; which pass may
take it is section 6.

## Index

- [Scope and status](#scope-and-status)
- [1. What is measured and what is not](#1-what-is-measured-and-what-is-not)
- [2. Present path: what is believed, not proved](#2-present-path-what-is-believed-not-proved)
- [3. Qt and driver traps that touch our passes](#3-qt-and-driver-traps-that-touch-our-passes)
- [6. Vulkan-specific opportunities](#6-vulkan-specific-opportunities)
  - [6.1 Ranked admission](#61-ranked-admission)
  - [6.2 VRS architecture rule](#62-vrs-architecture-rule)
  - [6.3 VRS suitability matrix](#63-vrs-suitability-matrix)
  - [6.5 Subgroups: targeted only](#65-subgroups-targeted-only)
  - [6.6 Attachment liveness audit](#66-attachment-liveness-audit)
- [7. Not proposed](#7-not-proposed)

## Scope and status

HARD RULE (operator): no change to refresh rate, swap interval, vsync/NoVSync, the pacer or render loop timing, or the
Visualizer's 90 Hz cadence. Every item below carries a "Timing" flag: NONE (cannot touch timing), WATCH (identical by
design but could change throttling, so the frame cadence must be diffed before and after), or OFF LIMITS (not proposed).

Owner of the live measurement work: `Docs/Tasks/Performance.md`. UNVERIFIED marks a claim from one report or memory:
prove it on the RTX 4090 before relying on it.

## 1. What is measured and what is not

- The present is a blit (`Blt | RedirectedBlt` in the trace). **Measured 21 Dec** (elevated queue trace, Kelp
  display-wide at 4K on the TV): the copy ends 0.006 ms after the frame it waits for (0.029 as a card) and DWM's own
  work is 0.4-0.8 ms a composed frame for the whole desktop. The present experiments can win at most part of DWM's
  share.
- Qt Quick has no damage-region path: the whole window is redrawn every frame. Only per-pixel cost inside passes is
  ours.
- GPU % is relative to the current clock (at P5 the same work reads about 2.4x higher): judge by milliseconds at a
  pinned clock and by watts.

## 2. Present path: what is believed, not proved

- NVIDIA's "Vulkan/OpenGL present method" setting chooses between a native redirected blit and a layered DXGI flip path;
  reports of the difference are mixed per workload (UNVERIFIED for us).
- One forum report: a window whose swapchain was never FIFO presents as "Copy with GPU GDI" (UNVERIFIED). Ours never is,
  since swap interval 0 (`rendering/quick/bootstrap.py`) maps to NoVSync, which we do not touch.
- Flip eligibility needs a monitor-exact window with no layered style, nothing on top; harness windows at opacity 0 are
  layered, so only a visible run's trace counts.
- A product cannot rely on a control-panel setting; a driver profile written at install is a persistent change and needs
  the operator's yes. Fullscreen-exclusive, present-wait and present-timing extensions are not proposed (timing).

## 3. Qt and driver traps that touch our passes

- Qt's D3D11 backend has a flip model; the core is Vulkan, so a D3D port is not proposed. `QSG_*` environment knobs are
  for diagnostics only; a static window is cheap only because Qt skips the frame.
- Qt Quick's own pass already clears, so a black clear colour is the cheapest background; opaque items let early depth
  reject what is covered.
- A multisampled 4K target costs in resolve and store: never store MSAA colour or depth that nothing reads. A clear a
  later pass fully overwrites is waste. D32S8 is not an optimal depth format. Many tiny passes multiply barriers.
- Do not make "maximum performance" power modes a fix: they hide cost as watts.

## 6. Vulkan-specific opportunities

A visual change still needs the operator's eyes except where he waived it (VRS, below); exact work comes first; authored
cadence and presentation timing never move.

### 6.1 Ranked admission

| Rank | Technique | Status / when admitted | Expected value for SRPSS | Stop condition |
| --- | --- | --- | --- | --- |
| **1** | **Variable Rate Shading (VRS)** | **Built** (per-draw: Waveform's floor, Kelp's shafts, Concrete Rain's street and water). Image-based VRS only after it earns its place. | Potentially high at 4K where fragment shading dominates broad smooth material/atmosphere. Full-resolution geometry, target, depth and cadence remain. | No material GPU-ms reduction, visible coarse blocks/shimmer/specular damage, unsupported rate at the pass's MSAA count, or pass is blend/ROP bound. |
| **2** | **Attachment liveness / load-store-resolve audit** | Exact, bounded audit. Fold into 8.0/8.3/8.4 rather than creating a renderer project. | Potentially high if any 4K/MSAA colour/depth attachment is loaded, stored or resolved after its last real use. | Inventory proves every operation is required. Record that and close it. |
| **3** | **Subgroup operations** | Consumer-specific only after profiling identifies shared-memory/barrier/reduction/scan/compaction cost in a compute/mesh primitive. Exact-output optimisation. | Medium for future N6.1 field reductions, population compaction, mesh/task culling or another demonstrably reduction-heavy kernel. Low for today's broad fragment-cost problem. | No measured compute bottleneck, no exact mirror/equivalence proof, or savings are swallowed by extra complexity/dispatch work. |
| **Do not promote generically** | Descriptor indexing/bindless, descriptor buffers, ray tracing, multithreaded command recording | Existing decision remains: wait for a real consumer/measured descriptor or draw-recording bottleneck. | Low today. | Do not invent a consumer to justify the API feature. |

### 6.2 VRS architecture rule

VRS is a shading-density lever, not a renderer and not a tier. **Operator, 18 Dec 2026:** "Then it is a good idea either
way. We can use it to absorb costs here and other places when needed and remove contention when we find it as well." It
never replaces removing a cost at its source. Its switch, its default (on) and the waiver of visual acceptance are
[3D Quality's](Scene3D_Quality_Architecture.md#5-vrs); a mode enters Settings only through the quality-feature registry,
never a mode-local key.

1. Query `supportedShadingRates(sampleCount)` on the real target; never assume 2x2 is legal at the pass's sample count.
2. The first A/B is one smooth expensive pass, 1x1 against per-draw 2x2, VRS the only variable (no change of
   resolution, geometry, MSAA, material or publication rate).
3. The pipeline declares `UsesShadingRate`; set 1x1 again before sharp content.
4. Record pass and scene GPU median and p90, clock and power, cadence, full-resolution stills, edge and highlight crops
   and motion.
5. Image-based VRS is a second step: a persistent `R8UI` map sized from the tile size, pipelines warmed outside visible
   drawing, preferably a stable semantic mask. A map must cost much less than it saves; with a per-draw rate Qt takes
   the coarser and gives no combiner control.
6. A rejected experiment is removed cleanly; off allocates nothing and draws the original pixels.

### 6.3 VRS suitability matrix

**DO NOT TRY** means the content is so high-frequency that coarse shading attacks what it is; only new profiling that
shows another pass structure reopens it.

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
| **Melt Pool: broad chamber concrete / subdued walls** | **CANDIDATE (mode deferred)** | Large low-frequency materials, especially away from silhouettes. Design the native mode so sharp and coarse-rate pass regions remain separable. |
| **Melt Pool: broad liquid interior** | **CONDITIONAL / likely map candidate** | Potentially expensive glossy material, but moving crest/specular structure matters. Keep crests/silhouettes/highlights 1x1; coarse-rate only demonstrably smooth interior regions. |
| **Melt Pool: crests, droplets, silhouette, narrow specular/emissive detail** | **DO NOT TRY** | These features communicate the liquid's shape and reaction. Full-rate shading is part of the art target. |
| **Concrete Rain: broad wet pavement / fog / subdued architecture** | **BUILT**: street and water | Broad smooth regions can tolerate lower fragment density if reflections/contact detail are protected. |
| **Concrete Rain: rain streaks, droplets, impact crowns/ripple edges** | **DO NOT TRY** | Thin transient geometry and impact detail are precisely what VRS damages. |

### 6.5 Subgroups: targeted only

Only for a compute or mesh kernel whose measured time is reductions, scans, ballots or compaction. Sizes are queried,
never assumed 32; output identical to the existing kernel, with a non-subgroup fallback; no fragment-shader tricks. If
it does not beat the kernel materially, delete it and keep a note.

### 6.6 Attachment liveness audit

Exact work: for each 4K or MSAA target, a table of attachment, format, samples, first writer, later readers, load, store
and resolve needed, lifetime; remove only what is proved dead. "Nothing to optimise" is a valid result.

## 7. Not proposed

NoVSync, swap interval, render loop, pacer and present-extension changes (timing); fullscreen exclusive; maximum
performance power modes; a D3D port of the core.
