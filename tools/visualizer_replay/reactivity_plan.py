"""Plan one mode's reactivity material; explicitly execute a scoped comparison when requested."""
from __future__ import annotations

import argparse
import json
import math
import sys
import uuid
from pathlib import Path

from tools import recording_corpus
from tools.visualizer_replay import reactivity_store as rs


def describe_selection(mode, *, layers=('L',), recording=None, window=None, role=None, run=None,
                       stored=False, action='compare', store_dir=None, case=None, out=None):
    if mode not in rs.TIERS or action not in ('capture', 'compare'):
        raise ValueError('unknown mode or action')
    if not layers or len(set(layers)) != len(layers) or set(layers) - {'L', 'P'}:
        raise ValueError('layers must contain L and/or P once')
    if case is not None and (not case or stored or any(value is not None for value in (window, role, run))):
        raise ValueError('--case needs a name and cannot be combined with --stored, --window, --role or --run')
    if stored and any(value is not None for value in (recording, window, role, run)):
        raise ValueError('--stored cannot be combined with material selectors')
    if recording is None and any(value is not None for value in (window, role, run)):
        raise ValueError('--window, --role and --run require --recording')
    manifest = recording_corpus.load_manifest()
    inventory = rs.material(mode, manifest)
    if case is not None:
        matches = [item for item in inventory if set(item['layers']) & set(layers)
                   and (recording is None or item['recording'] == recording)
                   and case in (item['role'], item['role'].split(':', 1)[-1], item['window'])]
        if len(matches) != 1:
            raise ValueError(f'case {case!r} matched {len(matches)} entries; specify a unique case and recording')
        item = matches[0]
        recording, window, role, run = item['recording'], item['window'], item['role'], item['run']
    policy = rs.P_PRESENTATIONS.get(mode)
    full_coverage = stored or recording is None
    result = {
        'mode': mode, 'layers': list(layers), 'action': action,
        'deferred': rs.DEFERRED_MODES.get(mode),
        'quality_scope': {'detail': rs.CANONICAL_DETAIL,
                          'coverage': 'High acceptance only; other product qualities are outside this proof scope'},
        'fixture': rs.fixture_identity(mode), 'inventory': inventory,
        'coverage_status': 'evaluated' if full_coverage else 'not_evaluated',
        'coverage_blockers': {'material': rs.material_problems(mode, manifest) if full_coverage else None,
                              'variants': rs.uncovered_variants(mode) if full_coverage else None},
        'p_policy': {'admitted': policy is not None, 'presentation': policy,
                     'apis': list(rs.P_APIS.get(mode, ()))},
        'selected': None, 'estimate': None,
        'preflight': 'Inventory and cost only; corpus, store provenance, runtime and replay were not checked.',
    }
    if not stored and recording is None:
        return result
    selected = rs.select_material(mode, recording=recording, window=window, role=role, run=run,
                                  all_material=stored, layers=tuple(layers), manifest=manifest)
    entries = recording_corpus.admitted(manifest)
    # The full admitted recording duration is an upper bound for a prefix, independent of input cadence.
    runs = []
    for item in selected:
        duration = entries[item['recording']].get('duration_s')
        if (not isinstance(duration, (int, float)) or isinstance(duration, bool)
                or not math.isfinite(duration) or duration <= 0):
            raise ValueError(f"{item['recording']}: admitted duration missing or invalid")
        runs.append({**item, '_seconds': min(float(duration), rs.CANONICAL_SECONDS) if item['window'] is None
                     else float(duration)})
    result['selected'] = selected
    result['estimate'] = rs.estimate(mode, action, runs, tuple(layers), rs.P_APIS.get(mode, ()),
                                     store=Path(store_dir) if store_dir is not None else None)
    if not stored and action == 'compare':
        from tools import artifact_paths
        destination = str(out) if out is not None else artifact_paths.default_evidence('native_core', 'fast_proof', mode + '_compare_' + uuid.uuid4().hex)
        item = selected[0]
        command = ['--mode', mode, '--recording', item['recording'], '--store', 'compare',
                   '--layers', *layers, '--role', item['role'], '--out', destination]
        if item['window'] is not None:
            command += ['--window', item['window']]
        if item['run']:
            command += ['--run', item['run']]
        if store_dir is not None:
            command += ['--store-dir', str(store_dir)]
        result['compare_argv'] = command
    result['estimate_basis'] = 'Full admitted recording duration bounds window pre-roll; measured costs may refine it.'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=sorted(rs.TIERS))
    parser.add_argument('--layers', nargs='+', choices=('L', 'P'), default=['L'])
    parser.add_argument('--recording')
    parser.add_argument('--case', help='unique material role, role suffix or window name')
    parser.add_argument('--execute', action='store_true', help='execute one selected comparison')
    parser.add_argument('--out', type=Path, help='comparison evidence folder')
    parser.add_argument('--window')
    parser.add_argument('--role')
    parser.add_argument('--run')
    parser.add_argument('--stored', action='store_true')
    parser.add_argument('--action', choices=('capture', 'compare'), default='compare')
    parser.add_argument('--store-dir', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.execute and (args.action != 'compare' or args.stored or (args.case is None and args.recording is None)):
            raise ValueError('--execute requires one explicitly selected comparison; bulk and capture are not supported')
        report = describe_selection(args.mode, layers=tuple(args.layers), recording=args.recording,
                                    window=args.window, role=args.role, run=args.run, stored=args.stored,
                                    action=args.action, store_dir=args.store_dir, case=args.case, out=args.out)
    except (ValueError, OSError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2
    console = report
    if report['selected'] is not None:
        # A scoped command should explain that selection, without dumping every
        # unrelated branch again. The mode-only command retains the full inventory.
        console = {key: value for key, value in report.items()
                   if key not in ('inventory', 'coverage_blockers')}
        console['inventory_count'] = len(report['inventory'])
        console['coverage_blocker_counts'] = {key: None if value is None else len(value)
                                              for key, value in report['coverage_blockers'].items()}
        console['inventory_argv'] = ['--mode', args.mode]
    print(json.dumps(console, indent=2), flush=True)
    if args.execute:
        from tools.visualizer_replay import native_record_identity
        return native_record_identity.main(report['compare_argv'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
