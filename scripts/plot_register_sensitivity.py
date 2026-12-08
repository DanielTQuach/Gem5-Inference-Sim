#!/usr/bin/env python3
"""Summarize and plot the physical register sensitivity sweep.

Reads results/register-sensitivity/<precision>_<class><count>/stats.txt and
writes summary.csv plus cycles, IPC, and rename-stall charts.
"""

import argparse
import csv
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RUN_NAME = re.compile(
    r"^(?P<precision>fp32|int8)_(?P<reg_class>int|fp)(?P<count>\d+)$"
)
PRECISIONS = ["fp32", "int8"]
LABELS = {"fp32": "FP32", "int8": "INT8"}
CLASSES = ["int", "fp"]
CLASS_TITLES = {
    "int": "Integer registers (FP fixed at 256)",
    "fp": "Floating-point registers (int fixed at 256)",
}

METRICS = {
    "sim_insts": [r"^simInsts$"],
    "num_cycles": [r"processor\..*core\.numCycles$"],
    "full_registers": [r"rename\.fullRegistersEvents$"],
    "rob_full": [r"rename\.ROBFullEvents$"],
    "iq_full": [r"rename\.IQFullEvents$"],
}

CHARTS = [
    ("cycles.png", "num_cycles", "Execution cycles", "Execution cycles"),
    ("ipc.png", "ipc", "IPC", "Instructions per cycle"),
    ("full_registers.png", "full_registers", "Rename stalls", "Register-file full events"),
]


def read_stats(path):
    """Return the last statistics dump in a gem5 stats.txt as a dict."""
    blocks = []
    current = None
    for line in path.read_text(errors="replace").splitlines():
        if "Begin Simulation Statistics" in line:
            current = {}
            blocks.append(current)
            continue
        if current is None or not line.strip() or line.startswith("-"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            current[parts[0]] = float(parts[1])
        except ValueError:
            pass
    if not blocks:
        raise ValueError(f"No statistics found in {path}")
    return blocks[-1]


def find_metric(stats, patterns):
    for pattern in patterns:
        regex = re.compile(pattern)
        for name, value in stats.items():
            if regex.search(name):
                return value
    return math.nan


def collect(results_dir):
    rows = []
    for run_dir in sorted(results_dir.iterdir()):
        match = RUN_NAME.match(run_dir.name)
        stats_path = run_dir / "stats.txt"
        if not match or not stats_path.is_file():
            continue
        stats = read_stats(stats_path)
        row = {
            "precision": match["precision"],
            "reg_class": match["reg_class"],
            "reg_count": int(match["count"]),
        }
        for key, patterns in METRICS.items():
            row[key] = find_metric(stats, patterns)
            if math.isnan(row[key]):
                # gem5 omits a prereq stat when the count is zero.
                if key in ("full_registers", "rob_full", "iq_full"):
                    row[key] = 0.0
                else:
                    print(f"warning: {run_dir.name}: no stat for {key}", file=sys.stderr)
        row["ipc"] = row["sim_insts"] / row["num_cycles"]
        rows.append(row)
    rows.sort(
        key=lambda r: (
            CLASSES.index(r["reg_class"]),
            PRECISIONS.index(r["precision"]),
            r["reg_count"],
        )
    )
    return rows


def write_csv(rows, path):
    fields = list(rows[0].keys())
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def plot(rows, key, ylabel, title, path):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), sharey=True)
    for ax, reg_class in zip(axes, CLASSES):
        class_rows = [r for r in rows if r["reg_class"] == reg_class]
        counts = sorted({r["reg_count"] for r in class_rows})
        precisions = [p for p in PRECISIONS if any(r["precision"] == p for r in class_rows)]
        if not counts or not precisions:
            ax.set_visible(False)
            continue
        width = 0.8 / len(precisions)
        x_base = list(range(len(counts)))
        for i, precision in enumerate(precisions):
            offset = (i - (len(precisions) - 1) / 2) * width
            xs, ys = [], []
            for j, count in enumerate(counts):
                for r in class_rows:
                    if r["precision"] == precision and r["reg_count"] == count:
                        xs.append(j + offset)
                        ys.append(r[key])
            bars = ax.bar(xs, ys, width=width, label=LABELS[precision], color=f"C{i}")
            ax.bar_label(bars, fmt="%.4g", fontsize=7, padding=2)
        ax.set_xticks(x_base)
        ax.set_xticklabels([str(c) for c in counts])
        ax.set_xlabel("Physical registers")
        ax.set_title(CLASS_TITLES[reg_class])
        ax.margins(y=0.18)
        ax.legend(loc="best")
    axes[0].set_ylabel(ylabel)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=REPO / "results" / "register-sensitivity",
        help="sweep output directory (default: results/register-sensitivity)",
    )
    args = parser.parse_args()

    if not args.results.is_dir():
        sys.exit(f"No results at {args.results}. Run scripts/run-register-sweep.sh first.")
    rows = collect(args.results)
    if not rows:
        sys.exit(f"No <precision>_<class><count>/stats.txt runs under {args.results}")

    write_csv(rows, args.results / "summary.csv")
    print(f"Wrote {args.results / 'summary.csv'}")
    for filename, key, ylabel, title in CHARTS:
        plot(rows, key, ylabel, title, args.results / filename)
        print(f"Wrote {args.results / filename}")


if __name__ == "__main__":
    main()
