from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import godzip_foundry_core as core  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "godzip-foundry@example.invalid")
    _git(repo, "config", "user.name", "GODZIP Foundry Tests")
    (repo / ".gitignore").write_text(
        "/.godzip_foundry/\n/deleteme/\n*.zip\n",
        encoding="utf-8",
    )
    (repo / "tracked.txt").write_text("base\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    return repo


@pytest.fixture(scope="module")
def repository_template(tmp_path_factory) -> Path:
    """Build the common committed starting point once; consumers copy all files, including .git."""
    return _repo(tmp_path_factory.mktemp("godzip-template"))


@pytest.fixture
def repo(tmp_path: Path, repository_template: Path) -> Path:
    """An independent working tree and object store at the same per-test path as before."""
    return Path(shutil.copytree(repository_template, tmp_path / "repo"))


def test_repo_local_foundry_state_is_never_archive_payload(tmp_path: Path, repo: Path) -> None:
    state = repo / ".godzip_foundry" / "settings.json"
    state.parent.mkdir()
    state.write_text('{"output_dir": "C:/example"}\n', encoding="utf-8")

    listed = {entry.path for entry in core.collect_repo_files(repo)}

    assert ".godzip_foundry/settings.json" not in listed
    with pytest.raises(core.GodzipError, match="Reserved path"):
        core.validate_repo_relpath(".godzip_foundry/settings.json")


def test_manifest_archive_records_dirty_source_and_never_implies_deletion(tmp_path: Path, repo: Path) -> None:
    source_head = core.git_head(repo)
    (repo / "tracked.txt").write_text("archive version\n", encoding="utf-8")
    (repo / "new.txt").write_text("new file\n", encoding="utf-8")
    archive = tmp_path / "GODZIP_test.zip"

    manifest = core.create_godzip(repo, ["tracked.txt", "new.txt"], archive)
    inspection = core.inspect_godzip(repo, archive)

    assert manifest["source_head"] == source_head
    assert manifest["dirty_worktree"] is True
    assert manifest["omission_means_delete"] is False
    assert inspection.relation == "same"
    assert {entry.target_path for entry in inspection.files} == {"tracked.txt", "new.txt"}
    assert all(entry.sha256 for entry in inspection.files)


def test_older_baseline_with_unrelated_new_commit_is_compatible_and_not_blocked(tmp_path: Path, repo: Path) -> None:
    (repo / "tracked.txt").write_text("archive version\n", encoding="utf-8")
    archive = tmp_path / "GODZIP_test.zip"
    core.create_godzip(repo, ["tracked.txt"], archive)

    # Advance HEAD in an unrelated path. The archive bytes are not made stale by this.
    (repo / "unrelated.txt").write_text("newer commit\n", encoding="utf-8")
    _git(repo, "add", "unrelated.txt")
    _git(repo, "commit", "-m", "unrelated advance")

    inspection = core.inspect_godzip(repo, archive)
    assert inspection.baseline_relation == "older"
    assert inspection.relation == "compatible"
    assert inspection.history_overlap_paths == []
    assert inspection.selection_requires_history_ack(["tracked.txt"]) is False

    (repo / "tracked.txt").write_text("local pre-apply\n", encoding="utf-8")
    result = core.apply_godzip(repo, inspection, ["tracked.txt"])
    assert result.replaced == 1
    assert (repo / "tracked.txt").read_text(encoding="utf-8") == "archive version\n"


def test_older_baseline_target_overlap_requires_review_and_preserves_rollback_and_debris(
    tmp_path: Path,
    repo: Path,
) -> None:
    (repo / "tracked.txt").write_text("archive version\n", encoding="utf-8")
    (repo / "new.txt").write_text("new from archive\n", encoding="utf-8")
    (repo / "obsolete.txt").write_text("move me\n", encoding="utf-8")
    archive = tmp_path / "GODZIP_test.zip"
    core.create_godzip(
        repo,
        ["tracked.txt", "new.txt"],
        archive,
        debris_entries=[{"path": "obsolete.txt", "reason": "obsolete fixture"}],
    )

    (repo / "tracked.txt").write_text("newer local version\n", encoding="utf-8")
    (repo / "advance.txt").write_text("advance HEAD\n", encoding="utf-8")
    _git(repo, "add", "tracked.txt", "advance.txt")
    _git(repo, "commit", "-m", "advance")

    inspection = core.inspect_godzip(repo, archive)
    assert inspection.baseline_relation == "older"
    assert inspection.relation == "conflict"
    assert inspection.history_overlap_paths == ["tracked.txt"]
    assert inspection.selection_requires_history_ack(["tracked.txt"]) is True
    assert inspection.selection_requires_history_ack(["new.txt"]) is False

    with pytest.raises(core.GodzipError, match="explicit review"):
        core.apply_godzip(
            repo,
            inspection,
            ["tracked.txt", "new.txt"],
            selected_debris=["obsolete.txt"],
        )

    result = core.apply_godzip(
        repo,
        inspection,
        ["tracked.txt", "new.txt"],
        selected_debris=["obsolete.txt"],
        allow_history_conflict=True,
    )

    assert (repo / "tracked.txt").read_text(encoding="utf-8") == "archive version\n"
    assert (repo / "new.txt").read_text(encoding="utf-8") == "new from archive\n"
    assert not (repo / "obsolete.txt").exists()
    assert result.backup_dir is not None
    assert (result.backup_dir / "tracked.txt").read_text(encoding="utf-8") == "newer local version\n"
    assert result.debris_dir is not None
    assert (result.debris_dir / "obsolete.txt").read_text(encoding="utf-8") == "move me\n"


def test_internal_git_subprocesses_are_hidden_on_windows(monkeypatch) -> None:
    # The module's view of the platform only: patching the shared ``os`` module's name made every Path in the
    # process a WindowsPath on Linux, and pytest's own temp-folder cleanup aborted the whole batch.
    from types import SimpleNamespace

    monkeypatch.setattr(core, "os", SimpleNamespace(name="nt"))
    kwargs = core._hidden_subprocess_kwargs()
    assert kwargs["creationflags"] & int(getattr(core.subprocess, "CREATE_NO_WINDOW", 0x08000000))




def test_created_godzip_embeds_workflow_and_hard_excludes_asset_and_reference_trees(tmp_path: Path, repo: Path) -> None:
    ui_assets = repo / "ui" / "assets"
    ui_assets.mkdir(parents=True)
    (ui_assets / "huge.bin").write_bytes(b"x" * 32)
    root_assets = repo / "assets" / "textures"
    root_assets.mkdir(parents=True)
    (root_assets / "local.png").write_bytes(b"asset")
    references = repo / "references"
    references.mkdir(parents=True)
    (references / "mock.png").write_bytes(b"reference")
    (repo / "ordinary.py").write_text("print('ok')\n", encoding="utf-8")

    listed = {entry.path for entry in core.collect_repo_files(repo)}
    assert "ordinary.py" in listed
    for excluded in ("assets/textures/local.png", "ui/assets/huge.bin", "references/mock.png"):
        assert excluded not in listed
        assert core.workflow_default_selected(excluded, "MODIFIED") is False
        assert core.is_never_transfer_payload(excluded) is True

    archive = tmp_path / "GODZIP_workflow.zip"
    core.create_godzip(repo, ["ordinary.py"], archive)
    with zipfile.ZipFile(archive, "r") as handle:
        names = set(handle.namelist())
        assert core.WORKFLOW_MEMBER in names
        workflow = handle.read(core.WORKFLOW_MEMBER).decode("utf-8")
        assert "superseding full GODZIP" in workflow
        assert "working-tree authority" in workflow
        assert "root `assets/`" in workflow
        assert "`ui/assets/`" in workflow
        assert "`references/`" in workflow
        assert "repository-only operation" in workflow
        assert "do **not** govern Codex, Claude" in workflow
        assert "local repo agents" in workflow
        assert "must not switch themselves into GODZIP mode" in workflow

    inspection = core.inspect_godzip(repo, archive)
    assert [entry.target_path for entry in inspection.files] == ["ordinary.py"]

    for excluded in ("assets/textures/local.png", "ui/assets/huge.bin", "references/mock.png"):
        with pytest.raises(core.GodzipError, match="excluded from normal GODZIP payloads"):
            core.create_godzip(repo, [excluded], tmp_path / f"forbidden-{Path(excluded).name}.zip")


def test_manifested_godzip_rejects_repository_payload_missing_from_manifest(tmp_path: Path, repo: Path) -> None:
    (repo / "ordinary.py").write_text("print('ok')\n", encoding="utf-8")
    archive = tmp_path / "GODZIP_closed_inventory.zip"
    core.create_godzip(repo, ["ordinary.py"], archive)

    with zipfile.ZipFile(archive, "a", compression=zipfile.ZIP_DEFLATED) as handle:
        handle.writestr("undeclared.txt", b"must be rejected\n")

    with pytest.raises(core.GodzipError, match="not declared in the manifest"):
        core.inspect_godzip(repo, archive)


def test_operator_themes_are_hard_excluded_even_when_explicitly_selected(tmp_path: Path, repo: Path) -> None:
    # Only test-authored dummy paths: the operator's real mutable themes are never inspected.
    settings = repo / "themes" / "Scratch.srtheme"
    widget = repo / "themes" / "widgets" / "Scratch.srwtheme"
    widget.parent.mkdir(parents=True)
    settings.write_text("scratch", encoding="utf-8")
    widget.write_text("scratch", encoding="utf-8")

    assert core.is_never_transfer_payload("themes/")
    assert core.is_never_transfer_payload("Themes/Scratch.srtheme")
    assert core.is_never_transfer_payload("themes/widgets/Scratch.srwtheme")
    assert core.workflow_default_selected("themes/Scratch.srtheme", "MODIFIED") is False
    listed = {entry.path for entry in core.collect_repo_files(repo)}
    assert not any(path.lower().startswith("themes/") for path in listed)

    with pytest.raises(core.GodzipError, match="excluded from normal GODZIP payloads"):
        core.create_godzip(repo, ["themes/Scratch.srtheme"], tmp_path / "blocked.zip")
    with pytest.raises(core.GodzipError, match="excluded from normal GODZIP payloads"):
        core.create_godzip(repo, ["themes/widgets/Scratch.srwtheme"], tmp_path / "blocked2.zip")


def test_archive_cleanup_relation_uses_core_hidden_git_path(tmp_path: Path, repo: Path) -> None:
    base = core.git_head(repo)
    (repo / "later.txt").write_text("later\n", encoding="utf-8")
    _git(repo, "add", "later.txt")
    _git(repo, "commit", "-m", "later")
    current = core.git_head(repo)

    relation, count = core.archive_source_relation(repo, base, current_head=current)
    assert relation == "behind"
    assert count == 1
    assert core.archive_source_relation(repo, current[:10], current_head=current) == ("current", 0)

def test_legacy_zip_is_unknown_age_and_has_no_implicit_debris(tmp_path: Path, repo: Path) -> None:
    archive = tmp_path / "legacy.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("tracked.txt", "legacy payload\n")

    inspection = core.inspect_godzip(repo, archive)

    assert inspection.legacy is True
    assert inspection.relation == "unknown"
    assert inspection.debris == []
    assert any("never infer deletion" in warning for warning in inspection.warnings)


def test_tool_choices_are_kept_inside_the_repo_and_survive_a_broken_file(tmp_path: Path) -> None:
    import foundry_local_state as state

    assert state.load(tmp_path, "godzip") == {}
    state.save(tmp_path, "godzip", {"folder": "D:/x"})
    state.save(tmp_path, "godzip", {"page": "run"})
    path = state.state_path(tmp_path, "godzip")
    assert path.is_relative_to(tmp_path)
    assert state.load(tmp_path, "godzip") == {"folder": "D:/x", "page": "run"}
    written = path.stat().st_mtime_ns
    state.save(tmp_path, "godzip", {"page": "run"})
    assert path.stat().st_mtime_ns == written, "nothing changed, nothing is written"
    path.write_text("{ not json", encoding="utf-8")
    assert state.load(tmp_path, "godzip") == {}


def test_reserved_godzip_metadata_can_be_moved_as_debris_but_not_replaced(tmp_path: Path, repo: Path) -> None:
    metadata = repo / ".godzip" / "manifest.json"
    metadata.parent.mkdir()
    metadata.write_text("{}\n", encoding="utf-8")

    with pytest.raises(core.GodzipError, match="Reserved path"):
        core.validate_repo_relpath(".godzip/manifest.json")

    assert core.validate_debris_relpath(".godzip/manifest.json") == ".godzip/manifest.json"
    moved_root, count = core.move_paths_to_deleteme(repo, [".godzip/manifest.json"], label="metadata")
    assert count == 1
    assert not metadata.exists()
    assert (moved_root / ".godzip" / "manifest.json").is_file()


def test_workflow_defaults_keep_docs_and_direct_tests_but_not_payload_trees() -> None:
    assert core.workflow_default_selected("Docs/Current_Plan.md") is True
    assert core.workflow_default_selected("docs/architecture.md") is True
    assert core.workflow_default_selected("tests/test_visualizer.py") is True
    assert core.workflow_default_selected("tests/fixtures/huge.bin") is False
    assert core.workflow_default_selected("tests/goldens/frame.png") is False
    assert core.workflow_default_selected("themes/settings/Dark.json") is False
    assert core.workflow_default_selected("references/visualizer/mock.png") is False
    assert core.workflow_default_selected("assets/textures/concrete.png") is False
    assert core.workflow_default_selected("images/wallpaper.jpg") is False
    assert core.workflow_default_selected("ui/assets/onboarding/hero.webp") is False
    assert core.workflow_default_selected("ui/resources/assets_rc.py") is False
    assert core.workflow_default_selected("ui/resources/onboarding_assets_rc.py", "MODIFIED") is False
    assert core.workflow_default_selected("ui/resources/assets.rcc", "MODIFIED") is False
    assert core.workflow_default_selected("ui/resources/onboarding_assets.rcc") is False
    assert core.workflow_default_selected("ui/resources/assets.rcc.provenance.json") is False
    assert core.workflow_default_selected("ui/resources/assets.py") is True
    assert core.is_generated_qrc_python("ui/resources/assets_rc.py") is True
    assert core.is_generated_qrc_python("ui/resources/onboarding_assets_rc.py") is True
    assert core.is_generated_qrc_python("ui/resources/assets.py") is False
    assert core.is_generated_qrc_artifact("ui/resources/assets.rcc") is True
    assert core.is_generated_qrc_artifact("ui/resources/onboarding_assets.rcc.provenance.json") is True
    assert core.workflow_default_selected("core/runtime.py") is True


def test_logzip_uses_direct_loose_logs_only_and_suffixes_duplicates(tmp_path: Path, repo: Path) -> None:
    logs = repo / "logs"
    logs.mkdir()
    (logs / "one.log").write_text("one\n", encoding="utf-8")
    (logs / "two.txt").write_text("two\n", encoding="utf-8")
    (logs / "old.zip").write_bytes(b"existing")
    nested = logs / "tests"
    nested.mkdir()
    (nested / "ignored.log").write_text("nested\n", encoding="utf-8")

    first = core.create_logzip(repo)
    second = core.create_logzip(repo)

    short = core.git_head(repo)[:10]
    assert first.zip_path.name == f"logs{short}.zip"
    assert second.zip_path.name == f"logs{short}2.zip"
    assert set(first.files) == {"one.log", "two.txt"}
    with zipfile.ZipFile(first.zip_path) as archive:
        assert set(archive.namelist()) == {"one.log", "two.txt"}
    assert (logs / "one.log").exists()  # LOGZIP is non-destructive.


def _remote_pair(tmp_path: Path) -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init")
    _git(seed, "config", "user.email", "godzip-foundry@example.invalid")
    _git(seed, "config", "user.name", "GODZIP Foundry Tests")
    (seed / "keep.txt").write_text("base\n", encoding="utf-8")
    (seed / "change.txt").write_text("base\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "base")
    _git(seed, "branch", "-M", "main")
    _git(seed, "remote", "add", "origin", str(remote))
    _git(seed, "push", "-u", "origin", "main")
    subprocess.run(["git", "--git-dir", str(remote), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
    local = tmp_path / "local"
    subprocess.run(["git", "clone", str(remote), str(local)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _git(local, "config", "user.email", "godzip-foundry@example.invalid")
    _git(local, "config", "user.name", "GODZIP Foundry Tests")
    return remote, seed, local


def test_pull_inspection_full_ff_and_selective_sync_are_truthful(tmp_path: Path) -> None:
    _remote, seed, local = _remote_pair(tmp_path)
    (seed / "change.txt").write_text("remote one\n", encoding="utf-8")
    (seed / "new.txt").write_text("remote new\n", encoding="utf-8")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-m", "remote change")
    _git(seed, "push")

    inspection = core.inspect_pull(local, fetch=True)
    assert inspection.relation == "behind"
    assert {item.path for item in inspection.files} == {"change.txt", "new.txt"}
    assert inspection.fast_forward_possible is True

    # Dirty worktree blocks coherent full PULL, but selective sync remains available.
    (local / "keep.txt").write_text("local dirty\n", encoding="utf-8")
    dirty_inspection = core.inspect_pull(local, fetch=False)
    with pytest.raises(core.GodzipError, match="clean worktree"):
        core.git_pull_ff_only(local, dirty_inspection)

    result = core.selective_sync_from_remote(local, dirty_inspection, ["change.txt"])
    assert result.written == 1
    assert core.git_head(local) == dirty_inspection.local_head
    assert (local / "change.txt").read_text(encoding="utf-8") == "remote one\n"
    assert (local / "keep.txt").read_text(encoding="utf-8") == "local dirty\n"

    # Restore to a clean local clone and prove full ff-only advances HEAD.
    subprocess.run(["git", "-C", str(local), "reset", "--hard", "HEAD"], check=True, stdout=subprocess.PIPE)
    subprocess.run(["git", "-C", str(local), "clean", "-fd"], check=True, stdout=subprocess.PIPE)
    clean = core.inspect_pull(local, fetch=False)
    old = core.git_head(local)
    core.git_pull_ff_only(local, clean)
    assert core.git_head(local) != old
    assert core.git_head(local) == clean.remote_head
    assert (local / "new.txt").read_text(encoding="utf-8") == "remote new\n"


def test_selective_sync_backs_up_overwritten_local_target(tmp_path: Path) -> None:
    _remote, seed, local = _remote_pair(tmp_path)
    (seed / "change.txt").write_text("remote value\n", encoding="utf-8")
    _git(seed, "add", "change.txt")
    _git(seed, "commit", "-m", "remote value")
    _git(seed, "push")
    inspection = core.inspect_pull(local, fetch=True)

    (local / "change.txt").write_text("precious local edit\n", encoding="utf-8")
    inspection = core.inspect_pull(local, fetch=False)
    selected = next(item for item in inspection.files if item.path == "change.txt")
    assert selected.local_dirty is True

    result = core.selective_sync_from_remote(local, inspection, ["change.txt"])
    assert result.backup_dir is not None
    assert (result.backup_dir / "change.txt").read_text(encoding="utf-8") == "precious local edit\n"
    assert (local / "change.txt").read_text(encoding="utf-8") == "remote value\n"


def test_commit_all_stages_untracked_modified_and_deleted(tmp_path: Path, repo: Path) -> None:
    (repo / "tracked.txt").write_text("modified\n", encoding="utf-8")
    (repo / "new.txt").write_text("new\n", encoding="utf-8")
    head = core.git_commit_all(repo, "foundry commit")
    assert head == core.git_head(repo)
    assert core.git_changes(repo) == []
    assert _git(repo, "log", "-1", "--pretty=%s") == "foundry commit"


def test_selective_sync_handles_remote_delete_reversibly(tmp_path: Path) -> None:
    _remote, seed, local = _remote_pair(tmp_path)
    (seed / "change.txt").unlink()
    _git(seed, "add", "-A")
    _git(seed, "commit", "-m", "remote delete")
    _git(seed, "push")
    inspection = core.inspect_pull(local, fetch=True)
    deleted = next(item for item in inspection.files if item.path == "change.txt")
    assert deleted.status.startswith("D")

    result = core.selective_sync_from_remote(local, inspection, ["change.txt"])
    assert not (local / "change.txt").exists()
    assert result.backup_dir is not None
    assert (result.backup_dir / "change.txt").read_text(encoding="utf-8") == "base\n"


def test_commit_then_push_updates_upstream_without_force(tmp_path: Path) -> None:
    _remote, _seed, local = _remote_pair(tmp_path)
    before = _git(local, "rev-parse", "origin/main")
    (local / "local.txt").write_text("from local\n", encoding="utf-8")
    committed = core.git_commit_all(local, "local push")
    assert committed != before
    core.git_push_current(local)
    _git(local, "fetch", "origin")
    assert _git(local, "rev-parse", "origin/main") == committed


def test_zip_candidate_discovery_filters_noise_is_shallow_and_sorts_by_mtime(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    nested = first / "nested"
    first.mkdir()
    second.mkdir()
    nested.mkdir()

    old = first / "GODZIP_old.zip"
    manifested = second / "opaque-name.zip"
    unrelated = second / "movie-release.zip"
    ignored_nested = nested / "GODZIP_nested.zip"
    with zipfile.ZipFile(old, "w") as archive:
        archive.writestr("tracked.txt", "legacy")
    with zipfile.ZipFile(manifested, "w") as archive:
        archive.writestr(
            core.MANIFEST_MEMBER,
            '{"format":"srpss-godzip","version":1,"files":[],"debris":[]}',
        )
    with zipfile.ZipFile(unrelated, "w") as archive:
        archive.writestr("episode.mkv.txt", "not this project")
    with zipfile.ZipFile(ignored_nested, "w") as archive:
        archive.writestr("tracked.txt", "nested")
    os.utime(old, (10, 10))
    os.utime(manifested, (30, 30))
    os.utime(unrelated, (40, 40))

    found = core.discover_zip_candidates(
        [first, second, tmp_path / "does-not-exist", first],
        limit=10,
    )
    assert found == [manifested.resolve(), old.resolve()]
    assert unrelated.resolve() not in found
    assert ignored_nested.resolve() not in found

    all_zips = core.discover_zip_candidates([first, second], limit=10, project_only=False)
    assert all_zips == [unrelated.resolve(), manifested.resolve(), old.resolve()]


def test_logzip_can_share_last_godzip_output_directory(tmp_path: Path, repo: Path) -> None:
    logs = repo / "logs"
    logs.mkdir()
    (logs / "run.log").write_text("hello\n", encoding="utf-8")
    out = tmp_path / "handoff"

    first = core.create_logzip(repo, output_dir=out)
    second = core.create_logzip(repo, output_dir=out)

    short = core.git_head(repo)[:10]
    assert first.zip_path == out / f"logs{short}.zip"
    assert second.zip_path == out / f"logs{short}2.zip"
    assert not (logs / first.zip_path.name).exists()


def test_local_diff_compares_complete_worktree_to_head(tmp_path: Path, repo: Path) -> None:
    head = core.git_head(repo)
    (repo / "tracked.txt").write_text("staged\n", encoding="utf-8")
    _git(repo, "add", "tracked.txt")
    # Later unstaged bytes must win over the index: the handoff is HEAD -> disk.
    (repo / "tracked.txt").write_text("later local\n", encoding="utf-8")
    (repo / "new.txt").write_text("untracked\n", encoding="utf-8")
    (repo / "delete_me.txt").write_text("base delete\n", encoding="utf-8")
    _git(repo, "add", "delete_me.txt")
    _git(repo, "commit", "-m", "tracked delete fixture")
    head = core.git_head(repo)
    (repo / "delete_me.txt").unlink()
    ignored = repo / ".godzip_foundry" / "settings.json"
    ignored.parent.mkdir(exist_ok=True)
    ignored.write_text("{}\n", encoding="utf-8")

    result = core.generate_local_diff(repo)

    assert result.baseline_head == head
    assert result.current_head == head
    assert result.current_dirty is True
    assert result.changed_files == 3
    assert result.added == 1
    assert result.modified == 1
    assert result.deleted == 1
    assert "+later local" in result.text
    assert "+staged" not in result.text
    assert "new.txt" in result.text
    assert "delete_me.txt" in result.text
    assert ".godzip_foundry/settings.json" not in result.text


def test_godzip_diff_uses_archived_dirty_bytes_and_finds_later_git_and_worktree_changes(tmp_path: Path, repo: Path) -> None:
    source_head = core.git_head(repo)
    (repo / "tracked.txt").write_text("baseline dirty\n", encoding="utf-8")
    archive = tmp_path / "GODZIP_baseline.zip"
    core.create_godzip(repo, ["tracked.txt"], archive)

    (repo / "tracked.txt").write_text("after claude\n", encoding="utf-8")
    (repo / "new_committed.py").write_text("print('new')\n", encoding="utf-8")
    _git(repo, "add", "tracked.txt", "new_committed.py")
    _git(repo, "commit", "-m", "claude work")
    (repo / "scratch.txt").write_text("uncommitted\n", encoding="utf-8")
    state = repo / ".godzip_foundry" / "settings.json"
    state.parent.mkdir(exist_ok=True)
    state.write_text("{}\n", encoding="utf-8")

    result = core.generate_godzip_diff(repo, archive)

    assert result.baseline_head == source_head
    assert result.current_head == core.git_head(repo)
    assert result.changed_files == 3
    assert result.added == 2
    assert result.modified == 1
    assert result.deleted == 0
    assert "-baseline dirty" in result.text
    assert "+after claude" in result.text
    assert "new_committed.py" in result.text
    assert "scratch.txt" in result.text
    assert ".godzip_foundry/settings.json" not in result.text


def _add_runtime_surface(repo: Path, *, windows_venv: bool = False) -> None:
    flags = [
        "--debug", "-d", "--verbose", "-v", "--perf",
        "--usage", "--handle-attribution", "--viz", "--geo", "--set", "--life", "--cache",
        "--steam", "--feeds", "--noupdates",
        "--fresh",
    ]
    (repo / "main.py").write_text(
        "def parse_screensaver_args():\n"
        f"    _filtered = {set(flags)!r}\n"
        "    return _filtered\n",
        encoding="utf-8",
    )
    (repo / "main_dashboard.py").write_text("from main import parse_screensaver_args\n", encoding="utf-8")
    (repo / "main_diagnostic.py").write_text(
        "from main import parse_screensaver_args\n", encoding="utf-8"
    )
    python_exe = (
        repo / ".venv" / "Scripts" / "python.exe"
        if windows_venv
        else core.repo_venv_python(repo)
    )
    python_exe.parent.mkdir(parents=True, exist_ok=True)
    python_exe.write_bytes(b"fixture-python")


def test_run_flag_discovery_uses_current_main_cli_surface_and_collapses_aliases(tmp_path: Path, repo: Path) -> None:
    _add_runtime_surface(repo)

    flags = core.discover_run_flags(repo)

    assert "--debug" in flags
    assert "--verbose" in flags
    assert "--gpu-timing" not in flags
    assert "--viz-diagnostics" not in flags
    assert "-d" not in flags
    assert "-v" not in flags
    assert "--viz-diag" not in flags
    assert set(core.RUN_DEFAULT_FLAGS).issubset(set(flags))


def test_run_page_offers_the_no_overscan_test_and_all_leaves_it_alone() -> None:
    from types import SimpleNamespace

    from tools import godzip_foundry

    flags = core.discover_run_flags(Path(__file__).resolve().parents[1])
    assert "--no-overscan" in flags and "--no-overscan" not in core.RUN_DEFAULT_FLAGS
    assert "overscan" in core.run_flag_description("--no-overscan")

    class Check:
        on = False

        def setChecked(self, value):
            self.on = value

    page = SimpleNamespace(flag_checks={flag: Check() for flag in flags}, _update_preview=lambda: None)
    pages = [cls for cls in vars(godzip_foundry).values() if isinstance(cls, type) and hasattr(cls, "refresh_flags")]
    pages[0].select_all(page)
    assert {flag for flag, check in page.flag_checks.items() if not check.on} == {"--no-overscan", "--smp"}


def test_run_command_defaults_to_repo_venv_and_rejects_unknown_flags(tmp_path: Path, repo: Path) -> None:
    _add_runtime_surface(repo)

    command = core.build_run_command(repo, "main.py", core.RUN_DEFAULT_FLAGS)

    assert Path(command[0]) == core.repo_venv_python(repo)
    assert Path(command[1]) == repo / "main.py"
    assert tuple(command[2:]) == core.RUN_DEFAULT_FLAGS
    with pytest.raises(core.GodzipError, match="not accepted"):
        core.build_run_command(repo, "main.py", ["--made-up-goblin-flag"])




def test_run_command_accepts_first_class_diagnostic_entrypoint(tmp_path: Path, repo: Path) -> None:
    _add_runtime_surface(repo)

    command = core.build_run_command(repo, "main_diagnostic.py", core.RUN_DEFAULT_FLAGS)

    assert Path(command[0]) == core.repo_venv_python(repo)
    assert Path(command[1]) == repo / "main_diagnostic.py"
    assert tuple(command[2:]) == core.RUN_DEFAULT_FLAGS


def test_windows_run_console_auto_closes_unless_keep_open_is_explicit(monkeypatch, tmp_path: Path, repo: Path) -> None:
    from types import SimpleNamespace

    # Build the Windows-shaped fixture before substituting the core's os facade.
    (repo / "main.py").write_text(
        "def parse_screensaver_args():\n"
        "    _filtered = {'--debug', '--fresh'}\n"
        "    return _filtered\n",
        encoding="utf-8",
    )
    (repo / "main_dashboard.py").write_text("from main import parse_screensaver_args\n", encoding="utf-8")
    python_exe = repo / ".venv" / "Scripts" / "python.exe"
    python_exe.parent.mkdir(parents=True)
    python_exe.write_bytes(b"fixture-python")

    calls: list[tuple[list[str], dict]] = []

    class FakeProcess:
        pid = 4242

    def fake_popen(command, **kwargs):
        calls.append((list(command), dict(kwargs)))
        return FakeProcess()

    monkeypatch.setattr(core, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(core.subprocess, "Popen", fake_popen)

    direct = core.launch_run_command(repo, "main.py", ["--debug"], keep_console_open=False)
    assert direct.pid == 4242
    direct_cmd, direct_kwargs = calls[-1]
    assert Path(direct_cmd[0]).as_posix().endswith(".venv/Scripts/python.exe")
    assert direct_cmd[1].endswith("main.py")
    assert direct_cmd[2:] == ["--debug"]
    assert direct_kwargs["creationflags"] == int(getattr(core.subprocess, "CREATE_NEW_CONSOLE", 0x00000010))
    assert direct_cmd[0].lower() != "cmd.exe"

    kept = core.launch_run_command(repo, "main.py", ["--fresh"], keep_console_open=True)
    assert kept.pid == 4242
    kept_cmd, kept_kwargs = calls[-1]
    assert kept_cmd[:3] == ["cmd.exe", "/d", "/k"]
    assert "--fresh" in kept_cmd[3]
    assert kept_kwargs["creationflags"] == direct_kwargs["creationflags"]


def test_run_auto_logzip_waits_for_process_exit_without_polling() -> None:
    source = (TOOLS_DIR / "godzip_foundry.py").read_text(encoding="utf-8")

    # Negative architecture bar: completion waits on the child instead of
    # introducing a recurring poller. Thread names/UI condition spelling are not
    # part of the contract.
    # SOURCE-ORACLE INVARIANT: run completion may block in its waiter, never poll.
    assert "process.wait()" in source
    assert "process.poll()" not in source
    # The archive is created through the LOGZIP destination owner (the chest
    # creator wraps core.create_logzip with retention); derive its name from the
    # owner instead of spelling it here.
    import godzip_logzip_retention as retention

    assert f"{retention.create_chest_logzip.__name__}(" in source
    assert retention.create_chest_logzip.__module__ == retention.__name__


def test_foundry_folder_open_does_not_spawn_explorer_process() -> None:
    source = (TOOLS_DIR / "godzip_foundry.py").read_text(encoding="utf-8")

    # Shell integration may be refactored; the durable contract is that Foundry
    # does not launch a second explorer.exe process directly.
    # SOURCE-ORACLE INVARIANT: no direct Explorer child-process launch.
    assert "explorer.exe" not in source


def test_current_plan_edit_diff_is_exact_and_silent_when_unchanged() -> None:
    before = "# Plan\n\n- [ ] Old\n"
    after = "# Plan\n\n- [x] Old\n- [ ] New\n"

    assert core.generate_text_edit_diff("Current_Plan.md", before, before) == ""
    rendered = core.generate_text_edit_diff("Current_Plan.md", before, after)
    assert rendered.startswith("# SRPSS CURRENT PLAN EDIT DIFF\n")
    assert "--- BEFORE/Current_Plan.md" in rendered
    assert "+++ AFTER/Current_Plan.md" in rendered
    assert "-- [ ] Old" in rendered
    assert "+- [x] Old" in rendered
    assert "+- [ ] New" in rendered


@pytest.fixture
def plan_window(qt_app, monkeypatch, tmp_path):
    """A real Foundry window whose result dialogs are recorded instead of shown."""
    from tests.test_foundry_widget_ownership import _git_repo
    from tools import godzip_foundry

    monkeypatch.setattr(godzip_foundry, "collect_repo_files", lambda _root: [])
    shown: list[str] = []
    monkeypatch.setattr(godzip_foundry, "DiffResultDialog",
                        lambda _parent, _title, text, _summary: shown.append(text) or object())
    monkeypatch.setattr(godzip_foundry.GodzipFoundryWindow, "_track_dialog", lambda _self, _dialog: None)
    window = godzip_foundry.GodzipFoundryWindow(_git_repo(tmp_path))
    thread = window._task_thread
    if thread is not None:
        thread.join(timeout=60)
    qt_app.processEvents()
    try:
        yield window, shown, godzip_foundry
    finally:
        window.close()
        window.deleteLater()
        qt_app.processEvents()


def test_current_plan_button_diffs_only_the_edits_made_since_it_armed(plan_window) -> None:
    """The header button owns the Current Plan diff: with a snapshot armed, a press compares the saved file to
    that snapshot and hands the exact diff to the result dialog; with nothing saved it shows nothing and keeps
    the snapshot armed for a later press."""
    window, shown, _module = plan_window
    plan = window.repo_root / "Current_Plan.md"
    before, after = "# Plan\n\n- [ ] Old\n", "# Plan\n\n- [x] Old\n- [ ] New\n"
    plan.write_text(before, encoding="utf-8")
    window._plan_edit_snapshot = before

    window.current_plan_button.click()
    assert shown == [], "an unchanged plan produced a diff"
    assert window._plan_edit_snapshot == before, "an unchanged press must keep the snapshot armed"

    plan.write_text(after, encoding="utf-8")
    window.current_plan_button.click()
    assert shown == [core.generate_text_edit_diff("Current_Plan.md", before, after)]
    assert window._plan_edit_snapshot is None, "a delivered diff disarms the snapshot"


def test_current_plan_open_waits_on_the_launcher_then_delivers_the_diff(plan_window, qt_app, monkeypatch) -> None:
    """Pressing the button snapshots the plan, opens it through the file-association launcher off the UI thread,
    and when the launcher returns delivers the diff of what was saved meanwhile."""
    if sys.platform != "win32":
        pytest.skip("the waitable launcher path is Windows-only")
    window, shown, module = plan_window
    plan = window.repo_root / "Current_Plan.md"
    before, after = "# Plan\n\n- [ ] Old\n", "# Plan\n\n- [ ] Old\n- [ ] New\n"
    plan.write_text(before, encoding="utf-8")
    opened: list[Path] = []

    def launcher(path: Path):
        opened.append(Path(path))
        path.write_text(after, encoding="utf-8")  # the operator edits and saves in the editor
        return None  # a single-instance editor hands back no waitable handle

    monkeypatch.setattr(module, "_shell_open_associated_document", launcher)
    window.current_plan_button.click()
    thread = window._plan_edit_thread
    assert thread is not None
    thread.join(timeout=30)
    assert not thread.is_alive()
    qt_app.processEvents()
    assert opened == [plan]
    assert shown == [core.generate_text_edit_diff("Current_Plan.md", before, after)]
    assert window._plan_edit_snapshot is None and not window._plan_edit_waiting


def test_current_plan_button_reports_a_missing_plan_without_arming(plan_window, monkeypatch) -> None:
    window, shown, _module = plan_window
    errors: list[str] = []
    monkeypatch.setattr(type(window), "show_error", lambda _self, title, _exc: errors.append(title))
    assert not (window.repo_root / "Current_Plan.md").exists()
    window.current_plan_button.click()
    assert len(errors) == 1 and shown == []
    assert window._plan_edit_snapshot is None


def _readme_pair(tmp_path: Path) -> tuple[Path, Path]:
    """A bare origin, a seed that edits it (as GitHub does) and a clone, all with a README.md."""
    _remote, seed, local = _remote_pair(tmp_path)
    (seed / "README.md").write_text("readme v1\n", encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "readme")
    _git(seed, "push")
    _git(local, "pull", "--ff-only")
    return seed, local


def _remote_edit(seed: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (seed / name).write_text(text, encoding="utf-8")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-m", "remote edit")
    _git(seed, "push")


def test_pull_readme_fast_forwards_when_it_can(tmp_path: Path) -> None:
    seed, local = _readme_pair(tmp_path)
    _remote_edit(seed, {"README.md": "readme v2\n"})
    (local / "scratch.txt").write_text("unrelated local edit\n", encoding="utf-8")
    message = core.pull_readme(local)
    assert "ast-forward" in message
    assert core.git_head(local) == _git(local, "rev-parse", "origin/main")
    assert (local / core.README_PATH).read_text(encoding="utf-8") == "readme v2\n"
    assert (local / "scratch.txt").read_text(encoding="utf-8") == "unrelated local edit\n"


def test_pull_readme_overwrites_only_readme_when_the_branch_has_local_commits(tmp_path: Path) -> None:
    seed, local = _readme_pair(tmp_path)
    (local / "local.txt").write_text("local commit\n", encoding="utf-8")
    core.git_commit_all(local, "local commit")
    head = core.git_head(local)
    _remote_edit(seed, {"README.md": "readme v2\n", "other.txt": "remote only\n"})
    message = core.pull_readme(local)
    assert "README.md" in message and "pull" in message
    assert core.git_head(local) == head, "no commit, no merge"
    assert (local / core.README_PATH).read_text(encoding="utf-8") == "readme v2\n"
    assert not (local / "other.txt").exists()
    assert (local / "local.txt").read_text(encoding="utf-8") == "local commit\n"
    assert (local / "change.txt").read_text(encoding="utf-8") == "base\n"


def test_pull_readme_overwrites_a_locally_edited_readme_and_leaves_other_files(tmp_path: Path) -> None:
    seed, local = _readme_pair(tmp_path)
    _remote_edit(seed, {"README.md": "readme v2\n"})
    (local / "README.md").write_text("my local edit\n", encoding="utf-8")
    (local / "keep.txt").write_text("my other edit\n", encoding="utf-8")
    head = core.git_head(local)
    message = core.pull_readme(local)
    assert "overwritten" in message
    assert (local / core.README_PATH).read_text(encoding="utf-8") == "readme v2\n"
    assert (local / "keep.txt").read_text(encoding="utf-8") == "my other edit\n"
    assert core.git_head(local) == head


def test_pull_readme_reports_already_up_to_date(tmp_path: Path) -> None:
    _seed, local = _readme_pair(tmp_path)
    head = core.git_head(local)
    assert core.pull_readme(local) == "Already up to date."
    assert core.git_head(local) == head
    assert core.git_changes(local) == []


def test_pull_readme_failure_goes_to_the_status_line(tmp_path: Path) -> None:
    _seed, local = _readme_pair(tmp_path)
    _git(local, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    assert core.pull_readme(local).startswith("Pull README failed")
    _git(local, "remote", "remove", "origin")
    assert core.pull_readme(local).startswith("Pull README failed")


def test_generated_shader_qsb_is_not_shipped_even_when_explicitly_selected(tmp_path: Path, repo: Path) -> None:
    """Do not overwrite rebuilt material shaders with a stale GODZIP binary."""
    source = repo / "rendering" / "quick" / "qml" / "shaders" / "surface_material.vert"
    binary = source.with_suffix(source.suffix + ".qsb")
    source.parent.mkdir(parents=True)
    source.write_text("#version 460 core\n", encoding="utf-8")
    binary.write_bytes(b"old compiled shader pack")
    rel = binary.relative_to(repo).as_posix()

    assert core.is_generated_qsb_artifact(rel)
    assert core.is_never_transfer_payload(rel)
    assert core.workflow_default_selected(rel, "MODIFIED") is False
    assert rel not in {item.path for item in core.collect_repo_files(repo)}
    with pytest.raises(core.GodzipError, match="excluded from normal GODZIP payloads"):
        core.create_godzip(repo, [rel], tmp_path / "blocked.zip")


def test_older_manifest_cannot_overwrite_locally_regenerated_qsb(tmp_path: Path, repo: Path) -> None:
    """Protect the apply side too: old GODZIPs already contain stale QSBs."""
    import hashlib
    import json

    rel = "rendering/quick/qml/shaders/surface_material.vert.qsb"
    target = repo / rel
    target.parent.mkdir(parents=True)
    target.write_bytes(b"fresh compatible local build")

    archive = tmp_path / "legacy_generated_pack.zip"
    old_binary = b"original incompatible pack"
    # Simulate an older well-formed v2 archive that contains a generated pack.
    manifest = core.build_manifest(repo, ["tracked.txt"])
    manifest["files"].append(
        {
            "path": rel,
            "action": "replace_file",
            "sha256": hashlib.sha256(old_binary).hexdigest(),
            "size": len(old_binary),
            "mtime_ns": target.stat().st_mtime_ns,
            "source_status": "",
        }
    )
    with zipfile.ZipFile(archive, "w") as handle:
        handle.write(repo / "tracked.txt", "tracked.txt")
        handle.writestr(rel, old_binary)
        handle.writestr(core.MANIFEST_MEMBER, json.dumps(manifest))

    inspection = core.inspect_godzip(repo, archive)
    qsb = next(item for item in inspection.files if item.target_path == rel)
    assert qsb.local_state in {"OVERWRITE", "LOCAL DIRTY"}
    assert qsb.default_selected is False
    assert any(".qsb" in warning for warning in inspection.warnings)
    with pytest.raises(core.GodzipError, match="Generated .qsb shader packs cannot be applied"):
        core.apply_godzip(repo, inspection, [rel])
    assert target.read_bytes() == b"fresh compatible local build"


def _receipt_tree(repo: Path) -> None:
    from build_evidence import build_evidence_dir

    evidence = build_evidence_dir(repo)
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "build_runner_a.log").write_text("evidence runner", encoding="utf-8")
    (evidence / "probe_report.json").write_text("{}", encoding="utf-8")
    (evidence / "build_evidence_x.zip").write_bytes(b"PK")
    (evidence / "sub").mkdir(exist_ok=True)
    (evidence / "sub" / "deep.log").write_text("deep", encoding="utf-8")
    logs = repo / "logs"
    logs.mkdir(exist_ok=True)
    (logs / "run.log").write_text("ordinary", encoding="utf-8")
    (logs / "build_runner_a.log").write_text("logs copy", encoding="utf-8")


def _checked(tab) -> list[str]:
    return sorted(tab._selected())


def test_build_profile_selects_and_bundles_evidence_receipts(plan_window, tmp_path) -> None:
    window, _shown, _module = plan_window
    repo = window.repo_root
    _receipt_tree(repo)
    tab = window.logzip_tab
    tab.refresh()

    keys = [tab.tree.topLevelItem(i).data(0, core_roles()) for i in range(tab.tree.topLevelItemCount())]
    assert "build_evidence/build_runner_a.log" in keys
    assert "build_runner_a.log" in keys  # same file name in both folders: two distinct entries
    assert len(keys) == len(set(keys))
    assert not any(k.endswith(".zip") or "deep" in k for k in keys)

    tab._set_profile("build")
    build = _checked(tab)
    assert "build_evidence/build_runner_a.log" in build
    assert "build_evidence/probe_report.json" in build
    assert "run.log" not in build

    tab._set_profile("typical")
    typical = _checked(tab)
    assert typical == ["run.log"]

    # Archive only the evidence copy of the colliding name: logs/'s copy must not be substituted.
    result = core.create_logzip(repo, ["build_evidence/build_runner_a.log"], output_dir=tmp_path / "out")
    with zipfile.ZipFile(result.zip_path) as archive:
        assert archive.namelist() == ["build_evidence/build_runner_a.log"]
        assert archive.read("build_evidence/build_runner_a.log") == b"evidence runner"
    both = core.create_logzip(
        repo, ["build_runner_a.log", "build_evidence/build_runner_a.log"], output_dir=tmp_path / "out"
    )
    with zipfile.ZipFile(both.zip_path) as archive:
        assert archive.read("build_runner_a.log") == b"logs copy"
        assert archive.read("build_evidence/build_runner_a.log") == b"evidence runner"


def test_logzip_default_and_traversal_keys_ignore_evidence_folder(tmp_path) -> None:
    from tests.test_foundry_widget_ownership import _git_repo

    repo = _git_repo(tmp_path)
    _receipt_tree(repo)
    default = core.create_logzip(repo, None, output_dir=tmp_path / "out")
    assert sorted(default.files) == ["build_runner_a.log", "run.log"]
    with pytest.raises(core.GodzipError):
        core.create_logzip(repo, ["build_evidence/../logs/run.log", "build_evidence/sub/deep.log"],
                           output_dir=tmp_path / "out2")


def core_roles():
    from tools import godzip_foundry

    return godzip_foundry.ROLE_PATH
