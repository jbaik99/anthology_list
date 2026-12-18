"""Read-only analysis of archived measurements; never changes official results.

This script compares uncertainty diagnostics, not alternative passing scores.
Run with the existing NumPy dependency directory on PYTHONPATH.
"""
import hashlib
import json
import math
from pathlib import Path
import statistics
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
COLLECTIONS = (
    ROOT / 'review-repair-20261031/reference-83fad76-results.zip',
    ROOT / 'review-repair-20261031/reference-3aed330-results.zip',
    ROOT / 'reference-1ff00883-20261101/official-reference-results.zip',
)
METHODS = ('q25_ratio', 'paired_order_median', 'paired_order_trimmed_log')


def estimates(samples):
    """samples: (..., pairs, modules); preserve each observation's partner."""
    if samples.shape[-2] % 2 or np.any(~np.isfinite(samples)) or np.any(samples <= 0):
        raise ValueError('Require complete, finite, positive, balanced measurements')
    q = np.quantile(samples, .25, axis=-2)
    logs = np.log(samples[..., :, 0] / samples[..., :, 1])
    orders = (logs[..., ::2], logs[..., 1::2])
    trim = orders[0].shape[-1] // 4
    return {
        'q25_ratio': q[..., 0] / q[..., 1],
        'paired_order_median': np.exp(sum(np.median(v, axis=-1) for v in orders) / 2),
        'paired_order_trimmed_log': np.exp(sum(np.mean(
            np.sort(v, axis=-1)[..., trim:v.shape[-1]-trim], axis=-1)
            for v in orders) / 2),
    }


def bootstrap(samples, rng, block_pairs, repetitions=4000):
    """Circular adjacent-pair blocks preserve AB/BA balance and local dependence.

    Block lengths are a sensitivity diagnostic, not an independence guarantee.
    No confidence interval from this script is an acceptance or scoring rule.
    """
    count = samples.shape[0]
    if block_pairs % 2 or count % 2:
        raise ValueError('Blocks and samples must preserve the two pair orders')
    units = samples.reshape(count // 2, 2, 2)
    block_units = block_pairs // 2
    starts = rng.integers(0, len(units), size=(repetitions, math.ceil(len(units) / block_units)))
    indices = ((starts[..., None] + np.arange(block_units)) % len(units))
    indices = indices.reshape(repetitions, -1)[:, :len(units)]
    draws = units[indices].reshape(repetitions, count, 2)
    return {name: list(map(float, np.quantile(values, [.025, .975])))
            for name, values in estimates(draws).items()}


def main():
    rng = np.random.default_rng(1921101)
    rows, inventory = [], []
    for path in COLLECTIONS:
        inventory.append({'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        with zipfile.ZipFile(path) as archive:
            for name in sorted(archive.namelist()):
                if not name.endswith('/verifier/details.json'):
                    continue
                report = json.loads(archive.read(name))
                for control in report.get('stability_controls', []):
                    pairs = control['pairs']
                    for i, pair in enumerate(pairs):
                        if pair['order'] != [i % 2, 1 - i % 2]:
                            raise ValueError('Archived schedule differs; stratify explicitly')
                    samples = np.array([[pair['runs'][str(m)]['seconds'] for m in (0, 1)]
                                        for pair in pairs])
                    values = {key: float(value) for key, value in estimates(samples).items()}
                    row = {
                        'collection': path.name, 'report': name,
                        'protocol': report.get('timing_protocol', {}).get('version'),
                        'recorded_status': report['status'],
                        'geometry': [control['L'], control['D'], control['pages']],
                        'phase': control['phase'], 'pairs': len(pairs),
                        'recorded_summary': control['summary'],
                        'diagnostic_estimates': values,
                    }
                    if path == COLLECTIONS[-1]:
                        row['block_bootstrap_diagnostics'] = {
                            str(block): bootstrap(samples, rng, block) for block in (2, 4, 6)
                        }
                    rows.append(row)
    episodes = []
    old = ROOT / 'review-repair-20261031/tma-52e84ae9-results.zip'
    with zipfile.ZipFile(old) as archive:
        for name in sorted(archive.namelist()):
            if not name.endswith('/verifier/details.json'):
                continue
            report = json.loads(archive.read(name))
            for case in report['cases']:
                # This archived plan used the same 32x128 writeback for pages >8.
                # Its data is an inherited identity diagnostic, not a v4 control.
                if not case.get('measured') or case['pages'] <= 8:
                    continue
                fractions = {}
                for m in (0, 1):
                    values = [p['runs'][str(m)]['seconds'] for p in case['pairs']]
                    fractions[str(m)] = sum(v > 1.5 * min(values) for v in values) / len(values)
                if max(fractions.values()) > .20:
                    episodes.append({'report': name, 'geometry': [case['L'], case['D'], case['pages']],
                                     'mapping': case['mapping'], 'slow_fraction': fractions,
                                     'recorded_speedup': case['speedup']})
    summary = {}
    for collection in COLLECTIONS:
        group = [r for r in rows if r['collection'] == collection.name]
        summary[collection.name] = {'controls': len(group), 'methods': {
            method: {'min': min(r['diagnostic_estimates'][method] for r in group),
                     'max': max(r['diagnostic_estimates'][method] for r in group),
                     'point_estimates_outside_one_percent': sum(
                         abs(r['diagnostic_estimates'][method]-1) > .01 for r in group)}
            for method in METHODS}}
    result = {
        'frozen_head': '1ff008834bc940ef62a38ebc466d28319f8e4577',
        'diagnostic_only': True, 'official_scores_and_statuses_unchanged': True,
        'new_gpu_runs': 0, 'task_source_changes': 0,
        'source_archives': inventory, 'summary': summary, 'controls': rows,
        'inherited_doubling_episodes': episodes,
        'limitations': [
            'Retrospective estimator comparison is not held-out qualification.',
            'Block bootstrap requires appropriate dependence assumptions; lengths 2/4/6 are sensitivity checks.',
            'Alternative point estimates inside a bound do not establish precision.',
            'Different protocols and hosts are kept labeled; no compatible official collection is fabricated.',
            'Performance headroom over vectorization requires the same-protocol comparison; this analysis does not provide it.',
        ],
    }
    output = Path(__file__).with_name('existing-measurements.json')
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'output': str(output), 'controls': len(rows), 'summary': summary,
                      'inherited_doubling_cases': len(episodes)}, indent=2))


if __name__ == '__main__':
    main()
