# CECM initial prototype (proposal defense)

Python 3.11+ (standard library only). Implements the revised manuscript: Sections 3.3 to 3.5 (Stage A), 3.7 (Stage B and validation), and the experiment hooks of 3.7.3, 3.9 and 3.10.

    python run_all.py 60              # worked example, matching example, 32 generated instances; writes results.json
    python run_all.py 60 --no-extras  # main comparison only (faster, same as the Dec 5 run)
    # open viewer/index.html next to a copy of results.json (serve the folder, e.g. python -m http.server)

Files
- cecm/model.py          grid and instance model (cells (x, y), y up)
- cecm/stage_a.py        candidate pools (3.3), corridors, demands, witnesses (3.4), CECM / JU / F / REUSE / ADD scores and LB (3.5)
- cecm/stage_b.py        budget feasibility search with frozen agents (3.7), classical criterion; `exhaustive=True` tests every budget without early stopping (E8)
- cecm/stage_b_modes.py  global NUA-optimal reference (assigned agents free, budgets from the empty set; E3), MAPF-RO with free movement after first arrival and disappear-at-target (E7)
- cecm/validator.py      independent validators: `validate` (classical, restricted) and `validate_mode` (unrestricted, reachability, disappear)
- cecm/experiments.py    `add_extras`: E3 pool-optimal reference C*pool and global reference C*global with route-selection and candidate-restriction losses, E7 re-evaluation, E8 static vs exact verdicts, informative-case flags (3.10)
- cecm/instances.py      worked example (Figure 2), matching example (Figure 3), hand-made parents A1, A2, B1, C1 with SHA-256 placements (3.8 seed rule)
- cecm/run.py            one-instance pipeline for all methods (unchanged interface, used by demo.py)

results.json: each run keeps the earlier fields; runs without the filter also carry `e3` (m <= 4), `e7`, `e8` and `informative`, and the file has a `summary` block.

Not yet implemented: a = 3 and 4, worker-process caps and logging schema (3.11), final Family A to C generator, Segal (2026) cross-check of the global reference.
