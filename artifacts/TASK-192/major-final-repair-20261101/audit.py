"""Bind the actual local patch to completed checks; no git or remote mutations."""
import ast, collections, hashlib, json, re, subprocess
from pathlib import Path
OUT=Path(__file__).resolve().parent
REPO=Path('/home/ubuntu/anthology/inference-optimization-1')
PREFIX='tasks/hicache-page-writeback'
TASK=REPO/PREFIX
EXPORT=Path('/tmp/task192-major-final-static/hicache-page-writeback')
def digest(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=REPO)
log=(OUT/'cpu-all.log').read_text()
match=re.search(r'Ran (\d+) tests in ([\d.]+)s',log)
assert match and log.rstrip().endswith('OK') and int(match[1])==171
static=json.loads((OUT/'static-final.json').read_text())
counts=dict(collections.Counter(row['status'] for row in static['results']))
assert counts=={'PASS':25,'WARNING':1},counts
assert not git('diff','--cached','--name-only')
assert not git('ls-files','--others','--exclude-standard','--',PREFIX)
subprocess.run(['git','diff','--check'],cwd=REPO,check=True)
subprocess.run(['git','diff','--check','96127bac465936c0f0f1f9153ba4ca0ef0e35cf3','--',PREFIX],cwd=REPO,check=True)
changed=git('diff','--name-only','HEAD','--',PREFIX).decode().splitlines()
manifest={}
for name in changed:
 data=(REPO/name).read_bytes(); manifest[name]=digest(data)
 assert data==(EXPORT/Path(name).relative_to(PREFIX)).read_bytes(),name
for name,sha in json.loads((OUT/'preservation.json').read_text()).items():
 assert digest((TASK/name).read_bytes())==sha,name
for name in ('tma_rows.cuh','plan.json','summary.md'):
 assert (TASK/'solution/reference'/name).read_bytes()==(OUT/'device/submission'/name).read_bytes(),name
for name in ('worker.cpp','timing_stats.py'):
 assert (TASK/'environment/workspace/runtime'/name).read_bytes()==(TASK/'tests/runtime'/name).read_bytes(),name
proof=json.loads((OUT/'device/proof.json').read_text())
ptxas=(OUT/'device/ptxas.log').read_text()
assert re.search(r'Used 96 registers, used 0 barriers, 49152 bytes smem',ptxas)
assert '0 bytes stack frame, 0 bytes spill stores, 0 bytes spill loads' in ptxas
assert not (OUT/'device/worker-build.log').read_text().strip()
proof['worker_source_sha256']=digest((TASK/'environment/workspace/runtime/worker.cpp').read_bytes())
assert proof['source_sha256']==digest((TASK/'solution/reference/tma_rows.cuh').read_bytes())
assert proof['plan']['rules']==[] and proof['plan']['default']['blocks']==128
(OUT/'device/proof.json').write_text(json.dumps(proof,indent=2)+'\n')
ops=json.loads((OUT/'operation-counts.json').read_text())
assert len(ops)==8 and sum(row['mapping_modes'] for row in ops)==24
assert sum(row['mapping_modes'] for row in ops if row['warp_input'])==21
assert sum(row['mapping_modes'] for row in ops if row['warp_input'] and row['pages']>8)==12
for row in ops:
 assert row['new_output_instructions']*row['output_tile_bytes']==row['source_and_destination_payload_bytes_each']
 assert row['old_8KiB_output_instructions']*8192==row['source_and_destination_payload_bytes_each']
 assert row['new_output_instructions']*(2 if row['warp_input'] else 1)==row['old_8KiB_output_instructions']
patch=git('diff','--binary','HEAD','--',PREFIX)
(OUT/'proposed-repair.patch').write_bytes(patch)
subprocess.run(['git','apply','--reverse','--check',str(OUT/'proposed-repair.patch')],cwd=REPO,check=True)
result={'base_head':git('rev-parse','HEAD').decode().strip(),'changed_files':len(changed),'source_files':manifest,'patch_sha256':digest(patch),'cpu':{'passed':int(match[1]),'seconds':float(match[2]),'log':'cpu-all.log'},'static':counts,'device':proof,'protected_files_identical':23,'original_suite':{'cases':24,'large_cases':15,'equal_weights':True},'operation_counts':'operation-counts.json','whitespace':'passed for local diff and entire PR task against base','source_snapshot_matches':True,'report':'REPORT.ko.txt','profile_changed':False,'new_gpu_runs':0,'committed_or_pushed':False,'pr_body_changed':False,'performance_headroom_measured':False,'qa_passed':False,'engineering_target':{'value':1.05,'gpu_measured':False,'calibrated':False}}
(OUT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({key:result[key] for key in ('base_head','changed_files','patch_sha256','cpu','static','protected_files_identical','original_suite','profile_changed','new_gpu_runs','committed_or_pushed')},indent=2))
