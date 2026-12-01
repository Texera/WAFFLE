"""Run the documentation-only extension, with native controls and held-out scoring."""

import argparse
import csv
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from extra_native import execute
from extra_systems import preview, prompt
from protocol import PUBLIC, HIDDEN, TASKS, SEEDS, dump, oracle
from trials import run_session

SYSTEMS = ("n8n", "rapidminer")
STEPS = {
    "advance": [("x", "x+2")],
    "running_sum": [("x", "x+1"), ("y", "y+x")],
    "crossing": [("flag", "x >= goal"), ("x", "x+y")],
    "recurrence": [("u", "x"), ("x", "y"), ("y", "u+y")],
    "zigzag": [("x", "x+y if i%2 == 1 else x-y"), ("y", "y+1")],
    "cooldown": [("y", "y+x"), ("flag", "y >= goal"), ("x", "x+2 if y < 0 else x+1")],
}


def control(system, task):
    first, second = (
        ("x+1", "y+x+1")
        if task == "running_sum"
        else ("x", "y+x" if task == "cooldown" else "y")
    )
    early = task in ("crossing", "cooldown")
    stop = "i >= n or flag" if early else "i >= n"
    plan = [["input"]]
    if system == "rapidminer":
        plan.append(["loop", 0, "until" if early else "count"])
    plan.append(["append" if system == "n8n" else "row", len(plan) - 1, first, second])
    for key, expr in [("i", "i+1"), *STEPS[task]]:
        pred = len(plan) - 1
        plan.append(
            ["set", pred, [[key, expr]]]
            if system == "n8n"
            else ["macro", pred, key, expr]
        )
    if system == "n8n":
        plan.append(["if", len(plan) - 1, "not (" + stop + ")", 1])
    else:
        if early:
            plan.append(["stop", len(plan) - 1, stop])
        plan.append(["end", len(plan) - 1])
    plan.append(["sink", len(plan) - 1])
    return plan


def save_observation(root, sys, task, data, plan):
    digest = hashlib.sha256(
        json.dumps([sys, plan, data], separators=(",", ":")).encode()
    ).hexdigest()
    folder = root / "native" / digest
    saved = folder / "observation.json"
    if saved.exists():
        return json.loads(saved.read_text())
    rows = execute(plan, sys, data, folder)
    obs = dict(system=sys, input=data, plan=plan, rows=rows)
    dump(saved, obs)
    return obs


def run_controls(root, workers):
    def one(spec):
        system, task = spec
        plan = control(system, task)
        for data in (PUBLIC, *HIDDEN[task]):
            want = oracle(task, data)
            if preview(plan, system, data) != want:
                raise ValueError(("reference preview mismatch", system, task, data))
            got = save_observation(root, system, task, data, plan)["rows"]
            if got != want:
                raise ValueError(
                    ("native reference mismatch", system, task, data, got, want)
                )
        print("reference passed", system, task, flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, [(s, t) for t in TASKS for s in SYSTEMS]))


def run_agents(root, args):
    token = (
        args.key_file.read_text().strip()
        if args.key_file
        else os.environ["INFERENCE_TOKEN"]
    )
    sessions = root / "sessions"
    sessions.mkdir(exist_ok=True)

    def one(spec):
        s, t, _ = spec
        instructions = prompt(s, t)
        run_session(
            spec,
            sessions,
            args.endpoint,
            args.model,
            token,
            instructions,
            PUBLIC,
            oracle(t, PUBLIC),
            preview,
        )

    specs = []
    for t in TASKS:
        for seed in SEEDS:
            systems = SYSTEMS if len(specs) // 2 % 2 == 0 else SYSTEMS[::-1]
            specs.extend((s, t, seed) for s in systems)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, specs))


def score(root, workers):
    jobs = {}
    for path in (root / "sessions").glob("*.json"):
        record = json.loads(path.read_text())
        last = record["attempts"][-1]
        if last["public_pass"]:
            system, task = record["system"], record["task"]
            for data in (PUBLIC, *HIDDEN[task]):
                plan = last["plan"]
                key = (system, json.dumps(plan), data)
                jobs[key] = (system, task, data, plan)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda args: save_observation(root, *args), jobs.values()))
    records = []
    for s in SYSTEMS:
        for t in TASKS:
            for seed in SEEDS:
                run = json.loads(
                    (root / "sessions" / f"{t}-{seed}-{s}.json").read_text()
                )
                assert (
                    run["prompt_hash"]
                    == hashlib.sha256(prompt(s, t).encode()).hexdigest()
                )
                assert (run["system"], run["task"], run["seed"]) == (s, t, seed)
                attempts = run["attempts"]
                assert 1 <= len(attempts) <= 3 and all(
                    a["served_model"] == run["model"] for a in attempts
                )
                assert not any(a["public_pass"] for a in attempts[:-1])
                a = attempts[-1]
                assert a["public_pass"] or len(attempts) == 3
                passed = False
                if a["public_pass"]:
                    observed = [
                        save_observation(root, s, t, d, a["plan"])["rows"]
                        for d in (PUBLIC, *HIDDEN[t])
                    ]
                    assert observed[0] == a["public_rows"] == oracle(t, PUBLIC)
                    passed = all(
                        rows == oracle(t, d) for rows, d in zip(observed[1:], HIDDEN[t])
                    )
                records.append(
                    dict(
                        system=s,
                        task=t,
                        seed=seed,
                        attempts=len(attempts),
                        public_pass=a["public_pass"],
                        passed=passed,
                    )
                )
    with (root / "outcomes.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)
    for s in SYSTEMS:
        group = [r for r in records if r["system"] == s]
        print(
            s,
            [sum(r["passed"] and r["attempts"] <= k for r in group) for k in (1, 2, 3)],
            "of",
            len(group),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["controls", "run", "score"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--endpoint")
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--model", default="flash-next")
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.stage == "controls":
        run_controls(args.folder, args.workers)
    elif args.stage == "run":
        run_agents(args.folder, args)
    else:
        score(args.folder, args.workers)
