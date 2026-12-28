"""What ``qsb`` made of a shader's text, kept for the next time the same text is baked.

``tools/regen_qrc.py --shaders`` and its ``--check``, and every test that holds a committed pack against its text, bake
some 580 packs to compare them, nearly all of them unchanged since the last time. ``qsb`` gives the same bytes for the same
text, so each is kept in owner scratch, which every worktree of this machine shares, under a key of all that decides
them: the text as it is baked, its stage, the arguments and the compiler itself (``qsb`` and Qt's shader library, by their
bytes). Another text, another target or another Qt is another key. A build on GitHub starts with nothing kept and bakes
every pack.
"""
from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

#: A pack nobody asked for in so many days is dropped when a new one is kept.
KEPT_DAYS = 14
_DIGEST = hashlib.sha256().digest_size


def _home() -> Path:
    from tools.artifact_paths import scratch_root

    return scratch_root("shader_bakes")


@lru_cache(maxsize=4)
def compiler(qsb: Path) -> str | None:
    """The compiler by its bytes: ``qsb`` and Qt's shader library beside it. None: the library was not found."""
    beside = [found for folder in (qsb.parent, qsb.parent / "lib", qsb.parent / "Qt" / "lib")
              for found in sorted(folder.glob("*Qt6ShaderTools*")) if found.is_file()]
    if not beside:
        return None
    whole = hashlib.sha256()
    for file in (qsb, *beside):
        whole.update(hashlib.sha256(file.read_bytes()).digest())
    return whole.hexdigest()


def key(qsb: Path, text: str, name: str, targets: Sequence[str]) -> str | None:
    """The name a pack is kept under; None: it is not kept (the compiler is not known whole)."""
    made_by = compiler(qsb)
    if made_by is None:
        return None
    return hashlib.sha256("\0".join((made_by, Path(name).suffix, *targets, text)).encode("utf-8")).hexdigest()


def recall(kept: str) -> bytes | None:
    """The pack kept as ``kept``, or None: never kept, or no longer what was written."""
    file = _home() / kept
    try:
        held = file.read_bytes()
        os.utime(file)                       # asked for: kept for another while
    except OSError:
        return None
    pack = held[_DIGEST:]
    return pack if pack and hashlib.sha256(pack).digest() == held[:_DIGEST] else None


def keep(kept: str, pack: bytes) -> None:
    """``pack`` for the next time; a folder that cannot be written keeps nothing."""
    home = _home()
    temporary = home / f"{kept}.{os.getpid()}.tmp"
    try:
        home.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(hashlib.sha256(pack).digest() + pack)
        temporary.replace(home / kept)
        _drop_old(home)
    except OSError:
        temporary.unlink(missing_ok=True)


@lru_cache(maxsize=1)
def _drop_old(home: Path) -> None:
    """Once a process: what nobody asked for in ``KEPT_DAYS``."""
    oldest = time.time() - KEPT_DAYS * 86400
    for file in home.iterdir():
        try:
            if file.stat().st_mtime < oldest:
                file.unlink()
        except OSError:                      # another process asks for it or drops it
            continue
