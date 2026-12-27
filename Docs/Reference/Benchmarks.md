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
- Close games, video and other GPU work if you can, and check nothing is left over from earlier
  load tests before calling a run quiet. The run reports what else was running anyway.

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

The Python lifecycle test (`test_transition_lifecycle_contract.py`: warm-up, park and release counted by the GL object
ledger) was deleted at N5.2h with the Python renderers; the native core's own checks (`native/core/python/`) and
`tools/gl_object_ledger.py` remain.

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
| Amber Night | Concrete Rain | 26 | 28 |
| Soft Rays | Extruded Bubble | 21 | 28 |
| Night Drive | Waveform | 27 (30) | 28 (32) |
| Spire Garden | Neon Lake | 26 | 26 |
| Deep Water | Extruded Bubble | 19 | 25 |
| Back Alley | Concrete Rain | 22 | 24 |
| Silk Bands | Waveform | 23 (30) | 24 (31) |
| Bead Me Up | Waveform | 20 (25) | 21 (26) |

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
| Amber Night, street finished | 25 | 21 | 22 | | |

- **Ice Passage does not shrink as it should:** at a sixteenth of the pixels it still takes a quarter. About 1 ms of its
  5 does not hang on the size ([its cure](../Tasks/Performance.md)).

27 Dec 2026, the same scenes from a clip and in the app. These clips and the app's share were read before the card was
held at its clocks; the processor and the pictures a second stand:

| Scene | Card, clip | Card, app | Processor, app | Pictures a second |
| --- | --- | --- | --- | --- |
| Ice Passage | 42 % | 40 % | 2.8 % | 89 |
| Canopy Cut | 40 % | 36 % | 3.0 % | 87 |
| Rain Slick | 36 % | 35 % | 3.0 % (5.3 before R-320) | 89 (49 before) |
| Amber Night | 26 %, street finished | 35 %, street being built | 1.7 % | 89 |

## Recorded sessions (moved from `Current_Plan.md`, 11 Nov 2026)

**7 Nov quiet-machine session** (stopped early by the lead; receipts under
`.artifacts/evidence/performance/quiet_session/20261107_quiet_session/<task>/receipts.md`). Owed re-runs are on the
plan (§3, "Lead, the quiet machine").

- **Overhead baseline** (`tools/baselines/overhead/2026-11-07_4bb2b775.json`). Against 123e1209 every Visualizer
  gains +46 Python calls a frame, arriving exactly at efea1304 (AC-08's `rendering/quick/gl_query.py`): not a
  regression (Spectrum 757 -> 803, Extruded Spectrum 1179 -> 1225; AC-12 adds none; each wrapper call replaces a
  PyOpenGL checked getter, about 2.7 us against about 13 us a query; control-relative render CPU fell: Spectrum
  2.04 -> 1.26 cf, Extruded Spectrum 3.29 -> 2.12 cf). GL calls and control-relative CPU are flat. Burn's +14 Python
  calls a frame (AC-20's per-frame spec lookup) were fixed in 0b3048b6 (407 again).
- **M0 Extruded Bubble baseline** (`2_m0_eb_baseline/`): four views (canonical, wide, tall, display) x idle/game60 on
  one monitor, plus canonical and display on two monitors. Only the display-sized view moves: under game60 its render
  mode is 8.2 ms against 4.4 at the card (over the 8 ms budget of the Expanded Visualizer plan §0.7) and fps 64
  against 73. Tick (5.1 ms game60, 2.7 idle) and GIL do not depend on size.
- **Waveform tick cut under game60** (`3_waveform_tick_cut/`, one clean round): main against `946e14b3^` tick -5 to
  -10 %, fps +6-12 % on P1/P4/P7. Indicative only (confounded by the other 193 commits). Waveform stays far over
  budget under game60 (GIL > 0.7, render 16-21 ms).
- **Waveform follow-ups merged the same day:** the music-vs-response check found no mid-song kick muted (Group Wave
  shows single kicks least; Whole Swell plateaus on flat loud songs, which reads as sustained). Floor first: the lift
  limit went from 1.5 to 3 and the top takes back at most 1.5; floor contact at 1282x1005 fell from 7-49% to 0-2.2%
  with no crest above the top. Evidence:
  `.artifacts/evidence/visualizers/waveform_ribbon/followups/20261107_followups/`.
- **GC freeze steady check** (`4_gc_freeze_steady/`): Bubble P1, 600 s game60 clean: no steady gen1/gen2, heap 180,685
  objects frozen at reveal and 87 left.
- **11 Nov re-baseline** (`tools/baselines/overhead/2026-11-11_4658981b.json`, 1920x1080; other processes' CPU 16.4%
  median (max 47.8%), GPU clock 750 MHz, 114/114 passes admitted: only the counts are read). The Python-call rises
  since `4bb2b775` (same tree as `81959727` on the rewritten history), attributed by per-function call counts at
  chosen commits: Scene3D content rotation (`f6328336`: the target's output frame and its `getattr`s on every
  Scene3D transition and mode, +4 to +7), the framed horizontal cap (`0afc19cb`: Extruded Bubble's optical height
  re-imported `framed_camera` through PySide's import hook and re-solved the lens every frame, +26, ~2.7 us) and
  Waveform Preset 1's Left To Right travel (`50a43e0d`, authored content engaging the mirror path, +16). Fixed in
  `4658981b`: the target turns only a turned scene's frame, EB resolves its optical height on its edges, the travel
  mirror is a constant. Against 7 Nov the counts now read +2 in every Scene3D transition, Oscilloscope +3, Sphere +4,
  Extruded Spectrum +5, Extruded Bubble +3, Waveform Ribbon +15 (the authored mirror path). Neon Lake's 5684 -> 5313
  Python and 354 -> 361 GL calls (GPU relative 1.14 -> 1.44 ms) are `33912e5a`'s terrain growth and reaction tables,
  new mode work. Evidence: `.artifacts/evidence/native_core/20261111_attribution/`.
- **Load session, 11 Nov** (lead, game60, invisible saver, `anything_mixed2`, no agent running; other processes
  73-78 % CPU, GPU 61-66 % at 2760 MHz in every run; evidence under
  `.artifacts/evidence/visualizers/{waveform_ribbon,spectrum}/live_check/20261111_load_r*`):
  - Waveform Preset 4, engine worker: 59.4 fps, render mode 10.4 / 12.7 ms (median / p90), swap gap 15.9 / 20.2
    ms, 1.4 % late, 3.3 hitches a minute, frame take 0.76 ms, worker tick to publish 6.2 / 7.7 ms; first 2 s
    after startup 86 frames, 3.5 % late.
  - Waveform Preset 4, in process: 40.6 fps, render mode 14.0 / 17.4 ms, swap gap 24.0 / 29.0 ms, 37.7 % late,
    7.2 hitches a minute, logical tick 14.5 / 20.2 ms (7.1 ms CPU); first 2 s 69 frames, 75 % late.
  - One Settings round trip on the worker at 60 s: 7.8 s in all, stop 0.46 s, barriers complete, thawed and
    re-frozen, no failure; RSS 823 to 862 MB, private 1271 to 1171 MB.
  - Card materials, alternated second pair (Normal then Glass; Spectrum Preset 1; interval 8 s, 5 s random
    transitions; 90 s each): fps 89.5 / 89.6, late 0.2 % / 0.2 %, hitches 0.73 / 0.73 a minute, publish to swap
    10.8 / 11.6 ms median, saver tree 106.1 / 105.7 % of a core. No measurable Glass cost; the first pair's
    +16 % of a core (below) was one unalternated pair and did not repeat.
- **Card materials** (`5_card_materials/`, one Glass/Normal pair): Glass costs about +16 % of a core on the render
  thread (53.7 against 37.5), publish->swap +3 ms, hitches 2.46 against 2.05 a minute, at the same late %.

**Pre-flip reference, Visualizer modes (lead, 15 Nov; the "before" side of the native flip).** The Python OpenGL
renderers on the engine worker, measured before N5.2h deletes them. `tools/visualizer_live_check.py`, invisible saver,
each mode at the profile's own preset, 45 s, recorded music (`anything_mixed2`), at commit `01cac56f`. Idle is the
operator's general use (other processes about 9-19 % CPU, GPU util 13-59 % median during the runs, displays on); game60
is the load generator (GPU 50-100 % util at about 2760 MHz, other processes 69-85 % CPU). Baseline
`tools/baselines/preflip/20261115_modes_python_gl.json`; per-mode evidence under
`.artifacts/evidence/performance/preflip/20261115_modes_{idle,game60}/`. The full matrix (every transition, both sizes,
`tools/preflip_pack.py`) is owed and runs only while the operator's displays are off. Render times are the
Visualizer's own draw (ms); late is steady late %, hitches a minute.

| Mode | Idle fps | Idle render med / p90 | Idle late % | game60 fps | game60 render med / p90 | game60 late % | game60 hitches | game60 GPU util % |
|---|---|---|---|---|---|---|---|---|
| spectrum | 92.5 | 0.34 / 0.47 | 0.1 | 92.3 | 0.5 / 0.66 | 0.1 | 0.0 | 50.0 |
| devcurve | 92.8 | 0.5 / 0.71 | 0.0 | 92.1 | 0.85 / 1.11 | 0.1 | 0.0 | 67.0 |
| bubble | 91.7 | 0.77 / 1.2 | 0.1 | 90.0 | 1.29 / 1.93 | 0.1 | 1.6 | 100.0 |
| oscilloscope | 93.3 | 0.57 / 0.85 | 0.0 | 91.7 | 1.0 / 1.51 | 0.1 | 1.59 | 63.0 |
| sphere | 90.4 | 0.47 / 0.74 | 0.0 | 90.1 | 0.76 / 1.25 | 0.1 | 1.6 | 61.0 |
| extruded_spectrum | 90.4 | 0.48 / 0.71 | 0.1 | 94.8 | 0.84 / 1.59 | 0.1 | 0.0 | 60.0 |
| extruded_bubble | 91.4 | 4.56 / 6.07 | 0.1 | 61.2 | 6.84 / 9.06 | 2.9 | 1.63 | 100.0 |
| waveform_ribbon | 89.4 | 7.15 / 8.88 | 0.1 | 67.6 | 11.08 / 13.71 | 0.7 | 4.83 | 58.0 |
| shockwave_grid | 91.6 | 2.33 / 3.23 | 0.0 | 69.8 | 5.28 / 7.1 | 0.2 | 1.66 | 100.0 |

Read: under game60 the three heavy 3D modes fall below 70 fps (Extruded Bubble 61, Waveform 68, Neon Lake 70) with
render medians of 5-11 ms; the 2D modes and the lighter 3D modes hold about 90 fps with render under 1.3 ms.

**Native Visualizer timing receipt, 23 Nov.** Two 45 s invisible 4K Display 1 runs on recorded `anything_mixed2` showed
3,523 correlated Bubble swaps and 1,964 Waveform Ribbon swaps in their steady intervals. Bubble used 101 % of one CPU
core and 943/1,304 MB RSS/private bytes. Waveform used 140 % and 974/1,641 MB. The operator's game was active;
whole-machine GPU utilisation medians were 38 % and 44 %. [Native timing
pack](../../tools/baselines/preflip/20261123_native_viz_timing_d1.md).

The same Waveform preset and copied settings, run in Vulkan/OpenGL/Vulkan order, gave 50.0/77.2/51.4 draws per second
with median swap gaps of 20.41/12.18/19.23 ms. On Vulkan, about 90 GUI present requests per second produced about 51 Qt
frame starts per second. The recorded worker supplied about 90 publications per second on all three routes. Stack
conditions and raw trace locations are in
`.artifacts/evidence/visualizers/shared/native_viz_timing/20261123_draw_swap_receipt/waveform_vulkan_opengl_vulkan.json`.
The median interval from Qt's after-render callback to the correlated swap was about 0.6 ms on Waveform Vulkan. The
median interval from that swap to the next Qt frame start was 14.6/13.4 ms, compared with 8.9 ms on Bubble Vulkan. About
three quarters of Waveform Vulkan's frame cycles contained multiple GUI present requests. See
`qt_cycle_phase_breakdown.json` in the same receipt directory.

**Pre-flip reference, transitions (lead, 15 Nov).** The load set chosen by measured cost (operator: parity and
regressions are proved per port, so five transitions suffice for the load comparison): the four heaviest by the 14 Nov
overhead baseline and Crossfade as the light control. `tools/preflip_pack.py` session mode, one invisible saver session
per state on Display 1 (3840 x 2160, 60 Hz, so fps is vsync-capped and render time is the comparison figure),
canonical durations pinned. Baseline `tools/baselines/preflip/20261115_transitions_python_gl.json`.

| Transition | Idle render med / p90 (ms) | Idle saver CPU % | game60 render med / p90 (ms) | game60 saver CPU % |
|---|---|---|---|---|
| Exploding Tiles | 2.70 / 3.73 | 51.3 | 3.47 / 4.61 | 35.1 |
| Volumetric Dissolve | 2.63 / 3.45 | 41.6 | 4.07 / 5.76 | 61.7 |
| Disintegrate | 2.79 / 3.67 | 55.8 | 3.85 / 5.27 | 52.1 |
| Jigsaw | 1.76 / 2.38 | 22.9 | 3.85 / 5.67 | 59.3 |
| Crossfade | 1.37 / 1.83 | 20.3 | 2.28 / 3.11 | 29.7 |

All rows held about 61 fps with 0 % late frames. The flip's acceptance reruns `tools/preflip_pack.py --compare`
against both baselines on Vulkan and on native OpenGL.

**N5.2h native transitions against Python, OpenGL (28 Nov).** `--cost` over 89 variants at 1440p and 4K on the same
frames (evidence `n5_2h/20261128_n52h_box6_*`): 70 rows at or under Python; the rest over by at most the composite's
fixed share (0.0154 ms at 1440p, 0.0297 ms at 4K) plus noise; one named beyond, 1440p `crumble_both_4x` +0.043 ms (the
RGBA16F velocity share).

**Extruded Bubble native C round (28 Nov).** Whole-surface GPU median/p90 ms: card 3.50/4.25 OpenGL, 2.32/2.65
Vulkan; 1440p 9.54/10.38 OpenGL, 9.22/10.26 Vulkan; 4K 17.23/20.28 OpenGL, 18.43/20.45 Vulkan. Live native Vulkan
after the settings-cost fix: 88.8 fps (swap gap 11.1/14.6 ms, 0.2 % late) against the Python route's 82 fps.

**Extruded Spectrum native T (29 Nov, displays on, `20261129_t_{opengl,vulkan}`).** Vulkan native 89.7 fps, swap
11.12 ms, 0.1 % late, render 0.98/1.33 ms, GPU 1.87 ms a frame, CPU 46 % of a core; OpenGL (Python) 92.1 fps.
