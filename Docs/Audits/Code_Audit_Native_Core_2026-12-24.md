# Code audit, the native drawing core (24 December 2026)

Step 14b of the [live plan](../../Current_Plan.md), read at `d9f93a3f2`. It looks at `native/core/`, `native/spike_p1/`,
`rendering/native/` and how `engine/` and `rendering/quick/` hold the core. `native/audio` has its own reader. Reading
only: nothing was drawn, built or changed. It is evidence, not authority; what is built is decided by the lead.

**How a proof was made.** Every finding by hand in the source, with the calls that lead to it named, after an attempt to
refute it. Scripts over the tree list who calls each of the module's 144 entries, what the shader packs hold, which
constants stand twice and which imports of the checks lead nowhere. "Product" means reachable from the saver, the
Dashboard or the Studio. Times are the project's own measurements, except the unpacking times in 2, which a reading
script took on the processor alone. Everything else is reasoning, with the way to measure it.

**Sizes:** S up to half a day, M one to two days, L more. **Collides** names work under way in the same files.

## Decided by the lead (24 December 2026)

Findings 1, 2, 3 (the files), 5 and 9 were checked against the source before deciding.

| Order | What | Why here |
| --- | --- | --- |
| 1, extra slot, after the older theme pairs | 2 (packs without Direct3D and Metal, SPIR-V alone for a Vulkan-only mode), 3's files through `shader_packs`, 5 (the capture primes before it warms all), 17, 11 | No core build, no 3D run beyond the named tests; each mode and transition change gets shorter |
| 2, one change of the core with one ABI step: [the plan](../Historical_Work/NativeCoreOneBuild.md) | 1 with 9 (measured first by a scripted resize), 8, 18, 16's one admission and the checks of its four lists, the seven constants named by `runtime_info()` | Small, and each is built when it stands (operator, 26 Dec: a core build costs nothing) |
| 3 | 6 (the count), then 7 with 14's first cut | The count proves 7 and all that follows; 7 needs the program's half apart |
| 4, built 27 Dec (ABI 98) | 3's clock: the next transition's program is made ready while the photo before it stands; then 3's photos | The start is seen in full instead of ended later |
| With the player | 4: `keep_window_devices` once the player's window has its picture; the lent item between hosts; 10 before the host of 8.5 | Written into [Hosts](../Future_Work/ShittyMusicPlayer/Hosts.md) 8.0 |
| With C2 step 4 of the [Python side](Code_Audit_Python_2026-12-24.md) | 12: the reference halves go, and with them the stored pictures of deleted renderers. "Native before against native after" has been the rule since the last mode was ported | After batch 2 |
| Before the next mesh pass | 15 | Waveform's stones alone do not pay for it |
| Not now | 13 (what ships would no longer be the file the checks ran; its files move only when one is open), the rest of 14 | Little gain |

**Two folders were not scratch, whatever their path said.** The validation layers the checks name are in
`D:/SRPSS_Keep/vulkan_validation_layers` since 24 Dec, and the checks say so. The stored pictures of deleted renderers,
`D:/Temp/Scratch/SRPSS/fast_proof/transition_references` (3.2 GB), stay where they are until 12 is built: no clean-up of
scratch takes them before.

**In one sentence.** I found no fault that crashes or loses data for a user today; what there is to win lies in resizing
with DLSS on, in the start of a transition, in shader packs a third of which the product cannot use, and in what the
player will need.

## Everything, ranked by worth

| # | What | For whom | Size | Risk |
| --- | --- | --- | --- | --- |
| [1](#1-a-resize-with-dlss-on-makes-a-new-dlss-feature-at-every-step) | A resize with DLSS on makes a new DLSS feature at every step, on the render thread | user, SMP | S to M | low |
| [2](#2-a-third-of-every-mode-and-transition-pack-is-for-backends-the-product-does-not-have) | A third of every mode and transition pack is for Direct3D and Metal; the GUI thread unpacks it | user, build | S | low |
| [3](#3-the-start-of-a-transition) | A transition's start reads packs from disk, copies whole photos and loses its first frames | user | S + M + M | low |
| [4](#4-what-smp-needs-of-the-core) | SMP: resting devices are never let go; what a move between hosts keeps and what it does not | SMP | S + M | low |
| [5](#5-the-watchlists-access-violation-is-explained) | The Watchlist's access violation in the Concrete Rain tests is explained; the release media can meet it too | tests, tools | S | low |
| [6](#6-a-count-of-what-a-frame-does-a-design) | Design, built and proved 26 Dec: passes, draws, dispatches and uploads per frame, counted by the core | every later proof | M | low |
| [7](#7-every-frame-of-a-transition-checks-the-whole-program-again) | Built and proved 26 Dec: every frame of a transition sent its settings as JSON and checked the whole program again | user | S to M | low |
| [8](#8-reports-nobody-reads-are-written-in-every-frame) | Reports nobody reads are built as JSON in every sync and every Spectrum record | user | S | very low |
| [9](#9-a-refused-dlss-feature-is-asked-for-again-in-every-frame) | A refused DLSS feature or FSR context is asked for again in every frame, and nobody hears of it | user, rare | S | low |
| [10](#10-a-new-mode-is-described-in-one-place) | 1,090 of the route's 2,663 lines belong to single modes; one description per mode | next mode, SMP | M | low |
| [11](#11-the-p1-spike-can-go) | `native/spike_p1` can go: 51 files, 12,000 lines, no build | everyone who reads | S | very low |
| [12](#12-the-checks-reference-halves) | The checks' halves against the old stage can go: about 1,700 lines | C2 step 4 | M | low |
| [13](#13-harness-code-in-the-shipped-module) | About 2,700 lines and 40 entries of the shipped module are self-tests and harness controls | build, reader | M | low |
| [14](#14-a-cut-through-mode_contentcpp) | `mode_content.cpp`: the program's description is 4,600 lines without a device, and a file of its own | next change | M | low |
| [15](#15-the-stones-pipeline-is-compiled-in-the-frame-and-never-kept) | Waveform's stones: the mesh pipeline is compiled inside a frame and never kept | user, first start | M | low |
| [16](#16-linux-and-windows-are-apart-where-they-need-not-be) | Linux and Windows are apart in 49 places of the device code; about a dozen need not be | Linux, reader | S | low |
| [17](#17-the-upscaler-probe-costs-a-whole-state-each-time) | While the DLSS probe runs, each question for it builds the window's whole state on the GUI thread | start | S | very low |
| [18](#18-small-ones-for-when-the-file-is-open) | Six small ones | | S | very low |

## The details

### 1. A resize with DLSS on makes a new DLSS feature at every step

- **Where:** `native/core/src/scene_upscale.cpp:190` (`recordDlss`: a new feature whenever the render or the card size
  differs), `:398` (FSR's context likewise). The scaled targets are allocated at their exact size (ABI 85), so they are
  made again at every step too, where all others keep their 64-pixel bucket.
- **Proof:** a step of a gesture in Arrange or of the wheel changes the item itself, not a scale over it:
  `custom_layout_owner._apply_uniform_scale` -> `scene_controller._sync_custom_layout_visualizer`
  (`resize_visualizer_presentation`, `:2171`) -> `_apply_visualizer_presentation_items` -> the item's `setWidth` and
  `setHeight` -> the core's next record with a new card. The project measured 26 to 76 ms for a DLSS feature, 13 for
  FSR's, and 90.7 ms for the frame that makes the first one against about 34
  ([guide](../Guides/Upscalers_DLSS_FSR.md)). It is made on the render thread, so everything on that display waits. The
  guide counts it "once per size change", which is little for a switch and much for a hand that drags. Only a user who
  chose DLSS or FSR as the Render Method meets it.
- **What changes:** while the size still changes, the picture is lifted, as it is today while DLSS starts: that way
  exists and is accepted. The feature is made once the card has kept its size for a quarter of a second.
- **Gain:** a resize as smooth as without DLSS. SMP's Small to Full is the same case, a size change of the same item.
  **Measured** (24 December, `tools/visualizer_replay/upscale_resize_cost.py`, four interleaved rounds): a drag's frame
  costs 36 to 39 ms with DLSS, 22 to 27 with FSR, 7 to 8 with Native, and 6 to 7 lifted. **Done** the same day with ABI
  89 ([R-315](../Historical_Bugs/R-315_Every_Step_Of_A_Resize_Made_A_New_Upscaler_Feature.md)): a drag makes no feature,
  and a frame of this drag costs no more than Native's of the same round; in smaller steps 1.1 to 1.6 ms more. **Risk:**
  low: edges of the opaque scene are rougher while the hand moves. **Size:** S to M. **Collides:** nothing.

### 2. A third of every mode and transition pack is for backends the product does not have

- **Where:** `tools/vulkan_shader_readiness.py:66` (`QSB_TARGETS`: GLSL 430, HLSL 5.0 and MSL 1.2 beside SPIR-V; its
  comment calls all four shipped), `tools/regen_qrc.py:600`.
- **Proof:** the product offers Vulkan and OpenGL (`core/settings/render_backend.py:21`), and nothing in it selects
  Direct3D or Metal. Qt unpacks a pack as a whole, on the GUI thread, when a mode or a transition gives its program (the
  core's own note says 22 to 28 ms for one of Extruded Bubble's programs). A script unpacked all 419 packs of the
  modes as they are, and again without those two languages:

  | Packs | On disk, MB | Unpacked, ms |
  | --- | --- | --- |
  | Neon Lake (103) | 9.8 to 6.8 | 81 to 55 |
  | Extruded Bubble (178) | 8.0 to 5.6 | 75 to 50 |
  | Concrete Rain (47) | 4.0 to 2.7, without GLSL 1.5 | 41 to 25, without GLSL 13 |
  | the other modes (91) | 2.2 to 1.5 | about 20 to 14 |

- **What changes:** these packs carry SPIR-V and GLSL; a mode for Vulkan alone (Concrete Rain, and every new one) SPIR-V
  only. The readiness check may still compile for all four; it need not ship them. The 122 packs of the transitions and
  the background layer's, which lie under `rendering/quick/qml/shaders` but are the core's, lose them too. **Two groups
  stay as they are:** the 5 packs there that Qt Quick reads itself, and the 51 inside the module, whose HLSL three
  checks use (`host_check`, `composite_check` and `timer_check` run on Direct3D too).
- **Gain:** a third off the unpacking at a mode or preset change, two thirds for a Vulkan-only mode; 7 MB less in the
  build, and less in the repository at each bake. **Risk:** low: the SPIR-V stays the same bytes, so pictures and stored
  pipelines do not change; the packs' own hashes do, once. `test_vulkan_shader_readiness.py:214` and
  `test_quick_shader_packs.py:84` state the four targets and need the new rule. **Size:** S. **Collides:** whoever bakes
  packs that day: one commit between two bakes.
- **Prepared, 24 Dec, not baked:** `tools/regen_qrc.py` asks the registries what a pack carries (`pack_targets`), behind
  `PACKS_BY_BACKEND = False`; the tests hold the rule either way. A dry run with the rule on names 542 packs that change
  (347 of the modes' own, 72 mode files, the background layer, 122 of the transitions) and 5 that stay; the SPIR-V of
  the 73 packs baked from files is the same bytes, the others were not compared. To switch over, in one commit between
  two bakes: delete that name and its use, run `tools/regen_qrc.py --shaders` once, and say it in
  [Primitives](../Reference/Primitives.md) ("Bake targets") and [TestSuite](../TestSuite.md).

### 3. The start of a transition

Three things at the same moment, all in `rendering/quick/render/native_background.py`:

- **Files (S).** `transition_program` (`:422`, `:428`), `scene_program` (`:253` to `:302`) and
  `background_layer_program` (`:107`) read their packs with `read_bytes()` on the GUI thread at each run. The modes
  stopped doing that after a stall of 109 ms on the operator's machine (18 Dec): `shader_packs.read_pack` keeps a pack
  while its file is unchanged. The transitions never got it. `next_warm_unit` could also read the next transition's
  packs ahead; on Vulkan it only imports modules today. **Built, 24 Dec:** every pack of a run, its fields' too, comes
  through `read_pack`, and the warm-up reads the next transition's ahead, four programs a unit. A first run after the
  warm-up and every later run open no file (`tests/test_transition_warm_units.py`, counted by the interpreter's own
  audit event). For Crumble's 19 packs that is 5.5 ms to 0.9 on the GUI thread of a busy machine whose system already
  held the files; what it saves on a cold disk was not measured.
- **Photos (M). Built, 27 Dec (ABI 98).** The core copied the new photo on the GUI thread, 33 MB at 4K, and once more
  for each field that reads it. Now it holds a reference to the `bytes` object (`PyBytesOwner` in `module.cpp`, from 256
  KB up; a smaller picture is still copied), one for all that read it. The upload job reads from it, and the reference
  goes back on the GUI thread, by a queued call. `tests/test_native_lent_pixels.py` counts the references: held once a
  use, all back afterwards, also for a photo that was replaced before any frame read it.
- **The clock (M). Built, 27 Dec, both ways,** because the second alone does not help a run nobody could prepare.
  - *A run waits for its first frame.* It stands at its first place, 1 ms into its course, until the core says that its
    program was drawn (`ContentStatus.program_drawn`). Its course and its whole duration begin with that frame
    (`TransitionRun.begin`, `QuickTransitionController.begin_if_current`), so nothing is cut off at the end. Where no
    frame comes for 5 s, or the core cannot draw the run, it begins by the clock. The older way of the runs with fields
    (`_clock_offset_ns`, `field_deadline_ms`) is gone.
  - *The next run is drawn once while the photo before it stands* (`render/transition_rehearsal.py`): the background
    layer's own run start on a stage of a sixteenth of the display's sides, beside the window's picture, as the last
    step of the idle warm-up; once for a transition and its settings in a window. The window's device keeps what a
    pipeline was made from, so the run's own takes 0.2 to 2.4 ms. The shaders' lists of ABI 92 could not do it: they
    fill the driver's store for the next process and can lack a pass; the run's own start cannot.
  - *Not covered:* the warm-up goes on only when a frame is rendered. On a display where nothing moves, or right after
    a change, the run is not rehearsed; it then waits up to a quarter of a second on the standing photo and begins at
    its beginning all the same ([side defect](../Tasks/SideDefects.md)).
- **Measured** (4K, runs of 2 s, private desktop, the old and the new tree in turns;
  `.artifacts/evidence/native_core/transition_start/`):

  | First drawn frame's place in its run | Before | Now |
  | --- | --- | --- |
  | Eight transitions, pipelines stored | 0.016 to 0.034 | 0.0005 |
  | The same, nothing stored | 0.021 to 0.118 | 0.0005 |
  | Beside Extruded Bubble | 0.027 to 0.054 | 0.0005 |
  | The start's own transition | 0.050 to 0.18 | 0.0008 |

  The GUI thread's work at a start fell from 8 to 28 ms to 1 to 9, and with nothing stored the longest gap between two
  frames at a start from 13 to 85 ms to 14 to 21. All 27 transitions at six places of their run are the same to the bit
  as before.

### 4. What SMP needs of the core

Read against [Hosts.md](../Future_Work/ShittyMusicPlayer/Hosts.md) 8.0, 8.3 and 8.5 and the ring of the
[audio core's design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md).

- **The sound asks nothing.** The core knows packets, not sound. The analysis reads the ring instead of the capture and
  writes the same packets. The reader keeps only the newest one; drawing a packet at the moment it is heard would need a
  due time in it, which is a question of reactivity and not proposed here.
- **A second product asks nothing.** The core has no name of a product, a card or a widget in it, and mapping names are
  random. Two products may share the pipeline files: each is written whole or not at all, and at worst one start's
  compiles are made again.
- **Small to Full on one display** is the same item at a new size. It works today; with DLSS on it needs finding 1.
- **Dashboard to SMP Mode, and Pop Out: a new window, never the item itself.** An item moved to another window gets a
  new node there while the old one lives until the first window's next frame, and both would read one `ModeSource`,
  whose render-side members have no lock. So the way is the one between two displays (`take_history`, `carry_history`):
  the storage buffers go along, textures and meshes are sent again. Concrete Rain's kept street does not move
  (`moves_with_display` False), so "no new start" in 8.0 does not hold for that mode; the new window should show only
  when its first complete picture stands.
- **What the displays leave behind (S).** Since ABI 88 a closed window's device rests for the next one, up to eight
  (`bootstrap._KEPT_WINDOW_DEVICES`), and nothing ever lets them go. After the switch to SMP Mode the displays' devices
  would rest on, with what DLSS holds on them, against 8.0's "no more memory, card memory or wake-ups". The core has the
  call: `keep_window_devices` with a lower number frees the rest at once, and its only product call is at start
  (`bootstrap.py:950`). The switch must make it once the player's window has its picture. A Studio that closed is the
  same case, measured first ([NativeModes](../Tasks/NativeModes.md) names the Settings process's second device).
- **The host-neutral item of 8.5 (M).** The route hangs on an item and its content host, not on a display, and the
  Studio already uses it that way. What speaks to a display is above it, in `quick_display_visualizer_owner.py`. So 8.5
  is Python work, and the core does not change. Two hosts must never hold the lent item at once.

### 5. The Watchlist's access violation is explained

- **Where:** `rendering/quick/visualizer/native_capture.py:425` (the default capture route asks for
  `diagnostic_warm_all(True)`), `native/core/src/mode_content.cpp:9941` (`warmStep`) and `:9995` (`queuePrimes`),
  `native/core/src/host_adapter.cpp:1450` (a hidden host's frame has 60 s) and `:1477` (`close()` after a frame that ran
  past it).
- **Proof:** the Watchlist's numbers fit to the test. At the three commits of that afternoon the file held 46 tests, 8
  of them drawing through the core; eight failed and the rerun passed 46. With warm-all on, `warmStep` does not wait for
  the primes (`if (!all && primeHolds(...))`) and creates every pipeline inside the one hidden frame, while the job
  thread compiles the same shaders. R-312 measured 16 s for each of the two heavy shaders on a quiet machine and 30 s on
  a busy one, so a first run after a bake can pass 60 s. The host is then wedged, it is the one kept host of the process
  (`bootstrap.native_hidden_host`), and every later drawing test refuses. At the module's end `close()` lets go of the
  render thread, which is still inside the driver, and the process ends under it: an access violation with nothing in
  the event log. A second run finds the shaders in the driver's store and passes. This is read, not reproduced.
- **Still so:** yes. The cure of R-312 lets a still wait for its primes, and this route is the one that never waits. No
  product path: the Studio draws through a route without warm-all. Exposed are the tests and the tools on the default
  route (`tools/release_media.py`, `tools/_native_snapshot_capture.py`, `tools/bubble_particle_brightness_probe.py`).
- **What changes:** the capture's first record runs without warm-all, which queues the primes; `capture()` waits until
  the core is idle, as its loop does already (`:689`, and that wait counts primes); only then is warm-all turned on, so
  the frame picks up finished pipelines. A wedged process ends at once after its report (`os._exit`) instead of
  unloading under the driver.
- **Gain:** no lost runs after a bake or a driver update; the Watchlist entry can be closed. **Risk:** low. **Size:** S.
  **Collides:** nothing.
- **Built, 24 Dec, and now reproduced:** with a shader no driver had seen, the old capture wedged its host and the
  process ended with that same 0xC0000005
  ([R-314](../Historical_Bugs/R-314_A_Capture_Compiled_A_New_Program_Inside_One_Hidden_Frame.md)). The route no longer
  asks for warm-all at all: where the core has no compile threads its counts read as "done" and the one record compiled
  everything (R-314, "Again"). The wedged process ends by `TerminateProcess` after its last exit handler, because on
  Windows `os._exit` still unloads every library.

### 6. A count of what a frame does (a design)

Answers D6 of the Python audit and [SideDefects](../Tasks/SideDefects.md) "The live matrix has a control nobody writes".

- **What is there.** `composite_live` sums some 60 things for the whole process since its start, but no passes and no
  draws, nothing per window and nothing per frame. The work itself is recorded in few places: 18 `beginPass`, 5
  `beginComputePass`, 22 plain draws, 6 indirect or indexed ones, 6 dispatches and 11 barriers of our own, in about
  ten files.
- **The count.** One struct of plain numbers, `FrameWork`: render passes, compute passes, draws, indirect draws, mesh
  draws, dispatches, update batches and bytes uploaded, copies and chains, readbacks, barriers of our own, and whether
  the upscaler ran or lifted. No atomics: it belongs to the `FrameDriver` of a window, and only that render thread
  touches it.
- **Where it counts.** Thin functions beside `setGraphicsPipelineAdopting`, which every draw already goes through:
  `beginPassCounted(cb, ...)`, `drawCounted(cb, ...)` and so on, finding the struct by a thread-local pointer that
  `FrameDriver::onBeforeRendering` sets for its own length. Without a pointer (a job's own command buffer) nothing is
  counted; jobs keep their counters.
- **The frame's edge.** At its end the struct is added to the window's totals, kept as "the last frame", and cleared.
  Each surface's share is the difference around its record, so a mode, the background layer and the backdrop each have a
  line; that is the line a mode's owner compares.
- **Reading it.** One entry, `host_work_counts(handle)`: the last frame, the totals and the number of frames. The live
  check divides totals by frames; under `--frame-trace` the last frame goes into the trace.
- **What it does not see:** Qt Quick's own drawing of the cards. The names say so ("the core's").
- **The guard.** A test over the source, as `test_native_post_stages.py:540` has one for pipelines: no bare `cb->draw`,
  `beginPass` or `dispatch` outside the wrappers. And one check on a hidden host: two modes drawn alone and together
  give the same lines, which is the proof the old call counts gave ("an addition costs other modes nothing").
- **Cost:** a few additions of plain numbers a frame, always on. **Size:** M with the guard, the entry, an ABI step and
  the live check's column. **Risk:** low. **Then** `tools/preflip_pack.py`'s empty control has a value.
- **Built and proved, 26 Dec (ABI 94):** `native/core/src/frame_work.h` has the numbers, the wrappers and the scope;
  `Host.work_counts()` (`rendering/native/frame_work.py`) reads them. Otherwise than designed:
  - A window's surfaces keep the tally, not its frame driver, so a driver attached again goes on with the same
    numbers. Any thread reads it whole, as of one frame, without a lock.
  - A frame without work is no frame: at rest the last one stands, and what a frame costs stays readable. A record
    that only readied its target and handed back an empty batch (a content waits, warms or keeps its picture) has no
    work and is counted nowhere, its barrier neither: how often that happens is the machine's (the audit of 26 Dec).
  - The trace takes the totals when they changed, not the last frame. A reader that comes late loses nothing, and
    whatever lies between two readings gives the usual frame's work and the total (`work_between`).
  - The bytes are counted by the wrappers of each upload, for a batch cannot be asked what it carries.
  - The matrix of the live saver has no control beside it any more: each row keeps the core's work, and two
    runs of one row have "the same work" or are told what differs. That is what the control was there to say. What came
    once in the window (a mesh, a picture's levels) is not held against the number of frames the machine managed.
- **Proof, 26 Dec:** `native/core/python/frame_work_check.py` on Vulkan (validated) and OpenGL: a cube worked out by
  hand gives exactly its passes, draws and copies, and an item's line is the same alone and beside another. The count
  itself does not show: a record of Extruded Bubble's shape takes 105 to 108 microseconds before and 104 after (the
  quiet tenth of 3,000 records, four runs each). In the running saver Extruded Bubble on Night Water is 76 passes, 100
  draws and 11 dispatches a frame, with frame times as before. Debian loads the module, and the core's tests that need
  no graphics card pass there.

### 7. Every frame of a transition checks the whole program again

- **Where:** `native_background.py:803` and `:848` (each tick sends all settings), `rendering/native/mode.py:1182`,
  `mode_content.cpp:5325` (`setSettings`) -> `:5204` (`admit`) -> `:4563` (`check`) and `:4887` (`packSettings`).
- **Proof:** a transition's progress changes every frame, so the comparison with the last settings never saves the work.
  Each frame writes and reads JSON and checks passes, samplers, blocks and targets of a program that did not change. It
  also raises the build's generation, the key under which a failed build is remembered, so such a build is tried again
  in each frame. The modes are not affected: what moves in them travels in the record.
- **What changes:** what finding 2 of the [waste audit](../Historical_Work/Vulkan_Waste_Audit.md) did for the record: for the same
  program and the same names and shapes, a kept list says where each number goes, and only numbers are copied. Anything
  else takes today's way.
- **Gain:** GUI time in each frame of a transition, on each display. **Measured by:** `composite_mode_settings` timed
  over a run, scene transitions first (they have the most values). **Risk:** low. **Size:** S to M. **Collides:**
  nothing.
- **Built and proved, 26 Dec (ABI 94).** The settings are held as names, shapes and numbers. Whole settings go as
  JSON once and come back with the number of their shape; while names, shapes and program stay, a tick sends the numbers
  alone (`composite_mode_numbers`), and a kept list (`SettingPlaces`) says where each goes. Another
  shape, another program or a value the list has no place for takes the whole way. A number the core refuses changes
  nothing, and it asks every setting so, also one that each pass has a value of its own for; a list for a draw's number
  is refused by name (it drew nothing, without a word). The build's generation rises only with names, shapes, the
  program, or a number a build reads (a storage buffer's size, the level the defocus reads).
- **Before and after, of one tick on the GUI thread,** microseconds, median and the 99th of 100 (240 frames, hidden
  Vulkan host, 2560 x 1440). Both cores ran in turn, before, after, after, before, with the machine to themselves; the
  table has the quieter run of each (`.artifacts/evidence/native_core/core_count/20261226_pairs`):

  | Transition | Settings given to the core, before | After | Whole tick, before | After |
  | --- | --- | --- | --- | --- |
  | Jigsaw | 360 / 640 | 12 / 51 | 470 / 804 | 115 / 247 |
  | Crumble, both, 4x | 161 / 314 | 10 / 28 | 245 / 494 | 96 / 222 |
  | Glass Shatter, both, 4x | 135 / 254 | 9 / 20 | 212 / 418 | 81 / 216 |
  | Exploding Tiles | 129 / 235 | 8 / 19 | 212 / 376 | 73 / 171 |
  | Volumetric Dissolve | 121 / 201 | 7 / 20 | 177 / 292 | 59 / 140 |
  | Burn | 95 / 141 | 5 / 14 | 147 / 226 | 39 / 98 |
  | Cube Turn | 41 / 92 | 6 / 16 | 83 / 150 | 61 / 184 |
  | Crossfade | 21 / 37 | 4 / 7 | 42 / 74 | 26 / 50 |

  What is left of a tick is the transition's own arithmetic in Python (Jigsaw's values alone 72).
- **The picture is the same:** 180 frames of ten transitions, native against native, not one byte different, and so
  again on the core with the audit's mends. On OpenGL 10 of the 180 differ by one step in 248 values, less than one
  core differs from itself there (13 frames, 2,806 values).

### 8. Reports nobody reads are written in every frame

- **Where:** `native/core/src/composite.cpp:921` (every sync of every item), `backdrop.cpp:903` (its syncs),
  `spectrum.cpp:497` and `:682` (every record: a dozen facts and a list), kept by `StreamSource::noteRecorded`.
- **Proof:** each builds a `QJsonObject`, with a string made for each name. Only `state()` reads them, which the product
  calls at edges. The sync's part runs while the GUI thread is blocked. The generic modes keep theirs already
  (`mode_content.cpp:10388`).
- **What changes:** plain fields; `state()` makes the JSON. **Gain:** small, in every frame on every display.
  **Measured by:** the phase stamps between sync and rendering. **Risk:** very low. **Size:** S. **Collides:** nothing.
- **Built, 26 Dec,** [step
  2](../Historical_Work/NativeCoreOneBuild.md#step-2-facts-are-plain-fields-and-state-makes-the-json-finding-8) of the small
  changes; proved the same day.

### 9. A refused DLSS feature is asked for again in every frame

- **Where:** `scene_upscale.cpp:190` to `:210` and `:398`; `mode_content.cpp:9665` only stores the reason.
- **Proof:** if the feature cannot be made (no card memory left, a refusal at that size), `m_feature` stays empty and
  the next record asks again. `report_upscalers` (`bootstrap.py:617`) reads whether DLSS started, not whether a feature
  was refused, so no log line says it.
- **What changes:** a refusal is remembered for the method and the sizes, as a failed build is, the picture stays
  lifted, and the log says it once. **Done** with finding 1. **Gain:** a card short of memory gets a rougher picture,
  not a slow one. **Risk:** low. **Size:** S, with finding 1. **Collides:** nothing.

### 10. A new mode is described in one place

- **What a mode touches today.** In C++ nothing but the generated header, unless it brings a new primitive: that part of
  the design holds. In Python, Concrete Rain is named in 14 files outside its own: registry, defaults, settings model,
  render state, packet schema and codec, the Studio's registry, and the route. In
  `rendering/quick/visualizer/native_route.py` lines 157 to 1249 (1,090 of 2,663) belong to single modes: nine tables
  (`GENERIC_MODE_SETTINGS` and its eight sisters), four to six forwarding functions a mode, and Waveform's program,
  about 600 lines. Two places later in the route still ask for Waveform by name (`:2215`, `:2354`).
- **What changes:** one record, `NativeModeDescription` (settings, variant and program, sizes, resources, held, gate,
  overflow, prepare, discard), made in each mode's own module; the registry names the module, and the route imports it
  at the mode's first use, as the forwarding functions do now. Bubble's, Oscilloscope's and Waveform's programs move to
  modules of their own, and the route's second pack cache (`_shader_pack`) gives way to `shader_packs`.
- **Gain:** a mode is one module, the route is about the route, and SMP's host reads 1,500 lines instead of 2,660.
  **Risk:** low: moves, held by the route's tests. **Size:** M; it pays with the next mode. **Collides:** the builders
  of Neon Lake and Concrete Rain, by a few lines each.

### 11. The P1 spike can go

- **Who uses it.** Nobody has built it since 16 November (no target, no workflow). `tests/test_native_spike_n03.py` (11
  tests) tests its own analysis; `test_native_core_host.py:709` keeps its copy of a rule equal to the core's;
  `test_native_sdk_fetch.py:233` reads its `CMakeLists.txt` and `build.cmd` for the Qt pin. One of the eleven forces
  every change of the shared conventions to be baked there too. What it proved stands in
  [Qt facts](../Future_Work/Native_Core_N06_N07_Qt_Facts.md) and
  [its history](../Historical_Work/Native_Core_P1_Spike.md).
- **What changes:** 51 files (12,000 lines), one test file and one test go; the Qt-pin test reads the core's files;
  eight rows of `Tooling.md` and a few comments follow; the README's provenance of the SDK hashes, which
  `tools/native_sdk_fetch.py` cites, moves there. Git keeps the rest. **Not to be cleaned with it:** the folder
  `D:/Temp/Scratch/SRPSS/native_spike/validation_layers`, which 25 of the core's checks name for the validation layers;
  it should move out of scratch under a name of its own. **Risk:** very low. **Size:** S. **Collides:** nothing.
- **Built, 24 Dec:** folder, test file and the one test are gone, the rest moved as described. Seven comments in the
  core's own sources still name it: they are part of what makes a built module current, so they wait for
  [order 2](../Historical_Work/NativeCoreOneBuild.md).

### 12. The checks' reference halves

The question of C2 step 4. Vulkan's picture is held against the core's own OpenGL picture and against computed values;
the old stage was the third opinion while modes were ported. They are ported, and the rule since is "native before
against native after" ([proof guide](../Guides/Visualizer_Proofs.md)). The old stage can only find what
both backends share and the computed values miss, and there it no longer says what is right. So these rounds should be
deleted rather than taught to import `tools/gl_reference`.

| Check | What holds the old stage | Verdict |
| --- | --- | --- |
| `eb_core_check` 133 | `scene3d_probe_face_rotation`, a formula | import it from `gl_programs.scene3d_probe` |
| `post_stage_check` 979, 1127 | `BLOOM_LEVELS`, `environment_size` | the first is in `rendering.native.mode`; the second is a value and stays with the values |
| `post_stage_check` 1747 to 2394 | the reference and Python cost rounds: `target`, `defocus`, `resources` | delete, 650 lines |
| `scene_target_check` 1437 to 1675 | `reference_frames`, `python_cost` | delete, 240 lines |
| `shafts_composite_check` 277 to 535 | `reference_case` and its programs: `target`, `shafts` | delete, 260 lines; Vulkan against OpenGL stays |
| `float_texture_check` 667 to 800 | `_Reference`: `heightfield` | delete, 130 lines; its expected values are computed and stay |
| `waveform_primitives` 414 and 616 | two frames drawn with the old compile helpers | delete, about 250 lines |
| `transition_route_check`, `fullscreen_pass_check`, `background_layer_check`, `backdrop_pyramid_check` | stored pictures of deleted renderers | see below |

- **The stored pictures** (3.2 GB) lie in a scratch folder, `D:/Temp/Scratch/SRPSS/fast_proof/transition_references`,
  and cannot be made again: their record mode imports deleted modules in six places.
  [Validation](../Tasks/Validation.md) 1B.14 trims that mode and keeps the pictures as a frozen oracle, so one clean-up
  of scratch fails four checks for good. Move them out of scratch now, or end rule (a) there too; I would end it, by the
  reason above.
- **Gain:** with the two labs of C2 step 3, `scene3d/target`, `defocus`, `shafts` and `heightfield` have no caller left.
  **Risk:** low; a reference is lost for good, so the lead says the word. **Size:** M. **Collides:** batch 2 of the
  Python audit moves the same files: after it.

### 13. Harness code in the shipped module

- **What is there.** No product path reaches the job service's scripted backend (`job_service.cpp` 1590 to 2072), the
  first prime probe (about 500 lines), the upscaler benchmark (about 700), `probe_pass` and `load_pass` (about 780), the
  pipeline cache's self-test (260), the timer simulation, the forced losses and failed creations, a second packet reader
  with twelve entries, and a dozen controls. `stage_control` alone holds about 35 process-wide switches, most of which
  make the core draw wrongly on purpose.
- **What changes, two steps.** First they move into files of their own (`module_harness.cpp` and its neighbours): S,
  without a price. Then, if wanted, a CMake option leaves them out of the frozen build and `runtime_info()` says which
  module it is: M, and what is shipped is then not the very file the checks ran, which is why this stands so low.
- **Gain:** about 2,700 lines leave the files one reads for the product; after the second step the product cannot be
  switched wrong. **Risk:** low. **Collides:** nothing.

### 14. A cut through `mode_content.cpp`

- **What it holds.** 10,400 lines with four subjects: the program's description (542 to 5180: parse, check, print, pack,
  plan), the source on the GUI thread (5186 to 6040), the content's resources and passes (6040 to 9205), a frame (9206
  to the end). The first runs without a device. It is what a new ability of the core changes most, and what finding 7
  needs.
- **The cut:** `mode_program.h` and `.cpp` with the first subject, then `mode_source.cpp`; the rest stays. The waste
  audit says to split as fixes touch it, never as a job of its own; that holds, and the program's half should come
  first, with finding 7, because its boundary is clean while the frame's half shares private members everywhere.
- **What it breaks:** about thirty test files name `mode_content.cpp` or `module.cpp`, and about twenty places read
  function bodies out of them as text. They need one helper that finds a function in the core's sources by its name.
  `module.cpp` (4,300) is a flat list and reads well; its harness part goes with 13.
- **Twice in Python and C++.** Every constant that stands in both agrees today. The packet's layout is generated and its
  users are held by tests; of the core's limits in `rendering/native/mode.py`, seven are held by no test that runs
  without a card (`MAX_BATCHES`, `MAX_STORAGE_BUFFERS`, `MAX_COMPUTE_BINDINGS`, `MAX_TARGET_COLOUR`,
  `MAX_TARGET_SAMPLES`, `MAX_ENVIRONMENT_SIDE`, `SCENE_BUCKET`). `runtime_info()` could name them and one test compare.
  **Built, 26 Dec,** all 22 of them, [step
  4](../Historical_Work/NativeCoreOneBuild.md#step-4-the-core-names-the-limits-python-repeats) of the small changes, proved on 26
  December (ABI 91).
- **Size:** M for the cut, S for the constants. **Risk:** low. **Collides:** any core change under way.
- **The first cut is made, 26 Dec:** `mode_program.h` and `.cpp` hold the program's description, 5,600 lines moved and
  none rewritten; six small functions both halves read are declared in the header. The helper is
  `tests/native_core_sources.py`: 24 test files ask it for a generic mode's sources by what they define. The second
  cut, `mode_source.cpp`, waits for a change that needs it.

### 15. The stones' pipeline is compiled in the frame and never kept

- **Where:** `mesh_shader_pass.cpp:546` (`vkCreateGraphicsPipelines` without a pipeline cache), `mode_content.cpp:10007`
  (`queuePrimes`: "the core's own pipeline, made in-frame").
- **Proof:** every other pipeline is compiled ahead on a thread of its own and stored in the core's file. This one is
  made on the render thread at each first use, and only the driver's own store helps it. Waveform with stones on a card
  with mesh shaders is the one user today; [N6.7](../Tasks/Design/N6_7_Mesh.md) plans more and asks for "warm outside
  visible draws".
- **What changes:** it needs no QRhi, so a prime thread can make the real pipeline, not a twin, with a `VkPipelineCache`
  of the core's, and hand it over. **Gain:** no compile in a visible frame after a driver update. **Measured by:** the
  longest create in `content_status()`, first run after a driver change. **Risk:** low. **Size:** M. Before the next
  mesh pass, not for its own sake. **Collides:** nothing.

### 16. Linux and Windows are apart where they need not be

- **Where:** `vulkan_context.cpp`, `vulkan_context.h` and `host_adapter.cpp`, 49 platform switches together.
- **What must be apart:** on Linux the surface decides the queue family, so a window is admitted before its device
  exists and again when its surface comes back. That is about 200 lines of its own, and right.
- **What need not:** (a) the answer is handed on through a type that exists on Linux only, so `VulkanDevice::create`,
  `takeKeptDevice` and `replaceDevice` have two signatures each and every caller two calls. With one `DeviceAdmission`
  on both, left empty on Windows, about a dozen switches go. (b) Four lists of extensions are checked for failure on
  Linux and taken as they come on Windows (`:462`, `:474`, `:1096`, `:1108`). The check costs nothing, and without it a
  driver's failure stays unseen on Windows until something later misses an extension.
- **Gain:** a change to the device's life is written once. **Risk:** low, but both cores must be built. **Size:** S.
  **Collides:** nothing. The rest of the core differs only where the systems do.
- **Built, 26 Dec,** [step 3](../Historical_Work/NativeCoreOneBuild.md#step-3-one-admission-on-both-systems-finding-16) of the
  small changes; proved the same day.

### 17. The upscaler probe costs a whole state each time

- **Where:** `rendering/quick/bootstrap.py:550` to `:590`. Until the probe has answered (about 2 s after the start),
  each `quick_backend_abilities()` builds the first window's whole state in C++, sends it as JSON and reads one word of
  it.
- **What changes:** a small entry with the probe's answer alone. And if every display goes before the answer came, the
  next one should be asked; now a card without DLSS counts as having it for that run. **Gain:** a little GUI time in the
  start's busiest seconds. **Risk:** very low. **Size:** S. **Collides:** nothing.
- **Built, 26 Dec,** [step 5](../Historical_Work/NativeCoreOneBuild.md#step-5-the-upscaler-probes-own-answer-finding-17) of the
  small changes, proved on 26 December (ABI 91): the card itself is asked, so no display has to live for the answer.
- **Built in part, 24 Dec:** the next display is asked. The small entry needs a build of the core: no entry of today's
  gives the answer alone (`vulkan_device_facts` has none, `upscale_state` knows only devices asked to start,
  `upscaler_facts` runs the whole probe while the caller waits), so it is a step of [order 2](../Historical_Work/NativeCoreOneBuild.md).

### 18. Small ones, for when the file is open

**Built, 26 Dec,** but for the barriers, [step 6](../Historical_Work/NativeCoreOneBuild.md#step-6-the-small-ones-finding-18) of
the small changes, proved on 26 December (ABI 91).

- **A view kept under a number.** `SceneUpscale::ensureView` (`:104`) keeps an image view while the image's handle is
  the same number. A target made again while frames are lifted can get an old number back, and the old image's view
  would be used. `MeshShaderPass::ensureView` (`:575`) has the same fault, though it compares the texture's
  `globalResourceId()` as well: a resize makes the image again inside the same texture, whose id stays (corrected
  26 Dec; on 24 Dec it was called right). Compare a number that changes when the owner makes its objects again. Very
  rare.
- **A timer's slot read too early.** `GpuTimer::resolve` (`:536`) reads each slot of an earlier edge. With the card
  behind, a slot may still hold the results of the round before. Diagnostics only, and exactly at a hitch.
- **A storage buffer that could not be made** (`mode_content.cpp:8302`) is noted as a failure, but the note is asked
  only later in the record (`:7136`), so it is tried again each time; other failures are remembered.
- **Barriers of our own** (`targets.cpp`, five places; `mesh_shader_pass.cpp:700`) ask
  `QVulkanInstance::deviceFunctions` each time, a lock and a search. Left as it is (24 Dec): a few microseconds a
  frame, and a pointer kept past its device is a crash.
- **The phase stamps' connections** are changed on the GUI thread and read on the render thread. Diagnostics only.
- **A comment that is wrong:** `job_service.cpp:529` and `:998` and `job_service.h:393` say QRhi's end waits for every
  queue of the device. In Qt 6.12 it waits for its own only, so the prime threads need not end one by one.

## Looked at and left

- **Threads and ends.** The retire lists and their edges, a window that goes while a job runs, two render threads that
  make devices at once, a job cancelled while it publishes, the notifier's way to the GUI thread, the packet reader's
  slots and pins, the geometry arena, NGX's start and end on each device: all hold where I followed them.
- **What Python hands over.** Sizes and counts of textures, fields, meshes, streams, storage, draws and dispatches are
  checked before use and refused with a reason. Only the defocus kernel's groups are not compared with the card's limit;
  that takes a card wider than 8K at the sharpest level.
- **A device's end during a long compile** waits for it (up to 30 s for Concrete Rain's worst) while it holds the
  window's lock, and a question for that window's state would wait too. Rare; whoever touches that lock should end the
  device outside it.
- **Pipeline files.** Two windows can overwrite each other's compiles once; the next start makes them up. Written down
  in `pipeline_cache.h`.
- **A program's change drops all its pipelines,** twice in each transition. With the files warm that is little; keeping
  two programs alive would cost memory and a second owner. Finding 3 takes away what is seen.
- **Resting devices as such** are right: they make a layout edit fast. Only their end is missing (finding 4).
- **OpenGL inside the core** (the warmer, the sampler repair, the branches of timer and post stages) is the fallback the
  product promises. It stays.
- **Spectrum's own C++** (about 1,050 lines, twelve entries) could be a generic mode. It would look the same and gain
  nothing a user sees; finding 8 takes its cost.
- **Copies in the core's own code.** One triangle's six numbers stand in five files and a small shader loader in about
  ten. Take them along, never as a job.
- **B5 of the Python audit** (the display manager's eleven owners) asks nothing of the core.

## Unsettled

| Question | What would settle it |
| --- | --- |
| How many frames a transition loses at its start (3), warm and after a driver update | `warming_kept` around a run, once with the pipeline files moved aside |
| Whether the copy of a 4K photo is seen (3) | `composite_mode_texture` timed at a start |
| How long one tick's settings take (7), scene transitions against flat ones | Settled 26 Dec: 41 to 360 microseconds against 21 to 95 before the change, 6 to 12 against 4 to 5 after it ([finding 7](#7-every-frame-of-a-transition-checks-the-whole-program-again)) |
| How much a resting device holds after a Studio closed (4), with DLSS and without | the process's counters before, open and after, twice |
| How long the stones' pipeline takes on a cold driver (15) | `content_status()` of a first run after the driver's store was cleared |

**Not read, or only skimmed:** `spectrum.cpp` to line 330, `post_stages.cpp` to 560, `backdrop.cpp` to 330,
`scene_targets.cpp` 760 to 940, `mip_chain`, `cube_prefilter`, `mode_schema.cpp`, `program_blocks.cpp`, `ffx_loader`,
`build_linux.py`, the Studio's `native_viewport.py`; and of `mode_content.cpp`'s first 4,500 lines the outline and the
checks named above, not every line. The checks in `native/core/python` were read where they touch the old stage, the
harness and the hosts.
