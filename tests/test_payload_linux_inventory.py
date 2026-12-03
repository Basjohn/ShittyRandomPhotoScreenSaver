from types import SimpleNamespace

import pytest

from tools import linux_payload_inventory as inv


def make_payload(root):
    binary = root / inv.PROFILES['screensaver'][1]
    module = root / 'rendering/native/_srpss_native_core.abi3.so'
    module.parent.mkdir(parents=True)
    binary.write_bytes(b'\x7fELFbinary')
    module.write_bytes(b'\x7fELFmodule')
    return binary, module


def test_recursive_inventory_and_unresolved_names(tmp_path, monkeypatch):
    make_payload(tmp_path)
    plugin = tmp_path / 'plugins/platforms/plugin.so'
    plugin.parent.mkdir(parents=True)
    plugin.write_bytes(b'\x7fELFplugin')
    calls = []
    facts = {'needed': ['libQt.so', 'libhost.so'], 'soname': None, 'rpath': None,
             'runpath': None, 'version_needed': {'libhost.so': ['V1']}, 'version_defined': []}
    monkeypatch.setattr(inv, 'parse_elf', lambda data: data)
    monkeypatch.setattr(inv, 'facts_record', lambda parsed: dict(facts))

    def runner(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(stdout='[Requesting program interpreter: /lib/ld.so]\n' if args[1] == '-l' else '')

    (tmp_path / 'libQt.so').write_bytes(b'\x7fELFlibrary')
    result = inv.inventory(tmp_path, 'screensaver', runner=runner, readelf='/private/readelf')
    assert len(result['files']) == 4 and len(calls) == 12
    assert all(call[0] == '/private/readelf' for call in calls)
    assert result['schema_version'] == 1
    assert result['external_soname_requirements'] == ['libhost.so']
    assert result['bundled_candidates']['libQt.so'] == ['libQt.so']
    assert all(f['interpreter'] == '/lib/ld.so' for f in result['files'])


def test_missing_required_and_bad_elf_refuse(tmp_path, monkeypatch):
    make_payload(tmp_path)
    with pytest.raises(ValueError):
        inv.inventory(tmp_path, 'screensaver', runner=lambda *a, **k: None)
    (tmp_path / inv.PROFILES['screensaver'][1]).unlink()
    monkeypatch.setattr(inv, 'parse_elf', lambda data: data)
    monkeypatch.setattr(inv, 'facts_record', lambda data: {'needed': [], 'soname': None})
    with pytest.raises(ValueError, match='missing'):
        inv.inventory(tmp_path, 'screensaver', runner=lambda *a, **k: SimpleNamespace(stdout=''))


def test_escaping_symlink_refuses(tmp_path, monkeypatch):
    payload = tmp_path / 'payload'
    payload.mkdir()
    make_payload(payload)
    try:
        (payload / 'outside').symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip('symlink creation unavailable')
    monkeypatch.setattr(inv, 'parse_elf', lambda data: data)
    monkeypatch.setattr(inv, 'facts_record', lambda data: {'needed': [], 'soname': None})
    with pytest.raises(ValueError, match='escapes'):
        inv.inventory(payload, 'screensaver', runner=lambda *a, **k: SimpleNamespace(stdout=''))


def test_missing_readelf_refuses(tmp_path, monkeypatch):
    make_payload(tmp_path)
    monkeypatch.setattr(inv, 'parse_elf', lambda data: data)
    monkeypatch.setattr(inv, 'facts_record', lambda data: {'needed': [], 'soname': None})
    def missing(*args, **kwargs):
        raise FileNotFoundError('readelf')
    with pytest.raises(FileNotFoundError):
        inv.inventory(tmp_path, 'screensaver', runner=missing)
