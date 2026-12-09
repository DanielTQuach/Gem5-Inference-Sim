#!/usr/bin/env python3
"""Compare the FP32 and INT8 precision-comparison runs.

Reads results/precision-comparison/{fp32,int8}/stats.txt and run.log.
Uses the first statistics dump, which covers only the inference loop after
m5_reset_stats. Writes comparison.csv, accuracy.csv, and Matplotlib charts.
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
PRECISIONS = ["fp32", "int8"]
LABELS = {"fp32": "FP32", "int8": "INT8"}
SAMPLE = re.compile(
    r"^sample\s+(\d+)\s+pred\s+(\d+)\s+logits\s+(.+)$"
)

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

# Group committedInstType:: suffixes into a few coarse categories.
# Match memory and SIMD before the bare Float* compute classes so
# FloatMemRead / SimdFloatAdd do not land in the wrong bucket.
OP_GROUPS = [
    ("IntAlu", re.compile(r"^IntAlu$")),
    ("IntMult", re.compile(r"^Int(Mult|Div)$")),
    ("MemRead", re.compile(r"^(MemRead|FloatMemRead)$")),
    ("MemWrite", re.compile(r"^(MemWrite|FloatMemWrite)$")),
    ("Simd", re.compile(r"^(Simd|Vector)")),
    ("Float", re.compile(r"^Float")),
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


def op_mix(stats):
    totals = {name: 0.0 for name, _ in OP_GROUPS}
    other = 0.0
    for key, value in stats.items():
        if "committedInstType::" not in key or key.endswith("::total"):
            continue
        suffix = key.rsplit("::", 1)[-1]
        matched = False
        for name, regex in OP_GROUPS:
            if regex.search(suffix):
                totals[name] += value
                matched = True
                break
        if not matched:
            other += value
    totals["Other"] = other
    return totals


def collect_perf(results_dir):
    rows = []
    for precision in PRECISIONS:
        run_dir = results_dir / precision
        stats_path = run_dir / "stats.txt"
        if not stats_path.is_file():
            sys.exit(f"Missing {stats_path}")
        blocks = read_stats_blocks(stats_path)
        # The first dump is the ROI (m5_dump_stats after the inference loop).
        stats = blocks[0]
        row = {"precision": precision}
        for key, patterns in METRICS.items():
            row[key] = find_metric(stats, patterns)
            if math.isnan(row[key]):
                print(f"warning: {precision}: no stat for {key}", file=sys.stderr)
        row["sim_us"] = row["sim_ticks"] / row["sim_freq"] * 1e6
        row["ipc"] = row["sim_insts"] / row["num_cycles"]
        row["l1d_miss_rate_pct"] = row["l1d_miss_rate"] * 100
        row["op_mix"] = op_mix(stats)
        row["dumps"] = len(blocks)
        rows.append(row)
    return rows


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


def collect_accuracy(results_dir):
    fp32 = parse_log(results_dir / "fp32" / "run.log")
    int8 = parse_log(results_dir / "int8" / "run.log")
    if not fp32 or not int8:
        sys.exit("Missing sample lines in one of the run.log files")
    if set(fp32) != set(int8):
        sys.exit("FP32 and INT8 logs have different sample indices")

    agree = 0
    abs_errs = []
    pairs = []
    for idx in sorted(fp32):
        p_fp, l_fp = fp32[idx]
        p_i8, l_i8 = int8[idx]
        if p_fp == p_i8:
            agree += 1
        for a, b in zip(l_fp, l_i8):
            abs_errs.append(abs(a - b))
            pairs.append((a, b))

    flat_fp = [v for _, logits in fp32.values() for v in logits]
    logit_range = max(flat_fp) - min(flat_fp)
    return {
        "samples": len(fp32),
        "agree": agree,
        "top1_agreement": agree / len(fp32),
        "mean_abs_err": sum(abs_errs) / len(abs_errs),
        "max_abs_err": max(abs_errs),
        "rel_err": (sum(abs_errs) / len(abs_errs)) / logit_range if logit_range else math.nan,
        "logit_range": logit_range,
        "pairs": pairs,
        "fp32": fp32,
        "int8": int8,
    }


def write_comparison_csv(rows, path):
    fields = [
        "precision",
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


def write_accuracy_csv(acc, path):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "samples",
                "agree",
                "top1_agreement",
                "mean_abs_err",
                "max_abs_err",
                "rel_err",
                "logit_range",
            ],
        )
        writer.writeheader()
        writer.writerow({k: acc[k] for k in writer.fieldnames})


def plot_performance(rows, path):
    by = {r["precision"]: r for r in rows}
    fp32 = by["fp32"]
    int8 = by["int8"]
    metrics = [
        ("Cycles", "num_cycles"),
        ("Runtime", "sim_us"),
        ("Instructions", "sim_insts"),
        ("IPC", "ipc"),
        ("L1D misses", "l1d_misses"),
        ("L2 accesses", "l2_accesses"),
    ]
    labels = [m[0] for m in metrics]
    ratios = [int8[k] / fp32[k] for _, k in metrics]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, ratios, color="C1")
    ax.axhline(1.0, color="C0", linestyle="--", linewidth=1, label="FP32 = 1.0")
    ax.bar_label(bars, fmt="%.3f", fontsize=8, padding=2)
    ax.set_ylabel("INT8 / FP32")
    ax.set_title("INT8 relative to FP32 (inference ROI)")
    ax.margins(y=0.15)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_instruction_mix(rows, path):
    groups = [name for name, _ in OP_GROUPS] + ["Other"]
    x = list(range(len(PRECISIONS)))
    bottoms = [0.0] * len(PRECISIONS)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for i, group in enumerate(groups):
        heights = [next(r for r in rows if r["precision"] == p)["op_mix"][group] for p in PRECISIONS]
        if sum(heights) == 0:
            continue
        ax.bar(x, heights, bottom=bottoms, label=group, color=f"C{i}")
        bottoms = [b + h for b, h in zip(bottoms, heights)]
    ax.set_xticks(x)
    ax.set_xticklabels([LABELS[p] for p in PRECISIONS])
    ax.set_ylabel("Committed instructions")
    ax.set_title("Instruction mix in the inference ROI")
    ax.legend(loc="best", fontsize=8)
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
    width = 0.35
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, precision in enumerate(PRECISIONS):
        row = next(r for r in rows if r["precision"] == precision)
        heights = [row[k] for _, k in metrics]
        bars = ax.bar([v + (i - 0.5) * width for v in x], heights, width=width,
                      label=LABELS[precision], color=f"C{i}")
        ax.bar_label(bars, fmt="%.4g", fontsize=7, padding=2)
    ax.set_xticks(x)
    ax.set_xticklabels([m[0] for m in metrics])
    ax.set_ylabel("Count")
    ax.set_title("Cache and DRAM traffic in the inference ROI")
    ax.margins(y=0.15)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_logits(acc, path):
    xs = [a for a, _ in acc["pairs"]]
    ys = [b for _, b in acc["pairs"]]
    lo = min(xs + ys)
    hi = max(xs + ys)
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.scatter(xs, ys, s=12, alpha=0.6, color="C1", label="INT8 vs FP32")
    ax.plot([lo, hi], [lo, hi], "C0--", linewidth=1, label="Identity")
    ax.set_xlabel("FP32 logit")
    ax.set_ylabel("INT8 logit (dequantized)")
    ax.set_title(
        f"Logits: top-1 agree {acc['agree']}/{acc['samples']} "
        f"({100 * acc['top1_agreement']:.1f}%)"
    )
    ax.set_aspect("equal", adjustable="box")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=REPO / "results" / "precision-comparison",
        help="comparison output directory (default: results/precision-comparison)",
    )
    args = parser.parse_args()

    if not args.results.is_dir():
        sys.exit(f"No results at {args.results}. Run scripts/run-precision-comparison.sh first.")

    rows = collect_perf(args.results)
    for row in rows:
        if row["dumps"] < 1:
            sys.exit(f"{row['precision']}: expected at least one stats dump")
        print(
            f"{row['precision']}: {row['dumps']} dump(s), "
            f"{row['sim_insts']:.0f} insts, {row['num_cycles']:.0f} cycles"
        )

    acc = collect_accuracy(args.results)
    write_comparison_csv(rows, args.results / "comparison.csv")
    write_accuracy_csv(acc, args.results / "accuracy.csv")
    print(f"Wrote {args.results / 'comparison.csv'}")
    print(f"Wrote {args.results / 'accuracy.csv'}")

    plot_performance(rows, args.results / "performance.png")
    plot_instruction_mix(rows, args.results / "instruction_mix.png")
    plot_cache(rows, args.results / "cache.png")
    plot_logits(acc, args.results / "logits.png")
    for name in ("performance.png", "instruction_mix.png", "cache.png", "logits.png"):
        print(f"Wrote {args.results / name}")


if __name__ == "__main__":
    main()
