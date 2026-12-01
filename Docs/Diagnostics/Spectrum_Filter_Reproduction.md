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

The candidate remains unlanded. At strength 0.7 the shared law starts at 11.1 Hz before speed adaptation, while
the previous actual 10.4 ms pole corresponds to about 15.3 Hz. Spectrum's caller-owned speed scale needs evidence
before accepting the migration. The shared Bubble/Extruded Bubble implementation and audio/DSP remain unchanged.
