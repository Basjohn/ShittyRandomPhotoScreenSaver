"""Candidate material has distinct, bounded windows and retains the admitted Bubble challenge."""
from tools import recording_corpus as corpus
from tools.visualizer_replay import reactivity_store as rs


def test_candidate_windows_and_presentations_are_complete_and_scoped():
    manifest = corpus.load_manifest()
    for mode, count, length in (('spectrum', 3, 540), ('bubble', 5, 720)):
        items = rs.material(mode, manifest)
        assert not rs.material_problems(mode, manifest)
        assert len({rs.material_key(item) for item in items}) == len(items)
        windows = [item for item in items if item['role'].startswith('window:')]
        assert len(windows) == count
        for item in windows:
            spec = corpus.admitted(manifest)[item['recording']]['windows'][item['window']]
            assert spec['modes'] == {mode: ['L']}
            assert spec['length'] == length
            assert 0 <= spec['start_input'] < spec['start_input'] + length <= corpus.admitted(manifest)[item['recording']]['inputs']
        assert rs.fixture(mode).is_file()
        presentation = rs.P_PRESENTATIONS[mode]
        assert presentation['kind'] == 'expanded' and presentation['display_pixels'] == [3840, 2160]
        assert presentation['dpr'] == 1.5 and presentation['style'] == 'default'
    challenge = [item for item in rs.material('bubble', manifest) if item['role'] == 'challenge:sustained_smoothing']
    assert len(challenge) == 1 and challenge[0]['recording'] == 'samesea_sustainedchallenge' and challenge[0]['layers'] == ['L']
