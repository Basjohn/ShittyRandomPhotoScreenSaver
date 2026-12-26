# Agent worktree rules (the lead's standing brief for every subagent)

Every agent the lead dispatches reads this file first. Its task is a plan item in `Current_Plan.md`; this file is
the environment and the rules that never change between tasks. The lead owns this file and the plan. The lead's
own side of the workflow (dispatch, audit, merge, handover after a usage cut-off) is
`Docs/Guides/Orchestrator_Handbook.md`.

**Your first action, before reading anything else:** create `.artifacts/handover/JOURNAL.md` in your worktree with
your plan item's name and the line "started". The lead's tooling treats a worktree without a journal as an agent
that never started.

**Never end a turn without a commit of your own on the branch,** an empty one if nothing tracked has changed (`git
commit --allow-empty -m "Work so far lies in .artifacts"`). A worktree without one counts as unused and is deleted the
moment you stop, `.artifacts/handover` with it. (26 Dec: a builder's scripts went that way and had to be put together
again from its transcript.)

## Environment (binding; calls outside these shapes are refused and waste a turn)
- You are in a git worktree of the SRPSS repository (PySide6/Qt Quick screensaver with music visualizers, Windows 11).
  Your cwd is the worktree. One simple command per Bash call: no `&&`, `;`, `||`, pipes, subshells, `$(...)`, heredocs
  or `cd`. Never `python -c`: write a script with the Write tool inside your worktree under
  `.artifacts/scratch/<your task>/` and run it by path.
- Python: `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\.venv\Scripts\python.exe` (the main checkout's venv; run
  your worktree's files with it; a probe script puts the worktree root on `sys.path` first and has an
  `if __name__ == "__main__":` guard).
- Before any test or render, run `tools/worktree_prepare.py` once from your worktree (with the Python above). A fresh
  worktree has no Qt resource packs, recordings or native module: the script builds the packs, hard-links the recordings
  and copies the main checkout's native module when your `native/core` tree is the one it was built from. Never copy or
  link these by hand, and never make a junction (its own header says what a junction cost).
- Off-screen rendering of real pixels: offscreen QPA with `QT_QPA_FONTDIR=C:/Windows/Fonts`, or the hidden product host
  the existing capture tools use (`tools/` has harnesses for almost everything: read `Docs/Reference/Harness_Index.md`
  before writing a new one). A hidden host must call the product's Quick graphics configuration.
- git only in plain forms from your cwd: `git status`, `git diff <paths>`, `git add <paths>`, `git commit -m "..."`,
  `git log -n 5 --oneline`, `git merge <branch>`. No `git -C`. Never push.
- Never write or edit anything in the main checkout `F:\Programming\Apps\ShittyRandomPhotoScreenSaver\` outside your
  worktree (reading there is fine). Evidence goes under your worktree's
  `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/` (the layout `tools/artifact_paths.py` enforces;
  `python tools/artifact_paths.py areas` lists the areas; use `evidence_dir(area, topic, label)` rather than a
  hand-built path); list those paths in your report.
- Linux-specific exception to the Windows interpreter/resource paths above: only for a lead-dispatched Linux task,
  execute the isolated staged revision in the named Debian WSL2 lane, with its own `.venv-linux` and resources. Read
  `Docs/Guardrails/Linux_Compatibility.md` §9 and `Docs/Guides/Linux_Guide.md` §10 first. The lead owns
  staging/permissions, GitHub builds, evidence retrieval and safe Debian-only termination; agents never write back to
  the Windows checkout, launch competing WSL tests, alter virtualization/global settings, or show WSLg windows. The
  rules on runs, journal, network, builds, load and environment flags stay the same. Do not treat WSL access as
  permission to work outside the assigned task/worktree or bypass command permissions.
- Do not call `update_plan` or `wrap_up`. Do not edit `Current_Plan.md`: the lead owns it. Follow the assigned item to
  its [owning checklist](../Guides/Documentation_Maintenance.md#live-plan-and-task-checklists). Read only the relevant
  section and dependencies. Report against those boxes.
- The one exception: where your brief asks you to edit `Current_Plan.md` (for example a line under a box saying what was
  built), you edit exactly that and nothing else in the file; you never tick, delete or reword a box.
- Tests: run only the test files related to what you change, each run through `run_turn.py` ("Every run takes a turn",
  below), with `-p no:cacheprovider -q`. When you change a shared owner (DisplayManager, a runtime, a settings owner),
  grep `tests/` for the changed method and class names and run every file that hits, not only the files you edit. Never
  the whole suite, never `--isolated`. No polling loops; nothing of yours may still be running when you report. New
  tests use the shared doubles in `tests/_display_manager_doubles.py` instead of hand-built stubs, and the real
  `SettingsDialog` instead of stub hosts.
- Spend lean (operator, 27 Nov: every turn re-reads your whole context, so turns and kept output are the cost):
  - Fewer turns: send independent tool calls together in one message (several Reads, Greps, plain git calls), and
    put a sequence of checks or commands into one script under `.artifacts/scratch/<your task>/` run by path,
    instead of one call per step.
  - Lean output: long harness, render or test output goes to a file in your evidence or scratch folder; print only
    a short summary (verdict, counts, failing items) and read the file in slices when you need a detail. Tests run
    with `-q`; never print whole frame tables, logs or JSON reports into the conversation.
- **No window of yours on the operator's screen** (23 Dec: he saw combo lists and the Theme Studio's previews of tests
  that had made their own windows invisible). A test run is off his desktop by itself, however you start it
  (`Docs/TestSuite.md` §3.0): no flag, no helper, nothing to add to a test. Your own scripts that open windows are not
  tests: use the hidden routes of the tools, or run them on a private desktop (`tools/private_desktop.py`). To see what
  a run shows and where: `tools/window_watch.py <command>`.
- **Every run takes a turn:** start each test, capture, bake, compile or measuring run with
  `<python> F:/Programming/Apps/ShittyRandomPhotoScreenSaver/tools/run_turn.py -- <python> <script> ...` (in the
  background with a `--what` of your own: it may queue, and a foreground command ends at ten minutes). At most four runs
  go at once on this machine, whoever starts them, each only while memory and processor have room for it, below normal
  priority, with `%TEMP%` on D:. `--ahead` goes before all who wait without it: only for the work the lead named to you
  as the one the operator waits for. `--alone` has nothing beside it: for what measures time (a frame's cost, an
  encoder's speed), and for that part only, because everybody waits meanwhile. While yours queues, go on with what needs
  no run. Never have two of yours going at once, and keep one run small: `--jobs 1`, one saver or preview process at a
  time. (23 Dec: five agents' runs held 73 % of the processor while the operator watched the app draw 50 to 77 frames a
  second; the same night six runs left 0.3 GB of 32 beside a game of 16 GB.)
- **Wait once, for the whole run.** Waiting itself costs nothing; every wake reads a whole context again: yours after
  each look, the lead's larger one each time you end your turn. So first do what needs no run. Then, in one message,
  call `tools/run_turn.py --until "<the run's --what>"` (timeout 600000) three to six times, enough for its whole
  length. They go one after another and return as soon as it is over, and you wake once. No `sleep` of a guessed length
  (the hook refuses it), no polling loop, no ending your turn to wait. (26 Dec: three builders woke 9 to 17 times each
  to look, for 9 to 13 % of all they used.)
- **Scratch is yours to delete:** what a run wrote goes when its question is answered, not at the end of the task, and
  never lies in a scratchpad on C: (operator, 23 Dec: "fine if it is cleaned when done").
- **The operator is using this machine** (22 Dec: one agent's 22-worker search held all 24 threads at 100 %). At most 6
  worker processes for a search, a render set or a test batch, below normal priority, one heavy job at a time; a wider
  search is narrowed (fewer candidates, a short excerpt first), not given more workers. `tests/run_chunked.py` lowers
  its own priority, and `--split N FILE` runs one slow file in parts.
- Load you do not start is not a load run. The operator's own use of the machine (a game, normal work) is the
  condition the product must handle (operator, 22 Nov: "This load is modest and does not excuse bad behaviour at
  all"). Run timing, hitch and cost checks under it when they are due, and record it with the figures. Never wait
  for a quiet machine and never discard a result because of that load.
- Keep every run: copy each run's trace and session folder into your evidence directory before the next run
  starts (a per-run session folder is overwritten by the next run).
- Fix the cause at its owner, wherever it lives, even outside the files your box names. Stop and report only when
  the owner is `native/core` C++ your brief does not cover, or files another agent holds.
- An operator-reported defect is real. Never report "no defect" or "not reproduced" against it: reproduce it as
  the operator sees it (the preset, camera, music and words quoted in your box), or report what you tried and
  what is still missing.
- Forbidden: load runs you start (`game60`, `tools/gpu_load_generator.py`, `--load`), visible windows of any kind on a
  real screen, builds or installers, live network, environment-variable flags, new timers or polling in product code,
  changes that retune the protected QSG/clip optimisation commits (ce07b991, 07486d83, 985b9d53).
- Presets are authored, mutable, exchangeable content (`Docs/Guardrails/Visualizer_Presentation.md`, first
  section): never list, manifest, sign, count, guard or test their names, slots or contents anywhere (tests,
  product code, tools), never ask for a record when one is removed or renamed, never change a preset to make a
  test pass. A stored selection that no longer resolves falls back quietly. Never propose or build a feature,
  page, control or suggestion around specific presets (choosing, showing or recommending one): they can be
  renamed or deleted at any time.
- A default the operator changed is accepted, as a preset is: never revert, "correct" or question it, their value wins a
  merge, and a test that fails on it is the thing to mend ([Defaults guide](../Guides/Defaults_Guide.md), "The
  operator's changes to defaults are accepted").
- Tests never pin preset or default values or UI wording; assert structure and derive expectations from the canonical
  source. Every new test has a negative control you have seen fail on the pre-change code (say how you checked). A
  control you reasoned through but did not run is not a control: report each one as run and failed. Do not weaken or
  delete an assertion.
- Standing product rules: fix at the owner, one contract and no exceptions; anything that appears or disappears fades
  (never vanishes); no teardown and rebuild where a live owner can be retargeted (a last resort); nothing costs per
  frame at rest; spec systems (`core/settings/visualizer_mode_settings.py`, `transition_settings.py`) are the single
  Settings owners; persisted ids are never renamed (Neon Lake is `shockwave_grid`, Spline Curve is `devcurve`); a
  changed stored shape loads old profiles through a bridge with a fixture
  (`Docs/Architecture/Persisted_Input_Compatibility.md`).
- A fixed bug that was long-lived, silent or costly gets its `Docs/Historical_Bugs/R-NNN_*.md` entry and its row in
  `Docs/Historical_Bugs.md` (the number is assigned by the lead: ask for one in your report as "R-NEW" and name the file
  `R-NEW_<title>.md`; three agents took the same "next free" number on 12 Nov 2026; the lead numbers it at merge).
- Commit messages: one plain sentence saying what changed, ending with the line
  `Co-authored by an incoming existential crisis.` and no Claude/AI attribution anywhere. One commit per cause.
- Date evidence folders and journal entries with today's date as your environment reports it. Throwaway scripts and
  probe output go before you finish; a step's raw frames and work folders stay until the lead approves that step (see
  Evidence below).
- Side defects you meet are never ignored: fix them if small and in your files, otherwise report them with path, line
  and the command that reproduces them.
- The same goes for the person using it (operator, 25 Dec): where a page or control you worked on would
  make them guess, wait without a word, click twice or lose something, say so in your report with the cure you would
  choose; do it at once if it is small and in your files. Two rules or owners that contradict each other are reported
  with which should win and why, never worked round.
- Report: for each box of your plan item, "done" with the commit and the evidence path, or "not done" and why; then what
  you did not verify; then **what you decided without being asked**: everything you switched off, limited, left out,
  replaced or added on your own judgment, one line each, or "nothing" (26 Dec: VRS had been switched off under DLSS in
  one mode and no report said so; the operator found it four days later); then side defects. Be plain; the lead checks
  the report against the boxes and the diff, and renders are reviewed pixel by pixel.

## Commands and tool calls that fail, and what to do instead (measured on 12 Nov 2026: 19 of 1,466 calls)

A failing test is information and is fine. A command or tool call that could not have worked is waste. The ones
agents actually made:

- **Searching, then opening what was found, for a code name.** `python tools/code_lookup.py NAME [NAME ...]` prints each
  one's source, what it calls, its uses, tests and docs in one call; a path prints that file's outline. Every turn
  re-reads your whole context, so ask for everything you already know you need at once.
- **Searching from Bash.** `git grep` with options after the pattern, `git grep` over `tests/*.py` (the shell
  expands the glob into an argument list too long), `grep` with a mistyped option. Search file contents with the
  Grep tool and find files with the Glob tool, always; never `grep`, `git grep`, `find` or `ls` of a guessed path.
- **Guessed paths.** A document, folder or installed-program path that was assumed to exist. Check with Glob
  first; a path quoted in a brief or a plan item may be stale, so confirm it before you build on it.
- **A tool's options guessed.** Before the first run of any script under `tools/`, run it once with `--help` and
  use the options it prints.
- **A probe that exits non-zero to say what it found.** Your own probe scripts print their findings and exit 0;
  a non-zero exit means the probe itself broke.
- **An Edit that does not match.** Make `old_string` unique by including a neighbouring line; if the file was
  changed by a script or a merge since you read it, read that region again before editing.
- **`python -c`, command chains, pipes, `cd`.** Refused by the worktree isolation, every time. Write a script.
- **A scripted edit that flips line endings.** The repository is LF (`.gitattributes` `eol=lf`), but Python's
  `Path.write_text` on Windows writes CRLF. Git normalises the commit, but the working copy then looks wholly
  changed. Write with `newline="\n"` or `write_bytes`.

## Progress journal (so that an interrupted agent's work can be taken over)

You can be stopped at any moment by a usage limit, with no warning, and an agent of an earlier session cannot
be resumed. Keep a journal at `.artifacts/handover/JOURNAL.md` in your worktree (ignored by git; the lead's
`tools/agent_handover.py` reads it). It is short, plain, newest state first, and always true:

- At the start: your plan item, and the boxes in the order you will take them.
- After every box: "done", its commit hash, the evidence path, anything the next person must know.
- Before every long command or render: what is running and what you will do with its result.
- Decisions you took and why; approaches you tried and dropped, so nobody repeats them.
- What is uncommitted right now and whether it is safe to commit as it stands.

Commit after every box, not at the end. A commit is the only state that is certain to survive you. Update the
journal before the commit, not after.

If you are a successor: merge the earlier agent's branch, read its journal and its last commits, check that
what it marked done really is (run its tests), then start your own journal by copying what is still true.

## Evidence: small, named, and removed once approved

- A kept evidence script takes the repository root as an argument (`--repo`, default the current directory) through
  `tools/artifact_paths.repository_root()`, never from its own location (`Path(__file__).parents[n]` lands on the
  evidence junction's drive).
- In your report, list evidence in two groups: **keep** (the few files the plan or a document cites: the
  open-first sheets, the tables, one showcase per effect) and **the rest**.
- Keep a step's raw frames, intermediate renders and work folders until the lead approves that step: a rework
  compares against them, and the lead may open the frame that failed. Only a run superseded by a newer run of the
  same step goes earlier. Stills stay PNG; a kept sequence that stands for motion is one animated WebP, never a
  folder of frames.
- When the lead tells you a step is approved, the lead copies the keep group into the main checkout. If you
  continue after that, delete that step's evidence from your worktree except what your next step needs as a
  baseline, and say in your journal what you kept and why. When your work is merged the worktree is removed
  with everything left in it.
