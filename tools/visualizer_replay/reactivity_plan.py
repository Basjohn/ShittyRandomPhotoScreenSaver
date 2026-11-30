"""Read-only inventory and cost estimate for one mode's declared reactivity material."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from tools import recording_corpus
from tools.visualizer_replay import reactivity_store as rs


def describe_selection(mode, *, layers=('L',), recording=None, window=None, role=None, run=None,
                       stored=False, action='compare', store_dir=None):
    if mode not in rs.TIERS or action not in ('capture', 'compare'):
        raise ValueError('unknown mode or action')
    if not layers or len(set(layers)) != len(layers) or set(layers) - {'L', 'P'}:
        raise ValueError('layers must contain L and/or P once')
    if stored and any(value is not None for value in (recording, window, role, run)):
        raise ValueError('--stored cannot be combined with material selectors')
    if recording is None and any(value is not None for value in (window, role, run)):
        raise ValueError('--window, --role and --run require --recording')
    manifest = recording_corpus.load_manifest()
    inventory = rs.material(mode, manifest)
    policy = rs.P_PRESENTATIONS.get(mode)
    result = {
        'mode': mode, 'layers': list(layers), 'action': action,
        'fixture': rs.fixture_identity(mode), 'inventory': inventory,
        'coverage_blockers': {'material': rs.material_problems(mode, manifest),
                              'variants': rs.uncovered_variants(mode)},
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
    result['estimate_basis'] = 'Full admitted recording duration bounds window pre-roll; measured costs may refine it.'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=sorted(rs.TIERS))
    parser.add_argument('--layers', nargs='+', choices=('L', 'P'), default=['L'])
    parser.add_argument('--recording')
    parser.add_argument('--window')
    parser.add_argument('--role')
    parser.add_argument('--run')
    parser.add_argument('--stored', action='store_true')
    parser.add_argument('--action', choices=('capture', 'compare'), default='compare')
    parser.add_argument('--store-dir', type=Path)
    args = parser.parse_args(argv)
    try:
        report = describe_selection(args.mode, layers=tuple(args.layers), recording=args.recording,
                                    window=args.window, role=args.role, run=args.run, stored=args.stored,
                                    action=args.action, store_dir=args.store_dir)
    except (ValueError, OSError) as error:
        print(json.dumps({'error': str(error)}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
