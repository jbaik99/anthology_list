"""Validate the approved baseline artifact only; never dispatch or rescore."""
import argparse, hashlib, importlib.util, json, math, statistics, sys, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
TASK=Path('/home/ubuntu/anthology/inference-optimization-1/tasks/hicache-page-writeback')
p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('--head',required=True);p.add_argument('--sha256');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
result={'source_head':a.head,'review_eligible':False,'kind':'starter identity baseline','reference_performance_measured':False}
try:
    manifest=json.loads((ROOT/'validation.json').read_text())
    for name,value in manifest['source_files'].items():
        if name.endswith('/task.toml'):continue
        file=TASK/Path(name).relative_to('tasks/hicache-page-writeback')
        if hashlib.sha256(file.read_bytes()).hexdigest()!=value:raise ValueError('Local frozen source changed: '+name)
    for name,value in json.loads((ROOT/'preservation.json').read_text()).items():
        if hashlib.sha256((TASK/name).read_bytes()).hexdigest()!=value:raise ValueError('Protected source changed: '+name)
    import tomli
    old=tomli.loads((ROOT/'FROZEN_TASK.toml').read_text());current=tomli.loads((TASK/'task.toml').read_text())
    for doc in (old,current):
        for key in ('baseline_validation','baseline_test'):doc.get('metadata',{}).pop(key,None)
    if current!=old:raise ValueError('Task metadata changed beyond baseline statistics')
    digest=hashlib.sha256(a.archive.read_bytes()).hexdigest()
    if a.sha256 and digest!=a.sha256:raise ValueError('Artifact digest differs from GitHub metadata')
    with zipfile.ZipFile(a.archive) as z:
        meta_names=[n for n in z.namelist() if n.endswith('/calibration.json')]
        if len(meta_names)!=1:raise ValueError('Expected exactly one calibration metadata record')
        metadata=json.loads(z.read(meta_names[0]))
        if metadata.get('head_sha')!=a.head:raise ValueError('Artifact belongs to another source HEAD')
        if metadata.get('task') not in ('hicache-page-writeback','tasks/hicache-page-writeback'):raise ValueError('Artifact belongs to another task')
        numeric=[];raw=[];issues=[]
        for name in sorted(n for n in z.namelist() if n.endswith('/details.json')):
            report=json.loads(z.read(name));last=report.get('cases',[])[-1:]
            entry={'path':name,'status':report.get('status'),'completed_cases':len(report.get('cases',[])),
                   'last_case':{k:last[0].get(k) for k in ('L','D','pages','mapping')} if last else None,
                   'error':report.get('error',report.get('reason')),
                   'failed_controls':[c for c in report.get('stability_controls',[]) if not c.get('summary',{}).get('passed',False)]}
            reward_path=name.removesuffix('details.json')+'reward.json'
            if reward_path not in z.namelist():
                entry['reward_missing']=True;raw.append(entry);issues.append('Missing reward: '+name);continue
            reward=json.loads(z.read(reward_path));entry['metrics']=reward;raw.append(entry)
            if type(reward.get('invalid')) is not int or reward['invalid']!=0:
                issues.append('Invalid baseline evaluation: '+name);continue
            bad=False
            for key in ('reward','speedup','latency_ms','payload_gbps'):
                if type(reward.get(key)) not in (int,float) or not math.isfinite(reward[key]):issues.append('Missing or nonfinite baseline metric: '+key);bad=True
            if bad:continue
            if not 0<=reward['reward']<=1:issues.append('Reward outside declared range');continue
            numeric.append({'path':name,'split':'test' if '/harbor-test-output/' in name else 'validation',**reward})
        result['raw_evaluations']=raw
        result['failure_diagnostics']={n:json.loads(z.read(n)) for n in z.namelist() if n.endswith(('/measurement_unstable.json','/environment_unsupported.json'))}
        if issues:raise ValueError('; '.join(issues))
    spec=importlib.util.spec_from_file_location('task192_official_evidence',TASK/'solution/qualification/official_evidence.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    collection=module.read_collection(a.archive)
    from timing_stats import protocol_receipt
    runtime=TASK/'environment/workspace/runtime'
    expected=protocol_receipt(runtime,json.loads((runtime/'settings.json').read_text()))['sha256']
    if collection['protocol_sha256']!=expected and sys.version_info<(3,12):
        # The hosted Ubuntu 24.04 image uses Python 3.12. Its AST serialization
        # adds empty type_params fields absent from this local Python 3.10.
        # Verify the exact same receipt under that encoding; never skip it.
        import ast
        original_parse=ast.parse
        def parse_python312(*args,**kwargs):
            tree=original_parse(*args,**kwargs)
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and 'type_params' not in node._fields:
                    node._fields=(*node._fields,'type_params');node.type_params=[]
            return tree
        ast.parse=parse_python312
        try:expected=protocol_receipt(runtime,json.loads((runtime/'settings.json').read_text()))['sha256']
        finally:ast.parse=original_parse
        result['protocol_verification']='Exact receipt match using the hosted Python 3.12 AST encoding; source and settings unchanged'
    if collection['protocol_sha256']!=expected:raise ValueError('Artifact uses another measurement protocol')
    if len(numeric)!=6 or any(sum(r['split']==s for r in numeric)!=3 for s in ('validation','test')):raise ValueError('Expected three validation/test pairs')
    case_deviation=max(abs(value-1) for row in collection['evaluations'] for value in row['per_case'].values())
    aggregate_deviation=max(abs(row['speedup']-1) for row in collection['evaluations'])
    result.update(artifact_sha256=digest,metadata_generated_at=metadata.get('generated_at'),valid_evaluations=6,metrics=numeric,collection=collection,max_case_identity_deviation=case_deviation,max_aggregate_identity_deviation=aggregate_deviation,identity_bounds_passed=case_deviation<=.01 and aggregate_deviation<=.003)
    result['reward_summary']={s:{'mean':statistics.mean(r['reward'] for r in numeric if r['split']==s),'sample_std':statistics.stdev(r['reward'] for r in numeric if r['split']==s)} for s in ('validation','test')}
    result['review_eligible']=result['identity_bounds_passed']
    if not result['review_eligible']:result['reason']='Identity exceeds the existing review bounds (1% per case, 0.3% aggregate)'
except Exception as exc:
    result['error']=type(exc).__name__+': '+str(exc)
def safe_json(value):
    if isinstance(value,float) and not math.isfinite(value):return str(value)
    if isinstance(value,dict):return {k:safe_json(v) for k,v in value.items()}
    if isinstance(value,list):return [safe_json(v) for v in value]
    return value
result=safe_json(result)
a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
print(json.dumps({key:value for key,value in result.items() if key not in ('collection','metrics','raw_evaluations','failure_diagnostics')},allow_nan=False))
sys.exit(0 if result['review_eligible'] else 1)
