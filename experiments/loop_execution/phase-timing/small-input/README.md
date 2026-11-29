# Coverage-free materialized loop sweep, November 29, 2026

The same engine build, coarse phase timers, and runtime class digest as the 20,000-point capture ran the six smaller settings from the original benchmark. Each setting has one warm-up pair and five alternating measured pairs. All 72 executions completed, and all 312 returned K/score rows matched the oracle exactly. The largest absolute score difference was zero.

| Tuples | Candidate K values | LoopBlock median (s) | Static Unrolling median (s) | Ratio of medians |
| ---: | ---: | ---: | ---: | ---: |
| 200 | 1 | 11.58 | 7.08 | 1.64 |
| 200 | 4 | 33.91 | 15.81 | 2.14 |
| 200 | 8 | 63.71 | 27.49 | 2.32 |
| 2,000 | 1 | 13.09 | 7.87 | 1.66 |
| 2,000 | 4 | 39.19 | 18.14 | 2.16 |
| 2,000 | 8 | 78.38 | 33.30 | 2.35 |

[Native results](native.jsonl) include every sample and output row. The [timings](measurements.csv) flag warm-ups. The [coverage receipt](verification.json) records input hashes and the aggregated digest of 3,070 scanned classes. The [environment](environment.json) identifies dependency versions. The [phase-event archive](phase-events.zip) retains coarse JVM and Python intervals. See the [reproduction commands](../README.md#coverage-free-200--and-2000-point-sweep) and the separately recorded [20,000-point results](../capture/phase-summary.json).
