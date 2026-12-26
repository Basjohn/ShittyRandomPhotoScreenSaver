# Shaders prepare themselves ahead

## Summary

The lead's design (25 Dec 2026) for the box of that name in [QoL](../QoL.md): the app notes every pipeline it ever asks
the driver for, a finished list ships with it, and a small process of its own compiles what is on the lists before
anyone waits for it, quietly while Settings is open. The saver says what it waits for when it must. Being built. It is
built after step 7 of the core's small changes, which carries the six things it needs of the core. The next public
release waits for it. Rewritten the same day after an audit against the code ([what
changed](#what-the-first-audit-changed)); a second audit found the approach sound, and its points are in the text (26
Dec).

## Index

- [What the operator asked for](#what-the-operator-asked-for)
- [What was measured first](#what-was-measured-first)
- [How it works](#how-it-works)
- [What the core gives](#what-the-core-gives)
  - [Where the core differs from these words](#where-the-core-differs-from-these-words)
  - [What the first audit changed](#what-the-first-audit-changed)
- [As built](#as-built)
  - [Two of one name](#two-of-one-name)
- [For a release](#for-a-release)
  - [Another card, an old driver](#another-card-an-old-driver)
  - [On disk, and what clears it](#on-disk-and-what-clears-it)
- [Steps](#steps)
- [Proof](#proof)
- [Left out on purpose](#left-out-on-purpose)

## What the operator asked for

23 Dec: "That could be accomplished in the background or a visible small themed Shader Compilation step which is
increasingly common nowadays. Could even compile in the settings menu but would need interupption and resume
resilience."

## What was measured first

25 Dec, Windows, the operator's NVIDIA card, two real Neon Lake pipelines made new to every cache for each test
(`across.py`, `names.py` and their output: `.artifacts/evidence/native_core/shader_processes/20261225_names_and_kills`).
Every process started with an empty cache folder of ours, so what carries is the driver's own store.

| The second process | First pipeline, ms | Second, ms |
| --- | --- | --- |
| None before it: a cold compile | 2,717 to 3,117 | 2,700 to 2,868 |
| The same program | 24 to 28 | 23 |
| The first one was killed in its second compile | 24 | 2,733 |
| Same file name, another folder | 29 | 26 |
| Same name and folder, other contents (an update) | 29 | 28 |
| **Another file name, same folder** | **2,874** | **2,812** |
| **Same name, `.scr` instead of `.exe`** | **3,456** | **3,739** |

- **What one process compiled is ready for the next, also after a kill.** Only the compile in flight is lost.
- **It belongs to the program's file name with its ending.** An update of the app keeps it. The saver (which runs as
  `SRPSS_Screensaver.exe`, unpacked from its `.scr`) and the Dashboard (`SRPSS_Dashboard.exe`) each have their own, and
  what a tool compiled under `python.exe` helps neither.
- **A program that runs already does not see it** (26 Dec, the same card, salted shaders): 525 ms in the preparer, 9 ms
  in a program started after it, 525 ms again in one that had started before, also on a new device of that program. The
  driver reads its store when a program starts.
- **Not measured:** other makers' drivers, Linux, and a driver whose store is switched off (the switch NVIDIA documents
  for Linux does nothing on Windows).

## How it works

**Noted, not imitated.** The process that prepares plays no scene and knows no mode. Whatever the saver, the Dashboard
or a picture in Settings asks of the driver passes one place in the core, which writes it down once: the shaders (by the
hash of their contents), every state, the render pass's format, the layout of what is bound. That is a recipe, and the
core has recipes already: its compile threads work from them. Steam prepares games the same way
([Fossilize](https://github.com/ValveSoftware/Fossilize)).

**Two lists, one form.**

- *The app's own* ships with it: made by the lead's tool, which plays every shipped preset and every transition for two
  seconds at each 3D Quality, with Variable Rate Shading and without; what gives the same program is played once, which
  is compared without graphics. So the very first start after an installation is covered.
- *The user's* grows by itself beside the core's cache files, never in the settings: a Custom, another card's way of
  drawing, an upscaler. After a driver update everything is cold again and both lists are right to the letter.

An entry names the modes, presets and transitions that asked for it, which gives the order and the time still to go. One
whose shader an update has replaced falls out. A recipe names what it needs of a card (samples, shading rate, draw
parameters, mesh limits), and the core checks that before it asks the driver: one the card cannot do is skipped with its
reason. A missing entry costs what it costs today: that one pipeline compiles when it is needed.

**The preparer** is the app itself behind a flag (`--prepare-shaders`): the core, a device, the lists, and what a device
needs to exist (Qt's application object and the Vulkan instance; on Linux the display's connection). No window, no Qt
Quick, no settings, no sound, no record of a start. It compiles one pipeline at a time at below-normal priority, reads
and writes no shader file of ours, so what it makes lies in the driver's own store, and is bound to its parent's life
(`worker_lifetime.WorkerTree`). **It has the file name of the program it prepares for,** or it prepares nothing. The
running saver is `SRPSS_Screensaver.exe`, unpacked, not the `.scr`; the first test in a frozen build reads both names,
and the name stands in the head of the user's list. Whether Linux' drivers go by the name as well is measured before the
rule is built there.

**Who compiles** (the lead, 26 Dec, after [two of one name](#two-of-one-name)): one owner chooses, and there are two
places.

- *A window of the app runs:* the app itself, on that window's compile threads, as the core's own tickets. They give way
  to every content and never take the last free thread. It hands over small helpings, one long entry or a dozen short,
  so that Pause and another order take back the rest. Pause waits for nobody: what is in flight finishes and counts.
  **Never while a Visualizer of the app runs** (the lead, 26 Dec, after the [first proof](#proof) of it): the owners say
  so themselves, the saver's from its start to its end but while it is parked for whatever reason, a Studio while its
  scene plays. Settings parks the saver's. One that wakes takes back what no thread has begun, at once, and a step that
  was only queued hands nothing over.
- *No process of the name has a Vulkan instance* (Settings by itself, Guided Setup, an installation): the preparer.
- *Neither* (an instance and no window): nobody. It is asked again when Settings says anew what is open.
- *Theme Studio's preview lives:* nobody. It is a process that draws under this program's name, so whoever compiled
  beside it would do it in a store nobody reads ([two of one name](#two-of-one-name)).

**Who judges and prepares:** only the process that has the driver's store of its name. It takes a lock of the system's
for the name before its instance; who does not get it does neither, and draws the same.

**It may end at any moment.** The preparer is told to when Settings closes, Pause is pressed or the saver starts, and
may be killed. Nobody waits for a compile. A key is noted before it is compiled; one that has ended a process twice is
left out from then on.

**Ready** is a key, how long it took, and at the head the driver with the id of its cache (`PipelineCacheIdentity` holds
it), the card, the program's name, Qt's version and the version of the recipes' form: a new Qt can make another pipeline
of the same recipe. Another head means: nothing is ready, the recipes stay. It is written whole through a temporary file
after each entry that took long, never on the thread that draws or the interface's.

**A driver that keeps nothing is noticed by the one who draws.** The core tells how long each pipeline really took, and
who asked: the window, a compile thread's twin before it, or a list. The window's own time is always short behind its
twin, so a mark is wrong when either of the two took more than half the marked time, and nothing under 100 ms is ever
called a compile. Then it goes. A mark made after the judging program started says nothing about it (measured above), so
each mark holds when it was made, and a program judges only the older ones; what it needs and nobody had ready at its
start it compiles itself. If three or more are wrong and they are most of all that were judged, this driver keeps
nothing, or somebody emptied its store: everything is prepared once more, and if it happens again it stays off for this
driver version, with one line in the log.

**Order.** The open mode and preset first, then its other presets, the modes in the cycle, the transitions, the rest. A
mode the user turned off is left out.

**The saver goes first.** At its start it tells a running preparer to end, through a named local socket: one attempt, an
answer at once when nobody listens, no poll and no timer. After Guided Setup's Finish and Run the saver is the
preparer's parent and ends it itself. A socket file or a temporary file left by a kill is cleared at the next start.

**What it still costs then.** A prepared pipeline takes the window 17 to 23 ms, one a record, as a warm start does
today. That is the measure of the proof, not nothing.

**What is seen.**

- *Settings:* a strip in the title bar, between the title and the window's buttons, in the theme's own colours:
  "Preparing Visualizers so they start right away. No need to wait.", a bar, Pause. It goes when all is ready, comes
  back only when something is new, and never covers or moves a control. On battery it waits and says so; Prepare Now
  starts it all the same. The first design had it at the window's foot. There is no free room there: a row would have
  moved every page, at the smallest window too. The title bar has the room at every size, and Guided Setup keeps that
  bar, so one strip serves both, on every page of it.
- *The saver:* if the chosen Visualizer takes longer than a second because pipelines are still made, its card shows one
  line, "Preparing Concrete Rain", and a thin bar, on the card itself in its text's colour; a Visualizer without a card
  gets a small one behind them. Both fade in and out, also from half-way. Wallpaper, widgets and transitions never wait
  for it. This bar counts pipelines: there may be no list that knows their times.
- Settings' bar counts time from the lists, not pipelines, so it does not stand still at the heavy ones. The app's list
  carries the times of the lead's machine; only their ratio matters.

**Settings.** One choice, "Prepare Visualizers Ahead", on by default, at the head of the Visualizers' own page beside
"Enable Visualizers", its words with the page's: a group of its own made Setup scroll at the smallest window, once "When
Nothing Plays" stood there. Pause is of the session and is not stored. Both follow [Settings
architecture](../../Architecture/Settings_Architecture.md).

**Linux** gets the same process and the same lists; the lifetime binding there is the parent's death signal. If the
preparer finds another card than the head names, it prepares nothing.

**OpenGL** comes after Vulkan holds, as a step of its own: its first Waveform start stands for half a minute ([side
defects](../SideDefects.md)). A recipe is Vulkan's (its render pass is a list of Vulkan formats), but it names its
packs, by the pack's Vulkan code on either backend; the packs then go to `gl_shader_warm`, which exists. It needs
nothing more of the core.

## What the core gives

Goes into [step 7](../NativeCoreOneBuild.md) of the core's small changes:

1. **One door for every pipeline.** Some thirty places in the core make one, most of them outside the warm-up; each goes
   through one function, the mesh passes' too. It takes the recipe, its key, the time, and whether a frame waited for
   it. It also says who asked (window, twin, list). Once a pipeline, nothing in a frame that makes none: a shader is
   hashed once, when it is unpacked, because a transition builds its program anew at every run; keys already known are
   dropped in memory. A test over the source refuses `newGraphicsPipeline`, `newComputePipeline` and
   `vkCreate...Pipelines` outside the door's file.
2. **A recipe as bytes,** written and read back, the mesh kind included (all of `MeshPipelineState` with its stage
   limits, which has no recipe yet), with a key that is the same in every process and on every start: a hash over all of
   it, the shaders by the code the driver gets. Today's key of the shaders alone stays beside it, because it keeps two
   threads from compiling the same shaders at once.
3. **Compile these recipes,** without a content or a scene. In two places: in a process with nothing but a device, on a
   card with a single queue too; and on the compile
   threads of a running app, so that the next transition is ready while the photo before it stands ([finding
   3](../../Audits/Code_Audit_Native_Core_2026-12-24.md#3-the-start-of-a-transition)). Each answers: made, skipped,
   failed, how long, why. **The core finds its own built-in shaders by the same hash:** about fifty are in no pack,
   `mode.vert`, under nearly every mode, among them. **On a running app a list gives way:** its batches start only when
   no content's batch waits, never on the last free compile thread, can be dropped, and with a single compile thread
   there are none; with several displays one of them takes the list.
4. **Who asked.** The call that hands over a program carries a label (mode, preset or transition), and a content reports
   the keys it uses, not only those it made: a second preset with the same pipelines makes none and would never be
   named.
5. **How many compiles are in flight,** one new count for the process, those on the drawing thread included, so that the
   app can end without waiting for them. The rest of that is Python's (`core/process_end.py` learns to end with the true
   exit code, 0 included). Where the seconds go at the end today is measured first; the core's own teardown is not where
   they are.

6. **A salt for the proof,** a harness entry: a number that changes what the driver gets after the key is made. A salted
   pack has a hash no list knows, so the proof would prepare nothing; and the built-in shaders are in no pack.

With these, mesh pipelines are prepared like the others (step 7's first box).

### Where the core differs from these words

Built on 26 December as ABI 92, and changed by its audit as ABI 93; what Python calls is in
`rendering/native/pipelines.py`. All six are given. These are the places where the app's side must not go by the words
above:

- **A label belongs to the item, not to the call that hands over a program** (`CompositeItem.label`). A second preset
  often keeps the program that stands and only changes its settings, and a transition's fields go to the core before its
  program does; neither would have been named. It is set just before the settings, the fields or the program, and what
  the item draws with from then on is told under it, whoever made it.
- **Four can have asked, not three:** `job` is a field's pipeline, made on the job thread; no frame waits for it. What
  the OpenGL warmer links counts as `list`.
- **Notes are fetched** (`take_notes`), at the app's own quiet moments: the first pipeline of each key that each asker
  made, and each label's keys, each told once a process.
- **A shader is hashed at its first use,** once a process and by its code, not when it is unpacked: a program built anew
  at every transition costs a look-up.
- **An entry is its key, its bytes and its packs** (`Listed`), so a list of a hundred modes is never in memory as a
  whole, and the app decides what it reads. A pack too many does no harm. Bytes that are not the key's are refused, so a
  damaged file costs its entry and nothing else.
- **The code decides, not the recipe:** what is asked of the card is read from the shaders that were found. A recipe
  that says anything else of them is skipped, and so is one that no pipeline can be like.
- **A list on a running app has a ticket** and is asked how far it is; it calls nobody. When its window goes it is
  dropped, and says so: who still wants it gives it to the next window. What it compiles is kept by the driver alone,
  never in the core's own cache files.
- **A capability the core does not know is a skip** with its reason, never a try: a driver may crash on it. "Skipped"
  always means that no driver was asked, "failed" that one refused.

### What the first audit changed

The first design had the preparer play each mode on a hidden host "through the product's own route". Read against the
code by someone who did not write it (25 Dec), that asks for other pipelines than the saver does, in more ways than one
could list for good: what the card can do is learned only by a real window, the shading rate and the upscaler come from
the display manager, programs follow bar counts, card styles and a loaded picture, and most pipelines are made outside
the part it would have waited for. Each new mode would have brought its own exception. Noting what was really asked ends
the whole kind, needs less of the core, and serves the transitions besides. Kept from the audit too: no file of ours in
the preparer, no record of a start, the running saver's real name, one compile at a time, and who notices a forgetful
driver.

## As built

- **`core/shader_preparation/`** holds no graphics: `lists.py` (both lists and what is ready: the one owner of the
  files), `shader_index.py`, `labels.py`, `order.py`, `notes.py`. The files lie in `prepared`, in the folder of the
  core's own cache files, so a harness that gives the core another folder gets lists of its own: `noted.json`, and
  `ready-<program's file name>.json` for each program. Both programs may write at once; a lock of the system's keeps
  them apart and goes with a process that is killed.
- **Labels** are `visualizer/<mode>/<preset's name>`, `transition/<id>` and `photo`; what the display draws by itself
  has none, and goes first. The render bridge carries the Visualizer's, since the activation
  knows the preset and the route does not.
- **The notes are taken** (`rendering/quick/shader_notes.py`) at a Visualizer's first drawn frame, at a transition's end
  and at the end of the run. The interface only hands the work to the pool; a start that asked for nothing new writes
  nothing. What the app's own list already says is not repeated in the user's.
- **The one that chooses** is `rendering/quick/shaders_ahead.py`, one for the process: Settings tells it what is open
  (`prepare`) and that it closes (`rest`), and it has the app or a process compile. The app's own part is `helpings.py`,
  without Qt. A window's list calls nobody ([below](#where-the-core-differs-from-these-words)), so a helping that is out
  is asked for four times a second, on the pool, and only then. The files are read once an order and written once a
  helping: a change of helpings takes about 4 ms of Python, 13 at most (it was 40, and 116). Which Visualizers run, and
  whether a theme's preview lives, is `core/shader_preparation/running.py`; whoever draws one tells it, and nobody asks.
  The owner hears it for the whole process, also past Settings' own event loop: after Guided Setup's Finish & Run the
  same process runs the saver.
- **An instance is made where the first Qt Quick window is about to be** (`bootstrap.start_app_backend`), and no longer
  at every start: right before the engine and before a Studio's window. So Settings by itself has none, nor has the
  source question before the first run, and the preparer may work beside them; opening a Studio there ends it. **After
  that Studio is closed the app compiles for itself:** the core keeps the device of a closed window, and a kept device
  takes lists, drawing, at rest or closed (measured,
  `.artifacts/evidence/native_core/shader_preparation/20261226_after_a_studio`). What is left of "an instance and no
  window" is a saver whose displays could not be built. Theme Studio's preview starts its backend without the app's
  part: it takes no name, judges nothing and prepares nothing, for its lists' folder is not known yet when its instance
  is made.
- **Settings' part** is `ui/settings_preparation.py`, one a dialog, attached by whoever opens Settings for a user (its
  own launch, the launch without sources, the saver's session), so a dialog of a tool or a test prepares nothing. It
  begins when the window's opening has ended. What is open now is the chosen mode, or the one whose page the user
  opened, with its preset; modes that are turned off are left out, and all of them while Visualizers are off. The strip
  is `ui/widgets/shader_strip.py`, drawn in the mode buttons' surface, outline and cast so that it reads on clear glass,
  36 pixels high and level with the window's buttons. It is as wide as its longest line and its longest button from the
  start, and its bar keeps its width in a state without a button. What reading the order costs has its lines in the
  settings' cost contracts. The setting is `ui.prepare_visualizers` (`core/settings/prepare_ahead.py`): Settings' own,
  not a leaf of the Visualizer section, since no saver reads it.
- **The battery** is `core/power_source.py`: Windows' power setting message and UPower on Linux, each by the mechanism
  that already told the display's power; told, never asked for. Held back from the start, it is only counted once how
  much is left (`--count`, or the app's lists without a helping), so that the strip says it waits and does not stand
  there when all is ready. That count makes a Vulkan device for a moment where Settings runs by itself.
- **The card's line** is said by the Visualizer's owner (`_say_what_is_prepared`), at the presentations it has anyway:
  an activation whose renderer has drawn nothing for a second while the core still counts pipelines to be made
  (`warm_pending` of `build_units`). It ends with the first drawn frame, and a park takes it away; a wait for anything
  else is not said. `rendering/quick/qml/VisualizerPreparingNotice.qml` draws it and exists only from its fade in to its
  fade out. The first way had a card inside the card: too heavy, and its shadow made a light card dip darker during the
  fade. In a hidden saver with shaders new to the driver, Extruded Bubble said it at the start and after a preset
  switch, and drew after 2.6 and 4.4 seconds
  (`.artifacts/evidence/visualizers/shared/preparing_on_the_card/20261226_card`, with the pictures).
- **The name's lock** is `holding.py`, a file beside the lists, `running-<program>.lock`. The preparer listens before it
  takes the name, and the app calls before it takes it. A preparer that was only starting misses that call and may have
  the name first; the app then calls once more, and that one reaches it.
- **What the app compiled for itself** is ready for its next start like anything a list compiled, and is marked with it.
- **An app that draws on two different cards** neither judges nor prepares: no note says which card it was
  made on, and no ticket which window took it. That is what the core would have to give (a device in both).
- **The preparer** is `rendering/native/prepare_shaders.py` (the process) around `preparer.py` (what it does, without
  graphics): `--prepare-shaders [--program NAME] [--order JSON]`, or `python -m rendering.native.prepare_shaders` from
  source. The order comes from whoever starts it, since it reads no settings. It writes the key it is about to compile
  into a small file, `begun-<program>.json`, and what is ready after each compile above 100 ms, shorter ones in dozens.
  A mark has the time the compile took here; one it did not need (the driver had it) gets the list's, so that a later
  loss is still noticed. A recipe the driver refuses is left out after the second run that refused it; three refused in
  a row are a lost device or no memory, end the run, and are held against none of them. The user's list names the card
  each program draws on; on another card it prepares nothing.
- **A file that is there and cannot be read,** or that a newer app wrote, stays as it is: nothing is written then. Only
  one that is absent, damaged or of an earlier form counts as empty.
- **It is told to end** (`ending.py`) by a connection to a local socket whose name goes by the folder of the lists; the
  connection is the whole message, and it breaks when the process is gone, which the app waits for: before its own
  Vulkan instance (`start_quick_backend(before_instance=...)`), for the reason [below](#two-of-one-name). Measured with
  the driver in mid-compile, three times: gone after 140 to 170 ms, and the app had the store with everything the
  preparer had finished. With no preparer there the call comes back at once. So one preparer runs at a time, whichever
  program it is for, and nothing is left to clear: the name is a pipe on Windows and an abstract socket on Linux, and
  both go with the process. An end that was asked for is not held against the compile it broke off. A kill is, so
  Settings asks before it lets the process go. The preparer is gone within a third of a second even where it cannot
  write that down (another process has the lists, a full disk), and the app's start waits a second at most, whatever
  stands there; on Linux only a process of the same user counts.
- **The app's end** (26 December, measured with Concrete Rain and shaders the driver had never seen, the saver told to
  end 4 to 6 seconds after its start): with one to three pipelines still being compiled, the process was gone 0.5 to 0.8
  seconds after the app had returned, and 0.2 seconds after a program with nothing but a hidden host had. So nothing
  waits for a compile today: the window's device rests and is not destroyed, and the process's end stops its threads.
  What was left was the driver being unloaded under such a thread (R-314 ended that way once). With a pipeline in
  flight, or one that waits for a compile thread, the process now ends itself after its last exit handler, with its true
  exit code (`bootstrap.leave_compiles_behind`, `core/process_end.py`, which takes 0 and 1 now).
- **The index** (`shader_index.json`, beside the packs) is written and checked by `tools/regen_qrc.py --shaders`.
- **The app's own list** (`shader_recipes.json`, beside them) is made by `tools/shader_recipes.py`: hidden savers
  (`d1_run.py --shader-session`) play each shipped preset and transition for two seconds after its last compile, with
  salted shaders, and their own notes become the list. It has a part for each Visualizer and one for all transitions,
  each with the fingerprint of its packs, programs and presets and of what all share (the core's source, the rest of
  `rendering/native`). A stale part is played again as a whole and replaces what it had asked for; the others stay.
  `--check` refuses a stale list without graphics. All of it: 311 things to play in 11 runs, about 36 minutes by the
  tool's own guess (`--plan`). The list itself is not made yet, so nothing is prepared ahead before the lead's run.

### Two of one name

26 December, NVIDIA on Windows, five pipelines new to the driver for each line, under a program name nobody else had
(`.artifacts/evidence/native_core/shader_preparation/20261226_two_of_a_name`). The driver keeps a program's compiles in
a file of that name, and **one running process holds that file, from its Vulkan instance to the instance's end**. A
second one of the name that runs beside it gets another file, reads only that and writes only that.

| Who compiled them | The next program of the name, alone |
| --- | --- |
| A preparer alone | ready: 7 to 21 ms instead of 580 to 1,230 |
| A preparer beside a program of its name that has an instance, with or without a device | **not ready**, every one |
| The same, after that program has let its instance go | ready |
| A preparer that was there first, the program second | ready; but the program itself had the other file meanwhile |
| The running program itself, by the core's preparer opened in it | ready |

So a preparer **beside an open Dashboard or saver of its own name compiles for nobody**, and that is where Settings
would start it. Decided from this: [who compiles, who judges](#how-it-works). A driver that falls in the app's own
compiling takes the app with it; the key is left out after the second time, as in the preparer, and a dozen that were
out together go one by one after the first.

Other makers' drivers and Linux are not measured, as [above](#what-was-measured-first).

## For a release

The list goes stale with every change of a pack, a preset, the core's source or `rendering/native`, so it is made last,
when all of that is merged. `PY` is the repository's Python; what draws or measures goes through `tools/run_turn.py`.

1. `PY tools/regen_qrc.py --shaders --check`: the packs and `shader_index.json` are this source's. No graphics.
2. `PY tools/shader_recipes.py --plan`: what would be played, in how many runs and minutes. The whole list is 311 things
   in 11 runs, some 36 minutes by the tool's own guess; it has never been run whole. Afterwards only the parts that
   changed are played, but the core's source, its shaders and the shared files of `rendering/native` are everybody's: a
   change there makes all of it stale.
3. `PY tools/run_turn.py --alone --what "shader recipes" -- PY tools/shader_recipes.py`, on an idle machine with its
   displays on, in the background. Nothing is shown and no sound device opened. Each part is written when it is done, so
   a run that breaks off costs the part it was at, and the same line goes on from there. Any monitor will do
   ([proof](#proof)).
4. `PY tools/shader_recipes.py --check`: two seconds, without graphics; exit 1 with the reasons if the list is not this
   build's.
5. The proof on the list that ships, with the control, at a size it was not made at:
   `PY tools/run_turn.py --what "shader proof" -- PY tools/shader_preparation_proof.py --show concrete_rain=1 --show
   extruded_bubble=1 --show "transitions=Exploding Tiles" --as-display 1920x1080@100 --control`. Half a minute for each
   thing shown, and twice the time the whole list takes to compile (161 pipelines: 50 seconds).
6. Commit `rendering/quick/qml/shaders/shader_recipes.json`. **That is the list that goes into the package,** with
   `shader_index.json` beside it; both products and both systems take that whole folder already
   (`--include-data-dir=rendering/quick/qml`, `tools/build_layout.ps1`), so there is nothing to add. The user's list
   never goes in.
7. With the first list: the build asks `--check` itself, beside the resource packs' own check
   (`ensure_selected_qrc_current` in `tools/build_runner.py`), and refuses a stale one. Not built: before there is a
   list it would refuse every build.
8. Once with the first frozen build: both files lie in the package, and after one start of each product `prepared` has
   `ready-SRPSS_Screensaver.exe.json` and `ready-SRPSS_Dashboard.exe.json`. Another name there means that Settings
   prepares for a program nobody runs.

Without a list, or with a stale one, nothing breaks: what is missing compiles when it is needed, as it always has, and
the user's own list has it from then on.

### Another card, an old driver

This is what the code does; only the NVIDIA card here has been seen doing it.

- **No compile is shipped, only what to compile.** Another card or driver compiles the same list for itself, at its own
  speed; the times in the list are this machine's, and the bar needs only their ratio.
- **A card that lacks something** (mesh shaders, a shading rate, so many samples): the core reads the need from the
  shaders and does not ask the driver. The entry is skipped with its reason, and not looked at again under that driver
  and card. The app draws another way there; those pipelines are not on the list that ships. They take their full time
  once, go into the user's list, and are prepared after the next driver update.
- **A driver that refuses a recipe** is asked once more in the next run, then no more; three refusals in a row end the
  run. One that falls twice at the same recipe is never given it again.
- **A driver that keeps nothing** is found out after two rounds, and nothing is prepared for it.
- **An update of the driver, another card, another Qt:** nothing counts as ready, and all of it is prepared again the
  next time Settings is open.
- **On OpenGL** nothing is prepared.

### On disk, and what clears it

26 December, the first presets of all ten Visualizers and two transitions, 161 pipelines
(`.artifacts/evidence/native_core/shader_preparation/20261226_first_presets_other_size`):

| What | Size | What clears it |
| --- | --- | --- |
| The app's list, in the package | 147 KB, 0.9 KB a pipeline | the next version brings its own |
| `shader_index.json`, in the package | 74 KB | the same |
| `prepared/noted.json`, the user's list | 0.9 KB a pipeline; 7 to 47 KB for one Visualizer where no list ships | an entry falls out when this build no longer has its shader |
| `prepared/ready-<program>.json` | 16 KB, 0.1 KB a pipeline, for each program | starts anew under another driver, card, Qt or form; what is on no list falls out |
| Beside them: `begun-...`, the locks | under 1 KB | stay |
| The driver's store | 10 MB, 62 KB a pipeline, for each program's name | the driver |

- `prepared` lies in the folder of the core's cache files, on Windows
  `%LOCALAPPDATA%\ShittyRandomPhotoScreenSaver\SRPSS\cache\qtpipelinecache-...`. The core's own files there are older
  than this and hold no list's compiles: 0.5 to 5.5 MB after one Visualizer, 88 MB on the lead's machine, each with its
  limit (64 MB, the job service's 32).
- **We clear nothing of the driver's.** NVIDIA's lies in `%LOCALAPPDATA%\NVIDIA\GLCache`: up to 1 GB here, for all
  programs and every tool's run together. How much it keeps is the driver's own setting; at the limit it takes nothing
  new until the driver makes room ([26 Dec](../SideDefects.md)). If it is emptied, the app notices by the
  times at its next start, and prepares once more.
- **Uninstalling leaves the folder,** as it does the other caches, and Settings has no button for it. Deleting
  `prepared` by hand costs only the user's own entries, until they are drawn again.
- Each run of the proof leaves its 10 MB in the driver's store under a name of its own, and no program asks for them
  again.

## Steps

- [x] The core's six, with step 7, each with its control (ABI 92, in main since 26 December).
- [x] [What its audit
  asks](../NativeCoreOneBuild.md#step-7-mesh-pipelines-are-made-ahead-and-the-core-notes-and-remakes-its-pipelines) of
  the core before the first list is handed over (ABI 93, in main since 26 December).
- [~] The two lists and their one owner ([how](#as-built)): read, joined, written, a changed head, an entry without its
  shader, a wrong mark. An index from a shader's hash to its pack, made where the packs are baked; what is in no pack
  the core finds itself. No graphics in its tests.
- [~] The tool that makes the app's list ([how](#as-built)). It says beforehand how many runs and minutes; by default
  only the parts that changed. The lead runs it before a release.
- [ ] The release build asks it (`--check`), once the first list is in ([where](#for-a-release)).
- [~] The preparer ([how](#as-built)), started by hand first, killed at random moments and started again.
- [~] The saver's call that ends it, and the app's end that waits for nothing ([how](#as-built)).
- [~] [The proof](#proof): three Visualizers and one transition, then every mode's first preset at another size and
      scale.
- [ ] The whole list, made and proved [for a release](#for-a-release). The lead's.
- [~] Who compiles and who judges ([how](#as-built)), with the audit's eleven points on the first part. Its
  [first proof](#proof) did not hold, so nothing is compiled while a Visualizer runs; beside Settings it holds.
- [~] The strip in Settings and in Guided Setup, and the one setting ([how](#as-built)).
- [~] The saver's line and bar on the card ([how](#as-built)).
- [x] The next transition's recipes during the photo before it: [not built](#left-out-on-purpose).
- [ ] OpenGL.
- [ ] An audit by someone who did not build it, before the merge.

## Proof

- **Nothing is asked for that was not ready.** Shaders no driver has seen (the door's salt, one number for the preparer
  and the saver, and empty cache folders), the preparer, then every mode's first preset in the saver's own window at
  another size, scale and display: the door counts how many pipelines took their full time, twins too, and it is none.
  This is the proof that matters. Control: one entry taken out of the list gives exactly one.
  - *First part, 26 December: it holds* (`tools/shader_preparation_proof.py`,
    `.artifacts/evidence/native_core/shader_preparation/20261226_first_proof`). The list was made in the Visualizers'
    card, the savers showed them over the whole display, 15 seconds each. 94 pipelines were prepared in 18 seconds, one
    after the other.

    | Shown | Asked for | In the list, s | Took, s | Longest, ms | In full | Not in the list |
    | --- | --- | --- | --- | --- | --- | --- |
    | Extruded Bubble, Night Water | 52 | 6.5 | 0.3 | 30 | 0 | 0 |
    | Waveform, Rain Slick | 52 | 12.4 | 0.4 | 25 | 0 | 0 |
    | Spectrum, Organs | 8 | 0.4 | 0.0 | 5 | 0 | 0 |
    | Exploding Tiles | 18 | 0.4 | 0.1 | 26 | 0 | 0 |
    | Control: Night Water without its longest | 52 | 6.5 | 1.2 | 963 | 1, that one | 0 |

    The first try did not hold, and showed [two of one name](#two-of-one-name): another tool's Python ran beside it. The
    proof runs under a name of its own since.
  - *Every mode's first preset at another size and scale, 26 December: it holds, and **a list made at one size and scale
    serves another.*** The list of 161 was made in the Visualizers' card on a 3840 x 2160 display at 150%; the savers
    showed each over the whole of a 1920 x 1080 one at 100% (`--as-display`: the saver takes its display for a smaller
    one, and its window is that size). Prepared in 49 seconds
    (`.artifacts/evidence/native_core/shader_preparation/20261226_first_presets_other_size`).

    | Shown | Asked for | In the list, s | Took, s | Longest, ms | In full | Not in the list |
    | --- | --- | --- | --- | --- | --- | --- |
    | Spectrum, Organs | 8 | 0.4 | 0.0 | 6 | 0 | 0 |
    | Oscilloscope, Phosphor | 14 | 0.2 | 0.0 | 6 | 0 | 0 |
    | Bubble, Deep Sea Abyss | 13 | 0.5 | 0.0 | 7 | 0 | 0 |
    | Spline Curve, Deep Blue | 8 | 0.2 | 0.0 | 7 | 0 | 0 |
    | Voxel Sphere, Mirror Ball | 12 | 0.5 | 0.0 | 7 | 0 | 0 |
    | Extruded Spectrum, Silver Shine | 13 | 0.3 | 0.1 | 26 | 0 | 0 |
    | Neon Lake, Cloud Haven | 31 | 9.5 | 0.5 | 63 | 0 | 0 |
    | Extruded Bubble, Night Water | 52 | 6.4 | 0.3 | 23 | 0 | 0 |
    | Waveform, Night Drive | 52 | 12.2 | 0.6 | 34 | 0 | 0 |
    | Concrete Rain, Amber Night | 36 | 18.7 | 0.7 | 94 | 0 | 0 |
    | Exploding Tiles | 18 | 0.4 | 0.1 | 35 | 0 | 0 |

    No entry differs: a size is a number the shaders are given, and no pipeline is made for one. Not shown: a real
    second monitor.
  - *The running app compiles for itself beside its Settings, 26 December: it holds* (the same tool with `--beside`,
    `.artifacts/evidence/native_core/shader_preparation/20261226_beside_settings`). Settings is open over a hidden saver
    that shows Spectrum's Organs over the whole display, parked, while 161 pipelines new to the driver compile. Every
    page is shown and scrolled, twice without the compile and once with it; the interface thread's silences, in ms:

    | | 99 of 100 within | Longest | Above 33 |
    | --- | --- | --- | --- |
    | Without, two walks | 13.4 | 79.2 (Guided Setup's page) | 2 |
    | While it compiles | 14.8 | 45.0 (the same page) | 1 |

    No page is silent for longer than 33 ms that is not so by itself.
    - *Settings closes in the middle of it:* the Visualizer's first frame comes after 71 ms (148 without), and the hole
      while its session is renewed is the same (284 and 295 ms). Of its first five seconds' frames 16 are late (5
      without), nearly all of the difference within the first 0.6 seconds and none above 27 ms: until what was in flight
      had ended, after 0.7 seconds. **That can be two pipelines, for as long as they take:** the longest of this list is
      one of Concrete Rain's, 4.7 seconds.
    - *A second program of the name* beside it neither judged nor prepared, and left the marks alone.
    - *Again once Settings gives the orders itself* (`20261226_settings_itself`): 13.0 and 13.5 ms, the longest 83.4
      without and 26.5 with it, nothing above 33 ms only with it; the first frame after the close 139 and 74 ms.
  - *The running app compiles while a Visualizer plays, 26 December: it did not hold,* and is not done since.
    (`.artifacts/evidence/native_core/shader_preparation/20261226_running_app`.) Two runs: a hidden saver shows
    Spectrum's Organs over the whole display, 15 seconds without and then some 41 seconds while it compiles a list of
    161 pipelines.
    - What it is for holds: Night Water, Amber Night and Exploding Tiles, each in a new saver after the first run, had
      nothing in full and nothing that was not listed (6.4, 18.7 and 0.4 s in the list; 0.4, 0.4 and 0.1 s taken).
    - **The frames do not:** a frame counts as late above one and a half times the usual gap.

      | Run | Late without | Longest without, ms | Late while it compiles | Longest, ms | 99 of 100 within, ms |
      | --- | --- | --- | --- | --- | --- |
      | 1 | 0 of 1350 | 13.8 | 83 of 3589 | 63.3 | 12.8, then 23.1 |
      | 2 | 0 of 1349 | 16.2 | 80 of 3709 | 64.1 | 13.0, then 22.4 |

      In run 2, 29 of the 80 lie within 20 ms of the moment one helping is counted and the next handed over, 17 of the
      23 above 30 ms among them; chance would put some five there. The other 51 lie elsewhere, 6 of them above 30 ms. In
      most late ones it is the Visualizer's own next step that comes late, not the drawing. The Python of a change of
      helpings took up to 116 ms; that is mended. The core's `submit` takes 0.2 ms at most.
    - **It is not the compile threads' priority, so they keep the usual one** (26 December,
      `.artifacts/evidence/native_core/shader_preparation/20261226_priority`). Four runs one after the other, no other
      run beside them: the same saver, 15 seconds without, then the same list with its three compile threads at
      the usual or at the lowest priority.

      | Run | Priority | Late without | Late while it compiles | Longest, ms | 99 of 100 within, ms | List, s |
      | --- | --- | --- | --- | --- | --- | --- |
      | 1 | usual | 0 of 1350 | 68 of 3451 | 72.0 | 13.5, then 23.0 | 39.1 |
      | 2 | lowest | 0 of 1350 | 68 of 3141 | 62.1 | 13.4, then 25.6 | 35.7 |
      | 3 | lowest | 1 of 1350 | 68 of 3106 | 59.2 | 13.6, then 27.6 | 35.3 |
      | 4 | usual | 0 of 1351 | 85 of 3119 | 58.5 | 13.2, then 28.0 | 35.5 |

      Two runs of one priority lie as far apart as the two priorities. The processor is not what is short: the three
      threads together used about one of its 24. A low thread that holds a lock of the driver did not show either, but
      there is nothing to win by the risk. On Linux it could not be taken back: a program without rights may lower a
      thread and never raise it, so a pipeline somebody begins to wait for would stay slow. What makes the frames late
      is not found; it does not press, for the app does not compile beside a playing Visualizer.
- **The app's list is not stale:** every shader it names exists, every shipped mode and transition is in it. A changed
  preset or a pass's state alters a pipeline without touching a pack, so the list also stores a fingerprint of the
  packs, the core with its built-in shaders, `rendering/native` and the presets, and the release step refuses another.
  No graphics, so it runs with every change of a pack.
- **Killed in mid-compile** and started again: it goes on, and repeats at most the compile that was in flight.
- **A cold start** of every mode with and without preparation: time to the first picture, beside a warm start.
- **The saver starts while it compiles:** no frame of the saver is later than without it.
- **The strip and the line** as pictures in a light and a dark theme, and at the narrowest Settings window.

*Before it is sent off* (the lead's gate, run again when the core's build is in): the cold runs salt the shaders and
never touch the driver's own store or the user's cache. The likeliest waste is polishing the strip before the first
proof holds.

## Left out on purpose

- **No large file of our own between processes.** The first idea wrote one at the end and every few minutes. The
  driver's store carries everything, so nothing large is written; the file the core keeps today stays as it is.
- **Nothing is prepared while the saver plays:** the pictures come first.
- **The next transition's recipes during the photo before it** (planned as a step, given up by the lead on 26 Dec): with
  the lists ready it gains almost nothing, and it would compile beside a playing Visualizer, which makes its frames late
  ([proof](#proof)).
- **The upscalers' own features and Qt Quick's own pipelines** are not ours to note; both keep their own.
- **No shipped compiles.** They fit one driver and one card.
- **The saver does not prepare for the Dashboard, nor the other way round.** Whoever uses both opens both Settings. An
  open Dashboard could start the preparer of a saver that lies beside it: its name is free then. But the saver is
  installed as one packed `.scr`, and only its unpacked program has the right name, so somebody would have to unpack it.
