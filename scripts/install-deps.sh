#!/usr/bin/env bash
# Install the Ubuntu 24.04 packages needed to build gem5.
# Re-run is safe. Uses sudo when not already root.
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  exec sudo -- bash "$0" "$@"
fi

export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y \
  build-essential \
  scons \
  python3-dev \
  git \
  zlib1g \
  zlib1g-dev \
  m4 \
  libprotobuf-dev \
  protobuf-compiler \
  libprotoc-dev \
  libgoogle-perftools-dev \
  libboost-all-dev \
  pkg-config \
  libpng-dev \
  libelf-dev

echo "Dependencies installed."
gcc --version
scons --version
python3 --version
