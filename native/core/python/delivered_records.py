"""The native records the port checks draw (one renderer, Current_Plan.md phase 4): what the product's route delivers to
the native core, GPU-free, through ``tools/visualizer_replay/native_record_identity.py`` (its ``DeliveryStream``, the
stream ``native_stream_player.py`` plays).

``delivered(mode, folder)`` runs the mode's own span of the parity script (the inputs before its mode switch) on the
shipped clip, the route's deliveries written to ``folder``, and returns one entry per delivered record change: the run
key, the index among them, the record, the card the route handed the item, its settings and target sizes, and the
program variant. A Spectrum entry's card carries its settings (``card["settings"]``, as ``spectrum_check`` places it);
a generic mode's entry holds the delivered card as both ``card`` and ``shown`` (``native_stream_player``'s entry).
``save`` and ``load`` keep the entries for another API's child (the OpenGL child delivers them).
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: The shipped clip's seconds the checks run (the parity script's own recipe).
SECONDS = 5.5


def entries_of(mode: str, folder: Path, key: str, switch_input: int | None = None) -> list[dict]:
    """The entries of one delivery folder: every input whose line carries a record, before ``switch_input`` (the
    script's mode switch; None: every input), with the card, settings, sizes and variant then current."""
    from tools.visualizer_replay.native_stream_player import read_deliveries

    _header, lines, records_path = read_deliveries(Path(folder))
    data = records_path.read_bytes()
    current: dict = {}
    entries: list[dict] = []
    for line in lines:
        if switch_input is not None and int(line["input"]) >= switch_input:
            break
        for name in ("settings", "card", "sizes", "variant"):
            if name in line:
                current[name] = line[name]
        if not line.get("drawn") or "record" not in line or "card" not in current:
            continue
        offset, size = (int(v) for v in line["record"])
        card = dict(current["card"])
        settings = dict(current.get("settings") or {})
        entry = {"key": key, "index": len(entries), "input": int(line["input"]), "record": data[offset:offset + size],
                 "settings": settings, "sizes": dict(current.get("sizes") or {}), "variant": current.get("variant")}
        if mode == "spectrum":
            entry["card"] = dict(card, settings=settings)
        else:
            entry["card"] = card
            entry["shown"] = card
        entries.append(entry)
    return entries


def delivered(mode: str, folder: Path, runs: tuple[str, ...] = ("",), seconds: float = SECONDS) -> list[dict]:
    """The entries of ``mode``'s runs (``conventions_identity.mode_runs`` key suffixes; "" the mode's variant a), each
    run's deliveries written under ``folder``. Refused when a run delivers no record."""
    from tools.visualizer_replay import native_record_identity as nri

    entries: list[dict] = []
    for suffix in runs:
        key = f"{mode}{suffix}"
        target = Path(folder) / (key.replace(":", "_").replace("=", "-") or mode)
        report = nri.run(mode, seconds=seconds, run_key=suffix or None, deliveries=target)
        found = entries_of(mode, target, key, report.get("switch_input"))
        if not found:
            raise RuntimeError(f"{key}: the route delivered no record before the mode switch")
        entries += found
    return entries


def save(path: Path, entries: list[dict]) -> None:
    rows = [dict(entry, record=base64.b64encode(entry["record"]).decode("ascii")) for entry in entries]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(rows), encoding="utf-8")


def load(path: Path) -> list[dict]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    return [dict(row, record=base64.b64decode(row["record"])) for row in rows]
