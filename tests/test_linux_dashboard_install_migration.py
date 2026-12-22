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
    def payload():
        folder = tmp_path / 'payload-dashboard'
        folder.mkdir()
        for name in (linux_build.BINARY, 'themes/a', 'presets/visualizer_modes/a',
                     'resources/tutuogg.ogg', 'resources/jedimodeyall.mp3'):
            p = folder / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('test')
        (folder / 'install.sh').write_text(linux_build.install_script())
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


def test_seed_initializes_once_without_installing_and_preserves_existing(install):
    home, data, payload, run = install
    dash = payload()
    shared = data / 'SRPSS'
    themes = shared / 'themes'
    themes.mkdir(parents=True)
    (themes / 'authored').write_text('keep')
    first = run(dash, '--seed-missing-data')
    assert first.returncode == 0, first.stderr
    assert (themes / 'authored').read_text() == 'keep' and not (themes / 'a').exists()
    assert (shared / 'presets/visualizer_modes/a').read_text() == 'test'
    assert (shared / 'sounds/tutuogg.ogg').read_text() == 'test'
    (shared / 'presets/visualizer_modes/a').write_text('authored')
    second = run(dash, '--seed-missing-data')
    assert second.returncode == 0, second.stderr
    assert (shared / 'presets/visualizer_modes/a').read_text() == 'authored'
    assert not (home / '.local/opt').exists() and not (home / '.local/bin').exists()
    assert not (data / 'applications').exists()


LIST = 'shipped-older-themes.txt'      # which older files were ever shipped: always the bundled one, like the documents


def _with_documents(source, **documents):
    for name, text in documents.items():
        (source / f'themes/{name}.srappearance').write_text(text)
    (source / f'themes/{LIST}').write_text('list')
    return source


def test_seed_gives_an_earlier_themes_folder_the_appearance_themes_it_lacks(install):
    _, data, payload, run = install
    dash = _with_documents(payload(), one='shipped one', two='shipped two')
    themes = data / 'SRPSS/themes'
    themes.mkdir(parents=True)
    (themes / 'mine.srtheme').write_text('keep')
    (themes / 'one.srappearance').write_text('here already')
    result = run(dash, '--seed-missing-data')
    assert result.returncode == 0, result.stderr
    assert {path.name: path.read_text() for path in themes.iterdir()} == {
        'mine.srtheme': 'keep', 'one.srappearance': 'here already', 'two.srappearance': 'shipped two', LIST: 'list'}


@pytest.mark.parametrize('keep', [False, True])
def test_an_install_replaces_the_appearance_themes_and_never_removes_a_theme_the_user_made(install, keep):
    _, data, payload, run = install
    dash = _with_documents(payload(), one='shipped one')
    themes = data / 'SRPSS/themes'
    themes.mkdir(parents=True)
    for name, text in {'mine.srtheme': 'keep', 'a': 'earlier', 'one.srappearance': 'earlier',
                       'gone.srappearance': 'earlier', LIST: 'earlier'}.items():
        (themes / name).write_text(text)
    result = run(dash, *(['--keep-themes'] if keep else []))
    assert result.returncode == 0, result.stderr
    assert {path.name: path.read_text() for path in themes.iterdir()} == {
        'mine.srtheme': 'keep', 'a': 'earlier' if keep else 'test', 'one.srappearance': 'shipped one', LIST: 'list'}


def test_seed_refuses_incomplete_payload_and_wrong_type_without_overwrite(install):
    _, data, payload, run = install
    source = payload()
    (source / 'resources/tutuogg.ogg').unlink()
    assert run(source, '--seed-missing-data').returncode != 0
    assert not (data / 'SRPSS').exists()
    (source / 'resources/tutuogg.ogg').write_text('test')
    shared = data / 'SRPSS'
    shared.mkdir(parents=True)
    (shared / 'themes').write_text('not a catalogue')
    result = run(source, '--seed-missing-data')
    assert result.returncode != 0 and (shared / 'themes').read_text() == 'not a catalogue'
    assert not (shared / 'presets').exists()


def test_seed_ignores_relative_xdg_data_home(install):
    home, data, payload, run = install
    source = payload()
    run.env['XDG_DATA_HOME'] = 'relative-data'
    result = run(source, '--seed-missing-data')
    assert result.returncode == 0, result.stderr
    assert (data / 'SRPSS/themes/a').is_file()
    assert not (source / 'relative-data').exists()


def test_seed_reports_lock_acquisition_failure(install, tmp_path):
    _, data, payload, run = install
    source = payload()
    fakebin = tmp_path / 'flock-bin'
    fakebin.mkdir()
    flock = fakebin / 'flock'
    flock.write_text('#!/bin/sh\nexit 1\n')
    flock.chmod(0o755)
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    result = run(source, '--seed-missing-data')
    assert result.returncode != 0 and 'deployment lock within 30 seconds' in result.stderr
    assert not (data / 'SRPSS/themes').exists()


def test_seed_refuses_symlink_lock_without_modifying_target(install, tmp_path):
    _, data, payload, run = install
    source = payload()
    shared = data / 'SRPSS'
    shared.mkdir(parents=True)
    authored = tmp_path / 'authored'
    authored.write_text('preserve')
    (shared / '.deployment.lock').symlink_to(authored)
    result = run(source, '--seed-missing-data')
    assert result.returncode != 0 and 'Invalid shared data deployment lock' in result.stderr
    assert authored.read_text() == 'preserve'


def test_seed_refuses_symlink_shared_root(install, tmp_path):
    _, data, payload, run = install
    source = payload()
    target = tmp_path / 'authored-data'
    target.mkdir()
    (target / 'keep').write_text('preserve')
    data.mkdir(parents=True)
    (data / 'SRPSS').symlink_to(target, target_is_directory=True)
    result = run(source, '--seed-missing-data')
    assert result.returncode != 0 and 'Invalid shared data root' in result.stderr
    assert sorted(p.name for p in target.iterdir()) == ['keep']
    assert (target / 'keep').read_text() == 'preserve'


def test_seed_copy_failure_leaves_no_partial_catalogues(install, tmp_path):
    _, data, payload, run = install
    source = payload()
    fakebin = tmp_path / 'seed-bin'
    fakebin.mkdir()
    cp = fakebin / 'cp'
    cp.write_text('#!/bin/sh\nexit 1\n')
    cp.chmod(0o755)
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    assert run(source, '--seed-missing-data').returncode != 0
    shared = data / 'SRPSS'
    assert not (shared / 'themes').exists()
    assert not (shared / 'presets/visualizer_modes').exists()
    assert not list(shared.glob('.srpss-seed.*'))


def test_seed_publication_failure_rolls_back_new_data(install, tmp_path):
    _, data, payload, run = install
    source = payload()
    fakebin = tmp_path / 'mv-bin'
    fakebin.mkdir()
    mv = fakebin / 'mv'
    real_mv = shutil.which('mv')
    assert real_mv
    mv.write_text(f'#!/bin/sh\nfor arg do case "$arg" in */sounds/tutuogg.ogg) exit 1;; esac; done\nexec "{real_mv}" "$@"\n')
    mv.chmod(0o755)
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    assert run(source, '--seed-missing-data').returncode != 0
    shared = data / 'SRPSS'
    assert not (shared / 'themes').exists()
    assert not (shared / 'presets/visualizer_modes').exists()
    assert not (shared / 'sounds/tutuogg.ogg').exists()
    assert not list(shared.glob('.srpss-seed.*'))


def test_seed_concurrent_runs_serialize(install):
    _, data, payload, run = install
    folders = [payload()] * 2
    children = [subprocess.Popen([shutil.which('bash'), str(folder / 'install.sh'), '--seed-missing-data'],
                                 cwd=folder, env=run.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                for folder in folders]
    for child in children:
        out, err = child.communicate(timeout=20)
        assert child.returncode == 0, (out, err)
    shared = data / 'SRPSS'
    assert (shared / 'themes/a').is_file()
    assert (shared / 'presets/visualizer_modes/a').is_file()
    assert all((shared / 'sounds' / name).is_file() for name in ('tutuogg.ogg', 'jedimodeyall.mp3'))


def test_old_install_migrates_from_its_own_directory_without_touching_settings(install):
    home, data, payload, run = install
    old = _legacy(home)
    source = payload()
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
    source = payload()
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


def test_legacy_uninstall_and_older_screensaver_preservation(install):
    home, data, payload, run = install
    old = _legacy(home)
    dash = payload()
    # An older release's Screensaver install is still on disk: it needs the shared catalogues.
    older = home / '.local/opt/srpss'
    older.mkdir(parents=True)
    (older / 'srpss-screensaver').write_text('older')
    shared = data / 'SRPSS/themes/a'
    shared.parent.mkdir(parents=True)
    shared.write_text('shared')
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
    assert shared.exists() and (older / 'srpss-screensaver').exists()


def test_unrecognised_or_symlink_legacy_refuses(install):
    home, _, payload, run = install
    source = payload()
    old = home / '.local/opt/srpss-mc'
    old.mkdir(parents=True)
    assert run(source).returncode != 0
    old.rmdir()
    old.symlink_to(source, target_is_directory=True)
    result = run(source)
    assert result.returncode != 0 and old.is_symlink()


def test_unrecognised_canonical_is_never_deleted(install):
    home, _, payload, run = install
    source = payload()
    target = home / '.local/opt/srpss-dashboard'
    target.mkdir(parents=True)
    (target / 'srpss-dashboard').write_text('unrelated')
    for args in ((), ('--uninstall',)):
        result = run(source, *args)
        assert result.returncode != 0 and 'Unrecognised' in result.stderr
        assert (target / 'srpss-dashboard').read_text() == 'unrelated'


def test_installed_source_alias_and_symlinked_home_refuse_self_deletion(install, tmp_path):
    home, _, payload, run = install
    source = payload()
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
    source = payload()
    target = home / '.local/opt/srpss-dashboard'
    target.parent.mkdir(parents=True)
    target.symlink_to(source, target_is_directory=True)
    assert run(source).returncode != 0 and target.is_symlink()
    assert run(source, '--uninstall').returncode != 0 and target.is_symlink()


def test_failed_copy_retains_legacy_and_removes_partial_target(install, tmp_path, monkeypatch):
    home, _, payload, run = install
    old = _legacy(home)
    source = payload()
    fakebin = tmp_path / 'fakebin'
    fakebin.mkdir()
    cp = fakebin / 'cp'
    cp.write_text('#!/bin/sh\nexit 1\n')
    cp.chmod(0o755)
    monkeypatch.setenv('PATH', str(fakebin) + os.pathsep + os.environ['PATH'])
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    result = run(source)
    assert result.returncode != 0 and 'prior installation restored' in result.stderr
    assert (old / 'srpss-dashboard').read_text() == 'old'
    assert not (home / '.local/opt/srpss-dashboard').exists()


@pytest.mark.parametrize('failure', ['catalogue', 'publish'])
def test_upgrade_failure_restores_prior_install_and_shared_data(install, tmp_path, failure):
    home, data, payload, run = install
    source = payload()
    assert run(source).returncode == 0
    binary, install_id = linux_build.BINARY, linux_build.INSTALL_ID
    target = home / '.local/opt' / install_id
    (target / binary).write_text('old binary')
    (data / 'SRPSS/themes/a').write_text('old theme')
    (data / 'SRPSS/presets/visualizer_modes/a').write_text('old preset')
    (source / binary).write_text('new binary')
    (source / 'themes/a').write_text('new theme')
    (source / 'presets/visualizer_modes/a').write_text('new preset')
    link = home / '.local/bin' / binary
    desktop = data / 'applications' / (binary + '.desktop')
    previous_desktop = desktop.read_bytes()
    fakebin = tmp_path / 'fakebin'
    fakebin.mkdir()
    tool = fakebin / ('cp' if failure == 'catalogue' else 'mv')
    if failure == 'catalogue':
        tool.write_text('#!/bin/sh\ncase "$*" in *presets/visualizer_modes*) exit 41;; esac\nexec /usr/bin/cp "$@"\n')
    else:
        tool.write_text('#!/bin/sh\ncase "$*" in *"/new "*"/themes") exit 42;; esac\nexec /usr/bin/mv "$@"\n')
    tool.chmod(0o755)
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    result = run(source)
    assert result.returncode != 0, result.stdout
    assert (target / binary).read_text() == 'old binary'
    assert (data / 'SRPSS/themes/a').read_text() == 'old theme'
    assert (data / 'SRPSS/presets/visualizer_modes/a').read_text() == 'old preset'
    assert link.resolve() == target / binary and desktop.read_bytes() == previous_desktop
    assert not list(home.rglob('.srpss-install.*'))


def test_successful_upgrade_removes_transaction_stages(install):
    home, _, payload, run = install
    source = payload()
    assert run(source).returncode == 0
    assert run(source).returncode == 0
    assert not list(home.rglob('.srpss-install.*'))


def test_rollback_remove_failure_retains_backup_and_restores_earlier_targets(install, tmp_path):
    home, data, payload, run = install
    source = payload()
    assert run(source).returncode == 0
    binary, install_id = linux_build.BINARY, linux_build.INSTALL_ID
    target = home / '.local/opt' / install_id
    (target / binary).write_text('old binary')
    (data / 'SRPSS/presets/visualizer_modes/a').write_text('old preset')
    (source / binary).write_text('new binary')
    (source / 'presets/visualizer_modes/a').write_text('new preset')
    fakebin = tmp_path / 'fakebin'
    fakebin.mkdir()
    mv = fakebin / 'mv'
    mv.write_text('#!/bin/sh\ncase "$*" in *"/new "*"/themes") exit 42;; esac\nexec /usr/bin/mv "$@"\n')
    mv.chmod(0o755)
    rm = fakebin / 'rm'
    rm.write_text('#!/bin/sh\ncase "$*" in *"/presets/visualizer_modes") exit 43;; esac\nexec /usr/bin/rm "$@"\n')
    rm.chmod(0o755)
    run.env['PATH'] = str(fakebin) + os.pathsep + os.environ['PATH']
    result = run(source)
    assert result.returncode != 0 and 'backup retained at' in result.stderr
    assert (target / binary).read_text() == 'old binary'
    backups = list((data / 'SRPSS/presets').glob('.srpss-install.*/old/a'))
    assert len(backups) == 1 and backups[0].read_text() == 'old preset'
    assert (data / 'SRPSS/presets/visualizer_modes/a').read_text() == 'new preset'
