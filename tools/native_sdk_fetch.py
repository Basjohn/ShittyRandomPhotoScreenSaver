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
_UPSCALERS_WINDOWS = (
    UpscalerFile("dlss/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Windows_x86_64/x64/nvsdk_ngx_s.lib",
                 "7b9a5239c1145af5f645ab472aa066f9ea79db36ac819562312aae69d65f3765", 3782490),
    UpscalerFile("dlss/lib/Windows_x86_64/rel/nvngx_dlss.dll", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Windows_x86_64/rel/nvngx_dlss.dll",
                 "d00b5b0ab29c3ca101b70c3a5ecb3a01b7ef33766a3383a28a18623083e6123e", 58956912),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api.h",
                 "4d9dcf243ef5efbf03340a02f16b51a22053243a22e8a9a0b3ce91c26982b4bf", 10848),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api_types.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api_types.h",
                 "53f07c113a9ba493f297656e4481b6539aed0afc9f3cc8da682aa477d270c46c", 13637),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/ffx_api_loader.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/ffx_api_loader.h",
                 "18d1901dbbc881e8131b91c65ad44bb3b4a1de6c31435d5b75236f16727ba80e", 2977),
    UpscalerFile("fsr/Kits/FidelityFX/api/include/vk/ffx_api_vk.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/api/include/vk/ffx_api_vk.h",
                 "09ac1855bc4c2f711243d6982909385072ca3f8d30db44d1a82ee5bd637832ad", 12253),
    UpscalerFile("fsr/Kits/FidelityFX/upscalers/include/ffx_upscale.h", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/upscalers/include/ffx_upscale.h",
                 "13091e7fe5fd9c82b1fb7c044b9f08f664d9653f599d2ea500738709236fca4d", 19576),
    UpscalerFile("fsr/docs/license.md", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/docs/license.md",
                 "410f9c138e766e846acf2dc93db768198def0293a017d7e3296815b451688dbe", 65681),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.lib", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.lib",
                 "7f0b0186c7c207779bee56f44ee6a7881b9c6ebb32038a95e8b960ccce9b3689", 2846),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_loader_vk.dll",
                 "38a56a01fb3565c0757d9f5c1e4e69de4b65e5f2e5769b323b200dc1f142bab9", 39184),
    UpscalerFile("fsr/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_vk.dll", "https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/v2.4.0/Kits/FidelityFX/signedbin/amd_fidelityfx_upscaler_vk.dll",
                 "4a7e895af6e0b615d40a84d59eb8c2b1054ad91cdd0c739567940270d51bdab7", 36135696),
)
_UPSCALERS_LINUX = (
    UpscalerFile("dlss/lib/Linux_x86_64/libnvsdk_ngx.a", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Linux_x86_64/libnvsdk_ngx.a",
                 "d3c50bb0d9624fc35e502a8e929b8fc1e2b505017ebdb84c0d5b627e11a235df", 89002),
    UpscalerFile("dlss/lib/Linux_x86_64/rel/libnvidia-ngx-dlss.so.310.9.16", "https://raw.githubusercontent.com/NVIDIA/DLSS/v310.9.16/lib/Linux_x86_64/rel/libnvidia-ngx-dlss.so.310.9.16",
                 "30982c937afed85c96b8d313323de9a650a2eec6de1bb0f714b21750f4ce98f6", 59481944),
)


def upscaler_files(target: str = WINDOWS_TARGET) -> tuple[UpscalerFile, ...]:
    """The pinned files for a target: DLSS's headers and licence everywhere; its import library and runtime on
    Windows (the static-runtime NGX library for the NGX bridge; and FSR's headers, licence, loader and Vulkan upscaler, AMD-signed binaries, Windows only); its static
    library and runtime on Linux (FSR on Linux needs its upscaler built from the SDK's source: a parity item)."""
    return _UPSCALERS_COMMON + (_UPSCALERS_WINDOWS if target == WINDOWS_TARGET else _UPSCALERS_LINUX)


def fetch_upscalers(prefix: Path, *, target: str = WINDOWS_TARGET, transport: Transport | None = None,
                    log: Log = print) -> int:
    """Each pinned file already present with its size and sha256 is kept; any other is downloaded beside its
    destination and replaces it only once verified. Fail closed: one mismatch raises and leaves the old file.
    Returns how many files were fetched."""
    transport = transport or urllib_transport
    root = Path(prefix).resolve() / UPSCALERS_DIR
    fetched = 0
    for item in upscaler_files(target):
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
    log(f"[NATIVE-SDK] upscalers: {fetched} fetched, {len(upscaler_files(target)) - fetched} kept in {root}")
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
