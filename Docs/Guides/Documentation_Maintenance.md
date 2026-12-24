# Documentation Maintenance

SRPSS documentation is organized by **current role**, not by the phase/checkpoint that created it. The repository should
help a fresh agent find the present owner quickly; source control and Historical Bugs preserve archaeology.

## Historical archive admission and indexing

`Docs/Historical_Bugs.md` is the **only** Historical Bugs index/status authority. Do not create a folder-local README,
competing catalogue, incident-per-test diary, or second historical status table. A historical report is justified by
difficult multi-step investigation, significant architecture/resource/timing/performance learning, or genuinely elusive
hardware evidence, **not** by an ordinary fix having existed. Short resolved routing, schema, stylesheet and stale-test
mistakes belong in their nearest living guide/test. A one-line fix may still be historically valuable if discovering it
required extensive forensic work. Keep original evidence in retained histories, but never take their deprecated
QWidget/GL details as current source authority. Mark exceptionally protected incidents with
`STRONG RETENTION VALUE DOCUMENT` near the beginning.

## Roles

| Location | Role |
| --- | --- |
| `Current_Plan.md` | active work, current blocker, next acceptance debt |
| `Docs/Tasks/` | Temporary checklists routed by `Current_Plan.md` and indexed through its single Index entry. Remove validated boxes and delete each exhausted file and its links at closure. Move enduring contracts and evidence to their established owners first. |
| `Spec.md` | durable product/architecture contract |
| `Docs/Architecture/` | durable subsystem architecture/ownership |
| `Docs/Guardrails/` | binding invariants and preflight contracts |
| `Docs/Guides/` | maintained how-to/change procedures |
| `Docs/Reference/` | current lookup/reference/harness material |
| `Docs/Historical_Bugs/` | permanent regression, root-cause and failed-method evidence |
| `Docs/Historical_Work/` | records of finished work that future work will come back to ([Completed plans](#completed-plans)); not instructions |
| `Docs/Future_Work/` | designs and research routed by `Future_Work.md` or the plan; some hold decisions in force (their own Scope section says so) |
| `Docs/Audits/` | dated evidence, never an authority |
| `Docs/TestSuite.md` | live test inventory/status authority |
| `Docs/Guides/Test_Durability.md` | test-authoring authority for mutable versus intentionally exact expectations |
| `Docs/Architecture/Persisted_Input_Compatibility.md` | persisted-input compatibility-bridge guard (user-data protection, horizon-gated — not a backlog) |
| `Linux_Plan.md` | residual Linux distribution/release, physical-desktop and feature-specific validation after the native WSL2 port; it is not global sequence authority. Durable Windows continuity/isolation rules live in `Docs/Guardrails/Linux_Compatibility.md`, commands in `Docs/Guides/Linux_Guide.md` |
| `Future_Work.md` | deferred ideas, their admission rules and dormant ordering (the single future-work router) |

Keep only the small routing authorities at `Docs/` root plus generated evidence with a stable path contract. Do not
create a catch-all `Guardrails_Detailed.md` or equivalent second rules ledger. Put each durable restriction directly
into the existing subject owner and link to that owner from the short `Docs/Guardrails.md` preflight.

## Live plan and task checklists

[Current Plan](../../Current_Plan.md) is the **only** place that admits work and orders it globally.
A reader should be able to choose the next task there without loading the whole backlog.

**Every plan, subplans included, starts with a rough summary and an index** (operator, 16 December 2026), directly under
its title and its link back:

- `## Summary`: two to five plain sentences on what the plan is for, roughly where it stands and what comes next. It
  names no figure, date or box that the next landing would make wrong; the boxes own the status.
- `## Index`: a link to each section. `python tools/plan_index.py --fix FILE` writes it from the headings, so it is
  never edited by hand. Run it after adding, renaming or removing a section.

This covers `Current_Plan.md`, `Linux_Plan.md`, `Future_Work.md` and everything under `Docs/Tasks/`, `Docs/Future_Work/`
and `Docs/Historical_Work/`. `tools/plan_index.py` without a file checks them all.

1. **Route the work.** Give each admitted outcome a short action, any dependency or hold that affects scheduling, and a
   link to the next check when needed. A small, self-contained fix can stay in one box. Keep one run order. Beyond the
   summary at the top, remove competing summaries, repeated progress lists and historical introductions.
2. **Split by work someone can take independently.** When investigation, alternatives, evidence or acceptance
   steps would obscure the next action, move them to one focused file under [Docs/Tasks](../Tasks/).
   Link it from the plan or an existing subject index. Link back to the plan. Use descriptive relative links.
   A family with distinct consumers can have a small dependency map. Avoid a separate file for every checkbox.
3. **Give each check one home.** State the owning production path, what must remain true, the next falsifiable
   action and its completion test. For defects include the reproduction and negative control. For visual or
   performance claims name the comparable inputs, evidence and acceptance criteria. Reference stable contracts
   where they live. Keep raw traces, long measurements and session journals out of both checklists.
4. **Read selectively.** Start with the live order, follow only the assigned link and its relevant prerequisites,
   then verify the current source and focused contracts. Brief agents with that same path and section. A worker
   should never need to ingest sibling checklists or reconstruct intent from earlier chats.
5. **Close at verification.** Remove validated items in the landing change. For unaccepted work use `[~]` **Awaiting
   Validation** or **Awaiting Logs**, naming the missing evidence and the next check. Automate where feasible. Put
   intermittent reports with no actionable test on the watchlist with a reopening condition. Preserve durable decisions
   or hard-won evidence at their established owners. Delete exhausted files and all references to them, including links
   from other tasks, in the same change; a completed plan whose follow-ups are likely is kept as [historical
   work](#completed-plans) instead. Remove empty parent entries too.

**Review before committing.** Follow the affected route from the root, check relative paths and section anchors,
search for incoming references to retired names and check that every open task remains reachable. Verify a split
against the old checklists for lost requirements, holds or negative controls. If two files would both have to
change to update the same task status, consolidate that status.

**Distant work.** [Future Work](../../Future_Work.md) routes unadmitted programmes to durable designs under
`Docs/Future_Work/`. Separate current ownership, intended architecture, unresolved decisions and re-entry tests.
At admission, recheck source and evidence, then put only the authorised deliverable in the live order. Link the
design and use a temporary execution checklist only where additional steps are needed. Closing a current task
does not retire a future design that still has a purpose.

## One owner per rule

- **Every method, rule or contract has exactly one owning document.** Other documents and plan boxes link to it and
  never restate it. If restating a rule seems necessary, move it to its owner instead. Example: the native proof
  method is owned by `Docs/Guides/Native_Parity_And_Timing_Proof.md`. The playbook, the per-mode guides and the plan
  link to it; a per-mode guide names only that mode's tools.
- **Keep handoffs outside maintained documentation.** Use the live plan for sequencing and ignored
  `.artifacts/handover/` for journals and any requested disposable `handoff.md`. Temporary checklists follow
  the lifecycle above. Link each through the plan or its subject checklist.
- **Before creating a document,** search for an existing owner (`Index.md`, this table). A new durable document is added
  to `Index.md` in the same commit and states which question it owns.
- **Closing work removes its text at once:** the plan box is deleted, its durable contract moves to its owner, and
  nothing is left saying "landed" or "for the interim".

## Historical-document policy

`Docs/Historical_Bugs/` is the repository's intentional historical documentation home. It has repeatedly prevented
regressions because it records mechanisms, falsifiers and forbidden repairs. Preserve it.

Do **not** create or route new live authority through parallel `Fossils`, `Docs/Audits/` snapshots (evidence only: a
routing row or guide may cite one as the evidence behind a rule, while the rule itself lives in its focused owner),
retired decompositions, dated handoffs or closed investigation reports. The legacy `Docs/Fossils/` folder described
outdated architecture and is retired; source control keeps it. When such a document closes:

1. move any durable current invariant into the relevant Spec/Architecture/Guardrail/Guide/Reference document;
2. move any important failed-method/root-cause lesson into an existing/new Historical Bug record;
3. delete the superseded plan/report from the live documentation tree;
4. rely on source control for the full chronological body.

Follow the [live plan policy](#live-plan-and-task-checklists) when promoting work or retiring a planning document.

### Completed plans

Operator, 16 December 2026. A completed plan is **deleted outright**. The one exception is a plan with likely related
follow-ups, or with real long-term value to compare against (measured figures, rejected approaches and their reasons),
kept so that the work stays traceable:

- it moves to `Docs/Historical_Work/`, its title starting with `HISTORICAL WORK:`, and leaves `Current_Plan.md` and
  every task list;
- it is cut to what was done with the commits, what was decided against and why, and where a follow-up would start;
- it holds no open box and no rule: open items move to a live list and rules to their owner first, in the same commit.

## Extensible catalogs are count-neutral

Live docs must not encode the current cardinality of an extensible registry as a product invariant. Visualizer modes,
transitions, providers and similar catalogs grow over time. Write contracts against the owning
registry/descriptor/capability:

- **good:** "every registered Visualizer mode declares a presentation policy";
- **good:** "enumerate the canonical transition registry at capture/test time";
- **bad:** "all six modes" / "the 23 transitions" when the number is merely today's membership count.

A numeric count is appropriate only when the number itself is product behavior, a fixed protocol/resource bound, or
explicitly historical evidence. Current catalog membership belongs to source registries and registry-derived
tests/tools. Reference docs may describe mode/effect-specific exceptions without pretending their prose list is a second
membership authority.

## These are not changelogs

Current authority documents describe **what is true now or structurally required**. Do not append checkpoint diaries,
commit-by-commit narratives or long closure histories to living contracts.

When a slice closes:

- keep only current status/next debt in `Current_Plan.md`;
- keep the durable rule at its current owner;
- preserve a useful regression/failed-method mechanism in Historical Bugs;
- delete redundant historical prose.

Exact commit hashes belong primarily in source-control references, `.godzip` handoff metadata and historical evidence
where the exact tree matters. Put a hash in `Current_Plan.md` only when an active task literally depends on that exact
baseline, then remove it when the task closes. Broad living guides should avoid hashes that will turn into stale
authority.

## Contract/source disagreement

Do not make documentation “consistent” by deleting an intended product requirement merely because current source fails
it. Determine authority first:

- explicit current product intent -> keep the contract and promote the source gap into `Current_Plan.md`;
- genuinely superseded design -> rewrite the current contract cleanly;
- uncertain historical wording -> inspect source/evidence/operator intent before changing either.

## Current owner-change sweep

For a meaningful ownership change, inspect at least:

- `Current_Plan.md`;
- `Spec.md`;
- `Index.md`;
- `Docs/Contracts.md`;
- the relevant Architecture/Guardrail/Guide/Reference document;
- `Docs/Architecture/Persisted_Input_Compatibility.md` if old ownership, compatibility input or persisted schema is
  being retired;
- `Docs/TestSuite.md` if test inventory/authority changes;
- the relevant Historical Bug when the repair creates a durable negative control.

For Settings theme/backdrop ownership changes also inspect `Docs/Architecture/Settings_Theme_Architecture.md`, the
Theme Studio and the owning theme/native-backdrop source together.

## Build and test execution ownership

GODZIP archives serve outside workflows only (`.godzip/workflow.md` and `.godzip/manifest.json` own them). They never
dictate how the lead or agents work here: the guardrails, `Docs/Guardrails/Agent_Worktree_Rules.md` and the orchestrator
handbook do.

## Test documentation

`Docs/TestSuite.md` is inventory/status authority, not sequence authority. Keep row-level ownership truthful and avoid
hand-maintained aggregate counts unless generated from the exact current tree for a durable reason.

When caller-dead implementation is retired, delete implementation-only tombstone tests with it unless a real surviving
behavior needs rehomed coverage. Never resurrect museum architecture because an old test imports it.

For Qt/QQuick-heavy profiles, subprocess isolation is a valid test-harness boundary when one target can poison later
targets through queued callbacks/scenegraph teardown. Isolation must expose the owning failure, not hide it.

## Test authority hygiene

Test expectations follow the same source-of-truth rule as documentation. Mutable defaults, extensible registry/catalog
membership and authored preset/theme payloads must not be copied into unrelated tests as a second authority. Authored
Markdown prose is explanatory authority, not a substitute behavioral oracle: tests prove the runtime/source contract
itself unless a generated document is explicitly the product artifact under test. Use `Docs/Guides/Test_Durability.md`
and the blocking `tools/test_durability_audit.py` bar. Exact regression pins remain desirable when the value itself is
the contract.

## Import dormancy wording

Capability dormancy includes import boundaries. Current docs must not teach common registries/packages to eagerly import
inactive provider/runtime/backend trees. Cheap catalog/static metadata is fine; meaningful owned work/resources resolve
at activation/caller boundaries.

## Source-of-truth sweep boundaries

A documentation/tool-only pass may read production source and existing evidence to verify contracts, but must not
silently modify product runtime, settings, tests or frozen historical records. Route unresolved
implementation/acceptance gaps to the appropriate active work owner; do not manufacture source truth or convert an
unverified source inspection into operator acceptance.

## Closure check

Before calling a documentation tranche coherent:

- `Current_Plan.md` contains active work rather than completed diaries;
- `Index.md` routes only to paths that exist;
- no current-authority doc teaches a retired owner as destination;
- no completed decomposition or former global gate remains written as if it still blocks the live sequence;
- durable product requirements were not erased while deleting history;
- Historical Bugs preserve the important negative controls;
- test and cleanup/schema-migration ledgers remain truthful;
- cross-references to deleted/moved files are reconciled.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Operator build boundaries and source review discipline


Agents **do not run frozen builds** (Build Runner, Nuitka, helper compilation, installers or trial builds). Expensive
build execution is the operator's (locally) or the lead's (GitHub workflows only, never on this machine); who verifies
and what the operator signs off: `Docs/Guardrails.md`. Agents audit source and supplied results and may run only
appropriate bounded focused non-build tests; do not call for the full chunked suite by default.

## Read / scope discipline

```text
exact source
-> Current_Plan.md
-> Spec.md
-> Docs/Contracts.md
-> relevant focused contract/guardrail
-> tests/evidence
```

Preserve unrelated user work. The lead commits and pushes every checkpoint, the operator's own edits included
(handbook). Historical evidence is not current owner map.

When current source contradicts a durable product contract, do not silently rewrite the contract to match the bug.
Promote the missing behavior into `Current_Plan.md` unless explicit product intent changed it.

### Authoritative working tree / operator-run focused verification

Heavy Lab/Evidence assets may intentionally live outside the local tree; their absence does not void contracts, permit
rebuilding invented evidence, or authorize replacing operator-authored state. Distribution/packaging mechanics are a
separate workflow and are NOT visual architecture or validation evidence.

Tests use the repository's `& '.\.venv\Scripts\python.exe'` (not the global `py -3.14`). There are no
environment-variable flags or toggles (the rule and its child-process exception: `Docs/Guardrails.md`). The normal
`tests/conftest.py` writes `APPDATA`/`LOCALAPPDATA` (and child processes get `QT_QPA_PLATFORM`) as accepted test
isolation, not product flags (`Docs/TestSuite.md`); that is not permission to disable storage isolation or to add any
product `SRPSS_*` environment read. For narrow self-contained tests, prefer `--noconftest -p tools.pytest_qt_noenv`
where the test actually owns its settings/lifetimes. Never claim this opt-in fixture provides full production-QML
coverage. Specify `encoding='utf-8'` when source-reading in Windows tests; do not let locale-specific cp1252 decoding
mask the assertion under test. A green Qt-free source string search does not establish a native Qt Settings callback,
persisted camera eye or finished render.


### Expected behavior record ownership

Do not create a new generic `Expected_Behaviour.md` ledger by default. When a suspicious behavior is **proven
expected**, record that fact at the nearest durable owner: the relevant historical-bug closeout, focused contract/guide,
performance guardrail, or regression test. This prevents future agents from reopening already-cleared smells without
adding another broad document that will drift.

## Generated evidence cleanup

Generated build/release output and completed scratch may be removed on explicit operator authorization. Before
recursive deletion, verify absolute targets stay inside the workspace, contain no tracked files or active
executables, and do not traverse reparse points. Preserve canonical recordings, operator source assets and preset
recovery backups. Keep compact receipts with original path/hash custody and evidence for still-open validation
gates. Historical references to removed local captures are provenance, not promises of available pixels.
The local cleanup receipt under `.artifacts/cleanup/receipt.json` records deletions and retained receipt locations;
it is diagnostic custody, not a second product/task authority.
