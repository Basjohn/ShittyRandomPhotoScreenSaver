# Steps 6 and 7 · What the library can do, and artwork

## Summary

What the library can do, and artwork: favourites, groups without a limit for each track, bookmarks
enforced in the database, browse modes, one filter owner, audiobooks as a special group, artwork and metadata through
the native probe, safe handling of partial failure, and, late, Shuffle By with the moods it needs. All boxes are future
work with their gate and proof requirements.

## Index

- [Scope and status](#scope-and-status)
- [5. What the library can do](#5-what-the-library-can-do)
  - [5.1 First-class favorites, groups and browse modes](#51-first-class-favorites-groups-and-browse-modes)
  - [5.2 Artwork and metadata](#52-artwork-and-metadata)
  - [5.3 Storage safety and partial failure](#53-storage-safety-and-partial-failure)
  - [5.4 Shuffle By](#54-shuffle-by)
  - [5.5 Moods](#55-moods)
- [15. SMP icon and artwork rules](#15-smp-icon-and-artwork-rules)
  - [Smart fill and track details](#smart-fill-and-track-details)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

Start from the [library's storage](Workspace.md). [Mock R2 and R7–R11](04_Full_Player_Mock_2026-11-11.md) supplies the
visual requirements. The library lives in [the music's process](Reentry.md#2a-one-player-per-user-session), its only
writer; a window asks for each change named here. Scanner, tag writing, saved artwork, playlists and search come with
step 6, their panels with step 7, online lookup later ([the
order](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)).

[Sorting lessons and tools](Library_Sorting/Library_Sorting_Lessons.md) hold what the operator's own library taught
about names, duplicates and artwork lookup (26 Dec 2026). Research only: the boxes here own the requirements.

**The library's use, metadata, art, favorites and groups**

- [ ] All/Artists/Genres/Favorites/Groups, list and artwork grid; cached deterministic collages; manual tag edits; local
      covers; optional online lookup; portable group export; optional duplicate view.
- [ ] A song in as many groups as its listener likes, favorites preserved across safe rescans, playlist
      distinction, bounded art/scan/GUI performance, file backups/undo limitations explained.
- [ ] **Gate:** functional test corpus for MP3/FLAC/Ogg/Opus/MP4 metadata without damage; valid group and edit
      durability; large list/thumbnail benchmarks pass.

- [ ] Prove [a song's identity](Workspace.md#song-identity) with a moved file, offline root and ambiguous pair before
      deriving favourites, bookmarks or groups. Two windows put one song into two groups at once: both are there.
- [ ] Exercise one library-only override through rescan and restart. Then interrupt an explicit tag write before
  replace and after replace but before DB acknowledgement. Reconcile the journal against the actual file without
  repeating the write or dropping unknown fields. Use disposable fixture copies exclusively.
- [ ] Reorder and rapidly scroll while old thumbnail requests complete. Check stable item identity, stale art
  rejection and a bounded working set. Treat optional lookups, folder writes and tag writes as separate consent.

## 5. What the library can do

### 5.1 First-class favorites, groups and browse modes

- [ ] Favorites: kept with the moment they were given, on the song's own number, heart in Library/Playlist/Media
      details, cached filter; rescan/rename never erases it. No silent tag write.
- [ ] <a id="groups"></a>**Groups without a limit** (operator, 2 January 2027: "group limit shouldn't be there, we want
      to be able to group them by all sorts of different categories", at least five for each song, more with other
      metadata; before: three). A song can be in any number; what the files say (genre, artist, mood) never counts.
      Groups can stand under headings of the listener's own ("Occasion", "Language"). Rename, reorder, delete with undo.
      A group is a question to the library and no ordered playlist.
  - *Add To Group* is one list with ticks that can be searched, stays open while one ticks several, takes many songs at
    once, and makes a new group from what was typed. A row shows the first names and "+4", never a wall of them.
- [ ] Browse **All / Artists / Genres / Favorites / Groups**, with dense list and cached artwork grid; selection and
      keyboard navigation stable across category switches. Display group mosaics, accurate counts, search, sorting and
      drill-down. No synchronous high-resolution art decode in GUI delegates.
- [ ] <a id="clickable-names"></a>**Names in the library open their own view (operator, 29 Dec: "something that would
      set us apart").**
      - A click on the name of an artist, album, genre or group opens it in the same panel: only what belongs to it. An
        artist's view has every song they are on, also those with several artists. A song's title opens nothing.
      - It holds wherever such a name stands in a list, a song's row included. Of several artists each name is clickable
        by itself (the single names of [5.2](#52-artwork-and-metadata), not the credit as one).
      - A double click on the row's empty space plays what the row is, a whole artist too; so does a small glyph in the
        row, in the player's own style.
      - A click on a name never plays, also not as half of a double click, and never changes the queue.
      - Ways back: Back, Escape and the mouse's back button lead to the list as it was left, with its place, selection
        and filter. The view is the one filter owner below with one more condition, never a second list.
      - A name shows that it can be clicked only under the pointer or the keyboard's focus, so that a long list stays
        calm. The keyboard reaches both: one key opens, another plays.
- [ ] Build 'Play group', 'Queue group', and 'Save as playlist' as explicit snapshot/queue operations. A group's
      playlist export must not silently sever future dynamic membership semantics; label snapshot vs dynamic clearly.
- [ ] **One filter owner, two entry glyphs (full-player mock R7, R8):** the favourites filter above and the library
  filter drop-down are one filter owner over the same list. The favourites heart is the same control as the search
  glyph but applies the favourites filter; the search glyph opens the library filter drop-down. A filter stays
  applied until the user unselects it, and the glyph glows slightly while a filter is active. Neither glyph owns a
  second filtered copy of the list. Use the [typed query fields](Track_Data.md#query-fields-and-saved-filters)
  for both entry points and for dynamic playlists.
- [ ] **Audiobooks as a Library special group (full-player mock R2, long-term goal):** the full-player navigation shows
  AUDIOBOOKS where the concept image showed Podcasts, so §8.2's removal of Podcasts navigation stands and this replaces
  it. Audiobooks are a special group in the Library, not a separate product area: the user can add and remove audiobook
  items, set [bookmarks](#bookmarks), and use chapter support and the like. Bookmarks and chapters are Library data
  under §3.3 persistence (database rows keyed by canonical track ID, never tags or `profile settings JSON`) and are
  bound by the same explicit-write and no-silent-tag-write rules as groups. Podcasts themselves come [last in the
  plan](#radio-and-podcasts).

- [ ] <a id="bookmarks"></a>**Bookmarks the listener sets, names and colours** (operator, 2 January 2027: "custom
      bookmarking for songs/audiobooks/podcasts that can go into the database. Mostly for audiobooks and podcasts").
  - *It looks like a bookmark,* a ribbon with its notch, drawn in the theme's own style, in the listener's colour. Left
    alone it has the theme's [semantic colour](../../Architecture/Settings_Theme_Architecture.md) and changes with the
    theme; a chosen colour stays. The theme's edge keeps any colour readable on any card.
  - *Setting one is one press* (a button beside the seek bar, a row in the menu) and never stops the sound. It stands at
    that moment, called by its chapter or its time; name and colour can be given at once in place, or later.
  - *Where it shows:* as a small ribbon on the seek bar, its name under the pointer, a click goes there; and in a list
    with name, place and colour, to play from, rename, recolour, move and delete, each with undo. On audiobooks and
    podcasts the button is always there, on a song in its menu, and its ribbons once it has any. A chapter's mark looks
    different.
  - *It is the listener's own work:* it survives a move, a retag and a rescan, is in the copies and the export, and is
    never written into a file. One in a podcast that is not saved as a file goes along when it is.

### 5.2 Artwork and metadata

Metadata and cover art are read by the core's media probe, `Probe` ([what it gives, and what it
decides](06_Audio_Core_Design.md#what-a-file-says-of-itself), built `[~]`), on workers of the host, independent of
playback. A file that stores its length nowhere gets an [estimated one](Library_Store.md#6-scanning) until it is played.
The core gives the artist as credited and the single names beside it; whether "feat." or a comma in a credit without
such a list parts two of them is the library's to decide, never the core's. There is no Python tag parser (Mutagen is
dropped, 13 Dec) and no Qt Multimedia. TagLib is the writer, linked into the same core (tag writing was admitted on 2
January 2027, right after the scanner: [L4a](Library_Store.md#9-order-each-with-its-proof)).

- [ ] **Convention is the bar, and better than it** (operator, 29 Dec: "Parity PLUS"): tags follow what taggers and
      players agree on (the formats' own rules, MusicBrainz Picard's names, what Mp3tag and foobar2000 write), never the
      habits of one program. FFmpeg only shows that a file can be read; where it reads less or joins names, it is not
      followed. **Reading** takes every common way of saying a thing. **Writing** is neat and stays readable everywhere:
      the artist as credited in the format's plain field, the single names beside it in `ARTISTS`, real lists where the
      format has them, sort names, original date and compilation under their usual names, one way of saying each thing,
      and nothing unknown lost.
- [ ] **One function decides whether two names are the same artist,** and the user has the last word: "Join These
      Artists" and "These Are Two Artists" are remembered in the library, and no file changes for it. The rules, the
      names that no rule can join and the test cases are in the [sorting
      lessons](Library_Sorting/Library_Sorting_Lessons.md#artist-names): "&" is never parted, two artists of one
      spelling are never joined across genres without a question, and letters that were read wrongly are shown right.
- [ ] **A lookup is proven, or it is a question.** A song the user owns proves the artist (name, title, version and
      length agree), never the name alone or the number of fans. A failed lookup stays "unknown" and is never stored as
      a value or as "not found"; the user's own files are searched first; a chooser shows each picture's real detail
      beside its nominal size ([why, and the sources tried](Library_Sorting/Library_Sorting_Lessons.md#artwork)). For
      Japanese music the original script and the other order of names are asked as well.
- [ ] Art precedence: the operator's order in §15 (set by the user, embedded, `folder.*`, `album.*`, `artist.*`, other
      images in the folder, lookup on request). Original assets untouched. Cache bounded variants (row, album tile,
      mosaic, detail) keyed by stable source identity/version. Verify dimension/file/decoder caps and error handling;
      never permit remote art to be a mandatory paint dependency.
- [ ] Local tags: title, artist, album artist, album, track/disc numbers, year/date, genre, comments, composer, artwork
      and technical properties when format supports, read through the core's probe. All reads off GUI/render.
- [ ] **Tag writes are explicit user transactions** through TagLib (above) with before/after validation, format
      capability matrix, backup/recovery and tested interruption behaviour, unknown-tag preservation, bulk-edit field
      review, read-only/missing/corrupt-file errors, and DB rescan after successful write. Never rewrite audio on
      scanning, changing a group or selecting artwork, unless the listener chose [Embed In File](#save-artwork).
- [ ] Optional online metadata/art: user opt-in, MusicBrainz verified identity matching and Cover Art Archive art, at
      most one MusicBrainz API call per second with identifying User-Agent, finite retries/cache and source provenance.
      Present match confidence/alternatives and require confirmation before writing tags or replacing authoritative
      local art. Offline mode must work fully.
  - How others do it with little upkeep (looked up 2 January 2027): the knowledge lies with the services, not in the
    program. MusicBee asks MusicBrainz and Last.fm (genres), Discogs through a plugin, and as an option names a song by
    its sound: a fingerprint of a short piece, asked of AcoustID, which leads to MusicBrainz. By default it only fills
    empty fields.
  - A song without usable tags is therefore ours to name by its sound as well, through
    [AcoustID](https://acoustid.org/webservice) (its page read on 2 January 2027): free for non-commercial and open
    source programs, at most 3 questions a second for each user, and a program that expects many users tells them
    first. Every question carries the *application's* key, which is registered once and shipped with the program, so it
    is no secret, and it stays out of Git all the same. A *user's* own key is for sending fingerprints in, belongs to
    that user and is never in our code.
  - Still open: Chromaprint, which makes the fingerprint, is MIT with LGPL parts from FFmpeg, so whether ours is made
    by it or by the audio core itself, from sound it has decoded already.
- [ ] Personal groups live in the library and travel with its [export](Library_Store.md#7-versions-copies-failures).
      They are never written into tags unasked, and a renamed group rewrites no file.
- [ ] **What the core finds out about a song's sound is kept once,** in the store that may be deleted ([lean
  library](Workspace.md#lean-library)); follow the [track data contract](Track_Data.md#storage-contract) for the hash,
  tag inputs and cache keys. [`Measure`](06_Audio_Core_Design.md#measuring-a-song) gives loudness, highest value, height
  on two speakers, the seek bar's waveform (2 bytes a place), how loud every half second is and how high it goes (two
  bytes each; [Night Mode's plan](06_Audio_Core_Design.md#night-mode-planned-ahead) is made from it), the histogram for
  an album's loudness (4000 bytes, nearly all zeros, so it packs to a few hundred) and the hash of the sound's packets.
  Since 30 Dec it also gives the leading voice's line and the beat map. A [confirmed move](Workspace.md#song-identity)
  preserves groups and plays by track ID. Copies with identical sound can share measurements. Another encoding of the
  same song has another hash. With the numbers stands the number of the way they were measured, which the core gives: a
  song that has an older one is measured again.
- [ ] **Preparing the music is known and optional** (operator, 30 Dec: "We'd make all this known and optional but
  suggested to the user in the onboarding wizard's smp part or smp build"). It means the waveform, the loudness, the
  beat map and the voice's line of every song.
  - *In the setup wizard's part for the player:* "Prepare my music in the background", suggested. It says what it is for
    ([Voice Boost](06_Audio_Core_Design.md#voice-boost), Night Mode, the seek bar, the [beat
    map](06_Audio_Core_Design.md#a-beat-map-per-song)), how far it is and what it takes up. It can be stopped, goes on
    where it was, and stands back behind everything else. Without it a song is measured when it is first played.
  - Prioritize accuracy and reliable playback over scan speed (operator, 31 Dec). Measure off the playback and UI
    threads at low priority. Give the current and next tracks precedence over bulk work. Start with one job during
    playback. Increase concurrency only with demonstrated headroom. Keep the full analysis at every speed. Test rapid
    track changes, cancellation and playback under load against the [timing audit](../../Audits/Beat_Map_2026-12-31.md).
  - *Kept in `derived.db`,* one place, by [the sound's key](Library_Store.md#2-a-song-and-how-it-is-known-again): a
    renamed or moved song keeps its data, no music folder gets a file, and folders that cannot be written to work the
    same.
  - No file of ours is laid beside the music: for another computer there is the
    [export](Library_Store.md#7-versions-copies-failures).
- [ ] Optional duplicate discovery distinguishes identical bytes, probable recording matches/different encodes and
      similar names; background hashes/fingerprints bounded, no automatic delete, never conflate live/remaster versions.
      User can retain, ignore or explicitly remove after confirmation.
- [ ] After core library acceptance, add [local lyrics and timed playback](Track_Data.md#lyrics-in-playback).
      Follow the [source research and provider gates](Track_Data.md#lyrics-sources) before any online lookup.
- [ ] <a id="radio-and-podcasts"></a>**Radio and podcasts, last in the plan** (operator, 23 Dec: "no podcasts is mostly
  because of maintanence burden but I would like to eventually support radio/podcasts ... If musicbee can do it, we want
  to be able to do it better"). Upkeep is therefore the first design question: no station list and no podcast list of
  our own to keep right, only open directories and feeds that others maintain, and a stream that fails says why.
  - Only what the core plays is listed: a station directory names each stream's codec; podcasts are MP3 or ordinary AAC
    nearly always. The core plays both, HE-AAC too.
  - The core needs a network reader: buffering, reconnecting, a station's titles, segmented streams. Nothing is recorded
    to disk by default; a podcast is saved only when the user asks for it, on the drive they choose.
  - Podcast feeds go through the reader the news feeds already have, not a second one. Terms of the directory and of the
    stations are checked first.
- [ ] **Library track menu (full-player mock R9):** a row's three-dot menu is the library track menu: Properties,
  Metadata Edit, Quick Tagging, Delete and Add To Group. Each entry is a front for the explicit transactions already
  described here and in §5.1 (tag writes as user transactions with backup, delete only after confirmation and
  path revalidation, group membership); the menu adds no new write path. Quick
  Tagging is a short tagging flow over the same metadata transaction, not a second tag writer.
- [ ] **A delete is a move to the Recycle Bin, and it is checked.** Windows has deleted a whole folder for good, without
      a word, where one path in it had 259 characters or more ([sorting
      lessons](Library_Sorting/Library_Sorting_Lessons.md)). So before the delete the longest path is looked at, and
      where it is too long nothing is deleted and the user is told why. Afterwards the item is proven to lie in the
      Recycle Bin; only then is it reported as done. Test: a song, a folder, a path on either side of the limit, a drive
      without a bin.
- [ ] **Track Information alignment is swappable (full-player mock R11):** the Track Information panel (large
  artwork, title, artist, album and the format line) can swap its alignment, header included, in the way Now Playing
  does (side flip with one text group, mock R11); artwork comes from the §15 resolver and the format line
  from the technical properties read above.

### 5.3 Storage safety and partial failure

- [ ] [Versions, copies, the export and what happens when something
      breaks](Library_Store.md#7-versions-copies-failures). A busy database never blocks a window or the sound.
- [ ] Bounded artwork cache with LRU/byte ceiling, invalid-source negative caching, permission/source change
      invalidation, cancellation at scan retirement and no age-based deletion of user-authored group data.
- [ ] Protected paths: a library folder is not an instruction to rewrite or delete audio files. Tag writes and deletes
      require explicit action and source-path revalidation immediately before commit.
- [ ] Indexed but missing tracks are [grey, with a reason when one is played](Library_Store.md#away), remain in
      playlists and keep favorites/groups until an explicit cleanup ([a song's identity](Workspace.md#song-identity)).

### 5.4 Shuffle By

From the operator, 24 December. A late feature: ordinary shuffle comes with the queue (step 5), then tags and genres
(step 6, with tag writing), groups (step 7), [moods](#55-moods), and then this. What can be settled now is written down;
the rest is listed as open. The operator's words:

> When Shuffle's icon is clicked once it turns on when clicked twice in a row quickly it pops up small styled round
> cornered rectangles in a horizontal group with the heading "Shuffle By" with RANDOM - GENRE - GROUP - MOOD. When
> Random is clicked it picks a random song and starts. When GENRE is picked it replaces those boxes with up to 4 GENRE
> names that can be scrolled horizontally. The same occurs for GROUP and MOOD.

| What the user does | What happens |
| --- | --- |
| One click on the shuffle glyph | Shuffle goes on or off, at once. The click never waits to see if a second one follows |
| Two quick clicks | A small panel by the glyph: the heading "Shuffle By" and four boxes in a row, RANDOM, GENRE, GROUP, MOOD |
| RANDOM | A song from the whole library starts, and shuffle goes on through the library |
| GENRE, GROUP or MOOD | The names take the place of the four boxes: four are seen at a time, the others by scrolling sideways |
| A name | A song from it starts, and shuffle stays inside it. The panel closes |
| Escape, a click elsewhere, or the way back beside the heading | One step back, or closed. Shuffle is again as it was before the first of the two clicks |

**Early, because it would be dear to change later:**

- [ ] **The queue knows where it came from** (step 5). Its saved state holds a kind and a value beside the songs:
  library, playlist, album, artist, folder, picked by hand. Genre, group and mood are later only three more kinds. The
  shuffled order is a starting number and a place in it, not a list of 50,000 songs: each song's place follows from that
  number and the song's identity. So a restart goes on in the same order, nearly nothing is written, and a song that is
  added or gone moves no other.
- [ ] **Nothing built by hand is lost** (step 5). Playing from a list makes the queue from that list as it is shown,
  beginning with the song that was clicked. The queue that was there before is kept, once, and one step brings it back.
- [ ] **One shuffle, one owner** (step 5): `QueueController`. Every song of the source once before any comes again,
  Previous goes back the way it came, a song added meanwhile comes in this round or the next. "Shuffle By" only names
  another source. It brings no second way to choose songs and none in the panel.
- [ ] **Genres that can be shown as names** (step 6). A song may have several. "Hip Hop", "hip-hop" and "HIP HOP" are
  one name; ID3's old numbers become words. This happens in the library's own index, never in the file. Whether two
  different names mean the same is the user's to say.

**The feature itself, in this order:**

- [ ] **The source.** `QueueController` takes a kind and a value, asks the library for the songs as they are now and
  starts one. Groups are the personal groups of [5.1](#51-first-class-favorites-groups-and-browse-modes), not the file's
  `GROUPING` tag. A group that grows while it plays is asked again at the end of the round. With this alone "Play group"
  and "Play genre" can already come from the Library pane.
- [ ] **The names.** Those with the most songs first, so a name keeps its place and is found again. Counts come from the
  index, no song is read for it. A box with nothing behind it is not there: no groups made yet, no GROUP.
- [ ] **The panel.** One Qt Quick component for the Full player, the Small player and, if it gets a shuffle glyph, the
  Media card. Theme colours and surface material as everywhere, wheel and drag to scroll, a soft edge where more
  follows. It stays inside its window and grows out of the glyph; the four boxes give way to the names in one movement.
- [ ] **It can be found and reached without two quick clicks:** a right click opens it too, so do the keys, arrows and
  Enter work inside, and the glyph's tooltip names it.
- [ ] **It says what is on.** The glyph's tooltip and the queue's heading name the source ("Shuffle: Jazz"). Turning
  shuffle off keeps the source and goes on in its ordinary order.
- [ ] **Proof:** a round of a large source repeats nothing, also over a restart; two quick clicks never leave shuffle
  changed when nothing is chosen; the panel with 1, 4 and 300 names, with a very long name, and in the smallest window.

**Open until the parts before it stand:** whether the same artist is kept apart within a round; whether a missing
drive's songs are passed over silently; whether the last choice stands first when the panel opens again; whether a radio
genre ever belongs here.

### 5.5 Moods

Nothing in the plan gave a song a mood before Shuffle By asked for one (24 December). It comes after tag writing.

- [ ] **Three sources, in this order:** what the user says, what the file says (ID3 `TMOO`, Vorbis `MOOD`), what our own
  core hears. A heard mood is marked as such, never written into a file, and gives way to the other two at any time.
- [ ] **A short list of our own,** five to eight names that a person tells apart, chosen with the operator on their own
  music. A file's many words are sorted into it by a table the user can extend; a word that fits nowhere stays as it is
  and is shown.
- [ ] **The core hears it in the one pass it already makes** over a song
  ([measuring a song](06_Audio_Core_Design.md#measuring-a-song)): loudness and its range, brightness, share of drums and
  bass, tempo and density from the [beat map](06_Audio_Core_Design.md#a-beat-map-per-song). Fixed scales for every song,
  nothing relative to the rest of the library, so a song's mood does not change because others were added.
- [ ] **Prove first what can be heard at all.** Calm against driving should be reliable. Happy against sad hardly is
  from sound alone; words and memories decide it. Names we cannot hear come only from the user and the file. The measure
  is how often the operator would have said the same, on songs they name before they see ours.
- [ ] **Never a pass over the whole library for it.** Only what is played gets measured, so MOOD starts small and grows.
  A run over a chosen folder is the user's own act, shows how far it is, can be stopped, and respects the drive.
- [ ] **Setting it is quick:** in the track menu's Quick Tagging, for many songs at once, kept in the library's database
  and written into files only through the ordinary tag write.

**Open:** one mood or two per song; whether a learned model is ever worth its size and licence (not before the plain
measures have been tried).

<a id="15-smp-icon-and-artwork-rules-operator-box-item-live-target"></a>

## 15. SMP icon and artwork rules

- [ ] **Icon:** Use the [approved recessed-note artwork](../../Reference/SMP/SMP.png) for Player Source. Its multi-size
  `images/SMP.ico` becomes `ShittyMusicPlayer.exe`'s icon in the build definition (step 11; follow the authorised build
  route) and the artwork supplies the Media card's provider glyph when the selected source is `smp` (step 5), in the
  existing glyph style and sizes, from the Qt resource pack like the other icons (regenerated by `tools/regen_qrc.py`;
  no runtime file read).
- [ ] **Artwork precedence (operator's order, 25 Dec):**
  1. the picture the user set; 2. the cover embedded in the file; 3. `folder.jpg|png` in the track's folder;
  4. `album.jpg|png`; 5. `artist.jpg|png`, the dependable last resort by name; 6. any other image in the same folder
  (largest first, square preferred); 7. nothing: "Find a Picture" (below). Case-insensitive names; `.jpeg` counts as
  `.jpg`. The resolver is one function in the media/artwork owner with a table-driven test.
- [ ] **A tiny `folder.*` does not win.** Windows Media Player left thousands of pictures of 75 to 200 pixels under that
      name ([sorting lessons](Library_Sorting/Library_Sorting_Lessons.md)). A `folder.*` below a least size gives way to
      a better picture that comes later in the order; if there is none, it is shown. The least size is one number in the
      resolver, set on the operator's own library, and the table of its test has such a folder.
- [ ] **Presentation:** the existing Media fade-in system is reused for artwork changes (identity-fenced, atomic
  publish, no stale art flash; plan 01 §G rules); row/tile/mosaic/detail variants come from the bounded cache (§5.3).
- [ ] **An artist's picture (operator, 25 Dec).** It is a thing of its own beside a song's cover, whose order above
  stays. Nothing is ever taken from Spotify or another player for it. In this order:
  1. the picture the user set for that artist;
  2. a file in the artist's own folder, in the order above without what belongs to a record: `folder.*`, then
     `artist.*`, then one named after the artist;
  3. a file named after the artist in one folder of artist pictures the user may choose in the `Artwork` settings;
  4. the collage of that artist's own covers (§5.1), or the plain initial where there is none.
  - **An artist can have several pictures, and all are kept** (operator, 2 January 2027: "artist images are valuable").
    One is the artist's own, by the order above; the others stand beside it on the artist's page, each can be made the
    first, and none is thrown away because a new one came. They are what [the collages](#collages) are made of.
  - **Names are matched with sense:** capitals, accents, punctuation, spaces and underscores do not count, "The
    Beatles", "Beatles, The" and "beatles.png" are one, `AC-DC` is AC/DC, and a tag with "feat." means its first artist.
    Two artists that fit one file equally well both go without, and the picture's own page says which file it was. The
    rule is one function with a table of names as its test, and the one the library groups artists by.
- [ ] **Finding a picture online, only when the user asks (operator, 25 Dec).** Two ways in: an artist or album without
  any picture shows a quiet "Find a Picture" in its place; and every one has it in the right-click menu, beside "Choose
  a File" and "Remove", so that a poor picture can be replaced by a better one.
  - It opens one chooser: the candidates side by side, whole, **each with its width and height**, its source and what it
    is thought to be; the largest good match first, the present picture beside them for comparison. Nothing is taken
    without a click. A wrong artist of the same name is changed by a search field in the same place.
  - Covers come from MusicBrainz and the Cover Art Archive (§5.2). The archive has **albums only**: for artists the
    first source to try is the picture Wikidata names for the MusicBrainz artist, from Wikimedia Commons (free licences,
    no key). Services that want a key of ours come after that, if at all. Terms, licence notes and how many artists are
    really found are checked first, with the operator's own library as the measure.
  - Where the chosen picture goes is the listener's choice: [Save Artwork](#save-artwork).
  - Only names go out, only at that click, at most one question a second; without a network the chooser says so and the
    file way still works.
  - Kept simple: one resolver, one chooser for artists and albums, no search over the whole library in the background.
    What is stored, and when, follows the table of the [lean library](Workspace.md#lean-library).
- [ ] <a id="collages"></a>**Later: collages for the pages of moods, artists and genres** (operator, 2 January 2027). A
  mood or a genre has no picture of its own; its page shows a collage of pictures of the artists in it, an artist's page
  one of that artist's. Distinct artists first, then distinct pictures of one; a cover only where there is no artist's
  picture. They follow the rules of the [Artist Collage](04_Full_Player_Mock_2026-11-11.md) pane and [smart
  fill](#smart-fill-and-track-details): subjects stay whole, no picture twice, one good picture before many poor ones.
  The same members give the same collage until they change. Made once, off the interface, and kept as a derived picture.
- [ ] <a id="save-artwork"></a>**Save Artwork: the listener chooses where a picture goes** (operator, 2 January 2027).
  One setting on the Artwork page, for every picture they set or pick in the chooser. The chooser names the place before
  the click and can change it for that one picture.

  | Choice | What is written | With |
  | --- | --- | --- |
  | **Store With Library** (default) | one file in the library's picture folder; the music folders stay untouched | L4b |
  | **Store With Songs** | `cover.jpg`, for an artist `artist.jpg` (further ones `artist 2.jpg`), in the album's or artist's own folder, so that other players see it | L4b |
  | **Embed In File** | the picture inside every song of that album, by the ordinary [tag write](#52-artwork-and-metadata) with its check, backup and undo | L4a, L4b |

  - It is a picture the user set, so it comes first in the order above, wherever it is stored. The library remembers
    where it is and where it came from, and keeps no second copy. No note of ours goes into a music folder.
  - **Store With Songs never writes over a file:** if that name is taken, the next free one is used (`cover 2.jpg`). In
    a folder with songs of several albums one picture would pass for all of them, so there it goes to the library.
  - **Embed In File says first** how many songs it changes and how much they grow. The sound is not touched, so beat
    maps and measurements stay. An artist's picture is not embedded, and neither is one for a format that holds none:
    they go to the library.
  - Where a place cannot be written (read only, full, drive away) the picture goes to the library, and the chooser says
    so. Nothing is lost and nothing is tried again behind the listener's back.
  - A changed setting holds from then on. Pictures already stored stay where they are, and so does all artwork that came
    with the music.
  - Test: each choice against an album, a mixed folder, a taken name, a read-only folder and a file in use; the other
    two places stay the same to the byte.
- [ ] **Gate:** step 5 for the Media glyph; step 7 for precedence and cache; step 11 for the exe icon.

### Smart fill and track details

Operator, 31 Dec. **Fill the rectangle the listener gives the picture.** A cover can occupy a tiny square, a
portrait column, a shallow strip or most of Full. Its proportions never dictate a split. Use the picture's own
box wherever the listener puts the details, including the small versions in rows and controls.

- [ ] **Crop to fill.** Honour image orientation first. Scale uniformly by the larger of box width over image
  width and box height over image height. Clip the excess inside the actual themed shape. Prefer this slight
  zoom to shrinking the cover and filling margins with a blurred copy. No bars, stretch, mirrored edges or
  second border. A square in a square keeps the whole square. Never add gratuitous zoom on top of the fill.
  An extreme aspect mismatch necessarily discards more. Allow inspection of the complete original from
  Track Information without changing the layout, crop or music file.
- [ ] **Choose the useful part.** Centre ordinary graphic covers. Respect an available focal point.
  For photographs, test a local face-aware crop against centring. Face protection is a preference where feasible,
  with no commitment to ship a detector. Move the crop along the excess axis before sacrificing a face. Include
  forehead and chin where possible. Prefer a group kept together over cutting through several faces. Avoid
  treating a logo as a portrait. Preserve important lettering and drawn borders where the crop permits.
  With weak evidence keep the deterministic centre. At impossible aspect ratios keep the best composition
  and still fill. No identification or network lookup for framing.
- [ ] **Keep the subject steady.** If content analysis proves worthwhile, do it once off the UI and drawing
  threads on a bounded local preview. Reuse the same normalised subject coordinates across sizes. During
  a drag update only the crop from the newest rectangle, keeping the subject in place until the image edge
  limits it. Use cached pixels until the hand rests. No repeated detection, high-resolution decoding or
  animated pan while resizing. A sharper image inherits the same framing. Reject stale results on rapid skips.
  Retain the original and its orientation. Never persist a destructive crop.
- [ ] **Let the information fit.** In a tall section put the picture above title, artist, album and year, then a
  restrained format line. In a wide one put the picture on either side and align the header and text together.
  In a small one keep the thumbnail, title and artist first. Expose remaining technical detail on demand.
  A flip changes arrangement, never the image's handedness or reading direction. Honour child edits. When
  Artwork stands separately, Track Information can devote its space to metadata without repeating the cover.
- [ ] **When there is no picture** use a quiet theme-derived face with album or artist initials and a restrained
  SMP glyph motif. Keep it legible at thumbnail size. Offer Find a Picture on interaction in the appropriate
  detail view. Reuse the same identity in the grid, queue and controls. Never display another song's art while
  waiting or start an online request to fill a hole.
