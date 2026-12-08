#!/usr/bin/env bash
# Sweep physical integer and floating-point registers separately.
# One class moves at a time; the other stays at gem5's default of 256.
# Each run writes stats.txt, config.ini, and run.log to
# results/register-sensitivity/<precision>_<class><count>/.
# Override PRECISIONS, REG_COUNTS, GEM5_DIR, or GEM5_IMAGE to change the defaults.
# On macOS, gem5 and the guest build run inside Docker as in run-mac.sh.
set -euo pipefail

PRECISIONS="${PRECISIONS:-fp32 int8}"
REG_COUNTS="${REG_COUNTS:-64 128 256 512}"
GEM5_DIR="${GEM5_DIR:-${HOME}/gem5}"
GEM5_IMAGE="${GEM5_IMAGE:-ghcr.io/gem5/ubuntu-24.04_all-dependencies:v26-0}"
PLATFORM="linux/amd64"

root="$(cd "$(dirname "$0")/.." && pwd)"

if [[ ! -x "${GEM5_DIR}/build/X86/gem5.opt" ]]; then
  echo "gem5 is not built at ${GEM5_DIR}. Run the setup script for your platform first." >&2
  exit 1
fi

if [[ "$(uname)" == "Darwin" ]]; then
  if ! command -v docker >/dev/null 2>&1; then
    for candidate in \
      /Applications/Docker.app/Contents/Resources/bin \
      "${HOME}/.docker/bin"
    do
      if [[ -x "${candidate}/docker" ]]; then
        export PATH="${candidate}:${PATH}"
        break
      fi
    done
  fi

  if ! docker info >/dev/null 2>&1; then
    echo "Docker is not running. Start Docker Desktop, then run this script again." >&2
    exit 1
  fi

  repo_dir="/repo"
  gem5_bin="/root/gem5/build/X86/gem5.opt"

  in_linux() {
    docker run --rm \
      --platform "${PLATFORM}" \
      -v "${GEM5_DIR}:/root/gem5" \
      -v "${root}:${repo_dir}" \
      -w "${repo_dir}" \
      "${GEM5_IMAGE}" \
      "$@"
  }
else
  repo_dir="${root}"
  gem5_bin="${GEM5_DIR}/build/X86/gem5.opt"

  in_linux() {
    (cd "${repo_dir}" && "$@")
  }
fi

if [[ ! -x "${root}/workloads/tiny_mlp" || ! -x "${root}/workloads/tiny_mlp_int8" ]]; then
  in_linux bash scripts/build-tiny-mlp.sh
fi

run_one() {
  local name="$1"
  local binary="$2"
  local int_regs="$3"
  local float_regs="$4"
  local outdir="results/register-sensitivity/${name}"

  rm -rf "${root:?}/${outdir}"
  mkdir -p "${root}/${outdir}"

  echo "=== ${name} ==="
  in_linux "${gem5_bin}" -d "${repo_dir}/${outdir}" \
    "${repo_dir}/configs/tiny_mlp.py" \
    --binary "${binary}" \
    --num-phys-int-regs "${int_regs}" \
    --num-phys-float-regs "${float_regs}" \
    | tee "${root}/${outdir}/run.log"

  if [[ ! -f "${root}/${outdir}/stats.txt" ]]; then
    echo "${name}: gem5 did not write stats.txt" >&2
    exit 1
  fi
  if ! grep -a -q "class 3" "${root}/${outdir}/run.log"; then
    echo "${name}: guest did not print 'class 3'" >&2
    exit 1
  fi
}

for precision in ${PRECISIONS}; do
  case "${precision}" in
    fp32) binary="workloads/tiny_mlp" ;;
    int8) binary="workloads/tiny_mlp_int8" ;;
    *)
      echo "Unknown precision: ${precision} (expected fp32 or int8)" >&2
      exit 1
      ;;
  esac

  for count in ${REG_COUNTS}; do
    run_one "${precision}_int${count}" "${binary}" "${count}" 256
    run_one "${precision}_fp${count}" "${binary}" 256 "${count}"
  done
done

echo "Results: ${root}/results/register-sensitivity"
echo "Plot with: python3 scripts/plot_register_sensitivity.py"
