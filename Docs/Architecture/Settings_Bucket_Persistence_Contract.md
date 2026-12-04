# Settings bucket persistence

Only the active pill's editor context (or active tab where no pills exist) retains its last-open editing path for
reopening Settings. Inactive pills and unrelated tabs present as closed, including after lazy reconstruction. Nested
ancestors remain open only to expose the selected leaf. Fresh profiles start closed. Preset choice, current mode and
stored Settings values remain independent of disclosure state.

The Visualizer Advanced / Technical disclosures and their Technical leaves are retired (AC-23): no mode body builds
them (every mode is edited in its Studio), canonical defaults no longer declare their three maps, and the projection
drops a stored profile's old members once (`Persisted_Input_Compatibility.md`).

`core/settings/ui_bucket_state.py` owns canonical normalization and `project_settings_bucket_context` /
`retire_settings_bucket_context`. The Settings dialog and tab navigation apply that projection; shared bucket helpers
close unrelated live branches silently. Existing per-control maps remain the persistence schemas. Navigation does not
create a second context store, scheduler or polling owner. Connector rails derive from the visible hierarchy and do
not own persistence.

## Tabs and pills: one registry

`ui/settings_tabs.py` holds one `SettingsTabDescriptor` per top-level tab, in sidebar order: key, Title Case label,
lazy builder, `pill_of(view_state)`, `available(profile)`, `warm_in_background`, `reloads_with_settings` and
`pinned_bottom`. `SettingsDialog` derives everything tab-shaped from it: the tab keys and content-stack positions, the
builders, the sidebar, the background-warm list, the tabs a reload refreshes, and the editing-path pill. Construction
and `_reload_all_tab_settings` take the pill from the same `pill_of`, so both hand
`project_settings_bucket_context` the same (tab, pill) for the same view state. A new tab adds one descriptor and owns
its pill vocabulary there; nothing else in the dialog names it.

- **Profile gating:** `available(profile)` reads `SettingsProfile.current()`, which asks the one product-identity
  predicate (`core/dashboard.py`); a new product profile extends that predicate, never a second resolver. An unavailable
  tab is absent from the sidebar, the content stack and the tab-key mapping. No Settings surface compares the store's
  application name with a literal: "the Dashboard build keeps Interaction Mode on" has one owner,
  `core.dashboard.interaction_mode_forced` / `effective_interaction_mode`, which the Display tab, Guided Setup and the
  runtime (context-menu lock and toggle) all call. Bar: `tests/test_dashboard_interaction_single_owner.py`.
- **Remembered tab:** `ui.last_tab_key` is the memory; positions are never persisted. Hiding a tab cannot shift a
  remembered one, and a remembered tab the profile hides keeps its memory while Settings opens on its first tab.
  `ui.last_tab_index` keeps its pre-Themes meaning and is written from the key through that legacy table.
- **Lazy bodies:** only the initial tab builds synchronously; `warm_in_background` tabs build after first paint,
  staggered and cancellable; every other tab builds when visited.
- **No hidden value owners:** a tab or mode body whose values another surface edits (the Visualizer Studios) keeps
  them in a value cache, never in hidden QWidgets. Each Visualizer mode body is the preset row with OPEN STUDIO, its
  3D Detail row where it has one, and one sentence; `_<prefix>_lazy_values` owns its body and technical (audio
  analysis) values (`ui/tabs/media/spec_mode_builder.py`). The page's shared Bar Appearance and Rainbow families are
  spec entries of each owning mode (non-body `bar_appearance` / `rainbow` buckets) held in the page's value cache
  `_visualizer_family_lazy_values` (`ui/tabs/media/visualizer_mode_binding.py`); the page builds no widget for them,
  and the Studio's family load writes that cache. Bar: `tests/test_visualizer_shared_families_spec.py`.
- **Reset and Import:** `_reload_all_tab_settings` is the one reset/import edge. It first re-derives the
  process-local active Settings and Widget themes from persistence (`rederive_active_themes`,
  `ui/settings_theme_selection.py`: startup's resolution against the built catalogs, persisting nothing), then
  reloads every `reloads_with_settings` tab, Themes included. Theme activation never subscribes to store writes,
  so an unchanged write cannot reach it (AC-07). Bar: `tests/test_settings_theme_rederive_real_dialog.py`.
- **Helper threads:** helper sites (cache clearing, feeds, Gmail, Steam, geocoding, Guided Setup) never build
  private ThreadManagers; they look up the app-shared one (`ThreadManager.require_app_shared`). Under a runtime that
  is the engine's; a Settings-only (CONFIG) session's dialog registers one helper manager for its lifetime and
  releases it when destroyed.
- **Enforcement is layered, not single-owner:** the startup projection and the leave retirement are not alone in keeping one path open; each tab's own retirement on a pill or tab change and the per-mode hydration enforce the same contract, so removing one layer does not break the real-dialog scenarios. A denied leave (display route, Quick Start Arrange, no sources on close) and a failed lazy target build never clear the active path. A full reload deliberately returns the Visualizers tab to Setup with every disclosure closed.
- **Keys compare ids, not display names:** a Transition's Advanced bucket never survived reopen while the projection compared the pill's display name with its section id (23 Oct 2026).
- **A bucket body is created hidden, placed in its parent layout, then revealed:** an expanded body shown before it has a parent is exposed by Qt as a temporary top-level window (the tiny flashing window at Settings open). Bars: `test_initially_open_bucket_is_parented_before_any_show`, `test_shared_bucket_builder_does_not_expose_unparented_widgets`; probe `tools/settings_window_probe.py` (zero extra top-level windows across opens and tabs on 24 Oct 2026; the originally reported flash stayed unreproduced and unattributed, and the ordering fix is kept as hardening).

Regression coverage: `tests/test_settings_tab_registry_real_dialog.py` (registry derivation, pill agreement and
projection round trip per tab, profile gating, remembered tab, CONFIG helper manager) and
`tests/test_visualizer_studio_owned_values_real_dialog.py` (no hidden value owners; every body and technical value
round-trips through the cache), both on the real dialog.

## Storage change boundary

The planned proportional-persistence work in `Current_Plan.md` item 6 changes the storage implementation, not this
editing-path policy. `SettingsManager` remains the semantic and notification owner; `JsonSettingsStore` owns the
shared in-memory state and revision, and `OrderedSettingsPersistence` owns ordered, coalesced durable writes and
flush acknowledgements. The Visualizer section is nested in `widgets`; its Custom preset state must remain atomic
with that section. The store's unchanged `setValue` already avoids a revision, but `SettingsManager.set_many`
currently calls `set` separately (apart from its display grouping), and bulk/metadata operations have their own
revision behavior. They do not yet implement the planned one-revision, exact-key change-set contract.

Before choosing a split-file format, establish a recoverable commit boundary across all changed owner files: a crash,
partial write or failed flush must never expose a mixed revision. Preserve the existing writer's ordering,
coalescing, load fence, error acknowledgement and profile isolation; include migration in both directions, backup
and restore, and direct file readers. Tests must exercise real manager/store operations and fault boundaries, not
only independent file replacement. The existing Studio value-cache and active-path projection remain authoritative;
the later L0–L7 live-session work is not implemented by this storage change.

The planned implementation and proof proceed in these bounded slices:

1. **Admission and baseline:** reconcile the accepted native Studio route and its prerequisite with the scoped N5.8
   residuals before implementation, without treating every residual as an automatic blocker. Inventory actual direct
   file readers, profile paths, import/reset and backup owners; measure current single-key and Visualizer writes on a
   synthetic real-sized copy.
2. **Commit and migration design:** specify owner partitions, one recoverable commit point, partial-write recovery,
   backups and both directions of one-file migration. Define cross-process and profile behavior from actual callers;
   exercise fault boundaries without introducing another writer or settings authority.
3. **Logical change set:** provide one revision and exact canonical changed-key notifications for a committed set,
   including derived display bindings and Visualizer-plus-Custom changes. Prove unchanged and mixed changes, metadata,
   shared managers, writer coalescing and in-flight acknowledgements through the real manager/store seam.
4. **Owner-scoped persistence:** implement the admitted storage design and adapt direct readers, reset and restore.
   Fault-injection tests must prove each cross-owner result is all-old or all-new, untouched owner bytes stay unchanged,
   errors remain visible, and profiles and migrations remain isolated.
5. **Acceptance:** run proportional focused persistence, structural-sharing, Visualizer, bucket and real-dialog tests;
   compare the same real-sized workload before and after and run the planned invisible saver check. A compiled run is
   only made when the operator calls one. Update the affected `Spec.md` and focused contracts with the landed design.

### Storage design (4 Dec, ruled)

**Lead's rulings; where the text below differs, these hold, and slice 4 rewrites the affected rows when it lands:**

- **Unchanged** means `same_stored_value` (strict, type-preserving) at every gate, the store's included (question 1,
  option B).
- **No cross-process lock**; the stale-view residual of section 7 is accepted. C0 (finish a foreign redo record)
  precedes every commit, single-owner commits included.
- **File names:** the split layout is `settings_v3.json` (`main`), `settings_v3.visualizer.json` and
  `settings_v3.commit.json`. Migration reads `settings_v2.json` and never modifies or deletes it: it is the pre-split
  copy, so step M0 and the `pre_split` backup go, and so does the "main `version` 2 beside a `visualizer` file is an
  orphan" rule. Once `settings_v3.json` exists the v2 file is ignored. An older build keeps reading its complete,
  older v2 profile. The reverse tool writes `settings_v2.json` from the store and removes the v3 set. The installers'
  reset deletes the v3 set too.

Draft for slice 2; slices 3 and 4 are briefed from it once the lead rules. Facts come from the slice 1 inventory
(`.artifacts/evidence/settings/write_baseline/20261204_slice1_baseline/owner_inventory.md`, cited "inv. W/R/T n").
Fixed inputs held: two owner files, single-owner commit by one atomic replace, cross-owner commit by one durable
redo record on the existing writer thread. Authority chain unchanged:
`SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence`. Nothing below is a settings model.

**1. Owner partition** (one pure `owner_of(key)` table beside `STRUCTURED_SETTINGS_ROOTS`; nowhere else decides)

| Owner | File (profile folder) | Holds |
|---|---|---|
| `main` | `settings_v2.json` (unchanged name: path owner stays `determine_storage_path`, `json_store.py:423-441`) | every key except the next row, plus `metadata` |
| `visualizer` | `settings_v2.visualizer.json` | `widgets.spotify_visualizer` (the section inside the `widgets` root) and the root `visualizer_custom_presets` (`visualizer_presets.py:59`) |

- Envelope, both files: `{version: 3, profile, snapshot}`; `visualizer` adds `owner: "visualizer"`; only `main` has
  `metadata` (store-level dict, one owner: schema marks, choice stamp). No revision field in either file: today's
  file has none (`persistence.py:408-413`), `state_revision` stays in memory and is the only revision source.
- The `widgets` root is stored split at write time and re-joined at load; the store, the manager and every key name
  stay as they are. The writer derives the dirty owner set from the store's structural sharing
  (`stored_values.py:57`, `share_unchanged` keeps unchanged sub-values identical); when in doubt it marks the owner
  dirty (over-write, never under-write). The store's single `_dirty` flag (`json_store.py:318-320`) becomes a dirty
  owner set, retained until a request covering it is acknowledged (`:291-316`).
- Cross-owner invariants in real callers (each must be written only by one cross-owner commit):

| # | Value in `main` only valid with value in `visualizer` | Evidence |
|---|---|---|
| I1 | `widgets.monitor_bindings[spotify_visualizer]` with `spotify_visualizer.monitor` | `monitor_routes.py:60-70`; `settings_manager.py:659-664` (reconciled inside the widgets write) |
| I2 | `widgets.layout_slots` payload copies `enabled/position/monitor/width/height/mode` of the section; `apply_layout_slot` writes them back | `layout_slots.py:379-383`, `:255` |
| I3 | metadata schema mark with the migrated section and Custom cache | `settings_manager.py:805-864` (mark at `:863`), `:699-705`, also called from `set('widgets')` at `:1306` |
| I4 | reset: section reset, Custom cache preserved (`PRESERVE_ON_RESET`), schema marks restamped | `defaults.py:62`, `settings_manager.py:2070-2118` |
| I5 | import: both owners plus bindings in one `replace_all` | `sst_io.py:429-505`, `:306-338` |

  Not an invariant (same owner): section with Custom cache (`display_manager.py:2285-2294`,
  `visualizer_settings_context.py:261`). `ui.visualizer_bucket_states` does not read section values
  (`ui_bucket_state.py:248`). Not verified: `custom_layout` entries naming the Visualizer
  (`custom_layout_owner.py:943`).

**2. Commit protocol and crash table.** Writer thread only; owner payloads are serialised in memory first.

Single-owner (S): S1 serialise the owner file; S2 temp file + flush + fsync (`persistence.py:422-429`); S3 atomic
replace (`:445-499`, existing retries). Cross-owner (C), record `settings_v2.commit.json`
`{kind, owners:[{name, old_sha256, new_sha256, bytes}]}` with the new owner files as opaque bytes:

| Step | Crash after it: disk | Load does |
|---|---|---|
| S1 / S2 | owner file old, stray temp | all-old; temp ignored |
| S3 | owner file new, other owner untouched | all-new |
| C0 a record exists and is not this process's own: replay it first (digest-guarded), then continue | as below | as below |
| C1 serialise both | all-old | all-old |
| C2 record temp written + fsync | all-old, stray temp | all-old |
| C3 record replaced into place (the commit point) | files old, record durable | replay: all-new |
| C4 first owner file replaced | one new, one old, record | replay: all-new |
| C5 second owner file replaced | both new, record | digests equal new: all-new, record removed at the next write |
| C6 record deleted (best effort) | clean | nothing |

- Replay rule per owner: current digest == `new` leave; == `old` adopt `new`; neither (a later commit superseded it)
  leave and log. Load adopts the replayed state in memory and marks those owners dirty; the next write rewrites
  them and removes the record (C6). Load itself writes nothing, so the writer stays the only file writer.
- Failed flush: a failure at S2/S3 or C2/C3 changes no owner file (S3/C3 are atomic replaces); at C4/C5 the record is
  durable and files may be mixed until replay. In every failure the ticket reports `success=False` with the error
  (`persistence.py:377-378`), the store stays dirty and keeps the owner set (`json_store.py:291-316`), `[SETTINGS_PERSIST]`
  is logged. The next `sync()` submits the full latest state with the retained owner set; a leftover own record is
  superseded by that commit's own C3 (it names every owner this process left unfinished). C6 failure is logged, not a
  ticket failure (the commit is complete at C5).
- Coalescing: the request is a full snapshot (`persistence.py:177-187`), so the newer pending request supersedes
  the older. Rule: the merged request's owner set is the union of the owner sets, tickets are shared (existing
  behaviour), so pending {visualizer} followed by {main, visualizer} writes once, as a cross-owner commit. An in-flight
  request is never merged (existing). `coalesced` keeps counting merged requests.

**3. Load.** Discovery: `settings_v2.json`, then the record, then `settings_v2.visualizer.json`; only the path of
`settings_v2.json` is a writer path, so `flush_settings_path` and the load fence (`json_store.py:90-115`, 4 retries)
cover both owners unchanged. Order: read record, replay in memory (section 2), read both files, join `widgets`.

| Found | Meaning |
|---|---|
| main missing | fresh profile; a present `visualizer` file is an orphan (installer reset) and is moved to `backups/` as `*.orphan-<utc>`, never read |
| main `version` 2 | one-file layout: migrate (section 4); a `visualizer` file beside it is an orphan |
| main 3, visualizer missing | visualizer owner at canonical defaults (as a missing file today), main untouched, logged |
| owner file unparseable or `profile` differs | that owner only: moved to `backups/` as `*.corrupt-<utc>`, owner at defaults, load-failure flag for that owner, other owner untouched (today's whole-file reset at `settings_manager.py:155-163` becomes owner-scoped) |
| record unparseable | ignored and kept as `*.corrupt`; mixed files are then possible only after media corruption (the one residual) |
| owner "older" than the other | not detectable and not an error: single-owner commits legitimately advance one file; only a record can say a pair must match |

`read_render_backend_setting` (`render_backend.py:50-60`, key `display.render_backend_mode`, stamp in `metadata`, both
`main`) keeps its code: it builds the store, so it gets record replay and the same owner-complete load. It parses the
`visualizer` file too (today's whole-file cost); a main-only load is an optimisation not proposed here.

**4. Migration, reverse, import, export, reset, installer**
- When/kind: first `load()` that finds main `version` 2 (RUN or CONFIG, whichever opens first). It runs as one
  cross-owner commit from the first startup flush (`settings_manager.py:253`) with a pre-step M0: byte copy of the old
  file to `backups/settings_v2.pre_split_<sha8>.json` (temp + fsync + replace, writer thread; the name carries the
  source digest, so a rerun or the other process rewrites the same file). The record is C3 only after M0 is durable.
- Interrupted: before M0 done, or before C3: old single file intact, migrates again. After C3: replay finishes it.
  A crash inside M0 leaves a temp only. Two processes migrating the same bytes produce the same files.
- Reverse (bounded): one operator command `tools/settings_reverse_split.py --profile P` (slice 4) on a closed profile:
  loads through the store (record replay included), writes the `version` 2 single file through the writer's
  retained one-file serialiser (the `_write_snapshot` shape, no second serialiser), removes the owner files and
  record after that write is durable. The `pre_split` backup is the manual fallback.
- Older build on a migrated profile (cannot be changed): it ignores `version` (`json_store.py:189`), loads `main`
  without the Visualizer, fills defaults and writes a full one-file profile; its Visualizer view is defaults. The
  next new build sees `version` 2 plus a `visualizer` file, treats the file as an orphan (section 3) and migrates
  the old build's file; the Visualizer edits made by the new layout since are in the orphan and the `pre_split`
  backup, not restored automatically. Downgrade is unsupported; reverse first.
- Import (`sst_io.py:429-505`) and reset (`settings_manager.py:2070-2118`): one change set, one revision, one
  commit (cross-owner when both are touched, which they are). Export (`sst_io.py:363-426`): unchanged, a user-path
  envelope `{settings_version, snapshot, metadata}` independent of layout.
- Installer reset (`SRPSS_Screensaver_Installer.iss:104-106`, Dashboard `:114-115`) deletes only `settings_v2.json`:
  with the orphan rule that already resets everything; slice 4 also deletes the owner file and record (no new
  behaviour required of the build). Directory migration `SRPSS_MC` (`json_store.py:444-480`) moves the folder, so it
  carries all files.

**5. Backup and restore.** User restore is SST: export `ui/settings_dialog.py:2280`, import `ui/settings_import.py:102`
(both wired); `backup_settings` (`settings_manager.py:2022-2053`) has no product caller and is deleted in slice 4.
Machine recovery is the `pre_split` copy plus the `*.corrupt/*.orphan` files, all under `backups/`. Rule: every file
under `backups/` is written by the writer thread with the shared atomic helper; `_write_migration_backup`
(`settings_manager.py:372-386`) keeps its content and moves to that helper (slice 4). Restore of a profile means
restoring the whole set (main, visualizer, no record) by copy with the app closed; no code path restores one owner.

**6. The ten questions**

| # | Proposed rule (deciding callers) |
|---|---|
| 1 | Lead must rule. A: keep `==` at the store gate (`json_store.py:354`; revision gate `settings_manager.py:1286-1327`): no behaviour change, so L0-L7 A1 counts are stable; a 1/1.0/True type flip is dropped. B: strict `same_stored_value` (`stored_values.py:35`), already the rule for the Visualizer helpers (`settings_manager.py:1439`, `visualizer_mode_activation.py:72`, `visualizer_settings_snapshot.py:318`) and probed by `tests/test_settings_visualizer_route_write_cost.py` (`_PROBE_VALUES` True/1/0): types stay as written, a slider emitting `50.0` over `50` writes once. Found no caller that needs loose equality; searched `same_stored_value`, `setValue`/`set` gate readers and tests naming the pair, so absence is not proof. |
| 2 | Yes: `update_metadata` and `replace_all` compare and bump only on change (`json_store.py:393-402`). Deciding callers: `settings_manager.py:703,727,1822` (guarded or unconditional), reset/import/migration. Cost: one state compare on rare paths. |
| 3 | Keep `'*'` for listeners that need it (`scene3d_tab.py:122`, `themes_tab.py:312`, `transitions_tab.py:197`) and add the exact key list to the change set; one revision. |
| 4 | Section 5. |
| 5 | Slice 3 change set: Custom cache and section in one revision through the one `replace_visualizer_runtime_preset_state` shape (`visualizer_settings_context.py:261` then `visualizers_tab.py:688` today). |
| 6 | Real-profile tools move to a copied/temporary base in slice 4; no design change. |
| 7 | SST and preset files keep their own envelope (`settings_version`, `snapshot`) and never learn owners (T6); only the profile-file readers T1, T2 and the 16 tests change. |
| 8 | Yes: derived `display.monitor_bindings` (`settings_manager.py:1283-1300`) is named in the key list; listener count of that key not verified. |
| 9 | Section 7. |
| 10 | Slice 5 reruns the tool with the Custom cache built by the canonical builder (`build_normalized_custom_snapshot`) for each registered mode id, never from preset content. |

**7. Cross-process.** RUN (`main.py:610`, `/s`) and CONFIG (`main.py:871`, `/c`) each build a `SettingsManager` and
store in their own process; there is no cross-process lock today and none is proposed. One file today: the last
whole-file replace wins and the file is always one process's complete view. Two files add one thing: process A's
`visualizer` commit with process B's `main` commit, each from its own stale view, can pair a newer owner with an
older one (for I1 the pair differs from either process's view). Mitigations without a lock: (a) owners are written
only when dirty, so an untouched owner is never overwritten from a stale view (better than today); (b) I1 heals,
`reconcile_monitor_bindings` and `ensure_widget_monitor_bindings` rederive bindings (`monitor_routes.py:52-55`,
`display_manager.py:3256`); (c) the C0 rule finishes a crashed process's record before another commit. Residuals:
I3 under a stale `main` (migration re-run; its idempotence is not verified, test below) and a crash of A inside
C4..C5 with B writing the same owner in that window. No lock or polling is justified by that; lead must rule only if
it wants to accept the residual (accept: nothing built; refuse: an advisory lock file around C3..C5, new surface).

**8. L0-L7 room.** One revision per committed set stays the in-memory `state_revision`; the change set (slice 3) is
`{keys, owners}`, exact canonical keys; its owners decide single or cross commit, so a transaction closure spanning
owners is one commit. Persisted restart requests are ordinary keys/metadata in `main`; a persisted revert journal, if
L0 decides previews survive a crash, is ordinary keys committed by the same path; nothing here reads the record or
adds a file for it. The record `kind` field is the only extension point, and it carries no settings.

**9. Tests for slices 3 and 4** (real `SettingsManager` and store on temp bases; crash = an injected exception on the
named step, then a fresh store on the same path)

| Class | Hostile condition | Seam | Expected |
|---|---|---|---|
| unchanged = zero | repeat `set`, `update_metadata`, `replace_all` with equal values | manager calls, `persistence_snapshot()`, file mtimes | revision, writes started and bytes unchanged |
| one set = one revision | `set_many` across both owners; Settings-tab save of section + cache | store revision, `settings_changed` listener | one revision, one commit, exact key list |
| cross-owner crash | stop at each of C1..C6 | `persistence._atomic_replace_durable` (the existing module function) and temp writes | reload shows all-old before C3, all-new from C3 |
| single-owner crash | stop at S2, S3 | same | other owner bytes identical; owner old or new |
| failed flush visible | replace raises at C2, C4, S3 | same, then retry | ticket false, store dirty with owner set, next write all-new, log line present |
| coalescing | pending {visualizer} then {main, visualizer} | writer with a blocked in-flight write | one cross-owner commit, shared tickets, `coalesced` +1 |
| foreign record | record from another pid, digests old/new/neither | files placed on disk | C0 finishes or skips, no mixed pair |
| untouched bytes | change `main` only, then `visualizer` only | file hashes | the other file byte-identical |
| migration | one-file profile; crash at M0, before C3, after C3 | files placed, fresh manager | final layout identical in each case, `pre_split` backup byte-equal to the source |
| reverse | migrated profile, then reverse tool | tool on temp base | one-file profile equal to the pre-split view; owner files and record gone |
| orphan/downgrade | `main` v2 beside a `visualizer` file; main missing beside one | files placed | orphan moved to `backups/`, never read |
| owner corrupt | truncate `visualizer`; truncate `main` | files placed | scoped reset of that owner only, `*.corrupt` kept |
| profile isolation | Normal and Dashboard stores, crash in one | two bases | other profile's files and record untouched |
| invariants | I1 to I5 each written via the public calls | manager | no commit leaves one side changed |
| I3 idempotence | schema migration run twice | manager | second run changes nothing |
| R1 | record present, backend key in the replayed owner | `read_render_backend_setting` | replayed value |

**New files on disk: who writes, who reads, why not a model.**
`settings_v2.visualizer.json`: written only by the writer thread, read only by the store loader; it is the
Visualizer owner's half of the one profile, the same flat key space and the same `snapshot` shape, with no key the
manager cannot already address. `settings_v2.commit.json` (redo record): written and deleted only by the writer
thread, read only by the writer's C0 and the store loader's replay; it holds opaque owner bytes and digests, is never
queried by key, never answers `get`, carries no revision and is never read after its commit completes.
`backups/settings_v2.pre_split_<sha8>.json`, `*.corrupt-<utc>`, `*.orphan-<utc>`: written by the writer thread (one
byte copy or move each), read only by an operator or the reverse tool; the store never loads them. The temp files
`.settings_v2*.<pid>.tmp` are the existing mechanism. No file adds a revision source, a manifest or a second store.

### Implementation audit bar

This storage change has a large blast radius despite looking mechanical. A bounded implementer may execute it, but
the following receipts are mandatory before merge and are checked independently from the implementer's summary:

- one owner inventory showing every writer, direct reader, migration/import/reset/backup caller and profile root that
  changes or deliberately remains untouched;
- no-change operations proving zero revision movement, zero durable write and no notification churn;
- one mixed-owner committed change proving one semantic revision and exact changed-key notification;
- fault injection at the recoverable commit boundary proving a crash/failed flush exposes all-old or all-new state,
  never mixed owner revisions;
- forward and reverse migration on synthetic profiles, including backup/restore and interrupted migration;
- byte preservation for untouched owner files and isolation between Normal/Dashboard profiles;
- caller sweep after the final shape is known, not only after the first implementation pass;
- an independent audit of the diff and receipts for duplicate settings authority, second writer/thread, hidden
  polling, widened migration scope, or tests that only restate implementation internals.

If any of those requires changing the documented authority chain
`SettingsManager -> JsonSettingsStore -> OrderedSettingsPersistence`, stop and redesign at the lead level instead
of teaching a local patch around the invariant.

## Coverage

Focused regression coverage lives in `tests/test_settings_active_bucket_path.py`,
`tests/test_settings_bucket_single_open_contract.py` and `tests/test_settings_bucket_reopen_real_dialog.py`: selected
context, nested ancestors, tab/pill changes, lazy reopening, migration and real-dialog round trips. Operator acceptance
of the persistence and connector-rail work is recorded in source control; any new defect enters `Current_Plan.md`.
