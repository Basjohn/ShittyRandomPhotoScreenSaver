# Orchestrator handbook (read this first if you are the lead)

How the lead runs agents on this repository without losing their work. The agents' side of the same workflow is
`Docs/Guardrails/Agent_Worktree_Rules.md`; the work itself is `Current_Plan.md`. Written 12 Nov 2026 after a day in
which two usage cut-offs, a session change and duplicated historical-bug numbers cost work and time.

## 1. Roles and roster

**Current roster (operator, 27 Dec 2026; supersedes every earlier roster, slot table, cap and provider below until the
operator changes it).** Before it, the same agents were used over and over, in contexts far past the point where a
successor could have taken over, audits had slackened and agents went in circles: "an abomination". The lead stays on
extra effort. It is a pro-active orchestrator: it plans in detail what it understands, watches the agents' course and
turns them early, is critical of what they report, reviews with care and decides what merges and when, with the last
say after the operator. It writes down what it knows before a compaction (`handoff.md`, the plan). Small fixes,
debugging and research are its own. Beside it, each in its own worktree:
- **two builders at once, on medium effort,** for everything that is not in the next line, visual work included;
- **one builder on extra effort, only for** the cores, C++ and what is extremely delicate, foundational or tricky:
  mostly the player's core, and faults or improvements we find in the drawing core. Without such work the slot is empty.

**One task, one agent.** A new task always goes to a fresh successor with a short brief and the last one's handover
page, also when it is related. Only corrections to its own task, before that is merged, go back to the builder that did
it. Within a task a successor takes over at the next working stage once about 200k tokens are passed. A builder that
repeats itself or goes in circles is stopped, and the lead plans the task anew before anyone goes on.

**Side defects and quality of life run along all the time** (operator, 27 Dec): one of the two builders' next tasks
comes from [SideDefects](../Tasks/SideDefects.md) or is an improvement a user would feel, and every task is weighed by
what it does for the user.

**Nothing waits for the operator that we can settle** (operator, 27 Dec: "This project is largely automated. You have
permission. But stop hanging things on my plays"). A choice of look, a test file, a setting's start value is decided by
the lead, written down with its reason and shown afterwards. Sound may be played by the lead for a technical reading:
rarely, softly, in the background, and only our own program's sound is ever recorded.

Auditors, captures and runs do not count as slots, and one heavy visualizer job runs at a time. The auditors are:
- **the Auditor**: reads diffs against the plan's invariants, never builds;
- **the Visual Auditor** (it refutes each of its own findings on full-size crops and by measuring before it reports
  them): judges pictures the lead did not
  judge alone. It compares blind, area by area at 3x, against the goal picture and the last accepted version, with a
  score for each area. It is critical always and **very critical while a primitive's new proof preset is made or older
  presets are adjusted for its uplift**: anything below the mock's detail stays open, and only the operator closes it
  below the bar (Parity+). One-time agents only when the operator names them.

<a id="which-model-takes-which-role"></a>

**Which model takes which role. This table is the only place that names one** (operator, 23 Dec: "more durable
references that survive long term model releases and alternative providers ideally"). Everywhere else, in plans, briefs,
hooks, rules, code and notes, a role is named and never a model, a version or a provider. When a new model comes out,
only the last column changes.

| Role | What it needs | Today |
| --- | --- | --- |
| Lead | the strongest reasoning there is, on extra effort, and a judge of pictures | Claude Opus 5.6 |
| Builder of the cores | the strongest reasoning, on extra effort, only for the cores, C++ and what is extremely delicate, foundational or tricky (operator, 27 Dec) | Claude Opus 5.6 |
| Builder, two at once | the strongest reasoning, on medium effort: everything else, visual work included (operator, 27 Dec) | Claude Opus 5.6 |
| Visual Auditor | a critical second pair of eyes beside the lead's, on high effort (operator, 26 Dec, for visual results of every kind, the Visualizers' included). On 22 Dec the operator found 80 % of a lighter model's report wrong, so it refutes its own findings and the lead checks them in the picture | Claude Sonnet 5.6 |
| Auditor, the usual one | careful reading, on medium effort: every significant branch before its merge (operator, 27 Dec) | Claude Sonnet 5.6 |
| Auditor of complex work | the strongest reasoning, on high effort: the cores and what is as complex, nothing else (operator, 26 Dec) | Claude Opus 5.6 |
| Workhorse | no slot of its own since 27 Dec; mechanical sweeps and wide read-only audits, on medium effort | Claude Sonnet 5.6 |
| One-time audit of the architecture | another strong model than the lead's, only when the operator asks | Claude Fable 5.2 |

- **A changed level takes effect at the next successor,** never by interrupting a helper at work (operator, 25 and 26
  Dec).
- **Always the newest release** (operator, 21 Dec). A tool that takes only a family's name gives the newest one it
  knows, so each brief asks the helper to name its model in its first journal line.
- **A model of another provider can take any role** once the operator says so. It must be able to work in its own
  worktree, run commands and keep [the agents' rules](../Guardrails/Agent_Worktree_Rules.md); its first job is a small
  one that the lead checks in full. The rules, briefs and handover pages need no change for it.

**Agreed with the operator on 22 Dec 2026:**
- **Successors, not marathons.** An agent hands over at a stage's end in writing (what stands, what is open, what it
  learnt) and a fresh one goes on; the lead's own record is kept so that a compaction loses nothing.
- **Commit at every working stage.**
- **Motion and the 4K cost are planned from the first draft,** and the cost is measured with real music's load (Concrete
  Rain's figures were low until all 32 strikes a real song keeps were in them), with clock, power and what the helpers
  run beside every figure.
- **A mock is matched object by object:** one close-up pair for each object and each light, beside the mock's, before
  the whole picture is judged.
- **A fault is isolated by switching layers off** before anything is changed.
- **The operator's requests are written down with every detail,** in our own words as a rule (operator, 25 Dec). A
  quotation is neither demanded nor forbidden.
- **A rule the operator drops is gone; its opposite does not take its place** (26 Dec: they dropped the rule that they
  must be quoted, and we made one that forbade it, with a hook that refused commits). A correction is as large as what
  it corrects: one remark on one thing makes no general rule, no gate and no refusal.
- **Whoever finds a defect records it,** in the same turn, where the next one will look.

**Learnt from the first review of the helpers (23 Dec 2026):**
- **A brief's extras cost as much as its work.** The ten-mode flicker survey was the lead's own order; its commands
  alone took some 45 minutes of the first five hours while Smoke Signals and Crescent Gap waited. A survey nobody asked
  for is not in a brief.
- **A redesign shows a whole picture first,** before its page, tests and costs are finished.
- **A list of unlike jobs is split by who already has the files open,** not kept whole. Two helpers never share a file.
- **Audit pictures come in pairs.** A "before" without its "after" is not evidence.

**Learnt in the week that ended 25 Dec 2026** (assessed by the lead at the operator's request; each has cost or saved
real work that week):
- After a landing that changes shader packs, run `tools/regen_qrc.py` in the main checkout too. After a core or audio
  build, copy the modules into the main checkout's `release/` and into your worktree's in the same step: the loader
  refuses old ones. Nothing lands in the main checkout while a product build reads it.
- **A scene is built whole and rough before any part of it is polished** (26 Dec, the ice). Its film took some ten drawn
  rounds in three days while the parts that make the picture had none, and a page of ours had already said the film
  could not reach the mock. After two drawn rounds on one part the whole is judged again; the full proof is taken once a
  part, at its merge, not once a round; the operator sees the rough whole, not only the finished part.
- **A cure is asked one question before it is built: does the cause still exist afterwards?** The first cure for motion
  that grows coarse started the clock over; the operator asked "Is that really a root cause solution?", and it was not.
  The brief names the cause and says what will no longer be possible.
- **A red test is a fault of the product until its cause is read.** Nobody calls it harmless, or a wrong test, before.
  An Opus test the lead reported as a matter of when a song ends had found bursts of noise.
- **A figure told to the operator names its case,** and the everyday case is measured beside the hard one. "A drag costs
  the same as Native" held for coarse steps only and had to be taken back.
- <a id="plan-audit"></a>**Before every large plan item its plan is audited for traps, guardrails and rules** (operator,
  27 Dec). The usual Auditor reads the item against today's architecture and the planned one, and the lead checks every
  finding before the plan changes and before a builder gets it. It asks what today's way makes on the side that the new
  one skips; what happens in the middle of it (fullscreen and card, several displays, another view, a change of
  settings, music playing, the saver ended, saver and Dashboard at once, a lost device, a full disk, Linux); which rule
  it breaks; and what it contradicts. The example is Concrete Rain's
  [street kept on the disk](../Tasks/Design/Concrete_Rain_Handover.md#left-open): it sounded right and had ten traps.
- **Whoever did not build it audits it.** The three code audits and the audits of A3 and A4 found faults that every test
  had passed. Reading costs the machine nothing, so an audit is what runs beside a heavy visualizer job.
- **Branches land in slices.** Concrete Rain stood for days on a branch, and the operator could judge none of it in
  motion ("I cannot test things ever"). A branch that has not landed for a day is cut into what can land now and what
  cannot.
- **What only a machine far away runs is run nearby first.** Debian has the encoders or may get them, so tests that need
  them run there before a GitHub round of half an hour.
- **The fallback has one cheap guard, not parity.** Waveform drew nothing on OpenGL for two days; a test now links every
  mode's programs there. New modes, primitives and presets aim at Vulkan.
- **The whole suite runs once before an ordered product build,** when the operator allows it or is away. After a long
  time without it, it found three real faults among fourteen failures (a division by zero, a late first step, a key over
  a preview's edge); the narrow runs stay the everyday way.
- **A queued run has no `timeout` around it.** `run_turn.py` waits its turn, and the timeout kills it there without a
  word. The exit code of a piped command is the last part's: read the text.
- **A new lead session at the week's reset or a large stage's end,** from `handoff.md`, not a further compaction. After
  many compactions the summary alone, with every message quoted, was read again in every turn. What must last goes into
  the plan the day it is decided, so that the handoff only has to point there.

Primitive work runs without long pauses: the builder builds, the lead looks, the builder fixes, and the Visual Auditor
judges the stage. The operator sees milestones and accepts an older preset's change from before and after WebPs; nothing
waits on the operator between those. **It is good to show the rough whole early,** after about two rounds, with its
faults said, also when the auditor would wait: the ice preset was accepted after two rounds, where days on its film
alone had not got there (26 Dec).

No orchestration beyond this unless the operator says so: no second provider beside this one, no builders beyond those
above. An audit where a missed defect loses data or where owner/lifecycle code
changed goes to the Auditor. Check live quota before dispatch.

**Models and effort levels are never written in `Current_Plan.md`** (operator, 5 Dec 2026). A plan box names the
work, its risk and whether an independent audit is required. Which model takes it is decided at dispatch from this
section.

- **The lead** orchestrates, audits, reviews and plans. It owns `Current_Plan.md`, this handbook and the agent rules,
  merges every branch, pushes, and is the visual judge (renders it can make itself are never handed to the operator).
  Use the strongest reasoning model actually available and treat the roster above as the session authority; historical
  model assignments below are examples, not permission to trust a degraded model with unbounded architectural
  interpretation.
- **The one-time audit of the architecture** comes only on the operator's request, at a major milestone (for example a
  native core stage closing, a backend switch): one agent, a fixed question and a brief that names the few documents it
  may edit (the decision documents and the plan, never product code, tests or builds); nobody else edits the plan while
  it runs. Its decisions are written with their reasons where the brief says, and the lead reviews and merges the
  branch.
- **Successors at stage ends** (operator agreed, 21 Dec). A helper keeps its task until it is reviewed and merged; the
  next one goes to a fresh helper that starts from its journal and report. Mid-stage it is replaced at the next working
  stage once it is past about 200k tokens (section 1).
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
- **A lighter model is useful for genuinely bounded implementation, research and mechanical refactors** once the design
  and acceptance are already decided. It may suggest a concern, but a new architectural decision returns to the lead.
- **The lightest models are drift sentinels, not architects.** A cheap pass may compare the live plan/brief, relevant
  contract, diff and report; flag missing boxes, changed invariants, unrun commands, stale references, duplicated owners
  or evidence that does not support the verdict; and maintain a concise handover/rule checklist for the lead. It does
  not design, choose trade-offs, weaken tests, accept pixels, or silently repair what it finds.
- **No trust compounding.** A weaker implementer does not audit itself, and one weak agent's summary is not used as
  another weak agent's source of truth. Successors read the owning docs and diff directly.

This containment is intentionally short. It exists to prevent large wrong turns, not to turn every small task into
ceremony.

### 1b. Standing helpers (operator, 11 Dec 2026)

Two helpers stand outside the roster cap on one condition: idle, they cost nothing. Neither runs unless a hook names it,
and a hook spends no model tokens: it is a local script that adds one line to the lead's context. Each trigger costs one
helper turn. If the lead measures either as wasteful or untrustworthy, both are dropped (operator's rule) and this
section records why. The rules check and the compaction line spend no model tokens and deny nothing (operator, 20 Dec:
"minimal and helpful").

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
  - SubagentStop runs `substop` (a helper that ends its turn only to wait on a run is told once to [wait once for the
    whole run](../Guardrails/Agent_Worktree_Rules.md) instead: every helper stop wakes the lead's far larger context).

  The script's docstring lists its commands: `digest`, `enable doc_keeper` / `disable doc_keeper`, `set doc_keeper
  <agent id>`, `clear doc_keeper`, `init` (re-arm at `origin/main` after a gap) and `show`. An edit to the script is
  committed like any tool.
- **Looking up code (16 Dec).** `python tools/code_lookup.py NAME [NAME ...]` answers what a search and the two or three
  reads after it answer, in one call; a path gives that file's outline. Put every question you already have into one
  call. Measured over 60 transcripts (15,919 turns): half of all turns only navigated, 44% of the spend, and 73% of the
  spend was turns re-reading their context; an extra turn costs about as much as 3,000 newly read tokens, and a search
  returns about 700. The `check` hook says this once to each context that greps for a code name.
- **The LSP enforcement kit was looked at and not installed (16 Dec; `nesaminua/claude-code-lsp-enforcement-kit`).** It
  refuses greps to push a language server, and a refusal is an extra turn, the dear part; searches for a code name alone
  are 3.4% of tool output. Look again only if the cost of a turn changes.
- **Plan outline.** `srpss_plan_toc.md` sits beside the script, generated, never edited by hand: the plan's headings
  with line numbers, rebuilt at each compaction (`digest` rebuilds it by hand).
- **Rules check (12 Dec, the operator: "remind you of relevant memories/rules you are leaving out"; rebuilt 20 Dec).**
  The PreToolUse `check` uses no model. It denies an untested push (section 1), a picture nobody judged (section 3) and,
  since 26 Dec, a brief that breaks the operator's word (next line).
    - **A brief that breaks the operator's word does not go out** (operator, 26 Dec: they must not have to watch every
    piece of work; the rule on OpenGL had stood in Guardrails for nine days while briefs broke it). Refused: a sentence
    in a brief or message that asks for OpenGL work, for a second version or for care of lesser cards; a shape made from
    a height map with no word of mesh shaders; a builder's brief without a line `Asked for: ...` (what the operator
    wants, retold with every detail they gave, or `none` and why the work is done) or, when it draws, without a line
    `Drawn with: ...`. `[operator-ok: <what they allowed>]` lets one through. Every builder is also told to stop, before
    any work, at a brief that goes against Guardrails or against what it says was asked for.
  - **A third round on one thing needs its reason.** Two rounds that fall short put the way in question, not only the
    result (26 Dec: eight on the ice's height map). The brief says `New way: ...`, or `Same way because: ...` with what
    the last two gained against the goal.
  - An Agent work brief gets the standing rules appended (`CORE_RULES` for every brief, then each `TOPIC_RULES` line
    whose words the brief uses: presets, cadence, reactivity, saver runs, windows, pictures, proof presets and uplift,
    Extruded Bubble, docs, media, worktrees, Linux, `--isolated`), through the hook's `updatedInput`. The helper reads
    them; the lead neither resends nor waits. A rule that every helper should meet goes into those tables, short.
  - A Bash or PowerShell command or a SendMessage gets a one-line reminder of a slip it commits: a polling loop, a
    saver run without `--hidden`, a whole-suite run, `--isolated`, a forced `QT_QPA_PLATFORM`, a doc edit that does
    not normalise CRLF.
  - Lookup types (Explore, web-fetch, claude-code-guide) get nothing appended. `[rules-ok]` skips the hook.
  - Why: a check by a small model (12 to 20 Dec) cost 50 to 70k tokens and a denied resend per brief, and named rules
    from stale memory as often as missing ones.
- **The doc keeper is off since 13 Dec (operator);** while it is, the lead keeps `Index.md`, `Docs/Contracts.md` and
  `Current_Plan.md` current in its own commits. It is a Workhorse that reads each pushed range of `main` and mends
  only the staleness that range caused in those three. To turn it on: merge the `"hooks"` of
  `.claude/hooks/doc_keeper.hooks.settings.json` into `.claude/settings.local.json`, then
  `srpss_helpers.py enable doc_keeper`; its spawn brief and its rotation are in this file at commit `491ebdec6`, section
  1b.
- **After compaction (20 Dec).** The `compact` line tells the lead to reread only what the task in hand needs: the
  plan's order entry and its box (the outline gives line numbers), `handoff.md` if present, and the memory files whose
  index lines bear on it. No helper agent.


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
   section 3's "A port" list (or "A transition port") and its section 5 row; an optimisation or core change: the [proof
   guide's section 0](Fast_Reactivity_Baselines.md#0-start-here-proving-a-change) and section 3's regression-guard rule)
   and name it in the brief ("its proof is that list, every bullet"), so the agent reads the documented list, not the
   lead's summary of it. The plan box (or the brief, where the box cannot) must also carry these, because the agent
   never sees the lead's memory (22 Nov: all four were missing from the N5.2f hitch brief and the Extruded Bubble defect
   briefs):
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
   proof guide's load and run rules. **Of two rules that disagree, the operator's newest word wins, never the stricter
   one** (26 Dec: a rule of ours from 4 Dec beat their order of 18 Dec, and VRS went off under DLSS). A rule nobody can
   trace to the operator, a measurement or a plain technical reason limits nothing. An agent that cannot tell asks the
   lead in one line and goes on with the rest. **"Asked for" holds only what the operator asked for.** The lead's own
   ideas stand apart, under "Lead's own:", so a builder can tell them from an order (26 Dec: an invented table of
   reactions had gone out as the operator's wish).
3. **Dispatch** with `isolation: "worktree"`, the slot's `model` and `effort`, after the rules check (section 1b).
   The brief's first step is `F:/Programming/Apps/ShittyRandomPhotoScreenSaver/.venv/Scripts/python.exe
   tools/worktree_prepare.py` from the worktree: the harness makes the worktree without git's `post-checkout` hook, so
   it has no recordings or native module until then (19 Dec: an agent copied the module by hand, the recordings
   unlinked; the same script then prepared it at once).
   The item's own plan box names the work as in flight, never the agent id or model (`tools/agent_handover.py` lists
   the worktrees).
4. **While it runs:** do not poll. If it seems stuck, `tools/agent_handover.py <worktree>` shows its journal,
   commits and live processes.
   **What it uses** (operator, 26 Dec: keep a better eye on helpers that waste usage):
   `tools/agent_cost.py --hours 5` whenever one reports. It names each helper's share and how much of it was waking up
   only to look whether a run is done; above 5 % of its own, or a share out of proportion to its work, it is told once
   and the cause (a hook, a brief, a slow tool) is mended here. The lead's own line counts first: it is the largest.
5. **Report.** It answers box by box. Check it against the diff, never on trust (section 4).
   - **The lead's look comes first** for anything visible: a 3x contact sheet of the named area, judged before any audit
     is spent. A failed look goes back to the same builder with what it must show. **Beside the last versions, not only
     the one before:** a sheet of the same place from every stored round (26 Dec: a round had swapped the ice in a fused
     bubble's join for a thin line and called it progress; the lead accepted it unseen, and the operator saw it). **The
     best stored round is the bar, not the last one:** a new round that is not plainly better than it does not replace
     it, and once two rounds fall short of it, go back to it. (26 Dec: the ice of 23 Dec was right, a round on the 24th
     smoothed it into a milky sheet, and eight rounds, four of them the lead's own, polished that. To the operator the
     first picture was better than all of it.) What the operator calls good is written down as the bar the same hour,
     with its commit and pictures, and its look is then closed.
   - **Two pairs of eyes before the operator's** (operator, 26 Dec: anything visible, Visualizers included, goes to a
     critical visual auditor; the lead judges as well, because two see more than one): the Visual Auditor gets the
     pictures, the goal or yardstick and the best round so far, and neither the builder's words nor the lead's. The lead
     writes down its own look first and only then reads the auditor's. What either sees counts until the picture refutes
     it; both verdicts go into `AUDIT.md` beside the pictures. What fails usually goes back to the builder first; where
     the operator's eye would settle the direction sooner, it is shown with its faults said. The hook reminds of that
     file and holds nothing back.
   - **Then the independent audit** (section 4): the diff, numbered questions, "read, do not run". Its findings go back
     to the same builder by SendMessage (it holds the context; a fresh agent would rebuild it). A fix round that adds
     substantial new logic (new geometry, a new owner, a new lifecycle) gets a delta audit of that range only (12 Dec:
     Auto-Zoom's delta audit found the content volume missing two offsets the fix round had introduced); a small fix
     round the lead reviews itself.
   - **What it noticed for the user** (operator, 25 Dec: be proactive about improvements to the interface): a small cure
     goes into the next item that touches that page, a larger one becomes a box in [QoL](../Tasks/QoL.md) with its cure
     decided, and the operator hears of both.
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
4. **Behaviour is read in the code** (26 Dec: a plan of the ice's music and settings, never built, stood in the present
   tense, passed the audits, and the lead briefed from it). A page says "planned, not built" where that is so. An audit
   of documents holds what a page says a mode does against the code, not only links, dates and form; and the lead reads
   the code before briefing from such a page.
5. **Check before asserting.** A claim about what a tool or a proof covers (the hashes, a cache, a guard) is read
   from the tool's help or source before it goes into a plan, a brief or a reply. "I believe" is said as such.
6. **Open items either get done or get closed.** A lead "open" line that survives one summary gets a box or a ruling
   ("not pursued", and why). It is never carried a second time.
7. **Pre-mortem line in each brief:** "the likeliest waste here is ...", with the guard against it. Specification
   gaps cause most multi-agent failures, and they need structural fixes, not more prompt text (Cemri et al., "Why Do
   Multi-Agent LLM Systems Fail?", MAST, 2025).

## 4. Audit checklist (every merge; significant work by an Auditor first)

**Significant work is audited before it is merged** (operator, 27 Dec: fewer audits made the work suffer). At the least
the usual Auditor reads the finished branch against the brief, the operator's words and the rules it touches; the cores
and what is as complex go to the Auditor of complex work. Significant is what a user would notice, what can lose
settings, crash, get loud or cost every frame, and any change over several owners. The lead still reads every branch
itself. A [small task](#4-audit-checklist-every-merge-significant-work-by-an-auditor-first) needs the lead's own read
only.

**The effort fits the job (operator, 26 Dec: tiny tasks took enormous effort).** A row on a card had a builder, an audit
with nine findings, a round of repairs, sixteen controls and hours in the queue. Before a dispatch the lead writes down
what the task is worth in time and holds to it:
- **A small task** (one card, one page, one control, one line) is one builder and one commit, the tests of its own
  behaviour and the files it touches, one picture, and the lead's own read before the merge. No audit, no wide run, no
  second round for what a user would never meet; that becomes a line on the list.
- **The brief says the few things that can really go wrong** (a saved size, a slow start, a machine without the part),
  so they are built right at once and not found by an audit afterwards.
- **What is not small is audited once,** when it is built and before the merge (above); its findings are answered in one
  round, and what no user would meet becomes a line on the list.
- **What is finished lands before anything new starts,** and its runs go to the front of the queue (`--ahead`).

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
- **Defaults:** a diff that changes `default_settings.py` or its Dashboard differences is either the operator's
  (accepted as it stands, and never undone by a merge) or named by the task; any other changed default is sent back
  ([Defaults guide](Defaults_Guide.md)).
- No environment-variable flags, no new timers or polling, nothing per frame at rest, no teardown and rebuild where
  a live owner can be retargeted, the protected clip commits untouched.
- A behaviour the operator accepted earlier is not changed silently: check the plan's "accepted" notes; a change
  goes into section 2 "Changed on ..." once.
- Historical-bug numbers: agents write `R-NEW`; the lead assigns the next free number at merge, one at a time.

## 5. Usage limits, cut-offs and session changes

Agents can stop at any moment, and **an agent of an earlier session cannot be resumed** (SendMessage fails with
"no transcript"). Their branch, their uncommitted files and their journal are what survive.

- **Read the plan limits every turn** (`mcp__ccd_session_mgmt__get_usage`: the 5-hour, weekly and per-model windows,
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

- **Finished work is merged the same hour** (operator, 23 Dec: "we've been holding too much back from merging lately"):
  after the lead's look and the item's narrow tests, never kept for a batch, a build or a question. Only a change to a
  look the operator has approved is shown to them first. A fault an auditor or a builder finds in such a look goes to
  the lead as a finding, never onto a list of work ([the rule](../Guardrails.md#accepted-looks)).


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
  build. Native core and audio modules as often as the work needs; **a product only on the operator's word, for that one
  build.** GitHub compiles no installer, so the Build Runner compiles the two of a product run here when its products
  have arrived: that is part of the run it was asked for, and nothing else is compiled on this machine. The Reddit
  Helper's local build stays the operator's own.
- **No product build while a significant bug is open** (operator, 24 Dec: "if there are ever any significant bugs delay
  your next non-module build until they are closed. We don't like shipping huge bugs"), an ordered build included.
  Significant is a crash, a hang or a freeze a user notices, lost settings or data, sound that is too loud, and anything
  in ordinary use that does not work or visibly breaks or stutters. Before a build the lead reads `SideDefects.md`, the
  open audits and what the builders reported last, and writes what holds the build into the plan's build entry, each
  with what closes it. While one is open nothing is dispatched, and the operator hears which it is. A bug found while a
  build runs stops that build. Core module builds go on: they are how such bugs are closed.
- Linux remains bounded best effort, with Debian WSL2 available for actual local tests. The former native-port global
  gate is complete; follow `Linux_Plan.md` only for residual Linux-specific work and
  `Docs/Guardrails/Linux_Compatibility.md` for the Windows continuity/isolation contract. Lead owns WSL lane admission,
  exact revision staging, bounded hidden verification, evidence and Debian-only cleanup when safe; commands and limits
  are in `Docs/Guides/Linux_Guide.md` §10. Native compilation stays GitHub-only and frozen/visible/load permissions
  remain unchanged. No brief, box or proof asks for a native Linux machine, an AMD or an Intel card ([the
  rule](../Guardrails.md#hardware-we-never-have)). At every merge Windows remains independently buildable/runnable with
  coherent source and accepted native artifacts.
- Verification is the lead's job: what can be proved by a harness, a hidden run, a Display 1 run or a frozen build
  is proved, not handed to the operator; what has no simple test goes to the Watchlist and holds nothing open.

### 7a. Staying on course and spending lean (operator, 21 Nov 2026: 30 % of a week's quota in a day, much of it astray)

- **The machine is shared, so every run takes a turn** (operator, 22 and 23 Dec): the lead's and the agents' tests,
  captures, bakes and measuring runs all start through `tools/run_turn.py`, which holds the count, the memory and the
  processor's room ([the rule](../Guardrails/Agent_Worktree_Rules.md)) and puts what it starts last on the graphics
  card: Windows serves the window in front first and all others alike, so a helper's pictures took the card from the
  operator's own app whenever another window was in front (23 Dec, 90 frames a second fell to between 5 and 56). A
  render started without it does that again. A hung process is a finding: dump it
  (`run_chunked._write_windows_timeout_dump`), say who follows it up, then stop it.
- **Critical path only.** Before every dispatch, name the critical-path item it serves: the next port, a core feature
  a port needs, an open blocker, an acceptance, or the flip. If it serves none, it is a backlog box, however
  interesting its root cause. A non-blocking residual on an accepted or low-priority mode never gets a slot, an agent
  or a build (21 Nov: chasing Spline Curve's residual cost a slot, two builds and a core change re-proved on
  every mode). Weigh a fix's blast radius against its priority.
- **Compaction by size: about 450k tokens, for every model** (operator, 27 Dec; 400k before). It is the one number
  `autoCompactWindow` in the operator's user settings. No entry names a model there: such an entry stops working at the
  next release without a word, as one did in December. Over 76 agents (17-27 Nov), 76 % of weighted spend was cache
  re-reads: every turn re-reads the whole context, and agents ran at 400k on average and peaked at 650-780k under the 70
  % override on a 1M window. The setting is shared with agents. The lead still reads its own context with `get_usage`
  each turn; if it passes about 450k uncompacted, the setting is not honoured and the lead asks the operator to compact.
  An agent close to completion is left to finish instead, and an agent that will not be used again is never compacted.
  Journals, the plan and evidence on disk carry what compaction drops; keep the item's plan box current.
- **Turns per brief, not context size** (lead, 28 Nov, operator's question "is rebuilding context worse?"; 29
  agents, 122M weighted tokens, script over the subagent transcripts). A fresh successor rebuilds its context for
  120-135k (1-3 % of its own spend). The 41 compactions cost 5.9 % directly, plus 305 re-reads of files already read
  (27 % of all reads, mostly in the two longest agents). The fixed prefix (system prompt, every tool schema incl.
  unused MCP tools, memory index: about 58k, measured on an empty agent) is 27 % of all spend. Three agents with
  488-1018 turns were 39 % of it. A bigger window is worse: the average context per turn is about (58k + cap) / 2, so
  a 500k cap reads about 80 % more per turn to save under 10 %, and quality falls with input length (Chroma "Context
  Rot", 2025; arXiv 2510.05381). So: one brief is one box or one defect with its stop point; an agent that has
  compacted twice is retired at its next stop and a fresh successor starts from its journal; long proof sweeps stay
  on the cheap slot. A restricted-tool agent definition (to drop the 58k prefix) was
  not pursued (operator, 29 Nov: no experiments that would be a waste).
- **Mechanical proof sweeps go to the cheap slot** (lead, 27 Nov). Once a box's design, root cause and fix are done and
  one take of its proof has passed, running the named commands over the remaining takes, keys and APIs and collecting
  the figures is mechanical. Hand it, with the branch and journal, to the Workhorse. The builder keeps any failure the
  sweep finds. Turns are the cost (every turn re-reads the context), and a sweep is many turns of little reasoning.
- **No ticket system** (lead, 27 Nov, on the operator's question). The plan as live checklists already acts as the
  ticket store. Agents read only their box: in the 17-27 Nov transcripts, the plan slices read were a few percent of an
  agent's context. An external tracker would put its tool schemas into every turn of every agent and split the one owner
  of open work. What costs is turns times context (above), not the plan's size. Beads (`bd`, 28 Nov, operator's
  question): a CLI, so no schemas, and its dependency graph's `bd ready` is neat, but it targets none of the measured
  costs (prefix, turns per brief, compaction re-reads) and would move open work out of the plan; not adopted. Revisit
  only if the lead's own plan reads become a measurable share.

- **One task, one agent** (operator, 27 Dec; it replaces "related work continues"). Every turn re-reads the whole
  context, so the next task goes to a successor even when it is related; the handover page and the journal carry what
  the last one learnt.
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
backend and the flip bind only a change to something OpenGL still draws. New work is Vulkan only, with no OpenGL
version, proof or cost figure ([Vulkan first](../Guardrails.md#non-negotiable-boundaries), operator, 17 Dec). An agent
still never shows a window.

- **Compiling the native module goes through GitHub workflows** (operator, 12 Nov 2026: "you are allowed to
  build as long as you use github workflows to do it. This is authoritive."). The audit proposed that agents
  compile the module in their own worktrees with the scripted CMake step; that is *not* in force: no local
  compile exception is added to `Docs/Guardrails/Agent_Worktree_Rules.md` without the operator's explicit yes.
  A C++ slice's module is compiled by a GitHub workflow for a pushed ref (`.github/workflows/native-module.yml`,
  built in N0.9 on 12 Nov; the harness proofs N0.6 and N0.7 ran through it). The artefact is downloaded into the
  worktree (`Docs/Guides/GitHub_Remote_Build.md`, "The native core module"). The lead pushes the agent's branch and
  runs `tools/build_runner.py --mode github --run --select native_module` from that worktree: the product's native
  core `native/core`, landing in `release\native_module\`.

  Agents never start a build, remote included. The lead's builds are section 7's; the operator may compile locally.
- **A built module draws a real frame before anyone takes it** (22 Dec: ABI 85 passed every unit test and refused every
  upscaled frame, a black scene in main, and an agent had been told to take it). The lead draws the affected scenes at
  3840x2160 with each method, reads the core's own reason and counters, looks at the pictures, and only then names the
  module by its hash. The change's test draws a frame at an awkward size; parsing a declaration proves nothing.
- <a id="core-changes"></a>**What a change of the core owes** (operator, 26 Dec: core builds are always fine when they
  are a real gain, and additions only where they leave no debt; they are free on GitHub, so nothing is saved by fewer).
  - *It is built when it stands.* No bundling, no counting of builds, no waiting for a neighbour. The audio core the
    same.
  - *It names its gain:* a user's wait, a frame's cost, a fault gone, or code that is gone. "Tidier" alone is a gain
    only where the next change needs it.
  - *It takes away what it replaces,* in the same change: the old way, its switch, its tests, its page. Two ways for one
    thing are a debt, and a branch that leaves them is not done.
  - *Both systems,* Windows and Linux, from one body wherever the system does not force two.
  - *Windows carries the proof, Linux gets its build and one short check* (operator, 26 Dec). It has to work there, but
    it is not tested nearly as much: the Linux module builds on GitHub with its own tests, and Debian loads it once and
    draws one frame. More only for code that is Linux's own (its windows, its sound, its files). A Debian run never
    holds up a merge. The same for the audio core.
  - *Each proof runs once,* on the rounds and tests that the change can break, and again only if the code changed since.
    A builder's passed run is not repeated by the lead; the lead looks at the drawn frames and runs the named tests on
    the merged tree.
  - *What stays costly is not the build but the proof:* a new module draws real frames before anyone takes it. It is
    copied into `release/` of main in the same step as the merge, and into an open worktree together with main's merge
    there, never before: a tree refuses a module whose number is not its own, so a copy put there early stops every run
    of its builder.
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


- Retiring a worktree also deletes its remote branch when the lead pushed it for a GitHub build
  (`git push origin --delete <branch>`); old branches are archived as `archive/<name>` tags only when they hold unported
  work (13 Nov: the Linux branch).

### 8a. P1 spike build retirement (16 Nov 2026)

The `native_spike` selection is retired. Build the product core only with
`tools/build_runner.py --mode github --run --select native_module`; the workflow accepts `native/core` only.
Its sources left the tree on 24 Dec (`Docs/Historical_Work/Native_Core_P1_Spike.md` says where they are). Its device and
translucency proof belongs to
`native/core/python/host_check.py` and `composite_check.py`; the maintained commands and visible-proof limits are in
`Docs/Reference/Harness_Index.md`. The validation layers are in `D:/SRPSS_Keep/vulkan_validation_layers`.
