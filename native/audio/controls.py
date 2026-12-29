"""Proof that the audio core's tests can fail, on GitHub's runner only (``.github/workflows/audio-module.yml``).

``controls.json`` names pieces of code and, for each, a test that must notice when it is gone. Each is taken out of a copy
of the sources, the copy is compiled, and the test has to fail, which it must not have done before anything was taken out.
The piece goes back in together with the next one's change, so each costs one build.

    python native/audio/controls.py --work DIR --libraries DIR --json FILE [--only WORD] [--part 2/4] [--first]
    python native/audio/controls.py --merge FILE... --json FILE

That takes seconds for each, so several machines share the table: part 2/4 is every fourth one from the second on. Their
reports become one list again, which is only good if every control of the table is in exactly one of them and was caught.
With --first a machine stops at the first that is not: a product that is refused anyway need not wait for the rest.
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

import libraries  # noqa: E402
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


def share(table: list[dict], which: int, of: int) -> list[dict]:
    """Neighbours cost much the same, so every machine gets some of each."""
    return table[which - 1::of]


def merged(table: list[dict], reports: list[dict]) -> tuple[dict, list[str]]:
    """One list out of the parts' reports, in the table's order, and what is wrong with it."""
    said = [(name, result) for report in reports for name, result in report["controls"].items()]
    names, wrong = [name for name, _result in said], []
    wanted = [entry["name"] for entry in table]
    wrong += [f"{name}: nobody has tried it" for name in wanted if name not in names]
    wrong += [f"{name}: tried {names.count(name)} times" for name in sorted(set(names)) if names.count(name) > 1]
    wrong += [f"{name}: it is not in the table" for name in sorted(set(names) - set(wanted))]
    wrong += [f"{name}: not caught" for name, result in said if result["caught"] is not True]
    results = dict(said)
    return {"ok": not wrong, "parts": len(reports), "controls": {name: results[name] for name in wanted if name in results}}, wrong


def merge(files: list[Path], out: Path) -> int:
    report, wrong = merged(json.loads(TABLE.read_text(encoding="utf-8")),
                           [json.loads(file.read_text(encoding="utf-8")) for file in files])
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("\n".join(wrong) or f"all {len(report['controls'])} caught, in {len(files)} parts")
    return 1 if wrong else 0


def part_of(text: str) -> tuple[int, int]:
    which, _slash, of = text.partition("/")
    if not (which.isdecimal() and of.isdecimal() and 1 <= int(which) <= int(of)):
        raise argparse.ArgumentTypeError(f"{text} is no part like 2/4")
    return int(which), int(of)


#: The program ends itself after 60 s in one test (its watchdog). This is for one that is too broken even for that.
NO_END_S = 180


def run_test(program: Path, test: str, scratch: Path) -> tuple[int, str]:
    try:
        done = subprocess.run([str(program), "--only", test, "--scratch", str(scratch)], capture_output=True, text=True,
                              errors="replace", timeout=NO_END_S)
    except subprocess.TimeoutExpired:
        return 124, f"no end after {NO_END_S} s, and its own watchdog did not end it"
    return done.returncode, "\n".join(done.stdout.splitlines()[:3])[:600]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--libraries", type=Path, help="where the built libraries are or go")
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--only", default="", help="controls whose name or test contains this")
    parser.add_argument("--part", type=part_of, default=(1, 1), metavar="2/4")
    parser.add_argument("--first", action="store_true", help="stop at the first that is not caught")
    parser.add_argument("--merge", type=Path, nargs="+", metavar="FILE", help="the reports of all parts")
    args = parser.parse_args()
    if args.merge:
        return merge(args.merge, args.json)
    if not args.work or not args.libraries:
        parser.error("--work and --libraries are needed")
    table = share([entry for entry in json.loads(TABLE.read_text(encoding="utf-8"))
                   if args.only in entry["name"] or args.only in entry["test"]], *args.part)
    wrong = problems(table)
    if wrong or not table:
        print("\n".join(wrong) or "no control is asked for", file=sys.stderr)
        return 1

    copy, build = args.work.resolve() / "source", args.work.resolve() / "build"
    shutil.rmtree(args.work, ignore_errors=True)
    shutil.copytree(SOURCE, copy)
    tools, prefix = Tools(), args.libraries.resolve()
    if libraries.prepare(prefix, prefix.with_name(prefix.name + "_work"), tools.run, tools.generator, programs=False):
        return 1
    compile_it = ["cmake", "--build", str(build), "--target", PROGRAM]
    tools.configure(copy, build, prefix)
    tools.run(compile_it)
    program = build / (PROGRAM + (".exe" if os.name == "nt" else ""))

    # Each test once, while every piece is in place.
    whole = {test: run_test(program, test, args.work) for test in dict.fromkeys(entry["test"] for entry in table)}
    results: dict[str, dict] = {}

    def tell(entry: dict, caught: bool, said: str) -> None:
        results[entry["name"]] = {"file": entry["file"], "test": entry["test"], "caught": caught, "said": said}
        print(f"{'caught' if caught else 'MISSED'}  {entry['name']}  [{entry['test']}]\n{said}", flush=True)

    for entry in table:
        code, said = whole[entry["test"]]
        if code != 0:
            tell(entry, False, f"the test fails with the code in place: {said}")
    before = None
    for entry in table:
        if args.first and not all(result["caught"] for result in results.values()):
            break
        if entry["name"] in results:
            continue
        if before:  # goes back in together with the next change: one build for both
            shutil.copyfile(SOURCE / before, copy / before)
        before = entry["file"]
        text = (SOURCE / before).read_bytes().decode("utf-8")
        (copy / before).write_bytes(text.replace(entry["code"], entry["without"]).encode("utf-8"))
        try:
            tools.run(compile_it)
        except subprocess.CalledProcessError:
            tell(entry, False, "the sources without it do not compile")
            continue
        code, said = run_test(program, entry["test"], args.work)
        tell(entry, code != 0, said)
    ok = len(results) == len(table) and all(result["caught"] for result in results.values())
    args.json.write_text(json.dumps({"ok": ok, "controls": results}, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(result['caught'] for result in results.values())} of {len(table)} caught")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
