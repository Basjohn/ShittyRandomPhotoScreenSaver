"""The settings identity reads only what the mode reads, and the provenance re-admission's outcomes (CPU fakes only)."""
from pathlib import Path

import pytest

from tools import recording_corpus as corpus
from tools.visualizer_replay import native_record_identity as identity
from tools.visualizer_replay import reactivity_store as rs

MODE = 'devcurve'                 # its fixture holds the Spectrum keys its activation borrows


def _configuration():
    return identity.acceptance_configuration(MODE, '', identity.load_settings_fixture(rs.fixture(MODE), MODE))


def test_settings_identity_ignores_other_modes_keys_and_keeps_its_own():
    base = _configuration()
    other = type(base)({**base.visualizer, 'shockwave_grid_added_key': 1, 'extruded_spectrum_added_key': 1}, base.presentation)
    own = type(base)({**base.visualizer, f'{MODE}_added_key': 1}, base.presentation)
    shared = type(base)({**base.visualizer, 'a_shared_widget_key': 1}, base.presentation)
    assert identity.settings_sha256(MODE, other) == identity.settings_sha256(MODE, base)
    assert identity.settings_sha256(MODE, own) != identity.settings_sha256(MODE, base)
    assert identity.settings_sha256(MODE, shared) != identity.settings_sha256(MODE, base)
    # A key of Spectrum's that the mode's activation borrows moves the identity; the earlier definition (19-20 Dec)
    # left it out, so it did not.
    from core.settings.visualizer_mode_registry import get_borrowed_setting_keys
    key = get_borrowed_setting_keys(MODE)[0]
    lent = type(base)({**base.visualizer, key: ['moved', base.visualizer.get(key)]}, base.presentation)
    assert identity.settings_sha256(MODE, lent) != identity.settings_sha256(MODE, base)
    assert identity.settings_sha256(MODE, lent, legacy=True) == identity.settings_sha256(MODE, base, legacy=True)
    assert identity.settings_sha256(MODE, other, legacy=True) == identity.settings_sha256(MODE, base, legacy=True)


def _store(tmp_path, monkeypatch, provenances):
    """An L store of the mode's first three L runs holding ``provenances`` (a callable per index -> provenance)."""
    from rendering.quick.bootstrap import quick_backend_api
    manifest = corpus.load_manifest()
    items = [item for item in rs.material(MODE, manifest) if 'L' in item['layers']][:3]
    current = identity.material_identities(MODE, items, manifest)
    earlier = identity.material_identities(MODE, items, manifest, legacy=True)
    store = tmp_path / 'store'
    file = rs.path(MODE, 'L', store=store)
    for index, item in enumerate(items):
        key = rs.material_key(item)
        rs.store_run(file, mode=MODE, layer='L', api=None, key=key, drawn_on=quick_backend_api(),
                     entry={'inputs': 2, 'columns': {'record': rs.ZERO * 2},
                            'provenance': provenances(index, current[key], earlier[key]),
                            'module': {'abi': 57, 'sha256': 'old-module'}})
    return items, current, earlier, store, file


def _readmit(tmp_path, items, store, replay_passes=True, calls=None):
    def fake(mode, action, chosen, **kwargs):
        if calls is not None:
            calls.append([rs.material_key(item) for item in chosen])
        return {'pass': replay_passes, 'elapsed_s': 0}
    identity._baseline_runs, original = fake, identity._baseline_runs
    try:
        return identity.readmit_provenance(MODE, items, out=tmp_path / 'out', module_dir=tmp_path, store=store,
                                           layers=('L',))
    finally:
        identity._baseline_runs = original


def _provenances(file):
    return {key: run['provenance'] for key, run in rs.load(file)['runs'].items()}


def test_three_outcomes_are_rewritten_replayed_or_left(tmp_path):
    def held(index, current, earlier):
        return [current, earlier, {**current, 'settings_sha256': 'a-hash-of-an-older-fixture-load'}][index]
    items, current, earlier, store, file = _store(tmp_path, None, held)
    assert earlier[rs.material_key(items[1])]['settings_sha256'] != current[rs.material_key(items[1])]['settings_sha256']
    calls = []
    report = _readmit(tmp_path, items, store, calls=calls)
    verdicts = report['stores'][file.name]
    assert [verdicts[rs.material_key(item)] for item in items] == ['current', 'rewritten without replay', 'replayed']
    assert calls == [[rs.material_key(items[2])]]                       # only the drifted run is replayed
    assert _provenances(file) == {rs.material_key(item): current[rs.material_key(item)] for item in items}
    assert not list(store.glob('.*publication-incomplete.json'))


def test_a_run_whose_digest_differs_refuses_and_writes_nothing(tmp_path):
    items, current, earlier, store, file = _store(
        tmp_path, None, lambda index, now, then: {**now, 'settings_sha256': 'drifted'} if index == 2 else then)
    before = file.read_bytes()
    with pytest.raises(rs.Refused, match='not identical'):
        _readmit(tmp_path, items, store, replay_passes=False)
    assert file.read_bytes() == before
    assert not list(store.glob('.*publication-incomplete.json'))


def test_a_difference_beyond_the_settings_identity_refuses(tmp_path):
    items, current, earlier, store, file = _store(
        tmp_path, None, lambda index, now, then: {**now, 'recording_sha256': 'older'} if index == 1 else now)
    before = file.read_bytes()
    with pytest.raises(rs.Refused, match='recording_sha256'):
        _readmit(tmp_path, items, store)
    assert file.read_bytes() == before
