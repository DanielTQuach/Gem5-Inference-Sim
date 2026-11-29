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

`configs/tiny_mlp.py` uses the same syscall-emulation board as gem5's matrix-multiply regression: one Timing x86 core at 3 GHz, no caches, and 512 MiB of simple memory. The guest is `workloads/tiny_mlp.c`, a static 8-8-4 network. The forward pass is two matrix-vector multiplies, a ReLU, and an argmax. With the weights in that file, the predicted class is 1.

Build the guest inside Ubuntu, then run it under the x86 gem5 binary:

```bash
bash scripts/build-tiny-mlp.sh
cd ~/gem5
./build/X86/gem5.opt /path/to/Gem5-Inference-Sim/configs/tiny_mlp.py
```

The guest prints `class 1`. gem5 writes `m5out/stats.txt` with `simInsts`, `simTicks`, and the core's `numCycles`.
