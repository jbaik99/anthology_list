## Experiments

Author H100 smoke probe only; this is not full validation, baseline calibration, or evidence for the performance target.

```json
{
  "kind": "hicache-author-smoke-probe",
  "status": "passed",
  "checks": [
    {
      "check": "direct",
      "layers": 16,
      "width": 256,
      "pages": 0,
      "mapping": "contiguous",
      "seed": 192000,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000196199,
          "copies": 0,
          "chunks": 0
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 7.4524e-05,
          "copies": 0,
          "chunks": 0
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "direct",
      "layers": 16,
      "width": 256,
      "pages": 1,
      "mapping": "boundary",
      "seed": 192001,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000384125,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.000149099,
          "copies": 0,
          "chunks": 1
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "direct",
      "layers": 16,
      "width": 256,
      "pages": 3,
      "mapping": "boundary",
      "seed": 192002,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000477252,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.00024301,
          "copies": 0,
          "chunks": 1
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "direct",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "seed": 192003,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000579275,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.000367391,
          "copies": 0,
          "chunks": 1
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "staged",
      "layers": 16,
      "width": 256,
      "pages": 3,
      "mapping": "boundary",
      "seed": 192000,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000448804,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.000261755,
          "copies": 4,
          "chunks": 1
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "staged",
      "layers": 32,
      "width": 1024,
      "pages": 17,
      "mapping": "permuted",
      "seed": 192001,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.005480246,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.003828866,
          "copies": 34,
          "chunks": 3
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "staged",
      "layers": 64,
      "width": 1024,
      "pages": 16,
      "mapping": "scattered",
      "seed": 192002,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.008412195,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "correct",
          "seconds": 0.006980169,
          "copies": 30,
          "chunks": 2
        }
      ],
      "outcome": "correct"
    },
    {
      "check": "no_copy",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "seed": 192000,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000524322,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "rejected_output",
          "reason": "Destination mismatch: K/V=0, page=5"
        }
      ],
      "outcome": "expected_rejection"
    },
    {
      "check": "already_there",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "seed": 192000,
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "runs": [
        {
          "module": 0,
          "outcome": "correct",
          "seconds": 0.000616755,
          "copies": 0,
          "chunks": 1
        },
        {
          "module": 1,
          "outcome": "rejected_output",
          "reason": "Destination mismatch: K/V=0, page=5"
        }
      ],
      "outcome": "expected_rejection"
    }
  ],
  "scope": "diagnostic subset only; no full-suite metric or target qualification",
  "machine": {
    "uid": 0,
    "platform": [
      "Linux",
      "5d9ed2af-cdfe-4d51-a7c3-37af589bb5fe",
      "6.8.0-117-generic",
      "#117-Ubuntu SMP PREEMPT_DYNAMIC Tue May  5 19:26:24 UTC 2026",
      "x86_64"
    ],
    "cpu_affinity": [
      0,
      1,
      2,
      3,
      4,
      5,
      6,
      7,
      8,
      9,
      10,
      11,
      12,
      13,
      14,
      15,
      16,
      17,
      18,
      19,
      20,
      21,
      22,
      23,
      24,
      25,
      26,
      27,
      28,
      29,
      30,
      31,
      32,
      33,
      34,
      35,
      36,
      37,
      38,
      39,
      40,
      41,
      42,
      43,
      44,
      45,
      46,
      47,
      48,
      49,
      50,
      51,
      52,
      53,
      54,
      55,
      56,
      57,
      58,
      59,
      60,
      61,
      62,
      63,
      64,
      65,
      66,
      67,
      68,
      69,
      70,
      71,
      72,
      73,
      74,
      75,
      76,
      77,
      78,
      79,
      80,
      81,
      82,
      83,
      84,
      85,
      86,
      87,
      88,
      89,
      90,
      91,
      92,
      93,
      94,
      95,
      96,
      97,
      98,
      99,
      100,
      101,
      102,
      103,
      104,
      105,
      106,
      107,
      108,
      109,
      110,
      111,
      112,
      113,
      114,
      115,
      116,
      117,
      118,
      119,
      120,
      121,
      122,
      123,
      124,
      125,
      126,
      127,
      128,
      129,
      130,
      131,
      132,
      133,
      134,
      135,
      136,
      137,
      138,
      139,
      140,
      141,
      142,
      143,
      144,
      145,
      146,
      147,
      148,
      149,
      150,
      151,
      152,
      153,
      154,
      155,
      156,
      157,
      158,
      159,
      160,
      161,
      162,
      163,
      164,
      165,
      166,
      167,
      168,
      169,
      170,
      171,
      172,
      173,
      174,
      175
    ],
    "memlock_limit": [
      8388608,
      8388608
    ],
    "placement": [
      "Cpus_allowed_list:\t0-175",
      "Mems_allowed_list:\t0-7"
    ],
    "gpu": {
      "returncode": 0,
      "output": "Tue Oct 27 16:47:15 2026       \n+-----------------------------------------------------------------------------------------+\n| NVIDIA-SMI 580.159.03             Driver Version: 580.159.03     CUDA Version: 13.0     |\n+-----------------------------------------+------------------------+----------------------+\n| GPU  Name                 Persistence-M | Bus-Id          Disp.A | Volatile Uncorr. ECC |\n| Fan  Temp   Perf          Pwr:Usage/Cap |           Memory-Usage | GPU-Util  Compute M. |\n|                                         |                        |               MIG M. |\n|=========================================+========================+======================|\n|   0  NVIDIA H100 80GB HBM3          On  |   00000000:13:00.0 Off |                    0 |\n| N/A   27C    P0             69W /  700W |       0MiB /  81559MiB |      0%      Default |\n|                                         |                        |             Disabled |\n+-----------------------------------------+------------------------+----------------------+\n\n+-----------------------------------------------------------------------------------------+\n| Processes:                                                                              |\n|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |\n|        ID   ID                                                               Usage      |\n|=========================================================================================|\n|  No running processes found                                                             |\n+-----------------------------------------------------------------------------------------+\n"
    },
    "topology": {
      "returncode": 0,
      "output": "\t\u001b[4mGPU0\tNIC0\tNIC1\tNIC2\tNIC3\tNIC4\tNIC5\tNIC6\tNIC7\tCPU Affinity\tNUMA Affinity\tGPU NUMA ID\u001b[0m\nGPU0\t X \tSYS\tSYS\tSYS\tSYS\tSYS\tSYS\tPIX\tPHB\t0-21\t0\t\tN/A\nNIC0\tSYS\t X \tPHB\tSYS\tSYS\tSYS\tSYS\tSYS\tSYS\t\t\t\t\nNIC1\tSYS\tPHB\t X \tSYS\tSYS\tSYS\tSYS\tSYS\tSYS\t\t\t\t\nNIC2\tSYS\tSYS\tSYS\t X \tPHB\tSYS\tSYS\tSYS\tSYS\t\t\t\t\nNIC3\tSYS\tSYS\tSYS\tPHB\t X \tSYS\tSYS\tSYS\tSYS\t\t\t\t\nNIC4\tSYS\tSYS\tSYS\tSYS\tSYS\t X \tPHB\tSYS\tSYS\t\t\t\t\nNIC5\tSYS\tSYS\tSYS\tSYS\tSYS\tPHB\t X \tSYS\tSYS\t\t\t\t\nNIC6\tPIX\tSYS\tSYS\tSYS\tSYS\tSYS\tSYS\t X \tPHB\t\t\t\t\nNIC7\tPHB\tSYS\tSYS\tSYS\tSYS\tSYS\tSYS\tPHB\t X \t\t\t\t\n\nLegend:\n\n  X    = Self\n  SYS  = Connection traversing PCIe as well as the SMP interconnect between NUMA nodes (e.g., QPI/UPI)\n  NODE = Connection traversing PCIe as well as the interconnect between PCIe Host Bridges within a NUMA node\n  PHB  = Connection traversing PCIe as well as a PCIe Host Bridge (typically the CPU)\n  PXB  = Connection traversing multiple PCIe bridges (without traversing the PCIe Host Bridge)\n  PIX  = Connection traversing at most a single PCIe bridge\n  NV#  = Connection traversing a bonded set of # NVLinks\n\nNIC Legend:\n\n  NIC0: mlx5_0\n  NIC1: mlx5_1\n  NIC2: mlx5_2\n  NIC3: mlx5_3\n  NIC4: mlx5_4\n  NIC5: mlx5_5\n  NIC6: mlx5_6\n  NIC7: mlx5_7\n\n"
    },
    "toolchain": {
      "returncode": 0,
      "output": "nvcc: NVIDIA (R) Cuda compiler driver\nCopyright (c) 2005-2025 NVIDIA Corporation\nBuilt on Fri_Feb_21_20:23:50_PST_2025\nCuda compilation tools, release 12.8, V12.8.93\nBuild cuda_12.8.r12.8/compiler.35583870_0\n"
    }
  },
  "stage": "complete",
  "logs_tail": {
    "baseline-compile.log": "",
    "negative_controls-compile.log": "",
    "staged-compile.log": "",
    "worker-16-256.log": "DEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\n",
    "worker-32-1024.log": "DEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\n",
    "worker-64-1024.log": "DEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\n"
  },
  "elapsed_seconds": 50.2141547575593
}
```

## Submitted solution

Unmodified direct starter. Probe diagnostics are recorded above.
