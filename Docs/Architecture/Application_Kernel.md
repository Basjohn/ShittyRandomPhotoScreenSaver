# What outlives the displays

Displays come and go during a run: a changed monitor, a layout edit, a Settings exit. Everything on this page is made
once a run and ended once. `tests/test_application_life_order.py` holds the order for every way out.

**The application kernel** (`engine/application_kernel.py`) is the plain object that holds it: settings, events,
threads, resources, worker processes, services, display power, running apps, pause owner, AUTO-PAUSE. `main` makes one
for a run and gives it to the engine, which reads them from it. Its module loads no display, picture, source or
transition (`tests/test_application_kernel.py`), so the player has a kernel without a screensaver (`main_player.py`,
in development: it starts one and ends it). `start()` makes
steps 3 to 7; `run()` holds the event loop and what must be true once it is left.


A running kernel does load `rendering.quick.widgets` (and with it Qt Quick), `rendering.transition_registry` and
`sources.rss.pools`: the settings manager and the stored theme read their definitions there.

## Made

| | What | Why there |
| --- | --- | --- |
| 1 | settings manager | first, so that sources and Interaction Mode are known; one a run |
| 2 | pause owner, AUTO-PAUSE | with the engine; they start nothing |
| 3 | events, resources, threads | the managers everything below is given |
| 4 | theme | before the first window |
| 5 | settings bridge | from here a changed setting is an event; its slot reads the event system late |
| 6 | worker processes' supervisor | starts none yet |
| 7 | display power, running apps, services | after the supervisor; a service is created by its first lease. The app itself is a generation (`APPLICATION_GENERATION`), admitted here and retired with the services: what belongs to no display leases on it |
| 8 | image bans, picture sources, displays, image workers | the engine's own |
| 9 | event-loop recorder (`--perf`), telemetry (`--usage`), tray icon (Interaction Mode) | the kernel's, asked for by `main` once the displays have started |
| 10 | link helper (`main`); memory policy and `--exit-after` (`run()`) | last before the event loop |

## Ended

**The end** (`ApplicationKernel.end`) is one fixed order, run once: sound analysis, telemetry, display power, running
apps, worker processes, the network fence, services, the app's own sounds, threads. No new network request may begin
once services give theirs up, and a service may still need the threads when it is retired. A sound that is still heard
fades, its engine is closed on one of the threads, and no new one is taken (`core/audio/app_sounds.py`).

| Way out | Order |
| --- | --- |
| Exit asked of the engine: tray, key, `--exit-after`, no display shows; paused, during a rebuild or after one | displays, the end, the event loop |
| Exit with Settings open | the session is given up without its closing work, then the same |
| Windows ends the session, or the loop is left in any other way | the event loop, then the end (the backstop) |
| The displays cannot be rebuilt | the event loop, then the end; code 1 when an old display could not be proven gone |
| Settings could not take the displays down | the services at once and told that the app breaks off (`retire(failed=True)`: the music plays on), the event loop with code 1, then the rest of the end |
| Failed start | the sign that a Screensaver runs, so that a waiting Dashboard goes on; then Settings alone opens. The rest goes with the process |

After the event loop and the end: memory policy, event-loop recorder. The settings bridge, AUTO-PAUSE and the resources
are not ended by a run: they go with the process. There is no other way out: a test that builds an engine ends it with
`stop` and `end` too (`tests/_engine_end.py`).

## Who else gives what

What shows something, today the screensaver engine, hands the kernel its own part and keeps the rest: pictures,
sources, rotation, image bans, transition history and layout pictures are the engine's.

- `start(on_display_power=...)`: hears the displays' power first and passes it on with `apply_display_power`, also in
  the middle of a rebuild: the displays that come start in the state that holds then. Without it the kernel applies it
  itself.
- `pause_owner.bind(...)`: what a pause stops.
- `start_usage_telemetry(resource_fields)`: what it holds, asked on a worker thread.
- `show_tray(open_settings, stop, restore)`: its ways for the icon's three commands.
- `run(stop, loop_left)`: its normal end, which calls `end()` once its windows are gone and then leaves the loop; and
  what must be let go when the loop is left without that.

A failed start calls `retire_running_apps()`. Only a run that shows pictures imports the engine.
