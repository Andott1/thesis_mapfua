"""Stage A: candidate routes (3.3), corridors and witnesses (3.4), scores (3.5)."""
from __future__ import annotations

import itertools
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple

from .model import Cell, Instance

ROUTE_CAP = 1000
K_DEFAULT = 8
RADIUS = 2


# ----------------------------------------------------------------------
# 3.4 Corridor interiors (computed once per map, from static degrees)
# ----------------------------------------------------------------------
@dataclass
class Corridor:
    cid: int
    interior: List[Cell]          # chain order
    endpoints: Tuple[Cell, Cell]  # distinct external neighbors


def corridors(inst: Instance) -> Dict[Cell, Corridor]:
    """Map each eligible interior cell to its corridor."""
    deg2 = {c for c in inst.cells if inst.degree(c) == 2}
    seen, out, cid = set(), {}, 0
    for c in sorted(deg2):
        if c in seen:
            continue
        # collect the connected deg-2 component
        comp, stack = [], [c]
        seen.add(c)
        while stack:
            v = stack.pop()
            comp.append(v)
            for n in inst.neighbors(v):
                if n in deg2 and n not in seen:
                    seen.add(n)
                    stack.append(n)
        compset = set(comp)
        ext = []
        for v in comp:
            for n in inst.neighbors(v):
                if n not in compset:
                    ext.append(n)
        # chain: exactly two links leave the component, to two distinct cells
        if len(ext) != 2 or ext[0] == ext[1]:
            continue  # pure cycle or chain returning to one endpoint: neutral
        # order the chain from the end touching ext[0]
        ends = [v for v in comp if any(n not in compset for n in inst.neighbors(v))]
        start = next(v for v in ends if ext[0] in inst.neighbors(v))
        chain, prev, cur = [start], None, start
        while True:
            nxt = [n for n in inst.neighbors(cur) if n in compset and n != prev and n not in chain]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            chain.append(cur)
        cor = Corridor(cid, chain, (ext[0], ext[1]))
        for v in comp:
            out[v] = cor
        cid += 1
    return out


def visited_segments(route: List[Cell], cor: Dict[Cell, Corridor]):
    """Maximal consecutive stretches of an eligible interior on a route.

    Returns (corridor id, first index, last index, local exit index).
    """
    segs, i = [], 0
    while i < len(route):
        c = route[i]
        if c in cor:
            k = cor[c].cid
            j = i
            while j + 1 < len(route) and route[j + 1] in cor and cor[route[j + 1]].cid == k:
                j += 1
            # local exit: next downstream endpoint if reached, else last interior cell
            exit_idx = j + 1 if j + 1 < len(route) and route[j + 1] in cor[c].endpoints else j
            segs.append((k, i, j, exit_idx))
            i = j + 1
        else:
            i += 1
    return segs


# ----------------------------------------------------------------------
# 3.3 Candidate route generation
# ----------------------------------------------------------------------
def bfs(inst: Instance, src: Cell) -> Dict[Cell, int]:
    dist = {src: 0}
    q = deque([src])
    while q:
        v = q.popleft()
        for n in inst.neighbors(v):
            if n not in dist:
                dist[n] = dist[v] + 1
                q.append(n)
    return dist


@dataclass
class Pool:
    agent: str
    routes: List[List[Cell]]
    enumerated: int
    cap_hit: bool
    status: str = "ok"


def route_pool(inst, start, goal, cor, upos: Dict[Cell, str], K=K_DEFAULT,
               rule="signature", cap=ROUTE_CAP) -> Pool:
    ds, dg = bfs(inst, start), bfs(inst, goal)
    if goal not in ds:
        return Pool("", [], 0, False, "static-unreachable")
    L = ds[goal]
    if L == 0:
        return Pool("", [[start]], 1, False)

    def succ(v):
        out = [w for w in inst.neighbors(v)
               if ds.get(w) == ds[v] + 1 and ds[v] + 1 + dg.get(w, 10**9) == L]
        return sorted(out, key=lambda c: (-c[1], c[0]))  # descending y, ascending x

    routes, path, cap_hit = [], [start], False

    def dfs(v):
        nonlocal cap_hit
        if len(routes) >= cap:
            cap_hit = True
            return
        if v == goal:
            routes.append(list(path))
            return
        for w in succ(v):
            path.append(w)
            dfs(w)
            path.pop()
            if len(routes) >= cap:
                cap_hit = True
                return

    dfs(start)
    if rule == "firstK":
        return Pool("", routes[:K], len(routes), cap_hit)
    kept, sigs = [], set()
    for r in routes:
        occ = frozenset(c for c in r if c in upos)
        segs = frozenset((k, frozenset(r[i:j + 1])) for k, i, j, _ in visited_segments(r, cor))
        sig = (occ, segs)
        if sig in sigs:
            continue
        sigs.add(sig)
        kept.append(r)
        if len(kept) >= K:
            break
    return Pool("", kept, len(routes), cap_hit)


# ----------------------------------------------------------------------
# 3.4 Demands and witnesses for one combination
# ----------------------------------------------------------------------
@dataclass
class Witness:
    demand: str
    refuge: Cell
    labels: FrozenSet[str]
    walk: List[Cell]


@dataclass
class CombScore:
    ranks: Tuple[int, ...]
    D: List[str]
    J: List[str]
    witnesses: List[Witness]
    q: int                 # CECM
    q_reuse: int
    q_add: int
    finite: bool
    key: tuple = ()
    budget: Optional[List[str]] = None
    matching: Optional[Dict[str, Cell]] = None


def build_witnesses(inst: Instance, P: List[List[Cell]], cor, uat: Dict[Cell, str]):
    VP = set(c for r in P for c in r)
    stationary = {s for _, s, g in inst.assigned if s == g}
    all_start = set(uat) | {s for _, s, _ in inst.assigned}
    D = sorted({uat[c] for c in VP if c in uat}, key=uid_order(inst))
    J, W = [], []
    for r in P:
        for k, i, j, ex in visited_segments(r, cor):
            for t in range(i, j + 1):
                u = uat.get(r[t])
                if u is None:
                    continue
                if u not in J:
                    J.append(u)
                prefix = r[t:ex + 1]
                if any(c in stationary for c in prefix):
                    continue
                for walk in _post_exit(inst, prefix, VP, all_start, stationary):
                    labels = frozenset(uat[c] for c in walk if c in uat)
                    W.append(Witness(u, walk[-1], labels, walk))
    J.sort(key=uid_order(inst))
    # drop exact duplicate alternatives
    uniq, seen = [], set()
    for w in W:
        key = (w.demand, w.refuge, w.labels)
        if key not in seen:
            seen.add(key)
            uniq.append(w)
    return D, J, uniq


def _post_exit(inst, prefix, VP, occupied_initially, stationary):
    """All simple walks of 1..RADIUS edges after the exit, every post-exit
    vertex outside V(P), ending at an initially empty refuge."""
    out = []
    used = set(prefix)

    def ext(walk, depth):
        if depth == RADIUS:
            return
        for n in inst.neighbors(walk[-1]):
            if n in VP or n in used or n in stationary:
                continue
            w2 = walk + [n]
            if n not in occupied_initially:
                out.append(w2)
            used.add(n)
            ext(w2, depth + 1)
            used.discard(n)

    ext(list(prefix), 0)
    return out


def uid_order(inst):
    idx = {u: i for i, (u, _) in enumerate(inst.unassigned)}
    return lambda u: idx[u]


# ----------------------------------------------------------------------
# 3.5 Scores
# ----------------------------------------------------------------------
def budgets(inst: Instance, D: List[str]):
    """Budgets B with D ⊆ B ⊆ U, by size then fixed identity order."""
    U = [u for u, _ in inst.unassigned]
    rest = [u for u in U if u not in D]
    for extra in range(len(rest) + 1):
        for comb in itertools.combinations(rest, extra):
            yield sorted(set(D) | set(comb), key=uid_order(inst))


def match_demands(J, W, B, distinct=True):
    """Augmenting-path matching of demands to refuges using only witnesses
    whose complete label set is inside B. Returns dict or None."""
    Bs = set(B)
    adj = {u: [] for u in J}
    for w in W:
        if w.labels <= Bs and w.refuge not in adj[w.demand]:
            adj[w.demand].append(w.refuge)
    if not distinct:
        if all(adj[u] for u in J):
            return {u: adj[u][0] for u in J}
        return None
    owner: Dict[Cell, str] = {}

    def augment(u, seen):
        for r in adj[u]:
            if r in seen:
                continue
            seen.add(r)
            if r not in owner or augment(owner[r], seen):
                owner[r] = u
                return True
        return False

    for u in J:
        if not augment(u, set()):
            return None
    return {u: r for r, u in owner.items()}


def static_cover(J, W, B):
    """CECM's static verdict for a budget (used by E8)."""
    if not J:
        return True
    return match_demands(J, W, B) is not None


def add_score(inst, D, J, W):
    """ADD control: extra helpers charged per demand, distinct refuges."""
    m = inst.m
    best = None
    opts = {u: [w for w in W if w.demand == u] for u in J}

    def rec(i, used, cost):
        nonlocal best
        if best is not None and cost >= best:
            return
        if i == len(J):
            best = cost
            return
        for w in opts[J[i]]:
            if w.refuge in used:
                continue
            rec(i + 1, used | {w.refuge}, cost + len(w.labels - set(D)))

    rec(0, frozenset(), 0)
    return len(D) + best if best is not None else m * m + m + 1


def score_combination(inst, P, ranks, cor, uat) -> CombScore:
    D, J, W = build_witnesses(inst, P, cor, uat)
    m = inst.m
    if not J:
        q = qr = len(D)
        cs = CombScore(ranks, D, J, W, q, qr, len(D), True, budget=D, matching={})
    else:
        q, qr, bud, mt = m + 1, m + 1, None, None
        for B in budgets(inst, D):
            res = match_demands(J, W, B)
            if res is not None:
                q, bud, mt = len(B), B, res
                break
        for B in budgets(inst, D):
            if match_demands(J, W, B, distinct=False) is not None:
                qr = len(B)
                break
        cs = CombScore(ranks, D, J, W, q, qr, add_score(inst, D, J, W), q <= m,
                       budget=bud, matching=mt)
    return cs


@dataclass
class StageA:
    pools: List[Pool]
    combos: List[CombScore]
    selections: Dict[str, Tuple[int, ...]]
    LB: Optional[int]
    corridors: List[Corridor]


def assigned_only_feasible(inst: Instance, routes) -> bool:
    """Can the assigned agents alone finish along these routes (restricted
    model, unassigned agents ignored)? Optional pre-filter, off by default."""
    from .stage_b import _search
    import time
    st, _, _ = _search(inst, routes, [], time.perf_counter() + 30, 10**6, ignore_unassigned=True)
    return st == "found"


def run_stage_a(inst: Instance, K=K_DEFAULT, rule="signature", assigned_filter=False) -> StageA:
    cor = corridors(inst)
    uat = {p: u for u, p in inst.unassigned}
    pools = []
    for aid, s, g in inst.assigned:
        p = route_pool(inst, s, g, cor, uat, K=K, rule=rule)
        p.agent = aid
        pools.append(p)
    combos = []
    if all(p.routes for p in pools):
        for ranks in itertools.product(*[range(len(p.routes)) for p in pools]):
            P = [pools[i].routes[r] for i, r in enumerate(ranks)]
            combos.append(score_combination(inst, P, ranks, cor, uat))
    for c in combos:
        c.assigned_ok = None
    if assigned_filter:
        for c in combos:
            P = [pools[i].routes[r] for i, r in enumerate(c.ranks)]
            c.assigned_ok = assigned_only_feasible(inst, P)
    sel = {}
    if combos:
        full = combos
        for c in combos:
            c.key = (c.q, len(c.D)) + c.ranks
        if assigned_filter and any(c.assigned_ok for c in combos):
            combos = [c for c in combos if c.assigned_ok]
        m = inst.m
        sel["F"] = tuple(0 for _ in pools)
        sel["JU"] = min(combos, key=lambda c: (len(c.D),) + c.ranks).ranks
        if all(c.q == m + 1 for c in combos):
            sel["CECM"] = sel["JU"]
        else:
            sel["CECM"] = min(combos, key=lambda c: c.key).ranks
        sel["REUSE"] = min(combos, key=lambda c: (c.q_reuse, len(c.D)) + c.ranks).ranks
        sel["ADD"] = min(combos, key=lambda c: (c.q_add, len(c.D)) + c.ranks).ranks
        combos = full
    LB = min(len(c.D) for c in combos) if combos else None
    uniq = {id(c): c for c in cor.values()}
    return StageA(pools, combos, sel, LB, list(uniq.values()))
