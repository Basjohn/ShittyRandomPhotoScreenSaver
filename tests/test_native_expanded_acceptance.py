"""The stored reactions' compare and capture: changed provenance refused, a capture published whole; CPU fakes only."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.visualizer_replay import native_record_identity as identity
from tools.visualizer_replay import reactivity_store as rs


def _run_api() -> str:
    """The graphics API this run draws under (``quick_backend_api``), the one a store the seam seeds names."""
    from rendering.quick import bootstrap

    return bootstrap.quick_backend_api()


def _seam(monkeypatch, tmp_path, layers):
    import rendering.native as native
    from tools import recording_corpus as corpus

    mode = 'oscilloscope'
    item = {'role': 'test selected window', 'recording': 'test_owned', 'run': '', 'window': 'chosen',
            'layers': list(layers), 'start_input': 2, 'length': 2}
    monkeypatch.setattr(rs, 'material', lambda *args: [item])
    monkeypatch.setattr(rs, 'select_material', lambda *args, **kwargs: [item])
    monkeypatch.setattr(rs, 'material_problems', lambda *args: [])
    monkeypatch.setattr(rs, 'uncovered_variants', lambda *args: [])
    monkeypatch.setattr(rs, 'fixture', lambda _mode: None)
    from tools.visualizer_replay.reactivity_settings import AcceptanceConfiguration, AcceptancePresentation
    configuration = AcceptanceConfiguration({'test': 'settings'}, AcceptancePresentation(mode, 'High'))
    monkeypatch.setattr(identity, 'acceptance_configuration', lambda *args: configuration)
    # The seam's stored runs record no settings keys: they read a record naming the seam's own (11.2), so a compare
    # here is judged by the newer-feature check as a stored run of today's keys is.
    record = tmp_path / 'settings_keys.json'
    record.write_text(json.dumps({'modes': {mode: sorted(identity.run_settings(mode, configuration))}}),
                      encoding='utf-8')
    monkeypatch.setattr(identity, 'LEGACY_SETTINGS_KEYS', record)
    monkeypatch.setattr(native, 'load', lambda *_: SimpleNamespace(info={'abi': 57}))
    monkeypatch.setattr(rs, 'module_identity', lambda *_: {'abi': 57, 'sha256': 'module', 'commit': 'commit'})
    manifest = {'format': corpus.FORMAT, 'recordings': {'test_owned': {
        'file': 'test_owned.jsonl', 'sha256': 'recording', 'schema': 2, 'inputs': 8,
        'windows': {'chosen': {'start_input': 2, 'length': 2, 'modes': {mode: list(layers)},
                                'selection': 'test-owned selected interval'}}}}}
    monkeypatch.setattr(corpus, 'load_manifest', lambda: manifest)
    monkeypatch.setattr(corpus, 'require_verified', lambda *args: None)
    monkeypatch.setattr(corpus, 'manifest_digest', lambda: 'manifest')
    monkeypatch.setattr(corpus, 'sha256_of', lambda _path: ('code', 1))
    monkeypatch.setattr(corpus, 'input_seconds', lambda path, indices: {index: 0.03 for index in indices})
    monkeypatch.setattr(rs, 'guard', lambda *a, **kw: {'total_s': 1})
    monkeypatch.setattr(rs, 'describe', lambda _plan: 'test selected plan')
    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(identity, 'time', SimpleNamespace(perf_counter=lambda: next(clock)))
    return mode, item


@pytest.mark.parametrize('changed', ['manifest', 'window', 'recording', 'fixture', 'settings', 'old_flat_settings',
                                    'schema', 'inputs', 'format', 'selected_layers', 'selected_declaration', 'legacy_global'])
def test_changed_accepted_provenance_refuses_before_budget_or_replay(tmp_path, monkeypatch, changed):
    import hashlib
    from tools import recording_corpus as corpus

    mode, item = _seam(monkeypatch, tmp_path, ('L',))
    previous = {
        'material_manifest_sha256': identity._material_manifest_sha256(mode, item, corpus.load_manifest()),
        'recording_sha256': 'recording',
        'fixture': {'code_variant': rs.CODE_VARIANT, 'sha256': 'code'},
        'settings_sha256': identity.settings_sha256(mode, identity.acceptance_configuration(mode, '', None)),
        'material': dict(item),
    }
    if changed == 'window':
        # Both windows are valid and have the same selection key; bounds still belong to provenance.
        previous['material']['start_input'] = 1
        assert rs.material_key(previous['material']) == rs.material_key(item)
    elif changed == 'manifest':
        previous['material_manifest_sha256'] = 'older-material-manifest'
    elif changed == 'legacy_global':
        del previous['material_manifest_sha256']
        previous['manifest_sha256'] = 'manifest'
    elif changed in ('schema', 'inputs'):
        corpus.load_manifest()['recordings']['test_owned'][changed] += 1
    elif changed == 'format':
        corpus.load_manifest()['format'] += 1
    elif changed == 'selected_layers':
        corpus.load_manifest()['recordings']['test_owned']['windows']['chosen']['modes'][mode].append('P')
    elif changed == 'selected_declaration':
        corpus.load_manifest()['recordings']['test_owned']['windows']['chosen']['start_input'] = 1
    elif changed == 'recording':
        previous['recording_sha256'] = 'older-recording'
    elif changed == 'fixture':
        previous['fixture'] = {**previous['fixture'], 'sha256': 'older-fixture'}
    elif changed == 'old_flat_settings':
        previous['settings_sha256'] = hashlib.sha256(b'{"test":"settings","scene3d_detail":"High"}').hexdigest()
    else:
        previous['settings_sha256'] = 'older-settings'
    file = rs.path(mode, tmp_path / 'store')
    # The seeded store was drawn on this run's API, so the refusal is provenance's, not the backend's.
    rs.store_run(file, mode=mode, key=rs.material_key(item), drawn_on=_run_api(),
                 entry={'inputs': 2, 'columns': {'record': rs.ZERO * 2}, 'provenance': previous,
                        'module': {'abi': 57, 'sha256': 'old-module'}})
    saved = file.read_bytes()

    def forbidden(*_args, **_kwargs):
        pytest.fail('changed provenance reached budgeting, Qt/native probing or replay')

    for name in ('run',):
        monkeypatch.setattr(identity, name, forbidden)
    monkeypatch.setattr(rs, 'guard', forbidden)
    with pytest.raises(rs.Refused, match='stale material provenance'):
        identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=file.parent, full=True)
    assert file.read_bytes() == saved and not (tmp_path / 'out').exists()


@pytest.mark.parametrize('canonical', [False, True])
def test_unrelated_manifest_admission_preserves_run_preflight(tmp_path, monkeypatch, canonical):
    import copy
    import hashlib
    from tools import recording_corpus as corpus

    mode, item = _seam(monkeypatch, tmp_path, ('L',))
    if canonical:
        item.update(window=None, start_input=0, length=None)
    manifest = corpus.load_manifest()
    scoped = identity._material_manifest_sha256(mode, item, manifest)
    previous = {'material_manifest_sha256': scoped, 'recording_sha256': 'recording',
        'fixture': {'code_variant': rs.CODE_VARIANT, 'sha256': 'code'},
        'settings_sha256': identity.settings_sha256(mode, identity.acceptance_configuration(mode, '', None)),
        'material': dict(item)}
    file = rs.path(mode, tmp_path / 'store')
    rs.store_run(file, mode=mode, key=rs.material_key(item), drawn_on=_run_api(), entry={
        'inputs': 2, 'columns': {'record': rs.ZERO * 2}, 'provenance': previous,
        'module': {'abi': 57, 'sha256': 'old-module'}})
    windows = manifest['recordings']['test_owned']['windows']
    windows['new_es'] = {'start_input': 0, 'length': 4, 'modes': {'extruded_spectrum': ['L', 'P']}}
    windows['chosen']['modes']['sphere'] = ['P']
    manifest['recordings']['unrelated'] = copy.deepcopy(manifest['recordings']['test_owned'])
    if canonical:
        windows['chosen']['start_input'] = 5  # canonical has no selected-window dependency
    monkeypatch.setattr(corpus, 'manifest_digest', lambda: 'changed-whole-manifest')
    assert identity._material_manifest_sha256(mode, item, manifest) == scoped

    class ReachedBudget(Exception):
        pass

    def budget(*_args, **_kwargs):
        raise ReachedBudget

    monkeypatch.setattr(rs, 'guard', budget)
    monkeypatch.setattr(identity, 'run', lambda *_a, **_kw: pytest.fail('unexpected replay'))
    with pytest.raises(ReachedBudget):
        identity.baseline_runs(mode, 'compare', [item], out=tmp_path / 'out', module_dir=tmp_path,
                               store=file.parent, full=True)


def test_l_reference_view_publishes_atomically_and_only_failure_replays_response(tmp_path, monkeypatch):
    import struct
    from core.visualizer_engine.native_schema import schema_for_mode
    from tools.visualizer_replay.response_view import ResponseView

    mode, item = _seam(monkeypatch, tmp_path, ('L',))
    schema = schema_for_mode(mode)

    def response(value):
        record = bytearray(schema.layout.size)
        struct.pack_into('<II', record, 0, schema.schema_id, schema.layout.size)
        struct.pack_into('<d', record, schema.layout.field('u_bright').offset, value)
        collector = ResponseView(mode, 2, 4)
        for index in range(2, 4):
            collector.add(index, {'drawn': True, 'record': record})
        return collector.entry()

    failing, calls = [False], []

    def run(_mode, **kwargs):
        calls.append(kwargs)
        if kwargs.get('response_only'):
            assert kwargs['window'] == (2, 4) and kwargs['settings_file'] is None
            assert 'module_dir' not in kwargs and 'expect' not in kwargs
            return {'complete': True, 'response_view': response(1)}
        n = 1 if failing[0] else 2
        columns = {name: rs.ZERO * n for name in rs.L_COLUMNS if name != 'geometry'}
        if failing[0]:
            columns['record'] = '01' * rs.DIGEST_BYTES
        result = {'digests': {'inputs': n, 'columns': columns}, 'complete': not failing[0],
                  'switch_input': 4, 'stopped_at': {'input': 2, 'column': 'record'} if failing[0] else None,
                  'clip_frames': 4, 'module': {'abi': 57}, 'halves': {}}
        if kwargs.get('collect_response'):
            result['response_view'] = response(0)
        return result

    monkeypatch.setattr(identity, 'run', run)
    store = tmp_path / 'store'
    def execute(action):
        return identity.baseline_runs(mode, action, [item], out=tmp_path / action, module_dir=tmp_path,
            store=store, reason='intentional test capture', full=True)

    assert execute('capture')['pass']
    file = rs.path(mode, store)
    saved = file.read_bytes()
    entry = rs.load(file)['runs'][rs.material_key(item)]
    assert entry['response_view'] == response(0) and entry['provenance']['material'] == item
    assert len(calls) == 1 and calls[0]['collect_response']
    def forbidden_coverage(*args, **kwargs):
        pytest.fail('selected comparison performed unrelated whole-mode coverage work')
    monkeypatch.setattr(rs, 'material_problems', forbidden_coverage)
    monkeypatch.setattr(rs, 'uncovered_variants', forbidden_coverage)
    assert execute('compare')['pass']
    assert len(calls) == 2 and calls[1]['collect_response'] is False
    failing[0] = True
    changed = execute('compare')
    assert not changed['pass'] and len(calls) == 4 and calls[-1]['response_only']
    diagnostic = changed['runs'][rs.material_key(item)]['L']['response_diagnostic']
    assert diagnostic['available'] and not diagnostic['identical'] and diagnostic['changed_metrics'] == 1
    assert file.read_bytes() == saved
