"""
Five-valued logic (D-algebra) simulation engine.

Values
------
ZERO  (0)  – logic 0 in good and faulty circuits
ONE   (1)  – logic 1 in good and faulty circuits
X     (2)  – unknown / don't-care
D     (3)  – good = 1, faulty = 0
D_BAR (4)  – good = 0, faulty = 1

The module provides truth tables for every supported gate type and an
``eval_gate`` function that evaluates a gate on a list of five-valued inputs.
"""

from typing import List
from .circuit import GateType, FiveLogic

# Short aliases used only inside this module
_0  = FiveLogic.ZERO
_1  = FiveLogic.ONE
_X  = FiveLogic.X
_D  = FiveLogic.D
_Db = FiveLogic.D_BAR

# ── AND truth table ─────────────────────────────────────────────────────
#            0    1    X    D    D'
AND_TABLE = {
    (_0, _0): _0, (_0, _1): _0, (_0, _X): _0, (_0, _D): _0, (_0, _Db): _0,
    (_1, _0): _0, (_1, _1): _1, (_1, _X): _X, (_1, _D): _D, (_1, _Db): _Db,
    (_X, _0): _0, (_X, _1): _X, (_X, _X): _X, (_X, _D): _X, (_X, _Db): _X,
    (_D, _0): _0, (_D, _1): _D, (_D, _X): _X, (_D, _D): _D, (_D, _Db): _0,
    (_Db,_0): _0, (_Db,_1): _Db,(_Db,_X): _X, (_Db,_D): _0, (_Db,_Db): _Db,
}

# ── OR truth table ──────────────────────────────────────────────────────
OR_TABLE = {
    (_0, _0): _0, (_0, _1): _1, (_0, _X): _X, (_0, _D): _D, (_0, _Db): _Db,
    (_1, _0): _1, (_1, _1): _1, (_1, _X): _1, (_1, _D): _1, (_1, _Db): _1,
    (_X, _0): _X, (_X, _1): _1, (_X, _X): _X, (_X, _D): _X, (_X, _Db): _X,
    (_D, _0): _D, (_D, _1): _1, (_D, _X): _X, (_D, _D): _D, (_D, _Db): _1,
    (_Db,_0): _Db,(_Db,_1): _1, (_Db,_X): _X, (_Db,_D): _1, (_Db,_Db): _Db,
}

# ── NOT truth table ─────────────────────────────────────────────────────
NOT_TABLE = {_0: _1, _1: _0, _X: _X, _D: _Db, _Db: _D}

# ── XOR truth table ─────────────────────────────────────────────────────
XOR_TABLE = {
    (_0, _0): _0, (_0, _1): _1, (_0, _X): _X, (_0, _D): _D, (_0, _Db): _Db,
    (_1, _0): _1, (_1, _1): _0, (_1, _X): _X, (_1, _D): _Db,(_1, _Db): _D,
    (_X, _0): _X, (_X, _1): _X, (_X, _X): _X, (_X, _D): _X, (_X, _Db): _X,
    (_D, _0): _D, (_D, _1): _Db,(_D, _X): _X, (_D, _D): _0, (_D, _Db): _1,
    (_Db,_0): _Db,(_Db,_1): _D, (_Db,_X): _X, (_Db,_D): _1, (_Db,_Db): _0,
}


# ── Multi-input evaluation helpers ──────────────────────────────────────

def _eval_multi(table, values: List[FiveLogic]) -> FiveLogic:
    """Reduce a list of values with a binary truth table (left-fold)."""
    result = values[0]
    for v in values[1:]:
        result = table[(result, v)]
    return result


def eval_gate(gate_type: GateType, inputs: List[FiveLogic]) -> FiveLogic:
    """
    Evaluate *gate_type* on the given five-valued *inputs*.

    Supports: AND, OR, NAND, NOR, NOT, BUF, XOR, XNOR.
    """
    if gate_type == GateType.AND:
        return _eval_multi(AND_TABLE, inputs)

    if gate_type == GateType.OR:
        return _eval_multi(OR_TABLE, inputs)

    if gate_type == GateType.NAND:
        return NOT_TABLE[_eval_multi(AND_TABLE, inputs)]

    if gate_type == GateType.NOR:
        return NOT_TABLE[_eval_multi(OR_TABLE, inputs)]

    if gate_type == GateType.NOT:
        return NOT_TABLE[inputs[0]]

    if gate_type == GateType.BUF:
        return inputs[0]

    if gate_type == GateType.XOR:
        return _eval_multi(XOR_TABLE, inputs)

    if gate_type == GateType.XNOR:
        return NOT_TABLE[_eval_multi(XOR_TABLE, inputs)]

    return _X   # fallback for PI pseudo-gates etc.


def invert(value: FiveLogic) -> FiveLogic:
    """Return the complement of a five-valued logic value."""
    return NOT_TABLE.get(value, _X)
