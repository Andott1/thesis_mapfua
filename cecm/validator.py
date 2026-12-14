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


def validate_mode(inst: Instance, routes: List[List[Cell]], plan, budget: List[str],
                  claimed_nua: int, mode: str) -> Tuple[bool, List[str], int]:
    """Validator for the E3/E7 variants (shares no code with stage_b_modes).

    unrestricted: assigned agents may go anywhere; all at goals at the end.
    reachability: an assigned agent waits or advances along its route until
        its first arrival, then moves freely on the grid; each must arrive.
    disappear: as reachability, but the agent is off the grid (None) after
        its first arrival.
    """
    errs: List[str] = []
    A = [a for a, _, _ in inst.assigned]
    goals = {a: g for a, _, g in inst.assigned}
    U = [u for u, _ in inst.unassigned]
    ids = A + U
    init = {a: s for a, s, _ in inst.assigned}
    init.update(dict(inst.unassigned))
    if not plan:
        return False, ["empty plan"], -1
    first = dict(plan[0])
    for a in A:
        if mode == "disappear" and first[a] is None and init[a] == goals[a]:
            first[a] = init[a]
    if first != init:
        errs.append("plan does not begin at the initial state")
        return False, errs, -1
    ridx = [{c: k for k, c in enumerate(r)} for r in routes]
    arrived = {a: init[a] == goals[a] for a in A}
    for t, st in enumerate(plan):
        if set(st) != set(ids):
            errs.append(f"t={t}: agent set changed")
        occ = [v for v in st.values() if v is not None]
        if len(set(occ)) != len(occ):
            errs.append(f"t={t}: two agents share a cell")
        for x, v in st.items():
            if v is None and not (mode == "disappear" and x in A):
                errs.append(f"t={t}: {x} missing")
            elif v is not None and v not in inst.cells:
                errs.append(f"t={t}: off-graph position {v}")
        if t == 0:
            continue
        prev = plan[t - 1]
        for x in ids:
            p, c = prev[x], st[x]
            if p is None:
                if c is not None:
                    errs.append(f"t={t}: {x} reappeared")
                continue
            if c is None:
                continue
            if p != c and abs(p[0] - c[0]) + abs(p[1] - c[1]) != 1:
                errs.append(f"t={t}: {x} jumped")
        for x in ids:
            for y in ids:
                if x < y and None not in (prev[x], prev[y], st[x], st[y]) and \
                        prev[x] == st[y] and prev[y] == st[x] and prev[x] != st[x]:
                    errs.append(f"t={t}: swap {x}<->{y}")
        for i, a in enumerate(A):
            if mode == "unrestricted" or arrived[a]:
                continue
            k0 = ridx[i].get(prev[a])
            nxt = st[a]
            if nxt is None:      # disappeared: must have stepped onto its goal
                if mode != "disappear" or k0 is None or k0 + 1 != len(routes[i]) - 1:
                    errs.append(f"t={t}: {a} left the grid before reaching its goal")
                arrived[a] = True
                continue
            k1 = ridx[i].get(nxt)
            if k0 is None or k1 is None or k1 not in (k0, k0 + 1):
                errs.append(f"t={t}: {a} did not wait or advance along its route before arrival")
            if nxt == goals[a]:
                arrived[a] = True
    last = plan[-1]
    for a in A:
        if mode == "unrestricted":
            if last[a] != goals[a]:
                errs.append(f"final: {a} not at goal")
        elif not arrived[a]:
            errs.append(f"final: {a} never reached its goal")
    moved = {u for u in U if any(st[u] != plan[0][u] for st in plan)}
    nua = len(moved)
    if nua != claimed_nua:
        errs.append(f"recounted NUA {nua} != solver cost {claimed_nua}")
    if not moved <= set(budget):
        errs.append("an agent outside the budget moved")
    return not errs, errs, nua
