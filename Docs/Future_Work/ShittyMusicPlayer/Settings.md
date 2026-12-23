# M8 · Player-specific live Settings and earlier tab work

## Summary

The chapter for M8, player-specific live Settings: reversible live changes, service and device reconfiguration,
preserved retirement barriers, and the SMP Settings tab with pills. It sits on today's shared Settings foundations and
keeps the Appearance Theme and skins from owning player state. All boxes are future work.

## Index

- [Scope and status](#scope-and-status)
- [9. Player-oriented Settings: preserve SRPSS dormancy, add safe live
  policy](#9-player-oriented-settings-preserve-srpss-dormancy-add-safe-live-policy)
- [14. The SMP Settings tab with pills](#14-the-smp-settings-tab-with-pills)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

[Recheck shared Settings](Reentry.md) first. [Workspace](Workspace.md) introduces a single Library pill at M1. Extend
only the admitted controls at each phase. The Appearance Theme and [skin](05_Theme_Skin_Studio.md) never own player
state.

**M8 | Settings lifecycle adaptation and full cross-product regression**

- [ ] Presentation-descriptor Settings priorities and reversible live changes; service/device reconfigure and renderer
      deferred rebuild; preserve all required retirement barriers.
- [ ] **Gate M8:** repeated Settings/desktop mode/Pop Out/SMTC/window close cycles preserve media state and bounded
      Qt/COM/DB/GPU resources; no hidden writes.

## 9. Player-oriented Settings: preserve SRPSS dormancy, add safe live policy

Start at `engine/engine_handlers.py::on_settings_requested`, `engine/settings_session.py` and
`engine/settings_session_revert.py`. Preserve the accepted [session
contract](../Live_Settings_Transactional_Runtime_2026-11-23.md) in every product; it is the same on every desktop since
R-291. Recheck the actual admission route for the new desktop host. A missing saver display manager in SMP must never
force construction of the saver.

- [ ] Classify each key by effect, owner, preview permission, commit point, rollback and stale-result fence.
  Exercise changed then reverted values, a failed second operation, late device replies and a closed dialog.
  Verify one publication per actual change. Leave an apply failure visible and retryable.
- [ ] Test retained presentation and forced retirement independently. During a live player Settings session
  hold Media and playback active and park the Visualizer as specified in [§0A.6](Verification.md).
  On close, compare resumed mode, camera and first valid frames at equivalent input time. Negative control
  keeps a hidden Visualizer ticking. Count lost leases and retained handles across repeated cycles.
- [ ] Verify an output-device transaction can be refused without silently changing service identity or
  clearing queue history. Keep explicit scans, network requests and file writes outside reversible previews.

- [ ] One `SettingsManager`/canonical schemas/preset and theme authorities. Three axes: application profile eligibility,
      Settings navigation/presentation descriptor, setting-specific live/recreate/defer policy. UI cannot declare a
      low-level unsafe change live.
- [ ] The player's settings are their own sliced root: one line in `sliced_roots.ROOT_DECLARATIONS`, with its own
      slices, models, declarations and cost contracts, never keys inside the Visualizer section. The mechanism needs no
      rework ([Settings architecture](../../Architecture/Settings_Architecture.md)). A key is declared once, and its
      row, model, admission and default come from that; only where a pane stands stays under `widgets.music_workspace`
      ([§0A.4](Reentry.md#0a4-ssot-owners)). No key, stub, placeholder root or flag before admission (operator, 19 Dec:
      "no frankenstein").
- [ ] Name every player key's owner in `engine/settings_live_apply.py`: an unnamed key takes the full rebuild, and
      closing Settings must not touch playback. A slider (volume, EQ) is heard while dragged and written once, at
      release, with its line in `CONTRACTS`. Per-device memory and EQ presets grow with use: they are entries under one
      declared key, never new keys.
- [ ] SMP Settings priority: Playback/Audio, Library/Playlists, Visualizers (same detailed mode builders),
      Appearance/themes, windows/immersive and integrations, Advanced. Screensaver/Dashboard current tab order remains
      unchanged unless operator chooses otherwise.
- [ ] Lazy Settings body admission: disabled/inactive family tab does not import backend, create QObject or mutate
      settings by merely opening dialog. Use current lazy body invalidation/`shiboken6.isValid` contract on retirement.
- [ ] **Reversible live:** style, color, supported arrangement and volume; explicit source resolver and current model.
      **Controlled service transaction:** output device, active queue operations and folder indexing; commit/discard
      handling includes irreversible external side effects. **Deferred:** renderer backend/major Qt host rebuild
      requiring exact resource shutdown. **App restart:** packaging-level change only with clear notice.
- [ ] Do not confuse `SettingsUndo` 30-gesture memory list with a durable Save/Cancel transaction. For the player's
      controllable settings define the preview's side effects, Commit, Cancel and rollback on the shared Settings
      session: its committed values are the original and a commit is one `change_set`, never a second store of values.
      Native file edits / external network calls / library scan cannot claim magical rollback of side effects.
- [ ] Opening/closing Settings with playback active must preserve decoder, audio device, queue, visualizer source and
      SMTC session unless user changed that exact resource. Qt presentation/GUI window is independent; late callbacks
      from closed Settings widgets must fail closed.
- [ ] Test combined cross-profile resets, SST imports, themed live settings and background hydration, no hidden-tab
      write or Visualizer Custom surprise modification.

<a id="14-the-smp-settings-tab-with-pills-operator-box-item-live-target"></a>

## 14. The SMP Settings tab with pills

Operator: "When SMP is available (Library Widget ON) a new SMP Tab should exist in settings allowing for well organised
adjustments to items related to SMP and audio processing. Use Pills and maintain high quality thematic UX. We should
already have in the plans for what to hide when running an SMP only build and how to do it."

- [ ] **Declaration:** one `SettingsTabDescriptor` (P1 / AC-01) with key `smp`, label `SMP`, a lazy builder,
  `pill_of(view_state)` returning the remembered pill, and
  `available(profile) = is_smp_enabled() and music_workspace family activated` (the "Library Widget ON" condition
  reads the family activation in `capability_activation`, not the pane's visibility). Position: after Widgets in
  Dashboard; first in the SMP profile (§9 priority order). The tab is absent (not hidden) when unavailable, and the
  remembered tab index maps through keys, so its absence never shifts another tab.
- [ ] **Pills (one open editing path, Steam-style buckets inside each, closed by default, one open per level):**
  `Playback` (device, mode, buffers, fades, crossfade, resume), `Audio` (ReplayGain, EQ, dither, resampler, the
  audio-path readout), `Library` (roots, scan policy, identity/rescan rules, missing-file handling, duplicates),
  `Artwork` (precedence per §15, cache size, the opt-in fetch and the opt-in store-to-folder), `Integrations`
  (Media provider selection for SMP, outbound SMTC, media keys, toasts in the SMP profile only), `Advanced` (DB
  location/backup/restore/export, diagnostics). The pill persists through `project_settings_bucket_context` like the
  Widgets tab's `subtab_id`; the registry's single `pill_of` replaces any if/elif.
- [ ] **UX rules (existing patterns, `Docs/Architecture/Settings_Theme_Architecture.md`):** one-sentence intros and
  tooltips for the rest; Title Case controls, ALL CAPS short tags; the theme's material and connector rails; no
  hidden value-owner widgets (values in the section-lazy cache, AC-01); no backend, COM, SQLite or device touched by
  opening the tab (lazy body admission, §9); every control a canonical default and a Reset per bucket.
- [ ] **SMP-only build: what is hidden and how.** Hiding is declarative, by `available(profile)` on each descriptor
  and by family availability in the catalog, never `QWidget.hide()` or a build-time file prune:
  - tabs present, in order (operator-approved, 13 Dec): `SMP`, `Visualizers` (unchanged bodies and Studios),
    `3D Quality` (`scene3d`), `Themes`, `Accessibility`, `About`;
  - tabs absent in the SMP profile: `Sources`, `Display` (saver display routing; the SMP host has its own window
    placement under `Playback`/`Advanced`), `Transitions`, `Widgets`, `Layout` and `Quick Start`. Their SMP-relevant
    bodies move into the SMP tab as two pills that exist only in this profile, through the navigation descriptor:
    `Mini Player` (the Widgets tab's Media body, the same builder) and `Layout` (SMP's Arrange, [Hosts
    §16A](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal)). Unavailable families
    keep their values, inert;
  - first run is Guided Setup's SMP flow ([Guided Setup](../../Reference/Guided_Setup.md)), opened when no library
    root exists, with its manual rerun in the `Library` pill in place of Quick Start;
  - Accessibility's PAUSE text is profile-aware: in the SMP profile it says that pausing parks the Visualizer (decision
    14 of the [pause owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec));
  - the Settings dialog in the SMP profile is the live-policy dialog of §9 over the running host, and it is
    non-modal: the player stays usable while it is open;
  - **Regression bar:** AC-01's registry test with `profile=smp`: the hidden tabs are absent from the button row and
    the stack; the remembered tab survives; no saver module is imported by opening Settings in the SMP profile
    (import scan).
- [ ] **In the screensaver and Dashboard builds (operator-approved, 13 Dec)** the tab follows the family live: it
  appears when the music workspace family is turned on, without reopening Settings. Turning the family off while the
  SMP tab is open keeps the tab until Settings closes, so the view never jumps. The Widgets tab's Library & Playlists
  row says that enabling it adds the SMP tab. Music playing when the family turns off follows [Workspace
  §3](Workspace.md#3-first-visible-deliverable-one-library--playlists-widget-entry-two-movable-panes).
- [ ] **Gate:** built at M1 with the `Library` pill only (the first visible deliverable needs it), extended per
  milestone (`Playback`/`Audio` at M3, `Artwork` at M4, `Integrations` at M5, `Mini Player` and `Layout` with the SMP
  profile at M7). The lead proves each extension with the registry test and a 3x contact sheet of the tab rendered
  offscreen; the operator signs off only at the milestone's review in [plan
  02](02_ShittyMusicPlayer_Implementation_Plan.md).

- [ ] **M7 import scan.** Check the actual import closure from the standalone entry point through
  `ui/settings_tabs.py` before and after opening Settings. Move eager imports of unavailable tabs into
  the admitted builders at that point. Exercise a remembered unavailable key and check that no excluded
  tab or saver family was constructed or imported.

The [SMP Arrange section](Hosts.md) remains accessible in standalone Settings. Recheck descriptor names
against actual `ui/settings_tabs.py` and follow the active navigation model. The proposed tab inventory
does not license dropping existing Arrange access or eagerly importing inactive families.
