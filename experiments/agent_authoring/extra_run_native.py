"""Run new native comparisons as complete session records become available."""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path

from extra_conditions import CONDITIONS
from extra_numeric import save_observation
from protocol import PUBLIC, HIDDEN, dump


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("suite", choices=("numeric", "karate"))
    cli.add_argument("root", type=Path)
    cli.add_argument("--workers", type=int, default=5)
    args = cli.parse_args()
    if args.suite == "numeric":
        expected = (len(CONDITIONS) - 1) * 24

        def fixtures(t):
            return (PUBLIC, *HIDDEN[t])

        def native(sys, t, fixture, plan):
            return save_observation(args.root, sys, t, fixture, plan)

    else:
        import extra_karate as bfs

        expected = len(bfs.CONDITIONS) * 4

        def fixtures(t):
            return tuple(bfs.task.fixture(i) for i in (0, *bfs.task.HELD_OUT))

        def native(sys, t, fixture, plan):
            digest = hashlib.sha256(
                json.dumps([sys, plan, fixture], separators=(",", ":")).encode()
            ).hexdigest()
            folder = args.root / "native_karate" / digest
            saved = folder / "observation.json"
            if not saved.exists():
                rows = bfs.execute(plan, sys, fixture, folder)
                dump(saved, dict(system=sys, input=fixture, plan=plan, rows=rows))

    seen = set()
    queued = set()
    jobs = {}
    with ThreadPoolExecutor(args.workers) as workers:
        while True:
            paths = (args.root / args.suite).glob("*/sessions/*.json")
            for path in paths:
                if path in seen:
                    continue
                record = json.loads(path.read_text(encoding="utf-8"))
                seen.add(path)
                a = record["attempts"][-1]
                if not a["public_pass"]:
                    continue
                sy, t = record["system"], record["task"]
                for f in fixtures(t):
                    k = (sy, json.dumps(a["plan"]), f)
                    if k not in queued:
                        queued.add(k)
                        fut = workers.submit(native, sy, t, f, a["plan"])
                        jobs[fut] = k
            if jobs:
                done, _ = wait(jobs, timeout=2, return_when=FIRST_COMPLETED)
                for fut in done:
                    fut.result()
                    del jobs[fut]
            elif len(seen) < expected:
                time.sleep(2)
            if len(seen) == expected and not jobs:
                break
    print(
        f"{len(seen)} sessions accounted for; {len(queued)} distinct agent graph/input runs checked."
    )


if __name__ == "__main__":
    main()
