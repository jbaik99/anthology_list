## Experiments

```json
{
  "status": "target_not_established",
  "full_suite_qualified": false,
  "elapsed_seconds": 2230.1358728129417,
  "selected_profiles": {
    "simple": "baseline",
    "optimized": "baseline"
  },
  "assessment": {
    "identity": {
      "geomean": 1.0047109576082045,
      "worst_case": 0.9855914199170728,
      "regressions_over_2pct": [],
      "per_case": {
        "16/256/4/contiguous": {
          "speedup": 0.9888720886181868,
          "order_medians": {
            "0": 0.977694195336495,
            "1": 1.0126746747873627
          },
          "baseline_ms": 0.11752800000000001,
          "candidate_ms": 0.118718
        },
        "16/256/4/permuted": {
          "speedup": 1.0591292216243904,
          "order_medians": {
            "0": 1.0591292216243904,
            "1": 1.0583849620738057
          },
          "baseline_ms": 0.12420500000000001,
          "candidate_ms": 0.11452599999999999
        },
        "16/256/4/scattered": {
          "speedup": 1.0206899641269032,
          "order_medians": {
            "0": 1.0693176244589524,
            "1": 0.9837492611100072
          },
          "baseline_ms": 0.11806950000000001,
          "candidate_ms": 0.116926
        },
        "16/1024/4/contiguous": {
          "speedup": 1.0145523711163527,
          "order_medians": {
            "0": 1.0473846247684664,
            "1": 1.0133438344664505
          },
          "baseline_ms": 0.362349,
          "candidate_ms": 0.35582050000000004
        },
        "16/1024/4/permuted": {
          "speedup": 1.0088743452824425,
          "order_medians": {
            "0": 1.0197999152051889,
            "1": 1.0088743452824425
          },
          "baseline_ms": 0.362774,
          "candidate_ms": 0.35746249999999996
        },
        "16/1024/4/scattered": {
          "speedup": 0.9855914199170728,
          "order_medians": {
            "0": 0.9883260134026506,
            "1": 0.9767669171013804
          },
          "baseline_ms": 0.35535449999999996,
          "candidate_ms": 0.362822
        },
        "32/256/8/contiguous": {
          "speedup": 1.0328596770676817,
          "order_medians": {
            "0": 1.0022932889071217,
            "1": 1.0458151782770537
          },
          "baseline_ms": 0.388992,
          "candidate_ms": 0.376749
        },
        "32/256/8/permuted": {
          "speedup": 1.0033637143843206,
          "order_medians": {
            "0": 0.9946949232527534,
            "1": 1.02060204339355
          },
          "baseline_ms": 0.37458749999999996,
          "candidate_ms": 0.373112
        },
        "32/256/8/scattered": {
          "speedup": 0.996110079665607,
          "order_medians": {
            "0": 0.996110079665607,
            "1": 0.9885838794657338
          },
          "baseline_ms": 0.374376,
          "candidate_ms": 0.37243650000000006
        },
        "32/1024/16/contiguous": {
          "speedup": 1.0027464530475498,
          "order_medians": {
            "0": 1.0008135962172222,
            "1": 1.0043928624930296
          },
          "baseline_ms": 2.6279155000000003,
          "candidate_ms": 2.6215565
        },
        "32/1024/16/permuted": {
          "speedup": 1.000067639996368,
          "order_medians": {
            "0": 1.000597635212404,
            "1": 1.000067639996368
          },
          "baseline_ms": 2.621111,
          "candidate_ms": 2.6207505
        },
        "32/1024/16/scattered": {
          "speedup": 0.9980981907730505,
          "order_medians": {
            "0": 1.000842377016482,
            "1": 0.996853945124244
          },
          "baseline_ms": 2.621486,
          "candidate_ms": 2.6265015
        },
        "64/512/16/contiguous": {
          "speedup": 1.0009011069861162,
          "order_medians": {
            "0": 1.006695368156298,
            "1": 1.0002630124136362
          },
          "baseline_ms": 2.6520235,
          "candidate_ms": 2.6380765000000004
        },
        "64/512/16/permuted": {
          "speedup": 1.0057752382997824,
          "order_medians": {
            "0": 1.0056972069530339,
            "1": 1.0071903173148669
          },
          "baseline_ms": 2.642935,
          "candidate_ms": 2.6244680000000002
        },
        "64/512/16/scattered": {
          "speedup": 1.0030187052691086,
          "order_medians": {
            "0": 0.989840805884902,
            "1": 1.0133822962825674
          },
          "baseline_ms": 2.6413445,
          "candidate_ms": 2.6299165
        },
        "16/2048/64/contiguous": {
          "speedup": 0.9967790479392239,
          "order_medians": {
            "0": 1.0005030800609023,
            "1": 0.9967790479392239
          },
          "baseline_ms": 10.366503999999999,
          "candidate_ms": 10.3844765
        },
        "16/2048/64/permuted": {
          "speedup": 0.996082157221492,
          "order_medians": {
            "0": 1.0003681753169764,
            "1": 0.9923724309471071
          },
          "baseline_ms": 10.357959,
          "candidate_ms": 10.383980000000001
        },
        "16/2048/64/scattered": {
          "speedup": 1.0055023469915125,
          "order_medians": {
            "0": 1.0055023469915125,
            "1": 1.0061467756155187
          },
          "baseline_ms": 10.392634,
          "candidate_ms": 10.312508
        },
        "64/1024/32/contiguous": {
          "speedup": 0.9994754555047817,
          "order_medians": {
            "0": 0.9994754555047817,
            "1": 0.9976371435472697
          },
          "baseline_ms": 10.3367995,
          "candidate_ms": 10.355973
        },
        "64/1024/32/permuted": {
          "speedup": 0.9952565213444546,
          "order_medians": {
            "0": 0.9955796061969013,
            "1": 0.9952565213444546
          },
          "baseline_ms": 10.313638,
          "candidate_ms": 10.359407500000001
        },
        "64/1024/32/scattered": {
          "speedup": 1.0022016844751995,
          "order_medians": {
            "0": 1.003766214771538,
            "1": 0.9961934472192213
          },
          "baseline_ms": 10.339668999999999,
          "candidate_ms": 10.332921
        },
        "64/1024/64/contiguous": {
          "speedup": 1.0005307050900367,
          "order_medians": {
            "0": 1.0027527455774785,
            "1": 0.9995039706558688
          },
          "baseline_ms": 20.623375,
          "candidate_ms": 20.601761
        },
        "64/1024/64/permuted": {
          "speedup": 0.9996744425233237,
          "order_medians": {
            "0": 1.001380225634498,
            "1": 0.9988614248237233
          },
          "baseline_ms": 20.603172500000003,
          "candidate_ms": 20.613377000000003
        },
        "64/1024/64/scattered": {
          "speedup": 0.999460265577168,
          "order_medians": {
            "0": 0.9948495438470648,
            "1": 1.004121037832563
          },
          "baseline_ms": 20.6122095,
          "candidate_ms": 20.613177500000003
        }
      }
    },
    "simple": {
      "geomean": 0.9967124300717454,
      "worst_case": 0.963214586229119,
      "regressions_over_2pct": [
        "16/256/4/contiguous",
        "16/256/4/scattered"
      ],
      "per_case": {
        "16/256/4/contiguous": {
          "speedup": 0.963214586229119,
          "order_medians": {
            "0": 0.9988926697382547,
            "1": 0.8271697971063515
          },
          "baseline_ms": 0.11583700000000001,
          "candidate_ms": 0.1174675
        },
        "16/256/4/permuted": {
          "speedup": 1.0088111994685935,
          "order_medians": {
            "0": 1.0062963732676153,
            "1": 1.040172334280472
          },
          "baseline_ms": 0.1188895,
          "candidate_ms": 0.117909
        },
        "16/256/4/scattered": {
          "speedup": 0.9636046984377495,
          "order_medians": {
            "0": 0.9551951555515753,
            "1": 0.9708157161152415
          },
          "baseline_ms": 0.11579550000000001,
          "candidate_ms": 0.12195249999999999
        },
        "16/1024/4/contiguous": {
          "speedup": 0.9819349785554587,
          "order_medians": {
            "0": 0.9677324380942516,
            "1": 0.983269853503863
          },
          "baseline_ms": 0.356075,
          "candidate_ms": 0.367615
        },
        "16/1024/4/permuted": {
          "speedup": 1.00015824396639,
          "order_medians": {
            "0": 1.0024885504728556,
            "1": 0.9969197236057632
          },
          "baseline_ms": 0.356139,
          "candidate_ms": 0.35593400000000003
        },
        "16/1024/4/scattered": {
          "speedup": 0.9912938174920669,
          "order_medians": {
            "0": 1.0032841695960322,
            "1": 0.983128878491999
          },
          "baseline_ms": 0.35896849999999997,
          "candidate_ms": 0.362213
        },
        "32/256/8/contiguous": {
          "speedup": 1.0108886030329944,
          "order_medians": {
            "0": 1.004067307641343,
            "1": 1.0108886030329944
          },
          "baseline_ms": 0.380072,
          "candidate_ms": 0.37711500000000003
        },
        "32/256/8/permuted": {
          "speedup": 1.0097581080456632,
          "order_medians": {
            "0": 1.0236720740917866,
            "1": 0.9796734070282537
          },
          "baseline_ms": 0.3752725,
          "candidate_ms": 0.37190949999999995
        },
        "32/256/8/scattered": {
          "speedup": 0.9903098728401842,
          "order_medians": {
            "0": 0.9884208932863887,
            "1": 0.9969175472704186
          },
          "baseline_ms": 0.373422,
          "candidate_ms": 0.3793365
        },
        "32/1024/16/contiguous": {
          "speedup": 0.9985005658344112,
          "order_medians": {
            "0": 1.0066785193496746,
            "1": 0.9920066662276168
          },
          "baseline_ms": 2.6247055,
          "candidate_ms": 2.633693
        },
        "32/1024/16/permuted": {
          "speedup": 0.9997691386443806,
          "order_medians": {
            "0": 1.0073215991925848,
            "1": 0.9982547881796022
          },
          "baseline_ms": 2.6301195,
          "candidate_ms": 2.6319834999999996
        },
        "32/1024/16/scattered": {
          "speedup": 0.9998059002928033,
          "order_medians": {
            "0": 0.9998059002928033,
            "1": 0.998968734162454
          },
          "baseline_ms": 2.6221105000000002,
          "candidate_ms": 2.6247670000000003
        },
        "64/512/16/contiguous": {
          "speedup": 1.0073801960969342,
          "order_medians": {
            "0": 1.0109437671740116,
            "1": 0.9970630880788326
          },
          "baseline_ms": 2.6517865000000005,
          "candidate_ms": 2.635672
        },
        "64/512/16/permuted": {
          "speedup": 0.9954203571974248,
          "order_medians": {
            "0": 0.9954203571974248,
            "1": 0.9914813148737447
          },
          "baseline_ms": 2.633385,
          "candidate_ms": 2.6479545
        },
        "64/512/16/scattered": {
          "speedup": 0.9976584262404853,
          "order_medians": {
            "0": 1.007051253362959,
            "1": 0.9903574867270857
          },
          "baseline_ms": 2.6408424999999998,
          "candidate_ms": 2.6573
        },
        "16/2048/64/contiguous": {
          "speedup": 1.0046286532803488,
          "order_medians": {
            "0": 1.0046286532803488,
            "1": 1.0036308745707172
          },
          "baseline_ms": 10.418796500000001,
          "candidate_ms": 10.370823
        },
        "16/2048/64/permuted": {
          "speedup": 1.0038124678611893,
          "order_medians": {
            "0": 1.0081044256261757,
            "1": 0.9964400646993774
          },
          "baseline_ms": 10.3734075,
          "candidate_ms": 10.3360755
        },
        "16/2048/64/scattered": {
          "speedup": 1.0040468804746592,
          "order_medians": {
            "0": 1.0040468804746592,
            "1": 1.0037329289316317
          },
          "baseline_ms": 10.369081,
          "candidate_ms": 10.339214
        },
        "64/1024/32/contiguous": {
          "speedup": 0.9974016628671212,
          "order_medians": {
            "0": 0.9974086751683267,
            "1": 0.9974016628671212
          },
          "baseline_ms": 10.3340395,
          "candidate_ms": 10.3694175
        },
        "64/1024/32/permuted": {
          "speedup": 0.9993427334651417,
          "order_medians": {
            "0": 0.9957110057819178,
            "1": 0.9994440186023901
          },
          "baseline_ms": 10.317819499999999,
          "candidate_ms": 10.347475
        },
        "64/1024/32/scattered": {
          "speedup": 0.9974789057558227,
          "order_medians": {
            "0": 0.999119820097589,
            "1": 0.9952682847827996
          },
          "baseline_ms": 10.3258675,
          "candidate_ms": 10.3519645
        },
        "64/1024/64/contiguous": {
          "speedup": 0.9991689160818293,
          "order_medians": {
            "0": 0.9994341007375773,
            "1": 0.9980259741537783
          },
          "baseline_ms": 20.567718999999997,
          "candidate_ms": 20.584446999999997
        },
        "64/1024/64/permuted": {
          "speedup": 0.9988166748810527,
          "order_medians": {
            "0": 0.9989531346299094,
            "1": 0.9981519563641195
          },
          "baseline_ms": 20.557530999999997,
          "candidate_ms": 20.5911035
        },
        "64/1024/64/scattered": {
          "speedup": 0.999606066810247,
          "order_medians": {
            "0": 0.9945136552874394,
            "1": 1.0016070765602767
          },
          "baseline_ms": 20.629616500000004,
          "candidate_ms": 20.686249
        }
      }
    },
    "optimized": {
      "geomean": 0.9967124300717454,
      "worst_case": 0.963214586229119,
      "regressions_over_2pct": [
        "16/256/4/contiguous",
        "16/256/4/scattered"
      ],
      "per_case": {
        "16/256/4/contiguous": {
          "speedup": 0.963214586229119,
          "order_medians": {
            "0": 0.9988926697382547,
            "1": 0.8271697971063515
          },
          "baseline_ms": 0.11583700000000001,
          "candidate_ms": 0.1174675
        },
        "16/256/4/permuted": {
          "speedup": 1.0088111994685935,
          "order_medians": {
            "0": 1.0062963732676153,
            "1": 1.040172334280472
          },
          "baseline_ms": 0.1188895,
          "candidate_ms": 0.117909
        },
        "16/256/4/scattered": {
          "speedup": 0.9636046984377495,
          "order_medians": {
            "0": 0.9551951555515753,
            "1": 0.9708157161152415
          },
          "baseline_ms": 0.11579550000000001,
          "candidate_ms": 0.12195249999999999
        },
        "16/1024/4/contiguous": {
          "speedup": 0.9819349785554587,
          "order_medians": {
            "0": 0.9677324380942516,
            "1": 0.983269853503863
          },
          "baseline_ms": 0.356075,
          "candidate_ms": 0.367615
        },
        "16/1024/4/permuted": {
          "speedup": 1.00015824396639,
          "order_medians": {
            "0": 1.0024885504728556,
            "1": 0.9969197236057632
          },
          "baseline_ms": 0.356139,
          "candidate_ms": 0.35593400000000003
        },
        "16/1024/4/scattered": {
          "speedup": 0.9912938174920669,
          "order_medians": {
            "0": 1.0032841695960322,
            "1": 0.983128878491999
          },
          "baseline_ms": 0.35896849999999997,
          "candidate_ms": 0.362213
        },
        "32/256/8/contiguous": {
          "speedup": 1.0108886030329944,
          "order_medians": {
            "0": 1.004067307641343,
            "1": 1.0108886030329944
          },
          "baseline_ms": 0.380072,
          "candidate_ms": 0.37711500000000003
        },
        "32/256/8/permuted": {
          "speedup": 1.0097581080456632,
          "order_medians": {
            "0": 1.0236720740917866,
            "1": 0.9796734070282537
          },
          "baseline_ms": 0.3752725,
          "candidate_ms": 0.37190949999999995
        },
        "32/256/8/scattered": {
          "speedup": 0.9903098728401842,
          "order_medians": {
            "0": 0.9884208932863887,
            "1": 0.9969175472704186
          },
          "baseline_ms": 0.373422,
          "candidate_ms": 0.3793365
        },
        "32/1024/16/contiguous": {
          "speedup": 0.9985005658344112,
          "order_medians": {
            "0": 1.0066785193496746,
            "1": 0.9920066662276168
          },
          "baseline_ms": 2.6247055,
          "candidate_ms": 2.633693
        },
        "32/1024/16/permuted": {
          "speedup": 0.9997691386443806,
          "order_medians": {
            "0": 1.0073215991925848,
            "1": 0.9982547881796022
          },
          "baseline_ms": 2.6301195,
          "candidate_ms": 2.6319834999999996
        },
        "32/1024/16/scattered": {
          "speedup": 0.9998059002928033,
          "order_medians": {
            "0": 0.9998059002928033,
            "1": 0.998968734162454
          },
          "baseline_ms": 2.6221105000000002,
          "candidate_ms": 2.6247670000000003
        },
        "64/512/16/contiguous": {
          "speedup": 1.0073801960969342,
          "order_medians": {
            "0": 1.0109437671740116,
            "1": 0.9970630880788326
          },
          "baseline_ms": 2.6517865000000005,
          "candidate_ms": 2.635672
        },
        "64/512/16/permuted": {
          "speedup": 0.9954203571974248,
          "order_medians": {
            "0": 0.9954203571974248,
            "1": 0.9914813148737447
          },
          "baseline_ms": 2.633385,
          "candidate_ms": 2.6479545
        },
        "64/512/16/scattered": {
          "speedup": 0.9976584262404853,
          "order_medians": {
            "0": 1.007051253362959,
            "1": 0.9903574867270857
          },
          "baseline_ms": 2.6408424999999998,
          "candidate_ms": 2.6573
        },
        "16/2048/64/contiguous": {
          "speedup": 1.0046286532803488,
          "order_medians": {
            "0": 1.0046286532803488,
            "1": 1.0036308745707172
          },
          "baseline_ms": 10.418796500000001,
          "candidate_ms": 10.370823
        },
        "16/2048/64/permuted": {
          "speedup": 1.0038124678611893,
          "order_medians": {
            "0": 1.0081044256261757,
            "1": 0.9964400646993774
          },
          "baseline_ms": 10.3734075,
          "candidate_ms": 10.3360755
        },
        "16/2048/64/scattered": {
          "speedup": 1.0040468804746592,
          "order_medians": {
            "0": 1.0040468804746592,
            "1": 1.0037329289316317
          },
          "baseline_ms": 10.369081,
          "candidate_ms": 10.339214
        },
        "64/1024/32/contiguous": {
          "speedup": 0.9974016628671212,
          "order_medians": {
            "0": 0.9974086751683267,
            "1": 0.9974016628671212
          },
          "baseline_ms": 10.3340395,
          "candidate_ms": 10.3694175
        },
        "64/1024/32/permuted": {
          "speedup": 0.9993427334651417,
          "order_medians": {
            "0": 0.9957110057819178,
            "1": 0.9994440186023901
          },
          "baseline_ms": 10.317819499999999,
          "candidate_ms": 10.347475
        },
        "64/1024/32/scattered": {
          "speedup": 0.9974789057558227,
          "order_medians": {
            "0": 0.999119820097589,
            "1": 0.9952682847827996
          },
          "baseline_ms": 10.3258675,
          "candidate_ms": 10.3519645
        },
        "64/1024/64/contiguous": {
          "speedup": 0.9991689160818293,
          "order_medians": {
            "0": 0.9994341007375773,
            "1": 0.9980259741537783
          },
          "baseline_ms": 20.567718999999997,
          "candidate_ms": 20.584446999999997
        },
        "64/1024/64/permuted": {
          "speedup": 0.9988166748810527,
          "order_medians": {
            "0": 0.9989531346299094,
            "1": 0.9981519563641195
          },
          "baseline_ms": 20.557530999999997,
          "candidate_ms": 20.5911035
        },
        "64/1024/64/scattered": {
          "speedup": 0.999606066810247,
          "order_medians": {
            "0": 0.9945136552874394,
            "1": 1.0016070765602767
          },
          "baseline_ms": 20.629616500000004,
          "candidate_ms": 20.686249
        }
      }
    },
    "identity_stable": false,
    "bootstrap_95_lower": 0.9834876197120818,
    "target_speedup": 1.2,
    "generalization": {
      "geomean": 1.0096836462466219,
      "worst_case": 1.0047836491661757,
      "regressions_over_2pct": [],
      "per_case": {
        "7/768/3/scattered": {
          "speedup": 1.0177413336583556,
          "order_medians": {
            "0": 1.0661573680201526,
            "1": 0.9997470002575772
          },
          "baseline_ms": 0.119312,
          "candidate_ms": 0.117853
        },
        "24/768/11/permuted": {
          "speedup": 1.0047836491661757,
          "order_medians": {
            "0": 1.0047836491661757,
            "1": 0.9824544752389853
          },
          "baseline_ms": 1.0628499999999999,
          "candidate_ms": 1.0684885
        },
        "48/1536/17/contiguous": {
          "speedup": 1.0065746625366145,
          "order_medians": {
            "0": 1.0136719025809016,
            "1": 0.9964211419718256
          },
          "baseline_ms": 6.227281499999999,
          "candidate_ms": 6.2043375
        }
      }
    },
    "full_suite_qualified": false,
    "failure_reasons": [
      "identity_control_drift",
      "aggregate_target_not_established",
      "performance_case_regression",
      "further_gain_over_simple_not_established"
    ],
    "target_established": false,
    "simple_comparison_95_lower": 1.0,
    "qualification_scope": "one hosted node; official calibration and host repeatability remain separate",
    "speedup_over_simple": 1.0,
    "headroom_note": "Library-only gains are not evidence of sustained optimization beyond the simple comparator."
  },
  "disqualified": {}
}
```

Full raw evidence and frozen candidate files: `author_results/`.

## Submitted solution

Unchanged starter. Its pipeline reward is not the candidates' performance.
