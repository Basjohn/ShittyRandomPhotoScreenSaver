"""The search that learns: libFuzzer asks ``tests/search/main.cpp`` of file after file, for each kind of file apart
(Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md, "Damaged files made by chance"). It runs on GitHub's Linux machines,
started by hand (``.github/workflows/audio-search.yml``); a short one runs on any Linux with clang.

    python native/audio/build.py --build-dir DIR --libraries DIR --searched
    python native/audio/search.py starts --build-dir DIR --to STARTS                 (what our own tests damage: small, no music)
    python native/audio/search.py run FORMAT --build-dir DIR --starts STARTS --kept KEPT --failing FAILING --minutes 20
    python native/audio/search.py again FILE... --build-dir DIR                      (what is wrong with a file that was found)

``KEPT`` is the smallest set of files that reaches everything that was ever reached, and where the next search goes on.
``FAILING`` gets one folder for each cause: the smallest file with it, and in words what was wrong. A file begins with the
few bytes of ``tests/search/input.h`` that say what was done with it. The exit code is 1 when anything was found, and when
there was no search: the program did not start or stopped by itself, it tried no file, or there is nothing to keep.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FORMATS = ("pcm", "flac", "mp3", "opus", "vorbis", "alac", "wavpack", "aac", "ape")
#: The tests that damage files (``survive`` in tests/support.h). What they would damage is what the search begins with.
TESTS = (
    "broken_wav_and_aiff_files_harm_nobody", "flac_broken_files_harm_nobody", "mp3_broken_files_harm_nobody",
    "opus_broken_files_harm_nobody", "vorbis_broken_files_harm_nobody", "alac_and_mp4_cut_and_broken_files_harm_nobody",
    "wavpack_broken_files_harm_nobody", "aac_cut_and_broken_files_harm_nobody", "he_aac_damage_costs_only_itself", "ape_broken_files_harm_nobody",
    "damaged_tags_never_keep_a_song_from_being_played_as_it_is", "mp4_says_in_a_box_how_loud_it_is",
)
#: A whole trial has at most 10 s for each of its stretches (``Limits``); a file on which it never ends is stopped here.
SECONDS_OF_A_FILE = 60
#: One allocation, and the whole program with what the checker itself keeps.
MB_AT_ONCE, MB_IN_ALL = 512, 3000
#: One fault may stop at thousands of files. So many of the smallest are looked at, and only as long as there is time. The
#: minutes are for making the kept files fewer and for sorting the failing ones, each: the machine is not given for ever.
LOOKED_AT = 400
MINUTES_AFTER = 8
NOT_ASKED = "not looked at any more"


def _environment() -> dict[str, str]:
    checks = {"ASAN_OPTIONS": "quarantine_size_mb=32", "UBSAN_OPTIONS": "print_stacktrace=1"}
    return {**os.environ, **checks}


def starts(build: Path, to: Path) -> int:
    for name in FORMATS:
        (to / name).mkdir(parents=True, exist_ok=True)
    only = [word for name in TESTS for word in ("--only", name)]
    subprocess.run([str(build / "srpss_audio_tests"), "--starts", str(to), *only], check=True, env=_environment())
    for name in FORMATS:
        files = list((to / name).iterdir())
        print(f"[SEARCH] {name}: {len(files)} files to begin with, {sum(f.stat().st_size for f in files) // 1024} KB", flush=True)
        if not files:
            return 1
    return 0


def said(text: str) -> tuple[str, str]:
    """What a stopped program said was wrong: the cause without its numbers, by which files are sorted, and all of it."""
    lines = text.splitlines()
    first = next((i for i, line in enumerate(lines) if re.search(r"^WRONG: |runtime error: |ERROR: \w+Sanitizer|ERROR: libFuzzer", line)), None)
    if first is None:
        return "nothing any more", text[-2000:]
    # Where: the line that is named itself, or the first one on the way there that is ours or a library's.
    place = next((found.group(1) for line in lines[first:] if (found := re.search(r"/(?:native/audio|libraries\w*)/(.+?:\d+)", line))
                  and "/tests/" not in line), "")
    cause = re.sub(r"0x[0-9a-f]+|-?\d+(\.\d+)?", "N", re.sub(r"^==\d+==", "", lines[first]).split("runtime error:")[-1].strip())
    return f"{cause} {place}".strip(), "\n".join(lines[first:first + 60])


def _ask(program: Path, file: Path) -> tuple[str, str]:
    try:
        done = subprocess.run([str(program), f"-timeout={SECONDS_OF_A_FILE}", f"-malloc_limit_mb={MB_AT_ONCE}", f"-rss_limit_mb={MB_IN_ALL}", str(file)],
                              capture_output=True, text=True, errors="replace", env=_environment(), timeout=2 * SECONDS_OF_A_FILE)
    except subprocess.TimeoutExpired:
        return "it did not even stop when its own time was over", ""
    return said(done.stderr) if done.returncode else ("", "")


def again(program: Path, files: list[Path]) -> int:
    wrong = 0
    for file in files:
        cause, text = _ask(program, file)
        wrong += bool(cause)
        print(f"{file}: {text or 'nothing is wrong'}", flush=True)
    return 1 if wrong else 0


def sort_out(program: Path, found: list[Path], failing: Path, jobs: int, minutes: float = MINUTES_AFTER) -> list[str]:
    """One folder for each cause, with the smallest file that has it. In words, what there is."""
    # Those on which it never ended come last, by the name libFuzzer gives them: each takes a whole minute once more.
    found = sorted(found, key=lambda file: (file.name.startswith("timeout-"), file.stat().st_size))
    until = time.monotonic() + minutes * 60

    def ask(file: Path) -> tuple[str, str]:
        return _ask(program, file) if time.monotonic() < until else (NOT_ASKED, "")

    with ThreadPoolExecutor(jobs) as pool:
        asked = list(pool.map(ask, found[:LOOKED_AT])) + [(NOT_ASKED, "")] * len(found[LOOKED_AT:])
    causes: dict[str, list[tuple[Path, str]]] = {}
    for file, (cause, text) in zip(found, asked, strict=True):
        causes.setdefault(cause or "nothing when it is asked alone", []).append((file, text))
    told = []
    for number, (cause, files) in enumerate(sorted(causes.items(), key=lambda one: -len(one[1])), 1):
        folder = failing / f"{number:02}"
        folder.mkdir(parents=True)
        file, text = files[0]
        shutil.copy(file, folder / "file")
        told.append(f"{number:02}: {len(files)} files: {cause}")
        (folder / "what.txt").write_text(f"{cause}\n{len(files)} files, the smallest of {file.stat().st_size} bytes ({file.name})\n\n{text}\n", encoding="utf-8")
    return told


def _search(command: list[str]) -> tuple[int, int]:
    """Runs the search and shows what it says. Its exit code, and how many files it has tried by its own count."""
    tried = 0
    with subprocess.Popen(command, env=_environment(), stderr=subprocess.PIPE, text=True, errors="replace") as search:
        for line in search.stderr:
            print(line, end="", flush=True)
            if count := re.match(r"#(\d+): cov: ", line):
                tried = max(tried, int(count[1]))
    return search.returncode, tried


def run(program: Path, name: str, starts_in: Path, kept: Path, failing: Path, minutes: float, jobs: int) -> int:
    # Both folders are of use at any moment, should the machine be taken away: what is new goes straight into the kept ones,
    # and what fails lies where it is handed out from.
    begin, smallest, found_in = starts_in / name, kept.with_name(kept.name + "_smallest"), failing / "found"
    for folder in (smallest, failing):
        shutil.rmtree(folder, ignore_errors=True)
    for folder in (kept, smallest, found_in):
        folder.mkdir(parents=True, exist_ok=True)
    limits = [f"-timeout={SECONDS_OF_A_FILE}", f"-malloc_limit_mb={MB_AT_ONCE}", f"-rss_limit_mb={MB_IN_ALL}"]
    longest = max(file.stat().st_size for folder in (begin, kept) for file in folder.iterdir())
    # Each job tries on its own and tells the others what is new; a file that fails stops none.
    code, tried = _search([str(program), f"-fork={jobs}", "-ignore_crashes=1", "-ignore_timeouts=1", "-ignore_ooms=1",
                           f"-max_total_time={int(minutes * 60)}", f"-max_len={longest}", *limits, f"-artifact_prefix={found_in}/",
                           str(kept), str(begin)])
    wrong = []
    if not tried:
        wrong.append("it has tried no file")
    try:
        merged = subprocess.run([str(program), "-merge=1", *limits, f"-artifact_prefix={found_in}/", str(smallest), str(kept)],
                                env=_environment(), capture_output=True, text=True, errors="replace", timeout=MINUTES_AFTER * 60)
        problem = f"code {merged.returncode}\n{merged.stderr[-3000:]}" if merged.returncode or not any(smallest.iterdir()) else ""
    except subprocess.TimeoutExpired:
        problem = f"not done after {MINUTES_AFTER} minutes"
    if problem:
        wrong.append(f"the kept files could not be made fewer, so all of them stay: {problem}")
    else:
        shutil.rmtree(kept)
        smallest.rename(kept)
    shutil.rmtree(smallest, ignore_errors=True)
    files = list(kept.iterdir())
    print(f"[SEARCH] {name}: {tried} files were tried, {len(files)} are kept, {sum(f.stat().st_size for f in files) // 1024} KB", flush=True)
    if not files:
        wrong.append("nothing is kept")
    found = list(found_in.iterdir())
    if found:
        wrong += sort_out(program, found, failing, jobs)
    elif code:  # which is otherwise that of a file that fails
        wrong.append(f"the search stopped with {code}, and no file says why")
    shutil.rmtree(found_in)
    for line in wrong:
        print(f"[SEARCH] {name} {line}", flush=True)
    return 1 if wrong else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    kinds = parser.add_subparsers(dest="what", required=True)
    one = kinds.add_parser("starts")
    one.add_argument("--to", type=Path, required=True)
    two = kinds.add_parser("run")
    two.add_argument("format", choices=FORMATS)
    two.add_argument("--starts", type=Path, required=True)
    two.add_argument("--kept", type=Path, required=True)
    two.add_argument("--failing", type=Path, required=True)
    two.add_argument("--minutes", type=float, required=True)
    two.add_argument("--jobs", type=int, default=os.cpu_count(), help="programs at once; usually one for each processor")
    three = kinds.add_parser("again")
    three.add_argument("files", type=Path, nargs="+")
    for kind in (one, two, three):
        kind.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args()
    build = args.build_dir.resolve()
    if args.what == "starts":
        return starts(build, args.to.resolve())
    if args.what == "again":
        return again(build / "srpss_audio_search", args.files)
    return run(build / "srpss_audio_search", args.format, args.starts.resolve(), args.kept.resolve(), args.failing.resolve(), args.minutes, args.jobs)


if __name__ == "__main__":
    sys.exit(main())
