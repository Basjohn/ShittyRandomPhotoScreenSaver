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
