"""Prespecified numeric prompt variants for the two additional systems."""

import json
from extra_systems import prompt, preview
from protocol import PUBLIC
from worked_example import ROW_NUMBERING

CONDITIONS = (
    "documentation",
    "worked_example",
    "wiring_only",
    "wiring_timing",
    "wiring_rules",
    "end_ports",
    "assignment_format",
    "row_numbering",
    "expression_strings",
    "feedback_filter",
    "flag_source",
    "required_connections",
    "filtered_updates",
    "wiring_check",
)
WORKED = {
    "n8n": [
        ["input"],
        ["append", 0, "x", "y"],
        ["set", 1, [["i", "i+1"]]],
        ["if", 2, "i < 2", 1],
        ["sink", 3],
    ],
    "rapidminer": [
        ["input"],
        ["loop", 0, "until"],
        ["row", 1, "x", "y"],
        ["macro", 2, "i", "i+1"],
        ["stop", 3, "i >= 2"],
        ["end", 4],
        ["sink", 5],
    ],
}
WIRING = {
    "n8n": "INPUT -> [SET nodes as needed: ?] -> APPEND (two output expressions: ?) -> [SET nodes as needed: ?] -> IF (test: ?). IF true feeds a selected earlier body node; IF false leads to SINK.",
    "rapidminer": "INPUT -> LOOP (mode: ?) -> ROW (two output expressions: ?) -> [MACRO nodes as needed: ?] -> [STOP if using until: ?] -> END -> SINK.",
}
TIMING = {
    "n8n": "APPEND evaluates both fields on its incoming item, appends the pair, and keeps the numeric fields. All assignments in a single SET read the incoming item; a later SET reads the updated fields. IF reads the item reaching it.",
    "rapidminer": "ROW constructs the output pair from current macros once per body execution. Each MACRO changes one value before downstream operators run. STOP tests its expression after preceding macro updates. The last iteration's row is retained.",
}
RULES = "Use the declared scratch fields i, u, v and flag, initially zero. Node indexes start at zero; a source is the node immediately preceding its consumer."
PORTS = {
    "n8n": "APPEND determines the collected pairs. A true IF sends its input to the chosen earlier body node, a false IF sends it to the sink. SINK reads IF.",
    "rapidminer": "The original row from STOP is collected even when the condition port receives a matching row and terminates the loop. END returns the result collection; SINK reads END.",
}
ASSIGN = {
    "n8n": "Each SET assignment contains a declared field and one JSON expression string, including for numeric constants. Temporary values use declared scratch fields.",
    "rapidminer": "Each MACRO takes a declared field and one JSON expression string, including for numeric constants. Temporary values use declared scratch fields.",
}
STRINGS = {
    "n8n": "The two APPEND expressions and the IF test are individual plain JSON strings in their argument positions.",
    "rapidminer": "The two ROW expressions and the STOP test are individual plain JSON strings in their argument positions.",
}
FILTER = {
    "n8n": "IF tests the current item to choose feedback or exit. If a flag implements that decision, compute it from the state required by the decision before IF.",
    "rapidminer": "In until mode the STOP expression tests the current macros. If a flag implements the stop decision, compute it from the required state before the filter.",
}
SOURCE = {
    "n8n": "IF reads the preceding node's item. A flag read by IF must already have been set on that item.",
    "rapidminer": "STOP reads the row passed from the preceding body node and the current macro values. A flag used by its expression must already be set.",
}
CONNECTION = {
    "n8n": "Include IF with a valid earlier feedback target and connect SINK to IF.",
    "rapidminer": "Include STOP at the end of an until body, connect END to STOP, and SINK to END. A count loop omits STOP.",
}
POLARITY = {
    "n8n": "True means continue at the feedback target, false means exit to SINK. SET nodes at the feedback target run on the returning item.",
    "rapidminer": "True means stop after retaining the row, false means continue. Macro updates needed before the next ROW take effect in the current body.",
}
CHECK = {
    "n8n": "Before submitting, check that IF reads the preceding item, its true target is an earlier body node, and the sink reads IF. Correct any wiring errors.",
    "rapidminer": "Before submitting, check the body sources, that an until loop's STOP precedes END, and that SINK reads END. Correct any wiring errors.",
}


def condition_prompt(system, task, condition):
    base = prompt(system, task)
    index = CONDITIONS.index(condition)
    if index == 0:
        return base
    if index == 1:
        lines = [
            "Worked example on a DIFFERENT task: emit the unmodified input pair exactly twice. One valid complete graph is "
            + json.dumps(WORKED[system])
            + ". Your task follows. Construct your own graph."
        ]
    else:
        additions = [
            WIRING[system],
            TIMING[system],
            RULES,
            PORTS[system],
            ASSIGN[system],
            ROW_NUMBERING,
            STRINGS[system],
            FILTER[system],
            SOURCE[system],
            CONNECTION[system],
            POLARITY[system],
            CHECK[system],
        ]
        lines = additions[: index - 1]
    return base.replace("\n\nTask:", "\n" + "\n".join(lines) + "\n\nTask:")


if __name__ == "__main__":
    for sys in WORKED:
        assert preview(WORKED[sys], sys, PUBLIC) == [[2, 1], [2, 1]]
