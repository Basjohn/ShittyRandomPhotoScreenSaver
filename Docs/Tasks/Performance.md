# Attribute Vulkan frame cost and remove redundant work

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Step 8's work list: attribute Vulkan frame cost and remove redundant work without touching the Visualizer's cadence,
refresh, vsync or pacer. Upscalers, Waveform, mode switching, the Vulkan path, the broad per-frame cost, 3D quality
controls, Neon Lake and Extruded Bubble. Exact cuts come first and lossy levers last.

## Index

- [Rules](#rules)
- [Upscalers that do not save](#upscalers-that-do-not-save)
  - [A big bubble's glass near the eye](#a-big-bubbles-glass-near-the-eye)
- [8.W Waveform reference](#8w-waveform-reference)
- [Shared runtime and mode switching](#shared-runtime-and-mode-switching)
- [8.V Vulkan path](#8v-vulkan-path)
- [8.0 Shared per-frame work](#80-shared-per-frame-work)
- [Conditional and side investigations](#conditional-and-side-investigations)
- [8.10 Quality controls](#810-quality-controls)
- [8.3 Neon Lake](#83-neon-lake)
- [8.4 Extruded Bubble](#84-extruded-bubble)
- [Proof and conditional quality work](#proof-and-conditional-quality-work)

## Rules

- **Off limits** (operator, 29 Nov: "do not fuck with refresh rate or visualizer cadence"): the 90 Hz logical cadence,
  its publication and wake, the swap interval, vsync and the Quick pacer (`Spec.md`;
  `Performance_Optimization_Contract.md` "Quick presentation authority"). Cost is cut per frame, never by drawing fewer
  frames. Each heavy mode draws its whole scene at 4K at a cost a 4090 should not need (operator, 29 Nov: "a huge
  architectural hole/leak in our performance").
- Judge by `gpu_frame`, `surface` and PresentMon's `GPUBusy` with the clock (Task Manager reads utilisation at the
  current clock; Tooling.md 4.1), never the engine counter alone. Idle is the best case (operator, 7 Dec: "this is only
  without any load which is unrealistic for most users"): a draw rate under load is measured with `--load game60`.
- Fidelity (operator, 7 Dec: "everything eventually gets addressed and ideally with no fidelity loss. Fidelity uplifts
  are accepted if they ever happen"): exact cuts first; a lossy one only when no exact cut is left, shown as stills.
  Proof of a change: [the proof guide](../Guides/Visualizer_Proofs.md) (pixel keys, before against after, stored
  reactions, smoothness and cost). Sphere has no stored reactions until its [proof](NativeModes.md#sphere-proof) is
  made.

## Upscalers that do not save

Where DLSS and FSR stand, what they cost and why: [the guide](../Guides/Upscalers_DLSS_FSR.md). Both make Extruded
Bubble and Concrete Rain lighter than Native in all seven moments measured, with DLSS on its light model (frame at 4K,
VRS on: -.08 ms for the Bubble without kelp to -1.69 for Canopy Cut). Evidence:
`.artifacts/evidence/performance/upscalers/20261227_dlss_models/`.

- [x] VRS reaches Concrete Rain in the product, under Native, DLSS and FSR alike (a 4K corner 5.27 to 3.13 ms; every
  mode with a quality feature is tested to follow its switch while drawing). At 3x the glitter is softer.
- [~] Exact cuts for every Render Method: clears by the pass's own begin, Concrete Rain's `lift` gone, Extruded Bubble's
  near layer drawn only while a body stands in it (.1 to .2 ms each, the same to the pixel).
- [~] DLSS draws with its light model, and there is no row to choose another (operator, 26 Dec: "Non-transformer DLSS is
  much lighter on the system if less visually impressive at times"; Light is the default "unless you see ghosting or
  distortion on renders"). Ice Passage's floes and lumps are told to the upscalers ([the
  guide](../Guides/Upscalers_DLSS_FSR.md#what-the-upscalers-are-told-of-motion-22-dec)).
- [~] A card of odd width drew Extruded Bubble's last column dark where VRS shades in blocks: mended (held by
  `spared_work_check.py --rounds rates`).
- **Left alone, with their price:** the motion pass ended early where nothing moves (.01 ms rain, .04 Bubble); a second
  sample or kelp edges under an upscaler (no gain at 3x, .11 to .45 ms); only enlarging, no upscaler (Bubble without
  kelp 2.03 ms); telling the motion pass where the bodies end made it slower. The DLSS transformer's own .95 to 1.07 ms
  is NVIDIA's: where Native is cheap it cannot win.

### A big bubble's glass near the eye

In Night Water at 4K the step `shells` went from 1.2 to 23 ms within 70 pictures of a loud passage, as the bass bubble
grew to four fifths of the picture's height, so Extruded Bubble was dearest exactly when the music hits. The traced look
(Atmosphere 0) walks eight rays a pixel; of about 7.5 ms for such a bubble the reads of the frame behind cost 4.

- [~] Built, the same picture to the bit: each path weighed as it is found and the light's aim found once a pixel (the
  glass step a tenth to a sixth less). Built after it, one level apart at most: the eight rays' reads taken in turns,
  only for a bubble over 60 px radius (a great bubble's glass x.76 of the first cut). Night Water from 71 % of the card
  to 53 in its loudest moment. Run in the app on Display 1 (`.artifacts/evidence/display/d1_run/20261227_night_water/`).
  The operator's condition (27 Dec): "It better examine every bubble in night water and kelp when it does, especially
  that it does not degrade them when they line up against the surface of the water behind them." Evidence:
  `.artifacts/evidence/visualizers/extruded_bubble/glass/`.
- **Tried and not built, not exact:** a quarter of the reads per ray (up to 35 of 255 levels in 1.5 % of pixels); one
  ray to three quarters of the disc for bubbles over 100 px (21 levels, .9 %); both. Kelp Cathedral, Abyssal Lanterns
  and Ice Passage draw the clear look (one ray): nothing exact was found.
- [ ] Left on the same take (`.artifacts/evidence/performance/upscalers/20261219_eb_kelp`): the shafts' march through
  empty light grid (.71 ms) and the opaque scene run (2.3 of 5.4 ms on the Soft Focus take), which draws leaves before
  the rock that hides some of them: measure the order before changing it. The probe's six faces (.5 ms) and the kelp's
  light sweep (.33 ms) are redrawn each frame because water and kelp move: drawing them less often changes pixels, so it
  needs sheets. A primitive that touches Extruded Bubble is measured on this take before and after, and presets that do
  not use it must not move.

- [~] Concrete Rain takes 22 % of the card for 26 in Amber Night and 17 for 22 in Back Alley, every bit of what its
  water gives the same: the water costs 1.79 ms for 2.24 in the corner and 1.28 for 1.78 in the alley at 4K, 17 and 27 %
  less under DLSS and FSR. The alley's low cloud is worked out only where it stands, the lamps are asked only where a
  spark or froth is, rings, hits, drumming, mist and the gutter's run only within their reach, and two long loops stay
  loops ([why that counts](Design/Concrete_Rain.md#budget)). Run in the app on Display 1 at 4K, both streets at 89
  pictures a second (`.artifacts/evidence/display/d1_run/20261227_rain_water_*/`). Evidence:
  `.artifacts/evidence/performance/concrete_rain_passes/20261227_cuts/` and
  `.artifacts/evidence/visualizers/concrete_rain/exact_cuts/`. **Not made:** the nearest depth of four kept beside the
  street (.08 ms, an image more), more loops kept as loops (none brings 2 % now, most round otherwise), the air's light
  worked out once for its two readers (.01, 3 to 7 pixels move). The water shrinks with the picture as it should: 1.79
  ms at 4K, .53 at 1080p, .19 at 960x540. Audited 27 Dec: every cut holds for every setting. **Not known:** whether the
  two kept loops are as good on AMD, Intel and Mesa; the cuts save work on any card.

- [~] Ice Passage takes 39 % of the card for 46, the same picture to the bit: the floes' rims are found once a line and
  a patch beside the frame ends early (`ice_masses` 2.65 to 1.87 ms at 4K). Run in the app on Display 1
  (`.artifacts/evidence/display/d1_run/20261227_ice_passage/`). Evidence:
  `.artifacts/evidence/visualizers/extruded_bubble/ice/20261227_lead_check_rims/`. Tried and not built: the ceiling
  depth first (saves .06 of .50, and the picture changes), noises left out where they weigh nothing, the lumps' dust by
  a mesh stage (.17 ms, not to the bit: `.artifacts/evidence/performance/glass/20261227_ice/`), a coarser net for the
  largest floes (draws the outlines and veins otherwise).
- [ ] Waveform and Neon Lake have no upscaler. Their heaviest looks have grown, and Rain Slick and Neon Lake's heaviest
  would gain now ([the figures](../Guides/Upscalers_DLSS_FSR.md#break-even-with-the-light-model)). After Waveform's
  exact cuts.

## 8.W Waveform reference

- [~] Rain Slick keeps its rate at 4K: 89 pictures a second for 49. The interface's thread had no turn left
  ([R-320](../Historical_Bugs/R-320_The_Interfaces_Thread_Had_No_Turn_Left_For_Rain_Slicks_Pictures.md)); every value
  the same to the bit, rate, vsync and pacer untouched. Evidence:
  `.artifacts/evidence/performance/scene_load/20261227_slick_*/`.
- [~] Waveform's picture costs the card a tenth to a quarter less in all twelve presets at 4K, the same to the bit (fog
  read once, the floor's first pass kept while the camera holds, cloth bloomed with its paint, a yielding floor searched
  only within its dents' reach). Run in the app on Display 1
  (`.artifacts/evidence/display/d1_run/20261227_night_drive/`,
  `.artifacts/evidence/display/d1_run/20261227_rain_slick/`). Evidence:
  `.artifacts/evidence/performance/scene_load/20261227_waveform_after/` and
  `.artifacts/evidence/visualizers/waveform_ribbon/exact_cuts/`. **Not made:** Rain Slick's dry-ground stones kept while
  the camera holds (.25 ms, one pixel in 24 pictures moves at an odd size, 100 MB at 4K), the many-sampled clear and
  second resolve (.1 to .18, tried 15 Nov: not safe), the scene's reload round the transparency run (.06), fixed loops
  and hidden-sheet threads (.02, .01). What does not shrink with the picture is by design: the fog's grids, the light
  field and the cloth's hidden sheets.
- Waveform's earlier performance work, measured and disproved:
  `Docs/Historical_Work/Waveform_Performance_Investigation.md`.

## Shared runtime and mode switching

- [ ] **A preset or mode click pays for what it changes** (operator, 18 Dec: "This was supposed to be fixed ages ago.
  See to it we do it properly and architecturally robustly so we don't fall into this again"). The settings side is done
  and held by cost contracts ([Settings architecture](../Architecture/Settings_Architecture.md)). Left: the render
  side's apply, a 57-88 ms frame gap a click (`PERF_HUD` dt_max) and a 176 ms frame with no Python at the first one. By
  size: the variant change (keep the last variant's program or build the next one ahead, in the core; each item already
  keeps its last two programs' shaders, so a seen combination costs 7-13 ms and a first appearance 43), the reset and
  re-apply of every control (only what the activation changes; 8-14 ms), the store write (6-7.7 ms), the per-activation
  frame mapping (one a stream). The next click's preparation waits `_NEXT_CLICK_SETTLE_FRAMES`, because pure Python
  beside the apply holds the GIL. Entering Arrange costs 25-38 ms on the GUI thread (the edit chrome for the selected
  frame only, if wanted). A click leaves no lasting latency (publish to swap 9.5-10.5 ms throughout). Evidence:
  `.artifacts/evidence/settings/preset_click_cost/20261219/`.
- [ ] Attribute shared program changes on D1 before any fix: Waveform's 286 ms worst switch gap (Extruded Bubble's 247,
  Shockwave Grid's 217), and Neon Lake's and Extruded Bubble's native draw pausing ~265 ms with Qt's own render pass
  ~145 ms at a program change (not pipeline creates): target allocation, uploads, first records. Evidence:
  `visualizers/devcurve/live_check/20261208_step6_switch_*_d1`.
- [ ] The first-entry resource work on the GUI edge: Waveform's floor PNG/slope decode and Shockwave Grid's basin
     mesh (83 ms at most, R-281). Move each off the GUI edge at its owner and prove the switch's longest GUI stall
     before and after on D1 (`live_check_mode_switch.py`). Cadence, swap interval and the Quick pacer remain untouched.

## 8.V Vulkan path

- [ ] 8.V General Vulkan cost: the saver's CPU on native Vulkan is 28-36 % of a core inside a transition run, more
  than OpenGL's was (the performance item in [NativeChecks](NativeChecks.md) owns the like-for-like measurement and the
  root cause at the present path, frame driver, trace and sampler), and 8.0's per-frame cost outside the mode's passes.
  - [ ] Attribution (lead, 12 Dec; Spectrum expanded over D1, hidden, 90 a second; the frame trace of
    `display/d1_run/20261212_8c_spectrum_covered_b`, `tools/frame_trace_report.py`). The GUI thread's chain from the
    worker's wake to the present request is about 0.92 ms a frame:
    - the wake to the snapshot, 0.26 ms;
    - the snapshot to the commit, 0.05 ms;
    - **the commit to the present request, 0.61 ms median.** That is `_request_present()`
      (`widgets/spotify_visualizer/quick_presentation_sync.py:275`): the owner's `sync_present` into the native route's
      `sync`/`card` and the mode's presentation (`spectrum_presentation`, `_ortho_item_matrix`, `_host_window_origin`,
      `scene_controller.apply_visualizer_presentation`), rebuilt every frame. About 5.5 % of a core at 90 a second.

    Qt's render-thread phases sum to about 0.26 ms. Split (the lead's probe, 12 Dec; hidden Spectrum take
    `display/d1_run/20261212_8v_probe_present`, 5225 frames): the 0.55 ms is almost all one call, `item.update()` on
    the native `CompositeItem` (`rendering/quick/scene_controller.py`, `request_visualizer_present`), which is Qt's own
    `QQuickItem::update()` (no override in `native/core/src/composite.h`): about 0.34 ms of thread CPU and 0.2 ms
    waiting, per frame, about 3 % of a core at 90 a second. That is the window's update request, so it is
    presentation and wake timing: off limits, and not cut here. The Python around it costs about 0.01 ms.
    - [ ] On a shared delivery regression, trace the gap from GUI snapshot to native swap.
      Leave Qt update, polish, wake and cadence intact.
      Hidden expanded 4K D1 `display/d1_run/20261212_8v_direct_waveform_ribbon` received 1,350
      GUI snapshots but delivered 855 native swaps in seconds 5–20 after first swap (median interval
      17.72 ms). The separate `8v_timed_waveform_ribbon` run delivered 862. At median 1,485 MHz
      and 82% GPU load its whole-run GPU frame median/p95 was 9.76/14.97 ms and the surface
      8.64/13.85 ms. Attribute stalls with paired timestamps before inferring presentation cost.
      The dual reconstruction runs `8v_final_{spectrum,waveform_ribbon}` each matched 1,350 cards.
      - [ ] Use `tools/scheduler_trace_capture.py` where WPR is available to separate wait from
        CPU time. The local sync profile (`20261212_8v_sync_spectrum`) identified repeated window
        math. After bounded reuse the median reconstruction alone fell 156.55 → 99.00 µs on
        Spectrum and 127.50 → 77.50 µs on Waveform. Monitor miss cost during motion (~4 µs extra
        in the forced all-miss CPU probe). No whole-frame saving inferred.
- [ ] A drag of small resize steps costs 1.1 to 1.6 ms a frame more than Native's with DLSS and FSR
  ([R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md)). Likely the scaled targets,
  made again each step because their allocation is exact; test it first (Native with the harness's `one_pixel_bucket`
  has to rise as much). The exact size stays (ABI 85: DLSS goes wrong on inputs that do not fill their image), so the
  cure would be to lift from targets kept in buckets while the size changes.
- [ ] The one frame that makes the settled feature stays on the render thread: about 35 to 45 ms after a resize with
  DLSS and 11 to 14 with FSR. `upscaler_benchmark` already makes features on the job service's queue; doing that for the
  card, lifted meanwhile, would take the frame away.
- [ ] Side defect (lead, 12 Dec, `display/d1_run/20261212_8c_spectrum_covered_game60`): under a CPU-starved machine
  the engine worker did not answer its first configure in 6000 ms, so the Visualizer ran in process for the whole run
  (`[SPOTIFY_VIS][ENGINE_WORKER] ... disabling the worker for this run`), adding its logical tick, compute lanes and
  loopback to the main process exactly when the machine is busiest. The fallback is the designed, warned one; the
  defect is that it never re-attempts the worker once it answers. The worker no longer builds presets before its first
  answer (merged 12 Dec); whether that alone keeps it inside 6000 ms under load is the lead's hidden take.
- [ ] Startup (the lazy-preset audit, 12 Dec): the main process still builds all nine modes' presets on its main
  thread inside `SettingsManager()` (`main.py:609` and `:870`, through `normalize_visualizer_section_mapping` and
  `resolve_all_preset_indices_from_mapping`, `visualizer_preset_indices.py:217`), about 1 s of startup; normalising
  needs each mode's Custom index, not its presets. Find whether a per-mode Custom index can be read without a build.
- [ ] Side defect (tooling, 12 Dec): `tools/gpu_load_generator.py --profile game60` on an already busy machine took 102
  s to calibrate, then achieved 0.4 fps at 4 % GPU (22 CPU workers at duty 0.95 starved its own frame loop): the
  reference load did not form, so that take is a CPU-starvation case, not game60. The generator must report a load that
  did not form as a failure (and stop), never as `ready`.

- [ ] **Pixel-identical cut candidates** (operator, 18 Dec: "document any other potential cuts you eyeball as you
  work"; per pass at display-wide 4K, D1 hidden). Neon Lake: the basin surface, about a third of the scene run. Extruded
  Bubble: the shafts' light-grid march. Tried and dropped: a stencil mark for the transparency resolve (identical, no
  saving), the near-layer gate by the glass's own rule (shut for most of a song).

## 8.0 Shared per-frame work

- [ ] 8.0 The broad per-frame fault (operator, 29 Nov: "There is a broad architectural performance fault. Even
  Devcurve uses 30% GPU when it would use under 10% before"). Devcurve expanded at 4K on Vulkan, D1 fullscreen
  (`display/d1_run/20261129_gpu_attr_devcurve_fullscreen`): about 2.9 ms busy a frame at ~750 MHz, of which the mode's
  own passes are ~1.4 ms; the window is composed by GDI copy. Find and rank what every frame pays outside the mode's
  passes (the native surface and its composite, the Quick scene's whole-window render, card materials, widgets, the
  background presenter, the swapchain format, extra copies or resolves) and fix it at its owner.
  - [ ] Round 2 residuals (8.6 folded in, same mechanism; exact lobe sharing and opaque-cover rejection are landed; the
    time outside the timed command buffer is attributed, ~0.35 ms, and the window is composed by GDI copy): (b) every
    full-screen 4K layer that is static or hidden between Visualizer frames: skip what the mode's output covers opaquely
    (exact), fold static layers (the clears that a pass overwrites cost nothing measurable since ABI 96); (c) any
    further provably exact Devcurve per-pixel cut after the landed shared-lobe sampling; a 2x2 lobe skip is lossy and
    waits for 8.9. No mode is "too complex" for a 4090: every figure is our code's.
  - [ ] Composite zero-texel discard (built, merged with step 6): its `native_stream_player` identity run; the live A/B
    goes with 8.0's next D1 take.
  - [ ] Lever (c), the mode straight into Qt's pass instead of through the 4K RGBA8 surface (a rounding change that
    removes an 8-bit quantisation: stills and a diff map beside the merge):
    evaluate against `composite.h`'s reasons; step 6 is merged. Dimming folded into the background draw:
    rejected (1 LSB on Vulkan at 12 of 16 values).
  - The native core and Vulkan audit is closed: Vulkan costs the GPU what OpenGL does. Its figures and the rejected
    resolve change (never repeat it) are in `Docs/Historical_Work/Native_Core_Vulkan_Audit.md`. Extruded Bubble's
    remaining cost is 8.4.
## Conditional and side investigations

- [ ] **The no-Python GUI stalls are Extruded Bubble's GPU cost under game-like load.** Display-wide at 4K with
  `--game60` (GPU 92 %) the saver holds about 62 fps; 45-64 ms stalls inside Qt's native loop all fall inside photo
  transitions, which on the covered display are Crossfades as designed (the Qt Quick crossfade makes the GUI thread sync
  every frame, and it waits on the saturated render thread). Levers: the mode's GPU cost (8.4), and whether the covered
  Crossfade is visible at all through an opaque display-wide mode (if Extruded Bubble's glass samples the photo it is,
  else it is hidden work). Not the fix: no transitions while fullscreen (operator, 19 Dec). Analysis:
  `.artifacts/evidence/performance/stall_hunt/xfade_gpu.py <trace.bin>`.
- [ ] **Beside a game** (the operator's run, 21 Dec: a Switch 2 emulator over Kelp display-wide at 4K): the saver held
  90 fps; the card read 60-85 % and 224-304 W against 33-43 % and 195-220 W for Kelp alone. A card a third as fast has
  nothing left for a game (an estimate). Whether the Dashboard backs off when one starts is the operator's decision.
- [ ] 8.19 Decay wobble/judder on falling bubbles, Bubble and Extruded Bubble (operator, 30 Nov: "a little bit of wobble
  as a bubble decays which breaks the feeling of smoothness"; the earlier ease + aim attempt was reverted, "you ruined
  EB reactivity"). **Later work.** It changes a reaction, so it needs the operator's
  approval first, shown: lag/latency/reaction measurements (rise AND fall onset
  lag, drawn radius against the unsmoothed path; falls are latency too) and 10 s quality-88 WebPs of before and after
  showing the difference. No fall smoothing that delays a fall.
- [ ] Extruded Bubble near-defocus residual: after the landed lens-budget correction, inspect the fine-gather hand-over
  around 8 px and highlight-sprite coin chains on bright rims; shader work belongs with 8.4, not baseline capture.
- [ ] **Shared Extra Calm quality edge:** carry Spectrum's demonstrated tiny alternating-input latch cycle into the
  separately authorized 8.19 mechanism review. Extra Calm is optional/default-off and the shared implementation is
  unchanged. The port has no identified wiring blocker, but increasing Calm is not guaranteed to reduce every final
  motion metric. Preserve the retained counterexample; do not retune Bubble/EB or solid-bar hysteresis under this item.

Present-path experiments, ideas only (none run; each is measured with `tools/gpu_present_trace.py` on a visible run the
operator sanctions; the background is `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` section 2):

- E4 and E2: window styles and the present mode on a clean desktop, with the present method set to Prefer Native as the
  control (no code).
- E1: "Prefer layered on DXGI Swapchain" for the saver's executable; the frame cadence is diffed (reports of halved
  rates under MAILBOX).
- E5: the same Qt Quick content on Qt's D3D11 backend, to see whether the display is eligible for a flip at all.
- E3: create and destroy a FIFO swapchain on the window's surface before Qt's NoVSync one; only if E1 shows the layered
  path costs or cannot be set from a product.
- Once: log `vkCreateSwapchainKHR`'s present mode, image count, composite alpha and extent.

## 8.10 Quality controls

- [ ] **8.10 3D Quality architecture and granular controls** (operator, 29 Nov and 4 Dec). Keep the General, family,
  mode High/Balanced/Performance/KAK inheritance and split the budget tier from individually useful mechanisms. Binding
  design and order: `Docs/Future_Work/Scene3D_Quality_Architecture.md` (Render Method: its section 6). One quality
  registry (`core/settings/scene3d_quality_features.py`), one card a mode on the page.
  - [~] **8.10a** Inventory every `Scene3DDetail` field and consumer (the registry is built).
  - [ ] **8.10c** Native's subordinate row (Anti-aliasing Off / 2x); never Native MSAA and temporal reconstruction at
    once; exact old Auto behaviour preserved before any default change.
    - [~] 2x is the Visualizers' most (operator, 8 Dec: "even just going to 2x MSAA maximum would be a gain if nothing
      breaks"; D14 point 7's amendment): `scene3d.SCENE_SAMPLES_MAX` 2; Transitions keep their Antialiasing choice.
      Decided against: TAA (motion vectors for every procedural surface, ghosting on beat flashes, breaks the stores)
      and SMAA as a default (softens stars and sparks, shimmers). Neon Lake's stair-steps are its ray-marched surface:
      analytic (fwidth) antialiasing inside 8.3. Figures: `visualizers/msaa_2x_vs_4x/20261208`.
  - [x] **8.10d VRS is user-controllable only after admission under 8.9:** one switch a mode, on by default at every
    tier (operator, 18 Dec: "even on high unless I say otherwise"; on is the mode's accepted recipe, never blanket 2x2).
    Built for Extruded Bubble, Waveform Ribbon and Concrete Rain. The stored choice is kept and an unavailable reason
    shown on OpenGL or unsupported hardware; no OpenGL VRS.
  - [ ] **8.10e Later controls** (reflection, shadow, atmosphere, soft-layer resolution, surface quality) use the same
    registry only when they matter. Frame Generation is open as an option, not built (quality design, 6.4); 3D
    Transitions gain no DLSS/FSR controls without a measured need; mesh shaders, subgroups, raw Vulkan and the like are
    never user controls.

## 8.3 Neon Lake

- [ ] 8.3 Neon Lake's scene run (seven passes into one 2x MSAA 4K target with three colour outputs and depth): the
  surface is 3.78 ms a frame at 4K expanded and boost clocks (6.60 in the 29 Nov survey). Split
  it, then drop what no pixel needs (unused outputs, samples where no edge needs them, resolve cost). Its draw rate is
  89.6 a second at idle (63 on 29 Nov); use game60 if a load run is needed.
    - Since 17 Dec the mirrored sky is drawn once into a map (Neon Lake's reference, "The sky the lake mirrors").

## 8.4 Extruded Bubble

- [ ] 8.4 Extruded Bubble: its load is work again since it is among the heaviest modes. Left: the fused near-lens fade
  defect below and the near-defocus residual above.
  - [ ] Defect (operator, 30 Nov): a bubble near the lens should blur and fade out, but when it had fused with another
    only part of the fusion vanished, leaving half a formation cut off. Operator, 8 Dec: formations never unfuse, so
    pops and lifetime are shared.
    - [~] Built: one lens factor (the members' least) and one lens circle (their largest) for the whole formation
      (`CLUSTER` in `gl_programs/extruded_bubble_glass_glsl.py`), and a member that pops or leaves takes every member
      with it (`test_a_formation_pops_and_retires_as_one`). Stills:
      `visualizers/extruded_bubble/near_lens_fusion/20261208_formation_stills`. To be judged.

## Proof and conditional quality work

- [ ] 8.7 Tools the boxes need: reuse the completed resource/player mappings and selected native readiness; remaining
  mode-specific admission is still required before claiming all-nine-mode accepted stream cost
  (`tools/visualizer_replay/native_stream_cost.py`: offscreen per-pass cost on both APIs). The usage log records the GPU
  clock; a per-pass split inside one Vulkan target's run; the card backdrop's GPU time reaches the timer readout.
  - [x] The exact-optimisation proof on Vulkan: `owner_render_parity --native --api vulkan` runs (display placement).
- [ ] 8.8 Once a mode's boxes pass: its full reactivity check (the store compare against stored hashes), once (guide
      1.1).
- [ ] 8.9 Lossy levers last, each with stills for the operator. VRS, DLSS and FSR are built (8.10). Left: the heavy
  scenes below full 4K when expanded (N4.f2's reduced-resolution layers), and fewer samples. For a further pass under
  VRS follow `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6 exactly: start with one measured smooth
  expensive pass at 1x1 vs 2x2, query the legal rate for that target's MSAA count, and never blanket coarse-shade
  lines/dots/particles/silhouettes/UI. Image-based VRS is phase two only if the simple per-draw A/B wins. A mode's VRS
  row is added only through the quality-feature registry once its experiment passed (8.10d), never as a setting of its
  own. The same research section owns the exact attachment load/store/resolve audit (folded into 8.0/8.3/8.4) and keeps
  subgroup operations consumer-specific until a compute/mesh kernel profiles as a real reduction/scan/compaction
  bottleneck.
