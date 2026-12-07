"""Run the full pipeline (Stage A selection, Stage B evaluation, validation)
for every method on one instance and return a JSON-ready record."""
from __future__ import annotations

import time

from .model import Instance
from .stage_a import run_stage_a, build_witnesses, corridors
from .stage_b import run_stage_b
from .validator import validate

METHODS = ["F", "JU", "CECM", "REUSE", "ADD"]


def run_instance(inst: Instance, time_limit=120.0, methods=METHODS, K=8, rule="signature",
                 assigned_filter=False):
    t0 = time.perf_counter()
    A = run_stage_a(inst, K=K, rule=rule, assigned_filter=assigned_filter)
    ta = time.perf_counter() - t0
    rec = {
        "instance": inst.to_json(),
        "stage_a_seconds": ta,
        "pools": [{"agent": p.agent, "routes": p.routes, "enumerated": p.enumerated,
                   "cap_hit": p.cap_hit, "status": p.status} for p in A.pools],
        "corridors": [{"interior": c.interior, "endpoints": list(c.endpoints)} for c in A.corridors],
        "LB": A.LB,
        "combos": [],
        "methods": {},
    }
    m = inst.m
    for c in A.combos:
        rec["combos"].append({
            "ranks": list(c.ranks), "D": c.D, "J": c.J, "q": c.q,
            "q_label": str(c.q) if c.q <= m else f"{c.q} (no static cover)",
            "q_reuse": c.q_reuse, "assigned_ok": c.assigned_ok, "q_add": c.q_add, "budget": c.budget,
            "matching": {u: list(r) for u, r in (c.matching or {}).items()},
            "witnesses": [{"demand": w.demand, "refuge": w.refuge, "labels": sorted(w.labels),
                           "walk": w.walk} for w in c.witnesses],
        })
    cache = {}
    cor = corridors(inst)
    uat = {p: u for u, p in inst.unassigned}
    for meth in methods:
        ranks = A.selections.get(meth)
        if ranks is None:
            rec["methods"][meth] = {"status": "static-unreachable"}
            continue
        combo = next(c for c in A.combos if c.ranks == ranks)
        if ranks not in cache:
            routes = [A.pools[i].routes[r] for i, r in enumerate(ranks)]
            D, J, W = build_witnesses(inst, routes, cor, uat)
            B = run_stage_b(inst, routes, D, J, W, time_limit=time_limit)
            ok, errs, nua = (None, [], None)
            if B.plan is not None:
                ok, errs, nua = validate(inst, routes, B.plan, B.budget, B.nua)
                if not ok:
                    B.status = "invalid-plan"
            cache[ranks] = {
                "ranks": list(ranks),
                "routes": routes,
                "q": combo.q, "D": combo.D,
                "status": B.status, "nua": B.nua if ok else None, "budget": B.budget,
                "plan": [{k: list(v) for k, v in s.items()} for s in B.plan] if B.plan else None,
                "valid": ok, "validator_errors": errs, "recounted_nua": nua,
                "stage_b_seconds": B.seconds, "states": B.states,
                "budget_tests": [{"budget": t.budget, "exact": t.exact, "static": t.static,
                                  "states": t.states, "seconds": t.seconds} for t in B.tests],
            }
        rec["methods"][meth] = cache[ranks]
    rec["assigned_filter"] = assigned_filter
    rec["total_seconds"] = time.perf_counter() - t0
    return rec
