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


@pytest.mark.parametrize("outcome", ["ack", "script_refusal", "cancel", "crash_before_dispatch", "crash_after_dispatch"])
def test_linux_product_admission_preserves_parallel_completion_and_closes_uncertainty(monkeypatch, tmp_path, outcome):
    jobs = runner.jobs_for_mode("github", tmp_path)
    owner = runner.BuildProcessOwner()
    first_started, second_started = threading.Event(), threading.Event()
    order = []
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
            elif outcome == "script_refusal":
                return runner.JobResult(1, "Script lookup exhausted", tmp_path / "log", job.output_dir)
            elif outcome == "cancel":
                owner.cancel()
                return runner.JobResult(130, "Aborted", tmp_path / "log", job.output_dir, aborted=True)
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
    host = SimpleNamespace(_events=queue.Queue())
    runner.BuildRunnerApp._github_pipeline_worker(host, jobs, {"screensaver", "linux_screensaver", "linux_dashboard"},
        runner.PreflightResult(remote_commit=remote.PushedCommit("main", SHA, "fixture", SHA)), owner)
    assert order[0] == ("remote acknowledged",)
    assert second_started.is_set() == (outcome in {"ack", "crash_before_dispatch"})
    if outcome == "ack":
        assert order.index(("start", "linux_dashboard")) < order.index(("done", "linux_screensaver"))
    done = list(host._events.queue)
    assert done[-1][0] == "pipeline_done"
    if outcome in {"script_refusal", "crash_after_dispatch"}:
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


def test_delayed_receipt_is_not_refused_by_a_second_coordinator_deadline(monkeypatch, tmp_path):
    release_receipt, second_started = threading.Event(), threading.Event()
    waits = []
    original = runner.LinuxDispatchAdmission
    class Admission(original):
        def __init__(self, *args):
            super().__init__(*args)
            actual = self.ready
            class ControlledReady:
                def set(self):
                    actual.set()
                def wait(self, timeout=None):
                    waits.append(timeout)
                    release_receipt.set()
                    # Deterministically model the former coordinator deadline expiring before delivery.
                    return False if timeout is not None else actual.wait(2)
            self.ready = ControlledReady()
    monkeypatch.setattr(runner, "LinuxDispatchAdmission", Admission)
    monkeypatch.setattr(runner, "helper_build_status", lambda *_a: SimpleNamespace(needs_rebuild=False, fingerprint="f"))
    def build(job, _preflight, *, process_owner, on_output):
        if job.key == "linux_screensaver":
            assert release_receipt.wait(2)
            on_output(_dispatch())
            on_output("[LINUX-BUILD] Following run 123")
            assert second_started.wait(2), "the first build must not finish to admit the next"
        else:
            second_started.set()
            on_output(_dispatch("dashboard"))
            on_output("[LINUX-BUILD] Following run 124")
        return runner.JobResult(0, "Completed", tmp_path / "log", job.output_dir)
    monkeypatch.setattr(runner, "run_job", build)
    host = SimpleNamespace(_events=queue.Queue())
    runner.BuildRunnerApp._github_pipeline_worker(host, runner.jobs_for_mode("github", tmp_path),
        {"linux_screensaver", "linux_dashboard"},
        runner.PreflightResult(remote_commit=remote.PushedCommit("main", SHA, "fixture", SHA)), runner.BuildProcessOwner())
    assert waits and all(timeout is None for timeout in waits)
    assert second_started.is_set() and list(host._events.queue)[-1][1] is True


def test_real_child_receipt_is_observed_and_flushed_before_child_exit(tmp_path):
    import subprocess
    import sys
    artifact = tmp_path / "output" / "artifact.exe"
    payload = _dispatch() + "[LINUX-BUILD] Following run 123\n"
    script = ("import sys; from pathlib import Path; "
              f"sys.stdout.write({payload!r}); sys.stdout.flush(); "
              "assert sys.stdin.readline().strip() == 'continue'; "
              f"Path({str(artifact.parent)!r}).mkdir(parents=True, exist_ok=True); "
              f"Path({str(artifact)!r}).write_bytes(b'fixture')")
    processes, seen = [], []
    def start(_command, **kwargs):
        process = subprocess.Popen([sys.executable, "-u", "-c", script], stdin=subprocess.PIPE, **kwargs)
        processes.append(process)
        return process
    owner = runner.BuildProcessOwner(popen_factory=start)
    admission = runner.LinuxDispatchAdmission(SHA, "screensaver")
    def observe(line):
        seen.append(line)
        admission.observe(line)
        if admission.permits_next():
            assert processes[0].poll() is None
            # run_job flushes before invoking us; read through a separate handle while child is blocked.
            log = next((tmp_path / "logs").glob("*.log"))
            assert payload in log.read_text()
            processes[0].stdin.write(b"continue\n")
            processes[0].stdin.flush()
    job = runner.Job("fixture", "Fixture", "powershell", tmp_path / "fixture.ps1", artifact.parent, artifact)
    try:
        result = runner.run_job(job, runner.PreflightResult(pwsh=Path(sys.executable)), tmp_path / "logs",
                                process_owner=owner, on_output=observe)
        assert result.returncode == 0 and admission.permits_next() and len(seen) == 2
    finally:
        owner.shutdown()
        for process in processes:
            process.stdin.close()


def test_powershell_checked_helper_drains_both_streams_and_bounds_process_tree(tmp_path):
    import json
    import subprocess
    import sys
    import time
    if sys.platform != 'win32':
        pytest.skip('Windows process-tree lifecycle proof')
    pwsh = runner._find_pwsh()
    if pwsh is None:
        pytest.skip("PowerShell 7 unavailable")
    source = (runner.REPO_ROOT / "scripts/linux/build_from_windows.ps1").read_text()
    helper = source[source.index("function Invoke-Checked {"):source.index("\n\nif (-not (Get-Command gh")]
    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"
    arguments = ['space value', 'quote"value', r'back\slash']
    code = "import json,sys; sys.stderr.write('x'*200000); print(json.dumps(sys.argv[1:]))"
    script_path = runner.REPO_ROOT / "scripts/linux/build_from_windows.ps1"
    parse = (f"$tokens=$null; $parseErrors=$null; [System.Management.Automation.Language.Parser]::ParseFile("
             f"{quote(script_path)},[ref]$tokens,[ref]$parseErrors) | Out-Null; "
             "if ($parseErrors) { throw ($parseErrors | Out-String) }; ")
    invocation = (parse + f"$value = Invoke-Checked -Exe {quote(sys.executable)} -Arguments @("
                  + ",".join(quote(item) for item in ['-c', code, *arguments]) + ") -TimeoutSeconds 5; Write-Output $value")
    flags = runner._windows_subprocess_kwargs()
    completed = subprocess.run([str(pwsh), '-NoProfile', '-NonInteractive', '-Command', helper + '\n' + invocation],
        capture_output=True, text=True, timeout=15, **flags)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout.rstrip().splitlines()[-1]) == arguments
    assert 'x' * 1000 in completed.stdout  # stderr was drained concurrently rather than blocking the child
    pid_file = tmp_path / 'pids.json'
    code = ("import json,os,subprocess,sys,time; "
            "child=subprocess.Popen([sys._base_executable,'-c','import time;time.sleep(300)']); "
            f"open({str(pid_file)!r},'w').write(json.dumps([os.getpid(),child.pid])); time.sleep(300)")
    invocation = (f"try {{ Invoke-Checked -Exe {quote(sys.executable)} -Arguments @('-c',{quote(code)}) "
                  "-TimeoutSeconds 0.5; throw 'expected timeout' } catch { "
                  "if ($_.Exception.Message -notlike '*timed out*') { throw }; Write-Output $_.Exception.Message }")
    started = time.monotonic()
    try:
        completed = subprocess.run([str(pwsh), '-NoProfile', '-NonInteractive', '-Command', helper + '\n' + invocation],
            capture_output=True, text=True, timeout=12, **flags)
        assert completed.returncode == 0 and 'timed out' in completed.stdout, completed.stderr
        assert time.monotonic() - started < 10
        assert pid_file.exists(), "the harmless fixture must start before the timeout"
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        for pid in json.loads(pid_file.read_text()):
            handle = kernel.OpenProcess(0x101000, False, pid)
            if handle:
                exit_code = wintypes.DWORD()
                try:
                    assert kernel.WaitForSingleObject(handle, 5000) == 0, f'fixture process {pid} survived tree timeout: {completed.stdout[-2000:]}'
                    assert kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code))
                    assert exit_code.value != 259, f'fixture process {pid} survived tree timeout: {completed.stdout[-2000:]}'
                finally:
                    kernel.CloseHandle(handle)
    finally:
        if pid_file.exists():
            for pid in json.loads(pid_file.read_text()):
                subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, timeout=5, **flags)


@pytest.mark.parametrize("native_ok", [True, False])
def test_linux_products_wait_for_the_batch_own_native_core(monkeypatch, tmp_path, native_ok):
    """A batch with the Linux native core builds the Linux products against that run: they start only once it is
    published (6 and 7 Dec: dispatched at admission, they took the previous run's ID and the workflow refused it)."""
    owner = runner.BuildProcessOwner()
    order = []
    linux_started = threading.Event()
    monkeypatch.setattr(runner, "helper_build_status", lambda *_a: SimpleNamespace(needs_rebuild=False, fingerprint="f"))
    def build(job, _preflight, *, process_owner, on_output=None):
        order.append(("start", job.key))
        linux_started.set()
        on_output(_dispatch("dashboard" if job.key == "linux_dashboard" else "screensaver"))
        on_output("[LINUX-BUILD] Following run 125\n")
        return runner.JobResult(0, "Completed", tmp_path / "log", job.output_dir)
    def remote_builds(_root, _cli, keys, _commit, _token, *, emit, on_admitted=None, **_kwargs):
        assert "native_module_linux" in keys
        if on_admitted is not None:
            on_admitted()
        order.append(("admitted",))
        linux_started.wait(0.5)             # a product started at admission shows here, before the publication
        results = {}
        for key in keys:
            ok = native_ok or key != "native_module_linux"
            results[key] = remote.RemoteResult(key, 0 if ok else 1, "Completed" if ok else "Retrieval failed",
                                               tmp_path / "log", tmp_path)
            order.append(("published", key) if ok else ("failed", key))
            emit("done", key, results[key])
        return results
    monkeypatch.setattr(runner, "run_job", build)
    monkeypatch.setattr(remote, "run_remote_builds", remote_builds)
    host = SimpleNamespace(_events=queue.Queue())
    runner.BuildRunnerApp._github_pipeline_worker(host, runner.jobs_for_mode("github", tmp_path),
        {"screensaver", "native_module_linux", "linux_dashboard"},
        runner.PreflightResult(remote_commit=remote.PushedCommit("main", SHA, "fixture", SHA)), owner)
    done = list(host._events.queue)
    linux = next(event[2] for event in done if event[:2] == ("job_done", "linux_dashboard"))
    if native_ok:
        assert order.index(("start", "linux_dashboard")) > order.index(("published", "native_module_linux")), order
        assert linux.returncode == 0
    else:
        assert ("start", "linux_dashboard") not in order, order
        assert linux.returncode == 1 and "Linux native core did not publish (Retrieval failed)" in linux.detail
    assert done[-1][0] == "pipeline_done"
