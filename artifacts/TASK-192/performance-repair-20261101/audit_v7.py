"""Bind the local review patch to tested sources without staging or committing."""
from pathlib import Path
import collections
import difflib
import hashlib
import json
import re
import subprocess
ROOT=Path(__file__).resolve().parent
REPO=Path('/home/ubuntu/anthology/inference-optimization-1')
BASE='tasks/hicache-page-writeback/'
tracked=subprocess.check_output(['git','diff','--name-only','--',BASE],cwd=REPO,text=True).splitlines()
new=subprocess.check_output(['git','ls-files','--others','--exclude-standard','--',BASE],cwd=REPO,text=True).splitlines()
patch=[];files={}
for relative in sorted(set(tracked+new)):
    current=(REPO/relative).read_bytes()
    old=b'' if relative in new else subprocess.check_output(['git','show','HEAD:'+relative],cwd=REPO)
    patch.append('diff --git a/'+relative+' b/'+relative+'\n')
    if relative in new:patch.append('new file mode 100644\n')
    patch.extend(difflib.unified_diff(old.decode().splitlines(True),current.decode().splitlines(True),
                                    fromfile='/dev/null' if relative in new else 'a/'+relative,tofile='b/'+relative))
    files[relative]={'sha256':hashlib.sha256(current).hexdigest(),'new':relative in new}
path=ROOT/'local-ready-v7.patch';path.write_text(''.join(patch))
subprocess.run(['git','apply','--reverse','--check',str(path)],cwd=REPO,check=True)
subprocess.run(['git','diff','--check'],cwd=REPO,check=True)
for relative in new:
    check=subprocess.run(['git','diff','--no-index','--check','/dev/null',relative],cwd=REPO,capture_output=True,text=True)
    assert check.returncode in (0,1) and not check.stdout and not check.stderr,(relative,check.stdout,check.stderr)
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=REPO,text=True)
log=(ROOT/'cpu-v7.log').read_text()
count=re.search(r'Ran (\d+) tests in ([\d.]+)s',log)
assert count and log.rstrip().endswith('OK')
assert int(count[1])==168,count[1]
static=json.loads((ROOT/'static-v7.json').read_text())
statuses=dict(collections.Counter(row['status'] for row in static['results']))
assert statuses=={'PASS':25,'WARNING':1}
old=json.loads((ROOT/'local-ready.json').read_text())
for relative in ('environment/workspace/starter/kernels.cu','environment/workspace/starter/plan.json',
                 'environment/workspace/writeback_abi.cuh','environment/trusted/result_writer.py',
                 'tests/trusted/result_writer.py','solution/reference/plan.json','solution/reference/profile.json',
                 'instruction.md','environment/workspace/runtime/worker.cpp','tests/runtime/worker.cpp',
                 'environment/workspace/runtime/wake.cu','tests/runtime/wake.cu'):
    actual=(REPO/BASE/relative).read_bytes()
    expected=subprocess.check_output(['git','show','HEAD:'+BASE+relative],cwd=REPO)
    assert actual==expected,relative
assert (REPO/BASE/'solution/reference/tma_rows.cuh').read_bytes()==(ROOT/'device/submission/tma_rows.cuh').read_bytes()
manifest={**old,'scope':'local v7 working tree; not staged, committed, pushed or GPU-executed',
          'patch_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'files':files,
          'protocol':'trusted-identity-quantile-v7',
          'cpu':{'passed':int(count[1]),'seconds':float(count[2]),'log':'cpu-v7.log'},'static':statuses,
          'cpu_runtime_budget':{'limit_seconds':7000,'changed':False,'projection':'runtime-budget-v7.json',
                               'duplicate_input_copy_removed':True,'parallel_speedup_assumed':False,
                               'hosted_runtime_claim':False},
          'provisional_target_tool':'candidate_preflight.py',
          'final_identity_qualification_required':True}
(ROOT/'local-ready-v7.json').write_text(json.dumps(manifest,indent=2)+'\n')
trace=json.loads((ROOT/'review-traceability.json').read_text())
trace['local_patch']='local-ready-v7.patch';trace['local_validation']='local-ready-v7.json'
trace['findings'][0]['implemented']='Stage immutable CPU input and private oracle once before either call, then identical worker resets; balanced randomized four-pair blocks; 192 fully checked pairs through 32 MiB; joined CPU work on separate physical cores. Accepted independent neutral wake unchanged.'
trace['execution_constraints']['validation_budget']='7000 seconds unchanged. Duplicate input copy removed. Fixed-count projection is 5199--6600 seconds without any CPU parallel speedup credit; this is a diagnostic model, not hosted runtime evidence. All counts and checks remain unchanged.'
trace['execution_constraints']['baseline_order']='Collect comparable full vector/reference artifacts, use candidate_preflight.py for a provisional attained target from independent controls and case envelopes, then synchronize target and freeze all files before the final baseline. Full official_evidence.py comparison with all six final identity results remains mandatory before QA; provisional target selection cannot close either Major.'
(ROOT/'review-traceability-v7.json').write_text(json.dumps(trace,indent=2)+'\n')
print(json.dumps({'files':len(files),'cpu':manifest['cpu'],'static':statuses,'patch_sha256':manifest['patch_sha256']},indent=2))
