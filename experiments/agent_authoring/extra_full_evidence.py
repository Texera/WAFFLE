"""Archive and independently replay the extended numeric and traversal conditions."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import extra_conditions as numeric
import extra_karate as bfs
import extra_native
from extra_evidence import lines, read_native, write_lines, verify as verify_baseline
from extra_numeric import SYSTEMS
from extra_systems import preview as numeric_preview, native_expr
from protocol import PUBLIC, HIDDEN, TASKS, SEEDS, oracle

BASELINE = Path(__file__).parent / "results" / "documentation_extension"


def archive(root, output, suite):
    folder = output / suite
    folder.mkdir(exist_ok=True, parents=True)
    records = []
    for path in sorted((root / suite).glob("*/sessions/*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        records.append(dict(condition=path.parent.parent.name, **run))
    write_lines(folder / "sessions.jsonl", records)
    dirs = ("native",) if suite == "numeric" else ("reference_karate", "native_karate")
    observations = [
        read_native(path)
        for name in dirs
        for path in sorted((root / name).glob("*/observation.json"))
    ]
    write_lines(folder / "native.jsonl", observations)


def verify(folder, suite, write=False):
    traversal = suite == "karate"
    conditions = bfs.CONDITIONS if traversal else numeric.CONDITIONS[1:]
    tasks = (bfs.task.TASK,) if traversal else TASKS
    preview = bfs.preview if traversal else numeric_preview
    translate = bfs.translate if traversal else native_expr
    public = bfs.task.fixture(0) if traversal else PUBLIC
    lookup = {}
    used = set()

    def key(s, plan, data):
        return (s, json.dumps(plan), tuple(data))

    for item in lines(folder / "native.jsonl"):
        s, plan, data = item["system"], item["plan"], item["input"]
        if s == "n8n":
            sink = item["native_sink"]
            assert len(sink) == 1
            observed = sink[0]["rows"]
            generated = (
                json.dumps(
                    extra_native.n8n_graph(plan, data, translate),
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n"
            ).encode()
        else:
            sink = item["native_sink"]
            assert sink["iterations"] == len(sink["rows"])
            observed = [[r["K"], r["score"]] for r in sink["rows"]]
            generated = extra_native.rapidminer_graph(plan, data, translate)
        assert hashlib.sha256(generated).hexdigest() == item["workflow_sha256"]
        assert observed == item["rows"] == preview(plan, s, data)
        k = key(s, plan, data)
        if k in lookup:
            assert lookup[k] == observed
        lookup[k] = observed

    def native_rows(s, plan, data):
        k = key(s, plan, data)
        used.add(k)
        return lookup[k]

    if traversal:
        for s in SYSTEMS:
            for vertex in (0, 16, 33):
                assert native_rows(
                    s, bfs.control(s), bfs.task.fixture(vertex)
                ) == bfs.task.expected(vertex)
    specs = {
        (c, s, t, seed)
        for c in conditions
        for s in SYSTEMS
        for t in tasks
        for seed in SEEDS
    }
    outcomes = []
    for r in lines(folder / "sessions.jsonl"):
        c, s, t, seed = r["condition"], r["system"], r["task"], r["seed"]
        specs.remove((c, s, t, seed))
        prompt = bfs.prompt(s, c) if traversal else numeric.condition_prompt(s, t, c)
        assert (
            r["model"] == "flash-next"
            and r["temperature"] == 0.6
            and r["max_tokens"] == 4096
        )
        assert hashlib.sha256(prompt.encode()).hexdigest() == r["prompt_hash"]
        expected = bfs.task.expected(0) if traversal else oracle(t, public)
        attempts = r["attempts"]
        assert 1 <= len(attempts) <= 3
        for a in attempts:
            assert a["served_model"] == "flash-next"
            raw = a["text"].strip()
            if raw.startswith("```") and raw.endswith("```"):
                raw = raw.partition("\n")[2][:-3].strip()
            try:
                plan = json.loads(raw)
                actual = preview(plan, s, public)
            except (
                ValueError,
                SyntaxError,
                IndexError,
                TypeError,
                KeyError,
                ArithmeticError,
            ):
                assert not a["public_pass"] and "plan" not in a
            else:
                assert (
                    a["plan"] == plan
                    and a["public_rows"] == actual
                    and a["public_pass"] == (actual == expected)
                )
        assert not any(a["public_pass"] for a in attempts[:-1])
        a = attempts[-1]
        assert a["public_pass"] or len(attempts) == 3
        passed = False
        if a["public_pass"]:
            checks = (
                [(bfs.task.fixture(v), bfs.task.expected(v)) for v in (16, 33)]
                if traversal
                else [(f, oracle(t, f)) for f in HIDDEN[t]]
            )
            assert native_rows(s, a["plan"], public) == expected
            checked = [native_rows(s, a["plan"], f) == exp for f, exp in checks]
            passed = all(checked)
        outcomes.append(
            dict(
                condition=c,
                system=s,
                task=t,
                seed=seed,
                attempts=len(attempts),
                public_pass=a["public_pass"],
                passed=passed,
            )
        )
    assert not specs and used == set(lookup)
    if not traversal:
        verify_baseline(BASELINE)
        with (BASELINE / "outcomes.csv").open(newline="") as f:
            for row in csv.DictReader(f):
                outcomes.append(
                    dict(
                        condition="documentation",
                        system=row["system"],
                        task=row["task"],
                        seed=int(row["seed"]),
                        attempts=int(row["attempts"]),
                        public_pass=row["public_pass"] == "True",
                        passed=row["passed"] == "True",
                    )
                )
    csvdata = io.StringIO(newline="")
    writer = csv.DictWriter(csvdata, fieldnames=list(outcomes[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(outcomes)
    dest = folder / "outcomes.csv"
    if write:
        dest.write_text(csvdata.getvalue(), encoding="utf-8")
    else:
        assert dest.read_text(encoding="utf-8") == csvdata.getvalue()
    print(
        suite,
        len(outcomes),
        "sessions;",
        len(lookup),
        "distinct native records;",
        len(used),
        "used",
    )
    for s in SYSTEMS:
        group = [r for r in outcomes if r["system"] == s]
        assert len(group) == (12 if traversal else 168)
        print(
            s,
            [sum(r["passed"] and r["attempts"] <= k for r in group) for k in (1, 2, 3)],
            "/",
            len(group),
            "public pass",
            sum(r["public_pass"] for r in group),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=("numeric", "karate"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive-from", type=Path)
    args = parser.parse_args()
    if args.archive_from:
        archive(args.archive_from, args.output, args.suite)
    verify(args.output / args.suite, args.suite, write=bool(args.archive_from))
