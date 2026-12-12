# R-286: Settings' open and the first Studio open did their preparation while the user waited

Status: Fixed on branch (plan 13.2t/13.2s), not merged. Attributed 12 Dec by GUI-thread stacks.

## Symptom

Inside a running Settings session the GUI thread stalled on three edges the user waits on: Settings' open (about
0.4 s of it in the theme catalogues), the Visualizers tab's first visit (0.37 s) and every mode's first Studio open
(1.0-1.4 s; 13.2s's 791 ms in `SettingsDialog.open_initial_studio` is this). Hidden Sphere harness runs on the base
(`20261212_s132t_before_sphere`, `_2`): Settings-open stall 1071 / 1172 ms, first Studio open 2010 / 1216 ms.

## Cause

Work that does not depend on the user's action ran on its edge:
- Theme catalogues: every `SettingsDialog` constructor parsed every `.srtheme` (100) to resolve one selection, and
  every `.srwtheme` (115) the saver had already parsed and published at its startup.
- Visualizers tab: its shared styles were bound after its 249-widget tree (every descendant repolished), the dialog
  restored the tab's remembered page at the build and the visit selected its page again (two hydrations and a body
  for a page the visit left), and four reads copied the whole widgets root for one leaf or one section.
- First Studio open: the Studio's modules and the mode's adapter were imported lazily inside the open, then the chrome
  theme was derived (a linear contrast search recomputing every surface's luminance per candidate) on every open.

## Fix

- `ui/settings_theme_catalog.py` ("Reading the catalogue"): activation reads the selected file only and publishes a
  partial catalogue; the rest is read at the dialog's idle in 25 ms slices or by the first reader, and the release
  follows the partial to its completion. `ui/widget_theme_catalog.py`: one reader, `published_widget_theme_catalog`,
  reuses the published catalogue while its files (name, mtime, size) and this process's theme writes are unchanged.
- `ui/tabs/visualizers_tab.py`: styles bound before the tree, section and leaf reads; `ui/settings_dialog.py`: a build
  followed by a visit restores once.
- `ui/studio/warm_up.py`: the dialog's idle queue imports the Studio's shared modules and the stored mode's adapter and
  derives the theme, one short step per slice, ahead of the warm tabs. `ui/studio/theme.py` keeps its last derivation
  (theme identity plus every other input) and computes each surface's luminance once per search (byte-identical
  tokens over 600 derivations, about 4x cheaper).

## Measured (hidden Sphere harness, loaded machine, indicative)

Base `20261212_s132t_before_sphere`, `_2` against the branch `20261212_s132t_after_sphere_2`: Settings-open stall
1071 / 1172 ms -> 886 ms with no catalogue sample left; first Studio open 2010 / 1216 ms -> 1119 ms with no import,
theme or widgets-root sample left; no idle step appears in any stall. What remains on those edges has other owners
(below).

## Not fixed here

The Studio open still builds its environment image (walk, decode, scale, capture) for a reflecting mode, hosts its
window, compiles its shell and fits it; Settings' open still builds the initial tab and its styles; Display and
Transitions' background builds are stalls of their own.

## Regression coverage

`tests/test_theme_catalogs_off_the_settings_open_path.py`, `tests/test_visualizers_tab_build_once.py`,
`tests/test_studio_warm_up_at_settings_idle.py`; each test's negative control (the fix reverted) was run and failed.

## Guardrail

Settings' constructor and the Studio's open do only what the user's action needs; preparation that does not depend on
it runs from the dialog's idle queue (`SettingsDialog._idle_steps`) in short steps, and a reader that comes first
finishes it synchronously.
