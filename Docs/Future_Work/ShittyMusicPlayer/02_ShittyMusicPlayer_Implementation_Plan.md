# 02 | ShittyMusicPlayer: Dashboard-First Implementation Plan

## Summary

The plan for ShittyMusicPlayer (SMP), readmitted by the operator on 23 December 2026. The native audio core is built
now, beside the other work; the rest follows the quality of life round and the plan's other open steps. Everything stays
behind the SMP gate until the operator calls it production ready, so ordinary builds go on unchanged. This page holds
the operator's decisions and the build order and routes each topic to its linked chapter.

## Index

- [Scope and status](#scope-and-status)
- [Decided by the operator, 23 December 2026](#decided-by-the-operator-23-december-2026)
- [0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov
  review)](#0a-prerequisites-the---smp-gate-phase-ladder-owners-and-budgets-7-nov-review)
  - [0A.3 Phase ladder with entry and exit gates](#0a3-phase-ladder-with-entry-and-exit-gates)
  - [Keeping the breadth in hand](#keeping-the-breadth-in-hand)
  - [FFmpeg leaves SRPSS](#ffmpeg-leaves-srpss)
- [10. Strict milestone ladder and completion criteria](#10-strict-milestone-ladder-and-completion-criteria)
- [Original section routes](#original-section-routes)

## Scope and status

**Admitted (operator, 23 Dec 2026).** Step 15 of the [live plan](../../../Current_Plan.md) owns when each part starts:
the audio core now, by a builder of its own; the player after the quality of life round and the other open steps. This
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
  included. Once [FFmpeg has left](#ffmpeg-leaves-srpss) they carry the audio core for the app's own two sounds, and for
  nothing else ([the
  gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)).
- **The thin client stays.** Showing and controlling Spotify and other players, with the Visualizers on the system's
  sound, works as today and loads nothing of the player. Choosing SMP is what goes thick.
- **The three products keep apart.** Screensaver, Dashboard and SMP each keep their own settings and defaults, and none
  can leak into another. The player's own settings live in the SMP profile only, so it looks and sounds the same however
  it was entered.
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

- **SMP Mode is a switch of the whole app.** The displays close and the player stands on the desktop. Full mode on one
  display inside the Dashboard stays a separate choice. The app remembers which it was in.
- **The Library and Playlist widget is the door.** It has to be on for SMP to be available on the Dashboard. A double
  click on a song in it plays that song and switches to SMP, in the mode SMP was last in.
- **Expanded Media is an environment of its own: it is the layout of SMP's Full mode.** There is no second full-display
  media view beside it.
- **Now Playing is always a toast.** Outside SMP it is the toast on the full-display Visualizer. With SMP on it is a
  toast, optional, on the active display.
- **The music runs in a small process of its own.** Closing the last window still fades out and saves.
- **Starting the SMP app while the Dashboard runs** switches the Dashboard over; nothing exists twice.
- **One sound setup** (device, equalizer, volume) for all products. Layouts stay per product.
- **The player's volume does not calm the Visualizers**; ReplayGain and equalizer do count.
- **Unplugged headphones pause** and keep the place, also on "system default". A default the user changes is followed
  without a pause.
- **Linux plays through the PulseAudio interface first**, which PipeWire serves too.
- **Skins come after the player's release.**

**The audio core is ours, and FFmpeg is its judge.** The operator will not hear at 90 % that FFmpeg is the wall, and
asked: "could we not use FFMpeg as a matching bar for known formats and cover parity that way if it should be byte
identical? Would this still not let us work around AAC?" So FFmpeg compares in the tests, AAC gets a decoder of our own,
and no FFmpeg is built into the player. HE-AAC (v1 and v2) is wanted, but last; until then such a file is refused with a
plain reason. WMA is dropped. For the test files: "we should have each format". What is ours and how each format is
unpacked: [03, who does what](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#who-does-what-ours-and-the-guest).

## 0A. Prerequisites, the `--smp` gate, phase ladder, owners and budgets (7 Nov review)

The November prerequisites are evidence questions at re-entry. Keep the current-product Appearance Theme
and Theme Studio independent of SMP. SMP M4 means library UX. SMP M10 extends that same Studio only after the release.

### 0A.3 Phase ladder with entry and exit gates

The order of the [audit](../../Audits/SMP_Plan_Audit_2026-12-22.md#recommended-build-order), adopted on 23 December;
its table says what each step stands on and when it is done. The older milestone names stay in the chapters.

| Step | What | Older name and chapter |
| --- | --- | --- |
| 0. Settle `[~]` | One [design page](06_Audio_Core_Design.md) for the audio core without an open point: process, decoders, formats, clocks, tap, threads, messages, devices, failures. No code | M0, [re-entry](Reentry.md) |
| 1. The road `[~]` | `_srpss_audio_core`, empty but real, [built on GitHub](../../Guides/GitHub_Remote_Build.md#the-audio-core) for Windows and Linux; proof that no Screensaver or Dashboard build contains it | MC, [audio core](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#mc-native-media-core) |
| 2. Sound `[~]` | Decoders, buffers, clocks, shared output, device changes, failures, proven into memory. [Built so far](06_Audio_Core_Design.md#scope-and-status): the engine on the memory output, every open decoder and our own for ALAC and AAC-LC, songs that play on over a damaged place, FFmpeg as second judge on files of many encoders, what a running stream needs (volume, dither, our own resampler and speaker maps), and the outputs of both systems, proven on pretended devices. Then the first runs on a real one, [each with the operator's own yes](06_Audio_Core_Design.md#owed-on-a-real-device), and last HE-AAC with its report | MC |
| 2b. FFmpeg leaves SRPSS `[~]` | Once the shared output works: the app's own sounds play through the audio core, and Qt Multimedia and FFmpeg leave all products ([what is to settle](#ffmpeg-leaves-srpss)) | new, 23 Dec |
| 3. The whole engine | Gapless, ReplayGain, equalizer, fades, crossfade; then [speakers, upmixing and headphones](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#speakers-upmixing-and-headphones), and loudness for songs without tags | M3, [playback](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) |
| 4. Visualizers hear it | The ring with its lead over the sound, and the switch between it and the system's sound | M3 |
| 5. The player without a new face | The music's process, queue, saved state, media keys, today's Media card as its face | M3, M5, [media](Media.md) |
| 6. Library | Database, scanner, tags, identity, playlists, search | M2, [workspace](Workspace.md) and [library](Library.md) |
| 7. Panels on the Dashboard | The Library and Playlist widget: two panes, groups, favourites, artwork | M1, M4 |
| 8. Full mode | First [the hand](Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live): panels that move and resize live, to the bar. Then Expanded Media, first inside the compositor: artwork, track, transport and Visualizer, then library and queue | M6, M7, [mock](04_Full_Player_Mock_2026-11-11.md) |
| 9. Kernel and window | What outlives the displays gets an owner of its own; the desktop window as second host of Full and Small mode | M7, [hosts](Hosts.md) |
| 10. Mode switching | Inside the running app: the displays retire and the player's window is built, and the way back ([one program on the screen, one for the music](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026)) | new |
| 11. The SMP product | Profile, installer, file types, one instance, power, tray; the gate opens on the operator's word | M9, [release](Verification.md#release) |
| Later | Tag writing, online lookup, lyrics, audiobooks, Pop Out; after tag writing [moods](Library.md#55-moods), and then [Shuffle By](Library.md#54-shuffle-by) genre, group or mood | M10, [library](Library.md) |
| Second last | Radio and podcasts (operator, 23 Dec: "last in that plan, or second last if we count skins") | new, [library](Library.md) |
| Last | Skins | M10, [skins](05_Theme_Skin_Studio.md) |

Each step ships its own settings rows and tests (once M8, [settings](Settings.md)). The lead reviews every step; what is
seen goes past the Visual Auditor before the operator.

### Keeping the breadth in hand

From the operator's question on 23 December ("Are there solutions or preventative measures?"). The player is about as
big as the app beside it: nearly 300 open boxes on these pages. The danger is less any one hard part than many parts at
90 %, and combinations: products, modes, displays, two systems. What holds against it already: one shared Visualizer,
the closed gate, no import of the player from the app (`tests/test_smp_gate.py`), [no third
state](Hosts.md#80-what-sleeps-what-goes-and-what-a-profile-decides-lead-23-dec-2026) between asleep and gone, the
[budgets](Verification.md#0a7-performance-budgets) and the [non-goals](Verification.md#explicit-non-goals). Added:

- [ ] **A daily player at step 7.** Then the operator can play their own music on the Dashboard, from source, with
  library and queue. Nothing waits for that. But what they miss while they use it goes before what this page guessed.
- [ ] **A step is closed whole:** both systems, its settings rows, its tests, its failures (a pulled device, a full
  drive, a missing file). At most one step is open beside the audio core. What is left over gets a row under "Later",
  never a half-built switch.
- [ ] **New ideas go to "Later",** unless they change something that would be dear to change afterwards: a stored
  format, an identity, a process, a clock.
- [ ] **Nothing of the player goes into the largest owners** (`engine/display_manager.py`, 7832 lines on 23 December;
  the Visualizer's owner, 3300). They only learn to offer a host. The audit (plan 14b) cuts them first.
- [ ] **The wall in the other direction:** a short list names what `smp/` may import of the app; a test refuses the
  rest. It comes with step 5's first code.
- [ ] **The listener's files are read only** until tag writing has its own step with undo and backups. Before that no
  code path of the player can write into a music folder, and a test proves it.
- [ ] **What could be dropped without hurting the player,** should it ever have to be: skins, Pop Out, online lookup,
      radio and podcasts. Only the operator drops one.

### FFmpeg leaves SRPSS

Step 2b, from the operator's question on 23 December; step 5 of the audio core's order in the [live
plan](../../../Current_Plan.md). Every product ships FFmpeg for two small sounds of the app: a new mail, and the Jedi
Mode of the widget glow. Both are to play through the audio core. Then Qt Multimedia and FFmpeg leave the Screensaver,
the Dashboard and the Linux products.

**The plan below** was written on 27 December from the code of that day, audited the same day, and has the audit's
twelve changes in it. `[~]` Built the same day but for step 3, the operator's ear, and not in main before it. Line
numbers mean the code before the change. What it stands on is there: the shared output works (the operator's first real
run, 23 December), and the [last search for damaged files](06_Audio_Core_Design.md#the-search-that-learns) found nothing
in any of the nine kinds.

#### What goes and what comes

| | Windows, in the Dashboard's folder | Linux, in the package |
| --- | --- | --- |
| FFmpeg's five libraries | 19.7 MB | 20.3 MB |
| Qt's two plug-ins for sound | 1.1 MB | 0.9 MB |
| Qt Multimedia and its Python part | 2.0 MB | 2.9 MB |
| **Goes** | **22.8 MB** of 482 | **24.1 MB** |
| The audio core comes | 1.3 MB | 1.8 MB |

| Measured here, no device asked | Qt with FFmpeg, today | The audio core |
| --- | --- | --- |
| Loaded for the first sound | 26 to 34 ms, on the window's thread | 6 to 7 ms |
| Memory that stays with the program behind the first sound | 11 MB | below 0.5 MB, once its engine is closed |

#### Who uses it today, and what each becomes

| Today | What it does | Becomes |
| --- | --- | --- |
| `core/audio/notification_sound.py:22`, 58 to 62 | One player for the new-mail sound, made at the first one and kept. A new mail during the sound begins it anew. A file that fails once is silent until the program ends | `core/audio/app_sounds.py`, one owner for both sounds. This class goes |
| `core/audio/jedi_mode_sound.py:15`, 53 to 82 | Two players at 70 %, both made at the first hover or click; a third sound at the same time is dropped | the same owner, two at most. This class goes, and with both of them what `core/audio/__init__.py:5` imports |
| `widgets/gmail_runtime.py:963` to 970 | Asks for the sound when a mail has come | one call: the file, the volume |
| `ui/tabs/widgets_tab_gmail.py:490` to 522, and through it `ui/onboarding/setup_page.py:482`, 483 | Browse and Test | the same call. Browse offers what the core plays, and says at once when a chosen file cannot be played |
| `engine/screensaver_engine.py:1463` | Asks for the Jedi sound | the same call |
| `core/audio/sound_paths.py` | Finds the two files | stays as it is |
| `smp/audio/loader.py`, `smp/audio/news.py` | Load the core and wait for its news, behind the player's gate; the loader looks under `release/` only (31 to 33) | what is no player moves to `core/audio/`: finding a module and refusing a wrong one (in a product beside the package, from source under `release/`), and the news. `smp/audio/loader.py` keeps the gate and the player's two modules |
| Their users: `native/audio/check.py:416`, 498, `tools/smp_player.py:432`, `tools/smp_sound_picture.py:83`, `tools/visualizer_replay/player_sound_gate.py:44`, six test files | Take the loader and the news from `smp/audio` | the news from `core/audio/` |

FFmpeg's other places stay: the judge on GitHub's machines (`native/audio/judge.py`, never shipped), and tools of the
developer's own that are given a path to it.

#### How a sound of the app plays

- **An engine for each sound, only while it sounds.** Made, played, closed. A mail during the mail sound begins it anew:
  the engine that sounds is closed and fades, and another one begins, which is ready as soon as the old one would be.
  While its file has not answered yet, the second mail changes nothing. Nothing of the core exists before the first
  sound, and no thread, stream or timer after one. The end is told by the engine's event, so there is no polling, as
  today.
- **First the file, then the sound.** The owner names the file and waits for the news. Is it open, the volume is set and
  the sound begins; is it refused, the owner knows the reason before anything could be heard.
- **As loud as today, to 0.1 dB.** Qt multiplies by the slider's share, and the core does the same. But one channel on
  two speakers is 3 dB softer with Qt, and both of our sounds have one channel: Qt gives the mail sound at -25.4 dB
  and the Jedi sound at -14.7 (mean of a second), the core at -22.4 and -11.7. So the owner takes off 3 dB where a file
  has one channel. No setting changes its meaning.
- **Nothing else of the player:** no ReplayGain, equalizer, Night Mode, ring or measuring. Every program hears and
  leaves the device as before (shared, never alone, the PC's own effects not passed by).
- **The window's thread never waits for a disk.** The end of an engine waits for its thread, and that may sit in a read
  (`native/audio/src/engine/deck.cpp:28`). So engines are closed on a thread of the ThreadManager. A sound that has not
  begun in time is given up: the Jedi sound after 1 s, because it answers a hand; the mail sound after 10 s, because a
  sleeping hard disk needs that long and the mail is still news.
- **No sound comes late.** Without a device, or when it goes in the middle, the core pauses. A song may wait there; a
  mail sound may not, so the owner closes the engine. Nothing plays when a device comes an hour later.
- **The program ends during a sound:** first the owner stops listening for news, then its engines end with the core's
  short fade, then nothing is taken any more. A run does that in the kernel's one order, just before the threads go
  ([Ended](../../Architecture/Application_Kernel.md#ended)); Settings alone does it at the end of its event loop.
- **A failure never ends the program:** no thread of the core does ([Threads](06_Audio_Core_Design.md#6-threads)).
  Is the module missing or refused, one line in the log says so and the app is silent, as with a missing sound file.

#### Who may open a device

The module that tests and tools load can open one with a consent for one run at -40 dB at most; the test player's own
module can from the listener's press on. That wall has kept every test and tool silent, and it holds here, too:

- [~] **A module of its own,** `_srpss_app_sound`: the same object files and one source file more, compiled in by a
      switch that only the workflow sets, as the test player's is. In it alone `Engine(app=NAME)` plays: on the system's
      standard device, shared, never alone, at the volume that is asked for. The products carry this module and no other
      one; it lands in `release/app_sound`. The other two modules refuse such an engine.
- [~] **One place admits,** in `main.main()` behind the return of every worker (`main.py:785` to 806). Without it no
      engine of that kind is made. A worker, a test, and a test that calls an entry point never come there.
- [~] **A run from source is silent** unless a person has typed `--app-sounds=on`. No tool, test or script of ours says
      so, and Godzip Foundry does not offer it.
- [~] **A product that one of our tools starts is silent, too.** On one of our own hidden desktops it is recognised by
      the desktop's name: they all begin with `SRPSS_`, which `tools/private_desktop.py` then takes from one place in
      the app and insists on. Elsewhere the tool says `--app-sounds=off`: Linux' smoke run and screen test, since WSL
      has a way to the PC's speakers, and the A/B harness of the Visualizer switch, which may be given a product.
- [~] **Windows' own desktops are not ours.** The real screensaver runs on `Screen-saver`, a desktop of its own, when
      Windows asks for the password on return (`core/windows/desktop_context.py`), and its sounds play there today. So
      the rule names our desktops and nothing else, and a test holds both cases.
- [~] `tests/test_smp_no_sound_here.py` gets these rules, each with a source that breaks it: who sets the switch, who
      has the road, who makes such an engine, who admits, who types the argument. Tests of the road use pretended
      devices, in C++.
- [~] **What the system is told** comes from the host with the road. The name in the volume mixer: on Linux
      "ShittyMusicPlayer" is written into the code (`native/audio/src/device/pulse.cpp:85`, 235; [audit
      D5](../../Audits/Code_Audit_Audio_Core_2026-12-24.md), its first half) and would now stand beside a mail sound. On
      Windows the program's own name and icon show, as today. What kind of sound it is: the player says music
      (`pulse.cpp:84`, `wasapi.cpp:530`). Our two sounds give Qt no role, so it names none on Linux and Windows takes
      them for "other" (read in Qt's source). A sound of the app keeps both, so that every system treats it as it does
      today.

Not in this step: D2, D3, D4 and D6 belong to the music's own process, which this step does not make.

#### What a user of the app without the player notices

| | Today | After |
| --- | --- | --- |
| Picked mail sound: Ogg Vorbis, Opus, MP3, WAV, FLAC, AAC, ALAC, AIFF, WavPack, Monkey's Audio | plays | plays |
| WMA | plays | refused by its name; the default sound plays (decided 23 December) |
| HE-AAC | plays | the same, until [its own step](06_Audio_Core_Design.md#he-aac-report-and-plan) brings it; v2 then plays in mono |
| Rare ones: MPEG layer I and II, AC-3, DTS, AMR, Speex, CAF, AU, MKV and WebM | play | the same |
| A file that cannot be played | silence until the next start, one line in the log | the default sound, the reason in the log, and a plain sentence in Settings at Browse and Test |
| Begin of a sound | after loading some 30 ms, then Qt fills up to 64 ms ahead | not later: some 6 ms for the file, then one period of the device |
| Volume | the slider's share | the same, one channel included |
| Device | the one that was the standard at the first sound, until the program ends; [Qt does not follow](https://bugreports.qt.io/browse/QTBUG-134764) | the standard one at each sound, also when it changes in the middle |
| Volume mixer | the program's name and icon | the same |
| Damaged or malicious file | FFmpeg's hundreds of formats read it | nine kinds, each [searched](06_Audio_Core_Design.md#the-search-that-learns), with limits of time and memory |

Browse shows `*.ogg *.wav *.mp3` today (`widgets_tab_gmail.py:502`), so a file of the lost kinds came through "All
Files" or was typed. It then lists what the core plays.

#### Linux

- The sound goes to PulseAudio, or to PipeWire through its PulseAudio side, by `libpulse.so.0`, which the core opens
  when it needs it. Packaging tools do not see that. Today the package gets `libpulse0` through Qt's library, so the DEB
  has to name it itself: `REQUIRED_RUNTIME_PACKAGES` in `tools/linux_deb_package.py:24`. Without it there is no sound
  and nothing else is missing.
- **What Qt Multimedia alone needed goes:** `libva-drm2` in `scripts/linux/setup.sh:49`, `libva-drm2` and `libva2` in
  `.github/workflows/linux-build.yml:268`, and the exception that keeps `libQt6Concurrent` (`tools/linux_build.py:174`
  to 177, 207, 208). The package's own check of what every file links tells whether something else needs one of them.
  The second name `libbz2.so.1` goes, too (`tools/linux_build.py:714`): only Qt's FFmpeg asked for it.
- The core is built for glibc 2.35, as old as the products' own floor. No real Linux device is ever tried; the proof is
  the sound server that leads nowhere, on GitHub's machine.

#### What goes from the builds, and what comes in

- [~] **Both Windows workers:** `--include-qt-plugins=multimedia` and `--include-module=PySide6.QtMultimedia`
      (`scripts/venv/build_nuitka.ps1:410`, 412; `build_nuitka_dashboard_onedir.ps1:374`, 376), the same two in the
      onefile's contract (`tools/build_layout.ps1:1042`, 1045) and in its list of what must import (1214). Linux takes
      its arguments from there.
- [~] **They cannot come back:** `*Qt6MultimediaQuick.dll` (365) and its forbidden token (461) become all of Qt
      Multimedia, its two plug-ins and FFmpeg's libraries by name; `--nofollow-import-to=PySide6.QtMultimedia`. A test
      refuses the import in product code, with a control.
- [~] **The module comes in as the native core does:** from this commit's own build, placed with its manifest
      (`tools/github_remote_build.py`), copied to `core/audio/`, named to Nuitka (beside
      `Get-SRPSSNativeCoreNuitkaArguments`, 973 to 1018, and `stage_native_payload`, `tools/linux_build.py:774`), part
      of the fingerprint, and compared byte for byte with what was built (`tools/frozen_build_audit.py:88` to 161,
      `tools/linux_product_proof.py`).
- [~] **The finished product proves it:** one more worker argument beside `--native-core-probe` (`main.py:785`) loads
      the module from the product's own folder and plays both sounds into memory
      (`tools/windows_product_native_probe.py`, `tools/linux_smoke_dist.py`). It is a worker, so it is never admitted.
- [~] **The products call `audio-module.yml` as a job** beside the native core's, whole: `windows-build.yml:47` to 52,
      and `linux-build.yml`, whose native core comes from a run before it (97 to 112). A whole build of it takes 10
      minutes on Windows and 35 on Linux, where the 615 controls run. **The order of the jobs is proven without a
      product** (27 December, three throwaway workflows made out of these two by a script and gone again): both ran to
      their end with the module standing in the release tree (runs 52083145806 and 52083145723), and behind an audio
      build that was refused nothing began (52083145704). Not shown by it: that the products compile with the module in
      them and that they carry and play it. The next ordered product build shows these.
- [~] **A product does not build again what was built and proven with the same inputs** (27 December,
      [how](../../Guides/GitHub_Remote_Build.md#an-earlier-build-for-a-product)): `find` takes the newest green build
      whose sources, tests, controls, libraries, workflow and compiler are the same, compares its digest, and says which
      it was. Without one the core is built as before, and there a first failure ends the product's run. Proven on
      GitHub with throwaway workflows made out of the products' own, gone again:
      | What | Windows | Linux |
      | --- | --- | --- |
      | one source changed: built and proven anew | 52094632196, 10 min | 52094632084, 36 min |
      | the same inputs: the build by hand is taken | 52098853822, 1½ min | 52098853765, 2 min |
      | a digest that does not match: refused, nothing placed | the same code | 52098853765, `wrong-digest` |
      | a source that a control notices as broken | 52099719293, 5 min | 52099719242, 1½ min |
      | a source that only tests notice as broken | 52100696425, 9 min | 52100696430, 3 min (before: 29) |
- [~] **The gate stays shut for the player** (`tools/frozen_build_audit.py:29` to 43, `tools/build_layout.ps1:482`,
      read by `tools/linux_build.py:206` to 212, `tools/built_product_run.py:95`): `_srpss_app_sound` is required in
      every product; `smp`, `_srpss_audio_core` and `_srpss_audio_listener` are refused as before.
- [~] **Notices** (`tools/third_party_notices.py:49` to 55, 299 to 330, 477 to 482, 506): the reader of FFmpeg's licence
      goes, and a product that has one of its libraries is refused. The core's seven licences (FLAC, Ogg, Opus, Vorbis,
      WavPack, minimp3, libxaac's tables) come in with the module. A `.pyd` of ours counts as our own work there (373),
      so it gets a row that refuses when one of the seven is missing.
- [~] **Lists that name it:** `tools/built_product_run.py:94`, `tools/python314_probe.py:41`.
- **Nothing to do:** the installers empty the Dashboard's folder and the Screensaver's store before they write, so no
  old library stays behind. `PySide6_Addons` stays in `requirements.txt`: `Qt6ShaderTools` lies in it, too. The two
  sound files and where they lie stay.
- **Tests that change with it:** `test_build_closeout_contract`, `test_build_layout`,
  `test_build_layout_qt_version_fence`, `test_build_linux_declarations`, `test_gmail_assets`, `test_gmail_runtime`,
  `test_jedi_mode_event_contract`, `test_onboarding_flow`, `test_qtquick_build_packaging`, `test_smp_gate`,
  `test_smp_no_sound_here`, `test_third_party_notices`, `test_widget_import_dormancy`. Pages that would say something
  wrong: `Spec.md:191`, [Re-entry](Reentry.md) 0A.2, `GitHub_Remote_Build.md:399` and the head of `audio-module.yml`,
  Third-Party Notices, the Linux guide, [Hosts](Hosts.md), the audio core's sections 10 and 11.

#### Order and proof

1. [~] **The core:** the third module, what the host says of itself; the ABI rises. Its own build on both systems, with
       a control for each refusal: used alone, a road without its switch, no device. On Linux' silent server the name
       and the kind are read back.
2. [~] **The app's sounds,** from source, in memory: both files as loud as Qt gives them, to 0.1 dB; two at once and no
       third; a mail during the sound begins it anew; WMA and HE-AAC give the default sound and a sentence; without a
       device, or when it goes, nothing is heard later; a disk that does not answer holds nobody up; the program ends
       during a sound; no thread and no stream after the end; nothing loaded before the first sound; no worker, no test
       and no run of ours is admitted, the real screensaver on Windows' own desktop is. Settings, onboarding and the
       mail's own path ask the same owner.
3. [ ] **The operator hears both sounds,** old and new behind each other, with one yes for one run. It is one command
       that begins softly, says on the screen which sound comes, and plays nothing until a key is pressed. Steps 1, 2
       and 4 are built before it, and nothing of them goes to main until then.
4. [~] **The builds,** in the same branch: no product ever carries both, and main never has one without the other. The
       guards refuse a wrong product by themselves. The frozen proof (loads, plays into memory, contents, notices, size)
       comes with the next product build that is ordered; this step orders none.

**What could go wrong,** and what holds against it: the app's sounds would be the core's first use on devices nobody
here has seen, where only the operator's own is proven. The sound is short, optional and off by default for mail, and
no device's answer can stop the app's own threads. If it proves wrong after a release, the mail sound is silent and the
rest of the app is untouched.

**Decided at the audit (lead, 27 Dec):** HE-AAC stays the step behind this one. Both come before the next release, so no
user sees the gap: [its steps 1 to 7](06_Audio_Core_Design.md#the-order-of-commits), since a mail sound in v2 plays
today, too.

## 10. Strict milestone ladder and completion criteria

Each phase follows its predecessor. Apply [P1–P5 at their consumer](Reentry.md#prerequisites) and the [handoff
requirements](Verification.md#handoff) at each exit. One repository, one canonical Visualizer, one player per user
session ([Reentry §2A](Reentry.md#2a-one-player-per-user-session)). MC builds the native media core first, headless, so
no later milestone ports to it. The approved mock's [R1–R16 and P1–P8](04_Full_Player_Mock_2026-11-11.md)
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
