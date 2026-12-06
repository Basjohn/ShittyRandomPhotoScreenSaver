# R-272 | Deadlines fenced by a token but never cancelled stayed pending: one more QTimer per Settings exit

**Status:** fixed 6 Dec 2026 (`c020d12bd` Reddit and Friend Pulse, `35390dfc5` Weather and the static guards, rule
`cb88e7c7d` in `Spec.md` AC-10). Found by the L6-r round-trip census (`1c007d9c6` names the single-shot callbacks
still pending at each exit). Owners: `widgets/reddit_runtime.py` (`_due_handle`, `_cancel_due_timer`),
`widgets/friend_pulse_runtime.py` (`_due_cancel`, `_cancel_due`), `widgets/weather_runtime.py`. Regression bars:
`tests/test_reddit_runtime.py::test_reddit_stop_cancels_its_pending_due_timer_so_restarts_never_stack_them`,
`tests/test_friend_pulse_runtime.py::test_a_renewed_lease_cancels_the_shared_owners_superseded_deadline`,
`tests/test_weather_runtime.py`, and `tests/test_lifecycle_hygiene_guards.py` (no raw delayed `QTimer.singleShot`
outside the allowlist; no token bump beside a dropped `single_shot` handle). Evidence:
`.artifacts/evidence/visualizers/extruded_bubble/live_check/20261206_settings_l6r_census3` .. `census5`.

## Symptom

The native census counted one or two more QTimers after every warm Settings exit. They were parented to the
application, so they had no owner chain the census could name.

## Cause

The widgets schedule their next refresh (6 min, 15 min) with `ThreadManager.single_shot` and invalidate it with a
token: a superseded deadline fires, sees a stale token and does nothing. That was safe while every Settings exit
replaced the display generation, because the generation edge `cancel_scheduled_single_shots` cancelled everything the
old generation had scheduled. The gentle partial rebuild renews the widgets *inside* generation 0, so that edge never
runs on a kept close. Each exit left the old deadline pending until it expired, as a QTimer holding its closure.
Friend Pulse's closure also held its owner.

## Fix

Each owner keeps the `single_shot` handle and cancels it wherever it bumps the token (stop, retire, reconfigure,
reschedule). Friend Pulse's deadline reaches its owner through a weak reference. AC-10 now states "cancel, never
only fence", and the hygiene guard fails a token bump beside a dropped handle.

## Why it hid

- The fence made every stale deadline harmless when it fired, so nothing misbehaved. The only cost was a timer and a
  closure kept alive for up to 15 minutes.
- Unit tests ran with the generation edge, which cancelled everything.
- The census saw the timers only as anonymous QTimers under the application. Naming them took the runner-only
  single-shot tracer (`1c007d9c6`).

## Lessons

- A token or serial fence protects correctness, not resources. Cancel the handle where the token moves.
- When a lifecycle change removes an edge (here, the generation replacement on a Settings exit), list everything that
  relied on that edge.
- Long deadlines are the ones that pile up. A delay of a second or more must keep its handle.
