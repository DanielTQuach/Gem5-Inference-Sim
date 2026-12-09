#!/usr/bin/env bash
# Sweep L1D capacity for the FP32 and INT8 ROI guests.
# Each run writes stats.txt, config.ini, and run.log to
# results/hw-sw-cache/<precision>_l1d<size>/.
# Override PRECISIONS, L1D_SIZES, GEM5_DIR, or GEM5_IMAGE to change the defaults.
# On macOS, gem5 and the guest build run inside Docker as in run-mac.sh.
set -euo pipefail

PRECISIONS="${PRECISIONS:-fp32 int8}"
L1D_SIZES="${L1D_SIZES:-16KiB 32KiB 64KiB}"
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
      -e "GEM5_DIR=/root/gem5" \
      -w "${repo_dir}" \
      "${GEM5_IMAGE}" \
      "$@"
  }
else
  repo_dir="${root}"
  gem5_bin="${GEM5_DIR}/build/X86/gem5.opt"

  in_linux() {
    (cd "${repo_dir}" && env GEM5_DIR="${GEM5_DIR}" "$@")
  }
fi

if [[ ! -x "${root}/workloads/mlp_fp32" || ! -x "${root}/workloads/mlp_int8" ]]; then
  in_linux bash scripts/build-precision-guests.sh
fi

for precision in ${PRECISIONS}; do
  case "${precision}" in
    fp32|int8) binary="workloads/mlp_${precision}" ;;
    *)
      echo "Unknown precision: ${precision} (expected fp32 or int8)" >&2
      exit 1
      ;;
  esac

  for size in ${L1D_SIZES}; do
    name="${precision}_l1d${size}"
    outdir="results/hw-sw-cache/${name}"
    rm -rf "${root:?}/${outdir}"
    mkdir -p "${root}/${outdir}"

    echo "=== ${name} ==="
    in_linux "${gem5_bin}" -d "${repo_dir}/${outdir}" \
      "${repo_dir}/configs/tiny_mlp.py" \
      --l1d-size "${size}" \
      --binary "${binary}" \
      | tee "${root}/${outdir}/run.log"

    if [[ ! -f "${root}/${outdir}/stats.txt" ]]; then
      echo "${name}: gem5 did not write stats.txt" >&2
      exit 1
    fi
    if ! grep -a -q "^done$" "${root}/${outdir}/run.log"; then
      echo "${name}: guest did not print 'done'" >&2
      exit 1
    fi
    samples="$(grep -a -c '^sample ' "${root}/${outdir}/run.log" || true)"
    if [[ "${samples}" -lt 1 ]]; then
      echo "${name}: guest printed no sample lines" >&2
      exit 1
    fi
  done
done

echo "Results: ${root}/results/hw-sw-cache"
echo "Plot with: python3 scripts/plot_hw_sw_cache.py"
