# Orchestrator handbook (read this first if you are the lead)

How the lead runs agents on this repository. The agents' side is `Docs/Guardrails/Agent_Worktree_Rules.md`; the work
itself is `Current_Plan.md`. Where two rules disagree, the operator's newest word wins, never the stricter one. A rule
nobody can trace to the operator, a measurement or a plain technical reason limits nothing.

## 1. Roles and roster

**Next-session exception (operator, 31 Dec).** Start the [five priority tasks](../../Current_Plan.md#parallel-start)
together where possible. During the double allowance until 3 January 2027, use additional independent builders
where needed. The usual two-builder count and alternating dispatch order yield to this brief. Preserve the
usage stops in §7. Keep tests that compete for the same timing resources separate. For
[Neon Nights and Serenity](../Tasks/Design/Neon_Nights_and_Serenity.md), a builder may own the picture
itself. A separate critical Visual Auditor and the lead judge it. This delegation applies to both presets
through review, even if the extra allowance ends first.

**The roster (operator, 27 Dec 2026).** The same agents had been used over and over in contexts far past the point where
a successor could take over, audits had slackened, and agents went in circles. So:
- **The lead,** on extra effort, is a pro-active orchestrator. It plans in detail what it understands, turns agents
  early, is critical of what they report, reviews with care, merges, pushes and judges the pictures. It owns
  `Current_Plan.md`, this page and the agents' rules. Small fixes, debugging and research are its own. It writes down
  what it knows before a compaction (`handoff.md`, the plan).
- **Delicate pictures are the lead's own work, beside the operator** (operator, 27 Dec): a new look, a primitive's proof
  preset, a change to a look they accepted. No builder stands between their words and the picture. The rough whole is
  shown early, and before they are asked to approve it the lead has seen it move, idle and to quiet and loud music.
  While they are away the lead goes on with the Visual Auditor. **Why:** Concrete Rain's first look, built so, was
  approved in 3.5 hours; ice went through 27 agents in four days. But the rain had been judged from stills, and its
  motion took another 30 hours.
- **Two builders and one auditor at once** (operator, 29 Dec). A builder works on medium effort, exact and mechanical
  visual work included. What runs is never interrupted to change this.
- **Extra effort is for core-level tasks only** (operator, 29 Dec): the drawing core, the audio core and their C++. The
  builder of such a task is one of the two. Every other task has the effort the table below names.

**One task, one agent.** Every turn reads the whole context again, so a new task goes to a fresh successor with a short
brief and the last one's handover page, also when it is related. Only corrections to its own unmerged task go back to a
builder, and only while it has room for them. **Where an agent would fill up (400k), it is not carried on: it journals,
and a successor gets the remaining work** (operator, 27 Dec). So the lead
looks at an agent's size before writing to it: from 300k on, a correction goes to a successor too, who gets the branch,
the journal and the findings; a few lines the lead mends itself. **The task is cut to fit,** an audit too: a helper
starts at about 50k tokens and hands over at 400k (raised from 200k on 27 Dec, the operator's yes: three helpers in a
row had filled 200k by reading alone and built nothing). What it has to read stays under some 100k tokens (400 KB of
files): **the brief names the functions and parts to read, never a large file as a whole,** and a larger task goes out
as several. At 400k the hook tells the helper, and the lead when it writes to one; the next working stage is then its
last. A builder that repeats itself is stopped, and the lead plans the task anew before anyone goes on.

**Side defects and quality of life run along all the time:** every second task of the builder comes from
[SideDefects](../Tasks/SideDefects.md) or is an improvement a user would feel. Every task is weighed by what it does for
the user.

**Nothing waits for the operator that we can settle** (operator, 27 Dec). A choice of look, a test file, a setting's
start value is decided by the lead, written down with its reason and shown afterwards. Theirs alone: product builds and
releases, uploads, reactivity, cadence, the card's power limits, exclusive use of a sound device, and new rules, which
the lead proposes first.

**Auditors** do not count as builders, nor do captures and runs. One heavy visualizer job runs at a time.
- **The Auditor** reads diffs against the brief, the operator's words and the plan's invariants. It never builds.
- **The Visual Auditor** judges pictures cold, area by area at 3x, against the goal picture and the best stored version.
  It refutes each of its own findings on full-size crops and by measuring before it reports them. It is very critical
  while a primitive's proof preset is made or an older preset is adjusted for its uplift.

<a id="which-model-takes-which-role"></a>

**Which model takes which role. This table is the only place that names one** (operator, 23 Dec). Everywhere else, in
plans, briefs, hooks, rules, code and notes, a role is named and never a model, a version or a provider. When a new
model comes out, only the last column changes.

| Role | What it needs | Today |
| --- | --- | --- |
| Lead | the strongest reasoning there is, on extra effort, and a judge of pictures | Claude Opus 5.6 |
| Builder of the cores | the strongest reasoning, on extra effort | Claude Opus 5.6 |
| Builder, two at once | the strongest reasoning, on medium effort | Claude Opus 5.6 |
| Visual Auditor | a critical second pair of eyes, on high effort. On 22 Dec the operator found 80 % of a lighter model's report wrong, so the lead checks its findings in the picture | Claude Sonnet 5.6 |
| Auditor, the usual one | careful reading, on medium effort: every significant branch before its merge, and wide read-only audits | Claude Sonnet 5.6 |
| Auditor of complex work | the strongest reasoning, on high effort: the cores and what is as complex, nothing else | Claude Opus 5.6 |
| One-time audit of the architecture | another strong model than the lead's, only when the operator asks | Claude Fable 5.2 |

- Always the newest release. A brief asks the helper to name its model in its first journal line. A changed level takes
  effect at the next successor, never by interrupting a helper at work.
- A model of another provider can take any role once the operator says so; its first job is a small one that the lead
  checks in full.
- The one-time audit gets a fixed question and a brief that names the few documents it may edit, never product code; its
  decisions are written with their reasons, and the lead reviews and merges them.

### 1a. What we learnt about working

- **A brief's extras cost as much as its work.** A survey nobody asked for is not in a brief.
- **Whole and rough first.** A scene is built whole before any part of it is polished, and after two drawn rounds on one
  part the whole is judged again (26 Dec: the ice's film took ten rounds while the picture had none of its other parts).
  Showing the rough whole early, its faults said, is good.
- **Motion and the 4K cost are planned from the first draft,** and the cost is measured with real music's load.
- **A mock is matched object by object:** one close-up pair for each object and each light, then the whole picture.
- **A fault is isolated by switching layers off** before anything is changed.
- **A cure is asked one question before it is built: does the cause still exist afterwards?** The brief names the cause
  and says what will no longer be possible.
- **A red test is a fault of the product until its cause is read.** One that the lead called a matter of timing had
  found bursts of noise.
- **A figure told to the operator names its case,** and the everyday case is measured beside the hard one.
- **Whoever did not build it audits it,** from the diff and the owning pages, not from another agent's summary.
- **Branches land in slices.** One that has not landed for a day is cut into what can land now and what cannot.
- **What only a machine far away runs is run nearby first:** Debian under WSL2 before a GitHub round of half an hour.
- **A correction is as large as what it corrects.** One remark on one thing makes no general rule, gate or refusal, and
  when the operator drops a rule its opposite does not take its place.
- **The operator's requests are written down with every detail,** in our own words as a rule.
- **Whoever finds a defect records it** in the same turn, where the next one will look.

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
  writes to such a helper, and again every 50k and after a compaction. It holds nothing back. (As a sentence on this
  page alone, 125 of 186 helpers had passed it between 21 and 27 Dec.)
- **After a compaction** it rebuilds the plan's outline (`~/.claude/hooks/srpss_plan_toc.md`) and says what to reread.

Wiring: merge the `"hooks"` of `.claude/hooks/hooks.settings.json` into this repository's `.claude/settings.local.json`.
The folder, its tests and `tools/agent_cost.py` are kept out of Git (operator, 29 Dec 2026): they lie in the main
checkout alone, with a copy in `D:/SRPSS_Keep/Local agent tools`, renewed after a change of them. Its tests:
`tests/test_lead_push_guard.py`, `tests/test_lead_brief_guard.py`, `tests/test_helper_waits_guard.py`. Tried and
dropped: a check of briefs by a small model (50 to 70k tokens a brief, and stale rules named), a helper that kept three
documents current after every push, and a kit that refuses text searches in favour of a language server.

**Looking up code:** `python tools/code_lookup.py NAME [NAME ...]` answers in one call what a search and the reads after
it answer; a path gives that file's outline. Half of all turns once went into finding one's way, so put every question
you have into one call.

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
3. **Dispatch** with `isolation: "worktree"` and the role's model and effort. The brief's first step is
   `F:/Programming/Apps/ShittyRandomPhotoScreenSaver/.venv/Scripts/python.exe tools/worktree_prepare.py` from the
   worktree, which has no recordings or native module until then. A tool that runs long prints its runs and minutes
   before it starts.
4. **While it runs,** do not poll. If it seems stuck, `tools/agent_handover.py <worktree>` shows its journal, commits
   and live processes. `tools/agent_cost.py --hours 5` whenever one reports: it names each helper's share and what it
   spent on waking up to look; the cause is mended here, and the lead's own line counts first. At every notice ask of
   each running job whether its remaining output is still needed; if not, stop it now.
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
6. **Merge** (section 6), retire the worktree, delete the landed boxes, write what the audit left open as new boxes,
   push.

**Check before asserting.** A claim about what a tool or a proof covers is read from its help or source before it goes
into a plan, a brief or a reply. **Open items get done or get closed:** a line that survives one summary gets a box or a
ruling, and is never carried a second time.

## 4. Audit checklist (every merge; significant work by an Auditor first)

**Significant work is audited before it is merged** (operator, 27 Dec: fewer audits made the work suffer), at the least
by the usual Auditor; the cores and what is as complex go to the Auditor of complex work. Significant is what a user
would notice, what can lose settings, crash, get loud or cost every frame, and any change over several owners. The lead
still reads every branch itself.

**A small task** (one card, one page, one control, one line) is one builder and one commit, the tests of its own
behaviour and the files it touches, one picture, and the lead's own read. No audit, no wide run, no second round for
what a user would never meet; that becomes a line on the list. What is finished lands before anything new starts, and
its runs go to the front of the queue (`--ahead`).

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

An agent can stop at any moment, and **an agent of an earlier session cannot be resumed.** Its branch, its uncommitted
files and its journal are what survive.

- **Read the plan limits before every dispatch** (`mcp__ccd_session_mgmt__get_usage`). From 75 % of the 5-hour window
  one working agent. At 85 % of the 5-hour window: every running agent commits what is on disk and writes its exact next
  step into its journal, and the lead runs `tools/agent_handover.py --commit`. At 90 % used (10 % remaining), schedule one continuation for five hours later
  unless already scheduled and stop new dispatches. At 97 % used (3 % remaining), write a minimal accurate
  journal and stop immediately. These limits concern the five-hour window. **The
  week runs at full pace until 95 %** (operator, 29 Dec): the lead never slows down, cuts agents or holds a dispatch
  back before that. **95 % is a soft brake** (operator, 29 Dec): running work is saved and ends in good order, what is
  left is planned, cut into small boxes and written down, and the lead judges whether `main` is generally clean, at the
  least as good as the last public release. If it is, the lead starts the full product build on GitHub without asking.
  Publishing it stays the operator's. Taking pictures or stored proofs anew costs no usage and goes on.
- **After a cut-off in the same session** resume the same agent, unless it is past about 400k tokens. A helper that only
  read and stopped is resumed, never replaced: a successor would pay for the same reading again.
- **In a new session** run `tools/agent_handover.py` first. For each interrupted agent a successor starts with "run `git
  merge <branch>` first, then read `<worktree>/.artifacts/handover/JOURNAL.md` and the branch's last commits; check that
  what it marked done really is". The tool prints that line, and lists branches that lost their worktree.
- Never delete a worktree or branch before its work is merged or deliberately abandoned (say which in the plan).
- **At a handoff the operator names** the lead writes, none of it tracked by git: `handoff.md` at the repository root
  (the lead's thinking, the workflow, the next tasks in order; the session that reads it deletes it) and, at a week's
  end, `WeekHighlights.md` (what is new, in plain terms). What must last goes into the plan the day it is decided, so
  that the handoff only points there. A new session at the week's reset or a large stage's end is better than one more
  compaction.

### 5a. Getting information from agents, live and dead

- **A live one:** ask it by `SendMessage`; its state without disturbing it: `tools/agent_handover.py <worktree>`, its
  journal, `git log main..worktree-agent-<id>`. Never read its task output file: it is the whole transcript.
- **A dead one,** in order of value: its commits and saved files, its journal, its evidence under
  `<worktree>/.artifacts/`, its transcript (`~/.claude/projects/<project>/<session-id>/subagents/*.jsonl`): search that
  for a finding the journal lacks, never load it whole.

## 6. Merging

**Finished and audited work is merged the same hour** (operator, 23 Dec), never kept for a batch, a build or a question.
From the main checkout, on `main`:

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
  LF. The operator's own edits (presets, defaults, the installer script) go in their own commit, at once, silently.
- **The operator's main folder is never left behind GitHub** (operator, 16 Dec). A lead who works in a worktree pushes
  with `git push origin HEAD:main`, then updates that folder with `git -C <main folder> merge --ff-only origin/main` and
  looks that it is clean and level.

## 7. Hard limits the lead keeps

- **Displays.** Runs go on Display 1, through `tools/d1_run.py`, bounded and hidden. **While Display 1 is off or absent
  they go on Display 0 at once, tests' and agents' too: nobody waits for Display 1, asks for it or leaves a run
  pending** (operator, 28 Dec). There a window shows no pixel, takes no click and never takes the focus. `--hidden`
  falls back by itself and says so; a picture is compared only with one of the same display. A visible window on Display
  0 is only for a specific check nothing else can make (the lead alone, `--allow-primary`, the reason in the label),
  never in a test or recipe. Agents show no window on a real screen. A figure of time or memory says whether the
  displays were on.
- **Sound** (operator, 27 Dec): the lead alone may play, rarely, softly, in the background, for a technical reading, and
  only our own program's sound is ever recorded. Exclusive use of a device needs the operator's yes for that one time.
  Builders, tests and scripts open no device.
- **Load runs** (`game60`): lead only, at most 10 minutes in total, only where a take needs load and none is running
  (`Docs/Guardrails.md` owns the rule).
- **Measuring never waits for a quiet machine,** never refuses and never asks the operator to hold back load: a tool
  gives its figure and counts our own part ([Visualizer proofs](Visualizer_Proofs.md), 7).
- **Builds only through GitHub** (`tools/build_runner.py --mode github --run`), never on this machine; agents never
  start one. Core and audio modules as often as the work needs. **A product only on the operator's word, for that one
  build, or by the lead at the soft brake of the week's 95 %, when `main` is clean (section 5).** The Build Runner
  compiles the two installers here when its products have arrived; nothing else is compiled here. The whole suite runs
  once before an ordered product build, when the operator allows it or is away. From the build to a draft the operator
  publishes: [Release draft](Release_Draft.md).
- **Product builds and trials of built products wait for the stable point** (operator, 28 Dec): the version after which
  little is worked on but quality of life and the player ([the plan's way
  there](../../Current_Plan.md#1-order-of-work-strict)). A build in the middle of rebuilding proves nothing that still
  holds the next day. Until then the app is tried from source. The one exception is the soft brake (operator, 29 Dec).
- **No product build while a significant bug is open** (operator, 24 Dec), an ordered one included: a crash, a hang or a
  freeze a user notices, lost settings or data, sound that is too loud, and anything in ordinary use that does not work
  or visibly breaks or stutters. The lead reads `SideDefects.md`, the open audits and the last reports first, and writes
  what holds the build into the plan's build entry. A bug found while a build runs stops that build.
- **Linux** is bounded best effort under Debian WSL2 ([Linux guide](Linux_Guide.md), section 10; [isolation
  contract](../Guardrails/Linux_Compatibility.md)). No brief, box or proof asks for a native Linux machine, an AMD or an
  Intel card ([the rule](../Guardrails.md#hardware-we-never-have)).
- **Verification is the lead's job:** what a harness, a hidden run or a Display 1 run can prove is proved, not handed to
  the operator. What has no simple test goes to the Watchlist and holds nothing open.

### 7a. Spending lean

What costs is turns times context: over 76 agents, three quarters of the spend was contexts read again.
- **Critical path only.** Before a dispatch name the critical item it serves. A residual on accepted work, however
  interesting its cause, is a line on the list. Weigh a cure's blast radius against its priority.
- **Turns, not size.** One brief is one box or one defect with its stop point. A fresh successor rebuilds its context
  for 1 to 3 % of its own spend; in an agent compacted five times or more every step costs about 15 % more than in
  one that never was (measured 27 Dec). The larger loss is steps that lead nowhere: five of 41 agents took 63 % of what
  all of them used. Compaction runs at about 600k tokens
  for every model (`autoCompactWindow` in the operator's user settings, one number and never an entry for one model). An
  agent that will not be used again is never compacted.
- **The lead's own turns cost the most:** no turns that only restate status; merges, plan edits and pushes in one step.
- **Proof economy** (owner: [Visualizer proofs](Visualizer_Proofs.md)). Each proof runs once, on what the change can
  break, and again only if the code changed since; a builder's passed run is not repeated. Stored references are keyed
  on what draws them. Runs that need nobody start as soon as the machine allows.
- **Every run takes a turn** through `tools/run_turn.py`, the lead's too: it holds count, memory and processor room and
  puts what it starts last on the card. A queued run has no `timeout` around it. A hung process is a finding: dump it
  (`run_chunked._write_windows_timeout_dump`), then stop it.
- **Never throw away valuable work.** What a stopped direction built and proved is committed and kept on its branch, or
  merged when it is sound and nearly done, with what remains written into its box. Stopping spend means parking.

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
    the Linux module builds with its own tests, and Debian loads it once and draws one frame. More only for code that is
    Linux's own. A Debian run never holds up a merge.
  - *Each proof runs once* ([proof guide](Visualizer_Proofs.md), 8). The module goes into `release/` of main in the same
    step as the merge, and into an open worktree together with main's merge there, never before: a tree refuses a module
    whose number is not its own.
- **Briefs cite playbook sections** (`Docs/Guides/Native_Port_Playbook.md`), not restated rules.
- **A native route beside QRhi needs the lead's line first.** An agent that wants raw Vulkan for a pass stops and
  reports the measurement; the lead admits it as one of D5.3's services or refuses it.
- **Qt is upgraded only between stages,** by the lead, through the scripted step; never inside an agent's item.
