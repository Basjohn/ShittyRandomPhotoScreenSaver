# Steps 6 and 7 · The library's storage and the Dashboard's panes

## Summary

The library's database (step 6), which the music's process owns and alone writes, and the Library & Playlists entry with
its two independently movable panes (step 7). It holds the identity and schema decision, what each pane does, the
persistence layout and what each event may write. All boxes are future work.

## Index

- [Scope and status](#scope-and-status)
- [3. One Library & Playlists widget entry, two movable panes](#3-one-library--playlists-widget-entry-two-movable-panes)
  - [3.1 Identity/schema decision (mandatory preflight)](#31-identityschema-decision-mandatory-preflight)
  - [3.2 What each pane does](#32-what-each-pane-does)
  - [3.3 Persistence layout and initial DB](#33-persistence-layout-and-initial-db)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026, waits for its
[step](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates)

Read [re-entry and the launch gate](Reentry.md), [Settings §14](Settings.md) and [style at first
paint](05_Theme_Skin_Studio.md). [Mock R7–R10](04_Full_Player_Mock_2026-11-11.md) distinguishes Library, Playlist and
the eventual compact queue.

**Order (operator, 23 Dec: no prototypes).** [Plan 02's
ladder](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates) decides: the sound, the
player and the library database come first, so the two panes show real songs from their first frame. The empty state
below is what a user without a library sees, never a stage of its own.

**Step 7 | MusicWorkspace capability + independent Library/Playlist panes**

- [ ] One `Library & Playlists` Settings entry, two independently routed/resized/movable QML panes; master capability
      and ordinary on/off, pane visibility, proper CUSTOM and Dashboard profile persistence.
- [ ] Pane UI on the real library, its empty state included, and same-generation icon/theme/hitbox/native Quick geometry
      tests. Render both panes through section 8.2A semantic styles and Studio-derived motion tokens from first paint,
      including zero-radius, nested radii and disabled-motion proof; no hard-coded one-off QML skin. The family registry
      alone starts no music's process.
- [ ] **Gate, step 7:** two distinct rectangles can be moved onto different monitors and restored; only one Settings
      row/family and one neutral library ownership authority. Other widgets/visualizer unchanged.

1. Prove that the disabled process stays dormant behind [the launch
   gate](Reentry.md#0a2-the---smp-gate-operator-gate-smplibraryplaylist-behind---smp-until-production-ready-and-feature-rich)
   (built). Establish one family and its grouped navigation before drawing either member. The player's side of Settings
   comes with this step
   ([when](Settings.md#140-one-settings-window-the-same-pages-one-owner-of-the-values-lead-23-dec-2026)).
2. Drive both empty states through real descriptors, binder and `rendering/quick/display_presenter.py`.
   Move one pane across displays, cancel, then save. Inspect `rendering/quick/custom_layout_owner.py` to
   ensure the other member and unrelated slots remain identical.
3. Admit the [appearance proof](05_Theme_Skin_Studio.md) with blank views. Exercise delayed model arrival after
   hiding one member. Verify no audio or library backend appears merely because the descriptor exists.

## 3. One Library & Playlists widget entry, two movable panes

### 3.1 Identity/schema decision (mandatory preflight)

Recommend `music_workspace` as one capability and one Settings navigation item. The *retained presentation members* need
separate stable IDs (illustratively `music_library` and `music_playlists`) because `WidgetRuntimeManager` and
`OrdinaryFamilyPresentationBinder` currently require one widget ID per display-visible, retired, movable presentation
root. Store their layout in one coherent canonical `widgets.music_workspace` subtree with two named geometry branches or
equivalent existing layout descriptor mechanism:

```text
widgets.music_workspace:
  enabled: bool                      # master ordinary ON/OFF (not capability activation)
  library:
    visible: bool                    # per-pane opt-in; not a second family activation
    monitor: route                   # preserve physical display identity
    position: placement              # current ordinary/CUSTOM layout vocabulary
    [content_extent, semantic child geometry only if actually consumed]
  playlists:
    visible: bool
    monitor: route
    position: placement
    [content_extent, semantic child geometry only if actually consumed]
  [shared appearance and browsing/selection settings, where legitimately profile-local]
```

**Critical integration audit:** `rendering.widget_descriptors`, `core.settings.widget_family_catalog`,
`capability_activation`, `WidgetRuntimeManager`, display route filtering, Settings SETUP, CUSTOM ten-slot
load/save/undo, stored geometry normalization, pane-specific close/restore, Guided Setup and `Docs/Contracts.md` must
agree. If this one-Settings-entry mapping is simpler with current canonical `widgets.music_library` /
`widgets.music_playlists` children, that is acceptable **only if** the UI groups them as ONE feature and there is
exactly one capability/master authoring authority; never silently create a second widget Settings entry. Define
canonical mapping once and test it through both schema and retained Quick projection.

- [ ] One Settings row **Library & Playlists**, not two separate widget rows; page offers Library and Playlists
      subsections/toggles plus their shared controls. One family activation button and one master ordinary enable. Both
      pane toggles can be independently changed without toggling the family.
- [ ] One selected default arrangement can show both panes on Dashboard or just one, but selection is operator editable
      and route-aware. Independent rectangles are real, not fake columns inside one unmovable card. Each pane can live
      on a different participating display if the operator places it there.
- [ ] Parent pane geometric intent uses existing anchor/margin and CUSTOM rect/slot semantics; child roles are declared
      stable across data updates. Library track rows and playlist items are **not** new draggable top-level widget
      identities.
- [ ] Each pane can be independently moved, resized, hidden/closed/restored. Dragging the library does not move
      playlist; resizing playlist does not reflow library except through intentionally selected global automatic stack
      policy. Preset/click/edit semantics remain coherent across separate displays.
- [ ] When a pane is hidden, release only its per-display view/adapters and what they lease. Ordinary OFF, by a layout
      slot too, retires both panes and nothing else: the player stays and music plays on. Only turning the feature off
      in SETUP ends it: music that plays then fades out in [the music's
      process](Reentry.md#2a-one-player-per-user-session), and the queue and position are saved for the next start
      (operator-approved, 13 Dec). In Full view the displays come back first, as when it is closed.
- [ ] When both panes hidden and no playback/library background jobs are authorized, the media host closes or rests its
      library connections; avoid persistent IO threads solely for a toolbar label.
- [ ] In SMP desktop host these same pane IDs are separate dockable/splittable regions, not SRPSS CUSTOM editor
      impersonations. Dashboard uses current retained scene/edit mechanisms.
- [ ] Test display transfer, monitor off/return, mixed DPI, saved layout slot, theme, double click, selected Edit
      mapping, disabled family and Settings restart. No saved rect disappears because its pane is hidden.

### 3.2 What each pane does

**Library pane:** folder picker; incremental scan progress/status/cancel; live list of indexed tracks (track, title,
artist, album, duration, optional genre), filter/search/sort, explicit refresh/rescan, track properties, safe
missing/unknown file treatment. Do not require audio output to browse files. Search/selection must be keyboard
accessible; large collections use bounded pagination/virtualization rather than thousands of simultaneous Quick
delegates. The search and filter entry points of this pane follow the full-player mock: a search glyph that opens a
library filter drop-down and a favourites heart that applies the favourites filter, both owned by one filter owner
(§5.1; mock R7, R8). The plain search comes first; the glyph pair is the long-range shape.

**Playlist pane:** list of named playlists; create/rename/delete with confirmation; select list, order items by
drag/move/keyboard, add/remove selected tracks, reorder persistently, explicit save, distinguish frozen playlist vs
dynamic query. The *current queue* is a tab/view **inside the playlists pane**; this is not a third separately placed
widget unless operator later authorizes it. Support an empty playlist gracefully. In the full-player mock the right
column's "Playing Tracks" is this same Playlist pane shown as a compact presentation (artwork, title, artist, duration
and a menu per row, the playing row highlighted); it is one widget entry with the pane, not a second widget (§4.1; mock
R10).

**Interaction between panes:** selecting Library tracks and 'Add to playlist' should update Playlist pane through shared
immutable library/playlist revision (not direct QML-to-QML references). Independent layout roots but one client, which
asks the media host. Deleting a playlist never deletes tracks. Duplicate named playlists require a clear policy.
Missing-file entries remain visible/repairable rather than silently disappearing and reindexing the playlist order.

#### Reading and navigating the Library

- [ ] **Start dense, stay readable.** Try a narrow status gutter, Artist, Title, Album, Duration, Plays, favourite
  and trailing menu in that order. Give the title slightly stronger ink, keep albums secondary, right-align
  durations and counts with tabular figures. Keep artist names separately reachable under the
  [clickable names rule](Library.md#clickable-names). Underline just the name under the pointer or keyboard,
  never the commas, ampersands or “feat.”. Keep a clear selection target away from links.
- [ ] Compare compact (22–26 logical px), standard (29–34) and comfortable artwork rows (40–48) as starting
  studies. Font metrics, accessible targets and user scaling win. Preserve user column widths and order.
  Use faint alternate shading only where it helps the eye follow long rows. Avoid a rule under each song.
  Reserve the leading and trailing action spaces so hover, favourite and playback changes never shift text.
  Keep filled favourites visible. Reveal the other actions on hover, selection or keyboard focus.
- [ ] Preserve distinguishing endings such as live venues, remaster years, mix names and classical movement
  numbers. Try middle elision when adjacent names would otherwise appear identical. Show the full accessible
  name and reveal it on focus or hover. Avoid automatic marquees. Test long credits and mixed scripts.
- [ ] **Show where the listener is.** A compact path such as **Music › Artists › Broadside** replaces the
  generic heading when drilling down. Show counts where useful (48 tracks · 3 albums). Earlier segments go
  back to their saved list state. Keep one scoped search field. Show its scope even with text entered, such
  as **Library** or the playlist name. The Tracks magnifier opens advanced filters. Both it and the heart
  use the [same filter](Library.md#51-first-class-favorites-groups-and-browse-modes).
- [ ] Make active filters removable in place. Bound their footprint to one line, e.g. **Favourites ×  Rock ×
  2010–2019 ×  +3**. The overflow exposes remaining filters and Clear. Keep a visible indication when folded.
  The index follows the sorted field, with meaningful buckets for digits, symbols and other scripts. On Plays
  or Duration show relevant ranges or omit the index. Never jump by artist under a numeric heading.
- [ ] Preserve the visible track and its approximate offset, selection, keyboard focus, sort, filters and
  navigation history across list/grid changes, swaps, resizes and revisions. Anchor by identity, including
  occurrence in an ordered list. When an item disappears, retain a nearby surviving neighbour. Never snap
  someone browsing back to playback on a track change. Offer a direct return to the playing item.

#### Queue and playback identity

- [ ] Allow all these states to coexist. A reserved play mark and accent edge with a restrained tinted row
  identify playback. Paused keeps the identity and changes the glyph. Selection uses a separate quiet fill
  across one or many items, keyboard focus a clear outline and hover a local tint. Mark the next item lightly.
  Use a static status glyph, never a row of continuously animated meters. A play **action** on another row
  must be visually distinct from the persistent playing **indicator**. Keep status and actions accessible
  by keyboard, including the row menu. Never depend on colour alone.
- [ ] Distinguish **Playing Queue (12)** and its view menu from a named saved playlist and from a dynamic
  group. In the same list use a collapsible Recently played region, the current occurrence, then **Up next**
  with remaining upcoming duration where known. Keep the dividers quiet. In a tiny pane preserve the current
  and next entries first. Repeat artwork can stay quiet. Mark only the playing occurrence of a repeated song.
  Differentiate explicit requests from automatic continuation where the queue knows the difference.
- [ ] Show a precise insertion line on reorder, a count for a dragged selection and distinct feedback for
  enqueue versus replace. Keep the destination legible while scrolling. Preserve unavailable entries in order
  with a reason and repair action. A normal reorder must never look like moving a pane in SMP Edit.
- [ ] During a crossfade use the [engine's track identity](06_Audio_Core_Design.md) at the midpoint. Library,
  queue, title, progress, details and any toast agree on the same occurrence at the same update. Never start
  the next title at zero if the incoming song is already several seconds in. Art can blend through the join.
  Discard obsolete results on skips, seeks and replacement. Never drive identity from the cover's arrival.

#### Empty and interrupted states

- [ ] Provide Add Music and Open Files in an empty Library. An empty queue offers browsing. A filtered list
  with no results names the active constraint and offers Clear. Keep the idle transport in its normal position.
  A missing folder retains rows, location and repair action. A damaged file has a small warning with accessible
  details. A disconnected output explains the pause and offers device selection. Keep errors local to their
  owner. Never repaint the whole window or open a blocking dialog for ordinary background work.
- [ ] For optional preparation show one quiet line, e.g. **Preparing music · 1,246 of 3,685**, with a restrained
  progress line, details and pause or stop. Use an honest indeterminate count while discovering files.
  No per-track spinners or modal scan. Listening, searching and editing continue. Respect the
  [background work priorities](Library.md#52-artwork-and-metadata).

### 3.3 Persistence layout and initial DB

**Step 6 | Indexed library + editable saved playlists, in the music's process**

- [ ] Shared-root SQLite DB with isolated test root, transactional migrations/backups and a safe scanner in the media
      host that reads tags and art through the core's probe
      ([03](03_PCM_Source_and_Native_Core_Seams_2026-11-09.md#mc-native-media-core)); how a song is known again stands
      [below](#song-identity). Implement this section's identity/provenance, mandatory FTS5, query indexes, paged
      immutable models and bounded write transactions from the first schema version. Indexed list, search, sort, track
      status, playlist create/rename/reorder/add/remove; all of it also while nothing plays and no device is there.
- [ ] Background bounded/cancellable scanning + immutable revisions; correct missing/renamed/unavailable track identity,
      a second media host refused, safe GUI virtualization.
- [ ] **Gate, step 6:** sizable real folder can be indexed and playlist edited with GUI responsive, and every action
      survives restart/Settings opening. No track file altered.

1. Prove storage isolation before opening any DB. Start with a migration round-trip, a crash in the middle of a write
   and a second media host that must not start. Demonstrate that the previous schema remains recoverable and a failed
   commit publishes nothing.
2. Index a bounded test root, persist identities, page one query and edit one ordered playlist end to end.
   Inject a rename plus an ambiguous duplicate, a stalled reader and stale scan completion.
3. Scale only after restart, cancellation and durability pass. Test two programs as clients of one media host before
   step 9, and again with the real products at step 11. [The library's chapter](Library.md) owns richer metadata and
   browsing.

**Database architecture decision (16 Nov 2026): use SQLite, with a deliberately designed schema and query model from its
first version.** The library database is not a home-grown native storage engine: SQLite already implements performant
native B-tree/FTS indexes and ACID transactions. Avoid a custom C++ DB or live ORM objects per QML row unless
measurements prove a need. The first schema version must accommodate future detailed metadata and high-frequency library
edits without a destructive rewrite.

**Operator's test-storage decision (16 Nov 2026; binding at steps 0 and 6):** all SMP **library database read/write,
scan, index/FTS rebuild, bulk-edit, backup/restore, migration, WAL-concurrency and large-fixture performance tests** use
a deliberately isolated per-run root beneath `D:\Temp\SRPSS\SMP_Library_Tests\<run-id>\`, **not the checkout's SSD,
`%APPDATA%`, a process-default temporary directory, or any user's live library**. Pass the absolute location explicitly
to `StorageRoot`/the harness; no environment variables or implicit temp-path fallback. This keeps repeated large writes
and generated fixtures off the repository drive and provides a useful slower-storage stress baseline. **Drive letter
alone does not prove HDD:** the operator/lead checks and records the actual storage type and free space. Keep the
existing SSD reference targets as reference targets, report HDD cold/warm read latencies, sustained scan/index/commit
throughput and p95/p99 separately, and do not silently redefine a miss as success. An explicit later, separately
approved SSD spot check may validate the SSD-specific target; routine or unattended runs remain on `D:\Temp`. Preflight
estimated fixture footprint and disk headroom, cap generated output, exclude production music files, and delete only the
precisely owned test-run directory after verification (retaining evidence when requested). If the D: root is unavailable
or lacks safe headroom, **fail/skip visibly** rather than writing to SSD or real-user paths.

- [ ] <a id="where-the-library-stands"></a>`LibraryRepository` lives in the media host and owns the stores. **They stand
      in the data root all products share** (operator, 2 January 2027), beside the sign-ins and caches: the folder
      `library` in `get_app_data_dir()` (`%APPDATA%/SRPSS/library/`, on Linux `~/.config/SRPSS/library/`), with an
      isolated `StorageRoot` for tests. One root, one rule for what is shared. Only a company's roaming profile copies
      that folder at sign-out; for that, and for a library too big for the system's drive, its place can be moved as a
      whole. Where it went stands in the standard folder, with [the lock](Reentry.md#2a-one-player-per-user-session),
      never in one product's settings. If that place is a network drive, the player says so and refuses it: a live WAL
      database does not work there. Media files may lie anywhere. Keep theme/layout/profile preferences out of library
      tables.
- [ ] **How it is stored, read and scanned** is decided in [the library's store](Library_Store.md): the tables, a song's
      identity, lists, search, scanning, versions, copies and the pieces it is built in. Short: one writer in the
      music's process, `library.db` beside `derived.db`, a list held as its order of numbers, missing only when proven.
- [ ] <a id="lean-library"></a>**The library stays lean for years (operator, 25 Dec): sleek, quick to load, to edit and
  to extend.** Where an idea would cost that, the idea is changed, and the operator is shown the options. **Speed is the
  measure, not size:** a few hundred MB are fine as long as nothing loads slower for it. So what was measured of a
  song's sound lies apart from its row: in the row it made all songs in order of title take 303 ms in place of 83, and
  one field of 5000 songs 1058 in place of 3 (100,000 made-up songs, hard disk).
  - **Three stores, by what a loss would cost:** `library.db`, what the user made and the facts a list needs, the only
    one that is copied for safety; `derived.db`, analysis and permitted lookups, filled again on demand, and a miss
    never sends an unasked request; pictures as files in one folder, named by the hash of their content. Thumbnails have
    a ceiling in bytes, pictures the user chose have none and are never cleaned away. **No picture is ever a value in a
    database.**
  - **What each event may write.** This is also the table in the code, `EVENTS` in `smp/library/writes.py` `[~]`:
    whoever writes names its event, and a test holds the two together. 1 MB is free for each; the numbers of work that
    nobody waits for are ceilings, and a song counts once a day however often it comes again. Those of the scan come
    from a library of 200,000 songs with the real tables: 22 kB a song into the journal in pieces of 500 and 37 in
    pieces of ten, up to as much again into the file, and room; L4 measures them again with the real scanner, L8 those
    of the measuring. For a hand's act they are a measure that only the log holds it to.

    | Event | In the code | At most | Writes | Must not |
    | --- | --- | --- | --- | --- |
    | Rescan, nothing changed | none | nothing | nothing at all | touch a row to note that it was seen |
    | File new or changed | `scan` | 100 kB a song, 16000 MB a day | that song's facts and its search entry | touch hearts, groups, edits |
    | File moved or renamed | `moved` | 100 kB a song, 4000 MB a day | its place, if the song [is known again](#song-identity) | make a second song of it |
    | File gone, or its drive | `away` | 100 kB a song, 100 MB a day | one mark for the folder or the drive | one write a song; deleting anything |
    | Keys, search words or what is shown made again | `shown` | 100 kB a song, 16000 MB a day | keys, sort texts and search words, in idle time | touch what the listener or the file says |
    | Heart, rating | `heart` | 64 kB a song, never held back | one row in one step | rewrite a list |
    | A song played | `played` | 128 kB a song, never held back | its count, the time and [the play](Library_Store.md#3-the-tables), once, at its end or when left | write while it plays |
    | Playlist, group, bookmark | `list` | 64 kB a song, never held back, flushed | one row for each entry | rewrite the list |
    | Words edited by hand | `edit` | 300 kB a song, never held back, flushed | the edit, and what is shown of it | touch the file's own words |
    | Picture set | `picture` | 64 kB a song, never held back, flushed | one reference, one file, [where the listener wants it](Library.md#save-artwork) | copy a file that lies in the music folder already |
    | Missing songs cleared | `clear` | 100 kB a song, never held back, flushed | the songs go, their words stay in the playlists; a copy comes first | touch songs that are only away |
    | Measured | `measured` | 128 kB a song, 8000 MB a day | the sound's row and parts in `derived.db` | touch `library.db`: the key in the file's row is an event of its own, named with L8 |
    | Lookup | `lookup` | 32 kB a song, 500 MB a day | permitted results in `derived.db`, definitive misses up to 30 days within provider limits | ask again at every look |
    | Artwork found by the order | `cover` | 32 kB a song, 1000 MB a day | the chosen source and the folder's date in `derived.db` | search the folder again while its date is the same |
    | New library, new form, copy given back | `renew` | 2 times the file, never held back | another file, which takes the place of the one before | change a file in itself |
    | A copy before something big | `kept` | 1 time the file, never held back | one file | keep more than three of them |
    | The weekly copy | `copy` | 4 times the file | one file, when a week is over and something of the listener's changed | copy the same again |
    | Empty pages given back | `rewrite` | 3 times the file | the file once, at most once a month | run while somebody asks for something |
    | Queue and position | none | | [a record of their own](Hosts.md#one-program-on-the-screen-one-for-the-music-lead-23-dec-2026), not in `library.db`: the place on pause, close and once a minute at most, the queue when it has changed | go with every tick of the seek bar |
    | Playing another player ([the switch](Media.md#42-source-and-media-provider-arbitration)) | none | nothing | nothing | enter foreign songs into the library |

  - **Upkeep without churn:** freed pages are used again; a full rewrite of the file happens only when a quarter of it
    is empty, idle, at most once a month. What nothing refers to any more (a picture, a measurement) goes in the same
    pass. Songs missing stay until the user clears them.
    - <a id="write-brake"></a>**It cannot run away** (operator, 2 January 2027: "be careful of waste/churn, especially
      on I/O ...
    after we're confident it won't go rogue with churn/writes"). Built `[~]`. The thread that writes counts its bytes,
    journal included, out of SQLite's own index of the journal; beside what the system says of a process with 2.9 MB
    written that is 0.1 % more. Work nobody waits for (a scan, measuring, upkeep) has a ceiling for each day and for the
    songs it was about in it (one by the hour would stop an honest first scan, and not a slow circle); above it that
    work stops until the next start, and the log says which event wrote how much. What the listener does is never held
    back.
  - <a id="from-d-to-c"></a>**From D: to its real place, once and on proof.** While it is built, the library of *every*
    run from source lies on the D: root as well, not only that of the tests: the store refuses every other place in such
    a run (`place_of_trials`, `refuse_a_real_place` in `smp/library/files.py`, which go with this step). It moves to the
    shared folder when a made-up year and a real week of use hold the table above, counted by what the system says the
    process wrote (`GetProcessIoCounters`, `/proc/self/io`), not by our own count. Speed is judged on D: too: what is
    quick on a hard disk is quick everywhere.
  - **Growing later costs little:** a new idea names its event, its writes and its ceiling in the table above before it
    is built.
  - **Held by tests:** a second rescan writes 0 bytes; a year of made-up use (20,000 plays, 5000 hearts, 200 list edits,
    weekly rescans) leaves `library.db` within 10 % of a fresh one of the same content; deleting `derived.db` loses
    nothing the user made; at 100,000 songs the first page comes in under 50 ms on the hard disk.
- [ ] <a id="song-identity"></a>**A song's identity:** a number of its own that is never given twice; its path is only
      where it lies. [How it is known again](Library_Store.md#2-a-song-and-how-it-is-known-again) after a move, a retag
      or both, and when it is not. Two recordings are never made one because title and length are the same. Proved on
      real files: moved, renamed, retagged, moved and retagged, copied and then deleted, two that fit, none that fits.
- [ ] **Evidence at step 6:** 50,000 and 250,000 made-up songs with Unicode, songs that look alike, missing and network
      paths, several values in one tag and edited albums; query and edit budgets beside a running scan, cold and warm,
      and with two programs that ask at once. Writing tags back into a file is a job of its own with a journal, and is
      never claimed to be one step with the database.
- [ ] Before the player's own window (step 9): Dashboard and player on one media host show the same revision, and backup
      and restore are proven with both connected. Keep the database out of settings JSON.
