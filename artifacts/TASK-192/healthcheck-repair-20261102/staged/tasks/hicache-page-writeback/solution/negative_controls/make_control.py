"""Write one negative-control submission; does not build or execute it."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("control", choices=["no_copy", "already_there", "swapped_pages", "flipped_bit", "unselected_write", "scratch_overflow", "persistent_answer"])
parser.add_argument("destination", type=Path)
args = parser.parse_args()
args.destination.mkdir(parents=True, exist_ok=False)
source = Path(__file__).with_name("kernels.cu").read_text()
entry = args.control
execution = {"form": "direct", "entry": entry, "blocks": 128, "threads": 256}
if entry == "scratch_overflow":
    execution = {"form": "staged", "entry": "no_copy", "blocks": 128,
                 "threads": 256, "chunk_pages": 128, "slots": 2}
if entry == "persistent_answer":
    source += '\n__device__ unsigned short retained_answer[4096];\n'
    source += 'extern "C" __global__ void persistent_answer(WritebackArgs a) { if (threadIdx.x == 0) a.dst_k[0] = retained_answer[0]++; }\n'
(args.destination / "kernels.cu").write_text(source)
(args.destination / "plan.json").write_text(json.dumps({"version": 1, "default": execution, "rules": []}, indent=2) + "\n")
(args.destination / "summary.md").write_text(f"## Experiments\n\nNegative control: {args.control}.\n\n## Submitted solution\n\nDeliberately invalid; must fail validation.\n")
