"""Third-party notices are written from the build's own Nuitka report, and refuse what they cannot describe."""
from __future__ import annotations

import importlib.metadata as metadata
import json
import platform
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import third_party_notices as tpn

ROOT = Path(__file__).resolve().parents[1]


def _report(tmp_path: Path, *, sources: list[str], distributions: dict[str, str], mode: str = "standalone",
            python: str | None = None) -> Path:
    modules = "\n".join(f'  <module name="m{i}" kind="CompiledPythonModule" source_path="{s}" />'
                        for i, s in enumerate(sources))
    dists = "\n".join(f'    <distribution name="{n}" version="{v}" installer="pip" />' for n, v in distributions.items())
    report = tmp_path / "report.xml"
    report.write_text(
        f"<?xml version='1.0' encoding='utf8'?>\n"
        f'<nuitka-compilation-report nuitka_version="4.2" mode="{mode}" completion="yes">\n{modules}\n'
        f"  <distributions>\n{dists}\n  </distributions>\n"
        f'  <python python_version="{python or platform.python_version()}" />\n'
        f"</nuitka-compilation-report>\n", encoding="utf-8")
    return report


def _file_of(distribution: str, suffix: str) -> str:
    dist = metadata.distribution(distribution)
    entry = next(e for e in dist.files if str(e).replace("\\", "/").endswith(suffix))
    return str(Path(dist.locate_file(entry)).resolve())


def test_a_report_names_its_owners_and_the_folder_carries_their_licences(tmp_path: Path) -> None:
    idna = metadata.distribution("idna")
    report = _report(tmp_path, sources=[_file_of("idna", "idna/core.py"),
                                        str(Path(json.__file__).resolve()),        # Python's own stdlib
                                        str(ROOT / "tools" / "third_party_notices.py")],  # SRPSS's own
                     distributions={"idna": idna.version})
    notices = tpn.write_notices(tmp_path / "product", report, version="9.9.9", linux=False)
    readme = (notices / "README.txt").read_text(encoding="utf-8")
    assert "SRPSS) 9.9.9" in readme and f"idna {idna.version}" in readme
    assert f"Python {platform.python_version()}" in readme and "Nuitka" in readme
    assert (notices / f"idna-{idna.version}").is_dir() and any((notices / f"idna-{idna.version}").rglob("LICENSE*"))
    assert (notices / f"Python-{platform.python_version()}" / "LICENSE.txt").is_file()
    assert (notices / "Nuitka-" f"{metadata.version('Nuitka')}" / "LICENSE-RUNTIME.txt").is_file()
    assert (notices / "SRPSS" / "LICENSE.txt").read_bytes() == (ROOT / "LICENSE").read_bytes()
    for name in tpn.VENDORED_TEXTS:
        assert (notices / "licenses" / name).read_bytes() == (tpn.LICENSE_TEXTS / name).read_bytes()
    assert not (tmp_path / "product" / "third_party_notices.partial").exists()
    with pytest.raises(tpn.NoticeError, match="already exists"):
        tpn.write_notices(tmp_path / "product", report, version="9.9.9", linux=False)


def test_the_qt_wheels_get_the_lgpl_note_not_their_commercial_placeholder(tmp_path: Path) -> None:
    shiboken = metadata.distribution("shiboken6")
    report = _report(tmp_path, sources=[_file_of("shiboken6", "shiboken6/__init__.py")],
                     distributions={"shiboken6": shiboken.version})
    notices = tpn.write_notices(tmp_path / "product", report, version="1", linux=False)
    folder = notices / f"shiboken6-{shiboken.version}"
    assert "LGPL version 3" in (folder / "NOTICE-SRPSS.txt").read_text(encoding="utf-8")
    assert not [p for p in folder.rglob("*") if "commercial" in p.name.lower()]
    tpn.assert_notices(tmp_path / "product")


def test_a_onefile_report_also_carries_nuitkas_inline_zstd_licence(tmp_path: Path) -> None:
    report = _report(tmp_path, sources=[], distributions={}, mode="onefile")
    notices = tpn.write_notices(tmp_path / "product", report, version="1", linux=False)
    assert (notices / f"Nuitka-{metadata.version('Nuitka')}" / "zstd-LICENSE.txt").is_file()


def test_a_report_from_another_interpreter_is_refused(tmp_path: Path) -> None:
    report = _report(tmp_path, sources=[], distributions={}, python="2.7.18")
    with pytest.raises(tpn.NoticeError, match="Python 2.7.18"):
        tpn.write_notices(tmp_path / "product", report, version="1", linux=False)
    assert not (tmp_path / "product").exists()


def test_an_owner_at_another_version_than_the_report_is_refused(tmp_path: Path) -> None:
    report = _report(tmp_path, sources=[_file_of("idna", "idna/core.py")], distributions={"idna": "0.0.1"})
    with pytest.raises(tpn.NoticeError, match="names idna 0.0.1"):
        tpn.build_owners(report, linux=False)


@pytest.mark.parametrize("mode", ["standalone", "onefile"])
def test_app_local_msvc_notice_tracks_only_shipped_qt_dependencies(tmp_path, mode):
    folder = tmp_path / "Microsoft Visual Studio/18/Enterprise/VC/Redist/MSVC/14.52.37025/x64/Microsoft.VC145.CRT"
    folder.mkdir(parents=True)
    names = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll")
    for name in names:
        (folder / name).touch()
    report = _report(tmp_path, sources=[], distributions={}, mode=mode)
    entries = "".join(f'<included_dll source_path="{folder / name}" />' for name in names)
    report.write_text(report.read_text().replace("<distributions>", entries + "<distributions>"))
    output = tpn.write_notices(tmp_path, report, linux=False)
    notice, = output.glob("Microsoft_Visual_C++_Runtime-*/NOTICE-SRPSS.txt")
    assert all(name in notice.read_text() for name in names)
    assert "Microsoft Visual C++ Runtime" in (output / "README.txt").read_text()
    for stray in (tmp_path / names[0], folder / "unrelated.dll", folder / "msvcp140d.dll"):
        stray.touch()
        with pytest.raises(tpn.NoticeError, match="without an owner"):
            tpn.build_owners(_report(tmp_path, sources=[str(stray)], distributions={}), linux=False)


def test_a_shipped_file_with_no_owner_is_refused_on_windows(tmp_path: Path) -> None:
    stray = tmp_path / "elsewhere" / "stray.dll"
    stray.parent.mkdir()
    stray.write_bytes(b"x")
    report = _report(tmp_path, sources=[str(stray)], distributions={})
    with pytest.raises(tpn.NoticeError, match="without an owner"):
        tpn.build_owners(report, linux=False)


def test_a_linux_system_library_brings_its_package_copyright(tmp_path: Path) -> None:
    library = tmp_path / "system" / "libfoo.so.1"
    library.parent.mkdir()
    library.write_bytes(b"\x7fELF")
    copyright_file = tmp_path / "copyright"
    copyright_file.write_text("Files: *\nLicense: Zlib\n", encoding="utf-8")
    seen = []

    def owner(path: str):
        seen.append(path)
        return "libfoo1", "1.2-3", copyright_file

    report = _report(tmp_path, sources=[str(library)], distributions={})
    notices = tpn.write_notices(tmp_path / "product", report, version="1", linux=True, system_owner=owner,
                                extra={"bzip2": copyright_file})
    assert seen == [tpn._norm(library.resolve())]
    assert (notices / "libfoo1-1.2-3" / "copyright").read_text(encoding="utf-8").startswith("Files: *")
    assert (notices / "bzip2" / "copyright").is_file() and "libfoo1 1.2-3" in (notices / "README.txt").read_text()


def test_a_merged_usr_library_finds_the_package_that_registered_its_lib_name(tmp_path: Path) -> None:
    # Ubuntu 22.04 registers libbz2 under /lib; the build resolves it to /usr/lib (run 48199697568).
    registered = "/lib/x86_64-linux-gnu/libbz2.so.1.0.4"
    (tmp_path / "libbz2-1.0").mkdir()
    (tmp_path / "libbz2-1.0" / "copyright").write_text("bzip2", encoding="utf-8")
    calls = []

    def runner(command, **kwargs):
        calls.append(command[-1])
        if command[1] == "-W":
            return SimpleNamespace(returncode=0, stdout="1.0.8-5build1")
        hit = command[-1] == registered
        return SimpleNamespace(returncode=0 if hit else 1,
                               stdout=f"libbz2-1.0:amd64: {registered}\n" if hit else "")

    owner = tpn.default_system_owner("/usr/lib/x86_64-linux-gnu/libbz2.so.1.0.4", runner=runner, doc_root=tmp_path)
    assert owner == ("libbz2-1.0", "1.0.8-5build1", tmp_path / "libbz2-1.0" / "copyright")
    assert registered in calls
    with pytest.raises(tpn.NoticeError, match="no single installed package"):
        tpn.default_system_owner("/usr/lib/x86_64-linux-gnu/libnone.so.1", runner=runner, doc_root=tmp_path)


def test_a_file_several_wheels_list_goes_to_the_wheel_that_ships_its_own_files() -> None:
    # Linux run 48200961694 credited PySide6_Pdf for the PySide6/__init__.py every PySide6 wheel lists.
    def wheel(name):
        return SimpleNamespace(metadata={"Name": name})

    essentials, pdf, webengine, lonely_a, lonely_b = map(wheel, ("PySide6_Essentials", "PySide6_Pdf",
                                                                 "PySide6_WebEngine", "alpha", "beta"))
    chosen = tpn.attribute_shared({"PySide6/__init__.py": (pdf, essentials, webengine),
                                   "PySide6/QtCore.so": (essentials,),
                                   "shared/only.py": (lonely_b, lonely_a)})
    assert chosen["PySide6/__init__.py"] is essentials and chosen["PySide6/QtCore.so"] is essentials
    assert chosen["shared/only.py"] is lonely_b  # no exclusive owner: still attributed, never dropped


def test_every_unowned_file_is_named_in_one_refusal(tmp_path: Path) -> None:
    strays = []
    for name in ("a.so", "b.so"):
        strays.append(tmp_path / name)
        strays[-1].write_bytes(b"x")

    def owner(path: str):
        raise tpn.NoticeError(f"no single installed package owns {path}")

    report = _report(tmp_path, sources=[str(s) for s in strays], distributions={})
    with pytest.raises(tpn.NoticeError) as refused:
        tpn.build_owners(report, linux=True, system_owner=owner)
    assert "a.so" in str(refused.value) and "b.so" in str(refused.value)


def _repo_with_app_sound(tmp_path: Path, *, without: str = "") -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    module = repo / "core/audio/_srpss_app_sound.pyd"
    for path in (module, repo / tpn.APP_SOUND_LIBRARIES, repo / "LICENSE"):
        path.parent.mkdir(parents=True, exist_ok=True)
    module.write_bytes(b"x")
    (repo / "LICENSE").write_text("SRPSS licence", encoding="utf-8")
    (repo / tpn.APP_SOUND_LIBRARIES).write_bytes((ROOT / tpn.APP_SOUND_LIBRARIES).read_bytes())
    for folder in tpn.APP_SOUND_LICENCES:
        (repo / folder).mkdir(parents=True)
        for name in tpn.APP_SOUND_OWNERS:
            if name != without:
                (repo / folder / f"{name}.txt").write_text(f"licence of {name}", encoding="utf-8")
    return repo, module


@pytest.mark.parametrize("linux", [False, True])
def test_the_libraries_inside_the_module_for_the_apps_sounds_come_with_their_licences(tmp_path: Path, linux) -> None:
    repo, module = _repo_with_app_sound(tmp_path)
    product = tmp_path / "product"
    if linux:                               # placed after Nuitka: its report never names it
        (product / tpn.APP_SOUND_DIR).mkdir(parents=True)
        (product / tpn.APP_SOUND_DIR / "_srpss_app_sound.abi3.so").write_bytes(b"x")
    report = _report(tmp_path, sources=[] if linux else [str(module)], distributions={})
    notices = tpn.write_notices(product, report, version="1", cwd=repo, linux=linux)
    readme = (notices / "README.txt").read_text(encoding="utf-8")
    for key, (name, _licence, _homepage) in tpn.APP_SOUND_OWNERS.items():
        folder = next(notices.glob(f"{name}-*"))
        assert (folder / "LICENSE.txt").read_text(encoding="utf-8") == f"licence of {key}" and f"- {name} " in readme
    assert "FLAC 1.5.0" in readme
    (product / "_srpss_app_sound.pyd").write_bytes(b"x")
    tpn.assert_notices(product)
    next(notices.glob("Opus-*/LICENSE.txt")).unlink()
    with pytest.raises(tpn.NoticeError, match="Opus"):
        tpn.assert_notices(product)


def test_a_library_of_the_module_without_its_licence_or_unknown_to_the_notices_is_refused(tmp_path: Path) -> None:
    repo, module = _repo_with_app_sound(tmp_path, without="wavpack")
    report = _report(tmp_path, sources=[str(module)], distributions={})
    with pytest.raises(tpn.NoticeError, match="WavPack without its licence"):
        tpn.build_owners(report, cwd=repo, linux=False)
    table = json.loads((repo / tpn.APP_SOUND_LIBRARIES).read_text(encoding="utf-8"))
    table["another"] = {"version": "1", "ships": True}
    (repo / tpn.APP_SOUND_LIBRARIES).write_text(json.dumps(table), encoding="utf-8")
    with pytest.raises(tpn.NoticeError, match="another"):
        tpn.build_owners(report, cwd=repo, linux=False)


@pytest.mark.parametrize("name", ["avcodec-63.dll", "libswresample.so.7"])
def test_a_build_that_ships_a_library_of_ffmpeg_is_refused(tmp_path: Path, name) -> None:
    library = tmp_path / name
    library.write_bytes(b"x")
    with pytest.raises(tpn.NoticeError, match="library of FFmpeg"):
        tpn.build_owners(_report(tmp_path, sources=[str(library)], distributions={}), linux=False)


def test_a_product_shipping_ffmpeg_or_qt_without_its_notice_is_refused(tmp_path: Path) -> None:
    product = tmp_path / "product"
    (product / "third_party_notices" / "licenses").mkdir(parents=True)
    (product / "third_party_notices" / "README.txt").write_text("index", encoding="utf-8")
    for name in tpn.VENDORED_TEXTS:
        (product / "third_party_notices" / "licenses" / name).write_text(name, encoding="utf-8")
    tpn.assert_notices(product)
    (product / "avcodec-63.dll").write_bytes(b"x")
    with pytest.raises(tpn.NoticeError, match="FFmpeg"):
        tpn.assert_notices(product)
    (product / "avcodec-63.dll").unlink()
    (product / "libQt6Core.so.6").write_bytes(b"x")
    with pytest.raises(tpn.NoticeError, match="Qt"):
        tpn.assert_notices(product)


def test_the_vendored_licence_texts_are_the_full_fsf_texts() -> None:
    heads = {"LGPL-2.1.txt": "GNU LESSER GENERAL PUBLIC LICENSE\n\t\t       Version 2.1, February 1999",
             "LGPL-3.0.txt": "GNU LESSER GENERAL PUBLIC LICENSE\n                       Version 3, 29 June 2007",
             "GPL-3.0.txt": "GNU GENERAL PUBLIC LICENSE\n\t\t       Version 3, 29 June 2007"}
    for name, head in heads.items():
        data = (tpn.LICENSE_TEXTS / name).read_bytes()
        assert b"\r" not in data and head in data.decode("utf-8")
    assert "END OF TERMS AND CONDITIONS" in (tpn.LICENSE_TEXTS / "GPL-3.0.txt").read_text(encoding="utf-8")


def test_every_frozen_build_writes_notices_and_the_screensaver_installer_installs_them() -> None:
    dashboard = (ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1").read_text(encoding="utf-8")
    screensaver = (ROOT / "scripts" / "venv" / "build_nuitka.ps1").read_text(encoding="utf-8")
    assert "third_party_notices.py') --report $NuitkaReportFile --product-root $Exe.DirectoryName" in dashboard
    assert dashboard.index("third_party_notices.py") < dashboard.index("-SourcePath $Exe.DirectoryName")
    assert "third_party_notices.py') --report $NuitkaReportFile --product-root $PackageDir" in screensaver
    assert screensaver.index("third_party_notices.py") < screensaver.index("-SourcePath $PackageDir")
    installer = (ROOT / "scripts" / "SRPSS_Screensaver_Installer.iss").read_text(encoding="utf-8")
    assert 'release\\screensaver\\third_party_notices\\*"; DestDir: "{app}\\third_party_notices"' in installer
    for script in (ROOT / "scripts").glob("*.iss"):
        assert "LicenseFile" not in script.read_text(encoding="utf-8"), "notices never become a wizard page"


_RUNTIME_NAMES = ("nvngx_dlss.dll", "srpss_ngx.dll", "amd_fidelityfx_loader_vk.dll", "amd_fidelityfx_upscaler_vk.dll")


def _repo_with_runtimes(tmp_path: Path, *, licences: bool = True) -> tuple[Path, list[str]]:
    repo = tmp_path / "repo"
    (repo / "rendering" / "native").mkdir(parents=True)
    (repo / "LICENSE").write_text("SRPSS licence", encoding="utf-8")
    sources = []
    for name in _RUNTIME_NAMES:
        (repo / "rendering" / "native" / name).write_bytes(b"x")
        sources.append(str(repo / "rendering" / "native" / name))
    if licences:
        for relative, text in (("dlss/LICENSE.txt", "NVIDIA RTX SDKs LICENSE"), ("fsr/license.md", "AMD licence")):
            (repo / "release" / "native_module" / "licences" / relative).parent.mkdir(parents=True, exist_ok=True)
            (repo / "release" / "native_module" / "licences" / relative).write_text(text, encoding="utf-8")
    return repo, sources


def test_the_upscaler_runtimes_get_their_owners_with_version_and_staged_licence(tmp_path: Path) -> None:
    repo, sources = _repo_with_runtimes(tmp_path)
    report = _report(tmp_path, sources=sources, distributions={})
    owners = tpn.build_owners(report, cwd=repo, linux=False)
    dlss, fsr = (next(o for o in owners if o.key == key) for key in ("nvidia-dlss", "amd-fidelityfx-fsr"))
    assert (dlss.name, dlss.version) == ("NVIDIA DLSS", "310.9.16") and (fsr.version) == "3.1.6"
    assert {Path(s).name for s in dlss.shipped} == {"nvngx_dlss.dll", "srpss_ngx.dll"}
    assert {Path(s).name for s in fsr.shipped} == {"amd_fidelityfx_loader_vk.dll", "amd_fidelityfx_upscaler_vk.dll"}
    assert "statically" in dlss.note and "2.4.0" in fsr.note
    notices = tpn.write_notices(tmp_path / "product", report, version="1", cwd=repo, linux=False)
    # DOCUMENT-CONTENT INVARIANT: the staged vendor licence is shipped verbatim in the generated notices.
    assert (notices / "NVIDIA_DLSS-310.9.16" / "LICENSE.txt").read_text(encoding="utf-8") == "NVIDIA RTX SDKs LICENSE"
    assert (notices / "AMD_FidelityFX_FSR-3.1.6" / "license.md").read_text(encoding="utf-8") == "AMD licence"
    readme = (notices / "README.txt").read_text(encoding="utf-8")
    assert "NVIDIA DLSS 310.9.16" in readme and "AMD FidelityFX FSR 3.1.6" in readme


def test_one_upscaler_vendor_ships_only_its_own_owner(tmp_path: Path) -> None:
    repo, sources = _repo_with_runtimes(tmp_path)
    owners = tpn.build_owners(_report(tmp_path, sources=sources[2:], distributions={}), cwd=repo, linux=False)
    assert [o.key for o in owners if o.key in ("nvidia-dlss", "amd-fidelityfx-fsr")] == ["amd-fidelityfx-fsr"]


def test_an_upscaler_runtime_without_its_staged_licence_is_refused(tmp_path: Path) -> None:
    repo, sources = _repo_with_runtimes(tmp_path, licences=False)
    with pytest.raises(tpn.NoticeError, match="without its licence"):
        tpn.build_owners(_report(tmp_path, sources=sources, distributions={}), cwd=repo, linux=False)


def test_an_upscaler_dll_outside_the_build_tree_core_folder_is_still_unowned(tmp_path: Path) -> None:
    stray = tmp_path / "elsewhere" / "nvngx_dlss.dll"
    stray.parent.mkdir()
    stray.write_bytes(b"x")
    repo, _ = _repo_with_runtimes(tmp_path)
    with pytest.raises(tpn.NoticeError, match="without an owner"):
        tpn.build_owners(_report(tmp_path, sources=[str(stray)], distributions={}), cwd=repo, linux=False)


def test_a_product_shipping_an_upscaler_runtime_without_its_notice_is_refused(tmp_path: Path) -> None:
    product = tmp_path / "product"
    notices = product / "third_party_notices"
    (notices / "licenses").mkdir(parents=True)
    (notices / "README.txt").write_text("index", encoding="utf-8")
    for name in tpn.VENDORED_TEXTS:
        (notices / "licenses" / name).write_text(name, encoding="utf-8")
    (product / "rendering" / "native").mkdir(parents=True)
    (product / "rendering" / "native" / "nvngx_dlss.dll").write_bytes(b"x")
    with pytest.raises(tpn.NoticeError, match="NVIDIA DLSS"):
        tpn.assert_notices(product)
    (notices / "NVIDIA_DLSS-310.9.16").mkdir()
    (notices / "NVIDIA_DLSS-310.9.16" / "NOTICE-SRPSS.txt").write_text("n", encoding="utf-8")
    with pytest.raises(tpn.NoticeError, match="without its licence"):
        tpn.assert_notices(product)
    (notices / "NVIDIA_DLSS-310.9.16" / "LICENSE.txt").write_text("l", encoding="utf-8")
    tpn.assert_notices(product)


#: What a Linux product's ``rendering/native`` holds after ``tools/linux_build.py`` places the native module's payload
#: (the upscaler runtimes and their licences, after Nuitka, so its report never names them).
_LINUX_RUNTIMES = ("libsrpss_ngx.so", "libnvidia-ngx-dlss.so.310.9.16", "libamd_fidelityfx_loader_vk.so")


def _linux_product(tmp_path: Path, runtimes=_LINUX_RUNTIMES) -> Path:
    native = tmp_path / "product" / "rendering" / "native"
    (native / "licences" / "dlss").mkdir(parents=True)
    (native / "licences" / "fsr").mkdir(parents=True)
    (native / "licences" / "dlss" / "LICENSE.txt").write_text("NVIDIA RTX SDKs LICENSE", encoding="utf-8")
    (native / "licences" / "fsr" / "license.md").write_text("AMD licence", encoding="utf-8")
    (native / "_srpss_native_core.abi3.so").write_bytes(b"core")
    for name in runtimes:
        (native / name).write_bytes(b"x")
    return tmp_path / "product"


def test_each_linux_upscaler_library_in_the_runtime_folder_gets_its_notice_and_licence(tmp_path: Path) -> None:
    product = _linux_product(tmp_path)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "LICENSE").write_text("SRPSS licence", encoding="utf-8")
    report = _report(tmp_path, sources=[], distributions={})
    notices = tpn.write_notices(product, report, version="1", cwd=repo, linux=True)
    tpn.assert_notices(product)
    dlss = (notices / "NVIDIA_DLSS-310.9.16" / "NOTICE-SRPSS.txt").read_text(encoding="utf-8")
    fsr = (notices / "AMD_FidelityFX_FSR-3.1.6" / "NOTICE-SRPSS.txt").read_text(encoding="utf-8")
    # Each shipped library is named by its own owner's notice, beside the licence shipped with the runtime.
    assert "Shipped in this build: libnvidia-ngx-dlss.so.310.9.16, libsrpss_ngx.so" in dlss
    assert "Shipped in this build: libamd_fidelityfx_loader_vk.so" in fsr
    # DOCUMENT-CONTENT INVARIANT: each staged vendor licence is shipped verbatim beside its generated notice.
    assert (notices / "NVIDIA_DLSS-310.9.16" / "LICENSE.txt").read_text(encoding="utf-8") == "NVIDIA RTX SDKs LICENSE"
    assert (notices / "AMD_FidelityFX_FSR-3.1.6" / "license.md").read_text(encoding="utf-8") == "AMD licence"
    for name in _LINUX_RUNTIMES:
        assert tpn.upscaler_owner(name) is not None, name
    assert tpn.upscaler_owner("_srpss_native_core.abi3.so") is None and tpn.upscaler_owner("libvulkan.so.1") is None


def test_a_linux_product_whose_notices_miss_an_upscaler_library_is_refused(tmp_path: Path) -> None:
    """Copy-aside control: notices written for a product without FSR's library, then that library set beside the
    others (as a payload change would), must fail the product check rather than ship unattributed."""
    product = _linux_product(tmp_path, runtimes=_LINUX_RUNTIMES[:2])
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "LICENSE").write_text("SRPSS licence", encoding="utf-8")
    notices = tpn.write_notices(product, _report(tmp_path, sources=[], distributions={}), version="1", cwd=repo,
                                linux=True)
    tpn.assert_notices(product)
    assert not list(notices.glob("AMD_FidelityFX_FSR-*"))
    (product / "rendering" / "native" / "libamd_fidelityfx_loader_vk.so").write_bytes(b"x")
    with pytest.raises(tpn.NoticeError, match="AMD FidelityFX FSR"):
        tpn.assert_notices(product)


def test_a_linux_upscaler_library_without_its_licence_is_refused(tmp_path: Path) -> None:
    product = _linux_product(tmp_path)
    (product / "rendering" / "native" / "licences" / "fsr" / "license.md").unlink()
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(tpn.NoticeError, match="AMD FidelityFX FSR ships \\(libamd_fidelityfx_loader_vk.so\\) without"):
        tpn.build_owners(_report(tmp_path, sources=[], distributions={}), cwd=repo, linux=True, shipped_root=product)
