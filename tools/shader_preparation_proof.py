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

``--control``: the same once more with another salt for the first thing shown, and its longest entry left out of the list.
Exactly that one takes its full time then. Exit 1 if either is otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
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


def play(part: str, cell: shader_recipes.Cell, salt: int, clip: Path, work: Path) -> tuple[Entries, dict]:
    """A saver's own word of what it asked for, and the core's counts at its end."""
    more = {} if part == shader_recipes.TRANSITIONS else WHOLE_DISPLAY
    if not shader_recipes.run(part, [cell], clip=clip, salt=salt, core_files=work / "core_files", out=work / "run",
                              play_s=PLAY_S if part != shader_recipes.TRANSITIONS else shader_recipes.PLAY_S, more=more):
        raise RuntimeError(f"{cell.label} was not played; see {work}")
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
    if sys.platform == "win32" and OWN_NAME not in os.environ:
        return under_a_name_of_its_own(given)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", type=Path, default=lists.SHIPPED_PATH)
    parser.add_argument("--show", action="append", required=True, type=shown, metavar="PART=WHAT")
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--clip", type=Path, default=artifact_paths.main_checkout() / shader_recipes.DEFAULT_CLIP)
    parser.add_argument("--label", default="proof")
    options = parser.parse_args(given)
    known = lists.read_entries(options.list)
    out = artifact_paths.evidence_dir("native_core", "shader_preparation", options.label)
    rows, good = [], True
    with artifact_paths.scratch("shader_proof") as work:
        salt = secrets.randbelow(0xFFFFFFFF) + 1
        seconds = prepare(known, salt, work / "prepared")
        print(f"[PROOF] {len(known)} pipelines prepared in {seconds:.0f} s", flush=True)
        first: Entries = {}
        for number, (part, cell) in enumerate(options.show):
            asked, askers = play(part, cell, salt, options.clip, work / str(number))
            first = first or asked
            rows.append(judge(cell.label, asked, askers, known))
            good = good and not rows[-1]["in_full"] and not rows[-1]["not_listed"]
        if options.control:
            fewer, left_out = without_the_longest(known, first)
            salt = secrets.randbelow(0xFFFFFFFF) + 1
            prepare(fewer, salt, work / "prepared_control")
            part, cell = options.show[0]
            asked, askers = play(part, cell, salt, options.clip, work / "control")
            rows.append(judge(f"control: {cell.label} without {left_out.key.hex()[:8]}", asked, askers, known))
            good = good and [name for name, _ms, _labels in rows[-1]["in_full"]] == [left_out.key.hex()[:8]]
    out.mkdir(parents=True, exist_ok=True)
    (out / "proof.json").write_text(json.dumps({"good": good, "listed": len(known), "prepared_s": round(seconds, 1),
                                                "rows": rows}, indent=1), encoding="utf-8")
    print(f"[PROOF] {'It holds' if good else 'IT DOES NOT HOLD'}: {out}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
