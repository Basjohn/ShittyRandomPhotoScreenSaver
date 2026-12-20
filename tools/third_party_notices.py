"""Write the third-party notices folder of a frozen SRPSS product.

The notices describe what the build actually ships, read from the build's own Nuitka
compilation report: every module, extension, DLL/shared object and data file the report
says was copied or compiled in. Each shipped file is traced to its owner:

* a file under ``site-packages`` belongs to the installed distribution whose RECORD lists it;
* a file under the interpreter's prefix belongs to Python itself;
* a file under the repository belongs to SRPSS;
* on Windows, the app-local MSVC libraries from Visual Studio’s CRT redist tree belong to Microsoft;
* on Linux, any other absolute file belongs to the Debian/Ubuntu package ``dpkg`` names.

The folder holds, per owner, its own license files (Qt's commercial-licence placeholder is
skipped: the Qt wheels are used under the LGPL, whose texts are vendored under
``resources/licenses``), and an FFmpeg notice whenever FFmpeg's libraries ship, with the
licence string, version and configure line read from those binaries. Nothing here runs in
the product: it is a plain folder beside the program, shown by no installer page and no UI.

The build is refused, never padded, when the report and the environment disagree: a report
from another interpreter, a shipped file with no owner, an owner at another version than the
report names, an owner with no licence at all, FFmpeg built with GPL or non-free parts, or a
missing vendored licence text.
"""
from __future__ import annotations

import argparse
import importlib.metadata as metadata
import os
import platform
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable

REPO = Path(__file__).resolve().parents[1]
NOTICES_DIR = "third_party_notices"
LICENSE_TEXTS = REPO / "resources" / "licenses"
VENDORED_TEXTS = ("LGPL-2.1.txt", "LGPL-3.0.txt", "GPL-3.0.txt")
SOURCE_URL = "https://github.com/Basjohn/ShittyRandomPhotoScreenSaver"

QT_DISTRIBUTIONS = {"pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"}
QT_COMMERCIAL_PLACEHOLDER = "licenseref-qt-commercial.txt"
LICENSE_NAME = re.compile(r"^(licen[cs]e|copying|notice|authors)", re.IGNORECASE)
FFMPEG_LIBRARY = re.compile(
    r"^(?:lib)?(avcodec|avformat|avutil|avfilter|avdevice|swresample|swscale|postproc)"
    r"(?:-\d+\.dll|\.so(?:\.\d+)*)$", re.IGNORECASE)
FFMPEG_LICENSE = re.compile(rb"lib(?:av|sw|postproc)\w* license: ([\x20-\x7e]+)")
FFMPEG_VERSION = re.compile(rb"FFmpeg version ([0-9][0-9A-Za-z.\-]*)")
FFMPEG_CONFIGURE = re.compile(rb"[\x20-\x7e]*--prefix=[\x20-\x7e]*")
FFMPEG_FORBIDDEN = ("--enable-gpl", "--enable-nonfree")


#: The upscaler runtimes the native core loads from ``rendering/native/`` at run time (Upscalers_DLSS_FSR.md, "Current
#: versions"), each owner with the licence it ships: key, display name, version, summary, homepage, the file names it
#: owns on Windows and Linux (one pattern), licence (under ``licences/`` beside the runtimes, or the repository's
#: ``release/native_module/licences/`` where Windows stages them) and note. ``srpss_ngx`` is SRPSS's bridge; it links
#: NVIDIA's NGX SDK statically, so it ships under NVIDIA's terms. Windows ships the runtimes through Nuitka's report;
#: Linux places them after Nuitka from the native module's manifest (``tools/linux_build.py``), so the product's own
#: ``rendering/native`` folder is read too (``build_owners``'s ``shipped_root``).
UPSCALER_DIR = "rendering/native"
UPSCALER_LICENCE_DIR = "release/native_module/licences"
UPSCALER_OWNERS = (
    ("nvidia-dlss", "NVIDIA DLSS", "310.9.16", "NVIDIA RTX SDKs LICENSE (proprietary)", "https://developer.nvidia.com/dlss",
     re.compile(r"^(?:nvngx_dlss\.dll|srpss_ngx\.dll|libsrpss_ngx\.so|libnvidia-ngx-dlss\.so\.[0-9.]+)$"),
     "dlss/LICENSE.txt",
     "NVIDIA DLSS SDK 310.9.16. nvngx_dlss.dll (Windows) and libnvidia-ngx-dlss.so.310.9.16 (Linux) are NVIDIA's DLSS "
     "runtime, shipped unmodified. srpss_ngx.dll (Windows) and libsrpss_ngx.so (Linux) are SRPSS's bridge to it and "
     "link NVIDIA's NGX SDK statically. All are loaded by the native core from its own folder and are used under "
     "NVIDIA's RTX SDKs licence (LICENSE.txt)."),
    ("amd-fidelityfx-fsr", "AMD FidelityFX FSR", "3.1.6", "AMD FidelityFX SDK licence (redistribution permitted, see license.md)",
     "https://gpuopen.com/fidelityfx-super-resolution-3/",
     re.compile(r"^(?:amd_fidelityfx_loader_vk\.dll|amd_fidelityfx_upscaler_vk\.dll|libamd_fidelityfx_loader_vk\.so)$"),
     "fsr/license.md",
     "AMD FidelityFX SDK 2.4.0 with the FSR 3.1.6 upscaler, loaded by the native core from its own folder. On Windows, "
     "AMD's signed Vulkan loader and upscaler (amd_fidelityfx_loader_vk.dll, amd_fidelityfx_upscaler_vk.dll), shipped "
     "unmodified. On Linux, libamd_fidelityfx_loader_vk.so, built by SRPSS from the SDK's published source (the FFX "
     "API, the FSR 3.1.6 upscaler and its Vulkan backend; AMD's files unmodified) with its shaders compiled by "
     "Microsoft's DXC. Copyright (c) Advanced Micro Devices, Inc. Licence: license.md."),
)


def upscaler_owner(name: str) -> tuple | None:
    """The ``UPSCALER_OWNERS`` row whose runtime file this name is, or None."""
    return next((row for row in UPSCALER_OWNERS if row[5].match(name)), None)


class NoticeError(RuntimeError):
    """The notices cannot describe this build honestly."""


@dataclass
class Owner:
    key: str
    name: str
    version: str
    license_summary: str
    homepage: str = ""
    files: list[tuple[Path, str]] = field(default_factory=list)  # (source, name inside its folder)
    note: str = ""
    shipped: set[str] = field(default_factory=set)

    @property
    def folder(self) -> str:
        return re.sub(r"[^A-Za-z0-9._+-]", "_", f"{self.name}-{self.version}" if self.version else self.name)


def _norm(path: Path | str) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _within(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def read_report(report: Path) -> ET.Element:
    root = ET.parse(report).getroot()
    if root.tag != "nuitka-compilation-report" or root.get("completion") != "yes":
        raise NoticeError(f"{report} is not a completed Nuitka compilation report")
    python = root.find("python")
    if python is None or python.get("python_version") != platform.python_version():
        found = None if python is None else python.get("python_version")
        raise NoticeError(f"the report was built by Python {found}; these notices are generated by "
                          f"{platform.python_version()}, so its distributions cannot be read here")
    return root


def shipped_sources(root: ET.Element, cwd: Path) -> list[str]:
    """Absolute, normalised source paths of everything the report says the product contains."""
    variables = {"${sys.prefix}": sys.prefix, "${sys.real_prefix}": sys.base_prefix, "${cwd}": str(cwd)}
    raw: list[str] = []
    for element in root.iter():
        if element.tag == "module":
            raw.append(element.get("source_path") or "")
        elif element.tag in ("included_dll", "included_extension"):
            if element.get("ignored") != "yes":
                raw.append(element.get("source_path") or "")
        elif element.tag == "data_file":
            raw.append(element.get("source") or "")
    sources = []
    for value in raw:
        for variable, replacement in variables.items():
            value = value.replace(variable, replacement)
        if value and Path(value).is_absolute() and Path(value).is_file():
            sources.append(_norm(Path(value).resolve()))
    return sorted(set(sources))


@lru_cache(maxsize=1)
def _record_index() -> dict[str, tuple[metadata.Distribution, ...]]:
    """Every distribution whose RECORD lists a file (the PySide6 wheels all list PySide6/__init__.py)."""
    index: dict[str, dict[str, metadata.Distribution]] = {}
    for distribution in metadata.distributions():
        key = _canonical(distribution.metadata["Name"])
        for entry in distribution.files or ():
            index.setdefault(_norm(Path(distribution.locate_file(entry)).resolve()), {}).setdefault(key, distribution)
    return {path: tuple(owners[k] for k in sorted(owners)) for path, owners in index.items()}


def attribute_shared(owned: dict[str, tuple[metadata.Distribution, ...]]) -> dict[str, metadata.Distribution]:
    """One owner per shipped file. A file several wheels list goes to one that also ships a file of its own,
    so a wheel ships only when something only it provides ships (PySide6_Pdf's copy of PySide6/__init__.py
    does not make it shipped). With no such owner, the first by name keeps the file attributed."""
    exclusive = {_canonical(owners[0].metadata["Name"]) for owners in owned.values() if len(owners) == 1}
    chosen = {}
    for source, owners in owned.items():
        preferred = [d for d in owners if _canonical(d.metadata["Name"]) in exclusive]
        chosen[source] = (preferred or list(owners))[0]
    return chosen


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _license_summary(distribution: metadata.Distribution) -> str:
    meta = distribution.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression
    licence = (meta.get("License") or "").strip()
    if licence and "\n" not in licence and len(licence) < 120:
        return licence
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or () if c.startswith("License ::")]
    return "; ".join(classifiers) or ("see the licence file" if licence else "")


def _homepage(distribution: metadata.Distribution) -> str:
    meta = distribution.metadata
    if meta.get("Home-page"):
        return meta["Home-page"]
    for url in meta.get_all("Project-URL") or ():
        label, _, value = url.partition(",")
        if label.strip().lower() in ("homepage", "home", "source", "repository", "source code"):
            return value.strip()
    return ""


def _distribution_owner(distribution: metadata.Distribution, shipped: Iterable[str]) -> Owner:
    name = distribution.metadata["Name"]
    owner = Owner(_canonical(name), name, distribution.version, _license_summary(distribution),
                  _homepage(distribution))
    entries = list(distribution.files or ())
    in_dist_info = [e for e in entries if ".dist-info" in str(e) and LICENSE_NAME.match(e.name)
                    and e.name.lower() != QT_COMMERCIAL_PLACEHOLDER]
    for entry in in_dist_info:
        parts = Path(str(entry)).parts
        inner = parts[parts.index("licenses") + 1:] if "licenses" in parts else parts[1:]
        owner.files.append((Path(distribution.locate_file(entry)), "/".join(inner)))
    if not in_dist_info:
        shipped_dirs = {os.path.dirname(path) for path in shipped}
        for entry in entries:
            if LICENSE_NAME.match(entry.name):
                source = Path(distribution.locate_file(entry)).resolve()
                if any(_within(directory, _norm(source.parent)) for directory in shipped_dirs):
                    owner.files.append((source, str(entry).replace("\\", "/")))
    if owner.key in QT_DISTRIBUTIONS:
        owner.note = (f"{name} {distribution.version} is part of Qt for Python by The Qt Company Ltd. It is used "
                      "under the GNU LGPL version 3 (its licence is LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only): "
                      "see ../licenses/LGPL-3.0.txt and ../licenses/GPL-3.0.txt. Qt's libraries ship as separate "
                      "shared libraries beside the program. Qt's own third-party components and their licences: "
                      "https://doc.qt.io/qt-6/licenses-used-in-qt.html. Source: "
                      "https://download.qt.io/official_releases/QtForPython/ and "
                      "https://download.qt.io/official_releases/qt/ (version " + distribution.version + ").")
    if not owner.files and not owner.license_summary and not owner.note:
        raise NoticeError(f"{name} {distribution.version} ships in this build but declares no licence")
    return owner


def _python_owner() -> Owner:
    version = platform.python_version()
    candidates = [Path(sys.base_prefix) / "LICENSE.txt",
                  Path(sys.base_prefix) / "lib" / f"python{sys.version_info[0]}.{sys.version_info[1]}" / "LICENSE.txt"]
    licence = next((path for path in candidates if path.is_file()), None)
    if licence is None:
        raise NoticeError(f"Python {version}'s LICENSE.txt was not found under {sys.base_prefix}")
    return Owner("python", "Python", version, "PSF-2.0", "https://www.python.org/",
                 [(licence, "LICENSE.txt")])


def _nuitka_owner(onefile: bool) -> Owner:
    distribution = metadata.distribution("Nuitka")
    owner = Owner("nuitka", "Nuitka", distribution.version,
                  "AGPL-3.0 with the Nuitka Runtime Library Exception", "https://nuitka.net/")
    for entry in distribution.files or ():
        if ".dist-info" in str(entry) and LICENSE_NAME.match(entry.name):
            owner.files.append((Path(distribution.locate_file(entry)), entry.name))
    if onefile:
        zstd = Path(distribution.locate_file("nuitka/build/inline_copy/zstd/LICENSE.txt"))
        if zstd.is_file():
            owner.files.append((zstd, "zstd-LICENSE.txt"))
    if not any(name == "LICENSE-RUNTIME.txt" for _, name in owner.files):
        raise NoticeError("Nuitka's runtime library exception (LICENSE-RUNTIME.txt) was not found")
    owner.note = ("The program's compiled code links Nuitka's runtime library, which Nuitka's Runtime Library "
                  "Exception (LICENSE-RUNTIME.txt) allows without placing the program under the AGPL.")
    return owner


def _merged_usr_variants(path: str) -> list[str]:
    """The names dpkg may have registered for one file on a merged-/usr system (/lib is /usr/lib)."""
    names = [path, os.path.realpath(path)]
    for name in list(names):
        if name.startswith("/usr/lib/") or name.startswith("/usr/lib64/"):
            names.append(name[len("/usr"):])
        elif name.startswith("/lib/") or name.startswith("/lib64/"):
            names.append("/usr" + name)
    return list(dict.fromkeys(names))


def default_system_owner(path: str, *, runner=subprocess.run,
                         doc_root: Path = Path("/usr/share/doc")) -> tuple[str, str, Path]:
    """Debian/Ubuntu package (name, version, copyright file) that installed a shared library."""
    packages: set[str] = set()
    for candidate in _merged_usr_variants(path):
        result = runner(["dpkg-query", "-S", candidate], capture_output=True, text=True, timeout=30)
        if result.returncode == 0 and result.stdout.strip():
            # "libbz2-1.0:amd64: /lib/x86_64-linux-gnu/libbz2.so.1.0.4"; diversion lines carry no owner.
            for line in result.stdout.strip().splitlines():
                owner, _, registered = line.rpartition(": ")
                if owner and not owner.startswith("diversion by") and registered == candidate:
                    packages.update(name.strip().split(":", 1)[0] for name in owner.split(","))
            if packages:
                break
    if len(packages) != 1:
        raise NoticeError(f"no single installed package owns {path} (dpkg named {sorted(packages)})")
    package = packages.pop()
    version = runner(["dpkg-query", "-W", "-f=${Version}", package], capture_output=True, text=True,
                     timeout=30, check=True).stdout.strip()
    copyright_file = doc_root / package / "copyright"
    if not version or not copyright_file.is_file():
        raise NoticeError(f"{package} (owner of {path}) has no version or no {copyright_file}")
    return package, version, copyright_file


def ffmpeg_notice(libraries: list[Path]) -> tuple[str, list[str]]:
    """The FFmpeg notice text and the vendored licence texts it relies on."""
    licences, versions, configures = set(), set(), set()
    for library in libraries:
        data = library.read_bytes()
        licences.update(m.decode() for m in FFMPEG_LICENSE.findall(data))
        versions.update(m.decode() for m in FFMPEG_VERSION.findall(data))
        configures.update(m.decode().strip() for m in FFMPEG_CONFIGURE.findall(data))
    names = ", ".join(sorted(path.name for path in libraries))
    if not licences or not versions or not configures:
        raise NoticeError(f"FFmpeg's licence, version or configure line was not found in {names}")
    if len(licences) != 1 or len(versions) != 1:
        raise NoticeError(f"FFmpeg libraries disagree: licences {sorted(licences)}, versions {sorted(versions)}")
    licence, version = licences.pop(), versions.pop()
    texts = {"LGPL version 2.1 or later": ["LGPL-2.1.txt"],
             "LGPL version 3 or later": ["LGPL-3.0.txt", "GPL-3.0.txt"]}.get(licence)
    if texts is None:
        raise NoticeError(f"FFmpeg in this build is licensed '{licence}', not the LGPL")
    for configure in configures:
        bad = [flag for flag in FFMPEG_FORBIDDEN if flag in configure.split()]
        if bad:
            raise NoticeError(f"FFmpeg in this build was configured with {bad}")
    lines = [f"FFmpeg {version}", "",
             "This product ships FFmpeg's libraries unmodified, as separate shared libraries loaded by Qt",
             f"Multimedia: {names}.",
             "FFmpeg is copyright the FFmpeg developers (https://ffmpeg.org/) and licensed under the GNU Lesser",
             f"General Public License, {licence.removeprefix('LGPL ')}: see "
             + " and ".join(f"../licenses/{text}" for text in texts) + ".", "",
             f"Source: https://ffmpeg.org/releases/ffmpeg-{version}.tar.xz", "",
             "These libraries were built by the Qt Project for Qt for Python with this configure line:"]
    lines += [f"  {configure}" for configure in sorted(configures)]
    return "\n".join(lines) + "\n", texts


# Qt imports these app-local release DLLs. Never claim an arbitrary DLL by basename.
_MSVC_CRT = re.compile(
    r"/microsoft visual studio/18/(?:enterprise|professional|community|buildtools)/vc/redist/msvc/"
    r"(14\.\d+\.\d+)/x64/microsoft\.vc145\.crt/msvcp140(?:_[12])?\.dll$", re.IGNORECASE)


def build_owners(report: Path, *, cwd: Path = REPO, linux: bool = sys.platform.startswith("linux"),
                 system_owner: Callable[[str], tuple[str, str, Path]] | None = None,
                 shipped_root: Path | None = None) -> tuple[list[Owner], list[Path]]:
    """Every owner of what the build ships: the files the report names, plus the upscaler runtimes already in
    ``<shipped_root>/rendering/native`` (Linux places them there after Nuitka, so its report never names them)."""
    root = read_report(report)
    reported = {_canonical(d.get("name", "")): d.get("version", "") for d in root.iter("distribution")}
    sources = shipped_sources(root, cwd)
    records = _record_index()
    site_roots = {_norm(Path(p).resolve()) for p in sys.path if Path(p).name.lower() == "site-packages"}
    prefixes = {_norm(Path(p).resolve()) for p in (sys.prefix, sys.base_prefix)}
    repo = _norm(cwd.resolve())

    by_distribution: dict[str, list[str]] = {}
    distributions: dict[str, metadata.Distribution] = {}
    systems: dict[str, tuple[str, str, Path]] = {}
    runtimes: dict[str, set[str]] = {}
    upscalers: dict[str, set[str]] = {}
    ffmpeg: list[Path] = []
    unowned: list[str] = []  # every refusal of this kind at once, not one per build
    attributed = attribute_shared({source: records[source] for source in sources if source in records})
    for source in sources:
        if FFMPEG_LIBRARY.match(os.path.basename(source)):
            ffmpeg.append(Path(source))
        distribution = attributed.get(source)
        if distribution is not None:
            key = _canonical(distribution.metadata["Name"])
            distributions[key] = distribution
            by_distribution.setdefault(key, []).append(source)
        elif any(_within(source, site) for site in site_roots) or "site-packages" in Path(source).parts:
            unowned.append(f"{source}: no installed distribution lists it")
        elif (row := upscaler_owner(os.path.basename(source))) is not None \
                and _norm(Path(source).parent) == _norm(cwd.resolve() / UPSCALER_DIR):
            upscalers.setdefault(row[0], set()).add(source)
        elif _within(source, repo) or any(_within(source, prefix) for prefix in prefixes):
            continue  # SRPSS's own files, or Python's (its licence is always included)
        elif not linux and (crt := _MSVC_CRT.search(Path(source).as_posix())):
            runtimes.setdefault(crt[1], set()).add(source)
        elif linux:
            try:
                package, version, copyright_file = (system_owner or default_system_owner)(source)
            except NoticeError as exc:
                unowned.append(str(exc))
                continue
            systems.setdefault(package, (package, version, copyright_file))
        else:
            unowned.append(f"{source}: belongs to no distribution, Python or SRPSS")
    if unowned:
        raise NoticeError("shipped files without an owner:\n  " + "\n  ".join(unowned))
    placed = shipped_root / UPSCALER_DIR if shipped_root is not None else None
    if placed is not None and placed.is_dir():
        for path in sorted(placed.iterdir()):
            if path.is_file() and (row := upscaler_owner(path.name)) is not None:
                upscalers.setdefault(row[0], set()).add(str(path))

    # Every Nuitka product embeds the Python runtime and links Nuitka's runtime library.
    owners = [_python_owner(), _nuitka_owner(root.get("mode") == "onefile")]
    for version, paths in sorted(runtimes.items()):
        names = ", ".join(sorted(Path(path).name for path in paths))
        owners.append(Owner("msvc-crt", "Microsoft Visual C++ Runtime", version,
                            "Microsoft Visual Studio 2026 redistribution terms",
                            "https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution",
                            note=f"Copyright (c) Microsoft Corporation. All rights reserved.\n"
                                 f"Bundled runtime libraries: {names}", shipped=paths))
    for key, name, version, summary, homepage, _names, licence, note in UPSCALER_OWNERS:
        if key not in upscalers:
            continue
        shipped = ", ".join(sorted({Path(s).name for s in upscalers[key]}))
        candidates = ([placed / "licences" / licence] if placed is not None else []) + [cwd / UPSCALER_LICENCE_DIR / licence]
        licence_path = next((path for path in candidates if path.is_file()), None)
        if licence_path is None:
            raise NoticeError(f"{name} ships ({shipped}) without its licence: {candidates[-1]}")
        owners.append(Owner(key, name, version, summary, homepage, [(licence_path, Path(licence).name)],
                            note=f"{note}\nShipped in this build: {shipped}", shipped=upscalers[key]))
    for key in sorted(distributions):
        distribution = distributions[key]
        expected = reported.get(key)
        if expected is not None and expected != distribution.version:
            raise NoticeError(f"the report names {key} {expected}, but {distribution.version} is installed")
        owner = _distribution_owner(distribution, by_distribution[key])
        owner.shipped = set(by_distribution[key])
        owners.append(owner)
    for package, version, copyright_file in sorted(systems.values()):
        owners.append(Owner(f"deb:{package}", package, version, "see copyright", "",
                            [(copyright_file, "copyright")],
                            note=f"System library from the Debian/Ubuntu package {package} {version}."))
    return owners, sorted(ffmpeg)


def app_version() -> str:
    namespace: dict = {}
    exec((REPO / "versioning.py").read_text(encoding="utf-8"), namespace)  # noqa: S102 - repo-owned constants
    return str(namespace["APP_VERSION"])


def write_notices(product_root: Path, report: Path, *, version: str | None = None, cwd: Path = REPO,
                  extra: dict[str, Path] | None = None, linux: bool = sys.platform.startswith("linux"),
                  system_owner: Callable[[str], tuple[str, str, Path]] | None = None) -> Path:
    """Write ``<product_root>/third_party_notices`` and return it."""
    destination = product_root / NOTICES_DIR
    if destination.exists():
        raise NoticeError(f"{destination} already exists; a build writes its notices once")
    missing = [name for name in VENDORED_TEXTS if not (LICENSE_TEXTS / name).is_file()]
    if missing:
        raise NoticeError(f"vendored licence texts missing from {LICENSE_TEXTS}: {missing}")
    srpss_licence = cwd / "LICENSE"
    if not srpss_licence.is_file():
        raise NoticeError(f"SRPSS's own LICENSE was not found at {srpss_licence}")
    owners, ffmpeg = build_owners(report, cwd=cwd, linux=linux, system_owner=system_owner, shipped_root=product_root)

    staging = destination.with_name(destination.name + ".partial")
    if staging.exists():
        shutil.rmtree(staging)
    try:
        (staging / "licenses").mkdir(parents=True)
        for name in VENDORED_TEXTS:
            shutil.copyfile(LICENSE_TEXTS / name, staging / "licenses" / name)
        (staging / "SRPSS").mkdir()
        shutil.copyfile(srpss_licence, staging / "SRPSS" / "LICENSE.txt")
        index = [f"Third-party notices for ShittyRandomPhotoScreenSaver (SRPSS) {version or app_version()}", "",
                 "SRPSS is MIT-licensed (SRPSS/LICENSE.txt). Its complete source and build scripts are public at",
                 f"{SOURCE_URL}, so the program can be rebuilt against modified versions of the",
                 "LGPL libraries below. This folder lists the third-party software this build contains.", ""]
        for owner in owners:
            folder = staging / owner.folder
            folder.mkdir(exist_ok=True)
            for source, name in owner.files:
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            if owner.note:
                (folder / "NOTICE-SRPSS.txt").write_text(owner.note + "\n", encoding="utf-8", newline="\n")
            if not owner.files:
                (folder / "LICENSE-METADATA.txt").write_text(
                    f"{owner.name} {owner.version}\nLicence: {owner.license_summary}\n"
                    + (f"Home page: {owner.homepage}\n" if owner.homepage else ""), encoding="utf-8", newline="\n")
            line = f"- {owner.name} {owner.version}: {owner.license_summary or 'see folder'} ({owner.folder}/)"
            index.append(line + (f" {owner.homepage}" if owner.homepage else ""))
        if ffmpeg:
            text, _shared_texts = ffmpeg_notice(ffmpeg)
            version = text.split("\n", 1)[0].removeprefix("FFmpeg ").strip()
            (staging / f"FFmpeg-{version}").mkdir()
            (staging / f"FFmpeg-{version}" / "NOTICE.txt").write_text(text, encoding="utf-8", newline="\n")
            index.append(f"- FFmpeg {version}: LGPL (FFmpeg-{version}/NOTICE.txt) https://ffmpeg.org/")
        for name, source in sorted((extra or {}).items()):
            if not source.is_file():
                raise NoticeError(f"extra notice {name} is missing: {source}")
            (staging / name).mkdir()
            shutil.copyfile(source, staging / name / source.name)
            index.append(f"- {name}: see {name}/{source.name}")
        index += ["", "Licence texts shared by several components are in licenses/."]
        (staging / "README.txt").write_text("\n".join(index) + "\n", encoding="utf-8", newline="\n")
        staging.rename(destination)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return destination


def assert_notices(product_root: Path) -> None:
    """Refuse a product whose shipped LGPL libraries have no notice beside them."""
    notices = product_root / NOTICES_DIR
    if not (notices / "README.txt").is_file():
        raise NoticeError(f"{notices} has no README.txt")
    for name in VENDORED_TEXTS:
        if not (notices / "licenses" / name).is_file():
            raise NoticeError(f"{notices} lacks licenses/{name}")
    shipped = [p for p in product_root.rglob("*") if p.is_file() and FFMPEG_LIBRARY.match(p.name)]
    if shipped and not list(notices.glob("FFmpeg-*/NOTICE.txt")):
        raise NoticeError(f"{product_root} ships FFmpeg ({shipped[0].name}) without its notice")
    for key, name, _version, *_rest in UPSCALER_OWNERS:
        runtime = [p for p in product_root.rglob("*") if p.is_file() and p.parent.name == "native"
                   and (upscaler_owner(p.name) or ("",))[0] == key]
        folder = re.sub(r"[^A-Za-z0-9._+-]", "_", name)
        if runtime and not list(notices.glob(f"{folder}-*/NOTICE-SRPSS.txt")):
            raise NoticeError(f"{product_root} ships {name} ({runtime[0].name}) without its notice")
        if runtime and not [f for d in notices.glob(f"{folder}-*") for f in d.iterdir() if f.stem.lower().startswith("licen")]:
            raise NoticeError(f"{product_root} ships {name} ({runtime[0].name}) without its licence")
    qt = [p for p in product_root.rglob("*") if p.is_file() and re.match(r"^(lib)?Qt6Core(\.dll|\.so)", p.name)]
    if qt and not list(notices.glob("PySide6_Essentials-*/NOTICE-SRPSS.txt")):
        raise NoticeError(f"{product_root} ships Qt ({qt[0].name}) without its notice")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report", type=Path, required=True, help="the build's Nuitka compilation report")
    parser.add_argument("--product-root", type=Path, required=True, help="folder that receives third_party_notices")
    parser.add_argument("--extra", action="append", default=[], metavar="NAME=PATH",
                        help="an additional notice file shipped with the product")
    args = parser.parse_args(argv)
    extra = dict(item.split("=", 1) for item in args.extra)
    try:
        destination = write_notices(args.product_root, args.report, extra={k: Path(v) for k, v in extra.items()})
    except NoticeError as exc:
        print(f"[NOTICES] {exc}", file=sys.stderr)
        return 1
    print(f"[NOTICES] wrote {destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
