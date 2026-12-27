"""Which build of a module a finished product carries, when another run has compiled that module.

``tools/github_remote_build.py`` (``admit_build``) compares the two commits and writes the identity beside the module's own
manifest; whoever has the product reads both here. Standard library only: a clean Debian does it too.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

MANIFEST_NAME = "remote_build_manifest.json"
IDENTITY_NAME = "product_native_identity.json"
_FORMS = {"native_commit": r"[0-9a-f]{40}", "product_commit": r"[0-9a-f]{40}",
          "native_run_id": r"[1-9][0-9]*", "native_run_attempt": r"[1-9][0-9]*"}


def read_identity(folder: Path, target: str, product_commit: str | None = None) -> tuple[dict, dict]:
    """The manifest and the identity in ``folder``. Refused (ValueError) unless both name the same build of ``target``,
    admitted for ``product_commit`` where the caller knows it."""
    try:
        manifest, identity = (json.loads((folder / name).read_text(encoding="utf-8")) for name in (MANIFEST_NAME, IDENTITY_NAME))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{folder} does not say which build it holds: {exc}") from exc
    if not all(isinstance(identity.get(name), str) and re.fullmatch(form, identity[name]) for name, form in _FORMS.items()):
        raise ValueError(f"the identity in {folder} is incomplete")
    said = {"target": target, "commit": identity["native_commit"], "github_run_id": identity["native_run_id"],
            "github_run_attempt": identity["native_run_attempt"]}
    if any(manifest.get(name) != value for name, value in said.items()):
        raise ValueError(f"the manifest and the identity in {folder} name different builds")
    if product_commit is not None and identity["product_commit"] != product_commit:
        raise ValueError(f"the build in {folder} was admitted for {identity['product_commit']}, not for {product_commit}")
    return manifest, identity
