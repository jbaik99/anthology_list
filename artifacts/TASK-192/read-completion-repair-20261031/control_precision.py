"""Baseline-only uncertainty diagnostic; never changes a recorded score/status."""
import json
from pathlib import Path
import zipfile
import numpy as np

ROOT = Path('/home/ubuntu/anthology/artifacts/TASK-192/review-repair-20261031')
rng = np.random.default_rng(19220261031)
records = []
with zipfile.ZipFile(ROOT / 'reference-3aed330-results.zip') as archive:
    for name in archive.namelist():
        if not name.endswith('/verifier/details.json'):
            continue
        report = json.loads(archive.read(name))
        for control in report.get('stability_controls', []):
            pairs = control.get('pairs', [])
            if len(pairs) != 12 or 'summary' not in control:
                continue
            order_values = [np.array([[p['runs'][str(m)]['seconds'] for m in (0, 1)]
                for p in pairs if p['order'][0] == order]) for order in (0, 1)]
            samples = [v[rng.integers(0, len(v), size=(10000, len(v)))]
                       for v in order_values]
            boot = np.concatenate(samples, axis=1)
            q = np.quantile(boot, .25, axis=1, method='linear')
            ratio = q[:, 0] / q[:, 1]
            low, high = map(float, np.quantile(ratio, [.025, .975]))
            records.append({'path': name, 'L': control['L'], 'D': control['D'],
                'pages': control['pages'], 'phase': control['phase'],
                'recorded_speedup': control['summary']['speedup'],
                'recorded_passed': control['summary']['passed'],
                'diagnostic_bootstrap_95pct': [low, high],
                'contains_unity': low <= 1 <= high,
                'entire_interval_within_one_percent': low >= .99 and high <= 1.01})
result = {'method': '10,000 paired resamples stratified by execution order; baseline controls only',
    'limitations': '12 pairs cannot establish independent host-state or asymptotic quantile behavior. These are uncertainty diagnostics, not new GPU results or a passing rule.',
    'all_recorded_statuses_unchanged': True, 'control_count': len(records),
    'one_percent_precision_count': sum(r['entire_interval_within_one_percent'] for r in records),
    'records': records}
out = Path(__file__).resolve().parent / 'control-precision.json'
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k:v for k,v in result.items() if k!='records'}, indent=2))
print(json.dumps([r for r in records if not r['recorded_passed']], indent=2))
