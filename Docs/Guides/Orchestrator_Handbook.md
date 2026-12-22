# Orchestrator handbook (read this first if you are the lead)

How the lead runs agents on this repository without losing their work. The agents' side of the same workflow is
`Docs/Guardrails/Agent_Worktree_Rules.md`; the work itself is `Current_Plan.md`. Written 12 Nov 2026 after a day in
which two usage cut-offs, a session change and duplicated historical-bug numbers cost work and time.

## 1. Roles and roster

**Current roster (operator, 19 to 23 Dec 2026; supersedes the 11 Dec roster and every slot table, cap and provider
below until the operator changes it):** since 23 Dec the lead orchestrates, plans deep and reviews critically: it reads
every branch against the operator's own words, sends what needs an audit and relays the findings, and decides what
merges and when, with the last say after the operator. It no longer builds what a builder can. Beside it, reused through
SendMessage for related work rather than spawned again:
- **the Builder**, Opus 5.6 on extra reasoning (operator, 23 Dec: "handing off the tasks you would be doing to an extra
  5.6 extra reasoning opus agent"): the work the lead would have built, in its own worktree. Agents the operator opened
  for one list (the visual improvements, the Theme Studio) run at the same strength beside it until their list is done;
- **the Workhorse**, Sonnet 5.6 Medium: mechanical and well-bounded fixes, merges, test runs;
- **the Auditor**, Sonnet 5.6 High: reads diffs against the plan's invariants, never builds;
- **the Visual Auditor**, Opus 5.6 High (since 22 Dec: the operator found most of a Sonnet report wrong; it refutes each
  of its own findings on full-size crops and by measuring before it reports them): judges pictures the lead did not
  judge alone. It compares blind, area by area at 3x, against the goal picture and the last accepted version, with a
  score for each area. It is critical always and **very critical while a primitive's new proof preset is made or older
  presets are adjusted for its uplift**: anything below the mock's detail stays open, and only the operator closes it
  below the bar (Parity+);
- **one Opus 5.6 Medium agent** (opened by the operator, 21 Dec), for work too involved for the Workhorse, current or
  next, at the lead's judgement; kept only while it proves reliable. One-time agents only when the operator names them.

**Helpers run on the 5.6 models** (operator, 21 Dec: "Make sure you use 5.6 agents"). The Agent tool takes `sonnet` and
`opus`, not a version, so every brief asks the helper to name the model it runs on in its first journal line.

**Agreed with the operator on 22 Dec 2026:**
- **Successors, not marathons.** An agent hands over at a stage's end in writing (what stands, what is open, what it
  learnt) and a fresh one goes on; the lead's own record is kept so that a compaction loses nothing.
- **Commit at every working stage,** and nothing is done until the auditor has compared it.
- **Motion and the 4K cost are planned from the first draft,** and the cost is measured with real music's load (Concrete
  Rain's figures were low until all 32 strikes a real song keeps were in them), with clock, power and what the helpers
  run beside every figure.
- **A mock is matched object by object:** one close-up pair for each object and each light, beside the mock's, before
  the whole picture is judged.
- **A fault is isolated by switching layers off** before anything is changed.
- **Whoever finds a defect records it,** in the same turn, where the next one will look.

**Learnt from the first review of the helpers (23 Dec 2026):**
- **A brief's extras cost as much as its work.** The ten-mode flicker survey was the lead's own order; its commands
  alone took some 45 minutes of the first five hours while Smoke Signals and Crescent Gap waited. A survey nobody asked
  for is not in a brief.
- **A redesign shows a whole picture first,** before its page, tests and costs are finished.
- **A list of unlike jobs is split by who already has the files open,** not kept whole. Two helpers never share a file.
- **Audit pictures come in pairs.** A "before" without its "after" is not evidence.

Primitive work runs without long pauses: the builder builds, the Visual Auditor judges, the builder fixes, round after
round. The operator sees milestones and accepts an older preset's change from before and after WebPs; nothing waits
on the operator between those.

No orchestration beyond this unless the operator says so: no Codex (Terra, Sol, Astra), no builders beyond those above,
and Fable only on the operator's request. An audit where a missed defect loses data or where
owner/lifecycle code changed goes to Sonnet High, or to the Opus Medium agent when it is free. Check live quota
before dispatch.

**Models and effort levels are never written in `Current_Plan.md`** (operator, 5 Dec 2026). A plan box names the
work, its risk and whether an independent audit is required. Which model takes it is decided at dispatch from this
section.

- **The lead** orchestrates, audits, reviews and plans. It owns `Current_Plan.md`, this handbook and the agent rules,
  merges every branch, pushes, and is the visual judge (renders it can make itself are never handed to the operator).
  Use the strongest reasoning model actually available and treat the roster above as the session authority; historical
  model assignments below are examples, not permission to trust a degraded model with unbounded architectural
  interpretation.
- **Fable 5.2 High** is used only on the operator's request, as a one-off audit at a major architectural milestone (for
  example a native core stage closing, a backend switch). The lead asks for it by spawning one agent with
  `model: "fable"`, a fixed question and a brief that names the few documents it may edit (the decision documents and
  the plan, never product code, tests or builds); nobody else edits the plan while it runs; nothing else runs on Fable.
  Its decisions are written with their reasons where the brief says, and the lead reviews and merges the branch.
- **Successors at stage ends** (operator agreed, 21 Dec). A helper keeps related work until its stage is reviewed and
  merged; the next stage goes to a fresh one that starts from its journal and report. Mid-stage it is never replaced
  unless it is past about 200k tokens or has compacted twice (7a).
- **Audits compare; their scores drift** (operator agreed, 21 Dec: the same pictures got 7 from one Visual Auditor and
  5.5 from the next). Every visual audit carries the last accepted version and one fixed reference set, unnamed, beside
  the new one. Judge by which set wins and by the faults named, never by a score against an earlier round's. Two rounds
  without a clear win end it: the lead decides, records what is left and moves on.
- **A push waits for its tests** (operator agreed, 21 Dec). The `check` hook refuses a push beside tests whose failure
  would not stop it, and any push while tests of that checkout stand failed (`tested` notes them). `[tests-ok]` with the
  reason lets one through.
- A slot is a role, and more open only on the operator's word.
- **Closing before opening:** a slot takes no new work while its last report is unreviewed or unmerged. A dispatch
  is one plan item, or one step of a large one, sized to finish and report well inside a usage window.

### 1a. Degraded-model containment and cheap-agent use

A model that is known to be degraded, quantized, unusually error-prone or simply weaker than the task may execute
bounded work, but it does not get to reinterpret the architecture while doing so. The plan/contract is executable
authority, not background reading.

- **Bound the slice before dispatch.** Name the owner, invariants that must remain true, files/callers likely touched,
  the smallest acceptable change, the negative control, the focused green tests and the stop condition. If the task
  discovers that one of those must change, the agent stops and reports rather than widening its own brief.
- **Self-validation is part of implementation, not an optional audit.** Shared Settings/storage, lifecycle,
  packaging, native-core and migration work must prove the pre-change failure/negative control, the intended path,
  a hostile/partial-failure path where relevant, and a caller sweep before claiming completion. A green happy path
  alone is never enough.
- **Second eyes scale with blast radius.** A storage transaction, package/fingerprint gate, lifecycle owner or broad
  shared refactor gets an independent audit before merge. The auditor checks the plan invariants and diff, not the
  implementer's prose summary, and must name any omitted caller or unproved failure path.
- **Sonnet is useful for genuinely bounded implementation, research and mechanical refactors** once the design and
  acceptance are already decided. It may suggest a concern, but a new architectural decision returns to the lead.
- **Haiku is a drift sentinel, not an architect.** A cheap Haiku pass may compare the live plan/brief, relevant
  contract, diff and report; flag missing boxes, changed invariants, unrun commands, stale references, duplicated
  owners or evidence that does not support the verdict; and maintain a concise handover/rule checklist for the lead.
  It does not design, choose trade-offs, weaken tests, accept pixels, or silently repair what it finds.
- **No trust compounding.** A weaker implementer does not audit itself, and one weak agent's summary is not used as
  another weak agent's source of truth. Successors read the owning docs and diff directly.

This containment is intentionally short. It exists to prevent large wrong turns, not to turn every small task into
ceremony.

### 1b. Standing helpers (operator, 11 Dec 2026)

Two helpers stand outside the roster cap on one condition: idle, they cost nothing. Neither runs unless a hook names it,
and a hook spends no model tokens: it is a local script that adds one line to the lead's context. Each trigger costs one
helper turn. If the lead measures either as wasteful or untrustworthy, both are dropped (operator's rule) and this
section records why. **The doc keeper is switched off (operator, 13 Dec: no delegation beyond the Haiku helper; kept
ready to turn back on, see its entry below).** The Haiku helpers went on 20 Dec (operator: "minimal and helpful"): the
rules check and the compaction line now spend no model tokens and deny nothing.

- **Wiring (durable since 12 Dec).** The script is versioned in this repo: `.claude/hooks/srpss_helpers.py`. Its hooks
  block is `.claude/hooks/hooks.settings.json`; merge its `"hooks"` into this repo's `.claude/settings.local.json`
  (gitignored, per machine). The script keeps its state (`srpss_helpers.json`: the keeper's on/off switch, id and use
  count, the last synced sha) and its generated files in `~/.claude/hooks/`, outside the repo, and creates that folder
  on first run. To restore on a new machine or after a lost settings file: merge the block, then run
  `srpss_helpers.py init` (arm at `origin/main`) and `digest`. The hooks:
  - SessionStart with matcher `compact` runs `compact`.
  - PreToolUse on Agent|SendMessage|Bash|PowerShell runs `check`; PostToolUse on Bash|PowerShell runs `tested`.
  - PostToolUse on Bash|PowerShell runs `push`, only while the doc keeper is on: that block is the separate
    `.claude/hooks/doc_keeper.hooks.settings.json`, merged when the keeper is enabled and removed when it is not.
  - SubagentStop runs `substop` (a helper that ends its turn only to wait on a run is told once to wait in the
    foreground instead: every helper stop wakes the lead's far larger context).

  The script's docstring lists its commands: `digest`, `enable doc_keeper` / `disable doc_keeper`, `set doc_keeper
  <agent id>`, `clear doc_keeper`, `init` (re-arm at `origin/main` after a gap) and `show`. An edit to the script is
  committed like any tool.
- **Looking up code (16 Dec).** `python tools/code_lookup.py NAME [NAME ...]` answers what a search and the two or three
  reads after it answer, in one call; a path gives that file's outline. Put every question you already have into one
  call. Measured over 60 transcripts (15,919 turns): half of all turns only navigated, 44% of the spend, and 73% of the
  spend was turns re-reading their context; an extra turn costs about as much as 3,000 newly read tokens, and a search
  returns about 700. The `check` hook says this once to each context that greps for a code name.
- **The LSP enforcement kit was looked at and not installed (16 Dec; `nesaminua/claude-code-lsp-enforcement-kit`).** It
  refuses greps and whole reads to push a language server, and a refusal is an extra turn, the dear part. Its patterns
  know TypeScript folders and files only, it needs Node (not on this machine), and it adds a process to every search.
  Searches for a code name alone are 3.4% of tool output, so even a free, perfect language server would save 1 to 3%.
  Claude Code's own LSP tool wants a file and a position first (a turn more) and by default reports type errors after
  each edit. Look again only if the cost of a turn changes.
- **Plan outline.** `srpss_plan_toc.md` sits beside the script, generated, never edited by hand: the plan's headings
  with line numbers, rebuilt at each compaction. (`srpss_digest.md`, the memory digest the Haiku check read, is still
  built by `digest` but nothing reads it.)
- **Rules check (12 Dec, the operator: "remind you of relevant memories/rules you are leaving out"; rebuilt 20 Dec).**
  The PreToolUse `check` uses no model and denies nothing but an untested push (section 1).
  - An Agent work brief gets the standing rules appended (`CORE_RULES` for every brief, then each `TOPIC_RULES` line
    whose words the brief uses: presets, cadence, reactivity, saver runs, windows, pictures, proof presets and uplift,
    Extruded Bubble, docs, media, worktrees, Linux, `--isolated`), through the hook's `updatedInput`. The helper reads
    them; the lead neither resends nor waits. A rule that every helper should meet goes into those tables, short.
  - A Bash or PowerShell command or a SendMessage gets a one-line reminder of a slip it commits: a polling loop, a
    saver run without `--hidden`, a whole-suite run, `--isolated`, a forced `QT_QPA_PLATFORM`, a doc edit that does
    not normalise CRLF.
  - Lookup types (Explore, web-fetch, claude-code-guide) get nothing appended. `[rules-ok]` skips the hook.
  - Why: the Haiku check (12 to 20 Dec) cost 50 to 70k tokens and a denied resend per brief, and named rules from
    stale memory as often as missing ones.
- **When the keeper fires (lead's call, 11 Dec: a push is the moment main changes, but one sync per push over-fires
  under commit-and-push-every-time).** The unsynced range on `origin/main` counts commits that are not `Docs sync` and
  touch something besides the three kept docs (the lead's own upkeep of them cannot leave them stale). A push fires the
  keeper when that range deletes or renames a tracked file (dangling pointers, the commonest staleness) or holds six
  counted commits; a smaller range waits, and the next compaction line flushes it, because the lead rereads the docs
  then. A range with nothing counted is marked synced without a word.
- **After compaction (20 Dec).** The `compact` line tells the lead to reread only what the task in hand needs: the
  plan's order entry and its box (the outline gives line numbers), `handoff.md` if present, and the memory files whose
  index lines bear on it. No helper agent.
- **Doc keeper: off since 13 Dec (operator).** Its switch lives in the script's state (`enabled`, default off), so
  neither a push nor a compaction line names it, and its push hook is unwired. To turn it back on: merge the
  `"hooks"` of `.claude/hooks/doc_keeper.hooks.settings.json` into `.claude/settings.local.json`, then run
  `srpss_helpers.py enable doc_keeper` (it re-arms at `origin/main`, so no stale backlog fires). `disable doc_keeper`
  and removing that block turn it off again. While it is off, the lead keeps `Index.md`, `Docs/Contracts.md` and
  `Current_Plan.md` current in its own commits.
- **Doc keeper (when enabled).** Sonnet 5.5, effort medium, general-purpose, `isolation: "worktree"`. Triggered as
  above. Spawn brief: "You keep `Index.md`, `Docs/Contracts.md` and `Current_Plan.md` free of staleness after the lead's
  pushes. Each request names a range `old..new` on main. Per request: `git merge --ff-only main` in your worktree (your
  merged commits are already in main); `git log --stat` and `git diff` the range; grep the three docs for every path,
  section, box, symbol and term the range touches and read only the hits' surroundings (never the docs whole). Fix only
  plain staleness the range causes: a pointer to a moved, renamed or deleted file or section, a landed box still open or
  a done paragraph left behind, a figure or fact the diff contradicts. No new rules, no rewording, no design or priority
  calls: each of those is one line in your reply. Follow `Docs/Guardrails/Agent_Worktree_Rules.md`. One pathspec commit
  `Docs sync old..new: <what>`, never push. Reply in at most 10 lines: the sha and what changed, or 'no staleness' and
  no commit." The lead merges it with `git merge --no-ff` (section 6; a fast-forward or a cherry-pick leaves no merge
  commit, and `agent_handover.py --retire` then refuses the worktree) and pushes it with its next batch. The hook counts
  neither merge commits nor `Docs sync` ones, so there is no loop.
- **Rotation.** The hook says when a helper has served eight triggers: retire it after that answer, `clear` its role,
  and the next trigger spawns a fresh one (the keeper's worktree goes through `tools/agent_handover.py --retire`;
  never remove a worktree holding a junction). A helper that reports about 150k context is retired the same way.

## 2. Where everything is

| What | Where |
|---|---|
| The work and its [checklist policy](Documentation_Maintenance.md#live-plan-and-task-checklists) | `Current_Plan.md` and the linked subject checklist |
| What the agents must do and must never do | `Docs/Guardrails/Agent_Worktree_Rules.md` |
| State of every agent worktree; saving an interrupted agent's work | `tools/agent_handover.py` (section 5) |
| An agent's progress journal | `<worktree>/.artifacts/handover/JOURNAL.md` (ignored by git) |
| Agent worktrees and branches | `.claude/worktrees/agent-<id>/`, branch `worktree-agent-<id>` |
| Every tool and harness: path, purpose, flags, who may run it, outputs, retire candidates (kept current: whoever adds, renames or removes a tool edits its row in the same commit) | `Docs/Reference/Tooling.md` |
| Routing of the recurring regression, attribution and acceptance commands | `Docs/Reference/Harness_Index.md` |
| Real-display proof (lead only, Display 1 only) | `tools/d1_run.py` (`--list-displays`, `--help` holds recipes) |
| The saver where a secure saver runs (anyone; shown on no display): every change to Settings, links, display loss or exit that a locked saver meets | `tools/d1_run.py --private-desktop` |
| Evidence layout | `tools/artifact_paths.py`; kept evidence in `.artifacts/evidence/<area>/<topic>/<YYYYMMDD>_<label>/` (enforced; `areas` lists the vocabulary) |
| Historical bugs | `Docs/Historical_Bugs.md` and `Docs/Historical_Bugs/R-NNN_*.md` |

## 3. The cycle, step by step

1. **Plan first.** The live plan admits the task. Its owning checklist carries one box per step, starting with a
   root-cause box (the cause proved on the real product path, with a negative control), then the contract, the fix at
   the owner, the guard test, the evidence, the docs. Commit and push the plan before dispatching. A defect under about
   one agent-hour needs one box, no more. A box holds its verdict and evidence path; figures go in commits and evidence,
   never into the plan.
2. **Brief.** Short: "read `Docs/Guardrails/Agent_Worktree_Rules.md`, then `Current_Plan.md` item X and its linked
   section Y", plus only what the item cannot say (the review point where it must stop, files another agent is in,
   anything the operator said that day). Never restate the environment rules. Never narrow or rewrite a proof in the
   brief from memory: before writing one, open the owning checklist for the change's kind (a port:
   `Native_Port_Playbook.md` sections 1, 2 and each section 3 primitive it uses, and `Native_Parity_And_Timing_Proof.md`
   section 3's "A port" list (or "A transition port") and its section 5 row; an optimisation or core change: section 3's
   table and regression-guard rule) and name it in the brief ("its proof is that list, every bullet"), so the agent
   reads the documented list, not the lead's summary of it. The plan box (or the brief, where the box cannot) must also
   carry these, because the agent never sees the lead's memory (22 Nov: all four were missing from the N5.2f hitch brief
   and the Extruded Bubble defect briefs):
   - **The operator's defect, restated plainly** (no need to quote exactly; operator, 28 Nov), keeping its key nouns,
     how they see it (preset, camera, music, what they do: "orbit Preset 9 with music", the flickering starfish of
     emission) and how much it matters. Never reduce it to a search the agent can satisfy without seeing it.
   - **Keep every run:** each run's trace and session folder are copied out before the next run.
   - **Load:** the operator's own running load is no load run; measure under it, never wait for a quiet machine. The
     one exception is the lead's: a take that truly needs a quiet machine (a clean A/B the load would spoil) is asked
     for by pop-up (AskUserQuestion), so the operator can pause theirs, and the agents' GPU work pauses with it
     (operator, 19 Dec).
   - **Scope by cause, not by file:** fix the cause at its owner wherever it lives; never "if it is X's". Stop only
     for `native/core` C++ the brief does not cover or files another agent holds.
   **Before sending, check the brief for contradictions** against `Docs/Guardrails/Agent_Worktree_Rules.md` and the
   proof guide's load and run rules. An agent that meets two rules that disagree follows the stricter one and stops,
   which is how the N5.2f hitch was left attributed but unfixed.
3. **Dispatch** with `isolation: "worktree"`, the slot's `model` and `effort`, after the rules check (section 1b).
   The brief's first step is `F:/Programming/Apps/ShittyRandomPhotoScreenSaver/.venv/Scripts/python.exe
   tools/worktree_prepare.py` from the worktree: the harness makes the worktree without git's `post-checkout` hook, so
   it has no recordings or native module until then (19 Dec: an agent copied the module by hand, the recordings
   unlinked; the same script then prepared it at once).
   The item's own plan box names the work as in flight, never the agent id or model (`tools/agent_handover.py` lists
   the worktrees).
4. **While it runs:** do not poll. If it seems stuck, `tools/agent_handover.py <worktree>` shows its journal,
   commits and live processes.
5. **Report.** It answers box by box. Check it against the diff, never on trust (section 4).
   - **The lead's look comes first** for anything visible: a 3x contact sheet of the named area, judged before any
     audit is spent. A failed look goes back to the same builder with what it must show.
   - **Then the independent audit** (section 4): the diff, numbered questions, "read, do not run". Its findings go back
     to the same builder by SendMessage (it holds the context; a fresh agent would rebuild it). A fix round that adds
     substantial new logic (new geometry, a new owner, a new lifecycle) gets a delta audit of that range only (12 Dec:
     Auto-Zoom's delta audit found the content volume missing two offsets the fix round had introduced); a small fix
     round the lead reviews itself.
   - **Calm-machine hold:** when the lead needs the machine quiet for timing runs, the brief or a message says "no
     tests, runs or captures until the lead says go"; reading, design, docs and code continue, and the lead sends "go"
     when its runs end.
6. **Merge** (section 6; the item's focused tests run on the merged tree before the merge commit, and the landed box is
   deleted in that commit), retire the worktree with `tools/agent_handover.py --retire` (it copies the evidence first),
   trim the copied evidence to what the report cites, delete the landed boxes from the plan, write what the audit left
   open as new boxes, push.

### 3a. The lead's gates (operator, 29 Nov: "you are the orchestrator"; I cannot always catch this)

The rules in 7a already said most of this. The failures came from not applying them at the moment of dispatch:
- 28 Nov: "the fast hashes cover L" was asserted unchecked, and EB's L runs re-drew Python for 3.9 h.
- EB's port: five agents, with reruns after each C++ change.
- 29 Nov: N5.5's first port box had no proof economy.
- 29 Nov: the proof-economy rule, as first written, could push agents toward debt.
- 29 Nov: the baseline capture was briefed with no size and no thought for its later use. It ran 1 h 40, a third of
  it OpenGL runs that could not judge anything, and every compare would have cost the same again.
- 29 Nov: the lead let that run continue because it "was nearly done".
- The restricted-tool test was carried as open through two summaries and never done.

The operator caught five of these. Prose rules did not hold, so these are gates with an output someone can see:

1. **Pre-dispatch gate, written into the plan box before the brief goes.** Five answers, one line each: what runs,
   how many and for how many minutes; how the output is used later and what each use costs; which runs cannot judge
   anything (cut them); what the cheapest everyday check is (make it the default, with the full set once per pass);
   whether any limit bends the design toward debt. A box without these lines is not ready to dispatch. A one-hour
   defect box needs only the first line.
2. **Guards in the tool, not in the brief** (mistake-proofing). A long-running tool prints its runs and estimated
   minutes before it starts. Over about 10 minutes, it refuses without an explicit `--full` and prints the scoped
   command (thresholds and triggers: `Fast_Reactivity_Baselines.md` 1.1). It refuses a run that cannot judge.
   Practitioner guidance on agent cost agrees: gate before the run; a report afterwards is no control.
3. **Stop-loss at every notice.** Each agent notice or operator message asks of every running job: is its remaining
   output still needed? If not, stop it now. A finished fraction is no reason to continue, and stopping never waits
   for a run to end.
4. **Check before asserting.** A claim about what a tool or a proof covers (the hashes, a cache, a guard) is read
   from the tool's help or source before it goes into a plan, a brief or a reply. "I believe" is said as such.
5. **Open items either get done or get closed.** A lead "open" line that survives one summary gets a box or a ruling
   ("not pursued", and why). It is never carried a second time.
6. **Pre-mortem line in each brief:** "the likeliest waste here is ...", with the guard against it. Specification
   gaps cause most multi-agent failures, and they need structural fixes, not more prompt text (Cemri et al., "Why Do
   Multi-Agent LLM Systems Fail?", MAST, 2025).

## 4. Audit checklist (every merge; an audit agent only where the risk pays)

An audit agent is scaled to risk: core, lifecycle and concurrency changes get one; small slices are batched into
one audit; docs, tests and tooling merges get none (the lead's own check below suffices).

- The report against the owning checklist named in the brief, bullet by bullet (each layer, each reaction mode,
  each tool the list names): a bullet with no figure in the report is not done, whatever the verdict line says.
  Check against the checklist for the change's kind even when the brief named none. Read each figure, and frames
  judged against frames held, from the cited evidence file, never from the report text.
- Each box claimed done: find it in the diff; run its tests on the merge, not only on the branch (skip the rerun when
  `git log <branch>..main` is empty: main has not moved since the branch was cut).
- A negative control exists for every new test and the agent says how it saw it fail.
- **An operator-reported defect is never closed as "no defect" or "not reproduced".** If the report says so, the
  reproduction did not match what the operator described (preset, camera, music, action): send it back with the
  operator's words, or reproduce it yourself. Never ask the operator for footage or legwork the harnesses can do
  (22 Nov: the Extruded Bubble "starfish" and stream speed were both real, R-250 and R-251).
- **A report that stops at attribution** while the cause is fixable is not done: send the fix back to the same
  agent, unless the cause is C++ outside its brief.
- Caller sweep: a changed shared owner (DisplayManager, a runtime, a settings owner, the frame codec) has every
  test file that names it run.
- Pixels: open the "open first" sheets yourself. A new control, row or list is compared side by side, at the same
  scale, with an existing themed sibling: font, weight, size, spacing, colours, states.
- **Settings:** a diff that reads, writes, adds or migrates a setting is read against the rules table and "Refuse on
  sight" of [Settings architecture](../Architecture/Settings_Architecture.md); a raised cost contract or a new guard
  exception is sent back.
- **Presets:** grep the diff for preset names. Anything that lists, records, counts, guards or compares the
  shipped presets is rejected (`Docs/Guardrails/Visualizer_Presentation.md`, first section). Presets are authored,
  mutable and exchangeable; a stored selection that no longer resolves falls back quietly.
- No environment-variable flags, no new timers or polling, nothing per frame at rest, no teardown and rebuild where
  a live owner can be retargeted, the protected clip commits untouched.
- A behaviour the operator accepted earlier is not changed silently: check the plan's "accepted" notes; a change
  goes into section 2 "Changed on ..." once.
- Historical-bug numbers: agents write `R-NEW`; the lead assigns the next free number at merge, one at a time.

## 5. Usage limits, cut-offs and session changes

Agents can stop at any moment, and **an agent of an earlier session cannot be resumed** (SendMessage fails with
"no transcript"). Their branch, their uncommitted files and their journal are what survive.

- **Read the plan limits every turn** (`mcp__ccd_session_mgmt__get_usage`: the 5-hour, weekly and Fable windows,
  percent used and reset time; operator, 13 Nov).
  - **At 85 % of the 5-hour or weekly window:**
    - tell every running agent to checkpoint now: a WIP commit of everything on disk, plus a journal entry with
      the exact next step and the numbers measured so far;
    - run `tools/agent_handover.py --commit` from the main checkout. It saves each worktree's uncommitted work
      as one "WIP (handover)" commit on that agent's branch.
  - **At 90 %:** no new dispatch and no new build round.
  - **A usage-limit warning:** the same as 85 %. Write the handover state into the plan: one box per interrupted
    agent, with its branch, last commits and what is left.
  - **The weekly ceiling (operator, 8 Dec 2026):** the cap the operator sets that week (95, 97, 99 % or other) is
    a gentle handbrake, not a cliff. Below it, work as usual; captures, measurements, tests, docs and plan records
    are cheap and project critical and continue even past it, each stored, checkpointed and documented so nothing
    is paid for twice. When the ceiling itself is reached (the operator names the handoff point; 8 Dec: 99 % that
    session), the lead writes three things, none tracked by git (both files are gitignored):
    1. `WeekHighlights.md` at the repository root: the previous week's new gains and features in non-technical
       terms, from the commits and diffs.
    2. `handoff.md` at the repository root: for a new session to pick up the work, the lead's thinking and
       workflow. The session that reads it deletes it afterwards.
    3. The upcoming tasks in order, with a rough percentage of progress for the one in hand (in `handoff.md` and in
       the closing message).
- **After a cut-off in the same session:** always resume the same agent with SendMessage, and tell it about any handover
  commit. Never start a fresh agent for the same task unless its context is over about 200k; then start a fresh
  successor from its journal, per 7a. Its transcript holds the analysis. On 13 Nov a fresh start threw away an Extruded
  Bubble agent's reading, after its empty worktree had been cleaned up.
- **Every brief requires:**
  - a WIP commit at least every 20–30 minutes of edits, even mid-step;
  - evidence and baselines written to disk the moment they are measured;
  - a "next step" journal line before any long run.
- **In a new session:** run `tools/agent_handover.py` first. For each interrupted agent dispatch a successor whose
  brief starts with "run `git merge <branch>` first, then read `<worktree>/.artifacts/handover/JOURNAL.md` and the
  branch's last commits; check that what it marked done really is". The tool prints that line.
- The tool also lists agent branches that are not merged into `main` and have no worktree any more, so a branch
  left behind by an automatic worktree clean-up is never forgotten.
- Never delete a worktree or branch before its work is merged or deliberately abandoned (say which in the plan).

### 5a. Getting information from agents, live and dead

**A live agent** (started in this session, running or stopped):
- Ask it: `SendMessage` to its id resumes it with its whole transcript (a stopped agent restarts; a running one
  reads the message at its next tool call). Ask specific questions; it answers from what it read and measured.
- Its state without disturbing it: `tools/agent_handover.py <worktree>` (journal, commits, uncommitted files, live
  processes), `git log main..worktree-agent-<id>`, `<worktree>/.artifacts/handover/JOURNAL.md`, its evidence under
  `<worktree>/.artifacts/evidence/`.
- Never read its task output file (the `output_file` the Agent tool returns): it is the full JSONL transcript and
  floods the lead's context. Its final report arrives as the completion notice.
- A Codex job: `wait_for_job` returns its final response; a follow-up is a new `start_job` with `previous_job_id`.

**A dead agent** (an earlier session, or killed): it cannot be resumed (SendMessage fails with "no transcript").
What survives, in order of value:
1. Its branch's commits and its uncommitted files: `tools/agent_handover.py --commit` saves the latter as a
   "WIP (handover)" commit; the tool also lists merged-nowhere branches whose worktree is gone.
2. Its journal (`<worktree>/.artifacts/handover/JOURNAL.md`): the next step and the numbers it measured.
3. Its evidence under `<worktree>/.artifacts/` (scripts, JSON, stills).
4. Its transcript: `~/.claude/projects/<project>/<session-id>/subagents/*.jsonl`. Search it (grep for a file
   name, an error, a figure), never load it whole; `mcp__ccd_session_mgmt__search_session_transcripts` searches
   whole sessions. Use it to recover a finding the journal lacks, not to replay the work.
A successor's brief starts with "run `git merge <branch>` first, then read the journal and the branch's last
commits; check that what it marked done really is" (section 5).

## 6. Merging

- **The lead's own scripted edits keep LF** (11 Dec: the lead's `Path.write_text` turned five docs CRLF in the working
  copy; `.gitattributes` kept the commit LF, which is all it covers). `Agent_Worktree_Rules.md`'s line-ending rule binds
  the lead too: `write_bytes`, or `newline="\n"`, never a bare `write_text` on Windows.

From the main checkout, on `main`:

    git merge --no-ff worktree-agent-<id> -m "Merge <what landed>" -m "Co-authored by an incoming existential crisis."
    (run the item's tests on the merge)
    git fetch origin; git log main..origin/main      (empty: just push; otherwise pull, then push)
    git push origin main
    .venv/Scripts/python tools/agent_handover.py --retire agent-<id>

`--retire` copies the worktree's whole evidence tree into the main checkout (never overwriting), refuses an unmerged
branch, uncommitted work or a live process, and only then removes the worktree and its local branch. A remote
`worktree-agent-*` or temporary experimental branch is also disposable once its work is merged or explicitly abandoned:
prune the remote ref after that decision instead of letting GitHub become a branch graveyard. Never batch delete remote
branches while any are still candidate recovery sources; `main` and tags are not part of this cleanup.
`--retire agent-<id> --keep <paths file>` copies only the paths the file lists (one per line, relative to the worktree's
`.artifacts`; a missing path refuses the retire), so the report-cited keep group is copied and the rest never lands
here. Before recording a branch as merged with `git merge -s ours`, run `git log --oneline main..<branch>`: it must list
only that branch's own commits, whose content is already on main. If it lists another branch's commits (an agent merged
a work-in-progress branch), never use `-s ours`: git would then treat those commits as merged and silently drop them
from the later real merge. **A throwaway worktree of your own** (an old core
held open for a comparison) gets the same links in `.artifacts/` from the checkout hook (`evidence`, `scratch`, `webp`):
remove those three links by name first, then `git worktree remove` it, since a removal on Windows can delete through a
link. Its `release/native_module` is copied in by hand when it stands on another drive. Never remove an agent worktree
with a bare `git worktree remove --force`: its evidence is
untracked and is deleted for good (the 1C.4 comparison sheets were lost that way on 12 Nov). Trim the copied evidence to
what the report cites afterwards. `git pull --rebase=merges` can fail on a long merge-commit subject ("Filename too
long" on `refs/rewritten/...`): `git rebase --abort`, then fetch and push or merge origin instead.

Commit messages end with the trailer above and carry no AI attribution. The operator's own edits (presets,
defaults, the installer script) are committed and pushed at once, silently.
- **The operator's main folder is never left behind GitHub (operator, 16 Dec 2026: "Why would you leave the local repo
  behind github like a lunatic?").** A lead who works in a worktree pushes with `git push origin HEAD:main`, which moves
  nothing on disk where the operator runs the app. The same step then updates that folder:
  `git -C <main folder> merge --ff-only origin/main` after a fetch, and a look that it is clean and level. Work moved
  from the main folder into a worktree leaves no copy there. Anything found uncommitted in it is checked first: the
  operator's own edits are committed, a superseded copy of the lead's goes into a labelled stash, nothing is thrown
  away. The cost of leaving it was the Bead: finished, pushed and missing from the operator's Studio.

## 7. Hard limits the lead keeps

- Displays may be unavailable (operator, 12 Nov: "display availability may be on/off later on ... work with what
  you can"):
  - Before a D1 run, check the display exists (`tools/d1_run.py --list-displays`). If it is not there, the run
    stays a pending box and holds nothing.
  - Offscreen work goes on: hidden GL, the harness's hidden hosts, Vulkan offscreen targets, showcase WebPs and
    identity harnesses.
  - Every GPU timing or memory figure records whether the displays were on, and is compared only with figures taken
    in the same state.

- Display 0 (the operator's primary): rare. The lead may use it only for a specific check nothing else can make
  (operator, 12 Nov: "you can use Display 0 again when you need to", then "The permission is still rare. Do not make
  display 0 part of automated tests and use it rarely as possible"), through `tools/d1_run.py --allow-primary`, bounded,
  the reason in the run's label; never in a test, recipe or automated run; agents never take it. Bounded runs on Display
  1 are the lead's, through `tools/d1_run.py`; agents never show a window on a real screen.
- Load runs (game60): lead only, at most 10 minutes in total, with nothing else running; when a take needs load and
  none is running, the lead uses it without asking (operator, 12 Dec; `Docs/Guardrails.md` owns the rule).
- Builds only through GitHub workflows (`tools/github_remote_build.py`), never on this machine's resources; agents never
  build. Local frozen builds, local installer compiles (Build Runner's Inno step) and the Reddit Helper's local build
  stay the operator's own to run.
- Linux remains bounded best effort, with Debian WSL2 available for actual local tests. The former native-port
  global gate is complete; follow `Linux_Plan.md` only for residual Linux-specific work and
  `Docs/Guardrails/Linux_Compatibility.md` for the Windows continuity/isolation contract. Lead owns WSL lane
  admission, exact revision staging, bounded hidden verification, evidence and Debian-only cleanup when safe;
  commands and limits are in `Docs/Guides/Linux_Guide.md` §10. Native compilation stays GitHub-only and
  frozen/visible/load permissions remain unchanged. Physical Linux desktop validation may remain pending and does
  not reorder the Windows/Settings queue. At every merge Windows remains independently buildable/runnable with
  coherent source and accepted native artifacts.
- Verification is the lead's job: what can be proved by a harness, a hidden run, a Display 1 run or a frozen build
  is proved, not handed to the operator; what has no simple test goes to the Watchlist and holds nothing open.

### 7a. Staying on course and spending lean (operator, 21 Nov 2026: 30 % of a week's quota in a day, much of it astray)

- **The machine is shared** (operator, 22 Dec). Count what the agents run before starting anything: at most three test
  processes from the lead with agents busy, and every brief carries the 6-worker cap (the brief hook adds it). A hung
  process is a finding: dump it (`run_chunked._write_windows_timeout_dump`), say who follows it up, then stop it.
- **Critical path only.** Before every dispatch, name the critical-path item it serves: the next port, a core feature
  a port needs, an open blocker, an acceptance, or the flip. If it serves none, it is a backlog box, however
  interesting its root cause. A non-blocking residual on an accepted or low-priority mode never gets a slot, an agent
  or a build (21 Nov: chasing Spline Curve's residual cost a Medium slot, two builds and a core change re-proved on
  every mode). Weigh a fix's blast radius against its priority.
- **Compaction by size: about 400k tokens, 500k for Opus 5.5** (operator, 6 Dec: "Set your context to 400k/40"; the
  500k is the operator's of 16 Dec, for the lead and any Opus helper, a per-model entry in the same user settings that
  overrides the general one; the global `CLAUDE.md` states both. The 400k replaces 27 Nov's
  250k, which replaced 60/70 % of the window). Over 76 agents (17-27 Nov), 76 % of weighted spend was cache re-reads:
  every turn re-reads the whole context, and agents ran at 400k on average and peaked at 650-780k under the 70 %
  override on a 1M window. The operator's user settings set `"autoCompactWindow": 400000`, shared with agents (11 Dec;
  it replaced the `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=40` env, which the lead's desktop session never honoured: it
  reported 97 % on 27 Nov and again on 11 Dec). The lead still reads its own context with `get_usage` each turn; if
  it passes about 400k uncompacted, the setting is not honoured and the lead asks the operator to compact. An agent
  close to completion is left to finish instead, and an agent that will not
  be used again is never compacted. Journals, the plan and evidence on disk carry what compaction drops; keep the
  item's plan box current.
- **Turns per brief, not context size** (lead, 28 Nov, operator's question "is rebuilding context worse?"; 29
  agents, 122M weighted tokens, script over the subagent transcripts). A fresh successor rebuilds its context for
  120-135k (1-3 % of its own spend). The 41 compactions cost 5.9 % directly, plus 305 re-reads of files already read
  (27 % of all reads, mostly in the two longest agents). The fixed prefix (system prompt, every tool schema incl.
  unused MCP tools, memory index: about 58k, measured on an empty Haiku agent) is 27 % of all spend. Three agents with
  488-1018 turns were 39 % of it. A bigger window is worse: the average context per turn is about (58k + cap) / 2, so
  a 500k cap reads about 80 % more per turn to save under 10 %, and quality falls with input length (Chroma "Context
  Rot", 2025; arXiv 2510.05381). So: one brief is one box or one defect with its stop point; an agent that has
  compacted twice is retired at its next stop and a fresh successor starts from its journal; long proof sweeps stay
  on the cheap slot. A restricted-tool agent definition (to drop the 58k prefix) was
  not pursued (operator, 29 Nov: no experiments that would be a waste).
- **Mechanical proof sweeps go to the cheap slot** (lead, 27 Nov). Once a box's design, root cause and fix are done and
  one take of its proof has passed, running the named commands over the remaining takes, keys and APIs and collecting
  the figures is mechanical. Hand it, with the branch and journal, to the Workhorse. Opus keeps any failure the sweep
  finds. Turns are the cost (every turn re-reads the context), and a sweep is many turns of little reasoning.
- **No ticket system** (lead, 27 Nov, on the operator's question). The plan as live checklists already acts as the
  ticket store. Agents read only their box: in the 17-27 Nov transcripts, the plan slices read were a few percent of an
  agent's context. An external tracker would put its tool schemas into every turn of every agent and split the one owner
  of open work. What costs is turns times context (above), not the plan's size. Beads (`bd`, 28 Nov, operator's
  question): a CLI, so no schemas, and its dependency graph's `bd ready` is neat, but it targets none of the measured
  costs (prefix, turns per brief, compaction re-reads) and would move open work out of the plan; not adopted. Revisit
  only if the lead's own plan reads become a measurable share.
- **Resume or fresh, by the agent's context size.** Resuming an agent after a long wait (a GitHub build, a lead run)
  writes its whole context to cache again. Resume related work when the agent's context is small (under about
  200k); otherwise start a fresh agent whose brief starts from the branch and journal (section 5's successor line).
  This refines "related work continues" below; it does not replace it.
- **Related work continues; unrelated work starts fresh.** An agent's every turn re-reads its whole context. Next work
  that builds on what an agent already holds (its branch, its findings, the proof of its own change) goes to that agent
  by `SendMessage`; it compacts itself by size (section 7a). Unrelated work gets a fresh agent with a
  short brief (section 3), never a resumed one carrying another item's context. Interim "waiting" notices need no reply;
  follow-ups go only when they change what the agent does.
- **Proofs after acceptance are regression guards.** A core change re-proves only the modes it is likely to touch;
  all modes only after major work or a likely knock-on (`Native_Parity_And_Timing_Proof.md` section 3 owns the rule).
- **Unattended runs need no quota.** A headless check, a cost round or a live run that only needs its results read
  later starts as soon as the machine allows, not when a slot or a usage window frees.
- **The lead's own context.** The lead's turns cost the most. No check-in turns that only restate status; batch
  merges, plan edits and pushes into as few turns as the work allows.
- **Proof economy.** Cached Python references are keyed on what draws them (shaders, renderer, settings), never on
  judge or tool code, so tool merges never force redraws; one agent builds a reference per change and the others
  reuse it; changes run with `--against`, full sweeps only at acceptance; trim a proof to what the merge needs.
- **Builds.** Batch C++ changes so one GitHub build serves several; reserve each C++ branch's ABI number in its plan
  item at dispatch, beside the agent id, so two branches never claim one; build main once after a batch of C++
  merges, not after each.
- **Usage protocol** (section 5) still binds; check `get_usage` before each dispatch, not only at the end of a turn.
- **Never throw away valuable work.** When a direction is stopped (wrong priority, a usage cut), what it built and
  proved is committed, kept on its branch or merged when it is sound and nearly done, and written into its plan box with
  what remains; root causes, harnesses, controls and evidence are never discarded. Stopping spend means parking, not
  deleting; a parked branch is never `-s ours` merged over or retired unmerged.

## 8. Native core work (C++; `Docs/Tasks/NativeCore.md`)

Added 12 Nov 2026 with the native core's direction (`Docs/Future_Work/Native_Core_P3_Decisions.md`, D5 to D11).

**The port is finished and Vulkan is the product's default.** The lines below on both backends, the twin on the other
backend, the flip and the two tracks bind only a change to something OpenGL still draws. New work is Vulkan only, with
no OpenGL version, proof or cost figure ([Vulkan first](../Guardrails.md#non-negotiable-boundaries), operator, 17 Dec).
An agent still never shows a window.

- **Compiling the native module goes through GitHub workflows** (operator, 12 Nov 2026: "you are allowed to
  build as long as you use github workflows to do it. This is authoritive."). The audit proposed that agents
  compile the module in their own worktrees with the scripted CMake step; that is *not* in force: no local
  compile exception is added to `Docs/Guardrails/Agent_Worktree_Rules.md` without the operator's explicit yes.
  A C++ slice's module is compiled by a GitHub workflow for a pushed ref (`.github/workflows/native-module.yml`,
  built in N0.9 on 12 Nov; the harness proofs N0.6 and N0.7 ran through it). The artefact is downloaded into the
  worktree (`Docs/Guides/GitHub_Remote_Build.md`, "The native core module"). The lead pushes the agent's branch and
  runs `tools/build_runner.py --mode github --run --select native_module` from that worktree: the product's native
  core `native/core`, landing in `release\native_module\`.

  Agents never start a build, remote included. The lead's frozen products and installer payloads go through
  GitHub; the operator may compile locally (including the installer, since no installer is compiled on GitHub).
- **A built module draws a real frame before anyone takes it** (22 Dec: ABI 85 passed every unit test and refused every
  upscaled frame, a black scene in main, and an agent had been told to take it). The lead draws the affected scenes at
  3840x2160 with each method, reads the core's own reason and counters, looks at the pictures, and only then names the
  module by its hash. The change's test draws a frame at an awkward size; parsing a declaration proves nothing.
- **Port briefs cite playbook sections, not restated rules**: `Docs/Guides/Native_Port_Playbook.md` holds the port
  checklist, the standard proof and each primitive's contract, traps and proof; a brief names the sections it uses.
- **A port is audited on both backends.** Beside section 4's checks: the OpenGL parity record against the Python
  renderer, the Vulkan record against the native OpenGL result (hidden host), the thread probe (no call with a
  Python thread state), GPU time per pass, and the Python renderer deleted in the same change (a transition's at
  the background family's switch). A port with one record is not merged as done.
- **Vulkan in a real window is the lead's alone** until the flip: the rehearsal (decision D10) runs through
  `tools/d1_run.py` with the diagnostic backend switch, on Display 1, bounded, once per port; layer T's Vulkan live
  run is that rehearsal, not a second run. Agents prove Vulkan in hidden hosts only.
- **A native route beside QRhi needs its line first.** An agent that wants raw Vulkan or raw OpenGL for a pass
  stops and reports the measurement; the lead admits it as one of D5.3's services (with its twin on the other
  backend) or refuses it. The same holds for anything that would run on Vulkan only.
- **Qt is upgraded only between stages** (decision D11), by the lead, through the scripted step; never inside an
  agent's item.
- **Two ordered tracks, one High slot each,** once the substrate exists (modes; the background family), and a
  primitives track that never holds the flip. A track's next port's C++ is dispatched only when its last one is
  merged; its reading, research and design boxes may start as soon as the last port's code is merged.

- Retiring a worktree also deletes its remote branch when the lead pushed it for a GitHub build
  (`git push origin --delete <branch>`); old branches are archived as `archive/<name>` tags only when they hold unported
  work (13 Nov: the Linux branch).

### 8a. P1 spike build retirement (16 Nov 2026)

The `native_spike` selection is retired. Build the product core only with
`tools/build_runner.py --mode github --run --select native_module`; the workflow accepts `native/core` only.
`native/spike_p1/` remains historical source evidence. Its useful remaining device/translucency proof now belongs to
`native/core/python/host_check.py` and `composite_check.py`; the maintained commands and visible-proof limits are in
`Docs/Reference/Harness_Index.md`. The external validation-layer directory keeps its existing name.
