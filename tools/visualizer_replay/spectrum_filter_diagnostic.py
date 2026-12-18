"""CPU-only Spectrum target/display/native-consumed filter reproduction on one admitted original-input prefix.

    python tools/visualizer_replay/spectrum_filter_diagnostic.py --recording samesea_sustainedchallenge --seconds 10
        --out .artifacts/evidence/performance/spectrum_filter/20261130_reproduction

Two sequential production owners (ordinary and expanded) consume the same immutable inputs. No native module,
render host, GPU, audio device or acceptance reference is used. Derived tau/t50/t90 describe the observed filter
equation; reversal delay is sample-quantized. Neither metric establishes physical presentation latency.
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
from pathlib import Path
import statistics
import sys
import time
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def metrics(rows, *, filter_kind="one_pole"):
    """Measure the actual one-pole boundary and short reversals, excluding resets/idle/unready captures."""
    stable = [i for i in range(1, len(rows)) if rows[i]['playing'] and rows[i]['ready']
              and rows[i - 1]['playing'] and rows[i - 1]['ready'] and not rows[i - 1]['first_frame']
              and not rows[i]['first_frame'] and len(rows[i]['target']) == len(rows[i - 1]['display'])
              and 0 < rows[i]['ts'] - rows[i - 1]['ts'] < .1]
    stable_set = set(stable)
    taus = {'rise': [], 'fall': []}
    tv_target = tv_display = jerk_target = jerk_display = 0.0
    reversal_lags, censored = [], 0
    directional_lags = {'rise': [], 'fall': []}
    directional_censored = {'rise': 0, 'fall': 0}
    reversals_target = reversals_display = 0
    for i in stable:
        dt = rows[i]['ts'] - rows[i - 1]['ts']
        for bar, (target, shown, prior) in enumerate(zip(rows[i]['target'], rows[i]['display'], rows[i - 1]['display'])):
            distance = target - prior
            alpha = (shown - prior) / distance if abs(distance) > 1e-6 else 0
            if 1e-6 < alpha < 1 - 1e-6:
                taus['rise' if distance > 0 else 'fall'].append(-dt / math.log1p(-alpha) * 1000)
            dx = target - rows[i - 1]['target'][bar]
            dy = shown - prior
            tv_target += abs(dx)
            tv_display += abs(dy)
            if i - 1 not in stable_set or len(rows[i - 2]['target']) != len(rows[i]['target']):
                continue
            old_dx = rows[i - 1]['target'][bar] - rows[i - 2]['target'][bar]
            old_dy = prior - rows[i - 2]['display'][bar]
            jerk_target += abs(dx - old_dx)
            jerk_display += abs(dy - old_dy)
            reversals_display += int(dy * old_dy < 0 and min(abs(dy), abs(old_dy)) > 1e-6)
            reversal = dx * old_dx < 0 and min(abs(dx), abs(old_dx)) > 1e-6
            reversals_target += int(reversal)
            if not reversal:
                continue
            direction = 'rise' if dx > 0 else 'fall'
            # A target may reverse again before the display follows: that event is censored, not zero-lag.
            found = False
            for j in range(i, min(i + 17, len(rows))):
                if (len(rows[j]['target']) != len(rows[i]['target']) or not rows[j]['playing']
                        or not rows[j]['ready'] or rows[j]['first_frame']
                        or not 0 < rows[j]['ts'] - rows[j - 1]['ts'] < .1):
                    break
                if j > i and (rows[j]['target'][bar] - rows[j - 1]['target'][bar]) * (1 if dx > 0 else -1) < -1e-6:
                    break
                if (rows[j]['display'][bar] - rows[j - 1]['display'][bar]) * (1 if dx > 0 else -1) > 1e-6:
                    lag = (rows[j]['ts'] - rows[i]['ts']) * 1000
                    reversal_lags.append(lag)
                    directional_lags[direction].append(lag)
                    found = True
                    break
            censored += int(not found)
            directional_censored[direction] += int(not found)

    def quantiles(values):
        ordered = sorted(values)
        return {'count': len(values), 'median_ms': statistics.median(values) if values else None,
                'p95_ms': ordered[min(len(ordered) - 1, int(.95 * len(ordered)))] if ordered else None}

    directional = {}
    pole_valid = filter_kind == 'one_pole' and not any(row.get('single_piece', False) for row in rows)
    for direction, values in taus.items():
        if not pole_valid:
            reason = ('filter is not a verified one-pole' if filter_kind != 'one_pole' else
                      'solid-bar hysteresis follows the one-pole; final output is not a one-pole')
            directional[direction] = {'unavailable': reason}
            continue
        q = quantiles(values)
        tau = q['median_ms']
        directional[direction] = {**q, 'derived_t50_ms': None if tau is None else tau * math.log(2),
                                 'derived_t90_ms': None if tau is None else tau * math.log(10)}
    return {'stable_steps': len(stable), 'effective_tau': directional,
            'variation_display_over_target': tv_display / tv_target if tv_target else None,
            'second_difference_display_over_target': jerk_display / jerk_target if jerk_target else None,
            'target_reversals': reversals_target, 'display_reversals': reversals_display,
            'resolved_reversal_delay': quantiles(reversal_lags), 'censored_reversals': censored,
            'reversal_delay_by_direction': {direction: {**quantiles(values), 'censored': directional_censored[direction]}
                                          for direction, values in directional_lags.items()}}


def selected_prefix(frames, start, end):
    """Validate a contiguous original-input prefix and its exclusive measured window."""
    if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int):
        raise ValueError('input bounds must be integers')
    if start < 0 or end <= start or end > len(frames):
        raise ValueError('input window must be a nonempty range within the original prefix')
    prefix = frames[:end]
    stamps = [frame.timestamp_us for frame in prefix]
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError('original prefix timestamps must be strictly increasing')
    if stamps[-1] - stamps[0] > 60_000_000:
        raise ValueError('warm prefix exceeds 60 seconds')
    if stamps[-1] - stamps[start] > 10_000_000:
        raise ValueError('selected window exceeds 10 seconds')
    return prefix


def run(recording, seconds, out, *, start_input=None, end_input=None, settings_file=None):
    from tools import recording_corpus as corpus
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import native_record_identity as recorder, owner_worker_gate as gate
    from tools.visualizer_replay.virtual_display import VirtualDisplay, normalize
    from widgets.spotify_visualizer.feature_frame import canonical_json
    from widgets.spotify_visualizer.spectrum_frame_runtime import SpectrumFrameRuntime
    from widgets.spotify_visualizer.spectrum_temporal_contract import spectrum_visual_time_constant
    from core.visualizer_engine.native_schema import schema_for_mode
    from core.settings import visualizer_presets as presets

    started = time.perf_counter()
    windowed = start_input is not None or end_input is not None
    if windowed and (start_input is None or end_input is None or seconds is not None):
        raise ValueError('supply both input bounds without --seconds')
    if not windowed:
        seconds = 10 if seconds is None else seconds
        if not math.isfinite(seconds) or not 0 < seconds <= 10:
            raise ValueError('one diagnostic prefix must be in (0,10] seconds')
    fixture_settings = (None if settings_file is None else recorder.load_settings_fixture(Path(settings_file), 'spectrum'))
    settings = (None if fixture_settings is None else recorder.acceptance_settings('spectrum', None, fixture_settings))
    manifest = corpus.load_manifest()
    corpus.require_verified(corpus.working_folder(), {recording}, manifest)
    clip = evidence.load_recording(recording, 60 if windowed else seconds)
    start_input = start_input if windowed else 0
    end_input = end_input if windowed else len(clip.frames)
    frames = selected_prefix(clip.frames, start_input, end_input)
    source_hash = hashlib.sha256()
    for frame in frames:
        source_hash.update(canonical_json(frame.to_dict()) + b'\n')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    results, all_rows = {}, {}
    schema = schema_for_mode('spectrum')
    original = SpectrumFrameRuntime.resolve
    resolve_sha = hashlib.sha256(inspect.getsource(original).encode()).hexdigest()
    resolve_activation = presets.resolve_visualizer_activation_payload
    for label, display in [('ordinary', None), ('expanded', VirtualDisplay.from_descriptor(normalize(
            {'display_pixels': [3840, 2160], 'dpr': 1.0, 'style': 'default'})))]:
        rows = []
        pending = []
        facts = {}
        seen = []

        def activation(*args, **kwargs):
            payload = resolve_activation(*args, **kwargs)
            if payload.mode == 'spectrum':
                facts['resolved_activation'] = activation_facts(payload)
            return payload

        def observe(self, source_bars, **kwargs):
            resolved = original(self, source_bars, **kwargs)
            if resolved is None:
                raise RuntimeError('Spectrum runtime refused a diagnostic step')
            pending.append({'ts': kwargs['now_ts'], 'target': list(source_bars), 'display': list(resolved.bars),
                            'pre_hysteresis': list(self._presentation_bars),
                            'filter_kind': getattr(self, 'display_filter_kind', 'unknown'),
                            'playing': kwargs['playing'], 'ready': resolved.reactive_source_ready,
                            'first_frame': kwargs['first_frame'], 'viewport_height': kwargs['viewport_height'],
                            'motion_span_px': kwargs.get('display_motion_span_px'),
                            'extra_calm': kwargs.get('extra_calm', 0.0),
                            'strength': kwargs['smoothing_strength'], 'enabled': kwargs['smoothing_enabled'],
                            'single_piece': kwargs['single_piece']})
            return resolved

        class Mirror(recorder.IdentityMirror):
            def attach(self, runtime):
                super().attach(runtime)
                facts['identity'] = runtime.display_identity.as_dict()
                facts['metrics'] = self.route.metrics

            def frame(self, index):
                if time.perf_counter() - started > 180:
                    raise RuntimeError('diagnostic exceeded the three-minute wall budget')
                if index != len(seen):
                    raise RuntimeError(f'noncontiguous original input: expected {len(seen)}, got {index}')
                seen.append(index)
                if len(pending) != 1:
                    raise RuntimeError(f'input {index}: expected one actual Spectrum resolve, got {len(pending)}')
                row = pending.pop()
                if index < start_input:
                    return {'input': index}
                native = self._native(pack_blocks=False)
                row.update(input=index, native_drawn=native['drawn'], native_bars=None, native_target=None)
                if native['drawn']:
                    data = schema.layout.unpack(native['record'], names=('bars', 'bars_len', 'bar_count'))
                    row['native_bars'] = list(data['bars'][:data['bars_len']])
                    row['native_target'] = native['card'].get('target_size')
                rows.append(row)
                return {'input': index}

        mirror = Mirror(recorder.MODES['spectrum'], None, switch_input=len(frames), out=None,
                        delivery_only=True, virtual_display=display)
        with mock.patch.object(SpectrumFrameRuntime, 'resolve', observe), \
                mock.patch.object(presets, 'resolve_visualizer_activation_payload', activation):
            gate.identity_run('spectrum', [('input', frame) for frame in frames], worker=False,
                              scene_mirror=mirror, virtual_display=display, collect_logical=False, settings=settings)
        if len(seen) != len(frames) or len(rows) != end_input - start_input or pending or mirror.route_failures:
            raise RuntimeError('incomplete diagnostic production-owner capture')
        if 'resolved_activation' not in facts:
            raise RuntimeError('missing actual production activation settings provenance')
        (out / f'{label}.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in rows))
        kinds = {row['filter_kind'] for row in rows}
        filter_kind = next(iter(kinds)) if len(kinds) == 1 else 'mixed'
        height = rows[-1]['viewport_height']
        strength = rows[-1]['strength']
        results[label] = {**facts, **metrics(rows, filter_kind=filter_kind),
                          'filter_kind': filter_kind, 'resolve_source_sha256': resolve_sha,
                          'pre_hysteresis_metrics': metrics([{**row, 'display': row['pre_hysteresis'], 'single_piece': False} for row in rows], filter_kind=filter_kind),
                          'inputs': len(rows),
                          'native_drawn_inputs': sum(row['native_drawn'] for row in rows),
                          'filter_heights': sorted(set(row['viewport_height'] for row in rows)),
                          'motion_spans_px': sorted({row['motion_span_px'] for row in rows if row['motion_span_px'] is not None}),
                          'extra_calm': sorted(set(row['extra_calm'] for row in rows)),
                          'strengths': sorted(set(row['strength'] for row in rows)),
                          'enabled': sorted(set(row['enabled'] for row in rows)),
                          'single_piece': sorted(set(row['single_piece'] for row in rows)),
                          'observed_config_tau_ms': spectrum_visual_time_constant(strength, viewport_height=height) * 1000 if filter_kind == 'one_pole' else None,
                          'hypothetical_2160_height_tau_ms': spectrum_visual_time_constant(strength, viewport_height=2160) * 1000 if filter_kind == 'one_pole' else None,
                          'native_targets': sorted(set(tuple(row['native_target']) for row in rows if row['native_target']))}
        all_rows[label] = rows
    result = {'recording': recording, 'recording_sha256': corpus.admitted(manifest)[recording]['sha256'],
              'input_clip_sha256': source_hash.hexdigest(), 'seconds': seconds, 'inputs': len(frames),
              'window': {'start_input': start_input, 'end_input': end_input,
                         'clock': 'absolute replay timestamps; end timestamp is last included input',
                         'origin_timestamp_us': frames[0].timestamp_us,
                         'start_timestamp_us': frames[start_input].timestamp_us, 'end_timestamp_us': frames[-1].timestamp_us},
              'settings': ('actual production preset 0 through OwnerRig; no overrides' if settings_file is None
                           else 'frozen fixture through canonical Custom activation'),
              'settings_file': (None if settings_file is None else str(Path(settings_file))),
              'settings_file_sha256': (None if settings_file is None else hashlib.sha256(Path(settings_file).read_bytes()).hexdigest()),
              'source_targets_identical': [r['target'] for r in all_rows['ordinary']] == [r['target'] for r in all_rows['expanded']],
              'display_outputs_identical': [r['display'] for r in all_rows['ordinary']] == [r['display'] for r in all_rows['expanded']],
              'elapsed_s': time.perf_counter() - started, 'results': results,
              'source_sha256': {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in (ROOT / 'widgets/spotify_visualizer' / name for name in
                                   ('spectrum_frame_runtime.py', 'spectrum_temporal_contract.py',
                                    'logical_frame_capture.py', 'spectrum_solid_hysteresis.py'))},
              'limitations': ['No GPU, physical display, swap or input-to-visible latency measurement.',
                  'Target includes upstream DSP/AGC/shaping; filter metrics isolate only the display boundary.',
                  'Native bars may be resampled for expanded bar count; they are separately retained.',
                  'Derived t50/t90 are fitted one-pole step equivalents, not detected musical attack/release events.',
                  'When solid-piece hysteresis is active, final-output pole fitting is unavailable.',
                  'One selected window/preset/style, not all authored presets or Spectrum acceptance.']}
    (out / 'summary.json').write_text(json.dumps(result, indent=2))
    return result


def activation_facts(payload):
    """Retain the resolved production settings and authored-file identity, without changing either owner."""
    text = json.dumps(payload.resolved_config, sort_keys=True, allow_nan=False)
    path = Path(payload.preset_path) if payload.preset_path else None
    return {'mode': payload.mode, 'preset_index': payload.preset_index, 'preset_name': payload.preset_name,
            'is_custom': payload.is_custom, 'preset_path': None if path is None else str(path),
            'preset_sha256': None if path is None else hashlib.sha256(path.read_bytes()).hexdigest(),
            'resolved_settings': json.loads(text), 'settings_sha256': hashlib.sha256(text.encode()).hexdigest()}


def stdout_summary(result, out):
    """Keep detailed activation settings in summary.json, not the console."""
    owner_keys = ('filter_kind', 'filter_heights', 'motion_spans_px', 'strengths', 'extra_calm',
                  'native_drawn_inputs', 'variation_display_over_target',
                  'second_difference_display_over_target', 'target_reversals', 'display_reversals',
                  'reversal_delay_by_direction')
    return {'out': str(out), 'recording': result['recording'], 'recording_sha256': result['recording_sha256'],
            'input_clip_sha256': result['input_clip_sha256'], 'window': result['window'],
            'inputs': result['inputs'], 'elapsed_s': result['elapsed_s'],
            'settings_file_sha256': result['settings_file_sha256'],
            'source_targets_identical': result['source_targets_identical'],
            'display_outputs_identical': result['display_outputs_identical'],
            'results': {name: {**{key: values[key] for key in owner_keys},
                               'settings_sha256': values['resolved_activation']['settings_sha256']}
                        for name, values in result['results'].items()}}


def main(argv=None):
    from tools import artifact_paths
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--recording', required=True)
    parser.add_argument('--seconds', type=float, default=None)
    parser.add_argument('--start-input', type=int)
    parser.add_argument('--end-input', type=int)
    parser.add_argument('--settings-file', type=Path)
    parser.add_argument('--out', type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args(argv)
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:           # the owner replay's GL process, by name (Vulkan is the default)
        from rendering.quick.bootstrap import configure_quick_graphics

        configure_quick_graphics(backend="opengl", reason="spectrum-filter-diagnostic")
    app = QApplication.instance() or QApplication(['spectrum-filter-diagnostic', '-platform', 'offscreen'])
    result = run(args.recording, args.seconds, args.out, start_input=args.start_input, end_input=args.end_input, settings_file=args.settings_file)
    print(json.dumps(stdout_summary(result, args.out)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
