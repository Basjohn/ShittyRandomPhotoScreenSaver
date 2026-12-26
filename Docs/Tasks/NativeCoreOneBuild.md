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

**Done, 26 December (ABI 91).** Proved on the operator's card and in Debian: the core's 622 tests, device loss, the
latch, the job service, the mesh and composite checks, and 91 frames of each of the ten modes are the same bytes on
ABI 90 and 91.

- [x] `runtime_info()` carries `"limits"`, every limit both sides name, under Python's name. More than planned: 22, not
  ten. `core/visualizer_engine/native_schema.py` and `geometry_arena.py` repeated the core's numbers as `mode.py` and
  `scene_targets.py` did, and a list of some of them would have left the next one out unseen.
- [x] The core's record limits have a name in `mode_schema.h`, and one bit a pass is held by the compiler
  (`static_assert` in `mode_program.h`). The samples' limit had its name already, `kMaxSceneSamples`.
- [x] Eight test files read limits out of the C++ text. That is gone: the numbers are compared once, by the module, and
  what a program needs is held against Python's name, without a card.

**Proof:** `tests/test_native_core_module.py::test_every_limit_python_names_is_the_cores_own` compares the two
dictionaries whole, so a limit named on one side alone fails too. Its controls: a number changed, and a name only Python
has.

## Step 5. The upscaler probe's own answer (finding 17)

**Done, 26 December (ABI 91).**

- [x] `upscale_availability(physical_device) -> JSON str`, the probe's answer and nothing else;
  `NativeCore.upscale_availability()` in `rendering/native/loader.py`.
- **Asked of the card, not of a host as planned.** The core asks each graphics card once and keeps the answer for the
  process. Bound to a host, the question had to be handed to the next display when one closed, and with none left nobody
  could ask it. Both are gone: the answer is learned with no display at all.
- [x] `rendering/quick/bootstrap.py` asks it instead of `host.state()`. A host's device names its card
  (`physical_device`) and no longer carries `dlss` and `fsr`. The mesh shaders' answer stays in the state, which is read
  once.

**Proof:** `tests/test_run_drawable.py`: two displays whose `state()` may be asked once, the first gone before the
answer came; a pending probe that answers later and is then never asked again. Control: the old `bootstrap.py` fails
them. On the module `tests/test_quick_backend_owner.py` asks a real card. **Measured by:** the time of one
`quick_backend_abilities()` while the probe is pending, before and after.

## Step 6. The small ones (finding 18)

**Done, 26 December (ABI 91).**

- [x] **A view kept under a number. Not as planned:** `globalResourceId()` does not help. A resize makes a target again
  inside the same `QRhiTexture`, which keeps its id, so the mesh pass, which the audit called right, had the fault too.
  Each view keeps the number of its owner's objects now: the targets' `objectGeneration()` for the upscaler, and for a
  mesh pass the content's `m_textureObjects`, which also counts what stages, storage and the mode's own pictures make
  again. A mesh pass's descriptor sets keep it too, since a view's or a buffer's number may come back as well.
- [x] **The upscaler let go of its device's functions, found by the audit of ABI 91.** `release()` kept the pointer,
  which the device's end frees; a new device under the old number would have been drawn on through it.
- [x] **A timer's slot read too early.** On Vulkan a slot is read from `FramesInFlight` edges after its own on, when
  QRhi has waited for that frame's fence. Before that, a slot in use again may still answer with its round before. The
  rule is one function (`gpuReadEdges`) for the timer and its simulation, which counts such a `stale` read; the timer's
  state names the rule's number (`read_edges`, once released too), and `timer_analysis.py` judges the reads by it: on
  Vulkan every read finds its result, on OpenGL a late one is read again.
- [x] **The timer's own control could no longer fail, found by `timer_check.py`.** It switches a running timer to
  waiting reads, and the edge from which one reads was settled only when the queries were made: 0.02 ms where ABI 90
  waits 33 ms. Both settle it in one function now (`settleReadEdges`).
- [x] **A storage buffer that could not be made. Not as planned.** `syncStorage` asking the latch would have held a
  failure for ever: the tries are counted in `keepsTarget`, which asked the latch only while no pipelines stood, and a
  failed storage leaves the last program's standing. So `keepsTarget` asks it whatever failed.
- [x] **When a failure is tried again (the lead, 26 Dec),** the same for a build, a refused pipeline, the targets and a
  storage: at once with other inputs, else three times some four seconds apart, then once a minute by the clock. So a
  passing lack of memory heals by itself, and a lasting one costs one try a minute. The rule stands at `ContentLatch`
  in `stream_source.h`.
- [x] **A failure's tries had no end, found beside it.** A build cleared the latch before its pipelines were made, so
  one that a driver refuses was tried every four seconds for the rest of the run. The latch is cleared now by a record
  whose storage, targets and pipelines all stand.
- [x] **The phase stamps' connections** are taken out of the list under the mutex and disconnected outside it, in one
  function for both threads.
- [x] **The prime threads end beside the job thread and each other.** Qt 6.12's QRhi waits for its own queue only, at
  `finish()` and at its end, so the mutex, the second flag and the three comments that said otherwise are gone.
- [x] **A job thread that cannot start, found beside it:** the units its service still had waiting were given back to
  nobody, and their card waited 15 s for each. They go back at once.

**Proof:** `tests/test_native_core_timer.py` (no stale read at any lag; its control reads at the next edge, as the timer
did), `tests/test_native_core_jobs.py` (the units given back) and `tests/test_native_core_mode.py` (when a failure is
tried again) on the module. For the lead, on a card: `tests/test_eb_whole_scene_upscale.py`, where after 25 resizes
with the frames lifted each view must be of the targets that stand;
`compute_pass_check.py --rounds latch`, new, where a buffer no device can make fails once in 30 records, not 30 times;
`timer_check.py`; `job_service_check.py` for the threads' end. The control of the latch's
round is a core before this step with its own tree, `compute_pass_check.py` copied into it.

- **Left out on purpose:** a kept `QVulkanDeviceFunctions` for the barriers of our own (`targets.cpp`). The lookup is a
  lock and a hash, some 10 to 30 times a frame, a few microseconds together; a pointer kept past its device is a crash.

## Step 7. Mesh pipelines are made ahead, and the core notes and remakes its pipelines

Built as ABI 92 on 26 December and read, audited and proved on the card the same day.

- [x] **Mesh pipelines are made ahead, for any mesh pass.** The Waveform's stones were compiled in the window's frame:
  no recipe for them reached the compile threads. One frame of 378 ms with a shader new to the driver, 1.5 ms with a
  known one ([found with R-314](SideDefects.md)). A mesh pass's state is now a recipe like any other's
  (`pipeline_recipe.h`), so it is primed beside the others. (The core's cache stays out: QRhi has no public way to share
  its own, and a driver that knows the shader answers in 1.5 ms.) The [ice crystals](Design/N6_8_Crystals.md) are its
  next user.
- [x] **The six points of the [design of shaders that prepare
  themselves](Design/Shader_Preparation.md#what-the-core-gives),** each with its control. Where the core differs from
  the design's words, [the design says so](Design/Shader_Preparation.md#where-the-core-differs-from-these-words).
- [x] **What it replaces is gone:** the test probe in the core with its check script, and `tools/pack_salt.py`, whose
  salt changed the shaders' names and did not reach the core's own. `tools/d1_run.py --salt` asks the door instead.

**Proof without a card:** `tests/test_native_core_pipelines.py` and the lists in `tests/test_native_core_jobs.py`.

**For the lead, on a card:** `pipeline_door_check.py` (its first lines say what each round shows), and the gain itself:
`tools/d1_run.py --salt` with the Waveform's stones, whose `pipelines.json` must count no `long` pipeline of the
window's, where the core before the change counts one of some 378 ms.

**Proved by the lead, 26 Dec, on the 4090:** a cold first start of Rain Slick (the Waveform with stones), every shader
new to the driver: the window's thread was held 335 ms at the longest with ABI 91 and 49 ms with ABI 92; all 16 long
compiles (11.3 s together) ran on the compile threads, none in the window's frame. The door's rounds, the mesh, job
service and device-loss checks pass, and each of the ten modes draws.

**Its audit (26 Dec): nothing breaks what the product does.** Threads, lifetimes, twins, the key, parity and debt are
sound. Before the app hands over its first list, in one small change of the core (ABI 93, written on 26 December; its
module is not built yet, so nothing of it has run):

- [x] **A recipe from outside was believed about its own shaders:** any kind with any stage, also twice, and the
      capabilities and mesh limits as the bytes said, so one changed word let a shader the card cannot do reach the
      driver. Now each kind has only its own stages, each once, and what goes with them; the entry points, capabilities
      and limits are read from the code that is found, and any difference is a skip with its reason. A list's entry
      carries its key and is refused when the bytes hash to another.
- [x] **Lists filled the compile threads' cache files,** and the next start throws away a file over 32 MB, with what
      the modes had in it. A list compiles on a device object of its own that keeps no file, and which goes when no list
      waits. The other way, not writing what is over the limit, would have lost the modes' own entries of that run. What
      a list compiles is in the driver's store, where the next program looks.
- [x] A label is told of its field's keys, whoever made the field and whenever the label comes. A dropped list lets go
      of its packs at once, and each entry's go once its shaders are found. What fails before the driver was asked says
      "skipped". `rendering/native/pipelines.py` hands a list on as it is, and the core refuses a wrong type.
- [x] The device's function table is fetched once when a compile thread is set up, under the lock of the instance that
      all windows share.
- [x] **Tests that fail if it is wrong, without a card:** the render pass in the key, a mesh pass handed to the compile
      threads, damaged and lying recipes all the way (the preparer runs on Qt's Null backend for them), a stop with a
      list in flight, a listed compile that fails, the preparer's thread.
- [x] `pipeline_door_check.py --rounds prepare` looked for the prepared pipelines in a program that ran before them,
      which no driver answers ([measured](Design/Shader_Preparation.md#what-was-measured-first)). It starts a new one.
- [~] The app's end must not wait for a list's compile (built 26 December, [what was
  measured](Design/Shader_Preparation.md#as-built)): it is the app's part of the design (its end by
      `pipelines_in_flight`), and comes before the first list too.

**For the lead:** `tests/test_native_core_pipelines.py` and `tests/test_native_core_jobs.py` on the new module, then on
the card `pipeline_door_check.py`, all rounds, and `job_service_check.py --rounds swap lifetime`.

## What every step owes

**Before it is sent off** (the lead's gate, 25 Dec). *Runs:* the named test files, minutes each; module builds on
GitHub, some four minutes each, as many as the work needs; the lead's pictures. *The results* are used once, at the
merge. *What cannot judge:* a compare against stored pixels; there are none any more (26 Dec). *Everyday check:* the
GPU-free tests of the step in hand. *Debt:* none of the limits bends the design.

- [ ] `tests/test_native_core_build.py`, `test_native_module_build.py`, `test_native_core_host.py`,
  `test_native_core_timer.py`, `test_native_upscale_step.py`, `test_run_drawable.py` and the guard files, on the module
  the workflow gave back.
- [ ] Steps 2 to 7 change nothing that is drawn, so there is no pixel compare ([the
      rule](../Guides/Fast_Reactivity_Baselines.md#9-pixels-compared-before-against-after-never-stored)): the lead draws
      a real frame of each mode and looks, and runs one short L compare of Spectrum and Bubble.
- [ ] `Docs/Guides/Upscalers_DLSS_FSR.md` ("once per size change"), `native/core/README.md`, the audit's findings 1, 8,
  9, 16, 17 and 18 marked built, this file deleted when its boxes are done.
