<a id="smp--existing-p2-worker-and-future-p3-native-core-integration-seams"></a>

# 03 · The native media core, playback, analysis and the native renderer

## Summary

The design chapter for SMP's native media core (built headless first, admitted 23 December 2026), playback in the
music's process, the sound for the Visualizers and the native renderer seams. It says what is ours and what FFmpeg may
do. It records what already exists and must stay independent, what is still to build and falsify, output and device
handling and an audio quality target. Nothing of it reaches a Screensaver or Dashboard build before the SMP gate opens.

## Index

- [Scope and status](#scope-and-status)
- [1. What already exists, and what must stay independent](#1-what-already-exists-and-what-must-stay-independent)
- [Native media core, built first (operator, 13 Dec 2026)](#native-media-core-built-first-operator-13-dec-2026)
  - [Who does what: ours, and the guest](#who-does-what-ours-and-the-guest)
  - [Build and falsify one slice at a time](#build-and-falsify-one-slice-at-a-time)
  - [Output-device hotplug](#output-device-hotplug)
- [2. PCM analysis source seam](#2-pcm-analysis-source-seam)
- [3. Playback output is a separate responsibility](#3-playback-output-is-a-separate-responsibility)
  - [Plan 02 §4 · Playback](#plan-02-4--playback)
  - [4.1 Service/queue contracts](#41-servicequeue-contracts)
- [4. Native core and compositor seam](#4-native-core-and-compositor-seam)
- [5. Proof across the steps](#5-proof-across-the-steps)
  - [Prove output without relying on listening](#prove-output-without-relying-on-listening)
- [13. Audio quality: on par with or beyond MusicBee](#13-audio-quality-on-par-with-or-beyond-musicbee)
  - [Speakers, upmixing and headphones](#speakers-upmixing-and-headphones)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026; steps 1 to 4 are built `[~]`

The order and the operator's decisions are in
[02](02_ShittyMusicPlayer_Implementation_Plan.md#decided-by-the-operator-23-december-2026); the audio core's shape is in
[06](06_Audio_Core_Design.md). Audio is C++ from the first audible slice (operator), and the core is built first so that
nothing is ported later.

## 1. What already exists, and what must stay independent

| Present code | What it does not give |
| --- | --- |
| `core/media/audio_shared_source.py::SharedCoreAudioSource` relays endpoint state, volume and mute through a shared session. | A volume event holds no decoded samples and picks no stream or output clock. |
| `core/visualizer_engine/engine_worker.py::EngineSession` drives one worker lane through `beat_engine.py` and `audio_worker.py`; production capture is `utils/audio_capture.py`. | Windows loopback can hold other programs' sound; choosing an external Media provider does not single it out. |
| `recorded_capture.py` feeds PCM into the worker, and `SpotifyVisualizerAudioWorker.set_sound_source` changes the source while it runs; the player's ring is one source ([what the Visualizers hear](06_Audio_Core_Design.md#what-the-visualizers-hear) `[~]`). | Nothing in a product offers the player's sound yet. |
| `widgets/spotify_visualizer/bar_computation.py` maps bars to fixed bins of the newest 2048 samples and takes them for 48 kHz; its gains fit loopback peaks of 0.14 to 0.30. | Another rate or level changes every mode's reaction, so the ring's reader hands over 48 kHz at one fixed level, and the capture brings a device of another rate to 48 kHz. |
| `core/application_services.py` gives generation-fenced leases; `core/visualizer_engine/packet_mailbox.py` carries frames to the native reader. | The frame mailbox must never serve as the audio output queue. |
Recheck these paths at re-entry with [P2–P4](Reentry.md). Do not widen the frame ABI now; identify the exact consumer
for any extra source identity or timing field before changing a versioned protocol.

<a id="mc-native-media-core"></a>

## Native media core, built first (operator, 13 Dec 2026)

Operator: a native C++ audio core "to avoid thread contention, relying on python and so on like we do for
Vulkan/OpenGL", placed first "so we don't waste time porting it". It is steps 1 to 3 of [plan
02](02_ShittyMusicPlayer_Implementation_Plan.md) and headless: harnesses prove it, and no window or Settings page
consumes it before its step. Every audio, probe and analysis primitive the library and player need is native from its
first line. The module and its threads are built; their contract is in [06](06_Audio_Core_Design.md).

**Steps 1 to 3 | Headless native media core**
- [ ] **What the core still lacks:** artwork thumbnail decode off every GUI thread. The media probe (tags, duration,
  embedded art, technical format) is built `[~]` ([what a file says of
  itself](06_Audio_Core_Design.md#what-a-file-says-of-itself)); the scanner in the media host reads through it (step 6),
  so that no Python tag parser exists ([Library §5.2](Library.md#52-artwork-and-metadata)). Shared output, decoders,
  [the one pass that measures a song](06_Audio_Core_Design.md#measuring-a-song) (hash, loudness, peaks,
  seek-bar waveform) and the ring for the Visualizers are built `[~]`.
- [ ] **Not admitted:** moving the saver's system loopback capture onto this core. Reactivity is closed; that would need
  byte-identical replay proof and the operator's yes.
- [ ] **Gate:** the [core's rows](Verification.md#11-automated-testverification-matrix-names-below-are-planned) pass
  headless: a stalled GUI never causes an underrun and a stalled decoder's are counted, probe and hash agree with
  references, R128 matches the EBU test signals, a stalled ring reader never blocks the render thread, and no Python
  runs on any audio thread.

**Step 5 | `PlaybackService` and the queue in the music's process**

- [ ] The media host drives the core through one `PlaybackService`: ordered queue, seek/device/repeat/shuffle and
      exactly-once retirement. Files and folders, later the library's and playlists' actions, play and queue through it
      alone; no Qt Multimedia player at any step.
- [~] Nothing of Python, Qt, QRhi or a decoder runs while a hardware buffer is served: built and counted
      ([threads](06_Audio_Core_Design.md#6-threads)). What only a real device can show, its late buffers and what
      exclusive use refuses and recovers from, is [owed there](06_Audio_Core_Design.md#owed-on-a-real-device). No second
      Visualizer DSP or SMP-specific rendering engine.
- [ ] Player continues through pane close, retained Settings and display teardown/recreation, EB mode switching and
      source/monitor routing. External WASAPI unaffected.
- [ ] **Gate, step 5:** real local codecs/seek and source timing measured; no double DSP, playback restart, orphan
      worker/device or stale callback.

### Who does what: ours, and the guest

Operator: "If one day we are at 90% and you say a barrier exists because of FFMPEG (like it did with Python, Pyside6 and
QT6 in visuals) I'll be pretty niffed", on unpacking files ourselves "that has the research done but make our own", and
on FFmpeg as "a matching bar for known formats". So nothing the product stands on belongs to FFmpeg, AAC included, and
FFmpeg's place is in the tests.
- **Ours, all of it:** output and device handling, clocks, buffers, queue and gapless joins, seeking, mixing, equalizer,
  ReplayGain, volume, fades, resampling, loudness, channel layouts and everything the Visualizers are given.
- **Unpacking a file is one small interface:** open, format, read samples, go to sample N, close. Samples come out in
  the file's own format, ahead of time, on a decoder thread. No decoder's types or errors are seen outside its own
  folder; a test refuses their headers anywhere else. Every file's structure is read by our own code, and a decoder is
  handed packets only ([how](06_Audio_Core_Design.md#2-the-decoder-interface)).
- **The main formats use small open decoders, compiled into the core from pinned sources,** which we may change where it
  helps. One decoder per format in the product; a second one only in the tests, as the reference to compare with.

| Format | Decoder | Licence | Checked |
| --- | --- | --- | --- |
| WAV, AIFF | own | ours | - |
| FLAC | libFLAC | BSD-3-Clause (the library; its tools are GPL and stay out) | 23 Dec, xiph.org |
| MP3 | minimp3's frame decoder; the index, delay and padding are read by us | CC0 | 23 Dec |
| Opus | libopus, own Ogg reader | BSD-3-Clause | 23 Dec |
| Ogg Vorbis | libvorbis with libogg's bit reader, own Ogg reader | BSD-3-Clause | 23 Dec, both texts |
| ALAC | own, and an own reader for the M4A file around it. Apple's reference believes every length in its input; its encoder makes the test files | ours (Apple's in the tests: Apache-2.0) | 23 Dec |
| WavPack | its own library | BSD-3-Clause | 23 Dec; take only the library's files |
| APE | own ([how](06_Audio_Core_Design.md#monkeys-audio-how-it-is-built)), from version 3.93 on. The SDK starts threads and reads files by itself; it makes the test files | ours (SDK 13.72 in the tests: BSD-3-Clause) | 23 Dec |
| AAC-LC | own, after the open formats ([how](06_Audio_Core_Design.md#aac-a-decoder-of-our-own)) | ours | - |
| HE-AAC (v1 and v2) | own, as the last format; v2 in stereo by a way of our own, without its width, which it says ([report and plan](07_HE_AAC.md)) | ours; rules and tables from libxaac (Apache-2.0), 3GPP's code stays closed | 27 Dec, the patents too |
| WMA | none: dropped by the operator, refused with a reason | - | 23 Dec |

Built `[~]`: all of them, HE-AAC v2 without the width of its stereo. The rarer kinds of a format that are refused stand
[on page 06](06_Audio_Core_Design.md#what-each-format-does-at-its-edges).
- **Everything ships inside the app** (operator, 23 Dec: "I don't want us requiring user dependencies and so on"). The
  decoders are compiled into the core, and no codec pack, runtime or download is asked of a user. On Linux the sound
  client library is the one the app's capture already uses. A format that needs something installed is not supported.
- **MP4 and M4A are containers, and we play their sound:** AAC and ALAC through our own decoders, both read by our own
  container reader. Showing an MP4's video is not planned.
- **The guest stays outside.** AAC has no open decoder as free as the others: FDK-AAC and FAAD2 carry conditions of
  their own, so ours is written from the published format. FFmpeg is the judge in the tests, never linked and never
  shipped, and no seam is kept for it in the product. This replaces the audit's F5.
- **Why not FFmpeg for everything?** The sound would be the same; the control would not: joins and jumps exact to the
  sample, and changes of our own. The price is a few small libraries to keep up to date. The format tests hold every one
  of them to FFmpeg's result, so a worse one is found.
- **SRPSS loses FFmpeg altogether:** Qt Multimedia brought it along for two small sounds of the app, which now play
  through the audio core ([step 2b](08_FFmpeg_Leaves.md)).
- **Lossless formats have one right answer:** every sample equals the reference. Lossy ones are compared with the
  format's own reference decoder and with FFmpeg, within a stated bound.
- **What no decoder can open:** songs from Spotify and other protected services. They stay with the thin client and the
  system's sound.

**More for the Visualizers than any capture can give:** the core has unpacked the next seconds before they are heard, so
the [ring](06_Audio_Core_Design.md#5-the-ring-for-the-visualizers) carries a lead over the sound. Using that lead or a
song's known loudness (a hit drawn when it is heard, one fixed scale for a whole song, nothing adaptive) changes
reactivity and needs the operator's word.

### Build and falsify one slice at a time

Decoders, shared and exclusive output, device changes, the sound's stages and the ring for the Visualizers are built
`[~]`, each with its proof on [page 06](06_Audio_Core_Design.md#scope-and-status), which alone says [in which order a
sample passes the stages](06_Audio_Core_Design.md#the-path-of-a-sample). Still to build and falsify, in step 5:

- **The queue.** Two adjacent tracks with distinct markers: exact join, next-track cancellation, a command delivered
  twice, a stale completion after a seek, repeat and shuffle, independent playlist revisions.

### Output-device hotplug

- [~] The core's half is built and proven on pretended devices ([what happens in each
  case](06_Audio_Core_Design.md#8-device-changes)). Left: the queue and what the user is shown, in the host, and the run
  on [a real device](06_Audio_Core_Design.md#owed-on-a-real-device). There, remove the selected endpoint in shared and
  exclusive playback, including while paused and with the Visualizer parked. Fence late callbacks and device handles,
  preserve queue and intended position, and show the actual stopped or retry state. Check explicit reselect, same-device
  return and default-device change. Verify one active delivery path, no duplicate seek, remeasured latency and no
  unintended volume/mute write. A successful loopback capture reopen alone says nothing about recovery of an output
  device.

## 2. PCM analysis source seam

[What the Visualizers hear](06_Audio_Core_Design.md#what-the-visualizers-hear) has the built seam `[~]`: the source, one
at a time, the change as one step, the time against what is heard, and the proof that the reaction is today's. The sound
is never taken from a loopback of our own output, and no second FFT, BeatEngine or clock exists for it. Open: who tells
the Visualizers that the player plays (the music's own process, step 5) and the time against the ear on [a real
device](06_Audio_Core_Design.md#owed-on-a-real-device).

- [ ] **Visualizer and player are independent** (step 5). Turning the Visualizer off cannot end a playing track; opening
      Settings, moving the Visualizer or popping it out cannot rewind or restart it; no handle of the ring stays behind
      when a process ends.
- [ ] **Every pair of Media target and analysis source** (step 5,
      [Media](Media.md#42-source-and-media-provider-arbitration)). Label system loopback accurately. Do not claim
      per-app isolation or assume the player owns an external player's volume. A source that fails to open is shown as
      failed or tried again, and the system's sound and the ring are never heard together.

## 3. Playback output is a separate responsibility

The following sections retain plan 02's service and quality numbers. The audio engine owns output
even when the Visualizer is parked or absent. The renderer owns only presentation.

<a id="4-playback-phase-only-after-libraryplaylist-model-acceptance"></a>
### Plan 02 §4 · Playback

### 4.1 Service/queue contracts

**Native-first output decision:** SMP does not construct a `QMediaPlayer`, `QAudioOutput`, `QAudioSink` or
`QAudioBufferOutput` playback pipeline, even provisionally. The core delivers the sound and keeps its clock; the media
host decides what plays; the windows, Qt Quick and PySide6, are its clients.

Define small interfaces in the media host first (illustrative, not new business superclasses): `PlaybackService`
(output, commands, state and exactly-once retirement), `QueueController` (ordered track references,
shuffle/repeat/history), `LibraryRepository` (queries/transactions), `PlaybackStateSnapshot` (immutable revision, track
identity, provider, position, playing, audio generation). Clear player lifecycle is distinct from window and display
lifetime.

- [ ] Begin with local file play/pause/stop/seek/volume, one player-owned stream, one queue and one persisted player
      state (`PlaybackService`'s own record beside the library database, never a setting:
      [§0A.4](Reentry.md#0a4-ssot-owners)). If media missing/unsupported, fail action with visible reason while
      preserving queue and library.
- [~] **One permanent native audio path, no throwaway Qt prototype:** every step extends the same engine; probes verify
      that engine rather than creating a parallel player.
- [~] **Decoding sits behind one interface** ([who does what](#who-does-what-ours-and-the-guest)), called directly from
      C++ decode workers. No Python `subprocess` player, Python-side PCM pump or Qt Multimedia decoder in the critical
      path, and no FFmpeg in any product ([step 2b](08_FFmpeg_Leaves.md)).
- [~] **Real-time boundary and native output** are built: [threads](06_Audio_Core_Design.md#6-threads), [commands and
      state](06_Audio_Core_Design.md#7-commands-and-state), [device changes](06_Audio_Core_Design.md#8-device-changes),
      [both systems](06_Audio_Core_Design.md#11-both-systems).
- [ ] **Actual codec evidence:** legal MP3, FLAC, Ogg/Vorbis, Opus, WAV and AAC fixtures for decode, audible play, seek,
      rate, duration, repeat, gapless and device behaviour, by a smoke tool that is still to be written. Unsupported
      formats are declared. No acceptance from mock PCM or a codec benchmark alone.
- [ ] Another output device is an explicit, retryable command of the service. The [core keeps the
      place](06_Audio_Core_Design.md#8-device-changes) `[~]`; the host keeps the queue and shows what happened.
- [ ] The service lives in the music's process, from its start to its explicit end ([Reentry
      §2A](Reentry.md#2a-one-player-per-user-session)), above every window. Opening Settings pauses the Visualizer and
      nothing else of the player's (operator, 7 Nov and 25 Dec): playback, queue and Media go on ([lifecycle
      contracts](Verification.md#0a6-lifecycle-contracts)). Should displays have to be rebuilt, the player plays through
      that too. In the app the client holds the link and what it last heard ([owners](Reentry.md#0a4-ssot-owners)),
      never a retired QML model or a signal or worker of a display generation.
- [ ] Presentation adapters subscribe to latest revision; stale track/artwork/seek commands rejected by generation or
      item identity. The library/playlists UI may disappear/reappear without restarting audio or resending a duplicate
      command.
- [ ] Queue order is independent from library sort/filter and playlist order. A playback queue can be made from a
      playlist snapshot, then independently re-ordered without silently rewriting the saved playlist. Repeat one/all,
      shuffle with stable history, previous, seek and end-of-queue have exact tests. The saved queue names its source,
      a kind and a value, and a shuffled order is a starting number and a place in it:
      [Shuffle By](Library.md#54-shuffle-by) stands on both and says why now.
- [ ] Manual user command and Windows media-key ingress share one command queue; command completion/error is observed,
      not assumed on worker submission. Replaying a click should not double-advance a track.
- [ ] **Playing Tracks is the Playlist widget, compact (full-player mock R10):** the queue view of the Playlist pane
  (§3.2) has a compact presentation for the full-player window's right column. It is the same widget and the same
  model as the pane, one widget entry; it never becomes a third top-level identity or a separate queue implementation.
- [ ] **Transport bar uses what exists (full-player mock R12 to R14):** the volume control is one of our existing
  sliders and the seek bar is the existing `MediaSeekBar.qml` (already one shared component), matched for length to
  the bar; no second slider or seek implementation is written for the player. Every control in the bar, both sliders
  included, sits on one horizontal alignment; correct alignment is a core requirement of the bar, checked by a
  geometry assertion in the native Quick test, not by eye.

## 4. Native core and compositor seam

Keep image presentation, transitions and background nodes with the existing display compositor.
The standalone host uses the rendering substrate without importing those features.

- [ ] SMP docked and pop-out Visualizers reuse the **one** native QRhi render core and packet ABI through the production
      route, with one active rendering host, shared mode catalogue and one logical worker. The core is a general SRPSS
      custom-renderer, not owned by the screensaver product entry point.
- [ ] The native SMP audio engine shares build/extension, trace, ownership and performance conventions with the QRhi
      Native Core, **not** its render thread, GPU device, event loop, lifetime or failure domain. GPU device loss,
      Settings teardown, hidden or destroyed Visualizer and display rehosting cannot interrupt audible playback.

- [ ] One Qt Quick backend per window; no raw-GL Visualizer in a Vulkan window. SMP is designed for Vulkan; OpenGL stays
      only as today's fallback and nothing new is made for it ([Vulkan
      first](../../Guardrails.md#non-negotiable-boundaries)). What a run cannot draw is greyed with its reason ([What
      this run can draw](../../Contracts.md#what-this-run-can-draw)). Keep full UI material/Qt Quick controls on their
      existing owners; they are not reimplemented as custom draw calls.
- [ ] Keep a clean render-admission lifecycle for independent SMP desktop host and SRPSS/Dashboard display windows:
      mapping quiescence before unmap, native reader ownership, no two frame acknowledgers, no second DSP clock. Closing
      the SMP pop-out must never touch the music's process.

## 5. Proof across the steps

[Dashboard takeover](Media.md) and [desktop rehosting](Hosts.md) reuse the same Visualizer.
Step 7 tests [Settings](Settings.md) park and resume; step 11 repeats it with installed libraries and actual devices.

### Prove output without relying on listening

The operator asks for measurement. A planned `tools/music_backend_native_smoke.py` reports device, driver, negotiated
route, sample counters, capture point and uncertainty for each take; a run on a real device keeps to [the sound
rule](Verification.md#0a5a-the-operators-sound-and-drives).
- [ ] For shared mode, compare a controlled WASAPI loopback recording to reference FFmpeg decode with
  expected DSP, conversion and delay accounted for. Scan clicks, unexpected zero runs, discontinuities
  and sample-exact gapless joins against underrun counters. Use a marker train to measure latency and drift.
- [ ] For exclusive mode compare decoder and engine render tap. That proves the submitted signal only.
  Ordinary shared loopback cannot validate exclusive output. Record independent digital capture where
  possible. A virtual cable or line loop needs the operator's agreement and evidence of which path it tests.
  Leave downstream timing or output unverified where the capture point cannot establish it.
- [ ] Calibrate the sample-to-presentation mapping per device/format and remeasure after seeks and reopen.
  Distinguish decoder availability, submission, measured output and first visible movement. Record residual
  error against [§0A.7](Verification.md) separately from visible latency. A frame age is insufficient.

<a id="13-audio-quality-on-par-with-or-beyond-musicbee-operator-box-item-live-target"></a>

## 13. Audio quality: on par with or beyond MusicBee

**The bar (operator): far beyond MusicBee** in control, output and quality, with the Visualizers as what nobody else
has. Everything below is the least. "Aim for quality, compatible and adjustable audio as on par or beyond with apps like
Music Bee as possible. Do not shy away from custom work when it will improve quality/performance/ux." The bar is
measured, not promised. One native C++ engine, [built headless first](#mc-native-media-core): small open decoders behind
our own interface, our own buffering, clock, queue, DSP and event-driven WASAPI shared and exclusive output. Python, in
the media host, owns library and queue policy, settings and commands; it never feeds audio buffers. No second DSP engine
for the Visualizer, and the analysis tap never holds playback back.
- [~] **Output modes** (built [in the core](06_Audio_Core_Design.md#11-both-systems); shared mode seen on a real device;
  open: exclusive mode there and the readout per device): WASAPI shared and **exclusive** (bit-perfect target in
  compatible bypass, event-driven), selectable output device with hot-unplug recovery, sample rate follows the source in
  exclusive mode (44.1 / 48 / 88.2 / 96 / 176.4 / 192 kHz) and the device's mix format in shared mode; 16/24/32-bit and
  float; a measured latency readout per device. **Evidence:** compare native decoder PCM with the exact samples
  submitted to WASAPI in format-compatible, DSP-bypassed exclusive mode; require bit-exact internal PCM-path equality.
  Where hardware/driver permits, use a suitable digital-output capture to verify the external path. Ordinary WASAPI
  loopback captures shared-mode audio and cannot validate exclusive-mode output. Record supported and refused device
  formats. Linux output is shared only; exclusive is shown as unavailable there, never silently substituted.
- [~] **Gapless playback** (built [in the core](06_Audio_Core_Design.md#from-one-track-to-the-next)): one song goes over
  into the next to the sample, at different rates too, with the encoders' delay and padding honoured; **fade** and
  **crossfade** (0-12 s, equal power) as alternatives; the next track is unpacked ahead. *Open, the host's:* a crossfade
  only between albums, and the recorded loopback of a known gapless album.
- [~] **Formats measured, not promised** (built [in the
  core](06_Audio_Core_Design.md#what-each-format-does-at-its-edges), measured against [other
  decoders](06_Audio_Core_Design.md#scope-and-status)): FLAC, MP3, AAC and HE-AAC, ALAC, Ogg Vorbis, Opus, WAV, AIFF,
  WavPack and Monkey's Audio; each with its length, seeks to the frame, rate and width. *Open:* the width of HE-AAC v2's
  stereo, which waits for a patent's end. DSD is not built and nothing asks for it.
- [~] **DSP chain** ([its order](06_Audio_Core_Design.md#the-path-of-a-sample)), **each bypassable and bit-transparent
  at neutral:** ReplayGain (track/album, pre-amp, clip prevention; tags read, never written on play), a parametric / 10-
  or 31-band graphic EQ with presets, a user-ordered insert slot, volume with a dither stage at the output bit depth,
  our own choice of high-quality resampler (measured by sweeps against SoXR-class quality, never FFmpeg's) only when the
  device cannot follow the source. **Evidence:** at neutral settings with matching formats the output is bit-identical
  to the decoder output on a device used alone (what passes full scale there is held, and that is all). On a shared one
  a loud song is [turned down for the moments](06_Audio_Core_Design.md#the-limiter) in which it passes full scale
  between two samples, and the state says so; each stage's cost is ≤ 2% of a core at 192 kHz. **Built `[~]`:**
  ReplayGain, resampler, volume and dither, and the [equalizer](06_Audio_Core_Design.md#the-equalizer), graphic and
  parametric in one; within that cost in stereo, eight channels that all have sound take 5.4 %. **Open:** the curves the
  user can choose from and keep, which are the host's, and the slot for effects of the user's own.
- [~] **Upmixing and downmixing (operator, 11 Nov 2026: "everything from upmixing, downmixing to replay gain,
  device select and so on, audio crossfade too"):** explicit channel-layout handling as a stage of the DSP chain:
  stereo to multichannel and multichannel to stereo with stated coefficients, selectable per output device, and
  bit-transparent when the source and device layouts match. The equalizer above is a first-class feature with
  presets and per-device memory, not only a stage in a list. What it consists of stands
  [below](#speakers-upmixing-and-headphones).
- [~] **Transport quality** (built [in the core](06_Audio_Core_Design.md#7-commands-and-state)): seeks right to the
  frame with a short fade, play, pause and stop fade in 30 ms, a device that changes keeps the place. *Open:* that
  fade's length as a setting (it is fixed), and what is the host's: the place after a restart, A-B repeat.
- [ ] **Adjustability exposed in the player's `Playback` and `Sound` tabs
  ([§14](Settings.md#14-the-smp-settings-tab-with-pills-operator-box-item-live-target)):** output device and mode,
  exclusive on/off, buffer size, sample-rate policy, bit depth, dither, resampler quality, ReplayGain mode, EQ, fades
  and crossfade, with tooltips carrying the explanations; every value a canonical default.
- [ ] **Beyond MusicBee where cheap** (in the core `[~]`: what the readout is made of, and the Visualizers' tap; the
  rest is the host's): per-device remembered settings; an audio-path readout ("FLAC 96 kHz 24-bit -> exclusive 96 kHz
  24-bit, bit-perfect") in the Media card and the SMP transport; loudness-aware crossfade; a visualizer analysis tap
  behind ReplayGain and equalizer, so the picture reacts to what is heard, and before the
  [speakers](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring), so no speaker setting changes it.
- [~] **Loudness for songs without tags ("normalize"):** the song's loudness and true peak are measured by our own code
  (EBU R128) in [one pass](06_Audio_Core_Design.md#measuring-a-song), kept in the library and used from then on as a
  ReplayGain tag would be. The queue knows the next song, so it is measured ahead of its turn; what a song chosen cold
  does stands there, too. One gain for the whole song, never one that moves with the music. **Built `[~]`:** the pass
  and what the core does with its numbers. **Open:** the library that keeps them and the queue that asks in time.
- [ ] **Gate:** step 3 cannot close without the native PCM-path null test (plus real-device output checks), gapless
  measurement, real codec matrix, calibrated audible timing and proof that audio continues through GUI/render teardown.
  Step 11 cannot close without the 30-minute underrun soak at every supported output mode and sample rate.

### Speakers, upmixing and headphones

Operator, 11 Nov: "everything from upmixing, downmixing"; 23 Dec: "different speaker arrangements, upmix to higher
speaker amounts and so on". Built in the core `[~]`: [one stage, behind the
ring](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring), with its figures, so no setting here changes a
picture. What each channel of a song in 5.1 becomes on other speakers was there before: its own speaker or the nearest
ones, 7.7 dB quieter on two so that nothing is cut off. What is remembered per device, and the page in Settings, are the
host's and still open.

- [~] **Which speakers there are:** read from the device, and set by hand where the device says it wrongly: headphones,
  stereo, 2.1, four, 5.1, 7.1, and any single one can be missing.
- [~] **Upmixing, off by default.** Two ways to choose from: *the same everywhere* (front pair repeated at the back and
  sides), and *surround* (the voice to the centre, the room to the back, from what both channels share and do not
  share). Taken down to stereo again, either gives the song it was made from. Nothing in it follows the loudness of
  the music. A song with speakers of its own is left alone.
- [~] **Per speaker:** level, distance (a delay, to parts of a frame) and whether it is there at all; below a chosen
  frequency the bass goes to the subwoofer, without one to the front pair. The Settings page must ask one thing in plain
  words: whether an amplifier makes the subwoofer's channel 10 dB louder, as those for films do.
- [~] **Small ones:** left and right balance, swapped sides, everything in mono (for one ear), and for headphones a
  little of each side on the other one (crossfeed), all off by default.
- [~] **Night Mode** (loud places down, quiet ones up), off by default and behind the Visualizers' tap: the picture
  keeps the music's own dynamics. Built in the core, planned from the whole song before it is heard
  ([how](06_Audio_Core_Design.md#night-mode)). The operator heard the one before it (27 Dec), not yet this one.
- [~] Each is neutral to the last bit when it is off, warms up as the page on [the filters'
  memory](06_Audio_Core_Design.md#13-the-resampler-and-the-filters-memory) says, and has one row in Settings.
- [ ] **Vocal Boost, small, off by default** (operator, 26 Dec: "A small boost will be interesting if it is reliable";
  no AI model). First a trial, then the decision to build.
  - *What studies say:* listeners like the voice [about 3 to 6 dB
    louder](https://journals.sagepub.com/doi/full/10.1177/20592043221142712) than pop songs have it (2022, three online
    tests, not everyone alike). For films, raising only the middle of a stereo sound by 3.8 dB [was judged better in
    sound than the original](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2015/papers/1570096395.pdf) by 13
    listeners (2015, no training of any kind). Music was not tested there.
  - *How:* surround already finds what both channels share, frequency by frequency. The boost lifts that share in the
    voice's range only, by **one amount for the whole song, settled before it plays** (operator, 27 Dec: prepared
    beforehand or static, because "Dynamics ALWAYS fail in music"). How far a song's voice stands out already is part of
    what is measured of it once and kept in the library; a song nobody has measured gets the usual amount. It follows no
    loudness, stands behind the Visualizers' tap, and changes nothing at 0.
  - *Where it must miss:* a mono song has no middle, there it can only be a gentle lift of the voice's range; a voice
    spread wide gets little; a guitar, a snare or a synth in the middle rises with it.
  - *Trial:* on stereo songs of unlike kinds, how much the voice gains against the rest, how much a wrong instrument
    does, and what is added to the sound. The recorded songs here are mono, so others are needed, some with the voice as
    a track of its own, which measures it without a guess. Nothing waits for the operator's ear (28 Dec): the lead
    settles the strength from those numbers, and the operator turns it on when they like.
  - *Begun 27 Dec by the lead, four of the operator's songs, 24 s of each song's fullest part:* 4 dB on what
    `surround` finds to be shared, against 4 dB on all that left and right have in common. The middle in the voice's
    range is 15 to 26 % of the whole there. At equal loudness the first gives it 2.1 to 2.9 dB and takes 1.1 to 1.9 dB
    from everything else; the second gives 1.2 to 2.4 and takes 1.6 to 2.8, because it raises more that is no voice, and
    it narrows the song more. So `surround`'s way is the better one by the numbers. How much of the middle is the voice
    they cannot say: the operator's library has no song that is also there without its voice. The files wait for their
    ear in `.artifacts/evidence/media/vocal_boost/20261227_trial/`.
