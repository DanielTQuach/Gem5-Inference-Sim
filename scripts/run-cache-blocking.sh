#!/usr/bin/env bash
# Run unblocked, 8x8, and 16x16 tiled FP32 guests on the baseline board.
# Each run writes stats.txt, config.ini, and run.log to
# results/cache-blocking/{noblock,tile8,tile16}/.
# Override GEM5_DIR or GEM5_IMAGE to change the defaults.
# On macOS, gem5 and the guest build run inside Docker as in run-mac.sh.
set -euo pipefail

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

if [[ ! -x "${root}/workloads/mlp_blocked_t0" ||
      ! -x "${root}/workloads/mlp_blocked_t8" ||
      ! -x "${root}/workloads/mlp_blocked_t16" ]]; then
  in_linux bash scripts/build-blocked-guests.sh
fi

run_one() {
  local name="$1"
  local tile="$2"
  local binary="workloads/mlp_blocked_t${tile}"
  local outdir="results/cache-blocking/${name}"

  rm -rf "${root:?}/${outdir}"
  mkdir -p "${root}/${outdir}"

  echo "=== ${name} (TILE=${tile}) ==="
  in_linux "${gem5_bin}" -d "${repo_dir}/${outdir}" \
    "${repo_dir}/configs/tiny_mlp.py" \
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
}

run_one noblock 0
run_one tile8 8
run_one tile16 16

echo "Results: ${root}/results/cache-blocking"
echo "Analyze with: python3 scripts/plot_cache_blocking.py"
