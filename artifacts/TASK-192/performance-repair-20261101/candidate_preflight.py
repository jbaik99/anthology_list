"""Provisional target from two complete official collections, before final baseline.

Only reads official artifacts and writes an author diagnostic outside the task.
It cannot close either Major or replace full identity qualification. Its anchor
formula matches official_evidence.compare when final identity bounds/gap pass.
"""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import zipfile
sys.path.insert(0, '/home/ubuntu/anthology/inference-optimization-1/tasks/hicache-page-writeback/solution/qualification')
from official_evidence import read_collection


def propose(vector, reference, identity_controls):
    for field in ('protocol_sha256', 'baseline_sha256'):
        if vector[field] != reference[field]:
            raise ValueError('Collections differ in ' + field)
    if not identity_controls:
        raise ValueError('Independent trusted baseline controls are required')
    if any(not math.isfinite(v) or abs(v - 1) > .003 for v in identity_controls):
        raise ValueError('Trusted aggregate identity exceeds the fixed bound')
    cases = set(reference['evaluations'][0]['per_case'])
    for report in (vector, reference):
        if len(report['evaluations']) != 6:
            raise ValueError('Six valid official evaluations per profile are required')
        if any(set(row['per_case']) != cases for row in report['evaluations']):
            raise ValueError('Case coverage differs')
    control = math.exp(statistics.mean(math.log(max(
        1., max(row['per_case'][key] for row in vector['evaluations']))) for key in cases))
    achieved = math.exp(statistics.mean(math.log(min(
        row['per_case'][key] for row in reference['evaluations'])) for key in cases))
    spans = [max(row['speedup'] for row in report['evaluations']) -
             min(row['speedup'] for row in report['evaluations']) for report in (vector, reference)]
    margin = max(10 * max(abs(value - 1) for value in identity_controls), 3 * max(spans))
    target = math.floor(achieved * 10000) / 10000
    supported = target > control + margin
    return {'provisional_only': True, 'full_identity_still_required': True,
            'supported_for_final_baseline': supported,
            'target_speedup': target if supported else None,
            'best_vector_or_baseline_case_envelope': control,
            'worst_reference_case_envelope': achieved, 'required_margin': margin,
            'no_reward_rescoring': True, 'no_task_files_changed': True}


def controls(path):
    with zipfile.ZipFile(path) as archive:
        return [json.loads(archive.read(name))['stability_summary']['speedup']
                for name in sorted(archive.namelist()) if name.endswith('/details.json')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('vector', 'reference', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    vector = read_collection(args.vector)
    reference = read_collection(args.reference)
    result = propose(vector, reference, controls(args.vector) + controls(args.reference))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
