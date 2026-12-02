#!/usr/bin/env bash
# Run the Linux gem5 binary built by setup-mac.sh.
# Extra arguments replace the default config path.
# Override GEM5_DIR or GEM5_IMAGE to match setup-mac.sh.
set -euo pipefail

GEM5_IMAGE="${GEM5_IMAGE:-ghcr.io/gem5/ubuntu-24.04_all-dependencies:v26-0}"
GEM5_HOST="${GEM5_DIR:-${HOME}/gem5}"
PLATFORM="linux/amd64"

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

if [[ ! -x "${GEM5_HOST}/build/X86/gem5.opt" ]]; then
  echo "gem5 is not built at ${GEM5_HOST}. Run: bash scripts/setup-mac.sh" >&2
  exit 1
fi

if [[ $# -eq 0 ]]; then
  set -- configs/learning_gem5/part1/simple.py
fi

docker run --rm \
  --platform "${PLATFORM}" \
  -v "${GEM5_HOST}:/root/gem5" \
  -w /root/gem5 \
  "${GEM5_IMAGE}" \
  ./build/X86/gem5.opt "$@"
