# Steam Friend Pulse — Current Product Contract

Stable widget id `friend_pulse`. A visible, default-off Steam-family card that answers at a glance which Steam friends
are online, what they play and who else is in the roster. It is not a Steam social or chat client, an activity history
or a second Steam provider. What Steam evidence may mean is in [Steam Source Contracts](Steam_Source_Contracts.md);
ordinary card behaviour (scaling, stacking, theme, lifecycle) in the [widget guide](../Guides/10_WIDGET_GUIDELINES.md);
child editing in [CUSTOM Child Geometry](../Guides/Custom_Child_Geometry.md).

## Card

- **Views** over one retained row model and accepted snapshot: **Avatar Grid** (default, centred, incomplete last row
  centred) and **Activity Rows**. Both are virtualized viewports with every accepted friend scroll-reachable; the source
  count never owns the card height.
- **Order:** all online friends first (pinned ones keep priority inside what privacy permits), offline friends fill the
  remaining slots. Playing or change state orders within online and never filters online-idle friends.
- **Capacity:** default eight visible, one to twenty-four, configuration owned. Capacity and authored width own the
  baseline; a `CUSTOM` horizontal `content_extent` may admit more readable columns up to the 24-friend ceiling without
  mutating `visible_row_capacity`.
- **Text:** grid names are optional (size 8 to 18 px), ALL CAPS, bold, two lines, centred. Names and the presence/game
  line shrink to fit (`Text.Fit`; a word breaks inside itself only when wider than the line) and elide only below their
  floor: 6 pt, or 5.5 pt for the one-line-tall grid name box, where realistic 21-letter ALL-CAPS tags need it. The grid
  presence line is limited only by its box (a two-line cap truncated game names that fit on three)
  (`tests/test_qtquick_friend_pulse_presentation.py::test_long_game_and_friend_names_shrink_to_fit_instead_of_truncating`).
- Rows show permitted identity, presence and game, offline avatar desaturation and hard clipping; there is no
  lower-right presence dot. A default-on themed **Show Friends Online Count** renders `X FRIEND(S) ONLINE` top right
  from the owned snapshot, with no source work.
- Each visible row, surface and avatar has a light static contact shadow from the global card-shadow direction and theme
  colour (gated by card-shadow enablement); names use the signed text-shadow offsets. No blur, animation or effect
  layer.
- Actions keep their semantic colour at rest and the bright-white hover cue on the exact target (avatar border/name for
  the friend, game text for the game). Pinned state is persistent state, not hover. Hover does no source or avatar work.

Do not claim joinability, shared ownership, party availability, session start or duration: the admitted sources do not
say so.

## Snapshot states

- Success with an empty roster: an honest **No friends**.
- Private friend list: **Private / unavailable**, never "0 friends".
- Missing credentials or profile: the Steam connection/setup state.
- Rate-limited or network failure with a usable cache: the last-good roster stays indefinitely, marked cached/stale.
- Failure with no cache: an explicit unavailable state. A missing friend or game field is omitted, never invented.

A **change glow** (brief, theme coloured, non-interactive) is shown only for a transition proven between two coherent
accepted snapshots (newly playing, game A to B). The first snapshot and stale, error or private transitions never make
one. Only the previous identity-to-game mapping is kept; there is no social-activity history.

## Privacy

The Steam family `privacy_mode` is the only authority. Changing it reprojects accepted state and forces no refresh.

| Mode | Shows |
| --- | --- |
| Strict | no names, no avatars, no individual profile or chat actions; game-group rows ("2 friends playing X") may open the public Store page |
| Balanced | names and game activity, no avatars; the game label may request the Store action |
| Rich | names, game, avatars for the current bounded viewport only; a visible avatar may open chat or profile |

Actions and identity:

- Validated Steam IDs live only in the account-private cache and the runtime owner, which maps them to opaque
  fingerprints and clears the map on last lease, retirement or failure. Snapshots and QML roles carry no ID or URL; QML
  emits a semantic signal and a row index, and Python revalidates the row and map before acting.
- Hover reveals a pin affordance; any number of friends may be pinned, stored as fingerprints in
  `friend_pulse_pins.json`. That file sits in the profile-private Steam cache directory but is **user state, not
  cache**: Widgets → General → Steam cache clearing keeps it (and removes snapshots and art).
- One retained popup per card (never one per delegate, never the global menu) offers only truthful actions: View
  Profile, Start Chat, Copy Steam ID, View Game in Store when an AppID exists.
- **No Join Game:** PlayerSummaries proves an AppID, not a joinable lobby, server or connect token. **No unread or
  FriendMessages:** that experiment was abandoned (it would need a second Steam session and QR auth) and no unread
  source, message rows or backoff traffic exists.
- Dashboard and diagnostic runs try `steam://friends/message/<id>` or `steam://store/<appid>`, falling back to the HTTPS
  profile or Store page when Qt rejects the protocol. Screensaver runs send only the HTTPS route through the secure
  helper and request the ordinary saver exit once after handoff; if the helper cannot accept it, nothing happens.
- Logs may carry counts, source status, batch counts, cache age, revision and lifecycle generation, never the API key,
  Steam IDs, action URLs or a friend payload dump. Failure logs distinguish private, rate-limited, network and invalid.

## Source and runtime

- Sources are `FRIEND_LIST` and `PLAYER_SUMMARIES`; no other source to decorate the card.
- One owner per runtime generation, shared by every display, on the canonical `steam.refresh_minutes` cadence, at least
  every four hours (no local interval or second provider), through the family's request coordinator, backoff and source
  locks. Cache first; summaries are batched, never one request per friend. No QML timer, card timer, polling thread or
  presentation HTTP.
- A coherent successful cache has no age expiry: freshness only decides refresh and the cached/stale mark.
- Avatars are optional enrichment: Rich only, the current viewport only, bounded cache and request ownership through the
  existing image seam, fenced by generation. A failed avatar does not reject its row. No prefetch.
- Admitted only when `widgets.family_activation.steam`, `widgets.steam.enabled`, `widgets.friend_pulse.enabled` and at
  least one presentation consumer all hold. With no consumer: no refresh, hydration, worker or subscription; comparison
  state is discarded, the last-good cache kept, stale completion fenced. Shared Steam infrastructure other cards use
  stays. Opening Settings starts nothing.
- An unchanged accepted snapshot rebuilds no rows and does no avatar work; existing model roles are mutated. Reject
  any change that adds frame-rate work or a measurable Visualizer tail.

## Edit roles and Settings

Shared `ordinary_uniform` scale plus both `content_extent` axes. Six roles: singleton Header, Online Count and
Separator, plus one shared record each for Friend Frames (size only, family positioned), Avatars and Usernames (one
shared offset), never per friend. Selected-Edit collision ignores only the frame-to-avatar/username containment pairs;
snapping and collision with unrelated roles stay. The roles stay stable while names, roster or viewport change: the Edit
delegate reads `baseAuthoredWidth`/`baseAuthoredHeight` on the retained root instead of publishing a new role list. A
repeated target represents the first painted item. The baseline comes from `FriendPulsePresentationModel` and its
capacity, not the old scaffold size.

Own Settings (Steam's page, `FRIEND_PULSE` in `core/settings/widget_settings.py`): Enabled, Position and Monitor,
ordinary font/layout, View, visible friend slots, Show Names under Avatars, Name Font Size. No refresh, privacy,
fallback, cache, batching or diagnostic controls of its own; a new collapsible bucket id goes into the canonical
UI-state defaults.

The family stays removable without touching Achievement Pulse or Abandonment Issues logic.
