# One change of the native core, one ABI step

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Paths start at the root, C++ files at
`native/core/src/`. Line numbers are of 24 December 2026 (`d820f0a09`).

## Summary

Order 2 of the [native core's audit](../Audits/Code_Audit_Native_Core_2026-12-24.md): everything small that waits for a
build of the core, in one build. The upscaler's feature is made once a resize has stopped, not at each of its steps,
and one that was refused is not asked for again; reports nobody reads are no longer written in every frame; Linux and
Windows admit a device through one type; the limits Python repeats are named by the core; the upscaler probe's answer
has a small entry. The resize is measured before anything is written, because the measurement decides how much of step 1
is built. No picture changes, except an upscaled one while its card is being resized.

## Index

- [Order and rules](#order-and-rules)
- [Step 0. Measure the resize first](#step-0-measure-the-resize-first)
- [Step 1. A feature once the size has settled, and never twice for a refusal (findings
  1…](#step-1-a-feature-once-the-size-has-settled-and-never-twice-for-a-refusal-findings-1-and-9)
- [Step 2. Facts are plain fields, and `state()` makes the JSON (finding
  8)](#step-2-facts-are-plain-fields-and-state-makes-the-json-finding-8)
- [Step 3. One admission on both systems (finding 16)](#step-3-one-admission-on-both-systems-finding-16)
- [Step 4. The core names the limits Python repeats](#step-4-the-core-names-the-limits-python-repeats)
- [Step 5. The upscaler probe's own answer (finding 17)](#step-5-the-upscaler-probes-own-answer-finding-17)
- [Step 6. The small ones (finding 18)](#step-6-the-small-ones-finding-18)
- [What every step owes](#what-every-step-owes)

## Order and rules

1. Step 0's measurement, on the core that is in main. It needs no build.
2. Steps 1 to 6 on one branch, a commit each. The ABI goes from 88 to 89 once, in the last of them: `abi.h` (one
   entry that names all of it), `EXPECTED_ABI` in `rendering/native/loader.py`.
3. The lead pushes the branch and runs the workflow, Windows and Linux ([handbook](../Guides/Orchestrator_Handbook.md),
   section 8). The builder never starts a build. The proofs then run on the module that came back.
4. The comments that still name `native/spike_p1` (`host_adapter.cpp:767` and `:1518`, `job_service.h:3`,
   `module.cpp:4302`, `vulkan_context.h:3`) and `native/core/CMakeLists.txt:10`, `build.cmd:4` go along: the folder is
   gone, and changing them alone would have made every core stale.

Out of bounds: the pacer, vsync and the refresh, how a mode reacts, an approved look, and any upscaler quality but
DLSS Quality.

## Step 0. Measure the resize first

- [ ] A script `tools/visualizer_replay/upscale_resize_cost.py` (listed in `Docs/Reference/Harness_Index.md`). One
  child a method (Native, DLSS, FSR), hidden host, Vulkan, Extruded Bubble as
  `tests/test_eb_whole_scene_upscale.py::test_each_upscaler_draws_the_whole_scene_at_a_size_off_the_bucket` draws it,
  card 2560 x 1440. First until DLSS is ready (`upscale_state()`'s device says `ready`; never `upscale_wait_ready`),
  then:
  - 60 frames at one size (the ground);
  - a drag: 40 frames, each 1 % wider than the one before;
  - a wheel: 8 notches of 2.5 %, one every 8 frames;
  - 60 frames at the last size.

  For each frame the wall time of `host.frames(1)` (nothing read back) and the difference of `upscale_state()`'s
  `evaluated` and `lifted`. Median, 95th percentile and longest of each part, as JSON under
  `.artifacts/evidence/performance/upscalers/<date>_resize/`.
- [ ] The same with `stage_control("upscale_lift_only", True)` for DLSS: what step 1 can reach at best, before it is
  written.

**What it decides:**

| Seen | Then |
| --- | --- |
| DLSS's drag frames cost what Native's do, within 2 ms at the 95th percentile | Step 1 shrinks to the refusal (1c); finding 1 was wrong, say so in the audit |
| Lift only is about Native, DLSS is far above it | Step 1 as written |
| Lift only is itself well above Native | The cost is the exact-size targets made again at each step (ABI 85): also 1d |

## Step 1. A feature once the size has settled, and never twice for a refusal (findings 1 and 9)

**State**, all in `SceneUpscale` (`scene_upscale.h`), render thread only:

- `struct Ask { UpscaleMethod method; int quality; QSize render; QSize card; }` with `==`.
- `Ask m_ask` and `QElapsedTimer m_askedSince`: what the last record wanted, and since when it wants the same.
- `bool m_madeOnce`: this content has made a feature or a context. The first one is made at once, as today.
- `std::optional<Ask> m_refused` and `QString m_refusal`: the one that could not be made.

**1a. The rule is a function without a GPU**, beside `gpuSlotUse`'s precedent:
`UpscaleStep upscaleStep(bool made, bool madeOnce, bool refused, qint64 sameForNs, bool waitReady)` answers `Method`,
`LiftAndAsk` or `Lift`:

- refused for this ask: `Lift`;
- made for this ask (`m_feature` or `m_fsr` with `m_render`, `m_card`, `m_quality` the same): `Method`. A drag that
  comes back to its first size needs no new feature;
- nothing made yet, or `waitReady` (the takes' harness control, which promises frames of the method from the first):
  `Method`;
- the ask is younger than `kUpscaleSettleNs` = 250 ms: `LiftAndAsk`, otherwise `Method`.

A clock and not a count of records, because the wheel's notches come 50 to 200 ms apart: a count of a few records would
make a feature between two of them.

**1b. Where it is asked.** `decide()` (`scene_upscale.cpp:281`) gains `quality`, `render` and `card`, which its caller
has just set (`mode_content.cpp:7024` to `:7038`), and answers from 1a after today's own checks. It has to be there and
not in `recordDlss`: `pack()` leaves out the jitter of a lifted frame by its answer. On `LiftAndAsk` the caller also
calls `m_source->askWarmRecord()` (`:5615`, the coalesced `item->update()`), or a paused card would stay lifted until
the music goes on. `recordDlss:190` and `recordFsr:398` keep their own test of the sizes: they make what `decide`
allowed. The old feature stays until then (its memory is held today as well).

**1c. A refusal.** Where `dlssCreateFeature` (`:203`) or `fsrCreateContext` (`:409`) gives nothing, `m_refused = m_ask`,
`m_refusal = *error`, and `noteUpscaleRefusal(device, ask, why)`. `upscaleStateJson()` (`upscalers.cpp:1530`) gains
`"made"` (a count) and `"refused"` (the last 8: method, render, card, why). A refusal is forgotten when the ask changes
and in `release()` (another program, another method, another device), at no time by itself.
`rendering/quick/bootstrap.py::_report_upscaler_state` logs each refusal once, as a warning that names the sizes, the
reason and what is shown ("enlarged plainly at this size"). It does not take the method out of the run's abilities: a
smaller card may still have it.

**1d. Only if step 0 says so.** While `decide()` lifts for a size that still changes, the scaled targets are allocated
at their 64-pixel bucket and only the settled record makes them exact. `ModeProgram::passTargetSizes` and
`SceneTargets::sync` take the allocation from the declaration (`"allocation": "exact"`); it would become the frame's.
The lift reads its content at the allocation's bottom left already (`lift()`), so nothing else follows.

**Proof:**

- A new test in `tests/test_native_upscale_step.py` (all of it runs without a GPU), through a new module entry
  `upscale_steps(asks_json)` that runs 1a over a list of (ms, render, card, refused): a drag of 40 steps 16 ms apart
  makes nothing and one after it; 8 notches 120 ms apart likewise one; the first is made at once; back at the first size
  none is made; a refused one is asked for once until the size changes. Control: `kUpscaleSettleNs` as 0 in the
  simulated rule gives 40.
- `tests/test_eb_whole_scene_upscale.py`, on the card: three sizes in a row within 250 ms, then the last one held. The
  frame shows the scene throughout (the brightness test that is there), `made` rises by one, the last frame is
  evaluated. With `stage_control("upscale_refuse_feature", True)` (new, harness only): 30 records, one ask, one refusal
  in the state, the picture lifted and not black. Control: the core before the change, `made` rises by three.
- Step 0's script again, both runs side by side.

Not part of it, and named so nobody looks for it: the one frame that makes the settled feature still takes 26 to 76 ms
on the render thread. `upscaler_benchmark` already makes features on the job service's queue; doing it there for the
card, lifted meanwhile, would take that frame away too. That is a change of its own; step 0's figures say what it is
worth.

## Step 2. Facts are plain fields, and `state()` makes the JSON (finding 8)

- [ ] `CompositeItem::updatePaintNode` (`composite.cpp:921`): a `struct SyncFacts { double dpr; QSizeF logical; QSize
  device; bool exact; QString error; ... }`, kept where the `QJsonObject` is now, under the same mutex. `state()` builds
  the object.
- [ ] The backdrop's node (`backdrop.cpp:903`): `struct NodeFacts { QSize window; bool registered; int drivers; QString
  error; }`, likewise.
- [ ] Spectrum (`spectrum.cpp:497` to `:509`, `:682` to `:686`, `:856`): `spectrumBlock` fills a `SpectrumFacts` struct.
  `SpectrumSource` keeps it under its own report mutex; `StreamSource::noteRecorded` loses nothing, Spectrum hands it an
  empty object and adds its own in `state()`. `packed.unfilled()` (a list a record) is kept from the program's parse,
  where it is known.
- The generic modes stay as they are: theirs is a shared copy made once a program (`mode_content.cpp:7066`).

**Proof:** the same keys and values from `state()` for the same frame, old core and new, for a composite, a backdrop and
Spectrum (`native/core/python/composite_check.py`, `backdrop_pyramid_check.py`, `spectrum_check.py` read them all).
**Measured by:** `frame_phase_stamps`, from `BeforeSynchronizing` to `AfterSynchronizing`, Spectrum on two displays.
The gain is small: if it is not to be seen, say so and keep the change for its simplicity.

## Step 3. One admission on both systems (finding 16)

- [ ] `LinuxVulkanAdmission` (`vulkan_context.h:46`) becomes `DeviceAdmission`, declared on both systems. On Windows its
  `kind` is a new `Default`, `valid` is true and nothing else is read.
- [ ] One signature each, no switch around it: `VulkanDevice::create(const DeviceAdmission &, QString *)`
  (`vulkan_context.h:165`), `takeKeptDevice(const DeviceAdmission &)` (`:243`), `replaceDevice`
  (`host_adapter.cpp:439`), and their callers (`host_adapter.cpp:250`, `:263`, `:854`, `pipeline_prime.cpp:456`,
  `vulkan_context.cpp:2029`, `:2037`). The bodies that ask the window's surface stay Linux's own.
- [ ] The four lists: both calls' results are checked on both systems (`vulkan_context.cpp:462`, `:474`, `:1096`,
  `:1108`). On Windows a failed instance list warns and goes on with none, as on Linux; a failed device list refuses the
  device with its reason, which is the way to OpenGL at the next start. `VK_INCOMPLETE` asks again, up to three times:
  an overlay's layer can add an extension between the two calls.

**Proof:** `tests/test_native_core_host.py`, `tests/test_native_module_build.py` and
`native/core/python/device_loss_check.py --hidden` on Windows; the Linux core builds, and the operator's WSL2 run
answers as before. A failing list has no control on a real driver: `vulkan_device_create_failures`' precedent, a harness
count that fails the next list.

## Step 4. The core names the limits Python repeats

- [ ] `runtime_info()` (`module.cpp:254`) gains `"limits"`: `MAX_BATCHES`, `MAX_STORAGE_BUFFERS`,
  `MAX_COMPUTE_BINDINGS`, `MAX_TARGET_COLOUR`, `MAX_TARGET_SAMPLES`, `MAX_ENVIRONMENT_SIDE`, `SCENE_BUCKET`, from
  `kMaxBatches` (`mesh_buffers.h:66`), `kMaxStorageBuffers` and `kMaxComputeBindings` (`compute_passes.h:61`, `:65`),
  `kMaxTargetColour` and `kSceneBucket` (`scene_targets.h:96`, `:97`) and `kMaxEnvironmentSide` (`post_stages.h:88`).
  The samples' limit is a bare 8 in the core's parse of a target: name it `kMaxTargetSamples` first.
- [ ] With them, as they cost nothing more: `MAX_TARGETS`, `MAX_PASSES` and `MAX_STORAGE_IMAGES`, which two tests read
  out of the C++ text today (`tests/test_native_eb_port_core.py:531`, `tests/test_native_waveform_primitives.py:60`).
  Those tests ask the module instead.

**Proof:** one test over the whole dictionary: each name exists in `rendering/native/mode.py` or `scene_targets.py` with
the same value. Control: one of them changed in Python.

## Step 5. The upscaler probe's own answer (finding 17)

- [ ] `host_upscalers(handle) -> JSON str`: `upscaleAvailabilityOf(device)` (`upscalers.cpp:1411`) for the host's
  device, nothing else. `Host.upscalers()` in `rendering/native/hosts.py`.
- [ ] `rendering/quick/bootstrap.py::_learn_upscalers` asks it instead of `host.state()`. The mesh shaders' answer stays
  in the state, which is read once.

**Proof:** `tests/test_run_drawable.py`'s two tests of a pending probe with a host whose `state()` may be asked once.
**Measured by:** the time of one `quick_backend_abilities()` while the probe is pending, before and after.

## Step 6. The small ones (finding 18)

- [ ] **A view kept under a number.** `SceneUpscale::View` gains `quint64 resource`, and `ensureView` (`:104`) compares
  `texture->globalResourceId()` as well, as `MeshShaderPass::ensureView` (`mesh_shader_pass.cpp:575`) already does. The
  audit named both; only this one is wrong.
- [ ] **A timer's slot read too early.** `GpuTimer::resolve` (`gpu_timer.cpp:536`) reads a slot on Vulkan only from
  `rhi->resourceLimit(QRhi::FramesInFlight)` edges after its own: QRhi's `beginFrame` has then waited for that frame's
  fence. Before, a slot taken again may still answer with the round before, whose availability is still set.
  `simulateGpuRing` counts a `stale` read, which the test asserts to be none at every lag. The reads never become later
  than they are now where the card keeps up: they came at the next edge and were not ready.
- [ ] **A storage buffer that could not be made** (`mode_content.cpp:8302`) is noted in the latch, but the latch is
  asked only in `ensure()` (`:7136`). `syncStorage` asks `m_latch.mayBuild(latchKey(rhi, target))` before
  `m_storage.sync` and fails with the kept reason. Proof: a program whose image is larger than the device allows;
  `failures` stays 1 over 30 records, and a new program tries again.
- [ ] **The phase stamps' connections** (`frame_driver.cpp:98` to `:120`, `:189`) are taken out of the list under
  `m_mutex` and disconnected outside it.
- [ ] **Three wrong comments:** `job_service.cpp:529` and `:998`, `job_service.h:393`. Qt 6.12's `finish()` waits for
  its own queue only. `m_primerEndMutex` guards nothing then and goes, if the primers' end is still in order without it:
  `native/core/python/pipeline_prime_check.py`.
- **Left out on purpose:** a kept `QVulkanDeviceFunctions` for the barriers of our own (`targets.cpp`). The lookup is a
  lock and a hash, some 10 to 30 times a frame, a few microseconds together; a pointer kept past its device is a crash.

## What every step owes

- [ ] `tests/test_native_core_build.py`, `test_native_module_build.py`, `test_native_core_host.py`,
  `test_native_core_timer.py`, `test_native_upscale_step.py`, `test_run_drawable.py` and the guard files, on the module
  the workflow gave back.
- [ ] The pictures are the same: one short store compare a mode on Vulkan at Native, Extruded Bubble and Spectrum first
  ([fast reactivity baselines](../Guides/Fast_Reactivity_Baselines.md)). No re-baseline: a difference is a defect.
- [ ] `Docs/Guides/Upscalers_DLSS_FSR.md` ("once per size change"), `native/core/README.md`, the audit's findings 1, 8,
  9, 16, 17 and 18 marked built, this file deleted when its boxes are done.
