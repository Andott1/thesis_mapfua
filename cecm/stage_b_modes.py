"""Stage B variants for the revised methodology (Sections 3.7.3 and 3.9).

* "unrestricted": assigned agents may leave their routes (global NUA-optimal
  reference for E3). Budgets are enumerated from the empty set, not from the
  direct blockers of a selected combination.
* "reachability": MAPF-RO (E7). Each assigned agent follows its selected
  route until it first reaches its goal; from then on it is marked as arrived
  and may move freely (also off its route) while staying on the grid. The
  plan succeeds once every assigned agent has arrived at least once.
* "disappear": E7 variant. An assigned agent is removed from the grid when it
  first reaches its goal.

The classical, restricted search used by the main experiments stays in
stage_b.py and is unchanged.
"""
from __future__ import annotations

import heapq
import itertools
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .model import Cell, Instance
from .stage_a import budgets, uid_order

MODES = ("unrestricted", "reachability", "disappear")


@dataclass
class ModeResult:
    mode: str
    status: str                 # optimal / exhausted / timeout / memory-limit
    nua: Optional[int]
    budget: Optional[List[str]]
    plan: Optional[List[Dict[str, Optional[Cell]]]]
    budgets_tested: int = 0
    states: int = 0
    seconds: float = 0.0


def all_budgets(inst: Instance):
    """Every subset of U, by size then identity order (starts from the empty set)."""
    U = [u for u, _ in inst.unassigned]
    for k in range(len(U) + 1):
        for comb in itertools.combinations(U, k):
            yield sorted(comb, key=uid_order(inst))


def _search_mode(inst: Instance, routes, B, mode, deadline, state_cap):
    """Search joint states. Assigned part of a state: (k, cell, arrived) per
    agent, where k is the route index while the agent is still bound to its
    route and -1 afterwards; cell is None once a 'disappear' agent has left."""
    U = dict(inst.unassigned)
    frozen = {U[u] for u in U if u not in B}
    a = len(routes)
    goals = [g for _, _, g in inst.assigned]
    nb = {c: [c] + inst.neighbors(c) for c in inst.cells}

    def init_assigned(i):
        r = routes[i]
        if mode == "unrestricted":
            return (-1, r[0], False)
        if len(r) == 1:      # start == goal: arrived at time 0
            return (-1, None if mode == "disappear" else r[0], True)
        return (0, r[0], False)

    start = tuple([init_assigned(i) for i in range(a)] + [U[u] for u in B])

    def is_goal(s):
        if mode == "unrestricted":
            return all(s[i][1] == goals[i] for i in range(a))
        return all(s[i][2] for i in range(a))

    def h(s):
        tot = 0
        for i in range(a):
            k, c, arr = s[i]
            if mode == "unrestricted":
                tot += abs(c[0] - goals[i][0]) + abs(c[1] - goals[i][1])
            elif not arr:
                tot += len(routes[i]) - 1 - k
        return tot

    def opts_assigned(i, st):
        k, c, arr = st
        if c is None:
            return [((k, None, arr), None)]
        if mode == "unrestricted" or arr:
            return [((-1, d, arr), d) for d in nb[c] if d not in frozen]
        r = routes[i]
        out = [((k, c, False), c)]
        if k + 1 < len(r):
            d = r[k + 1]
            if k + 1 == len(r) - 1:   # first arrival
                out.append(((-1, None if mode == "disappear" else d, True),
                            d if mode != "disappear" else ("gone", i, d)))
            else:
                out.append(((k + 1, d, False), d))
        return out

    def successors(s):
        cur = [s[i][1] for i in range(a)] + list(s[a:])
        n = len(cur)
        opts = [opts_assigned(i, s[i]) for i in range(a)]
        for j in range(a, n):
            opts.append([(d, d) for d in nb[cur[j]] if d not in frozen])
        taken, dest_of, choice, out = set(), {}, [None] * n, []

        def rec(i):
            if i == n:
                out.append(tuple(choice))
                return
            src = cur[i]
            for val, d in opts[i]:
                if d is None:                       # already gone
                    choice[i] = val
                    rec(i + 1)
                    continue
                cell = d[2] if isinstance(d, tuple) and d and d[0] == "gone" else d
                # an agent that disappears on arrival still enters its goal this step
                if cell in taken:
                    continue
                if src is not None and cell != src and dest_of.get(cell) == src:
                    continue
                taken.add(cell)
                if src is not None:
                    dest_of[src] = cell
                choice[i] = val
                rec(i + 1)
                taken.discard(cell)
                if src is not None:
                    del dest_of[src]
        rec(0)
        return out

    parent = {start: None}
    heap = [(h(start), 0, start)]
    tick, found = 0, None
    while heap:
        _, _, s = heapq.heappop(heap)
        if is_goal(s):
            found = s
            break
        tick += 1
        if tick & 1023 == 0 and time.perf_counter() > deadline:
            return "timeout", None, len(parent)
        if len(parent) > state_cap:
            return "memory-limit", None, len(parent)
        for t in successors(s):
            if t not in parent:
                parent[t] = s
                heapq.heappush(heap, (h(t), len(parent), t))
    if found is None:
        return "exhausted", None, len(parent)
    seq = []
    while found is not None:
        seq.append(found)
        found = parent[found]
    seq.reverse()
    A = [aid for aid, _, _ in inst.assigned]
    plan = []
    for s in seq:
        pos = {A[i]: s[i][1] for i in range(a)}
        for j, u in enumerate(B):
            pos[u] = s[a + j]
        for u, p in inst.unassigned:
            pos.setdefault(u, p)
        plan.append(pos)
    return "found", plan, len(parent)


def run_mode(inst: Instance, routes, D: List[str], mode: str, time_limit=60.0,
             state_cap=5_000_000) -> ModeResult:
    assert mode in MODES
    t0 = time.perf_counter()
    deadline = t0 + time_limit
    res = ModeResult(mode, "exhausted", None, None, None)
    seq = all_budgets(inst) if mode == "unrestricted" else budgets(inst, D)
    for B in seq:
        st, plan, n = _search_mode(inst, routes, B, mode, deadline, state_cap)
        res.states += n
        res.budgets_tested += 1
        if st in ("timeout", "memory-limit"):
            res.status = st
            break
        if st == "found":
            res.status, res.nua, res.budget, res.plan = "optimal", len(B), B, plan
            break
    res.seconds = time.perf_counter() - t0
    return res
