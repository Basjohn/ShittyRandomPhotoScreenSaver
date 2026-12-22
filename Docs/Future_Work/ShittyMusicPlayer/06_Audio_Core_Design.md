# 06 · The audio core's design

## Summary

The settled design of `_srpss_audio_core`, the player's own C++ audio engine (step 0, 23 December 2026). It answers the
twelve points of the [audit](../../Audits/SMP_Plan_Audit_2026-12-22.md#the-native-media-core-settle-first-or-let-wait),
each with its reason and the later wish it keeps open, and names the walls that could still stand. One idea carries it:
**the finished sound is mixed about half a second before it is heard.** That gives the Visualizers their lead, makes
every seek, join and equalizer change the same operation, and leaves the thread that feeds the device almost nothing to
do.

## Index

- [Scope and status](#scope-and-status)
- [The path of a sample](#the-path-of-a-sample)
- [1. The core and the media host](#1-the-core-and-the-media-host)
- [2. The decoder interface](#2-the-decoder-interface)
- [3. Sample formats](#3-sample-formats)
- [4. Three clocks](#4-three-clocks)
- [5. The ring for the Visualizers](#5-the-ring-for-the-visualizers)
- [6. Threads](#6-threads)
- [7. Commands and state](#7-commands-and-state)
- [8. Device changes](#8-device-changes)
- [9. Failures](#9-failures)
- [10. Versions](#10-versions)
- [11. Both systems](#11-both-systems)
- [12. Proof and licences](#12-proof-and-licences)
- [Where a wall could still stand](#where-a-wall-could-still-stand)
- [Owed on a real device](#owed-on-a-real-device)

## Scope and status

[02 · Decisions and order](02_ShittyMusicPlayer_Implementation_Plan.md) · [03 · Who does
what](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#who-does-what-ours-and-the-guest) · [Proof and
budgets](Verification.md)

This page owns the core's shape. Chapter 03 owns what it must be able to do, `Verification.md` the budgets and the rules
for sound and drives. Nothing here is a setting or a screen. `[~]` until the lead has answered.

## The path of a sample

```text
file -> reader -> decoder -> deck ------------> mixer ----------------> take -> render thread -> output
        256 KB    the file's  4 s of samples    resample, ReplayGain,    0.5 s   play/pause fade,  WASAPI, Pulse
        pieces    own format  in that format    join, equalizer          ahead   volume, dither    or memory
                                                     |
                                                     +-> ring (shared memory) -> any number of Visualizer readers
```

- **Deck:** one opened track and the samples unpacked from it. Two in normal playing: the current and the next.
- **Take:** the finished sound in float64, about half a second ahead of the ear. When the future changes, the mixer
  prepares a second take and the render thread changes over at a frame named in advance.

## 1. The core and the media host

- **The core is a library without a process of its own.** It is loaded by the media host, and by tests. It knows files,
  samples, devices and time. It does not know playlists, settings, the library, the pipe or Qt.
- **The media host** (step 5: Python with QtCore, one per user session) owns the queue, the saved state, the media keys
  and the pipe. Only it opens a device. The Screensaver, the Dashboard and the player's window never load the core.
- **An engine is an object, never a global.** A process may hold several.
- **Its one Python importer is `smp/audio/`.** `smp/` is a package of its own, outside every folder the product builds
  pack, and asks the gate (`core/smp.py::is_smp_enabled()`) before it loads anything.
- *Why:* a crash, an update or a mode switch of a window never touches the music, and there is one line to guard.
- *Keeps open:* a second output for another room or for listening ahead on headphones (a second engine), and converting
  files (an engine on a clock that runs as fast as it can).

## 2. The decoder interface

One small C++ interface, one folder per format, `native/audio/src/decoders/<format>/`:

| Call | Contract |
| --- | --- |
| `open(reader)` | Reads the header only. Gives the format, the length in frames (or "unknown") and what it knows of delay and padding, or a reason |
| `read(block)` | The next samples in the file's own format, already without encoder delay and padding. May say "the format changes here" |
| `seek(frame)` | The next `read` starts with exactly this frame of the finished sound. Never "near it" |
| `close` | Destruction. Always possible, also after an error |

- **Files are read by one reader of ours,** not by the libraries: pieces of 256 KB, up to 32 MB of the packed file
  ahead. Most songs are read once, in one go, and then play from memory, so a disk can sleep. The next track is opened
  30 s before it is due.
- **Reasons, not library errors:** not this format, not supported, damaged, cut short, cannot be read. Each with one
  plain sentence. No library's type, header or number leaves its folder; a test refuses their headers elsewhere.
- **A track is a file and a range in it,** so an album in one file with a cue sheet is ordinary.
- *Why:* seeking and joins exact to the sample are ours to guarantee, and the format list can change one line at a time.
- *Keeps open:* radio and network files (a reader with no known length), more formats, moving a decoder we do not trust
  into a process of its own (the interface carries only plain data).

## 3. Sample formats

- **A deck keeps the file's own samples:** 16 bit, 24 and 32 bit (both held in 32), float32 or float64.
- **From the mixer on everything is float64.** It holds every 8 to 32 bit integer and every float32 exactly, so there is
  no separate "bit-perfect" path to keep true: with nothing switched on, the numbers that come out are the numbers that
  went in, and a test compares them bit for bit.
- **A stage that is neutral is not run.** Dither is added only when something was changed or bits are lost, and only at
  the very end, at the output's depth. The processor's "treat tiny numbers as zero" mode stays off: it changes bits.
- **The format description** is one record, used for files, engine, outputs and ring: rate (up to 768 kHz), channels (up
  to 32), layout (the Windows speaker mask, or "no layout"), kind of number, bits that count, bits it is stored in, and
  one mark: *must not be altered*.
- **Channel order is always the Windows order.** Each decoder's folder turns its format's own order into it.
- *Why:* one path is simpler than two and cannot drift apart. Float32 would fail on 32 bit files (audit F11).
- *Keeps open:* upmixing and downmixing (a stage between two layouts), DSD and digital passthrough to a receiver (the
  "must not be altered" mark switches every stage off).

## 4. Three clocks

| Clock | Counts | Changed by |
| --- | --- | --- |
| **Track position** | frames of one track, at the file's rate | seeks, joins, playing speed |
| **Stream position** | frames given to the output since it was opened, at the output's rate | nothing. Only a newly opened output starts a new stream, with a new number |
| **Heard time** | the moment a stream position reaches the ear | the device, measured |

- **The render thread writes one clock record** with every period: this stream position is heard at this time, at this
  measured rate, running or stopped. Everyone computes from it. Nobody asks for the position on a timer.
- **The time is the computer's own steady clock** (QPC; `CLOCK_MONOTONIC` on Linux). Python's `perf_counter` is the same
  clock, and the Visualizers' authored clock is `perf_counter`, so nothing has to be converted.
- **A short list of segments ties track to stream:** from this stream frame on, this track from this frame, at this
  ratio. A seek or a join adds a segment.
- **The device's reports are smoothed** by a small control loop, never by an average that lags, and never run backwards.
- *Why:* crossfades and seeks move the track and not the sound; with two numbers for one thing they would disagree.
- *Keeps open:* playing faster or slower at the same pitch (the ratio), lyrics to the word, a correction per device.

## 5. The ring for the Visualizers

Shared memory, one writer (the mixer), any number of readers. The layout is plain bytes with a version of its own, in
`native/audio/src/ring_layout.h` and `smp/audio/ring_layout.py`; a test holds the two equal.

- **What is in it:** the finished sound as float32, every channel, at the stream's rate, after ReplayGain, equalizer and
  crossfade and **before the player's volume**, mute and the play and pause fade. Each block also says which track,
  where in the track, the gain in force, the song's loudness when it is known, and whether a seek, a new track or a gap
  begins here.
- **Blocks of 4096 bytes** (512 stereo frames), 2048 of them, about 8.5 MB. That is 21 s of stereo at 48 kHz, 5 s at
  192 kHz and 1.3 s of eight channels at 192 kHz, past and future together. A stream with more data than that gets
  larger blocks, so past and lead always fit. The header states the block size; no reader assumes it.
- **A block is found by arithmetic,** from the time to the stream position to the block. There are no reader positions
  in the memory, no registration and no wake-up: a reader looks when it draws, as today's worker does.
- **When a block is heard is not written into the block.** It follows from its stream position and the clock record. A
  time written half a second early would be wrong after every pause.
- **Overwritten, never waiting.** Every block has a number before and after its content. A reader that finds them
  different, or finds a newer block in its place, knows it came too late and goes on from the present.
- **The lead can be taken back.** After a seek or an equalizer change the coming blocks are written again with a higher
  revision. A reader that looked ahead compares one number.
- **Room for more lanes:** the header lists lanes, each with its format and place. Version 1 has one. If step 4 needs
  the sound at a fixed 48 kHz, as today's analysis assumes, the core writes a second lane once; readers do not each
  convert. This replaces the audit's F2 format, not its other rules.
- **The fixed level constant** of audit F2 belongs to the reader. The ring carries the true level.
- **The name is random** and handed out by the media host. Only the same user can open it, readers read-only. It is
  written only while somebody wants it.
- *Why:* today's worker can read it with numpy and no new module, and a native reader can read the same bytes later.
- *Keeps open:* analysis in C++, a hit drawn at the moment it is heard, one fixed scale for a whole song, a recorder, a
  level meter, several Visualizers in several programs.

## 6. Threads

| Thread | Does | Priority |
| --- | --- | --- |
| Render, one per engine | takes finished frames, fades, volume, dither, hands them to the output, writes the clock | Windows "Pro Audio"; real-time on Linux where allowed |
| Mixer, one per engine | keeps the take and the ring filled ahead | above normal |
| Decoder, one per open track | reads and unpacks into its deck | normal |
| Control, one per engine | every change: commands, tracks, devices, state | normal |

**The render thread never** takes memory, takes a lock, waits for anything but its device, logs, reads a file, decodes,
calls Python or touches shared memory that another program can write. This is measured, not only promised: the core
counts every allocation, lock and file call made on that thread, the count is part of the state, and tests hold it at
zero, with a control that breaks the rule on purpose.

- **Changing the future without a lock.** The mixer prepares the new take from a frame a little ahead and publishes it
  with one pointer. The render thread changes over exactly at that frame. If the mixer was late, the render thread
  refuses, and the mixer tries again further ahead. The join is already faded inside the new take.
- **Changes of equalizer, ReplayGain, seek, skip and next track** all go this way and are heard after about 30 ms plus
  the device's own delay. **Pause, volume and mute** are the render thread's own and act within one period.
- *Why:* a slow program, disk or decoder has half a second, then four more, before anything could be heard.
- *Keeps open:* heavy or foreign processing. A plug-in could run in a process of its own and still be in time.

## 7. Commands and state

- **One queue of commands,** each a flat record of named plain values with a number that only rises. Inside the process
  it is a Python dict, over the pipe the host sends the same dict as JSON. There is no second way in.
- **First commands:** track, next, play, pause, stop, seek, volume, mute, sound (the whole equalizer, ReplayGain and
  fade setup as one record), output, ring on or off, close.
- **One state record, whole and numbered; the newest wins.** It holds the current and next track, the clock record, the
  segments, the output with asked and given format, and the counters.
- **What must not be lost is numbered inside it:** the last 64 results (a command done or refused, a track ended or
  failed), each with a reason. The host reads on from the number it saw last and notices if one is missing.
- **Python is woken by a system event,** a Windows event or a Linux `eventfd`, and only when something changed. Nothing
  is sent while a song simply plays.
- **Every track that is played gets a number from the host.** State, results and ring name it, so the same song twice in
  a row is two things.
- *Why:* a late or repeated message can be recognised, and a click never skips two songs.
- *Keeps open:* remote control, several clients, recording a session and playing it back as a test.

## 8. Device changes

The user has one of two wishes: "follow the system" or "this device".

| What happens | Follow the system | This device |
| --- | --- | --- |
| The default is changed while the old device is still there | go along without a pause, place kept | nothing |
| The device in use is unplugged, switched off or lost | **pause**, place kept, also if the system has a new default | **pause**, place kept |
| It comes back | shown as ready, stays paused | shown as ready, stays paused |
| Its format is changed in the system | opened again, goes on | opened again, goes on |
| Exclusive use or the format is refused | said so. Never a silent change of mode or rate | the same |

- Unplugging also changes the default, and Windows reports the two in any order. So the old device's own condition is
  asked before a changed default is followed.
- A new device means a new stream number. Queue, track and place are untouched.
- *Keeps open:* settings per device, "if exclusive is refused, use shared" as a choice the user makes beforehand.

## 9. Failures

| Failure | What happens |
| --- | --- |
| A file cannot be opened, or breaks in the middle | this track ends with its reason, what was good is played, the next one follows. No join is lost |
| A decoder or disk is too slow | counted in frames. The last 10 ms fade out, the track waits and goes on where it stopped, nothing is skipped |
| The render thread came too late for the device | counted apart, because the cause is another one |
| No device | paused, place kept, state says which |
| The core refuses its input | a reason in the results. Never an exception on an audio thread |
| The media host dies | it is started once more, paused, with the saved queue. A second death within a minute stays down and is shown |

- Files from the internet are parsed by C code, so the runner also feeds every decoder broken files in a build that
  stops at the first bad memory access.
- *Keeps open:* a decoder in a process of its own, should one keep failing there.

## 10. Versions

- `SRPSS_AUDIO_CORE_ABI` covers everything Python calls or reads. The loader refuses another number with one reason, as
  `rendering/native/loader.py` does for the graphics core.
- `SRPSS_AUDIO_RING_ABI` is separate, because a reader can live in another program of another version. A reader refuses
  what it does not know.
- The module uses CPython's stable ABI and **no Qt**, so a PySide6 update never touches it. On Windows its C and C++
  runtime is built in: the copies already in our processes are PySide6's older ones, which the graphics core has to
  dodge.

## 11. Both systems

- **An output is one small interface:** open with a wish and learn what was given, start, stop, wait until frames are
  wanted, hand them over, tell what is heard when, close.
- **Windows:** WASAPI, driven by the device's event, shared and later exclusive. In shared mode we always hand over the
  mixer's own format, so the rate is converted by us and never by Windows.
- **Linux:** the PulseAudio client library, which PipeWire serves too, opened when first needed, so the module loads
  without it. Shared only; exclusive is shown as unavailable.
- **Memory:** the default everywhere outside the finished product. Its clock is moved on by the test, frame by frame, or
  runs in real time. The render thread is the same code for all three.
- **A real device needs a consent record** for that run: what plays, how loud at most, how long. Without it the core
  refuses. With it a limiter behind everything holds -40 dBFS or less, and the sound starts from silence. No test, tool
  or script of ours contains one. Only the finished player's own process will open a device without it.
- *Keeps open:* PipeWire directly, ASIO, network speakers: each is one more output with a clock of its own.

## 12. Proof and licences

- **Every build proves itself on the runner,** Windows and Linux, into memory: exact samples at neutral, exact joins and
  jumps, delay and padding, broken files, a stalled decoder, a stopped reader, a stopped Python, the render thread's
  count at zero. The report comes back with the module.
- **Test files are made on the runner** from signals we compute. Lossless formats must match every sample. Lossy ones
  are held to a stated bound against a second decoder that exists only in the tests.
- **Each check has a control** that fails when the code it guards is taken out.
- **Scratch** goes to `D:/Temp/Scratch/SRPSS/audio_core/`; what fits is compared in memory.
- **Outside code** is a pinned release with its hash, fetched by the build, its licence text read there and carried into
  the notices. Loudness is measured by our own code; libebur128 is a reference in the tests only.

## Where a wall could still stand

| Wall | How high | What is left |
| --- | --- | --- |
| **Shared mode on Windows** ends in Windows' own mixer, with its limiter and the user's "enhancements" | exact bits are impossible there, for every player | exclusive mode; asking for the raw stream where the driver offers it |
| **Bluetooth and some HDMI receivers** report their delay wrongly or not at all | "heard at" can be 100 to 300 ms off | a correction per device, set by the user |
| **Two songs of different rates in exclusive mode** need the device opened again | a short gap | convert the second one, the user's choice |
| **DSD without conversion** needs DoP or a driver of its own | the format carries it; drivers decide | the first DSD step finds out |
| **ASIO** has its own licence terms | not read yet | an output of its own if exclusive WASAPI is not enough |
| **AAC** stays FFmpeg's | its joins are only as exact as its delay data | our own delay and padding handling around it; proven at that step |
| **The media host is Python** | a stopped Python delays commands, never sound | the engine plays on, also through the next track it already has |
| **A seek or equalizer change takes the lead back** | a Visualizer that looked ahead must let go of about 0.5 s | the revision number |
| **Linux timing** depends on the sound server | PulseAudio itself allows no exact bits | PipeWire directly |

## Owed on a real device

None of it is claimed before the operator has said yes to that run: the first shared stream, the measured delay and
drift, unplugging, another default, 30 minutes without a gap, then the same for exclusive mode and for Linux.
