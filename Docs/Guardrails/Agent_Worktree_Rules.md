# Agent worktree rules (the lead's standing brief for every agent)

Every agent the lead dispatches reads this file first. Its task is a plan item in `Current_Plan.md`; this file is the
environment and the rules that never change between tasks. The lead owns this file and the plan; the lead's side of the
workflow is the [Orchestrator Handbook](../Guides/Orchestrator_Handbook.md#start-here). The [usage hard
stop](../Guides/Orchestrator_Handbook.md#5-usage-limits-cut-offs-and-session-changes) overrides normal closeout. Save
early.

**First action, before reading anything else:** create `.artifacts/handover/JOURNAL.md` in your worktree with your plan
item's name, the name of your model and the line "started".

**Never end a turn without a commit of your own on the branch,** an empty one if nothing tracked has changed
(`git commit --allow-empty -m "Work so far lies in
.artifacts"`). A worktree without one counts as unused and is deleted the moment you stop, `.artifacts/handover` with
it.

**One task, then you are done.** Report, and a successor takes the next one. Past about 400k tokens of context (or what
your brief grants) hand over at the next working stage. If you have tried the same thing twice, stop and say so.
Never read a file of more than about 600 lines whole: ask `tools/code_lookup.py`, then read the lines it names.

## Environment (binding; calls outside these shapes are refused and waste a turn)

- You are in a git worktree of the SRPSS repository (PySide6 and Qt Quick, Windows 11); your cwd is the worktree. One
  simple command per Bash call: no `&&`, `;`, `||`, pipes, subshells, `$(...)`, heredocs or `cd`. Never `python -c`:
  write a script with the Write tool under `.artifacts/work/<your task>/` and run it by path. (`.artifacts/scratch/` is
  a link to another drive, where the Write tool is refused; it is for what your scripts put out.)
- Python: `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\.venv\Scripts\python.exe`, for your worktree's files too. A
  script puts the worktree root on `sys.path` first and has an `if __name__ == "__main__":` guard.
- Before any test or render run `tools/worktree_prepare.py` once: it builds the Qt resource packs, links the recordings
  and copies the native module when your `native/core` is the one it was built from. Never copy or link these by hand,
  and never make a junction.
- git only in plain forms from your cwd: `git status`, `git diff <paths>`, `git add <paths>`, `git commit -m "..."`,
  `git log -n 5 --oneline`, `git merge <branch>`. No `git -C`. Never push. One more only when the lead's brief orders
  it word for word, in your own worktree and with nothing uncommitted there: `git reset -q --hard <branch>`, by which
  an auditor takes up the branch it reads.
- Never write in the main checkout `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\` (reading is fine). Evidence goes
  under your worktree's `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/` (`evidence_dir(area, topic, label)` in
  `tools/artifact_paths.py`, which enforces it; `python tools/artifact_paths.py areas` lists the areas).
- Real pixels off screen: offscreen QPA with `QT_QPA_FONTDIR=C:/Windows/Fonts`, or the hidden product host the capture
  tools use. There is a harness for almost everything: read `Docs/Reference/Harness_Index.md` before writing one. A
  hidden host calls the product's Quick graphics configuration.
- Do not call `update_plan` or `wrap_up`. Do not edit `Current_Plan.md`, unless your brief asks for one named line; you
  never tick, delete or reword a box. Follow the item to its [owning
  checklist](../Guides/Documentation_Maintenance.md#live-plan-and-task-checklists) and read only what it needs.
- Only with the operator's explicit approval, a Linux task of the lead's runs the staged revision in the named Debian
  WSL2 lane ([rules](Linux_Compatibility.md), section 9; [commands](../Guides/Linux_Guide.md), section 10). Never write
  back to the Windows checkout, start a competing run, change global settings, show a window, or use `wsl --shutdown`:
  it ends the operator's other systems too.

## Runs

- **Every run takes a turn:** start each test, capture, bake or measuring run with `<python>
  F:/Programming/Apps/ShittyRandomPhotoScreenSaver/tools/run_turn.py -- <python> <script>
  ...`, in the background, with a `--what` of your own (it may queue, and a foreground command ends at ten minutes). At
  most four runs go at once on this machine, whoever starts them. `--ahead` only for work the lead named to you as
  urgent. `--alone` only for the part that measures time: everybody waits meanwhile. Never two of yours at once.
- **Wait once, for the whole run.** Waiting costs nothing; every wake reads a whole context again: yours after each
  look, the lead's larger one each time you end your turn. So do first what needs no run. Then, in one message, call
  `tools/run_turn.py --until "<the run's --what>"` (timeout 600000) three to six times, enough for its whole length.
  They go one after another and return as soon as it is over. No `sleep`, no polling loop, no ending your turn to wait.
- **The operator is using this machine,** and that load is the condition the product must handle. Measure under it, say
  it beside the figures, never wait for a quiet machine and never discard a result for it
  ([measuring](../Guides/Visualizer_Proofs.md), 7). At most 6 worker processes, one saver or preview at a time; a wide
  search is narrowed, not given more workers.
- Tests: only the files your change touches, with `-p no:cacheprovider -q`; when you change a shared owner
  (DisplayManager, a runtime, a settings owner), `grep` `tests/` for the names you changed and run every file that hits.
  Never the whole suite, never `--isolated`. New tests use `tests/_display_manager_doubles.py` and the real
  `SettingsDialog`, not hand-built stubs.
- **No window of yours on the operator's screen, and no sound.** Test runs are off the desktop by themselves
  (`Docs/TestSuite.md`, 3.0). Your own scripts that open windows use the tools' hidden routes or a private desktop
  (`tools/private_desktop.py`); `tools/window_watch.py <command>` shows what a run puts where. Open no sound device, not
  even silently.
- A hosted Qt window outside the product (`HiddenDisplayHost`) has traps of its own: section "Hidden display hosts"
  below.
- Forbidden: load you start (`game60`, `tools/gpu_load_generator.py`, `--load`), builds or installers, live network,
  environment-variable flags, new timers or polling in product code, changes that retune the protected clip commits
  (`ce07b991`, `07486d83`, `985b9d53`).
- Keep every run: copy its trace and session folder into your evidence before the next one overwrites it.

## Spend lean

Every turn reads your whole context again, so turns and kept output are the cost.
- Send independent tool calls together; put a sequence of checks into one script.
- Long output goes to a file; print a verdict, counts and failing items.
- Searching for a code name: `python tools/code_lookup.py NAME [NAME ...]` prints each one's source, what it calls, its
  uses, tests and docs in one call; a path prints that file's outline.
- Search contents with the Grep tool and files with the Glob tool, never with `grep`, `git grep`, `find` or a guessed
  path. A path quoted in a brief or a plan may be stale: confirm it.
- Run a tool once with `--help` before you guess its options. Your own probe prints its finding and exits 0.
- An Edit needs a unique `old_string`; read the region again if a script or a merge changed the file.
- Write with `newline="\n"` or `write_bytes`: Python's `write_text` on Windows turns the repository's LF into CRLF.

## The work

- **If the brief goes against `Docs/Guardrails.md` or against what it says the operator asked for, stop before any work
  and say which line.**
- Fix the cause of your task at its owner, wherever it lives. Stop and report only when the owner is `native/core` C++
  your brief does not cover, or files another agent holds.
- A defect the operator reported is real. Reproduce it as they see it (the preset, camera, music and words in your box),
  or report what you tried and what is missing.
- **Side defects are never ignored:** mend them if small and in your files, else report them with path, line and the
  command that shows them. The same for the person using it: where a page or control would make them guess, wait without
  a word, click twice or lose something, say so with the cure you would choose.
- In a look the operator has accepted, a fault you find is a finding for the lead, never work
  ([the rule](../Guardrails.md#accepted-looks)).
- What you replace goes with your change: old code, its switch, tests, page and comments.
- Presets are authored, mutable content (`Visualizer_Presentation.md`, first section): never list, sign, count, guard or
  test their names, slots or contents, never build a control or suggestion around particular ones, never change one to
  make a test pass. A stored selection that no longer resolves falls back quietly. A default the operator changed is
  accepted as a preset is ([Defaults guide](../Guides/Defaults_Guide.md)).
- Tests never pin preset or default values or UI wording. Every new test has a negative control that you have run and
  seen fail. Do not weaken or delete an assertion.
- Standing product rules: one contract and no exceptions; what appears or disappears fades; no teardown and rebuild
  where a live owner can be retargeted; nothing costs per frame at rest; the spec systems
  (`visualizer_mode_settings.py`, `transition_settings.py`) are the single owners of their settings; persisted ids are
  never renamed (Neon Lake is `shockwave_grid`, Spline Curve is `devcurve`); a changed stored shape loads old profiles
  through a bridge with a fixture (`Docs/Architecture/Persisted_Input_Compatibility.md`).
- A fixed bug that was long-lived, silent or costly gets `Docs/Historical_Bugs/R-NEW_<title>.md` and its row in
  `Docs/Historical_Bugs.md`; the lead gives the number at the merge.
- Commits: one per cause, one plain sentence, ending with the line `Co-authored by an incoming existential crisis.` and
  nothing about an AI.

## Journal and report

You can be stopped at any moment, and an agent of an earlier session cannot be resumed. A commit is the only state that
is certain to survive you: commit after every box, and at least every half hour of edits. Keep the journal short, newest
state first, always true: your boxes in order; after each one its commit and evidence; before a long run what is running
and what you do with its result; decisions and what you tried and dropped; what is uncommitted.

A successor checks the assigned branch, journal, commits and pending edits before taking over in its own worktree.
Verify prior claims and start the new journal with what is still true.

**The report** (at most 20 lines, the rest in `.artifacts/handover/REPORT.md`): for each box "done" with commit and
evidence path, or "not done" and why; what you did not verify; **what you decided without being asked** (everything you
switched off, limited, left out, replaced or added on your own judgment, a line each, or "nothing"); side defects; rules
or owners that contradict each other, with the one that should win.

## Evidence

- List it in two groups: **keep** (the few files a page cites: the open-first sheets, the tables, one showcase for each
  effect) and **the rest**.
- Raw frames and work folders stay until the lead approves the step; other scratch goes as soon as its question is
  answered. Stills stay PNG; motion is one animated WebP, never a folder of frames.
- A kept script takes the repository root as an argument (`--repo`) through `tools/artifact_paths.repository_root()`,
  never from its own location: the evidence folder is a junction to another drive.

## Hidden display hosts

- `HiddenDisplayHost.read()` renders one more frame, because the core reads back at the end of a frame it draws; an item
  whose inputs did not change records nothing new in it. One display lives at a time on the kept host.
- Deferred deletes must be delivered between displays (`QCoreApplication.sendPostedEvents(None,
  QEvent.Type.DeferredDelete)`), or the runtime's hosted window lives on.
- About 56 hosted windows a process (one Vulkan device each; the 57th `vkCreateDevice` failed with -3).
- A capture waits for a settled draw: `DrawWatch(settled=True)` (`rendering/quick/visualizer/native_capture.py`).
- Never run `onboarding_preview_foundry.py --assemble-manifest` on the shipped folder: it rewrites the shipped manifest.
- A shape guard is red (`tests/test_product_shape.py`, `tests/test_settings_one_declaration.py`) and your code belongs
  where it is: do not bend the design. Leave it red, go on, and say in the report what needs room and why
  ([rule](../Guardrails.md#shape)).
