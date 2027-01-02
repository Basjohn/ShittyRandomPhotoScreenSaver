"""Keep Markdown docs inside the 120-column limit (operator, 12 Dec: line edits kept overflowing it).

``python tools/doc_wrap.py FILE...`` lists every prose line over the limit; ``--fix`` reflows only the blocks that
hold one. A block is a paragraph or one list item with its continuation lines (same indent); it is refilled greedily
at its own indent, breaking only at spaces outside backtick spans, so paths and code stay whole. Code fences, tables,
headings, HTML and blank lines are never touched, and a block with no over-long line is left byte for byte. A single
unbreakable token longer than the limit stays on its own line and is allowed. Exit 1 while anything else is over.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LIMIT = 120
_ITEM = re.compile(r"^(\s*)((?:[-*+]|\d+[.)])\s+(?:\[[ x~]\]\s+)?)")
_FENCE = re.compile(r"^\s*(```|~~~)")
_MARKER = re.compile(r"[-*+]|\d+[.)]")


def _skip(line: str) -> bool:
    stripped = line.strip()
    return (not stripped or stripped.startswith(("#", "|", "<", ">")) or stripped.startswith("---")
            or stripped in ("***", "___"))


def _tokens(text: str) -> list[str]:
    """Words, with each backtick span (and what touches it) kept as one token."""
    tokens: list[str] = []
    current = ""
    in_code = False
    for char in text:
        if char == "`":
            in_code = not in_code
        if char == " " and not in_code:
            if current:
                tokens.append(current)
            current = ""
        else:
            current += char
    if current:
        tokens.append(current)
    return tokens


def _fill(first_prefix: str, rest_prefix: str, words: list[str]) -> list[str]:
    lines: list[str] = []
    current = first_prefix
    has_word = False
    for word in words:
        candidate = current + (" " if has_word else "") + word
        if has_word and len(candidate) > LIMIT:
            # A dash or "5." at a line's beginning would be an item of a list: the word before it comes along.
            kept, _, last = current.rpartition(" ")
            if _MARKER.fullmatch(word) and kept.strip() and len(kept) >= len(first_prefix if not lines else rest_prefix):
                current, word = kept, f"{last} {word}"
            lines.append(current)
            current = rest_prefix + word
        else:
            current = candidate
        has_word = True
    lines.append(current)
    return lines


def _blocks(lines: list[str]):
    """Yield (start, end) of reflowable blocks; end is exclusive."""
    index = 0
    in_fence = False
    while index < len(lines):
        line = lines[index]
        if _FENCE.match(line):
            in_fence = not in_fence
            index += 1
            continue
        if in_fence or _skip(line):
            index += 1
            continue
        item = _ITEM.match(line)
        own = len(line) - len(line.lstrip(" "))
        # A list item's continuation lines sit deeper than its marker, at whatever indent the doc uses (the first
        # continuation line names it); a paragraph's sit at its own indent.
        indent = len(item.group(1)) + len(item.group(2)) if item else own
        end = index + 1
        while end < len(lines):
            nxt = lines[end]
            if _FENCE.match(nxt) or _skip(nxt) or _ITEM.match(nxt):
                break
            depth = len(nxt) - len(nxt.lstrip(" "))
            if item and end == index + 1 and depth > own:
                indent = depth
            elif depth != indent:
                break
            end += 1
        yield index, end, indent
        index = end


def process(text: str, fix: bool) -> tuple[str, list[int]]:
    lines = text.split("\n")
    out: list[str] = []
    cursor = 0
    for start, end, indent in _blocks(lines):
        out.extend(lines[cursor:start])
        block = lines[start:end]
        if fix and any(len(line) > LIMIT for line in block):
            first = block[0]
            item = _ITEM.match(first)
            first_prefix = (item.group(1) + item.group(2)) if item else first[: len(first) - len(first.lstrip(" "))]
            words: list[str] = []
            for position, line in enumerate(block):
                body = line[len(first_prefix):] if position == 0 else line.lstrip(" ")
                words.extend(_tokens(body))
            block = _fill(first_prefix, " " * indent, words)
        out.extend(block)
        cursor = end
    out.extend(lines[cursor:])
    in_fence = False
    over: list[int] = []
    for number, line in enumerate(out, 1):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence and not line.strip().startswith("|") and len(line) > LIMIT:
            item = _ITEM.match(line)
            body = line[len(item.group(0)):] if item else line.strip()
            if len(_tokens(body)) > 1:  # one unbreakable token (a long test id or path) is allowed its own line
                over.append(number)
    return "\n".join(out), over


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--fix", action="store_true", help="reflow the blocks holding an over-long line")
    args = parser.parse_args(argv)
    others = [str(path) for path in args.files if path.suffix.lower() != ".md"]
    if others:
        # It reads Markdown only: in code it would join statements into the prose around them (12 Dec).
        parser.error("Markdown files only, not " + ", ".join(others))
    status = 0
    for path in args.files:
        raw = path.read_bytes().decode("utf-8")
        newline = "\r\n" if "\r\n" in raw else "\n"
        text, over = process(raw.replace("\r\n", "\n"), args.fix)
        if args.fix and text != raw.replace("\r\n", "\n"):
            path.write_bytes(text.replace("\n", newline).encode("utf-8"))
        for number in over:
            print(f"{path}:{number}: over {LIMIT}")
        status = status or (1 if over else 0)
    return status


if __name__ == "__main__":
    sys.exit(main())
