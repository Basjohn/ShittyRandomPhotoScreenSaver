# Benchmarks and lifecycle checks

How to measure what a transition or Visualizer mode costs, how to tell a real change from a busy
machine, and what results to expect. The offscreen tools draw through the native core's hidden host (Vulkan):
no window, no runtime. Related: `Docs/Guardrails/Performance_Optimization_Contract.md` (when a
baseline is required), `Docs/Reference/Harness_Index.md` (all harnesses), `Docs/TestSuite.md`.

**What changed on 28 Nov 2026 (N5.2h, the Python renderers deleted).** `tools/overhead_baseline.py` measures the native
transitions only: the wall time of a drawn frame against a native Crossfade control. It no longer measures Visualizer
modes, GPU queries, or GL and Python calls a frame. All 24 files in `tools/baselines/overhead/` are older (10 Oct to 14
Nov, also before Qt 6.12.0) and cannot be compared with a new run: `--compare` against any of them that holds a
transition stops with `KeyError: 'gpu_median'` (checked 22 Dec). So record the "before" yourself on the parent commit.
A Visualizer mode's cost is `tools/visualizer_replay/native_stream_cost.py` (GPU time per pass on a delivered take) or,
live, `tools/visualizer_live_check.py`. The sections marked "until 28 Nov" explain the stored files, not today's tool.

| Tool | Answers | Typical run |
|---|---|---|
| `tools/overhead_baseline.py` | What every showcase transition costs, before and after a change | minutes (all), seconds (`--match`) |
| `tools/visualizer_replay/native_stream_cost.py` | What one Visualizer mode's take costs on the GPU, by pass, at card size, 1440p or 4K | seconds to minutes a take |
| `tools/preflip_pack.py` | The live-saver matrix (every mode and transition, two sizes, idle or `--load game60`) stored as a named baseline and compared per row; a thin driver over `visualizer_live_check.py` | `--list` prints rows and minutes; about 64 min a size idle, 79 loaded (lead, real displays) |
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

**Today:** each pass draws the native Crossfade control, then every case, in an order that rotates from pass to pass. A
case's `native_rel` is its median frame time over the control's in the same pass, so a busy machine moves both; the
lowest of `--passes` (3) passes is kept and `native_noise` is their spread. A comparison flags a case only when it rose
by more than `max(20%, twice the noise)`. The time is the whole frame's (draw, submit and readback), not a GPU query.

**Until 28 Nov (what the stored baselines hold):**

Each sampled frame is rendered three times, each time right after a **control**: one fixed
Crossfade frame drawn eight times. Only the fastest repeat of each counts, then the median over
frames (48 by default, spread over the run's progress). Cases run **round-robin** on one shared
context, so a burst of outside load spoils one pass of many cases rather than every pass of one.
A pass whose control GPU time ran more than 35% over the controls' lower quartile shared the GPU
with something else; it is rejected and the case is measured again in a later round (up to
`--max-rounds`). The machinery lives in `tools/bench_stability.py` (`PairedBench`, `BenchCase`,
`LoadGate`, `ThreadCpuClock`, `SystemSampler`).

Every case is recorded three ways:

- **Absolute** milliseconds: `gpu_median` (`GL_TIME_ELAPSED`), `cpu_median` (wall time of the render
  call) and `cpu_thread_median` (the render thread's own CPU time, `QueryThreadCycleTime`, which
  preemption by other processes does not inflate).
- **Relative**, in **Crossfade frames (cf)**: `gpu_rel` and `cpu_rel`, the case divided by the
  control measured beside it. GPU clock state, contention and a busy core's slowdown move case and
  control alike and cancel. **Compare runs on these.**
- **Deterministic counts**: `gl_calls` (every OpenGL call per frame) and `py_calls` (Python function
  calls per frame). They do not move with load at all: any rise is real added per-frame work.

System conditions are sampled after every pass (other processes' CPU, memory, GPU busy, graphics
clock, temperature; GPU figures need `nvidia-smi`) and recorded per case (`env`) and per run (`load`).

## Reading the output (until 28 Nov)

Today's tool prints one line per case and pass: the frame's milliseconds and its multiple of the control.

```
  transition liquid_lens/default   gpu  0.042 ms =   5.13 cf  cpu  0.258 ms =  1.30 cf  noise   2%  admitted 3/3  gl    58  py  406.5
  load: 93/154 passes admitted; control GPU quiet 0.009 ms, range 0.008-0.035 ms, wall CPU 0.080-0.196 ms
  conditions: other processes' CPU median 3.3% (max 18.8%), memory 55.5%, GPU busy 21.0% (max 100.0%), GPU clock 1785.0 MHz, 41.5 C
```

- `gpu ... ms = ... cf`: absolute GPU median, then the same in Crossfade frames.
- `cpu ... ms = ... cf`: the render thread's CPU time, then relative.
- `noise`: the spread of the case's admitted pass medians (relative GPU). Below 10% is normal for
  anything costing 0.05 ms or more; cheap cases (under ~0.03 ms) show large noise because the
  timer, not the work, dominates.
- `admitted a/b`: admitted passes out of passes run. Needing more passes than `--passes` means the
  GPU was shared during some of them.
- `load` / `conditions`: the run's admission and what else the machine was doing.

A comparison prints both runs' conditions, warns when they differ enough to mislead (other
processes' CPU by 15 points, GPU busy by 15, GPU clock by 150 MHz, temperature by 10 C), warns
when the old baseline predates the relative method, and then flags only:

- a GPU rise beyond `max(20%, 0.05 ms, twice either run's noise)`, judged on relative figures;
- a CPU rise beyond `max(50%, 0.15 ms, twice the noise)`: a hint, not proof (see limits);
- **any** rise in `gl_calls` or `py_calls`: real added work, whatever the conditions.

## Expected results (until 28 Nov)

No reference has been recorded with today's tool yet ([Hygiene](../Tasks/Hygiene.md) holds the box).

Measured 2026-10-11 on an RTX 4090 at 2560x1440 (`tools/baselines/overhead/2026-10-11_fea39fd6.json`;
1 cf there was about 0.018 ms of GPU and 0.077 ms of thread CPU):

- **Same code, two runs: "no regressions".** Between a run under full CPU load at a 540 MHz GPU
  clock and a quiet one, relative GPU figures agreed within 8% for 90% of cases (absolute ones moved
  by up to half); between two quiet runs whose GPU clocks were 1410 and 1785 MHz, nothing was flagged.
  The latest reference, `2026-10-11_ffa71024.json`, was recorded with other processes using 42% of
  the CPU and the GPU 73% busy; compared with the quiet `2baf6568` run it flagged only the intended
  call-count changes (the shared one-program renderer's +2 Python calls, the Liquid Lens redesign) and
  no timing on any untouched transition or Visualizer mode.
- **Relative CPU** still moves up to about 30% between busy and quiet runs (CPU power states and
  SMT siblings slow the thread itself), so CPU flags are hints; call counts are the proof.
- **Admission**: 60-100% of passes on a working desktop; much lower means something was competing
  for the GPU the whole time (the relative figures still hold; the absolute ones do not).
- **Counts** are identical from run to run and from size to size.

Reference figures (relative GPU in cf, thread CPU in ms, counts per frame):

| Case | GPU (cf) | Thread CPU (ms) | GL calls | Python calls |
|---|---|---|---|---|
| Crossfade | 0.66 | 0.078 | 49 | 301 |
| Wipe | 1.07 | 0.150 | 50 | 306 |
| Liquid Lens (2026-10-11 pitstop design) | 5.13 | 0.10-0.26 | 58 | 406 |
| Jigsaw Piece Flip | 6.59 | 0.281 | 119 | 863 |
| Exploding Tiles | 10.85 | 0.444 | 170 | 1055 |
| Melt / Drip | 21.00 | 0.094 | 50 | 369 |
| Particle | 152.4 | 0.145 | 65 | 385 |
| Spectrum | 2.40 | 0.183 | 17 | 754 |
| Sphere | 6.86 | 0.394 | 78 | 1473 |
| Shockwave Grid (flat scene before Neon Lake) | 15.89 | 0.429 | 146 | 1883 |
| Oscilloscope | 144.0 | 0.325 | 17 | 1768 |

Every transition's own steady cost is recorded beside it in `Docs/Reference/Transitions.md`.

Neon Lake's foundation reference is `tools/baselines/overhead/2026-10-13_6a63dcda.json` at 960×540, compared
with `2026-10-13_000e222e.json`. All unchanged consumers retained their deterministic call counts. Neon alone added
its new scene work (146→180 GL calls, 1883→2256 Python calls); its control-relative GPU equivalent rose from 0.190 to
0.243 ms under different GPU clock conditions. These are foundation measurements; later optional point/celestial
features require their own focused measurements, not attribution to unchanged consumers.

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
