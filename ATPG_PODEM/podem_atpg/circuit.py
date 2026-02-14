"""
Circuit data structures for PODEM ATPG.

Provides the core data model: Gate, Net (wire), and Circuit container.
Supports gate types AND, OR, NAND, NOR, NOT, BUF, XOR, XNOR, and
the five-valued logic required by the D-algorithm (0, 1, X, D, D').
"""

from enum import Enum, auto
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class GateType(Enum):
    """Supported logic gate types."""
    AND  = auto()
    OR   = auto()
    NAND = auto()
    NOR  = auto()
    NOT  = auto()
    BUF  = auto()
    XOR  = auto()
    XNOR = auto()
    PI   = auto()          # pseudo-gate representing a Primary Input


class FiveLogic(Enum):
    """
    Five-valued logic for D-algebra.

    ZERO    – logic 0 in both good and faulty circuits
    ONE     – logic 1 in both good and faulty circuits
    X       – unknown / unassigned
    D       – good circuit = 1, faulty circuit = 0
    D_BAR   – good circuit = 0, faulty circuit = 1
    """
    ZERO  = 0
    ONE   = 1
    X     = 2
    D     = 3
    D_BAR = 4

    def __str__(self) -> str:
        _MAP = {0: "0", 1: "1", 2: "x", 3: "D", 4: "D'"}
        return _MAP[self.value]


# ---------------------------------------------------------------------------
# Net (wire)
# ---------------------------------------------------------------------------

@dataclass
class Net:
    """A wire / signal in the circuit."""
    name: str
    driver: Optional["Gate"] = None                        # gate whose output is this net
    fanout_gates: List["Gate"] = field(default_factory=list)  # gates reading this net
    is_primary_input:  bool = False
    is_primary_output: bool = False
    level: int = -1
    value: FiveLogic = FiveLogic.X

    def __repr__(self) -> str:
        return f"Net({self.name})"

    def __hash__(self) -> int:
        return hash(self.name)


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

@dataclass
class Gate:
    """A logic gate."""
    name: str
    gate_type: GateType
    inputs:  List[Net]        = field(default_factory=list)
    output:  Optional[Net]    = None
    level: int = -1

    def __repr__(self) -> str:
        return f"Gate({self.name}, {self.gate_type.name})"

    def __hash__(self) -> int:
        return hash(self.name)


# ---------------------------------------------------------------------------
# Circuit
# ---------------------------------------------------------------------------

class Circuit:
    """
    Top-level container for a combinational circuit.

    Stores all gates, nets, primary inputs, and primary outputs.
    """

    def __init__(self) -> None:
        self.gates:  Dict[str, Gate] = {}
        self.nets:   Dict[str, Net]  = {}
        self.primary_inputs:  List[Net] = []
        self.primary_outputs: List[Net] = []
        self.max_level: int = 0
        # Populated by levelization – list of (non-PI) gates per level
        self.gates_by_level: Dict[int, List[Gate]] = {}

    # -- helpers ----------------------------------------------------------

    def get_or_create_net(self, name: str) -> Net:
        """Return existing net or create a new one."""
        if name not in self.nets:
            self.nets[name] = Net(name=name)
        return self.nets[name]

    def add_gate(self, gate: Gate) -> None:
        self.gates[gate.name] = gate

    def add_primary_input(self, net_name: str) -> None:
        net = self.get_or_create_net(net_name)
        net.is_primary_input = True
        net.level = 0
        self.primary_inputs.append(net)
        # create pseudo-gate so every net has a driver
        pi_gate = Gate(name=f"PI_{net_name}", gate_type=GateType.PI, output=net)
        pi_gate.level = 0
        net.driver = pi_gate
        self.gates[pi_gate.name] = pi_gate

    def add_primary_output(self, net_name: str) -> None:
        net = self.get_or_create_net(net_name)
        net.is_primary_output = True
        self.primary_outputs.append(net)

    def reset_values(self) -> None:
        """Set every net to X (unknown)."""
        for net in self.nets.values():
            net.value = FiveLogic.X

    # -- info -------------------------------------------------------------

    def summary(self) -> str:
        real_gates = [g for g in self.gates.values() if g.gate_type != GateType.PI]
        return (
            f"Circuit  PIs={len(self.primary_inputs)}  "
            f"POs={len(self.primary_outputs)}  "
            f"Gates={len(real_gates)}  "
            f"Nets={len(self.nets)}  "
            f"Levels={self.max_level}"
        )

    def __repr__(self) -> str:
        return self.summary()
