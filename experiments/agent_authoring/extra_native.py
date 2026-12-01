"""Serialize the two graph interfaces and record native engine outputs."""

import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as E

from extra_systems import native_expr, validate
from graphs import expression
from graphs import initial
from protocol import LIMIT, dump

CASE_STUDY = Path(__file__).resolve().parents[1] / "case_study"
sys.path.insert(0, str(CASE_STUDY / "rapidminer"))
from build import operator, param, connect  # noqa: E402

N8N = (
    "n8nio/n8n@sha256:fabce3e9678a07d2dde83bd8f5124017f3ec457d0a3fc6b63bb4cec465d63861"
)
RAPIDMINER = "waffle-native-controls-rapidminer:10.1"


def n8n_graph(plan, data, translate=native_expr):
    nodes = []
    links = {}

    def add(name, kind, version, params):
        nodes.append(
            dict(
                id=name,
                name=name,
                type="n8n-nodes-base." + kind,
                typeVersion=version,
                parameters=params,
                position=[180 * len(nodes), 0],
            )
        )

    def edges(name, *ports):
        links[name] = {"main": [[dict(node=t, type="main", index=0)] for t in ports]}

    add("Manual", "manualTrigger", 1, {})
    add(
        "N0",
        "set",
        3.4,
        dict(
            mode="raw", jsonOutput=json.dumps(dict(initial(data), rows=[])), options={}
        ),
    )
    edges("Manual", "N0")
    for index, node in enumerate(plan[1:], 1):
        name = f"N{index}"
        if node[0] in ("set", "append"):
            if node[0] == "set":
                fields = [
                    (key, "number", translate(expr, "n8n")) for key, expr in node[2]
                ]
            else:
                a, b = (translate(expr, "n8n") for expr in node[2:])
                fields = [("rows", "array", f"$json.rows.concat([[{a},{b}]])")]
            assignments = [
                dict(id=k, name=k, type=t, value="={{ " + expr + " }}")
                for k, t, expr in fields
            ]
            add(
                name,
                "set",
                3.4,
                dict(
                    mode="manual",
                    assignments={"assignments": assignments},
                    includeOtherFields=True,
                    options={},
                ),
            )
        elif node[0] == "if":
            cond = translate(node[2], "n8n")
            add(
                name,
                "if",
                1,
                dict(
                    conditions={
                        "boolean": [
                            dict(
                                value1="={{ ("
                                + cond
                                + ") != 0 && $runIndex < "
                                + str(LIMIT - 1)
                                + " }}",
                                operation="equal",
                                value2=True,
                            )
                        ]
                    }
                ),
            )
        else:
            add(name, "noOp", 1, {})
        if node[0] == "sink":
            edges(f"N{index-1}", f"N{plan[-2][3]}", name)
        else:
            edges(f"N{index-1}", name)
    return dict(
        id="numericDocs",
        name="numericDocs",
        nodes=nodes,
        connections=links,
        active=False,
        settings={"executionOrder": "v1"},
    )


def rapidminer_graph(plan, data, translate=native_expr):
    root = E.Element("process", version="10.1.000")
    outer = E.SubElement(operator(root, "process", "Process", 0, 0), "process")
    init = operator(outer, "set_macros", "Initialize", 40, 30)

    def params(group, key, pairs):
        block = E.SubElement(group, "list", key=key)
        for k, v in pairs:
            param(block, k, v)

    params(init, "macros", [("agent_" + k, v) for k, v in initial(data).items()])
    fixed = plan[1][2] == "count"
    loop = operator(outer, "loop" if fixed else "loop_until", "Repeat", 250, 30)
    options = (
        {"iterations": "%{agent_n}"}
        if fixed
        else dict(
            condition_on_data="true",
            condition_on_performance="false",
            condition_before="false",
            min_examples=1,
            max_examples=1,
            min_attributes=1,
            max_attributes=20,
            max_iterations=LIMIT,
        )
    )
    for k, v in options.items():
        param(loop, k, v)
    inner = E.SubElement(loop, "process")
    emit = operator(inner, "generate_data_user_specification", "Body", 40, 30)
    # The existing native result reader exports its two numeric columns as K and score.
    params(
        emit,
        "attribute_values",
        zip(("K", "score"), [translate(x, "rapidminer") for x in plan[2][2:]]),
    )
    parent, port = "Body", "output"
    for i, node in enumerate(plan[3:-2], 3):
        name = f"N{i}"
        if node[0] == "macro":
            op = operator(inner, "generate_macro", name, 100 * i, 30)
            params(
                op,
                "function_descriptions",
                [("agent_" + node[2], translate(node[3], "rapidminer"))],
            )
            connect(inner, parent, port, name, "through 1")
            parent, port = name, "through 1"
        else:
            op = operator(inner, "filter_examples", name, 100 * i, 30)
            param(op, "condition_class", "expression")
            param(
                op,
                "parameter_expression",
                "(" + translate(node[2], "rapidminer") + ") != 0",
            )
            connect(inner, parent, port, name, "example set input")
            connect(inner, name, "example set output", None, "example set")
            parent, port = name, "original"
    connect(inner, parent, port, None, "output 1")
    connect(outer, "Initialize", "through 1", "Repeat", "input 1")
    connect(outer, "Repeat", "output 1", None, "result 1")
    E.indent(root)
    return E.tostring(root, encoding="utf-8", xml_declaration=True)


def execute(plan, system, data, folder, render=expression, translate=native_expr):
    validate(plan, system, render)
    # Docker Desktop does not accept the Win32 extended-length prefix as a bind source.
    folder = Path(folder).absolute()
    folder.mkdir(parents=True, exist_ok=True)
    cmd = ["docker", "run", "--rm", "--network", "none"]
    if system == "rapidminer":
        (folder / "workflow.rmp").write_bytes(rapidminer_graph(plan, data, translate))
        cmd += [
            "-v",
            str(folder) + ":/case",
            RAPIDMINER,
            "/case/workflow.rmp",
            "/case/output.json",
        ]
    else:
        dump(folder / "workflow.json", n8n_graph(plan, data, translate))
        cmd += [
            "-v",
            str(folder / "workflow.json") + ":/case.json:ro",
            "-e",
            "N8N_DIAGNOSTICS_ENABLED=false",
            "--entrypoint",
            "sh",
            N8N,
            "-ec",
            "n8n import:workflow --input=/case.json >&2; exec n8n execute --id numericDocs --rawOutput",
        ]
    res = subprocess.run(
        cmd, capture_output=True, timeout=180, encoding="utf-8", errors="replace"
    )
    (folder / "engine.log").write_text(res.stdout + "\n" + res.stderr, encoding="utf-8")
    if res.returncode:
        raise RuntimeError(f"{system} engine failed: {folder}")
    if system == "rapidminer":
        outcome = json.loads((folder / "output.json").read_text())
        if outcome["iterations"] != len(outcome["rows"]):
            raise ValueError("result collection lost rows")
        return [[row["K"], row["score"]] for row in outcome["rows"]]
    raw, _ = json.JSONDecoder().raw_decode(res.stdout[res.stdout.index("{\n") :])
    if raw["status"] != "success":
        raise ValueError("n8n execution did not succeed")
    sink = raw["data"]["resultData"]["runData"][f"N{len(plan)-1}"]
    if len(sink) != 1:
        raise ValueError("expected a single terminal item")
    return sink[0]["data"]["main"][0][0]["json"]["rows"]
