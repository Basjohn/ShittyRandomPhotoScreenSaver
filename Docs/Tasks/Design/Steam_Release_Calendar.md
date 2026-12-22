# Steam Release Calendar · Research and proposal

## Summary

**The answer (22 December 2026).** Valve does not offer the Personal Calendar through any API I could find, and its page
needs a signed-in Steam session, which we do not hold and our own contract forbids. We can still build a close relative
with what the app already has. Your wishlisted and followed games on their release days should match Steam's; the
"games we think you would like" part would be our own approximation, made from the games you play and Steam's anonymous
"more like this" search. No new key, sign-in or consent is needed, but one check on your own account must pass first: I
could not prove the wishlist answer without sending your SteamID. A click on the card's header can open Steam's real
calendar in your browser.

Research only: nothing here is built or promoted.

## Index

- [1. What the Steam feature is](#1-what-the-steam-feature-is)
- [2. What serves it](#2-what-serves-it)
- [3. What we hold and use today](#3-what-we-hold-and-use-today)
- [4. Data sources against our rights](#4-data-sources-against-our-rights)
- [5. How close we can get](#5-how-close-we-can-get)
- [6. Proposal](#6-proposal)
- [7. The work in order](#7-the-work-in-order)
- [8. Risks and open questions](#8-risks-and-open-questions)
- [9. Side findings in our code](#9-side-findings-in-our-code)
- [10. What was verified and what is inferred](#10-what-was-verified-and-what-is-inferred)
- [Sources](#sources)

## 1. What the Steam feature is

**Name and place.** Steam Personal Calendar, `https://store.steampowered.com/personalcalendar`. It is also a section of
the Store home page and, since the 13 October 2026 client update, of Big Picture's home screen.

**History.** Steam Labs experiment 16 in October 2025, on the refreshed Store home page in June 2026, and a full Store
feature on 23 October 2026. It gained wishlist, Early Access and DLC filters on the way. It is recent and Valve still
works on it, so expect changes.

**What it shows.** Recent and upcoming releases on a day-by-day calendar. The full page covers eight weeks. The home
page covers this week, two weeks back and two weeks ahead. Days run Monday to Friday, and weekend releases sit on the
following Monday.

**How it chooses,** by Valve's own description:

1. It finds players whose playtime looks like yours. The games you play most count most.
2. It takes what those players wishlist or play and you do not have.
3. It adds your own wishlisted games as reminders, unless you hide them.
4. It places each game by its public release date. A game without an exact day is not shown.

The model is retrained daily. Placement is not sold or picked by hand. DLC appears only if you own the base game, and
demos never do. A game delayed by more than a day within two weeks of launch drops off until it is out.

## 2. What serves it

**No public interface.** Steam's own public API list, read without a key, has two store services, `IStoreService` and
`IWishlistService`, and neither has a calendar method. The community-kept copy of Steam's web definitions has no
calendar file, and the shared definitions file never mentions one. I found no RSS or iCal version either.

**The page needs a login.** Asked for anonymously, it redirects to Steam's sign-in page. I did not sign in, and I did
not take the page's scripts apart, so the exact internal call is unknown. My inference is that it is private to the
signed-in site.

**What this rules out.** Using it would take a Store session cookie or token. That is a new credential, and
`Docs/Reference/Steam_Source_Contracts.md` already refuses Store cookies, authenticated scraping and browser automation.
I recommend keeping that rule.

**The useful find.** The Store's general search and item services do answer anonymously. They are undocumented, but our
artwork code already uses one of them. They can list upcoming games in a date window, find upcoming games similar to a
given game, and give each date with its precision.

## 3. What we hold and use today

| Thing | State today |
| --- | --- |
| Steam Web API key | Held, encrypted, typed in by the user |
| SteamID64 | Held, encrypted, from Steam's OpenID page |
| Store cookie, session, access token | None, and forbidden by contract |
| Profile visibility | Whatever the user set; private data is a normal state, not an error |
| Owned and recently played games, with playtime | Fetched with the key; cached per profile |
| Followed games | Fetched by Games You Follow; the code sends the SteamID only, no key |
| Game news, names, artwork | Fetched anonymously from public Steam addresses |
| **Wishlist** | **Not read anywhere today** |

**Rules a new card must follow:**

- **Cache first.** Show the last good data at once. A failed, private or odd answer never overwrites or freshens it.
- **One owner.** One source, worker job and deadline for each runtime generation, shared by every display. No timer in
  QML, no polling, and nothing at all while no card is active.
- **Network.** Worker threads only, through `core/network` with bounded DNS, size limits, timeouts, joined requests and
  60 to 900 second backoff.
- **Transitions.** A source job claims the refresh and transition gate, as Games You Follow does.
- **Privacy.** Identifiers stay out of logs, settings and QML. QML gets local pictures and a row number only.
- **Settings.** One canonical default for each key, every key classified for the Settings exit, no file access on the
  GUI thread, and no second store or cache of settings.

## 4. Data sources against our rights

"Undocumented" means Valve does not describe it on its partner site, so it can change without notice.

| Source | Status | Needs | What it gives | Use it? |
| --- | --- | --- | --- | --- |
| Personal Calendar page | Store page, no API | Store login | The real thing | Link to it only |
| `IWishlistService/GetWishlist` | In Steam's public list, not on the partner site | SteamID, no key listed | App ids, your priority, date added | **Yes**, after the check in step 1 |
| `IStoreService/GetGamesFollowed` | Same | SteamID (as we do now) | App ids | **Yes**, already used |
| `IPlayerService` owned and recent | Documented | Our key and SteamID | Playtime, for choosing seed games | **Yes**, already used |
| `IStoreBrowseService/GetItems` | Undocumented | Nothing | Name, exact time, date style, Early Access exit date, art, tags | **Yes**, already used for art |
| `IStoreQueryService/MoreLikeThis` | Undocumented | Nothing | Games similar to one game, limited to a date window | **Yes**, for suggestions |
| `IStoreQueryService/Query` | Undocumented | Nothing | Upcoming games by window, sort, parent game for DLC | **Yes**, for DLC |
| Store `appdetails` | Undocumented | Nothing | Date as finished text ("Q4 2026"), art; one game a call | No: `GetItems` does 100 at once |
| Store `featuredcategories`, popular upcoming search | Undocumented | Nothing | Ten popular titles; names and pictures | No: not personal |
| `IStoreAppSimilarityService/PrioritizeAppsForUser` | Undocumented | Refused without a key | A personal weight for games we name | Perhaps, see question 2 |
| `IStoreService/GetRecommendedTagsForUser` | In Steam's public list | Refused without a key | Tags Steam suggests for you | No: probably needs a login token |
| `IStoreService/GetAppList` | Documented | Any key | Every app id, no dates | No |

**Limits and terms.** The Web API terms, last updated in July 2010, allow 100,000 calls a day, require the key to stay
secret, and allow fetching a user's data only at that user's request. They also ask for a privacy policy and forbid
implying that Valve endorses the app. I found no published limit for the undocumented services. This plan needs about 20
to 30 small requests a day.

**What the anonymous calls returned:**

- 100 games in one `GetItems` request: all 100 answered, 169 KB.
- 50 similar games for one seed: 63 to 87 KB. About three in five were already out or had an exact day.
- Similar upcoming games were sensible at the top. Stardew Valley gave Witchbrook and Hawthorn. Baldur's Gate 3 gave
  Warhammer 40,000: Dark Heresy and Starfinder: Afterlight. Small unknown titles follow quickly.
- **Adult games come back unless we exclude them.** For Baldur's Gate 3 the exclusion cut 36 results to 11.
- Demos slip through the "games only" filter, so we must drop them ourselves.

## 5. How close we can get

| Part of Steam's calendar | Ours | Why |
| --- | --- | --- |
| Your wishlisted games on their day | **Should match** | Same list and same public date, if step 1 passes |
| Exact release days, weekend rule, eight weeks | **Match** | The dates come from Steam; the rules are published |
| Game art, name, Early Access mark | **Match** | Same Store data |
| DLC for games you own | **Match in kind** | We can ask for upcoming DLC by owned parent game |
| Leaving Early Access | **Partly** | We see the date on games we already know; finding others by it is unproven |
| Suggested games | **Approximation** | Steam compares you with other players; we compare games with games |
| The order and exact set of suggestions | **Impossible** | It is Valve's private model |
| Your ignored games and Store content preferences | **Impossible without a login** | Only the signed-in Store knows them |

Frankly: the reminder half should be as good as Steam's. The discovery half will feel related but not the same. Expect
different titles from the ones Steam shows you, and more obscure ones.

**Where ours can be better.** Steam leaves out games without an exact day. We can list your wishlisted and followed
games with vague dates separately. We can also say truthfully why a game is there: "Because you play Stardew Valley".

## 6. Proposal

A fifth Steam card, **Release Calendar**, id `release_calendar` everywhere, off by default. The name avoids "Personal
Calendar" so nobody takes it for Valve's own.

### Data flow

```text
wishlist + followed games ---------------------+
owned + recent games -> up to 8 seed games     |
  -> MoreLikeThis for each seed (8-week window) +-> one id list -> GetItems (100 a call)
  -> upcoming DLC for owned games -------------+        |
                                                        v
              snapshot in the profile's Steam cache -> projection into days -> QML
```

- **Seeds.** Up to eight games, weighted by recent and lifetime playtime. Hours stop counting at about 100, so one huge
  favourite cannot fill the card.
- **Ranking.** A game similar to several seeds, or near the top of one list, ranks higher. Owned games are removed.
  Wishlisted and followed games always come before suggestions.
- **Filters.** Real games only (no demos), and adult titles excluded in the request itself.

### What we reuse

| Need | Existing owner |
| --- | --- |
| Requests, status, redaction | `core/steam/backend.py`, with new entries in `models.py` |
| Joining and backoff | `core/steam/request_policy.py` |
| Cache file and locks | `core/steam/cache.py` |
| Identity | `core/steam/credentials.py`; no change to `core/account_setup/` |
| Owned and recent games | The cache records Achievement Pulse and Abandonment Issues already share |
| Followed list | The daily membership check in `games_followed_source.py`, made callable by both cards |
| Artwork | `core/steam/assets.py`, with one new small landscape shape |
| Shared runtime | The owner and lease shape of `widgets/steam_followed_runtime.py` |
| Click to a game | `links.store_target`; the display manager already accepts it |
| Card, header, text, art fade | `OverlayCard`, `BrandedHeader`, `ShadowedText`, `ArtworkFadeImage` |

Two shared pieces should be extracted, not copied a third time. The owned and recent fetch exists twice, in
`achievement_pulse_cache.py` and `abandonment_cache.py`. The `GetItems` call sits inside `assets.py`, outside the
backend's source list. Both should become one shared function with the old callers moved to it.

### Cache and refresh

- **One new record** for each profile, `release_calendar`: the known games with dates, where each came from, and when
  each part was last fetched.
- **The shared Steam refresh setting** decides when the card may look. Each part then has its own age: suggestions and
  DLC 24 hours (Steam retrains daily), followed list 24 hours as now, wishlist and dates 6 hours.
- **Midnight.** The one existing deadline also wakes at local midnight to move "today", without a request.
- **Pictures.** Only for games the card can show, a few a refresh. They share the existing 256-image budget.

### When something fails

| Case | The card shows |
| --- | --- |
| No Steam connection | The Steam family's usual "not connected" state |
| Wishlist private, refused or an empty answer | "Wishlist not available", with the other games still there; never "your wishlist is empty" |
| Playtime private | Wishlist and followed games only, and no suggestions |
| A Store service changes or disappears | The last good calendar, marked as cached, then backoff |
| Offline | The last good calendar; passed days fall away by themselves |
| A quiet week | "Nothing on your calendar this week" and the next dated game |

### Look

- **Week view:** five columns, Monday to Friday, with today marked. Small landscape game pictures sit under each day,
  and "+3" stands for what does not fit. A tall or narrow card becomes a day-by-day list.
- **Marks:** one small glyph for wishlisted and one for followed. Suggestions carry the "Because you play" line where
  there is room.
- **Later:** a slim lane at the bottom for vague dates.
- **Header click** opens Steam's real calendar in the browser, where the user is probably signed in already. It is one
  fixed address, added to `links.py` and to the display manager's list of allowed links.
- **Editing roles:** `header`, `refresh`, `days` and `later`, each one stable group.

### Vague dates

Steam sends a style with each date. **It also sends a full time for vague dates, which is only the last day of the
period.** Placing that on the calendar would invent a release day, so the style decides:

| Steam's style | Example shown | Where |
| --- | --- | --- |
| `date_full` | Thu 28 January | On its day, in the user's own time zone |
| `date_month` | January 2027 | Later |
| `date_quarter` | Q1 2027 | Later |
| `date_year` | 2027 | Later |
| `text_comingsoon`, `text_tba` | Coming soon, To be announced | Later, at the end |
| Anything unknown | Date not announced | Later, at the end |

The period is read in UTC, so a month never slips by one near midnight. Suggestions with vague dates are dropped.

### Settings, in brief

On the Steam page, in the same buckets as the other cards:

- **Layout:** position, display, weeks ahead (1 to 6, default 2), view (Week or List).
- **Content:** Wishlisted Games, Followed Games, Suggested Games, DLC for Games You Own, Early Access, Games Without a
  Date, Hide Adult Games (on by default).
- **Appearance:** the shared surface material, font, size and artwork rows.

A line under Wishlisted Games says that the app reads the wishlist from Steam with the account already connected.
Each key gets its default in `default_settings.py` and its line in `engine/settings_live_apply.py`. The id also joins
the family catalogue, widget descriptors, service and QML registries, appearance roles, stack predictor and Naming doc.

### What is new code

- `core/steam/release_calendar_source.py`: fetch, merge, rank and cache.
- `core/steam/release_calendar_projection.py`: days, vague dates and labels. No clock of its own, so it is easy to test.
- `widgets/release_calendar_runtime.py`: the shared owner and lease.
- `rendering/quick/widgets/release_calendar.py` and `ReleaseCalendarPresentation.qml`.
- The settings rows and registrations above.

It is all Python and QML, so Linux gets the same card. The native core is not touched.

## 7. The work in order

1. **Prove the wishlist answer.** A small tool beside `tools/steam_followed_g0_probe.py` makes one request with the
   identity the app holds and prints only the status and a count. It needs the operator's yes.
   *Done when* we know what a real account returns without a key, and how a private or empty wishlist looks.
2. **Update the contracts.** Add the wishlist, `GetItems`, `MoreLikeThis` and `Query` to
   `Steam_Source_Contracts.md`, each marked undocumented where it is, and write the card's reference page.
   *Done when* the source table names every Steam address the app calls.
3. **Extract the shared pieces.** One owned and recent fetch, one followed-list check, one `GetItems` call in the
   backend. `input_json` joins the redacted parameters, because it carries game ids.
   *Done when* the three existing cards use them and their named tests pass unchanged.
4. **Build the source.** Merge, rank, filter and cache, tested with saved answers and never live.
   *Done when* tests cover private, empty, refused, malformed, oversized and rate-limited answers, adult and demo
   filtering, and keeping the last good data.
5. **Build the projection.** *Done when* tests cover each date style, weekends, year end, time zones and the clock
   change, and a negative control shows that a vague date can never land on a day.
6. **Build the runtime owner.** *Done when* two displays share one owner, switching the card off leaves no job or
   deadline, and midnight moves the day without a request.
7. **Mock, then build the card.** Week, list, crowded, quiet and unavailable, in dark and bright.
   *Done when* the visual auditor accepts the real card against the mock on 3x sheets.
8. **Settings and registration.** *Done when* the settings, catalogue, live-apply and stacking tests pass, and each
   switch works at the Settings exit without a full rebuild.
9. **Prove it running.** *Done when* a private-desktop run shows a correct week on real data, no hitch during
   transitions, about 30 requests or fewer a day, and the same behaviour on Linux.

Steps 1 to 6 with Suggested Games left out already make a useful card. Suggestions can follow as a second landing.

## 8. Risks and open questions

1. **Does the wishlist answer without a key for a real account?** I expect so: its listing matches the followed list,
   which the app reads that way today. *Recommendation:* do step 1 before anything else. If it fails, try the key we
   already hold. If that also fails, build with followed games and suggestions, or stop.
2. **Could Steam rank our candidates itself?** `PrioritizeAppsForUser` returns a personal weight for games we name. It
   refused an anonymous call, and our key may or may not be enough. *Recommendation:* test it once in step 1, with the
   same yes. If it works, use it as the ranking and keep ours as the fallback.
3. **Undocumented services can change.** *Recommendation:* accept it. We already depend on one. Check every answer
   strictly, keep the last good calendar, and let the wishlist and followed parts stand without suggestions.
4. **Reading the wishlist is new, even though no new right is needed.** *Recommendation:* on by default inside a card
   that is itself off by default, with the plain line in Settings.
5. **Weak suggestions.** Similar-game search brings obscure titles. *Recommendation:* cap suggestions at three a day,
   prefer games that match two or more seeds, and judge a real week before release.
6. **Adult content.** We cannot see the user's Steam preferences. *Recommendation:* exclude it by default in the
   request, with one switch.
7. **Should popular games fill a quiet week?** *Recommendation:* no. It would stop being personal, and the Feeds cards
   already carry gaming news.
8. **Signing in to the Store for the real calendar.** *Recommendation:* no. It is a new credential with full account
   reach, for a gain the header link mostly gives already.
9. **Release times are not promises.** Steam's time is the planned one and can move. *Recommendation:* show the day
   only, never a countdown.

## 9. Side findings in our code

- **Store header pictures are always refused.** `core/steam/followed_app_metadata.py:41-45` rejects any address with a
  query, but all four addresses the Store returned today end in `?t=<number>`. So the header fallback in
  `games_followed_source.py:570` can never be filled. I ran the check: the same address passes without the stamp and
  fails with it. The later `GetItems` lookup in `assets.py` hides most of the effect. *Fix:* accept a query that is
  only `t=` and digits, store the address without it, and add that shape to
  `tests/test_steam_followed_metadata_and_artwork.py`, whose accepted address has no stamp.
- **The contracts page omits two addresses we call:** `IStoreBrowseService/GetItems` and Store `appdetails`. Step 2
  covers it.
- **The contracts page says the followed list uses the API key.** The code sends the SteamID only
  (`backend.py:187-193`). Correct the page.

## 10. What was verified and what is inferred

**Verified on 22 December 2026,** by reading our code and by about 40 small anonymous requests with a generic client
name. No key, SteamID, name or setting of the operator's was sent, and nothing was signed in.

- The calendar page redirects an anonymous visitor to sign-in.
- Steam's public API list has no calendar method.
- `GetItems`, `MoreLikeThis` and `Query` answer anonymously, with the fields, sizes and date styles given above.
- `PrioritizeAppsForUser` and `GetRecommendedTagsForUser` refuse a call without a key (HTTP 401).
- The feature's behaviour and dates come from Valve's Steamworks page and Valve's own news posts.
- The app never reads the wishlist today, and the header check fails as described.

**Inferred, not proved:**

- The calendar is served by a private call of the signed-in site.
- The wishlist answers with a SteamID alone. My calls without a real account, to the wishlist and to the followed
  list, failed in the same way, which fits but proves nothing. Community reports say the profile's "Game details"
  setting controls whether it is visible.
- Which numbers mean "adult" in Steam's filter. Excluding 3 and 4 removed the adult title I checked.
- That suggestions will feel good enough. I judged three seed games by title only, not a whole profile.
- The request count and the ages in the cache plan.

## Sources

- Steamworks, Personal Calendar: `https://partner.steamgames.com/doc/marketing/visibility/personalcalendar`
- Valve, full release, 23 October 2026: `https://store.steampowered.com/news/app/593110/view/710037059469839718`
- Valve, Store home page, 4 June 2026:
  `https://steamcommunity.com/ogg/593110/announcements/detail/704394876188361009`
- Steamworks, release dates: `https://partner.steamgames.com/doc/store/release_dates`
- Steamworks, IStoreService: `https://partner.steamgames.com/doc/webapi/IStoreService`
- Steam Web API terms: `https://steamcommunity.com/dev/apiterms`
- Steam's public API list: `https://api.steampowered.com/ISteamWebAPIUtil/GetSupportedAPIList/v1/`
- Community copies of Steam's definitions: `https://github.com/SteamDatabase/Protobufs` (folder `webui`),
  `https://github.com/SteamTracking/SteamTracking` (folder `API`) and `https://steamapi.xpaw.me/`
