"""Prespecified graph-traversal prompts, native set operations and reference graphs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from karate import task
import extra_native
import extra_systems
from protocol import DOC, dump

CONDITIONS = (
    "documentation",
    "clarified",
    "state-and-branch",
    "literal-repeat",
    "carry-keep",
    "cumulative-collect",
)
OUTPUT = {
    "n8n": "APPEND evaluates its two expressions on the incoming item. These values are appended to the output list, and can differ from its numeric fields. SET nodes change the item forwarded to later nodes.",
    "rapidminer": "ROW evaluates its two expressions using the current macros and makes a result row. The values in that row can differ from the macros carried between iterations. MACRO changes a stored value without changing the result row.",
}
CARRY = {
    "n8n": "IF sends the current item to its true target when the test is true, otherwise to the sink. An unchanged field is carried on that item. Assignments in one SET all read the incoming item, and different SET nodes run in graph order.",
    "rapidminer": "Macros keep their values across body executions until a MACRO overwrites them. Later MACRO operators see earlier updates. In until mode a true STOP test ends the loop after retaining the current output.",
}
COLLECT = {
    "n8n": "The sink returns the accumulated APPEND pairs from the item arriving on the false IF branch.",
    "rapidminer": "The sink reads the collection from END, containing the two output fields constructed by ROW.",
}


def prompt(system, c):
    stage = CONDITIONS.index(c)
    # Reuse the original common instructions, task, public input and oracle verbatim.
    base = task.prompt("waffle")
    extras = [
        task.FORMAT_REMINDER,
        OUTPUT[system],
        task.LITERAL_REPEAT_REMINDER,
        CARRY[system],
        task.CUMULATIVE_REMINDER + " " + COLLECT[system],
    ]
    assert base.count(DOC["waffle"]) == 1
    return base.replace(
        DOC["waffle"], "\n\n".join([extra_systems.DOCS[system], *extras[:stage]])
    )


def preview(plan, system, data):
    return extra_systems.preview(plan, system, data, task.render)


def native_set(op, args, system):
    # Arithmetic on doubles is exact for all 34-bit masks; JS bitwise ops truncate to 32 bits.
    def bit(field, v):
        den = 1 << v
        if system == "n8n":
            return f"(Math.floor({field}/{den})%2)"
        return f"mod(floor({field}/{den}),2)"

    terms = []
    for v in task.VERTICES:
        if op == "neighbors":
            hits = "+".join(bit(args[0], u) for u in sorted(task.GRAPH[v]))
        elif op == "union":
            hits = bit(args[0], v) + "+" + bit(args[1], v)
        else:
            assert op == "difference"
            hits = bit(args[0], v) + "*(1-" + bit(args[1], v) + ")"
        indicator = (
            f"(({hits})>0 ? 1 : 0)" if system == "n8n" else f"if(({hits})>0,1,0)"
        )
        terms.append(f"({1<<v}*{indicator})")
    return "(" + "+".join(terms) + ")"


def translate(expr, system):
    return extra_systems.native_expr(expr, system, task.render, native_set)


def execute(plan, system, data, folder):
    return extra_native.execute(plan, system, data, folder, task.render, translate)


def control(system):
    updates = [
        ("u", "union(u,y)"),
        ("v", "neighbors(y)"),
        ("y", "difference(v,u)"),
        ("x", "x+1"),
    ]
    if system == "n8n":
        plan = [["input"], ["append", 0, "x", "y"]]
        for k, e in updates:
            plan.append(["set", len(plan) - 1, [[k, e]]])
        plan.append(["if", len(plan) - 1, "y != 0", 1])
    else:
        plan = [["input"], ["loop", 0, "until"], ["row", 1, "x", "y"]]
        for k, e in updates:
            plan.append(["macro", len(plan) - 1, k, e])
        plan.append(["stop", len(plan) - 1, "y == 0"])
        plan.append(["end", len(plan) - 1])
    return plan + [["sink", len(plan) - 1]]


def controls(root):
    for s in ("n8n", "rapidminer"):
        for vertex in task.VERTICES:
            assert preview(control(s), s, task.fixture(vertex)) == task.expected(vertex)

    def one(spec):
        s, vertex = spec
        f = task.fixture(vertex)
        p = control(s)
        folder = root / "reference_karate" / f"{s}-{vertex}"
        rows = execute(p, s, f, folder)
        assert rows == task.expected(vertex), (s, vertex, rows, task.expected(vertex))
        dump(folder / "observation.json", dict(system=s, input=f, plan=p, rows=rows))
        print("Native control passed", s, vertex, flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(
            pool.map(one, [(s, v) for v in (0, 16, 33) for s in ("rapidminer", "n8n")])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    controls(cli.parse_args().root)
