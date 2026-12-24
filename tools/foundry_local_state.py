"""What a tool with a window remembers between two starts: small JSON files in this checkout's own ``.godzip_foundry/``.

The folder is ignored by Git and by GODZIP's archives, belongs to one checkout and is never the app's own settings (no
registry, no ``%APPDATA%``). One file per tool; a missing or broken file is an empty memory, never an error.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import threading
from typing import Any, Mapping

FOLDER = ".godzip_foundry"


def state_path(repo_root: Path, name: str) -> Path:
    return Path(repo_root).resolve() / FOLDER / f"{name}.json"


def load(repo_root: Path, name: str) -> dict[str, Any]:
    try:
        held = json.loads(state_path(repo_root, name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def save(repo_root: Path, name: str, changes: Mapping[str, Any]) -> None:
    """Put ``changes`` over what is remembered, in one step: written beside the file first, under a name of this process
    and thread, so two open windows never write into the same half-finished file. Nothing is written for no change."""
    held = load(repo_root, name)
    kept = {**held, **{str(key): value for key, value in changes.items()}}
    if kept == held:
        return
    path = state_path(repo_root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        staged.write_text(json.dumps(kept, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)
