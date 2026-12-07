"""Run a tiny MLP in syscall emulation on one out-of-order x86 core.

The board is a 2 GHz core with private L1 instruction and data caches,
a unified L2 cache, and 2 GiB of single-channel DDR4-2400.
"""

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
binary_path = repo / "workloads" / "tiny_mlp"

# Sizes are the baseline point for later sensitivity sweeps.
cache_hierarchy = PrivateL1SharedL2CacheHierarchy(
    l1i_size="32KiB",
    l1d_size="32KiB",
    l2_size="256KiB",
)

memory = SingleChannelDDR4_2400(size="2GiB")

processor = SimpleProcessor(
    cpu_type=CPUTypes.O3,
    isa=ISA.X86,
    num_cores=1,
    clk_freq="2GHz",
)

board = SimpleBoard(
    clk_freq="2GHz",
    processor=processor,
    memory=memory,
    cache_hierarchy=cache_hierarchy,
)

board.set_se_binary_workload(BinaryResource(local_path=str(binary_path)))

simulator = Simulator(board=board)
simulator.run()
