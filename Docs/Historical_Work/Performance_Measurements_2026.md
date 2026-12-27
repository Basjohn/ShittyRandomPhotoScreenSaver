# HISTORICAL WORK: performance measurements and the logical tick cuts (September to December 2026)

## Summary

The measurements behind the [performance contract](../Guardrails/Performance_Optimization_Contract.md): the reference
envelopes of the accepted Qt Quick runtime, the Gen2 hitch evidence, and the byte-identical logical tick cuts of
Extruded Bubble and Waveform Ribbon. No figure here is a bar or a target: a change is judged against its own parent
commit, measured in the same sitting. The rules and lessons drawn from them are in the contract.

## Index

- [Heavy-load acceptance reference](#heavy-load-acceptance-reference)
- [Modest-load quality reference](#modest-load-quality-reference)
- [2026-09-01 paired Bubble hitch / Gen2 evidence](#2026-09-01-paired-bubble-hitch--gen2-evidence)
- [Extruded Bubble tick cut](#extruded-bubble-tick-cut)
- [Waveform Ribbon tick cuts](#waveform-ribbon-tick-cuts)

## Heavy-load acceptance reference

```text
Visualizer logical publication: ~89-90 Hz when active
Typical snapshot age:           ~18-22 ms
Audio analysis mean compute:    ~1.86 ms
Audio callback work:            ~0.067 ms
Generic per-frame Future path:  0
Gen-0 collection rate:          ~9.8/s
Gen-2 collection rate:          ~0.39/min
Residual deep gen-2 pauses:     ~130-146 ms
```

Interpretation: the architecture remained fresh/reactive under deliberately heavy external load, but rare deep latency
tails remained.

## Modest-load quality reference

The later modest-load run felt very good physically and provides a useful healthy-quality envelope:

| Metric | Reference observation | Meaning |
| --- | ---: | --- |
| active Visualizer rendered cadence | ~59.99 FPS median on the 60 Hz Visualizer display | presentation tracks the physical panel without redefining authored time |
| active Visualizer logical revisions | ~89.92 Hz median | authored cadence remains intact |
| active Visualizer snapshot age | ~19.71 ms median | newest state normally reaches presentation quickly |
| Bubble revisions | ~89.94 Hz median | Bubble retains the golden authored cadence |
| Bubble snapshot age | ~20.27 ms median; ~31.13 ms p95 | useful freshness reference; rare recreation/stall outliers must be classified separately |
| geometry mismatches | 0 in ordinary active samples | presentation authority is coherent |
| audio lane | 18,771 accepted/completed/published; 0 busy/stopped rejects/cancels | persistent lane is keeping up |
| audio lane execution | 1.325 ms mean | analysis is not a steady-state bottleneck |
| audio callback | 0.049 ms mean | callback delivery is cheap |
| retained DSP state | 18,763 reuses / 8 rebuilds | ordinary frames avoid full-state reconstruction |
| gen-2 pauses | 48.75 / 56.18 / 50.66 / 67.69 ms | pause severity was dramatically below the heavy-run 130-146 ms tail |
| app process CPU | 94.68% mean (Windows process convention; roughly one logical CPU) | reasonable for the active dual-display/runtime workload; not a reason to sacrifice reactivity |
| whole-system CPU | 28.61% mean | system retained headroom |
| GPU busy | 2.61% mean; 1.7% median; 4.61% p95; 19.9% max | sustained GPU pressure is currently low |
| RSS | 854 MB mean; 941 MB max | moderately heavy but stable/explicable |
| USS | 755 MB mean; 841 MB max | unique resident usage is below RSS and stable |
| private commit | ~2.59 GB mean | virtual/private committed space; do not confuse with physical resident RAM |
| dedicated VRAM | ~436 MB median while active; observed ~7 MB teardown floor | graphics resources demonstrably release/rebuild across recreation |
| threads | ~95 mean | inventory/cleanup candidate only if ownership/growth proves waste |
| handles | ~2,089 mean | same: stability/lifetime matters more than an arbitrary target count |

Important comparison: raw GC collection frequency can move independently of perceived quality. The modest run did not
win every collection-count statistic, yet the worst deep pause was ~67.7 ms instead of ~130-146 ms and the run felt
materially better. **Optimize latency tails and freshness, not collection count in isolation.**

## 2026-09-01 paired Bubble hitch / Gen2 evidence

A later operator comparison of two runs at different overall load provides a stronger attribution seam than aggregate
collection counts:

- every observed generation-2 collection in both sampled runs coincided with a Bubble **wall-clock inter-tick gap** of
  the same order;
- the newer/lighter sample contained Gen2 pauses of roughly **47.3 ms and 41.2 ms**, paired with Bubble gaps around
  **50.7 ms and 46.1 ms**; both Gen2 scans collected **zero objects**;
- the older sample showed the same shape with roughly **49–68 ms** Gen2 pauses;
- Gen2 recurrence in those samples remained roughly on the same ~75–79 second scale despite the newer run carrying less
  load;
- the compared builds contain no Bubble runtime change across the relevant seam, so this recurrent hitch class predates
  the lifecycle-fade slice;
- non-GC stalls also exist, so GC is a proven recurring hitch class rather than a complete explanation for every visible
  hitch.

Interpretation: a stop-the-world pause can be highly visible while Bubble's measured compute cost, FPS/cadence and
rolling ms counters remain healthy, because the process is paused **outside** the measured Bubble work and the next
calculation resumes cheaply. A zero-yield Gen2 pause also proves that "objects collected" is not a useful proxy for
pause cost; long-lived tracked graph scanning/lifetime shape remains a candidate.

If GC mechanism hunting is reopened, instrumentation should correlate GC callback start/stop timestamps,
generation/duration/yield, process wall-clock inter-tick gaps and active GUI/Quick presentation timing in one epoch.
When mechanism hunting is needed, prefer bounded tracked-object/type/lifetime evidence around the pause over
collector-threshold experiments. Do not remove the scalar Bubble fades, lower authored cadence, or move forced
collections merely because aggregate counters look cleaner.

## Extruded Bubble tick cut

6 November 2026. Cuts: contact discovery and far-pair skip,
cluster motion and layout, cached phase terms, steer with no closure, the wake fast path, snapshot records, controls
re-resolved only on a read value's change, a strict-equality memo for the renderer parameters, struct-packed wake
floats, presentation attrs resolved once per spec. Every published frame matched main on 4 recordings x 6 cases (24
replays, 130,926 frames, per-frame digests). Offline P1 tick (`tools/eb_logical_cost_probe.py`, paired with main)
2.50 -> 2.13 ms median (p90 3.25 -> 2.78); the tick is now spread thin (contacts 0.38, wakes 0.42 with NumPy flow 0.2,
rest of the simulation 0.62, capture 0.45). Live under game60, quiet machine, alternated rounds (before -> after,
round 1 / round 2): P1 fps 44.9 -> 45.5 / 57.3 -> 63.8, late frames 32 -> 24.5% / 6.0 -> 2.0%; P5 fps 42.3 -> 52.9 /
62.9 -> 69.2, late frames 36 -> 8.2% / 2.3 -> 1.5%. Better in every pair, yet the live tick is only 2-4% lower
(5.3-5.6 ms, GIL ~0.5): most of it lies outside the simulation. Evidence
`.artifacts/evidence/performance/live_check/20261106_live/`,
`.artifacts/evidence/visualizers/extruded_bubble/logical_tick/20261106_logical_tick/`.

## Waveform Ribbon tick cuts

7 November and 19 December 2026; all byte-identical.
Profile of the tick: ~1.8 ms of many small NumPy/Python calls (snapshot ~1.0, surge ~0.37, pulse transport ~0.2, scene
~0.1, burst admission 2-4 ms on admitting ticks only); no steady GIL-held C call above ~2.5 ms. First cut: shared
spring terms, cached source Gaussians and shifted grid, direct surge gathers, one float32 fade column,
`uniform_gradient` for Group Wave, scene and capture reads resolved once per configuration/spec, RibbonMaterial's
check without `astuple`; identity on 31 recorded replays (169,136 frames, every preset and Reaction Mode) against
main, `tests/test_waveform_logical_tick_exactness.py` against the pre-cut forms with an fp64-fade negative control;
offline P4 min-of-3 median 3.01 -> 2.94 ms on a loaded machine. Second cut (per-line `sys.monitoring` profile: snapshot
~0.7 ms, capture ~0.3 ms, burst admission ~2.3 ms per admitting tick because the emitter's cloth evaluation continued
an empty side on every in-anchor call, routing clamped every source per target): packet-only terms and surge windows
once per packet (~6 Hz), crest/weight and HSV columns once per card set, exact remainder forms (`unit_remainder`,
`sector_remainder`), take/put surge gathers, no empty-side continuation, sources clamped once, a camera-admission
memo and `FrozenFieldsMemo` on the runtime, the frame's imports resolved once; identity on 24 recorded replays
(8 recordings with native capture history x P1/P4/P7, 130,944 frames); offline tick median -13..-16% in the cleanest
pair (P1 1.70 -> 1.45, P4 1.75 -> 1.48, P7 1.74 -> 1.50 ms; p90 -6..-9%), calls per tick 3,137 -> 2,848;
`overhead_baseline` (preview render path) branch = main (gl 182, py 7010). The other 11 recordings cannot be replayed by
the Waveform tick on either tree. Evidence
`.artifacts/evidence/visualizers/waveform_ribbon/logical_tick/20261107_logical_tick/` and
`.../20261107_tick_cut2/` (main checkout, local, git-ignored). Third cut (19 Dec 2026, the cut's side findings): the
capture's ~160 control reads and whole-configuration comparison run only when a settings epoch moved
(`config_applier.bump_settings_epoch`, written before and after by `_apply_spec_controls` and
`apply_presentation_inputs`, the only writers of the stored controls; a host that keeps no epoch is read in full), and
the common style freezes through the capture host's `FrozenFieldsMemo`; micro-benchmark per tick, reads 26.7 -> 2.3 us
(x11.5), style freeze 8.6 -> 5.6 us; `tests/test_logical_capture_settings_token.py` (mutation-checked).
