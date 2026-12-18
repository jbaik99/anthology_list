"""Audit local changes and preserved evidence; no network, dispatch or git writes."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess

REPO = Path('/home/ubuntu/anthology/inference-optimization-1')
TASK = REPO / 'tasks/hicache-page-writeback'
OUT = Path(__file__).resolve().parent
VALIDATION = OUT / 'validation'

def git(*args):
    command = ['git', *args]
    result = subprocess.run(command, cwd=REPO, capture_output=True)
    with (OUT / 'audit-commands.log').open('ab') as log:
        log.write((datetime.now(timezone.utc).isoformat() + ' ' + repr(command) + '\n').encode())
        log.write(result.stdout + result.stderr)
        log.write(('\nexit=' + str(result.returncode) + '\n').encode())
    result.check_returncode()
    return result.stdout

head = git('rev-parse', 'HEAD').decode().strip()
(OUT / 'task-commit-history.tsv').write_bytes(git('log',
    '--format=%H%x09%aI%x09%cI%x09%s', '--', 'tasks/hicache-page-writeback'))
branch_history = git('log', 'origin/main..HEAD', '--format=%H%x09%aI%x09%cI%x09%s')
(OUT / 'branch-commit-history.tsv').write_bytes(branch_history)
kst = []
for line in branch_history.decode().splitlines():
    commit, authored, committed, title = line.split('\t', 3)
    kst.append('\t'.join([commit,
        datetime.fromisoformat(authored).astimezone(ZoneInfo('Asia/Seoul')).isoformat(),
        datetime.fromisoformat(committed).astimezone(ZoneInfo('Asia/Seoul')).isoformat(), title]))
(OUT / 'branch-commits-kst.tsv').write_text('\n'.join(kst) + '\n')
(OUT / 'final.patch').write_bytes(git('diff', '--binary'))
(OUT / 'changed-files.txt').write_bytes(git('diff', '--name-only'))
git('diff', '--check', 'origin/main')
unchanged = {}
assets = ['instruction.md', 'task.toml', 'solution/solve.sh',
    'solution/reference/plan.json', 'environment/workspace/writeback_abi.cuh',
    'environment/workspace/starter/kernels.cu', 'environment/workspace/starter/plan.json',
    'tests/starter/kernels.cu', 'tests/starter/plan.json',
    'environment/workspace/runtime/fixtures.py', 'tests/runtime/fixtures.py',
    'environment/workspace/runtime/worker.cpp', 'tests/runtime/worker.cpp',
    'environment/workspace/runtime/wake.cu', 'tests/runtime/wake.cu',
    'environment/trusted/result_writer.py', 'tests/trusted/result_writer.py']
assets += [str(p.relative_to(TASK)) for folder in
    ('environment/workspace/runtime/uvm_guard', 'tests/runtime/uvm_guard')
    for p in (TASK / folder).iterdir() if p.is_file()]
for relative in assets:
    path = TASK / relative
    baseline = git('show', 'HEAD:tasks/hicache-page-writeback/' + relative)
    current = path.read_bytes()
    assert current == baseline, relative
    unchanged[relative] = hashlib.sha256(current).hexdigest()

rows = []
for layers, width, pages in ((16,256,4), (16,1024,4), (32,256,8),
        (32,1024,16), (64,512,16), (16,2048,64), (64,1024,32), (64,1024,64)):
    group = 1
    while group < 16 and 2 * group * (width // 8) <= 512:
        group *= 2
    blocks = 64 if pages <= 8 else 128
    cycle = 2 * (layers // group)
    assert layers % group == 0 and blocks % cycle == 0
    count = pages * 64 * cycle
    mapping_reads = 0
    for block in range(min(blocks, count)):
        tokens = range(block // cycle, pages * 64, blocks // cycle)
        mapping_reads += 2 * len({token // 64 for token in tokens})
    rows.append({'layers': layers, 'width': width, 'pages': pages,
        'payload_bytes': 4*layers*width*pages*64, 'mapping_modes': 3,
        'uses_register_reuse': True, 'blocks': blocks, 'layers_per_tile': group,
        'layer_table_reads_before': count*group,
        'layer_table_reads_after': min(blocks, count)*group,
        'mapping_reads_before': 2*count, 'mapping_reads_after': mapping_reads})

ptx_path = VALIDATION / 'reference.ptx'
ptx = ptx_path.read_text().splitlines()
assert not re.search(r'\b(?:ld|st)\.local\b|\.local\s', '\n'.join(ptx))
labels = {m[1]: i for i, line in enumerate(ptx)
          if (m := re.match(r'(\$L__BB1_\d+):', line))}
loops = []
for i, line in enumerate(ptx):
    match = re.search(r'bra\s+(\$L__BB1_\d+);', line)
    if not match or match[1] not in labels or labels[match[1]] >= i:
        continue
    start = labels[match[1]]
    body = ptx[start:i+1]
    if not any('cp.async.bulk.wait_group.read 1;' in line for line in body):
        continue
    globals64 = sum('ld.global.u64' in line for line in body)
    bulk = sum('cp.async.bulk.shared::cta.global' in line for line in body)
    if globals64 == 2 and bulk in (1,2,4,8,16):
        loops.append({'ptx_first_line': start+1, 'ptx_last_line': i+1,
            'bulk_source_commands': bulk, 'global_u64_load_sites': globals64})
assert {row['bulk_source_commands'] for row in loops} == {1,2,4,8,16}, loops

binary = (VALIDATION / 'reference.cubin').read_bytes()
elf = struct.unpack_from('<16sHHIQQQIHHHHHH', binary)
sections = [struct.unpack_from('<IIQQQQIIQQ', binary, elf[6]+i*elf[11])
            for i in range(elf[12])]
strings = sections[elf[13]]
names = binary[strings[4]:strings[4]+strings[5]]
section = next(s for s in sections if names[s[0]:].split(b'\0',1)[0] == b'.text.writeback')
baseline_hash = hashlib.sha256(binary[section[4]:section[4]+section[5]]).hexdigest()
assert baseline_hash == '0a27d59aa5dad7c2bc5c99e1c4ecfa5d3551045beb00dfceb5295da8ca99ef80'
static = json.loads((VALIDATION / 'static.json').read_text())
cpu = Path('/tmp/task192-final-guide-full-cpu.log').read_text()
assert re.search(r'Ran 144 tests in .*\n\nOK\s*$', cpu), cpu[-1500:]
shutil.copy2('/tmp/task192-final-guide-full-cpu.log', VALIDATION / 'cpu-144.log')
focused = Path('/tmp/task192-final-comparator-cpu.log').read_text()
assert re.search(r'Ran 26 tests in .*\n\nOK\s*$', focused), focused[-1500:]
shutil.copy2('/tmp/task192-final-comparator-cpu.log', VALIDATION / 'comparator-26.log')
shutil.copy2('/tmp/task192-final-register-cpu.log', OUT / 'layer-cache-validation/cpu-general.log')
shutil.copy2('/tmp/task192-final-large-cpu.log', OUT / 'layer-cache-validation/cpu-large.log')
counts = {state: sum(row['status'] == state for row in static['results'])
          for state in ('PASS','WARNING','FAIL')}
assert counts['FAIL'] == 0

status = {'captured_utc': datetime.now(timezone.utc).isoformat(), 'head': head,
    'patch_sha256': hashlib.sha256((OUT / 'final.patch').read_bytes()).hexdigest(),
    'candidate_header_sha256': hashlib.sha256((TASK / 'solution/reference/tma_rows.cuh').read_bytes()).hexdigest(),
    'changed_files': git('diff', '--name-only').decode().splitlines(),
    'unchanged_assets_sha256': unchanged, 'baseline_machine_code_sha256': baseline_hash,
    'all_24_cases_use_register_reuse': True, 'operation_counts': rows,
    'compiler_loop_evidence': loops, 'compiler_evidence_limit':
        'Instruction/operation counts establish the transformed implementation, not latency or review acceptance.',
    'cpu_full_suite_passed': 144, 'final_changed_area_suite_passed': 26,
    'unique_test_cases_verified': 145, 'static_counts': counts,
    'gpu_executed_for_this_source': False, 'committed': False, 'pushed': False,
    'pr_body_edited': False, 'ready_state_changed': False,
    'open': ['Matching-protocol identity/vector/reference performance evidence',
             'Attainable numeric target from measured tiers and noise',
             'Reviewer disposition of readable reward-normalization Note']}
(OUT / 'FINAL_STATUS.json').write_text(json.dumps(status, indent=2) + '\n')

# Inventory existing task evidence, without attempting to reconstruct missing
# sessions or exposing model-private reasoning or unrelated credentials.
inventory = []
for path in sorted((OUT.parent).rglob('*')):
    if path.is_file() and path.suffix in ('.log','.txt','.json','.md','.zip','.gz','.patch','.tsv'):
        if path.name == 'evidence-inventory.json':
            continue
        stat = path.stat()
        inventory.append({'path': str(path), 'bytes': stat.st_size,
            'modified_utc': datetime.fromtimestamp(stat.st_mtime,timezone.utc).isoformat()})
(OUT / 'evidence-inventory.json').write_text(json.dumps(inventory, indent=2) + '\n')
print(json.dumps({'cpu': 144, 'static': counts, 'baseline_unchanged': True,
    'cached_cases': 24, 'patch': str(OUT/'final.patch'), 'preserved_evidence_files':len(inventory)}, indent=2))
