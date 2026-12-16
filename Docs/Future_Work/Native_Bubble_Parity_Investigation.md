# Native Bubble parity investigation

## Summary

The investigation into how closely the native Bubble matches the Python one: the remaining pixel differences, the causes
already ruled out and the measured frame timing. The upload fault it found is fixed. It stays as the evidence for the
Bubble boxes still open in the native modes checklist.

## Index

- [Scope and status](#scope-and-status)
- [Reproduced owner residual](#reproduced-owner-residual)
- [Ownership and eliminated explanations](#ownership-and-eliminated-explanations)
- [Light-composition control](#light-composition-control)
- [Reflected CPU packing and live upload](#reflected-cpu-packing-and-live-upload)
- [After the unsigned-vector repair](#after-the-unsigned-vector-repair)
- [Fade and geometry controls](#fade-and-geometry-controls)
- [Input-346 component capture](#input-346-component-capture)
- [Mask antialias repair: accepted](#mask-antialias-repair-accepted)
- [Display 1 HUD timing control, 23 Nov 2026](#display-1-hud-timing-control-23-nov-2026)
- [Current-source scene-switch checks, 23 Nov 2026](#current-source-scene-switch-checks-23-nov-2026)

## Scope and status

The live acceptance sequence is `Current_Plan.md` item 8b, N5.1 Bubble; the common pixel rule is D12 in `Docs/Future_Work/Native_Core_P3_Decisions.md`. The unsigned-word upload defect is repaired, and owner rule (a) passes under D12's Bubble scatter (what is still open is in the plan box). This document retains the classification, failed avenues and remaining evidence without changing the tolerance. Bubble's native route is registered and offered on Vulkan since 17 Nov (rule (b) passed); its live run, long-take rule (b), cost and rehearsal gates remain in the plan.

## Reproduced owner residual

The unrepaired baseline (`.artifacts/evidence/native_core/n5_1_bubble/20261116_current_rule_a_7d7fe160a/native_render_parity.json`, `reproduction_metadata.json` and the six input-244 PNGs beside them) reruns the retained variant-a rule-(a) comparison through the dormant owner on official module7d7fe160a. It is Python versus native OpenGL at the display placement, 1920 × 1080, actual DPR1.5, device-aligned origin(30,30),5.5 seconds and the full549-input sequence. Each path drew549 frames; native published360, with the mode switch at input337. It reproduces both the earlier b1451eb11 replay and the retained historical result exactly:350 differing inputs,3,423,997 differing pixels and maximum difference8 levels. The judge fails215 frames; the worst frame has101 ties and8 flips. This is not accepted parity. The original executed helper is retained with each current baseline.

The retained source review and CPU analysis are in `.artifacts/evidence/native_core/n5_1_bubble/20261116_residual_source_review/research.md` and `retained_analysis.json`; the earlier owner receipt is `.artifacts/evidence/native_core/n5_1_bubble/20261115_rule_a_variant_a/`. The inputs are generated from the canonical settings spec, not a frozen preset. In the retained breakdown, steady frames account for 328 differing inputs and 7,240 differing pixels (532 above one level); fade frames account for 22 inputs and 3,416,757 pixels (57 above one level). Most differences are one-level fade/composite differences; the maximum and the rule failures still require classification.

At input 244, 47 pixels differ: 41 by one level, four by two, one by three and one by eight. The six pixels above one level cluster at x 251–255, y 347–354 in the retained 739 × 529 region. The maximum at (253, 354) is Python RGB `[208, 56, 98]`, native `[208, 50, 106]`. Its entire 5 × 5 reference neighborhood spans only `[1, 9, 12]` levels across the three channels, so its 3 × 3 neighborhood cannot satisfy D12's 32-level content-edge criterion. It is also adjacent to other differences, not an isolated tie. The retained images are RGB; alpha, per-pixel mask and ambient-attachment readbacks were not retained. Do not broaden the tolerance or call this an allowed edge on these figures.

## Ownership and eliminated explanations

`rendering/quick/visualizer/implementations/bubble.py` builds the shared frame and draws ambient points and hero mask before the final Bubble pass. `rendering/quick/visualizer/native_route.py` declares the same point/mask shader files, target formats (RGBA8 coverage and RGBA16F light), streams and final shader. `bubble_native_schema.project` consumes the same frame values and ambient payload. Source review found no separate simulation or authored-data owner.

- The mask's custom erase blend is wired: `parsePassTargetState` preserves the custom output state, `outputBlend` selects it, and geometry pipeline construction supplies it to `setTargetBlends`. A serialized preset label of `replace` is not evidence that the custom erase was omitted. Source inspection does not substitute for inspecting the actual built pipeline and attachments.
- Both paths in the current rule-(a) comparison draw instanced quads. The earlier `.artifacts/evidence/native_core/n5_1_bubble/20261115_quads_vs_points/figures.json` compares Python points with quads; it cannot explain or authorize the present native-versus-Python quad residual. Its old light-error script uses an absolute 1/255 threshold despite an FP16-step comment; those figures do not prove ULP parity.
- Python's ambient allocation is exact while native targets may round allocation to 64-pixel buckets. `widgets/spotify_visualizer/shaders/bubble.frag` maps through actual texture size, clamps to content texel centers and accounts for row convention. This is a real path difference worth isolating, not an established cause. RGBA16F on both paths alone establishes neither equal sums nor unequal sums.
- The retained run used DPR 1.5, not DPR 1. Neither a point-coordinate difference nor a presumed shader compiler/orientation defect is established by the current images.

## Light-composition control

The retained no-final-light run is `.artifacts/evidence/native_core/n5_1_bubble/20261116_current_rule_a_7d7fe160a_light_disabled/`. It changed only `u_ambient_light_enabled` on the projected record; the attachment remained allocated and drawn. The original helper's raw tuple/list comparison reported the `native_projected_record_only_light_differs` guard false, so its original failed receipt remains failed. Independent persisted-wire inspection (`posthoc_wire_guard_inspection.json` and `light_wire_and_geometry.json`) confirms that the serialized projected record differs only in that switch; position and additional-scalar mutation controls reject changes. This makes the retained images useful as a pixel reference, not a retroactive successful diagnostic.

The no-light comparison still fails: 346 differing inputs, 3,467,030 differing pixels, maximum eight levels and 208 failed frames. Input 244 retains six pixels above one level and a maximum of eight, so suppressing final light composition alone did not remove the cluster. This does not exclude other light/coverage interactions or establish the upload defect below as the sole cause of all residuals. The corrected capture-guard helper's CPU-only self-check (`capture_guards_self_check.json`) passes all 16 checks, including finite data, mutation, provenance and guard-failure negatives; the corrected helper has not been run on GPU. The planned attachment probe was deliberately not launched after the more decisive upload evidence below.

## Reflected CPU packing and live upload

`.artifacts/evidence/native_core/n5_1_bubble/20261116_block_oracle/` retains the canonical input-244 block oracle, independent Python packing, reflected layout, negative control and raw bytes. The GPU-free `mode_blocks` comparison passes all 3,552 compared shader-read bytes: 49 positions/extras, 147 trail.xyz samples, two addressable class words, enabled ambient size and scalar/style fields; reflected offsets and ambient non-core settings agree. A serialized position mutation is caught. This proves CPU packing for those checked spans, **not GPU upload**. It excludes inactive array tails, intentional conventions and target-size fields: `mode_blocks` supplies no per-pass target sizes, while a live draw does (the helper supplies overall 630×420 rather than the actual ambient 618×408). That helper limitation is not a live target-size defect. It also does not prove shader evaluation, attachment rendering, blending or pixel parity.

A later synthetic debug draw isolates 841 active scalar values into an R32F target, with class words split into exactly representable 16-bit halves. It uses the canonical BubbleDraw declaration and captured record; baseline, real serialized position and class-word mutations, and restoration are retained in `upload_opengl.json` / `upload_opengl.npz` and `upload_vulkan.json` / `upload_vulkan.npz`. On OpenGL, columns 835 and 836 read **0 and 0** instead of **34114 and 1** for baseline class word 1 (99650). Toggling that word's bit 16 changes the expected word to 34114, but the OpenGL class-word negative control does not change the corresponding output. Position mutation and restore controls work, all rows agree, and records/readbacks/retirement checks pass. The Vulkan run matches all 841 values for baseline, both mutations and restore, including the class-word negative control; validation has no unexplained findings. This debug draw is strong evidence of an OpenGL upload defect, not by itself proof that it explains every Bubble pixel difference.

The independent CPU investigation (`upload_cpu_investigation.json`, `UPLOAD_INVESTIGATION.md` and retained `qrhigles2.cpp`) confirms the reflected `uint[4]` member at offset 192 with std140 stride 16. Native CPU bytes contain baseline `[1627389967, 99650, 0, 0]` and mutated `[1627389967, 34114, 0, 0]` exactly. In pinned [Qt 6.12.0's OpenGL QRhi source](https://github.com/qt/qtbase/blob/v6.12.0/src/gui/rhi/qrhigles2.cpp), the signed-int array branch depads and uploads its array, whereas the unsigned-int branch at lines 4815–4817 uses `glUniform1ui` once and ignores the array dimension. This predicts word zero being uploaded while later unsigned scalar-array elements remain zero; it explains the observed debug-draw behavior without blaming the CPU packer or its address arithmetic.

The Vulkan debug run reports five attributed Qt-A findings and zero unexplained validation errors or warnings; its registry-loader warning is recorded separately. All checked resources and hosts retire. The OpenGL run inherited `QSG_RENDER_LOOP=threaded`; it is recorded as an existing harness environment condition, not a newly added configuration or a clean-environment timing claim. These are correctness probes, not benchmarks.

One canonical `uvec4` preserves the same four-u32 record and avoids the broken array upload, with exact record-sequence-to-vector admission at the shared owner. Refuse multi-element unsigned/bool uniform arrays under the current portable contract; declared length-one arrays remain supported and storage buffers are outside that restriction. The upload and generic vector controls have since passed on the matching official module as recorded below; the original owner parity gates remain open. Preserve exact 32-bit words and fail-closed type/count/range handling; do not route them through float or silently add a backend fallback.

The source review's `reproduce_owner.py` and the executed copy beside the current baseline preserve the process-local dormant-registration method; they do not register Bubble in product settings. (Registration followed on 17 Nov, once rule (b) passed; see the opening paragraph.)

## After the unsigned-vector repair

Official run 43947998973 (token `20261116_221602_505868`) installed the c53 module. The retained 841-value Bubble upload control in `.artifacts/evidence/native_core/n5_1_bubble/20261116_upload_vector_candidate/` passes all 15 guards on each of OpenGL and Vulkan, including serialized position and class-word mutations and exact restoration. Vulkan records five attributed Qt-A findings and no unexplained errors or warnings. This proves the exercised unsigned-word upload repair; it does not establish full Bubble pixel parity.

The generic unsigned-vector runtime round in `.artifacts/evidence/native_core/n3_2/20261116_unsigned_vectors_identifier_fixed_c53/summary.json` passes on both APIs, with 35 checks each, including last-component mutation controls and restoration. Vulkan has three attributed Qt-A findings and zero unexplained errors or warnings. The earlier `20261116_unsigned_vectors_c53e3fe27/summary.json` is retained as a failed fixture receipt: its camel-case record identifier was rejected before the intended GPU round. A real native-admission test now covers that identifier rule; the failed receipt is not counted as proof.

The original 549-input owner replay on c53 remains **FAIL** (`.artifacts/evidence/native_core/n5_1_bubble/20261116_current_rule_a_c53e3fe27/native_render_parity.json`). All 549 Python reference hashes match the old baseline. Across steady frames, differences above one level fell from 532 pixels to zero; 2,440 pixels still differ, all by one level. Fade frames still contain 3,416,717 differing pixels, including seven above one level across three inputs, maximum five. Overall the run has 344 differing inputs, 3,419,157 differing pixels and 90 failed judged frames, down from 215 in the old receipt. The largest tie count is 34, with one flip. These are measured results under the existing judge, not a tolerance concession or an acceptance.

The remaining steady ties and fade differences are under independent UV/coordinate investigation. No further source fix is established by the upload control. (On 16 Nov Bubble was still dormant; it was registered on 17 Nov, after the mask repair below.)

## Fade and geometry controls

The passive c53 capture (`.artifacts/evidence/native_core/n5_1_bubble/20261116_passive_fade_c53/`) passes 28/28 diagnostic guards, with all 549 Python and native frame hashes equal to the corresponding c53 baseline. At inputs 244 and 346, actual Python inherited opacity was 1; shader fades were respectively 1 and 0.5623960000000068, matching the submitted native card fades as float32. Thus a noncommuting inherited-opacity difference is ruled out **for this fixture**. The source-level contract for non-unit inherited opacity remains a separate, nonblocking plan follow-up.

The quad control (`20261116_quad_fade_c53/`, summarized with the passive run in `20261116_fade_composition_review/summary.json`) passes 32/32 diagnostic guards. All 549 Python hashes remain exact, native counts and data match, an own-vertex four-vertex strip was submitted, and the temporary registry change was restored. Native output changes, but rule (a) still fails 44 frames versus the c53 baseline's 90. Steady differences are 1,319 one-level pixels across 279 inputs; the worst tie count is 20. Fade has 3,416,706 differing pixels, three above one level across two inputs, and the same worst input 346 at a maximum of five levels. Overall there are 301 differing inputs and 3,418,025 differing pixels. The control combines quad geometry with `itemClipMatrix` rounding; it does not isolate those effects, authorize a production geometry change or establish full parity.

The input-346 ambient coverage component capture and its failed diagnostic guards are recorded below. The existing D12 judge and all N5.1 acceptance gates remain in force.

A second source review traced the actual `passTargetSizes` → `packFrame` → `valueTargetPixels` path: both native ambient passes receive 618 × 408, not the 632 × 422 surface or the 640 × 448 allocation bucket. The native GL viewport/scissor is (0, 40, 618, 408), versus Python's (0, 0, 618, 408). Under F1's Y reflection the examined native y = 132.5 and Python y = 315.5 sum to the even allocation height 448, so ideal 2 × 2 derivative row groups align. This source trace identifies no target-size or row-pair fix; it is not live uniform-byte or attachment proof. At input 346, the CPU-mapped bad pixel (266, 143) is at content (215.5, 92.5): it overlaps non-glowing micro point 23 (center 217.8080, 93.36158; radius 3.42869674; radial value 0.7185186) and lies 0.08594342 px outside opaque hero 31's edge (radius 12.02772). An initial PowerShell `Math.Clamp` overload rounded the radius to 3.5; explicit doubles corrected it. These are CPU geometric facts, not evidence of the actual attachment values. The later component capture and its limitations are recorded below.

The extra RGBA8 intermediate has a conditional error bound, not a blanket explanation for the five-level residual. If source RGB, alpha and destination are identical and finite, blending/clamping is identical and non-sRGB, normalized writes round to nearest, and no filtering/resampling intervenes, native stores `p = Q(alpha * color)` and `A = Q(alpha)` before composing `p + (1 - A) * destination` at opacity one. The two stored rounding errors contribute at most one 8-bit level before final rounding, giving a conservative final bound of two levels. Five levels cannot follow from that step alone under those assumptions. Fragment values, filtering and all conversions have not been proved identical, so this is not a general exclusion of quantization or a reason to change formats or tolerance.

For input 346, source review finds gradient, outline, specular and pop color alphas all equal to 1: `combined_a`, `lit_a` and hero alpha therefore remain 1 until final `u_fade`, with no small denominator to amplify the difference. Estimated background/hero RGB is about [208, 48, 50.736], and non-rainbow micro point 23 is about [208, 96, 48] before glint. A green-only error is consistent with a coverage discrepancy, but does not prove one. A CPU float32 evaluation using the same ideal incoming UV gives native bucket center (215.49999237, 132.50001526) and Python (215.49999923, 315.50000095), versus ideal centers (215.5, 132.5) and (215.5, 315.5). This formula-only error is about 1.5e-5 texels and, assuming identical texels, below 0.01 RGBA8 source byte before later mixes. Actual GPU varyings remain unproved; the later attachment capture is recorded below.

## Input-346 component capture

The diagnostic receipt `.artifacts/evidence/native_core/n5_1_bubble/20261116_20261116_components_346_c53/component_capture_metadata.json` and its NPZ are **FAIL**, with 66 of 68 guards passing. All 549 ordinary Python and native hashes match the c53 baseline; capture and restored final input-346 frames are exact, wrappers are restored and resources/hosts retire. One failed guard compared the whole submitted program including its top-level generation, which changed from 1 to 3 during capture and restoration although the semantic program was identical. The other expected reference mask action at a suspected overlap edge, but the actual reference edge remained unmasked. Neither guard is retroactively passed.

The retained 618 × 408 pre-mask coverage attachments are byte-identical. Post-mask coverage differs at six texels, by up to 77 RGBA8 levels; post-mask light differs at 77 texels, maximum 0.00006103515625, while both light values are zero at the two examined maximum-coverage coordinates. At content texel (215, 92), both pre-mask values are [142, 66, 33, 174]; reference post-mask is unchanged while native post-mask is [79, 37, 18, 97]. At (219, 92), both pre-mask values are [79, 36, 18, 96]; reference remains unchanged and native post-mask is [53, 24, 12, 65]. These observations localize a post-mask attachment difference in this failed diagnostic; they do not alone prove its raster or blending cause or establish owner parity.

The corrected diagnostic must compare semantic program restoration separately from the expected generation change, and demonstrate reference mask action at a known interior source point rather than assuming action at the suspected boundary. A second review is examining exact quad bounds and the F1 raster-fill hypothesis; neither is established as the cause.

The separate v2 replay (`20261116_components_346_v2_c53/`, helper SHA `c51229632448025a048dc4e1f510146476164ac16f3888ce6f7ff82b4d26b32a`) passes all 69 diagnostic guards and reproduces the same attachment figures. One native render completed its fresh readback. All 549 ordinary hashes on both paths and capture/restored final images remain exact. Interior texel (217, 93) goes from [15, 7, 3, 18] to zero on both paths; the disputed edge is an observation rather than a prescribed result. The original 66/68 receipt remains failed.

All six coverage differences are at row 92, columns 215–220. Float32 source emulation places hero 31's quad edge at content y=92.49953699, only 0.00046301 pixel from the disputed centres. Python/native window edges are 315.50046301 and 132.49953699, reflecting across allocation height 448. Fixed-grid models with 4–10 fractional bits snap these to pixel centres; actual driver precision has not been measured. [Khronos ARB_clip_control issue 9](https://registry.khronos.org/OpenGL/extensions/ARB/ARB_clip_control.txt) explicitly permits polygon edge inclusion to differ under Y reflection; [OpenGL 4.6 section 14.6.1](https://registry.khronos.org/OpenGL/specs/gl/glspec46.core.pdf) requires consistent shared-edge ownership, not reflection-invariant coverage. This strongly supports raster truncation at the exact-radius quad boundary, without proving the driver's precise edge arithmetic.

The next bounded candidate expands the shared canonical mask quad to cover the existing fragment antialias support and rescales `vUnitCircle` so its physical circle remains unchanged. A two-texel half-extent margin conservatively covers the distance derivative's support; include the fragment's 0.0001 normalized floor for exceptionally large radii. This changes neither occluder records nor fragment SDF, blend, simulation, authored settings or backend conventions. It deliberately permits formerly truncated Python edge coverage, so it must prove record identity and confine reference changes to the exposed antialias fringe before any landing. It is a correctness candidate, not an output-preserving optimisation or an accepted parity result.

## Mask antialias repair: accepted

The candidate is accepted (17 Nov). Two archives of the canonical owner's Python frames on the c53 module (`20261117_mask_reference_old_control`, old vertex source composed into Python only, and `20261117_mask_reference_current`) pass all their owner checks; the old control reproduces all 549 retained c53 Python hashes exactly and both runs produce the same native hash series. The candidate changes 3,862 Python pixels across 342 inputs (3,556 by one level, maximum nine). A CPU gate over the rendered RGBA (`20261117_mask_fringe_gate/fringe_gate.json`) places every changed pixel within 1.32 px of a live hero occluder's exact circle, mapped through the retained content rect and DPR (gate: two texels of derivative support plus one of bilinear sampling); displacing the circles by eight pixels fails 2,454 of them. The worst crop (input 218) shows short straight segments where the old quad edge was tangent to the circle. The shipping Python Bubble's change is therefore only the restored antialias fringe.

With the repair on both paths, rule (a) fails 89 frames (was 90): steady differences above one level stay at zero, fade differences above one level fall to five pixels across two inputs with a maximum of two (was seven, maximum five). Every steady failure is the tie count. The steady residual (`20261117_steady_residual_classes/steady_classification.json`) is 2,430 one-level pixels over 322 inputs: 1,908 isolated, 2,222 single-channel, 2,374 distinct locations across the whole content area, median 3x3 reference range five levels, 974 on ambient sprites, 225 within two pixels of a hero edge, 1,282 on neither, worst frame 34. That is D12's scatter signature; Bubble's tolerance admits none, so the bound is the lead's decision (plan box).

## Display 1 HUD timing control, 23 Nov 2026

The twelve 45-second D1 live checks used the same recorded take and copied Visualizer settings. PERF sampling and frame
tracing were active on both arms. The text-enabled arms recorded 38–39 HUD writes, while the suppression arms recorded
zero. Counts below are Qt frame-begin gaps over 16.7 ms in the steady window.

| Backend | HUD text enabled | HUD text suppressed | GPU utilisation medians, enabled / suppressed |
| --- | ---: | ---: | ---: |
| Vulkan pair 1 | 15 | 27 | 39% / 39% |
| Vulkan pair 2 | 48 | 18 | 70% / 38% |
| Vulkan pair 3 | 15 | 10 | 36% / 36% |
| OpenGL pair 1 | 7 | 7 | 39% / 38% |
| OpenGL pair 2 | 11 | 11 | 67% / 70.5% |
| OpenGL pair 3 | 9 | 5 | 38% / 38% |

The two comparable Vulkan pairs moved in different directions. Pair 2 ran at different GPU loads. GPU clock medians for
this sequence were 2175–2775 MHz. The earlier downclock question remains open. The current samples do not identify the HUD
text writes as the owner of the residual. Evidence is under
`.artifacts/evidence/visualizers/bubble/live_check/20261123_layer_t_hud_ab/analysis.json`.

The 23 Nov current-source variant-a cold window reproduced only the previously accepted two-pixel exception at input 22
of `nightsolong_acousticsoft1`. The pixel coordinates, Python and native values, and mask classification match the 21 Nov
receipt exactly. The shortened replay used the same first 90 scripted inputs as the full take. Receipts are under
`.artifacts/evidence/native_core/fast_proof/20261123_bubble_tracked_recheck/` (prefix proof) and
`20261123_bubble_cold_prefix/native_render_parity.json` (rule verdict). D12's bound and the accepted exception are unchanged.

## Current-source scene-switch checks, 23 Nov 2026

The Normal Bubble port has the operator's accepted parity under D12's bounded rules. The current follow-up checks the
known fade edges. The four targeted direction-offer runs drew 324 inputs each from the same Studio script. Input 337 is
the only failing frame in each run, at display and overscan. Each verdict lists one remaining non-isolated masked tie. At display, the
past-one-level coordinates and values form subsets of the earlier input-337 failures. The overscan runs extend the
coverage with the authored half-device-pixel placement. The acceptance limits are unchanged.

The offer result and frame crops are in `.artifacts/evidence/native_core/fast_proof/20261123_bubble_fade_offers/`.
`20261123_bubble_tracked_recheck/` retains the cold-prefix proof and both transcripts. Use these current-reference
comparisons when investigating the switch. Historical fullscreen captures reflect earlier density and breathing settings.

For later optimization, the [compact parity and timing archive](../../.artifacts/evidence/native_core/n5_1_bubble/20261123_parity_timing_compact/bubble-parity-and-timing.zip)
contains the 12 raw timing traces, applied settings, timing samples, current parity reports with hashes, the failing crops,
and a verified SHA-256 manifest. The full source receipts remain in their run directories.
