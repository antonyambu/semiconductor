"""
Fault model and **fault equivalence collection** for stuck-at fault testing.

This module provides:

1.  A ``Fault`` data-class representing a single-stuck-at fault on a net.
2.  ``generate_all_faults`` – enumerates every possible SA-0 / SA-1 fault.
3.  ``compute_fault_equivalence`` – implements the **structural fault
    equivalence / collapsing** algorithm that removes provably-equivalent
    faults, producing a reduced fault list.

Structural fault equivalence rules
-----------------------------------
For a gate with single-fanout inputs the following faults are equivalent
and can be represented by *one* representative (the output fault):

==========  ============================================  ===============
Gate type   Equivalent input fault                        Output repr.
==========  ============================================  ===============
AND         every input SA-0                              output SA-0
NAND        every input SA-0                              output SA-1
OR          every input SA-1                              output SA-1
NOR         every input SA-1                              output SA-0
NOT         input SA-0  /  input SA-1                     output SA-1  /  output SA-0
BUF         input SA-0  /  input SA-1                     output SA-0  /  output SA-1
==========  ============================================  ===============

*Multi-fanout* (stem) input nets are **not** collapsed because a stem
fault and individual branch faults are not structurally equivalent.

The algorithm processes gates in **levelized order** (requires the circuit
to be levelized first) so that equivalence information propagates correctly
from inputs toward outputs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

from .circuit import Circuit, Gate, GateType


# ── Fault data class ────────────────────────────────────────────────────

@dataclass(frozen=True, order=True)
class Fault:
    """
    A single stuck-at fault.

    Attributes
    ----------
    net_name : str
        Name of the net on which the fault is located.
    stuck_at : int
        Stuck-at value (0 or 1).
    """
    net_name: str
    stuck_at: int          # 0 or 1

    def __repr__(self) -> str:
        return f"{self.net_name} SA-{self.stuck_at}"


# ── Fault enumeration ──────────────────────────────────────────────────

def generate_all_faults(circuit: Circuit) -> List[Fault]:
    """Return the *uncollapsed* fault list (SA-0 and SA-1 for every net)."""
    faults: List[Fault] = []
    for net_name in sorted(circuit.nets.keys(), key=_sort_key):
        faults.append(Fault(net_name=net_name, stuck_at=0))
        faults.append(Fault(net_name=net_name, stuck_at=1))
    return faults


# ── Fault equivalence / collapsing ─────────────────────────────────────

def compute_fault_equivalence(
    circuit: Circuit,
) -> Tuple[List[Fault], Dict[str, List[Fault]]]:
    """
    Compute structural fault equivalence and return a collapsed fault list.

    Parameters
    ----------
    circuit : Circuit
        Must already be **levelized** (call ``levelize(circuit)`` first).

    Returns
    -------
    collapsed : list[Fault]
        Reduced fault list with one representative per equivalence class.
    equivalence_classes : dict[str, list[Fault]]
        Maps the representative fault's ``repr()`` to the list of all
        faults it represents (including itself).

    Algorithm
    ---------
    1. Start with the set of all 2·|nets| faults.
    2. Process gates **level by level** (from PIs toward POs).
    3. For each gate, apply the structural equivalence rules above.
    4. Equivalent input faults are *removed* (the output fault is kept
       as the representative).
    5. Whatever remains is the collapsed fault list.
    """
    # Full set of faults (as tuples for efficient set operations)
    all_faults: Set[Tuple[str, int]] = set()
    for net in circuit.nets.values():
        all_faults.add((net.name, 0))
        all_faults.add((net.name, 1))

    total_before = len(all_faults)

    # Track which faults have been removed (collapsed into output fault)
    removed: Set[Tuple[str, int]] = set()

    # Equivalence class map:  representative -> [equivalent faults]
    eq_map: Dict[Tuple[str, int], List[Tuple[str, int]]] = {}

    # Process gates level by level
    for level in range(1, circuit.max_level + 1):
        for gate in circuit.gates_by_level.get(level, []):
            _collapse_gate(gate, removed, eq_map)

    # ── Build output ────────────────────────────────────────────────
    collapsed_set = all_faults - removed
    collapsed = sorted(
        [Fault(net_name=n, stuck_at=s) for n, s in collapsed_set],
        key=lambda f: (_sort_key(f.net_name), f.stuck_at),
    )

    # Build readable equivalence-class dict
    equivalence_classes: Dict[str, List[Fault]] = {}
    for rep, members in eq_map.items():
        rep_fault = Fault(net_name=rep[0], stuck_at=rep[1])
        equivalence_classes[repr(rep_fault)] = [
            Fault(net_name=n, stuck_at=s) for n, s in members
        ]

    return collapsed, equivalence_classes


# ── Internal helpers ────────────────────────────────────────────────────

def _collapse_gate(
    gate: Gate,
    removed: Set[Tuple[str, int]],
    eq_map: Dict[Tuple[str, int], List[Tuple[str, int]]],
) -> None:
    """Apply structural equivalence rules for a single gate."""
    gt = gate.gate_type
    out = gate.output.name

    if gt in (GateType.AND, GateType.NAND):
        # Controlling value is 0.
        # AND : all inputs SA-0 ≡ output SA-0
        # NAND: all inputs SA-0 ≡ output SA-1
        out_sa = 0 if gt == GateType.AND else 1
        _collapse_controlling(gate, ctrl_sa=0, out_name=out, out_sa=out_sa,
                              removed=removed, eq_map=eq_map)

    elif gt in (GateType.OR, GateType.NOR):
        # Controlling value is 1.
        # OR : all inputs SA-1 ≡ output SA-1
        # NOR: all inputs SA-1 ≡ output SA-0
        out_sa = 1 if gt == GateType.OR else 0
        _collapse_controlling(gate, ctrl_sa=1, out_name=out, out_sa=out_sa,
                              removed=removed, eq_map=eq_map)

    elif gt == GateType.NOT:
        inp = gate.inputs[0]
        if len(inp.fanout_gates) == 1:
            # input SA-0 ≡ output SA-1 ;  input SA-1 ≡ output SA-0
            _mark_equivalent(out, 1, inp.name, 0, removed, eq_map)
            _mark_equivalent(out, 0, inp.name, 1, removed, eq_map)

    elif gt == GateType.BUF:
        inp = gate.inputs[0]
        if len(inp.fanout_gates) == 1:
            # input SA-v ≡ output SA-v
            _mark_equivalent(out, 0, inp.name, 0, removed, eq_map)
            _mark_equivalent(out, 1, inp.name, 1, removed, eq_map)

    # XOR / XNOR – no simple structural equivalence; keep all faults.


def _collapse_controlling(
    gate: Gate,
    ctrl_sa: int,
    out_name: str,
    out_sa: int,
    removed: Set[Tuple[str, int]],
    eq_map: Dict[Tuple[str, int], List[Tuple[str, int]]],
) -> None:
    """Collapse controlling-value faults on single-fanout inputs."""
    for inp in gate.inputs:
        if len(inp.fanout_gates) == 1:            # single fanout → equivalent
            _mark_equivalent(out_name, out_sa, inp.name, ctrl_sa,
                             removed, eq_map)


def _mark_equivalent(
    rep_net: str, rep_sa: int,
    eq_net: str,  eq_sa: int,
    removed: Set[Tuple[str, int]],
    eq_map: Dict[Tuple[str, int], List[Tuple[str, int]]],
) -> None:
    """Record that (*eq_net*, *eq_sa*) is equivalent to (*rep_net*, *rep_sa*)."""
    if (eq_net, eq_sa) in removed:
        return                              # already collapsed elsewhere
    removed.add((eq_net, eq_sa))
    rep = (rep_net, rep_sa)
    eq_map.setdefault(rep, [rep])           # include the representative itself
    eq_map[rep].append((eq_net, eq_sa))


def _sort_key(name: str):
    """Sort net names numerically when possible, alphabetically otherwise."""
    try:
        return (0, int(name), name)
    except ValueError:
        return (1, 0, name)
