# Gem5-Inference-Sim

Course project setup for running [gem5](https://www.gem5.org/) 26.0. The scripts install Ubuntu 24.04 build packages, check out the gem5 commit this project was verified with, build an optimized x86 binary, and run the hello-world config.

gem5 itself is not stored in this repo. The scripts clone it to `~/gem5`.

Verified result: `./build/X86/gem5.opt configs/learning_gem5/part1/simple.py` prints `Hello world!` and writes `m5out/stats.txt` and `m5out/config.ini`. The pinned revision is `9d368896ce119c17e1289dcbb18f33624724b843` (`v26.0.0.0`).

## Linux or Ubuntu on WSL

Use Ubuntu 24.04. From this repo:

```bash
bash scripts/install-deps.sh
bash scripts/build-and-test.sh
```

`install-deps.sh` asks for your sudo password. The first build takes roughly 15–40 minutes. If the linker runs out of memory, the script retries with fewer jobs.

Run it again later:

```bash
cd ~/gem5
./build/X86/gem5.opt configs/learning_gem5/part1/simple.py
```

Optional overrides:

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEM5_DIR` | `~/gem5` | Where gem5 is cloned |
| `GEM5_REF` | `9d368896ce119c17e1289dcbb18f33624724b843` | Commit to build |
| `JOBS` | up to 8 | `scons -j` parallelism |

## macOS

gem5 builds on Linux. On a Mac, Docker Desktop runs the same Ubuntu scripts. The published image is `linux/amd64`. On Apple Silicon, Docker runs it under emulation, so leave that default on. The `gem5.opt` binary is a Linux executable, so later runs go through Docker too. The checkout stays on the Mac at `~/gem5`.

1. Install and start [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Set Docker's memory to at least 8 GB. 12 GB or more is safer when other apps are open. In Docker Desktop, open Settings, then Resources.
3. From this repo:

   ```bash
   bash scripts/setup-mac.sh
   ```

The first build is slower under emulation than on Linux, often well past the 15–40 minutes above. `setup-mac.sh` defaults to `JOBS=4`. If the linker is killed, rerun with `JOBS=2`.

Run it again later:

```bash
bash scripts/run-mac.sh
```

Extra arguments replace the default config path. `GEM5_DIR` is the same host checkout as on Linux. `GEM5_IMAGE` defaults to `ghcr.io/gem5/ubuntu-24.04_all-dependencies:v26-0`.

## Windows

gem5 builds on Linux. On Windows, install WSL2 and Ubuntu 24.04 first.

1. Open PowerShell as Administrator and run:

   ```powershell
   wsl --install -d Ubuntu-24.04
   ```

2. Reboot if Windows asks. On first launch, create a Linux username and password.
3. From this repo, in a normal PowerShell window:

   ```powershell
   .\scripts\setup-windows.ps1
   ```

That script calls the same two bash scripts inside `Ubuntu-24.04`. Open the result with:

```powershell
wsl -d Ubuntu-24.04
cd ~/gem5
./build/X86/gem5.opt configs/learning_gem5/part1/simple.py
```

## Tiny MLP inference

`configs/tiny_mlp.py` is the baseline board for the sensitivity study. It runs in syscall emulation with one out-of-order x86 core at 2 GHz, private 32 KiB L1 instruction and data caches, a unified 256 KiB L2, a 64-byte cache line, and 2 GiB of single-channel DDR4-2400. The guest is `workloads/tiny_mlp.c`, a fully connected 128-64-10 network built with `gcc -static -O2`. The 8,832 FP32 weights occupy 35,328 bytes. The forward pass is two matrix-vector multiplies, a ReLU on the hidden layer, and an argmax. With the weight pattern in that file, the predicted class is 3.

Build the guest inside Ubuntu, then run it under the x86 gem5 binary:

```bash
bash scripts/build-tiny-mlp.sh
cd ~/gem5
./build/X86/gem5.opt /path/to/Gem5-Inference-Sim/configs/tiny_mlp.py
```

The guest prints `128 64 10` and `class 3`. gem5 writes `m5out/stats.txt` with `simInsts`, `simTicks`, the core's `numCycles`, and the L1 and L2 cache statistics.
