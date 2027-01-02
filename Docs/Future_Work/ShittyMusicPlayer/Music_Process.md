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

Lead, 2 January 2027. Designed, not built; to be challenged by an auditor of complex work before the first line.
Everything of it stays behind `--smp` ([the
gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)).
The audio core needs no change for stages A to C of [the order](#8-order-each-with-its-proof).

## 1. The parts

| Part | Where | Loads |
| --- | --- | --- |
| The process | `smp/host/` | QtCore and QtNetwork, the audio core. Never QtGui, QtQuick, QtWidgets, numpy, the engine, `SettingsManager` |
| The language of the pipe: frames, message names, the basic set, versions | `core/music_link/` | The standard library only. Both sides import it, so neither can speak another dialect |
| The client | `core/music_link/` | QtCore and QtNetwork. Nothing of `smp/`, no codec, no database |
| The queue | `smp/host/`, plain Python | Nothing of Qt: its tests need no process and no event loop |

The client is the one module the Screensaver's import list may name
([2C](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)). A test holds each of the four import lists,
with a control that breaks it.

## 2. Starting, and never two

1. A window that needs something from it asks [the client](#5-what-a-window-has). It tries the pipe once.
2. Nobody there, and this program may start one (Dashboard and player, never the Screensaver): it starts the program
   with the one argument for it. From source that is `main_player.py --smp --music`, whichever app asks; in a build it
   is the asking app's own program file, so that Windows lists it under the app. The argument is answered before Qt's
   windows, the engine or settings are touched.
3. The new process takes the **lock**: one byte far behind the end of `music.lock` in the library's standard folder
   (`msvcrt.locking`, `fcntl.flock`), held for its life. The system lets go when it dies. The file's text says who holds
   it: process, session, product, version. The locked byte leaves that text readable for everybody.
4. Taken already: it ends at once, without a word to the user. The window that started it finds the other one.
5. It has the lock: it listens, then it says in [the link between our apps](../../../core/running_apps.py) that it is
   there (role `Music`). That news makes every waiting client try again. No timer and no second attempt anywhere.

- **It outlives its starter.** Outside any job (`CREATE_BREAKAWAY_FROM_JOB`; where a job refuses that, without it, and
  the log says so) and without Linux' death signal. So [`worker_lifetime`](../../../core/process/worker_lifetime.py) is
  not used, and the supervisor of the workers does not know it.
- **`current_product()` in it** says the starter's product. Nothing in the process may ask it: the player's store and
  the library have one place, whoever started it.

## 3. The pipe

One local server, `SRPSS-music.<realm>`, for the same user only. Each message is a length of four bytes and JSON in
UTF-8, at most 1 MB; what is longer is asked for in pages. Pictures never go over it: a cover is named by its file in
the cache, the Visualizers' sound by its ring.

| | |
| --- | --- |
| Hello, from both | the basic set's number (1, for ever), the number of the full language, the app's version, product, process, session |
| A wish | `n`, the sender's own rising number; `do`; its values; `seen`, the state the hand saw |
| Its answer | the same `n`, done or refused, and the reason in a sentence a user can read |
| The state | whole, numbered, newest wins; sent when something changed, never while a song simply plays |
| News that must not be lost | numbered apart: a song ended, failed, was left out. A window says the last number it has, and gets what followed |

- **Basic set** ([what is in it](Reentry.md#2c-three-of-our-programs-open-at-once-lead-26-dec-2026)): fields are added
  and never change or go. Unknown fields are ignored, an unknown wish is refused with its reason.
- **The full language** has one number. Equal: everything. Not equal: the basic set, and [the newer one makes
  room](Reentry.md#2a-one-player-per-user-session).
- **A wish says what shall be** (play, pause, this song), never "the other way round". One that leans on an older state
  than the last change of the same thing is refused, and the window shows what is.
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
- **Two helpers:** one reads (walks folders, looks at files), one writes (what is kept). Measuring and reading what a
  file says of itself run on the core's own quiet thread. Nothing of these may hold up a command.
- **`PlaybackService`** alone numbers the core's commands and keeps each sender's own number for the answer.
- **`QueueController`:** entries have an identity of their own, so one song twice is two entries. It names where it came
  from, a kind and a value; a shuffled order is a starting number and a place in it ([why
  now](Library.md#54-shuffle-by)). Repeat, previous and the end of the list are its rules and have exact tests.
- The engine always has the song that plays and the next one, given early enough for a gapless join; whatever changes
  the next one replaces it by `next`. `Songs` in `tools/smp_player.py` shows how the core wants to be asked and what a
  refused `next` means. Its rules are taken over, its code is not.
- Measured numbers are kept in memory until the library has a place for them (step 6).
- **Ends, sleep, devices, crash:** as [Hosts
  says](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026) and [the core's
  page](06_Audio_Core_Design.md#8-device-changes).

## 5. What a window has

- **One client for each app,** an application service of its kernel (`APPLICATION_SERVICE_CATALOG`), leased by panes,
  cards and Settings; it outlives the displays and has no queue, no playing state and no library of its own.
- It offers the newest state, `send(wish)` with its answer, and a signal for each. Without a process it says so in one
  word (none, starting, here, elsewhere, older, newer), and every face of the player shows that the same way.
- A face never waits for an answer: it shows the wish at once, and takes it back with the reason if it is refused.
- **The Media card** takes the player as one more provider: a controller beside the one for other programs, both behind
  the `BaseMediaController` of today, chosen by the kind in the provider's descriptor. The owner of `media_runtime.py`
  stays one.
- **The Visualizer** is told through the same lease whether music plays, and gets the ring's name with it (`hear`).

## 6. What is kept

| What | Where | Written |
| --- | --- | --- |
| Queue and its source | `queue.json` in the library's folder | when it changed, at most every few seconds |
| Place, song, volume until the store exists | `place.json` beside it | pause, change of song, end, and once a minute while playing |
| The player's settings | [a store of their own](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026), stage B | on change |

Written whole and replaced (`core/utils/atomic_files.py`). Each says the number of its form. A newer form than the
process knows is left untouched: it begins with an empty queue in memory and says so. A file that cannot be read is put
aside, never overwritten.

## 7. When something goes wrong

| What | What the listener notices |
| --- | --- |
| A window hangs or dies | nothing; the song goes on |
| The process dies | silence. The app that notices starts it once more, paused, with queue and place. A second death within a minute stays down and is shown |
| The process hangs | the sound plays on to the end of the next song (the core does not need Python). A wish without an answer after 5 s: the face says that the player does not answer, and offers to restart it. Nothing kills it unasked |
| The lock is held, but nobody answers | the same words and the same offer; the lock's text says which process it is |
| The library's folder cannot be written | it plays, and says that queue and place will not be kept |
| The pipe brings nonsense | that connection is closed, with one line in the log |
| No device, a file that is gone, a drive that sleeps | [the core's rules](06_Audio_Core_Design.md#9-failures), told in the state |

## 8. Order, each with its proof

Each stage is merged by itself, after its own audit. All proofs play into memory, each in a data folder of its own, on
the desktop of the tests.

- [ ] **A. The process and its pipe.** Lock, pipe, client, files and folders, play, pause, next, previous, seek, volume,
  queue and place kept, its end. *Proof:* twenty pairs started together leave one process and one engine; starter
  killed, the song goes on; the last window closes, it ends; process killed in the middle of a write, queue and place
  are there; two data folders see nothing of each other; a window that never reads; a made-up older and newer version;
  zero wake-ups in a minute of playing.
- [ ] **B. The player's settings store,** after the lead has designed it ([Settings,
  4](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)): the sound's setup,
  volume and effects for each device.
- [ ] **C. The system's media controls** ([9](#9-to-be-shown-first)), MPRIS on Linux. *Proof:* one press is one command,
  also with three of our programs open; none while another player is followed.
- [ ] **D. The Media card, [Player Source](Media.md#player-drawer) and the Visualizer** hear the player. *Proof:* the
  switch both ways; displays taken down and built again while a song plays.
- [ ] **E. Sleep, the name in the volume mixer, versions that hand over,** and the three programs started in all six
  orders and killed in turn.

Until D a small control program stands in for the face: `tools/`, text only, through the same client.

## 9. To be shown first

- [ ] **Windows accepts media controls from a process that shows no window,** and gives it the keys. Other programs are
  known to do it with a hidden window of their own; here it has to be seen with Python: the packages in
  `requirements.txt` only read other programs' sessions (`winrt-Windows.Media.Control`), so the publisher needs
  `winrt-Windows.Media` and its way to a window. If it cannot be done in Python, a few lines of C++ in the audio module
  are the better way than a visible window.
- [ ] **The press that opens the device** ([rule](06_Audio_Core_Design.md#11-both-systems)): the process knows one place
  where a person's act arrives, and `tests/test_smp_no_sound_here.py` learns it in the same change.
- [ ] **Task Manager** shows it under the app. Looked at with the first built product.
