"""The search that learns: libFuzzer asks ``tests/search/main.cpp`` of file after file, for each kind of file apart
(Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md, "Damaged files made by chance"). It runs on GitHub's Linux machines,
started by hand (``.github/workflows/audio-search.yml``); a short one runs on any Linux with clang.

    python native/audio/build.py --build-dir DIR --libraries DIR --searched
    python native/audio/search.py starts --build-dir DIR --to STARTS                 (what our own tests damage: small, no music)
    python native/audio/search.py run FORMAT --build-dir DIR --starts STARTS --kept KEPT --failing FAILING --minutes 20
    python native/audio/search.py again FILE... --build-dir DIR                      (what is wrong with a file that was found)

``KEPT`` is the smallest set of files that reaches everything that was ever reached, and where the next search goes on.
``FAILING`` gets one folder for each cause: the smallest file with it, and in words what was wrong. A file begins with the
few bytes of ``tests/search/input.h`` that say what was done with it. The exit code is 1 when anything was found.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FORMATS = ("pcm", "flac", "mp3", "opus", "vorbis", "alac", "wavpack", "aac", "ape")
#: The tests that damage files (``survive`` in tests/support.h). What they would damage is what the search begins with.
TESTS = (
    "broken_wav_and_aiff_files_harm_nobody", "flac_broken_files_harm_nobody", "mp3_broken_files_harm_nobody",
    "opus_broken_files_harm_nobody", "vorbis_broken_files_harm_nobody", "alac_and_mp4_cut_and_broken_files_harm_nobody",
    "wavpack_broken_files_harm_nobody", "aac_cut_and_broken_files_harm_nobody", "ape_broken_files_harm_nobody",
    "damaged_tags_never_keep_a_song_from_being_played_as_it_is", "mp4_says_in_a_box_how_loud_it_is",
)
#: A whole trial has at most 10 s for each of its stretches (``Limits``); a file on which it never ends is stopped here.
SECONDS_OF_A_FILE = 60
#: One allocation, and the whole program with what the checker itself keeps.
MB_AT_ONCE, MB_IN_ALL = 512, 3000
#: One fault may stop at thousands of files. So many of the smallest are looked at.
LOOKED_AT = 400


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
    done = subprocess.run([str(program), f"-timeout={SECONDS_OF_A_FILE}", f"-malloc_limit_mb={MB_AT_ONCE}", f"-rss_limit_mb={MB_IN_ALL}", str(file)],
                          capture_output=True, text=True, errors="replace", env=_environment())
    return said(done.stderr) if done.returncode else ("", "")


def again(program: Path, files: list[Path]) -> int:
    wrong = 0
    for file in files:
        cause, text = _ask(program, file)
        wrong += bool(cause)
        print(f"{file}: {text or 'nothing is wrong'}", flush=True)
    return 1 if wrong else 0


def sort_out(program: Path, found: list[Path], failing: Path, jobs: int) -> list[str]:
    """One folder for each cause, with the smallest file that has it. In words, what there is."""
    found = sorted(found, key=lambda file: file.stat().st_size)
    with ThreadPoolExecutor(jobs) as pool:
        asked = list(pool.map(lambda file: _ask(program, file), found[:LOOKED_AT]))
    causes: dict[str, list[tuple[Path, str]]] = {}
    for file, (cause, text) in zip(found, asked):
        causes.setdefault(cause or "nothing when it is asked alone", []).append((file, text))
    told = []
    for number, (cause, files) in enumerate(sorted(causes.items(), key=lambda one: -len(one[1])), 1):
        folder = failing / f"{number:02}"
        folder.mkdir(parents=True)
        file, text = files[0]
        shutil.copy(file, folder / "file")
        told.append(f"{number:02}: {len(files)} files: {cause}")
        (folder / "what.txt").write_text(f"{cause}\n{len(files)} files, the smallest of {file.stat().st_size} bytes ({file.name})\n\n{text}\n", encoding="utf-8")
    if len(found) > LOOKED_AT:
        told.append(f"{len(found) - LOOKED_AT} larger files were not looked at")
    return told


def run(program: Path, name: str, starts_in: Path, kept: Path, failing: Path, minutes: float, jobs: int) -> int:
    begin, work = starts_in / name, kept.with_name(kept.name + "_work")
    for folder in (work, failing):
        shutil.rmtree(folder, ignore_errors=True)
    kept.mkdir(parents=True, exist_ok=True)
    (work / "found").mkdir(parents=True)
    corpus, smallest = work / "corpus", work / "smallest"
    shutil.copytree(kept, corpus)
    limits = [f"-timeout={SECONDS_OF_A_FILE}", f"-malloc_limit_mb={MB_AT_ONCE}", f"-rss_limit_mb={MB_IN_ALL}"]
    longest = max(file.stat().st_size for folder in (begin, corpus) for file in folder.iterdir())
    # Each job tries on its own and tells the others what is new; a file that fails stops none.
    subprocess.run([str(program), f"-fork={jobs}", "-ignore_crashes=1", "-ignore_timeouts=1", "-ignore_ooms=1",
                    f"-max_total_time={int(minutes * 60)}", f"-max_len={longest}", *limits, f"-artifact_prefix={work / 'found'}/",
                    str(corpus), str(begin)], env=_environment())
    found = list((work / "found").iterdir())
    smallest.mkdir()
    merged = subprocess.run([str(program), "-merge=1", *limits, f"-artifact_prefix={work / 'merge'}-", str(smallest), str(corpus)], env=_environment(),
                            capture_output=True, text=True, errors="replace")
    if merged.returncode == 0 and any(smallest.iterdir()):
        shutil.rmtree(kept)
        shutil.copytree(smallest, kept)
    else:
        print(f"[SEARCH] the files were not made fewer, so nothing new is kept:\n{merged.stderr[-3000:]}", flush=True)
    files = list(kept.iterdir())
    print(f"[SEARCH] {name}: {len(files)} files are kept, {sum(f.stat().st_size for f in files) // 1024} KB", flush=True)
    told = sort_out(program, found, failing, jobs) if found else []
    for line in told:
        print(f"[SEARCH] {name} {line}", flush=True)
    shutil.rmtree(work, ignore_errors=True)
    return 1 if told or merged.returncode else 0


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
