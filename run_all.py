"""Run the prototype on the worked example and the generated instances and
write results.json (read by viewer.html).  Usage: python run_all.py [seconds]"""
import json, platform, sys, time
from cecm.instances import worked_example, generated
from cecm.run import run_instance

limit = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
out = {"generated_at": time.strftime("%Y-%m-%d %H:%M"), "python": platform.python_version(),
       "platform": platform.platform(), "time_limit": limit, "runs": []}
insts = [worked_example()] + generated(ms=(2, 4, 6, 8))
for inst in insts:
    for filt in (False, True):
        r = run_instance(inst, time_limit=limit, assigned_filter=filt)
        r["stratum"] = "worked" if inst.name.startswith("Worked") else (
            "core" if inst.m <= 4 else "dense")
        out["runs"].append(r)
        print(inst.name, "filter" if filt else "", {k: (v["status"], v.get("nua")) for k, v in r["methods"].items() if k in ("F", "JU", "CECM")}, flush=True)
json.dump(out, open("results.json", "w"))
