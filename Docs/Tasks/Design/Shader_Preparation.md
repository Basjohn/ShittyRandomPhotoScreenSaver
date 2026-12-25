# Shaders prepare themselves ahead

## Summary

The lead's design (25 Dec 2026) for the box of that name in [QoL](../QoL.md): a small process of the app's own compiles
the Visualizers' shaders before anyone waits for them, quietly while Settings is open, and the saver says what it waits
for when it must. Not started. It is built after the core's one build, which carries the four things it needs of the
core. The next public release waits for it.

## Index

- [What the operator asked for](#what-the-operator-asked-for)
- [What was measured first](#what-was-measured-first)
- [How it works](#how-it-works)
- [What the core gives](#what-the-core-gives)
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
- **It belongs to the program's file name with its ending.** An update of the app keeps it. The saver
  (`SRPSS_Screensaver.scr`) and the Dashboard (`SRPSS_Dashboard.exe`) each have their own, and what a tool compiled
  under `python.exe` helps neither.
- **Not measured:** other makers' drivers, Linux, and a driver whose store is switched off (the switch NVIDIA documents
  for Linux does nothing on Windows).

## How it works

**One preparer, a process of its own.** The app's own executable behind a flag (`--prepare-shaders`), as the Studio's
clip worker and the theme preview already are. It draws nothing anyone sees: it opens the hidden host the captures use,
binds one mode and preset after another through the product's own route with the user's own settings, and waits until
the core's compile threads are done with it. So it asks for exactly the pipelines the saver will ask for, and no second
list of shaders can go stale. **Its process has the file name of the program it prepares for,** or it prepares nothing:
it is started the way that program is, never through a helper of another name, and each product prepares for itself. The
saver is one file that unpacks itself, so the name that counts is the unpacked program's; the first test in a frozen
build reads both names. It runs at below-normal priority, opens no sound, reads no music, writes no setting, and is
bound to its parent's life (`worker_lifetime.WorkerTree`).

**It may be killed at any moment.** That is how it stops: Settings closes, Pause is pressed, the saver starts. Nobody
waits for a compile.

**What is ready is a small list,** beside the shader file in the cache folder and never in the settings: for each
pipeline its key and how long its compile took; at its head the driver, the card and the core's version. A changed head
empties it. It is written whole through a temporary file after each preset, some kilobytes. It serves three things: what
is still to do, how long that will take, and noticing a driver that keeps nothing.

**A driver that keeps nothing is noticed, not assumed.** If a pipeline on the list takes its full time again, the entry
was wrong. If that happens to most of a preset, this driver does not keep compiles: the preparer stops, says so in the
log once, and does not start again for this driver version.

**Order.** With Settings open: the open mode's other presets, then the modes in the cycle, then the rest. A mode the
user turned off is left out. At the saver's start: only the chosen mode and preset, in the saver itself as today.

**The saver goes first.** At its start it tells a running preparer to end, through a named local socket: one attempt, an
answer at once when nobody listens, no poll and no timer.

**What is seen.**

- *Settings:* a thin strip at the window's foot in the theme's own colours, "Preparing Visualizers", a bar, Pause. It
  goes when all is ready, comes back only when something is new, and never covers or moves a control. The last page of
  Guided Setup shows the same strip. On battery it is paused and says so.
- *The saver:* if the chosen Visualizer takes longer than about a second, its card shows one line, "Preparing Concrete
  Rain", and a thin bar. Wallpaper, widgets and transitions never wait for it.
- The bar counts expected time from the list, not pipelines, so it does not stand still at the heavy ones. With no time
  known yet it uses the times that ship with the app, measured once on the build machine; only their ratio matters.

**Settings.** One choice, "Prepare Visualizers ahead", on by default, on the Visualizers' own page. Pause is of the
session and is not stored. Both follow [Settings architecture](../../Architecture/Settings_Architecture.md).

**Linux** gets the same process and the same list; the lifetime binding there is the parent's death signal. OpenGL keeps
its own program cache and is left alone: the preparer does not start on it.

## What the core gives

Goes into the core's one build ([step 7](../NativeCoreOneBuild.md)):

1. **A key for each pipeline that is the same in every process and on every start:** a hash (not Qt's seeded one) over
   its shaders and all of its state, the render pass's format and the binding layout included, as the recipe already
   holds them. Today's key covers the shaders alone and serves one process.
2. **A report of the bound content's pipelines:** key, state and compile time of each, read when a preset is done and by
   the saver's bar. Nothing is measured in a frame that is not measured today.
3. **Prepare only:** a content told so makes no pipeline on the render thread and allocates no target larger than it
   needs; it is done when its last compile is.
4. **Leaving does not wait for a compile.** Today the app's end waits for the ones in flight, seconds each. When the
   process ends, the service says which are still in flight and lets go of them; the process then ends itself after its
   last write, without unloading the driver (`core/process_end.py`, the way R-314 showed). A window that closes while
   the app goes on is unchanged: its device rests.

With these, mesh pipelines are prepared like the others (step 7's first box).

## Steps

- [ ] The core's four, in the one build, each with its control.
- [ ] The list and its owner: read, written, emptied by a changed head, with the noticing of a driver that keeps
  nothing. No graphics in its tests.
- [ ] The preparer, started by hand first: every shipped preset, killed at random moments and started again.
- [ ] The saver's call that ends it, and the app's end that waits for nothing.
- [ ] The strip in Settings and in Guided Setup, and the one setting.
- [ ] The saver's line and bar on the card.
- [ ] An audit by someone who did not build it, before the merge.

## Proof

- **The same pipelines:** the keys the preparer makes for a preset are the keys the saver's window asks for, for every
  shipped preset, at another size, scale and display than the preparer's. This is the proof that matters; without it a
  prepared mode may still compile. Control: one state changed in the preparer turns it red.
- **Killed in mid-compile** and started again: it goes on, and repeats at most the compiles that were in flight.
- **A cold start** of every mode with shaders no driver has seen (`tools/pack_salt.py`), with and without preparation:
  time to the first picture, before and after.
- **The saver starts while it compiles:** no frame of the saver is later than without it.
- **The strip and the line** as pictures in a light and a dark theme, and at the narrowest Settings window.

*Before it is sent off* (the lead's gate, run again when the core's build is in): the cold runs salt the shaders and
never touch the driver's own store or the user's cache. The likeliest waste is polishing the strip before the first
proof holds.

## Left out on purpose

- **No large file of our own between processes.** The first idea wrote one at the end and every few minutes. The
  driver's store carries everything, so nothing large is written; the file the core keeps today stays as it is.
- **No preparing while the saver plays,** other modes included: the pictures come first.
- **No shipped compiles.** They fit one driver and one card.
- **The saver does not prepare for the Dashboard, nor the other way round.** Whoever uses both opens both Settings.
