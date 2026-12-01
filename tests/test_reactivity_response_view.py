import math
import struct

import pytest

from core.visualizer_engine.native_schema import schema_for_mode
from tools.visualizer_replay.response_view import ResponseView, compare_views


def record(mode, **values):
    schema = schema_for_mode(mode)
    data = bytearray(schema.layout.size)
    struct.pack_into('<II', data, 0, schema.schema_id, schema.layout.size)
    for name, value in values.items():
        field = schema.layout.field(name)
        values = value if isinstance(value, tuple) else (value,)
        kind = {'u32': 'I', 'f64': 'd', 'f32': 'f', 'f64x4': 'd'}[field.kind]
        struct.pack_into(f'<{len(values)}{kind}', data, field.offset, *values)
    return bytes(data)


def view(mode, payload):
    result = ResponseView(mode, 4, 5)
    result.add(4, {'drawn': True, 'record': payload})
    return result.entry()


def shell_record():
    """Actual production instance packing from test-owned logical bubble rows."""
    from rendering.gl_programs.extruded_bubble_scene import bubble_instances

    logical = [(1, 2, 3, .25, .8, .4, 12, -1), (4, 5, 6, .75, .6, .2, 27, -1),
               (7, 8, 9, 0., .7, .1, 34, -1), (8, 9, 1, -.2, .9, .3, 41, -1),
               (2, 3, 4, 99., .8, .2, 48, 0), (3, 4, 5, 88., 0., .2, 55, -1)]
    instances = bubble_instances(logical)
    return record('extruded_bubble', shells=tuple(instances.flat), shells_floats=instances.size)


def test_eb_pools_positive_used_physical_shell_radius_from_production_instances():
    result = view('extruded_bubble', shell_record())
    metrics = result['buckets'][0]['metrics']
    assert metrics['shells.positive_instances']['mean'] == 2
    assert metrics['shells.radius.mean']['mean'] == .5
    assert metrics['shells.radius.max']['max'] == .75
    assert compare_views(result, result)['identical']


def test_eb_radius_ignores_xyz_opacity_lens_radius_order_and_unused_capacity():
    from rendering.gl_programs.extruded_bubble_scene import SHELL_FLOATS

    original = shell_record()
    changed = bytearray(original)
    field = schema_for_mode('extruded_bubble').layout.field('shells')
    # Forbidden/unpooled lanes and padding can be nonfinite without leaking into response measures.
    for row, lane in ((0, 0), (1, 2), (1, 6), (0, 7), (4, 3)):
        struct.pack_into('<f', changed, field.offset + (row * SHELL_FLOATS + lane) * 4, float('nan'))
    assert view('extruded_bubble', original) == view('extruded_bubble', changed)
    rows = memoryview(changed)[field.offset:field.offset + SHELL_FLOATS * 4 * 2]
    rows[:] = bytes(rows[SHELL_FLOATS * 4:]) + bytes(rows[:SHELL_FLOATS * 4])
    assert view('extruded_bubble', original) == view('extruded_bubble', changed)
    struct.pack_into('<f', changed, field.offset + 3 * 4, 1.25)
    assert view('extruded_bubble', original) != view('extruded_bubble', changed)


@pytest.mark.parametrize('bad', ['stride', 'capacity', 'nan', 'infinity'])
def test_eb_refuses_malformed_used_shell_span_and_nonfinite_used_radii(bad):
    schema = schema_for_mode('extruded_bubble')
    data = bytearray(shell_record())
    if bad in ('stride', 'capacity'):
        value = 1 if bad == 'stride' else schema.layout.field('shells').count + 8
        struct.pack_into('<I', data, schema.layout.field('shells_floats').offset, value)
    else:
        struct.pack_into('<f', data, schema.layout.field('shells').offset + 3 * 4,
                         float('nan') if bad == 'nan' else float('inf'))
    with pytest.raises(ValueError):
        view('extruded_bubble', data)


def test_eb_empty_or_nonpositive_used_shells_have_no_radius_pool():
    for payload in (record('extruded_bubble'), record('extruded_bubble', shells_floats=8,
                                                    shells=(0., 0., 0., -.5, 0., 0., 0., 0.))):
        result = view('extruded_bubble', payload)
        metrics = result['buckets'][0]['metrics']
        assert metrics['shells.positive_instances']['mean'] == 0
        assert not any(name.startswith('shells.radius.') for name in metrics)
        assert compare_views(result, result)['identical']


def test_eb_old_missing_partial_or_count_inconsistent_pools_refuse():
    import copy

    good = view('extruded_bubble', shell_record())
    for remove in (('shells.radius.mean',), ('shells.radius.mean', 'shells.radius.max'),
                   ('shells.positive_instances', 'shells.radius.mean', 'shells.radius.max')):
        bad = copy.deepcopy(good)
        for name in remove:
            del bad['buckets'][0]['metrics'][name]
        with pytest.raises(ValueError):
            compare_views(good, bad)
    bad = copy.deepcopy(good)
    count = bad['buckets'][0]['metrics']['shells.positive_instances']
    count.update(min=100., max=100., mean=100.)
    with pytest.raises(ValueError, match='shell response'):
        compare_views(good, bad)


def test_eb_response_only_capture_seam_uses_actual_instance_bytes_without_block_packing():
    from tools.visualizer_replay.native_record_identity import IdentityMirror

    mirror = IdentityMirror.__new__(IdentityMirror)
    mirror.delivery_only, mirror.response_only = False, True
    mirror.window, mirror.selected_drawn = (4, 5), 0
    mirror.response = ResponseView('extruded_bubble', 4, 5)
    payload = shell_record()
    seen = []
    def native(*, pack_blocks):
        seen.append(pack_blocks)
        return {'drawn': True, 'record': payload}
    mirror._native = native
    assert mirror.frame(4) == {'input': 4, 'response_observed': True}
    assert seen == [False] and mirror.selected_drawn == 1
    assert mirror.response.entry() == view('extruded_bubble', payload)


@pytest.mark.parametrize('mode,field', [
    ('spectrum', 'bar_count'), ('extruded_spectrum', 'bar_instances'), ('devcurve', 'u_devcurve_curve_bass'),
    ('oscilloscope', 'u_widen'), ('sphere', 'sphere_u_size_pulse'), ('shockwave_grid', 'sky_u_midband'),
    ('extruded_bubble', 'bead_instances'), ('bubble', 'u_bubble_count'), ('waveform_ribbon', 'ribbon_vertices'),
])
def test_actual_schemas_produce_bounded_views(mode, field):
    # ES counts require corresponding complete bar rows.
    args = {'bars_floats': 3} if mode == 'extruded_spectrum' else {}
    result = view(mode, record(mode, **{field: 1}, **args))
    assert result['mode'] == mode and result['buckets'][0]['drawn'] == 1
    assert result['layout_fingerprint'] == schema_for_mode(mode).layout.fingerprint()
    assert result['buckets'][0]['metrics']


def test_used_spectrum_lanes_ignore_padding_and_forbidden_fields():
    a = record('spectrum', bars=(0.2, 0.8, 99), bars_len=2, peaks=(0.7, 7), peaks_len=1)
    b = record('spectrum', bars=(0.2, 0.8, 22), bars_len=2, peaks=(0.7, 8), peaks_len=1,
               logical_timestamp=999)
    assert view('spectrum', a) == view('spectrum', b)
    changed = record('spectrum', bars=(0.2, 0.4), bars_len=2, peaks=(0.7,), peaks_len=1)
    assert view('spectrum', a) != view('spectrum', changed)


def test_extruded_bar_pool_drops_index_and_unused_rows():
    a = record('extruded_spectrum', bars=(0.1, 0.5, 1, 0.8, 0.9, 2, 99), bars_floats=6, bar_instances=2)
    b = record('extruded_spectrum', bars=(0.1, 0.5, 90, 0.8, 0.9, 19, 3), bars_floats=6, bar_instances=2)
    assert view('extruded_spectrum', a) == view('extruded_spectrum', b)


def test_oscilloscope_never_uses_trace_coordinates():
    a = record('oscilloscope', u_bright=0.8, osc_points=(0.1, 0.2))
    b = record('oscilloscope', u_bright=0.8, osc_points=(0.7, -0.9))
    assert view('oscilloscope', a) == view('oscilloscope', b)


def test_bubble_radius_pool_ignores_position_alpha_order_and_padding():
    a = record('bubble', u_bubble_count=2, u_bubbles_pos=(1, 2, 3, .1, 4, 5, 7, .9, 9, 9, 99, 1))
    b = record('bubble', u_bubble_count=2, u_bubbles_pos=(8, 9, 7, .3, 2, 1, 3, .4, 0, 0, 50, 0))
    c = record('bubble', u_bubble_count=2, u_bubbles_pos=(1, 2, 3, .1, 4, 5, 8, .9))
    assert view('bubble', a) == view('bubble', b)
    assert view('bubble', a) != view('bubble', c)


@pytest.mark.parametrize('mode,kwargs', [
    ('bubble', {'u_bubble_count': 1, 'u_bubbles_pos': (1, 2, 3, 1)}),
    ('extruded_spectrum', {'bar_instances': 1, 'bars_floats': 3, 'bars': (1, 2, 3)}),
])
def test_positive_instance_count_requires_pools(mode, kwargs):
    from copy import deepcopy

    good = view(mode, record(mode, **kwargs))
    bad = deepcopy(good)
    metrics = bad['buckets'][0]['metrics']
    for name in list(metrics):
        if '.' in name:
            del metrics[name]
    with pytest.raises(ValueError, match='pools'):
        compare_views(good, bad)


def test_complete_contiguous_buckets_and_undrawn_counts():
    result = ResponseView('bubble', 10, 13, bucket_inputs=2)
    with pytest.raises(ValueError, match='incomplete'):
        result.entry()
    result.add(10, {'drawn': True, 'record': record('bubble', u_bubble_count=2)})
    with pytest.raises(ValueError, match='contiguous'):
        result.add(10, {'drawn': False})
    result.add(11, {'drawn': False})
    result.add(12, {'drawn': True, 'record': record('bubble', u_bubble_count=4)})
    buckets = result.entry()['buckets']
    assert [(b['count'], b['drawn'], b['undrawn']) for b in buckets] == [(2, 1, 1), (1, 1, 0)]
    with pytest.raises(ValueError, match='contiguous'):
        result.add(13, {'drawn': False})


def test_bucket_statistics_cover_multiple_drawn_inputs():
    result = ResponseView('bubble', 0, 3)
    for index, count in enumerate((2, 5, 8)):
        result.add(index, {'drawn': True, 'record': record('bubble', u_bubble_count=count)})
    assert result.entry()['buckets'][0]['metrics']['u_bubble_count'] == {
        'count': 3, 'min': 2, 'max': 8, 'mean': pytest.approx(5)}


def test_large_finite_values_do_not_overflow_aggregates():
    result = ResponseView('oscilloscope', 0, 2)
    for index in range(2):
        result.add(index, {'drawn': True, 'record': record('oscilloscope', u_bright=1e308)})
    assert math.isfinite(result.entry()['buckets'][0]['metrics']['u_bright']['mean'])
    with pytest.raises(ValueError, match='non-finite'):
        view('devcurve', record('devcurve', u_devcurve_curve_bass=(1e308, -1e308)))


@pytest.mark.parametrize('payload', [record('oscilloscope')[:-1], record('bubble'),
                                      record('oscilloscope', u_bright=math.nan)],
                         ids=['truncated', 'wrong-schema', 'nonfinite'])
def test_bad_size_schema_and_nonfinite_refused(payload):
    with pytest.raises(ValueError):
        view('oscilloscope', payload)


def test_lengths_and_counts_refused():
    with pytest.raises(ValueError):
        view('spectrum', record('spectrum', bars_len=100000))
    with pytest.raises(ValueError):
        view('extruded_spectrum', record('extruded_spectrum', bars_floats=4))
    with pytest.raises(ValueError):
        view('bubble', record('bubble', u_bubble_count=100000))


def test_compare_reports_bounded_changes_and_counts():
    a = ResponseView('bubble', 0, 4, bucket_inputs=2)
    b = ResponseView('bubble', 0, 4, bucket_inputs=2)
    for i in range(4):
        a.add(i, {'drawn': True, 'record': record('bubble', u_bubble_count=2)})
        b.add(i, {'drawn': False} if i == 0 else {'drawn': True, 'record': record('bubble', u_bubble_count=3)})
    left, right = a.entry(), b.entry()
    assert compare_views(left, left)['identical']
    result = compare_views(left, right, max_changes=1)
    assert result['changed_buckets'] == 2 and result['changed_metrics'] == 6
    assert len(result['changes']) == 1 and result['truncated']
    assert result['changes'][0] == {'bucket': 0, 'metric': 'drawn', 'before': 2, 'after': 1}
    with pytest.raises(ValueError, match='incompatible'):
        compare_views(left, view('bubble', record('bubble', u_bubble_count=2)))


@pytest.mark.parametrize('damage', ['unknown', 'schema', 'window', 'nonfinite', 'order', 'count', 'extra'])
def test_compare_refuses_malformed_views(damage):
    from copy import deepcopy

    good = view('bubble', record('bubble', u_bubble_count=2))
    bad = deepcopy(good)
    bucket = bad['buckets'][0]
    stats = bucket['metrics']['u_bubble_count']
    if damage == 'unknown':
        bucket['metrics']['coordinates'] = dict(stats)
    elif damage == 'schema':
        bad['schema_id'] += 1
    elif damage == 'window':
        bad['end_input'] += 1
    elif damage == 'nonfinite':
        stats['mean'] = math.inf
    elif damage == 'order':
        stats['mean'] = 10
    elif damage == 'count':
        stats['count'] = 2
    else:
        bad['raw'] = 'not allowed'
    with pytest.raises(ValueError):
        compare_views(good, bad)


@pytest.mark.parametrize('mode,remove', [('sphere', 'sphere_u_section_drives.mean'),
    ('devcurve', 'u_devcurve_curve_bass.max'), ('shockwave_grid', 'basin_u_reaction.max'),
    ('extruded_spectrum', 'bars.peak.mean')])
def test_required_pools_and_optional_pool_groups_cannot_be_partially_removed(mode, remove):
    from copy import deepcopy

    values = {'bars_floats': 3, 'bar_instances': 1} if mode == 'extruded_spectrum' else {}
    good = view(mode, record(mode, **values))
    bad = deepcopy(good)
    del bad['buckets'][0]['metrics'][remove]
    with pytest.raises(ValueError):
        compare_views(good, bad)


def waveform_record(*, start=0, valid=(1., 1., 0.), widths=(.25, .75, 99.), emission=(1., 3., 99.),
                    pulse=(.2, .6), strength=1., **updates):
    """Test-owned admitted ring headers; unrelated native coordinates and birth rows stay excluded."""
    import numpy as np
    from core.ribbon_geometry import MAX_PATH_SAMPLES
    from core.ribbon_packet import KNOT_ROWS, RIBBON_BYTES

    path = np.zeros((4 + MAX_PATH_SAMPLES * KNOT_ROWS, 4), dtype='<f4')
    path[0, 0], path[1, 1], path[1, 2] = 3, start, 3
    for index, (flag, width, light) in enumerate(zip(valid, widths, emission)):
        row = 4 + ((start + index) % 3) * KNOT_ROWS
        path[row, 3], path[row + 1, 2], path[row + 3, 3] = width, flag, light
    values = dict(ribbon_instances=1, ribbon_knot_floats=RIBBON_BYTES // 4,
        ribbon_knots=tuple(path.ravel()), ribbon_pulse_floats=len(pulse), ribbon_pulse=tuple(pulse),
        ribbon_u_pulse_rim=(0., 1., strength, 0.))
    values.update(updates)
    return record('waveform_ribbon', **values)


def test_waveform_pools_only_retained_valid_width_emission_and_enabled_used_pulse():
    metrics = view('waveform_ribbon', waveform_record())['buckets'][0]['metrics']
    assert metrics['ribbon.half_width.mean']['mean'] == .5
    assert metrics['ribbon.emission.max']['mean'] == 3.
    assert metrics['ribbon.valid_knots']['mean'] == 2.
    assert metrics['ribbon.pulse_samples']['mean'] == 2.
    assert metrics['ribbon.pulse.mean']['mean'] == pytest.approx(.4)
    assert metrics['ribbon.pulse.max']['mean'] == pytest.approx(.6)
    assert view('waveform_ribbon', waveform_record(start=0)) == view('waveform_ribbon', waveform_record(start=2))
    assert view('waveform_ribbon', waveform_record(widths=(.25, .75, float('nan')))) == view('waveform_ribbon', waveform_record())
    assert view('waveform_ribbon', waveform_record(widths=(.25, 1., 99.))) != view('waveform_ribbon', waveform_record())
    assert view('waveform_ribbon', waveform_record(emission=(1., 4., 99.))) != view('waveform_ribbon', waveform_record())


def test_waveform_ignores_coordinates_clock_padding_and_unborn_burst_capacity():
    from core.ribbon_packet import RIBBON_BYTES

    a = bytearray(waveform_record(strength=0.))
    b = bytearray(a)
    schema = schema_for_mode('waveform_ribbon')
    knots = schema.layout.field('ribbon_knots').offset
    for offset in (4 * 16, (4 + 1) * 16, RIBBON_BYTES + 4 * 16):
        struct.pack_into('<f', b, knots + offset, 999.)  # retained position/time, unused second path
    struct.pack_into('<f', b, schema.layout.field('ribbon_bursts').offset + 12 * 4, 999.)
    struct.pack_into('<f', b, schema.layout.field('ribbon_pulse').offset, float('nan'))
    assert view('waveform_ribbon', a) == view('waveform_ribbon', b)
    metrics = view('waveform_ribbon', b)['buckets'][0]['metrics']
    assert 'ribbon.pulse.mean' not in metrics and metrics['ribbon.pulse_samples']['mean'] == 0


@pytest.mark.parametrize('updates', [
    {'ribbon_knot_floats': 1}, {'ribbon_instances': 2}, {'ribbon_pulse_floats': 999999},
    {'ribbon_pulse_floats': 0}, {'ribbon_pulse': (float('nan'),)},
])
def test_waveform_refuses_bad_used_stream_bounds_or_active_values(updates):
    with pytest.raises(ValueError):
        view('waveform_ribbon', waveform_record(**updates))


@pytest.mark.parametrize('index,value', [(0, float('nan')), (0, 4), (5, 3), (6, 1), (6, 257)])
def test_waveform_refuses_nonfinite_fractional_or_outside_ring_headers(index, value):
    data = bytearray(waveform_record())
    field = schema_for_mode('waveform_ribbon').layout.field('ribbon_knots')
    struct.pack_into('<f', data, field.offset + index * 4, value)
    with pytest.raises(ValueError, match='ring'):
        view('waveform_ribbon', data)


def test_waveform_pool_groups_cannot_be_removed_or_partially_discarded():
    from copy import deepcopy

    good = view('waveform_ribbon', waveform_record())
    for removed in (('ribbon.half_width.max',), ('ribbon.half_width.mean', 'ribbon.half_width.max'),
                    ('ribbon.pulse.mean', 'ribbon.pulse.max')):
        bad = deepcopy(good)
        for name in removed:
            del bad['buckets'][0]['metrics'][name]
        with pytest.raises(ValueError):
            compare_views(good, bad)
    assert compare_views(good, good)['identical']


def test_waveform_actual_production_frame_streams_extract_without_repacking():
    from dataclasses import replace
    from types import SimpleNamespace
    from core.visualizer_engine import waveform_native_schema as schema
    from tests.test_waveform_pulse_rim import _settled, _state

    values, configuration, _model, snapshot = _settled(pulse_rim=.8)
    state = replace(_state(values, configuration, snapshot), framed_view=(1.5, 1., 1.))
    payload = schema.encode(SimpleNamespace(mode_id='waveform_ribbon', mode_state=state))
    metrics = view('waveform_ribbon', payload)['buckets'][0]['metrics']
    assert metrics['ribbon.valid_knots']['mean'] > 0
    assert metrics['ribbon.half_width.max']['mean'] > 0
    assert metrics['ribbon.pulse_samples']['mean'] == len(state.pulse) // 4
    assert compare_views(view('waveform_ribbon', payload), view('waveform_ribbon', payload))['identical']
