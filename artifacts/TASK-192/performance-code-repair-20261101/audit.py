"""Verify and bind the performance code repair without git or GPU mutations."""
import collections,difflib,hashlib,json,re,subprocess
from pathlib import Path
OUT=Path(__file__).resolve().parent
REPO=Path('/home/ubuntu/anthology/inference-optimization-1')
PREFIX='tasks/hicache-page-writeback';TASK=REPO/PREFIX
EXPORT=Path('/tmp/task192-performance-code-static/hicache-page-writeback')
def git(*args):return subprocess.check_output(['git',*args],cwd=REPO)
def sha(data):return hashlib.sha256(data).hexdigest()
log=(OUT/'cpu-all.log').read_text();m=re.search(r'Ran (\d+) tests in ([\d.]+)s',log)
assert m and int(m[1])==171 and log.rstrip().endswith('OK')
static=json.loads((OUT/'static.json').read_text())
counts=dict(collections.Counter(x['status'] for x in static['results']))
assert counts=={'PASS':25,'WARNING':1},counts
assert not git('diff','--cached','--name-only')
assert not git('ls-files','--others','--exclude-standard','--',PREFIX)
protected=json.loads((OUT.parent/'major-final-repair-20261101/preservation.json').read_text())
for name,value in protected.items():assert sha((TASK/name).read_bytes())==value,name
(OUT/'preservation.json').write_text(json.dumps(protected,indent=2)+'\n')
paths=git('diff','--name-only','HEAD','--',PREFIX).decode().splitlines()
manifest={}
for name in paths:
 data=(REPO/name).read_bytes();manifest[name]=sha(data)
 assert data==(EXPORT/Path(name).relative_to(PREFIX)).read_bytes(),name
for name in ['tma_rows.cuh','plan.json','summary.md']:
 assert (TASK/'solution/reference'/name).read_bytes()==(OUT/'device/submission'/name).read_bytes(),name
proof=json.loads((OUT/'device/proof.json').read_text())
assert proof['source_sha256']==sha((TASK/'solution/reference/tma_rows.cuh').read_bytes())
assert proof['plan']==json.loads((TASK/'solution/reference/plan.json').read_text())
assert proof['plan']['rules']==[] and proof['plan']['default']['blocks']==256
ops=json.loads((OUT/'operation-counts.json').read_text());assert len(ops)==8
for row in ops:
 assert row['streaming'] and row['current_tile_bytes']==32768
 assert row['current_store_count']*row['current_tile_bytes']==row['payload_bytes']
 assert row['previous_store_count']*row['previous_tile_bytes']==row['payload_bytes']
 assert row['original_8KiB_store_count']==row['current_store_count']*4
assert sum(row['mapping_modes'] for row in ops)==24
subprocess.run(['git','diff','--check'],cwd=REPO,check=True)
subprocess.run(['git','diff','--check','96127bac465936c0f0f1f9153ba4ca0ef0e35cf3','--',PREFIX],cwd=REPO,check=True)
patch=git('diff','--binary','HEAD','--',PREFIX);(OUT/'proposed-repair.patch').write_bytes(patch)
subprocess.run(['git','apply','--reverse','--check',str(OUT/'proposed-repair.patch')],cwd=REPO,check=True)
performance=[];performance_files=[]
for old in sorted((OUT/'before').rglob('*')):
 if not old.is_file():continue
 name=old.relative_to(OUT/'before');new=TASK/name
 if old.read_bytes()==new.read_bytes():continue
 performance_files.append(str(name))
 performance.extend(difflib.unified_diff(old.read_text().splitlines(True),new.read_text().splitlines(True),fromfile=f'a/{PREFIX}/{name}',tofile=f'b/{PREFIX}/{name}'))
perf=''.join(performance).encode();(OUT/'performance-only.patch').write_bytes(perf)
subprocess.run(['git','apply','--reverse','--check',str(OUT/'performance-only.patch')],cwd=REPO,check=True)
result={'base_head':git('rev-parse','HEAD').decode().strip(),'changed_files':len(paths),'source_files':manifest,'patch_sha256':sha(patch),'performance_only_files':performance_files,'performance_only_patch_sha256':sha(perf),'cpu':{'passed':171,'seconds':float(m[2]),'log':'cpu-all.log'},'static':counts,'device':proof,'protected_files_identical':len(protected),'workloads':{'equal_weight':True,'performance_cases':24,'large_cases':15,'streaming_cases':24},'operation_counts':'operation-counts.json','report':'REPORT.ko.txt','whitespace':'passed for working diff and complete PR scope','source_snapshot_matches':True,'new_gpu_runs':0,'profile_switches':0,'committed_or_pushed':False,'pr_edited':False,'gpu_speedup_measured':False,'qa_passed':False}
(OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({key:result[key] for key in ['base_head','changed_files','patch_sha256','performance_only_files','cpu','static','protected_files_identical','workloads','new_gpu_runs','profile_switches','committed_or_pushed']},indent=2))
