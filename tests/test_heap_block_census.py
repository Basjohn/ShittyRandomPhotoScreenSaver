"""The heap-walk census (``tools/heap_block_census.py``): default-heap blocks allocated before one census point and
still alive at the next are reported, grouped by size and by the module their first word points into."""
from __future__ import annotations

import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the Windows heap API")

KEPT_SIZE, FREED_SIZE, BLOCKS = 4099, 4133, 40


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
    return [g for g in row["survivors"]["top_groups"] if size <= int(g["key"].split()[0]) < size + 64]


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
        assert first["new_blocks"] >= 2 * BLOCKS and first["survivors"]["blocks"] == 0     # nothing was new before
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
