# Steam Release Calendar · Research and proposal

## Summary

**Verdict (22 December 2026): the genre route is reliable enough to build, on one condition.** The card must keep only
games that rank high in Steam's public "most wishlisted" order for their genre. That is Steam's own count over all its
users, read anonymously, not anybody's personal wishlist. **If that order is not acceptable, drop the idea:** without it
the lists are mostly filler.

- **It works.** Steam's genre filter is accurate, the dates are Steam's own, and the ranked lists came back identical
  when asked again two minutes later. Day-to-day steadiness is not tested yet, so step 2 checks it before any code.
- **It is thin.** RPG, Strategy and City Builder together give at least 35 games over eight weeks: 0, 0, 2, 4, 9, 8, 6
  and 6 a week. About 15 are names many players would know, and only one of those comes in the next four weeks.
- **Followed games cannot carry it.** Twenty followed unreleased games would put one or two on the calendar in eight
  weeks.
- **It is not Steam's Personal Calendar.** It shows what is coming in genres you pick, not what Steam thinks you like.

**Decided by the operator:** personal wishlists are out ("useless for a calendar"), and so is any request with the
SteamID. The card rests on genres and followed games. Research only: nothing here is built or promoted.

**One conflict to settle:** Steam gives the followed list only in answer to a SteamID request. Games You Follow already
makes that request today. This plan makes none of its own and only reads the list that card saved. If even that is
unwanted, leave followed games out; the genre part does not need them.

## Index

- [1. The genre test](#1-the-genre-test)
  - [Does the filter return the right genre?](#does-the-filter-return-the-right-genre)
  - [Are the games any good?](#are-the-games-any-good)
  - [Which signal sorts the wanted from the filler?](#which-signal-sorts-the-wanted-from-the-filler)
  - [Against Steam's own "popular upcoming" page](#against-steams-own-popular-upcoming-page)
  - [Is it steady?](#is-it-steady)
  - [Can genres be chosen from what you play and follow?](#can-genres-be-chosen-from-what-you-play-and-follow)
  - [Could followed games fill it alone?](#could-followed-games-fill-it-alone)
- [2. What the Steam feature is](#2-what-the-steam-feature-is)
- [3. What serves it](#3-what-serves-it)
- [4. What we hold and use today](#4-what-we-hold-and-use-today)
- [5. Data sources against our rights](#5-data-sources-against-our-rights)
- [6. How close we can get](#6-how-close-we-can-get)
- [7. Proposal](#7-proposal)
  - [Data flow](#data-flow)
  - [What we reuse](#what-we-reuse)
  - [Cache and refresh](#cache-and-refresh)
  - [When something fails](#when-something-fails)
  - [Look](#look)
  - [Vague dates](#vague-dates)
  - [Settings, in brief](#settings-in-brief)
  - [What is new code](#what-is-new-code)
- [8. The work in order](#8-the-work-in-order)
- [9. Risks and open questions](#9-risks-and-open-questions)
- [10. Side findings in our code](#10-side-findings-in-our-code)
- [11. What was verified and what is inferred](#11-what-was-verified-and-what-is-inferred)
- [Sources](#sources)

## 1. The genre test

Forty anonymous requests on 22 December 2026, for RPG, Strategy, Roguelike, City Builder, Metroidvania and Souls-like.
Weeks run from that day, so weeks 1 and 2 are Christmas and New Year.

### Does the filter return the right genre?

**Yes, loosely.** A second service confirmed the genre tag on 84 of 84 games checked. Players set the tags, though, so a
tag can be a minor one. Of 393 dated games, the genre was among the game's first five tags for 54% and its first ten
for 84%. The card should require the first ten.

### Are the games any good?

**Not without a popularity cut.** Steam lists hundreds of upcoming games in each genre, and most are tiny.

| Genre | Dated games in Steam's popular order, weeks 1 to 8 | Of those in the genre's 100 most wishlisted |
| --- | --- | --- |
| RPG | 10, 11, 13, 11, 21, 14, 8, 3 | 0, 0, 2, 1, 2, 2, 1, 1 |
| Strategy | 12, 7, 10, 20, 17, 13, 5, 6 | 0, 0, 0, 0, 2, 2, 0, 2 |
| Roguelike | 7, 5, 11, 16, 27, 15, 9, 2 | 0, 0, 3, 2, 4, 1, 1, 0 |
| City Builder | 5, 3, 14, 11, 11, 7, 7, 5 | 0, 0, 0, 0, 4, 1, 3, 1 |
| Metroidvania | 2, 2, 3, 3, 6, 4, 4, 1 | 0, 0, 0, 0, 1, 1, 1, 0 |
| Souls-like | 4, 0, 4, 7, 5, 3, 4, 1 | 0, 0, 0, 1, 1, 1, 1, 0 |

The middle column covers the first 100 results for each genre. The right column is counted from the wishlist order.

**Going deeper helps.** RPG's top 300 gives 0, 0, 3, 5, 10, 8, 3 and 4 a week. With Strategy's top 200 and City
Builder's top 100 that makes 44 different games in eight weeks: 0, 0, 3, 5, 13, 11, 6 and 6. The ten-tag rule above
removes 7 of them, and 2 more could not be checked, which leaves 35. By my own judgement about 15 are names many players
would know, among them Witchbrook, Warhammer 40,000: Dark Heresy, Tropico 7, Company of Heroes and Romancing SaGa 3.
**Only one of those 15, ANANTA, falls in the next four weeks.**

**Narrow genres stay thin.** Metroidvania and Souls-like give three or four ranked games in eight weeks. They only work
beside a broad genre.

### Which signal sorts the wanted from the filler?

| Signal | Result |
| --- | --- |
| Steam's "most wishlisted" order for a genre | **Works.** Big names lead, and it is steady |
| The item search with sort number 20 | Good at putting dated games first, but over half of its first 25 are filler in five of six genres |
| The item search with sort numbers 10, 11 or 12 | Useless in a genre: mostly unknown games |
| Reviews | Not usable: these games are not out |
| Publisher | Returned, but it needs a hand-kept list of who matters |
| Follower counts | Not tested |

### Against Steam's own "popular upcoming" page

For the next four weeks, using the first 100 entries on each side:

| Genre | Steam's page | Ours, no cut | On both | Steam's entries that are also highly wishlisted |
| --- | --- | --- | --- | --- |
| RPG | 83 dated, 6 demos | 45 | 17 | 1 |
| Strategy | 100 dated, 15 demos | 49 | 15 | 0 |
| Metroidvania | 15 dated, 3 demos | 10 | 10 | 0 |

- **What we miss:** small games out in the next few days. Three quarters of Steam's RPG page was for the coming week.
- **What we add:** better-known games further out, and no demos.
- **What a genre list misses anyway:** Steam's 200 most wishlisted games include 15 with a day in the next eight weeks.
  The six genres found 8. The other 7 included Tomb Raider: Legacy of Atlantis and METRO 2039, whose genres I did not
  ask for.

### Is it steady?

- **Ranked lists:** the same 100 games in the same order, for both the wishlist order and sort 20.
- **Sort 11:** only 39 of 100 games were the same the second time. It must not be used.
- **Limit of this test:** the repeats were only about two minutes apart. Day-to-day steadiness is untested.
- **Vague dates:** 169 of Steam's 200 most wishlisted games have no exact day. They are easy to recognise and set aside.
- **Adult games, demos and DLC:** none among 517 item search results once adult titles were excluded in the request. The
  wishlist order was not asked to exclude them. The 42 dated games I could check from it were all full games and none
  was adult, but the card must still filter for itself.
- **Early Access:** clearly marked, 113 of the 517.

### Can genres be chosen from what you play and follow?

**Only as a suggestion.** I invented a profile: eight played games with made-up hours (Stardew Valley, Baldur's Gate 3,
Hades, Cities: Skylines, Elden Ring, Factorio, Hollow Knight, Crusader Kings III) and four followed ones.

- **Raw tags fail.** They gave "Sandbox", "Multiplayer" and "Singleplayer".
- **With a fixed list of real genres** the result was RPG, Life Sim, Souls-like, Simulation, Strategy, Farming Sim, CRPG
  and Management. That is sensible, but RPG wins because so many games carry it. Roguelike and Metroidvania were lost,
  though Hades and Hollow Knight are in the profile.

So the user should pick genres in Settings, with a button that suggests some.

### Could followed games fill it alone?

**No.** I used Steam's 200 most wishlisted games as a stand-in, because people follow the same kind of game:

| Of 200 wanted, unreleased games | Count | For someone following 20 of them |
| --- | --- | --- |
| Have a day in the next 4 weeks | 6 | 0.6 games |
| Have a day in the next 8 weeks | 15 | 1.5 games |
| Have any exact day | 31 | 3 games |

Followed games that are already out add nothing. They belong on the card as marked highlights, not as its content.

## 2. What the Steam feature is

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

## 3. What serves it

**No public interface.** Steam's own public API list, read without a key, has two store services, `IStoreService` and
`IWishlistService`, and neither has a calendar method. The community-kept copy of Steam's web definitions has no
calendar file, and the shared definitions file never mentions one. I found no RSS or iCal version either.

**The page needs a login.** Asked for anonymously, it redirects to Steam's sign-in page. I did not sign in, and I did
not take the page's scripts apart, so the exact internal call is unknown. My inference is that it is private to the
signed-in site.

**What this rules out.** Using it would take a Store session cookie or token. That is a new credential, and
`Docs/Reference/Steam_Source_Contracts.md` already refuses Store cookies, authenticated scraping and browser automation.
I recommend keeping that rule.

**The useful find.** Some Store services answer anonymously. They are undocumented, but our artwork code already uses
one of them. Together they give the most wishlisted upcoming games of a genre, and each game's date with its precision.

## 4. What we hold and use today

| Thing | State today |
| --- | --- |
| Steam Web API key and SteamID64 | Held, encrypted |
| Store cookie, session, access token | None, and forbidden by contract |
| Owned and recently played games, with playtime | Fetched by Achievement Pulse and Abandonment Issues; cached per profile |
| Followed games | Fetched by Games You Follow; cached per profile |
| Game news, names, artwork | Fetched anonymously from public Steam addresses |
| Personal wishlist | Not read, and it stays that way |

**This card sends no identity at all.** It reads the lists the other Steam cards have already saved, and everything it
fetches itself is anonymous.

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

## 5. Data sources against our rights

"Undocumented" means Valve does not describe it on its partner site, so it can change without notice.

| Source | Status | Needs | What it gives | Use it? |
| --- | --- | --- | --- | --- |
| Store search, "most wishlisted" by tag | Undocumented Store page data | Nothing | Up to 100 game ids a call, in order | **Yes: the card depends on it** |
| `IStoreBrowseService/GetItems` | Undocumented | Nothing | Name, exact time, date style, tags, type, art | **Yes**, already used for art |
| `IStoreService/GetTagList` | Undocumented | Nothing | Steam's 446 tag names and numbers | **Yes**, once, to build our genre list |
| Saved followed, owned and recent lists | Our own cache | Nothing new | Followed games; playtime for suggesting genres | **Yes**, read only |
| `IStoreQueryService/Query` | Undocumented | Nothing | Games by tag and date window | No: the order above does the job alone |
| `IStoreQueryService/MoreLikeThis` | Undocumented | Nothing | Games similar to one game | No: replaced by genres |
| Store "popular upcoming" by tag | Undocumented Store page data | Nothing | This week's small releases, with demos | No |
| Store `appdetails` | Undocumented | Nothing | One game a call | No: `GetItems` does 100 at once |
| Personal Calendar page | Store page, no API | Store login | The real thing | Link to it only |
| `IWishlistService/GetWishlist` | In Steam's public list | SteamID | A personal wishlist | **Rejected by the operator** |
| Personal ranking (`PrioritizeAppsForUser`) | Undocumented | Refused without a key; takes a SteamID | A personal weight for games | **Rejected with it** |

**The order comes inside page markup.** The answer is JSON, but the list in it is a piece of the Store's web page, and
we would read the game ids from it. Our contract forbids signed-in Store scraping and does not mention anonymous page
data, so using it needs a deliberate line in `Steam_Source_Contracts.md`.

**Limits and terms.** I found no published limit for these services. The card needs about 10 to 20 requests a day,
roughly 2 to 4 MB. The Web API terms (July 2010) forbid implying that Valve endorses the app.

## 6. How close we can get

| Part of Steam's calendar | Ours | Why |
| --- | --- | --- |
| Exact release days, weekend rule | **Match** | Steam's dates and published rule |
| Game art, name, Early Access mark | **Match** | Same Store data |
| Games chosen for you | **No** | Ours are the most wanted in genres you pick |
| Your wishlist reminders | **No, by decision** | Followed games stand in for them, weakly |
| Your ignored games and Store preferences | **Impossible without a login** | Only the signed-in Store knows them |
| A full calendar | **No** | Three genres gave 6 to 9 games a week outside the holidays; some weeks are empty |

## 7. Proposal

A fifth Steam card, **Release Calendar**, id `release_calendar` everywhere, off by default.

### Data flow

```text
chosen genres -> most-wishlisted ids for each genre --+
saved followed list (if there is one) ----------------+-> one id list -> GetItems (100 a call)
                                                                              |
                              keep: exact day, real game, not adult, genre in its first ten tags
                                                                              v
                       snapshot in the Steam cache -> projection into days -> QML
```

- **Depth.** The top 300 of a broad genre, 200 of a middle one and 100 of a narrow one. Up to five genres.
- **Order.** Followed games first, then by rank within the genre. A game in two chosen genres ranks higher.
- **No filler.** An empty week stays empty and says so.

### What we reuse

| Need | Existing owner |
| --- | --- |
| Requests, status, redaction | `core/steam/backend.py`, with new entries in `models.py` |
| Joining, backoff, cache file, locks | `core/steam/request_policy.py`, `core/steam/cache.py` |
| Followed list | The record Games You Follow saves; read only |
| Playtime | The owned and recent records Achievement Pulse and Abandonment Issues share; read only |
| `GetItems` call | Moved out of `core/steam/assets.py` into the backend, shared by both |
| Artwork | `core/steam/assets.py`, with one new small landscape shape |
| Shared runtime | The owner and lease shape of `widgets/steam_followed_runtime.py` |
| Click to a game | `links.store_target`; the display manager already accepts it |
| Card, header, text, art fade | `OverlayCard`, `BrandedHeader`, `ShadowedText`, `ArtworkFadeImage` |

### Cache and refresh

- **One new record:** the games with dates, their genre and rank, and when each part was last fetched.
- **The shared Steam refresh setting** decides when the card may look. The genre order is then 24 hours old at most and
  the dates 12.
- **Midnight.** The one existing deadline also wakes at local midnight to move "today", without a request.
- **Pictures.** Only for games the card can show, a few a refresh, inside the existing 256-image budget.

### When something fails

| Case | The card shows |
| --- | --- |
| No genre chosen | A line asking for genres in Settings |
| No Steam account connected | The genre part works anyway; no followed games |
| The order changes shape or disappears | The last good list, marked as cached. Never the unranked list |
| Offline | The last good list; passed days fall away |
| Nothing this week | "Nothing big this week" and the next dated games |

### Look

- **Default view: a list by day** ("Thu 28 January", then its games), because weeks are uneven. A five-column week view
  is optional, with weekend releases on Monday as Steam does.
- **Each game:** a small landscape picture, name and genre, and a glyph if you follow it.
- **Header click** opens Steam's real calendar in the browser. It is one fixed address, added to `links.py` and to the
  display manager's list of allowed links.
- **Editing roles:** `header`, `refresh`, `days` and `later`, each one stable group.

### Vague dates

Steam sends a full time even for vague dates: the last day of the period. Placing that would invent a release day, so
the date style decides. Only `date_full` goes on a day, in the user's own time zone. A followed game with a month,
quarter or year goes into a slim "Later" lane as "January 2027", "Q1 2027" or "2027", then "Coming soon" and unknown
styles. Periods are read in UTC, so a month never slips near midnight. Genre games with vague dates are dropped.

### Settings, in brief

- **Layout:** position, display, view (List or Week), weeks ahead (2 to 8, default 6).
- **Content:** Genres (up to five, with **Suggest From My Games**), Followed Games, Early Access, Followed Games Without
  a Date, Hide Adult Games (on by default).
- **Appearance:** the shared surface material, font, size and artwork rows.

Each key gets its default in `default_settings.py` and its line in `engine/settings_live_apply.py`. The id joins the
family catalogue, widget descriptors, service and QML registries, appearance roles, stack predictor and Naming doc.

### What is new code

- `core/steam/release_calendar_source.py` and `release_calendar_projection.py`
- `widgets/release_calendar_runtime.py`
- `rendering/quick/widgets/release_calendar.py` and `ReleaseCalendarPresentation.qml`
- The settings rows and registrations above

It is all Python and QML, so Linux gets the same card. The native core is not touched.

## 8. The work in order

1. **Operator's yes to the ranking,** since it is a wishlist count, though a public one.
   *Done when* he has accepted it. A no ends the work here.
2. **Repeat the test on three days, one of them after mid-January,** with the same anonymous requests.
   *Done when* the lists change only as releases pass or dates move, and a normal week gives at least three games he
   would want to see for three genres. If not, drop it before any product code.
3. **Update the contracts.** *Done when* `Steam_Source_Contracts.md` names every Steam address the app calls, with a
   line on anonymous Store page data.
4. **Share `GetItems`.** *Done when* the artwork code uses the backend's version and its named tests pass unchanged.
5. **Build the source.** *Done when* tests on saved answers cover odd, empty, oversized and refused replies, changed
   page markup, adult and demo filtering, and keeping the last good list.
6. **Build the projection.** *Done when* each date style, weekends, year end and the clock change are tested, and a
   negative control shows that a vague date can never land on a day.
7. **Build the runtime owner.** *Done when* two displays share one owner, and switching the card off leaves no job.
8. **Mock, then build the card,** with full, quiet and empty weeks. *Done when* the visual auditor accepts it on 3x
   sheets.
9. **Settings and registration.** *Done when* the settings, catalogue, live-apply and stacking tests pass.
10. **Prove it running.** *Done when* a private-desktop run shows real data with no hitch, 20 requests or fewer a day,
    and the same behaviour on Linux.

## 9. Risks and open questions

1. **Is Steam's public wishlist count acceptable?** *Recommendation:* yes. It sends and reads nothing about the user.
   Without it, drop the card.
2. **The card hangs on one undocumented page.** *Recommendation:* accept it for an optional card. Check the shape
   strictly, keep the last good list, and never fall back to unranked games.
3. **Quiet weeks look broken.** *Recommendation:* look six weeks ahead, use the list view, and always show the next
   dated games.
4. **Is it worth a card if it is not personal?** This is the real question, and it is one of taste. *Recommendation:*
   decide after step 2, with real January lists in hand.
5. **Followed games depend on another card.** Without a saved list there are none. *Recommendation:* accept that, since
   this card then never sends the SteamID.
6. **Adult games.** *Recommendation:* excluded by default through the details each game carries, with one switch.
7. **Release times can move.** *Recommendation:* show the day only, never a countdown.

## 10. Side findings in our code

- **Store header pictures are always refused.** `core/steam/followed_app_metadata.py:41-45` rejects any address with a
  query, but all four addresses the Store returned today end in `?t=<number>`. So the header fallback in
  `games_followed_source.py:570` can never be filled. I ran the check: the same address passes without the stamp and
  fails with it. The later `GetItems` lookup in `assets.py` hides most of the effect. **Fixed 22 Dec (`b27705904`):** a
  query of only `t=` and digits is accepted and dropped, with a test.
- **The contracts page omits two addresses we call:** `IStoreBrowseService/GetItems` and Store `appdetails`. **Added 22
  Dec.**
- **The contracts page says the followed list uses the API key.** The code sends the SteamID only
  (`backend.py:187-193`). **Corrected 22 Dec.**

## 11. What was verified and what is inferred

**Verified on 22 December 2026,** by reading our code and by about 80 small anonymous requests in two rounds (40 for the
genre test). No key, SteamID, name or setting of the operator's was sent, and nothing was signed in.

- Every number in section 1, for that one day.
- The calendar page redirects an anonymous visitor to sign-in, and Steam's public API list has no calendar method.
- The feature's behaviour and dates come from Valve's Steamworks page and Valve's own news posts.
- The app never reads the personal wishlist today, and the header check in section 10 fails as described.

**Inferred, not proved:**

- That a normal January or spring week looks like weeks 5 to 8 here. Later weeks will also gain games as dates firm up.
- That the lists stay steady from day to day.
- That followed games behave like the most wishlisted ones. Someone who follows small games close to release would see
  more.
- What sort number 20 means. Steam does not name it, and the proposal does not use it.
- "Names many players would know" is my judgement from titles, not a measurement.
- The request count, download size and cache ages in the plan.
- The real calendar is served by a private call of the signed-in site.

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
