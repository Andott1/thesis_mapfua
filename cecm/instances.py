"""Worked example (Figure 2) and generated prototype instances (Section 3.8)."""
from __future__ import annotations

import hashlib

from .model import Instance


def worked_example() -> Instance:
    # top row first; '#' = wall.  L=(1,2), R=(5,2)
    rows = [
        "#.....#",   # y=3  upper corridor
        "..###..",   # y=2  (0,2)  L  ###  R  (6,2) dead-end pocket
        "......#",   # y=1  lower corridor
        "..#####",   # y=0  B moves right (0,0) -> (1,0)
    ]
    return Instance(
        name="Worked example (Figure 2)",
        rows=rows,
        assigned=[("A", (1, 2), (5, 2)), ("B", (0, 0), (1, 0))],
        unassigned=[("u1", (2, 3)), ("u2", (4, 1)), ("u3", (5, 1)), ("u4", (6, 2))],
        note=("A has two six-edge routes from L to R. The upper route has one blocker (u1); "
              "the lower route has two (u2, u3). Past R, u1 has no empty refuge within two "
              "off-route edges, while u2 and u3 can use two distinct empty cells."),
    )


def matching_example() -> Instance:
    """Figure 3: the worked example with u4 moved next to u1 (Section 3.5.5).
    The two upper-route blockers can only reach one free cell beyond R, so
    they have no distinct refuges; REUSE, JU and F keep the upper route."""
    base = worked_example()
    return Instance(
        name="Matching example (Figure 3)",
        rows=base.rows,
        assigned=base.assigned,
        unassigned=[("u1", (2, 3)), ("u2", (4, 1)), ("u3", (5, 1)), ("u4", (3, 3))],
        note=("u4 moved from the cell right of R to the upper corridor next to u1. Both upper "
              "blockers can only reach the single free cell right of R, so distinct-refuge "
              "matching fails (q = m + 1) while REUSE gives q = 2."),
    )


# Parent maps. Assigned starts and goals are fixed per parent (Section 3.8).
PARENTS = {
    # Family A: alternative corridors with exit pockets
    "A1": dict(rows=[
        "..#...",
        ".#..#.",
        "......",
        ".#.#..",
        "....#.",
    ], assigned=[("A1", (0, 2), (5, 2)), ("A2", (0, 4), (5, 0))]),
    "A2": dict(rows=[
        "#......",
        "..###..",
        "#..#..#",
        "..###..",
        "#......",
    ], assigned=[("A1", (0, 3), (6, 1)), ("A2", (6, 3), (0, 1))]),
    # Family B: shared passages with opposing traffic
    "B1": dict(rows=[
        "...#...",
        ".......",
        "##.#.##",
        ".......",
        "...#...",
    ], assigned=[("A1", (0, 4), (6, 0)), ("A2", (6, 4), (0, 0))]),
    # Family C: Family A with added cells (6x6 = 36 cells max)
    "C1": dict(rows=[
        "......",
        ".#..#.",
        "......",
        ".#..#.",
        "......",
        "......",
    ], assigned=[("A1", (0, 0), (5, 5)), ("A2", (5, 0), (0, 5))]),
}


def placement(parent_idx: int, rows, assigned, m: int, b: int):
    """SHA-256 placement of m unassigned agents (seed = 10000h + 100m + b)."""
    seed = 10000 * parent_idx + 100 * m + b
    tmp = Instance("tmp", rows, assigned, [])
    starts = {s for _, s, _ in assigned}
    eligible = [c for c in tmp.cells if c not in starts]
    eligible.sort(key=lambda c: (hashlib.sha256(f"{seed}|{c[0]}|{c[1]}".encode()).hexdigest(), c))
    return [(f"u{i}", c) for i, c in enumerate(eligible[:m])]


def generated(ms=(2, 4), bs=(1, 2)):
    out = []
    for h, (name, p) in enumerate(PARENTS.items(), start=1):
        for m in ms:
            for b in bs:
                U = placement(h, p["rows"], p["assigned"], m, b)
                out.append(Instance(f"{name} m={m} b={b}", p["rows"], p["assigned"], U,
                                    note=f"Parent {name}, placement seed {10000*h+100*m+b}"))
    return out
