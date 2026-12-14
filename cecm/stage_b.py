"""Stage B: budget feasibility search (Section 3.7), classical criterion.

For a budget B (D ⊆ B ⊆ U) the unassigned agents outside B are frozen
obstacles. A breadth-first search over joint states (assigned agents'
route indices + positions of the agents in B) decides whether all
assigned agents can be at their goals at the same time. Budgets are
tried by size then identity order; the first feasible one is the
minimum NUA for the selected routes (feasibility is monotone).
"""
from __future__ import annotations

import heapq
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .model import Cell, Instance
from .stage_a import budgets, static_cover


@dataclass
class BudgetTest:
    budget: List[str]
    exact: Optional[bool]        # None = cutoff
    static: bool
    states: int
    seconds: float


@dataclass
class StageBResult:
    status: str                  # optimal / restricted-exhausted / timeout / memory-limit
    nua: Optional[int]
    budget: Optional[List[str]]
    plan: Optional[List[Dict[str, Cell]]]
    tests: List[BudgetTest] = field(default_factory=list)
    seconds: float = 0.0
    states: int = 0
    precheck: str = ""


def _search(inst: Instance, routes, B, deadline, state_cap, ignore_unassigned=False):
    U = dict(inst.unassigned)
    frozen = set() if ignore_unassigned else {U[u] for u in U if u not in B}
    a = len(routes)
    movers = list(B)
    nb = {c: [c] + inst.neighbors(c) for c in inst.cells}  # wait first
    start = tuple([0] * a + [U[u] for u in movers])
    goal_idx = tuple(len(r) - 1 for r in routes)

    def positions(s):
        return [routes[i][s[i]] for i in range(a)] + list(s[a:])

    def successors(s):
        cur = positions(s)
        n = len(cur)
        opts = []
        for i in range(a):
            k = s[i]
            o = [(k, routes[i][k])]
            if k + 1 < len(routes[i]):
                o.append((k + 1, routes[i][k + 1]))
            opts.append(o)
        for j in range(a, n):
            opts.append([(c, c) for c in nb[cur[j]] if c not in frozen])
        dest_of = {}   # src cell -> dest cell for agents chosen so far
        taken = set()
        out = []
        choice = [None] * n

        def rec(i):
            if i == n:
                out.append(tuple(choice))
                return
            src = cur[i]
            for val, d in opts[i]:
                if d in taken:
                    continue
                if d != src and dest_of.get(d) == src:   # swap
                    continue
                taken.add(d)
                dest_of[src] = d
                choice[i] = val
                rec(i + 1)
                taken.discard(d)
                del dest_of[src]

        rec(0)
        return out

    # Exhaustive search over reachable joint states. Expansion order is
    # best-first on remaining route length (only feasibility matters, not
    # makespan), so feasible budgets are usually confirmed early; an
    # infeasible budget is still proved by exhausting every state.
    remaining = lambda s: sum(goal_idx[i] - s[i] for i in range(a))
    parent = {start: None}
    heap = [(remaining(start), 0, start)]
    tick = 0
    found = None
    while heap:
        _, _, s = heapq.heappop(heap)
        if s[:a] == goal_idx:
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
                heapq.heappush(heap, (remaining(t), len(parent), t))
    if found is None:
        return "exhausted", None, len(parent)
    seq = []
    while found is not None:
        seq.append(found)
        found = parent[found]
    seq.reverse()
    ids = [aid for aid, _, _ in inst.assigned] + movers
    plan = []
    for s in seq:
        pos = dict(zip(ids, positions(s)))
        for u, p in inst.unassigned:
            pos.setdefault(u, p)
        plan.append(pos)
    return "found", plan, len(parent)


def run_stage_b(inst: Instance, routes: List[List[Cell]], D: List[str], J, W,
                time_limit=120.0, state_cap=5_000_000, exhaustive=False) -> StageBResult:
    """exhaustive=True (E8, Section 3.7.3): keep testing every budget after the
    first feasible one, so that every budget receives both a static and an
    exact verdict. The reported NUA is still the first feasible budget."""
    t0 = time.perf_counter()
    deadline = t0 + time_limit
    res = StageBResult("restricted-exhausted", None, None, None)
    # Pre-check: with every unassigned agent removed the restricted instance
    # is only easier, so if the assigned agents cannot finish along these
    # routes even then, no budget can succeed.
    st, _, n = _search(inst, routes, [], deadline, state_cap, ignore_unassigned=True)
    res.states += n
    res.precheck = st
    if st == "exhausted":
        res.seconds = time.perf_counter() - t0
        return res
    for B in budgets(inst, D):
        t1 = time.perf_counter()
        st, plan, n = _search(inst, routes, B, deadline, state_cap)
        res.states += n
        bt = BudgetTest(B, None if st in ("timeout", "memory-limit") else st == "found",
                        static_cover(J, W, B), n, time.perf_counter() - t1)
        res.tests.append(bt)
        if st in ("timeout", "memory-limit"):
            res.status = st
            break
        if st == "found" and res.nua is None:
            res.status, res.nua, res.budget, res.plan = "optimal", len(B), B, plan
            if not exhaustive:
                break
    res.seconds = time.perf_counter() - t0
    return res
