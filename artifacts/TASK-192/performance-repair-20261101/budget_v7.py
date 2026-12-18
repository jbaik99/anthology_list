"""Diagnostic projection from measured old costs, with no parallel speed credit."""
import json
import statistics
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
old=json.loads((ROOT/'runtime-budget-projection.json').read_text())
records=[]
with zipfile.ZipFile(ROOT.parent/'reference-1ff00883-20261101/official-reference-results.zip') as archive:
    for previous in old['records']:
        report=json.loads(archive.read(previous['report']))
        measured=[c for c in report['cases'] if c['measured']]
        old_cost=new_cost=0.
        for case in measured:
            average=statistics.mean(sum(run['seconds']+run['prepare_seconds']+run['inspect_seconds']
                                        for run in pair['runs'].values()) for pair in case['pairs'])
            payload=case['L']*case['D']*case['pages']*256
            new_pairs=192 if payload <= 32<<20 else 12
            old_cost+=(len(case['pairs'])+2)*average
            new_cost+=(new_pairs+2)*average
        for control in report['stability_controls']:
            case=next(c for c in measured if (c['L'],c['D'],c['mapping']) ==
                      (control['L'],control['D'],'contiguous'))
            average=statistics.mean(sum(run['seconds']+run['prepare_seconds']+run['inspect_seconds']
                                        for run in pair['runs'].values()) for pair in case['pairs'])
            payload=case['L']*case['D']*control['pages']*256
            new_pairs=192 if payload <= 32<<20 else 12
            old_cost+=(len(control['pairs'])+2)*average
            new_cost+=(new_pairs+2)*average
        projected=previous['observed_verifier_seconds']*new_cost/old_cost
        records.append({'report':previous['report'],'observed_old_seconds':previous['observed_verifier_seconds'],
                        'modeled_old_checked_seconds':old_cost,'modeled_v7_checked_seconds':new_cost,
                        'ratio_scaled_verifier_seconds':projected,'headroom_to_7000_seconds':7000-projected})
result={'diagnostic_only':True,'no_gpu_execution':True,
        'method':'Scale measured full duration by checked-pair cost ratio using unchanged first+second preparation and inspection costs. The v7 pair stages CPU input once rather than twice, matching the old total copy count while giving both timed calls identical worker preparation. Estimate independent-control costs from the matching contiguous case. No parallel CPU speedup is assumed.',
        'limitations':['Projection is not hosted runtime evidence or a guarantee.',
                      'Changed poison generation and JSON report growth are not measured on the hosted CPU.',
                      'Original first-minus-second preparation gap includes oracle construction, so it cannot all be counted as an extra transport copy.'],
        'full_timeout_seconds':7000,'cases':24,'equal_weights':True,
        'pairs_through_32_MiB':192,'pairs_above_32_MiB':12,'records':records}
(ROOT/'runtime-budget-v7.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'projected_seconds':[round(r['ratio_scaled_verifier_seconds'],1) for r in records],
                  'gpu_execution':False,'parallel_speedup_assumed':False}))
