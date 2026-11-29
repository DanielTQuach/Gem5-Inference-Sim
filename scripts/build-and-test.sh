#!/usr/bin/env bash
# Clone a pinned gem5 revision, build the x86 opt binary, and run hello world.
# Override GEM5_DIR, GEM5_REF, or JOBS to change the defaults.
set -euo pipefail

GEM5_DIR="${GEM5_DIR:-${HOME}/gem5}"
GEM5_REF="${GEM5_REF:-9d368896ce119c17e1289dcbb18f33624724b843}"
GEM5_REMOTE="${GEM5_REMOTE:-https://github.com/gem5/gem5.git}"

if [[ -z "${JOBS:-}" ]]; then
  JOBS="$(nproc)"
  if [[ "${JOBS}" -gt 8 ]]; then
    JOBS=8
  fi
fi

if [[ -e "${GEM5_DIR}" && ! -d "${GEM5_DIR}/.git" ]]; then
  echo "GEM5_DIR exists but is not a git checkout: ${GEM5_DIR}" >&2
  exit 1
fi

if [[ ! -d "${GEM5_DIR}/.git" ]]; then
  git clone "${GEM5_REMOTE}" "${GEM5_DIR}"
fi

git -C "${GEM5_DIR}" fetch --tags origin
git -C "${GEM5_DIR}" -c advice.detachedHead=false checkout "${GEM5_REF}"

cd "${GEM5_DIR}"

if [[ ! -x build/X86/gem5.opt ]]; then
  if ! scons build/X86/gem5.opt -j"${JOBS}"; then
    echo "Build failed with -j${JOBS}. Retrying with -j4." >&2
    scons build/X86/gem5.opt -j4
  fi
fi

rm -rf m5out
mkdir -p m5out
set -o pipefail
./build/X86/gem5.opt configs/learning_gem5/part1/simple.py | tee m5out/run.log

test -x build/X86/gem5.opt
test -f m5out/stats.txt
test -f m5out/config.ini
grep -a -qi "hello world" m5out/run.log

echo "gem5 is ready: ${GEM5_DIR}/build/X86/gem5.opt"
echo "Hello-world output: ${GEM5_DIR}/m5out/run.log"
