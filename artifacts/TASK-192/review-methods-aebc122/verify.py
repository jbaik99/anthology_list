"""CPU-only reproducible checks. Does not execute CUDA or dispatch any job."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = Path('/home/ubuntu/anthology/inference-optimization-1/tasks/hicache-page-writeback')
ABI = TASK / 'environment/workspace'
CUDA = Path('/tmp/hicache-build-tools/cuda-arm/bin')
commands = [
    ['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Wno-unknown-pragmas',
     '-I', str(ABI), 'cpu_model.cpp', '-o', 'cpu_model'],
    ['./cpu_model'],
    [str(CUDA/'nvcc'), '-std=c++17', '-O3', '-arch=compute_90', '--ptx',
     '--relocatable-device-code=false', '-I', str(ABI), 'kernels.cu', '-o', 'methods.ptx'],
    [str(CUDA/'ptxas'), '-v', '-O3', '-arch=sm_90', 'methods.ptx', '-o', 'methods.cubin'],
    ['git', '-C', str(TASK.parents[1]), 'apply', '--check', str(HERE/'review-cleanup.patch')],
]
result = {'gpu_execution': False, 'performance_established': False, 'commands': []}
for command in commands:
    p = subprocess.run(command, cwd=HERE, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=300)
    result['commands'].append({'command':command,'exit_code':p.returncode,'output':p.stdout})
    if p.returncode:
        (HERE/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
        raise SystemExit(p.stdout)
ptx = (HERE/'methods.ptx').read_text()
assert not re.search(r'(?m)^\s*\.extern\s',ptx)
assert not re.search(r'(?m)^\s*(?:(?:\.visible|\.weak)\s+)?\.(?:global|const)\b',ptx)
result['ptx_admission'] = 'passes current production regex checks'
spec=importlib.util.spec_from_file_location('plan',ABI/'runtime/plan.py')
plan=importlib.util.module_from_spec(spec);spec.loader.exec_module(plan)
plans=json.loads((HERE/'candidate-plans.json').read_text())
for value in plans.values():plan.validate_plan(value)
result['plans_validated']=len(plans)
result['source_sha256']={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()
                         for name in ['direct_methods.cuh','kernels.cu','cpu_model.cpp','candidate-plans.json','review-cleanup.patch']}
(HERE/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
