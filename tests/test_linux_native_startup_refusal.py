"""Linux startup must preserve the selected API and refuse missing native support."""
from types import SimpleNamespace

import pytest

from engine import runtime_destruction
from rendering.quick import bootstrap


@pytest.fixture
def owner(monkeypatch, qt_app):
    monkeypatch.setattr(bootstrap, '_owner', bootstrap._BackendOwner())
    monkeypatch.setattr(bootstrap, '_connect_quit_edge', lambda app: None)
    quits = []
    monkeypatch.setattr(runtime_destruction, 'request_application_quit', quits.append)
    monkeypatch.setattr(bootstrap, '_fall_back_before_any_window', lambda reason: pytest.fail('API fallback'))
    monkeypatch.setattr(bootstrap, '_degrade', lambda reason: pytest.fail('degraded display'))
    return quits


@pytest.mark.parametrize('api', ['opengl', 'vulkan'])
def test_missing_native_core_refuses_selected_api(owner, api, caplog):
    bootstrap._owner.backend = bootstrap.QuickBackend(api, api)
    def fail():
        raise RuntimeError('missing native fixture')
    with pytest.raises(RuntimeError, match='missing native fixture'):
        bootstrap.start_quick_backend(load_core=fail)
    assert bootstrap._owner.backend.api == api and not bootstrap._owner.started
    assert owner == ['quick_backend_start_failed'] and 'missing native fixture' in caplog.text


def test_vulkan_instance_refusal_keeps_api(owner, caplog):
    bootstrap._owner.backend = bootstrap.QuickBackend('vulkan', 'vulkan')
    core = SimpleNamespace(vulkan_instance=lambda: {'ok': False, 'error': 'no Vulkan device'})
    with pytest.raises(RuntimeError, match='no Vulkan device'):
        bootstrap.start_quick_backend(load_core=lambda: core)
    assert bootstrap._owner.backend.api == 'vulkan' and bootstrap._owner.core is None
    assert owner == ['quick_backend_start_failed'] and 'no Vulkan device' in caplog.text


def test_previous_failure_record_does_not_change_linux_choice(owner, tmp_path, monkeypatch):
    monkeypatch.setattr(bootstrap, '_consume_unfinished_starts', lambda *_: pytest.fail('start fallback record read'))
    monkeypatch.setattr(bootstrap, '_start_record_folder', lambda *_: pytest.fail('start fallback record folder'))
    selected = bootstrap._choose_quick_backend('vulkan', tmp_path, product_start=True)
    assert selected.api == 'vulkan' and not selected.fell_back


@pytest.mark.parametrize('failure', ['missing_core', 'unhosted', 'attach'])
def test_opengl_window_host_refusal(owner, failure, caplog):
    bootstrap._owner.backend = bootstrap.QuickBackend('opengl', 'opengl')
    class Window:
        pass
    window = Window()
    if failure == 'unhosted':
        bootstrap._owner.unhosted_windows.add(window)
    if failure != 'missing_core':
        def fail(_window):
            raise RuntimeError('attach refused')
        bootstrap._owner.core = SimpleNamespace(attach_host=fail)
    with pytest.raises(RuntimeError, match='window'):
        bootstrap.host_quick_window(window)
    assert bootstrap._owner.backend.api == 'opengl'
    assert owner == ['quick_backend_start_failed']
    assert 'Degraded display' not in caplog.text


def test_vulkan_window_host_refusal_does_not_promise_fallback(owner, monkeypatch, caplog):
    bootstrap._owner.backend = bootstrap.QuickBackend('vulkan', 'vulkan')
    monkeypatch.setattr(bootstrap, '_connect_linux_vulkan_failure', lambda window: None)
    monkeypatch.setattr(bootstrap, '_record_failed_start', lambda reason: pytest.fail('fallback record'))
    def fail(_window):
        raise RuntimeError('attach refused')
    bootstrap._owner.core = SimpleNamespace(attach_host=fail)
    with pytest.raises(RuntimeError, match='attach refused'):
        bootstrap.host_quick_window(object())
    assert bootstrap._owner.backend.api == 'vulkan'
    assert owner == ['quick_backend_start_failed']
    assert 'next start runs on OpenGL' not in caplog.text


def test_window_failure_preserves_existing_owner_until_shutdown(owner):
    bootstrap._owner.backend = bootstrap.QuickBackend('opengl', 'opengl')
    bootstrap._owner.started = True
    def fail(_window):
        raise RuntimeError('attach refused')
    core = SimpleNamespace(attach_host=fail)
    host = object()
    bootstrap._owner.core = core
    bootstrap._owner.window_hosts[42] = host
    with pytest.raises(RuntimeError, match='attach refused'):
        bootstrap.host_quick_window(object())
    assert bootstrap._owner.started
    assert bootstrap._owner.core is core
    assert bootstrap._owner.window_hosts[42] is host
    assert owner == ['quick_backend_start_failed']
