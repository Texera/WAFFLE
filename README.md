# WAFFLE: Expressive Loop Control for Distributed Visual Dataflows

Experimental scripts, data, recorded results, and figure generation for the submitted PVLDB Vol. 20 WAFFLE paper (Overleaf revision `bd761b1`). The prototype extends [Apache Texera](https://github.com/apache/texera) (an Apache Incubator project). This is a research artifact; it is not an Apache Software Foundation release.

| Experiment | Directory | Recorded evidence |
| --- | --- | --- |
| §7.2: translate KNIME loop examples | [case_study](experiments/case_study) | WAFFLE, n8n, and RapidMiner each match all 241 KNIME scalar output rows across eight examples; the [recursive example](experiments/case_study/recursive) adds 40 rows and the [hierarchy workflow](experiments/case_study/hierarchy) adds 11 rows with changing feedback tables (292 final rows in ten workflows) |
| §7.2: adaptive loop policies (Fig. 11) | [loop_policies](experiments/loop_policies) | 12 loop-control tasks across four categories and six K-means policies across four engines, plus native-control and supplied-policy runs |
| §7.2: generated loop computations | [generated_loops](experiments/generated_loops) | 16,104 graphs on three inputs each (48,312 in-process runs plus 8 distributed runs), with every visited score and output row checked |
| §7.3: user study with analysts (Fig. 12) | [user_study](experiments/user_study) | [Group results from ten included responses](experiments/user_study/results/group-results.csv), protocol, starters, fallbacks, and author dry runs |
| §7.4: loop construction by LLM agents (Table 3) | [agent_authoring](experiments/agent_authoring) | Matched agent submissions and native held-out checks across WAFFLE, KNIME, n8n, and RapidMiner on six numeric tasks (14 prompt conditions, 168 sessions/system) and karate-club BFS (6 prompt conditions, 12 sessions/system) |
| §7.5: control-variable delivery and binding | [control_messages](experiments/control_messages) | Reconverging-path counts across 6K-Set (3,115/6,191) and System-A's public catalog (4,320/7,303), 12 controlled receiver traces, 7 native branching workflows, and 378 first-tuple bindings across 1–32 workers (147,366 rows) |
| §7.6: materialized runtime overhead (Fig. 13) | [loop_execution](experiments/loop_execution) | 84 native executions including warm-ups across seven settings up to 20,000 tuples, coverage-free phase breakdown, plus graph-size construction checks through 131,072 candidates |
| §7.7: flat (X) versus hierarchical (Y) planning (Fig. 14) | [xy_planning](experiments/xy_planning/scale) | 336 measured plans across eight graphs with 12–52 operators; both planners attain the independently verified minimum on every graph |
| Supplemental: published loop plans & catalogs | [published_loops](experiments/case_study/published_loops), [public_catalogs](experiments/case_study/public_catalogs) | 1,198 distinct plans with connected boundaries and source inventories across comparison systems |
| Supplemental: scheduling oracle | [scheduling_oracle](experiments/scheduling_oracle) | Independent scheduling model |

The [Section 7 data index](SECTION7-DATA.md) maps each subsection, figure and table to the files used for it.

## Check the saved results

Python 3.12 and Git are required. These commands do not start Texera or KNIME.

```sh
git clone https://github.com/Texera/WAFFLE.git
cd WAFFLE
python -m venv .venv
# Windows PowerShell: .venv/Scripts/Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python tools/verify_results.py
python experiments/agent_authoring/extra_full_evidence.py numeric experiments/agent_authoring/results/full_extension
python experiments/agent_authoring/extra_full_evidence.py karate experiments/agent_authoring/results/full_extension
python tools/make_figures.py
```

The checker rebuilds the published-plan counts, compares the four systems’ saved outputs and policy traces, checks generated graphs and worker observations, validates both execution-time batches, and rechecks planner results. It uses temporary directories so saved evidence is not overwritten. Generated figures are written to [figures/](figures/). Section 7 follows published chart types from the group: bars for counts and task comparisons and lines for scaling or ordered measurements ([Pasta, Figs. 16–17 and 20](https://doi.org/10.1145/3698832)). Execution times use box-and-whisker plots ([Amber, Figs. 10–11](https://www.vldb.org/pvldb/vol13/p740-kumar.pdf#page=10)). The WAFFLE boxes use quartiles and the full observed range of five runs.

## Run new measurements

The native runs were collected on Windows with JDK 17 and Python 3.12. A configured Texera build, its Python operator dependencies, and its storage services are required. Follow the README and build instructions in the pinned checkout before running the experiment-specific commands below. The recorded environment and scope are described in each experiment README.

Prepare the exact source trees:

```sh
python tools/prepare_engine.py runtime work/runtime
python tools/prepare_engine.py planning work/planning
```

[implementation.lock.json](implementation.lock.json) pins both source trees. The runtime is reconstructed from a public Texera commit plus [runtime.patch](patches/runtime.patch). The helper checks the patch checksum and the full resulting Git tree. It leaves the patch staged. The planning revision is fetched directly. Both destinations must be new directories.

Then follow:

- [Runtime setup and loop/copies experiment](experiments/loop_execution/README.md)
- [Figure 18 completion barrier and native replay](experiments/loop_execution/side_sink/README.md) uses the `runtime-barrier` pin.
- [Control messages at a merge](experiments/control_messages/README.md)
- [KNIME source retrieval, execution and translation](experiments/case_study/README.md)
- [X/Y planning experiment](experiments/xy_planning/README.md)

Use a new output directory for every rerun. Captured workflow JSON contains portable path labels and must be regenerated for the new machine. The saved CSV and native JSONL measurements retain their original bytes. Metadata paths have been normalized, and runner arguments made configurable; [EXPORT.json](EXPORT.json) records that export. Hashes labeled as captured refer to the original run, while package input hashes refer to the published files.

## What the results establish

The case study checks ten selected loop examples, not all KNIME workflows or ease of use. The planning experiment compares two searches on one workflow family with a fixed cost model. It does not measure execution of the returned plans. The execution experiment uses materialized edges and one concurrent region. Explicit body copies were faster in all six recorded settings; the loop representation stays at five logical operators as the iteration count grows. These results do not establish a universal runtime advantage for loops.

No benchmark numbers are illustrative or simulated. The saved measurements are from the runs identified in the provenance files; running the verification commands does not collect new performance measurements.

## Sources and license

The code is distributed under [Apache License 2.0](LICENSE), with upstream notices in [NOTICE](NOTICE). See [THIRD_PARTY.md](THIRD_PARTY.md) for Texera and KNIME attribution and the provenance of example data. The paper manuscript, private review comments and individual study records are held separately.
