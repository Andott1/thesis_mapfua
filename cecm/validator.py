"""Independent plan validator (Section 3.7). Shares no code with Stage B."""
from __future__ import annotations

from typing import Dict, List, Tuple

from .model import Cell, Instance


def _adjacent(a: Cell, b: Cell) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def validate(inst: Instance, routes: List[List[Cell]], plan: List[Dict[str, Cell]],
             budget: List[str], claimed_nua: int) -> Tuple[bool, List[str], int]:
    errs: List[str] = []
    A = [a for a, _, _ in inst.assigned]
    U = [u for u, _ in inst.unassigned]
    ids = A + U
    if len(set(ids)) != len(ids):
        errs.append("duplicate agent label")
    init = {a: s for a, s, _ in inst.assigned}
    init.update(dict(inst.unassigned))
    if len(set(init.values())) != len(init):
        errs.append("initial occupancy not unique")
    if not plan or plan[0] != init:
        errs.append("plan does not begin at the initial state")
        return False, errs, -1
    ridx = [{c: k for k, c in enumerate(r)} for r in routes]
    for t, st in enumerate(plan):
        if set(st) != set(ids):
            errs.append(f"t={t}: agent set changed")
        if len(set(st.values())) != len(st):
            errs.append(f"t={t}: two agents share a cell")
        for v in st.values():
            if v not in inst.cells:
                errs.append(f"t={t}: off-graph position {v}")
        for i, a in enumerate(A):
            if st[a] not in ridx[i]:
                errs.append(f"t={t}: {a} left its route")
        if t == 0:
            continue
        prev = plan[t - 1]
        for x in ids:
            if prev[x] != st[x] and not _adjacent(prev[x], st[x]):
                errs.append(f"t={t}: {x} jumped")
        for x in ids:
            for y in ids:
                if x < y and prev[x] == st[y] and prev[y] == st[x] and prev[x] != st[x]:
                    errs.append(f"t={t}: swap {x}<->{y}")
        for i, a in enumerate(A):
            k0, k1 = ridx[i].get(prev[a]), ridx[i].get(st[a])
            if k0 is not None and k1 is not None and k1 not in (k0, k0 + 1):
                errs.append(f"t={t}: {a} did not wait or advance along its route")
    last = plan[-1]
    for (a, _, g) in inst.assigned:
        if last[a] != g:
            errs.append(f"final: {a} not at goal")
    moved = {u for u in U if any(st[u] != plan[0][u] for st in plan)}
    nua = len(moved)
    if nua != claimed_nua:
        errs.append(f"recounted NUA {nua} != solver cost {claimed_nua}")
    if not moved <= set(budget):
        errs.append("an agent outside the budget moved")
    return not errs, errs, nua
