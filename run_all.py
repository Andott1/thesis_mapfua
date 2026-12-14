"""Run the prototype on the worked example, the matching example and the
generated instances and write results.json (read by viewer/index.html).

Usage: python run_all.py [seconds] [--no-extras] [--extras-limit=S] [--workers=N]

seconds          time limit per Stage B search in the main comparison (default 60)
--no-extras      skip the revised-methodology runs (E3 references, E7 variants,
                 E8 all-budget verdicts); the main comparison is always run
--extras-limit=S time limit per search in the extra runs (default 15)
--workers=N      parallel worker processes (default: number of CPUs)
"""
import json, os, platform, sys, time
from multiprocessing import Pool
from cecm.instances import worked_example, matching_example, generated
from cecm.run import run_instance
from cecm.experiments import add_extras


def opt(name, default):
    for a in sys.argv[1:]:
        if a.startswith(f"--{name}="):
            return float(a.split("=", 1)[1])
    return default


def job(task):
    idx, filt, limit, extras, xlimit = task
    inst = INSTS[idx]
    stratum = ("worked" if inst.name.startswith("Worked") else
               "diagnostic" if inst.name.startswith("Matching") else
               "core" if inst.m <= 4 else "dense")
    r = run_instance(inst, time_limit=limit, assigned_filter=filt)
    r["stratum"] = stratum
    if extras and not filt:
        # E3 references on the small instances (m <= 4); E7 and E8 on all.
        add_extras(inst, r, time_limit=xlimit, e3_max_m=4)
    line = {k: (v["status"], v.get("nua")) for k, v in r["methods"].items() if k in ("F", "JU", "CECM")}
    if "e3" in r:
        line["C_pool"], line["C_global"] = r["e3"]["C_pool"], r["e3"]["C_global"]
    print(inst.name, "filter" if filt else "", line, flush=True)
    return r


INSTS = [worked_example(), matching_example()] + generated(ms=(2, 4, 6, 8))

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limit = float(args[0]) if args else 60.0
    extras = "--no-extras" not in sys.argv
    xlimit = opt("extras-limit", 15.0)
    workers = int(opt("workers", os.cpu_count() or 1))
    out = {"generated_at": time.strftime("%Y-%m-%d %H:%M"), "python": platform.python_version(),
           "platform": platform.platform(), "time_limit": limit, "extras_time_limit": xlimit, "runs": []}
    tasks = [(i, filt, limit, extras, xlimit) for i in range(len(INSTS)) for filt in (False, True)]
    with Pool(workers) as p:
        out["runs"] = p.map(job, tasks, chunksize=1)

    # ---- summary (Section 3.10) --------------------------------------------
    base = [r for r in out["runs"] if not r["assigned_filter"]]
    keys = ["multiple_combinations", "corridor_demand", "helper_witness", "refuge_competition",
            "cecm_differs_from_ju"]
    summ = {"instances": len(base)}
    if extras:
        summ["informative_cases"] = {k: sum(1 for r in base if r.get("informative", {}).get(k)) for k in keys}
        e3 = [r for r in base if "e3" in r]
        def tot(meth, key):
            v = [r["e3"]["losses"][meth][key] for r in e3 if r["e3"]["losses"].get(meth, {}).get(key) is not None]
            return {"n": len(v), "sum": sum(v), "nonzero": sum(1 for x in v if x)}
        summ["e3"] = {"instances": len(e3),
                      "pool_complete": sum(1 for r in e3 if r["e3"]["C_pool"] is not None),
                      "global_complete": sum(1 for r in e3 if r["e3"]["C_global"] is not None),
                      "route_selection_loss": {m: tot(m, "route_selection_loss") for m in ("F", "JU", "CECM", "REUSE", "ADD")},
                      "candidate_restriction_loss": tot("CECM", "candidate_restriction_loss")}
        e8 = [r["e8"]["CECM"] for r in base if "CECM" in r.get("e8", {})]
        summ["e8_cecm"] = {"budgets": sum(len(x["tests"]) for x in e8), "agree": sum(x["agree"] for x in e8),
                           "static_cover_not_executable": sum(x["static_cover_not_executable"] for x in e8),
                           "executable_without_static_cover": sum(x["executable_without_static_cover"] for x in e8),
                           "cutoff": sum(x["cutoff"] for x in e8)}
        e7 = [r["e7"]["CECM"] for r in base if "CECM" in r.get("e7", {})]
        summ["e7_cecm"] = {m: sum(1 for x in e7 if x[m]["nua"] is not None) for m in ("classical", "reachability", "disappear")}
        summ["e7_cecm_lower_than_classical"] = {m: sum(1 for x in e7 if x[m]["nua"] is not None and x["classical"]["nua"] is not None and x[m]["nua"] < x["classical"]["nua"]) for m in ("reachability", "disappear")}
    out["summary"] = summ
    print(json.dumps(summ, indent=1))
    json.dump(out, open("results.json", "w"))
