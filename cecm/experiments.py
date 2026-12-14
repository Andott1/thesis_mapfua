"""Revised-methodology experiments on top of run_instance (Sections 3.7.3, 3.9, 3.10).

add_extras(inst, rec) adds to a run record:
  e3          pool-optimal reference C*pool (Stage B on every candidate combination),
              global reference C*global (assigned agents free, budgets from the empty
              set), and each method's route-selection loss (NUA - C*pool) and
              candidate-restriction loss (C*pool - C*global)
  e7          each method's selected routes re-evaluated under MAPF-RO (free movement
              after first arrival, agent stays on the grid) and disappear-at-target
  e8          every budget of each selected combination with a static verdict (CECM)
              and an exact verdict (Stage B without early stopping)
  informative which informative cases occur in this instance
"""
from __future__ import annotations

import time

from .model import Instance
from .stage_a import build_witnesses, corridors
from .stage_b import run_stage_b
from .stage_b_modes import run_mode
from .validator import validate, validate_mode


def informative_cases(rec) -> dict:
    combos = rec["combos"]
    helper = any(set(w["labels"]) - {w["demand"]} for c in combos for w in c["witnesses"])
    compete = False
    for c in combos:
        J = c["J"]
        if len(J) < 2:
            continue
        refs = {}
        for w in c["witnesses"]:
            refs.setdefault(tuple(w["refuge"]), set()).add(w["demand"])
        if any(len(d) >= 2 for d in refs.values()):
            compete = True
    M = rec["methods"]
    differs = (M.get("CECM", {}).get("ranks") is not None and M.get("JU", {}).get("ranks") is not None
               and M["CECM"]["ranks"] != M["JU"]["ranks"])
    return {
        "multiple_combinations": len(combos) > 1,
        "corridor_demand": any(c["J"] for c in combos),
        "helper_witness": helper,
        "refuge_competition": compete,
        "cecm_differs_from_ju": differs,
    }


def add_extras(inst: Instance, rec: dict, time_limit=60.0, e3=True, e7=True, e8=True,
               e3_max_m=4) -> dict:
    t0 = time.perf_counter()
    cor = corridors(inst)
    uat = {p: u for u, p in inst.unassigned}
    pools = [p["routes"] for p in rec["pools"]]
    rec["informative"] = informative_cases(rec)

    # ---- E3: pool-optimal and global references -------------------------
    if e3 and inst.m <= e3_max_m and rec["combos"]:
        per_combo, best, status = [], None, "complete"
        for c in rec["combos"]:
            routes = [pools[i][r] for i, r in enumerate(c["ranks"])]
            D, J, W = build_witnesses(inst, routes, cor, uat)
            B = run_stage_b(inst, routes, D, J, W, time_limit=time_limit)
            ok = None
            if B.plan is not None:
                ok, _, _ = validate(inst, routes, B.plan, B.budget, B.nua)
            nua = B.nua if ok else None
            per_combo.append({"ranks": c["ranks"], "status": B.status, "nua": nua})
            if B.status in ("timeout", "memory-limit"):
                status = "incomplete"
            if nua is not None and (best is None or nua < best):
                best = nua
        # global reference: unrestricted model, budgets from the empty set
        anyroutes = [pools[i][0] for i in range(len(pools))]
        G = run_mode(inst, anyroutes, [], "unrestricted", time_limit=time_limit)
        gok = None
        if G.plan is not None:
            gok, gerr, _ = validate_mode(inst, anyroutes, G.plan, G.budget, G.nua, "unrestricted")
        cglob = G.nua if gok else None
        losses = {}
        for meth, v in rec["methods"].items():
            n = v.get("nua")
            losses[meth] = {
                "route_selection_loss": (n - best) if (n is not None and best is not None and status == "complete") else None,
                "candidate_restriction_loss": (best - cglob) if (best is not None and cglob is not None and status == "complete") else None,
            }
        rec["e3"] = {"C_pool": best if status == "complete" else None, "pool_status": status,
                     "C_global": cglob, "global_status": G.status, "global_budget": G.budget,
                     "global_seconds": G.seconds, "per_combination": per_combo, "losses": losses}

    # ---- E7: reachability and disappear-at-target -----------------------
    if e7:
        out = {}
        for meth, v in rec["methods"].items():
            if v.get("routes") is None:
                continue
            routes, D = v["routes"], v.get("D") or []
            routes = [[tuple(c) for c in r] for r in routes]
            res = {}
            for mode in ("reachability", "disappear"):
                R = run_mode(inst, routes, D, mode, time_limit=time_limit)
                ok = None
                if R.plan is not None:
                    ok, errs, _ = validate_mode(inst, routes, R.plan, R.budget, R.nua, mode)
                res[mode] = {"status": R.status if ok is not False else "invalid-plan",
                             "nua": R.nua if ok else None, "budget": R.budget, "valid": ok,
                             "seconds": R.seconds}
            res["classical"] = {"status": v.get("status"), "nua": v.get("nua")}
            out[meth] = res
        rec["e7"] = out

    # ---- E8: static vs exact verdict on every budget --------------------
    if e8:
        out = {}
        for meth in ("CECM", "JU"):
            v = rec["methods"].get(meth)
            if not v or v.get("routes") is None:
                continue
            key = tuple(v["ranks"])
            if key in [tuple(x["ranks"]) for x in out.values()]:
                out[meth] = next(x for x in out.values() if tuple(x["ranks"]) == key)
                continue
            routes = [[tuple(c) for c in r] for r in v["routes"]]
            D, J, W = build_witnesses(inst, routes, cor, uat)
            B = run_stage_b(inst, routes, D, J, W, time_limit=time_limit, exhaustive=True)
            tests = [{"budget": t.budget, "static": t.static, "exact": t.exact} for t in B.tests]
            agree = sum(1 for t in tests if t["exact"] is not None and t["static"] == t["exact"])
            false_cover = sum(1 for t in tests if t["static"] and t["exact"] is False)
            missed = sum(1 for t in tests if not t["static"] and t["exact"] is True)
            out[meth] = {"ranks": v["ranks"], "tests": tests, "agree": agree,
                         "static_cover_not_executable": false_cover,
                         "executable_without_static_cover": missed,
                         "cutoff": sum(1 for t in tests if t["exact"] is None)}
        rec["e8"] = out
    rec["extras_seconds"] = time.perf_counter() - t0
    return rec
