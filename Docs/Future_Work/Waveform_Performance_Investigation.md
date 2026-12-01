# Waveform performance investigation

Current_Plan.md 8.5 owns sequencing. This document owns findings, rejected explanations and bounded experiments;
it is not acceptance of a rendering or reactivity change. The initial protected High/Vulkan L/P reference milestone
is complete (Fast_Reactivity_Baselines.md 18.7 owns Waveform). Timing/source-emission/live/physical gates stay separate.

## Constraints and starting evidence

Investigate and document before implementation (operator, 1 Dec). Preserve authored 90 Hz logical cadence,
Qt Quick scheduling, swap/vsync/pacer, settings ownership, appearance, reactivity and lifecycle. DLSS/FSR is permitted
under Performance_Optimization_Contract.md but is a later route; start with measured waste, churn and Vulkan costs.
No live saver, load run, audible playback or operator intervention is needed for the hidden work below.

- Historical 29 Nov Display 1 take: Waveform Vulkan 52.6 draws/s versus OpenGL 83.6 from 90 revisions/s; Sphere on
  the same Vulkan loop reached 89.8 draws/s. This points to mode-specific work, not a universal Vulkan-driver cap,
  but does not identify the current bottleneck. Current_Plan.md Waveform follow-ups owns the retained trace paths.
- Historical attribution floor 1.66 ms, floor_prepass 0.94 ms and ribbon_resolve 0.63 ms, with a CPU-bound 63 fps take,
  are leads only. Do not combine them into a current baseline or assume GPU work limits live draw rate.
- Accepted Waveform L/P uses the frozen LF fixture SHA
  `96de67d43ff77906d80d8cc332efd6d44e348228cfe184917b724d792ce82048`. Its 63 undrawn priming inputs are legitimate.
  Exact native draw checks proved there are no extra texture-wait material frames; do not retune/remove priming.
- The retained 900-input expanded delivery has 837 drawn inputs, 569,152 bytes per record and 476,380,224 record bytes.
  This is a concrete byte count, not proof of avoidable copying or a live bandwidth bottleneck. Trace construction,
  publication and consumption separately before proposing a schema/transport change.
- Native resources are prepared through the production owner. Floor image upload in native_route.waveform_resources
  is a resource callback, not proof of a per-frame upload. Investigate invalidation frequency before caching anything.

## Ranked questions before a fix

1. CPU owner/record construction or copying may explain the historical mode-specific draw deficit. Measure the
   production owner and native route separately from recorder hashing, disk writes and Python harness overhead.
2. GPU floor/pre-pass/reflection/transparency work may dominate the frame at actual expanded geometry. Use existing
   per-pass Vulkan timing to rank costs before inspecting shader work or reducing any pass.
3. Resource/pipeline/target churn or Vulkan synchronization may add avoidable work. Require counters/source ownership
   and a measured change; do not infer churn from one-time preparation or GPU utilisation alone.

These are hypotheses, not findings. Hidden native cost excludes production Qt cycle delivery and presentation.
No scheduling, cadence, fidelity, target-resolution or upscaling change is admitted by these hypotheses.

## C01: current hidden GPU attribution, before implementation

Status: passed once, no implementation change. Raw report:
`.artifacts/evidence/native_core/waveform_performance/20261201_c01/cost_vulkan_card.json`.
Reuse `.artifacts/scratch/reactivity_resume/waveform_stage_eligibility` (900 original inputs, actual expanded
3840×2160 display, DPR 1.5/default). Its historical CRLF settings fixture is parsed-JSON-identical to the accepted LF
fixture; `20261201_waveform_stage_native/fixture_format_receipt.json` records that normalization. This is diagnostic
reuse, not a new baseline or a provenance restamp. Keep `--scale card` so the actual delivered owner geometry is used.

```powershell
.venv/Scripts/python.exe -m tools.visualizer_replay.native_stream_cost --deliveries .artifacts/scratch/reactivity_resume/waveform_stage_eligibility --api vulkan --scale card --start 180 --warm 60 --out .artifacts/evidence/native_core/waveform_performance/20261201_c01
```

The maintained tool uses 60 actual warm draws then 240 per-unit and 240 whole-record samples without pixel readback.
Require all tool checks, no timer over-capacity, module identity, actual target size, GPU state before/after and clean
teardown. Preserve raw report. Unit and whole blocks use different successive inputs; do not treat their difference
as a paired optimisation result. Record any refusal before retrying. No repeat is justified without an unresolved
measurement issue or an implemented candidate.

After C01: inspect the largest observed pass and CPU owner/transport leads. Document the next exact measurement,
what would falsify each leading theory, and the smallest candidate only after evidence identifies the owner.
Any exact candidate uses the affected stored L/P cases; intentional response/visual changes follow Fast guide 11.1.
Run the complete Waveform comparison once at the end of the optimisation pass, never unrelated modes.

### C01 findings and limits

The actual item is 3798×2118 px; the hidden host is 3822×2142. All six checks pass, 60 actual warm draws, 240
per-unit frames and 240 whole-record samples, no timer overflow or draw/refusal error, clean Vulkan teardown.
ABI 57/Qt 6.12.0 release module is loaded. The existing loader registry warning remains visible in the report;
validation error count is zero. No renderer fallback occurred.

| Native unit | Median ms | p90 ms |
| --- | ---: | ---: |
| floor | 1.7900 | 1.9732 |
| floor_prepass | 0.6728 | 0.6758 |
| ribbon_resolve | 0.3758 | 0.3840 |
| sky | 0.2990 | 0.3031 |
| ribbon_body | 0.2191 | 0.2232 |
| sky_mirror | 0.1044 | 0.1065 |

Unit sum median/p90 is 3.9387/4.1560 ms; whole-record median/p90 is 3.8127/4.0396 ms. Floor plus pre-pass accounts
for about 63% of the unit median sum. This ranks the floor first for subsequent GPU source investigation.
It does not explain the historical ~19.8 ms production swap gap by itself. The hidden path excludes production
CPU owner work and Qt delivery/presentation; its draw rate is not product FPS.

The 4090 was initially P8 (210/405 MHz) and ended P0 (2775/10501 MHz); clocks were not pinned or sampled for every
frame. Treat this as attribution, not a stable before/after performance baseline. Do not claim the old timings
improved, compare unit/whole blocks as identical input, or predict a live utilisation saving.

## C02: bounded CPU attribution, before implementation

Status: prepared. Profile one 660-input CPU-only delivery using the accepted LF fixture at actual expanded geometry.
Separate cProfile cumulative/self time for production owner/update, waveform_native_schema.project,
waveform_pass_values and NativeLayout.pack from recorder/file I/O, JSON loading, hashing and imports.
The recording is local and the QApplication is offscreen; native rendering and playback are not started.

```powershell
.venv/Scripts/python.exe -m cProfile -o .artifacts/evidence/native_core/waveform_performance/20261201_c02/cpu.pstats -m tools.visualizer_replay.native_record_identity --mode waveform_ribbon --recording anything_mixed2 --seconds 10 --settings-file tools/baselines/reactivity/settings/waveform_tier2_fixture.json --delivery-only --capture-end-input 660 --presentation expanded --display-pixels 3840 2160 --dpr 1.5 --display-style default --deliveries .artifacts/scratch/reactivity_resume/waveform_c02 --out .artifacts/evidence/native_core/waveform_performance/20261201_c02/capture
```

Require 660 original inputs, 63 legitimate priming inputs and 597 drawn, no route/resource failures. Profiling
instruments Python calls and this recorder serializes records to disk: none of its aggregate wall times is live
frame latency. An expensive owner/projection function is a lead for a production-shaped micro-measurement, not
authority to change the schema, bypass validation, cache mutable state or alter the cadence.
