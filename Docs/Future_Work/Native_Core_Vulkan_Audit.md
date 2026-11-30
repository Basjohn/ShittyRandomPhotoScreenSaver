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

The gap the operator sees is elsewhere. The real saver, invisible on Display 1 on Vulkan, measured 40 % (4.5 ms,
survey of 29 Nov), the same as offscreen. Visible, it measures 78-86 % (operator 30 Nov; E1's clean samples). The
visible Python OpenGL saver measures 32-45 %, which matches Python offscreen. So about **4 ms a frame (~40 points at
90 Hz) appears only when the Vulkan saver is visible**. It is outside the mode's command buffer, and E1 showed it is
not the present blit.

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

### 1. The visible-only Vulkan extra: ~4 ms a frame (~40 points). Priority 1, confidence medium.

- **Measured.**

  | Run | Vulkan EB | Python GL EB |
  |---|---|---|
  | Visible, operator 30 Nov | 78.0 % (one clean 15 s sample) | 32-45 % (eight samples) |
  | Visible, E1 clean samples | 85.8 % at 2761 MHz | — |
  | Invisible real saver (survey) | 39.95 % = 4.50 ms per frame | — |
  | Offscreen, this audit | 40.6-41.3 % = 4.5-4.6 ms | 5.5 ms per frame |

  Python offscreen at 5.5 ms per frame is 43-50 % at 90 Hz, so Python's visible figure matches offscreen. Vulkan's
  invisible and offscreen figures match each other, while visible Vulkan is about 2x.
- **Reward.** Up to ~4 ms per frame and ~40 points at 4K, if the extra is removable. Not yet exact or lossy: its owner
  is unknown.
- **Owner.** Not the Extruded Bubble program. What remains is the visible window's path on Vulkan: the swapchain
  image Qt renders into and what the driver and DWM do with it while it is composed.
  - The window is 3840x2162 at y=-3 (`[QUICK_NATIVE_GEOMETRY] overscan top=3`), so it is never Independent Flip on
    either API.
  - E1 moved it from "Blt | RedirectedBlt" to "RedirectedFlip" and the share did not change.
  - The CORE RULE forbids changing the swap interval and present mode, so a fix must lower the cost per frame inside
    that path, not change cadence.
- **Proof needed (cannot be measured offscreen).**
  - Measured by me: the native mode's own work is equal visible or not, because the invisible saver and the offscreen
    item agree.
  - For the lead, one visible and one invisible Vulkan run on Display 1, back to back, same profile and take:
    - `visualizer_live_check.py --gpu-units` for the surface and Quick timers, plus the per-process share;
    - a `wpr -start GPU` ETL across both runs (`wpr.exe` is the only GPU tracer installed; open it where WPA or
      GPUView is). The per-process DMA packet time per frame is what names the owner.
  - Before treating 78 % as the figure: the operator's Vulkan EB evidence is a single 15 s sample. Take at least 4
    clean samples per API.
- **Relations.**
  - 8.0 round 2 (a): "the time outside the timed command buffer". This is that item, now sized at ~4 ms for Extruded
    Bubble.
  - 8.4: confirms that the canary's 85.8 % is real, but most of it is not the mode's passes.
  - Research doc: E1 retired as a fix (done). E4 (window styles, PresentMon mode) and E5 (D3D11 ceiling) become the
    next diagnostics, after the WPR trace. E3 stays parked.

### 2. GPU timestamps under contention read ~2x high (methodology). Priority 2, confidence high.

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

### 3. The core is ~0.5 ms dearer than Python at the same scene (core design, both APIs). Priority 3, confidence medium.

- **Measured.**

  | Size | Native Vulkan | Native OpenGL | Python OpenGL |
  |---|---|---|---|
  | 2560x1408, same radii | 3.3-3.6 ms | 3.5 ms | 2.8 ms |
  | 4K | 4.5 ms (smaller radii) | — | 5.5 ms (its own larger radii) |

  So the native cost is at parity at worst. It is not Vulkan-specific: native OpenGL and Vulkan agree within noise.
- **Reward.** ~0.5 ms at the card, ~0.7-1 ms scaled to 4K (~5-9 points). Mostly exact; see 3a.
- **Owner.** The causes below, from the parity table. Each one names its owner.

#### 3a. Redundant MSAA resolves of the scene target: 3 of 6 a frame. Exact.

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

#### 3b. Vulkan clears scene targets by a draw (rule B) and every run LOADs and STOREs. Exact, reward ~0.

- **Measured.** The run that holds the clear draw (backdrop) costs the same on both backends: OpenGL 1.287 ms with
  glClear, Vulkan 1.292 ms with a draw at 4K; 0.287 against 0.292 ms at the card. The clear draw costs at most a few
  hundredths of a ms.
- **Owner.** `scene_targets.cpp` ~1235 (Preserve flags) and `mode_content.cpp` ~8337 (`passClears`, OpenGL only).
  Extending N5.2h's `clearingTarget` to Vulkan (loadOp CLEAR on the first run) is exact but buys ~0.
- **Priority.** Backlog. This retires "Vulkan load/store and clears" as a cause of the gap.

#### 3c. The capture is a resolve plus a copy draw, where Python uses one sample-reading draw. Exact, ~0.05 ms.

- **Measured.** The background unit is 0.06 ms at 4K. It goes with 3a (the run 1 colour resolve).
- **Owner.** `mode_content.cpp` ~8195 and the capture bindings at ~6214.
- **Priority.** Backlog.

#### 3d. shells ~3 ms, independent of size. Unattributed, the largest unit.

- **Measured.** 3.08 ms at the card and 2.90 ms at 4K on Vulkan; 4.26 and 3.08 ms on OpenGL. These are inflated
  units: the true figure is about half.
- **Not fill-bound.** The fragments scale 2.25x and the time does not, so the time is instance or vertex work, or
  misattributed from the capture just before it.
- **Python's figure is unknown.** `eb_gpu_stage_cost.py`'s skips time Python's stages whole-frame, but its preset path
  must not be used, and it was not adapted here.
- **Owner.** `rendering/native/extruded_bubble_program.py` `transparent("shells", ...)`, `eb_shells.*`, and the GLASS
  run in `mode_content.cpp`.
- **Next.** An Nsight Graphics GPU Trace or RenderDoc capture: per-draw time, vertex against pixel throughput. Neither
  is installed. Leave it until 1 and 3a are measured.
- **Relations.** 8.4's "shells 3.44 ms" is this unit. 8.9 (lossy per-pixel cuts) does not apply while it is not
  fill-bound.

### 4. Harness-only and misattribution notes (no product reward)

- **probe_prefilter on native OpenGL is 1.74 ms; on Vulkan it is 0.28-0.86 ms.** The probe is 256 at both sizes.
  This is an OpenGL-only cost in `cube_prefilter.cpp` (copyTexture per level). It does not matter to the Vulkan
  saver. Backlog it if native OpenGL ever ships.
- **blur_x reads 0.63 ms at both sizes, while blur_y reads 0.01-0.02 ms.** blur_x is misattributed. It is not a cost.
- **The native OpenGL hidden host is CPU-bound:** a 13-16 ms CPU frame, at 55-64 Hz. Native OpenGL's ms per frame
  is still comparable through the share, but its rate is not.
- **near_defocus: Vulkan 2.3 ms against OpenGL 3.1 ms at 4K.** QRhi's generateMips blit chain on Vulkan is not a
  penalty.

### 5. Lossy levers, last

- **8.10: 2x MSAA instead of 4x.** It scales the scene run's sample work, 3a's resolves, glass_resolve's per-sample
  pass and the defocus sprites onto SCENE. Lossy: the operator judges the stills of 2x against 4x. Only after 3a.
- **8.9: per-pixel cuts in the backdrop or defocus.** Not justified by these figures. The mode is not over budget
  against Python.

## Links to existing items

| Item | Relation |
|---|---|
| 8.0 | Finding 1 is its round 2 (a) ("outside the timed command buffer"), sized at ~4 ms for Extruded Bubble and visible-only. |
| 8.0 lever (c) (mode straight into Qt's pass) | Bounded small here. The 4K RGBA8 surface and its composite are inside the 4.5 ms offscreen figure that equals the invisible saver's; the surface clear draw is ~0.02 ms (its own note). Decide it on its quantisation merit, not as the gap's fix. |
| 8.0 composite discard A/B (4bbfa34e4) | Included in every native figure here (ABI 53). Its live A/B is still owed and should be read with finding 2's rule. |
| 8.2 Bubble (5.22 ms) | Re-read with finding 2 before root-causing; the figure is a timestamp under load. |
| 8.3 Neon Lake (6.60 ms) | Finding 2 (re-read); 3a likely applies (one 4x MSAA target, several runs). |
| 8.4 Extruded Bubble | Confirmed: the 85.8 % is real. Replaced: its cause is finding 1, not the mode's passes; the passes are at Python parity (finding 3). |
| 8.5 Waveform | Finding 2 (re-read its figures). |
| 8.6 | Folded into 8.0; finding 1 is its mechanism for Extruded Bubble. |
| 8.9 | Lossy cuts not justified by these figures (section 5). |
| 8.10 MSAA | After 3a (exact first); resolve cost scales with samples. |
| Research doc E1 | Retired as a cause, done 30 Nov; consistent with finding 1. |
| Research doc E2, E4 | Diagnostics for finding 1, after the WPR trace. |
| Research doc E3 | Parked; nothing here argues for it. |
| Research doc E5 | The D3D11 ceiling for finding 1; still diagnostic. |
| Research doc traps table | Add finding 2: timestamps under contention. |

## What could not be measured

- **The visible run.** Visible runs and Display 0 are barred to this audit, so finding 1's owner is open. The lead's
  run is specified under finding 1.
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
- **3a's patch is specified, not written.** The audit had no build. The change runs through the record loop's run
  selection (8000 lines, Vulkan layout tracking per run), and its reward (≤ ~1 ms) ranks below finding 1. It should
  be written by an agent that builds it on GitHub and proves it with `native_stream_player --against` in the same
  round.
