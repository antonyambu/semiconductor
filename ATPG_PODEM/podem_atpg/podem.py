"""
PODEM (Path-Oriented Decision Making) ATPG algorithm.

This is the core test-generation engine.  For a given stuck-at fault it
searches for a primary-input assignment (test vector) that **detects** the
fault, i.e. produces a different value at some primary output compared to
the good circuit.

Algorithm outline
-----------------
1.  **Objective** – decide what value is needed on which internal net.
    *  If the fault is not yet activated → set the fault site to the
       activation value (opposite of the stuck-at value).
    *  If the fault is activated → pick a gate on the **D-frontier** and
       set one of its unassigned inputs to the non-controlling value so
       that D / D' can propagate.
2.  **Backtrace** – map the objective back to a primary-input assignment
    by tracing through the circuit toward the inputs, following inversion
    parity.
3.  **Imply** – forward-simulate (five-valued) the entire circuit from
    the current PI assignments, injecting D / D' at the fault site.
4.  **Recursion & backtracking** – if the current assignment leads to
    failure try the complement; if both fail, undo and return FAILURE.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .circuit import Circuit, Gate, GateType, Net, FiveLogic
from .fault import Fault
from .logic_sim import eval_gate, invert

# Short aliases
ZERO  = FiveLogic.ZERO
ONE   = FiveLogic.ONE
X     = FiveLogic.X
D     = FiveLogic.D
D_BAR = FiveLogic.D_BAR


class PODEMSolver:
    """
    PODEM-based automatic test-pattern generator.

    Parameters
    ----------
    circuit : Circuit
        A levelized combinational circuit.
    max_backtracks : int
        Abort a single fault after this many backtracks (default 50).
    """

    def __init__(self, circuit: Circuit, max_backtracks: int = 50) -> None:
        self.circuit = circuit
        self.max_backtracks = max_backtracks
        # per-solve state
        self._pi_assign: Dict[str, FiveLogic] = {}
        self._backtracks: int = 0

    # ── public API ──────────────────────────────────────────────────

    def solve(self, fault: Fault) -> Optional[Dict[str, str]]:
        """
        Try to find a test vector that detects *fault*.

        Returns
        -------
        dict or None
            A mapping ``{pi_name: '0'|'1'|'x'}`` if a test was found,
            otherwise ``None`` (fault is potentially redundant or the
            backtrack limit was reached).
        """
        # Validate fault
        if fault.net_name not in self.circuit.nets:
            return None

        # Initialise PI assignments to X
        self._pi_assign = {
            pi.name: X for pi in self.circuit.primary_inputs
        }
        self._backtracks = 0

        # Initial implication (all X)
        self._imply(fault)

        if self._podem_recursive(fault):
            return {
                name: str(val)
                for name, val in self._pi_assign.items()
            }
        return None

    # ── PODEM recursion ─────────────────────────────────────────────

    def _podem_recursive(self, fault: Fault) -> bool:
        # 1. Success check
        if self._fault_detected():
            return True
        # 2. Failure check
        if not self._test_possible(fault):
            return False
        if self._backtracks >= self.max_backtracks:
            return False

        # 3. Objective
        objective = self._get_objective(fault)
        if objective is None:
            return False
        obj_net, obj_val = objective

        # 4. Backtrace to a PI
        pi_net, pi_val = self._backtrace(obj_net, obj_val)

        # Guard: backtrace must reach an *unassigned* PI
        if not pi_net.is_primary_input:
            return False
        if self._pi_assign.get(pi_net.name, X) != X:
            return False

        # 5. Try pi_val, then its complement
        for attempt in range(2):
            value = pi_val if attempt == 0 else invert(pi_val)
            self._pi_assign[pi_net.name] = value
            self._imply(fault)

            if self._podem_recursive(fault):
                return True

            self._backtracks += 1
            if self._backtracks >= self.max_backtracks:
                break

        # 6. Backtrack – undo assignment
        self._pi_assign[pi_net.name] = X
        self._imply(fault)
        return False

    # ── Forward implication (simulation) ────────────────────────────

    def _imply(self, fault: Fault) -> None:
        """
        Forward-simulate the circuit from the current PI assignments,
        injecting the stuck-at fault at the fault site.
        """
        ckt = self.circuit

        # Reset every net to X
        for net in ckt.nets.values():
            net.value = X

        # Apply PI assignments
        for pi in ckt.primary_inputs:
            pi.value = self._pi_assign.get(pi.name, X)

        # Inject fault on PI (if applicable)
        fault_net = ckt.nets.get(fault.net_name)
        if fault_net and fault_net.is_primary_input:
            fault_net.value = self._inject(fault_net.value, fault.stuck_at)

        # Level-order forward simulation
        for level in range(1, ckt.max_level + 1):
            for gate in ckt.gates_by_level.get(level, []):
                input_vals = [inp.value for inp in gate.inputs]
                gate.output.value = eval_gate(gate.gate_type, input_vals)

                # Inject fault at the fault site
                if gate.output.name == fault.net_name:
                    gate.output.value = self._inject(
                        gate.output.value, fault.stuck_at
                    )

    @staticmethod
    def _inject(good_val: FiveLogic, stuck_at: int) -> FiveLogic:
        """
        Given the good-circuit value at the fault site, return the
        five-valued logic value after fault injection.
        """
        if good_val == X:
            return X
        # Extract the Boolean good value
        if good_val in (ONE, D):
            gv = 1
        elif good_val in (ZERO, D_BAR):
            gv = 0
        else:
            return X
        # Compare with SA value
        if gv == stuck_at:
            return ZERO if stuck_at == 0 else ONE   # no fault effect
        # Fault activated
        return D if gv == 1 else D_BAR

    # ── Detection & feasibility ─────────────────────────────────────

    def _fault_detected(self) -> bool:
        """Return True if D or D' appears at any primary output."""
        return any(
            po.value in (D, D_BAR)
            for po in self.circuit.primary_outputs
        )

    def _test_possible(self, fault: Fault) -> bool:
        """
        Return False only when it can be determined that no test is
        possible from the current state; True otherwise (optimistic).
        """
        # Already detected?
        if self._fault_detected():
            return True

        fault_net = self.circuit.nets[fault.net_name]

        # Fault not yet activated
        if fault_net.value not in (D, D_BAR):
            # If the fault-site value is determined and matches SA,
            # activation is blocked (but maybe upstream PIs are still X)
            if fault_net.value == ZERO and fault.stuck_at == 0:
                return self._has_x_in_fanin(fault_net)
            if fault_net.value == ONE and fault.stuck_at == 1:
                return self._has_x_in_fanin(fault_net)
            return True   # fault site still X or opposing value

        # Fault activated – need a non-empty D-frontier
        return len(self._d_frontier()) > 0

    def _has_x_in_fanin(self, net: Net) -> bool:
        """Check if any PI in the transitive fanin of *net* is still X."""
        visited = set()
        stack = [net]
        while stack:
            n = stack.pop()
            if n.name in visited:
                continue
            visited.add(n.name)
            if n.is_primary_input:
                if n.value == X:
                    return True
                continue
            if n.driver and n.driver.gate_type != GateType.PI:
                for inp in n.driver.inputs:
                    stack.append(inp)
        return False

    # ── D-frontier ──────────────────────────────────────────────────

    def _d_frontier(self) -> List[Gate]:
        """
        Return gates on the D-frontier.

        A gate is on the D-frontier when its output is X **and** at least
        one of its inputs carries D or D'.
        """
        frontier: List[Gate] = []
        for gate in self.circuit.gates.values():
            if gate.gate_type == GateType.PI:
                continue
            if gate.output.value != X:
                continue
            if any(inp.value in (D, D_BAR) for inp in gate.inputs):
                frontier.append(gate)
        return frontier

    # ── Objective determination ─────────────────────────────────────

    def _get_objective(self, fault: Fault) -> Optional[Tuple[Net, FiveLogic]]:
        """
        Return ``(net, desired_value)`` – the current PODEM objective.

        *  Phase 1 (fault activation): drive the fault-site net to the
           value opposite to SA.
        *  Phase 2 (fault propagation): set an unassigned D-frontier
           gate input to the non-controlling value.
        """
        fault_net = self.circuit.nets[fault.net_name]

        # Phase 1 – activate the fault
        if fault_net.value not in (D, D_BAR):
            target = ONE if fault.stuck_at == 0 else ZERO
            return (fault_net, target)

        # Phase 2 – propagate through D-frontier
        d_front = self._d_frontier()
        if not d_front:
            return None

        gate = d_front[0]
        nc = self._non_controlling(gate.gate_type)

        for inp in gate.inputs:
            if inp.value == X:
                return (inp, nc)
        return None

    # ── Backtrace ───────────────────────────────────────────────────

    def _backtrace(
        self, obj_net: Net, obj_val: FiveLogic
    ) -> Tuple[Net, FiveLogic]:
        """
        Trace from the objective net back to an unassigned primary input,
        adjusting the desired value according to inversion parity.
        """
        net = obj_net
        value = obj_val

        while not net.is_primary_input:
            gate = net.driver
            if gate is None or gate.gate_type == GateType.PI:
                break

            # Flip value through inverting gates
            if gate.gate_type in (
                GateType.NAND, GateType.NOR,
                GateType.NOT,  GateType.XNOR,
            ):
                value = invert(value)

            # Pick the first unassigned input
            chosen: Optional[Net] = None
            for inp in gate.inputs:
                if inp.value == X:
                    chosen = inp
                    break

            if chosen is None:
                # all inputs already assigned – stop here
                break
            net = chosen

        return (net, value)

    # ── Utility ─────────────────────────────────────────────────────

    @staticmethod
    def _non_controlling(gate_type: GateType) -> FiveLogic:
        """Return the non-controlling value for *gate_type*."""
        if gate_type in (GateType.AND, GateType.NAND):
            return ONE
        if gate_type in (GateType.OR, GateType.NOR):
            return ZERO
        # XOR / XNOR – no controlling value; use 0 as heuristic
        return ZERO
