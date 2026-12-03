"""Verify an extracted AppImage against its common stage; extraction is not FUSE proof."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.linux_appimage_package import _sha, _verified_stage
from tools.linux_package_stage import _publish, file_inventory


def extract(image: Path, stage: Path, receipt_path: Path, output: Path, *, runner=subprocess.run) -> dict:
    image, stage = image.resolve(strict=True), stage.resolve(strict=True)
    output = output.absolute()
    audit = output.with_name(output.name + ".json")
    log_output = output.with_name(output.name + ".extract.log")
    for path in (output, audit, log_output):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"destination already exists: {path}")
        if path.resolve().is_relative_to(stage):
            raise ValueError("extraction and audit destinations must be outside stage")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    manifest, raw = _verified_stage(stage)
    expected_binding = {"profile": manifest["profile"], "version": manifest["version"],
                        "source_identity": manifest["source_identity"],
                        "stage_manifest_sha256": hashlib.sha256(raw).hexdigest(), "image_sha256": _sha(image)}
    if any(receipt.get(key) != value for key, value in expected_binding.items()):
        raise ValueError("image receipt does not match stage or image")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".srpss-extract-", dir=output.parent) as temporary:
        work = Path(temporary)
        with log_output.open("xb") as stream:
            result = runner([str(image), "--appimage-extract"], cwd=work, stdout=stream,
                            stderr=subprocess.STDOUT, timeout=300, check=False)
        if result.returncode:
            with log_output.open("rb") as stream:
                stream.seek(max(0, log_output.stat().st_size - 4000))
                tail = stream.read().decode(errors="replace")
            raise RuntimeError(f"AppImage extraction failed ({result.returncode}); log {log_output}: {tail}")
        root = work / "squashfs-root"
        actual = file_inventory(root)
        expected = {key: value for key, value in manifest["stage_inventory"].items()
                    if key.split("/", 1)[0] in manifest["runtime_entries"]}
        icon = actual.pop(".DirIcon", None)
        # Pinned type-2 runtime's mkdir_p extracts directories as 0700; files retain their stored modes.
        normalized = []
        for key, entry in expected.items():
            found = actual.get(key)
            if entry.get("type") == "directory" and found == {"type": "directory", "mode": 0o700}:
                if entry["mode"] != 0o700:
                    normalized.append({"path": key, "stage_mode": entry["mode"], "extracted_mode": 0o700})
                actual[key] = entry
        if icon != {"type": "symlink", "target": f"{manifest['binary']}.png"} or actual != expected:
            raise ValueError("extracted runtime differs from stage or .DirIcon is invalid")
        if _sha(image) != expected_binding["image_sha256"] or _verified_stage(stage) != (manifest, raw):
            raise ValueError("image or stage changed during extraction")
        _publish(root, output)
    result = {"schema_version": 1, "kind": "linux_appimage_extraction", **expected_binding,
              "output": str(output), "directory_mode_normalizations": normalized,
              "directory_mode_normalization_count": len(normalized), "extraction_log": str(log_output),
              "limitation": "extraction only; FUSE mount and launch not verified"}
    with audit.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "stage", "receipt", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = extract(args.image, args.stage, args.receipt, args.output)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"AppImage extraction verification failed: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
