# M4 · One Appearance Theme

## Summary

The step-by-step sheet for M4, the single Appearance Theme. It starts from a measured baseline of today's Settings and
Widget theme paths, defines one schema with two projections, migrates and activates it transactionally with user data
protected, then finishes the Themes page controls and proof. It needs the material-border rendering and overlay roles
first, and Theme Studio consumes its result. Detailed requirements live in the Settings Theme Architecture doc.

## Index

- [Scope and status](#scope-and-status)
- [The design](#the-design)
- [The design of section 3](#the-design-of-section-3)
- [1. Establish the effective baseline](#1-establish-the-effective-baseline)
- [2. Resolve one schema into two projections](#2-resolve-one-schema-into-two-projections)
- [3. Migrate and activate transactionally](#3-migrate-and-activate-transactionally)
- [4. Finish user controls and proof](#4-finish-user-controls-and-proof)

## Scope and status

**Step 14, first.** Require M3 / 1.7b material-border rendering and proof plus step 11 overlay roles. [Settings Theme
Architecture](../../Architecture/Settings_Theme_Architecture.md#m4-unified-appearance-theme-design-detail) owns
the detailed semantic requirements and colour findings. Keep the native Settings HWND and retained Quick rendering
projections. The [Theme Studio](Theme_Studio.md) editor consumes this completed contract.

## The design

**One document.** `ui/appearance_theme.py::AppearanceTheme` is the only authored appearance: format
`srpss.appearance-theme`, `schema_version` 1, `theme_id`, `name` and two scopes that never read each other.

| Scope | Holds |
| --- | --- |
| `settings` | `backdrop` (material and tint), `colors`, `shadows`, `gradients` (complete, as today), `roles` |
| `widgets` | `colors` (the 15 core roles, optional roles sparse), `roles` |

`roles` is the new part: every value that is not a colour. A role is declared once, in `ui/appearance_roles.py`, with
its kind, its bounds, its parent and its default. **A role exists only if a renderer draws it.** An unknown role is
refused, so a document can never promise a look the product ignores.

| Kind | Value | Refused |
| --- | --- | --- |
| material | one of the six surface materials, or `inherit` where the default is `inherit` | anything else |
| bias | a density offset, -1 to 1 | a bool, NaN, out of range |
| length | logical px within the control's own range | a bool, NaN, out of range |
| corners | four radii (top left, top right, bottom right, bottom left), 0 to 48; one number means all four | any other count |
| fraction | 0 to 1 | out of range |
| flag | true or false | anything else |
| tone | `auto`, `light` or `dark` | anything else |

**Settings roles:** `window.opacity` (bias, 0), `border.shown` (true), `text.tone` (`auto`). The Settings window has no
thickness or corner role: its lines and corners belong to its style sheet and to the native window, and section 4 owns
that proof.

**Widget roles.** The default is what the product draws today (measured in the stage one baseline).

| Role | Default | Elements that may differ |
| --- | --- | --- |
| `card.material` | `normal` | the user's per-widget choice |
| `card.border.material`, `header.material`, `media.transport.material` | `inherit` (the card's drawn material) | |
| `card.opacity` | -0.35 (`WIDGET_OPACITY_BASE`); a light theme's +0.5 (`WIDGET_OPACITY_BASE_LIGHT`) | |
| `card.border.opacity`, `header.opacity`, `media.transport.opacity` | 0 | |
| `card.border.width` | the Settings default of Card Border Width | `<card>.card.border.width` |
| `card.corners` | 8 | `<card>.card.corners`: Steam 10; clocks, System Stats, Volume OSD 12; Media 18 |
| `media.volume.outline.width` | the Settings default of Outline Width (2.5) | |
| `card.guard` | on | `<card>.card.guard` |
| `header.guard`, `context.menu.guard` | on, parent `card.guard` | |
| `media.transport.guard`, `media.volume.guard` | off, no parent: a card's choice never reaches them | |
| `border.shown` | true | |
| `overlay.control.opacity` | 0.6 | |
| `text.tone` | `auto` (from the card's ink and surface) | |

`<card>` is `clock`, `weather`, `media`, `reddit`, `gmail`, `feeds`, `steam`, `system_stats` or `system_audio_osd`.
The Volume OSD has no guard role: its card takes no material. The Context Menu and the Visualizer card follow
`card.material`; the Visualizer's frame also follows `card.border.width` and `border.shown`, and its corners are not
a theme value. The two fullscreen Now Playing fill biases stay neutral user adjustments and are no role. Fonts are
user settings per widget and no renderer reads a theme font, so typography has no role either.

A **guard** is the legibility layer a material face holds under its text. The fullscreen Control Bar draws no
material, so its guard has nothing to draw there.

**Colours keep their one table** (`ui/widget_visual_roles.py`). Its `local.*` ends are today's effective values: Control
Bar surface `card` fill at alpha 150-235 and outline white at 85, volume track, fill and outline, seek track, fill, glow
and shadow, header fill, border and ink, and PAUSED and the control glyphs in white. They depend on the family's own
swatches, so writing them into a theme as fixed colours would change the look of everyone who edited a swatch. They stay
the default of their role, and a theme overrides them by naming the role.

**Precedence,** lowest first: the role's default; the nearest authored parent; the authored element; the user's Style
Override. A user value equal to the Settings default means *inherit*, the rule every swatch already follows. A stored
zero width differs from the default, so it stays an intentional none. Biases add once (theme plus user) and are then
bounded to -1..1. Borderless is drawn when the theme hides borders or the user asks for it.

**Two projections.** `ui/appearance_projection.py` turns a document into the two flat records the renderers already
read:

- `SettingsThemeSpec` for the native Settings window and `WidgetThemeSpec` for the Quick scene. They stop being authored
  things and become projections. A third pair of record types beside them would have been the parallel system this task
  forbids, and would have touched about forty readers for no gain.
- Every role that is not a colour is resolved when the projection is made. A renderer reads
  `theme.value("media.card.corners")`: one lookup and no chain. A colour's route through its table is found the
  first time it is asked and kept with the theme, which never changes.
- Style builds read these values on a theme or settings change only. Nothing is read per frame.

**One authority.** Each projection lives with its readers (`ui/settings_theme_runtime.py`,
`ui/widget_theme_active.py`), which own the subscriptions. `ui/appearance_active.py` owns the pair:
`activate_appearance` resolves both projections before it publishes either, publishes Settings then Widgets, and puts
Settings back if a Widget listener fails. An unchanged scope notifies nobody. The product has no other way in; a tool or
test that sets one projection still gets a document from `get_active_appearance`: the one that draws that pair.

**The feed.** The `.srtheme` and `.srwtheme` readers keep their files and lose their rules: they build the document's
scopes, which check themselves, and project them. `appearance_from_projections` makes the document of a pair, leaving
out values equal to what the role would inherit. The readers go with the conversion.

**The user's part and the theme's part** of the Settings window (density, borders) are kept apart in
`core/settings/surface_opacity.py` and `core/settings/surface_borders.py`; what is drawn is their combination, so a
theme that is only previewed never picks up the active theme's values.

**Loader.** `load_appearance_file` reads a whole document or refuses it with the path of the fault.

**Still to retire,** when a release has carried the conversion: `ui/settings_theme_io.py`, `ui/widget_theme_io.py`,
`ui/settings_theme_input_compat.py`, `ui/appearance_older_themes.py`, `ui/appearance_conversion.py`,
`ui/appearance_older_files.py`, `themes/shipped-older-themes.txt`, and the identity fields (`theme_id`,
`linked_settings_theme_id`, `schema_version`) of the two projection records.

## The design of section 3

Lead's decisions: an unedited independent pair of two shipped themes becomes a user
document by itself, named after both; the conversion never changes a look; `activate_appearance` is the one way in.

**One catalogue.** `ui/appearance_catalog.py` reads `.srappearance` files from two folders and lists the compiled
Default Dark first. The shipped folder is `themes/` (installed: `%ProgramData%\SRPSS\themes`). The user's folder is
`themes/` in the shared data root (`%APPDATA%\SRPSS\themes`), which no installer touches; the saver and the Dashboard
both read it. A shipped file wins over a user file of the same ID, and the loser is listed as an issue with its reason.

**IDs.** `builtin:default-dark`, `srpss:<name>` for shipped documents, `user:<hash>` for the user's. A shipped ID holds
no material, so a theme that moves to another material keeps its ID and the retag bridge ends. A user ID is the hash of
the document's content: writing the same document twice gives the same file, and an edited theme is another file. The
version a save in the Theme Studio replaces moves to `themes/set_aside/`, where its ID still finds it
([contract](../../Architecture/Settings_Theme_Architecture.md#theme-studio)). A file is named after its ID, so opening
Settings or starting the saver reads one file; the rest is read at idle or by the first reader, as before.

**One selection.** The structured root `appearance` replaces `ui.settings_theme_selection`, `ui.theme_favourites` and
`widget_theme`:

| Leaf | Holds |
| --- | --- |
| `selected_id` | the selected document; `custom` for the working copy; empty while the older keys still wait; an older theme's ID while its file is not here |
| `custom` | the working copy: one whole document as JSON text, made by editing Card Surface, Card Border or Header Fill; the look without it while an older theme's file is not here; empty without one |
| `favourites` | document IDs, and older IDs whose file is not here |
| `conversion` | `new` (nothing to convert), empty (waiting), or the name of the backup folder |

The working copy is text because a version from before this root flattens every mapping it does not know into dotted
keys, and theme roles have dots in their names: starting the previous version once would take an edited theme apart.
Text survives it unread. The document inside an exported snapshot is text for the same reason.

`ui/appearance_selection.py` owns every route: startup, a click, a colour edit, Reset, Import, Revert, Undo and Guided
Setup's draft. Each resolves one document, calls `activate_appearance` once and writes once. If the write fails, the
previous document is active again and its value is back in the store. A swatch edit stays in settings, not in a file:
Undo, Revert and export already carry settings, and an edit must not write to the disk on the GUI thread.

**The pack.** Until 24 Dec a tool made the shipped documents from linked `.srtheme`/`.srwtheme` pairs and proved that
both drew the same. The pairs, that tool and the Foundries are gone; a document is its own source, and
`tools/ship_theme.py` is the way into the pack.

**The fifteen Widget themes that had no Settings theme** got their own (accepted by the lead as they are), made once by
the recipe read back from the pack's pairs; no derivation code remains. Every text role holds its bar on its material:
on dark Glass, Acrylic and Frosted that takes a half-dense `content.surface`. Lilac Frost, a light theme on Glass, which
the rule for light themes does not allow, became Frosted in window and cards. Seven had a card accent under 4.5:1
through its own transparency; theirs is opaque, the same colour.

**The conversion** (`ui/appearance_conversion.py`) runs where settings are loaded and nowhere else: in the
`SettingsManager` constructor before the defaults merge, and for an older snapshot when it is imported. It is never
"finished", because an older file can appear at any time: an installed build does not see a checkout's folder, a file
can be locked, a user can copy one in. So every start asks what is new, and two things have their own memory:

- **Theme files: a ledger,** `state/older_themes.json` in the data root the saver and the Dashboard share. It holds
  each older file's size, time and mark, and which document each older theme became. A start lists the folders and reads
  only files the ledger does not know. With nothing new that is one listing for each folder and no theme file opened.
  The ledger is a record of work, not a setting: when it is lost or cannot be
  written, the work is done again and finds the same documents.
- **The profile's choice: the `appearance` root.** It is taken over as a whole once. What of it has no file yet stays in
  `selected_id` or `favourites` under its older ID, and is taken up when its file is here.

**Whose file it is** is decided by name and content together, not by name. `themes/shipped-older-themes.txt` holds a
mark (a short hash of both) of every older theme file SRPSS ever shipped; it is whole since 24 Dec and never changes.
Any other file is its user's own and gets its own document and ID, also when its name is almost a shipped theme's
(`Alpha ★`, `Alpha [Mine]`). A shipped file changed in place becomes "Alpha (edited)". Favourites follow the file.

The order, when there is something to do:

1. Resolve the older selection exactly as the old code drew it, from every theme folder a build on this computer reads:
   the running build's first, then the installed one and the checkout's.
2. Copy the selected theme files, the user's own theme files and the raw older values to `backups/themes-<hash>` beside
   the profile. Flush each to the disk, read it back and compare hashes. What another folder holds under the same name
   with other content goes to `other-root-<n>/`.
3. Find the document. A pair that draws like a shipped document becomes its ID. Anything else becomes a user document
   named after both. A stored Custom that is not selected, and every file of the user's own, get a user document too, so
   nothing leaves the list. A document never takes the place of a file that holds something else, which its user may
   have edited: it is written beside it as "Name (2)" and that one is used.
4. Write each document, flush it, read it back, and require that it projects to the same two records as the old pair.
   Then write the ledger.
5. Write the `appearance` root once. That is the switch. Older keys and files stay for at least one release.

**When a step fails** nothing is switched: `selected_id` stays empty, the older look is drawn from memory, the reason is
logged and shown on the Themes page, and the next launch tries again. Every name comes from content, so a retry finds
the same backup and the same files. Picking a theme meanwhile is allowed; the next launch then converts only the
favourites, Custom and user files.

**What waits, and for what:**

| Case | Meanwhile | Ends when |
| --- | --- | --- |
| The selected theme's file, or a Widget file that may be its partner, would not open | the whole choice waits; the older look is drawn as far as it can be read | the file opens |
| No shipped documents, or a write failed | the same | the next launch manages it |
| The selected theme has no file here, or one nobody can read | the look without it is drawn, the Themes page says so, the older ID is remembered | the file is here, or another start made its document; a theme chosen meanwhile stays chosen |
| A favourite has no file here | its older ID is remembered; the list shows the others | the same |
| A file nobody selected would not open | it is noted once | it opens |
| One half of a user's pair would not open | the other half waits too: a pair with the wrong half is never made | both can be read |

Nothing else waits. A file that opens but cannot be read (broken text, a number of 400 digits, endless nesting) is noted
once, kept in the backup and skipped, and never holds a launch. Numbers the older reader accepted are accepted: a shadow
may have an endless or undefined blur, and its document says the same. A theme an update moved to another material is
found under its new name, and so is its widget partner. A gone file whose name is a shipped theme's is drawn from the
shipped document of that name at once, and the Themes page says that the file could not be found.

**When the settings are replaced while something waits.** Reset To Defaults and a replacing import keep the older theme
keys in the store until the next launch has backed them up and converted them, so nothing is lost before there is a
backup. The older favourites are therefore back after that launch, until a second Reset, and the older Custom is a
document in the list, which no Reset deletes. An export carries a choice that waits as the older pair. A settings file
that is refused goes to `backups/` whole; a profile without any settings lists the user's own theme files like every
other.

**Two first launches at once** write the same names with the same bytes. Windows refuses one of two writers, so a failed
write is checked again before it counts, a read that is refused is tried again for a tenth of a second, and a start
whose own conversion waits takes over the root the other start has stored.

**An older copy of a shipped theme** that is neither selected nor used by Custom gets no document: a hundred old
versions must not flood the list. It is not in the backup either, because it is known to be SRPSS's own. When it is
selected or in a mix, it is taken as it ships today (24 Dec; until then it kept its earlier look). Favourites follow the
name. A document its user deleted does not come back.

**An older SRPSS started again after the conversion** still finds its own keys and files and works as before. A theme
chosen there is **not** taken over at the next start of the new version: the choice made in the new version stands, and
the older keys are not read again once the choice has been carried over. A theme file made there is new, so it is
converted. This is on purpose: the two versions would otherwise keep changing each other's choice.

**Installers.** The shipped documents are always replaced, because the product cannot run its catalogue without them.
The older pack is not installed since 24 Dec, and what an earlier version left is neither replaced nor deleted: it can
hold a user's own files. They always bring the list of shipped older files too: without it the conversion cannot tell
whose a file is, and waits.

**Not part of the conversion:** the accent collapse, the low-contrast accents and the failing raw Widget roles. Fixing
them changes looks, so they are a separate change on the finished catalogue.

## 1. Establish the effective baseline

- [~] Callers traced and before pixels taken for Settings, widgets, Media, Control Bar, volume, Context Menu and
  overlays on bright and dark backdrops at 100 and 150 % (evidence `themes/m4_stage_one`). Not measured: change timing.

## 2. Resolve one schema into two projections

- [ ] **Sub-semantics (operator, 20 Nov), if architecture and cost allow.** A role (a border's colour, thickness or
  surface) keeps one overarching meaning; one element (a widget's border, the volume bar's outline) may carry its own,
  which then decides for that element. Resolved once, at theme load and on a change, into flat values for each element,
  so drawing reads one value and does no recurring work. Order: the element's, the role's, the theme's default, then
  the user's Style Override where one is offered. None is written where today's look comes from the role; where an
  element differs today its own meaning says so, and each theme draws as before (pixel comparison for each).
- [~] Built: the document, loader, role resolution and both projections, neutral pixels proved equal before any colour
  change (`tests/test_appearance_theme.py`, `tests/test_surface_material_style.py`). Left: retire the redundant colours
  in shipped files; recheck the Settings window's native corners on a real desktop.

## 3. Migrate and activate transactionally

- [~] Built: one atomic selection path with one undo step (`ui/appearance_catalog.py`, `appearance_selection.py`,
  `appearance_transport.py`) and the conversion (`ui/appearance_conversion.py`), proved on isolated profiles only: it
  has not run on a real profile.
- [~] The shipped documents are generated and drawn alike. Not run: the Windows installers; the Linux one ran only under
  Git Bash.
- [~] Legibility corrections (`tools/theme_legibility.py`) are in 40 pairs, no card role fails (pictures:
  `.artifacts/evidence/settings/theme_studio/20261222_colour_corrections/`): an accent that stood under 4.5:1 on its
  card became lighter in Oklab, as strongly coloured as before, together with the roles that carry the same colour as an
  ink or a graphic; borders and surfaces of that colour stayed. Text over see-through windows on a white desktop still
  fails; that is the material, not a colour. Seen over a bright wallpaper: near-white control bars and volume pills look
  weak on the dark cards of Electric Violet Gold, Ultramarine Lime and Grape Citrine, and dark cards lose their hue over
  white.

## 4. Finish user controls and proof

- [~] Built: the Borderless Settings and Borderless Widgets buttons beside the theme list (operator, 4 Dec), each
  Theme, Bordered or Borderless (an older stored false is Theme); Style Overrides on the Themes page's second pill
  ([how](../../Architecture/Settings_Theme_Architecture.md#one-choice-for-the-window-and-the-widgets)); **Let My Theme
  Decide** in Guided Setup.
- [~] Rollback, override precedence, the single notification and the documents are proved and the corners measured on
  the real windows. Open: what a hot switch costs beside the older linked pair.
