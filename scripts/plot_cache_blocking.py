#!/usr/bin/env python3
"""Compare unblocked vs tiled FP32 cache-blocking runs.

Reads results/cache-blocking/{noblock,tile8,tile16}/stats.txt and run.log.
Uses the first statistics dump (inference ROI). Checks that tiled logits
match the unblocked reference within tolerance, then writes CSVs and charts.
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
VARIANTS = ["noblock", "tile8", "tile16"]
LABELS = {"noblock": "Unblocked", "tile8": "Tile 8x8", "tile16": "Tile 16x16"}
SAMPLE = re.compile(r"^sample\s+(\d+)\s+pred\s+(\d+)\s+logits\s+(.+)$")
MEAN_ABS_ERR_LIMIT = 1e-4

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


def read_stats_blocks(path):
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


def parse_log(path):
    samples = {}
    for line in path.read_text(errors="replace").splitlines():
        match = SAMPLE.match(line)
        if not match:
            continue
        idx = int(match.group(1))
        pred = int(match.group(2))
        logits = [float(v) for v in match.group(3).split()]
        samples[idx] = (pred, logits)
    return samples


def collect_perf(results_dir):
    rows = []
    for variant in VARIANTS:
        run_dir = results_dir / variant
        stats_path = run_dir / "stats.txt"
        if not stats_path.is_file():
            sys.exit(f"Missing {stats_path}")
        blocks = read_stats_blocks(stats_path)
        stats = blocks[0]
        row = {"variant": variant, "dumps": len(blocks)}
        for key, patterns in METRICS.items():
            row[key] = find_metric(stats, patterns)
            if math.isnan(row[key]):
                print(f"warning: {variant}: no stat for {key}", file=sys.stderr)
        row["sim_us"] = row["sim_ticks"] / row["sim_freq"] * 1e6
        row["ipc"] = row["sim_insts"] / row["num_cycles"]
        row["l1d_miss_rate_pct"] = row["l1d_miss_rate"] * 100
        rows.append(row)
    return rows


def compare_accuracy(results_dir):
    ref = parse_log(results_dir / "noblock" / "run.log")
    if not ref:
        sys.exit("Unblocked run.log has no sample lines")
    rows = []
    for variant in ("tile8", "tile16"):
        cur = parse_log(results_dir / variant / "run.log")
        if set(cur) != set(ref):
            sys.exit(f"{variant}: sample indices do not match noblock")
        agree = 0
        abs_errs = []
        for idx in sorted(ref):
            p_ref, l_ref = ref[idx]
            p_cur, l_cur = cur[idx]
            if p_ref == p_cur:
                agree += 1
            for a, b in zip(l_ref, l_cur):
                abs_errs.append(abs(a - b))
        mean_err = sum(abs_errs) / len(abs_errs)
        max_err = max(abs_errs)
        row = {
            "variant": variant,
            "samples": len(ref),
            "agree": agree,
            "top1_agreement": agree / len(ref),
            "mean_abs_err": mean_err,
            "max_abs_err": max_err,
        }
        rows.append(row)
        if agree != len(ref):
            sys.exit(
                f"{variant}: top-1 agreement {agree}/{len(ref)} "
                f"(require 100%)"
            )
        if mean_err > MEAN_ABS_ERR_LIMIT:
            sys.exit(
                f"{variant}: mean abs logit error {mean_err} "
                f"exceeds {MEAN_ABS_ERR_LIMIT}"
            )
    return rows


def write_summary(rows, path):
    fields = [
        "variant",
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


def write_accuracy(rows, path):
    fields = [
        "variant",
        "samples",
        "agree",
        "top1_agreement",
        "mean_abs_err",
        "max_abs_err",
    ]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in fields})


def plot_cycles(rows, path):
    labels = [LABELS[r["variant"]] for r in rows]
    cycles = [r["num_cycles"] for r in rows]
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    bars = ax.bar(labels, cycles, color=["C0", "C1", "C2"])
    ax.bar_label(bars, fmt="%.4g", fontsize=8, padding=2)
    ax.set_ylabel("Execution cycles")
    ax.set_title("Cache blocking: execution cycles (ROI)")
    ax.margins(y=0.15)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_cache(rows, path):
    metrics = [
        ("L1D accesses", "l1d_accesses"),
        ("L1D misses", "l1d_misses"),
        ("L2 accesses", "l2_accesses"),
        ("DRAM reads", "dram_reads"),
    ]
    x = list(range(len(metrics)))
    width = 0.25
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    for i, row in enumerate(rows):
        heights = [row[k] for _, k in metrics]
        bars = ax.bar(
            [v + (i - 1) * width for v in x],
            heights,
            width=width,
            label=LABELS[row["variant"]],
            color=f"C{i}",
        )
        ax.bar_label(bars, fmt="%.4g", fontsize=7, padding=2)
    ax.set_xticks(x)
    ax.set_xticklabels([m[0] for m in metrics])
    ax.set_ylabel("Count")
    ax.set_title("Cache blocking: cache and DRAM traffic (ROI)")
    ax.margins(y=0.15)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=REPO / "results" / "cache-blocking",
        help="sweep output directory (default: results/cache-blocking)",
    )
    args = parser.parse_args()

    if not args.results.is_dir():
        sys.exit(f"No results at {args.results}. Run scripts/run-cache-blocking.sh first.")

    rows = collect_perf(args.results)
    for row in rows:
        print(
            f"{row['variant']}: {row['dumps']} dump(s), "
            f"{row['sim_insts']:.0f} insts, {row['num_cycles']:.0f} cycles"
        )

    acc = compare_accuracy(args.results)
    for row in acc:
        print(
            f"{row['variant']}: agree {row['agree']}/{row['samples']}, "
            f"mean abs err {row['mean_abs_err']:.3e}"
        )

    write_summary(rows, args.results / "summary.csv")
    write_accuracy(acc, args.results / "accuracy.csv")
    plot_cycles(rows, args.results / "cycles.png")
    plot_cache(rows, args.results / "cache.png")
    print(f"Wrote {args.results / 'summary.csv'}")
    print(f"Wrote {args.results / 'accuracy.csv'}")
    print(f"Wrote {args.results / 'cycles.png'}")
    print(f"Wrote {args.results / 'cache.png'}")


if __name__ == "__main__":
    main()
