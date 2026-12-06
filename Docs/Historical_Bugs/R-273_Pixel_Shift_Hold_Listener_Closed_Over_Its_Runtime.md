# R-273 | The pixel-shift hold listener closed over its runtime on the runtime's own child: retired runtimes outlived their barrier

**Status:** fixed 6 Dec 2026, first by a teardown step (`ff3582676`), then for good without one (`b60dde32a`). Owners:
`rendering/quick/runtime.py` (the links), `rendering/quick/scene_controller.py` (`set_pixel_shift_hold_target`, held
by `weakref`). Regression bars: `tests/test_quick_backend_owner.py` (the exiting stop's destruction barrier completes)
and `tests/test_qtquick_auxiliary.py::test_the_pixel_shift_links_hold_neither_the_runtime_nor_its_auxiliary`. Rule:
`Spec.md` AC-10 and `Docs/Guardrails.md` (weak links).

## Symptom

After the Edit shift hold landed (`dff65e814`), the exiting stop's destruction barrier timed out with a
`QuickDisplayRuntime` still alive (`tests/test_quick_backend_owner.py` red).

## Cause

The runtime registered a listener on its scene controller: a lambda over the runtime, so Edit could hold the pixel
shift while a layout is saved. The scene controller is the runtime's Qt child and outlives the window's destruction.
The lambda made a reference cycle, runtime -> scene controller -> lambda -> runtime. The destruction barrier counts
on reference counting alone, so it waited until its timeout. The transition defer check was built the same way.

## Fix

The first fix cleared the listener when the window was destroyed. That worked, but it depended on a teardown step
that every path had to reach. The final fix stores no closure over the runtime: the scene holds the auxiliary owner
through `weakref.ref`, and the defer check reads the runtime through a weak reference. No teardown step is needed,
and the links cost nothing per frame.

## Why it hid

The feature worked, and nothing in the running app showed the cycle. Only the barrier, which refuses to wait on the
cycle collector, saw it, and only at an exiting stop.

## Lessons

- Never store a closure over an owner on that owner's own child. Hold the owner by `weakref`.
- A cleanup step that must run before release is a weaker fix than a link that cannot form a cycle.
- A small feature (holding a 1 px shift during a save) must not add a lifecycle risk. Weigh the link against the
  feature before adding it.
