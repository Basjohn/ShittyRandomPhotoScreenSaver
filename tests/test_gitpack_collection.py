"""``release/gitpack``: the last stage of a build batch (Current_Plan.md, build output box 3).

Temporary trees and fake artifacts through the real functions; nothing is built, dispatched or compiled."""
from __future__ import annotations

import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import build_runner
from tools import github_remote_build as remote

VERSION = "9.8.7"
OLD = "9.8.6"
INSTALLERS = ("Setup_SRPSS_Screensaver_Win-x64.exe", "Setup_SRPSS_Dashboard_Win-x64.exe")
DASHBOARD_LINUX = (f"SRPSS-{VERSION}-linux-dashboard-x86_64.tar.gz",
                   f"srpss-dashboard_{VERSION}_amd64.deb", f"SRPSS-{VERSION}-linux-dashboard-x86_64.AppImage")
SCREENSAVER_LINUX = f"SRPSS-{VERSION}-linux-screensaver-x86_64.tar.gz"


def _put(release: Path, relative: str, content: bytes = b"new") -> Path:
    path = release / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _tree(release: Path) -> dict[str, Path]:
    for name in INSTALLERS:
        _put(release, f"installers/{name}")
    _put(release, f"linux/{DASHBOARD_LINUX[0]}")
    _put(release, f"linux/deb-debian13/{DASHBOARD_LINUX[1]}")
    _put(release, f"linux/appimage/{DASHBOARD_LINUX[2]}")
    _put(release, f"linux/{SCREENSAVER_LINUX}", b"screensaver tarball")
    return {path.name: path for path in release.rglob("*") if path.is_file()}


def _gitpack(release: Path) -> dict[str, bytes]:
    folder = release / remote.GITPACK_DIR
    return {path.name: path.read_bytes() for path in folder.iterdir()} if folder.is_dir() else {}


FULL = ("screensaver_installer", "dashboard_installer", "linux_dashboard")


def test_the_full_set_moves_flat_into_gitpack(tmp_path):
    release = tmp_path / "release"
    _tree(release)
    result = remote.collect_gitpack(release, FULL, VERSION, batch_ok=True)
    assert sorted(_gitpack(release)) == sorted((*INSTALLERS, *DASHBOARD_LINUX))
    assert all(path.parent == release / "gitpack" for path in result.moved) and not result.absent
    for name in INSTALLERS:
        assert not (release / "installers" / name).exists()                 # moved, not copied
    assert not (release / "linux" / DASHBOARD_LINUX[0]).exists()


def test_the_linux_screensaver_is_never_collected(tmp_path):
    release = tmp_path / "release"
    _tree(release)
    remote.collect_gitpack(release, (*FULL, "linux_screensaver"), VERSION, batch_ok=True)
    assert SCREENSAVER_LINUX not in _gitpack(release)
    assert (release / "linux" / SCREENSAVER_LINUX).read_bytes() == b"screensaver tarball"
    assert not any("screensaver" in kind.job and "linux" in kind.job for kind in remote.GITPACK_KINDS)
    assert not any("screensaver" in kind.name.lower() and "linux" in kind.name for kind in remote.GITPACK_KINDS)


def test_a_partial_batch_moves_only_what_it_built_and_leaves_the_other_products_items(tmp_path):
    release = tmp_path / "release"
    _tree(release)
    remote.collect_gitpack(release, FULL, VERSION, batch_ok=True)              # an earlier, whole batch
    before = _gitpack(release)
    _put(release, f"installers/{INSTALLERS[0]}", b"rebuilt screensaver installer")
    result = remote.collect_gitpack(release, ("screensaver_installer",), VERSION, batch_ok=True)
    after = _gitpack(release)
    assert [path.name for path in result.moved] == [INSTALLERS[0]]
    assert after[INSTALLERS[0]] == b"rebuilt screensaver installer"
    assert {name: data for name, data in after.items() if name != INSTALLERS[0]} == \
           {name: data for name, data in before.items() if name != INSTALLERS[0]}


def test_a_batch_that_built_nothing_collectable_moves_nothing(tmp_path):
    release = tmp_path / "release"
    _tree(release)
    assert remote.collect_gitpack(release, ("screensaver", "dashboard", "native_module"), VERSION,
                                  batch_ok=True) == remote.GitpackResult()
    assert not (release / remote.GITPACK_DIR).exists()


def test_a_failed_batch_moves_nothing(tmp_path):
    release = tmp_path / "release"
    sources = _tree(release)
    assert remote.collect_gitpack(release, FULL, VERSION, batch_ok=False) == remote.GitpackResult()
    assert not (release / remote.GITPACK_DIR).exists()
    assert all(path.is_file() for path in sources.values())


def test_a_replaced_item_is_replaced_whole_and_its_older_versions_leave(tmp_path):
    release = tmp_path / "release"
    _tree(release)
    _put(release, f"gitpack/{INSTALLERS[0]}", b"previous installer")
    _put(release, f"gitpack/SRPSS-{OLD}-linux-dashboard-x86_64.tar.gz", b"old tarball")
    _put(release, f"gitpack/SRPSS-{OLD}-linux-screensaver-x86_64.tar.gz", b"never ours")
    remote.collect_gitpack(release, FULL, VERSION, batch_ok=True)
    pack = _gitpack(release)
    assert pack[INSTALLERS[0]] == b"new" and f"SRPSS-{OLD}-linux-dashboard-x86_64.tar.gz" not in pack
    assert pack[f"SRPSS-{OLD}-linux-screensaver-x86_64.tar.gz"] == b"never ours"   # not a collected kind: untouched
    assert not [name for name in pack if name.startswith(".incoming")]


def test_a_failed_move_never_leaves_a_half_written_item_or_loses_the_previous_one(tmp_path, monkeypatch):
    release = tmp_path / "release"
    _tree(release)
    _put(release, f"gitpack/{INSTALLERS[1]}", b"previous dashboard installer")

    def move(source, destination):
        Path(destination).write_bytes(b"half")                              # a cross-volume copy that dies midway
        raise PermissionError("in use")

    monkeypatch.setattr(remote.shutil, "move", move)
    with pytest.raises(remote.RemoteBuildError, match="could not collect"):
        remote.collect_gitpack(release, ("dashboard_installer",), VERSION, batch_ok=True)
    assert _gitpack(release) == {INSTALLERS[1]: b"previous dashboard installer"}
    assert (release / "installers" / INSTALLERS[1]).is_file()


def test_a_refused_replace_puts_the_new_item_back_where_it_came_from(tmp_path, monkeypatch):
    release = tmp_path / "release"
    _tree(release)
    _put(release, f"gitpack/{INSTALLERS[1]}", b"previous dashboard installer")

    def replace(source, destination):
        raise PermissionError("the old installer is running")

    monkeypatch.setattr(remote.os, "replace", replace)
    with pytest.raises(remote.RemoteBuildError, match="could not collect"):
        remote.collect_gitpack(release, ("dashboard_installer",), VERSION, batch_ok=True)
    assert _gitpack(release) == {INSTALLERS[1]: b"previous dashboard installer"}
    assert (release / "installers" / INSTALLERS[1]).read_bytes() == b"new"      # the only new copy survives


def test_an_incomplete_linux_set_moves_nothing_and_names_what_is_missing(tmp_path):
    """Operator, 9 Dec: "Appimage and Debs need to come together in the gitpack too"."""
    release = tmp_path / "release"
    tarball = _put(release, f"linux/{DASHBOARD_LINUX[0]}")
    _put(release, f"gitpack/SRPSS-{OLD}-linux-dashboard-x86_64.tar.gz", b"old set")
    _put(release, f"gitpack/srpss-dashboard_{OLD}_amd64.deb", b"old set")
    result = remote.collect_gitpack(release, ("linux_dashboard",), VERSION, batch_ok=True)
    assert sorted(result.absent) == sorted(DASHBOARD_LINUX[1:]) and result.held == (DASHBOARD_LINUX[0],)
    assert not result.moved and tarball.read_bytes() == b"new"                     # left where its job put it
    assert sorted(_gitpack(release)) == [f"SRPSS-{OLD}-linux-dashboard-x86_64.tar.gz",  # the older set is untouched
                                         f"srpss-dashboard_{OLD}_amd64.deb"]


@pytest.mark.parametrize("missing", DASHBOARD_LINUX)
def test_any_one_missing_item_holds_back_the_other_two_but_not_the_installers(tmp_path, missing):
    release = tmp_path / "release"
    for path in _tree(release).values():
        if path.name == missing:
            path.unlink()
    result = remote.collect_gitpack(release, FULL, VERSION, batch_ok=True)
    assert result.absent == (missing,)
    assert sorted(result.held) == sorted(name for name in DASHBOARD_LINUX if name != missing)
    assert sorted(_gitpack(release)) == sorted(INSTALLERS)                          # a set is per job


def test_the_declared_kinds_match_the_jobs_that_make_them(tmp_path):
    by_key = {job.key: job for job in build_runner.jobs_for_mode("github", tmp_path)}
    release = tmp_path / "release"
    for kind in remote.GITPACK_KINDS:
        assert kind.job in by_key
        if kind.job.endswith("_installer"):
            assert by_key[kind.job].expected_artifact == release / kind.folder / kind.name
        elif kind.name.endswith(".tar.gz"):
            assert by_key[kind.job].expected_artifact == release / kind.folder / kind.filename(build_runner.APP_VERSION)
    assert {kind.job for kind in remote.GITPACK_KINDS} == {"screensaver_installer", "dashboard_installer", "linux_dashboard"}


# ------------------------------------------------------------------------------------------------ the pipeline


def _run_pipeline(monkeypatch, tmp_path, *, failing: str = "", selected=None, missing: str = ""):
    """The real GitHub pipeline worker with the remote step and the jobs stubbed: a job that succeeds leaves the
    file the real job would leave under the temporary release tree."""
    jobs = build_runner.jobs_for_mode("github", tmp_path)
    selected = selected or {"screensaver", "dashboard", "screensaver_installer", "dashboard_installer"}
    order: list[str] = []

    def run_remote(_root, _cli, keys, _commit, _token, *, emit, between, **kwargs):
        order.append("remote")
        kwargs.get("on_admitted", lambda: None)()
        results = {}
        for key in keys:
            ok = key != failing
            results[key] = remote.RemoteResult(key, 0 if ok else 1, "Completed" if ok else "failed", Path("l"), Path("o"))
            emit("done", key, results[key])
        return results

    def run_job(job, _preflight, *, process_owner, on_output=None):
        order.append(job.key)
        ok = job.key != failing
        if ok and job.key.endswith("_installer") and job.key != missing:
            _put(tmp_path / "release", f"installers/{job.expected_artifact.name}", b"installer " + job.key.encode())
        return build_runner.JobResult(0 if ok else 1, "Completed" if ok else "failed", Path("log"), job.output_dir)

    monkeypatch.setattr(remote, "run_remote_builds", run_remote)
    monkeypatch.setattr(build_runner, "run_job", run_job)
    monkeypatch.setattr(build_runner, "helper_build_status", lambda *_a, **_k: SimpleNamespace(
        needs_rebuild=False, reason="ok", fingerprint="f"))
    app = SimpleNamespace(_events=queue.Queue())
    preflight = build_runner.PreflightResult(remote_commit=remote.PushedCommit("main", "c" * 40, "x", "c" * 40))
    build_runner.BuildRunnerApp._github_pipeline_worker(app, jobs, selected, preflight, build_runner.BuildProcessOwner())
    events = []
    while not app._events.empty():
        events.append(app._events.get())
    return events, order


def test_a_successful_batch_collects_its_installers_after_the_last_job(monkeypatch, tmp_path):
    events, order = _run_pipeline(monkeypatch, tmp_path)
    assert sorted(_gitpack(tmp_path / "release")) == sorted(INSTALLERS)
    assert order[-1] == "dashboard_installer"
    done = events[-1]
    assert done[0] == "pipeline_done" and done[1] is True and "release/gitpack" in done[2]
    assert not any((tmp_path / "release" / "installers" / name).exists() for name in INSTALLERS)


def test_a_failed_job_collects_nothing_even_when_the_other_installer_succeeded(monkeypatch, tmp_path):
    events, _order = _run_pipeline(monkeypatch, tmp_path, failing="dashboard_installer")
    assert not (tmp_path / "release" / remote.GITPACK_DIR).exists()
    assert events[-1][0] == "pipeline_done" and events[-1][1] is False
    assert (tmp_path / "release" / "installers" / INSTALLERS[0]).is_file()          # where its job left it


def test_a_failed_validation_of_a_product_collects_nothing(monkeypatch, tmp_path):
    events, _order = _run_pipeline(monkeypatch, tmp_path, failing="dashboard")
    assert not (tmp_path / "release" / remote.GITPACK_DIR).exists()
    assert events[-1][1] is False


def test_a_partial_set_fails_the_batch_and_names_what_was_held(monkeypatch, tmp_path):
    real = remote.collect_gitpack

    def collect(release, built, version, *, batch_ok):
        _put(release, f"linux/SRPSS-{version}-linux-dashboard-x86_64.tar.gz")     # the tarball alone came down
        return real(release, [*built, "linux_dashboard"], version, batch_ok=batch_ok)

    monkeypatch.setattr(remote, "collect_gitpack", collect)
    events, _order = _run_pipeline(monkeypatch, tmp_path)
    done = events[-1]
    version = build_runner.APP_VERSION
    assert done[0] == "pipeline_done" and done[1] is False and "incomplete" in done[2]
    assert f"srpss-dashboard_{version}_amd64.deb" in done[2] and f"SRPSS-{version}-linux-dashboard-x86_64.tar.gz" in done[2]
    assert sorted(_gitpack(tmp_path / "release")) == sorted(INSTALLERS)            # the complete sets still move


def test_a_wholly_absent_item_is_reported_without_failing_the_batch(monkeypatch, tmp_path):
    # The job runner already fails a job whose expected file is missing; collection only reports it.
    events, _order = _run_pipeline(monkeypatch, tmp_path, missing="dashboard_installer")
    assert events[-1][1] is True and f"Not found to collect: {INSTALLERS[1]}" in events[-1][2]


def test_installers_alone_collect_only_themselves(monkeypatch, tmp_path):
    _run_pipeline(monkeypatch, tmp_path, selected={"dashboard_installer"})
    assert sorted(_gitpack(tmp_path / "release")) == [INSTALLERS[1]]


# ------------------------------------------------------------------------------------------- readers of the move


def test_a_collected_installer_is_not_reported_missing_by_the_next_preflight(tmp_path):
    release = tmp_path / "release"
    assert not remote.gitpack_has(release, "dashboard_installer")
    _put(release, f"gitpack/{INSTALLERS[1]}")
    assert remote.gitpack_has(release, "dashboard_installer") and not remote.gitpack_has(release, "screensaver_installer")
    assert not remote.gitpack_has(release, "dashboard")                         # a product job makes no kind
