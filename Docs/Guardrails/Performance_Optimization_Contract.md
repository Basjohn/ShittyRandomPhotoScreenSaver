# Performance Optimization Contract

This document is the canonical admission/acceptance contract for SRPSS performance work on the accepted Qt Quick
runtime.

Read it before changing cadence, scheduling, GC policy, resource lifetime, Quick presentation, Visualizer analysis,
caching, or instrumentation in the name of performance.

Cross-links:

- live sequence/checklists: `Current_Plan.md`
- global safety priority: `Docs/Guardrails.md`
- Visualizer presentation/reactivity: `Docs/Guardrails/Visualizer_Presentation.md`
- R-69 failed viewport-compression lesson:
  `Docs/Historical_Bugs/R-69_Bubble_Extreme_Viewport_Global_Radius_Compression.md`
- R-71 audio-allocation/GC history:
  `Docs/Historical_Bugs/R-71_Visualizer_Audio_Per_Frame_Task_And_DSP_State_Allocation.md`
- final installed/physical acceptance: the feature's own Reference/Future_Work/Historical_Bugs doc + `Docs/TestSuite.md`

## Retired audit proposals (R-100 and legacy repaint failures)

The September 2026 runtime audit explicitly rejected treating small theoretical CPU savings as permission to weaken the
accepted logical freshness, Bubble fidelity, or Qt Quick scheduling authority. Do **not** re-propose, without new
measured evidence, forced swap interval 1, arbitrary GIL switch/GC tuning, render-thread priority boosts, visualizer
cadence/Update coalescing, speculative per-frame presentation caches, a Python display-refresh timer or
`frameSwapped → requestUpdate()` rescue, legacy pending-paint/paint-ack throttles, or restoring the old QWidget/GL
overlay repaint machinery. These ideas were tested or rejected for architecture/fidelity reasons, not merely forgotten.
The prohibition on a Python-driven Vulkan/D3D port remains: rendering belongs to the compiled native core. Keep
diagnostic deep traces opt-in and outside normal frame work.

**Vulkan lossy-optimisation policy (operator override 1 Dec; VRS/quality-UX refinement 4 Dec 2026):** the earlier
DLSS/FSR prohibition is withdrawn now that the native Vulkan core is in use, and Render Method (Native | DLSS | FSR) is
accepted for Extruded Bubble's whole scene ([Upscalers guide](../Guides/Upscalers_DLSS_FSR.md) owns placement and
proof); temporal reconstruction was not the initial lossy route. First remove avoidable exact work and
allocation/resource churn. Then, where a measured 4K pass is fragment-shader-heavy and spatially smooth, test **Variable
Rate Shading before temporal reconstruction or blanket render scaling**, following
`Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6. Sharp lines, dots, particles, silhouettes, UI/text and
other high-frequency content remain 1x1 unless new evidence and operator review explicitly reopen them.

**What counts as a loss (operator, 26 Dec 2026).** VRS and DLSS as built here do not: they stand within near-pixel
levels of the full picture, and are used wherever a mode gains from them. A quality level that shows less does, and is a
last resort. So work goes into what makes every level cheaper, native core and Vulkan first, because everybody gains
from it; that Performance costs hardly less than High in the heavy modes is by intent and no defect. FSR was not named
and is judged as before.

For one scene input, **Native/MSAA and DLSS/FSR reconstruction are mutually exclusive render methods**, not additive
quality switches. Do not feed a conventional resolved MSAA scene into DLSS/FSR merely because both features are
available. VRS may coexist with a render method only after that exact combination is separately admitted for the mode.
No two lossy mechanisms are stacked by a default without combination proof. Placement and proof live in the [Upscalers
guide](../Guides/Upscalers_DLSS_FSR.md); the user-facing design in `Docs/Future_Work/Scene3D_Quality_Architecture.md`.

**Frame Generation is out of scope** for the current quality architecture: do not propose it for continuously reactive
Visualizers or cheap short-lived transitions without a newly measured problem and explicit operator reopening.

Keep the earlier thin-line, particle, transparency and temporal-response concerns as risks to measure on affected
content rather than categorical bans on all future techniques. Any VRS, reduced-resolution, sample-count or
reconstruction admission still requires this contract's fidelity, reactivity, cadence and lifecycle proof; permission
to investigate does not accept a visual change or alter Qt Quick's scheduling authority. An old repair's
**30-second/no-paint** workaround is not current Qt Quick policy.

## 1. Definition of good performance

SRPSS performance is good when the application remains **fresh, reactive, smooth and bounded under realistic load**.
Lower counters are useful only when those qualities remain intact.

Priority order:

1. correctness and authored visual behavior;
2. source/snapshot freshness and Visualizer reactivity;
3. rare-stall / p95-p99-max behavior;
4. lifecycle/resource stability across recreation;
5. physical smoothness/pacing;
6. removal of measured useless work/allocation;
7. CPU/GPU/task/count averages;
8. cosmetic benchmark numbers.

A change that improves a lower item by damaging a higher item is a regression.

## 2. Golden invariants — performance work may not weaken these

Before any performance patch, confirm every relevant box remains binding:

- [ ] Visualizer authored/logical evolution remains approximately the intended ~90 Hz class when active.
- [ ] Newest-state semantics remain intact; do not add FIFO/catch-up queues or deliberately present stale history.
- [ ] Source/snapshot age remains healthy; a prettier FPS/GC/CPU number with materially older visible state is not an
      optimization.
- [ ] Bubble preserves R-69: no global viewport-dependent compression of head/radius response, motion, Ghost/history
      displacement or other authored reaction.
- [ ] Spectrum/Oscilloscope/Spline Curve (`devcurve`) geometry adaptation may reframe/reflow/smooth presentation but may
      not quietly weaken musical response.
- [ ] Bubble temporal fidelity/integration remains intact; do not skip authored logical steps to reduce work.
- [ ] If Bubble itself is touched, idle traces are not acceptance: require an active-music physical lane proving source
      freshness, attack/settle, elasticity/breathing, loud-passage expansion, ghost/tail motion and operator feel.
- [ ] The persistent `visualizer.audio_analysis` lane remains one-in-flight + newest-pending, with no per-frame generic
      Future/task fallback.
- [ ] Media remains native-event-owned plus slow reconciliation/watchdog; no fast polling resurrection.
- [ ] Cursor Halo passive pointer motion remains native `QCursor` presentation; do not turn pointer motion back into QML
      scene invalidation.
- [ ] R-63 keeps `black=0`; a harmless bounded shared-edge device-pixel overshoot is preferable to exact-cover logic
      that can revive fullscreen-flip black flashes.
- [ ] Ordinary CUSTOM uniform scale remains absolute/persisted with the shared 40% floor. Any admitted family
      `content_extent` remains orthogonal session-owned reflow state and must not become a second
      scale/normalization/cadence authority. Visualizer keeps independent scale vs viewport extent.
- [ ] No silent performance fallback changes renderer, presenter, source owner, cadence owner, analysis owner, or
      degraded observation semantics.

## 3. What performance work should target

### P1 — rare latency tails first

The current primary performance debt is **rare stall severity**, not sustained GPU saturation or a generally stale
Visualizer.

Target, in order:

- [ ] attribute repeatable >100 ms active stalls to GC, GUI/event loop, provider work, synchronization, transition/image
      work, or render/presentation ownership;
- [ ] reduce p95/p99/max and severe-gap counts without worsening median freshness/reactivity;
- [x] distinguish recreation/teardown intervals from ordinary steady-state stalls (lifecycle windows, section 5);
- [ ] fix instrumentation that carries stale timestamps across runtime recreation before tuning from those numbers;
- [ ] prefer removing a named allocation/lifetime/work source over changing GC thresholds or hiding pauses.

### P1A — prefetch and widget completion admission

- A request for N pending-image previews must inspect at most N queued candidates; never materialize an entire
  source-sized deque for a tiny lookahead.
- Ban Image's eligible-only source index is authoritative in ordinary Next/Peek/Preview. Preview simulation must never
  clone the rejected full catalogue, hash every candidate or consult the filesystem. Reindexing is allowed only when the
  source catalogue or ban status changes.
- Visualizer stalls during News/Feeds activity must be correlated by timestamps and callback duration, not blamed on the
  visualizer or on stable diagnostic instrumentation. Slow GUI deliveries may be logged through the existing perf gate;
  never introduce a new poll/thread/timer or use telemetry alone as proof of causality.
- The GUI publication boundary and all widget-specific delivery callbacks remain distinct suspects for intermittent
  stalls. Protect Qt Quick scheduling and Bubble temporal semantics.

### P2 — allocation/lifetime mechanisms with exact owners

The R-71 work proved the preferred shape:

```text
measured repeated allocation/task machinery
-> exact owner identified
-> remove/reuse that machinery
-> preserve freshness/correctness
-> remeasure tails + resource stability
```

Further GC work is admitted only when a similarly clear mechanism exists.

`RuntimeGCPolicy` freezes each display generation's tracked heap at that generation's coordinated reveal (the engine's
warm-up end, `ScreensaverEngine._freeze_revealed_generation`, RUNNING only) and `teardown_display_runtime` thaws it
before its destruction barrier on every path; a thaw schedules no collection, so the barrier judges every retiring
generation by reference counting alone (R-53/R-154). (Until 7 Nov the freeze was a one-shot 45 s timer and the first
Settings visit thawed the RUN for good, so every later gen2 rescanned the whole long-lived heap.) The policy's one
explicit collection is `collect_retired_generations()`: once per replacement, in
`_construct_and_start_replacement_runtime`, after the retiring generation's barrier (and the Settings dialog's) has
completed and before the replacement exists (R-175). The RUN thresholds practically never run a deep collection, so
without it every retired generation's cycles stayed for the session (~11 MB of the ~20 MB a Settings round trip grew);
it costs ~60-90 ms inside the lifecycle window, never at frame time, never during a teardown and never before the
barrier has judged. A forced gen2 over a frozen Visualizer replay heap costs 0.01-0.09 ms against 37-44 ms unfrozen. The
freeze lands on a visible frame (the reveal's end, the Visualizer already presenting), so its boundary is O(1):
`gc.freeze()` and the threshold restore, reported as `freeze_boundary_ms`. Nothing there walks the heap. The frozen
count (`gc.get_freeze_count()`, a list walk: ~33 ms over an ~816k-object heap) is observed at the thaw, behind the
closed gates or inside a teardown, and logged there; with `--frame-trace` the heap census runs there too, after the
unfreeze (R-289: until 12 Dec both ran at the reveal, a ~350 ms stall of the just-revealed Visualizer at the end of
every Settings exit and start-up reveal). With `--frame-trace` every collection is a `GC_BEGIN`/`GC_END` pair
(`tools/frame_trace_report.py` prints pauses per hour per generation, steady vs lifecycle). No gc callback or census
exists without the trace. The original thresholds and frozen set are restored on policy stop. Resource retirement must
still break its own references.

- [ ] Do not tune GC thresholds merely to reduce collection counts.
- [ ] Do not trade immutable/stable input snapshots for shared mutable state without a correctness proof.
- [ ] Do not reduce publication cadence or transient fidelity to reduce tracked allocations.
- [ ] Do not defer cleanup indefinitely just to move a pause outside the measured window.

### P3 — resource plateau / recreation stability

Resource optimization targets **growth and bad lifetime**, not arbitrary small numbers.

Track across settings/CUSTOM/runtime recreation and long soak:

- [ ] RSS and USS plateau rather than generation-over-generation growth;
- [ ] dedicated/shared VRAM returns toward the expected teardown floor and rebuilds to a stable runtime range;
- [ ] thread/handle counts remain bounded and return toward their ordinary range after temporary work;
- [ ] provider/image workers have explicit owners and retire when required;
- [ ] caches remain bounded by intentional caps; do not destroy useful hot caches merely to make Task Manager numbers
      smaller.

### P4 — CPU/GPU/task efficiency after freshness is safe

- [ ] remove no-op property churn, duplicate provider/model work, redundant scene invalidation, unnecessary task/future
      construction, and needless resource regeneration;
- [ ] attribute CPU work to GUI, Python/GIL, logical runtime, provider, Quick render thread or OS presentation before
      changing architecture;
- [ ] attribute GPU cost to actual active presentation/effects rather than blaming the currently visible Visualizer by
      association;
- [ ] lower stable CPU/GPU only when the same visible output and reaction/freshness contract is preserved.

### P5 — zero-work, isolation and ownership hygiene

The no-op path must be genuinely quiet. Short-circuit identical state before stable cache rebuild, provider refresh,
Settings write, geometry replay, fade restart, worker submission, signal fan-out, Quick property churn or GPU resource
regeneration. Attribute work to its real domain (GUI thread, Quick render thread, Python/GIL, logical runtime, provider,
or OS presentation) before changing architecture.

#### Effect dormancy and count invariance

Registered but inactive effects must contribute no recurring runtime cost to the effect currently in use. This applies
to Visualizer modes, transitions, and any future selectable render/effect family. Registration, activation eligibility
and persisted configuration are metadata; they are not runtime admission.

At runtime, only effects explicitly admitted for the current presentation may own effect-specific logical evolution,
simulation, compute dispatch, renderer work, GPU resources, history buffers, environment preparation, workers, callbacks
or timing sources. A bounded, explicitly reserved next-transition warm-up is also admitted because it is the known next
run, not speculative work across the registry. Every other inactive effect may retain only cheap registry/configuration
state and explicitly sanctioned shared infrastructure.

Adding another registered effect must not add another per-tick, per-frame, per-transition-frame or per-image
dispatch/check to unrelated active effects. Do not grow common hot paths into one unconditional `dispatch_*()`,
`update_*()` or equivalent call per registered implementation, even when those calls immediately return. Resolve the
admitted implementation at the relevant activation/run boundary and invoke only that owner.

For transitions, the current run owns only its selected implementation and the shared Scene3D/resources it actually
requires; the one explicitly reserved next run may perform its bounded gradual warm-up. Unselected transitions do not
prepare shaders, advance simulations, allocate targets/buffers, maintain histories or perform source/destination
processing merely because they are registered. Replacing the reserved next run retires any preparation no longer owned
by the replacement.

For Visualizers, exactly the active mode may own mode-specific logical and render work. A replacement mode may prepare
behind its admitted hidden reveal, but unrelated inactive modes are not advanced, queried, rendered or allowed to retain
consumer-specific runtime/GPU resources after retirement.

The scaling invariant is:

**N registered effects + one admitted active effect remains approximately the runtime cost of that admitted effect, not
N dormant effects.** The only intentional exception is the bounded work/resources of one explicitly reserved
next-transition warm-up while that reservation exists.

Tests must guard against mode/effect-count scaling in common hot paths and prove that inactive implementations do not
acquire or retain effect-specific runtime resources.

**Additions must not tax what does not use them.** Extending a shared primitive (material lobe, attachment, pass) is
opt-in: a separate function, shader variant or demand-created resource only its consumer pays for. Before and after any
shared-primitive or render-host change, measure what does not use it, on the parent commit and on yours, in one sitting:

- transitions: `tools/overhead_baseline.py`, scoped with `--match <text>` (never a full run by default), then
  `--compare` the two. Judge by the figure relative to its Crossfade control;
- a Visualizer mode: `tools/visualizer_replay/native_stream_cost.py` on one delivered take, GPU time per pass;
- either, without a clock: the core's own count of a frame's work (`Host.work_counts()`: passes, draws, dispatches,
  copies, barriers, bytes uploaded, for the window and each surface). The live check reports it a frame, and
  `tools/preflip_pack.py --compare` says "the same work" or what differs. Equal counts prove that nothing was added to
  what does not use it; they say nothing about what a draw costs.

A rise on an unrelated transition or mode is real added work until shown otherwise; attribute it with the focused
owner/harness before changing behavior. Procedure, output and limits: `Docs/Reference/Benchmarks.md`.

The speculative image process remains an approved isolation boundary, not a second presentation owner: foreground image
work cannot queue behind it; parent-owned generation/byte/backlog bounds admit at most one speculative request at a
time; late generations are tombstoned; failure skips speculative warm-up rather than falling back into the main-process
compute pool; and `ProcessSupervisor` remains the single response-queue reader while routing heartbeats, correlations
and stale completions. Worker retirement cancels callbacks and releases transport/cache candidates without touching
Qt/Quick/GPU state.

Startup/recreation may prepare deterministic current-generation work while hidden, but reveal is readiness-owned rather
than fixed-sleep-owned. Drawing and the work derived from it belong to the native core from the start ([native core
first](../Guardrails.md#non-negotiable-boundaries)); other native code still needs a measured local bottleneck. Both
stay inside the one Quick-window-per-display topology.

## 4. 2026-09-01 reference envelopes — evidence, not hard SLAs

These numbers are reference points from the accepted Quick architecture. Different hardware/load/topology can
legitimately differ. Use them to recognize **shape changes**, not to fail a machine for missing an exact number.

### Heavy-load acceptance reference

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

### Modest-load quality reference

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

### 2026-09-01 paired Bubble hitch / Gen2 evidence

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

## 5. Telemetry interpretation guardrails

Do not optimize a number until its semantics are understood.

**Startup and teardown are not stall points.** A runtime starting up or tearing down (cold start, Settings, exit,
monitor or layout replacement) spikes by design: windows, scene graphs, programs and images are built or dropped at
once. Never count, rank or chase those frames as stalls or spikes. The one lifecycle question is poisoning: are frames
*after* the generation's coordinated reveal late? `core/diagnostics/lifecycle_window.py` marks each window (opened at
cold start, Settings pause and every `teardown_display_runtime`; closed by the coordinated reveal). Inside it the
Visualizer's dt-spike, slow-tick and latency warnings and the event-loop stall recorder stay silent, and `--frame-trace`
records `lifecycle_begin`/`lifecycle_end`, from which `tools/frame_trace_report.py` prints steady-state swap spacing
without the windows and a `post_lifecycle_2s` poisoning line.
- [ ] **Demand-light `dt_max`:** a display with nothing to redraw may intentionally go a long time between swaps. A
      multi-second `dt_max` on that surface is not automatically a multi-second active rendering stall. Pair it with
      demand/activity, active-display timing and visible behavior.
- [ ] **High-refresh pacer skip:** overdue target deadlines can be collapsed into freshest-state presentation.
      `skip_pct` is not automatically “that percentage of visible frames dropped.” Pair it with physical cadence,
      Visualizer logical revision rate and snapshot age.
- [ ] **Quick presentation authority:** do not treat raw ``frameSwapped`` rate or generic VSync doctrine as a sufficient
      performance oracle. The installed mixed-refresh A/B rejected forcing Quick ``swapInterval=1`` and restored the
      known-good release-era interval-0 policy. Any future surface/pacer change must be compared against 5.0.0/5.0.1 on
      real single- and multi-display hardware and judged by operator-visible pacing, freshness, interaction latency and
      transition smoothness together—not one counter in isolation.
- [ ] **A multi-second stall that ends at the same instant in two unrelated owners is a held lock, not the GIL.** A
      GUI-thread callback and the usage sampler's first sample that block and release together are waiting on one shared
      lock and are only its victims. Tell it from a GIL-holding C call by the pure-Python Visualizer logical thread: its
      tick metrics keep full rate through a lock wait (it never touches the lock) and stop dead for a GIL hold. The 6
      Nov 10:30 slow startup was `ProcessSupervisor` holding its one state lock across `stop()` (graceful join,
      terminate, kill: ~7 s) and `start()` (10 s ready wait) of a speculative child that never signalled ready;
      `is_running(IMAGE)` in the first image change (nested in a Feeds delivery's transition resume) and the sampler's
      `get_image_worker_usage_snapshot()` both queued behind it. A state lock is held for dictionary work only: anything
      that waits on a child process runs under the per-role lifecycle lock, and a role mid-transition reports "not
      available" instead of blocking its callers (`tests/test_process_supervisor_availability.py`).
- [ ] **GPU cost across graphics APIs:** compare Vulkan with OpenGL only by `nvidia-smi`'s utilisation at its clock, or
      by each API against itself. Windows' GPU engine counters (Task Manager, `gpu_busy_pct`, `--process-samples`) read
      OpenGL at about half of its real GPU time on the RTX 4090 machine.
- [ ] **The Windows counter doubles a display-wide Vulkan window that is really on a display (21 Dec):** Kelp Cathedral
      Soft Focus at 4K read `gpu_busy_pct` 70-75 visible and 23-24 hidden, while the driver read 38 and 37 % (197 W at
      2745 MHz, 175 W at 2528) and `gpu_frame` 3.83 and 3.84 ms. As a card both agree (39 and 37 %). Judge load by
      `gpu_nvidia_pct` at `gpu_clock_mhz` with `gpu_power_w`, and by `gpu_frame`; never turn `gpu_busy_pct` into
      milliseconds. Cause (elevated queue trace, `gpu_present_trace.py`): a visible window's frame is two queue packets,
      the frame and the copy to the screen submitted behind it; the copy waits for the frame and ends 0.006 ms after it,
      but Windows adds both packets' whole lifetimes (sum 73 %, overlap removed 37 %; a hidden window has one packet, 37
      %). The R-63 overscan plays no part: the same present mode, `Composed: Copy with GPU
      GDI`, and the same GPU time without it (`--no-overscan`).
- [ ] **A GPU percentage needs its clock:** the driver lowers the clock on a quiet machine, so the same frame reads 80 %
      there and far less once other load raises it. Compare milliseconds a frame at a named clock, never bare
      percentages.
- [ ] **GPU timestamps are elapsed time, not busy time:** waits inside the queue count, and under another process's GPU
      load they read about twice too high. They are absolute only on a quiet GPU; otherwise use them to rank parts of
      one run.
- [ ] **A hidden run leaves out what Windows spends composing a visible window,** so it makes no claim about a visible
      one. The measurements behind these four rules: `Docs/Historical_Work/Native_Core_Vulkan_Audit.md`.
- [ ] **Recreation latency:** stale pre-recreation timestamps can create absurd multi-second latency warnings
      immediately after a runtime rebuild. Fix/reset telemetry epochs before using those warnings as performance
      evidence.
- [ ] **GC count:** frequent cheap collections can feel better than rare 150 ms collections. Track generation, duration,
      yield and correlation with visible/event-loop stalls.
- [ ] **Process CPU:** Windows process CPU may exceed 100% because 100% is approximately one logical processor, not the
      entire machine.
- [ ] **Private commit vs RSS/USS:** committed virtual/private address space is not equivalent to physical resident RAM.
- [ ] **Cache memory:** bounded decoded/scaled image caches intentionally exchange RAM for lower latency. Optimize
      leak/growth or bad eviction, not the existence of a useful bounded cache.
- [ ] **Named-window metric history:** a causal/steady window may not score a rolling metric whose retained samples
      cross the window boundary unless that history is explicitly sliced/reset. A post-boundary delay is not a
      substitute when the metric's retention horizon is longer than the delay. Keep ordinary rolling diagnostics if
      useful, but causal harnesses must consume window-local evidence and fail stale/unsliceable logs closed (R-80).

## 6. Performance-change admission checklist

Before editing production code for performance:

- [ ] **Reproduce before instrumenting:** if the target symptom is not currently reproduced by a trustworthy oracle or
      direct physical observation, do not add new counters/timers/samplers/profiler branches to chase it. First
      reproduce the actual symptom with the existing evidence plane. New instrumentation is admitted only after a
      failing condition exists and the missing fact is named.
- [ ] Name the exact observed problem: stall tail, allocation source, CPU owner, GPU owner, leak/growth, task churn,
      provider duplication, etc.
- [ ] Record the relevant load class: modest, representative heavy, transition-heavy, recreation-heavy, soak,
      installed/frozen, or another explicit cell.
- [ ] Identify which existing metric proves the problem and which metrics protect freshness/reactivity.
- [ ] State exactly what work/allocation/lifetime should disappear.
- [ ] State which owner remains after the change.
- [ ] Confirm the change does not violate any golden invariant in section 2.
- [ ] Prefer one bounded mechanism change so before/after evidence remains attributable.
- [ ] **Fix the cause, not the place it was seen.** When a fault or a waste is found in one scene, name what makes it
      happen and look for it in the other presets and modes before writing the fix. The lens fix of 19 Dec was held to
      Kelp's water surface, where the fault was first seen; every other bubble kept it until the operator found it again
      two days later. A marked picture (what falls back, in red) shows it where the eye does not.
- [ ] If the proposal is “lower cadence”, “add debounce”, “coalesce more”, “shrink response”, “change GC threshold”,
      “drop history”, “reduce cache” or “add fallback”, require a stronger mechanism-specific proof before proceeding.

## 7. Performance-change acceptance checklist

After the change:

- [ ] Visual behavior/reactivity physically remains correct at canonical and relevant extreme geometry.
- [ ] Visualizer logical revisions/source/snapshot age remain healthy.
- [ ] Bubble integration/freshness and R-69 remain intact when Bubble is affected.
- [ ] A saving that leaves out what is not seen was compared with the camera moving: Auto Rotate and the hand's orbit to
      their ends, the widest and narrowest views, the eye moved, the music moving the scene (operator, 21 Dec: "Cameras
      are NOT fixed").
- [ ] No queue/backlog/fallback/new cadence owner appeared.
- [ ] p95/p99/max or severe-gap behavior improved or remained healthy under the same load class.
- [ ] Resource counts plateau across recreation/soak where relevant.
- [ ] CPU/GPU/task improvements are reported with context rather than as isolated victory numbers.
- [ ] Modest-load quality remains good after any heavy-load optimization.
- [ ] Heavy-load degradation remains graceful after any modest-load optimization.
- [ ] New instrumentation does not add meaningful hot-path work.
- [ ] Any instructive failed optimization is recorded in Historical Bugs/guardrails when it could plausibly be repeated.

## 8. Reopen gate — performance is symptom-driven

The parent commit, measured in the same sitting, is the regression reference; no figure is an invitation to reopen
generic headroom work. Future optimization requires a reproduced, mechanism-specific symptom and the evidence/acceptance
gates above; normal Qt render-phase activity alone does not establish a product defect.

Reopen performance work only when normal use, a directly observed run, a soak, or a new feature exposes a **persistent,
growing or otherwise traceable defect**, or when evidence reveals clearly duplicated/useless work with a bounded owner.
Preserve that failing condition first. Do not schedule synthetic soak/probe campaigns merely to search for the next
percentile. If a real defect is reproduced, use existing diagnostics before adding instrumentation, then add only the
smallest missing measurement needed to localize it.

Stable cache/thread/handle numbers and small distributed driver costs remain non-targets unless the failing evidence
shows avoidable work or growth. **A mode's steady GPU cost is a target in its own right** (operator, 16 Dec, of Neon
Lake: "already surprisingly expensive at times"): a mode over its design note's ceiling, or one the operator calls
expensive, is worked on without a stall to show for it. Any reopened work still owes the full
freshness/reactivity/latency-tail acceptance contract above.


## Instrumentation/tool ownership

- Built-in PERF/usage/QML instrumentation is the primary runtime evidence plane when a real issue warrants diagnostics.
- The corrected ABC harness/driver and `--viz-switch-telemetry` are retained as explicit opt-in tools; boundary
  lifecycle telemetry allocates only when admitted.
- Deep frame/clip/Qt-phase/Bubble timing is retained behind explicit `--frame-trace`. It must remain zero-work in
  ordinary runtime and bounded on disk; do not delete useful sidecar markers merely because a specific investigation
  closes.
- Generic offline archaeology parsers are not performance authority merely because they can summarize the same numbers.
- Keep an external parser only for a narrow demonstrated cross-event question that the runtime does not already
  summarize; `image_change_perf_parser.py` is the current example.
- `perf_measure.py` is retained because it observes the process tree independently/out of process; its
  CPU/RSS/thread/handle results remain context, never Visualizer freshness proof.
- Production must never import/execute operator analysis tools (`R-72`).
- Tool output cannot authorize any change forbidden by the reactivity/freshness/latency-tail checklist above.

The operator-authorized Bubble equal-area response correction is documented in `Docs/Reference/Visualizer_Reference.md`
and protected by R-69 and the stored Bubble references (`Docs/Guides/Fast_Reactivity_Baselines.md`); since R-170 it
sizes the canonical card's radius unit, which every card shape uses (times the capacity zoom `world_scale`). It does not
authorize viewport-dependent performance caps, aspect speed/count modifiers, DSP attenuation, temporal smoothing changes
or compression of already projected Ghost/history.

### Refresh families versus whole-display image transition admission (R161–R163)

`core/threading/refresh_transition_gate.py` is a **generation-scoped admission
arbiter**, not a global scheduler, new timer, worker pool or presentation owner.
FEEDS, Gmail's live fetch, Reddit's provider fetch and Games You Follow's source jobs (its cache read and every
refresh, `widgets/steam_followed_runtime.py`; certified 22 Nov 2026 by `tests/test_steam_followed_shared_runtime.py`'s
gate tests: a 45-50 ms render gap inside native Exploding Tiles was its pure-Python refresh sharing the GIL with the
run) participate in R163.
Each keeps its own dormancy, source cadence, cache freshness, retries, manual
cooldowns, source generations and cancellation. This gate holds one refresh
claim across participating sources **through GUI publication**; completed
background work alone does not release it. A waiting transition reserves the
next batch before new refresh admission; after *all* displays complete, wake
one deferred source in arrival order, not all at once. On a stale/dormant wake,
advance to the next source event-driven; repeated intents for one source
coalesce latest-wins. A delayed manual Reddit request must not be overwritten
by an automatic due event. Stop, retirement, submission failures and cancellation
must release active claims or remove deferred intents without reviving dormant
sources. Never silence slow-callback diagnostics to hide contention.

Scope is deliberate: startup cache bootstrap outside FEEDS and Games You Follow, the other Steam services (Friend
Pulse, achievements, abandonment), Weather and other services are **not** certified participants. Before adding any,
prove worker completion, GUI delivery, cancellation and generation retirement,
including the case where a worker completion cannot reach the GUI dispatcher.
Do not fence unrelated cache persistence, audio DSP, QML painting or passive
sampling. Do not add polling, speculative work or a second cache/cadence owner.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Admission priority


Admission follows the priority order in section 1 ("Definition of good performance"), which is the one list.

Never improve counters by silently reducing authored work/fidelity.


### Qt Quick pacing and hot paths


Do not infer a Qt Quick surface/pacing policy from documentation or pre-Quick history alone. SRPSS owns multiple
top-level Quick windows and may run mixed refresh rates; a 2026-09-14 installed two-display A/B **rejected forcing
``swapInterval=1``** because pacing, FPS/headroom and interaction smoothness became materially worse. The production
Quick bootstrap therefore retains the known-good release-era ``swapInterval=0`` policy until a better architecture is
proven on installed multi-display hardware. Never reintroduce VSync=1 as a generic "Quick-native" cleanup without that
evidence.

Likewise, do not tune a GUI ``QTimer`` as a bandage. Qt Quick frame-pacing work must distinguish **logical work
cadence**, **scene invalidation/update demand**, and **physical presentation**, and must be A/B tested against the
known-good 5.0.0/5.0.1 Quick baseline. Never reduce Visualizer logical freshness/reactivity to make a display-pacing
graph look cleaner. Any future removal/replacement of ``QuickFramePacer`` is a separate architecture change and requires
installed evidence proving equivalent transition/widget-animation liveness and improved frame spacing across single- and
mixed-refresh multi-display cases before it can be accepted.

Qt Quick hot paths are scarce budget: never add dormant per-frame Python/logging/telemetry on
``frameSwapped``/sync/render edges, hidden ``Repeater`` delegate forests, or always-live effect/layer work without
measured need. Keep deep render-loop timing behind an explicit diagnostic sidecar with zero normal-runtime cost. Judge
smoothness by frame-spacing tails **and fresh-state age**, not average FPS alone; CUSTOM Edit FPS is a different demand
regime, not a steady-runtime target. `ThreadManager` ``TaskPriority`` is currently metadata on a FIFO
``ThreadPoolExecutor``; never treat ``LOW`` as Qt/Windows scheduling priority. Best-effort CPU speculation must not use
a heavyweight helper process or normal-priority shared COMPUTE lane by assumption: use the ThreadManager background lane
only when semantics tolerate delay, keep it one-thread/bounded/QImage-only, and fail closed on Windows if native
demotion is unavailable.

**Cutting a logical tick without changing a bit (Extruded Bubble (`extruded_bubble`), 6 Nov 2026).** Every Python call
on the logical thread holds the GIL against the render thread, so a mode's tick is cut at its owner, but an accepted
mode's published frames must stay byte-identical: prove it with a full-replay digest of every published frame against
main (several recordings and presets), and keep the straightforward forms in tests as the oracle
(`tests/test_extruded_bubble_logical_tick_exactness.py`). Lessons that will recur:
- `sum()` of floats is compensated (Neumaier) since Python 3.12: writing it out as `a + b + c` changes last bits.
  Keep `sum()` (over a list rather than a generator) when rewriting; left-to-right products and sums otherwise
  rewrite exactly, and per-element constants (a bubble's phase terms, a tick's shared products) hoist exactly.
- NumPy is not automatically cheaper at the sizes a tick handles (~150 bodies, a few thousand pairs): replacing
  EB's dictionary-probe contact grid with a NumPy sweep was slower in situ, because each small-array call costs
  microseconds under load. Measure the replacement inside the real tick, not in a hot `timeit` loop.
- Cache what is constant per settings by **strict** equality (type, value, sign of zero;
  `render_state.strictly_equal_render_value`), never by identity of a mutable value, and record what the resolver
  actually read (`ExtrudedBubbleFrameRuntime.controls_for`) rather than a hand-kept key list that drifts.
- A skip is exact only when the skipped branch provably has no effect: EB's contact loop skips pairs beyond the
  1.03 re-contact reach before any other work because every response needs an overlap first.

**Extruded Bubble tick cut, measured (6 Nov 2026, moved from the plan).** Cuts: contact discovery and far-pair skip,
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

**Waveform Ribbon (`waveform_ribbon`) tick cuts (7 Nov 2026, moved from the plan; both byte-identical, merged).**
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

**Optional worker start (6 Nov 2026, moved from the plan).** The engine init thread no longer waits up to 10 s for the
OPTIONAL image_prefetch child's ready signal: `_start_optional_worker` queues that start on a ThreadManager IO worker
(the required IMAGE worker keeps its inline ready wait; supervisor `shutdown()` aborts the wait and the engine stops the
supervisor before the ThreadManager; `tests/test_optional_worker_startup.py`).

**GL state reads are not free on the render thread.** Every `glGet*`, `glIsEnabled*` and `glGetUniformLocation` is a
round trip to the driver thread: ~20-25 us quiet, up to milliseconds when the CPU is saturated (a game, parallel work),
and the GPU idles until the frame's next commands arrive. Waveform Ribbon (`waveform_ribbon`) made ~170 per frame
(uniforms by name, per-pass save/restore fences); at the operator's TV card that alone held its render thread at 11-50
ms a frame (5 Nov 2026). Look uniform locations up once per program, and let a mode that owns its frame's state use the
shared primitives' `restore=False` contracts (`Docs/Reference/Scene3D_Resources.md`, "Owned frames") instead of reading
state back per pass. Every state read that remains goes through `tools/gl_reference/gl_query.py` (the raw entry point
into a ctypes buffer, 3.6 us against 14 us for PyOpenGL's checked getter): no module keeps a private reader. (The Python
Visualizer host's fences and the `node_path` overhead case that measured them went with the Python Visualizer draw.)

**No readback in the product.** Nothing the product draws or computes on the GPU is read back to the CPU, and no
frame waits on a fence for it (the native core's rule, `Docs/Future_Work/Native_Core_P3_Decisions.md` D5's "What a
mode's native renderer may not do" and D16 point 8); readbacks belong to harnesses and tools. **The one named
exception** (lead, 15 Nov 2026, D16 choice G; worded to match D16 after checkpoint audit 5 L5): Extruded Bubble's
drift pair self-check (D4 "Consequences"), bounded on every side:
- *Once per solver*, at its warm-up edge, never again for that solver (`DriftSolver.check`: done once per solver
  lifetime). Only a new solver runs it again (a device loss or a display move may make one).
- *The warm-up edge* is the solver's first warm-up unit: one of the reveal's hidden frames, or else the first frame
  that has drift work. When that frame is visible (a mode switch mid-show), it is held to the warm-up rule (one unit
  on an already-rendered frame, within the ~14 ms an image change leaves) and counts as steady state like any frame.
- *The bytes*: the check's results only (one vec4 per case, about a kilobyte), read once through `readBackBuffer` with
  the completion taken at a later frame; never waited on by a frame.
- *What the result may do*: be logged and kept as the solver's report. Nothing else: it changes no drawing, no
  setting and no later frame's work.
On OpenGL QRhi reads it synchronously when its batch runs; that stall is lifecycle only on a hidden reveal frame, and a
visible warm-up frame carries it under the warm-up rule above. Any other readback needs its own line here and in D16.

Work prepared off the render thread for a renderer (for example `run_geometry` keys) must key on the renderer's own
inputs: transition renderers draw at the background item's logical size, which is not `display_bounds`: it is the
monitor's device-exact rectangle inside the R-63 window (1706.67 logical px where Qt's rounded screen geometry says
1707), or the whole overscanned window before the native rectangle is known. Prove a hit, not just a build — a key that
never matches fails silently into a render-thread rebuild (R-95).

The R-63 overscanned window is protected (operator, 15 Nov 2026): it is the only measure that has stopped flicker and
artefacts while windows initialise. An edge or placement defect is fixed by placing content on the monitor's
device-exact rectangle inside that window, never by removing, shrinking or reshaping the overscan.


### Resource ownership and thread-churn containment

**Memory owners release at the consumer boundary.**
- A cache entry whose pixels a presentation now owns must leave the cache.
- A retained or parked render object keeps only what its next use needs: warm GL programs, not the finished run's
  frames.
- Measure retention with phase-locked samples and with `gc.freeze()` disabled; frozen objects hide their references from
  `gc.get_referrers` (R-99).
- The only sanctioned environment writes are third-party load-time settings that have no other interface: the Qt
  render-loop bootstrap and `core/native_threads.py`.
- **No thread churn in a GL process.** The NVIDIA OpenGL driver keeps ~70 KB of per-thread state for every thread the
  process ever creates and does not return it (R-97). Periodic or per-image work runs on a persistent thread or an
  existing lane: never a `threading.Timer` per tick, a thread per request, or a pool that retires idle threads and
  recreates them (Qt's image pool is kept by `core/native_threads.retain_qt_gui_pool_threads`). Measure churn from
  outside by counting new thread IDs per minute.
