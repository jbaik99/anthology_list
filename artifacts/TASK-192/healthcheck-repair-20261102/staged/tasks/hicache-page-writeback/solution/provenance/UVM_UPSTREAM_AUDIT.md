# Upstream audit record (Anthology PR #165)

Preserved as attribution and source evidence, not a claim of TASK-192 hardware validation.
Original Git blob: `9e5b420dd11781819a912fac6b3587297dfabbe5`.

# Audited driver variants

The adapter list accepts exact loaded NVIDIA/UVM versions. It does not infer
compatibility from a major-version prefix. The version banner must name the
same exact version in its first version token and an audited module flavor.

## 580.126.16 source audit (2026-11-02)

The official Ubuntu 24.04 CUDA repository's `nvidia-kernel-source-580`
package, version `580.126.16-1ubuntu1`, is source-only audit material:
[NVIDIA proprietary source package](https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/nvidia-kernel-source-580_580.126.16-1ubuntu1_amd64.deb).
Its 83,076,322-byte payload has SHA-256
`488cee29d044db7363ef0e2fe16ad360351e9ccc0a050dbdd1b588e380165bc8`,
matching NVIDIA's repository package index. This is the `.deb` source package
hash, not a `.run` installer hash. No package was installed or downloaded code run.

The [official open source archive](https://download.nvidia.com/XFree86/NVIDIA-kernel-module-source/NVIDIA-kernel-module-source-580.126.16.tar.xz)
has SHA-256
`dee6a8e724bebe29b325f2e5b5b06940d5fa2ae3479bc6d312c549ad55af5f51`.
All 245 UVM files match the pinned [upstream source](https://github.com/NVIDIA/open-gpu-kernel-modules/tree/ea77b4f9169d7fc4ab26b03b143d57d9c6f213ea).
The proprietary tree also has 245 files: 233 match and 12 differ. The seven
access/ABI files `uvm_types.h`, `uvm_linux_ioctl.h`, `uvm_ioctl.h`, `uvm.c`,
`uvm_va_space.c`, `uvm_va_space_mm.c` and `uvm_hmm.h` match byte for byte.

`uvm_types.h:69-71` defines disable-HMM as 1 and the known mask as 3;
`uvm_linux_ioctl.h:32-38` retains initialize command `0x30000001` and its ABI.
`uvm.c:953` passes those flags into VA-space creation. The open source's
`uvm_hmm.c:162` requires that bit 1 is absent before enabling HMM; proprietary
`uvm_linux.h:90` sets `UVM_IS_CONFIG_HMM()` to 0. The guard still enforces bit 1,
rejects unknown flags and version/banner mismatches, and independently checks
ATS, per-FD receipts and actual process-local device access. Source comparison
does not attest the installed binary or constitute a successful GPU admission.

## 580.159.03 proprietary module

Source: [NVIDIA's 580.159.03 package](https://download.nvidia.com/XFree86/Linux-x86_64/580.159.03/NVIDIA-Linux-x86_64-580.159.03-no-compat32.run).
SHA-256: `91a8b1dab05282c9ca6458a362a31587f6902add5198a1ce006c4695b0c75a69`.
The package was hashed and its source extracted without running the installer.
The open-source counterpart is commit
`4dbb564094c7a73fe222b9b010d7782638643c65` in NVIDIA/open-gpu-kernel-modules.

The packaged proprietary and open UVM implementations have identical initializer
and pageable-query ABIs, flag definitions, VA-space creation and MM-association
code. The initialization mask is 3; the guard still enforces disable-HMM bit 1.
The proprietary build has additional compile-time restrictions:

- `kernel/nvidia-uvm/uvm_linux.h:90,98` defines HMM configuration and MMU-notifier
  support as zero. Its SHA-256 is
  `0fa76e81a455a68bdd365a31f68b271ced99013e0ea6b9a7ce04bf60163265fe`.
- `uvm_va_space_mm.c:167-179` consequently disables MM association.
- `uvm_va_space.c:2117-2146` refuses pageable access before ATS/HMM dispatch;
  `uvm.c:989-993` exposes that result through the per-VA-space query.
- `uvm_ats_sva.h` disables ATS SVA; its SHA-256 is
  `01a3e37e034dd96a7aa6d624a924bf54d79b78d2cb54f33da66674b438065d7b`.
  ATS-enabled GPU VA-space registration is refused by `uvm_va_space.c:1546`.
- The proprietary HMM implementation is absent; `uvm_hmm.h` supplies disabled
  stubs. The packaged build recipes do not override these restrictions.

Only this exact proprietary release is admitted. The receipt identifies its
module flavor and audited package SHA separately from the open-source commit.
Those fields identify the source audit; they do not attest the installed binary.
NVIDIA's [flavor documentation](https://download.nvidia.com/XFree86/Linux-x86_64/580.159.03/README/kernel_open.html)
explains the banner formats and the lack of HMM support in proprietary modules.

## 610.43.02 open module

The official tag resolves to
[`57130a2702d565be81200ea2e114abcb0455e8bb`](https://github.com/NVIDIA/open-gpu-kernel-modules/tree/57130a2702d565be81200ea2e114abcb0455e8bb).
Its access-disable path matches the existing 610.57.04 adapter at
`e4a5faa2567f28c8eabe0ebb6422b6d0abcf37eb`: enforce bit 4, allow only mask 7.
Bit 1 alone disables migrations, not access, and is insufficient.

The ABI, initializer, pageable-access assignment, HMM predicate and ATS gates
match. All 219 UVM source/header files were compared. Five differ; this is not a
claim that the complete drivers behave identically. The later release changes
GPU devmem/reuse checks, HMM tools writes, error reporting and a crypto test.
In particular, 610.43.02 lacks the later tools writable-VMA check. Its tools path
still enters `uvm_va_block_find_create` then `uvm_hmm_va_block_find_create`, which
rejects disabled HMM before lookup or creation. Enforced bit 4 makes that path
unreachable for fresh guarded VA spaces; no inherited NVIDIA handles are allowed.
GPU availability differences remain possible and must not be masked.

## Protection and qualification limits

Both variants retain exact NVIDIA/UVM version matching, stable module identity,
bootstrap before Python/CUDA, inherited-handle exclusion, MPS exclusion, seccomp
initializer mediation, unknown-flag refusal, false per-FD pageable queries,
post-context rechecks and the requirement that CUDA host-page-table attribute
100 is zero. Any failed check retires the executor.

The source audit and CPU checks establish compatibility of these specific
admission paths. They do not establish execution on either host or adversarial
memory protection on hardware. The loaded module's version, srcversion and build
note are recorded and checked for stability; they are not a cryptographic binding
to the published source. No kernels, numerical checks, timing or scoring changed.
