# Orchestrator handbook

## Start here

1. Check live [usage and stop rules](#5-usage-limits-cut-offs-and-session-changes) first. On a scheduled wake,
   verify that this checkout needs a lead and another lead isn't already running. A wake never grants fresh quota.
2. Read the main checkout's local `handoff.md` and [Current Plan](../../Current_Plan.md). Respect the operator's
   latest instructions. The plan owns priorities, the handoff owns recovery state and this handbook owns procedure.
   Use [Index](../../Index.md) and [Spec](../../Spec.md) to find the relevant contracts and proof guides.
3. **New session or after compaction:** reconcile ownership with `git status -sb`, `git worktree list`,
   `tools/agent_handover.py` (inventory only), active agents, branch tips and the relevant journals. Check
   uncommitted work before assigning it. If the handoff is missing, rebuild its essentials from those sources.
   Resume live work in place. Lost conversational context is no reason to dispatch a duplicate.
4. Choose independent, admitted work under the [roster](#1-roles-and-roster). Follow the
   [cycle](#3-the-cycle-step-by-step) and [audit](#4-audit-checklist-every-merge-significant-work-by-an-auditor-first)
   before [integration](#6-merging). Consult [limits](#7-hard-limits-the-lead-keeps) and [native work](#core-changes) as
   needed. Workers start with [worktree rules](../Guardrails/Agent_Worktree_Rules.md).

**Rolling handoff.** Keep `handoff.md` local, unshipped and in place. Never delete it on startup. At ownership changes,
integration, interruption and before compaction, refresh only what a successor needs. Record the roster authorisation,
scope and any end condition. Keep a short table of task, owner, branch or worktree, state and exact next step. Include
pending reviews, exclusive runs, protected edits, decisive evidence and commit IDs where useful, and any scheduled wake.
Remove spent instructions. Put lasting decisions in the owning page and detailed recovery in worker journals. The weekly
`WeekHighlights.md` also stays local.

## 1. Roles and roster

The lead sets acceptance criteria, coordinates shared files and measurements, judges pictures, reviews diffs,
integrates and pushes. It owns the plan, this handbook and the agent rules. It handles small fixes and decisions
without waiting for the operator where evidence can settle them.

| Authorisation | Active workers in addition to the lead |
|---|---|
| Normal | Up to two builders and one independent auditor. Alternate general assignments with side defects or user-facing improvements. |
| Elevated, explicitly requested by the operator | Up to four total. Open with four builders if ready, shift to three builders and one auditor as work arrives, or two of each to clear reviews. |

Keep a user-facing task moving where possible. Count auditors inside the elevated cap. Only the lead dispatches. Refill
a slot when useful work is ready. Never wait for an entire group or create a queue of unreviewed branches. A calendar
date or available quota alone grants no extra slots. Recheck authorisation on recovery. Usage stops override both
rosters.

Respect independent sessions' assignments, branches, journals and schedules. Coordinate shared files and run
only one heavy visualizer job at a time across sessions. Independent test improvement leaves each builder
responsible for proving its own changes.

**Pictures.** The lead owns delicate new looks and changes to accepted work alongside the operator unless
delegation is authorised. [Neon Nights and Serenity](../Tasks/Design/Neon_Nights_and_Serenity.md) may each have
a builder through review under either roster. The lead and a separate Visual Auditor judge the whole scene early,
then motion at idle and with quiet and loud music. Artistic approval and engineering proof are both required.

**Context.** One bounded task per agent. Name the functions and sections needed, aiming below 100k tokens of
reading. Send corrections only to the original builder of the unmerged work while it has room. At about 300k
give substantial corrections to a successor. At 400k close the current stage, checkpoint and hand over.
A sensitive or long task may have moderately more, about 500k, above all one that comes back to the lead for several
rounds (operator, 1 Jan). Its brief says so, and only where the task needs it. The reading limit stays: two builders
spent 400k on 90 and 53 calls by reading large files whole, so a brief names line ranges and when to begin editing.
A new task gets a fresh agent. If a builder repeats itself, reassess the cause and approach before another round.

**Decisions.** Settle testable questions locally. Record reasons for choices within scope. The operator reserves
release and upload decisions, product builds (except section 5), reactivity, cadence, GPU power limits,
exclusive audio device use and new rules.

**Auditors** inspect the actual diff, brief, operator's request, contracts and evidence independently, including
the lead's own significant changes. They do not implement the solution they judge. The Visual Auditor compares
the goal and best stored version cold, area by area at 3x, then checks findings on full-size crops and measurements.

<a id="which-model-takes-which-role"></a>

**Which model takes which role. This table is the only place that names one** (operator, 23 Dec). Everywhere else, in
plans, briefs, hooks, rules, code and notes, a role is named and never a model, a version or a provider. When a new
model comes out, only the last column changes.

| Role | What it needs | Today |
| --- | --- | --- |
| Lead | Extra High throughout, including integration and visual judgement | Claude Opus 5.6 |
| Core design | Extra High for unresolved audio, C++, ownership, lifetime or latency problems | Claude Opus 5.6 |
| Core implementation | High once the design is established | Claude Opus 5.6 |
| Visual builder | High for difficult rendering, Medium for established refinements | Claude Opus 5.6 |
| General builder | Medium for bounded implementation, side defects and cleanup | Claude Sonnet 5.6 |
| Auditor | Medium for ordinary branches, High for difficult behavioural checks | Claude Sonnet 5.6 |
| Visual Auditor | High, with the lead checking findings against the picture | Claude Sonnet 5.6 |
| Auditor of complex work | High for core architecture and unresolved high-risk correctness questions | Claude Opus 5.6 |
| One-time audit of the architecture | another strong model than the lead's, only when the operator asks | Claude Fable 5.2 |

- Use the table for new assignments. Report unavailable levels or models and any substitution honestly.
  A helper names its model in the first journal line. Change effort at the next assignment without interrupting work.
- A model of another provider can take any role once the operator says so; its first job is a small one that the lead
  checks in full.
- The one-time audit gets a fixed question and a brief that names the few documents it may edit, never product code; its
  decisions are written with their reasons, and the lead reviews and merges them.

### 1a. What we learnt about working

- Block out the whole scene first. Rejudge it after two rounds on one region. Compare each object and light
  against the reference, then the entire image. Isolate faults by switching layers off before changing them.
- Plan motion and 4K cost from the first draft. Use real music's load. Report ordinary and difficult cases together.
- Name the cause and what the fix prevents. Investigate red tests before attributing them to timing.
- Record defects immediately at the owner. Keep operator requests precise and scoped to the correction given.
- If a branch has not landed for a day, separate what can land now from what needs further work.

### 1b. Hooks

`.claude/hooks/srpss_helpers.py` is a local script that spends no model tokens. Its first lines list what it does; in
short:
- **It refuses** a push while tests of that checkout stand failed, or beside tests whose failure would not stop it
  (`[tests-ok]` with the reason lets one through); a helper's `sleep` of a guessed length; and **a brief that breaks the
  operator's word:** a sentence that asks for OpenGL work, a second version or care of lesser cards; a shape made from a
  height map with no word of mesh shaders; a builder's brief without `Asked for: ...` (what the operator wants, with
  every detail they gave, or `none` and why the work is done) or, when it draws, without `Drawn with: ...`. An audit's
  brief says "You audit". `[operator-ok: <what they allowed>]` lets a brief through.
- **A third round on one thing needs its reason:** `New way: ...`, or `Same way because: ...` with what the last two
  rounds gained against the goal.
- **It appends** the standing rules that bear on a work brief (`CORE_RULES`, then each `TOPIC_RULES` line whose words
  the brief uses), so the lead never restates them. A rule every helper should meet goes into those tables, short.
- **It reminds** once a context of a slip that a command itself commits, and sends a helper back once that ends its turn
  only to wait for a run.
- **At 400k tokens it says that the handover is due,** to the helper at its next shell command and to the lead that
  writes to such a helper, and again every 50k and after a compaction. It is advisory.
- **After a compaction** it rebuilds the plan's outline (`~/.claude/hooks/srpss_plan_toc.md`) and says what to reread.

Wiring: merge the `"hooks"` of `.claude/hooks/hooks.settings.json` into this repository's `.claude/settings.local.json`.
The folder, its tests and `tools/agent_cost.py` are kept out of Git (operator, 29 Dec 2026): they lie in the main
checkout alone, with a copy in `D:/SRPSS_Keep/Local agent tools`, renewed after a change of them. Its tests:
`tests/test_lead_push_guard.py`, `tests/test_lead_brief_guard.py`, `tests/test_helper_waits_guard.py`.

**Looking up code.** Use `python tools/code_lookup.py NAME [NAME ...]` for definitions and callers or a path for an
outline.

## 2. Where everything is

| What | Where |
|---|---|
| The work and its [checklist policy](Documentation_Maintenance.md#live-plan-and-task-checklists) | `Current_Plan.md` and the linked subject checklist |
| What the agents must do and must never do | `Docs/Guardrails/Agent_Worktree_Rules.md` |
| State of every agent worktree; saving an interrupted agent's work | `tools/agent_handover.py` (section 5) |
| An agent's progress journal | `<worktree>/.artifacts/handover/JOURNAL.md` (ignored by git) |
| Agent worktrees and branches | `.claude/worktrees/agent-<id>/`, branch `worktree-agent-<id>` |
| Every tool: path, purpose, who may run it (whoever adds, renames or removes one edits its row in the same commit) | `Docs/Reference/Tooling.md` |
| Which recurring check answers which question | `Docs/Reference/Harness_Index.md`; for the Visualizers `Visualizer_Proofs.md` |
| Runs on the real Display 1 (lead only) | `tools/d1_run.py` (`--list-displays`; `--help` holds recipes) |
| The saver where a locked saver runs, shown on no display (anyone) | `tools/d1_run.py --private-desktop` |
| Evidence | `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/` (`tools/artifact_paths.py`, enforced) |
| Historical bugs | `Docs/Historical_Bugs.md` and `Docs/Historical_Bugs/R-NNN_*.md` |

## 3. The cycle, step by step

1. **Plan first.** The live plan admits the task. Its box or checklist starts with the cause, proved on the real product
   path with a negative control, then the contract, the cure at the owner, the guard test, the evidence, the docs.
   Commit and push the plan before dispatching. A defect under about one agent-hour needs one box, no more. Figures go
   into commits and evidence, never into the plan.
   <a id="plan-audit"></a>**Before every large plan item the plan itself is audited for traps, guardrails and rules**
   (operator, 27 Dec): the usual Auditor reads it against today's architecture and the planned one, and the lead checks
   every finding before a builder gets it. It asks what today's way makes on the side that the new one skips; what
   happens in the middle of it (fullscreen and card, several displays, another view, a change of settings, music
   playing, the saver ended, saver and Dashboard at once, a lost device, a full disk, Linux); which rule it breaks; and
   what it contradicts. The example is Concrete Rain's [street kept on the
   disk](../Tasks/Design/Concrete_Rain_Handover.md#left-open): it sounded right and had ten traps.
2. **Brief.** Short: "read `Docs/Guardrails/Agent_Worktree_Rules.md`, then `Current_Plan.md` item X and its section Y",
   plus only what the item cannot say. The agent never sees the lead's memory, so the brief or the box carries:
   - `Asked for:` the operator's wish or defect with every detail: its key nouns, how they see it (preset, camera,
     music, what they do) and how much it matters. The lead's own ideas stand apart under "Lead's own:";
   - the point where it must stop, and the files another agent holds;
   - which list in `Visualizer_Proofs.md` or the owning page is its proof ("that list, every bullet"), never a rewrite
     of it from memory;
   - for behaviour, what the code does today, read in the code: a page may describe a plan that was never built;
   - the likeliest waste in it, with the guard against it, and the few things that can really go wrong.

   Before it goes out, answer for yourself: which critical item it serves; what runs, how often and how many minutes;
   which of those runs cannot judge anything (cut them); whether any limit bends the design toward debt.
3. **Dispatch** in an isolated worktree with the role's model and effort. Follow the worker rules for the
   journal and `tools/worktree_prepare.py` before tests or renders. Estimate runs and minutes before long jobs.
4. **While it runs,** advance independent work or wait for completion. Do not poll. Check a suspected stall
   with `tools/agent_handover.py <worktree>`. At reports use local `tools/agent_cost.py --hours 5` where
   available to spot repeated wake costs, including the lead's. Stop unnecessary runs.
5. **Report.** It answers box by box; check it against the diff (section 4), never on trust.
   - **The lead's look comes first** for anything visible: a 3x sheet of the named area beside every stored round. **The
     best stored round is the bar, not the last one** (26 Dec: eight rounds had polished a mistake of the first). What
     the operator calls good is written down as the bar the same hour, with its commit and pictures, and is then closed.
   - **Then the Visual Auditor,** at a milestone and before the operator sees finished visual work: it gets the
     pictures, the goal and the best round, and neither the builder's words nor the lead's. Its scores drift from one
     auditor to the next, so what counts is which set wins and the faults it names. The lead writes its own look down
     first. Both verdicts go into `AUDIT.md` beside the pictures. Two rounds without a clear win end it: the lead
     decides.
   - **Then the Auditor** (section 4). Its findings go back to the same builder in one round. A round that adds real new
     logic gets an audit of that range; a small one the lead reads itself.
   - **What it noticed for the user:** a small cure goes into the next item that touches that page, a larger one becomes
     a box in [QoL](../Tasks/QoL.md) with its cure decided.
6. **Integrate** under section 6. Remove landed boxes and record remaining defects at their owner.
   Push the verified result before retiring its worktree.

**Check before asserting.** A claim about what a tool or a proof covers is read from its help or source before it goes
into a plan, a brief or a reply. **Open items get done or get closed:** a line that survives one summary gets a box or a
ruling, and is never carried a second time.

## 4. Audit checklist (every merge; significant work by an Auditor first)

**Significant work is audited before it is merged** (operator, 27 Dec: fewer audits made the work suffer), at the least
by the usual Auditor. Send core architecture and unresolved high-risk questions to the Auditor of complex work.
Significant is what a user would notice, what can lose settings, crash, get loud or cost every frame, and any change
over several owners. The lead still reads every branch itself.

**Small, low-risk changes** need a focused check, the lead's review and a picture if visible.
The significance criteria above override file count. A one-line lifetime change can still need an auditor.
For each finding identify the failure, evidence and consequence. The lead verifies disputed findings before
ordering a correction. Approval of a picture never substitutes for motion, frame cost and lifecycle checks.

- The report against the owning list, bullet by bullet: a bullet with no figure is not done, whatever the verdict says.
  Read figures from the cited evidence file, never from the report.
- Each box claimed done: find it in the diff; run its tests on the merge, not only on the branch.
- Every new test has a negative control, and the agent says how it saw it fail.
- **A defect the operator reported is never closed as "not reproduced":** the reproduction did not match what they
  described. A report that stops at the cause while it can be mended is not done.
- A changed shared owner (DisplayManager, a runtime, a settings owner, the frame codec) has every test file that names
  it run.
- Pixels: open the "open first" sheets yourself. A new control, row or list is compared at the same scale with an
  existing themed one: font, weight, size, spacing, colours, states.
- **Settings:** read the diff against the rules table and "Refuse on sight" of
  [Settings architecture](../Architecture/Settings_Architecture.md). A raised cost contract or a new guard exception is
  sent back.
- **Presets:** grep the diff for preset names. Anything that lists, records, counts, guards or compares the shipped ones
  is rejected (`Docs/Guardrails/Visualizer_Presentation.md`, first section).
- **Defaults:** a changed default is the operator's (accepted as it stands, never undone by a merge) or named by the
  task; any other is sent back ([Defaults guide](Defaults_Guide.md)).
- No environment flags, no new timers or polling, nothing per frame at rest, no teardown and rebuild where a live owner
  can be retargeted, the protected clip commits untouched.
- A look or behaviour the operator accepted is not changed silently ([the rule](../Guardrails.md#accepted-looks)).
- What the change replaces is gone with it: code, switch, tests, page, comments.
- Historical-bug numbers: agents write `R-NEW`; the lead gives the next free number at the merge.

## 5. Usage limits, cut-offs and session changes

Check actual five-hour and weekly usage before dispatch, before expensive stages and at checkpoints.
Label **used** and **remaining**. Other sessions can spend the same allowance. If the meter is unavailable,
say so and secure the work. Never infer quota from tokens, elapsed time or a scheduled wake.
Apply crossed thresholds immediately, with the hard stop first.

| Five-hour remaining | Used | Action |
|---|---|---|
| 25% or less | 75% | Reduce to one working agent. Secure the others' work and end parallel dispatch. |
| 15% or less | 85% | Save owned work on its branch and journal the exact next step. Check interrupted trees individually. |
| 10% or less | 90% | Stop dispatch. If work remains, schedule one main continuation five hours from now. Only interruptible lead work remains. |
| 3% or less | 97% | **Hard stop.** Write a minimal accurate journal in the local handoff and stop immediately. No final run, merge or scheduling call. |

For an interrupted worker inspect its diff and confirm it has stopped. Only then use
`tools/agent_handover.py --commit agent-<id>` if needed. Omitting the name selects **all** worktrees.
Keep operator edits and other sessions out of these checkpoints. A recovery commit proves no acceptance.

**One-time continuation.** Check available scheduling tools at startup. At the threshold, check existing jobs
and the handoff for this assignment. Keep one pending main wake, separate from the test worker's. Use a
one-shot prompt in the main checkout. Verify the job by listing it and record its ID, due time, time zone,
scope and any dependency on an open session. If unavailable or unconfirmed, report that gap and leave the
recovery point. Do not substitute a recurring loop or a remote checkout missing local state.

- A [session timer](https://code.claude.com/docs/en/scheduled-tasks) can use `CronList`, then `CronCreate`
  with `recurring: false` for the target local date and minute, then `CronList`. Leave the session running.
  Closing it prevents an unattended wake even if a later resume restores the task.
- A [local Desktop task](https://code.claude.com/docs/en/desktop-scheduled-tasks) can start a fresh session.
  Use the main folder, with the app open and machine awake. Timing can drift. Check the actual lead and quota on wake.

> Resume SRPSS main development in this checkout. Read Docs/Guides/Orchestrator_Handbook.md from Start here.
> Verify quota and ownership before dispatch. Preserve the rolling handoff and independent sessions.
> Continue unfinished authorised work under the recorded roster and apply the same stop and continuation rules.

On wake, clear a spent entry after verifying it fired. If the window has not recovered, respect the table.
Use the reported reset time for any necessary replacement wake. Avoid overlapping leads and polling.
Stop scheduling when work is finished.

**Weekly limit.** No weekly slowdown before 95% used. At 95% save work, leave small actionable boxes and
assess main against the last public release. If clean and at least as good, apply the lead's GitHub product
build exception under [build limits](#7-hard-limits-the-lead-keeps), including the significant-bug veto.
The operator publishes. The five-hour hard stop still wins.

**Recovering workers.** Resume the same available agent for interrupted work within its context budget.
In a new session, inspect its branch, saved files, journal and evidence before a successor takes it over
in an isolated worktree. Verify claims against the diff. Never merge an interrupted candidate into main
to resume it. Keep unmerged work until accepted or deliberately abandoned with the decision recorded.

### 5a. Getting information from agents, live and dead

- **A live one:** ask it by `SendMessage`; its state without disturbing it: `tools/agent_handover.py <worktree>`, its
  journal, `git log main..worktree-agent-<id>`. Never read its task output file: it is the whole transcript.
- **A dead one,** in order of value: its commits and saved files, its journal, its evidence under
  `<worktree>/.artifacts/`, its transcript (`~/.claude/projects/<project>/<session-id>/subagents/*.jsonl`): search that
  for a finding the journal lacks, never load it whole.

## 6. Merging

**Finished and audited work is merged the same hour** (operator, 23 Dec), never kept for a batch, a build or a question.
Fetch first. Reconcile concurrent commits, preserve unrelated edits and check the staged paths. From the main checkout,
on `main`:

    git merge --no-ff worktree-agent-<id> -m "Merge <what landed>" -m "Co-authored by an incoming existential crisis."
    (run the item's tests on the merge)
    git push origin main
    .venv/Scripts/python tools/agent_handover.py --retire agent-<id>

- `--retire` copies the worktree's evidence into the main checkout, refuses an unmerged branch, uncommitted work or a
  live process, and only then removes the worktree and its branch. `--keep <paths file>` copies only the paths the file
  lists, `--nothing-to-merge` is for a tip that is already in `main`. **Never a bare `git worktree remove`:** on Windows
  it can delete through a link, and untracked evidence goes for good. A throwaway worktree of your own gets the same
  links and goes the same way. Trim the copied evidence to what the report cites, and delete the remote branch after the
  merge.
- After a merge that changes shader packs run `tools/regen_qrc.py --shaders`; after a core or audio build copy its
  modules into `release/` in the same step as the merge: the loader refuses old ones. Nothing lands while a product
  build reads the checkout.
- Before `git merge -s ours` run `git log --oneline main..<branch>`: it must list only that branch's own commits, or git
  drops the others from their later merge.
- Commit messages are one plain sentence with the trailer above and nothing about an AI. The lead's scripted edits write
  LF. Keep unrelated operator edits out of checkpoints. Commit them separately only when authorised.
- After a push from a worktree, fetch in the main checkout and fast-forward it to `origin/main` where safe.
  Confirm the tips match. Preserve local edits and investigate divergence before proceeding.

## 7. Hard limits the lead keeps

- **Displays.** Runs go on Display 1, through `tools/d1_run.py`, bounded and hidden. **While Display 1 is off or absent
  they go on Display 0 at once, tests' and agents' too: nobody waits for Display 1, asks for it or leaves a run
  pending** (operator, 28 Dec). There a window shows no pixel, takes no click and never takes the focus. `--hidden`
  falls back by itself and says so; a picture is compared only with one of the same display. A visible window on Display
  0 is only for a specific check nothing else can make (the lead alone, `--allow-primary`, the reason in the label),
  never in a test or recipe. Agents show no window on a real screen. A figure of time or memory says whether the
  displays were on. Use hidden, instrumented captures for flashing or flicker. Never expose the operator.
- **Sound** (operator, 27 Dec): the lead alone may play, rarely, softly, in the background, for a technical reading, and
  only our own program's sound is ever recorded. Exclusive use of a device needs the operator's yes for that one time.
  Builders, tests and scripts open no device.
- **Load runs** (`game60`): lead only, at most 10 minutes in total, only where a take needs load and none is running
  (`Docs/Guardrails.md` owns the rule).
- **Measuring never waits for a quiet machine,** never refuses and never asks the operator to hold back load: a tool
  gives its figure and counts our own part ([Visualizer proofs](Visualizer_Proofs.md), 7).
- **Builds** use GitHub via `tools/build_runner.py --mode github --run`. Only the lead starts builds. Build core and
  audio modules as needed. Locally the Build Runner compiles only the two installers from returned products, and the
  Reddit helper when it is stale. Each product build needs the operator's approval except under the weekly rule in
  section 5. [When the whole suite runs](../TestSuite.md#whole-suite): before such a build only, in the background. See
  [Release draft](Release_Draft.md).
- **Product builds and trials of built products wait for the stable point** (operator, 28 Dec): the version after which
  little is worked on but quality of life and the player ([the plan's way
  there](../../Current_Plan.md#1-order-of-work-strict)). A build in the middle of rebuilding proves nothing that still
  holds the next day. Until then the app is tried from source. The one exception is the soft brake (operator, 29 Dec).
- **No product build while a significant bug is open** (operator, 24 Dec), an ordered one included: a crash, a hang or a
  freeze a user notices, lost settings or data, sound that is too loud, and anything in ordinary use that does not work
  or visibly breaks or stutters. The lead reads `SideDefects.md`, the open audits and the last reports first, and writes
  what holds the build into the plan's build entry. A bug found while a build runs stops that build.
- **Linux** is tested in Debian WSL2 when the work needs it, without asking (operator, 18 Dec, again on 2 Jan: "Yes,
  when needed"); [when that is](../Guardrails/Linux_Compatibility.md), section 7; [how](Linux_Guide.md), section 10. No
  brief, box or proof asks for a native Linux machine, an AMD or an Intel card ([the
  rule](../Guardrails.md#hardware-we-never-have)).
- **Verification is the lead's job:** what a harness, a hidden run or a Display 1 run can prove is proved, not handed to
  the operator. What has no simple test goes to the Watchlist and holds nothing open.

### 7a. Spending lean

- Give each worker a bounded question, stopping point and proof. Reuse evidence and search only relevant sections.
  Keep long output in artifacts and return paths, findings and uncertainties. Avoid status-only turns.
- Weigh residual improvements against live priorities. Park a stopped direction with its evidence and branch.
  Split off any independently sound work for review. Never merge unfinished work just to clear a slot.
- **Proof economy** (owner: [Visualizer proofs](Visualizer_Proofs.md)). Reuse valid branch evidence. Run the item's
  focused tests on the merge. Repeat expensive proofs only where the integrated code or conditions could alter the
  result. Stored references are keyed on what draws them. Runs that need nobody start as soon as the machine allows.
- **Every run takes a turn** through `tools/run_turn.py`, the lead's too: it holds count, memory and processor room and
  puts what it starts last on the card. A queued run has no `timeout` around it. A hung process is a finding: dump it
  (`run_chunked._write_windows_timeout_dump`), then stop it.

## 8. Native core work (C++; `Docs/Tasks/NativeCore.md`)

Vulkan is the product's default and new work is Vulkan only
([the rule](../Guardrails.md#non-negotiable-boundaries)).

- **The module is compiled only by the GitHub workflow for a pushed ref** (`native-module.yml`;
  [guide](GitHub_Remote_Build.md)): the lead pushes the agent's branch and runs
  `tools/build_runner.py --mode github --run --select
  native_module` from that worktree. Reserve each C++ branch's ABI number in its plan item, so that two branches never
  claim one.
- **A built module draws a real frame before anyone takes it** (22 Dec: one passed every unit test and refused every
  upscaled frame). The lead draws the affected scenes at 3840x2160 with each method, reads the core's own reason and
  counters, looks at the pictures, and only then names the module by its hash.
- <a id="core-changes"></a>**What a change of the core owes** (operator, 26 Dec):
  - *It is built when it stands.* No bundling, no counting of builds. The audio core the same.
  - *It names its gain:* a user's wait, a frame's cost, a fault gone, or code that is gone. "Tidier" alone is a gain
    only where the next change needs it.
  - *It takes away what it replaces,* in the same change: the old way, its switch, its tests, its page.
  - *Both systems,* Windows and Linux, from one body wherever the system does not force two. Windows carries the proof;
    the Linux module builds with its own tests. Debian loads it and draws one frame. More only for code
    that is Linux's own. A Debian run never holds up a merge.
  - *Each proof runs once* ([proof guide](Visualizer_Proofs.md), 8). The module goes into `release/` of main in the same
    step as the merge, and into an open worktree together with main's merge there, never before: a tree refuses a module
    whose number is not its own.
- **Briefs cite playbook sections** (`Docs/Guides/Native_Port_Playbook.md`), not restated rules.
- **A native route beside QRhi needs the lead's line first.** An agent that wants raw Vulkan for a pass stops and
  reports the measurement; the lead admits it as one of D5.3's services or refuses it.
- **Qt is upgraded only between stages,** by the lead, through the scripted step; never inside an agent's item.
