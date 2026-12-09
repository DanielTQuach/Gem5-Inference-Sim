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

The config accepts `--l1d-size` (default `32KiB`) and `--binary` (default `workloads/tiny_mlp`, relative to this repo). L1I, L2, memory, and the core stay fixed.

## Live demo (≈12 min)

For a talk-through of every experiment, start the demo from this repo in WSL or Linux (preferred over macOS Docker when running all five at once):

```bash
bash scripts/demo-experiments.sh
```

What it does:

1. Queues all five gem5 experiment runners at start and keeps up to `MAX_PARALLEL` active (default **3**, one gem5 per experiment). When one finishes, the next queued experiment starts automatically—you do not type a list to free RAM. Override with `MAX_PARALLEL=2 bash scripts/demo-experiments.sh` if needed.
2. Shows a **progress board** that **auto-refreshes every 5 seconds** with `done/total` runs, an ASCII bar, elapsed time, state (`queued` / `running` / `done` / `failed`), and the current `=== run ===` line. Override with `REFRESH_SECS=10` if you want it slower.
3. Lets you press `1`–`5` anytime to **present charts** for that experiment (waits if it is still running or still queued). That key does not choose what to simulate next; the queue does. Press `s` to refresh immediately, `q` to quit.

Example with `MAX_PARALLEL=3`: experiments 1–3 start; 4–5 show as `queued`. When 1 finishes, 4 starts; when 2 finishes, 5 starts; and so on until all five are done.

| Key | Experiment | Gem5 runs (sequential inside) |
| --- | --- | --- |
| 1 | L1D cache sensitivity | 6 |
| 2 | Physical register sensitivity | 16 |
| 3 | FP32 vs INT8 comparison | 2 |
| 4 | Hardware-software L1D interaction | 6 |
| 5 | Cache blocking | 3 |

Suggested timing:

- **0:00** start the script; board appears while sims run.
- **~0:00–2:00** overview talk; wall-clock sim time is about the longest experiment (~2 min), not the sum of all five.
- **~2:00–12:00** press `1`–`5` and walk the charts.

Background logs and PIDs land in `results/demo/`. Guests are built by the individual runners if missing. The demo picks a Python that has Matplotlib (WSL `python3`, or the Windows host `python.exe` from WSL). Chart windows need a display (WSLg helps on Windows); if no GUI is available it prints the PNG paths instead.

## L1 data cache sensitivity

This experiment varies the L1 data cache between 16 KiB, 32 KiB, and 64 KiB and leaves everything else at the baseline. It checks whether a larger L1D speeds up inference by sending fewer accesses to L2 and DRAM.

It runs two guests with the same 128-64-10 network and weight pattern:

| Guest | Source | Weights |
| --- | --- | --- |
| FP32 | `workloads/tiny_mlp.c` | 35,328 bytes (34.5 KiB) |
| INT8 | `workloads/tiny_mlp_int8.c` | 8,832 bytes (8.6 KiB) |

The INT8 guest uses `int8_t` inputs and weights, `int32_t` biases and accumulators, and requantizes the hidden layer to `int8_t`. Both guests print `class 3`. The FP32 weights are larger than the 16 KiB and 32 KiB caches and smaller than 64 KiB. The INT8 weights fit in all three.

On Linux or WSL, from this repo:

```bash
bash scripts/build-tiny-mlp.sh
bash scripts/run-cache-sweep.sh
```

On macOS, `run-cache-sweep.sh` builds the guests and runs gem5 inside the same Docker image as `run-mac.sh`. `PRECISIONS` (default `fp32 int8`), `L1D_SIZES` (default `16KiB 32KiB 64KiB`), `GEM5_DIR`, and `GEM5_IMAGE` override the defaults.

Each run writes `stats.txt`, `config.ini`, and `run.log` to `results/cache-sensitivity/<precision>_l1d<size>/`. Plot them on the host with Python 3:

```bash
pip install matplotlib
python3 scripts/plot_cache_sensitivity.py
```

That writes `summary.csv` and these charts to `results/cache-sensitivity/`:

- `exec_time.png`: simulated time
- `l1d_miss_rate.png`: L1D miss rate
- `l2_accesses.png`: accesses that reach L2
- `dram_reads.png`: memory controller read requests
- `cpi.png`: cycles per instruction

Dashed lines mark each precision's weight footprint on the cache-size axis.

The stats cover the whole program: libc startup, `init_network`, and the forward pass. `init_network` writes every weight, so the cache is warm when inference starts. When the weights don't fit in L1D (FP32 at 16 KiB and 32 KiB), the forward pass should still show capacity misses. Isolating the forward pass with m5 work markers is left for later.

### Results

Measured with gem5 `v26.0.0.0` on the board above. The charts and `summary.csv` from this run are in `docs/cache-sensitivity/`.

| Precision | L1D | Time (us) | Cycles | L1D misses | L1D miss rate | L2 accesses | DRAM reads | CPI |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FP32 | 16 KiB | 63.73 | 127,452 | 845 | 1.98% | 2,892 | 2,259 | 0.694 |
| FP32 | 32 KiB | 63.79 | 127,577 | 885 | 2.07% | 2,833 | 2,259 | 0.695 |
| FP32 | 64 KiB | 63.57 | 127,140 | 699 | 1.64% | 2,263 | 2,261 | 0.692 |
| INT8 | 16 KiB | 59.84 | 119,673 | 637 | 1.97% | 1,868 | 1,838 | 0.692 |
| INT8 | 32 KiB | 59.84 | 119,674 | 627 | 1.94% | 1,865 | 1,840 | 0.692 |
| INT8 | 64 KiB | 59.83 | 119,658 | 570 | 1.76% | 1,828 | 1,838 | 0.692 |

![Execution time](docs/cache-sensitivity/exec_time.png)
![Accesses reaching L2](docs/cache-sensitivity/l2_accesses.png)
![L1D miss rate](docs/cache-sensitivity/l1d_miss_rate.png)

L1D capacity has almost no effect on inference time.

- FP32 is the only case where capacity changes the traffic, and only at 64 KiB, the one size that holds all 34.5 KiB of weights. From 16 KiB to 64 KiB, L1D misses fall 17% (845 to 699) and accesses reaching L2 fall 22% (2,892 to 2,263). Execution time improves by only 0.25%. At 16 KiB and 32 KiB the weights don't fit, and the two sizes perform the same.
- INT8's 8.6 KiB of weights fit in every size, so its time stays at 59.8 us and its L2 accesses vary by about 2%.
- DRAM reads don't change with L1D size. The 256 KiB L2 holds the whole working set, so DRAM sees only compulsory misses.
- CPI stays at about 0.69 in every run. The out-of-order core hides the extra L2 latency.
- INT8 runs about 6% faster than FP32 at every size because it moves a quarter of the weight bytes and executes fewer instructions. The precision has a larger effect than the cache capacity.

Capacity matters little here because a matrix-vector multiply reads each weight once per inference, so a larger cache has no reuse to capture beyond the weights `init_network` just wrote. The whole-program stats also dilute the forward pass. The weight footprints do predict when L1D traffic drops, but for a single inference L1D capacity is not the bottleneck. Running many inferences in a loop, or measuring only the forward pass, would show whether keeping the weights resident pays off.

## Physical register sensitivity

This experiment varies the out-of-order physical register file and leaves the rest of the baseline board fixed: 32 KiB L1D, 32 KiB L1I, 256 KiB L2, one 2 GHz O3 core, and DDR4-2400. gem5's verified defaults are 256 integer and 256 floating-point physical registers. The sweep uses 64, 128, 256, and 512. Counts must be above the x86 architectural class size (38 integer, 48 floating-point); all four values are.

Only one class changes at a time. The integer sweep holds floating-point registers at 256, and the floating-point sweep holds integer registers at 256. Both the FP32 and INT8 guests run, so a register-class change is not mixed with a precision change. The guest is still one forward pass.

```bash
bash scripts/run-register-sweep.sh
python3 scripts/plot_register_sensitivity.py
```

Each run writes `stats.txt`, `config.ini`, and `run.log` to `results/register-sensitivity/<precision>_<class><count>/`. The plot script writes `summary.csv`, `cycles.png`, `ipc.png`, and `full_registers.png`. The charts and `summary.csv` from this run are in `docs/register-sensitivity/`.

IPC is `simInsts / numCycles`. `fullRegistersEvents` counts rename stalls because no physical register was free. `ROBFullEvents` and `IQFullEvents` are recorded too; those structures are not changed in this sweep. gem5 omits a stall counter when it is zero, and the summary records that as 0.

| Sweep | Precision | Registers | Cycles | IPC | Register stalls | ROB full | IQ full |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Integer | FP32 | 64 | 152,144 | 1.207 | 36,015 | 0 | 1,858 |
| Integer | FP32 | 128 | 128,201 | 1.432 | 5,185 | 33 | 2,597 |
| Integer | FP32 | 256 | 127,577 | 1.439 | 0 | 103 | 2,386 |
| Integer | FP32 | 512 | 127,577 | 1.439 | 0 | 103 | 2,386 |
| Integer | INT8 | 64 | 145,576 | 1.188 | 33,899 | 0 | 1,712 |
| Integer | INT8 | 128 | 120,508 | 1.435 | 4,730 | 22 | 2,287 |
| Integer | INT8 | 256 | 119,674 | 1.445 | 0 | 75 | 2,208 |
| Integer | INT8 | 512 | 119,674 | 1.445 | 0 | 75 | 2,208 |
| Floating-point | FP32 | 64 | 148,087 | 1.240 | 22,608 | 102 | 527 |
| Floating-point | FP32 | 128 | 127,671 | 1.438 | 132 | 103 | 2,358 |
| Floating-point | FP32 | 256 | 127,577 | 1.439 | 0 | 103 | 2,386 |
| Floating-point | FP32 | 512 | 127,577 | 1.439 | 0 | 103 | 2,386 |
| Floating-point | INT8 | 64 | 139,544 | 1.239 | 19,469 | 75 | 501 |
| Floating-point | INT8 | 128 | 119,947 | 1.441 | 1,755 | 75 | 1,124 |
| Floating-point | INT8 | 256 | 119,674 | 1.445 | 0 | 75 | 2,208 |
| Floating-point | INT8 | 512 | 119,674 | 1.445 | 0 | 75 | 2,208 |

![Execution cycles](docs/register-sensitivity/cycles.png)
![IPC](docs/register-sensitivity/ipc.png)
![Register-file full events](docs/register-sensitivity/full_registers.png)

Reducing the register file to 64 causes tens of thousands of rename stalls and about 16–22% more cycles than the default. At 128, most of that loss is gone. 256 and 512 match exactly: IPC is flat and `fullRegistersEvents` is 0. Extra registers past the default do not reduce stalls or raise instruction-level parallelism. Rename still blocks on the issue queue a few thousand times at 256 and 512, so the issue queue, not the register file, is the structure that stays busy once registers are plentiful.

## FP32 and INT8 comparison

This software experiment compares the two numerical representations on the identical baseline board: 32 KiB L1D/L1I, 256 KiB L2, 256 integer and 256 floating-point physical registers, one 2 GHz O3 x86 core, and DDR4-2400. Both guests use the same 128-64-10 network, the same seeded pseudo-random parameters and input batch, and the same iteration count. The only intentional difference is the numerical representation.

| Guest | Source | Weights | Measured work |
| --- | --- | --- | --- |
| FP32 | `workloads/mlp_fp32.c` | 35,328 bytes | `BATCH=32` samples × `ITERS=10` |
| INT8 | `workloads/mlp_int8.c` | 8,832 bytes | same |

Shared setup lives in `workloads/mlp_common.h`. An LCG with a fixed seed fills the FP32 weights, biases, and inputs. The INT8 guest quantizes during setup with symmetric per-tensor scales (`max|x| / 127`) for `w1`, `w2`, and the inputs. The hidden scale is calibrated from FP32 hidden activations over the batch. Biases are `int32` at the accumulator scale. The measured loop uses only integer and SIMD integer work; logits are dequantized only when printed.

gem5 statistics are reset with `m5_reset_stats` just before the inference loop and dumped with `m5_dump_stats` just after, so the first stats dump is the region of interest. Setup, quantization, and output are not measured. A rebuild with `ITERS=1` produced one tenth of the ROI `simInsts` of `ITERS=10`, which confirms the bracket.

```bash
bash scripts/build-precision-guests.sh
bash scripts/run-precision-comparison.sh
python3 scripts/analyze_precision.py
```

`build-precision-guests.sh` builds gem5's `libm5.a` if needed, then links both guests against it. On macOS, `run-precision-comparison.sh` builds and runs inside the same Docker image as `run-mac.sh`. Override `BATCH`, `ITERS`, `GEM5_DIR`, or `GEM5_IMAGE` to change the defaults.

Each run writes `stats.txt`, `config.ini`, and `run.log` to `results/precision-comparison/<precision>/`. The analyzer writes `comparison.csv`, `accuracy.csv`, and these charts:

- `performance.png`: INT8 normalized to FP32 for cycles, runtime, instructions, IPC, L1D misses, and L2 accesses
- `instruction_mix.png`: committed micro-op mix by class
- `cache.png`: L1D, L2, and DRAM traffic
- `logits.png`: INT8 vs FP32 logit scatter

### Results

Measured with gem5 `v26.0.0.0` on the board above. The charts and CSVs from this run are in `docs/precision-comparison/`.

| Precision | Time (us) | Cycles | Instructions | IPC | L1D accesses | L1D misses | L2 accesses | DRAM reads |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FP32 | 1,588.65 | 3,177,295 | 10,154,461 | 3.196 | 2,987,768 | 33,205 | 166,933 | 28 |
| INT8 | 1,118.54 | 2,237,081 | 6,082,616 | 2.719 | 760,681 | 35 | 149 | 31 |

Accuracy of INT8 relative to the FP32 reference (32 samples):

| Top-1 agreement | Mean abs logit error | Max abs logit error | Error / FP32 logit range |
| --- | --- | --- | --- |
| 30 / 32 (93.8%) | 0.00634 | 0.0274 | 0.224% |

![INT8 relative to FP32](docs/precision-comparison/performance.png)
![Instruction mix](docs/precision-comparison/instruction_mix.png)
![Cache and DRAM traffic](docs/precision-comparison/cache.png)
![INT8 vs FP32 logits](docs/precision-comparison/logits.png)

INT8 is about 30% faster than FP32 on this board, and the speedup is not only from reduced memory traffic.

- **Instruction count:** INT8 commits 40% fewer instructions (6.08 M vs 10.15 M). The FP32 guest is dominated by SIMD float math (`SimdFloatAdd`, `SimdFloatMult`) plus float loads. The INT8 guest uses SIMD integer ops (`SimdAdd`, `SimdMult`, `SimdCvt`) and has no floating-point compute in the ROI. The committed-instruction totals above are ISA instructions; the mix chart counts micro-ops, so its bars sum higher.
- **IPC:** INT8's IPC is lower (2.72 vs 3.20). The out-of-order core still finishes sooner because it has far less work to do. Interpreting runtime from memory traffic alone would miss this.
- **Cache behavior:** INT8's 8.6 KiB weights fit in the 32 KiB L1D; FP32's 34.5 KiB do not. L1D misses drop from 33,205 to 35, and L2 accesses drop from 166,933 to 149. L1D accesses also fall by about 75% because each weight load moves one byte instead of four. DRAM reads stay near 30 for both: the 256 KiB L2 absorbs capacity misses once the working set is warm.
- **Accuracy:** INT8 matches FP32's top-1 prediction on 30 of 32 samples. Logits stay close to the identity line, with a mean absolute error of 0.006 relative to an FP32 logit range of about 2.83.

The reduced INT8 footprint clearly cuts cache traffic, but most of the runtime gain comes from executing a shorter, integer-heavy instruction stream. That matches the experiment's caution: differences in execution time should be read next to instruction counts and processor utilization, not attributed only to fewer memory accesses.

## Hardware-software cache interaction

This experiment asks whether numerical representation changes sensitivity to L1 data cache capacity. It runs the same FP32 and INT8 ROI guests from the precision comparison (`workloads/mlp_fp32.c`, `workloads/mlp_int8.c`: seeded parameters, batch 32, 10 iterations, m5ops around the inference loop) on the baseline board while sweeping L1D across 16 KiB, 32 KiB, and 64 KiB. L1I (32 KiB), L2 (256 KiB), physical registers (256/256), the O3 core, and DDR4-2400 stay fixed.

The older one-shot `tiny_mlp*` L1D sweep in `docs/cache-sensitivity/` is a different workload and uses whole-program stats. This study reuses the precision guests so the hardware and software experiments are comparable.

```bash
bash scripts/build-precision-guests.sh
bash scripts/run-hw-sw-cache.sh
python3 scripts/plot_hw_sw_cache.py
```

Each run writes to `results/hw-sw-cache/<precision>_l1d<size>/`. The plot script uses the first stats dump (inference ROI) and writes `summary.csv`, `cycles.png`, `ipc.png`, `l1d_misses.png`, `l2_accesses.png`, and `sensitivity.png`. The sensitivity chart normalizes each precision to its own 16 KiB value so flatter curves mean less sensitivity to capacity. Override `PRECISIONS`, `L1D_SIZES`, `GEM5_DIR`, or `GEM5_IMAGE` as needed. On macOS the runner uses the same Docker path as `run-mac.sh`.

### Results

Measured with gem5 `v26.0.0.0`. Charts and `summary.csv` are in `docs/hw-sw-cache/`.

| Precision | L1D | Time (us) | Cycles | Instructions | IPC | L1D misses | L2 accesses | DRAM reads |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FP32 | 16 KiB | 1,586.18 | 3,172,354 | 10,154,461 | 3.201 | 29,733 | 190,994 | 28 |
| FP32 | 32 KiB | 1,588.65 | 3,177,295 | 10,154,461 | 3.196 | 33,205 | 166,933 | 28 |
| FP32 | 64 KiB | 1,570.83 | 3,141,659 | 10,154,461 | 3.232 | 15 | 32 | 28 |
| INT8 | 16 KiB | 1,119.05 | 2,238,092 | 6,082,616 | 2.718 | 247 | 311 | 31 |
| INT8 | 32 KiB | 1,118.54 | 2,237,081 | 6,082,616 | 2.719 | 35 | 149 | 31 |
| INT8 | 64 KiB | 1,118.84 | 2,237,680 | 6,082,616 | 2.718 | 13 | 36 | 31 |

Relative change from 16 KiB to 64 KiB (value @ 64 / value @ 16):

| Precision | Cycles | L1D misses | L2 accesses |
| --- | --- | --- | --- |
| FP32 | 0.990 | 0.0005 | 0.0002 |
| INT8 | 1.000 | 0.053 | 0.116 |

![Execution cycles](docs/hw-sw-cache/cycles.png)
![L1D misses](docs/hw-sw-cache/l1d_misses.png)
![Accesses reaching L2](docs/hw-sw-cache/l2_accesses.png)
![Sensitivity normalized to 16 KiB](docs/hw-sw-cache/sensitivity.png)

INT8 is less sensitive to L1D capacity than FP32, especially for cache traffic.

- **FP32 traffic is capacity-bound until 64 KiB.** Weights are 34.5 KiB, so they fit only in the largest L1D. From 16 KiB to 64 KiB, L1D misses fall from 29,733 to 15 and L2 accesses from 190,994 to 32. At 16 KiB and 32 KiB the working set still overflows; 32 KiB even records slightly more L1D misses than 16 KiB, while L2 accesses still drop a little.
- **INT8 traffic is already small at 16 KiB.** Weights are 8.6 KiB and fit in every size. L1D misses are 247, 35, and 13; L2 accesses are 311, 149, and 36. Extra capacity still helps a bit, but the absolute counts stay tiny compared with FP32 below 64 KiB.
- **Cycles barely move for either precision.** FP32 improves by about 1% from 16 KiB to 64 KiB (3.17 M to 3.14 M cycles). INT8 stays flat at about 2.24 M cycles. The out-of-order core and the 256 KiB L2 hide most of the remaining L1D latency, so capacity changes traffic much more than runtime.
- **Instruction counts are unchanged across L1D sizes** (10.15 M for FP32, 6.08 M for INT8). The precision gap from the software comparison remains larger than any L1D effect: INT8 is about 30% fewer cycles than FP32 at every size.

Reduced-precision weights occupy a smaller share of the cache, so INT8 gains little from growing L1D past 16 KiB. FP32 still needs 64 KiB before its L1D and L2 traffic collapse. The interaction shows up clearly in the memory hierarchy; it does not show up as a large cycle swing on this board.

## Cache blocking

This optional software experiment compares unblocked batched FP32 inference with tiled matrix multiplies using 8×8 and 16×16 tiles on the baseline board (32 KiB L1D/L1I, 256 KiB L2, 256/256 registers, O3 at 2 GHz, DDR4-2400). The goal is to see whether better data reuse from blocking reduces execution time, using cache access and miss statistics alongside cycles.

All three variants share [workloads/mlp_blocked.c](workloads/mlp_blocked.c) and the seeded model in `mlp_common.h`. Each layer is a batch GEMM over `BATCH=32` samples (`ITERS=10`), not a per-sample matrix-vector loop:

| Variant | Binary | Layer-1 shape | Layer-2 shape |
| --- | --- | --- | --- |
| Unblocked (`TILE=0`) | `workloads/mlp_blocked_t0` | 32×128 @ 128×64 | 32×64 @ 64×10 |
| Tile 8×8 | `workloads/mlp_blocked_t8` | same, blocked by 8 | same |
| Tile 16×16 | `workloads/mlp_blocked_t16` | same, blocked by 16 | same (partial tile on 10 classes) |

Tiled builds initialize the output with biases, then accumulate over K-panels so a weight tile and an input tile are reused before moving on. Outputs must match the unblocked reference within tolerance: 100% top-1 agreement and mean absolute logit error ≤ 1e-4. gem5 stats use the same m5ops ROI as the precision guests.

```bash
bash scripts/build-blocked-guests.sh
bash scripts/run-cache-blocking.sh
python3 scripts/plot_cache_blocking.py
```

Each run writes to `results/cache-blocking/{noblock,tile8,tile16}/`. The plot script checks accuracy, then writes `summary.csv`, `accuracy.csv`, `cycles.png`, and `cache.png`.

### Results

Measured with gem5 `v26.0.0.0`. Charts and CSVs are in `docs/cache-blocking/`.

| Variant | Time (us) | Cycles | Instructions | IPC | L1D misses | L2 accesses | DRAM reads |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Unblocked | 1,627.84 | 3,255,679 | 10,167,777 | 3.123 | 30,502 | 168,910 | 157 |
| Tile 8×8 | 2,047.55 | 4,095,103 | 14,105,167 | 3.444 | 37,990 | 44,366 | 179 |
| Tile 16×16 | 1,806.92 | 3,613,840 | 11,930,147 | 3.301 | 84,502 | 27,136 | 172 |

Accuracy vs unblocked (32 samples):

| Variant | Top-1 agreement | Mean abs logit error | Max abs logit error |
| --- | --- | --- | --- |
| Tile 8×8 | 32 / 32 (100%) | 0 | 0 |
| Tile 16×16 | 32 / 32 (100%) | 0 | 0 |

![Execution cycles](docs/cache-blocking/cycles.png)
![Cache and DRAM traffic](docs/cache-blocking/cache.png)

Blocking improves reuse into L2, but it does not reduce execution time on this board.

- **L2 traffic drops with tiling.** Accesses reaching L2 fall from 168,910 (unblocked) to 44,366 (8×8) and 27,136 (16×16). That is the expected reuse effect: a weight/input panel stays hot while several output tiles consume it.
- **Cycles and instructions go the other way.** 8×8 is about 26% more cycles than unblocked; 16×16 is about 11% more. Instruction counts rise by 39% and 17%. Extra loop nesting and tile bookkeeping outweigh the L2 savings on a 2 GHz out-of-order core that already hides much of the L2 latency.
- **L1D misses do not improve.** 8×8 is slightly worse than unblocked (37,990 vs 30,502). 16×16 is much worse (84,502). Larger tiles increase the working set touched inside the inner loops, so L1D pressure rises even as L2 traffic falls.
- **IPC rises for the tiled builds**, but not enough to offset the extra instructions. DRAM reads stay near 160–180 for all three; the 256 KiB L2 still absorbs almost all capacity misses.
- **Numerical results are bit-identical** to the unblocked reference for this seed and network, so the performance gap is not from different math—only from access order and control overhead.

For this MLP size and baseline cache hierarchy, cache blocking is not a win. It demonstrates the tradeoff the proposal asked for: better data reuse at L2, measured against higher instruction count and worse L1D behavior, without a net reduction in execution time.
