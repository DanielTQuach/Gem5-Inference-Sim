"""Run a tiny MLP in syscall emulation on one out-of-order x86 core.

The board is a 2 GHz core with private L1 instruction and data caches,
a unified L2 cache, and 2 GiB of single-channel DDR4-2400.

The L1 data cache size, guest binary, and physical register counts can be
overridden. The register defaults are gem5's verified O3 values:

    gem5.opt -d <outdir> configs/tiny_mlp.py --l1d-size 16KiB \
        --binary workloads/tiny_mlp_int8 \
        --num-phys-int-regs 128 --num-phys-float-regs 256
"""

import argparse
from pathlib import Path

from gem5.components.boards.simple_board import SimpleBoard
from gem5.components.cachehierarchies.classic.private_l1_shared_l2_cache_hierarchy import (
    PrivateL1SharedL2CacheHierarchy,
)
from gem5.components.memory.single_channel import SingleChannelDDR4_2400
from gem5.components.processors.cpu_types import CPUTypes
from gem5.components.processors.simple_processor import SimpleProcessor
from gem5.isas import ISA
from gem5.resources.resource import BinaryResource
from gem5.simulate.simulator import Simulator
from gem5.utils.requires import requires

requires(isa_required=ISA.X86)

repo = Path(__file__).resolve().parent.parent

parser = argparse.ArgumentParser(description="Tiny MLP on an x86 O3 core.")
parser.add_argument(
    "--l1d-size",
    default="32KiB",
    help="L1 data cache capacity (default: 32KiB)",
)
parser.add_argument(
    "--binary",
    default="workloads/tiny_mlp",
    help="guest binary, relative to the repo root (default: workloads/tiny_mlp)",
)
parser.add_argument(
    "--num-phys-int-regs",
    type=int,
    default=256,
    help="physical integer registers (default: 256, gem5's O3 default)",
)
parser.add_argument(
    "--num-phys-float-regs",
    type=int,
    default=256,
    help="physical floating-point registers (default: 256, gem5's O3 default)",
)
args = parser.parse_args()

binary_path = (repo / args.binary).resolve()
if not binary_path.is_file():
    raise FileNotFoundError(f"Guest binary not found: {binary_path}")

# L1I and L2 stay fixed; only the L1D size is swept.
cache_hierarchy = PrivateL1SharedL2CacheHierarchy(
    l1i_size="32KiB",
    l1d_size=args.l1d_size,
    l2_size="256KiB",
)

memory = SingleChannelDDR4_2400(size="2GiB")

processor = SimpleProcessor(
    cpu_type=CPUTypes.O3,
    isa=ISA.X86,
    num_cores=1,
    clk_freq="2GHz",
)

# Defaults match BaseO3CPU. Only the register file changes in this study.
for core in processor.get_cores():
    cpu = core.get_simobject()
    cpu.numPhysIntRegs = args.num_phys_int_regs
    cpu.numPhysFloatRegs = args.num_phys_float_regs

board = SimpleBoard(
    clk_freq="2GHz",
    processor=processor,
    memory=memory,
    cache_hierarchy=cache_hierarchy,
)

board.set_se_binary_workload(BinaryResource(local_path=str(binary_path)))

simulator = Simulator(board=board)
simulator.run()
