#!/usr/bin/env bash
# Build the FP32 and INT8 guests for the precision comparison.
# They call m5ops to reset and dump stats around the inference loop, so this
# links gem5's libm5.a and builds it first if needed.
# Override GEM5_DIR, BATCH, or ITERS to change the defaults.
set -euo pipefail

GEM5_DIR="${GEM5_DIR:-${HOME}/gem5}"
BATCH="${BATCH:-32}"
ITERS="${ITERS:-10}"

root="$(cd "$(dirname "$0")/.." && pwd)"
m5_out="${GEM5_DIR}/util/m5/build/x86/out"

if [[ ! -f "${GEM5_DIR}/include/gem5/m5ops.h" ]]; then
  echo "gem5 headers not found at ${GEM5_DIR}/include. Set GEM5_DIR." >&2
  exit 1
fi

if [[ ! -f "${m5_out}/libm5.a" ]]; then
  scons -C "${GEM5_DIR}/util/m5" build/x86/out/m5
fi

for precision in fp32 int8; do
  gcc -static -O2 \
    -DBATCH="${BATCH}" -DITERS="${ITERS}" \
    -I"${GEM5_DIR}/include" \
    -o "${root}/workloads/mlp_${precision}" \
    "${root}/workloads/mlp_${precision}.c" \
    -L"${m5_out}" -lm5 -lm
  echo "Built ${root}/workloads/mlp_${precision} (batch ${BATCH}, iters ${ITERS})"
done
