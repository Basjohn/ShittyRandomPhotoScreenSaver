"""Bounded fake dispatch receipts and subprocess output: never build or contact GitHub."""
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import queue
import threading

import pytest

from tools import build_runner as runner
from tools import github_remote_build as remote

SHA = "c" * 40


def _dispatch(profile="screensaver", sha=SHA):
    return f"[LINUX-BUILD] Dispatching linux-build.yml on main at {sha} (run token srpss-20261203-140000-123-{profile})\n"


def test_receipt_requires_matching_sha_profile_token_before_positive_run_id():
    good = runner.LinuxDispatchAdmission(SHA, "screensaver")
    good.observe(_dispatch())
    assert not good.ready.is_set()
    good.observe("[LINUX-BUILD] Following run 123 (build running)")
    assert good.permits_next() and good.run_id == "123"
    for lines in ((_dispatch(sha="d" * 40),), (_dispatch(sha="bad"),), (_dispatch("dashboard"),),
                  ("[LINUX-BUILD] Following run 123",), (_dispatch(), "[LINUX-BUILD] Following run 0")):
        bad = runner.LinuxDispatchAdmission(SHA, "screensaver")
        for line in lines:
            bad.observe(line)
        assert not bad.permits_next()


def test_run_job_tees_output_and_observes_it_before_process_completion(tmp_path):
    seen = []
    artifact = tmp_path / "output" / "result.exe"
    payload = (_dispatch() + "[LINUX-BUILD] Following run 123\n").encode()
    class Process:
        pid = 4242
        stdout = BytesIO(payload)
        def wait(self):
            assert len(seen) == 2
            artifact.parent.mkdir(parents=True, exist_ok=True)
            artifact.write_bytes(b"compiled fixture")
            return 0
    owner = runner.BuildProcessOwner(popen_factory=lambda *_a, **_k: Process(), windows=False)
    job = runner.Job("fixture", "Fixture", "powershell", tmp_path / "build.ps1", artifact.parent, artifact)
    try:
        result = runner.run_job(job, runner.PreflightResult(pwsh=Path("pwsh")), tmp_path / "logs",
                                process_owner=owner, on_output=seen.append)
        assert result.returncode == 0
        assert payload.decode() in result.log_path.read_text()
    finally:
        owner.shutdown()


@pytest.mark.parametrize("outcome", ["ack", "timeout", "crash_before_dispatch", "crash_after_dispatch"])
def test_linux_product_admission_preserves_parallel_completion_and_closes_uncertainty(monkeypatch, tmp_path, outcome):
    jobs = runner.jobs_for_mode("github", tmp_path)
    owner = runner.BuildProcessOwner()
    first_started, second_started = threading.Event(), threading.Event()
    release_first = threading.Event()
    order = []
    monkeypatch.setattr(runner, "LINUX_ADMISSION_SECONDS", 0.1)
    monkeypatch.setattr(runner, "helper_build_status", lambda *_a: SimpleNamespace(needs_rebuild=False, fingerprint="f"))
    def build(job, _preflight, *, process_owner, on_output=None):
        order.append(("start", job.key))
        if job.key == "linux_screensaver":
            first_started.set()
            if outcome == "crash_before_dispatch":
                raise RuntimeError("fixture crash before request")
            on_output(_dispatch())
            if outcome == "crash_after_dispatch":
                raise RuntimeError("fixture crash with uncertain acceptance")
            if outcome == "ack":
                on_output("[LINUX-BUILD] Following run 123\n")
                assert second_started.wait(2), "next admission must not wait for the first build's completion"
            else:
                assert release_first.wait(2), "timeout must close the next admission while this build is still active"
            order.append(("done", job.key))
        else:
            second_started.set()
            on_output(_dispatch("dashboard"))
            on_output("[LINUX-BUILD] Following run 124\n")
        return runner.JobResult(0, "Completed", tmp_path / "log", job.output_dir)
    def remote_builds(_root, _cli, keys, _commit, _token, *, on_admitted, **_kwargs):
        order.append(("remote acknowledged",))
        on_admitted()
        assert first_started.wait(2)
        order.append(("Windows published",))
        return {key: remote.RemoteResult(key, 0, "Completed", tmp_path / "log", tmp_path) for key in keys}
    monkeypatch.setattr(runner, "run_job", build)
    monkeypatch.setattr(remote, "run_remote_builds", remote_builds)
    class Events(queue.Queue):
        def put(self, event):
            super().put(event)
            if event[:2] == ("job_done", "linux_dashboard"):
                release_first.set()
    host = SimpleNamespace(_events=Events())
    runner.BuildRunnerApp._github_pipeline_worker(host, jobs, {"screensaver", "linux_screensaver", "linux_dashboard"},
        runner.PreflightResult(remote_commit=remote.PushedCommit("main", SHA, "fixture", SHA)), owner)
    assert order[0] == ("remote acknowledged",)
    assert second_started.is_set() == (outcome in {"ack", "crash_before_dispatch"})
    if outcome == "ack":
        assert order.index(("start", "linux_dashboard")) < order.index(("done", "linux_screensaver"))
    done = list(host._events.queue)
    assert done[-1][0] == "pipeline_done"
    if outcome in {"timeout", "crash_after_dispatch"}:
        skipped = next(event[2] for event in done if event[:2] == ("job_done", "linux_dashboard"))
        assert skipped.returncode == 1 and "no verified run acknowledgement" in skipped.detail


def test_shared_admission_uncertainty_finishes_unstarted_linux_rows(monkeypatch, tmp_path):
    owner = runner.BuildProcessOwner()
    monkeypatch.setattr(runner, "helper_build_status", lambda *_a: SimpleNamespace(needs_rebuild=False, fingerprint="f"))
    def remote_builds(_root, _cli, keys, _commit, _token, **_kwargs):
        return {key: remote.RemoteResult(key, 1, "visibility pending; recover exact request", tmp_path / "log", tmp_path)
                for key in keys}
    monkeypatch.setattr(remote, "run_remote_builds", remote_builds)
    monkeypatch.setattr(runner, "run_job", lambda *_a, **_k: pytest.fail("uncertain admission must not start a subprocess"))
    host = SimpleNamespace(_events=queue.Queue())
    runner.BuildRunnerApp._github_pipeline_worker(host, runner.jobs_for_mode("github", tmp_path),
        {"screensaver", "linux_screensaver", "linux_dashboard"},
        runner.PreflightResult(remote_commit=remote.PushedCommit("main", SHA, "fixture", SHA)), owner)
    done = list(host._events.queue)
    for key in ("linux_screensaver", "linux_dashboard"):
        result = next(event[2] for event in done if event[:2] == ("job_done", key))
        assert result.returncode == 1 and "Not dispatched: visibility pending; recover exact request" == result.detail
    assert done[-1][0] == "pipeline_done" and done[-1][1] is False
