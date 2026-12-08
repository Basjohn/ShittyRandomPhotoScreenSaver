# Waveform performance investigation

Current_Plan.md owns sequencing. This document owns findings, rejected explanations, bounded experiments and
explicit slice acceptance below; a proposed experiment alone is not acceptance. The initial protected High/Vulkan L/P reference milestone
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
  Exact native draw checks proved there are no extra texture-wait material frames. Priming was retuned on the
  operator's go-ahead (8 Dec, step 6: 32 idle knots a step, not 4; Current_Plan.md 8.W (b)): a new capture from
  this fixture has 7 undrawn priming inputs, not 63; captures made before it keep their 63.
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

Status: completed. Profile one 660-input CPU-only delivery using the accepted LF fixture at actual expanded geometry.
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

### C02 findings and next check

Capture passed: 660 original inputs, 597 drawn and 63 legitimate priming inputs, zero route/resource failures.
Retained `20261201_c02/cpu.pstats` and `summary.txt` include the complete attribution; the command reported 10.5 s
for capture. Instrumented cumulative times below are overlapping Python profiler figures, not live frame latency:

| Function | Calls | Cumulative seconds |
| --- | ---: | ---: |
| waveform_native_schema.encode | 597 | 4.1221 |
| waveform_native_schema.project | 597 | 3.9008 |
| waveform_pass_values | 597 | 2.2263 |
| NativeLayout.pack | 597 | 0.2076 |
| flat_numbers (recursive calls) | 815,102 | 0.8406 |

This demotes fixed-record copying as the first CPU explanation: projection/pass-value construction dominates packing
in this instrumented diagnostic. It does not rule out transport copies on the live route. Source confirms that
project reconstructs pass values and recursively normalizes/validates uniform numbers; NativeLayout.pack allocates
the record and copies byte streams. No validation or schema change is justified without exact output proof.

CProfile includes imports, recorder I/O and worker shutdown; thread join totals overlap and cannot be added to owner
times. Do not infer live FPS, the unprofiled encode budget or a GPU/CPU overlap from this report.

C03 is the next bounded measurement: repeat the same 660-input delivery without cProfile, timing only the four
existing production functions encode/project/waveform_pass_values/NativeLayout.pack with perf_counter_ns in a
local diagnostic wrapper. Keep all function results unchanged, save per-call median/p90 and discard the first 60
drawn calls for a steady prefix. Do not instrument recursive flat_numbers (that would add substantial work).
Use `.artifacts/scratch/reactivity_resume/waveform_c03_profile.py`; its exact command is:

```powershell
.venv/Scripts/python.exe .artifacts/scratch/reactivity_resume/waveform_c03_profile.py
```

Require 597 calls per measured production function, the same 660/597/63 completion and zero route/resource failures.
This measures those synchronous calls in the hidden production owner route, still not live scheduling or transport
waits. Only after its result is documented should a specific projection/pass-value candidate be selected.

C03 first attempt: delivery completed 660/597/63 with no route/resource failure, but the diagnostic refused on
zero calls to the wrapped module-level encode function. NativeSchema already holds the original encoder callable;
wrapping its module attribute cannot observe that registered callable. This is an instrumentation failure, not a
product defect. The first capture remains under `20261201_c03/capture`; no timing result is accepted. Retry once
with the existing NativeSchema.encode_drawn entry point filtered to Waveform, preserve results before assertions,
and use separate `20261201_c03_retry`/`waveform_c03_retry` output folders.

### C03 retry findings

Retry passed: 597 calls per function, 537 steady calls after excluding the first 60 drawn calls, complete 660/597/63,
no route/resource failures. Raw result: `20261201_c03_retry/cpu_functions.json`. Times are nested and must not be added:

| Function | Median ms | p90 ms |
| --- | ---: | ---: |
| NativeSchema.encode_drawn | 3.5750 | 3.8826 |
| waveform_native_schema.project | 3.3493 | 3.6229 |
| waveform_pass_values | 2.5171 | 2.7387 |
| NativeLayout.pack | 0.2072 | 0.2800 |

This supports investigating pass-value geometry before record packing or a transport rewrite. The wrapper preserves
all returned records; its counters are diagnostic only. It still does not include production Qt delivery/swap waits.

C04 next: use the same bounded input and add timers around existing waveform_plan.frame_geometry and its imported
continuation_bounds callable, each once per encoded frame. Source reconstructs physical frustum/continuation bounds
for each frame. continuation_bounds computes anchored endpoint jets separately for both ends; a possible exact
reuse/vectorization would need measured attribution and byte-identical output. Do not cache across mutable packets
or weaken conservative bounds. No candidate is implemented.

```powershell
.venv/Scripts/python.exe .artifacts/scratch/reactivity_resume/waveform_c04_profile.py
```

Require 597 calls to each function and preserve all C03 checks. Save under `20261201_c04`; no GPU, accepted references
or product settings are changed. If continuation bounds is not significant, reject that optimisation lead and
investigate the next measured pass-value component instead.

### C04 findings and first candidate

C04 passed 660/597/63 and all six function-call counts (597 each), zero route/resource failures. Raw result is
`20261201_c04/cpu_functions.json`. After the first 60 drawn calls, frame_geometry median/p90 is 1.6566/1.8805 ms,
continuation_bounds 1.4826/1.6814 ms, pass-values 2.5276/2.8011 ms and encoding 3.6352/3.9423 ms. Nested timings are not
additive; this is a specific bounds-construction lead, not proof of live latency or of a transport issue.

Source: `core/ribbon_continuation.py:continuation_bounds` builds current history bounds and both anchored endpoint
jets. On each anchored path it calls anchors(history,...) twice and evaluates _spline_jet separately at each returned
anchor. Both endpoints depend on the same immutable local history/camber inputs for this one call. No cross-frame
cache, new owner, relaxed validation or GPU-resolution change is needed to examine the duplicate work.

B01 bounded candidate experiment (before production edit): compute both anchors once per path and evaluate their
existing vectorized _spline_jet together, then use each endpoint result in the unchanged bound equations. Instrument
a local candidate on the same real 660-input hidden owner route: compare baseline/candidate result tuples exactly
on every invocation, alternate which runs first to reduce ordering bias, time both, and return the original result
to production. Reject on any changed value/nonfinite output. Keep raw counts and pairwise timing; this is no
authorization to replace conservative bounds or accept visual drift. No native-module build is needed for this
Python arithmetic candidate. Exact command and candidate source will be retained in
`.artifacts/scratch/reactivity_resume/waveform_bounds_b01.py`; output `waveform_performance/20261201_b01`.

After B01, only if identical and materially cheaper: make the smallest owner edit, add a focused functional bound
equivalence control independent of mutable presets, run the affected stored Waveform stage/regime L/P cases, audit
for allocation/performance neutrality and preserve lifecycle. The complete Waveform comparison remains the final
pass gate, not a re-run of any other mode. If usage ends, these findings and this exact next action are the handoff.

### B01 result and admitted narrow edit

B01 passed all 597 exact baseline/candidate bounds comparisons, zero mismatches/nonfinite outputs, complete 660/597/63
and zero route/resource failures. Candidate source and hash plus all paired timings are retained under
`20261201_b01/{candidate.py,paired_bounds.json}`. Alternating execution order, the 537 steady pairs measured baseline
median 1.4941 ms, candidate 0.8426 ms and paired saved median 0.6683 ms. This admits the smallest source edit below,
not a schema change or live latency claim.

Implement the same per-call two-endpoint jet evaluation at the existing continuation_bounds owner. Validate
vectorized/scalar endpoint equivalence, priming/wrapped and multiple-ribbon bounds, and the removal of duplicate
endpoint work. Then run the complete affected Waveform L/P comparison once for this bounded first optimisation
slice (5L/2P cases only), and repeat the same bounded CPU function timing once for the changed owner route.
Do not replace readings: this candidate must remain byte-identical. GPU floor optimisation and live timing stay open.

### First source slice: accepted exact CPU optimisation

The per-call batched endpoint calculation is implemented at the existing owner. Seventeen focused CPU continuation/
culling tests pass (six Qt tests deselected); controls cover empty/short history, anchored history, ring wrap, three
ribbons, camber, scalar/batched exact equality and one endpoint evaluation per path. Terra6.1High source audit found
no blocker: row-independent operations, original endpoint order, no shared-result mutation, unchanged unanchored
logic/equations, no cache/lifetime change.

C05 repeats the C03 bounded production-function measurement once after the edit. All 597 calls/537 steady samples
and 660/597/63 completion checks pass, zero route/resource failures. `20261201_c05/cpu_functions.json` records
encode median/p90 2.9483/3.2354 ms against C03 3.5750/3.8826 ms; pass-values 1.8776/2.0800 ms against 2.5171/2.7387 ms.
Encoding median is about 17.5% lower in this diagnostic. Packing remains 0.2259 ms; it is not the first optimisation
target. C05 is a separate take, not a clock-pinned live benchmark; B01's alternating pairs establish the specific
removed work more directly. No production FPS/latency/physical acceptance claim follows.

The complete affected-mode L/P comparison passed once in 567.6 s under
`waveform_performance/20261201_bounds_b01_compare/reactivity_baselines.json`, with the exact command logged in
`waveform_performance/bounds_b01_compare_runner.log`. No other mode is replayed and no reference is replaced.
All five L cases and both P cases compare identically. The two native children draw 5,392/5,455 and 309/372 inputs,
retaining 63 legitimate priming inputs each, with clean teardown. `slice_receipt.json` binds unchanged accepted
reference SHA values and child reports. No baseline bytes were changed or replaced.

Next investigation after this slice: examine the GPU floor/pre-pass source against C01's measured attribution,
and remaining per-frame projection work against the accepted CPU records. Require a concrete owner/work-removal
hypothesis and an exact bounded experiment before another change. Keep original physical frustum/conservative
bounds, floor geometry/reflections and temporal behaviour; no quality shortcut or cadence/pacer change.

## G01: floor material-read placement investigation (2 Dec)

Source inspection after C01 identifies a small exact candidate, not a measured saving. The canonical shared text is
`rendering/gl_programs/waveform_ribbon.py:FLOOR_FRAGMENT`; generated fragments include it through
`rendering/gl_programs/waveform_shader_files.py`. Before the `uSpecMode` branch it evaluates two albedo map reads,
the albedo mean and roughness. Mode 1 returns specular alone, so the first three values do not contribute there.
Mode 2 reads the pre-pass specular texture, so roughness does not contribute there. Broad slope and its derivatives
remain shared and must not be removed. The compiler/driver may already remove or defer those unused reads; source
placement alone does not establish GPU waste.

Proposed bounded experiment, before a product edit:

1. Inspect the current packed shader if practical. Windows `qsb --help` stalled; both agent-owned help processes and
   their wrapper tree were terminated and checked absent. Do not repeat help probes or change global configuration.
   One bounded `qsb -d` on the existing prepass pack succeeds in 0.51 s. The retained GLSL 430 translation still
   places these reads before the runtime branch; the dump identifies an 81,232-byte SPIR-V binary but does not
   disassemble it. Evidence: `20261202_floor_source/prepass_dump.txt`. This does not prove Vulkan driver execution.
2. Preserve current floor packs and create a scratch-only candidate moving the albedo/mean calculation below the
   mode-1 return and roughness inside the non-mode-2 branch. Keep all derivatives before the miss discard (R-210),
   existing sampling coordinates/gradients, equations, targets and pass order. Film sampling still needs albedo in
   the specular path; it stays there. Use the maintained shader composer/baker. These packs are loaded by
   `native_route._shader_pack` from the product shader folder; this candidate needs no C++/ABI/native-module build.
3. After the serialized Bubble P replacement finishes, compare baseline/candidate hidden native pixels on the same
   retained expanded inputs, plus controls for inline mode 0, prepass mode 1 and main-read mode 2, give/fog on and off.
   Preserve all original packs and hashes; refuse unexplained differences. Do not replace durable Waveform readings.
4. Only if pixels remain exact, measure baseline and candidate with the same C01 60-warm/240-sample procedure on
   current Qt 6.12.1, alternating order and retaining GPU state, module/pack identity and clean teardown. C01 on
   Qt 6.12.0 is attribution, not the comparison baseline. Reject the candidate if no reliable saving survives.

No shader change or new GPU experiment is admitted as a result merely of this investigation. The root reviews the
scratch evidence before a narrow production edit; the existing Waveform proof workflow remains the acceptance gate.

Scratch preparation is complete under `20261202_g01_prep`: the maintained 6.12.1 baker reproduces both current
committed packs exactly. `prepare.py`, `floor.diff`, `receipt.json` and `run_with_packs.py` retain the candidate,
pack hashes and same-process injection into the existing player/cost tools, with no product mutation or native build.
Root reviewed the exact statement moves. A first cheap eligibility check (`20261202_g01_pixels`) draws the retained
stream through input 191 and hashes inputs [180,192): all 12 expanded 3798×2118 images match exactly, both children
draw 129 inputs and tear down cleanly. This is not complete branch or durable-reference acceptance.

Next, use C01's existing cost CLI through the scratch wrapper on the same retained delivery, `--api vulkan --scale
card --start 180 --warm 60`, in current/candidate/candidate/current order, retaining each injection and cost report
under `20261202_g01_cost`. This inexpensive scratch eligibility measurement precedes the broader branch controls:
reject on no reliable saving; only a worthwhile candidate proceeds to those controls and the production edit gate.

### G01 scratch cost result and next gate

All four current/candidate/candidate/current runs pass the six maintained checks: 60 actual warm draws, 240 unit
and 240 whole-record samples, no timer overflow/error/refusal and clean teardown. The same delivery, geometry,
module and Qt 6.12.1 are used; injection receipts bind the exact two packs in each run.

| Run | Floor median ms | Prepass median ms | Whole-record median ms |
| --- | ---: | ---: | ---: |
| Current 1 | 1.9804 | 0.6738 | 4.1550 |
| Candidate 1 | 1.6620 | 0.5806 | 3.8203 |
| Candidate 2 | 1.6456 | 0.5796 | 3.5782 |
| Current 2 | 2.0065 | 0.6748 | 4.1507 |

The average of the two per-run medians falls by 0.434 ms for floor+prepass (about 16%) and 0.454 ms for the whole
record (about 11%). The initial baseline enters at P8; all remaining before/after GPU snapshots show P0 at
2775/10501 MHz. Clocks are not pinned or sampled per frame and other desktop processes remain present. Bracketing
baseline medians agree closely and both candidates improve, supporting this narrow work-removal candidate; this
does not establish live FPS, Qt delivery latency or power savings. Do not compare this result with C01's older Qt.

Before production: use the same retained 12 readbacks to cross prepass/inline, original/rigid floor and original/
unlit floor receiver, both pack versions, serially. Original and altered field values must demonstrate exercised
branches; mutate only the named scratch settings/record fields through the production schema, preserve all other
bytes/resources, require exact hashes and clean teardown. Floor receiver fog-off retains the analytic mist path;
it is not a whole-scene fog-off test. Then root reviews the controls and applies only the already-measured statement
moves to the canonical text, regenerates/bakes the two affected packs and checks their scratch candidate hashes.
Run focused shader-generation controls and the affected durable P cases, retaining original readings unchanged.

### G01 production candidate and pixel controls

Root reviewed the scratch byte-offset controls. All eight prepass/inline × yielding/rigid × lit/unlit floor-receiver
pairs pass 12/12 exact readbacks (96 per pack version), 16 serialized children in 41.36 s, 129 actual draws each,
clean teardown, zero errors. The shared production fields are `floor_u_floor_give`, `floor_u_fog_lit` and
`floor_u_fog_range`; only their named scalar components are altered. Input 180 originally has give Y > 0, fog-lit 1,
fog-range W > 0.5, specular mode 2 and prepass draws 1. All other record bytes/resources remain unchanged. Receipts
retain original and reconstructed post-control values. These diagnostic pairs match module/runtime metadata but
do not separately probe physical GPU identity; the durable comparisons retain their normal strict selected-device
checks. Evidence: `20261202_g01_branch_controls/summary.json` and the two retained scratch scripts.

The canonical source now contains only the measured statement moves. Regenerated floor body and both affected
packs match the scratch candidate byte-for-byte (floor SHA `9ee0d18f730e6c8eb4d34e59dd5051ab2aebf0d5e9be7339aa894965385ca1a9`,
prepass SHA `4d951a6c149c640b46be50aec7453cb8bc4fd3c2a3ede4ad569b4badc92f3199`). Two focused shader-generation tests pass;
one Qt compilation test is excluded because the actual all-backend QSB bake and native Vulkan pixels cover this
change. No simulation, settings, record, ABI, scheduling, resource or target change occurs. The durable Waveform stage
P comparison passes 12/12 in 9.0 s (`20261202_g01_compare/stages`). The canonical P comparison passes all 5,455
input entries in 371.1 s: 5,392 actual draws and 63 legitimate priming inputs, zero differences, no route/resource
failures and clean native teardown. The stage child draws 309 inputs including pre-roll. All 16 held reference files
remain byte-identical; no reading is updated for this exact optimisation. `20261202_g01_compare/slice_receipt.json`
binds both comparisons, unchanged reference hashes and the controls/cost evidence. Root source review found no new
state, cache, per-frame allocation owner, timer, upload, approximation or arithmetic reassociation. G01 is accepted
as this narrow shader slice; the deeper investigation below remains the first priority.

## D01: deeper CPU and Vulkan investigation remains first (operator, 2 Dec)

G01 is one exact work-removal slice, not completion of Waveform optimisation. The operator requests deeper work
in Waveform and/or its Vulkan interactions before Linux. Preserve the same fidelity and cadence contracts.
The operator requires an explicit notice before switching to Linux or Settings, and the eventual report must
separately identify any proved shared Vulkan/Core/Pipeline gains. G01 and B02 are Waveform-specific; existing
counter access and investigation tooling do not themselves establish a general runtime improvement.

Current leads, before another experiment or implementation:

- C05 still leaves roughly 0.84 ms between projection and pass-value construction. This includes field mapping,
  recursive numeric flattening/finite validation and stream preparation; it is not yet attributed to one owner.
  The older C02 profile has 815,102 `flat_numbers` calls for 597 records (about 1,365 calls/record), 0.841 s cumulative
  under cProfile. Those are pre-B01, instrumented figures: useful call-count evidence, not current unprofiled cost.
  Do not weaken finite/range/schema checks or rewrite transport based on that profile.
- Remaining pass construction still contains conservative continuation bounds, ribbon/stray draw ranges and camera/
  floor values. `_spline_jet` performs five inversion steps; reducing them would change arithmetic and is not an
  exact optimisation. Reusing duplicate arithmetic with identical operand order is a hypothesis to test separately.
- Native CPU record preparation, stream writes and Vulkan submission/synchronisation are distinct from the hidden
  GPU units. Inspect existing `composite_live`/mode-source counters and their inclusion boundaries before adding
  diagnostics. A hidden cost number does not measure the historical production swap gap.
- Source already guards unchanged presentation settings, target sizes, material resources and several native build/
  rebind edges. Repeated allocation/upload is therefore unproven; measure those edges before proposing a cache.
  Waveform uses record streams rather than Extruded Bubble's geometry arena, so arena transport is not the first lead.

Next CPU measurement, after the current canonical P child releases the machine: repeat the maintained C02
660-input delivery profile once on the current source/Qt, to `20261202_c06/cpu.pstats` and isolated deliveries
`waveform_c06`. Retain 660 inputs / 597 drawn / 63 priming, zero route/resource failures and the accepted LF fixture.
Read function counts and nested attribution separately from import, recorder I/O and worker shutdown; never sum
nested times or claim live performance from cProfile. Follow a significant lead with a bounded unprofiled,
same-input equivalence/timing experiment before editing its owner. The parallel source audit owns no code changes.

### C06 findings; B02 bounded scalar-flattening experiment

C06 completes 660 inputs / 597 drawn / 63 priming in 10.9 s with zero route/resource failures. Current profile:
`20261202_c06/{cpu.pstats,functions.json}`. It still records 815,102 recursive `flat_numbers` calls for 597 records,
0.865 s cumulative (0.584 s self); projection is 3.581 s cumulative, pass values 1.850 s, frame geometry 0.820 s,
continuation bounds 0.677 s and packing 0.227 s. These nested cProfile totals contain instrumentation overhead;
they are attribution, not per-frame production latency or a comparison with the earlier unprofiled C05 medians.

`flat_numbers` recursively calls itself for every scalar, allocates a singleton tuple and extends a list with it.
One concrete allocation/call-removal candidate is to apply its existing scalar predicate inside the sequence loop,
append `float(item)` directly for a scalar, and recurse only for a nested sequence. Preserve root scalar handling,
bytes rejection, traversal/conversion order and all later finite/count/integer/range checks. This adds no cache,
transport path or validation bypass; do not change unsupported-value semantics in the same slice.

B02 before production: on the same bounded 660-input CPU-only owner delivery, call unchanged and scratch candidate
flatteners on each actual top-level field value, require identical tuples, alternate their order per record, and
return the unchanged result. Keep each function's recursion bound to itself, rather than through the observation
wrapper, so recursive wrapper/timer overhead cannot artificially penalise the baseline. Aggregate paired timings
per record, discard the first 60 drawn records for steady statistics and preserve all 597 equivalence/call counts,
function source hashes and completion checks. Reject on mismatch, nonfinite output or no worthwhile saving. An
accepted experiment still needs focused functional/error controls and the affected L proof before a source edit
is accepted. No GPU or reference replacement is involved in this experiment.

B02 passes all 123,804 top-level field comparisons across 597 records, zero mismatches, complete 660/597/63 with
zero route/resource failures. Script: `.artifacts/scratch/reactivity_resume/waveform_flat_b02.py`; retained baseline/
candidate source hashes, per-record alternating pairs and type counts: `20261202_b02/paired_flatten.json`.
The 537 steady records measure flattening median 0.3878 ms before and 0.2443 ms after, paired saved median 0.1456 ms.
This is about 37% of this helper's measured time, not a claim about total mode CPU or FPS. Both algorithms keep
their own recursive global binding; candidate results are observed and the baseline result still feeds production.

This admits the smallest helper edit after focused scalar/nested/error controls. Preserve all existing validation
and stream/record layout. Run the affected Waveform L cases only; G01's just-completed P cases cover the unchanged
renderer, so do not repeat the GPU songs. Checkpoint only if L remains identical and original reference files stay
unchanged. The native/Vulkan counter investigation continues independently and remains open.

B02 source slice passes 18 focused functional checks: scalar and nested NumPy/list/tuple traversal, bytes rejection,
field length, NaN/Inf and integer/range rejection, plus existing actual pass-value/stream/empty-frame schema checks.
All five admitted Waveform L cases compare identically in 171.0 s (`20261202_b02_compare`); all 16 reference files
remain unchanged. The only source edit inlines the existing scalar predicate/append; nested recursion and project
validation remain in the same owner. No shader, renderer, record/schema/ABI, simulation or resource change occurs.
`20261202_b02_compare/slice_receipt.json` binds the gate and unchanged references. G01's P proof is reused, not replayed.

### D01 native CPU/churn probe design (before execution)

Current source investigation is retained in
`.artifacts/handover/reactivity_windows/waveform_interaction_source_20261202.txt`. Native CPU record timing is
always collected for successful drawn streamed records, with no enable switch. The timer starts before texture/
field/mesh work and ensure/build; its nested stream-write timer includes stream uploads, uniform arena filling,
dispatch decisions and arena writes. Warming-kept, failed and undrawn records are not counted. Target-readback
bookkeeping follows the counter increment; GPU completion, caller readback and Qt presentation/swap are outside it.
Process-wide counters require an isolated scene and strict record-count deltas. GPU `time_scene_passes` is separate.

Use a scratch observer of the existing player, preserving its loop, resources and record bytes. Retain the actual
scene from its factory and snapshot its module `composite_live()` plus item `state()` immediately before publication
of inputs 120, 180 and each 20 inputs through 420. Require 60 actual warm records between 120/180 and exactly 20
new timed records per subsequent batch (240 total); reject missing/regressing counters, changed scene identity or
refusal. Preserve complete state to attribute any build, rebind, upload, wait or target-generation change to a real
owner edge. Report record and nested stream-write batch means separately, with byte/write/allocation deltas.

The maintained player hashes only input 420 (`--readback-start-input 420 --readback-end-input 421`), after the last
measured snapshot; there are no readbacks in the measured interval. This gives a real control image without fake
pixels, a copied renderer loop, GPU timers or a product API change. Require 358 actual draws, clean teardown and
module/runtime, shader and delivery hashes. Run after B02's CPU comparison finishes, with no competing agent work;
do not interpret hidden-host wall time as production presentation or swap latency. The scratch script is retained
with the receipt; a useful diagnostic can later be admitted into maintained CLI tooling, rather than reconstructed.

### D01 native CPU/churn result

The scratch probe passes (`20261202_d01_native_cpu/receipt.json`): one scene, selected runtime identity stable,
358 consecutive actual draws, 60 counted warm records and 12 exact 20-record measured batches, one real readback
after measurement, clean native teardown. No GPU timer or record/shader control is used. The median of batch mean
native record CPU times is 0.49291 ms (range 0.43408–0.53472); nested stream/arena writes 0.05097 ms
(0.04412–0.05651). These are batch means, not per-frame medians or Qt/swap latency.

The 240 measured records contain 960 stream writes, 98,735,040 stream bytes and 240 arena writes. They contain
zero new buffers, mesh uploads, scene-target allocations, texture uploads, builds, rebinds, waiting/warming-kept,
refusals or content failures; target layout/object generations stay fixed. Thus recurring resource churn is
falsified for this stable warmed material, and the observed stream-write interval is too small to explain the old
production draw gap by itself. This does not cover dynamic material, resize/topology or device-loss edges, and does
not rule out other production CPU/submission/presentation work. The counters include CPU command recording; they
exclude GPU completion and Qt presentation/swap. Do not add a cache, transport rewrite or remove barriers on this evidence.

No shared Vulkan/Core/Pipeline runtime improvement has been made by G01, B02 or this diagnostic. The measured
gains remain Waveform-specific. Next investigate remaining active floor paths and production delivery boundaries,
with an explicitly scoped attribution experiment before another candidate; do not turn a path-ablation control
into a production fidelity change.

### D02: remaining floor-path cost attribution (completed, no product change)

The stable warmed native record cost and zero churn redirect the next hidden GPU experiment to the remaining
active floor paths. Reuse the already-proved scratch record/settings controls and maintained `native_stream_cost`
loop: delivered, rigid floor, unlit floor receiver, both, then reverse the order. Use current G01 packs, the same
retained expanded delivery and C01's 60-warm/240-unit/240-whole sample shape. Keep exact injection identity, complete
native checks, GPU state and teardown. No concurrent agent timing/load; do not redraw references or other modes.

These are intentionally appearance-changing diagnostic ablations, not proposed product settings or acceptable
fidelity changes. Rigid disables yielding ray-hit/normal work; receiver-unlit also switches its fog receiver to
analytic mist while other scene fog remains. Differences rank active paths with these confounds; they do not
isolate one instruction or establish that a visual feature may be removed. Reject any production shortcut that
changes the floor shape, reflections, sample counts, target resolution, cadence or held reference pixels.

Source follow-up if yielding work is material: `FLOOR_GIVE_GLSL` samples depth, centre and inverse at the same x
coordinate for each floor depth query. The two z-offset queries in `floorGiveGradient` use that same x coordinate;
reusing their identical three samples might remove work without changing equations or arithmetic order. The driver
may already eliminate those reads. This is a hypothesis only, requiring scratch exact-pixel/cost evidence and all
shared shader callers before editing; do not approximate the ray march or replace finite differences analytically.

D02 passes all eight symmetric-order runs (`20261202_d02_floor_ablation/summary.json`), with 60 actual warm draws,
240 unit and 240 whole-record samples each, all six checks and clean teardown. Per-run median ranges (ms):

| Control | Floor | Prepass | Whole record |
| --- | --- | --- | --- |
| Delivered | 1.6292–1.6394 | 0.5806 | 3.5608–3.5687 |
| Rigid | 1.0332–1.0383 | 0.4270 | 2.7884–2.7909 |
| Receiver unlit | 1.4961–1.4981 | 0.5806 | 3.4234–3.4304 |
| Both | 0.9037–0.9062 | 0.4270–0.4280 | 2.6701–2.6741 |

Yielding work is material: the rigid control removes about 0.75 ms from floor plus prepass and about 0.78 ms
from the whole record. Lighting's receiver control removes about 0.13–0.14 ms. These are path-ablation costs,
not candidate savings or a licence to remove either feature. The repeated ends are consistent; GPU state is
retained per run, without pinned clocks or claims about physical presentation.

### G02: reuse equal field samples in floor gradient (scratch hypothesis)

Start with the floor fragment only (two packs), retaining ribbon callers unchanged to bound the experiment.
The two z-offset central-difference evaluations have the same x coordinate and hence identical three field reads.
Fetch that column once and evaluate the original depth equation separately at the two original z coordinates;
retain the original x-offset evaluations, boundary guard, arithmetic order, finite differences and ray march.
Generate and bake isolated scratch packs, compare a short active-yielding pixel span first, then use ABBA cost.
Only a useful measured saving with exact pixels admits a production edit and the affected durable P checks.
If the compiler already removes these reads, reject the candidate without changing product code.

G02 floor-only first experiment: `20261202_g02_pixels/receipt.json` compares 12 active-yielding inputs exactly,
129 actual draws per version and clean teardown. ABBA `20261202_g02_cost/summary.json` has floor/prepass median
1.6389/0.5796, 1.5954/0.5683, 1.5933/0.5683, 1.6399/0.5796 ms; whole-record medians
3.5719, 3.5409, 3.5260, 3.5805 ms. This is about 0.055 ms less floor/prepass work and 0.043 ms whole-record,
not production FPS. These short pixels and costs admit further proof only.

Terra High source audit found the positive inside-domain test changes NaN behavior versus the old rejection test.
G02b restores the exact original `!(u<=0.0 || u>=1.0)` gate. Its packs are separately retained; do not transfer the
first candidate's acceptance or exact cost to this revision. The shared shader owner also serves ribbon normal/
contact calculations. Next prepare G02c with the same corrected change in the shared source and all generated
callers, so there is one gradient equation owner. Recheck active pixels and cost, then branch controls and durable
P for this broader shared-caller scope before any production checkpoint. No sampling, shape or finite-difference
approximation is admitted. Reject if broader pixels differ or the cost benefit disappears.

### D03: passive 2 Dec production session (diagnostic, no agent launch)

The cleanly closed operator session 10:04:41–10:07:33 +02 is preserved in `20261202_operator_session/`, including
all logs, trace and hash-bound `preservation.json`. Trace SHA-256
`25ff4577421c4a730c7159dbcfe2e7c1ff5e1a0ea26e06f78ed95e2564600106` contains 206,715 records with clean drain,
zero dropped/pending/write-error records and no rotations. Native-fault log contains enable/close only. This is
existing production evidence, not an agent live run or a paired optimisation take.

The reproducible `waveform_intervals.py` uses maintained trace readers/cadence reports. Presumed stable interiors
of activation 1 and 5 (original trace seconds [25,60) and [90,122)) show 70.3 and 67.1 observed native draws/s,
publication gap median 11.08 ms in both, native Qt swap gap median 13.79/14.51 ms. Observed matched publication
to Qt swap median/p95 is 13.49/17.97 and 13.01/18.35 ms. Matched Qt sync median/p95 is 0.170/0.351 and
0.169/0.369 ms; rendering 0.617/3.687 and 0.615/3.994 ms. These phase intervals exclude later GPU completion/
physical display and do not explain the full frame-cycle gap on their own. Short large-gap classifications are
leads, not root-cause attribution.

Clock mapping uses an authored playback-edge perf_counter anchor recorded at wall second 10:04:48; source permits
an earlier observed timestamp, so exact activation boundaries cannot be proved from that anchor. Selected spans
leave several seconds of margin. Capture health proves retained sink integrity, not source-emission coverage;
native freshness acceptance remains unavailable. These are different presets, with no exact source/pack identity
bound at session startup, and must not be reported as a G01/B02 gain or compared as paired variants. Scene/swap
counters may exceed the display's 60 Hz and are not physical refresh counts. The passive evidence confirms a
remaining mode-specific delivery lead; it does not authorise changing scheduling, Qt synchronization or cadence.

G02c shared-caller preparation changes three generated bodies and six pass sources. All current bakes match
product; candidate strays packs remain byte-identical. Its initial 12 pixels match exactly and every injected
pack is used. The first corrected/shared ABBA timing is inconclusive: floor medians 2.4822, 3.4294, 1.6230,
1.7423 ms and whole 4.5304, 4.4774, 3.7713, 3.6276 ms are nonstationary. GPU snapshots show changing load/clocks;
no candidate saving can be claimed from that run, despite all native checks passing. Preserve it as
`20261202_g02c_cost`, run one bounded reverse-order repeat to resolve repeatability, and reject/defer the product
edit if it stays noisy. Do not silently transfer G02's cost result to the corrected shared candidate.

The reverse G02c repeat remains inconclusive (`20261202_g02c_cost_repeat`): candidate/current/current/candidate
floor medians 2.0403/2.0879/2.0838/2.9317 ms, whole 3.9900/4.4062/4.0126/3.7432 ms. The prepass is consistent
(0.5683 candidate versus 0.5796–0.5806 current), but this does not establish whole-candidate benefit. All native
checks pass. All eight branch combinations compare 12 readbacks per version exactly, with all six packs injected,
129 draws per child and clean teardown (`20261202_g02c_branch_controls`, 47.8 s). G02c remains scratch-only and
is deferred until a stable cost opportunity; do not spend more repeated GPU timing on the present noisy conditions.
No reference or product shader changed.

D03 source follow-up: `waveform_delivery_phases.py/.json` matches exact per-revision GUI boundaries within the
same approximate interiors. Commit-ready to request-ready median/p95 is 4.2310/5.3333 and 4.5537/5.7933 ms
(3,141 and 2,869 pairs); wake to snapshot 0.2323/0.2338 ms median and snapshot to commit 0.0818/0.0843 ms.
`VisualizerRenderItem.update` calls `NativeVisualizerRoute.sync` synchronously on the GUI thread; the route builds
settings/card, calls `content.encode`, and publishes the record before returning. Thus record construction is inside
the measured request interval, outside the later Qt before/after-synchronizing interval. Do not mistake that small
Qt sync interval for a cheap GUI preparation path. Boundary costs include other callbacks and trace overhead,
not function-only CPU times.

No new profile is needed to identify the main preparation boundary: the existing C06 pstats already includes the
production route, not merely an isolated encoder. It has 691 `_sync` calls / 5.0202 s cumulative; 597 encode calls /
3.8397 s, 660 cards / 0.2305 s, 660 settings calculations / 0.1087 s, 660 target-size checks / 0.0606 s. Resources
check is 0.0054 s across 660 calls, with a one-time send. These are instrumented nested totals before B02, include
startup and unequal call populations, and cannot be summed or converted into current unprofiled latency. They
support continuing exact CPU owner work instead of a speculative cache or resource/presentation rewrite.

### B03/B04: bounded remaining CPU expression reuse (scratch)

Use the existing 660-input owner capture and paired alternating function calls, excluding cloning/assertion costs.
B03: `_spline_jet.weights` computes identical `u**3` three times; reuse that local array as `cloth_values` already
does. B04: `_advance_bands` computes identical `PULSE_GRID-position` for its Gaussian and edge; reuse that local
array within each band. Retain original operators, numerical order, integration and all state. For stateful B04,
clone all mutated state before either timed call and compare every written field exactly. No cache/new lifetime,
sampling/cadence change or approximation. Admit only useful paired savings with complete identity, then focused
functional tests and the affected admitted L proof; unchanged shader pixels need not be re-rendered per CPU edit.

Both CPU candidates pass paired experiments (`20261202_paired_small/{spline,bands}/receipt.json`), each with complete
660-input capture, 597 drawn and 63 legitimate priming inputs, zero route/resource failures. B03 has 1,268 paired
spline calls: baseline/candidate median 0.3356/0.3132 ms, median paired saving 0.01815 ms per call. B04 has 596
paired calls (567 with existing bands): 0.47615/0.45930 ms medians, median paired saving 0.01680 ms per call.
First 60 calls are excluded, call order alternates, and clone/comparison costs are outside timers. B03 compares
all three returned arrays bitwise; B04 compares every mutated field bitwise with cloned band rows and all four
output arrays. Small per-call gains do not establish whole-mode or live FPS gains. Root reviewed the wrappers,
unchanged operations and state ownership. These two local expression reuses retain one owner and no new state;
use existing continuation/culling and pulse width/count/falloff functional tests, then affected stored L proof.
G02 stays unlanded and contributes no accepted saving.

B03/B04 production diff matches both paired candidate source SHA-256 values exactly. Terra High independently
finds no alias/lifetime/numerical-order issue. Focused continuation, non-Qt culling and pulse-count/falloff tests:
35 passed, 6 Qt deselected. The full admitted Waveform L/P comparison is running under `20261202_b03_b04_compare`;
no product shader or reference has changed. Other modes are not replayed.

### B05: finite-validation dispatch (scratch only)

C06's 857,292 finite-check generator yields cost 0.1815 s cumulative over 597 records. Test replacing only
`all(math.isfinite(v) for v in numbers)` in Waveform `project` with `all(map(math.isfinite, numbers))`.
The tuple already holds converted floats; both forms are lazy, short-circuit in order and use the same finite
predicate. This can remove Python generator resumptions without moving validation or relaxing rejection.
Pair complete projection calls on actual owner inputs, exact dictionary outputs, plus NaN/Inf refusal controls.
Do not mutate product source during the running L/P proof. Admit a later scoped L-only slice only for a useful
measured gain; the ongoing P proof remains applicable only if record bytes and shader identities stay exact.

B05 scratch passes 597 paired complete projections on 660 inputs, with zero route/resource failures. Median
baseline/candidate projection is 2.5556/2.4943 ms; paired median saving 0.0637 ms per call after the first 60,
alternating order. Actual-project poison controls for NaN, positive/negative infinity and a late NaN raise the
same NativeSchemaError. Root and Terra High find the two lazy finite predicates equivalent for the converted
float tuple. The scratch uses Python dictionary equality, so this is value equality rather than signed-zero/
bitwise proof; the affected L proof must establish record-byte identity before acceptance.

The operator offered a quiet GPU opportunity (2 Dec). Finish the current pixel proof first, then use one bounded
G02c ABBA run with the same retained stream/packs and 60/240/240 sampling shape while operator load is low.
Do not overlap our other work with timing. Preserve before/after GPU state, per-run checks, exact injection and
teardown. Compare repeated ends and individual units before claiming a benefit; if still noisy, keep it deferred.

B03/B04 complete admitted Waveform L/P comparison passes in 489.7 s (`20261202_b03_b04_compare/slice_receipt.json`):
five L cases identical (canonical 5,455 inputs; three 540-input challenges; 12-input stage sentinel), canonical P
5,455 input entries and stage P 12/12 exact with clean native teardown. All 16 reference file hashes remain
unchanged. The two local CPU reuses are accepted; no shader, target, schema, ABI, reactivity or cadence change.
B05 is still scratch-only until its own L proof. The newly offered quiet G02c cost run is separate from this proof.

### G02c quiet cost result and production admission

The GPU was observed idle (0%, 210/405 MHz, P8) before the retest, without waiting for a separate operator readiness
reply. No agent capture/timing ran concurrently. `20261202_g02c_cost_quiet/summary.json` completes in 15.2 s;
all four ABBA runs pass six checks, exact six-pack injection, 60 actual warm draws, 240 unit/240 whole samples
and clean teardown. Per-run median floor/prepass/whole ms:

| Run | Floor | Prepass | Whole |
| --- | --- | --- | --- |
| Current 1 | 1.6297 | 0.5786 | 3.5509 |
| Candidate 1 | 1.5867 | 0.5673 | 3.5029 |
| Candidate 2 | 1.5862 | 0.5683 | 3.5046 |
| Current 2 | 1.6333 | 0.5796 | 3.5603 |

Averages of per-run medians save 0.05635 ms across floor/prepass and 0.05185 ms whole (about 1.5% whole).
Repeated ends are stable enough for this bounded admission; clocks are not pinned and the snapshots are not a
per-frame load guarantee. The quiet result supports external activity as a likely confound in the earlier takes,
not a proved causal diagnosis. This is a modest Waveform-specific hidden GPU gain, not a live FPS claim.

Admit the single shared `floorGiveGradient` equation change, preserving G02b's original rejection form. Root
reviewed the full-caller scratch generator, six source packs and actual use; Terra High prefers one shared owner
to a duplicated floor-only formula. Promote only source/text/packs that match the reviewed scratch hashes.
B05's one-line validator and G02c's shader change can share the next affected L/P validation: all five admitted L
cases and the two P cases. Do not replay other modes or replace any reference. No C++/ABI build is needed for the
shader packs; use the already verified maintained QSB bake outputs bound to exact generated source and Qt 6.12.1.

### B06: batch endpoint jet math across ribbon paths

Terra High source assessment finds a feasible but uncertain larger CPU lead: bounds currently call `_spline_jet`
for each admitted anchored ribbon (about 2.1 calls/record in C06), each doing the same row-wise NumPy setup for two
endpoints. Gather each ribbon's original two anchors/four controls with its own variable-length unwrapped history,
`searchsorted(side='right')` and clipping semantics; evaluate the existing jet equations in one combined batch.
Keep one shared arithmetic helper, the small-count endpoint path, original reach/endpoint order and sequential
low/high reduction. No cache, persistent state, alternate runtime fallback or reduced Newton iterations.

This is not a speedup claim: gathering/stacking may cost more than it removes. A scratch candidate must first
compare bounds bitwise on mixed counts, phase 0/1, nonzero ring start/wrap and boundary/duplicate x positions,
then pair actual owner calls and measure full-owner encoding before any production edit. Preserve failures and
reject if equality or useful savings do not hold. The current G02c/B05 L/P source remains fixed during proof.

### G02c/B05 acceptance

The complete admitted mode comparison passes in 490.7 s (`20261202_g02c_b05_compare/slice_receipt.json`): all five
L cases identical, canonical P 5,455 input entries and stage P 12/12 exact, clean teardown, all 16 reference files
unchanged. The 20 focused schema/shader-generation tests pass (one Qt compile test excluded; maintained all-backend
QSB bakes and native Vulkan readbacks cover the changed packs). Actual source and all six affected packs match
the reviewed scratch identities; two strays packs remain byte-identical, so only four pack binaries changed.
B05 now has actual record-byte proof beyond the earlier dictionary equality. Accept G02c/B05 together without
reference replacement, schema/ABI changes, target/resolution changes or scheduling changes. Gains remain
Waveform-specific; no shared Vulkan/Core/Pipeline runtime gain is established. B06 is the next scratch lead,
not an accepted optimisation or reason to replay other modes.

B06 scratch passes 120 bitwise synthetic bounds cases, including empty/short/mixed/anchored paths, wrapped starts,
phase limits and skipped paths. Nineteen deliberately degenerate cases preserve NaN bits as parity controls,
not admission evidence. Both actual-owner runs complete 660 inputs / 597 drawn / 63 priming, 597 paired calls,
597 publications, no refusal/route/resource failures. Bounds outputs are bitwise equal; whole encoded records
are byte-identical (`20261202_b06/summary.json`, separate bounds/encode receipts).

After 60 warm calls, bounds baseline/candidate medians are 0.8229/0.5495 ms, paired median saving 0.2887 ms.
Whole encoding medians are 2.8879/2.6212 ms, paired median saving 0.2878 ms (about 10% of baseline median).
The paired mean saving is 0.3024 ms. Execution order matters, but both order groups improve (baseline-first
0.3734 ms and candidate-first 0.1781 ms paired median saving); this is a single-host owner diagnostic, not live FPS.
Actual two-path/256-knot history retention is 40,960 rather than 20,480 bytes during the call, plus about 3,104
prepared / 672 combined-input / 384 output bytes; eight such paths retain 163,840 bytes rather than 20,480.
These transient arrays are freed with the call; no persistent cache/state is added. The measured owner gain
includes gathering/stacking allocations. Terra High finds no source blocker and requests mixed-path functional
parity plus one populated batch calculation per call.

Admit a narrow B06 production candidate at the existing continuation owner: extract the shared jet preparation/
arithmetic helpers, batch only admitted anchored endpoint rows, retain the small-count endpoint policy and exact
sequential bounds reductions. Keep helper docstrings accurate and update the old per-path call-count guard to
functional scalar/batch parity and one-batch work removal. Run focused continuation/culling tests, then the five
affected stored L cases. Reuse G02c/B05's just-completed P proof only while all record bytes and shader pack hashes
remain identical; do not rerender unrelated modes or unchanged shader pixels.


### B06 acceptance and close of the promoted Waveform pass (2 Dec)

The production helpers match the audited scratch executable AST. Thirteen focused continuation/culling tests pass
(six Qt cases excluded); mixed short/anchored/skipped/wrapped histories preserve independent-path and scalar-row
results bitwise and prove one populated arithmetic batch. The complete five-case L comparison passes in 162.9 s.

The expanded P owner has separate coverage: canonical 5,455 inputs / 5,392 drawn / 63 priming compares all 5,392
bounds calls and 728 standalone spline-jet calls against isolated pre-B06 functions, bitwise; the stage prefix
372 / 309 drawn / 63 priming compares 309 bounds and 36 jets. Both have zero refusal/route/resource failures.
Baseline function ASTs match accepted commit `29958d292`. Recording, seed, fixture, settings, presentation,
module and all shader packs are bound; all other production owners/resources and the harness remain unchanged.
The changed helpers have no persistent state or input mutations. Exact outputs on every actual expanded call,
with these deterministic input/owner bindings, preserve the full delivery sequence by induction.

This composes with the actual G02c/B05 full Vulkan P proof; it is not a direct comparison against the pruned old
raw delivery files. Terra High audited this composition. No GPU rerender or unrelated-mode replay was needed.
All 16 durable reference files remain byte-identical. Reproduce/check the composition with
`.artifacts/scratch/reactivity_resume/b06_compose.py`; its receipt is
`.artifacts/evidence/native_core/waveform_performance/20261202_b06_compare/slice_receipt.json`.
The expanded paired runner and per-case receipts are retained under `20261202_b06_expanded_identity`.

The promoted investigation/optimisation pass is complete. CPU bounds batching, flattening/validation and duplicate
expression removal, plus exact floor shader work, are accepted without visual/reactivity retuning, reduced
iterations, resolution or cadence. Measurements from different instruments/slices are not additive. Representative
whole-owner diagnostics: the original bounds slice reduced encoding 3.575 → 2.9483 ms; B06's later paired encoding
medians are 2.8879 → 2.6212 ms. G01's hidden GPU whole-render saving is about 0.454 ms; the later quiet G02c test
saves 0.05185 ms. These are Waveform-specific gains, not a paired end-to-end production FPS result.

No shared Vulkan/Core/Pipeline runtime improvement is proved. General diagnostic gains are the existing native
resource-churn attribution, CPU recording/stream-write boundaries, preserved production delivery-phase analysis
and scoped proof tooling. Warmed native allocation/rebinding churn was falsified; the production GUI request and
swap-gap observations remain diagnostic follow-up in Current_Plan's existing step 6 / Vulkan audit queue. They do
not justify a transport rewrite, changed pacer or speculative cache. Reopen Waveform for a concrete measured lead;
Linux native-core compatibility is next, then Settings, as directed by the operator.
