# The library's store: design

## Summary

How the player keeps a library: what a song is and how it is known again, the tables, how lists are read, how folders
are scanned, and what happens when something breaks. It is step 6 of the
[ladder](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates), cut into pieces. What
the library *can do* stands in [Library.md](Library.md), what its lists look like in [Workspace.md](Workspace.md).

## Index

- [Scope and status](#scope-and-status)
- [1. Two files, five threads](#1-two-files-five-threads)
- [2. A song, and how it is known again](#2-a-song-and-how-it-is-known-again)
- [3. The tables](#3-the-tables)
- [4. Artists, albums and words](#4-artists-albums-and-words)
- [5. Reading a list](#5-reading-a-list)
- [6. Scanning](#6-scanning)
- [7. Versions, copies, failures](#7-versions-copies-failures)
- [8. Small pictures](#8-small-pictures)
- [9. Order, each with its proof](#9-order-each-with-its-proof)

## Scope and status

Lead, 2 January 2027, from an audit of the plan against the code with trials of its own
(`.artifacts/evidence/audits/player/20270102_library/`; the figures here are from there, made-up songs, mostly on a hard
disk). Designed; built so far: the module of names and the store (L1, L2, `[~]`). This page decides storage, identity,
scanning and reading; where another page says otherwise, this one holds. [Where the library
stands](Workspace.md#where-the-library-stands) and that it [stays lean](Workspace.md#lean-library) are the operator's
words and stand there.

## 1. Two files, five threads

- **`library.db`** holds what the listener did and what the files say; **`derived.db`** what can be made again. Pictures
  are files. In `library.db` every table has one mark:
  - **OWN:** the listener's. No scan and no repair writes it. It goes into the [export](#7-versions-copies-failures).
  - **FACT:** read from files, and kept, because the file may be away.
  - **SHOWN:** made from the two by *one* function. It can be dropped and made again, and a test does that and compares.
- **The word order is the listener's, the file's, then what was looked up,** each in a place of its own. Taking back an
  edit shows the file's word again.
- **All of it lives in the [music's process](Music_Process.md)**, and nobody else opens these files:
  1. the thread that decides never touches SQLite;
  2. one *writes*. It has the only connection that writes **and the only one that checkpoints**: our SQLite (3.50.4) can
     spoil a database when two do either at the same instant, a fault mended in 3.50.7 and 3.51.3. What a hand did goes
     before what a scan brings;
  3. one *asks*, on a connection that cannot write: lists, pages, search, copies;
  4. one *scans*, without a connection. It hands batches to the one that writes;
  5. one *measures*, as built.

  Threads 2 and 3 are `smp/library/store.py` `[~]`, and how they are asked stands at its head. An act is put in a row
  and answered by a call; only thread 4 and 5 may wait for theirs. Work comes in pieces of some hundred songs, and a
  hand's act goes between two of them. On the hard disk, under a scan of 65,000 made-up songs (223 MB), a heart was
  answered after 6 ms in the median and 12 in 95 of 100; the slowest waited 2.0 s, for a cut of the journal at 64 MB.
  Nobody sees that wait, for no window and not the thread that decides stands behind it.
- **Journal:** WAL, `synchronous=NORMAL`. A page beside a scan takes 1 ms with it, and up to 4.6 s with the old journal.
  Behind a playlist, a group and an edit of many songs comes a flush of its own (50 ms, unnoticed there). A heart or a
  counted play may be lost when the power fails, never when we crash, and the file stays whole. The journal is cut by
  thread 2 at 64 MB, in a quiet moment from 4 MB on, and at the end. A question that is left half read would hold it for
  ever: its cursors are closed for it, and after 10 s it is stopped. Should the journal reach 256 MB all the same, only
  a hand's act is written until it is cut.
- **On a network drive** SQLite says it works, and it does not. The player asks the system what kind of drive it is and
  refuses ([where it stands](Workspace.md#where-the-library-stands)).
- One function opens a connection; it asks for `foreign_keys`, which are off by default, and keeps what SQLite sorts in
  memory, off the system's drive. It tries the file for writing first: one that it may not write SQLite opens for
  reading, without a word, and stays so.

## 2. A song, and how it is known again

Three things, and only one carries the listener's work:

- **The song:** a number that is never given twice. Hearts, ratings, plays, playlists, edits and own pictures hang on
  it.
- **The file:** where it lies and what it is made of. A song is *(file, part)*: part 0 is the whole file; the tracks of
  a cue sheet or an audiobook are parts 1, 2, 3, with a beginning and an end. That is in the first form although they
  come later.
- **The sound:** what was measured, in `derived.db`. Its key is the hash of the packets **with** codec, rate, channels
  and frames: the same bytes at 44.1 and 48 kHz have one hash and two loudnesses. A file that gave no frames gets none,
  because all files without sound share one hash.

**How a song is known again:** the first rule that fits exactly one wins.

1. The same folder and name. On Windows capitals do not count.
2. **The same sound seen from outside:** codec, rate, channels, number of frames and of packed bytes. No name and no tag
   changes these, and nothing is read whole. Where the packets are all of one size (constant MP3), title or name has to
   agree as well.
3. Size, date and name together: a copy on another drive has all three.
4. The hash, where the old song has one and the new file is read for another reason.

None or several: a new song, and the old one waits as missing. For the rest the library offers "This Is the Song That Is
Missing" and "This Song Takes the Place of ...", and never decides them alone.

| What happens | What is kept |
| --- | --- |
| Renamed, moved, a folder moved, a library folder moved as a whole, another drive letter | all. The last two are one row, and nothing is read if sizes and dates agree |
| Another drive takes the old letter | all: the volume's number differs, so the folder is *away* and nothing is deleted |
| Tags edited elsewhere, also together with a move | all; an own edit stays above the new word |
| Re-encoded, an MP3 replaced by FLAC | asked |
| Copied to a second folder | the first keeps its own; the copy begins empty and shares the measurements |
| Copied, and later the first is deleted | all: a missing song may move onto one that has *nothing of the listener's yet* |
| One album in two formats | two songs each, each its own |
| The same folder under two network names | warned when the second is added |

- **A path is kept in the form the system gave it,** as bytes: another way of writing é does not open the file, and a
  Linux name may be no text at all.
- **May be lost:** a measurement, a lookup. **Never:** anything a person did.
- **The queue** calls a library song `<edition>.<number>` (an edition is explained in [7](#7-versions-copies-failures)).
  A queue that was kept before there was a library keeps its shuffled order when its songs get numbers.

## 3. The tables

The SQL below runs. A name is an example, a shape is meant; once the code stands, the code holds and this section goes.

```sql
-- library.db. Times: milliseconds since 1970, UTC. Keys and sort texts are made in Python, never by SQL (its lower() knows ASCII only).
-- The number of the form, and the tables "library" (edition, writes_from, reads_from, names_by, rewritten) and "step", are the store's
-- own and stand in smp/library/files.py. What follows is the first step of a Form there, with the mark 1397575756 ("SMPL").

-- FACT: where things lie
CREATE TABLE root (
  id INTEGER PRIMARY KEY AUTOINCREMENT, path BLOB NOT NULL, volume TEXT NOT NULL DEFAULT '', number TEXT NOT NULL DEFAULT '',
  away INTEGER,                      -- since when; NULL: here. One row for a whole drive
  scanned INTEGER) STRICT;
CREATE TABLE folder (
  id INTEGER PRIMARY KEY AUTOINCREMENT, root INTEGER NOT NULL REFERENCES root, rel BLOB NOT NULL, key BLOB NOT NULL,
  changed INTEGER, UNIQUE (root, key)) STRICT;
CREATE TABLE file (
  id INTEGER PRIMARY KEY AUTOINCREMENT, folder INTEGER NOT NULL REFERENCES folder, name BLOB NOT NULL, key BLOB NOT NULL,
  size INTEGER NOT NULL, changed INTEGER NOT NULL,
  missing INTEGER,                   -- since when its folder was read whole and it was not in it
  read_by INTEGER NOT NULL DEFAULT 0, -- by which way it was read; older than today's: read again when there is time
  codec TEXT NOT NULL DEFAULT '', rate INTEGER, channels INTEGER, bits INTEGER, bit_rate INTEGER, frames INTEGER, packed INTEGER,
  sound BLOB,                        -- the key into derived.db, once measured
  fault TEXT NOT NULL DEFAULT '', UNIQUE (folder, key)) STRICT;
CREATE INDEX file_like ON file (frames, packed);
CREATE INDEX file_sound ON file (sound) WHERE sound IS NOT NULL;

CREATE TABLE song (                  -- what all the listener's work hangs on
  id INTEGER PRIMARY KEY AUTOINCREMENT, file INTEGER NOT NULL REFERENCES file, part INTEGER NOT NULL DEFAULT 0,
  begins INTEGER, ends INTEGER,      -- frames; NULL: the file's own
  added INTEGER NOT NULL, UNIQUE (file, part)) STRICT;
CREATE TABLE song_was (old INTEGER PRIMARY KEY, now INTEGER NOT NULL REFERENCES song ON DELETE CASCADE) STRICT;  -- two made one

-- FACT: what the file said
CREATE TABLE said (
  song INTEGER PRIMARY KEY REFERENCES song ON DELETE CASCADE, title TEXT, artist TEXT, album TEXT, album_artist TEXT,
  track INTEGER, tracks INTEGER, disc INTEGER, discs INTEGER, date TEXT, original TEXT, compilation INTEGER, comment TEXT,
  title_sort TEXT, artist_sort TEXT, album_sort TEXT, album_artist_sort TEXT,
  names TEXT,                        -- the lists as the core gives them: artists, album artists, genres, composers
  cover TEXT) STRICT;                -- kind and size of the one inside, no bytes

-- OWN: NULL: not edited. '' or -1: emptied on purpose
CREATE TABLE edit (
  song INTEGER PRIMARY KEY REFERENCES song ON DELETE CASCADE, title TEXT, artist TEXT, album TEXT, album_artist TEXT,
  track INTEGER, disc INTEGER, date TEXT, compilation INTEGER, comment TEXT, names TEXT, changed INTEGER NOT NULL) STRICT;
CREATE TABLE own (
  song INTEGER PRIMARY KEY REFERENCES song ON DELETE CASCADE,
  liked INTEGER,                     -- since when
  rating INTEGER CHECK (rating BETWEEN 0 AND 100), plays INTEGER NOT NULL DEFAULT 0, skips INTEGER NOT NULL DEFAULT 0,
  last INTEGER, changed INTEGER NOT NULL) STRICT;
CREATE INDEX own_liked ON own (liked) WHERE liked IS NOT NULL;
CREATE INDEX own_plays ON own (plays, song);
CREATE INDEX own_last ON own (last) WHERE last IS NOT NULL;
CREATE TABLE play (at INTEGER NOT NULL, song INTEGER NOT NULL REFERENCES song ON DELETE CASCADE, heard INTEGER NOT NULL,
  PRIMARY KEY (at, song)) STRICT, WITHOUT ROWID;
CREATE INDEX play_song ON play (song);

-- names. These rows last: pictures, hearts and the listener's joins hang on their numbers. An empty one goes only if nothing does
CREATE TABLE artist (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, sort TEXT NOT NULL, key TEXT NOT NULL) STRICT;
CREATE TABLE artist_own (artist INTEGER PRIMARY KEY REFERENCES artist ON DELETE CASCADE, liked INTEGER) STRICT;  -- OWN, apart, so that copy and form check count it
CREATE INDEX artist_key ON artist (key);      -- not unique: two artists may share one
CREATE INDEX artist_sort ON artist (sort, id);
CREATE TABLE artist_word (                    -- OWN: "Join These" and "These Are Two"
  key TEXT NOT NULL, song INTEGER NOT NULL DEFAULT 0, artist INTEGER NOT NULL REFERENCES artist,  -- song 0: wherever the key stands
  PRIMARY KEY (key, song)) STRICT, WITHOUT ROWID;
CREATE TABLE album (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, sort TEXT NOT NULL, key TEXT NOT NULL,
  artist INTEGER REFERENCES artist, year INTEGER, compilation INTEGER NOT NULL DEFAULT 0) STRICT;
CREATE TABLE album_own (album INTEGER PRIMARY KEY REFERENCES album ON DELETE CASCADE, liked INTEGER) STRICT;      -- OWN
CREATE INDEX album_key ON album (key);
CREATE INDEX album_sort ON album (sort, id);
CREATE TABLE genre (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE) STRICT;

-- SHOWN
CREATE TABLE shown (
  song INTEGER PRIMARY KEY REFERENCES song ON DELETE CASCADE, title TEXT NOT NULL, artist TEXT NOT NULL,
  album INTEGER REFERENCES album, track INTEGER, disc INTEGER, year INTEGER, length INTEGER,
  by_title TEXT NOT NULL, by_artist TEXT NOT NULL, by_album TEXT NOT NULL) STRICT;
CREATE INDEX shown_title ON shown (by_title, song);
CREATE INDEX shown_artist ON shown (by_artist, by_album, disc, track, song);
CREATE INDEX shown_of_album ON shown (album, disc, track, song);
CREATE TABLE credit (                         -- role 0 artist, 1 album artist, 2 composer, and room for more
  song INTEGER NOT NULL REFERENCES song ON DELETE CASCADE, role INTEGER NOT NULL, place INTEGER NOT NULL,
  artist INTEGER NOT NULL REFERENCES artist, written TEXT, PRIMARY KEY (song, role, place)) STRICT, WITHOUT ROWID;
CREATE INDEX credit_artist ON credit (artist, role, song);
CREATE TABLE song_genre (song INTEGER NOT NULL REFERENCES song ON DELETE CASCADE, genre INTEGER NOT NULL REFERENCES genre,
  PRIMARY KEY (song, genre)) STRICT, WITHOUT ROWID;
CREATE INDEX genre_song ON song_genre (genre, song);
CREATE VIRTUAL TABLE words USING fts5 (title, artist, album, rest, content='', contentless_delete=1,
  tokenize="unicode61 remove_diacritics 0 categories 'L* M* N* Co S*'", prefix='1 2');

-- OWN: playlists
CREATE TABLE list (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, rule TEXT, place INTEGER NOT NULL,  -- rule: NULL for a frozen one
  made INTEGER NOT NULL, changed INTEGER NOT NULL) STRICT;
CREATE TABLE entry (id INTEGER PRIMARY KEY AUTOINCREMENT, list INTEGER NOT NULL REFERENCES list ON DELETE CASCADE, place INTEGER NOT NULL,
  song INTEGER REFERENCES song ON DELETE SET NULL,
  was TEXT, UNIQUE (list, place)) STRICT;      -- words and path: written when the song is cleared away, or an import finds no song
CREATE INDEX entry_song ON entry (song) WHERE song IS NOT NULL;
```

With step 7, each a new table and nothing touched. Groups have [no limit for each song](Library.md#groups), and
[bookmarks](Library.md#bookmarks) are the listener's own work:

```sql
CREATE TABLE grp (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, place INTEGER NOT NULL,
  heading TEXT NOT NULL DEFAULT '') STRICT;     -- the listener's own category; a song is in as many groups as it likes
CREATE TABLE bookmark (id INTEGER PRIMARY KEY AUTOINCREMENT, song INTEGER REFERENCES song ON DELETE CASCADE,
  episode TEXT,                                 -- feed and identity of a podcast's episode that is no file yet
  at INTEGER NOT NULL, name TEXT NOT NULL DEFAULT '', colour TEXT,  -- milliseconds from its beginning; NULL: the theme's own
  made INTEGER NOT NULL, changed INTEGER NOT NULL, CHECK ((song IS NULL) <> (episode IS NULL))) STRICT;
CREATE INDEX bookmark_song ON bookmark (song, at) WHERE song IS NOT NULL;
CREATE TABLE grp_song (grp INTEGER NOT NULL REFERENCES grp ON DELETE CASCADE, song INTEGER NOT NULL REFERENCES song ON DELETE CASCADE,
  at INTEGER NOT NULL, PRIMARY KEY (song, grp)) STRICT, WITHOUT ROWID;
CREATE INDEX grp_song_of ON grp_song (grp, song);
CREATE TABLE picture (                         -- OWN. Never the bytes: a file named by its content
  id INTEGER PRIMARY KEY AUTOINCREMENT, content BLOB NOT NULL UNIQUE, kind TEXT NOT NULL, width INTEGER, height INTEGER,
  bytes INTEGER NOT NULL, origin TEXT NOT NULL DEFAULT '', licence TEXT NOT NULL DEFAULT '') STRICT;
CREATE TABLE picture_at (                      -- 0 with the library, 1 beside the songs, 2 in a file. The same picture may lie in several
  picture INTEGER NOT NULL REFERENCES picture, place INTEGER NOT NULL, at BLOB NOT NULL, PRIMARY KEY (picture, place, at)) STRICT, WITHOUT ROWID;
CREATE TABLE picture_of (                      -- subject 1 song, 2 album, 3 artist, 4 group, 5 list. place 0 is the first
  subject INTEGER NOT NULL, id INTEGER NOT NULL, place INTEGER NOT NULL, picture INTEGER NOT NULL REFERENCES picture,
  PRIMARY KEY (subject, id, place)) STRICT, WITHOUT ROWID;
```

```sql
-- derived.db
CREATE TABLE sound (                           -- key: BLAKE2b of hash, codec, rate, channels, frames. Never of a file that gave no frames
  key BLOB PRIMARY KEY, hash BLOB NOT NULL, measured_by INTEGER NOT NULL, whole INTEGER NOT NULL, frames INTEGER NOT NULL,
  loudness REAL, peak REAL NOT NULL, mixture REAL NOT NULL, used INTEGER NOT NULL) STRICT;
CREATE TABLE sound_part (                      -- waveform, line, voice, blocks, beats: each read by itself
  key BLOB NOT NULL REFERENCES sound ON DELETE CASCADE, part TEXT NOT NULL, form INTEGER NOT NULL, data BLOB NOT NULL,
  PRIMARY KEY (key, part)) STRICT;
CREATE TABLE album_sound (album INTEGER PRIMARY KEY, members BLOB NOT NULL, loudness REAL, complete INTEGER NOT NULL) STRICT;
CREATE TABLE cover (file INTEGER PRIMARY KEY, source INTEGER NOT NULL, at BLOB, folder_changed INTEGER NOT NULL, content BLOB) STRICT;
```

- **Numbers that somebody is told are never given again** (`AUTOINCREMENT`): without it SQLite gives a deleted row's
  number to the next one, and a kept queue then names another song.
- **All plays are kept** (lead; the page before kept a thousand): ten years of 20,000 plays are 4.3 MB, no list reads
  them, and what was not kept can never be shown. A switch "Remember What I Play", on, and "Forget" beside it.
- **Places in a playlist** lie far apart, so a move is one row. After some twenty moves into the same gap that one list
  is numbered anew; that function comes with the first version.
- **Not in it, on purpose:** a column "last seen", a JSON of everything, a table of (song, field, value).

What comes later is a new table or a column that may be empty, and touches nothing that stands: tag writing, lookups,
moods, lyrics. An episode of a podcast becomes a song only when it is saved as a file. Rehearsed before the
first form is fixed: a part of a file, a mood, a saved rule with a field nobody knows.

**The core says by which way it read a file** (`read_by`, as `measured_by` for measuring). Whatever it learns to read
later means reading every file once more, so it learns what we know of now before the first scan: packed bytes, loudness
tags, rating, mood, MusicBrainz numbers, whether there are lyrics.

## 4. Artists, albums and words

- **One module of ours makes every key and every text to sort or search by:** `smp/library/names.py`, built `[~]`.
  SQLite's own folding knows ASCII, or misses. Each Chinese or Japanese sign is a word of its own, so 夜空 is found in
  星の夜空へ, which neither of SQLite's own ways does. The rule has a number (`RULE`, kept as `names_by`; Unicode's own
  number is part of it); a new one makes keys and search again in idle time.

  | One name | Two names |
  | --- | --- |
  | Beyoncé, BEYONCE; RØRY, Rory; Ævi, Aevi; Straße, STRASSE | ガラス and カラス: a voicing mark makes another word |
  | AC/DC, AC-DC, acdc; Jay-Z, Jay Z; t.A.T.u., Tatu | 4:44 and 444, 1.5 and 15, C# and C |
  | The Beatles, Beatles, "Beatles, The" | A Perfect Circle and Perfect Circle: only "The" does not count |
  | "&", "+", "and" between two words; A$AP, ASAP; P!nk, Pink | C++ and C; ❤ and 💔 |
  | Ёлка, Елка | Й and И, Ї and І: letters of their own |
  | Işın, IŞIN, isin: nobody can tell from a capital I which one it was | |
  | Hiragana and katakana, wide and narrow | small and large kana; old and new Chinese signs (愛, 爱) |
  | Arabic and Hebrew with and without vowel signs; أ ا, ي ی ى, ك ک, ة ه | پ and ب |
  | Hindi ज़ and ज: the dot is left out as often as written | Bengali ড় and ড |

  What L3 to L6 hold to: every word of a tag and every file name goes through `mended` first ("BeyoncÃ©" is right
  again, and no text breaks the database); `words(name, reading)` keeps both; a column is asked with `title :
  (question)`; an empty question means everything. The module does not part a credit ("feat.", a comma) and does not
  take version words from a title: for that one has to know the library's other names, so it is L3's.
- **The order:** signs, numbers by their value, Latin, Greek, Cyrillic, Armenian, Hebrew, Arabic, India, Thai and its
  neighbours, Georgian, Ethiopic, Khmer, kana, Chinese, Korean. "The", "A" and, before a vowel, "An" at the beginning do
  not count; "Die", "La" and "Los" do, for they are words in other languages ("Die Another Day"). The file's sort tag
  decides where there is one: without it a Japanese name stands by its first sign, a Chinese one by radical and strokes,
  never by its sound.
- **Every language and every sign works,** in tags, file names, search, sorting, groups, bookmarks, lists and exports
  (operator, 2 January 2027). Names are kept as they were written and only the keys are folded. Languages without spaces
  between words (Thai, Lao, Khmer, Burmese) are searched sign by sign like Chinese and Japanese; Korean by its
  syllables; Arabic and Hebrew are found with and without their vowel signs, and each name runs in its own direction
  while the list keeps its own. No text is cut inside a sign that is made of several, and a system without a fitting
  font is asked for one, never shown as boxes without a word. Marks and signs belong to a word in `words` (its
  `categories`): SQLite's own choice cut Hindi, Tamil, Bengali, Thai, Khmer and Burmese words at their vowel signs and
  found no emoji (tried on 30 names, `.artifacts/evidence/audits/player/20270102_library/trials/every_script.txt`).
  Before that the module brings every text into one form, so that é is one sign however it was written. One table of
  names from every script, with emoji (`tests/_names_of_every_script.py`), goes through every door: tag, file name,
  pipe, search, sort, list, playlist file, export.
- **Artists and albums are rows that last:** pictures and hearts hang on them. Which spellings are one artist the module
  decides ([the rules](Library.md#52-artwork-and-metadata)), and the listener's "Join These Artists" and "These Are Two"
  stand above it. A join changes no file and can be taken back.
- **An album** is the same title and the same album artist; without an album artist, the same title in the same folder.
  When a disc and track come twice, they are two editions, parted by folder, with the format beside the name. If a retag
  moves most of its songs, the row goes with the most of them and keeps its picture. "Deluxe" stays part of the title.
  "Put These Together" and "Keep These Apart" are edits of the songs' album and album artist.
- **The search index** holds title, artist, album and the rest of the words, nothing of lyrics.

## 5. Reading a list

- **The process holds a list as its order of numbers** (0.8 MB for 100,000 songs), made once for each filter and order,
  about eight at a time. A window asks for "rows 42,000 to 42,100 of view 7": 0.2 ms at any depth, where `OFFSET` needs
  862. Only so can a scroll bar jump, letters stand at the side, a range be taken with Shift, a song keep its place
  after a change, and "play this list" go over the pipe without a path. Pages by key are not needed.
- **Over the pipe** go pages of about 100 rows (11 kB), a view's number, its length, where the letters begin, and after
  a change "view 7 is at revision 12, your first row is now at 41,998". Never a whole order, a database handle or SQL.
- **Each subject declares the fields one can ask for** ([query fields](Track_Data.md#query-fields-and-saved-filters)):
  one list for search, filters, sorting and saved rules.
- On the disk stand the orders by title and by artist, and no other: any other is made in 70 ms.
- **The bar** at 100,000 songs on the hard disk, beside a scan: a page under 20 ms, a search under 50, and the thread
  that decides never held for more than 5.

## 6. Scanning

**Only what somebody chose,** and when they ask or, if the setting says so, at the start. The chosen folders are data of
the library; the [settings](Player_Settings_Store.md) hold only how to look. Else an imported setup would change what
the library holds.

1. *Walk:* names, sizes and dates of all folders. The window has the count at once, and songs by their file names.
2. *Read* what is new or changed, folder by folder, what is in sight or queued first.
3. *Albums* of the folders that are done.
4. Covers when a row is seen. Nothing is measured.

- **When is a song missing?** Only when its folder was read whole and without an error, in a library folder that is
  proven to be there: it answers, its volume's number is the known one, and it is not suddenly empty. A drive that is
  gone and a folder that was deleted give the same error, so the library folder itself is asked. If more than a tenth of
  a library folder's songs, and more than fifty, would go at once, nothing is marked, and the library says so and asks.
  Everything else is *away*: one row, grey songs.
- <a id="away"></a>**An unplugged drive greys its songs and deletes nothing** (operator, 2 January 2027). They stay
  where they are in lists, playlists and search. Who presses Play on one gets our own popup: which song, which drive
  ("Music (E:) is not connected"), that nothing was removed and that it will play again once the drive is back, with Try
  Again. One that is missing though its drive is there says so in the same way, with Find It. The queue goes past such a
  song by itself with one quiet line, because nobody pressed anything. When the drive comes back the system says so, and
  the songs light up without a scan.
- **It yields.** Its thread steps back for processor and disk. While music plays from the same drive it reads one file
  at a time. It stops within 100 ms, and a folder on a drive that hangs is left behind on a thread of its own.
- **It wakes no drive by itself:** network and removable ones are looked at only when asked. Lists and hearts never
  touch a music drive.
- **Links:** a Windows junction looks like a folder, so every link's target is looked up and left out if it lies in any
  library folder. **Files only in the cloud** are listed by name and fetched when they are played.
- **A file that cannot be read** is a row with its reason, and is not tried again before it changes.
- **Nothing changed means nothing written.** A folder's date does not tell of a changed file, so sizes and dates are
  compared (150 ms for 100,000).
- **No watcher at step 6.** Later an option for local drives, and then only as a hint which folder to look at again.
- **Writing:** batches of 500, the log cut back every 64 MB and wholly at the end; in an empty library the orders are
  made last. That takes it from 232 songs a second to several thousand.
- **The core** reads a first piece of 64 KB in place of 256, and gives the length of an MP3 without notes as an estimate
  that is marked; today it reads such a file whole, which would be hundreds of GB for an old collection.

`sources/folder_source.py` is not used for this: one error ends its whole scan, and a folder that is gone is an empty
answer. The walk of `smp/host/files.py` is, for both.

## 7. Versions, copies, failures

- **Three numbers, because our products are updated apart:** the form, the oldest form whose programs may still *write*
  here, and the oldest that may *read*. A new table or column raises only the first, and an older Dashboard goes on
  beside a newer player. So, from the first day: no `SELECT *`, no `INSERT` without its columns, no `INSERT OR REPLACE`,
  which would delete what the older program does not know.
- **A file is never changed into another form; another file takes its place** (`_renew` in `smp/library/files.py`
  `[~]`). Twice the space is asked for, the journal goes into the old file, `library.db.next` is made from it, changed,
  checked (also that every OWN table has as many rows), flushed, and put in its place in one move of the system. The one
  before gets its name among the copies first. A new library, a copy given back and a file without its empty pages go
  the same way. Killed before any line of it, the old one or the new one was there, whole (323 kills).
- **At the start** are checked: what kind of drive it is, our own lock (`library.lock`, beside the one of the music's
  process, because this one lies with the files), the first hundred bytes with the form and the length, and the two
  numbers above. Not the pages: that takes seconds. They are looked through afterwards, table by table between two
  questions, and only when the last end was none.
- **A copy once a week** if anything of the listener's has changed, when the last window closes or in idle time
  (`VACUUM INTO`, 4 s; SQLite's stepwise backup never ends beside a writer). Three are kept, and three of those made
  before something big, all in `copies` beside the library. They are numbered, because a clock can be put back, and a
  copy has its name only when it is whole. The weekly one is given up when somebody asks for something meanwhile, and
  made in the next quiet moment. With it an **export a person can read:** everything OWN as lines of JSON, each song by
  path, words and the outside of its sound. It moves a library to another computer, and it takes the place of files of
  ours in music folders, of which there are none.
- **Giving a copy back** makes a new *edition* (a random word in the file), so a kept queue and `derived.db` know that
  the numbers may now mean other songs.
- **Each failure is its own answer** with a sentence for the listener (`SENTENCES` in `smp/library/files.py` `[~]`, the
  one place for them), and a file that could not be read is never written over.
  - *Broken:* kept among the copies, never deleted or offered; the good copies are offered with their date and what they
    lack, or an empty library. *Gone, though copies are there:* the same. Never an empty library without a word.
  - *Full:* the scan stops and says so; what a hand did stays first in the row and is tried again until it is written.
  - *Held by another program:* three seconds of patient tries, then "cannot be written just now", never "broken".
  - *Newer, on a network drive, its drive off, open in another of our programs, no room for a new form:* refused, each
    with what one can do, and nothing is changed.
  - *A drive that goes and comes back:* everything is let go of, the lock too, and opened anew, by itself; what a hand
    did waits first in the row. "Damaged" is said only of a file that was opened anew and read through, never because an
    old copy is bad, and it is known at the next start. A search index or anything else that `Form.make_again` can make
    is made again.
  - *Another library in its place:* an act is meant for the edition its caller knew, and is refused on another.
  - *The player closes before a hand's act could be written:* it is lost, and the listener hears how many.
  - *`derived.db`* never keeps the library shut: broken, it is put aside and begun anew; a newer program's is left
    alone, and ours lies beside it as `derived.older.db`.
- **"Clear Missing Songs" is the one act that destroys work.** It says what hangs on them (12 hearts, 3 playlists),
  leaves their words in the playlists, makes a copy first, and never offers songs that are only away.
- No path, title or play in a log.

## 8. Small pictures

The core makes none, the music's process loads no picture reader, and no row may decode. So a **short-lived worker of
the process** with Qt's picture reader alone makes them: three sizes, JPEG, once, named by the content, with a ceiling
in bytes. A damaged picture then ends a worker and not the music. Needed in step 7.

## 9. Order, each with its proof

Each is merged by itself, behind `--smp`, after its audit. Tests of the database run [on the D:
root](Workspace.md#33-persistence-layout-and-initial-db); where there is none (GitHub, Linux), small cases run in a
temporary folder there, or the safety tests would never run on Linux.

| Piece | What | After | Proof, and its control |
| --- | --- | --- | --- |
| L0 `[~]` | The core build: packed bytes, the tags above, `read_by`, the small first piece, the estimated length ([what it tells](06_Audio_Core_Design.md#what-a-file-says-of-itself)). On main since 2 January | | bytes read by 200 made-up files of every format under a ceiling (`tests/test_smp_probe.py`): the core of ABI 20 takes twice as much; each kind of tag in `native/audio/tests/probe_test.cpp` |
| L1 `[~]` | The module of names: keys, sorting, search words, natural order, paths as bytes | | the cases of the [sorting lessons](Library_Sorting/Library_Sorting_Lessons.md), 夜空, Ævi, Straße, and the [table of every script](#4-artists-albums-and-words); a path that is no text comes back; SQLite's own folding and its own choice of signs fail the table |
| L2 `[~]` | The store: opening, forms, migrations, copies, giving back, threads 2 and 3, refusals, the [brake on writing](Workspace.md#write-brake) | | killed in the middle, full, held, newer, broken, on a network drive; a migration that loses one row is refused; a scan that writes in a circle is stopped and named, and a heart given meanwhile is kept |
| L3 | The tables and the one function that makes SHOWN | L1, L2 | dropped and made again, it is the same; a rescan leaves an edit; joined and taken back; a field left out of the function is found |
| L4 | The scanner. It begins with a question whose answer its own thread can wait for, and names songs to the brake by their path, never by a new number | L3; L0 for rule 2 | the table in [2](#2-a-song-and-how-it-is-known-again) row by row; a library folder gone, empty, on another volume marks nothing; the second scan writes 0 bytes |
| L4a | Writing tags (operator, 2 January 2027: after the scanner, before playlists). First its design: TagLib in the audio core, each write one transaction with its journal, its backup and its undo, what happens to a song that plays meanwhile, and which field each format takes. [What it must keep](Library.md#52-artwork-and-metadata) | L4 | on the copy of real music: the sound's own hash is the same before and after; everything nobody asked to change is still there; killed at any moment the file is the old or the new one; Undo gives it back to the byte; the scanner knows the song again; a song that is read only, open elsewhere or unplugged says so and is whole |
| L4b | Artwork: the order in which a picture is looked for, and the listener's [three places](Library.md#save-artwork) for one they choose | L4; Embed In File after L4a | each place against an album, a mixed folder, a taken name, a read only folder and a file in use; the other two places stay the same to the byte |
| L5 | Views and search. It begins with two things the store does not have: a newer question that takes the place of an older one (each letter typed into the search), and a revision for lists | L3 | the [bar](#5-reading-a-list); the same row stays under the eye after a change; `OFFSET` fails it |
| L6 | Playlists, hearts, ratings, plays, groups, bookmarks, clearing, M3U8 both ways, the export | L5 | 1,000 random moves equal a plain list; a cleared song leaves its words; a bookmark outlives a move and a retag |
| L7 | In the process: words of the pipe, the queue from a view, counted plays, the queue's file in two | stage A, L4 to L6 | two windows, one change; a queue of 100,000 within 20 ms on the thread that decides (today 160, and 9 MB written for each song added) |
| L8 | Measurements kept, an album's loudness, "Prepare My Music" | L2, L7 | the two files of one hash get two rows; `derived.db` deleted loses nothing of the listener's |
| L9 | SQLite and its search in the player's build, and in no other | L2 | the built player finds 夜空; the Screensaver has no `_sqlite3` |

**For L4, what a look at a file tells** (audit of the audio core, 2 January,
`.artifacts/evidence/audits/player/20270102_audio_core_22/`): a length it marks as guessed (an MP3 without notes, bare
AAC) can be a third too short or two thirds too long, so the list shows it as about so long until `Measure` has the true
one. A look can promise a cover that then does not come, where the file is damaged inside it: that is no error of the
scan. Most files cost 100 to 300 KB of reading, MP3s with a changing rate and no notes 580 to 700, Ogg with a large
cover up to 800.

L0, L1 and L2 can begin side by side; L0 goes into one build with [the one before the settings
store](Player_Settings_Store.md#the-core-build-before-b). L3 is audited before anything real is scanned. **The
operator's own library is scanned for the first time when L4, the copies and the export stand,** into a store on D:
([when it may leave it](Workspace.md#from-d-to-c)), and how well rule 2 tells real songs apart is counted there, with
their yes. Before that a copy of it on D: serves (operator, 2 January 2027: a copy "for experiments with
destructive and changing writes/alterations/tags"; its place is in the local handoff): the scanner runs over some 3,700
real songs as soon as it stands, and songs there are retagged, renamed, moved and spoilt on purpose. Their own folder is
only read, to copy a part again.
