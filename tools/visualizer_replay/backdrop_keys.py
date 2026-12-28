"""Small keyed proofs that every level of the backdrop pyramid still holds what it held: ``pixel_keys.py`` for the blurred
picture behind the cards.

    backdrop_keys.py check               build the pyramid of one still again and name every level that moved
    backdrop_keys.py take --why TEXT     take every level anew, or for the first time

One key a level (the halvings, the scratch, the light and the heavy output), built by the core on Vulkan in the process's
hidden host over a picture made in code, at one size, and read back whole. Only the sums of a level's parts are kept. The
pyramid's shaders are inside the core's module: change one, build, then check.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.visualizer_replay.pixel_keys import PARTS, card, files_sum, moved_parts, path_of, picture_sums, stored, write  # noqa: E402

STORE, SIZE = "backdrop", (1280, 720)
CORE = ROOT / "native" / "core"
#: Seconds given at most for the core to build the levels and read them back.
WAIT_S = 20.0


def packs_sum() -> str:
    """One sum over what a level is built with: the pyramid's shaders, the code that runs them and the core's ABI."""
    return files_sum([*sorted((CORE / "shaders").glob("backdrop*")), CORE / "src" / "backdrop.cpp"])


def drawn(size: tuple[int, int]) -> tuple[dict[str, str], dict]:
    """(level -> its sums, the card and driver)."""
    from tools.visualizer_live_check import isolate_profile_paths

    with tempfile.TemporaryDirectory(prefix="srpss_backdrop_keys_", ignore_cleanup_errors=True) as profile:
        isolate_profile_paths(Path(profile))
        import numpy
        from tools.native_transition_capture import NativeTransitionCapture

        capture, backdrop = NativeTransitionCapture(*size), None
        try:
            capture.layer.present(capture._presentation_images("backdrop_keys")[0])
            capture._settle()
            backdrop = capture.core.backdrop(capture._root)
            backdrop.item.setWidth(size[0])
            backdrop.item.setHeight(size[1])
            backdrop.request_build(readback=True)
            levels, until = None, time.monotonic() + WAIT_S
            while levels is None:
                if time.monotonic() > until:
                    raise RuntimeError(f"the levels were not read back: {backdrop.state()}")
                capture._frames(1)
                levels = backdrop.levels()
            return {level.name: picture_sums(numpy.frombuffer(level.rgba, numpy.uint8)[:level.width * level.height * 4]
                                             .reshape(level.height, level.width, 4)) for level in levels}, card()
        finally:
            if backdrop is not None:
                backdrop.destroy()
            capture.close()


def check() -> int:
    store, begun = stored(STORE), time.perf_counter()
    sums, on = drawn(tuple(store["size"]))
    held = {name: entry["pictures"][0] for name, entry in store["entries"].items()}
    moved = {name: "is not built" if name not in sums else "has no key" if name not in held else
             f"{len(moved_parts(held[name], sums[name]))} of {PARTS[0] * PARTS[1]} parts"
             for name in sorted({*held, *sums}) if held.get(name) != sums.get(name)}
    print(f"backdrop: {'SAME' if not moved else 'MOVED: ' + ', '.join(moved)}; {len(held)} keys, {time.perf_counter() - begun:.0f} s")
    for name, what in moved.items():
        print(f"   {name}: {what}")
    if moved and on != store["card"]:
        print(f"   drawn on {on}, taken on {store['card']}: draw the tree before the change here to know which of the two it is")
    if not moved and store["packs"] != packs_sum():
        write(STORE, {**store, "packs": packs_sum()})
        print("   held against today's shaders and core from now on: commit the store along with them")
    return min(len(moved), 1)


def take(why: str) -> int:
    sums, on = drawn(SIZE)
    write(STORE, {"size": list(SIZE), "card": on, "packs": packs_sum(), "entries": {
        name: {"taken": date.today().isoformat(), "why": why, "pictures": [sums[name]]} for name in sorted(sums)}})
    print(f"backdrop: took {', '.join(sorted(sums))}; {path_of(STORE).stat().st_size} bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("do", choices=("check", "take"))
    parser.add_argument("--why", default="", help="take: what changed the levels, in a few words")
    args = parser.parse_args(argv)
    if args.do == "take" and not args.why:
        parser.error("take names its --why")
    return take(args.why) if args.do == "take" else check()


if __name__ == "__main__":
    raise SystemExit(main())
