"""Run fresh sessions for a frozen set of conditions; keep retries in-session."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from extra_conditions import CONDITIONS, condition_prompt
from extra_numeric import SYSTEMS
from extra_systems import preview
from protocol import TASKS, SEEDS, PUBLIC, oracle
from trials import run_session


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("suite", choices=("numeric", "karate"))
    cli.add_argument("folder", type=Path)
    cli.add_argument("--endpoint", required=True)
    cli.add_argument("--key-file", type=Path, required=True)
    args = cli.parse_args()
    token = args.key_file.read_text().strip()
    if args.suite == "numeric":
        conditions, tasks = CONDITIONS[1:], TASKS
        build = condition_prompt
        score = preview
        public = PUBLIC

        def want(t):
            return oracle(t, PUBLIC)

    else:
        import extra_karate as bfs

        conditions, tasks = bfs.CONDITIONS, (bfs.task.TASK,)

        def build(s, t, c):
            return bfs.prompt(s, c)

        score = bfs.preview
        public = bfs.task.fixture(bfs.task.PUBLIC_ROOT)

        def want(t):
            return bfs.task.expected(bfs.task.PUBLIC_ROOT)

    jobs = []
    for condition in conditions:
        dest = args.folder / args.suite / condition / "sessions"
        dest.mkdir(parents=True, exist_ok=True)
        for task_name in tasks:
            for seed in SEEDS:
                order = SYSTEMS if (len(jobs) // 2) % 2 == 0 else SYSTEMS[::-1]
                jobs.extend((condition, dest, (s, task_name, seed)) for s in order)

    def one(job):
        c, dest, spec = job
        s, t, _ = spec
        run_session(
            spec,
            dest,
            args.endpoint,
            "flash-next",
            token,
            build(s, t, c),
            public,
            want(t),
            score,
        )

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(one, jobs))


if __name__ == "__main__":
    main()
