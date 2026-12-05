"""Selected hidden native Spectrum corner pixels; explicit module/source, no reference updates.

Run separately with the old and candidate shader, --expect defect|fixed. This
uses spectrum_check's stream/scene seam and regen_qrc's canonical QSB baker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'native/core/python'))
_WORK = None        # the scratch folder this run writes into (see ``_run``)


def read_uniform_block(block, members):
    """Decode the actual reflected native block, not diagnostic layout estimates."""
    formats = {name: 'f' for name in ('u_bars', 'u_bars_left', 'u_bar_width_px', 'u_bar_height_scale',
                                     'u_visual_scale', 'u_border_radius', 'u_fade')}
    formats.update({name: '4f' for name in ('u_content_rect', 'u_fill_color', 'u_border_color')})
    formats.update({name: 'i' for name in ('u_segments', 'u_single_piece', 'u_quick_item_coords')})
    offsets = {row[0]: row[2] for row in members}
    values = {}
    for name, fmt in formats.items():
        unpacked = struct.unpack_from('<' + fmt, block, offsets[name])
        values[name] = unpacked[0] if len(unpacked) == 1 else unpacked
    return values


def author_record(base, count, value, radius, segmented, seam):
    """Author both record style and levels so compiled and runtime-pack owners agree."""
    from core.visualizer_engine.spectrum_native_schema import LAYOUT
    record = bytearray(seam._seam_record(base, count))
    for field in ('bars', 'peaks'):
        for index in range(count):
            struct.pack_into('<d', record, LAYOUT.field(field).offset + 8 * index, value)
    struct.pack_into('<I', record, LAYOUT.field('single_piece').offset, int(not segmented))
    struct.pack_into('<d', record, LAYOUT.field('border_radius').offset, radius)
    for field, rgba in [('fill_color', (255., 0., 0., 255.)), ('border_color', (255., 255., 255., 255.))]:
        struct.pack_into('<4d', record, LAYOUT.field(field).offset, *rgba)
    return bytes(record)


def corner_samples(left, width, inner_bottom, shape_height, radius, segmented):
    """Pixel centres in the analytic curved ring, outside both straight strips."""
    samples = {}
    for py in range(math.floor(inner_bottom - shape_height), math.ceil(inner_bottom)):
        y = inner_bottom - (py + 0.5)
        for px in range(math.floor(left), math.ceil(left + width)):
            x = px + 0.5 - left
            if not (1.0 < x < width - 1.0 and 1.0 < y < shape_height - 1.0):
                continue
            for side, dx in (('left', radius - x), ('right', x - (width - radius))):
                if dx <= 0:
                    continue
                for end, dy in (('top', y - (shape_height - radius)), ('bottom', radius - y)):
                    if dy <= 0 or (end == 'bottom' and not segmented):
                        continue
                    distance = math.hypot(dx, dy)
                    if max(radius - 1, 0) + 0.01 < distance < radius - 0.01:
                        samples.setdefault(f'{end}_{side}', (px, py))
    return samples


def _run(argv=None):
    from tools import artifact_paths
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module-dir', type=Path, required=True)
    parser.add_argument('--shader', type=Path, required=True)
    parser.add_argument('--output', type=artifact_paths.evidence_arg, required=True)
    parser.add_argument('--api', choices=('vulkan', 'opengl'), default='vulkan')
    parser.add_argument('--expect', choices=('defect', 'fixed'), required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f'the output folder already exists: {args.output}')
    global _WORK
    from tools import evidence_media
    destination = args.output
    # Written in scratch, published to --output when the run succeeds (kept, path printed, when it fails).
    _WORK = evidence_media.redirect_output(args, 'output', 'spectrum_corner_probe')
    args.output.mkdir(parents=True, exist_ok=False)
    from tools import regen_qrc
    pack_path = args.output / 'spectrum.frag.qsb'
    regen_qrc._bake_quick_shader(regen_qrc.quick_shader_baker(sys.executable), args.shader, pack_path,
                                 regen_qrc.quick_shader_targets(), subprocess.run)
    pack = pack_path.read_bytes()
    from rendering.quick.bootstrap import configure_quick_graphics
    configure_quick_graphics(backend=args.api, reason='spectrum-corner-probe')
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine
    from PIL import Image
    import spectrum_check as seam
    import host_check
    from rendering.native import load
    from tests.test_native_core_spectrum_program import _frame

    app = QGuiApplication(['spectrum-corner-probe'])
    core = load(args.module_dir.resolve())
    instance = core.vulkan_instance(validation=True) if args.api == 'vulkan' else None
    if instance is not None and not instance.get('ok'):
        raise RuntimeError(f'Vulkan instance refused: {instance}')
    engine = QQmlEngine()
    host = core.hidden_host(*seam.HOST_PIXELS)
    results = []
    try:
        base_record, card, settings = _frame()
        card = seam._card_for_item(dict(card, dpr=1.0))
        settings = dict(settings, u_visual_scale=1.0, u_fill_color=(1., 0., 0., 1.),
                        u_border_color=(1., 1., 1., 1.), u_fade=1., u_bar_height_scale=1.,
                        u_content_rect=(0., 0., *card['oriented_size']), u_segments=8,
                        u_rainbow_border=0, u_rainbow_fill=0, u_rainbow_ghost=0,
                        u_ghost_alpha=0., u_ghost_fill_mix=0., u_gloss=0.,
                        u_fill_gradient_mix=0., u_peak_cap_mix=0., u_pattern_mix=0.,
                        u_spectrum_glow_enabled=0)
        members = core.spectrum_block_layout(pack)['members']
        for name, radius, segmented in [('fractional_r2', 2., False), ('r4', 4., False),
                                         ('segments_r4', 4., True), ('straight_r0', 0., False)]:
            case_settings = dict(settings, u_border_radius=radius, u_single_piece=0 if segmented else 1)
            card['settings'] = case_settings
            def packed(value):
                record = author_record(base_record, 64, value, radius, segmented, seam)
                block, facts = core.spectrum_block(record, seam._bare(card), pack, seam._settings_for_card(card))
                if block is None:
                    raise RuntimeError(f'{name}: native block refused: {facts}')
                return record, read_uniform_block(block, members), facts
            _record, first, _facts = packed(.1)
            scale = first['u_visual_scale']
            if first['u_quick_item_coords'] != 1 or scale != 1.:
                raise RuntimeError(f'{name}: fixture needs item coordinates at unit scale: {first}')
            inner_height = first['u_content_rect'][3] - 12. * scale
            height_scale = min(max(first['u_bar_height_scale'], 1.), 1.85)
            desired_bar = (19.6 / inner_height / height_scale) ** (1 / 1.15)
            gain = first['u_bars'] / .1
            if gain <= 0 or not 0 < desired_bar / gain <= 1:
                raise RuntimeError(f'{name}: native level transfer cannot produce fixture height: {first}')
            record, effective, facts = packed(desired_bar / gain)
            left, width = effective['u_bars_left'], effective['u_bar_width_px']
            inner_bottom = effective['u_content_rect'][1] + effective['u_content_rect'][3] - 6. * scale
            active_height = min(min(max(effective['u_bars'], 0.), 1.) ** 1.15 * height_scale, .95) * inner_height
            segments = effective['u_segments']
            shape_height = (math.floor((inner_height - scale * (segments - 1)) / segments / scale) * scale
                            if segmented else active_height)
            effective_radius = min(effective['u_border_radius'], width * .5, shape_height * .5)
            if (effective['u_single_piece'] != int(not segmented)
                    or max(abs(a-b) for a,b in zip(effective['u_fill_color'], (1.,0.,0.,1.))) > 1e-5
                    or any(abs(v-1.) > 1e-5 for v in effective['u_border_color'])):
                raise RuntimeError(f'{name}: effective native fixture style differs: {effective}')
            probes = corner_samples(left, width, inner_bottom, shape_height, effective_radius, segmented) if radius else {}
            required = 4 if segmented else (1 if radius else 0)
            if len(probes) < required:
                raise RuntimeError(f'{name}: expected {required} analytic corner samples, got {probes}; '
                                   f'shape_height={shape_height}, effective={effective}')
            # Unchanged straight side, top and interior controls, chosen away from arcs.
            middle = math.floor(left + width / 2)
            probes.update(side=(math.floor(left), math.floor(inner_bottom - shape_height / 2)),
                          top=(middle, math.floor(inner_bottom - shape_height)),
                          fill=(middle, math.floor(inner_bottom - shape_height / 2)),
                          outside=(middle, math.floor(inner_bottom - shape_height) - 2))
            scene = seam.Scene(core, engine, host, program=False)
            stream = seam.Stream()
            try:
                scene.spectrum.program(pack)
                scene.place(card)
                before_bind = scene.spectrum.state()['program']['settings']
                scene.spectrum.bind(stream.name, expect=stream.expect)
                after_bind = scene.spectrum.state()['program']['settings']
                if after_bind != before_bind:
                    raise RuntimeError(f'{name}: binding changed native settings: {before_bind} -> {after_bind}')
                scene.spectrum.settings(seam._settings_for_card(card))
                stream.publish(bytes(record), 1.)
                scene.spectrum.update()
                host.frames(seam.REST_FRAMES)
                pixels = scene.read(card)
                Image.fromarray(pixels, 'RGBA').save(args.output / f'{name}.png')
                readings = {}
                for role, (x, y) in probes.items():
                    rgb = tuple(int(v) for v in pixels[y, x, :3])
                    expected = (255, 0, 0) if role == 'fill' else ((0, 0, 0) if role == 'outside' else (255, 255, 255))
                    readings[role] = {'pixel': [x, y], 'rgb': rgb, 'expected': expected,
                                      'pass': max(abs(a-b) for a, b in zip(rgb, expected)) <= 2}
                controls = all(row['pass'] for role, row in readings.items() if role in ('side', 'top', 'fill', 'outside'))
                corners = [row['pass'] for role, row in readings.items() if role not in ('side', 'top', 'fill', 'outside')]
                passed = controls and (all(corners) if args.expect == 'fixed' else (not all(corners) if corners else True))
                results.append({'case': name, 'pass': passed, 'readings': readings, 'frame_facts': facts,
                                'effective_uniforms': effective, 'active_height': active_height,
                                'shape_height': shape_height, 'effective_radius': effective_radius,
                                'bound_settings': after_bind, 'draw_state': scene.spectrum.state(),
                                'record_sha256': hashlib.sha256(record).hexdigest(),
                                'rgba_sha256': hashlib.sha256(pixels.tobytes()).hexdigest(),
                                'dimensions': [pixels.shape[1], pixels.shape[0]]})
            finally:
                stream.close()
                scene.close(app)
                host.frames(2)
                host_check._flush_deletes(app)
    finally:
        host.close()
        host_check._flush_deletes(app)
        if args.api == 'vulkan':
            core.destroy_vulkan_instance()
    report = {'pass': all(row['pass'] for row in results), 'expect': args.expect, 'api': args.api,
              'shader': str(args.shader.resolve()), 'module_dir': str(args.module_dir.resolve()),
              'shader_sha256': hashlib.sha256(args.shader.read_bytes()).hexdigest(),
              'pack_sha256': hashlib.sha256(pack).hexdigest(), 'native': core.info, 'cases': results,
              'limits': ['Selected controlled native pixels, not reactivity or reference-baseline acceptance.']}
    (args.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'pass': report['pass'], 'expect': args.expect, 'api': args.api,
                      'cases': {row['case']: row['pass'] for row in results},
                      'report': str(destination / 'report.json')}), flush=True)
    return 0 if report['pass'] else 1


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        return _run(arguments)
    except Exception:
        failure = {'pass': False, 'arguments': arguments, 'fixture_failure': traceback.format_exc()}
        if _WORK is not None or '--output' in arguments:
            output = _WORK or Path(arguments[arguments.index('--output') + 1])
            if output.is_dir():
                report = output / 'report.json'
                if not report.exists():
                    report.write_text(json.dumps(failure, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(failure, indent=2), flush=True)
        return 1


if __name__ == '__main__':
    from tools import evidence_media
    raise SystemExit(evidence_media.finish(main()))
