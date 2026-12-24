# QoL Suggestions

Non-critical improvements noticed during work, kept here so they are not forgotten.

The operator marks each one. Accepted entries move to `Docs/Tasks/QoL.md` as boxes and leave
this file; rejected entries are deleted. Newest at the bottom.

Each entry is its own short block, so it reads cleanly when word-wrapped:

```
### N. Short name

Suggestion: one or two sentences.
Area: where it lives.

- [ ] Accept
- [ ] Reject

Comment (optional):
```

### 1. Explain build selection and package readiness

Suggestion: show a compact reason beside optional builds (shared input changed, platform-only change, or unchanged)
and distinguish compiled payload, assembled package and installed-check status. Link the existing provenance
receipts rather than making a second readiness database. This would make selective builds easier to trust and
avoid confusing a successful compilation with a tested installer.
Area: Build Foundry summary and existing artifact receipts.

- [ ] Accept
- [ ] Reject

### 2. Separate actionable build failures from infrastructure notices

Suggestion: group cache-save/network/visibility notices separately from compiler, dependency and smoke failures,
while keeping the original logs reachable. Offer the existing exact-run recovery command when dispatch visibility
is uncertain so agents do not accidentally queue a duplicate build.
Area: Build Foundry result presentation; reuse the existing dispatch identity owner.

- [ ] Accept
- [ ] Reject

### 3. Say why a Settings Undo or Redo did nothing

Suggestion: when Ctrl+Z or Ctrl+Y is refused (the settings were changed again since, an Arrange draft is unapplied,
Guided Setup is open) the dialog only logs it, so the key seems to do nothing. Show one short line at the dialog for a
few seconds saying why, in the Settings style.
Area: `ui/settings_undo.py` (`SettingsUndo._step`'s three refusals).

- [ ] Accept
- [ ] Reject

Comment (optional):

### 4. Steam: what the public Store request already says

Suggestion: Games You Follow could say "Out in 12 days", "35 % off until 3 January" and the review score; Abandonment
Issues how many people play the game right now; Achievement Pulse how rare each achievement is. All of it is public:
game numbers only, no key and no account (tried 24 Dec). Dates, discounts and reviews come from
`IStoreBrowseService/GetItems`, which we already ask for artwork (`include_release`, `include_reviews`,
`include_basic_info`); it is not in Valve's documentation. Players now and rarity are documented (`ISteamUserStats`).
Prices need a two-letter country. Area: `core/steam/assets.py`, the three cards.

- [ ] Accept
- [ ] Reject

Comment (optional):

### 5. Steam: what the linked key and account already give

Suggestion: Friend Pulse could say when an offline friend was last seen and since when they are a friend: both are in
answers we already fetch and drop (`lastlogoff`, `friend_since`). Hours of the last two weeks per game
(`playtime_2weeks`) could be a small card of its own, with level and badges (`IPlayerService/GetSteamLevel`,
`GetBadges`). From Valve's documentation, not yet tried on an account. Area: `core/steam/friend_pulse.py`, a possible
fifth card.

- [ ] Accept
- [ ] Reject

Comment (optional):

### 6. Presets by picture, and in the order one likes

Suggestion: The preset slider shows names only. A row of small pictures (the layout slots' previews show how) would say
what each is, and dragging them would replace the reindex in Preset Repair. Area: `ui/tabs/media/preset_slider.py`, the
menu's Select Preset.

- [ ] Accept
- [ ] Reject

Comment (optional):

### 7. Right-click a card, open its settings

Suggestion: The menu's Settings always opens at the start. The way to one page exists (`settings_target_requested`);
only Abandonment Issues uses it. Area: `rendering/quick/context_menu.py`, `engine/display_manager.py`.

- [ ] Accept
- [ ] Reject

Comment (optional):

### 8. Find a setting

Suggestion: Settings has well over a hundred pages and folders, up to four deep, and no search. One box at the top that
jumps to the control and marks it. Area: `ui/settings_dialog.py`; every control's label is already known
(`visualizer_mode_settings.py`, the widgets' specs).

- [ ] Accept
- [ ] Reject

Comment (optional):

### 9. One look for on and off

Suggestion: Most switches are round dots that look like a choice of one; Variable Rate Shading is a real switch. And
pages such as Clocks open with every folder shut: the first one could stand open. Area: `ui/settings_theme_spec.py`, the
buckets' start state.

- [ ] Accept
- [ ] Reject

Comment (optional):

### 10. A beat map per song, in our own player

Suggestion: The one pass that measures a song could also note its beats, bars and parts. The Visualizers would then meet
every beat, even where it can hardly be heard (Same Sea). It is one fixed map per song and nothing that follows the
music. Area: `native/audio/src/measure.cpp`, after the player's own process (SMP step 5).

- [ ] Accept
- [ ] Reject

Comment (optional):
