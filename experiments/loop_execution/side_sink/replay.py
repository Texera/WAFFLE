"""Prepare or verify the single-host Figure 18 replay."""
import argparse
import json
import os
from pathlib import Path
import shutil
import time

HERE = Path(__file__).resolve().parent


def record(filename, event, iterations):
    """Called by the workflow's Python workers on the same host."""
    row = dict(event=event, iterations=iterations, monotonic_ns=time.monotonic_ns(), pid=os.getpid())
    with open(filename, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(row) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def prepare(destination, region_limit):
    destination.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(HERE / "points.csv", destination / "points.csv")
    workflow = json.loads((HERE / "workflow.template.json").read_text(encoding="utf-8"))
    paths = {"{OBSERVER_PATH}": HERE / "replay.py", "{POINTS_PATH}": destination / "points.csv",
             "{EVENTS_PATH}": destination / "worker-events.jsonl"}
    for op in workflow["operators"]:
        properties = op["operatorProperties"]
        for key, value in properties.items():
            if isinstance(value, str):
                for marker, path in paths.items():
                    value = value.replace(marker, repr(path.as_posix()))
                properties[key] = value
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    manifest["max_concurrent_regions"] = region_limit
    for name, data in [("workflow", workflow), ("manifest", manifest)]:
        (destination / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def verify(destination):
    def records(name):
        return [json.loads(line) for line in (destination / name).read_text(encoding="utf-8").splitlines()]

    events = records("worker-events.jsonl")

    def stamps(event, turns):
        matched = [row for row in events if row["event"] == event]
        if [row["iterations"] for row in matched] != turns:
            raise ValueError(f"{event}: expected {turns}, got {[row['iterations'] for row in matched]}")
        return [row["monotonic_ns"] for row in matched]

    first_write, final_write = stamps("SideSink_rows", [[1], [2]])
    _, restart = stamps("loop_start_provide", [[1], [2]])
    report_open, = stamps("Report_open", [[]])
    if first_write >= restart or final_write >= report_open:
        raise ValueError("The side sink must write before the next LoopStart and before Report opens.")
    stamps("continue", [[1]])
    stamps("stop", [[2]])
    native, = records("native.jsonl")
    if sorted(native["rows"], key=lambda row: row["K"]) != [{"K": 1, "score": 0}, {"K": 2, "score": 0}]:
        raise ValueError(f"Unexpected Report rows: {native['rows']}")
    print(f"Execution {native['execution_id']}: both writes in order, both Report rows verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    setup = commands.add_parser("prepare")
    setup.add_argument("destination", type=Path)
    setup.add_argument("--regions", type=int, choices=(1, 4), required=True)
    check = commands.add_parser("verify")
    check.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.destination.resolve(), args.regions)
    else:
        verify(args.destination.resolve())
