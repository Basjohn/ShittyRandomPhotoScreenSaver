# Native Core and Vulkan Audit (30 Nov 2026)

Plan items: Current_Plan.md 8.4 (Extruded Bubble, the canary) and 8.0 (the broad per-frame fault). The question:
why does Extruded Bubble expanded at 4K hold the GPU at 69-88 % on Vulkan (the native core) but 32-58 % on OpenGL
(the Python renderer) on the operator's machine, and is the fault Vulkan's or the core's design.

Evidence: `.artifacts/evidence/performance/native_audit/` in the audit's worktree (agent-ae00d0a4591115061; the lead
copies it to the main checkout). The full triage table, the per-unit medians, and the pass-by-pass parity table are in
`20261130_summary/triage_and_parity.md`. The audit's tools are in `20261130_tools/`: `make_deliveries.py`, `native_paced.py`, and
`python_gl_cost.py`.

## Answer in one paragraph

Given the same scene, the native core's frame costs about what the Python renderer's does. At 4K, Vulkan takes 4.5 ms
of GPU per frame, native OpenGL 4.2 ms, and Python OpenGL 5.5 ms. At 2560x1408, Vulkan takes 3.3-3.6 ms, native
OpenGL 3.5 ms, and Python 2.8 ms. All six figures are the process's own 3D engine share at 90 Hz paced, on the
operator's profile, from the recorded take. So the fault is **neither Vulkan-specific nor a 2x design fault in the
mode**. At the same blur radii the core is about 0.5 ms (18 %) dearer than Python, and that excess belongs to the
core's design: native OpenGL pays it too.

The gap the operator sees is smaller than it looked, and it is not about visibility (finding 1, revised 30 Nov). The
operator's Vulkan 69-78 % comes from one window. Its only Extruded Bubble sample is a single 15 s window taken just
after a mode switch, during play and pause clicks. OpenGL's 32-45 % is nine steady samples. In hidden runs on Display 1,
alternated and measured per frame under the same load, the Vulkan saver's window frame costs **about 1.2-1.8 ms more**
than OpenGL's. That extra is roughly the same whether the card is expanded or not, so it is a fixed cost of the
Vulkan window's frame, not the mode's work. The Vulkan window also renders 10-25 % fewer frames under load. Being
visible adds about 1.2 ms a frame on top (the lead's takes). The old "4 ms only when visible" came from converting
percentages to ms at 90 Hz, which hidden and loaded windows do not reach.

Separately, every GPU timestamp taken while another process uses the GPU reads about 2x high. This applies to the
survey's 6.69 ms surface and to 8.4's pass ms.

## Method

- **Scene.** Extruded Bubble with the operator's Dashboard profile:
  - Custom preset, `preset_extruded_bubble=10`, read from `%APPDATA%\SRPSS_Dashboard\settings_v2.json`.
  - 3D Detail High: 4x MSAA, probe 256.
  - The recorded take `anything_mixed2`, inputs ~400-880. Presets were not used.
- **Native.** A delivery stream from `native_record_identity.run(native_only=True, deliveries=...)` with the operator's
  section patched into `owner_render_parity.section_settings`.
  - The expanded card is 2561x1409 device pixels (1707x939 logical at dpr 1.5). The extent patch would not lift it.
  - The "4k" figures are `native_stream_cost.rescale`: item 3840x2112, shafts at half size, and the delivered card's
    blur radii. The true 4K card's radii are 1.5x larger. The gather keeps its tap count, by choosing a read level,
    so the change is mostly in the sprites.
- **Python.** `replay_clip` snapshots of the same take, with the same settings resolved by
  `resolve_visualizer_activation_payload`, `scene3d_detail` High, drawn by `QuickVisualizerRenderHost` into an
  offscreen FBO.
- **Measures.**
  - The primary measure is the own-process PDH 3D share at 90 Hz paced: the saver's own `gpu_busy_pct` collector.
  - The control is whole-frame timestamps.
  - Each figure was run two or three times, round robin across renderers.
  - GPU clock 2760-2775 MHz P0 in every run.
- **Load.** Another worktree's pytest held the 3D engine at 66-85 % throughout. That is what exposed finding 2.
- **No visible window, no Display 0, nothing downloaded or installed.**

## Findings, ranked by measured ms per frame and confidence

GPU % at 4K below is per 90 Hz frame: 1 ms is 9 points.

Scope tags (30 Nov, the operator: Extruded Bubble is only the canary): **[all modes]** is measured or holds beyond
Extruded Bubble; **[EB-only]** is measured on Extruded Bubble alone, or is its own pass structure.

### 1. [all modes] The Vulkan window's per-frame extra: ~0.7-1.8 ms a frame. Priority 1, confidence medium (revised 30 Nov).

The first version of this finding ("~4 ms a frame, visible only") is withdrawn. Its percent-to-ms conversion assumed
90 Hz, but a hidden or loaded window renders well below 90 Hz. The lead's visible/hidden A/B (+5 points, not +40) and
the operator's logs below replace it. Evidence:
- `.artifacts/evidence/performance/native_audit/20261130_finding1_revised/takes.txt` (every number below);
- the takes `.artifacts/evidence/display/d1_run/20261130_vkgl_0{0..6}_*`, in the audit worktree;
- the analysis tools `20261130_tools/{take,per_screen,hud_stats}.py`.

- **Not a second window.** Both operator runs had one window, on screen 1:
  - the logs say `[DISPLAY] Skipping display for screen 0 due to show_on_monitors` and `Created 1 Quick display units`;
  - the profile's `show_on_monitors` is Display 1 only;
  - the frame trace and the PERF HUD record screen 1 only.

  Nothing ran on Display 0, so no Display 0 reproduction was needed, and `--with-hidden-display` was not used.
- **What the operator's samples covered (per screen: screen 1 only).**

  | | Vulkan run (01:28) | OpenGL run (01:29-01:31) |
  |---|---|---|
  | Usage samples | 69.3 %: startup, the 1.3 s crossfade, then waveform_ribbon until the 01:28:17 switch. 78.0 %: 01:28:19-34, the only Extruded Bubble sample. | 9 samples, 32.0-45.1 %, median 39.0, steady Extruded Bubble |
  | Interaction in the EB window | Mode switch 2 s before it, play 01:28:21, pause 01:28:30, teardown 01:28:36 | One play edge (01:29:21); no switch before 01:31:23 |
  | Frame rate (HUD, EB seconds) | 104.1 Quick fps, 89.5 visualizer draws: 14.6 extra Quick frames/s around the clicks and the switch | 96.9 Quick fps, 95.4 draws: 1.5 extra/s |
  | Per frame | 7.5 ms per Quick frame (8.7 per draw) | 4.2 ms |
  | Background layer and transitions | One native crossfade at start (~200 `NATIVE_TRANSITION_TICK`), no rotation (140 s timer, 45 s session), no background render events | The same (128 s session) |
  | Renders when nothing changes | Yes: 90 draws/s after the pause (01:28:30-35), at the Visualizer's cadence | Yes, the same |

  Rendering while paused is the Visualizer's 90 Hz cadence, and the extra Quick frames come from input. Both are how
  often the window renders, so under the CORE RULE they are reported here and not changed. Neither differs between
  the APIs enough to explain the gap.
- **Reproduced hidden on Display 1, alternated with the other API, recorded take** (`d1_run --hidden`, the Dashboard
  profile copy, Extruded Bubble, the Usu wallpaper, 100 s, the ABI 54 build). Another process held the 3D engine at
  48-54 % throughout. ms per frame is the 3D share × 1000 / the take's own Quick frame rate.

  | Take | Vulkan | OpenGL (Python route) |
  |---|---|---|
  | Expanded, take 1 | 42.7 % at 56.8 fps = 7.5 ms | 41.0 % at 78.5 fps = 5.2 ms |
  | Expanded, take 2 | 34.0 % at 55.0 fps = 6.2 ms | 35.0 % at 67.6 fps = 5.2 ms |
  | Expanded, take 3 (`--gpu-pass-timing`) | 39.7 % at 62.3 fps = 6.4 ms | — |
  | Card, not expanded | 19.8 % at 72.7 fps = 2.7 ms | 10.9 % at 82.1 fps = 1.3 ms |
  | Lead, expanded, hidden / visible | 36.9-40.8 % at 62-67 fps = 6.0-6.1 ms / 44.5-45.9 % at 60-64 fps = 7.2-7.4 ms | — |

  - Vulkan's window frame costs +1.0-2.3 ms expanded and +1.4 ms at card size. OpenGL's grows 1.3 to 5.2 ms with the
    item, so the Vulkan extra is roughly fixed per window frame, not the mode's work. Offscreen the item is at parity
    (4.5 ms against 5.5 ms Python).
  - Under the same load the Vulkan window delivers 10-25 % fewer frames, all within the Visualizer's ~89 Hz of
    updates.
  - Visible costs about 1.2 ms a frame more than hidden (the lead's takes). That is real but secondary.
  - The lead's 36-52 % were at 60-67 fps. At the operator's steady 90 fps the same frames would read about 50-60 %.
- **Expected steady gap at idle.** About 1.2-1.8 ms per frame, about 11-16 points at 90 Hz, plus about 1.2 ms when
  visible. That puts Vulkan at roughly 50-60 % against OpenGL's 39 %. The 78 % is that, plus a sample taken during a
  mode switch with clicks and 16 % more Quick frames. Confirm with at least 4 steady samples per API on an idle GPU,
  with no input during them.
- **A light mode too [all modes].** One hidden pair on Spectrum (expanded, same flags, alternated, takes
  `20261130_vkgl_07_vk_spectrum` / `_08_gl_spectrum`), both at the Visualizer's 89.8-89.9 fps:

  | Spectrum | Vulkan | OpenGL (Python route) |
  |---|---|---|
  | 3D share, steady | 7.0 % (6.2-7.2) | 0.4 % (0.4-0.8) |
  | ms per frame | 0.78 ms | 0.04 ms (near the counter's floor) |

  So the Vulkan window pays ~0.7 ms a frame more even when the mode costs almost nothing, against +1.4 ms at EB's card
  and +1.0-2.3 ms expanded. The extra is not one fixed number: a floor of ~0.7 ms on every Vulkan window frame, and it
  grows with the item (EB's larger surface, or EB's own work). One pair only; read it as a floor, not a size.
- **Owner: not yet named.** It is a per-frame cost of the Vulkan window. It is not the mode's passes, not
  multisampling (the window format has none), and not a second window or a background transition.
  - The GPU timer gave only the item's `surface` figure (14.6 ms median under the load, ~2x high, finding 2). The
    window's QRhi has no timestamps, so no `frame` figure was recorded, and the whole window frame cannot be split by
    timer yet.
  - **WPR needs elevation.** `wpr -start GPU -filemode` from this (unelevated) session fails with `0xc5585011`
    ("Failed to enable the policy to profile system performance"). Not worked around; WPR was left not recording.
- **The CPU sync-to-render phase, split (30 Nov) [EB-only: it is EB's record, not a Vulkan window cost].** The 4.3 ms
  against 1.65 ms was not like for like. Per Quick cycle, medians from the frame trace (events 48-54, 84/85, 6; tool
  `20261130_tools/cycle_phases.py`, output `20261130_finding1_revised/cycle_phases.txt`):

  | Stage (render thread) | What runs in it | EB Vulkan expanded | EB OpenGL expanded | Spectrum Vulkan | Spectrum OpenGL |
  |---|---|---|---|---|---|
  | `before_frame_begin -> before_synchronizing` | QRhi `beginFrame`: the frame slot's fence wait and the swapchain acquire (Vulkan) | 0.13-2.07 | 0.04 | 0.06 | 0.03 |
  | `before -> after_synchronizing` | the items' sync (`updatePaintNode`) | 0.22-0.29 | 0.26-0.27 | 0.05 | 0.10 |
  | `after_synchronizing -> before_rendering` | Qt's post-sync step, then **every `beforeRendering` slot connected before the trace's**: the native frame driver is connected in C++ when the window is hosted (`window.py` ~126/136, before `QuickSceneController` connects the trace), so its whole record (background layer, the mode's scene passes, the surface content, resource updates) is in here | **4.38-4.51** | 0.04 | 0.08 | 0.03 |
  | `before_rendering -> before_render_pass` | Qt's renderer prepare (batches, uniform updates) | 0.17-0.24 | 0.11-0.12 | 0.07 | 0.06 |
  | render pass recording | Qt's main pass; the Python route's Visualizer draws here | 0.08-0.09 | **7.9-8.8** | 0.04 | 1.16 |
  | `after_rendering -> swap` | QRhi `endFrame`: submit and present | 0.56-0.72 | 0.73-4.69 | 0.30 | 0.07 |
  | whole cycle 48 -> 54 | | 6.9-8.5 | 8.6-9.4 | 0.31 | 1.40 |

  - The 4.3 ms is the native EB record on the render thread (its own `stage_record_ns` counter would size it; the
    window takes do not log it). On the Python route the same mode's draw sits in the pass instead, so the phase reads
    0.04 ms there. The operator's 1.65 ms is the same phase on a different mix.
  - The Vulkan render thread is not the dearer one: its whole cycle is 6.9-8.5 ms against OpenGL's 8.6-9.4 ms for EB,
    and 0.31 ms against 1.40 ms for Spectrum. QRhi `beginFrame`/`endFrame`, the acquire and the sync are each under
    ~0.7 ms except the fence wait (2.0-2.2 ms in some takes, the CPU waiting on the GPU, a symptom, not a cost).
  - So the Vulkan extra is GPU time, not render-thread CPU: it is not in the calls the brief listed on the CPU side.
    The lead's visible and hidden takes split identically (`visab_00`/`_01`: 4.45 against 4.38 ms).
- **The core's Vulkan-only draw rules B and C as suspects (30 Nov): they do not line up with the window extra.**
  - *Why they exist* (`a137e1087`, N2.2, 13 Nov; `Native_Core_N06_N07_Qt_Facts.md` section I; Qt 6.12.0 QRhi defects
    found under synchronisation validation):
    - Rule B: QRhi gives a non-preserving offscreen render pass an UNDEFINED initial layout and no external
      dependency, a write-after-write hazard between frames. So every core target keeps its contents
      (`PreserveColorContents`), and one that must be cleared is cleared by its first draw.
    - Rule C: QRhi's tracker makes a preserved image visible to the pass's write only, not to its load. So on Vulkan
      the core records the transition to COLOR_ATTACHMENT_OPTIMAL itself, with read and write in the second scope,
      inside `beginExternal`/`endExternal`. Extended later to depth (N3.1, D14 point 5), and to the multisampled
      resolves (audit 2, H1: QRhi's resolve attachment is UNDEFINED with no external dependency, so that prime runs
      at every run).
  - *Blocks and clearing draws a frame (code read; no counter exists for external blocks).*

    | | Spectrum [light mode] | Extruded Bubble |
    |---|---|---|
    | External blocks (Vulkan only) | 1: the surface's rule C prime (`surfaces.cpp` ~300; Qt Quick sampled the surface last frame) | ~8-12: that one, the scene runs' primes (the resolve prime at each of 3 runs, colour and depth where sampled), the capture's, the defocus run's and the post stages' level primes |
    | Full-target clearing draws | 1 (`spectrum.cpp` ~834), on both APIs: not a Vulkan-only cost | ~2-4 (surface and scene or transparency targets' first runs), Vulkan only |
    | Native background layer at rest | 0 (the frame driver records nothing at rest) | 0 |

  - *Measured against them, with what is already on disk (no new build):*
    - Offscreen, the same EB record with all its blocks and clearing draws costs 4.5 ms on Vulkan against 4.2 ms on
      native OpenGL, which has none (finding 3). Rules B and C together are at most ~0.3 ms of an EB frame.
    - 3a's resolve-free run also skipped that run's resolve prime block: one block and its barriers fewer each frame,
      and no measurable gain on Vulkan (3a's result).
    - 3b: the clear draw costs the same as OpenGL's glClear (1.292 against 1.287 ms).
    - Spectrum has one block and one (both-API) clear draw a frame, yet pays the ~0.7 ms floor. Its whole Vulkan
      render-thread cycle is 0.31 ms, so the per-block CPU flush is not the cost either.
    - The offscreen host runs the same rules and is at parity; the extra appears only on a window. The cost is in
      what the window does around the core's record, not in the record's blocks.
  - *Blocks against barriers.* Not separable without a build. The existing controls that drop primes
    (`scene_resolve_prime_control`, `scene_depth_prime_control`) remove the block and its barriers together, and the
    one that adds empty blocks (`flush_defocus_*`) is OpenGL only. If it is ever wanted, a Vulkan control "N empty
    external blocks per record" against "the same barriers batched in one block" splits them in one paced A/B.
  - *So no rules B/C fix is written.* The bounded options, kept for the backlog, each leave the raw-Vulkan escape
    hatch exactly as it is (the operator's constraint: future features stand on `beginExternal`/`endExternal`):
    - Fewer blocks a record: gather the record's primes into the first block it opens. Reward ≤ ~0.3 ms on EB, ~0 on a
      light mode. Risk: a prime must still precede the pass that loads it, and a capture or sample between runs
      changes the layout again, so only the primes known at the record's start can move.
    - Skip the redundant ones: `primeForLoad` already returns at COLOR_ATTACHMENT_OPTIMAL by QRhi's account; the
      resolve prime cannot be dropped that way, because its hazard is the missing dependency, not the layout.
    - Clear in the pass on Vulkan where nothing reads the old contents: reward ~0 (3b), and it reopens rule B's
      hazard unless a prime barrier is recorded anyway.
- **Next, exact.**
  - Split one Vulkan window frame by GPU work: a `wpr -start GPU` ETL over a hidden Display 1 Vulkan Spectrum take
    (the floor case), with an OpenGL take beside it. **It needs an elevated prompt: the lead or the operator runs
    `wpr -start GPU -filemode`, the take, then `wpr -stop <file>.etl`**; the per-packet time names what the window
    draws besides the item: the wallpaper and background layer at 4K, the widgets, the composite, and the present.
  - Alternatively, a window QRhi created with timestamps, so the timer's `frame` figure exists. That is a diagnostic
    change, not a cadence one.
- **Reward.** Up to ~0.7 ms a frame on every mode (~6 points at 4K, 90 Hz), ~1.2-1.8 ms on EB, if removable. It is
  lossless: nothing about how often the window renders changes.
- **Relations.**
  - 8.0 round 2 (a), "the time outside the timed command buffer": this is that item, re-sized at ~1.2-1.8 ms.
  - 8.4: the canary's 85.8 % and 78 % were taken during interaction or right after a switch; most of the steady gap is
    this fixed window cost.
  - Research doc: E1 stays retired. E4 and E5 are diagnostics after the WPR split.

### 2. [all modes] GPU timestamps under contention read ~2x high (methodology). Priority 2, confidence high.

- **Measured, on the same frames.**

  | Renderer | Timestamps | Own-process engine time |
  |---|---|---|
  | Native Vulkan | 9.15-9.57 ms | 4.5-4.6 ms |
  | Native OpenGL | 12.59 ms | 4.2 ms |
  | Python GL (GL_TIME_ELAPSED) | 13.1-14.3 ms | 5.5 ms |

  The Python render call's CPU submit is only 3.4-4.3 ms, so the elapsed time is not CPU gaps. It is the other
  process's work time-sliced into the measured interval.
- **Consequences.**
  - The survey's Extruded Bubble surface figure of 6.69 ms (taken under load, `gpu_util_median` 57 %) overstates the
    mode. Its note "its process counter read below its surface timer", and the +0.9 ms rule built on it, are this
    artefact: the counter was right (39.95 % = 4.50 ms).
  - 8.4's unit ms are inflated by the same factor; their order is roughly kept:
    - shells 3.44, near_defocus 1.13, shafts 0.69 (live);
    - shells 2.9-3.1, near_defocus 2.3-3.1 (offscreen here).
- **Reward.** No ms by itself. It stops fixes being sized against inflated figures.
- **Owner.** The measuring rule in `Docs/Guardrails/Performance_Optimization_Contract.md` and the tools:
  - `tools/visualizer_replay/native_stream_cost.py`
  - `tools/live_check_gpu_units.py`
  - `tools/eb_gpu_stage_cost.py`
  - Recommended rule:
    - On a shared GPU, use the own-process 3D share x frame period at a paced rate as the absolute figure. Whole-frame
      timestamps are then only relative, and only round robin.
    - Timestamps count as absolute only on a quiet GPU: no other process above 1 % on the 3D engine.
- **Relations.** Re-read before root-causing:
  - 8.2 Bubble's 5.22 ms;
  - 8.3 Neon Lake's 6.60 ms;
  - 8.5 Waveform's figures;
  - the survey table's ms for every mode.

### 3. [EB-only] The core is ~0.5 ms dearer than Python at the same scene (core design, both APIs). Priority 3, confidence medium.

- **Measured.**

  | Size | Native Vulkan | Native OpenGL | Python OpenGL |
  |---|---|---|---|
  | 2560x1408, same radii | 3.3-3.6 ms | 3.5 ms | 2.8 ms |
  | 4K | 4.5 ms (smaller radii) | — | 5.5 ms (its own larger radii) |

  So the native cost is at parity at worst. It is not Vulkan-specific: native OpenGL and Vulkan agree within noise.
- **Reward.** ~0.5 ms at the card, ~0.7-1 ms scaled to 4K (~5-9 points). Mostly exact; see 3a.
- **Owner.** The causes below, from the parity table. Each one names its owner.

#### 3a. [EB-only] Redundant MSAA resolves of the scene target: 3 of 6 a frame. Written, measured, REJECTED (30 Nov).

- **Result (30 Nov): rejected, reverted.** Written at ABI 54 (7aa2846d1: the glass_resolve run went resolve-free
  while the near layer draws, 2 of the 3 redundant resolves), built by the lead, and measured by the lead's paced 4K
  EB A/B, alternating, 3 pairs per API (evidence `.artifacts/evidence/performance/native_audit/20261130_3a_ab`; the
  before1/before2 outputs are in main's `.artifacts`):

  | | Fix on (busy %) | Control `scene_resolve_every_run` | Per frame |
  |---|---|---|---|
  | OpenGL | 28.21, 28.01, 28.44 (3.13 ms) | 20.59, 20.76, 20.42 (2.29 ms) | **+0.85 ms dearer**, all three pairs |
  | Vulkan | 33.4, 32.6, 25.7 | 29.2, 31.4, 26.4 | noisy; -0.07 ms in the quiet third pair: no measurable gain |

  - The path ran: `resolveless_runs` ~2170-2180 of 2186 frames with the fix, 0 under the control.
  - Identity held within the noise floor: after-vs-before1 changed the same frames as before2-vs-before1 (Vulkan
    frames 8-14 in both, 27 OpenGL frames in both, overlapping sets).
  - Reverted on the audit branch (ABI back to 53; the C++, `Spec.md` lines, the loader and
    `tests/test_native_resolveless_runs.py` go).
  - Why OpenGL got dearer is not cheap to explain from the code, so it is not explained here. On QRhi's OpenGL
    backend the change only swaps the run's framebuffer object for one with the same multisampled textures and no
    resolve, which removes that run's `glBlitFramebuffer` resolves; nothing in the record adds GL work. The cost is
    therefore likely the driver's (a multisampled texture attached to a second FBO), unproven and not run.
  - One more reading of the same JSONs: OpenGL's whole-record timestamps did not rise (fix 7.05-7.07 ms in pairs 2-3,
    control 7.12-7.26 ms), so the +0.85 ms is outside the timed record. The first fix-on OpenGL run paced at 75 Hz,
    not 90 (CPU frame 10.2 ms), so its per-frame figure is ~3.8 ms, not 3.13.
  - The estimate (0.3-1.2 ms) was wrong on Vulkan too: the dropped resolves cost nothing measurable there. The
    resolve count is not where EB's time is.
- **What happens.**
  - SCENE (colour and emission RGBA16F, 4x) is resolved by QRhi at every run's `endPass`. It has three runs: backdrop
    plus specks, glass_resolve, and near_defocus onto SCENE.
  - Only run 1's colour (the capture reads it) and the last run's two resolves are read.
  - Python resolves no colour (its composite averages the samples) and resolves the emission once.
- **Cost.** At 4K each redundant attachment resolve reads 4 x 8.1 M x 8 B = 259 MB and writes 65 MB.
  - Estimated saving: 0.1-0.4 ms per attachment, so 0.3-1.2 ms per frame for three of them.
  - Bounded above by the units that include them: backdrop 1.29 ms and glass_resolve 0.81 ms at 4K, which also hold
    the backdrop shader and the per-sample OIT resolve.
- **Owner.**
  - `native/core/src/scene_targets.cpp`, render target creation (~1222, `setResolveTexture` on every multisampled
    colour attachment).
  - `native/core/src/mode_content.cpp`, the scene run's `beginPass` (~8340) and `recordDefocus` (~8000).
- **Patch to build (not written: see the end).**
  - Beside `renderTarget`, make `resolvelessTarget`: the same attachments without resolve textures, and its own
    descriptor from `newCompatibleRenderPassDescriptor`. This is the same pattern as `depthClearTarget` (ABI 49).
    Under Vulkan's single-subpass rule, resolve references do not affect render pass compatibility, so the existing
    pipelines draw into it. OpenGL simply skips the blit.
  - At a run's begin, choose it when three things hold:
    - a later run of the same target follows this record, either a pass on it or a Defocus step onto it that
      `entrySkipped` does not skip;
    - nothing before that run reads the target's resolves: no sampler naming `<target>.<attachment>` other than
      `capture_*`, no capture of it, and no Bloom or Composite sourcing it;
    - the run neither clears nor depth-clears.

    The scan is `recordNearest`'s `needed` / `laterRun` loop (~8091), extended to the average resolves.
  - A negative control `scene_resolve_every_run`, in the pattern of `scene_clear_draw`.
  - Run 1's emission-only waste needs a per-attachment mask variant. Leave it for a second step.
- **Proof.**
  - `native_stream_player --against` gives identical hashes on both APIs. Nothing reads the dropped resolves, so it is
    exact.
  - A `20261130_tools/native_paced.py` A/B gives the ms.
- **Relations.**
  - 8.3 Neon Lake has seven passes into one 4x target with three colour outputs. If its runs split around captures or
    steps, the same rule applies there.
  - 8.10 MSAA: resolve cost scales with the sample count. This exact fix comes before any 2x decision.

#### 3b. [EB-only measured; the rule is every native mode's] Vulkan clears scene targets by a draw (rule B) and every run LOADs and STOREs. Exact, reward ~0.

- **Measured.** The run that holds the clear draw (backdrop) costs the same on both backends: OpenGL 1.287 ms with
  glClear, Vulkan 1.292 ms with a draw at 4K; 0.287 against 0.292 ms at the card. The clear draw costs at most a few
  hundredths of a ms.
- **Owner.** `scene_targets.cpp` ~1235 (Preserve flags) and `mode_content.cpp` ~8337 (`passClears`, OpenGL only).
  Extending N5.2h's `clearingTarget` to Vulkan (loadOp CLEAR on the first run) is exact but buys ~0.
- **Priority.** Backlog. This retires "Vulkan load/store and clears" as a cause of the gap.

#### 3c. [EB-only] The capture is a resolve plus a copy draw, where Python uses one sample-reading draw. Exact, ~0.05 ms.

- **Measured.** The background unit is 0.06 ms at 4K. It was to go with 3a (the run 1 colour resolve); 3a is
  rejected, so it stays backlog.
- **Owner.** `mode_content.cpp` ~8195 and the capture bindings at ~6214.
- **Priority.** Backlog.

#### 3d. [EB-only] shells ~3 ms, independent of size. Unattributed, the largest unit.

- **Measured.** 3.08 ms at the card and 2.90 ms at 4K on Vulkan; 4.26 and 3.08 ms on OpenGL. These are inflated
  units: the true figure is about half.
- **Not fill-bound.** The fragments scale 2.25x and the time does not, so the time is instance or vertex work, or
  misattributed from the capture just before it.
- **Python's figure is unknown.** `eb_gpu_stage_cost.py`'s skips time Python's stages whole-frame, but its preset path
  must not be used, and it was not adapted here.
- **Owner.** `rendering/native/extruded_bubble_program.py` `transparent("shells", ...)`, `eb_shells.*`, and the GLASS
  run in `mode_content.cpp`.
- **Next.** An Nsight Graphics GPU Trace or RenderDoc capture: per-draw time, vertex against pixel throughput. Neither
  is installed. Leave it until 1 is split (3a is measured and rejected).
- **Relations.** 8.4's "shells 3.44 ms" is this unit. 8.9 (lossy per-pixel cuts) does not apply while it is not
  fill-bound.

### 4. [EB-only] Harness-only and misattribution notes (no product reward)

- **probe_prefilter on native OpenGL is 1.74 ms; on Vulkan it is 0.28-0.86 ms.** The probe is 256 at both sizes.
  This is an OpenGL-only cost in `cube_prefilter.cpp` (copyTexture per level). It does not matter to the Vulkan
  saver. Backlog it if native OpenGL ever ships.
- **blur_x reads 0.63 ms at both sizes, while blur_y reads 0.01-0.02 ms.** blur_x is misattributed. It is not a cost.
- **The native OpenGL hidden host is CPU-bound:** a 13-16 ms CPU frame, at 55-64 Hz. Native OpenGL's ms per frame
  is still comparable through the share, but its rate is not.
- **near_defocus: Vulkan 2.3 ms against OpenGL 3.1 ms at 4K.** QRhi's generateMips blit chain on Vulkan is not a
  penalty.

### 5. Lossy levers, last

- **8.10 [EB-only as measured; every 4x mode]: 2x MSAA instead of 4x.** It scales the scene run's sample work,
  glass_resolve's per-sample pass and the defocus sprites onto SCENE. Lossy: the operator judges the stills of 2x
  against 4x. 3a showed the resolves themselves are not where the time is.
- **8.9 [EB-only]: per-pixel cuts in the backdrop or defocus.** Not justified by these figures. The mode is not over budget
  against Python.

## Links to existing items

| Item | Relation |
|---|---|
| 8.0 | Finding 1 is its round 2 (a) ("outside the timed command buffer"), re-sized on 30 Nov: a per-frame GPU cost of the Vulkan window on every mode, ~0.7 ms on Spectrum, ~1.2-1.8 ms on EB, hidden or visible (visible adds ~1.2 ms); not render-thread CPU. Next: an elevated `wpr -start GPU` split. |
| 8.0 lever (c) (mode straight into Qt's pass) | Bounded small here. The 4K RGBA8 surface and its composite are inside the 4.5 ms offscreen figure, and the window's fixed Vulkan extra stays ~1.4 ms with the small card, so the composite is not most of it (finding 1, revised); the surface clear draw is ~0.02 ms (its own note). Decide it on its quantisation merit, not as the gap's fix. |
| 8.0 composite discard A/B (4bbfa34e4) | Included in every native figure here (ABI 53). Its live A/B is still owed and should be read with finding 2's rule. |
| 8.2 Bubble (5.22 ms) | Re-read with finding 2 before root-causing; the figure is a timestamp under load. |
| 8.3 Neon Lake (6.60 ms) | Finding 2 (re-read). 3a was thought to apply (one 4x MSAA target, several runs); 3a is rejected (OpenGL +0.85 ms, Vulkan no gain), so do not port it. |
| 8.4 Extruded Bubble | The 78-86 % figures were taken during a switch or input (finding 1, revised). The steady gap is finding 1's fixed window cost, not the mode's passes, which are at Python parity (finding 3). |
| 8.5 Waveform | Finding 2 (re-read its figures). |
| 8.6 | Folded into 8.0; finding 1 is its mechanism for Extruded Bubble. |
| 8.9 | Lossy cuts not justified by these figures (section 5). |
| 8.10 MSAA | 3a rejected: dropping resolves bought nothing on Vulkan; 2x is a sample-work question only, lossy. |
| Research doc E1 | Retired as a cause, done 30 Nov; consistent with finding 1. |
| Research doc E2, E4 | Diagnostics for finding 1, after the WPR trace. |
| Research doc E3 | Parked; nothing here argues for it. |
| Research doc E5 | The D3D11 ceiling for finding 1; still diagnostic. |
| Research doc traps table | Add finding 2: timestamps under contention. |

## What could not be measured

- **Finding 1's owner.** The lead ran the visible run (+5 points). The hidden Vulkan/OpenGL A/Bs (EB and Spectrum)
  size the window cost, and the CPU phase split rules the render thread out, but splitting the GPU side needs a GPU
  ETL or window timestamps (finding 1, Next). `wpr -start GPU` needs an elevated prompt, which agents do not have.
  The runs had no idle GPU: another process held 48-54 %, and the lead's 3a proof ran beside the Spectrum pair.
- **A true 4K delivery.** The hidden delivery generator caps the expanded card at 2561x1409 device pixels; patching the
  extent, the host bounds and `owner_render_parity.DISPLAY` did not lift it. The 4K native figures therefore use the
  rescale with the card's radii.
- **A quiet GPU.** Another worktree's pytest ran for the whole audit. The own-share figures are robust to it; the
  timestamps are not, which is finding 2.
- **Per-draw GPU data.** No frame capture tool is installed (no Nsight, RenderDoc, PIX, PresentMon, WPA or GPUView;
  `wpr.exe` only). A RenderDoc or Nsight Graphics capture of the Vulkan item would give:
  - per-pass and per-draw time, free of contention;
  - attachment load and store ops and barriers as recorded;
  - the shells' vertex-against-pixel split (3d).
- **3a: written, built, measured and rejected (30 Nov).** See 3a's result: OpenGL +0.85 ms, Vulkan no gain;
  reverted to ABI 53.
