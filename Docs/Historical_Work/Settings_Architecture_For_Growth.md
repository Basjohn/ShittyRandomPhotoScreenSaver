# HISTORICAL WORK: the settings architecture for growth (19 and 20 December 2026)

## Summary

Ten proposals, asked for by the operator on 19 December so that the settings system stays cheap and safe as primitives,
modes and later the music player add keys. Eight were built in two days, one was withdrawn and one waits for the player.
The record is kept for what each step measured, what was rejected and why. Nothing here is a rule: the current ones are
in `Docs/Architecture/Settings_Architecture.md`, under the same numbers.

## Index

- [What was done](#what-was-done)
- [What was measured](#what-was-measured)
- [Decided against](#decided-against)
- [What the audits found](#what-the-audits-found)
- [Where a follow-up would start](#where-a-follow-up-would-start)

## What was done

The order was 10, 5 and 8, 3, 1 with 4, then 2 and 6: pin the costs first, remove work next, change the shape last. The
full text, with every design choice and test, is at
`git show 70c84f953:Docs/Future_Work/Settings_Architecture_For_Growth.md`.

- **10, cost contracts as tests:** `6a082f562`; counted for each slice since `4375d29f7`.
- **5, migrations at load only:** `02711abda`; the quarantine `8509dbe27`; never a session on unmigrated data
  `67517314a`.
- **8, no disk on the GUI thread:** `71a578789`, the file actions `7ecdfc7e6`, held by Qt's own modality `859e77ae3`.
- **3, immutable stored values:** `d1f4ccdea`; every edit function returns its result `8e52cf038`, `9f4a45fd7`.
- **1 and 4, a slice and a model for each mode:** the sliced root `f075e3b9e`, the models `4ba72d43f`, the write path,
  memo and activation on them `a2a262244`. The flat `SpotifyVisualizerSettings` and every whole-section memo were
  deleted.
- **2, writes declare what they change:** `74b3ad939`.
- **6, one declaration for each key:** `fd3104038`.
- **7** was withdrawn on 20 December: 1 to 4 had made the preset steps' preparation small. **9** is the player's.

## What was measured

Single-threaded, frozen Extruded Bubble section, before and after proposals 1 and 4
(`.artifacts/evidence/settings/preset_click_cost/20261219_step3/`; the days before are in R-308):

| Click | Before | After |
| --- | --- | --- |
| Preset step, prepared | 4.6 ms | 2.9 ms |
| Preset step, cold | 23.6 ms | 8.0 ms |
| Mode step, prepared | 7.1 ms | 3.9 ms |
| Mode step, cold | 24.2 ms | 6.1 ms |

- A route write is one shared-slice pass, about 0.4 ms; a whole section was 7 ms and more.
- The load migration costs 0.7-1.7 ms of an 11-16 ms load on a current profile, 3-8 ms once on an old one
  (`settings/migrations_at_load/20261219_load_migration_cost`). The refusal costs 0.1 ms a pass.
- Reading every mode's catalogue at startup is about 0.7 s, before any window.
- Nothing a mode is given moved: 286 outputs identical at step 2 and 506 of 508 at step 3. The other two are the stored
  Rainbow pair with the preset overlay on, which has no production caller.

## Decided against

- **A finer dependency closure for normalising** (2): it would save part of a 0.4 ms pass.
- **A smaller activation payload** (2): it pickles in under 0.25 ms for every mode but Neon Lake (its terrain, 0.78 ms),
  and shrinking it would change the worker's activation input.
- **An in-place delta for a preset or settings change within one mode** (2): it would keep the engine's smoothing and
  floor, which changes the reactivity.
- **Generating the reactivity digests' names from the settings registry** (6): they are the renderer's names, and every
  digest would move.
- **Defensive copies in memos** (3): a large share of a click was copying values nobody changed. Frozen values replaced
  them.
- **A hand-made input filter while a file action runs** (8): it deferred real input to after the wait and missed windows
  opened during it. An invisible application-modal window holds input instead.
- **A local event loop in Settings' close flush** (8): it would run inside the close fade's callback, and that stopped
  every later animation of the process. The close waits on the writer for at most 2 s.
- **Per-mode slices on disk** (1): presets, exports, fixtures and older builds read the flat section, so the split is
  made in memory at load.

## What the audits found

Each is a way the shape can be broken quietly, and has a test:

- A mode with no analysis notches of its own lost Spectrum's stored split, which the flat model had carried unnoticed.
  The frozen fixtures held the default split, so every reactivity compare stayed identical (`9721854a2`).
- The slice memo kept a caller's own lists, so a list changed in place was answered by its identity (`8922d4873`).
- An orbit save marked a hand-edited section canonical, and it was never repaired again (`0cb9fbedb`).
- Five functions still changed their argument, and a name pattern would not have found them, so the guard reads what the
  code does.

## Where a follow-up would start

- **The music player's own root** (9): `Docs/Future_Work/ShittyMusicPlayer/Settings.md`.
- **Class methods in the edit guard** (3): it walks module-level functions. About 80 public methods of `core/settings`
  classes can take a stored value and rely on the frozen store raising.
- **The rest of a preset click** is the render side's apply: `Docs/Tasks/Performance.md`.
