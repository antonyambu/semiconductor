"""
Circuit levelization algorithm.

Levelization assigns an integer *level* to every gate and net so that
gates can be evaluated in topological (level) order:

- Primary inputs are at **level 0**.
- A gate's level equals ``max(level of all its input nets) + 1``.

The algorithm uses BFS with in-degree counting to guarantee correct
topological ordering and runs in O(|gates| + |nets|) time.
"""

from collections import deque
from typing import Dict, List

from .circuit import Circuit, Gate, GateType


def levelize(circuit: Circuit) -> int:
    """
    Assign levels to every gate and net in *circuit*.

    After this call:

    * ``gate.level`` and ``gate.output.level`` are set for every gate.
    * ``circuit.max_level`` holds the deepest level.
    * ``circuit.gates_by_level`` maps level → list of (non-PI) gates.

    Returns
    -------
    int
        The maximum level (circuit depth).
    """
    # ── 1. Count unresolved (not-yet-leveled) inputs per non-PI gate ────
    unresolved: Dict[str, int] = {}
    for gate in circuit.gates.values():
        if gate.gate_type == GateType.PI:
            continue
        unresolved[gate.name] = len(gate.inputs)

    # ── 2. Seed the BFS with gates whose inputs are all at level 0 ──────
    queue: deque[Gate] = deque()

    for pi_net in circuit.primary_inputs:
        pi_net.level = 0
        for fanout_gate in pi_net.fanout_gates:
            unresolved[fanout_gate.name] -= 1
            if unresolved[fanout_gate.name] == 0:
                queue.append(fanout_gate)

    # ── 3. BFS – process each gate exactly once ─────────────────────────
    max_level = 0

    while queue:
        gate = queue.popleft()

        # Level = 1 + deepest input
        gate.level = max(inp.level for inp in gate.inputs) + 1
        gate.output.level = gate.level
        if gate.level > max_level:
            max_level = gate.level

        # Propagate to fanout gates
        for fanout_gate in gate.output.fanout_gates:
            unresolved[fanout_gate.name] -= 1
            if unresolved[fanout_gate.name] == 0:
                queue.append(fanout_gate)

    # ── 4. Build a level → gates lookup for fast simulation ─────────────
    gates_by_level: Dict[int, List[Gate]] = {lv: [] for lv in range(max_level + 1)}
    for gate in circuit.gates.values():
        if gate.gate_type != GateType.PI and gate.level >= 0:
            gates_by_level[gate.level].append(gate)

    circuit.max_level = max_level
    circuit.gates_by_level = gates_by_level
    return max_level
