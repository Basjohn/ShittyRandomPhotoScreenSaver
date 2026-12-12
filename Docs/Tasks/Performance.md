# Attribute Vulkan frame cost and remove redundant work

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

#### Step 8: optimisation plan (the 4K survey of 29 Nov)

Context

- **Off limits (core rule; operator, 29 Nov: "do not fuck with refresh rate or visualizer cadence"):** the Visualizer's
  90 Hz logical cadence, its publication and wake, the swap interval, vsync and the Quick pacer (`Spec.md` "Do not
  improve counters by reducing authored cadence"; `Performance_Optimization_Contract.md` "Quick presentation
  authority"). The cost is cut per frame, never by drawing fewer frames. The window presents `Composed: Copy with GPU
  GDI` (DWM composes Display 1): presentation is a fact only.
- The hole is architectural (operator, 29 Nov: "a huge architectural hole/leak in our performance"): each heavy mode
  draws its whole scene at full 4K at a cost a 4090 should not need. Survey: `.artifacts/evidence/native_core/
  gpu_4k_survey/20261129_survey/`; each box below carries its own latest figure.
- Current baselines at 4K expanded, D1 idle (lead, 7 Dec; `display/d1_run/20261207_w8b_*`): Neon Lake's surface
  3.78 ms, Waveform's 3.53 ms; outside the surface about 0.35 ms (the present copy, the job thread). Judge by
  `gpu_frame`, `surface` and PresentMon's `GPUBusy` with the clock (Task Manager reads utilisation at the current
  clock; Tooling.md 4.1), never the engine counter alone.
- Idle is the best case (operator, 7 Dec: "this is only without any load which is unrealistic for most users"): a draw
  rate under a game's load is measured with `--load game60`.
- Fidelity (operator, 7 Dec: "everything eventually gets addressed and ideally with no fidelity loss. Fidelity uplifts
  are accepted if they ever happen"): exact cuts first; a lossy one only when no exact cut is left and with stills to
  the operator. Gates for every box: touched layers' stored digests and the reactivity store compare unchanged; GPU ms,
  GPU %, clock and fps before and after on D1, under whatever load runs. The full reactivity check runs once per mode,
  after all its optimisations pass (operator, 29 Nov: fast checks, never several 60 s songs redrawn pixel by pixel).
- Reactivity references: `Docs/Guides/Fast_Reactivity_Baselines.md` (1.1 and 9.2). Sphere stays unprotected.
- The other step 8 items stay in their boxes: the Vulkan path's CPU cost (Performance), the Studio's screen-sized hidden
  host, the json and per-key settings residuals.

Checklist


## 8.W Waveform

**Deferred behind controls and primitives.** Keep shared delivery work in 8.V and 8.0.
Revisit mode-specific tuning on a new regression or a later performance pass.

Latest 4K expanded preset 1 game60 check (12 Dec, 670716100, hidden Display 1,
local evidence `visualizers/waveform_ribbon/live_check/20261212_current_p1_game60/summary.json`):
63.4 native swaps/s over 53.8 s, 90 logical updates/s, median/p90 gap 15.84/22.20 ms,
2.2% over 25 ms, zero hitches over 50 ms. GPU frame median 3.56 ms, surface 2.62 ms,
71% GPU at 2,775 MHz, 72.3% system CPU. Delivery still varies. The earlier 53.2 result below
is historical. Separate runs do not establish the cause of the difference.

- [ ] Investigate live frame delivery separately from the isolated renderer. The 12 Dec Dashboard
  replay (native_core/w8_waveform_cost/20261212_api_1 through api_4, 240 whole frames each)
  measured Vulkan 2.00–2.02 ms vs OpenGL 2.32–2.33 ms median. Check where time goes between
  GUI snapshot and native swap using 8.V. Use existing load or game60 when needed.

- [ ] Separate steady floor shading from the reflection prepass and ribbon resolve under current load. Replay `human_heavy1` twice with the same camera and yield controls as each comparison.
  The 12 Dec moving take (`native_core/w8_waveform_cost/20261212_base1`) spent 6.55, 1.91 and
  1.62 ms respectively. Load moved substantially between runs. Repeat paired trials before attribution.
  The disabled cache mesh now clips before shading. Measure its remaining allocation/clear separately
  on first entry and resize. The active scene still needs the exact same grid and derivatives.
  - [ ] Trace the D1 swap gap across the native surface and shared presentation path.
    With the Dashboard snapshot, `anything_mixed2` and DPR 1.5, three 4K isolates
    (`native_core/w8_waveform_cost/20261212_d1cost1` through `d1cost3`) gave median whole
    4.64–4.73 ms, floor 1.42–1.45, reflection prepass 0.47 and ribbon resolve 0.31. Cache
    enabled on all 480 timed inputs. Median sampled clocks of 2,055–2,460 MHz differ from
    D1's 1,485 MHz. Use 8.V to separate the shared cost.
  - [ ] For a new candidate, pair the moving take with the private held-camera control (Dynamic Zoom
    off, Floor Give zero). Reusing the last depth sample and narrowing the anisotropic loop showed
    no dependable improvement (`20261212_a*` and `20261212_h*`). Keep existing tap order and coverage.

- [ ] 8.W Waveform on Vulkan. Cadence untouched. Baseline (8 Dec, hidden host,
  `native_stream_cost.py` over a 20 s `human_heavy1` delivery at 3840x2160 expanded, 240 frames,
  `native_core/w8_waveform_cost/20261208_vulkan_4k_expanded`): whole 3.56 ms median: the floor 1.69, its pre-pass 0.56,
  the ribbon resolve 0.37, the sky 0.30, the ribbon body 0.22, the rest under 0.1 each. (a) Its GPU cost: the floor
  cache (a keyed persistent target, ABI 60, `Native_Port_Playbook.md`) cuts the still-camera floor 1.008 -> 0.591 ms at
  4K (`native_core/w8_waveform_cost/20261208_floor_cache_proof`, its README). It is on only while the camera holds (zoom
  exactly 1, truck exactly 0, since Auto-Zoom moves the view every frame and a cache redrawn every frame costs +1.2 ms)
  and the yielding floor is off; the key (`waveform_native_schema.project`, `floor_cache_key`) covers every value its
  pass reads. Limit (`floor_cache_key`'s docstring): the maps enter by path only and the core holds a kept run across a
  texture upload, harmless while they are fixed assets; a map that becomes a setting needs the held run to carry its
  textures' generation first. The rest of the floor (~0.8 ms: the ray hit, the mist, the 4x-sample writes) and the other
  passes above are the remaining cost. (b) Waveform's first entry: the off-GUI-thread prepare
  (`native_route.prepare_mode`, `waveform_prefetch`, whose docstring states what holds), the priming hold
  (`PRIME_KNOTS_PER_STEP` 32) and PyOpenGL's removal from the native path (guard `tests/test_native_path_gl_free.py`,
  the whole import closure) are accepted on Display 1, 12 Dec, all nine modes
  (`visualizers/devcurve/live_check/20261212_profile_142150`, import trace `import_trace/20261212_all_modes_d1_fixed`):
  no process loads `OpenGL.GL`. Its switch gaps are not a figure: the run was timer-throttled (50 frames a second, 25.7
  % late; Windows withdrew the saver's 1 ms timer resolution partway through hidden runs, so Qt Quick's 5 ms
  update-request timer fired on 15.6 ms ticks; fixed in `main.py` 12 Dec, `tests/test_timer_resolution_kept.py`; the A/B
  `live_check/20261212_20261212_timer_{unkept,kept2}_d1`). Waveform's worst switch gap, calm, is 286 ms with all three
  (12 Dec, `live_check/20261212_all_modes_timer_kept_d1`): 409 ms after the priming fix alone (8 Dec,
  `20261208_priming32_all_modes_d1`; 963 ms before it), 623 ms with the last GL load. Left:
  - [ ] Whether PyOpenGL can leave the product (the Python renderer's tools, labs and harnesses).
  - [ ] Waveform, Neon Lake and Extruded Bubble entries (D1): Waveform's 286 ms worst switch gap (calm, 12 Dec; Extruded
    Bubble's 247 and Shockwave Grid's 217 in the same run), and Neon Lake's and Extruded Bubble's native draw pausing
    ~265 ms with Qt's own render pass ~145 ms (`quick_before_rendering`), a render-thread stall at the program change
    (their pipelines: 19 created in 9.2 ms and 48 in 11.3 ms, so not pipeline creates); attribute it inside the core's
    program change (target allocation, texture and mesh uploads, first records) before any fix.
  Evidence `visualizers/devcurve/live_check/20261208_step6_switch_*_d1`. (c) its draw rate, calm and under a game's
  load. Measured 12 Dec on D1, hidden, 4K, the same recording; frame split by the trace's Quick phases. No code
  regression: on preset 1, expanded, Waveform draws 86.8 a second calm (0.0 % late; 7 Dec 86.6; `d1_run` on 7 Dec's
  recipe 87.3). The 70.4 first measured was the operator's Custom Waveform in the copied profile, which is why saver
  runs now use one frozen settings set (Harness_Index, the live check).
  - Earlier game60 run (formed: 90 fps, 6.7 ms GPU frames, 22 CPU workers; all 3D engines 72 %): 53.2 a second, 8.0 % late,
    median gap 18.6 ms (`waveform_ribbon/live_check/20261212_p1_expanded_{calm,game60}_d1`). The render thread's own
    work stays ~3 ms; the wait after rendering grows 9.5 -> 15.2 ms: the saver's frames queue behind the game's on
    the GPU. Calm, the loop is latency-bound, not GPU-bound (GPU 34 % at 1373 MHz, 3.9 ms a frame).
  - [ ] Cut the frame's latency under load at its owners: the GPU work per frame (a), the fence and present waits.
    Never the publication rate, swap interval, pacer or Qt's update request (presentation is off limits). Raising the
    saver's GPU priority over a game takes the game's frames: the operator's decision, not a fix to make. Measure on
    the frozen set (its Waveform is the proofs' frozen preset, not preset 1: take its own calm figure first).
    Fidelity by stored digests, reactivity by the store compare.

## 8.V Vulkan path

- [ ] 8.V General Vulkan cost: the saver's CPU on native Vulkan is
  28-36 % of a core inside a transition run against Python OpenGL's (the Performance box under "Resume here" owns the
  like-for-like measurement and the root cause at the present path, frame driver, trace and sampler), and 8.0's
  per-frame cost outside the mode's passes.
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
    - [ ] Split Waveform surface cost from the shared 8.0 path under load. Repeat with isolated
      pass timings and inspect D1 frame events under available load. Leave Qt update, polish, wake and cadence intact.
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

## 8.0 Shared per-frame work

- [ ] 8.0 The broad per-frame fault (operator, 29 Nov: "There is a broad architectural performance fault. Even
  Devcurve uses 30% GPU when it would use under 10% before"). Devcurve expanded at 4K on Vulkan, D1 fullscreen
  (`display/d1_run/20261129_gpu_attr_devcurve_fullscreen`): about 2.9 ms busy a frame at ~750 MHz, of which the mode's
  own passes are ~1.4 ms; the window is composed by GDI copy. Find and rank what every frame pays outside the mode's
  passes (the native surface and its composite, the Quick scene's whole-window render, card materials, widgets, the
  background presenter, the swapchain format, extra copies or resolves) and fix it at its owner.
  - [ ] Round 2 residuals (8.6 folded in, same mechanism; exact lobe sharing and opaque-cover rejection are landed; the
    time outside the timed command buffer is attributed, 7 Dec above: ~0.35 ms, and the window is composed by GDI copy,
    not flipped as 29 Nov's DWM reading suggested): (b) every full-screen 4K layer that is static or hidden between
    Visualizer frames: skip what the mode's output covers opaquely (exact), fold static layers, drop clears a pass fully
    overwrites (exact); (c) any further provably exact Devcurve per-pixel cut after the landed shared-lobe sampling; a
    2x2 lobe skip is lossy and waits for 8.9. No mode is "too complex" for a 4090: every figure is our code's.
  - [ ] Composite zero-texel discard (built, merged with step 6): its `native_stream_player` identity run; the live A/B
    goes with 8.0's next D1 take.
  - [ ] Lever (c), the mode straight into Qt's pass instead of through the 4K RGBA8 surface (a rounding change that
    removes an 8-bit quantisation, the Vulkan uplift rule: stills and a diff map to the operator at merge):
    evaluate against `composite.h`'s reasons; step 6 is merged. Dimming folded into the background draw:
    rejected (1 LSB on Vulkan at 12 of 16 values).
  - Native core / Vulkan audit: follow its latest operator-session I5 and displays-on H findings; use nvidia-smi for
    cross-API comparisons. The earlier PDH-derived Vulkan/OpenGL overhead is disproved. Remaining GPU and first-frame
    work is routed in Resume here and 8.4; no repeat of the rejected resolve-change experiment.

## Conditional and side investigations

- [ ] 8.19 Decay wobble/judder on falling bubbles, Bubble and Extruded Bubble (operator, 30 Nov: "a little bit of wobble
  as a bubble decays which breaks the feeling of smoothness"; the earlier ease + aim attempt was reverted, "you ruined
  EB reactivity"). **Later work: after the QoL round (section 1's Order step 11), before Melt Pool (step
  12).** Any change needs the operator's explicit approval first, shown: lag/latency/reaction measurements
  (rise AND fall onset lag, drawn radius against the unsmoothed path; falls are latency too) and 10 s quality-88 WebPs
  of before and after showing the difference. No fall smoothing that delays a fall.
- [ ] Side defect (30 Nov, found by the 17 A/B agent, pre-existing): `tests/test_artifact_paths_contract.py` fails twice
  on `tools/gpu_present_trace.py` (`--out` bypasses `artifact_paths`; `tempfile.mkdtemp` at line 128 never cleaned up).
- [ ] Side defect (operator, 30 Nov, not urgent): Studio, Extruded Bubble: Drift applies only to big and small bubbles
  in the Studio, not to microbubbles. Root-cause (Studio adapter vs the simulation's microbubble path), compare live.
- [ ] Extruded Bubble near-defocus residual: after the landed lens-budget correction, inspect the fine-gather hand-over
  around 8 px and highlight-sprite coin chains on bright rims; shader work belongs with 8.4, not baseline capture.
- [ ] **Shared Extra Calm quality edge:** carry Spectrum's demonstrated tiny alternating-input latch cycle into the
  separately authorized 8.19 mechanism review. Extra Calm is optional/default-off and the shared implementation is
  unchanged. The port has no identified wiring blocker, but increasing Calm is not guaranteed to reduce every final
  motion metric. Preserve the retained counterexample; do not retune Bubble/EB or solid-bar hysteresis under this item.

## 8.10 Quality controls

- [ ] **8.10 3D Quality architecture + granular user controls** (operator 29 Nov / expanded 4 Dec). Keep the General
  -> family -> mode High/Balanced/Performance/KAK inheritance and split the budget tier from individually useful
  quality mechanisms. Binding design and implementation order: `Docs/Future_Work/Scene3D_Quality_Architecture.md`
  (Render Method: its section 6).
  - [ ] **8.10a God-struct avoidance first.** Inventory every `Scene3DDetail` field and consumer, keep today's
    pictures, add one typed quality-feature registry/resolver (`scene3d_quality.py` stays the tier authority; mode
    descriptors declare supported feature IDs); no ever-growing dataclass, no per-mode Settings builders.
  - [ ] **8.10b Descriptor-driven 3D Quality UI.** Per active 3D mode its Detail row plus only the controls it has
    admitted, each with its effective `Now:` reason; presentation quality, never preset or Studio values.
  - [ ] **8.10c One Render Method path; Native/MSAA first.** `Auto / Native / NVIDIA DLSS / AMD FSR`, only admitted
    methods, one subordinate row each (Native: Anti-aliasing Auto / Off / 2x / 4x MSAA); never Native MSAA and temporal
    reconstruction at once; exact old Auto behaviour preserved before any default change.
    - [~] 2x is the visualizers' most (the operator, 8 Dec: "even just going to 2x MSAA maximum would be a gain if
      nothing breaks"; rule: `Docs/Future_Work/Native_Core_P3_Decisions.md` D14 point 7's amendment):
      `scene3d.SCENE_SAMPLES_MAX` 2, enforced by `scene_samples`; High's `overlay_samples` 2 (EB, Neon Lake, Sphere);
      Waveform's fixed 2; Extruded Spectrum's Smooth Edges the tier's count on, single-sampled off. Transitions keep
      their Antialiasing choice. Whole frame at 4K Vulkan: EB 7.30 -> 7.01 ms, Neon Lake 3.11 -> 2.76, Waveform 3.59 ->
      3.22, Extruded Spectrum 0.186 -> 0.102, Sphere 0.229 -> 0.203 (relative figures; evidence
      `visualizers/msaa_2x_vs_4x/20261208`). Stores re-baselined with this reason
      (`visualizers/*/store/20261208_msaa2x*`). Decisions: not TAA (motion vectors for every procedural surface,
      ghosting on beat-driven flashes, history breaks the deterministic stores; temporal AA belongs to DLSS/FSR's
      admitted modes); not SMAA as a default (an added pass that softens stars, sparks and distant bubbles and shimmers
      in motion). Neon Lake's stair-steps are its ray-marched surface, which no MSAA count touches: analytic (fwidth)
      antialiasing there, inside 8.3.
  - [ ] **8.10d VRS user-controllable only after renderer admission under 8.9:** per admitted mode `Auto / Off / On`
    (On is the mode's accepted recipe, never blanket 2x2; Auto: High Off, the other tiers On); the stored choice is kept
    and an unavailable reason shown on OpenGL or unsupported hardware; never an OpenGL VRS twin.
  - [ ] **8.10e Later quality controls** (reflection, shadow, atmosphere, soft-layer resolution, surface quality) use
    the same registry only when they matter. Frame Generation is not part of it; 3D Transitions gain no DLSS/FSR
    controls without a measured problem and operator approval; mesh shaders, subgroups, raw Vulkan and the like are
    never user controls.

## 8.3 Neon Lake

- [ ] 8.3 Neon Lake's scene run (seven passes into one 4x MSAA 4K target with three colour outputs and depth): the
  surface is 3.78 ms a frame at 4K expanded and boost clocks (7 Dec attribution above; 6.60 in the 29 Nov survey). Split
  it, then drop what no pixel needs (unused outputs, samples where no edge needs them, resolve cost). Its draw rate is
  89.6 a second at idle (63 on 29 Nov); under load it goes with 8.W (c).
  - [ ] Round 2 (a successor from the journal): the reflected sky is a function of direction, so
    evaluate it once a frame into a direction-parameterised sky map the glass and water sample (and the sky background
    pass where it matches), instead of per fragment. Neon Lake is one of the last three ports: matching within reason is
    the lead's call (stills at full resolution against before, crops of glass, water, horizon). Then the water shine the
    same way if it shares the sky. Cost per frame only; cadence untouched.

## 8.4 Extruded Bubble

- [ ] 8.4 Extruded Bubble: its GPU load is no longer a concern (operator, 7 Dec: "EB and Bubble no longer use that many
  resources"). Left: the fused near-lens fade defect below and the near-defocus residual above.
  - [ ] Defect (operator, 30 Nov, Vulkan, E1's D1 run): a bubble near the lens should blur and fade out, but when it has
    fused with another only part of the fusion vanished, leaving half a fused formation cut off (the cluster shader
    faded and blurred each member by its own lens factor while the fragment blended the members by the union's
    smooth-min weights). Operator, 8 Dec: formations never unfuse, so pops and lifetime are shared.
    - [~] Built 8 Dec: render, one lens factor (members' least) and one lens circle (members' largest) for the whole
      formation (`CLUSTER` in `gl_programs/extruded_bubble_program.py`, packs rebaked by `tools/eb_native_shaders.py`);
      logic (`extruded_bubble_simulation.py`): a member that starts to pop or to leave takes every member with it at the
      same step, a leaving formation's members fading in proportion. Fade-in differences stay blended by the weights.
      Stills `visualizers/extruded_bubble/near_lens_fusion/20261208_formation_stills`; tests
      `test_a_formation_pops_and_retires_as_one` and the prune test; EB's L and P re-baselined with this reason.
      Unaccepted: the operator's look; OpenGL still to check.

## Proof and conditional quality work

- [ ] 8.7 Tools the boxes need: reuse the completed resource/player mappings and selected native readiness; remaining
  mode-specific admission is still required before claiming all-nine-mode accepted stream cost
  (`tools/visualizer_replay/native_stream_cost.py`: offscreen per-pass cost on both APIs). The usage log records the GPU
  clock; a per-pass split inside one Vulkan target's run; the card backdrop's GPU time reaches the timer readout.
  - [ ] The exact-optimisation proof on Vulkan : `owner_render_parity --native --api vulkan`
    refuses; native before/after pixel hashes on Vulkan offscreen, the OpenGL path's code and storage reused.
- [ ] 8.8 Once a mode's boxes pass: its full reactivity check (the store compare against stored hashes), once (guide
      1.1).
- [ ] 8.9 Lossy levers last, each with stills for the operator. **First Vulkan-specific candidate: Variable Rate Shading
  (VRS)**, after exact attachment/pass waste is removed and before temporal upscaling or blanket scene render-scaling.
  Follow `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6 exactly: start with one measured smooth
  expensive pass at 1x1 vs 2x2, query the legal rate for that target's MSAA count, and never blanket coarse-shade
  lines/dots/particles/silhouettes/UI. Image-based VRS is phase two only if the simple per-draw A/B wins. The renderer
  experiment may prove a mode before 8.10's UI work finishes, but **no VRS persistence/Settings row is added until
  8.10a/b's quality-feature architecture exists**; accepted modes then enter through 8.10d. The same research section
  owns the exact attachment load/store/resolve audit (folded into 8.0/8.3/8.4) and keeps subgroup operations
  consumer-specific until a compute/mesh kernel profiles as a real reduction/scan/compaction bottleneck. After VRS: the
  heavy scenes below full 4K when expanded (N4.f2's reduced-resolution layers), fewer samples, then separately admitted
  temporal upscaling where a mode's content passes its fidelity/latency bar.
