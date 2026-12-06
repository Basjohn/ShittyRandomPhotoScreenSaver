"""Which native code keeps the default-heap blocks a Settings exit leaves behind (runner only, Windows).

The L6-r census (``--roundtrip-memory census,map``) put a steady per-exit residue in the process's default heap: native
malloc, not Python (tracemalloc saw none of it), not reproduced by the offscreen rigs. This census walks that heap at
each exit's census (``HeapWalk`` under ``HeapLock``, run in C: see ``HeapBlockCensus._locked``), keeps the blocks allocated since the previous exit's census, and at
the next one reports those still at the same address with the same size (``kept_or_reused``). That is NOT proof a block
survived: when an exit frees a generation and builds the next, the allocator hands the new same-size blocks many of the
freed addresses (two thirds of a 20 000-block generation in ``tests/test_heap_block_census.py``), and the new blocks are
the same classes. Each group is keyed by its size and by the module its first pointer-sized words point into (a C++
object's first word is its vtable, inside the module that defines its class; a Python object's second word is its
type), so the groups name what churns. Whether anything accumulates is ``rising_sizes``: the busy-block population per
block size against the previous point. A leak raises its size's population at every exit; a renewal that frees one
generation and builds the next leaves it flat, whatever addresses it reuses. Samples carry a short byte preview.

The walk holds the heap lock while it runs (a fraction of a second for a few hundred thousand blocks): every thread
that allocates waits, so a census point stalls the display. Diagnostic runs only, between cycles; never in a test of the
product's pacing.
"""
from __future__ import annotations

import ctypes
import gc
import sys
from collections import defaultdict, deque
from ctypes import wintypes
from functools import partial
from itertools import chain, compress, count, islice, repeat
from operator import setitem

PROCESS_HEAP_ENTRY_BUSY = 0x0004
_MODULE_FROM_ADDRESS = 0x4 | 0x2            # GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | _UNCHANGED_REFCOUNT
SAMPLES_PER_GROUP = 4
TOP_GROUPS = 25
RISING_SIZES = 15
PREVIEW_BYTES = 48
#: The first 16 bytes of a PROCESS_HEAP_ENTRY: lpData, cbData, cbOverhead, iRegionIndex, wFlags.
_ROW = 16
#: memmove that keeps the GIL (``ctypes.memmove`` is a CFUNCTYPE, which releases it).
_PY_MEMMOVE = ctypes.PYFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t)(
    ctypes._memmove_addr)


class _Entry(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("cbData", wintypes.DWORD), ("cbOverhead", ctypes.c_ubyte),
                ("iRegionIndex", ctypes.c_ubyte), ("wFlags", wintypes.WORD), ("_union", ctypes.c_ubyte * 24)]


def _kernel32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcessHeap.restype = wintypes.HANDLE
    k32.GetModuleHandleExW.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.HMODULE)]
    k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    return k32


def _locked_heap_calls():
    """HeapLock, HeapWalk, HeapValidate and HeapUnlock bound through ``PyDLL``: each call keeps the GIL. A ``WinDLL``
    call releases it, and another Python thread could then take it, call malloc and wait on the heap lock this thread
    holds, while this thread waits for the GIL that thread holds (the first heap census run hung on it)."""
    k32 = ctypes.PyDLL("kernel32")
    k32.HeapLock.argtypes = k32.HeapUnlock.argtypes = [wintypes.HANDLE]
    k32.HeapLock.restype = k32.HeapUnlock.restype = wintypes.BOOL
    k32.HeapWalk.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    k32.HeapWalk.restype = wintypes.BOOL
    k32.HeapValidate.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    k32.HeapValidate.restype = wintypes.BOOL
    return k32


def module_of(address: int, _k32=None, _cache: dict | None = None) -> str | None:
    """The file name of the loaded module whose image holds ``address``, or None (heap, stack, a plain value)."""
    if not address or address < 0x10000:
        return None
    k32 = _k32 or _kernel32()
    handle = wintypes.HMODULE()
    if not k32.GetModuleHandleExW(_MODULE_FROM_ADDRESS, ctypes.c_void_p(address), ctypes.byref(handle)):
        return None
    key = int(handle.value or 0)
    if _cache is not None and key in _cache:
        return _cache[key]
    buffer = ctypes.create_unicode_buffer(520)
    k32.GetModuleFileNameW(handle, buffer, 520)
    name = buffer.value.replace("/", "\\").rsplit("\\", 1)[-1] or None
    if _cache is not None:
        _cache[key] = name
    return name


class HeapBlockCensus:
    """Per census point: the default heap's busy blocks, the size populations that grew, and the blocks new at the
    previous point still found at the same address and size (kept, or reused by a same-size allocation)."""

    def __init__(self, *, max_blocks: int = 6_000_000) -> None:
        import numpy as np

        self._np = np
        self._row_dtype = np.dtype([("address", "<u8"), ("size", "<u4"), ("overhead", "u1"), ("region", "u1"),
                                    ("flags", "<u2")])
        self._k32 = _kernel32()
        self._calls = _locked_heap_calls()
        self._heap = self._k32.GetProcessHeap()
        self._rows = bytearray(max_blocks * _ROW)     # the walk's entries, copied in C (see ``_locked``)
        self._previous = None          # sorted addresses at the previous point
        self._pending = None           # (addresses, sizes) new at the previous point
        self._population = None        # (sizes, busy counts) at the previous point
        self._modules: dict = {}

    def _locked(self, *stages) -> None:
        """Run ``stages`` (iterators of GIL-holding C calls) between HeapLock and HeapUnlock with no Python bytecode in
        between: the interpreter drops the GIL only at bytecode checks, and another thread holding the GIL could then
        wait on this heap lock forever (Python code here, even ``with`` around the lock, hung the walk). ``deque``
        drains the chain in C. The collector is off so no finalizer runs."""
        calls, heap = self._calls, self._heap
        collector = gc.isenabled()
        gc.disable()
        try:
            deque(chain(map(calls.HeapLock, (heap,)), *stages, map(calls.HeapUnlock, (heap,))), maxlen=0)
        finally:
            if collector:
                gc.enable()

    def observe(self) -> dict:
        np = self._np
        calls, heap = self._calls, self._heap
        entry = _Entry()
        rows, cap = self._rows, len(self._rows) // _ROW
        rows_address = ctypes.addressof(ctypes.c_char.from_buffer(rows))
        steps = zip(iter(partial(calls.HeapWalk, heap, ctypes.pointer(entry)), 0),
                    map(_PY_MEMMOVE, count(rows_address, _ROW), repeat(ctypes.addressof(entry)), repeat(_ROW)),
                    count(1))
        last = deque(maxlen=1)
        self._locked(map(last.append, islice(steps, cap)))
        walked = last[0][2] if last else 0
        table = np.frombuffer(rows, dtype=self._row_dtype, count=walked)
        busy = table[(table["flags"] & PROCESS_HEAP_ENTRY_BUSY) != 0]
        order = np.argsort(busy["address"])
        current_addrs = busy["address"][order].astype(np.uint64)
        current_sizes = busy["size"][order].astype(np.uint64)
        count_busy = len(current_addrs)
        survivors = None
        if self._pending is not None:
            pending_addrs, pending_sizes = self._pending
            alive = np.isin(pending_addrs, current_addrs, assume_unique=True)
            # Same address and same size: the very block, not a later allocation reusing the address.
            index = np.searchsorted(current_addrs, pending_addrs[alive])
            same = current_sizes[index] == pending_sizes[alive]
            survivors = (pending_addrs[alive][same], pending_sizes[alive][same])
        if self._previous is None:                     # the first point is the baseline: nothing is "new" yet
            new, new_sizes = current_addrs[:0], current_sizes[:0]
        else:
            fresh = ~np.isin(current_addrs, self._previous, assume_unique=True)
            new, new_sizes = current_addrs[fresh], current_sizes[fresh]
        row = {"busy_blocks": int(count_busy), "busy_mb": round(float(current_sizes.sum()) / 2**20, 2),
               "new_blocks": int(len(new)), "new_mb": round(float(new_sizes.sum()) / 2**20, 2),
               "truncated": walked >= cap}
        population = np.unique(current_sizes, return_counts=True)
        if self._population is not None:
            row["rising_sizes"] = _rising(np, self._population, population)
        if survivors is not None:
            row["kept_or_reused"] = self._group(survivors, self._read_samples(survivors))
        self._previous = current_addrs
        self._pending = (new, new_sizes)
        self._population = population
        return row

    def _read_samples(self, survivors) -> list[tuple[int, int, bytes]]:
        """The first bytes of each surviving block that HeapValidate still finds a busy block, copied under the lock."""
        addresses = [int(a) for a in survivors[0].tolist()]
        sizes = [int(n) for n in survivors[1].tolist()]
        if not addresses:
            return []
        lengths = [min(size, PREVIEW_BYTES) for size in sizes]
        buffer = ctypes.create_string_buffer(PREVIEW_BYTES * len(addresses))
        base = ctypes.addressof(buffer)
        slots = list(range(base, base + PREVIEW_BYTES * len(addresses), PREVIEW_BYTES))
        valid = [0] * len(addresses)
        calls, heap = self._calls, self._heap
        self._locked(
            map(setitem, repeat(valid), count(), map(calls.HeapValidate, repeat(heap), repeat(0), addresses)),
            map(_PY_MEMMOVE, compress(slots, valid), compress(addresses, valid), compress(lengths, valid)),
        )
        raw = buffer.raw
        return [(address, size, raw[i * PREVIEW_BYTES:i * PREVIEW_BYTES + length])
                for i, (address, size, length, ok) in enumerate(zip(addresses, sizes, lengths, valid)) if ok]

    def _group(self, survivors, samples) -> dict:
        groups: dict = defaultdict(lambda: {"count": 0, "bytes": 0, "samples": []})
        for address, size, head in samples:
            words = [int.from_bytes(head[i:i + 8], "little") for i in (0, 8) if len(head) >= i + 8]
            first = module_of(words[0], self._k32, self._modules) if words else None
            second = module_of(words[1], self._k32, self._modules) if len(words) > 1 else None
            key = f"{size} first={first or '-'} second={second or '-'}"
            group = groups[key]
            group["count"] += 1
            group["bytes"] += size
            if len(group["samples"]) < SAMPLES_PER_GROUP:
                group["samples"].append({"hex": head[:32].hex(), "text": _printable(head)})
        by_module: dict = defaultdict(lambda: [0, 0])
        for key, group in groups.items():
            module = key.split(" first=", 1)[1]
            by_module[module][0] += group["count"]
            by_module[module][1] += group["bytes"]
        top = sorted(groups.items(), key=lambda item: -item[1]["bytes"])[:TOP_GROUPS]
        return {"blocks": len(samples), "mb": round(sum(size for _a, size, _h in samples) / 2**20, 2),
                "by_first_and_second_module": {key: {"count": c, "mb": round(b / 2**20, 3)}
                                               for key, (c, b) in sorted(by_module.items(), key=lambda kv: -kv[1][1])[:20]},
                "top_groups": [{"key": key, "count": g["count"], "mb": round(g["bytes"] / 2**20, 3),
                                "samples": g["samples"]} for key, g in top]}


def _rising(np, before, now) -> list[dict]:
    """Block sizes whose busy population grew since the previous point, most bytes first."""
    sizes = np.union1d(before[0], now[0])
    counts_before = np.zeros(len(sizes), dtype=np.int64)
    counts_now = np.zeros(len(sizes), dtype=np.int64)
    counts_before[np.searchsorted(sizes, before[0])] = before[1]
    counts_now[np.searchsorted(sizes, now[0])] = now[1]
    grown = (counts_now - counts_before) * sizes.astype(np.int64)
    order = np.argsort(-grown)[:RISING_SIZES]
    return [{"size": int(sizes[i]), "before": int(counts_before[i]), "now": int(counts_now[i]),
             "delta_mb": round(float(grown[i]) / 2**20, 3)} for i in order if grown[i] > 0]


def default_heap_summary() -> dict | None:
    """The default heap's allocated and committed bytes (``HeapSummary``: a few ms, no walk), in MB. Committed minus
    allocated is free space the allocator keeps; a renewal that frees one generation and builds the next can grow it
    by fragmentation while the allocated (live) bytes stay flat."""
    if not available():
        return None

    class _Summary(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("cbAllocated", ctypes.c_size_t), ("cbCommitted", ctypes.c_size_t),
                    ("cbReserved", ctypes.c_size_t), ("cbMaxReserve", ctypes.c_size_t)]

    k32 = _kernel32()
    k32.HeapSummary.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(_Summary)]
    k32.HeapSummary.restype = wintypes.BOOL
    summary = _Summary()
    summary.cb = ctypes.sizeof(_Summary)
    if not k32.HeapSummary(k32.GetProcessHeap(), 0, ctypes.byref(summary)):
        return None
    return {"allocated_mb": round(summary.cbAllocated / 2**20, 2), "committed_mb": round(summary.cbCommitted / 2**20, 2)}


def _printable(head: bytes) -> str:
    ascii_text = "".join(chr(b) if 32 <= b < 127 else "." for b in head)
    utf16 = head[: len(head) // 2 * 2].decode("utf-16-le", errors="replace")
    utf16 = "".join(ch if ch.isprintable() and ord(ch) < 0x2000 else "." for ch in utf16)
    return f"{ascii_text} | {utf16}"


def available() -> bool:
    return sys.platform == "win32"
