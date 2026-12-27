# HISTORICAL WORK: Spectrum display filter and fullscreen smoothing (30 November to 1 December 2026)

## Summary

The question was whether fullscreen Spectrum smooths more slowly than the card. It does not: both filter at viewport
height 280 and the same input gives the same targets and bars (one-pole tau 10.4 ms in both; 41.6 ms would need height
2160, which production never passes). The shared filter with Spectrum's caller pace 0.5 was accepted at the source and
automated gate. Pace 1 and a cap-2 experiment were rejected. Still open, in the side defects: Extra Calm is not
monotonic. Perceived smoothness and input-to-light latency were never judged live.

## Index

- [What was measured](#what-was-measured)
- [Pace](#pace)
- [Evidence and going on](#evidence-and-going-on)

## What was measured

`tools/visualizer_replay/spectrum_filter_diagnostic.py` replays `samesea_sustainedchallenge` through two real owners,
ordinary and expanded at 3840 x 2160, DPR 1, preset 0 (strength 0.7), and compares the production filter's target,
resolved bars and the bars the native route consumes. It loads no native module.

```powershell
.venv\Scripts\python.exe tools/visualizer_replay/spectrum_filter_diagnostic.py --recording samesea_sustainedchallenge --start-input 3366 --end-input 4086 --out .artifacts/evidence/performance/spectrum_filter/<YYYYMMDD>_window
```

Sustained window, 720 warmed inputs: identical targets and bars on both routes; fitted tau 10.4 ms; follow delay after
a target reversal, median and p95, rise 0 and 20.8 ms, fall 11.7 and 44.4 ms (sampled direction-follow, not onset
latency). Solid-bar hysteresis follows the filter, so a one-pole fit of the final output is not available. That window
is admitted for Bubble and Extruded Bubble only; for Spectrum it was an investigation, not an acceptance window.

## Pace

- **Pace 1, rejected.** At strength 0.7 the shared law starts at 11.1 Hz where the old pole is about 15.3 Hz: fewer
  reversals, but half of a rise took 32 ms against 23, and a fall's quarter 65 against 56.
- **Pace 0.5, accepted.** Large excursions keep their half-travel with p95 added delay 0 ms against the old law; more
  events resolve and the smallest quartile moves less (before, 1332 and 10416 px of bar travel, ordinary and expanded;
  Calm 0, 1203 and 6880; Calm 1, 1377 and 7261). Total variation rises as useful movement returns.
- **Extra Calm.** At strength 1 a tiny 0.398/0.402 alternation makes a latch cycle before the hysteresis: about 0.66 px
  peak to peak at Calm 1 against 0.13 at Calm 0. A cap-2 experiment removes the cycle and loses moderate recorded
  events, so it was rejected. Neither the shared Bubble filter nor the hysteresis was retuned to hide it.

## Evidence and going on

Receipts under `.artifacts/evidence/performance/spectrum_filter/` (`20261130_production_boundary`,
`20261201_sustained_window`, `20261201_pace05_candidate`, `20261201_pace05_calm1`, the native replays
`20261201_native_*`). A further candidate freezes the captured settings (`--settings-file`), replays the same prefix and
keeps the filter stage apart from the hysteresis; proof of physical presentation stays a separate gate. Taking a store
again: [the proof guide](../Guides/Visualizer_Proofs.md) section 9.
