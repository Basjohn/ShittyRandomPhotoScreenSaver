"""Proof that the audio core's tests can fail, on GitHub's runner only (``.github/workflows/audio-module.yml``).

``controls.json`` names pieces of code and, for each, a test that must notice when it is gone. Each is taken out of a copy
of the sources, the copy is compiled, and the test has to fail; then the piece goes back in.

    python native/audio/controls.py --work DIR --libraries DIR --json FILE [--only WORD]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

from build import Tools  # noqa: E402

TABLE = SOURCE / "controls.json"
PROGRAM = "srpss_audio_tests"


def problems(table: list[dict], source: Path = SOURCE) -> list[str]:
    """What is wrong with the table itself: a piece that is not in the sources exactly once proves nothing."""
    found = []
    tests = "".join(path.read_text(encoding="utf-8") for path in (source / "tests").rglob("*.cpp"))
    for entry in table:
        text = (source / entry["file"]).read_text(encoding="utf-8")
        if text.count(entry["code"]) != 1:
            found.append(f"{entry['name']}: its code stands {text.count(entry['code'])} times in {entry['file']}")
        if f"TEST({entry['test']})" not in tests:
            found.append(f"{entry['name']}: there is no test {entry['test']}")
    names = [entry["name"] for entry in table]
    return found + [f"{name}: named twice" for name in sorted(set(names)) if names.count(name) > 1]


def run_test(program: Path, test: str, scratch: Path) -> tuple[int, str]:
    done = subprocess.run([str(program), "--only", test, "--scratch", str(scratch)], capture_output=True, text=True,
                          errors="replace")
    return done.returncode, "\n".join(done.stdout.splitlines()[:3])[:600]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--libraries", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--only", default="", help="controls whose name or test contains this")
    args = parser.parse_args()
    table = [entry for entry in json.loads(TABLE.read_text(encoding="utf-8"))
             if args.only in entry["name"] or args.only in entry["test"]]
    wrong = problems(table)
    if wrong or not table:
        print("\n".join(wrong) or "no control is asked for", file=sys.stderr)
        return 1

    copy, build = args.work.resolve() / "source", args.work.resolve() / "build"
    shutil.rmtree(args.work, ignore_errors=True)
    shutil.copytree(SOURCE, copy)
    tools = Tools()
    compile_it = ["cmake", "--build", str(build), "--target", PROGRAM]
    tools.configure(copy, build, args.libraries.resolve())
    tools.run(compile_it)
    program = build / (PROGRAM + (".exe" if os.name == "nt" else ""))

    results: dict[str, dict] = {}
    for entry in table:
        result = results[entry["name"]] = {"file": entry["file"], "test": entry["test"], "caught": False}
        code, said = run_test(program, entry["test"], args.work)
        if code != 0:
            result["said"] = f"the test fails with the code in place: {said}"
            print(f"MISSED  {entry['name']}  [{entry['test']}]\n{result['said']}", flush=True)
            continue
        file = copy / entry["file"]
        whole = file.read_bytes()
        file.write_bytes(whole.decode("utf-8").replace(entry["code"], entry["without"]).encode("utf-8"))
        try:
            tools.run(compile_it)
            code, said = run_test(program, entry["test"], args.work)
            result["caught"], result["said"] = code != 0, said
        except subprocess.CalledProcessError:
            result["said"] = "the sources without it do not compile"
        file.write_bytes(whole)
        print(f"{'caught' if result['caught'] else 'MISSED'}  {entry['name']}  [{entry['test']}]\n{result['said']}", flush=True)
        try:
            tools.run(compile_it)
        except subprocess.CalledProcessError:
            print("the sources do not compile any more", file=sys.stderr)
            break
    ok = len(results) == len(table) and all(result["caught"] for result in results.values())
    args.json.write_text(json.dumps({"ok": ok, "controls": results}, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(result['caught'] for result in results.values())} of {len(table)} caught")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
