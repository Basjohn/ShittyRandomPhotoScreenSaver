# Spectrum display-filter boundary reproduction

The CPU diagnostic `tools/visualizer_replay/spectrum_filter_diagnostic.py` observes the production
`SpectrumFrameRuntime.resolve` target and result, then the recording route's native-consumed bar lane.
Two sequential real owners consume identical original inputs: ordinary and expanded at an explicit
3840 x 2160 display, DPR 1, default style. It loads no native module and renders no GPU frames.
The CLI prints compact metrics and settings identities; `summary.json` retains complete resolved settings
and source provenance alongside the lane JSONL files.

```powershell
.venv\Scripts\python.exe tools/visualizer_replay/spectrum_filter_diagnostic.py --recording samesea_sustainedchallenge --seconds 10 --out .artifacts/evidence/performance/spectrum_filter/20261130_production_boundary
```

30 November reproduction: one invocation, 910 inputs per owner, 8.96 s owner/analysis wall time. The admitted
recording SHA256 is `04f321ef17181179d17924bafdc1701cdbd20b358b7f93ed9426328cc0d1e365`; the consumed
10 s clip SHA256 is `4eb54a15c11a8b641bdeca636f0b8d2ff3ff7c56d5eed8b1dd40704763eb71fd`.
Evidence is the command's local folder: `summary.json`, `ordinary.jsonl`, `expanded.jsonl`.
The initial summary is retained separately; its final-output pole fit was withdrawn because solid-bar
hysteresis was active. Corrected metrics use the same retained rows without another owner replay.
The original capture used hidden Windows QPA without a render host; the final reusable CLI explicitly
requests Qt's offscreen platform.

Observed production preset 0, without overrides: smoothing enabled, strength 0.7, single-piece enabled.
Both owners supplied filter viewport height 280. Native targets were 632 x 422 ordinary and 3812 x 2132 expanded.
All raw target lanes, resolved display bars and native-consumed bars matched exactly across owners; native
and display bars also matched exactly within each owner (37 bars per input).

| Boundary measurement | Ordinary and expanded, same inputs |
| --- | --- |
| Valid adjacent filter intervals | 908 |
| Rise reversal-follow delay, median / p95 | 0 / 12.487 ms; 2,495 resolved events; 535 censored |
| Fall reversal-follow delay, median / p95 | 20.814 / 43.746 ms; 2,227 resolved events; 912 censored |
| Target / display reversals | 6,169 / 3,669 |
| Display/target total variation | 0.69310 |
| Display/target second-difference variation | 0.53309 |
| Median input interval | 11.064 ms |

A reversal is a per-bar target-direction change above 1e-6. Follow delay starts at that sampled reversal and
ends when output moves in its direction; an opposite target delta above 1e-6 before output follows is censored. Same-input
follow is 0 ms at this sampling resolution, not zero physical latency. The search is bounded to 16 later inputs (up to 17 observations including the reversal input); gaps of 100 ms or more stop the search.
Both interval endpoints must be playing, ready and outside reset; reversal/second-difference measurements
require two consecutive valid intervals. These are direction-follow diagnostics, not musical onset/decay
detection or visible smoothness acceptance.

The configured one-pole component has tau 10.4 ms in **both actual runs**. Tau 41.6 ms is the hypothetical result
if the filter were supplied height 2160. The production capture reads `controller.presentation_viewport_extent`
in `logical_frame_capture._capture_spectrum_family`; expansion publishes its separate drawn-world extent and
does not make that ordinary extent the expanded pixel height. An extra fullscreen one-pole delay was therefore
not reproduced. Final-output one-pole t50/t90 fitting is unavailable: solid-bar hysteresis follows that stage.

OwnerRig activates preset index 0 through the production preset resolver, which loads the authored preset
catalogue from disk; it is mutable. Future tool invocations retain the actual resolved activation settings,
canonical settings fingerprint, preset path and file fingerprint at activation. The original capture did not
retain that full snapshot: `summary.json` now includes an explicitly labeled post-capture reconstruction from
the canonical resolver, with settings SHA256 `8926284735a87cdf71647375d61f126206e317b8c4b4f640bc1c53b3f2aa62da`.
That reconstruction does not prove every original setting was unchanged. The raw rows retain the actual
observed target/display/native lanes and smoothing flags independently of later preset edits.

This closes the viewport/filter-boundary reproduction only. The first 10 s is outside the declared 37-45 s
sustained challenge, so the reported smoothing defect remains unreproduced. Upstream DSP/AGC/shaping already
affect the target. No visible latency, physical swap, full-recording or all-preset acceptance follows from these
measurements. No filter behavior, authored setting, manifest or reference was changed.

The later warmed diagnostic below retains the selected passage's before lanes. A candidate must use the same
resolved settings and target/display/native boundaries. Identify the filter stage separately from solid-bar
hysteresis and keep physical presentation evidence as a separate gate.



## Warmed sustained-window diagnostic (1 December)

```powershell
.venv\Scripts\python.exe tools/visualizer_replay/spectrum_filter_diagnostic.py --recording samesea_sustainedchallenge --start-input 3366 --end-input 4086 --out .artifacts/evidence/performance/spectrum_filter/20261201_sustained_window
```

Each owner replayed original inputs 0 through 4085, retaining measurements only for [3366, 4086):
720 inputs, absolute replay-clock timestamps 38.037550–45.946766 s (clip-relative
37.037550–44.946766 s; first timestamp 1.000000 s). The verified recording identity is unchanged from above;
the warmed prefix SHA256 is `3351102b78bce9de151dc0a058d4bc3003569182f437f7d6d3642324eeb279ac`.
One CPU/offscreen invocation took 30.12 s including loading and verification. Its summary retains actual
resolved settings at each activation, both SHA256 `8926284735a87cdf71647375d61f126206e317b8c4b4f640bc1c53b3f2aa62da`.
The ignored `frozen_settings.json` derives from that contemporaneous snapshot. `--settings-file`
loads it through the canonical acceptance settings path and selects Custom; activation metadata and
settings hashes can therefore differ from preset 0. Raw target equality must be checked on a candidate run.

Both owners supplied height 280 and produced identical targets, pre-hysteresis presentation bars, final bars,
and native-consumed bars; all 720 measured inputs drew. Pre-hysteresis fitted rise and fall median tau were
10.4 ms. Final-output one-pole fitting remains unavailable because solid-bar hysteresis follows that state.
Final target/display variation ratio was 0.74740; target/display reversals were 3,907/2,368. Final rise
follow delay median/p95 was 0/20.808 ms (1,645 resolved, 383 censored); fall was 11.662/44.434 ms
(1,348 resolved, 531 censored). These are sampled reversal diagnostics, not visible or musical onset latency.

This exact index window is admitted for Bubble and Extruded Bubble only. Spectrum's use here is an
investigation, not an acceptance-window selection or proof of perceived smoothness. The original 10 s
evidence remains intact. A future candidate must freeze/reapply the captured settings through the canonical
activation owner and distinguish nonlinear-filter metrics from one-pole fits before claiming a comparison.

The reusable diagnostic reads the runtime's explicit filter-kind metadata. Missing or mixed metadata receives
no pole fit; source fingerprints remain provenance, never a second filter registry. The saved baseline predates
this guard and identifies the measured one-pole implementation through its retained source hashes.

## First warmed shared-filter candidate: unaccepted

`20261201_shared_candidate/` under the same evidence root retains the first candidate's summary and both
720-row lanes. It replayed the same original prefix and frozen fixture in 32.58 s. Recording, prefix, timestamps,
indices and every target value match the baseline. The resolved settings differ only in Spectrum's Custom selector
and its preset-reference metadata, plus the new inactive `spectrum_extra_calm = 0` field. The actual drawn motion
spans are 260 px ordinary and 2032.63 px expanded; authored height remains 280 for amplitude/hysteresis.

| Final-bar diagnostic | Before, both owners | Candidate ordinary | Candidate expanded |
| --- | ---: | ---: | ---: |
| Total variation / target | 0.74740 | 0.75390 | 0.73961 |
| Second-difference variation / target | 0.62782 | 0.63018 | 0.62094 |
| Display reversals | 2368 | 2312 | 2212 |
| Rise direction-follow p95, ms | 20.808 | 21.857 | 21.315 |
| Fall direction-follow median / p95, ms | 11.662 / 44.434 | 21.209 / 44.974 | 21.672 / 44.535 |

Fewer reversals do not establish a low-lag improvement. An additional saved-row analysis fixes each baseline
reversal's horizon at the next opposite target step or 16 subsequent samples, and measures directional display
travel from its preceding display sample. On all 2028 rising events, 50% of target excursion is reached by 823
baseline events (1205 censored), versus 757 ordinary (1271 censored) and 780 expanded (1248 censored).
Resolved median delays are 22.93, 32.28 and 32.28 ms respectively. For 1879 falling events, 25% travel is reached
by 1039 baseline events (840 censored), versus 1013 ordinary (866 censored) and 1027 expanded (852 censored);
resolved median delays are 55.58, 65.27 and 65.27 ms. Short events censor strongly; these are descriptive sampled
event-relative measurements, not physical latency or an acceptance threshold. The paired scratch analysis refuses
changed targets/indices/timestamps and fixes its small-excursion subset from the baseline.

This pace-1 candidate is rejected. At strength 0.7 the shared law starts at 11.1 Hz before speed adaptation, while
the previous actual 10.4 ms pole corresponds to about 15.3 Hz. Spectrum's caller-owned speed scale needs evidence
before accepting the migration. The shared Bubble/Extruded Bubble implementation and audio/DSP remain unchanged.

The bounded follow-up compares caller pace 0.7 and 0.5, with Extra Calm 0 and 1, on the saved target rows only.
It seeds at input 3366 and trims the same first 30 rows from every lane, so this is exploration, not warmed
acceptance. Pace 0.5 is selected for the next warmed candidate: large-excursion pre-hysteresis half-travel retains
all rising/falling events and has paired p95 added delay 0 ms against the old law on both routes. At strength 1,
test-owned steps and ramps also retain responsive rise and fall; disabled smoothing remains exact before hysteresis.
The higher overall variation includes restored meaningful movement. On the smallest baseline excursion quartile,
final total pixel travel is 10.9% lower ordinary and 34.4% lower expanded than the old law on that trimmed subset.
These results justify one warmed comparison, not a completed visual fix.

Extra Calm remains an open quality gate: at pace 0.5 it lowers median pre-hysteresis small-event travel, but final
small-event travel increases against Calm 0 after the unchanged hysteresis. A tiny alternating test also exposes
that non-monotonic result. Do not assert that a wider reversal band always reduces final motion, and do not retune
the shared Bubble filter or solid-bar hysteresis to conceal it.

## Pace 0.5: automated source and native gates

The Spectrum caller now supplies pace 0.5 to the unchanged shared filter. This migration is accepted at the
source/automated gate; perceived smoothness and physical input-to-visible latency remain unvalidated under the
existing live/visible hold. The Extra Calm counterexample below remains a quality limitation for separate review.

Actual warmed runs `20261201_pace05_candidate/` (Calm 0, 33.33 s) and `20261201_pace05_calm1/` (Calm 1, 33.48 s)
retain original inputs 0-4085 and measurements 3366-4085. The same 720 targets/indices/timestamps match the old
baseline on both routes. Calm 0 uses the original frozen fixture; Calm 1 changes only its mode-owned calm control
(fixture SHA256 `d39376cfc6e2dd3b06126e737afe55e97232a040101faf444f87db378c64c638`).

| Sampled final-bar half-travel | Before | Pace 0.5 ordinary | Pace 0.5 expanded |
| --- | ---: | ---: | ---: |
| Rise resolved / censored | 823 / 1205 | 906 / 1122 | 944 / 1084 |
| Resolved rise median / p95, ms | 22.93 / 66.07 | 22.28 / 65.60 | 22.25 / 65.60 |
| Fall resolved / censored | 834 / 1045 | 910 / 969 | 904 / 975 |
| Resolved fall median / p95, ms | 88.29 / 153.70 | 87.58 / 143.62 | 87.58 / 143.48 |

The baseline-defined smallest target-excursion quartile has 977 events. After the unchanged hysteresis,
total physical bar travel in both directions sums to 1332.34 / 10416.00 px (ordinary / expanded) before,
1202.92 / 6880.36 px at Calm 0, and 1377.47 / 7260.81 px at Calm 1. Second-difference energy over those same
event horizons is 925.58 / 56569.51 px² before, 216.08 / 14135.67 px² at Calm 0, and 183.88 / 14668.90 px² at
Calm 1. This isolates reduced small-event motion while more meaningful excursions resolve; total full-signal
variation rises as useful movement is restored. It does not establish monotonic calmness for all inputs or controls.
`20261201_pace05_candidate/warmed_quartile_comparison.json` retains both lanes, all quartiles, paired delays and
censor counts. Pixel travel uses the unchanged shader transfer and actual motion span; it is not a live pixel tracker.

Native visual diagnostics reuse `native_record_identity` delivery-only capture and `native_stream_player` on Vulkan,
at the actual expanded presentation with `--scale card`. Each before/Calm 0/Calm 1 run renders all 4086 inputs and
reads back only the 720 selected inputs, preserving the full warm prefix. Before delivery explicitly selects the
retained one-pole law and requires exact target/pre-hysteresis/final agreement with every saved old-law window row;
each candidate delivery likewise requires exact agreement with its corresponding warmed rows. These are diagnostic
deliveries, not a new reference set or Spectrum P admission.

`20261201_native_{before,candidate,calm1}_pixels/` each retains its child result, hash index, progress and
`review_receipt.json`; delivery receipts live in matching `*_delivery/` folders. Native render wall times are
70.05 / 73.47 / 70.24 s respectively. All pass the exact-draw guard, complete 720-hash sequence and Vulkan teardown,
with zero reported errors. The loader reports one registry layer-manifest lookup warning per run; validation layers
are not enabled by this visual diagnostic, so this is not a validation-layer pass. No audio, visible saver,
installed/frozen product or live cadence acceptance is implied.
`20261201_native_review_media/` retains three quality-88 WebPs (190 frames at 24 fps, 960 x 537, about 4 MB each)
sampled from the actual timestamps, plus a lossless PNG sheet at four matched moments. These are reduced review
previews; 24 fps encoding cannot establish the original logical or display cadence.

Focused source gates cover worker view-before-start ordering with multiple ticks before GUI delivery, fresh scene
binding, display transfer/rollback, ordinary/fullscreen mode/preset transitions, CUSTOM policy identity, Studio
geometry edges, off/zero/reset/source boundaries and unchanged ES/Neon law. The earlier settings/owner gate passed
146 cases and selected Studio parity/schema/history passed 8; the final pace-specific filter/seam/geometry gate
passes 40. No full-suite run was used.

Final offline caller review closes the same geometry contract outside the Quick owner. Common offline controllers
explicitly declare their canonical unscaled/DPR-1 card before admission; tools that draw another card replace that
fact with the actual record before logical input. Standalone ordinary/expanded/fade diagnostics reuse that exact
record for their existing sync, and both local/worker cost probes send the versioned view before input, refusing
rejected geometry. Direct multi-tick and fake-host/order controls pass 36 focused cases; the selected Studio gate
still passes 8. The actual-owner native captures above are unaffected by these diagnostic setup corrections.

Extra Calm's expanded strength-1 tiny control alternates 0.398/0.402. A six-tick held/unheld latch cycle exists
before solid hysteresis; neither epsilon snapping nor the 0.1 s settle branch causes it. The final motion is about
0.656 px peak-to-peak versus 0.126 px at Calm 0. A bounded caller cap-2 experiment removes that synthetic cycle but
loses moderate recorded events and is rejected. No shared-filter or hysteresis correction is admitted by this port.
Keep this evidence for the separately authorized shared-mechanism review; do not claim Extra Calm is universally
monotonic or infer physical latency from these automated results. Taking a store again: the [proof guide](../Guides/Visualizer_Proofs.md), 9.
