# NVIDIA driver source references

The adapter table records exact NVIDIA open-module source commits. The relevant
interfaces are `uvm_types.h`, `uvm_linux_ioctl.h`, `uvm_ioctl.h`, `uvm.c`,
`uvm_hmm.c` and `uvm_va_space.c` in NVIDIA/open-gpu-kernel-modules.

- 580/595 variants use access-disable flag 1 and known-flags mask 3.
- 610.43.02/610.57.04 use access-disable flag 4 and mask 7. Flag 1 alone only
  prevents migration and is insufficient to prevent pageable access.
- The 580.126.09 proprietary package SHA-256 is
  `4cac53e48f8adff661d47c8788ed24059a248c9fd8098ceafd088a498986ec26`;
  its open-module counterpart is `455d4b8b75f56d7483489c255705d064fdedf3c6`.
- The 580.159.03 proprietary package SHA-256 is
  `91a8b1dab05282c9ca6458a362a31587f6902add5198a1ce006c4695b0c75a69`;
  its open-module counterpart is `4dbb564094c7a73fe222b9b010d7782638643c65`.
- The 580.173.02 proprietary package SHA-256 is
  `8d8eb9001e05a9a8a663d3d5d304feb64ef2844ee185ccdfd952786820f46e1b`;
  its open-module counterpart is `6a96469ad3c952050f7e20e62e4d48f194e1f89d`.
- The 610.43.02 proprietary package SHA-256 is
  `4d53abaa1e0e1d502b40ecf145c831c331304adb9bdcb83293a0b393fb6d00d0`;
  its open-module counterpart is `57130a2702d565be81200ea2e114abcb0455e8bb`.
- The 580.126.16 proprietary source package SHA-256 is
  `488cee29d044db7363ef0e2fe16ad360351e9ccc0a050dbdd1b588e380165bc8`;
  its open-module counterpart is `ea77b4f9169d7fc4ab26b03b143d57d9c6f213ea`.
  Only these five proprietary releases are admitted.

Sources: [NVIDIA open modules](https://github.com/NVIDIA/open-gpu-kernel-modules)
and [580.159.03 package](https://download.nvidia.com/XFree86/Linux-x86_64/580.159.03/NVIDIA-Linux-x86_64-580.159.03-no-compat32.run).

Source identity does not attest the installed driver binary. Loaded version,
module flavor, srcversion and build-note checks are complemented by per-process
access checks. The OS, driver and compiler are trusted runtime components.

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

## 580.126.09 proprietary source audit (2026-10-31)

The official [NVIDIA package](https://download.nvidia.com/XFree86/Linux-x86_64/580.126.09/NVIDIA-Linux-x86_64-580.126.09.run)
has SHA-256 `4cac53e48f8adff661d47c8788ed24059a248c9fd8098ceafd088a498986ec26`,
matching its adjacent [checksum](https://download.nvidia.com/XFree86/Linux-x86_64/580.126.09/NVIDIA-Linux-x86_64-580.126.09.run.sha256sum).
Only the two UVM source trees were extracted with the native decompressor;
no installer or downloaded executable was run. Each tree has 245 regular files:
233 match between proprietary and bundled-open sources, and 12 differ. All 245
bundled-open files match NVIDIA's pinned [open source commit](https://github.com/NVIDIA/open-gpu-kernel-modules/tree/455d4b8b75f56d7483489c255705d064fdedf3c6).

The guard-relevant `uvm_types.h`, `uvm_linux_ioctl.h`, `uvm_ioctl.h`, `uvm.c`,
`uvm_va_space.c`, `uvm_va_space_mm.c` and `uvm_hmm.h` match byte for byte.
`uvm_types.h:69-71` defines HMM-disable as 1 and the valid mask as 3;
`uvm_linux_ioctl.h:32-38` preserves initialize command `0x30000001` and its
aligned flags/status ABI. `uvm.c:953` passes the flags into VA-space creation.
The open `uvm_hmm.c:162` requires that HMM-disable is absent before enabling HMM.
The proprietary source is stricter: `uvm_linux.h:90` defines
`UVM_IS_CONFIG_HMM()` as 0 and its `uvm_hmm.c` omits the open HMM implementation.

The adapter still ORs bit 1 into every allowed initializer. Exact version and
banner matching, unknown-flag rejection, per-FD receipts, independent ATS
rejection, syscall mediation and all device access probes remain mandatory.
This adds a source-audited adapter for the node rejected in collection
41164952768; it does not claim that node has subsequently passed GPU admission.

## 580.173.02 proprietary source audit (2026-10-30)

The official [NVIDIA package](https://download.nvidia.com/XFree86/Linux-x86_64/580.173.02/NVIDIA-Linux-x86_64-580.173.02.run)
has SHA-256 `8d8eb9001e05a9a8a663d3d5d304feb64ef2844ee185ccdfd952786820f46e1b`,
matching NVIDIA's adjacent [`.sha256sum`](https://download.nvidia.com/XFree86/Linux-x86_64/580.173.02/NVIDIA-Linux-x86_64-580.173.02.run.sha256sum) file. Only source files were extracted;
the installer was not run. The package's proprietary and open `nvidia-uvm`
trees each contain 245 regular files: 233 match byte for byte, and 12 differ.

The guard-relevant `uvm_types.h`, `uvm_linux_ioctl.h`, `uvm_ioctl.h`, `uvm.c`,
`uvm_va_space.c`, `uvm_va_space_mm.c` and `uvm_hmm.h` match byte for byte.
`uvm_types.h` defines HMM-disable as bit 1 and the valid initialization mask
as 3; `uvm.c` sends the initialize flags to `uvm_va_space_create` for that FD.
The open implementation's `uvm_hmm.c` checks the same disable bit before HMM
access is enabled. The proprietary implementation is stricter: its
`uvm_linux.h` defines `UVM_IS_CONFIG_HMM()` as 0, and its `uvm_hmm.c` omits the
open HMM implementation. The adapter still ORs bit 1 into each allowed
initializer and the guard still runs its process-local access probes.

The source tag is [580.173.02](https://github.com/NVIDIA/open-gpu-kernel-modules/tree/6a96469ad3c952050f7e20e62e4d48f194e1f89d).
Version mismatch, malformed module banners, unknown initialization flags and
failed device access probes continue to fail closed. This source audit does not
claim that the previously rejected hosted node has passed admission.

## 610.43.02 proprietary source audit (2026-10-29)

The official [NVIDIA package](https://download.nvidia.com/XFree86/Linux-x86_64/610.43.02/NVIDIA-Linux-x86_64-610.43.02-no-compat32.run)
was downloaded and its SHA-256 matched NVIDIA's adjacent `.sha256sum` file.
Only source files were extracted; no installer or downloaded binary was run.
All 221 regular files under `kernel/nvidia-uvm/` were compared with both
`kernel-open/nvidia-uvm/` in the same package and the pinned open-module commit.
208 files match byte for byte; 13 differ. The entire trees are not identical.

The guard-relevant ABI and access decisions match byte for byte:
`uvm_types.h`, `uvm_linux_ioctl.h`, `uvm_ioctl.h`, `uvm.c`, `uvm_va_space.c`,
`uvm_va_space_mm.c` and `uvm_hmm.h`. In the proprietary tree:

- `uvm_types.h:64-69` defines migration-disable as 1, access-disable as 4,
  and the valid initialization mask as 7. The adapter must still OR in 4.
- `uvm_linux_ioctl.h:32-38` defines initialize command `0x30000001`, an
  aligned 64-bit flags field and a 32-bit status field.
- `uvm_va_space.c:190-203` initializes access as false and returns before
  enabling it when access-disable is set; `:319-322` sets flags before that
  decision. `:1576-1583` rejects an ATS GPU VA space when access is disabled.
- `uvm_ioctl.h:429-435` defines pageable-access query 39 and its result layout;
  `uvm.c:989-995` returns the actual VA-space access state for that query.
- The relevant flavor difference is stricter: `uvm_linux.h:86` fixes
  `UVM_IS_CONFIG_HMM()` to 0. The matching `uvm_hmm.h:417-427` supplies false
  stubs, and the proprietary `uvm_hmm.c` omits the open HMM implementation.
  `uvm_ats_sva.h` also fixes SVA support to 0. These facts do not replace the
  independent ATS check or the actual per-worker device access probes.

No flag, syscall filtering, per-FD receipt, CUDA capability check or device
access probe is relaxed. Other proprietary versions, version mismatches and
malformed banners still fail closed. This is a source compatibility audit,
not a claim that the previously failing hosted node passed GPU admission.
