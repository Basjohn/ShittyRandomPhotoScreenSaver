# Re-entry · Check the architecture before a step

## Summary

How to check the architecture again before each step of SMP. It collects distant consumer boundaries from the current
plan, prerequisites by consumer, a repo audit of accepted contracts and gaps, the --smp launch gate, single-owner rules,
product invariants and the ownership map, including one player per user session: the music's process, whose clients all
other programs are.

## Index

- [Scope and status](#scope-and-status)
  - [Distant consumer boundaries transferred from the current plan (6
    Dec)](#distant-consumer-boundaries-transferred-from-the-current-plan-6-dec)
  - [0A.1 Prerequisites by consumer](#0a1-prerequisites-by-consumer)
- [0. Repo audit: accepted contracts and gaps](#0-repo-audit-accepted-contracts-and-gaps)
  - [Read only the relevant sections](#read-only-the-relevant-sections)
  - [0A.2 The `--smp` gate (operator: "Gate SMP/Library/Playlist behind --smp until
    production…](#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)
  - [0A.4 SSOT owners](#0a4-ssot-owners)
  - [0A.4a What the player takes from today's program, and what it
    builds](#0a4a-what-the-player-takes-from-todays-program-and-what-it-builds)
- [1. Product invariants (not negotiable)](#1-product-invariants-not-negotiable)
- [2. Target ownership map (one application, many
  presentations)](#2-target-ownership-map-one-application-many-presentations)
  - [2A. One player per user session (operator-approved, 13 Dec
    2026)](#2a-one-player-per-user-session-operator-approved-13-dec-2026)
    - [2B. The Screensaver: a remote control, never a player (lead, 23 Dec
    2026)](#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)
  - [2C. Three of our programs open at once (lead, 26 Dec
    2026)](#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

### Distant consumer boundaries transferred from the current plan (6 Dec)

This is the sole home for future-player follow-up. Before each step:

- Re-inventory the accepted settings/session/provider and application-service boundaries; consume existing foundations
  rather than reimplementing them. Each step adds the transactions of what it builds (output device, decoder, queue and
  library, media session).
- Revalidate the decoded-PCM/native-core seams in document 03. The endpoint volume/mute owner establishes no PCM
  selector.
- The player's panels are card families of the one theme, and skins are deferred ([document
  05](05_Theme_Skin_Studio.md)). Existing Media/Now Playing and source/provider ownership remain reusable for current
  product reasons, without new future-only machinery.
- Native surface-field primitives may later serve player visuals; that prospective consumer does not justify current
  work.

<a id="prerequisites"></a>
<a id="0a1-prerequisite-phases-from-the-architecture-checklist-mark-must-land-before-smp-work-starts"></a>

### 0A.1 Prerequisites by consumer

Assess these phases at re-entry. Close actual gaps before their first consumer: P4 before step 4 (built), P2 before step
5 (the client's link), P1 and P5 before step 7 (the player's side of Settings), P3 before step 8 (the first window). No
item is a current assignment. P3's named deliverable is the host-neutral Visualizer surface item ([Hosts
§8.5](Hosts.md#85-one-visualizer-surface-many-hosts)). What outlives the displays already has an owner of its own, the
application kernel ([Hosts §8.0](Hosts.md#80-what-sleeps-what-goes-and-what-a-profile-decides-lead-23-dec-2026)).

## 0. Repo audit: accepted contracts and gaps

Source inspection at `c974e06d8` on 12 December 2026, read again at `99a3e04fc` for the [audit of 22
December](../../Audits/SMP_Plan_Audit_2026-12-22.md). Names are search starting points. No executable
acceptance was run. At re-entry record the new revision, caller and narrow failing control for each gap.
Classify each dependency as satisfied, superseded or still needed. Preserve unrelated operator edits.

| Boundary and source evidence | What still needs proof or implementation | Start with these existing tests in `tests/` |
| --- | --- | --- |
| P1 / AC-01 · `ui/settings_tabs.py` declares lazy builders that import their own tab, `available(product)` and `pill_of`. | Prove CONFIG helper ownership and no hidden Studio value owners. The future profile must avoid importing unavailable tabs. A hidden button proves neither. | `test_settings_tab_registry_real_dialog.py` |
| P2 / AC-03 · `engine/screensaver_engine.py` registers `core/application_services.py`'s empty catalogue and admits runtime generations. `engine/engine_lifecycle.py` retires leases and terminal services. | Its first player entry is the client: the link to the music's process and what it last heard. Trace how panes and Settings lease it. Exercise first use, a music process that is not there, stale requests and terminal refusal before adding its descriptor. A registered type alone has no active consumer. | `test_application_services.py` |
| P3 / AC-02 · `widgets/spotify_visualizer/visualizer_host_binding.py`, `rendering/quick/visualizer/native_route.py` and `native/core/src/host_adapter.cpp` separate host and drawing. | Partly built on 22 Dec: the binding is host-neutral, and `native_route.py::CarriedHistory` moves a mode's drawn history between hosts. Missing: the surface item and the binding in halves ([the first window, in pieces](Hosts.md#the-first-window-in-pieces)). A window of the player's is a [class of its own](Hosts.md#a-normal-window), no role of the displays' class, which is bound to one monitor for life. Full view needs no hand-over from window to window: the Visualizer [starts anew](Hosts.md#visualizer-starts-anew), and the old one has ended before. Nor does Pop Out. | `test_visualizer_host_binding.py`, `test_visualizer_engine_worker_lifetime.py` |
| P4 / AC-05 · `core/visualizer_engine/engine_worker.py::EngineSession` drives the production beat engine. `core/media/audio_shared_source.py` shares endpoint volume and mute events. | The endpoint owner supplies no PCM. One source at a time, the change between two and the refusal of stale sound are [built](06_Audio_Core_Design.md#what-the-visualizers-hear) `[~]`. Left: who says that the player plays (step 5), and the timing on a real device. | `test_beat_engine_single_authority.py`, `test_audio_shared_source.py`, `test_visualizer_engine_paced.py` |
| P5 / AC-07 · `core/settings/settings_manager.py` suppresses unchanged publications. Reset and import have distinct semantics. `engine/engine_handlers.py` routes eligible opens through `engine/settings_session.py::use_session_route`. | Check both retained and retiring routes. Every run with a display generation takes the live session, on any desktop (R-291); a run without one (CONFIG, and the player's own window) is what is new. Affected-resource classification and rollback matter. Reuse the accepted [shared session](../Live_Settings_Transactional_Runtime_2026-11-23.md). | `test_settings_unchanged_writes_do_not_publish.py`, `test_settings_session_state_machine.py` |
| Family · `core/settings/widget_family_catalog.py` and `rendering/widget_descriptors.py` describe membership. `rendering/widget_runtime_manager.py` and `rendering/quick/widgets/family_binder.py` admit retained presentations. | Trace capability, ordinary enable, visibility, display routing and Edit geometry independently. Exercise two IDs, one capability and a moving member. | `test_widget_family_catalog.py`, `test_qtquick_family_binder.py`, `test_qtquick_custom_layout_owner.py` |
| Profiles · `core/product.py` describes each product once; `core/build_profile.py` holds the flavour. `core/settings/default_contract.py::defaults_profile` says whose defaults a profile has. | The player is one entry in `core/product.py`. A name without one is a profile of its own, with the Screensaver's defaults and its own data root, and the log says so; its main file is refused. The entry [is built](Hosts.md#81-profile--settingsstorage--packaging); its window comes with steps 8 and 9. | `test_product.py`, `test_storage_paths.py` |
| Media · `widgets/media_runtime.py`, `core/media/provider_registry.py` and `media_controller.py` support external session identity and commands. | [Step 5](Media.md) needs typed commands to the music's process and a separately fenced outbound publisher. Inspect Linux MPRIS independently where applicable. | `test_media_provider_registry.py`, `test_media_runtime.py` |

### Read only the relevant sections

Start with [live order](../../../Current_Plan.md) and [Spec](../../../Spec.md). For unfamiliar boundaries
use the [project overview](../../00_PROJECT_OVERVIEW.md) to locate the owner, then inspect the source.
Choose the matching [contract](../../Contracts.md) and [guardrail](../../Guardrails.md) per change.

- Any setting uses the [Settings architecture](../../Architecture/Settings_Architecture.md) contract first.
- Step 7's family and onboarding work uses the [widget guide](../../Guides/10_WIDGET_GUIDELINES.md)
  and [Guided Setup](../../Reference/Guided_Setup.md). For Settings navigation use
  [bucket persistence](../../Architecture/Settings_Bucket_Persistence_Contract.md).
- Source timing (step 4) and host changes (steps 9 and 10) use [Visualizer
  ownership](../../Reference/Visualizer_Reference.md), [presentation](../../Guardrails/Visualizer_Presentation.md) and
  the [change checklist](../../Guides/Visualizer_Change_Checklist.md). 
- For measurement or release, consult [performance](../../Guardrails/Performance_Optimization_Contract.md)
  or the [test guide](../../TestSuite.md) for the relevant gate.

**Before the first code of a step | Audit, tests and stable baseline**

- [ ] Record applicable Waveform and Expanded Visualizer evidence.
      `Current_Plan.md` updated **only by operator authorisation**; source SHA and changed contracts inventoried.
- [ ] Diagram widget registry/member admission, Settings UI row/Custom geometry/slot and generation lifetime. Write
      representative two-pane fake-family integration tests first; confirm no hidden second capability.
- [ ] Before step 6: design DB isolation, backup, identity and what [its one
      writer](Workspace.md#33-persistence-layout-and-initial-db) needs, pin SQLite/FTS5 capability and realistic query
      shapes. Define the versioned semantic SMP
      appearance and motion roles (section 8.2A) before pane QML is authored. Baseline Standard+Dashboard idle
      import/service/thread/widget counts and existing external Media/Visualizer replay.
- [ ] Before step 9: design how the [environment source](Hosts.md#86-environment-source-for-backgrounds-and-reflections)
      is read on Windows and Linux.
- [ ] **Gate:** no undocumented changes to shared physical/lifecycle contract. Follow
      [02](02_ShittyMusicPlayer_Implementation_Plan.md) for order.

- [ ] Before DB work verify [§3.3 test isolation and FTS5](Workspace.md#33-persistence-layout-and-initial-db). [The
  library's store](Library_Store.md) decides the first schema. Confirm [current theme](05_Theme_Skin_Studio.md)
  acceptance separately. Use neutral fake services and test-owned settings. Record baseline process counts, presentation
  ownership and [budgets](Verification.md) with the same inputs.
- [ ] Recheck [mock §6](04_Full_Player_Mock_2026-11-11.md) only when an unresolved choice affects the next slice. Build
  the long-term named-player comparison at admission. No unverified parity or codec claims.

### 0A.2 The `--smp` gate (operator: "Gate SMP/Library/Playlist behind --smp until production ready and feature rich")

- [~] **The mechanism (23 Dec 2026):** `core/smp.py::is_smp_enabled()` answers True for a run from source started with
  `--smp`; `main.py` knows the flag. In a compiled product the flag does nothing. The SMP product's own entry point,
  `main_player.py`, asks it before anything else and ends when it is shut. No environment variable, no settings key: the
  gate is a launch decision.
- [~] **Ordinary builds stay shippable all the way (operator, 23 Dec 2026):** "gate the development (to the smp profile)
  so that builds can continue to be produced until this is production ready". So the gate starts with the audio core,
  not with the first panel: `_srpss_audio_core` and its decoder files are a build target of their own, in no Screensaver
  or Dashboard payload, and those builds [refuse to finish](../../Guides/GitHub_Remote_Build.md#the-audio-core) if one
  of them is found inside. No setting, menu row, tab, default or startup cost of theirs changes. Only the SMP profile,
  or a source run with `--smp`, loads the player. From [step 2b](08_FFmpeg_Leaves.md) on the products carry the core
  once, for the app's own two sounds, as a module of its own (`_srpss_app_sound`), and still nothing of the player.
- [ ] **What it gates:** the `music_workspace` family's availability in `core/settings/widget_family_catalog.py` (absent
  from the catalog's available set, so no Settings row, no capability activation, no CUSTOM slot, no import); the
  `available()` of the player's Settings tabs (§14); the `smp` Media provider; the start of the music's process, and
  with it the SMTC publisher; the SMP desktop host entry point. With the gate off, every one of these is unreachable and
  `test_smp_cross_product_dormancy.py` (planned; `tests/test_smp_gate.py` holds the imports now) proves zero cost.
- [ ] **What it never gates:** existing Standard/Dashboard behaviour, defaults, presets or layouts. A profile that saved
  `widgets.music_workspace.*` while gated-on keeps the values when gated-off (inert, not deleted).

- [ ] At step 11 lift the development flag only after release acceptance. Enable Dashboard and SMP by default and remove
  the temporary flag. The Screensaver never gets the player: it stays a remote control
  ([2B](#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)). Capability availability never starts
  playback or activates a family by itself. Preserve inert saved data.

### 0A.4 SSOT owners

| Thing | Owner | Never |
| --- | --- | --- |
| product identity (Standard / Dashboard / SMP) | `core/product.py`, one entry for each, told by the entry point; the development flag `--smp` is `core/smp.py`'s | a settings key, an env var, a second resolver, a comparison with a name |
| `music_workspace` family, two member ids | `core/settings/widget_family_catalog.py` + `rendering/widget_descriptors.py` | a second capability, a third pane identity without operator authorisation |
| `widgets.music_workspace.*` (enabled, per-pane visible/monitor/position, appearance) | canonical defaults + `SettingsManager`, profile-scoped, as every widget's | the library DB, a sidecar |
| every other player setting (output, DSP, library policy, environment source, SMP layout tree and slots, skin choice) | the player's own store, [in the music's process](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026) | `widgets.*`, a second store, cache or writer |
| player state (queue, position, history, play counts) | `PlaybackService` and `LibraryRepository` in the media host, in the shared non-settings data root | the settings store: each write there is a settings change every listener hears |
| library, playlists, favourites, groups, art cache index | `LibraryRepository` in the media host (SQLite in the shared non-settings data root), its only writer; the scanner runs there | `profile settings JSON`, tags, QML, a window's own connection that writes |
| playback, queue, state revision | `PlaybackService` + `QueueController` in the media host, one per user session ([§2A](#2a-one-player-per-user-session)) | Media widget, playlist pane, SMTC, GSMTC, any program with a window |
| the link to the music's process and what it last heard | the client, an application service of the app's kernel (P2), so that it outlives a display generation; panes, cards and Settings lease it | a queue, a playing state or a library of its own |
| real-time PCM delivery, DSP, device clock and output | the native C++ audio core, driven by `PlaybackService` | Python callbacks, Qt Multimedia, QML or the QRhi render core |
| the player's sound for the Visualizers | the ring's reader `smp/audio/visualizer_sound.py`, a `SoundSource` at the one source boundary of the controller-owned BeatEngine (P4) | a second engine, a loopback of SMP's own output |
| Media provider kind (`external_gsmtc` / `internal_service`) | `core/media/provider_registry.py` typed descriptor | an AUMID spoof |
| the player's Settings tabs | the tab registry descriptor (P1), §14 | per-tab if/elif chains |
| icon and artwork precedence | §15 (`images/SMP.ico`; `core/media` artwork resolver) | per-widget copies |
| pane and panel arrangement | Dashboard: the ordinary CUSTOM owner and layout slots; SMP host: one Full section tree with semantic slots (§16) | pixel rects alone |

<a id="what-the-player-takes"></a>

### 0A.4a What the player takes from today's program, and what it builds

From a look at the whole program on 2 January 2027 (operator: "make use of shared code opportunities where it could have
brought any extra benefits? ... keep in mind our dormancy contracts"). A builder of a player's piece reads its row
first. With files and lines: `.artifacts/evidence/audits/code/20270102_dead_and_shared/`.

| Wanted | Taken | Built anew |
| --- | --- | --- |
| Messages over the pipe | One module for both, `core/process/messages.py`: the music's framing (`frames.py`), and the Theme Studio's preview takes it in place of its own (`preview_protocol.py`, `pack`, `Unpacker`). When stage A is merged | Server and client; the helpers of `core/running_apps.py` become public |
| Files written whole | `atomic_write_bytes(durable=True)`: the settings' own safe write, everybody's since 2 January | |
| The store, the database, walking folders | | All of it: nothing there fits, the pages say why |
| Start, kernel, services, leases | As they are, with a generation for the app itself beside the displays' | |
| The window | Its hidden first show, its reveal at the second frame and its end leave `ui/studio/surface.py` as two parts both use (with piece 4); where it stood (`ui/settings_window_placement.py`, `ui/widget_screen.py`); full screen (`device_geometry.py`); `bootstrap.host_quick_window` | Its class |
| Title bar, edges, its buttons | The painted parts of the Studio; bar and edges become one file that only sends signals | |
| Fade of the whole window | `QuickStartupRevealCoordinator`, without `generation_fade` | |
| Movement, reduced motion | The rows that arrive, leave and move in the Studio's `ThemePanel.qml` | [The part that moves things](05_Theme_Skin_Studio.md#motion). Nothing today asks the system about reduced motion |
| The long list, covers in rows | | A list over pages of numbers, one picture a row. The Studio takes it back later |
| Cover of the song that plays | `media_artwork.py`, `ArtworkFadeImage.qml`: cutting dark bands becomes a switch, the key the whole content | |
| Small covers | `WorkerTree`, and the rule why Qt reads from a file | The short worker |
| Small mode's card | `MediaPresentation.qml` and its model, once they load alone (below) | The host that gives it a frame |
| Snapping and sizes in Edit | `rendering/custom_layout_contract.py` | The tree of sections and its undo |
| The Visualizer, theme, audio core | As they are, through the [surface](Hosts.md#85-one-visualizer-surface-many-hosts) | |
| Buttons, menus, questions | Later perhaps the Studio's, when they take their colours as a property | In the card roles first |

**To be freed before it can be taken:**

- [ ] *What one card loads* (before the player's window). The Media card's model brings 137 of our modules, numpy and
  the feeds. Three lines do it: `core/settings/models/__init__.py` (the snapshot of all Visualizers),
  `card_scaffold.py` (the table of all cards) and `widget_settings.py` (the feeds' catalogue, goes with B0). Names are
  handed on when they are asked for. *Proof:* a count of modules, as the kernel has.
- [ ] *The glyphs' tip* (when the surface's layer stands): built by hand five times, in fixed dark blue that no theme
  reaches. One `GlyphTip.qml`, its colours from roles; seen under a light theme before the merge.

<a id="one-feature-some-products"></a>

**One feature, some products.** Each question has one place that answers it, and that stays: what a product is
(`core/product.py`), whether a tab is there (`available(product)`), a service (`available()`), whether the user switched
it on, whether this PC can draw it, whether a build holds it. A feature of the player follows four lines:

1. It asks for an ability, never for a product by name. A new question is a field that all three answer.
2. One descriptor, and the code behind it is loaded through that alone. Off means no module, timer, thread or file.
3. Who *shows* asks for what is available here. Who *stores or repairs* knows everything, or a layout slot taken to the
   other product loses its card for good.
4. What a shipped product and the player both use stands outside `smp/` and `core/music_link/`: no build holds those two
   before the gate opens.

- [ ] *A card family for some products only* (before step 7's first card): `available(product)` in
  `widget_family_catalog.py`. Without it Library & Playlists shows up in the Screensaver's Settings, Guided Setup and
  search. Repair (`capability_activation.py`, `layout_slots.py`) goes on asking for all.
- [ ] *Settings taken over from another product* (before the player has a build; today between Screensaver and
  Dashboard already): an import carries the other's own defaults along as if they had been chosen, a Dashboard's "second
  monitor only" among them, and the Screensaver's other monitors stay dark. A value that is the other product's own
  default (`PROFILE_DEFAULT_OVERRIDES`) is left out, and the import's window says so. *Control:* a value the user
  did change comes along.
- [ ] *The player does not pause for the Screensaver* (lead): its entry in `core/product.py` says so today, and [nothing
  pauses Small mode](Hosts.md#82-real-desktop-ui-and-pane-geometry). Under the saver nobody sees the Visualizer, so
  [`covered`](Hosts.md#nobody-sees-it) rests it; on a monitor the saver leaves alone it goes on.

## 1. Product invariants (not negotiable)

- [ ] Same repository, same mode registry, same preset/catalogue, same controller/logical/FFT/source freshness
      semantics, same shared Quick implementation for compatible visualizers. No SMP-specific shader/mode fork, no
      second Qt theme engine, no parallel player-specific visualizer Settings builders.
- [ ] Standard SRPSS when the player feature is disabled has zero new decoder/DB/SMTC/PCM worker/device/session cost,
      zero imported SMP implementation tree on common Quick/module import, and no new QML scene object activation.
      Dashboard without music-workspace/player admission is equally dormant.
- [ ] Shared library/playlist/database state is not ordinary widget lifetime. Hide or close either pane, enter Expanded
      Media, open Settings, switch visualizer modes or pop out a renderer without stopping playback, clearing queue,
      closing shared DB mid-write or losing metadata.
- [ ] One playback service and one queue authority per user session, in the media host
      ([§2A](#2a-one-player-per-user-session)). No dual command ownership via Media, playlist pane, SMTC or external
      GSMTC. These are control adapters to the service.
- [ ] Audio output and visualizer analysis are distinct: actual audio can play with no visualizer; choosing
      another player pauses SMP ([one switch](Media.md#42-source-and-media-provider-arbitration)); source choice is
      explicit and never feeds an internal track both
      through decoded PCM and WASAPI simultaneously.
- [ ] Metadata scanning/editing is bounded, cancellable and off GUI/render/audio-critical lanes. No auto rewriting tags,
      modifying artwork inside sound files or auto deleting duplicates. User groups/favorites persist in the library
      database, not in genre/comment metadata or `profile settings JSON`.
- [ ] **One widget entry / two independent panes:** one family activation and one grouped Settings entry, two separate
      retained presentation identities/rectangles, separate optional visibility, independent route/position/size, one
      shared library state model. Moving one pane never drags/reanchors the other by hidden coupling.
- [ ] Retain the accepted SettingsSession lifecycle and strict retirement barriers; the player adds its own operations
      to that policy. Test that settings never implicitly activate playback.
- [ ] New optional Qt/WinRT/metadata/library imports are lazy. Registry/Settings metadata itself remains pure and
      side-effect-free; no COM, SQLite open, audio device or network at import time.
- [ ] Screensaver/Dashboard one-QQuickWindow-per-display contract remains. SMP native host and optional Pop Out must own
      their own bounded windows, but never permit two active renderers for the one visualizer or two analysis clocks.
- [ ] Operator mutable presets are immutable only as **ownership boundaries**, not as data snapshots: never pin current
      preset values as test oracle. Tests use synthetic owned fixtures and the stored references and replay performance
      oracles.
- [ ] No podcasts or radio before their own step, [the last
      one](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates). Optional lyrics
      start local embedded/.lrc only. MusicBrainz/Cover Art Archive and optional matching are opt-in and
      rights-conscious; audio format support is measured and disclosed, not promised as universal.
- [ ] Follow [verification and authorised build rules](Verification.md). Use CLI arguments and sidecars.

## 2. Target ownership map (one application, many presentations)

```text
The app: Dashboard or SMP entry point (profile + host selection)
  |  canonical SettingsManager/defaults/schema/repair (profile-scoped)
  |  canonical capability catalog + lazy registry (no service startup)
  |
  +-- the client [an application service of the kernel: the link to the music's process, what it last heard]
  |
  +-- MusicWorkspace feature activation [Dashboard and SMP; never the Screensaver]
  |     +-- MusicWorkspaceDisplayAdapter (display-local, leases the client)
  |     |      +-- music_library pane [its own rect/edit/route/visibility]
  |     |      +-- music_playlists pane [its own rect/edit/route/visibility]
  |     +-- one Settings entry 'Library & Playlists' (two internal geometry groups)
  |
  +-- the `smp` Media provider (the Media card shows the player through the client)
  |
  +-- one canonical Visualizer controller -> one logical clock/DSP -> one current render host
  |     +-- its sound: the ring of the music's process, or the system's output
  |     +-- Dashboard selected display Quick scene (existing)
  |     +-- SMP docked Visualizer OR SMP popout native Quick host (never both active)
  |
  +-- ExpandedPresentation policy, reused semantics
        +-- Expanded Visualizer in SRPSS/Dashboard (Plan 01)
        +-- Expanded Media, the layout of Full mode (the player's window)
        +-- immersive: the player's window in full screen, the Visualizer alone

        versioned local pipe (commands, state)   ^        shared memory (the ring)   ^
                                                 v                                   |
The music's process, the media host [one per user session, no window (2A)]
  +-- PlaybackService: commands, state, QueueController, the saved state
  |     +-- native audio core (decoder threads, DSP, the device, the ring)
  |     +-- the outbound media session and the media keys
  +-- LibraryRepository (the database's only writer, search, metadata, artwork) and the scanner
  +-- the player's settings store

The Screensaver: a remote control with the basic set (2B)
```

Names are illustrative: align with current descriptor/adapter conventions. **Constructing the Library QML starts no
music's process, and the client is no singleton in a shared import.** In both processes a service is made and retired
explicitly, for a real consumer; loose process-global singletons that survive shutdown are forbidden.

<a id="2a-one-player-per-user-session"></a>

### 2A. One player per user session (operator-approved, 13 Dec 2026)

- [ ] The owner is a small process of its own, the media host ([design](Music_Process.md); operator, 23 Dec 2026; [audit
  F1](../../Audits/SMP_Plan_Audit_2026-12-22.md)), started by the first program that [asks something of
  it](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026). It is the one home
  of the music: `PlaybackService`, the queue, the saved state, the media keys, the device and the library's database
  with its scanner ([§0A.6](Verification.md#0a6-lifecycle-contracts)).
- [ ] Every other process with the player in it is a client. It sends commands over a versioned local pipe, and its own
  Visualizer worker reads the owner's PCM from shared memory. A client never decodes, never opens a device for music and
  never writes the database; it reads the library through the media host, or read only by itself where a page gives a
  measured reason.
- [ ] **Never two of them, guaranteed by the system and not by a look around (operator, 23 Dec: "only one native audio
  core plays at once").** The music's process locks a file in the library's folder before it opens anything, on both
  systems: one lock for each data folder, so also for one user with two Windows sessions, and the system lets it go when
  the process dies. Where the lock is held in another session, the player says that it runs there, since its sound's
  memory cannot be reached from here. The lock file stays in the library's standard folder when the library itself
  is [moved elsewhere](Workspace.md#where-the-library-stands), or two processes would lock two places. The pipe
  carries the realm of the data folder in its name, as the link between our apps does (`running_apps.shared_realm`); the
  shared memory's name is random and told over the pipe alone: a test's player on a folder of
  its own must never find, steer or hear the user's (plan audit, 27 Dec). Test: two realms side by side see nothing of
  each other. A second one finds it taken and ends, and its app joins the first. The link between our apps
  ([`core/running_apps.py`](../../../core/running_apps.py)) only tells who is there: two that start at the same moment
  would each see nobody. Test: twenty pairs started together leave one process and one device open.
- [ ] **Never two layers of signal.** A Visualizer has one source: the music process's memory while SMP is the chosen
      player, paused or not, Windows' output otherwise, never both.
- [ ] **Never two players on the screen.** The standalone player, started while a Dashboard has SMP on, hands its files
      over the music's pipe, brings the Dashboard into Full view and ends (lead's proposal). The other way round: a
      Dashboard that has SMP on, started while the standalone player is open, brings up its displays with the small
      player on them, and when its first picture stands the player's own window fades out and its program ends. The
      Dashboard is the one that stays both times, because it can show the player and the player's profile cannot show
      displays. The song does not notice. A Dashboard without SMP leaves the player alone, and of their two Visualizers
      the one started last shows ([2C](#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)). Each asks the other
      [over the pipe](Music_Process.md#3-the-pipe) ("come forward").
- [ ] The screensaver build is never the owner and never starts one; it is a remote control
      ([2B](#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)).
- [ ] **Two products of different age** (lead, 2 January 2027). Each product is installed and updated by itself, so the
  process may be older or newer than a window. It is the program file of whichever app started it.
  - *The window is newer:* it asks the process to make room. That one saves queue and place, ends at the next pause or
    change of song and says why, and the newer one starts. If music played by the listener's press, it goes on by
    itself: [the press is handed over](Music_Process.md#3-the-pipe). What is heard of it is the time of one program
    start between two songs; measured in a build.
  - *The window is older:* it has the [basic set](#2c-three-of-our-programs-open-at-once-lead-26-dec-2026) and says
    which of our apps needs an update for the rest. Alone, it starts a process of its own age, which plays files and its
    queue, goes on with a newer library [as far as the file allows it](Library_Store.md#7-versions-copies-failures) and
    says so where it does not.
  - Settled with the pipe's first version, because only what the first version can already say works later. Test: each
    of two made-up versions first and second, with a song playing.
- [ ] When the last window of the Dashboard or the player closes, playback fades out, the queue and position are saved
  and the media host ends. The next start restores them without auto-play.

### 2B. The Screensaver: a remote control, never a player (lead, 23 Dec 2026)

Operator: in the Screensaver profile "SMP and its widgets are dormant there and all it does is be a thin control client
like we already are for spotify", and "we only ever want one visualizer and one audio core going at once. If the
screensaver overlaps with the dashboard, the dashboard enters our pause mode."

**It never starts the music's process.** Two reasons: any input ends the saver, and a saver with a password runs in a
job of Windows' own, which ends everything the saver started when the PC is unlocked (Raymond Chen, The Old New Thing,
25 August 2006). A song begun there would be cut off at the unlock.

- [ ] No SMP tab, no Library & Playlists family, no queue, and no module of the player in its import list. A test
  refuses them.
- [ ] Its Media card shows and controls SMP through [our own small
      connection](#2c-three-of-our-programs-open-at-once-lead-26-dec-2026), with the basic set and nothing more.
- [ ] Its Visualizer hears SMP with the same worker the Dashboard uses. The worker reads the music process's shared
  memory while SMP is the chosen player, and listens to Windows' output otherwise. The same if it cannot read that
  memory, because one of the two apps is older: a reader refuses a version it does not know, and today the Visualizer
  would then stand still (plan audit, 27 Dec). Reading opens no device and starts nothing. It is also the only way while
  SMP has the device to itself, because then Windows' output has nothing to listen to.
- [ ] Settings of the player are neither read nor changed there.

**Pausing the Dashboard never touches the music.** The pause holds pictures (decision 14 of the [pause
owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec)); the song, the queue and the sound device live in
the music's process, which does not know of it. So the saver has nothing to fetch from the paused Dashboard.

- [ ] For that to hold, nothing a song needs may hang on the app's clock or window: the next track, crossfade, sleep
  timer, Night Mode, play counts and Windows' media session all belong to the music's process. Tested with the app
  paused, and with it hung.

**How our apps know of each other,** and the Dashboard's pause under the saver, are needed without SMP too. Both are
built and have their box in the [quality of life round](../../Tasks/QoL.md). SMP adds no second way of its own.

### 2C. Three of our programs open at once (lead, 26 Dec 2026)

The operator asked what happens with the player, the Dashboard and the Screensaver open together: whether they compete,
and whether a media key makes all three play. **They cannot, because only one of our processes can play at all, and it
is none of the three:** the music's process ([2A](#2a-one-player-per-user-session)). The three are windows onto it.

| Who does what | Screensaver on the screen | without it |
| --- | --- | --- |
| Sound, queue, library, Windows' media session | the music's process | the music's process |
| Pictures, Visualizer, listening to the sound | the Screensaver | the Dashboard, or the player's own window |
| The Dashboard's displays | paused, as built (`PAUSE_SAVER`); their connection stays | at work |
| The player's window, in the Dashboard's Full view too | only its Visualizer is parked (decision 14 of the [pause owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec)) | at work |

So at most three processes stand, one of them asleep. Player and Dashboard are never both there for long
([2A](#2a-one-player-per-user-session)). If they are, because two versions are installed that cannot hand over, the one
started last shows the Visualizer and the other pauses its own: the same rule, one more reason in
`engine/pause_owner.py`.

**Our own small connection.** One client, the same code in all three, speaks to the music's process over its local pipe.

- [ ] **Our player through our connection, everybody else's through Windows.** Windows' media session is made for
  programs that do not know each other. It tells a place now and then and not exactly, knows no queue and no chosen
  player. Then the Screensaver needs no exception of its own ("reads our own session"), and Linux gets the same without
  a second way.
- [ ] **A basic set that never changes its meaning:** what plays (title, artist, cover, length, place), the chosen
  player, play, pause, next, previous, seek, volume, where the Visualizers' sound lies, the sender's version, the name
  of this run of the music's process, "make room", "come forward", who shows the player's window, "I close" and "I end"
  with its reason ([each one](Music_Process.md#3-the-pipe)). Every version understands it, so an old Screensaver beside
  a new player still works. The Screensaver gets this set and no more. Everything else (queue, library, equalizer) is
  for a window of the same version.
- [ ] **All windows show the same,** because none keeps a state of its own. The process sends what changed, once, to
  whoever is connected; a window works out the running place from (place, moment, speed). Nobody asks on a timer.
- [ ] **The chosen player is one choice for all of them.** Whoever picks Spotify in the player sees Spotify on the
  Screensaver too. Where the music's process does not run, each program keeps its own provider setting, as today.
- [ ] **Windows send what they want, never "the other way round".** "Play", "pause", this volume, this song: the last
      one counts. A step (next, previous) says from which song, so two hands at once are not two steps.
- [ ] **An open connection says who is there,** as in `core/running_apps.py`. No music's process: one attempt at the
  start of a lease and none after; that link's news says when to try again, so the music's process says there, too, that
  it runs. The Screensaver never starts it.
- [ ] The client stands outside `smp/` and imports nothing of it (no codec, no database, no audio core): the test over
  the Screensaver's import list allows this one module.

**Media keys.** Nobody of ours has to give way, because nobody of ours but one takes them.

- [ ] **No window of ours ever acts on a media key,** in front or not: not the player's window either. It is let through
  to Windows, which gives each press to one media session. Ours has one, the music's process's. So it does not matter
  which of our windows is in front, and a press counts once. True today for Dashboard and Screensaver; a test keeps it.
- [ ] **While another player is relayed, SMP has no session.** Else Windows might give the key to a paused SMP although
  the user chose Spotify, and two songs sound. It comes back when SMP is chosen again.
- [ ] **A key starts nothing.** Without the music's process it goes to whom Windows picks.

| Chosen | The Play key |
| --- | --- |
| SMP, playing | pauses SMP |
| SMP, paused, nothing else played since | SMP goes on at its place |
| SMP, paused, a browser played last | the browser: Windows gives the key to whoever played last, for every player alike. We take no key away from others (no keyboard hook); our list marks what plays, one click away |
| Spotify | Spotify |
| Only thin programs of ours are open | as today: they take no part |

- [x] **Windows accepts the session of a process that shows no window,** and a press reaches it ([tried on 2 January
  2027](Music_Process.md#9-to-be-shown-first)), so the music's process publishes it itself. On Linux it does the same
  over MPRIS.
- [ ] **Proof of the whole:** the three started in all six orders over pretended sound, and each killed in turn. Always
  one open device, one writer of the library, one media session, one Visualizer at work; one press is one command.
