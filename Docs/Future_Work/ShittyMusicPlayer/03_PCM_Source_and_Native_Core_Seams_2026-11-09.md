<a id="smp--existing-p2-worker-and-future-p3-native-core-integration-seams"></a>

# 03 · MC native media core, M3 playback, analysis and the native renderer

## Summary

The design chapter for SMP's native media core (built headless first, admitted 23 December 2026), M3 playback, PCM
analysis for the Visualizer and the native renderer seams. It says what is ours and what FFmpeg may do. It records what
already exists and must stay independent, the core's build-and-falsify steps, output and device handling, the plan's
acceptance insertions and an audio quality target. Nothing of it reaches a Screensaver or Dashboard build before the SMP
gate opens.

## Index

- [Scope and status](#scope-and-status)
- [1. What already exists, and what must stay independent](#1-what-already-exists-and-what-must-stay-independent)
- [MC · Native media core, built first (operator, 13 Dec 2026)](#mc--native-media-core-built-first-operator-13-dec-2026)
  - [Who does what: ours, and the guest](#who-does-what-ours-and-the-guest)
  - [Build and falsify one slice at a time](#build-and-falsify-one-slice-at-a-time)
  - [Output-device hotplug](#output-device-hotplug)
- [2. PCM analysis source seam (admit and implement with SMP
  M3)](#2-pcm-analysis-source-seam-admit-and-implement-with-smp-m3)
- [3. Playback output is a separate responsibility](#3-playback-output-is-a-separate-responsibility)
  - [Plan 02 §4 · Playback after Library and Playlist
    acceptance](#plan-02-4--playback-after-library-and-playlist-acceptance)
  - [4.1 Service/queue contracts](#41-servicequeue-contracts)
- [4. Native core and compositor seam](#4-native-core-and-compositor-seam)
- [5. Milestone/acceptance insertion into plan 02](#5-milestoneacceptance-insertion-into-plan-02)
  - [Prove output without relying on listening](#prove-output-without-relying-on-listening)
- [13. Audio quality: on par with or beyond MusicBee](#13-audio-quality-on-par-with-or-beyond-musicbee)
  - [Speakers, upmixing and headphones](#speakers-upmixing-and-headphones)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Steps 0 to 4 admitted

The filename and dates preserve earlier links. The [order and the operator's
decisions](02_ShittyMusicPlayer_Implementation_Plan.md#decided-by-the-operator-23-december-2026) are in 02. The operator
chose C++ audio from the first audible slice on 16 November 2026, and on 13 December placed the core first so nothing is
ported later. Qt Multimedia period-size or metadata experiments elsewhere are historical research. No player dependency
follows from them.

## 1. What already exists, and what must stay independent

| Present code, inspected at `c974e06d8` | Limit of the evidence |
| --- | --- |
| `core/media/audio_shared_source.py::SharedCoreAudioSource` relays endpoint state, volume and mute through a shared session. | A volume event contains no decoded samples. It selects neither stream nor output clock. |
| `core/visualizer_engine/engine_worker.py::EngineSession` drives one worker lane through `widgets/spotify_visualizer/beat_engine.py` and `audio_worker.py`. Production capture uses `utils/audio_capture.py`. | Windows system loopback can include other applications. A selected external Media provider does not isolate that application's samples. |
| `recorded_capture.py::RecordedCaptureBackend` and `PacedPcmSource` exercise PCM in the worker. Since 24 Dec `SpotifyVisualizerAudioWorker.set_sound_source` changes the source also while it runs, and the player's ring is one of them. | [Built](06_Audio_Core_Design.md#what-the-visualizers-hear) `[~]`. Nothing in a product offers the player's sound yet, and nobody has compared it with an ear. |
| `widgets/spotify_visualizer/bar_computation.py` maps bars to fixed FFT bins and transforms the newest 2048 samples, whatever the rate. Its gains are tuned to loopback peaks of 0.14 to 0.30, after volume (read 22 Dec). | A source with another sample rate or level changes every mode's reaction. Decoded music peaks near 1.0. So the ring's reader hands over 48 kHz at one fixed level, where 60 songs peak as the ten recordings do ([figures](06_Audio_Core_Design.md#what-the-visualizers-hear)). |
| `core/application_services.py` provides generation-fenced leases. `core/visualizer_engine/packet_mailbox.py` carries Visualizer frame publications to the native reader. | An empty service catalogue supplies no player. Reusing a frame mailbox as the audio output queue would couple playback to rendering. |

Recheck these paths at admission with [P2–P4](Reentry.md). Do not widen the frame ABI now. At M3 identify
the exact consumer for any extra source identity or timing field before changing a versioned protocol.

<a id="mc-native-media-core"></a>

## MC · Native media core, built first (operator, 13 Dec 2026)

Operator: a native C++ audio core "to avoid thread contention, relying on python and so on like we do for
Vulkan/OpenGL", placed first "so we don't waste time porting it". MC sits between M0 and M1 in [plan
02](02_ShittyMusicPlayer_Implementation_Plan.md). It is headless: harnesses prove it, and no UI, Settings or Visualizer
consumes it before its milestone. Every audio, probe and analysis primitive the library and player need is native from
its first line, so M2 and M3 integrate it rather than port to it.

**MC | Headless native media core**

- [ ] **Module.** `_srpss_audio_core`, an extension of its own with its own ABI version, built by the GitHub native
  route like `_srpss_native_core` and sharing its build, trace and teardown conventions (§4), never its threads, device
  or failure domain. It loads lazily, on first use by an activated SMP feature; a dormant profile never imports it
  ([§0A.5](Verification.md#0a5-dormancy-nothing-costs-anything-when-smp-is-off)).
- [ ] **Scope.**
  - Shared event-driven WASAPI output with underrun counters (slice 1 below).
  - The decoders (slice 2).
  - The media probe: tags, duration, embedded art and technical format. M2's scanner reads through it, and no Python
    tag parser exists ([Library §5.2](Library.md#52-artwork-and-metadata)).
  - An audio-packet hash: the content identity M2 and M4 use to follow a moved, renamed or retagged file. Hash, loudness
    and peaks are taken in [one pass](06_Audio_Core_Design.md#measuring-a-song) over a song that is about to be played,
    never by one that reads the whole library ([drives](Verification.md#0a5a-the-operators-sound-and-drives)).
  - EBU R128 loudness per track and album, from which §13's ReplayGain is computed for untagged files.
  - Seek-bar waveform peaks and artwork thumbnail decode, off every GUI thread.
  - The analysis tap's producer: a non-blocking shared-memory ring with one writer and several readers (every client's
    Visualizer worker reads the same music, [Reentry §2A](Reentry.md#2a-one-player-per-user-session)), proven at MC with
    test readers. M3 connects it to the existing Visualizer worker through §2's source transaction; MC changes no
    reactivity.
  - Linux: shared output through the PulseAudio client library, which PipeWire serves too, behind the same output
    seam (operator, 23 Dec). Exclusive mode is shown as unavailable on Linux.
- [ ] **Threads.** The render thread registers with MMCSS "Pro Audio". PCM moves through preallocated lock-free SPSC
  rings. State reaches Python through an OS event wrapped in `QWinEventNotifier` (Linux: `QSocketNotifier` on an
  eventfd); the latest value wins, and no `QTimer` polls.
- [ ] **Not admitted:** moving the saver's system loopback capture onto this core. Reactivity is closed; that would need
  byte-identical replay proof and the operator's yes.
- [ ] **Gate MC:** the [MC rows](Verification.md#11-automated-testverification-matrix-names-below-are-planned) pass
  headless: a stalled GUI never causes an underrun and a stalled decoder's are counted, probe and hash agree with
  references, R128 matches the EBU test signals, a stalled ring reader never blocks the render thread, and no Python
  runs on any audio thread.

**M3 | Independent PlaybackService + Queue + decoded-PCM Visualizer adapter**

- [ ] The MC core integrated as the player engine through measured M3 slices (gapless queue -> exclusive output -> DSP
      -> calibrated analysis tap, on MC's shared output and decoder); ordered queue,
      seek/device/repeat/shuffle, latest-source freshness and exactly-once retirement. Library/playlist actions now
      play/queue through one `PlaybackService`, with no Qt Multimedia player in any phase.
- [ ] Native callback isolation proven (no Python/GIL, Qt, QRhi or decoder dependency while servicing a hardware
      buffer); real-device underrun counters, source-format and exclusive-mode rejection/recovery evidence. No second
      visualizer DSP or SMP-specific rendering engine.
- [ ] Player continues through pane close, retained Settings and display teardown/recreation, EB mode switching and
      source/monitor routing. External WASAPI unaffected.
- [ ] **Gate M3:** real local codecs/seek and source timing measured; no double DSP, playback restart, orphan
      worker/device or stale callback.

### Who does what: ours, and the guest

Operator, 23 Dec 2026: "If one day we are at 90% and you say a barrier exists because of FFMPEG (like it did with
Python, Pyside6 and QT6 in visuals) I'll be pretty niffed." And on unpacking files ourselves: open source "that has the
research done but make our own". Later that day: "could we not use FFMpeg as a matching bar for known formats and cover
parity that way if it should be byte identical? Would this still not let us work around AAC?" So nothing the product
stands on belongs to FFmpeg, AAC included, and FFmpeg's place is in the tests.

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
| HE-AAC (v1 and v2) | own, as the last format; refused with a reason until then ([report and plan](06_Audio_Core_Design.md#he-aac-report-and-plan)) | ours; rules and tables from libxaac (Apache-2.0), 3GPP's code stays closed | 27 Dec, the patents too |
| WMA | none: dropped by the operator, refused with a reason | - | 23 Dec |

Built `[~]`: all of them but HE-AAC. What is left of a format's rarer kinds and is refused stands [on page
06](06_Audio_Core_Design.md#what-each-format-does-at-its-edges).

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
  through the audio core ([step 2b](02_ShittyMusicPlayer_Implementation_Plan.md#ffmpeg-leaves-srpss)).
- **Lossless formats have one right answer:** every sample equals the reference. Lossy ones are compared with the
  format's own reference decoder and with FFmpeg, within a stated bound.
- **What no decoder can open:** songs from Spotify and other protected services. They stay with the thin client and the
  system's sound.

**More for the Visualizers than any capture can give.** The core has unpacked the next seconds before they are heard.
The ring therefore carries, from its first version: every channel, the stream's rate and layout, the sound before the
player's volume, the moment each block is heard, and a lead over the sound. Step 4 first proves the same reaction as
today through the existing worker. What the lead and a song's known loudness can add (a hit drawn at the moment it is
heard, one fixed scale for a whole song with nothing adaptive) is a step of its own after that, because it changes
reactivity and needs the operator's word. By then the analysis itself, today a Python worker, is the next thing that
costs; the ring's layout must let a native reader replace it without a change.

### Build and falsify one slice at a time

1. **Shared output.** Feed known native WAV/PCM through the eventual scheduler to event-driven shared WASAPI.
   Test negotiated format, monotonic submitted frames and observable starvation. Stall decoder and GUI
   separately. A slow GUI must leave hardware delivery intact. Count underruns even if silence is submitted.
2. **Decoders.** The open decoders first, our own AAC last ([who does what](#who-does-what-ours-and-the-guest)), on
   the decode workers. Compare length, padding, seeks, truncated media
   and unsupported-format refusal to legal reference fixtures. Preserve the existing queue on failure.
3. **Queue.** Schedule two adjacent tracks with distinct markers. Check exact join, next-track cancellation,
   double command delivery, stale completion after seek, repeat/shuffle and independent playlist revisions.
4. **Exclusive device.** Test supported and refused rates, device removal during a pending seek, reopen and
   terminal close. Record requested versus actual format and never silently change output mode.
5. **DSP.** Use the §13 order and per-device state. Compare matched-format neutral output bit for bit.
   Exercise channel mapping, clipping and fades separately. In conversion cases compare to the expected
   converted signal. Explain every quantisation change before reporting transparency.
6. **Analysis.** Tap the resulting post-DSP stream once. Prove the source transaction below, calibration and
   [production response](../../Guides/Native_Parity_And_Timing_Proof.md). Killing or parking a consumer must
   drop analysis work without blocking delivery. No second FFT. Slices 1 and 2 belong to MC, 3 to 6 to M3.

### Output-device hotplug

- [ ] Remove the selected endpoint in shared and exclusive playback, including while paused and with the
  Visualizer parked. Fence late callbacks and device handles, preserve queue and intended position, and show
  the actual stopped or retry state. Check explicit reselect, same-device return and default-device change.
  Verify one active delivery path, no duplicate seek, remeasured latency and no unintended volume/mute write.
  A successful loopback capture reopen alone says nothing about recovery of an output device.

## 2. PCM analysis source seam (admit and implement with SMP M3)

**Built 24 December 2026** `[~]`: [what the Visualizers hear](06_Audio_Core_Design.md#what-the-visualizers-hear) has the
seam, the source, the change and the figures. Of the points below it settles the source, one at a time, the change as
one step, the time against what is heard, and the proof that the reaction is today's. Open are who tells the Visualizers
that the player plays (the music's own process, step 5) and everything that needs a real device.

- [ ] Define one `AudioAnalysisSource`/source descriptor at the existing capture/BeatEngine input boundary, with
      identity `(source_kind, source_generation, stream_identity)`, PCM format, timestamp domain, discontinuity/seek
      marker, playback/ramp state and monotonic sample position. Distinguish `external_system_loopback` from
      `internal_smp_decoded_pcm`; avoid metadata-only or arbitrary-payload selectors.
- [ ] One analysis source is selected at a time. SMP feeds its **already decoded** PCM directly to the Visualizer worker
      via a bounded newest-valid handoff; do not loop back SMP's speaker output and do not create a second
      FFT/BeatEngine/clock. External Media/Spotify remains independently selectable and can continue to use the existing
      loopback path.
- [ ] A change of source, player device, track or PCM generation is a **sequenced source transaction** at an engine
      boundary, not a new unsynchronised factory swap in an active audio capture lane. Stop/drain the old source, fence
      its callbacks and in-flight samples, reset the right floor/ramp/freshness state once and activate the new
      generation without stale frames crossing. Preserve modes/presets and authoring controls.
- [ ] The analysis worker and visual renderer must be able to park/retire independently of the player. Turning the
      Visualizer off cannot terminate a playing SMP track; opening Settings or moving/pop-out Visualizer cannot rewind
      or restart playback.
- [ ] Timestamp decoded PCM against **audible output**, not merely decode completion. Calibrate output latency and
      seek/discontinuity for visual accuracy. Maintain deterministic recorded-PCM parity with loopback where equivalent
      and a genuine audible-device check when an output backend exists.
- [ ] Maintain no per-frame Python GUI bridge, no second per-song FFT, no unbounded PCM buffering, no environment-flag
      selector and no duplicate app output capture. Cross-process message protocol must be CPython/OS-validated and not
      introduce descriptor leaks.

**Proposed transaction to test.** Separate reliable ordered control from lossy analysis data. Record
source generation, stream identity, command sequence and sample frame in the trace. Keep the output
device timeline independent of track-local position, especially across crossfade and seek.

- [ ] Exercise a change while old work is in flight. Fence the old generation at the handoff, settle
  old capture, reject late samples and completions, rebase once at the new device/sample boundary and
  publish readiness only after a fresh valid block. A failed open yields a visible failed or retryable
  state. Never silently combine capture and the internal tap.
- [ ] Compare identical test PCM via recorded and internal paths with matched timing. Inject stale blocks,
  missing discontinuity, delayed reader, overrun, pause, track change, seek and device reset. Check one
  current generation, bounded backlog, no DSP work twice and no descriptor leak across process retirement.
- [ ] At M3 select the analysis source explicitly. At [M5](Media.md) exercise every supported combination
  of Media target and analysis source. Label system loopback accurately. Do not claim per-app isolation
  or assume the internal service owns an external player's volume.

## 3. Playback output is a separate responsibility

The following sections retain plan 02's service and quality numbers. The audio engine owns output
even when the Visualizer is parked or absent. The renderer owns only presentation.

<a id="4-playback-phase-only-after-libraryplaylist-model-acceptance"></a>
### Plan 02 §4 · Playback after Library and Playlist acceptance

### 4.1 Service/queue contracts

**Native-first output decision:** SMP does not construct a `QMediaPlayer`, `QAudioOutput`, `QAudioSink` or
`QAudioBufferOutput` playback pipeline, even provisionally. The first audible slice (MC's slice 1) uses a native C++
engine and Windows WASAPI event-driven output, with buffer period, sample format and device latency negotiated and
measured on real hardware. Qt Quick/PySide6 remains the UI and application-service control layer, not the audio clock or
buffer delivery mechanism. See the [analysis transaction](#2-pcm-analysis-source-seam-admit-and-implement-with-smp-m3)
above.

Define small interfaces first (illustrative, not new business superclasses): `PlaybackService` (output, commands, state
and exactly-once retirement), `QueueController` (ordered track references, shuffle/repeat/history), `LibraryRepository`
(read-only queries/transactions), `AudioAnalysisSource` (timestamped decoded PCM adapter), `PlaybackStateSnapshot`
(immutable revision, track identity, provider, position, playing, audio generation). Clear player lifecycle is distinct
from window and display lifetime.

- [ ] Begin with local file play/pause/stop/seek/volume, one player-owned stream, one queue and one persisted player
      state (`PlaybackService`'s own record beside the library database, never a setting:
      [§0A.4](Reentry.md#0a4-ssot-owners)). If media missing/unsupported, fail action with visible reason while
      preserving queue and library.
- [ ] **One permanent native audio path, no throwaway Qt prototype:** MC brings up native WAV/PCM to event-driven WASAPI
      shared playback and decoding compiled into it; M3 adds gapless queue scheduling, exclusive output, DSP and
      the Visualizer PCM tap as successive vertical slices. Every slice extends the same shipped-intent engine; probes
      verify that engine rather than creating a parallel player.
- [ ] **Decoding sits behind one interface** ([who does what](#who-does-what-ours-and-the-guest)), called directly from
      C++ decode workers. No Python `subprocess` player, Python-side PCM pump or Qt Multimedia decoder in the critical
      path, and no FFmpeg in any product ([step 2b](02_ShittyMusicPlayer_Implementation_Plan.md#ffmpeg-leaves-srpss)).
- [ ] **Real-time boundary:** the native engine owns the audio device clock, sample-frame positions,
      bounded/preallocated PCM queues, prebuffered next-track data and native DSP scheduling. The WASAPI render service
      must never acquire the GIL, call Qt/Quick, wait for the decoder/Visualizer, perform file or network I/O,
      dynamically allocate in steady state or take a potentially blocking lock. Control/state messages are sparse,
      versioned/generation-fenced transactions; publish underruns and device timing as diagnostics.
- [ ] **Native output:** implement event-driven WASAPI shared and exclusive backends with format/device negotiation,
      output buffer accounting, hot-unplug/reopen recovery and an explicit bit-transparent bypass route. The player
      persists through all UI/display/QRhi lifecycle changes. The output seam stays narrow enough for the Linux backend,
      so Linux adds no second audio engine.
- [ ] **Actual codec evidence:** run `tools/music_backend_native_smoke.py` on legal MP3, FLAC, Ogg/Vorbis, Opus, WAV and
      AAC fixtures for decode, audible play, seek, rate, duration, repeat, gapless and device behaviour. Declare
      unsupported formats honestly. No production acceptance based solely on mock PCM or an isolated codec benchmark.
- [ ] Decoded PCM is captured **once** and timestamped at the media owner boundary, not by a second WASAPI loopback of
      SMP playback. Calibrate decoder buffer timestamps to audible output with device latency measurements; a PCM signal
      being emitted is not proof speaker sound played then.
- [ ] Feed the **existing** BeatEngine/analysis worker via a single selected source descriptor and its one-in-flight +
      newest-pending rule. Preserve floor/ramp, freshness, pauses, silence and all mode numerical reactivity. Avoid a
      new per-song FFT or visualizer-specific gain overlay.
- [ ] Stream/player device switching is an explicit, retryable service transaction. Preserve queue and intended playback
      position when possible, but do not promise sample-exact continuation if the backend cannot guarantee it.
- [ ] Define service lifetime above the Dashboard display graph, with an app-level owner and explicit shutdown path.
      Opening Settings pauses the Visualizer and nothing else of the player's (operator, 7 Nov and 25 Dec): playback,
      queue and Media go on ([lifecycle contracts](Verification.md#0a6-lifecycle-contracts)). Should displays have to be
      rebuilt, the player plays through that too. Do not hold a retired QML model or generation-owned signal/worker as a
      surrogate player owner.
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
      the SMP pop-out must never retire application-owned playback.

## 5. Milestone/acceptance insertion into plan 02

[Dashboard takeover](Media.md) and [desktop rehosting](Hosts.md) reuse the same Visualizer.
At M8 test [Settings](Settings.md) park and resume. At M9 repeat with installed libraries and actual devices.

### Prove output without relying on listening

The 9 December operator direction requires measurement. The planned `tools/music_backend_native_smoke.py`
must report device, driver, negotiated route, sample counters, capture point and uncertainty for each take.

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

**The bar since 23 Dec 2026: far beyond MusicBee,** in control, output and quality, with the Visualizers as what nobody
else has. Everything below is the least, not the goal.

Operator: "aim for quality, compatible and adjustable audio as on par or beyond with apps like Music Bee as possible. Do
not shy away from custom work when it will improve quality/performance/ux." The bar is measured, not promised.
**Implementation choice is settled before M3:** build one native C++ SMP audio engine directly, first and headless at
[MC](#mc-native-media-core), not a Qt Multimedia test player followed by migration. Small open decoders behind our own
interface unpack the files; SMP owns native PCM buffering, sample-clock/queue scheduling, DSP and event-driven WASAPI
shared/exclusive output. The existing `utils/audio_capture.py` handles *capture*, not audio output, and its
device/format negotiation is only reference evidence. Learn from SRPSS's QRhi Native Core: reuse proven C++ extension
packaging, ownership, telemetry, teardown and performance-testing patterns, but keep audio threads, clock, lifecycle and
recovery independent of GPU resources or GUI/display generations. Python owns library/queue policy, settings and
commands; it never feeds individual audio buffers or runs the real-time callback. No second DSP engine for the
Visualizer: the bounded post-DSP PCM analysis tap feeds its existing worker and is never allowed to backpressure
playback. Native implementation is incremental, but every increment is the final architecture.

- [ ] **Output modes:** WASAPI shared and **exclusive** (bit-perfect target in compatible bypass, event-driven),
  selectable output device with hot-unplug recovery, sample rate follows the source in exclusive mode (44.1 / 48 / 88.2
  / 96 / 176.4 / 192 kHz) and the device's mix format in shared mode; 16/24/32-bit and float; a measured latency readout
  per device. **Evidence:** compare native decoder PCM with the exact samples submitted to WASAPI in format-compatible,
  DSP-bypassed exclusive mode; require bit-exact internal PCM-path equality. Where hardware/driver permits, use a
  suitable digital-output capture to verify the external path. Ordinary WASAPI loopback captures shared-mode audio and
  cannot validate exclusive-mode output. Record supported and refused device formats. Linux output is shared only;
  exclusive is shown as unavailable there, never silently substituted.
- [ ] **Gapless playback** across tracks of the same stream format (0 ms gap, measured on a recorded loopback of a
  known gapless album), with LAME/iTunes encoder delay and padding honoured for MP3/AAC; **crossfade** (0-12 s,
  equal-power, optional auto-only-between-albums) as an alternative; pre-buffered next track.
- [ ] **Formats measured, not promised:** FLAC, MP3, AAC/M4A/ALAC, Ogg Vorbis, Opus, WAV/AIFF, WavPack, APE
  (optional), DSD (optional, PCM conversion). Each format's load, seek accuracy (≤ 1 frame), duration, sample rate,
  bit depth and gapless behaviour recorded in a matrix from legally available fixtures; unverified ones are shown as
  unsupported in the UI.
- [~] **DSP chain, in this order, each bypassable and bit-transparent at neutral:** ReplayGain (track/album, pre-amp,
  clip prevention; tags read, never written on play), a parametric / 10- or 31-band graphic EQ with presets, a
  user-ordered insert slot, volume with a dither stage at the output bit depth, our own choice of high-quality resampler
  (measured by sweeps against SoXR-class quality, never FFmpeg's) only when the device cannot follow the source.
  **Evidence:** at neutral settings with matching formats the output is bit-identical to the decoder output; each
  stage's cost is ≤ 2% of a core at 192 kHz. **Built `[~]`:** ReplayGain, resampler, volume and dither, and the
  [equalizer](06_Audio_Core_Design.md#the-equalizer), graphic and parametric in one; within that cost in stereo, eight
  channels that all have sound take 5.4 %. **Open:** the curves the user can choose from and keep, which are the host's,
  and the slot for effects of the user's own.
- [~] **Upmixing and downmixing (operator, 11 Nov 2026: "everything from upmixing, downmixing to replay gain,
  device select and so on, audio crossfade too"):** explicit channel-layout handling as a stage of the DSP chain:
  stereo to multichannel and multichannel to stereo with stated coefficients, selectable per output device, and
  bit-transparent when the source and device layouts match. The equalizer above is a first-class feature with
  presets and per-device memory, not only a stage in a list. What it consists of stands
  [below](#speakers-upmixing-and-headphones).
- [ ] **Transport quality:** sample-accurate seek with a short fade to avoid clicks, play/pause fades (configurable
  0-500 ms), stop fades, no pops on device switch, resume-at-position after restart, A-B repeat optional.
- [ ] **Adjustability exposed in the SMP Settings tab (§14) Playback and Audio pills:** output device and mode,
  exclusive on/off, buffer size, sample-rate policy, bit depth, dither, resampler quality, ReplayGain mode, EQ, fades
  and crossfade, with tooltips carrying the explanations; every value a canonical default.
- [ ] **Beyond MusicBee where cheap:** per-device remembered settings; an audio-path readout ("FLAC 96 kHz 24-bit ->
  exclusive 96 kHz 24-bit, bit-perfect") in the Media card and the SMP transport; loudness-aware crossfade; a
  visualizer analysis tap behind ReplayGain and equalizer, so the picture reacts to what is heard, and before the
  [speakers](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring), so no speaker setting changes it.
- [~] **Loudness for songs without tags ("normalize"):** the song's loudness and true peak are measured by our own code
  (EBU R128) in [one pass](06_Audio_Core_Design.md#measuring-a-song), kept in the library and used from then on as a
  ReplayGain tag would be. The queue knows the next song, so it is measured ahead of its turn; what a song chosen cold
  does stands there, too. One gain for the whole song, never one that moves with the music. **Built `[~]`:** the pass
  and what the core does with its numbers. **Open:** the library that keeps them and the queue that asks in time.
- [ ] **Gate:** M3 cannot close without the native PCM-path null test (plus real-device output checks), gapless
  measurement, real codec matrix, calibrated audible timing and proof that audio continues through GUI/render teardown.
  M9 cannot close without the 30-minute underrun soak at every supported output mode and sample rate.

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
  ([how](06_Audio_Core_Design.md#night-mode)), and not listened to yet.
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
    does, and what is added to the sound. The recorded songs here are mono, so others are needed, some with the voice
    as a track of its own, which measures it without a guess. Heard by the operator before it is built.
  - *Begun 27 Dec by the lead, four of the operator's songs, 24 s of each song's fullest part:* 4 dB on what
    `surround` finds to be shared, against 4 dB on all that left and right have in common. The middle in the voice's
    range is 15 to 26 % of the whole there. At equal loudness the first gives it 2.1 to 2.9 dB and takes 1.1 to 1.9 dB
    from everything else; the second gives 1.2 to 2.4 and takes 1.6 to 2.8, because it raises more that is no voice, and
    it narrows the song more. So `surround`'s way is the better one by the numbers. How much of the middle is the voice
    they cannot say: the operator's library has no song that is also there without its voice. The files wait for their
    ear in `.artifacts/evidence/media/vocal_boost/20261227_trial/`.
