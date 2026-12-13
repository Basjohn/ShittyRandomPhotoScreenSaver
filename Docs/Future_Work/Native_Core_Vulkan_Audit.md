# Native Core and Vulkan Audit (30 Nov 2026)

Plan items: Current_Plan.md 8.4 (Extruded Bubble, the canary) and 8.0 (the broad per-frame fault). The question:
why does Extruded Bubble expanded at 4K hold the GPU at 69-88 % on Vulkan (the native core) but 32-58 % on OpenGL
(the Python renderer) on the operator's machine, and is the fault Vulkan's or the core's design.

Evidence: `.artifacts/evidence/performance/native_audit/` in the audit's worktree (agent-ae00d0a4591115061; the lead
copies it to the main checkout). The full triage table, the per-unit medians, and the pass-by-pass parity table are in
`20261130_summary/triage_and_parity.md`. The audit's tools are in `20261130_tools/`: `make_deliveries.py`,
`native_paced.py`, and `python_gl_cost.py`.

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

## 30 Nov, the operator's session on merged main, 05:38:54-05:42:06 (read this first)

**What it was.** The operator ran a visible session on Vulkan from `logs/evidence_chest/logs61ae337caa.zip`. The
logs give source head 8b73de1c5, so both G6 merges are in: the one-key settings read and the deferred menu rows. It
ran on Display 1 at 4K, with the card expanded until 05:41:33. One lap of double-clicks went Waveform Ribbon,
Spectrum, Oscilloscope, Bubble, Spline Curve, Shockwave Grid, Extruded Bubble and back to Waveform Ribbon. They then
used the card's hover Rotate three or four times. There were no errors, no native faults and no Qt messages, and no
garbage collection took 10 ms or more.

Evidence: `.artifacts/evidence/performance/native_audit/20261130_operator_session_0538/` holds `logs/`, the frame
trace and `stall_map.txt`. The script `20261130_tools/gui_stalls.py <gui_stall_stacks.log>` lists each GUI stall
with its entry point and its leaf frame.

### I1. Frame rate: every mode held 90 except Waveform Ribbon

Every mode drew at 89-90 fps between switches. That includes Extruded Bubble, which held 89.5-90.5 for a minute,
with a steady dt_max of 15-20 ms. Waveform Ribbon alternated in both of its stints: about 10 s at 68-80 draws a
second with the scene at the same rate, then about 8 s at 89-90 draws with the scene at 140-150 frames. That is
G3d's route wait again, and it is unchanged by the merges.

### I2. The mode switch, after the merges

- **The cycle's own GUI block is smaller.** The double-click (`_semantic_double_click_hit_test` →
  `_cycle_quick_visualizer_mode`) now shows as a single 41-50 ms sampler hit per switch. Its leaves are the settings
  normaliser, the canonical default, `SpotifyVisualizerSettings._get` and `get_preset_file_path`: G6 item 1's
  "left at the click", since merged (0a1577f0d: a revisit 4.9 ms offscreen). In the 04:49 session the block was
  ~140 ms.
- **The first frame into the new mode** is still late: 508 ms into Shockwave Grid and 776 ms into Waveform Ribbon,
  against 170 ms into Extruded Bubble and under 110 ms elsewhere. For the 776 ms gap the GUI thread was busy for only
  136 ms of it. So most of the wait is not Python on the GUI thread. This is G6 item 3, unchanged, and still the
  largest visible hitch per switch.
- **Completion** still shows `_announce_expanded_overlay_preset` and `_publish_quick_view_orbit_admission` at 59-65 ms
  gaps (the preset-name read, G6 item 1's remainder).

### I3. New: each hover Rotate outside Edit blocks the GUI thread for 160-180 ms

At 05:41:39, 05:41:45, 05:41:46 and 05:41:50, swap gaps were 161-179 ms, with the GUI thread busy for 113-165 ms of
each. Every one runs `_publish_hover_edit_glyph` → `_route_hover_edit_glyph` →
`_rotate_quick_visualizer_outside_edit` → `_finish_direct_visualizer_session` → `CustomLayoutOwner.save` →
`set_widgets_map`. That path then runs `clear_custom_layout_session` → `set_custom_layout_input_blocked` →
`_apply_input_state` on every widget. Each one logs `Section changed (silent): widgets: {...}` with the whole widgets
section, and `SettingsManager` copies it.

So one Rotate click commits the whole widget map and re-applies every widget's input state on the GUI thread. That is
the same kind of whole-section copy as G6 item 1, at a different owner. It is ranked as G6 item 6.

### I4. Usage on the new fields: the visible GPU load is far above the hidden takes

The `[USAGE]` samples now carry the clock (G6 item 2). On Vulkan, PDH reads right (H1), and `gpu_pdh_3d_system_pct`
was within 1 % of the process's own figure, so the GPU was ours:

| Window (15 s) | Mode | Clock MHz | Process GPU % | All-process 3D % |
| --- | --- | --- | --- | --- |
| 05:39:12-27 | Waveform Ribbon, Spectrum | 885-900 | 52-53 | 52-53 |
| 05:39:42-57 | Spline Curve, Shockwave Grid | 720-2430 | 45-55 | 46-56 |
| 05:40:12 | Shockwave Grid | 2625 | 62 | 63 |
| 05:40:27-41:12 | Extruded Bubble | 2760-2775 | 71-79 | 71-79 |
| 05:41:27-57 | Waveform Ribbon (collapsed from 05:41:33) | 1095-1770 | 35-59 | 36-59 |

The two Extruded Bubble windows are clean. 05:40:27-42 (76.3 %, 2775 MHz) and 05:40:57-41:12 (78.5 %, 2760 MHz)
are both steady `T_idle_last`: no photo transition, no switch, and the HUD at 89-90 scene and 89-90 visualizer fps
throughout. Process and all-process 3D differ by 0.4 points, so the load is ours. On Vulkan, PDH agrees with
nvidia-smi on this machine (H1: 43.8 against 43 %), so the figures are real, though this session had no nvidia-smi
alongside. At 90 fps that is 8.5-8.7 ms of GPU busy per frame, against 4.7-5.0 ms in the controlled hidden 4K
takes: **a visibility-associated delta of ~3.7-4.0 ms a frame, the first GPU question to answer.**

Delivery stayed excellent at that load. Over ~58 s of Extruded Bubble the swap gap's median was 11.12 ms, with at
most one gap over 25 ms outside the switches. Draw-to-swap had a median of 0.27 ms and a maximum of 6.4 ms
(`present_and_swap.txt`). High GPU busy and clean delivery coexist while there is headroom.

**What the delta is, is open.** The hidden takes leave out the whole visible-window path. That covers the swap chain
and its present, Qt Quick scene work that only runs when visible, full-window composition and render targets, and
anything visibility makes the native layer do differently. Steady Extruded Bubble's draw-to-swap is tiny, so nothing
yet says the present itself burns ~4 ms of GPU. The controlled visible-against-hidden pair (E item 3, I5 rank 1)
must separate these: the same mode, settings, display state and clock, with nvidia-smi alongside and the whole-window
frame timer. Diagnosis only: the present path is the CORE RULE's, and nothing changes the swap chain.

### I5. The outside review of I1-I4 (30 Nov), checked, and the ranking it changes

The operator passed on an outside review of this section. Each claim was checked against the session's logs, its
trace and the code, and timed offline where it could be.

- **Agreed, and strengthened in I4:** the two Extruded Bubble windows are clean steady state. The delta is real
  (~3.7-4.0 ms a frame). It is phrased as "the visible-window path", not "the swap chain", until the pair is done.
- **Agreed: Extruded Bubble's delivery** (I4's second paragraph, the trace's figures).
- **Agreed: the Waveform Ribbon switch includes a GUI-thread PNG decode.** The 776 ms first-frame gap's 136 ms of
  GUI time is `NativeRoute._resources_for` → `send` → `waveform_plan.floor_images()`. It decodes the three floor PNGs
  with Pillow (`Image.open` → `convert("RGBA")` → `np.asarray`) and bakes the slope map. Offline, on a quiet
  machine, one call is 114-167 ms for three 1254x1254 maps (25.2 MB of pixels); `tobytes` adds 4 ms. Nothing is
  kept, so every re-entry decodes again. The fix is lossless.
  The other ~640 ms of that gap is not GUI time and is still unattributed. A candidate is the upload of those 25 MB
  with `mips=True`, unverified.
- **Agreed in direction, with a size correction: Shockwave Grid's switch includes a GUI-thread mesh build.** The
  508 ms gap held a 372 ms GUI block. Its one sample, 41 ms in, is in `shockwave_grid_program._resources_of` →
  `send` → `neon_lake_basin_mesh.basin_mesh_vertices` → `quads` (`array.extend`).
  - Timed offline with the operator's own grid ((180, 120) cells, ×√1.1 for Vertices: (189, 126), 416k vertices),
    the build is 48 ms, the float64 to float32 conversion (`upload_bytes`) 37 ms, and the marks 13 ms. That is
    ~100 ms in all on a quiet machine.
  - So the mesh is the largest named part, but not the whole 372 ms. The rest (terrain textures, the heightfield
    normaliser sampled in the cycle at 05:39:48, contention at that moment) is to be timed part by part before the
    fix.
  - The generator is uncached on purpose: the old cache held 22-30 MB of Python float tuples per entry (its
    docstring). A fix must not bring that back.
  - Levers: build float32 directly. Each coordinate is one double rounded once either way, so the bytes are equal,
    and the 37 ms conversion goes. Vectorise the lattice with numpy. If a cache is wanted, keep only the compact
    final bytes, with a tightly bounded key lifetime.
- **Agreed: G2 point 3 was too categorical.** It is corrected in place. The governor explains the high readings on a
  quiet machine and the fall under added load. It does not explain visible Extruded Bubble at 76-79 % at the top
  clock. Read GPU % only with the clock.
- **Agreed: VRAM is healthy.** It follows the mode: Extruded Bubble 2,260.6 MB, falling to 2,029 then 1,036 MB after
  the switch away. No leak.
- **Agreed: the switch fixes worked.** The cycle block is one 41-50 ms hit, against ~140 ms on 29-30 Nov, and the
  blanket menu rebuild is gone. What remains is a set of named owners, each removable on its own.

**The ranking from here** (it supersedes G6's order and E's GPU items; none of these is a cadence or presentation
change):

1. **Visible against hidden 4K Extruded Bubble, a controlled pair** (E item 3). Locate the ~4 ms a frame. Needs
   the displays.
2. **Shockwave Grid's switch-time resource build:** time each part of `_resources_of`'s send, then cut the basin
   mesh (float32 direct, vectorised, no Python-object cache).
3. **Waveform Ribbon's floor assets:** no synchronous PNG decode at each entry. Bake the decoded and derived maps
   once, or decode off the GUI thread before the first frame needs them. No resident 25 MB cache by default.
   Then attribute the gap's non-GUI ~640 ms.
4. **Waveform Ribbon's steady route wait** (G3d): still the only mode that does not hold 90.
5. **The remaining generic activation work** (G6 item 1's remainder). Merged 30 Nov (0a1577f0d): a revisit's
   request 61-65 -> 4.9 ms, the announce 8.5 -> 0.2 ms. Still left: the first visit to each mode after a Settings
   change, ~55 ms (normalisation 37, `from_mapping` 13). To confirm in the next operator session.
6. **The hover Rotate outside Edit** (G6 item 6, I3): 160-180 ms per click. A real bug, not a rendering one.
7. **The cadence tool's `gui_starved` label** (G6 item 4): tooling.

## 30 Nov, the displays-on pass, 05:08-05:19: Vulkan and OpenGL cost the same; Windows' counters under-read OpenGL

This resolves section E item 2 and changes how sections C and E read. Every take was 20 s, hidden on Display 1, with
the Usu wallpaper and the recorded take `anything_mixed2`, the card expanded and the operator's profile. Each take
also ran `nvidia-smi --query-gpu=timestamp,utilization.gpu,clocks.gr --format=csv -lms 200` alongside it (read-only).

Evidence: `.artifacts/evidence/performance/native_audit/20261130_displays_on_confirm/`
- `rows.jsonl`: one row per take.
- `confirm_<mode>_<api>_<tag>_smi.csv`: the 200 ms nvidia-smi samples.
- Per-take folders: `.artifacts/evidence/visualizers/<mode>/live_check/*_confirm_<mode>_<api>_<tag>/`.
- The loop: `20261130_tools/bubble_confirm.py`. `--all` runs the Bubble pairs and then the retakes; `--retakes`
  runs only the retakes.

### H1. Bubble, normal settings: the 2.4x was the counter

Both takes ran at the top clock, so no normalising is needed:

| API | fps | Swap gap median | Process 3D % (PDH) | PDH busy ms a frame | System 3D % (PDH) | **nvidia-smi util median / p90** | Clock MHz | Frame timer median ms |
|---|---|---|---|---|---|---|---|---|
| Vulkan | 89.2 | 11.18 | 43.8 | 4.91 | 44.0 | **43 / 53** | 2775 | 5.04 |
| OpenGL | 87.5 | 11.16 | 19.2 | 2.19 | 19.6 | **43 / 52** | 2775 | 4.90 |

- **The GPU did the same work on both APIs.** nvidia-smi shows 43 % utilisation at the same 2775 MHz on both, and
  the whole-window frame timers agree (5.04 against 4.90 ms).
- **The 2.4x lives only in Windows' PDH "GPU Engine" counters.** On OpenGL they report less than half the GPU time
  the driver reports. The system-wide 3D counter shows the same gap (19.6 against 44.0 %), so this is not about
  which process the counter scopes. The likeliest cause is NVIDIA's OpenGL submitting through engine types the
  "3D" counters do not sum. That is unproven, and not worth proving.
- On Vulkan the PDH figure matches nvidia-smi (43.8 against 43 %). **So Vulkan's reading is the honest one.**
- This is section E item 2's candidate 2. Candidate 1 (Vulkan-specific uniform reads) is ruled out as a cross-API
  difference.

### H2. Bubble with its trail and ghost off: the trail loop is Bubble's cost on both APIs

| API | fps | Process 3D % | PDH busy ms | nvidia-smi util median | Clock MHz | Frame timer median ms |
|---|---|---|---|---|---|---|
| Vulkan | 89.6 | 35.3 | 3.94 | 19 | 660 | 3.59 |
| OpenGL | 89.9 | 29.5 | 3.29 | 28 | 960 | 3.04 |

The governor dropped the clock from 2775 to 660-960 MHz once the trail was off, so the work fell a long way. As a
linear guide only: Vulkan's 3.59 ms at 660 MHz is about 0.85 ms at 2775 MHz, and OpenGL's 3.04 ms at 960 MHz is about
1.05 ms. That compares with ~5 ms with the trail on. **The wake trail's 576-entry loop in `bubble.frag` (`:325-417`)
is roughly 80 % of Bubble's frame on both APIs.** The lever named in E item 2 still stands, now for both APIs:
cull bubbles per tile or per bounding region before the fragment loop, or move the block to a storage buffer. It
goes to the 8.2 Bubble successor. A lossless change keeps stills parity, and any visual change needs the operator's
approval.

### H3. The retakes: every API pair agrees, but the display changed under the run

| Mode | API | fps | Swap gap median | PDH busy ms | nvidia-smi util median | smi clock MHz | Frame timer median ms |
|---|---|---|---|---|---|---|---|
| Waveform Ribbon | Vulkan | 40.5 | 26.72 | 7.24 | 21 | 915 | 6.16 |
| Waveform Ribbon | OpenGL | 39.8 | 27.65 | 3.63 | 20 | 975 | 6.58 |
| Spectrum | Vulkan | 56.9 | 15.59 | 0.88 | 10 | 360 | 0.99 |
| Spectrum | OpenGL | 58.0 | 15.58 | 0.49 | 9 | 390 | 0.97 |
| Oscilloscope | Vulkan | 59.1 | 15.53 | 2.17 | 19 | 765 | 1.85 |
| Oscilloscope | OpenGL | 59.6 | 15.46 | 1.36 | 20 | 570 | 3.42 |
| Dev Curve | Vulkan | 58.3 | 15.56 | 2.08 | 18 | 465 | 2.04 |
| Sphere | Vulkan | 56.3 | 15.56 | 1.80 | 11 | 420 | 1.65 |
| Sphere | OpenGL | 57.3 | 15.63 | 1.24 | 9 | 315 | 2.83 |
| Extruded Spectrum | OpenGL | 57.6 | 15.59 | 1.01 | 7 | 270 | 1.75 |
| Shockwave Grid | Vulkan | 47.5 | 16.77 | 7.08 | 19 | 1200 | 6.70 |
| Shockwave Grid | OpenGL | 47.9 | 16.65 | 6.54 | 21 | 1455 | 7.15 |

- **By nvidia-smi, Vulkan matches OpenGL on every mode,** within a few points of utilisation at similar clocks. PDH
  again reads OpenGL low on every row: 0.49 against 0.88 ms on Spectrum, 3.63 against 7.24 on Waveform. **Section C's
  "Vulkan is 1.4-2.5x OpenGL on light modes" (C item 4, E item 4) is the same counter artifact, not a Vulkan cost.**
- **These rows still cannot be read at 90 Hz.** From the first retake on, the swap gap sat at ~15.6 ms (about 64 fps
  cap), exactly as in section C's pass. The cadence check at 05:19
  (`spectrum/live_check/*_cadence_check_spectrum_vulkan`) read the same 15.63 ms. Qt then listed the screens as **MSI
  G321Q at 164.8 Hz** (1707x960 logical) and **LG TV at 60 Hz, 2560x1440**. That is not the 4K 90 Hz layout the other
  takes used. So between 05:10:36 (Bubble OpenGL, 11.16 ms) and 05:12:20 (Spectrum Vulkan, 15.59 ms) Display 1 changed
  mode. In both passes this struck about 3-4 minutes into an unattended run. A display idle timeout or the TV's input
  handling is the likely cause. Diagnosis only (CORE RULE): this is the machine's display state, not the saver's.
  **Corrected 12 Dec:** 15.6 ms is Windows' default timer tick, not a display rate (Display 1 is 60 Hz, 16.67 ms).
  Windows withdrew the hidden saver's 1 ms timer resolution a few minutes into these runs, so Qt Quick's 5 ms update
  timer fired on 15.6 ms ticks; `main.py` now opts out of that throttling (the A/B:
  `devcurve/live_check/20261212_20261212_timer_{unkept,kept2}_d1`).
- What the rows still show, because both APIs saw the same display: **Waveform Ribbon at ~40 fps and Shockwave Grid at
  ~48 fps on both APIs**, with nvidia-smi only at 19-21 %. So neither is GPU-bound. Both are short on the CPU side,
  which matches the operator session's Waveform finding (G3d).

### H4. What this changes

1. **The Task Manager comparison between APIs was never like for like.** Task Manager reads the same PDH engine
   counters. On this machine it shows OpenGL at well under half of its real GPU time, while Vulkan's reading is
   accurate. The operator's "Vulkan 90 % against OpenGL 30-50 %" was mostly this.
2. **Vulkan is healthy on GPU cost.** It matches OpenGL by the driver's own utilisation on every mode measured. The
   work left is cost per frame on both APIs (Bubble's trail loop, EB's shells, Shockwave), plus the CPU-side frame
   shortfalls (Waveform's route wait, Shockwave's lateness, the switch-time stalls in G3a).
3. **Measurement rule from now on:** compare APIs with nvidia-smi `utilization.gpu` and `clocks.gr`, or with the
   frame timer inside one API. Never compare APIs with PDH, Task Manager, `--process-samples` or `all_3d_pct`. Those
   stay usable for Vulkan against Vulkan.
4. **E's ranking, revised:**
   - Item 2 is answered. The lever is Bubble's trail loop (H2), for the successor.
   - Item 4 (the fixed Vulkan window extra) is withdrawn as a GPU-cost item: by nvidia-smi it does not exist.
   - Item 1's retakes are owed again, attended, with the display confirmed at 90 Hz 4K first. Check
     `QGuiApplication.screens()` refresh rates before the run, and make the swap gap median ~11.1 the pass gate.
   - Item 3 (the visible pair) stays, but measured with nvidia-smi.
5. **Sections C, E items 2 and 4, and finding 1's "Vulkan window extra" were all built on PDH comparisons across
   APIs.** Read them in the light of H1 and H3. Their within-API figures stand.

### H5. Present stalls, compared across APIs in the same takes

Method: `20261130_tools/present.py <take>/logs/screensaver_frame_trace.bin` on every displays-on take. "Draw" is
`QUICK_AFTER_RENDERING` with a native draw, on the render thread after the scene graph and before `QRhi::endFrame`.
"Swap" is `frameSwapped`, after `endFrame`. So draw-to-swap is `endFrame` on the CPU: the submit plus the present
call. Ignore the mode label the script prints; one take is one mode.

| Take | Vulkan draw-to-swap median / p99 / max ms | > 8 ms | OpenGL median / p99 / max ms | > 8 ms |
|---|---|---|---|---|
| Bubble (90 Hz) | 0.29 / 5.54 / 14.2 | 3 | 0.10 / 0.89 / 7.1 | 0 |
| Bubble trail off (90 Hz) | 0.32 / 5.50 / 12.7 | 1 | 0.10 / 0.91 / 6.7 | 0 |
| Spectrum | 0.33 / 14.29 / 17.3 | 19 | 0.10 / 0.98 / 4.6 | 0 |
| Oscilloscope | 0.29 / 6.82 / 21.5 | 9 | 0.09 / 0.74 / 5.3 | 0 |
| Sphere | 0.27 / 8.49 / 20.3 | 12 | 0.25 / 1.42 / 22.8 | 3 |
| Shockwave Grid | 0.23 / 3.60 / 9.3 | 2 | 0.09 / 2.13 / 5.8 | 0 |
| Waveform Ribbon | 0.33 / 4.09 / 9.9 | 1 | 0.12 / 2.95 / 4.7 | 0 |

- **The rare long present waits are Vulkan's.** In 20 s takes, Vulkan's `endFrame` blocks for over 8 ms on 1 to 19
  frames, and OpenGL's almost never does. Vulkan's median is also ~0.2 ms higher: the submit and present cost on the
  render thread, which is CPU time, not GPU.
- **They do not add visible hitches in these takes.** At 90 Hz, Bubble's swap gaps over 25 ms are 4 on Vulkan against
  4-5 on OpenGL. The FIFO queue absorbs a blocked present when the frame before it was early.
- In the operator's visible session, the same kind of wait ran up to ~57 ms (G3b). The visible pair (E item 3) is the
  only way to tell whether visibility (DWM composing the Vulkan swapchain) lengthens it.
- **Lever: none outside the present path.** The wait is inside `vkQueuePresentKHR`, so the CORE RULE applies
  (diagnosis only). Recorded. Revisit only if the visible pair shows visible hitches that OpenGL does not have.

### H6. The fixed Vulkan window overhead, re-checked with nvidia-smi

- **At 90 Hz on Bubble:** 43 % against 43 % utilisation at 2775 MHz, and frame timers of 5.04 against 4.90 ms. A
  fixed 0.5 ms extra would show as ~4.5 points. The resolution is about ±1-2 points, so any fixed GPU extra is under
  ~0.2 ms.
- **On the light modes (all at the ~64 Hz cadence, low clocks):** utilisation × clock is mixed. Spectrum and Waveform
  are equal. Oscilloscope and Sphere read higher on Vulkan (+27 %, +60 %, at 7-20 % utilisation, where integer
  percentages are coarse). Shockwave reads higher on OpenGL.
- **Verdict: no fixed GPU overhead worth a change.** The Vulkan extra that is real is ~0.2 ms of render-thread CPU in
  `endFrame` (H5). E item 4 stays withdrawn. If the attended retakes at 90 Hz 4K show Oscilloscope or Sphere still
  higher by nvidia-smi at matched clocks, reopen it for those two modes only.

### H7. Work in flight (30 Nov, after H1-H6)

- **8.2 Bubble tile pass: merged 30 Nov (78c03d1ad).** The 16x16-tile bitmask pass (`bubble_tiles.frag`) runs
  first in `native_route.bubble_program`. `bubble.frag`'s wake, ghost and hero loops then visit only the bubbles
  whose conservative boxes touch the tile, with the loop bodies and order unchanged. It is program-only: no C++, ABI
  53, no build. Parity, comparing main's shader against the branch:
  - OpenGL is byte-identical on every frame of a and b (60 s), turned1 and odd (30 s).
  - On Vulkan, 1233 of 5503 frames of a move by one level on one channel, at 1-4 isolated pixels. The cull itself is
    exact: with the tiles never read, frames match the tiled ones. Even unused code moves the same pixels, so the
    cause is NVIDIA's compilation of the changed source.
  - Rule (b) passes on every run, and Vulkan now matches OpenGL on more frames (a 1343 -> 1651).

  4K per-pass GPU at test-written settings: 1.19 -> 0.34 ms on Vulkan, 1.44 -> 0.44 ms on OpenGL; the tile pass
  costs 0.03 ms.

  **nvidia-smi pairs (30 Nov, the lead).** The operator's profile (live-check copy), Display 1 hidden, Usu wallpaper,
  recorded music, expanded, 20 s takes. Before is pre-merge main (3e97dc3b9) and after is main, taken in ABBA order
  per API. Medians:

  | | nvidia-smi busy | Clock | Surface pass (GPU timer) | fps |
  |---|---|---|---|---|
  | Vulkan before | 43 % (p90 53) | 2775 MHz | 4.90 ms | 89.0 |
  | Vulkan after | 20 % (p90 30-34) | 555-570 MHz | 2.05-2.06 ms | 88.9-89.6 |
  | OpenGL before | 43-44 % (p90 49) | 2775 MHz | 4.76-4.90 ms | 89.0-89.5 |
  | OpenGL after | 18-24 % (p90 34-35) | 615 MHz | 2.40-2.42 ms | 88.7-89.5 |

  - Before, Bubble held the card at its boost clock. After, the governor drops it to ~600 MHz. At that clock the pass
    still takes less than half the time it took at boost: about a tenth of the GPU work (busy % x clock: 43 x 2775
    against 20 x 570).
  - The process "GPU %" from PDH reads 21-28 % on every row. It misses the change, so read the GPU with nvidia-smi
    and the clock.
  - The first before-Vulkan take's units phase is empty and its nvidia-smi median sits at the clock ramp; the table
    uses its second take.
  - Evidence: `.artifacts/evidence/performance/native_audit/20261130_bubble_pairs/` (rows, nvidia-smi CSVs, the
    before live checks, the script). The after live checks are in `.artifacts/evidence/visualizers/bubble/live_check/`.
  Evidence (copied from the worktree): `.artifacts/evidence/visualizers/bubble/tile_pass/`.
- **The rest of the mode-switch click (G6 item 1's "Left at the click"):** merged 30 Nov (0a1577f0d); see G6
  item 1.

## 30 Nov late night: the operator's own Vulkan session, 04:49:24-04:53:37

The operator ran the saver visible, on Vulkan, at 4K with the card expanded. They double-clicked through the modes
about every 10-20 s, twice round. Partway through the second lap they added load to the machine. Their observations:
every mode except Waveform Ribbon held 90 fps and felt fluid, including under the added load, and the usage looked
the same. Their questions: are we allocating wrong, is there another explanation, and are there lost frames, skips
or stalls they are not seeing.

Evidence, copied from `logs/` before the next run overwrites it:
`.artifacts/evidence/performance/native_audit/20261130_operator_session_0449/`
- `logs/`: every log the session wrote (pid 45252, `backend=vulkan`).
- `screensaver_frame_trace.bin`: the frame trace.
- `cadence.txt`: `tools/frame_trace_cadence.py`'s report.
- `stall_map.txt`: every swap gap over 25 ms, with its wall time, mode, and the GUI thread's stack from
  `gui_stall_stacks.log`.
- `present_and_swap.txt`: draw-to-swap and swap-gap statistics per mode, plus swap-gap histograms.

The scripts that made these are in `20261130_tools/`: `stallmap.py`, `present.py`, `window2.py` (events around one
gap) and `threads.py` (busy Python threads per stall). Run them as
`.venv/Scripts/python.exe <script> <trace.bin>`. They read the trace through `tools.frame_trace_cadence._records`.

### G1. The short answer

- **Allocation is fine.** VRAM follows the mode and is released on every switch. There is no leak (G4).
- **Yes, there is another explanation for the usage, and it is mostly the clock.** The same mode, drawing 90 fps,
  read 4-5x less GPU once the operator added load (G2). A high Task Manager % on a lightly loaded GPU is the power
  governor holding a low clock. It is not saturation. Part of the drop is not explained by the clock alone (G2,
  last point).
- **There are hitches you can mostly not see, plus one kind you can.** The visible ones are at mode switches: one
  140 ms GUI-thread block, then a swap gap of 100-750 ms, then an 80 ms block (G3a). Between switches, almost all
  the "late" frames are CPU submit jitter that the swap chain's queue absorbs. That is why it feels fluid (G3c).
- **GUI starvation is back in name only.** The cadence tool labels the steady-state gaps `gui_starved`, but the
  GUI thread is idle in `app.exec` in all 12 of them, and the time is spent waiting in present (G3b). The real GUI
  blocks are all at switches, and every one has a named caller.
- **Waveform Ribbon is short of frames, as known.** It draws 57-82 frames a second against 90 revisions (G3d).

### G2. Usage against performance: the same work reads 80 % and 12 %

`screensaver_usage.log` samples the saver process every 15 s. Each sample covers the 15 s before its time stamp.
The process-scoped PDH counter reads Vulkan correctly here: the quiet 81.8 % matches the operator's Task Manager.
It under-reads OpenGL only (trap 4). The mode column comes from `screensaver_perf.log`'s `[PERF_HUD]` lines.
Every mode drew 89-90 fps across these windows, apart from the second each switch landed in.

| Sample | Window covers | gpu_busy_pct | vram_dedicated_mb | private_app_mb |
|---|---|---|---|---|
| 04:49:42 | Extruded Bubble only | 74.2 | 2040 | 2643 |
| 04:49:57 | Extruded Bubble only | **81.8** | 2040 | 2645 |
| 04:50:12 | EB to :58, then Waveform Ribbon | 57.9 | 1906 | 2575 |
| 04:50:27 | Waveform, Spectrum, Oscilloscope, Bubble | 32.8 | 712 | 1496 |
| 04:50:42 | Bubble, then Dev Curve | 44.7 | 685 | 1347 |
| 04:50:57 | Dev Curve to :43, then Shockwave Grid | 60.6 | 1400 | 2082 |
| 04:51:12 | Shockwave Grid only | **46.9** | 1400 | 2082 |
| 04:51:27 | Shockwave, then EB from :16 | na | na | 2890 |
| 04:51:42 | EB to :36, then Waveform | 39.5 | 1938 | 2656 |
| 04:51:57 | Waveform, Spectrum | 17.0 | 802 | 1793 |
| 04:52:12 | Oscilloscope to :01, then Bubble | **36.6** | 707 | 1543 |
| 04:52:27 | Bubble to :23, then Dev Curve | **9.4** | 690 | 1477 |
| 04:52:42 | Dev Curve, Sphere, Extruded Spectrum, Shockwave from :34 | 9.5 | 856 | 1661 |
| 04:52:57 | Shockwave to :50, then EB from :51 | **12.2** | 966 | 1791 |

What this shows:

1. **The drop starts between 04:52:12 and 04:52:27.** The window that is mostly Bubble read 36.6 %. The next one, also
   mostly Bubble, read 9.4 %. Both drew 90 fps. That is when the operator's load came on.
2. **Shockwave Grid plus EB read 12.2 % under load.** On the first lap, Shockwave alone read 46.9 % and EB alone read
   74-82 %, so a mix of the two should read about 60 %. It read a fifth of that, with both modes drawing 90 fps.
3. **The explanation is the clock (traps 1 and 2).** Task Manager's % is busy time at whatever clock the governor
   picked. With only the saver running, the NVIDIA governor holds the core low (C's quiet table logged 285-1500 MHz
   for the light modes). The same 11.1 ms frame's work then fills more of the frame, and the percentage reads high. The
   operator's load pushed the clock up, the saver's work finished sooner, and its share fell while 90 fps held. So
   **a high % at a low clock does not mean the saver is short of GPU.** It can mean the GPU was allowed to idle
   down. (Corrected 30 Nov, I5: this was first written as "80 % at idle never meant...". The governor does not
   explain the 05:38 session's visible Extruded Bubble at 76-79 % at the top clock. Read GPU % only with the
   clock.)
4. **The clock does not explain all of it.** EB's quiet cost at the top clock was 5.04 ms a frame (C, at 2775 MHz),
   which is 45 % at 90 fps. Shockwave normalised to 2775 MHz is ~3.3 ms, about 30 %. So even at full clock, the
   04:52:57 window should read ~35-40 %, not 12.2 %. The remainder is either the process PDH counter under-reading
   while another process shares the GPU (trap 4 seen on Vulkan for the first time) or the operator's load being
   on a different engine. This log cannot tell which, because it records neither the clock nor the system-wide 3D
   share. **Diagnostic to add:** `gpu_clock_mhz` and `gpu_3d_system_pct` on every `[USAGE] sample` line, read the way
   `tools/visualizer_live_check.py` reads them (`:333`, `:1289`). That settles it at the next session.
5. **This does not change the target.** At a quiet machine the operator sees 80-90 %, and that is what we reduce
   (trap 1). What changes is how to read it: as ms a frame at the clock, not as headroom left.

### G3. Lost frames, skips and stalls

All figures from the frame trace (`native_visualizer_draw` and `native_visualizer_swap` events), grouped by the
mode in force. "Draw-to-swap" is the time from the render thread's draw to its swap returning: time spent blocked in
present. "Swap gap" is the time between consecutive swaps.

| Mode | Frames | Draw-to-swap median | p99 | max | > 8 ms | Swap gap median | p99 | > 13 ms | > 25 ms |
|---|---|---|---|---|---|---|---|---|---|
| Extruded Bubble | 5144 | 0.31 | 4.44 | 56.7 | 7 | 11.07 | 18.5 | 15.1 % | 19 |
| Waveform Ribbon | 3880 | 0.39 | 3.75 | 13.8 | 3 | 12.10 | 23.2 | **42.3 %** | 24 |
| Spectrum | 1203 | 0.41 | 5.87 | 12.3 | 3 | 11.80 | 18.5 | 11.1 % | 7 |
| Oscilloscope | 769 | 0.29 | 5.65 | 7.7 | 0 | 11.33 | 18.2 | 8.3 % | 6 |
| Bubble | 2636 | 0.34 | 5.58 | 15.6 | 5 | 11.55 | 17.4 | 9.3 % | 16 |
| Dev Curve | 1209 | 0.33 | 5.83 | 42.0 | 4 | 11.61 | 17.8 | 7.4 % | 8 |
| Shockwave Grid | 4227 | 0.32 | 5.18 | 57.4 | 10 | 11.15 | 19.1 | 11.2 % | 19 |
| Sphere | 426 | 0.64 | 4.52 | 7.6 | 0 | 12.03 | 15.8 | 6.3 % | 3 |
| Extruded Spectrum | 84 | 0.30 | 4.24 | 4.2 | 0 | 11.37 | 16.1 | 3.6 % | 0 |

#### G3a. Mode switches: the hitches you can see

There are 121 swap gaps over 25 ms in the session (`stall_map.txt`). They cluster at the operator's double-clicks.
Each switch produces the same three-part sequence, and each part's caller is in `gui_stall_stacks.log`:

1. **~130-145 ms GUI block at the click.** Stack: `_semantic_double_click_hit_test` → `handles_semantic_double_click_at`
   → `_cycle_mode` → `_cycle_quick_visualizer_mode`, reached through
   `expanded_display_coordinator.mode_cycle_requested`. The time is the settings copy: `_to_plain_value` and `deepcopy`
   of the settings tree. Seen at every switch: 145.7, 145.0, 134.9, 135.9, 138.1 and 140.4 ms on the first lap.
2. **A 100-750 ms swap gap while the new mode's first frame arrives.** Stack: `_deliver_reply` → `committed` →
   `_on_worker_committed`, then `sync_present` → `_sync_present_transaction` → `sync_latest` →
   `_request_retained_present` and `_apply_resolved_presentation`. The largest are the switches **into Waveform Ribbon
   and Shockwave Grid**: 751.3 ms (04:49:59), 482.6 ms (04:50:43), and on the second lap 734, 752 and 487 ms. Dev
   Curve's was 102.8 ms. This is the known swap-gap item. The HUD's `dt_max_ms=490.56` at 04:49:59 is the same event.
3. **~70-85 ms GUI block once the new mode is up.** Stack: `sync_present` → `_sync_present_transaction` →
   `_complete_quick_visualizer_mode_change` → `_refresh_all_quick_context_menus` → `context_menu.replace_entries` →
   `entriesChanged.emit()`. Every context menu is rebuilt on every mode change: 82.9, 72.2, 81.2, 73.1 and 51.2 ms.
   Into Bubble it repeated as six gaps of 26-53 ms in a row (04:50:26.668-.890).

So each switch costs the operator roughly 0.3-1.0 s of stutter, and none of it is GPU. Parts 1 and 3 are pure Python
on the GUI thread and can be removed without touching presentation: copy only the visualizer's keys (or the changed
key) instead of the whole tree, and refresh only the menu entry that changed, or only menus that are open. Part 2
needs the attribution done first (which wait the first frame of Waveform and Shockwave sits in).

#### G3b. Between switches: present blocking, mislabelled as GUI starvation

About a dozen steady-state gaps of 33-127 ms occur with no switch nearby, mostly in EB (04:49:32, :37, :42, :48).
`tools/frame_trace_cadence.py` labels them `gui_starved`, because the GUI wake came late. But:

- `gui_stall_stacks.log` shows the GUI thread in `app.exec` (idle in the event loop) in all 12, with no busy Python
  thread (`threads.py`).
- The render thread had drawn on time. At 04:49:37 the draw ended 10.1 ms into the gap and the swap returned at
  66.8 ms: **~57 ms blocked inside present.** The largest draw-to-swap times in the table (EB 56.7 ms, Shockwave
  57.4 ms, Dev Curve 42.0 ms) are these.

So the GUI was not starved. The render thread waited in `vkQueuePresentKHR`, and the GUI wake that follows each swap
came late as a consequence. These are rare (7 in 5144 EB frames over 8 ms) and short enough that one or two frames
repeat. The cadence tool should check draw-to-swap before it says `gui_starved` (a tooling fix, no product change).
What the present waits on (DWM, another process on the GPU, the driver's queue) is not visible in this trace. The
CORE RULE stands: presentation is not to be touched. This is recorded, not chased.

#### G3c. Why it feels fluid although the "late" counts look bad

The swap-gap histograms are continuous from 6 to 17 ms, not bunched at 11.1 and 22.2 ms (`present_and_swap.txt`).
If frames were being dropped at the display, the gaps would come in whole refresh intervals. Instead, the swap call
returns whenever the CPU submits, and the swap chain's FIFO queue smooths that out before the display. A 15 ms gap
followed by a 7 ms gap shows on screen as two normal frames. So "late %" and "swap gap > 13 ms" overstate visible
misses for every mode except where gaps run long in a row. That is only Waveform Ribbon and the switches.

#### G3d. Waveform Ribbon

It is the one mode that is really short. The HUD shows `viz_draw_fps` 57-82 against `viz_revision_hz` 90 for the whole
of each Waveform stretch (first lap 73-82, second 61-90, third 55-85). 42 % of its swap gaps are over 13 ms and the
histogram has a real second hump at 14-22 ms. This is the route wait found on 29 Nov (step 4), still open, and it is
CPU-side: draw-to-swap is 0.39 ms median.

### G4. Allocation

VRAM dedicated to the saver, by mode (from G2's table, steady windows): Extruded Bubble ~2040 MB, Shockwave Grid
~1400 MB, Waveform/Spectrum ~800 MB, Bubble/Dev Curve/Oscilloscope ~685-712 MB. Each switch releases the previous
mode's memory within one sample: EB 2040 MB, then 712 MB once on the light modes; Shockwave 1400 MB, then 1938 MB on
EB, then 802 MB on Waveform and Spectrum. Private bytes follow the same
pattern (2.6 GB on EB, 1.3-1.5 GB on light modes). There is no growth across the two laps, so no leak.

EB's extra ~1.3 GB over the light modes is its 4K targets: the multisampled scene and the blur chain at full size.
The only lever that shrinks it is 8.10, which is lossy and last. It costs memory, not frame time, and does not
explain any of G2 or G3.

### G5. Other things the logs show

- **`pacer_target_hz=60.000` on every HUD line** on a 90 Hz display, while draws run at 90. Either the field reports a
  default and not the pacer's live target, or the pacer is not the thing driving cadence in this path. Recorded only:
  the CORE RULE forbids touching the pacer, and the cadence is correct.
- **`scene_fps` of 110-158** at switches and crossfades (04:49:29 158, 04:49:31 134, 04:50:13 136), and once in the
  middle of Spectrum (04:50:17, 156). The scene renders
  above the refresh rate for a second or two at those times. Worth a look in the same pass as G3a part 2, since extra
  scene frames at a switch also cost GPU.
- **`viz_revision_hz` spikes** of 2813, 11600 and 18997 on the second each switch into Waveform Ribbon. That is a
  burst of revisions delivered at once (the worker catching up after the gap), not a real rate. It lines up with G3a
  part 2's longest gaps.
- **`viz_age_ms=137.83`** on Spectrum at 04:51:56, the second before the switch to Oscilloscope. One stale frame at the
  switch.
- **Clean:** `worker_visualizer.log` has no failures (`skipped_deadlines` 0-1). `native_faults.log` is empty for this
  session. `hang_stacks.log` armed only for the settings dialog. `screensaver_qml.log` has 0 warnings.
- **Slow but outside the visualizer:** one `[MEDIA_RUNTIME] slow shared refresh total_ms=1534` at start-up, and a
  settings `_admit_settings_requested` UI callback of 247 ms when the settings dialog opened.
- **From the operator's full bundle** (`logs/evidence_chest/logs85cde57130.zip`, the same session, byte-identical
  trace and stall log; its 12 extra logs are now in the evidence folder's `logs/`):
  - The cache, feeds, geometry, handles, lifecycle, settings, Spotify, Steam and verbose logs carry no errors.
    There is one feed cache delivery of 22 ms, and image-load and feed callbacks of 17-24 ms on the GUI thread.
  - The one slow garbage collection (81.1 ms, gen 2) is the designed barrier after the settings dialog closed
    (`event=settings`, 04:53:16), not during the visualizer.
  - **Side defect, recorded only:** the heap frozen at the second reveal (04:53:19) has 242,531 objects against 190,067
    at the first. **28,563 of them are `ui.settings_theme_spec.Rgba`.** The settings dialog's theme objects outlive the
    dialog and are frozen into the permanent generation. That is memory retained per settings visit, not frame time. The
    operator accepted it (30 Nov). Resolved 5 Dec for Settings: a retained catalogue, not a leak, now released with the
    dialog (`release_settings_theme_catalog`); the Widget theme catalogue's release is a box in `Docs/Tasks/QoL.md`.

### G6. What to do with this, ranked

1. **Remove the switch-time GUI blocks (G3a parts 1 and 3).** ~210-230 ms of GUI-thread time per switch, pure
   Python, no presentation change. Scope: `_cycle_quick_visualizer_mode` (copy only what it needs) and
   `_complete_quick_visualizer_mode_change` → `_refresh_all_quick_context_menus` (refresh only what changed).
   **Done (30 Nov, merged in 3a684eedd).** Part 1: the cost was not one copy but one
   whole-section copy per candidate mode (`ExpandedDisplayCoordinator.mode_cycle_requested` asks `mode_capable` for
   each). `DisplayManager._visualizer_setting` now reads one key (`mode_activation`, `expanded_display_requested`,
   `fullscreen_overlays`). Part 3: `QuickContextMenuModel` publishes a hidden menu's rows at its next `open_at`
   (Spec, retained context menu). Offscreen on a copy of the operator's profile, 3 displays: the candidates went from
   68.6 to 0.3 ms, the menu refresh from 16.0 to 0.11 ms; the first open after a change pays 7.8 ms once for that one
   menu. **Left at the click:** the canonical request's own activation build, ~55 ms (section read 8.3,
   `resolve_visualizer_activation_payload` 30.7, `SpotifyVisualizerSettings.from_mapping` 11.0, the rest 4). **Left at
   completion:** `_announce_expanded_overlay_preset` reads the whole section for the preset name, 13 ms when expanded.
   **What was left, done (30 Nov, merged 0a1577f0d).** The activation and its model are the
   Settings owner's: `SettingsManager.resolve_visualizer_mode_activation` keeps each mode's result per store
   (`core/settings/visualizer_mode_activation.py`) while the stored section differs only in `mode` and its Rainbow
   mirrors and the preset catalogue's lists are the same objects; any other change drops them all. The announce reads
   only `mode`, the mode's preset index and the preset references. `SettingsManager.get` copies a nested value once
   (the section copy 7.6 -> 0.7 ms). Offscreen, the same profile copy, 9 modes x 3 rounds: a revisit's request
   61-65 -> 4.9 ms (the memo 0.2, technical cache 1.3, `asdict` 1.5, presentation kwargs 1.5); the announce
   8.5 -> 0.2 ms. Every payload, model, cache, kwargs and announced name is identical to before. **Still left:** the
   first visit to each mode after a Settings change, ~55 ms (resolve 37, `from_mapping` 13).
2. **Add `gpu_clock_mhz` and `gpu_3d_system_pct` to `[USAGE] sample`** (G2 point 4). Opt-in diagnostic cost is one
   NVML/PDH read per 15 s. It turns every operator session into a usable reading.
   **Done (30 Nov, merged in 3fdfd7861).** The fields are `gpu_clock_mhz` (NVML, in process, the value at the
   sample's time stamp) and `gpu_pdh_3d_system_pct` (the busiest 3D engine summed over every process, a PDH wildcard
   counter). Both read `na` when unavailable, and cost ~1 ms a sample (NVML starts once, ~35 ms). The PDH figure
   under-reads OpenGL like every PDH figure (H1), so trust the clock. Fields: `Docs/Guides/Logging_Guide.md`.
3. **Attribute the 480-750 ms first-frame gaps into Waveform Ribbon and Shockwave Grid** (G3a part 2), then fix the
   wait that dominates. Diagnose with the existing trace events first.
4. **Teach `frame_trace_cadence.py` to check draw-to-swap before labelling `gui_starved`** (G3b). Tooling only.
5. **Waveform Ribbon's route wait** (G3d), already on the plan from 29 Nov.
6. **The hover Rotate outside Edit** (I3, 30 Nov 05:38 session): 160-180 ms on the GUI thread per click.
   `CustomLayoutOwner.save` commits the whole widget map, and `clear_custom_layout_session` re-applies every
   widget's input state. Commit only the visualizer's changed geometry, and touch only that widget's input state.
   Pure Python, no presentation change.

None of these is a cadence or presentation change. Section E's GPU items (Bubble on Vulkan, the retakes, the visible
pair) are unchanged and still need the displays.

## 30 Nov evening: quiet-machine readings after the Python renderer deletion

This section supersedes the load-taken figures above where they disagree. Every run below was taken on a **quiet
machine**: no other worktree's tests, Spotify and Firefox idle in the background. Each run was hidden on Display 1, used
the Usu wallpaper folder and the recorded take `anything_mixed2`, with the card expanded at 4K. The operator's Dashboard
profile applied and no preset was touched. The visible-against-hidden pair is still owed (section E, item 3).

### A. What changed in main today, in order

| Commit | What |
|---|---|
| 20e70e563 | 3a (fewer MSAA resolves, ABI 54) reverted: OpenGL +0.85 ms a frame, no Vulkan gain. Main stays at ABI 53. |
| gate 2 cause 1 (in c4d04cf8f) | MSAA variants were held single-sampled. Fixed. |
| ef71d7027 (C++, built on GitHub at ef71d702, run 46336484996) | Gate 2 cause 2. A warming record now keeps its target's frame only for the stream drawn now (`native/core/src/mode_content.cpp`: `m_drawnFrameBind == m_source->frameBind()`; `StreamSource::frameBind()` in `stream_source.h`). Before the fix, a mode switch showed one stale frame of the previous mode. No ABI change. |
| eed56355c | Gate 2 tolerates Extruded Bubble's accepted glint speckle (`owner_render_parity.NONREPEATING_MODES`). The operator accepted it on 30 Nov; it is not a defect, so do not chase it. |
| f7c97a421, a1f7422a5, dc91f2b30 | Port checks keep the item and seam rounds on delivered records (`native/core/python/delivered_records.py`). The Python capture, pixel and cost rounds are gone. |
| **c4d04cf8f** | **The Python Visualizer renderers' deletion merged.** One renderer now: OpenGL on the native route. 269+ files, -37k lines. |
| add756f0e | The warm-units source test reads cause 2's warming check. |

Main's `release/native_module` holds the ef71d702 build. Main's C++ is identical to it, so no rebuild was needed after
the merge. 156 focused tests passed. The deletion worktree (`agent-a9e52598daea92758`) is retired; its evidence is in
main's `.artifacts/`.

### B. The headline: main's Vulkan Extruded Bubble was paying for two paths, and the deletion removed it

Before the merge, Extruded Bubble at 4K expanded on a quiet GPU (50 s takes, `--process-samples --gpu-units 30`):

| Build / API | fps | Late % | Process 3D % | Process GPU ms a frame | Window frame timer median / p90 ms | Clock MHz |
|---|---|---|---|---|---|---|
| main before the merge, Vulkan (native) | 47.2 | 36.6 | 42.67 | **9.04** | 7.33 / 9.43 | 2775 |
| main before the merge, OpenGL (Python renderer) | 56.2 | 15.0 | 29.89 | 5.32 | 7.38 / 10.05 | 2775 |
| deletion branch (now main), OpenGL (native) | 88.5 | 0.2 | 39.67 | 4.48 | 8.26 / 10.48 | 2760 |
| deletion branch (now main), Vulkan (native) | 88.5 | 0.5 | 41.53 | **4.69** | not taken | 2775 |

How to read it:

- **Process GPU ms a frame** is the saver tree's 3D engine busy share, divided by frames drawn. It is the closest
  figure to what Task Manager shows, because Task Manager reads the same counter.
- **The deletion halved Vulkan EB's GPU per frame (9.04 to 4.69 ms) and nearly doubled its rate (47 to 88.5 fps)**,
  with lateness down from 36.6 % to 0.5 %. The scene is unchanged, so the removed cost was not the mode's work.
- On main before the merge, the process booked ~1.7 ms a frame beyond the window frame timer (9.04 against 7.33).
  That is GPU work outside the window's timed command buffer: a second path. The mechanism was not isolated before the
  deletion removed it. The likeliest owner is the Python renderer's host, still built or ticked beside the native item
  on the Vulkan route. Do not spend time proving this now: the code is gone. Only re-open it if a mode on merged main
  still shows process ms well above its frame timer. None does in C.
- The three post-deletion figures (Vulkan 4.69, OpenGL 4.48, and Python OpenGL's old 5.32) agree with the audit's
  same-scene answer above: the core is not dearer than Python in total.

Evidence (main checkout):
- `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261130_quiet_extruded_bubble_main_vk/`
- `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261130_quiet_extruded_bubble_main_pygl/`
- `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261130_quiet_extruded_bubble_del_nativegl/`
- `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261130_quiet_extruded_bubble_del_vk/`

Each folder has `summary.json` (fps, late, `process`), `gpu_units_summary.json` (the frame timer per kind and phase)
and the run's logs.

Cycle phases, the CPU side, from the frame trace (events 48-54 and 85,
`.artifacts/evidence/performance/native_audit/20261130_tools/cycle_phases.py <repo root> <take folders...>`). Main's
Vulkan EB render-thread cycle was 2.49 ms with a 16.82 ms interval. The deletion branch's Vulkan was 2.77 ms with an
11.0 ms interval, and its OpenGL 6.55 ms. The render thread is not the bottleneck on either API.

One CPU note found in passing: on the deletion branch's Vulkan EB take, the engine worker's tick was **3.9 ms median
(p90 4.64), a 0.35 wall share**. Spectrum's tick is 0.57 ms. That is the EB simulation on the worker, not GPU, and it
does not cost frames at 88.5 fps. It is on the list (E, item 7) only because it is 7x the other modes' tick.

### C. One pass on merged main: every mode, both APIs

The pass ran on main at add756f0e, with the ef71d702 module. It took 20 s a take, one take per mode per API, hidden on
Display 1, with the same profile, music and wallpaper as B. It ran on a quiet machine. The script is in section D.
Results are in `D:/Temp/Scratch/SRPSS/allmodes.jsonl` (one JSON row per take) and, per take, in
`.artifacts/evidence/visualizers/<mode>/live_check/20261130_allmodes_<mode>_<api>/`.

The table covers 18 takes from 04:32 to 04:43. Columns:
- **Busy ms a frame**: the saver tree's 3D share × 1000 / fps. It is what Task Manager's percentage is made of.
- **ms at 2775 MHz**: a crude linear clock normalisation (busy × clock / 2775). Treat it as a guide only: memory
  clock and P-state behaviour are not linear.
- **Vulkan / OpenGL**: the busy-ms ratio. It is only meaningful when both APIs ran at about the same clock.

| Mode | API | Take ends | Swap gap median / p90 ms | fps | Late % | Saver 3D % | Busy ms a frame | Clock MHz | ms at 2775 MHz (linear) | Frame timer median / p90 ms (n) | dwm 3D % | Vulkan / OpenGL busy ms | Cadence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| extruded_bubble | vulkan | 04:32:49 | 11.11 / 14.92 | 88.7 | 0.4 | 44.72 | 5.042 | 2775 | 5.04 | 7.17 / 7.76 (145) | 0.01 | 0.97 | 90 Hz (valid) |
| extruded_bubble | opengl | 04:33:24 | 11.31 / 14.97 | 85.1 | 0.4 | 44.16 | 5.189 | 2760 | 5.16 | 8.09 / 10.67 (137) | 0.01 |  | 90 Hz (valid) |
| bubble | vulkan | 04:33:59 | 11.13 / 13.85 | 88.2 | 0.3 | 51.68 | 5.859 | 1425 | 3.01 | 9.78 / 10.40 (156) | 0.0 | 2.40 | 90 Hz (valid) |
| bubble | opengl | 04:34:34 | 11.13 / 12.89 | 88.8 | 0.1 | 21.64 | 2.437 | 1365 | 1.20 | 9.92 / 10.48 (106) | 0.0 |  | 90 Hz (valid) |
| waveform_ribbon | vulkan | 04:35:08 | 15.84 / 21.99 | 61.6 | 1.9 | 51.57 | 8.372 | 855 | 2.58 | 8.00 / 8.93 (129) | 0.01 | 1.58 | ~64 Hz (suspect) |
| waveform_ribbon | opengl | 04:35:43 | 27.42 / 33.78 | 39.8 | 59.0 | 21.14 | 5.312 | 780 | 1.49 | 9.18 / 9.46 (47) | 0.01 |  | ~64 Hz (suspect) |
| spectrum | vulkan | 04:36:17 | 15.63 / 29.84 | 57.7 | 11.8 | 4.72 | 0.818 | 285 | 0.08 | 0.98 / 1.48 (79) | 0.02 | 1.93 | ~64 Hz (suspect) |
| spectrum | opengl | 04:36:53 | 15.62 / 30.17 | 56.7 | 13.8 | 2.4 | 0.423 | 285 | 0.04 | 0.89 / 1.10 (63) | 0.02 |  | ~64 Hz (suspect) |
| oscilloscope | vulkan | 04:37:27 | 15.54 / 19.66 | 59.1 | 9.1 | 18.23 | 3.085 | 450 | 0.50 | 3.39 / 3.87 (85) | 0.01 | 2.50 | ~64 Hz (suspect) |
| oscilloscope | opengl | 04:38:03 | 15.54 / 17.52 | 58.9 | 9.4 | 7.28 | 1.236 | 457.5 | 0.20 | 3.01 / 3.53 (66) | 0.02 |  | ~64 Hz (suspect) |
| devcurve | vulkan | 04:38:37 | 15.53 / 29.35 | 58.4 | 10.6 | 11.84 | 2.027 | 330 | 0.24 | 1.73 / 2.02 (88) | 0.0 | 1.73 | ~64 Hz (suspect) |
| devcurve | opengl | 04:39:11 | 11.17 / 12.4 | 89.6 | 0.0 | 10.52 | 1.174 | 435 | 0.18 | 1.62 / 1.74 (211) | 0.01 |  | 90 Hz (valid) |
| sphere | vulkan | 04:39:45 | 15.58 / 30.42 | 56.9 | 13.7 | 9.48 | 1.666 | 330 | 0.20 | 1.33 / 1.80 (80) | 0.03 | 1.41 | ~64 Hz (suspect) |
| sphere | opengl | 04:40:19 | 15.66 / 30.37 | 56.0 | 15.2 | 6.62 | 1.182 | 330 | 0.14 | 2.74 / 3.81 (80) | 0.0 |  | ~64 Hz (suspect) |
| extruded_spectrum | vulkan | 04:40:54 | 11.07 / 12.64 | 89.8 | 0.2 | 13.19 | 1.469 | 480 | 0.25 | 1.44 / 2.37 (132) | 0.12 | 1.35 | 90 Hz (valid) |
| extruded_spectrum | opengl | 04:41:28 | 15.61 / 30.16 | 57.0 | 13.4 | 6.2 | 1.088 | 330 | 0.13 | 1.81 / 2.71 (69) | 0.02 |  | ~64 Hz (suspect) |
| shockwave_grid | vulkan | 04:42:03 | 16.52 / 32.78 | 48.4 | 33.2 | 30.35 | 6.271 | 1470 | 3.32 | 6.80 / 11.09 (74) | 0.01 | 1.07 | ~64 Hz (suspect) |
| shockwave_grid | opengl | 04:42:37 | 16.6 / 32.72 | 47.3 | 36.6 | 27.63 | 5.841 | 1530 | 3.22 | 6.82 / 7.14 (57) | 0.01 |  | ~64 Hz (suspect) |

What the table says. Read the cadence column first.

1. **From 04:35:08 on, 11 of the 14 takes swapped at a ~15.6 ms median, with p90 ~30 ms, on both APIs.** The first
   four takes held 11.1 ms, which is 90 Hz.
   - It hit both APIs, light and heavy modes alike, so it is not a mode's or an API's doing.
   - Likely causes: the operator's displays powering down partway, which they said they would within 15-20
     minutes, or the GPU's deep idle P-state at light load (285-480 MHz).
   - Two takes after 04:35 still held 90 Hz (devcurve OpenGL, Extruded Spectrum Vulkan). So the cause is not a clean
     display-off. **Resolved 12 Dec:** Windows' timer-resolution throttling of the hidden saver (see the correction
     above; fixed in `main.py`).
   - **The fps and late % of the "suspect" rows are not valid.** Retake those rows first when the displays are back
     (E, item 1). Their busy ms a frame is still the saver's GPU busy per drawn frame. It compares across APIs only at
     the same clock.
2. **Extruded Bubble: parity, the canary fixed.** Vulkan takes 5.04 ms against OpenGL's 5.19 ms at full clock, both at
   85-89 fps with 0.4 % late. That is B's result again in a 20 s take.
3. **Bubble: the clearest all-modes lead, and the cadence is valid.** Vulkan's busy time is **5.86 ms a frame against
   OpenGL's 2.44 ms at the same clock** (~1400 MHz): 2.4x. Both ran at 88 fps with 0.1-0.3 % late.
   - In Task Manager terms that is **~52 % against ~22 %** of the 3D engine.
   - Normalised, it is ~3.0 against ~1.2 ms at full clock.
   - A fixed per-frame window extra is ~0.4 ms on Spectrum (item 4), so it cannot explain Bubble's +3.4 ms. **This is
     Bubble's own Vulkan cost.**
   - It also settles D's worry: merged main's native OpenGL Bubble (2.44 ms at 1365 MHz) is at or below Python's
     (1.63 ms at 2775 MHz, about 3.3 ms at 1365 by the linear rule). So native OpenGL Bubble is fine. The earlier
     6.48 ms reading at 1395 MHz on the deletion branch does not repeat and is unexplained; both runs logged
     `backend=opengl`.
4. **Vulkan is busier than OpenGL on every light mode at the same clock:** Spectrum 1.93x, Oscilloscope 2.50x,
   devcurve 1.73x, Sphere 1.41x, Waveform 1.58x. On the heavy modes it is about equal: EB 0.97x, Shockwave Grid 1.07x.
   (Extruded Spectrum's 1.35x is at different clocks.)
   - This is finding 1's fixed per-frame Vulkan window extra: **+0.4 to +1.8 ms a frame at the idle clocks the GPU
     chose.** Linear to full clock that is small, for example Spectrum +0.04 ms.
   - But Task Manager shows the percentage at the clock the GPU chose, so on light modes Vulkan reads about **2x
     OpenGL's percentage**. Lowering it means removing fixed work from the Vulkan frame, not making shaders cheaper.
5. **Shockwave Grid is the heaviest mode after EB, and it is late on both APIs:** ~6 ms busy at ~1500 MHz (~3.3 ms at
   full clock), 47-48 fps, 33-37 % late, 4.5 hitches a minute on OpenGL. Its takes fell in the suspect window, so retake
   them. If it is still late at a 90 Hz cadence, it is a mode cost on both APIs and a candidate for its own item.
6. **Waveform OpenGL is the worst row:** 39.8 fps, 59 % late, 8.9 hitches a minute, and a 27.4 ms median swap gap,
   in the suspect window. Retake it first. For history: 29 Nov's step 4 had Waveform at 52.6 fps on Vulkan against
   83.6 on OpenGL (Current_Plan, Waveform follow-ups).
7. **The window frame timer is no use for Bubble's split.** It reads ~9.8 ms elapsed on both APIs (the surface pass
   alone ~9.7 ms) against 2.4-5.9 ms busy. The window's command buffer stays open for most of the 11.1 ms interval
   with the GPU idle inside it.
   - That is a wait inside the frame: a dependency, a readback, or a query wait.
   - It is sharper on Bubble (7 ms) and EB (~2 ms) than on Spectrum (~0.1 ms).
   - It is worth finding (E, item 2). A frame whose command buffer spans the interval cannot overlap the next, and the
     wait may be where Vulkan Bubble's extra work hides.
8. **dwm.exe's 3D share is 0.0-0.12 % in every row** of the process samples, on both APIs. That differs from the
   0.8 % in trap 8, which was a system-wide `Get-Counter` over a `d1_run --hidden` take. Hidden runs therefore do not
   reliably show DWM's cost. The visible pair stays owed (E, item 3).


### D. How these were measured, and the traps (keep using exactly this)

The one-pass recipe, per mode and API (from the repo root, PowerShell or Bash):

```
.venv/Scripts/python.exe tools/visualizer_live_check.py --mode <mode> --display 1 --seconds 20 \
  --clip logs/visualizer_recordings/anything_mixed2.jsonl \
  --setting 'sources.folders=["D:/Temp/Scratch/SRPSS/wallpaper_usu"]' --setting 'sources.rss_feeds=[]' \
  --setting sources.wallpaper_pools.enabled=false \
  --setting widgets.spotify_visualizer.expanded_display_requested=true \
  --app-arg=--graphics-backend=<vulkan|opengl> --process-samples --gpu-units 15 --label allmodes_<mode>_<api>
```

- `--process-samples` samples the saver **process tree's** GPU engines, CPU and GPU clock into `summary.json` →
  `process`: `gpu_pct`, `gpu_ms_per_frame`, `gpu_clock_mhz`, `cpu_core_pct`, plus `all_3d_pct` (system-wide).
- `--gpu-units N` turns on QRhi's whole-window timestamps
  (`QQuickGraphicsConfiguration::setTimestamps`, read as `lastCompletedGpuTime`) for N seconds.
  `tools/live_check_gpu_units.py <take folder>` writes `gpu_units_summary.json`, where kind `frame` is the
  whole-window frame.
- A 9-mode by 2-API pass is 18 takes, about 20 minutes. The loop that ran it is
  `.artifacts/evidence/performance/native_audit/20261130_tools/allmodes.py`. It is local, because `.artifacts/` is
  git-ignored. It calls the command above per mode and API, reads the two JSON files, and writes one row per take to
  `D:/Temp/Scratch/SRPSS/allmodes.jsonl`. Edit `MODES` to run a subset.

Traps, each learned the hard way today:

1. **Task Manager's percentage is real, and it is the target.** It is GPU busy time at the clock the GPU is running at
   that moment. The operator's 90 % is not a measurement error. Our job is the ms a frame behind it.
2. **Always record the clock.** At a low clock the same work reads as a much larger percentage. Bubble native OpenGL
   read 57.7 % at 1395 MHz; at 2775 MHz the same work would be about half that. Compare ms a frame at the clock, or
   normalise: ms × clock / 2775.
3. **The frame timer is elapsed time, not busy time.** It runs from the command buffer's first timestamp to its
   last, so it includes waits inside the queue. It can read higher than the process's busy ms. After the deletion,
   Vulkan EB's timer read 7.2 ms against 5.0 ms busy. Use the process figure for cost, and the timer only for
   comparisons inside one API.
4. **The process sampler `screensaver_usage.log` `gpu_busy_pct` (process-scoped PDH "GPU Engine") under-reads
   OpenGL.** It read 0.4-2 % where the frame timer implies ~11 %. Use `--process-samples` (the tree), not that log
   line.
   **Revised by the displays-on pass (H1, H3):** the tree's `--process-samples`, `all_3d_pct` and Task Manager
   under-read OpenGL too, by about half against nvidia-smi. Compare APIs only with nvidia-smi `utilization.gpu` at
   `clocks.gr`.
5. **d1_run's `summary.json` "pid" is the launcher's, not the saver's.** The saver is a child with its own pid.
   Attribute per process by the tree, as `--process-samples` does.
6. **Timestamps under another process's GPU load read ~2x high.** That is finding 2. Run quiet or use the process
   share.
7. **20 s is enough.** Steady-state values settle within ~10 s. Do not run 50-60 s takes or repeat passes unless a
   result is borderline. The operator needs the machine.
8. **Hidden runs on Display 1 do not include DWM's composition of the visible window.** Spectrum hidden: the saver's 3D
   share was 5.10 % on Vulkan against 5.00 % on OpenGL, but **dwm.exe's 3D share was 0.80 % on Vulkan only** and absent
   on OpenGL (`D:/Temp/Scratch/SRPSS/gpu_attr_{vulkan,opengl}.txt`; evidence
   `display/d1_run/20261130_attr_spectrum_{vulkan,opengl}/`). So the Vulkan window costs DWM work even hidden. A visible
   window will cost more. This is why the visible pair is owed (E, item 3). The all-modes pass's own process samples
   read dwm at 0.0-0.12 % (C, item 8), so this is not settled.
9. **WPA was not needed for the answer and is not installed.** The frame trace's bins give CPU phases, not GPU engine
   time per queue. The elevated `wpr -start GPU` trace (Spectrum Vulkan then OpenGL, 3.9 GB) was deleted unparsed on
   30 Nov: reading it needed WPA (a download), and the frame timer plus the tree's process samples answered the
   question. Take a fresh one only if E item 3 points at DWM or the present path.

Frame-timer readings for Spectrum, quiet, hidden
(`visualizers/spectrum/live_check/20261130_gpuframe_spectrum_{vulkan,opengl}/`): Vulkan **0.90 ms** a frame, OpenGL
**1.25 ms**. Vulkan is cheaper inside the window on a light mode.

Bubble, quiet, hidden, before the merge
(`visualizers/bubble/live_check/20261130_quiet_bubble_{main_pygl,del_nativegl}/`): Python OpenGL 1.63 ms a frame at 2775
MHz, 90.4 fps. Native OpenGL 6.48 ms at **1395 MHz**, 89.0 fps. Normalised to 2775 MHz that is ~3.3 ms, still about 2x
Python. The frame timers read 9.6 and 10.1 ms, close to the 11.1 ms interval, which is trap 3. C's table does not repeat
this. Merged main's native OpenGL Bubble is 2.44 ms at 1365 MHz, at or below Python's, so this reading is unexplained
and set aside. **Vulkan** Bubble is the outlier (C, item 3).

Waveform Ribbon, Python OpenGL before the merge: 2.47 ms at 1890 MHz, 90 fps
(`visualizers/waveform_ribbon/live_check/20261130_quiet_waveform_ribbon_main_pygl/`). The native take
(`..._del_nativegl/`) was stopped before it wrote its summary. C's table replaces it.

### E. What to investigate next, ranked (pick up here when the displays are back)

Every item serves one critical path: the all-modes GPU cost behind the operator's Task Manager 90 %. The ranking uses
C's table.

1. **Retake C's 11 suspect rows first: ~6 minutes, 20 s each.** That is Waveform, Spectrum, Oscilloscope, devcurve
   Vulkan, Sphere, Extruded Spectrum OpenGL and Shockwave Grid. Use `allmodes.py` with `MODES` cut down.
   - Check that each take's `summary.json` → `swap_gap_ms.median` is ~11.1. If it is not, note the clock and whether
     the displays are on, and do not interpret the take.
   - Then rewrite C's table rows and items 4-6 from the retakes.
2. **Bubble on Vulkan: 2.4x OpenGL's busy time at the same clock (C, item 3). This is the top lead now.**
   - It is Bubble-specific. Its +3.4 ms a frame is too large for the fixed window extra.
   - **Do this while the displays are off: a read-only code read.** Compare what Bubble records and submits per frame
     on Vulkan against OpenGL in `native/core/src`: Bubble's mode content, its scene and backdrop passes, targets.cpp's
     primeForLoad/colourBarriers on Bubble's targets, per-frame buffer and texture uploads, readbacks, query and fence
     waits, and JobService use. Look for anything the Vulkan path does every frame that OpenGL does once.
   - C item 7's in-frame wait (the window's command buffer spans ~9.8 ms against 2.4-5.9 ms busy) is part of the same
     read.
   - **When the displays are back:** a per-pass Vulkan/OpenGL A/B of Bubble at a locked scene. Use `tools/d1_run.py
     --hidden --app-arg=--gpu-pass-timing` and the live check's `--gpu-units` units phase. Compare per-pass busy
     time, not elapsed time (trap 3).
   - The fix went to the 8.2 Bubble tile pass, merged 30 Nov (78c03d1ad; see H7). The per-pass A/B above still
     decides whether Vulkan's extra over OpenGL remains after it.
   - Also owed for Bubble: its P-layer frame 0 against the store.
   - **The code read's result (30 Nov, displays off, read-only; checked by the lead): nothing in Bubble's Vulkan
     path at rest adds anywhere near 3.4 ms.**
     - The Vulkan-only work is small. Rule B's clear draws are ~0.05 ms (ambient target `mode_content.cpp:8362-8369`,
       surface `:8289-8296`). Rule C's primes are at `surfaces.cpp:300` and `mode_content.cpp:8324` (barriers at
       `targets.cpp:142` and `:251`). The same takes' unit data put the ambient unit at 0.041 ms.
     - Ruled out: compute, second-queue jobs (Bubble has no item textures), MSAA (the ambient target is
       single-sampled), readbacks and query or fence waits at rest (`gpu_timer.cpp:481` is the harness's control
       only), queue-ownership transfers, and per-frame re-creation.
     - **Both APIs spend ~99.7 % of the frame's elapsed time inside Bubble's one surface draw:** ~10 ms on each, the
       same size. The gap between elapsed and busy is inside that draw, on both APIs, so it is not Vulkan-only.
     - **Candidate 1, the likeliest.** `widgets/spotify_visualizer/shaders/bubble.frag` loops per fragment over up to
       192 bubbles (`:348`, `:441`, `:495`). It indexes ~15.6 KB of std140 uniform data at runtime:
       `u_bubbles_pos[192]`, `u_bubbles_extra[192]` and `u_bubbles_trail[576]` (`:54-60`). On Vulkan that block is in
       the shared host-visible block buffer (`mesh_buffers.cpp:780`), bound at a moving offset
       (`mode_content.cpp:6261`). On OpenGL it is plain uniforms in the driver's storage. Dynamically indexed uniform
       reads of that size can cost differently per API and driver. No other mode reads this much per fragment.
     - **Candidate 2.** The busy counter may count the two APIs differently. Elapsed is the same on both, while
       elapsed minus busy is 3.9 ms on Vulkan against 7.5 ms on OpenGL.
     - **Confirm when the displays are back:**
       - (a) A Vulkan/OpenGL pair of 20 s takes with Bubble's trail and ghost off, which skips the 576-entry loop. If
         the busy gap falls well below 3.4 ms, it is candidate 1.
       - (b) During one take per API, sample `nvidia-smi --query-gpu=utilization.gpu,clocks.gr --format=csv -lms 200`
         (a read-only query). If both APIs read ~85-90 % utilisation (9.8 of 11.1 ms), the draw really runs ~10 ms at
         the chosen clock on both, and the 2.4x is the counter. That would also be the operator's Task Manager 90 %.
       - `--gpu-pass-timing` cannot split the surface unit on Vulkan, because the run-parts split is OpenGL-only
         (`mode_content.cpp:8156`).
     - **The lever, either way:** a per-fragment loop over 192 bubbles across a 4K card is Bubble's real cost on both
       APIs. Culling bubbles per tile or per bounding region before the fragment loop, or moving the block to a
       storage buffer, would be lossless and long-term. It is the 8.2 Bubble successor's first candidate, after (a)
       and (b). It needs the operator's approval of any visual change: parity with stills.
3. **The visible pair: owed, and relevant.**
   - Why: the operator reads Task Manager on a visible window, and C item 8 shows the hidden runs do not reliably show
     DWM's share.
   - What: for Bubble, EB and Spectrum, run 20 s visible and 20 s hidden per API on Display 1 only (never Display 0).
     Use `tools/d1_run.py`, without and with `--hidden`.
   - Record system-wide `all_3d_pct` and dwm's share. Use
     `.artifacts/evidence/performance/native_audit/20261130_tools/gpu_attr.ps1 -Api <api> -Out <file>` (a 45 s
     hidden Spectrum take; drop its `--hidden` for the visible side). Its method is `Get-Counter '\GPU
     Engine(*)\Utilization Percentage'`, grouped by pid and engine.
   - The earlier load-taken pair said visible adds ~1.2 ms a frame (finding 1). Re-measure it quiet.
   - **CORE RULE: diagnosis only.** Present mode, swap interval, vsync, the pacer and the 90 Hz cadence are off limits.
     If the cost is DWM's composition of the Vulkan swapchain, report it with numbers and the operator decides.
4. **The fixed Vulkan window extra on light modes:** +0.4 to +1.8 ms a frame at idle clocks, and ~2x OpenGL's Task
   Manager percentage (C, item 4; finding 1).
   - Read what the Vulkan window adds per frame and OpenGL does not: Qt Quick's own render pass around the native
     item, the composite, the surface clear draw, rules B and C's barriers (at most ~0.3 ms), and the present.
   - Keep the beginExternal/endExternal escape hatch (operator).
   - This read can also run while the displays are off.
5. **Shockwave Grid, late on both APIs** (C, item 5). Only if E item 1's retake keeps it late at 90 Hz.
6. **Finding 3d: EB's shells, ~3 ms, unattributed.** This needs per-draw data, which means RenderDoc or Nsight
   Graphics. Those are downloads, so the operator's yes comes first. EB-only, and EB is now at parity, so this is lower.
7. **EB's engine-worker tick, 3.9 ms (B).** CPU. Check it only if EB is late on CPU.
8. **The swap-gap attribution** (Current_Plan's step-6 note: ~0.4-0.9 s gaps about 410 ms after a mode switch). CPU
   side first.
9. **Side defects from the deletion report:** the Mist/Floor `preview_hidden` native port.

Not on the list, deliberately:
- **EB glint speckle:** accepted by the operator, never chase it.
- **Rules B and C:** at most ~0.3 ms together. They exist because of Qt 6.12.0 QRhi defects (a137e1087); the escape
  hatch stays.
- **3a:** rejected.

### F. Tools and files

| What | Where |
|---|---|
| Live check (the recipe) | `tools/visualizer_live_check.py` (`--process-samples`, `--gpu-units`) |
| Frame-timer summary | `tools/live_check_gpu_units.py <take folder>` → `gpu_units_summary.json` |
| CPU cycle phases | `.artifacts/evidence/performance/native_audit/20261130_tools/cycle_phases.py <repo root> <takes...>` |
| Hidden or visible D1 runs | `tools/d1_run.py` (`--hidden`, `--app-arg=--gpu-pass-timing`, `--clip`) |
| Frame-trace dumps (Spectrum) | `D:/Temp/Scratch/SRPSS/gput_{vulkan,opengl}.txt`; takes `display/d1_run/20261130_gput_spectrum_*` |
| WPR GPU trace (unparsed) | `D:/Temp/Scratch/SRPSS/etw/vk_gl_spectrum.etl` (3.9 GB); takes `display/d1_run/20261130_wpr_spectrum_*` |
| Per-process GPU attribution | `D:/Temp/Scratch/SRPSS/gpu_attr_{vulkan,opengl}.txt` |
| The all-modes rows | `D:/Temp/Scratch/SRPSS/allmodes.jsonl` |
| The earlier audit evidence | `.artifacts/evidence/performance/native_audit/` (`20261130_summary/triage_and_parity.md`) |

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
- **8.9 [EB-only]: per-pixel cuts in the backdrop or defocus.** Not justified by these figures. The mode is not over
  budget against Python.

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
