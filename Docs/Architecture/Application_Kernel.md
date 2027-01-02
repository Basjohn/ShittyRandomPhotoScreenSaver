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

## The start and the end of a program

What the Screensaver, the Dashboard and the player set up before they show anything stands once, in
`engine/app_start.py`. `main.py` and `main_player.py` say what they are, decide what they run and call it. It loads no
engine and no source, and as it is imported neither Qt nor our logs. `tests/test_app_start.py` records the order from
the running programs.

| | Steps, in order |
| --- | --- |
| `before_qt()` | thread pools (numpy reads them as it is loaded), render loop and QML root (Qt does) |
| `AppStart(...)` | log folder, `--fresh`, logs, frame trace, Qt's messages, experiment flags, capture of crashes |
| `announce(...)` | the `[STARTUP]` line, the app's own sounds admitted, the source's commit |
| `make_application(...)` | scale rounding, graphics, the application, the screens followed before anyone asks them, names, icon, decode limit, picture threads, fonts |
| `smooth_timer()` | Windows' timer at 1 ms (`core/windows/timer_resolution.py`), for a run that draws |
| `end(code)` | timer, network, frame trace, settings, compiles left behind, Qt's messages, logs, capture of crashes |

- The two names of the application name the folder of the compiled pipelines: every program has the same.
- An end without `leave_compiles_behind` waits for the driver. It keeps the exit code it is told, so that is settled
  first.
- <a id="qt-before-our-logs"></a>**Qt is loaded before our logs,** in every program. Exit handlers run last registered
  first: ours, the [last act](../Historical_Bugs/R-314_A_Capture_Compiled_A_New_Program_Inside_One_Hidden_Frame.md) of a
  process that must not unload its libraries (`core/process_end.py`, it comes with the logs), then Qt's, which destroys
  the application. An import of the logs further up turned the last two round (audit of 2 January 2027), and Qt would
  have been taken down with the driver's threads still at work.
- What a program's own file keeps: its workers, which answer and return before any of this; its mode; the backend
  (`start_app_backend`, right before its first Qt Quick window); and that it does not quit with its last window.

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
