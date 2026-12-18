"""Inspect retained official records. Does not change task sources or scores."""
import collections
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import zipfile

HERE = Path(__file__).resolve().parent
ARCHIVE = Path('/tmp/TASK192-baseline-af5b6ca2f.zip')
REPO = Path('/home/ubuntu/anthology/inference-optimization-1')


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def median_pair_replay(pairs):
    orders = {order: [p['runs']['0']['seconds'] / p['runs']['1']['seconds']
                      for p in pairs if p['order'][0] == order] for order in (0, 1)}
    if not all(orders.values()):
        return None
    return math.sqrt(statistics.median(orders[0]) * statistics.median(orders[1]))


def geometric(values):
    return math.exp(statistics.mean(map(math.log, values))) if values else None


inspector = load_module('official_inspector', HERE.parent / 'checkin-repair-20261102/inspect-official-archive.py')
timing = load_module('official_timing', REPO / 'tasks/hicache-page-writeback/tests/runtime/timing_stats.py')
expected = json.loads((HERE / 'expected-run-fingerprints.json').read_text())
audit = inspector.inspect(ARCHIVE, expected, 'baseline')
assert audit['archive_sha256'] == '483a389a533f7c216a4656f152a60d7b794ef8c22325f87d92cb65a79ca5a69c'
with zipfile.ZipFile(ARCHIVE) as source:
    for row in audit['rows']:
        split_file = 'validation' if row['split'] == 'validation' else 'test'
        root_name = f"run-{row['trial']}/{split_file}.json"
        exists = root_name in source.namelist()
        root = json.loads(source.read(root_name)) if exists else {}
        expected_result = str(Path(row['source']).parent.parent / 'result.json')
        row['accepted_root'] = {
            'path': root_name, 'exists': exists,
            'same_head': root.get('head_sha') == expected['head'],
            'same_result_pointer': str(root.get('harbor_result', '')).endswith('/' + expected_result.split('/', 1)[1]),
            'same_speedup': root.get('metrics', {}).get('speedup') == row.get('result', {}).get('speedup'),
        }
        row['all_checks_pass'] = row['all_checks_pass'] and all(
            row['accepted_root'][k] for k in ('exists', 'same_head', 'same_result_pointer', 'same_speedup'))
    details = [(n, json.loads(source.read(n))) for n in source.namelist() if n.endswith('/verifier/details.json')]
    failed_name, failed = next((n, d) for n, d in details if 'baseline-test-3/' in n)
    control = next(c for c in failed['stability_controls'] if not c['summary']['passed'])
    original_summary = timing.summarize_pairs(control['pairs'])
    assert math.isclose(original_summary['speedup'], control['summary']['speedup'], abs_tol=1e-14)
    failure = {
        'path': failed_name, 'status': failed['status'], 'error': failed['error'],
        'geometry': {k: control[k] for k in ('L', 'D', 'pages', 'mapping', 'phase')},
        'timed_pairs': len(control['pairs']), 'summary': control['summary'],
        'order_quantiles_seconds': original_summary['order_quantiles'],
        'four_chronological_blocks': [
            {'first_pair': start, 'pair_count': 48,
             'original_q25_speedup': timing.summarize_pairs(control['pairs'][start:start + 48])['speedup'],
             'order_median_replay': median_pair_replay(control['pairs'][start:start + 48])}
            for start in range(0, 192, 48)],
        'completed_cases': len(failed['cases']),
        'completed_primary_cases': sum(c.get('scored', False) for c in failed['cases']),
        'missing_output_not_replaced_with_zero': True,
        'causality_limit': 'The timing records show a late change in the two-slot latency distribution. They do not identify its CPU/driver/GPU cause. Supervisor context switches alone do not explain it.',
    }
    links = collections.Counter()
    for _, record in details:
        for receipt in record['memory_admission']:
            lines = {}
            for line in receipt['guard_log'].splitlines():
                if line.startswith(('PLACEMENT_COLD ', 'PLACEMENT ')):
                    key, value = line.split(' ', 1)
                    lines[key] = json.loads(value)
            links[(lines['PLACEMENT_COLD']['pcie_link_speed'], lines['PLACEMENT']['pcie_link_speed'])] += 1
    audit['link_observations'] = [{'cold': cold, 'active': active, 'count': count}
                                  for (cold, active), count in links.items()]
    audit['failure_analysis'] = failure

# This is a sensitivity analysis of existing bytes, not an official result,
# score replacement, published source change or an additional GPU run.
replay = []
for archive in (ARCHIVE, Path('/tmp/TASK192-baseline-33ad763cf.zip'),
                Path('/tmp/TASK192-baseline-41001af28.zip'), Path('/tmp/TASK192-baseline-8817daae2.zip')):
    if not archive.exists():
        continue
    with zipfile.ZipFile(archive) as source:
        for name in source.namelist():
            if not name.endswith('/verifier/details.json'):
                continue
            record = json.loads(source.read(name))
            controls, failures, changed = [], [], []
            for c in record.get('stability_controls', []):
                pairs = c.get('pairs', [])
                if len(pairs) != c.get('timed_pairs', 12):
                    continue
                value = median_pair_replay(pairs)
                if value is None:
                    continue
                controls.append(value)
                summary = c.get('summary', {})
                # Replay the original, unchanged admission tolerances.
                passed = abs(value - 1) <= .01 and all(x <= .2 for x in summary.get('slow_fraction', {}).values())
                entry = {'geometry': {k: c[k] for k in ('L', 'D', 'pages', 'phase')},
                         'original_passed': summary.get('passed'), 'original_speedup': summary.get('speedup'),
                         'order_median_speedup': value, 'replay_passed': passed}
                if not passed:
                    failures.append(entry)
                if not summary.get('passed'):
                    changed.append(entry)
            replay.append({'archive': archive.name, 'source': name, 'control_count': len(controls),
                           'control_geometric_speedup': geometric(controls), 'failed_controls': failures,
                           'original_failed_controls': changed,
                           'complete_fourteen_controls': len(controls) == 14})
audit['offline_order_median_sensitivity'] = {
    'official_results_unchanged': True,
    'reference': 'https://github.com/anthology-research/inference-optimization-1/pull/297#discussion_r4416472708',
    'meaning': 'The human reviewer suggested order-specific medians. Replaying retained data characterizes estimator sensitivity; it cannot complete the missing Test 3 cases or certify a changed timing protocol.',
    'rows': replay,
}
audit['all_six_normal'] = all(row['all_checks_pass'] for row in audit['rows'])
audit['normal_count'] = sum(row['all_checks_pass'] for row in audit['rows'])
audit['review_posted'] = False
audit['source_changed_after_baseline_started'] = False
(HERE / 'baseline-v11-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
print(json.dumps({'normal_count': audit['normal_count'], 'all_six_normal': audit['all_six_normal'],
                  'failed_status': failure['status'], 'identity_speedup': control['summary']['speedup'],
                  'link_observations': audit['link_observations']}))
