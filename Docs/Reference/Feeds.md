# Feeds | Durable architecture contract

This is the current architectural contract for the shared Feed foundation. Physical acceptance still open is listed at
the end of this file.

## Identity and authority

FEEDS is one bounded widget family whose current membership is owned by `core.feeds.config.FEED_WIDGET_IDS` and the
NEWS/CUSTOM catalog descriptors, all with canonical dormant defaults. Every registered card is admitted to runtime
through the same adapter, descriptor, presentation and Settings builder, and an unconfigured or disabled card costs
nothing. A configured name such as `Nyaa` is presentation only and never becomes a settings key, cache identity or
runtime registry identity. NEWS follows the same rule: category and provider IDs are independent of the current endpoint
URL. This document describes behavior and exceptions; it is not a second hand-maintained membership list.

`core.settings.default_settings.DEFAULT_SETTINGS` remains the product-default authority. `CustomFeedConfig` repairs
missing/malformed headless values from that canonical root rather than embedding a parallel authored-default table.
User-authored CUSTOM `feed_url` and `name` are preserved by global Reset; ordinary display/theme tuning remains
resettable.

## Layer boundaries

`core/feeds/transport.py` owns one bounded HTTP transaction. `core/feeds/discovery.py` owns resolving a website address
to its verified feed. `core/feeds/parser.py` owns RSS/Atom/JSON bytes-to-model normalization, while
`core/feeds/process_parser.py` is the FEEDS runtime isolation boundary for pure remote-document examination:
RSS/Atom/JSON parsing/normalization and HTML discovery/h-feed examination execute in one lazy spawned child process
owned by the active FEEDS family. The child owns **no** network, cadence, validators, cache, artwork, QML or
presentation state. The family IO worker may wait for its result; Qt/main-process Python does not execute the expensive
parse. A parser-child failure is one refresh failure and never permits an in-process fallback. `core/feeds/cache.py`
owns the durable versioned last-good record. `core/feeds/source.py` owns one cache-first refresh transaction and
persisted backoff decision. `core/feeds/projection.py` owns pure snapshot-to-presentation policy. `core/feeds/probe.py`
is the one explicit viability seam used by Settings TEST FEED / TEST SOURCES and `tools/feed_probe.py`.
`core/feeds/news.py` owns the NEWS publisher catalog and the pure merge. None of those core layers owns Qt objects, QML,
periodic timers or Settings UI.

`widgets/feed_runtime.py` owns generation-scoped scheduling/source leases. `rendering/quick/widgets/feeds.py` owns
retained presentation projection/action admission; `FeedPresentation.qml` is presentation only. Its `ShadowedText`
instances use the component's supported `wrap` boolean instead of the native `Text.wrapMode` property; a native
`QQmlComponent` compile gate is mandatory for any QML property changes because an invalid custom property can prevent
the *entire screensaver engine* from initializing. The package root intentionally has no eager parser/network imports.
Importing Feed configuration/source in a clean interpreter does not import `requests` or `feedparser`. Cache-only
`FeedSource` admission also keeps parser and HTTP transport construction lazy, so a fresh last-good snapshot can paint
without creating a network session.

## Article-change presentation

After startup presentation has settled, a changed article row set is **staged rather than reset immediately**. The
retained model emits one `contentTransitionRequested` event; `FeedPresentation.qml` drives a single body-level
`SequentialAnimation`, gently fades the article surface fully to zero over 900 ms, calls `commitPendingContent()`
exactly at the midpoint, then gently fades the new rows back in over 1200 ms. Both legs use `InOutSine`. This applies
identically to CUSTOM/NEWS and List/Grid. The timings are deliberately slow enough to read as an authored content
transition rather than a refresh blink. The card shell/header/footer and the shared whole-widget `fadeOpacity` lifecycle
gate are not repurposed for refresh polish.

**Settlement is bundle-scoped, not callback-scoped.** Cache admission, a due network refresh and its optional artwork
follow-on are one latest-wins presentation bundle. Intermediate accepted generations may update retained runtime state,
but they do not each start a fade. Startup also has one **family-wide event-driven admission barrier**: it remains open
until every currently active FEEDS source has completed its first cache -> due network -> optional artwork chain. NEWS
additionally waits until every selected publisher has answered its first cache admission before painting the startup
aggregate, and the aggregate is `presentation_settled` only when every provider's current immediate work is settled. If
a cache-first body is already painted when the family barrier closes, the final hydrated startup aggregate owns
**exactly one** slow body transition; it is never committed as a full-opacity snap and never becomes one transition per
staggered provider/source. The barrier is sticky for ordinary work: later source additions and ordinary refreshes (one
source at a time, each on its own slot) never reopen it. A **catch-up** does: when two or more sources are due at once
(a resume, a stalled lane), the owner reopens the same family barrier, so every card keeps its painted body through the
train and commits once, with one slow fade at most, when the catch-up settles (soak 13 Dec: 36 refreshes at 14:02-14:03,
each committed on its own). A manual refresh is not a catch-up, however many NEWS publishers it makes due at once
(audit, 14 Dec): only sources due on their own count, and the NEWS card's merge already commits once. A later ordinary
refresh reopens only that source's settlement until its text + optional artwork bundle completes, then emits at most one
replacement fade. Equivalent settled publications update the latest retained target without restarting an
already-requested fade-out.

The body fade is intentionally sparse and presentation-owned: no `Timer`, polling loop, worker/thread, per-frame Python
publication or per-delegate row animation is added. A newer accepted intermediate simply replaces the pending retained
row set; the finite QML animation begins only for a settled replacement and remains latest-wins. Dynamic artwork uses
the shared retained two-buffer `ArtworkFadeImage` primitive, with FEEDS' same 900 ms out / 1200 ms in timings, so a late
local artwork URI cannot flash into a raw fully opaque `Image`. Geometry-only resize/reflow still performs no source
work or row publication.

A story's picture fills a low, wide place, so most press pictures lose something above and below. Faces stand in their
upper third: the crop is held at a quarter of the overhang from the top (`pressPictureHold`, the primitive's `cropHold`)
instead of in the middle. Covers, albums and icons keep the middle, the primitive's default.

**Terminal outcomes and queued intent:** the family owner publishes a failed cache, refresh, artwork, worker submission
or GUI dispatch as a terminal outcome, retaining last-good stories/local artwork and provider health. Infrastructure
failure never becomes a fabricated successful refresh or persisted provider backoff. Cache failure still answers NEWS
cache admission and family startup; optional artwork failure settles that attempt without pulling healthy text
acquisition earlier. A failed refresh or cache attempt holds its source for one minute before it retries (no persisted
backoff, no spin); re-deriving its slot when the family's sources change, or its cadence, keeps that hold (audit, 14
Dec). Cancellation retains provider health and cannot publish a canceled generation. Each completion is source/token
fenced; duplicate or late callbacks cannot close a newer transport/bundle or release its gate claim. Consumer exceptions
are loud and isolated so other leases and terminal accounting still complete. Dispatch recovery uses the canonical GUI
owner once; if no legal dispatcher remains, the gate closes and retirement owns cleanup, with no publication/transition
callback on IO.

Busy starts at accepted manual intent, including family/gate/backoff queue time. NEWS stages every selected publisher's
intent before admission; settlement includes queued intent even when no usable stories exist. A source's
text-plus-artwork bundle remains owned while its artwork follow-on is gate-deferred or already in flight, including
reentrant NEWS artwork share changes. The 2.5-second inter-source cooldown starts only when that bundle actually
finishes. Removing the last active source lease cancels its deferred gate waiter and rechecks the remaining startup
participants. Manual intent bypasses ordinary freshness but never the persisted provider floor; `FeedSource.refresh()`
exposes no bypass flag. Deferral by that floor logs one attributed event per accepted manual request, with no deadline
polling log.

## Transport

- HTTP/S only for feed documents; malformed/non-network endpoints are rejected before I/O.
- Explicit connect/read timeouts, redirect ceiling and decompressed response byte ceiling.
- Bounded name resolution (`core/network/bounded_dns.py`, shared by every IO-lane network family; Contracts § Network
  transports): `socket.getaddrinfo` ignores socket timeouts and cannot be interrupted, so each hop's host (or the
  proxy's, when one applies) is resolved on a short-lived daemon thread with a 4 s deadline and cancellation checks
  before `requests` connects; the connection then reuses the operating system's cached answer. Redirects are followed by
  the transport one bounded hop at a time (HTTP/S targets only, five hops). At most eight lookups may be in progress;
  beyond that a lookup fails at once as an offline-class failure. The artwork transport resolves through the same bound.
  Before this, one stalled lookup pinned a worker of the four-worker IO lane shared with Media, Weather, Reddit, Gmail
  and Steam, blocked the engine's exit wait for its full 5 s, and kept the process alive afterwards because the
  interpreter joins thread-pool workers (measured 12.2 s for a 12 s stall). A DNS failure has no HTTP status, so it
  never starts feed discovery.
- Streaming cancellation checks allow later runtime retirement to stop bounded work.
- Conditional `If-None-Match` / `If-Modified-Since` is sent only when the cached endpoint fingerprint still matches the
  current endpoint.
- Final redirect URL is retained and becomes the base for relative item/home/media/enclosure URLs.
- Feed query strings/fragments may contain private tokens. Runtime/tool logging uses redacted scheme/host/path form.
- `feedparser` receives bytes; it is never allowed to perform production network I/O itself.

## Feed discovery

A CUSTOM address may be a feed or a website (`https://arstechnica.com`, or a bare `arstechnica.com`, which means HTTPS;
`feed:` and protocol-relative forms are accepted, nothing else widens the HTTP/S rule). There is **no per-site
knowledge**: every candidate comes from a published convention and is accepted only after the production
transport/parser fetches it and finds a feed with items. In order:

1. the address itself, when it already serves a feed (any supported format; a feed served with a wrong `text/html` type
   is still sniffed as a feed), or when it is an IndieWeb h-feed page that declares no other feed;
2. feeds the page advertises: the RFC 8288 `Link` header, then HTML `<link rel="alternate">` of an RSS/Atom/RDF, JSON
   Feed (`application/feed+json`, or `application/json` titled as a feed), JF2 or h-feed (`text/mf2+html`) type,
   honouring `<base href>`. A feed under a section page's own path wins (`/notes` → `/notes/rss`, a WordPress category
   page → its category feed); otherwise document order; comment feeds last. oEmbed and API JSON alternates are ignored;
3. feed-shaped `<a href>` links on that page. A link back to the page's own path (language, sort or page variants) only
   counts through an explicit feed query such as `?format=rss`, and heuristic links differing only by query collapse to
   one;
4. platform conventions: the page URL with `.rss`/`.atom` appended (Reddit, Mastodon, Discourse, Lobsters, GitHub), then
   `feed`, `rss`, `feed.xml`, `atom.xml`, `rss.xml`, `index.xml`, `feed.json` inside the address's own directory. A
   final segment is a document only with a document extension (`.html`, `.php`, `.xml` …), so `@tim.oreilly` is a
   directory. A sub-path never walks up to the host root, so an address on a shared platform host cannot resolve to the
   platform's site-wide feed. This is the route for a home page behind a bot wall whose feed is open (Ars Technica's
   home page answers 405 with a human-verification page; `/feed` is RSS). Bot walls and challenges are never bypassed
   and the User-Agent is not disguised.

One HTML page met on the way (a feed index page) may contribute its own links. Discovery is bounded to 10 fetches and a
20 s wall clock, checks cancellation between candidates, and stops at the first verified feed. A public page cannot
steer the saver at a private/loopback literal address. Offline/network failure, 408, 429 and 5xx never start extra
requests; a bot-walled (403/405) or missing page may.

The configured address stays the user's identity (cache key, endpoint fingerprint, sharing); the verified feed is stored
on the cache record as `resolved_url` together with *its* ETag/Last-Modified. Steady refreshes are one conditional
request to that feed, exactly as for a directly entered feed. Discovery runs again only when the stored feed is gone
(404/410) or no longer serves a feed; other failures are ordinary retained-last-good failures under backoff. The seeds
for rediscovery are the configured address and the last-good feed's own site link, so a feed that moves is found again
from the site that published it, including a directly entered feed that later dies. An empty but real feed never
triggers discovery. Settings TEST FEED uses the same resolver and reports the feed it found. `resolved_url` is an
optional field inside cache schema 1: older records read as unresolved and older readers ignore it.

The maintained discovery matrix has been exercised against 24 live sources: Ars Technica and its gaming section,
Letterboxd (conventional path), Reddit (page suffix), The Verge, BBC News, GitHub Blog and its category, GitHub
releases, YouTube, Mastodon, Bluesky, micro.blog, Lobsters, Discourse, Lemmy, itch.io, tantek.com, adactio.com (its
notes feed), snarfed.org (advertised), Polygon (anchor), NYT (feed index page one hop away), Daring Fireball's JSON Feed
(direct) resolve in 2–5 fetches. Reuters, GameSpot and Medium bot-wall their feed paths too, and a Steam news page
advertises no feed; all fail cleanly as `FeedDiscoveryError`.

Wallpaper feeds acquire their documents through this same `FeedSource` path; see § Wallpaper feeds.

## Normalized document

Supported formats, all normalized into the one model below: RSS 0.9x/1.0 (RDF)/2.0 and Atom 0.3/1.0 through `feedparser`
(`core/feeds/parser.py`); JSON Feed 1.0/1.1 and JF2 feeds (the W3C Social Web JSON feed note) through
`core/feeds/json_feed.py`, dispatched by sniffing a JSON object; IndieWeb h-feed pages (microformats2 `h-entry`,
including value-class-pattern dates and nested `h-card` authors) through `core/feeds/hfeed.py`, which builds JF2 and
reuses the same mapping. Legacy mf1 `hentry` is deliberately not read (common theme markup on sites that advertise RSS
anyway). A page is only treated as an h-feed when it declares no RSS/Atom/JSON/JF2 alternate, so an IndieWeb site that
also publishes Atom resolves to its Atom feed.

A normalized item contains stable identity, title, optional action URL, bounded plain-text summary/author, optional
publication time, zero or more feed-advertised image candidates and zero or more non-image enclosures. No image is
required for validity.

Identity precedence is explicit feed ID/GUID, then action URL, then a bounded title/time fallback. Action targets may
normalize HTTP, HTTPS or magnet schemes; what a click may open is decided separately (Runtime ownership).
Feed-advertised image candidates accept only HTTP/S. Relative links are resolved against the final feed endpoint.

Title sanitation preserves authored titles. A missing or blank title (Mastodon, Bluesky, micro.blog and IndieWeb notes;
JSON Feed `content_text` posts) is derived in this order: magnet `dn=`; the entry's own text (whole sentences up to 140
characters, a too-long first sentence cut at a word with an ellipsis), with the summary continuing from where the title
stopped so the two never repeat; then enclosure/URL-like path information or hostname. Machine-like separators are
cleaned only on the URL fallback path. An item with no summary/description takes its summary from its first content body
(`content:encoded`-only items). Podcast episode art (`itunes:image` on the item) is an image candidate.

## Last-good and health state

Every cache record contains logical source ID, endpoint fingerprint, optional immutable snapshot, persisted health,
ETag/Last-Modified, schema version and the accepted **item ID -> artwork-cache filename** bindings for the last-good
presentation. Artwork bindings are cache-owned `<sha256>.png` names only, never arbitrary paths. Cache-first startup
validates each bound local PNG and publishes surviving local image URIs with the cached article rows **before**
constructing network transport. A missing/evicted/corrupt image drops only that image; it never invalidates or
quarantines the article snapshot. Writes are atomic and use unique temporary files; malformed/oversized cache input is
rejected and quarantined instead of admitted into runtime state.

A transport/parse/parser-child/empty-feed failure updates health/backoff but retains the previous valid snapshot and any
still-valid artwork bindings. A 304 or semantically unchanged refresh retains those bindings. A genuinely changed
document starts with no obsolete binding and the ordinary bounded artwork follow-on persists the new accepted
associations. A storage-write failure never converts a valid in-memory generation into a source failure. Persisted
failure backoff prevents restart/retry churn.

CUSTOM cache keys include endpoint fingerprint. URL replacement therefore has no path that can render the previous
endpoint's snapshot. Future built-in providers may opt into endpoint migration under a stable provider cache key: an old
snapshot may remain visible while a replacement official endpoint is failing, but old validators are fenced off and
success advances the stored endpoint fingerprint.

## Presentation and images

`project_feed()` is pure and receives only a snapshot, display mode, limits and optionally already-validated local
artwork sources. It never downloads or exposes remote URLs as render sources. Feed image URLs are only artwork
candidates. Geometry does not feed back into the projection: retained QML alone decides which already-projected rows are
currently visible, so resize/Edit never resets the model or republishes an image generation.

**Artwork acquisition** (`core/feeds/artwork.py`, one follow-on job per accepted snapshot on the family IO lane):
feed-advertised candidates first, cache-first. Download ceilings are sized to real editorial originals, not a size
policy: 16 MB per image, JPEGs decoded at reduced scale (`draft`) so a huge original stays cheap, a 40 MP decode
ceiling for PNG/WebP/GIF; only the ≤640 px PNG is stored (≤2 MB). **Last resort:** when every image the feed advertises
for a shown story is missing or failed, one read of the article page up to `</head>` (≤256 KB, the same vetted
transport, `core.feeds.artwork_transport.fetch_article_head`) finds its declared share image (Open Graph, Twitter card,
`image_src`). Page reads share the per-refresh attempt budget, and the answer is remembered in `artwork/memo`: a page's
image (or its absence) for 30 days, a definite failure 7 days, a transient one (timeout, 5xx, 429) 1 hour. A fetch
that never started is not remembered. So an article page is read at most once and a failing image is never
re-downloaded on every refresh. One share image returned for several stories is site chrome and is rejected like a
shared feed hero. Every failure leaves the story text-only.

List and Grid both admit validated local artwork **per stable story identity**. A story without artwork uses its
authored text-only row/card rather than suppressing unrelated cached images or reserving a broken image hole; Compact
remains text-only. Grid artwork admission is per-story rather than cohort-completeness-gated. Before warming, artwork
admission still compares candidates across the accepted document. Candidate identity canonicalizes scheme/host/path
while ignoring query and fragment for duplicate comparison, so signed/tracked variants of the same site hero cannot
masquerade as different article images. A candidate repeated across distinct items is treated as feed/site chrome rather
than article identity. Distinct URLs that normalize to identical cached/downloaded image bytes are also treated as
shared content; the warmer can revoke that candidate and try the next feed-advertised candidate for the affected story.
Feed-contained image discovery covers Media RSS, image enclosures, ordinary/lazy HTML image attributes and
`srcset`/`data-srcset`, resolving embedded relative candidates against the associated article URL when available
(otherwise the feed endpoint). Because `feedparser` may sanitize modern lazy/srcset attributes before normalization, the
parser also inspects only the matching summary/description/content markup from the already-downloaded XML bytes and
merges those candidates into the same bounded per-entry discovery order. This companion is image-candidate recovery
only: `feedparser` remains the feed/model authority, and no article HTML page is fetched.

FEEDS uses the product-wide event-driven clickability language. Semantic colour is the resting/state language.
Text-dense List rows use a small inset **neutral-white** surface wash plus pointing cursor and deliberately **no row
stroke**, so the affordance cannot cut through title/age rails. Grid/card and artwork boundaries keep their full
semantic colour at rest and turn bright white while their admitted action is hovered. Hover performs no provider/cache
work and owns no timer.

Games You Follow remains a separate Steam consumer with its own image rails/placeholders and Steam-specific cache/source
ownership. The shared lesson is only that one missing optional image must not globally veto valid unrelated artwork. Do
not merge FEEDS and Steam scheduling, cache authority or image admission merely because both present optional media.

Presentation treats configured item count as a **maximum**. The retained card budgets a stable footer, paints only
complete List/Compact rows or Grid cells that fit the current geometry, reports hidden rows as `+N MORE`, and adapts
Grid columns and visible rows to the current independent content extent. Layout is measured from the actual padded
authored `OverlayCard` content surface, not the uniformly scaled outer item pixels; otherwise a parent scale below 1
creates an unreachable lower band in Edit. When the current Grid fills its row capacity, the already-admitted rows
consume the harmless vertical remainder instead of leaving a second dead strip. Every FEEDS card uses the ordinary
shared `content_extent` contract on both horizontal and vertical axes (320×180 logical floor): side handles may change
one axis without forcing uniform scale, while the ordinary outer scale remains a separate editor intent. Reflow is
presentation-only and performs no feed/image I/O or Settings writes until the existing Edit session saves. The QML
deliberately does not own a `ListView`, `GridView`, `WheelHandler` or internal scroll position, preserving Edit-mode
wheel/resize authority.

Every FEEDS card also uses the shared CUSTOM-child geometry owner rather than a FEEDS-specific editor. Its stable
editable roles are `header`, `refresh`, `articles` (the repeated article region as one semantic group), `artwork` and
`overflow`. Volatile article IDs/titles are never persistence keys. The single `artwork` role is a repeated-geometry
contract: its representative Edit target sits over the first actually painted local image (including List's authored
narrow-width suppression), while every visible List/Grid image consumes the same freeform width/height/offset factors.
Grid cards reflow title/summary into the largest usable left/right/above/below region around that image and use bounded
text fitting, so changing artwork geometry changes useful text room instead of preserving a fixed landscape slot. Image
pixels are never mirrored. The common edit session therefore owns detach, resize/move, alignment flip where admitted,
Reset, undo, lock, snapping, persistence and containment; FEEDS only projects the validated child-geometry payload into
its retained QML targets. Outside Edit there is no additional child scheduler or geometry I/O.

The `header` role is the same shared `BrandedHeader` primitive used by the other ordinary families, not a FEEDS-local
renderer. It receives the same semantic header fill/border/text roles as the established branded-header families.
Publisher feed-title metadata is a separate small bounded subtitle below the pill rather than a secondary line inside
it; it is a per-slot optional presentation setting (default on). The subtitle is set in points, so its box is the
subtitle font's real line height (QML `FontMetrics`), never `fontSize` read as pixels: a shorter box lets vertically
centred glyphs climb out of it toward the pill. The subtitle's presence follows the feed's own title, which is content,
so it only reflows the card's interior; it never reaches `basePreferred*`, the preferred size or the role list (headless
gate in `tests/test_qtquick_feed_component_load.py`). Header left/right alignment is the one widget-wide semantic
orientation intent: branded content/corner, refresh rail, Grid ordering, List artwork/text/age rails and overflow
alignment mirror together, while glyphs and image pixels remain normally rendered. The configured-name monogram is a
cached QPainter wireframe/segment image generated once per semantic config and handed to QML as a local data URI. It has
no emoji/font-glyph runtime dependency and no QML Canvas/timer. When two or more live CUSTOM slots share a monogram
initial, each carries a small ordinal (slot order among enabled, configured slots) drawn by the same cached segment
painter in the tile's corner, with the letter reduced to make room; a unique initial has no ordinal.

## Wallpaper feeds

Wallpaper feeds (Settings → Sources → Wallpaper Feeds, `sources.rss_feeds`) are a separate product from the FEEDS
widget. They maintain an image pool for wallpaper rotation, not a list of stories, but acquire through the same core.
`sources/rss/coordinator.py` owns the pool.

- **Documents.** Each feed is a `FeedSource`, which gives conditional requests, persisted backoff, a last-good document
  and bounded DNS. Custom URLs retain standards-based feed discovery and the generic JSON image-listing adapter. Named
  pools use strict provider response admission; see [Wallpaper Pool Selection](Wallpaper_Pool_Selection.md). Reddit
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
- **Sources list and status marks.** The Online Wallpaper Feeds list (heading "Pools and Feeds, Most Used First: Drag to Reorder") shows
  pools and custom feeds in one order, the user's own (`sources.online_order`; dragged, or moved by the buttons): the
  higher a row, the likelier its source gives the next picture, and each row says how likely in percent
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


The thematic catalogue, global provider-side discovery order, bounded listing opportunities and provider evidence
are documented once in [Wallpaper Pool Selection](Wallpaper_Pool_Selection.md). Discovery order does not alter
wallpaper playback shuffle. `Current_Plan.md` SC4 owns remaining execution and operator image-relevance validation.

## Cache maintenance

The Feeds cache is explicit under the canonical application cache root (`cache/feeds`). User-facing cache maintenance
may clear this last-good data; it does not clear CUSTOM URLs/names or any settings/credential material. Feed cache
records are bounded by schema and file size. The `FeedArtworkCache` is invoked by the shared source-owner IO lane below
`cache/feeds/artwork/`. A warm covers only the leading stories an active image-showing card can show (the largest item
limit among that source's cards); later stories never show art, so they are never fetched, published or protected, and a
card with a larger limit joining an already-warmed source gets one more warm. Protection is therefore bounded by the
live cards' item limits (`tests/test_feed_live_artwork_f3.py::test_artwork_warms_only_rows_an_active_card_can_show`). It
uses URL-hash local filenames, verified normalized PNGs, 256-file/128-MiB worker-write eviction and protection for
published images of currently observed source generations. One warm may accept at most four newly network-owned story
images and may try at most eight bounded feed-advertised candidates, all inside the existing shared eight-second batch
deadline. Before network work it scans every candidate for a valid local cache hit, so a failed preferred URL cannot
hide a cached lower-ranked fallback. The `core/feeds/artwork_transport.py` callback pins a publicly vetted DNS answer
before connecting, validates every redirect, retains HTTPS hostname verification and bounds response
bytes/time/cancellation. Accepted article text publishes cache-first; one event-admitted optional artwork batch
publishes a retained local-file image generation atomically. An unchanged source document does not trigger repeated
missing-image requests on every normal source refresh. The runtime has no new image timer, separate downloader or
GUI-thread file validation; multi-source eviction is proven (`tests/test_feed_artwork_multisource.py`) and stalled DNS
is bounded (see Transport). Eviction is least-recently-used: every file a warm selects, including a cache hit, has its
age refreshed. Protection is read when a warm evicts, from the family owner's immutable set of every currently published
image (replaced whole on the GUI thread whenever a result is accepted or a source is pruned), never a submit-time copy,
so a source that publishes meanwhile, including an older cached file, is never evicted from under its card. A source
retired during its image job is cancelled before it evicts anything.

## NEWS

`core/feeds/news.py` is the product catalog: official publisher RSS feeds that need no account, 16 to 22 independent
publishers per category, so a category outlives many publishers withdrawing or moving their feeds. It is plain data:
`_PUBLISHERS` names each publisher once (display name, homepage, feed directory when it has one) and `_CATALOG` lists
each category's rows as `(provider ID, publisher key, feed URL)` in Settings order; `NEWS_PROVIDERS` is derived from
them. Adding a publisher is one `_PUBLISHERS` entry plus a row per category; withdrawing an endpoint is deleting its
row, and dropping it from the category's canonical `providers` default if it was one (`tests/test_feed_news.py` keeps
both tables and the defaults consistent). Provider IDs are never renamed or reused. A card's `providers` setting lists
the selected IDs (default: about five majors per category); a withdrawn ID is ignored and an empty selection leaves the
card unconfigured and dormant. The card name is the category label, not a setting.

- **Acquisition.** `widgets.feed_runtime.NewsRuntimeService` gives the card one ordinary `FeedRuntimeLease` per selected
  publisher on the shared family owner, so cadence, cache-first admission, conditional fetches, persisted backoff,
  artwork and retirement are exactly CUSTOM's. There is no NEWS scheduler, poller or downloader. The service keeps each
  publisher's latest accepted result and publishes their merge to the one presentation; it keeps a card loading, not
  failed, until every publisher has answered, and reports it unavailable only when none has a story. After each merge it
  gives every publisher's lease its share of the card's rows (`FeedRuntimeLease.limit_artwork_rows`: that publisher's
  stories among the leading item-limit rows, counted in its own feed order), and the family owner warms art only for
  that share, so a card fetches art only for stories it can show however many publishers it merges. No art is warmed
  until every publisher has answered; a share that grows is warmed at once as an event (`artwork_rows_changed`), and one
  that shrinks evicts nothing already published. The merge is published before the shares change, so a warm that
  completes at once can never be overtaken by an older merge.
- **Identity.** A provider's cache key (`news_<id>`) and source ID (`news:<id>`) never contain the URL, and its spec
  sets `allow_endpoint_migration`: when a publisher moves its feed, the catalog URL changes under the same ID, the
  last-good snapshot stays visible while the new address validates, and the old ETag/Last-Modified are never sent to it.
- **Merge** (`merge_news_results`, pure). Newest first by publication time, undated stories after dated ones in
  publisher then feed order. Deduplication is exact only: the same publisher item, or the same story URL after
  scheme/host case, default port and fragment normalization. Headlines and different outlets' coverage are never
  inferred equivalent. Each row's author is its publisher; item IDs are namespaced `<provider>:<item>` and local artwork
  is remapped with them. A publisher without a snapshot contributes nothing and cannot blank the others; the card reads
  stale only when every contributing publisher is stale. The merged document's title lists the contributing publishers
  (the header subtitle) and it has no homepage link. At most 40 stories are merged; the card's own item limit projects
  the rows.
- **Presentation.** The same QML and Edit roles as CUSTOM. `showSourceAttribution` (NEWS only) prefixes each row's age
  with its publisher (`BBC NEWS · 2HR AGO`); the List rail widens to that text (up to 45% of the row) and the Grid
  footer already spans the card. CUSTOM rows are unchanged. Monogram collision ordinals are ranked across the registered
  FEEDS family.
- **Settings.** The Feeds page is one Refresh row, then a News bucket (one bucket per category) and a Custom bucket (one
  per slot), all closed by default. A card bucket opens on its circle Enable checkbox; its Sources/Source, Content,
  Layout and Appearance buckets appear only while it is enabled. Each level is its own one-open accordion scope (bucket
  keys `news`, `news_world`, `news_world_source`, `custom_1_layout`...), so opening a sibling never closes the parent
  needed to reach it. NEWS Sources lists the category's publishers in two columns (feed URL in the tooltip) and TEST
  SOURCES, which probes each selected publisher off the GUI thread on the same `core.feeds.probe` seam as TEST FEED and
  reports only the ones that fail. Explanations live in tooltips; test results appear only after a test. Opening
  Settings never validates anything. Every Feed card's position row reports stacking like other cards: the Settings
  stack predictor (`ui/widget_stack_predictor.py`) counts each card that would present (enabled, with an address or a
  publisher, not at a CUSTOM position) at its authored size.

Technical health describes reachability and parser viability only; SRPSS does not score political slant, editorial
quality or story importance. Third-party RSS recreation services, API-key sources and page scrapers are outside the
durable baseline. CBS publishes only 60×60 item thumbnails; NPR's full-size originals load within the artwork ceilings.
SRPSS never rewrites a publisher's image URLs to get another size. `tools/feed_probe.py --catalog [--category X]` probes
the shipped endpoints through the production seam; a failing publisher is replaced in the catalog under a new ID, or its
URL is updated under the same ID when the publisher moved it.

Publisher choice rules: no API keys, sign-in, third-party RSS reconstruction, page scraping as a story source or browser
automation; at least twelve independent publishers per category; technical health only, never editorial scoring. A
publisher that dies is replaced in `core/feeds/news.py` (same ID when the publisher moved its feed, a new ID otherwise),
never by changing the card's identity.

## Runtime ownership

The runtime uses one `_FeedFamilyOwner` per active runtime generation (or helper-manager fallback in isolated tests).
Retained cards hold lightweight leases. The whole family refreshes on one cadence, `widgets.feeds.refresh_minutes` (5 to
1440, default 15), rather than a period per card. The owner keeps one earliest-due deadline across active sources, and
**each source refreshes on its own slot**: the family's active sources (sorted by cache key) divide the interval evenly
on wall-clock time (about 64 s apart for 14 sources at 15 minutes; the slots survive a restart), and a source's next
refresh is the first of its slots no sooner than one slot spacing (at most a quarter interval) before a full interval
after its last success. So a success off its slot (start-up, a catch-up) is followed by one longer or shorter wait,
between a full interval less one spacing and twice it less one spacing (0.75 to 1.75 intervals for a lone source); from
its slot on, each wait is one interval. A source never moves toward another publisher's time, only to its own slot.
Remote work is family-serialized: one source owns its HTTP refresh, isolated child-process document examination and
optional artwork follow-on as one bundle, then a 2.5-second event-driven cooldown separates the next source admission.
This prevents simultaneous publisher refreshes from bunching into one burst. A source whose whole interval has passed (a
resume, an old cache at start) is due at once, so a catch-up runs as one serialized train, and each source's next
refresh then lands on its own slot: the train dissolves within one interval. (Before slots, the last success plus the
interval kept 14 sources in a 45-second train every 15 minutes: soak, 13 Dec.) The parser process is a single lazy
family resource, not another scheduler: it starts only on real remote document examination, admits one parse at a time,
and is closed when the final active FEEDS lease becomes dormant/retired. A parser failure never falls back to the
main-process parser. A source in persisted failure backoff remains an absolute floor. Manual refresh queues behind an
occupied source bundle instead of bypassing the lane. Cache-first local publication reconstructs validated cached
artwork bindings and does not construct network transport or parser machinery until refresh is actually due. Fetches run
on the shared IO pool at LOW priority; serialization is admission policy, not a poll, recurring timer or sleep loop.
Parsing/normalization is bounded to the rows a card can actually consume: CUSTOM and each NEWS provider use
`max(12, item_limit)` rather than the historical fixed 40-item normalization ceiling. The owner deduplicates CUSTOM
acquisition by endpoint fingerprint, so the same feed used on multiple displays or future CUSTOM slots shares last-good
state and network cadence while each card keeps independent presentation settings.

Cadence is projected from **currently active** leases; retiring a short fast lease cannot permanently ratchet the shared
source. An idle source releases its HTTP transport state while retaining the immutable accepted result. Reactivation
before the next due time reuses that result without rereading disk merely to recreate source state. Cache-only admission
is first; a fresh cache schedules the future due deadline without importing/constructing the HTTP stack, while an empty
cache proceeds to one bounded refresh. Persisted backoff owns subsequent failure timing. Each network refresh logs one
INFO line, `[FEEDS] Refresh source=... status=... new=... stories=... publish_ms=...`: the source is its NEWS provider
id or its CUSTOM card slots (never a URL or cache key), `new` counts stories the last accepted result did not have, and
`publish_ms` is its GUI-thread delivery. The refresh gate's own lines (`[REFRESH_GATE]`, which name only a family) are
DEBUG.

A story action opens exactly two kinds of target: an HTTP/S page, or a BitTorrent magnet link admitted by
`core/feeds/magnet.py`, which the user's registered torrent client opens. A magnet must carry a real v1/v2 info hash,
contain only RFC 3986 characters with well-formed `%XX` escapes (nothing that could break the handler's command-line
quoting) and fit in 4096 characters; anything else is not clickable. The card validates each row once when rows publish
(`FeedRowsModel.replace_rows`), so role reads, hover and highlight do no Python work and a click is one set lookup; the
product action and the secure helper each repeat the same rule once per click. On the saver the magnet takes the same
Winlogon handoff as a page (the helper opens it with `os.startfile` and skips browser foregrounding), so the installed
helper must be rebuilt to admit it. There is no managed `.torrent` download: an HTTP/S `.torrent` link opens in the
browser like any page (`tests/test_feed_magnet.py`).

Each source state also has a job-scoped cancellation event. When its last **active** lease disappears, that event
cancels queued/streaming work without stopping other sources owned by the same family generation. The worker checks it
before source I/O and through bounded transport reads; source refresh also checks after transport/parsing and before
cache writes, so cancellation is not persisted as provider failure or backoff. A canceled completion cannot publish, and
an endpoint with no remaining attached leases is pruned after its worker finishes. A shared endpoint remains active
while any of its leases is still active. An inactive attached lease may retain an immutable last-good result for
reactivation without keeping an HTTP session open. Source sessions are closed only after their in-flight worker exits,
not from a GUI-side `stop()` during an active read.

Worker callbacks are tagged/fenced to the runtime generation and presentation consumers are weakly attached.
Presentation retirement stops its lease and detaches the callback; the runtime-service manager remains final lifetime
authority. QML owns no timer, network operation or remote image source.

Deterministic root-cause coverage lives in `tests/test_feed_durable_runtime.py`: a spawned parser child must succeed
even when the parent parser is poisoned, parser/examiner failure must retain last-good state, and a fresh `FeedSource`
must restore cached rows plus their validated cached artwork with network construction forbidden.
`tests/test_feed_runtime.py` additionally guards family staggering, the per-source slots after startup and after a
catch-up, the eight-source startup barrier and parser-process retirement when the final active FEEDS lease becomes
dormant. These tests are the acceptance mechanism; no long soak or special build profile is required to prove the
contracts.

The runtime admits every registered CUSTOM slot with event-driven optional local artwork. Source-specific in-flight
cancellation/pruning is part of the shared family owner: the last active lease cancels that endpoint without disturbing
unrelated active endpoints, identical endpoints share one source, and artwork eviction protection covers every published
source (`tests/test_feed_runtime.py`, `tests/test_feed_artwork_multisource.py`, `tests/test_feed_custom_slots.py`). NEWS
cards are the same leases, one per publisher (`tests/test_feed_news.py`).

## Invariants

These rules apply to every FEEDS change:

- Preserve endpoint-isolated, non-expiring last-good state. Transport/parser/empty-result/provider failure must not
  erase an accepted snapshot.
- Preserve strict CUSTOM endpoint identity. Reconfiguring a slot from endpoint A to endpoint B may never display A while
  B warms or fails.
- Feed validity remains image-independent. Artwork is optional and locally admitted; no remote QML image URLs. An
  article page is read only as the last resort above: remembered, budgeted, failing gently.
- No per-widget poller, QML timer, second downloader, second Edit owner or Settings I/O on refresh/resize/hover/render
  cadence.
- Same-endpoint active consumers share source/cache/due work where privacy/cache identity permits it. Retiring one lease
  must recompute cadence rather than leave a permanently faster source.
- Identical normalized/presentation revisions do not republish retained models.
- Feed document item identities are unique. The parser deduplicates them, NEWS namespaces then deduplicates them, and
  cache/source validation rejects a malformed duplicate before presentation. Ordinary publications reconcile those
  identities through bounded Qt row insert/remove/move and role-scoped changes, rather than resetting the retained
  model.
- External actions stay capability-specific. HTTP/S story URLs and validated magnet URIs are admitted foreground
  actions. Managed `.torrent` file handling is not a FEEDS capability.
- Feed URLs may contain private query tokens. Diagnostics/logs redact query and fragment data.
- Cache maintenance deletes cache/artwork only, never CUSTOM names/URLs or credential/configuration state.

Before multiplying sources or identities, re-check **durability, content adaptability and performance neutrality**. A
red pillar blocks expansion.

## Formats not built (with reopen conditions)

Supported formats are listed above. Deliberately not built, each with the condition that would reopen it:

- ActivityStreams 2.0 / ActivityPub outboxes: Mastodon, Lemmy, PeerTube and Pixelfed all publish RSS that discovery
  already finds; outboxes need paging and often signed fetches. Reopen if a fediverse platform drops RSS.
- AT Protocol (Bluesky): profiles publish RSS. Reopen if that stops.
- Nostr: not HTTP; out of scope for a bounded HTTP feed source.
- OPML: a list of feeds, not a feed. A possible later "import subscriptions" convenience, not a format.
- WebSub: push notification, not a format; the pull cadence does not need it.
- Microformats1 hAtom: common theme markup rather than a feed on sites that advertise RSS anyway (see supported formats
  above).

## Optional operator-triggered physical review

Implemented FEEDS work is operator-accepted; the checks below are reference scenarios, not an automatic release blocker.
Reopen only on a reported defect or explicit new request.

- [ ] Two or more Custom slots live on the saver at once, first with different endpoints and then the same endpoint in
  two slots; Settings round-trips every slot.
- [ ] Two or three NEWS cards, including Anime, with images on in List and Grid: stories interleave newest-first with
  publisher attribution on every row, the subtitle lists publishers, TEST SOURCES reports only failing sources,
  unticking a publisher removes its stories on the next runtime, and an offline restart keeps last-good stories.
- [ ] The Feeds page reads News then Custom with every bucket closed; opening a sibling closes only that sibling; the
  one Refresh row applies to every card.
- [ ] Magnet rows open the torrent client directly in Dashboard and, on the saver, open it only after the saver exits
  through the existing helper/handoff path.
- [ ] Wallpaper-feed coordination logs `[RSS_COORD] Pass:` then `+1 WxH` only at or above the displays' size; stale
  rotation retires a third only after replacements land; undersized images are never presented.
- [x] Heavy transition + active Visualizer + FEEDS refresh shows no meaningful parser/GIL regression to freshness,
  Settings entry or teardown against the accepted baseline. Accepted 2026-10-02 from the focused 13-test gate plus a
  two-display source run with active Bubble: the former recurring 180-350 ms refresh stalls were absent; the one 63 ms
  refresh-window outlier coincided with first lazy parser-child activation and subsequent windows returned to ordinary
  low tails. Warm cache restore supplied existing local artwork with zero network artwork attempts.

## Transition admission for source work (R161)

The running generation's single `RefreshTransitionGate` coordinates the FEEDS
family's cache, remote refresh, optional artwork, and GUI publication with a
whole-image transition batch. An already-admitted FEEDS job holds its claim until
its final UI delivery, so image changes wait without advancing queue/history.
A pending image transition outranks new FEEDS admissions; when the last selected
display finalizes, deferred FEEDS intents resume from the existing source owner.
Deferrals are generation-fenced and deduplicated per source, not polled. Retiring
the display generation closes the gate before feed-owner cancellation.

This is specifically a **FEEDS** admission contract. Other widget families
retain their existing behavior until reviewed and explicitly integrated; the
source gate is not a global promise that all widget refreshes are quiescent.
