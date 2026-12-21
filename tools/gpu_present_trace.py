"""How a running process reaches the screen (Current_Plan.md 8.0 round 2 (a)): a short DxgKrnl ETW trace with
Windows' own tools (``logman``, ``tracerpt``; elevated, or a Performance Log Users member), read for one process tree.

    python tools/gpu_present_trace.py --pid PID [--seconds 6] [--out DIR]
    python tools/gpu_present_trace.py --name python.exe --cmdline-contains main.py [--seconds 6]

Per second: the tree's GPU submissions (``DxgkSubmitCommandToHwQueue``, one a frame for Qt's command buffer), its
presents and their model (``Present_Info``'s flags: ``Blt | RedirectedBlt`` is the legacy blit into DWM's
redirection surface, a 4K copy each frame outside Qt's timed command buffer; a flip model shows flip events
instead), its signal and wait packets, and the queue packets' submit-to-done time. The trace and its CSV are deleted
unless ``--keep``; ``present_trace.json`` goes to ``--out`` (an evidence folder through ``tools/artifact_paths.py``;
default: ``performance/gpu_present_trace``).
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402

#: DxgKrnl events read (their User Data fields, in tracerpt's CSV order).
QUEUE_START, QUEUE_STOP, PRESENT_INFO, DDI_START = 178, 180, 184, 105
QUEUE_FIELDS = ["hContext", "PacketType", "SubmitSequence"]
USER_DATA_COLUMN = 19


def _tree(pids: set[int]) -> set[int]:
    import psutil

    out = set(pids)
    for pid in pids:
        try:
            out |= {c.pid for c in psutil.Process(pid).children(recursive=True)}
        except psutil.Error:
            pass
    return out


def _find(name: str, contains: str) -> set[int]:
    import psutil

    found = set()
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if proc.info["name"] and proc.info["name"].lower() == name.lower() and contains in " ".join(
                    proc.info["cmdline"] or []):
                found.add(proc.info["pid"])
        except psutil.Error:
            pass
    return found


def record(etl: Path, seconds: float) -> None:
    session = f"srpss_present_{int(time.time())}"
    subprocess.run(["logman", "start", session, "-p", "Microsoft-Windows-DxgKrnl", "0xFFFF", "5", "-o", str(etl),
                    "-ets", "-bs", "1024", "-nb", "64", "256"], check=True, stdout=subprocess.DEVNULL)
    try:
        time.sleep(seconds)
    finally:
        subprocess.run(["logman", "stop", session, "-ets"], check=True, stdout=subprocess.DEVNULL)


def read(csv_path: Path, pids: set[int]) -> dict:
    rows = []
    with csv_path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.reader(handle, skipinitialspace=True):
            if len(row) <= USER_DATA_COLUMN or not row[0].strip().startswith("Microsoft-Windows-DxgKrnl"):
                continue
            try:
                rows.append((int(row[16]), int(row[2]), int(row[9], 16), [c.strip() for c in row[USER_DATA_COLUMN:]]))
            except ValueError:
                continue
    rows.sort(key=lambda r: r[0])
    span = max(1e-9, (rows[-1][0] - rows[0][0]) / 1e7) if rows else 1e-9
    ddi = collections.Counter()
    presents = collections.Counter()
    contexts: set[str] = set()
    for _t, eid, pid, data in rows:
        if pid not in pids:
            continue
        if eid == DDI_START and data:
            ddi[data[0].strip('" ')] += 1
        elif eid == PRESENT_INFO and len(data) > 4:
            presents[data[4].strip('" ')] += 1
        elif eid == QUEUE_START and data:
            contexts.add(data[0])
    starts: dict = {}
    queue = collections.defaultdict(list)
    for t, eid, _pid, data in rows:
        if eid not in (QUEUE_START, QUEUE_STOP) or not data or data[0] not in contexts:
            continue
        fields = dict(zip(QUEUE_FIELDS, data))
        key = (fields["hContext"], fields.get("SubmitSequence"))
        if eid == QUEUE_START:
            starts[key] = (t, fields.get("PacketType"))
        elif key in starts:
            begun, kind = starts.pop(key)
            queue[kind].append((t - begun) / 1e4)
    return {
        "span_s": round(span, 3),
        "ddi_calls_per_s": {k: round(v / span, 1) for k, v in ddi.most_common(16)},
        "presents_per_s": {k: round(v / span, 1) for k, v in presents.items()},
        "queue_packets": {k: {"per_s": round(len(v) / span, 1), "submit_to_done_ms_median": round(statistics.median(v), 3)}
                          for k, v in queue.items()},
        "contexts": sorted(contexts),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pid", type=int, action="append", default=[])
    parser.add_argument("--name", default=None)
    parser.add_argument("--cmdline-contains", default="")
    parser.add_argument("--seconds", type=float, default=6.0)
    parser.add_argument("--out", type=artifact_paths.evidence_arg, default=None,
                        help="evidence folder under .artifacts/evidence (default: performance/gpu_present_trace)")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args(argv)
    pids = set(args.pid) | (_find(args.name, args.cmdline_contains) if args.name else set())
    if not pids:
        print("no process found", file=sys.stderr)
        return 2
    pids = _tree(pids)
    out = args.out or artifact_paths.evidence_dir("performance", "gpu_present_trace", artifact_paths.run_label("trace"))
    out.mkdir(parents=True, exist_ok=True)
    # The trace and its CSV live in the layout's scratch: deleted when the run succeeds (kept if it fails, for
    # debugging); ``--keep`` copies them beside the report first.
    with artifact_paths.scratch("gpu_present_trace") as work:
        etl, csv_path = work / "trace.etl", work / "trace.csv"
        record(etl, args.seconds)
        subprocess.run(["tracerpt", str(etl), "-o", str(csv_path), "-of", "CSV", "-y"], check=True,
                       stdout=subprocess.DEVNULL)
        report = {"pids": sorted(pids), **read(csv_path, pids)}
        (out / "present_trace.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(json.dumps(report, indent=1))
        if args.keep:
            shutil.copy2(etl, out / etl.name)
            shutil.copy2(csv_path, out / csv_path.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
