# Code audit, the native drawing core (24 December 2026)

Step 14b of the [live plan](../../Current_Plan.md), read at `d9f93a3f2`. It looks at `native/core/`, `native/spike_p1/`,
`rendering/native/` and how `engine/` and `rendering/quick/` hold the core. `native/audio` has its own reader. Reading
only: nothing was drawn, built or changed. It is evidence, not authority; what is built is decided by the lead.

**How a proof was made.** Every finding by hand in the source, with the calls that lead to it named, after an attempt to
refute it. One script over the tree lists who calls each of the module's 144 entries. "Product" means reachable from the
saver, the Dashboard or the Studio. Times are the ones the project measured itself; nothing here was timed.

**Sizes:** S up to half a day, M one to two days, L more. **Collides** names work under way in the same files.

## Being written

The first findings stand below; the table of everything, ranked by worth, comes with the last of them.

### F1. The watchlist's access violation in `test_concrete_rain_mode.py` is explained

- **Where:** `rendering/native/native_capture.py:425` (the default capture route asks for `diagnostic_warm_all(True)`),
  `native/core/src/mode_content.cpp` `warmStep` and `queuePrimes`, `native/core/src/host_adapter.cpp:1450` (a hidden
  host's frame has 60 s) and `:1477` (`close()` after a frame that ran past it).
- **Proof:** the Watchlist's numbers fit to the test. At the three commits of that afternoon the file held 46 tests, 8
  of them drawing through the core; eight failed and the rerun passed 46. With warm-all on, `warmStep` does not wait for
  the primes (`if (!all && primeHolds(...))`) and creates every pipeline inside the one hidden frame, while the prime
  threads compile the same shaders. R-312 measured 16 s for each of the two heavy shaders on a quiet machine and 30 s on
  a busy one, so a first run after a bake can pass 60 s. The host is then wedged, it is the one kept host of the process
  (`bootstrap.native_hidden_host`), and every later drawing test refuses. At the module's end `close()` lets go of the
  render thread, which is still inside the driver, and the process ends under it: an access violation with nothing in
  the event log. A second run finds the shaders in the driver's store and passes.
- **Still so:** yes. The cure of R-312 lets a still wait for its primes, and this route is the one that never waits. No
  product path: the Studio draws through a route without warm-all. Exposed are the tests and the tools on the default
  route (`tools/release_media.py`, `tools/_native_snapshot_capture.py`, `tools/bubble_particle_brightness_probe.py`).
- **What changes:** the capture route waits for the primes before it asks for its frame (it already has
  `core.wait_jobs_idle` at `:689`), so the frame only picks up finished pipelines. A wedged process ends at once
  (`os._exit` after its report) instead of unloading under the driver.
- **Gain:** no lost runs after a bake or a driver update; the Watchlist entry can be closed. **Risk:** low. **Size:** S.
  **Collides:** nothing.
