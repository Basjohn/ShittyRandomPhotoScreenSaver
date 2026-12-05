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
| cache.max_items, max_memory_mb, max_concurrent | `_initialize_cache_prefetcher` (`screensaver_engine.py:945-971`, clamped); `max_concurrent` also at `image_pipeline.py:1144` when the prefetcher is built | once, when the queue/prefetcher is (re)built: `_initialize_image_sources` (:725-751) reuses an existing queue unless `_sources_changed_during_settings` (:727, :736) | E (next process start) normally; rebuilt only on a round trip that also changed sources | The engine and its queue/cache survive the Settings stop (`engine_lifecycle.py:331-343`). No notice listener. |
| cache.prefetch_ahead | `_prefetch_ahead` set in `_load_settings` (`screensaver_engine.py:716`), used at :1567 and `image_pipeline.py:2139-2150` | once, in `initialize()` (:559) | E (next process start) | `_load_settings` has no other caller (grep). |
| display.mode | `_on_settings_changed` calls `_update_display_mode` | on a change notice (`screensaver_engine.py:2457`) | A | Notice handler exists. Effect on running displays not verified. |
| display.hw_accel | `resolve_quick_transition_spec` (`rendering/quick/transitions/request_resolution.py:215-223`), context-menu state (`display_manager.py:1703`), cycle handler (`engine_handlers.py:121`) | per use (each transition batch / menu build), no notice | A | It only filters which transitions are available; it does not choose the graphics backend. |
| display.render_backend_mode, gl_depth_bits, gl_stencil_bits, prefer_triple_buffer | `configure_quick_graphics(from_setting=True)` (`rendering/quick/bootstrap.py:13, 427-442`) and `build_surface_format` (`rendering/gl_format.py:98-133`) | once per process, before `QApplication` exists | E (process restart) | The module doc says "a change applies at the next start" (`bootstrap.py:13-14`). A backend change cannot happen in a running process (`:26-27`). |
| display.resample_filter, sharpen_downscale | `_get_display_quality_settings` (`engine/image_pipeline.py:371-385`), called at :502, :580, :1650, :1965 | per use (each image processed), no notice | A | Takes effect on the next image processed. Prefetched images derive with the value read at their own time. |
| display.same_image_all_monitors | `image_pipeline.py:465, 566, 1587`; also `screensaver_engine.py:1091` at display init | per use (each image batch) | A | |
| display.mode | `_update_display_mode` sets `DisplayManager.display_mode` (`display_manager.py:5862-5870`); read per image by `snapshot_processing_descriptors` (:5917) | on a change notice, then per use | A | `set_display_mode` only sets the manager attribute and logs; it does not touch existing display units (:5862-5870). |
| display.show_on_monitors, monitor_bindings | `_allowed_screen_indices` (`display_manager.py:925-932`), `initialize_displays` skip (:3281); `core/settings/display_selection.py:7-8` | once per generation, at display creation | E (the display set is built per generation) | No notice handler. |
| input (10 keys: halo_shape, InputSettings, interaction_mode) | `_configure_quick_auxiliary` | once per generation | E | Dashboard forces interaction_mode (`core/dashboard.py:36-38`). |
| queue.shuffle | `_on_settings_changed` calls `_update_shuffle_mode` | on a change notice | A | |
| queue.history_size | `_build_image_queue` (`screensaver_engine.py:811-829`) | once, when the queue is built (same reuse rule as cache, :727) | E (next process start) normally | `queue.shuffle` is the only queue key with a notice. |
| scene3d.transitions_detail, scene3d.detail (transitions) | `resolve_quick_transition_spec` (`request_resolution.py:187-193`) via `resolve_scene3d_tier` (`core/settings/scene3d_quality.py:78`) | per use, at each transition batch resolve (`display_manager.py:4957, 5013`) | A | |
| scene3d.visualizers_detail, detail, `<mode>_detail` | `_visualizer_presentation_kwargs` (`display_manager.py:2180-2188`), handed to the activation as `scene3d_detail`; renderers read it as a parameter (e.g. `rendering/quick/visualizer/implementations/shockwave_grid.py:49`) | at each mode or preset activation only | A for a mode switched to later; the running mode keeps its value until the next activation | "Renderers never read Settings themselves" (`display_manager.py:2181-2182`). `scene3d_tab.py:112-123` only reloads the tab. |
| sources (12) | `_on_sources_changed` (`engine_handlers.py:970`) | on a change notice, deferred while Settings is open | A when closed; defers to rebuild while open | While the dialog is open the display is gone, so the deferral is the only path used today. |
| timing.interval | `_update_rotation_interval` | on a change notice | A | |
| transitions (32) | `resolve_quick_transition_spec` (`rendering/quick/transitions/request_resolution.py:156-229`: `settings_manager.get("transitions")` at :182) called from `_resolve_quick_transition_batch_spec` (`display_manager.py:4957`) and `prepare_next_transition` (:5013); per-transition parameters resolve from that spec (`parameter_resolution.py:412-459`) | per use: once per transition batch, plus a warm-up resolve for the next batch (:5001-5019); no notice | A | The warm-up resolve (:5013) reads the store ahead of the batch; whether the batch reuses that result or re-resolves (:4953, `_quick_transition_spec_resolved`) was not traced, so the delay of an edit is "at most the next one or two transitions". Also read at `display_manager.py:1679, 1891`, `engine_handlers.py:122, 163`, `screensaver_engine.py:145, 663` (cycle index synced once at core init). |
| ui (7) | read by the Settings dialog, Studio and onboarding only (`ui/settings_dialog.py:716-1702, 2563`, `core/settings/ui_bucket_state.py`, `ui/settings_theme_catalog.py:43`, `core/settings/surface_borders.py:13`); a grep of `engine`, `rendering`, `widgets` found no runtime reader | Settings window only | n/a (no display consumer) | One row, as agreed. |
| widget_theme (3) | palette and material in `_configure_quick_auxiliary` | once per generation | E | |
| workers.max_workers, workers.image.enabled | `_start_workers` (`screensaver_engine.py:1525-1580`) | once per process: from `initialize()` (:580) or when `_workers_waiting_for_display` (:1664-1665) | E (next process start) | Workers survive the Settings stop (`engine_lifecycle.py:331-343`; the engine worker is held, :67-92). No notice. |
| widgets.spotify_visualizer (721 keys) | `VisualizerRuntimeController` (`widgets/spotify_visualizer/runtime_controller.py:58`), `settings_model` property deep-copied (:270-278); admitted by `_admit_quick_visualizer` (`display_manager.py:3498`) | snapshot at construction; mode and preset by activation | see split below | |
| - mode and preset (`mode`, `preset*`, `mode_activation`) | `request_mode_change` / `request_preset_change` (`quick_display_visualizer_owner.py:1983, 2007`, `_request_visualizer_activation` :2031), called at `display_manager.py:1985-2080, 2108-2175` | on request | A (retained crossfade) | |
| - camera view | `_write_quick_visualizer_view` (:1364) | per-leaf notices | A | |
| - per-mode keys (waveform 141, extruded 139, shockwave 129, bubble 83, devcurve 73, spectrum 60, sphere 52, osc 17, oscilloscope 7, rainbow 2) | Each mode's renderer (`rendering/quick/visualizer/implementations/<mode>.py`) gets its values as activation parameters: `asdict(settings_model)` plus `scene3d_detail` (`display_manager.py:2063-2064, 2187-2188`), read by `parameter(parameters, key)`. The model itself is built from the store at activation: `SettingsManager.resolve_visualizer_mode_activation` (`settings_manager.py:1612-1637`, memoised per section content) | once per activation (mode or preset request), plus the construct-time read from `_widgets_config_snapshot` (`visualizer_host_binding.py:368-399`); the controller holds a deep copy (`runtime_controller.py:270-278`); no settings notice listener in `widgets/spotify_visualizer` (grep of `widgets`, `rendering`, `engine`, `core` found only the listeners in part 3) | An edit does not reach a running mode today. It reaches a mode when that mode is next activated by `request_mode_change` (target must differ from the current mode, `quick_display_visualizer_owner.py:2058-2065`), or after a rebuild | The owner's same-mode path `request_preset_change` accepts any model and fades (`:2007-2029, 2061-2062, 2079-2080`), but its only caller derives the target from the preset cycle (`display_manager.py:2126-2165`). Camera view keys are the exception: they are written to the store and into the manager's snapshot copy (`display_manager.py:1364-1388`). |
| - common and audio (`enabled`, `monitor`, `position`, `visualizers_enabled`, `fullscreen_overlays`, `expanded_display_requested`) | `refresh_expanded_display_style` (`display_manager.py:3794-3811`) for the expanded and overlay keys | on a change notice | A (fade-through) for those; others E | Retire is `retire` in `visualizer_host_binding.py:716`; construct :352. |
| widgets.clock, clock2, clock3 | `bind` builds the presentation config; `ClockPresentationModel.apply_config` (`rendering/quick/widgets/clock.py:668`) is called only from interaction paths (size payload :1152, display-mode toggle :1226, :1283) | once at `bind`; later changes only by user gesture on the clock itself | E | A per-display mode override writes with `emit_change=False` (`display_manager.py:4290-4390`). |
| widgets.media, reddit, reddit2, gmail, weather, steam, steam_progress, system_stats, system_audio_osd, achievement_pulse, abandonment_issues, friend_pulse | `bind` (`family_binder.py:277-380`) builds each presentation config and, for families with a runtime service, `ensure_widget_service(widget_id, model, widgets_config)` (`family_binder.py:104`; builds from the snapshot, `rendering/widget_runtime_manager.py:157-212`; service specs in `rendering/widget_runtime_services.py`: reddit :134, weather :194, abandonment :298, achievement :342, friend_pulse :386, system_stats :453, media :528, gmail :583, media volume :631) | once at `bind`. The presentations define `apply_config(config, shadow_values)` (`media.py:1777`, `gmail.py:1197`, `reddit.py:1064`, `weather.py:991`), but a grep of `rendering`, `engine`, `widgets` found no caller of the presentation-level method; only the model-level `apply_config` calls inside them. Runtime services re-build only through `ensure_widget_service` (which retires the prior service first, :186-187); its only caller is `bind` | E | No family re-reads on a notice. `widgets/*_runtime.py` and the widget classes do not call the settings manager (grep of `widgets` for `settings_manager.get`, `get_widgets_map` found none). Application services: `APPLICATION_SERVICE_CATALOG` is empty (`core/application_services.py:64`; "Standard SRPSS declares none", `screensaver_engine.py:1020-1021`), so no application service reads widget settings today. |
| widgets.feeds (refresh_minutes) | `feeds_refresh_minutes` (`core/feeds/config.py:148-153`), used by `_build_feed_service` (`widget_runtime_services.py:241-263`) | once at `bind`, into the runtime config (`widgets/feed_runtime.py:37-41, 1196-1200`); the shared source state takes the minimum of its leases (:293-296) | E | One cadence for the whole Feeds family (`config.py:142-144`). |
| widgets.feeds_custom_1..4, feeds_news_world/us/politics/gaming/tech/anime (10 sections) | `feed_widget_config(widget_id, values)` (`core/feeds/config.py:162`), at `bind` (`family_binder.py:748`), `rendering/quick/widgets/feeds.py:291, 354` and the service build (`widget_runtime_services.py:256-263`); news categories in `core/feeds/news.py:62-67` | once at `bind` | E | Same rung as the other families. |
| widgets.shadows | `_shadow_values_snapshot` | once (`display_manager.py:3259-3262`) | E | |
| widgets.global | binder and presenter | once (`display_presenter.py:216-227`) | E | |
| widgets.family_activation | `is_family_effective` in `bind`; `SettingsDialog` also watches it (`settings_dialog.py:877-889`) | once at bind | E; the CUSTOM disable path (`retire_widget`) is a mid-generation retire | Closest existing capability retire. |
| widgets.custom_layout, custom_layout_restore, layout_slots, monitor_bindings | `CustomLayoutOwner` (`rendering/quick/custom_layout_owner.py:322-326, 540-563`); CUSTOM Save `_commit_quick_custom_layout_config_snapshot` (`display_manager.py:2544`) | on a change notice only with an active session | B/C for CUSTOM edits today; the commit still ends in a rebuild (`engine_handlers.py:793-962`) | `_commit_quick_visualizer_presence` (:2555) retires the Visualizer owner on a CUSTOM disable. |

Child line anchors in `core/settings/default_settings.py`: cache :12, display :13, input :24, queue :34, scene3d :35, sources :41, timing :55, transitions :56, ui :259, widget_theme :418, widgets :421 (abandonment_issues :421, achievement_pulse :462, clock :502, clock2 :529, clock3 :542, custom_layout :555, custom_layout_restore :556, family_activation :557, feeds :567, feeds_custom_1 :568, feeds_news_anime :652, friend_pulse :792, global :816, gmail :829, layout_slots :874, media :875, monitor_bindings :913, reddit :914, reddit2 :936, shadows :948, spotify_visualizer :959, steam :6094, steam_progress :6098, system_audio_osd :6119, system_stats :6136, weather :6162), workers :6183.

Still unknown, with the reason the code does not settle it:
- `accessibility` (dimming, pixel_shift) and `input`: the read site is known (`_configure_quick_auxiliary`), but the objects that consume the projection after it were not followed.
- `timing` keys other than `interval`: not traced.
- Transitions: whether a batch reuses the warm-up spec or re-resolves (`display_manager.py:4953-4965` against :5013) was not followed, so the exact delay of an edit is unknown.
- Visualizer common and audio keys other than expanded-display ones: they travel inside the activation `settings_model` (`runtime_controller.py:270-278`); the engine-worker side (`engine_worker_link.py:85, 958`) was not read, so whether the worker holds its own copy is unknown.
- Per-key behaviour inside each Visualizer mode renderer was grouped by mode, not read.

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

1. `cache.*`, `queue.history_size`, `cache.prefetch_ahead` and `workers.*` are read once per process, and the Settings round trip keeps the queue, cache and workers (`screensaver_engine.py:727`, `:1544`); is "applies at next start" the accepted behaviour for them today?
2. The Visualizer owner's same-mode activation (`quick_display_visualizer_owner.py:2007-2062`) accepts any settings model, but its only caller is the preset cycle; is that the seam a per-mode edit is meant to use?
3. Is the manager-held `_widgets_config_snapshot` meant to become the thing a live apply refreshes, or is it a boundary to be kept?
4. `bind_families` raises on a second call (`display_presenter.py:207`); is that guard part of the contract a live path must respect?
5. While the dialog is open the display manager is None, so `refresh_expanded_display_style` is a no-op there; is that the expected state for a modeless dialog?
6. The `widgets` root notice carries the whole published root; is that to stay or be narrowed before live consumers subscribe?
7. Does CONFIG count as a live-settings target at all, given it has no display runtime (`main.py:863-896`)?
8. `display.render_backend_mode`, `gl_depth_bits`, `gl_stencil_bits` and `prefer_triple_buffer` bind at process start before Qt exists (`bootstrap.py:13, 427-442`); are they outside live settings by definition?
9. Is a per-display `emit_change=False` write (`display_manager.py:4390`) a pattern to keep, or a gap for notices?
10. Which Theme Studio checks are expected to exist at L0, given no code exists?
