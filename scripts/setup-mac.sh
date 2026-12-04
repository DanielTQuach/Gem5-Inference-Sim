#!/usr/bin/env bash
# Build and smoke-test gem5 on macOS by running the Ubuntu scripts in Docker.
# Requires Docker Desktop. The gem5 binary is Linux-only; later runs use run-mac.sh.
# Override GEM5_DIR, GEM5_IMAGE, or JOBS to change the defaults.
set -euo pipefail

GEM5_IMAGE="${GEM5_IMAGE:-ghcr.io/gem5/ubuntu-24.04_all-dependencies:v26-0}"
GEM5_HOST="${GEM5_DIR:-${HOME}/gem5}"
JOBS="${JOBS:-4}"
PLATFORM="linux/amd64"
MIN_BYTES=$((8 * 1024 * 1024 * 1024))

REPO="$(cd "$(dirname "$0")/.." && pwd)"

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

mem_bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null || true)"
if [[ "${mem_bytes}" =~ ^[0-9]+$ && "${mem_bytes}" -lt "${MIN_BYTES}" ]]; then
  mem_gib="$(awk -v bytes="${mem_bytes}" 'BEGIN { printf "%.1f", bytes / (1024 * 1024 * 1024) }')"
  echo "Warning: Docker has about ${mem_gib} GiB of memory. Linking gem5.opt often needs 8 GiB or more." >&2
  echo "In Docker Desktop, open Settings, then Resources, and raise the memory limit. 12 GiB is safer when other apps are open." >&2
  echo "If the linker is killed, rerun with JOBS=2." >&2
fi

if [[ -e "${GEM5_HOST}" && ! -d "${GEM5_HOST}/.git" ]]; then
  if [[ -n "$(ls -A "${GEM5_HOST}")" ]]; then
    echo "GEM5_DIR exists but is not a git checkout: ${GEM5_HOST}" >&2
    exit 1
  fi
fi

if [[ ! -d "${GEM5_HOST}/.git" ]]; then
  git clone "${GEM5_REMOTE:-https://github.com/gem5/gem5.git}" "${GEM5_HOST}"
fi

echo "Pulling ${GEM5_IMAGE} (${PLATFORM})"
docker pull --platform "${PLATFORM}" "${GEM5_IMAGE}"

docker_env=(-e "GEM5_DIR=/root/gem5" -e "JOBS=${JOBS}")
if [[ -n "${GEM5_REF:-}" ]]; then
  docker_env+=(-e "GEM5_REF=${GEM5_REF}")
fi

echo "Building gem5 in ${GEM5_HOST} with JOBS=${JOBS}"
docker run --rm \
  --platform "${PLATFORM}" \
  -v "${REPO}:/work" \
  -v "${GEM5_HOST}:/root/gem5" \
  -w /work \
  "${docker_env[@]}" \
  "${GEM5_IMAGE}" \
  bash -lc "bash scripts/install-deps.sh && bash scripts/build-and-test.sh"

echo "gem5 is ready: ${GEM5_HOST}/build/X86/gem5.opt"
echo "Run it again with: bash scripts/run-mac.sh"
