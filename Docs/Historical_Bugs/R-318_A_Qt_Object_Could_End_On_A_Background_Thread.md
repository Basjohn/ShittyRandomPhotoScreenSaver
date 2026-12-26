# R-318: A Qt object could end on a background thread (2026-12-26)

**Status:** [~] fixed, waiting for the lead's review. The rule: `Docs/Guardrails.md`, "Every QObject has an owner that
ends it". Bar: `tests/test_qt_objects_end_on_their_thread.py`. The census: `tools/qt_garbage_census.py`.

## What was seen

One test process died of a corrupted heap (0xC0000374). Its dump shows `~QQmlEngine` under a garbage collection that ran
on a worker. The product was never seen to die of it, but it left objects of the same kind lying about.

## Cause

A `QObject` that Python made and that has no C++ parent is ended by Python. If it hangs in a reference cycle, the cyclic
collector ends it, and that runs on whichever thread allocated last. In hidden runs of the real owners 129 of 1,434
collections ran off the main thread: 125 on the Visualizer's logical thread, which the product runs in the engine
worker's own process, and 4 on the I/O pool and the settings writer. So it is rare in the app's main process (about one
in 330), but it happens. A timer, an engine or a component is then destroyed under the GUI thread's hands, and the
process dies some time later, somewhere else.

Measured with PySide 6.12.1, one object of each of 35 types collected on a worker:

- Destroyed on the worker: `QObject` and its subclasses, timers, threads, processes, animations, models, sockets,
  `QQmlEngine`, `QQmlComponent`, `QQuickRenderControl`, layouts, actions.
- Always handed to the main thread: `QWidget`, `QWindow`, `QQuickItem` and what derives from them.
- `obj.deleteLater()` called from Python gives the object to Qt at once and keeps its wrapper, so nothing need hold it
  until it is delivered. The first reading of the dump supposed the opposite. **A signal connected to `obj.deleteLater`
  does not**: that call runs in C++, and until the event loop comes round the object is still Python's.

## What the census found

It switches automatic collection off, collects by hand at every turn of the event loop with what is freed kept for a
look, and names each Qt object only the collector would have ended. About 790 existing tests were its drivers: Settings
round trips, Visualizer mode switches, both Studios, Guided Setup, Settings pages with popups, feed cards, the program's
end.

| What was left over | When | Mend |
|---|---|---|
| 15 `QQmlComponent`s of the display factory | every display generation replaced | children of their engine |
| The display manager's warm reporter, input watch and frame countdown | the same | children of the manager |
| A window edge's receiver (`_WindowEdge`) | every Visualizer route and background layer retired | no cycle any more; the route's close ends it, the application is its parent meanwhile |
| A Studio's controller, its bridge, its window owner, its shell's component | every Studio closed (Visualizer and Theme) | the bridge is the engine's child and ends after every binding, the controller is the bridge's, the window owner ends after its window |
| The shell's `QQmlEngine` | a Studio window destroyed by somebody else | released there too |
| The engine worker's beat engine | every session of the worker ended, or failed while being built | the session deletes it as its last step: no event loop runs there |
| A display's runtime | one display retires while the manager lives on | `deleteLater` was connected to its own signal; called from Python now |

Guided Setup, popups and feed cards left nothing. In the tools, the replay rig's factory and beat engines got an end as
well. What the census still names after the mends are stand-ins that tests make and never retire.

## The rule

`deleteLater()` called from Python is an owner: it hands the object to Qt at once, on whatever thread Python collects
next. A signal connected to `obj.deleteLater` is none. An object that no such call ends gets a C++ parent that lives as
long. A child of the application is owned but stays until the program ends, so whoever makes one closes it.

## What the audit found after the first mend (26 Dec)

- The first mend made a leak: a window edge's receiver is the application's child, and the background item only disarmed
  its own, so one stayed for every display and generation. It closes it with its layer. The census passes such an
  object, so a test counts them and another reads that every `_WindowEdge` has an owner that closes it.
- A Studio whose shell failed half built left its engine; and one that failed at a mode switch left its bridge, because
  the controller still believed that the shell before would end it.
- A Studio window destroyed by somebody else never let its viewport's native route go: its stream, its shared memory and
  its window edges stayed. The route's own close stopped half way besides, once its item was gone.
- Older ones of the kind: `RevealWatch` made a new class for every reveal, which Python keeps for good; the city
  lookup's signals and model ended on the lookup's thread when the page closed meanwhile; a capture scene's component.

## Lesson

A connection to `deleteLater` and a call of it are not the same thing. And one leak's old shape went with the mend: a
closure on the Studio controller's own signal kept the closed session for good until the controller itself had an end.

## Decided: no collection policy of our own (lead, 26 Dec)

Collecting on the main thread only would make the whole kind impossible: `RuntimeGCPolicy` would switch automatic
collection off and compare `gc.get_count()` with its thresholds at each turn of the main event loop. It is not wanted:
in the app's main process the case is rare now and guarded, and the change would lie in the code that has the frame-time
contracts. What was measured, for whoever asks again:

- The question costs 85 ns a turn.
- In four real runs (24 and 18 Dec, 48 to 122 s) a young collection came every 0.5 to 1.9 s and took 0.2 to 0.4 ms (1.1
  at most), a middle one 2 to 5 ms (7 at most), a full one 50 to 125 ms, once or never.
- Ten seconds of a busy GUI thread would hold back at most 40,000 objects, and the collection after them takes about 1
  ms (from a bench).
