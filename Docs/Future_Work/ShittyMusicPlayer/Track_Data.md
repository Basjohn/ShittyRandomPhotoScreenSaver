# SMP track data and lyrics

## Summary

Design the storage boundaries at [step
6](02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates). One library service serves
the Dashboard and standalone SMP. Keep user decisions safe, share audio measurements and fetch only the detail a view
requests. Lyrics remain a later feature, local first. Online providers are research candidates pending validation. No
new decoder, account, scanner or background network service.

## Index

- [Design before the first schema](#design-before-the-first-schema)
- [Query fields and saved filters](#query-fields-and-saved-filters)
- [Identity and revisions](#identity-and-revisions)
- [Storage contract](#storage-contract)
- [Analysis payload access](#analysis-payload-access)
- [Publishing and invalidation](#publishing-and-invalidation)
- [Migrations and recovery](#migrations-and-recovery)
- [Expansion rehearsal](#expansion-rehearsal)
- [Lyrics sources](#lyrics-sources)
- [Lyrics in playback](#lyrics-in-playback)
- [Acceptance](#acceptance)

## Design before the first schema

- [ ] **Four plain things keep the library easy to extend,** and no registry of descriptors (lead, 2 January, after the
  audit: there is one owner and one file of SQL, and the machinery would be what nobody dares to touch): one module for
  each subject with its own typed SQL; the [query fields](#query-fields-and-saved-filters) each subject declares once;
  one function that turns "what changed" into "which lists", so that one batch is one notice; and the [test that drops
  what is shown and makes it again](Library_Store.md#1-two-files-five-threads).
- [ ] Use foreign keys, uniqueness and checks for what must hold. No generic property bag, no table of (song, field,
  value), no automatic ORM. A new feature pays nothing for a list until a column or a search surface is admitted and
  measured. The settings, the audio engine and the views own nothing of the database, and the client loads none of it.

## Query fields and saved filters

- [ ] Each section declares its queryable fields once, beside the typed repository handler. Declare a stable
  field ID, type and units, allowed operators and operands, missing-value and multi-value semantics, sort
  and collation rules, dependencies and supported indexed query shapes. A display label can change without
  breaking a saved filter. Offer only fields supported by the current repository and admitted features.
- [ ] Use those declarations for the filter editor, favourites, browsing, sort and dynamic playlists.
  Save a versioned expression of field IDs, typed values, comparisons, All/Any groups and sort order in
  `library.db`. Frozen playlists retain their ordered entry IDs. Bound expression depth, term count and result
  pages. Validate on the host, compile approved operations to parameterised SQL and use stable page ordering.
  Keep SQL and storage names out of saved rules. Preserve an unknown rule on load and explain why it cannot
  run. Silently dropping a clause could broaden a playlist or change what plays.
- [ ] Compare a saved query and the same interactive filter on a fixture with repeated credits, absent ratings,
  unplayed tracks and missing analysis. An unknown tempo cannot satisfy a BPM range. An explicit “never played”
  condition differs from a timestamp comparison. Use small indexed facts for eligible analysis filters and
  mark unavailable facts unknown on cache loss. Filtering must never start measurement or decode a beat map.
- [ ] Keep the existing metadata FTS index lean. If lyrics search is admitted later, give it a separate,
  opt-in, rebuildable index over permitted text only. Ordinary artist/title searches must read zero lyric
  pages. Clear affected search entries when a source is removed or retention expires.

## Identity and revisions

- [ ] Song, file and sound are [three things](Library_Store.md#2-a-song-and-how-it-is-known-again). Repeated playlist
  entries have their own numbers. Do not require a global recording match to create a song. A missing drive changes
  availability without dissolving relationships.
- [ ] Keep a revision for each independently mutable input. A file location change, embedded tag edit,
  sidecar replacement, user correction and decoded-audio change have different consequences. Preserve
  original evidence separately from overrides. Resolve user → file → accepted lookup once at the owner.
  Treat an intentional cleared value separately from removing an override.
- [ ] Use the existing host revision for a coherent published view. Commands carry the expected revision of
  the affected entity and a request identity. Reject or reconcile a stale edit explicitly without discarding
  an unrelated concurrent change. A retried reorder or playlist add cannot apply twice. Bound deduplication
  state. On a missed change notification or host restart, refresh the affected snapshot before applying deltas.
  Playback epochs protect the current display. They never become permanent measurement cache keys.

## Storage contract

- [ ] Use the [existing stores and write rules](Workspace.md#lean-library) and the media host's single writer.
  Reserve stable keys and typed reads in the first schema. Add feature tables with their feature. Avoid one
  database per feature, an all-purpose JSON column, and a join to any large payload for library browsing.

| Section | Store and identity | What belongs there |
| --- | --- | --- |
| Track and source | `library.db`, track ID → source file and revision | User metadata and library relations, file provenance, known audio identity, stream and playable range. Preserve identity through [confirmed moves](Workspace.md#song-identity). |
| ReplayGain input | `library.db`, file revision and tag source | Original track and album gains, peaks, reference and tag family where present. Keep units and distinguish missing from zero. Preferences stay in the [player's own store](Reentry.md#0a4-ssot-owners). |
| Measurements | `derived.db`, audio identity and analysis revision | A small header for duration, format, completeness, measured loudness and peaks. Separate typed payloads for waveform, loudness envelope, album histogram, voice line and beat map. |
| Album loudness | `derived.db`, release edition and member revisions | Aggregate the correct member histograms with the core. Flag incomplete sets. An album edit invalidates its aggregate, never every member's analysis. |
| Lyrics choices | `library.db`, track, edition or range and variant | Explicit selection, language, offset, user corrections and imported text the user owns. Keep text in a separate detail table. Preserve corrections with their base revision on a rescan. |
| Lyrics candidates | `derived.db`, source reference, content revision and parser version | Reconstructible tag or sidecar parses, normalized cues, permitted lookup results and expiring misses. Keep provenance, match metadata, attribution and retention policy. |

- [ ] Resolve playback gain through the [core's existing loudness policy](06_Audio_Core_Design.md#loudness).
  A tag edit changes the input immediately on re-probe. Keep the core's measured values separate. Changing a
  target level, device or playback mode never rewrites measurements. Never store a resolved DSP multiplier
  as a permanent track fact.
- [ ] Use the existing packet hash with stream, playable frame bounds and interpretation relevant to decoding
  (including trim). Until identified, isolate by source revision. Identical sound can share measured data
  without sharing tags, lyrics, play counts or selections. A path, title or album name alone cannot bind a result.
  Keep whole-track bounds today and allow cue ranges later.
- [ ] Keep the [native record](06_Audio_Core_Design.md#measuring-a-song) intact. Each payload declares its
  encoding, units, count and version. Store compact arrays, never a SQL row per waveform point or syllable.
  Preserve beat uncertainty, bar position and pulse information. A caller can request just waveform or just
  gain. No visualizer feed change follows from storing a map.

## Analysis payload access

- [ ] Start with compact SQLite BLOBs in `derived.db`. The repository accepts a typed detail request
  (audio identity, section, variant and optional range) and returns bounded immutable data or an explicit
  availability state. Keep encoding, compression, byte cache and physical location behind that section.
  The consumer never receives a SQL handle, table name or storage path. No second storage engine in v1.
- [ ] Keep measurements distinct from interpretations. A mood rule consumes compatible measured facts and
  carries its own revision. Changing that rule invalidates its suggestions alone. Preserve user overrides.
  Decode again only when a required measurement is missing or incompatible.
- [ ] Finish decoding, analysis and compression before the short write transaction. Recheck the source and
  publish together. Playback of an already prepared track can continue through a busy database. Deliver data
  ahead of use. No database access from an audio callback, render thread, cue advance or frame update.
- [ ] Before adopting any packed file store, demonstrate a measured problem with representative payload sizes,
  including high-resolution variants. Compare cold and warm detail reads, peak memory, database and journal
  growth, eviction and crash recovery under scan and playback. Require a material gain and a recovery proof
  without changing callers. Keep the current store if the evidence is inconclusive.

## Publishing and invalidation

- [ ] One background measurement supplies related outputs in [library priority
  order](Library.md#52-artwork-and-metadata). Coalesce identical jobs. Commit a complete generation within `derived.db`
  and expose only that generation. Validate keys and lengths before use. Reject late results against changed source
  revisions or playback epochs. Distinguish absent, queued, partial, valid, valid without reliable beats, and failed. A
  quiet or uncertain song must not cause endless retries. Keep incomplete results out of complete reads.
- [ ] Follow the core's `measured_by` compatibility gate. Version the storage encoding separately. A changed lyric
  parser reparses only its input. A changed waveform resolution affects its variant. Recompute coupled outputs
  together when their measurement contract changes. Do not promise independent native passes the core lacks.
- [ ] Observe the actual sidecar revision even if the audio file did not change. Recheck a selected sidecar
  on demand after directory changes. Parse tags and sidecars off the UI and playback threads. A rescan of
  unchanged inputs writes nothing. No per-tick SQL, file reads or parsing. Keep list/search projections small.
- [ ] A durable reference can outlive a missing cache entry. Treat this as a miss and reconcile on demand.
  [SQLite does not guarantee atomic cross-file commits under WAL](https://www.sqlite.org/lang_attach.html).
  Never make a durable edit depend on a cache commit. Back up user data before destructive migrations.
  Bound replaceable data by bytes, evict unused variants first and protect active reads. Keep eviction accounting
  off the playback clock. Clearing the cache must never delete user edits or trigger a whole-library rebuild.

## Migrations and recovery

- [ ] Keep store schema, payload format, analysis algorithm and client protocol versions independent. A parser upgrade
  cannot force a schema migration. What two programs of different age can say to each other is [the pipe's
  rule](Music_Process.md#3-the-pipe): the same number, everything; another one, the basic set.
- [ ] [Versions, copies and failures](Library_Store.md#7-versions-copies-failures) hold for both files. Never drop user
  content to repair derived state, and never show an empty library for one that cannot be read.

## Expansion rehearsal

- [ ] **Before the first form is fixed,** three additions are tried in fixtures and thrown away: a part of a file with a
  [bookmark](Library.md#bookmarks), which survives a move; a mood with its rule, which reads no audio when what it needs
  is there; a saved filter with a field nobody knows, which is kept and says why it cannot run. Each goes in through its
  own module, a new table and its tests. If one needs a change elsewhere, the design is changed first.

## Lyrics sources

Research for the later lyrics step. Start with local sources and one chooser. Keep online lookup off until
the user requests it and the provider's terms for display, attribution, caching and distribution are verified.
No service was tested against private music. Keyless access alone grants no assurance of redistribution rights.

| Option | Fit and limitations |
| --- | --- |
| Local files | First choice for synced playback. Match the exact track stem beside the file, including language variants such as `Track.en.lrc`. Accept an explicit file for read-only or differently organized libraries. Handle plain text, LRC line timing and recognized [enhanced word timing variants](https://github.com/ESLyric/feedback/issues/44). Treat ambiguous syntax as text or line timing. |
| Embedded lyrics | Read the existing local tag source. [ID3 USLT and SYLT](https://id3.org/id3v2.3.0) can carry plain or synchronized text, language and descriptions. Respect the SYLT time base. Never read MPEG frame numbers as milliseconds. Prove each supported container and tag through the native probe. |
| [LRCLIB](https://lrclib.net/docs) | First online candidate. No key or signup. Plain and synced lyrics, duration, record ID and instrumental flag. Prefer a chooser using metadata-only v2 search while available, then fetch the chosen ID. V2 is beta. The direct get endpoint can consult other sources. Its duration tolerance of two seconds cannot prove an edition. |
| [lyrics.ovh](https://github.com/NTag/lyrics.ovh/blob/main/README.md) | The documented artist/title endpoint needs no credential in the request and returns plain text or a miss. Weak edition matching and no documented timed payload. Evaluate only as a manually chosen secondary source if terms and service reliability pass. |
| Local [TTML](https://www.w3.org/TR/ttml2/) | Future import option for richer timed spans. Reserve overlap, roles and language in the cue model now. Implement only a tested subset later with bounded parsing and no external entities or remote resources. |

- [ ] Start with an explicit user choice, then matching local sources, then an offered online result.
  Within local sources prefer the requested language and a verified timed variant. Keep alternative versions
  available. Preserve the selected file or provider ID across restarts. If it disappears, show that state
  and offer alternatives. A different mix, live take, clean version or uncertain match needs a choice.
  A confirmed local recording may have original text, translation and romanization side by side. Link variants
  by stable document IDs and timing, never a shared row number. Let the reader select a secondary line.
- [ ] Offer **Find lyrics** for a local recording. Preview title, artist, release, duration, language if known,
  timing quality and provider. Never send audio, fingerprint, path, queue or listening history. Send only
  required search metadata. No queries during scanning, automatic uploads, scraping, tag rewrites or per-song
  sidecar creation. A picked local file remains untouched. User-owned imports can be kept inside the library.
- [ ] For LRCLIB identify the client, serialize requests, honour Retry-After, time out and cancel stale work.
  Cache only as permitted. Apply the [lookup policy](Workspace.md#lean-library) to definitive misses, scoped
  to query and provider. A timeout, rate limit or outage is not a miss. Separate instrumental, no result,
  unavailable, malformed and offline. Never fetch a second provider silently or persist restricted text via edits.

## Lyrics in playback

- [ ] Use the [movable Lyrics pane](04_Full_Player_Mock_2026-11-11.md#lyrics-and-artist-imagery).
  One document supports plain paragraphs, timed lines and optional timed spans, language, alternate translation,
  role, overlapping voices and repeated lines. Preserve original text and line breaks. Normalize times to signed
  integer media microseconds. Apply source offsets once and user adjustment separately. A positive user delay
  displays later. Keep verse breaks, simultaneous cues and explicit silence. Never infer word timing from beats.
- [ ] Use the audible position and track generation already used by Now Playing. During a crossfade follow the
  same foreground-track change as title and artwork. On seek, loop, resume, device change or rate change,
  locate the active cue from the new position. Pre-index boundaries for overlaps. Advance incrementally during
  play. Stop updates when hidden. Reject stale events on source or track changes.
- [ ] Slide the current phrase into a comfortable reading band. Keep neighbours stable, wrap long lines and allow
  right-to-left scripts. Manual scrolling reveals **Return to current line**. An explicit seek action on a
  timed line uses the existing seek command. Show source, language and timing correction in the pane menu.
  Untimed text stays freely scrollable. External playback never borrows lyrics from a same-name local track.

## Acceptance

- [ ] Step 6, use [isolated library fixtures](Workspace.md#lean-library). Compare the existing 100k-song
  budgets with and without payloads. Count detail reads on first paint and scroll (zero). Test duplicate
  audio with different tags, moved and retagged tracks, changed trim, album edits, late jobs, interrupted
  publication, backup restore and cache deletion. Verify gain and waveform reads leave beat and voice data cold.
- [ ] Later, test synthetic multilingual lyrics, repeated timestamps, offsets, missing end times, overlapping
  vocals, huge and malformed inputs, changed sidecars, seeks, pause, crossfade, window transfer and stale
  replies. Mock rate limits, unknown matches, offline use and revoked access. Count outbound requests on
  scan, relayed playback and local-only use (zero). Prove the library and audio still work without lyrics.
