"""CPU-only falsification of the selected pixel probe's geometric prerequisites."""
import math

import pytest

from tools.spectrum_corner_probe import corner_samples


@pytest.mark.parametrize('radius,height,segmented,count', [(2., 19.6, False, 1),
                                                         (4., 19.6, False, 2),
                                                         (4., 32., True, 4)])
def test_corner_probe_samples_curved_ring_outside_old_straight_strokes(radius, height, segmented, count):
    left, width, bottom = 9., 19.28125, 274.
    points = corner_samples(left, width, bottom, height, radius, segmented)
    assert len(points) == count
    for role, (px, py) in points.items():
        x, y = px + .5 - left, bottom - (py + .5)
        assert 1 < x < width - 1 and 1 < y < height - 1
        cx = radius if role.endswith('left') else width - radius
        cy = height - radius if role.startswith('top') else radius
        assert radius - 1 < math.hypot(x-cx, y-cy) < radius


def test_zero_radius_has_no_curved_stroke_samples():
    assert corner_samples(9., 19.28125, 274., 19.6, 0., False) == {}


def test_fixture_authors_record_style_and_levels_without_mutating_source():
    import struct
    from types import SimpleNamespace
    from core.visualizer_engine.spectrum_native_schema import LAYOUT
    from tools.spectrum_corner_probe import author_record
    source = bytes(LAYOUT.size)
    seam = SimpleNamespace(_seam_record=lambda base, _count: base)
    record = author_record(source, 64, .3, 4., True, seam)
    assert source == bytes(LAYOUT.size)
    assert struct.unpack_from('<I', record, LAYOUT.field('single_piece').offset)[0] == 0
    assert struct.unpack_from('<d', record, LAYOUT.field('border_radius').offset)[0] == 4.
    assert struct.unpack_from('<4d', record, LAYOUT.field('fill_color').offset) == (255., 0., 0., 255.)
    assert struct.unpack_from('<4d', record, LAYOUT.field('border_color').offset) == (255.,) * 4
    assert struct.unpack_from('<64d', record, LAYOUT.field('bars').offset) == (.3,) * 64
    assert struct.unpack_from('<64d', record, LAYOUT.field('peaks').offset) == (.3,) * 64


def test_uniform_reader_uses_reflected_offsets_and_actual_frame_values():
    import struct
    from tools.spectrum_corner_probe import read_uniform_block
    values = dict(u_bars=.055, u_bars_left=9., u_bar_width_px=19.28125, u_bar_height_scale=1.85,
                  u_visual_scale=1., u_border_radius=4., u_fade=1., u_content_rect=(0., 0., 1380., 280.),
                  u_fill_color=(1., 0., 0., 1.), u_border_color=(1.,) * 4,
                  u_segments=8, u_single_piece=0, u_quick_item_coords=1)
    block = bytearray(32 * len(values))
    members = []
    for index, (name, value) in enumerate(values.items()):
        offset = index * 32 + 4
        numbers = value if isinstance(value, tuple) else (value,)
        struct.pack_into('<' + ('i' if isinstance(value, int) else 'f') * len(numbers), block, offset, *numbers)
        members.append((name, 0, offset, 64 if name == 'u_bars' else 1, 16, False))
    actual = read_uniform_block(block, list(reversed(members)))
    assert actual['u_bars'] == pytest.approx(.055)
    assert actual['u_segments'] == 8 and actual['u_bar_height_scale'] == pytest.approx(1.85)
    assert actual['u_fill_color'] == (1., 0., 0., 1.)


def test_fixture_failure_retains_a_report(tmp_path, monkeypatch):
    import json
    from tools import spectrum_corner_probe as probe
    output = tmp_path / 'take'
    def refused(_arguments):
        output.mkdir()
        raise RuntimeError('fixture native geometry mismatch')
    monkeypatch.setattr(probe, '_run', refused)
    assert probe.main(['--output', str(output)]) == 1
    report = json.loads((output / 'report.json').read_text())
    assert report['pass'] is False and 'fixture native geometry mismatch' in report['fixture_failure']
