"""Check an official collection against the frozen source, without rescoring it."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import statistics
import sys
import zipfile

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / 'staged/tasks/hicache-page-writeback/tests/runtime'
sys.path.insert(0, str(RUNTIME))
from timing_stats import pair_count, summarize_pairs
from stability import summarize_identity, summarize_controls

spec = importlib.util.spec_from_file_location('archive_inspector', HERE.parent / 'checkin-repair-20261102/inspect-official-archive.py')
inspector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspector)


def close(a, b):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)


def same_summary(a, b):
    # Hosted x86 and local ARM libm can differ by one final float bit. This
    # tolerance checks arithmetic reproduction, not any admission threshold.
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_summary(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_summary(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return close(a, b)
    return a == b


def audit(archive):
    expected = json.loads((HERE / 'expected-run-fingerprints.json').read_text())
    report = inspector.inspect(archive, expected, 'baseline')
    with zipfile.ZipFile(archive) as source:
        for row in report['rows']:
            root_name = f"run-{row['trial']}/{row['split']}.json"
            root = json.loads(source.read(root_name)) if root_name in source.namelist() else {}
            expected_result = str(Path(row.get('source', '')).parent.parent / 'result.json')
            checks = row.setdefault('checks', {})
            checks['accepted_result_pointer'] = bool(root) and str(root.get('harbor_result', '')).endswith('/' + expected_result.split('/', 1)[-1])
            checks['accepted_result_head'] = root.get('head_sha') == expected['head']
            checks['accepted_result_speedup'] = close(root.get('metrics', {}).get('speedup'), row.get('result', {}).get('speedup'))
            if not row.get('source'):
                row['all_checks_pass'] = False
                continue
            data = json.loads(source.read(row['source']))
            reward_path = str(Path(row['source']).with_name('reward.json'))
            written_reward = json.loads(source.read(reward_path)) if reward_path in source.namelist() else {}
            row['reward'] = root.get('reward')
            checks['published_reward_matches_writer'] = close(row['reward'], written_reward.get('reward'))
            checks['reward_writer_invalid_zero'] = written_reward.get('invalid') == 0
            controls = data.get('stability_controls', [])
            reconstructed = []
            for control in controls:
                count = pair_count(data['settings'], 2 * control['L'] * control['D'] * control['pages'] * 64 * 2)
                if len(control.get('pairs', [])) != count:
                    continue
                summary = summarize_identity(control['pairs'], count)
                reconstructed.append(dict(control, summary=summary))
            checks['raw_controls_match'] = len(reconstructed) == 14 and all(
                same_summary(control['summary'], original['summary']) and control['summary']['passed']
                and len(original.get('warmup_pairs', [])) == 2
                for control, original in zip(reconstructed, controls))
            checks['raw_control_aggregate_matches'] = same_summary(summarize_controls(reconstructed), data.get('stability_summary'))
            raw_cases = data.get('cases', [])
            cases_match = len(raw_cases) == 28
            for case in raw_cases:
                if not case.get('measured'):
                    cases_match &= len(case.get('pairs', [])) == 1
                    continue
                count = pair_count(data['settings'], case['payload_bytes'], regression=case.get('role') == 'regression')
                cases_match &= len(case.get('pairs', [])) == count and len(case.get('warmup_pairs', [])) == 2
                if len(case.get('pairs', [])) == count:
                    summary = summarize_pairs(case['pairs'])
                    cases_match &= close(summary['speedup'], case.get('speedup'))
                    cases_match &= close(summary['latency_seconds']['1'], case.get('candidate_seconds'))
            checks['all_raw_case_summaries_match'] = bool(cases_match)
            checks['fresh_link_observation'] = all(
                json.loads(line.split(' ', 1)[1]).get('pcie_link_observation') == 'after_trusted_d2h_warmup'
                for receipt in data.get('memory_admission', []) for line in receipt.get('guard_log', '').splitlines()
                if line.startswith('PLACEMENT '))
            row['all_checks_pass'] = all(checks.values())
        report['all_six_normal'] = len(report['rows']) == 6 and all(r['all_checks_pass'] for r in report['rows'])
        report['normal_count'] = sum(r['all_checks_pass'] for r in report['rows'])
        rewards = [r['reward'] for r in report['rows'] if r['all_checks_pass']]
        report['reward_mean_of_valid_only'] = statistics.mean(rewards) if rewards else None
        report['reward_population_std_of_valid_only'] = statistics.pstdev(rewards) if rewards else None
        report['reward_statistics_by_environment'] = {}
        for split in ('validation', 'test'):
            values = [r['reward'] for r in report['rows'] if r['split'] == split and r['all_checks_pass']]
            report['reward_statistics_by_environment'][split] = {
                'normal_count': len(values), 'required_count': 3,
                'mean_of_valid_only': statistics.mean(values) if values else None,
                'population_std_of_valid_only': statistics.pstdev(values) if values else None,
            }
        report['missing_outcomes_are_not_zero'] = True
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.archive)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ('normal_count', 'all_six_normal', 'reward_mean_of_valid_only', 'reward_population_std_of_valid_only')}))
