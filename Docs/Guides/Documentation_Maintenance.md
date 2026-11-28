# Documentation Maintenance

SRPSS documentation is organized by **current role**, not by the phase/checkpoint that created it. The repository should help a fresh agent find the present owner quickly; source control and Historical Bugs preserve archaeology.

## Historical archive admission and indexing

`Docs/Historical_Bugs.md` is the **only** Historical Bugs index/status authority. Do not create a folder-local README, competing catalogue, incident-per-test diary, or second historical status table. A historical report is justified by difficult multi-step investigation, significant architecture/resource/timing/performance learning, or genuinely elusive hardware evidence, **not** by an ordinary fix having existed. Short resolved routing, schema, stylesheet and stale-test mistakes belong in their nearest living guide/test. A one-line fix may still be historically valuable if discovering it required extensive forensic work. Keep original evidence in retained histories, but never take their deprecated QWidget/GL details as current source authority. Mark exceptionally protected incidents with `STRONG RETENTION VALUE DOCUMENT` near the beginning.

## Roles

| Location | Role |
| --- | --- |
| `Current_Plan.md` | active work, current blocker, next acceptance debt |
| `Spec.md` | durable product/architecture contract |
| `Docs/Architecture/` | durable subsystem architecture/ownership |
| `Docs/Guardrails/` | binding invariants and preflight contracts |
| `Docs/Guides/` | maintained how-to/change procedures |
| `Docs/Reference/` | current lookup/reference/harness material |
| `Docs/Historical_Bugs/` | permanent regression, root-cause and failed-method evidence |
| `Docs/TestSuite.md` | live test inventory/status authority |
| `Docs/Guides/Test_Durability.md` | test-authoring authority for mutable versus intentionally exact expectations |
| `Docs/Architecture/Persisted_Input_Compatibility.md` | persisted-input compatibility-bridge guard (user-data protection, horizon-gated — not a backlog) |
| `Linux_Plan.md` | live Linux compatibility work, kept separate from `Current_Plan.md` at the operator's request; durable rules in `Docs/Guardrails/Linux_Compatibility.md` |
| `Future_Work.md` | deferred ideas, their admission rules and dormant ordering (the single future-work router) |

Keep only the small routing authorities at `Docs/` root plus generated evidence with a stable path contract.
Do not create a catch-all `Guardrails_Detailed.md` or equivalent second rules ledger. Put each durable restriction directly into the existing subject owner and link to that owner from the short `Docs/Guardrails.md` preflight.

## One owner per rule; no handoff files

- **Every method, rule or contract has exactly one owning document.** Other documents and plan boxes link to it and
  never restate it. If restating a rule seems necessary, move it to its owner instead. Example: the native proof
  method is owned by `Docs/Guides/Native_Parity_And_Timing_Proof.md`. The playbook, the per-mode guides and the plan
  link to it; a per-mode guide names only that mode's tools.
- **No handoff, interim or status files.** A handover between leads or agents is `Current_Plan.md` section 1 (state,
  order, slots), plus the Orchestrator handbook for how to work. Agent journals stay in their ignored
  `.artifacts/handover/` path. Nothing at the repository root or in `Docs/` holds "for now" instructions.
- **Before creating a document,** search for an existing owner (`Index.md`, this table). A new document is added to
  `Index.md` in the same commit and states which question it owns.
- **Closing work removes its text at once:** the plan box is deleted, its durable contract moves to its owner, and
  nothing is left saying "landed" or "for the interim".

## Historical-document policy

`Docs/Historical_Bugs/` is the repository's intentional historical documentation home. It has repeatedly prevented regressions because it records mechanisms, falsifiers and forbidden repairs. Preserve it.

Do **not** create or route new live authority through parallel `Fossils`, `Docs/Audits/` snapshots (evidence only: a routing row or guide may cite one as the evidence behind a rule, while the rule itself lives in its focused owner), retired decompositions, dated handoffs or closed investigation reports. The legacy `Docs/Fossils/` folder described outdated architecture and is retired; source control keeps it. When such a document closes:

1. move any durable current invariant into the relevant Spec/Architecture/Guardrail/Guide/Reference document;
2. move any important failed-method/root-cause lesson into an existing/new Historical Bug record;
3. delete the superseded plan/report from the live documentation tree;
4. rely on source control for the full chronological body.

A promoted implementation program belongs in `Current_Plan.md`; dormant ideas belong in the single root `Future_Work.md`. Do not keep a second live decomposition merely because it once carried more detail. If a maintained Guide/Reference already contains the durable contract, delete any byte-identical or superseded planning copy rather than keeping two authorities.

## Extensible catalogs are count-neutral

Live docs must not encode the current cardinality of an extensible registry as a product invariant. Visualizer modes,
transitions, providers and similar catalogs grow over time. Write contracts against the owning registry/descriptor/capability:

- **good:** "every registered Visualizer mode declares a presentation policy";
- **good:** "enumerate the canonical transition registry at capture/test time";
- **bad:** "all six modes" / "the 23 transitions" when the number is merely today's membership count.

A numeric count is appropriate only when the number itself is product behavior, a fixed protocol/resource bound, or explicitly
historical evidence. Current catalog membership belongs to source registries and registry-derived tests/tools. Reference docs may
describe mode/effect-specific exceptions without pretending their prose list is a second membership authority.

## These are not changelogs

Current authority documents describe **what is true now or structurally required**. Do not append checkpoint diaries, commit-by-commit narratives or long closure histories to living contracts.

When a slice closes:

- keep only current status/next debt in `Current_Plan.md`;
- keep the durable rule at its current owner;
- preserve a useful regression/failed-method mechanism in Historical Bugs;
- delete redundant historical prose.

Exact commit hashes belong primarily in source-control references, `.godzip` handoff metadata and historical evidence where the exact tree matters. Put a hash in `Current_Plan.md` only when an active task literally depends on that exact baseline, then remove it when the task closes. Broad living guides should avoid hashes that will turn into stale authority.

## Contract/source disagreement

Do not make documentation “consistent” by deleting an intended product requirement merely because current source fails it. Determine authority first:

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
- `Docs/Architecture/Persisted_Input_Compatibility.md` if old ownership, compatibility input or persisted schema is being retired;
- `Docs/TestSuite.md` if test inventory/authority changes;
- the relevant Historical Bug when the repair creates a durable negative control.

For Settings theme/backdrop ownership changes also inspect `Docs/Architecture/Settings_Theme_Architecture.md`, Theme Foundry and the owning theme/native-backdrop source together.

## Build and test execution ownership

In a GODZIP archive handoff, an archive/documentation agent may run read-only audits and bounded relevant focused tests. **Never invoke frozen product compilation, Build Runner, Nuitka, installer packaging or trial builds:** the operator (locally) or the lead (GitHub workflows only) runs those costly gates and supplies reports/logs. Do not automatically request another four-chunk suite; provide only affected focused tests unless the operator chooses the expensive full gate. Instructions copied into Godzip Foundry RUN SCRIPT must be one line and semicolon-separated. Worktree agents and the lead follow `Docs/Guardrails/Agent_Worktree_Rules.md` and the handbook instead.

## Test documentation

`Docs/TestSuite.md` is inventory/status authority, not sequence authority. Keep row-level ownership truthful and avoid hand-maintained aggregate counts unless generated from the exact current tree for a durable reason.

When caller-dead implementation is retired, delete implementation-only tombstone tests with it unless a real surviving behavior needs rehomed coverage. Never resurrect museum architecture because an old test imports it.

For Qt/QQuick-heavy profiles, subprocess isolation is a valid test-harness boundary when one target can poison later targets through queued callbacks/scenegraph teardown. Isolation must expose the owning failure, not hide it.

## Test authority hygiene

Test expectations follow the same source-of-truth rule as documentation. Mutable defaults, extensible registry/catalog membership and authored preset/theme payloads must not be copied into unrelated tests as a second authority. Authored Markdown prose is explanatory authority, not a substitute behavioral oracle: tests prove the runtime/source contract itself unless a generated document is explicitly the product artifact under test. Use `Docs/Guides/Test_Durability.md` and the blocking `tools/test_durability_audit.py` bar. Exact regression pins remain desirable when the value itself is the contract.

## Import dormancy wording

Capability dormancy includes import boundaries. Current docs must not teach common registries/packages to eagerly import inactive provider/runtime/backend trees. Cheap catalog/static metadata is fine; meaningful owned work/resources resolve at activation/caller boundaries.

## Source-of-truth sweep boundaries

A documentation/tool-only pass may read production source and existing evidence to verify contracts, but must not silently modify product runtime, settings, tests or frozen historical records. Route unresolved implementation/acceptance gaps to the appropriate active work owner; do not manufacture source truth or convert an unverified source inspection into operator acceptance. In a GODZIP archive handoff, the supplied/latest GODZIP is the working-tree authority for handoff work (worktree agents and the lead work from their worktree and main checkout instead). Significant slices of a GODZIP handoff ship as **full superseding GODZIPs** carrying the complete current replacement set; do not reconstruct the tree from GitHub and do not substitute a narrow patch/diff/manifest-only handoff.

## Closure check

Before calling a documentation tranche coherent:

- `Current_Plan.md` contains active work rather than completed diaries;
- `Index.md` routes only to paths that exist;
- no current-authority doc teaches a retired owner as destination;
- no completed decomposition remains disguised as Future Work;
- durable product requirements were not erased while deleting history;
- Historical Bugs preserve the important negative controls;
- test and cleanup/schema-migration ledgers remain truthful;
- cross-references to deleted/moved files are reconciled.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Operator build boundaries and source review discipline


Agents **do not run frozen builds** (Build Runner, Nuitka, helper compilation, installers or trial builds). Expensive build execution is the operator's (locally) or the lead's (GitHub workflows only, never on this machine); the lead verifies (frozen GitHub builds, real-product runs on Display 1, renders), and the operator gives only final sign-off. Agents audit source and supplied results and may run only appropriate bounded focused non-build tests; do not call for the full chunked suite by default.

## Read / scope discipline

```text
exact source
-> Current_Plan.md
-> Spec.md
-> Docs/Contracts.md
-> relevant focused contract/guardrail
-> tests/evidence
```

Preserve unrelated user work. In a GODZIP archive handoff, do not reset/checkout/clean/stash/revert merely to manufacture checkpoint equality. Worktree agents and the lead follow `Docs/Guardrails/Agent_Worktree_Rules.md` and the handbook instead: the lead commits and pushes every checkpoint.
Historical evidence is not current owner map.

When current source contradicts a durable product contract, do not silently rewrite the contract to match the bug.
Promote the missing behavior into `Current_Plan.md` unless explicit product intent changed it.

### Authoritative working tree / operator-run focused verification

In a GODZIP archive handoff, work from the **current operator-provided working tree**, not a guessed older source or unrelated checkout. Heavy Lab/Evidence assets may intentionally live outside the local tree; their absence does not void contracts, permit rebuilding invented evidence, or authorize replacing operator-authored state. In that handoff, do not reset, clean, push or mutate a separate live checkout to reconcile documentation; worktree agents and the lead follow the worktree rules and the handbook, and the lead commits and pushes every checkpoint. Distribution/packaging mechanics are a separate workflow and are NOT visual architecture or validation evidence.

In a GODZIP archive handoff, operator PowerShell tests use the **current tree's** `& '.\.venv\Scripts\python.exe'` (not the global `py -3.14`). There are no environment-variable flags or toggles (feature switches, A/B, exports into the operator's shell); setting a spawned child process's own environment for isolation or rendering (offscreen QPA, QT_QPA_FONTDIR, PYTHONDONTWRITEBYTECODE) is allowed. The normal `tests/conftest.py` writes `APPDATA`/`LOCALAPPDATA` (and child processes get `QT_QPA_PLATFORM`) as accepted test isolation, not product flags (`Docs/TestSuite.md`); that is not permission to disable storage isolation or to add any product `SRPSS_*` environment read. For narrow self-contained tests, prefer `--noconftest -p tools.pytest_qt_noenv` where the test actually owns its settings/lifetimes. Never claim this opt-in fixture provides full production-QML coverage. Specify `encoding='utf-8'` when source-reading in Windows tests; do not let locale-specific cp1252 decoding mask the assertion under test. A green Qt-free source string search does not establish a native Qt Settings callback, persisted camera eye or finished render.


### Expected behavior record ownership

Do not create a new generic `Expected_Behaviour.md` ledger by default. When a suspicious behavior is **proven expected**, record that fact at the nearest durable owner: the relevant historical-bug closeout, focused contract/guide, performance guardrail, or regression test. This prevents future agents from reopening already-cleared smells without adding another broad document that will drift.

## Generated evidence cleanup

Generated build/release output and completed scratch may be removed on explicit operator authorization. Before
recursive deletion, verify absolute targets stay inside the workspace, contain no tracked files or active
executables, and do not traverse reparse points. Preserve canonical recordings, operator source assets and preset
recovery backups. Keep compact receipts with original path/hash custody and evidence for still-open validation
gates. Historical references to removed local captures are provenance, not promises of available pixels.
The local cleanup receipt under `.artifacts/cleanup/receipt.json` records deletions and retained receipt locations;
it is diagnostic custody, not a second product/task authority.
