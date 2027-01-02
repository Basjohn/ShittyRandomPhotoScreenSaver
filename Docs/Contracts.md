# Contracts — Current Owner Map

`Current_Plan.md` owns work admission. This file owns fast current-owner routing: find your subject among the headings
and read that section.

## Physical presentation

The behaviour a user sees, and the secure-desktop and barrier rules, are `Spec.md` -> Lifecycle. The design SMP's rungs
follow is `Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md`; it admits no player, audio-source or
library work. Canonical `SettingsManager` stays the value authority throughout. Open acceptance:
`Docs/Tasks/Validation.md` (Live Settings natively) and `Docs/Tasks/Watchlist.md` (L5-j).

### Settings session: routes

`engine/settings_session.py` is the engine-owned asynchronous session, chosen by `use_session_route`: every RUN with an
initialized display generation (Dashboard, ordinary saver, Diagnostic build), on any desktop (R-291).

| Route | Behaviour |
| --- | --- |
| Dashboard, saver and Diagnostic RUN | the session: displays stay, paused, under Settings |
| a saver whose displays are not up yet | stop, open Settings, restart |
| CONFIG `/c` | Settings with no engine or display generation; Finish & Run enters RUN. No Revert Changes |
| PREVIEW `/p` | shows nothing |
| Guided Setup for a launch without sources | before the engine's normal launch, not a session |
| a second or targeted request | `refocus_session`: the one dialog navigates through its tab, capability and pending-draft gates; unknown or disabled targets and Guided Setup refuse with a log line; an owned Studio is raised |
| Studio, Guided Setup, Arrange | inside the same dialog and session; an open Edit or Arrange draft is resolved first, so only one editor owns a draft |

### Settings session: windows and overlay

- Every display shows the PAUSED overlay (a full dim behind a bold centred PAUSED), faded in first by the startup-reveal
  coordinator; the dialog is built and shown once it is up, display input is held meanwhile, and QML never animates it.
  The one pause owner every trigger shares is `engine/pause_owner.py`.
- A session is interactive (R-279). Display windows kept on top (their own stays-on-top hint says so; the Qt hint stays)
  leave the topmost band at the open and return at every end path (`_hold_session_windows` /
  `_release_session_windows`, natively through `core/windows/window_band.py`). The open lowers visible windows; the
  close returns exactly those, hidden since or not; a window without the hint never enters the band.
- The dialog, and a Studio opened from it, is owned by the display window on the primary screen and follows that
  window's real band (`ui/settings_owner.own_window`). What Settings opens in other programs comes over the paused
  displays too, and so can the taskbar.
- Settings and the Studios always have a taskbar button (`WS_EX_APPWINDOW`, set again at every show;
  `core/windows/taskbar_button.py`); display and tool windows never have one (operator, 7 Dec).

### Settings session: what applies when

- **While open** only retained appearance applies per edit: the store's observer records the written keys and posts one
  queued drain (`engine/settings_live_edit.py`; the observer records and posts, nothing else). A drain applies the
  stored value against what the display presents, through `engine/settings_live_apply.py`, whose table is the one place
  a key is classified. No timer, no poll, and no apply entry writes the store. A key with no runtime consumer is not
  looked at. An unnamed key waits for the close, and every later edit with it. A failed apply ends per-edit applies for
  the session and makes the close rebuild.
- **Held for the close** (`HELD_FOR_CLOSE_GROUPS`): the Visualizer's look, mode and overlays (a parked Visualizer is
  never unparked or activated), image sources, the Widget theme, geometry, presence, and whatever an owner reads only at
  its admission.

| What changed | At the close |
| --- | --- |
| nothing, or anything the rows below carry | the generation is kept (the renewal below) |
| widget family, instance or Visualizer switched on or off; an instance's admission leaves | the renewal retires and admits the owners |
| appearance, geometry, the photo rotation and transition settings, Interaction Mode, pixel shift, stacking | applied to the retained owners; photo settings from the next picture |
| `sources` | one in-place source rebuild while the Visualizer is parked (below); a failure is the full rebuild |
| Visualizer mode | the renewal admits a new Visualizer in the stored mode; the store is never written back to the old mode |
| the displays shown (`display.show_on_monitors`, monitor bindings) | the labelled rebuild: the windows and compositor are what changes |
| keys read only at a start (`NEXT_START_KEYS`, `core/settings/session_changes.py`: backend, surface format, workers, image cache, prefetch depth, queue history) | kept; applied at the next start. The dialog says so from the same set |
| anything unclassified, or an apply that fails | logged, then full recovery behind the destruction barrier |

Exhaust safe local recovery before escalating to replacement; size, placement or viewport changes alone never justify
it. `tests/test_settings_live_every_leaf_l7a.py` holds every default leaf to "kept, or the labelled rebuild".

### Settings session: the close

- Every kept exit, a no-change one included, is one partial rebuild (operator, 6 Dec). The compositor (windows,
  wallpaper, transitions, sources, services) stays; every family instance and the Visualizer are retired and admitted
  fresh from the store while the Visualizer is parked (`engine/displays_renewal.py`), on every display
  before any is admitted, so a family's shared runtime owner is built from the store too. It runs behind the start-up
  reveal gate, closed first; after the unpark the coordinator holds, opens every gate behind the PAUSED dim, then lifts
  PAUSED (`engine/renewal_fades.py`, `SETTINGS_EXIT`). The Visualizer never resumes warm.
- A layout load is the same renewal (`engine/presentation_renewal.py`) with shorter fades, no PAUSED and no session
  (`engine/layout_load.py`, `LAYOUT_LOAD`).
- GC: thaw before the retirements, one collection after them and before the unpark, freeze when the exit's reveal ends
  (`tests/test_settings_exit_renewal.py`), an O(1) boundary on a visible frame (R-289).
- A Visualizer preset written while the session is open changes the process's catalogue, which the renewal reads; such a
  note carries `renewal_carries=True` and keeps the generation, any other outside-store note rebuilds (R-288).

### Settings session: stored geometry, fades and theme

- Arrange persists through `rendering/custom_layout_commit.py`; the journal gets exact section changes, never an open
  `widgets` root. The close's geometry step covers the custom-layout map, position, monitor and margin leaves and the
  per-instance monitor bindings; the renewal then places everything. No new layout owner, observer or timer.
- A theme change commits once, at the close, through the existing typography, family and card owners; metadata-only
  changes do no presentation work, and the Visualizer engine is retained. Frame and shadow edits use the existing card's
  scoped refresh, also while parked. A refused apply takes the logged recovery.
- Fades keep their owners: the Visualizer's mode-transition clock, the ordinary host's cover under an Expanded
  Visualizer, and `fadeOpacity` / `startupRevealOpacity` for widgets. Do not repurpose the startup latch for every
  Settings change. No coordinated fade surrounds a typography change.
- **Z (operator, 29 Dec)** multiplies every display's reveal gate by one number (`StartupReveal.set_shown`,
  `engine/hidden_widgets.py`), faded by the reveal's own coordinator; it adds no opacity property and changes no gate.
  Nothing is stored: V, Edit, a layout load, the way back from Settings and a new generation show the widgets again.

### Settings session: Undo and Revert Changes

- A theme click and an Arrange Apply are Undo steps (`ui/settings_undo.py`, `store_step`): the store's observer hands
  over the keys and old values, no key list is kept by hand. A step writes only while every key still holds the value
  the step expects, else it is dropped and logged; while an Arrange draft is unapplied no store step runs.
- Revert Changes exists only on the session route (`engine/settings_session_revert.py`): disabled until the journal
  holds a net change, unavailable after a whole-store write (Reset, Import) and during Guided Setup. It confirms in a
  window-modal popup (no nested `exec()`), writes the start values back through `core/settings/store_write_back.py`,
  clears Undo and re-reads every control.

### In-place source rebuild

`engine_handlers.reinitialize_sources_in_place` serves both the Settings close and a direct source event.

- The session's net changed keys decide, not the deferral flag: a reverted edit rebuilds nothing. A flag already set
  when the session opened is served at its close, or stays for the first initialisation if sources never initialised.
- It reports success only after invalidation, cache clearing, source and queue build, prefetch replacement and refresh
  admission all succeeded. The failing stage is logged at ERROR; a Settings close then rebuilds, a direct event requests
  the generation-checked reconstruction on a later GUI turn. A build failure never leaves a start-up with no prefetch
  owner.
- The old prefetcher, cache, RSS coordinator and refresh timer are released first; the timer is re-armed from the new
  coordinator, or not armed without an RSS source. A failed attempt restores the old queue and stops the coordinator it
  started.
- A late job of the old coordinator works on its own queue and re-checks identity under `_rss_merge_lock`, so it cannot
  add to or remove from the new one. A stopped pass saves its progress but never runs `cleanup()`.
- Provider changes reach the running Media owners; an owner that refuses makes the close rebuild, and late deliveries of
  the old provider are rejected by the provider generation.

| Concern | Destination owner |
| --- | --- |
| one display runtime | `QuickDisplayRuntime` |
| physical window | one standalone `QQuickWindow` |
| retained scene | `QuickSceneController` + retained Quick items |
| ordinary widget presentation | per-display `OrdinaryWidgetPresentationHost` |
| CUSTOM edit scene | neutral `CustomLayoutSession` + retained Quick overlay/model |
| context menu | retained Quick context-menu model/QML; Python semantic action authority; one row table (`core/settings/context_menu_rows.py`) and one composition for the displays and Settings' preview |
| dimming / pixel shift / cursor halo | `QuickAuxiliaryController` owns low-rate semantic admission/shape; dimming + pixel shift project into the retained scene, while Cursor Halo presentation is a generation-scoped native `QCursor` owned by `QuickCursorController` and never moves a retained QML item |
| custom transition pixels | the native core's inline display item |
| custom visualizer pixels | the native core's inline visualizer item (`rendering/quick/visualizer/native_route.py`) |
| Settings UI | existing QWidget/settings owners |
| Settings theme semantics/backdrop contract | `Docs/Architecture/Settings_Theme_Architecture.md`; `SettingsThemeSpec` + Settings renderers + `core/windows/dwm_blur.py` |

**Settings construction contract:** SettingsManager repairs an unsupported graphics backend and the acceleration flag
before the dialog exists. The dialog constructs its selected/restored page immediately, warms only Display/Transitions
after visibility with bounded, cancellable callbacks, and constructs other tabs only when visited. Pre-UI
Settings/Widget Theme activation, first-visit reload, built-only reset/import and close durability are independent of
hidden pages. No silent hidden-tab normalization or speculative About/Scene3D artwork construction.

**3D Quality contract (operator 4 Dec 2026).** `Docs/Future_Work/Scene3D_Quality_Architecture.md` owns the split between
the inherited 3D Detail tier and granular quality features (`core/settings/scene3d_quality_features.py`): one tier
resolver, one feature registry, mode descriptors declaring the feature IDs they support, Settings generating only those
rows. No feature gets its own persistence or UI lane, enters Visualizer presets or a Studio, or grows `Scene3DDetail`;
a user-facing control reports its effective result without rewriting the stored choice. Open features:
`Docs/Tasks/Performance.md` 8.10.

**Pointer handover:** entering Custom Layout and retiring, hiding or deactivating a window finish its held Visualizer
pointer gestures through the existing input and capture owners. Custom admission refuses when native orbit cleanup has
failed and remains pending; the retained cleanup may be retried.

**Taking an event from the scene:** accepting a press or wheel in a `QuickDisplayWindow` handler does not keep it from
the scene; Qt delivers it there next either way (R-299). Only the scene's stacking order does: the window raises
`DisplayScene.qml`'s `takenInputShield` for that one event (`QuickDisplayWindow._keep_from_scene`), for the waking input
and for every press inside the 700 ms pointer guard. Prove such a rule with real input on a shown scene and a control
under it, never by asking the handler.

**Who holds the pointer's shape:** Qt Quick shows the cursor of the topmost item under the pointer that has one. The
root item holds the Halo (R-295), a control its own shape, and `QuickCursorController`'s empty topmost item the fading
or hidden cursor of a pointer at rest, over a control too; the next motion gives the control its shape back. A
`MouseArea` has an arrow from birth, even disabled, so one laid over other controls to take input sets
`cursorShape: undefined` (R-304, `tests/test_cursor_shapes_over_controls.py`).

**Bubble fullscreen outline:** Bubble's fullscreen presentation must firm its authored hero outlines with the
drawn size, using the existing bounded stroke rule and ceiling. Ordinary and adjusted viewport rules and authored
border controls remain unchanged.

**Native cursor retirement:** `QuickAuxiliaryController.close()` withdraws cursor admission before
`QuickCursorController.close()` runs. Loss of admission and controller retirement must restore
`ArrowCursor` on the still-live Quick window, stop the Halo fade timer, and fence late auxiliary
publications. Repeated close is harmless. No global Windows cursor counter, extra timer, or
retained-QML cursor may take ownership of this cleanup. `QuickDisplayWindow.queue_close()` then
relinquishes the pointer synchronously (window mouse grab off, which also drops Qt's implicit
press `SetCapture` from an exit click; arrow cursor) and, until the HWND is gone, consumes pointer
motion and reverts any non-arrow `CursorChange`, so retained hover cannot re-install a link's
pointing hand that would outlive the saver on screen (`tests/test_qtquick_exit_pointer_release.py`).
A Qt cursor is only a property until Qt hands it to Windows, which it does only while its own
window-under-mouse is that window; Windows never re-queries a still pointer after the window hides
or the process ends. So, on Windows, the same `_relinquish_pointer` also gives Windows itself the
arrow once, on the GUI thread, while the HWND exists
(`pointer_capture.show_native_arrow_for_retiring_window`: one `SetCursor(IDC_ARROW)`, skipped while
the pointer is over another live window of this thread; inert off Windows). That is the only native
cursor call in the product; it is not a counter, timer or poll. Cursor fixes are proven on what
Windows displays (`tools/cursor_exit_native_harness.py`, `tools/cursor_exit_observer.py`), never on
`QWindow.cursor()` alone (R-183, `tests/test_qtquick_exit_native_arrow.py`).

`QQuickWidget`, selectable old-presenter fallback and a second accelerated runtime surface are prohibited.
Ordinary-widget glyph capabilities are resolved by the scene factory and supplied as immutable presentation flags before
host attachment. The presentation-only host must not import the widget registry or its transitive Settings/provider
dependencies; it releases the injected resolver with the display generation.

## Explicit frame-trace admission and evidence

`--frame-trace` is an **explicit** application tracing request, including in Diagnostic. Never infer that a missing
trace means the operator omitted the switch. At startup, `main.py` records a single sanitized receipt with independent
Python and Windows-native command-line admission states. The existing binary sink starts only when the flag appears in
at least one actual process argument surface, and writer-side Windows priority/I/O failures are warnings, not silent
losses. Tracing is never enabled merely because a build is Diagnostic. The original bounded four-segment binary writer
(plus the run's first segment, `Docs/Guides/Logging_Guide.md`), nonblocking producers, demoted writer priority and
separated `--gui-stall-stacks` admission are unchanged. See `Docs/Guides/Qt_QML_Observability.md` for the still-open
Windows runtime cause and acceptance constraints.

## Winlogon URL handoff authority

`engine/link_routes.py` owns what a click on a card's link does, the same for every card: whether the card still belongs
to the display generation on screen (`while_current`), whether the address may open at all (`admitted_link`, Steam's by
`core/steam/links.py`), and that the saver leaves once the link is open (`secure_url_launcher.stays_after_link`). The
display manager keeps one line per card, a card holds only its callback. `tests/test_card_link_routes.py` holds it from
that callback down to Qt, the helper's queue and the exit.

Ordinary screensaver Reddit, FEEDS, Gmail and Steam link actions do **not** launch a browser or spawn a helper from the
saver desktop, regardless of whether the saver holds a SYSTEM or user token or Windows reports `SESSIONNAME=Console`.
`core/windows/secure_url_launcher.py` durably queues the accepted HTTP/S target (or a FEEDS magnet link admitted by
`core/feeds/magnet.py`, which the helper re-validates) in the existing ProgramData handoff and requests the canonical
`SRPSS_RedditHelper` **interactive-only scheduled task** through `core/windows/reddit_helper_runtime.py`. **Successful
queue admission owns handoff success and normal saver exit; helper heartbeat/task-wake confirmation must never gate
teardown.** A missing/unwritable queue fails closed without falling through to Qt or `webbrowser` on Winlogon. The
Dashboard, the Diagnostic build and Settings links keep their separate direct route, except on a secure desktop: there
every build and every link takes this hand-off. `secure_url_launcher.on_secure_desktop()` decides by the thread's
desktop name, since `SESSIONNAME` can read `Console` there, and an unknown desktop counts as secure. Settings opens web
pages only through `open_url` and folders only through `open_folder`, which starts nothing on a secure desktop: it
copies the path and says so, since an Explorer started there opens unseen and outlives the saver (R-02). The two
sign-ins that must return to SRPSS's local callback page (Steam ID, Gmail OAuth) say so there instead of starting,
because the hand-off opens the browser only after this process has gone. Gmail authorization requested from the saver
routes to interactive Settings rather than starting OAuth on the saver desktop.

The existing user-desktop helper consumes only admitted queue work, waits for the session ticket to clear **and**, for
`scr_click_` or Winlogon/Services URL entries with a known sender PID, for that saver process to exit before calling
`os.startfile`. A present Explorer window is not evidence that the saver has exited. This is a finite defer in the
existing helper queue loop, not an additional timer, per-widget launch owner, resident browser agent or a reason to
restore retired task aliases/direct saver-child fallback. The shipped ProgramData helper executable must be
rebuilt/deployed for changes in `helpers/reddit_helper_worker.py` to affect installed screensavers. The historical
launch-authority record is `Docs/Historical_Bugs/R-02_Reddit_Helper_Link_Handoff.md`.

## Guided Setup / Quick Start ownership

- `SettingsDialog` makes one deferred no-source decision after show: without a source it opens Guided Setup, and no
  setting keeps it away. Source readiness and staged wallpaper pool selection have one shared owner each
  (`core.sources.readiness`, `ui.wallpaper_pool_popup`). Provider/persistence semantics belong to `sources.rss.pools`
  and `Docs/Reference/Wallpaper_Pool_Selection.md`. The source-less close guard stays active.
- `ui/onboarding` is a lazy Settings surface, not a runtime. No onboarding import or background hydration starts a
  source, audio consumer, QML scene, polling timer or preview renderer. The Layout tab's Arrange bucket is lazy (built
  when it opens). An open Arrange page measures widget sizes on detached family QML items (never a window or scene, no
  service).
- Account entry and actions are the same on every desktop (operator, 16 Dec). Shared account controllers validate before
  encrypted persistence and completions are page-lifetime fenced. No secret belongs to generic wizard state, preview
  fixtures or logs; browser handoff ownership is unchanged.
- Saving is explicit. Wizard pages write only `ui/onboarding/draft.py:SettingsDraft`, never the store; Finish or
  Keep Changes commits it, Discard restores the previewed theme. Only in-page save actions (Save to Slot, account
  Save & Test, Import Settings) write straight through.
- Arrange stages `CustomLayoutSession` and commits through `rendering.custom_layout_commit`, shared with Runtime Edit.
  Its geometry has no second authority: sizes are each family's QML preferred size, measured through the adapter's own
  `presentation_model` and card style; uncommitted placement is what
  `rendering/quick/widgets/authored_layout_projection.py` projects, for the saver and Arrange alike. CUSTOM is global,
  so Apply after any placement saves the whole canvas; viewing or a slot load commits nothing and Reset keeps a box
  authored. Clock entries use the face the saver presents (`clock_geometry_variant`), and generation start resolves them
  the same way (`resolve_quick_committed_entry`). Layout is Qt logical pixels; resolution text is the monitor's device
  size. Guided Setup with exactly one display selected routes every widget onto it. Measurement runs Qt's polish pass
  (render control, never shown) and Weather's steady state. Width/height handles exist for every axis a widget has, the
  Visualizer included, with Runtime Edit's math and minimums; children are carried, never shown. The single Visualizer
  appears only on the display the saver admits it on. Arrange sizes exactly as Runtime Edit: uniform scale
  (`uniform_scale_geometry`, top-centre pivot, Edit's limits), corner drag (`uniform_corner_drag_scale`, peer snap),
  wheel (`uniform_wheel_scale`), width/height (`edge_resize_rect`) and the Visualizer's two-axis corner are the same
  functions, so one gesture saves one entry in either editor. A never-placed card saves content-sized in both, and moves
  keep content-sized anchored placement; any resize, and a Runtime Edit child edit, establishes explicit geometry.
  Leaving the Layout tab's Arrange with an unapplied draft (closing Settings, another tab, Guided Setup) asks
  Apply/Discard/Stay first, as does leaving Guided Setup's Arrange step with Back or Next. Guided Setup ends with Finish
  or Finish & Run (both save; Finish & Run closes Settings asking to run, and a Settings-only launch continues into RUN
  in the same process). Child geometry and content rotation remain runtime operations. A declared
  `content_extent_minimum_size` is the box the card really reflows into. Layout slots use the existing owner and require
  an applied draft before Save. Static preview assets are authored offline and never generated by Settings.

Product details and maintenance: `Docs/Reference/Guided_Setup.md`.

## Settings state and storage

[Settings architecture](Architecture/Settings_Architecture.md) owns the rules; this is who to call.

| Need | Owner |
| --- | --- |
| read a value | `SettingsManager.get`: the stored, frozen object; `thaw` it to edit |
| write several keys as one change | `SettingsManager.set_many` / `change_set` |
| normalise a Visualizer section | `normalize_visualizer_section_mapping`, through the slice memo (`core/settings/sliced_roots.py`) |
| the settings a mode draws from | `resolve_visualizer_mode_activation` -> `VisualizerSettings` (`core/settings/models/visualizer/`) |
| which mode owns a key | `visualizer_mode_registry.visualizer_setting_slice` |
| apply a preset or Custom snapshot | `select_visualizer_preset`; `restore_visualizer_snapshot` (replace, never merge) |
| write a preset file | `core/settings/visualizer_preset_file.py` |
| the Visualizer the saver shows | the stored `mode`; a page of Settings never moves it, its close does (`VisualizersTab.choose_shown_visualizer`) |
| migrate old Visualizer input | `core/settings/visualizer_migrations.py`, at load only |
| read or write a settings or preset file from a dialog | `core/settings/disk_owner.py` (`run_file_action`) |
| know what a write changed | `SettingsManager.observe_store_changes`; `sliced_roots.keys_of_changed_slices` |

**Storage data root:** settings are per profile; everything else is shared. `json_store.determine_storage_path` owns
each profile's settings folder (`core/product.py` names it: `SRPSS`, `SRPSS_Dashboard`, `SRPSS_SMP`; in it the
`settings_v3` owner files, `backups/`, `banned_images/`). `core/settings/storage_paths` resolves the data root, the one
`SRPSS` folder for all products' profiles: Steam/Gmail credentials, every cache (Feeds, RSS, imgur, Weather, Gmail,
Steam incl. Friend Pulse pins, Settings dialog cache/indicators, Reddit under `cache/reddit`) and `state/`. A profile
that is no product's keeps `SRPSS_profiles/<name>`. One sign-in serves every product and provider fetches are not
doubled. Because several may write the same files at once, data-root writers replace files atomically
(`core/utils/atomic_files.py`; guard `tests/test_shared_data_root_writers.py`). The Dashboard settings path migrates the
entire old `SRPSS_MC` directory when the new directory is absent; a conflict preserves both and selects Dashboard, and
failures are logged and raised. Never choose a data path by the running product.

**A settings publication means a change (AC-07, 7 Nov):** `SettingsManager` publishes (`settings_changed`, the per-key
handlers, the engine's EventSystem bridge) only when the store's state moved: `set`, `set_section` / `set_widgets_map`,
`remove` and the typed Visualizer writes compare `JsonSettingsStore.state_revision` around the mutation, and a write the
store drops as unchanged publishes nothing. A first write of an explicit `None` is a change; a display section stays one
transaction published after coherence; `'*'` resets and imports always publish. Owners never add per-caller equality
guards. Bar: `tests/test_settings_unchanged_writes_do_not_publish.py`.

**Isolated storage roots:** a `SettingsManager(storage_base_dir=...)` returns `StorageRoot(get_settings_dir())` from
`get_storage_root()` (production managers return `None`). Any `core/settings/storage_paths` getter accepts it in place
of a profile name and then resolves only inside that directory, never caching it as the process profile. Settings and
Guided Setup Steam operations (connection status, save, disconnect, library refresh, recent-title/library hydration) and
Guided Setup account hints all take this one reference, so isolated captures and tests cannot read or write the real
profile. Bar: `tests/test_storage_root_isolation.py`.

## Settings theme ownership

```text
the selected Appearance Theme's Settings half: SettingsThemeSpec
-> ui/settings_theme_runtime.py
-> QWidget semantic renderers
-> ui/settings_dialog.py shell/native-mode ownership
-> core/windows/dwm_blur.py AccentPolicy adapter
```

`Docs/Architecture/Settings_Theme_Architecture.md` owns the themes (one Appearance Theme for window and widgets, the
files and their folders, conversion of older themes, colour edits and their precedence, the native backdrop, `dark.qss`
staying deleted). `Docs/Architecture/Card_Surface_Materials.md` owns the cards' surface materials, which are separate
from the Settings window's backdrop and never borrow its HWND or AccentPolicy path.

### Settings collapsible-bucket contract

`Docs/Architecture/Settings_Bucket_Persistence_Contract.md` owns storage. In short: Settings remembers only the current
editing path (the active page and, under it, the open bucket); every other bucket is closed. Opening a bucket
synchronously closes its peers in the same accordion scope before the new body shows, without timer, poll or animation
owner. Canonical defaults are the identity registry, so an unknown bucket key fails loudly.

**Runtime -> Settings round-trip:** Settings reopens on the last top-level tab and its semantic subsection or builder.
Only the semantic selection persists; content is anchored at the top, never a replayed pixel scroll.

**Lazy Settings-section lifetime:** retiring a family body invalidates the queued UI callbacks of the old section
generation and drops references to child QObjects before `deleteLater()`. Follow-up refreshes validate the C++ QObject
and prune stale wrappers. Never keep hidden bodies alive, pump the event loop, add a retry timer or special-case a
family against a deleted-object failure.

## Production runtime chain

The production runtime connects exactly once:

```text
QuickDisplayRuntime
-> one display-owned WidgetRuntimeManager
-> canonical capability / ordinary-instance admission
-> existing neutral runtime/service lease(s)
-> stable presentation model(s)
-> QuickSceneController
-> retained family item(s)
```

`QuickSceneController` is sole runtime Quick-item creator/destructor for that display; the Visualizer's are its
`VisualizerSurface`'s (`Docs/Architecture/Compositor_Architecture.md`, 7.0), which it makes and ends. Shared
`QQmlEngine` is component/cache infrastructure, not runtime-generation owner. Do not run old and Quick production
runtime managers in parallel.

Engine image processing consumes ordered immutable `DisplayProcessingDescriptor` values from `DisplayManager` and
publishes GUI-materialized results back through a screen-identity-keyed manager/display-unit operation. It does not
retain or inspect concrete QWidget/Quick presenter objects, compositor internals or private DPR fields.

### The displays of a run and their parts

`engine/display_manager.py` holds the displays of one runtime generation: which screens take part, their birth, their
end, and the pictures handed to them. Everything else a display does is one module of `engine/`, whose first lines say
what it owns and what it leaves to others. `display_connections.py` ties what a display asks for to the part that does
it, once, before the display shows. A new duty gets a module of its own, or goes to the one that has its subject; never
into the manager.

| Subject | Module of `engine/` |
| --- | --- |
| One change of the wallpaper over all displays; the next transition made ready | `image_batch`, `transition_warmup` |
| How the displays come up, and what they say while there is no picture; a monitor that comes, goes or changes | `startup_reveal`, `picture_notice`, `monitor_watch` |
| Z: every widget and the Visualizer hidden, and back | `hidden_widgets` |
| Paused and switched off: what stops, and what it looks like | `displays_pause`, `paused_overlay` (why: `pause_owner`) |
| What the displays take from the settings; the gentle rebuild | `displays_look`, `displays_renewal` |
| Edit: its session, the frame around a 3D Visualizer, the glyphs under the pointer | `layout_edit`, `visualizer_edit_frame`, `hover_edit_glyphs` |
| Who holds the layout now, Edit or the full display | `edit_state` |
| Layout slots, and their preview | `layout_slots`, `layout_slot_previews` |
| The Visualizer: which display has it, its mode and preset, the next click, its view | `visualizer_admission`, `visualizer_change`, `visualizer_next_steps`, `visualizer_view` |
| The Visualizer over a whole display, and what stands over it | `expanded_view`, `expanded_overlays` |
| The right-click menu, links, music keys, a Clock's face | `context_menus`, `link_routes`, `media_routes`, `clock_mode` |

## Retired presentation owners

The cutover sequence is history; current code is governed by present ownership and explicit cleanup horizons.

| Retired/superseded owner | Current rule |
| --- | --- |
| ordinary QWidget family pixels | retired; do not restore |
| shared old widget pixel helpers | remove when exact caller proof shows residue; never preserve for pixel compatibility |
| old transition/visualizer pixel owners | retired except for explicitly retained neutral logic/data contracts |
| old CUSTOM/edit/auxiliary pixel owners | retired; current Quick/session geometry owners are authoritative |
| old physical presenter/backend/software fallback | retired and absent; not rollback architecture |
| aliases/compatibility adapters | keep only while a named supported import/profile horizon requires them; horizon-gated per `Docs/Architecture/Persisted_Input_Compatibility.md` |

Historical code is not reference-protected merely because the product once needed it during cutover. Do not preserve or
recreate a presenter facade because a stale test or comment once referenced it.

## Tooling authority

Production runtime emits evidence; operator tooling consumes that evidence out of process unless a focused harness must
explicitly construct a current owner. Production Python must not import `tools`/`scripts` analysis modules, and operator
tooling must not restore deleted QWidget/GL/compositor/replay owners simply to preserve an old benchmark or parser.
`tests/run_chunked.py` is the single test-profile authority; no secondary test-runner facade is retained.

Built-in PERF/usage/QML instrumentation is the primary runtime performance evidence. Retain an external parser/harness
only when it answers a bounded question that current instrumentation/tests cannot answer more directly. Resource
counters never authorize weakening Visualizer cadence, newest-state freshness, R-69 authored response, Media event
ownership or R-63 black-flash protection.

Current tool disposition and deletion routing live in `Docs/Reference/Harness_Index.md`; production/tool boundary
history is R-72.

## Capability / ordinary enabled

Canonical family authority: `core/settings/widget_family_catalog.py` +
`core/settings/capability_activation.py`.

```text
family activated/deactivated != ordinary widget ON/OFF
```

Whether a widget is on (its own switch, and its family's where it has one: "Enable Steam Widget") is asked of
`is_widget_switched_on` and written by `set_widget_switched_on` in that module; no reader keeps the rule itself. Whether
a widget that is on also has something to show is `is_widget_shown` beside them (a feed's address or publishers).

CUSTOM X and layout-slot replay operate only on ordinary ON/OFF. They never activate a fully deactivated capability
or replace provider/account/source settings.
A deactivated family remains deactivated even if a saved layout contained it.

## Network transports

Every network request on the ThreadManager IO lane resolves its connection host through `core/network` before
connecting: `bounded_request` (requests), `bounded_urlopen` (urllib), or `SocketInterrupt.create_connection` for a raw
socket client (Gmail IMAP; it resolves through `resolve_bounded`). `socket.getaddrinfo` ignores socket timeouts and
cannot be interrupted, so the lookup runs on a short-lived daemon thread with a 4 s deadline, at most eight in progress,
cancelled by the family's own retirement fence (FEEDS job event, Reddit `shutdown_event`, Weather service/request fence,
Gmail `should_cancel`, geocode pending query, wallpaper RSS shutdown check) and by the one-way process exit fence
`close_network_admission()`, which the engine closes immediately before its thread-manager shutdown and `main` closes at
process end. Steam requests are shared through request coordinators, so no single widget retirement cancels them; their
deadline and the exit fence bound them. Redirects are followed one bounded hop at a time with the library's own
semantics, a proxy's host is resolved when one applies, and a failed lookup surfaces as the library's own connection
error. Without this, one stalled lookup pinned a worker of the four-worker lane, held the engine's 5 s exit wait and
then kept the process alive (ThreadPoolExecutor workers are joined by the interpreter; the OS does not kill them).
Direct-socket TLS (`bounded_urlopen`, the artwork transport's `http.client`, Gmail `imaplib`) uses the single verified
process context `core.network.tls.verified_client_context()`. Without it, `imaplib` is unverified, and urllib builds a
trust-store context per connection, which on Windows holds the GIL while it enumerates the certificate stores (R-98).
`requests` keeps its library-owned context. Never add a raw `requests.get`/`Session.get`, `urlopen` or socket-client
connect on the IO lane, never open direct-socket TLS without that shared context, and never answer a stall by weakening
the exit barrier, extending timeouts, env flags or daemon pool threads. Headless bars:
`tests/test_network_bounded_http.py`, `tests/test_network_dns_stall_families.py`, `tests/test_feed_dns_stall.py`,
`tests/test_network_tls_context.py`.

**Raw-socket sessions are interruptible (Gmail IMAP, 7 Nov 2026).** A blocking socket call (connect, TLS handshake, an
`imaplib` read) cannot observe a cancellation predicate, so a slow server held the retiring generation's IO work and
with it the display destruction barrier: the Settings barrier waited 6183 ms for an in-flight `LOGIN`. The worker thread
owns every socket of a raw-socket session: `core.network.interruptible_socket.SocketInterrupt` connects non-blocking
(bounded lookup) and runs TLS through an `SSLObject` over memory BIOs (`open_tls`; `InterruptibleIMAP4_SSL` is an
`imaplib.IMAP4` over it), so connect, handshake and each read and write wait in `select` on the socket and the session's
wake socket together, each step bounded by its own timeout (`IMAP_TIMEOUT`). Certificate and hostname checks are exactly
the verified context's. The owner interrupts at retirement: the Gmail runtime owner registers one interrupt per fetch
and per message action and `stop()` (hence `retire()`) interrupts them after advancing its request identities; the exit
fence `close_network_admission()` interrupts every session still in flight. **Interrupting only signals** (a flag and
one byte on the wake socket): the waiting worker raises `SocketInterrupted`, closes its own socket and the fetch settles
as `GmailFetchCancelled` (never a published error). Never close or detach a descriptor from the interrupting thread: the
freed handle number is reused at once while OpenSSL (or a C connect) still uses the old number, so the retiring reader
could consume another connection's bytes. Thread ownership is unchanged (the fetch still runs on the generation's IO
lane; AC-01/AC-13 manager scoping and the backend's requeue are untouched). Never answer a slow server with a longer
barrier timeout. Bar: `tests/test_gmail_imap_interruptible.py` (loopback server that never answers `LOGIN` or the TLS
handshake; the interrupting thread never closes the socket; a certificate for another host still fails).

## Import dormancy

Common capability metadata and common Quick scene/host imports must not resolve inactive family business/runtime/
backend trees. Static presentation-only registry metadata may load; family implementation resolves at caller/
activation. Common Quick import must not bootstrap provider/controller/backend/runtime singleton.

## Ordinary widgets

```text
provider/backend/runtime owner
-> coherent accepted current state
-> stable presentation model/list model
-> retained family component
-> OrdinaryWidgetPresentationHost
-> OverlayWidget shell
```

Host owns item creation/retirement, display rect, family-authored root fade, independent generation startup gate and
card style; not provider, persistence, SettingsManager, network or cadence. Family-local `fadeOpacity` is multiplied by
`startupRevealOpacity`, so a lifecycle publication cannot bypass startup staging.

| Family | Neutral/runtime owner | Presentation |
| --- | --- | --- |
| Clock | shared `GlobalClockTicker`; no invented service | stable per-instance Clock model/QML |
| Weather | manager-owned `WeatherRuntimeService` | stable Weather model/QML |
| Media | the app's one shared Media + display lease, and the Visualizer's own (`MediaPlaybackLease`: whether music plays, told before every card, with or without one; `tests/test_visualizer_hears_media.py`); the cover is read, fetched and decoded only while a lease that shows it (`shows_artwork`) runs, and at once when the first one comes; separate shared volume/mute | one Media model/QML + process-engine artwork provider |
| Reddit/Reddit2 | independent configured `RedditRuntimeService` per member | separate stable models, one family QML |
| Gmail | runtime-generation shared Gmail + `GmailBackend.instance()` + display lease; with no saved sign-in method Gmail signs in by IMAP with an app password (`core/gmail/gmail_bootstrap.py` `DEFAULT_BACKEND_MODE`, the one owner of the default; operator, 20 Dec: OAuth does not work) | retained model/QML |
| Achievement Pulse | neutral Steam runtime/preparation/cache/selection owners | retained model/QML |
| Abandonment Issues | neutral Steam runtime/data/cache/rotation owners | retained model/QML |
| Friend Pulse | runtime-generation shared FriendList/PlayerSummaries/cache/avatar owner + display leases | retained Grid/Rows model/QML |
| System Stats | runtime-generation shared low-priority CPU/Memory/Uptime/Network/GPU sampler + display leases; the GPU's reading and its number: `core/gpu_load/` | retained model/QML |

Presentation destruction does not automatically mean backend destruction; shared owners use real consumer cardinality.
`widgets/runtime_lease.py` keeps the rule for every runtime-generation shared owner: a display's lease finds or makes
the owner of its generation, all leases of an owner use one ThreadManager, and the last lease to leave retires it. A
lease that asked while the owner could not start waits, and joins when the owner starts for any other; nothing polls. A
service writes only its owner and its commands. Feeds and Games You Follow use only its registry of owners: their leases
find the owner at the start, not when a card attaches. Bar: `tests/test_runtime_lease_contract.py`. Media's owner is the
app's and belongs to no display generation (`per_generation = False`): while anyone leases it, the Visualizer alone for
one, every display may be replaced and it goes on with its player, its observation and a question under way. So none of
its work, its controller's or its lanes' carries a generation; its own counters refuse what is late, and the barrier
that waits for a generation's work at a replacement does not wait for Media's: an owner that ends drains its lane
itself, two seconds at most. A lease that joins never changes the player that runs: a card's own new choice does
(`set_provider_runtime`), and a failover stands until then and is never stored. The last lease still retires it, so that
nothing of it is left while nobody listens. `rendering/quick/widgets/card_scaffold.py` keeps the rule for every card on
its display: the model goes with its item, a card that can suspend its work is told of cover and pause, and a CUSTOM
payload gives back to Settings what it does not name. Bar: `tests/test_card_scaffold.py`.

**Reddit candidate reservoir:** each Reddit member keeps one persisted reservoir per subreddit identity
(`<data root>/cache/reddit/<member>__<subreddit>_posts.json`, schema 2, recording its case-folded subreddit).
`core/reddit_preparation.prepare_reddit_feed` merges every non-empty provider result (Arctic Shift, RSS, PullPush,
public JSON or HTML) with the persisted reservoir and the accepted in-memory window *before* selecting the newest
25-post display window, so successive small batches accumulate. Posts never expire by age; the only bound is
`REDDIT_RESERVOIR_CAPACITY`, which evicts oldest posts solely when newer valid posts arrive. Empty, filtered-empty,
403/429 and unavailable results write nothing and leave the reservoir, its freshness timestamp and the accepted window
intact. A payload whose recorded identity differs (including the retired unidentified list format) is never attributed
to another subreddit. Bars: `tests/test_reddit_preparation.py`, `tests/test_reddit_runtime.py`.

**Scene-local accessory lane:** an ordinary retained widget may reserve presentation width beside its card through
`OverlayWidget.rightAccessoryExtent/rightAccessoryContent` without creating a second retained root or geometry/lifecycle
owner. The card occupies `authoredRoot.width - rightAccessoryExtent`; the accessory remains in the same root, display
route and startup/family fades. Corner/wheel CUSTOM resize scales the whole root uniformly. A family-owned shared
`content_extent` may reflow the card logical box without promoting the accessory into an independent widget; Media
horizontal extent therefore leaves app-volume width unchanged, while vertical extent changes the common presentation
height and the anchored volume-track length. The ordinary display-level card shadow binds the card-only visual width,
not the accessory lane. Accessory content may own its own hit target and visual shadow, but not a second
provider/model/poller/service or independent monitor. If a future accessory needs independently movable CUSTOM geometry,
that requires an explicit new child-geometry contract rather than silently promoting this lane.

### Ordinary CUSTOM geometry / normalization

`ordinary_uniform` is the default new-family contract: one authored outer rectangle, one session-owned uniform
transform, shared 40% whole-card normalization floor and no family-local geometry persistence. Families with a proven
presentation benefit may opt into the shared `content_extent_axes` descriptor/session/owner path. Side handles then
mutate one logical content axis at constant uniform scale; an optional selected-parent diagonal corner may mutate both
admitted content axes through the same owner; **square** corners/wheel remain whole-card uniform. Family models/QML may
reflow presentation inside that box and may declare bounded logical direct-axis floors through shared policy, but may
not create another placement solver, timer/debounce, Settings-backed geometry value or payload owner.

Restore Size is shared edit infrastructure, not `restore_baseline()`: authored preferred geometry is retained separately
from effective/committed CUSTOM geometry before CUSTOM payload hydration. Restore clears content extent, keeps current
X/Y/display, stays in CUSTOM and bypasses stacking/ordinary auto-fit/shrink. Only an authored rectangle that physically
cannot fit the owning display may receive uniform emergency reduction. CUSTOM side reflow must never overwrite the
authored restore target.

**Edit-only controls and bounded three-action undo:** the existing shared `CustomLayoutSession` remains the sole working
parent/child geometry and payload owner. The retained edit overlay owns only selected-frame transient, default-locked
child-handle visibility. Plain `L` during Edit and the existing 22 px lock glyph invoke the same toggle. Locking cancels
any held child gesture before hiding handles; neither control changes the parent edit controls, child paint, ordinary
widget enabled state, Settings, or the saved layout. The child-role observer remains alive while the chrome is locked.

`Ctrl+Z` while Edit is active consumes one of **up to three completed Edit actions**, newest first, across all widgets
in the shared Edit session. A drag counts once at release, not per pointer sample; an admitted wheel step, child flip,
reset, or other discrete editor change counts once. Only state-changing completed actions enter the bounded history; the
fourth-previous action is evicted. Each snapshot records values of the existing item, not a competing state model. Undo
republishes through the shared session, never writes Settings, has no redo stack, and is disabled outside Edit and
during an active pointer gesture. The entire history is cleared at Edit teardown. Plain `Z` does
nothing in Edit. The lock toggle changes transient QML chrome only, so it is not an undoable
geometry action. No extra polling, timer, per-frame work, persisted schema, or input owner is introduced.

**Settings undo (separate from Edit undo).** Each Settings dialog owns one `SettingsUndo` (`ui/settings_undo.py`):
`Ctrl+Z` undoes the most recent of up to 30 user edits across all its pages, `Ctrl+Y` / `Ctrl+Shift+Z` redoes. Edits are
**user gestures only**: a slider drag, click or key step (every `NoWheelSlider`), a step on a
Range/Triangle/Direction/scene mapper (`_VisualControl`), a node/notch/lane drag in the Spectrum and Dev Curve shape
editors, a picked swatch colour, a Neon terrain stroke, a framed-camera gesture (offset and aim together). Values set by
loading, presets or an undo itself are never recorded (`gesture_event` opens a gesture only on mouse/key input; a
gesture an undo lands inside records nothing). Undo applies the old value the way a user edit does, so the page saves it
and follows its normal rules (Custom switching and so on). Memory only, for that dialog: nothing persists. Text fields
keep their native `Ctrl+Z` while focused; controls outside a Settings dialog record nothing. The terrain editor's own
Undo/Redo buttons keep its local stroke stack.

**Grouped repeated-child paint and Edit parity:** A representative Edit target for repeated content must match the
painted geometry that its semantic role promises. Friend Pulse's representative row/avatar/name targets follow the first
actual painted instance. System Stats has a deliberately different user-visible unit: one entire metric stack (all
enabled cards and their gaps), plus its header and top separator. Its single group target must enclose the union of
every enabled painted panel, not only the first card; each real card consumes the same `metric_panels` normalized
geometry. Metric label/detail/value/accent/track positions and header-driven left/right orientation remain authored
within each painted panel and have no overlapping Edit handles. Disabled metrics do not create an Edit role or a phantom
stack. This grouping avoids per-row/per-metric Edit or persistence owners. Other families may retain first-instance
representatives where that is the actual semantic user interaction. Stable roles do not disappear solely because content
is temporarily hidden; readiness gates selected chrome. Qt scene gates must independently map the real painted target
and selected Edit proxy after resize, flip, geometry edits and Edit teardown. Avoid normal-runtime scene scans, polling
and new publication paths.

**Live normalization without semantic-role churn:** A `customEditableChildRoles` array describes semantic identity and
retained paint targets only. It must not read content-driven authored/preferred width or height, provider availability
or any moving child property: a new role array retires QML Repeater delegates and can sever an in-progress pointer
gesture. For a dimension that genuinely varies, put the retained family object in `normalizationTarget` and read its
bindable `childNormalizationWidth`/`childNormalizationHeight` on the selected Edit delegate. If a role deliberately uses
a different axis baseline (Media's external volume), name the existing family-owned property via
`normalizationWidthProperty`; never add a second offset or outer-layout authority. Clock's face-specific roles use its
existing `preferredContentWidth`/`preferredContentHeight` through explicit read-property names, without subscribing the
role list to changing text dimensions. Dense authored-baseline families (Friend Pulse, Achievement Pulse and Abandonment
Issues) similarly use their existing `baseAuthoredWidth`/`baseAuthoredHeight` through named properties; Weather and
System Stats expose their existing `childNormalizationWidth`/`childNormalizationHeight`. All of these values are read
only on retained selected Edit delegates, never by the descriptor array. A Weather location/icon hide or a Steam
roster/content change can temporarily disable a painted target but must not remove the semantic role itself. Existing
explicit numeric normalization still works for static/test descriptors. Read fallback preferred extent only when there
is no live family baseline. No normal-render listener, timer, model JSON stringify, scene scan, additional Settings
write or sub-widget persistence is admitted. Retained Qt tests must check numeric normalization, *same delegate
identity*, exact painted-target bounds and zero non-bindable/binding-loop warnings while live baselines change
repeatedly.

**Selected Edit painted-target geometry and semantic role identity:** A declared child role is a stable semantic
identity even if its actual target has not yet loaded, becomes hidden, or switches among explicitly paired paint
targets. Declare static roles unconditionally; resolve dynamic Repeater rows and alternate paint items only inside the
retained selected Edit delegate. Readiness determines visible/editable chrome, not whether a role exists. Selected Edit
bounds are derived from actual four-corner QQuickItem mapping through inherited item and QML transforms, ancestor
clipping and visibility. QQuickItem.transform is a non-bindable list: never enumerate it in an active mapping binding.
Instead, any family using QML Scale/Translate/Rotation on an Edit target or its ancestors declares a cheap bindable
`customEditMappingDependency` on the transformed QQuickItem, derived from the **applied transform object properties**
(such as a named `Translate.x/y` or `Scale.xScale/yScale`), not merely their input/model values. Source inputs can
notify before the QML transform has updated, otherwise leaving Edit paint projection one change behind. The shared
selected-Edit mapper observes that marker on the retained ancestor chain and continues to project the actual paint with
`mapToItem()`. Clock's digital text and footer roles and its analogue face/footer roles use that same contract on their
own applied transforms. The analogue face role keeps its centred transparent carrier, including its applied Scale
origin, while actual face paint and mode-specific roles remain family-owned. Clock digital text remains unwrapped and
uses a derived, uniform paint-only fit of its natural content stack when the existing owner supplies a compact X/Y outer
rect; the intrinsic authored layout keeps scale 1 at or above natural size, so a narrow text item must never mask
overwide ink or desynchronize its selected Edit proxy. This fit changes neither the persisted font-size/variant payload
nor the analogue centre-owned face. The selected-Edit loader is the only observer of these signatures; the Clock ticker
does not acquire an Edit subscriber. Inherited ordinary x/y/size/scale/rotation/visibility/clip remain observed
directly; do not substitute a status label for a missing saved-role target. Intentionally transparent geometry carriers
that represent separately painted content remain legal and must not be rejected solely by opacity. Family QML owns
normal paint/reflow and independent child X/Y rails; the existing session owns edits, Undo, slots and Save. No second
layout owner, generic scene scans, per-frame observer, polling, or per-pointer Settings writes.

**Ordinary child containment and two-axis reflow:** Parent CUSTOM size/extent is
controlled by the outer resize controls only; moving/resizing a child never
grows the parent. The shared Edit admission clamps its actual occupied painted
bounds to the legal card or separately declared accessory surface regardless of
sibling-collision setting. Saved child X/Y are independent deltas from live
family rails: customizing one axis cannot suppress the other's parent reflow.
Flipped layouts retain the same compact-height, Save/reopen and Edit geometry
contracts and may not alter text/image pixels or hide essential active-track
controls. Authored size is a Restore target, not child-growth permission.

**Dense Steam parent-growth negative control:** Achievement Pulse and Abandonment Issues intentionally expose
`customEditableChildRequirementTarget: null`; their retired `customChildRequirement` QML object must not be restored to
satisfy older tests. A user-authored parent `content_extent` may reposition an *unedited* child on its live right rail,
but that movement does not create another outer-size request or alter `baseAuthoredWidth/Height`. Native regression
tests must measure the current model's committed outer extent, actual painted child coordinates, and their stability
across repeated event-loop settlement; inspecting a nonexistent child-requirement property is not a valid oracle.
Test-owned QQuickItems attached to retained presentation hosts must be detached before host retirement or allowed to die
with the host, never dereferenced after the parent is destroyed.

**Retained refresh and inner-shadow parity:** A widget with an explicit refresh control (Games You Follow,
Reddit/Reddit2, Gmail, or any FEEDS card) uses the existing bounded glyph target as its whole pointer/tap hitbox,
semantic colour for its resting family identity, and a restrained bright-white active-hover cue plus pointing-hand
cursor only while refresh is admitted and CUSTOM input is not capturing gestures. A family may use its existing outline
or a small neutral-white surface wash; the affordance must not paint through adjacent text. This paint treatment may not
alter the control's authored width/height, font size, header position, Edit target or network refresh ownership. Widgets
with only a double-click-to-refresh gesture do not gain a new glyph. Ordinary card/header shadow ownership remains
global. Small inner image/row/avatar contact shadows follow signed card-shadow offsets and enablement without new
blurred image layers, shader passes, schedulers, or independent shadow settings; `ShadowedText` remains the signed
text-shadow owner. A contact shadow is a subdued offset silhouette, not a second blurred card shadow.

**Clickable-affordance parity:** Single-click surfaces advertise the same interaction fact without replacing resting
family semantics. Resting borders/separators keep their semantic theme colour at its authored opacity; an active
clickable border, separator or emphasized text becomes **bright white** on hover so one widget family does not use
accent-colour hover while another uses white. Text-dense Reddit, Gmail and FEEDS List rows use a restrained inset
neutral foreground surface wash plus pointing-hand cursor and deliberately have **no row hover stroke**, because a
compact row border can cross timestamp/title rails and read as content decoration; Reddit/Gmail separators and primary
text brighten white instead. Grid/story/card surfaces may use their boundary outline, with FEEDS retaining full semantic
colour at rest and white on hover. Friend Pulse exposes the same white hover cue on the exact clickable avatar/name or
game text instead of pretending the whole row is one action. Achievement Pulse and Abandonment Issues artwork use the
same full white hover outline while their resting artwork borders remain semantic. Control-strip gestures, especially
Media seek, previous/play-pause/next, mute and volume, advertise clickability with pointer/opacity/scale/surface
feedback only: do **not** add hover borders around seek or transport controls. All hover affordance is paint/input-event
driven only and may not schedule source/cache/network work, publish geometry, create a timer/poll/thread, or acquire
another interaction owner.

**Rounded artwork frames:** Qt Quick `clip` is rectangular and ignores `radius`, so a rounded artwork/avatar frame never
relies on it. The image is inset by the frame's outline stroke on a concentric `MultiEffect` mask (frame radius minus
the inset) and the outline paints on top, so neither the image nor a thicker hover stroke can escape the frame or cover
its outline (Achievement Pulse, Abandonment Issues, Media, Friend Pulse avatars, Games You Follow story/inline art,
FEEDS art). `tests/test_qtquick_artwork_frame_containment.py` renders each and measures image pixels against the ideal
rounded frame.

**Widget line weight (not Visualizer):** every inner border, rule and separator goes through `OverlayWidget`'s
scale-aware stroke helpers. An authored line under 2 px gains +0.5 px (0.5 px and finer) rising linearly to +1.5 px just
under 2 px; 2 px and heavier keep their weight. Enlarging the card adds up to +2.5 px more (headers 1.25x that);
shrinking never goes below the boosted baseline or 1 px. A child CUSTOM enlarges by geometry uses
`scaleAwareChildStrokeWidth` with min(width scale, height scale). **Card Border Width is different:**
`widgets.global.card_border_width_px` is one finished logical-pixel authority for every ordinary card and every framed
Visualizer. Whole-card CUSTOM transforms inverse-compensate only that outer stroke, so a 4 px card border remains
visibly 4 px rather than becoming family/scale dependent. Visualizer card radius is likewise visible chrome: framed
modes keep the authored 8 px radius independent of visual-world scale and the canonical resolver derives the matching
inner stencil radius. User-set Clock separator thickness and icon glyph strokes remain authored content and scale with
their presentation.

**Family-local live rails:** Friend Pulse's unedited separator follows its existing live `authoredWidth`/content extent,
while an explicitly edited `width_scale` multiplies that live span. The separator's own geometry cannot demand parent
growth. Flipped Reddit reads `post title | age value (e.g. 01HR) | AGO`, with a compact title/time gap and no mirrored
text or independently persisted post-row geometry. These are projections of existing family and normalized child values,
not new ownership systems.

### Last-good cache / freshness

For durable provider caches, freshness controls refresh admission and cached/stale labeling only. A coherent successful
cache record remains usable indefinitely and is the preferred fallback after network/private/rate-limit/provider
failure. Failed, malformed or stale-generation responses never overwrite/freshen last-good evidence. Deletion requires
explicit user/account/cache reset, schema rejection/corruption, or a proven identity change. Do not substitute
semantically different data simply because the intended source is stale; Games You Follow must not replace stale follows
with owned/recent/wishlist games. Never improve apparent freshness by blanking stale-but-valid data.

### User-requested cache maintenance

Widgets → General → Cache Maintenance deletes disk content from explicit, inspectable family targets, not currently
retained presentation/model snapshots. The normal profile Steam target is the entire account-scoped `steam/cache/`
subtree (including Games You Follow article/name metadata, general assets and `assets/news_inline`), **excluding
user-authored Friend Pulse pin state** (`friend_pulse_pins.json` and its pending atomic write) even though that state
lives inside the cache subtree. Steam credentials and credential metadata reside outside the cache target. RSS image
files, data-root Reddit post reservoirs (`<data root>/cache/reddit`), FEEDS last-good snapshots, Weather
provider/last-visible responses and Gmail message cache each have separate, narrow targets; settings, credentials,
Reddit startup-gate markers and user-authored configuration are not part of those targets. The Settings control shows
the resolved disk targets and reports *no matching files at those locations* instead of claiming visible/runtime caches
are empty. A running owner can retain its data and write new cache files after a disk clear; stop the screensaver before
requesting a durable disk reset, then restart the widgets. Do not add a second cache owner, synchronous widget-wide
invalidation or provider rescan merely to make content disappear immediately on a still-live display.

### Startup composition

Accepted in the current runtime. Later Settings and replacement generations skip the desktop recapture and keep the
startup gate. Preserve R-63's non-exact-cover, 1 px overscan geometry throughout startup.

Cold application startup (runtime generation 0) has one ordered retained presentation contract:

```text
hidden selected QScreen
-> one pre-show desktop snapshot captured into PresentationImage staging state
-> same retained Quick window shows that snapshot
-> fixed retained 1300 ms Crossfade into first processed wallpaper
-> transition finalization publishes first-wallpaper authority/readiness
-> one 2500 ms QuickStartupRevealCoordinator scalar, 300 ms later, opens
   ordinary startupRevealOpacity + Visualizer startupRevealOpacity together
```

The desktop snapshot is never queue/history/current-image semantic truth and is released by first-image finalization.
Desktop staging is application-session-only: later Settings/runtime replacement generations must skip desktop
recapture/crossfade, while the independent startup gate may still protect replacement presentation from early family
content. The startup gate is independent of family/Visualizer authored fades. Ordinary-host startup-gate state is
retained and applied before every newly created root joins the scene; any explicit initial family fade value is also
projected before parenting, so a late/Steam-style root cannot flash at either QML default. Immediately before the
synchronized reveal begins the coordinator re-projects the closed gate and refreshes its target count, covering roots
completed during the desktop crossfade. Visualizer startup-gate state is likewise retained by its scene owner. Desktop
capture is opt-in at the manager boundary and enabled only by the cold engine generation. Startup adds no recurring
timer/pacer, transparent-window opacity ramp, cover surface, second scene, or repaint loop. A desktop-capture failure is
loud and uses the explicit no-seed first-image path; it never creates a hidden fallback presenter.

**Multi-display reveal ownership.** A display is reveal-ready once its own first authored wallpaper has finished
presenting (`_on_image_displayed`), its Quick readiness is presentable and has presented a frame, and its background has
drawn a photo (`QuickSceneReadiness.background_drawn`: the native layer's content counted a draw, which the core does
only with every texture in, or the degraded display's image node holds one), on both backends
(`engine/startup_reveal.py`, `StartupReveal.readiness_changed`, N5.2h). A presented frame alone may be black or the
desktop and never reveals. The shared reveal waits for every selected display whose readiness has not failed. If at
least one display is ready and another is not, one generation-fenced 6 s one-shot bounds the wait, loudly
(`[STARTUP_REVEAL][FALLBACK]`). The shared 2500 ms fade drives only the displays that were ready when it started, which
is all of them on an ordinary startup. A display outside that cohort, stalled or failed, keeps its widget and Visualizer
gates at 0. When it becomes ready on its own it gets its own one-shot 2500 ms reveal from the same coordinator type,
scoped to its gate. That reveal does not restart the shared fade or publish a second `startup_reveal_completed`, which
belongs to the shared cohort. Late reveals retire with their generation; there is no poll or recurring timer. Bars:
`tests/test_startup_reveal_stalled_display.py`.

**No display shown is a failed start (7 Nov 2026).** `initialize_displays` shows the first selected display inside
`_initialize_display` and staggers the rest onto later UI turns, so initialization succeeds while they are pending, and
a partial show failure stays a success. When the last pending show of a startup generation fails and none was shown,
`DisplayManager` emits `no_display_shown(generation)` once (event-driven, generation-fenced; a show failing inside
`_initialize_display` is already its False result, so the engine ignores the edge while initializing). The engine ends
it as a failed start through its lifecycle owner, `stop(exit_app=True, reason="no_display_shown")`: logged, torn down,
and the application quit the normal way; no new exit path and never a windowless running engine. Bar:
`tests/test_no_display_shown_failed_start.py`.

### Runtime replacement and monitor topology

Settings, CUSTOM Edit and monitor-topology replacements share one construction path:
`engine_handlers._construct_and_start_replacement_runtime`. Its all-thread stack-dump window (`hang_watchdog`, label
`replacement_to_reveal:<event>:generation=<n>`, 20 s) stays armed until the generation's coordinated reveal completes.
It is closed by that reveal, by generation retirement, by construction failure, when the queue has no image, when the
first-image retry is exhausted, or when no selected physical display is present. A stale edge cannot close a newer
window, because disarm checks the label.

**Which monitor a screen is:** a `QScreen` is an output, and Qt reads its serial, model and name only when it creates
it. After a wake Windows may give a returning monitor the other one's output, and Qt then calls it by the other's name
until the process ends (R-300). `core/screen_labels.py` `screen_labels` is the one reader of those labels; every
identity (layout signatures, widget routes, presence keys, the topology signature) is built from it, and nothing reads
them from the `QScreen` (`tests/test_screen_labels.py`).

**Display power** is owned by one process-scoped `core.display_power.DisplayPowerAuthority` on the application kernel
(the only display-power listener; Windows `GUID_CONSOLE_DISPLAY_STATE` message-only window, Linux Mutter or explicit
inert). Its coalesced, generation-numbered edges reach rotation, `DisplaysPause.apply_pause_state` (each runtime's
transition snap
+ `QuickFramePacer.power_suspended`, the Visualizer owner's session end and renewal, `visualizer_park.py`) and
  `GlobalClockTicker`; it
never hides, rebinds or rebuilds anything. A generation built while off starts paused, its Visualizer without a session
or a helper until the displays return; under a pause a Visualizer with nothing on screen shows one frame before it parks
(`Docs/Architecture/Compositor_Architecture.md` → Display power). Bars: `tests/test_display_power.py`.

**A Visualizer that stands still by itself** ("When Nothing Plays: Pause") is one more park reason on that same path,
`nothing_plays`, set and cleared by the owner from Media's playback alone. It stops nothing else: the pause owner never
hears of it. The private dim stays on the held picture until the reveal.

**Resuming the same view.** In the card and fullscreen, Vulkan blends from the last fully drawn texture to the fresh
session on private playback return or when manual or automatic pause clears the last park reason. The existing bounded
renderer preparation wait precedes the reveal. The native composite copies the texture once on the GPU before
overwriting it, samples it only during the blend and releases it at completion, cancellation or resize. No audio,
logical history or second renderer crosses the boundary. Other renewals keep the fade through hidden. Publication gaps
cannot skip the blend. Settings exit replaces the owner behind closed gates (see above). The host draws the private dim
through `set_visualizer_quiet` ([decision 22](Future_Work/Pause_Controls_and_Hidden_Work.md)). Bars:
`tests/test_visualizer_nothing_plays.py` and `tests/test_visualizer_pause_session_renewal.py`.

**Products** (the Screensaver, the Dashboard, and the music player in development) are described once, in
`core/product.py`: a product's
name, settings folder, earlier names, the ways it is started, and one answer for each thing it does (keeps Interaction
Mode on, stays after a link, needs the link helper, has tool windows, pauses for the Screensaver). Code asks
`current_product()` for the thing it means, never for a name: a test refuses a comparison, or a table, with a product's
name anywhere else in the app (a tool that runs or copies a product still has a list of its own). A new product is one
entry, its main file, and its entry in the generated profile defaults, which the Foundry keeps for every product; a new
question is a new field, answered by all. Nothing passes for the Screensaver unsaid: a `main_*.py` no product lists is
refused, and a settings profile whose name is no product's (a test's, the theme preview's) is one of its own under
`SRPSS_profiles` with the Screensaver's defaults, which the log says. `SettingsManager()` opens the running product's
profile (`running_profile`). The module imports nothing of ours, since the link helper's own program takes it along. The
diagnostic build is a flavour (`core/build_profile.py`), no product. Bar: `tests/test_product.py`; a test chooses the
product with `tests/_products.py`.

**Which of our apps run** is owned by one process-scoped `core.running_apps.RunningApps` on the application kernel (its
start → its end, before the workers are waited for). Each app listens under a name of its own and holds one open local
connection to each of the others; an open connection means "is running", and the system closes it when a process ends or
is killed. No timer, no polling, no commands, the same user only. Apps with another data folder are strangers, so a test
or a tool on a copied profile never meets the ones on the screen. **A product that gives way to the Screensaver
(`pauses_for_the_screensaver` in `core/product.py`: the Dashboard, and the player) is paused exactly while one runs**
(`PAUSE_SAVER`; one Visualizer and one listener at a time, operator 23 Dec): only the saver's end clears it, it is heard
in every engine state, a rebuild included, and it holds pictures, never music. Settings alone (`/c`) and Windows' small
preview (`/p`) do not count: they start no engine; nor does a saver that failed to start (`main.run_screensaver`). A
hung app holds nobody up: on Windows a name that would make the caller wait is passed over. If the link cannot be made,
each app does what it did without it. Bars: `tests/test_running_apps.py`.

**Application services** (state of the app that must outlive display generations; for the music player the client: the
link to the music's process and what it last heard. Queue, playback and library are that process's own, [one per user
session](Future_Work/ShittyMusicPlayer/Reentry.md#2a-one-player-per-user-session), never an application service) are
owned by the application kernel's one `core.application_services.ApplicationServices` registry: created at its start,
untouched by every non-terminal stop, retired once by terminal shutdown after the display teardown and before the
ThreadManager (the network fence first on the terminal stop path). Display and Settings dialog generations are admitted
before they are built and **lease** services; the generation's teardown edge (`teardown_display_runtime`; the dialog's
`cancel_scheduled_single_shots` edge) revokes its leases, never the service, and a retired generation can never lease
again. Instances are created by the first lease while their capability is active (descriptors in
`APPLICATION_SERVICE_CATALOG`, filtered by a launch-time product gate; Standard SRPSS declares none). A
Settings-teardown failure retires live services, then exits (Spec.md → Lifecycle). Never a module-global service, a
service owned by a `DisplayManager` or widget runtime, or a service tagging its delayed work with a generation. The app
itself is one generation more (`APPLICATION_GENERATION`), for what belongs to no display. `retire(failed=)` says whether
somebody closed the app or it breaks off. Bars: `tests/test_application_services.py`.

**The link to the music's process** (`core/music_link/`; behind `--smp`, in no build yet): one client for each app, a
service of its kernel. `words.py` holds every message as data; its basic set may grow and nothing of it changes or goes.
Only `smp/host/playback.py::_press` presses Play for the listener, and a silent process never loads the module that can
open a device. Bars: `tests/test_music_client.py`, `tests/test_music_process.py`, `tests/test_smp_no_sound_here.py`.

A replacement generation has exactly one first-image admission owner. A monitor-topology rebuild replays the current
image through the ordinary image-change owner, and `start(show_first_image=False)` schedules no parallel startup retry.
Only a rejected replay hands the first image to the bounded startup retry, and it says so loudly
(`[DISPLAY][FALLBACK]`). A work-area-only change (taskbar or app-bar) is not a topology change: the monitor signature
excludes `availableGeometry`, and each window re-applies its bound screen geometry on that edge. **A monitor SRPSS is
not shown on changes nothing** (decision 19, 16 Dec): the running displays stay when none of them lost its screen, each
still has its identity, size and scale, and the displays the selection now asks for are exactly those
(`engine/monitor_watch.py`). Such a change moves their place in the list, their position or which one is primary; the
window follows its own screen's position, and the generation keeps the numbers it started with
(`MonitorWatch.built_on`); from then on its Visualizer route resolves against that list (`kept_identities`). An open
Settings session puts a rebuild off until its close; until then a Visualizer that stands still draws the frame it shows
once more at its display's new size, its fades as they stand (`QuickDisplayVisualizerOwner._follow_place`). Anything
else rebuilds the whole generation: a display to add (screen indices shift and routing, Visualizer ownership and CUSTOM
layout are generation-wide, R-96), a monitor without a serial that moved (its saved layout is keyed by position), and a
shown window Qt put on another screen, its own still there or not: a live generation is never rebound (R-79). Windows
does that when a returning primary monitor takes the desktop position the shown display had, so that return still
rebuilds. A selected display's loss and return, its power-on handshake included, rebuilds too: retargeting the live
window to the returned screen was weighed and rejected (lead and operator, 14 Dec), because the rebuild is clean and
unseen on a display that is itself dark, and a generation outliving its `QScreen` would be an unproven GPU and lifecycle
path. Every application quit is queued through `engine.runtime_destruction.request_application_quit(reason)`
([why](Guardrails/Visualizer_Presentation.md#qt-render-thread--python-gil-blocking-boundary)). Bars:
`tests/test_monitor_replay_admission.py`, `tests/test_replacement_hang_window.py`,
`tests/test_qtquick_monitor_wake_reconcile.py`, `tests/test_quit_request_render_thread_gil.py`.

### Current feature admission and selected-Edit churn boundary

- The implemented, independently enabled `system_audio_osd` (on by canonical default) consumes the shared GUI-apartment
  Core Audio source, not another endpoint, poll or Qt window. Media and OSD retain independent display admission;
  endpoint lifetime follows the combined live consumer count. One event-owned hide deadline/fade belongs to each active
  OSD presentation. See `Docs/Reference/System_Volume_OSD.md`.
- The implemented default-off Games You Follow family retains the `steam_progress` identity. Only linked-account
  `GetGamesFollowed/v1` supplies membership; bounded per-game news is ranked newest-first from validated discovered
  results and kept in a profile-private last-good per-app cache. Initial complete coverage persists; ordinary
  maintenance advances a saved cursor by at most eight apps per session instead of redoing the full sweep. One
  generation-shared source/deadline serves displays, with a retained Qt model and stable grouped CUSTOM roles. A
  separate profile-private AppID metadata cache resolves followed-but-not-owned game names once from local caches or
  bounded worker-only Store lookups, preserving verified names indefinitely; each article inherits the associated game
  name independently of its headline. Missing or corrupt art must not suppress other valid art; one retained source
  admission projects valid local images and the Quick card uses a uniform image rail/placeholder for mixed availability.
  News-body Steam Clan image macros are parsed as up to three optional article thumbnails, with all recognized
  image-path tokens stripped from preview text, locally warmed in the existing source worker and projected only as local
  images. The private article action retains the validated Steam-supplied URL independently of the news GID; it never
  synthesizes a Store `/view/<GID>` route. App-bound Store/Community articles and Steam-owned source-supplied
  `/news/externalpost/<feed>/<GID>` redirects for syndicated news are admitted through narrow host/path/identity checks,
  not by accepting arbitrary publisher links. For a missing or unsupported article URL, the same accepted story remains
  clickable via its safe, explicitly app-bound Steam news index; neither the UI nor the backend invents a `/view/<GID>`
  article URL. The final action boundary revalidates the selected route. Steam managed asset and news-thumbnail caches
  have distinct per-profile count/byte budgets enforced on successful writes; no global app-wide cache ceiling is
  established. See `Docs/Reference/Steam_Games_You_Follow.md`.
- The FEEDS family uses four fixed CUSTOM identities and six fixed NEWS category identities, all admitted through the
  same adapter, generated runtime descriptor, retained presentation and one card-parameterized Settings builder
  (`feeds_custom{N}_*` / `feeds_news_<category>_*` controls, one CUSTOM-lock scope per card). Every FEEDS card uses the
  shared `BrandedHeader` and established semantic header palette; publisher metadata is a separate small per-slot
  optional subtitle below the pill. Header alignment is the one widget-wide semantic orientation intent, so
  header/corner, refresh rail, Grid order, List artwork/text/age rails and overflow alignment mirror together without
  mirroring image pixels. Its configured-name monogram (with a small collision ordinal when live cards share an initial)
  is rasterized once per semantic config through a cached antialiased QPainter wireframe/segment renderer and supplied
  to QML as an immutable local data URI; there is no emoji/font-glyph, Canvas repaint, timer or file-cache owner. Feed
  documents are fetched through explicit timeout/byte/redirect limits (a website address resolves to its verified feed
  by bounded standards-based discovery, never per-site rules, stored beside the endpoint's last-good state), normalized
  from RSS/Atom/JSON Feed/JF2/h-feed documents into one model, and stored as atomic versioned last-good snapshots with
  persisted failure backoff. Image absence never invalidates an item. CUSTOM acquisition identity is the endpoint
  fingerprint, so identical active endpoints share one cache/source/cadence while each card keeps independent
  presentation; changing endpoints cannot display the prior endpoint's cache. One generation-scoped Feed family owner
  owns earliest-due scheduling, active leases and source-specific cancellation, on one family cadence
  (`widgets.feeds.refresh_minutes`, never per card): sources are never pulled early into a shared burst. Remote work is
  admitted as one source bundle at a time (network/parse refresh plus its optional artwork follow-on), followed by the
  event-driven inter-source cooldown defined in `Docs/Reference/Feeds.md` before another source may enter; manual
  refresh queues behind an occupied bundle and persisted failure backoff remains an absolute floor. Cache-only admission
  does not construct network transport until refresh is actually due. Optional artwork is one event-admitted, bounded
  local-cache batch in that same source bundle, not a second cadence. Feed-contained media candidates are deduplicated
  across stories by canonical URL identity and normalized image content before presentation; List and Grid admit local
  artwork per stable story identity while an image-less story uses its authored text-only row/card, and Compact remains
  text-only. Retained QML owns no timer, network or remote image source, and renders every feed string as
  `Text.PlainText` (a publisher's `<canvas>` stays text; no markup can load an image). Max Items is a ceiling and
  presentation paints only complete rows/cells that fit. Every FEEDS card participates in the shared independent X/Y
  `content_extent` Edit contract and the shared stable CUSTOM-child geometry contract (`header`, `refresh`, `articles`
  group, repeated `artwork`, `overflow`); volatile article IDs are never child persistence keys. The one `artwork` role
  supplies common freeform geometry to repeated List/Grid image paint and its Edit proxy targets the first actually
  admitted local image, avoiding per-story persistence churn. Hover/reflow/child editing perform no feed/image I/O.
  `--feeds` owns focused diagnostic INFO/DEBUG in `screensaver_feeds.log`. A NEWS card holds one ordinary lease per
  selected publisher on the same family owner (stable provider cache identity with endpoint migration, never URL
  identity) and publishes a pure newest-first merge: exact story-URL deduplication only, publisher attribution on every
  row, and a failed publisher never blanks the healthy ones. Artwork is warmed only for the leading stories an active
  card can show (its item limit). See `Docs/Reference/Feeds.md`.
- A selected child role is stable identity, not an array of changing normalization/visibility facts. Its selected-only
  delegate observes named live family normalization and applied QML transform dependencies; it compares **actual clipped
  paint** to Edit bounds without non-bindable transform-list reads. Child snap guides are retained per axis. Parent
  extent cannot be republished by child occupancy. See the authoring guide and historical R-88 for failure modes and
  test-oracle cautions.

### Native Media event observation (GSMTC / WinRT): durable facts

The shared Media runtime (`_SharedMediaRuntimeOwner` + `WindowsGlobalMediaController`)
is event-driven rather than polled: native GSMTC dirty edges feed the existing
accepted-snapshot pipeline, with one ~30s reconcile/liveness watchdog. Facts
proven on the installed projection (re-verify with an ephemeral harness — never
commit a polling harness, and never add a Media diagnostic env var to the
product):

```text
package: pywinrt `winrt` (snake_case projection); event token = EventRegistrationToken
Manager (GlobalSystemMediaTransportControlsSessionManager, retained after request_async):
  add/remove_current_session_changed, add/remove_sessions_changed
Session (GlobalSystemMediaTransportControlsSession, the observed session retained):
  add/remove_playback_info_changed, add/remove_media_properties_changed,
  add/remove_timeline_properties_changed
remove_*(token) cleanly stops delivery.
callbacks arrive on a NON-main WinRT thread-pool thread ("Dummy-N") -> hop to the UI
  thread (ThreadManager.run_on_ui_thread) and coalesce; never query/await/decode or
  touch Qt from the callback.
the manager AND the observed session must be RETAINED or their subscriptions die
  (the retired poll path requested a fresh manager per query and discarded it).
steady Spotify playback: timeline_properties_changed ~0.24 Hz; zero playback/
  media-properties events while unchanged; zero events when paused/idle.
```

Coalescing contract: at most one refresh in flight + one pending dirty edge
(unified with command confirmation; command wins). A timeline coalescing floor
bounds a chatty provider without a recurring cadence. Observation failure logs a
loud `[MEDIA_EVENT][DEGRADED]` and relies on the watchdog — the old 1–2.5s active
poll is never reactivated. The watchdog logs `[MEDIA_EVENT][MISSED_EVENT]` when it
finds a non-position change no native event delivered. Progress position is not
interpolated locally, so timeline edges (~4s for Spotify) are the progress-bar
freshness source, which is accepted.

## Actions / images

**Ban Image admission (context menu → Images).** Context selection is a per-display action; `ScreensaverEngine` binds it
to the profile's `ImageBanStore` (`core/sources/image_bans.py`). Its canonical local-original-path or stable remote URL
SHA-256 identities persist as empty hashed sentinels. `.active` skips loading the index entirely when there are no bans.
When bans exist, sentinel **filenames** are enumerated once on construction into a process-local set (no per-candidate
filesystem access). `ImageQueue` holds original source metadata separately from *eligible* local/RSS/combined queues,
which are indexed only on source hydration and explicit ban/clear actions; subsequent Next/Peek/Preview/Wrap operate on
eligible members alone. A normal image selection never checks a ban predicate or retries banned entries, even if nearly
all sources are banned. Explicit Ban Image persists membership before queue reindex; Clear Image Bans removes the
persistent sentinels and restores eligible queue membership without asking source providers to rescan. History and
per-display/worker admission also reject banned metadata against the same in-memory set. No timer, Settings blacklist,
GPU pass, source-provider sweep or per-display store; memory is proportional to ban count, and startup/explicit indexing
is bounded by existing ban/source counts. In-flight transitions defer requested advance to the existing completion
event. Operator-accepted.

Widget interaction glow: `InputSettings` -> `engine/displays_look.py` resolves the shared optional
colour through `ui.widget_glow_style` (`card.border` inheritance) plus the canonical 0-100% intensity scalar -> existing
Quick input snapshot/scene-generation gate -> ordinary host -> `OverlayWidget`/`WidgetInteractionGlow`. The input owner
observes discrete presses without intercepting family actions; the host turns each admitted press into one last-clicked
ordinary-card boolean target (or clears it on empty space), while the shell observes hover edges. Hover/click fade
toward their state on entry/selection and remain settled until that state changes, at which point they fade gently out.
`cardShellEnabled` is the common eligibility gate: shell-less ordinary widgets and frameless Visualizer modes are not
hover/click glow targets and cannot emit Jedi Mode through this interaction feature; removing a shell clears click
state. One lazy shader and finite edge-triggered animations own pixels only; no recurring cadence exists.

```text
QML semantic action -> Python admission/action owner -> business side effect -> accepted state -> presentation
```

QML does not directly own URLs/backend calls, persistence, provider/cache policy or refresh cadence.

Media action ingress stays non-blocking, but worker submission is only admission.
The existing shared Media owner consumes the real GSMTC Boolean/exception result
and then reconciles accepted state; no presenter or second command owner may
infer success from queueing. Canonical Play/Pause/Toggle capabilities drive both
glyph admission and the exact provider method. Seek uses absolute 100 ns ticks.

Dynamic image precedent is process-engine `MediaArtworkImageProvider` over runtime-owned decoded `QImage` with stable
identity/bounded retention. No QPixmap worker transport, base64/tempfile churn or unchanged reupload.

Dynamic artwork presentation invariant: **every changing artwork surface fades**. Media, Achievement Pulse and
Abandonment Issues use the shared retained `ArtworkFadeImage.qml` two-buffer primitive; both buffers are hard-clipped to
the caller-assigned artwork rectangle, while each family owns its rounded mask and keeps the image inset beneath the
scale-aware border so enlarged artwork cannot bleed past rough frame edges. Future dynamic artwork must reuse the same
contract or an explicitly superior retained equivalent. On replacement, the currently displayed texture remains visible
until the incoming `Image` reports `Ready`; the incoming buffer then fades over it for the shared **520 ms `InOutSine`**
baseline and the old texture is released only after coverage is complete. An explicit empty source fades the displayed
texture out over **280 ms**. The inactive buffer's source is cleared at idle, so the contract does not retain a second
artwork texture indefinitely. These are bounded event-driven QML animations only while artwork changes; no recurring
timer/poller/cadence owner is permitted. Media metadata follows the same ownership principle: provider/model
Title/Artist/Album truth updates immediately, while `MediaMetadataColumn.qml` may retain only outgoing rendered strings
for one bounded presentation crossfade. Animation must never become data authority, alter alignment/layout authority or
delay fresh metadata.

### Wallpaper image cache and prefetch

Source reconfiguration succeeds only when its affected owners are configured. Failed invalidation, cache clearing,
prefetch construction or refresh admission is logged by stage and cannot acknowledge a source change. A Settings
session uses its existing barrier recovery; a direct source event requests the existing generation-checked runtime
reconstruction on a later GUI turn. Bootstrap must also surface cache/prefetch construction failure, so recovery
cannot silently complete without the requested owner. The Settings close side of it: "In-place source rebuild" above.

Foreground normal and previous-image loads also belong to the queue from which they were admitted. An in-place
source rebuild keeps the display generation but replaces that queue: old work must not publish an image, retry into
the replacement queue, emit a displayed-image notice or append display history after the replacement. Worker start,
GUI completion and delayed monitor handoffs check this identity. A rejected completion releases its existing image
change claim; a rejected delayed handoff releases only that monitor's pending work. The current displayed frame stays.
Candidate replacement also uses the captured queue, so a retiring worker cannot advance its successor. This fences
work already in flight; explicit Previous navigation continues to replay the bounded viewing history, which source
edits do not purge. Such a newly requested replay belongs to the queue current at its admission.

The wallpaper RSS pool index remains owned by `sources/rss/cache.py`. Each save makes one unique exclusive
temporary-file creation in its canonical state directory and atomically replaces the index. A filesystem failure logs
immediately, preserves the last-good index and removes an owned incomplete temporary file; it never retries denied
writes or changes storage paths. This keeps cache durability failure bounded during startup (R-107).

Overlapping RSS coordinators commit only rows changed since their own load/successful save. Unchanged stale rows cannot
overwrite a successor's metadata; a conflicting disk row wins with a warning. Retirement deltas and unrelated rejected
URLs are retained. A stable `state/pool.lock` serializes the read/merge/replace across threads and product processes;
only IO workers may wait, bounded by the shared three-second file-lock budget. GUI callers try once. Contention past
that budget or an IO failure logs and retains local changes for a later save; unsaved cache progress is not guaranteed
if the owner ends without another successful save. Corrupt/unsupported index files are rebuilt from intact retained
metadata with a warning. No network request, image probe or worker join occurs inside the index commit lock.
`RSSCache.save_state()` explicitly acknowledges success or failure. A coordinator pass stays `LOADING` until its
final commit succeeds; a failed or exceptional final commit ends in `ERROR`, never a successful completion log.
Transport/pass-lock release still runs, and valid acquired images remain usable independently of index durability.

The image cache (`utils/image_cache.py`, bounded by `cache.max_items`/`cache.max_memory_mb`) holds speculative
display-ready derivatives until a display consumes them. The parent has no speculative raw-decode producer or Qt scaling
path.

The foreground reader and speculative response listener share this cache's short-lived RLock. Membership, LRU order,
byte-budget accounting, near-future protection and eviction decisions remain atomic. **Logging and `QImage`
last-reference retirement never belong inside this lock.** Evicted/replaced/cleared image references remain temporarily
owned until the mutex is released, then retire on the originating thread. Instrumentation cannot hold the cache mutex
across formatting/file handlers, and evicting a large derivative must not cause another image selection to wait for its
destruction. This changes neither the image owner, budget, protected-key preference nor producer/consumer topology.

Startup ownership: the dedicated speculative worker may be started with the foreground worker, but **must not start
scaled lookahead batches during initial foreground image admission**. The existing per-generation
`authoritative_first_frames_ready` event (all selected displays, including staggered handoff) triggers the one bounded
idle reseed; transition-complete already provides the other idle reseed. This applies to cold starts and replacement
generations. Do not reinstate eager prefetch from `ScreensaverEngine.initialize()`, create a rescue timer, drop an
entire display's lookahead, or weaken R-82 pending-derivative liveness.

Prefetch source batches are serialized with bounded existing-ThreadManager spacing, distinct from ordinary multi-display
transition separation and the short first-image show stagger. Generation and retirement checks must prevent delayed
callbacks from resurrecting a retired source or batch; no new periodic owner is permitted. A speculative batch already
admitted may finish normally, but the next source-batch pump must check the foreground batch’s scalar admission state
(including delayed sibling-display handoffs) and retain queued intents instead of starting another source while
foreground/transition work is pending. The existing final-display completion/idle reseed must resume that queue without
polling, clearing valid derivatives, or resetting lookahead depth.

`engine.image_pipeline.build_image_prefetcher` is the single construction authority for engine bootstrap and source
reinitialisation. `ImagePrefetcher` owns bounded per-source derivative intents, generation fencing and the
post-transition cooldown. Each admitted source batch decodes once in the existing `IMAGE_PREFETCH` worker role and
computes all planned derivatives there, byte-identical to the foreground branch for the same resolved request. Both
requests carry every selected display's target (`cover_targets`), so an over-cap JPEG reduces the same way in both
roles; `rendering/image_decode.py` owns the decode cap, that reduction and EXIF orientation. Smooth
without sharpening uses `AsyncImageProcessor` in both roles; Hamming, Lanczos and sharpened requests use shared
opaque-RGB Pillow mechanics in `rendering/image_quality.py`. Its source image retires at batch end. The foreground
`IMAGE` worker retains its separate requested-image queue; the speculative process remains lower priority. Selected
quality never disables lookahead. `Docs/Reference/Image_Quality.md` owns the filter and processing details.

One packed shared-memory response carries the batch's derivative manifest and decode/PID attribution. The supervisor's
existing single response listener owns completion; no generic executor waiter, per-request thread, polling timer or
parent-process fallback exists. The IMAGE_PREFETCH child and its **parent-side** response listener are both best-effort
work: the child has below-normal process priority and the existing supervisor listener installs the same
below-normal/no-boost OS thread policy before consuming full-resolution RGBA results. Foreground IMAGE and other role
listeners are never demoted. Priority-install failure is reported but must not strand an already admitted shared-memory
response. Generation clear cancels the correlation and fences cache publication; late/malformed responses retire through
the shared-memory transport. Count and RGBA-byte caps apply before dispatch and again before worker decode. Explicit
`--frame-trace` records parent handoff intervals; ordinary runtime does not collect those timings.

The canonical `display.resample_filter` and sharpen choice participate in every cache key, request and returned
manifest. A source batch carries one resolved quality choice; mixed choices reject before decode. A mismatch in
returned quality is a transport failure, never permission to publish differently filtered pixels.

Every derivative is opaque and exactly the requested canvas size. FILL scales to cover that canvas before cropping; an
undersized derivative must not be padded to satisfy transport validation. Qt/Pillow conversion honours Qt row stride,
including RGB888 alignment padding. A rejected manifest reports expected and actual fields while still retiring its
mapping.

Foreground and speculative shared-memory RGBA transfers each make one native copy into a Qt-owned image while the
transport lease pins the source. The native copy releases the Python GIL; no mapped view escapes completion, and byte
layout is validated before copying. Copy wall time and live Visualizer overlap remain separate measurements.

Once a display captures a derivative into its `PresentationImage`, the presentation owns the pixels and the derivative
leaves the cache. Foreground ImageWorker results are not cached. Exact reuse happens per foreground batch
(`processed_by_transform`), never through the cache. A consumed derivative left at the LRU's recent end displaced the
nearer lookahead and doubled the decode/scale work (R-99). The native background layer keeps its warmed programs between
transitions but no run or frame references. Numpy's OpenBLAS runs one thread in every process (`core/native_threads.py`,
R-99).

## Shadow authority

Canonical includes direction, Card enabled/opacity/blur/extra offset, Text enabled/opacity/extra offset, the explicit
Soft Text Shadows on Light Themes modifier, and Header enabled. No `widgets.shadows.offset`, Intense mode, Text Blur or
`shadowtuning.json` replacement. Python resolves direction to signed offsets before QML. Card/frame Extra Offset is
directional one-sided geometry with zero Qt effect translation; ordinary production card shadows are composed in one
display-level underlay beneath every ordinary card so a later sibling shadow cannot overpaint earlier widget content.
The retained Context Menu consumes the same global Card shadow direction/opacity/blur/Extra Offset contract at
generation admission, but its shadow lives in the menu overlay plane so it may cast over runtime content while remaining
below the menu surface itself. Text shadows remain retained duplicate glyphs with signed displacement. The explicit
light-theme modifier filters only that shadow glyph through the shared `SoftShadowEffect`; foreground glyphs stay crisp,
colour/alpha stay authored, the soft shadow sits at **half** the authored offset (its blur still sized from the authored
offset), and card surfaces are unchanged. Text, separators and header logos apply the same half offset; the hard path
keeps the full offset. Header logos reuse their existing effect layer with the same soft profile. Dark palettes and an
unchecked modifier retain the hard path without new text layers/effects. **Light text that stands on the wallpaper
itself, with no card under it, keeps the full shadow on every theme (23 Dec):** the soft one is made for dark text on a
pale card, and `resolve_soft_text_shadow(..., bare_ink=...)` is the one place that decides it, for the clocks, Media and
every other card that can lose its background. Light admission derives from the shared semantic foreground/surface
classifier, never a theme name or separate palette. Shadow-only captures use half native resolution; the source layer
updates on paint/geometry changes. This has a measured resource cost accepted by the operator (+7.88 MiB dedicated GPU
memory and +0.057 ms mean render CPU in the bounded half-resolution shadow-only scene, 60 Hz cadence unchanged;
full-resolution capture cost more and was not retained), not a claim of free blur or universal performance neutrality.
Clock analogue geometry remains the explicit family exception.

## Transition / visualizer

The transition catalog and Slide Perspective Push are described in `Docs/Reference/Transitions.md`. Shared mesh
primitives are lazy, context-local and clock-free; per-effect geometry/material/state remain local. A transition's
effect does not change Sphere, Bubble, Visualizer cadence or the single-surface presentation contract.

Transitions: canonical registry/settings -> activation/admission -> immutable request/run -> lazy Quick implementation
(scene/block values) -> the native core's display item. Old compositor transition pixels are debris after caller proof.

### What this run can draw

Vulkan first, OpenGL as the fallback ([the rule](Guardrails.md#non-negotiable-boundaries)): a mode, transition, effect
or preset may need more than this run has. One declaration and one answer each; nothing is tagged by hand on a preset.

| Question | Owner |
| --- | --- |
| What has this run got (Vulkan, mesh shaders)? | `quick_backend_abilities` (`rendering/quick/bootstrap.py`) |
| The abilities' names and the reasons people read | `core/settings/graphics_abilities.py` |
| What does a mode or transition need? | its descriptor: `renderer_backends` (Vulkan alone by default) and, for a mode, `needs` |
| What does an effect need? | `needs` on the control that turns it on, with the value that leaves it undrawn |
| What does a preset need? | worked out from the values it holds, never declared (`core/settings/visualizer_drawable.py`) |

- **A mode it cannot draw** is skipped by double-click, left out of the right-click menu, refused by a direct request
  and greyed with its reason in Settings and the first-run guide; a stored one starts the next enabled mode that draws.
- **A transition it cannot draw** is left out of the menu, the cycle and the random pool, and greyed with its reason.
  One already chosen runs as Crossfade.
- **An effect it cannot draw** runs at its undrawn value, and its control, with those that wait on it, is greyed with
  its reason.
- **A preset that turns such an effect on** is stepped over by middle-click, the arrows, the Settings slider and the
  Studio's list, where it is shown greyed. A stored one stays shown in Settings and plays as the next preset that draws;
  with none left it plays without its effects. An effect marked `optional` does not count: its preset plays without it.
  Custom always plays.
- **Stored choices are never rewritten** by any of this, so the same profile is complete again on Vulkan. All of it is
  settled in one place, where stored settings become what runs (`resolve_visualizer_mode_activation`), so the engine
  worker and the core only ever get what can be drawn. The preset list itself is never shortened: a list missing a
  preset reads as that preset deleted, and the next save would replace the stored choice.

### Visualizer ownership

Visualizer logical/source/presentation ownership is bounded and single-instance at product level:

```text
canonical enabled/activation + requested monitor
-> participating-display admission (exactly one visualizer owner)
-> VisualizerRuntimeController
-> controller-owned VisualizerLogicalTickState + every mode's resolved logical/runtime config
-> one VisualizerLogicalRuntime authored clock
-> mode logical runtime
-> latest immutable VisualizerLogicalFrame
-> one GUI/Quick presentation synchronization owner
-> complete ResolvedVisualizerPresentation + VisualizerRenderSnapshot
-> existing VisualizerSnapshotBridge
-> native core's visualizer item on the admitted display (native route)
```

The logical runtime step advances against controller-owned state, never a live QWidget. Audio analysis is one persistent
serial `visualizer.audio_analysis` lane with one in-flight + newest pending source, retained detached DSP state across
ordinary frames, explicit config/activation/reset epoch invalidation, and no generic Future/task fallback. Configuration
ownership follows the **actual consumer**, not the Settings subsection or historical widget field that supplied it. In
particular, the canonical resolved "technical" cache is not one ownership bucket:

```text
engine/DSP technical inputs
-> controller-owned shared BeatEngine / audio-worker boundary

technical-origin values consumed by authored logical evolution
-> controller-owned VisualizerLogicalTickState

renderer/style/chrome values
-> presentation state
```

Exactly one production beat engine exists, and `BeatEngineRegistry` is its only process holder
(`get_shared_spotify_beat_engine` reads it; no module global): `clear()` releases it once native capture ownership
drains and terminal stop force-stops only the registry's engine. A controller gets its engine only from its own
`engine_factory` (`VisualizerRuntimeController.ensure_engine`): the production `QuickDisplayVisualizerOwner` injects the
shared engine, Studio/offline/replay controllers inject theirs, and a controller with neither raises. The logical tick
never resolves a process service (`tests/test_beat_engine_single_authority.py`).

**Host binding.** `engine/visualizer_admission.py` decides which unit hosts the Visualizer and keeps the one record of
it (`visualizer`, `display`), with no delayed relocation; the ordinary CUSTOM record stays the placement authority.
Everything that binds the one owner to a host unit lives in one host-neutral binding,
`widgets/spotify_visualizer/visualizer_host_binding.py`: construction (the only construction site, and the rejection of
a second owner), bind/start, committed-CUSTOM hydration, authored placement and Media docking, the double-click /
middle-click / wheel input admissions, the transactional cross-host transfer, route release (which clears the
admissions) and Edit retirement. A host is any unit with the display-unit surface the binding names. Of the place the
Visualizer is shown in, the owner and the binding know one written interface and nothing behind it, `VisualizerHost`
(`widgets/spotify_visualizer/visualizer_host.py`): the rectangle, the item that draws, what the place tells the owner, a
move, the input. What is drawn over the whole display, every fade there, back and to another display, and the
neighbour kept ready are recorded in `visualizer_full_display.py` alone (`owner.full_display`). Where the ordinary card
stands, what is stored of it, its look and its home display are recorded in `visualizer_place.py` alone (`owner.place`);
what Edit drafts is its until Save, and a cancelled Edit leaves nothing of it there. Another mode or preset, from the
click to the last frame of its fade, is recorded in `visualizer_mode_change.py` alone (`owner.mode_change`); what comes
back after a pause or a lost session uses its phase and its fade. All three hold their owner weakly. A
display's runtime is the only one there is. The caller keeps only the admitted (owner, unit) record
and reaches the binding through `VisualizerHostServices`, whose callables hold it weakly. `DisplayManager` never imports
or builds the owner; a future host (Expanded Visualizer, SMP dock or Pop Out) binds through the same binding and never
adds a second construction site. Whether music plays the Visualizer hears itself: its owner holds a lease on the shared
Media runtime (`widgets/media_runtime.py::MediaPlaybackLease`, given to it through
`VisualizerHostServices.playback_lease`), so it moves on any display, with a Media card, without one, and on while a
card is closed. It is told before every card, because its capture opens with that edge. Only the full-display Now
Playing reads a Media card: its own display's, else the next one's; no second card is built for it.

**Process path (native core P2).** The production owner runs the chain above from
the beat engine to the logical frame in the engine worker (`WorkerType.VISUALIZER` under the engine's
`ProcessSupervisor`: capture, DSP and the tick in one process per run, leased by the owner and retired with its last
lease or held across a display reload): the main process keeps no beat engine and runs no tick, sends control edges
(`engine_worker_link`, never awaited) and presents the worker's frames from a shared-memory seqlock mailbox through
the same presentation synchronization owner. In process is the fallback, never a second copy of logical state: a
worker that cannot run (no supervisor, a failed configure or start) leaves that activation in process; a lost session
is replaced once and the run's recoveries are capped (`MAX_RECOVERIES_PER_RUN`), then the run stays in process.
Every automatic fallback logs its reason at WARNING/ERROR. H1 capacity violations instead fail closed without a
worker recovery or in-process retry. The worker is the default on every platform
(`visualizer_engine_worker_platform_default`): measured and accepted on Windows; on Linux the default since 11 Nov 2026,
run in Debian under WSL2 since 3 Dec (its start, the FIFO wake, a killed and a suspended worker:
`Docs/Historical_Work/Linux_Native_Core_Investigation.md`). A physical Linux desktop and PipeWire are unproved; the
in-process fallback above is the safety net there. The path is chosen once
per owner construction by `core.diagnostics.experiment_flags.visualizer_engine_worker_admitted`: the platform default,
or the diagnostic argv tokens `--viz-in-process` (the A/B control; it wins) and `--viz-engine-worker`; never an
environment flag. Design and gates: `Docs/Future_Work/Native_Core_P2_Engine_Design.md`.

Ordered application controls for `CLIENT_RESTARTED_ROLES` never evict an earlier edge. The supervisor serializes each
snapshot once before queue admission; refusal returns None and serialization failure raises into the link's existing
queued failure path. Only the visualizer worker decodes these bytes; other roles and internal controls retain their
existing dictionary protocol. Windows wake-pipe transfers belong to the exact supervised process handle, and cleanup
reclaims only never-submitted ones. **No ordered control ever creates a resource-sharer registration**: a
`multiprocessing.Connection` or socket that only the stdlib sharer could hand over is refused before anything is
registered (`control_messages.SharerBackedTransferRefused`), because an accepted registration keeps a sender-side
descriptor that a worker dying before it decodes the message never collects, and the supported API cannot cancel one.
No private sharer state is read or written. On POSIX the session's wake pipe is therefore a named pipe whose **name**
crosses in `VIS_CONFIGURE` and which the session opens itself (`core/visualizer_engine/wake_channel.py`); the link
holds its reader, its own writer end and the name until the configure's reply, and its `close` gives back whatever it
still holds, so a worker that never decodes its configure leaves nothing behind. That POSIX branch is
unit-tested with its system calls injected and ran in Debian on 3 Dec (its pipe cleaned up after a normal and an abrupt
child exit). The supervisor judges a role's process by its
exit status as well as its handle (`process_has_exited`, R-185): a worker being torn down is not running.
A first-configure deadline miss disables the worker for that run, so later owners do not repeat the cold wait.

A worker-paced session whose cadence thread makes no step across two of the supervisor's heartbeats (at least a second
apart, running and not parked) fails closed like one whose steps keep failing: its wake pipe ends and the owner
recovers. The worker's heartbeat handler asks the session; there is no timer, thread or polling for it. A presentation
input holding a Qt value is forwarded to the session as plain data (a colour as its `(r, g, b, a)`) or refused with
one error per attribute: it is never dropped silently and never pickled to the QtCore-only worker.

Bar-count reconfiguration must leave controller authority, the shared engine generation and the controller-owned logical
display-bar mirror/freshness state coherent. Legacy overlay-only mirrors get no Quick successor unless an exact retained
consumer exists. Do not move every legacy widget field into the logical controller merely because the widget
historically stored several ownership classes together.

Binding or directly draining a render bridge is not delivery proof. The synchronization owner must populate it with a
complete, identity-fenced snapshot **and the retained visualizer item/node must actually admit that snapshot**. A failed
authored-runtime join blocks visualizer/display generation retirement. Retained visualizer double-click is semantic
mode-cycle input and must be admitted before the display-level next-image fallback. Retained visualizer middle-click is
semantic same-mode preset-cycle input: it advances one preset with wraparound, preserves mode identity,
snapshots/restores the user-owned Custom slot, and persists only `widgets.spotify_visualizer`. It must not become a
whole-widget refresh, second visualizer owner, or disguised cross-mode request. Previous/Next glyphs in normal and Edit
chrome use this same transaction with a signed single step.

Visualizer geometry has two independent persisted dimensions of intent:

```text
uniform_visual_scale     # wheel/corners
viewport_extent          # left/right width; top/bottom height
```

A card's content scale (pixels per world unit: card pixels over `viewport_extent`; the canonical card draws its world
1:1) has one **absolute** minimum, the shared 40% floor times that canonical 1.0 (`VISUALIZER_MIN_PIXELS_PER_WORLD`).
Runtime Edit and Settings Arrange apply it through the one uniform rule (`uniform_scale_geometry`);
it never restarts from a session's starting card, since the Visualizer payload stores no scale scalar. Settings load
(`validate_and_repair`) lifts any stored planar/legacy-`default` card entry below it, keeping the card and shrinking the
world uniformly (R-181).

Every registered Visualizer mode must support viewport extent through its declared presentation capability. Bubble is
not an exception and must not be re-gated to hide a defect. Preserve focused reflow proof and the stored Bubble
references (`Docs/Guides/Visualizer_Proofs.md`), including equal renderer-content stream/drift head/trail travel
for the same consume-once transient at canonical, wide and tall extents. Bubble presentation uses
`sqrt(content_width * content_height / 1.5)` as its response-height reference (the operator rejected height-only aspect
coupling). The full logical radius waveform remains unchanged; same-area reshaping preserves pixel
response and large views continue to grow. Line-visualizer Gaussian halo distance is measured normal to the curve in
logical pixels; its width follows the visible content area's square-root scale against 420x280. DPR and whole-widget
scaling remain physical projection concerns. Authored-world encoding must not compress the halo; line-core AA and
musical amplitude remain separate contracts. R-69 remains binding for optimization: viewport adaptation must not add a
second compressor to Bubble head radius, Ghost/history displacement, or another mode's authored musical
response/freshness. Performance-motivated changes at this seam must pass
`Docs/Guardrails/Performance_Optimization_Contract.md`; lower GC/FPS/CPU counters never override this contract.

Viewport configuration has two precedence levels, not two persistence owners: ordinary committed extent is runtime
truth; an active CUSTOM session may provide a temporary working override. Save promotes the new value into committed
truth, Cancel restores the old committed value, and ending CUSTOM removes only the override. Inactive CUSTOM does not
imply canonical `(420,280)`.

Voxel Sphere (`sphere`) is a standard registered mode with FRAMELESS + VIEWPORT_RECT policy. Its configure-owned
parameters and activation-relative time share the existing Visualizer clock; generation/activation-fenced playing
sources own section fragmentation, size pulse, tracer articulation and bounded intake/outtake cohorts. One static cube
mesh and stepped-shell instance buffer supply the hero and projected voxel-shadow transforms. Fill/Edge/Tracer RGBA,
lighting, depth/cel shading, partial-spectrum Rainbow and tier-gated wallpaper Mirror Cubes remain presentation values
rather than audio-authored palette changes. The native core's scene target and wallpaper copy belong
to their Quick window/context and retire through one-shot render events on admission changes, independently of whether
the replacement mode obtains a frame. Sync and pointer movement create no cleanup polling or repeated frame requests.
Sphere owns only the descriptor-declared technical inputs its analysis consumes, plus the two selected frequency splits.
Startup, legacy Custom-cache and SST migration seed absent owned values from the former RAW Spectrum profile once before
defaults; later Spectrum preset or Custom changes cannot affect Sphere. **Sphere runs the existing shared
FFT/energy/transient worker in activation-scoped analysis-only mode:** it retains frequency-zone, floor, onset and
pre-AGC inputs but does **not** project or evaluate Spectrum visual shape nodes, lane strengths, mirrored shaping or bar
post-processing. This is enforced on each switch, including back to Spectrum and Shockwave. **Neon Lake retains the
Shockwave source identity:** its owned Advanced Frequency Response editor still shapes bars for ridge lighting and
separate terrain-growth envelopes. Its primary Terrain editor authors land/water heights, not audio coordinates; the
onset ring continues to drive water independently. See [Neon Lake](Reference/Neon_Lake_Basin.md). Do not skip Shockwave
shaping while fixing Sphere or allow the analysis-only policy to leak across activations. Unused worker knobs otherwise
take canonical engine defaults without creating dead Sphere settings. Fill/edge/tracer alpha and Rainbow speed/extent
retain direct renderer consumers; each mode's curated snapshots and Custom cache remain operator-authored, editable
data, not frozen behavioural test oracles.

### Visualizer Studio

```text
Settings Custom launcher (ui/tabs/media/spec_mode_builder.py)
-> open_mode_studio + VisualizerSettingsStore (ui/studio/settings_link.py)
-> open_from_settings (ui/studio/settings_entry.py)
-> single StudioController + StudioEditSession (ui/studio/controller.py over editor_controller.py, session.py)
-> registered mode adapter (ui/studio/registry.py): schema, own production evaluator, fixtures
-> native viewport (ui/studio/native_viewport.py) drawn by the native core on the Studio window's render thread
-> commit: body load (signals blocked) -> _force_visualizer_preset_to_custom -> _save_settings_now
```

The Studio owns no settings, defaults, clock, audio engine or desktop-visualizer resources. Settings is concealed
(never hidden through `QDialog.hide()`) only after the Studio's first frame, and every exit path reveals the same
dialog in a `finally`. Details: `Docs/Reference/Visualizer_Studio.md`.

## Geometry / CUSTOM

**Saver display selection:** `core/settings/display_selection.py` owns normalization and physical admission of
`display.show_on_monitors`. `display.monitor_bindings` maps authored number strings to canonical CUSTOM signatures; an
unresolved first-migration target stores null and cannot capture a later unrelated display. Settings captures once on
its GUI thread and preserves metadata through unrelated saves/restart. JSON persistence must round-trip
`display.monitor_bindings` as one atomic mapping within the otherwise flat `display` section, including legacy
`display.monitor_bindings.<number>` recovery *before* the first physical capture; a temporary one-screen startup cannot
recapture the missing screen's saved identity. Explicit selection (including the same number), reset and import author
or restore it in the existing store transaction. ALL admits every current/future screen; NONE admits none. Malformed
input repairs through the application profile default, while valid absent selection stays empty. Display tab,
onboarding, Arrange, route warnings and DisplayManager consume this authority. With empty admission, DisplayManager
retains its topology observer but creates no Quick scene/window/provider owner. The engine remains running without image
admission/retry, rotation, RSS scheduling or new image workers; cold source/queue/cache acquisition is deferred.
Returning selected screens use the ordinary destruction/replacement barrier and current-image replay, without changing
queue position. Failure to construct a requested window remains initialization failure, not selection suspension.

Display Settings builds one checkbox row per current screen, with no fixed monitor-count cap. Qt topology edges
refresh these views for the page's QObject lifetime; they do not author a selection or rebind unavailable targets.
Unrelated control saves preserve absent targets. An explicit monitor choice continues to author today's physical
selection through the existing Settings transaction.

**Physical monitor assignments:** `widgets.monitor_bindings` stores each numbered route's owning settings section as
`{monitor: <authoring number>, screen: <canonical CUSTOM display signature>}`. Settings owns this metadata in the same
transaction as the widget route; it survives generation replacement and process restart. Before legacy numeric routes
first admit a runtime, Settings binds them once to current screen identity (a unique saved CUSTOM home can identify an
already absent display). Unchanged assignments never learn a replacement identity from hotplug. Runtime, Arrange and
Settings route warnings consume the descriptor's effective route owner, including Media-following Visualizer. Absent
assigned displays admit no widget owner and no temporary geometry on a surviving screen. ALL remains explicit
multi-display intent; Visualizer ALL still has one owner. Explicit Settings selection, Arrange/Edit transfer, import and
layout reset/slot replay update or restore physical assignment at their existing mutation boundaries. Authored restore
entries retain optional `screen` with position/monitor so Reset can return to an absent original display. No new timer,
per-frame work, provider, layout store or topology owner is permitted.

Non-CUSTOM stacking and its bounded shrink search (5% bands, 1% refinement, the shared 40% whole-card floor, 10px
clearance): `Spec.md` -> Geometry / CUSTOM, the one owner.

`CustomLayoutSession` owns working geometry/state independent of QWidget. Geometry keys include display identity and
variant. Save/Cancel and layout slots preserve ordinary ON/OFF semantics without crossing capability activation. Clock
keeps behavior and geometry separate: `display_mode` plus per-display `display_mode_overrides` are visible Clock state,
while digital/analogue rects remain variant geometry. A numbered slot must round-trip both layers and restore mode state
before the widgets are built from it; an empty saved override map clears later overrides rather than inheriting them.
Legacy slots that never recorded overrides replay their saved shared baseline. A slot's stored map is values only: its
picture is a file beside the settings (`layout_slots/`), found by the fingerprint of the stored layout, and no route
that carries settings away (export, backup, snapshot) may carry it. A number key's first press shows and never writes a
setting. Cross-display transfer has one live retained pixel owner and preserves logical runtime/model identity.

Visualizer geometry separation reuses this same variant-key architecture, but **mechanics and persisted pose identity
are separate descriptor facts**. `geometry_kind` selects interaction/renderer mechanics (`planar` or `freeform_3d`);
`layout_profile` selects the canonical CUSTOM variant slot. Current framed modes deliberately share `planar`, including
framed 3D modes whose internal camera remains mode-owned. Only frameless/freeform 3D stages use distinct profiles today:
Extruded Spectrum uses `3d:extruded_spectrum` and Sphere uses `3d:sphere`. Those strings are compatibility-group IDs,
not camera state and not a requirement that every freeform mode have a unique slot: future freeform modes may
deliberately share a profile only when their authored stage geometry is genuinely compatible. The system still has one
Visualizer widget, one `custom_layout` root and one CUSTOM transaction owner. No per-mode X/Y settings, parallel 3D map
or second geometry service is admitted.

Legacy Visualizer `default` and `freeform_3d` variants are interpretation-only input. Only the explicitly
authored/current claimant may promote one ambiguous legacy record into its canonical profile; sibling 3D modes never
clone it. A same-profile mode switch leaves the committed rectangle/viewport untouched and performs no sibling-profile
lookup or copy; framed 2D and framed 3D modes therefore remain on the exact same `planar` geometry during hot-swap. A
missing target profile starts from its authored baseline rather than borrowing the outgoing pose. A true cross-profile
hot-swap resolves the target profile only at the event-bound hidden activation seam after logical production is stopped.
One unread outgoing render snapshot is discarded there; CUSTOM Save may rebase only the one unread newest logical
snapshot onto the exact presentation being promoted. These two explicit transaction operations prevent false
one-publication `viz_geometry_mismatches` without weakening the bridge's normal stale-presentation rejection. A full
Edit transaction keeps its source profile identity until it finishes; a direct gesture commits through its existing Save
boundary before target-profile activation begins.

**View pose and artistic presets are separate from layout geometry.** Descriptor `view_orbit_settings` and optional
`scene_transform_settings` identify canonical mode-specific view settings. Sphere and Extruded Spectrum declare
turn/tilt; every framed mode (Neon Lake, Extruded Bubble, Waveform Ribbon, Concrete Rain) additionally declares internal
scene scale and pan X/Y. All five view keys persist through the existing view owner and are excluded from curated art
presets and Custom art snapshots. View gestures do not select Custom art; art application cannot overwrite the view.
Material and response remain artistic settings. A visible 3D pose combines the active `layout_profile` (stage
position/size/viewport) with its mode's presentation view state. Neither authority may infer or overwrite the other. See
the [Visualizer Reference](Reference/Visualizer_Reference.md#16-3d-scene-foundation-optional-for-modes).

**Sphere and Extruded Spectrum fullscreen composition.** Both use the existing expanded display, wallpaper, reflection
and return-placement owners. Their fullscreen composition is automatically sized and horizontally centered in the
assigned viewport; ordinary card geometry and persisted settings are not rewritten. Sphere stays vertically centered
with isotropic scale with headroom for the core voxel shell at maximum whole-body pulse, voxel variation and
perspective. Detached fragments, travelling particles and shadows may extend beyond that core-body fit. Extruded
Spectrum centers the projected maximum bar volume using the current orbit and viewport aspect, then uniformly enlarges
that fit as requested. With floor reflection enabled, the projected ground is placed below viewport center to prioritize
the bars; reflections and the theoretical maximum scene can extend past the viewport and be clipped. That composition is
stable between view/geometry changes and never follows instantaneous audio; the ordinary Allow Overflow size policy does
not defeat fullscreen composition. Existing turn/tilt orbit stays available. The expanded card cannot be repositioned or
resized in Fullscreen Edit; these modes do not acquire internal pan/position controls. Collapsing restores ordinary
presentation through the existing owner while retaining the existing view-pose persistence rules.

Freeform-3D Edit framing shows multiple derivative views of that same one geometry owner. The persisted CUSTOM rectangle
is the stage/viewport; the renderer-derived content envelope remains the honest projected footprint/hit cue; and a
projected **3D cage** may expose eight read-only renderer-consistent vertices, twelve wireframe edges and a
north/far-face marker. The cage and `N` are paint only. They never persist, snap, collide, fit, move, resize or become a
projection/geometry authority. Extruded derives its cage from the same production projection/fit used by its renderer;
Shockwave mirrors its production camera projection; Sphere uses its renderer's stage/perspective convention.
Conservative renderer reach remains allocation/visibility evidence only. Descriptor-owned orbit admission is separate
from footprint visibility, so empty scenes and framed modes, whose card is their frame, expose the Orbit glyph without
fabricated content geometry (`engine/visualizer_edit_frame.py`). CUSTOM's native pointer block remains binding. The
glyph's drag uses the existing view resolver; the card rectangle, viewport and CUSTOM geometry never change from it or
from a pan. What either moves is a view and no layout: it is stored when the button is let go, and Edit's Cancel and
undo leave it (`tests/test_visualizer_edit_framed_camera.py`). **The picture follows the pointer (operator, 29 Dec 2026:
"Drag right, the picture goes right; same for Alt and the Studio"; Alt's own gestures went on 2 Jan 2027).** Held-right
and the Studio viewport pan through one owner, `widgets/spotify_visualizer/scene_pan.py`: at the press `take_hold` works
out how far away the thing under the pointer is, and each step (`carried`, by `scene_pan_delta`) moves the view so that
it stays under the pointer, 300 pixels for 300 in width and height alike, in every card and however the content is
turned. The distance is the scene's own where its camera's spec can say (`sight_hook`: Neon Lake's land and water,
Extruded Bubble's water surface and shelf as far as the water lets one see them, Concrete Rain's road), else that of the
point one turns about, and is held within bounds. In a scene that goes on (`open_world`: Extruded Bubble) the drag moves
the stored Camera Position, which only the eye's own bounds end; Pan X and Y keep what is stored. Neon Lake and Concrete
Rain move Pan X and Y inside their ends. Waveform Ribbon's camera keeps looking at the middle, so there a drag is a
share of the card. Every step starts from where the view stands: at an end the way back answers at once, and what the
ground stopped is not counted. **Its ends:** Extruded Bubble's eye may stand 15 to each side and 5 up and down of the
world's middle (`bound_eye`, never through the ground); at zoom 1 Neon Lake's Pan goes 1.0 of the card to each side, or
until the eye meets the ground, Concrete Rain's 0.1 (`concrete_rain_camera.PAN_LIMIT`), Waveform Ribbon's 0.35
(`scene_pan_envelope`); Sphere, Extruded Spectrum and the flat modes have no pan. **Held-right pan.** Over a pan-capable
card (interaction or Ctrl mode, or Edit, which takes input without either; not exiting, no menu open, view orbit
admitted, and the mode declares `scene_transform_settings`; the expanded card is the whole display), a plain right press
opens nothing and arms a pending pan in `QuickDisplayWindow`'s one pending -> capture machine (its gesture kind
`'pan'`). Travel past the system drag distance while held promotes it through the same capture owner and cursor fade as
the orbit, takes hold of what lay under the press (`VisualizerView.start_pan`, `engine/visualizer_view.py`) and pans by
the one pan rule above; its release, focus loss, mode edge, input close, display loss, or Edit's opening or end ends it
through the live view pose's existing save. A release without that travel opens the retained menu at the release point
through the one `context_menu_requested` route, so `context_menu_active` never becomes true for a pan. Every other right
press (another widget, the wallpaper, with Alt or Shift held, a mode that cannot pan, outside interaction/Ctrl and Edit)
takes the unchanged press path (measured: press-to-menu on that path 300-308 us without the pan, 311-314 us with it,
run-to-run noise 300-426). No timer or hold delay. Plain CUSTOM geometry controls retain their ordinary behavior. Its
fixed card rectangle owns selection; the projected internal guide is clipped derivative paint. See [Neon
Lake](Reference/Neon_Lake_Basin.md). Wheel input preserves signed movement on either Qt axis; zero movement is a no-op.
Geometry/settings/orbit edges refresh framing; ordinary audio and closed/deselected Edit add no continuing projection
work. Persisted stage handle paint stays secondary until hovered or dragged. Healthy Edit Save transfers ordinary
family/binding/service retirement records to that target without reconstruction, reinjection or provider restart. Clock
variant/action context follows the receiving display owner. A geometry display crossing alone never requires generation
replacement; the proven-corruption repair boundary remains explicit.

CUSTOM layout admission is global. As soon as any effective family route is `Custom`, or the live Edit Layout
transaction starts, generic authored stacking and the stronger ordinary Media/Visualizer adjacency owner are dormant for
the whole retained layout. A layout slot's load derives the mode from the slot while the old cards are faded out
(`engine/layout_load.py`). No CUSTOM family participates as a movable card *or* obstacle because the planner is not
invoked at all in that mode. Live Edit captures existing visible rectangles without resetting their stacked/adjacent
positions. Adjacency is restored only
after returning to a globally non-CUSTOM generation/session. This switch is event-bound and must never gain a recurring
timer, polling loop, render callback, or worker.

CUSTOM wheel resize remains free uniform scaling: it may publish the same nearby peer-alignment guides as drag resize,
but it must never apply the guide resolver's suggested snap scale. Authored peer/centre/safe-gutter guide strokes are
one pixel thicker than their former baseline; the generic edit grid remains 1 px.

The selected child editor retains one vertical and one horizontal snap-guide QQuickItem for the active parent. Pointer
samples update their bindable position, semantic style and visible state only when the values change; they never rebuild
an array-model Repeater or a new guide delegate. Guide hiding preserves the last coordinate but not visibility, so a new
gesture paints its new coordinate before reveal. Both guides are transient Edit-only chrome: the ordinary render path,
geometry/persistence owner and snap/collision decision logic are unchanged. The outer peer/centre guide channel is
separate and keeps its existing per-value publication guard.

Ordinary uniform CUSTOM scale is absolute against stable authored/preferred geometry with a shared 40% floor;
re-entering CUSTOM must not compound shrink. New ordinary cards default to the `ordinary_uniform` descriptor mode and
whole-card scaling remains the stable outer transform even for families that additionally opt into shared side-axis
`content_extent`. Every current resizable ordinary non-Clock family uses admitted content-extent reflow: Weather,
Media, Reddit/Reddit2, Gmail, Achievement Pulse, Abandonment Issues, Friend Pulse, System Stats and every FEEDS card.
Dense authored families may resolve their side-axis logical floor against the live authored reference once at edit
admission so working/persisted geometry cannot become smaller than the canvas QML actually renders. Clock alone retains
variant-aware per-value sizing. Older current-format per-value payloads are inert for normalized families, and genuine
product Settings remain authoritative. Media's preferred width may include a scene-local accessory extent; that extent
scales as part of the same authored root while horizontal content extent reflows only the card lane, so external app
volume does not become a second geometry owner. Gmail model width is already outer width; its row-derived preferred
height alone receives shell inset. Weather may reveal its retained five-day forecast only when a CUSTOM vertical content
extent has enough room for the compact card plus the extra section; the provider supplies those rows through the
existing request/cadence rather than a second fetch owner. Visualizer is intentionally separate: `uniform_visual_scale`
and `viewport_extent` remain independent intents.

### Edit-mode hit targeting and semantic timestamp rails

The shared edit parent MouseArea covers its entire parent footprint; only explicit higher-z chrome owns a restricted hit
target. An entire top-strip exclusion is not a close-button collision solution. The child-alignment flip glyph may have
a larger invisible event target than its painted disc, but both must route through the same child flip method, above the
child move/resize target, without introducing a second alignment or geometry authority. Locked child handles must not
disable selection of their parent.

Reddit/Reddit2 flipped rows use a single bounded trailing age rail, with title before age value before AGO and explicit
compact gaps; title text elides before reaching that rail. Timestamp X must not depend on a headline's intrinsic width.
Real QQuickWindow pointer-delivery and real retained-item geometry tests are required to assert these behaviours; green
source-string checks alone cannot establish them.

### CUSTOM semantic repeated-list columns

The existing CUSTOM layout `size_payload` may contain one `column_rails` list for Reddit/Reddit2 (`age`, `ago`, `title`)
or Gmail (`timestamp`, `sender`, `subject`). It is accepted only as an exact three-item permutation of that family's
stable IDs. Missing/invalid data falls back to the normal header-flip order; it cannot mutate saved user content during
hydration. One release in selected/unlocked Edit commits a whole-list swap as one Undo action. The model emits a
dedicated column-order change event so an unrelated child geometry sample never rebinds every repeated-row column.
Retained per-row items use the same order, preserve their identity, and never become independent position owners. Normal
render has no edit-rail descriptor scan.

### 3D Visualizer geometry vs pose vs preset ownership

A new Visualizer mode declares `geometry_kind` (only shared Edit/Arrange mechanics), `layout_profile` (compatible
authored CUSTOM stage slot), and optionally `view_orbit_settings` plus `scene_transform_settings` (canonical persistent
*mode* view keys) in the existing lazy mode descriptor. The canonical live mode section persists view keys. No Custom
layout entry or preset owns view keys. Adding another freeform-3D mode is descriptor metadata plus its mode's
renderer/projection contract, not a second geometry store or duplicate Settings UI.

On mode hot-swap, resolve the target stage while hidden. Never borrow an outgoing mode's rectangle or per-mode camera.
Save/Cancel and display transfer persist only the current active layout-profile stage and preserve every dormant
sibling. Arrange must use the same descriptor lookup. In active Edit, cross-profile mode changes are refused until the
transaction closes.

The world-space, read-only 3D cage is derived from each renderer's projected stage/geometry and must never become
snapping, collision, persistence or fit authority. North is the projected world -Z face, with the white/black-outlined
vector N formed inside the same projected face quad (including its tilt and perspective). No continuous sampling/audio
observer or per-cage renderer is admitted.

### Diagnostic screenshot and Edit glyph gate

- A diagnostic screenshot is a **single explicit operator key edge** (`\`) in Python source or the exact dedicated
  diagnostic executable only. The standard frozen executable must not register a screenshot action, hook render/frame
  callbacks, create a screenshot worker at idle or write captures. One-off QScreen grabs may return QPixmap at the Qt
  boundary; convert to an owned QImage immediately, then perform PNG encoding away from the GUI thread. `captures/` is
  ignored and excluded from distributed source payloads. Verify the GPU's scene pixels on Windows instead of
  assuming a successful PNG is correct.
- **Ctrl+\\** (operator, 18 Dec) saves the **whole display** the focused SRPSS window is on, uncropped, under the same
  gate (`capture_allowed`) and the same one-at-a-time lock and detached writer (`rendering/quick/diagnostic_capture.py`
  `capture_whole_screen`): from a saver display through its input controller, from Settings through a window shortcut
  (`attach_screen_capture_shortcut`, holding its dialog weakly) that a frozen release never installs, and from the
  Studio through its shell's key handler (`StudioBridge.captureScreen`, asked only where `screenCaptureAllowed`). Ctrl
  with Alt (AltGr layouts) stays the widget capture. `\` alone still crops to the hovered widget. Tests:
  `tests/test_r38_capture_native.py`.
- Glyph visibility is subject to **Interaction Mode or Ctrl-held admission**, never the ordinary exit-click path. Hover
  is event-driven and independent of Widget Glow on Hover/Jedi Mode. Every Edit-only glyph must eventually dispatch via
  the existing CustomLayoutSession and model, with one identity/generation, entry acknowledgment and fail-closed
  cancellation. Never duplicate Edit/session/geometry owner, use fake clicks, show the Edit Hide Controls wedge outside
  Edit, or install timers/polling.

## Additional binding safeguards by subject
These requirements belong to this subsystem. They are not a second global guardrail or a work queue.

### Qt deferred deletion and callback release

**Release callbacks before deferred deletion.** A timer's callback usually holds its Qt parent (the owner) strongly. If
`deleteLater()` leaves that release to the deferred delete, the owner's last reference can drop *inside the timer's own
C++ destructor*; the owner's destructor then deletes the half-destroyed child again (a native abort in the next nested
event loop). `ThreadManager.single_shot` (`_finish`) and `schedule_recurring` timers (`_GapTrackedTimer.deleteLater`)
release their payload synchronously before queuing deletion; any new timer/callback owner must do the same.

### Shared system audio endpoint dormancy

**System-audio dormancy.** The retired `core/media/system_mute.py` process-global poller must not return. Current
endpoint ownership is the event-driven shared Core Audio source in `core/media/audio_shared_source.py`, leased by
admitted consumers such as Media system-mute UI and the optional `system_audio_osd`. Keep one GUI-apartment callback
owner across overlapping generations; when the final live consumer retires, unregister/release it on the owning
apartment. Do not create per-display endpoint registrations, a background poll, or keep the endpoint alive merely
because Settings/registry metadata is imported. Keyboard volume/mute actions remain action ingress and do not justify an
always-live presentation consumer. Obtain COM interfaces with `QueryInterface`, never `ctypes.cast`: cast shares the raw
pointer without `AddRef` and ties the source into a ctypes reference cycle, so retiring the endpoint freed it and a
later garbage collection released it again (native access violation during runtime replacement, found 2026-09-23).

The Bubble equal-area response correction and what it does not authorize:
`Docs/Guardrails/Visualizer_Presentation.md` section 14 (R-69), the one owner.
