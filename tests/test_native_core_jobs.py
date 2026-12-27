"""N3.8, D9's job service: its latch and cancellation, GPU-free (``native/core/src/job_service.h``).

Two parts:

- On the built module (``release/native_module``; the module is compiled only on GitHub, so without it these skip and
  say so): ``job_service_self_test`` runs the product's ``JobService`` (its own thread, queue, park, latch,
  cancellation, release and teardown) over a scripted backend whose "GPU wait" the script holds and releases and whose
  next upload or set-up it can fail. Each case has its twin that differs in the one step the case is about (a job not
  cancelled publishes; a job cancelled while queued never runs, one cancelled while running drops its output, one
  cancelled after it published hands it back; a failed job keeps its pixels, a published one drops them; a job wakes
  the parked thread, rest does not).
- Without the module: the Python face's reading of the counts the destruction barrier waits for
  (``NativeCore.pending_native_work``), over a stand-in module.

The drawn proof is ``native/core/python/job_service_check.py`` (real photos, the hidden host, both backends).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT

needs_module = pytest.mark.skipif(
    not BUILT,
    reason=NOT_BUILT,
)


@pytest.fixture(scope="module")
def core():
    return loader.load(MODULE_DIR)


def _run(core, steps: list[dict]) -> dict:
    before = core.job_counts()
    result = core.job_service_self_test(steps)
    assert "error" not in result, result
    result["before"] = before
    return result


def _own(result: dict, counts: dict, key: str) -> int:
    """How many of ``key`` this run made itself. The counts are the whole process's, and a window or hidden host closed
    earlier in it leaves its device at rest with its service, its threads and its last pictures (``keepWindowDevice``,
    ABI 88)."""
    return counts[key] - result["before"][key]


def _step(result: dict, index: int) -> dict:
    return result["steps"][index]


def _final(result: dict) -> dict:
    return result["steps"][-1]


# --------------------------------------------------------------------------------------------- on the built module


@needs_module
def test_a_job_publishes_once_and_its_output_is_released_on_the_job_thread(core):
    result = _run(core, [
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "release", "name": "a"},
        {"op": "wait_idle"},
    ])
    published, released = _step(result, 1), _step(result, 3)
    assert published["idle"] is True
    assert published["jobs"]["a"]["state"] == "done"
    assert published["jobs"]["a"]["pixels_held"] is False          # the job dropped the core's copy once recorded
    assert published["notified"] == 1                               # the latch's edge, once
    assert published["service"]["images"] == 1 and _own(result, published["counts"], "job_images") == 1
    assert released["service"]["images"] == 0 and released["service"]["destroyed"] == 1
    assert _own(result, released["counts"], "job_images") == 0 and released["counts"]["job_releases_pending"] == 0
    # The service's own thread did the work, never with a Python thread state.
    assert released["service"]["thread_calls"] > 0
    assert released["service"]["thread_calls_with_python_thread_state"] == 0
    assert released["service"]["thread_calls_on_gui_thread"] == 0



# PrimeState (pipeline_prime.h), as the self-test reports a batch's units.
PENDING, RUNNING, PRIMED, ABANDONED = 0, 1, 2, 5


@needs_module
def test_a_gone_windows_work_goes_and_the_service_serves_the_next_window(core):
    """ABI 88: the device outlives its window (keepWindowDevice), so its service lets go of what was the window's."""
    steps = [
        {"op": "submit", "name": "shown"},
        {"op": "wait_idle"},
        {"op": "hold"},
        {"op": "submit", "name": "running"},
        {"op": "wait_entered", "count": 2},
        {"op": "submit", "name": "queued"},
        {"op": "window_gone", "wait_ms": 50},
        {"op": "go"},
        {"op": "wait_idle"},
        {"op": "submit", "name": "next"},
        {"op": "wait_idle"},
    ]
    result = _run(core, steps)
    gone, rested, after = _step(result, 6), _step(result, 8), _final(result)
    assert gone["kept"] is True and gone["free_for_a_window"] is False      # its upload still waits for the "GPU"
    assert gone["counts"]["job_releases_pending"] == 0                       # no destruction barrier waits for it
    assert {name: rested["jobs"][name]["state"] for name in ("running", "queued")} == {
        "running": "cancelled", "queued": "abandoned"}
    assert rested["service"]["images"] == 0 and _own(result, rested["counts"], "job_images") == 0
    assert rested["free_for_a_window"] is True and rested["service"]["backend"]["saves"] == 1
    assert after["jobs"]["next"]["state"] == "done" and after["service"]["images"] == 1
    assert after["service"]["backend"]["set_ups"] == 1 and after["service"]["backend"]["torn_down"] is False
    # The control: no window went, so everything it asked for is published and held.
    held = _final(_run(core, [step for step in steps[:9] if step["op"] != "window_gone"]))
    assert held["service"]["images"] == 3 and held["service"]["backend"]["saves"] == 0


@needs_module
def test_a_window_leaves_while_a_unit_compiles_without_waiting_for_it(core):
    result = _run(core, [
        {"op": "hold"},
        {"op": "submit_primes", "name": "scene", "units": 3},
        {"op": "wait_entered", "count": 1},
        {"op": "window_gone", "wait_ms": 20000},
        {"op": "go"},
        {"op": "wait_idle"},
    ])
    gone, rested = _step(result, 3), _final(result)
    assert gone["kept"] is True and gone["waited_ms"] < 5000
    assert gone["primes"]["scene"] == [RUNNING, ABANDONED, ABANDONED]
    assert gone["free_for_a_window"] is False                                # without prime threads: another device
    assert rested["primes"]["scene"] == [PRIMED, ABANDONED, ABANDONED] and rested["free_for_a_window"] is True


@needs_module
def test_a_waiting_units_clock_stands_while_one_compiles(core):
    """``ModeContent::primeHolds`` gives up on a unit only after a time in which nothing compiled: a slow compile was
    begun again on the render thread before (Concrete Rain's 16 s, 23 Dec)."""
    result = _run(core, [
        {"op": "rest", "ms": 1500},                                          # the clock may start with the process
        {"op": "idle_prime", "since_ms": 1000},                              # the control: nothing ever compiled
        {"op": "hold"},
        {"op": "submit_primes", "name": "scene", "units": 1},
        {"op": "wait_entered", "count": 1},
        {"op": "idle_prime", "since_ms": 1000},
        {"op": "go"},
        {"op": "wait_idle"},
        {"op": "idle_prime", "since_ms": 1000},
    ])
    assert _step(result, 1)["idle_ms"] == 1000
    assert _step(result, 5)["idle_ms"] == 0
    assert _final(result)["idle_ms"] < 900                                   # from the compile's end, not the wait's


@needs_module
def test_units_compile_several_at_once_and_no_upload_waits_for_them(core):
    """The prime threads (23 Dec: Concrete Rain's two shaders of 32 and 30 s ran one after the other, every picture's
    upload behind them)."""
    steps = [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_primes", "name": "scene", "units": 5},
        {"op": "wait_entered", "count": 3},
        {"op": "submit", "name": "photo"},
        {"op": "wait_entered", "count": 4},
        {"op": "rest", "ms": 100},
        {"op": "go_primes"},
        {"op": "wait_idle"},
        {"op": "stop"},
    ]
    result = _run(core, steps)
    during, rested, ended = _step(result, 6), _step(result, 8), _final(result)
    assert during["primes"]["scene"] == [RUNNING, RUNNING, RUNNING, PENDING, PENDING]
    assert during["service"]["primes"]["compiling"] == 3
    assert during["jobs"]["photo"]["state"] == "done"                        # published while three units compile
    assert rested["primes"]["scene"] == [PRIMED] * 5 and rested["service"]["backend"]["most_at_once"] == 3
    assert _own(result, during["counts"], "job_threads") > 0
    assert ended["service"]["backend"]["prime_tear_downs"] == 3
    assert _own(result, ended["counts"], "job_threads") == 0
    # The control: without prime threads the job thread compiles one, and the picture waits for it.
    alone = _run(core, [{"op": "hold_primes"}, steps[2], {"op": "wait_entered", "count": 1}, steps[4], steps[6]])
    assert _final(alone)["primes"]["scene"] == [RUNNING] + [PENDING] * 4
    assert _final(alone)["jobs"]["photo"]["state"] == "queued"


@needs_module
def test_the_next_window_takes_over_a_compile_under_way(core):
    """A layout loaded while the scene compiles: the device is the next window's at once, and the shaders the last
    window's unit still compiles are waited for, never compiled a second time beside it."""
    result = _run(core, [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_primes", "name": "gone", "keys": [11, 12]},
        {"op": "wait_entered", "count": 2},
        {"op": "window_gone", "wait_ms": 20000},
        {"op": "submit_primes", "name": "next", "keys": [11, 12, 13]},
        {"op": "wait_entered", "count": 3},
        {"op": "rest", "ms": 100},
        {"op": "go_primes"},
        {"op": "wait_idle"},
    ])
    gone, during, rested = _step(result, 4), _step(result, 7), _final(result)
    assert gone["kept"] is True and gone["free_for_a_window"] is True and gone["waited_ms"] < 5000
    assert during["primes"]["next"] == [PENDING, PENDING, RUNNING]           # 13 alone: the others compile already
    assert rested["primes"] == {"gone": [PRIMED, PRIMED], "next": [PRIMED] * 3}
    assert rested["service"]["backend"]["compiled_twice_at_once"] == 0
    assert rested["service"]["backend"]["prime_saves"] == 2                  # the last window's two, each once its compile ended


@needs_module
def test_the_job_thread_compiles_when_no_prime_thread_can_be_set_up(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 2, "fail": True},
        {"op": "submit_primes", "name": "scene", "units": 4},
        {"op": "wait_idle"},
    ])
    end = _final(result)
    assert end["idle"] is True and end["primes"]["scene"] == [PRIMED] * 4
    assert [thread["ended"] for thread in end["service"]["primes"]["threads"]] == [True, True]


@needs_module
def test_a_device_with_one_graphics_queue_compiles_off_the_frame_and_uploads_in_it(core):
    """AMD's and Intel's graphics family usually has one queue: the prime threads work, no job thread is ever started,
    an upload is refused (its consumer runs the in-frame form), and units no thread can compile are given back at once."""
    alone = {"op": "prime_threads", "count": 2, "uploads": False}
    units = {"op": "submit_primes", "name": "scene", "units": 4}
    result = _run(core, [alone, units, {"op": "submit", "name": "photo"}, {"op": "wait_idle"}])
    end = _final(result)
    assert end["primes"]["scene"] == [PRIMED] * 4 and end["service"]["started"] is False
    assert _step(result, 2)["submitted"] is False and end["counts"]["jobs_queued"] == 0
    failed = _final(_run(core, [{**alone, "fail": True}, units, {"op": "wait_idle"}]))
    assert failed["idle"] is True and failed["primes"]["scene"] == [ABANDONED] * 4
    assert failed["service"]["started"] is False


def _listed(step: dict, name: str = "list") -> list[str]:
    return [recipe["state"] for recipe in step["lists"][name]["recipes"]]


@needs_module
def test_a_list_never_takes_the_last_free_thread(core):
    """ABI 92: a list of recipes compiles on what a scene leaves free, and the next scene finds a thread at once."""
    steps = [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3, 4]},
        {"op": "wait_entered", "count": 2},
        {"op": "submit_primes", "name": "scene", "keys": [11]},
        {"op": "wait_entered", "count": 3},
        {"op": "go_primes"},
        {"op": "wait_idle"},
    ]
    result = _run(core, steps)
    during, rested = _step(result, 5), _final(result)
    assert during["primes"]["scene"] == [RUNNING]                             # the thread the list left
    assert _listed(during) == ["running", "running", "waiting", "waiting"]
    assert rested["idle"] is True and _listed(rested) == ["made"] * 4 and rested["lists"]["list"]["left"] == 0
    assert rested["service"]["lists"]["made"] == 4
    # The control: a scene's own units take every thread there is.
    own = [steps[0], steps[1], {"op": "submit_primes", "name": "scene", "units": 4}, {"op": "wait_entered", "count": 3}]
    assert _final(_run(core, own))["primes"]["scene"] == [RUNNING] * 3 + [PENDING]
    # One thread is always the last free one: such a window takes no list, and compiles none of it.
    refused = _final(_run(core, [{"op": "prime_threads", "count": 1}, steps[2], {"op": "rest", "ms": 100}]))
    assert _listed(refused) == ["waiting"] * 4 and refused["service"]["primes"]["threads"] == []
    assert _step(_run(core, [{"op": "prime_threads", "count": 1}, steps[2]]), 1)["submitted"] is False


@needs_module
def test_a_scene_goes_before_a_list(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 2},
        {"op": "hold_primes"},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3]},
        {"op": "wait_entered", "count": 1},
        {"op": "submit_primes", "name": "scene", "keys": [11, 12, 13, 14]},
        {"op": "wait_entered", "count": 2},
        {"op": "go_primes"},
        {"op": "wait_idle"},
    ])
    order = _final(result)["service"]["backend"]["compiled"]
    assert order[:2] == [1, 11] and sorted(order[2:5]) == [12, 13, 14] and order[5:] == [2, 3]
    assert _listed(_final(result)) == ["made"] * 3


@needs_module
def test_a_list_waits_for_its_shaders_where_they_compile_already(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_primes", "name": "scene", "keys": [7]},
        {"op": "wait_entered", "count": 1},
        {"op": "submit_list", "name": "list", "keys": [7, 8]},
        {"op": "wait_entered", "count": 2},
        {"op": "go_primes"},
        {"op": "wait_idle"},
    ])
    assert _listed(_step(result, 5)) == ["waiting", "running"]
    assert _step(result, 5)["packs_held"]["list"] == 0                        # both had found their shaders
    assert _listed(_final(result)) == ["made", "made"]
    assert _final(result)["service"]["backend"]["compiled_twice_at_once"] == 0


@needs_module
@pytest.mark.parametrize("end", [{"op": "drop_list", "name": "list"}, {"op": "window_gone", "wait_ms": 20000}],
                         ids=["its owner", "its window"])
def test_a_dropped_list_ends_with_what_runs(core, end):
    result = _run(core, [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3, 4, 5]},
        {"op": "wait_entered", "count": 2},
        end,
        {"op": "go_primes"},
        {"op": "wait_idle"},
        {"op": "submit_list", "name": "next", "keys": [3]},
        {"op": "wait_idle"},
    ])
    assert _listed(_step(result, 4)) == ["running"] * 2 + ["dropped"] * 3
    assert _step(result, 3)["packs_held"]["list"] == 3 and _step(result, 4)["packs_held"]["list"] == 0
    assert _listed(_final(result)) == ["made"] * 2 + ["dropped"] * 3
    assert _listed(_final(result), "next") == ["made"]                        # and the service takes another
    assert sorted(_final(result)["service"]["backend"]["compiled"]) == [1, 2, 3]


@needs_module
def test_a_list_says_of_each_recipe_what_came_of_it(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 2},
        {"op": "submit_list", "name": "list", "unread": 1, "keys": [0, 5]},
        {"op": "wait_idle"},
        {"op": "submit_list", "name": "unread", "unread": 2},
    ])
    end = _final(result)
    assert _listed(end) == ["skipped", "skipped", "made"]
    assert "its key was made of" in end["lists"]["list"]["recipes"][0]["why"]
    assert end["lists"]["list"]["recipes"][1]["why"] == "scripted: no pack holds its code"
    assert {key: end["service"]["lists"][key] for key in ("made", "skipped", "failed", "waiting")} == {
        "made": 1, "skipped": 1, "failed": 0, "waiting": 0}
    assert end["submitted"] is True and _listed(end, "unread") == ["skipped"] * 2
    # No thread can be set up: the list is given back, never left waiting.
    dead = _final(_run(core, [{"op": "prime_threads", "count": 2, "fail": True},
                              {"op": "submit_list", "name": "list", "keys": [1, 2]}, {"op": "wait_idle"}]))
    assert dead["idle"] is True and _listed(dead) == ["dropped"] * 2


@needs_module
def test_a_listed_compile_the_driver_refuses_ends_alone(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 2},
        {"op": "refuse_prime", "key": 2},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3]},
        {"op": "wait_idle"},
    ])
    end = _final(result)
    assert _listed(end) == ["made", "failed", "made"]
    assert [recipe["why"] for recipe in end["lists"]["list"]["recipes"]] == ["", "scripted: the driver refused it", ""]
    assert (end["service"]["lists"]["made"], end["service"]["lists"]["failed"]) == (2, 1)


@needs_module
def test_what_the_lists_needed_goes_once_none_waits(core):
    """ABI 93: a compile thread holds a device of its own for them, and gives it back at rest."""
    steps = [
        {"op": "prime_threads", "count": 2},
        {"op": "hold_primes"},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3]},
        {"op": "wait_entered", "count": 1},
        {"op": "go_primes"},
        {"op": "wait_idle"},
        {"op": "rest", "ms": 100},
    ]
    result = _run(core, steps)
    assert _step(result, 3)["service"]["backend"]["list_ends"] == 0           # while it waits
    rested = _step(result, 5)["service"]["backend"]["list_ends"]
    assert 1 <= rested <= 2                                                   # each thread that took one, once
    assert _final(result)["service"]["backend"]["list_ends"] == rested and _final(result)["wakeups_during_rest"] == 0
    # The control: a scene's own units leave nothing of the kind.
    own = [*steps[:2], {"op": "submit_primes", "name": "scene", "units": 3}, *steps[3:6]]
    assert _final(_run(core, own))["service"]["backend"]["list_ends"] == 0


@needs_module
def test_a_lost_devices_service_is_not_kept(core):
    result = _run(core, [
        {"op": "lose_device"},
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "window_gone"},
    ])
    assert _final(result)["kept"] is False and _final(result)["free_for_a_window"] is False


@needs_module
def test_a_job_cancelled_while_queued_never_runs(core):
    result = _run(core, [
        {"op": "hold"},
        {"op": "submit", "name": "a"},
        {"op": "wait_entered", "count": 1},
        {"op": "submit", "name": "b"},
        {"op": "cancel", "name": "b"},
        {"op": "go"},
        {"op": "wait_idle"},
    ])
    assert _step(result, 2)["entered"] is True
    assert _step(result, 4)["result"] == "pending"
    end = _final(result)
    assert end["jobs"]["a"]["state"] == "done"                      # its twin, not cancelled, published
    assert end["jobs"]["b"]["state"] == "cancelled"
    assert end["jobs"]["b"]["pixels_held"] is False                 # a cancelled queued job's copy goes at once
    assert end["service"]["backend"]["uploads"] == 1                # b never ran
    assert end["service"]["cancelled"] == 1 and end["notified"] == 1


@needs_module
def test_a_job_cancelled_while_running_drops_its_output_on_its_own_thread(core):
    result = _run(core, [
        {"op": "hold"},
        {"op": "submit", "name": "a"},
        {"op": "wait_entered", "count": 1},
        {"op": "cancel", "name": "a"},
        {"op": "go"},
        {"op": "wait_idle"},
    ])
    assert _step(result, 3)["result"] == "pending"
    end = _final(result)
    assert end["jobs"]["a"]["state"] == "cancelled"
    assert end["service"]["backend"]["uploads"] == 1                # it ran (its "GPU work" completed)
    assert end["service"]["images"] == 0 and end["service"]["destroyed"] == 1
    assert end["service"]["published"] == 0 and end["notified"] == 0   # never published, the item never asked
    assert _own(result, end["counts"], "job_images") == 0


@needs_module
def test_a_job_cancelled_after_it_published_hands_its_output_back(core):
    result = _run(core, [
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "cancel", "name": "a"},                              # the consumer then releases it (never sampled)
        {"op": "wait_idle"},
    ])
    assert _step(result, 2)["result"] == "published"
    end = _final(result)
    assert end["jobs"]["a"]["state"] == "done"
    assert end["service"]["images"] == 0 and end["service"]["destroyed"] == 1
    # Control: the same job not handed back keeps its output.
    kept = _run(core, [{"op": "submit", "name": "a"}, {"op": "wait_idle"}])
    assert _final(kept)["service"]["images"] == 1


@needs_module
def test_a_failed_job_keeps_its_pixels_for_the_in_frame_form(core):
    result = _run(core, [
        {"op": "fail_next"},
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "take_pixels", "name": "a"},
        {"op": "submit", "name": "b"},
        {"op": "wait_idle"},
        {"op": "take_pixels", "name": "b"},
    ])
    failed = _step(result, 2)
    assert failed["jobs"]["a"]["state"] == "failed" and failed["jobs"]["a"]["error"]
    assert failed["notified"] == 1                                  # a failure is an edge too: the item commits
    assert _step(result, 3)["pixels"] is True                       # the in-frame form has what it needs
    assert _step(result, 5)["jobs"]["b"]["state"] == "done"        # the service itself did not fail
    assert _step(result, 6)["pixels"] is False                      # control: a published job dropped them


@needs_module
def test_a_service_that_cannot_be_set_up_fails_closed(core):
    result = _run(core, [
        {"op": "fail_setup"},
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "submit", "name": "b"},
    ])
    after = _step(result, 2)
    assert after["jobs"]["a"]["state"] == "failed"
    assert after["service"]["failed"] is True
    assert _step(result, 3)["submitted"] is False                   # every later job runs in the frame


@needs_module
def test_a_device_lost_during_an_upload_fails_the_job_and_the_service_closed(core):
    # Audit N38 L1: the upload's completion edge found the device lost. The job never publishes (Qt would import an
    # image whose upload never completed) and every later job runs in the frame.
    result = _run(core, [
        {"op": "lose_device"},
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "submit", "name": "b"},
    ])
    lost = _step(result, 2)
    assert lost["jobs"]["a"]["state"] == "failed" and "lost" in lost["jobs"]["a"]["error"]
    assert lost["service"]["published"] == 0 and _own(result, lost["counts"], "job_images") == 0
    assert lost["service"]["failed"] is True
    assert _step(result, 3)["submitted"] is False
    # Control: an ordinary upload failure fails the job only (the service goes on: the failed-job case above).


@needs_module
def test_a_job_thread_that_cannot_start_fails_the_service_closed(core):
    # Audit N38 L3: Qt only warns when a thread does not start. Nothing may stay queued that no thread runs: the job is
    # refused (its consumer runs the in-frame form) and so is every later one.
    result = _run(core, [
        {"op": "fail_thread_start"},
        {"op": "submit", "name": "a"},
        {"op": "submit", "name": "b"},
        {"op": "release", "name": "a"},
    ])
    assert _step(result, 1)["submitted"] is False and _step(result, 2)["submitted"] is False
    end = _final(result)
    assert end["service"]["failed"] is True
    assert end["counts"]["jobs_queued"] == 0 and end["counts"]["job_releases_pending"] == 0
    assert end["service"]["set_up_error"]
    # Control: without the failed start the same job is queued and runs.
    ran = _run(core, [{"op": "submit", "name": "a"}, {"op": "wait_idle"}])
    assert _step(ran, 0)["submitted"] is True and _final(ran)["jobs"]["a"]["state"] == "done"


@needs_module
def test_a_job_thread_that_cannot_start_gives_the_waiting_units_back(core):
    """The failed start closes the service for the prime threads too: a unit none of them has taken yet goes back to its
    content, which creates it in the frame at once. It stayed pending before, and the content waited 15 s for it."""
    result = _run(core, [
        {"op": "prime_threads", "count": 2},
        {"op": "hold_primes"},
        {"op": "submit_primes", "name": "scene", "units": 4},
        {"op": "wait_entered", "count": 2},
        {"op": "fail_thread_start"},
        {"op": "submit", "name": "photo"},
    ])
    assert _step(result, 3)["primes"]["scene"] == [RUNNING, RUNNING, PENDING, PENDING]
    assert _final(result)["submitted"] is False
    assert _final(result)["primes"]["scene"] == [RUNNING, RUNNING, ABANDONED, ABANDONED]
    assert result["final_stop"]["thread_started"] is True      # it was tried; the two units under way end with the stop


@needs_module
def test_the_state_reads_only_the_running_jobs_constant_fields(core):
    # Audit N38 L2: while the job thread may be writing a job's error, times and output, another thread's state reads
    # its constant fields and its atomic state only.
    result = _run(core, [
        {"op": "hold"},
        {"op": "submit", "name": "a"},
        {"op": "wait_entered", "count": 1},
        {"op": "running_state"},
        {"op": "go"},
        {"op": "wait_idle"},
    ])
    assert sorted(_step(result, 3)["running_keys"]) == ["generation", "mips", "name", "size", "state"]
    assert _final(result)["jobs"]["a"]["state"] == "done"


@needs_module
def test_a_windows_frame_is_counted_once_whatever_number_of_drivers_sees_it(core):
    # Audit N38 M1: two drivers on one window (a second host, or one detached and not yet released) counted each frame
    # twice, and a retired image was released a frame early ([1, 2, 3, 4] before the fix).
    result = json.loads(core.module.window_edges_self_test())
    assert result == {"edges": [1, 1, 2, 2], "total": 2}


@needs_module
def test_the_lost_texture_listener_goes_with_the_owners_retire(core, qt_app):
    # Audit N38 L4: no lost edge reaches a retired owner, and the core holds no reference to it after its retire.
    from PySide6.QtQuick import QQuickItem

    parent = QQuickItem()
    mode = core.mode(parent)
    try:
        mode.on_textures_lost(lambda names: None)
        assert mode.state()["textures_lost_listener"] is True          # the control: set until the retire
        mode.retire()
        assert mode.state()["textures_lost_listener"] is False
    finally:
        mode.composite.destroy()


@needs_module
def test_stop_abandons_the_job_in_flight_and_the_queue_and_joins(core):
    result = _run(core, [
        {"op": "hold"},
        {"op": "submit", "name": "a"},
        {"op": "wait_entered", "count": 1},
        {"op": "submit", "name": "b"},
        {"op": "stop"},
    ])
    end = _final(result)
    assert end["jobs"]["a"]["state"] == "abandoned"                 # its "GPU wait" ended after the stop: dropped
    assert end["jobs"]["b"]["state"] == "abandoned"
    assert end["stop"]["abandoned"] == 2 and end["stop"]["images_left"] == 0
    assert end["stop"]["published"] == 0 and end["notified"] == 0
    assert end["submit_after_stop"] is False
    assert end["service"]["backend"]["torn_down"] is True
    after = result["counts_after"]
    assert _own(result, _step(result, 2)["counts"], "job_threads") > 0
    assert _own(result, after, "job_threads") == 0 and _own(result, after, "job_services") == 0
    assert _own(result, after, "job_images") == 0 and after["jobs_queued"] == 0 and after["jobs_running"] == 0


@needs_module
def test_a_stop_ends_what_a_list_compiles_and_drops_the_rest(core):
    result = _run(core, [
        {"op": "prime_threads", "count": 3},
        {"op": "hold_primes"},
        {"op": "submit_list", "name": "list", "keys": [1, 2, 3, 4, 5]},
        {"op": "wait_entered", "count": 2},
        {"op": "stop"},
    ])
    held, end = _step(result, 3), _final(result)
    assert _listed(held) == ["running"] * 2 + ["waiting"] * 3
    assert _listed(end) == ["made"] * 2 + ["dropped"] * 3 and end["packs_held"]["list"] == 0
    assert sorted(end["service"]["backend"]["compiled"]) == [1, 2]
    assert _own(result, held["counts"], "job_threads") > 0
    assert _own(result, result["counts_after"], "job_threads") == 0


@needs_module
def test_the_parked_thread_never_wakes_at_rest(core):
    result = _run(core, [
        {"op": "submit", "name": "a"},
        {"op": "wait_idle"},
        {"op": "rest", "ms": 300},
        {"op": "submit", "name": "b"},
        {"op": "wait_idle"},
    ])
    assert _step(result, 2)["wakeups_during_rest"] == 0
    # Control: a job wakes it.
    assert _final(result)["service"]["wakeups"] > _step(result, 2)["service"]["wakeups"]


@needs_module
def test_a_service_with_no_job_starts_no_thread(core):
    result = _run(core, [{"op": "state"}])
    assert _final(result)["service"]["started"] is False
    assert _own(result, _final(result)["counts"], "job_threads") == 0
    assert result["final_stop"]["thread_started"] is False


@needs_module
def test_the_face_reads_the_job_counts(core):
    counts = core.job_counts()
    for key in ("job_services", "job_threads", "jobs_queued", "jobs_running", "job_images", "job_image_bytes",
                "job_releases_pending", "job_wakeups", "job_images_retiring"):
        assert key in counts, key
    assert core.pending_native_work() == []                         # nothing native in this process


# --------------------------------------------------------------------------------------------- the face, GPU-free


class _StandInModule:
    def __init__(self, jobs: dict, live: dict) -> None:
        self._jobs, self._live = jobs, live

    def job_counts(self) -> str:
        return json.dumps(self._jobs)

    def composite_live(self) -> str:
        return json.dumps(self._live)


def test_the_mode_face_passes_the_in_frame_control_and_the_lost_listener():
    from rendering.native.composite import CompositeItem
    from rendering.native.mode import NativeMode

    calls = []

    class Module:
        def __getattr__(self, name):
            def call(*args):
                calls.append((name, args))
            return call

    module = Module()
    mode = NativeMode(module, CompositeItem(module, 9))
    mode.texture("new", b"\0" * 16, (2, 2), mips=True)
    mode.texture("new", b"\0" * 16, (2, 2), in_frame=True)

    delivered = []

    def listener(names):
        delivered.append(list(names))

    mode.on_textures_lost(listener)
    mode.on_textures_lost(None)
    assert [name for name, _args in calls] == ["composite_mode_texture", "composite_mode_texture",
                                               "composite_mode_on_lost", "composite_mode_on_lost"]
    default, control = calls[0][1], calls[1][1]
    assert default == (9, "new", (2, 2), b"\0" * 16, True)          # the device's own route: no control sent
    assert control == (9, "new", (2, 2), b"\0" * 16, False, True)   # the harness control, last
    # N3.3: the core's one lost edge goes through the face, which hands the owner exactly the textures' names.
    handle, given = calls[2][1]
    assert handle == 9 and callable(given) and calls[3][1] == (9, None)
    mode.on_textures_lost(listener)
    given(["new"])
    assert delivered == [["new"]]


def test_pending_native_work_names_only_the_work_in_flight():
    jobs = {"jobs_queued": 1, "jobs_running": 1, "job_releases_pending": 2, "job_images": 3, "job_images_retiring": 1,
            "job_services": 1, "job_threads": 1, "job_wakeups": 40}
    live = {"mode_textures": 2, "mode_texture_images": 1, "items": 1}
    core = loader.NativeCore(_StandInModule(jobs, live), {})
    pending = {entry["kind"]: entry["count"] for entry in core.pending_native_work()}
    assert pending == {"native_jobs_queued": 1, "native_jobs_running": 1, "native_job_releases_pending": 2,
                       "native_job_images_retiring": 1}
    # Audit N38 M3: what live items hold (their textures, an output shown as a front, a copy not yet uploaded) is
    # process-wide and never ends by itself while those items live (another display's background layer): it does not
    # hold a retiring generation's barrier. (Before M3 these kinds were counted: the barrier timed out on them.)
    shown = loader.NativeCore(_StandInModule({"job_images": 3, "job_services": 1}, live), {})
    assert shown.pending_native_work() == []
    # A device's parked service and thread are not work: they go with the window's device.
    idle = loader.NativeCore(_StandInModule({"job_services": 1, "job_threads": 1, "job_wakeups": 9}, {"items": 0}), {})
    assert idle.pending_native_work() == []
