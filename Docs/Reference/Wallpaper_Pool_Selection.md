# Just Make It Work Pools

`Current_Plan.md` SC4 owns live work and physical acceptance. This file owns the source, persistence and provider
contract. Wallpaper acquisition is separate from the FEEDS news-widget runtime in `Feeds.md`.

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
  user's order, each with its share in percent and its stored validity mark (`Feeds.md` § Wallpaper feeds;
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

Wallhaven exposes seventeen named themes (24 Dec: Gaming, Anime, Animals, Cars, Oceans & Beaches, Rain and Digital Art
joined; Anime asks for the site's whole anime category, the others search a word). Gaming and anime had gone on 26
October, when one broad feed became ten named themes without them; the site never stopped offering them. Checked themes
stay separate queries over time, never an AND-search. The catalogue owns vocabulary; requests fix purity=100 and
returned rows must declare sfw.

NASA Space is one choice for Sun, Mars, Universe and Solar System, with equal subject opportunities; Solar System
rotates one body per turn. Its explicit provider is the official **NASA Images API**, using bounded JPL image/title
queries and a recent-archive floor to improve yield. Returned nasa_id identifies the documented asset manifest;
only an original URL returned by that manifest is considered. No guessed original/preview URLs. Non-image media and
video/movie/animation titles are excluded. Actual format/size admission still applies; metadata does not guarantee
every returned diagram, spacecraft image or illustration is a photogenic astronomical photograph.

The official Photojournal RSS subject endpoints tested on 2026-10-26 returned malformed XML: adjacent
`xmlns:apod="..."xmlns:media="..."` attributes without whitespace (line8,column45), yielding zero parsed entries
despite HTTP200. The independently documented Images API is the chosen provider, not silent XML sanitization or
fallback to NASA-wide editorial feeds.

| Provider | Global discovery-order translation |
| --- | --- |
| Wallhaven | Random=sorting=random + seed; Latest=date_added; Popular=favorites; Top Today/Week/Month/Year=toplist + topRange=1d/1w/1M/1y |
| Konachan.net | Latest=order:id_desc; Popular=order:score; unsupported orders keep native order |
| NASA/Bing/Safebooru.org/Yande.re | Native provider order; no invented random/ranking/time-window request |

## Anonymous eligibility evidence

Bounded live checks on 2026-10-26 used identifiable anonymous requests, verified TLS, small listings and streamed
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

Receipts: `tmp/sc4_provider_probe.json`, `sc4_catalog_probe.json`, `sc4_nasa_api_probe.json`, `sc4_bing_probe.json`,
`sc4_robots_probe.json`, `sc4_production_seam_probe.json` (all under tmp). The final seam exercised real
RSSCoordinator/FeedSource/strict parsers including NASA manifest in isolated storage. Header evidence is not operator
image-relevance acceptance; native popup/image review remain separate live-plan gates.

Primary contracts: [Wallhaven](https://www.whvn.cc/help/api),
[NASA Images API](https://images.nasa.gov/docs/images.nasa.gov_api_docs.pdf),
[Photojournal RSS](https://science.nasa.gov/photojournal/rss-feeds/),
[Konachan API](https://konachan.net/help/api)/[queries](https://konachan.net/help/cheatsheet),
[Safebooru DAPI](https://safebooru.org/index.php?page=help&topic=dapi),
[Danbooru posts](https://safebooru.donmai.us/wiki_pages/api:posts), [Zerochan API](https://www.zerochan.net/api).

## Focused verification

`tests/test_wallpaper_pools.py`: every global order, query/rating contracts, the shares by statistics whatever the cut
into passes, the order's rules, pages and sizes asked for, empty listings, NASA groups and manifest bounds,
HTML/RSS/JSON-feed negatives at the actual FeedSource seam, stable cache identity, Retry-After.
`tests/test_wallpaper_pool_popup.py`: staged Apply/Cancel/draft, persisted/SST/Reset roundtrips, custom preservation,
pool-only ratio/readiness, circle/tooltip styling contracts and cross-page choice retention. Native top/provider/tooltip
and Sources-page captures under `tmp/wallpaper_pool_native/{dark,light}` inspect Neon Mall Acrylic and Pearl Blush Glass
in real Settings. Provider descriptions and the custom-feed format/size explanation stay in tooltips.
`tests/test_sources_online_rows_real_dialog.py`: on the real SettingsDialog with DNS/sockets stubbed, one row per active
pool and custom feed, the valid/failing/untried mark from stored health (painted in the theme roles), the multi-endpoint
pool's latest record, the order by dragging and by the buttons and its storing, Remove Selected for pools and feeds, the
empty state, and the coordinator naming its records as Settings reads them. `tests/test_wallpaper_pool_startup.py`: one
IO admission, failed-first/usable-later, real foreground submission seam, no-source failure, shutdown/queued callback
rejection, finite document/deadline bounds and shared watchdog pause/rearm.
`tests/test_wallpaper_pools_zero_display.py`: selected NONE and empty Qt inventory keep source/queue/cache/network
admission dormant through actual engine initialization, display admission and start.
`tests/test_rss_settings_resume.py`: actual post-Settings continuation, preserved unchanged playback, changed sources,
zero-to-positive admission, stale background publication and held IO draining through the real ThreadManager/barrier.
Existing coordinator/image-fetch/feed tests cover real size rejection, full/offline cache, replacement/cancellation and
generic custom discovery. Use the no-env plugin and isolated basetemp in `Docs/TestSuite.md`. Functional acceptance uses
existing runtime logs and isolated production-seam tests; a new operator run or settings reset is not a prerequisite.
Reopen relevance/yield only on a concrete bad example.

### Runtime evidence assessed 28 October

`F:/Programming/Apps/logsd91eb16552.zip` shows eleven enabled pools, twenty of thirty cached RSS images
preloaded, startup and post-Settings merges, preserved refresh cadence across rebuilt coordinators, and a cached
4K RSS image published into playback. A full cache explains the absence of a new provider listing request.
The custom-feed count of zero does not mean pools are disabled. The source startup/pool/resume and Reddit provider
focused checks pass on isolated test-owned profiles (70 checks); no operator Settings were changed.
This establishes functional delivery/resume/cache behaviour, not a claim that every remote query is aesthetically ideal.

The same archive's `screensaver_cache.log` lines 160–162 records loaded/saved Reddit post reservoirs under
`SRPSS/cache/reddit/reddit__subredditdrama_posts.json`, including incoming refreshed posts. Earlier and latest
archives show successful subreddit normalization; latest Games responses are upstream 429/403 with an explicit
900-second cooldown and retained cache. This closes the old data-root-cache first-run evidence request.

## First-use diagnosis and focused proof (3 Dec)

`has_image_sources` is configuration readiness, independent of cached files. Isolated real settings and independent
process reload passed both custom-RSS-only and enabled-pool-only configurations without folders. The ten-second
launcher warning is a broader engine initialization/start failure path. The current frozen Dashboard initialized,
started and exited normally with no local images, an empty cache and one intentionally unavailable custom feed;
no image requests were made. This does not identify the cause of the operator's reported failed take. It is on the
Watchlist, and the generic initialization message no longer claims that sources are missing.

The frozen empty-cache receipt/logs are under
`.artifacts/evidence/build/linux_products/20261203_final/rss_empty_startup/`. Source regression owners are
`tests/test_settings_wallpaper_seed.py` (committed RSS/pools, drafts, serial changes and close/drain),
`tests/test_wallpaper_coordinator.py` (cache shortfall, sufficient-cache no-network, offline budget/no eviction)
and existing RSS startup/resume and Guided Finish & Run checks. They validate functionality, not mutable defaults
or live provider availability. The new Settings seeding code is not in earlier frozen artifacts; a future product
build must carry it before it can affect an installed DEB.
