"""Real shell migration controls on test-owned Linux homes; no product installation."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from tools import linux_build


@pytest.fixture
def install(tmp_path):
    bash = shutil.which('bash')
    if not bash:
        pytest.skip('bash required')
    home = tmp_path / 'home'
    home.mkdir()
    data = home / '.local/share'
    env = {**os.environ, 'HOME': str(home), 'XDG_DATA_HOME': str(data)}
    def payload(profile):
        folder = tmp_path / f'payload-{profile}'
        folder.mkdir()
        for name in (linux_build.PROFILES[profile][1], 'themes/a', 'presets/visualizer_modes/a',
                     'resources/tutuogg.ogg', 'resources/jedimodeyall.mp3'):
            p = folder / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('test')
        (folder / 'install.sh').write_text(linux_build.install_script(profile))
        return folder
    def run(folder, *args):
        return subprocess.run([bash, str(folder / 'install.sh'), *args], cwd=folder, env=env,
                              capture_output=True, text=True)
    run.env = env
    return home, data, payload, run


def _legacy(home):
    old = home / '.local/opt/srpss-mc'
    old.mkdir(parents=True)
    for relative in ('srpss-dashboard', 'install.sh', 'themes/a', 'presets/visualizer_modes/a',
                     'resources/tutuogg.ogg', 'resources/jedimodeyall.mp3'):
        item = old / relative
        item.parent.mkdir(parents=True, exist_ok=True)
        item.write_text('old')
    return old


def test_old_install_migrates_from_its_own_directory_without_touching_settings(install):
    home, data, payload, run = install
    old = _legacy(home)
    source = payload('dashboard')
    shutil.copytree(source, old, dirs_exist_ok=True)
    user = data / 'SRPSS_Dashboard/settings_v2.json'
    cache = data / 'SRPSS/cache/value'
    for p in (user, cache):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('authored')
    result = run(old)
    assert result.returncode == 0, result.stderr
    target = home / '.local/opt/srpss-dashboard'
    assert not old.exists() and (target / 'srpss-dashboard').is_file()
    assert (home / '.local/bin/srpss-dashboard').resolve() == target / 'srpss-dashboard'
    assert all(p.read_text() == 'authored' for p in (user, cache))


def test_conflict_and_incomplete_refuse_without_mutation(install):
    home, _, payload, run = install
    old = _legacy(home)
    source = payload('dashboard')
    new = home / '.local/opt/srpss-dashboard'
    new.mkdir()
    (new / 'marker').write_text('new')
    for args in ((), ('--uninstall',)):
        result = run(source, *args)
        assert result.returncode != 0 and 'conflict' in result.stderr
        assert (new / 'marker').read_text() == 'new' and (old / 'srpss-dashboard').read_text() == 'old'
    shutil.rmtree(new)
    (source / 'resources/tutuogg.ogg').unlink()
    assert run(source).returncode != 0
    assert not new.exists() and (old / 'srpss-dashboard').read_text() == 'old'


def test_legacy_uninstall_and_screensaver_peer_preservation(install):
    home, data, payload, run = install
    old = _legacy(home)
    saver, dash = payload('screensaver'), payload('dashboard')
    assert run(saver).returncode == 0
    shared = data / 'SRPSS/themes/a'
    assert shared.exists()
    assert run(saver, '--uninstall').returncode == 0
    assert shared.exists() and old.exists()
    legacy_bin = home / '.local/bin/srpss-mc'
    legacy_bin.parent.mkdir(parents=True, exist_ok=True)
    legacy_bin.write_text('legacy')
    legacy_desktop = data / 'applications/srpss-mc.desktop'
    legacy_desktop.parent.mkdir(parents=True, exist_ok=True)
    legacy_desktop.write_text('legacy')
    legacy_settings = data / 'applications/srpss-mc-settings.desktop'
    legacy_settings.write_text('legacy')
    assert run(dash, '--uninstall').returncode == 0
    assert not old.exists()
    assert not any(p.exists() for p in (legacy_bin, legacy_desktop, legacy_settings))


def test_unrecognised_or_symlink_legacy_refuses(install):
    home, _, payload, run = install
    source = payload('dashboard')
    old = home / '.local/opt/srpss-mc'
    old.mkdir(parents=True)
    assert run(source).returncode != 0
    old.rmdir()
    old.symlink_to(source, target_is_directory=True)
    result = run(source)
    assert result.returncode != 0 and old.is_symlink()


@pytest.mark.parametrize('order', [('screensaver', 'dashboard'), ('dashboard', 'screensaver')])
def test_both_profile_install_orders_and_uninstall_peer(install, order):
    home, data, payload, run = install
    folders = {key: payload(key) for key in order}
    for key in order:
        assert run(folders[key]).returncode == 0
    assert run(folders[order[0]], '--uninstall').returncode == 0
    remaining = linux_build.PROFILES[order[1]]
    assert (home / '.local/opt' / remaining[2] / remaining[1]).is_file()
    assert (data / 'SRPSS/themes/a').is_file()


def test_unrecognised_canonical_is_never_deleted(install):
    home, _, payload, run = install
    source = payload('dashboard')
    target = home / '.local/opt/srpss-dashboard'
    target.mkdir(parents=True)
    (target / 'srpss-dashboard').write_text('unrelated')
    for args in ((), ('--uninstall',)):
        result = run(source, *args)
        assert result.returncode != 0 and 'Unrecognised' in result.stderr
        assert (target / 'srpss-dashboard').read_text() == 'unrelated'


def test_installed_source_alias_and_symlinked_home_refuse_self_deletion(install, tmp_path):
    home, _, payload, run = install
    source = payload('dashboard')
    assert run(source).returncode == 0
    target = home / '.local/opt/srpss-dashboard'
    alias = tmp_path / 'alias'
    alias.symlink_to(target, target_is_directory=True)
    result = run(alias)
    assert result.returncode != 0 and 'inside the target' in result.stderr
    assert (target / 'srpss-dashboard').is_file()
    real_opt = home / '.local/opt'
    moved = home / '.local/real-opt'
    real_opt.rename(moved)
    real_opt.symlink_to(moved, target_is_directory=True)
    result = run(moved / 'srpss-dashboard')
    assert result.returncode != 0 and 'inside the target' in result.stderr
    assert (moved / 'srpss-dashboard/srpss-dashboard').is_file()


def test_symlink_canonical_is_refused(install):
    home, _, payload, run = install
    source = payload('dashboard')
    target = home / '.local/opt/srpss-dashboard'
    target.parent.mkdir(parents=True)
    target.symlink_to(source, target_is_directory=True)
    assert run(source).returncode != 0 and target.is_symlink()
    assert run(source, '--uninstall').returncode != 0 and target.is_symlink()


def test_failed_copy_retains_legacy_and_removes_partial_target(install, tmp_path, monkeypatch):
    home, _, payload, run = install
    old = _legacy(home)
    source = payload('dashboard')
    fakebin = tmp_path / 'fakebin'
    fakebin.mkdir()
    cp = fakebin / 'cp'
    cp.write_text('#!/bin/sh\nmkdir -p "$3"\nprintf partial > "$3/partial"\nexit 1\n')
    cp.chmod(0o755)
    monkeypatch.setenv('PATH', str(fakebin) + os.pathsep + os.environ['PATH'])
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    result = run(source)
    assert result.returncode != 0 and 'incomplete target removed' in result.stderr
    assert 'legacy Dashboard retained' in result.stderr
    assert (old / 'srpss-dashboard').read_text() == 'old'
    assert not (home / '.local/opt/srpss-dashboard').exists()
