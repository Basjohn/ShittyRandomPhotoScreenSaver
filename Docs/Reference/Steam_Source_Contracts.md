# Steam Source Contracts

This document is the current supported-source, authentication, privacy and failure-semantics contract for the Steam
widget family. Achievement Pulse, Abandonment Issues, Friend Pulse and Games You Follow are ordinary registered,
default-off cards. Product presentation details remain in their family owners; this file owns what Steam evidence may
mean and which endpoint families are admitted. It is **not** a feasibility backlog.

## Rules

- Achievement Pulse, Abandonment Issues, Friend Pulse, and Steam Settings are visible without a development flag.
  Games You Follow uses the persisted `steam_progress` identity.
- User Steam API keys/profile identifiers are credentials, not settings.
- Credential persistence accepts Windows DPAPI or Linux AES-GCM backed by the user's Secret Service
  keyring, only on the matching platform. Linux never persists or accepts plaintext credential blobs.
  A missing, locked, cancelled or malformed keyring fails closed. The application never unlocks a
  collection/item or executes a Secret Service prompt. Key transfer requires an encrypted session;
  finite deadlines bound bus authentication, Hello and credential calls. Decrypt never creates a key.
  Steam's Linux AES-GCM authenticated purpose is distinct from Gmail IMAP/OAuth; a foreign-purpose blob
  fails before parsing. GUI presence/status never probes D-Bus or claims a usable keyring from a file's
  presence. Explicit input validation may admit a worker connection test/save; safe persistence determines
  actual keyring usability and surfaces failure without replacing credentials.
- Publisher-key endpoints are excluded from client runtime, even if they would solve a product problem.
- Unknown/private/unavailable data is a first-class state. Do not infer dates, ownership, friends, or progress from
  absence.
- No authenticated Store scraping, cookies, browser automation, Steam Guard handling, or Steam password handling.
- Public app-news is allowed as app-specific source material, not as a personalized whole-library feed.
- Persistent Steam caches are last-good evidence, not expiring leases. Freshness windows decide whether refresh is due
  and whether presentation is marked cached/stale; they do **not** make a successful cache unusable.
  Failed/private/invalid refreshes never overwrite or freshen last-good cache.

## Authentication Model

- `Connect ID` uses Steam OpenID as the browser identity-linking step. It establishes the user's SteamID64, but it does
  not by itself grant access to player-data endpoints.
- `Connect API KEY` opens Steam's Web API key form and captures the user's key through an explicit user-clicked paste
  action. Steam's form is website-shaped and may ask for a domain label; `localhost` is the intended SRPSS guidance for
  a local desktop app unless fresh validation proves Steam rejects it.
- The player-data sources in this document require both a user Web API key and linked SteamID64 before runtime account
  data is considered available.
- OAuth exists in Steamworks for some partner-site and partner-application flows, but it is not the baseline contract
  for the current Steam widget family unless Valve documents the exact needed scope for a later endpoint.
- Publisher Web API keys remain excluded from client runtime.

## Source Matrix

| Capability | Source | Status | Usable fields | Privacy / failure behavior | Card impact |
|---|---|---|---|---|---|
| Recently played games | `IPlayerService/GetRecentlyPlayedGames/v1` | Implemented bounded source | app id, recent playtime, ordered recent app list | Requires user key and profile id; response depends on account visibility and Steam behavior | Achievement Pulse uses this as the bounded candidate source for dynamic recent selection |
| Owned library | `IPlayerService/GetOwnedGames/v1` | Implemented when visibility permits | app id, title/icon when appinfo is included, playtime forever, `rtime_last_played` when returned | Returns owned games only when owned-game details are visible to caller. Valve's method page does not promise the response field list, so runtime validation remains required | Library index and Abandonment candidate foundation; cannot fabricate missing apps or dates |
| Per-app achievements | `ISteamUserStats/GetPlayerAchievements/v1` + `GetSchemaForGame/v2` | Implemented bounded per-app source | achievement list, unlock state/time, schema totals/names, achieved/unachieved icon URLs when supplied | Requires user key, profile id, app id; per-app availability and icon fields may vary | Achievement Pulse uses schema display names/icons; Abandonment ranking reuses bounded cache hints, then its worker may fetch exactly the committed selected app for enabled count/latest-unlock shelves |
| Friends | `ISteamUser/GetFriendList/v1` + `GetPlayerSummaries/v2` | Implemented when visibility permits | relationship list, persona/avatar/current game summary | Private friends list returns unauthorized; unavailable must not become “everyone offline” | Friend Pulse uses this through cache-first, privacy-aware projection |
| Followed games | `IStoreService/GetGamesFollowed/v1` | **Implemented linked follow-set source** | followed AppIDs for linked SteamID64 | The linked SteamID64 alone is sent, never the Web API key (`backend.build_endpoint`); an authentication failure retains last-good state and never triggers a second auth model | Games You Follow follow-set authority; never substitute owned/recent/wishlist semantics |
| App news | `ISteamNews/GetNewsForApp/v2` | Implemented bounded per-app source; not personalized | app id, stable item id, title/body, date, feed metadata, tags, URL | Public app-specific endpoint; not personalized and not library-wide. Publisher-only `GetNewsForAppAuthed` remains excluded | Games You Follow uses bounded requests for actual followed AppIDs |
| Artwork paths of newer apps | `IStoreBrowseService/GetItems/v1` | Implemented bounded lookup (`core/steam/assets.py`) | hashed Store artwork file names | Public, app ids only: no key, no SteamID. A failure leaves the picture out | Artwork of every Steam card when the older address has none |
| Name and header picture of one app | Store `api/appdetails` | Implemented bounded lookup (`core/steam/followed_app_metadata.py`) | name, header picture (the Store's `?t=` stamp is accepted and dropped) | Public, one app id: no key, no SteamID. A failure leaves the text or picture out | Games You Follow, for followed apps outside the library |
| General per-game last played | `IPlayerService/GetOwnedGames/v1` `rtime_last_played` | Implemented when the field is returned | Unix timestamp plus explicit verified/unknown provenance | A redacted controlled-account probe found the field on every returned owned row and a positive timestamp on every played row. Missing, zero, non-numeric, or future values remain unknown; account privacy/unavailability is not “never played” | Abandonment Issues may make smart age claims only for individually verified rows |
| Single-game playtime | `IPlayerService/GetSingleGamePlaytime/v1` | Unavailable | app playtime only for associated app key | Requires Web API key associated with that app | Not a general client feature |
| Publisher app ownership / authed news | publisher-only endpoints | Excluded | none | Requires publisher key and secure server, never direct clients | Must not be called or exposed as fallback |

## Source meaning by card

Presentation, cadence and limits belong to each card's product page. What Steam evidence may mean:

- **Achievement Pulse:** Steam has per-app achievement records, not an account-wide unlock feed. The recent-play list is
  a bounded candidate set of up to five apps, ranked by known positive unlock time, recent-play order behind them when
  evidence is missing or zero. Custom selection persists by app id, not title. A refresh may fetch at most five
  candidate achievement records and then the schema of the selected app only. A missing schema label falls back to the
  achievement row without exposing internal ids when a user-facing name exists. Icons come only from HTTPS URLs on the
  validated Steam asset allowlist; a missing or failed icon removes the flair and nothing else. The Steam freshness
  preference (5-minute minimum, 6-minute default) gates bounded startup refresh and authorizes no polling loop.
- **Friend Pulse** ([product page](Steam_Friend_Pulse.md)): the 10-minute source window is **freshness only**; a
  coherent last-good cache stays usable indefinitely as cached/stale data and a failed refresh neither clears nor
  overwrites it. Private or unavailable is never shown as an offline roster.
- **Abandonment Issues:** candidates are owned, titled, above the accidental-launch floor, with an individually verified
  `rtime_last_played` older than the inactivity threshold, outside the bounded recent list and not in Never Show.
  Missing, zero, malformed or future timestamps are excluded, never estimated; a pinned game of unknown provenance shows
  an honest unavailable state. Ranking prefers 15-119 minutes of play and at least 26 weeks idle; a local Achievement
  Pulse snapshot may rank but never claims a game is finished. While choosing, achievement evidence is cache only (at
  most 12 exact cache paths, no directory enumeration or library sweep). After the choice is committed the same IO
  worker may fetch that one app's `GetPlayerAchievements` record (24-hour freshness, Achievement Pulse's cache key,
  source lock and backoff), which cannot rerank. A zero-unlock claim needs a successful exact snapshot; private, failed
  or missing evidence removes those shelves, and no date is drawn without verified evidence.
  `widgets.steam.refresh_minutes` is the only cadence for automatic game changes; selection reads cache only.
  `--noupdates` keeps automatic evidence and artwork hydration cache only. Profile-private selection, cooldowns and draw
  state are shared across displays.
- **Games You Follow** ([product page](Steam_Games_You_Follow.md)): followed AppIDs come from
  `IStoreService/GetGamesFollowed/v1` with the linked SteamID64 and no Web API key, never inferred from owned, recent or
  wishlist data. `GetNewsForApp/v2` is per app, not Steam's personalized feed; no parity or language guarantee is
  claimed. Article clicks use the validated source URL, including Steam's `/news/externalpost/` redirects for syndicated
  sources; arbitrary publisher URLs are not admitted, and the game's news index is only the fallback for a story without
  one.

Publisher `NEWS_AUTHED` endpoints remain excluded; no QR or Steam Guard auth, second Steam session, Store scraping,
cookies, browser automation or implicit semantic substitution is an allowed fallback.

## Owners

- `core/steam/backend.py`: endpoint metadata, source status, redaction, exclusion, fixture-safe transport.
- `core/steam/models.py`: frozen result, source and view types.
- `core/steam/cache.py`: versioned atomic cache envelopes; success records have no TTL deletion.
- `core/steam/request_policy.py`, `profile_state.py`, `assets.py`: coalescing, stale-generation drops, bounded backoff,
  account-private policy state, validated asset cache. A successful response freshens its source record even when
  byte-equivalent, immediate followers reuse it, and unchanged models do not repaint.
- `core/steam/achievement_pulse*.py`, `core/steam/abandonment_issues.py` and their runtime services, and
  `rendering/quick/widgets/`: the cards.

Tests inject fake openers and fixtures; no live Steam requests in the suite.

## Primary Source Links

- `IPlayerService`: https://partner.steamgames.com/doc/webapi/IPlayerService
- `ISteamUserStats`: https://partner.steamgames.com/doc/webapi/ISteamUserStats
- Steam Achievements: https://partner.steamgames.com/doc/features/achievements
- `ISteamUser`: https://partner.steamgames.com/doc/webapi/ISteamUser
- `ISteamNews`: https://partner.steamgames.com/doc/webapi/ISteamNews
- `IStoreService/GetGamesFollowed` protocol/API inventory:
  https://github.com/SteamTracking/SteamTracking/blob/master/API/IStoreService.json
- Steam Library Assets: https://partner.steamgames.com/doc/store/assets/libraryassets
