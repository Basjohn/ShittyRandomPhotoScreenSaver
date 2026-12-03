<#
.SYNOPSIS
    Build the SRPSS Linux product from Windows without WSL, Hyper-V or Docker.

.DESCRIPTION
    The build runs on a GitHub-hosted Ubuntu runner (.github/workflows/linux-build.yml);
    this script triggers it for a pushed branch, follows it, and downloads the
    resulting profile-specific tarball into -OutDir. -Profile dashboard builds main_dashboard.py; the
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
    param([string]$Exe, [string[]]$Arguments)
    $output = & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
    return $output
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
        & git cat-file -e "$Commit^{commit}" 2>$null
        if ($LASTEXITCODE -ne 0) { throw "Commit $Commit is not present locally" }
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
    $entrypoint = if ($Profile -eq 'dashboard') { 'main_dashboard.py' } else { 'main.py' }
    $sourceWorkflow = (& git show "$($remoteSha):.github/workflows/linux-build.yml" 2>$null | Out-String)
    $workflowReadExit = $LASTEXITCODE
    $sourceBuilder = (& git show "$($remoteSha):tools/linux_build.py" 2>$null | Out-String)
    $builderReadExit = $LASTEXITCODE
    $hasProductWorkflow = ($workflowReadExit -eq 0 -and
        $sourceWorkflow.Contains('native_run_id:') -and
        $sourceWorkflow.Contains('--profile "$BUILD_PROFILE"') -and
        $sourceWorkflow.Contains($artifact) -and $sourceWorkflow.Contains($pattern))
    $hasProductBuilder = ($builderReadExit -eq 0 -and
        $sourceBuilder.Contains($entrypoint) -and
        $sourceBuilder.Contains("srpss-$Profile") -and
        $sourceBuilder.Contains('--profile') -and
        $sourceBuilder.Contains('PROFILES'))
    if (-not $hasProductWorkflow -or -not $hasProductBuilder) {
        throw "[LINUX-BUILD] Product '$Profile' unavailable at pushed commit $remoteSha (branch $Branch). Push the updated Linux workflow and builder, then rerun against that commit. No workflow was started."
    }
    Write-Host "[LINUX-BUILD] Pinned GitHub commit has the $Profile workflow and builder: $remoteSha"

    & gh workflow view $Workflow *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Linux workflow dispatch unavailable: $Workflow must be registered on the default branch."
    }
    $token = 'srpss-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '-' + $Profile
    $dispatchArgs = @('workflow', 'run', $Workflow, '--ref', $Branch, '-f', "native_run_id=$NativeRunId",
                      '-f', "commit=$remoteSha", '-f', "token=$token", '-f', "profile=$Profile")
    Write-Host "[LINUX-BUILD] Dispatching $Workflow on $Branch at $remoteSha (run token $token)"
    Invoke-Checked gh $dispatchArgs | Out-Null

    Write-Host '[LINUX-BUILD] Waiting for the run to appear...'
    $runId = $null
    for ($attempt = 0; $attempt -lt 30 -and -not $runId; $attempt++) {
        Start-Sleep -Seconds 4
        $runs = Invoke-Checked gh @('run', 'list', '--workflow', $Workflow, '--event', 'workflow_dispatch',
            '--limit', '20', '--json', 'databaseId,displayTitle') | ConvertFrom-Json
        $runId = ($runs | Where-Object { $_.displayTitle -like "*$token*" } | Select-Object -First 1).databaseId
    }
    if (-not $runId) { throw 'The workflow run did not appear. Check the Actions tab on GitHub.' }

    Write-Host "[LINUX-BUILD] Following run $runId (typically 30-60 minutes; Ctrl+C leaves it running on GitHub)"
    & gh run watch $runId --exit-status
    if ($LASTEXITCODE -ne 0) { throw "Linux build run $runId failed: gh run view $runId --log-failed" }

    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $staging = Join-Path $OutDir ('.linux-download-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $staging | Out-Null
    try {
        Invoke-Checked gh @('run', 'download', $runId, '--name', $artifact, '--dir', $staging) | Out-Null
        $files = @(Get-ChildItem -LiteralPath $staging -Filter $pattern -File)
        if ($files.Count -ne 1 -or $files[0].Length -le 0) {
            throw "Expected one nonempty $pattern from GitHub artifact $artifact, found $($files.Count)"
        }
        $destination = Join-Path $OutDir $files[0].Name
        Move-Item -LiteralPath $files[0].FullName -Destination $destination -Force
        Write-Host "[LINUX-BUILD] $destination"
    } finally {
        Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host '[LINUX-BUILD] On Linux: tar xzf <archive> && ./SRPSS-*/install.sh'
} finally {
    Pop-Location
}
