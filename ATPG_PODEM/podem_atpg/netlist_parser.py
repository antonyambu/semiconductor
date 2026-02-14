"""
Netlist parser for ISCAS benchmark (.bench) format and fault-list files.

Bench format
------------
::

    # comment
    INPUT(net_name)
    OUTPUT(net_name)
    output_net = GATE_TYPE(input1, input2, ...)

Supported gate keywords: AND, OR, NAND, NOR, NOT, BUF, XOR, XNOR

Fault-list format
-----------------
One fault per line::

    net_name stuck_at_value      # e.g.  10 0   means net 10 SA-0
"""

import re
from typing import List

from .circuit import Circuit, Gate, GateType, Net
from .fault import Fault


# ── Bench parser ────────────────────────────────────────────────────────

def parse_bench(filepath: str) -> Circuit:
    """
    Parse an ISCAS *.bench* netlist file and return a :class:`Circuit`.

    Raises ``ValueError`` for unrecognised gate types or malformed lines.
    """
    circuit = Circuit()

    with open(filepath, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            # INPUT(net)
            m = re.match(r"INPUT\s*\(\s*(\w+)\s*\)", line, re.IGNORECASE)
            if m:
                circuit.add_primary_input(m.group(1))
                continue

            # OUTPUT(net)
            m = re.match(r"OUTPUT\s*\(\s*(\w+)\s*\)", line, re.IGNORECASE)
            if m:
                circuit.add_primary_output(m.group(1))
                continue

            # net = GATE(in1, in2, ...)
            m = re.match(
                r"(\w+)\s*=\s*(\w+)\s*\(\s*([^)]+)\s*\)", line, re.IGNORECASE
            )
            if m:
                out_name       = m.group(1)
                gate_type_str  = m.group(2).upper()
                input_names    = [n.strip() for n in m.group(3).split(",")]

                try:
                    gate_type = GateType[gate_type_str]
                except KeyError:
                    raise ValueError(
                        f"Unknown gate type '{gate_type_str}' in: {line}"
                    )

                out_net    = circuit.get_or_create_net(out_name)
                input_nets = [circuit.get_or_create_net(n) for n in input_names]

                gate = Gate(
                    name=f"{gate_type_str}_{out_name}",
                    gate_type=gate_type,
                    inputs=input_nets,
                    output=out_net,
                )
                out_net.driver = gate
                for inet in input_nets:
                    inet.fanout_gates.append(gate)

                circuit.add_gate(gate)
                continue

            # Skip blank / unrecognised lines silently
    return circuit


# ── Fault-list parser ───────────────────────────────────────────────────

def parse_fault_list(filepath: str) -> List[Fault]:
    """
    Parse a text file containing one stuck-at fault per line.

    Accepted formats (whitespace-separated)::

        net_name  stuck_at_value      # e.g. ``10  0``
        net_name  SA-stuck_at_value   # e.g. ``10  SA-0``
    """
    faults: List[Fault] = []
    with open(filepath, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            net_name = parts[0]
            sa_str   = parts[1].upper().replace("SA-", "").replace("SA", "")
            try:
                sa_val = int(sa_str)
            except ValueError:
                continue
            if sa_val not in (0, 1):
                continue
            faults.append(Fault(net_name=net_name, stuck_at=sa_val))
    return faults
