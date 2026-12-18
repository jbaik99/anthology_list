"""Local compilation/static checks only; never dispatch or modify git history."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO = Path('/home/ubuntu/anthology/inference-optimization-1')
TASK = REPO / 'tasks/hicache-page-writeback'
OUT = Path(os.environ.get('TASK192_CHECK_OUTPUT', str(Path(__file__).resolve().parent)))
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(TASK / 'solution/qualification'))
import fixed_profiles

with tempfile.TemporaryDirectory(prefix='task192-read-completion-') as tmp:
    root = Path(tmp)
    submission = root / 'submission'
    fixed_profiles.package(TASK / 'environment/workspace', submission,
                           TASK / 'solution', 'tma_rows')
    nvcc = '/tmp/hicache-build-tools/cuda-arm/bin/nvcc'
    ptx = OUT / 'reference.ptx'
    cubin = OUT / 'reference.cubin'
    build = subprocess.run([nvcc, '--ptx', '-arch=sm_90', '-std=c++17', '-O3',
        '-I', str(TASK / 'environment/workspace'), '-I', str(submission),
        str(submission / 'kernels.cu'), '-o', str(ptx)], capture_output=True, text=True)
    (OUT / 'nvcc.log').write_text(build.stdout + build.stderr)
    build.check_returncode()
    assembly = subprocess.run(['/tmp/hicache-build-tools/cuda-arm/bin/ptxas',
        '-arch=sm_90', '-v', str(ptx), '-o', str(cubin)], capture_output=True, text=True)
    (OUT / 'ptxas.log').write_text(assembly.stdout + assembly.stderr)
    assembly.check_returncode()
    code = ptx.read_text()
    assert 'cp.async.bulk.wait_group.read 1;' in code
    assert 'cp.async.bulk.wait_group 0;' in code
    assert 'cp.async.bulk.wait_group 1;' not in code
    (OUT / 'device-check.json').write_text(json.dumps({
        'head_before_repair': subprocess.check_output(['git', 'rev-parse', 'HEAD'],
            cwd=REPO, text=True).strip(),
        'source_sha256': hashlib.sha256((TASK / 'solution/reference/tma_rows.cuh').read_bytes()).hexdigest(),
        'ptx_sha256': hashlib.sha256(ptx.read_bytes()).hexdigest(),
        'cubin_sha256': hashlib.sha256(cubin.read_bytes()).hexdigest(),
        'read_completion_wait': True, 'full_completion_at_exit': True,
        'ptxas': assembly.stdout + assembly.stderr,
        'gpu_executed': False}, indent=2) + '\n')
    export = root / 'tracked'
    paths = subprocess.check_output(['git', 'ls-files', '-z',
        'tasks/hicache-page-writeback'], cwd=REPO).decode().split('\0')
    for relative in filter(None, paths):
        destination = export / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / relative, destination)
    check = subprocess.run([sys.executable, '-B', str(REPO / 'checks/static/run_checks.py'),
        str(export / 'tasks/hicache-page-writeback'), '--json', str(OUT / 'static.json'),
        '--markdown', str(OUT / 'static.md')], cwd=REPO, capture_output=True, text=True)
    (OUT / 'static.log').write_text(check.stdout + check.stderr)
    check.check_returncode()
    report = json.loads((OUT / 'static.json').read_text())
    print(json.dumps({'device_compile': 'passed', 'static_counts': {
        state: sum(r['status'] == state for r in report['results'])
        for state in ('PASS', 'WARNING', 'FAIL')}}, indent=2))
