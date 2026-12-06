"""The heap-walk census (``tools/heap_block_census.py``): default-heap blocks new at one census point and still at the
same address and size at the next are reported (kept, or reused by a same-size allocation), grouped by size and by the
module their first word points into; the busy population per size says what accumulates."""
from __future__ import annotations

import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the Windows heap API")

KEPT_SIZE, FREED_SIZE, BLOCKS = 4099, 4133, 40
REPLACED_SIZE, GENERATION = 232, 20_000


def _ucrt():
    ucrt = ctypes.CDLL("ucrtbase")
    ucrt.malloc.restype, ucrt.malloc.argtypes = ctypes.c_void_p, [ctypes.c_size_t]
    ucrt.free.restype, ucrt.free.argtypes = None, [ctypes.c_void_p]
    return ucrt


def _allocate(ucrt, size: int, first_word: int) -> list[int]:
    blocks = [ucrt.malloc(size) for _ in range(BLOCKS)]
    for block in blocks:
        ctypes.c_uint64.from_address(block).value = first_word
    return blocks


def _groups(row, size):
    return [g for g in row["kept_or_reused"]["top_groups"] if size <= int(g["key"].split()[0]) < size + 64]


def _risen(row, size):
    return sum(r["now"] - r["before"] for r in row.get("rising_sizes", []) if size <= r["size"] < size + 64)


def test_module_of_names_the_image_an_address_lies_in():
    from tools.heap_block_census import module_of

    ucrt = _ucrt()
    assert module_of(ctypes.cast(ucrt.malloc, ctypes.c_void_p).value).lower() == "ucrtbase.dll"
    block = ucrt.malloc(64)
    try:
        assert module_of(block) is None                        # a heap address is no module's
    finally:
        ucrt.free(block)
    assert module_of(7) is None


def test_blocks_alive_across_a_further_census_are_named_by_their_first_words_module():
    from tools.heap_block_census import HeapBlockCensus

    ucrt = _ucrt()
    malloc_address = ctypes.cast(ucrt.malloc, ctypes.c_void_p).value
    census = HeapBlockCensus(max_blocks=3_000_000)
    census.observe()                                            # the baseline
    kept = _allocate(ucrt, KEPT_SIZE, malloc_address)
    freed = _allocate(ucrt, FREED_SIZE, malloc_address)
    try:
        first = census.observe()                                # both sets are new here
        assert first["new_blocks"] >= 2 * BLOCKS and first["kept_or_reused"]["blocks"] == 0     # nothing was new before
        for block in freed:
            ucrt.free(block)
        freed = []
        row = census.observe()
        kept_groups = _groups(row, KEPT_SIZE)
        assert sum(g["count"] for g in kept_groups) == BLOCKS
        assert all("first=ucrtbase.dll" in g["key"] for g in kept_groups)
        assert _groups(row, FREED_SIZE) == []                   # control: freed before the census, not a survivor
    finally:
        for block in kept + freed:
            ucrt.free(block)


def test_a_generation_replaced_at_the_same_size_is_reused_not_risen_while_a_kept_set_rises():
    """A renewal frees one generation and allocates the next at the same sizes: the allocator gives the new blocks many
    of the freed addresses, so the same-address test calls them kept (the 7 Dec heap census read a renewed generation
    of Qt Quick items as survivors). The size population is what says it: flat for the replaced generation, up by
    ``BLOCKS`` for blocks truly kept (the control)."""
    from tools.heap_block_census import HeapBlockCensus

    ucrt = _ucrt()
    census = HeapBlockCensus(max_blocks=3_000_000)
    census.observe()
    generation = [ucrt.malloc(REPLACED_SIZE) for _ in range(GENERATION)]
    census.observe()                                            # the first generation is new here
    kept = []
    try:
        for block in generation:
            ucrt.free(block)
        generation = [ucrt.malloc(REPLACED_SIZE) for _ in range(GENERATION)]      # its replacement
        kept = _allocate(ucrt, KEPT_SIZE, 0)
        row = census.observe()
        assert sum(g["count"] for g in _groups(row, REPLACED_SIZE)) > GENERATION // 10    # address reuse reads as kept
        assert _risen(row, REPLACED_SIZE) < GENERATION // 10                              # ...but nothing accumulated
        assert _risen(row, KEPT_SIZE) >= BLOCKS                                           # control: a real rise
    finally:
        for block in generation + kept:
            ucrt.free(block)


def test_the_heap_summary_reads_allocated_and_committed_bytes():
    from tools.heap_block_census import default_heap_summary

    ucrt = _ucrt()
    before = default_heap_summary()
    blocks = [ucrt.malloc(64 * 1024) for _ in range(256)]             # 16 MB live
    try:
        during = default_heap_summary()
        assert during["allocated_mb"] - before["allocated_mb"] > 12
        assert during["committed_mb"] >= during["allocated_mb"]
    finally:
        for block in blocks:
            ucrt.free(block)


_BUSY_THREADS_SCRIPT = r"""
import threading
from tools.heap_block_census import HeapBlockCensus

stop = threading.Event()

def churn():
    kept = []
    while not stop.is_set():
        kept.append(bytearray(8192))          # malloc from the default heap, GIL held between calls
        if len(kept) > 64:
            kept.clear()

census = HeapBlockCensus(max_blocks=3_000_000)      # numpy imported first, as the product does at start-up
threads = [threading.Thread(target=churn) for _ in range(4)]
for thread in threads:
    thread.start()
for _ in range(6):
    census.observe()
stop.set()
for thread in threads:
    thread.join()
print("census-ok")
"""


def test_the_walk_completes_while_other_python_threads_allocate():
    """The first live heap census hung: Python ran while the walk held the heap lock, so the interpreter could hand the
    GIL to a thread that then waited on that lock. Four threads allocate throughout; a child with a deadline makes a
    regression fail, not hang (CPU-bound threads that never block also starve an import: the census is built first)."""
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-c", _BUSY_THREADS_SCRIPT], cwd=root, capture_output=True, text=True,
                            timeout=120)
    assert result.returncode == 0 and "census-ok" in result.stdout, result.stderr[-2000:]
