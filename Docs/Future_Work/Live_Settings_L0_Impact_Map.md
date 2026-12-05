# Live Settings L0: Impact Map (static half)

Status: static reading only. No runs, measurements or builds. Every claim carries `file:line`. Where I did not verify a consumer the row says "unknown". Paths are relative to the repo root.

## 1. What happens today when Settings opens and closes

### 1.1 RUN (the saver) and Dashboard and Diagnostic

Dashboard and Diagnostic use the same request path as RUN. Dashboard is chosen by entry point (`core/dashboard.py:9-23`), and it forces Interaction Mode on (`core/dashboard.py:26-38`). Diagnostic is the same binary, chosen by artifact name (`core/build_profile.py:65-91`). It changes only diagnostic breadcrumbs (`engine/engine_handlers.py:50-57`, `ui/settings_dialog.py:61-68`) and the browser-open policy (`engine/display_manager.py:4204-4240`, `:4644`). It does not change the Settings route.

Entry points that request Settings:
- Tray: `main.py:786-790` calls `engine._on_settings_requested`.
- Context menu "settings": emits `settings_requested` (`engine/display_manager.py:1874-1880`).
- A widget's settings target: `_open_settings_target` (`engine/display_manager.py:4178-4194`).
- The engine connects the signals at `engine/screensaver_engine.py:1154-1158`; the handler is at `:2386-2395`.

Call chain, request to rebuild (all `engine/engine_handlers.py` unless noted):

| Step | What | Line |
|---|---|---|
| 1 | `request_settings_requested` de-duplicates, builds a `SettingsRequestIntent` (generation, `id(manager)`, target), defers with `ThreadManager.single_shot(0, ...)` | 188, 250 |
| 2 | `_admit_settings_requested` revalidates identity, calls `on_settings_requested` | 256, 297 |
| 3 | `on_settings_requested` opens the lifecycle window, sets `_settings_dialog_active`, cancels a CUSTOM edit session, wakes media (`wake_media_runtime`) | 299, 315-333 |
| 4 | `engine.stop(exit_app=False, reason="settings")` | 355 |
| 5 | `continue_after_runtime_destruction(... _open_settings_after_runtime_destroyed)`. A teardown failure is fatal (`_exit_after_lifecycle_failure`) | 384, 395 |
| 6 | `_open_settings_after_runtime_destroyed` admits lease `settings-dialog:<gen>:<ns>`, creates `AnimationManager(owner="settings:dialog")`, constructs `SettingsDialog`, sets `WA_DeleteOnClose`, builds a `RuntimeDestructionBarrier` over dialog, children and animations | 424, 451-530 |
| 7 | `dialog.exec()` (modal). A `studio:` target opens Studio through a single-shot (`open_initial_studio`) | 542, 554 |
| 8 | After exec: animation cleanup, dialog close and `deleteLater`, `_retire_settings_service_leases`, `cancel_scheduled_single_shots`, barrier sealed | 577-650 |
| 9 | `_restart_after_settings_dialog_destroyed`: clears the active flag, sets `_image_sources_waiting_for_display`, suppresses pointer input 700 ms | 661-692 |
| 10 | `_construct_and_start_replacement_runtime(event="settings")`: `collect_retired_generations`, arms the replacement watchdog, `engine._initialize_display()`, `_setup_rotation_timer`, `engine.start`, ends the engine-worker reload hold | 715-787 |

What `engine.stop` destroys (`engine/engine_lifecycle.py`):
- `stop` (:553): clears the pending CUSTOM intent (:575), thaws the GC freeze (:632-635), advances the runtime generation (:648), stops the rotation timer (:673), holds the engine worker for reload (:682), calls `teardown_display_runtime` (:686), clears the Reddit helper ticket on Windows (:697-702), then finalizes to STOPPED (:512-517, :725).
- `teardown_display_runtime` (:98): closes the refresh gate (:115), stops RSS (:122-128), creates the "replacement" barrier (:168), disconnects monitor detection and `quiesce_all` (:199-205), cancels generation single-shots and queued UI callbacks (:221, :234), retires the generation's service leases (:249), `manager.cleanup()` (:265), `retire_runtime` (:284), sets `display_manager = None` and `_display_initialized = False` (:290-292).

What survives: application services (only the generation's leases retire, :331-343), beat engine, usage sampler, display-power source, process supervisor, ThreadManager, image queue and cache, the settings manager. The Visualizer engine worker is held across the reload (:67-92). `retire_terminal_resources` (:346) runs only on an exiting stop.

Where the decision lives: it is one fixed path. No code decides "which changes need the rebuild"; every Settings open is a full stop, modal dialog and replacement.

The dialog's own close (`ui/settings_dialog.py:1781-1877`): saves geometry, flushes built tabs' pending changes, `settings.flush(timeout=2.0)`. Tabs write live to the store while the dialog is open, so there is no Cancel and no journal today.

Related paths:
- CUSTOM layout edit is also a full rebuild: `on_custom_layout_reload_requested` (:793), `_admit_custom_layout_reload` (:870), `engine.stop(reason="custom_edit")` (:914), `_restart_after_custom_runtime_destroyed` (:943), which calls `settings_manager.load()` (:955) then the replacement (:962).
- `on_sources_changed` (:970): while the dialog is active or the engine is STOPPED it only sets `_sources_changed_during_settings` (:986-991); otherwise it clears prefetch and cache and reinitializes sources (:1007-1022).
- RUN-launch onboarding (`main.py:542-575`) shows a modal `dialog.exec()` before RUN starts; no engine runtime exists then.

### 1.2 CONFIG

`run_config_session` (`main.py:863-896`) builds a `SettingsManager`, `AnimationManager(owner="settings:config")` and `SettingsDialog`, calls `dialog.show()` and `app.exec()`. No display runtime exists, so nothing is torn down. "Finish & Run" returns `run_requested` and main switches to RUN (`main.py:1219-1241`).

## 2. Impact map

Rungs: A already live; B live with scoped re-read; C capability retire/re-admit; D needs a fade; E rebuild/restart.

Read-time facts used by most rows:
- `DisplayManager.initialize_displays` takes `_widgets_config_snapshot = get_widgets_map()` and `_shadow_values_snapshot` once per generation (`engine/display_manager.py:3259-3262`; def :3218).
- `_create_display_for_screen` (:4665) passes the snapshot to `display.bind_families` (:4697), then `apply_quick_committed_payloads` (:4728), `_configure_quick_auxiliary` (:4732), `_refresh_quick_context_menu` (:4733).
- `bind_families` is one-shot and raises on a second call (`engine/display_presenter.py:187-274`, global stacking and custom-layout flags read at :216-227).
- `OrdinaryFamilyPresentationBinder.bind` runs once per generation (`family_binder.py:277-380`). `retire_widget` (:243-275) is a mid-generation retire used by CUSTOM disable (`display_presenter.py:452-498`).
- `_configure_quick_auxiliary` (`display_manager.py:1579-1668`) reads once per generation (its comment calls it an owner-time projection, not a poll).

| Section | Owner / consumer | How it reads | Rung today | Notes |
|---|---|---|---|---|
| accessibility (dimming, pixel_shift) | `_configure_quick_auxiliary` | once per generation (:1579-1668) | E | Rung it could take: unknown, not traced to the owner objects. |
| cache (4 keys) | engine / image queue | unknown | unknown | Not traced. |
| display.mode | `_on_settings_changed` calls `_update_display_mode` | on a change notice (`screensaver_engine.py:2457`) | A | Notice handler exists. Effect on running displays not verified. |
| display.hw_accel | `display_manager.py:1703`, `engine_handlers.py:121` | on demand | unknown | Backend choice belongs to display creation; likely E. Not verified. |
| display.render_backend_mode | `core/settings/render_backend.py:19` (key owner) | unknown | unknown | Consumer not traced. |
| display.resample_filter, sharpen_downscale, same_image_all_monitors | `engine/image_pipeline.py:375-384, 463` | read from the settings object at pipeline setup; re-read cadence not verified | unknown | |
| display.show_on_monitors, monitor_bindings | `display_manager.py:927`, `display_selection.py:7-8` | at display creation | E (set membership changes the display set) | Not traced past creation. |
| display (other keys, incl. gl_*) | unknown | unknown | unknown | |
| input (10 keys: halo_shape, InputSettings, interaction_mode) | `_configure_quick_auxiliary` | once per generation | E | Dashboard forces interaction_mode (`core/dashboard.py:36-38`). |
| queue.shuffle | `_on_settings_changed` calls `_update_shuffle_mode` | on a change notice | A | |
| queue (other) | unknown | unknown | unknown | |
| scene3d (6) | `ui/tabs/scene3d_tab.py:112-123` reloads the tab only; runtime consumer via `core/settings/scene3d_quality.py` not traced | unknown | unknown | |
| sources (12) | `_on_sources_changed` (`engine_handlers.py:970`) | on a change notice, deferred while Settings is open | A when closed; defers to rebuild while open | While the dialog is open the display is gone, so the deferral is the only path used today. |
| timing.interval | `_update_rotation_interval` | on a change notice | A | |
| transitions (32) | `display_manager.py:1679, :1891` read on demand; `rendering/quick/transitions/*` not traced | per use (on demand) | likely A | Not verified in the resolvers. |
| ui (7) | unknown | unknown | unknown | |
| widget_theme (3) | palette and material in `_configure_quick_auxiliary` | once per generation | E | |
| workers (2) | engine worker; held across reload (`engine_lifecycle.py:67-92`) | unknown | unknown | |
| widgets.spotify_visualizer (721 keys) | `VisualizerRuntimeController` (`widgets/spotify_visualizer/runtime_controller.py:58`), `settings_model` property deep-copied (:270-278); admitted by `_admit_quick_visualizer` (`display_manager.py:3498`) | snapshot at construction; mode and preset by activation | see split below | |
| - mode and preset (`mode`, `preset*`, `mode_activation`) | `request_mode_change` / `request_preset_change` (`quick_display_visualizer_owner.py:1983, 2007`, `_request_visualizer_activation` :2031), called at `display_manager.py:1985-2080, 2108-2175` | on request | A (retained crossfade) | |
| - camera view | `_write_quick_visualizer_view` (:1364) | per-leaf notices | A | |
| - per-mode keys (waveform 141, extruded 139, shockwave 129, bubble 83, devcurve 73, spectrum 60, sphere 52, osc 17, oscilloscope 7, rainbow 2) | the active mode's renderer via the controller snapshot | unknown past the snapshot | unknown | Not traced. |
| - common and audio (`enabled`, `monitor`, `position`, `visualizers_enabled`, `fullscreen_overlays`, `expanded_display_requested`) | `refresh_expanded_display_style` (`display_manager.py:3794-3811`) for the expanded and overlay keys | on a change notice | A (fade-through) for those; others E | Retire is `retire` in `visualizer_host_binding.py:716`; construct :352. |
| widgets.clock, clock2, clock3 | family adapters via binder | once at `bind` | E | A per-display mode override writes with `emit_change=False` (`display_manager.py:4390`). |
| widgets.media, reddit, reddit2, gmail, weather, steam, steam_progress, system_stats, system_audio_osd, achievement_pulse, abandonment_issues, friend_pulse | family adapters via binder | once at `bind` (`family_binder.py:277-380`) | E | Per-family consumers beyond `bind` not traced. Application services (generation leases) hold some state across a generation. |
| widgets.feeds, feeds_custom_1..4, feeds_news_* (10 sections) | not traced (consumer likely the RSS or news adapter) | unknown | unknown | |
| widgets.shadows | `_shadow_values_snapshot` | once (`display_manager.py:3259-3262`) | E | |
| widgets.global | binder and presenter | once (`display_presenter.py:216-227`) | E | |
| widgets.family_activation | `is_family_effective` in `bind`; `SettingsDialog` also watches it (`settings_dialog.py:877-889`) | once at bind | E; the CUSTOM disable path (`retire_widget`) is a mid-generation retire | Closest existing capability retire. |
| widgets.custom_layout, custom_layout_restore, layout_slots, monitor_bindings | `CustomLayoutOwner` (`rendering/quick/custom_layout_owner.py:322-326, 540-563`); CUSTOM Save `_commit_quick_custom_layout_config_snapshot` (`display_manager.py:2544`) | on a change notice only with an active session | B/C for CUSTOM edits today; the commit still ends in a rebuild (`engine_handlers.py:793-962`) | `_commit_quick_visualizer_presence` (:2555) retires the Visualizer owner on a CUSTOM disable. |

Child line anchors in `core/settings/default_settings.py`: cache :12, display :13, input :24, queue :34, scene3d :35, sources :41, timing :55, transitions :56, ui :259, widget_theme :418, widgets :421 (abandonment_issues :421, achievement_pulse :462, clock :502, clock2 :529, clock3 :542, custom_layout :555, custom_layout_restore :556, family_activation :557, feeds :567, feeds_custom_1 :568, feeds_news_anime :652, friend_pulse :792, global :816, gmail :829, layout_slots :874, media :875, monitor_bindings :913, reddit :914, reddit2 :936, shadows :948, spotify_visualizer :959, steam :6094, steam_progress :6098, system_audio_osd :6119, system_stats :6136, weather :6162), workers :6183.

Not covered by this map (no `file:line` obtained): per-family adapter reads beyond `bind`, transitions resolvers, `cache`/`queue`/`workers` engine consumers, `ui.*`, `scene3d` runtime, Visualizer per-mode renderer reads, and the feeds sections.

## 3. Change notices today

Mechanics (`core/settings/settings_manager.py`):
- `settings_changed` Signal (:93). `set` (:1256) publishes nothing for an unchanged write (:1338-1340); a write to the `widgets` root publishes the whole published root (:1343).
- `change_set` (:1533) defers and orders notices. `_publish_store_change` (:1563) is synchronous, covers every manager sharing the store, and emits `settings_changed` (:1577). `set_many` at :1591.
- `on_changed` (:2079, `_change_handlers` :142) has no non-test callers.
- `notice_touches(notice_key, leaf_key)` is the leaf-reader helper (`core/settings/notice_keys.py:11`).

Listeners while the display runs:

| Listener | Filter | Work | Note |
|---|---|---|---|
| Engine bridge (`screensaver_engine.py:655-659`) | none | forwards every notice to `event_system.publish('settings.changed')` (synchronous) | Connected once in core init, not per generation. |
| `_on_settings_changed` (`screensaver_engine.py:2457`, subscribed :1520) | `startswith` chain | `timing.interval` rotation interval; `display.mode`; `queue.shuffle`; `sources*` (deferred while Settings is active); `widgets`, `widgets.spotify_visualizer`, `...fullscreen_overlays*` call `refresh_expanded_display_style` (`display_manager.py:3794-3811`) | The widgets branch is a no-op while the manager is None (during Settings). A whole-root `widgets` notice reaches it. |
| `CustomLayoutOwner` (`custom_layout_owner.py:322-326`, handler :540-563) | returns unless `key == "widgets"` and a session is active | reads the value or `get_widgets_map()` | Whole-root read, only with an active session. |

Listeners in the Settings UI only:
- `SettingsDialog._on_settings_capability_changed` (`ui/settings_dialog.py:1481`, handler :877-889): `notice_touches` for the opacity key and `widgets.family_activation.{media,visualizers}`.
- `ui/settings_wallpaper_seed.py:30-36`: filters `sources.rss_feeds`, `sources.wallpaper_pools*`.
- `ui/tabs/scene3d_tab.py:112-123`: reloads the tab on `scene3d*`.
- `ui/tabs/themes_tab.py:335, 360-364`: `notice_touches` for the borderless keys.
- `ui/tabs/transitions_tab.py:181-201`: reads the whole `transitions` root.

Whole-root or store-proportional work: the `widgets` root notice (full published root), `CustomLayoutOwner`'s `get_widgets_map()` during a session, and `transitions_tab`'s whole-root read. The `_widgets_config_snapshot` is a manager-held copy and is never refreshed after `initialize_displays` (`display_manager.py:3259-3262`).

## 4. Existing harnesses

| Harness | What it drives | Path exercised |
|---|---|---|
| `tests/test_s_hotkey_workflow.py` | :73 real engine, direct `engine.stop(exit_app=False)` (:100) and `continue_after_runtime_destruction` with restart (:123); :236-345 request deferral and coalescing with `on_settings_requested` monkeypatched; :348-390 a `_FakeDialog` with `exec` | Destroy path only |
| `tests/test_settings_roundtrip_retired_generations.py` | real `on_settings_requested`, real `SettingsDialog` with `exec` patched to return at once (:124), a cyclic fake DisplayManager, real `RuntimeGCPolicy`, three round trips (:25, :138-147) | Destroy path only |
| `tests/test_application_services.py:108-228, 319-338` | real `on_settings_requested`, fake DisplayManager, `SettingsDialog.exec` patched (:164); :319-338 teardown failure | Destroy path only |
| `tools/live_check_settings_roundtrip.py` | real `on_settings_requested` (:632), `SettingsDialog.exec` replaced by an invisible dwell (:586-594); records barriers, freeze/thaw, memory; fails on barrier timeout or missing re-freeze (:746-772) | Destroy path only |
| `tests/test_display_power.py:173-222, :343` | park and resume of the logical runtime (`set_logical_parked`) | A live park path, not a Settings path |
| `tests/test_studio_exit_single_transition.py`, `tests/test_studio_exit_repaint.py` | `ui/studio/presence.py` `WindowPresence` conceal (:354), reveal (:371), bring_forward (:442), used at `ui/studio/controller.py:1825, 2790, 2855`; first test builds a real `SettingsDialog` that is never shown; second uses a bare QDialog plus a source pin of `SettingsDialog._setup_window` | Conceal and reveal inside the `exec()` model only |
| Theme checks | No code: a search for `*theme_studio*` found no file | Nothing to run yet |

No harness runs a display and an open Settings surface at the same time.

## 5. Open questions for the lead

1. Should the map's "unknown" rows (cache, queue, workers, ui, scene3d runtime, feeds, Visualizer per-mode readers) be traced before L1, or only the ones a first slice touches?
2. Does a Visualizer per-mode key reach the renderer through the controller's deep-copied `settings_model` only, or is there a per-frame read I did not find?
3. Is the manager-held `_widgets_config_snapshot` meant to become the thing a live apply refreshes, or is it a boundary to be kept?
4. `bind_families` raises on a second call (`display_presenter.py:207`); is that guard part of the contract a live path must respect?
5. While the dialog is open the display manager is None, so `refresh_expanded_display_style` is a no-op there; is that the expected state for a modeless dialog?
6. The `widgets` root notice carries the whole published root; is that to stay or be narrowed before live consumers subscribe?
7. Does CONFIG count as a live-settings target at all, given it has no display runtime (`main.py:863-896`)?
8. Application services hold state across a generation by lease; which of them read widget settings (not traced)?
9. Is a per-display `emit_change=False` write (`display_manager.py:4390`) a pattern to keep, or a gap for notices?
10. Which Theme Studio checks are expected to exist at L0, given no code exists?
