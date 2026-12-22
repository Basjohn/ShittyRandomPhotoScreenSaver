<# 
Experimental venv build script for screensaver SRPSS onefile/SCR build.

Intended location:
  scripts\venv\build_nuitka.ps1

Creates/reuses:
  .venv (repo root)

Uses repo-root:
  requirements.txt

Does not touch the legacy scripts in:
  scripts\build_nuitka.ps1
#>

[CmdletBinding()]
param(
    [string]$EntryPoint = "main.py",
    [string]$AppName = "SRPSS_Screensaver",
    [switch]$Console,
    [switch]$KeepExe,
    [switch]$ReinstallVenvDeps,
    [switch]$PrepareEnvironmentOnly,
    [ValidatePattern('^[a-z0-9_-]+$')]
    [string]$BuildTarget = "screensaver",
    [ValidatePattern('^[a-z0-9_-]+$')]
    [string]$DistributionName = "screensaver",
    [ValidatePattern('^[a-z0-9_-]+$')]
    [string]$LogStem = "build_nuitka",
    [ValidateSet("normal", "venv")]
    [string]$BuildWorkspace = "venv",
    [ValidatePattern('^[a-z0-9_-]+$')]
    [string]$OnefileCacheName = "onefile",
    [string]$ProductNameOverride = "",
    [string]$DescriptionOverride = "",
    # The Screensaver build also publishes its binary as release\diagnostic\SRPSS_Screensaver_Diagnostic.scr:
    # the runtime selects the diagnostic flavour from that file name (core/build_profile.py),
    # so the diagnostic artifact needs no second compile.
    [ValidatePattern('^[A-Za-z0-9_]*$')]
    [string]$DiagnosticArtifactName = "SRPSS_Screensaver_Diagnostic",
    [ValidatePattern('^[a-z0-9_-]+$')]
    [string]$DiagnosticDistributionName = "diagnostic"
)


Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Set-ScriptWindowMinimized {
    param([switch]$Disable)
    if ($Disable) { return }

    try {
        Add-Type -Namespace SRPSS -Name NativeConsole -MemberDefinition @"
[DllImport("kernel32.dll")]
public static extern System.IntPtr GetConsoleWindow();

[DllImport("user32.dll")]
public static extern bool ShowWindowAsync(System.IntPtr hWnd, int nCmdShow);
"@ -ErrorAction SilentlyContinue | Out-Null

        $handle = [SRPSS.NativeConsole]::GetConsoleWindow()
        if ($handle -ne [IntPtr]::Zero) {
            [void][SRPSS.NativeConsole]::ShowWindowAsync($handle, 2)
        }
    } catch {}
}

function Get-FileSha256 {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path $Path)) { return "" }
    return (Get-FileHash -Path $Path -Algorithm SHA256).Hash
}

function Get-PythonVersionText {
    param([Parameter(Mandatory = $true)][string]$PythonExe)
    return (& $PythonExe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')" 2>$null).Trim()
}

function Invoke-NativeChecked {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments
    )

    & $FilePath @Arguments 2>&1 | ForEach-Object { Write-Host $_ }

    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE`: $FilePath $($Arguments -join ' ')"
    }
}

. (Join-Path $PSScriptRoot '..\python314_runtime.ps1')

function Ensure-ProjectVenv {
    param(
        [Parameter(Mandatory = $true)][string]$RepoRoot,
        [switch]$ForceReinstallDeps
    )

    $VenvDir = Join-Path $RepoRoot ".venv"
    $VenvPython = Join-Path $VenvDir "Scripts\python.exe"
    $RequirementsPath = Join-Path $RepoRoot "requirements.txt"
    $StampPath = Join-Path $VenvDir ".srpss_requirements_stamp.txt"

    if (-not (Test-Path $RequirementsPath)) {
        throw "requirements.txt not found: $RequirementsPath"
    }

    if (Test-Path -LiteralPath $VenvPython -PathType Leaf) {
        $existingVersion = Get-PythonVersionText -PythonExe $VenvPython
        if (-not $existingVersion.StartsWith("3.14.")) {
            Write-Host "[BUILD-VENV] Removing incompatible venv: $existingVersion"
            Remove-Item -LiteralPath $VenvDir -Recurse -Force
        }
    }

    if (-not (Test-Path $VenvPython)) {
        if (Test-Path $VenvDir) {
            Write-Host "[BUILD-VENV] Existing venv folder is incomplete; deleting: $VenvDir"
            Remove-Item -Recurse -Force $VenvDir
        }

        $BasePython = Resolve-BasePython
        Write-Host "[BUILD-VENV] Creating venv: $VenvDir"
        Invoke-NativeChecked $BasePython "-m" "venv" $VenvDir
    }

    if (-not (Test-Path $VenvPython)) {
        throw "Venv Python was not created correctly: $VenvPython"
    }

    $venvVersion = Get-PythonVersionText -PythonExe $VenvPython
    $venvArchitecture = & $VenvPython -c "import sys, struct; print(int(struct.calcsize('P') == 8 and sys._is_gil_enabled()))"
    if ($LASTEXITCODE -ne 0 -or $venvArchitecture.Trim() -ne '1') {
        throw "SRPSS requires a 64-bit, GIL-enabled CPython 3.14 virtual environment."
    }
    if (-not $venvVersion.StartsWith("3.14.")) {
        throw "Existing repo-root .venv is Python $venvVersion, but SRPSS expects Python 3.14. Delete .venv and rerun."
    }

    Write-Host "[BUILD-VENV] Using venv Python: $VenvPython"
    Write-Host "[BUILD-VENV] Venv Python version: $venvVersion"

    $requirementsHash = Get-FileSha256 -Path $RequirementsPath
    $desiredStamp = @(
        "python=$venvVersion"
        "requirements_sha256=$requirementsHash"
        "requirements_path=$RequirementsPath"
    ) -join "`n"

    $existingStamp = ""
    if (Test-Path $StampPath) {
        $existingStamp = Get-Content $StampPath -Raw -ErrorAction SilentlyContinue
    }

    $nuitkaAvailable = $false
    try {
        $null = & $VenvPython -m pip show nuitka 2>$null
        if ($LASTEXITCODE -eq 0) { $nuitkaAvailable = $true }
    } catch {
        $nuitkaAvailable = $false
    }

    $needsDeps = $ForceReinstallDeps -or (-not $nuitkaAvailable) -or ($existingStamp.Trim() -ne $desiredStamp.Trim())

    if ($needsDeps) {
        Write-Host "[BUILD-VENV] Installing/updating dependencies from: $RequirementsPath"
        Invoke-NativeChecked $VenvPython "-m" "pip" "install" "--upgrade" "pip"
        Invoke-NativeChecked $VenvPython "-m" "pip" "install" "-r" $RequirementsPath
        $desiredStamp | Out-File -FilePath $StampPath -Encoding utf8 -Force
    } else {
        Write-Host "[BUILD-VENV] Dependencies look current; skipping pip install."
    }

    Write-Host "[BUILD-VENV] Checking Nuitka version..."
    Invoke-NativeChecked $VenvPython "-m" "nuitka" "--version"

    return $VenvPython
}

function Rotate-Logs {
    param(
        [Parameter(Mandatory = $true)][string]$LogDir,
        [Parameter(Mandatory = $true)][string]$Filter,
        [int]$MaxLogFiles = 10
    )

    $existingLogs = @(Get-ChildItem -Path $LogDir -Filter $Filter -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
    if ($existingLogs.Count -ge $MaxLogFiles) {
        $logsToRemove = $existingLogs | Select-Object -Skip ($MaxLogFiles - 1)
        foreach ($log in $logsToRemove) {
            try { Remove-Item -Force $log.FullName } catch {}
        }
    }
}


Set-ScriptWindowMinimized -Disable:$Console

$Root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$Root = $Root.Path

$VenvDir = Join-Path $Root '.venv'
$VenvPython = Ensure-ProjectVenv -RepoRoot $Root -ForceReinstallDeps:$ReinstallVenvDeps
if ($PrepareEnvironmentOnly) {
    Write-Host "[BUILD-VENV] Selected environment is ready: $VenvPython"
    return
}

$BuildRoot = Join-Path $Root 'build'
$BuildDir = Join-Path $BuildRoot ("{0}\{1}" -f $BuildWorkspace, $BuildTarget)
$BuildOutputDir = Join-Path $BuildDir 'output'
$PackageDir = Join-Path $BuildDir 'package'
$ReleaseRoot = Join-Path $Root 'release'
$DistributionDir = Join-Path $ReleaseRoot $DistributionName
$PublishDiagnostic = ($EntryPoint -eq 'main.py') -and (-not $Console) -and ($DiagnosticArtifactName -ne '')
$DiagnosticDir = Join-Path $ReleaseRoot $DiagnosticDistributionName
$DiagnosticPackageDir = Join-Path $BuildDir 'diagnostic-package'
$LogDir = Join-Path $Root 'logs'
$BuildLayoutScript = Join-Path $Root 'tools\build_layout.ps1'
# Build Runner passes the same run ID to the worker, its reports and the
# consolidated evidence bundle. Direct-script builds retain a local timestamp.
$Timestamp = if ($env:SRPSS_BUILD_RUN_ID -match '^\d{8}_\d{6}_\d{6}$') {
    $env:SRPSS_BUILD_RUN_ID
} else {
    Get-Date -Format "yyyyMMdd_HHmmss_ffffff"
}
$LogFile = Join-Path $LogDir ("{0}_{1}.log" -f $LogStem, $Timestamp)
$NuitkaReportFile = Join-Path $LogDir ("{0}_report_{1}.xml" -f $LogStem, $Timestamp)
$FootprintReportFile = Join-Path $LogDir ("{0}_footprint_{1}.json" -f $LogStem, $Timestamp)

if (-not (Test-Path -LiteralPath $BuildLayoutScript -PathType Leaf)) {
    throw "Shared build layout helper not found: $BuildLayoutScript"
}
. $BuildLayoutScript

foreach ($RequiredBuildCommand in @(
    'Reset-SRPSSBuildDirectory',
    'Remove-SRPSSBuildDirectory',
    'Clear-SRPSSPublishedProductDirectory',
    'Publish-SRPSSDirectory',
    'Assert-SRPSSDefaultsAuthority',
    'Assert-SRPSSQmlSourceContract',
    'Assert-SRPSSQmlExternalImportContract',
    'Get-SRPSSNuitkaQmlPruneArguments',
    'Invoke-SRPSSQrcRegeneration',
    'Assert-SRPSSSourceProductAssets',
    'Assert-SRPSSPythonRuntimeDependencies',
    'Assert-SRPSSOnefileQuickPayloadContract',
    'Assert-SRPSSOnefileVisualizerShaderContract',
    'Write-SRPSSBuildFootprintReport'
)) {
    if (-not (Get-Command $RequiredBuildCommand -CommandType Function -ErrorAction SilentlyContinue)) {
        throw "Shared build layout did not load required function: $RequiredBuildCommand"
    }
}

try {
    Assert-SRPSSDefaultsAuthority -RepoRoot $Root -PythonExe $VenvPython
} catch {
    throw "Defaults authority preflight failed: $($_.Exception.Message)"
}

try {
    Assert-SRPSSQmlSourceContract -RepoRoot $Root -PythonExe $VenvPython
} catch {
    throw "QML source contract preflight failed: $($_.Exception.Message)"
}

try {
    Invoke-SRPSSQrcRegeneration -RepoRoot $Root -PythonExe $VenvPython
} catch {
    throw "QRC resource preflight failed: $($_.Exception.Message)"
}

try {
    $SourceAssetSummary = Assert-SRPSSSourceProductAssets -RepoRoot $Root
    Write-Host (
        "[BUILD] Source product assets: Themes={0}, older Settings themes={1}, older Widget themes={2}, Visualizer presets={3}, Quick payload files={4}" -f `
            $SourceAssetSummary.AppearanceThemes, `
            $SourceAssetSummary.SettingsThemes, `
            $SourceAssetSummary.WidgetThemes, `
            $SourceAssetSummary.VisualizerPresets, `
            $SourceAssetSummary.QuickPayloadFiles
    )
} catch {
    throw "Product asset preflight failed: $($_.Exception.Message)"
}

try {
    Assert-SRPSSPythonRuntimeDependencies -PythonExe $VenvPython
} catch {
    throw "Runtime dependency preflight failed: $($_.Exception.Message)"
}

try {
    Clear-SRPSSPublishedProductDirectory -Path $DistributionDir -ReleaseRoot $ReleaseRoot
    Write-Host "[BUILD] Cleared previous published payload before compilation: $DistributionDir"
    if ($PublishDiagnostic) {
        Clear-SRPSSPublishedProductDirectory -Path $DiagnosticDir -ReleaseRoot $ReleaseRoot
        Write-Host "[BUILD] Cleared previous diagnostic payload before compilation: $DiagnosticDir"
    }
} catch {
    throw "Existing published payload is locked; aborting before compilation: $($_.Exception.Message)"
}

Reset-SRPSSBuildDirectory -Path $BuildDir -BuildRoot $BuildRoot | Out-Null
New-Item -ItemType Directory -Force -Path $BuildOutputDir | Out-Null
New-Item -ItemType Directory -Force -Path $ReleaseRoot | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Rotate-Logs -LogDir $LogDir -Filter ("{0}_*.log" -f $LogStem)
Rotate-Logs -LogDir $LogDir -Filter ("{0}_report_*.xml" -f $LogStem)
Rotate-Logs -LogDir $LogDir -Filter ("{0}_footprint_*.json" -f $LogStem)

$Icon = $null
$PreferredIcon = Join-Path $Root 'SRPSS.ico'
if (Test-Path $PreferredIcon) {
    $Icon = Get-Item $PreferredIcon
} else {
    $Icon = Get-ChildItem -Path $Root -Filter *.ico -File -ErrorAction SilentlyContinue | Select-Object -First 1
}
if ($Icon) { Write-Host "[BUILD-VENV] Using icon: $($Icon.FullName)" }

$Version = ""
$Company = ""
$Description = ""
$ProductName = ""

try {
    Push-Location $Root
    try {
        $RawInfo = & $VenvPython -c "from versioning import APP_VERSION, APP_COMPANY, APP_DESCRIPTION, APP_NAME; print('||'.join((APP_VERSION, APP_COMPANY, APP_DESCRIPTION, APP_NAME)))"
    } finally {
        Pop-Location
    }

    if ($RawInfo) {
        $parts = $RawInfo -split '\|\|'
        if ($parts.Length -ge 1) { $Version = $parts[0].Trim() }
        if ($parts.Length -ge 2) { $Company = $parts[1].Trim() }
        if ($parts.Length -ge 3) { $Description = $parts[2].Trim() }
        if ($parts.Length -ge 4) { $ProductName = $parts[3].Trim() }
    }

    if ($Version) { Write-Host "[BUILD-VENV] Version: $Version" } else { Write-Host "[BUILD-VENV] Version: (unknown)" }
} catch {
    Write-Host "[BUILD-VENV] Version/metadata unavailable: $($_.Exception.Message)"
}

if (-not $ProductName) { $ProductName = "ShittyRandomPhotoScreenSaver" }
if (-not $Description) { $Description = "ShittyRandomPhotoScreenSaver" }
if ($ProductNameOverride) { $ProductName = $ProductNameOverride }
if ($DescriptionOverride) { $Description = $DescriptionOverride }

$EntryPath = Join-Path $Root $EntryPoint
if (-not (Test-Path $EntryPath)) { throw "Entry point not found: $EntryPath" }

if ($Console) {
    if ($AppName -eq "SRPSS_Screensaver") { $AppName = "SRPSS_Screensaver_debug" }
}

$consoleArg = "--windows-console-mode=disable"
if ($Console) { $consoleArg = "--windows-console-mode=force" }

# Hash the exact runtime source inputs before the expensive compile. Fixed
# onefile cache roots allowed different snapshots with the same product version
# to collide; each distinct source payload now owns its extraction directory.
$FrozenAudit = Join-Path $Root 'tools\frozen_build_audit.py'
$NativeCoreArguments = @(Get-SRPSSNativeCoreNuitkaArguments -RepoRoot $Root)
$SourceFingerprint = (& $VenvPython $FrozenAudit fingerprint --root $Root | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $SourceFingerprint -notmatch '^[a-f0-9]{20}$') {
    throw 'Could not establish frozen source identity before Nuitka compilation.'
}
Write-Host "[BUILD-VENV] Frozen source identity: $SourceFingerprint"

$argsList = @(
    "-m", "nuitka",
    "--msvc=latest",
    # Unattended builds (Build Runner logs the worker without a console; GitHub runners) cannot answer Nuitka's
    # one-time Dependency Walker download prompt, whose non-interactive default "no" is a FATAL for standalone
    # Windows builds (GitHub Remote, 8 Nov 2026). An already cached copy is reused unchanged.
    "--assume-yes-for-downloads",
    "--jobs=4",
    "--onefile",
    "--standalone",
    "--remove-output",
    $consoleArg,
    "--output-dir=$BuildOutputDir",
    "--output-filename=$AppName",
    "--report=$NuitkaReportFile",
    "--enable-plugin=pyside6",
    "--include-data-dir=presets=presets",
    "--include-data-dir=themes=themes",
    "--include-data-files=resources/tutuogg.ogg=resources/tutuogg.ogg",
    "--include-data-files=resources/jedimodeyall.mp3=resources/jedimodeyall.mp3",
    "--include-data-dir=assets/textures/waveform_floor=assets/textures/waveform_floor",
    "--include-data-dir=assets/production/studio_clips=assets/production/studio_clips",
    "--include-data-dir=ui/studio/qml=ui/studio/qml",
    "--include-data-files=SRPSS.ico=SRPSS.ico",
    "--include-data-dir=widgets/spotify_visualizer/shaders=widgets/spotify_visualizer/shaders",
    "--include-data-dir=rendering/quick/qml=rendering/quick/qml",
    "--include-package=rendering.quick",
    "--include-package=ui.tabs",
    "--include-package=ui.studio",
    "--include-package=widgets.spotify_visualizer",
    "--include-package=core.visualizer_engine",
    "--include-package=rendering.gl_programs",
    "--include-package=OpenGL",
    "--include-package=pyaudiowpatch",
    "--include-package=sounddevice",
    "--include-qt-plugins=multimedia",
    "--include-qt-plugins=qml",
    "--include-module=PySide6.QtMultimedia",
    "--include-module=PySide6.QtQuick",
    "--include-module=PySide6.QtOpenGL",
    "--include-module=PySide6.QtQml",
    "--include-data-files=ui/resources/assets.rcc=ui/resources/assets.rcc",
    "--include-data-files=ui/resources/onboarding_assets.rcc=ui/resources/onboarding_assets.rcc",
    "--include-module=winrt.windows.media.control",
    "--include-module=winrt.windows.storage.streams",
    "--include-module=winrt.windows.foundation",
    "--include-module=winrt.windows.foundation.collections",
    "--noinclude-default-mode=error",
    "--onefile-tempdir-spec={CACHE_DIR}/SRPSS/$OnefileCacheName/$SourceFingerprint"
)

$argsList += @(Get-SRPSSNuitkaQmlPruneArguments -RepoRoot $Root)
$argsList += $NativeCoreArguments

if ($Icon) {
    $argsList += @("--windows-icon-from-ico=$($Icon.FullName)")
    # With an icon, the PySide6 plugin makes every first PySide6 import (worker processes included) import QtWidgets
    # and QtGui; this user plugin removes that hook (tools/nuitka_worker_qt_plugin.py, R-176).
    $argsList += "--user-plugin=$(Join-Path $Root 'tools\nuitka_worker_qt_plugin.py')"
}
if ($Version) {
    $argsList += "--product-version=$Version"
    $argsList += "--file-version=$Version"
}
if ($Company) { $argsList += "--company-name=$Company" }
if ($Description) { $argsList += "--file-description=$Description" }
if ($ProductName) { $argsList += "--product-name=$ProductName" }

$argsList += $EntryPath

Write-Host "[BUILD-VENV] Starting Nuitka..."
Write-Host ("`"$VenvPython`" " + ($argsList -join ' '))

$CompilerTempDir = Join-Path $BuildDir 'compiler-temp'
New-Item -ItemType Directory -Force -Path $CompilerTempDir | Out-Null

# Keep GCC/ld response files out of C:\WINDOWS\TEMP. This is deliberately
# local to the worker so it does not depend on a newer build_layout.ps1.
$PreviousCompilerTempEnvironment = [ordered]@{}
foreach ($EnvironmentName in @('TEMP', 'TMP', 'TMPDIR')) {
    $PreviousCompilerTempEnvironment[$EnvironmentName] =
        [System.Environment]::GetEnvironmentVariable(
            $EnvironmentName,
            [System.EnvironmentVariableTarget]::Process
        )
    [System.Environment]::SetEnvironmentVariable(
        $EnvironmentName,
        $CompilerTempDir,
        [System.EnvironmentVariableTarget]::Process
    )
}
Write-Host "[BUILD-VENV] Compiler temporary directory: $CompilerTempDir"

$BuildExit = 1
try {
    Push-Location $Root
    try {
        & $VenvPython @argsList *>&1 | Tee-Object -FilePath $LogFile
        $BuildExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} finally {
    foreach ($EnvironmentName in @('TEMP', 'TMP', 'TMPDIR')) {
        [System.Environment]::SetEnvironmentVariable(
            $EnvironmentName,
            $PreviousCompilerTempEnvironment[$EnvironmentName],
            [System.EnvironmentVariableTarget]::Process
        )
    }
}

if ($BuildExit -ne 0) {
    Write-Host "[BUILD-VENV] Build failed with exit code $BuildExit. See log: $LogFile"
    exit $BuildExit
}

$Exe = Get-ChildItem -Path $BuildOutputDir -Recurse -Filter "$AppName.exe" -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $Exe) {
    Write-Host "[BUILD-VENV] Build failed or no executable produced. See log: $LogFile"
    exit 1
}

# Fail closed if Nuitka dropped a required code module or sources changed during
# compilation. An absent action must never be accepted as a successful build.
$FrozenReceipt = Join-Path $LogDir ("{0}_frozen_audit_{1}.json" -f $LogStem, $Timestamp)
& $VenvPython $FrozenAudit verify --root $Root --report $NuitkaReportFile --expected $SourceFingerprint --artifact $Exe.FullName --receipt $FrozenReceipt
if ($LASTEXITCODE -ne 0) { throw 'Frozen module/source audit failed; refusing to publish a potentially incomplete screensaver.' }
& $VenvPython (Join-Path $Root 'tools\windows_product_native_probe.py') --root $Root --target screensaver --artifact $Exe.FullName --report (Join-Path $LogDir ("{0}_native_product_{1}.json" -f $LogStem, $Timestamp))
if ($LASTEXITCODE -ne 0) { throw 'Actual screensaver native import failed; refusing publication.' }

# A onefile payload embeds data; validate the source-derived Quick/QML and
# visualizer declarations instead of looking for an adjacent dist directory
# that Nuitka removes after assembly.
try {
    $EmbeddedQuickPayload = @(
        Assert-SRPSSOnefileQuickPayloadContract `
            -RepoRoot $Root `
            -NuitkaArguments $argsList
    )
    $EmbeddedShaders = @(
        Assert-SRPSSOnefileVisualizerShaderContract `
            -RepoRoot $Root `
            -NuitkaArguments $argsList
    )
    Write-Host "[BUILD-VENV] Qt Quick/QML payload declared for onefile embedding: $($EmbeddedQuickPayload.Count) files"
    Write-Host "[BUILD-VENV] Visualizer shaders declared for onefile embedding: $($EmbeddedShaders -join ', ')"
} catch {
    Write-Host "[BUILD-VENV] Quick/shader contract validation failed - $($_.Exception.Message)"
    exit 1
}

$scrPath = [System.IO.Path]::ChangeExtension($Exe.FullName, ".scr")

try {
    if (Test-Path $scrPath) { Remove-Item -Force -Path $scrPath }
} catch {
    Write-Host "[BUILD-VENV] Warning: failed to delete existing SCR $scrPath"
}

try {
    if ($KeepExe) {
        Copy-Item -Force -Path $Exe.FullName -Destination $scrPath
        $primaryArtifact = Get-Item $scrPath
        Write-Host "[BUILD-VENV] SCR copy created; original EXE retained due to -KeepExe."
    } else {
        Move-Item -Force -Path $Exe.FullName -Destination $scrPath
        $primaryArtifact = Get-Item $scrPath
    }
} catch {
    Write-Host "[BUILD-VENV] Error: failed to create SCR at $scrPath"
    exit 1
}

if (Test-Path -LiteralPath $PackageDir) {
    Remove-Item -LiteralPath $PackageDir -Recurse -Force
}
New-Item -ItemType Directory -Path $PackageDir | Out-Null
Copy-Item -LiteralPath $primaryArtifact.FullName -Destination $PackageDir -Force
if (
    $KeepExe -and
    ($primaryArtifact.Extension -ieq ".scr") -and
    (Test-Path -LiteralPath $Exe.FullName -PathType Leaf)
) {
    Copy-Item -LiteralPath $Exe.FullName -Destination $PackageDir -Force
}

# Third-party notices: a plain third_party_notices folder beside the SCR in the package (the installer puts it in
# {app}), written from this build's own Nuitka report (Docs/Guides/Third_Party_Notices.md). No installer page or UI.
Push-Location $Root
try {
    & $VenvPython (Join-Path $Root 'tools\third_party_notices.py') --report $NuitkaReportFile --product-root $PackageDir
    $NoticesExit = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($NoticesExit -ne 0) {
    Write-Host "[BUILD-VENV] Third-party notices refused this build (see the [NOTICES] line above)."
    exit 1
}

$packagedPrimaryPath = Join-Path $PackageDir $primaryArtifact.Name
$loggingCfgPath = [System.IO.Path]::ChangeExtension($packagedPrimaryPath, ".logging.cfg")
try {
    if ($Console) {
        "1" | Out-File -FilePath $loggingCfgPath -Encoding utf8 -Force
    } else {
        if (Test-Path $loggingCfgPath) { Remove-Item -Force -Path $loggingCfgPath -ErrorAction SilentlyContinue }
    }
} catch {
    Write-Host "[BUILD-VENV] Warning: Failed to manage logging config file: $loggingCfgPath"
}

try {
    $publishedDir = Publish-SRPSSDirectory `
        -SourcePath $PackageDir `
        -TargetPath $DistributionDir `
        -ReleaseRoot $ReleaseRoot `
        -RequiredRelativePaths @($primaryArtifact.Name)
    $primaryArtifact = Get-Item -LiteralPath (Join-Path $publishedDir $primaryArtifact.Name)

    foreach ($legacyPath in @(
        (Join-Path $ReleaseRoot "$AppName.exe"),
        (Join-Path $ReleaseRoot "$AppName.scr"),
        (Join-Path $ReleaseRoot "$AppName.logging.cfg"),
        (Join-Path $ReleaseRoot 'main.build'),
        (Join-Path $ReleaseRoot 'main.dist'),
        (Join-Path $ReleaseRoot 'main.onefile-build')
    )) {
        Remove-SRPSSLegacyReleasePath -Path $legacyPath -ReleaseRoot $ReleaseRoot
    }
} catch {
    Write-Host "[BUILD-VENV] Error: failed to publish screensaver payload - $($_.Exception.Message)"
    exit 1
}

$diagnosticArtifact = $null
if ($PublishDiagnostic) {
    try {
        if (Test-Path -LiteralPath $DiagnosticPackageDir) {
            Remove-Item -LiteralPath $DiagnosticPackageDir -Recurse -Force
        }
        New-Item -ItemType Directory -Path $DiagnosticPackageDir | Out-Null
        $diagnosticName = "$DiagnosticArtifactName$($primaryArtifact.Extension)"
        Copy-Item -LiteralPath $primaryArtifact.FullName -Destination (Join-Path $DiagnosticPackageDir $diagnosticName) -Force
        $publishedDiagnosticDir = Publish-SRPSSDirectory `
            -SourcePath $DiagnosticPackageDir `
            -TargetPath $DiagnosticDir `
            -ReleaseRoot $ReleaseRoot `
            -RequiredRelativePaths @($diagnosticName)
        $diagnosticArtifact = Get-Item -LiteralPath (Join-Path $publishedDiagnosticDir $diagnosticName)
        if ((Get-FileSha256 -Path $diagnosticArtifact.FullName) -ne (Get-FileSha256 -Path $primaryArtifact.FullName)) {
            throw "the published diagnostic file differs from the compiled binary"
        }
        Write-Host "[BUILD-VENV] Diagnostic artifact (same binary, selected by its name): $($diagnosticArtifact.FullName)"
    } catch {
        Write-Host "[BUILD-VENV] Error: failed to publish the diagnostic artifact - $($_.Exception.Message)"
        exit 1
    }
}

try {
    Write-SRPSSBuildFootprintReport `
        -RepoRoot $Root `
        -ProductName $DistributionName `
        -PublishedRoot $DistributionDir `
        -PrimaryArtifact $primaryArtifact.FullName `
        -NuitkaReportPath $NuitkaReportFile `
        -OutputPath $FootprintReportFile | Out-Null
} catch {
    Write-Host "[BUILD-VENV] Error: failed to write build footprint evidence - $($_.Exception.Message)"
    exit 1
}

try {
    Remove-SRPSSBuildDirectory -Path $BuildDir -BuildRoot $BuildRoot
    Write-Host "[BUILD-VENV] Cleaned build directory: $BuildDir"
} catch {
    Write-Host "[BUILD-VENV] Warning: Failed to delete build directory $BuildDir - $_"
}

Write-Host "[BUILD-VENV] Build success: $($primaryArtifact.FullName)"
if ($diagnosticArtifact) { Write-Host "[BUILD-VENV] Diagnostic: $($diagnosticArtifact.FullName)" }
Write-Host "[BUILD-VENV] Release directory: $DistributionDir"
Write-Host "[BUILD-VENV] Log: $LogFile"
Write-Host "[BUILD-VENV] Nuitka report: $NuitkaReportFile"
Write-Host "[BUILD-VENV] Footprint report: $FootprintReportFile"
Write-Host "[BUILD-VENV] Venv: $VenvDir"
