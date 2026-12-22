# 02 | ShittyMusicPlayer: Dashboard-First Implementation Plan

## Summary

The deferred, Dashboard-first plan for ShittyMusicPlayer (SMP). Admission needs Concrete Rain,
substantial current-product QoL and explicit renewed operator instruction; the native flip is done. It owns the
milestone order from M0 re-entry through the native media core, workspace, library, playback, media sessions, hosts,
settings, release and skin authoring, and routes each topic to its linked chapter. Nothing here authorises current
player code.

## Index

- [Scope and status](#scope-and-status)
- [0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov
  review)](#0a-prerequisites-the---smp-gate-phase-ladder-owners-and-budgets-7-nov-review)
  - [0A.3 Phase ladder with entry and exit gates](#0a3-phase-ladder-with-entry-and-exit-gates)
- [10. Strict milestone ladder and completion criteria](#10-strict-milestone-ladder-and-completion-criteria)
- [Original section routes](#original-section-routes)

## Scope and status

**Deferred.** [Future Work §2.5](../../../Future_Work.md) owns admission. Concrete Rain (Melt Pool, once named with it,
is deferred: operator, 22 Dec), substantial current-product QoL and **explicit renewed operator instruction** precede
M0. The native flip, once the first condition, is done. The November instruction to start immediately after the flip was
superseded on 23 November 2026. No current player, Library, PCM selector, skin loader or speculative foundation is
authorised by this plan.

**How to resume.** Start with [current owners and M0](Reentry.md), then open only the scheduled phase and its
[verification gates](Verification.md). This file owns milestone order. Linked chapters own technical detail and retain
the original section numbers. Read the [audit of 22 Dec 2026](../../Audits/SMP_Plan_Audit_2026-12-22.md) before M0: it
checks this plan against the code and holds the proposals (build order, the music's own process, mode switching) that
await the operator. The tracked brief supersedes the old untracked proposal ZIP. All checklists describe future work.
Recheck live callers, tests and platform support before implementation.

## 0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov review)

The November prerequisites are evidence questions at re-entry. Keep the current-product Appearance Theme
and Theme Studio independent of SMP. SMP M4 means library UX. SMP M10 extends that same Studio only after M9.

### 0A.3 Phase ladder with entry and exit gates

| Order | Open this chapter | Evidence to leave the phase | Review |
| --- | --- | --- | --- |
| M0 | [Re-entry and constraints](Reentry.md) | Rechecked owner map, two-member family test, isolated DB plan, dormant baselines. No feature code. | Lead |
| MC | [Native media core](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#mc-native-media-core) | Headless `_srpss_audio_core`: shared WASAPI output, FFmpeg decode, media probe, packet hash, R128, peaks, thumbnails, analysis ring, PipeWire. Harness-proven, no consumer yet. | Lead |
| M1 | [Workspace](Workspace.md) and [appearance](05_Theme_Skin_Studio.md) | Launch gate, one family and Settings entry, two independently restorable panes on different displays, styled from first paint. | Agent |
| M2 | [Offline library and playlists](Workspace.md#33-persistence-layout-and-initial-db) | SQLite/FTS5, durable edits, migration and concurrency, 5k/50k/250k evidence. Tags, art and identity through MC's probe. No audio file changes. | Lead |
| M3 | [Playback, queue and analysis](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) | MC integrated as the player: codecs, gapless, exclusive, DSP, calibrated output and one Visualizer analysis lane. | Lead |
| M4 | [Library maturity](Library.md) | Groups, favourites, metadata, artwork, bounded caches and file recovery. | Agent |
| M5 | [Media and Windows sessions](Media.md) | Independent provider selection, one command recipient, no self-discovery. | Agent |
| M6 | [Dashboard Expanded Media](Media.md#dashboard) | Installed, reversible two-display takeover. Standalone separation waits for acceptance. | Operator |
| M7 | [Profiles, hosts and Edit](Hosts.md) and [mock](04_Full_Player_Mock_2026-11-11.md) | Three product contexts, one Visualizer, real window and layout proof. Pop Out is a separate optional gate. | Operator |
| M8 | [Player Settings transactions](Settings.md) | Playback and Media persist while the Visualizer parks and resumes. Reversible changes and bounded lifetimes. | Agent |
| M9 | [Release](Verification.md#release) | Four soaks, device matrix, multi-process DB, installed payload and dormancy evidence before lifting the gate. | Operator |
| M10 | [Skin authoring](05_Theme_Skin_Studio.md) | One Studio, real Full/Compact previews and validated export/reimport. | Lead and operator |

## 10. Strict milestone ladder and completion criteria

Each phase follows its predecessor. Apply [P1–P5 at their consumer](Reentry.md#prerequisites) and the [handoff
requirements](Verification.md#handoff) at each exit. One repository, one canonical Visualizer, one player per user
session ([Reentry §2A](Reentry.md#2a-one-player-per-user-session)). MC builds the native media core first, headless, so
no later milestone ports to it. The first useful release slice is an offline library and editable playlists. Playback
follows. Dashboard
Expanded Media precedes the standalone player. The approved mock's [R1–R16 and P1–P8](04_Full_Player_Mock_2026-11-11.md)
govern product shape. Proposals and unresolved questions remain separate.

## Original section routes

- <a id="distant-consumer-boundaries-transferred-from-the-current-plan-6-dec"></a>[Re-entry
  boundaries](Reentry.md#distant-consumer-boundaries-transferred-from-the-current-plan-6-dec)
- <a id="0a1-prerequisite-phases-from-the-architecture-checklist-mark-must-land-before-smp-work-starts"></a>[0A.1 ·
  Prerequisites](Reentry.md#0a1-prerequisite-phases-from-the-architecture-checklist-mark-must-land-before-smp-work-starts)
- <a
  id="0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich"></a>[0A.2
  · Launch
  gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)
- <a id="0a4-ssot-owners"></a>[0A.4 · Intended owners](Reentry.md#0a4-ssot-owners)
- <a id="0a5-dormancy-nothing-costs-anything-when-smp-is-off"></a>[0A.5 ·
  Dormancy](Verification.md#0a5-dormancy-nothing-costs-anything-when-smp-is-off)
- <a id="0a6-lifecycle-contracts"></a>[0A.6 · Lifecycle](Verification.md#0a6-lifecycle-contracts)
- <a id="0a7-performance-budgets"></a>[0A.7 · Budgets](Verification.md#0a7-performance-budgets)
- <a id="0a8-risks"></a>[0A.8 · Risks](Verification.md#0a8-risks)
- <a id="0-repo-audit-accepted-contracts-and-gaps"></a>[0 · Source
  audit](Reentry.md#0-repo-audit-accepted-contracts-and-gaps)
- <a id="1-product-invariants-not-negotiable"></a>[1 · Invariants](Reentry.md#1-product-invariants-not-negotiable)
- <a id="2-target-ownership-map-one-application-many-presentations"></a>[2 · Ownership
  map](Reentry.md#2-target-ownership-map-one-application-many-presentations)
- <a id="3-first-visible-deliverable-one-library--playlists-widget-entry-two-movable-panes"></a>[3 · Two
  panes](Workspace.md#3-first-visible-deliverable-one-library--playlists-widget-entry-two-movable-panes)
- <a id="31-identityschema-decision-mandatory-preflight"></a>[3.1 ·
  Identity](Workspace.md#31-identityschema-decision-mandatory-preflight)
- <a id="32-initial-working-ui-with-no-music-engine-yet"></a>[3.2 · First usable
  UI](Workspace.md#32-initial-working-ui-with-no-music-engine-yet)
- <a id="33-persistence-layout-and-initial-db"></a>[3.3 · Storage](Workspace.md#33-persistence-layout-and-initial-db)
- <a id="4-playback-phase-only-after-libraryplaylist-model-acceptance"></a>[4 ·
  Playback](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#4-playback-phase-only-after-libraryplaylist-model-acceptance)
- <a id="41-servicequeue-contracts"></a>[4.1 · Service and
  queue](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#41-servicequeue-contracts)
- <a id="42-source-and-media-provider-arbitration"></a>[4.2 · Source
  arbitration](Media.md#42-source-and-media-provider-arbitration)
- <a id="5-library-maturity-is-a-pre-profile-acceptance-gate-not-future-hand-waving"></a>[5 · Library
  UX](Library.md#5-library-maturity-is-a-pre-profile-acceptance-gate-not-future-hand-waving)
- <a id="51-first-class-favorites-groups-and-browse-modes"></a>[5.1 · Groups and
  browsing](Library.md#51-first-class-favorites-groups-and-browse-modes)
- <a id="52-artwork-and-metadata"></a>[5.2 · Metadata](Library.md#52-artwork-and-metadata)
- <a id="53-storage-safety-and-partial-failure"></a>[5.3 · Partial
  failure](Library.md#53-storage-safety-and-partial-failure)
- <a id="6-windows-playback-media-session-outbound-vs-inbound"></a>[6 · Windows
  sessions](Media.md#6-windows-playback-media-session-outbound-vs-inbound)
- <a id="7-dashboard-expanded-media-complete-before-smp-profile-separation"></a>[7 · Expanded
  Media](Media.md#7-dashboard-expanded-media-complete-before-smp-profile-separation)
- <a id="71-ui-modes-and-glyph-semantics"></a>[7.1 · Interaction](Media.md#71-ui-modes-and-glyph-semantics)
- <a id="72-technical-and-lifecycle-gates"></a>[7.2 · Lifecycle](Media.md#72-technical-and-lifecycle-gates)
- <a id="8-standalone-smp-product-native-host-not-a-renamed-screensaver"></a>[8 · Desktop
  host](Hosts.md#8-standalone-smp-product-native-host-not-a-renamed-screensaver)
- <a id="81-profile--settingsstorage--packaging"></a>[8.1 · Profile and
  packaging](Hosts.md#81-profile--settingsstorage--packaging)
- <a id="82-real-desktop-ui-and-pane-geometry"></a>[8.2 · Desktop
  geometry](Hosts.md#82-real-desktop-ui-and-pane-geometry)
- <a id="82a-theme-shape-and-motion-skeleton-built-with-m1-edited-richly-later-operator-16-nov"></a>[8.2A · Style and
  motion](05_Theme_Skin_Studio.md#82a-theme-shape-and-motion-skeleton-built-with-m1-edited-richly-later-operator-16-nov)
- <a id="82b-skinning-boundaries-packages-and-future-visual-studio-operator-16-nov"></a>[8.2B · Skin
  boundaries](05_Theme_Skin_Studio.md#82b-skinning-boundaries-packages-and-future-visual-studio-operator-16-nov)
- <a id="83-visualizer-pop-out-smp-only-product-feature"></a>[8.3 · Pop
  Out](Hosts.md#83-visualizer-pop-out-smp-only-product-feature)
- <a id="84-smp-only-toasts"></a>[8.4 · Toasts](Hosts.md#84-smp-only-toasts)
- <a id="9-player-oriented-settings-preserve-srpss-dormancy-add-safe-live-policy"></a>[9 · Live
  policy](Settings.md#9-player-oriented-settings-preserve-srpss-dormancy-add-safe-live-policy)
- <a id="11-automated-testverification-matrix-names-below-are-planned"></a>[11 · Test
  matrix](Verification.md#11-automated-testverification-matrix-names-below-are-planned)
- <a id="12-change-acceptance-discipline-and-deferred-risks"></a>[12 ·
  Acceptance](Verification.md#12-change-acceptance-discipline-and-deferred-risks)
- <a
  id="required-implementation-handoff-after-each-milestone"></a>[Handoff](Verification.md#required-implementation-handoff-after-each-milestone)
- <a id="decisions-that-must-stay-evidence-gated"></a>[Open
  decisions](Verification.md#decisions-that-must-stay-evidence-gated)
- <a id="explicit-non-goals"></a>[Non-goals](Verification.md#explicit-non-goals)
- <a id="13-audio-quality-on-par-with-or-beyond-musicbee-operator-box-item-live-target"></a>[13 · Audio
  quality](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#13-audio-quality-on-par-with-or-beyond-musicbee-operator-box-item-live-target)
- <a id="14-the-smp-settings-tab-with-pills-operator-box-item-live-target"></a>[14 · Settings
  tab](Settings.md#14-the-smp-settings-tab-with-pills-operator-box-item-live-target)
- <a id="15-smp-icon-and-artwork-rules-operator-box-item-live-target"></a>[15 · Icon and
  artwork](Library.md#15-smp-icon-and-artwork-rules-operator-box-item-live-target)
- <a id="16-full-visual-rearrangement-every-widget-and-panel-on-par-with-our-app-and-beyond-musicbee-operator"></a>[16 ·
  Rearrangement](Hosts.md#16-full-visual-rearrangement-every-widget-and-panel-on-par-with-our-app-and-beyond-musicbee-operator)
- <a id="16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal"></a>[16A · Tiling
  proposal](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal)
