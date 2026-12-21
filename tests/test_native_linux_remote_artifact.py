"""Portable artifact controls: synthetic ELF and fake reports, no native import/build/GUI."""
import copy
import hashlib
import json
import shutil
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native.elf_check import ElfFacts, parse_elf
from rendering.native.linux_runtime import MappedLibrary, dependency_closure
from tools import github_remote_build as remote
from tools.linux_native_inventory import facts_record, glibc_problems

TARGET = remote.MODULE_TARGETS['native_module_linux']
TOKEN = '20261202_120000_000001'
QT = ('Core', 'Gui', 'Qml', 'Quick')
NAMES = (*(f'libQt6{name}.so.6' for name in QT), 'libstdc++.so.6', 'libgcc_s.so.1', 'libc.so.6')
CONTRACT = dict(native_abi=91, limited_api=0x030A0000, pyside6_pin='7.8.9.1')


def image(version='GLIBC_2.35', runpath=None):
    """A sectionless amd64 shared object requiring our declared fixture providers."""
    data = bytearray(4096)
    struct.pack_into('<16sHHIQQQIHHHHHH', data, 0, b'\x7fELF\x02\x01\x01' + b'\0' * 9,
                     3, 62, 1, 0, 64, 0, 0, 64, 56, 2, 0, 0, 0)
    struct.pack_into('<IIQQQQQQ', data, 64, 1, 4, 0, 0x1000, 0, len(data), len(data), 4096)
    strings = b'\0'
    indexes = {}
    for name in (*NAMES, version, *( (runpath,) if runpath else ())):
        indexes[name] = len(strings)
        strings += name.encode() + b'\0'
    data[1024:1024 + len(strings)] = strings
    tags = [(5, 0x1400), (10, len(strings)), *((1, indexes[name]) for name in NAMES),
            (0x6ffffffe, 0x1800), (0x6fffffff, 1)]
    if runpath:
        tags.append((29, indexes[runpath]))
    tags.append((0, 0))
    struct.pack_into('<IIQQQQQQ', data, 120, 2, 4, 256, 0x1100, 0, len(tags) * 16, len(tags) * 16, 8)
    for i, pair in enumerate(tags):
        struct.pack_into('<qQ', data, 256 + 16 * i, *pair)
    struct.pack_into('<HHIII', data, 2048, 1, 1, indexes['libc.so.6'], 16, 0)
    struct.pack_into('<IHHII', data, 2064, 0, 0, 2, indexes[version], 0)
    return bytes(data)


@pytest.fixture
def artifact(tmp_path):
    root = tmp_path / 'staging'
    module = root / 'release' / TARGET.primary
    module.parent.mkdir(parents=True)
    module.write_bytes(image())
    shader = module.parent / 'shaders/a.comp.qsb'
    shader.parent.mkdir()
    shader.write_bytes(b'fixture shader')
    system = dict(distribution='ubuntu', release='22.04', architecture='x86_64', libc='glibc', libc_version='2.35')
    origins = {name: ('/runner/venv/PySide6/Qt/lib/' if name.startswith('libQt6')
                      else '/usr/lib/x86_64-linux-gnu/') + name for name in NAMES}
    candidate = '/runner/build/_srpss_native_core.abi3.so'
    compiler = dict(id='gcc', version='fixture compiler', major=11, minor=2, patch=3)
    stdlib = dict(id='libstdc++', headers_release=11, headers_date=20261202, cxx11_abi=1)
    runtime = dict(module=TARGET.module_name, abi=CONTRACT['native_abi'], py_limited_api=CONTRACT['limited_api'],
                   qt_compiled='7.8.9', qt_runtime='7.8.9', with_quick=True, platform='linux', architecture='x86_64',
                   compiler=compiler, stdlib_compiled=stdlib, module_path=candidate,
                   loaded_modules=origins, loaded_module_status={name: {'state': 'available'} for name in NAMES},
                   loaded_module_candidates={name: [{'path': path, 'error': None}] for name, path in origins.items()})
    checks = dict(import_='ok', qt_compiled=True, qt_runtime=True, with_quick=True, platform=True, architecture=True)
    checks['import'] = checks.pop('import_')
    checks['own mapped image'] = True
    checks.update({f'libQt6{name}.so.6 from PySide6': True for name in QT})
    report = dict(ok=True, checks=checks, runtime_info=runtime, module_path=candidate,
                  module_sha256=hashlib.sha256(module.read_bytes()).hexdigest())
    providers = []
    for name in NAMES:
        facts = ElfFacts((), name, None, None, {}, frozenset({'GLIBC_2.35'}) if name == 'libc.so.6' else frozenset())
        providers.append(dict(path=origins[name], sha256='a' * 64, **facts_record(facts), provenance=None, problems=[]))
    receipt = dict(schema=1, kind='elf-file-inventory', loaded_pyside=True, max_glibc=[2, 35], ok=True,
                   system=system, expected_qt_origins={name: path for name, path in origins.items() if name.startswith('libQt6')},
                   files=[dict(path=candidate, sha256=hashlib.sha256(module.read_bytes()).hexdigest(),
                               **facts_record(parse_elf(module.read_bytes())), problems=[], providers=providers)])
    manifest = dict(schema=1, target=TARGET.key, commit='c' * 40, version='1.2.3', token=TOKEN,
                    github_run_id='142', github_run_attempt='2', native_source=TARGET.source,
                    qt_version='7.8.9', qt_runtime='7.8.9', pyside6_version=CONTRACT['pyside6_pin'], with_quick=True,
                    platform='linux', architecture='x86_64', module_name=TARGET.module_name,
                    module_filename=module.name, native_abi=CONTRACT['native_abi'],
                    py_limited_api=CONTRACT['limited_api'], compiler=compiler, stdlib_compiled=stdlib,
                    linux_build=system)
    logs = root / 'logs'
    logs.mkdir()
    (logs / TARGET.build_log.format(token=TOKEN)).write_text('fixture build')
    def save():
        (logs / TARGET.import_report.format(token=TOKEN)).write_text(json.dumps(report))
        (logs / f'{TARGET.key}_elf_{TOKEN}.json').write_text(json.dumps(receipt))
        manifest['files'] = {path.relative_to(root).as_posix(): remote._file_entry(path)
                             for path in root.rglob('*') if path.is_file() and path.name != remote.MANIFEST_NAME}
        (root / remote.MANIFEST_NAME).write_text(json.dumps(manifest))
    save()
    return root, manifest, report, receipt, module, save


def validate(root):
    return remote.validate_staging(root, TARGET.key, commit='c' * 40, version='1.2.3', token=TOKEN,
                                   qt_version='7.8.9', shaders=('a.comp.qsb',), linux_contract=CONTRACT,
                                   expected_run_id='142', expected_run_attempt='2')


def test_complete_artifact_validates_without_resolving_runner_paths(artifact, monkeypatch):
    root, *_ = artifact
    # Scoped to the call: pytest's own temporary folder cleanup resolves paths after the test.
    with monkeypatch.context() as scoped:
        scoped.setattr(Path, 'resolve', lambda *a, **k: pytest.fail('runner paths must not resolve on Windows'))
        assert validate(root)['target'] == TARGET.key


@pytest.mark.parametrize('case', ['abi', 'api', 'pin', 'compiler', 'stdlib', 'platform', 'run', 'attempt',
                                 'check', 'origin', 'status', 'receipt', 'provider', 'extra-provider', 'floor',
                                 'private', 'rpath', 'malformed', 'facts', 'shader', 'missing-report',
                                 'missing-import-hash', 'changed-import-hash'])
def test_incompatible_artifacts_cannot_pass_via_ok_or_rehashed_reports(artifact, case):
    root, manifest, report, receipt, module, save = artifact
    if case in ('abi', 'api', 'pin', 'platform', 'run', 'attempt'):
        key = {'abi': 'native_abi', 'api': 'py_limited_api', 'pin': 'pyside6_version', 'platform': 'platform',
               'run': 'github_run_id', 'attempt': 'github_run_attempt'}[case]
        manifest[key] = 'wrong'
    elif case == 'compiler':
        manifest['compiler']['major'] = True
    elif case == 'stdlib':
        manifest['stdlib_compiled'].pop('headers_date')
    elif case == 'check':
        report['checks'].pop('qt_compiled')
    elif case == 'origin':
        report['runtime_info']['loaded_modules']['libQt6Core.so.6'] = '/other/Qt.so'
    elif case == 'status':
        report['runtime_info']['loaded_module_status']['libc.so.6']['state'] = 'ambiguous'
    elif case == 'receipt':
        receipt.pop('loaded_pyside')
    elif case == 'missing-import-hash':
        report.pop('module_sha256')
    elif case == 'changed-import-hash':
        report['module_sha256'] = 'f' * 64
    elif case == 'provider':
        receipt['files'][0]['providers'][-1]['version_defined'] = []
    elif case == 'extra-provider':
        extra = copy.deepcopy(receipt['files'][0]['providers'][-1])
        extra.update(soname='unneeded.so', path='/usr/lib/unneeded.so')
        receipt['files'][0]['providers'].append(extra)
    elif case in ('floor', 'private', 'rpath', 'malformed'):
        data = {'floor': image('GLIBC_2.36'), 'private': image('GLIBC_PRIVATE'),
                'rpath': image(runpath='/runner/sdk/lib'), 'malformed': b'MZ wrong platform'}[case]
        module.write_bytes(data)
        if case != 'malformed':
            receipt['files'][0].update(facts_record(parse_elf(data)), sha256=hashlib.sha256(data).hexdigest())
            if case in ('floor', 'private'):
                # Keep version closure satisfied: the independent floor/private guard must reject this.
                receipt['files'][0]['providers'][-1]['version_defined'].append(
                    'GLIBC_2.36' if case == 'floor' else 'GLIBC_PRIVATE')
            report['module_sha256'] = hashlib.sha256(data).hexdigest()
    elif case == 'facts':
        receipt['files'][0]['needed'] = []
    elif case == 'shader':
        (module.parent / 'shaders/a.comp.qsb').unlink()
    save()
    if case == 'missing-report':
        (root / 'logs' / TARGET.import_report.format(token=TOKEN)).unlink()
    with pytest.raises(remote.RemoteBuildError):
        validate(root)


@pytest.mark.parametrize('partial_copy', [False, True])
def test_nested_publish_and_failed_replacement_preserve_siblings(artifact, tmp_path, monkeypatch, partial_copy):
    root, *_ = artifact
    release = tmp_path / 'published'
    final = release / TARGET.payload_dirs[0]
    final.mkdir(parents=True)
    (final / 'old.so').write_bytes(b'old')
    sibling = final.parent / 'product'
    sibling.mkdir()
    (sibling / 'keep').write_bytes(b'sibling')
    real_move = shutil.move
    def fail(source, destination):
        if Path(destination) == final:
            if partial_copy:
                final.mkdir()
                (final / 'partial.so').write_bytes(b'incomplete cross-volume copy')
            raise PermissionError('fixture place failure')
        return real_move(source, destination)
    monkeypatch.setattr(remote.shutil, 'move', fail)
    with pytest.raises(remote.RemoteBuildError, match='previous payload was kept'):
        remote.publish_payload(root, release, TARGET.key)
    assert (final / 'old.so').read_bytes() == b'old' and (sibling / 'keep').read_bytes() == b'sibling'
    assert not list(final.parent.glob('.remote_previous_*'))
    monkeypatch.setattr(remote.shutil, 'move', real_move)
    remote.publish_payload(root, release, TARGET.key)
    assert (final / Path(TARGET.primary).name).is_file() and (sibling / 'keep').is_file()
    assert not list(final.parent.glob('.remote_previous_*'))


@pytest.mark.parametrize('soname', ['libc.so.6', 'ld-linux-x86-64.so.2', 'libm.so.6', 'libresolv.so.2'])
@pytest.mark.parametrize('provider', ['libc.so.6', 'ld-linux-x86-64.so.2'])
def test_private_glibc_requires_explicit_foundational_ubuntu_package_proof(soname, provider):
    facts = ElfFacts((provider,), soname, None, None,
                     {provider: frozenset({'GLIBC_PRIVATE'})}, frozenset())
    proof = dict(distribution='ubuntu', release='22.04', package='libc6:amd64', version='2.35-fixture',
                 file_list_verified=True, package_bytes_verified=True)
    assert glibc_problems(facts, (2, 35), proof) == []
    for changed in ({}, {**proof, 'distribution': 'debian'}, {**proof, 'release': '24.04'},
                    {**proof, 'package': 'other'}, {**proof, 'version': '2.36-fixture'},
                    {**proof, 'file_list_verified': False}, {**proof, 'package_bytes_verified': False}):
        assert glibc_problems(facts, (2, 35), changed)
    for unsupported in (None, 'distributed.so', 'libpthread.so.0'):
        assert glibc_problems(ElfFacts(facts.needed, unsupported, None, None,
                                      facts.version_needed, frozenset()), (2, 35), proof)
    wrong_provider = ElfFacts(('libm.so.6',), soname, None, None,
                             {'libm.so.6': frozenset({'GLIBC_PRIVATE'})}, frozenset())
    assert glibc_problems(wrong_provider, (2, 35), proof)
    newer = ElfFacts(facts.needed, soname, None, None,
                     {provider: frozenset({'GLIBC_PRIVATE', 'GLIBC_2.36'})}, frozenset())
    assert any('above requested floor' in problem for problem in glibc_problems(newer, (2, 35), proof))


def test_shared_closure_reports_only_needed_providers(tmp_path):
    facts = ElfFacts(('used.so',), None, None, None, {}, frozenset())
    provider = lambda name: MappedLibrary(tmp_path / name, 'fixture', ElfFacts((), name, None, None, {}, frozenset()))
    used, unused = provider('used.so'), provider('unused.so')
    result, problems = dependency_closure(facts, (used, unused), {'used.so': used.path}, verify_paths=False)
    assert result == (used,) and problems == []


def test_target_selection_and_default_cores_are_platform_specific():
    from tools import build_runner
    assert remote.module_target_for_source('native/core').key == 'native_module'
    assert remote.module_target_for_source('native/core', 'linux-x86_64') is TARGET
    assert TARGET.module_name == '_srpss_native_core'
    jobs = {job.key: job for job in build_runner.jobs_for_mode('github')}
    assert jobs[TARGET.key].script.name == TARGET.workflow and jobs[TARGET.key].default_selected     # both cores, 8 Dec
    assert jobs['native_module'].script.name == 'native-module.yml' and jobs['native_module'].default_selected


def test_missing_linux_workflow_only_disables_its_optional_row(monkeypatch):
    from tools import build_runner
    monkeypatch.setattr(build_runner.shutil, 'which', lambda name: name)
    monkeypatch.setattr(remote.GitHubCli, 'signed_in', lambda _: True)
    monkeypatch.setattr(remote.GitHubCli, 'actions_policy_problem', lambda _: None)
    monkeypatch.setattr(remote.GitHubCli, 'workflow_registered',
                        lambda _, workflow=remote.WORKFLOW_FILE: workflow != TARGET.workflow)
    commit = remote.PushedCommit('main', 'c' * 40, 'fixture', 'c' * 40)
    monkeypatch.setattr(remote, 'resolve_pushed_commit', lambda *_: commit)
    result = build_runner.PreflightResult()
    build_runner._github_preflight(result, build_runner.jobs_for_mode('github'), build_runner.REPO_ROOT)
    assert result.unavailable_jobs == {TARGET.key} and not result.errors


def test_manifest_creation_uses_commit_abi_api_and_exact_distribution_pin(artifact, monkeypatch):
    root, manifest, _, _, _, _ = artifact
    (root / 'requirements.txt').write_text('PySide6==7.8.9.1\n')
    (root / 'versioning.py').write_text('APP_VERSION = "1.2.3"\n')
    def git(_root, *args):
        if args == ('rev-parse', 'HEAD'):
            return 'c' * 40
        assert args[0] == 'show'
        if args[1].endswith(':requirements.txt'):
            return 'PySide6==7.8.9.1\n'
        if args[1].endswith(':native/core/src/abi.h'):
            return '#define SRPSS_NATIVE_CORE_ABI 91\n'
        assert args[1].endswith(':native/core/CMakeLists.txt')
        return 'Python_add_library(core MODULE USE_SABI 3.10 WITH_SOABI sources)'
    monkeypatch.setattr(remote, '_git', git)
    built = remote.build_manifest(root, TARGET.key, 'c' * 40, TOKEN, run_id='142', run_attempt='2',
                                   pyside6_version='7.8.9.1')
    assert built['native_abi'] == manifest['native_abi'] and built['py_limited_api'] == manifest['py_limited_api']
    assert 'msvc_version' not in built
    # A mutable working-tree pin is not the retrieval authority.
    (root / 'requirements.txt').write_text('PySide6==1.2.3\n')
    assert remote.linux_contract_at_commit(root, 'c' * 40) == CONTRACT


def test_staging_keeps_one_module_and_complete_existing_shader_inventory(artifact, tmp_path):
    root, _, _, _, module, _ = artifact
    source = root / TARGET.source / 'shaders'
    source.mkdir(parents=True)
    (source / 'a.comp').write_text('fixture')
    build = tmp_path / 'build'
    (build / 'generated').mkdir(parents=True)
    shutil.copy2(module, build / module.name)
    with pytest.raises(remote.RemoteBuildError, match='baked no'):
        remote.stage_native_module(root, build, TARGET.key)
    assert module.is_file()  # Incomplete input never wipes an accepted stage.
    (build / 'generated/a.comp.qsb').write_bytes(b'new fixture shader')
    remote.stage_native_module(root, build, TARGET.key)
    assert sorted(path.name for path in module.parent.iterdir()) == [module.name, 'shaders']


def test_inventory_applies_floor_to_resolved_providers_not_unrelated_maps(tmp_path, monkeypatch):
    from rendering.native import linux_runtime
    from tools import linux_native_inventory as owner
    candidate = tmp_path / '_srpss_native_core.abi3.so'
    candidate.write_bytes(image())
    loaded = []
    for name in NAMES:
        path = tmp_path / name
        path.touch()
        facts = ElfFacts((), name, None, None, {}, frozenset({'GLIBC_2.35', 'GLIBC_99.0'}) if name == 'libc.so.6' else frozenset())
        loaded.append(MappedLibrary(path, 'fixture', facts, sha256='a' * 64))
    unused = ElfFacts(('libc.so.6',), 'unused.so', None, None,
                      {'libc.so.6': frozenset({'GLIBC_99.0'})}, frozenset())
    loaded.append(MappedLibrary(tmp_path / 'unused.so', 'fixture', unused, sha256='b' * 64))
    expected = {image.facts.soname: image.path for image in loaded if image.facts.soname.startswith('libQt6')}
    monkeypatch.setattr(owner, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setattr(owner.platform, 'freedesktop_os_release', lambda: {'ID': 'fixture', 'VERSION_ID': 'fixture'})
    monkeypatch.setattr(linux_runtime, 'bound_pyside_origins', lambda: expected)
    monkeypatch.setattr(linux_runtime, 'mapped_libraries', lambda: tuple(loaded))
    receipt = owner.inventory([candidate], (2, 35), loaded_pyside=True)
    assert receipt['ok']
    assert {entry['soname'] for entry in receipt['files'][0]['providers']} == set(NAMES)
    # The same too-new requirement on an actually needed provider must fail.
    loaded[0] = MappedLibrary(loaded[0].path, 'fixture', ElfFacts(('libc.so.6',), NAMES[0], None, None,
        {'libc.so.6': frozenset({'GLIBC_99.0'})}, frozenset()), sha256='a' * 64)
    assert not owner.inventory([candidate], (2, 35), loaded_pyside=True)['ok']


@pytest.mark.parametrize('soname', ['libc.so.6', 'ld-linux-x86-64.so.2', 'libm.so.6', 'libresolv.so.2'])
def test_foundational_provenance_checks_package_registered_bytes(tmp_path, monkeypatch, soname):
    from tools import linux_native_inventory as owner
    path = tmp_path / soname
    data = b'declared fixture system image'
    path.write_bytes(data)
    facts = ElfFacts((), soname, None, None, {}, frozenset())
    observed = MappedLibrary(path, 'fixture', facts, sha256=hashlib.sha256(data).hexdigest())
    system = dict(distribution='ubuntu', release='22.04', architecture='x86_64', libc='glibc', libc_version='2.35')
    registered_md5 = hashlib.md5(data).hexdigest()
    def run(args, **kwargs):
        assert kwargs['check']
        assert 'libc6:amd64' in args
        if '--control-show' in args:
            return SimpleNamespace(stdout=registered_md5 + '  ' + path.as_posix().lstrip('/') + '\n')
        return SimpleNamespace(stdout='2.35-fixture')
    monkeypatch.setattr(owner.subprocess, 'run', run)
    # This owner executes on Linux; emulate its POSIX dpkg path namespace only in the fixture.
    original_resolve = Path.resolve
    monkeypatch.setattr(Path, 'resolve', lambda p, *a, **k: path if p.as_posix().endswith(path.name)
                        else original_resolve(p, *a, **k))
    assert owner._system_provenance(observed, system)['package_bytes_verified'] is True
    registered_md5 = '0' * 32
    assert owner._system_provenance(observed, system) is None
    registered_md5 = hashlib.md5(data).hexdigest()
    path.write_bytes(b'changed after mapped observation')
    assert owner._system_provenance(observed, system) is None


@pytest.mark.parametrize('case', ['valid', 'missing', 'duplicate', 'error', 'no-hash'])
def test_import_receipt_hash_comes_from_unique_independent_map(artifact, monkeypatch, case):
    from native.core.python import import_check
    import rendering.native as native
    from rendering.native import linux_runtime
    root, _, report, receipt, module, _ = artifact
    runtime = copy.deepcopy(report['runtime_info'])
    runtime['module_path'] = str(module.resolve())
    observed = MappedLibrary(module.resolve(), 'fixture', parse_elf(module.read_bytes()),
                             sha256=hashlib.sha256(module.read_bytes()).hexdigest())
    images = {'valid': (observed,), 'missing': (), 'duplicate': (observed, observed),
              'error': (MappedLibrary(observed.path, 'fixture', None, 'stale mapping'),),
              'no-hash': (MappedLibrary(observed.path, 'fixture', observed.facts),)}[case]
    # The portable consumer test selects the Linux report branch; no native image is loaded.
    import sys
    monkeypatch.setattr(import_check, 'sys', SimpleNamespace(platform='linux', path=sys.path, version=sys.version))
    monkeypatch.setattr(native, 'load', lambda _: SimpleNamespace(info=runtime))
    monkeypatch.setattr(linux_runtime, 'mapped_libraries', lambda: images)
    monkeypatch.setattr(linux_runtime, 'bound_pyside_origins',
                        lambda: {name: Path(path) for name, path in receipt['expected_qt_origins'].items()})
    result = import_check.check(root, '7.8.9')
    assert result['ok'] is (case == 'valid')
    assert result['module_sha256'] == (observed.sha256 if case == 'valid' else None)
