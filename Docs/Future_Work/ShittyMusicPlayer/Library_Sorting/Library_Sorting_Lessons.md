# Sorting a real music library: lessons for SMP

## Summary

On 26 December 2026 the operator's own collection was sorted from end to end: duplicates removed, artist names made one,
genres corrected, folders rebuilt and artwork improved. This page keeps what was hard, what solved it and what went
wrong, as research for SMP's library, artwork and duplicate work. It decides nothing: the requirements stay in
[Library](../Library.md). The scripts beside it are the reusable parts, for research and as a source of test cases, not
product code.

## Index

- [Scope and status](#scope-and-status)
- [The library and the result](#the-library-and-the-result)
- [Sorting](#sorting)
  - [Artist names](#artist-names)
  - [Genres](#genres)
  - [Folders and file names](#folders-and-file-names)
  - [Duplicates](#duplicates)
  - [Changing files safely](#changing-files-safely)
- [Artwork](#artwork)
  - [Finding the right artist](#finding-the-right-artist)
  - [Is the new picture really better?](#is-the-new-picture-really-better)
  - [The sources](#the-sources)
- [What SMP could take from this](#what-smp-could-take-from-this)

## Scope and status

Finished research. It feeds [Library 5.2 and 5.3](../Library.md#52-artwork-and-metadata) and the [artwork
rules](../Library.md#15-smp-icon-and-artwork-rules). The scripts need Python with numpy, pillow, mutagen and certifi,
and an ffmpeg program. SMP itself uses neither Mutagen nor ffmpeg, so take the methods and the name table, not the code.

| File | What it does | Changes files |
| --- | --- | --- |
| `names.py` | Comparison key for names, main artist, title with its version words; run it for its own checks | no |
| `artist_aliases.json` | Spellings that no rule can join, from this library | no |
| `find_duplicates.py` | Same recording by sound, with a real quality measure; a second list for a person to judge | no |
| `artwork.py` | Real detail of a picture, same-cover test, artist lookup proven by a song, contact sheets | no |

## The library and the result

| | Before | After |
| --- | --- | --- |
| Songs | 3,908 | 3,696 (212 second copies of the same recording removed) |
| Songs in the wrong genre folder | about 985 | genre tag and folder agree for all |
| Covers of 1000 pixels or more | 1,135 songs | 2,954 songs |
| Covers of 300 pixels or less, or none | 364 songs | 104 songs |
| Artist folders with an artist photo | few, mostly 200 pixels | 1,099 of about 1,290 folders; the others show a cover or their old picture |

2,012 songs had no genre tag at all, and 28 had no artist or title. 64 artist folders held no song.

## Sorting

### Artist names

- **One key joins most spellings.** Capitals, accents, punctuation, spaces, a leading "The" and `&`, `+` or `and` do not
  count. Three details that are easy to miss: `Ø` does not decompose, so it needs its own rule; `P!nk` needs `!` read
  as `i` inside a word; Japanese voicing marks (ガ and カ) must survive the removal of accents.
- **A key is not enough.** 2Pac and Tupac, Matchbox 20 and Matchbox Twenty, family name first or last, and Japanese
  script beside Latin script need a table: `artist_aliases.json`. SMP should let the user join two artists and remember
  it, because no table is ever complete.
- **The same key can be two artists.** bôa (British) and BoA (Korean) share it, and so do two called Maria and two
  called Snow. Never join across genres without a question.
- **Splitting on separators breaks real names.** `Florence + The Machine`, `Oh, Weatherly`, `Artist Vs Poet`. Split on a
  comma and on "feat.", never on `&` or `vs`, and keep a list of whole names.
- **Tags lie.** Titles, radio stations and uploaders stood in the artist field. The folder was right more often than a
  strange tag, so a tag that no other song shares deserves doubt.
- UTF-8 that was once read as Windows-1252 (`BeyoncÃ©`) can be turned back without loss.

### Genres

- An online lookup alone had made the mess: an earlier script took the first search hit unchecked and put every failed
  lookup into Alternative. **A failure must stay "unknown", never become a real value.**
- Genre belongs to the artist here, not to the song. One decision for each artist, with the folder as a vote and a
  person for the rest, gave a steady result. Services disagree with each other and with the user's own groups.

### Folders and file names

- `Genre\Artist\Artist - Title`, with an album folder only from three songs of that album. Without that limit, most
  album folders held one song.
- Soundtracks stay together by show, not by singer. Split by artist, they fall apart into dozens of folders.
- Album names carry noise: chart compilations, "Single", store and format marks, disc numbers, 30-character cuts from
  old tags. Compare them without edition words, and keep the spelling most songs use.
- Names that Windows refuses: `?`, `"`, `:` and a dot at the end (`fun.`, `t.A.T.u.`). The tag keeps the true name.
- Lyrics and covers beside songs use both `Title - Artist` and `Artist - Title`, and sat in another folder than their
  song in many cases. Match them by artist and title, not by place.

### Duplicates

- **Names find candidates, sound decides.** Comparing titles missed copies with other names ("Here with you" was "Here
  With Me"), and would have joined different recordings of one title. A fingerprint of 32 bits for each eighth of a
  second separates them: the same recording differs in under 35% of the bits, another one in about 47%.
- **Fingerprints join too much as well.** A Japanese version on the same backing track, a version with a guest and a
  re-release as "Taylor's Version" can all look the same. Version words in the title must agree too; the rest is a list
  for a person.
- **Some masters run slightly faster.** Five true copies failed the plain comparison, because they drifted by about a
  second over the song. Comparing 15-second pieces, each at its own best place, found them.
- **Bitrate is not quality.** Several 320 kbit/s files ended at 16 kHz, so they were made from a smaller file, and the
  190 kbit/s copy was better. Measure the highest frequency that holds sound first, bitrate after it.
- The packet hash in [Library 5.2](../Library.md#52-artwork-and-metadata) finds moved or retagged files. It would have
  missed most of these: only 10 of the 212 pairs even had the same bitrate.

### Changing files safely

- **Plan first, then move, then tag.** The whole plan was a dry run that listed name clashes and path lengths. Files
  went into a new tree beside the old one, with a journal of every move, and the trees were swapped at the end.
- **Moving is instant and tagging is not.** A larger cover makes the file be written again. On a hard disk
  that is slow work, so do it once, after every decision is made.
- **Touch only your own fields.** 2,389 files kept ReplayGain and MP3Gain values in an APE tag at the end of the file. A
  tool that "cleans" tags would have removed them.
- **Know the damage before you start.** 200 files already gave decoder errors. Without that list, the check afterwards
  would have blamed the tagging.
- **The Windows Recycle Bin is not a safety net.** One path over 259 characters in a folder of 2,541 files made Windows
  delete the whole folder for good, without a message. A long wrapper folder name had pushed it over the limit. Before a
  delete, check the longest path; afterwards, check that the item is really in the bin. SMP's own Delete needs both.

## Artwork

### Finding the right artist

- **A name proves nothing.** Of 1,227 artists, about 170 names belonged to more than one act on the service. **A song
  proves it**: name, title, version and length must all agree. That settled 1,055 artists.
- **Never choose by popularity.** A shortcut that took the entry with the most fans, without checking the name again,
  gave three famous singers someone else's face.
- **Services mix artists.** Very short names ("K", "Lama") share one page, so even a proven song can bring a wrong
  photo. Treat names of a few letters as doubtful.
- **Country and genre catch what names miss.** The second service gave the American Beck for the Japanese BECK and the
  Korean BoA for bôa; both fields showed it at once.
- **Placeholders look like photos.** Grey silhouettes come with a normal address and status 200. The same picture for
  several artists is the sure sign. A "nearly blank" test finds them too, but also rejected two real dark photos.
- **Show a person the pictures.** Contact sheets of all 1,100 photos took minutes and found what the rules had missed.
  This is the case for the chooser in [the artwork rules](../Library.md#15-smp-icon-and-artwork-rules): candidates side
  by side, nothing taken without a click.

### Is the new picture really better?

- **Pixel size lies.** The service enlarges small originals to any size asked for, up to 1900. Shrink the picture,
  enlarge it back and compare: if nothing changed, the detail was never there. SMP's chooser could show this size
  beside the nominal one.
- **A larger picture of another release is not better.** A new cover replaced an old one only if the album agreed, if it
  looked the same (256-bit picture fingerprint, up to 40 bits apart), or if the old one had 300 pixels or less.
- **The best covers were already there.** More than 1,000 sharp covers lay beside songs that carried a small one inside.
  Look at the user's own files before asking a service.
- About 2,000 pictures were 75 to 200 pixel leftovers of Windows Media Player (`AlbumArtSmall.jpg`,
  `AlbumArt_{...}.jpg`, `folder.jpg`), often hidden. In [SMP's order](../Library.md#15-smp-icon-and-artwork-rules)
  `folder.*` comes early, so **a tiny `folder.jpg` should lose to a larger picture that comes later**.
- `folder.jpg` has two meanings: the artist in an artist folder, the cover in an album folder. For a song that lies
  loose in its artist's folder and has no cover inside, it is the artist's photo.

### The sources

| Source | Found here | Notes |
| --- | --- | --- |
| Deezer, no key | 1,085 artist photos; 3,158 of 3,908 songs | About 50 questions in 5 seconds. Terms unchecked for a product |
| TheAudioDB, public test key | 38 of 139 missing artists, 21 of them surely right | 30 questions a minute, 700 pixels |
| MusicBrainz, Cover Art Archive, Wikidata | not tried | The planned first sources; this library is the measure for them |

- **Japanese music is the gap:** 489 of the 750 songs that were not found. Script, name order and romanised titles all
  differ. Ask again with the other name order and the original script before giving up.
- **The documented search form was the worse one.** `artist:"..." track:"..."` found nothing for Bastille's Pompeii;
  plain words found it, and raised the songs found from 1,102 to 3,159. Check the answer strictly instead of the
  question.
- **An error for every name is a fault of the key or the address**, not a library of unknown artists. Never store it as
  "not found".
- Keep every answer, so that a second run asks nothing again.
- A fresh Windows may lack a root certificate that a browser fetches by itself. Bring a certificate bundle; do not turn
  the check off.

## What SMP could take from this

1. The checks in `names.py` and the alias table as cases for the one name-matching function.
2. "Join these artists" and "these are two artists", remembered in the library.
3. The duplicate view in two lists, certain and to be judged, with the measured quality beside each copy.
4. Artist lookup proven by a song the user owns, with the plain name only as a suggestion.
5. The real size of a picture in the chooser, and a lower limit for `folder.*` in the order of artwork.
6. A longest-path check, and proof afterwards, in Delete.
