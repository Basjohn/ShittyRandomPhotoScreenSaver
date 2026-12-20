"""The PowerShell launcher must validate the pinned *pushed* revision before running Dashboard."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_remote_product_capability_is_checked_before_dispatch():
    """The launcher reads the pinned pushed commit's workflow and builder, refuses a product they lack before
    anything starts, and only then dispatches that commit with the explicit native run (it pushes nothing)."""
    source = (ROOT / "scripts/linux/build_from_windows.ps1").read_text(encoding="utf-8")
    assert "[Parameter(Mandatory = $true)][ValidatePattern('^[1-9][0-9]*$')][string]$NativeRunId" in source
    preflight = source.index("# GitHub Actions builds the pushed commit")
    workflow = source.index("""git @('show', "$($remoteSha):.github/workflows/linux-build.yml")""", preflight)
    builder = source.index("""git @('show', "$($remoteSha):tools/linux_build.py")""", preflight)
    refusal = source.index("if (-not $hasProductWorkflow -or -not $hasProductBuilder)", max(workflow, builder))
    dispatch = source.index("Invoke-Checked gh $dispatchArgs", refusal)
    assert preflight < min(workflow, builder) and max(workflow, builder) < refusal < dispatch
    assert "unavailable at pushed commit" in source and "No workflow was started" in source
    assert "$sourceWorkflow.Contains('native_run_id:')" in source            # the pinned workflow takes a native run
    assert "\"native_run_id=$NativeRunId\"" in source and "\"commit=$remoteSha\"" in source
    assert "ValidateSet('dashboard')" in source and "-eq 'dashboard'" not in source
    assert "@('push'" not in source and "'tag'" not in source                 # dispatch only: no tag or branch push


def test_new_workflow_matches_dashboard_preflight_contract():
    workflow = (ROOT / ".github/workflows/linux-build.yml").read_text(encoding="utf-8")
    builder = (ROOT / "tools/linux_build.py").read_text(encoding="utf-8")
    for marker in ('--profile "$BUILD_PROFILE"', 'srpss-linux-dashboard', 'BUILD_PROFILE: dashboard'):
        assert marker in workflow
    for marker in ('main_dashboard.py', '--profile', 'PROFILES'):
        assert marker in builder
