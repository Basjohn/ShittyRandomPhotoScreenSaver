"""Strict Linux request identity and admission with the real CLI owner and fake transport/clock."""
import json
from pathlib import Path
import subprocess

import pytest

from tools import github_remote_build as remote

LINUX = 'native_module_linux'
SHA = 'c' * 40
TOKEN = '20261202_120000_000001'


class Service:
    def __init__(self, *, delay=0, mismatch=None, duplicate=False):
        self.now = 0.0
        self.delay, self.mismatch, self.duplicate = delay, mismatch, duplicate
        self.stop = False
        self.stop_at = None
        self.visible_after_stop = True
        self.dispatch_error = None
        self.stop_query_error = False
        self.dispatch_seconds = 0
        self.query_seconds = 0
        self.query_timeouts = []
        self.windows_visible = True
        self.startup_seconds = 0
        self.dispatched, self.calls, self.cancelled = [], [], []
        self.ids = {}

    def sleep(self, seconds):
        self.now += seconds
        if self.stop_at is not None and self.now >= self.stop_at:
            self.stop = True

    def call(self, args, timeout, *, after_stop=False):
        args = list(args)
        self.calls.append((self.now, after_stop, args))
        if self.stop and not after_stop:
            raise remote.RemoteCancelled('fake process owner stopped')
        if not after_stop and (args[1:3] == ['run', 'list'] or args[1] == 'api'):
            self.query_timeouts.append(timeout)
            seconds = (self.startup_seconds if '--json' in args and
                       args[args.index('--json') + 1].startswith('conclusion,') else self.query_seconds)
            self.now += min(seconds, timeout)
            if seconds > timeout:
                return subprocess.CompletedProcess(args, 1, '', 'fake timeout')
        if args[1:3] == ['workflow', 'run']:
            key = next(key for key, target in remote.ALL_TARGETS.items() if target.workflow == args[3])
            if args[3] == remote.WORKFLOW_FILE:
                key = next(value.split('=', 1)[1] for value in args if value.startswith('target='))
            self.dispatched.append((self.now, key))
            self.ids[key] = 100 + len(self.ids)
            self.now += self.dispatch_seconds
            if self.dispatch_error:
                if self.dispatch_error == 'cancel':
                    self.stop = True
                    raise remote.RemoteCancelled('accepted response interrupted')
                raise remote.RemoteBuildError('accepted response unavailable')
            result = ''
        elif args[1:3] == ['run', 'list']:
            if after_stop and self.stop_query_error:
                return subprocess.CompletedProcess(args, 1, '', 'fake lookup unavailable')
            workflow = args[args.index('--workflow') + 1]
            # Linux never uses the older startup-failure query/substring finder.
            if workflow == remote.ALL_TARGETS[LINUX].workflow:
                assert '--commit' in args and args[args.index('--commit') + 1] == SHA
            entries = []
            for key, identifier in self.ids.items():
                target = remote.ALL_TARGETS[key]
                if target.workflow != workflow:
                    continue
                if target.platform != 'linux-x86_64' and not self.windows_visible:
                    continue
                if key == LINUX and not ((after_stop and self.visible_after_stop) or self.now >= self.delay):
                    continue
                title = f'SRPSS native {target.source} ({key}-{TOKEN})' if target.module else f'SRPSS {key} ({key}-{TOKEN})'
                entries.append(dict(databaseId=identifier, displayTitle=title, url=f'url/{identifier}'))
                if key == LINUX and self.duplicate:
                    entries.append(dict(databaseId=identifier + 900, displayTitle=title))
            result = json.dumps(entries)
        elif args[1] == 'api':
            identifier = int(args[2].rsplit('/', 1)[-1])
            key = next(key for key, value in self.ids.items() if value == identifier)
            target = remote.ALL_TARGETS[key]
            data = dict(id=identifier, path=f'.github/workflows/{target.workflow}', event='workflow_dispatch',
                        head_sha=SHA, display_title=f'SRPSS native {target.source} ({key}-{TOKEN})',
                        html_url=f'url/{identifier}')
            if self.mismatch:
                data[self.mismatch] = {'id': identifier + 1, 'path': '.github/workflows/wrong.yml', 'event': 'push',
                    'head_sha': 'd' * 40, 'display_title': f'unrelated ({key}-{TOKEN}) suffix'}[self.mismatch]
            result = json.dumps(data)
        elif args[1:3] == ['run', 'view']:
            result = json.dumps(dict(status='completed', conclusion='success', url='url', jobs=[]))
        elif args[1:3] == ['run', 'cancel']:
            assert after_stop
            self.cancelled.append(int(args[3]))
            result = ''
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, 0, result, '')

    def cli(self):
        return remote.GitHubCli(run=lambda a, t: self.call(a, t),
                                cancel_runner=lambda a, t: self.call(a, t, after_stop=True))


def run(tmp_path, monkeypatch, service, keys=(LINUX,), *, between=None, on_event=None, appear=3):
    commit = remote.PushedCommit('main', SHA, 'fixture', SHA)
    monkeypatch.setattr(remote, 'resolve_pushed_commit', lambda *_: commit)
    monkeypatch.setattr(remote, 'version_at_commit', lambda *_: 'fixture')
    monkeypatch.setattr(remote, 'write_build_evidence', lambda *_a, **_k: tmp_path / 'evidence.zip')
    retrieved = []
    events = []
    def retrieve(_root, _cli, key, identifier, url, _commit, _version, _token, _logs, _release, _log, _emit, finish):
        retrieved.append((service.now, key, identifier))
        finish(key, 0, 'fake validated retrieval', url=url)
    def emit(*event):
        events.append(event)
        if on_event:
            on_event(*event)
    monkeypatch.setattr(remote, '_retrieve', retrieve)
    results = remote.run_remote_builds(tmp_path, service.cli(), keys, commit, TOKEN,
        log_dir=tmp_path / 'logs', release_dir=tmp_path / 'release', cancelled=lambda: service.stop,
        emit=emit, between=between, appear_seconds=appear, sleep=service.sleep, clock=lambda: service.now,
        poll_seconds=0)
    return results, retrieved, events


def test_linux_discovery_paces_only_admission_and_keeps_execution_concurrent(tmp_path, monkeypatch):
    service = Service(delay=1)
    between = []
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'),
                               between=lambda: between.append(list(service.dispatched)), appear=6)
    assert service.dispatched == [(0.0, 'screensaver'), (0.0, LINUX)]
    assert service.delay <= service.now < 6
    assert all(result.ok for result in results.values())
    # No run was completed/retrieved to admit the next; the existing between owner sees both admitted builds.
    assert between == [service.dispatched] and all(when >= service.delay for when, *_ in retrieved)
    calls = [args for _, stopped, args in service.calls if not stopped]
    assert next(i for i, args in enumerate(calls) if args[1] == 'api') < next(
        i for i, args in enumerate(calls) if args[1:3] == ['run', 'view'])
    log = results[LINUX].log_path.read_text()
    assert 'Request identity:' in log and SHA in log and TOKEN in log and 'Verified exact GitHub run 101' in log


@pytest.mark.parametrize('field', ['id', 'path', 'event', 'head_sha', 'display_title'])
def test_linux_identity_mismatch_is_loud_without_blocking_windows(tmp_path, monkeypatch, field):
    service = Service(mismatch=field)
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'))
    assert service.dispatched == [(0.0, 'screensaver'), (0.0, LINUX)] and not service.cancelled
    assert [key for _, key, _ in retrieved] == ['screensaver'] and results['screensaver'].ok
    assert 'identity refused' in results[LINUX].detail and field in results[LINUX].detail


def test_duplicate_exact_titles_are_never_guessed_or_redispatched(tmp_path, monkeypatch):
    service = Service(duplicate=True)
    results, retrieved, _ = run(tmp_path, monkeypatch, service)
    assert 'ambiguous' in results[LINUX].detail and len(service.dispatched) == 1 and not retrieved


def test_bounded_visibility_retains_recovery_identity_without_guessing_startup_failure(tmp_path, monkeypatch):
    service = Service(delay=999)
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'))
    assert service.now == 3 and service.dispatched == [(0, 'screensaver'), (0, LINUX)]
    assert [key for _, key, _ in retrieved] == ['screensaver'] and results['screensaver'].ok
    detail = results[LINUX].detail
    assert 'visibility pending' in detail.lower() and f'--commit {SHA} --token {TOKEN}' in detail


@pytest.mark.parametrize('visible', [False, True])
def test_stop_before_visibility_uses_exact_cancellation_runner(tmp_path, monkeypatch, visible):
    service = Service(delay=999)
    service.stop_at = 1
    service.visible_after_stop = visible
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'))
    assert results[LINUX].aborted and results['screensaver'].aborted and not retrieved
    assert service.dispatched == [(0, 'screensaver'), (0, LINUX)]
    assert service.cancelled == ([101, 100] if visible else [100])
    stopped_calls = [args for _, stopped, args in service.calls if stopped]
    assert stopped_calls[0][1:3] == ['run', 'list'] and '--commit' in stopped_calls[0]
    if visible:
        assert stopped_calls[1][1] == 'api'
    else:
        assert 'not uniquely visible to cancel' in results[LINUX].detail
        assert f'--commit {SHA} --token {TOKEN}' in results[LINUX].detail


def test_stop_after_verified_id_cancels_that_run_without_rediscovery(tmp_path, monkeypatch):
    service = Service()
    def event(kind, key, _value):
        if kind == 'link' and key == LINUX:
            service.stop = True
    results, retrieved, _ = run(tmp_path, monkeypatch, service, on_event=event)
    assert results[LINUX].aborted and service.cancelled == [100] and not retrieved
    assert [args[1:3] for _, stopped, args in service.calls if stopped] == [['run', 'cancel']]


@pytest.mark.parametrize('error', ['cancel', 'error'])
def test_possibly_accepted_dispatch_response_never_causes_redispatch(tmp_path, monkeypatch, error):
    service = Service()
    service.dispatch_error = error
    results, retrieved, _ = run(tmp_path, monkeypatch, service)
    assert len(service.dispatched) == 1
    assert ('outcome uncertain' in results[LINUX].log_path.read_text())
    assert (results[LINUX].aborted and service.cancelled == [100]) if error == 'cancel' else results[LINUX].ok
    assert bool(retrieved) is (error == 'error')


def test_stop_does_not_cancel_a_mismatched_run(tmp_path, monkeypatch):
    service = Service(delay=999, mismatch='head_sha')
    service.stop_at = 1
    results, _, _ = run(tmp_path, monkeypatch, service)
    assert results[LINUX].aborted and not service.cancelled
    assert 'not uniquely visible' in results[LINUX].detail


def test_existing_windows_only_dispatches_are_still_admitted_up_front(tmp_path, monkeypatch):
    service = Service()
    results, _, _ = run(tmp_path, monkeypatch, service, keys=('screensaver', 'dashboard'))
    assert service.dispatched == [(0, 'screensaver'), (0, 'dashboard')]
    assert all(result.ok for result in results.values())


def test_linux_timeout_does_not_abandon_an_already_admitted_windows_build(tmp_path, monkeypatch):
    service = Service(delay=999)
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=('screensaver', LINUX, 'dashboard'))
    assert service.dispatched == [(0, 'screensaver'), (0, 'dashboard'), (0, LINUX)]
    assert results['screensaver'].ok and results['dashboard'].ok
    assert [key for _, key, _ in retrieved] == ['screensaver', 'dashboard'] and not results[LINUX].ok


def test_stop_before_dispatch_never_contacts_github(tmp_path, monkeypatch):
    service = Service()
    service.stop = True
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'))
    assert not service.calls and not retrieved and all(result.aborted for result in results.values())


def test_stop_query_failure_retains_uncertainty_without_guessing_a_run(tmp_path, monkeypatch):
    service = Service(delay=999)
    service.stop_at = 1
    service.stop_query_error = True
    results, retrieved, _ = run(tmp_path, monkeypatch, service)
    assert results[LINUX].aborted and not retrieved and not service.cancelled
    assert 'not uniquely visible to cancel' in results[LINUX].detail
    assert f'--commit {SHA} --token {TOKEN}' in results[LINUX].detail
    assert 'identity query failed' in results[LINUX].log_path.read_text()


def test_mixed_batch_has_one_visibility_budget_including_dispatch_time(tmp_path, monkeypatch):
    service = Service(delay=999)
    service.dispatch_seconds = 0.5
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'), appear=3)
    assert service.now == 3 and results['screensaver'].ok and not results[LINUX].ok
    assert [key for _, key, _ in retrieved] == ['screensaver']
    assert max(service.query_timeouts) <= 2  # The two dispatch calls consumed one second of the shared budget.


def test_list_and_full_identity_queries_share_remaining_budget(tmp_path, monkeypatch):
    service = Service()
    service.query_seconds = 1
    results, _, _ = run(tmp_path, monkeypatch, service, appear=3)
    assert results[LINUX].ok and service.query_timeouts == [3, 2]
    service = Service()
    service.query_seconds = 2
    results, retrieved, _ = run(tmp_path / 'exhausted', monkeypatch, service, appear=3)
    assert not results[LINUX].ok and not retrieved and service.now == 3
    assert service.query_timeouts == [3, 1] and len(service.dispatched) == 1


@pytest.mark.parametrize('query_seconds', [2.5, 999])
def test_mixed_shared_startup_query_and_wait_cannot_extend_visibility_budget(tmp_path, monkeypatch, query_seconds):
    service = Service()
    service.windows_visible = False
    service.startup_seconds = query_seconds
    results, retrieved, _ = run(tmp_path, monkeypatch, service, keys=(LINUX, 'screensaver'), appear=3)
    assert service.now == 3 and results[LINUX].ok and not results['screensaver'].ok
    assert [key for _, key, _ in retrieved] == [LINUX]
    startup = [args for _, _, args in service.calls if '--json' in args and
               args[args.index('--json') + 1].startswith('conclusion,')]
    assert len(startup) == 1 and startup[0][startup[0].index('--workflow') + 1] == remote.WORKFLOW_FILE
