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

## The measurement's own crash: the stall sampler held the GUI thread's frame

The first after-run (`20261212_s132t_after_sphere`) could not open Settings: `RuntimeError: Internal C++ object
(StyledFontComboBox) already deleted` at `ui/tabs/visualizers_fullscreen_page.py:294` (`load`, from the Visualizers
tab's `_load_settings`). Only the Text bucket's controls were dead; the GUI-thread sample of that moment sits in the
harness's app-wide `NoToolTips` filter, inside that bucket's `host = QWidget()` (`builder_scaffold.py:95`).

Cause: the app-wide Python filter receives the Create event sent from inside `QWidget`'s C++ constructor, before PySide
has bound the Python object to its pointer, so PySide makes a temporary wrapper for it. The Settings-session heartbeat
sampler (`core/performance/gui_stall_sampler.py`) took the GUI thread's frame object at that moment with
`sys._current_frames()` and held it while it formatted (it yields the GIL there); the frame kept the filter's locals,
so the temporary wrapper outlived the constructor. PySide then filed the bucket's body under the temporary wrapper
(its lookup by address found it), and its release invalidated the body and every control in it. Not GC: forced
collection at every allocation never reproduced it (`gc.set_threshold(1, 1, 1)`, 5 builds). Replayed deterministically
on the real tab by keeping the filter's frame across the Text bucket host's construction: the same error at the same
line, the other buckets intact; the same on main's code. The product code was correct; no construction order avoids
a wrapper another thread keeps.

Fix: a sample holds no frame object. `faulthandler` dumps every thread's stack in C with the GIL held into a scratch
file beside the log (`<log>.<pid>.dump`, one per process, removed at close), read back with one system call; the dump is
formatted afterwards in `format_stack`'s layout. A sample costs what it did against a busy GUI thread (median 15.7 ms,
was 15.5). `tests/test_gui_stall_sampler.py::test_a_sample_holds_none_of_the_gui_threads_locals_while_it_formats` holds
the observer mid-format and requires the GUI thread's locals freed at their scope's end; with the old capture it fails.

## Regression coverage

`tests/test_theme_catalogs_off_the_settings_open_path.py`, `tests/test_visualizers_tab_build_once.py`,
`tests/test_studio_warm_up_at_settings_idle.py`, `tests/test_gui_stall_sampler.py` (the frame-holding test above);
each test's negative control (the fix reverted) was run and failed.

## Guardrail

Settings' constructor and the Studio's open do only what the user's action needs; preparation that does not depend on
it runs from the dialog's idle queue (`SettingsDialog._idle_steps`) in short steps, and a reader that comes first
finishes it synchronously. A diagnostic never holds another thread's frame object, however briefly (R-169 was the
long form of the same retention).
