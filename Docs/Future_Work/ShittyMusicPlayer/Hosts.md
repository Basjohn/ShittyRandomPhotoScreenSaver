# The music's process, the product's entry, desktop hosts and SMP Edit

## Summary

The music's process and the product's entry (step 5), the native desktop window and SMP Edit (steps 8 and 9), the switch
between Dashboard and player (step 10). It plans the explicit SMP profile, the optional Pop Out, toasts, one Visualizer
surface across hosts, an environment source for backgrounds, power and single-instance rules, and the full visual
rearrangement. All of it is checklist for future work behind the --smp gate.

## Index

- [Scope and status](#scope-and-status)
  - [Implement in dependency order](#implement-in-dependency-order)
- [8. Standalone SMP product: native host, not a renamed
  screensaver](#8-standalone-smp-product-native-host-not-a-renamed-screensaver)
  - [8.0 What sleeps, what goes, and what a profile decides (lead, 23 Dec
    2026)](#80-what-sleeps-what-goes-and-what-a-profile-decides-lead-23-dec-2026)
  - [One program on the screen, one for the music (lead, 23 Dec
    2026)](#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026)
  - [8.1 Profile + settings/storage + packaging](#81-profile--settingsstorage--packaging)
  - [8.2 Real desktop UI and pane geometry](#82-real-desktop-ui-and-pane-geometry)
  - [8.3 Visualizer Pop Out: SMP-only product feature](#83-visualizer-pop-out-smp-only-product-feature)
  - [8.4 SMP-only toasts](#84-smp-only-toasts)
  - [8.5 One Visualizer surface, many hosts (operator-approved, 13
    Dec)](#85-one-visualizer-surface-many-hosts-operator-approved-13-dec)
  - [8.6 Environment source for backgrounds and reflections (operator-approved, 13
    Dec)](#86-environment-source-for-backgrounds-and-reflections-operator-approved-13-dec)
  - [8.7 Power, single instance and files (SMP profile; operator-approved, 13
    Dec)](#87-power-single-instance-and-files-smp-profile-operator-approved-13-dec)
- [16. Full visual rearrangement: every widget and panel, on par with our app and
  beyond…](#16-full-visual-rearrangement-every-widget-and-panel-on-par-with-our-app-and-beyond-musicbee-operator)
  - [Qt Quick and the native core only, and a drag that feels
    live](#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live)
  - [16A. SMP fullscreen arrangement (operator, 7 Nov 2026; lead's design
    proposal)](#16a-smp-fullscreen-arrangement-operator-7-nov-2026-leads-design-proposal)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

**Steps 5 to 9 | Explicit SMP settings profile, then the native desktop host**

- [ ] In step 9 construct the native desktop `QQuickWindow`, independent Library+Playlist panes, movable Visualizer and
      artwork, and compact/full/immersive presentations.
- [ ] Pop Out comes later, as a step of its own. Add safe active-display toasts only after host lifetime proven.
- [ ] **Gate, step 9:** snaps, taskbar, focus, Alt+Tab, mixed DPI/hotplug, same audio, queue and Visualizer mode across
      desktop modes; no SRPSS wallpaper engine constructed and no extra rendered visualizer.

### Implement in dependency order

- [ ] Capture the three profile import graphs before
      building a window; that profile, defaults and storage are apart is proved in step 5. Keep the start of the music's
      process independent of screensaver startup. Pass [Settings availability](Settings.md) through actual builders.
- [ ] Exercise Compact with `MediaPresentation.qml` and then Full with the same models,
  [appearance](05_Theme_Skin_Studio.md) and one [native Visualizer](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md).
  Prove the same section tree at windowed and fullscreen sizes. Inspect the annotated [mock and operator
  clarifications](04_Full_Player_Mock_2026-11-11.md) before choosing layout details.
- [ ] Test tree edits and cancellation without a live device, then compare real Edit and Arrange output,
  geometry, keyboard focus and playback continuity. Use asynchronous display removal and delayed callbacks
  as failure cases. Keep ordinary CUSTOM, fullscreen Visualizer and SMP records independent.
## 8. Standalone SMP product: native host, not a renamed screensaver

- [ ] **Standalone SMP also works as a thin controller.** Ship the [player drawer](Media.md#player-drawer)
  and external session adapters in the pure player. No dependency on Dashboard, its compositor, a Media
  widget installation or an indexed library. Opening Small or Full on Spotify must work with zero local tracks.
  Relaying alone opens no local decoder or output device and starts no scan. A paused local queue can survive.
  The Dashboard's Full view behaves the same. Resizing, entering it or leaving it keeps the chosen player.

### 8.0 What sleeps, what goes, and what a profile decides (lead, 23 Dec 2026)

The operator asked whether entering the full player should tear down the compositor and the widgets or put them to
sleep, whether profiles are enough to keep the products apart, and whether the Visualizer can move into the full
player's panel alive. The answers, and the rule for every later step:

<a id="like-an-smp-build"></a>

**Full view in the Dashboard is an SMP build until it is shrunk or closed** (operator, 2 January 2027: "For all intents
and purposes when the Dashboard activates Full SMP View/Mode it behaves exactly like an SMP Build until shrunk/closed.
No widget work happens in the background, no images are gathered, no transitions, no compositor *work* outside of the
SMP Full Mode requirements"). "Full view" and "SMP Mode" are one thing. It is no view inside a display, and nothing of
the Dashboard sleeps behind it: what the player does not need is gone, and comes back with the displays.

| Way | Display windows | Widgets, pictures, transitions | Visualizer |
| --- | --- | --- | --- |
| Dashboard to Full view, and back | retired; the player has [a window of its own](#a-normal-window) ([the same program](#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026)) | retired with them: no provider asks anything, no picture is fetched, read ahead or decoded. Built again behind the fade | [starts anew with its fade](#visualizer-starts-anew), same mode and preset |

- [ ] **Nothing sleeps behind it.** Sleeping displays would hold their pictures, 3D scenes and card memory, and would
  have to be kept right through every changed setting, unplugged monitor and locked session without anyone seeing them.
  The way back needs no such reserve: a layout load already builds a display's content anew behind a fade.
- [ ] **Shrunk or closed, the Dashboard is back,** with its displays and the small player on them, and the song goes on.
  The arrow in the title bar and the window's own close do the same there. In the SMP build the arrow leads to Small,
  and closing ends the player.
- [ ] **What the displays leave is collected on this way too.** The policy of Python's memory
      ([contract](../../Guardrails/Performance_Optimization_Contract.md)) collects a retired display generation before
      the next one is made and freezes at a display's reveal. Here neither comes, so the switch has to ask for the
      collection itself, once, unseen
      ([R-175](../../Historical_Bugs/R-175_Settings_Round_Trip_Retired_Generation_Cycles_Never_Collected.md)). The
      window of silence for warnings about stalls, which only a display's reveal closes, ends with the player's first
      picture.
- [ ] *Proof:* the same ten minutes are counted in the SMP build and in the Dashboard's Full view: requests to the
  network, files read, pictures decoded, timers, wake-ups, threads, graphics devices, passes drawn. They are equal but
  for what the kernel keeps, and each difference has a name. The control: one widget's provider left running is found.
- **The Visualizer's seam is its owner, not its drawing** (built). The drawing needs no compositor (the Studio shows it
  in a window without one). Its owner asks the place it is shown in for one written interface, `VisualizerHost`; a
  display's runtime is the only one there is, and the player's window becomes the second. [Who owns what, the order of
  beginning, frame, move and end, and what is left for the
  panel](../../Audits/Code_Audit_Python_2026-12-24.md#the-visualizer-host-as-written-before-building-24-dec).

**Three words, three things.** A *profile* says whose settings, defaults and files; it is fixed at start and never
changes with a mode. A *capability* says what is built in and may run: displays, player, desktop window, pictures. A
*mode* says which of them shows now. Profiles keep the products' settings apart well, but alone they are not enough:

- **Code asks for the thing it means, not for the product** (built). `core/product.py` describes each product once
  ([Contracts](../../Contracts.md), "Products"), and a test refuses a product's name in a comparison anywhere else. The
  player is one entry there, `SMP`, started by `main_player.py`, with its own entry in the generated profile defaults
  (built, 2 January 2027). The window that main file opens comes with step 9; until then it starts and ends again. Its
  Settings tabs answer `available(product)` by something the player can do, so the entry gets a field
  for that.
- **What outlives the displays has an owner that is not the screensaver engine** (built): the application kernel,
      `engine/application_kernel.py`. It starts, runs and ends without an engine and without a display
      ([Application_Kernel.md](../../Architecture/Application_Kernel.md)); the displays and the player's window give it
      what they show.
- [ ] <a id="visualizer-starts-anew"></a>**The Visualizer starts anew on both ways** (operator, 2 January 2027: "The
      visualizer can absolutely restart just like it does from our existing pauses, a graceful fade"). It fades out with
      the displays and ends with them as it does today; in the player's window one begins with the same mode, preset and
      settings, as after displays that were off: a fresh session that fades in once it has its first complete picture
      ([Spec](../../../Spec.md), "Displays off"). So nothing has to carry a running Visualizer from one window to the
      other, and its owner keeps the one life it has.
- [ ] **Who knows that music plays** is the app's already (built, 2 January 2027): `_SharedMediaRuntimeOwner` in
      `widgets/media_runtime.py` belongs to no generation of displays ([Contracts](../../Contracts.md), "Presentation
      destruction"). The new Visualizer takes its lease from its host (`VisualizerHostServices.playback_lease`) and
      knows at once. With nobody listening the owner ends, and making it anew costs 9 ms. Still open:
      1. *A choice made without a card.* Every end of Settings renews the Visualizer and its lease, so an owner that no
         card holds is made anew with the stored player. Once Settings can close without that (the player's own window),
         the owner must be told.
      2. *Our own player as a second source.* It answers the same calls (`attach_consumer`, `start`,
         `retire`), and says besides whose sound is heard (`hear`). A lease says what it needs: the
         player's window and the Library card set `shows_artwork` as a Media card does, the Visualizer does not, and
         without a lease that shows the cover none is read. Which of the two the Visualizer follows is [Media's
         question](Media.md#42-source-and-media-provider-arbitration).

### One program on the screen, one for the music (lead, 23 Dec 2026)

The operator asked whether SMP should be a part of the Dashboard or a process of its own, and what the code says. If it
is a process, it "would need to feel integrated in Dashboard (no unique taskbar entry spawnings, process under this
process name in task manager etc) and fluid to use".

| Program | What it is | When it runs |
| --- | --- | --- |
| **The app** | everything with a window: displays, widgets, Visualizers, the small player and Full view. Started as Dashboard or as SMP; it is the same code, and the profile says what it opens with | as today |
| **The music** (media host) | queue, library, the player's settings, sound device. No window, no graphics | from the first thing asked of it (a song, the library, a page of the player's settings) until the last window of the Dashboard or the player closes |

**Full view (SMP Mode) is a switch inside the running app:** the displays retire, the player's window is built, and the
reverse on the way back. This is the audit's advice. For one evening the lead had replaced it by a second program that
takes the Dashboard's place; withdrawn the same day, because its reasons do not hold:

- **"Profiles would mix."** A profile is a settings folder, a set of defaults and what Settings shows
  (`json_store.determine_storage_path`, `default_contract`, `ui/settings_tabs.py`). The player's own settings have one
  owner, the music's process, so no program needs to hold two profiles. See the settings box below.
- **"The player must start by itself anyway."** So it must, and that needs the owner of what outlives the displays (the
  application kernel, built). With that owner the switch is little more: the same builder of the same window, called
  later.
- **What the recorded runs say:** 180 starts from source took 5 s to the first picture (median; half of them 4 to 6).
  Taking all displays down and building them again inside the running app took 1 to 2 s in ten of eleven runs, first
  picture included (the eleventh waited for a cold compile, cured by ABI 88). The app does this today after a layout
  edit or a monitor change, keeps the Visualizer's worker meanwhile (`hold_engine_worker_for_reload`), and runs on when
  no display is there at all.
- **Two programs with pictures** would also be two graphics devices, two tray icons and two owners of one Visualizer to
  keep in step, for no gain that is seen.

**Why the music alone is a process:** a crash or a stall of the window never stops a song, no sound shares its Python
with the pictures, and it is cheap: with Qt's core and our audio core loaded it holds 16 MB of its own and is up after
0.3 s (measured on 23 December, before it plays anything).

How the switch goes:

- [ ] The song starts at once, in the music's process. Nothing of the switch can be heard.
- [ ] The player's window is built unseen while the displays still stand. With its first complete picture they fade out
      and retire. Qt draws only a window that shows, and our way to show one unseen is Windows'
      (`core/windows/dwm_cloak.py`): what stands in for it on Linux is named before this is built (plan audit, 27 Dec).
      If it cannot be built, they stay, and the app says why: the Dashboard hosts this window with `host_quick_window`,
      which only raises, never with the displays' own `host_or_quit_quick_window`, which ends the whole app. *Proof:* a
      host that refuses, and the displays still stand (the control: the quitting one). The way back is the same.
- [ ] The Visualizer [starts anew with its fade](#visualizer-starts-anew). There is never more than one: the old one has
      ended before the new one begins, and the player's window shows its first complete picture without waiting for it.
      When the displays are gone, `keep_window_devices` lets their resting devices go ([native audit,
      4](../../Audits/Code_Audit_Native_Core_2026-12-24.md#4-what-smp-needs-of-the-core)).
- [ ] **The player's settings are one set, and the player opens it wherever it runs.** They lie in the SMP profile's
      folder, and the music's process alone reads and writes them; every window asks it ([one Settings window, one owner
      of the values](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)).
      Everything else on the screen stays the Dashboard's.
- [ ] Measured when it is built: after the switch the app holds and does [no more than the same player started by
      itself](#like-an-smp-build), but for what the kernel keeps. What the displays leave behind is a defect to find.

**One app for the user, whatever runs behind it:**

- [ ] **Task Manager.** The music's process is the app's own program file, started by the app, so it carries the app's
  name and icon, and Windows lists it under the app, because it has no visible window of its own (Task Manager groups
  helpers by the program that started them since 2017). Looked at on the first built product. It outlives its starter
  ([how it starts](Music_Process.md#2-starting-and-never-two)).
- [ ] **Taskbar.** The music has no window that shows, so it has no button. The displays have none today and keep none.
  The player's window, in the Dashboard's full view as in the SMP build, is [a normal one](#a-normal-window) and has its
  button.
- [ ] **Volume mixer and media keys.** Windows gives a sound the icon of the window it belongs to, and this process has
  none. It sets name, icon and grouping itself (`IAudioSessionControl`), and one application ID is shared by all our
  processes, so mixer and media overlay say SRPSS and nothing else. The process gives the core its name, its picture and
  one group for all our music when it makes the engine (`smp/host/sound.py`, 2 January). Left: a look at Windows' mixer
  in the first run that is heard, the application ID, and whether mail sounds belong in the same entry ([audio audit,
  D5](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#d5-the-volume-mixer-shows-no-name)).
- [ ] **Tray:** one icon, the app's.
- [ ] **Its end.** The music ends with the last window of the Dashboard or the player; a Screensaver that is connected
  does not hold it. A program that closes [says so and waits for the answer](Music_Process.md#3-the-pipe). A connection
  that ends without that word is a crash, and only then does the music play on alone: the next start finds it and takes
  it over. If none comes, it ends with the song that is heard, after ten minutes at the latest, and at once if it was
  paused; queue and place are saved (lead, 2 January 2027).

**What the music's process adds around the core** ([its design](Music_Process.md); step 5; the last three from the audio
audit, 24 Dec):

- [ ] <a id="files-before-a-library"></a>**It plays files and folders before there is a library.** The pipe takes "open
      these", "add these to the queue" with paths of files and folders; the host goes through a folder in the order of
      its names, takes what the core can play and says what it left out. The development entry (a run from source with
      `--smp`) opens them: on its command line and, while it runs, through its small control program. So the queue, the
      saved state and today's Media card are used with real songs from step 5 on. The same commands serve the [Explorer
      verbs and drag and drop](#87-power-single-instance-and-files) later. Such a song has no row in the library until
      step 6; the saved queue names it by its path until then.

- [ ] **Where the sound lies is said over the pipe** (lead, 2 January 2027): the ring's name and its format number
      belong to the [basic set](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026), so the Screensaver's
      Visualizer hears it too. The record of its own that the [audio
      audit](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#d2-nobody-can-be-told-where-the-sound-lies) wanted is not
      made: it came from before the Screensaver had a connection, and a connection also tells at once that the music's
      process is gone. The [lock](Reentry.md#2a-one-player-per-user-session) is a file of its own.
- [ ] **The saved queue and place** are `PlaybackService`'s own record in the library's folder, from this step on and
      also later: never a setting and never in `library.db`, so that a library which cannot be opened costs no song that
      plays. The place is written at most once a minute, the queue only when it has changed.
- [ ] **It alone numbers the core's commands.** The core refuses a number that is not higher than the last one, so two
      windows would refuse each other. The process keeps each sender's own number beside it for the answer, and gives
      each window what is new since that window last heard from it ([what the pipe
      carries](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)). 
- [ ] **Sleep pauses, and the place is kept** (lead, 24 Dec). The process gets the system's message, [for which it needs
      a window nobody sees](Music_Process.md#4-inside-the-process), and sends an ordinary pause; waking starts nothing.
      Today a song goes on by itself after the night
      ([D6](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#d6-after-sleep-the-music-goes-on-by-itself)).

### 8.1 Profile + settings/storage + packaging

- [~] **The entry** (built, 2 January 2027, ahead of step 5; `tests/test_player_entry.py`). `SMP` in `core/product.py`,
      settings folder `SRPSS_SMP`, the shared data root, and its own entry in the generated defaults. That entry is
      empty: the player follows the Screensaver's defaults until it changes one, as the Dashboard does, and it can
      change or add a default but not leave one out. `main_player.py` starts from source with `--smp` only; a closed
      gate reads and writes no file. Its logs have a folder of their own, `logs/player`.
  - The two products carry the entry's few lines and the empty defaults entry, as they carry the gate. Their defaults,
    paths and recognition are the same to the byte.
  - No program name and no mark in the entry before the player has a build: a Screensaver somebody renamed would pass
    for it. They come with step 11.
- [~] **The start and the end that all three programs share** (built, 2 January 2027: `engine/app_start.py`, called by
      `main.py` and `main_player.py`; [what it
      does](../../Architecture/Application_Kernel.md#the-start-and-the-end-of-a-program), `tests/test_app_start.py`).
      The player takes the two names of the application from it, which decide where compiled pipelines are kept. Three
      things its window still brings in `main_player.py`: `start_app_backend()` right before it and never without one,
      `setQuitOnLastWindowClosed(False)`, and `ApplicationKernel.run`. The question for `--music` goes straight behind
      the gate, above everything of this.
- **Each product remembers its own Vulkan starts** (built, 2 January 2027: `state/graphics_backend/<product>/`), so a
  player that dies at its start never puts the Screensaver on OpenGL. A player started minimised draws nothing, so its
  record stays open until it is shown or quits.
- [ ] Before the player changes a default: about 145 reads of a default name no product and get the Screensaver's
      value. The ones the player's own differences touch name it then.
- [ ] Settings profile, runtime host and frozen build flavour are three independent axes. The entrypoint calls shared
      core initialisation and leases the client, but **never** starts the screensaver engine just to paint a music
      library. No `--dev` env special case, no separate defaults file hardcoded by UI, no duplicate SettingsManager. The
      entrypoint makes an `ApplicationKernel` ([Application_Kernel.md](../../Architecture/Application_Kernel.md)), never
      the engine, whose module imports the display manager, picture queue and sources ([audit
      F3](../../Audits/SMP_Plan_Audit_2026-12-22.md)).
- [ ] **One library for all products** (operator, 2 January 2027: the Dashboard and SMP never each make a library, a
      database or beat maps of their own). Library, playlists, artwork, measurements and beat maps stand once, in [one
      folder](Workspace.md#where-the-library-stands) of the shared data root. Only the music's process writes
      them, one for each user ([2A](Reentry.md#2a-one-player-per-user-session)), and every product asks it. A profile
      separates settings and never these. One function names that folder for every product and every version, and a
      move of it is a migration under the lock of 2A: no version may look in one place and another elsewhere.
  - Resetting, importing or uninstalling one product leaves the library alone. Only the player's own "remove library"
    deletes it, after asking.
  - Sign-ins are no part of it. They stay where the Screensaver and the Dashboard share them today, each in an encrypted
    file of the [shared data root](../../Contracts.md), so SMP has them without asking again. The library is copied for
    safety and may be moved, so no key or password is ever written into it.
  - Two products of different age share it under the [rules for versions](Library_Store.md#7-versions-copies-failures):
    an older one goes on with a newer library as far as the file allows it. Where it does not, it neither changes it nor
    starts an empty one, and says so.
  - Test, with the first store: a song added and measured while the Dashboard runs is there in SMP, with no second file
    and no second measuring, and the other way round; and a reset of either leaves every byte of it.
- [ ] The shared data root also contains the theme and preset stores that Dashboard and SMP have in
      common and write as whole files, atomically, as today. The SMP settings folder holds what belongs to the program
      with the window and is written by it: window position, display target, theme, Visualizers, accessibility. Output
      device, sound, library policy, source preference and the layout tree with its slots are in [a file of its own in
      that folder](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026), which
      the music's process alone writes, so the Dashboard's player has the same ones. Keep Standard and Dashboard
      existing paths and defaults untouched.
- [ ] Profile-aware defaults/repair/reset/export/import are explicit; test unseen/inactive settings retain values
      through other profiles. Isolated `StorageRoot` tests cannot open real user DB or credentials.
- [ ] SMP runtime imports no image-saver source workers, wallpaper transitions, screen capture, monitor stagger,
      screensaver screens or subreddit/mail/Steam families merely for shared registry/Settings UI. Package reachability
      audits confirm excluded code only where truly absent; keep the required Qt Quick/rendering substrate and
      explicitly package the pinned native audio engine, its decoders compiled in, without importing Qt Multimedia for
      playback. (No payload has Qt Multimedia or FFmpeg any more: [step
      2b](08_FFmpeg_Leaves.md).)
      The kernel alone already reads definitions in `sources.rss.pools` and `rendering.transition_registry`; no worker
      and no transition runs.
- [ ] Build Foundry/Runner/installer definitions are updated **only after** runtime tests pass. Use the authorised
      release route in [Verification](Verification.md).

### 8.2 Real desktop UI and pane geometry

- [ ] <a id="a-normal-window"></a>**A visible window like any normal application's** (operator, 2 January 2027: "SMP
      Builds and SMP Mode switch must have a visible window like a normal application", and then "SMP mode switch to
      full view", "And SMP build at all times"). The SMP build has it always, in Small and in Full. In the Dashboard the
      switch to full view opens it; Small there is the Media card on a display:
  - one button in the taskbar with the app's name and icon, a place in Alt+Tab, and the focus when it opens;
  - the first time it opens maximised, with its title bar and the taskbar, on the monitor of the card that was clicked;
    later as and where it was left, and if that monitor is gone, where the mouse is (lead, after the word above; on 11
    November Full was to begin in full screen);
  - it is moved, sized, minimised and closed as usual, and it snaps as Windows snaps; Full is maximised too. Full screen
    is a state of the same window, with its button in the taskbar. It never covers its monitor exactly, which Windows
    answers with black flashes ([R-63](../../Historical_Bugs/R-63_Display1_Black_Flash_Fullscreen_Flip_Promotion.md)):
    it takes the displays' own rectangle (`device_geometry.compat_native_rect`) and keeps its frame style for the way
    back. Maximised over a taskbar that hides itself is the same case and is tried with it;
  - it stands among the other windows, never above them unless the listener asks for that, and is never a tool window as
    the Dashboard's displays are (`has_tool_windows`). The tray icon is an addition, never the only way to reach it;
  - no state without it: the SMP build opens with it, the switch to full view ends with it on the screen. What closing
    it does stands in [8.0](#like-an-smp-build). Only the music's process, which is no app to the user, has none.
  - it draws its own title bar and begins a move only once the hand moves (`startSystemMove`, as the Studio does): at a
    press on Windows' own bar the system first waits to see whether it becomes a drag, and hands out nothing meanwhile:
    half a second without a frame ([measured](../../Research/Player_Window_Probe_2027-01-02.md#3-windows-own-loop)).
    `startSystemMove` showed the same half second under posted messages; whether a real hand ends it is looked at first;
  - it lays itself out on its own client size, also where it hangs over the edge of the desktop (the displays cut theirs
    to what lies on it), and takes the scale of the window, not of the monitor. Python never asks it for `screen()`
    ([R-278](../../Historical_Bugs/R-278_A_Screen_Call_Gave_The_Shared_QScreen_Wrapper_To_A_Short_Lived_Owner.md)) and
    never calls its `hide()` or `close()`.
  - **A window class of its own, no role of the displays' class** (audit, 2 January). `QuickDisplayWindow` is a
    borderless window bound to one monitor for life: taken to another, it hides itself and gives up its input for good;
    it puts itself back in its place, raises itself when it is shown, and takes the monitor's size for its own. What
    both need, hosting on the native core and a close that does not wait for the render thread, is in functions both can
    call. The class is the real one from the first day, or step 9 builds it twice.
  - **A frameless Qt window over Windows' real styles** (lead, 2 January, after [the
    measurement](../../Research/Player_Window_Probe_2027-01-02.md#what-to-build)): caption, menu, thick frame and both
    buttons are set before its first show, so Windows snaps, maximises and lists it like any other. What its client area
    is and what lies under the pointer (an edge, our maximise button, which brings Windows' snap choices) the native
    core answers, in C++: in Python every message of the window would go through the interpreter. Qt's own flag for that
    (`ExpandedClientAreaHint`) is out: at 100 % the Visualizer is never drawn with it. The Studio's pretended maximise
    is not copied: for Windows that window is not maximised. It asks Windows whether it is minimised, because Qt calls
    it exposed all the same and the Visualizer went on into 237 x 39 pixels.
  - An ordinary `QQuickWindow` of its own, never the screensaver's compositor. *Proof:* `test_smp_desktop_hosts.py` asks
    Windows for its styles and its owner in each of the three cases (the build's Small and Full, the Dashboard's full
    view) (a tool window as the control), and the lead looks at taskbar and Alt+Tab on the built product.
- [ ] <a id="visualizer-goes-on"></a>**Moved or resized, the Visualizer goes on** (operator, 2 January 2027: "Where
      visualizer needs to not restart is when we adjust its sizing/window frame or position and even that is subject to
      our poison tests"). This holds in the Dashboard's Full view and in the SMP build. Today a card changes its size
      inside a display window that never does, and goes on. A *window* that is sized is a new case: the
      card trailed its edge by [one or two frames at every
      step](../../Research/Player_Window_Probe_2027-01-02.md#2-a-step-of-the-windows-edge). Mended on 2 January `[~]`,
      in the route and so for displays, Studios and this window alike: the first frame of a new size has its card
      (`Spec.md`, Visualizer native route). What the window itself has to do for it is "The size told in time" below.
      That is: the window dragged, sized, snapped, maximised, put into full screen and back, taken to another monitor;
      Small to Full and back in the SMP build, which is one window, where Small shows its strip; its section sized,
      swapped, moved by a [layout slot](#full-slots).
  - *The poison tests decide.* After each of these it runs as well as one started anew: even frames from the first two
    seconds on (`post_lifecycle_2s` of `tools/frame_trace_report.py`), no sound or picture from before the change
    ([R-290](../../Historical_Bugs/R-290_A_Pause_Kept_The_Visualizer_And_Its_Resume_Drew_Pre_Pause_Audio.md)), no size
    or place of a moment in between that is kept
    ([U-09](../../Historical_Bugs/U-09_Visualizer_Custom_Runtime_Shape_Poison.md)), and no more memory after the
    fiftieth time than after the first.
  - *A change that fails them* is mended at its cause. Where that cannot be, that one change starts the Visualizer anew
    with its fade once the hand has let go, and it is named here. On Windows another monitor is none of these: every
    window draws on the one card the core chose, wherever it stands. On Linux the choice follows the window and is
    looked at.
  - *The size told in time* (tried on 2 January with the stand-in of the native frame hook, which hands Qt's scene its
    size at `WM_SIZE`). With hand and music on clocks of their own, 8 to 26 of 61 first frames are wrong in a bare
    window without a hook, with it none, in twelve runs with Spectrum and six with Extruded Bubble. The route then hears
    of the size by Qt's own signals, and `frame_edge.py` has to tell the scene nothing: also none with that taken out.
    So this window needs its hook and nothing beside it. Another program that sizes the window from outside still gets
    up to 11 wrong first frames of 60, each for one frame.
  - *The Studios' window* gets the same today by asking for the edge itself at `WM_SIZE` (`_StudioQuickWindow`), in
    Python. To have the native hook instead, it has to take the whole frame that goes with it: real window styles, its
    edges and its maximise button answered by the core, Windows' own maximise in the place of the pretended one. Then
    its `nativeEvent` goes, and the telling in `frame_edge.py` once the displays were measured without it.
- [ ] <a id="nobody-sees-it"></a>**Where nobody sees the Visualizer, it rests** (operator, 2 January 2027: "When
      Minimized or not visible on any display (under windows) the visualizer should ideally use our dimming and paused
      feature we built just for the visualizer"). That feature stands (decision 22 of the [pause
      owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec)) and gets one more reason, `covered`, which
      `visualizer_park.py` has named since December and nothing sets yet. The last picture stays, dimmed; its session
      ends, so it hears, reckons and draws nothing. Seen again, it begins anew with its fade: the first moving frame
      after about 1.3 s, as after silence. The song, the window and its other sections go on.
  - *When:* minimised; on another virtual desktop; its section outside every monitor, or wholly under other windows;
    behind another tab of its section; in Small without its strip. After two seconds on end, as with silence, so Alt+Tab
    past it does nothing. Coming back is acted on at once. A window one can see through covers nothing, and a strip that
    is still seen is seen.
  - *What the word lacks today* (audit, 2 January): `covered` has to be among the reasons that end the session, or the
    helper process and the listening go on; the dimming, which only silence has, becomes its own too; and so do the two
    seconds of waiting.
  - *A resting picture follows its place,* as it does today. One that is made over many frames (Concrete Rain's street)
    is finished at its new size, which today only the capture tool and the Studio do.
  - *Minimised, the window keeps its scene:* it is never hidden for it, so coming back costs nothing.
  - *How it knows.* Minimised, hidden and another virtual desktop the system says (the window's state, and DWM's cloak).
    That others lie over it, it does not say as far as we know: DWM goes on composing a covered window without a word,
    and "occluded" is an answer of DXGI to those who present through it, and we present through Vulkan. So the window
    looks for itself: a walk over the windows above it, once a second and at each change of the window in front, and
    only while the Visualizer is wanted and another window is in front. Measured on 2 January on the operator's desktop:
    0.3 ms for 156 windows, in Python. Being told of every move instead costs more than it saves: those reports come
    with every step of the pointer and blink of the caret, some 300 a minute on a desktop at rest. If DXGI or Vulkan
    turns out to tell, the look goes.
  - *Who mirrors the window,* in a live thumbnail or a recording of that window, would see a still picture. So it has a
    switch on the Player tab, on from the start (lead): Rest When Hidden.
  - *Linux:* minimised, the window's state says. Under Wayland the compositor tells a window that it is not shown
    (`suspended`), if the Qt we ship passes it on: to be looked at. Where nothing says it, the Visualizer goes on.
  - *Proof:* three seconds wholly covered: no step, no frame, no helper process, and the look's own cost counted;
    covered but for a strip, it goes on (the control); uncovered, it moves within a second and a half, and passes the
    poison tests.
- [ ] Visual reference: recovered MusicBee-like charcoal/slate design with restrained accent, but **live canonical
      Visualizer takes the artist pane in the Library example**, artwork and details remain in lower-right Track
      Information, central music library and right queue/playlist with transport, seek and volume. These positions are
      examples only.
- [ ] The two Dashboard music-workspace pane identities become independent sections of the split tree, still under **one
      logical Library & Playlists feature**. Desktop user manipulates normal resizable splitter and section controls,
      not global SRPSS CUSTOM Edit, while preserving shared pane models/theme colours and profile-local placement.
- [ ] All pane arrangements are bounded and DPI-aware; restore by semantic slots and normalized geometric intent rather
      than only last pixel rectangle. Handle 125/150/200% DPR, maximized/compact modes, missing monitor and small
      window; clip safely instead of placing a child offscreen.
- [ ] **Compact player** is a normal desktop window using the existing Media widget semantic model/style; **Full
      desktop** is Library/Playlist/Visualizer composition; **Immersive** is no third mode: it is Full in full screen,
      in the Minimal layout. Compact↔full↔immersive must not reset audio, queue or SMTC, and the Visualizer [goes
      on](#visualizer-goes-on).
- [ ] Theme and preset controls reuse canonical sources, and Settings is reorganized by the later presentation
      descriptor without hiding important visualizer detail. No second renderer or separate mode preset implementation.
- [ ] **SMP Edit mode (full-player mock R3; operator's clarification of 11 Nov 2026, evening; contract route in
  [04](04_Full_Player_Mock_2026-11-11.md#8-smp-edit-the-contract-route-the-leads-design-the-operator-left-the-route-to-the-lead),
  sections 7 and 8):** the mock's grid glyph enters SMP Edit, in which every section of Full mode except the title bar
  can be moved, resized (X, Y and XY) and swapped. SMP Edit is its own owner over its own record (the section tree of
  §16A), beside the existing Edit modes and never inside them: it is not the global SRPSS CUSTOM Edit (so the bullet
  above stands), and it is built from the same handles, guides, snapping, lock glyph and commit / cancel transaction (so
  the mock's "existing Edit handlers" stands too). Existing Edit modes must not break: the Dashboard build carries both,
  never at the same time on the screen, and neither record is touched by the other's session.
- [ ] **Small mode and Full mode (operator, 11 Nov 2026):** Small mode is the Media widget as it is now; on the SMP
  profile build it sits on the live desktop, with proper snapping, its outer geometry adjustable at all times and its
  children adjustable behind the lock glyph (the "Compact player" above). Its Up arrow switches to Full mode, the mock's
  layout (the "Full desktop" above). Full mode [opens maximised](#a-normal-window) the first time and is adjusted like
  any window, full screen included, and its sections scale their spacing and sizing with it: §16A's section tree is the
  layout at every window size, not only in full screen. On the Dashboard build Small mode is the Media widget where it
  is today, and Full mode is [the same window as in the SMP build](#like-an-smp-build): one implementation, one host.
- [ ] **Mini player (SMP profile; operator-approved, 13 Dec):** Small mode is one Media card component in two hosts, the
  card in the compositor builds and here [a normal window](#a-normal-window) that draws its own frame, with
  `images/SMP.ico` as its provider glyph when SMP is selected ([Library §15](Library.md#15-smp-icon-and-artwork-rules)).
  The window snaps to screen edges and the taskbar and has an always-on-top toggle, an optional idle fade, a tray icon
  and the DWM backdrop material. It may hold the Visualizer as a thin strip (§8.5). Small and Full each remember their
  own place and size; always on top and the idle fade are Small's and end with it. It never pauses: no pause reason
  dims, stops or blocks it (decision 14 of the [pause
  owner](../Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec)).
- [ ] **Arrange's SMP section (operator, 11 Nov 2026):** Arrange gains a section for SMP in which the Full mode
  section tree is rearranged with Arrange's precision; it is the main section of Arrange on the SMP profile build.
  It edits the same record through the same owner as SMP Edit, under the Edit / Arrange parity rule (document 04
  section 8.6); Arrange's existing sections are unchanged.
- [ ] **Three builds from profiles (operator, 11 Nov 2026):** the screensaver build, the Dashboard build and the SMP
  build come from profiles as the first two do today. The Dashboard build has full SMP functionality together with the
  compositor; the screensaver build is a remote control only (operator, 23 Dec;
  [2B](Reentry.md#2b-the-screensaver-a-remote-control-never-a-player-lead-23-dec-2026)); only the SMP profile
  build has no compositor (no transitions, no image presenter, no widgets that are not the Visualizer or media related),
  as §8.1 already requires of its runtime imports.
- [ ] **All panel edges (full-player mock R4):** each pane's edges are adjustable in X, Y and XY (a corner moves
  both), within the per-content minimums of §16A.
- [ ] **Backgrounds and colours (full-player mock R15, R16):** every pane and bar background inherits the surface
  material and the theme colours (the widget material system, `Docs/Architecture/Card_Surface_Materials.md`), and
  every colour is a semantic theme colour. The mock's Miami Afterdark navy and pink is one example under one theme,
  not a palette to hard-code; the restrained charcoal and slate in the visual-reference bullet above is likewise only
  the concept image's example.

The appearance portions of this host contract live in [§8.2A–B](05_Theme_Skin_Studio.md).

### 8.3 Visualizer Pop Out: SMP-only product feature

- [ ] **The movable pane shows Visualizer, Lyrics or Artist Collage (full-player mock R5, R6, long-range):** the section
  wherever placed presents one of the three. As Visualizer it is the real Visualizer card with its real glyph row (glyph
  parity, including the Pop Out glyph below), not a second renderer; Lyrics and Artist Collage are further presentations
  of the same pane. Follow the [later presentations](04_Full_Player_Mock_2026-11-11.md#lyrics-and-artist-imagery) and
  keep lyrics local first.
- [ ] The glyph is a **square outline containing outward diagonal arrow** (not the ↗ Expand glyph), with tooltip
      `POP OUT VISUALIZER`. It moves the *one* visualizer into a separate **always-on-top** desktop window. The
      Dashboard has it while Full view stands, never on its displays; shrinking or closing Full view closes it too.
- [ ] Exactly one Visualizer, at every moment. Popping out and docking [start it anew](#visualizer-starts-anew) like
      Full view, with the same mode, preset and camera (lead, after the operator's word on that): fade out, end, begin
      in the other window, fade in. If that window cannot be made, it begins again where it was. The song notices
      nothing.
- [ ] Pop-out always-on-top is user-toggleable and must behave sanely when an unrelated game enters fullscreen, when
      Alt+Tab/taskbar focus changes and when target monitor is unplugged. Closing brings the Visualizer back into its
      section, or the nearest place if the layout has changed.
- [ ] Pop-out and immersive expansion are distinct. User can pop out from full library or collapse/re-dock; transition
      to/from immersive has one selected host at each instant. No second media HUD/SMTC/OSD instance.

### 8.4 SMP-only toasts

Operator, 23 Dec 2026: Now Playing is **always** a toast. Outside SMP that is the toast on the full-display Visualizer,
as today. With SMP on it is the toast below, optional, on the active display.

- [ ] Track/playback notifications from player events, not media polling. Wherever the player's window stands, the
      Dashboard's Full view included; otherwise nothing new appears.
- [ ] For exact *active display* placement, use one bounded monitor-aware non-activating application overlay with native
      Windows work-area/foreground resolution. OS toasts are not guaranteed display-selectable. Fallback/quiet-mode if
      foreground monitor unavailable. No permanent overlays over games, no focus theft, no more than one bounded toast
      generation.
- [ ] Theme/media semantics, event-driven show/hide, deduped events, click-through when hidden; suppress duplicate
      Windows SMTC notifications or immersive HUD when applicable.

<a id="85-one-visualizer-surface-many-hosts"></a>

### 8.5 One Visualizer surface, many hosts (operator-approved, 13 Dec)

Without the compositor the Visualizer still draws through the production native route; nothing renders a compositor
to host it. The precedent exists: the Studio's `NativeStudioViewport` (`ui/studio/native_viewport.py`) draws the
production route in its own core-hosted Qt Quick window.

- [ ] **The surface** (`VisualizerSurface`, `rendering/quick/visualizer/surface.py`) carries the native route, its
      packet reader and the viewport, and owns attach, quiesce and detach. Two hosts place it: a display's scene, where
      the fullscreen Visualizer is the same item with another record, and the player's window, docked, immersive, popped
      out or as Small's strip. The Studio stays on the route alone: it has no owner, no session and no fade to share. 20
      of the 28 names a host answers are the same for every host and lived in the display's scene controller; they
      moved, in three steps, each a commit of its own and without a changed pixel:
  1. [~] built (2 January): the item, its shell, the source, the framed view, the quiet dim, the preparing line, the
     scene's opacity, the card's material, the move (`give`, `take`) and the hit test stand in the surface. It is given
     its parent item, its window, the QML engine and five listeners (the card made or gone, placed, presented, card
     material wanted, the Visualizer gone from here): [what each is
     for](../../Architecture/Compositor_Architecture.md#70-the-surface-and-its-host). A bare item in a bare window
     carries it (`tests/test_visualizer_surface.py`). *Control:* the scene's opacity not handed on.
  2. [~] built (2 January): the same cut in QML. The shell, the content, the dim and the preparing line stay; the glyph
     row with its tips and hints, the glow, the fullscreen overlays and the performance text are the display's own layer
     over it ([how](../../Architecture/Compositor_Architecture.md#70-the-surface-and-its-host),
     `tests/test_visualizer_card_controls.py`). A card in a bare window shows none of it and its file has no word of
     it. *Control:* that layer left out; that layer laid over the card in the bare window.
  3. [~] built (2 January): the display's runtime answers those names through its surface, and the scene's controller
     passes none of them on (a test refuses a new one). `hand_to` moves the Visualizer to any surface and takes it back
     where that one refuses; `discard` drops one that nobody owns. What the display kept of it for Edit goes by one
     listener (`left`) in both cases. *Control:* that listener not told.
- [ ] **What makes a Visualizer knows a display, and is parted** (audit, 2 January): `VisualizerHostBinding` becomes the
      half that makes the owner (mode, model, services) and the half that lays a card out on a display (Media's side,
      stacking, the stored rectangle). The player uses the first. `VisualizerPlace` gets a second kind of card, one that
      *fills* what its host gives it, by the record the fullscreen Visualizer has
      (`resolve_expanded_visualizer_presentation`). That record's `expanded_display` means "fills its place" at every
      size of Full (lead): three modes draw more bars or other sizes by it, and a picture that changed them in the
      middle of a resize would jump. Comes after the change of mode is out of the owner. *Proof:* the displays
      unchanged; a filled card in a bare item, thin, tall and wide (the control: a stored widget rectangle, which must
      not be taken).
- [ ] **A host without room rests the Visualizer first.** A folded section, a splitter at its end and a window without a
      size yet are no place of size 0: the presentation refuses that, inside the owner.
- [ ] Apart from all this and in any order: one record describes a mode (`NativeModeDescription`, made in the mode's own
      module) in place of the tables and forwarding functions in `native_route.py` ([finding
      10](../../Audits/Code_Audit_Native_Core_2026-12-24.md)). No host reads a mode today; it pays with the next mode.
- [ ] One live host at a time: the old one has ended before the next begins. The Studio keeps its separate instance.
  Hosts differ only in rectangle, environment source (§8.6) and input. No host adds drawing, a DSP or a clock.
- [ ] This item is P3's deliverable ([Reentry 0A.1](Reentry.md#prerequisites)), closed before step 8.

<a id="86-environment-source-for-backgrounds-and-reflections"></a>

### 8.6 Environment source for backgrounds and reflections (operator-approved, 13 Dec)

Modes that show or reflect a background read it from one environment source per host, through the existing
backdrop/reflection owner (`widgets/spotify_visualizer/backdrop.py`) and the card blur pyramid
([Card_Surface_Materials.md](../../Architecture/Card_Surface_Materials.md)). Pictures decode off the GUI thread; the
blur and the fade between two are the native core's, never a blurred copy Python makes. The SMP profile builds no
compositor or photo engine to supply it. The displays of the Screensaver and the Dashboard keep the photo as their
source. In the Dashboard's Full view there is none, and it reads the sources below.

- [ ] **Sources, chosen per host in the player's settings:**
  - **Desktop Wallpaper**, the default: each monitor's wallpaper and its fit, re-read on the system's change event
    (Windows `WM_SETTINGCHANGE` with `SPI_SETDESKWALLPAPER`), never polled. Linux reads the GNOME or KDE wallpaper
    on its change signal and otherwise falls back to Theme.
  - **Album Artwork**, blurred, changing through the existing crossfade.
  - **Theme**: the theme's background role.
  - **Live Desktop**, offered for windowed hosts only. Materials use the DWM system backdrop (the native core's
    translucent round) and reflections fall back to the wallpaper. A fullscreen host is never see-through.
- [ ] **Modes that read it:** Sphere and Extruded Spectrum (frameless, reflecting), and Spectrum, Oscilloscope, Bubble
  and Spline Curve whenever their card material is not plain. Neon Lake, Extruded Bubble, Waveform Ribbon and Concrete
  Rain paint their own sky, floor or street and read no source.

<a id="87-power-single-instance-and-files"></a>

### 8.7 Power, single instance and files (SMP profile; operator-approved, 13 Dec)

- [ ] **Power.** Playing keeps the system awake (`ES_SYSTEM_REQUIRED`), not the display; the music's process asks for
  it, since it plays for the Dashboard as well. The immersive fullscreen Visualizer while playing also keeps the display
  on (`ES_DISPLAY_REQUIRED`), which its window asks for. The mini player alone never blocks the screensaver. Requests
  are set and cleared on playback and host events, never re-armed by a timer. Linux: a logind sleep inhibitor while
  playing and an `org.freedesktop.ScreenSaver` inhibit for the immersive case.
- [ ] **Single instance.** A second launch forwards its files to the running instance and exits. A Dashboard started
      while one stands in Full view asks that one to come back to its displays, and ends: whoever clicks its icon then
      is looking for them.
- [ ] **Files.** Explorer verbs "Play with SMP" and "Add to SMP queue", registered by the installer; drag and drop onto
  the queue; M3U8, PLS and XSPF import and export; a one-time MusicBee import of play counts and ratings.
- [ ] **Resume.** The last queue and position are restored from the player state at start, never auto-playing.

## 16. Full visual rearrangement: every widget and panel, on par with our app and beyond MusicBee (operator)

The operator requested "full visual rearrange ability on par with our application/beyond music bee".
Use the later section-tree direction below for Full mode at every window size.

- [ ] **Inventory of movable things (each a named presentation identity with its own rect, visibility and slot
  membership):** Navigation, `music_library` pane, `music_playlists` pane (with its queue view), the now-playing / track
  information panel, the artwork panel, the Visualizer (one owner, docked or popped out), the transport bar
  (play/seek/volume), the search/filter bar, the status/audio-path readout, toasts (placement only, SMP profile). The
  browse-mode sidebar (All / Artists / Genres / Favourites / Groups) is a region of the library pane, not a separate
  identity.
- [ ] **What stands inside a panel can be shown, hidden and moved as well** (operator, 26 Dec):
  [A10](04_Full_Player_Mock_2026-11-11.md#4-full-view-design),
  with the buttons and lamps of the transport as its first case. Kept in the same layout record and slots.
- [ ] **Size children with the widgets' own child editor** (operator, 31 Dec). Follow
  [A12](04_Full_Player_Mock_2026-11-11.md#a12). To be tried on the Transport and Track Information
  before the other sections get it.
- [ ] **In Dashboard:** the two workspace panes are ordinary CUSTOM widgets (step 7): move, resize, per-display route,
  saved layout slots, Arrange, Edit-only keyboard controls, reset, exactly like every other family.

- [ ] **SMP Edit over the tree (full-player mock R3, R4, R11; settled 11 Nov 2026):** the operator left the contract
  route to the lead (`04_Full_Player_Mock_2026-11-11.md` section 8). Full mode's layout is §16A's section tree at every
  window size, edited by [8.2's SMP Edit](#82-real-desktop-ui-and-pane-geometry); §16A's four operations gain "move to
  an edge" (re-split at the top, bottom, left or right, which is how the controls go on top or at the side and the
  Visualizer becomes a thin wide strip along the bottom) and XY resize at a corner where two splits meet; each content
  declares its minimums, the orientations it supports and its fold priority in one registry, and presents itself from
  the rectangle it is given. The earlier, wider dock idea (tabbed stacks, floating panels) is not admitted; nothing
  floats in Full mode except the Visualizer's Pop Out (§8.3). The lead's remaining proposals for the mock are in
  document 04 section 4 and are not part of this plan until accepted.
- [ ] **Persistence boundary.** Share content identities. Dashboard's ordinary placements remain with
  CUSTOM. Full section layouts belong to the profile-scoped SMP tree, edited by SMP Edit and its Arrange
  section. Neither record writes the other.
- [ ] **Regression bar.** Exercise every admitted slot and monitor in `test_smp_desktop_hosts.py` (planned).
  Restore semantic intent without losing any identity or restarting playback. If floating is separately
  admitted, add detach and re-dock tests then. Preserve the two-pane Dashboard parity check.

### Qt Quick and the native core only, and a drag that feels live

Operator, 23 Dec 2026: "purely QT Quick/Native Core yes? We are not making the mistake of mixing in old QWidgets etc? We
learned that the hardway. The ability to drag and rearrange things smoothly and live is going to be exceptionally
important to its value." This section stands above everything else in this chapter.

**No QWidget in the player, anywhere.**

- Every window of it is a `QQuickWindow`, and everything in one is Qt Quick or drawn by the native core: panels, lists,
  menus, tooltips, questions, toasts, the equalizer, the device list, Pop Out. No `QQuickWidget`, no `QWidget` window
  container, no native child window. The Dashboard's display side has been free of QWidget since the one-surface port.
- A test refuses `QtWidgets` in every file of the player's face, with a control that adds one. It is written with the
  first of these files.
- **The one exception stands outside:** the Settings window of the whole app is a QWidget window today and stays a
  window of its own. The player never embeds it and never waits for it. What a listener changes while listening
  (equalizer, device, speakers, crossfade, upmixing) has a Qt Quick panel in the player itself; the player's side of
  Settings shows the same values through the same owner. Whether Settings itself moves to Qt Quick is a question of its
  own.
- `tools/smp_player.py` is a test tool and no beginning of the player. Nothing of its window is taken over.

**What the hand feels.** Edit works on the real player, with music playing and the Visualizer drawing.

- **The real panel moves, never an outline or a picture of it.** It lies under the pointer in the very next frame. The
  others make room while it is dragged, so what is seen before letting go is what one gets.
- <a id="live-geometry"></a>**Sections are live without Edit, all of it** (operator, 2 January 2027: "Clicking a tabs
  name for example over visualizer should change it to what you clicked. Dragging and swapping sections needs to be live
  as well"). Two cases: wherever Full mode is shown, and in both modes when SMP runs as an app
  of its own. Mini on the Dashboard is a widget like the others and keeps to Edit.
  - *Live at any time:* dragging, swapping and sizing sections; what a section shows, by a click on its tab or in its
    picker; splitting and removing one; in Mini the window's place and size.
  - *Behind the child lock, and only that:* the parts inside a section (place, size, shown or hidden). A click on its
    lock opens them, without Edit as well; Mini has one lock.
  - *SMP Edit is never needed for any of it.* It shows all handles at once and works on a draft with Save and Cancel.
    Leaving Full view with a changed draft keeps it as the layout, as one step of undo: nothing is asked and nothing is
    lost.
  - *A drag inside the content stays the content's* (lead): rows, songs dragged to the queue, the seek bar, turning the
    Visualizer's view. A section is taken wherever its content does not use the pointer, and always by a grip that
    comes with the pointer at its upper edge, beside the tabs.
- **Moving costs a transform.** A dragged panel is not laid out again, and its picture of the backdrop comes from one
  blurred picture of the whole window, of which every panel shows its part. No new blur per panel or per frame.
- **Resizing lays out once per frame at most,** from the newest pointer position; older ones are dropped, never queued.
  Lists build only the rows one sees and use them again. Covers stretch what they have, and the sharper picture is
  loaded after the hand rests. The Visualizer follows every frame, never black and never empty, and [goes
  on](#visualizer-goes-on).
- **Others glide to their new place** in about 150 ms and can be caught on the way. In a swap both are seen on their
  way, the one under the hand at once and the other sliding into the place that was left
  ([movement](05_Theme_Skin_Studio.md#motion)).
- **Nothing is written before the hand lets go:** then one record, one step of undo, outside Edit too. Esc during a drag
  brings back what was there.

**The bar, measured in motion:** with a library of 10,000 songs, a song playing and a Visualizer drawing, on two
displays of different scale, a drag of ten seconds loses no frame the player at rest would not lose, the window program
spends at most 4 ms on one step (99 of 100), and the sound counts no gap. That is for sections. At the *window's* own
edge Qt holds the program until the frame is drawn (as far as we know; measured first), so there the bar is: never
black, no strip beside the Visualizer, which is at most one frame behind, and no gap in the sound. Until step 5 can play
it, the song is recorded music through the capture. Concrete Rain misses the bar today (23 to 31 ms at each new size):
[what a new size costs](../../Tasks/Design/Concrete_Rain_Handover.md) comes first. Films of it go through
`tools/motion_look.py` before anyone calls it smooth.

**Order.** Step 8 is the hand, before any content: today's editor is separated into the hand (handles, guides, snapping,
keyboard, lock, undo, Save and Cancel) and the record it edits, without a visible change ([audit,
P1](../../Audits/SMP_Plan_Audit_2026-12-22.md#provisional-themes-settings-text-and-live-panel-layout), adopted). Then
the section tree with real but nearly empty panels, in the window of the pieces below, nearly bare, that step 9 goes on
with, has to meet the bar above, the list still a plain one of 10,000 made-up rows. Only then, in step 9, is a panel
filled, and each is measured again when it is.

<a id="the-first-window-in-pieces"></a>

**The first window, in pieces** (audit of 2 January against the code; each is merged by itself):

| | Piece | After |
| --- | --- | --- |
| 0 | [Measured on the test desktop](../../Research/Player_Window_Probe_2027-01-02.md). Open: the lead's look on a real screen, never the main one: taskbar, Alt+Tab, snapping by hand, shadow, a real hand on the bar, full screen against R-63 | |
| 1 | `engine/app_start.py`: [built](../../Architecture/Application_Kernel.md#the-start-and-the-end-of-a-program) | |
| 2 | The surface, its three steps: [~] built, each step audited (`.artifacts/evidence/audits/player/20270102_surface_step2/` and its neighbours). A process's first card takes about 16 ms longer than before, later ones the same | |
| 3 | The binding parted, the card that fills its place | the owner's change of mode |
| 4 | The player's window: its class and its life | 0, 1 |
| 5 | The Visualizer in it, and the poison tests after each change that [goes on](#visualizer-goes-on). Before that two things leave the display, which the player needs as well (audit of 2 January): turning a 3D Visualizer by hand (`_plain_orbit_target_at` and the window's grab), and making and freeing the backdrop (`SurfaceBackdropOwner`), without which its materials show nothing | 2, 3, 4 |
| 6 | The edge mended: at each step the card trails by one or two frames, and a step holds the program for 16 ms (Spectrum) to 55 (Concrete Rain), because each is drawn two and a half times. The route can reckon the new size in place of waiting to be told it (`_wait_for_framebuffer`). The displays go the same way: their pictures are the control | 0 |
| 7 | [`covered`](#nobody-sees-it), and with it the rest of a Visualizer whose section is folded or behind another tab: the surface itself knows none (`quiesce` is its end, hidden it works on), so the owner lets it rest | 5 |
| 8 | [The part that moves things](05_Theme_Skin_Studio.md#motion): its roles, a slide that can be caught and turned round, the give at a list's end, and no movement at all where the system asks for that; shown with plain panels and a made-up list, before any real panel is drawn. At rest it asks for no frame | 4 |

**Before the player lays anything over its Visualizer** (audit of the surface's second step, for pieces 3 and 5):

- It wants the preset steps, Studio, Reset, the 3D hint, tips and the dwell. Not the hover Edit glyphs, the side arrows,
  the full screen overlays with their lane for the volume, the glow or Jedi. So row, dwell, tips and hint become one
  file that both hosts take (`VisualizerCardControls.qml` is the display's whole layer), and the display keeps the rest.
  What ties them together today: the other glyphs borrow Reset's colours, the row's fit counts six fixed places, the
  hint steps aside for the overlays.
- `volumeWheelEnabled` stands for "Edit is not open" in five places there. A window that keeps the wheel for its own
  list and says so would lose the steps, Studio, Rotate and the hint: Edit gets a word of its own (`editing`).
- Restore, Close and the preset steps have no switch yet.

Beside them: today's editor parted into hand and record, Concrete Rain's cost of a new size, and one record for each
mode.

### 16A. SMP fullscreen arrangement (operator, 7 Nov 2026; lead's design proposal)

Operator: "Freedom but no dead/empty sections and sections must connect, so smp would largely be choosing sections,
swapping them, resizing them and of course remembering all of this." Also: "SMP being in Fullscreen should be
remembered", and the Visualizer's own Expanded state is never decided by a preset or a mode switch (plan 01 §D3).

**Model.** Use one tiling tree for Full mode at every size, including fullscreen.
- **Structure:** each layout is a guillotine split tree.
  - An internal node is a horizontal or vertical split with one normalised ratio.
  - A leaf is a section holding one content identity from the §16 inventory, or several of which one is shown (tabs,
    [A11](04_Full_Player_Mock_2026-11-11.md#4-full-view-design)):
    Navigation, Library, Playlist/Queue, Track Information, Artwork, Visualizer, Transport (play/seek/volume),
    Search/Filter, Status/Audio path.
- **No holes or overlaps by construction:**
  - Leaves always tile the screen and share edges, so there are no gaps or overlaps.
  - Every leaf has content, so there are no empty sections.
  - Each content appears at most once; the Visualizer stays one owner.
- **Never pixel rects:** the layout is persisted as the small tree with ratios. It restores on any monitor, DPI or
  aspect ratio without reauthoring. Full mode has no floating panels; Pop Out (§8.3) is a separate window.

**Base edit vocabulary, extended by move-to-edge and XY resize in document 04 §8.5:**
1. **Choose:** a section's picker sets its content. Choosing a content already shown elsewhere swaps the two, so no
   duplicates appear and nothing is lost.
2. **Swap:** drag one section onto another; the two contents exchange, with a live preview. Splits don't change.
3. **Resize:** drag a shared edge to change that one split's ratio.
   - Snap stops at 1/4, 1/3, 1/2, 2/3 and 3/4 of the split.
   - Snap to neighbouring parallel edges, so rows and columns line up across the screen; Shift drags freely.
   - Per-content minimums clamp the drag (e.g. Transport height, readable Library and Queue widths, usable artwork
     target); a split never yields a section below its minimum.
4. **Split / remove:** split a section to add a content (only contents not yet shown are offered). Removing a
   section gives its whole space to its sibling, so space never becomes dead.

#### Fitting the given space

- [ ] **Every section fits its own rectangle.** Support horizontal and vertical placement, thin strips,
  miniature controls and nearly full-window artwork or Visualizer. Flip the ordering of content and its
  alignment without mirroring lettering, album art, glyph meanings or scene geometry. No fixed flank,
  aspect lock on a pane, reserved empty slot or forced rearrangement when a song or Visualizer changes.
  Recompute exposed corners and shared boundaries as neighbours change.
- [ ] **When space runs out**, first reduce decorative spacing, secondary labels and passive status. Combine
  artwork and details in the compact form where grouped, then fold secondary controls. Collapse inactive
  search to a glyph. Keep a live query and its focus. Fold the least useful inactive section for this
  arrangement next. Protect the section the listener is using, the transport and the layout's main purpose
  longest. A Library layout protects browsing, Stage protects the picture. Carry the priority with content
  through swaps. A folded queue remains reachable inside Playlists without a floating overlay.
- [ ] Give each form a stable return threshold so a trembling pointer cannot repeatedly fold and unfold it.
  Restore the saved proportions, contents, selection and focus when space returns. Automatic reflow never
  rewrites a slot, reopens intentionally hidden parts or interrupts an active gesture. No clipped targets,
  orphaned dividers or inaccessible controls.
- **Styling:** one semantic theme gutter/underlay and inherited surface/shape/motion roles (section 8.2A),
  with configurable perfectly sharp through fully round outer/inner corners, shared-junction treatment and
  per-role materials. The default uses the existing legibility face right up to the border rather than a
  second accidental inset panel (Card_Surface_Materials.md); a chosen theme may intentionally differentiate
  roles. The tiling tree still has no empty leaves; visual gutters are not layout gaps.
- **Reflow:** each content reflows to its rect instead of scaling. Library switches between grid and list by width,
  Transport compresses to icons, Artwork uses [smart fill](Library.md#smart-fill-and-track-details), and the Visualizer
  fills its section through plan 01's viewport owner.
- **What lays out what** (lead, 26 Dec, on the operator's question whether panels should be Flow containers):
  - *The panels:* the tree above, by its own ratios. A Flow would leave holes and cannot be dragged by an edge.
  - *Inside a panel:* Qt's row, column and grid layouts. There every part has a smallest, a wanted and a largest width,
    so a seek bar stretches and a button does not, and all stand on one line (R14). A panel picks its form by its own
    size, never the window's. What no longer fits goes in a declared order, a part the user has hidden is not laid out
    ([A10](04_Full_Player_Mock_2026-11-11.md#4-full-view-design)).
    From a bar to a rail the same controls move over and are not built anew, so nothing loses its state.
  - *Flow:* only where things are alike and may wrap: genre and mood boxes, filter chips, tags.
  - *Long lists and walls of covers:* list and grid views, which build only what is seen.
  - *Not used:* `FlexboxLayout`, a technology preview still in Qt 6.12, whose interface may change.

#### Starting arrangements and Edit feedback

- [ ] Try these four starting compositions in the same tree. Ratios illustrate intent at a roomy size. Each
  one can be changed completely. Layout previews show the user's actual proportions, contents and orientation
  using inexpensive static representations. Never run additional Visualizers to draw previews.

  | Start | What the listener sees |
  |---|---|
  | Library | A tall Visualizer or its sister presentation, dense tracks in the middle, queue over details at the side. Try 25 / 52 / 23 percent with transport below. |
  | Listening | A landscape Visualizer in roughly the upper two thirds of the main space, browsable tracks below, queue and details to one side. |
  | Visualizer Stage | Give the scene most of the window with a compact queue, reduced details and quiet transport. |
  | Minimal | Edge-to-edge Visualizer with a discreet transport, optionally revealed on hover or keyboard focus. Respect the existing optional toast. No empty bar at rest. |

- [ ] At rest show no permanent grips. Approaching a live divider reveals its resize cursor and a local edge
  highlight. In Edit show section names, fine boundaries and handles. Emphasise the moving section and valid
  destinations. In child Edit retain the parent's outline, smaller handles on the children and quieter
  neighbours. Identify the active scope before a drag and prevent cross-scope moves.
- [ ] Show an edge for resize, a swap symbol on the receiving content, a directional split at the proposed
  boundary and brief alignment guides. At a minimum indicate the limiting edge. For invalid placements give
  a quiet symbol and short reason. Keep feedback distinct without colour. Leave the live result visible
  under the hand. Never bury it under a large tinted rectangle. Preserve the list's
  [visible item](Workspace.md#reading-and-navigating-the-library), child arrangements and interaction state
  through the move. A flip and its inverse restore the same composition.

**Editing and persistence:**
- **Arrange:** SMP fullscreen gets its own Arrange: section outlines and labels, edge handles, drag-to-swap, and a
  per-section menu (change content, split horizontally/vertically, remove). Like Dashboard Edit, it edits a draft; Save
  commits and Esc/Cancel restores the saved tree.
- <a id="full-slots"></a>**Slots: ten of its own on the keys 1 to 0** (operator, 2 January 2027: "its own set of
  layouts stored for the 1-0 system but can use the same nice saving and preview system").
  - *Shared with the saver's Layout Slots:* the way they work and the code of it. The digit slides the preview in, the
    same digit again loads; Shift and the digit saves, and over a used slot first shows what would be lost; "Same as
    slot 5"; the picture of each slot; Select Layout Slot in the menu.
  - *Its own:* the ten layouts, in the player's store, and their pictures, in a folder beside it that they never leave.
    Neither set reads or writes the other. A slot holds the sections and their parts
    ([A12](04_Full_Player_Mock_2026-11-11.md#a12)), never the songs, the volume or the Visualizer's mode.
  - *Whose the keys are* (lead): while Full view stands the digits are the player's, after it the widgets' again. In SMP
    as an app of its own they are always the player's. In a text field, and in a list where letters jump, a digit is
    text. Loading a slot is one step of undo.
  - *Loading one* keeps the window, the sound, the queue, the visible rows and the Visualizer's history. The sections
    glide to their new places.
  - Today's slot code knows the widgets' layout only (`core/settings/layout_slots.py`,
    `engine/layout_slot_previews.py`). First it is parted into the system (keys, preview, second press, pictures, the
    same layout found again) and what a slot holds, without a visible change; the player is its second user, not a copy.
- **Persisted in the SMP profile** (the player's one store, [kept by the music's
  process](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)): the active
  layout tree and the slots, so Full looks the same however it was opened. Whether Full is shown, and where its window
  stands, belongs to the program on the screen and is restored by it, in the Dashboard and in SMP each for itself
  ([8.1](#81-profile--settingsstorage--packaging)). Per-aspect-class variants (16:9, 21:9, portrait) are optional later;
  normalised ratios cover most cases.

**Settings → Layout gets a third section, SMP,** beside today's Widget Layout and Context Menu
(`ui/onboarding/layout_page.py`).
- Dashboard builds show all three and open the one that matters now: SMP in Full view or when it was edited last, else
  Widget Layout.
- SMP builds have no Layout tab: SMP's Arrange is the Player tab's Layout pill
  ([Settings §14](Settings.md#14-the-smp-settings-tab-with-pills-operator-box-item-live-target)).
- The pills follow the existing Settings bucket/pill patterns (one open at a time, short names).

**Regression bar (planned):** `test_smp_fullscreen_layout.py`.
- Random sequences of choose, swap, resize, split and remove never leave a hole, an overlap, an empty leaf or a
  duplicate content.
- Minimums hold.
- The stored tree round-trips to the byte through save and restore across resolutions and DPR.
- Folding at small sizes is deterministic and reversible.
- Swaps never restart audio, the queue or the visualizer clock.
- Without Edit a section moves, swaps, sizes, splits, goes and changes what it shows by its tab; a drag that belongs to
  its content never moves it, and no part moves while its lock is closed.
- Saving, previewing and loading the player's slots leaves the widgets' ten to the byte as they were, and the other way
  round.
