# R-284: The FEEDS parser child outlived every crashed saver (no parent watch outside `BaseWorker`)

Status: Fixed, merged 12 Dec. Found after R-283's crashed runs (12 Dec).

## Symptom

After two of R-283's access violations, two idle `python.exe` children (15 and 31 MB) were still alive 32 and 78
minutes later. Nothing logged them, nothing reaped them, and every crashing run could add one more.

## Evidence

A small supervised parent (the saver's shape: a real `ProcessSupervisor` with IMAGE, IMAGE_PREFETCH and VISUALIZER,
plus a `FeedParseProcess` that had parsed one document) was hard-killed (TerminateProcess) on `c20fca352`:
- the three supervisor roles ended within 0.1 s (R-91's check: a zero-timeout `parent.is_alive()` after every empty
  100 ms queue poll);
- the FEEDS parser's `ProcessPoolExecutor` child (about 33 MB) was still alive minutes later.

## Cause

R-91 (Sept) put the parent watch into `BaseWorker` only. The FEEDS parser came later as a stdlib
`ProcessPoolExecutor` (`core/feeds/process_parser.py`, spawn context). Its child loops in
`concurrent.futures.process._process_worker`, blocked in `call_queue.get(block=True)` with no timeout and no hook, so
a parent that dies without `shutdown()` leaves it waiting forever. `daemon=True` and the executor's own shutdown both
run only on the parent's normal exit. R-91's guardrail ("child processes must detect parent death themselves") was
written as a fact about one class, not enforced for every child.

Beside it: R-91's watch was a polling timer (10 wake-ups a second per idle worker, AC-13).

## Fix

One watch for every multiprocessing child, `core/process/parent_watch.py`, on
`multiprocessing.parent_process().sentinel` (both platforms, every start method):
- `BaseWorker` blocks on its request pipe and the sentinel together (`multiprocessing.connection.wait`, no timeout).
  On the sentinel it cancels the response queue's feeder join (this process holds that pipe's read end too, so a
  full pipe would never break), runs its cleanup and exits. Idle workers no longer wake at all.
- The parser pool gets `exit_with_parent` as its `initializer`: one daemon thread blocks on the sentinel and calls
  `os._exit(0)`.
- `core/process/__init__.py` resolves `ProcessSupervisor` lazily, so the parser child importing the watch does not
  load the supervisor (about 150 ms of imports).
- No Windows Job object: decision and reasons in `Spec.md` → Lifecycle → Worker processes die with their parent.

## Regression coverage

`tests/test_worker_parent_death.py` with `tests/_supervised_parent_probe.py`: the supervised parent above is hard-killed
and every child must end within 5 s. Negative control: the same parent with the watch disabled in its children only;
all four outlive the bound. Before the fix the first test fails on the parser child.

## Guardrail

Every multiprocessing child uses `parent_watch` (its own loop: `ParentWatch.wait_for`; a stdlib loop:
`exit_with_parent`). A new kind of child is not done until it is in the probe.

The 12 Dec wide gate found the parent watch's daemon thread against the threading policy
(`tests/unit/test_policy_compliance.py`): the relevant set had not included the policy test. It is exempted there with
its reason (no ThreadManager in a stdlib pool child, and the thread holds nothing).
