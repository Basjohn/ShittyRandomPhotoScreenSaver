"""The proof of the prepared shaders: what a list was prepared of, the saver never compiles in full.

    python tools/run_turn.py --what "shader proof" -- python tools/shader_preparation_proof.py
        --list LIST --show extruded_bubble=1 --show waveform_ribbon=12 --show "transitions=Exploding Tiles" [--control]

``--show`` is a Visualizer's preset (1-based) or a transition; ``LIST`` a list of ``tools/shader_recipes.py`` that has them.
Every shader is new to the driver (one salt for all processes), the preparer goes over the list, and then a hidden saver
with empty cache files of its own shows each thing for ``PLAY_S`` seconds, the Visualizers over the whole display where the
list was made in their card. What each saver asked the driver for is held against the list: an entry that took more than
half the list's time was not ready, and one that is not on the list nobody could prepare.

The driver keeps what it compiled by the program's file name, and gives two programs of one name that run at once a store
each. So the whole proof runs in a Python under a name of its own, which no test or tool beside it has.

``--beside PART=WHAT``: no preparer. A saver that shows this compiles the list itself while its Settings is open, on its
window's compile threads (``tools/shader_beside_settings.py``). Its pages are shown and scrolled meanwhile and have to stick
no longer than without that, and the Visualizer that comes back in the middle of it is held against one that comes back
by itself. The savers after it find everything ready, as after a preparer. A second program of the name, started beside that one, has to
neither judge nor prepare. It makes no difference to ``--control``, which uses the preparer.

``--as-display 1920x1080@100``: the savers take their display for one of this size and scale (``d1_run.py``), another than
the list was made on.

``--control``: the same once more with another salt for the first thing shown, and its longest entry left out of the list.
Exactly that one takes its full time then. Exit 1 if either is otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.shader_preparation import lists  # noqa: E402
from core.shader_preparation.lists import JUDGED_MS, Entries, Entry  # noqa: E402
from tools import artifact_paths, shader_recipes  # noqa: E402

PLAY_S = 15.0
#: Three frames of a slow display. A silence of the interface thread is judged from here on.
FELT_MS = 33.0
#: So much one walk through Settings differs from the next.
ONE_FRAME_MS = 11.0
OWN_NAME = "SRPSS_PROOF_OWN_NAME"                       # set for the copy: it does not copy itself again
WHOLE_DISPLAY = {"widgets.spotify_visualizer.expanded_display_requested": True}


def in_full(asked: Mapping[bytes, Entry], known: Mapping[bytes, Entry]) -> list[Entry]:
    """What took its full time though the list has it: more than half of what it took there."""
    return [entry for key, entry in asked.items()
            if key in known and entry.ms > JUDGED_MS and entry.ms > known[key].ms / 2]


def not_listed(asked: Mapping[bytes, Entry], known: Mapping[bytes, Entry]) -> list[Entry]:
    return [entry for key, entry in asked.items() if key not in known]


def without_the_longest(known: Mapping[bytes, Entry], asked: Mapping[bytes, Entry]) -> tuple[Entries, Entry]:
    """The list without the longest of what was ``asked`` for, and that one."""
    longest = max((known[key] for key in asked if key in known), key=lambda entry: entry.ms)
    return {key: entry for key, entry in known.items() if key != longest.key}, longest


def shown(text: str) -> tuple[str, shader_recipes.Cell]:
    """``--show``'s part and what is played of it, at High and with Variable Rate Shading, as the app ships."""
    part, _, what = text.partition("=")
    cells = [cell for cell in shader_recipes.cells(part) if "High" in cell.settings.values()
             and "Off" not in cell.settings.values()
             and (cell.transition == what if part == shader_recipes.TRANSITIONS else str(cell.preset + 1) == what)]
    if len(cells) != 1:
        raise argparse.ArgumentTypeError(f"{text}: {len(cells)} such things are played")
    return part, cells[0]


def prepare(entries: Mapping[bytes, Entry], salt: int, folder: Path) -> float:
    """The real preparer over ``entries``, whose file names no other program than the saver's; its seconds."""
    from rendering.quick.shader_notes import FOLDER

    (folder / FOLDER).mkdir(parents=True)
    (folder / FOLDER / "noted.json").write_text(lists.entries_text(entries), encoding="utf-8")
    began = time.monotonic()
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--prepare", str(folder), str(salt)], check=True,
                   stdout=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return time.monotonic() - began


def _preparer(folder: str, salt: str) -> int:
    from rendering.native import prepare_shaders
    from tools import tool_backend

    lists.SHIPPED_PATH = Path(folder) / "no list ships in this run.json"
    tool_backend.take_the_core(Path(folder), int(salt))
    return prepare_shaders.main([])


def prepare_beside(entries: Mapping[bytes, Entry], shown_: tuple[str, shader_recipes.Cell], salt: int, clip: Path,
                   work: Path) -> dict:
    """The running app's own compiling, and what it cost Settings and the Visualizer that came back."""
    from rendering.quick.shader_notes import FOLDER
    from tools.shader_recipes_session import REPORT_NAME

    part, cell = shown_
    folder = work / "core_files"
    (folder / FOLDER).mkdir(parents=True)
    (folder / FOLDER / "noted.json").write_text(lists.entries_text(entries), encoding="utf-8")
    second = work / "second.json"
    ahead = {"second": [sys.executable, str(Path(__file__).resolve()), "--second", str(folder), str(salt), str(second)]}
    if not shader_recipes.run(part, [cell], clip=clip, salt=salt, core_files=folder, out=work / "run",
                              more=WHOLE_DISPLAY, ahead=ahead):
        raise RuntimeError(f"{cell.label} was not played; see {work}")
    report = json.loads((work / "run" / REPORT_NAME).read_text(encoding="utf-8"))
    if report["failure"]:
        raise RuntimeError(report["failure"])
    beside = report["beside"]
    swaps = swaps_of(next((work / "run" / "logs").glob("*frame_trace.bin")))
    row = {"beside": cell.label, **beside["prepared"], "settings": in_settings(beside["beats"], beside["parts"]),
           "back": {name: coming_back(swaps, closed) for name, closed in beside["closed"].items()},
           "second": json.loads(second.read_text(encoding="utf-8")) if second.is_file() else None}
    print("[PROOF]", json.dumps(row), flush=True)
    return row


def in_settings(beats: Sequence[int], parts: Sequence[Sequence]) -> dict:
    """How long the interface thread was silent, in ms, in the walks without the compile and in the one with it.
    ``only_with_it``: what was done, when a silence above ``FELT_MS`` came that is not there without it."""
    walks: dict[str, dict] = {}
    for name in ("without", "while it compiles"):
        longest: dict[str, float] = {}
        every: list[float] = []
        for walk, what, began, ended in parts:
            if walk == name:
                gaps = [(later - earlier) / 1e6 for earlier, later in zip(beats, beats[1:]) if began < later and earlier < ended]
                longest[what] = max([longest.get(what, 0.0), *gaps])
                every += gaps
        every.sort()
        walks[name] = {"beats": len(every), "p99_ms": round(every[int(len(every) * 0.99)], 1), "longest_ms": round(every[-1], 1),
                       "above": sum(gap > FELT_MS for gap in every), "each": {k: round(v, 1) for k, v in longest.items()}}
    without, compiles = walks["without"]["each"], walks["while it compiles"]["each"]
    walks["only_with_it"] = {what: [without[what], ms] for what, ms in compiles.items()
                             if ms > FELT_MS and ms > without[what] + ONE_FRAME_MS}
    return walks


def coming_back(swaps: Sequence[int], closed: int) -> dict:
    """The Visualizer's frames after Settings was closed: when the first one came, and how the first five seconds were."""
    first = next((ts for ts in swaps if ts >= closed), None)
    if first is None:
        return {"after_ms": None}
    return {"after_ms": round((first - closed) / 1e6, 1), **frames(swaps, first, first + 5_000_000_000)}


def swaps_of(trace: Path) -> list[int]:
    """When each frame of the Visualizer's window was handed over, in order."""
    from tools.frame_trace_cadence import SWAPS, _records

    return sorted(ts for ts, event, *_rest in _records(trace) if event in SWAPS)


def frames(swaps: Sequence[int], began: int, ended: int) -> dict:
    """The gaps between the frames of that time, in ms: how many, and the usual and the longest ones."""
    inside = [ts for ts in swaps if began <= ts <= ended]
    gaps = sorted((later - earlier) / 1e6 for earlier, later in zip(inside, inside[1:]))
    if not gaps:
        return {"frames": len(inside)}
    usual = gaps[len(gaps) // 2]
    return {"frames": len(inside), "usual_ms": round(usual, 2), "p99_ms": round(gaps[int(len(gaps) * 0.99)], 2),
            "longest_ms": [round(gap, 1) for gap in gaps[-3:]], "late": sum(gap > 1.5 * usual for gap in gaps)}


def _second(folder: str, salt: str, report: str) -> int:
    """Another program of the name, beside the saver: a window of its own, and the wish to prepare."""
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    from core.shader_preparation.order import Order
    from core.threading.manager import ThreadManager
    from rendering.quick import bootstrap, shader_notes, shaders_ahead
    from tools import tool_backend

    lists.SHIPPED_PATH = Path(folder) / "no list ships in this run.json"
    bootstrap.configure_quick_graphics(reason="shader-proof")
    app = QApplication([sys.argv[0]])
    ThreadManager.set_app_shared(ThreadManager())
    tool_backend.take_the_core(Path(folder), int(salt))
    bootstrap.start_app_backend()
    bootstrap._learn_device_abilities(bootstrap.native_hidden_host(320, 180))      # as a hosted window's
    ready = shader_notes.store_of(bootstrap.native_core()).ready_path
    before = ready.read_bytes() if ready.is_file() else b""
    ahead = shaders_ahead.shaders_ahead()
    ahead.prepare(Order())
    shader_notes.quiet_moment()
    loop = QEventLoop()
    QTimer.singleShot(1500, loop.quit)
    loop.exec()
    after = ready.read_bytes() if ready.is_file() else b""
    Path(report).write_text(json.dumps({"holds": shader_notes.followed().holds, "at_work": ahead.at_work,
                                        "why_not": ahead._why_not, "handed_over": ahead._helpings is not None,
                                        "left_the_marks_alone": before == after}), encoding="utf-8")
    ThreadManager.get_app_shared().shutdown(wait=True)
    app.quit()
    return 0


def window_in(log: str) -> str:
    """The display window as its log tells it: device pixels and scale in percent, ``1920x1080@100``."""
    found = re.search(r"\[QUICK_NATIVE_GEOMETRY\].*window_device=\(-?\d+,-?\d+,(\d+),(\d+)\).*overscan_device=\(left=(-?\d+),"
                      r"top=(-?\d+),right=(-?\d+),bottom=(-?\d+)\) dpr=([\d.]+)", log)
    if found is None:
        return ""
    width, height, left, top, right, bottom = map(int, found.groups()[:6])
    return f"{width - left - right}x{height - top - bottom}@{float(found[7]) * 100:.0f}"


def on_disk(folder: Path) -> dict[str, float]:
    """What lies in the core's folder afterwards, in KB."""
    return {path.relative_to(folder).as_posix(): round(path.stat().st_size / 1024, 1)
            for path in sorted(folder.rglob("*")) if path.is_file()}


def play(part: str, cell: shader_recipes.Cell, salt: int, clip: Path, work: Path, as_display: str = "") -> tuple[Entries, dict]:
    """A saver's own word of what it asked for, and the core's counts at its end."""
    more = {} if part == shader_recipes.TRANSITIONS else WHOLE_DISPLAY
    if not shader_recipes.run(part, [cell], clip=clip, salt=salt, core_files=work / "core_files", out=work / "run",
                              play_s=PLAY_S if part != shader_recipes.TRANSITIONS else shader_recipes.PLAY_S, more=more,
                              as_display=as_display):
        raise RuntimeError(f"{cell.label} was not played; see {work}")
    windows = {window_in(path.read_text(encoding="utf-8", errors="replace")) for path in (work / "run" / "logs").glob("*.log")}
    if as_display and windows - {""} != {as_display}:
        raise RuntimeError(f"the saver's window was {windows - {''}}, not {as_display}")
    return (shader_recipes.noted_in(work / "core_files"),
            json.loads((work / "run" / "pipelines.json").read_text(encoding="utf-8"))["askers"])


def judge(name: str, asked: Entries, askers: dict, known: Mapping[bytes, Entry]) -> dict:
    waited = {asker: (counts["made"], counts["long"], round(counts["longest_ms"], 1))
              for asker, counts in askers.items() if counts["made"]}
    row = {"shown": name, "asked": len(asked), "listed_s": round(sum(known[k].ms for k in asked if k in known) / 1000, 1),
           "took_s": round(sum(entry.ms for entry in asked.values()) / 1000, 1), "made_long_longest_ms": waited,
           "in_full": [_told(entry) for entry in in_full(asked, known)],
           "not_listed": [_told(entry) for entry in not_listed(asked, known)]}
    print("[PROOF]", json.dumps(row), flush=True)
    return row


def _told(entry: Entry) -> list:
    return [entry.key.hex()[:8], round(entry.ms, 1), list(entry.labels)]


def under_a_name_of_its_own(arguments: Sequence[str]) -> int:
    """This tool once more, in a copy of the interpreter that nobody else runs. Windows only: what Linux' drivers go by is
    not measured yet."""
    base = Path(sys.base_prefix)
    with artifact_paths.scratch("shader_proof_python") as folder:
        program = folder / f"srpss_proof_{secrets.token_hex(4)}.exe"
        shutil.copy(base / "python.exe", program)
        for library in (*base.glob("python3*.dll"), *base.glob("vcruntime*.dll")):
            shutil.copy(library, folder)
        packages = os.pathsep.join(path for path in sys.path if path.endswith("site-packages"))
        return subprocess.run([str(program), str(Path(__file__).resolve()), *arguments],
                              env={**os.environ, "PYTHONHOME": str(base), "PYTHONPATH": packages, OWN_NAME: "1"}).returncode


def main(argv: Sequence[str] | None = None) -> int:
    given = list(sys.argv[1:] if argv is None else argv)
    if given[:1] == ["--prepare"]:                         # the child
        return _preparer(*given[1:])
    if given[:1] == ["--second"]:
        return _second(*given[1:])
    if sys.platform == "win32" and OWN_NAME not in os.environ:
        return under_a_name_of_its_own(given)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", type=Path, default=lists.SHIPPED_PATH)
    parser.add_argument("--show", action="append", required=True, type=shown, metavar="PART=WHAT")
    parser.add_argument("--beside", type=shown, metavar="PART=WHAT")
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--as-display", default="", metavar="WxH@PERCENT")
    parser.add_argument("--clip", type=Path, default=artifact_paths.main_checkout() / shader_recipes.DEFAULT_CLIP)
    parser.add_argument("--label", default="proof")
    options = parser.parse_args(given)
    known = lists.read_entries(options.list)
    out = artifact_paths.evidence_dir("native_core", "shader_preparation", options.label)
    rows, good = [], True
    with artifact_paths.scratch("shader_proof") as work:
        salt = secrets.randbelow(0xFFFFFFFF) + 1
        if options.beside is None:
            seconds = prepare(known, salt, work / "prepared")
        else:
            rows.append(prepare_beside(known, options.beside, salt, options.clip, work / "beside"))
            seconds, second = 0.0, rows[0]["second"]
            good = (rows[0]["left"] == 0 and not rows[0]["settings"]["only_with_it"] and second is not None and second["left_the_marks_alone"]
                    and not (second["holds"] or second["at_work"] or second["handed_over"]))
        how = f" in {seconds:.0f} s" if seconds else " beside Settings"
        print(f"[PROOF] {len(known)} pipelines prepared{how}", flush=True)
        first: Entries = {}
        for number, (part, cell) in enumerate(options.show):
            asked, askers = play(part, cell, salt, options.clip, work / str(number), options.as_display)
            first = first or asked
            rows.append(judge(cell.label, asked, askers, known))
            rows[-1]["on_disk_kb"] = on_disk(work / str(number) / "core_files")
            good = good and not rows[-1]["in_full"] and not rows[-1]["not_listed"]
        if options.control:
            fewer, left_out = without_the_longest(known, first)
            salt = secrets.randbelow(0xFFFFFFFF) + 1
            prepare(fewer, salt, work / "prepared_control")
            part, cell = options.show[0]
            asked, askers = play(part, cell, salt, options.clip, work / "control", options.as_display)
            rows.append(judge(f"control: {cell.label} without {left_out.key.hex()[:8]}", asked, askers, known))
            good = good and [name for name, _ms, _labels in rows[-1]["in_full"]] == [left_out.key.hex()[:8]]
        lies = on_disk(work / "prepared")
    out.mkdir(parents=True, exist_ok=True)
    (out / "proof.json").write_text(json.dumps({"good": good, "listed": len(known), "prepared_s": round(seconds, 1),
                                                "display": options.as_display or "the monitor's own", "rows": rows,
                                                "prepared_on_disk_kb": lies}, indent=1), encoding="utf-8")
    print(f"[PROOF] {'It holds' if good else 'IT DOES NOT HOLD'}: {out}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
