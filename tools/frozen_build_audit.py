"""Operator-build-only frozen module audit and deterministic source provenance.

No imports from the application or Qt; this tool runs from the build scripts,
never inside the screensaver. It deliberately cannot attest to physical runtime
behaviour or identify a Windows-installed copy of an SCR.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

# Only material that can contribute to a frozen runtime belongs here. Generated
# build outputs, caches, tests, log files and the .venv must not influence identity.
_SOURCE_ROOTS = (
    "core", "engine", "helpers", "rendering", "sources", "ui", "utilities",
    "utils", "weather", "widgets", "presets", "themes", "resources",
)
_SOURCE_SUFFIXES = frozenset({
    ".py", ".qml", ".js", ".json", ".qrc", ".rcc", ".frag", ".vert", ".qsb",
    ".mesh", ".task", ".spv",
    ".geom", ".glsl", ".png", ".svg", ".jpg", ".jpeg", ".webp",
    ".ogg", ".mp3", ".ico", ".ttf", ".otf", ".wav", ".xml",
})
_ROOT_SOURCES = ("main.py", "main_dashboard.py", "main_diagnostic.py", "versioning.py", "SRPSS.ico")
_REQUIRED_MODULES = frozenset({
    "rendering.native._srpss_native_core",
    "rendering.quick.context_menu",
    "engine.display_manager",
    "engine.screensaver_engine",
    "engine.image_queue",
    "core.sources.image_bans",
    # The engine worker's spawn target (native core P2b slice 5.7): imported by name in the frozen child.
    "core.visualizer_engine.engine_worker",
})

#: The music player in development (``core/smp.py``): its package, its audio core and its test player's module are in no
#: Screensaver and no Dashboard until it is released. ``core.smp`` is only the gate and may ship.
PLAYER_PACKAGE = "smp"
PLAYER_MODULES = ("_srpss_audio_core", "_srpss_audio_listener")

#: The one authority for the native core's bytes is the validated staging copy; the ignored build-tree copy Nuitka
#: embeds is derived from it (``Get-SRPSSNativeCoreNuitkaArguments``) and must equal it.
NATIVE_SIBLING = "release/native_module/_srpss_native_core.pyd"
NATIVE_SIBLING_MANIFEST = "release/native_module/remote_build_manifest.json"
NATIVE_BUILD_COPY = "rendering/native/_srpss_native_core.pyd"
#: The upscaler runtimes the core loads from its own folder (``srpss_ngx.dll``, ``nvngx_dlss.dll``, FFX's loader and
#: upscaler): exactly the DLLs the staged module's manifest lists, each staged beside the core and copied beside the
#: build-tree core (``Get-SRPSSNativeCoreNuitkaArguments``), where Nuitka's data-file include ships it.
NATIVE_STAGED_DIR = "release/native_module"
NATIVE_BUILD_DIR = "rendering/native"

#: The Nuitka trigger modules a compiled process runs when it imports ``PySide6.QtCore`` (the package's and QtCore's
#: own pre/post-load code). None may import another Qt module: the engine worker imports QtCore only and the image
#: workers QtCore and QtGui (R-176: with an executable icon, Nuitka's PySide6 plugin put ``import PySide6.QtWidgets``
#: and QtGui into ``PySide6-postLoad``; ``tools/nuitka_worker_qt_plugin.py`` removes it).
QTCORE_IMPORT_TRIGGERS = frozenset({
    "PySide6-preLoad", "PySide6-postLoad", "PySide6.QtCore-preLoad", "PySide6.QtCore-postLoad",
})


def _tracked_sources(root: Path) -> list[Path]:
    result = [root / name for name in _ROOT_SOURCES if (root / name).is_file()]
    for directory in _SOURCE_ROOTS:
        base = root / directory
        if base.is_dir():
            result.extend(
                p for p in base.rglob("*")
                if p.is_file() and p.suffix.lower() in _SOURCE_SUFFIXES
                and not any(part in {"__pycache__", ".venv", ".venv-linux", "cache", "build", "release"} for part in p.relative_to(root).parts)
            )
    # Critical build configuration participates in the runtime identity.
    result.extend(
        p for p in (
            root / "requirements.txt",
            root / "scripts" / "venv" / "build_nuitka.ps1",
            root / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
            root / "tools" / "build_layout.ps1",
            root / "tools" / "frozen_build_audit.py",
            root / "tools" / "nuitka_worker_qt_plugin.py",
        ) if p.is_file()
    )
    # Required product-build inputs, not arbitrary developer DLL/PYD debris: the core and the runtimes its manifest lists.
    result.extend(p for p in (
        root / "release/native_module/_srpss_native_core.pyd",
        root / "rendering/native/_srpss_native_core.pyd",
    ) if p.is_file())
    for name in native_runtime_names(root):
        result.extend(p for p in (root / NATIVE_STAGED_DIR / name, root / NATIVE_BUILD_DIR / name) if p.is_file())
    return sorted(set(result), key=lambda p: p.relative_to(root).as_posix())


def source_fingerprint(root: Path) -> tuple[str, int]:
    files = _tracked_sources(root)
    if not files or not (root / "main.py").is_file():
        raise ValueError("A valid SRPSS source tree containing main.py is required")
    digest = hashlib.sha256()
    for path in files:
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        contents = path.read_bytes()
        digest.update(len(contents).to_bytes(8, "big"))
        digest.update(hashlib.sha256(contents).digest())
    return digest.hexdigest(), len(files)


def native_runtime_names(root: Path) -> list[str]:
    """The upscaler runtime DLLs the staged module's manifest lists (none when it is absent or unreadable: the
    identity step refuses that separately)."""
    try:
        listed = json.loads((root / NATIVE_SIBLING_MANIFEST).read_text(encoding="utf-8"))["files"]
        return sorted(name[len(NATIVE_STAGED_DIR) + 1:] for name in listed
                      if name.startswith(NATIVE_STAGED_DIR + "/") and name.endswith(".dll")
                      and "/" not in name[len(NATIVE_STAGED_DIR) + 1:])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def native_core_identity(root: Path) -> dict[str, object]:
    """The native core a product build is about to embed: the staged core must match its own manifest and the
    derived build-tree copy must be byte-identical to it. A planted, stale or unmatched copy is refused."""
    sibling, manifest, copy = root / NATIVE_SIBLING, root / NATIVE_SIBLING_MANIFEST, root / NATIVE_BUILD_COPY
    if not sibling.is_file():
        raise ValueError(f"the validated native core is missing: {NATIVE_SIBLING}")
    sibling_hash = _sha256_file(sibling)
    try:
        listed = json.loads(manifest.read_text(encoding="utf-8"))["files"][NATIVE_SIBLING]["sha256"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"{NATIVE_SIBLING_MANIFEST} does not list the staged core: {exc!r}") from exc
    if listed != sibling_hash:
        raise ValueError(f"{NATIVE_SIBLING} is not the build its manifest lists")
    if not copy.is_file():
        raise ValueError(f"the build-tree native core is missing (refresh it from the staged core): {NATIVE_BUILD_COPY}")
    copy_hash = _sha256_file(copy)
    if copy_hash != sibling_hash:
        raise ValueError(f"{NATIVE_BUILD_COPY} is not the staged core (stale or planted); refresh it from "
                         f"{NATIVE_SIBLING}")
    runtimes: dict[str, dict[str, str]] = {}
    for name in native_runtime_names(root):
        staged_path, build_path = f"{NATIVE_STAGED_DIR}/{name}", f"{NATIVE_BUILD_DIR}/{name}"
        staged, built = root / staged_path, root / build_path
        if not staged.is_file():
            raise ValueError(f"the manifest lists the runtime {name} but it is not staged: {staged_path}")
        staged_hash = _sha256_file(staged)
        if json.loads(manifest.read_text(encoding="utf-8"))["files"][staged_path]["sha256"] != staged_hash:
            raise ValueError(f"{staged_path} is not the build its manifest lists")
        if not built.is_file():
            raise ValueError(f"the build-tree runtime is missing (refresh it from the staged one): {build_path}")
        built_hash = _sha256_file(built)
        if built_hash != staged_hash:
            raise ValueError(f"{build_path} is not the staged runtime (stale or planted); refresh it from {staged_path}")
        runtimes[name] = {"sha256": staged_hash, "build_copy_sha256": built_hash}
    stray = sorted(p.name for p in (root / NATIVE_BUILD_DIR).glob("*.dll") if p.name not in runtimes)
    if stray:
        raise ValueError(f"{NATIVE_BUILD_DIR} holds runtimes the manifest does not list: {', '.join(stray)}")
    return {"sha256": sibling_hash, "build_copy_sha256": copy_hash, "staged_path": NATIVE_SIBLING,
            "build_copy_path": NATIVE_BUILD_COPY, "runtimes": runtimes}


def included_modules(report: Path) -> set[str]:
    # iterparse does not materialize a large Nuitka XML tree in memory.
    names: set[str] = set()
    with report.open("rb") as stream:
        for _, element in ET.iterparse(stream, events=("start",)):
            if element.tag == "module" and element.get("name"):
                names.add(element.attrib["name"])
    return names


def _is_player_path(path: str) -> bool:
    parts = path.replace("\\", "/").removeprefix("${cwd}/").lower().split("/")
    return parts[0] == PLAYER_PACKAGE or any(part.startswith(PLAYER_MODULES) for part in parts)


def player_contents(report: Path) -> list[str]:
    """Everything of the music player the report says a product contains: modules, libraries and data files, by name,
    by where they come from and by where they go."""
    found: set[str] = set()
    with report.open("rb") as stream:
        for _, element in ET.iterparse(stream, events=("start",)):
            name = element.get("name") or ""
            if element.tag == "module":
                parts = name.split(".")
                if parts[0] == PLAYER_PACKAGE or parts[-1].startswith(PLAYER_MODULES):
                    found.add(name)
            elif element.tag not in ("data_file", "included_dll", "included_extension"):
                continue
            paths = [element.get(key) or "" for key in ("source_path", "source", "dest_path")]
            if element.tag == "data_file":
                paths.append(name)
            found.update(path for path in paths if path and _is_player_path(path))
    return sorted(found)


def refuse_player(report: Path) -> None:
    """No Screensaver and no Dashboard is published with any of the music player in it."""
    found = player_contents(report)
    if found:
        raise ValueError("the build contains the music player in development: " + ", ".join(found[:8]))


def qt_gui_imports_on_qtcore_import(report: Path) -> tuple[set[str], dict[str, list[str]]]:
    """The QtCore-import triggers the report compiled, and the Qt modules other than QtCore each of them uses."""
    present: set[str] = set()
    found: dict[str, list[str]] = {}
    current = None
    with report.open("rb") as stream:
        for event, element in ET.iterparse(stream, events=("start", "end")):
            if element.tag == "module":
                if event == "start":
                    name = element.get("name")
                    current = name if name in QTCORE_IMPORT_TRIGGERS else None
                    if current is not None:
                        present.add(current)
                else:
                    current = None
            elif event == "start" and element.tag == "module_usage" and current is not None:
                used = element.get("name") or ""
                if used.startswith("PySide6.Qt") and used != "PySide6.QtCore":
                    found.setdefault(current, []).append(used)
    return present, found


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_report(root: Path, report: Path, expected: str) -> dict[str, object]:
    fingerprint, file_count = source_fingerprint(root)
    if fingerprint[:20] != expected:
        raise ValueError("The source changed while Nuitka was compiling; refusing publication")
    refuse_player(report)
    present = included_modules(report)
    absent = sorted(_REQUIRED_MODULES - present)
    if absent:
        raise ValueError("Nuitka omitted critical SRPSS runtime modules: " + ", ".join(absent))
    triggers, gui = qt_gui_imports_on_qtcore_import(report)
    if not triggers:
        raise ValueError("The report shows no PySide6/QtCore load trigger (" + ", ".join(sorted(QTCORE_IMPORT_TRIGGERS))
                         + "): the Qt-weight check cannot run; review tools/nuitka_worker_qt_plugin.py")
    if gui:
        raise ValueError("Importing PySide6.QtCore would load Qt GUI modules in every compiled process (workers "
                         "included): " + "; ".join(f"{name} imports {', '.join(sorted(set(used)))}"
                                                  for name, used in sorted(gui.items())))
    return {
        "schema_version": 1,
        "source_sha256": fingerprint,
        "source_file_count": file_count,
        "required_compiled_modules": sorted(_REQUIRED_MODULES),
        "qtcore_import_triggers_without_gui": sorted(triggers),
        "nuitka_report_sha256": _sha256_file(report),
        "nuitka_report_path": str(report),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fingerprint", "verify", "compare"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--expected", default="")
    parser.add_argument("--artifact", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            if args.receipt is None or args.artifact is None:
                parser.error("compare requires --receipt and --artifact")
            receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
            expected_hash = receipt.get("artifact_sha256")
            if not isinstance(expected_hash, str) or len(expected_hash) != 64:
                raise ValueError("Frozen receipt does not contain a valid artifact SHA-256")
            actual_hash = _sha256_file(args.artifact)
            if actual_hash != expected_hash:
                print(f"[FROZEN-AUDIT] MISMATCH: {args.artifact} differs from build receipt", file=sys.stderr)
                print(f"[FROZEN-AUDIT] Expected: {expected_hash}", file=sys.stderr)
                print(f"[FROZEN-AUDIT] Actual:   {actual_hash}", file=sys.stderr)
                return 1
            print(f"[FROZEN-AUDIT] MATCH: {args.artifact} has the compiled build's exact SHA-256")
            return 0
        if args.root is None:
            parser.error(f"{args.command} requires --root")
        root = args.root.resolve(strict=True)
        native = native_core_identity(root)
        if args.command == "fingerprint":
            print(source_fingerprint(root)[0][:20])
            return 0
        if not args.report or not args.expected or not args.artifact or not args.receipt:
            parser.error("verify requires --report, --expected, --artifact and --receipt")
        proof = verify_report(root, args.report, args.expected)
        proof["native_core"] = native
        proof["artifact_path"] = str(args.artifact.resolve(strict=True))
        proof["artifact_sha256"] = _sha256_file(args.artifact)
        proof["artifact_bytes"] = args.artifact.stat().st_size
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
        print("[FROZEN-AUDIT] Critical menu/image-ban modules included; source and artifact fingerprint recorded")
        print("[FROZEN-AUDIT] PySide6/QtCore load triggers import no Qt GUI module: "
              + ", ".join(proof["qtcore_import_triggers_without_gui"]))
        print(f"[FROZEN-AUDIT] Receipt: {args.receipt}")
        return 0
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f"[FROZEN-AUDIT] FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
