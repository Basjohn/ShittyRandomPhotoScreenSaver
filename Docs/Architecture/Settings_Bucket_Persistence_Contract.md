# Settings bucket persistence

Owner files, crash safety and the editing path Settings reopens on. How values are stored, changed and drawn from is
[Settings architecture](Settings_Architecture.md).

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
lazy builder, `pill_of(view_state)`, `available(product)`, `warm_in_background`, `reloads_with_settings` and
`pinned_bottom`. `SettingsDialog` derives everything tab-shaped from it: the tab keys and content-stack positions, the
builders, the sidebar, the background-warm list, the tabs a reload refreshes, and the editing-path pill. Construction
and `_reload_all_tab_settings` take the pill from the same `pill_of`, so both hand
`project_settings_bucket_context` the same (tab, pill) for the same view state. A new tab adds one descriptor and owns
its pill vocabulary there; nothing else in the dialog names it. A builder imports its own tab, so a tab that is hidden
or not yet built has loaded nothing.

- **Product gating:** `available(product)` is asked with the running product (`core/product.py`; Contracts, "Products")
  and answers by something it can do, never by its name. An unavailable tab is absent from the sidebar, the content
  stack and the tab-key mapping. No Settings surface compares the store's application name with a literal: "the
  Dashboard keeps Interaction Mode on" has one owner, `current_product().interaction_mode_forced` /
  `effective_interaction_mode`, which the Display tab, Guided Setup and the runtime (context-menu lock and toggle) all
  ask. Bar: `tests/test_dashboard_interaction_single_owner.py`.
- **Remembered tab:** `ui.last_tab_key` is the memory; positions are never persisted. Hiding a tab cannot shift a
  remembered one, and a remembered tab the profile hides keeps its memory while Settings opens on its first tab.
  `ui.last_tab_index` keeps its pre-Themes meaning and is written from the key through that legacy table.
- **Entry view:** a visited tab reopens on its remembered view state (`ui.tab_state`), unless the tab names an entry
  rule (`entry_view_state(remembered)`, asked by `SettingsDialog._restore_tab_view_state` at the tab's **first** entry
  while Settings is open: a tab switch, or Settings opening on the tab; later entries come back to the page one left.
  Building a tab, by the warm queue or a programmatic access, restores the remembered page only and constructs no mode
  body; a reload of the tabs after Reset, Import, Revert or Guided Setup makes the next entry a first one again, and so
  does a tab that says its page is outdated, `entry_outdated`: the chosen Visualizer was changed elsewhere since). The
  Visualizers tab's rule: it opens on the chosen Visualizer's page (the family admitted, Enable Visualizer on, its mode
  enabled and drawable), whose preset row shows the mode's current preset; otherwise on its remembered page (operator, 7
  Dec), or on Setup when that is another mode's page. The chosen Visualizer is the stored one
  (`widgets.spotify_visualizer.mode`), never the tab's page selection (8 Dec: Bubble opened over a live Neon Lake). A
  launch target's page stands at its own entry; afterwards it is a page like any other. Bar:
  `tests/test_settings_bucket_reopen_real_dialog.py`, `tests/test_settings_chosen_visualizer_two_owners.py`.
- **The page looked at and the chosen Visualizer** (operator, 24 Dec) have an owner each. The page's mode is the
  Visualizers tab's: every save of the page, the Studio's and Custom's included, stores that mode's preset and Custom
  and leaves `mode` alone. `widgets.spotify_visualizer.mode` is the one the saver shows. Settings writes it for a page
  in one place, `VisualizersTab.choose_shown_visualizer`, asked once by `SettingsDialog._finish_close`: when Settings
  closes on a Visualizer's own page that is not the chosen one already. Closing on another tab, on Setup, on Fullscreen
  Mode or in Guided Setup, and an end that is not the user's (the engine's exit, `close_for_exit`; a logoff,
  `aboutToQuit`), save the edits and leave the choice. A page chooses only over the choice it was opened over
  (`_stand_over_choice`): what was chosen elsewhere since (a layout slot, a change the saver finished while Settings was
  open) stands until the user opens a page again. The pill of the chosen one carries the house's marker dot. Bar:
  `tests/test_settings_chosen_visualizer_two_owners.py`.
- **A page shows its own preset.** Every way that fills a mode's page (its first build, a preset moved on any page,
  Reset, Import, a display switched on leaving) goes through `_hydrate_visualizer_mode_body`, which lays that mode's own
  preset over the stored section (`visualizer_page_config`, `ui/tabs/visualizers_page_settings.py`). Under a curated
  preset the stored values are not the shown ones, and looking at a page stores nothing, so a page filled with another
  mode's preset showed the stored values and Move To Custom kept them. Same bar.
- **Sections as pills:** a tab of a few sections shows one at a time through `ui/tabs/section_pills.py` (`SectionPills`:
  Display, Accessibility), which owns the pills, the pages and the tab's view state; a chosen pill opens its page at the
  top.
- **One frame for every page** (`ui/tabs/page_frame.py`): the title and, where a page needs them, its words at one
  place; the same left and right edges; `page_around` holds a box with room for its shadow from the start (given later,
  it comes after the box was laid out). The scroll bar's room is always kept, so nothing moves sideways and nothing is
  laid out twice when a heading opens. A page's pills are `NavPill` (`ui/widgets/nav_pill.py`): it brings its own style,
  is measured in the selected, bolder font, and carries the house's marker dot. Bar:
  `tests/test_settings_page_frame.py`. Pills stand in columns between the boxes' edges (`pill_row`,
  `FlowLayout(columns=True)`): on one row as wide as the widest, on more each under one of the row above.
- **A closed heading says what is in it:** `build_bucket_toggle(words=...)`. A described page takes the names of the
  heading's own controls (`words_of`, `core/settings/widget_settings.py`), so they never go stale.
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
  process-local active theme from persistence (`rederive_active_appearance`,
  `ui/appearance_selection.py`: startup's resolution against the open catalogue, persisting nothing), then
  reloads every `reloads_with_settings` tab, Themes included. Theme activation never subscribes to store writes,
  so an unchanged write cannot reach it (AC-07). Bar: `tests/test_settings_theme_rederive_real_dialog.py`.
- **Helper threads:** helper sites (cache clearing, feeds, Gmail, Steam, geocoding, Guided Setup) never build
  private ThreadManagers; they look up the app-shared one (`ThreadManager.require_app_shared`). Under a runtime that
  is the engine's; a Settings-only (CONFIG) session's dialog registers one helper manager for its lifetime and
  releases it when destroyed.
- **Enforcement is layered, not single-owner:** the startup projection and the leave retirement are not alone in keeping
  one path open; each tab's own retirement on a pill or tab change and the per-mode hydration enforce the same contract,
  so removing one layer does not break the real-dialog scenarios. A denied leave (display route, Quick Start Arrange, no
  sources on close) and a failed lazy target build never clear the active path. A full reload deliberately returns the
  Visualizers tab to Setup with every disclosure closed.
- **Keys compare ids, not display names:** comparing a pill's display name with its section id loses that bucket on
  reopen.
- **A bucket body is created hidden, placed in its parent layout, then revealed:** an expanded body shown before it has
  a parent is exposed by Qt as a temporary top-level window (the tiny flashing window at Settings open). Bars:
  `test_initially_open_bucket_is_parented_before_any_show`,
  `test_shared_bucket_builder_does_not_expose_unparented_widgets`; probe `tools/settings_window_probe.py`.

Regression coverage: `tests/test_settings_tab_registry_real_dialog.py` (registry derivation, pill agreement and
projection round trip per tab, profile gating, remembered tab, CONFIG helper manager) and
`tests/test_visualizer_studio_owned_values_real_dialog.py` (no hidden value owners; every body and technical value
round-trips through the cache), both on the real dialog.

## Storage change boundary

A storage change changes the storage implementation, not the editing-path policy above. `SettingsManager` remains the
semantic and notification owner, `JsonSettingsStore` owns the shared in-memory state and revision, and
`OrderedSettingsPersistence` owns ordered, coalesced durable writes and flush acknowledgements. If a change needs that
chain to differ, stop and redesign at the lead's level instead of patching around it. The Visualizer section is nested
in `widgets`; its Custom preset state stays atomic with that section. An unchanged `setValue` makes no revision, and
`SettingsManager.set_many` / `change_set` commit a whole set of writes as one revision with its exact keys.

One recoverable commit boundary covers all changed owner files: a crash, partial write or failed flush never exposes a
mixed revision. Keep the writer's ordering, coalescing, load fence, error acknowledgement and profile isolation, and
cover migration in both directions, backup and restore, and the direct file readers. A storage change owes, before
merge and checked independently of its builder's summary: the list of writers, readers, migration, import, reset and
backup callers and profile roots it changes or leaves; zero revision, write and notice for no change; one revision with
exact keys for a mixed-owner change; fault injection at the commit boundary (all-old or all-new); forward and reverse
migration with interruption; untouched owner files byte for byte; and no second authority, writer, thread or polling.

### Storage design

**Rulings in force:**

- **Unchanged** means `same_stored_value` (strict, type-preserving) at every gate, the store's included,
  `update_metadata` and `replace_all` among them.
- **No cross-process lock**; the stale-view residual below is accepted. A foreign redo record is finished (C0) before
  every commit, single-owner commits included.
- **File names:** `settings_v3.json` (`main`), `settings_v3.visualizer.json`, `settings_v3.terrain.json` and the redo
  record `settings_v3.commit.json`. `settings_v2.json` is the older one-file profile: only ever read, never modified,
  moved or deleted, so it is the pre-split copy and no migration backup is made. Once `settings_v3.json` exists it is
  ignored. An older build keeps reading its own complete v2 profile; downgrade is unsupported, reverse first.

**1. Owner partition.** One pure table decides, `owner_of(key)` in `core/settings/change_set.py`; nowhere else does.

| Owner | File (profile folder) | Holds |
|---|---|---|
| `main` | `settings_v3.json` (path owner `determine_storage_path`, `json_store.py`) | every key not below, plus `metadata` |
| `visualizer` | `settings_v3.visualizer.json` | `widgets.spotify_visualizer` and the root `visualizer_custom_presets`, except the carved leaves |
| `terrain` | `settings_v3.terrain.json` | the carved leaves ("Third owner: terrain") |

- Envelope of every owner file: `{version: 3, profile, snapshot}`; `visualizer` and `terrain` add `owner`; only `main`
  has `metadata` (schema marks, choice stamp). No revision field in any file: `state_revision` is in memory and is the
  only revision source.
- The `widgets` root is split at write time and joined at load; the store, the manager and every key name know nothing
  of it. The writer keeps a dirty owner set, derived from the store's structural sharing, until a request covering it
  is acknowledged. In doubt an owner is marked dirty (over-write, never under-write).
- Values in `main` that are only valid with values in `visualizer` are written by one cross-owner commit:

| # | Invariant |
|---|---|
| I1 | `widgets.monitor_bindings[spotify_visualizer]` with `spotify_visualizer.monitor` |
| I2 | `widgets.layout_slots` payloads copy `enabled/position/monitor/width/height/mode` of the section and apply them back |
| I3 | the metadata schema mark with the migrated section and Custom cache |
| I4 | reset: section reset, Custom cache preserved (`PRESERVE_ON_RESET`), schema marks restamped |
| I5 | import: both owners plus bindings in one `replace_all` |

  `custom_layout` entries naming the Visualizer are `main`'s and no invariant.

**2. Commit protocol and crash table.** The writer thread only; owner payloads are serialised in memory first.
One owner (S): S1 serialise the owner file; S2 temp file, flush, fsync; S3 atomic replace with retries. Two or three
owners (C), taken in `OWNERS` order, with the record `settings_v3.commit.json`
`{kind, owners:[{name, old_sha256, new_sha256, bytes}]}` holding the new owner files as opaque bytes:

| Step | Crash after it: disk | Load does |
|---|---|---|
| S1 / S2 | owner file old, stray temp | all-old; temp ignored |
| S3 | owner file new, others untouched | all-new |
| C0 a record exists and is not this process's own: replay it first (digest-guarded) | as below | as below |
| C1 serialise | all-old | all-old |
| C2 record temp written and fsynced | all-old, stray temp | all-old |
| C3 record replaced into place (the commit point) | files old, record durable | replay: all-new |
| C4 / C5 each owner file replaced in turn | some new, some old, record | replay: all-new |
| C6 record deleted (best effort) | clean | nothing (a record left behind is removed at the next write) |

- Replay, per owner: current digest equals `new`, leave; equals `old`, adopt `new`; neither (a later commit superseded
  it), leave and log. Load adopts the replayed state in memory and marks those owners dirty. Load writes nothing: the
  writer stays the only file writer.
- A failed flush: at S2/S3 or C2/C3 no owner file has changed; at C4/C5 the record is durable and files may be mixed
  until replay. The ticket reports `success=False` with the error, the store stays dirty and keeps the owner set,
  `[SETTINGS_PERSIST]` is logged, and the next `sync()` submits the latest state with the retained set. A failed C6 is
  logged, not a ticket failure.
- Coalescing: a request is a full snapshot, so the newer pending one supersedes the older with the union of their owner
  sets and shared tickets. An in-flight request is never merged.

**3. Load.** Only the path of `settings_v3.json` is a writer path, so `flush_settings_path` and the load fence cover
every owner. Order: read the record, replay it in memory, read the owner files, join them.

| Found | Meaning |
|---|---|
| main missing | `settings_v2.json` if present is the image (migrate), else a fresh profile; a present owner file is an orphan: moved to `backups/` as `*.orphan-<utc>`, never read |
| main is an older-format file of another profile | main alone is refused (`profile_mismatch`, moved to `backups/` as `*.corrupt-<utc>`) and starts at defaults; the other owner files are read as usual, not orphans |
| main `version` below 3 | one-file layout: migrate |
| one-file profile whose `profile` differs | refused as unreadable: defaults, load-failure flag, file never moved or rewritten. The Dashboard profile's earlier name `Screensaver_MC` is accepted |
| main 3, an owner file missing | that owner at canonical defaults, main untouched |
| owner file unparseable or `profile` differs | that owner only: moved to `backups/` as `*.corrupt-<utc>`, at defaults, load-failure flag for it, other owners untouched |
| record unparseable | ignored and kept as `*.corrupt`; mixed files are then possible only after media corruption |
| one owner older than another | not detectable and no error: single-owner commits advance one file; only a record says files must match |

Refused bytes are preserved before the writer admits a replacement commit. All queued files are copied through the
shared durable atomic-write helper before any orphan path is removed. A failure to make the backup directory, copy or
replace fails the write with a logged reason before any owner or record changes; dirty owners and pending quarantine
are retained, and a retry after repair needs no new edit. Orphans are removed before main is created; if removal fails
part-way the commit is refused and the removed orphans remain in the durable backups. A corrupt owner being replaced
stays at its path until the atomic replacement, so a crash cannot turn main into an absent profile.
`read_render_backend_setting` (`render_backend.py`) builds the store, so it gets replay and the owner-complete load.

**4. Migration, reverse, import, export, reset, installer**

- The first `load()` that finds no readable v3 main and a one-file profile takes the one-file snapshot as the image with
  every owner dirty, so the first startup flush writes the set as one cross-owner commit. Interrupted before C3 it
  migrates again; after C3 replay finishes it.
- Reverse: `tools/settings_reverse_split.py --profile P` on a closed profile loads through the store (replay and joins
  included), writes the one-file `settings_v2.json`, and removes the owner files and record only after that write is
  durable. It refuses a profile that is not in the v3 layout.
- Import (`sst_io.py`) and reset (`settings_manager.py`): one change set, one revision, one commit. Export is a
  user-path envelope `{settings_version, snapshot, metadata}`, independent of the layout: SST and preset files never
  learn owners.
- The installers' reset (`scripts/*.iss`) deletes `settings_v2.json`, the three v3 owner files and the record of each
  profile folder. The `SRPSS_MC` directory migration moves the folder, so it carries all files.
- A manager on the same store that did not commit gets its change notice from the committing manager's change set.
- Tools that work on the real profile work on a scratch copy of it through the store (`tools/profile_copy.py`, which
  copies the whole set).

**5. Backup and restore.** The user's restore is SST: export in `ui/settings_dialog.py`, import in
`ui/settings_import.py`. The only backup the manager writes is the QSettings-migration snapshot
(`_write_migration_backup`, `backups/qsettings_snapshot_*.json`), through the shared atomic helper on the manager's
thread at initialisation. Quarantined files are moved to `backups/` by the writer thread and read only by the
operator. Restoring a profile means copying back the whole set (no record) with the app closed; no code path restores
one owner.

**6. Cross-process.** The saver (`/s`) and Settings (`/c`) each build a manager and store in their own process, with no
lock. Owners are written only when dirty, so an untouched one is never overwritten from a stale view; I1 heals
(`reconcile_monitor_bindings`, `ensure_widget_monitor_bindings` rederive bindings); C0 finishes a crashed process's
record. Accepted residuals: a stale `main` re-running the schema migration (I3), and a crash of one process inside
C4..C5 while another writes the same owner.

**Why these files are not a second model.** The owner files are halves of one flat key space in one `snapshot` shape,
read only by the store loader and written only by the writer thread. The redo record is never queried by key, never
answers `get`, carries no revision and is never read after its commit completes; its `kind` field is the only extension
point. A persisted restart request or journal would be ordinary keys committed by the same path, not another file.

### Third owner: terrain

The Shockwave Grid terrain heightmap is one large value held twice (the section and its Custom cache) and changes only
when the terrain is sculpted, so it has its own file and other Visualizer writes do not rewrite it. This is storage
only: the store's image, every reader and every notice key are unchanged, and the layout stays version 3 (a bump would
read every v3 `main` as a one-file profile and set its Visualizer file aside).

- **Carved leaves.** `CARVED_LEAVES` in `change_set.py`, beside `owner_of`, lists exact leaf paths
  (`widgets.spotify_visualizer.shockwave_grid_terrain` and
  `visualizer_custom_presets.shockwave_grid.shockwave_grid_terrain`); another large leaf is one more row.
  `split_snapshot` lifts them into the terrain payload at the same nested path (containers copied, values shared, input
  unchanged, empty containers kept) and `join_snapshot` puts them back, the terrain payload winning. The section leaf
  joins anywhere, missing containers made; the Custom cache leaf joins only into a mode entry the Visualizer payload
  holds as a mapping (`CarvedLeaf.join_needs_parent`), and an entry holding only that leaf stays in the Visualizer file
  as `{}`. A leaf not joined is absent from the image and `terrain` is owed, so the next flush drops it from the file.
  The two copies are stored as two leaves: de-duplication would be a second storage shape to keep correct.
- **Dirty by value, not by key.** `terrain` is owed a write only when a carved leaf's stored value changed, whatever key
  the caller named; a change that the carved leaves alone account for owes `visualizer` nothing. The change set's `keys`
  and `owners` are unchanged (`visualizer`): only the writer's dirty set knows the value rule.
- **Load.** The terrain file follows the load table as the Visualizer file does. In addition: a v3 Visualizer file that
  still holds carved leaves is read as is and both owners are owed, so the next flush moves them in one commit; where
  both files hold a leaf the terrain file wins. Accepted limit: a sculpt made in an older build after a newer one wrote
  the terrain file is lost at the next flush.
- Going from page to page in Settings writes nothing. Its close writes where it was (`ui.last_tab_key`,
  `ui.last_tab_index`, `ui.tab_state`) as one change set: one write, none when nothing changed.

## Scoped camera saves and notice readers

Curated preset saves replace the affected catalogue entry through `replace_preset_from_saved_payload`; whole-mode
reload remains the recovery route when an exact entry replacement cannot be made. Studio view-only commits use
`write_visualizer_view` through the canonical Visualizer settings store. These are existing owner entries, not parallel
persistence paths. The preset files remain operator-authored.

An in-saver orbit save and a camera reset write the view and nothing else on the GUI thread: they refresh no context
menu, which reads no camera value and builds its rows when opened (`context_menu_requested`)
(`tests/test_framed_camera_home_round_trip.py`; the live check's `--orbit-reset` times both gestures).

Settings dialog and Themes-tab listeners read affected leaves through `core/settings/notice_keys.py` (`notice_touches`)
rather than copying the whole widgets root for each notice. Keep one committed change set and exact notice keys.

## Coverage

Editing path: `tests/test_settings_active_bucket_path.py`, `tests/test_settings_bucket_single_open_contract.py` and
`tests/test_settings_bucket_reopen_real_dialog.py`. Storage: `tests/test_settings_owner_*.py` and
`tests/test_settings_terrain_owner.py`.
