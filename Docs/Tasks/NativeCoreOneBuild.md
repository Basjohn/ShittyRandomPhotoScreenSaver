# The native core's small changes

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Paths start at the root, C++ files at
`native/core/src/`. Line numbers are of 24 December 2026 (`d820f0a09`).

## Summary

Order 2 of the [native core's audit](../Audits/Code_Audit_Native_Core_2026-12-24.md): everything small in the core. The
resize came first, in a build of its own (ABI 89); steps 2 to 6 follow, then step 7. The upscaler's feature is made once
a resize has stopped, not at each of its steps, and one that was refused is not asked for again; reports nobody reads
are no longer written in every frame; Linux and Windows admit a device through one type; the limits Python repeats are
named by the core; the upscaler probe's answer has a small entry. The resize is measured before anything is written,
because the measurement decides how much of step 1 is built. No picture changes, except an upscaled one while its card
is being resized.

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
- [Step 7. Mesh pipelines are made ahead, and the core notes and remakes its
  pipelines](#step-7-mesh-pipelines-are-made-ahead-and-the-core-notes-and-remakes-its-pipelines)
- [What every step owes](#what-every-step-owes)

## Order and rules

1. Step 0's measurement, on the core that is in main. It needs no build.
2. Step 1 alone, with ABI 89 (`abi.h`, `EXPECTED_ABI` in `rendering/native/loader.py`): the operator wants the resize
   right before the next product build, so it is built and proved by itself. Steps 2 to 6 follow, a commit each, and
   step 7 after them. A step is built as soon as it stands; none waits for another to share a build, and an ABI step is
   taken where the interface changes ([what a change of the core
   owes](../Guides/Orchestrator_Handbook.md#core-changes)).
3. The lead pushes the branch and runs the workflow, Windows and Linux ([handbook](../Guides/Orchestrator_Handbook.md),
   section 8). The builder never starts a build. The proofs then run on the module that came back.
4. No file of the core names the spike's folder any more (with step 3).

Out of bounds: the pacer, vsync and the refresh, how a mode reacts, an approved look, and any upscaler quality but
DLSS Quality.

## Step 0. Measure the resize first

- [x] The script, `tools/visualizer_replay/upscale_resize_cost.py`. Extruded Bubble at its product settings on the
  hidden Vulkan host, card 2560 x 1440, one route a method: Native, DLSS, DLSS lifted (`upscale_lift_only`: what step 1
  can reach at best) and FSR. A round plays one script with each in turn, in another order each round: 40 frames at one
  size; a drag of 40 frames, each 1 % wider than the one before; a wheel of 8 notches of 2.5 %, one every 8 frames; 60
  frames at the last size. Per frame the wall time of the hidden frame (its GPU work included, nothing read back).
- [x] Measured on 24 December in four interleaved rounds, the card at 2475 to 2775 MHz, other work on the machine
  (`.artifacts/evidence/performance/upscalers/20261224_resize_130100/upscale_resize_cost.json`). Milliseconds, the
  lowest and highest round:

  | | Drag, median | Drag against Native | Drag, 95th percentile | Wheel, 95th percentile | At rest after, median |
  | --- | --- | --- | --- | --- | --- |
  | Native | 6.9 to 8.2 | 1 | 13.9 to 15.8 | 12.5 to 13.5 | 0.8 to 1.0 |
  | DLSS | 36.2 to 39.0 | 4.6 to 5.5 | 41.5 to 45.7 | 35.4 to 42.1 | 0.9 to 1.3 |
  | DLSS lifted | 6.3 to 6.5 | 0.8 to 0.9 | 10.5 to 11.6 | 7.2 to 9.5 | 0.9 to 1.4 |
  | FSR | 22.3 to 26.5 | 3.2 to 3.4 | 28.2 to 33.4 | 15.1 to 16.3 | 0.9 to 1.6 |

**What it decides:**

| Seen | Then |
| --- | --- |
| DLSS's drag frames cost what Native's do, within 2 ms at the 95th percentile | Step 1 shrinks to the refusal (1c); finding 1 was wrong, say so in the audit |
| Lift only is about Native, DLSS is far above it | Step 1 as written |
| Lift only is itself well above Native | The cost is the exact-size targets made again at each step (ABI 85): also 1d |

**Decided: the second row.** Every step of a resize pays the whole of a new feature, about 32 ms with DLSS and 17 with
FSR: nothing is reused. Lifted, a step of this drag costs no more than Native's, so step 1 is built as written and 1d
waits (a drag of smaller steps showed later that it is worth something, see there). Native's own steps cost 6 ms more
than its frames at rest, in every method alike; that is not the upscaler's and is not looked into here.

## Step 1. A feature once the size has settled, and never twice for a refusal (findings 1 and 9)

**Built and proved on 24 December
([R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md)), [~] until it is accepted.**

**1a. The rule** is a class without a GPU, `UpscaleRule` (`scene_upscale.h`). It says for each record whether the method
draws (`Method`), the scene is lifted and the method follows (`LiftForNow`), or it is lifted for good (`Lift`):

- a new size waits for `kUpscaleSettleNs`, 250 ms without another one. A clock and not a count of records, because a
  wheel's notches come 50 to 200 ms apart: a few records would make a feature between two of them;
- a content's first size waits for nothing, nor does another method at the size the card has, nor a take
  (`upscale_wait_ready`: its frames are the method's from the first);
- a drag that passes its first size on the way stays lifted, so no single sharp frame flashes in it. Where it stops
  there, the feature that is still held is used again;
- a refused size stays lifted until the method, its quality or a size changes (1c).

**1b. How the method takes over.** Measured before anything was written, one card at one size, the lifted frame against
the method's first: no jump in brightness (0.4 % at most), none in place, but the edges change at once. On Kelp
Cathedral 3 % of the pixels change by more than 8 of 255 levels, on Concrete Rain's wet street 0.4 % by more than 32,
and the method's first frame has stepped edges too: its history is one frame long. So it takes over in 12 records: a
small kernel (`native/core/shaders/upscale_fade.comp`) mixes the lifted scene with the method's picture, whose share
grows by a thirteenth each record, and the jitter grows with it. The same fade follows the method's own start.

**A card that rests** (paused) has no next frame to settle or to sharpen with. It asks for its next record itself,
through `askWarmRecord`, which a warming build uses too, until the method's history holds one whole round of the jitter,
18 records at Quality after the 12 of the fade. A playing stream asks for nothing: its cadence is its own.

`decide()` asks the rule, because `pack()` packs the jitter by its answer. The old feature is held until the new one is
made, as before.

**1c. A refusal.** Where the method gives no feature or context, the rule remembers it, and `upscale_state()` carries
the count and the last eight with method, sizes and reason (`"refusals"`, `"refused"`), beside the features made
(`"made"`). `bootstrap.report_upscalers` logs each size once as a warning. The method stays in the run's abilities:
another card may still have it.

**1d.** Not in this build, by step 0: the scaled targets keep their exact allocation. What that costs is in the open box
below.

**Proof, on the module of ABI 89:**

- [x] `tests/test_native_upscale_step.py`, without a GPU, through the module's `upscale_steps`: a drag and two speeds of
  the wheel make one feature each, after they stopped; back at the first size none; a refused size is asked for once;
  the share grows in small steps; a resting card asks for records until it is sharp, then no more. Tried already on a
  copy of the rule in Python, with six controls that each break one line and fail.
- [x] `tests/test_eb_whole_scene_upscale.py`, on the card, DLSS and FSR: a resize makes one feature and no frame is
  darker or brighter than the one before by 3 %; a resting card ends with the method's picture and then rests; a refused
  size (`stage_control("upscale_refuse_feature", True)`) is asked for once and shows its scene. Control: the core before
  the change, where all six fail (the refusal's two only for want of the count).
- [x] Step 0's script again (`20261224_resize_134539`, a drag of 1 % a step): a drag's median is 0.86 to 0.96 of
  Native's in the same round with DLSS (4.6 to 5.5 times before) and 0.77 to 0.95 with FSR (3.2 to 3.4).
- [x] The takeover's frames, before and after, measured and looked at (`20261224_takeover_abi89`): no jump, never dark,
      sharp at the end.
- [x] One short store compare of Extruded Bubble: asked on both layers, it refuses before it replays (the stale store
  in [the side defects](SideDefects.md)), so it proves nothing. In its place the same frames on both cores: 12 looks at
  Native and FSR are the same to the bit.
- [x] **The source checks the first module broke,** three, in `test_native_core_host.py`, `test_native_eb_port_core.py`
  and `test_native_warm_units.py`: mended in the source (R-315, its last section). On the second module the core's test
  files, the resize and the resting card pass (367 tests), and each method's takeover is as it was
  (`20261224_second_module`).

<a id="beside-step-1"></a>

**Beside it, not in this build.** 1d and the settled feature's frame have their own place in the core's order
(`Current_Plan.md`, 5); the comments go with the next change that touches the file:

- [ ] **1d, a drag of small steps.** At 6 x 3 pixels a step a frame costs 1.1 to 1.6 ms more than Native's with DLSS and
  FSR, 1.4 to 1.6 times (R-315). Likely the scaled targets, made again at each step because their allocation is exact,
  while Native's change every 64 pixels. Test it first: Native with the harness's `one_pixel_bucket` has to rise as
  much. The exact size itself stays (ABI 85: DLSS goes wrong on inputs that do not fill their image), so the cure would
  be to lift from targets kept in buckets while the size changes.
- [ ] The one frame that makes the settled feature stays on the render thread. By step 0 it is worth about 32 ms once
  after each resize with DLSS and 17 with FSR, three frames and two at 90 Hz; measured on ABI 89 as the longest frame
  after the resize, 35 to 45 ms and 11 to 14 (one DLSS frame of step 0 took 211 ms with other work on the machine).
  `upscaler_benchmark` already makes features on the job service's queue; doing that for the card, lifted meanwhile,
  would take the frame away.

## Step 2. Facts are plain fields, and `state()` makes the JSON (finding 8)

**Done, 26 December (ABI 90).** Proved on the operator's card: the composite, backdrop and Spectrum checks pass, and
91 frames of each of the ten modes are the same bytes on ABI 89 and 90.

- [x] `CompositeItem::updatePaintNode`: `SyncFacts` in `composite.cpp`, kept where the `QJsonObject` was, under the same
  mutex; its `toJson()` runs in `state()` alone. The window's pixels are read once a sync, not twice.
- [x] The backdrop's node: `NodeFacts` in `backdrop.cpp`, likewise.
- [x] Spectrum: `spectrumBlock` fills a `SpectrumFacts`. `StreamSource` keeps no facts of its own any more: it asks its
  subclass (`recordedFacts()`), and a failed record's two facts come from its own flag. So nothing empty is handed over,
  and a failure builds no JSON either. The block's members nobody packs are listed once a program, not once a record.
- **Two facts are gone,** `segments` and `height_scale`: nothing read them, and they were two rules of the bar's height
  written out a second time beside the shader's.
- The generic modes stay as they are: theirs is a shared copy made once a program (`mode_content.cpp:7066`).

**Proof:** `tests/test_native_core_spectrum_program.py` holds every fact of Spectrum against the block it describes, at
the offsets the shader reflects; its control exchanges two facts, and both are found. For the lead, on a card: the same
keys and values from `state()` for the same frame, old core and new, for a composite, a backdrop and Spectrum but for
the two above (`native/core/python/composite_check.py`, `backdrop_pyramid_check.py`, `spectrum_check.py`).
**Measured by:** `frame_phase_stamps`, from `BeforeSynchronizing` to `AfterSynchronizing`, Spectrum on two displays.
The gain is small: if it is not to be seen, say so and keep the change for its simplicity.

## Step 3. One admission on both systems (finding 16)

**Done, 26 December (ABI 90).** Every round named below passes on the operator's card. The rounds `lost` and `retry` had
failed on ABI 89 as well: the check counted frames where a compile takes time, and knew no device with compile queues.
Repaired with this step. *On Linux* (Debian 13, Mesa's software device): `lost`, `retry` and `lists` pass, and the
Screensaver draws its photo, Visualizer card and clock on Vulkan with no log finding. The two window rounds need a
second display and did not run there.

- [x] `DeviceAdmission` on both systems, in the place of `LinuxVulkanAdmission`. On Windows its kind is `Default`,
  `valid` is true and nothing else is read. A host without a window's surface to ask gets it from `admitDevice()` on
  both.
- [x] One signature and one body each: `VulkanDevice::create`, `takeKeptDevice`, `replaceDevice` and their callers; an
  admission that is not valid is refused in `create` itself. What the systems do choose apart, the physical device and
  the queue family, is one function, `chooseDevice`. 29 platform switches are left of the 50 in these four files.
- [x] Every list the loader or a driver gives in two calls (extensions, layers, physical devices) goes through one
  function that checks both answers. `VK_INCOMPLETE` asks again, three times in all; after that what was given is taken,
  each entry of it being true.
- [x] **Not as planned: a failed instance list refuses the instance.** Going on with none would have made an instance on
  Windows that can give no window a surface, found out at the first window; refused with its reason, the same start
  turns to OpenGL. So does an instance without the window's surface extension, and a device without `VK_KHR_swapchain`
  is refused on Windows too: both were checked on Linux alone.

**Proof:** `tests/test_native_core_host.py`, `tests/test_native_module_build.py`, `test_native_core_device_loss.py`, and
for the lead `native/core/python/device_loss_check.py --apis vulkan --rounds lost retry mesh lists window_lost
window_retry` on Windows; the Linux core builds, and the operator's WSL2 run answers as before. The round `lists` is new
and carries its controls: `vulkan_extension_list_failures(failures, incomplete)` fails the next lists, or lets them say
that they grew.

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

## Step 7. Mesh pipelines are made ahead, and the core notes and remakes its pipelines

- [ ] The pipeline of the Waveform's stones is made in the window's frame: no recipe for it reaches the compile threads
  (`mode_content.cpp`, `queuePrimes`), and it is created without a pipeline cache (`mesh_shader_pass.cpp:546`). One
  frame of 378 ms with a shader new to the driver, 1.5 ms with a known one ([found with R-314](SideDefects.md)). It is
  primed beside the others. (The core's cache stays out: QRhi has no public way to share its own, and a driver that
  knows the shader answers in 1.5 ms.) General, for any mesh pass: the [ice crystals](Design/N6_8_Crystals.md) are its
  next user.
- [ ] What the [design of shaders that prepare themselves](Design/Shader_Preparation.md#what-the-core-gives) needs of
  the core goes into the same step, each with its control: the six points there, the second audit's answers included (26
  Dec).

**Proof:** a mesh pass with a shader new to the driver: the build runs on the service's thread and no frame waits for
it. Control: the core before the change. The lead runs what draws.

## What every step owes

**Before it is sent off** (the lead's gate, 25 Dec). *Runs:* the named test files, minutes each; module builds on
GitHub, some four minutes each, as many as the work needs; the lead's pictures. *The results* are used once, at the
merge. *What cannot judge:* the stored compare of Extruded Bubble, until [its store](SideDefects.md#stored-proofs) is
taken again after the ice film's merge, and any of Sphere and Concrete Rain, which have none; the other seven modes' can
(layer L, 26 Dec). *Everyday check:* the GPU-free tests of the step in hand. *Debt:* none of the limits bends the
design.

- [ ] `tests/test_native_core_build.py`, `test_native_module_build.py`, `test_native_core_host.py`,
  `test_native_core_timer.py`, `test_native_upscale_step.py`, `test_run_drawable.py` and the guard files, on the module
  the workflow gave back.
- [ ] Steps 2 to 7 change nothing that is drawn, so there is no pixel compare ([the
      rule](../Guides/Fast_Reactivity_Baselines.md#9-pixels-compared-before-against-after-never-stored)): the lead draws
      a real frame of each mode and looks, and runs one short L compare of Spectrum and Bubble.
- [ ] `Docs/Guides/Upscalers_DLSS_FSR.md` ("once per size change"), `native/core/README.md`, the audit's findings 1, 8,
  9, 16, 17 and 18 marked built, this file deleted when its boxes are done.
