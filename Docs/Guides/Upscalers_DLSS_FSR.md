# DLSS and FSR in the native core: current versions, placement and proof

[Return to the live plan](../../Current_Plan.md) · Owner of the upscaler work the operator ordered on 19 Dec 2026.

## Summary

The operator ordered (19 Dec 2026) the current NVIDIA DLSS and the current AMD FSR as optional render methods for the
modes, or parts of modes, where they lose least, never FSR alone on this RTX 4090, proven with no ghosting and minimal
loss. Accepted by the operator (19 Dec): Render Method's Native | DLSS | FSR at Quality, Extruded Bubble's whole scene
(P1-P5). The frozen product ships the runtimes (P5, proven by the full build of 20 Dec: the core loaded from the frozen
Dashboard's own `rendering/native`, ABI 80 with the four DLLs beside it, reports DLSS and FSR built in and available on
the RTX 4090, `tools/upscaler_facts.py --module-dir release/dashboard/rendering/native`; the licences ship in
`third_party_notices`). The owners: `tools/build_layout.ps1` ships every DLL the module's manifest lists beside the
core, `tools/linux_build.py` every file it lists, `frozen_build_audit.py` holds each build copy to the staged one, and
`third_party_notices.py` names NVIDIA DLSS 310.9.16 and AMD FidelityFX FSR 3.1.6 with their licences and refuses a
runtime without one (each `.dll` or `.so` it finds in the product's `rendering/native`, the Linux ones placed after
Nuitka included). Linux ships DLSS's runtime too, and builds FSR from AMD's source (`libamd_fidelityfx_loader_vk.so`,
`native/core/ffx_loader`; its section below holds its build and proof). This guide records what "current" means, where
each method goes and how it is proven. It landed Future_Work N6.9 and Performance 8.10c's DLSS and FSR half. DLSS draws
with its light model since 27 Dec ([DLSS's models](#dlsss-models)). The Render Method row has no Auto; the 3D Quality
tier and feature rows keep theirs (operator, 19 Dec late: "We can leave Auto with the current visual design
improvements").

## Index

- [Current versions (researched 19 Dec)](#current-versions-researched-19-dec)
- [Placement](#placement)
- [Break-even with the light model](#break-even-with-the-light-model)
- [A mode taking the whole-scene upscale](#a-mode-taking-the-whole-scene-upscale)
- [Steps](#steps)
- [A scene drawn once and kept: Concrete Rain (22 Dec)](#a-scene-drawn-once-and-kept-concrete-rain-22-dec)
- [What the upscalers are told of motion (22 Dec)](#what-the-upscalers-are-told-of-motion-22-dec)
- [DLSS's models](#dlsss-models)
- [Linux: FSR built from AMD's source](#linux-fsr-built-from-amds-source)
- [Proof](#proof)

## Current versions (researched 19 Dec)

- **DLSS 4.5** (SDK released 2026): Super Resolution with the second-generation transformer model; the SDK is built on
  Streamline, and NVIDIA's NGX path remains the direct route. DLSS 5 (3D-guided neural rendering) runs on RTX 50 only,
  so not on this machine. To confirm before code: the Vulkan route of the 4.5 SDK (Streamline or NGX direct), its
  redistributable files, licence terms, and its Linux libraries (Linux parity).
- **AMD FSR SDK 2.4 "Redstone"** (28 Oct 2026): the first Redstone release with Vulkan; FSR Upscaling 4.1.2 (machine
  learning, AMD hardware) with the analytical FSR 3.1.6 as its fallback, which is what an NVIDIA GPU runs. Vulkan comes
  through the SDK's own DLLs. To confirm before code: the files, licence, and whether the Vulkan path builds on Linux.
- **Acquired 19 Dec (official GitHub, shallow clones at the tag; the operator's authorisation):** NVIDIA `NVIDIA/DLSS`
  tag `v310.9.16` (16 Oct 2026, the newest; `include`, `lib` with the Windows and Linux runtime libraries, `doc`,
  NVIDIA's licence) at `F:\Programming\Portable Installs\DLSS_SDK\310.9.16`; AMD
  `GPUOpen-LibrariesAndSDKs/FidelityFX-SDK` tag `v2.4.0` (28 Oct 2026, the newest) at
  `F:\Programming\Portable Installs\FSR_SDK\2.4.0`. Licences read 19 Dec: SRPSS is MIT. DLSS is NVIDIA's proprietary SDK
  (its clause: the SDK may never be made subject to an open-source licence), so its headers and libraries never enter
  the repository: the GitHub native build fetches tag `v310.9.16` and links NVIDIA's NGX loader
  (`include/nvsdk_ngx_helpers_vk.h`, Vulkan direct, no Streamline needed), and the frozen build ships NVIDIA's runtime
  library (`nvngx_dlss.dll`, `libnvidia-ngx-dlss.so` on Linux) under NVIDIA's terms with its notice. FSR SDK 2.4 is MIT
  (`docs/license.md`) and may be vendored or fetched the same way.
- Sources: [DLSS 4.5
  SDK](https://wccftech.com/nvidia-dlss-4-5-sdk-now-available-enabling-devs-to-integrate-dynamic-frame-gen-in-games/),
  [DLSS 4.5 Super
  Resolution](https://www.nvidia.com/en-gb/geforce/news/dlss-4-5-dynamic-multi-frame-gen-6x-2nd-gen-transformer-super-res/),
  [FSR SDK 2.4 with
  Vulkan](https://www.gamingonlinux.com/2026/10/amd-fsr-sdk-2-4-is-out-with-fsr-upscaling-4-1-2-for-older-hardware-and-vulkan-support/),
  [FSR SDK
  2.4](https://www.digitalcitizen.life/amd-releases-fsr-redstone-sdk-2-4-with-vulkan-support-and-improved-frame-generation/).
  Acquire from the official GitHub or developer pages (operator's authorisation, 19 Dec), or from the operator's system.

## Placement

Temporal upscalers rebuild detail from earlier frames with per-pixel motion; they ghost where a pixel has no single
motion (transparent, refracting glass), on particles and on beat-driven flashes, and their history makes the P store
frame-history dependent. So each method upscales an **opaque layer before the glass and post passes**, never a whole
transparent frame:

- **Extruded Bubble's Kelp Habitat and backdrop** (opaque geometry with real motion: kelp vertices, terrain, camera);
  the glass, specks, bloom and defocus stay full resolution on top.
- **Waveform Ribbon's ribbons** (opaque, procedural, camera and ribbon motion known), glow at full resolution.
- Not the Extruded Bubble glass, not particles, not 2D modes. Placement is re-judged per mode by measurement.

**Placement by numbers (19 Dec, 4K, RTX 4090; per-pass `native_stream_cost.py --scale 4k`):**

- **Waveform Ribbon:** the whole frame is 0.93 ms median (`20261219_waveform_cost_4k`, the sky-behind-floor take), less
  than one DLSS evaluate. No placement pays; none is made. **Measured again with cloth and a cast shadow** (21 Dec,
  `waveform_ribbon/cost/20261221_shadow_4k`): 1.59 ms at 4K against 0.92 at DLSS Quality's input size, 0.67 saved for an
  evaluate of 0.94.
- **Extruded Bubble, Kelp Habitat off** (the 18 Dec takes): the opaque scene run is 0.74 ms (sparse take) to 2.73 ms
  (near gate) after the defocus cull. DLSS Quality on it nets +0.59 ms at best and loses 0.52 ms on the sparse take; FSR
  Quality nets +1.0 ms at best.
- **Extruded Bubble, Kelp Habitat on** (code variant a through the Vulkan identity route, the near-gate take
  re-recorded, `20261219_eb_kelp`): the opaque scene run (kelp, rock, backdrop, specks) is a steady 2.64 ms and the
  shafts 0.67, but the glass run (shells, clusters, beads, trails, near kelp) is 0.70 ms median over inputs 1200-1440
  and **4.53 ms median, 14.4 ms p90** over 1440-1680, where the bubbles come close (the whole frame there: 9.4 ms
  median, 19.4 ms p90; the timed units sum to it, nothing lies outside them). Upscaling the opaque run alone nets about
  +0.5 ms (DLSS Quality), +0.7 ms (DLSS Performance), +1.0 ms (FSR Quality), +1.5 ms (FSR Performance), against thin
  kelp leaves, the classic temporal-upscaler weakness. The frame's spikes are the glass run's overdraw, which only a
  whole-scene upscale would reach (Quality would save about 8 ms of its 14 ms p90), and which lossless work on the glass
  may cut first (Docs/Tasks/Performance.md, the Kelp Habitat 4K box).
- **Decision:** no per-layer upscale ships on today's numbers: the only placement that saves several ms is Extruded
  Bubble's whole scene before its post passes, which upscales the glass and particles (motion vectors for camera, kelp
  and bubbles; DLSS's bias-current-colour mask and FSR's reactive mask on glass and particles; jitter in every scene
  shader). That is the next upscaler step, taken now (operator, 19 Dec afternoon: nothing waits on the settings work or
  the
glass run's lossless work to measure it and prototype it; a harness stage control stands in for the settings row until
it exists; DLSS Quality only, FSR at its Quality equivalent), and proven as Proof says (no ghosting at 3x frame by
frame, loss sheets, cost). The integration stays: the facts, the
  bench and the bridge serve it and the primitives to come, each placed by its own numbers. Measurement note:
  `native_stream_cost.py` times the units over `--start`'s 240 frames and the whole record over the next 240, so the two
  are compared only over the same window (a second run from the first's whole window).
- **The whole-scene gain, measured (19 Dec 13:00, module 33bcabac with the defocus cull, Kelp take,
  `whole_scene_s<start>_<scale>` beside it):** the whole record at native 4K against DLSS Quality's input size
  (`--scale 1440p`, 2/3 per axis). Inputs 1440-1680 (the bubbles close): 9.2 ms median, 22.7 ms p90 at 4K against 4.5
  and 8.8; inputs 1680-1920: 6.8 and 8.4 against 3.0 and 3.5. Less DLSS Quality's 0.93 ms evaluate, the upscale nets
  about 3.8 ms median and 13 ms p90 where Extruded Bubble is heaviest, 2.9 and 4.0 elsewhere. An upper bound: post
  passes that run after the upscale at full size, the motion-vector pass and jitter take some back. Agents' tests shared
  the GPU. The other modes, the same measurement on 40 s takes of the operator's recording (frozen sections,
  `20261219_whole_scene_<mode>`), median at 4K against Quality's input: Neon Lake 1.30 against 0.78 ms, Bubble 0.40
  against 0.19, Sphere 0.16 against 0.09, Extruded Spectrum 0.09 against 0.05 (Waveform's whole frame is below one
  evaluate, above): each saves less than DLSS Quality's 0.93 ms, so the whole-scene upscale is Extruded Bubble's alone
  until a mode saves more than the evaluate: a pixel-bound frame over about 1.67 ms at 4K (0.93 / (1 -
4/9), the break-even of Stage 2 below), judged by the measured saving, not that estimate. The integration is kept for
the modes and primitive
  presets to come, each placed by that threshold (operator, 19 Dec; Concrete Rain was the next).
  Waveform's most used preset (4, Violet Ice, a frozen copy of its values on the frozen section,
`20261219_takes/waveform_ribbon`) measured on its own 40 s take: 0.88 ms median, 0.89 p90 at 4K against 0.59 and
0.60 at Quality's input, a 0.29 ms saving: Waveform is ruled out. It has no pixel accumulation of its own (its
"history" is the ribbon's audio axis); its frame is simply cheap.
- **The prototype's order:** (1) a Kelp take with Extruded Bubble's Auto Rotate on from the first second at a fast
  speed (operator: camera motion exposes ghosting and fuzz), checked to turn across its inputs (Auto Rotate is armed
  at a preset activation, `logical_edges.py`); (2) the core's render-scale scene target, Halton jitter in the
  projection, depth, camera motion vectors by reprojecting depth with the previous view-projection, DLSS Quality's
  evaluate before the post passes, behind a harness stage control, off reproducing today exactly; (3) the kelp's,
  bubbles' and particles' own motion, or DLSS's bias-current-colour mask where they move apart from the camera; (4)
  proof on that take: 3x frame-by-frame sheets over orbit and beat-flash windows, loss sheets against native, cost.

### Break-even with the light model

(27 Dec.) The 1.67 ms above is the transformer's, at .93 ms a step. The light model DLSS draws with now ([DLSS's
models](#dlsss-models)) takes .42 ms alone and .44 to .51 in whole frames, so a layer pays from about .76 ms of scaled
work. The motion pass and the lift add about .15 to .2 ms, so a mode wants to save .6 to .7 ms before it gains.

What drawing at two thirds would save in the other modes at 4K, before that cost (from the takes of 19 and 21 Dec):

| Mode | Saved |
| --- | --- |
| Waveform with cloth and a cast shadow | .67 ms |
| Neon Lake | .52 ms |
| Waveform, preset 4 | .29 ms |
| Bubble | .21 ms |
| Sphere | .07 ms |
| Extruded Spectrum | .04 ms |

So Neon Lake and Waveform's heaviest look came out about even and the others lost, and none got an upscaler.

**They have grown since** (27 Dec, the card held at its clocks, `scene_load/20261227_all_presets_awake/more.jsonl`). Two
thirds would now save, before the .6 to .7 ms: Rain Slick 1.69 ms of 4.19, Spire Garden 1.36 of 2.85, Crescent Gap 1.26
of 2.84, Bead Me Up .90 of 2.71, Night Drive .80 of 3.36. So at best Rain Slick goes from 38 to about 29 % of the card
and Neon Lake's heaviest from 26 to about 20; Waveform's others gain next to nothing.

- [ ] DLSS and FSR for Neon Lake and Rain Slick: after Waveform's exact cuts, which may take that gain away. Each needs
  true motion of all it draws (ribbons, stones, rain, reflections), as the ice did, and is judged in motion first.

Timing them against each other: draw the forms in turn in short rounds of one process, take each round's own difference
from Native and the middle of those. Another load on the machine then falls on all of them alike. Drop a single round
that stands out and say how many were dropped, never the run.

## A mode taking the whole-scene upscale

DLSS is not Extruded Bubble's alone (operator, 19 Dec: more modes are coming; Concrete Rain took it). The
core's upscale step is a mode program's, any mode's (`UpscaleStep`, ABI 70 on); what a mode does to take it is what
Extruded Bubble's P1-P2.3 found:

1. **Split the frame.** Only what moves with the camera goes through DLSS: the opaque scene drawn into a scaled target
   (`ModeTarget(..., scale=SCALE)`). What moves on its own (particles, glass, anything blended or with its own motion)
   draws after the step on the card target at its full size, as it draws without the upscale: DLSS's current models
   ignore the bias mask (P2.3), so through DLSS it loses its grain and ghosts.
2. **The card's depth.** If the parts after the step test depth, the step's full-screen lift writes the card's depth
   from the scaled scene's nearest texel at the pixel's jittered place (`u_upscale_jitter`, every pass of an upscaled
   program).
3. **Jitter.** List every scaled program's projection and lens-shift floats in the step's `jitter` (the members' signs
   by the rule in `jitter_members`); passes on the card get none.
4. **Motion.** A full-screen pass reprojects the scene's depth with the pose's `prev_` members (render pixels, x right,
   y down), as `eb_motion`. Never list a `prev_` member in the step's `jitter`. What bends or moves by itself in the
   scaled scene draws its own motion over that, by running its own vertex text with this frame's values and the last
   one's (`extruded_bubble_motion`), or its edges come out as teeth. What changes shape where it is (water, rays) has
   no motion to give: it is said to come from outside the frame, except within three pixels of anything solid.
5. **Values.** A program on the card takes the card's pixel values, one drawn scaled the scaled scene's
   (`extruded_bubble_values`' `card_*`); a pass of a scaled program that draws on the card is given its own by
   `member@pass`.
6. **Proof and placement.** A fresh take with the feature on (a take's settings are computed at capture), PSNR and 3x/6x
   crops against native, the cost on an idle GPU; the feature stays per mode (`scene3d_<mode>_upscale`) and is offered
   only where it nets a gain at native-like quality.
7. **Quality.** DLSS Quality unless the mode measures Balanced worth it (the step's `quality`, ABI 75; the scaled target
   at 4/7, scales being n/d with d at most 8, and the lift's pack compiled at that scale: its `content_rule` bakes the
   scale in). Balanced pays only where the scaled scene's own work is heavy: DLSS's evaluate and everything after the
   step are the card's size either way.

## Steps

1. Defocus at reduced resolution (Extruded Bubble), the cheap lever first: native change, one GitHub build, offscreen
   `native_stream_cost.py --scale 4k` before and after, 3x sheets.
   - Measured 19 Dec (4K, `native_stream_cost.py`, units by pass): the `near_defocus` step 7.4-9.2 ms of an 11.6-17.9 ms
     frame (`.artifacts/evidence/visualizers/extruded_bubble/rim_sliver/20261219_cost*`); the `near` shells drawn into
     its layer 0.07-1.5 ms apart from it. The step (`native/core/src/post_stages.cpp`, `DefocusStep` in
     `rendering/native/mode.py`) makes the layer's mips, the clip at the read level, a full-resolution gather of 64 taps
     and the highlight sprites. An exact gather early-out was rejected before (77 pixels differed,
     Scene3D_Resources.md). Plan: the gather into a half-resolution target, then one full-resolution composite
     (bilinear, premultiplied) onto the scene; the sprites stay full resolution. Lossy, so 3x sheets of near giants and
     rims at 4K go to the operator. First split the step's time: the gather against the sprites (one instanced quad per
     texel of the read level, `PostStages::recordDefocusOnto`), on OpenGL through `time_defocus_draws`
     (`stage_gather_gpu_ns`, `stage_sprites_gpu_ns`) or on Vulkan by an A/B with `drawSprites` off (`mode_content.cpp`'s
     call passes `defocusRadius(index) >= 0.5f`); cut the larger. One build carries both as opt-in `stage_control`s
     (skip the defocus sprites; the gather at half resolution into its own target, then one full-resolution composite),
     so `native_stream_cost.py` measures baseline, no sprites and half gather from one module, and the half gather's
     frames give the 3x sheets; the control becomes the mode's choice only once accepted.
   - **Exact before lossy (decided 19 Dec):** the gather runs 96 taps (64 wide from the read level, 32 fine from level
     0, `native/core/shaders/defocus_gather.frag`) at every 4K pixel, also where the near layer is empty. A tile mask by
     **max** reduction (any non-zero channel of the layer, never an average, so no fp16 flush: the cause of the rejected
     early-out's 77 pixels), dilated by the radius plus the read level's bilinear footprint (2^(level+1) px), lets the
     gather return zero exactly where nothing reaches: P unchanged, no look sign-off. Build order: the split control and
     the tile skip in one build; the half-resolution gather only if the covered tiles still cost too much.
   - **Split measured 19 Dec (build 87d0b263, `native_stream_cost.py --stage-control skip_defocus_sprites`, Vulkan 4K,
     `lit_glass_sparse/20261218_kelp_deliveries`; `.artifacts/evidence/performance/defocus/20261219_split`):**
     `near_defocus` 6.21 ms with the highlight sprites, 1.29 ms without; the whole record 8.77 -> 3.90 ms. The sprites
     are about 4.9 ms, the gather about 1.3: **the lever is the sprites**, and the gather's tile skip is dropped (at
     most 1.3 ms). The sprite vertex shader already parks a sprite that adds nothing off-screen, so the cost is either
     the bright sprites' blended discs (radius up to the circle plus 1 px, overdraw at 4K) or the vertex work: four
     vertices with three texture reads for every texel of the read level. Next: one build that splits those two (a
     control drawing the sprites with one vertex each, i.e. no fill), then the matching cut: an exact compaction (a
     compute pass lists the bright texels, an indirect draw) if vertices dominate; the sprites drawn into a
     half-resolution target and composited (lossy, 3x sheets) if fill dominates.
   - **Vertices dominate (19 Dec, build 2293314a, `--stage-control defocus_sprites_no_fill`: the sprites under a 1x1
     scissor):** `near_defocus` 5.16 ms with no fill against 6.21 with it and 1.29 without sprites: the vertex work is
     about 3.9 ms, the blended fill about 1.05. Every texel of the read level runs four vertices, each repeating the
     same three texture reads and the highlight test, also for the dark texels that end parked. **Next, exact (P
     unchanged):** cull per texel once, not per vertex: a compute pass (or a fragment pass into a small R32UI/RGBA16F
     target at the read level's size) evaluates each texel's light, circle and highlight test once and compacts the
     bright ones into a storage buffer with an atomic count; the sprites then draw only those, by an indirect draw if
     the core's QRhi offers one, else by the core's raw Vulkan path, else (no indirect) the vertex shader reads the
     per-texel record with one fetch (4x less fetch work). Checked: the core has both (`native/core/src/mesh_buffers.h`:
     a Dynamic IndirectBuffer of 16-byte commands, `drawIndirectAvailable(rhi)`, ABI 41's `hide_draw_indirect` harness
     control for the no-indirect path; `compute_passes.cpp` for compute). So: a compute cull at the read level's size
     writes the bright texels' records and the command `{4, count, 0, 0}`; the sprites draw indirect, the vertex shader
     reading its record by `gl_InstanceIndex`; where the device has no DrawIndirect (or the control hides it) today's
     instanced draw stays. Proof: P pixel-identical on the Extruded Bubble deliveries (both paths), `near_defocus`
     before/after at 4K.
   - **Implementation (lead, 19 Dec):** `Defocus` gains a storage list of 16-byte records (the texel index, the light
     and circle packed with `packHalf2x16`: exact only if the vertex shader's float values survive, so store them as
     32-bit floats if halves change a pixel; then 32 bytes) at a capacity of a quarter of the read level's texels, a
     counter and two indirect commands. Two dispatches between the clip and the onto pass (`mode_content.cpp`, before
     `beginPass` of the onto target): `defocus_cull.comp` (one thread a texel: today's vertex test once, an atomic
     append) and `defocus_cull_finish.comp` (one thread: `{4, count, 0, 0}` for the list draw if count fits, else
     `{4, 0, 0, 0}` and the full instanced command `{4, texels, 0, 0}` for today's shader, so an overflow draws exactly
     today's sprites). The list draw's vertex shader `defocus_sprites_list.vert` reads its record by `gl_InstanceIndex`;
     the fragment shader is unchanged. Gated on `QRhi::Compute` and `drawIndirectAvailable(rhi)`; else today's path.
     **As built (e2c92e9db, build 31f35604):** not a list but one indirect command a 256-texel segment
     (`native/core/shaders/defocus_cull.comp`), from the segment's first candidate to its last, so the sprites keep
     today's vertex shader, instances and order (additive blending into half floats is order-sensitive; an appended list
     would make pixels nondeterministic); multi-draw indirect with first instance, Vulkan only; `defocus_sprites_uncull`
     restores the instanced draw. **First A/B (`lit_glass_sparse` deliveries, 4K):** `near_defocus` 5.16 -> 1.15 ms,
     whole 7.46 -> 3.35 ms; 300 frames hash-identical, but the negative control (sprites skipped) also matched every
     frame: that take draws no highlight sprite, so the identity proof was rerun on the `near_gate` take. **Accepted 19
     Dec (`near_gate` deliveries, 4K, the whole take, `.artifacts/evidence/performance/defocus/20261219_cull_near`):**
     3495 frames hash-identical culled against uncull; the negative control (sprites skipped) differs in 497 frames, so
     the take draws sprites and the cull reproduces them exactly; `near_defocus` 5.32 -> 1.16 ms, whole 12.59 -> 8.86
     ms. P and L unchanged by construction; OpenGL keeps the instanced draw. The gather (~1.2 ms) is what remains of the
     step.
2. **Measure before placing (19 Dec).** An upscaler pays where a layer's pixel-bound cost times (1 - scale^2) exceeds
   the upscaler's own cost at the output size. After the sprite cull, Extruded Bubble's opaque `backdrop` pass (water,
   light, Kelp: a fullscreen procedural pass) is 0.74 ms (sparse take) to 2.73 ms (near_gate take) at 4K, shafts and
   shells about 0.6 each: half scale saves 0.55-2.05 ms, against a DLSS evaluate at 4K output that may cost about 1 ms
   on this GPU (unmeasured). Stage 1 therefore integrates the SDKs and measures the evaluate itself: `upscaler_facts()`
   (NGX initialised on the core's own Vulkan device: DLSS Super Resolution available, driver needs; FFX's Vulkan
   upscaler versions) and a GPU-timed evaluate at 4K output from synthetic inputs per quality mode (DLAA, Quality,
   Balanced, Performance; FSR's Native AA, Quality, Performance). Placement follows the numbers per mode (Extruded
   Bubble's backdrop, Waveform's ribbons, Neon Lake's ray-marched surface), recorded here, before any motion-vector
   work.
   - Files (19 Dec): fetched at build by `tools/native_sdk_fetch.py` (`fetch_upscalers`, sha256-pinned raw files at the
     tags; never committed) into the SDK cache's `upscalers` folder. DLSS sits behind the NGX bridge
     (`native/core/ngx_bridge`, `srpss_ngx.dll`): NGX's Windows libraries use the C++ standard library and the core
     imports nothing from msvcp140 (the process's copy is shiboken6's, older than the compiler; the import check refused
     the first build), so the bridge links the static-runtime `lib/Windows_x86_64/x64/nvsdk_ngx_s.lib` with `/MT` and
     exposes C functions only; the core loads it at runtime from its own folder (`native/core/src/upscalers.cpp`). It
     ships `lib/Windows_x86_64/rel/nvngx_dlss.dll`; Linux links `lib/Linux_x86_64/libnvsdk_ngx.a` into the bridge
     (`libsrpss_ngx.so`) and ships `libnvidia-ngx-dlss.so.*`. FSR SDK 2.4's Vulkan upscaler ships as AMD-signed binaries
     (`Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll`, `amd_fidelityfx_upscaler_vk.dll`; API headers
     `Kits/FidelityFX/api/include` and `upscalers/include`), loaded at runtime on Windows; Linux builds the same FFX API
     and FSR 3.1 from the SDK's source into `libamd_fidelityfx_loader_vk.so` (its shader permutations made by
     `tools/ffx_shader_permutations.py` with DXC; Linux_Plan). The runtimes and both licences are staged beside the
     module (`upscaler_runtime`, `licences/`). NGX's Vulkan instance and device extensions
     (`NVSDK_NGX_VULKAN_GetFeatureInstanceExtensionRequirements`, `...DeviceExtensionRequirements`) are enabled where
     offered at the core's instance and device creation (`native/core/src/vulkan_context.cpp`). Where the driver lacks
     one of the device's, DLSS is unavailable and says which (ABI 95): NGX judges the card alone, answers yes and then
     refuses every feature, as Debian under WSL2 showed on 26 Dec. The device's are asked **once a graphics card** (22
     Dec): NGX loads itself to answer (0.57 to 0.74 s on the RTX 4090, and 0.38 to 0.48 s again after its requirements
     were asked), so a thread of its own asks from the instance's creation and every device takes the kept answer; a
     window wanted sooner waits for the rest. Only an NVIDIA card is asked. `upscale_state()`'s
     `device_extension_questions` counts the answers.
   - **Stage 1 result (19 Dec, build of `kelp-habitat` with the bridge; `tools/upscaler_facts.py`,
     `.artifacts/evidence/performance/upscalers/20261219_facts`):** on the RTX 4090 NGX initialises on the core's own
     device (init, capability and feature-init results 0x1) and DLSS Super Resolution is available (driver minimum
     470.0, no update needed). FFX's Vulkan upscaler offers FSR 3.1.6 and 2.3.4 on this GPU: FSR 4's ML upscaler runs on
     AMD RDNA 4 only, so 3.1.6 is the current FSR this machine can run. The device enables NGX's extensions
     (`VK_NVX_binary_import`, `VK_NVX_image_view_handle`, `VK_KHR_buffer_device_address`, `VK_KHR_push_descriptor`).
     
   - **Stage 2 result (19 Dec, `tools/upscaler_facts.py --benchmark`,
     `.artifacts/evidence/performance/upscalers/20261219_bench_4k`):** each upscaler's own GPU time at 3840x2160 output
     on the RTX 4090, synthetic inputs (colour RGBA16F, depth R32F, motion RG16F at the method's render size), median of
     80 evaluations after 16 warm-up, one at a time on the device's job queue (`upscaler_benchmark`):

     | Method | DLAA / Native AA | Quality | Balanced | Performance | Ultra Performance |
     | --- | --- | --- | --- | --- | --- |
     | DLSS 310.9.16 (default presets K, M, L) | 0.95 ms | 0.93 | 0.93 | 1.24 | 1.03 |
     | FSR 3.1.6 | 0.70 ms | 0.51 | 0.48 | 0.44 | 0.39 |

     Render sizes: DLSS Quality 2560x1440, Balanced 2227x1253, Performance 1920x1080, Ultra Performance 1280x720; FSR
     Balanced 2258x1270, the others as DLSS. Feature creation: DLSS 26-76 ms, FSR 13 ms (912 ms the first context, the
     runtime's load), once per size the card settles at (ABI 89; before, at every step of a resize). Break-even: a layer
     pays where its 4K cost times (1 - scale^2) exceeds the evaluate, so DLSS Quality needs a layer over 1.67 ms at 4K
     and Performance over 1.65 ms; FSR Quality over 0.92 ms and Performance over 0.59 ms.
2. Confirm the versions, licences, files and Linux libraries above; acquire the SDKs.
3. Core (Extruded Bubble's whole scene first, DLSS Quality only): a render-scale target and an upscale step in the mode
   program (input colour, depth, motion vectors, jitter, reactive mask, exposure), DLSS and FSR as two backends behind
   one step; device extensions at the core's device creation; the method off reproduces today exactly (L and P
   unchanged).
   **The build plan (lead, 19 Dec), read from the code:** Extruded Bubble's frame is the scene target (`SCENE`:
   colour and emission RGBA16F, a D32F depth texture written only by the Kelp Habitat, the tier's MSAA samples), the
   backdrop, specks, the `background` capture, the glass (`GLASS`, order-independent, resolved), the near layer and
   its defocus, then `scene_bloom` on the emission and `scene_show` compositing `SCENE.colour` onto the card
   (`rendering/native/extruded_bubble_program.py`). The camera reaches the passes as settings (`uProjection`,
   `uLensShift`, `uFrameSize`, `uPixel`, `uTargetSize`: the lens, `extruded_bubble_values.settings_values`) and the
   pose as record fields (`_pose_values`). So:
   - **The switch:** a presentation value `scene3d_upscale` ("dlss_quality"), carried only while on as `scene3d_vrs`
     is (`config_applier.py`; `variant_of` appends it), so the off variant's program, settings and records are
     today's to the byte (L and P unchanged by construction). Until the settings row exists only a harness sets it
     (the identity tool's run settings); a device without DLSS refuses the variant.
   - **Python, the on variant:** `SCENE`, `GLASS` and `NEAR` at a render scale of 2/3 of the card (one sample: DLSS
     antialiases); the settings values computed at that size (`card_geometry` at the render size); a `MOTION` target
     (RG16F, render size) drawn by a fullscreen motion pass from `SCENE`'s depth, the current pose and the previous
     drawn frame's (depth 1, the backdrop, reprojects as a direction: rotation only); an `UPSCALED` target (RGBA16F,
     the card's size) that `scene_show` reads; bloom keeps the render-size emission (the glow is soft).
   - **Core:** a target's `scale` (declared only when not 1: the same JSON as today otherwise); an `upscale` step
     (colour, depth, motion, out, method, the members to jitter) that records NGX's Vulkan evaluate inside the frame
     (`beginExternal`, the images' native layouts handed back with `setNativeLayout`), the feature made at a size
     change (26-76 ms, a mode switch's moment, never a frame's), reset on a cut; Halton (2, 3) jitter, a phase a
     drawn frame, added to the step's listed projection and lens-shift members of the scene passes (never the probe's
     faces), passed to NGX in render pixels; a member `prev_<name>` filled with `<name>`'s value in the previous
     drawn frame (a repeated record moves nothing). HDR colour with auto-exposure; motion vectors at render size.
   - **Proof:** the auto-orbit Kelp take (`--preset-at 1.4`, Auto Rotate at 28), deliveries of the on variant, 3x
     frame-by-frame sheets of orbit and beat-flash windows against the off variant, `native_stream_cost` both; then
     (step 4) the bubbles', specks' and kelp's own motion or DLSS's bias-current-colour mask where the sheets ghost.
   - **P1 as built (19 Dec, ABI 69; the scaled scene with a bilinear lift, DLSS next):** the core's target `"scale"`
     ([n, d], one a program; a transparency target takes its owner's) draws a surface-sized target under
     `scaledSceneCard` (`native/core/src/mode_program.cpp`: round(item * n / d) a side, half up, the allocation that
     exact size since ABI 85 (below), the window map taking the scaled content exactly onto the scene's), its passes
     packed with that card and drawn with its own triangle; the targets' sync sizes it from the scaled scene. Python:
     the quality feature `upscale` (`core/settings/scene3d_quality_features.py`, Auto Off, `shown=False` until accepted:
     no row on the pages), admitted by Extruded Bubble and carried as `scene3d_upscale` only while on;
     `rendering/native/extruded_bubble_upscale.py` (the scale, the lift's packs and settings); the on variant scales
     `scene` and `near`, one sample, then `scene_lift` (bilinear, colour and emission) into `upscaled`, which the bloom
     and the composite read; `card_geometry(..., scaled=True)` gives the settings, the record and the shafts the scaled
     pixels and keeps the card's aspect (`card_size`). The off variant's program is byte-identical to before (four
     variants hashed against HEAD). Harness: `native_record_identity.py --scene3d extruded_bubble_render_method=DLSS`
     (plain `--deliveries` runs only; the rig resolves a given 3D section's features as the product does and none
     without one, as the stores were taken). Tests: `tests/test_eb_whole_scene_upscale.py`. Corrected the same day by
     the lead's 3x sheet: the lift's sizes are the core's (the card's `u_scene_item`, the scaled scene's by the core's
     rule in the shader), never a setting (a take redrawn at 4K kept the delivered card's and lifted only its corner),
     and its sample is clamped to the content's texel centres (a bilinear tap into the bucket's empty slack darkened the
     card's top row and right column by about 20 levels).
   - [x] **Paired takes for the judgement (Workhorse, 19 Dec).** Plain `--deliveries` takes do not repeat the orbit's
     phase run to run, and a take redrawn at `--scale 4k` keeps the delivered card's settings (Extruded Bubble's lens
     sizes are settings), so neither pairs native against the upscale at 4K. Box: find why the pose differs between
     plain runs; let the expanded capture (`--delivery-only --presentation expanded`, 3840 x 2160) take
     `--settings-file`, `--scene3d` and `--preset-at` with the preset event at a fixed input; prove on and off 40 s
     takes have the same camera turn at every input (decoded records), with a negative control. Then the lead judges
     3x sheets and `native_stream_cost` at `--scale card` on those takes (P1 against native; P2's ghosting).
     Result (19 Dec): plain `--deliveries` runs did NOT differ here (8 s, 40 s, parallel pairs, on against off: every
     camera field bit-equal at every drawn input), so no plain-run defect was found; Auto Rotate is armed at the
     logical clock the rig pins (`authored_now` = the input's time) and the preset commit runs on that clock too.
     What was missing was the 4K route: `--delivery-only` took no `--preset-at`, `--scene3d` or (in effect) the
     upscale (the acceptance presentation returned before the 3D section's features), and its Vulkan default never
     started the core (the window refused). Now `--delivery-only --presentation expanded` takes `--settings-file`,
     `--scene3d` and `--preset-at` (the event at the first input at or after that time of the clip's own input times;
     none in a store or response run), starts the backend as a plain run does, and the section's features reach the
     activation. Takes: `.artifacts/evidence/performance/upscalers/20261219_takes/extruded_bubble_orbit_4k_native/` and
     `..._4k_upscale/` (anything_mixed2, 40 s, 3840 x 2160, `--preset-at 1.4`, the kelp fixture): the camera eye and
     view matrices are bit-equal at all 3635 drawn inputs, the turn sweeps the full circle (3486 distinct poses);
     the control at `--preset-at 2.6` differs at 3483 of 3633 (first at input 152). `pose_proof.json` beside them.
   - **P2.1 and P2.2 as built (19 Dec, ABI 71).** The core's upscale step evaluates DLSS Quality in the frame
     (`scene_upscale.cpp`): NGX held per device, the feature made with output subrects (NGX refuses a non-zero output
     base without them), a depth image described by its depth aspect, NGX's own messages (verbose, in memory) in a
     refusal. The motion pass reads the shells' pose by its record names and projection by its setting's, each with its
     `prev_` copy, and the frame's NDC jitter from the core member `u_upscale_jitter`. Measured on the paired 4K Kelp
     auto-orbit takes (inputs 1800-1811 against native, PSNR): the jitter sign (+1, +1) is right (35.24 dB; flipping an
     axis costs about 1 dB, both about 2); NGX reads the motion (the variants differ from each other by about 1.2
     levels) but correct camera motion is no closer to native than zero or a constant 40 px (35.19-35.28 dB; explained
     22 Dec: last frame's projection was jittered and DLSS read its inputs rows off, both fixed, below). DLSS Quality is
     visibly softer than native at 4K: the dust grain, small bubbles' rims and the kelp's bark fade. The detail lives in
     particles and glass that move on their own and write no depth, so the camera's motion cannot carry them (zero
     motion even keeps more dust).
      - [x] **P2.3 (lead): particles and glass** (accepted by the operator, 19 Dec). The cost decided it is worth
            building (19 Dec, low load, the paired 4K
     Kelp orbit takes from input 1200, 240 frames, `native_stream_cost`, Vulkan, evidence
     `performance/upscalers/20261219_cost`): the whole frame 6.78 ms median and 9.09 p90 native against 4.14 and 5.02
     with DLSS, its evaluate 1.07 ms included (the kelp leaves 2.00 to 0.61 ms, the shells 0.84 to 0.42). DLSS's
     current-colour bias mask was built (ABI 72: the glass's coverage) and measured bit-identical to no mask: the SDK
     guide (310.9.16, 3.15) says it "has not been introduced for use with latest models", only Preset F reads it, and
     the guide's other masks (is-particle and the rest, 9.4) are research inputs. The 3x crops showed what DLSS costs
     (4K Kelp orbit, input 1811): the faint specks mostly gone, small bubble rims faded, a large bubble's rim doubled
     (it moves on its own; the motion knows the camera), the kelp itself held. So ABI 73 removes the mask and the
     upscale variant draws only the opaque scene (the kelp, the backdrop, the terrain) through DLSS; the specks, the
     refraction's copy, the glass and the near layer then draw on the card (`upscaled`) at its size, exactly as they
     draw on the scene without the upscale, unjittered and never accumulated. The lift writes the card's depth from the
     scene's nearest texel at the pixel's drawn place (its unjittered place plus the frame's jitter, the core's
     `u_upscale_jitter`, which ABI 73 gives every pass of an upscaled program), so the glass and specks test against the
     kelp with a still edge; DLSS antialiases the kelp, so `kelp_edges` is not drawn. **Result (19 Dec, ABI 73; a fresh
     take of the same orbit to input 1813, since a take's settings are computed at capture):** PSNR against native 38.16
     dB whole and 37.04 at edges (the previous DLSS 35.24 and 32.43). At 3x and 6x the bubbles, their rims and the
     specks are native's own (the doubled rim is gone), and the nearest kelp keeps native's own aliased edge (it draws
     with the glass). What draws on the card takes the card's pixels (`extruded_bubble_values`: `card_pixel`,
     `card_optical`, `card_allocation`, `uSunScreen`, the nearest kelp's frame and lens scoped `@kelp_near`), the opaque
     scene the scaled scene's. Cost (the GPU idle, input 1200, 240 frames, Vulkan,
     `performance/upscalers/20261219_cost/p23_*`): native 6.81 ms median and 9.20 p90, DLSS 5.38 and 7.63. The shells
     are back to 0.78 ms at the card's size, and the rest of the rise is the 4K glass and near targets' clears outside
     the units, which native pays too. The NGX log level is back to errors and
     warnings (`NVSDK_NGX_LOGGING_LEVEL_ON`; verbose formatted every evaluate).
      - [x] **P3 (lead): availability, no stall, the Render Method row** (built, its proof below met; accepted by the
            operator, 19 Dec). Measured 19 Dec (this RTX 4090, the chunked
     suite loading the CPU): the core's `upscaler_facts` takes 3.5-5.7 s a call (it initialises and shuts down NGX and
     FFX every time), and the first upscaled frame stalls the render thread about 2 s (a 6-input replay 1.8-2.3 s longer
     with the upscale on, three pairs: NGX's initialisation and the DLSS feature's creation in `SceneUpscale::record`).
     A mode switch may take a moment but never raises frame latency (operator), so neither may stay on a frame or GUI
     path. The design:
     1. *Availability, cheap and once.* The bridge's `GetFeatureRequirements` alone (no initialisation) answers whether
        this GPU and driver support DLSS; asked once per device and kept with the device's facts, it becomes the
        graphics ability `dlss` (`core.settings.graphics_abilities`, learned as `mesh_shaders` is). The upscale variant
        is chosen only where the run has it; elsewhere the native program draws, whatever is stored.
     2. *Initialisation off the frame* (built, ABI 74-75). NGX initialises on its own thread, every NGX call under one
        process lock the render thread only tries; each frame chooses DLSS or the lift before its jitter is packed (a
        lifted frame is unjittered, DLSS's history restarts at its first frame). NGX starts on every device the core
        made together: at the first request, at `upscale_prepare()`, or at a device's creation while NGX is in use or
        wanted, so one display's initialisation never takes the lock while another draws DLSS (one device a display).
        Measured on the 4K Kelp orbit take (ABI 74; replay frames include a 4K readback): the first upscaled frame 132
        ms against 2,297 ms waiting for NGX; 23 frames lifted, then DLSS; frames 30-79 a median 37.8 ms, as lift-only
        (37.8) and the waiting run (34.3): nothing carries past the switch. The lifted frames sit exactly where DLSS's
        do, only the opaque scene's edges aliased (evidence `performance/upscalers/20261219_p3`: the 3x sheet and each
        run's frame times). The switch frame is 90.7 ms against about 34 (the feature's creation, once a device and
        size); with `upscale_prepare()` at start it falls on the mode switch's own first frame instead. The take tools
        set `upscale_wait_ready`, so their frames stay DLSS's from the first. Python calls it
        (`bootstrap.prepare_upscalers`, once a process) at the first activation with any mode's Render Method on DLSS,
        or the first after an edit turns it on (`display_manager._prepare_upscalers`). A start that fails after the
        probe said yes would leave the mode at the lift for good, so `bootstrap.report_upscalers` (each activation, the
        finished reveal, the displays' end) logs how each start settled and takes a failed method out of the run's
        abilities. Live, 21 Dec, Kelp Cathedral Soft Focus display-wide at 4K with DLSS: 3,405 frames DLSS's, 52 lifted;
        beside Native 3.84 against 4.1 ms of `gpu_frame`, 37 % at 2528 MHz and 175 W against 38 % at 2775 and 208 W. *A
        resize* (ABI 89, 24 Dec, measured in
        [R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md)): a card whose size
        changes is lifted until it has kept its size for 250 ms, then one feature is made; the method takes over in a
        fade of 12 records, after its own start too. A size the method refuses is lifted and asked for once;
        `report_upscalers` logs it. A paused card records by itself until its picture is whole. *Beside a device's
        making* (ABI 94, 26 Dec). NVIDIA's driver can stand still for good where NGX starts on one device while another
        is made: each side holds the lock the other wants, one in the driver's Vulkan part, one in its CUDA part (seen
        once, in a test run; stacks in
        `.artifacts/evidence/native_core/driver_hang/20261226_ngx_beside_device_creation`). So a device's making and end
        never run beside NGX's start, questions, features and end (`UpscaleDriverScope`, `upscalers.h`). It is a lock of
        its own, taken before NGX's: under NGX's lock a picture DLSS draws on another display would jump to the lifted
        one at each making. The driver itself lets no frame through while it makes a device (about 130 ms) or ends one
        (75), with Native as with DLSS; the live runs of 26 Dec made none after their start, but a display plugged in
        costs the others that. And no window waits for NGX's first two seconds: neither a start nor the probe begins
        before the GUI thread is back in its event loop, by when every window of a start has its device
        (`DisplayManager.initialize_displays` makes them in one turn). A display plugged in while NGX starts waits for
        that start. *Proved* on the built core, 26 Dec, by `native/core/python/device_start_check.py`: 52 devices made
        and ended around NGX's starts, 24 of them beside one, and nothing stood still; a start's second window has its
        device 131 ms after the first, as before (139); a window made one turn later has it after 677 instead of 194 ms;
        beside 16 makings no frame was lifted, where the core before lifted 477 of 918.
     3. *The row* (built, ABI 77, accepted). The 3D Quality card's per-mode Render Method (Native, DLSS; FSR when built:
        a third choice) replaces the hidden toggle (`render_method`, a `method` feature stored explicitly, `Native` by
        default; the run carries `scene3d_render_method`). Availability is the graphics ability `dlss`: NGX's
        requirements on the device's GPU, asked on the core's probe thread from the device's start (the first answer
        takes about 1.6 s, NGX loading itself; on the GUI thread it would have delayed every start), `pending` until it
        answers, and not NVIDIA unavailable at once (ABI 91: asked of the graphics card, `upscale_availability`, so a
        display that closes takes no answer with it); where the run lacks it the DLSS choice shows disabled with the
        reason and draws Native (sheets, 3x over the operator's wallpapers in a light and a low-contrast theme:
        `settings/scene3d_quality/20261219_render_method_dlss` and `_no_dlss`, by
        `tools/scene3d_quality_sheet.py --run-abilities`). Prepared at launch: on ABI 77 the probe loaded NGX ahead of
        the initialisation under the same lock (Ready 3.4 s from the device's start), so a switch 3 s in on the 4K Kelp
        orbit take lifted its first frame, against 24 unprepared; ABI 78 has the probe answer after the initialisation:
        Ready 2.15 s after the device's host was made, the probe answering with it, and the same switch drew DLSS on all
        79 frames, none lifted. Frame times from these takes are not comparable with the earlier ones (a loaded machine:
        the unprepared control's median 92.6 ms against 37.8). Evidence `20261219_p3/times_prepared78.json`. First
        planned: and only with DLSS on its quality below it on the same card: Quality, and Balanced only if it earns its
        place, measured first on the same 4K Kelp orbit takes against Quality and native (PSNR, 3x crops, cost;
        operator, 19 Dec: "neatly structured with the toggle, not the mess we've come from"). No `Auto` on the Render
        Method row (Scene3D_Quality_Architecture 8.2, superseded for the other rows): a mode offers it where its program
        has the variant, DLSS greyed with the ability's reason where the run lacks it. Balanced measured not worth it on
        Extruded Bubble (19 Dec, the 4K Kelp orbit takes, inputs 1780-1811; cost from input 1200, 240 frames, back to
        back): PSNR against native 39.45 dB whole and 36.49 at edges against Quality's 38.02 and 36.73, the same to the
        eye; the frame's median 5.37 ms against Quality's 5.35 and 5.39 (the kelp leaves 0.60 to 0.48 ms, the units 0.14
        ms in all: DLSS's evaluate, the shells and the post work are the card's size either way). So Extruded Bubble's
        row is Native / DLSS, DLSS at Quality, no quality choice; the step's `quality` stays for a mode whose scaled
        scene is heavy (the recipe's step 7). Evidence `performance/upscalers/20261219_cost/p3_*`, the take
        `20261219_takes/extruded_bubble_orbit_4k_balanced`.
     Proof: the stall gone (the first upscaled frames' times beside native's), the fallback's frames until ready, the
     ability on this machine and its refusal under a control that hides DLSS, the row on the 3x Settings sheets.
      - [x] **P4 (lead): FSR at Quality, Render Method's third choice** (accepted by the operator, 19 Dec). The operator
            (19 Dec): DLSS Quality only "and
     likely FSR Quality too"; FSR for the cards without DLSS, offered beside it here (never FSR alone on this machine:
     DLSS is far superior). FFX's Vulkan upscaler is FSR 3.1.6 on this GPU (FSR 4's ML upscaler runs on RDNA 4 only).
     1. *Availability.* The probe answers `fsr` beside `dlss` per physical device (the FFX loader beside the module and
        a Vulkan upscaler among its versions; on Linux the library built from source, Steps 2): the graphics ability
        `fsr`, read with the core's `upscale_availability(physical_device)` (ABI 91).
     2. *Initialisation off the frame.* FFX's first context costs about 0.9 s (P1: 912 ms, the runtime's load), later
        ones about 13 ms. A warm context is made and destroyed on an initialisation thread per device (FFX's upscaler
        backend is given no queue, so it never submits; Vulkan's creates are free-threaded), at `upscale_prepare` or the
        first request, as NGX's; until ready the card is lifted, as DLSS's.
     3. *The step.* `"upscale": "dlss" | "fsr"`, one `SceneUpscale` with two backends, the FFX context made on the
        render thread once a card has kept its size (deferred destroy as a feature's). FFX reads and writes from (0, 0)
        while the card sits at its allocation's bottom left (bucketed, so its base is usually nonzero): there FSR writes
        a scratch image, copied back. **ABI 85 (22 Dec): a scaled target is allocated at its exact size**, so both
        methods read every input from its image's first row, and an input of any other size is refused, its frame lifted
        instead (a refused frame drew no scene at all until 22 Dec). Before, FSR copied its three inputs, and DLSS was
        told their base (32 rows at 4K: 1440 in 1472) but drew wrongly from it: notched kelp stalks and a speckled leaf
        tip on Extruded Bubble's preset 9. Output 2176 (input base 21) was wrong too, 2112 (base 0) clean, FSR clean on
        the same images. Its flags as DLSS's inputs are (HDR linear colour, depth not inverted); its jitter sign
        measured as DLSS's was; the camera's near, far and vertical field of view read each frame from the projection
        the step names (`"camera": "<pass>.<member>"`: Extruded Bubble's `scene_motion.shells_u_projection`, GL-style,
        so near `P14 / (P10 - 1)`, far `P14 / (P10 + 1)`, the field `2 atan(1 / P5)`).
     4. *The row.* Native | DLSS | FSR; FSR disabled with the ability's reason where the run lacks it; NGX or FFX
        prepared at launch for the method a mode draws.
     Proof: the FSR frames' PSNR and 3x crops against native and DLSS on the 4K Kelp orbit takes, ghosting on the
     auto-orbit take frame by frame, cost (the units and the copies) beside DLSS's, the stall gone. As built (19 Dec,
     ABI 79, 5646c6577): as above, the holds one per (device, method) under each method's own call lock
     (`UpscaleCallScope`), the probe's answer `{"dlss": ..., "fsr": ...}`, `upscale_prepare(method)`; the camera also
     read from a Vulkan-corrected projection (near `P14 / P10`); `"ngx_jitter_sign"` renamed `"jitter_sign"`. FSR's
     jitter sign was measured as (1, -1) (inputs 1780-1810 against native: 39.73 dB, (1, 1) 39.33), with last frame's
     projection jittered at the time; with that fixed it is (1, 1), as DLSS's (22 Dec, below). Proof met (19 Dec), on
     fresh 40 s 4K takes of the auto-orbit Kelp fixture at `--preset-at 1.4`, one per method
     (`20261219_p4_takes/orbit_4k_{Native,DLSS,FSR}`, 3635 drawn inputs each, no failures), evidence in
     `.artifacts/evidence/performance/upscalers/20261219_p4/`: against native over inputs 1780-1810, FSR 39.73 dB whole
     and 31.84 dB on native's strongest edges (top 10 % gradient), DLSS 38.05 and 30.79 (`psnr.json`; FSR against DLSS
     42.06). The 3x crop (`native_dlss_fsr_input1810_3x.png`) and the frame-by-frame strip of inputs 1803-1810 at 2x
     (`strip_native_fsr_dlss_1803_1810_2x.png`, native, FSR, DLSS) show no ghosting or trails on the orbit; DLSS is the
     softer on kelp edges here. Cost at `--scale card` (3812 x 2132, `native_stream_cost`, back to back): FSR 5.14 ms
     whole median, units 3.80 (the copies included), DLSS 5.38 and 4.00 (`cost_card_{dlss,fsr}.json`). The stall: FFX
     ready 0.43 s after the host's device (DLSS 2.5 s); a switch to FSR 3 s in on the prepared path draws FSR on all 79
     frames, none lifted, first frame 169 ms then about 48 (DLSS 211 then about 60: `times_prepared_fsr79.json`, the
     first frame each run's pipelines). The row's text no longer ranks DLSS above FSR, the measurements not bearing it
     here.

## A scene drawn once and kept: Concrete Rain (22 Dec)

[~] The second taker of the whole-scene upscale (`concrete_rain_program.py`, `settings` in `concrete_rain_values.py`).
What it adds to the rules above:

- **A full-screen pass can be the scaled scene.** Its fragment writes `gl_FragDepth` for the lift, in a pack of its own
  (`small.frag`): the core refuses a depth write into a target without depth, so Native's pack writes none.
- **What a blended thing shows is handed on.** Rain bends the street behind it, which a pass after the step no longer
  has in the right place, so the scaled pass writes the bent street as a second image.
- **Glinting water keeps no history**, as Canopy Cut's does not, but its margin round edges is seven pixels. FSR takes
  the motion of what lies beside a pixel for its own, and three left dotted lines along joints.
- **Where there is no history, enlarge it yourself.** There an upscaler has one small picture and its own filter: FSR
  turns a glint of one bright pixel into a round bead, DLSS into a dim one. `open.frag` lays that part of the small
  picture over the result, cubic, in the values it will be seen in, never past the four pixels round it: .1 ms at 4K.
  Its mask must have no holes: small stones counted as edges left single pixels of the upscaler's between ours.
- **Give FSR numbers it can hold.** Glints above what half floats hold came back as pixels that are no number, black
  specks that a blend keeps. The small picture is capped at 60 and never below 0.
- **It pays from about 3 ms of scaled work at 4K**: the water falls from 2.96 to 1.37 ms, the step costs 1.08 (DLSS) or
  .66 (FSR): .3 ms less in all under DLSS and .7 under FSR. At 1440p it is nearly even.

## What the upscalers are told of motion (22 Dec)

[~] A candidate. FSR smeared Canopy Cut's water and drew teeth on its blades. Four causes, each every scene's, fixed
once for every scene and both methods:

- **Last frame's projection took this frame's jitter**: `jitter_members()` matched `prev_shells_u_projection`, so every
  motion vector moved with the jitter and no history settled. It now takes no `prev_` name.
- **FSR's jitter sign was fitted round that**: (1, -1) hid part of it. Right is (1, 1), DLSS's.
- **The kelp's own motion was told to neither**: a swaying leaf stood still for them. `kelp_move_leaf` and
  `kelp_move_stem` draw it over the camera's motion, for the valley and the shelf.
- **DLSS read its inputs rows off** wherever they did not start at the first row (every 4K display): the core's, ABI 85.

The open water keeps no history, which is what took the streaks away. Beside anything solid it does: without that, thin
stalks came out notched, though the PSNR rose. Judge an upscaler's edges by eye as well as by number.

PSNR against Native at 3840 x 2160, 40 frames of history, before and now (dB, whole frame / strongest tenth of edges).
Native is the same to the byte in every row; "turning" is the view turning 0.033 radians a second.

| scene | DLSS | DLSS edges | FSR | FSR edges |
|---|---|---|---|---|
| 1 | 52.42 to 56.48 | 50.39 to 56.16 | 52.38 to 56.93 | 49.26 to 57.35 |
| 2 | 36.28 to 37.67 | 27.13 to 28.70 | 35.57 to 37.22 | 26.35 to 28.18 |
| 3 | 44.06 to 47.10 | 35.93 to 37.84 | 37.89 to 46.42 | 28.82 to 37.07 |
| 4 | 46.04 to 46.80 | 37.48 to 38.35 | 45.56 to 46.79 | 36.80 to 38.19 |
| 5 | 36.96 to 38.07 | 28.49 to 30.29 | 36.10 to 37.83 | 27.54 to 29.88 |
| 6 | 44.67 to 49.35 | 43.15 to 47.16 | 40.67 to 49.27 | 38.14 to 46.64 |
| 7 | 46.03 to 46.69 | 37.49 to 38.75 | 44.06 to 46.90 | 35.18 to 38.74 |
| 8 | 26.84 to 37.62 | 21.00 to 28.82 | 26.82 to 38.60 | 20.99 to 30.05 |
| 9 | 36.52 to 38.15 | 27.23 to 28.96 | 35.62 to 37.64 | 26.31 to 28.43 |
| 10 | 47.27 to 53.72 | 39.15 to 48.51 | 45.07 to 54.32 | 36.35 to 49.26 |
| 11 | 34.58 to 36.59 | 27.88 to 29.61 | 31.71 to 35.09 | 25.88 to 28.31 |
| 1 turning | 44.69 to 56.43 | 46.24 to 55.93 | 50.85 to 56.89 | 49.25 to 57.09 |
| 9 turning | 36.91 to 37.57 | 27.93 to 28.49 | 34.65 to 37.39 | 25.34 to 28.18 |
| 11 turning | 34.41 to 36.20 | 27.75 to 28.98 | 32.09 to 36.08 | 26.09 to 29.45 |

Preset 8's embers were laid out in the drawn pixels, so an upscaled frame held other, coarser embers than Native. They
are laid out in the card's now (`uCardHeight`), and all three methods hold the same ones; without that its row read
26.58 and 26.45. Being finer they shimmer a little more: inside the clouds a frame's change is 5 % over Native's under
DLSS and 3 % under FSR (3 and 1 % before). A pattern a scene pass sizes in pixels must take the card's, never the frame
it is drawn into. Left: under DLSS a mark one or two pixels wide on a stalk's edge here and there (preset 9 at (2516,
463)). What it is told there is right: a far leaf, nearly lost in the haze, drifts right behind a stalk that drifts
left, by hundredths of a pixel a frame, and the strip it uncovers keeps a trace of the stalk. It builds up over a dozen
frames, FSR has none, and it goes with the time frozen or without the stalks' motion. Not the cause: the water's margin,
where the targets start, or a leaf's motion written over a stalk's (a tight depth test draws the same mark).

Stills, crops and the tools (`upscale_proof.py`):
`.artifacts/evidence/visualizers/extruded_bubble/canopy_cut/20261222_fourth_stage/`.

**Ice Passage (27 Dec).** The floes and lumps drift by themselves and neither upscaler was told, so moving ice came out
soft. Now `eb_motion_floes` gives the floes' drift beside the camera's, and `ice_lumps_move` draws the lumps' own, by
the scene's own text (`lump_texts` in `extruded_bubble_motion.py`), under .02 ms. A light smudge behind a lump had
another cause: the water's bend there was measured with the card's pixel in the smaller picture, so it reached too far.
It takes the smaller picture's now (`specks_u_pixel@ice_troughs`). Mean distance to Native on the orbit, before and now:
.97 to .73 under the transformer, .71 to .61 under the light model. Native's picture is the same to the bit.

**Concrete Rain** is told the view's own motion. Its water keeps no history on purpose, and leaves, splashes and falling
rain are drawn after the step. What is in the small picture and moves by itself has the view's motion only: the grate's
steam, the trickles on the walls and the lamps' sparks. They are soft or thin, and no trail was seen behind them on the
orbit or in a quick drag.

## DLSS's models

DLSS draws with **E**, the light model of the generation before the transformers, in every mode that offers DLSS. There
is no row for it: `DLSS_MODEL` in `rendering/native/mode.py` names it, and `UpscaleStep.model` lets a tool name another
(an empty name is the library's own choice). The letters are NVIDIA's.

- **The fallback.** The core sets NVIDIA's hint before it makes the feature (ABI 97). NVIDIA marks E and F deprecated; a
  library that no longer has the model asked for draws with its own choice, and nothing is refused. `upscale_state()`
  says which was asked for and which runs, and the log says it once a run, as a warning where the two differ.
- **What each costs** (the step alone, 4K, Quality, RTX 4090): E .42 ms, F .42, J .93, K .94 (the library's own choice);
  FSR .51. NVIDIA's guide gives about 198 MB at 4K for E and F and 307 for J and K. Whole frames:
  [Performance](../Tasks/Performance.md#upscalers-that-do-not-save).
- **Why E.** Judged beside Native at 3840x2160 in six scenes, at rest, on the orbit at Auto Rotate's pace, in a quick
  drag and as it stops. No ghosting and no bending of posts, kerbs, cables or stalks. Its edges in motion are as smooth
  as Native's or smoother. F costs the same, is softer everywhere and drew a doubled line at the picture's edge once.

  | Mean distance to Native, orbit and quick drag | K | E | F |
  | --- | --- | --- | --- |
  | Kelp | 1.08, 1.30 | .94, 1.01 | .95, 1.01 |
  | Canopy Cut | 1.69, 2.04 | 1.48, 1.53 | 1.55, 1.56 |
  | Ice Passage | .73, 1.03 | .61, .72 | .60, .71 |
  | Rain, corner | 1.52, 1.44 | 1.46, 1.34 | 1.48, 1.36 |
  | Rain, alley | 1.90, 1.90 | 1.88, 1.89 | 1.90, 1.90 |

  Without kelp all three lie at .17 to .20.
- **Why no choice.** The transformer K was better in no scene. In a quick drag it draws stepped outlines into the open
  water beside stalks, frays a far ridge's edge and puts blocks into the light shafts at the picture's edge. It costs
  twice as much, and is slower than Native in both streets and in the Bubble without kelp.
- **What is worse than Native under every model alike:** the finest detail. Glitter on wet stone and rock is drawn as
  small strokes instead of sharp points, the finest veins in ice and the grain of rock are softer, and a stalk may show
  a small notch at its side.

- **What the validation layer says** (27 Dec, `native/core/python/upscale_layer_check.py`: Concrete Rain and Extruded
  Bubble's ice, each method in a process of its own). Nothing of ours under Native, FSR or the transformer. Under E
  NVIDIA's library clears an image of its own (`nv.ngx.dlss.resource`) without waiting for the barrier it gave just
  before (SYNC-HAZARD-WRITE-AFTER-WRITE); under K it does not. Both commands are NVIDIA's, so there is nothing for us to
  mend, and no wrong pixel was seen. The layer sees it in two places, as the library records it and at Qt's submit where
  the barrier came a frame earlier; `vk_validation.py` excuses both, and only where image and commands are NVIDIA's. It
  uses up that id's ten messages, so the check draws the transformer too, whose barriers of ours are the same. Under FSR
  one warning is AMD's own: its shader names the motion image Rg32f while its library makes it R16G16.
- **A newer library** may no longer have E and F, which NVIDIA marks deprecated. NVIDIA also keeps a copy of the library
  on the user's PC (`%ProgramData%\NVIDIA\NGX\models`) and can renew it by itself. An app asks for that with
  `NVSDK_NGX_UpdateFeature`, which we do not call, and a title that names its model keeps it (NVIDIA's programming guide
  310.9.16, 2.4 and 3.12.1). Should another copy ever run all the same and lack E, the fallback above and its warning in
  the log apply.

Sheets and figures: `.artifacts/evidence/performance/upscalers/20261227_dlss_models/`.

## Linux: FSR built from AMD's source

Windows loads AMD's signed `amd_fidelityfx_loader_vk.dll` and `amd_fidelityfx_upscaler_vk.dll`; Linux builds the same
FFX API from AMD's FidelityFX SDK v2.4.0 source into one `libamd_fidelityfx_loader_vk.so` (the loader and the FSR 3.1.6
upscaler), staged beside the module with FSR's licence, and the core loads it with `dlopen` from its own folder
(`native/core/src/upscalers.cpp`, the same FFX calls as Windows).

- Built: `tools/native_sdk_fetch.py` pins the 66 SDK source and HLSL files the library and the generator read (Linux
  only; FSR's four API headers and licence are now shared by both targets). `tools/ffx_shader_permutations.py` fetches
  Microsoft's DXC v1.10.2611 (pinned, Linux tarball or Windows zip), compiles the ten passes' 64 option values in
  AMD's arguments (1280 compiles, about 30 s), keeps identical SPIR-V once, reflects each module's resources in Python
  and writes the 40 headers `ffx_fsr3upscaler_shaderblobs.cpp` includes (160 distinct modules, about 30 MB of header)
  into the SDK prefix. `native/core/ffx_loader` builds the library (C++20, hidden visibility, the five FFX entry
  points its only exports, static libstdc++, needs only libvulkan, libm and libc); its CMake is added on Linux where
  the sources and headers are, which defines `SRPSS_HAS_FSR`. The Linux workflow runs the generator after the SDK
  fetch (its cache key covers it) and installs `libvulkan-dev`.
- Matches AMD's own Vulkan blobs, read from the signed DLL (its FFXZ blobs inflate with zlib): SPIR-V 1.3, no 16-bit
  type in any FSR 3 module (its `16bit` tables hold 32-bit code, so ours do too), SRVs from binding 0, UAVs from 128,
  constant buffers from 256, samplers from 320; for one permutation of each pass the resource names, kinds, bindings
  and storage-image formats equal an AMD module's (`.artifacts/evidence/performance/upscalers/20261220_linux_fsr/`).
- What the published source omits, supplied without editing AMD's files (`native/core/ffx_loader`): the driver-side
  provider `ffxProviderExternal` (never valid on Linux), the provider list, miniz (no blob is compressed),
  `git_hash_branch.h` (unused), the MSVC string functions and `ui64` suffix; and the opaque context storage, sized for
  Windows' 2-byte `wchar_t`, doubled (AMD's own static assert refused the 837,824-byte private context). FSR 2.3.4
  is not built on Linux: the core never asks for it (FFX creates with its newest provider, 3.1.6) and building it
  would add its own 40-odd permutation headers for code nothing runs; Windows keeps it only because it lives inside
  AMD's one signed `amd_fidelityfx_upscaler_vk.dll`, which cannot be trimmed without losing the signature, so only
  `upscaler_facts`' version list differs (Windows lists 3.1.6 and 2.3.4, Linux 3.1.6).
- WSL2 proof (Debian, dozen on the RTX 4090, `scripts/linux/ffx_loader_smoke.sh`, no CMake in the lane): built from
  the pinned prefix in 13 s, 3.9 MB; `ffxQuery` GET_VERSIONS gives `3.1.6`; an FSR upscale context 2560x1440 to
  3840x2160 is made (all 11 compute pipelines, 1.06 s) and destroyed; Quality's render size 2560x1440. True 16-bit
  SPIR-V compiled and passed DXC's validator but dozen refused its accumulate pipeline (VK_ERROR_OUT_OF_HOST_MEMORY,
  the device's limit; the 32-bit one builds), another reason to keep AMD's 32-bit tables.
- CI and lane proof (20 Dec, the GitHub Linux module of `1b6ea4385`, ABI 81): DXC's Linux release needs glibc 2.38,
  so the workflow runs the generator in Python's official Debian 13 image pinned by digest (the 22.04 job's glibc
  2.35 stays the module's floor; SPIR-V is the same wherever it is compiled), and the core includes AMD's
  `ffx_api_loader.h` for `ffxFunctions` on both platforms. In Debian on dozen (RTX 4090) `upscaler_facts` reports
  FSR built in and available (3.1.6, SDK 2.4.0, ABI 81), and Extruded Bubble with Kelp draws hidden on Vulkan with
  no native fault: 359 frames each with Kelp on and off over `human_heavy1`, every drawn frame different
  (`.artifacts/evidence/native_core/linux_kelp/`).

## Proof

Off is identical to today (the stores). On: no ghosting (a beat-flash and fast-camera window at 3x, frame by frame),
minimal loss (3x sheets against native over the operator's wallpapers), GPU time at 4K (`gpu_frame`, per pass).
