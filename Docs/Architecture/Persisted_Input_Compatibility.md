# Persisted-Input Compatibility Bridges

## What this is

SRPSS accepts real old user data — profiles, presets, themes, layouts,
credentials — that predates the current schema. A small set of
**input-boundary bridges** migrate that old shape, once, into the current
canonical owner. They are isolated at the input seam, cost ~nothing at runtime,
and are **correct**: the healthiest state of this codebase is with them intact.

They are **not** legacy cruft, and there is **no cleanup backlog** behind them.
This document exists so that an agent working near a `*_input_compat.py` seam or
a `_migrate_*` function recognizes it as user-data protection *before* "tidying"
it away. Genuinely caller-dead residue is deleted outright during ordinary work
(with its test cascade in the same commit) — it is never parked in a register,
and reading or cross-linking this file is not permission to start removing a
bridge.

## The invariant every bridge holds

- **One-way.** The old shape is accepted only at the input boundary; current
  runtime / default / UI / export always uses the canonical owner and never
  writes the retired form.
- **Idempotent.** First load may transform old state; a second load must not
  re-run, drift, duplicate or re-emit the retired shape.
- **Horizon-gated.** A bridge is removed only after the operator explicitly
  declares its support horizon closed — never as a side effect of encountering
  the code. Premature removal is a data-loss / silent-resurrection /
  credential-exposure event, not hygiene.

## Current bridges and the shortcut that turns each into a disaster

The blocked shortcut is spelled out so it can be refused on sight; none proceeds
without the safe path below.

- **Serial-backed display keys** (`rendering/custom_layout_contract.py`). Qt can change an EDID manufacturer
  label for the same serial/model/name. Read old layout buckets and Clock overrides through this identity authority;
  merge independent face/widget entries and migrate keys on explicit saves. Runtime and Settings Arrange use the
  same matching/merge rule. *Blocked:* treating the changed label as a new monitor, discarding old geometry, or
  guessing a match by monitor index. Serial-less keys still require exact identity/geometry facts.
- **Numeric widget routes** (`core/settings/monitor_routes.py`). Settings binds old numbered assignments once to
  physical identity before runtime admission; a unique saved CUSTOM home can identify an already absent screen.
  Current binding metadata travels with geometry imports and layout slots. *Blocked:* rebinding unchanged routes
  from the current screen enumeration after a power-off, or interpreting absent identity as ALL. Without a saved
  physical identity or unique CUSTOM home, first migration can only use the currently enumerated numbered display.
- **Numeric saver selection** (`core/settings/display_selection.py`). GUI-thread Settings capture binds selected numbers
  to the same canonical physical signatures in `display.monitor_bindings`. Missing first-migration numbers are persisted
  unresolved until explicit reassignment; capture waits for a GUI application rather than using a headless topology.
  *Blocked:* repairing a valid absent selection to ALL, rebinding on unrelated Settings saves, or treating intentionally
  zero selected displays as failed window construction. Current imports/export carry binding metadata with selection.
- **Wallpaper resampling choice** (`core/settings/resample_filter_input_compat.py`). Profile/SST input promotes the
  retired `display.use_lanczos` boolean to `display.resample_filter` before defaults merge, then removes the old leaf.
  Explicit current choices win. Runtime/UI/export use only the enum. *Blocked:* default-merging first and losing an
  authored Lanczos selection, or keeping the old checkbox as a second quality authority.
- **3D Detail tier** (`core/settings/scene3d_detail_input_compat.py`). Profile/SST input promotes the retired
  `transitions.detail_3d` (High / Balanced / Performance on the old Transitions Setup page) to the 3D Transitions family
  tier `scene3d.transitions_detail` before defaults merge, then removes the old leaf: Balanced and Performance (a
  choice someone made) carry over; High (the old default) and anything else follow General. An explicit current family
  tier wins. *Blocked:* default-merging first and losing a Balanced/Performance choice, or reading the old leaf as a
  second tier authority.
- **Extruded Spectrum view units (no bridge, recorded).** On 2026-10-03 the Turn/Tilt settings became a full circle
  (`turn` -1..1 = +-180 degrees) and level-to-straight-down (`tilt` 0..1 = 0..90 degrees); curated presets were
  rescaled (tilt x40/90, turn x40/180). Stored values were not migrated: the mode was then dormant by default and only
  the operator had saved views, which now show steeper/wider angles until re-orbited.
- **Surface Material baseline default (no bridge, recorded).** On 2026-11-06 the default of
  `widgets.global.surface_material` changed from `normal` to `theme` (follow the active Widget Theme's material).
  The feature had not shipped, but page saves write the whole `global` section, so a stored `normal` cannot be told
  apart from a choice: it stays an explicit Normal override; `theme` and an absent value follow the theme. A profile
  saved with the old default needs one switch to Theme (Card_Surface_Materials.md section 4).
- **Widget Opacity baseline (bridge, 21 Nov 2026).** `widgets.global.widget_opacity_adjust` is now an offset from
  `surface_opacity.WIDGET_OPACITY_BASE` (0 draws the base); it was measured from the authored density. A
  `widgets.global` without `opacity_base_version` holds an old-meaning value: before defaults merge
  (`SettingsManager._migrate_widget_opacity_base_before_defaults`, and the SST widgets section in `sst_io.py`) the value
  becomes stored minus the base (so its drawn look is unchanged) and the marker is written; every later write keeps it.
  Decision (lead, 21 Nov): a stored 0.0 (within float tolerance) is the old default, not a choice, because a Settings
  save writes every value; it migrates to the new default (offset 0, drawing the base) so the operator's intent, the new
  look for everyone at default, reaches nearly every profile. The cost: a user who deliberately chose exactly 0.0 gets
  the clearer look. An absent value draws the base. Stored values above 1 - |base| clamp at +1. *Blocked:* dropping the
  marker from the page save (the next load would shift the value again), or default-merging before the bridge. Tests:
  `tests/test_widget_opacity_base.py`.
- **The Steam switch governs all four cards (bridge, 24 Dec 2026).** `widgets.steam.enabled` governed Friend Pulse
  alone; Games You Follow, Achievement Pulse and Abandonment Issues were shown whatever it said. A `widgets` root whose
  `steam` section lacks `switch_version` is brought in line once (`core/settings/steam_switch_input_compat.py`, called
  by `SettingsManager._migrate_steam_switch_before_defaults` and, for an SST, by `sst_io.normalize_sst_snapshot` before
  a category is chosen): where one of the three is on and the switch is off, the switch goes on. Friend Pulse, if its
  own switch was on and the shared one hid it, goes off by its own, so nothing appears unasked. Each stored layout slot
  holds both kinds of switch and gets the same. A settings file may hold a part of a profile: the cards of now are
  touched only where the file states `widgets.steam.enabled`, so a part leaves the importing profile's own "off" alone;
  its slots are brought in line all the same. The log says what was switched, Friend Pulse by name. The marker is
  written then and by every page save. An older build beside this one that saves its Steam page writes the section
  without it, so the next load here does the step again: the cards that build showed stay, a switch left "off" with one
  of the three on goes back on, and Friend Pulse goes off. A layout that build saves keeps the marker and is not brought
  in line: with the switch off in it, loading it here shows no Steam card. *Blocked:* dropping the marker from the page
  save (the next load would undo the user's "off"). Whether a card is on is
  `capability_activation.is_widget_switched_on`, for every reader. Tests: `tests/test_steam_switch.py`.
- **Eight widget settings nothing read are dropped (28 Dec 2026).** `clock.shared_tick`, `system_stats.metric_capacity`
  and `.preferred_height`, `friend_pulse.preferred_height`, and both `preferred_*` of `achievement_pulse` and
  `abandonment_issues` (`core/settings/retired_widget_leaves.py`, called by
  `SettingsManager._drop_retired_widget_leaves` and, for an SST, by `sst_io.normalize_sst_snapshot`), from the cards of
  now and from every stored layout. No value is carried over: none ever reached a card. An older build beside this one
  writes its defaults back, and the next load here drops them again. *Blocked:* dropping them from the cards alone (a
  stored layout would put them back in the middle of a session, and closing Settings would rebuild the displays for a
  setting nobody reads). Since the Clock's spec the same step drops `weather.detail_icon_size`, and of `clock2` and
  `clock3` the look they were never drawn with (`color`, `display_mode`, `font_family`, `font_size`, `format`,
  `show_numerals`, `show_seconds`, `show_timezone`: the first clock's count). Their `position`, `margin` and `monitor`
  stay: they are where the card stands. A layout of the first format resets the faces of every clock it holds, which it
  told by `display_mode` before. Since Reddit's spec it drops of `reddit2` its whole look (`font_family`, `font_size`,
  `color`, `bg_*`, `border_*`, `show_background`, `show_refresh_spiral`, `show_separators`) and `provider`: Reddit 1's
  count, as the page always said, and no page ever offered others. Whoever had changed Reddit 1's colours sees them on
  Reddit 2 from then on. A stored `reddit2.enabled` stays as it is and counts alone; where the page of then stored it as
  off together with Reddit 1, it stays off until the user ticks it. Since the Feeds' spec it drops `refresh_minutes` of
  each Feed card: they refresh together, by `feeds.refresh_minutes`, and no version of the cards' own number counted
  since that one is there. Since Gmail's it drops `gmail.min_width` and `gmail.sender_column_width`, the names before
  `width` and `sender_subject_ratio`: its page alone still looked at them, and never got to, because the defaults had
  filled the present ones in. `gmail.account_slot` is written as a number since then. A stored text stays as it is until
  the user changes the box, and names the same account, from 0 to 99; the box itself offers 0 to 9. Tests:
  `tests/test_retired_widget_leaves.py`.
- **What only a hand edit can store in the Media card's settings reads as on the page (28 Dec 2026).** An opacity
  beyond 100 % reads 100 %, a fraction where a whole number belongs is rounded (19.6 draws 20), and what is no value of
  its kind (a colour as a word, a tick that is neither, a player or a place of the icon that no page offers) gives the
  default, on the page and on the card alike.
- **The Media bar's surface has one key (28 Dec 2026).** `widgets.media.controls_surface_material` counted wherever
  `widgets.global.media_controls_surface_mode` was absent, so it was migrated at every read. The present key has its
  default now, and the same step says the older choice in it first (`_bar_surface_moved`), only where the present key is
  absent and the older one names a surface (`flat` is Normal); then the older leaf goes. "Inherit" is what the default
  says and is not written, so a file that holds only that leaves the user's choice alone. A layout never carried the
  leaf: one written into it by hand is dropped, not moved. *Blocked:* the default alone (it would hide the older choice
  and change what the user sees), and reading the older leaf again beside it. Tests: the same file.
- **Two themes become one (bridge, 22 Dec 2026, `[~]`).** `ui.settings_theme_selection`, `ui.theme_favourites` and the
  `widget_theme` root (`selected_id`, `keep_synced`, `custom`) are replaced by the `appearance` root. A profile that has
  an older key (`core/settings/older_theme_input_compat.py`) and no `appearance` root is converted once, in the
  `SettingsManager` constructor before defaults merge (`ui/appearance_conversion.py`; an older snapshot at import,
  `ui/appearance_transport.py`). `appearance.conversion` names the backup folder beside the profile
  (`backups/themes-<hash>`) and is what a second launch sees; `new` marks a profile that had nothing to convert. While
  it is empty the conversion was held (a file that would not open, no shipped documents, a failed write): the older look
  is drawn from memory, the Themes page says why and the next launch tries again. A theme or favourite with no file here
  keeps its older ID in `appearance.selected_id` or `favourites` and is taken up when its file, or a document made of
  it, is here. Reset and a replacing import keep the older keys while anything of the choice waits. The theme files
  themselves are converted whenever they appear, in any root a build on the computer uses; `state/older_themes.json` in
  the data root says which were (`ui/appearance_older_files.py`), so a start with nothing new opens none.
  `themes/shipped-older-themes.txt` tells SRPSS's own files from the user's. A theme chosen in an older version after
  the conversion is not taken over. The older keys and the `.srtheme`/`.srwtheme` files are read, never changed. Since
  24 Dec 2026 SRPSS ships no older file, and no install writes over the ones an earlier version left. So an
  upgrade reads each half of the older pair by whose file it is: a file SRPSS shipped and nobody changed becomes the
  theme of that name as it ships today, and so does a half whose file is not here; a file of the user's own, an edited
  shipped one included, and one whose theme ships no more keep their look. Favourites and an imported older snapshot
  follow the same rule (`_Conversion._as_today`, `ui/appearance_conversion.py`).
  *Blocked:* removing the older keys, `ui/appearance_older_themes.py` or `shipped-older-themes.txt` before a
  release has carried the conversion; clearing the older files in an installer (they can be the user's own); converting
  anywhere but at load or import; writing `appearance` before the backup and the documents were read back. Bar:
  `tests/test_appearance_conversion.py`.
- **Settings theme material tag (bridge, 8 Nov 2026).** A curated Settings theme's file name ends with its
  material tag, and the pack moved 41 pairs to Frosted, Mica or Smoked, renaming their files
  (`... [Glass].srtheme` -> `... [Mica].srtheme`).
  An older `ui.settings_theme_selection` or favourite of the old name resolves to the one theme with the same untagged
  stem (`OlderThemes.settings_by_id`, `ui/appearance_older_themes.py`): only a tagged name, only to exactly one match.
  The same goes for the Widget file of a Settings file whose partner an update replaced (`OlderThemes.renamed_widget`).
  Anything else counts as gone. The ID of an Appearance Theme names no material, so it needs no bridge.
  *Retire when:* the conversion above is.
- **Theme pair material (no bridge, recorded; AC-17, 7 Nov 2026).** The older Widget themes carry their Settings theme's
  backdrop material as `surface_material`. Not rewritten, by design: a stored Custom snapshot (`widget_theme.custom`) or
  an exported file from before 7 Nov names no material and stays Normal through the conversion (it is user-owned;
  picking the theme again, or Style Overrides, gives the material). *Blocked:* a runtime fallback that reads the
  Settings half's `backdrop.mode` to "repair" either case: that is a second resolver; `card.material` stays the one
  owner.
- **QSettings → JSON profile** (`core/settings/settings_manager.py`: `_run_initial_migration` /
  `_migrate_from_qsettings`). Fires whenever the profile has no settings file (neither the `settings_v3` set nor the
  older `settings_v2.json`), including after Reset. *Blocked:* removing the bridge while the installer still clears the
  QSettings tree (or vice versa); making Reset delete only the JSON; treating the migration `except → clear()` as
  harmless. Any of these lets a retired QSettings tree become authority again. The migration must **fail loud**, not
  silently clear to defaults. Do not replace it with a second settings backend.
- **Gmail plaintext OAuth token** (`core/gmail/gmail_bootstrap.py` reads/converts/
  deletes legacy `gmail_credentials.json`).
  *Blocked:* removing read/convert/delete while any supported release could have
  written the plaintext token — it would sit in cleartext forever. Never add a
  plaintext *read* fallback; encrypted-credential failure stays explicit. Token
  writes accept only the current platform's protected format (`dpapi::` on
  Windows, `sskey::` on Linux), matching Steam. Legacy JSON migration encrypts
  before replacing the token; failure preserves the migration source.
- **Windows legacy `plain::` credential reads** (`core/windows/dpapi.py`).
  Windows retains its existing read compatibility; Linux generally rejects `plain::`
  protected-file payloads and uses an AES-GCM key held in Secret Service, with
  an encrypted D-Bus session required before key transfer. Unsupported platforms
  refuse protection. *Blocked:* weakening Windows encrypted writes or either
  platform's Steam/Gmail protected-format admission to simplify dev/test.
  Storage-format changes require the Gmail and Steam caller fixtures together.
- **Linux legacy `plain::` Gmail IMAP credentials** (`core/gmail/imap_credentials.py`).
  The worker bootstrap adopts the historical IMAP JSON payload only at this explicit boundary,
  under the same per-file lock used by saves and deletion. An available unlocked keyring permits
  atomic replacement with purpose-bound `sskey::` encryption, and the replacement is read back and
  verified. The plaintext file is never deleted because protection is unavailable: while migration
  cannot succeed (locked keyring, no daemon, the bus deadline, a busy lock, missing `cryptography`)
  the file stays untouched, is refused for use (the account reads as disconnected; plaintext is never
  a credential on Linux) and migration is retried at the next load. It is replaced only by a
  successful, verified encrypted write. Lock contention fails closed without touching the file.
  *Blocked:* passing this plaintext through the general decrypt API, using it as a credential,
  deleting it on a transient failure, or stat/compare/replace without the shared writer lock.
  Fixtures cover successful adoption, every unavailable-protection kind keeping the file, retry
  after recovery and preservation of a replaced file.
- **Linux AES-GCM purpose binding** (`core/windows/dpapi.py`, credential callers).
  Steam, Gmail IMAP and Gmail OAuth use distinct stable authenticated purposes. The audited pre-release
  global-AAD `sskey::` shape is deliberately not retried on authentication failure: a universal-AAD
  fallback would reopen cross-file substitution. Such old encrypted Linux files require explicit
  reauthentication; they are not silently treated as plaintext or migrated by guessing their purpose.
  The legacy IMAP plaintext bridge above and legacy OAuth JSON bridge are separate, explicit inputs.
  Windows DPAPI bytes and legacy reads are unchanged. Fixtures exercise all purpose permutations.
- **Old Visualizer persisted schema / preset inputs** (`enabled_modes` → `mode_activation`, v9 schema versioning,
  retired global/technical keys, Bubble gradient direction, Spectrum notch layout, Sphere finish/material keys, old
  snapshot wrappers). Current authority is the mode registry + per-mode settings/preset contracts. Every one of these
  bridges is called, in one order, only by `core/settings/visualizer_migrations.py`, where input is loaded: a stored
  profile at every load (before the defaults merge), an SST import, a preset file and the frozen fixtures; the hot path
  refuses old input (`LegacyVisualizerInput`) instead of migrating it ([Settings
  architecture](Settings_Architecture.md), rule 5). What no step consumes, and the stored keys of a step that refuses
  its data or fails twice, moves to a quarantine in the profile's metadata (the newest five), Settings says so once, and
  the rest of the profile loads. A step that owns no stored key is skipped with the schema left unstamped, so it runs
  again at the next load. Retiring a key is an entry in that owner, never a schema bump. *Blocked:* running a session on
  unmigrated data, or dropping what did not migrate. *Blocked:* calling a bridge from a normaliser, the model or a write
  path again. *Blocked:* using shipped manifests or defaults to overwrite authored preset files; flattening
  sparse/arbitrary authored preset numbering; retaining `enabled_modes` as a second dormancy representation. Widest
  cascade in the repo and touches irreplaceable user data — retire dead last, in the smallest groups, and keep
  **profile-migration** fixtures separate from **authored-preset** fixtures.
- **SST import versions / flat snapshots** (`core/settings/sst_io.py`).
  *Blocked:* deleting forward/newer-version rejection because it "mentions schema
  versions"; weakening Steam-secret stripping (SST is a privacy boundary) to
  simplify import.
- **Settings aliases / structured-root normalization**
  (`input.hard_exit` → `input.interaction_mode`;
  `core/settings/structured_input_compat.py`). Already the correct shape
  (explicit input owner + distinguishing fixtures); low-risk to retire once the
  horizon closes — keep the `set`-rejects-retired-key guard.
- **Settings Theme v5 → v6** (`ui/settings_theme_input_compat.py`).
  *Blocked:* weakening strict v6 validation to tolerate incomplete old themes —
  that silently corrupts a user theme into a defaults blend.
- **Widget Theme v1/v2 → v3 material-state rewrite**
  (`core/settings/widget_theme_input_compat.py`).
  *Blocked:* reintroducing card-material runtime ownership to make old state
  meaningful. The Sep 2026 keys stay stripped and are never mapped onto the
  current `surface_material` values (Docs/Architecture/Card_Surface_Materials.md),
  which are a different design, not "cleanup compatibility."
- **Retired Widget Theme colour roles** (`ui/widget_theme_io.py`, `RETIRED_WIDGET_THEME_COLOR_ROLES`, applied in
  `widget_theme_from_payload`, the one input seam for `.srwtheme` files and the stored Custom
  snapshot `widget_theme.custom`; 12 Nov 2026). `context.menu.arrow` retired when the Context Menu's submenu arrow took
  its label's ink (Card_Surface_Materials.md, "Context Menu submenu arrows"): the role had no reader.
  `system_stats.metric.surface` retired 22 Dec 2026 for the same reason: the tile is a wash of the card's text colour. A
  theme that still carries a retired role loads and drops it silently; every other role is kept exactly; nothing
  declares or writes it again, so a second load does nothing.
  Fixture: the raw old file `tests/fixtures/widget_theme_retired_context_menu_arrow.srwtheme`; tests:
  `tests/test_widget_theme_retired_roles.py` (load, Custom snapshot, idempotence, and no declaration left in the
  core/optional sets, Default Dark or the shipped files).
  *Horizon:* until the operator closes it (user-exported themes and Custom snapshots from before 12 Nov 2026).
  *Blocked:* re-declaring the role to read old files, or rejecting the file whole (a user theme would fall back to
  Default Dark).
- **Ordinary Widget family colour bridge** (old per-family colour persistence,
  superseded by Widget Theme `header.*` + Style Overrides → Header Fill).
  *Blocked:* flattening durable per-family colour customization to make the
  bridge disappear. `Reset All Colours to Theme` stays a user-invoked action,
  never startup normalization.

- **The second Visualizer switch** (`visualizers_enabled`, "Enable Visualizers", 28 Dec 2026). It stood above `enabled`
  and the saver ran only with both on, so `enabled` alone stays, on only where both were; a missing one counts as on,
  the default of both. A saved layout holds `enabled` alone, and the second switch stood above all layouts: where it was
  off, a layout that says "on" says nothing of it from now on, so loading it neither brings the Visualizer back nor,
  once the user has turned it on, takes it away (`migrate_layout_slots_to_one_switch`, asked before the section's own
  step); such a layout's stored picture is taken anew at its next save or load. A profile, a settings file and their
  layouts pass this; a preset file or Custom preset drops the key, since a preset never turns the Visualizer on or off.
  Bar: `tests/test_one_visualizer_switch.py`. *Blocked:* reading the key anywhere else, or turning a Visualizer on that
  the user had not seen.
- **Concrete Rain's split row** (`concrete_rain_strike_size`, 22 Dec 2026): it became a kick's and a snare's own row and
  hands its value to both (`SPLIT_VISUALIZER_KEYS`, `visualizer_migrations`). `concrete_rain_window_voice` (24 Dec 2026)
  hands its value to `concrete_rain_window_beat` the same way: the windows follow the drums now.
- **Concrete Rain's moving lamps** (`concrete_rain_hit_light`, `concrete_rain_voice_light`,
  `concrete_rain_kick_light`, `concrete_rain_snare_light`, 23 Dec 2026): dropped at load. Lamp Pulse
  (`concrete_rain_flares`) is another thing and starts from its own default.
  *Blocked:* carrying a value over, which would bring back lamps that dim while music plays.
- **Melt retired edge directions** (`transitions.melt_drip.direction` values
  such as `Top to Bottom` from before the origin-driven Melt contract;
  Melt's spec in `rendering/transition_settings.py`, which both
  `parameter_resolution.py::_resolve_melt_drip` and the Settings page's Direction box read). Any value that
  is not an origin label resolves as Random per run and shows as Random in
  Settings; saving writes an origin label.
  *Blocked:* mapping old edges onto origins (they carry no origin meaning) or
  letting the renderer admit an edge direction as a fallback.

- **Retired transitions** (`core/settings/transition_retired.py`, run by `SettingsManager._ensure_transitions_defaults`
  before the defaults merge). Diffuse, Block Puzzle Flip, Ink Bloom, Relief Rise and Accordion Fold (retired 2026-10-10)
  leave the activation, pool and duration maps and lose their own sections; a retired current type becomes Crossfade. It
  replaced the Block Puzzle Flip `columns` → `cols` rename, which retired with its transition. The never-read root
  `transitions.direction` (retired 2026-10-31, SC1; each directional transition keeps its own `<section>.direction`) is
  dropped the same way, and SST import strips it before coercion; it is also in `RETIRED_SETTING_KEYS` and
  `SettingsManager` refuses it as a key. *Blocked:* resurrecting a retired transition's settings to satisfy an old
  profile, or keeping its section "just in case".
- **Hide Guided Setup** (`sources.guided_setup_silenced`, retired 2026-12-26: with no picture source Settings always
  opens it). `RETIRED_SETTING_KEYS` drops it at load and at SST import; nothing takes its place. Fixture:
  `test_a_hidden_guided_setup_leaves_saved_profiles_and_imports` (`tests/test_settings_manager.py`).

- **Retired visualizer keys** (`core/settings/visualizer_retired_modes.py`,
  `strip_retired_visualizer_settings`, run by the load migrations of `core/settings/visualizer_migrations.py`: a
  stored profile at every load, an import, a preset file). Includes
  `spectrum_link_fill_border` (retired 2026-10-24, SC3): it was serialized but
  never read; Spectrum Fill and Border stay independent. Authored presets and
  frozen fixtures may still carry the leaf; input strips it
  (`tests/test_spectrum_link_state_retired.py`).
  *Blocked:* re-adding the leaf to defaults/model, or linking Fill and Border
  to give it a consumer.
  Also includes `waveform_ribbon_camera_projection` and
  `extruded_bubble_camera_projection` (Orthographic removed 5 Nov 2026, operator):
  Perspective is the only projection, so the choice has no control, default or
  typed field. A saved or authored `Orthographic` (or `Perspective`) leaf is
  stripped on input and the scene renders through its own Perspective camera;
  the rest of the authored camera (FOV, pose, position) is kept unchanged.
  Curated presets were repaired to drop the leaf
  (`tests/test_camera_projection_retired.py`).
  *Blocked:* resurrecting a one-option Projection control, or mapping an old
  Orthographic look onto a different FOV/pose.
  Settings that steered nothing went the same way on 28 Dec 2026: Spline Curve's `devcurve_ghosting_enabled`,
  `devcurve_ghost_alpha` and `devcurve_ghost_decay`, `devcurve_active_layer`, the layer its old Settings page edited,
  and Bubble's and Spline Curve's three bar colours (`*_bar_fill_color`, `*_bar_border_color`, `*_bar_border_opacity`):
  only Spectrum and Extruded Spectrum have bars. Tests, for a profile, a Custom preset, a settings file and a preset
  file: `tests/test_dead_visualizer_settings_retired.py`.
  *Blocked:* a ghost for Spline Curve that wakes an old value.
  **Sine Waves** (retired 2026-11-05) uses the same seam: `sine_wave` is in
  `RETIRED_VISUALIZER_MODE_IDS`, so a saved Sine `mode` becomes the canonical
  default mode, its `mode_activation` leaf and `preset_sine_wave` are dropped,
  and every `sine_`/`sinewave_` leaf leaves the section. A Sine Custom snapshot
  (nested `sine_wave` or flat `sine_wave.*`) is dropped from
  `visualizer_custom_presets` by `strip_retired_visualizer_custom_cache`
  (called first in `migrate_visualizer_custom_cache`); unknown
  non-retired cache entries still fail loudly. Visualizer schema 14 re-runs the
  section and Custom-cache normalization once so the drop reaches disk. Loose
  Sine preset imports fail as an unknown mode (no silent remap); the installer
  clean-replaces the shipped preset tree. Tests:
  `tests/test_visualizer_sine_retirement_bridge.py` (old-input fixture,
  idempotence, negative controls, SettingsManager reload).
  *Blocked:* re-registering Sine (or keeping a gated stub) to read old state,
  or remapping a Sine selection to anything but the canonical default.

- **Dashboard setting section:** persisted JSON, QSettings migration and SST imports promote the former `mc` section to
  `dashboard` at input boundaries; current `dashboard` values take precedence. The old key is removed on promotion and
  the JSON repair is persisted. Tests: `tests/test_dashboard_setting_migration.py`.

- **Dashboard settings directory migration** (`core/settings/json_store.py`, at canonical path resolution): when
  `SRPSS_MC` exists and `SRPSS_Dashboard` does not, the entire directory moves without replacing a destination. If both
  exist, the Dashboard directory remains authoritative and both are preserved with a warning. Migration failures are
  logged and raised. Shared caches and credentials remain in `SRPSS`. Tests:
  `tests/test_dashboard_storage_migration.py`.

- **Now Playing's retired artwork block factors** (`core/settings/fullscreen_overlays.py`, `_bridge_artwork_factors`,
  inside the one normaliser `normalize_fullscreen_overlays`; plan 1B.7d, 2026-11-11).
  `widgets.spotify_visualizer.fullscreen_overlays.now_playing` once carried `artwork_scale`, `artwork_width` and
  `artwork_height` (block factors written by Fullscreen Edit's 8 Nov parent handles). The artwork's size now has one
  carrier, its `artwork` child record; a stored value with those keys multiplies `artwork_scale x artwork_width` into
  the record's `width_scale` and `artwork_scale x artwork_height` into its `height_scale` (an existing record composes;
  the role's limits clamp; unit factors add nothing; a malformed factor reads as 1), so the artwork keeps its drawn
  size. The keys are dropped; the persisted key itself is unchanged. Tests:
  `tests/test_visualizer_expansion_overlay_settings.py::test_a_value_stored_with_the_retired_artwork_factors_loads_them_into_the_artwork_record`
  and the saved-profile load test in `tests/test_visualizer_expansion_fullscreen_edit.py` (plan 1B.7f/h); the raw old
  file shape (never normalised by today's write path) is the fixture
  `tests/fixtures/fullscreen_overlays_legacy_artwork_factors_profile.json`, loaded from disk by
  `test_a_raw_profile_file_with_the_retired_artwork_factors_loads_through_the_bridge` (remove it with the bridge).
  *Horizon:* until the operator closes it (the factors exist only in profiles that used Fullscreen Edit's parent handles
  between 8 and 11 Nov 2026). *Blocked:* reading the factors in QML again (a second artwork size carrier), or renaming
  the persisted key.

- **Now Playing's retired text-line parts** (`core/settings/fullscreen_overlays.py`, `_bridge_text_group`, inside
  `normalize_now_playing_children`, which the one normaliser `normalize_fullscreen_overlays` calls; plan 1C.3,
  2026-11-12). `widgets.spotify_visualizer.fullscreen_overlays.now_playing.child_geometry` once held records for the
  `title` and `album` lines as parts of their own. They are now one text group part, `metadata` (the Media card's role).
  A stored `title` record (offset, scale, alignment, anchor) becomes the `metadata` record when the value has none (the
  title led the text and carried the block's flip and corner pin); an `album` record is dropped (the album moves with
  the group); every other record and member is kept; a value without them is unchanged, so a second load does nothing.
  Not bridged (unchanged members, compatible by construction): `text_width` now measures the block's width beyond its
  natural artwork column, which is exactly the text box a 1B.7 value set beside a natural artwork, so the block draws
  the same width (the artwork inside it is now reshaped by the Media artwork rule); `text_height` is now the block's
  height (a 1B.7 value at or above the natural artwork height draws the same block; one below it, which drew nothing
  under 1B.7, now shrinks the block and its artwork). Tests:
  `tests/test_visualizer_expansion_overlay_settings.py::test_a_raw_profile_file_with_the_text_line_parts_loads_them_into_the_text_group`
  with the raw old file `tests/fixtures/fullscreen_overlays_now_playing_text_lines_profile.json` (remove both with the
  bridge), and the saved-profile load test in `tests/test_visualizer_expansion_fullscreen_edit.py`. *Horizon:* until the
  operator closes it (the records exist only in profiles that used Fullscreen Edit's child editing between 8 and 12 Nov
  2026). *Blocked:* re-adding `title` / `album` as roles beside the group (two owners of one line's place), or renaming
  the persisted key or the `metadata` role.
- **Now Playing's block base** (`core/settings/fullscreen_overlays.py`, `_bridge_base_width`, inside the one normaliser;
  plan 1C.3, 12 Nov 2026). Since 12 Nov the Media artwork rule measures Now Playing's width share against
  `now_playing.base_width`, the block's width stored once at its first size gesture in Fullscreen Edit (so that first
  sample moves nothing). Fullscreen Edit never writes a set block width (`text_width`) without a base. A value with a
  set width and no base (the member missing or zero) was written before it: by 1B.7 (the text box) or by the first 1C.3
  rule, which measured against the natural artwork, the gap and the text's minimum room. Its base is that reference
  (`now_playing_text_room`: 2.5 ems, or the Media Controls bar's width, with the QML's pixel rounding), so it draws
  exactly what that rule drew; a second load changes nothing. Tests: the bridge asserts in
  `tests/test_visualizer_expansion_overlay_settings.py::test_a_raw_profile_file_with_the_text_line_parts_loads_them_into_the_text_group`
  (the same raw fixture) and the drawn check in the saved-profile load test of
  `tests/test_visualizer_expansion_fullscreen_edit.py`. *Horizon:* until the operator closes it. *Blocked:* treating a
  set width without a base as an edited block (its artwork would step on the next touch).
- **Visualizer preset references** (`core/settings/visualizer_preset_indices.py`, `preset_references` beside the
  `preset_<mode>` indices; plan 1C.1, 12 Nov 2026; R-190). A stored preset is the slot index plus the preset's identity
  (its authored name without the slot number), a signature of the catalogue it was chosen from and the slot it was
  written with. Every choice is written as those together, by one function (`preset_choice`, from the list the user
  chose in); a slot is never written alone, because a slot alone cannot be told from the choice already stored once a
  preset saved or imported in the same run has taken that slot (fixed 22 Dec 2026). While the catalogue is unchanged, or
  when a writer chose another slot since (the stored index differs from the reference's slot: a selection made against
  the catalogue the process holds), the index is the user's choice; when it changed (presets removed, renamed or
  renumbered by an install or round of authoring), the identity decides: the same preset wherever it now sits, Custom as
  Custom, else the mode's default preset. **The default is the mode's first preset, whichever stands there** (operator,
  24 Dec 2026: "it is important that me swapping or adjusting orders works properly"): a new profile, a reset and a mode
  new to a profile start on it, and a swap needs no edit anywhere. From 22 to 24 Dec every default named its preset, so
  after a swap new profiles went on starting on the one that had left first place. `preset_references` in
  `core/settings/default_settings.py` may still name another one for a mode, which is then followed by its name while it
  exists (`get_missing_preset_fallback_index`). A load and a model fill a mode's missing choice as slot and name
  together (`with_default_choices`): the default's name beside a slot the profile already holds would rename that
  choice. The onboarding previews' recorded runs name their preset the same way, and are the only place where a shipped
  preset is named outside its own file. Presets are authored, mutable content: deleting or renaming one needs no record
  anywhere and has no consequence beyond that quiet fallback (operator, 12 Nov 2026). One log line per repair, never a
  dialog, never a failed open; the settings load stores the resolved reference once (`repair_preset_references`; a
  second load changes nothing). **Bridge:** a profile written before 12 Nov 2026 has indices only: an index the
  catalogue still has keeps its slot, one past it falls back to Preset 1, and the load writes the reference. One such
  choice is known for certain and is named first (`name_unnamed_custom_choices`, 22 Dec 2026; profiles from 5.1.3 and
  older, and their exports): a mode whose section holds exactly its Custom entry's values, where the slot's present
  preset does not, was on Custom, whatever the slot reads as now. What an old slot cannot tell: which preset a curated
  slot named in its own catalogue (it keeps the slot), and Custom that was never edited away from the preset it came
  from (same values as that preset, so it keeps the slot too). Fixture:
  `tests/fixtures/visualizer_preset_reference_old_profile.json`; tests: `tests/test_visualizer_preset_references.py`
  (every curated mode; the real Settings dialog and Studio) and `tests/test_stored_preset_choice.py` (every writer, with
  presets added at the end, at the start and in the middle, reordered and removed, on presets the test makes; the
  defaults with them). *Horizon:* the index-only bridge stays while shipped profiles may predate references. *Blocked:*
  resolving by index alone after a catalogue change (a stored Custom silently became a curated preset, a removed slot
  silently became its neighbour); and any list, record or test of the shipped presets' names, counts or contents (a
  guard of that kind was merged and removed on 12 Nov 2026).

### Not debt — current input contracts (do not "simplify")

- **Content-sized CUSTOM placement.** The current v2 entry's existing `size_payload` may carry
  `_size_from_content: true` and `_placement_anchor` alongside `_custom_resize_scale`. Settings Arrange uses these
  to retain the actual runtime content size while specifying an exact anchored position. Builds without this
  interpretation read the same entry as an explicit rectangle at the stored size; downgrade can therefore
  change apparent widget size. There is no second schema or duplicate placement flag. Runtime Edit preserves
  these tokens for move-only Save and removes content sizing for measured resize/extent/child edits.

- **Neon Lake live view (2026-10-24).** `shockwave_grid_turn/tilt/scene_scale/scene_pan_x/scene_pan_y` now drive
  the shared framed physical camera instead of a screen-space fit, and `shockwave_grid_camera_fov` /
  `shockwave_grid_camera_position` join them. Presets 1-4 and the canonical default were converted; a saved live
  pose from an older build is read with the new meaning (still bounded, never inside the land) and R returns to the
  preset's start. There is deliberately no bridge: a live camera pose is not artwork.
- **Custom layout version handling.** `CUSTOM_LAYOUT_VERSION = 2` is enforced by
  hard rejection (`load_custom_layout_map` drops any `version != 2`); there is
  **no** v1 migration path to remove, and adding one would *widen* compatibility.
  `CUSTOM_LAYOUT_RESTORE_VERSION = 1` is current, not debt.
- **Settings bucket normalization.** Sparse-true on disk, fully enumerated / fail-loud in memory. Old input with
  several open members is cut to one per scope (`core.settings.ui_bucket_state.normalize_single_open_bucket_states()`);
  what Settings then remembers is one editing path
  ([Settings bucket persistence](Settings_Bucket_Persistence_Contract.md)). Do not complicate it to reject harmless old
  `false` members.
- **Gmail's headings (29 Dec 2026).** `ui.gmail_bucket_states` remembered the one open heading of Gmail's page. It
  stands in `ui.widget_bucket_states` like every other page's now (`gmail:layout`); the old map is dropped the first
  time Settings opens (`RETIRED_DISCLOSURE_KEYS`), and the page opens closed that once.
- **Steam's page and cards (29 Dec 2026).** What a version wrote reads as before, on both alike:
  `abandonment_issues.artwork_shape` "square" is portrait, and a progress ring's or circle's surface "flat" is normal.
  Of what was typed by hand, a tick as "false" is off, 19.6 is 20, a colour as a word is the default, a list for the one
  pinned game is no game, and a name that no page offers is the default too (an unknown shape on Abandonment Issues was
  wide on the card). The page no longer looks at `achievement_pulse.double_capsule_long_data`, which the card never
  read. `steam.switch_version` is the load's own mark (`WidgetSettings.markers`).
- **Retired Visualizer disclosure schemas (7 Nov, AC-23).** `ui.visualizer_adv_states`,
  `ui.visualizer_tech_states` and `ui.visualizer_tech_bucket_states` (and the `:rainbow` / `:bar_appearance` members
  of `ui.visualizer_bucket_states`) had no live builder. Canonical defaults no longer declare them; an old profile's
  members are accepted at input (the bucket normalizer ignores unknown members) and
  `project_settings_bucket_context` removes the three retired maps once, a second projection writing nothing.
  Old-input fixture: `tests/fixtures/settings_bucket_state_full_map_profile.json`; bar:
  `tests/test_settings_ac01_residue_retired.py`.
  Since 28 Dec 2026 `ui.visualizer_bucket_states` holds Fullscreen Mode's buckets (`fullscreen:*`) alone: a mode page
  has no folders since its Studio edits it. An old profile's mode members drop by the same rule and its open
  Fullscreen Mode bucket stays open (`tests/test_settings_active_bucket_path.py`,
  `tests/test_visualizers_fullscreen_mode_pill.py`).

## Removing a bridge safely (only when the operator closes its horizon)

1. Find every current caller and input source — production, installers,
   import/export tools, settings snapshots, authored presets, layout slots,
   themes, helper processes — not just Python call sites.
2. Name the current canonical authority; confirm the old shape is accepted only
   at input.
3. Build/retain a representative **old-input fixture** before deletion.
4. Prove exact canonical output **and** idempotence (second load is a no-op).
5. Preserve user-authored state; never flatten presets/layouts/themes to
   defaults to make migration code disappear.
6. Remove **one seam at a time**; never combine with perf tuning, visual
   retuning, defaults changes or unrelated schema redesign.
7. Do not resurrect retired architecture to satisfy a stale test — rehome the
   still-valid behavior to the current owner, then delete the fossil.

## Enforcement

Each bridge owns its own input-compat test (and an old-input fixture); the seam descriptions above name the wider
**same-commit cascade** each retirement must rehome/retire/re-floor. A bridge cannot be removed without updating its
whole named cascade in that one change. Leaving the cascade "for the suite to find later" is a known source of
broad-suite drift: tests can keep asserting a migration-era shape/owner/threshold/default after production has already
superseded it, turning a local owner change into delayed unrelated failures. Rehome or retire the whole named cascade in
the same change.
