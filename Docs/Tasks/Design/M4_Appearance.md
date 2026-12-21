# M4 · One Appearance Theme

## Summary

The step-by-step sheet for M4, the single Appearance Theme. It starts from a measured baseline of today's Settings and
Widget theme paths, defines one schema with two projections, migrates and activates it transactionally with user data
protected, then finishes the Themes page controls and proof. It needs the material-border rendering and overlay roles
first, and Theme Studio consumes its result. Detailed requirements live in the Settings Theme Architecture doc.

## Index

- [Scope and status](#scope-and-status)
- [1. Establish the effective baseline](#1-establish-the-effective-baseline)
- [2. Resolve one schema into two projections](#2-resolve-one-schema-into-two-projections)
- [3. Migrate and activate transactionally](#3-migrate-and-activate-transactionally)
- [4. Finish user controls and proof](#4-finish-user-controls-and-proof)

## Scope and status

**Step 14, first.** Require M3 / 1.7b material-border rendering and proof plus step 11 overlay roles. [Settings Theme
Architecture](../../Architecture/Settings_Theme_Architecture.md#m4-unified-appearance-theme-planned-design-detail) owns
the detailed semantic requirements and colour findings. Keep the native Settings HWND and retained Quick rendering
projections. The [Theme Studio](Theme_Studio.md) editor consumes this completed contract.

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
