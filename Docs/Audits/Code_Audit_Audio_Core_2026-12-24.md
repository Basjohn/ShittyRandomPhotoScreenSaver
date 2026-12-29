# Code audit, the player's own audio core (24 December 2026)

Step 14b of the [live plan](../../Current_Plan.md), read at `d9f93a3f2`. It looks at `native/audio/` (source, tests,
judges, controls, the workflow `audio-module.yml`), at `smp/audio/`, and at every other Python file that drives the
module or hands its sound to the Visualizers. `native/core` has its own reader. Reading only: nothing was played, built
or changed, and no sound device was opened. It is evidence, not authority; what is built is decided by the lead. What
the [design page](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md) refuses for now is no finding here.

**How a proof was made.** The whole source was read, and every finding was tried against the code that could prevent it.
Where a number says more, small files were made and given to `Measure` of the module built on 24 December. `Measure`
only computes: it opens no device. Those lines say **measured**; **reckoned** means computed from such numbers;
everything else is **read**. The scripts that make the files are kept for the builder in
`.artifacts/handover/audio_audit/` (`hostile.py`, `bits.py`, `roads.py`, `wraps.py`; not in git), for each file is a
ready test.

**Built since,** the same day, on the lead's word, and in main with ABI 12 (`c61beb9da`; GitHub's Windows 345 tests,
Linux 346, the memory checker, 511 controls): A4, A5, B1, C1, C2, C3, C4 and D1. Each stands under its finding, with
what was left out. A5's bound for ALAC was measured and cannot be had.

**Built on 26 December,** step (g), and in main: E2, and the first step of E1. GitHub's Windows 352 tests, Linux 353,
the same 353 under the memory checker, all 526 controls caught, 296 of 296 files as FFmpeg reads them. It found and
mended two faults of the core (E1). What is open has its own box.

**What is left, as boxes** (lead, 24 Dec):

- [ ] **The thread checker over C1's last part, C3, B1 and the correction for a song that is far too loud throughout.**
  It has seen the first 30 tests only (AAC, ALAC, MP4 and the beginning of Monkey's Audio), and nothing was wrong there
  but a flag inside the Monkey's Audio SDK, which only the tests link. Then one slow test met the tests' limit of 60 s.
  With `--effort 200` the limit is 900 s, but the tests that take memory away skip themselves above 100, so they run
  apart; a first try at that crashed at once and said nothing, cause not read. It is a build of one's own on Linux
  (`CXXFLAGS=-fsanitize=thread`), some half an hour.
- [~] **A Monkey's Audio file of 32 bit numbers without the head of its WAV file** (built 29 Dec: `Measure` asks) is
  believed when one wrong bit calls them floats, and is noise at the level of loud music. Only the sum over the whole
  file, which its head holds, could tell. The pass that measures a song reads all of it anyway and could ask. Very rare
  files, so last of these.
- [~] **E1, the searching job:** a fuzzer in a GitHub workflow of its own, started by hand. Right after (g) (lead, 25
      Dec): when FFmpeg leaves, this core reads files the user picks in every product. Built on 26 December
      ([how](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-search-that-learns)), read by an auditor and
      mended the same day, with seven more faults of the core beside it; searched for 20 minutes in each kind on GitHub.
      Its three finds are mended. The second search (26 Dec, run 51961532690, the state `64c1e75c1`) found nothing in
      eight kinds and one fault in FLAC, box below; after its mend FLAC came out empty. **The last one (27 Dec, run
      52059971963, the state `1bc1966e7`) came out empty in all nine kinds at once,** 20 minutes and 1.62 million files.
  - [~] **In a damaged FLAC a jump to a frame gave another one than playing on gave.** Found in a jump of a file of 53
        KB whose bytes the search had changed ("behind a jump to frame 1 frame 1 is another one"). Mended the same day:
        several streams stood behind each other in it, each counting from nought, and a jump halved the file by those
        numbers while playing on takes the frames as they lie. A jump now goes the way playing on has gone ([what was
        found](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-search-that-learns)). The same in Ogg, where
        a page may be wrong about its place, is mended with it. The search once more, in the state `1b732c502`: nothing
        in FLAC in 20 minutes (run 51990780426), nothing in Vorbis and Opus in 10 each (51990811563, 51990815041).
- [~] **[F's](#7-f-small-ones) two small ones** (a WAV that claims more than it holds, a jump to the far end of all
      numbers): neither C1 nor B1 had mended them; both are, since 26 December.
- [ ] **D2, the ring's name:** the Screensaver can find where the sound lies. With the music's own process (plan step
      5).
- [ ] **D3, a volume for each device:** remembered by device; an unknown device starts softly. With the same step.
- [ ] **D4, more than one host:** command numbers, news and results belong to the host that asked. With the same step.
- [ ] **D5, the volume mixer's name and icon,** on both systems. With the same step.
- [ ] **D6, sleep:** the music pauses when the machine sleeps and stays paused (decided). With the same step.

**Sizes:** S up to half a day, M one to two days, L more. **Collides** names work under way in the same files. Only the
branch `audio-loud-damage` touches `native/audio` now, so it is filled in where that or a later plan step meets it.

**In one sentence:** the core is in very good order. No read or write out of bounds, no lock on the thread that feeds
the device and no race that breaks the sound was found. What is missing are limits: on what one damaged place may do to
loudness, on time and memory, and a few safety rules that only the test window knows today.

## 1. Everything, ranked by worth

| | Finding | Size | Risk |
| --- | --- | --- | --- |
| 1 | [C1](#c1-nothing-can-stop-the-work-inside-a-file) Nothing can stop the search inside a file. A made file holds a thread for minutes; an MP3 on a drive that is gone does it too, and closing the player waits | M | low |
| 2 | [A4](#a4-one-sample-or-one-wrong-tag-decides-how-loud-a-song-is) One wrong sample, or one wrong tag, decides how loud a whole song is: measured 15 dB too soft, by a tag up to 64 dB too loud | S | low |
| 3 | [D1](#d1-the-safety-of-the-ear-lives-in-the-test-window) The slow rise of the volume and the fade at the end stand only in the test window; every further host would have to repeat them | S | low |
| 4 | [A5](#a5-the-other-roads) One wrong bit in ALAC with one channel is noise near full scale, and nobody is told. The other roads, one by one | S | low |
| 5 | [C2](#c2-volume-mute-and-pause-wait-behind-other-work) Volume, mute and pause wait behind device questions; the design promises one period | S | low |
| 6 | [D2](#d2-nobody-can-be-told-where-the-sound-lies) The Screensaver cannot find the sound's memory: its name is random and told to one host only | S to M | low |
| 7 | [E1](#e1-the-damaged-files-are-the-same-ones-at-every-build) The damaged files of the tests are the same ones at every build; a searching job would find more than reading | M | none |
| 8 | [B1](#b1-a-small-file-may-ask-for-much-memory) A file of 508 bytes takes 202 MB, one of some 3 KB about 2 GB | S to M | low |
| 9 | [D3](#d3-another-device-the-same-volume) Another device, the same volume: from loudspeakers at 80 % to headphones at 80 % | M | low |
| 10 | [C3](#c3-a-read-that-fails-once-has-failed-for-ever) A read that fails once has failed for ever: a drive that wakes slowly ends the song | S to M | low |
| 11 | [D4](#d4-one-host-only) Command numbers, news and results are made for one host | M | low |
| 12 | [C4](#c4-an-exception-on-two-threads-ends-the-program) Too little memory on the control or mixer thread ends the program | S | low |
| 13 | [E2](#e2-tests-and-controls-that-are-missing) Tests with their controls that would have noticed the above | S | none |
| 14 | [D5](#d5-the-volume-mixer-shows-no-name) Windows' volume mixer shows no name and no icon; the Linux name is written into the code | S | none |
| 15 | [D6](#d6-after-sleep-the-music-goes-on-by-itself) After sleep the music goes on by itself; no document decides that | S | a decision |
| 16 | [F](#7-f-small-ones) Small ones | S | none |
| | [A1 to A3](#a1-to-a3-mended-on-audio-loud-damage-and-judged): the burst of a damaged MP3, 24 bits in four bytes, the last guard. Mended by the lead on `audio-loud-damage`; judged below, sound, four things left | S | low |

**Built first, if asked:** C1, because an everyday fault leads there, with C3 in the same files. Then A4 and A5 as one
batch with what is left of A1 to A3: after it no single damaged place can make anything loud, or a song soft. Then D1
with C2, before the music gets its own process.

## 2. A: what can be loud

### A1 to A3: mended on `audio-loud-damage`, and judged

What was found, **measured** with the module before that change: the repository's MP3 (1 s, 35 whole frames) with one
wrong bit in the field that says how loud a part is came out at up to 78,000 times full scale, never told as damaged;
the limiter turned that into about 25 ms at full scale. A soft tone (-40.7 LUFS) as a WAV of 24 bits in four bytes was
noise at -2.3 LUFS from beginning to end. The last guard before the device stood still wherever no consent record was,
and that is where somebody listens.

**Judged, `45c4eca46`, read line by line:** it does what it says, and none of the three changes harms a good file.

- **MP3.** The bound is asked before the samples are copied; the failed frame goes the way of every damaged one, and the
  decoder begins anew behind it, so the burst cannot live on in its overlap. Not a number fails the comparison too.
- **WAV.** That both other fields must speak against the bits is right: one wrong field alone changes nothing. Width and
  count of the frames follow from it, for the newer form of the description as well.
- **The last guard.** It changes no number within full scale, so what was exact to the bit stays so.

**What it leaves, by worth.** Built since `[~]`: 2, 3 and 4, and of 1 the lasting harm (A4). The width of a WAV file's
samples is now read off the samples themselves wherever the fields disagree.

1. **Bit 4 lives below the bound.** One wrong bit there makes a frame up to 15.7 times too loud (measured: 10 of 35
   frames came out above 4, none above 16), and some cases of bit 5 as well. The burst is held at full scale; the
   lasting harm is A4's. Loud honest music comes to about 2. A bound of 4 to 6 would catch most of it;
   [unsettled](#8-unsettled) is what the highest honest sample in a real collection is. MP3's own checksum covers just
   these fields, and nobody looks at it where a file has one: it proves the damage without any bound. The new sentence
   on the design page, "below it a wrong packet is at most as loud as loud music", is true only without levelling: with
   it music lies some 10 to 18 dB below full scale, where the limiter holds the burst.
2. **Four bytes that are not whole numbers.** Some old editors are said to have written floats under the same
   description (from memory, not proven here). Read as whole numbers they are noise at about half of full scale. A sure
   sign needs no guess: numbers of 24 bits that lie in the upper three of four bytes have a lowest byte of 0. If that
   does not hold for the first few thousand samples, the file should be refused.
3. **One field against the other.** Four bytes in the block size, three in the bytes a second: read closely, as before,
   and noise if the block size was right. The same look at the lowest byte settles it.
4. **Whole numbers and what is no number.** The comment says that whole numbers end at full scale. A not-a-number
   becomes the lowest number in `Render::convert` (`render.cpp` 304 to 307), which in true 32 bits is full scale, and
   stays so. No source of one was found. One comparison in `convert` ends the question for every output.

### A4. One sample, or one wrong tag, decides how loud a song is

**Where.** `sound/gain.h` 49: a song whose highest sample lies above full scale is made softer by just that much,
whatever its loudness is. `base/loudness.h` 21 to 30 believes any gain up to 64 dB and any highest sample up to 256, and
`fill` (50 to 59) lets a tag win over our own measurement.

**Proof, measured, too soft.** The same MP3 repeated to 236 s, levelling on, one wrong bit in one of its 9,000 frames:

| Highest sample | The song's loudness | The whole song is played |
| --- | --- | --- |
| 0.95, undamaged | -8.8 LUFS | at -9.2 dB, as it should be |
| 8.4 | -8.6 | 9.2 dB softer than that |
| 15.6, still below the new bound | -8.3 | 14.7 dB softer |
| 135 and 427, caught now | 5.2 and 36.4 | 33 and 45 dB softer |

**Built** `[~]`, all of it. A highest sample above 4 counts as unknown (`Loudness::kHighest`), for a tag, for our own
measurement and for the mixture, so the last three songs of the table are played as the first one is. The lead then
decided what follows here about 3 dB, 20 dB and the comparison with our own measurement, and the [design
page](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#loudness) says what "nothing is ever cut off" means now.

The loudness hardly moves: it is the one sample that does it. The limiter behind the gain exists for exactly such a
moment, so the gain need not make the song softer for it. The same holds for one broken float in a WAV or WavPack file
and for a click from an old record.

**Proof, read, too loud.** A tag that says "+40 dB, highest sample 0.005" on a normal song raises it by 40 dB into the
limiter, which holds it at full scale without a pause. The picture is protected (`kMostRaised`, 20 dB, `engine.cpp`
511), the ear is not. A tag without a highest sample never raises anything, which is good.

**What changes.** Three lines in `gainOf` and `fill`. The highest sample may take back what a *raise* adds, and beyond
that at most some 3 dB; what is higher is the limiter's. A raise ends at 20 dB, as for the picture. Where we have
measured the song ourselves, the higher of the two highest samples counts, and if the loudness disagrees by more than
some 6 dB, the softer gain. **Gain.** The root of what A1 leaves, for every format at once. **Risk.** Low: a song that
truly passes full scale by more than 3 dB gets limited instead of softer; that is audible only in what is already cut
off. **Size.** S.

### A5. The other roads

Asked by the lead: where else can one wrong bit become loud without being told?

| Road | Answer | How sure |
| --- | --- | --- |
| **ALAC, one channel** | **Yes.** The format has no checksum. In a pair a sample that leaves its range is noticed (`alac_codec.cpp` 168); alone it was wrapped into the range before (241), so nothing is. One wrong bit in the predictor's fields: 72 of 80 files are not told as damaged, and all 72 are noise near full scale, in a tone of 0.011. It lasts for one packet, 93 ms. About one wrong bit in 380 lies there | measured |
| ALAC, two channels | No: all 160 of the same files are told and bridged | measured |
| ALAC with more channels | Its centre and bass are elements of one channel: as the first line | read |
| **WavPack from before version 5** | **Probably.** Its head has a checksum of the samples, but what is done to them afterwards is outside it: the power of two of floats, and the shift of whole numbers. A block is up to half a second long. Since version 5 (2016) every block has a checksum of all its bytes, and the library asks for it. Lossy files have the same two sums | from memory of the library; one file of the old encoder settles it |
| Vorbis and Opus in Ogg | No, for a wrong bit: each page is believed only with its checksum of 32 bits (`ogg_file.cpp` 193), and there is no other way in. Only a file whose sums were written *after* the damage gets through, as a program does that rewrites the tags of a damaged file | read |
| Vorbis, Opus or FLAC "inside something else" | That road does not exist: MP4 lets in AAC and ALAC alone (`mp4_file.cpp` 222), and WAV and AIFF nothing packed | read |
| Opus' gain in its head | Up to 128 dB, for the whole song, and it has to be applied. It stands under a page's checksum | read |
| **Float WAV and AIFF** | One wrong bit leaves a sample below 2, or makes it no number, which becomes silence: harmless (measured for all eight bits of the exponent). A sector of noise can hold 128 samples of up to a million times: about 3 ms, held by the limiter, but A4's level follows them | measured and read |
| Float WAV that counts to 32,768 instead of 1 | The whole song at full scale through the limiter: 69.6 LUFS, and no levelling, for that is beyond 64 dB | measured; whether such files are about, from memory only |
| WAV and AIFF of whole numbers, and "MP4 with PCM" | One sample, at most full scale, and nobody could tell it from music. PCM in MP4 is refused | read |
| FLAC, APE | No: a checksum over the whole frame or its finished sound | read |

**Built** `[~]`: (1) and (3). `Track::weigh` looks at every block of floats. The bound is 16 for lossy formats and 256
where a file holds the floats themselves. There up to eight wrong frames in a packet cost only themselves, more of them
the packet. A file that counts to 32,768 is not refused when it is opened, but it gives no sound and ends as damaged.

**What changes.** (1) *One rule in one place:* `Track::advance`, behind `codec_->decode` (213), looks at the block of
every lossy format, AAC, MP3, Vorbis, Opus and later HE-AAC, and the copies in the codecs go. That closes the roads that
lead through mended sums as well. (2) *ALAC:* nothing. Counting the samples that the predictor wraps looked like the way
and is none, **measured** (`wraps.py`): an honest packet of one channel has up to 24 % of them in a song clipped 8 times
over, 52 % in white noise and 100 % in square waves, and the noise out of one wrong bit has anything from none to 99.9
%. The [design page](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md) has the table. (3) *Floats without loss:*
a sample beyond 256, the bound `loudness.h` has already, is no sound and is told. A file that is so from its first
second on is refused in plain words, or divided by 32,768. **Gain.** The answer to the question is then "in ALAC with
one channel, for 93 ms". **Risk.** Low. **Size.** S for each.

## 3. B: files that ask for too much

### B1. A small file may ask for much memory

| File | Where | Measured |
| --- | --- | --- |
| MP4 of 508 bytes that names 8 million packets of one byte | `containers/mp4_file.cpp` 17, 384 to 424 (`reserve` 401) | 202 MB, kept as long as the song plays (73 gives nothing back) |
| Vorbis of 529 bytes with 32 code books that name 8 million words in twelve bytes each | `codecs/vorbis/vorbis_codec.cpp` 33 to 50, 98 to 104: the tables go to the library unread | 269 MB for a moment. With all 256 books a file has room for, about 3 KB: 2.1 GB, reckoned |
| APE with a silent packet of 10 million frames | `codecs/ape/ape_codec.cpp` 198 to 230, `containers/ape_file.cpp` 19 | not measured; reckoned 80 MB, and as much again in `Track` |

Each decoder thread catches too little memory (`deck.cpp` 141 and 200), so the song fails and the player lives. But 2 GB
for a moment push everything else out to the disc of a computer that is short of memory, and the same moment can strike
a thread that catches nothing ([C4](#c4-an-exception-on-two-threads-ends-the-program)).

**Built** `[~]`, for MP4 and Vorbis. MP4: no more packets of one size than fit into the file. Vorbis: more than a
million words in all code books together are refused. Not for APE: every honest file with packets of that length needs
as much, and silence in pieces would change what each decoder and the track say to each other.

**What changes.** MP4: no more packets than the sound's box has bytes (a packet of no bytes is damage), and
`shrink_to_fit` behind the reading. Vorbis: our own look at the heads of the code books before the library gets them;
real encoders stay below some 10,000 words a book (from memory; the judge's files show it). APE: silence is made in the
pieces that are asked for. **Risk.** Low. **Size.** S for MP4 and APE, S to M for Vorbis.

## 4. C: time and threads

### C1. Nothing can stop the work inside a file

**The everyday way there.** `FrameFile::extend` (`containers/frame_file.cpp` 319 to 356) goes on byte by byte when it
finds no frame, and it does not ask whether the file can still be read. `FileReader::held` (`file_reader.cpp` 167 to
186) tries the drive again each time, about four times a byte. So an MP3 that cannot be read to its end is walked
through by failing reads: on a stick or a network drive that goes away before the song is in memory, or on a disc with
one bad sector. Measuring a library reads all the time and meets this first. **Measured**, with the end of the file
locked by another program, so that each read fails at once:

| Bytes that cannot be read | Until the song was told as unreadable |
| --- | --- |
| 38 KB | 0.4 s |
| 138 KB | 1.7 s |
| 738 KB | 10 s, though `stop()` was called after one |
| 5 MB | 61 s, 60 of them after `stop()` |

That is 13 millionths of a second a byte, for reads that fail at once.

A bad sector or a lost network answers each of those reads only after seconds. Every other loop over a file was looked
at for this: all of them end at the first failed read.

**The made file.** A search that finds nothing begins again one byte further. Two of them cost the square of the length:
FLAC (`flac_file.cpp` 201 to 254 and 272 to 278: every head whose short checksum is right claims up to 2.6 MB, which is
read and summed) and Ogg (`ogg_file.cpp` 107 to 127 with 237 to 252: each page looks for its place up to the end of the
chain). **Measured**, `stop()` called after one second:

| File | Until it gave up | Went on after `stop()` |
| --- | --- | --- |
| FLAC, 64 KB of such heads | 1.7 s | 0.7 s |
| FLAC, 128 KB | 8.3 s | 7.3 s |
| FLAC, 256 KB | 28 s | 27 s |
| FLAC, 512 KB | ended by us after 75 s | more than 72 s |
| Opus, 448 KB of empty pages | 15 s | 14 s |
| Opus, 1 MB | ended by us after 40 s | more than 38 s |

Such files do not come about by themselves.

**Who waits for that thread.**

| Who | What it means |
| --- | --- |
| `~Engine` (`engine.cpp` 75 to 85), by `~Deck` (`deck.cpp` 25 to 29) | Closing the player hangs. `close()` at least lets other Python threads run; an engine that is only forgotten is ended by `destroy` (`python_engine.cpp` 439) **with Python's lock held**, and the whole program stands |
| The listener | A song that never finishes opening is never told as failed: `reconcile` (608) and `row` (552) wait for it without a limit. When its turn comes there is silence, and the list does not go on |
| The song that is heard | `Song::explore` (`song.cpp` 96) opens the next part of a joined file on the same thread. While that takes long, nothing is unpacked: after the 4 s that are ahead, the song stalls. Reading a long second part from a slow drive is enough for it (`readThrough`, 362) |
| The test window, later the library | `Songs.close` waits for the running measurement (`tools/smp_player.py` 150 to 152); Python itself waits for such a helper at its end, even if nobody asks it to |
| Nobody else | The control, mixer and render threads never wait for a decoder. Each stuck one keeps its thread and up to 64 MB until the end |

**Built** `[~]`: items 1 to 5 below, and a file that fails while it is opened is not opened. The stop, the budget and
the tries of C3 are `Stoppable` in `io/reader.h`, and `Song::open` is the one place that puts it in. In item 3 one thing
is other than written here: a piece that could not be read *ahead* does not count as a failure, or a hiccup would end a
song whose next minutes are in memory. The budget has the width that is proposed below. It is begun anew at a whole FLAC
frame, too: silence has frames of 14 bytes, and 5,000 of them cost more than 64 MB. `explore` has no smaller budget.
Instead it ends as soon as the sound is needed. Item 6 is not built.

**Where the stop has to be asked for: at one place, the reader.** Everything that can take long reads. So:

1. A thin reader around the file's own, made in `Track::open`: it holds a pointer to a stop flag and a budget. If the
   flag is set or the budget is spent, `read` gives nothing and `failed()` is true. `Window` stands on it, so every loop
   above ends within the 32 KB it holds.
2. The flag: `Deck::quit_`, made atomic, and `Measure`'s own `stop`. `Song::explore` hands on that of its deck.
3. **With it, not after it:** `extend` ends as soon as the reader has failed, and `held` fails at once if it has failed
   before. Without these two the flag makes the hang longer: each byte that is left would be asked for and refused.
4. `Track::open` tells a spent budget apart from a drive that is gone: "damaged", not "cannot be read".
5. `~Engine` retires all decks first and joins them afterwards, so that they end side by side. `destroy` lets go of
   Python's lock as `close` does.
6. A read that hangs inside the system heard no flag. Since 29 December nobody waits for it, on both systems
   ([how](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#damage-inside-a-song)).

**How wide the budget should be.** Counted in bytes handed out, not in time, so that a slow drive or a busy machine
never makes a good file bad. The searches above hand out about 200 MB/s (reckoned from the table). What honest work
needs: MP3 without notes, its length once or twice; FLAC with several parts, its length once, but in pieces of 16 KB a
frame, which for frames of 1 KB is 16 times the length; a jump, some MB, in MP3 without notes its length. So **64 MB and
32 times the file's length**, begun anew at each opening, each jump and each good block (`track.cpp` 251). The 512 KB
above then end after about half a second, 4 MB after one, 30 MB after five. That is only for the song nobody has
stopped: whoever waits sets the flag and waits for no budget. For `explore` 64 MB must do, or it moves to a thread of
its own.

**Gain.** Closing is always quick, a measurement can always be stopped, and the list always goes on. **Risk.** Low; the
judge's files show whether the budget is too narrow. **Size.** M; items 3 and 5 alone S, and they mend the everyday
case.

### C2. Volume, mute and pause wait behind other work

**Where.** `engine.cpp` 87 to 94: a command is only put into a queue. The control thread takes it at the beginning of
its next pass (171 to 193). The design page says that these three "are the render thread's own and act within one
period".

**Proof, read.** The pass that is running first ends, and in it may lie: opening the device; the search for a format
when the device is used alone; a question to the Linux sound server with up to 2 s of patience (`device/pulse.cpp` 33);
the making of a rate filter; and, as long as the next song stands ready, `row` (529 to 558) asks the device for its
format in **every** pass (552), which on Windows makes a new audio client each time. Mute pressed in that moment comes
late. In the usual case it is within a period.

**Built** `[~]`, and going on after a pause as well. A stop still waits for its turn, because only there is it known
whether it is refused.

**What changes.** `command` checks volume and mute and writes them to the render's own numbers at once; they still go
through the queue for the state and the answer. The wish to pause likewise. The device's mix format is kept until the
devices' own counter of changes moves, which exists already. **Gain.** Mute is always immediate. **Risk.** Low; the
order of a volume and a mute in the queue must stay. **Size.** S.

### C3. A read that fails once has failed for ever

**Where.** `io/file_reader.cpp` 167 to 186: the first failed read sets `failed_`, and it is never taken back, even when
a later try succeeds. The song ends as "cannot be read". A read that hangs (66 to 78) cannot be cancelled by anybody.

**Proof, read.** A network drive that comes back after sleep, a stick that was pulled and put in again, a disc that
needs long to wake and answers with an error once: the song is over and the next one begins. 32 MB are read ahead,
usually minutes of sound, in which a second try costs nothing.

**Built** `[~]`, with C1's budget in the same place. Every try opens the file anew, not only the last one: the old way
to it stays dead when the drive comes back.

**What changes.** Three tries within some seconds, the last one after opening the file anew, if its size and its time of
change are the same. The state says "waiting for the drive". **Risk.** Low. **Size.** S to M. With what C1 has built, a
drive that is back before the memory is used up is no longer noticed; one that comes back later still ends the song.

### C4. An exception on two threads ends the program

**Where.** `Engine::run` (`engine.cpp` 171) and `Mixer::run` (`mixer.cpp` 94) have no barrier, nor has the watcher on
Linux (`pulse.cpp` 499). All ask for memory; `Engine::load` (320) also makes a thread, which fails when the system has
none left. What leaves a thread's function ends the whole process, without a fade and without a word. The decoder, the
song and the measurement have such a barrier.

**Built** `[~]`, for the control thread, the mixer and the decoder. What is heard and told then stands in [the design
page's table](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#9-failures). More was wrong than the missing
barrier: a step that broke off in its middle left things half done, so a next track could be told twice, a change of the
row be forgotten, or a stream stay open that nobody feeds. The tests go through every place where memory is asked for.
The watcher on Linux takes none of its own, so it was left as it is. One hole was left and is closed since: on Linux the
core looks for rings that a killed player has left behind, and the standard library's way through a folder ends the
program when it finds no memory. It uses the system's own calls now (`io/shared_memory.cpp`).

**What changes.** Control: the pass is given up, the command is told as failed, the next pass begins. Mixer: the take
ends with its short fade, and the engine says "too little memory". **Gain.** With the music in a process of its own it
is the music that would fall silent; until then it is the app. **Risk.** Low. **Size.** S.

## 5. D: the seams the player needs next

Read against [Hosts](../Future_Work/ShittyMusicPlayer/Hosts.md) 8.0, Reentry 2A and 2B, Media and Settings. Fit already,
and nothing to be done twice: the clock and the ring are valid across processes, positions are computed and need no
calls, the core knows no settings and no list, commands are plain records.

### D1. The safety of the ear lives in the test window

**Where.** `tools/smp_player.py` 365 to 376: the volume rises by at most 20 dB a second. 391 to 399: closing sends
"pause", sleeps for a quarter of a second, then closes. In the core a volume goes from 1 % to 100 % within a few
hundredths of a second (`sound/volume.h`), and `~Engine` breaks off in the middle of a wave, which is a click. A mixer
that is late does the same (`render.cpp` 201 to 206): the sound stops without a fade and comes back without one.

**Built** `[~]`: all of it, and the window's own copies are gone. The rise counts time also while nothing is heard.

**What changes.** Both rules move into the core: a rise is slow (a fall stays at once), and an engine that is closed
while it plays fades for 30 ms first, if the device still answers. A late mixer comes back with the 10 ms rise that
exists for a stalled song. **Gain.** The music's process, the Dashboard's card, the media keys and a remote control all
get it without a line. **Risk.** Low. **Size.** S.

### D2. Nobody can be told where the sound lies

**Where.** `io/shared_memory.cpp` makes a random name, `engine.cpp` 470 to 479 a new one whenever a stream needs more
room, and only `state()["ring"]` says it. Within our app the name travels with the commands to the Visualizers. Reentry
2B wants the Screensaver, another process that has no pipe to the player, to show the music that is playing: it has no
way to learn the name.

**What changes.** One small record of a fixed name per user session, written by the music's process alone: its process,
a format number, the ring's name, playing or not. The one-core-on-the-machine rule needs just such a named thing for its
lock, so both are one. The random name stays, and with it the rights (same user, only reading). **Risk.** Low; a dead
owner must be noticed, as the ring's readers do already by its beat. **Size.** S to M. **Collides** with plan step 5,
the music's process.

### D3. Another device, the same volume

**Where.** `engine.cpp` 444 to 467 with `device/choose.cpp` 103 to 124: when the standard device becomes another one,
the player goes along at once and at the same volume. The host hears of it afterwards. There is no volume per device,
and the design page keeps "settings per device" open.

**Proof, read.** Plugging in a USB headset usually makes it the standard device in Windows. The player goes from
loudspeakers at 80 % to an earpiece at 80 %, without a step in between. (The other direction is safe: pulled headphones
pause.)

**What changes.** The core carries a table of volumes by device, given by the settings' owner; a device it does not know
begins softly (a tenth, say) and rises by D1's rule to what the user then sets. It must be the core, because the first
buffer is played before any host could speak. **Gain.** The one jump in loudness left that no file causes. **Risk.**
Low; what a new device does by default is a question for the operator. **Size.** M.

### D4. One host only

**Where.** `engine.cpp` 195 to 201 refuses a command whose number is not higher than the last: two senders would refuse
each other. `event()` is one signal for one listener, `state()` (96 to 105) clears it for all, and only the last 64
results are kept.

**What changes.** Nothing in the core. The music's process must number the commands itself, keep the sender's own number
beside it for the answer, and hand each window what is new since that window last asked. To be decided **before** the
pipe is designed, so that windows never number for the core. **Size.** M, within plan step 5.

### D5. The volume mixer shows no name

**Where.** `device/wasapi.cpp` 513 to 522 and 536, 552, 563: no name, icon or group is set for the session. Today it
shows the program's own name, for the sound comes from the app with its window. Hosts 8.0 says that the music's process
has none and "sets name, icon and grouping itself". `device/pulse.cpp` 85 and 235 have "ShittyMusicPlayer" and "Music"
as fixed words, where Hosts wants SRPSS's name. **What changes.** Both come from the host when the engine is made.
**Size.** S.

### D6. After sleep the music goes on by itself

**Where.** After sleep the stream is lost or late; `choose.cpp` 116 to 119 says "open it again", and the song goes on
where it was. That is right after a changed format. After a night in a bag it is music in a quiet room. No document says
what is wanted. **What changes.** A decision by the operator; the usual one is: pause at sleep, keep the place. The host
gets the system's message, so the core needs nothing. **Size.** S.

## 6. E: tests and judges

### E1. The damaged files are the same ones at every build

**Where.** `tests/support.h` 580: `survive` draws its damage from a seed made of the file's size, so each build tries
the same files that passed at the last one. Checksums are mended behind the damage only for Ogg and WavPack; in FLAC and
APE most damage ends at the checksum and never reaches what lies behind. Asked is only that a reason is given: not how
long it took, how much memory it asked for, or how loud it was. This is why A1, A5, B1 and C1 went unnoticed.

**First step, S.** The seed is the run's token and is printed, so that a failure can be repeated; the checksums of FLAC
and APE are mended too; each file has a limit of time, of memory (a sum beside the counter in `base/memory_watch.cpp`)
and of loudness; every tenth reader fails from some byte on, for ever or once.

**Built** `[~]`, the first step: [how, and with which
limits](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#damaged-files-made-by-chance). The damaged tags are
drawn from the token, too. It found two faults at once, [both
mended](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#damaged-files-made-by-chance): numbers taken for floats
in Monkey's Audio, and a crash in a jump in an Ogg file. Left out: Monkey's Audio's checksum. It is the one of the
finished sound, so all of the decoder has seen the damage before it is asked, and whole numbers cannot get too loud.

**The searching job, M.** Random damage does not know what it has reached. A fuzzer (libFuzzer, part of clang) does: it
keeps each file that reaches new code and goes on from there. It would find more than this reading did, above all inside
the Vorbis, Opus, WavPack and FLAC libraries, whose sources were not part of this reading.

- *Runs:* one program over a reader in memory: open, read to the end, four jumps whose places come from the input's
  first bytes, `measure()`. Built with the address and undefined-behaviour checkers, the libraries too.
- *Mends:* its own step after each change that puts the checksums right (the tests' functions exist).
- *Asks for more than "no crash":* every number is one; no lossy sound above the bound; the same sound after a jump as
  without it; at most 10 s and 512 MB a file; a stop is heard within 100 ms.
- *Where and how long:* a workflow of its own on GitHub's Linux machines, by hand and before an ABI build, one machine
  a format, about 20 minutes each. Nothing of it runs on the operator's machine.
- *Stores:* the smallest set of files that reaches all the code, in GitHub's cache (some MB). Downloaded is only a file
  that fails; when it is mended it becomes a small test.

**Built** `[~]` as said here: [how, and what it found
first](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-search-that-learns). The files' own tags and
pictures are searched with them, because the same core reads them.

### E2. Tests and controls that are missing

Each belongs to a finding above and would have shown it: a reader that fails in the middle, for every container, with a
limit of time (built with C1); closing while a decoder is stuck (built), and while it plays; one wrong bit in each field
of an ALAC packet of one channel; a song of which one sample is far too high keeps its level (built with A4); a tag with
a raise nobody can mean; an exception on the control and the mixer thread; volume and mute while a device answers
slowly; a read that fails once. The two judges compare good files and files cut short with FFmpeg. They never see a file
with a wrong bit, so they cannot notice what is loud there: ten such files a format without checksums would do.

**Built** `[~]`, each with its control; most of them came with the finding they belong to. New here is the wrong bit in
an ALAC packet of one channel: it is heard in that packet or told, and nowhere else. Left out: files with a wrong bit
for the two judges. FFmpeg hides damage in its own way, so the sounds would differ although both are right. How loud
such a file may be at most is a limit of the damaged files now (E1).

## 7. F: small ones

- The length of a WAV whose size field claims more than there is: the claimed one is shown until the end is reached
  (`pcm_file.cpp` 54). The file's own size is known when it is opened. **Mended** `[~]`: such a WAV or AIFF is as long
  as what is in it, nobody can jump behind that, and at its end it still says that it was cut off.
- A jump to the far end of all numbers in a song of unknown length calculates near the limit of 64 bits (`engine.cpp`
  649). Clamp the command's frame to 2^42, as a song's parts are. **Mended** `[~]` in just that way, for every command
  (`Engine::carryOut`). The same bound now holds for every length a file claims and for a track's own jumps. On a stream
  of another rate it can be heard without it: the song begins anew instead of being over.
- `track.cpp` 231: the budget for useless packets does not count those that give no frames at all, so an MP4 with 8
  million of them is walked through to its end. C1's budget ends it.
- `utils/audio_capture.py` 74 to 81 takes the two loudest of more than two channels anew for each block, so the picture
  may change sides from block to block with surround sound. It is today's way with the system's sound, not the player's,
  and reactivity is not to be touched unasked: named only so that it is known.
- **Structure:** nothing to take out. A search for names that only their own declaration uses found none, and for bodies
  that stand twice only a few lines (how AAC and ALAC step over fillers, the head of the FLAC and WavPack codecs, the
  tables of the two Python types). Windows and Linux part only below `device/device.h`, in `io/` and in one module
  function; everything that decides is shared.

## 8. Unsettled

| What | What would settle it |
| --- | --- |
| The highest honest sample in real MP3s, for the bound | `Measure` over the operator's collection, reading only, the peak of each file; some minutes in the background, if he agrees |
| WavPack from before version 5 with a wrong bit outside its sum | One file of the old encoder in the judge's set, or `withoutChecksums` with the exponent of a float block changed |
| Whether floats under a description of 24 bits are about, and what FFmpeg makes of 24 bits in four bytes | Two files in the judge's set |
| What a new audio client costs in each pass of C2 | A timer in the state, when next something is played on a real device anyway |
| APE's silent packet (B1) | One made file for `hostile.py` |

## 9. Looked at and left

Followed to its end and found sound; not to be read again without a reason.

- **Containers:** the window over a file and all its ends; MP4's boxes, tables, descriptors, edits and notes; ID3, APE
  and LYRICS tags, comments in every format, their lengths and texts; frame files with holes; WavPack's blocks; APE's
  places; Ogg's lacing across pages; recursion (none has more than a fixed depth).
- **Decoders:** AAC's arrays and its not-a-numbers, ALAC's lengths, APE's range decoder and filters, the reading of
  FLAC's frames; the MP3 library gets exactly one checked frame, so its own search never runs; the channel maps of Opus.
- **The thread that feeds the device:** no lock, no memory, no file and no log; counted by the module itself in tests.
- **Threads around it:** the decoder's ring and its fence at a jump, the parts of a song, takes and their fates, fades
  at a stall, crossfades before the limiter, the end of the engine in its order, unplugged devices (pause) and changed
  ones (three tries in ten seconds, then a plain word).
- **Truth of the sound:** what is claimed exact to the bit is so (`pure` is asked of every frame); the clock is measured
  from the device; places at joins and in songs of several rates; orders of speakers; the resampler; dither at one place
  only; the measurement of loudness and of what lies between the samples.
- **The way to the Visualizers:** both sides of the ring's protocol, a writer that dies (250 ms), -18 LUFS as an
  absolute scale, the lead of the picture; Python's side of the module, its loader and the thread that waits for news.
- **The outside:** names over 260 characters, names of devices, rights on the shared memory, what a killed program
  leaves behind on Linux.
