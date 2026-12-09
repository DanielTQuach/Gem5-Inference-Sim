#!/usr/bin/env python3
"""Summarize and plot the hardware-software L1D interaction sweep.

Reads results/hw-sw-cache/<precision>_l1d<size>/stats.txt. Uses the first
statistics dump (inference ROI after m5_dump_stats). Writes summary.csv,
absolute metric charts, and a sensitivity chart normalized to each
precision's 16 KiB run.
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
RUN_NAME = re.compile(r"^(?P<precision>fp32|int8)_l1d(?P<size>\d+)KiB$")

WEIGHT_KIB = {"fp32": 35328 / 1024, "int8": 8832 / 1024}
PRECISIONS = ["fp32", "int8"]
LABELS = {"fp32": "FP32", "int8": "INT8"}

METRICS = {
    "sim_ticks": [r"^simTicks$"],
    "sim_freq": [r"^simFreq$"],
    "sim_insts": [r"^simInsts$"],
    "num_cycles": [r"processor\..*core\.numCycles$"],
    "l1d_accesses": [r"l1d[^.]*\.overallAccesses::total$"],
    "l1d_misses": [r"l1d[^.]*\.overallMisses::total$"],
    "l1d_miss_rate": [r"l1d[^.]*\.overallMissRate::total$"],
    "l2_accesses": [r"l2[-_]?cache[^.]*\.overallAccesses::total$"],
    "l2_misses": [r"l2[-_]?cache[^.]*\.overallMisses::total$"],
    "dram_reads": [
        r"memory\..*mem_ctrl[^.]*\.readReqs$",
        r"memory\..*\.readReqs$",
        r"memory\..*dram\.numReads::total$",
    ],
}

CHARTS = [
    ("cycles.png", "num_cycles", "Execution cycles", "Execution cycles"),
    ("ipc.png", "ipc", "IPC", "Instructions per cycle"),
    ("l1d_misses.png", "l1d_misses", "L1D misses", "L1 data cache misses"),
    ("l2_accesses.png", "l2_accesses", "L2 accesses", "Accesses reaching L2"),
]

SENSITIVITY_METRICS = [
    ("Cycles", "num_cycles"),
    ("L1D misses", "l1d_misses"),
    ("L2 accesses", "l2_accesses"),
]


def read_stats_blocks(path):
    """Return every statistics dump in a gem5 stats.txt as a list of dicts."""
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
    return blocks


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
        blocks = read_stats_blocks(stats_path)
        stats = blocks[0]
        row = {
            "precision": match["precision"],
            "l1d_kib": int(match["size"]),
            "dumps": len(blocks),
        }
        for key, patterns in METRICS.items():
            row[key] = find_metric(stats, patterns)
            if math.isnan(row[key]):
                print(f"warning: {run_dir.name}: no stat for {key}", file=sys.stderr)
        row["sim_us"] = row["sim_ticks"] / row["sim_freq"] * 1e6
        row["ipc"] = row["sim_insts"] / row["num_cycles"]
        row["l1d_miss_rate_pct"] = row["l1d_miss_rate"] * 100
        rows.append(row)
    rows.sort(key=lambda r: (PRECISIONS.index(r["precision"]), r["l1d_kib"]))
    return rows


def write_csv(rows, path):
    fields = [
        "precision",
        "l1d_kib",
        "sim_us",
        "num_cycles",
        "sim_insts",
        "ipc",
        "l1d_accesses",
        "l1d_misses",
        "l1d_miss_rate_pct",
        "l2_accesses",
        "l2_misses",
        "dram_reads",
    ]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in fields})


def add_weight_lines(ax):
    for i, precision in enumerate(PRECISIONS):
        kib = WEIGHT_KIB[precision]
        ax.axvline(math.log2(kib), color=f"C{i}", linestyle="--", linewidth=1, zorder=0)
        ax.annotate(
            f"{LABELS[precision]} weights\n{kib:.1f} KiB",
            xy=(math.log2(kib), 1),
            xycoords=("data", "axes fraction"),
            xytext=(4, -4),
            textcoords="offset points",
            va="top",
            fontsize=8,
            color=f"C{i}",
        )


def plot_absolute(rows, key, ylabel, title, path):
    sizes = sorted({r["l1d_kib"] for r in rows})
    precisions = [p for p in PRECISIONS if any(r["precision"] == p for r in rows)]
    width = 0.8 / len(precisions)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for i, precision in enumerate(precisions):
        offset = (i - (len(precisions) - 1) / 2) * width
        xs, ys = [], []
        for size in sizes:
            for r in rows:
                if r["precision"] == precision and r["l1d_kib"] == size:
                    xs.append(math.log2(size) + offset)
                    ys.append(r[key])
        bars = ax.bar(xs, ys, width=width, label=LABELS[precision], color=f"C{i}")
        ax.bar_label(bars, fmt="%.4g", fontsize=8, padding=2)

    add_weight_lines(ax)
    lo = min([math.log2(s) for s in sizes] + [math.log2(k) for k in WEIGHT_KIB.values()])
    hi = max(math.log2(s) for s in sizes)
    ax.set_xlim(lo - 0.6, hi + 0.6)
    ax.set_xticks([math.log2(s) for s in sizes])
    ax.set_xticklabels([f"{s} KiB" for s in sizes])
    ax.set_xlabel("L1 data cache capacity")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.margins(y=0.15)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_sensitivity(rows, path):
    """Normalize each precision to its own 16 KiB value."""
    sizes = sorted({r["l1d_kib"] for r in rows})
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.2), sharex=True)
    for ax, (label, key) in zip(axes, SENSITIVITY_METRICS):
        for i, precision in enumerate(PRECISIONS):
            base = next(
                (r[key] for r in rows if r["precision"] == precision and r["l1d_kib"] == 16),
                None,
            )
            if base is None or base == 0:
                continue
            xs, ys = [], []
            for size in sizes:
                for r in rows:
                    if r["precision"] == precision and r["l1d_kib"] == size:
                        xs.append(math.log2(size))
                        ys.append(r[key] / base)
            ax.plot(xs, ys, marker="o", label=LABELS[precision], color=f"C{i}")
            for x, y in zip(xs, ys):
                ax.annotate(f"{y:.3f}", (x, y), textcoords="offset points",
                            xytext=(0, 6), ha="center", fontsize=7)
        ax.axhline(1.0, color="0.5", linestyle=":", linewidth=1)
        add_weight_lines(ax)
        ax.set_xticks([math.log2(s) for s in sizes])
        ax.set_xticklabels([f"{s}" for s in sizes])
        ax.set_xlabel("L1D (KiB)")
        ax.set_ylabel(f"{label} / {label} @ 16 KiB")
        ax.set_title(label)
        ax.legend(loc="best", fontsize=8)
        ax.margins(y=0.2)
    fig.suptitle("Sensitivity to L1D capacity (normalized to 16 KiB)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=REPO / "results" / "hw-sw-cache",
        help="sweep output directory (default: results/hw-sw-cache)",
    )
    args = parser.parse_args()

    if not args.results.is_dir():
        sys.exit(f"No results at {args.results}. Run scripts/run-hw-sw-cache.sh first.")
    rows = collect(args.results)
    if not rows:
        sys.exit(f"No <precision>_l1d<size>KiB/stats.txt runs under {args.results}")

    for row in rows:
        print(
            f"{row['precision']}_l1d{row['l1d_kib']}KiB: "
            f"{row['dumps']} dump(s), {row['sim_insts']:.0f} insts, "
            f"{row['num_cycles']:.0f} cycles"
        )

    write_csv(rows, args.results / "summary.csv")
    print(f"Wrote {args.results / 'summary.csv'}")
    for filename, key, ylabel, title in CHARTS:
        plot_absolute(rows, key, ylabel, title, args.results / filename)
        print(f"Wrote {args.results / filename}")
    plot_sensitivity(rows, args.results / "sensitivity.png")
    print(f"Wrote {args.results / 'sensitivity.png'}")


if __name__ == "__main__":
    main()
