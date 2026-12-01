"""Documentation-only interfaces for the n8n and RapidMiner numeric runs."""

import ast
import json

from graphs import OPS, evaluate, expression, initial
from protocol import COMMON, FIELDS, LIMIT, PUBLIC, TASKS, oracle

DOCS = {
    "n8n": """Node forms (a single sequence of connected nodes):
["input"] provides the input item with an empty row list.
["set",source,assignments] is Edit Fields. Each [column,"expression"] in assignments reads the same incoming item. The named fields change together; other fields and the row list pass through.
["append",source,"x expression","y expression"] is Edit Fields on the row list. It appends the evaluated pair and preserves all numeric fields.
["if",source,"expression",target] is If. When the expression is true, send the item back to node index target (a previous set or append). When false, send the item onward to the sink.
["sink",if_index] exports the accumulated row list. Every source must be the immediately preceding node. Use one input, append, if and sink, and any number of set nodes. If follows the loop body.""",
    "rapidminer": """Node forms (a single sequence of connected operators):
["input"] initializes named macros from the input fields.
["loop",input,"count"] is Loop with n iterations. ["loop",input,"until"] is Loop Until with a stopping condition evaluated after each iteration. Its body shares macros across iterations.
["row",loop,"x expression","y expression"] is Generate Data by User Specification. It makes one result row per iteration from current macro values; the row then passes through the body.
["macro",source,"column","expression"] is Generate Macro. It updates one named macro and forwards the result row unchanged. Subsequent operators see the new value.
["stop",source,"expression"] is Filter Examples. It forwards the original result row for collection. A true expression also delivers a row to the Loop Until condition port, stopping after this iteration. Use this operator last inside an until loop; omit it for a count loop.
["end",source] closes the body and returns the loop's result collection. ["sink",end] exports the collected pairs. Every source must be the immediately preceding node. Use exactly one input, loop, row, end and sink; macro operators are optional.""",
}


def prompt(system, task):
    return (
        COMMON
        + "\n\n"
        + DOCS[system]
        + "\n\nTask: "
        + TASKS[task]
        + "\nExample input (x,y,n,goal): "
        + str(PUBLIC)
        + "\nRequired output: "
        + json.dumps(oracle(task, PUBLIC))
    )


def validate(plan, system, render=expression):
    if not isinstance(plan, list) or not 4 <= len(plan) <= 64:
        raise ValueError("expected a graph array of 4 to 64 nodes")
    sizes = {"input": 1, "sink": 2}
    sizes.update(
        {"set": 3, "append": 4, "if": 4}
        if system == "n8n"
        else {"loop": 3, "row": 4, "macro": 4, "stop": 3, "end": 2}
    )
    kinds = []
    for i, node in enumerate(plan):
        if (
            not isinstance(node, list)
            or not node
            or not isinstance(node[0], str)
            or len(node) != sizes.get(node[0])
        ):
            raise ValueError(f"node {i}: unsupported node form")
        kind = node[0]
        kinds.append(kind)
        if kind != "input" and (type(node[1]) is not int or node[1] != i - 1):
            raise ValueError(f"node {i}: source must be the preceding node")
        if kind in ("append", "row"):
            for expr in node[2:]:
                render(expr, FIELDS)
        elif kind in ("if", "stop"):
            render(node[2], FIELDS)
        elif kind in ("set", "macro"):
            pairs = node[2] if kind == "set" else [node[2:]]
            if not isinstance(pairs, list):
                raise ValueError("assignments must be a list")
            names = set()
            for pair in pairs:
                if (
                    not isinstance(pair, list)
                    or len(pair) != 2
                    or pair[0] not in FIELDS
                    or pair[0] in names
                ):
                    raise ValueError(
                        "expected [declared field, expression] per assignment with distinct fields"
                    )
                names.add(pair[0])
                render(pair[1], FIELDS)
    if system == "n8n":
        if (
            kinds[:1] != ["input"]
            or kinds[-2:] != ["if", "sink"]
            or kinds.count("append") != 1
            or any(k not in ("append", "set") for k in kinds[1:-2])
        ):
            raise ValueError("expected input, body with one append, if, sink")
        target = plan[-2][3]
        if type(target) is not int or not 1 <= target < len(plan) - 2:
            raise ValueError("If feedback target must be an earlier body node")
    else:
        if (
            kinds[:3] != ["input", "loop", "row"]
            or kinds[-2:] != ["end", "sink"]
            or plan[1][2] not in ("count", "until")
        ):
            raise ValueError("expected input, loop, row, body, end, sink")
        body = kinds[3:-2]
        if plan[1][2] == "until":
            if body[-1:] != ["stop"]:
                raise ValueError("Loop Until requires a final stop filter")
            body = body[:-1]
        if any(k != "macro" for k in body):
            raise ValueError("unexpected operator inside loop")


def preview(plan, system, data, render=expression):
    validate(plan, system, render)
    state, rows = initial(data), []
    if system == "n8n":
        first = 1
        for _ in range(LIMIT):
            for node in plan[first:-2]:
                if node[0] == "set":
                    state.update({k: evaluate(e, state, render) for k, e in node[2]})
                else:
                    rows.append([evaluate(e, state, render) for e in node[2:]])
            if not evaluate(plan[-2][2], state, render):
                break
            first = plan[-2][3]
    else:
        for _ in range(data[2] if plan[1][2] == "count" else LIMIT):
            rows.append([evaluate(e, state, render) for e in plan[2][2:]])
            for node in plan[3:-2]:
                if node[0] == "macro":
                    state[node[2]] = evaluate(node[3], state, render)
                elif evaluate(node[2], state, render):
                    return rows
    return rows


def native_expr(source, system, render=expression, set_call=None):
    """Translate only the expressions approved by the existing benchmark grammar."""
    render(source, FIELDS)
    js = system == "n8n"

    def visit(node):
        if isinstance(node, ast.Call) and set_call is not None:
            return set_call(node.func.id, [visit(a) for a in node.args], system)
        if isinstance(node, ast.Name):
            return "$json." + node.id if js else "parse(%{agent_" + node.id + "})"
        if isinstance(node, ast.Constant):
            return str(int(node.value))
        if isinstance(node, ast.UnaryOp):
            value = visit(node.operand)
            if isinstance(node.op, ast.Not):
                return branch(f"({value} == 0)", "1", "0")
            return "(" + ("-" if isinstance(node.op, ast.USub) else "+") + value + ")"
        if isinstance(node, ast.BinOp):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Mod):
                return (
                    f"((({a} % {b}) + {b}) % {b})"
                    if js
                    else f"mod((mod({a},{b})+{b}),{b})"
                )
            return f"({a} {OPS[type(node.op)]} {b})"
        if isinstance(node, ast.Compare):
            vals = [visit(e) for e in [node.left, *node.comparators]]
            test = " && ".join(
                f"({a} {OPS[type(op)]} {b})"
                for a, op, b in zip(vals, node.ops, vals[1:])
            )
            return branch(test, "1", "0")
        if isinstance(node, ast.IfExp):
            return branch(
                visit(node.test) + " != 0", visit(node.body), visit(node.orelse)
            )
        if isinstance(node, ast.BoolOp):
            vals = [visit(e) for e in node.values]
            result = vals.pop()
            for v in reversed(vals):
                result = (
                    branch(v + " != 0", result, v)
                    if isinstance(node.op, ast.And)
                    else branch(v + " != 0", v, result)
                )
            return result
        raise ValueError("unsupported expression")

    def branch(c, a, b):
        return f"(({c}) ? ({a}) : ({b}))" if js else f"if({c},{a},{b})"

    return visit(ast.parse(source.strip(), mode="eval").body)
