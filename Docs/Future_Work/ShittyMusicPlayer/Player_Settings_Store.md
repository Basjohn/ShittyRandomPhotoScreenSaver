# The player's settings store: design

## Summary

Who keeps the player's settings, in which files, how a window changes one, and what trying, undoing, resetting and
failing mean. It is stage B of [the music's process](Music_Process.md#8-order-each-with-its-proof) and the whole design
that [Settings, 4](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026) asks for
before any of it is built.

## Index

- [Scope and status](#scope-and-status)
- [1. The parts](#1-the-parts)
- [2. What is stored](#2-what-is-stored)
- [3. A change, from the hand to the ear](#3-a-change-from-the-hand-to-the-ear)
- [4. Undo, Revert and Reset](#4-undo-revert-and-reset)
- [5. What is remembered for each device](#5-what-is-remembered-for-each-device)
- [6. Versions](#6-versions)
- [7. When something goes wrong](#7-when-something-goes-wrong)
- [8. The rules of today's store, one by one](#8-the-rules-of-todays-store-one-by-one)
- [9. Order, each with its proof](#9-order-each-with-its-proof)

## Scope and status

Lead, 2 January 2027. Designed and set against the code by an auditor of complex work the same day; its fifteen findings
are worked in (`.artifacts/evidence/audits/player/20270102_settings_store/`). What is built says
[9](#9-order-each-with-its-proof). It holds the values that belong to the player wherever it stands: sound, device,
playback, how the library looks for music (its folders are [the library's own](Library_Store.md#6-scanning)), online
features, toasts, and later the layout of Full view. Theme, Visualizers, 3D Quality and where a window stands [stay with
the program](Hosts.md#81-profile--settingsstorage--packaging) that shows them. The queue with its repeat and shuffle,
and the place with its mute, are [no settings](Music_Process.md#6-what-is-kept).

## 1. The parts

| Part | Where | What it is |
| --- | --- | --- |
| The general half of a settings table | `core/settings/section_spec.py` | The kinds of rows and a base class `Section`, out of `widget_settings.py`, which keeps the widgets and their places. A section is *given* its stored values and its defaults; it looks nothing up. `widget_settings.py` takes 0.3 s to load, with the graphics reader: too much for the music's process |
| The player's table | `smp/settings/table.py`, its defaults in `smp/settings/defaults.py` | One section for each subject (Playback and Sound so far; Library, Player and Online with their first key), one control for each key, one canonical default for each. Beside its control a section says which keys are the device's own, which of them never have a general value, which are not tried, which are heard with the next song, and which are stored when they have come to rest. The equalizer and the speakers have kinds of their own in `smp/settings/kinds.py`. Where the audio core has a word for a key, the key has it too. No Qt. Read by the process (what may a value be) and by the pages and panels (what it is called, how far it goes) |
| The store | `smp/host/settings_store.py` | The one owner, on the process's [one thread](Music_Process.md#4-inside-the-process). Plain Python: its tests need no process. Each of its files is a `KeptFile` (`smp/host/kept.py`), as queue and place are: it reads, puts aside, refuses a newer form, brings up an older one and writes whole |
| What a value does | `smp/host/settings_applied.py` | For each section the one place that hands it to the core, the library or the queue, and the only one that sends `sound`, `devices` and `output`: each of these is a whole record, so two senders would undo each other. A test refuses a key that nobody takes |
| The window's copy | `core/music_link/` | The last known values and a signal with what changed. It knows no key by name and never opens a file |
| The pages and panels | `smp/` | Drawn by `ui/tabs/spec_page.py` like a widget's. The rest of the app reaches them through the one door, `core/smp.py`, as `test_smp_gate.py` demands, the search included |

The defaults are the operator's, as all defaults are. They stand in the player's own file and not in
`default_settings.py`: the app gets [no key of the player's](../../Architecture/Settings_Architecture.md#the-rules).
Which headings of a page are open is the window's own, under one key of the app's that names no heading.

**What a page asks of its store** is one small interface, so that `spec_page.py` need not know whose page it is
(`PageStore`): `values(section)`, `defaults(section)`, `done(section, key, before, after)`, `heading_open` and
`set_heading`. A section and its keys are always told apart, so a name with a dot is never read as a path. For a widget,
`done` is the tab's coalesced save (`ui/tabs/widget_page.py`, which also has what only cards have). With the first
control of the player (B4) come what no widget needs: what is heard beside what is stored, `tried`, `left(key)`, a
signal `changed(keys)` that leads to the page's `show()`, and `shut` with its reason.

**Kinds of controls the player needs beside today's:** a list that the process offers and that changes while one looks
(devices, a row greyed with its reason); the equalizer and the speakers, each *one* value as the core takes it, never
ten keys; a slider in decibels; and for every control when it is heard, whether it can be tried, whether it is the
device's own, and what it needs. A gesture has a beginning, a middle and an end, where a control of today has only
"changed". Each kind can refuse a value with a reason; the answer to a `set` brings back what was stored, because a
slider turns 4 into 4.0.

## 2. What is stored

Two files in the SMP profile's folder, whichever program started the process. A new function of `storage_paths` names
the folder from `core.product`, without the app's settings store behind it, and a test holds both to the same folder.

| File | Holds | Written |
| --- | --- | --- |
| `player.json` | `form`, `values` (`"sound.crossfade_s": 4`), `devices` ([5](#5-what-is-remembered-for-each-device)), and the listener's own lists (equalizer presets) | once for each finished gesture |
| `player_layouts.json`, from step 8 on | the active [layout of Full view](Hosts.md#full-slots) and its ten slots | once when the hand lets go |

- **Two, because they are lost and reset for different reasons:** a Reset of Sound must not touch an arrangement, and an
  hour of arranging must not hang on a broken sound value. Nothing in them has to change together. Each has its own
  form, revision and fault: one class, made twice. Neither is called `settings.json`, which stands for the app's own.
- **Only what somebody has changed is stored.** A key that is not there has its default, so a better default reaches
  everyone who never touched it, and Reset takes the key out. A value set by hand to what is the default stays stored. A
  changed default of Sound is named in the release notes, because people hear it.
- **A list of things that have names is a list of records,** each with an identity of its own, never a table whose keys
  are the names. A device's row is `device`, `name` and `values`, with the same full keys in it as in the file's own
  `values`.
- Written whole and replaced, on the process's writing helper, flushed to the disk (`atomic_write_bytes`,
  `durable=True`). The newest waiting one replaces an older one that was not written yet. Nothing is written at rest or
  while a song plays.
- **The day B is merged** the volume and the chosen player move here out of `place.json`, once, and that file stops
  writing them.
- No password, no key and no sign-in ever stands here: those have [their own
  place](Hosts.md#81-profile--settingsstorage--packaging).

## 3. A change, from the hand to the ear

Three words of the [full language](Music_Process.md#3-the-pipe), none in the basic set. Only its volume is there,
because every window has one. A section may be named in place of its keys.

| Word | Carries | What comes of it |
| --- | --- | --- |
| `settings get` | nothing, or a section | for each key what is heard, and what stands in the file *or that nothing does*; and the revision |
| `settings try` | keys and values; none ends it | heard at once, stored nowhere. Every window sees it move. It belongs to the window that sent it and ends with that window's `set`, with an empty `try`, or with its connection |
| `settings set` | steps: a key with its value or with "nothing", and if wanted `only_if`, what must stand in the file now, which may be "nothing" too; and whether `all` of them or `each` by itself | admitted, heard, stored, one revision, told to every window with what changed. The answer says for each key what stood there before, what stands there now, and which were left and why. With `all`, one refusal refuses the whole |

- **"Nothing" is a word of its own** (a list of keys to clear, never `null`). Without it, one Ctrl+Z would store today's
  default for good, and a better one would never reach that listener. Reset is a `set` to nothing.
- **The process admits, the window never repairs.** A value outside its control's range is refused with the reason, not
  bent: both sides have the same table, so it can only be a fault. What is read from a file is bent or replaced, as a
  widget's is, because a hand or another version wrote it. The core holds the same limits; a test asks it at each limit
  and just beyond.
- **While a slider is dragged** one `try` is on its way at a time; the next goes when it is answered, with the newest
  value. The process hands the core one `sound` at a time in the same way. So a drag never queues up, however slow the
  other side is. At release comes one `set`. A control that is held follows nobody else meanwhile.
- **What can be tried** the table says. What closes and opens the device again (another device, past the effects)
  cannot: an arrow key held in a list would do it again and again.
- **Two hands on one key.** The process keeps the trials of a key in the order of their last word. The newest is heard;
  when it ends, the one before it; then the stored value. A `set` by anyone ends every trial of that key. A control
  gives its trial back when it is hidden, or loses the mouse, or its window the focus, so a hung page cannot hold one
  for ever by accident.
- **The newest wins** between two windows. The layout alone asks more: its `set` carries the revision it was `made_from`
  and is refused if another window has arranged since, because one would throw the other's work away whole.
- **Told, never asked for:** a window asks once when it connects. After that every change is a message of its own,
  `settings`, for windows with the full language only (the Screensaver hears of no device and no folder). It carries the
  revision before and after: a window whose revision does not fit asks once for all. For one that does not read, waiting
  changes are joined into one. They are not [news](Music_Process.md#3-the-pipe), of which only the last 64 are kept.
- **Who looks does not start it.** A page asks the process when somebody visits it, never when it is built: the search
  builds every page after the first letter, and the warm-up does too. Built unseen it stands shut, and never shows the
  defaults as if they were the values. Beside an *older* process a visited page waits for the next pause or song and
  says so; only a press on a control makes room at once.
- **When it is heard.** A control says in the table whether its value is taken at once, with the next song, or at the
  next start (a feature whose module is loaded already). The page writes that beside it, by the same table.
- **The volume** is changed by wheels and keys, dozens of times in a second. It is heard at once and stored when it has
  rested for two seconds, at a pause and at the end: one single shot, and none at rest. It is never in Undo.
- **Guided Setup** keeps the player's choices in its draft and tries nothing. Finish sends one `set`; if it is refused,
  Setup stays open.

## 4. Undo, Revert and Reset

**They are the window's, and the process knows nothing of them.** Each window undoes what was done in it, so Ctrl+Z on
the page never takes back what somebody turned on the panel. It remembers a gesture as the keys with what stood before,
which the answer to its `set` told it, and what stands since, and puts "before" back with `only_if` "since": check and
write are one step in the process. If another hand has changed it, it is refused, the step is dropped, and the page says
so in one quiet sentence.

- **One class for the player's history.** A panel has one of its own, gone with the panel. The Settings dialog takes the
  same steps as a third kind beside the two of `SettingsUndo`, so Ctrl+Z goes back in the order in which things were
  done, whichever side they belong to. Its history waits for an answer before it takes the next step: today both kinds
  are done within the call. A player's control records through its page and never by itself, as today's sliders and
  colours do, or one gesture would be two steps and the unchecked one would go first.
- *Revert Changes:* the dialog's session remembers what stood in the file for each key before its first change, and puts
  it back with one `set`, `each` by itself. What another hand has changed since is left, and the dialog names it
  ("Revert Incomplete", as today). It asks the process first and writes the app's own only after the answer. Closing
  Settings renews nothing of the player.
- *Reset* is there for each bucket and for everything. It is a gesture like any other, so Undo takes it back. "Reset
  everything" of the player leaves devices, presets, layouts and keys it does not know alone and says so; the first
  three have their own Delete.
- *Export and import* (Advanced, step 7): the process writes and reads, at a path the window names. An export is a whole
  setup: an import sets what stands in it and clears the rest, as one change, and Undo takes it back. Devices stay out
  of it: they are this computer's.

## 5. What is remembered for each device

Volume, whether [Windows' effects are skipped](06_Audio_Core_Design.md#past-the-pcs-sound-effects), which speakers stand
there ([one record](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring)), exclusive or shared, and its
correction in milliseconds. In the table such a control is marked as the device's own. On the page one changes it for
the device that is heard, or would be before the first song, and the page names it; a list lets one pick another that is
known. With no device at all these controls stand shut and say so.

- A device is known by the system's own name for it, which survives a restart, and has a name one can read. The 64 whose
  row was changed last are kept; merely using one writes nothing.
- **One nobody has seen before** takes the general values, and as its volume the lower of the one in use and the
  default: headphones that are plugged in never start louder than what was playing. That volume is not stored until
  somebody changes it.
- **A volume names the device it is meant for.** For another than the one that is heard, only its row changes. So a hand
  that drags the loudspeakers down while headphones are plugged in never turns up the headphones. A trial of a device's
  own value is not heard on another.
- **Exclusive** is off by default. The player's own core refuses it today without exception. It takes it only from an
  engine that was made with that leave, which the music's process alone gives; tests use pretended devices, and nobody
  opens a real one that way before the operator's yes.

<a id="the-core-build-before-b"></a>

**The core build before stage B** (one build; the list is the auditor's, its two questions decided by the lead). All of
it is built and proven with its tests and controls (2 January 2027). How it works: [what holds for each
device](06_Audio_Core_Design.md#what-holds-for-each-device). The music's process gives its name, its picture and the
leave (`smp/host/sound.py`); it sends no table yet, that comes with the store. An
[audit](#after-the-audit-of-the-core) of 2 January found what one more build mends before B3.

1. A command `devices` takes the whole table in place of the one before and is refused whole with its reason. A row:
   `device`, `volume` (0 to 1), `raw`, `alone`, `speakers`, `later` (-500 to 500 ms). One row `other` for a device in
   none, whose `volume` is the most it may begin with. At most 64. A row that changes for a device not in use interrupts
   nothing.
2. `volume` takes `device`. The comparison is made where the command is taken, without waiting for the control thread.
   Without `device` it is for the one in use.
3. `output` keeps `device` alone, and `sound` loses `speakers`: one place for each.
4. One device from plan to stream. Before, the core asked twice which device it was, once to plan the mix and once to
   open. A stream that opens on another than planned is closed and planned anew, as is a change of device during a
   pause.
5. The row's volume stands before the stream's first frame: down at once, up by the 20 dB a second that exist. Muted
   stays muted.
6. `later` moves the clock that state and ring go by, and no sound.
7. The state says of the device in use its volume, whether it is known, and its correction.
8. Name, icon and grouping are given when the engine is made and set for every stream, on Windows
   (`IAudioSessionControl`) and Linux. What the system refuses is a word in the state and no fault.
9. The memory output takes the table and is itself one device with a name, so the host's side can be proven from Python.
10. `alone` opens only for an engine made with that leave, with its guard in `test_smp_no_sound_here.py`.
11. Tests on pretended devices, each with its control: an unknown device at the lower volume from its first frame; a
    known louder one rises; a softer one never starts louder; a volume for a device that just went changes only its row;
    the standard device changes between plan and opening; a change during a pause to the same format with other
    speakers; a table that changes only other rows; a refused table; a table before the first press opens nothing.
12. The number of the interface goes up, and with it the callers: `tools/smp_player.py`, `smp/host/sound.py`, and the
    core's page ("Commands and state", "Device changes", "Past the PC's sound effects").

<a id="after-the-audit-of-the-core"></a>

**One more build before B3** (audit, 2 January; file and line in
`.artifacts/evidence/audits/player/20270102_audio_core/`). None of it is heard today, because nobody sends a table yet:

- [ ] A volume turned down in the moment an unknown device comes in counts for that one too: it begins at the newest.
- [ ] `volume` always names its device; one without a name is for the device that was heard when it was said, never for
      the next.
- [ ] `alone` in the row `other` is refused: it would take every device nobody knows for us alone.
- [ ] The state shows a new device only together with its own volume; without a device it has neither volume nor
      `known`.
- [ ] Taking mute off is never heard at an older level, not for one period.
- [ ] An MP3 without its length: 260 seconds were told as 2429. A guess looks at more than one place of the file.
- [ ] Ratings of Picard in FLAC, Ogg and Opus; half stars come out the same from MP3 and FLAC.
- [ ] An Ogg file with a cover of 20 MB is read whole for a look at it; the cover is skipped unless it is asked for.
- [ ] A test that picture and group arrive at the system, and that a refusal is told.

For B3: each table is built from the newest rows. Exclusive use goes past Windows' own volume on devices that have none
in hardware, so switching it on can be much louder: it starts soft, and its control says so. The host leaves out names
that end in a dot or a space, which the core opens.

Also for B3 (audit of these nine points, 2 January: `.artifacts/evidence/audits/player/20270102_audio_core_22/`):

- Every volume names its device. One without a name makes a row in the core that the store does not know.
- Beside a table that makes a device softer goes a `volume` with that device's name, behind it. Until the next build a
  waiting table does not count where the sound changes its device or a pause ends, and the sound would begin at the old
  level.
- `state["volume"]` is None where there is no device, so in an engine's first state too. `other.alone` refuses the table
  whole.

**For the core's next build, whenever there is one** (same audit; nothing of it is heard today):

- [ ] A table that waits counts like a volume that waits, at a change of device and at Play (`Engine::adopt`, `atOnce`);
  then the muting of its own that waits for a table can go.
- [ ] Volumes without a name make rows only once a table had a row, not because there was a table (`engine.cpp`,
  `apart_`).
- [ ] "Constant" for an MP3 without notes is believed only after a look at its last 32 KB too: two songs in one file,
  180 s at 320 kbit and 240 s at 128, are told as 276 s.
- [ ] The state does not answer "done" beside the volume from before.

Voice Boost gets no strength in it: it stays off until it is [good enough](../../Audits/Voice_Boost_2026-12-31.md).
Dither, resampler, buffer and sample rates have no command, so the table has no row for them.

## 6. Versions

- `form` counts only when the meaning of something stored changes. A new key needs no new form.
- **What this version does not know** stays as it is and is written back with every change, at every level of the file:
  a key, a field of a device's row or of a preset, something beside them.
- **A value it does not know** (a choice a newer one has) is not used and not touched: the default is heard, the stored
  one stays until somebody changes that key. `settings get` says that something stands there, so Undo never writes the
  default over it. Nobody can set such a value, but one that stood in the file since the process started can be put
  back.
- **A newer form** is neither read nor written. The process plays with the defaults, keeps changes in memory, and every
  face says which of our apps needs an update. An older window beside a newer process says the same of itself.
- **An older form** is brought up when it is loaded, and nowhere else. The file from before stays beside it under the
  number of its form. A renamed or retired key has its line there.
- Two programs never write at the same time: there is [one process](Music_Process.md#2-starting-and-never-two), and it
  lets its lock go only after its last write has ended. The lock lies in the library's folder; where only that one
  cannot be written, the stand-in counts and these files are still kept.

## 7. When something goes wrong

| What | What the listener notices |
| --- | --- |
| The file cannot be read | it is put aside under a name with the date, the defaults hold, and the state says so once, with the way to the old file. Nothing plays by itself, so no wrong volume surprises anyone |
| It cannot be written | the change is heard and held; the state and the page say that it is not saved. Tried again with the next change and at the end |
| The process is not there | the page somebody visits starts it. Until the values are there its controls are shut; if that fails it says why, and it never writes around it |
| The process dies or hands over in the middle of a drag | a trial is dropped and the slider stays under the hand. A `set` whose answer never came may have been stored: the window asks when the next process stands, and sends it again, with its `only_if`, only if it is not there |
| The core refuses a value (a device that cannot do it) | the value stays as the listener's wish, and the state says what is heard instead: the audio path shows it |

## 8. The rules of today's store, one by one

[The architecture](../../Architecture/Settings_Architecture.md#the-rules) asks for a reason wherever a second store
stands beside the first. The reason is the second program: two that write one file lose each other's keys, as tried on
23 December. Of its rules:

| Rule | Here |
| --- | --- |
| 1, 4 slices and models | not needed: a few dozen keys, no section that grows by modes |
| 2 a listener acts on what changed | the same: every change is told with its keys |
| 3 stored values are frozen | the same: the store hands out read-only values |
| 5 old input only at load | the same |
| 6 one declaration, one default | the same, with the same kinds of controls |
| 8 no file on the GUI thread | no window of ours touches these files at all; in the process it is the writing helper's |
| 10 counted costs | its own contract, held by a test: a drag of fifty steps is fifty trials at most and one write; a change is one message, one hand-over and one write; visiting a page is one message; at rest nothing |
| Every default leaf is classified | the same: who takes the value, and when it is heard |
| An older version can write the profile | it cannot: only the process writes, and it keeps what it does not know |

## 9. Order, each with its proof

- [~] **B0. The general half of the table** leaves `widget_settings.py`, with the page's small interface in
  `spec_page.py`. Needs nothing of the music's process. *Proof:* every widget's page, its reading and what the close of
  Settings renews are the same (`test_widget_specs.py` and its neighbours); the new module loads neither Qt nor anything
  of a widget, and the control is an import put back.
- [x] **B-core. [The core build](#the-core-build-before-b).** Needs nothing either. On main since 2 January with its
  modules for both systems; what [its audit](#after-the-audit-of-the-core) found waits for one more build before B3.

- [~] **B1. The store alone,** without a process: table, defaults, file, versions, devices. After B0. *Proof:* a write
  killed in the middle leaves the old or the new file; an unknown key, field and value survive a change of another key;
  a newer form is untouched to the byte; a broken file is put aside and not overwritten; a device by a name with dots,
  quotes and letters of every language comes back as it was; "nothing" set, undone and redone is nothing again. Where:
  `tests/test_player_settings.py` (the table, and its limits asked of the audio core),
  `tests/test_player_settings_store.py`. The equalizer presets come with the panel that needs them; what stands beside
  the known fields survives already.
- [ ] **B2. Its words and the window's copy.** After stage A is merged, and B1.

  First the store itself, by its audit (2 January; file, line and trial in
  `.artifacts/evidence/audits/player/20270102_settings_b0_b1/`): a file that another program holds at the start is read
  again when it is free, and what was changed meanwhile goes on top of it; a write that is failing at the end is tried
  once more; a huge number or a value nested a thousand deep puts the file aside and never keeps the player from
  starting; Undo brings back a device that made room for the 65th; a device keeps its name through Undo and Redo; of two
  rows of one device Reset takes both; the guards that walk the app's tables walk `smp/settings` too. Only the process's
  lock protects the file, so it is read after the lock is taken, and `store.save()` comes before `Kept.close()`.

  *Proof:* two windows, one drags and the
  other sees it move; the one that drags is killed, and the stored value is heard again; two drag the same key, and one
  sets it in the other's drag; fifty steps make one write; an Undo after another hand's change is refused and changes
  nothing; of ten keys to revert the one another hand changed is left and named; a value out of range is refused; a
  window that was away for a hundred changes has the right values; the Screensaver is told of none.
- [ ] **B3. What the values do:** the sound's setup, and the table of devices to the core. After B-core and B2. *Proof:*
  into memory, each key changes what comes out or what the core says of itself, and the one left unconnected on purpose
  is found; the table arrives whole before the first press. What a device nobody has seen starts with is the core's own
  proof.
- [ ] **B4. The pages,** with step 7: the Settings dialog reads this table as it reads a widget's, search included, and
  Undo and Revert take its steps. Three things its interface lacks today (audit, 2 January): it knows no device;
  `before` in `PageStore.done` is each tick's value and what the control can show, never what was stored, so it goes and
  the answer to `set` says it; and `show()` moves a slider that a hand is holding. *Proof:* typing in the search starts
  no process; a page built unseen sends nothing.
