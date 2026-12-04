"""Make a portable operator-build evidence bundle, never invoking a compiler.

The Build Runner supplies an opaque run token to its child PowerShell worker.
Only reports with *that exact token* are collected: no stale/latest globbing.
The bundle deliberately excludes binaries; an artifact hash identifies them.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Callable, Iterable
from zipfile import ZIP_DEFLATED, ZipFile


STEMS = {
    "screensaver": "build_nuitka",
    "dashboard": "build_nuitka_dashboard_onedir",
    "reddit_helper": "build_reddit_helper",
}
RUN_TOKEN = re.compile(r"^\d{8}_\d{6}_\d{6}$")

# The one folder a batch's receipts live in (the retrieved reports, the runner logs, the evidence ZIPs). It is not
# ``logs/``: every source launch of the product clears that folder. Every writer and reader takes this definition.
BUILD_EVIDENCE_DIRNAME = "build_evidence"


def build_evidence_dir(repo_root: Path) -> Path:
    return Path(repo_root) / BUILD_EVIDENCE_DIRNAME


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def evidence_files(job_key: str, token: str) -> tuple[str, ...]:
    """Explicit names prevent mixing reports from unrelated or older builds."""
    stem = STEMS.get(job_key)
    if stem is None:
        return ()
    return (
        f"{stem}_{token}.log",
        f"{stem}_report_{token}.xml",
        f"{stem}_footprint_{token}.json",
        f"{stem}_frozen_audit_{token}.json",
    )


_TOKEN_SENTINEL = "TOKENSENTINEL"
_TOKEN_PATTERN = r"\d{8}_\d{6}(?:_\d{6})?"


def clear_job_receipts(
    evidence_dir: Path, job_keys: Iterable[str], extra_names: Callable[[str, str], Iterable[str]] | None = None,
) -> tuple[Path, ...]:
    """Start of a batch: delete the receipts of the jobs about to be built, from every earlier run.

    A job's receipts are its evidence ZIPs, its runner logs and its reports (``evidence_files``, the native probe and
    module reports that ``extra_names(job_key, token)`` names). A job not in ``job_keys`` keeps its receipts (the
    installer guard reads them). Names are matched exactly with a run token in place of the token, so one key never
    clears another's files (``screensaver`` and ``screensaver_installer``). Nothing is kept by date or count."""
    if not evidence_dir.is_dir():
        return ()
    patterns: list[re.Pattern[str]] = []
    for key in dict.fromkeys(job_keys):
        if not re.fullmatch(r"[a-z0-9_]+", key):
            continue
        names = [f"build_evidence_{key}_{_TOKEN_SENTINEL}.zip", f"build_runner_{key}_{_TOKEN_SENTINEL}.log",
                 *evidence_files(key, _TOKEN_SENTINEL)]
        if key in STEMS:
            names.append(f"{STEMS[key]}_native_product_{_TOKEN_SENTINEL}.json")
        if extra_names is not None:
            names.extend(extra_names(key, _TOKEN_SENTINEL))
        patterns.extend(re.compile(re.escape(name).replace(_TOKEN_SENTINEL, _TOKEN_PATTERN)) for name in names)
    removed: list[Path] = []
    for path in evidence_dir.iterdir():
        if path.is_file() and any(pattern.fullmatch(path.name) for pattern in patterns):
            try:
                path.unlink()
                removed.append(path)
            except OSError:
                pass
    return tuple(removed)


def _artifact_identity(artifact: Path, receipt: object) -> dict:
    published = {"path": str(artifact), "exists": artifact.is_file()}
    if artifact.is_file():
        published.update({"bytes": artifact.stat().st_size, "sha256": sha256_file(artifact)})
    if isinstance(receipt, dict) and isinstance(receipt.get("artifact_sha256"), str):
        published["matches_compiled_artifact_sha256"] = (
            published.get("sha256") == receipt["artifact_sha256"]
        ) if published["exists"] else False
    return published


def write_build_evidence(
    log_dir: Path, job_key: str, token: str, runner_log: Path,
    artifact: Path, returncode: int, *, companions: tuple[Path, ...] = (), worker_dir: Path | None = None,
) -> Path:
    """Bundle the completed run and its exact artifact identity, including failures.

    ``log_dir`` is the build evidence folder (the bundle and the runner log live there). ``worker_dir`` is where a
    local PowerShell worker wrote its reports (the application's ``logs/``); by default they are beside the bundle,
    where a GitHub retrieval puts them.
    The caller must close/flush the runner log before invoking this function.
    No guessed latest report, executable payload, build launch, or threads.
    """
    if not RUN_TOKEN.fullmatch(token):
        raise ValueError(f"Invalid build run token: {token!r}")
    if not re.fullmatch(r"[a-z0-9_]+", job_key):
        raise ValueError(f"Invalid build job key: {job_key!r}")
    log_dir = log_dir.resolve()
    worker_dir = log_dir if worker_dir is None else worker_dir.resolve()
    log_dir.mkdir(parents=True, exist_ok=True)
    bundle = log_dir / f"build_evidence_{job_key}_{token}.zip"
    candidates = (runner_log, *(worker_dir / name for name in evidence_files(job_key, token)))
    files = [p for p in candidates if p.is_file() and p.resolve().parent in (log_dir, worker_dir)]
    expected = [p.name for p in candidates]
    frozen_name = (f"{STEMS[job_key]}_frozen_audit_{token}.json" if job_key in STEMS else None)
    receipt = None
    if frozen_name and (worker_dir / frozen_name).is_file():
        try:
            receipt = json.loads((worker_dir / frozen_name).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            receipt = None
    published = _artifact_identity(artifact, receipt)

    manifest = {
        "schema_version": 1,
        "job": job_key,
        "run_id": token,
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "runner_exit_code": returncode,
        "published_artifact": published,
        # The same compiled binary published under further names (the diagnostic copy).
        "companion_artifacts": [_artifact_identity(path, receipt) for path in companions],
        "included_files": {p.name: {"size": p.stat().st_size, "sha256": sha256_file(p)} for p in files},
        "missing_files": [name for name in expected if name not in {p.name for p in files}],
        "note": "An absent report is recorded, never substituted with another run's report."
    }
    temporary = bundle.with_suffix(".zip.tmp")
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr("evidence.json", json.dumps(manifest, indent=2) + "\n")
            for path in files:
                archive.write(path, arcname=path.name)
        temporary.replace(bundle)
    finally:
        temporary.unlink(missing_ok=True)
    return bundle
