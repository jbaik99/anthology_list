"""Bind the repaired local sources, report and validation without git mutations."""
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess
ROOT=Path(__file__).resolve().parent
REPO=Path('/home/ubuntu/anthology/inference-optimization-1')
TASK='tasks/hicache-page-writeback'
log=(ROOT/'cpu-final.log').read_text()
m=re.search(r'Ran (\d+) tests in ([\d.]+)s',log)
assert m and log.rstrip().endswith('OK'), 'Final CPU run has not passed'
assert int(m[1])==171
static=json.loads((ROOT/'static-final.json').read_text())
statuses=dict(collections.Counter(row['status'] for row in static['results']))
assert statuses=={'PASS':25,'WARNING':1},statuses
paths=subprocess.check_output(['git','diff','--name-only','--',TASK],cwd=REPO,text=True).splitlines()
assert not subprocess.check_output(['git','ls-files','--others','--exclude-standard','--',TASK],cwd=REPO,text=True)
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=REPO,text=True)
subprocess.run(['git','diff','--check'],cwd=REPO,check=True)
subprocess.run(['git','diff','--check','96127bac465936c0f0f1f9153ba4ca0ef0e35cf3','--',TASK],cwd=REPO,check=True)
patch=subprocess.check_output(['git','diff','--binary','HEAD','--',TASK],cwd=REPO)
(ROOT/'proposed-repair.patch').write_bytes(patch)
subprocess.run(['git','apply','--reverse','--check',str(ROOT/'proposed-repair.patch')],cwd=REPO,check=True)
files={name:hashlib.sha256((REPO/name).read_bytes()).hexdigest() for name in paths}
for name,digest in json.loads((ROOT/'preservation.json').read_text()).items():
 assert hashlib.sha256((REPO/TASK/name).read_bytes()).hexdigest()==digest,name
for name in ('tma_rows.cuh','plan.json'):
 assert (REPO/TASK/'solution/reference'/name).read_bytes()==(ROOT/'device/submission'/name).read_bytes(),name
# Exported static package contains exactly the final source bytes.
export=Path('/tmp/task192-major-static/hicache-page-writeback')
for name in paths:
 relative=Path(name).relative_to(TASK)
 assert (REPO/name).read_bytes()==(export/relative).read_bytes(),name
result={'base_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
 'source_files':files,'patch_sha256':hashlib.sha256(patch).hexdigest(),
 'cpu':{'passed':int(m[1]),'seconds':float(m[2]),'log':'cpu-final.log'},'static':statuses,
 'whitespace':'passed for local patch and full PR task against base',
 'device':json.loads((ROOT/'device/proof.json').read_text()),
 'engineering_target':{'previous':1.10,'proposed':1.05,'domain_informed_not_gpu_measured':True},
 'retrospective_diagnostic':'archived-order-diagnostic.json','report':'REPORT.ko.txt',
 'profile':'tma_rows','profile_changed':False,'new_gpu_runs':0,'extra_controls_added':False,
 'commit_or_push':False,'qa_approval':False,
 'performance_headroom_evidence':'No new GPU kernel-to-vector separation is established by these local checks.'}
(ROOT/'validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'files':len(files),'cpu':result['cpu'],'static':statuses,
                  'patch_sha256':result['patch_sha256'],'new_gpu_runs':0,'profile_changed':False},indent=2))
