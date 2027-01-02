# 02 | ShittyMusicPlayer: Dashboard-First Implementation Plan

## Summary

The plan for ShittyMusicPlayer (SMP), readmitted by the operator on 23 December 2026. The native audio core and step 5
are built now, beside the other work; the rest follows the quality of life round and the plan's other open steps.
Everything stays behind the SMP gate until the operator calls it production ready, so ordinary builds go on unchanged.
This page holds the operator's decisions and the build order and routes each topic to its linked chapter.

## Index

- [Scope and status](#scope-and-status)
- [Decided by the operator, 23 December 2026](#decided-by-the-operator-23-december-2026)
- [0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov
  review)](#0a-prerequisites-the---smp-gate-phase-ladder-owners-and-budgets-7-nov-review)
  - [0A.3 Phase ladder with entry and exit gates](#0a3-phase-ladder-with-entry-and-exit-gates)
  - [Keeping the breadth in hand](#keeping-the-breadth-in-hand)
- [10. Strict milestone ladder and completion criteria](#10-strict-milestone-ladder-and-completion-criteria)
- [Original section routes](#original-section-routes)

## Scope and status

**Admitted (operator, 23 Dec 2026).** Step 15 of the [live plan](../../../Current_Plan.md) owns when each part starts:
the audio core, and since January 2027 step 5 behind its gate, now; what a user sees of the player after the quality of
life round and the other open steps. This
file owns the order inside SMP. Linked chapters own technical detail and retain the original section numbers.

**How to work.** Read the decisions below, then only the chapter of the step in hand and its [verification
gates](Verification.md). The [audit of 22 Dec 2026](../../Audits/SMP_Plan_Audit_2026-12-22.md) checked the plan against
the code: its findings stand, its questions are answered below, and where a chapter still says otherwise the decisions
below win. Recheck live callers, tests and platform support before implementation.

## Decided by the operator, 23 December 2026

**The bar.** "We want MusicBee level audio control/output/quality, it is the application bar we aim to far surpass and
our visualizers make us especially unique."

**How it is built and released**

- **Behind the SMP gate until production ready**, "so that builds can continue to be produced". The Screensaver and
  Dashboard builds contain nothing of the player, show nothing of it and run none of it, the Library and Playlist widget
  included. They carry the audio core for [the app's own two sounds](08_FFmpeg_Leaves.md) and for nothing else ([the
  gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)).
- **The thin client stays.** Showing and controlling Spotify and other players, with the Visualizers on the system's
  sound, works without loading local playback in the thin client. The [player drawer](Media.md#player-drawer) also works
  in standalone SMP and in the Dashboard's Full view. Playing a library item selects SMP. Changing the host or showing a
  library never starts playback.
- **The three products keep apart.** Screensaver, Dashboard and SMP each keep their own settings and defaults, and none
  can leak into another. The player's own settings live in the SMP profile only, so its sound and its layout are the
  same however it was entered. Theme and Visualizers are those of the program it stands in.
- **One library for all of them** (2 January 2027): one database, one set of playlists, artwork and beat maps. The
  Dashboard and SMP [never each make their own](Hosts.md#81-profile--settingsstorage--packaging).
- **The operator's sound is never touched while we work**
  ([rules](Verification.md#0a5a-the-operators-sound-and-drives)).
- **No needless reading or writing**, in the product and while working ([same
  rules](Verification.md#0a5a-the-operators-sound-and-drives)).
- **C++ over Python wherever it is better** (faster, cheaper, less delay, no waiting on each other), "within logical
  restraint", audio enhancements and upmixing included; the lead judges what is core worthy ([what is C++, and what is
  Python](06_Audio_Core_Design.md#what-is-c-and-what-is-python)).
- **Qt Quick and the native core only, no QWidget in the player**, and dragging and rearranging live and smooth is
  "exceptionally important to its value": [what that means, and its
  bar](Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live).

**What the player is**

- **Full view (SMP Mode) is a switch of the whole app.** The displays close and the player stands on the desktop in a
  normal window. Until it is shrunk or closed the Dashboard [is an SMP build](Hosts.md#like-an-smp-build) (operator, 2
  January 2027; before that a full view inside one display was to stay beside it). The app remembers which it was in.
- **The Library and Playlist widget is the door.** It has to be on for SMP to be available on the Dashboard. A double
  click on a song in it switches the small player, the Media card, to SMP and starts that song (operator, 2 January
  2027). The displays stay; only ↗, or [the menu](Media.md#full-view-in-the-menu), leads to Full view.
- **Expanded Media is an environment of its own: it is the layout of SMP's Full mode.** There is no other full media
  view.
- **Now Playing is always a toast.** Outside SMP it is the toast on the full-display Visualizer. With SMP on it is a
  toast, optional, on the active display.
- **The music runs in a small process of its own.** Closing the last window still fades out and saves.
- **Starting the SMP app while the Dashboard runs** switches the Dashboard over; nothing exists twice.
- **One sound setup** (device, equalizer, volume) for all products. The widgets' layouts stay per product; the layout of
  the player's Full view is [the player's own](Hosts.md#full-slots), the same wherever it is opened.
- **The player's volume does not calm the Visualizers**; ReplayGain and equalizer do count.
- **Unplugged headphones pause** and keep the place, also on "system default". A default the user changes is followed
  without a pause.
- **Linux plays through the PulseAudio interface first**, which PipeWire serves too.
- **Skins are deferred until the operator says otherwise** (28 Dec; before that, "after the player's release"). They are
  in no step below. What the player looks like comes from the one theme, and that is to look as good as it can.

**The audio core is ours, and FFmpeg is its judge.** The operator will not hear at 90 % that FFmpeg is the wall, and
asked: "could we not use FFMpeg as a matching bar for known formats and cover parity that way if it should be byte
identical? Would this still not let us work around AAC?" So FFmpeg compares in the tests, AAC gets a decoder of our own,
and no FFmpeg is built into the player. HE-AAC came last `[~]`: v1 plays whole, v2 [in stereo without its width, and
says so](07_HE_AAC.md#what-step-8-found). WMA is dropped. For the test files: "we should have each format". What is ours
and how each format is unpacked: [03, who does
what](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#who-does-what-ours-and-the-guest).

## 0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov review)

The prerequisites are evidence questions at re-entry. Keep the current-product Appearance Theme and Theme Studio
independent of SMP.

### 0A.3 Phase ladder with entry and exit gates

The order of the [audit](../../Audits/SMP_Plan_Audit_2026-12-22.md#recommended-build-order), adopted on 23 December; its
table says what each step stands on and when it is done. This table is the only order: every chapter names these steps.
The third column has the older names, for older notes.

| Step | What | Older name and chapter |
| --- | --- | --- |
| 0. Settle `[~]` | One [design page](06_Audio_Core_Design.md) for the audio core without an open point: process, decoders, formats, clocks, tap, threads, messages, devices, failures. No code | M0, [re-entry](Reentry.md) |
| 1. The road `[~]` | `_srpss_audio_core`, empty but real, [built on GitHub](../../Guides/GitHub_Remote_Build.md#the-audio-core) for Windows and Linux; proof that no Screensaver or Dashboard build contains it | MC, [audio core](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#mc-native-media-core) |
| 2. Sound `[~]` | Decoders, buffers, clocks, shared output, device changes, failures, proven into memory: [built](06_Audio_Core_Design.md#scope-and-status), and [seen on a real device](06_Audio_Core_Design.md#on-a-real-device-seen-once) | MC |
| 2b. FFmpeg leaves SRPSS `[~]` | The app's own sounds play through the audio core, and Qt Multimedia and FFmpeg have left all products. [Left](08_FFmpeg_Leaves.md): the first product built with it | new, 23 Dec |
| 3. The whole engine `[~]` | Gapless, ReplayGain, equalizer, fades, crossfade, [speakers, upmixing and headphones](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#speakers-upmixing-and-headphones), and loudness for songs without tags: [built](06_Audio_Core_Design.md#scope-and-status); [Voice Boost](06_Audio_Core_Design.md#voice-boost) too | M3, [playback](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) |
| 4. Visualizers hear it | The ring with its lead over the sound, and the switch between it and the system's sound: [built](06_Audio_Core_Design.md#what-the-visualizers-hear) `[~]`. Who tells the Visualizers that the player plays comes with the music's process, step 5 | M3 |
| 5. The player without a new face | First [the product's entry](Hosts.md#81-profile--settingsstorage--packaging) with its settings folder `[~]` (2 Jan 2027). Then [the music's process](Music_Process.md), queue, saved state, media keys, today's Media card as its face. It [plays files and folders](Hosts.md#files-before-a-library) before there is a library | M3, M5, [media](Media.md) |
| 6. Library | [The library's store, in twelve pieces](Library_Store.md#9-order-each-with-its-proof): tables, identity, scanner, then tag writing and saving artwork (operator, 2 January 2027: "after the scanner"), search, playlists | M2, [workspace](Workspace.md) and [library](Library.md) |
| 7. Panels on the Dashboard | The Library and Playlist widget: two panes, groups, favourites, artwork | M1, M4 |
| 8. The hand | [Panels that move and resize live](Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live), before any content, to the bar: first today's editor parted into the hand and the record it edits, without a visible change. Then the section tree with nearly empty panels in the player's window, [built in pieces](Hosts.md#the-first-window-in-pieces) | M6, [mock](04_Full_Player_Mock_2026-11-11.md) |
| 9. The window | [A normal desktop window](Hosts.md#a-normal-window), the only host of Full mode and the SMP build's Small. Full follows the [Full design](04_Full_Player_Mock_2026-11-11.md#4-full-view-design) and [visual checks](Verification.md#full-view-visual-checks): artwork, track, transport and Visualizer, then library and queue. One instance | M6, M7, [hosts](Hosts.md) |
| 10. Full view in the Dashboard | Inside the running app: the displays retire and the player's window is built, and the way back; the Visualizer [starts anew with its fade](Hosts.md#visualizer-starts-anew) ([how the switch goes](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026), [as quiet as the SMP build](Hosts.md#like-an-smp-build)) | new |
| 11. The SMP product | Installer, file types; the gate opens on the operator's word | M9, [release](Verification.md#release) |
| Later | Online lookup, [lyrics](Track_Data.md#lyrics-sources), audiobooks, sleep timer, A-B repeat, Pop Out, [moods](Library.md#55-moods), and then [Shuffle By](Library.md#54-shuffle-by) genre, group or mood | M10, [library](Library.md) |
| Last | Radio and podcasts (operator, 23 Dec: "last in that plan, or second last if we count skins") | new, [library](Library.md) |
| Deferred | Skins, until the operator says otherwise (28 Dec) | M10, [skins](05_Theme_Skin_Studio.md) |

**What of the app has to stand first** (operator, 28 Dec: the widgets' spec lands before the library and the full
player):
- **Before step 5,** whose face is today's Media card: the [widgets' settings
  spec](../../Guides/10_WIDGET_GUIDELINES.md#its-settings-declared-once) and the Media page on it. Done, accepted on 2
  January 2027.
- **Before step 6:** the same table of controls serves the player's own settings (key, kind, range, default, words), so
  that the library's keys are declared once from the start ([Settings, point
  5](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)).
- **Before step 7,** which adds the Library & Playlists widget: every other widget's page. Done with them.

<a id="what-is-a-widget"></a>**What is a widget, and what is not:**

| What | On the Dashboard | In the player's own app |
| --- | --- | --- |
| Small player | a widget: today's Media card, in Edit, slots and Arrange like every other | the same card in a small [normal window](Hosts.md#a-normal-window) on the real desktop. It snaps to edges, can be sized at any time, and its parts are arranged behind the lock. There is no compositor there, so it is in no slot and no Arrange of the widgets |
| Library and Playlist | one widget with two panes, each moved and sized by itself (step 7) | two sections of the full player |
| Full player | not a widget and nothing on a display: [the displays go and the player's window comes](Hosts.md#like-an-smp-build) | a window, with [a layout of its own](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal) (sections that share the space, with no gap and no overlap) |

What they share is one implementation of each part, one theme and one set of handles; the widgets' stored layout and the
full player's never write each other.

A step brings its settings' keys, defaults, store and tests. The rows a user sees come with the player's first Settings
tab in step 7 ([when](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026));
until then the control program and tests set them. The lead reviews every step; what is seen goes past the Visual
Auditor before the operator.

### Keeping the breadth in hand

From the operator's question on 23 December ("Are there solutions or preventative measures?"). The player is about as
big as the app beside it: more than 300 open boxes on these pages. The danger is less any one hard part than many parts
at 90 %, and combinations: products, modes, displays, two systems. What holds against it already: one shared Visualizer,
the closed gate, no import of the player from the app (`tests/test_smp_gate.py`), [no third
state](Hosts.md#80-what-sleeps-what-goes-and-what-a-profile-decides-lead-23-dec-2026) between asleep and gone, the
[budgets](Verification.md#0a7-performance-budgets) and the [non-goals](Verification.md#explicit-non-goals). Added:

- [ ] **How it feels is part of each piece** (operator, 2 January 2027: "As you do these player parts make sure to keep
      UX in mind. It will pay off in the long run"). Each piece says what the listener sees while it works, when there
      is nothing yet and when it cannot, in how few presses the usual thing is done, and how it is taken back. The lead
      looks at that before the merge, not only at the code.
- [ ] **A daily player at step 7.** Then the operator can play their own music on the Dashboard, from source, with
  library and queue. Nothing waits for that. But what they miss while they use it goes before what this page guessed.
- [ ] **A step is closed whole:** both systems, its settings (their rows from step 7 on), its tests, its failures (a
  pulled device, a full drive, a missing file). At most one step is open beside the audio core. What is left over gets a
  row under "Later", never a half-built switch.
- [ ] **New ideas go to "Later",** unless they change something that would be dear to change afterwards: a stored
  format, an identity, a process, a clock.
- [ ] **Nothing of the player goes into the largest owners** (the Visualizer's owner, the display manager). They only
  learn to offer a host. The audit (plan 14b) cuts them first.
- [ ] **The wall in the other direction:** a short list names what `smp/` may import of the app; a test refuses the
  rest. It comes with step 5's first code.
- [ ] **The listener's songs are read only** until [tag writing](Library_Store.md#9-order-each-with-its-proof) (L4a)
  stands with its undo and backups. Before that the
  player writes nothing into a music folder but a new picture file, and only when the listener chose [Store With
  Songs](Library.md#save-artwork). A test proves it.
- [ ] **What could be dropped without hurting the player,** should it ever have to be: Pop Out, online lookup,
      radio and podcasts. Only the operator drops one.

## 10. Strict milestone ladder and completion criteria

Each step follows its predecessor. Apply [P1–P5 at their consumer](Reentry.md#prerequisites) and the [handoff
requirements](Verification.md#handoff) at each exit. One repository, one canonical Visualizer, one player per user
session ([Reentry §2A](Reentry.md#2a-one-player-per-user-session)). The native media core is built first, headless, so
that nothing is ported to it later. The approved mock's [R1–R16 and P1–P8](04_Full_Player_Mock_2026-11-11.md) govern
product shape. Proposals and unresolved questions remain separate.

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
  panes](Workspace.md#3-one-library--playlists-widget-entry-two-movable-panes)
- <a id="31-identityschema-decision-mandatory-preflight"></a>[3.1 ·
  Identity](Workspace.md#31-identityschema-decision-mandatory-preflight)
- <a id="32-initial-working-ui-with-no-music-engine-yet"></a>[3.2 · What each pane
  does](Workspace.md#32-what-each-pane-does)
- <a id="33-persistence-layout-and-initial-db"></a>[3.3 · Storage](Workspace.md#33-persistence-layout-and-initial-db)
- <a id="4-playback-phase-only-after-libraryplaylist-model-acceptance"></a>[4 ·
  Playback](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#4-playback-phase-only-after-libraryplaylist-model-acceptance)
- <a id="41-servicequeue-contracts"></a>[4.1 · Service and
  queue](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#41-servicequeue-contracts)
- <a id="42-source-and-media-provider-arbitration"></a>[4.2 · Source
  arbitration](Media.md#42-source-and-media-provider-arbitration)
- <a id="5-library-maturity-is-a-pre-profile-acceptance-gate-not-future-hand-waving"></a>[5 · Library
  UX](Library.md#5-what-the-library-can-do)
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
