# 06 · The audio core's design

## Summary

The settled design of `_srpss_audio_core`, the player's own C++ audio engine (step 0, 23 December 2026). It answers the
twelve points of the [audit](../../Audits/SMP_Plan_Audit_2026-12-22.md#the-native-media-core-settle-first-or-let-wait),
each with its reason and the later wish it keeps open, and names the walls that could still stand. One idea carries it:
**the finished sound is mixed about half a second before it is heard.** That gives the Visualizers their lead, makes
every seek, join and equalizer change the same operation, and leaves the thread that feeds the device almost nothing to
do.

**Read by task.** Everyone who touches the core: [the path of a sample](#the-path-of-a-sample),
[1](#1-the-core-and-the-media-host), [6](#6-threads), [12](#12-proof-and-licences) and [14](#14-for-the-next-builder).
Beside them only what the task needs:

| Task | Read |
| --- | --- |
| A decoder or a container | [2](#2-the-decoder-interface), [damaged files](#damaged-files-made-by-chance), [the search](#the-search-that-learns); for its format [Monkey's Audio](#monkeys-audio-how-it-is-built) or [HE-AAC](07_HE_AAC.md) |
| A song's title, artists and cover | [what a file says of itself](#what-a-file-says-of-itself) |
| Loudness, equalizer, speakers, Night Mode | [3](#3-sample-formats), [13](#13-the-resampler-and-the-filters-memory) |
| What the Visualizers hear | [4](#4-three-clocks), [5](#5-the-ring-for-the-visualizers) |
| Track changes, commands, devices, failures | [the next track](#from-one-track-to-the-next), [7](#7-commands-and-state) to [10](#10-versions) |
| Windows, Linux, the test player, the app's own sounds | [11](#11-both-systems) |
| A build or its checks | [building it on GitHub](#building-it-on-github) |
| A run on a real device | [the operator's listening](#the-operators-listening), [what was seen](#on-a-real-device-seen-once) |

## Index

- [Scope and status](#scope-and-status)
- [The path of a sample](#the-path-of-a-sample)
- [1. The core and the media host](#1-the-core-and-the-media-host)
  - [What is C++, and what is Python](#what-is-c-and-what-is-python)
- [2. The decoder interface](#2-the-decoder-interface)
  - [What each format does at its edges](#what-each-format-does-at-its-edges)
  - [A song of several parts](#a-song-of-several-parts)
  - [Damage inside a song](#damage-inside-a-song)
  - [AAC: a decoder of our own](#aac-a-decoder-of-our-own)
  - [Gains: the format's and the host's](#gains-the-formats-and-the-hosts)
- [3. Sample formats](#3-sample-formats)
  - [Loudness](#loudness)
  - [Measuring a song](#measuring-a-song)
  - [What a file says of itself](#what-a-file-says-of-itself)
  - [A beat map per song](#a-beat-map-per-song)
  - [The limiter](#the-limiter)
- [4. Three clocks](#4-three-clocks)
- [5. The ring for the Visualizers](#5-the-ring-for-the-visualizers)
  - [How it is built, and what it costs](#how-it-is-built-and-what-it-costs)
  - [What the Visualizers hear](#what-the-visualizers-hear)
- [6. Threads](#6-threads)
- [From one track to the next](#from-one-track-to-the-next)
- [7. Commands and state](#7-commands-and-state)
  - [How Python is woken](#how-python-is-woken)
- [8. Device changes](#8-device-changes)
  - [What holds for each device](#what-holds-for-each-device)
- [9. Failures](#9-failures)
- [10. Versions](#10-versions)
- [11. Both systems](#11-both-systems)
- [12. Proof and licences](#12-proof-and-licences)
  - [Damaged files made by chance](#damaged-files-made-by-chance)
  - [The search that learns](#the-search-that-learns)
  - [Building it on GitHub](#building-it-on-github)
- [13. The resampler and the filters' memory](#13-the-resampler-and-the-filters-memory)
  - [The equalizer](#the-equalizer)
  - [The speakers: one stage, behind the ring](#the-speakers-one-stage-behind-the-ring)
  - [Night Mode](#night-mode)
  - [Voice Boost](#voice-boost)
  - [Past the PC's sound effects](#past-the-pcs-sound-effects)
- [14. For the next builder](#14-for-the-next-builder)
  - [A decoder, from the file to its tests](#a-decoder-from-the-file-to-its-tests)
  - [Sound and devices](#sound-and-devices)
  - [A deck is not a song](#a-deck-is-not-a-song)
  - [Traps](#traps)
  - [Monkey's Audio: how it is built](#monkeys-audio-how-it-is-built)
  - [What stands behind the reel](#what-stands-behind-the-reel)
- [Where a wall could still stand](#where-a-wall-could-still-stand)
- [On a real device: seen once](#on-a-real-device-seen-once)

## Scope and status

[02 · Decisions and order](02_ShittyMusicPlayer_Implementation_Plan.md) · [03 · Who does
what](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#who-does-what-ours-and-the-guest) · [Proof and
budgets](Verification.md)

This page owns the core's shape. Chapter 03 owns what it must be able to do, `Verification.md` the budgets and the rules
for sound and drives. Nothing here is a setting or a screen. Accepted by the lead on 23 December 2026, with seven points
that are worked in.

**What is built, and what it was seen to do** (29 December, played into memory but for the devices; the judges are
formulas and decoders that are not ours; scripts and figures in `.artifacts/evidence/media/core_examination/20261228/`).
`[~]` until the operator accepts it. **[28 of its 30 parts](#the-count) are built.**

| What | Built | Seen |
| --- | --- | --- |
| Rates and widths | every rate from 1 to 768 kHz, 8 to 32 bit whole numbers, floats, up to 32 channels | 14 rates and 1 to 8 channels come out as they are in the file, with all that lies above 20 kHz |
| Formats | [the table below](#what-each-format-does-at-its-edges), HE-AAC with it, version 2 in stereo without its width | FLAC, ALAC, WavPack, WAV and AIFF give the same numbers as FFmpeg; MP3, AAC, Opus and Vorbis differ from it by 117 to 138 dB less than the sound, on made files and 135 of the operator's songs (16 more are FLAC). Lengths differ from FFmpeg's in 33 of them: ours leave out the delay and the end that the file or the decoder tells. Monkey's Audio gives the same numbers in all its five modes; HE-AAC differs from FFmpeg by 126 to 136 dB less than the sound; the two sides of version 2 are the format's but for [three things](07_HE_AAC.md#what-step-8-found) |
| Damaged files | silence in the place of what is lost, and the state says so; else a plain refusal | 320 files damaged at random in 20 kinds: none crashed it, none came out louder than full scale |
| Resampler | our own, only where the device wants another rate | level true to 0.0001 dB, what it adds 150 dB below, what must vanish 155 dB below |
| From song to song | [gapless, fade and crossfade](#from-one-track-to-the-next) up to 12 s | a sound cut in two comes out as if it had never been cut, to the bit, also with equalizer, mono, surround or Night Mode on; the crossfade keeps the power even |
| Loudness | [ReplayGain](#loudness) per track or album from every kind of tag, and the [one pass that measures a song](#measuring-a-song) without | the loudness agrees with a second computation to 0.01; songs come out at -18.00 |
| Title, artists, cover | [what a file says of itself](#what-a-file-says-of-itself), 29 December | every kind of file tells the same notes and shows the same picture; the sound is the same numbers with and without them |
| Equalizer | [10, 15 or 31 sliders](#the-equalizer) or up to 64 free bands, its own room before it | within 0.004 dB of the analog curve up to 20 kHz from 44.1 to 192 kHz; off, the numbers are the file's; no click when it is turned while it plays |
| Speakers and headphones | [2 to 7.1](#the-speakers-one-stage-behind-the-ring): level, distance, bass to the bass speaker, upmixing in two ways, balance, mono, swapped sides, crossfeed | each does what it says; a distance is right to the frame |
| Night Mode | [planned from the whole song](#night-mode) | on six songs the range went from 4.5 to 12.1 LU down to 3.5 to 8.3, and the song stayed as loud as it was |
| Limiter | [the last stage](#the-limiter) | no sample above full scale. *Between* two samples far too loud tones go at most 0.43 dB beyond, where it was 3; noise and hard cuts 0.4 to 1.6, where it was 2.5 to 7.3; fifteen songs made 3 dB too loud 0.09, where it was 1.02 |
| Play, pause, seek, volume | as named | a seek is right to the frame; pause and play without a click in 30 ms; the volume rises by 20 dB a second |
| Visualizers | the [ring](#5-the-ring-for-the-visualizers), half a second ahead, and [what they hear](#what-the-visualizers-hear) | every song at one level, with the equalizer, without the speakers and the volume; one look costs 8 microseconds |
| Devices | Windows shared and alone, Linux shared, another device, unplugged and lost, [past the PC's effects](#past-the-pcs-sound-effects) | on the operator's PC, shared: past the effects Windows' mixer gets the numbers of the memory, times 1.000000; with them it is 20 dB more for soft sound; no gap in play, pause, seek, mute, the way past the effects and from one device to the other; 30 minutes and 20 songs in a row under load without a gap, the clock true to 0.004 ms. Alone (29 Dec): 44.1 to 192 kHz taken as they are in 24 bits, the told delay 20 ms where shared says 50, another rate in 0.1 s, given back three seconds after a pause. USB headphones plugged in are followed within 0.1 s; pulled out, the song pauses and goes on from there on the speakers. [Seen once, and not to be done again](#on-a-real-device-seen-once) without a reason |
| Voice Boost | [the leading voice, along its pitch](#voice-boost) | real singers stand 2.3 dB further forward in the middle song, a made voice in the middle about 4; the lift moves 0.13 dB within a second |
| Processor and memory | | 0.7 % of one core for a FLAC at 44.1 kHz, 1.2 % for AAC, 3 % for Monkey's Audio at its strongest; 1.7 % with conversion and ten sliders; 6.5 % with 31 sliders, surround on 7.1, bass and Night Mode at once, 8.9 % at 192 kHz. 45 MB with all of that. A song of four minutes is measured in a second and a half, behind everything else |
| Host | the [event that wakes Python](#how-python-is-woken), a [small test player](#11-both-systems), `tools/smp_player.py` | |

#### The count

Every part that [chapter 03](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) and this page ask of the core, one line
each, whatever its size (28 December, on the operator's word: "examine it properly"). What belongs to the player around
it, the queue, the settings, the library, is not in it.

| | Parts |
| --- | --- |
| Built and seen to work: 28 | rates, widths and channels; the formats; the stereo of HE-AAC v2, by a way of our own and without its width; damaged files; resampler; gapless; fade and crossfade; ReplayGain from tags; the pass that measures a song; equalizer; level, distance and bass of the speakers; upmixing and downmixing; balance, mono, swapped sides and crossfeed; Night Mode; Voice Boost (30 December); the beat map (30 December), which only Voice Boost goes by so far; limiter; what lies between two samples in it; volume, mute and dither; play, pause, seek and stop; the Visualizers' ring; Windows shared; Windows alone; a device that is unplugged; the way past the PC's effects; what the host is told; a file's title, artists and picture (29 December); Linux, by [the best that can be done](#on-a-real-device-seen-once) |
| Not built: 2 | reading from the network; a place for effects of the user's own |

**What is not built,** in more words: reading from the network, which radio needs
last of all; DSD, ASIO and PipeWire without its Pulse side, which nothing here promises. The player that uses all this,
with its queue, settings and saved state, is not begun (`smp/` holds the ring's reader). Whoever builds something more
begins at [For the next builder](#14-for-the-next-builder).

## The path of a sample

```text
file -> reader -> container -> codec -> deck -------> mixer ---------> take -> render thread -> output
        64-256 KB packets,     the       4 s in the   resample,        0.5 s   play/pause fade,  WASAPI, Pulse
        pieces    delay,       file's    file's own   ReplayGain,      ahead   volume, dither    or memory
                  seek points  samples   format       join, voice,
                                                      equalizer,
                                                      (ring), speakers,
                                                      Night Mode, limiter
                                                         |
                                                         +-> ring (shared memory) -> any number of Visualizer readers
```

- **Deck:** one opened track and the samples unpacked from it. Two in normal playing: the current and the next.
- **Take:** the finished sound in float64, about half a second ahead of the ear. When the future changes, the mixer
  prepares a second take and the render thread changes over at a frame named in advance.

**What happens at Play,** in this order:

1. The song's file is opened and unpacked a little ahead, on a thread of its own: mostly long before Play.
2. The engine asks what the chosen device takes, shared or alone, and plans for just that one.
3. The mixer makes the beginning of the sound for it, from the resampler to the limiter.
4. Only then is the device opened. If it refuses, the state says why, and whatever is chosen next is planned anew.
5. Its buffer is filled, and it starts: a song at its first frame without a fade, one that was paused within 30 ms.

Until 28 December a change between steps 2 and 4 was laid over a beginning that nobody had heard yet `[~]`: behind a
device that could not be had alone, 40 ms of the sound mixed for it came out of the shared one, and then the song began
anew.

## 1. The core and the media host

- **The core is a library without a process of its own.** It is loaded by the media host, and by tests. It knows files,
  samples, devices and time. It does not know playlists, settings, the library, the pipe or Qt.
- **The media host** (step 5: Python with QtCore, one per user session) owns the queue, the saved state, the media keys
  and the pipe. Only it opens a device for music. The player's window never loads the core. The Screensaver and the
  Dashboard load a smaller one of their own for the app's sounds (`_srpss_app_sound`, `core/audio/core_module.py`).
- **An engine is an object, never a global.** A process may hold several.
- **The music core's one Python importer is `smp/audio/`.** `smp/` is a package of its own, outside every folder the
  product builds pack, and asks the gate (`core/smp.py::is_smp_enabled()`) before it loads anything.
- *Why:* a crash, an update or a mode switch of a window never touches the music, and there is one line to guard.
- *Keeps open:* a second output for another room or for listening ahead on headphones (a second engine), and converting
  files (an engine on a clock that runs as fast as it can).

### What is C++, and what is Python

Operator, 13 Dec: a native core "to avoid thread contention, relying on python and so on"; 23 Dec: "anything that we can
do better in C++ (faster/cheaper/less latency/thread contention) in the core should be part of the core over python. I
mean this within logical restraint." The lead judges what is worth it, by these questions. **One yes puts it into the
core, from its first line, never as a port later:**

1. Does it touch samples, or the bytes of a sound file?
2. Must it be on time, or would a stopped Python be heard or seen?
3. Is it done for every block, or for every file of a library?
4. Would Python hold up its other threads with it?

A no to all four stays in Python, where it is shorter to write and to change: a decision made once in a while gains
nothing in C++.

| In the core (C++) | In the media host (Python) |
| --- | --- |
| Reading, unpacking, jumping, every join and fade | Which song comes next: queue, shuffle, repeat, sleep timer |
| Everything done to the sound: ReplayGain, equalizer and its filters' numbers, upmixing and downmixing, each speaker's level, delay and bass, balance, mono, crossfeed, Night Mode, limiter, resampler, volume, dither | Which of it is on and how far, the presets, what is remembered per device |
| Devices: open, follow, lose, recover | What to do about it: pause on unplugged headphones, the message a user reads |
| Loudness and true peak, the seek bar's peaks, the content hash, all in [one pass over the song](#measuring-a-song) | When a song is measured, and keeping what was found in the library's database |
| Tags, embedded covers, length and format of a file, thumbnails, many files at a time | Which folders, what changed, search, playlists, looking things up online |
| The ring for the Visualizers, and what a level meter shows | Media keys, the pipe to the windows, Settings |
| A stream's bytes and its buffer, when radio comes: a slow Python must not be heard | The list of stations and podcasts |

- **One call for one decision.** Python hands over a whole description (an equalizer with all its bands, a layout with
  all its speakers) and the core works out the rest. Nothing calls into the core per block, per band or per frame, every
  call that can take long lets Python's other threads run, and nothing is polled ([commands](#7-commands-and-state)).
- **Restraint counts in C++ too.** A stage that is off is not in the path and costs nothing. No stage brings a thread of
  its own: it runs in the mixer, ahead of the ear, and only volume, the pause's fade and dither run on the render
  thread. Work on whole files shares one quiet thread that gives way when a deck runs low. Each stage's cost is
  measured, at most 2 % of a processor core at 192 kHz.
- **The Visualizers' analysis** is the one large piece of Python that remains, and it belongs to the product, not to the
  player. Step 4 first gives it the ring and proves today's reaction. Then its cost and delay are measured. What is
  worth moving goes into the product's own native core (`_srpss_native_core`), so the Dashboard and the Screensaver gain
  from it without the player, and only with the same numbers as today's: a test holds the two equal on the recorded
  songs. It changes no reaction.

## 2. The decoder interface

Reading a file's structure and unpacking its sound are two jobs with two small C++ interfaces.

**Containers are ours,** all of them, in `native/audio/src/containers/`:

| Call | Contract |
| --- | --- |
| `open(reader)` | Reads the structure only. Gives the codec and its setup bytes, format, length in frames (or "unknown"), delay, padding and the gain that belongs to the format, or a reason |
| `next(packet)` | The next packet and the frame of the track it starts at |
| `measure(codec)` | Only where a file does not say its length in frames: the codec counts packets without unpacking them |
| `seek(frame)` | The place to start unpacking from so that this frame comes out right, run-up included |
| `skip(reach)` | Behind a damaged place: the next packet that looks whole, and where in the song it belongs |
| `correct(contents)` | At the end only: what reading on has shown to be otherwise than it looked at first, the length or [that the song goes on](#a-song-of-several-parts) |

**Codecs** only turn packets into samples, one folder each in `native/audio/src/codecs/<format>/`: `open(setup)`,
`decode(packet, block)`, `reset()`, and how much run-up they need. They never see a file. Where a
packet takes long, `prepare(packet, block)` does it in small parts ([Monkey's Audio](#monkeys-audio-how-it-is-built)).

**One track class joins the two** and is the only place that counts frames: it drops delay, run-up and padding, so
`read` always continues exactly and `seek(frame)` gives exactly that frame of the finished sound, never "near it".

| Container of ours | Codec | What stays with the library, and why |
| --- | --- | --- |
| WAV with RF64, AIFF with AIFC | our own conversion | nothing |
| FLAC frames, found by their checksums; Ogg | libFLAC | it reads the frame's own header, which is part of the codec. It gets one frame at a time |
| Ogg | libopus | nothing. opusfile and libogg are not needed |
| Ogg | libvorbis | it needs libogg's bit reader and packet type. Only those are taken, not libogg's page reader and not vorbisfile |
| MP3 frames, with the index of all frames | minimp3's frame decoder | nothing. Its file and seek layer is not taken |
| AAC frames (ADTS), by the reader of MP3's frames | [our own AAC decoder](#aac-a-decoder-of-our-own) | nothing |
| MP4 | our own ALAC decoder, our own AAC decoder | nothing |
| Monkey's Audio (APE), by its table of places | [our own decoder](#monkeys-audio-how-it-is-built) | nothing |
| WavPack blocks | WavPack's library | it insists on the block's own header and on reading a file. It gets a file that never ends, in which the wanted packet comes next, made of whole blocks we found and checked |

- **ALAC is unpacked by us** because Apple's reference decoder believes every length in its input. Apple's encoder makes
  the test files, so ours is held to the original samples over the encoder's whole range.
- **WavPack's library counts damaged blocks itself,** and we take its count for damage. The first packet is unpacked
  once while the file is opened: the library starts with the first good block it meets, which may be two of six
  channels.
- **Files are read by one reader of ours:** pieces of 64 KB where somebody looks at a place and of up to 256 KB where he
  reads on, up to 32 MB of the packed file ahead. **Every name opens** `[~]`, also one that is no proper text, is longer
  than 260 letters or ends with a dot: Windows gets each in its long form (`io/file_name.cpp`), Linux gets the bytes as
  they are. Most songs are read once, in one go, and then play from memory, so a disk can sleep. The next track is
  opened 30 s before it is due.
- **Reasons, not library errors:** not this format, not supported, damaged, cut short, cannot be read. Each with one
  plain sentence. No library's type, header or number leaves its folder; a test refuses their headers elsewhere.
- **A track is a file and a range in it,** so an album in one file with a cue sheet is ordinary.
- *Why:* a stranger's file meets our own checked reader first. Joins and jumps are exact by our own numbers, for every
  format in the same way, and AAC shares the MP4 reader that ALAC has already proven.
- *Keeps open:* radio and network files (a reader with no known length), tags, pictures and chapters (they lie in the
  containers we read), more formats, moving a codec we do not trust into a process of its own.

### What each format does at its edges

| Format | Good to know |
| --- | --- |
| MP3 | Its table of frames is our own. A file with a correct LAME or VBRI note opens at once; one without is read through once, because nothing else tells its exact length. So is one whose note cannot be true for the file's size: some programs count packets of eight frames as one. A song that has two channels anywhere is stereo from its first frame, with its single channel on both sides, as loud as in a mono file: some programs pack two equal sides as one. Only in a file with a correct note, which is not read through, such a frame that comes late is still mixed down |
| Opus | A jump unpacks half a second in front of the wanted frame. The 80 ms the format's text asks for leave a difference that can be measured |
| FLAC | What the frames say counts, never what the description in front of them says. The last whole frame tells the length; every frame tells its rate, channels, width and size, and room is taken by that, within what the format allows. The description may stand behind other blocks, and a block that is wrong about its own length costs no sound. Where the width changes, all is played in the widest. Frames without a file around them, as cut out of a stream, play too. A file cut off exactly behind a whole frame ends without a word: nothing in it is broken. Where several frames count to the same place, as in files put together or a piece that is there twice, the first one in the file is heard, after a jump as well |
| Ogg | Several recordings behind each other in one file are [parts of one song](#a-song-of-several-parts) |
| MP4 | The length of the last packet comes from the packet itself, or from the file's table where that says less. What an edit list leaves out at the beginning and at the end is left out; new versions of FFmpeg tell the true end only there. Its units are coarse, so an end that differs from the table's by less than one unit is not believed: it would cost a lossless song its last frames. For AAC iTunes' note (`iTunSMPB`) tells the encoder's delay and the exact length, and wins over the edit list. HE-AAC may [count in either of its two rates](07_HE_AAC.md#what-steps-5-and-6-found) |
| AAC in a file of its own | Nothing tells the encoder's delay, so all that is there is played. FAAC's files are the exception, in MP4 too: that encoder writes its name into the first packet, and its delay is one packet. It is read through once for its length. That it is HE-AAC it never says: the first five packets tell |
| WavPack | A lossy file with a correction file beside it plays as the lossy one. Of two files put together only the first one plays |
| Monkey's Audio | Its packets last from 1.7 to 27 seconds, and nothing of a packet is heard before its checksum is known to be right. Everything from version 3.93 on plays, up to 32 channels, 32 bit and floats |

**Refused for now, each with a plain sentence:** FLAC without any description of its sound, and with blocks of 65,536
samples (one more than the format allows; libFLAC refuses them, too), MPEG layers I and II (so far only "not a sound
file the player knows"), Opus for ambisonics, MP4 made of pieces for streaming, ALAC in CAF files, WavPack with one bit
sound (DSD), Monkey's Audio of versions before 3.93, songs locked by their shop, AAC of other profiles than LC, with
packets of 960 frames or with coupled channels. **WMA is
dropped** (operator, 23 Dec): it is refused by its name.

### A song of several parts

Some files go on at another rate, with other channels or with another recording: FLAC from a radio stream, FLAC or MP3
files put together, chained Ogg. That is no damage. Built `[~]`, on [the road that joins two
songs](#from-one-track-to-the-next) and with no other.

- **A part is a track of its own,** opened at its place in the same file (`Track::open(reader, reason, part)`), with a
  deck, a codec and a filter of its own. The reel joins it as it joins two songs that belong together: gapless whatever
  is set, always in the running stream. So one song sounds as its parts would, each in a file, one behind the other.
- **`Song` holds them together** (`src/engine/song.*`): one number for the host, one length, one position, one end. Its
  frames are counted at the rate it begins with. The state's format is the first part's.
- **The parts are found** when the file is opened, if its last frame is of another kind than its first or its length
  does not fit. A FLAC that changes and changes back shows that only on the way; until then its length is counted as if
  it did not. A jump may be what shows it: then the engine asks once more which part holds the wanted place, and goes
  there. Parts that are known are looked at in a quiet moment, so the length is whole soon after the beginning.
- **What is heard at a change of rate:** no pause. Over 130 frames of the lower rate on each side of the cut (3 ms at
  44.1 kHz) the old filter dies away while the new one comes in. It is the join of two tracks of unlike rates, so where
  the music goes on over the cut its [short trace](#from-one-track-to-the-next) stays: a tick, the louder the further
  the rates are apart. Computed for the worst moment of a steady tone at 48 kHz it is 22 dB below the tone from 44.1 to
  48 kHz, about 80 samples long, and only 3 dB below it from 16 to 48 kHz, about 220 samples. A part of the stream's own
  rate needs no filter, and a change of channels alone is joined from one sample to the next.
- *Keeps open:* that tick. Both filters together weigh a little more or less than one at the cut; the reel could divide
  by what they weigh there.
- **A part that cannot be played** ends the song before it, with its reason, and the next song follows. More than 1000
  parts are refused.
- **Not seen:** two FLAC files put together that both do not say how long they are. With the longer one first the song
  ends where the shorter one would; with the shorter one first the longer one is heard from there on. The first of these
  holds for two Ogg recordings of one number, when the second is shorter and still over 128 KB.
- **What an odd file costs:** it is read through once while it is opened, and each further part once more in a quiet
  moment. A deck has four seconds in hand for that, enough for some hundred megabytes on a slow disk.
- **What a file costs that is not odd:** one look at its last 64 KB while it is opened, as in Ogg.

### Damage inside a song

Every format skips the damaged place, counts it and plays on (the lead's rule, 23 Dec 2026).

- **No shift in time.** The lost part becomes silence of exactly its length, so position, jumps, joins and the
  Visualizers stay in step with the file. Only where nobody can know the length does the song close up, and the gap says
  so.
- **No click.** The sound fades out over the 10 ms before a gap and in over the 10 ms behind it. It fades out in the
  same way where a file breaks off. That is why the track holds its last 10 ms back until it knows what follows.
- **A limit.** If no good sound comes for five seconds of the song's own time, or the rest of the file is damaged, the
  song ends there with its reason. Noise never "plays" as minutes of silence. **A single damaged packet never ends
  a song** (the lead, 23 Dec): where packets are long, the limit is one of them and a second.
- **Told.** Every gap is in the state with its frame, its length and whether that length is exact, about four seconds
  before it is heard. The player writes one line a song into the log.

| Format | How the length of the lost part is known |
| --- | --- |
| FLAC | every frame carries its number |
| WavPack | every block carries its place. If the first one is damaged, the next one describes the sound |
| Ogg (Opus, Vorbis, FLAC) | the next good page says where the sound stands. Not exact only when that is the last page, which may hold more than it counts. Damage in the comments or a cover picture costs nothing |
| Monkey's Audio | every packet but the last is equally long, and each has a checksum of its finished sound. A wrong place in the table costs that one packet |
| MP4 | its table says it. A wrong place in the table costs that one packet. In AAC every packet leans on the one before it, so the packet behind a lost one is silent too, in HE-AAC two of them |
| AAC in a file of its own | the frame's header says it. Not exact when the header itself is damaged |
| MP3 | at a constant rate the size of the hole says it, otherwise the encoder's notes. Not exact when several places of a file with a variable rate are damaged and more frames than places are missing, or when it has no notes. Behind a hole the next frames may lean on the lost one and stay silent too, more of them the lower the bit rate |
| WAV, AIFF | nothing is ever missing inside. A packet of floats that are no sound (below) is silent for its own length |

**MP3's own checksum is read where a file has one** (29 Dec 2026 `[~]`). It covers what a frame says of its sound, its
loudness too, and not the sound itself. A frame whose checksum is wrong is damaged, however small the fault. It is
silent, and so is what it reaches into behind it, by its window and by the filter after that: 1056 samples. Its packed
bytes are kept all the same, for the frames behind it may lean on them. So one wrong bit costs 50 ms at 44.1 kHz, and
beside that and its two fades every sample is the undamaged song's. Only a wrong bit in what says how long the frame is
makes a lost one of it (the table above). But some encoders wrote wrong ones throughout, and some programs change the
loudness and leave the old ones in place. So a wrong checksum counts only among right ones: of the eight frames before
it and the eight behind, at least four are right, on both sides of it, and three for each that is wrong. Else the frame
plays as before. So do the first and the last frame, which a program that cut the song may have written itself; one that
is really damaged there sounds as it would in a file without checksums. That is asked of the file alone, so a jump gives
the same, and nothing more is read of a file whose checksums are right. An encoder that wrote a wrong one only now and
then would lose those frames; none is known.

**What nobody can notice:** a bit that only makes a number wrong, in WAV, AIFF, MP3 without checksums, ALAC and AAC.
They have no checksum for the sound itself. AAC notices what its bits betray: a packet whose sound does not end where
the packet does, and sound far louder than any music.

**No damage is louder than music** (24 Dec 2026, from the audit of the audio core). In an MP3 one wrong bit makes a
frame up to thousands of times louder, and until then the limiter only held that at full scale for its 26 ms. All lossy
formats are held to one bound in the one place that every packet passes (`Track::weigh`): 16 times full scale. Loud
music comes to 2, but a right packet may go beyond 4: one of the MPEG vectors does, and so may soft music whose gain was
changed in the file. A bound of 4, tried on 28 December, cut holes of 70 to 140 ms into such a song. A packet beyond the
bound is a damaged one, and behind it nothing is heard before the codec's own run-up holds the bound (in HE-AAC one
packet): a decoder that began anew is quieter at first, and a song that is too loud throughout would come through in
shreds. Below it the limiter holds a wrong packet at full scale, and it makes no song softer ([loudness](#loudness)). A
WAV file says three times how wide its samples are. If the frame's size and the bytes a second both speak against the
bits, the samples lie in the upper bytes of wider numbers, or the file is refused; read by the bits alone it was loud
noise from start to end. And the last guard before the device holds every number without an end at full scale, also
where the listener's own press opened it.

- **The samples have the last word on their width** `[~]`. Where a WAV file's frames are larger than its bits need, the
  lower bytes are looked at in sixteen places. Empty: whole numbers in the upper bytes, also if one of the other fields
  is wrong. In use: floats that call themselves whole numbers, as old programs are said to have written them, or
  numbers that lie closely. The first are refused, the second are played as they lie.
- **Floats that a file holds as they are** (WAV, AIFF, WavPack) `[~]`: beyond 256 times full scale nothing is sound.
  Up to eight such frames in a packet become silence one by one, and each is told as a gap of its own. More of them
  make it a damaged packet, silent as a whole and faded on both sides. So a lost sector is a pause of 93 ms, and a
  song that counts to 32,768 instead of 1 is not played. Monkey's Audio has a checksum of its floats: there they are
  what went in, and only what is no sound is silent.

**A drive that goes away is waited for, and then ends the song in plain words** (24 Dec 2026 `[~]`). What is in memory
plays on, up to 32 MB of the file. A piece that cannot be read *ahead* ends nothing: it is left until it is wanted. If
it cannot be read then, it is tried three times more: at once, after a second, and two and a half seconds later. That is
less than the four seconds that are unpacked ahead, so a drive that is back by then is not heard. Each try opens the
file by its name again, because the old way to it stays dead when a stick was pulled or a network drive slept. Another
length or another time of change means another file, and that one is not read on. Meanwhile the state says `waiting`,
and the player shows "waiting for the drive".

After that the song ends with "The file cannot be read.", and the drive is asked for nothing more, because one that is
gone may take seconds for each answer. Every search ends where the file cannot be read. MP3 and AAC went on byte by byte
until then: 5 MB that another program had locked took 61 s. A file that cannot be read while it is opened is not opened
at all, whatever could be made of the rest.

- *A jump* that is asked for while a deck waits comes when that is over, 3.5 s later at most.
- *Not built:* tries for a file that is not there when it is opened. It is told at once.

**Whoever stops waits for nothing** (24 and 29 Dec 2026 `[~]`). Everything that can take long reads, so the stop is
asked for in one place: each deck and each measurement reads through a `Stoppable` (`io/reader.h`), and once it is
stopped nothing of the file can be read. That ends the longest search within the 32 KB it has in hand, and none of
them has to ask by itself. The next song, a jump into another part, the end of the engine and `Measure.stop()` stop it.
What was found out since then is thrown away, so no song gets shorter by it. The engine tells all its decks before it
waits for one.

A read may hang inside the system itself, for half a minute and more on a network drive that is gone. So each file has a
thread that asks the system for it (`io/file_thread.h`): to open it, to read, to close it. Whoever has stopped gives it
a tenth of a second. Windows is told meanwhile to end what hangs (`CancelSynchronousIo`). Linux ends such a read only
together with the program, so there the thread is left behind; it keeps the file, and ends when the system comes back.
The reason is then "stopped", never "damaged", and nobody hears it. It costs a thread's beginning for each file, 0.14 ms
here, and under a microsecond for each piece of 256 KB. A jump still waits for a read that hangs, and the state does not
say `waiting` before the system has given up.

A drive that stays away may keep such a thread for good, so there is a limit for each drive (`FileDrive::kMostLeft`,
`io/drive.h`): once eight are left behind on one, every further file there is told at once as one that cannot be read
now, until one of them has ended. All other drives go on `[~]` (2 Jan; before, the limit was the whole program's, and a
music folder on a network drive that had gone away would have silenced the good ones too). Which drive a file lies on is
told from its name, for one that is gone would not answer that either: on Windows the computer of a network path, else
the letter; on Linux the place where the disk is mounted, and each network folder a desktop has opened by itself. A link
to another drive counts where the link lies.

**No search goes on for ever** (24 Dec 2026 `[~]`). A made file could be searched nearly without an end: 512 KB of false
FLAC heads took more than 75 s, and the list waited for that song. `Stoppable` counts the bytes that one search is
given, not its time, so a slow drive makes no good file bad. After 64 MB and 32 times the file's length it is told as
"Too much of the file is damaged." What was found begins the count anew: an unpacked packet, a jump, a whole FLAC frame.
The last one is needed because a frame of silence has 14 bytes and costs 16 KB to look at.

**The song that is heard comes before a look at its next part** (24 Dec 2026 `[~]`). A deck with nothing else to do
opens the part behind its own to learn how long it is. That could take longer than the sound that is ahead. Now a jump
ends the look, and so does sound of which only half is left. In the second case this deck does not look again: the
part's own deck will find out.

**A small file cannot ask for much memory** (24 Dec 2026 `[~]`). An MP4 can say in twelve bytes that it has 8 million
packets of one size. It is believed up to the file's own length. The code books of a Vorbis stream are counted
(`codecs/vorbis_books.h`) before the library sees them: more than a million words together are refused, and encoders
come to some ten thousand.

- *Not built:* silence in Monkey's Audio in pieces. One packet of the longest kind holds 10 million frames and takes up
  to 160 MB for a moment, silent or not. Pieces would change what a decoder and the track say to each other, for a made
  file only.

**One wrong bit in ALAC with one channel stays unnoticed** (24 Dec 2026). ALAC has no checksum. In a pair of channels
a sample that leaves its range shows the damage; alone, a sample is wrapped into the range, as in Apple's own decoder,
and the encoders count on that. The share of wrapped samples was to be the bound. It was measured with packets made as
Apple's and FFmpeg's encoders make them, and with every bit of the predictor's fields wrong once:

| A packet of one channel | Wrapped samples, at most |
| --- | --- |
| Ordinary recordings | none |
| A song at full scale; drums at full scale | 3.8 %; 12 % |
| A song that is clipped 8 times over; 50 times over | 24 %; 32 % |
| White noise at full scale | 52 % |
| Square waves near full scale, as in music of old computers | 86 to 100 % |
| **Loud noise out of one wrong bit** | anything from none to 99.9 %. A tenth of them have less than 0.3 to 11 % |

Both reach from one end to the other, so every bound would either silence honest music or let the noise through, and no
real file may ever lose a packet. The other fields say nothing either. What stays is noise near full scale, below the
limiter and the volume, for one packet: 93 ms, in files with one channel and in the centre and bass of surround.

### AAC: a decoder of our own

The operator asked on 23 Dec 2026: "could we not use FFMpeg as a matching bar for known formats and cover parity that
way if it should be byte identical? Would this still not let us work around AAC?" The lead settled it so: FFmpeg judges
in the tests, and AAC is unpacked by us.

- **AAC-LC is written** `[~]`, in MP4 by the reader ALAC has proven, and in plain ADTS files. Three small files:
  `aac_channel` turns a channel's bits into its spectrum, `aac_codec` joins pairs and knows the speakers, `filterbank`
  makes sound of it. It computes in float64. It is written from the published format, not from FFmpeg's or FDK's source.
- **Its tables come from libxaac** (Apache 2.0, read first): the code books and the widths of the bands, which no
  formula gives. Only its tables were read, no code. The build refuses a book with a missing or a double code. The
  licence and the notice travel with the module.
- **Two proofs that do not lean on each other.** In our own test, packets are drawn at random with every tool in every
  mixture, which no encoder does, and the sound is held to the standard's formulas, computed as they are written. And
  FFmpeg judges files of six encoders (FFmpeg's of two ages, Fraunhofer's, FAAC, Microsoft's, Apple's) at all usual
  rates and from one to eight channels.
- **Noise substitution is random by design.** Ours is drawn from the packet's place, so a jump gives the same noise as a
  straight reading. Most encoders use it at low bit rates and do not say so. The judge finds out from the file: it has
  our decoder unpack it twice, with other noise the second time, and what differs then is noise. There FFmpeg's sound
  may be as far from ours as our two are from each other, and must be as loud. Everywhere else it is held to the
  samples.
- **Speakers:** the arrangements with a number, and those a file describes element by element.
- **HE-AAC v1 plays** `[~]`, in MP4 and in ADTS, in mono, stereo and six channels: [how, and what was
  found](07_HE_AAC.md#what-steps-5-and-6-found).
- **v2 plays in stereo** `[~]`, by [a way of our own](07_HE_AAC.md#what-step-8-found): each band lies where the file
  puts it, and how wide it sounds is missing. The state and the measurement say so from the opening on: `not_played` is
  then `"width"` ([when](07_HE_AAC.md#what-step-7-found)). It is no fault and not how a song ends. Many HE-AAC files do
  not announce themselves, so the first five packets are asked, not only the header. What else an AAC file is, and what
  its encoder leaves behind each packet, the first two tell, as before. One packet alone decides nothing: it may be
  damaged, and then the song plays without it. No packet is larger than 6,144 bytes; one whose table claims more counts
  as damaged.

### Gains: the format's and the host's

A gain that belongs to the format is part of unpacking and is always applied. Every other gain is a wish about loudness:
the container passes it on, and only the host decides whether the mixer uses it ([below](#loudness)).

| Format | Always applied | The host's choice |
| --- | --- | --- |
| Opus | the header's output gain | `R128_TRACK_GAIN` and `R128_ALBUM_GAIN` (measured on top of the header's gain), ReplayGain tags |
| MP3 | the gain inside each frame, also where mp3gain has rewritten it | ReplayGain in the LAME header, ID3 or APE tags |
| AAC in MP4 | the gain inside each packet | ReplayGain tags, Apple's Sound Check, the stream's own loudness and range hints |
| ALAC in MP4 | none | ReplayGain tags, Sound Check |
| Vorbis | none beyond the packets | ReplayGain tags |
| FLAC | none | ReplayGain tags |
| WavPack | the scale of float samples | ReplayGain in APE tags |
| Monkey's Audio | none | ReplayGain in APE tags |
| WAV, AIFF | none. Float samples above full scale stay as they are | ReplayGain in an ID3 chunk, a broadcast header's loudness |

## 3. Sample formats

- **A deck keeps the file's own samples:** 16 bit, 24 and 32 bit (both held in 32), float32 or float64.
- **From the mixer on everything is float64.** It holds every 8 to 32 bit integer and every float32 exactly, so there is
  no separate "bit-perfect" path to keep true: with nothing switched on, the numbers that come out are the numbers that
  went in, and a test compares them bit for bit.
- **A stage that is neutral is not run.** Dither is added only when something was changed or bits are lost, and only at
  the very end, at the output's depth. The processor's "treat tiny numbers as zero" mode stays off: it changes bits.
- **Whether a number needs dither is known, not guessed.** Beside every frame of a take stands how many bits hold it:
  the track's own depth, or "computed". So a fade is dithered and the frame behind it is not, 16 bit sound on a 24 bit
  output never is, and 24 bit sound on a 16 bit output always is. The state says whether every number that went out last
  was the file's own (`pure`): the player can show "bit-perfect" and mean it. On a device used alone, at full volume and
  with nothing changed, a song comes out as its decoder gives it, number by number; [the judge](#building-it-on-github)
  asks that of every undamaged file it has.
- **The dither is plain:** two random numbers added up, one step to either side, new for every sample and channel. The
  error then has nothing to do with the music. Measured: its mean within 0.001 of a step, its strength the same to 1 %
  wherever the number lies. An output of 32 bit floats gets none, because its rounding lies 150 dB below the sound
  itself.
- **Other speakers:** where the output has other speakers than the track, each channel goes to the same speaker, or to
  the ones beside it with the weights of ITU-R BS.775 (each 3 dB down). The bass channel is left out when there is none
  for it. If the sum could pass full scale, all of it is made quieter alike: 5.1 on two speakers by 7.7 dB, so nothing
  is ever cut off. One channel plays from both sides, and this map makes nothing up for speakers the track knows nothing
  of: that is [upmixing](#the-speakers-one-stage-behind-the-ring), a stage of its own and off by default. **The 7.7 dB
  stay** for a song nobody has measured. The cure is not to let it clip: once [the pass over the
  song](#measuring-a-song) has found how high its mixture really goes, it gets back all that has room.
- **A float that is no sound** (not a number, endless, or more than 256 times full scale) becomes silence where the
  mixer takes it. One of them would otherwise silence every filter behind it for good. The render thread looks once
  more, for not a number alone: nothing is known to make one, but in 32 bits it would be full scale.
- **The format description** is one record, used for files, engine, outputs and ring: rate (up to 768 kHz), channels (up
  to 32), layout (the Windows speaker mask, or "no layout"), kind of number, bits that count, bits it is stored in, and
  one mark: *must not be altered*.
- **Channel order is always the Windows order.** Each codec's folder turns its format's own order into it.
- *Why:* one path is simpler than two and cannot drift apart. Float32 would fail on 32 bit files (audit F11).
- *Keeps open:* other weights, noise shaping, DSD and digital passthrough to a receiver
  (the "must not be altered" mark switches every stage off).

### Loudness

Songs are brought to one loudness by what their files say of themselves (ReplayGain), if the user wants that: per
**track**, per **album**, or **off**. Built as part of the host's `sound` record `[~]`.

- **One level for all tags:** that of ReplayGain, -18 LUFS. Opus' own tags count from -23 LUFS and get 5 dB; a LAME
  older than 3.95 counted from 83 dB and gets 6 dB; a file that names its own reference is taken at its word.
- **Which tag counts,** the first that is there: Opus' own (`R128_*`), ReplayGain (APE before ID3, because programs that
  change an MP3's own gain correct the APE tag), ID3's volume frame, a broadcast header, MP4's loudness box, Apple's
  Sound Check, the LAME header. Wanted per album and only the track's gain is known: the track's is used, and the other
  way round.
- **Nothing is ever cut off,** which means (lead, 24 Dec 2026 `[~]`): no sample leaves the core above full scale. A song
  is raised only as far as its highest sample then lies 1 dB below, because tags seldom count what lies between two
  samples (EBU R 128 keeps the same 1 dB). A song whose tags name no highest sample is made quieter and never louder.
  - **A highest sample takes back all that a raise adds, and beyond that 3 dB at most.** What then still goes over full
    scale is held by the [limiter](#the-limiter), for the few milliseconds it lasts, instead of making the whole song
    softer, which was up to 12 dB for one sample. Honest songs that go so high (lossy files, up to about 2) are loud
    masters. They are made some 9 dB softer anyway, and nothing of them reaches full scale then.
  - **No song is raised by more than 20 dB,** for the ear as for the picture, whatever its tag and the listener ask for
    together. A tag that says +40 dB is wrong, and the limiter would hold the song at full scale without a pause.
- **A highest sample above 4 counts as none** (24 Dec 2026 `[~]`; `kHighest` in `base/loudness.h`). That is 12 dB above
  full scale, where no song goes: sound that was packed with losses comes to about 2. What says more is one damaged
  place that was measured, or a tag that counts in another scale, and it made the whole song softer: one frame of an
  MP3 with one wrong bit, 14.7 dB. The song now gets the gain that its loudness asks for. The limiter holds the place
  itself.
- **Nothing is guessed.** A song without tags keeps its level. The state says which gain is used, from which tag, what
  it asks for, what is done, and whether the highest sample held it back or is not known.
- **5.1 on two speakers** begins 7.7 dB down, so that no mixture can be cut off (section 3). What a loudness gain takes
  away is taken from those 7.7 dB first: a song that is to be 8 dB quieter gets exactly those 8 dB, not 15.7. More than
  that no tag allows, because none says how high the *mixture* of six channels goes, only how high one channel does. A
  measured song says it: then the rule gives way to the real number, with levelling and without it. That number only
  ever gives back. However high it is, by a damaged place for instance, the song is never softer than one that nobody
  has measured (24 Dec 2026 `[~]`).
- **Between two songs of unlike gain** the level has to go over, or it clicks where the music goes on. Around such a
  join **no frame ever gets more than its own song's gain:** the one with more gives way. Down it goes in the last 30 ms
  of the song before; up it goes in the first 5 ms of the new one. So the end of a loud song is never raised to a soft
  one's gain. At equal gain, and per album, nothing happens. Measured on one song after the other, each levelled by
  itself, the highest value in the last 30 ms: a master at -8.5 LUFS before a song at -35.6 gives 0.30, as it does
  without a join. When the level still went up there it was 1.00, in the limiter.
  - *Why 5 ms, on a curve without corners:* 80 of the hardest attacks in the ten recordings, put on the new song's very
    first frame, and tones through the join, 6 and 20 dB up. An attack loses 0.5 and 0.7 dB of its first 10 ms and
    nothing of its highest place (the middle of the 80; the worst lose 1.9 and 3.4 dB). The click lies 57 and 52 dB
    below a tone of 100 Hz, 97 and 92 dB below one of 1500 Hz. 10 ms cost the attack 1.6 and 2.9 dB; a straight line of
    30 ms costs 4.4 and 10.8, and one of 5 ms clicks 9 to 16 dB louder. A song that begins in silence loses nothing.
- **What we have measured ourselves counts as a tag does, below every one of them** (source `measured` in the state).
  Where a file has any loudness of its own, that one holds. A song that names only its own loudness is not levelled by
  a measured album's.
  - **Where both speak, a wrong tag gives way** (24 Dec 2026 `[~]`). If the tag's gain is more than 6 dB above the
    measured one, the measured one counts, for the ear and for the picture. No two honest ways of measuring are that
    far apart. A tag that is softer than what was measured holds: at worst the song is too soft. Of the two highest
    samples the higher one counts.
- **A song keeps its gain from its first sound to its last.** Numbers that come before anything of it was heard count
  as if they had come with it. Numbers that come later count for the ear when it is played again, and
  [for the Visualizers](#what-the-visualizers-hear) at once.

### Measuring a song

Built `[~]` (`native/audio/src/measure.cpp`, `src/sound/meter.cpp`, `weighing.cpp`). `Measure(path, places).run()` goes
through a song once and gives everything there is to know of its sound. It runs without Python's lock, without an engine
or a device, and `stop()` ends it at once, whatever it is at. Whoever calls it waits; the work itself stands back behind
all other threads. `behind` says whether it could: where the system does not allow it, whoever has more songs waits
until nothing plays. With no thread left for it nothing is measured and that is raised; it is never done by the caller,
in front of the others `[~]` (2 Jan).

| It gives | How |
| --- | --- |
| `loudness` | of the whole song, in LUFS: ITU-R BS.1770 and EBU R 128, with both gates. None if no part is loud enough, or the song is shorter than the 0.4 s that the standard weighs |
| `peak` | the highest value, between the samples too: at four times the rate below 80 kHz, twice below 160, else the samples |
| `mixture` | how high the song goes on two speakers when every channel has its full weight. The same as `peak` in stereo |
| `waveform` | the lowest and highest value at so many places, 1000 if nothing is said, in 127ths of the peak |
| `hash` | BLAKE2b, 128 bits, of all packets as they lie in the file. Another name or other tags change nothing of it |
| `line` | two bytes for every half second: how loud it is to the ear and its highest value, -70 LUFS or dB of full scale and 0.3 for each step. [Night Mode](#night-mode) is planned from it |
| `voice` | two bytes for every fiftieth of a second: how high the leading voice sings and how surely somebody does, 24 kB for four minutes. [Voice Boost](#voice-boost) goes by it |
| `beats` | None, or `times` in ten-thousandths of a second, `places` in the bar, `clear` (clearly heard from 128 on, which is not how right it is), `bar`, `sure`, `speed`, `pulse`: the [beat map](#a-beat-map-per-song). The voice's line is found with it; nothing else goes by it yet |
| `blocks` | how many pieces of 0.4 s were how loud, in 1000 steps of 0.1 LU: 4000 bytes, most of them 0 |
| `frames`, `format`, `codec`, `not_played`, `gaps`, `fault`, `reason` | as the engine's state has them |
| `measured_by` | the number of the way it was measured. `runtime_info()` has the one of today |

- **It hears what is played:** the core's own decoders, all [parts of a song](#a-song-of-several-parts), without the
  encoder's delay and padding, silence where the file is damaged. Of a song that breaks off it measures what is there,
  and the waveform is silent behind that, as far as the file says how much is missing. A WAV or AIFF is always as long
  as what is in it. It knows no ranges inside a file, because the core has none yet; a cue sheet's tracks will need it
  to begin and end at a frame.
- **An album's loudness** is `album_loudness([blocks, ...])`, from the songs' `blocks`, without unpacking anything
  again. All pieces of all songs together, as the standard counts them, within 0.05 LU of the exact sum.
- **One channel counts from both sides,** 3 LU more than the channel alone, because that is how it is played. FFmpeg
  says "dual mono" to it.
- **Low rates:** the standard gives its two filters for 48 kHz only. Ours are the same analogue filters made for the
  song's own rate, within 0.06 dB from 16 kHz on. At 11 and 8 kHz they are up to 0.2 dB off near the end of the band.
- **What is kept of it says by which way it was measured** (audit of HE-AAC, 12): the core gives a number,
  `measured_by`, and a change of what a decoder makes of a file, or of what is measured in it, raises it (`kMeasuredBy`,
  `src/measure.h`). It became 2 when HE-AAC v2 played in stereo: the same hash had other peaks then, and a lift that
  Night Mode planned on the old ones would be too high. It is 3 since MP3's checksums are read, 4 since the voice's line
  is measured, 5 since that is right more often, 6 since the beats are found, and 7 since the line is decided with them.
  A song with a lower number than `runtime_info()` gives is measured again when it is next in the queue.
- *Keeps open:* the range of loudness (LRA) needs pieces of 3 s, a second histogram beside this one.

**What it takes,** a song of four minutes in stereo on one core of GitHub's machines, Linux and Windows. It reads the
file once from end to end, and nothing twice:

| Format | 44.1 kHz, 16 bit | read | 96 kHz, 24 bit | read |
| --- | --- | --- | --- | --- |
| WAV | 0.3 and 0.5 s | 42 MB | 0.5 and 0.8 s | 138 MB |
| FLAC | 0.4 and 0.7 s | 18 MB | 0.8 and 1.4 s | 72 MB |
| WavPack | 0.5 and 0.9 s | 19 MB | 1.0 and 1.7 s | 80 MB |
| ALAC | 0.6 and 1.3 s | 18 MB | 1.2 and 2.4 s | 80 MB |
| Monkey's Audio, High | 1.1 and 1.8 s | 16 MB | 2.4 and 3.6 s | 66 MB |
| Monkey's Audio, Insane | 3.3 and 5.2 s | 15 MB | 7.5 and 10.2 s | 65 MB |
| MP3, 320 kbit/s | 0.4 and 0.6 s | 10 MB | | |
| AAC, 256 kbit/s | 0.6 and 1.4 s | 7 MB | 0.8 and 1.6 s | 7 MB |
| Vorbis | 0.5 and 0.8 s | 4 MB | 0.8 and 1.2 s | 7 MB |
| Opus, 160 kbit/s, 48 kHz | 0.7 and 1.1 s | 5 MB | | |

The measuring itself is 0.3 to 0.5 s of it at 44.1 kHz, the rest is unpacking. Six channels take 1 to 2 s. The
operator's computer is as fast as the first figure: 0.4 s for WAV at 44.1 kHz, 0.7 s at 96 kHz, and what it read was the
size of the file, in pieces of 256 KB. A slow disk that gives 100 MB a second needs less than a second for all but the
largest, so the processor decides.

**What the host does with it** (step 5):

- **The next song of the queue** is measured as soon as it is known to be the next one. The slowest kind takes ten
  seconds, so its numbers are there long before its turn, and it comes at the right loudness from its first sound.
- **A song chosen cold** starts at once, and its measurement with it. Nobody waits for it: a click must be heard.
  - The ear gets it at its own level this one time, to its end. Chosen while the player stands, or not heard yet for
    another reason, it gets the number.
  - The picture gets it at its own level for one to two seconds: as long as the measurement takes,
    and the half second the core is ahead. Then it goes over to the right one, once.
  - From the next time on the library knows it.
  - It is not held back for the number (decided 24 December). With all songs levelled a loud master is some 9 dB louder
    than its neighbours that one time. The other way would delay every first click by up to 0.7 s.
- **One measurement at a time,** on one thread of its own at normal priority, below the sound's. When the listener goes
  on to another song before it is done, it is stopped, so clicking through twenty songs does not read twenty files.
- **Never a pass over the whole library unasked.** What nobody plays is not read, unless the listener starts such a pass
  themself ([drives](Verification.md#0a5a-the-operators-sound-and-drives)).
- **Playing beside it** stays whole: songs measured one behind the other as fast as they go, 15 to 25 of 20 s each
  second on one core, and no late frame, no wait and no breach on the render thread while another one plays by the
  clock.

### What a file says of itself

Built `[~]` (`native/audio/src/probe.cpp`, `src/containers/song_notes.cpp`, `picture.cpp`, `tags.cpp`). `Probe(path,
cover=False).run()` opens a file as the player would, all its [parts](#a-song-of-several-parts), and plays nothing of
it. It gives title, artists, album, album's artists, track and disc and of how many, date and year, genres, composers,
comment and the cover; and of the sound its length, format, codec, bit rate and why it cannot be played. It runs on the
thread that calls it, without Python's lock, an engine or a device, and `stop()` ends it at once.

- **The one reader of tags.** The listener for these notes stands beside the one for the loudness, in the same reader of
  each kind of tag. When a song is played nobody listens for them, and the file is read as before: the same bytes for
  each of the ten kinds of files, plain, with notes and with a cover, and every sample the same out of the builds before
  and after (29 Dec; `.artifacts/evidence/media/audio_probe/20261229_playing_is_the_same/`); the audit compared 1980
  more files with whole and damaged tags). What plays otherwise is odd: an AIFF that was never finished, which was
  silent; ID3 text whose coding no standard knows; FLAC with two blocks of comments.
- **By convention, not by one program's habit** (operator, 29 Dec; [the rule](Library.md#52-artwork-and-metadata)).
  `artist` is how somebody is credited, in one text ("One feat. Two"), and `artists` the single names; the same for the
  album's artists. The names come from `ARTISTS` where a tagger wrote it, in the tag the credit stands in; else from the
  artist field, parted at ";", which taggers write between names. Genres and composers are parted there too.
- **Nothing is guessed.** "/" and "," stand in names: "AC/DC" and "One, Two" stay one name. Only in a list of names is
  "/" taken for a joint, and only if the credit shows each part of it: "AC/DC/Two" beside "AC/DC feat. Two" are two.
  What nobody has written is empty. ID3's numbers for genres become their words.
- **Also told:** what title, artist, album, album artist and composer are sorted by, when the song came out first, and
  whether the album is a compilation: under the names MusicBrainz Picard writes, in each kind of tag.
- **What hangs on a song beside its names** `[~]`: the loudness its tags tell, a rating, moods, whether there are
  lyrics, and MusicBrainz' numbers for the recording, its place on the release, the release, all its editions and the
  artists. The words of the lyrics are not handed on.
- **A rating is one scale from 1 to 100,** 20 for a star. ID3 has one byte, and every star a stretch of it, as Windows
  reads it: 1, 32, 96, 160 and 224 begin one. The bytes of MusicBee's and MediaMonkey's half stars (13, 54, 118, 186,
  242) and of Picard's whole ones (51, 102, 153, 204, 255) are known as such, whoever's address stands beside them.
  Elsewhere a number with a point and up to 1 is a share of all there is, as Picard writes it; up to 5 is stars, halves
  too, and the rest is taken as it is. `FMPS_RATING` is the finest and comes first, then `RATING`, then one that carries
  a name, as `RATING:me@home`.
- **Several tags fill each other up,** note by note: first the format's own, then ID3, then an APE tag, then the chunks
  of a WAV or AIFF, and last the old ID3 of 30 letters.
- **Letters.** A tag that names its coding is believed; one that calls itself UTF-8 and is not gets a mark for every
  fault. Where the tag names none, or Latin-1, good UTF-8 is taken as such and all else as Windows' Western letters.
- **The cover** is the front one, else the best there is: JPEG, PNG, GIF, WebP or BMP by its own first bytes, up to 32
  MB. Its size in pixels comes from its head, and its bytes are read only if they are asked for. In Ogg it lies among
  the notes, in one long packet. Its pages are all of one size, as every program makes them, so the place of each is
  computed and a page is read only when somebody looks at what is on it. It is believed with its checksum and its number
  in the row. Where the pages are not alike the packet is read whole.
- **It has limits:** 64 KB for a text, 100 texts of a kind, a megabyte in all.
- **Damage:** what is whole in a damaged tag is told. A page of Ogg has a checksum: one wrong byte in it, and all its
  notes are gone. Inside a cover that is stepped over nobody notices it, and the notes are told.
- **It reads little** `[~]`: a file's beginning and its end, mostly two to four pieces of 64 KB, and `read` says how
  much it was. 200 made-up files of every format have a ceiling together (`tests/test_smp_probe.py`); the core before
  (ABI 20) took twice as much.
- **A file that stores its length nowhere gets an estimated one** `[~]`, and `estimated` says so: a bare AAC stream, an
  MP3 without its encoder's notes. Notes that only the file's end does not agree with still know how long a frame is on
  the average. Else the frames in the first 64 KB tell it, and 32 KB from the middle. Is the rate constant there and
  here, that is right to a frame or two. If not, four more places are looked at: in a model of songs of 260 seconds that
  begin softly and change their rate the estimate is off by a tenth in half of them and by a third at worst, where the
  beginning alone said up to six times the length. One of less than 64 KB, or with something else among its first
  frames, is read through. An MP3 that has one channel for longer than that and two later is called one of one channel.
  **What is played or [measured](#measuring-a-song) is never estimated.** A FLAC without its length says none.
- **The sound seen from outside** `[~]`: `codec`, `format`, `frames` and `packed`, the bytes the sound takes. No other
  tag changes any of them, not even an estimate, so a library knows a song again by them.
- **`read_by`** is the way a file was looked at, as `measured_by` is for measuring: when it rises, a file has more to
  say than was asked then.
- **It does not tell that a file is cut short.** Only playing or [measuring](#measuring-a-song) it finds that.

On every build on GitHub a judge writes the same notes with FFmpeg, and on Linux with the formats' own programs, and
lays the core's reading beside FFmpeg's (`native/audio/judge_notes.py`). What was asked for is the measure; FFmpeg is a
second reader and joins names or leaves notes out. The sort names, the first date and the compilation have our own tests
only.

### A beat map per song

**Next in the whole plan** (operator, 30 Dec). Improve the finder first. The [beat map
audit](../../Audits/Beat_Map_2026-12-31.md) records the working set, failures and test methods. A map may already help
Voice Boost. **Keep it out of visualizers until the independent check passes.** External sound such as a browser or
Spotify always stays live.

**How it works.** One measurement pass returns beats, bar positions, clarity, speed confidence and a pulse.
`OnsetFinder` samples changes in three frequency bands at 200 Hz and notes at 50 Hz. `findBeats` weighs tempos,
fits a clock or follows a changing beat, and uses bass and note changes for bars. Only the winning non-clock
sequence can be repaired. At least eight successive beats must share a displacement, half the beats must lie on
the principal phase and 85% on its quarter subdivisions. A clock can carry a quiet introduction. A song without
enough evidence gets no grid. [Voice Boost](#voice-boost) compares up to 15 similar places using the beat timings.
Those matches give no verse or refrain labels.

**Which timing counts.** Use the delivered `pulse`. Below 72 BPM insert midpoints. From 144 BPM take alternate beats, or
the first of each three-beat bar. A fixed clock within one 5 ms onset sample of either boundary over its whole span
takes the boundary value. Half and double counts agree only when phase and meter agree. From revision 9 on `pulse` is
silent where the song does not bear the beats out, and a part in another tempo has its own density. Behind a cut the
beats go on with the song, but a first or last part that lies on a quarter, a half or three quarters of the beat is
silent, because an introduction beside the beat sounds the same
([why](../../Audits/Beat_Map_2026-12-31.md#revision-9-each-stretch-has-to-be-borne-out)). Neither `sure` alone nor
`speed` certifies a stretch, and `clear` is no confidence: nobody may weigh by it. Never ask listeners to correct a map.
Keep all timing relative to the sound being heard, including the player's half-second lead. See [Visualizer
reactivity](../../Guides/Visualizer_Reactivity_Authoring.md), section 2B.

**Remaining checks**

- [ ] Test local confidence on a displaced rhythm, a real phase change, a breakdown, a restart and a tempo change.
  Require agreement with an independent detector and stability after trimming, re-encoding and a small speed change.
  Test alternate-beat phase and meter explicitly. Withhold uncertain stretches. Use the library for contradictions,
  never as its own timing reference.
- [ ] Verify marks by ear against clicks, including hand-played music, 3/4, six beats per bar, weak drums and varying
  tempo. Check drift independently of the finder. Score raw beats, bars and actual pulse separately. Match once within
  70 ms. Require 99% within 10 ms on made songs, median 95% on recordings, none below 80% unless unsure and absolute
  mean offset at most 10 ms. Report half and double counts separately.
- [ ] Have an independent reviewer test untouched marks. **At most one wrong map per fifty declared sure.** Include
  coverage and wrong accepted stretches. Keep the reviewed work sets out of this decision. Tried on 2 January and [not
  reached](../../Audits/Beat_Map_2026-12-31.md#the-audit-of-2-january): 2 wrong of 33 sure on fresh sound (2 to 20%).
- [ ] Measure the added cost against 0.5 seconds per four minutes and a few kB per song. Test cancellation during
  the period search and extend the short 90 Hz load checks to long songs and rapid track changes.
  Check that late map delivery never stalls a frame or changes the sound abruptly.

**Visualizer Feed (SMP player only, operator 31 Dec).** Direct uses live sound and stays the default. Direct with
beat help is the proposed middle choice, adding only independently verified beats to live sound. Beatmaps & Steady
Pulse uses verified timing and a steady pulse for absent or unsure passages. Both assisted choices wait for the
accuracy check. Change the default only with proof and explicit operator approval. The stored waveform has about
1,000 points per song and cannot supply hits.

### The limiter

The last stage of the mixer: whatever stands before it, no sample leaves it above full scale, and what the sound does
*between* two samples hardly passes it. Built `[~]` (`native/audio/src/sound/limiter.cpp`, `true_peak.cpp`). Without it
an output of whole numbers would cut off what two loud songs reach in a crossfade (up to 3 dB too much), what a loud
song reaches between its samples when its rate is converted, and what many MP3 files hold above full scale. A device
draws a curve through the samples, and cuts that off as well.

- **What lies between the samples** is worked out as [the pass that measures a song](#measuring-a-song) does it, by the
  same owner: at four times the rate below 80 kHz, twice below 160, above that the samples only. The method is the
  standard's (ITU-R BS.1770-4, annex 2). The filter is ours: 24 numbers for each place where the standard's example has
  12, because that one reads up to 0.17 dB too high and at 20 kHz 3.5 dB too little.
- **Sound that stays within full scale is not touched,** bit for bit, also where it reaches full scale exactly. The
  stage then only looks. The filter reads a tone up to 0.065 dB too high, so it is believed only from there on. That is
  no promise for noise: of 600 sounds just within full scale 2 were turned down, by 0.12 and 0.17 dB (audit, 28 Dec).
- **On a device used alone** a song that nothing has changed keeps its own numbers. Only a sample that is too high
  itself is held there; what lies between two is the song's own affair, also in front of its first frame. With the
  smallest change, a volume below full or a crossfade, it is looked at like everywhere else.
- **It looks ahead 5 ms and turns down in time.** A quarter of a millisecond of that goes to the filter; below 4.8 kHz,
  where 5 ms are too few frames for both, it looks 24 frames ahead. Before a place that is too high the level goes down
  over the rest in a smooth curve, so nothing clicks and nothing is cut off. All channels get the same level, so nothing
  moves in the room.
- **It comes back at two speeds.** Behind a single peak most of the way within 50 ms, so nobody hears a hole; where the
  sound has been too loud for a while with 0.4 s, so the level does not go up and down with every beat. After that it is
  out of the way entirely, not almost: a quarter of a second behind a single peak that was 3.5 dB too high.
- **What was too high ends 1/8192 below full scale,** so dither still fits above it.
- **It delays nothing.** The 5 ms lie inside the half second that the mixer is ahead: a frame is heard at exactly the
  place the state names. It only needs 5 ms more of the track to be read.
- **After a change of the future** the same music comes out with the same numbers, to the last bit: what the limiter
  remembered at every frame that is mixed ahead is kept, and it goes on from there.
- **The state counts** the frames it has made quieter (`limited`), and they are not `pure`. ReplayGain and the
  equalizer's own pre-gain keep it idle; it is the net below them, not a loudness effect.

How far sound passes full scale between its samples, in decibels, before and now. Tones 3 dB too loud from 100 Hz to 20
kHz, and a computed song that was cut off at full scale:

| Rate | Tones | Song |
| --- | --- | --- |
| 44.1 kHz | 2.98, now 0.17 | 2.78, now 0.32 |
| 48 kHz | 2.98, now 0.17 | 2.69, now 0.23 |
| 96 kHz | 0.69, now 0.14 | 1.18, now 0.07 |
| 192 kHz | 0.17, now 0.17 | 0.64, now 0.64: far above what anybody hears |

The worst steady tone up to 20 kHz (17.6 kHz at a rate of 44.1) goes 0.43 dB beyond; noise and hard cuts up to 96 kHz go
0.4 to 1.6 dB, where it was 2.5 to 7.3 (audit, 28 Dec). Nobody hears any of it.

What it does to music (28 December: the ten recordings, in mono, and the five published HE-AAC songs):

| The songs | Turned down | Highest place behind it |
| --- | --- | --- |
| as they are | none | below full scale |
| made louder until their highest sample is at full scale | three of them, once each: at most 0.24 % of the song, 0.55 dB, 67 ms. Before, none | 0.07 dB above, where it was 0.54 |
| 3 dB too loud in their samples already | all, as before: for at most 1.3 % of the song more, never 30 ms longer at a stretch, and by up to 0.55 dB more | 0.09 dB above, where it was 1.02 |

What it adds to a tone 3 dB too loud lies 53 dB below it at 50 Hz, 106 at 100 Hz and more than 150 from 1 kHz on.
Cutting off adds 17 dB below.

| Milliseconds of one core for a minute of stereo | 12 dB below full scale | 1 dB below | 3 dB too loud |
| --- | --- | --- | --- |
| 44.1 kHz | 2.9, now 10 | 2.9, now 50 | 53, now 96 |
| 48 kHz | 3.1, now 11 | 3.1, now 55 | 58, now 105 |
| 96 kHz | 7.4, now 22 | 7.9, now 58 | 116, now 154 |
| 192 kHz | 13, now 45 | 13, now 44 | 232, now 248 |

So loud music costs a thousandth of a core now where nothing has to be done to it. Asking for every 64 frames instead of
every 4,096 whether anything there can be too high would halve that; nobody has needed it.

## 4. Three clocks

| Clock | Counts | Changed by |
| --- | --- | --- |
| **Track position** | frames of one track, at the file's rate | seeks, joins, playing speed |
| **Stream position** | frames of finished sound, at the output's rate. Silence while the player stands is not counted | nothing. It goes on when the output was let go and is opened again, and starts at 0 only for another format. Each opening has a number of its own |
| **Heard time** | the moment a stream position reaches the ear | the device, measured |

- **The render thread writes one clock record** with every period: this stream position is heard at this time, at this
  measured pace, up to this position, where the sound will stand as far as is known; since which position the pace has
  been true, so nobody looks further back with it; and the play or pause fade: where it begins, how long it lasts, from
  which level to which. Everyone computes from it. Nobody asks for the position on a timer. A clock that has reached
  the position where it stands means silence.
- **The time is the computer's own steady clock** (QPC; `CLOCK_MONOTONIC` on Linux). Python's `perf_counter` is the same
  clock, and the Visualizers' authored clock is `perf_counter`, so nothing has to be converted.
- **A short list of segments ties track to stream:** from this stream frame on, this track from this frame, at this many
  of its frames a second; none while it waits for a slow disk. A seek or a join adds a segment.
- **The device's reports are smoothed** by a small control loop, never by an average that lags, and never run backwards.
  The loop turns the clock's pace by at most 1 %, which no eye sees, learns how much faster or slower than the
  computer the device is (up to 0.2 %), and jumps forward only over more than 30 ms. Measured on pretended devices
  whose reports jitter by 3 ms and that run up to 0.1 % too fast: the clock stays within 0.3 ms of the ear. A device
  that says nothing about its place for half a second is believed to play what has left its buffer.
- *Why:* crossfades and seeks move the track and not the sound; with two numbers for one thing they would disagree.
- *Keeps open:* playing faster or slower at the same pitch (the ratio), lyrics to the word, a correction per device.

## 5. The ring for the Visualizers

Shared memory, one writer (the mixer), any number of readers. The layout is plain bytes with a version of its own, in
`native/audio/src/ring_layout.h` and `smp/audio/ring_layout.py`; a test holds the two equal. Built `[~]`, and
[the Visualizers read it](#what-the-visualizers-hear).

- **What is in it:** the sound as float32, every channel, at the stream's rate, after ReplayGain, equalizer and
  crossfade and **before the [speakers](#the-speakers-one-stage-behind-the-ring)**, Night Mode, the limiter, the
  player's volume, mute and the play and pause fade. So a song gives the same picture on every device and with every
  setting of the speakers. Each block also says which track, where in the track, what its numbers are multiplied by, the
  song's loudness when it is known, and whether a seek, a new track or a gap begins here.
- **Every song whose loudness is known is at -18 LUFS in it,** whatever the listener's gain is
  ([why here](#what-the-visualizers-hear)). It is the one thing that differs from what the ear gets before the speakers.
- **Blocks of 4096 bytes** (512 stereo frames), 2048 of them, about 8.5 MB. That is 21 s of stereo at 48 kHz, 5 s at
  192 kHz and 1.3 s of eight channels at 192 kHz, past and future together. A stream with more data than that gets
  larger blocks, so past and lead always fit. The header states the block size; no reader assumes it.
- **A block is found by arithmetic,** from the time to the stream position to the block. There are no reader positions
  in the memory, no registration and no wake-up: a reader looks when it draws, as today's worker does.
- **When a block is heard is not written into the block.** It follows from its stream position and the clock record. A
  time written half a second early would be wrong after every pause.
- **Overwritten, never waiting.** Every block has a number before and after its content. A reader that finds them
  different, or finds a newer block in its place, knows it came too late and goes on from the present. **It reads the
  number behind first and the one in front last.** The other way round looks natural and is wrong: a reader then can get
  the old block's name with the new one's sound and never knows. A test with a writer in a hurry found it.
- **Nobody waits for the header either.** While it is being written a reader goes on with the one it read before. A
  player that was killed in the middle of writing it never ends that; its clock grows too old and is silence.
- **A stopped clock means silence.** The ring still holds half a second nobody will hear when the user pauses. So a
  reader gives the sound times the clock record's fade, and zeros once the clock stands, over exactly the time the
  sound itself fades. A running clock nobody has renewed for 250 ms counts as stopped, so a dead media host ends in
  silence too. Without this rule every Visualizer would freeze on its last loud moment. It is part of the layout's
  contract for every reader, and a test of the Python reader with a control that takes it out.
- **The lead can be taken back.** After a seek or an equalizer change the coming blocks are written again with a higher
  revision. A reader that looked ahead compares one number.
- **Room for more lanes:** the header lists lanes, each with its format and place. Version 1 has one. This replaces the
  audit's F2 format, not its other rules. The reader's own conversion keeps today's reaction, so
  [no second lane at 48 kHz is needed](#what-the-visualizers-hear).
- **The fixed level constant** of audit F2 belongs to the reader, and it is one number for ever: `LEVEL`, 0.8, in
  `smp/audio/visualizer_sound.py` ([why](#what-the-visualizers-hear)).
- **The name is random** and handed out by the media host. Only the same user can open it, readers read-only. It is
  written only while somebody wants it.
- **Another stream** counts its frames from 0 again, and a number says so (`epoch`). It stays in the same memory if its
  blocks fit. If not, there is a new memory with a new name in the state, and the old one says that nobody writes there
  any more.
- *Why:* today's worker can read it with numpy and no new module, and a native reader can read the same bytes later.
- *Keeps open:* analysis in C++, a hit drawn at the moment it is heard, one fixed scale for a whole song, a recorder, a
  level meter, several Visualizers in several programs.

### How it is built, and what it costs

- **What is seen travels with what is heard.** `Finish` keeps the sound behind the equalizer beside the reel's own
  frames, and hands both out together, already at the same place. The design had the ring filled earlier, where the
  frames enter the speakers' stage. That lead would have been longer by up to 0.2 s, but every step back, warm-up and
  refused take would have needed rules of its own. Now each take has a second copy of its frames in 32 bit, with the
  same joins, fades and waits for a slow disk, and what is seen cannot differ from what is heard.
- **The newest take writes.** One that was offered counts as the future at once. If the render thread refuses it, or
  another one comes in its place, the frames from its beginning on are written again and `revision` rises.
- **The mixer copies the render thread's clock** into the header each time it wakes, which is once in each of the
  device's periods, 10 or 20 ms. The render thread itself knows nothing of the ring.
- **The memory is made by the control thread:** on Windows a file mapping in the user's session whose rights name this
  user alone, to read; on Linux a file in `/dev/shm` that only this user can read. There a player that was killed leaves
  its file behind, so the next one clears away what nobody holds any more. Files of players that live are locked.
- **The Python reader** is `smp/audio/ring.py`:

  ```python
  reader = RingReader(state["ring"])
  look = reader.heard(2048)             # the 2048 frames heard last: frames x channels, 32 bit floats, a copy
  look = reader.heard(2048, ahead=0.1)  # those that will have been, a tenth of a second from now
  song = reader.about()                 # which track, where in it, its level and loudness
  ```

  It gives silence for a player that stands or is gone. `look.open` turns false when there is another name to ask for.

| What | Measured |
| --- | --- |
| The memory | 8 523 776 bytes. The sound of a take once more in 32 bit: 0.2 MB in stereo at 48 kHz |
| What the ring costs the mixer, of one core | 48 kHz stereo 0.02 %, eight channels at 192 kHz 0.09 %, the same on both systems. It wakes no thread that did not wake before |
| One look from Python, 2048 frames | 27 us, and 30 us for eight channels: 0.25 % of one core at 90 looks a second. `about` 5 to 8 us |
| How old the clock is that a reader computes from | at most 21 ms on a real sound server |
| The place it gives, against the ear | within 0.3 ms on pretended devices |
| How far ahead the sound lies | at least 490 ms while a user with quick hands changes everything |
| What is seen against what is heard, for a song at its own level | the same numbers; -150.5 dB where 32 bit floats fade over |
| Silent after a pause | 91 ms after the wish on a real sound server, the fade and the server's own delay in it |

**What the analysis does with other rates:** it never meets one (built `[~]`, 29 December). `bar_computation.py`
spreads the bars over the transform's bins by number, and Neon Lake and the Sphere read bars as frequencies of 48 kHz
(`raw_audio_scale.ANALYSIS_SAMPLE_RATE`), so every sound comes to it at 48 kHz:

- The player's ring, whatever the song has, by its reader ([below](#what-the-visualizers-hear)).
- A sound device of another rate, at one place, `AudioCaptureBackend._to_analysis_rate` (`utils/audio_capture.py`), by
  the same filter (`utils/audio_rate.py`). The driver's packets come as they are and are cut behind the filter, once,
  into the mode's blocks; on Auto a packet is a block. So blocks come after the same packets as at 48 kHz, 16 frames
  later (0.33 to 0.36 ms, 1 ms at 16 kHz).
- A device at 48 kHz is not touched: the same call with the same array.
- Nothing old comes into new. A new stream, a rejected packet and a pause begin with a clean filter; a few frames the
  driver reports as lost do not, as at 48 kHz. A
  pause is when nothing came for 0.1 s more than the packet lasts; in the ten recordings the longest wait is 0.03 s.
- On Linux the sound server gives 48 kHz.

| A device of another rate | Measured, ten recordings, 30 s each, every mode, lined up by the filter's delay |
| --- | --- |
| 44.1 kHz against the same recording at 48 | bars at most 0.04 % apart, bands 0.26 %; 133 of 28 100 onsets missing or new |
| 88.2 kHz | bars at most 0.13 %, bands 0.19 %; 129 onsets |
| 96 and 192 kHz | bars at most 0.1 %, bands 0.1 %; 91 and 90 onsets |
| Not lined up: the same blocks, 16 frames of sound later | bars up to 21 % apart, half of all onsets others: the chance of every start |
| One packet of 10 ms, stereo | 0.07 to 0.09 ms, 0.7 to 1 % of one core; with 8 channels in blocks of 128 at most 0.27 ms. At 48 kHz nothing |

`tools/visualizer_replay/device_rate_gate.py` measures it; `tests/test_audio_capture_rates.py` holds it.

### What the Visualizers hear

Built `[~]`, 24 December. `smp/audio/visualizer_sound.py` makes the ring a source of sound like any other
(`SoundSource`, `utils/audio_capture.py`): it hands over the blocks a sound device would have delivered, and the
analysis behind it is today's, unchanged.

| What the analysis is given | The system's sound, today | The player's ring |
| --- | --- | --- |
| Rate | 48 kHz, whatever the device has | 48 kHz, whatever the song has |
| Block | the mode's own: 128, 256 or 512 frames, or the device's 10 ms | the same |
| How often | the newest block at each step of the engine, at most 90 a second | the same |
| Level | after every program's volume; the ten recordings are -19.8 LUFS in the middle | every song at -18 LUFS, times 0.8, never after a volume |
| How late | 8 to 10 ms from delivery to analysis, and up to one block; 0.35 ms more from a device of another rate | a block ends between 4.7 ms ahead of the ear and 5.6 ms behind it |

- **One source at a time,** the system's, a recording's or the player's. A change while the Visualizer runs is one step
  on the capture's own lane: the old source is fenced at once and closed before the new one opens. The noise floor, the
  envelopes and the onsets begin anew with the new source's first block, once, and in the analysis' own copy, so no mode
  ever reads an empty engine. Activation, preset and fade stay; the bars go over from where they stand.
- **The level is one constant, 0.8.** The modes are tuned to the recordings of the system's sound. Played on both sides
  they are -16.1 to -22.5 LUFS loud, -19.8 in the middle. Every song is -18 in the ring. That is 1.8 dB, so 0.81 (0.78
  by the mean).
- **Every song at one loudness, by one number per song.** A loud master at -9 LUFS would arrive 9 dB hotter than what
  every mode is tuned to and pin it, also when the file says how loud it is and the listener has levelling off. So the
  core multiplies the picture's copy of the sound by what brings the *song* to -18 LUFS, by its tag or by [our
  measurement](#measuring-a-song), and not by the listener's gain. The number is that of the whole song. **Nothing here
  ever follows the music:** no window, no running level, no adaptation. A quiet verse stays quiet beside its chorus. A
  song nobody knows is seen as it is heard.
- **A song is raised by 20 dB at most** (`kMostRaised`), and lowered without a limit. One that is nearly silent must not
  dance: the ear hears next to nothing of it, and the hiss of a tape, raised by 40 dB, moves like loud music. A song of
  -38 LUFS still reaches -18, one of -58 stays at -38. `loudness` in the ring says the true number of the song whatever
  is done with it.
- **It is done in the core and not in the reader.** Only there are both songs' numbers known for every frame of a join.
  The one with more gives way there [as it does for the ear](#loudness), in the same frames, but by the picture's
  numbers. Where two songs lie over each other, the picture gets the one factor that makes both together as strong as if
  each had its own level. A reader knows one number per block and would step in the middle of a crossfade. It also costs
  the reader nothing, and every later one gets it for free.
- **A number that comes late** counts from there on, once. The picture goes over to it in 30 ms, at the place that is
  mixed next, so it shows about half a second later. Nothing is mixed again for it, and the ear's numbers stay the same
  bit for bit.
- **The equalizer is seen.** The song's loudness is that of the file, before the curve. What the curve's filters still
  remember of a song keeps that song's number: a loud song's last bass is not raised with the soft one behind it.
- **The numbers may pass 1.** A song with much between its quiet and its loudest places has peaks above full scale at
  -18 LUFS. Floats hold them, and no mode cuts them off before its analysis.
- **The reader makes 48 kHz itself,** and the core writes no second lane. The ring lies half a second ahead, so the 16
  frames behind a place that a good filter needs are there already and nothing is late by it. At 48 kHz nothing is
  converted. A second lane would cost every listener its memory and its work, and could give no better numbers.
- **When:** what is analysed is what is heard. The newest sound that may be in a block is the one heard 5 ms later
  (`LEAD_S`), because a block ends up to one block length before it: 10.7 ms at 512 frames, half of it on either side of
  the ear. A seek or a change of the equalizer never shows an old block: the core writes anew from about 30 ms ahead on.
- **It is asked, not told.** The engine asks in its own step and only while music plays: no thread, no timer, no
  wake-up. A paused player is silence of the right length; a player that is gone, too. It is never taken for a dead
  device and opened again, as a silent loopback is.
- **The ring's name goes as plain data** in the messages that say whether music plays (`"ring"` in `VIS_START` and
  `VIS_SET_PLAYING`). Without it they are the messages of today, and it means the system's sound. The one door in the
  products is `core.smp.player_sound`, which refuses without `--smp`, and no build follows it.

| What | Measured, ten recordings, 30 s each, every mode |
| --- | --- |
| 48 kHz | every block, bar, band, passage and onset is the same, bit for bit |
| 44.1 kHz against the same recording at 48 | bars at most 0.12 % apart, bands 0.16 %; 104 of 27 700 onsets missing or new |
| 96 kHz | bars at most 0.15 % apart, bands 0.1 %; 98 of 27 700 onsets missing or new |
| For comparison: today's own chance, the same recording begun half a block later | bars 16 to 19 % apart, bands 12 %; two thirds of all onsets missing and as many new |
| The rate as it is, not converted (one recording) | 44.1 kHz: bars 10 to 13 % apart and half of all onsets others; 96 kHz: 23 to 27 % and three quarters |
| The rate as it is, a block of the same time | 44.1 and 96 kHz: bars 37 to 39 % apart, 20 to 60 % of the onsets others |
| One look, of one core | 0.06 to 0.12 ms at 48 kHz, 0.13 to 0.37 ms at the other rates: 0.5 to 1 % and 1 to 3 % at 90 looks a second |
| A change of source | the wish takes 0.1 ms; the first bars of the player's sound come 6 ms later (12.5 at most), those of a device when it has opened |
| Every other source | 61 186 frames of the running engine in every mode, with pauses, re-entries and changes of mode, are the same bit for bit before and after |
| A song of exactly -18 LUFS that was measured | the same as one nobody knows, bit for bit |
| The same recordings mastered at -8.5 LUFS and measured | at 48 kHz the samples are at most 0.00000006 apart, and every bar, band and onset is the same; at the other rates as far apart as above |
| 60 songs from the operator's disk, -15 to -7 LUFS, from 30 s to 75 s, against the ten recordings (27 Dec) | a block's highest value, the middle of each song: 0.12 to 0.19 for eight of ten songs, 0.16 for the middle one; the recordings 0.12 to 0.21 and 0.16. How loud the analysis takes them to be: 14.7 and 15.0. Control: the same songs by their own tags alone, without our measurement: up to 0.62 |

`tools/visualizer_replay/player_sound_gate.py` measures all of it on the recordings;
`tests/test_smp_visualizer_sound.py` holds it with a control for each promise.

**What could use a longer lead one day,** and does not now, because the reaction is closed: between the analysis and the
light lie a step of the engine, a frame and the display, so everything is still drawn a little after it is heard. The
ring could give exactly that much away, by one number per display. A hit could be drawn at the moment it is heard and be
known before, and a mode could see a quiet place or an end coming.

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
  the device's own delay. **Pause, volume and mute** are the render thread's own and act within one period, going on
  after a pause as well. They go straight to it and do not wait for the control thread, which may have to ask a device
  or a sound server something that takes seconds; the same command in the queue brings the state and the answer (24 Dec
  2026 `[~]`). A stop does wait: it is only then known whether it is carried out.
- **The volume follows the hand frame by frame,** through three gentle delays of 5 ms: after 50 ms it is there, it never
  goes beyond, and it ends on exactly the number that was asked for. A slider dragged across its whole length in a
  second adds -135 dB to a tone; set at once it would add -55 dB, the known crackle. A muted output gives plain zeros.
  The number is what each sample is multiplied by; the slider's curve is the player's.
- **It grows louder slowly, whoever asks for it** (24 Dec 2026 `[~]`): by 20 dB a second at most, and out of silence
  from -60 dB on. A fall is at once. So a slip of the hand, a media key or a program's mistake is no blow to the ear,
  and no host has to see to it. The time also passes while nothing is heard, so a volume that is set before Play is
  there by then, and what is muted comes back at once as loud as it would be. Where every start begins (the test
  player: -10 dB) nothing has to rise first.
- **The end fades, too** (24 Dec 2026 `[~]`). An engine that is closed while it plays lets the sound fade as at a pause
  and be heard to its end, but waits for a device no longer than 250 ms.
- **A pause is heard to its end.** The stream is stopped or let go only when the clock says that the fade has reached
  the ear, not when it was handed over: up to 60 ms lie between the two.
- **Paused costs nothing.** For 3 s after a pause the output keeps running on silence, so a quick "go on" is instant.
  Then it is stopped and released, also a device in exclusive use, and no thread of the core wakes until a command
  comes or the system reports a change of devices: every wait is without a time limit. A disk, a USB device and the
  processor can sleep, and other programs get the device. Going on opens the output again as a new stream at the kept
  place. Every thread counts its wake-ups, the counts are in the state, and a test holds them at zero while paused.
- **No thread of the core ends the program** (24 Dec 2026 `[~]`), also when there is no memory or the system gives no
  thread. What leaves a thread's function would end the whole process, so each of them stops at the step it is at, and
  every step is made so that it can be done again: what may need memory comes first, what tells of it or gives something
  up comes last. The control thread tries again after 1 ms and then after twice the wait each time, ten times within a
  second. Telling needs no memory: the state's results have their room from the beginning, and the reason is short
  enough to need none. The tests take the memory away at every single place where the control thread, the mixer or a
  decoder asks for some, one place after the other, some 700 in all.
- **What is heard goes on until something new is there; what stands does not start again for it.** Playing, a new track
  or place is chosen: the old sound goes on until the new one can be faded in. Paused, the same, then play: silence
  until the new one is there, never a piece of the old song.
- *Why:* a slow program, disk or decoder has half a second, then four more, before anything could be heard.
- *Keeps open:* heavy or foreign processing. A plug-in could run in a process of its own and still be in time.

## From one track to the next

The mixer does not play a track but a **reel**: the tracks one behind the other as one signal at the stream's rate. The
host names what follows (`next`, after which track, as many as it likes), the engine opens it 30 s before it is due, and
the reel joins it. Built `[~]`.

| Join | What happens |
| --- | --- |
| **Gapless**, the default | the first frame of the next track follows the last one of this track. At the stream's own rate the numbers of both files come out untouched |
| **Gapless at another rate** | one track ends between two frames of the stream, and the next begins there and not at the next whole frame. The filters of both ring over the cut and are added, so two halves of a song are the uncut song |
| **Two tracks of unlike rates** | each goes through its own filter, both ring over the cut and are added. The next track begins on the stream's nearest frame, so a track of the stream's own rate keeps its numbers. There is no pause; where the music goes on over such a cut a short trace of it stays, 12 dB (96 to 44.1 kHz) to 38 dB (44.1 to 48 kHz) below the sound, because the last frame of one rate and the first of another do not weigh the same |
| **Crossfade**, up to 12 s | the last seconds of one and the first of the next together, at equal power. Never more than half of either. From its middle on the next track is the one the state names |
| **Fade** | the track fades out in its last seconds, the next begins as it was made |
| **Two tracks that belong together** (the host says so, for an album in its order) | gapless, whatever is set |
| **Two [parts of one song](#a-song-of-several-parts)** | gapless, whatever is set, and never with another stream |

- **A stream that must change** (used alone, another rate) cannot be joined: the track is heard to its end, the output
  opened again, and the next begins with its first frame.
- **The next track is not there in time, or breaks:** the track plays to its end as if nothing followed, the next one
  starts as soon as it can. A track that cannot be opened is told and left out.
- **Anything may change at any time.** The sound is mixed half a second ahead, a join included. When the user picks
  another next track or another gain, the reel goes back to the present and is mixed again; old and new fade over each
  other in 30 ms at the same place of the song. So each deck keeps the last two seconds it has given away.
- **Two songs that are both at full scale** would pass it by up to 3 dB in the middle of a crossfade. The
  [limiter](#the-limiter) behind the reel takes them down for that moment.
- *Keeps open:* a fade when the user skips by hand, leaving out the silence at songs' ends, a cue sheet's tracks as
  ranges of one file.

## 7. Commands and state

- **One queue of commands,** each a flat record of named plain values with a number that only rises. Inside the process
  it is a Python dict, over the pipe the host sends the same dict as JSON. There is no second way in.
- **First commands:** track, next, play, pause, stop, seek, volume, mute, sound (the whole equalizer, ReplayGain and
  fade setup as one record), output (the device alone), devices ([what holds for each](#what-holds-for-each-device)),
  ring on or off, measured, close. `volume` names [the device it is meant
  for](#what-holds-for-each-device). `track` and `next` take what was
  [measured](#measuring-a-song) of the song, `measured` says it later. `next` names the track it follows, and what
  followed that one before is forgotten; it is refused once that track is over. So one that comes too late changes
  nothing, and `track` with the number of a next one jumps to it with what is unpacked already. `seek` may name the
  track it means, too.
- **A pause also holds when there is no track,** for whatever comes next. So a player can make sure that a file it opens
  makes no sound by itself.
- **One state record, whole and numbered; the newest wins.** It holds the current and next track, its codec and format,
  the place that is heard now, the clock record, the segments, volume and mute, whether the sound is the file's own, the
  output with asked and given format, whether its sound goes [past the PC's effects](#past-the-pcs-sound-effects) and
  why not, whether the device in use has a row of its own and what its correction is, why the system does not show our
  name, the gaps of a [damaged file](#damage-inside-a-song), and the counters, those of the [limiter](#the-limiter)
  among them.
- **What must not be lost is numbered inside it:** the last 64 results (a command done or refused, a track ended or
  failed), each with a reason. The host reads on from the number it saw last and notices if one is missing.
- **Python is woken by a system event,** a Windows event or a Linux `eventfd`, and only when something changed
  ([how](#how-python-is-woken)). Nothing is sent while a song simply plays.
- **Every track that is played gets a number from the host.** State, results and ring name it, so the same song twice in
  a row is two things.
- *Why:* a late or repeated message can be recognised, and a click never skips two songs.
- *Keeps open:* remote control, several clients, recording a session and playing it back as a test.

### How Python is woken

Built `[~]`. `Engine.event()` is the number of an event the system knows. **It is set while `state()` has something to
say that it has not said yet, and asking for the state clears it.** So nothing can be missed between the two, many
changes at once wake a host once, and the rule is the same on both systems. In `core/audio/news.py`, `wait` sleeps
on it, and `notifier` makes the Qt object that calls a function in the event loop. It is for one host per engine:
whoever sleeps on it is the one who asks.

- **What is news:** everything a player shows, every answer to a command, where the sound begins, fades and ends, which
  track is heard where, a wait for the disk and its end, a damaged place as soon as it is known, a device that comes or
  goes. **What is not:** the counters, and a clock that only goes on.
- **The place is computed, never asked for:** `segments` and `clock` say it for every moment until there is news. If
  whoever computes from them would be wrong by more than 10 ms, that is news, too: after a gap, or when a device turns
  out to run faster than was thought.
- **The state's pace is the lasting one.** The clock's momentary pace also takes back what it was wrong by, up to 1 %.
  That is right for the ring, which is told in every period, and wrong for a host that computes for minutes: it had to
  be woken every few seconds.
- **Whether the numbers are still the file's own** (`pure`) can change with every frame that the limiter touches. It is
  told when it has lasted for a second.

| Wake-ups of the host | |
| --- | --- |
| While a song plays, for a minute | 0 on a steady clock; on a pretended device whose reports jitter by 2 ms at most 1 in a minute and a half |
| At the beginning of a song, at a join, at a pause | 1 to 3 each |
| While it stands | 0 in ten minutes, and none of the core's own threads |
| On a real sound server, from the first half second on | 0 in six seconds; the place stayed within 0.05 ms |
| The core's own threads while playing, together | about 9 700 a minute on that server, 160 a second |

## 8. Device changes

The user has one of two wishes: "follow the system" or "this device".

| What happens | Follow the system | This device |
| --- | --- | --- |
| The default is changed while the old device is still there | go along without a pause, place kept | nothing |
| The device in use is unplugged, switched off or lost | **pause**, place kept, also if the system has a new default | **pause**, place kept |
| Headphones are pulled out of a device that stays, as in most laptops | **pause**, place kept | the same |
| It comes back | shown as ready, stays paused | shown as ready, stays paused |
| Its format is changed in the system, or the user wants it [past the effects](#past-the-pcs-sound-effects) or not any more | opened again, goes on | opened again, goes on |
| It takes no more sound for a second, or fails | opened again, goes on. After three such ends within ten seconds each: pause, and said so | the same |
| Exclusive use or the format is refused | said so. Never a silent change of mode or rate | the same |

- Unplugging also changes the default, and Windows reports the two in any order. So the old device's own condition is
  asked before a changed default is followed.
- **The place that is kept is the one at the ear.** What a lost device still held was not heard, so it is played again
  on the next one: from the last moment at which the device still took sound, because a sound server says only ten times
  a second what it plays. Going along with a new default fades out on the old device first and misses no frame.
- **All of it is one pure function** (`device/choose.cpp::decide`): what is known now goes in, stay, open again or pause
  comes out, and a test holds it to a table of all cases.
- A new device means a new stream number. Queue, track and place are untouched.
- **What the system mixes for a device is asked once** (24 Dec 2026 `[~]`): when a stream is opened or closed, and when
  the system has reported a change. Until then it was asked with every step the engine took while a next track stood
  ready.
- **Exclusive use is only ever the user's own choice.** It silences every other program, so it is never a default,
  never a fallback when shared use fails, and never carried over to another device. The state always says which is in
  use.
- *Keeps open:* "if exclusive is refused, use shared" as a choice the user makes beforehand.

<a id="what-holds-for-each-device"></a>

### What holds for each device

Written `[~]` (`engine/device_table.h`, `device/device_output.cpp`): built on 2 January 2027 (ABI 21), and mended after
[its audit](Player_Settings_Store.md#after-the-audit-of-the-core) (ABI 22, not built yet). The host
sends the whole table with `devices`, and it takes the place of the one before.

- **A row** has `device`, `volume` (0 to 1, and never left out), `raw`, `alone`, `speakers` and `later`. At most 64, one
  for each device. `other` is the row of every device that has none, and never says `alone`: that would take every
  device that comes along from all other programs. One thing wrong, and all of it is refused with its reason.
- **The volume stands before the first frame** on a device. A louder one is reached by 20 dB a second, a softer one at
  once. A device in no row begins with the volume of `other` or with the one in use, whichever is lower. Muted stays
  muted.
- **What was said up to that moment counts,** whether the engine has carried it out yet or not. A hand that turns down
  the device the state still shows, while the sound has just gone to one nobody knows, turns that one down too. One that
  has a row keeps its own.
- **A volume without a name** is for the device the state shows at that moment, never for the next one. Only as long as
  nobody has sent a table or named a device there is one volume for all of them, as an app's own sounds need it, and no
  device gets a row by it.
- **The state shows a new device only together with its own volume.** Without a device it has neither volume (`None`)
  nor `known`.
- **Taking mute off** is never heard at the level before: whoever makes it softer first, by a volume or by a table, is
  heard softer. For a table the sound waits until that has been carried out.
- **Only what changes for the device in use is heard:** its volume, its speakers within 30 ms. `raw` and `alone` open it
  anew. A row for another device interrupts nothing, and a table before the first press opens nothing.
- **One device from the plan to the stream.** Which one it is and what it takes are said together (`Planned`). A stream
  that opens on another than was planned is closed and planned anew.
- **`later`,** -500 to 500 ms, moves the clock that state and ring go by, for a loudspeaker that is heard later than it
  says. No sound moves.
- **`alone` takes a leave** that the engine is made with (`Engine(alone=True)`). The music's process alone gives it
  (`tests/test_smp_no_sound_here.py`).
- **Who plays:** name, icon and group are given when the engine is made and told to the system for every stream. What
  the system refuses is a word in the state (`naming`) and no fault, and keeps nothing else from it (`device/naming.h`).
- **The memory output is one device,** called `memory`, and takes the table. So the host's side can be proven without a
  real one.

## 9. Failures

| Failure | What happens |
| --- | --- |
| A place in a file is damaged | [silence of its length, faded on both sides](#damage-inside-a-song), told in the state, and the song goes on |
| A drive gives nothing `[~]` | three more tries within 3.5 s, and the state says `waiting`. What is unpacked plays on; back by then, nothing is heard of it |
| A file cannot be opened, is cut off, or gives nothing for five seconds ([longer where packets are](#damage-inside-a-song)) | this track ends with its reason, what was good is played, the next one follows. No join is lost |
| A decoder or disk is too slow | counted in frames. The last 10 ms fade out, the track waits and goes on where it stopped, nothing is skipped |
| The render thread came too late for the device | counted apart, because the cause is another one. Nothing is skipped, and the clock finds back to the ear |
| The mixer came too late for the render thread | counted as well. The sound breaks off, comes back with the very next frame and rises over 10 ms, as after a slow disk `[~]` |
| No device, or the system's sound service is stopped | paused, place kept. The state says which of the two before anybody presses Play |
| The core refuses its input | a reason in the results. Never an exception on an audio thread |
| There is no memory for a command `[~]` | it is refused with "No memory left." and has changed nothing |
| There is no memory for a moment `[~]` | what is heard goes on, and the step is done again. If it was the mixer that had none, the sound may fade out and come back at the same place |
| There is still none after a second `[~]` | what can go on without it plays on. If not, paused, place kept, `output_failed` with the reason, once. Play tries again |
| There is none to open a song or to unpack it `[~]` | this track ends with its reason, the next one follows. None to read ahead or to look at the song's further parts costs nothing |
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

- **An output is one small interface:** say what a stream for this track would be, without opening one; open with a wish
  and learn what was given, start, stop, wait until frames are wanted, hand them over, tell what is heard when, close.
  The mixer works in the stream's rate from the start, so a stream that is the same for every track is never opened
  anew.
- **What touches a device is one thin file per system** (`device/wasapi.cpp`, `device/pulse.cpp`) behind a seam of plain
  questions and answers (`device/device.h`). Everything that decides lies above it, is the same for both systems, and is
  proven on pretended devices that also go away, change, stall, refuse and wake us late. The tests are not linked with
  the thin files at all, so no test can reach a device by mistake.
- **Windows:** WASAPI, driven by the device's event, shared and exclusive. In shared mode we always hand over the
  mixer's own format, so the rate is converted by us and never by Windows; 40 ms lie between us and it. Exclusive, the
  device gets the song's own speakers and rate if it takes them, then the next that loses least, and always at least
  24 bits where it can, because a 16 bit song in 24 bits is still the same song and the volume has room below it. What
  a device takes is asked before it plays and remembered, because many answer wrongly while they do.
- **Linux:** the PulseAudio client library, which PipeWire serves too, opened when first needed, so the module loads
  without it. Shared only; exclusive is shown as unavailable. The server gets the numbers in the sink's own form, so
  nothing is rounded behind us. No server is ever started for us. Priority comes from the system where it allows it;
  asking the desktop for it (rtkit) is not built. **One rule has an exception here:** the client library itself takes
  memory on the render thread when it packs a message. The count of our own code stays at zero; PipeWire directly would
  end it.
- **Memory:** the default everywhere outside the finished product. It takes every track as it is, or, given a format, is
  like a shared device. Its clock is moved on by the test, frame by frame, or runs in real time. The render thread is
  the same code for all three.
- **A real device needs a consent record** for that run: what plays, how loud at most, how long, and whether the device
  may be used alone. Without it the core refuses before it asks a device anything. With it the volume is held that far
  down, a guard behind everything cuts off whatever is louder all the same (-40 dBFS at most, also if every number above
  it were wrong), the sound starts from silence, and when the agreed seconds have been played it is over, for this
  engine for good. No test, tool or script of ours contains one, and `tests/test_smp_no_sound_here.py` looks.
- **The finished player's road** (designed, not built). There the listener's press on Play is the consent, at their own
  volume. Our guard is not loosened for it, because the road is not in the module our runs load: it is one source file
  more, which only the build of the player's package compiles in, with a CMake switch of its own, and the module that
  has it carries another name and lies in that package alone. Whatever a test, a tool, a script or a checkout can load
  knows the consent record and nothing else. In the package's module the road opens at one moment: the media host
  hands on a play command marked as the listener's own press. The host sets the mark where a person's act arrives: Play
  in any window of ours, a media key or Windows' own media controls, a song or file they open. A start, a restored
  queue and a restart after a crash carry no mark and come up paused, and until the first press the core reads the
  names of the devices and opens none. From then on the next track, a pause and another device need no new press. A
  consent's ceiling is not there, the listener's volume is, and every sound still begins out of silence. When we run
  the packaged player ourselves, for a smoke test or a picture, its start argument gives it the memory output, and
  what we want to hear of it goes through a consent as today. The policy test then holds three more rules, each with
  its control: only the package's build names the switch, only the package contains the module of that name, and no
  test or tool sends a press. *Not chosen:* a second kind of consent in the same module, because every script could
  write that one too and our guard would be a habit; and a look at who started the process, because that can be
  imitated and fails for honest users.
- **The test player has that road in its smallest form,** built `[~]` (the operator, 23 Dec: a small window for finding
  files the core does wrong). `tools/smp_player.py` loads a module of its own, `_srpss_audio_listener`: the same object
  files and one source file more (`device/listener.cpp`), which the CMake switch `SRPSS_AUDIO_LISTENER` compiles in and
  only the workflow sets. It lands in a folder of its own, `release/audio_listener`. The module that tests, tools and
  scripts load refuses such an engine.
  - *A door before the devices.* Until the press they are not opened and not asked what they play, only their names are
    read. The press is a mark on the play command, and one place in the repository sends it: the slot of that window's
    Play button. After it the next song, a pause and another device need no new one.
  - *Shared use only.* The door never lets a stream through that wants a device alone, pressed or not.
  - *Softer than the file at every start.* The engine begins at -10 dB, not only the slider (-20 until 29 Dec; the
    operator asked for it, [and why it is enough](#the-operators-listening)). The player itself will begin there the
    first time, and later where it was left. From there the volume rises slowly, as in every
    engine ([threads](#6-threads)), and the limiter stands behind it.
  - *In memory for us.* `--memory` gives it the memory output, and without that argument it does not even load its
    module on a desktop that is not the user's, where every test runs. `tests/test_smp_no_sound_here.py` holds the three
    rules above, fitted to this tool.
- **The app's own short sounds have the third road,** built `[~]` ([step
  2b](08_FFmpeg_Leaves.md)). Every product carries `_srpss_app_sound`: the
  same object files with `device/app_sound.cpp`, which only the workflow compiles in. Its `Engine(app=NAME,
  volume=LEVEL)` plays on the system's standard device at the volume it is made with, shared, never alone. There is no
  press, because nobody presses for a new mail. Whether the process may at all is decided once, by the app that somebody
  has started (`core/audio/admission.py`), and never for a worker, a run of ours or a test. The system is told the app's
  name, and that it is no music.
  - *Over is not heard.* `ended` says that the output has everything; its last 20 to 60 ms are still on their way to the
    ear. The engine's end waits for them, a quarter of a second at most, so the app may end it at once.
- **On GitHub's own Linux machines the whole player also plays on a real sound server that leads nowhere** (the lead, 23
  Dec): a program of its own (`native/audio/tests/null_sink`) that only the workflow builds. It starts a PulseAudio
  server in a folder of its own whose only sink is a null sink, speaks to that one, asks before every stream whether it
  is still the only one, and compares what arrives number by number: a whole song, a pause in which the server is let
  go, and a server that dies and comes back. It refuses every place that is not a GitHub
  machine, and WSL by three signs. The same policy test holds each of these rules, with a control for each.
- **On GitHub's own Windows machines the module is asked for the list of devices** (the lead, 23 Dec), by a program of
  its own (`native/audio/tests/listing`) under the same conditions: a switch only the workflow sets, and a refusal of
  every computer that no workflow has started, that is not GitHub's, or that is no virtual machine. It has no consent,
  so nothing could be opened, and it asks only what Windows has written down. Those machines have no device, and it
  stops their sound service and starts it again: both are an empty list with its reason, never a failure. Windows
  itself says "success, no device" in both cases, so the module also asks whether the service runs and tells the user
  which of the two it is.
- *Keeps open:* PipeWire directly, ASIO, network speakers: each is one more output with a clock of its own.

## 12. Proof and licences

- **Every build proves itself on the runner,** Windows and Linux, into memory: exact samples at neutral, exact joins and
  jumps, delay and padding, broken files, a stalled decoder, a stopped reader, a stopped Python, the render thread's
  count at zero. The report comes back with the module.
- **Damaged files are others at every build** `[~]`: [damaged files made by chance](#damaged-files-made-by-chance).
- **Test files are made on the runner** from signals we compute. Lossless formats must match every sample. Lossy ones
  are held to a stated bound against a second decoder that exists only in the tests.
- **FFmpeg is the second judge of every format** (operator, 23 Dec: "a matching bar for known formats"), in the tests
  only, never linked and never shipped. In lossless formats its samples must be the same as ours, which also covers
  files whose original we do not have: odd encoders, old versions, damaged headers. For MP3, Vorbis and Opus each
  format's tolerance is written down with its source (table below), and gain, delay, padding and length are compared as
  well. AAC is judged in the same way. The judge itself is judged: it must notice a file of each kind that was spoiled
  in small ways, one sample among them, by FFmpeg alone. Where the original is known, that alone must do as well.
- **"We should have each format"** (operator, 23 Dec): on top of the computed signals, every format gets a varied set
  from several independent encoders and their old versions, made by us from music-like sound that we compute or that is
  clearly CC0. AAC and ALAC also come from Apple's encoder, which a GitHub macOS runner has (`afconvert`; standard
  runners are free for a public repository). Those files are kept in `native/audio/tests/apple`, because the build's own
  runners cannot make them. Published conformance and torture sets are not downloaded before the operator has said yes
  to one list of them. FFmpeg's test files of Monkey's Audio have that yes, and so have the FLAC decoder testbench and
  the MPEG vectors (all 23 Dec): GitHub's machines fetch them for the judge and keep nothing of them. The operator's own
  songs are used on this machine only, never pushed and never on a runner.
- **Files that change on the way or are wrong about themselves** (`judge_outside.py`). FFmpeg stops where FLAC changes.
  So the judge finds the frames by itself, hands FFmpeg each stretch of one kind with a true description, and the core
  must have the same parts and samples. The MPEG vectors come with the sound of the format's own reference decoder in 16
  bits, and that is their judge, not FFmpeg: it is what a decoder's accuracy is defined against. The measure is ISO
  11172-4's for full accuracy, counted from half a step on, because the reference's own rounding uses up the whole mean.
  The reference is cut off at full scale, so the core's sound is cut there, too, in every one of these files. One gap is
  known: a reference may lack its last frame, so one whole frame too many behind the end passes there. Our own tests
  hold every length.
- **Each check has a control** that fails when the code it guards is taken out: `native/audio/controls.json` names a
  piece of code and a test. The Linux build takes each piece out of a copy of the sources, compiles it again, and the
  named test must fail.
- **Scratch** goes to `D:/Temp/Scratch/SRPSS/audio_core/`; what fits is compared in memory.
- **Outside code** is a pinned release with its hash, fetched by the build, its licence text read there and carried into
  the notices.
- **Loudness is measured by our own code** and judged three times. The signals that EBU Tech 3341 and 3342 describe are
  made in the C++ tests, at rates from 32 to 192 kHz, and must come out within the standard's 0.1 LU; their peaks
  between the samples within its +0.2 and -0.4 dB. A second computation in Python (`tests/test_smp_measure.py`) weighs
  whole songs by their spectrum instead of by filters. And FFmpeg's `ebur128` measures every whole file of the judge's
  set on GitHub's machines (`native/audio/judge_loudness.py`). Allowed are 0.1 LU, and 0.6 dB for the peak because its
  filter between the samples is another one; the judge has to notice a changed number, too. **Measured: 249 files, none
  further apart than 0.00 LU and 0.10 dB.** The judge gates FFmpeg's pieces itself, because of three habits of it, and
  leaves one thing out:
  - FFmpeg is a little off at every rate but 48 kHz (0.02 dB too quiet at 96 kHz, 0.21 too loud at
    8 kHz): it keeps a number of its second filter that is right at 48 kHz only. That is computed and taken off.
  - Where a rate has no whole tenth of a second (11 025 Hz) it leaves out the first 0.4 s, so silence goes before them.
  - A piece within 0.2 LU of the gate may count for one and not for the other. Then the judge allows both results.
  - Left out is what FFmpeg weighs otherwise: a single speaker behind, and sides and back together.

How far two correct decoders may be apart, full scale being 1 (one step of 16 bit sound is 0.00003):

| Format | Mean, furthest | Where the figure is from | Measured |
| --- | --- | --- | --- |
| WAV, AIFF, FLAC, ALAC, WavPack, Monkey's Audio | nothing | lossless | nothing |
| MP3 | 0.0000088, 0.000061 | ISO 11172-4, a decoder of full accuracy | 0.00000013, 0.0000029 |
| MP3, the MPEG vectors | the same, beyond the reference's own rounding | the same | 0.00000055, 0.00003 |
| Vorbis | 0.00000012, 0.00000095 | nobody publishes one; rounding of 32 bit floats, one and eight steps of 24 bit sound | 0.000000035, 0.00000039 |
| Opus | as Vorbis | the same reasoning, against FFmpeg's libopus decoder, another version than ours | 0.00000002, 0.00000036 |
| AAC | as Vorbis | the same reasoning | 0.000000024, 0.00000043 |
| HE-AAC v1 | 0.00000048, 0.0000019, and each band of each packet by itself | [computed](07_HE_AAC.md#how-far-two-decoders-may-be-apart) | 0.000000037, 0.0000012; five files are further off in single places, 0.0000041 at most, by [their own rounding](07_HE_AAC.md#the-five-files-in-which-loud-music-stops) |
| HE-AAC v2, against FFmpeg's one channel | as v1; and in power at most 3.02 dB at a moment and 0.75 dB in a band of the song from FFmpeg's two sides | [the format's mixture, and half a level step](07_HE_AAC.md#what-step-7-found) | 0.00000003, 0.00000042; 1.84 dB, 0.49 dB |
| HE-AAC v2, its two sides, of a copy without the width and with one level in each of the lowest bands | in each band of each packet 60 dB below it, or 120 below the packet's loudest | as v1; [what is judged on which copy](07_HE_AAC.md#what-step-8-found) | 4.7 dB below that |
| HE-AAC v1, the published songs | 0.51 and 1.51 steps of 16 bit sound from the format's own decoder, and each band from FFmpeg's | that sound is in 16 bits, with noise of up to a step on it | 0.50 and 1.50 steps |
| AAC where it is noise | in any band of 1 kHz and any half second at most 20 dB further from us than we are from ourselves with other noise; all noise together within 0.5 dB | computed noise in our own trial came to 7 dB and 0.1 dB: some bands hold noise for one packet only, a handful of random numbers | 17.2 dB, 0.19 dB |

- **Why AAC's noise comes so near its limit, and that it is the format and not us.** Where an encoder says "noise here",
  the file holds only its loudness; every decoder makes noise of its own. A quiet encoder says so in one packet, for one
  band: a handful of random numbers. Two honest decoders then differ by whatever two such handfuls happen to differ, and
  the figure is the worst of thousands of pieces. It grows with how thinly an encoder strews its noise: 4.5 to 8.7 dB
  for most files, 16.1 dB for Fraunhofer's at 64 kbit/s, 17.2 dB for one file of FFmpeg 4's encoder. What can be
  compared is equal: the loudness of all noise together within 0.19 dB of the 0.5 allowed, and the same encoder told to
  use no noise agrees with FFmpeg in every sample.
- **Opus has a third opinion.** FFmpeg's own Opus decoder shares no line with libopus. RFC 6716 (4.2.9) lets each
  decoder choose how speech is turned into 48 kHz, and FFmpeg chose another filter, so its samples differ there and both
  are right. It is asked for files without speech packets, by the format's own conformance tool (6.1).
- **FFmpeg cannot read MP3 of free format,** so mpg123 judges that alone.

### Damaged files made by chance

Built `[~]` (audit,
[E1](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#e1-the-damaged-files-are-the-same-ones-at-every-build), its first
step). The tests of every format end with `survive`: a good file is damaged in one to twelve places, opened, played, and
played on after four jumps. Until 24 December 2026 the damage was the same at every build, and nobody asked what it cost
or how loud it was.

- **Others at every build, and each can be made again.** The damage is drawn from the build's token and the number of
  the round. A failure names both, and so do a crash, a bad access under the memory checker and a loop without an end:
  `srpss_audio_tests --only TEST --seed WORD --round N` does that one file alone. On our own machines and for the
  controls the word is fixed, so what passed once passes again.
- **They end by count and by time.** For each kind of file 200 are damaged, in 4 s at most; under the memory checker
  1,500 in 30 s at most. Whichever comes first ends them, and the report says when it was the time. One file takes
  about a millisecond, about four under the checker.
- **The damage gets through.** In every second file the checksums of FLAC, Ogg and WavPack are made right again behind
  it. Otherwise most of it would end there and never reach a decoder. Monkey's Audio needs that not: its checksum is
  the one of the finished sound, so everything has seen the damage by then.
- **The drive fails too.** Of every tenth file it never gives the rest, or gives it only when it is asked again. In the
  second case nothing of it may be heard. It fails at one of its first six reads, by chance: the very first look at so
  small a file reads all of it, and nothing is heard of that one.
- **Damage has something to spoil.** The good file must open and play first, and the report says how many of the damaged
  ones still open.
- **What it found at once** (26 December 2026), both mended `[~]`: 32 bit numbers in [Monkey's
  Audio](#monkeys-audio-how-it-is-built) that one wrong bit called floats; and a jump in an Ogg file (Opus, Vorbis,
  FLAC) that crashed the core when the file could not be read any more in the middle of it. It read one page twice and
  took the second time for granted. A stick that is pulled out could do that, and so could stopping a song during a
  jump, because nothing can be read of a stopped one. A test now takes the file away at each read of a jump, in every
  format.

What no file may do, however it is damaged:

| | At most | The worst of 444,000 files |
| --- | --- | --- |
| Time, for opening it, five stretches of sound and four jumps | 10 s; 60 s under a checker | 0.8 s, beside other work |
| Memory in one piece | 256 MB; under the memory checker 512 MB, the libraries' own pieces too | 2.8 MB |
| Memory in all pieces it asks for, also those it gives back | 1 GB | 48 MB |
| Loudness in a lossy format | [16 times full scale](#damage-inside-a-song) | |
| Loudness where a file holds floats | 256 times, or it is told as a gap at just that frame. Not asked of Monkey's Audio: there they are what went in, and the mixer makes silent what is no sound | |
| A refusal | says why | |

### The search that learns

Built `[~]` (audit,
[E1](../../Audits/Code_Audit_Audio_Core_2026-12-24.md#e1-the-damaged-files-are-the-same-ones-at-every-build), its second
step). Damage made by chance does not know what it has reached. libFuzzer, a part of clang, does: it keeps every file
that reaches code no other one has reached, and makes the next ones from those. It searches on GitHub's Linux machines
only, started by hand ([how](../../Guides/GitHub_Remote_Build.md#the-search-in-damaged-files)); no module build waits
for it, and no product knows of it.

- **One program for all nine kinds of files** (`tests/search/main.cpp`). In front of a file stand eleven bytes that say
  where four jumps go and when nobody wants the song any more. The file is opened, 24,000 frames of it are played, after
  each jump 5,000 more, and then it is measured, the files it begins with to their end. The core and every library in it
  are watched by the memory checker and by the one for what C++ leaves undefined.
- **It asks for more than "no crash".** All that the table above says, and beside it: a jump gives the sound that was
  there without it; no more than 512 MB are held at one time; what is measured is a number; and whoever stops the
  measuring is heard within 100 ms of the program's own time. The jumps of two kinds of songs are not compared: Opus,
  whose decoder never quite forgets what came before, and one with a gap, because what fades beside a gap depends on the
  way to it.
- **It knows where files are easily hurt.** Mostly they are packed sound, in which a change reaches nothing new. So
  every second change is of one number near a four-letter name or a packet's first byte, to one that is easily
  forgotten: nought, the highest one, twice as much, the file's own length. Seven of eight times the checksums are made
  right again behind it (`tests/mend.h`).
- **It begins with files of our own.** `srpss_audio_tests --starts DIR` writes the good files that `survive` would
  damage: small ones, of sounds the tests compute, with notes and a picture. No music and nothing of the operator's
  machine goes to GitHub, not even a name.
- **It halves, too.** On the way to a place FLAC, Ogg and WavPack halve the file until 64 KB are left and read on from
  there. The search's files are smaller than that, so in its build they halve down to 1 KB.
- **What it has learnt stays:** the smallest set of files that reaches everything, some MB for each kind, in GitHub's
  cache. The next search goes on from there.
- **Only a file that fails is handed out,** one for each cause, the smallest, with what was wrong in words
  (`native/audio/search.py` sorts them). `search.py again FILE` asks it once more. When it is mended, the smallest thing
  that shows the fault is made by a test's generator, and the file itself is thrown away.
- **Numbers that run over their end inside a library.** Damage makes decoders add and multiply past what a number holds,
  and their authors let it: the sound is wrong and nothing else. C calls that undefined, so on Linux the libraries are
  compiled with `-fwrapv`, in the module too, and it means what they think. In our own code it is a fault, and so is a
  number that is turned into a kind that cannot hold it.
- **It is green only when it has searched.** The program has to start, to stop because its time is over, to have tried a
  file and to have something to keep. Behind it eight minutes are for making the kept files fewer and eight for sorting
  what fails, first what stops at once and last what never ends. What is not looked at any more is told and handed out
  like a cause of its own. Should the machine be taken away in the middle, what is new and what fails already lies where
  it is saved from.
- **What it does not see:** the engine (joins, devices, the ring), jumps into a song's later parts, and how a song
  sounds behind its first half second: it is measured to its end, but there only the numbers are asked.

**The damage by chance stays beside it.** `survive` runs at every build, on Windows too, within seconds and for each
kind of file the tests can make; it lets the drive fail, which the search does not; and it counts every piece of memory
that is asked for. The search takes hours of machines and runs on one system.

**What the searches found** (26 and 27 Dec 2026, about 4.5 million files) is mended `[~]`, each fault with a test that
fails without its mend; the list stands [with the history](../../Historical_Work/Audio_Core_Searches_2026-12.md). The
last long one (27 Dec, the state `1bc1966e7`, 20 minutes for each of the nine kinds) found nothing. The next one belongs
to the next change of a container or a codec.

What stays: a jump farther ahead than the song was heard has only the file's own numbers to go by. In an Ogg file with
such a page it lands beside the wanted place, and in a FLAC whose numbers begin anew it may land in the later stream
where nothing it meets on the way contradicts (4 of 18,000 such jumps in files made of pieces, 91 before). Once the song
has been played as far from its beginning, a jump gives what was heard.

**Starting it.** It is started by hand, best before the ABI of the core is built for a product; GitHub starts it only
once the workflow's file is on `main`:

```text
gh workflow run audio-search.yml --ref main -f commit=FULL_SHA -f kind=all -f minutes=20
```

- **`commit`** has to lie on a branch of this repository. GitHub finds the commits of strangers' copies by their number,
  too, and those are refused.
- **`kind`** is `all` or one of `pcm`, `flac`, `mp3`, `opus`, `vorbis`, `alac`, `wavpack`, `aac` and `ape`; `minutes` (1
  to 45) counts for each. One machine builds, then one searches in each kind: about four hours of machine time for all
  of them at 20 minutes, which cost nothing for a public repository, and half an hour by the clock. Behind the search
  each machine has up to 16 minutes more for the files it has found.
- **Red means that a file was found,** or that a machine has not searched at all; the last lines of its log say which.
  For a file it names the cause, and the artifact `failing-KIND` (30 days) has a folder for each cause: `file`, and
  `what.txt` with the words and the way there. In a searched build on a Linux with clang
  `python native/audio/search.py again FILE --build-dir DIR` asks it again.
- **What was learnt** stays in GitHub's cache under `audio-search-KIND-…`, and the next run goes on from the newest. A
  cache that nobody asks for in seven days is thrown away; then the search begins anew with the tests' own files.

### Building it on GitHub

The command, the three modules and what a product takes: [the build
guide](../../Guides/GitHub_Remote_Build.md#the-audio-core).

- **It has no Qt.** To compile, the runner installs only ninja. `native/audio/build.py` compiles it on Windows
  (`windows-2025`, its own C++ runtime built in) and Linux (Ubuntu 22.04), `native/audio/check.py --smp` loads and
  checks it there. The check looks into the ring as a Visualizer does, so the runner gets numpy for it, pinned with its
  hashes in `requirements_check.txt`; the module itself needs nothing but Python.
- **The outside libraries** are listed with address and hash in `native/audio/libraries.json`; `libraries.py` fetches,
  checks and compiles them on the runner, and a cache keeps the result.
- **Every build runs the core's own tests** (`native/audio/tests`), on both systems. Linux then runs them again under a
  memory checker with many more broken files. No output device is opened anywhere. The broken files are drawn from the
  run's token, so each build tries others; a failure names the word and the round that
  [make its file again](#damaged-files-made-by-chance).
- **Five more Linux machines prove beside it that the tests can fail:** the code of every control
  (`native/audio/controls.json`) is taken out in turn, and the named test must fail. Each machine first runs every test
  it needs once with everything in place; one that fails there proves nothing. A piece goes back in together with the
  next one's change, so a control costs one build. Each machine takes every fifth one; more of them are more numbers in
  the workflow's `matrix`. The last job, `finish`, makes one list of their
  reports (`controls.py --merge`), refuses it unless every control was tried on exactly one machine and caught, and puts
  the artifact and its manifest together.
- **Beside it the other two modules are built,** the test player's and the products', from the same object files, each
  with one source file more and a CMake switch only this workflow sets. The check loads each, lets it play into memory,
  and sees that it opens nothing before it is told to, and that it has no other module's way to a device. A build
  without one of them, or with one that failed, is not accepted.
- **On Windows the module is also asked for the list of sound devices** (`native/audio/tests/listing`): a program of
  its own that only this workflow builds, that opens nothing and refuses every computer but GitHub's own machines.
- **On Linux the player also plays on a sound server that leads nowhere** (`native/audio/tests/null_sink`): a program
  of its own with a CMake switch only the workflow sets. It refuses every machine but GitHub's, and
  `tests/test_smp_no_sound_here.py` holds it to that. PulseAudio comes from Ubuntu's packages, for this step and for
  the headers the module is compiled against; the module opens the client library by itself when it needs it.
- **FFmpeg is the second judge,** in this step only: `native/audio/judge.py` makes files with many encoders
  (`judge_files.py`), unpacks each with the core and with FFmpeg, and compares them. FFmpeg comes as a Python package
  with its hash in `requirements_judge.txt`; on Linux the formats' usual programs come from Ubuntu's packages. Nothing
  of either is linked, shipped or fetched to this machine. Every file must agree, or the build is not accepted. It must
  also come out of a device of our own as the decoder's own bytes (`proveOwn`), but for songs whose samples pass full
  scale; and the report says under "turned down" what the limiter does to it on a shared one, before and now. Its
  `ebur128` filter also judges the loudness and the peak the core measures (`judge_loudness.py`).
- **Monkey's Audio has no other encoder than its own SDK.** It is compiled into the test program and nowhere else
  (`libraries.json`, `"ships": false`) and makes the judge's files too (`--pack`). What the SDK no longer writes comes
  from FFmpeg's own test files: `native/audio/tests/outside.json` pins them by hash, the runner fetches them for the
  judge, and only the verdicts stay. The FLAC decoder testbench and the MPEG vectors stand there, too, each from a
  pinned commit. Some are songs, so none of them, nor their sound, may go into an artifact, a cache or Git.
- **Apple's own files** come from a job of their own, started by hand and only when they must change: target
  `apple_files` of `audio-module.yml`, on a macOS runner (free for a public repository). Its artifact is kept in
  `native/audio/tests/apple`, and the judge takes the files from there on both systems.

  ```text
  gh workflow run audio-module.yml --ref BRANCH -f commit=FULL_SHA -f token=yyyyMMdd_HHmmss_ffffff -f target=apple_files
  ```
- **Before it is placed,** `tools/audio_module_build.py` compares ABI and Python API with the built commit's sources,
  the run's identity with GitHub, the checked file with the published one, and refuses a file that needs anything beyond
  Windows' own kernel, COM, `advapi32.dll` and `avrt.dll` and `python3.dll`, or beyond glibc 2.35, libstdc++ and libgcc.
- **It lands in** `release/audio_module/` and `release/linux/audio_module/`, with its licence texts and its manifest,
  the test player's in `audio_listener/` and the products' in `app_sound/` beside each. Reports are
  `build_evidence/<target>_build_<token>.log` and `<target>_{check,listener,app,tests,judge}_<token>.json`, on Linux
  also `_null_sink_`, `_tests_checked_` and `_controls_`, Windows also `_listing_`. A failed run places no module and
  keeps the same reports in its artifact `srpss-<target>-failure-logs`.
- **A Screensaver or Dashboard that contains the player is refused,** its two modules included, twice: from Nuitka's
  report (`frozen_build_audit.refuse_player`, both Windows products and the Linux Dashboard) and by name on disk
  (`build_layout.ps1`, both Dashboards).

## 13. The resampler and the filters' memory

**The resampler is ours,** one for every track that is heard, in float64, and it runs only when the track's rate is not
the output's. It is a windowed sinc with a linear phase and an exact table for the two rates, so nothing is estimated
between table rows. Rates that would need a table over 8 MB share 256 finer rows and compute between them; they are held
to the same figures. The runner measures sixteen pairs, from 8 to 192 kHz and odd ones such as 44,099 to 48,000, against
tones that are computed, not against another library:

| What | It must reach | Measured, the worst of all pairs |
| --- | --- | --- |
| Pass band | flat within 0.001 dB, 0 to 20 kHz from 44.1 kHz, as much of every other rate | everything together (level, moment, images, noise) stays within -173 dB of the true tone, so the level within 0.00000002 dB |
| Stop band | begins where the lower rate can hold nothing more: 22.05 kHz for 44.1 kHz | the same edge, with no allowance for folding |
| Folding, images and noise | below -150 dB of full scale. 24 bit ends at -144 dB | -179 dB |
| Delay | known exactly and taken out: the first sample out belongs to the moment of the first sample in | part of the first figure: a billionth of a frame would show |
| Length | the filter hears 130 frames ahead at 44.1 kHz, 3 ms. The mixer is half a second ahead, so nobody waits for it | 260 frames long |
| After a jump | as if it had always played | within -152 dB of the true tone, which is the rounding of the 32 bit float test file |
| Joins | two tracks of one rate run through it as one signal, so a gapless album stays gapless | with the joins |

The one compromise is the fall between 20 and 22.05 kHz, which nobody hears. These figures lie below what 24 bit can
hold, so no other player can sound better at this point. The same sound gives the same numbers however it is cut into
pieces.

**What it costs** in share of one processor core, in stereo, the worst of three runs on GitHub's Windows and Linux
machines; more channels take as much more. A song at the output's own rate costs nothing here, because the resampler
does not run.

| From, to | Share |
| --- | --- |
| 44.1 to 48 kHz, and back | 0.6 % |
| 96 to 48 kHz | 1.3 % |
| 192 to 48 or 44.1 kHz | 2.6 % |
| 44,099 to 48,000 Hz, the kind that computes between rows | 2.1 % |
| 44.1 to 768 kHz, the heaviest | 11.6 % |
| On top for the Visualizers: the finished sound once more, as 32 bit floats | 0.006 %. Should step 4 find that they need 48 kHz of their own, one more line of this table |
| The whole player: a FLAC file at 44.1 kHz on a device at 48 kHz, with volume | 1.2 % |

A processor four times slower than that machine would play the usual song with 5 % of one core.

**Filters never start from zero in the middle of the music.** An equalizer remembers the sound before, and one that
begins empty at a join gives a thump. So a new take is warmed up before it is heard:

- **After a change of the equalizer or the speakers:** the new filter first runs, unheard, over the sound just before
  the change, until its memory is as if it had always been on: as long as the equalizer's slowest band needs to fall
  below -150 dB, at most 1 s, and as long as the speakers remember, at most 0.43 s. Then old and new are faded into each
  other over 30 ms. For that so much of the joined songs is kept as it is before both.
- **After a seek:** the filters and the resampler start that much before the place asked for.
- **From one track to the next:** nothing is reset. The filters hear one continuous signal.
- **A test** compares the sound after a change with the same music played with the new setting from the start, on a
  strong 30 Hz boost. The control starts the filter empty and must fail.

*Keeps open:* playing speed, convolution and other effects with a memory: each states its warm-up.

### The equalizer

Built `[~]` (`native/audio/src/sound/curve.cpp` and `equalizer.cpp`), one stage behind the joined songs and before the
limiter. The host sends the whole wish as one record in the `sound` command, `equalizer`; what is no number or beyond a
limit is refused in a plain sentence, and what was set before stays.

- **One curve of three parts:** the plain sliders (10, 15 or 31, up to 15 dB), up to 64 bands of one's own (bell, low
  shelf, high shelf; 10 Hz to 24 kHz, 0.1 to 6 octaves wide, up to 24 dB), and a gain before it. That sets itself to
  minus the curve's highest point, so the limiter seldom works; a number of the user's own is possible. The state says
  whether the equalizer does anything, how high its curve goes and which gain stands before it.
- **The curve goes through the values the sliders show.** They overlap, so their gains are solved together. Between two
  of them it goes at most 1.3 dB beyond both. A slider reaches 1.3 times as far as the next one lies: narrower
  leaves deeper dents, wider makes neighbours work against each other.
- **It is the analog curve at every rate, 16 kHz at 44.1 kHz included.** Here the design was wrong. It wanted each band
  matched at 0 Hz, at its centre and at half the rate, and the trial showed what is left of that at 44.1 kHz: a bell is
  up to 2 dB off, a shelf up to 28 dB; the usual formulas are up to 9 dB off. Now every band has its poles and zeros
  where the analog one has them, and one short filter behind all bands adds what the whole curve still lacks near half
  the rate. It is as long as the curve needs: about 40 numbers for 31 sliders at 44.1 kHz, at most 8 at 192 kHz, and
  never more than 128.
- **A new curve is heard as if it had always been there.** The control thread computes it in about a millisecond. The
  mixer lets it hear up to a second of the kept sound, unheard, and only then chooses the place where the new take
  begins, so the long part never makes it late. While a slider is dragged each take is heard before the next one is
  made: the sound follows the hand and never waits for it to rest. That holds for every change of the future.
- **Behind a jump** the song is read from up to a second before the place asked for. That costs a few milliseconds.
  Where it reaches into the packet before, it costs that packet too, and the ones of [Monkey's
  Audio](#monkeys-audio-how-it-is-built) are long: by that table up to 0.45 s for a CD song packed as "Insane", 1.4 s at
  32 bit.
- **Flat runs no stage at all.** The sound is the file's own again, bit for bit, also after the equalizer was on.
- **What rings on behind the last song of all** fades to nothing in that song's last 5 ms. Between songs nothing stops.

| What | Measured, the worst on both systems |
| --- | --- |
| From the analog curve, 15 Hz to 20 kHz, 10 to 31 sliders and free bands, by an impulse | 0.005 dB at 44.1 kHz, 0.0015 dB at 48, 96 and 192 kHz |
| The same by a sweep through the whole player | 0.005 dB at 44.1 kHz, 0.0011 dB at the others |
| After a change, against the same music with that curve from the start, a boost of 12 dB at 30 Hz | -160 dB. It begins 30 ms after the wish |
| Behind a jump, against the uninterrupted song | -168 dB with ten sliders, -156 dB with 31 |
| A slider dragged over a tone, a hundred steps in a second | heard at most 63 ms later, without a gap; what it adds to the tone lies 84 dB below it |
| How often the limiter works on loud music | never, on Windows: 40 s each of ten recordings of real music in mono, their loudest sample brought to full scale, with nine curves that raise up to 12 dB. A bell of 12 dB at 60 Hz without the gain before it: up to 12 % of the sound |
| Its cost with 31 sliders, of one core | stereo 0.4 % at 44.1 kHz and 1.3 % at 192 kHz; eight channels at 192 kHz 5.4 %, more than the 2 % that are the limit in stereo, but only where all eight have sound: silent ones cost next to nothing |

- **Double precision:** it is what the mixer has anyway, and at 30 Hz and 192 kHz a filter's numbers lie so close to one
  that 32 bit floats would move a low band by several percent. Numbers below 1e-308, which make a processor a hundred
  times slower, become nothing.
- **Known limits.** A shelf narrower than 1.9 octaves overshoots, as the analog one does. With 31 sliders far up and
  down in turn, or a narrow band below 40 Hz, one second is not quite enough to forget what was before; what is left
  fades on unheard. When the equalizer is switched on within the first second behind a jump, less sound is there to warm
  up on. The kept sound takes 1.4 MB in stereo at 44.1 kHz and 22 MB with eight channels at 192 kHz.
- **Checked a second time by the lead,** with formulas written anew and 48 random curves at four rates, through the
  built module in memory: at most 0.006 dB off from 15 Hz to 20 kHz, no worse with 31 sliders and five free bands
  together. 1500 wild changes, one every 10 ms, with jumps between them: no gap, no stall, no number that is none.
- *Keeps open:* a curve for each output device and presets, both the host's; a curve per channel, which needs one more
  field in the record.

### The speakers: one stage, behind the ring

Built `[~]` (`native/audio/src/sound/staging.cpp`, `lows.cpp` for the bass and `surround.cpp`). The order is: joined
songs, [the voice's lift](#voice-boost), equalizer, **ring**, speakers, Night Mode, limiter, take. The host sends the
whole wish as one record, `speakers`, in [the device's row](#what-holds-for-each-device). What is no number or beyond a
limit is refused in a plain sentence, and what was set before stays. The state names the speakers that are used and says
whether anything is done for them and how many dB of the level that takes.

- **Why behind the ring.** The same song has to give the same picture. Were the ring behind this stage, four speakers
  that repeat the front pair, a balance to the left or a quieter centre would each change every Visualizer.
- **Why not in the speaker map,** where a plain copy to the back would cost nothing: it would stand before the ring, and
  there would be two places for one thing.
- **Which speakers there are** is what the device says, or what the user says instead: headphones, stereo, 2.1, four,
  5.1 or 7.1, and any single one but the front pair can be taken away. Only this goes to the speaker map, so a voice in
  5.1 is heard from the front pair where no centre stands. Where a device has two pairs besides the front one, four and
  5.1 mean the back pair. The device keeps its channels, those without a speaker are silent, and nothing is opened anew.
- **The equalizer passes over silent channels:** nothing comes in, nothing is remembered, so nothing is computed, and
  the numbers are the same to the bit. A stereo song on eight speakers costs a sixth more than in stereo, where it cost
  four times as much.
- **Level and distance.** Up to 24 dB either way, up to 10 m; 0 m is one that nobody has measured, as far away as the
  farthest. The nearer ones wait for it. Parts of a frame count: half of one at 44.1 kHz is 4 mm, and two speakers that
  are off by that lose 2.4 dB at 20 kHz where both are heard. A short filter sets them right up to 20 kHz.
- **Bass below a chosen frequency** (40 to 200 Hz) goes to the bass speaker. Without one it goes to the front pair, the
  centre's by halves, because at such long waves the pressures add up and not the powers. A small speaker gets the sound
  **less** its lows, so both together are the sound by construction. The slopes are a Linkwitz-Riley's of the fourth
  order, 24 dB an octave, but without its turning phase: the filter looks as far ahead as back, which costs nothing half
  a second before the ear.
- **The 10 dB of the bass channel.** An amplifier for films makes that channel 10 dB louder, plain speakers do not. One
  mark, `boosted`, says which it is. With it the redirected bass goes out 10 dB quieter; a film's own bass channel is
  made for such an amplifier and stays. The mark is off: too little bass is heard and corrected, 10 dB too much is a
  shock.
- **The same everywhere** repeats the front pair at the back and at the sides, number for number, so the sound can stay
  `pure`. Where there is a crossover the copies have no lows: the bass speaker would get them once from every pair.
- **Surround** looks at both channels in blocks of 43 ms, frequency by frequency. What they share is for the centre;
  what neither shares nor lies on one side only is the room, for the back. A sound on one side stays there. The front
  gives away what the others get, by the weights with which it would come back ([section 3](#3-sample-formats)), so
  **folded down it is the song by construction.** Above 20 kHz all stays in front. The trial that chose it:

  | dB of a sound in a band | A voice in the middle, left in the front pair | A guitar on the left, in the centre | The same, at the back right |
  | --- | --- | --- | --- |
  | A fixed matrix | -11 | -4 | -7 |
  | Looking at what is shared | -15 | -13 | -37 |

  The price: a beat is heard up to 40 ms before itself, 24 dB down in the centre, 28 in front, 39 at the back.
- **A song with speakers of its own is not spread.** That is one with more than the front pair and a bass channel. From
  the one to the other it goes over in 30 ms.
- **Small ones.** Mono is the half sum of each pair. Balance makes the other side quieter and nothing louder. Swapped
  sides are the wires, so level and distance stay with the place. Crossfeed, only where there is but a front pair, gives
  each ear what the other side has below 700 Hz, falling above that; it touches only what the sides do not share, so a
  mono song keeps its tone to the last bit.
- **Nothing here follows the loudness of the music:** twice as loud in is exactly twice as loud out.
- **All of it is made as much quieter as a stereo song may need,** every speaker alike. How much was measured on ten
  recordings of real music, and on the same pressed until they were nearly square waves. **The recordings are mono:**
  each was played on both sides alike, and beside another one as two sides that share nothing. Most real mixes lie
  between the two, but none was among them; if one goes further, the limiter catches it:

  | For | It may reach | It takes |
  | --- | --- | --- |
  | Everywhere without a crossover, mono, balance, swapped sides | full scale | nothing |
  | Bass to a bass speaker | 2.2 times (both sides' lows together) | 6.8 dB, with `boosted` 2.9 dB |
  | Surround with a centre | 2.0 times | 6.0 dB |
  | Surround without one, bass to the front pair | 1.45 times | 3.2 dB |
  | Crossfeed at 0.75 | 1.5 times | 3.7 dB |

| What | Measured, the worst on both systems |
| --- | --- |
| All speakers behind a crossover together, against the sound | -313 dB; the slopes true to -97 dB |
| Folded down to stereo again, five arrangements, both kinds of upmixing | -316 dB |
| A delay, 44.1 to 192 kHz, up to 20 kHz | within 0.8 ns, and no level is off by more than 0.00043 dB |
| After a change on the way, against the same room from the start | -186.6 dB. It begins 30 ms after the wish |
| Behind a jump, against the uninterrupted song | -109.0 dB; surround -37.1 dB in one speaker, because its blocks lie elsewhere there, and -321.6 dB folded down |
| How often the limiter works on a stereo song because of it | never: the same ten recordings, made stereo in those two ways, in ten rooms, as they are and pressed 4 times |
| It remembers at most, at 44.1 kHz | 0.43 s: surround 0.23, bass below 40 Hz 0.16, a speaker that stands 10 m nearer 0.03. Everywhere, crossfeed and the small ones alone need less than 0.01 s |
| It looks ahead at most | 0.2 s |
| 31 sliders at 192 kHz, of one core | a stereo song 1.21 % in stereo, 1.40 % on eight speakers |
| A room of eight speakers, of one core at 48 and at 192 kHz | everywhere 0.19 and 0.75 %, bass 0.31 and 1.14 %, surround 0.55 and 1.95 %, all at once with eight unlike distances 0.98 and 2.93 % |

- **Known limits.** Surround with a crossover, on eight speakers at 192 kHz, takes more than the 2 % that a stage may
  take in stereo. When the arrangement is changed while a song in 5.1 plays through the equalizer, the equalizer hears
  the sound just before the change as it was on the old speakers.
- **Checked by the lead on real stereo (24 Dec), nine songs and a tone of the FLAC and APE test sets, on 5.1:** surround
  reaches 1.13 to 1.41 times the song's own peak, so half of the 6 dB is never needed by them; bass to the bass speaker
  and crossfeed stay at or below 1.05. The limiter did nothing. Folded down the song is back to 7e-8, and two joined
  songs are one song to the last bit with every wish. A hard beat out of silence is heard 5 ms before itself 29 dB down
  in the centre, 10 ms before 33, 20 ms before 53: to be judged by ear.
- **A wish changes the room and not the loudness.** Louder or quieter by a click is what a listener notices first, so
  the render thread gives back what the stage took: the volume is multiplied by it and ends at full scale. Up to about
  half the volume (surround 50 %, bass to a bass speaker 45 %) nothing gets quieter; above that the loudness stops
  rising instead of being cut off. It follows the volume, never the music. What was taken lies beside every frame of the
  take, so both change in the same frame, also where one wish fades over into another. Measured with wishes that come
  and go every few hundredths of a second: -162.6 dB away from a song without any. A volume that is dragged past the
  place where the loudness stops adds -102.7 dB to a tone. Without a wish nothing is multiplied, and at full volume
  every number stays what it was. A [consent's](#11-both-systems) limit is one here, too.
- *Keeps open:* a level or an equalizer curve per speaker measured with a microphone, more than one bass speaker, other
  weights.

### Night Mode

Built `[~]` (`native/audio/src/sound/night.cpp`; `meter.cpp` makes the line it is planned from). For listening at low
volume: inside a song the loud places are turned down and the quiet ones up. ReplayGain is something else, it gives a
whole song one level. Off by default: `night=True` in the `sound` command, one strength. It stands behind the speakers
and before the limiter. It hears nothing and follows nothing: what it does is settled before the song begins.

- **Every section goes half of the way to the loudness of the whole song.** So the song stays about as loud as it was
  and its range of loudness is halved. The whole is the album's loudness where that is known, so that an album's quiet
  song stays a quiet one, or the song's own if every song is brought to one level, or if only that is known.
- **The Visualizers see nothing of it,** and a wish for the equalizer or the speakers never changes the gain. All
  channels get the same one, so nothing moves in the room.
- **It comes and goes within a second,** because it changes how loud the music is. Once it has gone every number is the
  file's own again and the sound is `pure`.
- **It needs nothing more of the track.** With the half second that is mixed, the speakers and the limiter, a step back
  is 0.70 s of the reel at most, and it can go back one second. One more stage that looks ahead may need a longer reel
  (`kKeptSeconds` in `reel.cpp`); a test fails before that is forgotten.

#### Night Mode planned ahead

- [~] **The whole song is looked at first** (operator, 27 Dec: a gain that follows the music as it plays always fails;
      look at the waveform early and prepare the change beforehand, or keep it fixed). Until that day a slow hand
      followed the last two seconds. It is gone.
  - **The song's loudness line.** The pass that [measures a song](#measuring-a-song) also gives two bytes for every half
    second: how loud it is to the ear, and its highest value between the samples. 960 bytes for four minutes. It lies in
    the library's database [beside the waveform](Library.md) (operator: "our database can contain waveform
    information"). `track`, `next` and `measured` take it as it is, as `line` in the record of what was measured.
  - **The waveform cannot serve,** not even for the highest values. Peaks do not say how loud something is to the ear.
    It has a fixed number of places whatever the song's length, so one of them is 3.6 s long in a mix of an hour. It
    counts the samples and not what lies between them. And a plan out of two things from the host needs both of them to
    fit together.
  - **The line is cut into sections where the song itself changes:** of all ways to cut it the one whose half seconds
    lie nearest to the loudness of their sections, with a price for each further section, so that only a change that
    lasts or is large is one. None is shorter than 8 s.
  - **Each section gets one level,** at most 12 dB up or down, and inside a section every number is multiplied by the
    same one, to the bit: a beat, a phrase and a fade stay as they were mixed.
  - **Neighbours whose levels lie less than 1.5 dB apart become one section,** the nearest two first. Nobody would
    notice the difference, but the way between them is a movement.
  - **A place that would move for longer than it holds its level gets none of its own** (lead, 27 Dec). It goes to the
    neighbour whose level is nearer, the worst such place first. Only ways that are heard count: next to silence there
    are none, and silence itself always stays apart from the music beside it.
  - **Between two sections the level goes in a straight line, 3 dB a second,** and always in the quieter one: down
    before the loud one begins, up once the quiet one has begun.
  - **A lift ends where the section's highest value would be 1 dB below full scale,** with everything counted that
    raises the song before the limiter: ReplayGain, and channels that are mixed for fewer speakers.
  - **Silence is not lifted.** From 30 dB below the song on the lift gets less, at 42 dB it is none. The way to a silent
    section and out of it lies inside the silence.
  - **A song that dies away does so at the level it has.** Else its closing fade would be a quiet section and be lifted
    by 5 to 12 dB while it fades: that would have been so in at least a third of 60 songs from the operator's disk. A
    quiet ending that does not fade is lifted.
  - **It hangs on the place in the song and on nothing else.** Behind a jump the gain is that of playing on, to the bit,
    and tomorrow they are the same as today.
  - **From song to song** both plans are known. Where the music goes on, one level goes over into the next as between
    two sections. A song that has nothing to do with the one before has its own level some 30 ms behind its beginning.
    While two lie over each other there is one gain for both, with which they are together as loud as if each had its
    own.
  - **A song without a line has one level:** that of its file, or half of the way to its album's where tags tell the
    loudness of both, as far as its highest value allows. When its line comes in the middle, it goes over to its plan at
    3 dB a second. Measuring takes 0.4 to 1.8 s for nearly all formats. What has no end, a radio station, stays at one
    level.
  - **The plan is made when a song is loaded, and not stored:** ten hours of music take 94 ms on GitHub's Windows
    machine, a song no time that counts. So a better way of making it needs no second pass over the files.

**Why these figures.** AC-3's profile "film light" is the pattern: 2:1 above and below a middle range, a lift that ends
(6 dB there; the 12 of the one for music are second-hand, no document of Dolby was at hand for them). We have no
middle range that is left alone, because we know the song's own loudness and the gain is nothing there anyway. MPEG-D
DRC has a "late night" effect for just this use, and leaves its figures to the encoder; that one is computed before the
song is heard, too, and travels with it. The price of a section and the 1.5 dB are tried on the six songs below and on
360 others, chosen by chance from the operator's disk: with them those got four sections each on average, and their
level moves in 2.5 % of the time.

**Measured, not heard yet.** Six of the operator's songs with much between quiet and loud, through the real core in
memory. The range is that of EBU Tech 3342 (the last three seconds each, from the tenth to the 95th of a hundred) in LU.
"Moves" is the share of the song in which the level changes by more than 0.3 dB within a second, and by how much in a
minute. The hand that is gone is there to compare. Evidence: `.artifacts/evidence/media/night_planned/`.

| Song | Range as it is | The hand | Planned | The hand moves | Planned moves | Levels it holds |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 14.8 | 9.7 | 10.5 | 37 %, 21 dB | 5 %, 5 dB | 9 |
| 2 | 17.5 | 9.4 | 10.0 | 17 %, 15 dB | 5 %, 6 dB | 8 |
| 3 | 15.2 | 9.8 | 11.1 | 54 %, 39 dB | 3 %, 4 dB | 3 |
| 4 | 12.9 | 7.0 | 8.0 | 30 %, 19 dB | 4 %, 4 dB | 7 |
| 5 | 11.6 | 6.9 | 7.7 | 31 %, 20 dB | 2 %, 3 dB | 5 |
| 6 | 13.4 | 7.8 | 7.4 | 48 %, 30 dB | 9 %, 10 dB | 8 |

- **Eight places of 20 s, 26 dB apart:** every one is half as far from the song as before, to within 0.5 dB; the range
  goes from 20.0 to 13.0 LU.
- **The limiter has nothing to do.** A soft song that is made 9.9 dB louder than its file and has one sharp beat in its
  quiet section: that beat goes to -1.1 dB of full scale, where the whole lift would have brought it to +5.9.
- **What it takes** is most while two songs lie over each other, because every frame has a gain of its own then: 0.28 %
  of one core of GitHub's Windows machine at 48 kHz, 1.4 % at 192 kHz. While one song plays it only multiplies; that was
  not measured by itself.
- **The follower's first listening** (27 Dec, 80 s of one song): "it went randomly soft a few times", "it adjusted
  softer on its own over time". Something of the PC's own levelled the sound a second time then, also with Night Mode
  off; [the way past it](#past-the-pcs-sound-effects) is built since.
- **A place that only slid** stood in song 3 until 27 December: up by 12.6 dB in 4 s, 2 s at that level, down again by
  5. Now it has the level of the quiet ending behind it. None of the 360 other songs has such a place. In one of them
  silence at its end is no longer counted to the loud part before it, which nobody can hear.
- **Judged by** the lead, from the loudness line of each pair (27 Dec: nothing waits for the operator's ear; they may
  listen whenever they like). Three pairs of 40 s lie there, without and
  with Night Mode, equally loud, each round the greatest change of level in its song: up into a quiet ending (1), down
  before a loud part (2), and up by 7.7 dB within 2.6 s into a quiet ending (3).
- *Keeps open:* another strength, if somebody has a use for it; a way that follows the volume and not a switch.

### Voice Boost

Built and [audited](../../Audits/Voice_Boost_2026-12-31.md) (`native/audio/src/sound/voice.cpp` finds the voice,
`lift.cpp` raises it). Off by default: `voice=True` in the `sound` command, one strength. Off bypasses both the lift and
the level cut. The future Settings slider controls power only while the switch is on.

- **The leading voice's pitch is found when the song is [measured](#measuring-a-song),** in one pass and never while it
  is heard (operator, 27 Dec: what follows the music as it plays always fails). In each fiftieth of a second every
  height from 90 to 785 Hz is asked how far its first twelve overtones stand out of what both sides share. The line is
  the way through the whole song on which they do so most, with a price for every leap. It is decided at the end of the
  pass, once the [beats](#a-beat-map-per-song) are known:
  - *What repeats is no voice* (operator, 29 Dec). `Alike` says which 15 beats lie like this one, by the hits around
    them; what half of those places have in common is taken out first. What sounds in them is never compared with each
    other, which is what a patent on this has (US 9,093,056, until 2033).
  - *A singer keeps to a range:* first it looks round the usual one, 260 Hz, then twice round this song's own.
  - *How sure it is* says how much of the whole sound lies on the voice's overtones, held over two seconds, so that
    nothing wavers with a syllable. A song without a map, one over twelve minutes and one with parts of several rates
    are decided without what repeats.
  - *Cost:* 0.3 s for four minutes while it listens and 0.45 s at the end; 22 MB while a song of four minutes is
    measured, 67 at most.
- **Along that line the overtones from 120 Hz to 9 kHz are raised by up to 5.6 dB,** seven parts of it on what
  [surround](#the-speakers-one-stage-behind-the-ring) calls shared, three on each side as it is, so that a voice that is
  spread wide does not fall behind. A channel of its own in the middle and a song in mono get all of it. It follows no
  loudness: twice as loud in is exactly twice as loud out.
- **The song is played 1.5 dB softer with it.** The steady lift is 1.1 dB. This leaves more of the backing audible
  and takes the edge off the raised voice. A song without a line stays as it is to the last bit.
  A line arriving during playback glides in over four seconds.
- **It stands in front of the equalizer and is for the ear alone.** The Visualizers get the song without it, through a
  second memory of the equalizer (`Finish::curve`). `Lift` changes nothing itself: it says what is to be added to a
  frame, out of the reel's kept sound and the line. So a step back, another row and a cut anywhere give the same
  numbers. Behind a jump its blocks lie elsewhere; what it adds is off by -30 dB of that.
- **Earlier measurements at the original 9 dB lift and 3.8 dB cut**, on 20 songs with a made voice laid into passages
  nobody sings in: 3.9 dB in the middle, one song in ten 1.7 or less; at 6 dB it would be 2.7. In 21 of 24 songs it does
  more where the song's own singer sings than where nobody does. Tried and dropped: [page
  03](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#speakers-upmixing-and-headphones).
- **Where it must miss:** where nobody sings the leading instrument is raised, about 2 dB. A gain that moves with the
  pitch leaves something in the music, 13 dB below it, where the voice is and some 15 dB softer than the voice.
- **It wavered while somebody sings** (heard by the operator, 30 Dec, in one song and not in another; mended the
  same day). At the sung lines of the operator's songs the lift asked for moved by more than 3 dB within a tenth of a
  second in 17 % of the time, now in 0.3 %. With all that a made voice does to it, it jumped in 31 % of the time and now
  in about 18, on songs nothing was tuned on; the voice stands as far forward as before. What did it:
  - *The height was wrong* in 40 % of the places, now in 33. What stands in the middle counts by how alike the sides
    are, twice; a side alone hardly does; a leap that is no step costs four times as much; what counts as the ground is
    higher.
  - *The certainty* held over a phrase, and *2 dB of steady lift* on what both sides share, for an "s" or a "t", which
    have no height.
  - Tried and dropped: a price of its own for an octave (nothing), blocks twice as long (better for a spoken voice,
    worse for a sung one, twice the time), more or fewer overtones (nothing).

  Figures: `steady.py`, `grid.py` and `final.py` in the evidence folder.
- **Earlier results on real singers** (30 Dec; whole songs whose singer has a track of his own; 30 to work with, 30 kept
  aside and looked at once):
  - *The wrong height is taken* in 27 % of the sung places of the songs kept aside, before in 35; better in 27 of the
    30. On the songs it was made with 21 %, before 31. The aim, one in five, is not reached on songs it does not know.
  - *It is much steadier:* the lift moves by 0.13 dB within a second, before by 1.06, and never sags. The operator's
    measure: "Reliable and not wavering is more valuable than extra loudness though both are nice."
  - *The singer stands further forward,* 2.3 dB in the middle song, before 2.1. Of 13 ways to say how sure it is, the
    ones that hold back best where nobody sings sag while somebody does, so the steadiest was taken.
  - *What repeats* brings nothing by itself on real singers, where a made voice had promised 5 to 8 points; with the
    better choice it brings 3, in 23 to 25 of 30 songs.
  - *Still open:* leading instruments can be raised between phrases. The [listening
    comparison](../../Audits/Voice_Boost_2026-12-31.md) covers the new balance and the remaining risk.
- **The switch is quick, and what has only been measured comes gently** (operator, 30 Dec: "VB should only kick in
  quickly if it is toggled while a song is playing. If it is enabled in general and its data changes it should gently
  get there").
  - *Switched* by the listener, it is there or gone within 30 ms, also in the middle of a glide.
  - *A line that comes while its song is heard,* another one or none at all is gone over to in four seconds, by the
    place in the song: the lift and the level cut go together. Nothing is mixed again, the
    Visualizers see nothing of it, and the parts of one song go on with it.
  - *A song that nobody has heard yet* is right from its first frame on. So whoever plays songs keeps what was measured
    and gives it along with `track` and `next`. The test player does so until it is closed. The library has to store it
    for good, by `measured_by`; then a song glides once at most.
- *Figures and scripts:* `.artifacts/evidence/media/vocal_boost/20261230_real_singers/`, and before it
  `20261229_truth/` beside it and `.artifacts/evidence/media/beat_map/20261230_repeats/`.

### Past the PC's sound effects

- [~] **The player can leave out what the PC does to its sound** (operator, 27 Dec). Built 27 Dec, proven on pretended
  devices, and the same day on the operator's own [device](#the-operators-listening).
  - **Windows calls it a raw stream** (`AUDCLNT_STREAMOPTIONS_RAW`). The device stays shared and other programs sound as
    before. Off by default: who has an equalizer or a correction for headphones in Windows wants it heard.
  - **It is a wish about the way to a device:** `raw` in [the device's row](#what-holds-for-each-device), beside `alone`
    (`Setup::raw`). So it holds from the first sound on a device, also where the system has changed to it by itself.
  - **The state's `device` says it all:** in `all`, for each device, whether it offers this; in `raw`, whether the sound
    goes that way, and never only that it was asked for; in `effects`, one sentence why it cannot. All of it is known
    before the first press, so a switch is greyed with its reason from the start.
  - **Windows is asked for the mix of such sound with the same properties,** and only then is the stream opened. The
    usual stream is now asked in this order too, as in Microsoft's own example. A raw mix can have another rate or other
    speakers.
  - **Switched while a song plays,** the sound fades, the stream opens anew and goes on at the same frame. A wish that
    changes nothing interrupts nothing.
  - **A device that refuses plays as before,** whether it says no to the question, at the opening, or takes three
    streams and plays none. The state says so. It is asked again when the user moves the switch, and not before.
  - **On Linux it is never on offer.** Effects are devices of their own there, and who chooses the device behind them is
    past them; the state says that.
  - **What Windows promises.** `System.Devices.AudioDevice.RawProcessingSupported` is written down for each device;
    reading it opens nothing. Microsoft: if it is true an application may ask for a raw stream, if it is false it may
    not. A missing one counts as no, as in Chromium.
  - **What it does not promise.** That the opening succeeds: Windows has an error of its own for that
    (`AUDCLNT_E_RAW_MODE_UNSUPPORTED`). And that nothing is left: an effect that a driver has hooked in *for the whole
    device* "is always applied, even to raw streams". Only what works on one stream is certainly gone; what works on a
    group of streams can have a raw form of its own. The operator's Realtek has none of that kind that touches the
    loudness. Where another PC has one, the ways left are its switch in the driver's own window or in Windows' settings,
    and using the device alone.
  - *Keeps open:* on Windows 11 an open stream can be asked which effects work on it, by name, and which of them it may
    switch off
    ([`IAudioEffectsManager`](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nn-audioclient-iaudioeffectsmanager)).
    The state could then say what is left. Not needed on the operator's PC.
  - Sources, all Microsoft's: [stream
    options](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/ne-audioclient-audclnt_streamoptions), [the
    property](https://learn.microsoft.com/en-us/windows/win32/properties/props-system-devices-audiodevice-rawprocessingsupported),
    [who may ask](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/audio-signal-processing-modes), [the
    order of the calls](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/low-latency-audio), [what
    stays](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/audio-processing-object-architecture).
#### The operator's listening

- [x] **It works on the operator's PC** (27 Dec, 119 s of one song, the PC's output read beside it for the last 35 s, on
  their yes). With the effects skipped, what comes out is as loud as what the player sends, to 0.1 dB in three of four
  stretches, with Night Mode off and on; the fourth is short and within 0.4. With the PC's effects it is 7 to 10 dB
  louder. The switch moved seven times in the song without a gap or a late block. Evidence:
  `.artifacts/evidence/media/pc_effects/20261227_listening/`.
  - **They preferred the sound with the PC's effects,** "but it's not about preference but accuracy". The accurate one
    is the skipped one. The two were not equally loud, and of two sounds the louder one usually pleases more, so this
    does not say that the effects themselves sound better. The option stays off by default.
  - **Surround was 13 dB softer than Everywhere** at the same volume, and 7 softer than the song as recorded. The stage
    [takes 6 dB](#the-speakers-one-stage-behind-the-ring) for Surround and can give them back only below half the
    volume, and this run was at full volume. To be judged when the player gets its own volume, because a listener takes
    it for a fault.
- [ ] **Night Mode heard by itself,** with the effects skipped: the [planned one](#night-mode-planned-ahead). The one
      that the operator had on three times in this run is gone.
- [~] **The level the test player begins at,** -10 dB in place of -20 (lead, 27 Dec: the operator asked for it for their
  own run; built 29 Dec). The run of 27 Dec began there, and 11 seconds after the
  skip was switched on the operator went to 0. A song is then at -28 LUFS, 14 dB below what streaming services play, and
  a loud master that nobody has measured yet at about -18, still below them. So whatever the PC adds, no start is louder
  than what the same PC plays otherwise. With the effects skipped the player at 0 dB plays at -18 LUFS, only as loud as
  its start was with the PC's 20 dB: what is missing then belongs to the volume of the PC.

## 14. For the next builder

Written at the changes of builders from 23 to 26 December 2026. The media host is a task of its own. It sleeps on [the
event](#how-python-is-woken) and says whose sound the Visualizers hear (`QuickDisplayVisualizerOwner.hear`, with
`state["ring"]`, and anew whenever another name stands there).

**The controls run on five machines side by side,** each on every fifth of them, and a last job puts the five lists
together: it fails unless every control was tried exactly once. The slowest took 36 of its 60 minutes (28 Dec, 763
controls). GitHub's machines differ by more than half among themselves: the build beside them takes 27 minutes on a fast
one and was stopped at 40 on a slow one, so all have 60 now. When three quarters are used up, raise the number of parts
in the workflow; nothing else has to change.

### A decoder, from the file to its tests

| Step | Where |
| --- | --- |
| 1. The name | `CodecId` in `src/codecs/codec.h`, `kCodecs` in `src/python_values.h`, `CODECS` and `FILTER` (`LOSSY` too) in `tools/smp_player.py` |
| 2. The container | `src/containers/<format>_file.cpp` for the interface in `container.h`; `open.cpp` knows it by its first bytes, and `behind = true` there if an APE tag may stand at the end. All lengths and places in a file are checked here, before anything is asked for |
| 3. The codec | a folder in `src/codecs/`, its maker in `makeCodec` of `src/track.cpp`. Delay, run-up, padding, gaps and fades are the track's work, never the codec's |
| 4. Outside code | pinned in `libraries.json` with its hash and that of its licence; `"ships": false` if only the tests use it. Its headers stay in the codec's folder (`LIBRARY_HEADERS` in `tests/test_audio_module_build.py`) |
| 5. The build | the new files in `CMakeLists.txt`; libraries of the tests beside `alac` and `lame` there |
| 6. Its own tests | `tests/<format>_test.cpp`; `alac_test.cpp` and `wavpack_test.cpp` are the pattern. An encoder makes the file from `makeSound`, then `proveExact` (every sample, the length, forty jumps), `proveGaps`, `proveDamage`, `proveCuts`, `proveLimit` and [`survive`](#damaged-files-made-by-chance) from `tests/support.h`; a container with checksums gives `survive` a function that makes them right again, and `mend` in `tests/mend.h` calls it. For [the search](#the-search-that-learns) the format's name goes into `keepStart` there, into `FORMATS` of `native/audio/search.py` and into the choices of `audio-search.yml`, the test that damages it into `TESTS`. `AddFileKind` puts the format into every test that holds for all of them; how many there are stands in `join_test.cpp`. The end of `makeSound` is silence in 8 bit, so a last packet of it is hardly longer than its head: where a packet must have a body, take `makeLoud` |
| 7. The second judge | a file per encoder and kind in `judge_files.py`: `"same"` (as FFmpeg and as the original), `"like"` (as FFmpeg, the original is not known), `"cut"` (as FFmpeg up to where the file breaks off), `"published"` (the hash that FFmpeg's project gives, where the pinned FFmpeg is older than what is known), `"frames"` and `"vectors"` (`judge_outside.py`), `"drawn"` (packets drawn at random by the test program, judged band by band in `judge_drawn.py`), `"refused"` with the sentence word for word, or a lossy format with its figure in `TOLERANCES`. Files of others are pinned in `tests/outside.json`. `judge.py` unpacks each with the core and with FFmpeg and first proves that it would notice a spoiled one |
| 8. Controls | one in `controls.json` for each piece whose loss should be noticed: the code word for word, once in its file, and the test that must fail |
| 9. The pages | the tables in [2](#2-the-decoder-interface) and [12](#12-proof-and-licences), the format table on [page 03](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#who-does-what-ours-and-the-guest) |

**The build runs on GitHub only,** from a pushed commit
([how](../../Guides/GitHub_Remote_Build.md#the-audio-core)): about 15 minutes for Windows, 30 for
Linux with all controls. No module lands unless the whole run is green. Before a push
`tests/test_audio_module_build.py` finds a control whose code is not there. The engine, the joins, the equalizer, the
speakers and the FLAC container can be tried in WSL within a minute, without any library and under a thread checker,
too: `.artifacts/handover/engine_trial/` (not in Git, the lead has it). What Python calls or reads decides
`SRPSS_AUDIO_CORE_ABI` (`src/abi.h` and `core/audio/core_module.py`).

### Sound and devices

- **Nothing of ours is heard on the operator's computer** but the lead's own technical plays: rare, soft, short, shared
  with what else plays, and recording only our program's output (their standing yes, 27 Dec). Exclusive use of a device
  still needs their yes to that one run. No test,
  tool or script opens a device, asks it for its formats or changes a volume, not even silently, and WSL plays on the
  same speakers. Everything plays into the memory output. A consent holds at most -40 dBFS, and none lies in the
  repository.
- **The one road to a device** is the listener's own press on Play in `tools/smp_player.py` ([11](#11-both-systems)).
  Its module is the only one that has it. Nobody but the operator and the lead starts that tool without `--memory`.
  `tests/test_smp_no_sound_here.py` holds all of it and reads the sources as text.
- **Published test files** are fetched by a list with source and size; Monkey's Audio's, the FLAC testbench, the MPEG
  vectors and the five HE-AAC files of FFmpeg's collection (27 Dec, about 32 MB) are admitted. The last two lie in
  `D:/SRPSS_Keep/Audio Test Sets`, too, for trials here. Heavy output goes to D:.

### A deck is not a song

For whoever puts something into the reel. A song may have [several
parts](#a-song-of-several-parts), each with a deck, so inside one song the rate, the channels, the speaker map and even
the stored loudness may change (chained Ogg has comments in every recording).

- What belongs to the **song** (its number, length, position, state) is asked of `deck->song()`; what belongs to the
  **sound** (format, filter, map, level) of the deck. `Segment::deck` names the deck, `Segment::track` the song.
- A filter that must not begin anew inside a song belongs [behind the reel](#what-stands-behind-the-reel), at the
  stream's rate, as the equalizer and the limiter do.
  One that is kept per deck begins anew at every part.
- A setting per song has to hold for all its parts: `Engine::cue` is where every deck gets its own.
- What was measured is one number for all parts and lies with the song (`Song::measured`); a part's own tags lie with
  its deck and win. What the ear gets of the measured ones is settled when the song's first frame is heard
  (`Song::begun`).
- `Contents::next` is all a container has to say about it. A new format that cannot change on the way leaves it alone.

### Traps

- **Every length in a file may be a lie,** in tags too: a damaged APE tag behind an MP3 once took sound with it.
- **A control's test** runs in a copy that holds `native/audio` only, so it may not use the recorded song, and the
  source must still compile without the piece: no variable may be left unused. A change of the code around an older
  piece can bring that about too; the trial in WSL says so.
- **Compilers differ.** Windows' refuses a local or a parameter that hides a member, a member function or a global, has
  `near`, `far` and `small` as words of its own, and takes `std::vector<T> name(size_t(X));` for a function; Linux'
  refuses a structure begun with fewer values than it has, so every new member gets a default, and stands behind what
  others fill in by its place.
- **A file that begins or ends with an edge rings** when its rate is converted: up to 0.6 dB too loud for less than a
  tenth of a millisecond, which is right. Tests of loudness begin softly or at the output's own rate.
- **A pause lets go of the device after three seconds,** not at once.
- **A pretended device plays at a device's pace,** 10 ms of sound in 10 ms, until the engine has ended. One that played
  50 pieces as fast as it could was done before a slow machine had asked for the fade.
- **A library's own threads, files and lengths** decide whether it may ship. ALAC's reference and Monkey's SDK failed
  that and are encoders in the tests only.
- **Until the new modules have landed,** `tests/test_smp_gate.py` fails here after a change of the ABI: the installed
  ones are older.
- **A part of the state that changes by itself** has to ring the control thread (`control_.ring()`), and has to stand in
  `State::isNews`, or a host never hears of it.
- **The clock of a player that stands is old.** `clock.heard` is then the moment of the last sound, not now. Time comes
  from `perf_counter_ns`, or in memory from what was played.
- **Two songs are unpacked side by side.** While one waits for the disk, the other can change the state at any moment: a
  test that compares two readings asks `settled()` first.

### Monkey's Audio: how it is built

**A decoder of our own `[~]`; the SDK is encoder and second opinion in the tests.** The SDK starts threads of its own
even when told to use one, reads files through classes of its own, is 200 KB of code, and memory overruns in it were
mended only lately. Its arithmetic was read there; no line of it was taken.

| Part | Where |
| --- | --- |
| The file, its table and its words | `containers/ape_file.cpp`. The sound is written in words of four bytes, back to front, counted from the first packet on, and a packet may begin inside a word. It is handed on in the order it was made in |
| The range coder and the numbers | `codecs/ape/ape_numbers.h` |
| The long filters, by level: none, 16, 64, 32 and 256, 16 and 256 and 1280 taps | `ape_filter.*`, in SSE2, which every 64 bit processor has |
| The short predictor and the leaking sum | `ape_predictor.h` |
| Packets in slices of 2048 frames, pairs, checksum, sample formats | `ape_codec.cpp` |
| The tests: the SDK; an encoder of our own for what the SDK no longer writes; outside files, pinned by hash | `tests/ape_sdk.cpp`; `ape_pack.cpp`; `outside.json`; all of it used by `ape_test.cpp` and the judge |

**What the files do not say, and what else surprises:**

- **24 bit sound of 2019 to 2022** ("interim") was computed with wider sums in both kinds of filters, and nothing marks
  it. A 24 bit packet whose checksum fails is unpacked once more the other way; the way that was right last is tried
  first. So a damaged packet of 24 bit sound costs twice the time. The FFmpeg we pin gets such mono files wrong; the
  values its project has published since then are the judge.
- **Every version from 3.99 to today writes 3990.** Before 3.99 the numbers are packed in another way and the encoders
  left out up to four last bytes of a packet that decide nothing. Before 3.98 the long filters learn in other steps and
  the head of the file is another one, which does not say how long the sound is. Before 3.95 the two channels know
  nothing of each other.
- **Pairs among many channels** are front, back and side speakers, in 16 and 24 bit only, and none at all in five
  channels. Two channels are a pair at every depth.
- **Floats** are stored as whole numbers of the same order, so they come back bit for bit, "no number" included. One bit
  in the file's head says that they are floats, and no checksum we could ask covers it: 32 bit whole numbers taken for
  floats were loud noise from start to end, found by [damage made by chance](#damaged-files-made-by-chance) on 26
  December 2026. Most files also hold the head of the WAV file they were made from. If that one names the other kind of
  number, the file is refused in plain words `[~]`. A file without such a head is believed: the noise stays below the
  limit of [no sound](#damage-inside-a-song). Only the sum over the whole file can tell, and
  [`Measure`](#measuring-a-song) asks it `[~]` (29 Dec): if the sum is wrong, and right with that one bit turned, the
  file is refused there in the same words. So such a file is read twice. Playing alone does not notice it.
- **The likeliest number still takes 1.74 bits,** so a packet that promises more frames than it has room for is refused
  before memory is taken for it.
- **Behind 4 GB** the places in the table begin again from 0.
- **A place in the table is believed** when it stands between its neighbours' and a packet can begin there: behind the
  checksum stands a byte that is always 0. Otherwise the packet before it reaches to the one behind. So a wrong place
  costs one packet, never its neighbour, and never plays another packet's sound.

**No sound before its checksum is known** (decided at this step). A packet's checksum is that of all its sound, so its
first sample is only proven by its last one. Playing early and telling a mismatch afterwards was weighed and dropped:

- A damaged packet is loud noise from the damaged place on, not a small fault. It would be in the listener's ears before
  anything could be told.
- The worst jump, to the end of a packet, would cost the same: everything before it has to be unpacked anyway.

**What a jump costs** is one packet at the most. On one core of GitHub's machines, the slowest of six runs on
Windows and Linux, stereo at 44.1 kHz:

| Level | A packet | 16 bit: times real time, the worst jump | 24 bit | 32 bit |
| --- | --- | --- | --- | --- |
| 1000 Fast, 2000 Normal | 1.7 s | 202, 8 ms | 175, 10 ms | 165, 10 ms |
| 3000 High | 1.7 s | 193, 9 ms | 170, 10 ms | 123, 14 ms |
| 4000 Extra High | 6.7 s | 130, 51 ms | 116, 58 ms | 70, 96 ms |
| 5000 Insane | 26.7 s | 60, 0.45 s | 55, 0.49 s | 20, 1.4 s |

- **While it lasts** the old sound goes on for the half second that is mixed already. If that is not enough, it fades,
  and the state says so: a segment with rate 0, and `stalls`. A player shows the new place at once and, from there on,
  that it is loading. A processor four times slower than that machine needs about 1.8 seconds for the worst jump in a CD
  song packed as "Insane"; all lower levels stay within the half second.
- **A jump inside the packet that is there costs nothing:** the track keeps the last long packet whole (27 s of CD sound
  are 5 MB). That is most of what a hand at the position bar does in an Insane file.
- **Playing on never waits:** the next packet is unpacked in a quiet moment while the one before it is heard.
- **A newer jump or the end does not wait** for the packet that is being unpacked: the decoder's thread looks up after
  each slice, a few milliseconds.
- **If it ever bothers anybody,** the best answer is in the deck and not in the decoder: on a jump it could keep its
  four seconds of old sound until the new place is there, which would hide slow disks too. Behind that: the long filters
  of the two channels know nothing of each other and could run on two threads, and AVX2, chosen while running, would
  save perhaps a third.

**In the track** three things came with this format, for every one that sets `Contents::longest`: `prepare`, the kept
packet, and the limit of one packet and a second. `Packet::cut` says that the file ends inside this packet, so a file
that breaks off is told as cut short and not as damaged. Only a file from before 3.98 that breaks off inside its very
last packet is told as damaged there, because nothing in it says how long the sound should be. Nothing that Python calls
or reads has changed, so the ABI stays at 7; `codec` in the state may now say `"ape"`.

**Without a control:** that the deck looks up between two slices (`Deck::unpack`). A test for it would have to measure
time. That a packet is unpacked in slices, and that a begun one survives a jump, has its controls in the track.

**Left out:** versions before 3.93. They are refused in plain words. They would need two older ways of packing numbers,
three older predictors, two older long filters, a table of bits beside the table of places and other rules for the
checksum: about 400 lines. No encoder can prove them, only FFmpeg on the ten outside files of versions 3800 to 3920,
which stand in the judge's table already (`"old_ape"`).

### What stands behind the reel

For whoever puts another stage there. `Finish` (`src/engine/finish.cpp`) is the joined songs' way to the take: reel,
[the voice's lift](#voice-boost), equalizer, [speakers](#the-speakers-one-stage-behind-the-ring), [Night
Mode](#night-mode), limiter. `Finish::feed` is the one place where frames go through them, and one record, `Treatment`,
says what is done there. It travels from the engine through the mixer's `Plan` to `Finish::change`.

**The ring** keeps what `Finish::feed` has behind the equalizer (`seen_`), beside the reel's frames, and `mix` hands
both out for the same place. What works on the sound behind that point is therefore not seen, and nothing has to be done
for it. A song in stereo on eight speakers has six silent channels there; every block says which channels have any sound
in it (`heard`), so a reader can leave the others out.

**Every song has two levels** (`Cue::level` for the ear, `Cue::seen` for the picture). The reel mixes with the first one
and says for every frame what it takes to turn it into the second (`Reel::share`); `Finish` multiplies `seen_` with
that, behind the equalizer. What hangs on the place in a song comes with its cue, as Night Mode's plan does
(`Cue::night`), and `Reel::night` says for any place of the row what is to be done there. A cue that differs in nothing
but `seen` or the plan is mixed no second time (`Cue::soundsAs`). Where that factor changes, the filters still ring with
the song before. So from there on the picture's frames go through a second memory of the equalizer, until the first song
is forgotten (`Finish::curve`, a second at most). The rest of the time there is one, and the picture costs nothing more.

**A further stage** is one more pointer in `Treatment`. Do it as the others do:

- **The filters never change and the control thread makes them.** What is remembered lies outside of them. Either it is
  a few numbers: then they go behind the others in the one row that `Finish` notes every 4096 frames, and a step back
  works by itself. Or it is a piece of the sound itself, as with the speakers: then `memory()` says how much, and `back`
  lets so much go in again.
- **`warmth()` is the sum of what all of them need,** at most what `mostKept` keeps. What takes several seconds to know
  does not fit there. Night Mode shows the other way: it is planned before the song is heard and remembers nothing but
  the gains it has given.
- **What it looks ahead** goes into `looks()`. Nothing is moved by it, the mixer is half a second ahead.
- **Nothing follows the loudness but the limiter.** Every other stage must stay as it is measured there: twice as loud
  in is twice as loud out. What follows music is heard doing it.
- **The tests to copy** stand in `tests/equalizer_test.cpp`, `tests/staging_test.cpp` and `tests/night_test.cpp`: from
  the start against changed on the way, cut against uncut, behind a jump, a step back.

In general: **the channels are the stream's already.** Every deck has its own speaker map before the reel, because the
parts of one song may have unlike channels. A stage that must know what a song had of its own asks the reel's piece
(`own`). A piece ends where the next part begins, so what it says holds for all of it.

## Where a wall could still stand

| Wall | How high | What is left |
| --- | --- | --- |
| **Shared mode on Windows** ends in Windows' own mixer, with its limiter and the user's "enhancements" | exact bits are impossible there, for every player | exclusive mode; [a raw stream](#past-the-pcs-sound-effects) where the driver offers it, past the effects that are not hooked in for the whole device |
| **Bluetooth and some HDMI receivers** report their delay wrongly or not at all | "heard at" can be 100 to 300 ms off | a correction per device, set by the user |
| **Two songs of different rates in exclusive mode** need the device opened again | a short gap | convert the second one, the user's choice |
| **DSD without conversion** needs DoP or a driver of its own | the format carries it; drivers decide | the first DSD step finds out |
| **ASIO** has its own licence terms | not read yet | an output of its own if exclusive WASAPI is not enough |
| **AAC** without delay data | such a file has to join by the usual delay of its encoder | our own decoder, MP4 reader and count around it |
| **v2 of HE-AAC in stereo:** the format's own way is under United States patents until 9 December 2028 | claims and dates [read 27 Dec](07_HE_AAC.md#the-patents); v1 is free of what was read | the places by [a way of our own](07_HE_AAC.md#what-step-8-found) (operator, 28 Dec), without the width |
| **Rare formats** (TAK, TTA and the like; WMA is dropped) | each needs a container reader and a codec | our own or a plain refusal, one by one, when a format is wanted |
| **The media host is Python** | a stopped Python delays commands, never sound | the engine plays on, also through the next track it already has |
| **A seek or equalizer change takes the lead back** | a Visualizer that looked ahead must let go of about 0.5 s | the revision number |
| **Linux timing** depends on the sound server | PulseAudio itself allows no exact bits | PipeWire directly |

## On a real device: seen once

These runs need the operator's hands and a quiet house, so **what is seen here stays seen** (operator, 29 Dec: "redoing
them must be extremely rare given they require real life intervention"). Nobody asks for one again, for a release, a
build or an audit. The one reason is a change of the code that talks to Windows: `native/audio/src/device/wasapi.cpp` or
`device_output.cpp`, in what a row below shows. `git diff cc9eba692 -- native/audio/src/device` says whether there is
one; most changes there are proven on pretended devices all the same. What the core decides about a device is one pure
function with a table of all cases, so an unplugged device needs no second look for its sake.

| Seen on the operator's PC | When | What it showed |
| --- | --- | --- |
| Shared: the list of devices, a minute, pause, jump, mute | 28 Dec | Windows gets the numbers of the memory, times 1.000000; no gap; given back within four seconds |
| Shared, past the PC's effects and back | 28 Dec | without a gap |
| Shared, 30 minutes and 20 songs in a row under load | 28 Dec | no gap, the clock true to 0.004 ms |
| Another device by command; one that is not there | 28 Dec | goes on within 57 ms; a pause that says so |
| Alone: 44.1, 48, 88.2, 96 and 192 kHz | 29 Dec | each taken as it is, 24 bits; told delay 20 ms, shared says 50; no gap |
| Alone: pause, Play, a jump, a song of another rate | 29 Dec | all of them; the other rate in 0.1 s; given back three seconds after a pause, and shared play at once |
| USB headphones plugged in, then pulled out | 29 Dec | followed within 0.1 s; pulled out, a pause in its place and not a sound from the speakers; Play goes on from there |

The scripts, figures and what each one cannot say lie in `D:/SRPSS_Keep/Real Device Runs/`, a folder a day; they are not
in Git, because [no file of ours may hold a consent](#11-both-systems). A run that is needed all the same takes them as
they are: soft, short, with a consent that names it ([the
rules](Verification.md#0a5a-the-operators-sound-and-drives)); one that uses the device alone needs the operator's yes to
that run. Rehearse it in memory first, so that they are asked for once.

**Not seen, and nothing waits for it.** If the operator happens to do one of these, it is written down: headphones
pulled out of a jack of a device that stays; pulled out while they are used alone; another format in Windows' settings
during a song. A cable or a microphone would be needed for two more: when a sound is at the ear (the told delay is 49
ms, 59 with the PC's effects, up to 110 when Windows is under load), and that every number arrives when the device is
used alone.

**Linux is done as well as it can be** (operator, 29 Dec: "it shouldn't be a blocker or negative, best effort and this
test proved our best effort can work"): the same deciding code that these runs showed to be right, pretended devices,
and on GitHub a whole song number by number through a real sound server that leads nowhere. [No such machine will ever
be here](../../Guardrails.md#hardware-we-never-have), so it is counted as built, and a user's report is what would open
it.
