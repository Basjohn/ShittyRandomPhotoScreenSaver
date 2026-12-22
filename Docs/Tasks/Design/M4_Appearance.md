# M4 · One Appearance Theme

## Summary

The step-by-step sheet for M4, the single Appearance Theme. It starts from a measured baseline of today's Settings and
Widget theme paths, defines one schema with two projections, migrates and activates it transactionally with user data
protected, then finishes the Themes page controls and proof. It needs the material-border rendering and overlay roles
first, and Theme Studio consumes its result. Detailed requirements live in the Settings Theme Architecture doc.

## Index

- [Scope and status](#scope-and-status)
- [The design](#the-design)
- [1. Establish the effective baseline](#1-establish-the-effective-baseline)
- [2. Resolve one schema into two projections](#2-resolve-one-schema-into-two-projections)
- [3. Migrate and activate transactionally](#3-migrate-and-activate-transactionally)
- [4. Finish user controls and proof](#4-finish-user-controls-and-proof)

## Scope and status

**Step 14, first.** Require M3 / 1.7b material-border rendering and proof plus step 11 overlay roles. [Settings Theme
Architecture](../../Architecture/Settings_Theme_Architecture.md#m4-unified-appearance-theme-planned-design-detail) owns
the detailed semantic requirements and colour findings. Keep the native Settings HWND and retained Quick rendering
projections. The [Theme Studio](Theme_Studio.md) editor consumes this completed contract.

## The design

Written 22 Dec 2026, before the code. Stage one is this section's document, loader and projections, fed from the
existing theme files. Stored selections, Custom values and files on disk stay as they are until section 3.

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
| `card.opacity` | -0.35 (`WIDGET_OPACITY_BASE`) | |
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
The Context Menu and the Visualizer card follow `card.material`; the Visualizer's own frame geometry is not a theme
value. The two fullscreen Now Playing fill biases stay neutral user adjustments and are no role.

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
- Every role is resolved when the projection is made. A renderer reads `theme.value("media.card.corners")`: one lookup
  and no chain. The colour table is flattened in the same step: each role maps to its colour or to its `local.*` end.
- Style builds read these values on a theme or settings change only. Nothing is read per frame.

**One authority.** `ui/appearance_active.py` holds the active document. `activate_appearance` resolves both projections
before it publishes either, publishes Settings then Widgets, and puts both back if any listener fails. The two existing
setters replace one scope of the active document through it, so linked, independent and Custom selections all pass the
same gate, and an unchanged scope notifies nobody.

**The feed.** `appearance_from_specs` makes a document from today's pair. Values equal to what the role would inherit
are left out. The feed goes when section 3 has converted the stored themes.

**Loader.** `load_appearance_file` reads a whole document or refuses it with the path of the fault. The old writers
refuse a projection that carries values their file format cannot hold, so nothing is dropped silently.

**To retire in sections 3 and 4,** when nothing is fed from them: `ui/settings_theme_io.py`, `ui/widget_theme_io.py`,
`ui/settings_theme_input_compat.py` (moves behind the converter), `ui/settings_theme_catalog.py`,
`ui/widget_theme_catalog.py`, `ui/settings_theme_selection.py`, `ui/widget_theme_selection.py`,
`ui/widget_theme_runtime.py`, `tools/generate_widget_theme_mirrors.py`, both foundries' save paths, the
`.srtheme` and `.srwtheme` packs, and the identity fields (`theme_id`, `linked_settings_theme_id`, `schema_version`) of
the two projection records. The catalogue and the single selected ID arrive with them: built now, they would be a second
catalogue beside two live ones.

## 1. Establish the effective baseline

- [ ] Trace `ui/settings_theme_spec.py` and `ui/widget_theme_spec.py` through their IO, catalogues, selection
  and runtime projections. Inventory callers of linked/independent selection, Custom, favourites, generators,
  packaging, reset and import. Use the [colour inventory](../../Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md)
  to check actual paint ownership, including overrides and alpha, before assigning missing roles.
- [ ] Capture before pixels for Settings, ordinary widgets, Media card, Control Bar, volume child, Context Menu
  and fullscreen overlays on real bright/dark backdrops at 100% and 150% DPR. Include dark, light, flat and
  material cases. Retain resolved values, projection/capture counts and change timing alongside the frames.

## 2. Resolve one schema into two projections

- [ ] Define one typed versioned document, catalogue, selected ID and whole-document loader. Preserve separate
  Settings and Widget authoring scopes. Include face and border colours/materials, independent transparency
  biases, thickness, four corner radii with concentric inner edges, typography, contrast and per-scope border
  preference. Give each eligible surface an inheritable legibility guard. Keep Media card and child differences.
- [ ] Resolve theme default, role and optional element specificity on load/change. Admit sub-semantics only if
  the render path reads flat values with no recurring lookup. Omit redundant authored overrides. Apply neutral
  user Style Overrides as inheritance and nonzero relative biases exactly once. Inspect
  `core/settings/surface_opacity.py`, `ui/settings_surface_composition.py` and
  `rendering/quick/widgets/theme_projection.py`. Reject malformed roles, types and impossible values atomically.
- [ ] Seed missing Control Bar, volume, branded header, seek track/fill, `overlay.control.*` and `overlay.paused`
  values from actual output. Preserve both fullscreen fill biases as neutral adjustments. Migrate volume
  outline width to `media.volume.outline.width` for both strokes, inheriting the existing 2.5 logical px
  baseline when untouched. Preserve explicit non-default widths including zero. Check alignment sides and
  material alpha. Retire unused System Stats `metric_surface_color` and its role after verifying tile_wash.
- [ ] Prove before/after neutral pixels **before** colour changes. Exercise an authored role, a single child,
  independent guards, mixed radii, nonzero biases and hot swaps. Confirm unaffected siblings, correct native
  corners, documented material failure behaviour and no extra underlay capture or renderer.

## 3. Migrate and activate transactionally

- [ ] Replace linked selection in `ui/settings_theme_selection.py` and `ui/widget_theme_selection.py` with a
  single atomic selection and rederive path. Preserve one undo step. Check startup, reset, import, revert and
  restart. Extend `engine/settings_session.py::widget_theme_changes` beyond its current colours/material
  comparison to every effective projected change. Metadata alone must not invalidate pixels.
- [ ] Convert linked pairs, independently selected scopes and user Custom data once, where settings are loaded and
  nowhere else ([Settings architecture](../../Architecture/Settings_Architecture.md#the-rules), rule 5). Preserve
  distinct looks in a user-owned unified document where necessary. Map favourites and stable IDs. Protect originals
  before replacement. If backup or conversion fails, report the reason, leave personal data intact and prove safe retry.
  Test duplicate IDs, malformed input, interrupted writes and a second launch without repeating migration.
- [ ] Regenerate the curated catalogue. After parity, correct the documented accent collapse, eight low-contrast
  dark accents and failing raw Widget roles using `tools/theme_legibility.py`. Review intended changed pixels
  separately. Retire duplicate catalogues and mirror sync after consumer and packaging checks.

## 4. Finish user controls and proof

- [ ] In `ui/tabs/themes_tab.py`, retain filtering, favourites and palette previews on one selector. Put the
  two-line **Borderless Settings** and **Borderless Widgets** buttons together. Each cycles or selects Theme,
  Bordered or Borderless, with the effective state accessible. All built-ins declare bordered. Distinguish
  absent choice from stored true/false during migration. Apply explicit user choice last, including after
  family resolution in `with_borderless` and Settings' `core/settings/surface_borders.py`.
- [ ] Move Style Overrides from `ui/tabs/widgets_tab_defaults.py` to the Themes second pill with the same
  ownership, reset, signals and undo. Remove the old controls. In `ui/onboarding/basic_pages.py` keep both
  stills and add **Let My Theme Decide** without a preview. Exercise all choices through the step label,
  Ready summary, back/forward and commit. Match Guided Setup's existing target scope.
- [ ] Extend `tests/test_settings_theme_selection_transaction.py`, `tests/test_settings_live_theme_l4.py`
  and relevant Guided Setup tests with generated fixtures. Prove rollback when projection two fails,
  explicit override precedence and no duplicate notification. Repeat the baseline matrix and hot-switch cost
  checks. Use `tools/settings_native_corners.py` for actual HWND evidence. Update
  [Spec](../../../Spec.md), [materials](../../Architecture/Card_Surface_Materials.md),
  [Guided Setup](../../Reference/Guided_Setup.md) and theme architecture at the behavioural change.
