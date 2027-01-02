# The music's process: design

## Summary

How the process that holds the player's music is built: what runs in it, how it is started and stays the only one, what
goes over its pipe, what every window of ours has instead of a player, and what happens when something dies. It is step
5 of [the plan](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates). The decisions
stand in [Hosts](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026) and
[Re-entry](Reentry.md#2a-one-player-per-user-session); this page holds the shape that follows from them.

## Index

- [Scope and status](#scope-and-status)
- [1. The parts](#1-the-parts)
- [2. Starting, and never two](#2-starting-and-never-two)
- [3. The pipe](#3-the-pipe)
- [4. Inside the process](#4-inside-the-process)
- [5. What a window has](#5-what-a-window-has)
- [6. What is kept](#6-what-is-kept)
- [7. When something goes wrong](#7-when-something-goes-wrong)
- [8. Order, each with its proof](#8-order-each-with-its-proof)
- [9. To be shown first](#9-to-be-shown-first)

## Scope and status

Lead, 2 January 2027. Stage A is built `[~]` (`smp/host/`, `core/music_link/`), the rest is designed. An auditor of
complex work set the design against today's code the same day, with trials: the shape held, and what the first version
must be able to say was completed here (`.artifacts/evidence/audits/player/20270102_plan_against_code/`). A second one
read the built stage A (`.artifacts/evidence/audits/player/20270102_music_process_code/`): what it found is mended, each
with its test. Everything of it stays behind `--smp` ([the
gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)).

## 1. The parts

What a shipped product uses as well stands in neither of these folders: [the
rule](Reentry.md#one-feature-some-products).


| Part | Where | Loads |
| --- | --- | --- |
| The process | `smp/host/` | QtCore and QtNetwork, the audio core. Never QtGui, QtQuick, QtWidgets, numpy, the engine, `SettingsManager` |
| The queue | `smp/host/`, plain Python | Nothing of Qt: its tests need no process and no event loop |
| The language of the pipe: frames, message names, the basic set, versions | `core/music_link/` | The standard library only. Both sides import it, so neither can speak another dialect |
| The client | `core/music_link/` | QtCore and QtNetwork. Nothing of `smp/`, no codec, no database |
| The reader of the Visualizers' ring | `core/music_link/`, from stage D on | What it loads today in `smp/audio/` (`ring.py`, `ring_layout.py`, `visualizer_sound.py`). It needs nothing of the core, and the Screensaver's Visualizer must have it |

`core/music_link/` is the thin side of the wall: all that a program without a player needs, and the only thing of the
player that the Screensaver's import list may name
([2C](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)). A test holds each import list, with a control
that breaks it. **Until the gate opens no build contains it:** it is skipped and refused like `smp`
(`tools/build_layout.ps1`, `tools/frozen_build_audit.py`), for the service catalogue names it and the compiler follows
every name.

## 2. Starting, and never two

1. A window that needs something from it asks [the client](#5-what-a-window-has). It tries the pipe once.
2. Nobody there, and this program may start one (a field of `core/product.py`: Dashboard and player yes, Screensaver
   no): it starts the program with the one argument for it. From source that is `main_player.py --smp --music`,
   whichever app asks; in a build it is the asking app's own program file, so that Windows lists it under the app. The
   argument is answered above the imports of a main file, as a worker's is (`importing_parents_main`), before anything
   of Qt, the engine or settings loads.
3. The new process takes the **lock**: one byte far behind the end of `music.lock` in the library's standard folder
   (`msvcrt.locking`, `fcntl.flock`), held for its life. The system lets go when it dies. The file's text says who holds
   it: process, session, product, version. The locked byte leaves that text readable for everybody. Where the folder
   cannot be written, the lock is a file of the same realm in the user's temporary folder (Linux: the runtime folder).
   The text also names the songs that are being opened or measured, so a process that dies over one leaves its name.
4. Taken already: it ends at once, with an exit code that says so. The client keeps the handle of what it started and
   hears that code: taken, refused with a reason, or broken. So no window says "starting" for ever.
5. It has the lock: it removes a dead server's socket file (Linux), listens, and then says in [the link between our
   apps](../../../core/running_apps.py) that it is there (role `Music`). It signs off there only after it has let go of
   the lock. Both pieces of news make a waiting client try once more. No timer and no repeated attempts.

- **A wish that comes while it ends** takes the end back: the song fades in again and nothing has to start.
- **Whoever waits hears more than that:** a start that ended because its app was held up for ten seconds is made again,
  and one that cannot be reached for 15 s "does not answer", as a process that hangs does
  ([7](#7-when-something-goes-wrong)).
- **Nobody came:** ten seconds without any window after the start count as the last window gone. Else a starter that
  dies before its hello would leave it there for good. One single shot, for the start alone.
- **It outlives its starter.** Outside any job (`CREATE_BREAKAWAY_FROM_JOB`) and without Linux' death signal. Windows
  does not always say when a job refuses that, so the process asks afterwards (`IsProcessInJob`) and the log says what
  it found. [`worker_lifetime`](../../../core/process/worker_lifetime.py) is not used, and the supervisor of the workers
  does not know it.
- **`current_product()` in it** says the starter's product. Nothing in the process may ask it: the player's store and
  the library have one place, whoever started it.
- **<a id="silent"></a>Silent or not is decided once, at the start,** as for the app's own sounds
  (`core/audio/admission.py`). It plays into memory on a hidden desktop of ours, and when its starter was told to: the
  client hands on what the app has understood of that argument, never the word. The rule is the one of the app's own
  sounds (`hushed`). Only otherwise does it load the module that can open a device. So a hidden run of ours
  that presses Play stays silent.

## 3. The pipe

One local server, `SRPSS-music.<realm>`, for the same user only. Each message is a length of four bytes and JSON in
UTF-8, at most 1 MB. What is longer goes in parts under one number, a wish with ten thousand files as well as an answer.
Pictures never go over it: a cover is named by its file in the cache, the Visualizers' sound by its ring.

| | |
| --- | --- |
| Hello, from both | the basic set's number (1, for ever), the number of the full language, the app's version, product, process, session; from the music's process also **the name of this run**, made up at random. Every number below counts only together with it, so a new process is never taken for a late old one |
| A wish | `n`, the sender's own rising number; `do`; its values; `seen`, where it needs one |
| "Come forward", a wish | with what shall be shown, the player or the displays. The process passes it to the other window that can show it, which its hello says, and brings back that window's answer, done or refused with the reason; with none there it is refused. The Screensaver may not ask. The asker lets that program take the foreground (`AllowSetForegroundWindow`), so it is told its process number |
| Its answer | the same `n`, done or refused, and the reason in a sentence a user can read |
| The state | whole, numbered, newest wins; also who shows the player's window now (product and process number), or nobody: that window says so itself, and the end of its connection takes it back. So the one that gives way hears that the other stands; sent when something changed, never while a song simply plays |
| News that must not be lost | numbered apart: a song ended, failed, was left out. A window says the last number it has, and gets what followed |
| "Make room", a wish | from a newer app. Answered at once; the process then goes at the next pause or change of song, and with `now` at once, for a newer app's wish that it does not know. Songs it is still looking for are waited for first, ten seconds at most, so they are in the queue the next one finds. The same where the last window closes |
| Volume, `mute`, `choose` | in the basic set beside play, pause, next, previous and seek. `choose` says which player our apps show and steer, ours or another's name; another one silences ours |
| The connected windows | in the state: product, process and what each can show. So an app knows whom it lets come to the front before it asks |
| "I close", a window's wish | with an answer. The app waits for it when it ends, one second at most. An app that fails leaves without the word, and then the music plays on |
| "I end", from the music's process | with its reason: the last window went, it makes room, the session ends, it was asked to; and `played`, whether music played by the listener's press, for only now is that known. Only an end without that word is a crash |

- **Basic set** ([what is in it](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)): all of the table,
  and fields are added and never change or go. Unknown fields are ignored, an unknown wish is refused with its reason.
- **The full language** has one number. Equal: everything. Not equal: the basic set, and [the newer one makes
  room](Reentry.md#2a-one-player-per-user-session). Its "I end" says whether music played by the listener's press, and
  the newer app hands that on to its own process as the press: then the song goes on by itself. It is a whole program
  start, so the gap is measured in a build. A window that is older hears "I end, I make room" and waits; it starts none
  of its own.
- **A wish says what shall be** (play, pause, this volume, this song), never "the other way round". The last one counts.
  Next and Previous are steps: they carry the song they step from, and the sender's own steps before them are counted
  in. **Previous** is the song's own beginning when more than three seconds of it were heard, and the song before
  otherwise, as in every player (lead, 2 January). One is refused only when **another** hand, or the song's end, has
  changed the song since. So three quick presses are three songs (Previous from the middle of one: its beginning and two
  songs back), and two hands at once are not two steps.
- **Every wish has an answer,** also one that fails inside. Its number is given when it is written to the pipe. An
  answer of another window ("come forward") is waited for by the process, ten seconds at most, and never blamed on the
  player.
- **A name of a file goes through unchanged,** in every writing and also where it is no proper text (half a pair on
  Windows, odd bytes on Linux). A face, the media controls and the log get a readable stand-in (`words.readable`).
- **In the full language** beside those: open, add, `song`, repeat, shuffle, a page of the queue, and entries taken out
  (`remove`) or put before another one (`move`). Entries keep their numbers, and a shuffled order is moved by neither.
- **A window that does not read** holds nobody up: of the state only the newest waits for it, and at 4 MB unread its
  connection is closed.
- **The Screensaver** gets the basic set and no more, whatever it asks. Paths come only from the Dashboard and the
  player.
- The place is worked out by every window from (place, moment, speed), as [the core gives
  it](06_Audio_Core_Design.md#how-python-is-woken). The moment is the system's own steady clock, which all processes
  share.

## 4. Inside the process

- **One thread decides:** its event loop owns the queue, the engine's commands, the connections and the state. It sleeps
  on the engine's event, the pipe and the system's messages, and has no timer while it rests.
- **A song that ends the process** (a decoder that crashes over it) is known to the next one by the lock's text. That
  one then gives the core nothing at all until a hand acts: song and place stand there, paused, with the sentence what
  happened. With two such songs every start would otherwise end over the one or the other, and nobody could open
  anything else. Play tries the song once more; by itself and by Next it is passed over until somebody picks it, and the
  text hands on all of them that nobody has tried since. A PC that loses its power leaves the same words, and its song
  is innocent, so nothing is lost by it either. An end as it should be blames no song.

- **Helpers:** one reads (walks folders, looks at files), one writes (what is kept), and on Linux one listens to the
  desktop from stage C on, because our D-Bus package blocks while it waits. Measuring runs on the core's own quiet
  thread. Reading what a file says of itself runs on the thread that asks, so the library's scanner has [a thread of its
  own](Library_Store.md#1-two-files-five-threads) that steps back. Nothing of these may hold up a command, another
  folder or the end: what nobody wants any more keeps its thread and nobody waits for it. Only the last write is waited
  for, before the lock goes, so that it cannot land on what the next process wrote.
- **On Windows one hidden top-level window,** made like ours that only hears messages
  (`core/windows/message_window.py`), but not as one of those: Windows tells them neither that the session ends, nor
  that the PC sleeps, nor that an installer wants the program closed. Without it an update would begin to delete the
  folder and then fail, and a sign-out would cut the song off unsaved. On Linux logind's `PrepareForSleep` and the end
  of the session say the same.
  - *Session ends, installer asks:* save, say "I end", go.
  - *Sleep:* an ordinary pause. Waking starts nothing.
  - *Media controls* (stage C) hang on the same window ([tried](#9-to-be-shown-first)).
  - *While it plays* it keeps the PC awake ([Hosts 8.7](Hosts.md#87-power-single-instance-and-files)).
- **`PlaybackService`** alone numbers the core's commands. At most 32 are on the way, for the core keeps its last 64
  answers: so none is ever lost, and a slider's places that wait are replaced by the newest.
- **`QueueController`:** the queue has a name made up at random, and each entry a number that never comes again in it,
  so one song twice is two entries. A song is a path and the library's own number for it, which stays empty until step
  6. The queue names where it came from, a kind and a value. Shuffled, each song's place comes from a starting number
  **and** the song's identity by a rule of our own, and what is kept is the entry, never an index ([why
  now](Library.md#54-shuffle-by)). Repeat, previous and the end of the list are its rules and have exact tests.
- The engine always has the song that plays and the next one, given early enough for a gapless join; whatever changes
  the next one replaces it by `next`. `Songs` in `tools/smp_player.py` shows how the core wants to be asked and what a
  refused `next` means. Its rules are taken over, its code is not.
- Measured numbers are kept in memory until the library has a place for them (step 6).
- **Its log** is a folder of its own, `logs/music`, and a start with `--fresh` leaves it alone while the music runs: two
  processes cannot write or turn over one file.
- **Ends, sleep, devices, crash:** as [Hosts
  says](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026) and [the core's
  page](06_Audio_Core_Design.md#8-device-changes).

## 5. What a window has

- **One client for each app,** an application service of its kernel (`APPLICATION_SERVICE_CATALOG`), leased by panes,
  cards and Settings. It outlives the displays and has no queue, no playing state and no library of its own.
- **Who leases on what.** A lease ends with the generation that took it, and today only displays and Settings visits are
  generations. Media's owner belongs to neither: on a display's lease the card and the Visualizer would be dead after
  the first rebuild. So the kernel admits one generation for the app itself, retired at its end, and Media and the
  player's window, Small and Full, lease on that.
- **Settings opened by itself** (`/c`, and before the first picture source) has no kernel today, so no client. Before
  the player's rows come (step 7) it gets a small one. It counts as a window of its app.
- **Where it stands is one field with seven values,** and the table of what leads from one to the next stands in
  `core/music_link/client.py`, each way with its test. What belongs to one connection goes with it (`connection.py`).
- It offers the newest state, `send(wish)` with its answer, and a signal for each. Without a process it says so in one
  word (none, starting, here, elsewhere, older, newer), and every face of the player shows that the same way.
- A face never waits for an answer: it shows the wish at once, and takes it back with the reason if it is refused.
- **The Media card** takes the player as one more provider of its one owner (`media_runtime.py`), chosen by the kind in
  the provider's descriptor. `BaseMediaController` as it is today does not carry it. To be added or said there, in stage
  D:
  - the maker asks the descriptor's kind, not the system;
  - no heartbeat: the owner does not start today without one of 30 s, and our player tells everything by itself;
  - Play while stopped is a wish for "play", where the owner sends no wanted state today;
  - a seek shows at once; a notice of the running time may wait a second today;
  - the cover comes as a file, not as bytes that are written to a file again;
  - whose the volume is: the descriptor says it (`media_volume_runtime.py` looks for a program's sound in the mixer);
  - the ring: the Visualizer's lease (`MediaPlaybackLease`) hands on only whether music plays, and gets the ring's name
    beside it, for `hear`.
- **The choice "our player"** stands in the music's own store and never in `widgets.media.provider`: an installed
  Dashboard without the player would read it there and show no music.

## 6. What is kept

| What | Where | Written |
| --- | --- | --- |
| Queue, its name and its source | `queue.json` in the library's standard folder | when it changed, at most every few seconds; flushed to the disk, for it can be long work of the listener's |
| Queue's name, entry, place, mute; volume and chosen player until the store exists | `place.json` beside it | pause, change of song, end, and once a minute while playing |
| The player's settings | [a store of their own](Player_Settings_Store.md), stage B | once for each finished gesture |

The standard folder, not a moved library's: that one may be on a drive that is off. One function of `storage_paths`
names it. Files are written whole and replaced (`core/utils/atomic_files.py`), and what a killed write left is removed
at the start. Each says the number of its form. A newer form than the process knows is left untouched: it begins with an
empty queue in memory and says so, and leaves its place alone as well. What could not be written is tried again, after
ten seconds and then after twice as long each time, and until then the state says that it is not kept. A file that
cannot be read is put aside, never overwritten. A place whose queue has another name is not used.

## 7. When something goes wrong

| What | What the listener notices |
| --- | --- |
| A window hangs or dies | nothing; the song goes on |
| The process dies | silence. The app that notices starts it once more, paused, with queue and place. A second death within a minute stays down and is shown |
| The process hangs | the sound plays on to the end of the next song (the core does not need Python). A wish without an answer after 5 s: the face says that the player does not answer, and offers to restart it. Nothing kills it unasked |
| The lock is held, but nobody answers | the same words and the same offer; the lock's text says which process it is |
| It cannot start (no module, an error) | the face says why, in a sentence |
| The library's folder cannot be written | it plays, and says that queue and place will not be kept |
| The pipe brings nonsense | that connection is closed, with one line in the log |
| No device, a file that is gone, a drive that sleeps | [the core's rules](06_Audio_Core_Design.md#9-failures), told in the state |

## 8. Order, each with its proof

Each stage is merged by itself, after its own audit. All proofs play into memory, each in a data folder of its own, on
the desktop of the tests. The *basic set* of the pipe's words is complete in stage A: a later version cannot teach it to
an earlier one.

- [~] **A. The process and its pipe.** Lock, pipe with the whole basic set, client, the app's own generation, the hidden
  window with sleep, sign-out, installer and staying awake, files and folders, play, pause, next, previous, seek,
  volume, queue and place kept, its log, its end. *Proof, each with its control:*
  - `[~]` twenty pairs started together leave one process and one engine; without the lock there are two;
  - `[~]` a made-up second window asks the first to come forward and hears that it did; asked with nobody there, or by
    the Screensaver, it is refused; the window that shows the player is killed, and the state says nobody;
  - `[~]` the starter is killed and the song goes on; in a job that forbids leaving it, the log says so; a starter that
    dies before its hello leaves nobody behind;
  - `[~]` the last window closes and it ends, also while it is busy; a window that comes during the end is served;
  - `[~]` killed in the middle of a write, queue and place are there, and the next run's state counts although its
    number is lower;
  - `[~]` twenty volumes and three Nexts in one write arrive; of two hands that step from one song, one is refused;
  - `[~]` a made-up older and newer version, each first and second, a hand-over with and without a song playing;
  - `[~]` a window that never reads; with every state kept for it the same test passes 4 MB;
  - `[~]` the displays are taken down and built again under a song, and the next press works;
  - `[~]` asked to close by Windows, a sign-out or an installer (the Restart Manager), it ends at once and has saved; a
    window that only hears messages is not asked by an installer. Linux: the signal to end, and logind's word for sleep;
  - `[~]` two data folders see nothing of each other; a hidden run that presses Play opens no device;
  - `[~]` one wake-up a minute while it plays, the save, and none while it is paused. Measured over 130 s and 60 s: the
    deciding thread turned twice for each of two saves, no state was sent; paused, no thread of the process woke at all.

  Where the proofs are: `tests/test_music_queue.py`, `_playback`, `_client`, `_link`, `_names`, `_process`,
  `_process_end` and `tests/test_linux_music_process.py`.
- [ ] <a id="after-the-second-audit"></a>**Left by the second audit of A** (2 January 2027,
  `.artifacts/evidence/audits/player/20270102_music_process_second_audit/`), each with the stage that has to settle it:
  - [~] *with B:* each file is a `KeptFile` of its own, with its own fault and its own newest record that is not written
        yet, and `Kept` is the two of them that belong together. What is in a record is its owner's: the store writes
        back what it does not know;
  - [ ] *before the library gives songs a number (L3):* `QueueController` takes that number in place of the path as what
    makes a song the same, so a kept shuffled order is thrown over when the number comes. What an entry's place was made
    from is kept with it;
  - [ ] *with C:* the queue that Open replaces is kept once, and one step brings it back
    ([Library](Library.md#54-shuffle-by)): a file of its own and a word of the pipe;
  - [ ] *before D:* an app that is to be silent (`hushed`) sends no Play, song or "open, play" to a process that is
    heard. It may find the listener's own on the same data folder;
  - [ ] *when it is next touched:* a folder that is added waits behind one whose drive gives no answer (Open does not).
- [ ] **Before B, one build of the audio core** that takes the table of devices and the sound's name and icon for the
      volume mixer ([what stands in it](Player_Settings_Store.md#the-core-build-before-b)). It needs nothing of A.
- [ ] **B. The player's settings store** ([design](Player_Settings_Store.md), in pieces with their proofs): the
      sound's setup, and what is remembered for each device.
- [ ] **C. The system's media controls** ([9](#9-to-be-shown-first)), MPRIS on Linux. *Proof:* one press is one command,
  also with three of our programs open; none while another player is followed.
- [ ] **D. The Media card, [Player Source](Media.md#player-drawer) and the Visualizer** hear the player, with [what
  Media's owner lacks](#5-what-a-window-has). Some days of work. *Proof:* the switch both ways; displays taken down and
  built again while a song plays.
- [ ] **E. The whole:** the name in the volume mixer, and the three programs started in all six orders and killed in
      turn.

Until D a small control program stands in for the face: `tools/`, text only, through the same client.

## 9. To be shown first

- [x] **Windows accepts media controls from a process that shows no window** (tried 2 January 2027): with a hidden
  top-level window our session stands in Windows' list with its title, and Play and Next pressed there arrive, on a
  thread of Windows' own, so they are handed on to the one thread that decides. A window that only hears messages is
  refused, and so is none at all. Python does it with `ctypes` alone, no new package. Trial:
  `.artifacts/evidence/media/media_controls/20270102_hidden_window/`. Not tried, because the operator's own player had
  the keys: a real key, and a session that says "playing".
- [ ] **The press that opens the device** ([rule](06_Audio_Core_Design.md#11-both-systems)): the process knows one place
  where a person's act arrives, and `tests/test_smp_no_sound_here.py` learns it in the same change, with [who is
  silent](#silent).
- [ ] **In the first built product:** Task Manager shows it under the app; how long a start and a hand-over take; an
  installer that runs while it plays; whether an app started as administrator leaves a process that an ordinary one
  cannot end.
