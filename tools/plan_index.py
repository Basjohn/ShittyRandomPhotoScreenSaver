"""Every plan starts with a rough summary and an index (operator, 16 Dec 2026): build the index, check both.

``python tools/plan_index.py`` checks every plan; name files to check only those. ``--fix`` writes each index from the
plan's own headings and never removes other text: an introduction between the index and the first section is named, so
that it gets a heading. The summary is written by hand: the tool only says where one is missing. Exit 1 while a plan
lacks either or its index does not match its headings.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.doc_wrap import process

ROOT = Path(__file__).resolve().parents[1]
PLANS = ("Current_Plan.md", "Linux_Plan.md", "Future_Work.md", "Docs/Tasks/**/*.md", "Docs/Future_Work/**/*.md",
         "Docs/Historical_Work/**/*.md")
TITLE_LIMIT = 90
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def plan_files(root: Path = ROOT) -> list[Path]:
    return sorted({path for pattern in PLANS for path in root.glob(pattern)})


def headings(lines: list[str]) -> list[tuple[int, int, str, str]]:
    """(line, level, text, anchor) of each heading outside code fences; anchors as GitHub makes them."""
    found, used, fenced = [], {}, False
    for number, line in enumerate(lines):
        if _FENCE.match(line):
            fenced = not fenced
        match = None if fenced else _HEADING.match(line)
        if match is None:
            continue
        text = _LINK.sub(r"\1", match.group(2))
        slug = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
        count = used.get(slug, 0)
        used[slug] = count + 1
        found.append((number, len(match.group(1)), text, f"{slug}-{count}" if count else slug))
    return found


def build_index(lines: list[str]) -> list[str]:
    """The plan's sections at its two highest levels, after its title, summary and index."""
    sections = headings(lines)[3:]
    levels = sorted({level for _line, level, _text, _anchor in sections})[:2]
    out = []
    for _line, level, text, anchor in sections:
        if level in levels:
            title = text.replace("[", "(").replace("]", ")")
            if len(title) > TITLE_LIMIT:
                title = title[:TITLE_LIMIT].rsplit(" ", 1)[0].rstrip(" ,;:.(") + "…"
            if title.count("`") % 2:
                title = title.replace("`", "")
            out.append("  " * levels.index(level) + f"- [{title}](#{anchor})")
    return process("\n".join(out), fix=True)[0].split("\n") if out else []


def check(text: str, fix: bool = False) -> tuple[str, list[str]]:
    """The text (its index rebuilt with ``fix``) and what the plan still lacks."""
    lines = text.split("\n")
    found = headings(lines)
    if len(found) < 2 or found[1][2] != "Summary":
        return text, ["no '## Summary' as its first section"]
    if len(found) < 3 or found[2][2] != "Index":
        if not fix:
            return text, ["no '## Index' right after the summary"]
        end = found[2][0] if len(found) > 2 else len(lines)
        lines[end:end] = ["## Index", ""]
        found = headings(lines)
    problems = []
    if not "".join(lines[found[1][0] + 1:found[2][0]]).strip():
        problems.append("its summary is empty")
    start, end = found[2][0] + 1, found[3][0] if len(found) > 3 else len(lines)
    wanted = build_index(lines)
    listed = " ".join(lines[start:end]).split()
    if not re.fullmatch(r"(- \[.*\]\(#\S*\)\s*)*", " ".join(listed)):
        problems.append("text between its index and its first section: give it a heading")
    elif not wanted:
        problems.append("no section for its index to name")
    elif listed != " ".join(wanted).split():
        if fix:
            lines[start:end] = ["", *wanted, ""]
        else:
            problems.append("its index does not match its headings (run tools/plan_index.py --fix)")
    return "\n".join(lines), problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path, help="the plans to look at (default: all of them)")
    parser.add_argument("--fix", action="store_true", help="write each index from the plan's headings")
    args = parser.parse_args(argv)
    status = 0
    for path in args.files or plan_files():
        raw = path.read_bytes().decode("utf-8")
        text = raw.replace("\r\n", "\n")
        fixed, problems = check(text, args.fix)
        if fixed != text:
            path.write_bytes((fixed.replace("\n", "\r\n") if "\r\n" in raw else fixed).encode("utf-8"))
        for problem in problems:
            print(f"{path}: {problem}")
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
