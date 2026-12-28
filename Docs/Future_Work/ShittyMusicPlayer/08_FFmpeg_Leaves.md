# 08 · FFmpeg leaves SRPSS

## Summary

Step 2b of the [order](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates), from the
operator's question on 23 December. Every product shipped FFmpeg for two small sounds of the app: a new mail, and the
Jedi Mode of the widget glow. Both now play through our own audio core, and Qt Multimedia and FFmpeg are in no product.

**In main since 27 December** `[~]`, its audit's findings mended. **Left:**

- [x] **HE-AAC is in** ([07](07_HE_AAC.md)), so a mail sound in that format goes on playing: v1 as today, v2 in mono,
      which Settings says when it is picked.
- [ ] **The first ordered product build shows the rest:** that each product compiles with the module, carries it and
      plays both sounds into memory. It refuses by itself if not. Then this page goes to `Docs/Historical_Work/`.
- **From source the two sounds are silent** unless the app is started with `--app-sounds=on`; Test in Settings says so.

What follows was written on 27 December from the code before the change; its line numbers mean that code.

## Index

- [What goes and what comes](#what-goes-and-what-comes)
- [Who uses it today, and what each becomes](#who-uses-it-today-and-what-each-becomes)
- [How a sound of the app plays](#how-a-sound-of-the-app-plays)
- [Who may open a device](#who-may-open-a-device)
- [What a user of the app without the player notices](#what-a-user-of-the-app-without-the-player-notices)
- [Linux](#linux)
- [What goes from the builds, and what comes in](#what-goes-from-the-builds-and-what-comes-in)
- [Order and proof](#order-and-proof)

## What goes and what comes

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

## Who uses it today, and what each becomes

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

## How a sound of the app plays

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

## Who may open a device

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

## What a user of the app without the player notices

| | Today | After |
| --- | --- | --- |
| Picked mail sound: Ogg Vorbis, Opus, MP3, WAV, FLAC, AAC, ALAC, AIFF, WavPack, Monkey's Audio | plays | plays |
| WMA | plays | refused by its name; the default sound plays (decided 23 December) |
| HE-AAC | plays | plays; v2 in mono, and [Settings says so](07_HE_AAC.md#what-step-7-found) |
| Rare ones: MPEG layer I and II, AC-3, DTS, AMR, Speex, CAF, AU, MKV and WebM | play | the same |
| A file that cannot be played | silence until the next start, one line in the log | the default sound, the reason in the log, and a plain sentence in Settings at Browse and Test |
| Begin of a sound | after loading some 30 ms, then Qt fills up to 64 ms ahead | not later: some 6 ms for the file, then one period of the device |
| Volume | the slider's share | the same, one channel included |
| Device | the one that was the standard at the first sound, until the program ends; [Qt does not follow](https://bugreports.qt.io/browse/QTBUG-134764) | the standard one at each sound, also when it changes in the middle |
| Volume mixer | the program's name and icon | the same |
| Damaged or malicious file | FFmpeg's hundreds of formats read it | nine kinds, each [searched](06_Audio_Core_Design.md#the-search-that-learns), with limits of time and memory |

Browse shows `*.ogg *.wav *.mp3` today (`widgets_tab_gmail.py:502`), so a file of the lost kinds came through "All
Files" or was typed. It then lists what the core plays.

## Linux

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

## What goes from the builds, and what comes in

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

## Order and proof

1. [~] **The core:** the third module, what the host says of itself; the ABI rises. Its own build on both systems, with
       a control for each refusal: used alone, a road without its switch, no device. On Linux' silent server the name
       and the kind are read back.
2. [~] **The app's sounds,** from source, in memory: both files as loud as Qt gives them, to 0.1 dB; two at once and no
       third; a mail during the sound begins it anew; WMA gives the default sound and a sentence; without a
       device, or when it goes, nothing is heard later; a disk that does not answer holds nobody up; the program ends
       during a sound; no thread and no stream after the end; nothing loaded before the first sound; no worker, no test
       and no run of ours is admitted, the real screensaver on Windows' own desktop is. Settings, onboarding and the
       mail's own path ask the same owner.
3. [x] **Old and new compared** (the lead, 27 Dec, in memory; nothing waited for the operator's ear): both files end to
       end the same within 0.00 dB of loudness and of peak, no shift, start and end equal. What differs lies above 12
       kHz, 55 dB and more under the sound: the new way leaves out a mirror that Qt's resampler made there. Then once on
       the real speakers, at 6 %, through the products' own module: open 59 ms after the call, over by itself, nothing
       left behind.
4. [~] **The builds,** in the same branch: no product ever carries both, and main never has one without the other. The
       guards refuse a wrong product by themselves. The frozen proof (loads, plays into memory, contents, notices, size)
       comes with the next product build that is ordered; this step orders none.

**What could go wrong,** and what holds against it: the app's sounds would be the core's first use on devices nobody
here has seen, where only the operator's own is proven. The sound is short, optional and off by default for mail, and
no device's answer can stop the app's own threads. If it proves wrong after a release, the mail sound is silent and the
rest of the app is untouched.

**Decided at the audit (lead, 27 Dec):** HE-AAC comes behind this step, and both before the next release, so no user
sees a gap: a mail sound in HE-AAC plays in the release before this step ([its
steps](07_HE_AAC.md#the-order-of-commits)).
