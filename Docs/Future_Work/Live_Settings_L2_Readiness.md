# Live Settings: baseline inventory and implemented rung contracts

## Summary

The record of how live Settings was built: what each stage (L2 to L7) does as built, its limits and its evidence. The
work is finished, but current rules still live here, and Contracts, Spec and the code cite them. The opening inventory
is history from before the build; the "as built" sections are the part that counts. It will be cut once those rules have
moved to their owners, which is a box in Hygiene.

## Index

- [Scope and status](#scope-and-status)
- [Current route inventory (6 Dec, source audit)](#current-route-inventory-6-dec-source-audit)
- [Interactive saver admission proof (6 Dec)](#interactive-saver-admission-proof-6-dec)
- [Retained stored geometry boundary (6 Dec)](#retained-stored-geometry-boundary-6-dec)
- [Current fade ownership and Widget theme boundary (6 Dec)](#current-fade-ownership-and-widget-theme-boundary-6-dec)
- [1. Historical dialog semantics](#1-historical-dialog-semantics)
- [2. Appearance keys, consumers, read time, existing live
  entries](#2-appearance-keys-consumers-read-time-existing-live-entries)
- [3. Smallest owner-scoped apply per group with no live
  entry](#3-smallest-owner-scoped-apply-per-group-with-no-live-entry)
- [4. The parked Visualizer](#4-the-parked-visualizer)
- [5. State outside the store touched by an appearance edit](#5-state-outside-the-store-touched-by-an-appearance-edit)
- [6. Studio from Settings today](#6-studio-from-settings-today)
- [7. What a revert journal needs from the store](#7-what-a-revert-journal-needs-from-the-store)
- [8. Defects and hazards seen (cited, not fixed)](#8-defects-and-hazards-seen-cited-not-fixed)
- [9. Settings Arrange: Apply to the store](#9-settings-arrange-apply-to-the-store)
- [10. Edit mode while a Settings session is open](#10-edit-mode-while-a-settings-session-is-open)
- [11. Dialogs Settings can open over the live generation](#11-dialogs-settings-can-open-over-the-live-generation)
- [Constraints that most shape L2](#constraints-that-most-shape-l2)
- [L2-e as built: Undo covers theme clicks and Arrange Apply](#l2-e-as-built-undo-covers-theme-clicks-and-arrange-apply)
- [L2-b as built](#l2-b-as-built)
- [L2-c as built](#l2-c-as-built)
- [L2-d as built](#l2-d-as-built)
- [L3-d as built](#l3-d-as-built)
- [L3-d audit (5 Dec)](#l3-d-audit-5-dec)
- [L3-b as built](#l3-b-as-built)
- [L3-b audit (6 Dec)](#l3-b-audit-6-dec)
- [L3-e as built](#l3-e-as-built)
- [L3-c as built](#l3-c-as-built)
- [L3-c audit (6 Dec)](#l3-c-audit-6-dec)
- [L3-a as built](#l3-a-as-built)
- [L3-g as built](#l3-g-as-built)
- [L7-a as built (7 Dec)](#l7-a-as-built-7-dec)
- [L7-c as built (7 Dec)](#l7-c-as-built-7-dec)
- [L7-b as built (7 Dec)](#l7-b-as-built-7-dec)
- [L7-d (7 Dec)](#l7-d-7-dec)
- [Settings window checks (7 Dec, offscreen)](#settings-window-checks-7-dec-offscreen)
- [Bounded native resource evidence](#bounded-native-resource-evidence)
- [Operator run review (6 Dec, 05:51:52–06:01:12)](#operator-run-review-6-dec-055152060112)
- [Viewport clipping evidence (6 Dec, 13:47:29–13:49:54)](#viewport-clipping-evidence-6-dec-134729134954)
- [Paused commit architecture assessment (6 Dec)](#paused-commit-architecture-assessment-6-dec)
- [Live settings plan boxes closed through 7 Dec (moved from Current_Plan.md, 7
  Dec)](#live-settings-plan-boxes-closed-through-7-dec-moved-from-current_planmd-7-dec)
  - [Live settings L4: fades and the explicit generation
    fallback](#live-settings-l4-fades-and-the-explicit-generation-fallback)
  - [Live settings L5: the Dashboard and the interactive
    saver](#live-settings-l5-the-dashboard-and-the-interactive-saver)
  - [Live settings L6: resource and resume checks](#live-settings-l6-resource-and-resume-checks)
  - [Remaining Settings interaction cases](#remaining-settings-interaction-cases)
  - [Closed 7 Dec without boxes of their own (the plan's step 7, item
    9)](#closed-7-dec-without-boxes-of-their-own-the-plans-step-7-item-9)

## Scope and status

Reading rule (6 Dec): the opening inventory is the historical pre-L2 baseline from 5 Dec; its line numbers and
"today"/PROVED labels are not current implementation claims. Later "as built" sections own the implemented rung
contracts and evidence limits. Records of rungs built before the exit's renewal (6 Dec) describe close stages the
renewal replaced; "L7-b as built" names what was retired. Use live source before carrying an inventory observation into
new work. `Current_Plan.md` owns remaining tasks; `Live_Settings_Transactional_Runtime_2026-11-23.md` is the target
design. This file is not a second live checklist.

## Current route inventory (6 Dec, source audit)

This table records source admission and nested-route ownership; it does not establish physical acceptance. Runtime
requests enter `engine.engine_handlers.request_settings_requested`, carrying generation and manager identity to a later
GUI turn.

| Route | Current owner and behavior | Remaining proof or gap |
|---|---|---|
| Dashboard RUN (`main_dashboard.py`, explicit `/s` or default) | `use_session_route` selects the asynchronous session when a manager and initialized display exist, on every desktop (16 Dec, R-291). Opening parks the Visualizer and keeps display windows. Close keeps supported changes or uses the existing labelled rebuild. | Every desktop name selects the session in focused tests. Physical desktop switching is not claimed. |
| Standard interactive `/s` (`main.py`) | Shares Dashboard's asynchronous session through the existing selector when the display is initialized, on every desktop (16 Dec). | Hidden focused tests prove shared queued admission, retained open/close and show failure; a private-desktop run proves open, PAUSED, close and the Visualizer's return on two displays (R-291). Native focus, physical desktop switching and frozen acceptance remain open. |
| Diagnostic (`main_diagnostic.py`) | Diagnostic build activation calls the standard entry point; source Settings profile detection recognizes Screensaver/Dashboard, not a separate Diagnostic settings profile. Ordinary diagnostic launch defaults to RUN. | Takes the same session as the standard saver (operator, 16 Dec; R-291); it has no profile of its own. |
| CONFIG `/c` | `main.run_config_session` constructs Settings without an engine/display generation and runs the application's event loop. Finish & Run deletes the dialog then enters RUN. | Verify session-only Revert visibility and store semantics without a runtime. |
| PREVIEW `/p <hwnd>` | `main.py` logs that preview is unimplemented and shows no window. | No Settings route exists to promote; preview implementation remains outside this work. |
| Missing-sources onboarding during RUN launch | `main._run_missing_sources_onboarding` opens Settings before the engine's normal launch; close returns to that launch. | Separate from a Settings session over an existing display generation. |
| Repeated or targeted request during a session | Both engine entries and reentrant `open_session` pass the target to `refocus_session`. The existing dialog navigates through its tab, capability and pending-draft gates. Unknown/disabled targets and Guided Setup refuse explicitly. An owned Studio is raised instead; a target request logs refusal until it closes. Unexpected failures log an error with session and target. | `test_settings_session_nested_routes_l5.py` proves delivery, refusal and preserved identities with real never-shown Settings. Queued-request generation/stop barriers remain unchanged. |
| Visualizer Studios | `open_mode_studio` owns one active `StudioController`; `WindowPresence` retains the originating Settings QWidget. Concealment starts on `_on_presented`; restoration follows surface retirement. Mode switching keeps Settings concealed. | `test_settings_session_studio_composition_l5.py` composes the real controller/presence/surface with the asynchronous session: three close paths and Studio-to-Studio retain the same OPEN session and parked runtime. First-frame signals and native calls are simulated; no pixel/focus acceptance is claimed. |
| Guided Setup / Quick Start / Arrange | Quick Start calls `run_guided_setup`; the wizard replaces the shell inside the same Settings dialog. Entry resolves the Layout Arrange draft and widget-route prompt first. `ArrangePage` owns explicit save. | `test_settings_session_editor_composition_l5.py` composes real runtime Edit cancellation, Layout Arrange Stay/Discard and the wizard's Arrange draft. Only one editor owns a draft; same session and runtime retained. Hidden two-display fixture, then one physical identity for Arrange inventory. |

The selector asks only for runtime readiness. `tests/test_settings_session_l1.py` drives the handler for every build
with Default, Winlogon and unknown desktop names; `tools/d1_run.py --private-desktop` drives the real saver there.
Neither establishes physical lock/unlock behavior.

## Interactive saver admission proof (6 Dec)

The existing selector now admits both ordinary interactive RUN entry points without a new session owner. Unready
runtimes stay excluded (so did Diagnostic builds and restricted desktops, until R-291 admitted them on 16 Dec). The
production-shaped admission matrix failed four cases before the correction; the final
L1/state-machine/legacy-driver/retired-generation batch passed 80 tests, and queued hotkey admission passed five. The
exec-only legacy driver refuses admitted sessions before installing patches or requesting Settings, reports an
actionable `--settings-session` refusal and never activates Diagnostic implicitly. Legacy fixtures explicitly select
Diagnostic. Hidden tests establish control flow and retained ownership, not native focus or frozen acceptance.

## Retained stored geometry boundary (6 Dec)

Arrange persists through `rendering/custom_layout_commit.py`; the settings journal receives exact section changes,
not an unrestricted `widgets` root admission. The close-time GEOMETRY group covers the canonical custom-layout
map, descriptor-owned position/monitor/margin leaves and per-instance monitor bindings. Restore metadata is dialog-only.
Unknown roots and section leaves remain refused. Geometry stays held while Settings is open and commits once at close.

`DisplayManager.apply_live_geometry` reconciles changed display assignments through the existing family admission owner,
hydrates canonical CUSTOM payloads and refreshes the existing presenter geometry bindings. This preserves size
subscriptions and reuses the authored stacking owner. Removing a prior CUSTOM entry restores its authored payload,
including Clock font, through canonical projection. Unavailable routes retire only affected owners and return through
existing local admission, including post-unpark Visualizer completion. The Visualizer uses its committed-profile
resolver and existing route/transfer owner, retaining its controller and engine for ordinary geometry. No new layout
owner, observer, timer or native implementation is introduced. A named owner refusal uses the existing logged recovery;
geometry alone is not a rebuild justification.

The real Arrange Apply regression rebuilt before this change. The final focused geometry/classifier/live-edit/manager
batch passed 121 tests. The auditor reviewed the completed slice and its two reproduced corrections (CUSTOM reset font
and unavailable Visualizer re-admission) with no remaining must-fix finding. Hidden regression coverage is in
`tests/test_settings_live_arrange_geometry.py`. Physical topology/hotplug,
real display transfer pixels and native focus remain distinct acceptance gates in Current_Plan.

## Current fade ownership and Widget theme boundary (6 Dec)

| Region | Existing owner | Settings boundary |
|---|---|---|
| Visualizer body / mode | `QuickDisplayVisualizerOwner` mode-transition clock | Mode/look activation already fades out, commits and fades in. Keep that single transaction; parked edits wait for close. |
| Ordinary widget lanes under Expanded Visualizer | Scene controller `set_ordinary_widgets_covered` and ordinary host | Takeover-only transient cover, including presentation suspension. It excludes OSD and the Visualizer card; it is not a general theme commit gate. |
| Individual widget / generation reveal | Host `fadeOpacity` / independent `startupRevealOpacity`, DisplayManager startup-reveal coordinator | Authored per-widget fades and generation admission retain their owners. Do not repurpose the startup latch for every Settings change. |
| Widget theme typography and card chrome | Scene-controller-owned `WidgetThemeTypography`, family binding and Visualizer presentation owner | Close commits the notifying typography input, theme-derived model/style fields and resolved card chrome in place. Models, providers, items, display generation and Visualizer engine remain owned by their existing owners. |

`THEME` is close-only in the canonical classifier. Final stored selections resolve through the existing
Reset/Import/Revert activation owner after tab flush and before dialog destruction trims its catalogue. Metadata-only
changes do no presentation work. Family binding captures the projected config it actually presented, so comparing an
old settings snapshot cannot accidentally read the newly active global theme. The ordinary appearance allowlist stays
separate from theme-derived changes; CUSTOM payloads keep their authored size and placement.

`apply_card_chrome` refreshes the existing Visualizer presentation through the canonical card resolver, including frame
and shadow edits while parked; it requests no activation. Existing preferred-size notifications own text geometry.
Unknown keys, unreadable selection and a refused/failed scoped apply still take the logged destruction-barrier recovery.
No recurring theme observer, new fade manager, provider retirement or Visualizer rebuild is introduced.

This commit applies retained inputs on one GUI edge. It does not add a coordinated regional fade around a typography
change; that presentation gate and native pixel/perception acceptance remain open in L4. Older rung sections below
record their original acceptance boundaries; this section owns the current Widget theme/card boundary.

**Since 22 Dec 2026** one Appearance Theme replaced the two themes these tables name: read `appearance.selected_id` and
`.custom` for the two stored selections, `ui/appearance_selection.py` for both selection modules,
`rederive_active_appearance` for `rederive_active_themes` and `ui/appearance_catalog.py` for both catalogues.

## 1. Historical dialog semantics

There is no Save, no Apply and no Cancel button. The dialog has a title-bar close `x` (`ui/settings_dialog.py:180`);
Enter, Return and Escape all call `close()` (`:2487-2494`), so Escape is a Save-equivalent close. PROVED.

When an edit reaches the store:

| Source | Moment | Cite |
|---|---|---|
| Widgets tab and Visualizers tab | per gesture, coalesced to one write 200 ms after input settles; flushed at close | `ui/tabs/widgets_tab.py:1573-1612`, `ui/tabs/visualizers_tab.py:76, 638-672` |
| Display tab | per gesture, one `settings.set` per key | `ui/tabs/display_tab.py:879-900` |
| Transitions tab | per gesture, whole `transitions` root | `ui/tabs/transitions_tab.py:1823-1840` |
| Themes tab (Settings and Widget theme, borderless, favourites) | per click, store write plus process-local activation | `ui/tabs/themes_tab.py:344, 347, 407, 661-676, 803` |
| Layout Arrange | on its Apply (or "Apply Changes" at leave), one whole-root write | `ui/onboarding/arrange.py:648-655` |
| Guided Setup | only at Keep/Finish, through `SettingsDraft.commit` | `ui/onboarding/draft.py:157-172` |
| Close | tab flush then `settings.flush(timeout=2.0)` | `ui/settings_dialog.py:1864-1895` |

PROVED. Every `SettingsManager.set` ends in `self._settings.sync()` (`core/settings/settings_manager.py:1335`), which
admits the revision to the ordered writer and returns (`core/settings/json_store.py:293-299`). So an edit is durable
within about 200 ms plus the writer's latency; close only waits for the last revision.

`SettingsUndo` (`ui/settings_undo.py`): memory only, 30 gestures, one deque per dialog (`:23, 48`). It records user
gestures of sliders and visual editors, `(owner widget, before, after, apply)` (`:27-32, 70-75`), and only for controls
that call `record_edit` or `gesture_event`: `ui/widgets/visual_controls.py`, `ui/tabs/shared_styles.py`,
`ui/tabs/transitions_tab.py`, `ui/styled_popup.py`. Undo calls the control's `apply(before)`, "the same way a user edit
would" (`:8-9`), so it goes through the page's normal save and the store's normal path (coalesced 200 ms on the Widgets
and Visualizers tabs). An edit whose owner widget died (page rebuilt) is silently dropped (`:86-87`). It is not a
restore point: it knows nothing of theme clicks (themes_tab does not record), preset files, Arrange, or Studio commits.
PROVED.

Crash mid-session: whatever the writer already took stays, with no copy of the pre-session values anywhere. Edits older
than about 200 ms are on disk; a visual preview is not distinguishable from a Save. Preset files written by Studio or
Save Preset As are atomic and immediate (`core/settings/visualizer_preset_file.py:298-312, 339-378`). The process-local
Settings and Widget theme projections are not persisted and are re-derived from the store at the next start
(`ui/settings_dialog.py:639-655`). PROVED.

A precedent exists: Guided Setup is a draft over the store with `discard()` that also restores both active themes
(`ui/onboarding/draft.py:8, 174-181`). It is a get/set view, not a journal, and it blocks `set_*`, reset, import and
flush (`:17, 183-186`).

## 2. Appearance keys, consumers, read time, existing live entries

Canonical names are leaves of `core/settings/default_settings.py`; family keys repeat per widget id (`clock`, `clock2`,
`clock3`, `media`, `reddit`, `reddit2`, `gmail`, `weather`, `feeds*`, `steam*`, `system_stats`, `system_audio_osd`,
`abandonment_issues`, `achievement_pulse`, `friend_pulse`).

| Group | Keys | Consumer | Read time | Existing live entry and caller |
|---|---|---|---|---|
| Settings theme | `ui.settings_theme_selection`, `ui.settings_borderless`, `ui.theme_favourites`, `widgets.global.settings_opacity_adjust` (`default_settings.py:259-266, 816-828`) | Settings window only (`ui/settings_theme_runtime.py`, module globals; `core/settings/surface_borders.py:21-35`, `surface_opacity.py:46-57`) | live re-projection to subscribed renderers | YES: `set_active_settings_theme` (`settings_theme_runtime.py:65`), `apply_settings_opacity_adjust` (`:127`), `apply_settings_borderless` (`:151`). Callers: `themes_tab.py:348, 661`, `settings_dialog.py:889-895` (store-notice route), `settings_theme_selection.py:14-37` |
| Widget theme | `widget_theme.selected_id`, `.keep_synced`, `.custom` (`default_settings.py:418-420`) | process-local `_active_theme` (`ui/widget_theme_active.py:17-69`). Runtime readers: `scene_controller.py:203-205` (typography light flag, once per scene), `rendering/quick/widgets/theme_projection.py:24, 173, 251, 260`, `surface_material.py:65, 200`, `system_audio_osd.py:73`, `context_menu.py:145`, `widgets/spotify_visualizer/visualizer_host_binding.py:95-112` | at construct or at style build; nothing in the runtime subscribes | The setter has listeners (`widget_theme_active.py:46-66`) but the only subscribers are Settings UI (`display_tab.py:683`, `widgets_tab_defaults.py:251`). No runtime entry. Setter callers: `themes_tab.py:532 (persist=False), 661, 803`, `widget_theme_selection.py:200`, `screensaver_engine.py:649`, `settings_dialog.py:650`, `draft.py:181` |
| Card and menu chrome (global) | `widgets.global.surface_material`, `.border_surface_mode`, `.border_surface_opacity_adjust`, `.header_surface_mode`, `.header_surface_opacity_adjust`, `.media_controls_opacity_adjust`, `.widget_opacity_adjust`, `.card_border_width_px`, `.borderless`, `.opacity_base_version` | `DisplayManager._configure_quick_auxiliary` (`engine/display_manager.py:1582-1670`) and each family's bind | once per generation (L0 sec. 2) | YES, unused for edits: scene entries `apply_context_menu_surface_material` (`scene_controller.py:1059`), `apply_visualizer_surface_material` (`:1083`) compare before set and are re-callable. Only caller: `display_manager.py:1664-1670`, once per generation |
| Shadows | `widgets.shadows.*` (13 leaves, `default_settings.py:948-958`) | `_shadow_values_snapshot` (L0 `display_manager.py:3259-3262`); menu shadow `apply_context_menu_shadow_style` (`scene_controller.py:996`) | once per generation | Entry exists (`:996`), same single caller `display_manager.py:1647` |
| Context menu palette | derived from the Widget theme | `apply_context_menu_palette_style` (`scene_controller.py:1024`) | once per generation | Entry exists; caller `display_manager.py:1652` only |
| Ordinary card typography, colours, opacity, border, margin | `widgets.<family>.font_family, font_size, color, bg_color, bg_opacity, border_color, border_opacity, accent_color, show_background, surface_material, margin` (e.g. clock `default_settings.py:502-527`) | `OrdinaryFamilyPresentationBinder.bind` (`rendering/quick/widgets/family_binder.py:277-380`), one-shot guard `:296-297` | once per generation | Presentation-level `apply_config(config, shadow_values)` EXISTS on clock, media, gmail, reddit, weather (`clock.py:1273`, `media.py:1777`, `gmail.py:1197`, `reddit.py:1064`, `weather.py:991`); model `apply_style` exists on the others (`abandonment_issues.py:773`, `achievement_pulse.py:923`). Callers in the runtime: only the clock's own gesture paths (`clock.py:1152, 1226, 1283`, `family_binder.py:463`). No settings-driven caller. PROVED by grep |
| Corner shape | no store key. Card radius is a constant (`visualizer_host_binding.py:112`, `VISUALIZER_CARD_CORNER_RADIUS`); Settings corner scale follows borderless (`surface_borders.py:41-60`) | n/a | n/a | n/a |
| HUD presentation | `widgets.spotify_visualizer.fullscreen_overlays.*` (incl. `display_style`) | `refresh_expanded_display_style` (`display_manager.py:3815`) | on change notice | YES: caller is the engine `settings.changed` route (`screensaver_engine.py:2457`, L0 sec. 3); owner retargets with a fade-through (`display_manager.py:3815-3830`) |
| HUD and input glow | `input.widget_glow_*`, `input.always_show_glyphs`, `input.show_3d_control_hints`, `input.halo_shape`, `accessibility.dimming.*`, `accessibility.pixel_shift.*` | `_configure_quick_auxiliary` (`display_manager.py:1582-1632`) | once per generation | Plain controller setters (`auxiliary.set_dimming`, `configure_widget_glow`); only that caller. Re-callable: SUSPECTED |
| Visualizer card chrome | derived from Widget theme and `widgets.global.card_border_width_px` | `visualizer_host_binding.py:95-130` builds the card style dict at construct; pushed through `apply_visualizer_presentation` (`scene_controller.py:2621`, owner `quick_display_visualizer_owner.py:1303, 1688`) | at construct and at each activation | Material entry above; style dict has no re-call path found |
| Visualizer per-mode look | `widgets.spotify_visualizer.<mode>_*` (waveform 141, extruded 139, shockwave 129, bubble 83, devcurve 73, spectrum 60, sphere 52, osc 17, oscilloscope 7, rainbow 2: L0 sec. 2), `scene3d.*_detail` | each mode renderer reads activation parameters (`asdict(settings_model)` plus `scene3d_detail`, `display_manager.py:2063-2064, 2187-2188`); the model is built by `resolve_visualizer_mode_activation` (`settings_manager.py:1619-1645`, memoised) | once per mode or preset activation | Mode and preset cycle: `request_mode_change` (`quick_display_visualizer_owner.py:2029`), `request_preset_change` (`:2053`), caller `_request_quick_visualizer_preset_change` (`display_manager.py:2126-2165`, preset-cycle only). Camera view keys: `_write_quick_visualizer_view` (`display_manager.py:1364`), per leaf |
| Visualizer common | `enabled`, `monitor`, `position`, `visualizers_enabled`, `expanded_display_requested`, `when_nothing_plays` | L0 sec. 2 | on notice for overlay and expanded keys, else per generation | partial, as above |

Other routes you named. Edit and Arrange: apply geometry and enable state only (`commit_custom_session`,
`rendering/custom_layout_commit.py:246-308`), never appearance; PROVED by reading both callers (sec. 9). Theme Studio
preview: no code exists (L0 `:143`; `ui/studio/theme.py` only derives Studio chrome from the Settings theme, `:1-12`).
Visualizer Studio preview: its own evaluator and surface; it writes the store through `tab._save_settings_now()`
(`ui/studio/settings_link.py:165`) and never feeds the running display. Preset crossfade: sec. 4. `_on_settings_changed`
(`screensaver_engine.py:2457`): only timing, display mode, shuffle, sources and the expanded-display style (L0 sec. 3).

## 3. Smallest owner-scoped apply per group with no live entry

Common frame (the lead's rulings): the bind-once guard (`family_binder.py:296-297`, `display_presenter.py:187-274`)
stays; a live apply is therefore a presentation-side call that builds the same config the adapter builds at `bind`, from
a NEW immutable widgets snapshot, and hands it to an existing presentation method. Today `_widgets_config_snapshot` is
taken once (`display_manager.py:3259-3262`, L0) and `bind_families` closes over it for every geometry resolver
(`display_manager.py:4697-4720`), so the replacement has to swap that attribute and the resolvers that read it.

| Group | What the apply touches | Risk |
|---|---|---|
| Ordinary card appearance (colours, fonts, opacity, border, margin) | per live presentation: rebuild its config via the family adapter, call `apply_config(config, shadow_values)` (the five families) or `apply_style` (rest). Do NOT call `ensure_widget_service` (retires the old provider service, `rendering/widget_runtime_manager.py:186-187`) | the config mixes appearance and provider keys, so a key subset is needed. `margin`, `font_size` change geometry and the retained card size (`apply_config` at `clock.py:1273` also does `update_authored_font_reference`). Cached pixmaps and text layouts: media artwork, clock face, glow. QML property bindings per card (`set_card_style`, `host.py:385`). Stored values equal to the canonical default are implicit Inherit (`system_audio_osd.py:73-75`), so the apply must re-resolve from stored values, never diff the last projected config |
| Widget theme to runtime | context-menu palette and surface (entries exist), Visualizer card style, then every family's `apply_config` | `WidgetThemeTypography` is a QML context property built once from a light/dark flag (`scene_controller.py:203-205`); no setter was found (SUSPECTED). `resolve_soft_text_shadow` and the legibility panel are computed "once per style build" (`theme_projection.py:21-25`; `SurfaceContrast.js` mirrors a Python table). Visualizer card colours are shader or scene properties, not Python state |
| Card chrome and shadows | call the three existing scene entries again with values read from the new snapshot | low: entries are idempotent (`scene_controller.py:1059-1100`). Family cards still need `apply_config` for the shadow they projected at bind |
| HUD glow and dimming | call the existing controller setters from the new snapshot | SUSPECTED re-callable; `configure_widget_glow` also caches a colour via `resolve_widget_glow_color` |
| Visualizer per-mode look | one same-mode activation (sec. 4) | the engine worker holds its own copy; shader uniforms and the mesh change at the commit; always a fade today |
| Settings theme | none needed: it is already live and Settings-only | `widgets.global.settings_opacity_adjust` is classified as a runtime key (sec. 8, D1) |

## 4. The parked Visualizer

While parked (then `set_settings_session_park(True)`; since step 13.3 the pause owner's `settings_session` reason,
`DisplayManager.apply_pause_state`, `engine/pause_owner.py`) the logical side, capture and tick stop and the last frame
stays. At unpark `_apply_park(True)` (`quick_display_visualizer_owner.py:452-483`) only calls `unpark_logical_side` or
the worker power edge. It reads no store key, so nothing carries a per-mode edit today. PROVED.

Carrier under the lead's ruling: the owner's same-mode activation. `request_preset_change(target_mode, settings_model,
resolved_activation, technical_cache, logical_kwargs, presentation_kwargs)` (`:2053-2075`) goes to
`_request_visualizer_activation` (`:2077-2146`), which requires `_started`, `target == current mode` and
`_mode_transition_phase == "idle"` (`:2091, 2104-2112`), then fades out, commits hidden in `_activate_pending_mode`
(`:2148`) with one worker transaction, and fades in. Its only caller builds its target from the next preset in the cycle
(`display_manager.py:2126-2165`); for a reactivation of the stored state the caller would use
`settings.resolve_visualizer_mode_activation(mode)` (`settings_manager.py:1619-1645`), then `asdict(model)`,
`_visualizer_presentation_kwargs` (`display_manager.py:2180-2188`) and `build_technical_cache`, all of which exist.
Leave `on_complete` unset: the existing one persists (`_complete_quick_visualizer_preset_change`,
`display_manager.py:2200+`). The transition always fades (`:2123-2127`); "fade only where it would visibly jump" has no
switch today. The fade's clock and phase gates test `_display_power_on` (`:2829, 2897, 2945, 3033, 3056`), so the
request must be issued after the unpark; whether a request issued while parked would stall is SUSPECTED.

The worker keeps its own copy:
`ACTIVATION_KEYS = ("settings_model", "resolved_activation", "technical_cache", "logical_kwargs",
"presentation_kwargs")` (`widgets/spotify_visualizer/engine_worker_link.py:85`) is sent at `VIS_CONFIGURE` (`:508,
537-543`) and at `VIS_SET_MODE`, documented as "the same mode as a preset / settings re-activation" (`:686-692`).
`settings_model` is the whole model, so common and audio keys travel with it; the main side also keeps a deep copy
(`runtime_controller.py:270-278`, L0). Only a reactivation refreshes the worker. PROVED.

## 5. State outside the store touched by an appearance edit

| Write | When | Persisted | Reverting by a journal of "value at session start" |
|---|---|---|---|
| Settings and Widget theme click | immediately, store write plus activation (`themes_tab.py:661-676, 803`; `settings_theme_selection.py:24-37` has a try/rollback) | store | yes, by key; then `rederive_active_themes` (`settings_theme_selection.py:40-56`) re-derives both process-local themes with `persist=False` |
| `activate_widget_theme_state(persist=False)` | Themes tab populate (`themes_tab.py:532`), `rederive_active_themes`, startup (`widget_theme_selection.py:222`) | no | n/a: process-local; it notes "outside store" only if the theme differs (`widget_theme_active.py:51-53, 67-68`) |
| Widget theme catalogue read | saver startup, then a `SettingsDialog.__init__` only when its files changed (`published_widget_theme_catalog`, `widget_theme_catalog.py`; plan 13.2t) | no | n/a; noted if the catalogue differs (`set_current_widget_theme_catalog`), during the open phase, before `outside_mark` (`settings_session.py:269`) |
| Settings theme catalogue | same constructor reads the selected file only; the rest at the dialog's idle or by the first reader (`settings_theme_catalog.py` "Reading the catalogue") | no | n/a; no note is made |
| Theme files | `save_widget_theme_file` (`ui/widget_theme_io.py:298-326`), `save_settings_theme_file` (`ui/settings_theme_io.py:434-464`) atomic replace; no caller found for the Widget one | file | no: needs a byte-level backup, not a key journal; user-authored content |
| Visualizer preset files | Save Preset As, patch save, import (`visualizer_preset_file.py:298-378`, `visualizer_preset_transfer.py:53, 140`) | file | no, same reason; the Plan forbids touching authored files for tests (`Plan sec. 4 Configuration`) |
| Studio commits | `tab._save_settings_now()` (`settings_link.py:165`) | store | yes, by key |

There is no unsaved "browse" of a theme: every click persists. A browse that returns to the start still leaves two
"active Widget theme changed" notes (each change notes, `widget_theme_active.py:67-68`), so `decide_close` rebuilds
although the net change is nil (sec. 8, D3). A browse with nothing saved exists only inside Guided Setup, through
`SettingsDraft` (`draft.py:42-48, 174-181`).

## 6. Studio from Settings today

- Launch: `open_mode_studio(tab, mode_id, ...)` (`ui/studio/settings_link.py:635-735`). Callers: the Visualizers tab
  mode button (`ui/tabs/media/spec_mode_builder.py:122`) and the runtime handoff `SettingsDialog.open_initial_studio`
  (`settings_dialog.py:1742-1757`), scheduled by the session at `settings_session.py:257-258`. A repeat call raises the
  one active Studio (`settings_link.py:641-644`).
- No nested `exec()` for the Studio itself: `controller.open()` returns at once with state "opening", Settings stays
  visible until the first presented frame (`ui/studio/controller.py:1639-1651`). The surface is an application-modal
  QWindow owned by the display window (`ui/studio/surface.py:296-301`). PROVED.
- Nested loops that remain: the "Studio Unavailable" popup `StyledPopup(...).exec()` (`settings_link.py:721`), a popup
  at `:604`, and `surface.pump` calls `app.processEvents()` twice per frame (`surface.py:526-536`; it is a pump used by
  the Studio's own drive, not by Settings).
- Conceal: `WindowPresence(dialog, capture_view, restore_view, refresh)` (`settings_link.py:654-658`), natively hides
  the dialog (`presence.py:1-30`, `conceal :354`, `reveal :371`, `bring_forward :442`). Its docstring is written for
  `exec()` ("Qt keeps the modal loop untouched", `:1-12`); under an asynchronous `show()` the native hide itself does
  not end a loop, but nothing here has been run (SUSPECTED fine). A hidden dialog emits no `finished`, so the session
  stays OPEN while concealed (sec. 9 reasoning).
- Teardown wiring: `dialog.destroyed` to `close_for_settings_gone` (`settings_link.py:727-730`) and `app.aboutToQuit` to
  `close_for_quit` (`:732-733`); both are disconnected in `finished` (`:698-713`).
- What an asynchronous session must give it (Plan sec. 4 rules 1-4): the session must not enter CLOSING while concealed;
  the Studio's writes arrive through the store and are observed as `widgets.*` keys (so they count as runtime changes at
  close); preset-file writes arrive as "outside store" notes; the Visualizer stays parked (the Studio evaluates on its
  own recorded inputs).
- Theme Studio: no code in the repo (L0 `:143`); `Docs/Contracts.md:9` only names it. `ui/studio/theme.py` is not it.

## 7. What a revert journal needs from the store

Choke point: PROVED single. Every mutation of the stored state calls `JsonSettingsStore._record_change_locked`
(`json_store.py:426-438`): `setValue` (`:507-530`), `remove` (`:551-555`), `clear` (`:557-560`), `replace_all`
(`:570-578`), and the load as a sentinel (`:162`). It runs observers (`:417-432`) under the store lock with exact keys,
"also for writes that publish no notice (`emit_change=False`)" (`:470-474`). `SettingsManager.observe_store_changes`
(`settings_manager.py:1528-1533`) is the session's hook (`settings_session.py:179`). `emit_change=False` therefore
bypasses `settings_changed` and handlers (`settings_manager.py:1341, 2408`) but never the observer. PROVED.

Gaps for a journal:
1. The observer gets keys only. The old value exists at the write (`setValue :526`, `remove :554`, `clear :559`) but is
   not passed. The observer contract forbids store calls, Qt and logging (`:471-474`), so the old values must be handed
   in by the store, or captured by an observer-time `peek` that is not allowed. A "value when the session began" is
   exactly the first old value per key.
2. Granularity: a root write is reported as exact differing leaves (`state_change_keys`, `:529, 532-536`,
   `_differing_keys :580-588`), which is what the session already relies on. Whole-root writers: `set("widgets", ...)`
   (`settings_manager.py:1318-1320`, Widgets, Visualizers, Arrange, Edit, Studio), `set_spotify_visualizer_settings`
   (`:1647-1674`), `replace_visualizer_runtime_preset_state` (`:1354`, also the Custom-presets root),
   `reset_visualizers_to_defaults` (`:1676-1697`), `import_from_sst` (`:2508`), `reset_to_defaults`. How
   `state_change_keys` treats list values (`layout_slots`, favourites) was not read: SUSPECTED coarse.
3. `load()` replaces the whole state and reports `STORE_RELOADED` with no keys (`json_store.py:162`,
   `session_changes.py:22`); a journal cannot revert it by key, and `load` inside an open set raises (`:142-145`).
4. Batches: `change_set` (`settings_manager.py:1540-1568`, `json_store.py:441-461`) delivers notices after commit, but
   observers fire per write at write time (`json_store.py:432`), so the key set is complete either way.
5. Other writers during a session are indistinguishable from the dialog: display-side writes
   (`display_manager.py:2242, 3043, 3095, 4411`, `custom_layout_owner.py:987, 1137, 1274`),
   `ensure_display_monitor_bindings` and `ensure_widget_monitor_bindings` (`settings_manager.py:2447-2490`), run on
   topology changes (replayed after the session, `settings_session.py:338-344`). A Cancel that restores every changed
   key would also undo those. SUSPECTED rare because the dialog is application modal.
6. Derived writes: `display.show_on_monitors` writes its bindings too (`settings_manager.py:1307-1315`), so a journal by
   key must include the derived key.

## 8. Defects and hazards seen (cited, not fixed)

- D1 (over-rebuild, PROVED). `widgets.global.settings_opacity_adjust` is read only by the Settings window
  (`settings_dialog.py:889-895`) but lives under `widgets`, so `has_runtime_consumer` counts it
  (`core/settings/session_changes.py:55-58`) and a session that only moved the Settings Opacity slider takes the full
  rebuild at close.
- D2 (observer vs notice, PROVED, by design). `emit_change=False` writes (`widgets_tab.py:659, 691`,
  `widgets_tab_defaults.py:160`, `display_manager.py:2242, 3043, 3095, 4411`, `custom_layout_owner.py:987, 1137, 1274`)
  reach the session but not `settings_changed` listeners such as `_on_settings_capability_changed`
  (`settings_dialog.py:1505`). L0 open question 9.
- D3 (net-zero change counted, PROVED). Both activations of an active theme note an outside-store change
  (`widget_theme_active.py:67-68`; `draft.py:180-181`), and `decide_close` rebuilds on any note
  (`settings_session.py:462-464`). A Guided Setup Discard or a click-and-return rebuilds although nothing changed. Same
  shape for store keys: `all_written_keys` is the set of keys written, not of keys whose value differs from the start
  (`settings_session.py:72-77`).
- D4 (open-phase theme change unseen, SUSPECTED). The dialog constructor re-activates both themes and the catalogue
  (`settings_dialog.py:639-655`) before `outside_mark` is taken (`settings_session.py:269`). A change that happens there
  (a theme file changed on disk since startup) alters process-local state the runtime reads without being noted, so no
  rebuild follows. Store writes of the open phase are counted (`settings_session.py:76-77`), notes are not.
- D5 (no per-key old value, PROVED): sec. 7 item 1; the journal cannot be built from the observer as it stands.
- D6 (stale read, PROVED by L0). `_widgets_config_snapshot` is never refreshed after `initialize_displays`
  (`display_manager.py:3259-3262`), and `_configure_quick_auxiliary` reads once per generation (`:1582-1670`). Any
  appearance edit during a kept session is invisible until the rebuild; that is the L2 gap itself.
- D7 (abort leaves the dialog pointer, SUSPECTED). `abort_session` clears `_settings_session` but not
  `engine._active_settings_dialog` nor `_settings_dialog_active` (`settings_session.py:347-368`), unlike `_abandon_open`
  (`:332-334`) and the kept close (`:433-434, 532-533`). The process is exiting at that point; low.
- D8 (nested loops in close, PROVED). Four popups run `exec()` inside `closeEvent` while the session is OPEN:
  guided-setup keep/discard (`ui/onboarding/wizard.py:204`), Arrange (`arrange.py:675`), widget-route guard
  (`ui/widget_display_routes.py:93`), no sources (`settings_dialog.py:1931`). The display runtime keeps running during
  these loops.
- D9 (Escape saves, PROVED). `settings_dialog.py:2487-2494`; any Cancel semantics must change this key.

## 9. Settings Arrange: Apply to the store

Route: `SettingsDialog.closeEvent` calls `_resolve_pending_arrange` (`settings_dialog.py:1842, 1276-1281`), which calls
the built Layout tab's `resolve_pending_arrange` (`ui/onboarding/layout_page.py:53-59`), which calls
`ArrangePage.resolve_pending` (`ui/onboarding/arrange.py:660-682`): a `StyledPopup(...).exec()` with Apply Changes,
Discard Changes, Stay In Arrange; "closing the popup is not a decision" and counts as stay (`:676`). Apply is
`ArrangePage.apply` (`:648-655`):

```
self.settings.set("widgets", self.model.apply(base=self.settings.get("widgets")))
```

- Keys: ONE `settings.set("widgets", <whole root>)`, so one store write and one change set
  (`settings_manager.py:1299-1327`), published as one whole-root notice (`:1341-1344`). The observer sees the exact
  differing leaves. The model merges its draft onto the current store root (`arrange_model.py:921-923, 926-940`):
  `widgets.custom_layout`, `widgets.custom_layout_restore` (through `commit_custom_session`, `:962-963`, which also
  rewrites per-widget `enabled`, `rendering/custom_layout_commit.py:266-276`), plus, for a loaded slot only,
  `apply_layout_slot` (`:928-929`), which replaces the root keys `custom_layout`, `custom_layout_restore`,
  `monitor_bindings` (`core/settings/layout_slots.py:16, 265-267`) and the layout fields of every section in the slot,
  including `enabled`. Outside a slot load, `enabled` is restored from the base after the commit
  (`arrange_model.py:932-936`).
- Owner: the same commit function as on-display Edit. `commit_custom_session` is called by `arrange_model.py:963` and by
  `custom_layout_owner.py:984, 1136`. The surrounding route differs: Edit writes with
  `set_widgets_map(widgets, emit_change=False)` then `settings.save()` (`custom_layout_owner.py:987-988, 1137, 1274`)
  and ends in a rebuild request (`engine_handlers.py:793-962`); Arrange writes with a normal published `set` and
  requests no reload (`applied` only reaches `widgetsWritten`, `layout_page.py:48`). Two sessions, one commit function.
  PROVED.
- "Stay In Arrange": `closeEvent` calls `event.ignore()` and returns before `super().closeEvent`
  (`settings_dialog.py:1842-1846`, `:1902` is the only path to `QDialog.closeEvent`). `finished` comes from `QDialog`
  close handling, so it is never emitted on Stay (and not on the other refusals `:1822, 1835, 1840, 1845, 1850, 1855`).
  The session therefore stays OPEN; `_on_dialog_finished` moves to CLOSING only on `finished`
  (`settings_session.py:371-382`). The nested `popup.exec()` runs while the state is OPEN. PROVED for the signal path;
  that `QDialog.closeEvent` is what emits `finished` is Qt behaviour (SUSPECTED, not in repo).
- Can Apply place a widget the running generation did not admit? Yes. The store admission is capability-based
  (`_ordinary_enabled_replay_admitted`, `layout_slots.py:315-320`: a slot may restore ON only when its family is
  allowed; `arrange_model.py:27` uses `is_widget_family_effective`), not generation-based. The running generation bound
  only what was effective and routed to its screens at `bind` (`family_binder.py:296-340`, L0). A slot load can turn on
  a widget whose family was off at bind, or route one to a display absent from the generation; nothing runs it until a
  rebuild. Under L1 the write is a `widgets.*` key, so close rebuilds (`session_changes.py:55-63`). For L2 an Arrange
  Apply is geometry and enable state, not reversible appearance.

## 10. Edit mode while a Settings session is open

Routes into on-display Edit (`DisplayManager._start_quick_custom_layout_session`, `display_manager.py:2888`): double
right click (`rendering/quick/input_controller.py:403-410`, connected at `display_manager.py:2457-2459`, handler
`:2872-2886`), the context menu action `edit_layout` (`:1910-1911`), and the hover Edit glyph and Rotate actions
(`:2763, 2808`). No keyboard hotkey calls it (grep of callers). PROVED.

What stops two editors today:
- At open the session cancels an active Edit (`settings_session.py:169-171`, `display_manager.py:2998-3011`). PROVED.
- Inside the display manager there is no guard against Settings: `_settings_dialog_active` and `_settings_session` are
  read only in `engine/` (grep), never in `display_manager.py` or `custom_layout_owner.py`. PROVED.
- The only barrier is application modality of the dialog: `dialog.setModal(True)` (`settings_session.py:243`), which Qt
  uses to block input to every other window, including the display windows. SUSPECTED sufficient (not exercised; the
  Studio window is also application modal, `surface.py:296`).
- The Edit Save reload is ignored while Settings is active (`engine_handlers.py:817-821, 901`), so an Edit that did
  start would save and the close would rebuild anyway because its writes are `widgets.*` keys (observer sees
  `emit_change=False`).
- Within one layout the two editors are not mutually excluded: Edit's Save writes the whole root from its own session
  (`custom_layout_owner.py:978-987`); Arrange's Apply merges its draft onto the current root and re-commits only the
  items it changed (`arrange_model.py:942-964`), so the later writer wins per placed widget. The merge comment shows the
  cross-writer race is known (`:921-923`). There is no lock or "layout owner" token shared by the two.

## 11. Dialogs Settings can open over the live generation

All are popups or tabs inside the dialog; none is a second session. Nested `exec()` marked N.

| Dialog | Cite | Nested exec |
|---|---|---|
| Guided Setup (onboarding wizard) | in place of the tabs, `settings_dialog.py:1243-1263` | the panel itself is not a window; its Skip, Leave and pool prompts are N (`onboarding/wizard.py:204`, `basic_pages.py:188`, `wallpaper_pool_popup.py:120`) |
| Quick Start and Layout tabs | `ui/onboarding/layout_page.py` | no window |
| Arrange unsaved changes | `arrange.py:675` inside `closeEvent` | N |
| No-sources popup | `settings_dialog.py:1931` inside `closeEvent` | N |
| Widget-route guard "Switch For Me / Trust Me Bro" | `ui/widget_display_routes.py:93` inside `closeEvent` and tab leave | N |
| Import categories, confirmations, info, error, warning | `ui/settings_import.py:96`; static helpers `ui/styled_popup.py:337, 356, 375, 394, 415` | N |
| Colour picker | `ui/styled_popup.py:748-753` (`dialog.exec()`) | N |
| Preset slider save and confirm prompts | `ui/tabs/media/preset_slider.py:367, 412, 422, 431` | N |
| Gmail, Steam prompts and Steam QDialog (`setModal(True)`) | `widgets_tab_gmail.py:437`, `widgets_tab_steam.py:321, 372, 387, 481` | N |
| File pickers (static `QFileDialog`) | `settings_dialog.py:2053, 2105, 2155, 2306`, `sources_tab.py:422, 590`, `onboarding/basic_pages.py:136`, `preset_slider.py:377`, `widgets_tab_gmail.py:498` | N (blocking static calls) |
| Menus | `settings_dialog.py:2092, 2225` (`menu.exec`) | N |
| Visualizer Studio | `settings_link.py:635`; error popups `:604, 721` | the Studio itself no; its popups N |
| Theme Studio | no code | n/a |

PROVED by grep: no `QMessageBox` or `QInputDialog` is used in `ui/`. Consequence: every one of these loops now runs with
the display generation alive and its Qt Quick timers running (before L1 the display was destroyed). Single-shots that
the session or the engine schedule (`open_initial_studio`, `_finish_close`) can run inside them; `_finish_close` is
guarded by state (`settings_session.py:392`).

## Constraints that most shape L2

1. Every edit persists at once through the normal path, with no stored original: a Cancel needs the journal Plan sec. 3
   describes, and the store's observer does not yet carry old values (sec. 7).
2. The runtime reads appearance at bind (once per generation) and has no settings-driven re-apply call, except five
   families' `apply_config`, the scene material and menu entries, and the Visualizer same-mode activation, all uncalled
   for edits (sec. 2).
3. Close treats any `widgets.*` key and any outside-store note as a rebuild, even a net-zero or Settings-only change
   (D1, D3).

## L2-e as built: Undo covers theme clicks and Arrange Apply

- A **store step** (`ui/settings_undo.py`, `store_step`) wraps one click. While it runs, the dialog's `SettingsManager`
  `observe_store_changes` hands over every key written on the GUI thread and its value before the first write;
  afterwards each key's stored value is read (`peek_store_key`). Only keys whose value changed are kept
  (`same_stored_value`); a click that changed nothing, a write whose old value was not handed over (a reload), any other
  manager (the Guided Setup draft) and anything run during an undo/redo record no step. No key list is kept by hand.
- Steps: a Settings theme click, a Widget theme click and the Linked/Independent toggle (`ThemesTab._as_undo_step` wraps
  their signal handlers), and an Arrange Apply (`ArrangePage.apply`, the one `settings.set("widgets", ...)`).
  `persist=False` activations write no key, so they are no step; Discard in Arrange writes nothing, so it is no step.
- Undo writes the "before" values (Redo the "after" values, Redo existed already) in one change set through
  `core/settings/store_write_back.py`, the one write-back `revert_session` also calls inside its own change set (one
  write per structured root, `display` as one section, flat keys singly, `ABSENT` removed). Then the dialog's
  `_reload_all_tab_settings` (the reset/import edge: it re-derives both active themes and reloads every built tab), then
  the step's owner (Arrange's `reread_store` rebuilds its model from the store).
- Stale steps are refused. A step restores whole child sections (`widgets.clock`, `widget_theme.<child>`), so it runs
  only while every key still holds the step's expected side ("after" for Undo, "before" for Redo), checked under the
  same change set as the write. Otherwise (a later tab edit that is not a step, Reset, Import, Revert, another thread)
  nothing is written, the step is dropped (a refused Redo drops the whole redo history, built on it) and the refusal is
  logged once at info: the dialog has no transient notice.
- While any Arrange draft is unapplied, no store step runs (Undo and Redo of store steps are refused and the step
  stays), so "Stay In Arrange" then Undo keeps the draft and the step; once the draft is applied or discarded, Undo
  runs. User work is never dropped silently. Arrange draft gestures are not Undo steps today.
- `SettingsUndo` holds the dialog's `reread` and `settle` weakly. `settle` is the dialog's `settle_pending_tab_saves()`
  (flush): a tab's pending coalesced save is written before the check, so it is newer than the step and refuses it when
  it touches the step's keys; in another section both hold. After the dialog's Revert Changes the history is cleared
  (L2-d); through the bare `revert_session` a step from before is refused by the check.
- Proved by `tests/test_settings_undo_store_steps.py` on the real dialog: the store and both active themes return
  exactly, the lists and the Arrange canvas re-read, a session journal (`SettingsSession.record`) sees no net change
  after undoing the only change, and each refusal above leaves the later edit in place.

## L2-b as built

This is the original rung boundary. Later L3 sections and the current Widget theme/card boundary above supersede its
original restriction list; do not reintroduce a constructor-only rebuild from that historical list.

- The classifier is plain data in `engine/settings_live_apply.py` (`APPEARANCE_TABLE`, `FLAT_APPEARANCE_KEYS`); the one
  apply function is `apply_live_appearance`, called by the close path in `engine/settings_session.py`. Anything the
  table does not name, a mixed session, an outside-store note, a changed source or any apply failure takes the full
  rebuild (one warning).
- Applied live: scene menu and Visualizer frame material, shadow and card chrome (global leaves, `widgets.shadows`); the
  five families' colour, background, border, surface and header leaves; the Visualizer's per-mode look via a same-mode
  activation after the unpark; its fullscreen overlay style; widget glow, halo and dimming.
- Deviation: families are re-presented through the model's `apply_config` and `apply_style` plus the retained card's
  `set_card_style`, not the presentation-level `apply_config`, which cannot equal a fresh bind (opacity base, surface
  material).
- Stayed rebuild: family `font_size`, `font_family`, `margin` (retained size) and all content keys; families without
  model entries (feeds, steam, system stats, pulse families, abandonment, OSD); `widget_theme.*`
  (`WidgetThemeTypography.light` is constant and the Visualizer card takes its colours at construction);
  `card_border_width_px`, `borderless` and shadows while a Visualizer card is admitted; `accessibility.pixel_shift.*`;
  other `widgets.global` and Visualizer common keys; custom presets.
- After the audit: a base section's edit reaches the instances that inherit it (the inverse of `STYLE_SECTION`: clock2
  and clock3 from `widgets.clock`, reddit2 from `widgets.reddit`). The family apply builds its target from the LIVE
  config with only the fields the change moved replaced (old and new projections compared); a committed CUSTOM font size
  (the Clock's) stays, and any other live field that differs from the bound snapshot refuses. `fullscreen_overlays` goes
  through `_publish_expanded_overlays` (every option, not the style alone). A failure after the unpark parks again
  before the fallback rebuild. A dimming change refreshes the context menus. The same-mode activation shares the
  ordinary completion (`_finish_quick_visualizer_activation`, menus, edit envelope, takeover announcement and
  `mode_activated`) and is issued only when a changed look leaf is the current mode's. A failing plan is no plan. The
  activation is the LAST step (after the overlays and HUD, which read the store and never the activation), so a failure
  earlier leaves no admitted activation for the re-park to strand. The Clock's `display_mode` belongs to the mode
  toggle: the apply keeps the live value and accepts it while it equals the new snapshot's (a toggle moves the live
  model and the store, so the bound snapshot is stale by design); it refuses only when the live value and the store
  differ. Known limit: any bound family without a live entry (the System Audio OSD is bound by default) makes a global
  chrome, border or shadow change refuse, so those keys still rebuild for a default profile.

## L2-c as built

- Trigger: the store's observer, the one the journal uses (`SettingsSession.record`), so `emit_change=False` writes are
  applied too (D2 ruled: the observer, never the notice). The observer runs on the writing thread under the store lock;
  it only adds the keys to a pending set and, once per drain, emits a queued signal of a QObject made on the GUI thread
  at open (`engine/settings_live_edit.py`, `_LiveEditPost`). No timer, no poll. Everything committed before the drain
  runs is one apply (a change set, a coalesced tab save, or several sets of one GUI turn). The drain's store reads wait
  for a change set another thread holds open, so it sees committed values only; one such set can be split over two
  drains (never half-read).
- What a drain applies: the outstanding change, the stored value against what the display PRESENTS
  (`SettingsSession.outstanding_changes`: `presented[key]` after a live apply, else the journal's start value), over the
  keys just written and the ones still outstanding; keys with no runtime consumer are not looked at. It is classified by
  L2-b's `classify_changes` unchanged and applied by `apply_live_appearance` with a resume that does nothing, so only
  the change's own groups and target families are touched.
- Not applied while open (nothing is rebuilt while open; the close decides as before): anything the classifier does not
  name and any mix; while such a change is outstanding every later edit waits too (its snapshot swap would carry the
  unapplied change into the geometry resolvers), until it is reverted; a Widget theme change (the families would project
  the new process-local theme). Frame and shadow changes now use the existing card's scoped refresh even while parked.
  Cost: the classifier runs before the Widget theme read, and while a refused key blocks (`live_blocked`: the key and
  the outstanding set) a drain that writes neither it nor a new key returns before any store read.
- The parked Visualizer: nothing unparks, activates or issues a same-mode activation while open.
  `PARKED_DEFERRED_GROUPS` holds the Visualizer look and the expanded overlays (`_publish_expanded_overlays` reaches
  `set_expanded_display_style`, whose retarget starts a fade-through on the owner's transition clock; not proven safe
  while parked): their leaves stay unpresented (`presented_value` keeps them at what the display shows) and the close
  applies them after the unpark. The HUD groups (dimming, halo, widget glow, the menu refresh) are applied while parked:
  their entries are the display's auxiliary and input controller setters and the context-menu projection, none of which
  reads or drives the Visualizer; the scene, frame, shadow and family entries already ran before the unpark in L2-b.
- Failure: an apply that returns a reason (an exception, a refusing owner, possibly part-way) is logged once, sets
  `live_failed`, and ends the per-edit applies for the session (no retry); the close adds it as a reason, so it rebuilds
  even when the store is back at its start. A planning error before the apply only stops the per-edit path; an error
  after the apply ran (the count is taken before it) also sets `live_failed`. Nothing raises out of the drain.
- Close: `decide_close` counts the journal's net keys plus every presented key whose stored value moved away from what
  was presented (a revert whose drain did not run: the journal no longer names it); `_plan_live_apply` classifies only
  what is outstanding against the presented values; nothing outstanding is the empty plan (snapshot swap and unpark),
  which keeps the generation without re-applying anything. A close with no reason at all still takes the empty plan when
  any live apply ran (round two, F1): a drain's snapshot swap reads held Visualizer leaves into the snapshot, and an
  edit and its return can leave nothing net changed with the snapshot still holding them; if that apply refuses, the
  close rebuilds.
- Family binder baseline (F2): a targeted apply records what it presented per instance (`_presented_inputs`); the
  binder's own baseline (`_bound_config`, `_bound_shadow_values`) advances only when every bound instance was presented.
  A snapshot carrying another family's newer value (written between the drain's read and the swap) no longer moves that
  family's baseline, so its own drain applies it
  (`test_a_second_key_written_between_the_read_and_the_snapshot_swap_...`).
- The engine's `settings.changed` route for `widgets`, `widgets.spotify_visualizer` and `fullscreen_overlays*` no longer
  calls `refresh_expanded_display_style` while a Settings session is open (it started a style fade on the parked owner);
  the close presents the overlays after the unpark, equal to what `_publish_expanded_overlays` resolves from the store.
- No apply entry writes to the store: the display manager's live entries, the binder, HUD, chrome and overlay publishers
  only read it, and a store observer added after a test's writes hears nothing through the drains and a kept close
  (`test_no_apply_entry_writes_to_the_store`; the Visualizer activation is not exercised there, no owner is admitted).
- The store observer's rule (`JsonSettingsStore.observe_changes`): record only; the one other thing allowed is posting a
  queued signal or event, which runs nothing under the lock and cannot call back into the store.
- Revert (L2-d's `revert_session`): its one change set reaches the observer like any edit; the drain applies the start
  values back from the presented ones (`test_the_revert_write_back_alone_returns_the_display`, and over the real
  manager).
- Measured on the suite's default profile, two offscreen displays (one run, no load): a family edit 1.4 to 3.7 ms per
  drain, a dimming edit about 4 to 5 ms, a global chrome edit 26 to 32 ms (every bound family on both displays
  re-projected plus the snapshot copy, about 2 ms). A real profile's widgets root is larger; not measured.
- Unproven: anything live on a real display; the cost on a real profile and whether a chrome slider drag hitches the
  dialog; a write from another thread racing a drain on a real dialog (tested with a plain thread and the real store
  only); `set_expanded_display_style` while parked (held rather than proven); the overlay close proof uses a stand-in
  owner, not a real Visualizer; a store write from the same-mode activation's completion (no owner in the no-write
  test).

## L2-d as built

- **Control.** One `Revert Changes` button at the bottom of the sidebar (`ui/settings_dialog.py`,
  `_build_revert_control`); Quick Start sits under the tabs behind a 12 px gap. Every sidebar button is
  `TabButton._HEIGHT` = 51 px (54 before: the operator's 5 % smaller). Instant apply, Escape and close are unchanged.
  Disabled until the journal holds a net change; the count is changed leaves, without the dialog's own `ui.*` view state
  and without a derived key whose source changed too (`UI_USER_SETTINGS`, `DERIVED_KEYS` in
  `core/settings/session_changes.py`; `changed_setting_count`).
- **Route.** Present on admitted Dashboard and ordinary interactive saver sessions: `_build_and_show` attaches a
  `SessionRevertLink`. Diagnostic/other legacy routes and CONFIG never get a link, so the control is absent there.
- **State.** Follows the store's observer (`observe_store_changes`, every write incl. `emit_change=False`): each write
  posts one queued re-read (bursts coalesce); no timer, no poll; the observer is removed when the link dies. A `'*'`
  notice (Reset to Defaults, Import Settings, clear) stores `WHOLE_STORE_BLOCKER` on `session.revert_blocker`; the
  button stays disabled and its tooltip gives the reason. Disabled while Guided Setup is up.
- **Revert.** A `StyledPopup` opened with `open()` + `finished` (window-modal, no nested `exec()`) states the count and
  what it cannot undo. Confirming checks the session still allows it (else the tabs' pending saves are flushed, not
  dropped), cancels the pending saves, recounts, runs `revert_session`; a refusal writes the dropped edits back; a
  revert clears the dialog's Undo history and re-reads every control (`_reload_all_tab_settings`, Layout, Arrange, Quick
  Start). A changed count, a failure or a partial result is said in a plain popup.
- **One settle method.** `SettingsDialog.settle_pending_tab_saves(cancel=False)` flushes (close) or cancels (revert)
  every built tab's coalesced save; `closeEvent` uses it; Widgets and Visualizers have `cancel_pending_changes` and
  `flush(force=True)`.
- **Proved** (`tests/test_settings_session_l2d_revert.py`, real dialog never shown, real manager on a temp profile):
  controls re-read after revert; root-map write-back for `transitions`, `widget_theme`, `visualizer_custom_presets`,
  `widgets`; a `display.*` leaf that started absent is removed beside a section write-back; a background write racing
  the revert lands after it and re-enables the control; a no-notice Widgets-tab write enables it.
- **Not proved.** No live run over a real display generation (L2-b's live apply is not merged, so the display is not
  visibly returned); the revert also writes the journaled `ui.*` view-state keys back.

## L3-d as built

- **Decision (closest to a fresh start).** A changed `mode` goes through the ordinary runtime mode request
  (`DisplayManager._request_quick_visualizer_mode`: enabled-set gate, takeover, the owner's retained crossfade with its
  own rollback, the ordinary completion), entered by `request_live_visualizer_mode_switch`. Its activation is resolved
  from the store, so the session's edits of the target mode are in it (one fade, no extra same-mode activation). A
  stored mode equal to the running one is L2-b's same-mode activation. The completion re-writes the same `mode` (a no-op
  write) and does the menu, orbit, envelope and takeover work a menu switch does.
- **Classified** (`engine/settings_live_apply.py`): `mode` and the active-mode Rainbow mirrors a mode write moves
  (`ACTIVE_MODE_MIRROR_VISUALIZER_SETTINGS`, read by no activation) are `VISUALIZER_MODE`, held while parked
  (`PARKED_DEFERRED_GROUPS`) and issued last at close; `preset_references` is a look change of each mode whose entry
  moved (`preset_<mode>`), so only the running mode's own reference re-activates it; `visualizer_custom_presets.<mode>`
  (the Custom cache the Visualizers tab writes beside a Custom edit) is `VISUALIZER_STORE_READ`: nothing presents it
  (activations and a fresh start read the section; the runtime preset cycle reads the store when it runs).
  `mode_activation`, `enabled` and every other unnamed leaf still rebuild.
- **Ending (audit ruling).** A switch a Settings close requests ends in exactly one of two states: completed (the stored
  mode runs) or the labelled rebuild (a fresh start from the store), never with the old mode running under a store that
  names another. The store is never written back to the old mode. A menu switch is unchanged (store written at
  completion).
  - A refused request (disabled mode, no renderer on this backend, a transition in flight, no section, a takeover that
    defers it behind its collapse) is the close's rebuild: logged once ("refused the mode switch"), re-parked, then the
    full rebuild.
  - An admitted request carries `rebuild_if_abandoned` (`request_mode_change`). Wherever the owner drops it without its
    completion (the fade-out deadline, the Edit-profile preflight refusal, `recover()` restoring the outgoing mode, the
    engine worker's abandoned commit or its failure during the fade-out), `_escalate_abandoned_request` sends it down
    the one failure route (`_signal_transition_failure`: activation held failed,
    `[MODE_ACTIVATION_FAIL] reason=abandoned:...` logged, the display reconstruction requested).
  - The completion (`_complete_settings_visualizer_mode_switch`) persists only while the store still names the completed
    mode; otherwise it raises, which is the owner's completion failure (same route), and nothing is written.
  - While a later Settings session is open the engine ignores that reconstruction request, so the close checks before it
    keeps a generation (`live_visualizer_store_mismatch`, `_refuse_a_kept_visualizer_off_the_store`): an owner held
    failed, or one whose `expected_stored_mode` differs from the stored mode as a fresh start resolves it, is a rebuild
    reason, logged ("Visualizer off the stored mode at close"). The expected mode is a Settings request's target while
    in flight, the outgoing mode while a menu request is in flight (the menu writes the store at its completion, so a
    kept close during a menu switch keeps it), else the running mode. A plan that switches the mode itself is exempt
    (its request completes or is refused into the rebuild).
- **Proved** (`tests/test_settings_live_mode_switch_l3d.py`, real manager on two offscreen displays, real session and
  store). The owner-decided paths run the REAL owner class (built as the owner tests build it; only route, present, park
  body and runtime start stubbed): the backend gate, the fade-out deadline (after the close, and inside the next
  session), the preflight refusal, `recover()`, the worker's abandoned commit, and the menu switch's unchanged quiet
  restore. The commit and completion use a stand-in on the owner's contract (a raising completion is `completion_failed`
  through the real failure wiring); the expanded takeover is a stand-in on the coordinator's `mode_requested` contract.
  The switch's inputs (logical and presentation kwargs, model, technical cache, initial mode) equal what
  `VisualizerHostBinding.construct` configures over a snapshot read from the store. Every gate has a negative control
  seen failing; the A to E positives fail on the pre-audit code.
- **Not proved.** A real owner's crossfade, its release of the outgoing runtime, and its fading-in completion
  (stand-in); the real expanded coordinator (stand-in); anything on a real display.

## L3-d audit (5 Dec)

Findings (one defect class: the store names the new mode while the old one runs, silently):

- A. Fade-out deadline: the parked owner's fade stalls, the deadline restored the old mode quietly. Fixed: escalates;
  inside a later session its close rebuilds. Choice: the abandoned switch takes the rebuild at that session's close, not
  a settle at open: a fade advances only on frames, so the open cannot finish it, and abandoning it at open would need
  the reconstruction the engine refuses while Settings owns recreation; the close already owns that decision.
- B. Edit-profile preflight refusal returned to idle silently. Fixed: escalates (the restore still runs first).
- C. `recover()` restored the outgoing mode with no write. Fixed: escalates after the restore; the engine worker's
  abandoned commit and its failure during the fade-out are the same class and escalate too, and so does a broken worker
  frame contract (`_fail_closed_on_worker_contract`) with a Settings request pending, at once with its own reason rather
  than at the armed deadline as "deadline:failed" (a menu request there is held failed as before). Each tested on the
  real owner with a negative control.
- D. Expanded view, incapable target: the takeover's deferred forward result was dropped. Fixed: a Settings request the
  takeover defers is a refusal (the close rebuilds); the deferred forward is inert afterwards.
- E. A late completion wrote `mode = target` over a newer stored mode. Fixed: the Settings completion persists only the
  stored mode, else fails into the reconstruction; a later session's close rebuilds on its own.
- F. The completion's authored mode on this path is the store's (the incoming mode). Checked, not changed: the live
  profile resolution reads the swapped snapshot (also the incoming mode), so the shown pose, the promoted legacy pose
  and a fresh start all claim for the incoming profile (tested; the menu read is the negative control). Remaining
  difference, not from this read: when the running owner claimed legacy geometry at construction, that claim wins on
  both paths, while a fresh start from the new store would claim it for the incoming profile.
- Lifecycle (a later session sets the mode back to the one the controller holds). The close check exempts a plan that
  switches the mode, and the switch compared the store with `controller.mode_id` alone: equal, the same-mode branch with
  no leaves kept the generation on an owner held failed (the earlier switch abandoned at its fade-out or waiting-target
  deadline, or a raised completion, while this session was open) or still switching to the other mode. Fixed: the switch
  reads `expected_stored_mode`; an owner held failed, or one still switching elsewhere while the store names the running
  mode, is a logged refusal ("Settings mode switch to X refused: ..."), so the close rebuilds. The exemption stays: the
  switch is the one owner of that decision for a mode plan, the close check for every other close. A menu switch is
  unaffected (a mode plan's stored mode differs from the one a menu leaves in the store until its completion). Tested on
  the real owner for the fade-out deadline, the waiting-target deadline (its phase set by hand, the hidden activation's
  rendering edges being stubbed) and the in-flight switch, each with the controller-only read as the negative control
  and each seen failing on the code before the fix.

Test gaps:

1. Rollback asserted only the stand-in's own state. Now A to E assert the ruling's end state, against the real owner
   class for A, B, C and the worker path; the stand-in follows the owner's completion contract (E) and the takeover's
   (D).
2. The backend gate was the manager's `is_mode_active`. Now the owner's `is_mode_available_on_backend`, with the
   manager's gates admitting the target.
3. Preset-reference split, Rainbow mirrors, a running-mode Custom edit (one same-mode activation, cache unclassified is
   the control) and the stored-equals-running branch (reached by a running-mode Rainbow edit that moves the mirror; the
   store re-derives mirrors, so a mirror write alone does not stick) now each have a gate and a negative control.
4. Gate 2 compared one resolver chain with itself. Now against `VisualizerHostBinding.construct` (stopped at the owner's
   configure), presentation kwargs included.
5. Gate 1's snapshot assertion held regardless of the switch (the close swaps the snapshot from the store). Removed.

## L3-b as built

6 Dec failed-construction correction: `_release_failed_construct` still preserves the original exception and runs
guarded cleanup, but incomplete retirement or detach now retains the owner in the existing routing record and,
for an unretired owner not yet attached, the existing unit. Losing those references could leave an unowned logical
runtime or make unit teardown call `retire` a second time on an already-retired owner. The normal binding retirement
entry can retry after the cause is removed; successful cleanup still drops both references. Incomplete cleanup is
logged at ERROR with the actual retired/recorded/attached state, without retaining exception traceback objects.
Tests cover configure, pre-attach and post-attach failures, retirement refusal/exception, detach failure, and the
real in-process owner on the real hidden display manager through both live retirement and manager cleanup.
The display unit recognizes a confirmed retired owner without repeating its retirement; an unretired owner whose
join fails still blocks display teardown. No second owner registry or retry mechanism is added.

Turning the Visualizer on or off in a Settings session is applied by the close; the generation is kept.

- Classification (`engine/settings_live_apply.py`, its own block): group `VISUALIZER_PRESENCE` for the section's own
  switches (`widgets.spotify_visualizer.enabled`, `.visualizers_enabled`) and `widgets.family_activation.visualizers`.
  When the section's switches flip, a changed leaf the table names as the mode or a per-mode look joins the presence
  group (the new owner takes them from the store at `construct`); every other leaf keeps its own class, so the overlays
  stay `VISUALIZER_HUD` and a leaf the table does not name still rebuilds (audit M1, below).
  `widgets.family_activation.media` is not only this group (it turns the Media widget off too); since L3-a it classifies
  as `FAMILY_PRESENCE` plus this group (see "L3-a as built").
- While the dialog is open a presence change blocks the per-edit path like a refused key
  (`settings_live_edit._holds_presence_for_the_close`), so no snapshot swap hands the geometry resolvers or the binding
  an owner the display does not show. The close classifies the net change again; on, off, on in one session is no
  change.
- The close (`apply_live_appearance`, stage "presence", after the families, before the unpark):
  `DisplayManager.apply_live_presence` retires the admitted owner through the Edit-disable seam
  (`_commit_quick_visualizer_presence(False)`, i.e. `VisualizerHostBinding.retire`) and admits one from the swapped
  snapshot with `_admit_quick_visualizer`'s gates and unit choice over the live units, then
  `VisualizerHostBinding.construct`. The new owner starts parked (the session is parked) and the session's resume
  reaches it; after the unpark `finish_live_presence` runs `_expanded_display_ready` as a fresh start does. A construct
  refusal is a fresh start's refusal, so the end state is the store's either way. A refused or unconfirmed retirement
  raises: the logged rebuild.
- A plan with the presence group drops the mode and look groups (the new owner carries them) and is exempt from the
  close's kept-owner check (`_plan_replaces_the_visualizer`): nothing of the old owner is kept to ask.

Unknown keys still rebuild. `CARD_FRAME` and `SHADOW` now share the existing owner's scoped card refresh; an admitted
owner no longer refuses merely because these inputs were once constructor-only. A `CHROME` change with a presence change
is live: the scene chrome stage (menu and the Visualizer frame material) runs before the presence stage, and a new owner
is constructed from the swapped snapshot.

Release: the retired owner is detached from its unit, its routes, Media binding, layout observer, stack obstacles and
input admissions are cleared and the routing record dropped (`retire`, `release_routes`), so reference counting frees it
with no collection. That matters: the generation's start-up owner is in the frozen set, which `gc.collect` skips, so a
cycle through it would never be freed. Owners admitted live are not frozen; anything of theirs a cycle holds is the
ordinary generational collector's, and the next close's collection, never a new collector call or timer. Proved for the
routing and host references (four on/off cycles with the collector disabled, every retired owner gone by weakref; a unit
that keeps the detached owner is the negative control). `release_routes` may persist a held orbit (the Edit-disable
path's existing store write of the orbit, not of the switch).

Not proved: the real owner's engine-worker path (the in-process real owner is proved since the audit, S5), pixels (the
pixel route needs the native core this worktree lacks: a pixel gate is owed), and the monitor bindings a fresh start
writes (`ensure_widget_monitor_bindings`), which the live admission does not call; it reads the bindings the store
holds.

Tests: `tests/test_settings_live_visualizer_presence_l3b.py` (classification and its table control; off retires and
keeps the generation, its control a reconcile that keeps the owner; on admits exactly what `construct` configures from
the store on the unit a fresh start chooses, its controls an admission from the session-start snapshot and a per-edit
path without the hold that admits under the open dialog; on/off/on; the family switch; a refused retirement is the
logged rebuild, its control a swallowed refusal that keeps the owner under a store that names none; the release count
and its control).

## L3-b audit (6 Dec)

- M1 (must). With the switch flipping, every other changed leaf joined the presence group, so leaves the table does not
  name (`monitor`, `position`, `mode_activation`, `expanded_display_requested`) hot-applied. Fixed: a leaf joins only
  when the table names it as `VISUALIZER_MODE` or `VISUALIZER_LOOK` (`_CARRIED_BY_A_NEW_VISUALIZER`); anything else
  keeps its own class. Tested with the four real leaves and a synthetic one; the pre-audit rule is the control.
- S1. A `construct` that raised after the attach (authored layout, input admissions, menus) left the retired owner on
  the unit, so the following rebuild failed in `QuickDisplayUnit.retire` (a second owner retire answers False). Fixed in
  the `except`: detach from the unit and drop the scene's unowned admission, as `retire` does. Also the start-up path.
  Tested at each of the three points on both routes; the fix mutated out fails all six.
- S2. The close collected the dialog's garbage before the apply, and a freeze retry at the end of the close could freeze
  what a live retire left. Fixed by order, not a new call: a presence plan moves the close's one collection to the
  resume, which the apply calls after the presence stage and while the Visualizer is parked
  (`_collects_after_the_retire`). Every other plan keeps the collection first. Tested (retire, collect, unpark; one
  collection); collection-first is the control.
- S3. The live admission was a copy of the start-up one. Now `_admit_quick_visualizer(..., defer_expanded_ready=True)`
  itself: same gates, unit choice, outcome record and "exception" outcome; a gate's refusal before construct is now
  recorded as the outcome too (the live route logs it).
- S4. Tests added: the expanded display evaluated after the unpark (control: no finish), the presence stage before the
  unpark (control: the stage moved after it, observed by order), only a presence plan exempt from the kept-owner check
  (control: an exemption for every plan keeps a mismatched owner), "no unit chosen" and "family not effective" ending
  with no owner as a fresh start would, with their log lines (control: both family gates bypassed admits one), and a
  construct raising at the stage level as the logged rebuild (S1's live tests).
- S5. The real owner is built here (offscreen, through the real `construct`; with no process supervisor its first
  configure runs in process). It was not freed after a live retire: the engine-worker configure failure logged the
  exception object, whose traceback frames hold the owner through the link's `on_lost`, for as long as a handler keeps
  the record (pytest's capture does; the app's queue drops it after writing). Fixed: the message is logged, not the
  exception. Tested: three real on/off cycles with the collector disabled, every retired owner gone by weakref; logging
  `exc` again fails it; a unit that keeps the detached owner is the second control.
  Not proved: the engine-worker path (a configured `EngineWorkerLink`, its `start(on_failed=...)` closure, the
  `set_view_source` lambda after `link.retire()`), which needs a process supervisor spawning a worker process; the
  double- and middle-click admission closures are cleared by `retire` on both routes and covered by the in-process test;
  the shared beat engine is not owned by the owner.
- S6. Notes, not changed: the `[VIS_ROUTING]` trace is emitted once per generation, so a live admission is not traced
  there (the live route logs its own line); the engine worker's stop of the old session is sent without waiting before
  the new owner's configure (ordering unproved); a deferred topology change during the session can make the live unit
  choice differ from a fresh start's until the deferred replay rebuilds.

## L3-e as built

- **Finding: already live at the close, no product change.** Every Fullscreen overlay option is one leaf of the
  Visualizer section (`fullscreen_overlays`; the Visualizers tab writes the whole map), classified `VISUALIZER_HUD`
  since L2-b. At a kept close, after the unpark, `apply_live_expanded_overlays` runs `_publish_expanded_overlays`, the
  route a fresh takeover's creation uses: the owner's display style (`set_expanded_display_style`, an in-place
  fade-through when drawn display-wide, kept for the next expansion when collapsed), the scene's overlay config (every
  option: corners, offsets, scale, text box, font, Now Playing parts, seek bar, opacity adjustments, hover reveal, child
  geometry, the Volume OSD placement), the preset name (no reveal) and the Media model.
- **Still held while the dialog is open** (`PARKED_DEFERRED_GROUPS`): the style fade runs on the owner's transition
  clock, which does not run while parked, so an overlay edit presents at the close, not per edit. The engine's
  `settings.changed` route stays off while a session is open (L2-c).
- **Still a rebuild:** an overlay change whose start value is absent or not a map (fails closed in `classify_changes`),
  and any close with another unclassified reason.
- **Proved** (`tests/test_settings_live_overlays_l3e.py`): the real Visualizers tab (never-shown dialog, real store)
  classifies a display-style, font-size and seek-bar edit made through its own Fullscreen page as `VISUALIZER_HUD`
  alone; on the real manager with the REAL owner class (rendering edges stubbed as in L3-d), the kept close ends with
  the owner's style equal to `resolve_display_style` over a fresh `get_widgets_map`, its fade-through begun once and
  only after the unpark, and the scene's overlay config equal to `resolve_expanded_overlay_config` over the same
  snapshot. Negative controls: the table without the entry (both gates fail: refusal and rebuild), the overlays apply
  skipped (the owner keeps the old style under a store naming another), the apply moved before the unpark (the fade
  begins on a parked owner).
- **Not proved.** The real fade-through's frames, the QML overlay drawing, and a display-wide card on a real display.
- **Side defect, fixed 6 Dec (`aa407b412`).** Without a session, `ScreensaverEngine._on_settings_changed` handed the
  owner only the display style on a `fullscreen_overlays` change; it now publishes every option through
  `DisplayManager.apply_live_expanded_overlays`, the route a takeover's creation uses.

## L3-c as built

6 Dec failure correction: `reinitialize_sources_in_place` reports success only after invalidation, cache clearing,
source/queue build, prefetch replacement and refresh admission succeed. Invalidation/cache/build exceptions are no
longer swallowed. The failing stage is logged at ERROR and raised to the existing Settings-close recovery, which keeps
the pending source change for reconstruction. After successful invalidation the old prefetcher is detached; failed
invalidation retains its owner reference and does not claim that cancellation succeeded. No new recovery path or retry
timer is introduced. Tests inject all three formerly swallowed failures and drive a real replacement failure through the
session close. Direct source events also request the existing generation-checked, later-GUI-turn reconstruction with
kind `sources_reconfiguration_failed` on refusal or exception; they do not leave recovery to EventSystem's exception
logger. Source edits arriving while reconstruction is queued are deferred into the current store image. The shared
cache/prefetch bootstrap also raises its initialization failures at ERROR; a persistent build failure cannot be
converted into successful startup or replacement with no prefetch owner, or acknowledge a pending source change.
Initial/replacement engine initialization retains its existing failure/quit policy.

- **Design choice beyond the ruling: the net keys, not the deferral flag, decide a source change.** The engine's source
  route sets `_sources_changed_during_settings` on any `sources` write while Settings is open. With a change record the
  close now decides from the NET changed keys (`settings_session._image_sources_changed`): a reverted folder edit or a
  dialog-only key settles the flag and rebuilds nothing, because the running sources are already what the store names.
  Without a record the flag still decides (the rebuild, as before).
- **Sources were not live: now they are.** Before, any source write made the close a full rebuild. Every `sources` key
  the engine's initialisation reads (`folders`, `local_ratio`, `rss_feeds`, `rss_background_cap`, `rss_refresh_minutes`,
  `rss_rotating_cache_size`, `rss_save_directory`, `rss_save_to_disk`, `rss_stale_minutes`, the pool leaves and the
  whole pool map) is the `SOURCES` group; `sources.mode` is `DIALOG_READ` (no runtime reader). `SOURCES` is held while
  open (`HELD_FOR_CLOSE_GROUPS`, the per-edit drain's hold), and the kept close runs ONE in-place rebuild
  (`engine_handlers.reinitialize_sources_in_place`) while the Visualizer is still parked, before the snapshot and the
  unpark. Its steps are a fresh start's (`_initialize_image_sources` with a change pending, then
  `_start_rss_background_refresh_if_needed`); the engine's no-session source route uses the same function.
- **Released owners** (reference counting only): the prefetcher's in-flight work is invalidated (`clear_inflight`), the
  cache cleared, the prefetcher replaced and the old one dropped; the old RSS coordinator stopped through `request_stop`
  (late results rejected by identity) and dropped; the refresh timer stopped and deleted through `stop_qtimer_safe`, the
  teardown's route. All of this runs before anything is rebuilt, so it holds on success and on failure.
- **The refresh timer defect: real, fixed.** The source route neither stopped nor re-armed `_rss_refresh_timer`: a
  removed RSS source kept a timer, an added one got none, and a changed `rss_refresh_minutes` never reached it
  (`start_rss_background_refresh_if_needed` returns early while a timer exists). It is now stopped, then re-armed from
  the new coordinator and the stored interval, or not armed when no RSS source remains.
- **Side defect found and fixed: the prefetcher was never replaced.** `if engine._image_cache` tested a cache the route
  had just cleared; `ImageCache` has `__len__`, so it was falsy and the new prefetcher was skipped every time (the same
  test skipped clearing an already-empty cache). Identity checks now.
- **`engine_lifecycle.py:811` (the coordinator cleared without a stop): not a defect.** `teardown_display_runtime` has
  already stopped it (`request_stop`) and its timer before that line clears the field.
- **The `cache.max_concurrent` concern: withdrawn.** `build_image_prefetcher` reads it with the fresh start's clamp.
- **Media provider: now reaches `set_provider` from Settings.** `widgets.media.provider` is a family leaf of the Media
  instance (`FAMILY_RUNTIME_LEAVES`). The binder moves it, then the model's `apply_config` hands it to its Media and
  app-volume leases (`set_provider_runtime`): with a running owner, `set_provider(..., persist=False)`, which retires
  the old controller; without one, the configured provider. The store is never written by it. Media is not parked, so
  the change applies per edit while open, and at the close for anything outstanding.
- **Still a rebuild:** a failed in-place source rebuild (no valid source, or no queue from the stored sources), logged
  "Sources not reinitialized in place ...; full rebuild", with the source change handed on to the fresh start; an
  unknown `sources` key or a whole-`sources` write (not classified); a store with no change record; any close with
  another unclassified reason. A cache budget change (`cache.*`) is not a source key and still rebuilds.
- **Proved** (`tests/test_settings_live_sources_provider_l3c.py`, 15 tests):
  - Every stored `sources` key classifies.
  - The close: a source edit keeps the generation, with the rebuild once, parked, before the snapshot. It does so beside
    an appearance edit too. A failed rebuild is the labelled rebuild with the change handed on. A dialog-only key or a
    reverted edit settles the flag and rebuilds nothing.
  - The engine: with the REAL engine methods, the in-place rebuild equals a fresh start from the same store. That covers
    folders, queue contents, ratio, coordinator settings, prefetcher, and the refresh timer's state and interval.
  - The engine, releases: the old timer is stopped and deleted, and the old coordinator is stopped once. The prefetcher
    is replaced. With no source left, the rebuild fails.
  - The provider: on the real two-display manager, a session's provider edit leaves every display's Media model and both
    services on the provider a fresh bind reads from the store. The generation is kept and the store is not rewritten.
  - Negative controls: the table without `sources.folders`, then without `provider` (each rebuilds); the flag deciding
    alone (a reverted edit rebuilds); the old timer left in place (a refresh with no feed); a model that does not hand
    the provider on (the services stay behind the store).
  - Product mutations watched failing, then restored: the timer stop removed, and the close's source rebuild skipped.
- **Not proved:**
  - A real RSS coordinator or network: the coordinator is a double.
  - A provider switch against a live GSMTC owner: no owner runs in the tests, so the configured-provider branch ran.
  - The next rotation drawing from the new queue on a real display.

## L3-c audit (6 Dec)

Findings, each fixed with a gate and a negative control (`tests/test_settings_live_sources_l3c_audit.py`, plus two
provider tests in the L3-c file). Every gate was also watched failing under a product mutation, then restored.

- **M1. A late job of the old RSS coordinator could add to the new queue.** The startup callback and the background
  refresh job checked identity, then called the merge, which read `engine.image_queue` at the point of adding; an
  in-place rebuild between the two (no drain barrier, unlike the teardown) put the old coordinator's images in the new
  queue. Fixed: the merge and `drop_retired_rss_images` take the job's own coordinator and queue, work on that queue
  only, and re-check identity (not stopped, still the engine's coordinator, still the engine's queue) under
  `_rss_merge_lock`. The rebuild stops the old coordinator and clears the field under that same lock, so once it leaves
  the lock no old job adds or removes anything. The new queue is installed after that block, outside the lock: no old
  job can reach it, since each works on its own queue and fails the re-check. Gate: a deterministic interleave, the swap
  run after the callback's own check and again inside the merge before its lock; neither queue gets the image. Control:
  the pre-audit route (no job identity) puts it in the new queue.
- **M2. The close cleared a deferral it had not set.** A flag already set when the session opened meant the running
  sources were behind the store before it. The session now records it at open (`sources_deferred_at_open`). Choice: such
  a flag is served at this close, rebuilt in place, or handed on by the rebuild when that fails. When the sources still
  wait for their first initialisation (`_image_sources_waiting_for_display`), nothing is rebuilt and the flag stays for
  that initialisation. Control: without the open record, the same close clears the flag and rebuilds nothing.
- **S1. The store-reload sentinel was not counted.** It now counts as a source change. A net key the classifier's table
  does not name keeps the deferral standing, and so counts as a change. Choice: an unknown key does not by itself start
  a source rebuild when nothing was deferred. Such a key makes the close a rebuild anyway (`classify_changes` fails
  closed).
- **S2. A stopped coordinator's pass still ran `cleanup()`.** Its successor may already index the same cache folder, and
  `cleanup()` deletes files. It is now skipped once `request_stop` has been called (a check of the stop event, no new
  wait). Re-check: the first version also skipped `save_state()`, which went too far. `request_stop` is also set at a
  shutdown and a full rebuild, so a stopped pass lost its fetched images' index rows, its rejected addresses, and what
  its session rotation retired. Retired images came back into the pool, and the successor could not rotate again in that
  process. A stopped pass now saves its progress again. The 6 Dec overlap repair commits only instance-local changes
  under the cache's stable OS sidecar lock before atomic replacement; a late stopped pass cannot replay its unchanged
  stale snapshot over a successor. Conflicting current disk rows win with a warning. Real retired-pass and successor
  completion orders retain URL/title/source, rejected URLs and retirement records. IO workers wait up to the existing
  three-second disk-lock budget; GUI calls try once. Failed writes keep local changes, with no promise of persistence if
  the owner exits without a successful save. Corrupt indexes rebuild from retained metadata. Control: a non-stopped pass
  still also runs cleanup; no network/worker join or new cadence is introduced. See `tests/test_rss_cache_overlap.py`.
  The final save now returns an explicit acknowledgement. State remains `LOADING` through that commit and becomes
  `LOADED` only on success; denial, timeout or an unexpected save exception leaves `ERROR`, with no success log. Both
  active and stopped passes release transports and the pass lock while returning any valid acquired images.
- **S3. The failure comment in `reinitialize_sources_in_place` was false.** `_build_image_queue` installs its queue
  before it can fail, so "the previous queue is kept" was not true. Now it is: the old queue is restored, any
  coordinator the failed attempt started is stopped under the merge lock, and the outcome is logged at error level. What
  remains running is named in the log: the old queue, with no folder source, no RSS coordinator and no background
  refresh. A Settings close then takes the rebuild; a direct source event requests the same generation-checked
  reconstruction on a later GUI turn. Not built into a local: `_initialize_sources` and `_build_image_queue` write the
  engine fields as they go, so a local build would mean splitting the fresh start's own methods.
- **S4. Provider divergence on a retired owner was silent.** `set_provider_runtime` puts the owner's old provider back
  on the lease when the shared owner refuses (`set_provider` returns False when retired). The model now reports
  `live_apply_divergence()` after a provider move, and the family binder raises `LiveApplyUnavailable`. The family apply
  fails, so the close rebuilds; the store is not written back. Control: without the check, the close keeps the
  generation with the services on the old provider.
  - The retire check: the controller's `retire()` unsubscribes synchronously (`stop_event_observation` advances its
    observation generation and drops the callbacks under its lock). A delivery already posted to the UI thread still
    passed the owner's fence, because a provider switch does not advance `_owner_generation`. Fixed: the deliveries
    carry the provider generation, and `_handle_dirty_edge` and `_on_observation_established` reject a mismatch, counted
    in `stale_event_rejections`. Control: the owner generation alone admits the left provider's edge.

Source ownership corrections (6 Dec):

- A successful source stage is acknowledged by the session before appearance runs. A later appearance refusal does
  not request a duplicate source rebuild; refusal before the source stage and failed source stages still hand the
  change to restart, including journaled writes without an event flag. Stopped sessions serve a pre-existing change
  once when sources exist, or retain it for first initialization when sources are waiting. Focused proof:
  `tests/test_settings_live_sources_provider_l3c.py`.
- Foreground normal/previous-image jobs and delayed monitor handoffs reject a replaced queue even when the runtime
  remains. Failed-candidate replacement uses the admitted queue, never its successor. A rejected completion releases
  its existing image-change claim, a rejected handoff only its monitor's pending work. Already displayed frames stay;
  explicit Previous still navigates the bounded viewing history. `tests/test_image_pipeline.py` covers worker start,
  completion, stagger and candidate failure, with unchanged-source controls.
- Prefetch construction failure now raises with its stage logged, preserving the source-change request for the existing
  runtime recovery; the invalidated old prefetcher is detached before construction. See the L3-c failure contract above.

## L3-a as built

Turning an ordinary widget family or one instance on or off in a Settings session is applied by the close; the
generation is kept.

- Classification (`engine/settings_live_apply.py`, its own block): group `FAMILY_PRESENCE` for
  `widgets.family_activation.<family>` (every catalog family but the Visualizer's, `PRESENCE_FAMILY_IDS`) and
  `widgets.<instance>.enabled` (every instance an ordinary adapter presents, `PRESENCE_INSTANCE_IDS`). Both lists are
  plain data held to the catalog and the adapters by a test. The plan carried `presence_families` and
  `presence_instances`, so the stage touched only what flipped (retired by L7-b: the renewal replaces every instance). A
  Media flip (the family or the instance) also adds `VISUALIZER_PRESENCE`: the Visualizer requires the Media family and
  binds the Media model. Every other leaf keeps its own class, so a leaf the table does not name (position, monitor,
  anything unknown) still rebuilds with the flip.
- While the dialog is open the hold is L3-b's (`PRESENCE_GROUPS` now names both groups): nothing is admitted or retired
  until the close, and on, off, on in one session is no change.
- The close (stage "presence", `DisplayManager.apply_live_presence` → `_reconcile_live_families`): on each live display
  the presenter is asked for its real bound set and for what a fresh bind of the swapped snapshot admits there
  (`OrdinaryFamilyPresentationBinder.admitted_widget_ids`: family effective, instance enabled, monitor route). The ones
  bound but no longer admitted are retired first, through the Edit-disable route (`retire_live_family_widget` →
  `retire_live_custom_layout_item` → `retire_widget`), then one reflow. The ones admitted but not bound go through
  `QuickDisplayPresenter.admit_live_family_widgets`: the committed resolvers `bind_families` keeps for the generation,
  the same initial geometry and policy (`_initial_geometry`), the binder's per-display batch (`admit_live_widgets`: the
  same adapter `build` arguments, inserted at the bind's build order), the bind's own per-widget wiring
  (`_bind_built_widget`, shared with `bind_families`: geometry binding, variant seeds, commit handler, preferred-size
  connection, stack order by build order), then one reflow; then the committed CUSTOM payloads for the admitted ones
  only (`apply_quick_committed_payloads(widget_ids=...)`) and the context menus. With a Media flip the Visualizer is
  retired before the families and admitted after them (L3-b's seams), so it is never bound to a retired Media model and
  its admission reads Media's new presence.
- Any refusal (a build the family refuses, an activation that raises, a retirement the presenter does not confirm)
  raises: the logged rebuild. The store is never written.

6 Dec assembly correction: live family re-enable previously interleaved each new card's build and activation,
reintroducing the construction/worker overlap that fresh bind's two phases avoid. The batch now builds and records
every newly admitted presentation before activating any of them in fresh-bind order. A build failure starts no new
activation on that display; an activation failure leaves all built presentations owned for teardown. Existing live
families remain unchanged. Real hidden two-display Clock admissions with a real ThreadManager prove ordering;
a second-display partial build failure reaches the logged rebuild and completes actual manager cleanup. This is
ordering/ownership proof, not a claim to reproduce or certify the historical native QML hang.

6 Dec freeze-boundary check: on real hidden displays, retiring Clock2 or Media at a Settings close and retrying
`gc.freeze()` while at least one sampled retired Python owner per display is still alive does not pin the sampled graph
(presentation/model/overlay/card and any admitted shadow). Some Python QML-item wrappers already disappear before
freeze; the test does not claim all graph members survive to that point. After Qt delivers deferred deletes, every
tracked weak reference is gone before any unfreeze or additional collection. This establishes reference-count release
for these paths and does not justify changing the GC schedule. It does not establish release for active network-provider
callbacks or engine-worker resources; the bounded mixed lifecycle/early-reveal gates retain their separate scope.

6 Dec correction: layout bookkeeping alone did not preserve paint order. A live-admitted card and its external
shadow were last siblings, and the host's semantic-input list retained creation order. The presenter now projects
the binder's order through `OrdinaryWidgetPresentationHost.set_widget_stack_order` after admission. It reorders only
siblings under their existing parent, preserving foreground layers and z values; no render-loop work or stored
ordering state is added. The L3-a tests compare actual Quick card/shadow sibling order and host input traversal
against a fresh start, with test-owned presence switches. A retired, missing or unbound live presenter explicitly
refuses reconciliation instead of silently supplying an empty wanted set. The reconcile's bound set is the
presenter's geometry-binding list; the binder computes the desired admission set. Native overlap pixels and actual
pointer delivery remain distinct from this retained-item order proof.

Still a rebuild, and why: the shared Steam switch (`widgets.steam.enabled`, read by the Steam instances' configs and
runtime services; not classified, so it rebuilds), `spotify_volume` and `mute_button` (drawn by the Media card, not
bound instances), any flip together with a leaf the table does not name, and a flip on a display whose presenter has not
bound this generation.

Release: a retired instance's presentation, model, retained host item and runtime services are released by the
Edit-disable route; its presented inputs go with it (`retire_widget` pops them). The QObjects are freed by Qt's deferred
deletion on the next event-loop turn and then by reference counting, with no collection: three off/on cycles of the
Media instance with the collector disabled, every retired object (presentation, model, host item, Media services) gone
by weakref after the posted deferred deletes are delivered (without delivering them, 36 stay: they are `deleteLater`
objects, not cycles). Control: a binder that keeps the retired presentation keeps it. The close's one collection still
runs after the retire (L3-b's `_collects_after_the_retire`, now for both groups).

Not proved: a Media flip with a running Visualizer owner (the rig switches the Visualizer off; the order is by reading);
the style fade that waits while the Visualizer is parked (by reading, the family route calls no style setter and the
expanded display is evaluated after the unpark, through `finish_live_presence`; no spy test); pixels; families whose
activation would start network services (only Clocks and Media are driven).

Tests: `tests/test_settings_live_family_presence_l3a.py` (22). Classification and its table control; the table equals
the catalog and adapters; unnamed leaves with the flip rebuild. An instance enable, a family re-enable and an enable
over a committed CUSTOM payload each equal a fresh start (a second real `DisplayManager` bound from the same store);
controls: a close that skips the stage, an admission out of build order. A disable leaves nothing (family, item, stack,
geometry, services); control: the stage skipped. On/off/on replaces nothing; control: no hold. A refused admission and a
refused retirement are the logged rebuild; control: a swallowed refusal. The release count and its control; the
collection after the retire. Watched failing under a product mutation: skipping the payload hydration fails the CUSTOM
gate.

## L3-g as built

The Edit commit route (`QuickCustomLayoutOwner.save` → `commit_custom_session` → `_live_commit_topology_reason` →
`_promote_live_geometry_commit`), one route, no second one.

- New admissions: none reach an Edit Save on today's code, so none were routed. Every session item is admitted from a
  bound widget with `baseline_enabled` from the store (`_admit_ordinary_items`) or `True` (the Visualizer and its parked
  profiles). `current_enabled` is only ever set to False (`apply_remove_action`), back to the baseline
  (`restore_baseline`) or to its own earlier value (Undo). A bound widget whose store says off needs the store to change
  under a running generation, which the Settings close now applies (L3-a, L3-b) or rebuilds, and the dialog is modal.
  `_presence_change_live_commit_is_coherent` still refuses a `baseline_enabled` False item (unreachable).
- What an Edit Save still rebuilt for, found on today's code: an ordinary widget moved to another display by its
  gesture and then closed (X) in the same Edit. `_presence_change_live_commit_is_coherent` refused any presence item
  whose display moved, so the Save asked for `save_continue`, though the store it had just written turns the widget off;
  until then the moved card stayed on the other display, its family still bound to the first. Now
  (`_retires_a_moved_ordinary_item`) such an item, when the move is exact (the source presenter still owns the family
  and the target host holds that very retained item), is a retirement: it is skipped by the topology pass and the
  promotion retires it through its source presenter (`retire_live_custom_layout_item`), which retires the moved card
  where it is. Its stored display and route are values of a widget that is off.
- Still a rebuild, and why: a Visualizer moved and then closed (its owner transfer is atomic in the gesture, so a live
  retire is likely sound, but no rig drives it: not changed); an inexact ordinary move; a monitor route that differs on
  an item that kept its display (moved away and back: the commit narrows the stored route, which changes where a fresh
  start shows the widget; not analysed further); a slot transaction's explicit deferral; a corrupt retained runtime.

Release: the retired family, its model and its retained item die by Qt's deferred deletion and reference counting, with
no collection (weakrefs, collector disabled, after the posted deferred deletes).

Not proved: pixels; the Visualizer case; more than one item moved and closed in one Save.

Tests: `tests/test_custom_layout_live_commit_l3g.py` (4), on the two-display Edit rig (two real clock displays, the
real owner, a real store; the clock is test-routed to the first display). Moved then closed: no reload, the store says
off, nothing of the clock remains on either display. Controls: without the new case the Save asks for `save_continue`
and the card remains; an inexact move keeps the existing classification. The release count. Watched failing under a
product mutation (the case disabled): the gate and the release test fail with `save_continue`.

## L7-a as built (7 Dec)

Closed 7 Dec. Every default leaf, written once through the real store, keeps the generation at the exit or is the
labelled rebuild (which displays are shown); `tests/test_settings_live_every_leaf_l7a.py` holds every leaf to that
(a leaf whose kind of value the store normalises away is judged by the store key its section reports; a mutation that
drops a real entry is named).

- The photo rotation's own settings are `PICTURE_ROTATION` (nothing for the close; the generation is kept):
  `timing.interval` (the engine's route sets the rotation timer's interval; a stopped timer stays stopped),
  `display.mode` (the photo scaling Fill/Fit/Shrink: the route sets `DisplayManager.display_mode`, which
  `snapshot_processing_descriptors` reads for every picture), `queue.shuffle` (the route sets the queue's switch) and
  `display.same_image_all_monitors` (every load reads the store). The engine's `settings.changed` route applies the
  first three as they are written, a Settings session open or not. Each applies from the next picture; the current
  picture keeps its scaling until then (a re-shown picture would run a transition: a display publishes without one
  only when it has no image). Lead's ruling, 7 Dec: a photo setting applying from the next picture is the live
  behaviour; the full teardown for it is waste.
- `LABELLED_REBUILD_KEYS` names the rebuild explicitly, with the reason the close logs: `display.monitor_bindings` and
  `display.show_on_monitors` (the store reports the former for a `show_on_monitors` edit) change the display windows,
  the compositor the renewal keeps.
- Tests: `tests/test_settings_live_picture_rotation_l7a.py` (the real engine route bridged to the real store, the real
  display manager and session: applied while open, the close keeps the generation, the next pictures' descriptors carry
  the new scaling; controls: without the entries the close rebuilds, without the route the kept generation keeps the
  old scaling; the displays shown classify as the labelled rebuild).
- Interaction Mode (`INTERACTION`): `DisplayManager.apply_live_interaction_mode` pushes the effective mode (the
  Dashboard's forced one included) to every kept input controller and rebuilds the menus, as the context menu's own
  toggle does, per edit and before the close's renewal admits the cards
  (`tests/test_settings_live_interaction_mode_l7a.py`, both profiles, with a control and a mutation check).
- Pixel shift (`HUD_PIXEL_SHIFT`): `_apply_quick_hud_presentation` now holds dimming, pixel shift, halo and glow in the
  fresh bind's order and the bind calls it too; the auxiliary controller's setter is re-callable (an identical
  configuration neither stops nor restarts its timer) (`tests/test_settings_live_pixel_shift_l7a.py`, against a fresh
  start, with a control).
- Stacking (`STACKING`): `QuickDisplayPresenter.set_stacking_enabled` on every kept presenter from the swapped snapshot
  (`DisplayManager.apply_live_stacking`): on, one reflow; off, each ordinary card on its unstacked base rectangle;
  CUSTOM and fixed cards untouched. Edit's child collision preference (`EDIT_READ`: read from the store when Edit
  starts, refreshed by an active session) and the Widget Opacity meaning marker (`STORE_MARKER`: the store's load and
  import bridges) have nothing to present (`tests/test_settings_live_global_leaves_l7a.py`: two clocks on one anchor,
  both directions equal to a fresh start, controls and a mutation check).
- Family leaves (`RENEWED_FAMILY_READ`, audit 7 Dec): every leaf of an instance's section that its config, model, card
  or runtime service reads at admission (`_ADMISSION_READ_LEAVES`, exact leaves per instance) is held while the dialog
  is open and carried by the close's renewal, which retires each instance with its services and admits it from the
  snapshot. The renewal now retires on every display before it admits on any (`_reconcile_live_families`): before,
  one display at a time, the other display's old lease kept a shared runtime owner alive and the renewed lease joined
  it (Gmail kept its first config with a warning; System Stats refused a lease with another sample interval, which
  turned the renewal into the full rebuild). Leaves no runtime code reads are `INERT_LEAVES`
  (`core/settings/session_changes.py`): Gmail's `account_slot`, Reddit's `exit_on_click`, the Clock's `shared_tick`,
  the preferred sizes no card reads. Tests: `tests/test_settings_live_family_leaves_l7a.py` (fifteen instances, one of
  each kind, with every leaf changed in one session against a fresh start; every instance's tabled leaves held to its
  default section; System Stats on two displays with a real ThreadManager, its owner rebuilt at the new interval; every
  retirement before any admission; the inert leaves; controls. Mutation check by hand, 7 Dec: the per-display order
  fails both ordering tests).
- Transitions: `type`, `random_always` and `pool` join `activation` in `TRANSITION_MENU` (read by every rotation and
  request, `_transition_rotation_pool` and `resolve_quick_transition_spec`; the menu rows rebuilt by the apply).
  `durations` and every transition's own section are `TRANSITION_READ` (read by every request; the idle warm-up and the
  run geometry are keyed by the resolved parameters, so the next transition runs them); the global `duration_ms` is the
  Transitions tab's alone (`DIALOG_READ`). Side defect fixed with it: the C key's cycle started from a cursor synced
  only when the engine started, so after a Settings edit of the type it cycled from the old one; it now starts from the
  stored type (`engine_handlers._sync_cycle_cursor`), as a fresh start does. Tests:
  `tests/test_settings_live_transitions_l7a.py` (the rotation, the menu rows and the next request against the store,
  controls without the entries, the cycle against a fresh start's cursor with its control and a mutation check).
- The shared family sections are `RENEWED_FAMILY_READ` too: `widgets.steam` (`enabled`, the Friend Pulse adapter's
  switch; `privacy_mode`, `refresh_minutes` and `show_connection_info_icon`, read by the Steam cards' configs and the
  Friend Pulse and Games You Follow services) and the Feeds family's `refresh_minutes` (every feed service's cadence).
  The layout slots (`widgets.layout_slots`) are read by the slot save and load actions when used
  (`LAYOUT_SLOTS_READ`). Tests: `tests/test_settings_live_shared_sections_l7a.py` (against a fresh start; the Steam
  switch takes Friend Pulse out at the close; the renewed feed services carry the new cadence; controls).
- The Visualizer's `mode_activation` and `expanded_display_requested` are `VISUALIZER_ADMISSION_READ`: read by its
  admission (`construct` resolves a disabled stored mode to its substitute and builds the owner's settings model, whose
  activation the double-click cycle and the menu's mode rows read; the takeover's readiness edge reads the stored
  request and the capability from the store), so the renewal's new owner carries both. `when_nothing_plays` (26 Dec) is
  a third: `construct` tells the new owner before it follows playback. Held while the dialog is open, and carried by the
  presence with a Visualizer switch flip (they were L3-b audit M1's real unnamed leaves). Tests:
  `tests/test_settings_live_visualizer_keys_l7a.py` (the running mode disabled: the renewed owner is what `construct`
  builds over the store, the menu offers the stored activation, the cycle skips the disabled modes; the request both
  ways equals a fresh start's readiness; controls: the session-start snapshot's owner, an owner holding the start's
  activation, a renewal reading the start's request, and without the entries the close rebuilds).
- Read at use: the resample filter and sharpening are `PICTURE_ROTATION` (each picture's processing request reads them,
  `image_pipeline._get_display_quality_settings`, and the derivative's cache key carries both, so the next picture is
  processed with them and nothing prepared before is reused); the hardware gate `display.hw_accel` is `TRANSITION_MENU`
  (every rotation and request, the menu's Random row, the C key's cycle); 3D Detail: `scene3d.transitions_detail` is
  `TRANSITION_READ` (every transition request resolves the tier into a 3D transition's `detail`), the general,
  Visualizers and per-mode tiers `VISUALIZER_ADMISSION_READ` (`_visualizer_presentation_kwargs` at the admission).
- Read only at the process's or the engine's start (`NEXT_START_KEYS` in `core/settings/session_changes.py`, group
  `NEXT_START`): the graphics backend and the
  surface format (read before Qt exists), the worker processes, the image cache's budget and concurrency, the prefetch
  depth and the queue's history. Traced 7 Dec: the full rebuild applied none of them for their own sake (its fresh start
  re-reads the cache and the queue only when the sources changed; `workers.image.enabled` is read again when a worker
  role restarts; `_load_settings`, which reads the prefetch depth, runs only at the engine's start), so its teardown was
  waste. The close now keeps the generation and the store holds them for the next start; L7-c labels them from the same
  set. A source change applied in place at the close re-reads the queue's history and the cache's budget and
  concurrency, as a fresh start's source initialisation does.
- Side defect fixed with it: the in-place source rebuild (`engine_handlers.reinitialize_sources_in_place`) claimed a
  fresh start's steps but only cleared the cache and replaced the prefetcher over it, so a cache budget changed with the
  sources kept the start's (and the new prefetcher's pending-byte budget, derived from the cache's, with it). It now
  rebuilds both through the fresh start's own construction (`_initialize_cache_prefetcher`). Test:
  `tests/test_settings_live_sources_provider_l3c.py` (the budget changed with the sources equals a fresh start's;
  control: the old route keeps the start's budget).
- Tests: `tests/test_settings_live_display_keys_l7a.py` (the next picture's quality and its cache key, the rotation pool
  without the gated transitions and the menu rebuilt, the transitions' tier in the next request, a Visualizer tier in
  the renewed owner against a fresh start, the start keys held with the generation kept; controls without the entries).

## L7-c as built (7 Dec)

Closed 7 Dec. What Settings stores at once but runs only from the next start says so, from the set the exit classifies
by: `NEXT_START_KEYS` now lives in `core/settings/session_changes.py` (the engine's classifier imports it; the dialog
reads it there).

- The one control that writes such a key, the Graphics Backend row, carries `NEXT_START_NOTE` ("Applies At Next
  Start") from `ui/settings_outside_effects.py`; no other Settings control writes one (the GL bits, triple buffer,
  workers, cache and queue history have no control).
- Import Settings can change any of them: `run_settings_import` reads `next_start_values` before and after the import
  and, when they differ, adds `NEXT_START_IMPORT_NOTE` to its result.
- Reset To Defaults adds nothing: the backend row shows its own note, and no control shows the other keys.
- Tests: `tests/test_settings_next_start_labels_l7c.py` (the real Display tab's note; the real import flow over a real
  store with the popup's modal loop stubbed: a start key changed says so; controls: an import that changes none says
  nothing, and with the key taken out of the set the same import says nothing; every start key is `NEXT_START` at the
  exit).

## L7-b as built (7 Dec)

Closed 7 Dec. Code the exit's renewal made unreachable is retired; the routes that still run are kept.

- Every kept close carries a plan (a no-change close its empty one) and applies it with `renew`, and the per-edit path
  holds presence, geometry and what the renewal carries. So nothing reached: the plan-scoped family reconciliation
  (`DisplayManager._reconcile_live_families` is now the renewal's retire-all, admit-all only), the geometry stage's
  instance reconciliation, Visualizer admission retry, display transfer and local retirement (`apply_live_geometry`
  now only refreshes the stored payloads and layout: the renewal admits the Visualizer through the start-up's own unit
  choice over the same snapshot), the plan's per-owner fields (`presence_families`, `presence_instances`,
  `geometry_instances`, `visualizer_leaves` and its `_preset_reference_leaves`), the renewal's "manager is retired"
  check (the close applies only to the session's own generation, and a retired manager is dropped from the engine in
  the same call), and the kept close's plain unpark (`settings_session._after_dialog_destroyed`: without a plan the
  generation is not the session's, which stays logged critical).
- Kept, not superseded: the Settings restart glue (stop, open, restart after the dialog) is the route for a display not
  yet initialized (`use_session_route`, Contracts; Diagnostic builds and restricted desktops left it on 16 Dec, R-291),
  and the full rebuild's restart after a close is the logged recovery; the destruction barrier stays with both.
- Tests adapted to the retired scoping, with controls: the geometry stage alone moves no owner (the renewal places
  it), a binding-only change and the switches classify to their groups, a preset reference change is a look change the
  renewal carries (control: without its table entry it rebuilds), and the stage-skipping controls patch the new
  signature (`tests/test_settings_live_arrange_geometry.py`, `..._family_presence_l3a.py`,
  `..._visualizer_presence_l3b.py`, `..._mode_switch_l3d.py`, `..._apply_l2b.py`).

## L7-d (7 Dec)

Closed 7 Dec. The target design's status now states the admitted routes (Dashboard and ordinary saver on the interactive
user desktop), what keeps the stop-and-restart route (a display not yet initialized, and until R-291 Diagnostic builds
and restricted desktops; CONFIG has no generation) and the evidence limits (hidden focused tests against a fresh start;
no physical-display, native-lifetime or frozen-build acceptance yet). `Spec.md` (Lifecycle, the wallpaper coordinator),
`Docs/Contracts.md`, `Docs/Architecture/Compositor_Architecture.md` (display power across the renewal),
`Settings_Theme_Architecture.md`, `Docs/Reference/Wallpaper_Pool_Selection.md` and `Architecture_Checklist.md` were
checked against the source and corrected where they described the close before the renewal.

The interrupted 5 Dec Settings batch's unread failures could not be located (no log, scratch file or transcript keeps
them); 7 Dec's runs of every Settings suite with the window and hygiene guards (121 files, 2927 passed, 1 skipped)
supersede them.

## Settings window checks (7 Dec, offscreen)

The lead's pass of "Settings window: remaining checks" (the L2-d visual checks included), with Display 1 off:
`tools/settings_borderless_capture.py --window-checks` renders the real `SettingsDialog` offscreen (it refuses any
other Qt platform) per theme over two operator wallpapers. It captures Revert Changes in its three states through a
stand-in link (three changes, nothing changed, `WHOLE_STORE_BLOCKER`) with their tooltips, the confirmation
(`build_revert_confirmation`), and Steam's Pinned Game with a test-owned long title. Evidence:
`.artifacts/evidence/settings/borderless_settings/20261207_window_checks/` (before) and
`20261207_window_checks_disabled_floor/` (after the fix below).

- Pinned Game: the box stays 304 px with the long title; its list opens to the screen's width (800 px offscreen) and
  shows the whole title.
- Tooltips: one line each (36 px high, 270-415 px wide), legible in both themes.
- Blocked against nothing changed: the same disabled look, the reason in the tooltip in plainly different words.
  Judged enough: both mean the button cannot be pressed now, a tooltip is how Settings gives a disabled control's
  reason, and new UI is not this item.
- The confirmation reads in the dark and the light theme over both wallpapers.
- **Disabled text, fixed.** About 70 of the 100 shipped themes put a disabled `OutlinedButton`'s label at 1.3-1.75:1
  (MSN Buddy Cloud measured 1.34 in pixels). Since L2-d round three (5 Dec) the compact and Sources roles take
  `control.ghost_action.disabled_text`, a dim ink at low alpha that nothing floored; before that their label kept the
  enabled colour. The theme projection now holds that role at 3:1 over the button fill (group, subsection and sidebar
  parents), polarity kept; an Off theme without an adjustment stays authoring identity (Matte Graphite keeps 2.46).
  Pixels after: MSN Buddy Cloud 3.00 and 3.29, Riviera Dusk (Glass) 3.61 and 3.50, the enabled label 11-14.
  `tools/theme_legibility.py` reports the role at its own floor, so the pack contract
  (`tests/test_theme_material_legibility_contract.py`) guards it; focused tests in `tests/test_settings_ink_polarity.py`
  (two material paths, with a precondition that reproduces the defect; controls: a readable ink and an Off theme
  untouched).
- **Side defect, fixed.** The standard role never dimmed: it had no disabled rule, so a disabled button kept the
  enabled colour and read as clickable (Gmail's Authorize while Gmail is unavailable, Steam's Refresh Steam Library
  while a refresh runs). The Settings root
  sheet now has `QPushButton:disabled` with the same role (`tests/test_outlined_button.py`, every role, with a control
  without the rule and one showing that a button's own disabled rule still wins).
- Not shown offscreen: native popup composition (DWM shadow, material) and the confirmation over a running display;
  they stay with the plan's box for a visible native window.

## Bounded native resource evidence

The synthetic-profile evidence is under `.artifacts/evidence/visualizers/spectrum/live_check/`:
`20261206_settings_l6_mixed/` retains the original eight-cycle record, failed summary and explicitly qualified
reanalysis; `20261206_settings_l6_reserved_mode/` contains the two subsequent mode checks. Both mode closes kept
the runtime generation and observed exactly one admitted owner mode request, first Oscilloscope and then Spectrum.
Implemented mode-edit gates passed and the product exited normally. The later warmed object-return sample is within
the existing budget and its top-type delta no longer has the catalogue colour/spec surge. It is not a repeated mixed
run, resource slope acceptance, total GPU accounting or physical theme-pixel proof. All ten authorized cycles are used.

The original whole-run private-memory and unfrozen-return failures remain evidence to attribute; later observations
do not replace them. Independent scoped receipts are
`.artifacts/evidence/settings/history_audit/20261206_milestone19_terra.md` and the preceding tool/theme receipts.
Current_Plan.md L6 owns remaining actions and limits. The observer itself retains cycle records, census rows and
retired-generation weakrefs; native frame provenance has its own bounded cache. Source ownership explains possible
costs, but no unmeasured diagnostic subtraction is treated as a passing resource gate.

Offline attribution (`20261206_settings_l6_mixed/resource_attribution.json`) retains the original failures. Session
cycle 1 changed unfrozen/frozen counts by +3,983/−2,763 (combined +1,220); cycle 7 by +8,244/−7,245 (combined +999).
Those offsets do not identify individual objects or pass the unfrozen-return budget. The recovery sample rose from
889.5 to 954.4 MB, then the next close fell to 903.2 MB; it is not proof of full release. Sampled retired native-object
counts are zero while invalid QWidget wrappers remain recorded. Retaining roots/bytes for remaining containers,
allocator high-water retention versus live allocations, total GPU bytes and total Beat/Capture instances cannot be
recovered from these aggregate records. No extra product repair or change to GC policy is demonstrated by them.
The focused memory-probe tests cover classification and weak-reference retirement, not product leak acceptance.

## Operator run review (6 Dec, 05:51:52–06:01:12)

The existing run was reviewed offline and preserved with SHA-256 manifest under
`.artifacts/evidence/settings/operator_run_20261206_055152/` before rotating logs can overwrite it.
There were nine Settings visits: seven retained closes and two actual rebuilds (generation 0→1→2).
The rebuild refusals name `widgets.system_audio_osd.inactivity_ms` (05:52:54) and `transitions.activation`
(05:54:25). Family activation and three theme-only closes retained the display; preliminary `-> rebuild` with
`live_apply=planned` is not the final outcome. All nine opening phases report `open_writes=0`.

The operator reports a small whole-layout shift at Edit Save. Geometry logs place saves at 06:00:57 and 06:01:04;
no intervening generation replacement is recorded. Screen 1 uses DPR 1.5 and logical origin (2560,0); R-63 native
overscan is three device pixels at the top. Teardown reports logical window origin (2560,-2) and auxiliary pixel
shift (-2,4). The logged Visualizer draft parent remains identical before/after the commit attempt, but there is
no post-overlay-close painted-position receipt for it or untouched cards. Neither overscan nor pixel shift is a
proven cause. Fixed the same day (`dff65e814`).

Memory sampling is useful context, not allocation-root attribution: main private memory was 1050.5 MB at 05:52:10,
2361.6 MB at 05:55:10, 1460.2 MB at 05:59:10 and 2034.8 MB at 06:00:55. These 15-second samples mix dialog
construction, rebuilds, provider/cache work and editing; they are not matched settled close samples or a leak slope.
The fall from the peak rules out a simple monotonic-growth description, not a residual leak. No retaining-root or
allocation-site snapshot is supplied. Sampled SHM close/unlink failures are zero; worker PIDs change across the two
actual rebuilds. Qt capture contains four precise-timer downgrade warnings and no Qt errors; native fault capture
records normal open/close only. Keep timer warnings as a bounded investigation item, not an inferred geometry cause.
Settings persistence reports 45 writes, zero failures and no timeout; frame tracing reports no dropped records/write
errors and a clean drain. These observations do not close the earlier mixed-run resource gates.

Visualizer park/resume messages corroborate suspension during Settings. Dimming and the requested fullscreen
bold centered PAUSED indication remain deferred in Future_Work; remaining commit fades/races are active L4 tasks.

## Viewport clipping evidence (6 Dec, 13:47:29–13:49:54)

The complete current log directory and operator screenshot were copied offline to
`.artifacts/evidence/settings/operator_run_20261206_134954_viewport/`, with per-file SHA-256 manifest. Extruded Bubble
activates at 13:48:52; its next Edit Save logs parent (3088,219,752,883) at 13:49:00/01. Earlier saves log
(3088,241,752,861) at 13:48:12 and (3088,360,752,742) at 13:48:47; Waveform Ribbon activation is at 13:48:31. These are
timestamps, not proof of which earlier mode/viewport was healthy. Both Settings visits occur later (13:49:08 and
13:49:32) and retain display generation 0 on theme closes. Qt capture has zero messages; no native crash is recorded.
The screenshot establishes a visible content-clipping defect, not its introduction commit or ownership. Other modes are
unverified. Matching logged parent rects before/after commit and a zero geometry-mismatch HUD counter do not prove
camera, crop or rendered-body correctness. Operator follow-up: switching to another Visualizer and back repairs the
viewport; Settings was not opened before the defect. This makes reinitialization a concrete positive control. Verify the
switch leaves the relevant persisted geometry unchanged, then compare broken/repaired camera, viewport, crop and
admitted-publication state. It favors a live invalidation/reinitialization defect over an inherently unusable saved
viewport, but does not yet identify the stale state or prove which smallest reset suffices. Fixed in the core the same
day (`141d4c721`): a kept scene and a fresh one are pixel-identical on the hidden host.

## Paused commit architecture assessment (6 Dec)

**Decided (operator, 6 Dec), superseding the recommendation below:** Settings exit is a gentle partial rebuild that
reinitializes everything but the compositor with a fade-in; live edits while open stay teardown-free; the full teardown
is only the critical fallback; no warm Visualizer resume. The lead's decision on owners and GC is in `Spec.md`,
Lifecycle, and the closed boxes at the end of this document. The text below is the pre-decision assessment, kept for its
owner inventory.

Recommendation: preserve the current foundations and favor an explicit paused Settings transaction with changes
batched at close, rather than expanding exhaustive while-open live previews now. Dim the retained display and
show bold centered PAUSED in normal and fullscreen if this presentation is admitted. The pause overlay is a
presentation policy, independent of whether affected widgets are updated or replaced. The current park reasons,
Settings journal/persistence/Undo, editor ownership, generation fences and scoped retirement remain valuable.

Retaining the display window/compositor and wallpaper while replacing widget presentations is technically
plausible: presenter family retirement/admission and Visualizer retirement/admission already exist. It is not
an existing complete widget-generation transaction. Family models/providers, Visualizer worker/capture, scene
references, interaction/menu ownership and queued callbacks must be reconciled explicitly; retaining wallpaper
pixels alone does not prove a legal retained compositor or unchanged transition state. Avoid a second background
window, screenshot-based substitute, duplicate provider owners or hidden live retired work.

Prefer keeping all owners for unchanged visits and existing proven scoped updates for changes; replace only
capabilities whose update cannot be made coherent through the existing owners. A uniform presentation replacement
at changed-close is an alternative to evaluate if it materially reduces complexity, but it introduces broader
retirement, startup latency and resource churn. Do not assume it is cheaper or safe merely because a fade hides it.
Fade-in must wait for an authoritative current frame, and failure must not strand a permanent dim/black screen.

The observed viewport saves precede Settings, so rebuilding widgets only on Settings exit would not repair that
Edit interaction. Fresh admission with the saved geometry distinguishes a retained-state defect from corrupt or
incorrectly interpreted persistence; rebuilding can mask the former and reproduce the latter. Resolve this before
using the regression to choose an architecture. No rollback to an older Settings commit is recommended: the
current store/lifetime/theme/geometry fixes are independently valuable. No architecture implementation or
retirement-policy change is admitted by this assessment; Current_Plan owns the decision and proof requirements.

The operator clarifies the proposal as a gentle partial teardown/fade path. The mode-away/back recovery provides
an existing reinitialization behavior to study, without synthesizing a switch through an unrelated mode in product
code. A mode/component-local reset can be a deliberate transaction behind a held/dimmed compositor, with fade-in
after a current authoritative frame. It need not restart every widget, provider or display generation. Identify
which state reinitialization repairs before choosing the reset boundary; preserve unaffected owners and wallpaper.
This is a stronger concrete case for evaluating that local path, not evidence that every Settings close needs it.

## Live settings plan boxes closed through 7 Dec (moved from Current_Plan.md, 7 Dec)

The plan keeps open work only. These are the closed boxes as they stood, under their plan headings; the tests
they name are the proofs. Corrections made when they moved: `display.show_on_monitors` and Interaction Mode
rebuilding at the close are classification work for L7-a (L5-i accepted only the topology rebuild).

### Live settings L4: fades and the explicit generation fallback

- [x] L4-a Classify what still jumps outside the renewal's fade: the compositor-level stages applied at the close
  (theme typography, scene/card chrome, dimming, pixel shift, cursor halo, HUD and expanded overlays, transition
  settings, sources) and live edits applied while Settings is open (L2-c, seen behind the dialog). Bracket only a
  real jump through existing owners. Gate: each exit has exactly the renewal's lane fade and one Visualizer
  activation fade, never a second; a compositor change lands under the hidden lanes/parked Visualizer or is seamless.
  No new fade manager, latch repurposing or recurring observer/timer.
  Result: no jump, no product change. Every close-time stage (theme typography, chrome, renewal, geometry, unpark,
  presence, Expanded overlays, dimming/halo/glow, transition menu) lands with every lane gate and the Visualizer gate
  closed and PAUSED held: the reveal starts with the presence stage and the later ones run in the same call, inside
  its 300 ms hold. Dimming is the one stage drawn outside the lanes: per edit it is seen behind the dialog; held for
  the close (a widget theme or presence change pending stops the per-edit path), it steps once behind the held PAUSED
  dim, as every dimming change does. The Expanded overlays reach the renewed owner at its admission, so the close's
  republication retargets nothing (no style fade-through). The sources' in-place rebuild touches no display state and
  the rotation timer is the running one's. Pixel shift still rebuilds (L7-a). Live edits while open stay steps (A5).
  Proof: `tests/test_settings_exit_compositor_stages.py` (each stage recorded against the gates and PAUSED at the real
  hold, with a negative control; the renewed real owner's display style, with a negative control).
- [x] PAUSED and the dim hold until the renewed layer has faded in behind them (operator, 7 Dec: "when exiting
  settings the PAUSED+DIM should ideally last until the refade in is complete behind it"). Two phases on the start-up
  coordinator: the hold and the gates' 2.5 s under a held PAUSED and dim, then `RenewalFades.start_paused_lift`
  (`SETTINGS_EXIT.paused_lift_ms`, 1.5 s: lifting the dim brightens the whole screen, which the one-phase reveal did
  over 2.5 s, so gentler than the open's 600 ms). The re-freeze stays at the end of the whole reveal; a reopen during
  either phase cancels it and brings PAUSED back from where it stands; a start-up reveal still waiting goes from the
  hold straight to the lift. Proof: `tests/test_settings_exit_renewal.py` (phase order stepped, PAUSED at full through
  the gates, no freeze inside the lift, a reopen during the lift), the pixel test in
  `tests/test_settings_paused_overlay.py`; strips over the dark and bright wallpapers:
  `.artifacts/evidence/settings/paused_overlay/20261207_exit_paused_held_strip/`.
- [x] L4-b Interruptions of the renewal's fade (S): Settings reopened mid-fade, display power off or lock mid-fade,
  Edit/Custom Layout or the takeover glyph during the fade, the deferred re-freeze across a reopen or a replacement.
  Gate: never permanently hidden lanes or black, never a double fade, never a freeze while a session is open. Cases
  the owners already test (target, scene and device loss) are cited, not rebuilt. Held, no product change (7 Dec), in
  `tests/test_settings_exit_renewal.py`: a request during the fade-out is kept, the close renews once and replays it
  once onto the reveal, the next close freezes once after its own reveal; display power off during either reveal phase
  lets it finish behind the dark displays; off during the fade-out, the renewed owner inherits the power park and stays
  parked until power on (negative control: an owner that ignores the edge runs); Edit entered mid-reveal and its
  Cancel leave every lane shown; the takeover glyph mid-reveal uncovers with its own fade while the gate rises, and
  covers again by the takeover. Cited: a reopen during each reveal phase, process exit and cleanup during the fade-out,
  the freeze fenced to its generation, input held through the fade-out. A lock reaches the saver only as display power.
- [x] L4-d Audit the remaining recovery branches against existing tests/receipts (unknown classifier, a refusal
  before or after the unpark, structural change), now including the renewal's own refusal points and the fallback
  after a thaw (the teardown's thaw is a no-op; the replacement freezes at its reveal). Fill only missing negative
  controls for a named logged reason, later-turn destruction barrier and fail-closed retirement; do not rebuild the
  recovery path. Preserve R-49 ownership. Forced unknown-key native recovery and focused theme failure recovery are
  already evidenced; the renewal's refusals are in `tests/test_settings_exit_renewal.py`.
  Result (7 Dec, no product change): every stage of the one apply call (snapshot, chrome, renewal, unpark,
  presence, Expanded overlays, HUD, transition menu) refuses into one warning naming its stage and the close's
  `outcome=rebuild` line, parked again after the unpark (`tests/test_settings_live_apply_l2b.py`); each refusal
  decided before the apply (unknown key, outside-store note, unreadable store, another generation) is named in the
  outcome line; a teardown that raises takes the labelled lifecycle exit with no restart scheduled (R-49). A renewal
  refused part-way behind its closed gate leaves nothing running after the real cleanup, whose cancel ends its
  pending reveal (negative control); a refusal after the thaw collects and freezes nothing, leaving the freeze to the
  replacement (`tests/test_settings_exit_renewal.py`). Cited, not rebuilt: the later-turn destruction barrier is the
  one every rebuild takes (`tests/test_runtime_destruction.py`, the state-machine tests); the refusal only selects
  it. Left: "the manager is retired" in the renewal and the retired fence in the Visualizer commit are unreachable
  from the close (the engine drops its manager reference at retirement); the geometry stage's two refusals are
  L7-b's.
### Live settings L5: the Dashboard and the interactive saver

- [x] L5-b Close Dashboard acceptance from remaining L3/L4/L6 gates. Its interactive session route already exists; do
  not implement promotion again. Unsupported/restricted requests retain the documented labelled route. Closed 7 Dec, no
  product change: L4 and L6 are closed; the open L3 items (step 7 item 9) are not Dashboard gates. What is the
  Dashboard's own holds through the exit: the renewal keeps the display units (windows, window role, input controllers),
  the renewed Reddit and Feeds cards come back with the forced Interaction Mode as a fresh Dashboard start's do, and a
  renewed card's link opens in place with no exit (`tests/test_settings_dashboard_exit_l5b.py`, both profiles; control:
  the saver's cards admit no pointer and its link hands off and leaves). Cited: shared admission and the excluded routes
  (`tests/test_settings_session_l1.py`).
- [x] L5-d CONFIG (S): no runtime, so only the session's store semantics apply (journal, Revert, Undo); prove the
  dialog works without a display generation and shows no Revert control where there is no session.
  Done 7 Dec: through the real `main.run_config_session` with the real dialog (never shown) over a test-owned
  store: no display generation is bound and no session exists, so no Revert control; an edit saves at once and
  Undo/Redo put it back and forward through the store (`tests/test_settings_config_route_l5d.py`). Cited: the
  control's absence without a session (`tests/test_settings_session_l2d_revert.py`), Undo on a dialog with no engine
  (`tests/test_settings_undo.py`).
- [x] L5-i Audit geometry/topology and power/desktop events separately. Prove ordinary placement, viewport and monitor
  selection use retained retarget/reflow; monitor loss retires only unavailable owners where possible. Power/lock
  compose existing park reasons. Use full recovery only for a demonstrated device/context/owner incompatibility after
  local recovery is exhausted, with a logged reason; no unconditional rebuild for geometry or power events. A topology
  change deferred while Settings was open is replayed after the close's renewal: prove the two compose. Closed 7 Dec by
  audit, no product change and no new work (operator, 7 Dec: the plan is at close-out; no invented items). Power and
  display-off/lock compose the park reasons and never rebuild (`tests/test_display_power.py`, the renewal's power cases,
  `tests/test_settings_session_l1.py`). Placement, viewport, widget and Visualizer monitor moves and work-area changes
  are retained retarget/reflow. Accepted as they are, all working: a monitor added or removed, a resolution, DPI or
  primary change takes the labelled full rebuild (`monitor_topology`); a `display.show_on_monitors` edit and an
  Interaction Mode toggle rebuild at the close with the logged refusal (their classification is L7-a's). A monitor
  change deferred while Settings is open is replayed once after the close (state-machine tests); its rebuild starts
  during the exit's fade-in, so that rare exit's renewal is discarded and the rebuild's own start-up reveal follows; the
  end state is a fresh start. `PARK_REASON_COVERED` has no production setter (reserved).
### Live settings L6: resource and resume checks

- [x] L6-r Resource trend over repeated renewal exits (gates A1, A6, A9), once, short: owner and QObject/QML counts,
  Python and native heap, handles, Beat/Capture instances and GPU bytes through existing counters, frozen and
  unfrozen counts. Gate: no per-exit growth beyond explained caches; retired owners never in the frozen set. The
  structural half (weakref release without a collection, bounded counts over repeated exits, real-collector thaw and
  re-freeze) is landed in `tests/test_settings_exit_renewal.py`. The native half spent cycles past the exhausted
  ten-cycle budget (operator, 6 Dec: "fine by me, just don't bloat or over extend it in time duration"). Closed 7 Dec;
  no further runs.
  - [x] Census runs 6-7 Dec (display 1, `settings_l6r_census2`..`census7`): every per-exit retention named is fixed
    or was the census's own (the Media volume listener's COM class, R-270 findChildren, R-272 fenced deadlines, R-273
    pixel-shift cycle, R-274 the census's weakrefs, id() reuse and the outdated frozen gate); guards in
    `tests/test_lifecycle_hygiene_guards.py`. census7: Python heap after a close (tracked + frozen), product class
    instances (frozen included), QObjects, timers, handles, threads and GL counters flat across exits. The close
    collection runs behind the closed gates (94-106 ms, bound 150); a Settings request during the close opens Settings
    once it completes.
  - [x] Native heap residue (`settings_l6r_census8`, ten exits; `settings_l6r_heap2`, four exits with the default-heap
    walk): no owner. The default heap's allocated bytes are flat across exits (391.1, 387.5, 388.6, 388.7 MB) while its
    commit grows (+9.3, +5.6, +1.4, +1.6 MB; census8 +2.6 to +10 MB an exit): kept free space, because each exit
    frees one renewed generation (about 58 MB of blocks) and builds the next. No retired owner alive at any census, the
    Qt object tree flat, and offscreen every Quick item an exit creates is destroyed at the next. The walk's "survivors"
    were the next generation at reused addresses (R-275). Accepted as the allocator's.
  - [x] Gates (R-275): A1 judges the default heap's allocated bytes per exit (`HeapSummary`, a few ms; the lower of
    each exit's after-close and the next request's reading, so a decode in flight does not count) and private bytes
    less the heap's kept free space against the pre-cycle level; raw private is recorded. A9's heap after a close
    subtracts the runner's own records (about 350 of the 560 objects an exit census8 charged); the remaining ~200
    builtins an exit, with no product class rising, are inside the gate's tolerance over ten exits. The next Settings
    live check reports both readings (no run for them alone).
- [x] L6-a (superseded 6 Dec, history; its questions answered by L6-r) Attribute remaining resource evidence (gates A1,
  A6, A9). All ten native cycles are used; no further cycles or soak. Original mixed raw state and failed summary remain
  under `.artifacts/evidence/visualizers/spectrum/live_check/20261206_settings_l6_mixed/`;
  `settings_session_reanalysis.json` records explicit recipe corrections. The final two mode cycles passed under
  `20261206_settings_l6_reserved_mode/`: actual request targets/counts observed, both kept generation 0. These are
  scoped mode checks, not a replacement mixed-run resource acceptance.
  - [x] (Superseded by L6-r, 7 Dec: the probe's generations and the driver's rows are measured and subtracted, R-275.)
    Awaiting allocation-root evidence for the remaining object-return failures. Offline aggregate attribution is
    recorded in the readiness document and `resource_attribution.json`; no additional product leak owner is established.
    Preserve failed gates without unmeasured subtractions. Future source changes at a named boundary should add focused
    lifetime proof; no new native cycle/soak is queued. Historical context: Equal-catalogue publication is corrected:
    the warmed reserved cycle's top-type delta has no earlier theme-colour/spec surge. Its return is +1,470
    session-snapshot objects (+1,463 in the independent census), within the existing 3,000 tolerance. Original mixed
    cycles 1/7 and their warmed baseline excess remain failed evidence. Attribute these against
    `RoundTripMemoryProbe._generations` (retained weakref tuples), `SettingsSessionDriver.cycles`/census rows and
    `_NativeTracePublications` (4,096-entry cap, reset on stream change). These are source-proven diagnostic costs, not
    measured subtractions from the original gate; isolate any remaining product retention before altering owners.
  - [x] (Superseded by L6-r, 7 Dec: the renewal's private slope is the default heap's kept free space with allocated
    bytes flat, R-275; A1 now judges allocated bytes.) Attribute the whole-run private-memory slope (4.757 MB/cycle) and
    recovery's 954.4 MB sample. The kept-cycle fit (0.174 MB/cycle) is diagnostic only; it does not replace the original
    0.3 MB/cycle gate or prove that recovery released its memory. The reserved run's 867.8 -> 869.6 MB after-close
    values are two samples with warm-up, not a long-run fit. Reconcile bounded cache/driver costs before changing a
    runtime owner.
  - [x] (Superseded by L6-r, 7 Dec: Beat/Capture instances are counted by the frozen-inclusive product-instance census,
    flat across exits; GL counters flat; total GPU bytes have no counter.) Complete missing resource evidence through
    existing counters where possible: total GPU bytes and Beat/Capture instance counts are unproved. Stable canonical
    IDs do not count all instances. No second harness or IPC owner.
  Preserve the already exercised kept-close collection and separate recovery policy; their proof limits are in the
  readiness document. No GC-policy change or gate relaxation is justified by incomplete attribution.
- [x] L6-b First authoritative frame after the renewal (S, gate A7): one mode per renderer family, the fresh owner
  built parked and unparked at the close, and after the fallback: no stale frame, bar or geometry under the fade.
  Held already, no product change (7 Dec). The scene's Visualizer item is kept across the renewal and the renewed
  owner's identity can equal the retired one's (same mode, fresh engine), so the route alone would keep the retired
  frame and held history. The host binding's confirmed retirement clears the item's source
  (`discard_unowned_visualizer_admission`) before the new bind: the route unbinds, hides the card and forgets the held
  history. Proof: `tests/test_settings_exit_renewal.py` (spectrum, bubble, extruded_bubble on the real owner; the clear
  precedes the renewed bind and no later sync hands the retired bridge; negative control without the clear binds under
  the retired identity), `tests/test_native_visualizer_route.py` (a cleared source draws nothing until its own first
  frame; control: uncleared, the retired frame stays shown; the held history restarts). Geometry: outside CUSTOM the
  bridge refuses a snapshot of another record (`tests/test_qtquick_visualizer_render_bridge.py`). The fallback is a new
  runtime (new scene, item and route; `quiesce_for_retirement` clears the old item).
- [x] L6-c (superseded 6 Dec) settled delivery and dormancy against the original: no warm resume remains to compare;
  a renewed Visualizer is a fresh start's owner. No load run.
### Remaining Settings interaction cases

- [x] Side defect (seen 6 Dec, predates this work: 7377ce9c8, 30 Nov): the expansion-geometry test expected the card
  inset for Sphere and Extruded Spectrum. Stale: both are frameless viewport modes (no border,
  `presentation_geometry.py:224`), so their expanded inset is the 2 px gap; the test now derives the frameless list from
  the product's shell policy and keeps a card mode's border as the control.
- [x] Side defect (seen 6 Dec): the native-content card scan on `devcurve.py`. Stale, fixed with the debris box above.
- [x] Order-dependent reds (6 Dec, fixer): the lifecycle window and the Settings/Widget theme catalogues a Settings
  round trip leaves open are restored after every test (`tests/conftest.py`), the native core a hidden host loads is
  withheld from the two no-core contract files, and the two-display rig resolves its screen per call (a held QScreen
  wrapper went invalid after an earlier unit's windows retired; the C++ screen lives, the mechanism is not pinned and no
  product holder was shown to be reached after its window closes). Camera-activation stand-ins, the owner's framed-view
  control and the l3a/l3b geometry-leaf premise were stale and are migrated. No product defect found.
- [x] **Settings exit is a gentle partial rebuild (Decided, operator 6 Dec; landed `ddc2bb8d1`):** "the gentle partial
  rebuild after settings exit, which reinits everything but the compositor with a gentle fade in. The no teardown policy
  of just edits even across the displays unless critical as a fallback remains." Live edits while Settings is open stay
  teardown-free (L2-c); the full teardown is only the critical fallback. "No warm resumes other than for the
  compositor": the Visualizer never resumes warm after a Settings park. Same-mode re-activation is not a reinit (it kept
  Extruded Bubble's poisoned target), so it is not the mechanism. Decided (lead, 6 Dec): the partial rebuild composes
  the existing owners, no second generation: every family instance on every live display retired and re-admitted from
  the store's snapshot (`_reconcile_live_families`, the Edit-disable route and the fresh bind's batch) and the
  Visualizer retired and admitted fresh (`_reconcile_live_visualizer`), Visualizer out first and in last; display
  windows, wallpaper, photo transitions, image sources/queue and runtime data services stay (sources still rebuild only
  when they changed, L3-c). Widgets are held hidden through the swap and fade in gently once rebuilt. GC: thaw the
  revealed generation before the retirements (`thaw_for_runtime_retirement`, else the frozen retired owners' cycles stay
  pinned), one collection after the retirements and the dialog's barrier, freeze again only after the rebuilt layer's
  reveal, never while a session is open. A refusal anywhere is the logged full rebuild. Prove: no stale owner kept
  (weakrefs), resource bounds over repeated exits, first authoritative frame before the fade, no permanent hidden state
  on failure. Implemented (6 Dec): `DisplayManager.renew_live_presentation`, `apply_live_appearance(renew=True)`
  (`RENEWED_GROUPS` skipped; GEOMETRY keeps only its payload/layout refresh), every kept close renews (a no-change
  visit's empty plan). Coordinated exit reveal (operator, 6 Dec, after the first cut stuttered in and out: "Fade's for
  coming back should be co-ordinated like our co-ordinator does our start ups, nice and very gentle"): the renewal
  closes the start-up reveal gate on every display before the retirements (`RenewalFades.close_gates`; hosts and the
  Visualizer controller store it, so every renewed root is admitted closed and a takeover's uncover at the retirement is
  never seen); after the unpark and the takeover's restore, `RenewalFades.start_reveal` runs the start-up's
  `QuickStartupRevealCoordinator` (300 ms hold, then 2.5 s InOutCubic): one scalar opens every gate behind the held
  PAUSED dim, so nothing fades while the exit's work still runs, and then PAUSED and the dim lift (operator, 7 Dec; box
  under L4). A start-up reveal still waiting for its displays keeps the gates (the exit lifts only the overlay); one
  already running is finished by the exit's reveal, which publishes its completion. A session reopened mid-reveal
  cancels it and snaps the gates open. The re-freeze runs when the reveal ends
  (`RenewalFades.call_after_reveal`), as a fresh start freezes at its reveal's completion; one
  collection only (inside the park), none before the freeze (retired owners die by refcount, proven). Proof:
  `tests/test_settings_exit_renewal.py` (fresh-start equality per exit kind, weakref release without a collection, gate
  order, the stepped hold and one-scalar fade, reopen mid-reveal, start-up interplay, takeover cover changes only behind
  the closed gate with a negative control, real-collector thaw/freeze, refusals before and after the unpark). The
  superseded close machinery is removed (L7-b). Presentation polish implemented (6 Dec): while Settings is open every
  display dims (black at 0.45, so edits stay judgeable) behind a bold centred PAUSED in Jost (`DisplayScene.qml`
  `settingsPausedOverlay`, input-transparent, written frame by frame through
  `QuickSceneController.set_settings_paused_opacity`, never animated in QML: no render-thread animator, R-110). The open
  fades it in FIRST (operator, 6 Dec: "The pause fade can be first"; "we want the best architectural choices"): the
  session parks the Visualizer, `DisplayManager.fade_in_settings_paused` runs the same coordinator
  (`SETTINGS_PAUSED_FADE_MS`, no hold: nothing else is running), and the dialog is built and shown once PAUSED is up, so
  its construction never shares the GUI thread with a fade; an abort during the fade builds nothing. While the fade runs
  no modal dialog exists yet, so the fade holds every display window's input (`_SettingsInputHold`, an event filter on
  the windows for the fade only, released once the modal dialog is shown, on any cancel, and by
  `DisplayManager.cleanup`, which also ends a pending exit reveal): without it an Escape or a click, and in the saver
  any mouse move, reached `_request_exit` and stopped the runtime under the opening session. The ordinary saver on the
  user desktop takes this same session route and code (no build-specific branch); since 16 Dec so do Winlogon's and
  every other desktop (`use_session_route`, R-291). The exit's reveal lifts it; an unpark without a renewal (an
  abandoned open) fades it out alone; a refusal's re-park shows it again for the fallback. The close fades the old layer
  out first (operator, 6 Dec: "Fade out before the dim fades out? Gently."): after the dialog's barrier and before the
  renewal, `RenewalFades.start_fade_out` runs the same coordinator over every reveal gate (the widgets and
  the parked Visualizer; `SETTINGS_EXIT.fade_out_ms`, 800 ms, operator 7 Dec: 200 ms gentler; no hold) while PAUSED
  holds and the displays' input is held; the renewal then runs unseen and the exit's reveal brings the new layer in as
  the dim lifts. A process exit during it renews nothing; the manager's cleanup and a re-park end it. Proof:
  `tests/test_settings_paused_overlay.py` (edges on the real manager, the stepped fade-first open, an exit during it,
  the input hold with a negative control, a failed build and the cleanup releasing it; offscreen pixels: dimmed outside
  the label, bright strokes inside, the exit holds behind PAUSED then brightens monotonically to the frame before the
  session, an edit shows through and only on its widget, a negative control). Live -> Studio by the Visualizer's glyph
  -> back to live (operator, 6 Dec): `tests/test_settings_session_studio_glyph_roundtrip.py` (real manager with the
  binding stand-in, production dialog and Studio surface never shown: PAUSED first, the Studio opens after the build,
  closes onto the same session, Settings closes into the renewal with no stop, a fresh Visualizer owner, every gate
  open, no dialog or Studio window left). The close's fade-out: `tests/test_settings_exit_renewal.py` (order before the
  renewal, the stepped half, input held, a process exit renews nothing, cleanup ends it, a negative control) and the
  overlay pixels (the half frame is the even blend of shown and gone over the widgets while the dim holds outside).
  Contact sheets over a real wallpaper: `.artifacts/evidence/settings/paused_overlay/` (the close:
  `20261206_close_fade_out_strip/`).
- [x] Side defect (operator's run, 7 Dec): Arctic Shift answered HTTP 422 for r/SubredditDrama (undocumented; its
  README's documented failure is a query timeout that a retry may clear) and the provider's `RedditProviderHttpError`
  escaped `RedditRuntimeService.fetch`'s IO task, so ThreadManager logged a CORE THREADING error with a traceback. The
  chain providers raise `RedditProviderUnavailableError` for remote failures; the standalone Arctic Shift provider
  must too (the reservoir is kept, the runtime's backoff retries). Tests: 422, 429 and a timeout end as an expected
  failure; a code fault still reports (control). Fixed: `tests/test_reddit_post_provider.py`,
  `tests/test_reddit_runtime.py` (five fail on the old provider).
- [x] Close two runtime-observed classification gaps: `widgets.system_audio_osd.inactivity_ms` refused at 05:52:54 and
  `transitions.activation` refused at 05:54:25, each causing actual generation replacement. Trace existing OSD
  timeout/config and transition registry/queue consumers; prove scoped behavior through real Settings changes, including
  pending timeouts/transitions, before admitting the exact keys. Do not blanket-admit. Closed 7 Dec, each key exactly.
  The OSD timeout's one reader is its instance's model (config from the store at admission, read at each reveal):
  carried by the renewal (`RENEWED_FAMILY_READ`, held per edit); a deadline pending at the close dies with the retired
  model. Transition activation is read from the store by every rotation and request (a reserved Random pick only while
  still pooled; a stale pick fails closed); the context menu's rows are its one presentation (`TRANSITION_MENU`,
  refreshed per edit and at the close). Proof with negative controls: `tests/test_settings_live_classification_gaps.py`.
  The section's other keys (the OSD's bar and text position, `transitions.*` besides activation) still rebuild: L7-a.
  Side defect found and fixed (7 Dec): the held timeout beside a family-restyling edit (any chrome) failed the session
  into a full rebuild, because the per-edit restyle projects every family from the store's snapshot, which already holds
  it, and the OSD's guard refuses it. While a renewal-carried family leaf is outstanding, a family restyle now waits for
  the close (as a pending presence change does); HUD and menu edits still apply. Same file, with a negative control.
- [x] Bound the four Qt precise-timer downgrade warnings from the same run (20 ms twice, 5 ms, and 1,770,619 ms).
  Identify the creating owners before changing timers; establish whether a required deadline or timing contract is
  affected. Do not infer a geometry cause or add replacement polling from the warning alone. Owners (7 Dec): 1,770,619
  ms is the Weather runtime's refresh (30 minutes less 29 s of its jitter) through `ThreadManager.schedule_recurring`,
  which made every recurring timer precise; Windows multimedia timers accept no period above 1,000,000 ms, so Qt warned
  and downgraded it at every start. Fixed: precise up to that bound, coarse beyond (`recurring_timer_type`; what Qt's
  downgrade gave, without the warning; no deadline affected, the refresh carries its own two minutes of jitter). Test
  with a control: `tests/test_thread_manager.py`. The 20 ms (twice) and 5 ms came at the Settings dialog's show
  (05:52:04.1-.5, with its geometry restore and glass backdrop): no product timer, QML Timer or QQuickWidget runs at
  those intervals then (the dialog's AnimationManager is 16 ms and started at 05:52:31), so they are Qt Widgets' own
  timers inside the dialog (Qt makes a coarse timer of 20 ms or less precise on Windows); a downgrade there only
  coarsens a dialog animation step. No product contract affected; nothing changed. **Wrong (23 Dec,
  [R-311](../Historical_Bugs/R-311_Settings_Combo_Boxes_Took_Every_Precise_Timer_Of_The_Process.md)):** they were Qt's
  timers, but SRPSS's own combo style asked for them, one per combo box, and they took all 16 the process has.
- [x] Close the remaining geometry route proof: explicit monitor-binding/selection transfer of a parked Visualizer
  between available displays must use the existing retained transfer owner. Hidden Arrange move/size/reset, ordinary
  placement/margin, unavailable-route re-admission and mixed presence parity are covered; physical topology is owned
  only by L5-i. Superseded by the renewal (7 Dec): the close admits a fresh owner on the display the store names (the
  start-up's unit choice), so no retained transfer runs; proof with a control that the spy sees a transfer when the
  owner is left on the old display: `tests/test_settings_live_arrange_geometry.py`. `apply_live_geometry`'s non-renewed
  branches and its transfer/retirement refusals are unreachable from the close (GEOMETRY is held per edit; every close
  renews): L7-b.
- [x] Remove the remaining direct family typography rebuild class (`font_size`/`font_family`, currently refused in
  `tests/test_settings_live_apply_l2b.py`). Reproduce a real control change, then route through the existing family
  configuration/typography (`binder.apply_live_appearance` / model `apply_config`) and preferred-size bindings.
  Reconcile constrained `LIVE_MOVABLE_FIELDS` and CUSTOM `PAYLOAD_OWNED_FIELDS`; preserve authored payloads and compare
  against fresh admission. Do not blanket-admit typography before the owning consumers/layout update are proved.
  Done 7 Dec, through the renewal instead of an in-place transaction (every exit now re-admits each instance from
  the store): both leaves of every instance with its own typography are `RENEWED_FAMILY_READ` (read only at
  admission: the family config and the CUSTOM size hydration), so they are held while open and carried by the close;
  `LIVE_MOVABLE_FIELDS` is untouched (nothing is moved in place) and a scaled CUSTOM Clock keeps its authored font
  size. Proof against a fresh start (config, card properties, geometry) for eight families, beside a chrome edit,
  the scaled Clock, a negative control: `tests/test_settings_live_typography_renewal.py`.
- [x] Add a focused real-dialog Undo/Redo transaction check combining the Visualizers tab's pending save with a
  Guided Setup Arrange draft; do not duplicate the existing editor ownership proof.
  Done 7 Dec, with a defect found and fixed: an Undo while Guided Setup was up put a hidden tab's value back in the
  store under the draft's recorded `widgets` root, and Finish wrote the stale root over it (the Undo lost silently).
  Undo and Redo are now held while Guided Setup is up (logged, history kept, they run once it ends), and a tab's
  coalesced edit still pending at its open is written first. The Visualizers tab builds its sliders per mode page,
  so the recorded slider is the Widgets tab's (the same coalesced save). Proof with negative controls (the lost Undo
  reproduced; the late landing reproduced): `tests/test_settings_undo_guided_setup.py`.
- [x] Trace current external-effect actions (cache clear, folder scan, account sign-in) and label any missing
  "applies immediately"/restart semantics. L7-c owns restart labels; never promise rollback of outside effects.
  Done 7 Dec: every Settings control whose click acts outside the store (Clear Cache, Clear Selected Caches, Gmail
  Save & Test, Authorize and Sign Out, Steam Connect ID, Connect API KEY, its key dialog's Save & Test and
  Disconnect, Save Preset As, Save To <Preset>, Export/Import Visualizers, Export Settings) carries one shared
  sentence (`ui/settings_outside_effects.py`) in its tooltip or confirmation; Add Folder only edits the store and
  the check/test controls are read-only (left unlabelled). Proof: `tests/test_settings_outside_effect_wording.py`
  (real dialog, never shown; negative control). The Studio QML tips and the key dialog are checked as text only.

### Closed 7 Dec without boxes of their own (the plan's step 7, item 9)

- Theme-page visit through the real dialog: a visit, a return and the close write only the dialog's view state
  (`ui.last_tab_key`, `ui.tab_state`, `ui.dialog_geometry`: no runtime consumer) and change neither active theme;
  control: a click on the page is recorded (`tests/test_settings_theme_page_visit.py`).
- L2-b, a forced failure's rebuild in the real engine: L4-d's proofs above (every apply stage refused into the
  labelled rebuild, the teardown's labelled exit, a refused renewal's real cleanup).
- L2-b, negative controls for the fresh-bind auxiliary order and the orbit reset before the snapshot copy: superseded.
  Every exit admits fresh owners whose bind is a fresh start's (the equal-to-a-fresh-start proofs), the auxiliaries
  are close stages recorded against the gates (L4-a), and a renewed Visualizer carries no orbit. Pixel shift: L7-a.
- L2-c cost: two offscreen displays with nine families each, a global chrome drain 18-22 ms (one probe run, 7 Dec;
  26-32 ms earlier on the suite profile). Drains coalesce per event-loop turn; no selective projection.
- L2-c, a background write racing a drain through a real dialog: the dialog writes through the same store. Proved at
  the drain's snapshot-swap seam through the real session and manager
  (`test_a_second_key_written_between_the_read_and_the_snapshot_swap_is_applied_by_the_next_drain`) and from another
  thread (`test_a_write_from_another_thread_is_applied_on_the_gui_thread`), `tests/test_settings_live_edit_l2c.py`.
- L2-d, the observer's queued refresh under the store lock: a queued post runs nothing under the lock (the store
  observer's rule). Revert writing the journaled `ui.*` keys back: decided (lead, 7 Dec) to leave it; they are the
  Settings theme choice, favourites and bucket states, read when the dialog is built, so nothing on screen moves.
- L2-d's visual checks moved to the plan's "Settings window: remaining checks".
- L2-e, a real checkbox click through the control: the same coalesced tab save the real key-click proofs drive
  (`tests/test_settings_config_route_l5d.py`, `tests/test_settings_undo_guided_setup.py`). A notice for a refused
  Undo/Redo is not this item's goal: `Docs/QoLSuggestions.md`.
- L3 audit, a Media flip with the real Visualizer running: the renewed owner binds the Media model the renewal
  admitted, none while Media is off, never the retired one, and its playback edge reaches the owner
  (`tests/test_settings_live_visualizer_presence_l3b.py`). Network-family ownership: the census runs above (census8:
  Reddit, Feeds, Steam, Media and the Visualizer on, the Dashboard profile, ten exits) keep product class instances
  flat.
- L3-g, one Save with a closed duplicate, a cross-display move and a moved-then-closed widget: one live commit, no
  rebuild, each display binds what the stored routes name; control: without the L3-g case the Save asks for the
  rebuild and the displays differ until then (`tests/test_custom_layout_live_commit_l3g.py`). L3-f's monitor-set note
  is L5-i's.
- Clock Edit box, measured: below 48 px the face's Edit target is clamped to the face side, so numeral ink and its
  shadow reach 7-8.4 px past the selection box; nothing is clipped and all ink stays inside the card, the clipping
  ancestor and the role's containment item. No owner changed; guard:
  `test_numeral_ink_is_never_clipped_and_stays_inside_the_faces_containment` in
  `tests/test_qtquick_clock_numeral_clearance.py`.
- Side defect found running the L3-g proofs: a card closed by a live Save raised inside its own retirement when
  stacking had displaced it (its host's detach emits the card's size signal while its binding is still connected),
  and the authored-layout observer was handed the detached size. Fixed in the presenter, R-276
  (`Docs/Historical_Bugs/R-276_A_Retiring_Cards_Own_Teardown_Signal_Reflowed_Onto_Its_Retired_Host.md`).
