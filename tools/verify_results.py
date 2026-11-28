"""Verify recorded outputs and planning minima without starting either system."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(script, *args, cwd=ROOT):
    result = subprocess.run([sys.executable, str(script), *map(str, args)], cwd=cwd,
                            capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    return result.stdout


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    authoring = ROOT / 'experiments/agent_authoring'
    print(run(authoring / 'evidence.py', authoring / 'results').strip())
    with tempfile.TemporaryDirectory(prefix='waffle-verify-') as folder:
        temp = Path(folder)
        case = ROOT / 'experiments/case_study'
        shutil.copytree(case / 'results', temp / 'cases')
        run(case / 'check.py', temp / 'cases', '--translations', case)
        summary = read(temp / 'cases/comparison.json')
        assert summary['matched'] == summary['total'] == 8
        assert sum(r['rows'] for r in summary['cases']) == 241
        assert summary == read(case / 'results/comparison.json')
        print('Case study: all three translations matched the reference in eight cases (241 rows)')
        census = case / 'published_loops'
        archive = census / 'topologies.tar.gz'
        run(census / 'analyze.py', archive, temp / 'census')
        for name in ('plans.csv', 'multiple.csv', 'summary.json'):
            assert (temp / 'census' / name).read_text(encoding='utf-8') == (census / name).read_text(encoding='utf-8')
        catalogs = case / 'public_catalogs'
        print(run(catalogs / 'verify_snapshot.py', catalogs / 'plans', catalogs / 'snapshot').strip())
        topologies = ROOT / 'experiments/control_messages/topologies'
        assert json.loads(run(topologies / 'analyze.py', archive)) == read(topologies / 'results.json')
        print('Archive census and reconvergence bins reproduced from all 6,191 bundled topologies.')
        policies = ROOT / 'experiments/loop_policies'
        for script in ('evidence.py', 'native_controls/verify.py', 'supplied_policies/check_policies.py'):
            print(run(policies / script).strip())
        recursive = json.loads(run(case / 'recursive/verify.py'))
        assert [recursive[k]['rows'] for k in ('sum', 'fib')] == [10, 30]
        print('Published recursive workflow: four systems matched all 40 rows')
        hierarchy = json.loads(run(case / 'hierarchy/verify.py'))
        assert hierarchy == dict(rows=11, rounds=2, frontier=[5, 6, 0], relation=[8, 11, 11])
        print('Published hierarchy: four systems matched both feedback tables and all 11 sorted rows')
        print(run(ROOT / 'experiments/generated_loops/verify.py').strip())
        print(run(ROOT / 'experiments/control_messages/verify.py').strip())
        print(run(ROOT / 'experiments/control_messages/verify_scoped.py').strip())
        print(run(ROOT / 'experiments/control_messages/verify_binding.py').strip())
        print(run(ROOT / 'experiments/control_messages/verify_binding.py',
                  ROOT / 'experiments/control_messages/binding_wide_results', '--wide').strip())
        print(run(ROOT / 'experiments/control_messages/verify_scoped_binding.py').strip())
        run(ROOT / 'experiments/control_messages/topologies/loop_paths.py', '--check')
        execution = ROOT / 'experiments/loop_execution'
        side_sink = execution / 'side_sink'
        for limit in (1, 4):
            print(run(side_sink / 'replay.py', 'verify', side_sink / 'results' / f'regions-{limit}').strip())
        size_file = temp / 'size.csv'
        run(execution / 'size_sweep.py', size_file)
        assert size_file.read_bytes() == (execution / 'size_sweep.csv').read_bytes()
        print('Workflow construction: verified both graphs at 1,031 candidate counts.')
        run(execution / 'analyze.py', execution / 'results', temp / 'execution')
        assert read(temp / 'execution/summary.json') == read(execution / 'results/summary.json')
        assert (temp / 'execution/measurements.csv').read_bytes() == (execution / 'results/measurements.csv').read_bytes()
        print('Execution: all 72 runs verified; 60 measurements reproduce the summary')
        supplement = execution / 'large-input'
        run(execution / 'analyze.py', supplement, temp / 'large-input')
        extra = read(temp / 'large-input/summary.json')
        assert extra == read(supplement / 'summary.json')
        assert (extra['completed_runs'], extra['measured_runs']) == (12, 10)
        assert (temp / 'large-input/measurements.csv').read_bytes() == (supplement / 'measurements.csv').read_bytes()
        print('Execution supplement: 12 runs at 20,000 inputs, including 10 measured.')
        planning = ROOT / 'experiments/xy_planning'
        shutil.copytree(planning / 'raw', temp / 'planning')
        output = run(planning / 'runner/analyze-compiled.py', temp / 'planning')
        print(output.strip().splitlines()[-1])
        assert read(temp / 'planning/verification.json') == read(planning / 'raw/verification.json')
        spec = importlib.util.spec_from_file_location('xy_plot', planning / 'plot.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert module.summarize() == read(planning / 'summary.json')
        print('Planning: all 3,600 measured plans reproduce equal X/Y minima and timing summaries')
        print(run(planning / 'scale/verify.py').strip())
        for folder, test in [(case, 'test_check.py'),
                             (case / 'published_loops', 'test_analyze.py'),
                             (ROOT / 'experiments/control_messages', 'test_verify_binding.py'),
                             (ROOT / 'experiments/control_messages/topologies', 'test_topologies.py'),
                             (execution, 'test_experiment.py'),
                             (planning / 'runner', 'test_module_oracle.py')]:
            run(folder / test, cwd=folder)
            print('PASS', test)
    print('All saved-result checks passed; no engine or KNIME execution was started.')


if __name__ == '__main__':
    main()
