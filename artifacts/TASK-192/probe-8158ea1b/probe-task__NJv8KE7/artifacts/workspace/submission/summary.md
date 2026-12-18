## Experiments

Author timing diagnostic on two geometries only. Warm-ups are checked but excluded from measured summaries. This does not establish the full-suite target or remaining optimization headroom.

```json
{
  "kind": "hicache-timing-diagnostic",
  "status": "failed",
  "experiments": [
    {
      "profile": "identity_current_protocol",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "warmup_pairs": [],
      "measured_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000586676,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000333072,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.761408944612576,
          "seed": 192100
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000364911,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000343725,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9419420077772389,
          "seed": 192101
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000340224,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.00033913,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0032259015716687,
          "seed": 192102
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000344405,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000333982,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9697362117274719,
          "seed": 192103
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.00034289,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000354963,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9659880043835554,
          "seed": 192104
        }
      ],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "summary": {
        "paired_ratio_median": 0.9697362117274719,
        "ratio_min": 0.9419420077772389,
        "ratio_max": 1.761408944612576,
        "baseline_median_ms": 0.34289,
        "candidate_median_ms": 0.344405,
        "baseline_first_ratio_median": 1.0032259015716687,
        "candidate_first_ratio_median": 0.9558391097523554
      }
    },
    {
      "profile": "identity_warmed",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "warmup_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000519691,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000344673,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.5077798377012415,
          "seed": 192200
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000353573,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000349467,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9883871223198605,
          "seed": 192201
        }
      ],
      "measured_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000351188,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000361657,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9710526825140949,
          "seed": 192100
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000346103,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000367744,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0625276290584016,
          "seed": 192101
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000344071,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000356199,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9659516169332311,
          "seed": 192102
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000346955,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000354939,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0230116297502558,
          "seed": 192103
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000344266,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000366466,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9394213924347687,
          "seed": 192104
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000334258,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000336297,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0061000783825669,
          "seed": 192105
        }
      ],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "summary": {
        "paired_ratio_median": 0.988576380448331,
        "ratio_min": 0.9394213924347687,
        "ratio_max": 1.0625276290584016,
        "baseline_median_ms": 0.347727,
        "candidate_median_ms": 0.351577,
        "baseline_first_ratio_median": 0.9659516169332311,
        "candidate_first_ratio_median": 1.0230116297502558
      }
    },
    {
      "profile": "staged_warmed",
      "layers": 16,
      "width": 256,
      "pages": 4,
      "mapping": "scattered",
      "warmup_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000461377,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000286867,
              "copies": 8,
              "chunks": 1
            }
          },
          "ratio": 1.6083306898318734,
          "seed": 192200
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000257108,
              "copies": 8,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000241889,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9408069760567543,
          "seed": 192201
        }
      ],
      "measured_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.00027807,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000257799,
              "copies": 8,
              "chunks": 1
            }
          },
          "ratio": 1.0786310264973875,
          "seed": 192100
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.0002605,
              "copies": 8,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000247064,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9484222648752401,
          "seed": 192101
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000257625,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000268903,
              "copies": 6,
              "chunks": 1
            }
          },
          "ratio": 0.9580592258174879,
          "seed": 192102
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000265388,
              "copies": 8,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000258424,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9737591752453013,
          "seed": 192103
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.000244847,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.000282908,
              "copies": 8,
              "chunks": 1
            }
          },
          "ratio": 0.865465098194466,
          "seed": 192104
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.000273467,
              "copies": 8,
              "chunks": 1
            },
            "0": {
              "seconds": 0.000252846,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9245941923522765,
          "seed": 192105
        }
      ],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "summary": {
        "paired_ratio_median": 0.953240745346364,
        "ratio_min": 0.865465098194466,
        "ratio_max": 1.0786310264973875,
        "baseline_median_ms": 0.2552355,
        "candidate_median_ms": 0.2671455,
        "baseline_first_ratio_median": 0.9580592258174879,
        "candidate_first_ratio_median": 0.9484222648752401
      }
    },
    {
      "profile": "identity_current_protocol",
      "layers": 64,
      "width": 1024,
      "pages": 64,
      "mapping": "scattered",
      "warmup_pairs": [],
      "measured_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.031277944,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.02898389,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0791492791340294,
          "seed": 193100
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.028935036,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.029405022,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0162427999052774,
          "seed": 193101
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.028612805,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.029556296,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9680781719062498,
          "seed": 193102
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.028667366,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.028738421,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0024786023243293,
          "seed": 193103
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.028841953,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.028823358,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0006451364896485,
          "seed": 193104
        }
      ],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "summary": {
        "paired_ratio_median": 1.0024786023243293,
        "ratio_min": 0.9680781719062498,
        "ratio_max": 1.0791492791340294,
        "baseline_median_ms": 28.841953,
        "candidate_median_ms": 28.935036,
        "baseline_first_ratio_median": 1.0006451364896485,
        "candidate_first_ratio_median": 1.0093607011148034
      }
    },
    {
      "profile": "identity_warmed",
      "layers": 64,
      "width": 1024,
      "pages": 64,
      "mapping": "scattered",
      "warmup_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.034489464,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.033600736,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0264496587217613,
          "seed": 193200
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.033884695,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.033994973,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0032545076766959,
          "seed": 193201
        }
      ],
      "measured_pairs": [
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.033354485,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.033426155,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9978558706497952,
          "seed": 193100
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.033772595,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.033573926,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9941174493698217,
          "seed": 193101
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.033084713,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.033249068,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9950568539244469,
          "seed": 193102
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.033326479,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.033341596,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0004536032744413,
          "seed": 193103
        },
        {
          "order": [
            0,
            1
          ],
          "runs": {
            "0": {
              "seconds": 0.033125633,
              "copies": 0,
              "chunks": 1
            },
            "1": {
              "seconds": 0.033142924,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 0.9994782898455189,
          "seed": 193104
        },
        {
          "order": [
            1,
            0
          ],
          "runs": {
            "1": {
              "seconds": 0.033774892,
              "copies": 0,
              "chunks": 1
            },
            "0": {
              "seconds": 0.033862984,
              "copies": 0,
              "chunks": 1
            }
          },
          "ratio": 1.0026082096724394,
          "seed": 193105
        }
      ],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3",
      "summary": {
        "paired_ratio_median": 0.998667080247657,
        "ratio_min": 0.9941174493698217,
        "ratio_max": 1.0026082096724394,
        "baseline_median_ms": 33.3480405,
        "candidate_median_ms": 33.376317,
        "baseline_first_ratio_median": 0.9978558706497952,
        "candidate_first_ratio_median": 1.0004536032744413
      }
    },
    {
      "profile": "staged_warmed",
      "layers": 64,
      "width": 1024,
      "pages": 64,
      "mapping": "scattered",
      "warmup_pairs": [],
      "measured_pairs": [],
      "device": "READY 0 0 NVIDIA H100 80GB HBM3"
    }
  ],
  "scope": "two geometries; no formal score, no target or headroom qualification",
  "profiles": [
    {
      "name": "identity_current_protocol",
      "warmup_pairs": 0,
      "measured_pairs": 5
    },
    {
      "name": "identity_warmed",
      "warmup_pairs": 2,
      "measured_pairs": 6
    },
    {
      "name": "staged_warmed",
      "warmup_pairs": 2,
      "measured_pairs": 6
    }
  ],
  "machine_start": {
    "uid": 0,
    "platform": [
      "Linux",
      "148a6ef8-81f9-4a9e-8f98-f9faae30f269",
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
      "output": "Tue Oct 27 16:59:39 2026       \n+-----------------------------------------------------------------------------------------+\n| NVIDIA-SMI 580.159.03             Driver Version: 580.159.03     CUDA Version: 13.0     |\n+-----------------------------------------+------------------------+----------------------+\n| GPU  Name                 Persistence-M | Bus-Id          Disp.A | Volatile Uncorr. ECC |\n| Fan  Temp   Perf          Pwr:Usage/Cap |           Memory-Usage | GPU-Util  Compute M. |\n|                                         |                        |               MIG M. |\n|=========================================+========================+======================|\n|   0  NVIDIA H100 80GB HBM3          On  |   00000000:13:00.0 Off |                    0 |\n| N/A   27C    P0             69W /  700W |       0MiB /  81559MiB |      0%      Default |\n|                                         |                        |             Disabled |\n+-----------------------------------------+------------------------+----------------------+\n\n+-----------------------------------------------------------------------------------------+\n| Processes:                                                                              |\n|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |\n|        ID   ID                                                               Usage      |\n|=========================================================================================|\n|  No running processes found                                                             |\n+-----------------------------------------------------------------------------------------+\n"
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
  "stage": "L64_staged_warmed_warmup_pairs_1",
  "logs_tail": {
    "baseline-compile.log": "",
    "staged-compile.log": "",
    "worker-16-256.log": "DEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\n",
    "worker-64-1024.log": "DEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\nDEVICE name=NVIDIA H100 80GB HBM3 pci=0000:13:00.0 driver=13000 memory_bytes=85017493504 pageable_access=0 host_page_tables=0 mapped_host=1 uid=2000\n"
  },
  "gpu_end": {
    "returncode": 0,
    "output": "Tue Oct 27 17:11:57 2026       \n+-----------------------------------------------------------------------------------------+\n| NVIDIA-SMI 580.159.03             Driver Version: 580.159.03     CUDA Version: 13.0     |\n+-----------------------------------------+------------------------+----------------------+\n| GPU  Name                 Persistence-M | Bus-Id          Disp.A | Volatile Uncorr. ECC |\n| Fan  Temp   Perf          Pwr:Usage/Cap |           Memory-Usage | GPU-Util  Compute M. |\n|                                         |                        |               MIG M. |\n|=========================================+========================+======================|\n|   0  NVIDIA H100 80GB HBM3          On  |   00000000:13:00.0 Off |                    0 |\n| N/A   29C    P0            118W /  700W |       0MiB /  81559MiB |      0%      Default |\n|                                         |                        |             Disabled |\n+-----------------------------------------+------------------------+----------------------+\n\n+-----------------------------------------------------------------------------------------+\n| Processes:                                                                              |\n|  GPU   GI   CI              PID   Type   Process name                        GPU Memory |\n|        ID   ID                                                               Usage      |\n|=========================================================================================|\n|  No running processes found                                                             |\n+-----------------------------------------------------------------------------------------+\n"
  },
  "error": "EnvironmentFailure: Full validation deadline exceeded",
  "elapsed_seconds": 738.4761500693858
}
```

## Submitted solution

Unmodified direct starter. The staged comparator is tested only inside the author probe.
