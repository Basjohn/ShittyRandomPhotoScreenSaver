# Spectrum display-filter boundary reproduction

The CPU diagnostic `tools/visualizer_replay/spectrum_filter_diagnostic.py` observes the production
`SpectrumFrameRuntime.resolve` target and result, then the recording route's native-consumed bar lane.
Two sequential real owners consume identical original inputs: ordinary and expanded at an explicit
3840 × 2160 display, DPR 1, default style. It loads no native module and renders no GPU frames.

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
Both owners supplied filter viewport height 280. Native targets were 632 × 422 ordinary and 3812 × 2132 expanded.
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

This closes the viewport/filter-boundary reproduction only. The first 10 s is outside the declared 37–45 s
sustained challenge, so the reported smoothing defect remains unreproduced. Upstream DSP/AGC/shaping already
affect the target. No visible latency, physical swap, full-recording or all-preset acceptance follows from these
measurements. No filter behavior, authored setting, manifest or reference was changed.

Next work must reproduce the actual challenge window and preserve its before lanes before any behavior fix,
then compare a candidate at the same target/display/native boundaries. Identify the one-pole stage separately
from solid-bar hysteresis and keep physical presentation evidence as a separate gate.

