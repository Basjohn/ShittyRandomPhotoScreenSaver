"""GitHub Remote builds of the two Windows Nuitka products (Build Runner's GitHub Remote tab).

The Screensaver (+ Diagnostic) and Dashboard builds run on GitHub-hosted Windows runners
(``.github/workflows/windows-build.yml``), each through its canonical worker (``scripts/venv/build_nuitka.ps1``,
``scripts/venv/build_nuitka_dashboard_onedir.ps1``) with every audit, contract and publication step it runs locally, on
exactly one pushed commit. This module owns the remote contract on both sides:

* on the runner, ``manifest`` records what was built: target, commit, version, run token, and the size and SHA-256
  of every published payload file and of the worker's reports;
* locally, it dispatches the runs through the GitHub CLI (one run per product, so they build in parallel), follows
  them, cancels the real runs on request, downloads each artifact into a staging directory, validates it against the
  manifest, the requested commit and its version, and only then replaces the published release directories. Any
  failure leaves the previous payload exactly where it was.

The native core is a target of the same contract, compiled by one workflow
(``.github/workflows/native-module.yml``, whose ``source`` input names the folder): ``native_module`` is the product's
native core (``native/core``, ``_srpss_native_core``; Current_Plan.md item 8b, N2.1). ``stage-native`` places a module and one baked shader per shader
source under ``release/<target>`` on the runner, its manifest also records the source, Qt, PySide6 and MSVC it was
built with, and locally it is validated against the built commit's pinned Qt (``tools/native_sdk_fetch.py``) and
shader sources and published into ``release/<target>`` with that manifest beside it. A module is built only when the
local HEAD is the pushed commit.

Each product carries the native core: its workflow calls the native workflow for the same commit and token,
``place-native`` validates that artifact on the runner and places it in ``release/native_module`` (a payload dir of
every product artifact, so the artifact and its manifest carry it), and the frozen probe must load it; locally the
product's download is refused unless its carried core is exactly that run's validated build and the probe's report
says it loaded frozen. A product retrieval does not publish that folder (``RemoteTarget.published_dirs``): only the
native target writes ``release/native_module`` locally, so it can never disagree by last writer with a product.

It carries the audio core's module for the app's own sounds (``_srpss_app_sound``) in the same way: ``place-sound`` and
``release/app_sound`` (``CARRIED`` names both). That module, like the Linux product's native core, may be of an earlier run
whose inputs were the same (``EARLIER``): ``find-build`` names it, ``admit_build`` compares the two commits and refuses what
is not what it says it is, and the identity it writes beside the manifest is what the product is checked by. The audio core (``native/audio``) has targets of its own, ``audio_module``
and ``audio_module_linux``, and one workflow, ``audio-module.yml``. It has no Qt and Build Runner does not list it; what
its build has to be is ``tools/audio_module_build.py``'s. The same run builds the coming player's module and the test
player's, each into a folder of its own, and no product carries either.

After a whole batch succeeded, ``collect_gitpack`` moves the items the operator normally publishes into the flat
``release/gitpack`` (``GITPACK_KINDS``): its last stage, run by Build Runner once every compile, validation, probe and
installer step is over.

Nothing here compiles anything locally. Docs/Guides/GitHub_Remote_Build.md is the operator guide.

    python tools/github_remote_build.py run --target screensaver --target dashboard
    python tools/github_remote_build.py recover --target native_module --commit FULL_SHA --token RUN_TOKEN
    python tools/github_remote_build.py manifest ...   (the workflow's own step)
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.build_evidence import (  # noqa: E402
    RUN_TOKEN, build_evidence_dir, clear_job_receipts, evidence_files, sha256_file, write_build_evidence,
)
from tools.carried_build import IDENTITY_NAME, MANIFEST_NAME, read_identity  # noqa: E402
from tools.native_sdk_fetch import SdkFetchError, pinned_qt_version, qt_version_from_requirements  # noqa: E402

WORKFLOW_FILE = "windows-build.yml"
WORKFLOW_PATH = Path(".github") / "workflows" / WORKFLOW_FILE
# The native modules (Current_Plan.md item 8b, N0.9 and N2.1): compiled by one reusable workflow, published like a
# product. The workflow's ``source`` input names the folder; its default is the product's native core.
NATIVE_WORKFLOW_FILE = "native-module.yml"
NATIVE_WORKFLOW_PATH = Path(".github") / "workflows" / NATIVE_WORKFLOW_FILE
AUDIO_WORKFLOW_FILE = "audio-module.yml"
# The runner's reports per module target (``{key}`` the target, ``{token}`` the run token).
NATIVE_BUILD_LOG = "{key}_build_{{token}}.log"
NATIVE_IMPORT_REPORT = "{key}_import_{{token}}.json"
# A native source's shaders: every file of these kinds in ``<source>/shaders/`` is baked to ``<file>.qsb``.
SHADER_SUFFIXES = (".vert", ".frag", ".comp")
MANIFEST_SCHEMA = 1
POLL_SECONDS = 15.0
RUN_APPEAR_SECONDS = 120.0
#: The most one identity query may take of its window, so a query that hangs times out and the lookup asks again
#: within the window (a query given the whole rest of it could only fail the request).
IDENTITY_QUERY_SECONDS = 20.0
FAILED_LOG_LINES = 200
STAGING_DIR = Path("build") / "github_remote"
EARLIER_DIR = REPO_ROOT / "build" / "earlier_build"      # (runner) what is fetched of another run
# The worker's reports in the manifest and the artifact: checkout-relative ``logs/<report>`` keys (the workflow
# uploads ``logs/``). Locally they are copied into the build evidence folder (``log_dir``,
# ``tools.build_evidence.build_evidence_dir``), which the product's fresh-start clear of ``logs/`` never touches.
REPORTS_DIR = "logs"
REPORTS_PREFIX = f"{REPORTS_DIR}/"

_SHA = re.compile(r"^[0-9a-f]{40}$")
_APP_VERSION = re.compile(r"""^APP_VERSION\s*(?::\s*str\s*)?=\s*["']([^"']+)["']""", re.MULTILINE)


@dataclass(frozen=True)
class RemoteTarget:
    """One remotely built product: the release directories its worker publishes and the files they must hold."""

    key: str
    payload_dirs: tuple[str, ...]
    primary: str
    companions: tuple[str, ...] = ()
    workflow: str = WORKFLOW_FILE
    # A native module: compiled against PySide6's exact Qt (requirements.txt's pin at the built commit), which its
    # manifest records with the PySide6 and MSVC versions.
    module: bool = False
    # Report names (``{token}`` filled in) the runner must upload beside the payload, beyond build_evidence's.
    reports: tuple[str, ...] = ()
    # A native module's source folder in the repository (the native workflow's ``source`` input).
    source: str = ""
    # A product: the module target whose build it carries in its release tree (its payload dirs include that
    # target's), compiled by the same run through the native workflow and checked by a frozen probe. Every product also
    # carries the module for its own sounds (``CARRIED``), of the audio workflow's build in the same run.
    native: str = ""
    platform: str = "windows-x86_64"
    import_name: str = ""
    # The player's audio core: a module without Qt and shaders, whose build ``tools/audio_module_build.py`` judges.
    audio: bool = False

    @property
    def artifact(self) -> str:
        return f"srpss-{self.key}"

    @property
    def artifacts(self) -> tuple[str, ...]:
        return (self.primary, *self.companions, *(one.module for one in CARRIED if self.native))

    @property
    def published_dirs(self) -> tuple[str, ...]:
        """The release directories a retrieval of this target publishes locally. What a product carries is validated in
        its staging artifact and manifest but never published: ``release/native_module`` and ``release/app_sound`` belong
        to their own targets alone (last-writer-wins otherwise: each product job compiles its own copies)."""
        carried = {one.folder for one in CARRIED if self.native}
        return tuple(directory for directory in self.payload_dirs if directory not in carried)

    @property
    def module_name(self) -> str:
        """A native module's import name (the ``.pyd``'s stem)."""
        return self.import_name or Path(self.primary).stem

    @property
    def import_report(self) -> str:
        return NATIVE_IMPORT_REPORT.format(key=self.key)

    @property
    def build_log(self) -> str:
        return NATIVE_BUILD_LOG.format(key=self.key)

    def report_names(self, token: str) -> tuple[str, ...]:
        return (*evidence_files(self.key, token), *(name.format(key=self.key, token=token) for name in self.reports))

    def dispatch_inputs(self, sha: str, token: str) -> tuple[str, ...]:
        """The workflow inputs: the product and the audio workflow also take the target (one workflow, two targets),
        the native workflow the source folder (one workflow, every native module)."""
        inputs = (f"commit={sha}", f"token={token}")
        if self.workflow == WORKFLOW_FILE or self.audio:
            return (f"target={self.key}", *inputs)
        return (*inputs, f"source={self.source}") if self.module else inputs


def _module_target(key: str, payload: str, module: str, source: str) -> RemoteTarget:
    return RemoteTarget(
        key, (payload,), f"{payload}/{module}.pyd", workflow=NATIVE_WORKFLOW_FILE, module=True, source=source,
        reports=(NATIVE_BUILD_LOG.format(key=key), NATIVE_IMPORT_REPORT.format(key=key)),
    )


# The native core, built by the native workflow and published into ``release/<payload dir>`` like a product,
# selected by default in Build Runner (both targets, 8 Dec 2026). ``native_module`` is the product's native core (D5.7; the workflow's default source);
# P1 source remains historical evidence and is no longer a build target.
MODULE_TARGETS: dict[str, RemoteTarget] = {
    "native_module": _module_target("native_module", "native_module", "_srpss_native_core", "native/core"),
    "native_module_linux": RemoteTarget(
        "native_module_linux", ("linux/native_module",), "linux/native_module/_srpss_native_core.abi3.so",
        workflow="native-module-linux.yml", module=True, source="native/core", platform="linux-x86_64",
        import_name="_srpss_native_core", reports=("native_module_linux_build_{token}.log",
        "native_module_linux_import_{token}.json", "native_module_linux_elf_{token}.json")),
}
DEFAULT_NATIVE_TARGET = "native_module"


def _audio_target(key: str, payload: str, filename: str, platform: str) -> RemoteTarget:
    from tools.audio_module_build import folders, report_names

    return RemoteTarget(
        key, folders(payload), f"{payload}/{filename}", workflow=AUDIO_WORKFLOW_FILE, module=True, audio=True,
        source="native/audio", platform=platform, import_name="_srpss_audio_core",
        reports=(NATIVE_BUILD_LOG.format(key=key), *report_names(key, platform)),
    )


# The audio core: the music player's modules, and the one with which the products play their own sounds. Its own table:
# Build Runner and the graphics core's rules go by MODULE_TARGETS and never see it.
AUDIO_TARGETS: dict[str, RemoteTarget] = {
    "audio_module": _audio_target("audio_module", "audio_module", "_srpss_audio_core.pyd", "windows-x86_64"),
    "audio_module_linux": _audio_target("audio_module_linux", "linux/audio_module", "_srpss_audio_core.abi3.so",
                                        "linux-x86_64"),
}
# The products carry the native core (N2.1): windows-build.yml calls the native workflow, places its validated module
# in release/native_module (``place-native``) and freezes and runs the probe of it (scripts/venv/
# windows_product_native_probe.py), whose actual-product report is required for publication.
CARRIED_NATIVE = MODULE_TARGETS[DEFAULT_NATIVE_TARGET]


@dataclass(frozen=True)
class CarriedModule:
    """What every product carries and other workflows compile, by where its validated build lies."""

    module: str      # its file, below ``release/``
    probe: str       # the product's own argument that takes it from the product's folder and tries it (``main.main()``)
    field: str       # the probe's answer in the product's report
    packaged: str    # where the build tree and a finished Dashboard have it

    @property
    def folder(self) -> str:
        return str(PurePosixPath(self.module).parent)


CARRIED_SOUND = CarriedModule("app_sound/_srpss_app_sound.pyd", "--app-sound-probe", "sound", "core/audio/_srpss_app_sound.pyd")
CARRIED = (CarriedModule(CARRIED_NATIVE.primary, "--native-core-probe", "probe", "rendering/native/_srpss_native_core.pyd"),
           CARRIED_SOUND)
# One report per product and token: the products' reports share a retrieved ``logs/`` folder (and ``release/native_module``).
NATIVE_PROBE_REPORT = "native_core_frozen_probe_{key}_{token}.json"


def _product(key: str, own_dirs: tuple[str, ...], primary: str, companions: tuple[str, ...] = ()) -> RemoteTarget:
    return RemoteTarget(key, (*own_dirs, *(one.folder for one in CARRIED)), primary, companions,
                        reports=(NATIVE_PROBE_REPORT,), native=CARRIED_NATIVE.key)


TARGETS: dict[str, RemoteTarget] = {
    # One compile publishes the screensaver and the same binary as the diagnostic flavour (core/build_profile.py).
    "screensaver": _product(
        "screensaver", ("screensaver", "diagnostic"), "screensaver/SRPSS_Screensaver.scr", ("diagnostic/SRPSS_Screensaver_Diagnostic.scr",),
    ),
    "dashboard": _product("dashboard", ("dashboard",), "dashboard/SRPSS_Dashboard.exe"),
}
ALL_TARGETS: dict[str, RemoteTarget] = {**TARGETS, **MODULE_TARGETS, **AUDIO_TARGETS}
SHADERS_DIR = "shaders"

# ``release/gitpack``: the one flat folder the operator publishes from (4 Dec). It is the last stage of a build batch
# (``collect_gitpack``), declared here once by artifact kind. A kind is collected only when the Build Runner job that
# makes it succeeded in the batch. ``{version}`` is the batch's app version. The Linux Screensaver is never listed
# ("wayland is hostile to screensavers generally"). The Linux Dashboard job leaves its tarball, DEB and AppImage
# (``.github/workflows/linux-build.yml`` makes all three from one payload), and a job's kinds move together or not at
# all (operator, 9 Dec: "Appimage and Debs need to come together in the gitpack too"): an item that is not there is
# reported as absent, never invented, and holds back the rest of its job's set.
GITPACK_DIR = "gitpack"


@dataclass(frozen=True)
class GitpackKind:
    job: str              # the Build Runner job whose success makes the kind collectable
    folder: str           # where the job leaves it, relative to ``release/``
    name: str             # the file name, ``{version}`` filled with the batch's version

    def filename(self, version: str) -> str:
        return self.name.format(version=version)

    @property
    def family(self) -> str:
        """Every version of this kind (a glob): a replaced item takes its older versions out of ``gitpack``."""
        return self.name.format(version="*")


GITPACK_KINDS: tuple[GitpackKind, ...] = (
    GitpackKind("screensaver_installer", "installers", "Setup_SRPSS_Screensaver_Win-x64.exe"),
    GitpackKind("dashboard_installer", "installers", "Setup_SRPSS_Dashboard_Win-x64.exe"),
    GitpackKind("linux_dashboard", "linux", "SRPSS-{version}-linux-dashboard-x86_64.tar.gz"),
    GitpackKind("linux_dashboard", "linux/deb-debian13", "srpss-dashboard_{version}_amd64.deb"),
    GitpackKind("linux_dashboard", "linux/appimage", "SRPSS-{version}-linux-dashboard-x86_64.AppImage"),
)

class RemoteBuildError(RuntimeError):
    """A remote build, its retrieval or its validation failed; the published payload is untouched."""


class RemoteCancelled(RuntimeError):
    """The operator cancelled while a GitHub CLI call was running."""


class RemoteQueryTimeout(RemoteBuildError):
    """A GitHub CLI query ran out of its time: nothing is known from it, so a lookup tries again within its window
    (20 Dec: a Linux lookup's timed-out query ended an accepted, green build as "identity refused")."""


def _no_window() -> dict:
    if os.name != "nt":
        return {}
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def cli_environment() -> dict[str, str]:
    # Non-interactive CLI use: never wait on a prompt that nobody can answer.
    return {**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1", "GIT_TERMINAL_PROMPT": "0"}


# ------------------------------------------------------------------------------------------------- git and versions


def _git(repo_root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=repo_root, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=cli_environment(), **_no_window(),
    )
    if completed.returncode:
        detail = (completed.stderr or completed.stdout).strip().splitlines()
        raise RemoteBuildError(f"git {' '.join(args)} failed: {detail[-1] if detail else completed.returncode}")
    return completed.stdout


def parse_app_version(text: str) -> str:
    match = _APP_VERSION.search(text)
    if match is None:
        raise RemoteBuildError("versioning.py names no APP_VERSION")
    return match.group(1)


def version_at_commit(repo_root: Path, sha: str) -> str:
    return parse_app_version(_git(repo_root, "show", f"{sha}:versioning.py"))


def qt_version_at_commit(repo_root: Path, sha: str) -> str:
    """The Qt a commit's native module must be built against: its requirements.txt's PySide6 pin."""
    try:
        return qt_version_from_requirements(_git(repo_root, "show", f"{sha}:requirements.txt"))
    except SdkFetchError as exc:
        raise RemoteBuildError(str(exc)) from exc


def linux_contract_at_commit(root: Path, sha: str) -> dict[str, Any]:
    """Read the requested source's ABI/API and exact distribution pin, never the mutable checkout."""
    requirements = _git(root, "show", f"{sha}:requirements.txt")
    pin = re.search(r"^PySide6==([0-9]+(?:\.[0-9]+){2,3})\s*(?:#.*)?$", requirements, re.MULTILINE)
    abi = re.search(r"^#define SRPSS_NATIVE_CORE_ABI (\d+)$",
                    _git(root, "show", f"{sha}:native/core/src/abi.h"), re.MULTILINE)
    api = re.search(r"\bUSE_SABI (\d+)\.(\d+)\b", _git(root, "show", f"{sha}:native/core/CMakeLists.txt"))
    if pin is None or abi is None or api is None:
        raise RemoteBuildError("the built commit has no exact Linux native ABI/API/PySide contract")
    return {"native_abi": int(abi[1]), "limited_api": (int(api[1]) << 24) | (int(api[2]) << 16),
            "pyside6_pin": pin[1]}


def audio_contract_at_commit(root: Path, sha: str) -> dict[str, int]:
    """The audio core's ABI and Python API as the commit's sources state them, never the mutable checkout."""
    from tools.audio_module_build import AudioModuleError, contract

    try:
        return contract(lambda path: _git(root, "show", f"{sha}:{path}"))
    except AudioModuleError as exc:
        raise RemoteBuildError(str(exc)) from exc


def _validate_audio_module(root: Path, manifest: dict[str, Any], target: RemoteTarget, token: str,
                           contract: dict[str, int] | None, run_id: str | None, run_attempt: str | None) -> None:
    from tools.audio_module_build import AudioModuleError, validate

    if contract is None:
        raise RemoteBuildError(f"{target.key} is validated against the built commit's contract; none was given")
    try:
        validate(root, manifest, target, token, contract, run_id=run_id, run_attempt=run_attempt)
    except AudioModuleError as exc:
        raise RemoteBuildError(str(exc)) from exc


def module_target_for_source(source: str, platform: str = "windows-x86_64") -> RemoteTarget:
    """The module target the native workflow builds from ``source`` (refused when no target has that folder)."""
    normalized = source.replace("\\", "/").strip("/")
    for target in MODULE_TARGETS.values():
        if target.source == normalized and target.platform == platform:
            return target
    known = ", ".join(target.source for target in MODULE_TARGETS.values())
    raise RemoteBuildError(f"no native module is built from {source!r} for {platform!r} (the sources are {known})")


def expected_shaders(names: Sequence[str]) -> tuple[str, ...]:
    """The baked shaders a native source must produce: ``<file>.qsb`` for every shader source file in its
    ``shaders/`` folder (``.vert``, ``.frag``, ``.comp``)."""
    return tuple(sorted(f"{name}.qsb" for name in (Path(item).name for item in names)
                        if Path(name).suffix in SHADER_SUFFIXES and not name.startswith(".")))


def shaders_at_commit(repo_root: Path, sha: str, source: str) -> tuple[str, ...]:
    """``expected_shaders`` of ``source`` as the commit ``sha`` has it (not the working tree)."""
    listed = _git(repo_root, "ls-tree", "--name-only", sha, f"{source}/shaders/").splitlines()
    return expected_shaders(listed)


@dataclass(frozen=True)
class PushedCommit:
    """The one pushed commit a remote build compiles, fixed at pre-flight and re-checked at start."""

    branch: str
    sha: str
    subject: str
    local_head: str
    uncommitted: tuple[str, ...] = ()

    @property
    def short(self) -> str:
        return self.sha[:8]

    @property
    def matches_local_head(self) -> bool:
        return self.local_head == self.sha

    def describe(self) -> str:
        return f"origin/{self.branch} @ {self.short}: {self.subject}"


def resolve_pushed_commit(repo_root: Path = REPO_ROOT, branch: str | None = None, *, fetch: bool = True) -> PushedCommit:
    """The branch's commit on GitHub (after a fetch), with what differs locally."""

    branch = branch or _git(repo_root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not branch or branch == "HEAD":
        raise RemoteBuildError("Detached HEAD: check out the branch whose pushed commit GitHub should build")
    if fetch:
        _git(repo_root, "fetch", "--quiet", "origin", branch)
    sha = _git(repo_root, "rev-parse", f"refs/remotes/origin/{branch}").strip()
    if not _SHA.match(sha):
        raise RemoteBuildError(f"origin/{branch} does not resolve to a commit")
    subject = _git(repo_root, "log", "-1", "--format=%s", sha).strip()
    head = _git(repo_root, "rev-parse", "HEAD").strip()
    uncommitted = tuple(line[3:] for line in _git(repo_root, "status", "--porcelain").splitlines() if len(line) > 3)
    return PushedCommit(branch, sha, subject, head, uncommitted)


# ----------------------------------------------------------------------------------------- manifest (runner side)


def _file_entry(path: Path) -> dict[str, Any]:
    return {"bytes": path.stat().st_size, "sha256": sha256_file(path)}


def msvc_version(msc_full_ver: object) -> str:
    """``_MSC_FULL_VER`` (194435227) as cl prints it (19.44.35227)."""
    value = int(msc_full_ver)          # type: ignore[call-overload]
    if value < 10_000_000:
        raise RemoteBuildError(f"not an _MSC_FULL_VER: {msc_full_ver!r}")
    return f"{value // 10_000_000}.{value // 100_000 % 100}.{value % 100_000}"


def stage_native_module(root: Path, build_dir: Path, target_key: str = DEFAULT_NATIVE_TARGET) -> tuple[Path, ...]:
    """(Runner) Place the compiled module and its baked shaders where the target publishes them:
    ``release/<payload dir>/<module>.pyd`` and ``release/<payload dir>/shaders/<file>.qsb``, one per shader source
    in ``<source>/shaders/``. A build without its module, or without a shader its source has, stages nothing."""

    target = MODULE_TARGETS[target_key]
    module = build_dir / Path(target.primary).name
    if not module.is_file():
        raise RemoteBuildError(f"the build produced no {module.name} in {build_dir}")
    sources = root / target.source / "shaders"
    expected = expected_shaders([path.name for path in sources.iterdir()] if sources.is_dir() else [])
    shaders = [build_dir / "generated" / name for name in expected]
    missing = [path.name for path in shaders if not path.is_file()]
    if missing:
        raise RemoteBuildError(f"the build baked no {', '.join(missing)} in {build_dir / 'generated'}")
    payload = root / "release" / target.payload_dirs[0]
    shutil.rmtree(payload, ignore_errors=True)
    (payload / SHADERS_DIR).mkdir(parents=True)
    placed = [Path(shutil.copy2(module, payload / module.name))]
    placed += [Path(shutil.copy2(shader, payload / SHADERS_DIR / shader.name)) for shader in shaders]
    # The upscalers' runtime libraries and licences (Docs/Guides/Upscalers_DLSS_FSR.md), beside the module where the
    # build had them (CMake's <build>/upscaler_runtime): NGX and the FFX loader find them in the module's folder.
    runtime = build_dir / "upscaler_runtime"
    if runtime.is_dir():
        for path in sorted(runtime.rglob("*")):
            if path.is_file():
                destination = payload / path.relative_to(runtime)
                destination.parent.mkdir(parents=True, exist_ok=True)
                placed.append(Path(shutil.copy2(path, destination)))
    return tuple(placed)


def _module_fields(root: Path, target: RemoteTarget, token: str, pyside6_version: str | None) -> dict[str, Any]:
    """(Runner) What a module was built against, from the import check the runner ran on it."""

    report_path = root / REPORTS_DIR / target.import_report.format(token=token)
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RemoteBuildError(f"no readable import check {report_path.name}: {exc}") from exc
    if not report.get("ok"):
        raise RemoteBuildError(f"the module failed its import check: {report.get('checks')}")
    try:
        pinned = pinned_qt_version(root / "requirements.txt")        # the checkout is the built commit
    except SdkFetchError as exc:
        raise RemoteBuildError(str(exc)) from exc
    runtime = report.get("runtime_info") or {}
    compiled, running = runtime.get("qt_compiled"), runtime.get("qt_runtime")
    if compiled != pinned or running != pinned:
        raise RemoteBuildError(f"the module was built for Qt {compiled} and runs on {running}; "
                               f"requirements.txt pins Qt {pinned}")
    if pyside6_version is None:
        from importlib.metadata import version as distribution_version

        pyside6_version = distribution_version("PySide6")
    if target.platform == "linux-x86_64":
        elf_report = _read_report(root / REPORTS_DIR / f"{target.key}_elf_{token}.json")
        return {"native_source": target.source, "qt_version": compiled, "qt_runtime": running,
                "pyside6_version": pyside6_version, "with_quick": runtime.get("with_quick"),
                "platform": runtime.get("platform"), "architecture": runtime.get("architecture"),
                "module_name": runtime.get("module"), "module_filename": Path(target.primary).name,
                "native_abi": runtime.get("abi"), "py_limited_api": runtime.get("py_limited_api"),
                "compiler": runtime.get("compiler"), "stdlib_compiled": runtime.get("stdlib_compiled"),
                "linux_build": elf_report.get("system")}
    return {
        "native_source": target.source,
        "qt_version": compiled,
        "pyside6_version": pyside6_version,
        "msvc_version": msvc_version(runtime.get("msc_full_ver")),
        "with_quick": bool(runtime.get("with_quick")),
    }


def build_manifest(
    root: Path, target_key: str, commit: str, token: str, *, run_id: str = "", run_attempt: str = "",
    pyside6_version: str | None = None,
) -> dict[str, Any]:
    """What the runner built: every published payload file and the worker's reports, hashed (a module's manifest
    also records the Qt, PySide6 and MSVC it was built with)."""

    target = ALL_TARGETS[target_key]
    if not _SHA.match(commit):
        raise RemoteBuildError(f"commit must be a full SHA, got {commit!r}")
    if not RUN_TOKEN.match(token):
        raise RemoteBuildError(f"token must be yyyyMMdd_HHmmss_ffffff, got {token!r}")
    head = _git(root, "rev-parse", "HEAD").strip()
    if head != commit:
        raise RemoteBuildError(f"built {head}, but {commit} was requested")
    files: dict[str, dict[str, Any]] = {}
    for directory in target.payload_dirs:
        base = root / "release" / directory
        if not base.is_dir():
            raise RemoteBuildError(f"the worker published no release/{directory}")
        for path in sorted(base.rglob("*")):
            if path.is_file():
                files[path.relative_to(root).as_posix()] = _file_entry(path)
    for relative in target.artifacts:
        if f"release/{relative}" not in files:
            raise RemoteBuildError(f"the worker published no release/{relative}")
    declared = {name.format(key=target.key, token=token) for name in target.reports}
    for name in target.report_names(token):
        report = root / REPORTS_DIR / name
        if report.is_file():
            files[REPORTS_PREFIX + name] = _file_entry(report)
        elif target.module or name in declared:
            raise RemoteBuildError(f"the runner wrote no {REPORTS_PREFIX}{name}")
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "target": target.key,
        "commit": commit,
        "version": parse_app_version((root / "versioning.py").read_text(encoding="utf-8")),
        "token": token,
        "github_run_id": run_id,
        "github_run_attempt": run_attempt,
        "files": files,
    }
    if target.audio:
        from tools.audio_module_build import AudioModuleError, manifest_fields

        try:
            manifest.update(manifest_fields(root, target, token))
        except AudioModuleError as exc:
            raise RemoteBuildError(str(exc)) from exc
        _validate_audio_module(root, manifest, target, token, audio_contract_at_commit(root, commit), run_id,
                               run_attempt)
    elif target.module:
        manifest.update(_module_fields(root, target, token, pyside6_version))
        if target.platform == "linux-x86_64":
            _validate_linux_module(root, manifest, target, token, **linux_contract_at_commit(root, commit),
                                   expected_run_id=run_id, expected_run_attempt=run_attempt)
    return manifest


# ------------------------------------------------------------------------------------------- validation (local)


def pe_product_version(path: Path) -> str | None:
    """The fixed product version of a Windows executable ("a.b.c.d"), or None where it cannot be read."""

    if os.name != "nt":
        return None
    try:
        version = ctypes.WinDLL("version")
        size = version.GetFileVersionInfoSizeW(str(path), None)
        if not size:
            return None
        buffer = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(str(path), 0, size, buffer):
            return None
        pointer = ctypes.c_void_p()
        length = ctypes.c_uint()
        if not version.VerQueryValueW(buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)) or not length.value:
            return None
        fixed = (ctypes.c_uint32 * 13).from_address(pointer.value)   # VS_FIXEDFILEINFO
        if fixed[0] != 0xFEEF04BD:
            return None
        product_ms, product_ls = fixed[4], fixed[5]
        return f"{product_ms >> 16}.{product_ms & 0xFFFF}.{product_ls >> 16}.{product_ls & 0xFFFF}"
    except (OSError, AttributeError, ValueError):
        return None


def _same_version(pe_version: str, app_version: str) -> bool:
    numbers = [int(part) for part in re.findall(r"\d+", app_version)][:4]
    return [int(part) for part in pe_version.split(".")] == numbers + [0] * (4 - len(numbers))


def _safe_relative(relative: str, target: RemoteTarget) -> None:
    parts = Path(relative).parts
    allowed = relative.startswith(REPORTS_PREFIX) or any(
        relative.startswith(f"release/{directory}/") for directory in target.payload_dirs
    )
    if not allowed or ".." in parts or Path(relative).is_absolute():
        raise RemoteBuildError(f"the manifest names a file outside the product: {relative}")


def validate_staging(
    staging: Path, target_key: str, *, commit: str, version: str, token: str, qt_version: str | None = None,
    shaders: Sequence[str] | None = None,
    linux_contract: dict[str, Any] | None = None, expected_run_id: str | None = None,
    expected_run_attempt: str | None = None, audio_contract: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Refuse a downloaded artifact unless it is exactly the requested commit's build, whole and unaltered (and, for
    a native module, built from its source against ``qt_version``, the commit's pinned Qt, and the PySide6 that ships
    it, with exactly ``shaders``, the baked shaders the commit's shader sources make)."""

    target = ALL_TARGETS[target_key]
    graphics = (target.module and not target.audio) or bool(target.native)
    if graphics and not qt_version:
        raise RemoteBuildError(f"{target.key} is validated against the built commit's pinned Qt; none was given")
    if graphics and shaders is None:
        raise RemoteBuildError(f"{target.key} is validated against the built commit's shader sources; none were given")
    manifest_path = staging / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RemoteBuildError(f"the artifact has no readable {MANIFEST_NAME}: {exc}") from exc
    expected = {"schema": MANIFEST_SCHEMA, "target": target.key, "commit": commit, "version": version, "token": token}
    for name, value in expected.items():
        if manifest.get(name) != value:
            raise RemoteBuildError(f"manifest {name} is {manifest.get(name)!r}, expected {value!r}")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise RemoteBuildError("the manifest lists no files")
    for relative, entry in files.items():
        _safe_relative(relative, target)
        path = staging / relative
        if not path.is_file():
            raise RemoteBuildError(f"missing from the download: {relative}")
        if path.stat().st_size != entry.get("bytes") or sha256_file(path) != entry.get("sha256"):
            raise RemoteBuildError(f"integrity check failed: {relative}")
    present = {
        path.relative_to(staging).as_posix()
        for directory in target.payload_dirs
        for path in (staging / "release" / directory).rglob("*") if path.is_file()
    }
    unlisted = sorted(present - set(files))
    if unlisted:
        raise RemoteBuildError(f"the download holds files the manifest does not list: {', '.join(unlisted[:5])}")
    for relative in target.artifacts:
        if f"release/{relative}" not in files:
            raise RemoteBuildError(f"the build did not publish release/{relative}")
    if target.companions:
        primary_hash = files[f"release/{target.primary}"]["sha256"]
        for companion in target.companions:
            if files[f"release/{companion}"]["sha256"] != primary_hash:
                raise RemoteBuildError(f"release/{companion} is not the same binary as release/{target.primary}")
    if target.audio:
        _validate_audio_module(staging, manifest, target, token, audio_contract, expected_run_id, expected_run_attempt)
    elif target.module:
        _validate_module(manifest, target, str(qt_version), tuple(shaders or ()))
        if target.platform == "linux-x86_64":
            if linux_contract is None:
                raise RemoteBuildError("Linux validation requires the built commit's native contract")
            _validate_linux_module(staging, manifest, target, token, **linux_contract,
                                   expected_run_id=expected_run_id, expected_run_attempt=expected_run_attempt)
    if target.native:
        _validate_carried_module(staging, manifest, target, commit=commit, version=version, token=token,
                                 qt_version=str(qt_version), shaders=tuple(shaders or ()))
    pe_version = pe_product_version(staging / "release" / target.primary)
    if pe_version is not None and not _same_version(pe_version, version):
        raise RemoteBuildError(f"{target.primary} carries product version {pe_version}, expected {version}")
    return manifest


def _validate_module(manifest: dict[str, Any], target: RemoteTarget, qt_version: str, shaders: tuple[str, ...]) -> None:
    """A module binds to PySide6's own Qt DLLs and refuses any other Qt: built against anything but the pinned Qt
    (and the PySide6 release that ships it) it would never load. It carries one baked shader per shader source."""

    if manifest.get("native_source") != target.source:
        raise RemoteBuildError(f"manifest native_source is {manifest.get('native_source')!r}, expected "
                               f"{target.source!r}")
    if manifest.get("qt_version") != qt_version:
        raise RemoteBuildError(f"manifest qt_version is {manifest.get('qt_version')!r}, expected {qt_version!r}")
    pyside6 = str(manifest.get("pyside6_version") or "")
    if pyside6.split(".")[:3] != qt_version.split("."):
        raise RemoteBuildError(f"manifest pyside6_version is {pyside6!r}, expected PySide6 {qt_version}")
    if target.platform == "windows-x86_64" and not re.fullmatch(r"\d+\.\d+\.\d+", str(manifest.get("msvc_version") or "")):
        raise RemoteBuildError(f"manifest msvc_version is {manifest.get('msvc_version')!r}")
    folder = f"release/{target.payload_dirs[0]}/{SHADERS_DIR}/"
    published = tuple(sorted(name[len(folder):] for name in manifest["files"] if name.startswith(folder)))
    if published != tuple(sorted(shaders)):
        raise RemoteBuildError(f"the build published the shaders {list(published)} under {folder}; its shader "
                               f"sources make {sorted(shaders)}")


def _read_report(path: Path) -> dict:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RemoteBuildError(f"no readable report {path.name}: {exc}") from exc
    if not isinstance(report, dict):
        raise RemoteBuildError(f"report {path.name} is not an object")
    return report


def _linux_path(value: object) -> str:
    """Check a runner-origin spelling without resolving it on the downloading Windows machine."""
    if (not isinstance(value, str) or not PurePosixPath(value).is_absolute() or "\\" in value
            or ".." in PurePosixPath(value).parts or "\0" in value):
        raise RemoteBuildError("Linux receipt origin must be an absolute POSIX path")
    return value


def _validate_linux_module(root: Path, manifest: dict, target: RemoteTarget, token: str, *, native_abi: int,
                           limited_api: int, pyside6_pin: str, expected_run_id: str | None,
                           expected_run_attempt: str | None) -> None:
    """Validate runtime evidence and reparse downloaded bytes before any publication.

    Runner provider origins are receipt facts; only the candidate is a local file.
    Dependency resolution/version checks reuse the canonical mapped-provider traversal.
    """
    from rendering.native.elf_check import ElfFormatError, parse_elf
    from rendering.native.linux_runtime import MappedLibrary, dependency_closure
    from tools.linux_native_inventory import facts_record, facts_from_record, glibc_problems

    try:
        for report_name in target.reports:
            if f"{REPORTS_PREFIX}{report_name.format(key=target.key, token=token)}" not in manifest["files"]:
                raise RemoteBuildError("Linux required report is not covered by the manifest hashes")
        for key, expected in {"platform": "linux", "architecture": "x86_64", "module_name": target.module_name,
                              "module_filename": Path(target.primary).name, "native_abi": native_abi,
                              "py_limited_api": limited_api, "pyside6_version": pyside6_pin,
                              "qt_runtime": manifest["qt_version"], "with_quick": True}.items():
            if manifest.get(key) != expected or type(manifest.get(key)) is not type(expected):
                raise RemoteBuildError(f"Linux manifest {key} differs from the built contract")
        for key, expected in (("github_run_id", expected_run_id), ("github_run_attempt", expected_run_attempt)):
            if (not isinstance(expected, str) or not expected.isascii() or not expected.isdecimal()
                    or int(expected) <= 0 or manifest.get(key) != expected):
                raise RemoteBuildError(f"Linux manifest {key} is not the verified Actions identity")
        report = _read_report(root / REPORTS_DIR / target.import_report.format(token=token))
        checks, runtime = report.get("checks"), report.get("runtime_info")
        required_checks = {"import": "ok", "qt_compiled": True, "qt_runtime": True, "with_quick": True,
                           "platform": True, "architecture": True, "own mapped image": True,
                           **{f"libQt6{name}.so.6 from PySide6": True for name in ('Core', 'Gui', 'Qml', 'Quick')}}
        if (report.get("ok") is not True or not isinstance(checks, dict) or not isinstance(runtime, dict)
                or any(checks.get(key) != value or type(checks.get(key)) is not type(value)
                       for key, value in required_checks.items())):
            raise RemoteBuildError("Linux canonical import report lacks required passing checks")
        for runtime_key, manifest_key in (("module", "module_name"), ("abi", "native_abi"),
                ("py_limited_api", "py_limited_api"), ("qt_compiled", "qt_version"), ("qt_runtime", "qt_runtime"),
                ("with_quick", "with_quick"), ("platform", "platform"), ("architecture", "architecture"),
                ("compiler", "compiler"), ("stdlib_compiled", "stdlib_compiled")):
            if runtime.get(runtime_key) != manifest.get(manifest_key):
                raise RemoteBuildError(f"Linux import/manifest {runtime_key} mismatch")
        compiler, stdlib = manifest.get('compiler'), manifest.get('stdlib_compiled')
        if (not isinstance(compiler, dict) or compiler.get('id') not in ('gcc', 'clang')
                or not isinstance(compiler.get('version'), str) or not compiler['version'].strip()
                or any(type(compiler.get(key)) is not int or compiler[key] < (1 if key == 'major' else 0)
                       for key in ('major', 'minor', 'patch'))
                or not isinstance(stdlib, dict) or stdlib.get('id') != 'libstdc++'
                or any(type(stdlib.get(key)) is not int or stdlib[key] <= 0
                       for key in ('headers_release', 'headers_date'))
                or type(stdlib.get('cxx11_abi')) is not int or stdlib['cxx11_abi'] not in (0, 1)):
            raise RemoteBuildError("Linux compiler/C++ header metadata is invalid")

        receipt = _read_report(root / REPORTS_DIR / f"{target.key}_elf_{token}.json")
        system = receipt.get('system')
        if (receipt.get('schema') != 1 or receipt.get('kind') != 'elf-file-inventory'
                or receipt.get('ok') is not True or receipt.get('loaded_pyside') is not True
                or receipt.get('max_glibc') != [2, 35]
                or not isinstance(system, dict) or system != manifest.get('linux_build')
                or any(system.get(key) != value for key, value in {
                    'distribution': 'ubuntu', 'release': '22.04', 'architecture': 'x86_64',
                    'libc': 'glibc', 'libc_version': '2.35'}.items())):
            raise RemoteBuildError("Linux ELF receipt does not prove the Ubuntu22.04/glibc2.35 baseline")
        files = receipt.get('files')
        if not isinstance(files, list) or len(files) != 1 or not isinstance(files[0], dict):
            raise RemoteBuildError("Linux receipt must describe exactly the candidate module")
        item = files[0]
        data = (root / 'release' / target.primary).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        facts = parse_elf(data)
        if (facts_record(facts) != facts_record(facts_from_record(item)) or item.get('problems') != []
                or item.get('sha256') != digest or report.get('module_sha256') != digest
                or facts.rpath is not None or facts.runpath is not None or glibc_problems(facts, (2, 35))):
            raise RemoteBuildError("Linux candidate ELF/floor/RPATH/hash differs from its receipt")
        candidate_origin = _linux_path(item.get('path'))
        if (runtime.get('module_path_error') or _linux_path(runtime.get('module_path')) != candidate_origin
                or report.get('module_path') != candidate_origin
                or PurePosixPath(candidate_origin).name != Path(target.primary).name):
            raise RemoteBuildError("Linux module origin differs between import and ELF receipts")
        providers = item.get('providers')
        if not isinstance(providers, list) or not providers:
            raise RemoteBuildError("Linux receipt has no resolved NEEDED providers")
        images = []
        for entry in providers:
            if not isinstance(entry, dict):
                raise RemoteBuildError("Linux provider receipt is malformed")
            origin = _linux_path(entry.get('path'))
            provider = facts_from_record(entry)
            if (not re.fullmatch(r'[0-9a-f]{64}', str(entry.get('sha256', '')))
                    or entry.get('problems') != [] or glibc_problems(provider, (2, 35), entry.get('provenance'))):
                raise RemoteBuildError("Linux provider lacks valid hash/floor/provenance")
            provenance = entry.get('provenance')
            if provenance is not None and (not isinstance(provenance, dict)
                    or any(provenance.get(key) != system[key] for key in system)
                    or not origin.startswith(('/lib/x86_64-linux-gnu/', '/usr/lib/x86_64-linux-gnu/'))):
                raise RemoteBuildError("Linux system provider provenance is inconsistent")
            images.append(MappedLibrary(Path(origin), "receipt", provider, sha256=entry['sha256']))
        expected = receipt.get('expected_qt_origins')
        qt_names = {f'libQt6{name}.so.6' for name in ('Core', 'Gui', 'Qml', 'Quick')}
        if not isinstance(expected, dict) or set(expected) != qt_names:
            raise RemoteBuildError("Linux receipt lacks the four bound PySide Qt origins")
        expected_paths = {name: Path(_linux_path(origin)) for name, origin in expected.items()}
        closure, problems = dependency_closure(facts, tuple(images), expected_paths, verify_paths=False)
        if problems or len(closure) != len(images):
            raise RemoteBuildError(f"Linux resolved provider closure refused: {problems or 'unneeded providers'}")
        origins = {image.facts.soname: image.path.as_posix() for image in closure}
        loaded, statuses, candidates = (runtime.get(key) for key in (
            'loaded_modules', 'loaded_module_status', 'loaded_module_candidates'))
        if not all(isinstance(value, dict) for value in (loaded, statuses, candidates)):
            raise RemoteBuildError("Linux canonical native origin records are missing")
        for name in (*sorted(qt_names), 'libstdc++.so.6', 'libgcc_s.so.1', 'libc.so.6'):
            entries, state = candidates.get(name), statuses.get(name)
            if (name not in origins or loaded.get(name) != origins[name] or not isinstance(state, dict)
                    or state.get('state') != 'available' or not isinstance(entries, list) or len(entries) != 1
                    or not isinstance(entries[0], dict) or entries[0].get('error')
                    or entries[0].get('path') != origins[name]):
                raise RemoteBuildError(f"Linux canonical native origin is not unique/matching: {name}")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ElfFormatError) as exc:
        raise RemoteBuildError(f"Linux native evidence is malformed: {exc}") from exc


def loaded_from_own_payload(probe: dict, forbidden: Sequence[Path] = ()) -> bool:
    """A product's own probe report names the runtime root it runs from and the core it loaded (Windows paths): the
    module lies inside that root and in no staging folder (``CARRIED``) nor below any ``forbidden`` path."""
    runtime, module = probe.get("runtime_root"), probe.get("module_path")
    if not isinstance(runtime, str) or not isinstance(module, str) or not runtime or not module:
        return False
    runtime_path, module_path = PureWindowsPath(runtime), PureWindowsPath(module)
    if (not module_path.is_relative_to(runtime_path)
            or {one.folder for one in CARRIED} & {part.lower() for part in module_path.parts}):
        return False
    return not any(module_path.is_relative_to(PureWindowsPath(str(path))) for path in forbidden)


def _validate_carried_module(staging: Path, manifest: dict[str, Any], target: RemoteTarget, *, commit: str,
                             version: str, token: str, qt_version: str, shaders: tuple[str, ...]) -> None:
    """The modules a product carries are their own workflows' validated builds (each one's own manifest, kept beside it, says
    so and names exactly the files the product publishes there): the native core's of the same commit and run, the audio
    core's the one the runner admitted for this commit. And the product's frozen probes loaded them in a frozen build."""

    for one, module in zip(CARRIED, (MODULE_TARGETS[target.native], AUDIO_TARGETS["audio_module"]), strict=True):
        folder = f"release/{one.folder}/"
        expected = {"schema": MANIFEST_SCHEMA, "target": module.key}
        try:
            if module.audio:
                carried, _identity = read_identity(staging / folder, module.key, commit)
            else:
                carried = json.loads((staging / folder / MANIFEST_NAME).read_text(encoding="utf-8"))
                expected.update(commit=commit, version=version, token=token)
        except (OSError, ValueError) as exc:
            raise RemoteBuildError(f"the product carries no readable {folder}{MANIFEST_NAME}: {exc}") from exc
        for name, value in expected.items():
            if carried.get(name) != value:
                raise RemoteBuildError(f"the manifest {name} of {one.module} is {carried.get(name)!r}, expected {value!r}")
        if not module.audio:
            _validate_module(carried, module, qt_version, shaders)
        built = {name: entry for name, entry in (carried.get("files") or {}).items() if name.startswith(folder)}
        published = {name: entry for name, entry in manifest["files"].items()
                     if name.startswith(folder) and name not in (folder + MANIFEST_NAME, folder + IDENTITY_NAME)}
        if not built or built != published:
            raise RemoteBuildError(f"the product's {folder} is not its own workflow's build: "
                                   f"{sorted(set(built) ^ set(published)) or 'different bytes'}")
    probe = REPORTS_PREFIX + NATIVE_PROBE_REPORT.format(key=target.key, token=token)
    if probe not in manifest["files"]:
        raise RemoteBuildError(f"the product lists no frozen probe report {probe}")
    try:
        report = json.loads((staging / probe).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RemoteBuildError(f"the frozen probe report {probe} is unreadable: {exc}") from exc
    if report.get("ok") is not True or report.get("frozen") is not True:
        raise RemoteBuildError(f"the frozen probe did not load the product's modules: {report.get('checks')}")
    products = report.get("products")
    expected = {"release/" + path for path in (target.primary, *target.companions)}
    if (not isinstance(products, list) or len(products) != len(expected)
            or {item.get("artifact") for item in products if isinstance(item, dict)} != expected):
        raise RemoteBuildError("native proof must cover the actual product and every companion executable")
    isolation = report.get("isolation")
    hidden = isolation.get("hidden") if isinstance(isolation, dict) else None
    if (not isinstance(hidden, list) or not {"release/" + one.folder for one in CARRIED} <= set(hidden)
            or isolation.get("restored") is not True):
        raise RemoteBuildError("actual-product native proof was not taken with the staging trees of its modules out of "
                               "sight; one of them may have supplied a module")
    for one in CARRIED:
        module_hash = manifest["files"]["release/" + one.module]["sha256"]
        for item in products:
            evidence = item.get(one.field)
            if (item.get("artifact_sha256") != manifest["files"][item["artifact"]]["sha256"]
                    or not isinstance(evidence, dict)
                    or evidence.get("ok") is not True or evidence.get("frozen") is not True
                    or evidence.get("module_sha256") != module_hash):
                raise RemoteBuildError(f"actual-product proof of {one.module} does not match the shipped executable/module bytes")
            if not loaded_from_own_payload(evidence):
                raise RemoteBuildError(f"actual-product proof did not load {one.module} from the product's own payload: "
                                       f"{evidence.get('module_path')!r} under {evidence.get('runtime_root')!r}")
        if target.key == "dashboard" and manifest["files"].get(
                "release/dashboard/" + one.packaged, {}).get("sha256") != module_hash:
            raise RemoteBuildError(f"Dashboard omits the validated {one.module} from its installed payload")


# Inputs actually compiled or used to bake the Linux native artifact; proof harnesses are excluded.
LINUX_NATIVE_INPUTS = (
    "native/core/CMakeLists.txt", "native/core/src", "native/core/shaders", "native/core/cmake",
    "native/core/build_linux.py", "widgets/spotify_visualizer/shaders/spectrum.frag",
    "native/tool_requirements.txt", "tools/native_sdk_fetch.py", ".github/workflows/native-module-linux.yml",
)
# All that makes the audio core and its proof: its sources, tests and controls, the pinned libraries, the workflow (which
# names the systems it runs on), and what its check and its judge load from elsewhere. This file is not among them: all it
# adds is the manifest, and today's rules look at that again when a build is taken.
AUDIO_INPUTS = (
    "native/audio", f".github/workflows/{AUDIO_WORKFLOW_FILE}", "tools/audio_module_build.py", "tools/linux_native_inventory.py",
    "rendering/native/elf_check.py", "rendering/native/linux_runtime.py", "rendering/native/runtime_check.py",
    "core/audio/core_module.py", "core/audio/news.py", "core/build_profile.py", "core/smp.py",
    "smp/audio/loader.py", "smp/audio/ring.py", "smp/audio/ring_layout.py",
)


@dataclass(frozen=True)
class EarlierBuild:
    """What lets a product take a module that another run has built, instead of building the same thing again."""

    inputs: tuple[str, ...]       # what must not differ between the two commits
    workflows: tuple[str, ...]    # the runs that build it: its own, and those of the products
    job: str = ""                 # their last job, which puts it up when all others are green ("": the run is only that)


# The Linux native core by the run ID Build Runner passes, the audio core by looking for one (``find_build``).
EARLIER: dict[str, EarlierBuild] = {
    "native_module_linux": EarlierBuild(LINUX_NATIVE_INPUTS, ("native-module-linux.yml",)),
    **dict.fromkeys(AUDIO_TARGETS, EarlierBuild(AUDIO_INPUTS, (AUDIO_WORKFLOW_FILE, WORKFLOW_FILE, "linux-build.yml"), "finish")),
}


def _later_main_head(root: Path, sha: str, head: object) -> bool:
    """A dispatch on ``main`` runs at main's head when GitHub processes it, so a push landing between the dispatch and
    that moment gives the run a later head than the requested commit (20 Dec: a Linux native run's head was the next
    commit and the runner refused a good build). The workflow still builds exactly the requested commit (it checks out
    ``inputs.commit``, and the manifest checked at download records it), so a head that descends from the requested
    commit is the same request. Anything else, or a head this checkout cannot place, is not."""
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head) or head == sha:
        return False
    try:
        return subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", sha, head],
                              capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _workflow_name(root: Path, workflow: str) -> str | None:
    """The workflow's declared ``name:``: the title GitHub shows for a run it has not processed yet (the API's
    ``name`` field follows the run-name once it is filled in, so it cannot stand for this)."""
    try:
        text = (root / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"(?m)^name:\s*(.+?)\s*$", text)
    return match.group(1).strip("'\"") if match else None


def _validate_run_identity(data: dict, target: RemoteTarget, sha: str, token: str, run_id: int,
                           root: Path = REPO_ROOT, *, unprocessed_title: bool = False) -> None:
    """``unprocessed_title``: the run id came from this request's own dispatch response, so a title GitHub has not
    filled in yet (the bare workflow name, while the run waits in GitHub's queue) is accepted; the downloaded manifest
    still proves the commit and token."""
    title = f"SRPSS native {target.source} ({target.key}-{token})" if target.module else f"SRPSS {target.key} ({target.key}-{token})"
    expected = {"id": run_id, "path": f".github/workflows/{target.workflow}", "event": "workflow_dispatch",
                "head_sha": sha, "display_title": title}
    mismatched = [field for field, value in expected.items() if data.get(field) != value
                  and not (field == "head_sha" and _later_main_head(root, sha, data.get(field)))
                  and not (field == "display_title" and unprocessed_title
                           and data.get(field) == _workflow_name(root, target.workflow) is not None)]
    if mismatched:
        raise RemoteBuildError(f"Recovery run {run_id} identity mismatch: {', '.join(mismatched)}")


def _need_commit(root: Path, sha: str) -> None:
    """A product's checkout holds its own commit alone; that of an earlier build is fetched when it is asked for."""
    try:
        _git(root, "cat-file", "-e", f"{sha}^{{commit}}")
    except RemoteBuildError:
        shallow = _git(root, "rev-parse", "--is-shallow-repository").strip() == "true"
        _git(root, "fetch", "--quiet", "--no-tags", *(("--depth=1",) if shallow else ()), "origin", sha)


def _need_clean(root: Path, key: str, product_commit: str) -> None:
    if _git(root, "rev-parse", "HEAD").strip() != product_commit:
        raise RemoteBuildError("product commit is not the current checkout")
    work_inputs = (*EARLIER[key].inputs, "requirements.txt")
    if (_git(root, "diff", "--name-only", "HEAD", "--", *work_inputs).strip()
            or _git(root, "ls-files", "--others", "--exclude-standard", "--", *work_inputs).strip()):
        raise RemoteBuildError("uncommitted native build inputs cannot be admitted")


def _changed(root: Path, one: str, other: str, paths: Sequence[str]) -> list[str]:
    """What differs, by its names alone: a runner's clone may hold the folders of every commit and no files of the others."""
    return _git(root, "diff", "--name-only", "--no-renames", one, other, "--", *paths).splitlines()


def _validate_maker(run: dict, earlier: EarlierBuild, run_id: int) -> None:
    """GitHub's word on a run that left a module: one of our own workflows, started by hand or by Build Runner in this very
    repository, and the job that puts the module up, last of all, was green in the attempt that did it."""
    def of(name: str) -> Any:
        return (run.get(name) or {}).get("id")

    if (run.get("id") != run_id or run.get("event") != "workflow_dispatch" or of("repository") is None
            or of("head_repository") != of("repository")
            or run.get("path") not in {f".github/workflows/{name}" for name in earlier.workflows}):
        raise RemoteBuildError(f"run {run_id} is no build of ours: {run.get('path')}, started by {run.get('event')}")
    if not any(str(job.get("name", "")).rpartition(" / ")[2] == earlier.job and job.get("conclusion") == "success"
               for job in run.get("jobs") or ()):
        raise RemoteBuildError(f"run {run_id} was not green to its end: no job {earlier.job!r} of it succeeded")


def admit_build(root: Path, key: str, artifact: Path, product_commit: str, run_id: str, run_attempt: str,
                run_receipt: Path, *, own_run: str = "") -> dict:
    """Admit one build of a module by the run that made it, for a product of another commit: on its own evidence, on
    GitHub's word about the run (``run_receipt``, see ``fetch_build``), and because nothing it was made from differs
    between the two commits. ``own_run`` is the run that asks: what it has built itself needs no word on who made it."""
    earlier, target = EARLIER[key], ALL_TARGETS[key]
    if not re.fullmatch(r"[1-9][0-9]*", str(run_id)) or not _SHA.fullmatch(product_commit):
        raise RemoteBuildError("explicit native run ID and product commit are required")
    _need_clean(root, key, product_commit)
    manifest = _read_report(artifact / MANIFEST_NAME)
    native_commit = manifest.get("commit")
    token = manifest.get("token")
    if not isinstance(native_commit, str) or not _SHA.fullmatch(native_commit):
        raise RemoteBuildError("native artifact has no valid source commit")
    if not isinstance(token, str) or not RUN_TOKEN.fullmatch(token):
        raise RemoteBuildError("native artifact has no valid token")
    if (not re.fullmatch(r"[1-9][0-9]*", str(run_attempt))
            or manifest.get("github_run_attempt") != str(run_attempt)):
        raise RemoteBuildError("native artifact run attempt does not match requested run")
    if manifest.get("github_run_id") != str(run_id):
        raise RemoteBuildError("native artifact run ID does not match requested run")
    run = _read_report(run_receipt)
    if earlier.job:
        if str(run_id) != own_run:
            _validate_maker(run, earlier, int(run_id))
    else:
        _validate_run_identity(run, target, native_commit, token, int(run_id), root)
        if (run.get("status") != "completed" or run.get("conclusion") != "success"
                or type(run.get("run_attempt")) is not int or str(run["run_attempt"]) != str(run_attempt)):
            raise RemoteBuildError("native workflow run is not the verified successful attempt")
    for commit in (native_commit, product_commit):
        _need_commit(root, commit)
        missing = set(earlier.inputs) - set(_git(root, "ls-tree", "--name-only", commit, "--", *earlier.inputs).splitlines())
        if missing:
            raise RemoteBuildError(f"{commit} has no {', '.join(sorted(missing))}: its native inputs cannot be compared")
    changed = _changed(root, native_commit, product_commit, earlier.inputs)
    # A run executes the workflow of the head it was started on, which may be later than the commit it was told to build.
    head = run.get("head_sha")
    if str(run_id) != own_run and head != native_commit:
        _need_commit(root, str(head))
        changed += _changed(root, str(head), product_commit, (f".github/workflows/{target.workflow}",))
    if changed:
        raise RemoteBuildError(f"native compiled inputs changed: {', '.join(changed)}")
    checks: dict[str, Any] = {}
    if target.audio:
        checks["audio_contract"] = audio_contract_at_commit(root, native_commit)
    else:
        checks["linux_contract"] = linux_contract_at_commit(root, native_commit)
        if checks["linux_contract"] != linux_contract_at_commit(root, product_commit):
            raise RemoteBuildError("native ABI, stable API or PySide pin differs from product")
        checks["qt_version"] = qt_version_at_commit(root, native_commit)
        checks["shaders"] = shaders_at_commit(root, native_commit, target.source)
    validate_staging(artifact, key, commit=native_commit, version=version_at_commit(root, native_commit), token=token,
                     expected_run_id=str(run_id), expected_run_attempt=str(run_attempt), **checks)
    return {"native_commit": native_commit, "product_commit": product_commit, "native_run_id": str(run_id), "native_run_attempt": str(run_attempt)}


def _digest(text: object) -> str:
    """GitHub's record says ``sha256:`` before it, the action that uploads does not."""
    return str(text or "").removeprefix("sha256:")


def fetch_build(cli: GitHubCli, key: str, run_id: str, to: Path, receipt: Path, *, digest: str = "") -> dict:
    """(Runner) What run ``run_id`` has left of ``key``, unpacked into ``to``, only if it is byte for byte what GitHub has on
    record for it, and what ``digest`` says where the caller was told one. ``receipt`` gets GitHub's word about the run."""
    artifact = ALL_TARGETS[key].artifact
    stored = cli.run_artifact(int(run_id), artifact)
    if stored is None:
        raise RemoteBuildError(f"run {run_id} holds no {artifact}, or none any more")
    shutil.rmtree(to, ignore_errors=True)
    to.mkdir(parents=True)
    packed = to.with_name(to.name + ".zip")
    try:
        cli.artifact_zip(int(stored["id"]), packed)
        found = sha256_file(packed)
        for whose, said in (("GitHub's record", _digest(stored.get("digest"))), ("the job that chose it", _digest(digest) or found)):
            if found != said:
                raise RemoteBuildError(f"{artifact} of run {run_id} is not what {whose} says: its digest is {found}, not "
                                       f"{said or 'on record'}")
        with zipfile.ZipFile(packed) as archive:
            archive.extractall(to)
    finally:
        packed.unlink(missing_ok=True)
    run = cli.run_record(int(run_id))
    attempt = str(_read_report(to / MANIFEST_NAME).get("github_run_attempt") or "")
    run["jobs"] = cli.attempt_jobs(int(run_id), int(attempt)) if re.fullmatch(r"[1-9][0-9]*", attempt) else []
    run["artifact"] = stored
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(run), encoding="utf-8")
    print(f"[REMOTE-BUILD] {artifact} of run {run_id} ({run.get('html_url')}), attempt {attempt}: sha256 {found}", flush=True)
    return {**stored, "digest": found, "attempt": attempt}


def _unfit(root: Path, key: str, commit: str, product_commit: str) -> str:
    """Why a build of ``commit`` cannot stand in for one of ``product_commit`` ("": it can)."""
    try:
        _git(root, "cat-file", "-e", f"{commit}^{{commit}}")
    except RemoteBuildError:
        return "its commit is no longer in the repository"
    changed = _changed(root, commit, product_commit, EARLIER[key].inputs)
    return f"other inputs: {changed[0]}{f' and {len(changed) - 1} more' if len(changed) > 1 else ''}" if changed else ""


def find_build(root: Path, cli: GitHubCli, key: str, product_commit: str, compiler: dict, work: Path) -> dict | None:
    """(Runner) The newest green build whose inputs are those of ``product_commit``, admitted, with the digest of what it
    left. None when there is none: the caller builds. A build that has the inputs and is not what it says it is raises:
    that is no reason to build anew in silence."""
    _need_clean(root, key, product_commit)
    earlier, target = EARLIER[key], ALL_TARGETS[key]
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[REMOTE-BUILD] Looking for a green {target.artifact} with the inputs of {product_commit}", flush=True)
    looked: dict[str, str] = {}
    for stored in cli.artifacts(target.artifact):
        maker = stored.get("workflow_run") or {}
        run_id, head = maker.get("id"), str(maker.get("head_sha"))
        if (stored.get("expired") or str(stored.get("expires_at")) < tomorrow
                or maker.get("head_repository_id") != maker.get("repository_id")):
            continue
        if head not in looked:
            looked[head] = _unfit(root, key, head, product_commit)
        reason = looked[head]
        if not reason:
            path = str(cli.run_record(int(run_id)).get("path"))
            reason = "" if PurePosixPath(path).name in earlier.workflows else f"made by {path}"
        if not reason:
            folder, receipt = work / "module", work / "run.json"
            fetched = fetch_build(cli, key, str(run_id), folder, receipt)
            manifest = _read_report(folder / MANIFEST_NAME)
            built, token = str(manifest.get("commit")), manifest.get("token")
            # Some honestly say themselves that they are something else: another commit than the run's head was asked for, the
            # machine had another compiler, or a product went on without a file that its maker's server did not give out.
            reason = "" if built == head else _unfit(root, key, built, product_commit)
            if not reason and manifest.get("compiler") != compiler:
                reason = f"compiled by {manifest.get('compiler')}, this machine has {compiler}"
            if not reason and _read_report(folder / REPORTS_DIR / f"{key}_judge_{token}.json").get("absent"):
                reason = "its judge had to do without some of its files"
        if reason:
            print(f"[REMOTE-BUILD]   run {run_id} of {head[:8]}: {reason}", flush=True)
            continue
        try:
            identity = admit_build(root, key, folder, product_commit, str(run_id), fetched["attempt"], receipt)
        except RemoteBuildError as exc:
            raise RemoteBuildError(f"run {run_id} has the inputs of {product_commit} but is not what it says it is: {exc}. "
                                   f"The newest fitting build is taken: build one by hand to pass this one by "
                                   f"(run --target {key})") from exc
        print(f"[REMOTE-BUILD] TAKEN: {target.artifact} of run {run_id}, built from {identity['native_commit']} on "
              f"{stored.get('created_at')} with the same inputs; sha256 {fetched['digest']}", flush=True)
        return {**identity, "digest": fetched["digest"]}
    print(f"[REMOTE-BUILD] No build fits: {target.artifact} is built and proven now", flush=True)
    return None


def place_native_module(root: Path, artifact_dir: Path, commit: str, token: str) -> tuple[Path, ...]:
    """(Runner, product build) Validate the native workflow's artifact of this run against the checkout (the built
    commit: its version, pinned Qt and shader sources) and place it in ``release/<module payload>`` with its manifest
    beside it, and its reports in ``logs/``, as a local publish of the module would."""

    module = CARRIED_NATIVE
    sources = root / module.source / "shaders"
    try:
        qt_version = pinned_qt_version(root / "requirements.txt")
    except SdkFetchError as exc:
        raise RemoteBuildError(str(exc)) from exc
    version = parse_app_version((root / "versioning.py").read_text(encoding="utf-8"))
    shaders = expected_shaders([path.name for path in sources.iterdir()] if sources.is_dir() else [])
    validate_staging(artifact_dir, module.key, commit=commit, version=version, token=token, qt_version=qt_version,
                     shaders=shaders)
    payload = root / "release" / module.payload_dirs[0]
    shutil.rmtree(payload, ignore_errors=True)
    shutil.copytree(artifact_dir / "release" / module.payload_dirs[0], payload)
    placed = [path for path in payload.rglob("*") if path.is_file()]
    placed.append(Path(shutil.copy2(artifact_dir / MANIFEST_NAME, payload / MANIFEST_NAME)))
    (root / REPORTS_DIR).mkdir(exist_ok=True)
    for name in module.report_names(token):
        report = artifact_dir / REPORTS_DIR / name
        if report.is_file():
            shutil.copy2(report, root / REPORTS_DIR / name)
    return tuple(placed)


def place_app_sound(root: Path, artifact_dir: Path, commit: str, run_id: str, receipt: Path, target_key: str,
                    own_run: str) -> tuple[Path, ...]:
    """(Runner, product build) Of the audio workflow's artifact, this run's or an earlier one's (``admit_build``), the one
    module that a product carries: placed in its folder below ``release/``, with its licence texts, the manifest and the
    identity beside it. The player's two stay in the artifact."""

    target = AUDIO_TARGETS[target_key]
    attempt = str(_read_report(artifact_dir / MANIFEST_NAME).get("github_run_attempt") or "")
    identity = admit_build(root, target_key, artifact_dir, commit, run_id, attempt, receipt, own_run=own_run)
    folder = next(one for one in target.payload_dirs if PurePosixPath(one).name == CARRIED_SOUND.folder)
    payload = root / "release" / folder
    shutil.rmtree(payload, ignore_errors=True)
    shutil.copytree(artifact_dir / "release" / folder, payload)
    shutil.copy2(artifact_dir / MANIFEST_NAME, payload / MANIFEST_NAME)
    (payload / IDENTITY_NAME).write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
    return tuple(path for path in payload.rglob("*") if path.is_file())


# --------------------------------------------------------------------------------------------- publish (local)


def publish_payload(staging: Path, release_dir: Path, target_key: str) -> tuple[Path, ...]:
    """Swap the validated payload directories into ``release_dir``; on any failure restore the previous ones. A
    product's carried modules are not among them (``RemoteTarget.published_dirs``)."""

    target = ALL_TARGETS[target_key]
    release_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:8]
    steps: list[list[Any]] = []          # [final, staged, backup or None, placed]
    try:
        for directory in target.published_dirs:
            final, staged = release_dir / directory, staging / "release" / directory
            final.parent.mkdir(parents=True, exist_ok=True)
            backup = None
            if final.exists():
                backup = final.parent / f".remote_previous_{final.name}_{tag}"
                final.rename(backup)
            step = [final, staged, backup, False]
            steps.append(step)
            shutil.move(str(staged), str(final))
            step[3] = True
    except OSError as exc:
        restore_errors = []
        for final, staged, backup, placed in reversed(steps):
            try:
                if placed:
                    shutil.move(str(final), str(staged))
                elif final.exists():
                    # A cross-volume move can create a partial destination before copying fails.
                    # The prior payload is already in this step's sibling backup.
                    shutil.rmtree(final)
                if backup is not None:
                    backup.rename(final)
            except OSError as restore_exc:
                restore_errors.append(f"{final}: {restore_exc}")
        note = f"; restoring failed for {', '.join(restore_errors)}" if restore_errors else "; the previous payload was kept"
        raise RemoteBuildError(f"could not replace the published payload ({exc}){note}") from exc
    for _final, _staged, backup, _placed in steps:
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
    return tuple(release_dir / directory for directory in target.published_dirs)


@dataclass(frozen=True)
class GitpackResult:
    moved: tuple[Path, ...] = ()
    absent: tuple[str, ...] = ()          # built kinds whose file was not there (reported, never invented)
    held: tuple[str, ...] = ()            # present items left where their job put them: their set is incomplete


def gitpack_has(release_dir: Path, job_key: str) -> bool:
    """Whether ``release/gitpack`` holds an item of a kind this job makes (its output was collected, not lost)."""
    folder = release_dir / GITPACK_DIR
    return any(any(folder.glob(kind.family)) for kind in GITPACK_KINDS if kind.job == job_key and folder.is_dir())


def collect_gitpack(release_dir: Path, built: Sequence[str], version: str, *, batch_ok: bool) -> GitpackResult:
    """The last stage of a build batch: move what the operator normally publishes into ``release/gitpack``.

    Called by Build Runner only after every compile, validation, probe and installer step has finished, so nothing
    collected here can feed a later validator, probe, manifest or installer. ``built`` are the jobs that succeeded in
    this batch: only their kinds move, earlier items of the other kinds stay. A batch that did not wholly succeed
    (``batch_ok`` false) moves nothing. Every item arrives under a temporary name and replaces its older self in one
    rename, so a half-written file never carries the real name. A job's kinds are one set: an item that is not there
    is reported as absent and the rest of its set stays where its job left it (``held``), so ``gitpack`` never mixes a
    new tarball with an older DEB or AppImage."""
    if not batch_ok:
        return GitpackResult()
    wanted = [(kind, release_dir / kind.folder / kind.filename(version)) for kind in GITPACK_KINDS if kind.job in built]
    incomplete = {kind.job for kind, path in wanted if not path.is_file()}
    present = [(kind, path) for kind, path in wanted if path.is_file() and kind.job not in incomplete]
    absent = tuple(kind.filename(version) for kind, path in wanted if not path.is_file())
    held = tuple(path.name for kind, path in wanted if path.is_file() and kind.job in incomplete)
    folder = release_dir / GITPACK_DIR
    moved: list[Path] = []
    if present:
        folder.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:8]
    for kind, source in present:
        final = folder / source.name
        incoming = folder / f".incoming_{tag}_{source.name}"
        try:
            shutil.move(str(source), str(incoming))
            os.replace(incoming, final)
        except OSError as exc:
            # Never lose the item: a move that died midway leaves the source whole and only a partial copy to
            # drop; a refused rename (the old item is in use) leaves the only copy under the temporary name, which
            # goes back to where it came from.
            note = ""
            try:
                if source.exists():
                    incoming.unlink(missing_ok=True)
                elif incoming.exists():
                    shutil.move(str(incoming), str(source))
            except OSError as back_exc:
                note = f"; the item is kept as {incoming} ({back_exc})"
            done =", ".join(path.name for path in moved) or "nothing"
            raise RemoteBuildError(f"could not collect {source.name} into release/gitpack ({exc}); "
                                   f"already collected whole: {done}{note}") from exc
        moved.append(final)
        for older in folder.glob(kind.family):
            if older != final and older.is_file():
                older.unlink(missing_ok=True)
    return GitpackResult(tuple(moved), absent, held)


# ------------------------------------------------------------------------------------------------- GitHub CLI

Runner = Callable[[Sequence[str], "float | None"], subprocess.CompletedProcess]


def plain_runner(args: Sequence[str], timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        list(args), cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=cli_environment(), **_no_window(),
    )


@dataclass(frozen=True)
class RunState:
    status: str
    conclusion: str
    url: str
    step: str = ""

    @property
    def completed(self) -> bool:
        return self.status == "completed"


class GitHubCli:
    """The few ``gh`` calls a remote build needs. ``run`` executes them (Build Runner routes it through its
    cancellable process owner); ``cancel_runner`` stays usable after the operator's stop, to cancel the real runs."""

    def __init__(self, run: Runner = plain_runner, cancel_runner: Runner = plain_runner) -> None:
        self._run = run
        self._cancel_runner = cancel_runner

    def _call(self, *args: str, timeout: float | None = 120.0) -> str:
        try:
            completed = self._run(["gh", *args], timeout)
        except subprocess.TimeoutExpired as exc:
            raise RemoteQueryTimeout(f"gh {' '.join(args[:2])} timed out after {timeout}s") from exc
        if completed.returncode == 124:      # the build runner's process owner: its timeout (``timed out after``)
            raise RemoteQueryTimeout(f"gh {' '.join(args[:2])} timed out after {timeout}s")
        if completed.returncode:
            detail = (completed.stderr or completed.stdout or "").strip().splitlines()
            raise RemoteBuildError(f"gh {' '.join(args[:2])} failed: {detail[-1] if detail else completed.returncode}")
        return completed.stdout or ""

    def signed_in(self) -> bool:
        return self._run(["gh", "auth", "status"], 30.0).returncode == 0

    def workflow_registered(self, workflow: str = WORKFLOW_FILE) -> bool:
        """GitHub dispatches a workflow only once its file is on the default branch."""
        return self._run(["gh", "workflow", "view", workflow], 60.0).returncode == 0

    def actions_policy_problem(self) -> str | None:
        """Why the repository's Actions policy would refuse to start the workflow (None: it can start).

        The workflow uses GitHub's own actions (checkout, setup-python, cache, upload-artifact); a policy of local
        actions only makes every run end at once in ``startup_failure`` (seen 8 Nov 2026)."""
        try:
            policy = json.loads(self._call("api", "repos/{owner}/{repo}/actions/permissions", timeout=60.0) or "{}")
        except (RemoteBuildError, ValueError):
            return None                     # unreadable: let the run itself report what GitHub says
        if not policy.get("enabled", True):
            return "GitHub Actions is disabled for this repository"
        allowed = policy.get("allowed_actions")
        if allowed == "selected":
            try:
                selected = json.loads(self._call(
                    "api", "repos/{owner}/{repo}/actions/permissions/selected-actions", timeout=60.0) or "{}")
            except (RemoteBuildError, ValueError):
                return None
            if selected.get("github_owned_allowed"):
                return None
        elif allowed != "local_only":
            return None
        return ("the repository allows only its own actions; enable 'Allow actions created by GitHub' "
                "(Settings > Actions > General)")

    def startup_failure(self, since: datetime, sha: str, workflow: str = WORKFLOW_FILE, *,
                        timeout: float | None = None) -> str | None:
        """The URL of a run of ``workflow`` that GitHub refused to start after ``since`` (its custom name is never
        applied, so the request id cannot find it). This is a diagnostic, not attribution to a dispatch."""
        call = self._call
        if timeout is not None:
            def call(*args: str) -> str:
                return self._call(*args, timeout=timeout)
        listed = json.loads(call(
            "run", "list", "--workflow", workflow, "--event", "workflow_dispatch", "--limit", "30",
            "--json", "conclusion,createdAt,headSha,url",
        ) or "[]")
        for run in listed:
            created = str(run.get("createdAt", "")).replace("Z", "+00:00")
            try:
                when = datetime.fromisoformat(created)
            except ValueError:
                continue
            if run.get("conclusion") == "startup_failure" and run.get("headSha") == sha and when >= since:
                return str(run.get("url", ""))
        return None

    def dispatch(self, target_key: str, branch: str, sha: str, token: str) -> int | None:
        """Dispatch, and return the run GitHub created when it says (``gh`` 2.87+ asks for the run's details and
        prints its URL; February 2026 API). Without it the run is found by its exact title, which GitHub fills in
        only once it processes the run: on 20 Dec that took 5 to 10 minutes, past every discovery window."""
        target = ALL_TARGETS[target_key]
        fields = [argument for value in target.dispatch_inputs(sha, token) for argument in ("-f", value)]
        output = self._call("workflow", "run", target.workflow, "--ref", branch, *fields)
        match = re.search(r"/actions/runs/([1-9][0-9]*)\b", output or "")
        return int(match.group(1)) if match else None

    def dispatched_run(self, key: str, sha: str, token: str, run_id: int) -> tuple[int, str]:
        """Verify the run this request's own dispatch returned: its workflow, event and commit (a title GitHub has not
        filled in yet is accepted, see ``_validate_run_identity``)."""
        data = json.loads(self._call("api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}",
                                     timeout=IDENTITY_QUERY_SECONDS) or "{}")
        _validate_run_identity(data, ALL_TARGETS[key], sha, token, run_id, unprocessed_title=True)
        return run_id, str(data.get("html_url", ""))

    def find_run(self, request_id: str, *, after_stop: bool = False,
                 workflow: str = WORKFLOW_FILE, timeout: float | None = None) -> tuple[int, str] | None:
        args = ["gh", "run", "list", "--workflow", workflow, "--event", "workflow_dispatch", "--limit", "30",
                "--json", "databaseId,displayTitle,url"]
        if after_stop:      # the operator stopped: look it up anyway, so the run can be cancelled on GitHub
            try:
                completed = self._cancel_runner(args, 60.0)
            except (OSError, subprocess.SubprocessError):
                return None
            if completed.returncode:
                return None
            output = completed.stdout
        else:
            output = self._call(*args[1:]) if timeout is None else self._call(*args[1:], timeout=timeout)
        listed = json.loads(output or "[]")
        for run in listed:
            if request_id in str(run.get("displayTitle", "")):
                return int(run["databaseId"]), str(run.get("url", ""))
        return None

    def run_state(self, run_id: int) -> RunState:
        data = json.loads(self._call("run", "view", str(run_id), "--json", "status,conclusion,url,jobs") or "{}")
        step = ""
        for job in data.get("jobs") or ():
            for candidate in job.get("steps") or ():
                if candidate.get("status") == "in_progress":
                    step = str(candidate.get("name", ""))
        return RunState(str(data.get("status", "")), str(data.get("conclusion") or ""), str(data.get("url", "")), step)

    def recover_run(self, key: str, sha: str, token: str, run_id: int | None = None, *,
                    after_stop: bool = False,
                    remaining_seconds: Callable[[], float] | None = None) -> tuple[int, str] | None:
        """One bounded discovery, then verify the existing run's identity. Never dispatch or infer from recency."""
        target = ALL_TARGETS[key]
        call = self._call
        if remaining_seconds is not None:
            def call(*args: str) -> str:
                remaining = remaining_seconds()
                if remaining <= 0:
                    raise RemoteBuildError("Run visibility budget exhausted before identity query")
                return self._call(*args, timeout=min(remaining, IDENTITY_QUERY_SECONDS))
        if after_stop:
            def call(*args: str) -> str:
                try:
                    completed = self._cancel_runner(['gh', *args], 60.0)
                except (OSError, subprocess.SubprocessError) as exc:
                    raise RemoteBuildError(f"Stopped-run identity query failed: {exc}") from exc
                if completed.returncode:
                    raise RemoteBuildError("Stopped-run identity query failed; the accepted run may still exist")
                return completed.stdout or ""
        title = (f"SRPSS native {target.source} ({key}-{token})" if target.module
                 else f"SRPSS {key} ({key}-{token})")
        if run_id is None:
            listed = json.loads(call("run", "list", "--workflow", target.workflow, "--event",
                                          "workflow_dispatch", "--commit", sha, "--limit", "100",
                                          "--json", "databaseId,displayTitle") or "[]")
            matches = [entry for entry in listed if entry.get("displayTitle") == title]
            if not matches:
                # The commit-filtered list may show a new run later than the workflow's own list: an accepted Linux
                # build stayed unlisted for 87 s while the Windows lookups (no commit filter) saw theirs in 8 s (20 Dec).
                # The exact title (target and token) is unique, and the identity check below still requires the commit.
                listed = json.loads(call("run", "list", "--workflow", target.workflow, "--event",
                                              "workflow_dispatch", "--limit", "100",
                                              "--json", "databaseId,displayTitle") or "[]")
                matches = [entry for entry in listed if entry.get("displayTitle") == title]
            if not matches:
                return None
            if len(matches) != 1:
                raise RemoteBuildError("Recovery identity is ambiguous: multiple runs have the exact target/token")
            run_id = int(matches[0]["databaseId"])
        if run_id <= 0:
            raise RemoteBuildError("Recovery run id must be positive")
        data = json.loads(call("api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}") or "{}")
        _validate_run_identity(data, target, sha, token, run_id)
        return run_id, str(data.get("html_url", ""))

    def cancel(self, run_id: int) -> bool:
        try:
            return self._cancel_runner(["gh", "run", "cancel", str(run_id)], 60.0).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def download(self, run_id: int, artifact: str, destination: Path) -> None:
        self._call("run", "download", str(run_id), "--name", artifact, "--dir", str(destination), timeout=None)

    def _ask(self, path: str, *more: str) -> str:
        return self._call("api", f"repos/{{owner}}/{{repo}}/actions/{path}", *more) or ""

    def artifacts(self, name: str) -> list[dict]:
        """Every stored artifact of that name, the newest first."""
        listed = self._ask(f"artifacts?name={name}&per_page=100", "--paginate", "--jq", ".artifacts[] | tojson").splitlines()
        return sorted((json.loads(line) for line in listed if line), key=lambda one: str(one.get("created_at")), reverse=True)

    def run_artifact(self, run_id: int, name: str) -> dict | None:
        """What a run still holds under that name; of a repeated run the last one."""
        held = json.loads(self._ask(f"runs/{run_id}/artifacts?name={name}&per_page=100") or "{}").get("artifacts") or []
        return max((one for one in held if not one.get("expired")), key=lambda one: str(one.get("created_at")), default=None)

    def run_record(self, run_id: int) -> dict:
        return json.loads(self._ask(f"runs/{run_id}") or "{}")

    def attempt_jobs(self, run_id: int, attempt: int) -> list[dict]:
        listed = json.loads(self._ask(f"runs/{run_id}/attempts/{attempt}/jobs?per_page=100") or "{}")
        return [{name: job.get(name) for name in ("name", "conclusion")} for job in listed.get("jobs") or ()]

    def artifact_zip(self, artifact_id: int, destination: Path) -> None:
        """An artifact as it is stored: ``gh run download`` unpacks it and says nothing about its digest."""
        with destination.open("wb") as stream:
            completed = subprocess.run(
                ["gh", "api", f"repos/{{owner}}/{{repo}}/actions/artifacts/{artifact_id}/zip"], cwd=REPO_ROOT, stdout=stream,
                stderr=subprocess.PIPE, timeout=600, env=cli_environment(), **_no_window())
        if completed.returncode:
            raise RemoteBuildError(f"artifact {artifact_id} could not be fetched: {completed.stderr.decode(errors='replace').strip()}")

    def failed_log(self, run_id: int) -> str:
        completed = self._run(["gh", "run", "view", str(run_id), "--log-failed"], 120.0)
        lines = (completed.stdout or completed.stderr or "").splitlines()
        return "\n".join(lines[-FAILED_LOG_LINES:])


# ------------------------------------------------------------------------------------------------ orchestration


@dataclass(frozen=True)
class RemoteResult:
    """One remote product's outcome, shaped like Build Runner's JobResult."""

    key: str
    returncode: int
    detail: str
    log_path: Path
    output_path: Path
    aborted: bool = False
    evidence_path: Path | None = None
    run_url: str | None = None

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class _RunLog:
    def __init__(self, path: Path, header: str, *, append: bool = False) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a" if append else "w", encoding="utf-8") as handle:
            handle.write(header)

    def write(self, line: str) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{datetime.now().isoformat(timespec='seconds')}] {line}\n")


Emit = Callable[[str, str, object], None]      # (kind, product key, payload): "status" text, "link" url, "done"


def clear_batch_receipts(evidence_dir: Path, keys: Sequence[str]) -> tuple[Path, ...]:
    """The start of a batch: clear the receipts of the jobs this batch will build (a job outside it keeps its last).
    A GitHub target's reports are named by its ``RemoteTarget`` (the native probe, a module's build and import reports)."""

    def reports(key: str, token: str) -> tuple[str, ...]:
        target = ALL_TARGETS.get(key)
        return target.report_names(token) if target else ()

    return clear_job_receipts(evidence_dir, keys, reports)


def run_remote_builds(
    repo_root: Path,
    cli: GitHubCli,
    keys: Sequence[str],
    commit: PushedCommit,
    token: str,
    *,
    log_dir: Path,
    release_dir: Path,
    cancelled: Callable[[], bool],
    emit: Emit,
    between: Callable[[], None] | None = None,
    on_admitted: Callable[[], None] | None = None,
    poll_seconds: float = POLL_SECONDS,
    appear_seconds: float = RUN_APPEAR_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    recover: bool = False,
    recovery_run_id: int | None = None,
) -> dict[str, RemoteResult]:
    """Dispatch products, follow runs, then retrieve, validate and publish each success.

    Normal admission keeps Windows targets before Linux native targets. Each
    accepted request waits for run visibility before the next request is sent;
    visible queued/building runs execute concurrently, without completion waits.

    ``between`` runs local work (the Reddit Helper) while GitHub builds. ``cancelled`` is polled throughout; once it
    is set, every run still active on GitHub is cancelled there, not merely abandoned.
    ``recover`` follows one explicitly identified earlier build without dispatch or branch-tip preflight; discovery
    is a single bounded lookup. Its terminal monitor, retrieval, validation and publication are the normal owner's.
    """

    if not RUN_TOKEN.match(token):
        raise RemoteBuildError(f"token must be yyyyMMdd_HHmmss_ffffff, got {token!r}")
    if recover and (len(keys) != 1 or not _SHA.fullmatch(commit.sha)):
        raise RemoteBuildError("Recovery requires one target and its full 40-character commit SHA")
    if recovery_run_id is not None and not recover:
        raise RemoteBuildError("An existing run id is only accepted in recovery mode")
    results: dict[str, RemoteResult] = {}
    logs: dict[str, _RunLog] = {}
    for key in keys:
        target = ALL_TARGETS[key]
        logs[key] = _RunLog(
            log_dir / f"build_runner_{key}_{token}.log",
            f"\nSRPSS Build Runner · GitHub Remote{' recovery (no dispatch)' if recover else ''}\nProduct: {key}\n"
            f"Commit: {commit.sha if recover else commit.describe()}\nRun token: {token}\n"
            f"Workflow: .github/workflows/{target.workflow} (artifact {target.artifact})\n{'=' * 72}\n",
            append=recover,
        )

    def workflow(key: str) -> str:
        return ALL_TARGETS[key].workflow

    def finish(key: str, returncode: int, detail: str, *, aborted: bool = False, url: str | None = None) -> None:
        target = ALL_TARGETS[key]
        logs[key].write(f"Result: {detail} (exit {returncode})")
        evidence = None
        if returncode == 0:
            # Only a published build has an evidence bundle: after a failure the release tree still holds the
            # previous payload, whose identity must not be filed under this run (its log has the failure).
            try:
                evidence = write_build_evidence(
                    log_dir, key, token, logs[key].path, release_dir / target.primary, returncode,
                    companions=tuple(release_dir / companion for companion in target.companions),
                )
            except (OSError, ValueError) as exc:
                detail += f"; evidence ZIP failed: {exc}"
        results[key] = RemoteResult(key, returncode, detail, logs[key].path, release_dir / target.payload_dirs[0],
                                    aborted=aborted, evidence_path=evidence, run_url=url)
        emit("done", key, results[key])

    current = commit
    if not recover:
        try:
            current = resolve_pushed_commit(repo_root, commit.branch)
        except RemoteBuildError as exc:
            for key in keys:
                finish(key, 1, f"Could not re-check origin/{commit.branch}: {exc}")
            return results
        if current.sha != commit.sha:
            for key in keys:
                finish(key, 1, f"origin/{commit.branch} moved since pre-flight ({commit.short} -> {current.short}); "
                               "re-run pre-flight to build the new commit")
            return results
    try:
        version = version_at_commit(repo_root, commit.sha)
    except RemoteBuildError as exc:
        for key in keys:
            finish(key, 1, f"Could not read the built commit's version: {exc}")
        return results

    runs: dict[str, tuple[int, str]] = {}
    pending: list[str] = []
    admission_blocked = ""
    # The Windows requests of a batch share this window; a Linux request gets a whole one from its own dispatch
    # (``discover_linux``): dispatched last, it once had only what the earlier requests left of the shared window (87 s
    # of 120, 20 Dec) and its accepted, green build went unfetched.
    visibility_deadline = clock() + appear_seconds if not recover else None

    def lookup_existing(key: str) -> None:
        try:
            if visibility_deadline is None:
                found = cli.find_run(f"{key}-{token}", workflow=workflow(key))
            else:
                remaining = visibility_deadline - clock()
                if remaining <= 0:
                    return
                found = cli.find_run(f"{key}-{token}", workflow=workflow(key), timeout=remaining)
        except (RemoteBuildError, RemoteCancelled) as exc:
            logs[key].write(f"Run lookup failed: {exc}")
            found = None
        if found is not None:
            runs[key] = found
            logs[key].write(f"GitHub run {found[0]}: {found[1]}")
            emit("link", key, found[1])
            emit("status", key, "Queued")

    def discover_linux(key: str, *, interrupted: bool = False) -> bool:
        """Bounded exact lookup for one accepted/possibly accepted request, never a redispatch, within a whole window
        from its own dispatch. A query that times out tells nothing, so the lookup tries again until the window ends."""
        started, attempts = clock(), 0
        deadline = started + appear_seconds if visibility_deadline is None else max(visibility_deadline,
                                                                                    started + appear_seconds)
        while not interrupted and not cancelled() and clock() < deadline:
            attempts += 1
            for existing in pending:
                if existing not in runs and ALL_TARGETS[existing].platform != "linux-x86_64":
                    lookup_existing(existing)
            if cancelled():
                break
            try:
                found = cli.recover_run(key, commit.sha, token,
                                        remaining_seconds=lambda: deadline - clock())
            except RemoteCancelled:
                interrupted = True
                break
            except RemoteQueryTimeout as exc:
                logs[key].write(f"Run lookup {attempts}: {exc}; trying again within the window")
                continue
            except (RemoteBuildError, ValueError, TypeError, KeyError, AttributeError) as exc:
                pending.remove(key)
                logs[key].write(f"Run lookup: attempt {attempts} after {clock() - started:.0f} s of "
                                f"{deadline - started:.0f} s left at dispatch")
                finish(key, 1, f"Linux run identity refused: {exc}. " + _pending_visibility(key, commit.sha, token))
                return False
            if found is not None:
                runs[key] = found
                logs[key].write(f"Verified exact GitHub run {found[0]}: {found[1]}")
                emit("link", key, found[1])
                emit("status", key, "Queued")
                return True
            _wait(min(4.0, max(0.0, deadline - clock())), cancelled, sleep)
        if interrupted or cancelled():
            # The normal process owner is stopped; query the exact identity through
            # its cancellation-capable runner before deciding whether a run is known.
            try:
                found = cli.recover_run(key, commit.sha, token, after_stop=True)
            except (RemoteBuildError, RemoteCancelled, ValueError, TypeError, KeyError, AttributeError) as exc:
                logs[key].write(f"Stopped-run identity refused/unavailable: {exc}")
                found = None
            pending.remove(key)
            if found is not None:
                logs[key].write(f"Verified exact stopped GitHub run {found[0]}: {found[1]}")
                emit("link", key, found[1])
                stopped = cli.cancel(found[0])
                finish(key, 130, "Aborted by operator; GitHub run cancelled" if stopped else
                       f"Aborted locally, but cancelling the verified GitHub run failed: {found[1]}",
                       aborted=True, url=found[1])
            else:
                finish(key, 130, "Aborted by operator; accepted run not uniquely visible to cancel. " +
                       _pending_visibility(key, commit.sha, token), aborted=True)
            return False
        pending.remove(key)
        logs[key].write(f"Run lookup: {attempts} exact lookups over {clock() - started:.0f} s listed no run of this "
                        "request")
        finish(key, 1, _pending_visibility(key, commit.sha, token))
        return False

    dispatched_at = datetime.now(timezone.utc) - timedelta(seconds=30)
    startup_diagnostics: set[tuple[str, str]] = set()

    def note_startup_failure(key: str, url: str) -> None:
        identity = (key, url)
        if identity not in startup_diagnostics:
            startup_diagnostics.add(identity)
            logs[key].write(f"Unattributed startup failure for this workflow/commit: {url}; "
                            "no request token, so continuing this request's visibility lookup")

    def discover_windows(key: str) -> bool:
        """Acknowledge one accepted request before another; never wait for its build."""
        started = clock()
        logs[key].write("Admission: waiting for this request's run visibility before the next dispatch")
        emit("status", key, "Waiting for GitHub run visibility")
        while not cancelled() and clock() < visibility_deadline:
            lookup_existing(key)
            if key in runs:
                logs[key].write(f"Admission acknowledged after {clock() - started:.3f}s; next request may start")
                return True
            if cancelled():
                break
            try:
                refused = cli.startup_failure(dispatched_at, commit.sha, workflow=workflow(key),
                                              timeout=max(0.0, visibility_deadline - clock()))
            except (RemoteBuildError, RemoteCancelled, ValueError):
                refused = None
            if refused:
                note_startup_failure(key, refused)
            _wait(min(4.0, max(0.0, visibility_deadline - clock())), cancelled, sleep)
        if not cancelled():
            pending.remove(key)
            finish(key, 1, _pending_visibility(key, commit.sha, token))
        return False

    dispatch_keys = keys if recover else (
        *(key for key in keys if ALL_TARGETS[key].platform != "linux-x86_64"),
        *(key for key in keys if ALL_TARGETS[key].platform == "linux-x86_64"))
    for key in dispatch_keys:
        if cancelled():
            finish(key, 130, "Aborted by operator before recovery" if recover else "Aborted by operator before dispatch",
                   aborted=True)
            continue
        if admission_blocked:
            finish(key, 1, admission_blocked)
            continue
        if recover:
            emit("status", key, "Recovering existing run (no dispatch)")
            try:
                found = cli.recover_run(key, commit.sha, token, recovery_run_id)
            except (RemoteBuildError, RemoteCancelled) as exc:
                finish(key, 1, f"Recovery refused: {exc}", aborted=isinstance(exc, RemoteCancelled))
                continue
            if found is None:
                finish(key, 1, _pending_visibility(key, commit.sha, token))
                continue
            runs[key] = found
            pending.append(key)
            logs[key].write(f"Recovered verified GitHub run {found[0]}: {found[1]}")
            emit("link", key, found[1])
            continue
        if ALL_TARGETS[key].module and not current.matches_local_head:
            # A module is built for the work it is tested with: never the pushed tip in place of a local commit.
            finish(key, 1, f"Local HEAD {current.local_head[:8]} is not origin/{current.branch} ({current.short}): "
                           "push it first; GitHub builds only pushed commits")
            continue
        emit("status", key, "Dispatching")
        linux = ALL_TARGETS[key].platform == "linux-x86_64"
        if linux:
            logs[key].write("Request identity: " + json.dumps({
                "target": key, "commit": commit.sha, "token": token, "source": ALL_TARGETS[key].source,
                "workflow": f".github/workflows/{workflow(key)}", "event": "workflow_dispatch"}, sort_keys=True))
        dispatch_interrupted = False
        try:
            returned = cli.dispatch(key, commit.branch, commit.sha, token)
            logs[key].write(f"Dispatched {workflow(key)} on {commit.branch} for {commit.sha} ({version})")
            pending.append(key)
            if returned:
                try:
                    runs[key] = cli.dispatched_run(key, commit.sha, token, returned)
                except (RemoteBuildError, RemoteCancelled, ValueError, TypeError, KeyError, AttributeError) as exc:
                    logs[key].write(f"GitHub returned run {returned} at dispatch, but it was refused: {exc}; "
                                    "finding the run by its title instead")
                else:
                    logs[key].write(f"Verified GitHub run {returned}, returned at dispatch: {runs[key][1]}")
                    emit("link", key, runs[key][1])
                    emit("status", key, "Queued")
        except (RemoteBuildError, RemoteCancelled) as exc:
            # No CLI error proves a predispatch rejection: GitHub may have accepted
            # the request before its response failed. Discover it; never redispatch.
            logs[key].write(f"Dispatch outcome uncertain: {exc}")
            pending.append(key)
            dispatch_interrupted = isinstance(exc, RemoteCancelled)
        if key in runs:
            continue
        if linux:
            if not discover_linux(key, interrupted=dispatch_interrupted):
                admission_blocked = ("Not dispatched: the preceding Linux native request has no verified unique run. "
                                     + _pending_visibility(key, commit.sha, token))
        elif key in pending and not discover_windows(key):
            admission_blocked = (f"Not dispatched: preceding {key} request remains unacknowledged. "
                                 + _pending_visibility(key, commit.sha, token))

    deadline = clock() + appear_seconds if visibility_deadline is None else visibility_deadline
    while pending and len(runs) < len(pending) and not cancelled() and clock() < deadline:
        for key in pending:
            if key in runs:
                continue
            lookup_existing(key)
        if len(runs) < len(pending):
            for name in dict.fromkeys(workflow(key) for key in pending if key not in runs):
                try:
                    if visibility_deadline is None:
                        refused = cli.startup_failure(dispatched_at, commit.sha, workflow=name)
                    else:
                        remaining = visibility_deadline - clock()
                        if remaining <= 0:
                            break
                        refused = cli.startup_failure(dispatched_at, commit.sha, workflow=name, timeout=remaining)
                except (RemoteBuildError, RemoteCancelled, ValueError):
                    refused = None
                if refused:
                    for key in [key for key in pending if key not in runs and workflow(key) == name]:
                        note_startup_failure(key, refused)
            _wait(4.0 if visibility_deadline is None else
                  min(4.0, max(0.0, visibility_deadline - clock())), cancelled, sleep)
    for key in [key for key in pending if key not in runs]:
        if cancelled():
            found = cli.find_run(f"{key}-{token}", after_stop=True, workflow=workflow(key))
            if found is not None:
                runs[key] = found          # cancelled on GitHub below, with the runs already being followed
                continue
            pending.remove(key)
            finish(key, 130, "Aborted by operator; its run was not found to cancel (check the Actions tab)",
                   aborted=True)
        else:
            pending.remove(key)
            finish(key, 1, _pending_visibility(key, commit.sha, token))

    if on_admitted is not None and not admission_blocked and not cancelled():
        on_admitted()
    if between is not None and pending and not cancelled():
        between()

    while pending and not cancelled():
        for key in list(pending):
            run_id, url = runs[key]
            try:
                state = cli.run_state(run_id)
            except RemoteCancelled:
                break
            except RemoteBuildError as exc:
                logs[key].write(f"Status check failed (will retry): {exc}")
                continue
            if not state.completed:
                emit("status", key, _status_text(state))
                continue
            pending.remove(key)
            logs[key].write(f"Run {run_id} completed: {state.conclusion}")
            if state.conclusion != "success":
                failure = cli.failed_log(run_id)
                if failure:
                    logs[key].write("Failed steps (tail):\n" + failure)
                finish(key, 1, f"GitHub run {state.conclusion or 'failed'}: {url}", url=url)
                continue
            _retrieve(repo_root, cli, key, run_id, url, commit, version, token, log_dir, release_dir,
                      logs[key], emit, finish)
        if pending and not cancelled():
            _wait(poll_seconds, cancelled, sleep)

    for key in list(pending):
        run_id, url = runs[key]
        cancelled_there = cli.cancel(run_id)
        logs[key].write(f"Operator stop: GitHub run {run_id} {'cancelled' if cancelled_there else 'cancel FAILED'}")
        finish(key, 130, "Aborted by operator; GitHub run cancelled" if cancelled_there
               else f"Aborted locally, but cancelling the GitHub run failed: {url}", aborted=True, url=url)
    return results


def _pending_visibility(key: str, sha: str, token: str) -> str:
    # 20 Dec: GitHub held two accepted runs queued, with no jobs and the bare workflow name as their title (the run-name
    # fills in only when GitHub processes a run), for 5 to 10 minutes; re-dispatching one duplicated its build.
    return ("Run visibility pending: not yet discoverable; this does not prove dispatch failed. GitHub's queue can "
            "hold an accepted run for 5 to 10 minutes, listed only as the bare workflow name with no jobs. Do not "
            "dispatch a duplicate. Retry recovery later: python tools/github_remote_build.py recover "
            f"--target {key} --commit {sha} --token {token}; dispatch again only if no run of this commit has started "
            "after about 30 minutes")


def _status_text(state: RunState) -> str:
    if state.status in ("queued", "waiting", "requested", "pending"):
        return "Queued"
    return "Building" if not state.step else f"Building · {state.step}"[:40]


def _wait(seconds: float, cancelled: Callable[[], bool], sleep: Callable[[float], None]) -> None:
    remaining = seconds
    while remaining > 0 and not cancelled():
        step = min(0.5, remaining)
        sleep(step)
        remaining -= step


def _retrieve(repo_root, cli, key, run_id, url, commit, version, token, log_dir, release_dir, log, emit, finish) -> None:
    target = ALL_TARGETS[key]
    staging = repo_root / STAGING_DIR / token / key
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        emit("status", key, "Downloading")
        cli.download(run_id, target.artifact, staging)
        log.write(f"Downloaded {target.artifact} to staging {staging}")
        emit("status", key, "Validating")
        native = target if target.module and not target.audio else MODULE_TARGETS.get(target.native)
        qt_version = qt_version_at_commit(repo_root, commit.sha) if native else None
        shaders = shaders_at_commit(repo_root, commit.sha, native.source) if native else None
        run_checks = {}
        if target.platform == "linux-x86_64" or target.audio:
            # These targets are new: never publish through the older substring discovery contract.
            cli.recover_run(key, commit.sha, token, run_id)
            identity = json.loads(cli._call("api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}") or "{}")
            if identity.get("id") != run_id or type(identity.get("run_attempt")) is not int:
                raise RemoteBuildError("the Actions run's attempt identity is missing")
            run_checks = {"expected_run_id": str(run_id), "expected_run_attempt": str(identity["run_attempt"]),
                          **({"audio_contract": audio_contract_at_commit(repo_root, commit.sha)} if target.audio
                             else {"linux_contract": linux_contract_at_commit(repo_root, commit.sha)})}
        manifest = validate_staging(staging, key, commit=commit.sha, version=version, token=token,
                                    qt_version=qt_version, shaders=shaders, **run_checks)
        log.write(f"Validated {len(manifest['files'])} files against the manifest (commit {commit.sha}, {version})")
        if target.native:
            _carried, sounds = read_identity(staging / "release" / CARRIED_SOUND.folder, "audio_module", commit.sha)
            log.write(f"Its module for the app's sounds was built by run {sounds['native_run_id']} from {sounds['native_commit']}")
        if target.module:
            # A module keeps its validated manifest beside it: what it was built from and against (Qt, MSVC).
            for directory in target.payload_dirs:
                shutil.copy2(staging / MANIFEST_NAME, staging / "release" / directory / MANIFEST_NAME)
            if target.audio:
                log.write(f"Built from {manifest['native_source']}: ABI {manifest['native_abi']}, "
                          f"{manifest['compiler']['id']} {manifest['compiler']['version']}")
            elif target.platform == "linux-x86_64":
                log.write(f"Built from {manifest['native_source']} against Qt {manifest['qt_version']}, PySide6 "
                          f"{manifest['pyside6_version']}, {manifest['compiler']['id']} {manifest['compiler']['version']}")
            else:
                log.write(f"Built from {manifest['native_source']} against Qt {manifest['qt_version']}, PySide6 "
                          f"{manifest['pyside6_version']}, MSVC {manifest['msvc_version']}")
        emit("status", key, "Publishing")
        published = publish_payload(staging, release_dir, key)
        for relative in manifest["files"]:
            if relative.startswith(REPORTS_PREFIX):
                shutil.copy2(staging / relative, log_dir / Path(relative).name)
        log.write("Published " + ", ".join(str(path) for path in published))
    except RemoteCancelled:
        finish(key, 130, "Aborted by operator during retrieval; the previous payload was kept", aborted=True, url=url)
        return
    except (RemoteBuildError, OSError) as exc:
        finish(key, 1, f"Retrieval failed, previous payload kept: {exc}", url=url)
        return
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        try:
            staging.parent.rmdir()
        except OSError:
            pass
    finish(key, 0, f"Completed on GitHub · {commit.short} · {version}", url=url)


# ------------------------------------------------------------------------------------------------------- CLI


def _manifest_command(args: argparse.Namespace) -> int:
    manifest = build_manifest(
        REPO_ROOT, args.target, args.commit, args.token, run_id=args.run_id, run_attempt=args.run_attempt,
    )
    Path(args.out).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[REMOTE-BUILD] Manifest: {len(manifest['files'])} files, {manifest['target']} {manifest['version']} "
          f"@ {manifest['commit']}")
    return 0


def _run_command(args: argparse.Namespace) -> int:
    recovering = args.command == "recover"
    if recovering and (not _SHA.fullmatch(args.commit) or not RUN_TOKEN.fullmatch(args.token)):
        raise RemoteBuildError("Recovery requires a full lowercase commit SHA and the original valid run token")
    cli = GitHubCli()
    if not cli.signed_in():
        print("[REMOTE-BUILD] GitHub CLI is not signed in: run `gh auth login`", file=sys.stderr)
        return 2
    if recovering:
        commit = PushedCommit("", args.commit, "explicit recovery", _git(REPO_ROOT, "rev-parse", "HEAD").strip())
        token = args.token
        keys = (args.target,)
        print(f"[REMOTE-BUILD] Recovering {args.target} @ {commit.sha}, token {token}; no workflow dispatch")
    else:
        problem = cli.actions_policy_problem()
        if problem:
            print(f"[REMOTE-BUILD] GitHub would refuse to start the workflow: {problem}", file=sys.stderr)
            return 2
        commit = resolve_pushed_commit(REPO_ROOT, args.branch)
        if not commit.matches_local_head:
            print(f"[REMOTE-BUILD] Note: local HEAD {commit.local_head[:8]} is not what GitHub builds.")
        print(f"[REMOTE-BUILD] Building {commit.describe()}")
        token = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        keys = tuple(dict.fromkeys(args.target))

    last: dict[str, str] = {}

    def emit(kind: str, key: str, payload: object) -> None:
        if kind == "done":
            print(f"[REMOTE-BUILD] {key}: {payload.detail}  (log {payload.log_path})", flush=True)
        elif last.get(key) != str(payload):
            last[key] = str(payload)
            print(f"[REMOTE-BUILD] {key}: {payload}", flush=True)

    stop = {"requested": False}

    def interrupted(*_args: object) -> None:
        # Ctrl+C stops following and cancels the runs on GitHub (the loop sees it within half a second).
        stop["requested"] = True
        print("[REMOTE-BUILD] Stop requested: cancelling the GitHub runs...", file=sys.stderr)

    signal.signal(signal.SIGINT, interrupted)
    evidence_dir = build_evidence_dir(REPO_ROOT)
    if not recovering:
        clear_batch_receipts(evidence_dir, keys)    # a recovery appends to its own earlier log
    evidence_dir.mkdir(parents=True, exist_ok=True)
    results = run_remote_builds(
        REPO_ROOT, cli, keys, commit, token,
        log_dir=evidence_dir, release_dir=REPO_ROOT / "release",
        cancelled=lambda: stop["requested"], emit=emit,
        **({"recover": True, "recovery_run_id": args.run_id} if recovering else {}),
    )
    return 0 if results and all(result.ok for result in results.values()) else 1


def _stage_native_command(args: argparse.Namespace) -> int:
    placed = stage_native_module(REPO_ROOT, Path(args.build_dir).resolve(), args.target)
    print(f"[REMOTE-BUILD] Staged {len(placed)} files into release/{MODULE_TARGETS[args.target].payload_dirs[0]}")
    return 0


def _place_native_command(args: argparse.Namespace) -> int:
    placed = place_native_module(REPO_ROOT, Path(args.artifact_dir).resolve(), args.commit, args.token)
    print(f"[REMOTE-BUILD] Placed the validated native core ({len(placed)} files) in "
          f"release/{CARRIED_NATIVE.payload_dirs[0]}")
    return 0


def _tell(output: str, values: dict[str, str]) -> None:
    """For the workflow's next steps (``$GITHUB_OUTPUT``)."""
    if output:
        with Path(output).open("a", encoding="utf-8", newline="\n") as stream:
            stream.writelines(f"{name}={value}\n" for name, value in values.items())


def _fetch_build_command(args: argparse.Namespace) -> int:
    fetched = fetch_build(GitHubCli(), args.target, args.run_id, Path(args.to).resolve(), Path(args.receipt).resolve())
    _tell(args.output, {"attempt": fetched["attempt"]})
    return 0


def _find_build_command(args: argparse.Namespace) -> int:
    compiler = _read_report(Path(args.compiler))
    found = find_build(REPO_ROOT, GitHubCli(), args.target, args.commit, compiler, EARLIER_DIR / args.target) or {}
    _tell(args.output, {"run_id": found.get("native_run_id", ""), "digest": found.get("digest", "")})
    return 0


def _place_sound_command(args: argparse.Namespace) -> int:
    folder = EARLIER_DIR / args.target
    fetch_build(GitHubCli(), args.target, args.run_id, folder / "module", folder / "run.json", digest=args.digest)
    placed = place_app_sound(REPO_ROOT, folder / "module", args.commit, args.run_id, folder / "run.json", args.target,
                             os.environ.get("GITHUB_RUN_ID", ""))
    print(f"[REMOTE-BUILD] Placed the validated module for the app's own sounds ({len(placed)} files) in {placed[0].parent}")
    return 0


def _native_target_command(args: argparse.Namespace) -> int:
    print(module_target_for_source(args.source, args.platform).key)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    manifest = sub.add_parser("manifest", help="(workflow step) record what the runner built")
    manifest.add_argument("--target", choices=sorted(ALL_TARGETS), required=True)
    manifest.add_argument("--commit", required=True)
    manifest.add_argument("--token", required=True)
    manifest.add_argument("--run-id", default="")
    manifest.add_argument("--run-attempt", default="")
    manifest.add_argument("--out", required=True)
    stage = sub.add_parser("stage-native", help="(workflow step) place a compiled module under release/")
    stage.add_argument("--target", choices=sorted(MODULE_TARGETS), default=DEFAULT_NATIVE_TARGET)
    stage.add_argument("--build-dir", required=True)
    place = sub.add_parser("place-native", help="(product workflow step) validate this run's native core and "
                                                "place it in release/")
    place.add_argument("--artifact-dir", required=True)
    place.add_argument("--commit", required=True)
    place.add_argument("--token", required=True)
    find = sub.add_parser("find-build", help="(audio workflow step) name the newest green build with this commit's inputs")
    find.add_argument("--target", choices=sorted(AUDIO_TARGETS), required=True)
    find.add_argument("--commit", required=True)
    find.add_argument("--compiler", required=True, help="what native/audio/build.py --compiler has written")
    find.add_argument("--output", default="")
    fetch = sub.add_parser("fetch-build", help="(Linux product workflow step) fetch the native core of the run it was given")
    fetch.add_argument("--target", choices=sorted(EARLIER), required=True)
    fetch.add_argument("--run-id", required=True)
    fetch.add_argument("--to", required=True)
    fetch.add_argument("--receipt", required=True)
    fetch.add_argument("--output", default="")
    sound = sub.add_parser("place-sound", help="(product workflow step) fetch and admit the audio build of a run and place "
                                                "the products' own module of it in release/")
    sound.add_argument("--target", choices=sorted(AUDIO_TARGETS), required=True)
    sound.add_argument("--commit", required=True)
    sound.add_argument("--run-id", required=True)
    sound.add_argument("--digest", required=True)
    native_target = sub.add_parser("native-target", help="(workflow step) print the module target a source builds")
    native_target.add_argument("--source", required=True)
    native_target.add_argument("--platform", choices=("windows-x86_64", "linux-x86_64"), default="windows-x86_64")
    run = sub.add_parser("run", help="build products on GitHub and publish them into release/")
    run.add_argument("--target", choices=sorted(ALL_TARGETS), action="append", required=True)
    run.add_argument("--branch", default=None)
    recover = sub.add_parser("recover", help="recover an existing exact build run; never dispatch another")
    recover.add_argument("--target", choices=sorted(ALL_TARGETS), required=True)
    recover.add_argument("--commit", required=True, help="the original full commit SHA (not today's branch tip)")
    recover.add_argument("--token", required=True, help="the original run token from the dispatch log")
    recover.add_argument("--run-id", type=int, default=None, help="optional known run, accepted only after identity checks")
    args = parser.parse_args(argv)
    commands = {"manifest": _manifest_command, "stage-native": _stage_native_command,
                "native-target": _native_target_command, "place-native": _place_native_command,
                "place-sound": _place_sound_command, "find-build": _find_build_command, "fetch-build": _fetch_build_command,
                "run": _run_command, "recover": _run_command}
    try:
        return commands[args.command](args)
    except RemoteBuildError as exc:
        print(f"[REMOTE-BUILD] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
