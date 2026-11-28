# Figure 18 completion barrier

This replay checks the two ordering guarantees for a materialized loop with a side sink. Evaluate sends one row per iteration to LoopEnd and to a three-operator side branch. LoopEnd requests another iteration at K=1 and exits at K=2. The side sink must write the first row before LoopStart starts iteration 2 and the second row before Report opens. Report must return both rows.

The `runtime-barrier` pin applies [Texera PR #9737](https://github.com/apache/texera/pull/9737) to the paper's original runtime. It preserves the prototype's LoopStart expression ending in `D`. The historical `runtime` pin reproduces the earlier experiments.

| Recorded run | Region limit | Iteration 1 write before restart | Iteration 2 write before Report opens | K values in Report |
| --- | ---: | --- | --- | --- |
| [Original prototype](results/original-regions-1) | 1 | Write missing | No | 1, 2 |
| [Corrected prototype](results/regions-1) | 1 | Yes | Yes | 1, 2 |
| [Corrected prototype](results/regions-4) | 4 | Yes | Yes | 1, 2 |

Each directory contains the worker events and the output read by the native test. The corrected runs used Git tree `e710bd4611aff3473ef171213974516e272a73fe`.

### Reproduce the replay

From the artifact root, prepare the corrected source and follow the [native runtime setup](../README.md) for JDK 17, sbt, Python workers and Postgres. Set `JAVA_HOME` and `SBT_LAUNCH`, and use the Python interpreter with the worker dependencies installed.

```sh
python tools/prepare_engine.py runtime-barrier work/figure18-engine
python experiments/loop_execution/side_sink/replay.py prepare work/figure18-one --regions 1
python experiments/loop_execution/run_native.py work/figure18-one --repo work/figure18-engine
python experiments/loop_execution/side_sink/replay.py verify work/figure18-one

python experiments/loop_execution/side_sink/replay.py prepare work/figure18-four --regions 4
python experiments/loop_execution/run_native.py work/figure18-four --repo work/figure18-engine
python experiments/loop_execution/side_sink/replay.py verify work/figure18-four
```

Each run uses one worker per operator on one host. The region limit controls how many regions may run concurrently. The verifier compares timestamps from the side sink's row-processing callback, LoopStart's output expression and Report's open callback using that host's monotonic clock. The native harness reads Report's output independently.
