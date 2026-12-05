"""Reverse the v3 owner-file layout of one settings profile back to the one-file ``settings_v2.json``.

Downgrade is unsupported; this is the one operator command that makes it possible. Run it on a CLOSED profile (no
saver, Settings or Dashboard process using it): there is no cross-process lock.

    PY tools/settings_reverse_split.py --profile {Screensaver,Dashboard} [--base DIR]

``--base`` is the folder that holds ``SRPSS`` / ``SRPSS_Dashboard`` (default: the real AppData folder; give a copy to
try it first). The profile is loaded through the store (a finished or unfinished redo record is replayed in memory),
the whole image is written to ``settings_v2.json`` with the owner-file serialiser (``core.settings.owner_files
.serialize_owner``: the ``main`` envelope with the whole snapshot as its one partition and ``version`` 2) through the
writer's atomic replace, and only after that write is durable are ``settings_v3.json``, ``settings_v3.visualizer.json``,
``settings_v3.terrain.json`` and ``settings_v3.commit.json`` removed (the image is the join of all the owner files). A profile that failed to load cleanly is refused (nothing is written), and so
is one with no v3 file. An existing ``settings_v2.json`` is replaced by the store's image: it is the older copy.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ONE_FILE_VERSION = 2


class ReverseSplitRefused(Exception):
    """The profile cannot be reversed safely; nothing was written or removed."""


def reverse_split(profile: str, *, base_dir: Path | None = None) -> dict:
    """Write ``settings_v2.json`` from the profile's v3 set, then remove the set. Returns what was written/removed."""
    from core.settings.change_set import MAIN_OWNER
    from core.settings.json_store import JsonSettingsStore, determine_storage_path
    from core.settings.owner_files import legacy_path, owner_paths, record_path, serialize_owner
    from core.settings.persistence import _nested_snapshot, _write_replace

    main = determine_storage_path(profile, base_dir=base_dir)
    if not main.is_file():
        raise ReverseSplitRefused(f"{main} does not exist: the profile is not in the v3 layout")
    target = legacy_path(main)
    store = JsonSettingsStore(storage_path=main, profile=profile)
    if store.had_load_failure():
        raise ReverseSplitRefused(f"{main}: the profile did not load cleanly ({dict(store.load_failure_owners())})")
    snapshot = _nested_snapshot({key: store.peek(key) for key in store.allKeys()})
    data = serialize_owner(MAIN_OWNER, profile=profile, partition=snapshot, metadata=dict(store.metadata()),
                           version=ONE_FILE_VERSION)
    _write_replace(target, data)                                    # durable before anything is removed
    removed = []
    for path in (*owner_paths(main).values(), record_path(main)):
        if path.exists():
            path.unlink()
            removed.append(path)
    return {"written": target, "removed": removed, "bytes": len(data)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", required=True, choices=("Screensaver", "Dashboard"))
    parser.add_argument("--base", type=Path, default=None, help="folder holding SRPSS / SRPSS_Dashboard (default AppData)")
    args = parser.parse_args(argv)
    try:
        result = reverse_split(args.profile, base_dir=args.base)
    except ReverseSplitRefused as exc:
        print(f"refused: {exc}")
        return 1
    print(f"wrote {result['written']} ({result['bytes']} bytes); removed {[p.name for p in result['removed']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
