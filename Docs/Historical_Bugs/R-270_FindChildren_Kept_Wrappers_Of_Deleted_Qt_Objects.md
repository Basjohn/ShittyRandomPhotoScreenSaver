# R-270 | findChildren kept the wrappers of deleted Qt objects: one per Settings exit, and the census's own walk pinned each widget layer

**STRONG RETENTION VALUE DOCUMENT**

**Status:** fixed 6 Dec 2026 (`f71e158fa`). Found by the L6-r round-trip census (`Current_Plan.md`, renewal exits).
Owners: `ui/settings_dialog.py` `_build_tab_by_key` (the placeholder), `engine/runtime_destruction.py`
`qobject_descendants` (the barriers' and the census's walk). Regression bars:
`tests/test_settings_session_wrapper_retention.py` (real dialog, three round trips, no wrapper of a deleted object;
control: a deferred placeholder delete keeps one per exit) and `tests/test_runtime_destruction.py`
(`qobject_descendants` lists what `findChildren` lists in its order; a walk over a child awaiting `deleteLater` and a
walk from a long-lived root over retired QML cards leave nothing; a control for each with `findChildren`). Evidence:
`.artifacts/evidence/visualizers/extruded_bubble/live_check/20261206_settings_l6r_census/`.

## Symptom

The live census (`--roundtrip-memory census,map`, six Settings exits on the Dashboard) counted Python wrappers of
deleted Qt objects growing by about 1,340 per exit (QQuickItem 682, QObject 391, QQmlComponent 195, QQmlContext 41,
QQuickTransform 19, QPanGesture 13, QWidget 3) while the valid wrapper count stayed flat at about 1,650. Python arenas
grew about 1.25 MB per exit beside it.

## Cause

PySide's `findChildren` (and `findChild`) re-parents, in shiboken's own bookkeeping, every wrapper it returns under
the wrapper it was called on. Two consequences, both measured in isolation and on the real dialog:

1. A child that already awaits `deleteLater` when such a walk runs keeps its wrapper after its destruction, with one
   reference no Python object holds (`gc.get_referrers` finds nothing; `shiboken6.dump` shows the C++ side deleted).
   The Settings dialog builds its initial tab during construction and retired that tab's placeholder with
   `removeWidget` + `deleteLater`; the shadow pass (`ui/widgets/control_shadow.py` `_style_scope`, a
   `findChildren(QWidget)` over the dialog) then ran before the deferred delete: one wrapper per Settings session,
   never freed. Neither `removeWidget` + `deleteLater` nor a dict holding the placeholder leaks on its own; only the
   walk over the pending child does.
2. A walk from a long-lived root pins every returned wrapper for that root's lifetime. The census walked
   `findChildren(QObject)` from the application, every display window and every top-level widget, so each widget
   layer the renewal retired stayed behind as invalid wrappers (offscreen with the live run's families and a
   Visualizer owner: 1,835 per exit with the walk, none without it). The valid count stayed flat because each census
   wrapped the new layer while the old one turned invalid.

## Fix

The dialog deletes the replaced placeholder at once (`shiboken6.delete`) and maps the tab key to the built tab, so no
walk can meet it pending. Whole-tree walks that must not have side effects use `qobject_descendants` (an iterative
`children()` walk, same objects and order, no re-parenting): the Settings destruction barriers (session and legacy
routes), the generation replacement's root collection and the round-trip census, which now keys native objects by
their C++ address. Offscreen after the fix: 0 wrappers of deleted objects per exit.

## Why it hid

The product's own share was one small wrapper per exit; the measuring tool multiplied it into a thousand-object
signature that looked like retained QML layers. The holder is invisible to `gc.get_referrers` (shiboken holds it from
C), the tree walks looked read-only, and the offscreen rigs never ran the census's walk.

## Lessons

- In PySide, `findChildren`/`findChild` are not read-only: never walk a whole tree with them from a long-lived root,
  and never while a child awaits `deleteLater`. Use `qobject_descendants` for whole-tree walks.
- A measurement must not create what it measures: before trusting a census delta, rerun the reproduction without the
  census's own walk.
- A wrapper with no Python referrers is held from C: `shiboken6.dump`, `createdByPython` and
  `tracemalloc.get_object_traceback` (started early) name it faster than referrer chains.
