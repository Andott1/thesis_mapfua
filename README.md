# CECM initial prototype (proposal defense)

Python 3.11+ (standard library only). Implements Sections 3.3 to 3.5 and 3.7 of the Dec 4 Revision under the classical criterion.

    python run_all.py 60      # runs the worked example + 32 generated instances, writes results.json
    # open viewer/index.html next to a copy of results.json (serve the folder, e.g. python -m http.server)

Files
- cecm/model.py      grid and instance model (cells (x, y), y up)
- cecm/stage_a.py    candidate pools (3.3), corridors, demands, witnesses (3.4), CECM / JU / F / REUSE / ADD scores and LB (3.5)
- cecm/stage_b.py    budget feasibility search with frozen agents (3.7); assigned-only pre-check; best-first expansion
- cecm/validator.py  independent validator (3.7)
- cecm/instances.py  worked example (Figure 2) and hand-made parents A1, A2, B1, C1 with SHA-256 placements (3.8 seed rule)
- cecm/run.py        one-instance pipeline for all methods

Not yet implemented: unrestricted reference (E3), MAPF-RO / disappear-at-target (E7), a = 3 and 4, worker-process caps and logging schema (3.11), final Family A to C generator.
