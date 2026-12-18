"""Read official source archives without installing or executing their contents."""
from pathlib import Path
import gzip
import hashlib
import json
import subprocess
import tarfile

OUT = Path(__file__).resolve().parent / "driver-58012616"
OUT.mkdir(parents=True, exist_ok=True)
PACKAGE = Path("/tmp/TASK192-proprietary-source-580.126.16.deb")
EXPECTED = "488cee29d044db7363ef0e2fe16ad360351e9ccc0a050dbdd1b588e380165bc8"
COMMIT = "ea77b4f9169d7fc4ab26b03b143d57d9c6f213ea"
assert hashlib.sha256(PACKAGE.read_bytes()).hexdigest() == EXPECTED
records = gzip.decompress(Path("/tmp/task192-nvidia-Packages.gz").read_bytes()).decode().split("\n\n")
record = next(x for x in records if "\nPackage: nvidia-kernel-source-580\n" in "\n" + x + "\n"
              and "Version: 580.126.16-1ubuntu1\n" in x)
assert "SHA256: " + EXPECTED in record

trees = {}
def collect(archive, prefix, name):
    files = {}
    for entry in archive:
        path = entry.name.removeprefix("./")
        if not entry.isfile() or not path.startswith(prefix):
            continue
        relative = path[len(prefix):]
        assert relative and ".." not in Path(relative).parts
        data = archive.extractfile(entry).read()
        files[relative] = hashlib.sha256(data).hexdigest()
        dest = OUT / name / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    assert files
    trees[name] = files

process = subprocess.Popen(["ar", "p", str(PACKAGE), "data.tar.xz"], stdout=subprocess.PIPE)
with tarfile.open(fileobj=process.stdout, mode="r|xz") as archive:
    collect(archive, "usr/src/nvidia-580.126.16/nvidia-uvm/", "proprietary")
assert process.wait() == 0
with tarfile.open("/tmp/TASK192-source-580.126.16.tar.xz") as archive:
    collect(archive, "NVIDIA-kernel-module-source-580.126.16/kernel-open/nvidia-uvm/", "vendor_open")
with tarfile.open("/tmp/task192-open-58012616.tar.gz") as archive:
    collect(archive, f"open-gpu-kernel-modules-{COMMIT}/kernel-open/nvidia-uvm/", "upstream_open")
assert trees["vendor_open"] == trees["upstream_open"]
critical = ["uvm_types.h", "uvm_linux_ioctl.h", "uvm_ioctl.h", "uvm.c", "uvm_va_space.c",
            "uvm_va_space_mm.c", "uvm_hmm.h"]
for name in critical:
    assert trees["proprietary"][name] == trees["upstream_open"][name], name
differences = sorted(name for name in trees["proprietary"].keys() & trees["upstream_open"].keys()
                     if trees["proprietary"][name] != trees["upstream_open"][name])
result = {"package_url": "https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/nvidia-kernel-source-580_580.126.16-1ubuntu1_amd64.deb",
          "package_sha256": EXPECTED, "package_metadata": record,
          "open_commit": COMMIT, "file_counts": {name: len(files) for name, files in trees.items()},
          "guard_files_identical": critical, "different_proprietary_files": differences,
          "file_sha256": trees, "installer_executed": False, "gpu_executed": False}
(OUT / "audit.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({k: v for k, v in result.items() if k not in ("file_sha256", "package_metadata")}, indent=2))
