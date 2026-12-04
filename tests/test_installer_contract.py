"""Frozen installer packaging, presentation, and Build Foundry contracts."""
from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
STANDARD = SCRIPTS / "SRPSS_Screensaver_Installer.iss"
MEDIA_CENTER = SCRIPTS / "SRPSS_Dashboard_Installer.iss"
BUILD_RUNNER = ROOT / "tools" / "build_runner.py"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_installers_are_self_contained_no_third_visual_iss() -> None:
    assert not (SCRIPTS / "SRPSS_Installer_Visuals.iss").exists()
    for path in (STANDARD, MEDIA_CENTER):
        source = _text(path)
        assert "SRPSS_Installer_Visuals.iss" not in source
        assert "#if Ver < EncodeVer(6, 7, 2)" in source
        assert "Inno Setup 7.x is supported" in source
        assert "WizardStyle=modern dark includetitlebar hidebevels" in source
        assert re.search(r"(?m)^WizardBackColor=#[0-9A-Fa-f]{6}$", source)
        assert "WizardImageFile=" in source
        assert r"WizardSmallImageFile=..\ui\assets\installer\SRPSSWizard.png" in source
        assert "LogoBMP.bmp" not in source


def test_transparent_png_is_compile_time_wizard_brand_asset() -> None:
    wizard_image = ROOT / "ui" / "assets" / "installer" / "SRPSSWizard.png"
    assert wizard_image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for path in (STANDARD, MEDIA_CENTER):
        source = _text(path)
        assert r"WizardSmallImageFile=..\ui\assets\installer\SRPSSWizard.png" in source
        assert "InitializeBitmapImageFromIcon" not in source
        assert "ExtractTemporaryFile('SRPSS.ico')" not in source
        assert r"{app}\SRPSS.ico" in source
        icon_line = next(
            line for line in source.splitlines()
            if line.startswith("Source:") and "SRPSS.ico" in line
        )
        assert "noencryption" not in icon_line


def test_installer_names_cleanup_and_runner_expectations_share_canonical_outputs() -> None:
    from tools import build_runner

    for path, key, profile in (
        (STANDARD, "screensaver_installer", "Screensaver"),
        (MEDIA_CENTER, "dashboard_installer", "Dashboard"),
    ):
        source = _text(path)
        output_base = re.search(r"(?m)^OutputBaseFilename=(.+)$", source).group(1)
        assert output_base == f"Setup_SRPSS_{profile}_Win-x64"
        assert re.search(r"(?m)^OutputDir=(.+)$", source).group(1) == r"..\release\installers"
        cleanup = re.findall(r"(?m)^#expr DeleteFileNow\(AddBackslash\(SourcePath\) \+ '([^']+)'\)$", source)
        assert set(cleanup) == {
            rf"..\release\installers\{output_base}.exe",
            rf"..\release\installers\Setup_SRPSS_{profile}.exe",
        }
        # Both the current output and only its old name are removed even if validation stops compilation.
        version_gate = source.index("#if Ver < EncodeVer(6, 7, 2)")
        assert all(source.index(target) < version_gate for target in cleanup)
        for mode in ("normal", "venv", "github"):
            job = next(job for job in build_runner.jobs_for_mode(mode, ROOT) if job.key == key)
            assert job.script == path
            assert job.expected_artifact == ROOT / "release" / "installers" / f"{output_base}.exe"
            assert job.output_dir == job.expected_artifact.parent


def test_screensaver_installer_does_not_resurrect_qrc_owned_provider_images() -> None:
    source = _text(STANDARD)
    assert "icons8-musicbee-96.png" not in source
    assert r"\images" not in source
    assert "assets.qrc is the runtime authority" in source


def test_dashboard_wildcard_is_the_single_app_payload_copy() -> None:
    source = _text(MEDIA_CENTER)
    wildcard = r'Source: "..\release\dashboard\*"; DestDir: "{app}"'
    explicit_exe = r'Source: "..\release\dashboard\SRPSS_Dashboard.exe"; DestDir: "{app}"'
    assert wildcard in source
    assert explicit_exe not in source
    assert r'DefaultDirName={localappdata}\SRPSS Dashboard' in source
    assert 'UsePreviousAppDir=yes' in source
    for root in ('userprograms', 'commonprograms'):
        assert f'{{{root}}}\\SRPSS - Media Center\\SRPSS - Media Center.lnk' in source


def test_installed_preset_data_is_modifiable_without_granting_binary_write_access() -> None:
    """Atomic preset replacement needs more than parent-folder file creation."""
    target = r'{commonappdata}\SRPSS\presets\visualizer_modes'
    for path in (STANDARD, MEDIA_CENTER):
        section = ""
        grants = {}
        for raw in _text(path).splitlines():
            line = raw.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line
            if section == "[Dirs]" and line.startswith('Name: "'):
                name = line.split('"', 2)[1]
                grants[name] = line.partition("Permissions:")[2].strip()
        assert grants.get(target) == "users-modify", path.name
        assert all("modify" not in rights and "full" not in rights
                   for name, rights in grants.items()
                   if name.startswith(("{app}", "{sys}")) or name.endswith(r"\helper"))


def test_build_foundry_discovers_inno_7_and_keeps_6_compatibility() -> None:
    source = _text(BUILD_RUNNER)
    for token in (
        r"C:\Program Files\Inno Setup 7\ISCC.exe",
        r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    ):
        assert token in source
    assert "SRPSS_ISCC_PATH" not in source              # the --iscc argument is the only override
    assert 'shutil.which("ISCC.exe") or shutil.which("ISCC")' in source
    assert "Supported Inno Setup console compiler (ISCC.exe, 6.7.2+) was not found" in source
    assert '"--version"' in source
    assert "MIN_ISCC_VERSION = (6, 7, 2)" in source
    assert "Could not determine Inno Setup compiler version" in source
    assert "Inno Setup 6 console compiler" not in source


def test_build_foundry_no_longer_requires_retired_bmp_and_clears_stale_installer() -> None:
    source = _text(BUILD_RUNNER)
    build_layout = _text(ROOT / "tools" / "build_layout.ps1")
    assert "LogoBMP.bmp" not in source
    assert "LogoBMP.bmp" not in build_layout
    clear = 'job.expected_artifact.unlink(missing_ok=True)'
    stamp = 'stamp_iss_version(job.script)'
    assert clear in source
    assert source.index(clear) < source.index(stamp)


def test_installers_clean_replace_owned_app_payload_without_destroying_inno_log() -> None:
    for path in (STANDARD, MEDIA_CENTER):
        source = _text(path)
        assert "procedure CleanInstallerOwnedAppPayload();" in source
        assert "IsInstallerBookkeepingFile" in source
        assert "Pos('unins', LowerName) = 1" in source
        assert "DelTree(EntryPath, True, True, True)" in source
        assert "DelTree(EntryPath, False, True, False)" in source
        assert "if CurStep = ssInstall then" in source
        assert "CleanInstallerOwnedAppPayload" in source
        assert "CloseApplications=yes" in source
        assert "CloseApplicationsFilter=*.exe,*.dll,*.scr" in source
        assert "RestartApplications=no" in source


def test_legacy_python_qrc_fallback_is_retired() -> None:
    registration = _text(ROOT / "ui" / "resources" / "registration.py")
    assert "assets_rc" not in registration
    assert "onboarding_assets_rc" not in registration
    assert "importlib" not in registration
    assert "_source_fallback" not in registration

def test_screensaver_installer_cleans_cached_onefile_payload_without_wildcarding_system32() -> None:
    source = _text(STANDARD)
    onefile_cleanup = 'Type: filesandordirs; Name: "{localappdata}\\SRPSS\\onefile"'

    assert source.count(onefile_cleanup) == 2  # upgrade + uninstall
    assert 'Type: filesandordirs; Name: "{sys}' not in source
    assert 'Name: "{sys}\\*"' not in source
    assert 'Name: "{sys}\\SRPSS_Screensaver.scr"' not in source
    assert 'Source: ".\\..\\release\\screensaver\\SRPSS_Screensaver.scr"; DestDir: "{sys}"' in source




def _payload_files(source: str) -> list[tuple[str, str, str]]:
    """(Source, Flags, Excludes) of each [Files] line that reads the release tree; paths with forward slashes."""
    section = source.split("[Files]", 1)[1].split("\n[", 1)[0].replace("\\", "/")
    rows = []
    for line in section.splitlines():
        if line.startswith("Source:") and "release" in line:
            def field(name: str) -> str:
                found = re.search(rf'{name}: "?([^";]*)"?', line)
                return found.group(1) if found else ""
            rows.append((field("Source"), field("Flags"), field("Excludes")))
    return rows


def _native_bytes_leave_the_installer(source: str) -> str | None:
    """Why the product's native core would not reach the installed payload, or None. The core is carried inside the
    onefile Screensaver and as ``rendering/native/_srpss_native_core.pyd`` of the Dashboard onedir; the sibling
    ``release/native_module`` staging tree is never an installer input."""
    rows = _payload_files(source)
    if any("native_module" in row[0] for row in rows):
        return "an installer reads the staging tree"
    if "release/dashboard" in source.replace("\\", "/"):
        dashboard = [row for row in rows if row[0].endswith("release/dashboard/*")]
        if not dashboard:
            return "no recursive copy of the whole Dashboard payload"
        for _source, flags, excludes in dashboard:
            if "recursesubdirs" not in flags:
                return "the Dashboard copy is not recursive"
            if re.search(r"(?i)(\.pyd|native|rendering)", excludes):
                return f"the Dashboard copy excludes native payload: {excludes}"
    return None


def test_installers_carry_the_products_own_native_core_and_never_the_staging_tree() -> None:
    screensaver, dashboard = _text(STANDARD), _text(MEDIA_CENTER)
    onefile = [row[0] for row in _payload_files(screensaver) if row[0].lower().endswith(".scr")]
    assert onefile == ["./../release/screensaver/SRPSS_Screensaver.scr"]
    assert "native_module" not in screensaver and "native_module" not in dashboard
    assert _native_bytes_leave_the_installer(screensaver) is None
    assert _native_bytes_leave_the_installer(dashboard) is None
    # Negative controls: each hostile edit of the Dashboard installer is named by the check.
    excludes = 'Excludes: "presets\\visualizer_modes\\*"'
    assert excludes in dashboard
    assert "excludes native payload" in _native_bytes_leave_the_installer(
        dashboard.replace(excludes, 'Excludes: "presets\\visualizer_modes\\*,*.pyd"'))
    assert "excludes native payload" in _native_bytes_leave_the_installer(
        dashboard.replace(excludes, 'Excludes: "rendering\\native\\*"'))
    assert "not recursive" in _native_bytes_leave_the_installer(dashboard.replace("recursesubdirs ", "", 1))
    assert "staging tree" in _native_bytes_leave_the_installer(
        dashboard.replace("[Dirs]", 'Source: "..\\release\\native_module\\*"; DestDir: "{app}"\n\n[Dirs]', 1))
