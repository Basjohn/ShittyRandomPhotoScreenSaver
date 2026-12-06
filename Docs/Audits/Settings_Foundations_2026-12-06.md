# Settings history audit — 6 December 2026

Lead disposition: this records historical triage, not new work admission; `Current_Plan.md` 1B.8 is the only live
checklist. Preserve the original implementation and its accepted reactivity. The Settings-only single-profile
rectangle migration already exists in current source and its fresh-start parity/negative-control checks pass;
the old claim that it remained unbuilt is withdrawn. The six earlier lead decisions are not blanket authorization
for unrelated native or theme work.
The November application-service foundation predates this list: retain it. Its empty catalog alone justifies
neither SMP implementation, lifecycle removal nor a current follow-up task (operator, 6 Dec). Reopen only for a
concrete defect. The old audio-endpoint-to-PCM assumption is withdrawn in plan 02 and the live plan.
Existing as-built evidence and limitations remain in `Docs/Future_Work/Live_Settings_L2_Readiness.md` and Git;
this audit does not certify real fades, worker release, network providers or physical pixels.

Scope: light, read-only historical triage at main `36eedd6ac`; current source is authority. The handover list contains 387 hash mentions in bullet positions representing 379 unique commits; all 379 resolve. I inventoried file names using `git diff-tree` for every listed unique commit (merge entries use ordinary diff-tree semantics and may have no per-file output). Top-level touch counts include tests 214, plan 118, ui 106, core 75, Docs 70, tools 67, engine 61, rendering 23, widgets 9. These counts are not independent change counts. I inspected representative diffstats and selected patches/current paths for owner-file persistence and crash handling, Settings sessions and live family admission, sources/RSS, Visualizer lifecycle, text rendering, credential saves, and docs/plan. This is not a line-by-line audit of 379 diffs and establishes no runtime acceptance. No tests or display captures run.

## Findings requiring attention

1. **Recovery safety defect: fixed and independently audited 6 Dec.** The historical writer logged failed quarantine and still replaced refused authored bytes (`f8a289ee6` among the introducing work). Nine temporary-profile cases reproduced false success before repair. The writer now durably copies every queued file before removing any unadopted orphan; any backup failure refuses the commit before owner replacement or redo publication. Partial orphan-retirement failure retains durable recovery bytes, refuses main creation and retries safely without another edit. Independent milestone audit found the multi-orphan gap in the first candidate; both second-backup and second-retirement cases are now covered. The four focused audit/fault/commit/load files pass: **109 tests**, independently rerun by Terra. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone1_terra.md`. Existing writer ordering, redo protocol and value ownership are preserved; no new thread, timer or normal-write work.
2. **Silent live-presenter refusal: fixed 6 Dec.** Fault injection of retired and missing binders reproduced a close that incorrectly kept the generation. The presenter now raises `LiveApplyUnavailable` for retired/missing/unbound state, reaching the existing logged rebuild. No new recovery owner. Natural reachability remains unproved; this enforces the already documented refusal contract.
3. **Live paint/input order mismatch: reproduced and fixed 6 Dec.** Actual retained card and external-shadow sibling order, and the host's input traversal, differed from a second fresh bind after instance/family re-enable. The host now projects the binder's order after live admission without changing parent lanes or z values. The L3-a fixture owns its presence switches. Release checks now establish real per-instance appearance records before retirement, and a mixed retire/admit checks removal before replacement builds. Terra's milestone review found no must-fix. Retained ordering is proven; native overlap pixels and pointer delivery are not claimed. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone2_terra.md`.
4. **Stale current contract: corrected 6 Dec.** `Spec.md`, `Docs/Contracts.md`, the Live Settings design/readiness headers and plan now distinguish implemented Dashboard rungs, outstanding profile/fade/resource acceptance and historical inventory. The deferred SMP plan requires a fresh source inventory on re-entry; current work builds no SMP-specific features.

## Scope and decisions

### Remaining L3 claim disposition

Current source was checked again after the failure fixes. Completed claims are pruned from the live plan:

- Direct overlay events now use the existing full-config publisher; session edits remain held until unpark.
- Foreground normal/Previous loads and monitor handoffs carry queue identity; failed-candidate replacement cannot
  advance a successor queue. Explicit Previous navigation retains its bounded viewing history by design.
- A successful source stage is explicitly acknowledged before later appearance work. Its fallback cannot resurrect
  an already served change; refusal before the source stage still hands the change on, including observer-only writes.
- The real failure signal through the engine handler while Settings is open is covered: the session close detects
  failed activation and rebuilds. No additional reconstruction queue is needed.
- The generation routing trace remains intentionally bounded; live admission has its own `[SETTINGS_SESSION]`
  records. A different trace shape alone is not a product defect.
- Deferred topology changes use the accepted replay rebuild. Temporary selection under the old topology is not a
  missing live-placement feature. Newly admitted Settings owners evaluate expansion in `finish_live_presence`
  after unpark; fresh-start restoration is nonanimated. These are different existing routes, not a missing owner.
- `mode_activation` / `expanded_display_requested` combined with a presence flip still take the labelled rebuild.
  This is conservative classification, not silent loss or a current mandatory optimization.
- Every current registered Visualizer descriptor supports expanded display. The hypothesized Settings switch from
  expanded to an incapable target is not selectable through today's enabled-mode gate. Existing refusal coverage
  remains; do not build a future-mode feature solely for that synthetic case.

Remaining provider/routing admission proofs and the unmeasured clock Edit-box concern remain actionable in the
plan. This disposition does not certify native pixels, network-provider retirement or physical topology behavior.
Independent milestone receipts 12–15 are under `.artifacts/evidence/settings/history_audit/`; receipts distinguish
focused callback/handler checks from actual event-bus and physical-desktop evidence.

- The older `7b667cb73` is not in this 379-commit list. Its application-service registry has an empty catalog and existing lifecycle hooks. Lead/operator disposition: retain existing foundation; no defect demonstrated and no current follow-up warranted.
- `395341905` globally sets Qt distance-field antialiasing via `QSG_DISTANCEFIELD_ANTIALIASING` at `rendering/quick/bootstrap.py`; this is an upstream Qt configuration variable, not a newly introduced application configuration channel. It affects all Quick text and should be evaluated against the user's no-environment-variable instruction and visual acceptance; do not claim a visual regression from source alone.
- `762290a7c` let a stopped RSS coordinator save its entire cache state after replacement; atomic replace prevented tearing, not stale last-writer-wins state. **Loss reproduced and fixed 6 Dec:** the real offline pass/cache regression lost the successor's rejection in the original implementation. `RSSCache` now merges only instance-local changes against its acknowledged baseline under a stable OS sidecar lock, preserving unrelated image metadata, rejections and retirement records in either completion order. A changed current disk row wins a conflict with a warning. Terra found corruption recovery, cross-process final-pass contention and GUI-lock blocking gaps in earlier candidates; the final candidate rebuilds corrupt state from retained metadata, permits only workers a bounded disk-lock wait, and uses the OS lock alone. Real Windows second-process and retired IO-pass tests cover overlap without a manual retry; a GUI lock refusal never sleeps. Six focused RSS files passed **38 tests**; Terra independently passed the final overlap/atomic files (**14 tests**) with no remaining must-fix in scope. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone5_terra.md`. Persistent disk denial or contention beyond the three-second worker budget remains a logged cache-write failure; unsaved progress is not guaranteed when an owner ends without another save. No network wait, owner registry, scheduler, thread or refresh cadence was added. Original scratch proof remains at `.artifacts/scratch/settings_reconcile/rss_retired_write.py`; maintained regressions are in `tests/test_rss_cache_overlap.py`.

6 Dec source-failure milestone: reproduced swallowed prefetch invalidation/cache-clear/replacement errors, direct
event recovery being lost to the subscriber exception catcher, and bootstrap swallowing a persistent construction
failure. The source method now logs and raises by stage; a successfully invalidated prefetcher is detached. Settings
close uses its existing rebuild; direct events request the existing generation-checked reconstruction on a later
GUI turn, carrying pending edits and coalescing subsequent events. Bootstrap raises construction errors before
acknowledging the source change. The source/provider/audit/RSS-resume gate passed **50 tests**; the existing focused
reload/source lifecycle gate passed **5 tests**. Terra found the direct-event and bootstrap gaps in earlier
candidates; the final milestone review found no remaining must-fix. Receipt:
`.artifacts/evidence/settings/history_audit/20261206_milestone3_terra.md`. No render-loop work, timer, recovery owner
or network request was added. This does not establish real RSS worker or physical first-frame acceptance.

6 Dec failed-construction milestone: retirement refusal/exception and detach failure now retain the existing
Visualizer owner/unit admission record for normal teardown, preserving the original construction exception.
Terra found that the first candidate's live-retirement tests missed actual manager cleanup: an already-retired
attached owner blocked the unit on a second retirement refusal. The unit now recognizes confirmed retirement;
failed joins remain blocking. Real hidden manager cleanup covers both unretired and retired-attached owners and
waits for asynchronous runtime retirement. Binding/presence gates passed **75 tests** within the combined run;
two pre-existing unit snapshot assertions still named a removed `visualizer_render_host` field. Those stale field
expectations were removed after checking the unchanged HEAD snapshot contract; the unit file then passed **7 tests**.
Terra independently passed **5** final real-owner/failed-join cases and found no remaining must-fix in scope.
Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone4_terra.md`. No new registry, recurring work,
GC collection, worker or retirement bypass. Native and engine-worker failure acceptance is not claimed.
- The requested single-owner target appears in current contracts as SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence. The owner-file partitions do not by themselves establish a second semantic store, but the corruption path above needs repair. This light audit cannot certify all mutation, reset, import, or lifetime routes.

## Changelog disposition

6 Dec refresh-clock test reliability closure: the recorded combined-run failure used a fixed duration-plus-80ms
sleep to judge completion of a Qt-driven animation. The test now waits for actual completion with a one-second
bound, retaining the coalesced epoch, settled phase and next-epoch checks. The production clock and duration are
unchanged. The complete host/live-family pair passed **49 tests**; Terra independently passed the changed clock
and final RSS state/failure cases (**9 tests**) and found no must-fix. This establishes bounded functional completion,
not an animation performance target. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone11_terra.md`.
The completed reliability item is removed from `Future_Work.md`.

6 Dec RSS final-save failure closure: four active/stopped pass fault cases reproduced a false `LOADED` state and
"Pass complete" message after denied replacement or lock timeout. The existing cache writer now returns a boolean
acknowledgement; the coordinator stays `LOADING` through final save, moves to `LOADED` only on success, and preserves
`ERROR` on failure/exception without a success log. Acquired images stay usable, the last-good index is preserved,
and nested finalizers release transports and the pass lock. Tests also cover unexpected save exceptions and a
concurrent observer while the save is held. Six focused RSS files passed **47 tests**. Terra's final review found
no must-fix; receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone10_terra.md`. Disk denial and
timeout are injected recovery cases, not observed filesystem faults on the operator's machine. This fixes false
success reporting; it does not promise writes to an unavailable filesystem or add alternate storage/retry owners.

6 Dec Spectrum parity failure closure: the full production-owner path file reproduced one failure (Spectrum frame
91) with 17 passing cases. Instrumenting the real motion-span setter showed the product's resolved chrome produced
390 px while the evidence tool's deliberately different specimen produced 393 px. Publishing geometry earlier did
not resolve it and was not retained. `owner_replay` now accepts explicit card chrome while preserving its specimen
default; the parity test supplies the same production chrome resolver as the binding. The full production-owner
file then passed **18 tests**, including default worker identity cases. No product filter, rendering, golden digest
or authored value changed. Terra found no must-fix; receipt:
`.artifacts/evidence/settings/history_audit/20261206_milestone9_terra.md`.

6 Dec freeze-boundary milestone: the speculative ordinary-card pinning concern was not reproduced. Real hidden
two-display Clock2 and Media retirement retries actual `gc.freeze()` while at least one sampled retired Python owner
on each display still exists; it does not claim every graph member is alive then. All sampled presentation/model/overlay/card
references, plus shadows where admitted, disappear after
Qt deferred-delete delivery and before unfreeze. The focused freeze/state-machine gate passed **5 tests**; no GC
policy or scheduling change was made. The unqualified pinning checklist item is pruned. Active network callbacks,
worker release, native early-reveal and mixed-lifecycle acceptance remain separate checks. These tests follow the
repository's existing isolated-freeze test convention and unfreeze in `finally`; they do not run over an intentionally
pre-frozen production session. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone8_terra.md`.

6 Dec live-assembly milestone: two real hidden displays and real Clock activation reproduced interleaved
build/activation on family re-enable. The sole production single-admit chain is replaced by a per-display batch:
build and own every new presentation, then activate in fresh-bind order. Partial builds and failed activations stay
owned for the existing reconstruction/retirement path. Geometry, committed payloads, retained paint/input ordering
and retirement-before-admission remain covered by the L3-a gate. A second-display build refusal after first-display
activation reaches the logged rebuild and completes actual manager cleanup. The live-family/two-phase gate passed
**36 tests**. Terra found no must-fix in the product change; receipt:
`.artifacts/evidence/settings/history_audit/20261206_milestone7_terra.md`. No new provider, cadence, thread, registry
or compatibility API. These tests establish ordering/ownership, not native QML deadlock reproduction or acceptance.

6 Dec mode-cycle refusal milestone: the real manager gesture now reports a false ordinary/takeover cycle admission
once at INFO. The Visualizer continues consuming its owned semantic hit, so a refused mode request cannot become
wallpaper Next. Two refusal cases failed before repair; ordinary/expanded success/refusal routing now passes.
The focused gate passed **22 tests**; Terra independently ran the complete request/double-click/coordinator files
(**80 passed**) and found no must-fix. Receipt: `.artifacts/evidence/settings/history_audit/20261206_milestone6_terra.md`.
An accepted takeover request remains admission/in-flight, not proof that the target frame completed. No timer, state
owner, fallback route or per-frame logging was added.

6 Dec test-exit side-defect recheck: the three evaluator/runtime equivalence cases passed in isolation, then all
**20 tests** in `tests/test_extruded_bubble_studio.py` passed with the suite's real Qt-exit tripwire installed.
The previously asserted unconditional transient-case exit was not reproduced on current source. No exit stub was
added to hide a fail-closed path. If a larger sequence reaches the tripwire, its exact predecessor sequence is the
needed evidence; the old instruction to patch this test unconditionally is pruned.

The lead independently resolved all 379 unique listed commits using `git cat-file --batch-check`. The handover,
including its non-Git findings, remains recoverable at `36eedd6ac:Ifuckeduptodaychangelog.md`. Outstanding L3
two-phase admission, freeze/deferred deletes, failed construction, RSS/prefetch, topology, mode-switch and evidence
limits remain in the authoritative plan and focused as-built doc. The alarming recovery path and retained ordering
defects are repaired above. The redundant handover/inventory can be deleted; no clean bill of health or physical
acceptance of every commit is implied. Historical messages and prior leads' decisions are not behavior proof.
