"""
PODEM ATPG Tool
===============
A Python implementation of the PODEM (Path-Oriented Decision Making) Automatic
Test Pattern Generation algorithm for stuck-at fault testing of combinational
digital circuits.

Modules:
    circuit        - Circuit data structures (Gate, Net, Circuit)
    logic_sim      - Five-valued logic (D-algebra) simulation
    netlist_parser - ISCAS bench format netlist parser
    levelization   - Circuit levelization algorithm
    fault          - Fault model and fault equivalence collection
    podem          - PODEM ATPG algorithm
    main           - CLI entry point and orchestration
"""

from .circuit import Circuit, Gate, Net, GateType, FiveLogic
from .logic_sim import eval_gate
from .netlist_parser import parse_bench, parse_fault_list
from .levelization import levelize
from .fault import Fault, generate_all_faults, compute_fault_equivalence
from .podem import PODEMSolver

__version__ = "1.0.0"
__all__ = [
    "Circuit", "Gate", "Net", "GateType", "FiveLogic",
    "eval_gate",
    "parse_bench", "parse_fault_list",
    "levelize",
    "Fault", "generate_all_faults", "compute_fault_equivalence",
    "PODEMSolver",
]
