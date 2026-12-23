# R-312: a layout load during a heavy compile froze or ended the saver (2026-12-23)

**Status:** fixed in the native core, ABI 88
(`native/core/src/{job_service,pipeline_prime,vulkan_context,pipeline_cache,
mode_content}.*`, `rendering/quick/bootstrap.py`). Regression: `tests/test_native_core_jobs.py`,
`tests/test_native_core_pipeline_cache.py`, `tests/test_native_warm_units.py`, `tests/test_quick_backend_owner.py`, and
`native/core/python/host_check.py --rounds kept` on the real driver.

## What was seen

Concrete Rain has two shaders that take NVIDIA's driver about 16 s each on a quiet machine and 30 s on a busy one. On a
first start the whole saver stood still twice, for 4 to 17 s: no wallpaper, no clock, no key. Loading a layout in that
time held the GUI thread for 10 to 24 s, and the app then ended with code 1 (`replacement_barrier_timeout`). In the
built Diagnostic a layout load ended it on a warm start too.

## Causes

1. **The end of a device waits for the driver.** The driver goes on optimising a heavy shader on threads of its own
   after `vkCreate*Pipelines` returned. `vkDestroyDevice` waits for them. Every window had its own device and destroyed
   it on the GUI thread, so closing a window waited for work that nobody needed at that moment, on a warm start as well.
2. **The render thread gave up on a compile that was running.** It waited 15 s for the job thread and then compiled the
   same shader again itself, inside the frame. A shader that takes 16 s always met that bound.
3. **One thread for everything.** The job thread compiled one shader after the other, and every picture's upload waited
   behind the one in hand. A new window began again.
4. **The barrier counted time that nobody could use.** Its 8 s ran out while the GUI thread stood still, and its timer
   came before the releases queued behind it.

## The wrong turns

- The hold was first put down to our own join of the job thread. Native call stacks taken during it showed
  `vkDestroyDevice` in the driver, and one of the driver's own threads compiling.
- Destroying the device on a thread of its own does not help: the Vulkan loader holds its lock meanwhile, so the next
  window's `vkCreateDevice` waits as well.
- The first cure (causes 1, 2 and 4) removed both freezes and looked finished by its numbers. The picture at the end of
  the run showed an empty card after 88 s: with nobody compiling the second shader in the frame any more, the two ran
  one after the other, and each layout load began them again. Cause 3 came from looking at that picture.

## The fix

- A closed window's device rests with its threads, shader cache and DLSS, and the next window takes it
  (`keepWindowDevice`, at most eight; hidden hosts too). A lost one is destroyed as before.
- Compiles run on up to three prime threads, each with its own QRhi, queue and cache file. Uploads never wait for them;
  the next window takes a running compile over and never starts it a second time.
- A card with one graphics queue (most AMD and Intel cards) compiles on its separate compute or transfer queues, with
  its uploads in the frame as before.
- The wait for a compile counts only time in which nothing compiles.
- The core's shader files are written when a window closes and only when something new was compiled, 32 MB each at most
  (one had reached 166 MB in under 20 hours of source runs).
- A barrier's bound that ends more than a second late begins anew (`engine/runtime_destruction.py::_bound_was_held`).

## Proof

Source Dashboard on the private desktop, every shader pack cold, other work on the machine, a layout load 24 s and 60 s
into the run (`.artifacts/evidence/display/d1_run/20261223_layout_freeze_*`):

| | Before (ABI 87) | ABI 88 |
|---|---|---|
| Longest frame while it compiles | 16.8 s | 0.49 s |
| Layout load during the compile | 24.4 s | 0.38 s |
| Layout load once compiled | 0.36 s | 0.33 s |
| First picture of Concrete Rain, no layout load | not measured | about 40 s (73 s with one thread) |
| First picture with the layout loads | about 70 s | about 40 s |

The process's memory peaks at about 2.5 GB while two such compiles run and falls to about 1.8 GB after.

This PC's card shown to the core as one with a single graphics queue (a harness switch): first picture after about 40 s,
the longest frame 0.5 s, a layout load during the compile 0.45 s.

## Open

No AMD or Intel card has been seen running this. A chip with one queue in all (some old Intel ones) still compiles in
the frame ([side defects](../Tasks/SideDefects.md)). The first start itself gets shorter with Concrete Rain's 6e (the
two shaders split) and with [shaders that prepare themselves](../Tasks/QoL.md).
