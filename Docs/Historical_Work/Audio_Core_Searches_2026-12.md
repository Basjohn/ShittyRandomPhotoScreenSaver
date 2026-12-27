# What the searches in damaged files found in the audio core (Dec 2026)

## Summary

How the search works and what binds: [the audio core's
design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#the-search-that-learns).

## Index

- [Search by search](#search-by-search)

## Search by search

What the first short searches found (26 December 2026, on our own Linux, three to six minutes for each kind of file,
600,000 files in all), each mended `[~]` with a test that fails without it. After that nothing more was found. Before
them faults were planted on purpose in the code of six places, and within a minute each it found five of them.

| Where | What | Mended |
| --- | --- | --- |
| FLAC, damaged just in front of sound of another kind (two rips put together) | The song was then as long as the other sound's own count said, often nothing: after a jump back nothing was heard | The length never falls below what has been played |
| FLAC, a jump in such a file before its end was known | It could land in the other sound | Sound of another kind always lies behind the wanted place |
| Every format: a song that ends in damage | A second time it ended as if nothing had been wrong, with a click instead of a fade | The reason of the end is kept |

An auditor then read the job and the code beside it, and each fault was shown by a test before it was mended `[~]`. The
second one turned up in the test for the first:

| Where | What | Mended |
| --- | --- | --- |
| A jump into a later part of a song that nobody had looked at yet | That part was joined from its beginning, as if the song had simply gone on | The engine looks for the place once more as soon as the jump has shown where the part before it ends |
| A jump behind the sound that a file still has (half a download, say), on a stream of another rate | Silence until the player was closed, and one processor core busy. A filter is fed from before the wanted place, the sound had ended even there, and the mixer never came back | Up to the wanted place there is silence; then the song is over, and the next one begins with its first frame |
| Monkey's Audio with a claimed length near the end of all numbers, on a stream of another rate | The song was over at once when another one waited for its end | No song is longer than 2^42 frames, months of sound, and nobody is taken further: one bound for every format (`Track::bound`) |
| MP4 with a rate that nobody plays | An edit's length was first counted at that rate, over the end of the number | The rate is asked before anything is counted at it |
| WAV whose length counts an odd last byte that is not there | It was called cut off, and its last 10 ms faded | Whole frames are compared |
| WAV with a length of 0, because its program never came to fill it in | It played nothing and counted as played | It plays to the end of the file, unless the file's own length says that something else follows |

With the halving, three more minutes for each of the nine kinds (360,000 files) found one thing in Vorbis, and after its
mend `[~]` four more for Vorbis, Opus and FLAC found nothing: two Ogg recordings that carry the same number, one behind
the other. The end of the second one was taken for that of the first, so a jump could land in the second, and the second
was never played by itself. A recording now ends with the page that says it is the last, whatever number the next one
has.

**The first long search on GitHub** (26 Dec, 20 minutes for each kind, 1,970,000 files) found nothing in seven kinds,
two things in FLAC and one in ALAC. After their mends `[~]` the found files are quiet, and six more minutes here for
both kinds found nothing:

| Where | What | Mended |
| --- | --- | --- |
| FLAC cut out of a stream, and behind it another stream without a description that counts from nought | The last frame counted to before the first one, so the length was below nought: a jump back gave nothing | A last frame of that kind belongs to another stream, and the file is read through. A stream's last frame is whole, too, where another one begins behind it |
| FLAC with a single frame of another kind that nothing proves to be whole, in front of a further stream | The way there called it damage. After a jump the known beginning of that stream proved it, and the song ended elsewhere and without a reason | Once the end of a sound is known, no other one is looked for on the way there |
| ALAC, a damaged packet of a few kilobytes that claims a million frames | All of them were unpacked out of nothing: some 17 milliseconds for each such packet, and in the search's slow build a stop came 0.3 s late | A packet that is used up ends |

**The second long search on GitHub** (26 Dec, 20 minutes for each kind) found nothing in eight kinds and one thing in
FLAC, and its mend `[~]` led to the same thing in Ogg:

| Where | What | Mended |
| --- | --- | --- |
| FLAC in which the frames' numbers begin anew without a sign of it: streams put together, or a piece that is there twice | Playing on takes frame after frame as they lie and passes over what counts back. A jump halved the file by the numbers, as if they only rose, and found another frame of the same number | A jump into what was heard goes the way that playing on has gone, from a place that was remembered there. Farther ahead it halves only as long as the numbers rise and no more bytes lie between two of them than their sound can have; else it goes on from the end of what was heard, frame by frame |
| Ogg with a page that is wrong about its place, its checksum right | Playing on counts the packets, a jump believed the page and gave the sound beside the wanted one | A jump into what was heard goes to a page that was passed there, and counts from where it stood then |
| WavPack, two files put together (read in the code, then tried with made ones) | Only the first one plays, but of two equally long ones every jump landed in the second | FLAC's rule. All three containers keep it in one place, `src/containers/way.h` |

What stays: a jump farther ahead than the song was heard has only the file's own numbers to go by. In an Ogg file with
such a page it lands beside the wanted place, and in a FLAC whose numbers begin anew it may land in the later stream
where nothing it meets on the way contradicts (4 of 18,000 such jumps in files made of pieces, 91 before). Once the song
has been played as far from its beginning, a jump gives what was heard.

The search after that, the same evening, found nothing: 20 minutes for FLAC (89,000 files), and 10 minutes each for
Vorbis and Opus (170,000 and 145,000), which are read by the same Ogg reader.

**The third long search on GitHub** (27 Dec, the state `1bc1966e7`, 20 minutes for each of the nine kinds, 1,620,000
files) found nothing in any of them. That was asked for before FFmpeg may leave the products. The next one belongs to
the next change of a container or a codec.
