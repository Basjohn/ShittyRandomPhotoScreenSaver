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

Lead, 2 January 2027. Designed, not built, and not yet set against the code by an auditor. It holds the values that
belong to the player wherever it stands: sound, device, playback, library policy, online features, toasts, and later the
layout of Full view. Theme, Visualizers, 3D Quality and where a window stands [stay with the
program](Hosts.md#81-profile--settingsstorage--packaging) that shows them. Queue and place are [no
settings](Music_Process.md#6-what-is-kept).

## 1. The parts

| Part | Where | What it is |
| --- | --- | --- |
| The general half of a settings table | `core/settings/section_spec.py` | The kinds of rows and the section itself, out of `widget_settings.py`, which keeps the widgets. Today that module brings the feeds and the graphics reader with it, 0.3 s: too much for the music's process. Without a visible change |
| The player's table | `smp/settings/table.py`, its defaults in `smp/settings/defaults.py` | One section for each subject (Playback, Sound, Library, Player, Online), one control for each key, one canonical default for each. No Qt. Read by the process (what may a value be) and by the pages and panels (what it is called, how far it goes) |
| The store | `smp/host/settings_store.py` | The one owner, on the process's [one thread](Music_Process.md#4-inside-the-process). Plain Python: its tests need no process |
| What a value does | `smp/host/settings_applied.py` | For each section the one place that hands it to the core, the library or the queue. A test refuses a key that nobody takes |
| The window's copy | `core/music_link/` | The last known values and a signal with what changed. It knows no key by name and never opens a file |

The defaults are the operator's, as all defaults are. They stand in the player's own file and not in
`default_settings.py`: the app gets [no key of the player's](../../Architecture/Settings_Architecture.md#the-rules).

## 2. What is stored

Two files in the SMP profile's folder, whichever program started the process. One function of `storage_paths` names the
folder.

| File | Holds | Written |
| --- | --- | --- |
| `settings.json` | `form`, `values` (`"sound.crossfade_s": 4`), `devices` ([5](#5-what-is-remembered-for-each-device)), and the listener's own lists (equalizer presets) | once for each finished gesture |
| `layouts.json`, from step 8 on | the active [layout of Full view](Hosts.md#full-slots) and its ten slots | once when the hand lets go |

- **Two, because they are lost and reset for different reasons:** a Reset of Sound must not touch an arrangement, and an
  hour of arranging must not hang on a broken sound value.
- **Only what somebody has changed is stored.** A key that is not there has its default, so a better default reaches
  everyone who never touched it, and Reset takes the key out. A value set by hand to what is the default stays stored.
- **A list of things that have names is a list of records,** never a table whose keys are the names.
- Written whole and replaced, on the process's writing helper, flushed to the disk (`atomic_write_bytes`,
  `durable=True`). The newest waiting one replaces an older one that was not written yet. Nothing is written at rest or
  while a song plays.
- No password, no key and no sign-in ever stands here: those have [their own
  place](Hosts.md#81-profile--settingsstorage--packaging).

## 3. A change, from the hand to the ear

Five words of the [full language](Music_Process.md#3-the-pipe), none in the basic set. Only its volume is there, because
every window has one.

| Word | Carries | What comes of it |
| --- | --- | --- |
| `settings get` | nothing, or one section | the values, each one admitted, and their revision |
| `settings try` | keys and values | heard at once, stored nowhere. Every window sees it move. It belongs to the window that sent it: it ends with that window's `set`, its `leave`, or its connection, and then the stored value is heard again |
| `settings set` | keys and values, and if wanted `only_if`: what must stand there now | all or nothing: admitted, heard, stored, one revision, told to every window with what changed |
| `settings reset` | keys, or a section | the same, back to the defaults |
| `settings leave` | nothing | the sender's trial ends |

- **The process admits, the window never repairs.** A value outside its control's range is refused with the reason, not
  bent: both sides have the same table, so it can only be a fault. What is read from a file is bent or replaced, as a
  widget's is, because a hand or another version wrote it.
- **While a slider is dragged** one `try` is on its way at a time; the next goes when it is answered, with the newest
  value. So a drag never queues up, however slow the other side is. At release comes one `set`.
- **The newest wins** between two windows. The layout alone asks more: its `set` carries the revision it was made from
  (`seen`) and is refused if another window has arranged since, because one would throw the other's work away whole.
- **Told, never asked for:** a window asks once when it connects and hears every change after that, numbered like all
  [news that must not be lost](Music_Process.md#3-the-pipe). A trial is no news: of it only the newest counts.
- **When it is heard.** A control says in the table whether its value is taken at once, with the next song, or at the
  next start (a feature whose module is loaded already). The page writes that beside it, by the same table.
- **The volume** is changed by wheels and keys, dozens of times in a second. It is heard at once and stored when it has
  rested for two seconds, at a pause and at the end: one single shot, and none at rest. It is never in Undo.

## 4. Undo, Revert and Reset

**They are the window's, and the process knows nothing of them.** Each window undoes what was done in it, so Ctrl+Z on
the page never takes back what somebody turned on the panel. It remembers a gesture as the keys with the value before
and after, and puts "before" back with `only_if` "after": check and write are one step in the process. If another hand
has changed it since, it is refused, and the step is dropped with a line in the log, as `SettingsUndo` does today with
its store steps.

- *On the page:* the Settings dialog's one history takes these steps beside its own, so Ctrl+Z goes back in the order in
  which things were done, whichever side they belong to.
- *Revert Changes:* the dialog's session remembers each key's value from before its first change and puts all of them
  back with one `set`, each again only if nobody else has changed it. Closing Settings renews nothing of the player.
- *On a panel:* its own short history, gone with the panel.
- *Reset* is there for each bucket and for everything. It is a gesture like any other, so Undo takes it back. "Reset
  everything" of the player leaves devices, presets and layouts alone and says so; those have their own Delete.
- *Export and import* (Advanced, step 7): the process writes and reads, at a path the window names. Devices stay out of
  it: they are this computer's. An import is admitted whole, then set as one change, and Undo takes it back.

## 5. What is remembered for each device

Volume, whether [Windows' effects are skipped](06_Audio_Core_Design.md#past-the-pcs-sound-effects), which speakers stand
there ([one record](06_Audio_Core_Design.md#the-speakers-one-stage-behind-the-ring)), exclusive or shared, and its
correction in milliseconds. In the table such a control is marked as the device's own. On the page one changes it for
the device that is heard, and the page names it.

- A device is known by the system's own name for it, which survives a restart, and has a name one can read. The 32
  devices used last are kept.
- **One nobody has seen before** takes the general values, and as its volume the lower of the one in use and the
  default: headphones that are plugged in never start louder than what was playing.
- **The core has the whole table before it needs it.** A new device sounds before the process could answer, so the store
  hands the core the table at the start and after every change, with a last row for a device that is in none. That needs
  [the one build before stage B](Music_Process.md#8-order-each-with-its-proof).

## 6. Versions

- `form` counts only when the meaning of something stored changes. A new key needs no new form.
- **A key this version does not know** stays in the file as it is, and is written back with every change.
- **A value it does not know** (a choice a newer one has) is not used and not touched: the default is heard, the stored
  one stays until somebody changes that key.
- **A newer form** is neither read nor written. The process plays with the defaults, keeps changes in memory, and every
  face says which of our apps needs an update.
- **An older form** is brought up when it is loaded, and nowhere else. The file from before stays beside it, once. A
  renamed or retired key has its line there.
- Two programs never write at the same time: there is [one process](Music_Process.md#2-starting-and-never-two).

## 7. When something goes wrong

| What | What the listener notices |
| --- | --- |
| The file cannot be read | it is put aside under a name with the date, the defaults hold, and the state says so once, with the way to the old file. Nothing plays by itself, so no wrong volume surprises anyone |
| It cannot be written | the change is heard and held; the page says that it is not saved. Tried again with the next change and at the end |
| The process is not there | the page starts it. If that fails it says why, and its controls stay shut; it never writes around it |
| The process dies in the middle of a drag | the window asks anew when the next one stands. What was released before is there, the trial is gone |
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
| 10 counted costs | its own contract, held by a test: a drag of fifty steps is fifty trials at most and one write; a change is one message, one hand-over and one write; opening a page is one message; at rest nothing |
| Every default leaf is classified | the same: who takes the value, and when it is heard |
| An older version can write the profile | it cannot: only the process writes, and it keeps what it does not know |

## 9. Order, each with its proof

- [ ] **B0. The general half of the table** leaves `widget_settings.py`. *Proof:* every widget's page, its reading and
  what the close of Settings renews are the same (`test_widget_specs.py` and its neighbours); the new module loads
  neither Qt nor anything of a widget, and the control is an import put back.
- [ ] **B1. The store alone,** without a process: table, defaults, file, versions, devices. *Proof:* a write killed in
  the middle leaves the old or the new file; an unknown key and an unknown value survive a change of another key; a
  newer form is untouched to the byte; a broken file is put aside and not overwritten; a device by a name with dots,
  quotes and letters of every language comes back as it was.
- [ ] **B2. Its words and the window's copy.** *Proof:* two windows, one drags and the other sees it move; the one that
  drags is killed, and the stored value is heard again; fifty steps make one write; an Undo after another hand's change
  is refused and changes nothing; a value out of range is refused and nothing of that wish is done.
- [ ] **B3. What the values do:** the sound's setup, and the table of devices to the core. *Proof:* into memory, each
  key changes what comes out or what the core says of itself, and the one left unconnected on purpose is found; a device
  that was never there starts at the lower volume.
- [ ] **B4. The pages,** with step 7: the Settings dialog reads this table as it reads a widget's, search included, and
  Undo and Revert take its steps.
