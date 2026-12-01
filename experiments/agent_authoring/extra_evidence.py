"""Archive native sink outputs and replay documentation-only session scores offline."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from extra_native import n8n_graph, rapidminer_graph
from extra_numeric import SYSTEMS, control
from extra_systems import preview, prompt
from protocol import HIDDEN, PUBLIC, SEEDS, TASKS, oracle


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_lines(path, items):
    with path.open("w", encoding="utf-8", newline="\n") as out:
        for item in items:
            out.write(
                json.dumps(item, separators=(",", ":"), ensure_ascii=False) + "\n"
            )


def read_native(path):
    entry = json.loads(path.read_text())
    system = entry["system"]
    if system == "n8n":
        log = (path.parent / "engine.log").read_text(encoding="utf-8")
        trace, _ = json.JSONDecoder().raw_decode(log[log.index("{\n") :])
        assert trace["status"] == "success"
        key = "N" + str(len(entry["plan"]) - 1)
        runs = trace["data"]["resultData"]["runData"][key]
        entry["native_sink"] = [
            item["json"] for run in runs for item in run["data"]["main"][0]
        ]
        graph = (path.parent / "workflow.json").read_bytes()
    else:
        entry["native_sink"] = json.loads((path.parent / "output.json").read_text())
        graph = (path.parent / "workflow.rmp").read_bytes()
    entry["workflow_sha256"] = hashlib.sha256(graph.replace(b"\r\n", b"\n")).hexdigest()
    return entry


def archive(run, out):
    out.mkdir(parents=True, exist_ok=True)
    write_lines(
        out / "sessions.jsonl",
        (
            json.loads(f.read_text(encoding="utf-8"))
            for f in sorted((run / "sessions").glob("*.json"))
        ),
    )
    records = []
    for path in sorted((run / "native").glob("*/observation.json")):
        records.append(read_native(path))
    write_lines(out / "native.jsonl", records)
    (out / "outcomes.csv").write_bytes((run / "outcomes.csv").read_bytes())


def verify(folder):
    records = lines(folder / "native.jsonl")
    by_graph = {}

    def key(s, plan, data):
        return (s, json.dumps(plan, separators=(",", ":")), tuple(data))

    for item in records:
        s, plan, data = item["system"], item["plan"], item["input"]
        sink = item["native_sink"]
        if s == "n8n":
            assert len(sink) == 1
            native_rows = sink[0]["rows"]
            graph = (
                json.dumps(n8n_graph(plan, data), indent=2, ensure_ascii=False) + "\n"
            ).encode()
        else:
            assert sink["iterations"] == len(sink["rows"])
            native_rows = [[r["K"], r["score"]] for r in sink["rows"]]
            graph = rapidminer_graph(plan, data)
        assert item["workflow_sha256"] == hashlib.sha256(graph).hexdigest()
        assert native_rows == item["rows"] == preview(plan, s, data)
        k = key(s, plan, data)
        assert k not in by_graph
        by_graph[k] = native_rows
    checked = set()

    def lookup(s, plan, data):
        k = key(s, plan, data)
        checked.add(k)
        return by_graph[k]

    for s in SYSTEMS:
        for t in TASKS:
            for data in (PUBLIC, *HIDDEN[t]):
                assert lookup(s, control(s, t), data) == oracle(t, data)
    with (folder / "outcomes.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    outcomes = {(r["system"], r["task"], int(r["seed"])): r for r in rows}
    specs = {(s, t, seed) for s in SYSTEMS for t in TASKS for seed in SEEDS}
    assert len(rows) == 24 and set(outcomes) == specs
    success = {s: [0, 0, 0] for s in SYSTEMS}
    for run in lines(folder / "sessions.jsonl"):
        s, t, seed = run["system"], run["task"], run["seed"]
        specs.remove((s, t, seed))
        assert (
            run["model"] == "flash-next"
            and run["temperature"] == 0.6
            and run["max_tokens"] == 4096
        )
        assert run["prompt_hash"] == hashlib.sha256(prompt(s, t).encode()).hexdigest()
        attempts = run["attempts"]
        assert 1 <= len(attempts) <= 3
        for a in attempts:
            assert a["served_model"] == "flash-next"
            text = a["text"].strip()
            if text.startswith("```") and text.endswith("```"):
                text = text.partition("\n")[2][:-3].strip()
            try:
                plan = json.loads(text)
                public = preview(plan, s, PUBLIC)
            except (
                ValueError,
                SyntaxError,
                IndexError,
                TypeError,
                KeyError,
                ArithmeticError,
            ):
                assert a["public_pass"] is False and "plan" not in a
            else:
                assert plan == a["plan"] and a["public_rows"] == public
                assert a["public_pass"] == (public == oracle(t, PUBLIC))
        assert not any(a["public_pass"] for a in attempts[:-1])
        a = attempts[-1]
        assert a["public_pass"] or len(attempts) == 3
        ok = False
        if a["public_pass"]:
            native = [lookup(s, a["plan"], d) for d in (PUBLIC, *HIDDEN[t])]
            assert native[0] == oracle(t, PUBLIC)
            ok = all(actual == oracle(t, d) for actual, d in zip(native[1:], HIDDEN[t]))
        r = outcomes[s, t, seed]
        assert (int(r["attempts"]), r["public_pass"], r["passed"]) == (
            len(attempts),
            str(a["public_pass"]),
            str(ok),
        )
        for k in (1, 2, 3):
            success[s][k - 1] += int(ok and len(attempts) <= k)
    assert not specs and checked == set(by_graph)
    print(
        "36 native reference checks; 24 sessions; native workflows and frozen prompt hashes verified."
    )
    print(success)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--archive-from", type=Path)
    args = p.parse_args()
    if args.archive_from:
        archive(args.archive_from, args.folder)
    verify(args.folder)
