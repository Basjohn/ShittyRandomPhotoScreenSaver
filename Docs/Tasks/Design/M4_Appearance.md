# M4 · One Appearance Theme

## Summary

What is left of M4, the single Appearance Theme. It is built and in the product; how it works and why is in the Settings
Theme Architecture. This sheet holds the candidates that wait to be accepted and what is not measured yet.

## Index

- [Scope and status](#scope-and-status)
- [What waits to be accepted](#what-waits-to-be-accepted)
- [What is left](#what-is-left)

## Scope and status

[One Appearance Theme](../../Architecture/Settings_Theme_Architecture.md#one-appearance-theme) is the contract: the
document, its roles, their precedence, the catalogue, the stored choice and the conversion of older themes. The
operator's words on each part, and the last proof across themes, are in [Appearance](../Appearance.md). The [Theme
Studio](Theme_Studio.md) edits this theme.

## What waits to be accepted

- [~] The document, its loader, the roles and both projections; neutral pixels were equal before any colour changed
  (`tests/test_appearance_theme.py`, `tests/test_surface_material_style.py`; the pictures of before, at 100 and 150 %
  over bright and dark backdrops: evidence `themes/m4_stage_one`).
- [~] One selection path with one undo step (`ui/appearance_catalog.py`, `appearance_selection.py`,
  `appearance_transport.py`) and the conversion (`ui/appearance_conversion.py`), proved on isolated profiles only.
- [~] The installers with the shipped documents: the Linux one ran under Git Bash only, the Windows ones run over an
  older installation with the next build the operator orders.
- [~] Legibility corrections (`tools/theme_legibility.py`), no card role fails (pictures:
  `.artifacts/evidence/settings/theme_studio/20261222_colour_corrections/`): an accent under 4.5:1 on its card became
  lighter in Oklab, as strongly coloured as before, together with the roles that carry the same colour as an ink or a
  graphic; borders and surfaces of that colour stayed. Text over see-through windows on a white desktop still fails;
  that is the material, not a colour. Look at these over a bright wallpaper: near-white control bars and volume pills
  are weak on the dark cards of Electric Violet Gold, Ultramarine Lime and Grape Citrine, and dark cards lose their hue
  over white.
- [~] The Borderless Settings and Borderless Widgets buttons beside the theme list (operator, 4 Dec), each Theme,
  Bordered or Borderless; Style Overrides on the Themes page's second pill
  ([how](../../Architecture/Settings_Theme_Architecture.md#one-choice-for-the-window-and-the-widgets)); **Let My Theme
  Decide** in Guided Setup.
- [~] Rollback, override precedence and the single notification are proved, and the corners are measured on the real
  windows.

## What is left

- [ ] Measure what a change of theme costs in the running app, from the click to the last surface drawn.
- [ ] Run the conversion once on a copy of a real older profile.
- [ ] Take the colours out of the shipped documents that say only what their role would inherit anyway.
