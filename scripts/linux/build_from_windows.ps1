<#
.SYNOPSIS
    Build the SRPSS Linux product from Windows without WSL, Hyper-V or Docker.

.DESCRIPTION
    The build runs on a GitHub-hosted Ubuntu runner (.github/workflows/linux-build.yml);
    this script triggers it for a pushed branch, follows it, and downloads the
    resulting profile-specific tarball into -OutDir, its DEB into -OutDir\deb-debian13 and its AppImage into
    -OutDir\appimage. The three arrive together or not at all; their receipts go to
    .artifacts\evidence\build\linux_packages. -Profile dashboard builds main_dashboard.py; the
    default -Profile screensaver builds main.py.

    Requirements: the GitHub CLI (`winget install GitHub.cli`, then `gh auth login`)
    and the branch pushed to GitHub. Nothing is built or virtualised locally.

    Dispatches the registered workflow with an explicit accepted native run ID.

.EXAMPLE
    .\scripts\linux\build_from_windows.ps1 -NativeRunId 123456789 -Profile dashboard
#>
[CmdletBinding()]
param(
    [string]$Branch = '',
    [string]$OutDir = '',
    [string]$Commit = '',
    [Parameter(Mandatory = $true)][ValidatePattern('^[1-9][0-9]*$')][string]$NativeRunId,
    [ValidateSet('screensaver', 'dashboard')][string]$Profile = 'screensaver'
)

$ErrorActionPreference = 'Stop'
$Root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
if (-not $OutDir) { $OutDir = Join-Path $Root 'release\linux' }
$Workflow = 'linux-build.yml'

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments,
          [ValidateRange(0.001, 3600.0)][double]$TimeoutSeconds = 60)
    $start = [System.Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $Exe
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.WorkingDirectory = (Get-Location).Path
    foreach ($argument in $Arguments) { $start.ArgumentList.Add($argument) }
    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $start
    $elapsed = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        if (-not $process.Start()) { throw "Could not start $Exe" }
        # Drain both streams concurrently: either can fill while the command is running.
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        $milliseconds = [int][Math]::Ceiling($TimeoutSeconds * 1000)
        $remaining = [int][Math]::Max(0, $milliseconds - $elapsed.ElapsedMilliseconds)
        $exited = $process.WaitForExit($remaining)
        $remaining = [int][Math]::Max(0, $milliseconds - $elapsed.ElapsedMilliseconds)
        $drained = $false
        if ($exited) {
            $drained = [System.Threading.Tasks.Task]::WhenAll(
                [System.Threading.Tasks.Task[]]@($stdout, $stderr)).Wait($remaining)
        }
        if (-not $exited -or -not $drained) {
            $cleanup = 'process tree terminated'
            try {
                if ($IsWindows) {
                    # .NET Kill(true) can leave descendants of a venv launcher alive on Windows.
                    # Use the platform tree owner against only this invocation's PID, with a separate cleanup bound.
                    $killStart = [System.Diagnostics.ProcessStartInfo]::new()
                    $killStart.FileName = Join-Path ([Environment]::GetFolderPath('System')) 'taskkill.exe'
                    $killStart.UseShellExecute = $false
                    $killStart.CreateNoWindow = $true
                    $killStart.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
                    $killStart.RedirectStandardOutput = $true
                    $killStart.RedirectStandardError = $true
                    foreach ($argument in @('/PID', [string]$process.Id, '/T', '/F')) { $killStart.ArgumentList.Add($argument) }
                    $terminator = [System.Diagnostics.Process]::new()
                    $terminator.StartInfo = $killStart
                    try {
                        if (-not $terminator.Start()) { throw 'taskkill did not start' }
                        $killOut = $terminator.StandardOutput.ReadToEndAsync()
                        $killErr = $terminator.StandardError.ReadToEndAsync()
                        if (-not $terminator.WaitForExit(5000)) {
                            $terminator.Kill($true)
                            throw 'taskkill timed out after 5 seconds'
                        }
                        if (-not [System.Threading.Tasks.Task]::WhenAll(
                                [System.Threading.Tasks.Task[]]@($killOut, $killErr)).Wait(1000)) {
                            throw 'taskkill output did not close'
                        }
                        if ($terminator.ExitCode -ne 0) { throw "taskkill failed: $($killErr.GetAwaiter().GetResult())" }
                    } finally { $terminator.Dispose() }
                } else {
                    $process.Kill($true)
                }
                if (-not $process.WaitForExit(5000)) { throw 'owned process survived tree termination' }
            } catch {
                $cleanup = "PROCESS-TREE CLEANUP FAILED: $_; inspect owned PID $($process.Id)"
            }
            throw "$Exe timed out after $TimeoutSeconds seconds; $cleanup. Arguments: $($Arguments -join ' ')"
        }
        $output = $stdout.GetAwaiter().GetResult()
        $errors = $stderr.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0) {
            throw "$Exe $($Arguments -join ' ') failed with exit code $($process.ExitCode): $errors $output"
        }
        if ($errors) { Write-Host $errors.TrimEnd() }
        return $output
    } finally {
        $process.Dispose()
    }
}

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw 'GitHub CLI (gh) not found. Install it with: winget install GitHub.cli ; then run: gh auth login'
}
Invoke-Checked gh @('auth', 'status') | Out-Null

Push-Location $Root
try {
    if (-not $Branch) { $Branch = (Invoke-Checked git @('rev-parse', '--abbrev-ref', 'HEAD')).Trim() }
    $localSha = (Invoke-Checked git @('rev-parse', 'HEAD')).Trim()
    $currentBranch = (Invoke-Checked git @('rev-parse', '--abbrev-ref', 'HEAD')).Trim()
    if ($Commit) {
        # GitHub Remote already pinned and checked the pushed SHA. Avoid concurrent git fetch ref locks when
        # the user selects both Linux profiles; the two workers share this same checkout.
        if ($Commit -notmatch '^[0-9a-f]{40}$') { throw "-Commit must be a full 40-character SHA: $Commit" }
        Invoke-Checked git @('cat-file', '-e', "$Commit^{commit}") | Out-Null
        $head = @(Invoke-Checked git @('ls-remote', '--heads', 'origin', $Branch))
        if (-not $head) { throw "origin/$Branch does not exist (push the branch first)" }
        $remoteSha = $Commit
        Write-Host "[LINUX-BUILD] Building the requested commit $Commit ($Profile)"
    } else {
        Invoke-Checked git @('fetch', 'origin', $Branch) | Out-Null
        $remoteSha = (Invoke-Checked git @('rev-parse', "origin/$Branch")).Trim()
    }
    if (-not $Commit -and $currentBranch -eq $Branch -and $localSha -ne $remoteSha) {
        Write-Warning "Local $Branch ($localSha) differs from origin/$Branch ($remoteSha); GitHub builds the pushed commit."
    }

    # GitHub Actions builds the pushed commit, not the locally edited files driving this launcher.
    # Verify the pinned workflow and builder before dispatching.
    $artifact = if ($Profile -eq 'dashboard') { 'srpss-linux-dashboard' } else { 'srpss-linux-screensaver' }
    $pattern = if ($Profile -eq 'dashboard') { 'SRPSS-*-linux-dashboard-x86_64.tar.gz' } else { 'SRPSS-*-linux-screensaver-x86_64.tar.gz' }
    # The DEB and AppImage of the same run: artifact, file pattern and the -OutDir subfolder each lands in.
    $packages = @(
        @{ Artifact = "$artifact-deb"; Pattern = "srpss-$($Profile)_*_amd64.deb"; Folder = 'deb-debian13' },
        @{ Artifact = "$artifact-appimage"; Pattern = "SRPSS-*-linux-$Profile-x86_64.AppImage"; Folder = 'appimage' }
    )
    $entrypoint = if ($Profile -eq 'dashboard') { 'main_dashboard.py' } else { 'main.py' }
    $sourceWorkflow = Invoke-Checked git @('show', "$($remoteSha):.github/workflows/linux-build.yml")
    $sourceBuilder = Invoke-Checked git @('show', "$($remoteSha):tools/linux_build.py")
    $hasProductWorkflow = (
        $sourceWorkflow.Contains('native_run_id:') -and
        $sourceWorkflow.Contains('--profile "$BUILD_PROFILE"') -and
        $sourceWorkflow.Contains($artifact) -and $sourceWorkflow.Contains($pattern) -and
        $sourceWorkflow.Contains("'$artifact-deb'") -and $sourceWorkflow.Contains("'$artifact-appimage'"))
    $hasProductBuilder = (
        $sourceBuilder.Contains($entrypoint) -and
        $sourceBuilder.Contains("srpss-$Profile") -and
        $sourceBuilder.Contains('--profile') -and
        $sourceBuilder.Contains('PROFILES'))
    if (-not $hasProductWorkflow -or -not $hasProductBuilder) {
        throw "[LINUX-BUILD] Product '$Profile' unavailable at pushed commit $remoteSha (branch $Branch). Push the updated Linux workflow and builder, then rerun against that commit. No workflow was started."
    }
    Write-Host "[LINUX-BUILD] Pinned GitHub commit has the $Profile workflow and builder: $remoteSha"

    Invoke-Checked gh @('workflow', 'view', $Workflow) | Out-Null
    $token = 'srpss-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + $Profile
    $dispatchArgs = @('workflow', 'run', $Workflow, '--ref', $Branch, '-f', "native_run_id=$NativeRunId",
                      '-f', "commit=$remoteSha", '-f', "token=$token", '-f', "profile=$Profile")
    Write-Host "[LINUX-BUILD] Dispatching $Workflow on $Branch at $remoteSha (run token $token)"
    Invoke-Checked gh $dispatchArgs | Out-Null

    Write-Host '[LINUX-BUILD] Waiting for the run to appear...'
    $runId = $null
    $discovery = [System.Diagnostics.Stopwatch]::StartNew()
    while (-not $runId -and $discovery.Elapsed.TotalSeconds -lt 120) {
        $remaining = 120 - $discovery.Elapsed.TotalSeconds
        $runs = Invoke-Checked gh @('run', 'list', '--workflow', $Workflow, '--event', 'workflow_dispatch',
            '--limit', '20', '--json', 'databaseId,displayTitle') -TimeoutSeconds ([Math]::Min(60, $remaining)) | ConvertFrom-Json
        $runId = ($runs | Where-Object { $_.displayTitle -like "*$token*" } | Select-Object -First 1).databaseId
        if (-not $runId) {
            $remaining = 120 - $discovery.Elapsed.TotalSeconds
            if ($remaining -gt 0) { Start-Sleep -Milliseconds ([int][Math]::Min(4000, $remaining * 1000)) }
        }
    }
    if (-not $runId) { throw "Run visibility pending after the discovery budget; do not redispatch. Commit $remoteSha, token $token. Check the Actions tab before retrying." }

    Write-Host "[LINUX-BUILD] Following run $runId (typically 30-60 minutes; Ctrl+C leaves it running on GitHub)"
    # Long packaging runs need sparse status checks; admission was already acknowledged above.
    & gh run watch $runId --exit-status --interval 60
    if ($LASTEXITCODE -ne 0) { throw "Linux build run $runId failed: gh run view $runId --log-failed" }

    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $staging = Join-Path $OutDir ('.linux-download-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $staging | Out-Null
    try {
        # Download and check all three before any moves: the tarball, DEB and AppImage arrive together or not at all.
        $arrivals = @()
        foreach ($item in @(@{ Artifact = $artifact; Pattern = $pattern; Folder = '' }) + $packages) {
            $download = Join-Path $staging $item.Artifact
            Invoke-Checked gh @('run', 'download', $runId, '--name', $item.Artifact, '--dir', $download) -TimeoutSeconds 600 | Out-Null
            $files = @(Get-ChildItem -LiteralPath $download -Filter $item.Pattern -File)
            if ($files.Count -ne 1 -or $files[0].Length -le 0) {
                throw "Expected one nonempty $($item.Pattern) from GitHub artifact $($item.Artifact), found $($files.Count); nothing was moved"
            }
            $arrivals += @{ File = $files[0]; Folder = $item.Folder; Receipts = @(Get-ChildItem -LiteralPath $download -Filter '*.json' -File) }
        }
        $version = [regex]::Match($arrivals[0].File.Name, "^SRPSS-(.+)-linux-$Profile-x86_64\.tar\.gz$").Groups[1].Value
        foreach ($name in @("srpss-$($Profile)_$($version)_amd64.deb", "SRPSS-$version-linux-$Profile-x86_64.AppImage")) {
            if (-not $version -or -not ($arrivals | Where-Object { $_.File.Name -eq $name })) {
                throw "The run's tarball, DEB and AppImage name different versions (tarball $($arrivals[0].File.Name)); nothing was moved"
            }
        }
        $label = (Get-Date -Format 'yyyyMMdd') + "_$($Profile)_$($version)_run$runId"
        $evidence = Join-Path $Root ".artifacts\evidence\build\linux_packages\$label"
        New-Item -ItemType Directory -Force -Path $evidence | Out-Null
        foreach ($arrival in $arrivals) {
            $folder = if ($arrival.Folder) { Join-Path $OutDir $arrival.Folder } else { $OutDir }
            New-Item -ItemType Directory -Force -Path $folder | Out-Null
            $destination = Join-Path $folder $arrival.File.Name
            Move-Item -LiteralPath $arrival.File.FullName -Destination $destination -Force
            foreach ($receipt in $arrival.Receipts) {
                Move-Item -LiteralPath $receipt.FullName -Destination (Join-Path $evidence $receipt.Name) -Force
            }
            Write-Host "[LINUX-BUILD] $destination"
        }
        Write-Host "[LINUX-BUILD] Package receipts: $evidence"
    } finally {
        Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host '[LINUX-BUILD] On Linux: tar xzf <archive> && ./SRPSS-*/install.sh'
} finally {
    Pop-Location
}
