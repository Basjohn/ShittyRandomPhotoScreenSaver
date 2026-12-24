# Audit of the SMP plan against the code of 22 December 2026

This report checks the plan for ShittyMusicPlayer (SMP, the app as a full music player) against the source tree at
`99a3e04fc`. Every finding names the plan line, the code that proves or disproves it, what follows, and what I
recommend. It is evidence, not authority: the plan stays in
[Docs/Future_Work/ShittyMusicPlayer](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) and
SMP stays deferred. Nothing was built, run or captured for it. Where I reason rather than read, I say so. Line numbers
are those of that commit, before the small corrections this audit made in the plan itself.

Plan files are cited by their short names: `02`, `03`, `04`, `05`, `Hosts`, `Library`, `Media`, `Reentry`, `Settings`,
`Verification`, `Workspace`. Items marked **PROPOSAL** change a direction or a scope; they are written here only and are
not in the plan.

Contents:

- [Verdict](#verdict)
- [Findings, by the cost of getting them wrong](#findings-by-the-cost-of-getting-them-wrong)
- [The native media core: settle first, or let wait](#the-native-media-core-settle-first-or-let-wait)
- [One owner for each cost](#one-owner-for-each-cost)
- [Switching between Dashboard Mode and SMP Mode](#switching-between-dashboard-mode-and-smp-mode)
- [Which of today's settings and layout owners the player must
  share](#which-of-todays-settings-and-layout-owners-the-player-must-share)
- [PROVISIONAL: themes, settings text and live panel layout](#provisional-themes-settings-text-and-live-panel-layout)
- [Recommended build order](#recommended-build-order)
- [Questions for the operator](#questions-for-the-operator)
- [What was corrected in the plan, and what was left](#what-was-corrected-in-the-plan-and-what-was-left)

## Verdict

The plan's principles are right and agree with the operator: one native audio engine built first, no prototype, one
player per user session, one Visualizer, one settings store. It is not ready to start from, for three reasons. It lets
the music die with whichever window program happened to start it. It decides the format, level and place of the
Visualizers' feed only in its fourth milestone, after the engine that supplies it is built. And it has no chapter on
switching between SMP Mode and Dashboard Mode, although today every shared service hangs on the screensaver engine,
which brings all display and picture code with it.

The code has also moved in the plan's favour. Part of the Visualizer's hosting is already independent of the display,
settings already have a mechanism for a second large group of keys, and **every product already ships the FFmpeg the
plan wants to add**. Used well, the player needs less new machinery than the plan assumes.

## Findings, by the cost of getting them wrong

### F1. The music's owner is a window program, so the music stops when that program does

- **Plan.** The first long-lived process that activates SMP, the Dashboard or the SMP app, owns the player, the queue
  and the only database writer (`Reentry:228-230`). Other processes are clients over a local pipe (`Reentry:231-232`).
  When the owner exits, playback fades out and the next process restores the queue without playing (`Reentry:235-236`).
  The operator approved this on 13 December.
- **Code.** Services belong to the screensaver engine and are retired with it: the registry is created in
  `engine/screensaver_engine.py:1039` and closed at `engine/engine_lifecycle.py:336`. Every helper process ends when its
  parent dies (`core/process/parent_watch.py:1`), which is right for all of today's helpers.
- **Consequence.** With the Dashboard and the SMP app both open, closing the one that started first stops the music
  although the other is still on screen. A crash of the window program (a graphics driver, a Qt fault) stops it too.
  Playback also needs two code paths from the first day, one direct for the owner and one over the pipe for every
  client, plus a hand-over between owners. That is the part of the present design most likely to be rebuilt.
- **Recommendation. PROPOSAL.** Put the audio engine, the queue, playback state and the library writer in one small
  **media host** process per user session: Python with QtCore only, nothing visible, no Qt Quick, no graphics device.
  Every product (Dashboard, SMP app, screensaver) is a client over the one versioned pipe the plan already needs. The
  host starts with the first client that activates the player and ends a few seconds after the last client leaves, with
  the fade and the saved queue the operator approved. What the user sees stays as approved; the difference is that a
  crash, an update of a window program, a mode switch or closing "the wrong one" no longer touches the music.
- **Cost of both.** The media host costs one more process (its memory must be measured; today's Visualizer engine
  worker is the comparison), an explicit exception to the rule that helpers die with their parent, a hidden native
  window for the Windows media keys, and one more thing to package. The present design saves that process and pays with
  two command paths, a hand-over protocol and music that stops when a window closes.
- **Decide before the first line of the engine**, because it decides who opens the audio device.

### F2. The feed for the Visualizers is fixed last although everything depends on it

- **Plan.** The audio engine's shared-memory ring is built in MC "with a test reader" (`03:76-77`), but its contents and
  its place in the chain are decided in M3 (`03:116-119`, `03:131-134`), and the source transaction in M3 as well.
- **Code.** The analysis is not aware of the sample rate. It maps bars to fixed FFT bins
  (`widgets/spotify_visualizer/bar_computation.py:223`) and transforms the newest 2048 samples whatever the rate
  (`widgets/spotify_visualizer/bar_computation.py:1117`). At 96 kHz the same music would light other bars, at half the
  time window. Today the rate is whatever the Windows mix uses, nearly always 48 kHz.
- **The level matters even more, and the plan does not mention it.** Today's picture is tuned to what the loopback
  delivers after volume: recorded peaks of 0.14 to 0.30 (`widgets/spotify_visualizer/bar_computation.py:1094-1100`).
  Raw-musical modes multiply that by a fixed 2.8, the others by at most 2.8
  (`widgets/spotify_visualizer/bar_computation.py:1101-1110`). A decoder delivers peaks near 1.0. Fed directly, every
  mode would react several times harder than today. Fed after the player's volume, as "after the DSP chain" says
  (`03:333-334`, `03:317-320`), it would lie nearly still at 10 percent volume. Automatic levelling is forbidden
  (`Docs/Guardrails.md:103`).
- **Contradictions.** One producer to one consumer (`03:76`) does not fit the clients of `Reentry:231-232`, where every
  process's Visualizer worker reads the same music. "Bounded newest-valid handoff" (`03:136`) drops samples, while modes
  that draw the waveform need an unbroken history.
- **Recommendation: settle it in M0 and prove it before any player interface exists.**
  - *Format:* stereo float32 at 48 kHz, contiguous. The engine converts once, for the analysis only; the audible path is
    never touched by it.
  - *Point and level:* after ReplayGain, equalizer and crossfade, before the player's volume and dither (see the
    [questions](#questions-for-the-operator)), times one fixed constant that brings full-scale music to the level the
    modes are tuned for. The constant is measured once on the stored recordings, belongs to this source, has no memory
    and leaves every mode's own values alone.
  - *Ring:* one writer, any number of readers, overwritten, never waiting for a reader. Each block carries its sample
    position, the time it is heard, a stream number and a mark for seeks and track changes. A reader that falls behind
    sees that it did and restarts cleanly.
  - *Reader:* the seam exists. `PacedPcmSource.due()` hands recorded samples to the worker at its own step, with no
    thread and no timer (`core/visualizer_engine/recorded_capture.py:212`), through the capture back end the worker
    already accepts (`widgets/spotify_visualizer/audio_worker.py:371`). An internal source of the same shape gives the
    player's sound to the Visualizers with **no second capture, FFT, beat engine or clock**, and leaves the cadence
    alone.
  - *One trap:* the watch that reopens a silent loopback device
    (`core/visualizer_engine/engine_worker.py:377`) must not apply to an internal source, or a long pause in the music
    would reopen a device nobody uses.
- **Proof that reactivity stays as it is:** the same recording through today's replay source and through the ring must
  give the same bars, frame for frame, once the fixed level constant is taken out.
- **Built** 24 December `[~]` ([how, and the
  figures](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#what-the-visualizers-hear)). Two things differ: the
  ring has the stream's own rate and channels, and its reader makes 48 kHz of it; the constant is the reader's too.

### F3. Nothing can start without the screensaver engine

- **Plan.** The SMP product shares start-up and service registration but never starts the screensaver engine
  (`Hosts:71-73`), and imports no picture workers, transitions or display code (`Hosts:80-84`).
- **Code.** The settings manager, thread manager, event system, worker supervisor, pause owner, display power, service
  registry and Settings session are all created by `ScreensaverEngine` (`engine/screensaver_engine.py:552`), whose
  module imports the display manager, the picture queue, the folder and RSS sources and the transition registry at the
  top (`engine/screensaver_engine.py:47-55`). `main.py` knows only that way to run (`main.py:591`). The Settings session
  needs a live display generation (`engine/settings_session.py:1`).
- **Consequence.** The plan's gate for M7 cannot be passed by adding an entry point. The alternatives at that moment
  would be to copy the start-up (a second one to maintain) or to start the engine with everything switched off (which
  the plan forbids).
- **Recommendation.** Name the missing step: an **application kernel** that owns what outlives displays (settings,
  threads, events, workers, services, pause, display power), with the display and picture part as one *host set* it can
  build and retire. It is a pure move of ownership in the product as it is today, with no visible change. It belongs
  before the first SMP window, and it also serves the parked Minimize work (option C of
  [Minimize_Options](../Future_Work/Minimize_Options.md)). It must not be started before SMP is readmitted.
- **Half of it exists.** The engine already runs without any display when no selected screen is connected: the display
  manager admits an empty selection and returns (`engine/display_manager.py:4943`), and the engine goes on running
  (`engine/screensaver_engine.py:1700`). That settles one of the two unknowns the Minimize document lists.

### F4. Mode switching has no design at all

- **Plan.** No document contains the words or the subject. The nearest are the switch between Small and Full mode
  (`04:220-223`) and the rule that Full mode stays inside the compositor on the Dashboard (`Hosts:123-124`,
  `04:210-211`).
- **Code.** A product is fixed when the process starts: which settings folder it uses
  (`core/settings/storage_paths.py:59`), which defaults (`core/settings/default_contract.py:30`) and which tabs
  (`ui/settings_tabs.py:35`).
- **Consequence.** If "SMP Mode" were built as another profile, each switch would be a restart with other settings. If
  it were built as one more flag on the display windows, the Dashboard's cost would run on behind the player.
- **Recommendation.** Keep the two ideas apart: a *profile* is the product and is fixed at start; a *mode* is which host
  set the running product presents. The full model is in
  [its own section](#switching-between-dashboard-mode-and-smp-mode).

### F5. FFmpeg would be shipped twice, and the build would refuse it

- **Plan.** A pinned, audited FFmpeg is added for the player (`03:198-202`, `Verification:105`), and the player's build
  must do without Qt Multimedia (`Hosts:82-84`).
- **Code.** Every product already carries Qt Multimedia for its own sounds (`core/audio/jedi_mode_sound.py:15`,
  `scripts/venv/build_nuitka.ps1:413`), and with it FFmpeg's libraries. Read from the installed package (PySide6
  6.12.1): FFmpeg 9.0.2, five shared libraries, 19.2 MB, LGPL 2.1 or later, built without its filter and device parts.
  It names decoders for FLAC, MP3, AAC, ALAC, Vorbis, Opus, WavPack, APE, TTA, TAK and DSD, which covers every
  compressed format the plan lists (`03:313-316`). Names in a file are not yet proof that each decodes well: the format
  tests give that.
- **Consequence.** Two sets of libraries with the same names collide in one folder and one process. The notice step of
  the build fails when FFmpeg libraries in one product disagree on version (`tools/third_party_notices.py:311`).
- **Recommendation.** The audio engine uses the one FFmpeg the product ships, loaded from Qt's folder, and refuses to
  load against another version, as the graphics core does with Qt. Four things follow:
  - The package contains no headers and no import libraries. The build fetches the headers of exactly that release and
    makes import libraries from the shipped files.
  - Each PySide6 update runs the format tests again, and content hashes record the FFmpeg version that made them.
  - It has no loudness filter and no SoXR. Loudness (EBU R128) needs libebur128 (MIT) or own code. The converter in the
    shipped set is enough until measurement says otherwise.
  - An own build under other file names stays the fallback, only if a needed feature is proven missing.
- Qt Multimedia itself stays for the small sounds. No player path uses it, as the plan says.

### F6. The plan's order contradicts "core first" and "nothing thrown away" in five places

| Place | What it says | Conflict |
| --- | --- | --- |
| `Workspace:27-33`, `Workspace:126-127` | M1 draws two empty panes, then the library arrives | A pane with nothing in it is a stage set. It is reworked as soon as real rows, sizes and errors exist |
| `03:174` heading, `02:58-59` | playback follows the library and playlists | the engine is finished and unused through two milestones; its interface is tested by nobody |
| `03:103-119` | exclusive output, gapless and DSP are M3, after the interface is fixed in MC | these three decide the internal format, the clock and the ABI. Added later, they reopen all of them |
| `03:68-78` | MC also builds tags, hashes, loudness, waveform peaks and thumbnails | none is needed for sound. They delay the first proof of the hard part |
| `02:47-48`, `Media:81-88` | Expanded Media on the Dashboard is finished before Full mode exists | see F7 |

- **Recommendation:** the [build order](#recommended-build-order) below. The operator's advice holds: I looked for a
  true reason to begin elsewhere and found none. The one real risk of a long headless stretch is that nobody sees
  whether it is right. The order answers it by connecting the two things that exist, the Visualizers and today's Media
  card, before any new panel is drawn.

### F7. Two full-display media screens are planned

- **Plan.** Expanded Media (M6) is a display-wide media view that reflows artwork, title, transport and an optional
  Visualizer area (`Media:115-122`). Full mode on the Dashboard is a display-wide presentation too, made of sections:
  artwork, track information, transport, Visualizer, library, queue (`04:232-240`).
- **Code.** One takeover exists, for the Visualizer, with a careful set of rules
  (`core/expanded_visualizer_takeover.py:1`).
- **Consequence.** M6 as a separate layout is replaced a milestone later by the section tree that does the same, or both
  live on side by side.
- **Recommendation. PROPOSAL.** Expanded Media is Full mode's "Now Playing" start layout: artwork, track information,
  transport and Visualizer, without library and queue. It keeps the operator's demand that the Dashboard has a finished
  full-display media view that also works with Spotify, before the separate product. Built once, on the one takeover
  policy the plan already asks for (`Media:123-125`).

### F8. One player per session, but its settings per product

- **Plan.** All player settings except pane places live in the profile's own settings (`Reentry:141`), and the SMP
  folder holds the output device (`Hosts:74-76`). The player itself is one per user session (`Reentry:226-233`).
- **Consequence.** The Dashboard's equalizer and the SMP app's equalizer are two values for one engine. Whichever client
  connected last would change the sound of a running song.
- **Recommendation. PROPOSAL.** Split by who is affected. What the *listener hears* (device, output mode, DSP,
  ReplayGain, fades, volume, library folders) is one set for the session, written only by the media host, in the SMP
  profile's own settings file through the ordinary settings manager. What a *product shows* (layout, visible panels,
  background source) stays per profile. No second settings system: one more profile, one writer, and the other products
  edit it by command. This must be settled before the first player setting, with the settings architecture's owner,
  because it is the first case in which one product edits another profile's values.

### F9. The second native library needs its own way through the builds

- **Plan.** "Built by the GitHub native route like `_srpss_native_core`" (`03:64-65`).
- **Code.** The route builds exactly one module per platform (`tools/github_remote_build.py:172`), from `native/core`
  only, and each product carries exactly one (`tools/github_remote_build.py:184`), with one probe report.
- **Consequence.** The engine would compile and then not reach a product. Such faults are found last.
- **Recommendation.** Make it the first step of MC: an empty but real module, built on GitHub for Windows and Linux,
  carried into all products, checked in the frozen product, with its licence notice and proof that a product without the
  player never loads it.

### F10. PipeWire only would leave supported Linux systems without a player

- **Plan.** Linux output is PipeWire (`03:78`, `03:308`).
- **Code and guide.** Ubuntu 22.04 and newer are supported, with "PulseAudio or PipeWire"
  (`Docs/Guides/Linux_Guide.md:9`, `Docs/Guides/Linux_Guide.md:16`). Capture and volume use the PulseAudio protocol
  today (`utils/audio_capture.py:660`, `core/media/pulse_volume.py:1`), which PipeWire serves as well.
- **Consequence.** On a system that runs PulseAudio as its server, which is Ubuntu 22.04's own choice, the player would
  have no output.
- **Recommendation. PROPOSAL.** Use the PulseAudio client library for the first Linux output. It reaches both servers
  and reports the timing the Visualizers need. PipeWire directly comes later, if following the source's sample rate
  proves worth it. The operator named PipeWire, so this is asked below.

### F11. "Bit-perfect" is promised for formats the internal format may not hold

- **Plan.** At neutral settings, output is bit-identical to the decoder for 16, 24 and 32 bit and float
  (`03:302-307`, `03:317-321`). No internal format is named.
- **Consequence (reasoned).** Float32 holds every 24-bit value exactly but not every 32-bit integer. A float32 chain
  fails its own test on 32-bit files.
- **Recommendation.** Fix it before the first line: at neutral the decoded samples pass untouched in their own format;
  any active stage works in float64; the tap for the Visualizers is float32.

### F12. Exclusive output silences everything else, including us

- **Reasoned from how Windows works, not measured.** While a device is held exclusively, other programs and the app's
  own small sounds cannot play on it, and a loopback capture of that device hears nothing.
- **Consequence.** A Visualizer set to "the system's sound" goes still when the player switches to exclusive. The app's
  new-mail sound (`core/audio/notification_sound.py:1`) is lost.
- **Recommendation.** Exclusive is off by default. Switching it on says what it does. While it is on, the Visualizer's
  source follows the player, and small app sounds are skipped with a log line, not queued. Test it in the engine step.

### F13. The Settings close the plan asks for was decided otherwise

- **Plan.** Settings keeps the Visualizer's session warm and the first frames after closing match an uninterrupted run
  (`Verification:66-83`, operator, 7 November; `Settings:43-46`).
- **Code and contract.** Every close of a Settings session is a gentle partial rebuild, also when nothing changed
  (`Docs/Contracts.md:11-19`, operator, 6 December: the Visualizer never resumes warm;
  `engine/settings_session.py:1056`).
- **Consequence.** The planned acceptance test cannot pass on the product as decided.
- **Recommendation.** Keep today's behaviour for the player: one route, one test. The Visualizer fades back in; the
  music never notices. Rewrite the acceptance to "music unbroken, same mode, preset and camera, one fade-in, no old
  frame". Because this is settings text and carries the operator's word, it is a proposal, not an edit.

### F14. The library's place on disk

- **Plan.** The shared data folder is "a candidate to audit" (`Workspace:172-175`).
- **Code.** That folder is under the roaming profile (`core/settings/storage_paths.py:101`), which a company network may
  copy at sign-out. The helper for the local folder exists (`core/platform_paths.py:70`).
- **Recommendation.** Database, artwork cache and waveform cache go under the local root. A write-ahead database must
  not be copied while open. User playlists can be exported; nothing else of the player belongs in roaming.

### F15. Smaller points

- **Owner per process or per session.** `Reentry:144` said one playback owner per process, `Reentry:163` and
  `Reentry:226` one per session. Corrected.
- **Entry conditions.** The native flip is done. What is left is Concrete Rain, then Melt Pool (operator, 22 December),
  the quality-of-life work and the operator's word. Corrected in `02`, `04` and `Future_Work.md`.
- **The Visualizer's independence is further along than `Reentry:68` says.** The binding is written for "a future SMP
  dock or Pop Out host" (`widgets/spotify_visualizer/visualizer_host_binding.py:1`), and a mode's drawn history can be
  moved between hosts (`rendering/quick/visualizer/native_route.py:62`). What is missing is a normal desktop window role
  (`rendering/quick/state.py:18` knows only screensaver, splash and tool).
- **Backgrounds.** `Hosts:206-211` sends every background through the existing pyramid. That pyramid is fed by the
  display's picture layer (`rendering/quick/surface_backdrop_owner.py:1`), which an SMP window does not have. The one
  new part is a small source that fills the same layer with the wallpaper or artwork.
- **Media keys.** Windows' media session needs a window handle (`Media:65-67`). If it hangs on the Dashboard's window it
  is lost and rebound with every display rebuild (`Media:38-40`). A hidden window in the media host never changes.
- **Scope that can wait, or go.** The skin format `.srskin` before release (see the provisional section), waveform
  peaks, loudness-aware crossfade, DSD and APE, upmixing, SoXR, lyrics, artist collage, audiobooks, tag writing, the
  online lookup, toasts, the MusicBee import and the wider dock model. None changes the core's shape. Upmixing changes
  only the channel count, which the format description must carry from the first day.
- **Scope to bring forward.** Media keys and today's Media card as the first control surface (from M5), and the build
  route (from inside MC to its first step).

## The native media core: settle first, or let wait

**Settle before the first line** (one short design document in M0, no code):

1. **Which process opens the device** (F1).
2. **Which FFmpeg, and how it is found and checked** (F5).
3. **Internal formats** (F11) and a format description that carries rate, channels, layout and bit depth.
4. **Three clocks and how they are related:** position in the track, position in the output stream, and what the device
   has played. Seeks and crossfades change the first, never the second. Every state message and every tap block uses the
   second plus the moment it is heard.
5. **The tap** (F2).
6. **Threads.** One render thread that never allocates, locks, logs, reads files, waits or touches Python; decoder
   threads that fill buffers ahead; one control thread that owns all changes. Python is told through a system event
   (`03:79-81`); with QtCore in the media host the plan's notifier fits as written.
7. **Commands and state.** One ordered command queue with numbers; one state record, whole and versioned, newest wins.
   The same messages in the process and over the pipe, so there is never a second path.
8. **Device changes.** Two user intentions: "follow the system's default" and "this device". What happens when it is
   lost, comes back or changes its format, in both output modes. Never a silent change of mode.
9. **Failure behaviour.** A broken file fails that track, says why, and goes on. A lost device pauses with position
   kept. A starved buffer is counted, never hidden. A crash of the host restarts it once, paused, with the queue
   restored.
10. **ABI.** An own number, checked at load like the graphics core's (`rendering/native/loader.py:52`), and fixed-layout
    records shared with the ring's readers.
11. **Both platforms from the first sound**, with the Linux output library chosen (F10).
12. **Licences.** FFmpeg LGPL as shared libraries, already in the notices; libebur128 MIT; PulseAudio's client library
    LGPL, from the system; SQLite public domain; SoXR LGPL and TagLib LGPL or MPL only if admitted, as shared libraries.

**May wait** without reopening the above: equalizer presets, SoXR, upmixing, DSD and APE, tag writing, loudness of
untagged files, waveform peaks, thumbnails, crossfade refinements, repeat of a section.

**Tests that need no ears and no speakers:** a second output that renders into memory on a test clock, part of the
module and used only by tests. With it: exact samples at neutral, exact joins of gapless albums, seeks, starved
decoders, a stopped reader, a stopped window program. The device tests of `03:269-283` stay for real hardware.

## One owner for each cost

What would exist twice if the player were simply added, and who owns it.

| Cost | Exists today | The one owner |
| --- | --- | --- |
| FFmpeg | Qt Multimedia's libraries in every product | the shipped set, used by the audio engine too (F5) |
| Opening an audio output | small app sounds through Qt | the media host for music. App sounds stay with Qt; see F12 for exclusive mode |
| Listening to the system's sound | `utils/audio_capture.py`, in the Visualizer worker | unchanged. Closed while the player's own sound is the source; never both |
| FFT, beat engine, cadence | `core/visualizer_engine/engine_worker.py` | unchanged. The ring is only another input |
| The Visualizer's renderer | one per product, through the native route | unchanged. One live host at a time; the held history moves with it |
| Queue, playback state, media keys | the Media card's controller for other players (`widgets/media_runtime.py:248`) | the media host. The Media card reads it as one more provider, not through Windows' session list |
| Decoding and caching artwork | Media's own decode (`widgets/media_runtime.py:156`) and an image store per display generation (`rendering/quick/scene_controller.py:217`) | one artwork store in the application kernel, keyed by content and size: card, player, Visualizer background and thumbnails. Today's store is rebuilt with every display generation, so it cannot serve a list of 50,000 tracks |
| Fade between artworks | `ArtworkFadeImage.qml` | the same component |
| Volume | the system's and other programs' volume (`core/media/audio_shared_source.py:1`) | the player's volume is a stage in the audio engine. The app's own Windows session volume is left at full |
| Volume display on screen | the System Audio OSD | the same OSD |
| Seek position between updates | the Media card's progress | the state record and the display's own animation. No timer in Python |
| Blurred background | the native core's pyramid, one per display | the same code. An SMP window has its own small source (F15) |
| QML engine | one per display generation (`rendering/quick/scene_controller.py:210`) | one per host set. A mode switch retires one and builds the other; Pop Out shares the player's |
| Settings pages | one tab registry (`ui/settings_tabs.py:92`) | the same bodies. The SMP product shows the Media body as its Mini Player page, never a copy |
| Settings values | one settings manager and store | the same (F8 for the shared sound settings) |
| Themes | one catalogue, one selected theme | the same |
| Edit and Arrange | `rendering/quick/custom_layout_owner.py` | see the provisional section |
| Timers | thread manager, pause owner's hidden-work rule | the same rule. The player adds none; the engine signals |
| Picture queue, RSS, rotation | the display and picture host set | retired in SMP Mode, never paused underneath |

## Switching between Dashboard Mode and SMP Mode

**Two words, two things.** A *profile* is the installed product: its settings, defaults and tabs, fixed at start. A
*mode* is what the running product shows. The screensaver has only its own mode. The SMP product has only SMP Mode,
because it carries no compositor (`04:192-196`). The Dashboard has both. Full mode *inside* the compositor, on one
display while the others keep their pictures (`04:210-211`), is not a mode switch; it is a presentation, like the
full-display Visualizer.

*(Adopted on 23 December, with what the music's process must look like: [one program on the screen, one for the
music](../Future_Work/ShittyMusicPlayer/Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026).)*

**Recommended: a switch inside the running Dashboard.** It keeps the same process and the same profile. The display host
set is retired and the player's window host set is built, or the reverse. The alternative, ending one program and
starting the other, needs no kernel and releases everything with certainty, but it takes a full start, changes the
settings under the user's hands and loses the Visualizer's history. It remains the way between two *products*.

| Part | On the way to SMP Mode | On the way back |
| --- | --- | --- |
| Music, queue, media keys, library | not touched: they live in the media host | not touched |
| Settings manager, threads, theme, pause owner, tray icon | kept by the kernel | kept |
| Visualizer worker and analysis | held across the switch, as today across a layout save or a monitor change (`widgets/spotify_visualizer/engine_worker_lifetime.py:47`): one more reason in that list | held |
| Visualizer picture | the old host stops reading, hands over the drawn history, then the new host attaches. Never two at once | the same |
| Display windows, their textures and QML | fade out, then retired completely | built new, through the start-up reveal |
| Picture queue, rotation, RSS, transition workers | stopped and released | started as at a normal start |
| Widgets that are not media | their displays' leases end; their caches on disk stay | leased again; cached content first |
| Media card | its state comes from the media host, so Small mode shows the right song in its first frame | the same |
| A Settings window that is open | the switch waits: Settings closes first, by its own rules | the same |
| Edit in progress | the switch asks for Save or Cancel, as the full-display Visualizer does | the same |

**What the user sees.** The displays fade out as they do on exit, the player's window fades in where it last stood, and
the music goes on without a mark. On the way back the window fades out and the displays appear as at start. Nothing is
ever black or half drawn, and no window appears before its first complete frame.

**What may never restart:** audio, queue, library jobs, the media session. **What may restart unseen:** the Visualizer's
host. **What always restarts:** the pictures.

**Failures.** The new host set is built, still hidden, before the old one is retired; the Visualizer moves last. If the
new one cannot be built, the switch is given up, the old one stays and the app says so. If displays change during a
switch, the switch completes first and the new host reads the monitors afresh. Locking the PC or switching the displays
off does not switch modes.

**Pause.** No new pause reason is needed. SMP Mode has no display generation, so nothing is there to pause but the
Visualizer, by the rule already approved for the SMP product (decision 14 in
[Pause](../Future_Work/Pause_Controls_and_Hidden_Work.md)).

**Needs:** the kernel (F3), the media host (F1) and a desktop window role (F15).

## Which of today's settings and layout owners the player must share

These hold whatever the Theme Studio becomes.

- **One settings manager and store per profile.** The player's keys are their own sliced root: one line beside the
  Visualizer's in `core/settings/sliced_roots.py:52`, as `Settings:53-58` says. The mechanism is ready; its guards and
  cost contracts apply unchanged.
- **One table of what a change does while running** (`engine/settings_live_apply.py`). A key that is not named there
  causes the full rebuild, so every player key is named the day it is added.
- **One tab registry**, with the profile check it already has (`ui/settings_tabs.py:35`). It must learn a third product,
  and it must stop importing every tab at the top (`ui/settings_tabs.py:22`) before an SMP product can claim to load no
  saver code.
- **One layout record for widgets** (`rendering/custom_layout_contract.py:23`). The two Dashboard panes are ordinary
  widgets and use it, its slots, Edit and Arrange like every other family. No exceptions for them.
- **One catalogue of widget families.** One new family with two members, as `Workspace:48-80` recommends.
- **One Settings session** with one Save, one Cancel and one undo list. The player adds entries to it, never a second
  transaction.
- **One presentation takeover per display** (F7).

## PROVISIONAL: themes, settings text and live panel layout

**This part cannot be judged finally.** The Theme Studio is not finished and not on main. I read its design
([Theme_Studio](../Tasks/Design/Theme_Studio.md)) and its branch at `ce21b506e`: its stages 1 to 3 are built and not yet
accepted, stage 4 (saving, exchange) is in work. Nothing in the plan's theme, settings or layout text was changed on
the strength of it. The proposals below must be checked again after the merge.

**P1. "Everything moveable, adjustable and swappable, live, in full view" fits, with one shared editor to extract
first.**
- The plan gives Full mode its own record, a tree of sections, beside the widget layout (`04:269-280`). That is right:
  widget rectangles float over a picture, sections tile a window without gaps. Two kinds of data are not two systems, as
  long as the *editor* is one.
- The plan assumes the handles, guides, snapping and undo are reusable parts and that Fullscreen Edit already took that
  route (`04:275-280`, `04:316`). The code says otherwise. Fullscreen Edit is the same owner and the same session with a
  different value, and says so: "There is no second editor" (`rendering/quick/fullscreen_overlay_edit.py:1`). The
  handles and guides are part of `rendering/quick/custom_layout_owner.py`, 4,174 lines.
- *Proposal:* before Full mode, separate that editor into two parts without any visible change: the hand (handles,
  guides, snapping, keyboard, lock, one undo per gesture, Save and Cancel) and the record it edits. The widget layout,
  Fullscreen Edit and the section tree become three records under one hand. This is how "no parallel layout system" is
  kept while the player's sections stay their own data.
- Live and in full view means Edit works on the real player with music playing, not on a picture of it; Arrange in
  Settings edits the same record with precision, as it does today.

**P2. Outdated layout text in the plan** (to be corrected after the merge):
- "Three user layout slots, like the saver's" (`Hosts:259-260`, `Hosts:334`, `Workspace:73`): there are ten
  (`core/settings/layout_slots.py:19`). Use the same store and keys for the section tree.
- "Settings → Layout gets two pills: Widgets and SMP" (`Hosts:339`): the tab already has two sections, "Widget Layout"
  and "Context Menu" (`ui/onboarding/layout_page.py:33`). SMP would be the third.

**P3. One theme.** The plan wants a third group of roles, `smp.*` (`05` section 1). A theme has exactly two halves
today, `settings` and `widgets` (`ui/appearance_theme.py`), a role may exist only if something draws it, and widget
cards are grouped in card families (`ui/appearance_roles.py:30`).
- *Proposal:* no third half. Library, playlist, queue, transport and track information are new *card families* in the
  `widgets` half and inherit everything until a theme says otherwise. The window frame and navigation use the roles the
  Settings window has. This keeps one theme, one file format and one Studio, and every existing theme works on the
  player on its first day.
- The player's panels then need a place in the Studio's table of parts (every role needs one, or the import fails) and a
  page in its preview, drawn with sample content and never with sound.

**P4. Cut skins from the player's path. PROPOSAL.** `.srskin` in M1 and M7 (`05` section 2) is a second appearance
system with its own files, loader, validation and tab, for a player that does not exist yet. The Theme Studio now covers
materials, borders, corners and shadows. Decide on skins after the player is released.

**P5. What the material shows.** Three texts differ: the desktop behind the window by default (`04:176-178` and D7 point
8), the wallpaper by default with the desktop as an option (`Hosts:212-219`), and "artwork backdrop" for the compositor
products in `04` where D7 and `Hosts:210` mean the picture on display. *Proposal:* `Hosts:204-222` is the newest and
covers all cases; let `04` point to it.

**P6. Settings text already outdated on main**, held back by the same rule:
- "Secure-desktop restrictions" and "interactive desktop eligibility" (`Settings:36`, `Reentry:70`): every run with a
  display generation now uses the live session (`Docs/Contracts.md:59-60`).
- The settings close (F13).
- `05` speaks of the unified theme as future work (`05` sections 2 and 6). It is built and waiting for acceptance.
- `05` section 8.2A names `ui/studio/qml/StudioShell.qml` as the source of the motion style. The branch splits that file
  into smaller parts.

**Check again after the merge:**

1. `ui/appearance_theme.py` and `ui/appearance_roles.py`: still two halves, still card families; the final file version
   after save and exchange.
2. `ui/studio/appearance/parts.py`: how a new role gets its place, and what happens without one.
3. `ui/studio/appearance/preview_views.py`: its two owners (Settings, display) and what a player view would need; the
   separate preview process and that it still starts no sound.
4. `ui/studio/editor_controller.py`: one Studio at a time, of any kind.
5. Where the shared QML parts and motion of the Studios ended up.
6. `rendering/quick/display_look.py`: whether one owner of a display's look can serve a player window without a display.
7. Style Overrides on the Themes page, borders with three states, and which of them the player's panels follow.
8. The branch's changes to `rendering/native/hosts.py`, `vulkan_context.cpp` and `upscalers.cpp`: how windows get their
   device.
9. Guided Setup and the Settings session as changed there.
10. Whether anything in the final Studio already does what `.srskin` was for.

## Recommended build order

Each step is the real thing, is used by the next, and ships its own settings rows and tests. None starts before the
operator readmits SMP.

| Step | What | Stands on | Done when |
| --- | --- | --- | --- |
| 0. Settle | The twelve points above, F1, F8 and F10 decided; code re-read; idle costs measured | the operator's word | One design document without an open point for the engine; no code |
| 1. The road | `_srpss_audio_core` as an empty real module with its number, notices and checks, built on GitHub for Windows and Linux and carried into every product | 0 | The frozen products on both systems load it on request, refuse a wrong FFmpeg or ABI, and never load it otherwise |
| 2. Sound | Decoders, buffers, clocks, shared output, device changes, failures, on both systems | 1 | The format tests pass against reference decodes; a frozen window program or decoder causes no gap that is not counted; unplug, return and default change keep position; no Python on an audio thread |
| 3. The whole engine | Gapless, exclusive output (Windows), ReplayGain, equalizer, volume, fades, crossfade | 2 | Exact samples at neutral in every supported format; album joins without a missing or extra sample; refused formats say so; 30 minutes without a starved buffer in each mode |
| 4. Visualizers hear it | The ring and the internal source; the switch between it and the system's sound | 2, best after 3 | The same recording at the same level through both paths gives the same bars; measured delay within 10 ms of what is heard; a stopped Visualizer costs the engine nothing; seeks show no old frame; cadence and reactivity untouched |
| 5. The player without a new face | Media host, queue, saved state, one command queue, media keys (Windows and Linux), today's Media card as its face | 3, 4 | Files dropped or opened with the app play in order; card, keys and system controls act once each; closing, crashing or restarting a window program does not interrupt the music; the screensaver shows and controls it |
| 6. Library | Database, scanner, tags, content hash, playlists, search; loudness and thumbnails as their users arrive | 1, 5 for the process | 50,000 tracks within the plan's times; every change survives a kill; two products at once; no music file changed |
| 7. Panels on the Dashboard | Library and Playlists as ordinary widgets with real content from their first frame; groups, favourites, artwork | 6, the finished Theme Studio | Both panels move, resize, change display, go into slots and Arrange like every widget; the window program never stalls more than 16 ms while scanning and scrolling |
| 8. Full mode in the compositor | The editor split into hand and record; the section tree; "Now Playing" first (Expanded Media), then library and queue | 7 | Every section moves, resizes and swaps live with music playing; nothing overlaps or is empty; the widget layout is byte for byte unchanged; works with Spotify |
| 9. Kernel and window | The application kernel; the desktop window as the second host of the same Full and Small mode; backgrounds for it | 8 | The Dashboard behaves and costs as before; the window runs without loading one picture, transition or display module |
| 10. Mode switching | As in its section above | 5, 9 | A hundred switches with music playing: no gap in the sound, one Visualizer at every moment, memory and handles back to their level |
| 11. The SMP product | Profile, installer, file types, one instance, power, tray; release tests | 9 | The plan's release gate, on Windows and Linux |
| Later | Skins if still wanted, tag writing, online lookup, lyrics, audiobooks, Pop Out, the rest of "may wait" | 11 | each on its own decision |

**Two places where I differ from "the whole core first", with the cost of both.**
- *Tags, hashes, loudness, peaks and thumbnails move from the core step to the library step.* They use the same module
  and threads but no part of playback. Built first, the operator waits longer for the first proof of sound and nobody
  uses them for three steps. Built later, the module's number rises once more, which costs one build.
- *The kernel comes at step 9, not at the start.* Early, it would touch today's product before anything needs it. Late,
  the Dashboard is changed close to the end. If the operator promotes Minimize earlier, the kernel should come with it.

**Compared with the present ladder:** MC becomes steps 1 to 4. M3 and M5 become 5. M2 is 6. M1 and M4 are 7. M6 and half
of M7 are 8. The rest of M7 is 9 to 11. M8 disappears as a separate step, because each step brings its own settings. M10
is later.

## Questions for the operator

**Answered, 23 Dec 2026:** yes to the recommendations, except 7: Expanded Media is an environment of its own, the layout
of SMP's Full mode, and Now Playing is always a toast. The core uses open decoders of its own and FFmpeg only for AAC
and rare formats, which replaces F5. [All
decisions](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#decided-by-the-operator-23-december-2026).

1. **What is "SMP Mode" on the Dashboard?** *Recommended:* a switch of the whole app. The displays close and the player
   stands on the desktop as a window. Full mode on one display, inside the Dashboard, stays as a separate choice. The
   app remembers which mode it was in.
2. **May the music live in a small process of its own?** It changes how the approved rule of 13 December is built, not
   what it promises. *Recommended:* yes. Closing the last SRPSS window still fades out and saves, as approved.
3. **The Dashboard is running and you start the SMP app: two programs, or one?** *Recommended:* one. The running
   Dashboard goes to SMP Mode; nothing exists twice.
4. **One sound setup for all products?** Output device, equalizer, volume. *Recommended:* yes, one. Layouts stay per
   product.
5. **Should the player's volume also calm the Visualizers?** *Recommended:* no. They react as they do today at your
   usual listening volume, whatever the player's volume is. ReplayGain and equalizer do count.
6. **The headphones are unplugged while playing?** *Recommended:* pause and keep the place, also when "system default"
   is chosen. A default you change yourself is followed without a pause.
7. **Expanded Media as Full mode's "Now Playing" layout instead of a view of its own?** *Recommended:* yes; it is still
   finished before the SMP product.
8. **Linux output through the PulseAudio interface, which PipeWire also serves?** *Recommended:* yes, first; PipeWire
   directly later if it brings something.
9. **Skins before the player's release?** *Recommended:* no. Themes first; decide after release.

Still open from `04` section 6 and not needed now: what "CS" means, and when Lyrics and Artist Collage come.

## What was corrected in the plan, and what was left

**Corrected** (each provable from code or from a later decision; none changes direction):

- `02`, `04`, `Future_Work.md`: the entry conditions name what is left: Concrete Rain, then Melt Pool; the flip is done.
- `Reentry`: one playback owner per user session in the table too; the date of the source reading; what is already built
  for the Visualizer's hosts; the missing step before a window without the engine.
- `03`: the first audible slice belongs to MC, not M3; the ring has several readers; FFmpeg is already in every product;
  the analysis assumes one sample rate and one level.
- `Hosts`: what blocks starting without the engine today; Qt Multimedia stays for small sounds and brings FFmpeg.
- `Workspace`: which folder today's shared root is.
- `Minimize_Options`: running without displays already works; its pointer into `Hosts` led to a wrong line.

**Left for a decision:** everything marked PROPOSAL, and all theme, settings and layout text (the provisional section).
