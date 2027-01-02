# The player's Settings: store, live changes and tabs

## Summary

The player's Settings: its store in the music's process, reversible live changes, service and device reconfiguration,
preserved retirement barriers, and the player's side of the Settings window. It sits on today's shared Settings
foundations and keeps the Appearance Theme and skins from owning player state. All boxes are future work.

## Index

- [Scope and status](#scope-and-status)
- [9. Player-oriented Settings: preserve SRPSS dormancy, add safe live
  policy](#9-player-oriented-settings-preserve-srpss-dormancy-add-safe-live-policy)
- [14. The player's Settings](#14-the-players-settings)
  - [Sound while listening](#sound-while-listening)
  - [14.0 One Settings window, the same pages, one owner of the values (lead, 23 Dec
    2026)](#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

[Recheck shared Settings](Reentry.md) first. [When each part
comes](#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026): a step's keys, defaults, store
and tests with the step, the rows from step 7 on. The Appearance Theme and [skin](05_Theme_Skin_Studio.md) never own
player state.

**From step 7 on | Settings lifecycle and full cross-product regression**

- [ ] Presentation-descriptor Settings priorities and reversible live changes; service/device reconfigure and renderer
      deferred rebuild; preserve all required retirement barriers.
- [ ] **Gate:** repeated Settings/desktop mode/Pop Out/SMTC/window close cycles preserve media state and bounded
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
  On close, compare the renewed mode and camera, and that no old frame shows. Negative control
  keeps a hidden Visualizer ticking. Count lost leases and retained handles across repeated cycles.
- [ ] Verify an output-device transaction can be refused without silently changing service identity or
  clearing queue history. Keep explicit scans, network requests and file writes outside reversible previews.

- [ ] One `SettingsManager`/canonical schemas/preset and theme authorities. Three axes: application profile eligibility,
      Settings navigation/presentation descriptor, setting-specific live/recreate/defer policy. UI cannot declare a
      low-level unsafe change live.
- [ ] The player's settings are a store of their own in the music's process
      ([§14.0](#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)), one part for each
      feature, with its own models, declarations and cost contracts, never keys inside the app's sections. A key is
      declared once, and its row, model, admission and default come from that; only where a pane stands stays under
      `widgets.music_workspace` ([§0A.4](Reentry.md#0a4-ssot-owners)). No key, stub, placeholder root or flag before
      admission (operator, 19 Dec: "no frankenstein").
- [ ] The few keys the app itself keeps for the player (where a pane stands) are named in
      `engine/settings_live_apply.py`: an unnamed key takes the full rebuild. Closing Settings must not touch playback.
      A slider (volume, EQ) is heard while dragged and written once, at release, with its line in `CONTRACTS`.
      Per-device memory and EQ presets grow with use: they are entries under one declared key, never new keys.
- [ ] **Each output device remembers its own volume** (lead, 24 Dec). A device never seen starts softly and says so;
      from there it rises as in every engine. The core gets the table with the engine and at each change, for the first
      sound on a new device is played before any host could answer; the values belong to the player's store ([audio
      audit, D3](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#d3-another-device-the-same-volume)).
- [ ] **Each output device also remembers whether the PC's sound effects are skipped** (operator, 27 Dec). [The core's
      side is built](06_Audio_Core_Design.md#past-the-pcs-sound-effects) `[~]`: a wish in the `output` command, and the
      state says for each device whether it offers it and why not. The table of devices goes to the core with the
      volumes'. Off for a device never seen; greyed with its reason where a device does not offer it.
- [ ] Order of the player's side: the tabs of §14.0 (the same detailed mode builders for Visualizers).
      Screensaver/Dashboard current tab order remains unchanged unless operator chooses otherwise.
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

## 14. The player's Settings

Operator: "When SMP is available (Library Widget ON) a new SMP Tab should exist in settings allowing for well organised
adjustments to items related to SMP and audio processing. Use Pills and maintain high quality thematic UX. We should
already have in the plans for what to hide when running an SMP only build and how to do it."

### Sound while listening

- [ ] In Full offer a compact Qt Quick sound panel beside the transport. Start with output, volume and the
  active processing summary. Open EQ, speakers and upmixing, Night Mode, Voice Boost, crossfade and ReplayGain
  as needed. The panel and the Settings pages share the same values, availability and commands. Leave
  infrequent setup in Settings. Keep playback, list focus and the current song visible where space permits.
- [ ] Offer an expandable path from source through active processing to actual output. For example, FLAC,
  24-bit, 96 kHz stereo → ReplayGain, EQ, Voice Boost, limiter → speakers, 48 kHz stereo. Read the engine's
  facts, including the real processing order and any conversion. Distinguish requested settings from the
  device in use. Omit inactive stages, state unknowns honestly and refresh on changes without a polling loop.
  Fold the path vertically on a narrow panel. Leave it closed for listeners who never ask.
- [ ] Use the [NM and VB lamps](04_Full_Player_Mock_2026-11-11.md#2-the-operators-annotations-as-requirements). Keep the
  switch distinct from Voice Boost strength. Off bypasses lift and compensation entirely. Preserve the chosen strength
  for next time. On at zero has no lift. Follow the [strength
  design](../../Audits/Voice_Boost_2026-12-31.md#a-later-settings-control). Reflect a switch request immediately. Use a
  steady partial ring and accessible “On · preparing” while waiting for measurement, a filled lamp when operating, and a
  clear reason if unavailable. Never blink, animate with syllables or claim the effect is operating without data. The
  sound still follows its own ramp.

### 14.0 One Settings window, the same pages, one owner of the values (lead, 23 Dec 2026)

The operator asked: (A) an SMP tab with pills and a SETUP page in the Dashboard's Settings, while the standalone player
spreads the same settings over tabs, "the same keys/settings across applications we are simply editing them from a
different source"; or (B) a Qt Quick settings window of the player's own, opened from the player only. "Or C/D/E?"

**Decided: one Settings window with two sides (2 below), and panels inside the player** for what one changes while
listening. Where this and a box elsewhere differ, this holds.

**1. Two faces, two jobs.**

| Face | For | How |
| --- | --- | --- |
| **Panels in the player** (Qt Quick) | what one changes while listening: equalizer, device, speakers, crossfade, sleep timer | open at the button they belong to, in the small player and in Full view; heard at once, no Save; "More" opens the right page of Settings |
| **The Settings window**, the app's one | everything, those included | the window of today, in every product |

Not B as a window: Visualizers with their Studios, 3D Quality, Themes and Accessibility are needed by the standalone
player too, and they live in today's window. A second one would mean two designs, two Undos and two places to look. It
also could not turn SMP on, because it would only exist once SMP is.

**2. One window with two sides, each with its own tabs (operator, 23 Dec).** The Dashboard's Settings has a second side
for the player: beside SRPSS SETTINGS stands SHITTYMUSICPLAYER, faint, and a click on it swaps the title and the tabs.
The player's side has the tabs the standalone player has, so there is one arrangement to build, test and learn. This
is what the boxes below build.

| Tab | Dashboard, SRPSS side | Dashboard, player's side | Standalone player |
| --- | --- | --- | --- |
| Sources, Display, Transitions, Widgets, Layout, Quick Start | yes | - | - |
| Setup, Playback, Sound, Library, Player, Online (while a feature of it is on), Advanced | - | yes | yes |
| Visualizers, 3D Quality | yes | yes, the same page | yes |
| Accessibility, Themes, About | yes | - (they belong to the window) | yes |

- [ ] Put [Player Source](Media.md#player-drawer) in the existing part list for each layout. The same part
  descriptor supplies placement, visibility and presentation in Edit and Arrange. Use its existing visibility
  flag for Hidden. Never store a second visibility toggle or persist a space-saving substitution.
  The player menu and Media card context menu open the same chooser even when hidden. The Player page owns
  the preference to pause the outgoing external player on local Play. Keep these separate from the photo
  Sources tab and from Visualizer Feed. Visibility changes never change playback or create another provider key.
- [ ] A tab is declared once, in `SETTINGS_TAB_DESCRIPTORS`, with the sides it stands on beside `available(product)`. A
      tab on both sides is one page with one state, never two. The window keeps its one list of keys and its one stack;
      a side only chooses which buttons the column shows. The player's tabs are in the Dashboard's list from the start
      as empty places, so turning the Library on adds nothing to an open window.
- [ ] **The switch.** It exists only in the Dashboard and only while Library & Playlists is on. At that moment the
  player's name slides out from behind the title, which shows where its settings are. The Screensaver and the standalone
  player have a plain title.
  - [ ] It stays there, faint, and one click swaps (operator, 23 Dec: "always faintly visible if the widget is
        enabled"). The title in front reads SRPSS SETTINGS or SHITTYMUSICPLAYER SETTINGS; the faint one is the name
        alone behind a small triangle, so the word SETTINGS marks the side one is on. Measured in the title's font: 168
        and 316 px for the full titles, in a window at least 1280 wide.
  - [ ] Faint is a colour role of the theme with a contrast that can be read in every theme, light ones included, and
        never an opacity. It brightens under the pointer.
  - [ ] A title bar is not where one looks for settings, so there is a second door: the Widgets tab's Library &
        Playlists page has a button that goes to the player's side.
- [ ] **The swap,** about a quarter of a second: the clicked name slides to the front and brightens, the other goes
  behind it and dims, and the column of tabs changes with it. The page itself changes at once: a fade over a whole
  QWidget page repaints it in every step.
- [ ] The title bar still moves the window: a press that moves drags, one that does not switches. The switch can be
  reached and used with the keyboard.
- [ ] Each side remembers its last tab and pill (`ui.last_tab_key` is one for the whole window today). "More" in the
  player and Settings in Full view open the player's side; Settings from the Dashboard opens the side last used.
  Changing sides changes no mode of the app.
- [ ] If Library & Playlists goes off (Undo, Reset, an import), the window goes back to the SRPSS side.
- [ ] Nothing of the player's side is built or imported before its first visit.

**3. Setup makes a feature dormant, as Widgets' SETUP does.** A feature is a descriptor like
`widget_family_catalog.WidgetFamilyDescriptor`: name, one sentence, what it needs, its module. Off means: its module is
not imported in either process, no thread, timer, connection or database table of its own, and no page, panel or menu
entry; what was set and saved is kept. Playback, sound and library cannot be turned off. Optional: radio, podcasts,
online artwork and tags, lyrics, writing tags, media keys with Windows' overlay, toasts. The door stays where it is:
Widgets' SETUP turns on Library & Playlists, and the player's side of Settings appears. A test starts both processes
with every feature off and refuses their modules in the import list.

**4. The music's process owns the player's settings; every window asks it.** This is what makes "the same keys from a
different source" safe. The app changes these values and the music's process works with them, so two programs would hold
one file, and each writes its settings file whole. Tried on 23 December with two programs on one test folder: each set a
key of its own, and the first one's was gone.

- [ ] **Before any of this is built the lead designs it whole** (plan audit, 27 Dec). The
      [architecture](../../Architecture/Settings_Architecture.md) calls a second store a redesign for the lead, and this
      is one: defaults, migration, the refusal of a bad value and Reset are `SettingsManager`'s today. To be said: what
      does it in the music's process, how a window's Cancel, Undo and Reset reach it, and that the boxes above, written
      for the shared Settings session, follow.
- [ ] One store for the player's settings, in the music's process, in a file of its own in the SMP profile's folder. It
      is the only writer. **Not the store of today** (audit of 2 Jan, tried): `JsonSettingsStore` cuts keys at their
      dots, so a table by the names of devices, and the equalizer's presets, are gone after a reload, and it carries the
      forms of the widgets' and Visualizers' older versions. Nor `SettingsManager`, which brings the Visualizers' models
      (0.8 s). The lead's first choice: one small file, written whole (`core/utils/atomic_files.py`) from the table of
      controls; a few dozen keys need no slices.
- [ ] A window sends "set this key" and gets every change back, whoever made it. So the panel, the Settings page and a
      second window show the same value at once. It holds the last known values to draw from and never writes a file.
- [ ] While a slider is dragged, the value is sent as a trial and heard; at release it is stored, once. Undo takes one
  such gesture back, on the page as on the panel.
- [ ] A page that needs the process starts it (0.3 s, no device opened). If it cannot start, the page says so and keeps
  its controls shut. It never writes around it.
- [ ] Closing Settings renews nothing for these keys: they are not in the app's store, so `settings_live_apply` never
  sees them. A Reset, export or import of the Dashboard leaves the player alone; Advanced has the player's own.
- [ ] What belongs to the program on the screen stays in its own profile: Visualizers, theme, 3D Quality, windows,
  widgets, and where the two panes of the Library widget stand.

**5. A control is declared once and drawn twice.** Key, kind, range, step, unit, default, name and help text stand in
one table beside the feature. The Settings page and the panel are both built from it, so a range or a word can never
differ between them; a test compares the two. It is the table of the [widgets' settings
spec](../../Guides/10_WIDGET_GUIDELINES.md#its-settings-declared-once), its kinds of control included, and not a second
one: without Qt in it, so that the music's process reads it too. If Settings itself moves to Qt Quick one day, these
pages come along for the price of one builder.

**The Screensaver has none of this:** no player's side, no store, no page
([2B](Reentry.md#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)).

**When:** every step brings its settings' keys, defaults and tests; the store and its clients come with step 5. The rows
a user sees come with step 7: the player's side with its first tab, with Setup and the Library page, and with the rows
of what is built by then (Playback, Sound). Until then the control program and tests set the keys. From step 7 on a step
brings its own rows. The panels come with steps 7 and 9, the standalone player's Settings with step 9.

- [ ] **Declaration:** one `SettingsTabDescriptor` (P1 / AC-01) for each tab of the player's side, with a lazy builder,
      `pill_of(view_state)` where it has pills, and `available(product)`: the gate is open, and the product is the
      player itself or has its `music_workspace` family activated (in `capability_activation`, not a pane's visibility).
      A tab is absent, not hidden, when unavailable, and the remembered tab is found by key, so an absent tab never
      shifts another.
- [ ] **What the tabs hold** (one open editing path; buckets closed by default, one open per level): `Playback` (device,
      mode, buffers, fades, crossfade, resume); `Sound` (ReplayGain, EQ, Night Mode and Voice Boost [once they have
      earned it](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#night-mode-shown), dither, resampler, the audio-path
      readout; Night Mode and Voice Boost say here whether they are [offered as a
      lamp](04_Full_Player_Mock_2026-11-11.md#2-the-operators-annotations-as-requirements) by the controls); `Library`
      (roots, scan policy, identity and rescan rules, missing files, duplicates); `Advanced` (database location, backup,
      restore, export, diagnostics). Artwork (precedence of §15, cache size, the opt-in fetch and [Save
      Artwork](Library.md#save-artwork)) and integrations (Media provider for SMP, outbound SMTC, media keys, toasts in
      the SMP profile) have their controls in `Library`, `Online` and `Player`; which goes where is settled when the
      first is built.
- [ ] **UX rules (existing patterns, `Docs/Architecture/Settings_Theme_Architecture.md`):** one-sentence intros and
  tooltips for the rest; Title Case controls, ALL CAPS short tags; the theme's material and connector rails; no hidden
  value-owner widgets (values in the section-lazy cache, AC-01); opening a tab may start the music's process, which
  alone knows the values (4 above), and nothing in it: no COM, SQLite, scan or device (lazy body admission, §9); every
  control a canonical default and a Reset per bucket.
- [ ] **SMP-only build: what is hidden and how.** Declarative, by `available(product)` on each descriptor and family
  availability in the catalog, never `QWidget.hide()` or a build-time file prune:
  - tabs present: the player's tabs, then `Visualizers` (unchanged bodies and Studios), `3D Quality` (`scene3d`),
    `Themes`, `Accessibility`, `About` (operator-approved);
  - tabs absent: `Sources`, `Display` (the SMP host places its own window under `Playback` or `Advanced`),
    `Transitions`, `Widgets`, `Layout` and `Quick Start`. What of them matters to the player is two pills of the
    `Player` tab: `Mini Player`, in this profile only (the Widgets tab's Media body, the same builder), and `Layout`, in
    both products (SMP's Arrange; the Dashboard's Layout tab has a second door to it, [Hosts
    §16A](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal)). Unavailable families keep
    their values, inert;
  - first run is Guided Setup's SMP flow ([Guided Setup](../../Reference/Guided_Setup.md)), opened once, at the first
    start without a library root, with its manual rerun in the `Library` tab in place of Quick Start;
  - Accessibility's PAUSE text says in this profile that pausing parks the Visualizer (decision 14 of the [pause
    owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec));
  - the Settings dialog is the live-policy dialog of §9 over the running host, and non-modal, in the Dashboard's Full
    view too: the player stays usable;
  - **Regression bar:** AC-01's registry test with `profile=smp`: the hidden tabs are absent from the button row and the
    stack, the remembered tab survives, and opening Settings imports no saver module (import scan).
- [ ] **In the Dashboard** the player's side follows the family live: its name appears when the music workspace family
      is turned on, without reopening Settings (§14.0, 2). The Widgets tab's Library & Playlists row says that enabling
      it adds the player's settings. Music playing when the family turns off follows [Workspace
      §3](Workspace.md#3-one-library--playlists-widget-entry-two-movable-panes). The Screensaver has none of this
      ([2B](Reentry.md#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)).
- [ ] **Gate:** in step 7 `Setup`, `Library` (artwork included), `Playback`, `Sound` and the integrations that are
      built; `Mini Player` and `Layout` with the player's own window, step 9. The lead proves each extension with the
      registry test and a 3x contact sheet of the tab rendered offscreen; the operator sees it at the step's review in
      [plan 02](02_ShittyMusicPlayer_Implementation_Plan.md).
- [ ] **Import scan, step 9.** Check the actual import closure from the standalone entry point through
  `ui/settings_tabs.py` before and after opening Settings. The builders import their own tabs (24 Dec); check
  that no excluded tab or saver family was constructed or imported, a remembered unavailable key included.

The [SMP Arrange
section](Hosts.md#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal) stays reachable in the
standalone Settings. Check descriptor names against
`ui/settings_tabs.py` at re-entry; no tab change drops Arrange access or imports an inactive family.
