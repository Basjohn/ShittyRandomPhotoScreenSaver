# Just Make It Work Pools

This file owns the wallpaper pool's source, persistence and provider contract. Wallpaper acquisition is separate from
the FEEDS news-widget runtime in [Feeds](Feeds.md), with which it shares the core.

## Wallpaper feeds

Wallpaper feeds (Settings → Sources → Wallpaper Feeds, `sources.rss_feeds`) are a separate product from the FEEDS
widget. They maintain an image pool for wallpaper rotation, not a list of stories, but acquire through the same core.
`sources/rss/coordinator.py` owns the pool.

- **Documents.** Each feed is a `FeedSource`, which gives conditional requests, persisted backoff, a last-good document
  and bounded DNS. Custom URLs retain standards-based feed discovery and the generic JSON image-listing adapter. Named
  pools use strict provider response admission (below). Reddit
  hosts share the Reddit widget's request quota.
- **Images.** `sources/rss/image_fetch.py` streams each image through the shared vetted public-image path
  (`core.feeds.artwork_transport.iter_public_image`). An image is admitted only when it fills every connected display in
  fill mode without upscaling. A too-small image is refused from its header after a few kilobytes, and refusals are
  remembered (`MAX_REJECTED_URLS`, re-judged after `REJECTED_URL_TTL_DAYS`). A far larger image is stored right-sized
  once.
- **Pool and rotation.** The pool target is `TARGET_TOTAL_IMAGES`, with an on-disk byte cap. Once per process session,
  up to a third of the pool is replaced, stale images first. An old image is retired only after its replacement is on
  disk. Passes run on the engine's existing IO-lane task; there is no scheduler, timer or worker process of its own.
- **Settings actions.** *Just Make It Work* opens the shared staged pool selector and preserves custom URLs, folders and
  accepted cached images. *Clear Cache* deletes the pool; new images arrive on the next pass. *Save All RSS Images To
  Disk* copies every kept feed image (every image admitted to the wallpaper pool; too-small ones are never downloaded)
  to a chosen folder and never deletes from it. Folders and Online Wallpaper Feeds are two accordion buckets whose
  titles carry their counts; the ratio slider below both balances local folders against feeds.
- **Sources list and status marks.** The Online Wallpaper Feeds list (heading "Pools and Feeds, Most Used First: Drag to
  Reorder") shows pools and custom feeds in one order, the user's own (`sources.online_order`; dragged, or moved by the
  buttons): the higher a row, the likelier its source gives the next picture, and each row says how likely in percent
  (`text.secondary`, before its mark). An active Just Make It Work pool is a row `JMIW POOL → <Pool Name>`: the ALL CAPS
  tag in the list accent (`control.list.selected_accent`), the arrow glyph in `text.secondary`, the pool name in the row
  text (`control.list.text`). A custom feed's row is its address without scheme and `www.` (elided in the middle, the
  whole address in the tooltip). Remove Selected takes either kind off (a pool is unticked), Remove All Feeds only the
  custom ones. One empty-state row stands when there are neither. The list wears the shared Settings list style with the
  Themes list and the Folders list (`shared_styles.apply_settings_list_style`: one typography and row height; colours,
  hover and selection from the root list rule; seam-free frame from `OutlinedListWidget`); the delegate
  (`ui/tabs/online_source_rows.py`) draws with the list's font and sets none, so no face is ever synthesised. Every row
  carries a right-aligned painted mark in the theme's semantic roles, the font's cap height tall and stroked like the
  Themes list's star: a check (`popup.icon.success`) when the source's last check succeeded, an X (`popup.icon.error`)
  when its last check failed, a hollow circle (`text.tertiary`) when it has never been tried; the tooltip says why (last
  success time, or the stored failure reason). The state is the `FeedHealth` the sources already persist
  (`<rss cache>/state/feeds/*.json`), read side-effect free by `sources/rss/source_health.py`
  (`core.feeds.cache.peek_feed_health`: no directory created, nothing quarantined, no document parsed). The coordinator
  names its `FeedSource` records with the same helpers, so Settings and acquisition cannot drift. A pool with several
  endpoints (NASA's subjects) shows its most recently checked endpoint. The list is rebuilt on the tab's existing edges
  only (load, a source added or removed, pools chosen): opening Settings makes no network request and adds no timer or
  polling. Moving a row rebuilds nothing.
- **Defaults and migration.** Canonical pool defaults remain in `core/settings/default_settings.py`; the catalogue and
  exact retired-URL migration are owned by `sources/rss/pools.py`. Separately authored custom addresses remain
  independent.

## Owners and entry points

- `sources/rss/pools.py` owns the neutral catalogue, provider query projection, the order of the online sources and the
  draw from it (`shares`, `WallpaperSourceDraw`), exact legacy migration and strict response examination. It owns no
  network, worker, timer, image cache or playback order. `core/settings/default_settings.py` alone owns default selected
  IDs, order and enablement.
- `ui/wallpaper_pool_popup.py` is the one staged, themed selector. Sources, Guided Setup and no-source recovery call
  `choose_wallpaper_pools`. Cancel writes nothing. Apply preserves custom URLs, folders, ratio and accepted cached
  images. Guided Setup writes only its existing SettingsDraft; Finish/discard remains its commit boundary. It uses
  shared circle-checkbox/combo/pill styles, provider-page selection counts and tooltips. Wallhaven's themes stand in
  three columns on one page without scrolling; Space & Daily and optional Image Boards keep their choices across
  navigation. Select All and Select None act on the page in front; *Which Pictures* is the upstream discovery
  preference. The shared transparent scroll surface exposes the semantic popup background rather than an opaque native
  palette. Provider/ranking details belong in tooltips, not an explanatory paragraph.
- `ui/tabs/online_source_rows.py`
  owns the one list Sources and Guided Setup show: active pools (`JMIW POOL → <Pool Name>`) and custom feeds in the
  user's order, each with its share in percent and its stored validity mark (Wallpaper feeds, above;
  `sources/rss/source_health.py`). Rows of both kinds are dragged, moved (Move Up, Move Down, Alt+Up, Alt+Down) and
  removed; removing a pool unticks it. Pool names are the catalogue's everywhere.
- `sources/rss/coordinator.py` remains the wallpaper pass/acquisition owner. Existing startup IO and background
  cadence drive its pass lock, image-attempt budget, rejection memory, cache, cancellation and session rotation.
- `core/feeds/source.py` / `transport.py` retain bounded HTTP/DNS/redirects, validators, last-good and persisted
  backoff. Retry-After delta/date extends backoff. The coordinator shares HTTP 429 host backoff and uses its existing
  per-host gate for listings (Wallhaven at least 1.5s). No pool gets a schedule.
- `json_listing.py` retains the generic image reader; pool-only rating filters run before row admission.
  `nasa_listing.py` only normalizes NASA search/manifest JSON and performs no network work.

## Settings, migration and readiness

The existing flat Sources persistence projection owns these leaves:

| Canonical key | Meaning |
| --- | --- |
| `sources.wallpaper_pools.enabled` | Admit the retained selection; disabling retains choices |
| `sources.wallpaper_pools.selected` | Stable catalogue IDs, never expanded URLs |
| `sources.wallpaper_pools.discovery_order` | One upstream discovery preference (*Which Pictures*) |
| `sources.rss_feeds` | Separately authored custom RSS/Atom/JSON/image-listing URLs |
| `sources.online_order` | Pool ids and custom URLs in the list's order, the most used first |

Fresh profiles keep pools disabled until an explicit action; the popup shows canonical suggestions. Selecting none
disables pools. Guided Setup's pool-enable switch never replaces/removes custom URLs. Pool-only configurations count
for startup/readiness, ratios, bucket counts and Guided Setup summary. Readiness makes no network request. An empty
selection cannot close no-source recovery or pretend to finish Guided Setup with a usable source.

`sources.online_order` holds places only: what is active comes from the two leaves above. An active custom feed without
a place stands first, an active pool without one last in the catalogue's order; a pool switched off keeps its place, an
unknown entry is ignored.

Reset preserves pool choices and the order like custom URLs/folders. SST supports the existing flat projection and
natural nested `sources.wallpaper_pools` through one import/preview projection; conflicting flat/nested values are
rejected.

One compatibility bridge recognizes **exact** retired URLs in `LEGACY_CURATED_RSS_FEEDS`, including partial/custom
mixtures. Retired NASA IOTD/JPL becomes grouped NASA Space; broad SFW Wallhaven becomes its named theme pools;
Bing becomes Bing Daily. Every other URL remains byte-for-byte in relative order. Query variants/lookalike hosts
remain custom. Presence of the new selection prevents reconversion. Startup runs before defaults; SST import and
preview use the same pure bridge. The old fixed-list replacement action is removed.

## Bounded acquisition and cache identity

Settings reuses `RSSCoordinator.seed_sync()` for one finite first-use opportunity after initial show or a committed
custom-feed/pool change. Its target is five usable cached images in total, not five per provider. Sufficient cache
makes no listing/image requests; a partial cache fetches only the shortfall. The pass retains the existing six-
document, forty-image-attempt and twenty-second cooperative bootstrap bounds and host pacing/backoff. Real pixels
must satisfy the same physical display dimensions; old images are not rotated or evicted by Settings seeding.

`SettingsWallpaperSeed` uses the dialog's app-shared ThreadManager IO owner. Selection changes stop/drain the old
opportunity before another starts; A → B → A still admits the final selection after cancelling the earlier A job.
Guided Setup drafts cause no downloads; Finish commits before admission. A pending seed defers successful close
through the Qt event loop until the writer/transport pass returns, preserving Finish & Run. Controls are disabled
during that cancellation/drain so no further edits enter the closing dialog; the GUI continuation restores their
enabled state before completing normal close. The worker never writes Settings, and the replacement saver cannot
start before the modal Settings call returns. This cache-writer handoff does not depend on future Settings
transactions or substitute for them. This is not GUI
polling, a private executor or another acquisition cadence. Destruction fences the worker's shutdown predicate.

**Which source the next picture comes from** is drawn by chance, weighted by its place: row *i* (from 0) has the weight
1 / (*i* + 2). Two sources share 60 and 40 %, ten 25 down to 4.5 %; the first is always the likeliest and none is shut
out. The draws form one long row over the coordinator's life. A pass takes them as far as its documents reach, and the
draw it cannot pay for opens the next pass, so cutting the row into passes favours nobody.

Each pass, the first of an empty cache included, may ask for **six documents** (`MAX_DOCUMENTS_PER_PASS`): custom URLs
and ordinary pools cost one, NASA two (search plus exactly ONE manifest, for one picture). One page of a pool gives at
most three pictures (`MAX_IMAGES_PER_LISTING`), taken in chance order; the next ones come from another page. A custom
feed is read once per pass, newest entry first. One draw looks at no more than eight pictures, a pass at forty; a source
that has nothing (more) to give is left out for the rest of the pass and its draws go to the others. A picture that
could not be fetched is left alone for a while (`remember_rejected`: seven days when it is gone, an hour when the site
was only busy), so dead entries at the top of a feed do not hold up those below. An empty cache's startup keeps its
twenty-second cooperative deadline. In-flight reads retain the existing transport timeouts (ordinary silent listing
waits up to three seconds, image reads five), so the deadline is not a hard process deadline. Queue construction keeps
its existing synchronous disk-cache warm preload but performs no synchronous network acquisition.

**Which page** a pool shows is drawn too, within the pages that a pool of that kind is known to fill
(`listing_pages`), so two starts do not begin with the same 24 pictures. Wallhaven and the boards are asked for pictures
at least as large as the displays, Wallhaven also for their orientation. An empty page is a sound answer, not a failure
of the source: the depth halves, then the time window widens (today, week, month, year, favourites).

**Replacing.** A full cache asks nobody while nothing is due. A process may replace a third of the pool
(`SESSION_REPLACE_FRACTION`) and again after a day of running (`ROTATE_AGAIN_HOURS`); what one pass does not manage the
background passes go on with. Due are, first, pictures of a source the user no longer has (after six hours), then stale
ones, oldest first. An old picture is retired only after its replacement is on disk. The cache remembers for 60 days
which pictures it has shown and retired (`pool.json`, `shown`); such a picture comes back only to fill an empty place,
and only when its source has nothing else. When nobody had anything new for what is due, the next question waits two
hours (`ASK_AGAIN_HOURS`). A retired picture's file stays until the app ends or a day has gone by
(`_delete_long_retired`), since a display may still show it; one that another process retired stays if this one has
fetched it again.

The single IO completion merges through the existing queue-cap/dedup owner and posts one coordinator/queue/runtime-
fenced GUI continuation to foreground image admission. Startup hydration does not add playback randomization or retire
accepted offline images by the background TTL policy. While an empty queue genuinely awaits source IO, the existing
reveal watchdog pauses only after display construction; the same watchdog rearms before first image admission.
There is no GUI polling or second startup state machine. Shutdown rejects both acquisition and queued publication.

Runtime teardown stops the coordinator and its existing refresh timer. Startup/background IO jobs carry the submitting
runtime generation, including their result publication, so the existing destruction barrier drains them before a
replacement (or, on the older stop-and-restart route, Settings) can acquire the same disk-cache writer. Late results
require the same live coordinator, queue and generation. The barrier timeout is unchanged; slow status/header trickle
remains the shared HTTP limitation documented in `Future_Work.md`, rather than a claimed hard cancellation guarantee.

After a Settings visit that keeps the display generation, unchanged sources keep their coordinator, queue
identity/history, folder objects, decoded cache and prefetcher. Changed sources are rebuilt in place from the store
(`engine_handlers.reinitialize_sources_in_place`): prefetch is invalidated before the decoded cache is cleared, the old
coordinator is stopped and never revived, a fresh one is built, and the queue, the cache and the prefetcher are rebuilt
from the stored values. When the generation is rebuilt (the older route, a change of which displays are shown, or a
failed renewal), positive-display admission constructs a fresh coordinator. Source-change and
pending-admission flags are consumed only after successful admission, so zero-display suspension and another Settings
visit cannot lose pending changes. The existing background cadence is restored once, with no new scheduler.

Wallhaven Random has one coordinator-generation seed.
Stable logical FeedSource/cache identity survives page/seed changes: health stays retained, validators apply only
to matching endpoint fingerprints. There is no source object per random seed/page. NASA retains one search and one
asset source per subject.

Pools inject a strict response_examiner and max_discovery_fetches=1 into existing FeedSource. HTML or a generic
RSS/Atom/JSON Feed cannot replace rating-bearing JSON or advertise extra feed requests. Bing explicitly admits its
native RSS archive. Custom URLs retain normal bounded discovery. Each document still has transport redirect caps.

Actual streamed image headers remain the final dimension authority; declared sizes only reject early. Thumbnails,
incorrect metadata and undersized originals cannot bypass it. Offline/429/empty sources keep accepted disk images;
session rotation retires an old image only after replacement is on disk. The queue's playback order is not changed by a
source's place. In the engine's queue the replaced pictures leave before their replacements enter, and an old picture
leaves a full queue only to make room for a new one (`engine/engine_rss.py`): the queue never gets shorter by
refreshing.

## Provider semantics

Wallhaven exposes seventeen named themes (Anime asks for the site's whole anime category, the others search a word).
Checked themes stay separate queries over time, never an AND-search. The catalogue owns vocabulary; requests fix
purity=100 and returned rows must declare sfw.

NASA Space is one choice for Sun, Mars, Universe and Solar System, with equal subject opportunities; Solar System
rotates one body per turn. Its explicit provider is the official **NASA Images API**, using bounded JPL image/title
queries and a recent-archive floor to improve yield. Returned nasa_id identifies the documented asset manifest;
only an original URL returned by that manifest is considered. No guessed original/preview URLs. Non-image media and
video/movie/animation titles are excluded. Actual format/size admission still applies; metadata does not guarantee
every returned diagram, spacecraft image or illustration is a photogenic astronomical photograph.

The official Photojournal RSS subject endpoints returned malformed XML: adjacent
`xmlns:apod="..."xmlns:media="..."` attributes without whitespace (line8,column45), yielding zero parsed entries
despite HTTP200. The independently documented Images API is the chosen provider, not silent XML sanitization or
fallback to NASA-wide editorial feeds.

| Provider | Global discovery-order translation |
| --- | --- |
| Wallhaven | Random=sorting=random + seed; Latest=date_added; Popular=favorites; Top Today/Week/Month/Year=toplist + topRange=1d/1w/1M/1y |
| Konachan.net | Latest=order:id_desc; Popular=order:score; unsupported orders keep native order |
| NASA/Bing/Safebooru.org/Yande.re | Native provider order; no invented random/ranking/time-window request |

## Anonymous eligibility evidence

Bounded live checks (26 Oct) used identifiable anonymous requests, verified TLS, small listings and streamed
original prefixes. No cookies, referrer workaround, auth bypass or full rejected-image download. These prove access,
protocol and pixels, not perpetual availability or subjective relevance. Boards are optional and absent from fresh
suggestions; admission enforces the site's Safe/General rating, without claiming a visual-content classifier.

| Provider | Verified gate / disposition |
| --- | --- |
| Wallhaven | All named queries nonempty/SFW; actual original6000×4000, HTTP200, no referrer; API reports45/min. Fixed SFW request AND response admission. |
| NASA Images | Documented search→manifest→returned original; Mars2880×1800, Sun2000×2000, Galaxy2133×1200. Jupiter sample512×512 demonstrates required size rejection. Admitted explicit API. |
| Bing | RSS8 entries; actual original1920×1080, HTTP200. Naturally rejected on larger displays. |
| Konachan.net | Documented Moebooru, Safe rows, original3511×1884, HTTP200/no referrer. Optional; exact rating=s. |
| Safebooru.org | Documented DAPI, General rows, original4608×6144, HTTP200. Mixed portrait yield; optional, exact rating=general. Robots excludes admin/img/removal, not tested DAPI/original paths. |
| Yande.re | Anonymous Safe query/original1920×2879 worked, HTTP200; poor landscape yield. Optional, exact rating=s; no presumed ranking support. |
| Danbooru Safebooru | General API/original4096×3277 worked; robots explicitly disallows JSON crawling. Excluded pending access-policy clarification; no bypass. |
| Zerochan | API503; anonymous original and identifying username/client policy unverified. Excluded. |
| MiniTokyo | TLS rejected self-signed certificate; no insecure retry or verified permitted original. Excluded. |
| E-Shuushuu | Robots reachable; sanctioned structured original discovery/retrieval path unverified. Excluded. |

Header evidence proves access and pixels, not image relevance.

Primary contracts: [Wallhaven](https://www.whvn.cc/help/api),
[NASA Images API](https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf),
[Photojournal RSS](https://science.nasa.gov/photojournal/rss-feeds/),
[Konachan API](https://konachan.net/help/api)/[queries](https://konachan.net/help/cheatsheet),
[Safebooru DAPI](https://safebooru.org/index.php?page=help&topic=dapi),
[Danbooru posts](https://safebooru.donmai.us/wiki_pages/api:posts), [Zerochan API](https://www.zerochan.net/api).

## Focused verification

No-env plugin and isolated basetemp as in `Docs/TestSuite.md`; no operator settings or live providers are needed.

- `tests/test_wallpaper_pools.py`: orders, query and rating contracts, shares, page and size requests, NASA manifest
  bounds, strict response negatives, cache identity, Retry-After.
- `tests/test_wallpaper_pool_popup.py`, `tests/test_sources_online_rows_real_dialog.py`: staged Apply/Cancel,
  persistence and SST, the real dialog's rows, marks and ordering.
- `tests/test_wallpaper_pool_startup.py`, `tests/test_wallpaper_pools_zero_display.py`,
  `tests/test_rss_settings_resume.py`, `tests/test_settings_wallpaper_seed.py`, `tests/test_wallpaper_coordinator.py`:
  startup admission, dormancy, resume, seeding and drain, cache shortfall and offline budget.

`has_image_sources` is configuration readiness, independent of cached files; the ten-second launcher warning is a
broader initialisation failure path, not proof that sources are missing (one reported failed take is on the
[watchlist](../Tasks/Watchlist.md)). Reopen relevance or yield only on a concrete bad example.
