"""Fetch the pinned SDK the native module compiles against: PySide6's Qt (qtbase + qtdeclarative) and
Vulkan-Headers, each checked against its sha256 before anything is extracted.

The one owner of the SDK pins (decision D11: the Qt is PySide6's exact Qt, upgraded only between stages through this
script). ``.github/workflows/native-module.yml`` runs it on GitHub's Windows runner before compiling; the lead may run
it locally only to *download* (builds happen only through GitHub workflows, operator 12 Nov 2026).

The Qt version is one value: the ``PySide6==x.y.z`` pin in ``requirements.txt`` (``pinned_qt_version``). The
workflow reads it from here (``--print-qt-version``), ``native/spike_p1/CMakeLists.txt`` reads the same pin for its
guard, and the build manifest is checked against it. Each Qt version's archive names, sizes and sha256 values, and
the selected Vulkan-Headers release, are one entry in the target's SDK table; a pin with no entry is refused. A Qt
upgrade (the lead's, between stages) is: add the version's entry, change the PySide6 pins in ``requirements.txt``.
The selected Vulkan-Headers 1.4.341 match the loader version recorded on the P1 reference machine on 7 Nov 2026
(``native/spike_p1/README.md``, toolchain section); this does not establish Qt's own build headers.

Layout under ``--prefix`` (the one ``native/spike_p1/build.cmd`` reads; no version in any path):

    qt/                      Qt prefix (qtbase; qtdeclarative extracts into the same prefix)
    vulkan_headers/include   the Vulkan-Headers release's include/ (its top folder stripped)
    native_sdk.json          stamp: the pins this prefix was fetched for

Fail closed: every archive is downloaded and verified (size where pinned, the pinned sha256 where pinned, and the
sha256 Qt publishes beside each archive) before any is extracted; one mismatch extracts nothing and exits non-zero.
A prefix whose stamp matches the current pins and whose layout is whole is left as it is (the workflow's cache).

Standard library only (py7zr for the Qt ``.7z`` archives, imported when one is extracted), so it runs from the tool
venv with ``python -I``:

    python -I tools/native_sdk_fetch.py --prefix D:/Temp/Scratch/SRPSS/native_spike
    python tools/native_sdk_fetch.py --print-qt-version
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = REPO_ROOT / "requirements.txt"

QT_DIR = "qt"
VULKAN_DIR = "vulkan_headers"
UPSCALERS_DIR = "upscalers"
# Relative to the prefix, with the separators build.cmd uses.
VULKAN_INCLUDE_RELATIVE = f"{VULKAN_DIR}\\include"
STAMP_NAME = "native_sdk.json"
DOWNLOADS_DIR = "downloads"
STAMP_SCHEMA = 1
USER_AGENT = "srpss-native-sdk-fetch/1"
ATTEMPTS = 3

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
# ``PySide6==6.11.2`` (a PySide6 build release ``6.11.2.1`` ships the same Qt 6.11.2).
_PYSIDE6_PIN = re.compile(r"^PySide6==(\d+\.\d+\.\d+)(?:\.\d+)?\s*(?:#.*)?$", re.MULTILINE)


class SdkFetchError(RuntimeError):
    """A download, checksum or layout check failed; nothing unverified was extracted."""


def qt_version_from_requirements(text: str) -> str:
    """The Qt version a ``requirements.txt`` text pins: its ``PySide6==x.y.z``."""
    match = _PYSIDE6_PIN.search(text)
    if match is None:
        raise SdkFetchError("requirements.txt pins no PySide6==x.y.z (the Qt the native module is built against)")
    return match.group(1)


def pinned_qt_version(requirements: Path = REQUIREMENTS) -> str:
    """The one Qt version: PySide6's, as ``requirements`` pins it."""
    try:
        return qt_version_from_requirements(Path(requirements).read_text(encoding="utf-8"))
    except OSError as exc:
        raise SdkFetchError(f"cannot read {requirements}: {exc}") from exc


@dataclass(frozen=True)
class VulkanHeaders:
    """One Vulkan-Headers release (GitHub's tag zip): what it must hash to."""

    sha256: str
    size: int


VULKAN_HEADERS: dict[str, VulkanHeaders] = {
    # Recorded in native/spike_p1/README.md when the P1 spike fetched it (7 Nov 2026).
    "1.4.341": VulkanHeaders("c3b074a30b5bce4cf32a41d234fa559ff458513b7314d69cd0b336a01b53bb78", 3_092_442),
}


@dataclass(frozen=True)
class QtSdk:
    """One target and Qt version's archives in Qt's online repository (where they are and what they must hash to;
    ``None``: only Qt's published ``.sha256`` is checked) and the selected Vulkan-Headers release. Version 1.4.341
    matches the historical P1 reference machine loader, not a verified Qt build-header version
    (``native/spike_p1/README.md``, toolchain section)."""

    repository: str
    stamp: str
    tail: str
    vulkan_headers: str
    qtbase_sha256: str | None = None
    qtbase_size: int | None = None
    qtdeclarative_sha256: str | None = None
    qtdeclarative_size: int | None = None


_QT_ONLINE = "https://download.qt.io/online/qtsdkrepository/windows_x86/desktop"
_QT_TAIL_WIN11_MSVC2022 = "-Windows-Windows_11_24H2-MSVC2022-Windows-Windows_11_24H2-X86_64.7z"

# aqtinstall 3.3.0 cannot read this repository layout, so the archives are named here. Older entries stay as history.
QT_SDKS: dict[str, QtSdk] = {
    # Recorded in native/spike_p1/README.md when the P1 spike fetched them (7 Nov 2026).
    "6.11.2": QtSdk(
        f"{_QT_ONLINE}/qt6_6112/qt6_6112_msvc2022_64/qt.qt6.6112.win64_msvc2022_64",
        "6.11.2-0-202608131017", _QT_TAIL_WIN11_MSVC2022, "1.4.341",
        qtbase_sha256="fd984b7264361b4dd3fd2a417702ca1258e4086268f2ee6a69b9a393d9c3f6bb",
        qtbase_size=39_618_573,
        qtdeclarative_size=172_484_222,
    ),
    # Read from the repository on 12 Nov 2026: each archive's published .sha256 and its mirror page (size, SHA-256)
    # agree. Archives dated 29 Sep 2026.
    "6.12.0": QtSdk(
        f"{_QT_ONLINE}/qt6_6120/qt6_6120_msvc2022_64/qt.qt6.6120.win64_msvc2022_64",
        "6.12.0-0-202609280346", _QT_TAIL_WIN11_MSVC2022, "1.4.341",
        qtbase_sha256="219d1b86def3be418e31d704572bc4acc91b2ec373c65595c9fb12b42bf098dc",
        qtbase_size=40_184_745,
        qtdeclarative_sha256="258146e9972fadbc1162cda31c7d7ed7e627f5022b2a848f2edb84d9c2ce27db",
        qtdeclarative_size=199_517_162,
    ),
    # Qt's MSVC repository .sha256 and mirror metadata checked on 23 Nov 2026.
    "6.12.1": QtSdk(
        f"{_QT_ONLINE}/qt6_6121/qt6_6121_msvc2022_64/qt.qt6.6121.win64_msvc2022_64",
        "6.12.1-0-202611180427", _QT_TAIL_WIN11_MSVC2022, "1.4.341",
        qtbase_sha256="7e96dac9569f350c4e328be9f4a53ed18175ebfeec3e997cdd16832582ceb71e",
        qtbase_size=40_457_937,
        qtdeclarative_sha256="00e0c3b59893fdb19379a50d695a795ba0264c5038c99b6f291f5b42752ebbe1",
        qtdeclarative_size=199_640_564,
    ),
}


WINDOWS_TARGET = "windows-x86_64"
LINUX_TARGET = "linux-x86_64"
TARGETS = (WINDOWS_TARGET, LINUX_TARGET)
LINUX_QT_SDKS = {
    "6.12.1": QtSdk(
        "https://download.qt.io/online/qtsdkrepository/linux_x64/desktop/qt6_6121/qt6_6121/qt.qt6.6121.linux_gcc_64",
        "6.12.1-0-202611180427", "-Linux-RHEL_9_6-GCC-Linux-RHEL_9_6-X86_64.7z", "1.4.341",
        qtbase_sha256="4d788ab11c38af56f0d6fead23cf6e133e5fb9c8c31ffe41bfc1df2a21c1dc39",
        qtbase_size=23_837_142,
        qtdeclarative_sha256="f1099a9debf5c610ea4d59504dda85b62536febc62e68f47e47cb65c870f08d5",
        qtdeclarative_size=153_992_494,
    ),
}


@dataclass(frozen=True)
class SdkArchive:
    """One pinned download. ``sha256`` and ``size`` are pinned in this file where known; ``published_sha256_url``
    is the checksum the vendor publishes beside the archive. At least one hash source is always required."""

    name: str
    url: str
    filename: str
    kind: str                       # "7z" or "zip"
    destination: str                # below the prefix
    sha256: str | None = None
    size: int | None = None
    published_sha256_url: str | None = None
    member_filter: str | None = None  # zip only: extract the members whose path contains this
    strip_top: bool = False           # zip only: drop the archive's top folder (a versioned name)


def vulkan_headers_archive(version: str) -> SdkArchive:
    pin = VULKAN_HEADERS.get(version)
    if pin is None:
        raise SdkFetchError(f"no Vulkan-Headers {version} is pinned in VULKAN_HEADERS ({Path(__file__).name})")
    return SdkArchive(
        "vulkan_headers", f"https://codeload.github.com/KhronosGroup/Vulkan-Headers/zip/refs/tags/v{version}",
        "vulkan_headers.zip", "zip", VULKAN_DIR, sha256=pin.sha256, size=pin.size, member_filter="/include/",
        strip_top=True,
    )


def sdk_for(qt_version: str, *, target: str = WINDOWS_TARGET) -> QtSdk:
    if target not in TARGETS:
        raise SdkFetchError(f"unsupported SDK target {target!r}")
    table = QT_SDKS if target == WINDOWS_TARGET else LINUX_QT_SDKS
    sdk = table.get(qt_version)
    if sdk is None:
        raise SdkFetchError(f"no SDK is pinned for Qt {qt_version}: add its archives to QT_SDKS in {Path(__file__).name}"
                            f" (pinned: {', '.join(sorted(table))}; target: {target})")
    return sdk


def archives_for(qt_version: str, *, target: str = WINDOWS_TARGET) -> tuple[SdkArchive, ...]:
    """Every download for ``qt_version``: its two Qt archives and its Vulkan-Headers for the selected target."""
    sdk = sdk_for(qt_version, target=target)

    def qt_archive(module: str, sha256: str | None, size: int | None) -> SdkArchive:
        url = f"{sdk.repository}/{sdk.stamp}{module}{sdk.tail}"
        return SdkArchive(module, url, f"{module}.7z", "7z", QT_DIR, sha256=sha256, size=size,
                          published_sha256_url=f"{url}.sha256")

    return (
        qt_archive("qtbase", sdk.qtbase_sha256, sdk.qtbase_size),
        qt_archive("qtdeclarative", sdk.qtdeclarative_sha256, sdk.qtdeclarative_size),
        vulkan_headers_archive(sdk.vulkan_headers),
    )


@dataclass(frozen=True)
class SdkLayout:
    prefix: str
    qt_prefix: str
    vulkan_include: str
    qt_version: str
    fetched: bool                   # False: the prefix already held this exact SDK


Transport = Callable[[str, Path], None]          # (url, destination file)
Extractor = Callable[[Path, Path], None]         # (archive, destination directory)
Log = Callable[[str], None]


def urllib_transport(url: str, destination: Path) -> None:
    """Stream ``url`` to ``destination`` (redirects followed; the mirror is irrelevant, the hash decides)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, destination.open("wb") as handle:
        shutil.copyfileobj(response, handle, length=1024 * 1024)


def _safe_member(name: str) -> bool:
    path = PurePosixPath(name.replace("\\", "/"))
    return bool(name) and not path.is_absolute() and ".." not in path.parts and ":" not in name


def py7zr_extract(archive: Path, destination: Path) -> None:
    import py7zr  # the tool venv's; only needed when a Qt archive is extracted

    with py7zr.SevenZipFile(archive, mode="r") as seven:
        unsafe = [name for name in seven.getnames() if not _safe_member(name)]
        if unsafe:
            raise SdkFetchError(f"{archive.name} names paths outside its prefix: {unsafe[:3]}")
        seven.extractall(path=destination)


def _extract_zip(archive: Path, destination: Path, member_filter: str | None, strip_top: bool = False) -> None:
    with zipfile.ZipFile(archive) as bundle:
        names = [name for name in bundle.namelist() if member_filter is None or member_filter in name]
        unsafe = [name for name in names if not _safe_member(name)]
        if unsafe:
            raise SdkFetchError(f"{archive.name} names paths outside its prefix: {unsafe[:3]}")
        if not names:
            raise SdkFetchError(f"{archive.name} holds no member matching {member_filter!r}")
        if not strip_top:
            bundle.extractall(destination, names)
            return
        for name in names:
            relative = PurePosixPath(name.replace("\\", "/")).parts[1:]
            if not relative or name.endswith("/"):
                continue
            target = destination.joinpath(*relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(name) as source, target.open("wb") as handle:
                shutil.copyfileobj(source, handle)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_published_sha256(text: str) -> str:
    """The first token of a ``.sha256`` file (``<hash>  <filename>`` or the bare hash), lower-cased."""
    token = (text.split() or [""])[0].strip().lower()
    if not _SHA256.match(token):
        raise SdkFetchError(f"the published checksum is not a sha256: {text[:80]!r}")
    return token


def pins_fingerprint(archives: Sequence[SdkArchive], qt_version: str) -> str:
    """What a stamp must match: every pin (urls, hashes, sizes, layout) and the Qt version."""
    payload = json.dumps({"qt": qt_version, "archives": [asdict(item) for item in archives]}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _download(transport: Transport, url: str, destination: Path, log: Log) -> None:
    last: Exception | None = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            transport(url, destination)
            return
        except OSError as exc:          # URLError, timeouts and connection resets are OSErrors
            last = exc
            destination.unlink(missing_ok=True)
            log(f"[NATIVE-SDK] download failed ({attempt}/{ATTEMPTS}): {url}: {exc}")
            if attempt < ATTEMPTS:
                time.sleep(2.0 * attempt)
    raise SdkFetchError(f"could not download {url}: {last}")


def verify_archive(item: SdkArchive, path: Path, published: str | None) -> str:
    """The archive's sha256 once it matches every source this pin names; otherwise SdkFetchError."""
    if item.sha256 is None and published is None:
        raise SdkFetchError(f"{item.name}: no checksum to verify against (refusing an unverified archive)")
    size = path.stat().st_size
    if item.size is not None and size != item.size:
        raise SdkFetchError(f"{item.name}: {size} bytes, pinned {item.size}")
    actual = sha256_of(path)
    if item.sha256 is not None and actual != item.sha256:
        raise SdkFetchError(f"{item.name}: sha256 {actual}, pinned {item.sha256}")
    if published is not None and actual != published:
        raise SdkFetchError(f"{item.name}: sha256 {actual}, published {published}")
    return actual


def qt_version_in(qt_prefix: Path) -> str | None:
    for name in ("Qt6ConfigVersionImpl.cmake", "Qt6ConfigVersion.cmake"):
        path = qt_prefix / "lib" / "cmake" / "Qt6" / name
        if path.is_file():
            match = re.search(r'set\(PACKAGE_VERSION "([^"]+)"\)', path.read_text(encoding="utf-8", errors="replace"))
            if match:
                return match.group(1)
    return None


def layout_problem(prefix: Path, qt_version: str, *, target: str = WINDOWS_TARGET) -> str | None:
    """Why ``prefix`` does not hold the whole SDK for ``qt_version`` (None: it does)."""
    if target not in TARGETS:
        return f"unsupported SDK target {target!r}"
    qt_prefix = prefix / QT_DIR
    version = qt_version_in(qt_prefix)
    if version is None:
        return f"no Qt CMake package under {qt_prefix}"
    if version != qt_version:
        return f"the Qt under {qt_prefix} is {version}, pinned {qt_version}"
    if not (qt_prefix / "lib" / "cmake" / "Qt6Quick" / "Qt6QuickConfig.cmake").is_file():
        return f"no Qt Quick CMake package under {qt_prefix} (qtdeclarative)"
    if not (prefix / Path(VULKAN_INCLUDE_RELATIVE.replace("\\", "/")) / "vulkan" / "vulkan.h").is_file():
        return f"no vulkan/vulkan.h under {prefix / VULKAN_DIR}"
    if target == LINUX_TARGET:
        for name in ("Core", "Gui", "Qml", "Quick"):
            cmake = qt_prefix / "lib" / "cmake" / f"Qt6{name}" / f"Qt6{name}Config.cmake"
            private_config = qt_prefix / "lib" / "cmake" / f"Qt6{name}Private" / f"Qt6{name}PrivateConfig.cmake"
            private = qt_prefix / "include" / f"Qt{name}" / qt_version / f"Qt{name}" / "private"
            if not cmake.is_file() or not private_config.is_file() or not private.is_dir() or not any(private.glob("*.h")):
                return f"missing Qt {name} CMake package or private headers under {qt_prefix}"
        core = qt_prefix / "lib" / f"libQt6Core.so.{qt_version}"
        try:
            with core.open("rb") as handle:
                if handle.read(4) != b"\x7fELF":
                    return f"Qt Core is not ELF: {core}"
        except OSError:
            return f"missing Qt Core ELF: {core}"
    return None


def _layout(prefix: Path, qt_version: str, fetched: bool) -> SdkLayout:
    return SdkLayout(str(prefix), str(prefix / QT_DIR), str(prefix / Path(VULKAN_INCLUDE_RELATIVE.replace("\\", "/"))),
                     qt_version, fetched)


def _stamp_matches(prefix: Path, fingerprint: str, qt_version: str) -> bool:
    try:
        stamp = json.loads((prefix / STAMP_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (isinstance(stamp, dict) and stamp.get("schema") == STAMP_SCHEMA
            and stamp.get("pins") == fingerprint and stamp.get("qt_version") == qt_version)


def fetch_sdk(
    prefix: Path,
    *,
    qt_version: str | None = None,
    archives: Sequence[SdkArchive] | None = None,
    transport: Transport = urllib_transport,
    extract_7z: Extractor = py7zr_extract,
    log: Log = print,
    keep_downloads: bool = False,
    target: str = WINDOWS_TARGET,
) -> SdkLayout:
    """Make ``prefix`` hold exactly the SDK for ``qt_version`` (default: the pinned one); verify everything before
    extracting anything."""

    qt_version = qt_version or pinned_qt_version()
    if target not in TARGETS:
        raise SdkFetchError(f"unsupported SDK target {target!r}")
    archives = tuple(archives) if archives is not None else archives_for(qt_version, target=target)
    prefix = Path(prefix).resolve()
    stamp_path = prefix / STAMP_NAME
    stamp_readable = True
    if stamp_path.exists():
        try:
            existing_stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
            existing_target = existing_stamp.get("target", WINDOWS_TARGET)
        except (OSError, ValueError, AttributeError) as exc:
            if target != WINDOWS_TARGET:
                raise SdkFetchError(f"cannot determine existing SDK target in {stamp_path}") from exc
            stamp_readable = False
        else:
            if existing_target != target:
                raise SdkFetchError(f"SDK prefix target {existing_target!r} differs from requested {target!r}: {prefix}")
    fingerprint = pins_fingerprint(archives, qt_version)
    if stamp_readable and _stamp_matches(prefix, fingerprint, qt_version) and layout_problem(prefix, qt_version, target=target) is None:
        log(f"[NATIVE-SDK] {prefix} already holds the SDK pinned for Qt {qt_version}")
        return _layout(prefix, qt_version, fetched=False)

    downloads = prefix / DOWNLOADS_DIR
    downloads.mkdir(parents=True, exist_ok=True)
    (prefix / STAMP_NAME).unlink(missing_ok=True)
    verified: dict[str, str] = {}
    try:
        for item in archives:
            archive = downloads / item.filename
            log(f"[NATIVE-SDK] {item.name}: {item.url}")
            _download(transport, item.url, archive, log)
            published = None
            if item.published_sha256_url:
                checksum = downloads / f"{item.filename}.sha256"
                _download(transport, item.published_sha256_url, checksum, log)
                published = parse_published_sha256(checksum.read_text(encoding="utf-8", errors="replace"))
            try:
                verified[item.name] = verify_archive(item, archive, published)
            except SdkFetchError:
                archive.unlink(missing_ok=True)
                raise
            log(f"[NATIVE-SDK] {item.name}: verified sha256 {verified[item.name]}")

        for item in archives:           # only once every archive is verified
            destination = prefix / item.destination
            destination.mkdir(parents=True, exist_ok=True)
            archive = downloads / item.filename
            if item.kind == "7z":
                extract_7z(archive, destination)
            elif item.kind == "zip":
                _extract_zip(archive, destination, item.member_filter, item.strip_top)
            else:
                raise SdkFetchError(f"{item.name}: unknown archive kind {item.kind!r}")
            log(f"[NATIVE-SDK] {item.name}: extracted into {destination}")
    finally:
        if not keep_downloads:
            shutil.rmtree(downloads, ignore_errors=True)

    problem = layout_problem(prefix, qt_version, target=target)
    if problem is not None:
        raise SdkFetchError(f"the extracted SDK is not whole: {problem}")
    stamp = {"schema": STAMP_SCHEMA, "qt_version": qt_version, "pins": fingerprint,
             "archives": {item.name: item.url for item in archives}, "sha256": verified}
    if target != WINDOWS_TARGET:
        stamp["target"] = target
    (prefix / STAMP_NAME).write_text(json.dumps(stamp, indent=2) + "\n", encoding="utf-8")
    return _layout(prefix, qt_version, fetched=True)


@dataclass(frozen=True)
class UpscalerFile:
    """One file of an upscaler SDK (19 Dec: NVIDIA DLSS tag v310.9.16 and AMD FSR SDK tag v2.4.0, their newest;
    Docs/Guides/Upscalers_DLSS_FSR.md), fetched raw at its tag into ``upscalers/<destination>`` and checked against
    its pinned sha256 and size, hashed from the raw file itself (a clone's line endings may differ). DLSS is NVIDIA's
    proprietary SDK: it is fetched at build time and never committed."""

    destination: str
    url: str
    sha256: str
    size: int


_UPSCALERS_COMMON = (
    UpscalerFile("dlss/include/nvsdk_ngx.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx.h",
                 "dc38e7467cf415379c9d12ae1b6e4a494c453ed92720fb53e92aecb523e7b848", 40289),
    UpscalerFile("dlss/include/nvsdk_ngx_defs.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_defs.h",
                 "ea23f33497cd274860d1c25a97644fce807dcb0037c594547203343103fad03e", 44313),
    UpscalerFile("dlss/include/nvsdk_ngx_defs_dlssd.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_defs_dlssd.h",
                 "2e97fe1595b1334f71b51724f2cb67496e8c296a7a2eec5606da53055882e716", 14693),
    UpscalerFile("dlss/include/nvsdk_ngx_defs_dlssg.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_defs_dlssg.h",
                 "c29765ab9e0125f9d724ae9811cc2abe03738d17486ec8eee80d78a1504549e1", 23208),
    UpscalerFile("dlss/include/nvsdk_ngx_defs_vk.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_defs_vk.h",
                 "0a24d0861ace7d6b9362a67b7f08bea1b33ea123c5ce730b19133de8a891d031", 3196),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers.h",
                 "5bcbadfe7478b802cf6d3aca4dc5ddd7d0889b99726e69c63f9e9bd555f44471", 5317),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_cuda.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_cuda.h",
                 "f2851a76107bdf4fbcb7b261f3c35573c312d8ecb4bc18fb02d9e2cec7705042", 3593),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_d3d.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_d3d.h",
                 "ec75224f36ed6580baaf250fa83620405ad81a1d98c2c436654a0c9cf6a6b8ba", 31976),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssd.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssd.h",
                 "a25fdda925b479dfe869593aeba311ef08793da54e0391f2fe2fe756cbef5532", 732),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssd_cuda.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssd_cuda.h",
                 "7e35cde214d905346a487b9a28c05d35e1c55b480e237fe3de69580a7e332730", 29175),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssd_d3d.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssd_d3d.h",
                 "6df9d02c6f47feee3afc8d12340a9f554a7ddce4ddacb1b6a13a42b26c2c6293", 72668),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssd_vk.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssd_vk.h",
                 "11df8fbda532a97fe867c8ef2b40058b49b7898183710f3468e55b1eedb8f40b", 38337),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssg.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssg.h",
                 "6881d21419c40c78ec948b326902ece09fc112b0223144d51c4905f3fced7a1f", 732),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssg_d3d.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssg_d3d.h",
                 "6335ebcb95de39a361e87fe0257d6ce0723e5d8deaa15db3b35afacf2b3f4220", 17445),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_dlssg_vk.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_dlssg_vk.h",
                 "b371d90b9f4372b9a415e68a0afbdc2f31b7b552e219a9637d848749bc965316", 17077),
    UpscalerFile("dlss/include/nvsdk_ngx_helpers_vk.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_helpers_vk.h",
                 "c192bff72138f12f770db48e12c1d8f712dfc81ea0e8e055ebb27d8dd1b31623", 19720),
    UpscalerFile("dlss/include/nvsdk_ngx_loader.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_loader.h",
                 "abdf5f66a692620538357d29fdf78e3e2a677ee8140b7a638962ecb766585e75", 13252),
    UpscalerFile("dlss/include/nvsdk_ngx_params.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_params.h",
                 "943bc8cc5cdae03b6303016fbad3183636f2335ae27a2d18776798c3b4efabbc", 7744),
    UpscalerFile("dlss/include/nvsdk_ngx_params_dlssd.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_params_dlssd.h",
                 "d41e3ba8f1d72583b55273092c99bf426dc4a0d46de827229e25d5b1325a370e", 1199),
    UpscalerFile("dlss/include/nvsdk_ngx_params_dlssg.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_params_dlssg.h",
                 "c24fa5aa68ffa2808c828b75cfa32843f1606f80a145f84055ac450d7e6c74ad", 6137),
    UpscalerFile("dlss/include/nvsdk_ngx_standalone_common.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_standalone_common.h",
                 "38413c3338b0aea0202c07da95d426bfee7080a42913823fa2d9dd585b087b53", 12985),
    UpscalerFile("dlss/include/nvsdk_ngx_standalone_cuda.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_standalone_cuda.h",
                 "b23436ed5040051ac8e81554c9af080f2463c941435bbc3b82222e5431a09499", 10906),
    UpscalerFile("dlss/include/nvsdk_ngx_vk.h", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/include/nvsdk_ngx_vk.h",
                 "2d364ce7132881eb669e9498fd570d74cba563b1fbebc82c235f8e1ad2dd8b6d", 38382),
    UpscalerFile("dlss/LICENSE.txt", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/LICENSE.txt",
                 "d4216e39ebef5f9b50a6712ebb37beeb5379862a67733a9999c651f21592aaf0", 26620),
)
#: FSR's API headers and licence: the core compiles against them on both targets (Windows loads AMD's signed loader,
#: Linux the library built from the SDK's source below).
_UPSCALERS_FSR_API = (
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api.h",
                 "4d9dcf243ef5efbf03340a02f16b51a22053243a22e8a9a0b3ce91c26982b4bf", 10848),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api_types.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api_types.h",
                 "53f07c113a9ba493f297656e4481b6539aed0afc9f3cc8da682aa477d270c46c", 13637),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/vk/ffx_api_vk.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/vk/ffx_api_vk.h",
                 "09ac1855bc4c2f711243d6982909385072ca3f8d30db44d1a82ee5bd637832ad", 12253),
    # ffxFunctions, the one FFX entry-point table the core fills (GetProcAddress on Windows, dlsym on Linux).
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api_loader.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api_loader.h",
                 "18d1901dbbc881e8131b91c65ad44bb3b4a1de6c31435d5b75236f16727ba80e", 2977),
    UpscalerFile("fsr/Kits/FidelityFX/upscalers/include/ffx_upscale.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/upscalers/include/ffx_upscale.h",
                 "13091e7fe5fd9c82b1fb7c044b9f08f664d9653f599d2ea500738709236fca4d", 19576),
    UpscalerFile("fsr/docs/license.md", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/docs/license.md",
                 "410f9c138e766e846acf2dc93db768198def0293a017d7e3296815b451688dbe", 65681),
)
_UPSCALERS_WINDOWS = (
    UpscalerFile("dlss/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib",
                 "7b9a5239c1145af5f645ab472aa066f9ea79db36ac819562312aae69d65f3765", 3782490),
    UpscalerFile("dlss/lib/Windows_x86_64/rel/nvngx_dlss.dll", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Windows_x86_64/rel/nvngx_dlss.dll",
                 "d00b5b0ab29c3ca101b70c3a5ecb3a01b7ef33766a3383a28a18623083e6123e", 58956912),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.lib", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.lib",
                 "7f0b0186c7c207779bee56f44ee6a7881b9c6ebb32038a95e8b960ccce9b3689", 2846),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll",
                 "38a56a01fb3565c0757d9f5c1e4e69de4b65e5f2e5769b323b200dc1f142bab9", 39184),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_vk.dll", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_vk.dll",
                 "4a7e895af6e0b615d40a84d59eb8c2b1054ad91cdd0c739567940270d51bdab7", 36135696),
)
_FSR_RAW = "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX"


def _fsr(path: str, sha256: str, size: int) -> UpscalerFile:
    """One file of the FSR SDK v2.4.0 tree, kept at its path under ``fsr/Kits/FidelityFX`` (its sources include
    each other by relative path)."""
    return UpscalerFile(f"fsr/Kits/FidelityFX/{path}", f"{_FSR_RAW}/{path}", sha256, size)


_UPSCALERS_LINUX = (
    UpscalerFile("dlss/lib/Linux_x86_64/libnvsdk_ngx.a", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Linux_x86_64/libnvsdk_ngx.a",
                 "d3c50bb0d9624fc35e502a8e929b8fc1e2b505017ebdb84c0d5b627e11a235df", 89002),
    UpscalerFile("dlss/lib/Linux_x86_64/rel/libnvidia-ngx-dlss.so.310.9.16", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Linux_x86_64/rel/libnvidia-ngx-dlss.so.310.9.16",
                 "30982c937afed85c96b8d313323de9a650a2eec6de1bb0f714b21750f4ce98f6", 59481944),
    # FSR 3.1 from source (Upscalers_DLSS_FSR.md, "Linux: FSR built from AMD's source"): the FFX API, the FSR 3 upscaler and
    # provider and the Vulkan backend that native/core/ffx_loader builds into libamd_fidelityfx_loader_vk.so, and
    # the HLSL tools/ffx_shader_permutations.py compiles into its shader permutation headers.
    _fsr("api/include/ffx_api.hpp", "af441486342abfeb189c5672f3216a28446b582ad314ec4e754b81e20bb8a840", 5980),
    _fsr("api/internal/ffx_api.cpp", "b60eea40a0b620f6e441cfb46d987f1ec389e744de495b412d4e2ed874efe6c4", 8208),
    _fsr("api/internal/ffx_api_helper.h", "0c33dbeb579cdd45ff843fe54b9591a0b4b7938d4702ebaf2c106cb86989014f", 3907),
    _fsr("api/internal/ffx_assert.cpp", "7f5555001f5c83446b83ecb2002bab93a7490ac909f72bf7023b660234854d26", 2655),
    _fsr("api/internal/ffx_assert.h", "6da2b0dce28ef6c9433d7cf74d12ba60ba70d20d2424f796f0074089e24f72ed", 5299),
    _fsr("api/internal/ffx_backends.h", "fc2c6d7a545c2cade6195e3c0da1facd3d2c8104372cbc71c1f790130f19c4b8", 2075),
    _fsr("api/internal/ffx_blob_compression.h", "02b1f8044d324a3cb721c75c410bc75c005d155cce32bce4d036be91db791e48", 2272),
    _fsr("api/internal/ffx_blob_decompress.h", "261ad81115fe5afeaee80b302c303a21fdbab55c9cb66d4f02c0adfabc7faf16", 3183),
    _fsr("api/internal/ffx_error.h", "2afbd90bf097c2438bb7cf7ccf87eee8f9a85d8479b3c6fa6cdfd2ba67089aaa", 4260),
    _fsr("api/internal/ffx_interface.h", "e82360ae6983e8a834adf2f89e7c76889955f26ac04e44e714b5c12eea96374c", 28835),
    _fsr("api/internal/ffx_internal_types.h", "1920d919da2aa62114dffee3e2010e31503cd0219917d7a1f29b502543dfb55a", 51292),
    _fsr("api/internal/ffx_message.cpp", "01a529ace5c1f4b399aafeda75ec604413d541588649a4e7ceef09447d992854", 2747),
    _fsr("api/internal/ffx_message.h", "1febaa648b19e41a580b7cf767ea5da40e0c86ac60b7c6ed8b1f70a8bc238b4b", 3354),
    _fsr("api/internal/ffx_object_management.cpp", "8185e6d15daecadf2d50e179acdfdbc1e4322d036d2ed82e5f7602fc19940e18", 2155),
    _fsr("api/internal/ffx_object_management.h", "62424c85f937b290a0a434d57d22f50783cd5fe399bb96f46b20e987efcc4567", 1769),
    _fsr("api/internal/ffx_provider.h", "6e5b48c432540b8a388b0060bc4c0cc74895284b417ffbfd5e815ac15f04668e", 11229),
    _fsr("api/internal/ffx_query_fallback.cpp", "86ccaa6713d17d11a767c012ff53c13992999892bf2f75ec76b9b761d2c5508e", 11656),
    _fsr("api/internal/ffx_util.h", "8670a8cb1ccbcaa9b006e4bff3297b18fb9c05a323438b40b871eadb1994f898", 7355),
    _fsr("api/internal/gpu/ffx_common_types.h", "30b4f299e48eddaa64d9ad56c259fc13688fa5bc5735475c84d9ae10fd94907c", 16164),
    _fsr("api/internal/gpu/ffx_core.h", "db3268fc71b7663ca4b51504998602dde9e91262385efbf81acdc9a790133a4d", 2522),
    _fsr("api/internal/gpu/ffx_core_cpu.h", "f22644d3942e7ae05c9986d93e8c1527effb9741e4f6e4766d15a6be40cee96f", 15402),
    _fsr("api/internal/gpu/ffx_core_gpu_common.h", "2df061c94b04bb4dedb6931a9e8241c1aa94eae826c506a75851a7f72ea4f4e8", 87727),
    _fsr("api/internal/gpu/ffx_core_gpu_common_half.h", "1f7368a8cd327c87c6b8031cf8c2aa32a6c46bb39d8fadf151212dcfd5d61900", 98319),
    _fsr("api/internal/gpu/ffx_core_hlsl.h", "c14a6bcb12f40284412b54c584bc86d424e5231fc579211008bcda547c3d5d05", 61821),
    _fsr("api/internal/gpu/ffx_core_portability.h", "217281792d09b88ad122055a6361a9303ccbce22238172fa6b30df7978d38968", 1682),
    _fsr("framegeneration/fsr3/include/gpu/frameinterpolation/ffx_frameinterpolation_resources.h", "f36b388fc733363fff0e0007d16ac69a9ee16eb3eb4357d9e68261208a0e2156", 6643),
    _fsr("backend/vk/ffx_backends_vk.cpp", "13f5fc6f826ef9fa9ecfaa711e8e85d061c598314b6cb956fbd904ae466f1764", 7500),
    _fsr("backend/vk/ffx_vk.cpp", "d38f595d5a4ed97bb2dbdba7c280d0c22856696abae98c72e38c3d0b1af32897", 219441),
    _fsr("backend/vk/ffx_vk.h", "4cf129d999ba80845e11091d6b3f3f909554d3cc3c1279e4b37c39ed384143f4", 20835),
    _fsr("upscalers/fsr3/include/ffx_fsr3upscaler.h", "8976d4741471790561d2d7ce73906ccff58076b92c2a4b93ae7ec6859b08334b", 39982),
    _fsr("upscalers/fsr3/include/ffx_provider_fsr3upscale.h", "05def3a4e55afea9e015ef334172984ada31be0d9100aa2d1d721ac8fa6e9f7b", 2038),
    _fsr("upscalers/fsr3/include/gpu/fsr1/ffx_fsr1.h", "328ee880b26f400f7d8e59ffcdf55b83ae71d6de759e72f106a3c8cfc0d4cc8e", 67011),
    _fsr("upscalers/fsr3/include/gpu/fsr2/ffx_fsr2_resources.h", "7f3889688ed223311230d76f5644ce1bc8e7d9e0528c861c8292856e39725aae", 7863),
    _fsr("upscalers/fsr3/include/gpu/fsr3/ffx_fsr3_resources.h", "a4ba8c087b5afd97691e2f276102a6c6667c377962de78c9f4a02286e04830b1", 2996),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_accumulate.h", "d3d47fbf9c83bddbeb6f0d0f05f648b739a7edfaee287ea38fb18bf53ed478a3", 8766),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_callbacks_hlsl.h", "61bf134d78b72ab81a7e39ce9481d73027f91941137bb6d69e4354830b476901", 29538),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_common.h", "b4ee5b5dbf10df0e81d704cfff92507231fb3e3b93f06b9bfa8490f316e7bb66", 13353),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_debug_view.h", "ba26bd4a2edb46853b7206a32f744fe0f28529264cf0fb7dbabfcb5242f8fd3e", 5729),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_luma_instability.h", "ea921c3af883fa5ef20d214749b269d793668ea916d97a749dd86c3320ad1d46", 5322),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_luma_pyramid.h", "3f3362c5115688ad5a868c497c4ce45d0e0019cac51dac277e2f918dac76c242", 6188),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_prepare_inputs.h", "12e14745f8da1df56546873726c6f5ea10e26a944ebaff982fa10f18084280bb", 5840),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_prepare_reactivity.h", "1346c7dd03c39430bcac4e482fb4a33b3e45af76ecfb214cd61b833b036c59ee", 12463),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_rcas.h", "7942c22fdaafaaf7648c20877104160e76d3fa2ab810a7f763e906bf7e3c36ba", 3800),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_reproject.h", "2d6f878fd59444d767ff02214256ed93e8fd3a5b4b423bd1a90c9821b757b327", 3266),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_resources.h", "4190a25578ed28f56a83b1ed3c1cbd239cf73b622ff4819b8e8fc89e3eade433", 7638),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_sample.h", "4446848fedae924d28235839c5d2884c3daaa9f02d34f64912a96b670d285f03", 28000),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_shading_change.h", "09097c77256ce5a0a43c286eb3d6e2a5568be7905d9b7374058135df18c2210e", 2708),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_shading_change_pyramid.h", "69c7d21737ff16affe10fe27053b762debe535f304a451832dc20beadfe56301", 9467),
    _fsr("upscalers/fsr3/include/gpu/fsr3upscaler/ffx_fsr3upscaler_upsample.h", "ccff9b22f7051b864d46d1d11a8efd0a0b8dd96d0cb2b94515e61df579deaf60", 28487),
    _fsr("upscalers/fsr3/include/gpu/spd/ffx_spd.h", "4d3b02d58b215f7d0d3fcdc4cabfa8f2cd03a8efdde12f770c2142b1ccc81033", 42614),
    _fsr("upscalers/fsr3/internal/ffx_fsr3upscaler.cpp", "f41aaf692b54a3e7e3c88affac628d31c7ce73c498601b7c29415ffc074b4e82", 97458),
    _fsr("upscalers/fsr3/internal/ffx_fsr3upscaler_private.h", "95c82afcba485afc56753b5bb8630b60662707190ac8c952979acac9a280fefa", 6390),
    _fsr("upscalers/fsr3/internal/ffx_fsr3upscaler_shaderblobs.cpp", "428fba6812d7ba4ae7240c8d84250040604548f0272b3f77de7226f219c468ee", 19383),
    _fsr("upscalers/fsr3/internal/ffx_fsr3upscaler_shaderblobs.h", "403a2d855ada4df51f1890235731971a457032010054df3b081a932143736788", 1740),
    _fsr("upscalers/fsr3/internal/ffx_provider_fsr3upscale.cpp", "64cac00304621fadf6e1071f7b54682347cbd90ef6a58e4f1b3af4c8e544fe2a", 20420),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_accumulate_pass.hlsl", "a9970dd929cda29a15acf1546a999db2ad2c49d8bf5a58a93797db09cbaf4fb1", 5109),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_autogen_reactive_pass.hlsl", "aca5c8f4ea09bd799a907319b4f8b57db254f085a48a3968e83d0e3f548bf199", 3807),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_debug_view_pass.hlsl", "caced71013be1806fb595b619bc7221a07cc057e395d9a866beeba744c8d57ac", 2746),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_luma_instability_pass.hlsl", "5f2d50ea07bc46d9d27adc508ab013c6dc5137d4be67626ffaf4ef2593f5698a", 2976),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_luma_pyramid_pass.hlsl", "3d5be83c9d7ec601af52708788a8fc991c529a2e29fe4e340dc4b840a7154bc4", 3072),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_prepare_inputs_pass.hlsl", "5312aed3cb16d0d639b33b9d36476d253e58342df2d7d2030ba5690a982f40d6", 2946),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_prepare_reactivity_pass.hlsl", "27b2f4ee4aca425d4e7b60925e80a4aae7057781044d08db4cacae3d183565d3", 3302),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_rcas_pass.hlsl", "699fb6c19ceb57ebdffaedb2c50d9b1a6d4e9990ddd383056e70346aa484079d", 2795),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_shading_change_pass.hlsl", "30ae2b27d3a3fc520510be169e50a1a5ec937b505ee0a169fa82293e81c0e0eb", 2490),
    _fsr("upscalers/fsr3/internal/shaders/ffx_fsr3upscaler_shading_change_pyramid_pass.hlsl", "76b0e8fb9b9ead2516db1efb4239116c2ca0973c1c589d86f25a5adc6f8c17e4", 3169),
    _fsr("upscalers/include/ffx_upscale.hpp", "52066379fd629080ed5c9a2821627cd7a3b972e6592565c7f3fa54a95404bac0", 4580),
)


def upscaler_files(target: str = WINDOWS_TARGET) -> tuple[UpscalerFile, ...]:
    """The pinned files for a target: DLSS's headers and licence and FSR's API headers and licence everywhere; on
    Windows NGX's static-runtime library and DLSS's runtime (the NGX bridge) and AMD's signed FFX loader and Vulkan
    upscaler; on Linux NGX's static library and DLSS's runtime, and FSR 3.1's source (the FFX API, the upscaler and the
    Vulkan backend) and HLSL, which the build compiles into ``libamd_fidelityfx_loader_vk.so``."""
    return _UPSCALERS_COMMON + _UPSCALERS_FSR_API + (_UPSCALERS_WINDOWS if target == WINDOWS_TARGET else _UPSCALERS_LINUX)


def fetch_upscalers(prefix: Path, *, target: str = WINDOWS_TARGET, transport: Transport | None = None,
                    log: Log = print, select: Callable[[UpscalerFile], bool] | None = None) -> int:
    """Each pinned file already present with its size and sha256 is kept; any other is downloaded beside its
    destination and replaces it only once verified. Fail closed: one mismatch raises and leaves the old file.
    ``select`` limits the pins to those it accepts (tools/ffx_shader_permutations.py takes FSR's alone).
    Returns how many files were fetched."""
    transport = transport or urllib_transport
    root = Path(prefix).resolve() / UPSCALERS_DIR
    items = [item for item in upscaler_files(target) if select is None or select(item)]
    fetched = 0
    for item in items:
        destination = root / PurePosixPath(item.destination)
        if destination.is_file() and destination.stat().st_size == item.size and sha256_of(destination) == item.sha256:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(destination.name + ".part")
        log(f"[NATIVE-SDK] upscaler {item.destination}: {item.url}")
        _download(transport, item.url, partial, log)
        size, actual = partial.stat().st_size, sha256_of(partial)
        if size != item.size or actual != item.sha256:
            partial.unlink(missing_ok=True)
            raise SdkFetchError(f"upscaler {item.destination}: {size} bytes, sha256 {actual}; pinned {item.size} "
                                f"bytes, sha256 {item.sha256}")
        os.replace(partial, destination)
        fetched += 1
    log(f"[NATIVE-SDK] upscalers: {fetched} fetched, {len(items) - fetched} kept in {root}")
    return fetched


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prefix", type=Path,
                        help="SDK root (never inside the repository; the workflow uses the runner's temp folder)")
    action.add_argument("--print-qt-version", action="store_true",
                        help="print the Qt version requirements.txt pins (PySide6==x.y.z) and exit")
    parser.add_argument("--keep-downloads", action="store_true", help="keep the verified archives in downloads/")
    parser.add_argument("--target", choices=TARGETS, default=WINDOWS_TARGET, help="SDK platform (default: Windows)")
    args = parser.parse_args(argv)
    try:
        if args.print_qt_version:
            print(pinned_qt_version())
            return 0
        layout = fetch_sdk(args.prefix, keep_downloads=args.keep_downloads, target=args.target)
        fetch_upscalers(args.prefix, target=args.target)
    except SdkFetchError as exc:
        print(f"[NATIVE-SDK] REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(layout), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
