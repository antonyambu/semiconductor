"""
Main driver for the PODEM ATPG tool.

Usage examples::

    # Auto-generate collapsed fault list and run PODEM
    python -m podem_atpg examples/c17.bench

    # Provide an explicit fault list
    python -m podem_atpg examples/c17.bench --fault-list faults.txt

    # Save results to a file
    python -m podem_atpg examples/c17.bench -o results.txt
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Dict, List, Optional, TextIO, Tuple

from .circuit import Circuit
from .fault import Fault, generate_all_faults, compute_fault_equivalence
from .levelization import levelize
from .netlist_parser import parse_bench, parse_fault_list
from .podem import PODEMSolver


# ── High-level orchestration ────────────────────────────────────────────

def run_atpg(
    netlist_path: str,
    fault_list_path: Optional[str] = None,
    max_backtracks: int = 50,
) -> Tuple[Circuit, List[Fault], List[Tuple[Fault, Optional[Dict[str, str]]]]]:
    """
    Execute the full PODEM ATPG flow.

    Parameters
    ----------
    netlist_path : str
        Path to an ISCAS *.bench* netlist file.
    fault_list_path : str or None
        Optional path to a fault-list file.  When ``None`` the collapsed
        fault list is generated automatically via fault equivalence.
    max_backtracks : int
        Per-fault backtrack limit for PODEM.

    Returns
    -------
    circuit : Circuit
    fault_list : list[Fault]
    results : list[tuple[Fault, dict | None]]
        Each entry is ``(fault, test_vector_or_None)``.
    """
    # ── Step 1: Parse netlist ───────────────────────────────────────
    circuit = parse_bench(netlist_path)

    # ── Step 2: Levelize the circuit ────────────────────────────────
    levelize(circuit)

    # ── Step 3: Build fault list ────────────────────────────────────
    if fault_list_path:
        fault_list = parse_fault_list(fault_list_path)
    else:
        all_faults = generate_all_faults(circuit)
        fault_list, eq_classes = compute_fault_equivalence(circuit)

    # ── Step 4: Run PODEM for every fault ───────────────────────────
    solver = PODEMSolver(circuit, max_backtracks=max_backtracks)
    results: List[Tuple[Fault, Optional[Dict[str, str]]]] = []

    for fault in fault_list:
        test = solver.solve(fault)
        results.append((fault, test))

    return circuit, fault_list, results


# ── Pretty-printing ─────────────────────────────────────────────────────

def _print_banner(text: str, out: TextIO) -> None:
    border = "=" * 70
    out.write(f"\n{border}\n  {text}\n{border}\n")


def print_report(
    netlist_path: str,
    circuit: Circuit,
    all_fault_count: int,
    fault_list: List[Fault],
    eq_classes: Optional[Dict[str, List[Fault]]],
    results: List[Tuple[Fault, Optional[Dict[str, str]]]],
    elapsed: float,
    out: TextIO = sys.stdout,
) -> None:
    """Write a formatted ATPG report."""

    pi_names = [pi.name for pi in circuit.primary_inputs]

    # ── Header ──────────────────────────────────────────────────────
    _print_banner("PODEM ATPG — Test Generation Report", out)
    out.write(f"\n  Netlist       : {netlist_path}\n")
    out.write(f"  {circuit.summary()}\n")
    out.write(f"  Total faults  : {all_fault_count}\n")
    out.write(f"  Collapsed     : {len(fault_list)}\n")
    out.write(f"  Elapsed       : {elapsed:.3f} s\n")

    # ── Levelization ────────────────────────────────────────────────
    _print_banner("Step 1 — Circuit Levelization", out)
    for level in range(circuit.max_level + 1):
        gates = circuit.gates_by_level.get(level, [])
        if not gates:
            nets_at_level = [n.name for n in circuit.primary_inputs]
            out.write(f"  Level {level:2d} : PIs  {nets_at_level}\n")
        else:
            gate_strs = [f"{g.output.name}={g.gate_type.name}({','.join(i.name for i in g.inputs)})"
                         for g in gates]
            out.write(f"  Level {level:2d} : {', '.join(gate_strs)}\n")

    # ── Fault equivalence ───────────────────────────────────────────
    _print_banner("Step 2 — Fault Equivalence (Collapsed Fault List)", out)
    if eq_classes:
        out.write(f"\n  Equivalence classes ({len(eq_classes)} classes, "
                  f"{all_fault_count - len(fault_list)} faults removed):\n\n")
        for rep, members in sorted(eq_classes.items()):
            members_str = ", ".join(repr(m) for m in members)
            out.write(f"    {rep:18s}  ← {{ {members_str} }}\n")

    out.write(f"\n  Collapsed fault list ({len(fault_list)} faults):\n")
    for i, f in enumerate(fault_list, 1):
        out.write(f"    {i:3d}. {f}\n")

    # ── Test vectors ────────────────────────────────────────────────
    _print_banner("Step 3 — PODEM Test Vectors", out)

    header_pi = "  ".join(f"{p:>4s}" for p in pi_names)
    out.write(f"\n  {'Fault':20s}  {header_pi}   Result\n")
    out.write(f"  {'─'*20}  {'─'*len(header_pi)}   {'─'*12}\n")

    detected = 0
    for fault, test in results:
        if test is not None:
            detected += 1
            vec = "  ".join(f"{test[p]:>4s}" for p in pi_names)
            out.write(f"  {repr(fault):20s}  {vec}   DETECTED\n")
        else:
            vec = "  ".join(f"{'--':>4s}" for _ in pi_names)
            out.write(f"  {repr(fault):20s}  {vec}   ABORTED\n")

    # ── Coverage summary ────────────────────────────────────────────
    coverage = 100.0 * detected / len(fault_list) if fault_list else 0.0
    _print_banner("Summary", out)
    out.write(f"\n  Faults tested   : {len(fault_list)}\n")
    out.write(f"  Detected        : {detected}\n")
    out.write(f"  Not detected    : {len(fault_list) - detected}\n")
    out.write(f"  Fault coverage  : {coverage:.2f} %\n\n")


# ── CLI ─────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="podem_atpg",
        description="PODEM ATPG — generate test vectors for stuck-at faults",
    )
    parser.add_argument(
        "netlist",
        help="Path to ISCAS .bench netlist file",
    )
    parser.add_argument(
        "--fault-list", "-f",
        default=None,
        help="Path to a fault-list file (auto-generated if omitted)",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Write report to this file (default: stdout)",
    )
    parser.add_argument(
        "--max-backtracks", "-b",
        type=int, default=50,
        help="Backtrack limit per fault (default 50)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    # ── Parse & levelize ────────────────────────────────────────────
    circuit = parse_bench(args.netlist)
    levelize(circuit)

    # ── Fault list ──────────────────────────────────────────────────
    eq_classes: Optional[Dict[str, List[Fault]]] = None
    all_faults = generate_all_faults(circuit)
    all_fault_count = len(all_faults)

    if args.fault_list:
        fault_list = parse_fault_list(args.fault_list)
    else:
        fault_list, eq_classes = compute_fault_equivalence(circuit)

    # ── PODEM ───────────────────────────────────────────────────────
    solver = PODEMSolver(circuit, max_backtracks=args.max_backtracks)
    results: List[Tuple[Fault, Optional[Dict[str, str]]]] = []

    t0 = time.perf_counter()
    for fault in fault_list:
        test = solver.solve(fault)
        results.append((fault, test))
    elapsed = time.perf_counter() - t0

    # ── Report ──────────────────────────────────────────────────────
    out: TextIO = sys.stdout
    if args.output:
        out = open(args.output, "w", encoding="utf-8")

    try:
        print_report(
            netlist_path=args.netlist,
            circuit=circuit,
            all_fault_count=all_fault_count,
            fault_list=fault_list,
            eq_classes=eq_classes,
            results=results,
            elapsed=elapsed,
            out=out,
        )
    finally:
        if out is not sys.stdout:
            out.close()
            print(f"Report written to {args.output}")


if __name__ == "__main__":
    main()
