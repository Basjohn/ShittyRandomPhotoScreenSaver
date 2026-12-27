# Benchmarks and lifecycle checks

How to measure what a transition or Visualizer mode costs, how to tell a real change from a busy
machine, and what results to expect. The offscreen tools draw through the native core's hidden host (Vulkan):
no window, no runtime. Related: `Docs/Guardrails/Performance_Optimization_Contract.md` (when a
baseline is required), `Docs/Reference/Harness_Index.md` (all harnesses), `Docs/TestSuite.md`.

`tools/overhead_baseline.py` measures the native transitions only: the wall time of a drawn frame against a native
Crossfade control. The 24 files in `tools/baselines/overhead/` are of October and November 2026, when Python drew: they
are kept as history, and a comparison names their cases and judges none. So record the "before" yourself on the parent
commit. A Visualizer mode's cost is `tools/visualizer_replay/native_stream_cost.py` (GPU time per pass on a delivered
take) or, live, `tools/visualizer_live_check.py`.

What the core records in a frame needs no clock: `Host.work_counts()` (`rendering/native/frame_work.py`, always on)
counts passes, draws, dispatches, copies, barriers and bytes for the window and each surface's share. The live check
reports `core_work` (the usual frame and the total), a `--frame-trace` holds the totals, and each row of
`tools/preflip_pack.py` keeps both.

| Tool | Answers | Typical run |
|---|---|---|
| `tools/overhead_baseline.py` | What every showcase transition costs, before and after a change | minutes (all), seconds (`--match`) |
| `tools/visualizer_replay/native_stream_cost.py` | What one Visualizer mode's take costs on the GPU, by pass, at card size, 1440p or 4K | seconds to minutes a take |
| `tools/preflip_pack.py` | The live-saver matrix (every mode and transition, two sizes, idle or `--load game60`) stored as a named baseline and compared per row, the core's work a frame among the figures; a thin driver over `visualizer_live_check.py` | `--list` prints rows and minutes; about 64 min a size idle, 79 loaded (lead, real displays) |
| `tools/gl_object_ledger.py` | Which GL objects are alive (usable in any harness) | n/a |

## Running

```
python tools/overhead_baseline.py --size 2560x1440                                   # full baseline
python tools/overhead_baseline.py --size 2560x1440 --compare tools/baselines/overhead/<older>.json
python tools/overhead_baseline.py --size 2560x1440 --match liquid_lens --compare <older>.json   # one effect
python tools/overhead_baseline.py --compare-only OLD.json NEW.json
```

- Use **2560x1440** (or the display you care about), the same for both runs: `<older>` is a file written since 28 Nov.
- A full baseline writes `tools/baselines/overhead/<date>_<commit>.json`; commit it when it is the
  reference for later comparisons. A `--match` run writes `<date>_<commit>_<match>.json`, compares
  only the cases it measured, and is normally not committed.
- **When to record one** (the contract's rule): before and after any shared-primitive or render-host
  change. Record the "before" on the parent commit, the "after" on yours, and `--compare` them.
- Never wait for or ask for a quiet machine: how to measure is [Visualizer_Proofs](../Guides/Visualizer_Proofs.md)
  section 7. The run reports what else was running.

## What is measured, and why it holds up on a busy machine

Each pass draws the native Crossfade control, then every case, in an order that rotates from pass to pass. A
case's `native_rel` is its median frame time over the control's in the same pass, so a busy machine moves both; the
lowest of `--passes` (3) passes is kept and `native_noise` is their spread. A comparison flags a case only when it rose
by more than `max(20%, twice the noise)`. The time is the whole frame's (draw, submit and readback), not a GPU query.

A mode's name in `--match` is refused: it would measure nothing. A comparison in which no case can be judged says so and
ends with an error, so an old file never passes for "no regressions".

## Expected results

No reference has been recorded with today's tool yet ([Hygiene](../Tasks/Hygiene.md) holds the box). Every transition's
own steady cost is recorded beside it in `Docs/Reference/Transitions.md`. What the stored files hold, how they were
measured and what was expected of them is in this file at commit `491ebdec6`.

## Lifecycle contract (no timing)

The warm-up, park and release counts of the old Python renderers' lifecycle test went with them; the native core's
checks (`native/core/python/`) and `tools/gl_object_ledger.py` remain.

## Limits

- Offscreen timing is not presentation timing: compositor, vsync, the second display and the
  runtime's own work are absent. Physical acceptance stays a separate gate.
- In the stored baselines, GPU costs under ~0.03 ms are timer-bound, CPU timings are hints, and a rise in `py_calls` or
  `gl_calls` is the evidence. A new run has none of the three: it proves frame time only.
- The control is Crossfade: a change to Crossfade itself shifts every relative figure together;
  that shows as every row moving the same way.

## What each Visualizer costs

Measured 25 and 26 Dec 2026 on the RTX 4090 with nothing beside it (`python -m tools.visualizer_replay.mode_load`):
Preset 1, 2560x1440, no upscaler, a recorded song. The card's time is brought to one clock (2.5 GHz), because a light
load leaves a card at its idle clocks where milliseconds say nothing. The step is one thread's work a frame. Two runs of
the same mode lie up to 17 % apart. **Load** is where the pill in Guided Setup and Settings starts from (`system_load`
in the mode registry; a new mode is measured here first; it shows one less for each of VRS and FSR that is on, and none
for DLSS): 1 to 5, whichever of card and step asks for more. For the card it is the share of a 90 Hz frame on one a
fifth as fast (below .11 ms, .33, .78, 1.55, above); for the step below 2 ms, 3, 4.5, 6.5, above.

| Visualizer | Card, High | Balanced | Performance | Step | Load |
| --- | --- | --- | --- | --- | --- |
| Spectrum | .03 ms | | | 1.7 ms | 1 |
| Extruded Spectrum | .06 ms | | | 1.3 ms | 1 |
| Voxel Sphere | .09 ms | | | .9 ms | 1 |
| Spline Curve | .13 ms | | | 2.3 ms | 2 |
| Oscilloscope | .15 ms | | | 1.3 ms | 2 |
| Bubble | .19 ms | | | 3.8 ms | 3 |
| Neon Lake | 1.20 ms | 1.05 ms | not drawn then ([R-316](../Historical_Bugs/R-316_Two_Modes_Drew_Nothing_On_Performance_And_KAK.md)) | 1.6 ms | 4 |
| Concrete Rain | 2.66 ms | 2.04 ms | 2.76 ms | .9 ms | 5 |
| Waveform Ribbon | 2.68 ms | 2.75 ms | 2.73 ms | 2.7 ms | 5 |
| Extruded Bubble | 3.03 ms | 2.74 ms | 2.44 ms | 2.9 ms | 5 |

The last three with Variable Rate Shading, as the app draws them. Without it: Concrete Rain 2.37, Waveform 3.15,
Extruded Bubble 2.92 ms, so at this size it gives little beyond what two runs differ by. Waveform's own Quality (Low,
High) changes nothing that can be measured here: 2.68 and 2.73 ms.

Whole pictures at 3840x2160, High, camera still, two rounds each unless one figure stands:

| Preset | Card | Without its own part |
| --- | --- | --- |
| Waveform, Rain Slick | 5.09, 5.01 ms | 2.94, 2.94 ms without stones |
| Extruded Bubble, Abyssal Lanterns, six colonies | 2.68, 2.78 ms | 2.53, 2.64 ms without lanterns |
| Extruded Bubble, Canopy Cut | 4.79, 5.08 ms | |
| Neon Lake, Rainfall Echo | 1.70 ms (1.05 at 2560x1440) | 1.48 ms (.85) without rain |

## How much of the computer a scene takes

`tools/scene_load.py MODE:PRESET ...` draws two seconds from the middle of a recorded song at 4K, with everything the
scene has gathered by then, and gives its share of the whole graphics card. With `--app` it plays the scene in the real
app, unseen, for the app's whole part of the processor and for what a clip cannot tell: whether 90 pictures a second are
kept. The operator weighs a scene by these figures and not
by milliseconds (27 Dec 2026), and by 4K: the size of a card (`--card`) is looked at only to see that the cost shrinks
with the picture as it should, and a scene where it does not has a defect.

A clip's share is of the card at its full clocks, 2775 MHz and its memory's 10501: a known load of our own between the
pictures holds it there while it is read, and the clocks stand beside the figure. This is the one to weigh scenes by.
The app's share (`--app`) is of the card as it is then: it counts the core's clock and not the memory's, which can sleep
at 405 to 5001 MHz under a light scene, and the same picture then takes twice the cycles (Violet Ice 10 million for
4.5). So a light scene looks heavier in the app than it is; a heavy one keeps the card's clock up by itself. *A card a
fifth as fast* is the same share times five; above 100 % such a card cannot keep 90 pictures a second.

**The presets of the four heavy modes** (27 Dec 2026, RTX 4090, 4K, High, Native with Variable Rate Shading, percent of
the whole card at 90 pictures a second). Two seconds of one song in which the bass sets in; *the heaviest moment* is the
ninth of a second that costs most. Another song has other moments. Evidence:
`.artifacts/evidence/performance/scene_load/20261227_all_presets_awake/`.

| Preset | Mode | Average | Heaviest moment |
| --- | --- | --- | --- |
| Night Water | Extruded Bubble | 36 (46 before its glass's two cuts) | 54 (71) |
| Deep Red Ocean | Extruded Bubble | 39 | 53 |
| Canopy Cut | Extruded Bubble | 42 | 47 |
| Ice Passage | Extruded Bubble | 40 (45 before its floes' cut) | 45 (46) |
| Ember Drift | Extruded Bubble | 34 | 43 |
| Kelp Cathedral Soft Focus | Extruded Bubble | 36 | 41 |
| Kelp Cathedral | Extruded Bubble | 34 | 40 |
| Indie Gogo | Extruded Bubble | 30 | 36 |
| Rain Slick | Waveform | 34 (38 before its mode's cuts) | 35 (39) |
| Abyssal Lanterns | Extruded Bubble | 24 | 34 |
| Abyss | Extruded Bubble | 29 | 33 |
| Looking Down | Extruded Bubble | 23 | 29 |
| Soft Rays | Extruded Bubble | 21 | 28 |
| Night Drive | Waveform | 27 (30) | 28 (32) |
| Spire Garden | Neon Lake | 26 | 26 |
| Amber Night | Concrete Rain | 22 (26 before its water's cuts) | 25 (30) |
| Deep Water | Extruded Bubble | 19 | 25 |
| Silk Bands | Waveform | 23 (30) | 24 (31) |
| Bead Me Up | Waveform | 20 (25) | 21 (26) |
| Back Alley | Concrete Rain | 17 (22) | 20 (25) |

Read for .9 s before the bass only: Neon Lake: Crescent Gap 26, Synthwave Dawn 24, Signal Shore 20, Synthwave Smooth 20,
Synthwave 19, Cloud Haven 19, Rainfall Echo 15; Waveform, after [its
cuts](../Tasks/Performance.md#8w-waveform-reference): Aurora Lake 19, Teal and Ember 16, Sunset Swell 14, Complete Scene
13, Deep Sea Gold 13, Neon Tide 12, Violet Ice 12, Shadow Theatre 12. The light modes, their first preset: Spline Curve,
Bubble and Oscilloscope 2, Sphere, Extruded Spectrum and Spectrum 1.

- **Extruded Bubble is the mode that swells with the music, by its glass:** Night Water's heaviest moment is 54 % of the
  card as its bass bubble grows (71 before its glass's two cuts, 27 Dec; 65 after the first). Its step `shells` was
  nearly half of the card's work there before the second cut ([the item](../Tasks/Performance.md)).
- **An upscaler does not help there:** the glass is drawn after it, at the card's full size. Before those cuts, Night
  Water's heaviest moment was 68 % with DLSS as with FSR, its average 44. Deep Red Ocean's is 48 with DLSS, its average
  35.

The rest was read before the bass, .9 s each:

| The heaviest otherwise, percent | Native 4K | DLSS Quality 4K | FSR Quality 4K | Native 1080p | Native 960x540 |
| --- | --- | --- | --- | --- | --- |
| Ice Passage | 45 | 34 | 34 | 20 | 12 |
| Rain Slick | 35 | none | none | 13 | 5 |
| Canopy Cut | 37 | 23 | 24 | 15 | 8 |
| Kelp Cathedral Soft Focus | 30 | 23 | 23 | | |
| Night Drive | 27 | none | none | 12 | |
| Amber Night, street finished, before its water's cuts | 25 | 21 | 22 | | |

- **Ice Passage does not shrink as it should:** at a sixteenth of the pixels it still takes a quarter. About 1 ms of its
  5 does not hang on the size ([its cure](../Tasks/Performance.md)).

27 Dec 2026, the same scenes from a clip and in the app. These clips and the app's share were read before the card was
held at its clocks; the processor and the pictures a second stand:

| Scene | Card, clip | Card, app | Processor, app | Pictures a second |
| --- | --- | --- | --- | --- |
| Ice Passage | 42 % | 40 % | 2.8 % | 89 |
| Canopy Cut | 40 % | 36 % | 3.0 % | 87 |
| Rain Slick | 36 % | 35 % | 3.0 % (5.3 before R-320) | 89 (49 before) |
| Amber Night, before its water's cuts | 26 %, street finished | 35 %, street being built | 1.7 % | 89 |

## Recorded sessions

The November 2026 sessions (overhead re-baselines, load sessions, card materials, the Python renderers' "before" rows
and the first native timings) are [history](../Historical_Work/Benchmarks_Sessions_2026-11.md). Their data:
`tools/baselines/preflip/` and `tools/baselines/overhead/`.

