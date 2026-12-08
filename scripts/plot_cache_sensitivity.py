#!/usr/bin/env python3
"""Summarize and plot the L1 data cache sensitivity sweep.

Reads results/cache-sensitivity/<precision>_l1d<size>/stats.txt, writes
summary.csv, and saves one grouped bar chart per metric next to it.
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

# Weight footprints in KiB: 8832 weights at 4 bytes and at 1 byte.
WEIGHT_KIB = {"fp32": 35328 / 1024, "int8": 8832 / 1024}
PRECISIONS = ["fp32", "int8"]
LABELS = {"fp32": "FP32", "int8": "INT8"}

# gem5 names stats after the SimObject path, which shifts between versions,
# so each metric is matched by pattern. The first match wins.
METRICS = {
    "sim_seconds": [r"^simSeconds$"],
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
    ("exec_time.png", "sim_us", "Simulated time (us)", "Execution time"),
    ("l1d_miss_rate.png", "l1d_miss_rate_pct", "L1D miss rate (%)", "L1 data cache miss rate"),
    ("l2_accesses.png", "l2_accesses", "L2 accesses", "Accesses reaching L2"),
    ("dram_reads.png", "dram_reads", "DRAM read requests", "Main memory reads"),
    ("cpi.png", "cpi", "Cycles per instruction", "CPI"),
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
            "l1d_kib": int(match["size"]),
        }
        for key, patterns in METRICS.items():
            row[key] = find_metric(stats, patterns)
            if math.isnan(row[key]):
                print(f"warning: {run_dir.name}: no stat for {key}", file=sys.stderr)
        # simSeconds is printed with too few digits to separate the runs.
        row["sim_us"] = row["sim_ticks"] / row["sim_freq"] * 1e6
        row["cpi"] = row["num_cycles"] / row["sim_insts"]
        row["l1d_miss_rate_pct"] = row["l1d_miss_rate"] * 100
        rows.append(row)
    rows.sort(key=lambda r: (PRECISIONS.index(r["precision"]), r["l1d_kib"]))
    return rows


def write_csv(rows, path):
    fields = list(rows[0].keys())
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def plot(rows, key, ylabel, title, path):
    sizes = sorted({r["l1d_kib"] for r in rows})
    precisions = [p for p in PRECISIONS if any(r["precision"] == p for r in rows)]
    width = 0.8 / len(precisions)

    # Bars sit at log2(size) so the weight footprints can be marked on the
    # same axis as the cache capacities.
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

    for i, precision in enumerate(precisions):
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

    lo = min([math.log2(s) for s in sizes] + [math.log2(k) for k in WEIGHT_KIB.values()])
    hi = max(math.log2(s) for s in sizes)
    ax.set_xlim(lo - 0.6, hi + 0.6)
    ax.set_xticks([math.log2(s) for s in sizes])
    ax.set_xticklabels([f"{s} KiB" for s in sizes])
    ax.set_xlabel("L1 data cache capacity")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.margins(y=0.15)
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=REPO / "results" / "cache-sensitivity",
        help="sweep output directory (default: results/cache-sensitivity)",
    )
    args = parser.parse_args()

    if not args.results.is_dir():
        sys.exit(f"No results at {args.results}. Run scripts/run-cache-sweep.sh first.")
    rows = collect(args.results)
    if not rows:
        sys.exit(f"No <precision>_l1d<size>KiB/stats.txt runs under {args.results}")

    write_csv(rows, args.results / "summary.csv")
    print(f"Wrote {args.results / 'summary.csv'}")
    for filename, key, ylabel, title in CHARTS:
        plot(rows, key, ylabel, title, args.results / filename)
        print(f"Wrote {args.results / filename}")


if __name__ == "__main__":
    main()
