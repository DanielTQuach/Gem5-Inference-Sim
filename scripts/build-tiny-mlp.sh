#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
gcc -static -O2 -o "${root}/workloads/tiny_mlp" "${root}/workloads/tiny_mlp.c"
echo "Built ${root}/workloads/tiny_mlp"
gcc -static -O2 -o "${root}/workloads/tiny_mlp_int8" "${root}/workloads/tiny_mlp_int8.c"
echo "Built ${root}/workloads/tiny_mlp_int8"
