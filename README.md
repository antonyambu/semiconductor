# PODEM ATPG Tool

A Python implementation of the **PODEM** (Path-Oriented Decision Making)
Automatic Test Pattern Generation algorithm for stuck-at fault testing of
combinational digital circuits.

---

## Features

| Feature | Description |
|---|---|
| **Circuit Levelization** | BFS-based topological level assignment for correct simulation order |
| **Fault Equivalence Collection** | Structural fault equivalence / collapsing to minimize the fault list |
| **PODEM Algorithm** | Recursive test-pattern search with backtracking, D-frontier tracking, and five-valued (D-algebra) logic simulation |
| **Bench Format Support** | Reads ISCAS `.bench` netlist files (AND, OR, NAND, NOR, NOT, BUF, XOR, XNOR) |

---

## Project Structure

```
podem_atpg/
├── __init__.py          # Package exports
├── __main__.py          # python -m podem_atpg entry point
├── circuit.py           # Core data structures: Circuit, Gate, Net, enums
├── logic_sim.py         # Five-valued logic (D-algebra) truth tables & eval
├── netlist_parser.py    # ISCAS bench format & fault-list parsers
├── levelization.py      # Circuit levelization algorithm
├── fault.py             # Fault model & fault equivalence collection
├── podem.py             # PODEM ATPG algorithm
└── main.py              # CLI driver and report generation

examples/
├── c17.bench            # ISCAS-85 c17 benchmark (6 NAND gates)
├── simple_and_or.bench  # Minimal AND-OR circuit
└── mixed_gates.bench    # Mixed-gate circuit with XOR, NOT, NAND
```

---

## Quick Start

### Run on the ISCAS c17 benchmark

```bash
python -m podem_atpg examples/c17.bench
```

### Provide your own fault list

```bash
python -m podem_atpg examples/c17.bench --fault-list my_faults.txt
```

### Save the report to a file

```bash
python -m podem_atpg examples/c17.bench -o report.txt
```

### CLI options

```
usage: podem_atpg [-h] [--fault-list FAULT_LIST] [--output OUTPUT]
                  [--max-backtracks MAX_BACKTRACKS]
                  netlist

positional arguments:
  netlist               Path to ISCAS .bench netlist file

optional arguments:
  --fault-list, -f      Path to a fault-list file (auto-generated if omitted)
  --output, -o          Write report to this file (default: stdout)
  --max-backtracks, -b  Backtrack limit per fault (default 50)
```

---

## Input Formats

### Netlist (ISCAS bench format)

```
# Comments start with #
INPUT(net_name)
OUTPUT(net_name)
output_net = GATE_TYPE(input1, input2, ...)
```

Supported gate types: `AND`, `OR`, `NAND`, `NOR`, `NOT`, `BUF`, `XOR`, `XNOR`

### Fault List (optional)

```
# One fault per line:  net_name  stuck_at_value
10  0
10  1
22  SA-0
```

---

## Algorithm Details

### 1. Circuit Levelization

Assigns an integer **level** to every gate and net:

- Primary inputs → level 0
- Gate level = max(input levels) + 1

Uses BFS with in-degree counting (topological sort) for O(|V|+|E|) complexity.

### 2. Fault Equivalence Collection

Reduces the fault list by identifying **structurally equivalent** faults:

| Gate | Equivalent Input Fault | Output Representative |
|------|----------------------|----------------------|
| AND  | All inputs SA-0       | Output SA-0          |
| NAND | All inputs SA-0       | Output SA-1          |
| OR   | All inputs SA-1       | Output SA-1          |
| NOR  | All inputs SA-1       | Output SA-0          |
| NOT  | Input SA-0 / SA-1     | Output SA-1 / SA-0   |
| BUF  | Input SA-0 / SA-1     | Output SA-0 / SA-1   |

> Only **single-fanout** input nets are collapsed. Multi-fanout (stem)
> faults remain separate because stem and branch faults are not
> structurally equivalent.

Processed in **level order** so that equivalences propagate correctly.

### 3. PODEM Algorithm

1. **Objective** — Decide what value is needed on which net:
   - *Fault activation*: drive the fault site to the opposite of SA value.
   - *Fault propagation*: set a D-frontier gate's unassigned input to the
     non-controlling value.

2. **Backtrace** — Trace from the objective back to a primary input,
   tracking inversion parity through NAND/NOR/NOT/XNOR gates.

3. **Imply** — Forward-simulate the circuit (five-valued D-algebra) from
   PIs to POs, injecting D/D' at the fault site.

4. **Recurse & Backtrack** — Try the chosen PI value; if that fails, try
   the complement; if both fail, undo and return failure.

### Five-Valued Logic (D-Algebra)

| Symbol | Good Circuit | Faulty Circuit |
|--------|-------------|---------------|
| 0      | 0           | 0             |
| 1      | 1           | 1             |
| X      | unknown     | unknown       |
| D      | 1           | 0             |
| D'     | 0           | 1             |

---

## Example Output (c17 benchmark)

```
======================================================================
  PODEM ATPG — Test Generation Report
======================================================================

  Netlist       : examples/c17.bench
  Circuit  PIs=5  POs=2  Gates=6  Nets=11  Levels=3
  Total faults  : 22
  Collapsed     : 16

======================================================================
  Step 1 — Circuit Levelization
======================================================================
  Level  0 : PIs  ['1', '2', '3', '6', '7']
  Level  1 : 10=NAND(1,3), 11=NAND(3,6)
  Level  2 : 16=NAND(2,11), 19=NAND(11,7)
  Level  3 : 22=NAND(10,16), 23=NAND(16,19)
  ...
```

---

## Requirements

- Python ≥ 3.8
- No external dependencies (pure Python, standard library only)
