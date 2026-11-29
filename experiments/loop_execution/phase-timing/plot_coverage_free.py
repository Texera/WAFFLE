"""Plot verified coverage-free workflow latencies and the existing 20K phase capture."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Patch
import numpy as np

COLORS = {"loop": ("#88baf0", "#204a88", None), "copies": ("#fbd391", "#8a550e", "\\")}


def medians(rows):
    return {strategy: [median(v), min(v), max(v)] for strategy, v in rows.items()}


def label(ax, x, y, value, dx=0):
    ax.annotate(value, (x, y), (dx, 3), textcoords="offset points", ha="center",
                va="bottom", fontsize=6.5, color="#18202c")


def main(directory, phase, output):
    with (directory / "measurements.csv").open(newline="") as stream:
        records = list(csv.DictReader(stream))
    groups = {}
    for points in (200, 2000):
        for count in (1, 4, 8):
            times = {}
            for strategy in COLORS:
                times[strategy] = [int(r["execution_ns"]) / 1e9 for r in records
                                   if r["case"] == f"n{points}-i{count}" and
                                   r["strategy"] == strategy and r["warmup"] == "False"]
                assert len(times[strategy]) == 5
            groups[points, count] = medians(times)
    with (phase / "phase-times.csv").open(newline="") as stream:
        large = [r for r in csv.DictReader(stream) if r["warmup"].lower() == "false"]
    times = {s: [float(r["wall_s"]) for r in large if r["strategy"] == s] for s in COLORS}
    assert all(len(values) == 5 for values in times.values())
    groups[20000, 1] = medians(times)
    breakdown = json.loads((phase / "phase-summary.json").read_text())
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.4, "pdf.fonttype": 42,
                         "hatch.linewidth": .45, "axes.linewidth": .7})
    fig, axs = plt.subplots(1, 4, figsize=(7.05, 1.96), gridspec_kw={"width_ratios": [3, 3, 1.65, 3.45]})
    fig.subplots_adjust(left=.059, right=.99, bottom=.32, top=.88, wspace=.18)
    upper = max(v[2] for value in groups.values() for v in value.values()) * 1.23
    for panel, (points, counts) in enumerate(((200, (1,4,8)), (2000, (1,4,8)), (20000, (1,)))):
        ax = axs[panel]
        for x, count in enumerate(counts):
            shape = groups[points, count]
            for strategy, offset in (("loop", -.18), ("copies", .18)):
                m, lo, hi = shape[strategy]
                face, edge, hatch = COLORS[strategy]
                ax.bar(x+offset, m, width=.36, color=face, edgecolor=edge, hatch=hatch,
                       linewidth=.55, zorder=2)
                ax.errorbar(x+offset, m, yerr=[[m-lo],[hi-m]], fmt="none", color="#333",
                            elinewidth=.6, capsize=1.5, capthick=.6, zorder=3)
            ratio = shape["loop"][0] / shape["copies"][0]
            label(ax, x, max(s[2] for s in shape.values()), f"{ratio:.1f}×")
        ax.set_xticks(range(len(counts)), counts)
        ax.set_xlim(-.6, len(counts)-.4)
        ax.set_ylim(0, upper)
        ax.set_title(f"({chr(97+panel)}) {points:,} tuples", loc="left", fontsize=7.5, weight="bold", pad=3)
        ax.set_xlabel("Number of $K$ values" if panel < 2 else "# of $K$", fontsize=7.2, labelpad=1)
        if panel:
            ax.tick_params(labelleft=False)
        else:
            ax.set_ylabel("Execution time (s)", labelpad=2)
    ax=axs[3]
    keys=["startup_s", "materialization_s", "outside_s", "wall_s"]
    for strategy, offset in (("loop",-.18),("copies",.18)):
        face,edge,hatch=COLORS[strategy]
        series=[breakdown[strategy][k] for k in keys]
        xs=np.arange(4)+offset
        ax.bar(xs,series,width=.36,color=face,edgecolor=edge,hatch=hatch,linewidth=.55,zorder=2)
        for x,y in zip(xs,series):
            label(ax,x,y,f"{y:.1f}", -1 if strategy=="loop" else 1)
    ax.axvline(2.5,color=".55",lw=.5,ls=":")
    ax.set_xticks(range(4),["Worker\nstartup","Table\nwrites","Other\ntime","Total\ntime"])
    ax.set_title("(d) 20,000-tuple breakdown",loc="left",fontsize=7.5,weight="bold",pad=3)
    ax.set_ylim(0,36); ax.set_yticks([0,10,20,30]);ax.set_ylabel("Median time (s)",labelpad=1)
    ax.yaxis.set_label_position("right");ax.yaxis.tick_right()
    fig.subplots_adjust(right=.94)
    for axis in axs:
        axis.grid(axis="y",color="#d6dbe0",ls="--",lw=.45)
        axis.set_axisbelow(True);axis.tick_params(labelsize=6.7,pad=1.5,direction="in",length=2)
    handles=[Patch(facecolor=face,edgecolor=edge,hatch=hatch,linewidth=.55)
             for face,edge,hatch in COLORS.values()]
    fig.legend(handles,["WAFFLE LoopBlock (dynamic)","Static Unrolling (fixed-count baseline)"],
               loc="lower center",ncol=2,frameon=False,fontsize=7.2,bbox_to_anchor=(.50,-.012))
    fig.savefig(output,bbox_inches="tight",pad_inches=.025,metadata={"CreationDate": None,"ModDate": None})
    plt.close(fig)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("small_summary",type=Path)
    parser.add_argument("large_phase_capture",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    main(args.small_summary,args.large_phase_capture,args.output)
