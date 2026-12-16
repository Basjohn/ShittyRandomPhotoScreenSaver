# HISTORICAL WORK: pause, wake, display loss and Settings (13 to 16 December 2026)

## Summary

A closed historical record of the work on pause, wake, display loss and Settings that followed the operator's long soak
run. It lists what was done with commits, grouped as pause, wake and display loss, feeds and images, and tests and
tools, and notes the choices decided against. Nothing in it is open or authoritative; live follow-ups are in the
Watchlist and Side Defects lists.

## Index

- [Scope and status](#scope-and-status)
- [What was done](#what-was-done)
  - [Pause](#pause)
  - [Wake, display loss and Settings](#wake-display-loss-and-settings)
  - [Feeds, images and logs](#feeds-images-and-logs)
  - [Tests and tools](#tests-and-tools)
- [Decided against](#decided-against)
- [Where a follow-up would start](#where-a-follow-up-would-start)

## Scope and status

Closed by the operator on 16 December 2026. Nothing here is open or authoritative: the owners named below hold the
current rules, and the live lists hold what may come back. The plan was `Soak_Followups.md`; its full text is at
`git show c60626c4e:Soak_Followups.md`. Every commit: `git log 13622bc30^..c60626c4e`.

It began with the operator's 10.7-hour soak of 13 December and ended with three reports of 15 December: Settings over a
pause left PAUSED up with no Visualizer, clicks went through PAUSED, and a display loss ended the locked saver on black.

## What was done

### Pause

Owner: `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`; bugs R-290 and R-294.

| What | Commits |
| --- | --- |
| PAUSED Float, and Move Every 10 Minutes against burn-in | `f50cb81fe`, `318aa717c`, `75666ae20`, `1f69d64f2`, `8a99945bd` |
| Clicking PAUSED resumes | `e1200ce15`, `0649ae645` |
| Idle counts activity anywhere on the PC and holds until a manual resume | `225673a5a` |
| A pause ends the Visualizer's session, keeps its frame and rebuilds it gently (6B-1) | `7d1680781`, `5972822bd`; the first try `51a39a383` was reverted in `2f3f5bbbc` |
| A pause cancels an open Edit | `825087a11` |
| Pause, Settings and Exit glyphs; Minimize built and parked | `e3bf67a3a`, `91beea539` |
| The imposed crossfade draws only visible steps | `62b4eea7c` |
| Resumes fetch only what is due (Gmail, Steam artwork) | `07569549e`, `a4da1efb5` |

### Wake, display loss and Settings

Bugs R-291 to R-294; decision 19 of the pause document.

| What | Commits |
| --- | --- |
| Only displays SRPSS is shown on count, a power-on is no loss, the same display's return resumes | `af541edd3`, `3310e411b`, `fd89ff881` (C1) |
| A display loss no longer ends the locked saver on black (R-292) | `4a1656ae7` |
| A display loss no longer corrupts the heap (R-293, native core) | `be90f68a7`, `d5ad693c1` |
| Settings opens over a paused saver in every build, on every desktop (R-291) | `e26460581` |
| Settings takes an earlier pause over, and its close is the resume | `527f8c775`, `4f3a80bac` (C6) |
| A paused Visualizer always has a frame | `ae86ec19a`, `22a14241c` (C2) |
| Pause and dark displays hold the same work, caught up once | `368481369` (C4) |
| Nothing passes through PAUSED; the waking input only wakes | `24df6a00d`, `c71c9fb23` (C5) |
| No old or missing Visualizer frame at a wake | `254e5cc5e`, `9b7532da8` (C7) |
| An AUTO-PAUSE due in the dark, and a display lost in the dark | `95bfcf4f3` (C9), `0b7d0f4f7` (C10) |
| The Visualizer's park has its own module; a failed renewal keeps the worker | `6e05d2a48` (C8, C12) |
| Folder buttons copy the path on a secure desktop (R-02) | `7fbab5d66`, `247ebfdbd` |
| Spectrum frees what the last mode drew with | `6047bc13c`, `247ebfdbd` |

### Feeds, images and logs

Owners: `Docs/Reference/Feeds.md`, `Docs/Reference/Image_Quality.md`, the Logging guide.

| What | Commits |
| --- | --- |
| Each source on its own slot, one commit per catch-up, one log line per refresh | `b87677a80`, `6311d4f2c`, `f34ca834b`, `f43796500`, `905900ab5`, `f736bde61`, `4804fe227` |
| One 512 MB cap per decode; only over-cap JPEGs decode reduced | `903593ad0`, `7cf738967`, `e8b8ca1ac` |
| Handled conditions are no ERRORs; a long run keeps its first log file | `bf816fce9`, `5c9a1b9a3`, `e504db75d`, `e2e8e0566` |

### Tests and tools

| What | Commits |
| --- | --- |
| No `.screen()` in the product, the tests or the tools (R-278) | `386832214`, `8e1c649a6` |
| `d1_run`: `--private-desktop`, pause and dark steps, a real double click, allocator figures | `6619d280c`, `a474c2610`, `016e0e0b2`, `b7c94ba7b` |
| A real display loss put back by itself (`display_control.py lose`, `display_loss_run.py`) | `22f624aca`, `d5ad693c1` |
| Fade tests check what the card does (`Docs/Guides/Test_Durability.md` 5.4) | `f6dfdb41b`, `b7a7cd8c2` |
| Test runs stay out of the product's logs; the frame trace keeps renewed sessions apart | `211b14a35`, `2633aa343` |
| The reactivity store knows Bubble's Glow Brightness program | `c60626c4e` |
| Stale tests and guards | `f2273c8eb`, `239617c91`, `d4da11a75`, `a2ae08493`, `e1b035ba2`, `af174e99e` |

Two Sonnet High audits (to `6e05d2a48`, then to `6047bc13c`) found no crash, black card or stuck state. The display runs
are in R-294.

## Decided against

- **Freeing the Visualizer's native content during a pause (C3; operator, 16 Dec).** Measured: at most about 58 MB, on
  the 3D modes only, for a native build and a rebuild of the mode at every resume. Figures: the pause document, decision
  2.
- **The release with a still (R-290's first form), a retarget instead of a rebuild at a display's return, mode and
  preset changes while paused** (operator, 14 Dec).
- **Any change to the Reddit helper for the folder buttons** (operator, 16 Dec).

## Where a follow-up would start

- `Docs/Tasks/Watchlist.md`: a monitor switched off by its own button, a wake by mouse from Windows' own display
  timeout, the saver on Winlogon's own desktop, three feeds that once refreshed twice.
- `Docs/Tasks/SideDefects.md`: the memory kept by a display the Visualizer moved away from.
